"""The cached poll block in the sidebar follows changes to polls."""
import datetime

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from polls.models import Poll


class PollBlockCacheTestCase(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def get_page(self):
        # A page that says nothing about polls, so only the sidebar can.
        return self.client.get(reverse('contact-form'))

    def make_poll(self):
        return Poll.objects.create(
            start_date=timezone.now() - datetime.timedelta(days=1),
            is_enabled=True,
            question='Best reverb tank?')

    def test_a_new_poll_shows_at_once(self):
        self.assertContains(self.get_page(), 'No polls at this time')
        self.make_poll()
        response = self.get_page()
        self.assertContains(response, 'Best reverb tank?')
        self.assertNotContains(response, 'No polls at this time')

    def test_a_deleted_poll_goes_at_once(self):
        poll = self.make_poll()
        self.assertContains(self.get_page(), 'Best reverb tank?')
        poll.delete()
        self.assertContains(self.get_page(), 'No polls at this time')
