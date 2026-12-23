import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('potd', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='photo',
            name='approved_at',
            field=models.DateTimeField(default=django.utils.timezone.now, editable=False),
        ),
        migrations.AddField(
            model_name='photo',
            name='rotation_position',
            field=models.IntegerField(db_index=True, editable=False, null=True),
        ),
        migrations.CreateModel(
            name='DailyPick',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date', models.DateField(unique=True)),
                ('position', models.IntegerField(null=True)),
                ('photo', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to='potd.photo')),
            ],
            options={
                'ordering': ('-date',),
            },
        ),
    ]
