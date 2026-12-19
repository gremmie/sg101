"""
Tests for reading what a member typed into the name a network's link needs.
"""
from django.test import SimpleTestCase

from elsewhere.addresses import AddressError
from elsewhere.addresses import read


class ReadTestCase(SimpleTestCase):

    def assertReads(self, network, value, expected_network, expected_name):
        self.assertEqual(read(network, value), (expected_network, expected_name))

    def assertRefused(self, network, value, kind):
        with self.assertRaises(AddressError) as cm:
            read(network, value)
        self.assertEqual(cm.exception.kind, kind)


class PlainNameTests(ReadTestCase):

    def test_a_name_is_kept(self):
        self.assertReads('soundcloud', 'kelpband', 'soundcloud', 'kelpband')

    def test_a_dotted_name_is_not_taken_for_an_address(self):
        self.assertReads('facebook', 'jimmy.strings', 'facebook', 'jimmy.strings')

    def test_the_extras_are_trimmed(self):
        self.assertReads('twitter', '  @kelpband/ ', 'twitter', 'kelpband')
        self.assertReads('vimeo', 'kelpband?ref=x', 'vimeo', 'kelpband')

    def test_a_network_without_a_rule_keeps_an_address_as_typed(self):
        self.assertReads('newcomer', 'https://new.example.com/kelp',
                         'newcomer', 'https://new.example.com/kelp')


class NewNetworkTests(ReadTestCase):

    def test_soundcloud(self):
        self.assertReads('soundcloud',
                         'https://soundcloud.com/kelpband?utm_source=clipboard',
                         'soundcloud', 'kelpband')
        self.assertReads('soundcloud', 'https://m.soundcloud.com/kelpband/sets/tides',
                         'soundcloud', 'kelpband')

    def test_soundcloud_pages_that_are_not_members(self):
        self.assertRefused('soundcloud', 'https://soundcloud.com/discover', 'not-a-profile')
        self.assertRefused('soundcloud', 'https://on.soundcloud.com/a1b2c3', 'not-a-profile')

    def test_vimeo(self):
        self.assertReads('vimeo', 'vimeo.com/kelpband/', 'vimeo', 'kelpband')
        self.assertReads('vimeo', 'https://vimeo.com/user12345', 'vimeo', 'user12345')

    def test_a_vimeo_video_is_not_a_profile(self):
        self.assertRefused('vimeo', 'https://vimeo.com/123456789', 'not-a-profile')
        self.assertRefused('vimeo', 'https://vimeo.com/channels/staffpicks', 'not-a-profile')

    def test_mewe(self):
        self.assertReads('mewe', 'https://mewe.com/i/jimmystrings', 'mewe', 'jimmystrings')
        self.assertRefused('mewe', 'https://mewe.com/myworld', 'not-a-profile')

    def test_bandcamp_artist(self):
        self.assertReads('bandcamp', 'https://kelpband.bandcamp.com/album/tides',
                         'bandcamp', 'kelpband')
        self.assertReads('bandcamp', 'kelpband.bandcamp.com', 'bandcamp', 'kelpband')

    def test_bandcamp_fan(self):
        self.assertReads('bandcampfan', 'https://bandcamp.com/jimmystrings',
                         'bandcampfan', 'jimmystrings')
        self.assertReads('bandcampfan', 'bandcamp.com/jimmystrings/wishlist',
                         'bandcampfan', 'jimmystrings')

    def test_the_wrong_bandcamp_is_switched_to_the_right_one(self):
        self.assertReads('bandcamp', 'https://bandcamp.com/jimmystrings',
                         'bandcampfan', 'jimmystrings')
        self.assertReads('bandcampfan', 'https://kelpband.bandcamp.com/',
                         'bandcamp', 'kelpband')

    def test_bandcamp_pages_that_are_not_members(self):
        self.assertRefused('bandcamp', 'https://bandcamp.com/tag/surf', 'not-a-profile')
        self.assertRefused('bandcampfan', 'https://daily.bandcamp.com/features',
                           'not-a-profile')


