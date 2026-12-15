import os
import random
import sys
from datetime import timedelta

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'neftlogistika.settings')
django.setup()

from django.contrib.auth.models import User, Group
from django.utils import timezone

from core.models import (
    Fuel, Station, Tank, Supplier, Delivery, Sale, FuelCard,
    Driver, TankerTruck, Trip, SensorReading,
)

# Фиксированный seed и фиксированное число элементов делают демо-набор повторяемым.
RESET = '--reset' in sys.argv
random.seed(20261214)
now = timezone.now()

OPERATORS = [
    'Оператор АЗС №1',
    'Оператор АЗС №2',
    'Оператор АЗС №3',
    'Оператор АЗС №4',
]

GPS_POINTS = [
    'МКАД, 45-й км',
    'Трасса М4, 120 км от Москвы',
    'Подольск, подъезд к промзоне',
    'Варшавское шоссе, 170',
    'Химки, ул. Заводская',
    'Борисовские пруды',
    'Нефтебаза, ожидание погрузки',
    'АЗС, слив завершён',
    'МКАД, 72-й км',
    'Трасса М7, 35 км',
]


def ensure_groups_and_users():
    for name in ['Директор', 'Логист', 'Оператор АЗС', 'Бухгалтер']:
        Group.objects.get_or_create(name=name)

    users = [
        ('admin', 'admin123', 'Директор', True),
        ('logist', 'logist123', 'Логист', False),
        ('operator', 'oper123', 'Оператор АЗС', False),
        ('buhgalter', 'buh123', 'Бухгалтер', False),
    ]
    for username, password, group_name, is_super in users:
        u, created = User.objects.get_or_create(username=username)
        if created:
            u.set_password(password)
            u.is_superuser = is_super
            u.is_staff = is_super
            u.save()
            print(f'Создан пользователь: {username} / {password} / {group_name}')
        u.groups.add(Group.objects.get(name=group_name))


def reset_demo_data():
    # Порядок удаления учитывает связи моделей; справочники и операции очищаются вместе.
    SensorReading.objects.all().delete()
    Trip.objects.all().delete()
    Sale.objects.all().delete()
    Delivery.objects.all().delete()
    FuelCard.objects.all().delete()
    Tank.objects.all().delete()
    TankerTruck.objects.all().delete()
    Driver.objects.all().delete()
    Supplier.objects.all().delete()
    Station.objects.all().delete()
    Fuel.objects.all().delete()
    print('Старые демо-данные удалены.')


