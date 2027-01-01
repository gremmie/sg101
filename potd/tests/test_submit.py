"""Tests for members sending in photos, and taking them back."""
from io import BytesIO
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from core.email_categories import EmailCategory
from core.tests.images.imagemakers import gif_bytes, jpeg_bytes
from potd import moderation
from potd.models import DailyPick, PendingPhoto, Photo
from potd.tests.factories import make_member, make_pending, make_photo, stored


SUBMIT = reverse('potd-submit')
FORM = 'enctype="multipart/form-data"'


class SubmitTests(TestCase):

    def setUp(self):
        self.member = make_member()
        self.client.force_login(self.member)

    def submit(self, data=None, name='IMG 1.jpg', **fields):
        if data is None:
            data = jpeg_bytes(size=(800, 600))
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(SUBMIT, {
                'photo': SimpleUploadedFile(name, data), 'caption': 'My amp',
                'description': 'It is *loud*', 'rights_confirmed': 'on',
                **fields}, REMOTE_ADDR='192.0.2.7')

    def assertRefused(self, response, field, message):
        self.assertEqual(response.status_code, 200)
        self.assertIn(message, ' '.join(response.context['form'].errors[field]))
        self.assertContains(response, message)
        self.assertFalse(PendingPhoto.objects.exists())

    def test_a_visitor_logs_in_and_comes_back(self):
        self.client.logout()

        for response in (self.client.get(SUBMIT), self.submit()):
            self.assertRedirects(
                response, '%s?next=%s' % (reverse('accounts-login'), SUBMIT))
        self.assertFalse(PendingPhoto.objects.exists())

    def test_a_photo_is_processed_and_waits(self):
        response = self.submit(jpeg_bytes(size=(2000, 1500)))

        self.assertRedirects(response, SUBMIT)
        pending = PendingPhoto.objects.get()
        self.assertEqual(
            (pending.user, pending.caption, pending.description,
             pending.rights_confirmed, pending.ip_address),
            (self.member, 'My amp', 'It is *loud*', True, '192.0.2.7'))
        self.assertRegex(pending.photo.name,
                         r'^potd/pending/\d{4}/\d\d/\d\d/[\w-]{22}\.jpg$')
        self.assertEqual((pending.photo.width, pending.thumb.width), (1600, 120))
        self.assertFalse(Photo.objects.exists())

    def test_the_member_is_thanked(self):
        self.submit()

        self.assertContains(self.client.get(SUBMIT), 'Thank you')

    def test_the_sender_cannot_be_chosen(self):
        other = User.objects.create_user('other')

        self.submit(user=other.pk)

        self.assertEqual(PendingPhoto.objects.get().user, self.member)

    def test_the_admins_are_told(self):
        with mock.patch('core.functions.send_mail') as send_mail:
            self.submit(caption='Secret title')

        (subject, body, *_), kwargs = send_mail.call_args
        send_mail.assert_called_once()
        self.assertEqual(kwargs['category'], EmailCategory.ADMIN_NOTIFICATION)
        self.assertNotIn('Secret title', subject)
        self.assertIn('potd_user', body)
        self.assertIn('Secret title', body)
        self.assertRegex(body, r'https?://\S+%s\s' % reverse(
            'admin:potd_pendingphoto_change',
            args=[PendingPhoto.objects.get().pk]))

    def test_the_admins_are_told_only_after_the_commit(self):
        with self.captureOnCommitCallbacks():
            moderation.submit(make_pending(), None)

        self.assertEqual(mail.outbox, [])

    def test_an_email_that_cannot_be_sent_does_not_lose_the_photo(self):
        with mock.patch('potd.moderation.email_admins',
                        side_effect=RuntimeError('no broker')):
            response = self.submit()

        self.assertRedirects(response, SUBMIT)
        self.assertTrue(PendingPhoto.objects.exists())

    def test_images_that_break_a_rule_are_refused(self):
        heic = b'\x00\x00\x00\x18ftypheic' + bytes(40)
        for name, data, message in (
                ('a.jpg', jpeg_bytes(size=(639, 400)), 'at least 640'),
                ('a.gif', gif_bytes(size=(800, 600)), 'GIF images'),
                ('a.heic', heic, 'JPEG, PNG or WebP'),
                ('a.jpg', b'hello', 'not an image')):
            with self.subTest(message=message):
                self.assertRefused(self.submit(data, name), 'photo', message)
        self.assertEqual(mail.outbox, [])

    def test_only_a_jpeg_may_be_over_25_megapixels(self):
        for image_format in ('PNG', 'WEBP', 'JPEG'):
            data = BytesIO()
            Image.new('RGB', (5001, 5000)).save(data, image_format)
            with self.subTest(image_format=image_format):
                response = self.submit(data.getvalue())
                if image_format == 'JPEG':
                    self.assertRedirects(response, SUBMIT)
                else:
                    self.assertRefused(response, 'photo', '25 megapixels')

    def test_the_title_and_the_rights_are_required(self):
        for field in ('caption', 'rights_confirmed'):
            with self.subTest(field=field):
                self.assertRefused(self.submit(**{field: ''}), field,
                                   'This field is required')

    def test_the_description_is_optional(self):
        self.submit(description='')

        self.assertEqual(PendingPhoto.objects.get().description, '')

    def test_an_image_in_the_description_must_be_from_an_allowed_host(self):
        self.assertRefused(
            self.submit(description='![x](https://tracker.example.com/x.png)'),
            'description', 'Invalid image source')

    def test_a_fourth_photo_is_refused_without_being_read(self):
        for n in range(3):
            self.submit()
        self.assertEqual(PendingPhoto.objects.count(), 3)

        with mock.patch('potd.forms.prepare_image') as prepare_image:
            response = self.submit()

        prepare_image.assert_not_called()
        self.assertContains(response, 'was not sent')
        self.assertEqual(PendingPhoto.objects.count(), 3)

    def test_the_form_gives_way_to_an_explanation_at_the_limit(self):
        other = User.objects.create_user('other')
        for user in (self.member, self.member, other):
            make_pending(user=user)
        self.assertContains(self.client.get(SUBMIT), FORM)

        make_pending()

        response = self.client.get(SUBMIT)
        self.assertNotContains(response, FORM)
        self.assertContains(response, '3 photos waiting')

    def test_members_see_only_their_own_waiting_photos(self):
        mine = make_pending(caption='Mine')
        theirs = make_pending(caption='Theirs',
                              user=User.objects.create_user('other'))

        response = self.client.get(SUBMIT)

        self.assertContains(response, 'Mine')
        self.assertContains(response, mine.thumb.url)
        self.assertContains(response, withdraw_url(mine))
        self.assertNotContains(response, 'Theirs')
        self.assertNotContains(response, withdraw_url(theirs))


