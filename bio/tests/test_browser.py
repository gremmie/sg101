"""Browser tests for the bio app's pages."""
from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse
from playwright.sync_api import expect

from core.tests.browser import BrowserTestCase
from elsewhere.models import InstantMessenger
from elsewhere.models import InstantMessengerProfile
from elsewhere.models import SocialNetwork
from elsewhere.models import SocialNetworkProfile
from elsewhere.models import WebsiteProfile


# An allowed image host with https is returned as-is, without a fetch.
HOT_LINK_URL = 'https://surfguitar101.com/static/img/test.jpg'

CARET_TEXT = 'first\nsecond'
CARET = len('first')
IMAGE_AT_CARET = 'first\n![image]({})\nsecond'.format(HOT_LINK_URL)


class EditProfilePostBoxTestCase(BrowserTestCase):
    """The profile edit page has two post boxes sharing one set of modals."""
    fixtures = ['smilies.json']

    def setUp(self):
        super().setUp()
        # The smiley picker reads smileys through get_smilies, which caches them.
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user('pjmoto', '', 'pw')
        self.login(self.user)
        self.page.goto(self.live_server_url + reverse('bio-edit_profile'))
        self.profile_text = self.page.locator('#id_profile_text')
        self.signature = self.page.locator('#id_signature')
        self.profile_text.fill(CARET_TEXT)
        self.signature.fill(CARET_TEXT)

    def hot_link_into(self, textarea):
        textarea.evaluate('(t, i) => { t.focus(); t.setSelectionRange(i, i); }', CARET)
        editor = self.page.locator('.v3-editor', has=textarea)
        editor.locator('.editor-hot-link').click()
        self.page.locator('#hot-link-form input[name="url"]').fill(HOT_LINK_URL)
        self.page.locator('#hot-link-form-submit').click()
        expect(self.page.locator('#hot-link-modal')).to_be_hidden()

    def test_a_code_in_flight_goes_into_the_box_its_upload_began_from(self):
        """Opening the modal from another box makes that one active; the upload
        already under way still belongs to the first."""
        held = []
        self.page.route('**' + reverse('user_photos-upload_ajax_v3'),
                        lambda route: held.append(route))
        modal = self.page.locator('#upload-modal')
        boxes = {box: self.page.locator('.v3-editor', has=box)
                 for box in (self.profile_text, self.signature)}
        boxes[self.profile_text].locator('.editor-upload').click()
        expect(modal).to_be_visible()
        modal.locator('input[name="image_file"]').set_input_files(
            {'name': 'a.png', 'mimeType': 'image/png', 'buffer': b'unread'})
        self.page.locator('#photo-upload-submit').click()
        for _ in range(50):
            if held:
                break
            self.page.wait_for_timeout(100)
        self.assertEqual(len(held), 1)

        modal.get_by_role('button', name='Close modal').last.click()
        expect(modal).to_be_hidden()
        boxes[self.signature].locator('.editor-upload').click()
        expect(modal).to_be_visible()
        held[0].fulfill(json={'error_msg': '', 'url': HOT_LINK_URL})

        expect(self.page.locator('#photo-status')).to_have_text('1 of 1 added')
        expect(self.profile_text).not_to_have_value(CARET_TEXT)
        expect(self.signature).to_have_value(CARET_TEXT)

    def test_hot_link_goes_into_the_second_box_when_its_button_is_used(self):
        self.hot_link_into(self.signature)
        expect(self.signature).to_have_value(IMAGE_AT_CARET)
        expect(self.profile_text).to_have_value(CARET_TEXT)

    def test_hot_link_goes_into_the_first_box_when_its_button_is_used(self):
        self.hot_link_into(self.profile_text)
        expect(self.profile_text).to_have_value(IMAGE_AT_CARET)
        expect(self.signature).to_have_value(CARET_TEXT)

    def test_closing_a_modal_by_mouse_returns_focus_to_the_link_that_opened_it(self):
        # Both boxes have a Preview link opening the one shared modal. Focusing
        # every opening link in turn would end on the second box's, so the
        # first box's is the one that shows focus went back to the link used.
        preview = self.page.locator('.v3-editor', has=self.profile_text).locator('.editor-preview')
        preview.click()
        modal = self.page.locator('#preview-modal')
        expect(modal).to_be_visible()
        modal.locator('button.button').click()
        expect(modal).to_be_hidden()
        expect(preview).to_be_focused()

    def test_smileys_go_into_the_box_last_clicked_into(self):
        # The picker leaves the page usable, so the member can move to the
        # other box without closing it.
        self.page.locator('.v3-editor', has=self.profile_text).locator('.editor-smiley').click()
        modal = self.page.locator('#smiley-modal')
        expect(modal).to_be_visible()
        self.signature.evaluate('(t, i) => { t.focus(); t.setSelectionRange(i, i); }', CARET)
        modal.locator('button[data-code=":-)"]').click()
        expect(self.signature).to_have_value('first :-)\nsecond')
        expect(self.profile_text).to_have_value(CARET_TEXT)

    def open_first_box_preview(self):
        preview = self.page.locator('.v3-editor', has=self.profile_text).locator('.editor-preview')
        preview.click()
        modal = self.page.locator('#preview-modal')
        expect(modal).to_be_visible()
        # Reveal binds its key handlers in a setTimeout(0) after opening; one
        # more lets them in first.
        self.page.evaluate('new Promise(resolve => setTimeout(resolve, 0))')
        return preview, modal

    def test_closing_a_modal_with_escape_returns_focus_to_the_link_that_opened_it(self):
        preview, modal = self.open_first_box_preview()
        self.page.keyboard.press('Escape')
        expect(modal).to_be_hidden()
        expect(preview).to_be_focused()

    def test_escape_with_focus_outside_the_modal_returns_focus_to_the_link_that_opened_it(self):
        # With focus inside, the modal's own key handler closes it, and closing
        # unbinds the window's before the key reaches it. This reaches that one.
        preview, modal = self.open_first_box_preview()
        self.page.evaluate('document.activeElement.blur()')
        self.page.keyboard.press('Escape')
        expect(modal).to_be_hidden()
        expect(preview).to_be_focused()

    def test_closing_a_modal_with_enter_returns_focus_to_the_link_that_opened_it(self):
        preview, modal = self.open_first_box_preview()
        modal.locator('button.button').focus()
        self.page.keyboard.press('Enter')
        expect(modal).to_be_hidden()
        # Foundation 6.2.0 moved focus again from a setTimeout(1) on Enter, so
        # the assertion waits for a timer queued after it.
        self.page.evaluate('new Promise(resolve => setTimeout(resolve, 1))')
        expect(preview).to_be_focused()


