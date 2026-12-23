"""
Chooses the photo of the day, and works out when future choices will fall.

Newly approved photos debut first, one a day, in the order they were approved.
On the other days the rotation continues: every photo that has debuted, in a
shuffled order, reshuffled once they have all been shown.

"""
from datetime import timedelta
import random

from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone

from potd.models import DailyPick, Photo


def pick(today=None):
    """
    Chooses the photo for the given date, by default today, and returns its
    DailyPick, or None if there are no photos. A date that already has a pick
    keeps it, so running this twice is harmless.

    """
    today = today or timezone.localdate()
    try:
        with transaction.atomic():
            return _pick_for(today) or _choose(today)
    except IntegrityError:
        # Another run chose first. Ours has been rolled back.
        return DailyPick.objects.get(date=today)


def queue():
    """Returns the photos waiting to debut, next one first."""
    return Photo.objects.filter(
        rotation_position=None).order_by('approved_at', 'pk')


def projected_run_date(photo, today=None):
    """
    Returns the date a photo waiting to debut will be shown, or None if it
    isn't waiting.

    """
    if photo.rotation_position is not None:
        return None
    ahead = queue().filter(
        Q(approved_at__lt=photo.approved_at) |
        Q(approved_at=photo.approved_at, pk__lt=photo.pk)).count()
    return _first_open_date(today) + timedelta(days=ahead)


def next_reshuffle_date(today=None):
    """
    Returns the date of the next reshuffle as things stand. Each photo approved
    before then puts it back a day.

    """
    days = queue().count() + _rest_of_rotation().count()
    return _first_open_date(today) + timedelta(days=days)


def _pick_for(day):
    return DailyPick.objects.filter(date=day).first()


def _choose(today):
    photo = queue().first()
    if photo:
        position = None
        photo.rotation_position = 0
    else:
        photo = _rest_of_rotation().first()
        if photo is None:
            _reshuffle()
            photo = Photo.objects.filter(rotation_position=1).first()
        if photo is None:
            return None
        position = photo.rotation_position

    # An update rather than a save(), which would write back every field.
    Photo.objects.filter(pk=photo.pk).update(
        rotation_position=photo.rotation_position,
        potd_count=F('potd_count') + 1)
    return DailyPick.objects.create(date=today, photo=photo, position=position)


def _rest_of_rotation():
    """Returns the photos the current rotation has yet to show, in order."""
    last = DailyPick.objects.exclude(position=None).order_by('-date').first()
    return Photo.objects.filter(
        rotation_position__gt=last.position if last else 0
    ).order_by('rotation_position')


def _reshuffle():
    """Gives every photo that has debuted a new place in the rotation."""
    photos = list(Photo.objects.exclude(rotation_position=None).order_by('pk'))
    positions = list(range(1, len(photos) + 1))
    random.shuffle(positions)
    for photo, position in zip(photos, positions):
        photo.rotation_position = position
    Photo.objects.bulk_update(photos, ['rotation_position'])


def _first_open_date(today):
    """Returns today if it has no pick yet, and tomorrow if it does."""
    today = today or timezone.localdate()
    return today + timedelta(days=1) if _pick_for(today) else today
