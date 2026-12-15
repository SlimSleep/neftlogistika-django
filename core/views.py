import csv
from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from .models import (
    Tank, Fuel, Station, Supplier, Delivery, Sale, FuelCard,
    Driver, TankerTruck, Trip, SensorReading,
)
from .forms import DeliveryForm, SaleForm, FuelCardForm, DriverForm, TankerTruckForm, TripForm, SensorReadingForm


# Роли берутся из групп Django. Суперпользователь получает доступ ко всем разделам.
def _has_role(user, roles):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name__in=roles).exists()


def role_required(*roles):
    # Декоратор проверяет роль до вызова страницы; login_required сначала требует вход.
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not _has_role(request.user, roles):
                raise PermissionDenied('Недостаточно прав для этого раздела.')
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


def user_logout(request):
    logout(request)
    return redirect('login')


def handler403(request, exception=None):
    return render(request, '403.html', status=403)


def _delete_json(request, model, pk):
    """Удаление записи через AJAX: разрешено только директору."""
    if not _has_role(request.user, ('Директор',)):
        return JsonResponse({'error': 'Недостаточно прав'}, status=403)
    obj = get_object_or_404(model, pk=pk)
    obj.delete()
    return JsonResponse({'ok': True})


@role_required('Директор', 'Логист', 'Оператор АЗС', 'Бухгалтер')
def dashboard(request):
    tanks = list(Tank.objects.select_related('station', 'fuel').all())
    low_count = sum(1 for t in tanks if t.is_low)
    delayed_trips = Trip.objects.filter(status='delayed').count()

    # Данные для графиков
    tank_labels = [[t.station.name, t.fuel.brand] for t in tanks]
    tank_levels = [float(t.current_level) for t in tanks]
    tank_low = [t.is_low for t in tanks]

    # Последние 7 дней поступлений и продаж (для поставок учитываем фактический объем)
    today = timezone.now().date()
    days = []
    in_data = []
    out_data = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        days.append(d.strftime('%d.%m'))
        in_sum = (
            Delivery.objects.filter(doc_date__date=d)
            .annotate(effective=Coalesce('actual_volume', 'volume'))
            .aggregate(s=Sum('effective'))['s'] or 0
        )
        out_sum = Sale.objects.filter(sale_date__date=d).aggregate(s=Sum('volume'))['s'] or 0
        in_data.append(round(float(in_sum), 1))
        out_data.append(round(float(out_sum), 1))

    total_stock = sum(t.current_level for t in tanks)
    return render(request, 'index.html', {
        'tanks': tanks,
        'low_count': low_count,
        'delayed_trips': delayed_trips,
        'total_stock': total_stock,
        'tank_labels': tank_labels,
        'tank_levels': tank_levels,
        'tank_low': tank_low,
        'chart_days': days,
        'chart_in': in_data,
        'chart_out': out_data,
    })


@role_required('Директор', 'Логист', 'Оператор АЗС')
def delivery(request):
    form = DeliveryForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        obj = form.save()
        messages.success(request, f'Поставка {obj.doc_number} принята: +{obj.effective_volume:.0f} л.')
        return redirect('delivery')
    deliveries = Delivery.objects.select_related('tank', 'supplier').order_by('-doc_date')[:50]
    return render(request, 'delivery.html', {'form': form, 'deliveries': deliveries})


