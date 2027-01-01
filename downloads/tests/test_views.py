"""
Characterization tests for the downloads views.

The downloads section (backing tracks, samples, etc.) is login-gated. These
cover the browse/detail journeys, the AJAX rate + request (hit-count) endpoints,
and the add form. Uploading a real file is validated against AllowedExtension
records, so the add view is exercised at the GET level only.

A category can have its ratings turned off, which hides them and refuses votes
but keeps what was already recorded.
"""
import json

from django.contrib.auth.models import User
from django.urls import reverse
from django.test import TestCase

from downloads.models import Category, Download, VoteRecord


def make_download(user, category, title='A Track', public=True):
    return Download.objects.create(
        title=title, category=category, description='a description',
        file='downloads/track.mp3', user=user, ip_address='127.0.0.1',
        is_public=public)


class DownloadBrowseTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('member', '', 'pw')
        self.category = Category.objects.create(title='Backing Tracks',
                                                slug='backing-tracks')
        self.download = make_download(self.user, self.category, title='Pipeline')
        self.client.login(username='member', password='pw')

    def test_index_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('downloads-index'))
        self.assertEqual(response.status_code, 302)

    def test_index_renders(self):
        response = self.client.get(reverse('downloads-index'))
        self.assertEqual(response.status_code, 200)

    def test_category_lists_downloads(self):
        response = self.client.get(reverse('downloads-category',
            kwargs={'slug': self.category.slug, 'sort': 'title'}))
        self.assertEqual(response.status_code, 200)
        self.assertIn('Pipeline', response.content.decode())

    def test_category_accepts_each_sort(self):
        for sort in ('title', 'date', 'rating', 'hits'):
            response = self.client.get(reverse('downloads-category',
                kwargs={'slug': self.category.slug, 'sort': sort}))
            self.assertEqual(response.status_code, 200, msg='sort=%s' % sort)

    def test_unknown_category_is_404(self):
        response = self.client.get(reverse('downloads-category',
            kwargs={'slug': 'nope', 'sort': 'title'}))
        self.assertEqual(response.status_code, 404)

    def test_new_popular_rating_render(self):
        for name in ('downloads-new', 'downloads-popular', 'downloads-rating'):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200, msg=name)

    def test_details_renders_for_public(self):
        response = self.client.get(reverse('downloads-details', args=[self.download.id]))
        self.assertEqual(response.status_code, 200)

    def test_details_has_one_of_each_post_box_modal(self):
        # The comment form brings its own modals; a second copy repeats their ids.
        response = self.client.get(reverse('downloads-details', args=[self.download.id]))
        for modal in ('hot-link-modal', 'upload-modal', 'preview-modal', 'help-modal',
                      'smiley-modal'):
            with self.subTest(modal=modal):
                self.assertContains(response, 'id="{}"'.format(modal), count=1)

    def test_details_404_for_non_public(self):
        hidden = make_download(self.user, self.category, title='Hidden', public=False)
        response = self.client.get(reverse('downloads-details', args=[hidden.id]))
        self.assertEqual(response.status_code, 404)

    def test_add_form_renders(self):
        response = self.client.get(reverse('downloads-add'))
        self.assertEqual(response.status_code, 200)

    def test_thanks_renders(self):
        response = self.client.get(reverse('downloads-add_thanks'))
        self.assertEqual(response.status_code, 200)


class DownloadRateTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('member', '', 'pw')
        self.category = Category.objects.create(title='Tracks', slug='tracks')
        self.download = make_download(self.user, self.category)
        self.url = reverse('downloads-rate')

    def test_rate_requires_login(self):
        response = self.client.post(self.url, {'id': self.download.id, 'rating': '3'})
        self.assertEqual(response.status_code, 403)

    def test_rate_missing_params_is_bad_request(self):
        self.client.login(username='member', password='pw')
        response = self.client.post(self.url, {'id': self.download.id})
        self.assertEqual(response.status_code, 400)

    def test_rate_invalid_rating_is_bad_request(self):
        self.client.login(username='member', password='pw')
        response = self.client.post(self.url, {'id': self.download.id, 'rating': 'x'})
        self.assertEqual(response.status_code, 400)

    def test_rate_records_vote(self):
        self.client.login(username='member', password='pw')
        response = self.client.post(self.url, {'id': self.download.id, 'rating': '4'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(VoteRecord.objects.filter(
            download=self.download, user=self.user).exists())

    def test_duplicate_vote_returns_minus_one(self):
        self.client.login(username='member', password='pw')
        self.client.post(self.url, {'id': self.download.id, 'rating': '4'})
        response = self.client.post(self.url, {'id': self.download.id, 'rating': '2'})
        self.assertEqual(response.content.decode(), '-1')
        self.assertEqual(VoteRecord.objects.filter(download=self.download).count(), 1)


class CategoryRatingsTests(TestCase):
    """A category with allow_ratings off, beside one with it on."""

    def setUp(self):
        self.user = User.objects.create_user('member', '', 'pw')
        self.rated = Category.objects.create(title='Rated', slug='rated')
        self.unrated = Category.objects.create(title='Unrated', slug='unrated',
                                               allow_ratings=False)
        self.rated_dl = make_download(self.user, self.rated, title='Pipeline')
        self.unrated_dl = make_download(self.user, self.unrated, title='Apache')
        self.client.login(username='member', password='pw')

    def set_score(self, download, score):
        Download.objects.filter(pk=download.pk).update(average_score=score,
                                                       total_votes=1)

    def get_category(self, category, sort='title'):
        return self.client.get(reverse('downloads-category',
            kwargs={'slug': category.slug, 'sort': sort}))

    def rate(self, download, rating='4'):
        return self.client.post(reverse('downloads-rate'),
                                {'id': download.pk, 'rating': rating})

    def test_ratings_are_allowed_by_default(self):
        self.assertTrue(Category.objects.get(pk=self.rated.pk).allow_ratings)

    def test_details_shows_the_rating_only_when_allowed(self):
        response = self.client.get(self.rated_dl.get_absolute_url())
        self.assertContains(response, 'id="rating-%d"' % self.rated_dl.pk)
        response = self.client.get(self.unrated_dl.get_absolute_url())
        self.assertContains(response, 'Apache')
        self.assertNotContains(response, 'Rating:')

    def test_a_mixed_list_shows_the_rating_only_when_allowed(self):
        response = self.client.get(reverse('downloads-new'))
        self.assertContains(response, 'Apache')
        self.assertContains(response, 'id="rating-%d"' % self.rated_dl.pk)
        self.assertNotContains(response, 'id="rating-%d"' % self.unrated_dl.pk)

    def test_category_offers_the_rating_sort_only_when_allowed(self):
        for category, count in ((self.rated, 1), (self.unrated, 0)):
            with self.subTest(category=category.slug):
                url = reverse('downloads-category',
                              kwargs={'slug': category.slug, 'sort': 'rating'})
                self.assertContains(self.get_category(category),
                                    'href="%s"' % url, count=count)

    def test_rating_sort_falls_back_to_title(self):
        # The scores run against the titles, so the two orders differ.
        for category, first, expected in (
                (self.rated, self.rated_dl, ['Walk', 'Pipeline']),
                (self.unrated, self.unrated_dl, ['Apache', 'Walk'])):
            with self.subTest(category=category.slug):
                self.set_score(first, 1.0)
                self.set_score(make_download(self.user, category, title='Walk'), 5.0)
                response = self.get_category(category, 'rating')
                self.assertEqual([dl.title for dl in response.context['page']],
                                 expected)
        self.assertEqual(response.context['s'], 'title')

    def test_highest_rated_leaves_out_unrated_categories(self):
        self.set_score(self.unrated_dl, 5.0)
        response = self.client.get(reverse('downloads-rating'))
        self.assertEqual([dl.title for dl in response.context['page']],
                         ['Pipeline'])

    def test_vote_is_refused(self):
        self.set_score(self.unrated_dl, 3.0)
        response = self.rate(self.unrated_dl)
        self.assertContains(response, 'Ratings are turned off', status_code=403)
        self.assertFalse(VoteRecord.objects.exists())
        self.unrated_dl.refresh_from_db()
        self.assertEqual(self.unrated_dl.average_score, 3.0)
        self.assertEqual(self.unrated_dl.total_votes, 1)

    def test_turning_ratings_back_on_restores_them(self):
        self.rate(self.rated_dl, '4')
        for allowed in (False, True):
            Category.objects.filter(pk=self.rated.pk).update(allow_ratings=allowed)
            self.client.get(self.rated_dl.get_absolute_url())
        self.rated_dl.refresh_from_db()
        self.assertEqual(self.rated_dl.average_score, 4.0)
        self.assertEqual(self.rate(self.rated_dl, '1').content.decode(), '-1')


class CategoryAdminTests(TestCase):

    def setUp(self):
        User.objects.create_superuser('boss', '', 'pw')
        self.categories = [
            Category.objects.create(title=title, slug=title.lower())
            for title in ('Demos', 'Music', 'Tablature')]
        self.client.login(username='boss', password='pw')

    def allowed(self):
        return list(Category.objects.values_list('title', 'allow_ratings'))

    def test_list_changes_several_categories_in_one_save(self):
        data = {'form-TOTAL_FORMS': 3, 'form-INITIAL_FORMS': 3, '_save': 'Save'}
        for n, category in enumerate(self.categories):
            data['form-%d-id' % n] = category.pk
        # An unticked checkbox is not submitted, so only Tablature stays on.
        data['form-2-allow_ratings'] = 'on'
        response = self.client.post(
            reverse('admin:downloads_category_changelist'), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.allowed(), [
            ('Demos', False), ('Music', False), ('Tablature', True)])

    def test_form_turns_ratings_off(self):
        response = self.client.post(
            reverse('admin:downloads_category_change', args=[self.categories[0].pk]),
            {'title': 'Demos', 'slug': 'demos', 'description': ''})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.allowed(), [
            ('Demos', False), ('Music', True), ('Tablature', True)])


class DownloadRequestTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('member', '', 'pw')
        self.category = Category.objects.create(title='Tracks', slug='tracks')
        self.download = make_download(self.user, self.category)
        self.url = reverse('downloads-request_download')

    def test_request_requires_login(self):
        response = self.client.post(self.url, {'id': self.download.id})
        self.assertEqual(response.status_code, 403)

    def test_request_increments_hits_and_returns_url(self):
        self.client.login(username='member', password='pw')
        response = self.client.post(self.url, {'id': self.download.id})
        self.assertEqual(response.status_code, 200)
        payload = json.loads(response.content)
        self.assertEqual(int(payload['id']), self.download.id)
        self.assertEqual(Download.objects.get(pk=self.download.id).hits, 1)

    def test_request_unknown_download_is_404(self):
        self.client.login(username='member', password='pw')
        response = self.client.post(self.url, {'id': 999999})
        self.assertEqual(response.status_code, 404)