def create_reference_data():
    fuel_specs = [
        ('АИ-92', 0.740, 52.0, 57.5),
        ('АИ-95', 0.750, 56.0, 61.5),
        ('АИ-98', 0.760, 62.0, 68.0),
        ('ДТ', 0.840, 58.0, 63.5),
        ('ДТ-Арктика', 0.835, 64.0, 70.0),
        ('АИ-100', 0.765, 68.0, 74.0),
    ]
    fuels = {}
    for brand, density, price_in, price_out in fuel_specs:
        fuel, _ = Fuel.objects.get_or_create(
            brand=brand,
            defaults={'density': density, 'price_in': price_in, 'price_out': price_out},
        )
        fuel.density = density
        fuel.price_in = price_in
        fuel.price_out = price_out
        fuel.save(update_fields=['density', 'price_in', 'price_out'])
        fuels[brand] = fuel

    station_specs = [
        ('АЗС №1', 'г. Москва, ул. Нефтяная, д. 10'),
        ('АЗС №2', 'Московская обл., г. Подольск, промзона «Южная», стр. 3'),
        ('АЗС №3', 'г. Москва, Варшавское шоссе, д. 170'),
        ('АЗС №4', 'г. Москва, ул. Академика Королёва, д. 12'),
        ('АЗС №5', 'Московская обл., г. Химки, ул. Заводская, д. 7'),
        ('АЗС №6', 'г. Москва, ул. Борисовские пруды, д. 22'),
    ]
    stations = []
    for name, address in station_specs:
        station, _ = Station.objects.get_or_create(name=name, defaults={'address': address})
        station.address = address
        station.save(update_fields=['address'])
        stations.append(station)

    supplier_specs = [
        ('ООО «НПЗ-Восток»', '7701234567'),
        ('ООО «Нефтебаза-Запад»', '7707654321'),
        ('АО «ТопливоТрейд»', '7712345678'),
        ('ООО «ГазПетрол»', '7723456789'),
        ('ООО «НефтеСнаб»', '7734567890'),
        ('АО «Московский НПЗ»', '7745678901'),
        ('ООО «РегионТопливо»', '7756789012'),
        ('ООО «АрктикОйл»', '7767890123'),
    ]
    suppliers = []
    for name, inn in supplier_specs:
        supplier, _ = Supplier.objects.get_or_create(name=name, defaults={'inn': inn})
        supplier.inn = inn
        supplier.save(update_fields=['inn'])
        suppliers.append(supplier)

    tank_specs = [
        (0, 'АИ-92', 50000, 5000, 'DAT-01'),
        (0, 'АИ-95', 40000, 4000, 'DAT-02'),
        (1, 'АИ-92', 40000, 4000, 'DAT-03'),
        (1, 'ДТ', 30000, 3000, 'DAT-04'),
        (2, 'АИ-95', 50000, 5000, 'DAT-05'),
        (2, 'АИ-98', 30000, 3000, 'DAT-06'),
        (3, 'АИ-92', 40000, 4000, 'DAT-07'),
        (3, 'ДТ', 50000, 5000, 'DAT-08'),
        (4, 'АИ-95', 30000, 3000, 'DAT-09'),
        (4, 'ДТ-Арктика', 40000, 4000, 'DAT-10'),
        (5, 'АИ-98', 30000, 3000, 'DAT-11'),
        (5, 'АИ-100', 40000, 4000, 'DAT-12'),
    ]
    tanks = []
    for station_idx, fuel_brand, capacity, min_level, sensor_id in tank_specs:
        tank, _ = Tank.objects.get_or_create(
            station=stations[station_idx],
            fuel=fuels[fuel_brand],
            defaults={
                'capacity': capacity,
                'current_level': capacity * 0.4,
                'min_level': min_level,
                'sensor_id': sensor_id,
            },
        )
        tank.capacity = capacity
        tank.current_level = capacity * 0.4
        tank.min_level = min_level
        tank.sensor_id = sensor_id
        tank.save(update_fields=['capacity', 'current_level', 'min_level', 'sensor_id'])
        tanks.append(tank)

    card_specs = [
        ('1111-2222', 'ООО «ТрансЛогистик»', 500000, 500000),
        ('3333-4444', 'ИП Петров', 250000, 250000),
        ('5555-6666', 'ООО «ЛогистикаПлюс»', 300000, 300000),
        ('7777-8888', 'ООО «СтройГаз»', 400000, 400000),
        ('9999-0000', 'ООО «АвтоПарк»', 200000, 200000),
        ('2222-3333', 'ИП Сидорова', 150000, 150000),
        ('4444-5555', 'ООО «МегаТранс»', 350000, 350000),
        ('6666-7777', 'ООО «СеверСнаб»', 180000, 180000),
        ('1010-2020', 'ООО «КаргоЛайн»', 260000, 260000),
        ('3030-4040', 'ООО «ТехноСервис»', 120000, 120000),
    ]
    cards = []
    for number, client, limit_amount, balance in card_specs:
        card, _ = FuelCard.objects.get_or_create(
            number=number,
            defaults={'client': client, 'limit_amount': limit_amount, 'balance': balance},
        )
        cards.append(card)

    driver_specs = [
        ('Иванов Алексей Петрович', '123456', '+79001112233', True),
        ('Сидоров Дмитрий Владимирович', '654321', '+79004445566', True),
        ('Кузнецов Михаил Сергеевич', '789012', '+79007778899', True),
        ('Смирнов Андрей Николаевич', '112233', '+79002223344', True),
        ('Попов Сергей Иванович', '445566', '+79005556677', True),
        ('Волков Павел Андреевич', '778899', '+79008889900', True),
        ('Морозов Илья Дмитриевич', '223344', '+79003334455', True),
        ('Фёдоров Никита Олегович', '556677', '+79006667788', True),
        ('Егоров Артём Викторович', '889900', '+79009990011', True),
        ('Орлов Денис Сергеевич', '334455', '+79004441122', False),
    ]
    drivers = []
    for full_name, license_number, phone, is_active in driver_specs:
        driver, _ = Driver.objects.get_or_create(
            full_name=full_name,
            defaults={'license_number': license_number, 'phone': phone, 'is_active': is_active},
        )
        drivers.append(driver)

    truck_specs = [
        ('А123БВ77', 30000, True),
        ('В456КМ99', 25000, True),
        ('С789ХХ199', 20000, True),
        ('Е012ОР77', 28000, True),
        ('К345МН50', 26000, True),
        ('М678РС77', 32000, True),
        ('Н901ТУ99', 24000, True),
        ('Р234УФ199', 22000, False),
    ]
    trucks = []
    for plate_number, capacity, is_active in truck_specs:
        truck, _ = TankerTruck.objects.get_or_create(
            plate_number=plate_number,
            defaults={'capacity': capacity, 'is_active': is_active},
        )
        trucks.append(truck)

    return fuels, stations, suppliers, tanks, cards, drivers, trucks


