from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import DeliveryForm, SaleForm
from .models import (
    Delivery, Driver, Fuel, FuelCard, Sale, Station, Supplier,
    Tank, TankerTruck, Trip,
)


class LogisticsBaseTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.director_group = Group.objects.create(name='Директор')
        cls.logist_group = Group.objects.create(name='Логист')
        cls.operator_group = Group.objects.create(name='Оператор АЗС')
        cls.buhgalter_group = Group.objects.create(name='Бухгалтер')

        cls.director = User.objects.create_user('director', password='pass12345')
        cls.director.groups.add(cls.director_group)
        cls.logist = User.objects.create_user('logist', password='pass12345')
        cls.logist.groups.add(cls.logist_group)
        cls.operator = User.objects.create_user('operator', password='pass12345')
        cls.operator.groups.add(cls.operator_group)
        cls.buhgalter = User.objects.create_user('buhgalter', password='pass12345')
        cls.buhgalter.groups.add(cls.buhgalter_group)

        cls.fuel = Fuel.objects.create(brand='АИ-92', density=0.74, price_in=50, price_out=55)
        cls.station = Station.objects.create(name='АЗС №1')
        cls.tank = Tank.objects.create(
            station=cls.station, fuel=cls.fuel,
            capacity=10000, current_level=5000, min_level=2000,
        )
        cls.supplier = Supplier.objects.create(name='Поставщик')
        cls.card = FuelCard.objects.create(
            number='1111-2222', client='Клиент', limit_amount=100000, balance=100000,
        )
        cls.truck = TankerTruck.objects.create(plate_number='А111АА77', capacity=20000)
        cls.driver = Driver.objects.create(full_name='Иванов Иван Иванович')