def assert_directly_under(test, widget, field):
    """Assert widget's top edge meets field's bottom, and their left edges align.

    jQuery UI positions its widgets against the field. When that fails, as
    1.11.0's autocomplete does on jQuery 3, the widget still shows, at the
    page's top-left.
    """
    widget_box = widget.bounding_box()
    field_box = field.bounding_box()
    test.assertAlmostEqual(widget_box['y'], field_box['y'] + field_box['height'], delta=5)
    test.assertAlmostEqual(widget_box['x'], field_box['x'], delta=5)


class EditProfileDatepickerTestCase(BrowserTestCase):
    """The birthday field on the profile edit page opens jQuery UI's datepicker."""

    def setUp(self):
        super().setUp()
        self.login(User.objects.create_user('pjmoto', '', 'pw'))
        self.page.goto(self.live_server_url + reverse('bio-edit_profile'))

    def test_datepicker_opens_under_the_birthday_field(self):
        birthday = self.page.locator('#id_birthday')
        birthday.focus()
        datepicker = self.page.locator('#ui-datepicker-div')
        expect(datepicker).to_be_visible()
        assert_directly_under(self, datepicker, birthday)


class MemberSearchAutocompleteTestCase(BrowserTestCase):
    """The member search field suggests usernames with jQuery UI's autocomplete."""

    def setUp(self):
        super().setUp()
        User.objects.create_user('brianneal', '', 'pw')
        self.login(User.objects.create_user('pjmoto', '', 'pw'))
        self.page.goto(self.live_server_url + reverse('bio-member_search'))

    def test_suggestions_appear_under_the_search_field(self):
        username = self.page.locator('#id_username')
        username.press_sequentially('br')
        menu = self.page.locator('ul.ui-autocomplete')
        expect(menu).to_be_visible()
        expect(menu).to_contain_text('brianneal')
        assert_directly_under(self, menu, username)


class ViewProfileBrowserTestCase(BrowserTestCase):

    def test_a_long_username_fits_a_tablet(self):
        # The longest username the site allows, one unbroken word in the title.
        subject = User.objects.create_user('KawangaNuts99999_OzziLopez_999', '', 'pw')
        self.login(User.objects.create_user('pjmoto', '', 'pw'))
        self.page.goto(self.live_server_url +
                       reverse('bio-view_profile', args=[subject.username]))
        for width in (640, 768, 1023):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 800})
                self.page.reload()
                self.assertLessEqual(self.page.evaluate(
                    'document.documentElement.scrollWidth - window.innerWidth'), 0)


