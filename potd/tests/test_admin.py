"""Tests for the photo of the day admin."""
import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.tests.images.imagemakers import jpeg_bytes
from potd import rotation
from potd.models import DailyPick, Photo
from potd.tests.factories import make_photo


class PotdAdminTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('boss', 'b@example.com', 'pw')
        self.client.force_login(self.admin)
        self.todays, self.other = make_photo(1), make_photo(2)
        self.pick = DailyPick.objects.create(
            date=timezone.localdate(), photo=self.todays, position=1)

    def delete_selected(self, photos):
        return self.client.post(reverse('admin:potd_photo_changelist'), {
            'action': 'delete_selected', 'post': 'yes',
            '_selected_action': [p.pk for p in photos]})

    def test_todays_photo_cannot_be_deleted(self):
        response = self.client.post(
            reverse('admin:potd_photo_delete', args=[self.todays.pk]),
            {'post': 'yes'})

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Photo.objects.filter(pk=self.todays.pk).exists())

    def test_a_bulk_delete_that_includes_todays_photo_deletes_nothing(self):
        self.delete_selected([self.todays, self.other])

        self.assertEqual(Photo.objects.count(), 2)

    def test_other_photos_can_be_deleted(self):
        self.delete_selected([self.other])

        self.assertEqual(list(Photo.objects.all()), [self.todays])

    def test_a_photo_added_here_joins_the_debut_queue(self):
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)

        with override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(reverse('admin:potd_photo_add'), {
                'photo': SimpleUploadedFile('new.jpg',
                                            jpeg_bytes(size=(400, 300))),
                'caption': 'New one', 'description': '',
                'user': self.admin.pk, 'potd_count': 0})

        self.assertEqual(response.status_code, 302)
        self.assertEqual([p.caption for p in rotation.queue()], ['New one'])

    def test_the_photo_list_and_the_history_render(self):
        for name in ('photo', 'dailypick'):
            with self.subTest(name=name):
                response = self.client.get(
                    reverse('admin:potd_%s_changelist' % name))
                self.assertContains(response, self.todays.thumb.url)

    def test_the_history_renders_after_its_photo_is_gone(self):
        DailyPick.objects.update(photo=None)

        response = self.client.get(reverse('admin:potd_dailypick_changelist'))

        self.assertEqual(response.status_code, 200)

    def test_the_history_is_read_only(self):
        change = reverse('admin:potd_dailypick_change', args=[self.pick.pk])
        self.assertEqual(self.client.get(change).status_code, 200)
        for url in (reverse('admin:potd_dailypick_add'), change,
                    reverse('admin:potd_dailypick_delete', args=[self.pick.pk])):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, {}).status_code, 403)

    def change_page(self, photo):
        return self.client.get(
            reverse('admin:potd_photo_change', args=[photo.pk]))

    def test_the_description_is_a_plain_text_box(self):
        response = self.change_page(self.other)

        self.assertContains(response, 'name="description"')
        self.assertContains(response, 'Markdown')
        self.assertNotContains(response, 'tiny_mce')

    def test_an_old_description_is_shown_but_cannot_be_edited(self):
        old = make_photo(3, legacy_description='<p>Old</p>')

        response = self.change_page(old)

        self.assertContains(response, 'Legacy description (HTML)')
        self.assertContains(response, '&lt;p&gt;Old&lt;/p&gt;')
        self.assertNotContains(response, 'name="legacy_description"')

    def test_a_photo_without_an_old_description_does_not_mention_one(self):
        self.assertNotContains(self.change_page(self.other), 'Legacy')

    def test_editing_an_old_photo_keeps_its_description(self):
        old = make_photo(3, legacy_description='<p>Old</p>')

        self.client.post(
            reverse('admin:potd_photo_change', args=[old.pk]), {
                'caption': 'New title', 'description': '',
                'rights_confirmed': 'on', 'user': old.user_id, 'potd_count': 4})

        old.refresh_from_db()
        self.assertEqual((old.caption, old.rights_confirmed), ('New title', True))
        self.assertEqual(old.description_html, '<p>Old</p>')

    def test_search_covers_both_kinds_of_description(self):
        make_photo(3, caption='A', legacy_description='<p>reverb</p>')
        make_photo(4, caption='B', description='reverb')

        response = self.client.get(reverse('admin:potd_photo_changelist'),
                                   {'q': 'reverb'})

        self.assertEqual({p.caption for p in response.context['cl'].result_list},
                         {'A', 'B'})
