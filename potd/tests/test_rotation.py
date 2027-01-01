"""Tests for the daily pick, the debut queue and the projected dates."""
from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch

from django.test import TestCase

from potd import rotation
from potd.models import DailyPick, Photo
from potd.tests.factories import make_photo


DAY = date(2027, 1, 10)


def day(n):
    return DAY + timedelta(days=n)


def pick_days(first, last):
    """Run the pick for days first..last and return the photo ids chosen."""
    return [rotation.pick(day(n)).photo_id for n in range(first, last + 1)]


class PickTests(TestCase):

    def test_takes_the_next_position_and_counts_the_showing(self):
        first, second = make_photo(1), make_photo(2)
        DailyPick.objects.create(date=day(0), photo=first, position=1)

        chosen = rotation.pick(day(1))

        self.assertEqual((chosen.date, chosen.photo, chosen.position),
                         (day(1), second, 2))
        second.refresh_from_db()
        first.refresh_from_db()
        self.assertEqual((first.potd_count, second.potd_count), (0, 1))

    def test_a_second_run_on_the_same_day_changes_nothing(self):
        for position in (1, 2, 3):
            make_photo(position)

        chosen = rotation.pick(day(0))
        again = rotation.pick(day(0))

        self.assertEqual(again, chosen)
        self.assertEqual(DailyPick.objects.count(), 1)
        self.assertEqual(sum(Photo.objects.values_list('potd_count', flat=True)), 1)

    def test_losing_a_race_returns_the_winner_and_undoes_the_rest(self):
        winner = DailyPick.objects.create(date=day(0), photo=make_photo(1),
                                          position=1)
        waiting = make_photo()

        # What the loser sees: no pick yet when it looks, one when it inserts.
        with patch('potd.rotation._pick_for', return_value=None):
            chosen = rotation.pick(day(0))

        self.assertEqual(chosen, winner)
        waiting.refresh_from_db()
        self.assertIsNone(waiting.rotation_position)
        self.assertEqual(waiting.potd_count, 0)

    def test_defaults_to_the_local_date(self):
        make_photo(1)
        # 05:30 UTC on the 11th is still the evening of the 10th in Chicago.
        moment = datetime(2027, 1, 11, 5, 30, tzinfo=dt_timezone.utc)

        with patch('django.utils.timezone.now', return_value=moment):
            self.assertEqual(rotation.pick().date, date(2027, 1, 10))

    def test_no_photos_at_all(self):
        self.assertIsNone(rotation.pick(day(0)))
        self.assertFalse(DailyPick.objects.exists())

    def test_a_gap_left_by_a_deleted_photo_is_skipped(self):
        photos = [make_photo(n) for n in (1, 2, 3)]
        rotation.pick(day(0))
        photos[1].delete()

        self.assertEqual(rotation.pick(day(1)).photo, photos[2])

    def test_deleting_a_shown_photo_does_not_rewind_the_rotation(self):
        photos = [make_photo(n) for n in (1, 2, 3)]
        pick_days(0, 1)
        photos[1].delete()

        self.assertEqual(rotation.pick(day(2)).photo, photos[2])


class DebutTests(TestCase):

    def test_debuts_run_in_approval_order_ahead_of_the_rotation(self):
        make_photo(1)
        later = make_photo(approved=20)
        earlier = make_photo(approved=10)

        self.assertEqual(pick_days(0, 1), [earlier.pk, later.pk])

    def test_a_debut_records_no_position(self):
        photo = make_photo()

        self.assertIsNone(rotation.pick(day(0)).position)
        photo.refresh_from_db()
        self.assertEqual((photo.rotation_position, photo.potd_count), (0, 1))

    def test_the_rotation_resumes_where_it_was_after_a_debut(self):
        photos = [make_photo(n) for n in (1, 2, 3)]
        pick_days(0, 1)
        debut = make_photo()

        self.assertEqual(pick_days(2, 3), [debut.pk, photos[2].pk])

    def test_a_debuted_photo_waits_for_the_reshuffle(self):
        rotating = [make_photo(n).pk for n in (1, 2, 3)]
        debut = make_photo().pk

        shown = pick_days(0, 3)
        self.assertEqual(shown, [debut] + rotating)

        # The next cycle shows all four, once each.
        self.assertCountEqual(pick_days(4, 7), [debut] + rotating)


class ReshuffleTests(TestCase):

    def test_after_the_last_photo_everything_gets_a_new_position(self):
        for position in (0, 1, 2, 3):
            make_photo(position)
        pick_days(0, 2)

        chosen = rotation.pick(day(3))

        self.assertEqual(chosen.position, 1)
        self.assertCountEqual(
            Photo.objects.values_list('rotation_position', flat=True),
            [1, 2, 3, 4])

    def test_the_order_is_random(self):
        for position in range(1, 5):
            make_photo(position)
        pick_days(0, 3)

        with patch('potd.rotation.random.shuffle',
                   side_effect=lambda items: items.reverse()) as shuffle:
            rotation.pick(day(4))

        shuffle.assert_called_once()
        self.assertEqual(
            list(Photo.objects.order_by('pk').values_list('rotation_position',
                                                          flat=True)),
            [4, 3, 2, 1])


