"""The cached countdown in the page header follows changes to events."""
import datetime

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from countdown.models import Event


class CountdownCacheTestCase(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def get_page(self):
        # A page that says nothing about events, so only the header can.
        return self.client.get(reverse('contact-form'))

    def make_event(self):
        return Event.objects.create(
            name='Surf Guitar Summit', url='https://example.com/',
            event_date=timezone.now() + datetime.timedelta(days=10),
            is_active=True)

    def test_a_new_event_shows_at_once(self):
        self.assertNotContains(self.get_page(), 'Surf Guitar Summit')
        self.make_event()
        self.assertContains(self.get_page(), 'Surf Guitar Summit')

    def test_a_deleted_event_goes_at_once(self):
        event = self.make_event()
        self.assertContains(self.get_page(), 'Surf Guitar Summit')
        event.delete()
        self.assertNotContains(self.get_page(), 'Surf Guitar Summit')
