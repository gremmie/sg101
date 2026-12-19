"""
Tests for the network seed data.

The seeding used to be a post_migrate receiver that re-ran on every migrate.
These cover what replaced it, as a freshly migrated database holds it.

Tests that re-ran the seed migration's functions against an existing database
went when the instant messenger tables were dropped: those functions write to
the messengers as well as the networks, and the messengers' tables are gone.
"""
import importlib

from django.contrib.staticfiles import finders
from django.db import connection
from django.test import TestCase

from elsewhere.models import SocialNetwork
from elsewhere.models import SocialNetworkProfile


class SeededDataTests(TestCase):
    """What a freshly migrated database holds."""

    def test_only_the_networks_in_use_are_seeded(self):
        # 15 in use when the list was pruned, 7 added since, and Multiply
        # retired.
        self.assertEqual(SocialNetwork.objects.count(), 21)

    def test_no_post_migrate_receiver_remains(self):
        with self.assertRaises(ImportError):
            importlib.import_module('elsewhere.management')

    def test_every_social_url_is_https(self):
        for network in SocialNetwork.objects.all():
            with self.subTest(slug=network.slug):
                self.assertTrue(network.url.startswith('https://'), network.url)

    def test_the_stale_templates_were_refreshed(self):
        urls = dict(SocialNetwork.objects.values_list('slug', 'url'))

        self.assertEqual(urls['twitter'], 'https://x.com/%s')
        self.assertEqual(urls['pandora'], 'https://www.pandora.com/profile/%s')
        self.assertEqual(urls['foursquare'], 'https://foursquare.com/user?uid=%s')

    def test_every_network_has_a_slug_that_fits_network_id(self):
        # network_id is a CharField(max_length=16); a longer slug would be
        # unstorable on the profile row that has to point at it.
        width = SocialNetworkProfile._meta.get_field('network_id').max_length

        for network in SocialNetwork.objects.all():
            with self.subTest(slug=network.slug):
                self.assertTrue(network.slug)
                self.assertLessEqual(len(network.slug), width)

    def test_every_seeded_icon_file_exists(self):
        for network in SocialNetwork.objects.all():
            with self.subTest(slug=network.slug):
                self.assertIsNotNone(
                    finders.find('elsewhere/' + network.icon),
                    'missing icon file for %s' % network.slug)

    def test_the_slugs_in_use_are_the_ones_members_already_stored(self):
        # Not round-tripped through slugify: these are the values sitting in
        # production rows, and every one of them has to keep resolving.
        # Multiply has since been retired with its one row, and the last
        # seven were added afterwards.
        self.assertEqual(
            set(SocialNetwork.objects.values_list('slug', flat=True)),
            {'facebook', 'twitter', 'youtube', 'myspace', 'tumblr', 'linkedin',
             'reddit', 'lastfm', 'flickr', 'foursquare', 'pandora', 'goodreads',
             'github', 'redbubble',
             'bandcamp', 'bandcampfan', 'mewe', 'soundcloud', 'vimeo',
             'kofi', 'patreon'})

    def test_the_instant_messenger_tables_are_gone(self):
        tables = connection.introspection.table_names()

        self.assertIn('elsewhere_socialnetworkprofile', tables)
        self.assertNotIn('elsewhere_instantmessenger', tables)
        self.assertNotIn('elsewhere_instantmessengerprofile', tables)
