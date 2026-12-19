"""
Tests for offering Ko-fi and Patreon.
"""
import importlib

from django.apps import apps as global_apps
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from elsewhere.models import SN_CACHE_KEY
from elsewhere.models import SocialNetwork
from elsewhere.models import SocialNetworkProfile

migration = importlib.import_module('elsewhere.migrations.0009_kofi_patreon')


class KofiPatreonTests(TestCase):

    def setUp(self):
        cache.delete(SN_CACHE_KEY)
        self.addCleanup(cache.delete, SN_CACHE_KEY)

    def test_the_links_they_make(self):
        user = User.objects.create_user('kelp', '', 'pw')
        for slug, name, url in (
                ('kofi', 'thevolcanos1', 'https://ko-fi.com/thevolcanos1'),
                ('patreon', 'thevolcanos1', 'https://www.patreon.com/thevolcanos1'),
                ('patreon', 'user?u=123456', 'https://www.patreon.com/user?u=123456')):
            with self.subTest(slug=slug, name=name):
                profile = SocialNetworkProfile(user=user, network_id=slug,
                                               username=name)
                self.assertEqual(profile.url, url)

    def test_running_again_creates_no_duplicates(self):
        before = SocialNetwork.objects.count()

        migration.add_networks(global_apps, None)

        self.assertEqual(SocialNetwork.objects.count(), before)

    def test_reversing_keeps_a_network_someone_picked(self):
        user = User.objects.create_user('kelp', '', 'pw')
        SocialNetworkProfile.objects.create(user=user, network_id='patreon',
                                            username='thevolcanos1')

        migration.remove_unused(global_apps, None)

        self.assertFalse(SocialNetwork.objects.filter(slug='kofi').exists())
        self.assertTrue(SocialNetwork.objects.filter(slug='patreon').exists())
