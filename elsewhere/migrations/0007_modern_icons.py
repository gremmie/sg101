"""Give the social networks one set of icons, show Twitter as X, retire Multiply.

The icons were a mix of eras: glossy PNGs from the original site, some of
logos the services have since replaced, beside flat ones added later. They
become Simple Icons drawings (CC0) in each brand's colour, as SVG so they stay
sharp on high-density screens. LinkedIn and MeWe keep their PNGs: Simple
Icons has no LinkedIn, and MeWe's mark there is a wordmark unreadable at 16px.
The instant messengers are left alone.

Twitter is shown as X with X's mark, since its links already go to x.com. Its
slug stays twitter: that is what members' rows point at.

Multiply shut down in 2013. It was kept only because a member's row pointed
at it and a row whose network was gone took that page down; a profile now
skips such a row, so the network goes, and the one row with it, a link to a
parked domain.

Reversing puts the names, icons and the Multiply network back, but not the
deleted row. The icon files the old names point at are in the code before
this change, so reverse this before checking that out, not after.

"""
from django.core.cache import cache
from django.db import migrations

# Spelled out rather than imported: a migration is a snapshot.
SN_CACHE_KEY = 'elsewhere_sn_data'

# slug: (old icon, new icon)
ICONS = {
    'bandcamp': ('bandcamp.png', 'bandcamp.svg'),
    'bandcampfan': ('bandcamp.png', 'bandcamp.svg'),
    'facebook': ('facebook.png', 'facebook.svg'),
    'flickr': ('flickr.png', 'flickr.svg'),
    'foursquare': ('foursquare.png', 'foursquare.svg'),
    'github': ('github.png', 'github.svg'),
    'goodreads': ('goodreads.png', 'goodreads.svg'),
    'lastfm': ('lastfm.png', 'lastfm.svg'),
    'myspace': ('myspace.png', 'myspace.svg'),
    'pandora': ('pandora.png', 'pandora.svg'),
    'redbubble': ('redbubble.png', 'redbubble.svg'),
    'reddit': ('reddit.png', 'reddit.svg'),
    'soundcloud': ('soundcloud.png', 'soundcloud.svg'),
    'tumblr': ('tumblr.png', 'tumblr.svg'),
    'twitter': ('twitter.png', 'x.svg'),
    'vimeo': ('vimeo.png', 'vimeo.svg'),
    'youtube': ('youtube.png', 'youtube.svg'),
}

TWITTER_NAMES = ('Twitter', 'X')

MULTIPLY = {
    'name': 'Multiply',
    'url': 'https://%s.multiply.com',
    'identifier': 'Username',
    'icon': 'multiply.png',
}


def modernize(apps, schema_editor):
    network = apps.get_model('elsewhere', 'SocialNetwork')
    profile = apps.get_model('elsewhere', 'SocialNetworkProfile')

    for slug, (old, new) in ICONS.items():
        network.objects.filter(slug=slug).update(icon=new)
    network.objects.filter(slug='twitter').update(name=TWITTER_NAMES[1])

    profile.objects.filter(network_id='multiply').delete()
    network.objects.filter(slug='multiply').delete()

    cache.delete(SN_CACHE_KEY)


def restore(apps, schema_editor):
    network = apps.get_model('elsewhere', 'SocialNetwork')

    for slug, (old, new) in ICONS.items():
        network.objects.filter(slug=slug).update(icon=old)
    network.objects.filter(slug='twitter').update(name=TWITTER_NAMES[0])

    network.objects.get_or_create(slug='multiply', defaults=MULTIPLY)

    cache.delete(SN_CACHE_KEY)


class Migration(migrations.Migration):

    dependencies = [
        ('elsewhere', '0006_music_networks'),
    ]

    operations = [
        migrations.RunPython(modernize, restore),
    ]