def _make_delivery(tank, suppliers, number, when):
    free_space = tank.capacity - tank.current_level
    if free_space < 500:
        return False

    volume = random.randint(2000, 4000)
    if volume > free_space:
        volume = int(free_space)
    if volume < 500:
        return False

    actual = volume
    discrepancy_act = False
    notes = ''
    if random.random() < 0.08:
        loss = random.randint(30, 200)
        actual = max(0, volume - loss)
        discrepancy_act = True
        notes = f'Расхождение {loss} л. Акт о расхождении оформлен.'

    Delivery.objects.create(
        tank=tank,
        supplier=random.choice(suppliers),
        doc_number=f'ТТН-{number:06d}',
        volume=volume,
        actual_volume=actual,
        density=round(tank.fuel.density + random.uniform(-0.004, 0.004), 3),
        temperature=round(random.uniform(15, 30), 1),
        discrepancy_act=discrepancy_act,
        discrepancy_notes=notes,
        doc_date=when,
    )
    return True


def _make_sale(tank, when):
    if tank.current_level < 300:
        return False

    volume = random.randint(800, 1500)
    if volume > tank.current_level - 200:
        volume = int(tank.current_level * 0.4)
    if volume < 100:
        return False

    payment = random.choices(
        ['Наличные', 'Банковская карта', 'Топливная карта'],
        weights=[45, 25, 30],
    )[0]
    card_number = ''
    if payment == 'Топливная карта':
        card = (
            FuelCard.objects
            .filter(balance__gte=volume * tank.fuel.price_out)
            .order_by('?')
            .first()
        )
        if card:
            card_number = card.number
        else:
            payment = 'Наличные'

    Sale.objects.create(
        tank=tank,
        volume=volume,
        payment=payment,
        card_number=card_number,
        operator=random.choice(OPERATORS),
        sale_date=when,
    )
    return True


def create_operations(tanks, suppliers):
    delivery_count = 0
    sale_count = 0

    for tank_idx, tank in enumerate(tanks):
        sales_per_tank = 17 if tank_idx < 8 else 16
        events = []
        for _ in range(10):
            events.append((
                'delivery',
                now - timedelta(
                    days=random.randint(0, 59),
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59),
                ),
            ))
        for _ in range(sales_per_tank):
            events.append((
                'sale',
                now - timedelta(
                    days=random.randint(0, 59),
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59),
                ),
            ))
        events.sort(key=lambda item: item[1])

        for kind, when in events:
            tank.refresh_from_db(fields=['current_level'])
            if kind == 'delivery':
                if _make_delivery(tank, suppliers, delivery_count + 1, when):
                    delivery_count += 1
            else:
                if _make_sale(tank, when):
                    sale_count += 1

    # Добираем объёмы, если часть событий не поместилась в резервуар.
    attempts = 0
    while delivery_count < 120 and attempts < 500:
        attempts += 1
        tank = random.choice(tanks)
        tank.refresh_from_db(fields=['current_level'])
        if _make_delivery(
            tank, suppliers, delivery_count + 1,
            now - timedelta(days=random.randint(0, 59), hours=random.randint(0, 23)),
        ):
            delivery_count += 1

    attempts = 0
    while sale_count < 200 and attempts < 500:
        attempts += 1
        tank = random.choice(tanks)
        tank.refresh_from_db(fields=['current_level'])
        if _make_sale(
            tank,
            now - timedelta(days=random.randint(0, 59), hours=random.randint(0, 23)),
        ):
            sale_count += 1

    # Два резервуара специально оставляем ниже минимума для демонстрации индикации.
    for tank in tanks[:2]:
        tank.refresh_from_db(fields=['current_level'])
        target = max(tank.min_level * 0.6, 500)
        if tank.current_level > target:
            volume = int(tank.current_level - target)
            if volume > 0:
                Sale.objects.create(
                    tank=tank,
                    volume=volume,
                    payment='Наличные',
                    card_number='',
                    operator=random.choice(OPERATORS),
                    sale_date=now - timedelta(hours=2),
                )
                sale_count += 1

    return delivery_count, sale_count


