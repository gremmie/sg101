"""
Unit tests for the potd application tasks.

"""
from django.test import TestCase

from potd.models import DailyPick, Photo
from potd.tasks import pick_potd


class PickPotdTestCase(TestCase):
    """Testing the pick_potd celery task."""
    fixtures = ['potd_test.json']

    def test_picks_the_next_photo_in_the_rotation(self):
        pick_potd.s().apply()

        self.assertEqual(DailyPick.objects.current_photo().pk, 2)
        self.assertEqual(Photo.objects.get(pk=2).potd_count, 6)
