"""Builders for the photo of the day tests."""
from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from potd.models import Photo


def make_photo(position=None, approved=0, **fields):
    """Create a Photo without an image behind it.

    position is its place in the rotation, None meaning it is still waiting to
    debut. approved orders the waiting ones: minutes after a fixed moment. Any
    other Photo fields can be given by name.

    bulk_create() skips Photo.save(), which would read the image to make a
    thumbnail.
    """
    user, _ = User.objects.get_or_create(username='potd_user')
    now = timezone.now()
    return Photo.objects.bulk_create([Photo(
        user=user, rotation_position=position,
        approved_at=now.replace(hour=1, minute=0, second=0, microsecond=0) +
        timedelta(minutes=approved),
        **{'photo': 'potd/x.jpg', 'thumb': 'potd/thumbs/x.jpg',
           'caption': 'photo', 'date_added': now, **fields})])[0]
