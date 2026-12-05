"""Browser tests for the polls app's pages."""
import datetime

from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import expect

from core.tests.browser import BrowserTestCase
from comments.models import Comment
from polls.models import Poll


class PollCommentTestCase(BrowserTestCase):
    """Posting a comment on an open poll, which comments.js adds without a reload."""

    def setUp(self):
        super().setUp()
        now = timezone.now()
        poll = Poll.objects.create(start_date=now - datetime.timedelta(7),
                                   end_date=now + datetime.timedelta(7),
                                   question='Favorite reverb?')
        self.login(User.objects.create_user('pjmoto', '', 'pw'))
        self.page.goto(self.live_server_url + reverse('polls-detail', args=[poll.pk]))

    def test_a_posted_comment_is_numbered_and_counted(self):
        self.page.locator('#id_comment').fill('Fender, always')
        self.page.locator('#comment-form-post').click()
        comment = self.page.locator('#comment-container > div').last
        expect(comment).to_contain_text('Fender, always')
        expect(comment.locator('.comment-list')).to_have_text('1.')
        expect(self.page.locator('#comment-count')).to_have_text('1')


class LongLinkCommentTestCase(BrowserTestCase):
    """A comment holding a long link doesn't widen the page."""

    def test_a_long_link_in_a_comment_fits(self):
        now = timezone.now()
        poll = Poll.objects.create(start_date=now - datetime.timedelta(7),
                                   end_date=now + datetime.timedelta(7),
                                   question='Favorite reverb?')
        Comment.objects.create(content_object=poll, ip_address='192.0.2.1',
                               user=User.objects.create_user('pjmoto', '', 'pw'),
                               comment='See https://example.com/' + 'a1b2c3d4e5' * 18)
        for width in (320, 1280):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 800})
                self.page.goto(self.live_server_url + reverse('polls-detail', args=[poll.pk]))
                expect(self.page.locator('.comment-text')).to_be_visible()
                self.assertLessEqual(self.page.evaluate(
                    'document.documentElement.scrollWidth - window.innerWidth'), 0)
