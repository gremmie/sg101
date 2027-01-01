"""Browser tests for the photo of the day pages."""
from django.urls import reverse

from core.tests.browser import BrowserTestCase
from potd.tests.factories import make_member, make_pending


class SubmitPageTestCase(BrowserTestCase):

    def test_the_page_fits_a_phone(self):
        self.login(make_member())
        # As long as a title can be, with nowhere to break it.
        make_pending(caption='W' * 128)
        make_pending()
        for state, photos in (('form', 2), ('limit', 3)):
            if state == 'limit':
                make_pending()
            for width in (320, 400):
                with self.subTest(state=state, width=width):
                    self.page.set_viewport_size({'width': width, 'height': 800})
                    self.page.goto(self.live_server_url + reverse('potd-submit'))
                    self.assertEqual(
                        self.page.get_by_role('button', name='Withdraw').count(),
                        photos)
                    self.assertEqual(self.page.evaluate(
                        'document.documentElement.scrollWidth'
                        ' - window.innerWidth'), 0)
