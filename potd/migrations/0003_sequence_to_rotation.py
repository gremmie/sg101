"""
Move the shuffled order and today's photo out of the Sequence and Current rows.

Sequence held the photo ids in order as one comma-separated string. Each photo
now carries its own place in that order, counting from 1, and today's photo
becomes the first DailyPick, so the next pick is the one it would have been.
"""
from datetime import datetime, time

from django.db import migrations
from django.utils import timezone


def to_rotation(apps, schema_editor):
    Photo = apps.get_model('potd', 'Photo')
    Sequence = apps.get_model('potd', 'Sequence')
    Current = apps.get_model('potd', 'Current')
    DailyPick = apps.get_model('potd', 'DailyPick')

    sequence = Sequence.objects.filter(pk=1).first()
    order = [int(pk) for pk in sequence.seq.split(',')] if sequence else []
    positions = {pk: n for n, pk in enumerate(order, start=1)}

    photos = list(Photo.objects.all())
    for photo in photos:
        # A photo the sequence lacks has still been shown before. 0 brings it
        # in at the next reshuffle, where None would have it debut again.
        photo.rotation_position = positions.get(photo.pk, 0)
        photo.approved_at = timezone.make_aware(
            datetime.combine(photo.date_added, time()))
    Photo.objects.bulk_update(photos, ['rotation_position', 'approved_at'])

    current = Current.objects.filter(pk=1).first()
    if current:
        DailyPick.objects.create(date=timezone.localdate(),
                                 photo_id=current.potd_id,
                                 position=positions.get(current.potd_id))


def to_sequence(apps, schema_editor):
    Photo = apps.get_model('potd', 'Photo')
    Sequence = apps.get_model('potd', 'Sequence')
    Current = apps.get_model('potd', 'Current')
    DailyPick = apps.get_model('potd', 'DailyPick')

    picks = DailyPick.objects.order_by('-date')
    latest = picks.first()
    current = latest.photo_id if latest else None
    last = picks.exclude(position=None).first()
    resume_after = last.position if last else 0

    placed = Photo.objects.exclude(rotation_position=None).exclude(
        pk=current).order_by('rotation_position', 'pk')
    waiting = Photo.objects.filter(rotation_position=None).order_by(
        'approved_at', 'pk')

    # The old code showed whatever followed the current photo.
    order = [p.pk for p in placed if p.rotation_position <= resume_after]
    if current:
        order.append(current)
    order += [p.pk for p in waiting]
    order += [p.pk for p in placed if p.rotation_position > resume_after]

    if order:
        Sequence.objects.create(pk=1, seq=','.join(str(pk) for pk in order))
    if current:
        Current.objects.create(pk=1, potd_id=current)
    DailyPick.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('potd', '0002_photo_rotation_dailypick'),
    ]

    operations = [
        migrations.RunPython(to_rotation, to_sequence),
    ]
