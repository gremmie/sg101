"""Tests for the photo of the day admin."""
import re
from io import BytesIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from core.tests.images.imagemakers import (gif_bytes, jpeg_bytes,
                                           oriented_jpeg_bytes, png_bytes)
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


class PotdImageAdminTests(TestCase):
    """Adding a photo, replacing one's image, and regenerating thumbnails."""

    def setUp(self):
        self.admin = User.objects.create_superuser('boss', 'b@example.com', 'pw')
        self.client.force_login(self.admin)

    def post(self, url, data=None, name='IMG 0001.jpg', **fields):
        args = {'caption': 'New one', 'description': '',
                'rights_confirmed': 'on', 'user': self.admin.pk,
                'potd_count': 0, **fields}
        if data is not None:
            args['photo'] = SimpleUploadedFile(name, data)
        return self.client.post(url, args)

    def add(self, data, **fields):
        return self.post(reverse('admin:potd_photo_add'), data, **fields)

    def change(self, photo, data=None, **fields):
        return self.post(reverse('admin:potd_photo_change', args=[photo.pk]),
                         data, **fields)

    def assertRefused(self, response, field, message):
        self.assertEqual(response.status_code, 200)
        self.assertIn(message,
                      str(response.context['adminform'].form.errors[field]))

    def image(self, field):
        with field.open('rb') as f:
            image = Image.open(BytesIO(f.read()))
        image.load()
        return image

    def test_a_new_photo_is_resized_and_queued(self):
        response = self.add(jpeg_bytes(size=(2000, 1500)))

        self.assertEqual(response.status_code, 302)
        photo = Photo.objects.get()
        self.assertEqual(self.image(photo.photo).size, (1600, 1200))
        self.assertEqual(self.image(photo.thumb).size, (120, 90))
        self.assertTrue(photo.rights_confirmed)
        self.assertEqual(rotation.queue()[0], photo)

    def test_the_thumbnail_of_a_tall_photo_is_as_wide_as_any(self):
        self.add(jpeg_bytes(size=(300, 900)))

        self.assertEqual(self.image(Photo.objects.get().thumb).size, (120, 360))

    def test_files_get_a_random_name_and_share_it(self):
        self.add(png_bytes(size=(800, 600)), name='My photo.PNG')

        photo = Photo.objects.get()
        found = re.fullmatch(r'potd/(\d{4}/\d\d/\d\d)/([\w-]{22}\.png)',
                             photo.photo.name)
        self.assertTrue(found, photo.photo.name)
        self.assertEqual(photo.thumb.name,
                         'potd/%s/thumbs/%s' % found.groups())

    def test_a_photo_that_needs_no_resizing_still_loses_its_metadata(self):
        self.add(oriented_jpeg_bytes(orientation=1, size=(800, 600)))

        image = self.image(Photo.objects.get().photo)
        self.assertEqual(image.size, (800, 600))
        self.assertFalse(image.getexif())

    def test_images_that_break_a_rule_are_refused(self):
        heic = b'\x00\x00\x00\x18ftypheic' + bytes(40)
        whole = jpeg_bytes(size=(800, 600))
        for name, data, message in (
                ('a.jpg', jpeg_bytes(size=(639, 400)), 'at least 640'),
                ('a.gif', gif_bytes(size=(800, 600)), "GIF images aren&#x27;t"),
                ('a.heic', heic, 'JPEG, PNG or WebP'),
                ('a.jpg', whole[:len(whole) // 2], 'may be damaged'),
                ('a.jpg', b'hello', 'not an image')):
            with self.subTest(message=message):
                self.assertRefused(self.add(data, name=name), 'photo', message)
        self.assertFalse(Photo.objects.exists())

    def test_the_limits_on_file_size_and_pixels(self):
        data = jpeg_bytes(size=(800, 600))
        for limit, value, message in (
                ('MAX_BYTES', len(data) - 1, 'larger than 20 MB'),
                ('MAX_PIXELS', 800 * 600 - 1, '800 x 600 pixels')):
            def limited_to(n):
                return mock.patch('potd.forms.' + limit,
                                  {'JPEG': n} if limit == 'MAX_PIXELS' else n)

            with self.subTest(limit=limit):
                with limited_to(value):
                    self.assertRefused(self.add(data), 'photo', message)
                with limited_to(value + 1):
                    self.assertEqual(self.add(data).status_code, 302)

    def test_a_new_photo_needs_the_rights_confirmed(self):
        response = self.add(jpeg_bytes(size=(800, 600)), rights_confirmed='')

        self.assertRefused(response, 'rights_confirmed', 'Please confirm')
        self.assertFalse(Photo.objects.exists())

    def test_an_old_photo_can_be_edited_without_confirming_its_rights(self):
        old = make_photo(1)

        response = self.change(old, caption='Fixed', rights_confirmed='')

        self.assertEqual(response.status_code, 302)
        old.refresh_from_db()
        self.assertEqual((old.caption, old.rights_confirmed, old.photo.name,
                          old.thumb.name),
                         ('Fixed', False, 'potd/x.jpg', 'potd/thumbs/x.jpg'))

    def test_replacing_the_image_replaces_its_thumbnail(self):
        old = make_photo(1)
        new = jpeg_bytes(size=(1000, 500))

        self.assertRefused(self.change(old, new, rights_confirmed=''),
                           'rights_confirmed', 'Please confirm')
        self.change(old, new)

        old.refresh_from_db()
        self.assertEqual(self.image(old.photo).size, (1000, 500))
        self.assertEqual(self.image(old.thumb).size, (120, 60))

    def regenerate(self, *photos):
        return self.client.post(reverse('admin:potd_photo_changelist'), {
            'action': 'regen_thumbnail',
            '_selected_action': [p.pk for p in photos]}, follow=True)

    def test_regenerating_thumbnails(self):
        # Smaller than a new photo may be, and a GIF: some old ones are.
        photo = make_photo(1)
        photo.photo.save('old.gif', BytesIO(gif_bytes(size=(400, 300))))
        photo.thumb.save('stale.gif', BytesIO(gif_bytes(size=(10, 10))))
        stale = photo.thumb.name
        missing = make_photo(2, caption='Lost')

        response = self.regenerate(missing, photo)

        photo.refresh_from_db()
        thumb = self.image(photo.thumb)
        self.assertEqual((thumb.size, thumb.format), ((120, 90), 'GIF'))
        # A new name each time, because browsers keep the old file for a year.
        self.assertRegex(photo.thumb.name, r'/thumbs/[\w-]{22}\.gif$')
        self.assertFalse(photo.thumb.storage.exists(stale))
        self.assertContains(response, 'read the image of Lost')
        self.assertContains(response, 'Thumbnails regenerated: 1.')
        missing.refresh_from_db()
        self.assertEqual(missing.thumb.name, 'potd/thumbs/x.jpg')

    def stored_photo(self, position, **fields):
        photo = make_photo(position, **fields)
        photo.photo.save('a.gif', BytesIO(gif_bytes(size=(40, 30))))
        photo.thumb.save('a.gif', BytesIO(gif_bytes(size=(10, 10))))
        return photo

    def files(self, *photos):
        """Which of the photos' images are still stored, in order."""
        return [field.storage.exists(field.name)
                for p in photos for field in (p.photo, p.thumb)]

    def delete(self, photo):
        return self.client.post(
            reverse('admin:potd_photo_delete', args=[photo.pk]), {'post': 'yes'})

    def delete_selected(self, *photos):
        return self.client.post(reverse('admin:potd_photo_changelist'), {
            'action': 'delete_selected', 'post': 'yes',
            '_selected_action': [p.pk for p in photos]})

    def test_deleting_a_photo_deletes_its_files(self):
        photo, kept = self.stored_photo(1), self.stored_photo(2)

        with self.captureOnCommitCallbacks() as callbacks:
            self.delete(photo)
        # Not until the row is certainly gone.
        self.assertEqual(self.files(photo), [True, True])
        for callback in callbacks:
            callback()

        self.assertEqual(Photo.objects.get(), kept)
        self.assertEqual(self.files(photo, kept), [False, False, True, True])

    def test_deleting_photos_in_bulk_deletes_their_files(self):
        a, b, kept = [self.stored_photo(n) for n in (1, 2, 3)]

        with self.captureOnCommitCallbacks(execute=True):
            self.delete_selected(a, b)

        self.assertEqual(Photo.objects.get(), kept)
        self.assertEqual(self.files(a, b, kept), [False] * 4 + [True] * 2)

    def test_deleting_a_photo_without_a_thumbnail(self):
        photo = self.stored_photo(1)
        Photo.objects.filter(pk=photo.pk).update(thumb=None)

        with mock.patch('potd.moderation.logger') as logger:
            with self.captureOnCommitCallbacks(execute=True):
                self.delete(photo)

        logger.exception.assert_not_called()
        self.assertFalse(Photo.objects.exists())
        self.assertEqual(self.files(photo), [False, True])

    def test_one_file_that_cannot_be_deleted_does_not_stop_the_rest(self):
        photo = self.stored_photo(1)
        storage = photo.photo.storage
        real_delete = storage.delete

        def delete(name):
            if name == photo.photo.name:
                raise RuntimeError('storage is down')
            real_delete(name)

        with (mock.patch.object(storage, 'delete', delete),
              mock.patch('potd.moderation.logger') as logger):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.delete(photo)

        logger.exception.assert_called_once()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.files(photo), [True, False])

    def test_a_file_that_another_photo_uses_is_kept(self):
        photo = self.stored_photo(1)
        twin = make_photo(2, photo=photo.photo.name, thumb=photo.thumb.name)

        self.regenerate(photo)
        self.assertEqual(self.files(twin), [True, True])

        with self.captureOnCommitCallbacks(execute=True):
            self.delete(photo)
        self.assertEqual(self.files(twin), [True, True])

        with self.captureOnCommitCallbacks(execute=True):
            self.delete(twin)
        self.assertEqual(self.files(twin), [False, False])

    def test_a_thumbnail_that_cannot_be_stored_leaves_the_old_one(self):
        photo = make_photo(1)
        photo.photo.save('old.gif', BytesIO(gif_bytes(size=(400, 300))))
        photo.thumb.save('stale.gif', BytesIO(gif_bytes(size=(10, 10))))
        stale = photo.thumb.name

        with mock.patch.object(type(photo.thumb.storage), '_save',
                               side_effect=RuntimeError('storage is down')):
            with self.assertRaisesMessage(RuntimeError, 'storage is down'):
                self.regenerate(photo)

        photo.refresh_from_db()
        self.assertEqual(photo.thumb.name, stale)
        self.assertTrue(photo.thumb.storage.exists(stale))