class KofiPatreonTests(ReadTestCase):

    def test_kofi(self):
        self.assertReads('kofi', 'https://ko-fi.com/thevolcanos1', 'kofi', 'thevolcanos1')
        self.assertReads('kofi', 'ko-fi.com/thevolcanos1/shop', 'kofi', 'thevolcanos1')

    def test_kofi_pages_that_are_not_members(self):
        for value in ('https://ko-fi.com/s/a1b2c3', 'https://ko-fi.com/post/x-y',
                      'https://ko-fi.com/explore'):
            with self.subTest(value=value):
                self.assertRefused('kofi', value, 'not-a-profile')

    def test_patreon_reads_every_generation_of_page_address(self):
        for value in ('https://www.patreon.com/thevolcanos1',
                      'https://www.patreon.com/c/thevolcanos1',
                      'https://www.patreon.com/cw/thevolcanos1/posts',
                      'patreon.com/join/thevolcanos1'):
            with self.subTest(value=value):
                self.assertReads('patreon', value, 'patreon', 'thevolcanos1')

    def test_a_patreon_page_without_a_name_keeps_its_number(self):
        self.assertReads('patreon', 'https://www.patreon.com/user?u=123456',
                         'patreon', 'user?u=123456')

    def test_patreon_pages_that_are_not_members(self):
        for value in ('https://www.patreon.com/posts/tides-98765',
                      'https://www.patreon.com/home'):
            with self.subTest(value=value):
                self.assertRefused('patreon', value, 'not-a-profile')


class ExistingNetworkTests(ReadTestCase):

    def test_facebook(self):
        self.assertReads('facebook', 'https://www.facebook.com/jimmy.strings/',
                         'facebook', 'jimmy.strings')
        self.assertReads('facebook', 'https://www.facebook.com/theband?mibextid=wwXIfr',
                         'facebook', 'theband')
        self.assertReads('facebook', 'www.facebook/kelpband', 'facebook', 'kelpband')

    def test_a_facebook_numeric_profile(self):
        self.assertReads(
            'facebook',
            'https://www.facebook.com/profile.php?id=100069789192194&mibextid',
            'facebook', '100069789192194')

    def test_a_facebook_page_keeps_its_whole_path(self):
        self.assertReads('facebook',
                         'https://www.facebook.com/pages/Surfonica/179246818797954',
                         'facebook', 'pages/Surfonica/179246818797954')

    def test_facebook_pages_that_are_not_members(self):
        for value in ('https://www.facebook.com/search/top?q=Reverb%20Galaxy',
                      'http://www.facebook.com/photo.php?fbid=304246012997984',
                      'https://www.facebook.com/share/abc123/'):
            with self.subTest(value=value):
                self.assertRefused('facebook', value, 'not-a-profile')

    def test_twitter_reads_either_domain(self):
        self.assertReads('twitter', 'https://twitter.com/kelpband/status/1', 'twitter', 'kelpband')
        self.assertReads('twitter', 'https://x.com/kelpband', 'twitter', 'kelpband')

    def test_youtube_reads_a_username_or_a_handle(self):
        self.assertReads('youtube', 'https://www.youtube.com/user/kelpband',
                         'youtube', 'kelpband')
        self.assertReads('youtube', 'https://www.youtube.com/@kelpband/videos',
                         'youtube', 'kelpband')

    def test_a_youtube_address_without_a_name(self):
        for value in ('https://www.youtube.com/channel/UC1234567890',
                      'https://www.youtube.com/watch?v=abc',
                      'https://youtu.be/abc'):
            with self.subTest(value=value):
                self.assertRefused('youtube', value, 'youtube-channel')

    def test_the_rest(self):
        for network, value, name in (
                ('flickr', 'https://www.flickr.com/photos/kelp/123/', 'kelp'),
                ('foursquare', 'https://foursquare.com/user?uid=42', '42'),
                ('github', 'https://github.com/kelp/repo', 'kelp'),
                ('goodreads', 'https://www.goodreads.com/user/show/42-kelp', '42-kelp'),
                ('lastfm', 'https://www.last.fm/user/kelp', 'kelp'),
                ('linkedin', 'https://www.linkedin.com/in/jimmy-strings/', 'jimmy-strings'),
                ('myspace', 'https://myspace.com/kelp', 'kelp'),
                ('pandora', 'https://www.pandora.com/profile/kelp', 'kelp'),
                ('redbubble', 'https://www.redbubble.com/people/kelp/shop', 'kelp'),
                ('reddit', 'https://old.reddit.com/u/kelp', 'kelp'),
                ('reddit', 'https://www.reddit.com/user/kelp/', 'kelp'),
                ('tumblr', 'https://kelp.tumblr.com/post/1', 'kelp'),
                ('tumblr', 'https://www.tumblr.com/kelp', 'kelp')):
            with self.subTest(network=network, value=value):
                self.assertReads(network, value, network, name)


class OtherSiteTests(ReadTestCase):

    def test_an_address_from_another_site_is_refused(self):
        self.assertRefused('soundcloud', 'https://www.facebook.com/kelpband', 'other-site')
        self.assertRefused('github', 'kelpband.com/music', 'other-site')

    def test_a_shared_site_is_not_switched_to_from_an_unrelated_network(self):
        self.assertRefused('soundcloud', 'https://kelpband.bandcamp.com', 'other-site')
