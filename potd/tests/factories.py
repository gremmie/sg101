"""Builders for the photo of the day tests."""
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.utils import timezone

from core.tests.images.imagemakers import png_bytes
from potd.models import PendingPhoto, Photo


def make_member():
    """The member that every photo here belongs to."""
    return User.objects.get_or_create(
        username='potd_user', defaults={'email': 'potd_user@example.com'})[0]


def make_photo(position=None, approved=0, **fields):
    """Create a Photo without an image behind it.

    position is its place in the rotation, None meaning it is still waiting to
    debut. approved orders the waiting ones: minutes after a fixed moment. Any
    other Photo fields can be given by name.

    bulk_create() skips Photo.save(), which would read the image to make a
    thumbnail.
    """
    user = make_member()
    now = timezone.now()
    return Photo.objects.bulk_create([Photo(
        user=user, rotation_position=position,
        approved_at=now.replace(hour=1, minute=0, second=0, microsecond=0) +
        timedelta(minutes=approved),
        **{'photo': 'potd/x.jpg', 'thumb': 'potd/thumbs/x.jpg',
           'caption': 'photo', 'date_added': now, **fields})])[0]


def make_pending(**fields):
    """Create a PendingPhoto with real files behind it, a.png for both."""
    return PendingPhoto.objects.create(**{
        'user': make_member(), 'caption': 'pending', 'rights_confirmed': True,
        'photo': ContentFile(png_bytes(size=(40, 30)), 'a.png'),
        'thumb': ContentFile(png_bytes(size=(10, 10)), 'a.png'), **fields})


def stored(*photos):
    """Which of the photos' files are still stored, in order."""
    return [field.storage.exists(field.name)
            for p in photos for field in (p.photo, p.thumb)]


def read(field):
    """The bytes of a photo's file, opened afresh."""
    with field.storage.open(field.name) as f:
        return f.read()
