"""Offer Bandcamp, SoundCloud, Vimeo and MeWe, as members asked.

Bandcamp is two entries because its profiles are two kinds of address: an
artist's page is name.bandcamp.com and a fan's is bandcamp.com/name.

Reversing removes them only where no member has picked one: a profile row
whose network is gone is what takes a page down.

"""
from django.core.cache import cache
from django.db import migrations

# Spelled out rather than imported: a migration is a snapshot.
SN_CACHE_KEY = 'elsewhere_sn_data'

# slug, name, url, identifier, icon
NETWORKS = [
    ('bandcamp', 'Bandcamp', 'https://%s.bandcamp.com', 'Artist subdomain', 'bandcamp.png'),
    ('bandcampfan', 'Bandcamp (fan)', 'https://bandcamp.com/%s', 'Username', 'bandcamp.png'),
    ('mewe', 'MeWe', 'https://mewe.com/i/%s', 'Username', 'mewe.png'),
    ('soundcloud', 'SoundCloud', 'https://soundcloud.com/%s', 'Username', 'soundcloud.png'),
    ('vimeo', 'Vimeo', 'https://vimeo.com/%s', 'Username', 'vimeo.png'),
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
        ('elsewhere', '0005_facebook_profile_urls'),
    ]

    operations = [
        migrations.RunPython(add_networks, remove_unused),
    ]
