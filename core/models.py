from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone


# Модели описывают таблицы базы данных. Django создаёт таблицы по этим
# классам, а методы clean/save проверяют и корректируют бизнес-правила.
class Fuel(models.Model):
    brand = models.CharField(max_length=20, verbose_name='Марка топлива')
    density = models.FloatField(default=0.75, verbose_name='Плотность (кг/л)')
    price_in = models.FloatField(default=50.0, verbose_name='Цена закупки')
    price_out = models.FloatField(default=55.0, verbose_name='Цена продажи')

    def __str__(self):
        return self.brand

    def clean(self):
        errors = {}
        if self.density is not None and self.density <= 0:
            errors['density'] = 'Плотность должна быть больше нуля.'
        if self.price_in is not None and self.price_in < 0:
            errors['price_in'] = 'Цена закупки не может быть отрицательной.'
        if self.price_out is not None and self.price_out < 0:
            errors['price_out'] = 'Цена продажи не может быть отрицательной.'
        if errors:
            raise ValidationError(errors)

    class Meta:
        verbose_name = 'Топливо'
        verbose_name_plural = 'Топлива'


class Station(models.Model):
    name = models.CharField(max_length=100, verbose_name='АЗС')
    address = models.CharField(max_length=200, blank=True, verbose_name='Адрес')

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = 'АЗС'
        verbose_name_plural = 'АЗС'


class Tank(models.Model):
    # Резервуар привязан к конкретной АЗС и хранит остаток одного вида топлива.
    station = models.ForeignKey(Station, on_delete=models.CASCADE, verbose_name='АЗС')
    fuel = models.ForeignKey(Fuel, on_delete=models.CASCADE, verbose_name='Топливо')
    capacity = models.FloatField(default=50000, verbose_name='Емкость резервуара (л)')
    current_level = models.FloatField(default=10000, verbose_name='Текущий уровень (л)')
    min_level = models.FloatField(default=5000, verbose_name='Минимальный уровень (л)')
    sensor_id = models.CharField(max_length=50, blank=True, verbose_name='ID датчика уровня')

    def __str__(self):
        return f'{self.station.name} / {self.fuel.brand}'

    @property
    def is_low(self):
        return self.current_level < self.min_level

    @property
    def fill_percent(self):
        if not self.capacity:
            return 0.0
        return max(0.0, min(100.0, self.current_level / self.capacity * 100))

    @property
    def status(self):
        return 'НИЗКИЙ ОСТАТОК' if self.is_low else 'Норма'

    def clean(self):
        errors = {}
        if self.capacity is not None and self.capacity <= 0:
            errors['capacity'] = 'Емкость должна быть больше нуля.'
        if self.current_level is not None and self.current_level < 0:
            errors['current_level'] = 'Уровень не может быть отрицательным.'
        if self.min_level is not None and self.min_level < 0:
            errors['min_level'] = 'Минимальный уровень не может быть отрицательным.'
        if self.capacity and self.min_level is not None and self.min_level > self.capacity:
            errors['min_level'] = 'Минимальный уровень не может быть больше емкости.'
        if self.capacity and self.current_level is not None and self.current_level > self.capacity:
            errors['current_level'] = 'Уровень не может быть больше емкости.'
        if errors:
            raise ValidationError(errors)

    class Meta:
        verbose_name = 'Резервуар'
        verbose_name_plural = 'Резервуары'


class Supplier(models.Model):
    name = models.CharField(max_length=100, verbose_name='Поставщик')
    inn = models.CharField(max_length=12, blank=True, verbose_name='ИНН')

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = 'Поставщик'
        verbose_name_plural = 'Поставщики'


