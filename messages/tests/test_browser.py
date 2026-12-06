"""Browser tests for the messages app's pages."""
from django.contrib.auth.models import User
from django.urls import reverse
from playwright.sync_api import expect

from core.tests.browser import BrowserTestCase
from messages.models import Message


class ViewMessageBrowserTestCase(BrowserTestCase):

    def test_a_long_link_and_a_long_name_fit_a_phone(self):
        sender = User.objects.create_user('KawangaNuts99999_OzziLopez_999', '', 'pw')
        receiver = User.objects.create_user('pjmoto', '', 'pw')
        msg = Message.objects.create(sender=sender, receiver=receiver, subject='Sketches',
                                     message='See https://example.com/' + 'a1b2c3d4e5' * 18)
        self.login(receiver)
        for width in (320, 360):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 800})
                self.page.goto(self.live_server_url + reverse('messages-view', args=[msg.pk]))
                expect(self.page.locator('table.pm')).to_be_visible()
                self.assertLessEqual(self.page.evaluate(
                    'document.documentElement.scrollWidth - window.innerWidth'), 0)
