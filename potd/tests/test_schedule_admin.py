"""Tests for the schedule that the admin shows."""
from datetime import date
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from potd.models import DailyPick
from potd.tests.factories import make_photo


PENDING = 'admin:potd_pendingphoto_changelist'
QUEUE = 'admin:potd_queuedphoto_changelist'


class ScheduleTestCase(TestCase):

    def setUp(self):
        self.client.force_login(
            User.objects.create_superuser('boss', 'b@example.com', 'pw'))
        patcher = patch('django.utils.timezone.localdate',
                        return_value=date(2027, 1, 30))
        patcher.start()
        self.addCleanup(patcher.stop)
        # Today's photo, with one more to come in this rotation.
        self.today = make_photo(1, caption='Today')
        make_photo(2, caption='Rotating')
        DailyPick.objects.create(date=date(2027, 1, 30), photo=self.today,
                                 position=1)


class PendingListSummaryTests(ScheduleTestCase):

    def test_it_gives_the_queue_and_the_next_shuffle(self):
        make_photo(approved=2, caption='Later <b>')
        make_photo(approved=1, caption='Sooner')

        response = self.client.get(reverse(PENDING))

        self.assertContains(response, 'Next shuffle: February 3, 2027')
        page = ' '.join(response.content.decode().split())
        self.assertIn('Sooner (January 31, 2027), '
                      'Later &lt;b&gt; (February 1, 2027)', page)
        self.assertContains(response, 'href="%s"' % reverse(QUEUE))

    def test_with_nothing_waiting(self):
        response = self.client.get(reverse(PENDING))

        self.assertContains(response, 'Next shuffle: February 1, 2027')
        self.assertContains(response, 'No photos are waiting to debut')


class QueueTests(ScheduleTestCase):

    def test_it_lists_only_the_waiting_photos_in_order(self):
        later = make_photo(approved=2, caption='Later')
        sooner = make_photo(approved=1, caption='Sooner')
        make_photo(0, caption='Debuted')

        response = self.client.get(reverse(QUEUE))

        self.assertEqual([p.pk for p in response.context['cl'].result_list],
                         [sooner.pk, later.pk])
        # The headings don't offer another order.
        self.assertNotContains(response, '?o=')

    def test_it_says_when_each_one_runs(self):
        make_photo(approved=2, caption='Later')
        make_photo(approved=1, caption='Sooner')

        response = self.client.get(reverse(QUEUE))

        page = response.content.decode()
        places = [page.index(text) for text in (
            'Sooner', 'Jan. 31, 2027', 'Later', 'Feb. 1, 2027')]
        self.assertEqual(places, sorted(places))

    def test_the_titles_link_to_the_photos(self):
        photo = make_photo(caption='<i>Title')

        response = self.client.get(reverse(QUEUE))

        self.assertContains(response, '<a href="%s">&lt;i&gt;Title</a>' % reverse(
            'admin:potd_photo_change', args=[photo.pk]))

    def test_it_is_read_only(self):
        photo = make_photo()

        self.assertEqual(self.client.get(
            reverse('admin:potd_queuedphoto_add')).status_code, 403)
        for page in ('change', 'delete'):
            with self.subTest(page=page):
                url = reverse('admin:potd_queuedphoto_%s' % page, args=[photo.pk])
                self.assertEqual(self.client.post(
                    url, {'post': 'yes'}).status_code, 403)
        self.assertNotContains(self.client.get(reverse(QUEUE)), 'delete_selected')
