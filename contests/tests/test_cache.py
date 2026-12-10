"""The cached contests block in the sidebar follows changes to contests."""
import datetime

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from contests.models import Contest


class ContestsBlockCacheTestCase(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def get_page(self):
        # A page that says nothing about contests, so only the sidebar can.
        return self.client.get(reverse('contact-form'))

    def make_contest(self):
        now = timezone.now()
        return Contest.objects.create(
            title='Win a Jaguar', slug='jaguar', description='A guitar.',
            is_public=True, creation_date=now - datetime.timedelta(days=1),
            end_date=now + datetime.timedelta(days=30))

    def test_a_new_contest_shows_at_once(self):
        self.assertContains(self.get_page(), 'No contests at this time')
        self.make_contest()
        response = self.get_page()
        self.assertContains(response, 'Win a Jaguar')
        self.assertNotContains(response, 'No contests at this time')

    def test_a_deleted_contest_goes_at_once(self):
        contest = self.make_contest()
        self.assertNotContains(self.get_page(), 'No contests at this time')
        contest.delete()
        self.assertContains(self.get_page(), 'No contests at this time')