class Delivery(models.Model):
    # Поставка увеличивает остаток резервуара и хранит данные из накладной.
    tank = models.ForeignKey(Tank, on_delete=models.CASCADE, verbose_name='Резервуар')
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, verbose_name='Поставщик')
    doc_number = models.CharField(max_length=50, verbose_name='Номер накладной')
    volume = models.FloatField(verbose_name='Объем по ТТН (л)')
    actual_volume = models.FloatField(null=True, blank=True, verbose_name='Фактический объем (л)')
    density = models.FloatField(null=True, blank=True, verbose_name='Плотность на момент приемки (кг/л)')
    temperature = models.FloatField(null=True, blank=True, verbose_name='Температура на момент приемки (C)')
    discrepancy_act = models.BooleanField(default=False, verbose_name='Акт о расхождении оформлен')
    discrepancy_notes = models.TextField(blank=True, verbose_name='Примечания к расхождению')
    doc_date = models.DateTimeField(default=timezone.now, verbose_name='Дата')

    @property
    def effective_volume(self):
        """Фактически принятый объем: если он указан, используется он, иначе объем по ТТН."""
        return self.actual_volume if self.actual_volume is not None else self.volume

    @property
    def discrepancy_delta(self):
        """Разница между фактическим объемом и объемом по ТТН (л)."""
        return self.effective_volume - self.volume

    def clean(self):
        errors = {}
        if self.volume is not None and self.volume <= 0:
            errors['volume'] = 'Объем по ТТН должен быть больше нуля.'
        if self.actual_volume is not None and self.actual_volume < 0:
            errors['actual_volume'] = 'Фактический объем не может быть отрицательным.'

        has_discrepancy = (
            self.actual_volume is not None
            and self.volume is not None
            and abs(self.actual_volume - self.volume) > 0.5
        )
        if has_discrepancy:
            if not self.discrepancy_act:
                errors['discrepancy_act'] = (
                    'Объем по ТТН и фактический объем различаются — '
                    'отметьте акт о расхождении.'
                )
            elif not (self.discrepancy_notes or '').strip():
                errors['discrepancy_notes'] = 'Укажите причину расхождения.'

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        creating = self.pk is None
        with transaction.atomic():
            super().save(*args, **kwargs)
            if creating:
                # Блокировка строки резервуара защищает остаток от одновременных операций.
                tank = Tank.objects.select_for_update().get(pk=self.tank_id)
                # Резервуар физически не может быть заполнен выше емкости
                tank.current_level = min(tank.current_level + self.effective_volume, tank.capacity)
                tank.save(update_fields=['current_level'])
                self.tank.current_level = tank.current_level

    def __str__(self):
        return f'Поставка {self.doc_number}'

    class Meta:
        verbose_name = 'Поставка'
        verbose_name_plural = 'Поставки'


