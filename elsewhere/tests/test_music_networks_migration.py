"""
Tests for offering Bandcamp, SoundCloud, Vimeo and MeWe.
"""
import importlib

from django.apps import apps as global_apps
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from elsewhere.models import SN_CACHE_KEY
from elsewhere.models import SocialNetwork
from elsewhere.models import SocialNetworkProfile

migration = importlib.import_module('elsewhere.migrations.0006_music_networks')

SLUGS = {'bandcamp', 'bandcampfan', 'mewe', 'soundcloud', 'vimeo'}


class MusicNetworksTests(TestCase):

    def setUp(self):
        cache.delete(SN_CACHE_KEY)
        self.addCleanup(cache.delete, SN_CACHE_KEY)

    def test_the_networks_are_offered(self):
        self.assertEqual(
            set(SocialNetwork.objects.filter(slug__in=SLUGS)
                .values_list('slug', flat=True)), SLUGS)

    def test_the_links_they_make(self):
        user = User.objects.create_user('kelp', '', 'pw')
        for slug, name, url in (
                ('bandcamp', 'kelpband', 'https://kelpband.bandcamp.com'),
                ('bandcampfan', 'jimmy', 'https://bandcamp.com/jimmy'),
                ('mewe', 'jimmy', 'https://mewe.com/i/jimmy'),
                ('soundcloud', 'kelpband', 'https://soundcloud.com/kelpband'),
                ('vimeo', 'kelpband', 'https://vimeo.com/kelpband')):
            with self.subTest(slug=slug):
                profile = SocialNetworkProfile(user=user, network_id=slug,
                                               username=name)
                self.assertEqual(profile.url, url)

    def test_running_again_creates_no_duplicates(self):
        before = SocialNetwork.objects.count()

        migration.add_networks(global_apps, None)

        self.assertEqual(SocialNetwork.objects.count(), before)

    def test_reversing_keeps_a_network_someone_picked(self):
        user = User.objects.create_user('kelp', '', 'pw')
        SocialNetworkProfile.objects.create(user=user, network_id='soundcloud',
                                            username='kelpband')

        migration.remove_unused(global_apps, None)

        self.assertEqual(
            set(SocialNetwork.objects.filter(slug__in=SLUGS)
                .values_list('slug', flat=True)), {'soundcloud'})
        self.assertTrue(SocialNetwork.objects.filter(slug='facebook').exists())
