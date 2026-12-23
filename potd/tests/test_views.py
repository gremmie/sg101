"""Tests for what the site shows as today's photo."""
from datetime import timedelta

from django.template import Context, Template
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from potd.models import DailyPick
from potd.tests.factories import make_photo


class TodaysPhotoTests(TestCase):

    def setUp(self):
        self.old, self.new = make_photo(1), make_photo(2)
        today = timezone.localdate()
        # The newer day first, so insertion order cannot pass for date order.
        DailyPick.objects.create(date=today, photo=self.new, position=2)
        DailyPick.objects.create(date=today - timedelta(days=1), photo=self.old,
                                 position=1)

    def test_the_page_shows_the_latest_pick(self):
        response = self.client.get(reverse('potd-view'))

        self.assertEqual(response.context['potd'], self.new)

    def test_the_latest_pick_stays_up_when_a_day_is_missed(self):
        DailyPick.objects.filter(photo=self.new).delete()

        response = self.client.get(reverse('potd-view'))

        self.assertEqual(response.context['potd'], self.old)

    def test_the_sidebar_block_shows_it(self):
        self.new.caption = 'Sidebar caption'
        self.new.save()

        html = Template('{% load potd_tags %}{% photo_of_the_day %}').render(
            Context())

        self.assertIn('Sidebar caption', html)

    def test_only_todays_photo_takes_comments(self):
        self.assertTrue(self.new.can_comment_on())
        self.assertFalse(self.old.can_comment_on())

    def test_no_photo(self):
        for case in ('its photo was deleted', 'no picks'):
            with self.subTest(case=case):
                DailyPick.objects.update(photo=None)
                if case == 'no picks':
                    DailyPick.objects.all().delete()
                response = self.client.get(reverse('potd-view'))
                self.assertContains(response, "there doesn't seem to be a photo")
                self.assertFalse(self.new.can_comment_on())
