"""Offer Ko-fi and Patreon, as members asked.

Patreon's template is the bare patreon.com/<name>, which redirects to the
page's current address (/cw/<name> at the time of writing) and so outlasts
the next move.

Reversing removes them only where no member has picked one: a profile row
whose network is gone is what takes a page down.

"""
from django.core.cache import cache
from django.db import migrations

# Spelled out rather than imported: a migration is a snapshot.
SN_CACHE_KEY = 'elsewhere_sn_data'

# slug, name, url, identifier, icon
NETWORKS = [
    ('kofi', 'Ko-fi', 'https://ko-fi.com/%s', 'Username', 'kofi.svg'),
    ('patreon', 'Patreon', 'https://www.patreon.com/%s', 'Username', 'patreon.svg'),
]


def add_networks(apps, schema_editor):
    network = apps.get_model('elsewhere', 'SocialNetwork')
    for slug, name, url, identifier, icon in NETWORKS:
        network.objects.update_or_create(slug=slug, defaults={
            'name': name,
            'url': url,
            'identifier': identifier,
            'icon': icon,
        })
    cache.delete(SN_CACHE_KEY)


def remove_unused(apps, schema_editor):
    network = apps.get_model('elsewhere', 'SocialNetwork')
    profile = apps.get_model('elsewhere', 'SocialNetworkProfile')
    slugs = {row[0] for row in NETWORKS}
    in_use = set(profile.objects.filter(network_id__in=slugs)
                 .values_list('network_id', flat=True))
    network.objects.filter(slug__in=slugs - in_use).delete()
    cache.delete(SN_CACHE_KEY)


class Migration(migrations.Migration):

    dependencies = [
        ('elsewhere', '0008_retire_instant_messengers'),
    ]

    operations = [
        migrations.RunPython(add_networks, remove_unused),
    ]
