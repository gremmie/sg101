"""
Tests for the network choice fields.

The choices are built from the database every time a form is constructed, so
what a member can pick follows the seeded rows rather than anything frozen at
import time.
"""
from django.core.cache import cache
from django.test import TestCase

from elsewhere.models import IM_CACHE_KEY
from elsewhere.models import SN_CACHE_KEY
from elsewhere.models import SocialNetwork
from elsewhere.models import SocialNetworkForm


class SocialNetworkFormTests(TestCase):

    def setUp(self):
        cache.delete(SN_CACHE_KEY)
        cache.delete(IM_CACHE_KEY)
        self.addCleanup(cache.delete, SN_CACHE_KEY)
        self.addCleanup(cache.delete, IM_CACHE_KEY)

    def test_the_choices_are_the_seeded_networks(self):
        choices = SocialNetworkForm().fields['network_id'].choices

        self.assertEqual(choices[0][0], '')
        self.assertEqual(len(choices), SocialNetwork.objects.count() + 1)
        self.assertIn(('facebook', 'Facebook'), choices)

    def test_a_retired_network_is_not_offered(self):
        self.assertNotIn(
            'catster', [value for value, label in
                        SocialNetworkForm().fields['network_id'].choices])

    def test_the_choices_are_ordered_by_name(self):
        # Created last so it sorts first. Without an explicit ordering the
        # database hands rows back in insertion order, which for the seeded
        # list alone is alphabetical already and would prove nothing.
        SocialNetwork.objects.create(name='Aardvark', slug='aardvark',
                                     url='https://aardvark.example.com/%s',
                                     identifier='Username', icon='')

        labels = [label for value, label in
                  SocialNetworkForm().fields['network_id'].choices[1:]]

        self.assertEqual(labels[0], 'Aardvark')
        self.assertEqual(labels, sorted(labels, key=str.lower))

    def test_a_network_added_later_is_offered_at_once(self):
        # The managers memoized this dict for the life of the process, so a new
        # network went unoffered until a restart however often the cache
        # expired.
        SocialNetworkForm()

        SocialNetwork.objects.create(name='Newcomer', slug='newcomer',
                                     url='https://new.example.com/%s',
                                     identifier='Username', icon='')

        self.assertIn(('newcomer', 'Newcomer'),
                      SocialNetworkForm().fields['network_id'].choices)


class UsernameCleaningTests(TestCase):
    """The form stores the name a link needs, whatever was pasted."""

    def setUp(self):
        cache.delete(SN_CACHE_KEY)
        self.addCleanup(cache.delete, SN_CACHE_KEY)

    def form(self, network_id, username):
        return SocialNetworkForm({'network_id': network_id, 'username': username})

    def test_a_pasted_address_is_stored_as_the_name(self):
        form = self.form('soundcloud', 'https://soundcloud.com/kelpband?utm_source=x')

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['username'], 'kelpband')
        self.assertEqual(form.save(commit=False).username, 'kelpband')

    def test_the_link_made_from_it_is_the_profile(self):
        form = self.form('bandcamp', 'https://kelpband.bandcamp.com/album/tides')
        self.assertTrue(form.is_valid(), form.errors)

        self.assertEqual(form.save(commit=False).url, 'https://kelpband.bandcamp.com')

    def test_the_wrong_bandcamp_is_saved_as_the_right_one(self):
        form = self.form('bandcamp', 'https://bandcamp.com/jimmystrings')
        self.assertTrue(form.is_valid(), form.errors)

        profile = form.save(commit=False)
        self.assertEqual(profile.network_id, 'bandcampfan')
        self.assertEqual(profile.url, 'https://bandcamp.com/jimmystrings')

    def test_an_address_from_another_site_is_refused(self):
        form = self.form('soundcloud', 'https://www.facebook.com/kelpband')

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['username'], [
            "That isn't a SoundCloud address. Enter your SoundCloud "
            "username, or paste the address of your profile."])

    def test_an_address_that_is_not_a_profile_is_refused(self):
        form = self.form('facebook', 'https://www.facebook.com/search/top?q=kelp')

        self.assertFalse(form.is_valid())
        self.assertIn("isn't a profile", form.errors['username'][0])

    def test_the_identifier_reads_naturally_in_the_message(self):
        form = self.form('goodreads', 'https://www.facebook.com/kelpband')

        self.assertFalse(form.is_valid())
        self.assertIn('Enter your GoodReads user ID,', form.errors['username'][0])

    def test_a_youtube_channel_address_gets_its_own_message(self):
        form = self.form('youtube', 'https://www.youtube.com/channel/UC123')

        self.assertFalse(form.is_valid())
        self.assertIn('youtube.com/@', form.errors['username'][0])

    def test_nothing_left_after_trimming_is_refused(self):
        form = self.form('twitter', '@')

        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['username'], ['Enter your username.'])

    def test_a_switch_to_a_network_no_longer_offered_is_not_made(self):
        SocialNetwork.objects.filter(slug='bandcampfan').delete()

        form = self.form('bandcamp', 'https://bandcamp.com/jimmystrings')

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['network_id'], 'bandcamp')
