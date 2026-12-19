"""Retire the instant messengers: their networks, members' entries, and tables.

Every messenger the site offered (AIM, GTalk, MSN, Skype, Y!) has shut down.
New entries could no longer be added, and the ones left were links to
services that do not exist. Dropping the two tables takes the entries with
them.

Reversing recreates the tables empty. The entries come back only from a
backup.

"""
from django.core.cache import cache
from django.db import migrations

# Spelled out rather than imported: the constant goes with the models.
IM_CACHE_KEY = 'elsewhere_im_data'


def clear_cache(apps, schema_editor):
    cache.delete(IM_CACHE_KEY)


class Migration(migrations.Migration):

    dependencies = [
        ('elsewhere', '0007_modern_icons'),
    ]

    operations = [
        migrations.DeleteModel(
            name='InstantMessenger',
        ),
        migrations.DeleteModel(
            name='InstantMessengerProfile',
        ),
        migrations.RunPython(clear_cache, migrations.RunPython.noop),
    ]
