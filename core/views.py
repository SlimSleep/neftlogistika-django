from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Tank, Delivery, Sale, FuelCard, Driver, TankerTruck, Trip, SensorReading
from .forms import DeliveryForm, SaleForm, FuelCardForm, DriverForm, TankerTruckForm, TripForm, SensorReadingForm


def _has_role(user, roles):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name__in=roles).exists()


def role_required(*roles):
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


@role_required('Директор', 'Бухгалтер')
def report(request):
    total_in = (
        Delivery.objects
        .annotate(effective=Coalesce('actual_volume', 'volume'))
        .aggregate(total=Sum('effective'))['total'] or 0
    )
    total_out = Sale.objects.aggregate(total=Sum('volume'))['total'] or 0
    current_stock = sum(t.current_level for t in Tank.objects.all())
    return render(request, 'report.html', {
        'total_in': total_in,
        'total_out': total_out,
        'current_stock': current_stock,
    })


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
