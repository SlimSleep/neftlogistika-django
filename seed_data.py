import os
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

# ---------- Группы ----------
for name in ['Директор', 'Логист', 'Оператор АЗС', 'Бухгалтер']:
    Group.objects.get_or_create(name=name)

# ---------- Пользователи ----------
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
        print(f'Создан: {username} / {password} / {group_name}')
    # Роль должна быть назначена даже для уже существующего пользователя
    u.groups.add(Group.objects.get(name=group_name))

# ---------- Топливо ----------
fuels = []
for brand, density, pin, pout in [
    ('АИ-92', 0.74, 50.0, 55.0),
    ('АИ-95', 0.75, 55.0, 60.0),
    ('ДТ', 0.84, 58.0, 63.0),
]:
    f, _ = Fuel.objects.get_or_create(
        brand=brand,
        defaults={'density': density, 'price_in': pin, 'price_out': pout},
    )
    fuels.append(f)
f92, f95, fdt = fuels

# ---------- АЗС ----------
s1, _ = Station.objects.get_or_create(name='АЗС №1', defaults={'address': 'г. Москва, ул. Нефтяная, д. 10'})
s2, _ = Station.objects.get_or_create(name='АЗС №2', defaults={'address': 'Московская обл., г. Подольск, стр. 3'})

# ---------- Поставщики ----------
sup1, _ = Supplier.objects.get_or_create(name='ООО НПЗ-Восток', defaults={'inn': '7701234567'})
sup2, _ = Supplier.objects.get_or_create(name='ООО Нефтебаза-Запад', defaults={'inn': '7707654321'})

# ---------- Резервуары (начальные уровни) ----------
tanks = []
for st, fu, cap, cur, mn, sensor in [
    (s1, f92, 50000, 12000, 5000, 'DAT-01'),
    (s1, f95, 40000, 8000, 4000, 'DAT-02'),
    (s2, f92, 30000, 6000, 3000, 'DAT-03'),
    (s2, fdt, 25000, 9000, 2500, 'DAT-04'),
]:
    t, _ = Tank.objects.get_or_create(station=st, fuel=fu, defaults={
        'capacity': cap, 'current_level': cur, 'min_level': mn, 'sensor_id': sensor,
    })
    tanks.append(t)

t1, t2, t3, t4 = tanks  # t1=АЗС1/92, t2=АЗС1/95, t3=АЗС2/92, t4=АЗС2/ДТ

# ---------- Топливные карты ----------
FuelCard.objects.get_or_create(number='1111-2222', defaults={'client': 'ООО Транс', 'limit_amount': 150000, 'balance': 150000})
FuelCard.objects.get_or_create(number='3333-4444', defaults={'client': 'ИП Петров', 'limit_amount': 80000, 'balance': 80000})
FuelCard.objects.get_or_create(number='5555-6666', defaults={'client': 'ООО ЛогистикаПлюс', 'limit_amount': 120000, 'balance': 120000})

# ---------- Водители ----------
d1, _ = Driver.objects.get_or_create(full_name='Иванов Алексей Петрович', defaults={'license_number': '123456', 'phone': '+79001112233', 'is_active': True})
d2, _ = Driver.objects.get_or_create(full_name='Сидоров Дмитрий Владимирович', defaults={'license_number': '654321', 'phone': '+79004445566', 'is_active': True})
d3, _ = Driver.objects.get_or_create(full_name='Кузнецов Михаил Сергеевич', defaults={'license_number': '789012', 'phone': '+79007778899', 'is_active': True})

# ---------- Бензовозы ----------
tr1, _ = TankerTruck.objects.get_or_create(plate_number='А123БВ77', defaults={'capacity': 30000, 'is_active': True})
tr2, _ = TankerTruck.objects.get_or_create(plate_number='В456КМ99', defaults={'capacity': 25000, 'is_active': True})
tr3, _ = TankerTruck.objects.get_or_create(plate_number='С789ХХ199', defaults={'capacity': 20000, 'is_active': True})

