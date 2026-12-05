"""Browser tests for what every page wearing `v3/base.html` shares."""
import re

from django.contrib.auth.models import User
from django.urls import reverse
from playwright.sync_api import expect

from core.tests.browser import BrowserTestCase
from messages.models import Message


PHONE = {'width': 375, 'height': 812}


class PhoneMenuTestCase(BrowserTestCase):
    """Below medium width the main menu hides behind a menu icon."""

    def setUp(self):
        super().setUp()
        self.page.set_viewport_size(PHONE)
        self.page.goto(self.live_server_url + reverse('polls-main'))
        self.icon = self.page.locator('#small-menu .menu-icon')
        # The menu's own box has no height (its children float), so the test
        # watches one of its top-level links instead.
        self.forums = self.page.locator('#medium-menu a', has_text='Forums').first
        expect(self.forums).to_be_hidden()

    def test_tapping_the_menu_icon_opens_the_menu(self):
        self.icon.click()
        expect(self.forums).to_be_visible()

    def test_an_empty_data_toggle_raises_no_error(self):
        # Foundation 6.2.0's docs show the icon with no value, and jQuery 3
        # rejects the '#' selector it built from one.
        self.page.evaluate("""() => {
            const toggle = document.createElement('span');
            toggle.id = 'empty-toggle';
            toggle.setAttribute('data-toggle', '');
            toggle.textContent = 'toggle';
            document.body.prepend(toggle);
        }""")
        self.page.locator('#empty-toggle').click()

    def test_the_menu_icon_opens_the_menu_from_the_keyboard(self):
        self.icon.focus()
        expect(self.icon).to_be_focused()
        self.page.keyboard.press('Enter')
        expect(self.forums).to_be_visible()


class PhoneHeaderTestCase(BrowserTestCase):
    """The top bar fits a phone for the longest username the site allows."""

    def setUp(self):
        super().setUp()
        self.member = User.objects.create_user('KawangaNuts99999_OzziLopez_999', '', 'pw')
        # The unread badge is the widest the top bar gets.
        Message.objects.create(sender=User.objects.create_user('pjmoto', '', 'pw'),
                               receiver=self.member, subject='Hi', message='Hello')
        self.login(self.member)

    def load(self, width):
        self.page.set_viewport_size({'width': width, 'height': 800})
        self.page.goto(self.live_server_url + reverse('polls-main'))

    def test_the_header_fits_a_phone(self):
        for width in (320, 360):
            with self.subTest(width=width):
                self.load(width)
                expect(self.page.get_by_role('button', name='Logout')).to_be_visible()
                self.assertLessEqual(self.page.evaluate(
                    'document.documentElement.scrollWidth - window.innerWidth'), 0)

    def test_logout_works_on_a_phone(self):
        self.load(320)
        self.page.get_by_role('button', name='Logout').click()
        expect(self.page.locator('#base-header').get_by_role('link', name='Login')).to_be_visible()

    def test_an_unread_message_shows_on_a_phone(self):
        self.load(320)
        expect(self.page.locator('#base-header .badge')).to_have_text('1')
        expect(self.page.locator('#base-header .badge')).to_be_visible()

    def test_the_messages_link_shows_with_nothing_unread(self):
        Message.objects.all().delete()
        self.load(320)
        expect(self.page.locator('#base-header .badge')).to_have_count(0)
        expect(self.page.locator('#base-header .fi-mail')).to_be_visible()

    def test_the_messages_link_keeps_its_name_on_a_phone(self):
        # Shown as an icon, the link still reads as Private Messages.
        self.load(320)
        expect(self.page.locator('#base-header').get_by_role(
            'link', name=re.compile('^Private Messages'))).to_be_visible()


class AnonymousPhoneHeaderTestCase(BrowserTestCase):

    def test_the_header_fits_a_phone(self):
        for width in (320, 360):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 800})
                self.page.goto(self.live_server_url + reverse('polls-main'))
                self.assertLessEqual(self.page.evaluate(
                    'document.documentElement.scrollWidth - window.innerWidth'), 0)