@role_required('Директор', 'Оператор АЗС')
def sale(request):
    initial = {'operator': request.user.get_full_name() or request.user.username}
    form = SaleForm(request.POST if request.method == 'POST' else None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        obj = form.save()
        messages.success(request, f'Продажа оформлена: {obj.volume:.0f} л.')
        return redirect('sale')
    sales = Sale.objects.select_related('tank').order_by('-sale_date')[:50]
    return render(request, 'sale.html', {'form': form, 'sales': sales})


@role_required('Директор', 'Бухгалтер', 'Оператор АЗС')
def cards(request):
    form = FuelCardForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Топливная карта сохранена.')
        return redirect('cards')
    cards = FuelCard.objects.all()
    for c in cards:
        c.pct = round(c.balance / c.limit_amount * 100, 1) if c.limit_amount else 0.0
    return render(request, 'cards.html', {'form': form, 'cards': cards})


def _report_period(request):
    """Период отчёта: по умолчанию последние 30 дней, ?period=all — всё время."""
    today = timezone.localdate()
    if request.GET.get('period') == 'all':
        return None, None, True

    date_from = parse_date((request.GET.get('date_from') or '').strip())
    date_to = parse_date((request.GET.get('date_to') or '').strip())
    if not date_from and not date_to:
        date_from = today - timedelta(days=29)
        date_to = today
    elif date_from and not date_to:
        date_to = today
    elif date_to and not date_from:
        date_from = date_to - timedelta(days=29)
    if date_from > date_to:
        date_from, date_to = date_to, date_from
    return date_from, date_to, False


def _build_report_context(request):
    # Фильтры и сводные данные собираются один раз для HTML-страницы и CSV-экспорта.
    date_from, date_to, period_all = _report_period(request)
    today = timezone.localdate()

    station_id = (request.GET.get('station') or '').strip()
    fuel_id = (request.GET.get('fuel') or '').strip()
    if not station_id.isdigit():
        station_id = ''
    if not fuel_id.isdigit():
        fuel_id = ''

    tanks_qs = Tank.objects.select_related('station', 'fuel')
    deliveries_qs = Delivery.objects.select_related(
        'tank', 'tank__station', 'tank__fuel', 'supplier'
    )
    sales_qs = Sale.objects.select_related('tank', 'tank__station', 'tank__fuel')
    trips_qs = Trip.objects.select_related(
        'tank', 'tank__station', 'tank__fuel', 'truck', 'driver'
    )

    if station_id:
        tanks_qs = tanks_qs.filter(station_id=station_id)
        deliveries_qs = deliveries_qs.filter(tank__station_id=station_id)
        sales_qs = sales_qs.filter(tank__station_id=station_id)
        trips_qs = trips_qs.filter(tank__station_id=station_id)
    if fuel_id:
        tanks_qs = tanks_qs.filter(fuel_id=fuel_id)
        deliveries_qs = deliveries_qs.filter(tank__fuel_id=fuel_id)
        sales_qs = sales_qs.filter(tank__fuel_id=fuel_id)
        trips_qs = trips_qs.filter(tank__fuel_id=fuel_id)

    if date_from:
        deliveries_qs = deliveries_qs.filter(doc_date__date__gte=date_from)
        sales_qs = sales_qs.filter(sale_date__date__gte=date_from)
        trips_qs = trips_qs.filter(created_at__date__gte=date_from)
    if date_to:
        deliveries_qs = deliveries_qs.filter(doc_date__date__lte=date_to)
        sales_qs = sales_qs.filter(sale_date__date__lte=date_to)
        trips_qs = trips_qs.filter(created_at__date__lte=date_to)

    tanks = list(tanks_qs)
    deliveries = list(deliveries_qs)
    sales = list(sales_qs)
    trips = list(trips_qs)

    # ---------- Сводные показатели ----------
    total_in = sum(d.effective_volume for d in deliveries)
    total_out = sum(s.volume for s in sales)
    current_stock = sum(t.current_level for t in tanks)
    total_capacity = sum(t.capacity for t in tanks)
    fill_percent = (current_stock / total_capacity * 100) if total_capacity else 0.0
    low_tanks = sum(1 for t in tanks if t.is_low)

    purchase_amount = sum(d.effective_volume * d.tank.fuel.price_in for d in deliveries)
    revenue_amount = sum(s.volume * s.tank.fuel.price_out for s in sales)
    margin_amount = revenue_amount - purchase_amount
    avg_delivery = (total_in / len(deliveries)) if deliveries else 0.0
    avg_sale = (total_out / len(sales)) if sales else 0.0

    discrepancy_deliveries = [d for d in deliveries if d.discrepancy_act]
    discrepancy_ttn = sum(d.volume for d in discrepancy_deliveries)
    discrepancy_actual = sum(d.effective_volume for d in discrepancy_deliveries)
    discrepancy_diff = discrepancy_actual - discrepancy_ttn

    # ---------- Разрезы ----------
    fuel_rows = {
        f.id: {
            'fuel': f, 'tanks': 0, 'capacity': 0.0, 'stock': 0.0, 'low': 0,
            'in': 0.0, 'in_amount': 0.0, 'out': 0.0, 'out_amount': 0.0,
            'deliveries': 0, 'sales': 0,
        }
        for f in Fuel.objects.order_by('brand')
    }
    station_rows = {
        s.id: {
            'station': s, 'tanks': 0, 'capacity': 0.0, 'stock': 0.0, 'low': 0,
            'in': 0.0, 'in_amount': 0.0, 'out': 0.0, 'out_amount': 0.0,
            'deliveries': 0, 'sales': 0,
        }
        for s in Station.objects.order_by('name')
    }
    supplier_rows = {
        s.id: {'supplier': s, 'deliveries': 0, 'volume': 0.0, 'amount': 0.0}
        for s in Supplier.objects.order_by('name')
    }
    payment_rows = {
        key: {'payment': label, 'count': 0, 'volume': 0.0, 'amount': 0.0}
        for key, label in Sale.PAYMENT_CHOICES
    }
    trip_rows = {
        key: {'status': label, 'count': 0, 'planned': 0.0, 'actual': 0.0, 'delayed': 0}
        for key, label in Trip.STATUS_CHOICES
    }
    driver_rows = {}
    truck_rows = {}

    for tank in tanks:
        for rows, key in ((fuel_rows, tank.fuel_id), (station_rows, tank.station_id)):
            row = rows[key]
            row['tanks'] += 1
            row['capacity'] += tank.capacity
            row['stock'] += tank.current_level
            if tank.is_low:
                row['low'] += 1

    for d in deliveries:
        volume = d.effective_volume
        amount = volume * d.tank.fuel.price_in
        for rows, key in ((fuel_rows, d.tank.fuel_id), (station_rows, d.tank.station_id)):
            row = rows[key]
            row['in'] += volume
            row['in_amount'] += amount
            row['deliveries'] += 1
        supplier_row = supplier_rows[d.supplier_id]
        supplier_row['deliveries'] += 1
        supplier_row['volume'] += volume
        supplier_row['amount'] += amount

    for s in sales:
        amount = s.volume * s.tank.fuel.price_out
        for rows, key in ((fuel_rows, s.tank.fuel_id), (station_rows, s.tank.station_id)):
            row = rows[key]
            row['out'] += s.volume
            row['out_amount'] += amount
            row['sales'] += 1
        payment_row = payment_rows[s.payment]
        payment_row['count'] += 1
        payment_row['volume'] += s.volume
        payment_row['amount'] += s.volume * s.tank.fuel.price_out

    for t in trips:
        row = trip_rows[t.status]
        row['count'] += 1
        row['planned'] += t.planned_volume or 0
        row['actual'] += t.actual_volume or 0
        if t.status == 'delayed':
            row['delayed'] += 1

        driver_row = driver_rows.setdefault(
            t.driver_id,
            {'driver': t.driver, 'trips': 0, 'planned': 0.0, 'actual': 0.0, 'delayed': 0},
        )
        driver_row['trips'] += 1
        driver_row['planned'] += t.planned_volume or 0
        driver_row['actual'] += t.actual_volume or 0
        if t.status == 'delayed':
            driver_row['delayed'] += 1

        truck_row = truck_rows.setdefault(
            t.truck_id,
            {'truck': t.truck, 'trips': 0, 'planned': 0.0, 'actual': 0.0, 'delayed': 0},
        )
        truck_row['trips'] += 1
        truck_row['planned'] += t.planned_volume or 0
        truck_row['actual'] += t.actual_volume or 0
        if t.status == 'delayed':
            truck_row['delayed'] += 1

    fuel_rows = [
        row for row in fuel_rows.values()
        if row['tanks'] or row['in'] or row['out']
    ]
    fuel_rows.sort(key=lambda row: row['fuel'].brand)
    station_rows = [
        row for row in station_rows.values()
        if row['tanks'] or row['in'] or row['out']
    ]
    station_rows.sort(key=lambda row: row['station'].name)
    supplier_rows = [
        row for row in supplier_rows.values()
        if row['deliveries'] or row['volume']
    ]
    supplier_rows.sort(key=lambda row: row['volume'], reverse=True)
    payment_rows = list(payment_rows.values())
    trip_rows = list(trip_rows.values())

    for row in fuel_rows:
        row['margin'] = row['out_amount'] - row['in_amount']
        row['fill_percent'] = (row['stock'] / row['capacity'] * 100) if row['capacity'] else 0.0
    for row in station_rows:
        row['margin'] = row['out_amount'] - row['in_amount']
        row['fill_percent'] = (row['stock'] / row['capacity'] * 100) if row['capacity'] else 0.0
    for row in payment_rows:
        row['share'] = (row['amount'] / revenue_amount * 100) if revenue_amount else 0.0
    driver_rows = sorted(
        driver_rows.values(), key=lambda row: (row['actual'], row['trips']), reverse=True
    )[:10]
    truck_rows = sorted(
        truck_rows.values(), key=lambda row: (row['actual'], row['trips']), reverse=True
    )[:10]
    discrepancy_rows = sorted(
        discrepancy_deliveries, key=lambda d: d.doc_date, reverse=True
    )[:20]

    # ---------- Данные для графиков ----------
    if date_from and date_to:
        chart_to = date_to
        chart_from = max(date_from, date_to - timedelta(days=119))
        chart_note = (
            'за выбранный период'
            if chart_from == date_from
            else 'последние 120 дней выбранного периода'
        )
    else:
        chart_from, chart_to = today - timedelta(days=29), today
        chart_note = 'за последние 30 дней'

    chart_days = []
    chart_in = []
    chart_out = []
    day = chart_from
    while day <= chart_to:
        chart_days.append(day.strftime('%d.%m'))
        chart_in.append(round(sum(
            d.effective_volume for d in deliveries
            if timezone.localtime(d.doc_date).date() == day
        ), 1))
        chart_out.append(round(sum(
            s.volume for s in sales
            if timezone.localtime(s.sale_date).date() == day
        ), 1))
        day += timedelta(days=1)

    chart_fuel_labels = [row['fuel'].brand for row in fuel_rows]
    chart_fuel_in = [round(row['in'], 1) for row in fuel_rows]
    chart_fuel_out = [round(row['out'], 1) for row in fuel_rows]
    chart_payment_labels = [row['payment'] for row in payment_rows]
    chart_payment_values = [round(row['amount'], 2) for row in payment_rows]

    return {
        'date_from': date_from,
        'date_to': date_to,
        'period_all': period_all,
        'station_id': station_id,
        'fuel_id': fuel_id,
        'stations': Station.objects.order_by('name'),
        'fuels': Fuel.objects.order_by('brand'),
        'total_in': total_in,
        'total_out': total_out,
        'current_stock': current_stock,
        'total_capacity': total_capacity,
        'fill_percent': fill_percent,
        'low_tanks': low_tanks,
        'total_tanks': len(tanks),
        'total_deliveries': len(deliveries),
        'total_sales': len(sales),
        'total_trips': len(trips),
        'purchase_amount': purchase_amount,
        'revenue_amount': revenue_amount,
        'margin_amount': margin_amount,
        'avg_delivery': avg_delivery,
        'avg_sale': avg_sale,
        'discrepancy_count': len(discrepancy_deliveries),
        'discrepancy_ttn': discrepancy_ttn,
        'discrepancy_actual': discrepancy_actual,
        'discrepancy_diff': discrepancy_diff,
        'fuel_rows': fuel_rows,
        'station_rows': station_rows,
        'supplier_rows': supplier_rows,
        'payment_rows': payment_rows,
        'trip_rows': trip_rows,
        'driver_rows': driver_rows,
        'truck_rows': truck_rows,
        'discrepancy_rows': discrepancy_rows,
        'chart_days': chart_days,
        'chart_in': chart_in,
        'chart_out': chart_out,
        'chart_note': chart_note,
        'chart_fuel_labels': chart_fuel_labels,
        'chart_fuel_in': chart_fuel_in,
        'chart_fuel_out': chart_fuel_out,
        'chart_payment_labels': chart_payment_labels,
        'chart_payment_values': chart_payment_values,
        'querystring': request.GET.urlencode(),
    }


@role_required('Директор', 'Бухгалтер')
def report(request):
    return render(request, 'report.html', _build_report_context(request))


@role_required('Директор', 'Бухгалтер')
def report_export(request):
    data = _build_report_context(request)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    filename = f'report_{timezone.localdate():%Y%m%d}.csv'
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response.write('\ufeff')

    writer = csv.writer(response, delimiter=';')
    period = (
        f"{data['date_from']:%d.%m.%Y} — {data['date_to']:%d.%m.%Y}"
        if data['date_from'] and data['date_to'] else 'всё время'
    )

    writer.writerow(['Сводный отчёт по движению топлива'])
    writer.writerow(['Период', period])
    filter_labels = []
    if data['station_id']:
        station = Station.objects.filter(pk=data['station_id']).first()
        if station:
            filter_labels.append(f'АЗС: {station.name}')
    if data['fuel_id']:
        fuel = Fuel.objects.filter(pk=data['fuel_id']).first()
        if fuel:
            filter_labels.append(f'Марка: {fuel.brand}')
    writer.writerow(['Фильтры', '; '.join(filter_labels) or 'все'])
    writer.writerow([])
    writer.writerow(['Показатель', 'Значение'])
    writer.writerow(['Поступило, л', round(data['total_in'], 2)])
    writer.writerow(['Продано, л', round(data['total_out'], 2)])
    writer.writerow(['Текущий остаток, л', round(data['current_stock'], 2)])
    writer.writerow(['Заполненность, %', round(data['fill_percent'], 1)])
    writer.writerow(['Поставок', data['total_deliveries']])
    writer.writerow(['Продаж', data['total_sales']])
    writer.writerow(['Средняя поставка, л', round(data['avg_delivery'], 1)])
    writer.writerow(['Средняя продажа, л', round(data['avg_sale'], 1)])
    writer.writerow(['Оценка закупки, руб.', round(data['purchase_amount'], 2)])
    writer.writerow(['Оценка выручки, руб.', round(data['revenue_amount'], 2)])
    writer.writerow(['Оценка маржи, руб.', round(data['margin_amount'], 2)])
    writer.writerow(['Расхождений, шт.', data['discrepancy_count']])
    writer.writerow(['Расхождение, л', round(data['discrepancy_diff'], 2)])

    writer.writerow([])
    writer.writerow(['По маркам топлива'])
    writer.writerow([
        'Марка', 'Резервуаров', 'Поступило, л', 'Продано, л',
        'Остаток, л', 'Заполненность, %', 'Закупка, руб.', 'Выручка, руб.', 'Маржа, руб.',
    ])
    for row in data['fuel_rows']:
        writer.writerow([
            row['fuel'].brand, row['tanks'], round(row['in'], 2), round(row['out'], 2),
            round(row['stock'], 2), round(row['fill_percent'], 1),
            round(row['in_amount'], 2), round(row['out_amount'], 2), round(row['margin'], 2),
        ])

    writer.writerow([])
    writer.writerow(['По АЗС'])
    writer.writerow([
        'АЗС', 'Резервуаров', 'Поступило, л', 'Продано, л',
        'Остаток, л', 'Заполненность, %', 'Ниже минимума', 'Выручка, руб.', 'Маржа, руб.',
    ])
    for row in data['station_rows']:
        writer.writerow([
            row['station'].name, row['tanks'], round(row['in'], 2), round(row['out'], 2),
            round(row['stock'], 2), round(row['fill_percent'], 1), row['low'],
            round(row['out_amount'], 2), round(row['margin'], 2),
        ])

    writer.writerow([])
    writer.writerow(['По поставщикам'])
    writer.writerow(['Поставщик', 'Поставок', 'Объём, л', 'Сумма, руб.'])
    for row in data['supplier_rows']:
        writer.writerow([
            row['supplier'].name, row['deliveries'], round(row['volume'], 2),
            round(row['amount'], 2),
        ])

    writer.writerow([])
    writer.writerow(['По способам оплаты'])
    writer.writerow(['Способ оплаты', 'Продаж', 'Объём, л', 'Сумма, руб.', 'Доля, %'])
    for row in data['payment_rows']:
        writer.writerow([
            row['payment'], row['count'], round(row['volume'], 2), round(row['amount'], 2),
            round(row['share'], 1),
        ])

    writer.writerow([])
    writer.writerow(['По статусам рейсов'])
    writer.writerow(['Статус', 'Рейсов', 'План, л', 'Факт, л', 'Задержки'])
    for row in data['trip_rows']:
        writer.writerow([
            row['status'], row['count'], round(row['planned'], 2),
            round(row['actual'], 2), row['delayed'],
        ])

    writer.writerow([])
    writer.writerow(['По водителям (топ-10)'])
    writer.writerow(['Водитель', 'Рейсов', 'План, л', 'Факт, л', 'Задержки'])
    for row in data['driver_rows']:
        writer.writerow([
            row['driver'].full_name, row['trips'], round(row['planned'], 2),
            round(row['actual'], 2), row['delayed'],
        ])

    writer.writerow([])
    writer.writerow(['По бензовозам (топ-10)'])
    writer.writerow(['Бензовоз', 'Рейсов', 'План, л', 'Факт, л', 'Задержки'])
    for row in data['truck_rows']:
        writer.writerow([
            row['truck'].plate_number, row['trips'], round(row['planned'], 2),
            round(row['actual'], 2), row['delayed'],
        ])

    writer.writerow([])
    writer.writerow(['Расхождения при приёмке'])
    writer.writerow([
        'ТТН', 'Поставщик', 'Резервуар', 'По ТТН, л', 'Факт, л', 'Разница, л', 'Примечания',
    ])
    for d in data['discrepancy_rows']:
        writer.writerow([
            d.doc_number, d.supplier.name, str(d.tank), round(d.volume, 2),
            round(d.effective_volume, 2), round(d.effective_volume - d.volume, 2),
            d.discrepancy_notes,
        ])

    return response


@role_required('Директор', 'Логист')
def drivers(request):
    form = DriverForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Водитель сохранен.')
        return redirect('drivers')
    items = Driver.objects.all()
    return render(request, 'drivers.html', {'form': form, 'items': items})


@role_required('Директор', 'Логист')
def trucks(request):
    form = TankerTruckForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Бензовоз сохранен.')
        return redirect('trucks')
    items = TankerTruck.objects.all()
    return render(request, 'trucks.html', {'form': form, 'items': items})


@role_required('Директор', 'Логист')
def trips(request):
    form = TripForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Рейс назначен.')
        return redirect('trips')
    items = Trip.objects.select_related('tank', 'truck', 'driver').order_by('-created_at')[:50]
    return render(request, 'trips.html', {'form': form, 'items': items})


@role_required('Директор', 'Бухгалтер', 'Оператор АЗС')
def sensors(request):
    form = SensorReadingForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        reading = form.save()
        # Новый замер отражает текущий уровень в резервуаре
        tank = reading.tank
        tank.current_level = max(0.0, min(reading.level, tank.capacity))
        tank.save(update_fields=['current_level'])
        messages.success(request, f'Замер сохранен, уровень резервуара обновлен: {tank.current_level:.0f} л.')
        return redirect('sensors')
    items = SensorReading.objects.select_related('tank').all()[:50]
    return render(request, 'sensors.html', {'form': form, 'items': items})


# ---------- AJAX удаление (только директор) ----------
@require_POST
@login_required
def delete_delivery(request, pk):
    return _delete_json(request, Delivery, pk)


@require_POST
@login_required
def delete_sale(request, pk):
    return _delete_json(request, Sale, pk)


@require_POST
@login_required
def delete_card(request, pk):
    return _delete_json(request, FuelCard, pk)


@require_POST
@login_required
def delete_driver(request, pk):
    return _delete_json(request, Driver, pk)


@require_POST
@login_required
def delete_truck(request, pk):
    return _delete_json(request, TankerTruck, pk)


@require_POST
@login_required
def delete_trip(request, pk):
    return _delete_json(request, Trip, pk)


@require_POST
@login_required
def delete_sensor(request, pk):
    return _delete_json(request, SensorReading, pk)


# ---------- AJAX смена статуса (директор и логист) ----------
@require_POST
@login_required
def toggle_truck(request, pk):
    if not _has_role(request.user, ('Директор', 'Логист')):
        return JsonResponse({'error': 'Недостаточно прав'}, status=403)
    obj = get_object_or_404(TankerTruck, pk=pk)
    obj.is_active = not obj.is_active
    obj.save(update_fields=['is_active'])
    return JsonResponse({'ok': True, 'is_active': obj.is_active})


@require_POST
@login_required
def toggle_driver(request, pk):
    if not _has_role(request.user, ('Директор', 'Логист')):
        return JsonResponse({'error': 'Недостаточно прав'}, status=403)
    obj = get_object_or_404(Driver, pk=pk)
    obj.is_active = not obj.is_active
    obj.save(update_fields=['is_active'])
    return JsonResponse({'ok': True, 'is_active': obj.is_active})


@require_POST
@login_required
def set_trip_status(request, pk):
    if not _has_role(request.user, ('Директор', 'Логист')):
        return JsonResponse({'error': 'Недостаточно прав'}, status=403)
    obj = get_object_or_404(Trip, pk=pk)
    new_status = request.POST.get('status')
    if new_status in dict(Trip.STATUS_CHOICES):
        obj.status = new_status
        obj.save(update_fields=['status', 'completed_at'])
        return JsonResponse({'ok': True, 'status': obj.status, 'status_display': obj.get_status_display()})
    return JsonResponse({'error': 'Неверный статус'}, status=400)