class Sale(models.Model):
    # Продажа уменьшает остаток и при оплате картой списывает её баланс.
    PAYMENT_CHOICES = [
        ('Наличные', 'Наличные'),
        ('Топливная карта', 'Топливная карта'),
        ('Банковская карта', 'Банковская карта'),
    ]

    tank = models.ForeignKey(Tank, on_delete=models.CASCADE, verbose_name='Резервуар')
    volume = models.FloatField(verbose_name='Объем (л)')
    payment = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default='Наличные', verbose_name='Оплата')
    card_number = models.CharField(max_length=30, blank=True, verbose_name='Номер топливной карты')
    operator = models.CharField(max_length=100, default='Оператор', verbose_name='Оператор')
    sale_date = models.DateTimeField(default=timezone.now, verbose_name='Дата')

    def clean(self):
        errors = {}
        if self.volume is not None and self.volume <= 0:
            errors['volume'] = 'Объем продажи должен быть больше нуля.'
        card_number = (self.card_number or '').strip()
        self.card_number = card_number
        if self.payment == 'Топливная карта' and not card_number:
            errors['card_number'] = 'Для оплаты топливной картой укажите номер карты.'
        if card_number and self.payment != 'Топливная карта':
            errors['card_number'] = 'Номер карты указывается только при оплате топливной картой.'

        if card_number:
            card = FuelCard.objects.filter(number=card_number).first()
            if card is None:
                errors.setdefault('card_number', 'Топливная карта с таким номером не найдена.')
            elif self.pk is None and self.volume is not None and self.tank_id:
                cost = self.volume * self.tank.fuel.price_out
                if card.balance < cost:
                    errors.setdefault(
                        'card_number',
                        f'Недостаточно средств на карте: нужно {cost:.2f}, '
                        f'доступно {card.balance:.2f}.',
                    )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        creating = self.pk is None
        with transaction.atomic():
            super().save(*args, **kwargs)
            if creating:
                # Все связанные изменения выполняются в одной транзакции.
                tank = Tank.objects.select_for_update().select_related('fuel').get(pk=self.tank_id)
                tank.current_level = max(0.0, tank.current_level - self.volume)
                tank.save(update_fields=['current_level'])
                self.tank = tank
                card_number = (self.card_number or '').strip()
                if card_number:
                    card = FuelCard.objects.select_for_update().filter(number=card_number).first()
                    if card:
                        card.balance -= self.volume * tank.fuel.price_out
                        card.save(update_fields=['balance'])

    def __str__(self):
        return f'Продажа {self.sale_date}'

    class Meta:
        verbose_name = 'Продажа'
        verbose_name_plural = 'Продажи'


class FuelCard(models.Model):
    number = models.CharField(max_length=30, unique=True, verbose_name='Номер карты')
    client = models.CharField(max_length=100, verbose_name='Клиент')
    limit_amount = models.FloatField(default=10000, verbose_name='Лимит')
    balance = models.FloatField(default=10000, verbose_name='Баланс')

    def clean(self):
        errors = {}
        if self.limit_amount is not None and self.limit_amount < 0:
            errors['limit_amount'] = 'Лимит не может быть отрицательным.'
        if self.balance is not None and self.balance < 0:
            errors['balance'] = 'Баланс не может быть отрицательным.'
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return self.number

    class Meta:
        verbose_name = 'Топливная карта'
        verbose_name_plural = 'Топливные карты'


class Driver(models.Model):
    full_name = models.CharField(max_length=100, verbose_name='ФИО водителя')
    license_number = models.CharField(
        max_length=20,
        unique=True,
        verbose_name='Водительское удостоверение',
    )
    phone = models.CharField(max_length=20, blank=True, verbose_name='Телефон')
    is_active = models.BooleanField(default=True, verbose_name='Работает')

    def __str__(self):
        return f'{self.license_number} — {self.full_name}'

    class Meta:
        verbose_name = 'Водитель'
        verbose_name_plural = 'Водители'


class TankerTruck(models.Model):
    plate_number = models.CharField(max_length=20, unique=True, verbose_name='Госномер бензовоза')
    capacity = models.FloatField(default=30000, verbose_name='Емкость цистерны (л)')
    is_active = models.BooleanField(default=True, verbose_name='В строке')

    def __str__(self):
        return self.plate_number

    def clean(self):
        if self.capacity is not None and self.capacity <= 0:
            raise ValidationError({'capacity': 'Емкость цистерны должна быть больше нуля.'})

    class Meta:
        verbose_name = 'Бензовоз'
        verbose_name_plural = 'Бензовозы'


