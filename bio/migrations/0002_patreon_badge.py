"""Add the Patreon Pin, which an admin awards by hand.

Nothing on the site knows who supports the Patreon page, so no code awards
this badge. It is given on the user's profile page in the admin.

Reversing removes it only if no member has one.

"""
from django.db import migrations

# Badges awarded by hand are numbered from 100.
NUMERIC_ID = 105


def add_badge(apps, schema_editor):
    badge = apps.get_model('bio', 'Badge')
    badge.objects.get_or_create(numeric_id=NUMERIC_ID, defaults={
        'name': 'Patreon Pin',
        'description': 'For supporting the site on Patreon.',
        'image': 'badges/patreon.png',
        'order': 13,
    })


def remove_unowned(apps, schema_editor):
    badge = apps.get_model('bio', 'Badge')
    ownership = apps.get_model('bio', 'BadgeOwnership')
    if not ownership.objects.filter(badge__numeric_id=NUMERIC_ID).exists():
        badge.objects.filter(numeric_id=NUMERIC_ID).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('bio', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(add_badge, remove_unowned),
    ]