class ProjectionTests(TestCase):

    def project(self, photos, today):
        return ([rotation.projected_run_date(p, today) for p in photos],
                rotation.next_reshuffle_date(today))

    def test_projections_match_the_picks_that_follow(self):
        for position in range(1, 6):
            make_photo(position)
        pick_days(0, 1)
        queued = [make_photo(approved=n) for n in (1, 2)]

        run_dates, reshuffle = self.project(queued, day(1))

        with patch('potd.rotation._reshuffle',
                   side_effect=rotation._reshuffle) as shuffler:
            actual = {}
            shuffled_on = None
            for n in range(2, 12):
                actual.setdefault(rotation.pick(day(n)).photo_id, day(n))
                if shuffler.called and shuffled_on is None:
                    shuffled_on = day(n)

        self.assertEqual(run_dates, [actual[p.pk] for p in queued])
        self.assertEqual(run_dates, [day(2), day(3)])
        self.assertEqual(reshuffle, shuffled_on)

    def test_a_day_still_without_its_pick_is_the_first_one_open(self):
        make_photo(1)
        rotation.pick(day(0))
        queued = make_photo()

        self.assertEqual(self.project([queued], day(1)), ([day(1)], day(2)))

    def test_photos_approved_at_the_same_moment_get_different_days(self):
        queued = [make_photo(approved=5), make_photo(approved=5)]

        run_dates, _ = self.project(queued, day(0))

        self.assertEqual(run_dates, [day(0), day(1)])
        self.assertEqual(pick_days(0, 1), [p.pk for p in queued])

    def test_a_photo_that_has_debuted_has_no_run_date(self):
        self.assertIsNone(rotation.projected_run_date(make_photo(3), day(0)))


class ScheduleSummaryTests(TestCase):

    def test_it_matches_the_picks_that_follow(self):
        for position in (1, 2, 3):
            make_photo(position)
        rotation.pick(day(0))
        later, sooner = make_photo(approved=2), make_photo(approved=1)

        summary = rotation.schedule_summary(day(0))

        self.assertEqual(summary.queued, [(sooner, day(1)), (later, day(2))])
        self.assertEqual(pick_days(1, 2), [sooner.pk, later.pk])
        with patch('potd.rotation._reshuffle',
                   side_effect=rotation._reshuffle) as shuffler:
            pick_days(3, 4)
            shuffler.assert_not_called()
            rotation.pick(day(5))
            shuffler.assert_called_once()
        self.assertEqual(summary.next_reshuffle, day(5))

    def test_with_nothing_waiting(self):
        make_photo(1)
        rotation.pick(day(0))

        self.assertEqual(rotation.schedule_summary(day(0)), ([], day(1)))


class RotationStatusTests(TestCase):

    def test_a_rotation_day(self):
        # One that has debuted isn't in this rotation, nor is one waiting to.
        for position in (0, 1, 2, 3, None):
            make_photo(position)
        DailyPick.objects.create(
            date=day(0), photo=Photo.objects.get(rotation_position=2), position=2)

        status = rotation.rotation_status(day(0))

        self.assertEqual(status, (False, 2, 3, day(3)))

    def test_a_debut_day(self):
        make_photo(1)
        make_photo()
        rotation.pick(day(0))

        status = rotation.rotation_status(day(0))

        self.assertTrue(status.is_debut)
        self.assertEqual(status.next_reshuffle, day(2))

    def test_deleted_photos_are_not_counted(self):
        photos = [make_photo(n) for n in (1, 2, 3, 4)]
        pick_days(0, 2)
        photos[0].delete()
        photos[3].delete()

        status = rotation.rotation_status(day(2))

        self.assertEqual((status.number, status.total), (2, 2))

    def test_the_day_of_a_reshuffle(self):
        for position in (0, 1, 2):
            make_photo(position)
        pick_days(0, 2)

        self.assertEqual(rotation.rotation_status(day(2)), (False, 1, 3, day(5)))

    def test_a_late_pick_describes_the_photo_still_showing(self):
        for position in (1, 2, 3):
            make_photo(position)
        rotation.pick(day(0))

        self.assertEqual(rotation.rotation_status(day(1)), (False, 1, 3, day(3)))

    def test_no_photo_of_the_day(self):
        self.assertIsNone(rotation.rotation_status(day(0)))

        make_photo(1)
        rotation.pick(day(0)).photo.delete()
        self.assertIsNone(rotation.rotation_status(day(0)))
