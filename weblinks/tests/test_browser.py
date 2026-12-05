"""Browser tests for the weblinks app's pages."""
from django.contrib.auth.models import User
from django.urls import reverse

from core.tests.browser import BrowserTestCase


class NavigationMenuBrowserTestCase(BrowserTestCase):

    def test_a_members_menu_fits_a_tablet(self):
        # A member's menu has one more item, Add Link, than a visitor's.
        self.login(User.objects.create_user('pjmoto', '', 'pw'))
        self.page.goto(self.live_server_url + reverse('weblinks-add_link'))
        for width in (640, 768, 1023):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 800})
                self.page.reload()
                self.assertLessEqual(self.page.evaluate(
                    'document.documentElement.scrollWidth - window.innerWidth'), 0)
