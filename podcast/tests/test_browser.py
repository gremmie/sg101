"""Browser tests for the podcast app's pages."""
import datetime

from django.urls import reverse
from playwright.sync_api import expect

from core.tests.browser import BrowserTestCase
from podcast.models import Channel, Item


class EpisodePlayerTestCase(BrowserTestCase):

    def setUp(self):
        super().setUp()
        channel = Channel.objects.create(
                title='Podcast', link='https://surfguitar101.com/podcast/', language='en',
                copyright='(C)', subtitle='Surf music', author='Podcasters',
                description='Surf music.', owner_name='Owner', owner_email='podcast@example.com',
                image='podcast/podcast_logo.jpg', category='Music', explicit='no', keywords='surf')
        self.item = Item.objects.create(
                channel=channel, title='Episode 15', author='Podcasters', subtitle='Fifteen',
                summary='An episode.',
                enclosure_url='https://example.com/podcast/sg101-15.mp3',
                alt_enclosure_url='https://example.com/podcast/sg101-15.m4a',
                enclosure_length=1000, enclosure_type='audio/mpeg', guid='sg101-15',
                pubdate=datetime.datetime(2012, 12, 30, tzinfo=datetime.timezone.utc),
                duration='01:19:30', keywords='surf', explicit='no')
        # The media lives elsewhere; nothing here should wait on it.
        self.page.route('https://example.com/**', lambda route: route.abort())

    def test_the_player_fits_a_phone(self):
        for width in (320, 360):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 800})
                self.page.goto(self.live_server_url + reverse('podcast-detail', args=[self.item.pk]))
                self.assertLessEqual(self.page.evaluate(
                    'document.documentElement.scrollWidth - window.innerWidth'), 0)
                expect(self.page.locator('audio[controls]')).to_be_visible()

    def test_the_player_offers_the_m4a_first(self):
        self.page.goto(self.live_server_url + reverse('podcast-detail', args=[self.item.pk]))
        expect(self.page.locator('audio source')).to_have_count(2)
        self.assertEqual(self.page.locator('audio source').evaluate_all('ss => ss.map(s => s.src)'),
                         [self.item.alt_enclosure_url, self.item.enclosure_url])
