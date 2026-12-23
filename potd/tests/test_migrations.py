"""Tests for moving the old photo sequence into the rotation.

The tables being moved out of no longer exist in a freshly migrated database,
so these step the app back to the schema that had them and forward again. All
of it happens inside the test's transaction and is rolled back with it.
"""
from datetime import date, timedelta

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase
from django.utils import timezone

from potd import rotation
from potd.models import DailyPick, Photo

BOTH = [('potd', '0002_photo_rotation_dailypick')]
MOVED = [('potd', '0003_sequence_to_rotation')]
LATEST = [('potd', '0004_delete_current_sequence')]


def migrate(target):
    # Postgres will not alter a table with foreign key checks still pending.
    with connection.cursor() as cursor:
        cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')
    MigrationExecutor(connection).migrate(target)
    return MigrationExecutor(connection).loader.project_state(target).apps


class SequenceToRotationTests(TestCase):

    def setUp(self):
        self.apps = migrate(BOTH)
        user = self.apps.get_model('auth', 'User').objects.create(username='u')
        self.OldPhoto = self.apps.get_model('potd', 'Photo')
        self.ids = [self.OldPhoto.objects.create(
            photo='x.jpg', caption=str(n), description='', user=user,
            date_added=date(2010, 7, n + 1)).pk for n in range(4)]

    def set_old(self, order, current):
        self.apps.get_model('potd', 'Sequence').objects.create(
            pk=1, seq=','.join(str(self.ids[n]) for n in order))
        self.apps.get_model('potd', 'Current').objects.create(
            pk=1, potd_id=self.ids[current])

    def forward(self):
        migrate(LATEST)

    def tomorrow(self, n=1):
        return timezone.localdate() + timedelta(days=n)

    def test_the_rotation_carries_on_after_todays_photo(self):
        self.set_old([2, 0, 3, 1], current=0)
        self.forward()

        positions = dict(Photo.objects.values_list('pk', 'rotation_position'))
        self.assertEqual([positions[self.ids[n]] for n in (2, 0, 3, 1)],
                         [1, 2, 3, 4])
        self.assertEqual(DailyPick.objects.current_photo().pk, self.ids[0])
        self.assertEqual(
            [rotation.pick(self.tomorrow(n)).photo_id for n in (1, 2)],
            [self.ids[3], self.ids[1]])

    def test_existing_photos_do_not_debut_again(self):
        # Photo 1 is missing from the sequence.
        self.set_old([2, 0, 3], current=0)
        self.forward()

        self.assertFalse(rotation.queue().exists())
        self.assertEqual(Photo.objects.get(pk=self.ids[1]).rotation_position, 0)

    def test_approval_time_is_the_local_start_of_the_day_added(self):
        self.set_old([0, 1, 2, 3], current=0)
        self.forward()

        approved = timezone.localtime(Photo.objects.get(pk=self.ids[2]).approved_at)
        self.assertEqual(approved.strftime('%Y-%m-%d %H:%M'), '2010-07-03 00:00')

    def test_a_database_with_no_sequence_or_current(self):
        self.forward()

        self.assertFalse(DailyPick.objects.exists())
        self.assertIn(rotation.pick(self.tomorrow()).photo_id, self.ids)

    def old_order(self):
        apps = migrate(BOTH)
        seq = apps.get_model('potd', 'Sequence').objects.get(pk=1).seq
        current = apps.get_model('potd', 'Current').objects.get(pk=1).potd_id
        order = [self.ids.index(int(pk)) for pk in seq.split(',')]
        return order, self.ids.index(current)

    def test_it_reverses(self):
        self.set_old([2, 0, 3, 1], current=0)
        self.forward()

        self.assertEqual(self.old_order(), ([2, 0, 3, 1], 0))

    def test_reversing_keeps_a_debut_and_the_queue_next_in_line(self):
        self.set_old([2, 0], current=2)
        self.forward()
        # 3 debuts today, after 2 was shown; 1 is still waiting.
        Photo.objects.filter(pk=self.ids[1]).update(rotation_position=None)
        DailyPick.objects.create(date=self.tomorrow(), position=None,
                                 photo_id=self.ids[3])

        order, current = self.old_order()

        self.assertEqual(current, 3)
        self.assertEqual(order, [2, 3, 1, 0])
