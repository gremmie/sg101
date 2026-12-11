"""Link Facebook entries as facebook.com/<name>, and tidy what members pasted.

The template was profile.php?id=%s, which only works for a numeric ID. The
help text sent members to a site that looked the number up for them, and that
site is gone. Most members had entered something else anyway: a username, or
the whole address of their profile or page, and every one of those links was
dead.

facebook.com/<name> takes a username or a numeric ID alike, so the template
changes to that, and each stored value that is a Facebook address is cut down
to the part after facebook.com/. A value that cannot be read as a profile (a
search, a photo, another site, a display name) is left as it was.

Reversing restores the template but not the stored values: the originals
were dead links under that template too.

"""
import re
from urllib.parse import parse_qs
from urllib.parse import urlsplit

from django.core.cache import cache
from django.db import migrations

# Spelled out rather than imported: a migration is a snapshot.
SN_CACHE_KEY = 'elsewhere_sn_data'

NEW_URL = 'https://www.facebook.com/%s'
OLD_URL = 'https://www.facebook.com/profile.php?id=%s'

FACEBOOK_ADDRESS = re.compile(r'^(?:https?://)?(?:www\.|m\.)?facebook(?:\.com)?/',
                              re.IGNORECASE)
PROFILE_PATH = re.compile(r'^[\w.\-]+(?:/[\w.\-]+)*$')


def facebook_path(value):
    """Return what goes after facebook.com/ for a stored value.

    A value that cannot be read as a profile comes back unchanged.

    """
    value = value.strip()
    match = FACEBOOK_ADDRESS.match(value)
    if match:
        rest = value[match.end():]
        parts = urlsplit(rest)
        if parts.path == 'profile.php':
            ids = parse_qs(parts.query).get('id')
            return ids[0] if ids and ids[0].isdigit() else value
        path = parts.path.strip('/')
    else:
        path = re.split(r'[?&]', value, maxsplit=1)[0].lstrip('@')

    if (PROFILE_PATH.match(path) and '.php' not in path
            and not path.startswith('search/')):
        return path
    return value


def point_at_names(apps, schema_editor):
    network = apps.get_model('elsewhere', 'SocialNetwork')
    profile = apps.get_model('elsewhere', 'SocialNetworkProfile')

    network.objects.filter(slug='facebook').update(url=NEW_URL)

    for row in profile.objects.filter(network_id='facebook'):
        path = facebook_path(row.username)
        if path != row.username:
            row.username = path
            row.save(update_fields=['username'])

    cache.delete(SN_CACHE_KEY)


def restore_template(apps, schema_editor):
    network = apps.get_model('elsewhere', 'SocialNetwork')
    network.objects.filter(slug='facebook').update(url=OLD_URL)
    cache.delete(SN_CACHE_KEY)


class Migration(migrations.Migration):

    dependencies = [
        ('elsewhere', '0004_seed_networks'),
    ]

    operations = [
        migrations.RunPython(point_at_names, restore_template),
    ]