class EditElsewhereBrowserTestCase(BrowserTestCase):
    """The elsewhere links page: trash buttons beside each entry, and a fit on phones."""

    def setUp(self):
        super().setUp()
        # The network list is cached; a stale one would hide the entries.
        cache.clear()
        self.addCleanup(cache.clear)
        # A live-server test empties every table between tests, the networks
        # the migrations seeded included, and an entry whose network is gone
        # is not listed.
        SocialNetwork.objects.get_or_create(slug='youtube', defaults={
            'name': 'YouTube', 'url': 'https://www.youtube.com/user/%s',
            'identifier': 'Username', 'icon': 'youtube.svg'})
        InstantMessenger.objects.get_or_create(slug='aim', defaults={
            'name': 'AIM', 'url': 'aim:goim?screenname=%s',
            'identifier': '', 'icon': 'aim.png'})
        self.user = User.objects.create_user('pjmoto', '', 'pw')
        SocialNetworkProfile.objects.create(user=self.user, network_id='youtube',
                                            username='pjmoto')
        InstantMessengerProfile.objects.create(user=self.user, network_id='aim',
                                               username='pjmoto')
        WebsiteProfile.objects.create(user=self.user, name='Moto Site',
                                      url='https://example.com/pjmoto')
        self.login(self.user)
        self.page.goto(self.live_server_url + reverse('bio-edit_elsewhere'))

    def delete(self, name):
        button = self.page.get_by_role('button', name='Delete {} link'.format(name))
        with self.page.expect_navigation():
            button.click()

    def test_the_trash_button_deletes_a_social_network(self):
        self.delete('YouTube')

        self.assertFalse(self.user.social_network_profiles.exists())
        self.assertTrue(self.user.website_profiles.exists())

    def test_the_trash_button_deletes_a_messenger(self):
        self.delete('AIM')

        self.assertFalse(self.user.instant_messenger_profiles.exists())

    def test_the_trash_button_deletes_a_website(self):
        self.delete('Moto Site')

        self.assertFalse(self.user.website_profiles.exists())
        self.assertTrue(self.user.social_network_profiles.exists())

    def test_the_trash_button_sits_on_the_line_of_its_link(self):
        for link, name in (('YouTube', 'YouTube'), ('pjmoto', 'AIM'),
                           ('Moto Site', 'Moto Site')):
            with self.subTest(name=name):
                link_box = self.page.get_by_role('link', name=link, exact=True).bounding_box()
                button_box = self.page.get_by_role(
                    'button', name='Delete {} link'.format(name)).bounding_box()
                link_middle = link_box['y'] + link_box['height'] / 2
                self.assertLess(button_box['y'], link_middle)
                self.assertGreater(button_box['y'] + button_box['height'], link_middle)
                self.assertGreater(button_box['x'], link_box['x'] + link_box['width'])

    def test_a_network_icon_is_a_quarter_larger_than_the_text(self):
        # The SVG icons have no size of their own: without one set on the img a
        # browser draws them at its default of 300 by 150.
        icon = self.page.get_by_role('img', name='YouTube')
        font_size = float(icon.evaluate(
            'el => getComputedStyle(el.parentElement).fontSize')[:-2])

        box = icon.bounding_box()

        self.assertEqual((box['width'], box['height']),
                         (font_size * 1.25, font_size * 1.25))

    def test_the_linkedin_square_meets_its_minimum_size(self):
        # LinkedIn's guidelines: the [in] square at least 21px tall on screen.
        # The square is 536 of the artwork's 540 rows; the rest of the image's
        # width is the registered mark beside it, which stays.
        SocialNetwork.objects.get_or_create(slug='linkedin', defaults={
            'name': 'LinkedIn', 'url': 'https://www.linkedin.com/in/%s',
            'identifier': 'Username', 'icon': 'linkedin.png'})
        cache.clear()
        SocialNetworkProfile.objects.create(user=self.user, network_id='linkedin',
                                            username='pjmoto')
        self.page.reload()

        box = self.page.get_by_role('img', name='LinkedIn').bounding_box()

        self.assertGreaterEqual(box['height'] * 536 / 540, 21)
        self.assertAlmostEqual(box['width'] / box['height'], 635 / 540, delta=0.02)

    def test_a_website_has_the_globe(self):
        # A glyph from the icon font: its ::before has to carry a character
        # and the element has to take up room, or the site's name stands bare.
        globe = self.page.locator('.elsewhere-list .fi-web')

        self.assertEqual(globe.count(), 1)
        self.assertNotIn(globe.evaluate(
            'el => getComputedStyle(el, "::before").content'), ('none', 'normal', '""'))
        self.assertGreater(globe.bounding_box()['width'], 0)

    def test_the_page_fits_a_phone(self):
        # The help's addresses are code, which does not wrap on its own.
        for width in (320, 400):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': 800})
                self.page.reload()
                self.assertLessEqual(self.page.evaluate(
                    'document.documentElement.scrollWidth - window.innerWidth'), 0)
