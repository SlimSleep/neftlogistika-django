from django import forms

from .models import Delivery, Sale, FuelCard, Driver, TankerTruck, Trip, SensorReading


# ModelForm связывает поля Django-модели с HTML-формой и её валидацией.
class DeliveryForm(forms.ModelForm):
    class Meta:
        model = Delivery
        fields = ['tank', 'supplier', 'doc_number', 'volume', 'actual_volume', 'density', 'temperature', 'discrepancy_act', 'discrepancy_notes']
        widgets = {
            'volume': forms.NumberInput(attrs={'min': 0.1, 'step': '0.1'}),
            'actual_volume': forms.NumberInput(attrs={'min': 0, 'step': '0.1'}),
            'density': forms.NumberInput(attrs={'min': 0, 'max': 1.5, 'step': '0.001'}),
            'temperature': forms.NumberInput(attrs={'step': '0.1'}),
            'discrepancy_notes': forms.Textarea(attrs={'rows': 2}),
        }

    def clean(self):
        cleaned = super().clean()
        # Фактический объём важнее объёма по ТТН: он реально попадёт в резервуар.
        volume = cleaned.get('volume')
        actual = cleaned.get('actual_volume')
        tank = cleaned.get('tank')

        incoming = actual if actual is not None else volume
        if tank and incoming is not None:
            free_space = tank.capacity - tank.current_level
            if incoming > free_space + 0.001:
                field = 'actual_volume' if actual is not None else 'volume'
                self.add_error(
                    field,
                    f'Не помещается в резервуар: свободно {free_space:.0f} л, '
                    f'а принимается {incoming:.0f} л.',
                )

        return cleaned


class SaleForm(forms.ModelForm):
    class Meta:
        model = Sale
        fields = ['tank', 'volume', 'payment', 'card_number', 'operator']
        widgets = {
            'volume': forms.NumberInput(attrs={'min': 0.1, 'step': '0.1'}),
            'card_number': forms.TextInput(attrs={'placeholder': 'Например: 1111-2222'}),
        }

    def clean(self):
        cleaned = super().clean()
        tank = cleaned.get('tank')
        volume = cleaned.get('volume')

        if tank and volume is not None and volume > tank.current_level:
            self.add_error(
                'volume',
                f'Недостаточно топлива: в резервуаре {tank.current_level:.0f} л.',
            )

        return cleaned


class FuelCardForm(forms.ModelForm):
    class Meta:
        model = FuelCard
        fields = ['number', 'client', 'limit_amount', 'balance']
        widgets = {
            'limit_amount': forms.NumberInput(attrs={'min': 0, 'step': '0.01'}),
            'balance': forms.NumberInput(attrs={'min': 0, 'step': '0.01'}),
        }


class DriverForm(forms.ModelForm):
    class Meta:
        model = Driver
        fields = ['full_name', 'license_number', 'phone', 'is_active']


class TankerTruckForm(forms.ModelForm):
    class Meta:
        model = TankerTruck
        fields = ['plate_number', 'capacity', 'is_active']
        widgets = {
            'capacity': forms.NumberInput(attrs={'min': 1, 'step': '0.1'}),
        }


class TripForm(forms.ModelForm):
    class Meta:
        model = Trip
        fields = ['tank', 'truck', 'driver', 'planned_volume', 'actual_volume', 'status', 'gps_location', 'delay_minutes']
        widgets = {
            'planned_volume': forms.NumberInput(attrs={'min': 0.1, 'step': '0.1'}),
            'actual_volume': forms.NumberInput(attrs={'min': 0, 'step': '0.1'}),
            'delay_minutes': forms.NumberInput(attrs={'min': 0, 'step': 1}),
        }


class SensorReadingForm(forms.ModelForm):
    class Meta:
        model = SensorReading
        fields = ['tank', 'level', 'temperature', 'is_manual']
        widgets = {
            'level': forms.NumberInput(attrs={'min': 0, 'step': '0.1'}),
            'temperature': forms.NumberInput(attrs={'step': '0.1'}),
        }
