from django.db import migrations, models
from django.db.models import Count


def validate_driver_license_numbers(apps, schema_editor):
    Driver = apps.get_model('core', 'Driver')
    database = schema_editor.connection.alias

    missing_ids = list(
        Driver.objects.using(database)
        .filter(license_number='')
        .values_list('pk', flat=True)
    )
    duplicate_numbers = list(
        Driver.objects.using(database)
        .values('license_number')
        .annotate(number_of_drivers=Count('pk'))
        .filter(number_of_drivers__gt=1)
        .values_list('license_number', flat=True)
    )

    if missing_ids or duplicate_numbers:
        raise RuntimeError(
            'Cannot require unique driver license numbers. '
            f'Drivers without a license number: {missing_ids}; '
            f'duplicate license numbers: {duplicate_numbers}. '
            'Correct these records, then run migrations again.'
        )


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0004_alter_delivery_doc_date_alter_sale_payment_and_more'),
    ]

    operations = [
        migrations.RunPython(
            validate_driver_license_numbers,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name='driver',
            name='license_number',
            field=models.CharField(
                max_length=20,
                unique=True,
                verbose_name='Водительское удостоверение',
            ),
        ),
    ]