class Trip(models.Model):
    # Рейс описывает перевозку топлива между нефтебазой и резервуаром АЗС.
    STATUS_CHOICES = [
        ('planned', 'Запланирован'),
        ('in_progress', 'В пути'),
        ('delivered', 'Доставлено'),
        ('delayed', 'Задержка'),
        ('completed', 'Завершен'),
    ]
    tank = models.ForeignKey(Tank, on_delete=models.CASCADE, verbose_name='Резервуар АЗС')
    truck = models.ForeignKey(TankerTruck, on_delete=models.CASCADE, verbose_name='Бензовоз')
    driver = models.ForeignKey(Driver, on_delete=models.CASCADE, verbose_name='Водитель')
    planned_volume = models.FloatField(verbose_name='Запланированный объем (л)')
    actual_volume = models.FloatField(null=True, blank=True, verbose_name='Фактически доставлено (л)')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='planned', verbose_name='Статус')
    gps_location = models.CharField(max_length=100, blank=True, verbose_name='Последнее GPS-положение')
    delay_minutes = models.IntegerField(default=0, verbose_name='Задержка (мин)')
    created_at = models.DateTimeField(default=timezone.now, verbose_name='Создан')
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name='Завершен')

    def save(self, *args, **kwargs):
        if self.status in ('delivered', 'completed'):
            if not self.completed_at:
                self.completed_at = timezone.now()
        else:
            self.completed_at = None
        super().save(*args, **kwargs)

    def clean(self):
        errors = {}
        if self.planned_volume is not None and self.planned_volume <= 0:
            errors['planned_volume'] = 'Плановый объем должен быть больше нуля.'
        if self.actual_volume is not None and self.actual_volume < 0:
            errors['actual_volume'] = 'Фактический объем не может быть отрицательным.'
        if self.delay_minutes is not None and self.delay_minutes < 0:
            errors['delay_minutes'] = 'Задержка не может быть отрицательной.'
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f'Рейс {self.id} ({self.truck.plate_number})'

    class Meta:
        verbose_name = 'Рейс'
        verbose_name_plural = 'Рейсы'


class SensorReading(models.Model):
    # Замер датчика сохраняется в журнале и может обновить остаток в резервуаре.
    tank = models.ForeignKey(Tank, on_delete=models.CASCADE, verbose_name='Резервуар')
    level = models.FloatField(verbose_name='Уровень по датчику (л)')
    temperature = models.FloatField(null=True, blank=True, verbose_name='Температура (C)')
    recorded_at = models.DateTimeField(default=timezone.now, verbose_name='Время замера')
    is_manual = models.BooleanField(default=False, verbose_name='Ручной ввод')

    def clean(self):
        errors = {}
        if self.level is not None and self.level < 0:
            errors['level'] = 'Уровень не может быть отрицательным.'
        if self.level is not None and self.tank_id and self.level > self.tank.capacity:
            errors['level'] = (
                f'Уровень не может превышать емкость резервуара '
                f'({self.tank.capacity:.0f} л).'
            )
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f'{self.tank} @ {self.recorded_at:%d.%m.%Y %H:%M}'

    class Meta:
        verbose_name = 'Показание датчика'
        verbose_name_plural = 'Показания датчиков'
        ordering = ['-recorded_at']


# ---------- Откат остатков при удалении записей ----------
@receiver(post_delete, sender=Delivery)
def _reverse_delivery_stock(sender, instance, **kwargs):
    """Удаление поставки возвращает остаток резервуара к прежнему значению."""
    with transaction.atomic():
        tank = Tank.objects.select_for_update().filter(pk=instance.tank_id).first()
        if tank is None:
            return
        tank.current_level = max(0.0, tank.current_level - instance.effective_volume)
        tank.save(update_fields=['current_level'])


@receiver(post_delete, sender=Sale)
def _reverse_sale_stock(sender, instance, **kwargs):
    """Удаление продажи возвращает топливо в резервуар и деньги на карту."""
    with transaction.atomic():
        tank = Tank.objects.select_for_update().select_related('fuel').filter(pk=instance.tank_id).first()
        if tank is None:
            return
        tank.current_level = min(tank.capacity, tank.current_level + instance.volume)
        tank.save(update_fields=['current_level'])
        card_number = (instance.card_number or '').strip()
        if card_number:
            card = FuelCard.objects.select_for_update().filter(number=card_number).first()
            if card:
                card.balance += instance.volume * tank.fuel.price_out
                card.save(update_fields=['balance'])