class HeaderAlignmentTestCase(BrowserTestCase):
    """The header's blocks end where the page's content does."""

    RIGHT_EDGES = '''() => {
        const right = sel => document.querySelector(sel).getBoundingClientRect().right;
        const content = document.querySelector('.small-12.medium-9.columns');
        return {
            content: right('.small-12.medium-9.columns') -
                parseFloat(getComputedStyle(content).paddingRight),
            search: right('#top-search button'),
            banner: right('#logo-row img[alt="SG101 Banner"]'),
            menu: right('#main-menu'),
        };
    }'''

    def test_the_header_lines_up_with_the_content(self):
        # The page's row is 1200 px wide at most: at 1190 it fills the window,
        # at 1280 it's a little narrower, at 1920 much narrower.
        for width in (1190, 1280, 1920):
            self.page.set_viewport_size({'width': width, 'height': 900})
            self.page.goto(self.live_server_url + reverse('polls-main'))
            edges = self.page.evaluate(self.RIGHT_EDGES)
            for name in ('search', 'banner', 'menu'):
                with self.subTest(width=width, block=name):
                    self.assertAlmostEqual(edges[name], edges['content'], delta=1)


class PhoneBannerTestCase(BrowserTestCase):
    """The phone-width banner (an Orbit) shows its slides at small width.

    It is hidden from medium up, so a page that loads wide measures it as 0
    high; it has to measure again when the layout narrows.
    """

    WIDE = {'width': 1280, 'height': 900}
    NARROW = {'width': 402, 'height': 900}
    HEIGHTS = """() => ({
        banner: document.querySelector('.orbit .orbit-container').getBoundingClientRect().height,
        logo: document.querySelector('.orbit img[alt="SG101 logo"]').getBoundingClientRect().height,
    })"""

    def load(self, size):
        self.page.set_viewport_size(size)
        self.page.goto(self.live_server_url + reverse('polls-main'))

    def wait_for_banner(self):
        self.page.wait_for_function(
            "document.querySelector('.orbit .orbit-container').getBoundingClientRect().height > 0",
            timeout=3000)
        return self.page.evaluate(self.HEIGHTS)

    def test_the_banner_shows_after_the_layout_narrows(self):
        self.load(self.WIDE)
        self.page.set_viewport_size(self.NARROW)
        heights = self.wait_for_banner()
        self.assertGreater(heights['logo'], 0)

    def test_loaded_at_phone_width_the_banner_is_unchanged(self):
        self.load(self.NARROW)
        heights = self.wait_for_banner()
        self.assertAlmostEqual(heights['banner'], 102, delta=3)
        self.assertGreater(heights['logo'], 0)
        self.page.locator('.orbit .orbit-next').click()
        expect(self.page.locator('.orbit-slide').nth(1)).to_have_class(re.compile('is-active'))

    def test_the_shown_slide_stays_shown_after_narrowing_twice(self):
        # Re-measuring hides every slide but one; it has to keep the one
        # showing, not go back to the first.
        self.load(self.WIDE)
        self.page.set_viewport_size(self.NARROW)
        self.wait_for_banner()
        self.page.locator('.orbit .orbit-next').click()
        second = self.page.locator('.orbit-slide').nth(1)
        expect(second).to_have_class(re.compile('is-active'))
        self.page.set_viewport_size(self.WIDE)
        # Foundation debounces its resize trigger, so wait for the re-measure
        # after narrowing before looking at the slide.
        self.page.evaluate("""() => {
            window.remeasured = 0;
            $('.orbit').on('resizeme.zf.trigger', () => window.remeasured++);
        }""")
        self.page.set_viewport_size(self.NARROW)
        self.page.wait_for_function('window.remeasured > 0', timeout=3000)
        self.wait_for_banner()
        expect(second).to_be_visible()