def create_trips(tanks, drivers, trucks):
    statuses = (
        ['completed'] * 6
        + ['delivered'] * 2
        + ['in_progress'] * 1
        + ['planned'] * 1
        + ['delayed'] * 1
    )
    count = 0
    for _ in range(60):
        tank = random.choice(tanks)
        truck = random.choice(trucks)
        driver = random.choice(drivers)
        planned = random.randint(3000, 8000)
        status = random.choice(statuses)
        actual = (
            round(planned * random.uniform(0.95, 1.0), 0)
            if status in ('delivered', 'completed')
            else None
        )
        delay = (
            random.randint(30, 120)
            if status == 'delayed'
            else random.choice([0, 0, 0, 5, 10, 15])
        )
        created_at = now - timedelta(
            days=random.randint(0, 29),
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59),
        )
        completed_at = (
            created_at + timedelta(hours=random.randint(1, 4))
            if status in ('delivered', 'completed')
            else None
        )
        Trip.objects.create(
            tank=tank,
            truck=truck,
            driver=driver,
            planned_volume=planned,
            actual_volume=actual,
            status=status,
            gps_location=random.choice(GPS_POINTS),
            delay_minutes=delay,
            created_at=created_at,
            completed_at=completed_at,
        )
        count += 1
    return count


def create_sensor_readings(tanks):
    count = 0
    for tank in tanks:
        for _ in range(20):
            SensorReading.objects.create(
                tank=tank,
                level=random.randint(int(tank.min_level), int(tank.capacity)),
                temperature=round(random.uniform(15, 30), 1),
                recorded_at=now - timedelta(
                    days=random.randint(0, 59),
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59),
                ),
                is_manual=random.random() < 0.2,
            )
            count += 1
        tank.refresh_from_db(fields=['current_level'])
        SensorReading.objects.create(
            tank=tank,
            level=tank.current_level,
            temperature=round(random.uniform(18, 26), 1),
            recorded_at=now - timedelta(hours=1),
            is_manual=False,
        )
        count += 1
    return count


def print_counts():
    total = (
        User.objects.count() + Fuel.objects.count() + Station.objects.count()
        + Tank.objects.count() + Supplier.objects.count() + Delivery.objects.count()
        + Sale.objects.count() + FuelCard.objects.count() + Driver.objects.count()
        + TankerTruck.objects.count() + Trip.objects.count() + SensorReading.objects.count()
    )
    print()
    print('✓ Тестовые данные готовы!')
    print(f'  Пользователи: {User.objects.count()}')
    print(f'  Топлива: {Fuel.objects.count()}')
    print(f'  АЗС: {Station.objects.count()}')
    print(f'  Резервуары: {Tank.objects.count()}')
    print(f'  Поставщики: {Supplier.objects.count()}')
    print(f'  Поставки: {Delivery.objects.count()}')
    print(f'  Продажи: {Sale.objects.count()}')
    print(f'  Топливные карты: {FuelCard.objects.count()}')
    print(f'  Водители: {Driver.objects.count()}')
    print(f'  Бензовозы: {TankerTruck.objects.count()}')
    print(f'  Рейсы: {Trip.objects.count()}')
    print(f'  Показания датчиков: {SensorReading.objects.count()}')
    print(f'  Всего записей: {total}')
    print()
    print('Логины: admin/admin123, logist/logist123, operator/oper123, buhgalter/buh123')


def main():
    ensure_groups_and_users()

    if RESET:
        reset_demo_data()

    if Delivery.objects.exists() or Sale.objects.exists() or Trip.objects.exists():
        print('Демо-данные уже есть — генерация пропущена.')
        print('Чтобы пересоздать набор: python seed_data.py --reset')
        print_counts()
        return

    fuels, stations, suppliers, tanks, cards, drivers, trucks = create_reference_data()
    delivery_count, sale_count = create_operations(tanks, suppliers)
    trip_count = create_trips(tanks, drivers, trucks)
    sensor_count = create_sensor_readings(tanks)
    print(
        f'Создано: поставок {delivery_count}, продаж {sale_count}, '
        f'рейсов {trip_count}, замеров {sensor_count}.'
    )
    print_counts()


if __name__ == '__main__':
    main()
