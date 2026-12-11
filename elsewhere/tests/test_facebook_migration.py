"""
Tests for pointing Facebook links at facebook.com/<name>.

The old template, profile.php?id=%s, only worked for a numeric ID. Most
members entered a username or pasted their whole profile address instead, so
most of the links were dead.
"""
import importlib

from django.apps import apps as global_apps
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from elsewhere.models import SocialNetwork
from elsewhere.models import SocialNetworkProfile
from elsewhere.models import get_social_network_data

migration = importlib.import_module('elsewhere.migrations.0005_facebook_profile_urls')


class FacebookPathTests(TestCase):
    """What a stored value becomes."""

    def assertPath(self, value, expected):
        self.assertEqual(migration.facebook_path(value), expected)

    def test_a_username_is_kept(self):
        self.assertPath('jimmy.strings', 'jimmy.strings')

    def test_a_numeric_id_is_kept(self):
        self.assertPath('100003331628143', '100003331628143')

    def test_surrounding_whitespace_is_dropped(self):
        self.assertPath('  jimmy.strings ', 'jimmy.strings')

    def test_a_profile_address_becomes_its_name(self):
        self.assertPath('https://www.facebook.com/jimmystrings', 'jimmystrings')
        self.assertPath('http://facebook.com/jimmy.strings', 'jimmy.strings')
        self.assertPath('https://www.facebook.com/jimmystrings/', 'jimmystrings')

    def test_tracking_parameters_are_dropped(self):
        self.assertPath('https://www.facebook.com/theband?ref=hl', 'theband')
        self.assertPath('https://www.facebook.com/theband?mibextid=wwXIfr',
                        'theband')
        self.assertPath('100003331628143&ref=tn_tnmn', '100003331628143')

    def test_a_profile_php_address_becomes_its_id(self):
        self.assertPath('https://www.facebook.com/profile.php?id=100090855933230',
                        '100090855933230')
        # The column is 64 characters, so pasted addresses arrive cut short.
        self.assertPath('https://www.facebook.com/profile.php?id=100069789192194&mibextid',
                        '100069789192194')

    def test_a_page_address_keeps_its_path(self):
        self.assertPath('https://www.facebook.com/The-Cliff-Divers-216218588415326/',
                        'The-Cliff-Divers-216218588415326')
        self.assertPath('https://www.facebook.com/pages/Surfonica/179246818797954',
                        'pages/Surfonica/179246818797954')

    def test_the_domain_without_com_is_recognized(self):
        self.assertPath('www.facebook/kelpband', 'kelpband')

    def test_a_leading_at_sign_is_dropped(self):
        self.assertPath('@thebeergut', 'thebeergut')

    def test_addresses_that_are_not_a_profile_are_left_alone(self):
        for value in (
                'https://www.facebook.com/search/top?q=Reverb%20Galaxy',
                'http://www.facebook.com/photo.php?fbid=304246012997984&set=a.105',
                'http://www.example.com/name/nm1140093/',
                'someone@example.com',
                'Jimmy Strings'):
            with self.subTest(value=value):
                self.assertPath(value, value)


class MigrationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('surfer', 'surfer@example.com', 'pw')

    def _profile(self, username):
        return SocialNetworkProfile.objects.create(
            user=self.user, network_id='facebook', username=username)

    def test_the_template_takes_a_name_or_an_id(self):
        url = SocialNetwork.objects.get(slug='facebook').url

        self.assertEqual(url, 'https://www.facebook.com/%s')

    def test_a_pasted_address_links_to_the_profile(self):
        profile = self._profile('https://www.facebook.com/jimmystrings?ref=hl')

        migration.point_at_names(global_apps, None)

        profile.refresh_from_db()
        self.assertEqual(profile.username, 'jimmystrings')
        self.assertEqual(profile.url, 'https://www.facebook.com/jimmystrings')

    def test_a_numeric_id_links_to_the_profile(self):
        profile = self._profile('100003331628143')

        migration.point_at_names(global_apps, None)

        profile.refresh_from_db()
        self.assertEqual(profile.url, 'https://www.facebook.com/100003331628143')

    def test_other_networks_are_untouched(self):
        other = SocialNetworkProfile.objects.create(
            user=self.user, network_id='twitter',
            username='https://www.facebook.com/jimmystrings')

        migration.point_at_names(global_apps, None)

        other.refresh_from_db()
        self.assertEqual(other.username, 'https://www.facebook.com/jimmystrings')

    def test_the_cached_template_is_replaced(self):
        migration.restore_template(global_apps, None)
        self.assertIn('profile.php', get_social_network_data()['facebook']['url'])

        migration.point_at_names(global_apps, None)

        self.assertEqual(get_social_network_data()['facebook']['url'],
                         'https://www.facebook.com/%s')

    def test_reversing_restores_the_template_only(self):
        profile = self._profile('https://www.facebook.com/jimmystrings')
        migration.point_at_names(global_apps, None)

        migration.restore_template(global_apps, None)

        profile.refresh_from_db()
        self.assertEqual(profile.username, 'jimmystrings')
        self.assertEqual(SocialNetwork.objects.get(slug='facebook').url,
                         'https://www.facebook.com/profile.php?id=%s')

    def tearDown(self):
        cache.delete('elsewhere_sn_data')
