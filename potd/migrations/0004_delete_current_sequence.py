from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('potd', '0003_sequence_to_rotation'),
    ]

    operations = [
        migrations.DeleteModel(
            name='Current',
        ),
        migrations.DeleteModel(
            name='Sequence',
        ),
    ]