# ---------- Поставки (Delivery) ----------
if Delivery.objects.exists():
    print('Поставки уже существуют — пропускаем создание демо-поставок.')
else:
    # save() автоматически увеличит current_level резервуара
    Delivery.objects.create(
        tank=t1, supplier=sup1, doc_number='ТТН-001234', volume=8000, actual_volume=7950,
        density=0.742, temperature=22.5, discrepancy_act=True,
        discrepancy_notes='Недопоставка 50 л. Акт о расхождении оформлен.',
        doc_date=timezone.now() - timedelta(days=3),
    )
    Delivery.objects.create(
        tank=t2, supplier=sup1, doc_number='ТТН-001235', volume=5000, actual_volume=5000,
        density=0.748, temperature=21.0, discrepancy_act=False,
        doc_date=timezone.now() - timedelta(days=2),
    )
    Delivery.objects.create(
        tank=t3, supplier=sup2, doc_number='ТТН-001236', volume=6000, actual_volume=5900,
        density=0.738, temperature=23.2, discrepancy_act=True,
        discrepancy_notes='Расхождение 100 л. Акт оформлен.',
        doc_date=timezone.now() - timedelta(days=2),
    )
    Delivery.objects.create(
        tank=t4, supplier=sup2, doc_number='ТТН-001237', volume=4000, actual_volume=4000,
        density=0.838, temperature=20.5, discrepancy_act=False,
        doc_date=timezone.now() - timedelta(days=1),
    )
    Delivery.objects.create(
        tank=t1, supplier=sup1, doc_number='ТТН-001238', volume=7000, actual_volume=7000,
        density=0.740, temperature=24.0, discrepancy_act=False,
        doc_date=timezone.now() - timedelta(hours=12),
    )

# ---------- Продажи (Sale) ----------
if Sale.objects.exists():
    print('Продажи уже существуют — пропускаем создание демо-продаж.')
else:
    Sale.objects.create(
        tank=t1, volume=500, payment='Топливная карта', card_number='1111-2222',
        operator='Оператор АЗС №1', sale_date=timezone.now() - timedelta(days=3, hours=5),
    )
    Sale.objects.create(
        tank=t1, volume=300, payment='Наличные', card_number='',
        operator='Оператор АЗС №1', sale_date=timezone.now() - timedelta(days=3, hours=3),
    )
    Sale.objects.create(
        tank=t2, volume=400, payment='Наличные', card_number='',
        operator='Оператор АЗС №1', sale_date=timezone.now() - timedelta(days=2, hours=6),
    )
    Sale.objects.create(
        tank=t3, volume=300, payment='Топливная карта', card_number='3333-4444',
        operator='Оператор АЗС №2', sale_date=timezone.now() - timedelta(days=2, hours=4),
    )
    Sale.objects.create(
        tank=t4, volume=200, payment='Банковская карта', card_number='',
        operator='Оператор АЗС №2', sale_date=timezone.now() - timedelta(days=1, hours=8),
    )
    Sale.objects.create(
        tank=t1, volume=600, payment='Топливная карта', card_number='5555-6666',
        operator='Оператор АЗС №1', sale_date=timezone.now() - timedelta(hours=5),
    )
    Sale.objects.create(
        tank=t4, volume=150, payment='Наличные', card_number='',
        operator='Оператор АЗС №2', sale_date=timezone.now() - timedelta(hours=2),
    )

# ---------- Рейсы (Trip) ----------
if Trip.objects.exists():
    print('Рейсы уже существуют — пропускаем создание демо-рейсов.')
