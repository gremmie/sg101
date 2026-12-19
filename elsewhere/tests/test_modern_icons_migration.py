"""
Tests for the one set of icons, X for Twitter, and retiring Multiply.
"""
import importlib

from django.apps import apps as global_apps
from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.core.cache import cache
from django.test import TestCase

from elsewhere.models import SN_CACHE_KEY
from elsewhere.models import SocialNetwork
from elsewhere.models import SocialNetworkProfile

migration = importlib.import_module('elsewhere.migrations.0007_modern_icons')


class ModernIconsTests(TestCase):

    def setUp(self):
        cache.delete(SN_CACHE_KEY)
        self.addCleanup(cache.delete, SN_CACHE_KEY)

    def test_every_network_but_linkedin_and_mewe_has_an_svg(self):
        for network in SocialNetwork.objects.exclude(slug__in=['linkedin', 'mewe']):
            with self.subTest(slug=network.slug):
                self.assertTrue(network.icon.endswith('.svg'), network.icon)

    def test_twitter_is_shown_as_x_under_its_old_slug(self):
        user = User.objects.create_user('kelp', '', 'pw')
        row = SocialNetworkProfile.objects.create(user=user, network_id='twitter',
                                                  username='kelpband')

        self.assertEqual(row.name, 'X')
        self.assertEqual(row.icon_name, 'x.svg')
        self.assertEqual(row.url, 'https://x.com/kelpband')

    def test_multiply_is_retired(self):
        self.assertFalse(SocialNetwork.objects.filter(slug='multiply').exists())

    def test_a_multiply_row_goes_with_it(self):
        user = User.objects.create_user('kelp', '', 'pw')
        SocialNetwork.objects.create(slug='multiply', **migration.MULTIPLY)
        SocialNetworkProfile.objects.create(user=user, network_id='multiply',
                                            username='kelp')
        SocialNetworkProfile.objects.create(user=user, network_id='facebook',
                                            username='kelp')

        migration.modernize(global_apps, None)

        self.assertEqual(
            list(SocialNetworkProfile.objects.values_list('network_id', flat=True)),
            ['facebook'])
        self.assertFalse(SocialNetwork.objects.filter(slug='multiply').exists())

    def test_reversing_restores_names_icons_and_multiply(self):
        migration.restore(global_apps, None)

        twitter = SocialNetwork.objects.get(slug='twitter')
        self.assertEqual((twitter.name, twitter.icon), ('Twitter', 'twitter.png'))
        self.assertEqual(SocialNetwork.objects.get(slug='youtube').icon, 'youtube.png')
        self.assertTrue(SocialNetwork.objects.filter(slug='multiply').exists())

    def test_every_new_icon_file_exists(self):
        for old, new in migration.ICONS.values():
            with self.subTest(icon=new):
                self.assertIsNotNone(finders.find('elsewhere/' + new))
