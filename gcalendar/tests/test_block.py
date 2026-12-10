"""Tests for the upcoming events block in the sidebar."""
import datetime
import re

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from gcalendar.models import Event


EMPTY = 'No upcoming events'


class UpcomingEventsBlockTestCase(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user('organizer', '', 'pw')
        self.today = timezone.localdate()

    def get_page(self):
        # A page that says nothing about events, so only the sidebar can.
        return self.client.get(reverse('contact-form'))

    def block(self):
        """The rendered block, cut out of the page."""
        html = self.get_page().content.decode()
        match = re.search(r'<div class="side-block-v3[^"]*">\s*<div[^>]*>\s*'
                          r'<h5><i class="fi-calendar"></i> Upcoming Events.*?'
                          r'</div>\s*</div>', html, re.S)
        self.assertIsNotNone(match, 'no upcoming events block on the page')
        return match.group(0)

    def make_event(self, what, days, length=0, status=Event.ON_CAL):
        start = self.today + datetime.timedelta(days=days)
        return Event.objects.create(
            user=self.user, what=what, status=status, start_date=start,
            end_date=start + datetime.timedelta(days=length))

    def test_the_next_five_events_in_date_order(self):
        for days in (6, 2, 4, 1, 5, 3):
            self.make_event('Gig in %d days' % days, days)
        block = self.block()
        titles = re.findall(r'>Gig in (\d) days<', block)
        self.assertEqual(titles, ['1', '2', '3', '4', '5'])

    def test_each_event_shows_its_date_and_links_to_the_calendar(self):
        event = self.make_event('The Bambi Molesters', 3)
        block = self.block()
        url = reverse('gcalendar-index')
        self.assertIn('<a href="%s"' % url, block)
        self.assertIn(event.start_date.strftime('%b ') +
                      str(event.start_date.day), block)
        self.assertIn('The Bambi Molesters', block)

    def test_the_date_is_bold_text_outside_the_link(self):
        event = self.make_event('The Bambi Molesters', 3)
        date = event.start_date.strftime('%b ') + str(event.start_date.day)
        self.assertIn('<strong>%s</strong> <a href=' % date, self.block())

    def test_a_long_title_is_shortened_with_the_full_title_on_hover(self):
        title = ('De Volharding Presenteert op Vrijdag '
                 '(De Volharding presents on Friday): El RAY!')
        self.make_event(title, 3)
        block = self.block()
        self.assertIn('title="%s"' % title,
                      block)
        self.assertIn('>De Volharding Presenteert op Vrijdag (De…</a>',
                      block)

    def test_a_short_title_is_shown_whole(self):
        self.make_event('Los Straitjackets', 3)
        self.assertIn('>Los Straitjackets</a>', self.block())

    def test_an_event_from_today_shows(self):
        self.make_event('Tonight', 0)
        self.assertIn('Tonight', self.block())

    def test_a_past_event_does_not_show(self):
        self.make_event('Last week', -7)
        self.assertNotIn('Last week', self.block())

    def test_a_festival_that_has_started_still_shows(self):
        self.make_event('Surf Guitar Summit', -1, length=2)
        self.assertIn('Surf Guitar Summit', self.block())

    def test_only_events_on_the_calendar_show(self):
        for status, _name in Event.STATUS_CHOICES:
            self.make_event('Status %d' % status, 1, status=status)
        block = self.block()
        self.assertEqual(re.findall(r'>Status (\d)<', block),
                         [str(Event.ON_CAL)])

    def test_with_no_events_it_says_so_and_links_the_calendar(self):
        block = self.block()
        self.assertIn(EMPTY, block)
        self.assertIn('href="%s"' % reverse('gcalendar-index'), block)

    def test_it_sits_right_below_the_photo_of_the_day(self):
        html = self.get_page().content.decode()
        potd = html.index('Photo of the Day')
        events = html.index('Upcoming Events')
        polls = html.index('Current Polls')
        self.assertLess(potd, events)
        self.assertLess(events, polls)

    def test_a_new_event_shows_at_once(self):
        self.assertIn(EMPTY, self.block())
        self.make_event('Los Straitjackets', 2)
        block = self.block()
        self.assertIn('Los Straitjackets', block)
        self.assertNotIn(EMPTY, block)

    def test_a_deleted_event_goes_at_once(self):
        event = self.make_event('Los Straitjackets', 2)
        self.assertIn('Los Straitjackets', self.block())
        event.delete()
        self.assertIn(EMPTY, self.block())