else:
    Trip.objects.create(
        tank=t1, truck=tr1, driver=d1, planned_volume=8000, actual_volume=7950,
        status='delivered', gps_location='МКАД, 45-й км', delay_minutes=0,
        created_at=timezone.now() - timedelta(days=3),
        completed_at=timezone.now() - timedelta(days=3, hours=2),
    )
    Trip.objects.create(
        tank=t2, truck=tr1, driver=d1, planned_volume=5000, actual_volume=5000,
        status='delivered', gps_location='М4, объезд', delay_minutes=0,
        created_at=timezone.now() - timedelta(days=2),
        completed_at=timezone.now() - timedelta(days=2, hours=1),
    )
    Trip.objects.create(
        tank=t3, truck=tr2, driver=d2, planned_volume=6000, actual_volume=5900,
        status='delivered', gps_location='Подольск, подъезд к промзоне', delay_minutes=45,
        created_at=timezone.now() - timedelta(days=2),
        completed_at=timezone.now() - timedelta(days=2, hours=1),
    )
    Trip.objects.create(
        tank=t4, truck=tr3, driver=d3, planned_volume=4000, actual_volume=4000,
        status='delivered', gps_location='АЗС №2, слив завершен', delay_minutes=0,
        created_at=timezone.now() - timedelta(days=1),
        completed_at=timezone.now() - timedelta(days=1, hours=6),
    )
    Trip.objects.create(
        tank=t1, truck=tr1, driver=d1, planned_volume=7000, actual_volume=7000,
        status='in_progress', gps_location='Трасса М4, 120 км от Москвы', delay_minutes=15,
        created_at=timezone.now() - timedelta(hours=12),
    )
    Trip.objects.create(
        tank=t2, truck=tr2, driver=d2, planned_volume=4500, actual_volume=None,
        status='planned', gps_location='Нефтебаза-Запад, ожидание погрузки', delay_minutes=0,
        created_at=timezone.now() - timedelta(hours=4),
    )
    Trip.objects.create(
        tank=t4, truck=tr3, driver=d3, planned_volume=3000, actual_volume=None,
        status='delayed', gps_location='Закрутка, затор на трассе', delay_minutes=90,
        created_at=timezone.now() - timedelta(hours=6),
    )

# ---------- Показания датчиков (SensorReading) ----------
if SensorReading.objects.exists():
    print('Показания датчиков уже существуют — пропускаем создание демо-замеров.')
else:
    for tank in (t1, t2, t3, t4):
        tank.refresh_from_db(fields=['current_level'])
    SensorReading.objects.create(tank=t1, level=t1.current_level, temperature=24.0, is_manual=False,
        recorded_at=timezone.now() - timedelta(hours=1))
    SensorReading.objects.create(tank=t2, level=t2.current_level, temperature=21.5, is_manual=False,
        recorded_at=timezone.now() - timedelta(hours=1))
    SensorReading.objects.create(tank=t3, level=t3.current_level, temperature=23.5, is_manual=False,
        recorded_at=timezone.now() - timedelta(hours=1))
    SensorReading.objects.create(tank=t4, level=t4.current_level, temperature=20.0, is_manual=False,
        recorded_at=timezone.now() - timedelta(hours=1))
    # Исторические замеры (не влияют на текущий остаток)
    SensorReading.objects.create(tank=t1, level=12000, temperature=22.5, is_manual=False,
        recorded_at=timezone.now() - timedelta(days=3))
    SensorReading.objects.create(tank=t3, level=6000, temperature=23.0, is_manual=False,
        recorded_at=timezone.now() - timedelta(days=2))

print()
print('✓ Тестовые данные созданы успешно!')
print(f'  Пользователи: {User.objects.count()}')
print(f'  Топлива: {Fuel.objects.count()}')
print(f'  АЗС: {Station.objects.count()}')
print(f'  Резервуары: {Tank.objects.count()}')
print(f'  Поставки: {Delivery.objects.count()}')
print(f'  Продажи: {Sale.objects.count()}')
print(f'  Карты: {FuelCard.objects.count()}')
print(f'  Водители: {Driver.objects.count()}')
print(f'  Бензовозы: {TankerTruck.objects.count()}')
print(f'  Рейсы: {Trip.objects.count()}')
print(f'  Датчики: {SensorReading.objects.count()}')
print()
print('Логин/пароли: admin/admin123, logist/logist123, operator/oper123, buhgalter/buh123')