def withdraw_url(pending):
    return reverse('potd-withdraw', args=[pending.pk])


class WithdrawTests(TestCase):

    def setUp(self):
        self.client.force_login(make_member())

    def withdraw(self, pending):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(withdraw_url(pending), follow=True)

    def test_the_photo_and_its_files_are_deleted(self):
        gone, kept = make_pending(), make_pending()

        response = self.withdraw(gone)

        self.assertRedirects(response, SUBMIT)
        self.assertContains(response, 'withdrawn')
        self.assertEqual(PendingPhoto.objects.get(), kept)
        self.assertEqual(stored(gone, kept), [False, False, True, True])
        self.assertEqual(mail.outbox, [])

    def test_only_by_post(self):
        pending = make_pending()

        response = self.client.get(withdraw_url(pending))

        self.assertEqual(response.status_code, 405)
        self.assertTrue(PendingPhoto.objects.exists())

    def test_only_by_the_member_who_sent_it(self):
        pending = make_pending(user=User.objects.create_user('other'))

        self.assertContains(self.withdraw(pending), 'no longer waiting')
        self.client.logout()
        self.withdraw(pending)

        self.assertTrue(PendingPhoto.objects.exists())
        self.assertEqual(stored(pending), [True, True])

    def test_one_that_was_already_decided(self):
        pending = make_pending()
        photo = moderation.approve(pending)

        response = self.withdraw(pending)

        self.assertContains(response, 'no longer waiting')
        self.assertEqual(Photo.objects.get(), photo)


class DeletePendingForTests(TestCase):

    def test_only_that_members_waiting_photos_go(self):
        member = make_member()
        gone = [make_pending(), make_pending()]
        kept = make_pending(user=User.objects.create_user('other'))
        with self.captureOnCommitCallbacks():
            queued = moderation.approve(make_pending())

        with self.captureOnCommitCallbacks(execute=True):
            moderation.delete_pending_for(member)

        self.assertEqual(PendingPhoto.objects.get(), kept)
        self.assertEqual(stored(*gone, kept, queued), [False] * 4 + [True] * 4)
        self.assertEqual(Photo.objects.get(), queued)
        self.assertEqual(mail.outbox, [])


class SubmitLinkTests(TestCase):

    def test_everyone_sees_the_link(self):
        link = '<a href="%s">Submit a photo</a>' % SUBMIT
        for case in ('no photo today', 'a photo'):
            with self.subTest(case=case):
                if case == 'a photo':
                    DailyPick.objects.create(date='2026-12-31',
                                             photo=make_photo(1), position=1)
                response = self.client.get(reverse('potd-view'))
                self.assertContains(response, link, html=True)
                self.assertNotContains(response, 'mailto:')
