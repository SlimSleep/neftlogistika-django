from django.contrib import admin
from .models import Fuel, Station, Tank, Supplier, Delivery, Sale, FuelCard, Driver, TankerTruck, Trip, SensorReading

# list_display и search_fields управляют колонками и поиском в Django-админке.
@admin.register(Fuel)
class FuelAdmin(admin.ModelAdmin):
    list_display = ('brand', 'density', 'price_in', 'price_out')
    search_fields = ('brand',)

@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = ('name', 'address')
    search_fields = ('name',)

@admin.register(Tank)
class TankAdmin(admin.ModelAdmin):
    list_display = ('station', 'fuel', 'current_level', 'min_level', 'status', 'sensor_id')
    list_filter = ('station', 'fuel')
    search_fields = ('station__name', 'fuel__brand')

@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name', 'inn')
    search_fields = ('name', 'inn')

@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = ('doc_number', 'tank', 'supplier', 'volume', 'actual_volume', 'discrepancy_act', 'doc_date')
    list_filter = ('discrepancy_act', 'supplier')
    search_fields = ('doc_number', 'tank__station__name')

    def get_readonly_fields(self, request, obj=None):
        # Движение топлива — это запись журнала: редактирование остатков задним
        # числом запрещено, при ошибке запись удаляется (остаток откатится сам).
        if obj is not None:
            return tuple(field.name for field in self.model._meta.fields)
        return ()


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = ('sale_date', 'tank', 'volume', 'payment', 'card_number', 'operator')
    list_filter = ('payment',)
    search_fields = ('card_number', 'operator', 'tank__station__name')

    def get_readonly_fields(self, request, obj=None):
        # Продажа также не редактируется: удалите и создайте заново,
        # чтобы остаток резервуара и баланс карты остались согласованными.
        if obj is not None:
            return tuple(field.name for field in self.model._meta.fields)
        return ()

@admin.register(FuelCard)
class FuelCardAdmin(admin.ModelAdmin):
    list_display = ('number', 'client', 'limit_amount', 'balance')
    search_fields = ('number', 'client')

@admin.register(Driver)
class DriverAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'license_number', 'phone', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('full_name', 'license_number', 'phone')

@admin.register(TankerTruck)
class TankerTruckAdmin(admin.ModelAdmin):
    list_display = ('plate_number', 'capacity', 'is_active')
    list_filter = ('is_active',)

@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = ('tank', 'truck', 'driver', 'planned_volume', 'actual_volume', 'status', 'delay_minutes')
    list_filter = ('status',)
    search_fields = ('truck__plate_number', 'driver__full_name', 'driver__license_number')

@admin.register(SensorReading)
class SensorReadingAdmin(admin.ModelAdmin):
    list_display = ('tank', 'level', 'temperature', 'recorded_at', 'is_manual')
    list_filter = ('is_manual',)
    search_fields = ('tank__station__name',)