class AccessTests(LogisticsBaseTestCase):
    def test_logist_cannot_open_report(self):
        self.client.force_login(self.logist)
        response = self.client.get(reverse('report'))
        self.assertEqual(response.status_code, 403)

    def test_buhgalter_can_open_report(self):
        self.client.force_login(self.buhgalter)
        response = self.client.get(reverse('report'))
        self.assertEqual(response.status_code, 200)

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_logist_cannot_delete_truck(self):
        self.client.force_login(self.logist)
        response = self.client.post(reverse('delete_truck', args=[self.truck.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(TankerTruck.objects.filter(pk=self.truck.pk).exists())

    def test_logist_can_toggle_truck(self):
        self.client.force_login(self.logist)
        response = self.client.post(reverse('toggle_truck', args=[self.truck.pk]))
        self.assertEqual(response.status_code, 200)
        self.truck.refresh_from_db()
        self.assertFalse(self.truck.is_active)


class SaleTests(LogisticsBaseTestCase):
    def setUp(self):
        self.client.force_login(self.director)

    def test_sale_reduces_tank_and_card_balance(self):
        response = self.client.post(reverse('sale'), {
            'tank': self.tank.pk,
            'volume': '100',
            'payment': 'Топливная карта',
            'card_number': '1111-2222',
            'operator': 'Директор',
        })
        self.assertRedirects(response, reverse('sale'))

        self.tank.refresh_from_db()
        self.card.refresh_from_db()
        self.assertEqual(self.tank.current_level, 4900)
        self.assertEqual(self.card.balance, 100000 - 100 * self.fuel.price_out)
        self.assertEqual(Sale.objects.count(), 1)

    def test_sale_cannot_exceed_tank_stock(self):
        response = self.client.post(reverse('sale'), {
            'tank': self.tank.pk,
            'volume': '6000',
            'payment': 'Наличные',
            'card_number': '',
            'operator': 'Директор',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Sale.objects.count(), 0)
        self.tank.refresh_from_db()
        self.assertEqual(self.tank.current_level, 5000)

    def test_sale_rejects_unknown_card(self):
        response = self.client.post(reverse('sale'), {
            'tank': self.tank.pk,
            'volume': '100',
            'payment': 'Топливная карта',
            'card_number': '0000-0000',
            'operator': 'Директор',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Sale.objects.count(), 0)

    def test_fuel_card_payment_requires_card_number(self):
        response = self.client.post(reverse('sale'), {
            'tank': self.tank.pk,
            'volume': '100',
            'payment': 'Топливная карта',
            'card_number': '',
            'operator': 'Директор',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Sale.objects.count(), 0)

    def test_card_number_is_not_allowed_for_cash_payment(self):
        response = self.client.post(reverse('sale'), {
            'tank': self.tank.pk,
            'volume': '100',
            'payment': 'Наличные',
            'card_number': '1111-2222',
            'operator': 'Директор',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Sale.objects.count(), 0)
        self.card.refresh_from_db()
        self.assertEqual(self.card.balance, 100000)

    def test_sale_rejects_card_without_enough_money(self):
        self.card.balance = 100
        self.card.save(update_fields=['balance'])
        response = self.client.post(reverse('sale'), {
            'tank': self.tank.pk,
            'volume': '100',
            'payment': 'Топливная карта',
            'card_number': '1111-2222',
            'operator': 'Директор',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Sale.objects.count(), 0)

    def test_deleting_sale_returns_fuel_and_money(self):
        sale = Sale.objects.create(
            tank=self.tank, volume=100, payment='Топливная карта',
            card_number='1111-2222', operator='Директор',
        )
        self.tank.refresh_from_db()
        self.card.refresh_from_db()
        self.assertEqual(self.tank.current_level, 4900)
        self.assertEqual(self.card.balance, 94500)

        response = self.client.post(reverse('delete_sale', args=[sale.pk]))
        self.assertEqual(response.status_code, 200)
        self.tank.refresh_from_db()
        self.card.refresh_from_db()
        self.assertEqual(self.tank.current_level, 5000)
        self.assertEqual(self.card.balance, 100000)
        self.assertFalse(Sale.objects.filter(pk=sale.pk).exists())


class DeliveryTests(LogisticsBaseTestCase):
    def setUp(self):
        self.client.force_login(self.director)

    def test_delivery_adds_actual_volume_to_tank(self):
        response = self.client.post(reverse('delivery'), {
            'tank': self.tank.pk,
            'supplier': self.supplier.pk,
            'doc_number': 'ТТН-1',
            'volume': '1000',
            'actual_volume': '950',
            'density': '0.74',
            'temperature': '20',
            'discrepancy_act': 'on',
            'discrepancy_notes': 'Недолив 50 л',
        })
        self.assertRedirects(response, reverse('delivery'))

        self.tank.refresh_from_db()
        delivery = Delivery.objects.get(doc_number='ТТН-1')
        self.assertEqual(delivery.effective_volume, 950)
        self.assertEqual(self.tank.current_level, 5950)

    def test_delivery_cannot_overflow_tank(self):
        response = self.client.post(reverse('delivery'), {
            'tank': self.tank.pk,
            'supplier': self.supplier.pk,
            'doc_number': 'ТТН-2',
            'volume': '6000',
            'actual_volume': '6000',
            'discrepancy_act': 'on',
            'discrepancy_notes': 'Переполнение',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Delivery.objects.count(), 0)
        self.tank.refresh_from_db()
        self.assertEqual(self.tank.current_level, 5000)

    def test_discrepancy_requires_act(self):
        form = DeliveryForm(data={
            'tank': self.tank.pk,
            'supplier': self.supplier.pk,
            'doc_number': 'ТТН-3',
            'volume': '1000',
            'actual_volume': '900',
            'discrepancy_act': '',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('discrepancy_act', form.errors)

    def test_deleting_delivery_removes_volume_from_tank(self):
        delivery = Delivery.objects.create(
            tank=self.tank, supplier=self.supplier, doc_number='ТТН-4',
            volume=1000, actual_volume=1000,
        )
        self.tank.refresh_from_db()
        self.assertEqual(self.tank.current_level, 6000)

        response = self.client.post(reverse('delete_delivery', args=[delivery.pk]))
        self.assertEqual(response.status_code, 200)
        self.tank.refresh_from_db()
        self.assertEqual(self.tank.current_level, 5000)

    def test_bulk_delete_reverses_all_deliveries(self):
        Delivery.objects.create(tank=self.tank, supplier=self.supplier, doc_number='ТТН-5', volume=500)
        Delivery.objects.create(tank=self.tank, supplier=self.supplier, doc_number='ТТН-6', volume=500)
        self.tank.refresh_from_db()
        self.assertEqual(self.tank.current_level, 6000)

        Delivery.objects.all().delete()
        self.tank.refresh_from_db()
        self.assertEqual(self.tank.current_level, 5000)


class SensorAndTripTests(LogisticsBaseTestCase):
    def test_sensor_reading_updates_tank_level(self):
        self.client.force_login(self.operator)
        response = self.client.post(reverse('sensors'), {
            'tank': self.tank.pk,
            'level': '3500',
            'temperature': '19.5',
            'is_manual': 'on',
        })
        self.assertRedirects(response, reverse('sensors'))
        self.tank.refresh_from_db()
        self.assertEqual(self.tank.current_level, 3500)

    def test_logist_can_change_trip_status_and_completion_date(self):
        trip = Trip.objects.create(
            tank=self.tank, truck=self.truck, driver=self.driver,
            planned_volume=1000, status='planned',
        )
        self.client.force_login(self.logist)
        response = self.client.post(
            reverse('set_trip_status', args=[trip.pk]),
            {'status': 'completed'},
        )
        self.assertEqual(response.status_code, 200)
        trip.refresh_from_db()
        self.assertEqual(trip.status, 'completed')
        self.assertIsNotNone(trip.completed_at)

    def test_dashboard_available_for_all_roles(self):
        for user in (self.director, self.logist, self.operator, self.buhgalter):
            self.client.force_login(user)
            response = self.client.get(reverse('dashboard'))
            self.assertEqual(response.status_code, 200)

    def test_progress_bar_css_width_uses_dot_decimal(self):
        self.client.force_login(self.director)
        html = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn('width: 50.0%;', html)
        self.assertNotIn('width: 50,0%;', html)

    def test_card_progress_bar_css_width_uses_dot_decimal(self):
        self.client.force_login(self.director)
        html = self.client.get(reverse('cards')).content.decode()
        self.assertIn('width: 100.0%;', html)
        self.assertNotIn('width: 100,0%;', html)


class ModelTests(LogisticsBaseTestCase):
    def test_tank_low_status_uses_min_level(self):
        self.tank.current_level = 1999
        self.assertTrue(self.tank.is_low)
        self.tank.current_level = 2000
        self.assertFalse(self.tank.is_low)

    def test_card_form_validation(self):
        form = SaleForm(data={
            'tank': self.tank.pk,
            'volume': '-10',
            'payment': 'Наличные',
            'card_number': '',
            'operator': 'Директор',
        })
        self.assertFalse(form.is_valid())

    def test_dates_can_be_backdated(self):
        past = timezone.now() - timedelta(days=10)
        delivery = Delivery.objects.create(
            tank=self.tank, supplier=self.supplier, doc_number='ТТН-OLD',
            volume=100, doc_date=past,
        )
        self.assertLess((delivery.doc_date - past).total_seconds(), 1)

    def test_deleting_tank_with_history_does_not_crash(self):
        Delivery.objects.create(
            tank=self.tank, supplier=self.supplier, doc_number='ТТН-DEL', volume=100,
        )
        Sale.objects.create(tank=self.tank, volume=50, payment='Наличные')
        self.tank.delete()
        self.assertFalse(Delivery.objects.exists())
        self.assertFalse(Sale.objects.exists())
