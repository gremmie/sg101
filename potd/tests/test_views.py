"""Tests for the photo of the day pages."""
from datetime import date, datetime, timedelta
from unittest.mock import patch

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


class RotationLineTests(TestCase):

    def setUp(self):
        # Two days before the end of the month, by the local clock.
        patcher = patch('django.utils.timezone.localdate',
                        return_value=date(2027, 1, 30))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_rotation_day(self):
        photos = [make_photo(n) for n in (1, 2, 3)]
        DailyPick.objects.create(date=date(2027, 1, 30), photo=photos[1],
                                 position=2)

        response = self.client.get(reverse('potd-view'))

        # The next shuffle is on February 1.
        self.assertContains(
            response, 'This photo is #2 of 3 in the current rotation. The next '
            'shuffle is expected around February 2027.')
        self.assertNotContains(response, 'first appearance')

    def test_a_debut_day(self):
        make_photo(1)
        DailyPick.objects.create(date=date(2027, 1, 30), photo=make_photo(0))

        response = self.client.get(reverse('potd-view'))

        self.assertContains(
            response, "This is this photo's first appearance as photo of the "
            'day. It joins the rotation at the next shuffle, expected around '
            'February 2027.')
        self.assertNotContains(response, 'in the current rotation')

    def test_an_archive_page_does_not_say(self):
        photo = make_photo(1)
        DailyPick.objects.create(date=date(2027, 1, 30), photo=photo, position=1)

        response = self.client.get(reverse('potd-archive', args=[photo.pk]))

        self.assertNotContains(response, 'shuffle')


class PhotoLinkTests(TestCase):

    def test_the_photo_links_to_its_full_size_file(self):
        photo = make_photo(1)

        response = self.client.get(reverse('potd-archive', args=[photo.pk]))

        self.assertContains(
            response,
            '<a href="{0}" title="View full size">'
            '<img src="{0}" alt="photo"></a>'.format(photo.photo.url), html=True)


class DescriptionTests(TestCase):

    LEGACY = ('<p dir="ltr">Photo by <span class="x">'
              '<a href="http://example.com/" target="_blank">Al</a></span></p>')

    def page(self, **fields):
        photo = make_photo(1, **fields)
        return self.client.get(reverse('potd-archive', args=[photo.pk]))

    def test_markdown_is_rendered(self):
        response = self.page(description='Played *loud*')

        self.assertContains(response, 'Played <em>loud</em>')

    def test_unsafe_html_in_the_markdown_is_removed(self):
        response = self.page(
            description='Hi <script>alert("x")</script>'
                        '<b onclick="alert(1)">there</b>')

        self.assertContains(response, '<b>there</b>')
        self.assertNotContains(response, 'alert("x")</script>')
        self.assertNotContains(response, 'onclick="alert(1)"')

    def test_an_old_description_is_served_untouched(self):
        self.assertContains(self.page(legacy_description=self.LEGACY),
                            self.LEGACY)

    def test_markdown_takes_the_place_of_an_old_description(self):
        response = self.page(description='New words',
                             legacy_description=self.LEGACY)

        self.assertContains(response, 'New words')
        self.assertNotContains(response, self.LEGACY)

    def test_only_an_old_description_is_centered(self):
        self.assertContains(self.page(description='New'),
                            '<div class="potd-description member-content">')
        self.assertContains(self.page(legacy_description=self.LEGACY),
                            '<div class="text-center member-content">')

    def test_no_description_at_all(self):
        self.assertContains(self.page(), 'member-content"></div>')

    def test_the_date_shown_is_the_local_one(self):
        response = self.page(
            date_added=timezone.make_aware(datetime(2026, 7, 4, 21, 0)))

        self.assertContains(response, 'on 04 July 2026')
