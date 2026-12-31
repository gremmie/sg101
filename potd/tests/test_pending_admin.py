"""Tests for the admin of photos waiting for approval."""
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import Permission, User
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.tests.images.imagemakers import jpeg_bytes
from potd import rotation
from potd.models import PendingPhoto, Photo
from potd.tests.factories import make_pending, stored


LIST = 'admin:potd_pendingphoto_changelist'
REJECT = 'admin:potd_pendingphoto_reject'


class PendingPhotoAdminTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('boss', 'b@example.com', 'pw')
        self.client.force_login(self.admin)

    def post(self, *args, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(*args, **kwargs)

    def act(self, action, *photos, query=''):
        return self.post(reverse(LIST) + query, {
            'action': action, '_selected_action': [p.pk for p in photos]},
            follow=True)

    def change_url(self, pending):
        return reverse('admin:potd_pendingphoto_change', args=[pending.pk])

    def save(self, pending, button, **fields):
        return self.post(self.change_url(pending), {
            'caption': pending.caption, 'description': pending.description,
            'rights_confirmed': 'on', 'user': pending.user_id,
            button: 'x', **fields}, follow=True)

    def test_the_list_shows_thumbnails(self):
        pending = make_pending(ip_address='192.0.2.7')

        response = self.client.get(reverse(LIST))

        self.assertContains(response, pending.thumb.url)
        self.assertContains(response, '192.0.2.7')

    def test_adding_one_processes_the_image_and_queues_nothing(self):
        with mock.patch('potd.moderation.send_mail') as send_mail:
            response = self.post(reverse('admin:potd_pendingphoto_add'), {
                'caption': 'New', 'description': '', 'rights_confirmed': 'on',
                'user': self.admin.pk, 'photo': SimpleUploadedFile(
                    'IMG 1.jpg', jpeg_bytes(size=(2000, 1500)))})

        self.assertEqual(response.status_code, 302)
        pending = PendingPhoto.objects.get()
        self.assertRegex(pending.photo.name,
                         r'^potd/pending/\d{4}/\d\d/\d\d/[\w-]{22}\.jpg$')
        self.assertEqual((pending.photo.width, pending.thumb.width), (1600, 120))
        self.assertFalse(Photo.objects.exists())
        send_mail.assert_not_called()

    def test_the_add_page_has_no_decision_buttons(self):
        response = self.client.get(reverse('admin:potd_pendingphoto_add'))

        self.assertNotContains(response, 'name="_approve"')
        self.assertNotContains(response, 'name="_reject"')

    def test_the_change_page_shows_the_image_and_the_buttons(self):
        pending = make_pending()

        response = self.client.get(self.change_url(pending))

        self.assertContains(response, 'src="%s"' % pending.photo.url)
        page = response.content.decode()
        # Enter in a text box presses the first button, which must be harmless.
        self.assertLess(page.index('name="_save"'), page.index('name="_approve"'))
        self.assertLess(page.index('name="_save"'), page.index('name="_reject"'))

    def test_approving_from_the_change_page_saves_it_first(self):
        pending = make_pending(caption='Tpyo')

        response = self.save(pending, '_approve', caption='Typo')

        self.assertRedirects(response, reverse(LIST))
        self.assertEqual(Photo.objects.get().caption, 'Typo')
        self.assertFalse(PendingPhoto.objects.exists())
        self.assertIn('"Typo"', mail.outbox[0].body)
        self.assertContains(response, 'Approved Typo')

    def test_approving_with_a_mistake_in_the_form_does_nothing(self):
        response = self.save(make_pending(), '_approve', caption='')

        self.assertContains(response, 'This field is required')
        self.assertTrue(PendingPhoto.objects.exists())
        self.assertFalse(Photo.objects.exists())

    def test_saving_does_not_decide(self):
        self.save(make_pending(), '_save', caption='Better')

        self.assertEqual(PendingPhoto.objects.get().caption, 'Better')
        self.assertEqual(mail.outbox, [])

    def test_the_second_of_two_clicks_does_not_bring_it_back(self):
        # The second request can read the row before the first has committed.
        # Saving what it read would insert the row again.
        pending = make_pending()
        real_get = PendingPhoto.objects.all()._iterable_class.__iter__
        handled = []

        def handled_after_the_first_read(iterable):
            rows = list(real_get(iterable))
            if iterable.queryset.model is PendingPhoto and not handled:
                handled.append(True)
                PendingPhoto.objects.all().delete()
            return iter(rows)

        with mock.patch.object(PendingPhoto.objects.all()._iterable_class,
                               '__iter__', handled_after_the_first_read):
            self.save(pending, '_approve')

        self.assertTrue(handled)
        self.assertFalse(PendingPhoto.objects.exists())
        self.assertFalse(Photo.objects.exists())

    def test_bulk_approval_queues_the_oldest_submission_first(self):
        now = timezone.now()
        newest, oldest, middle = [
            make_pending(caption=c, date_added=now - timedelta(days=d))
            for c, d in (('newest', 1), ('oldest', 3), ('middle', 2))]

        # The list is sorted by title.
        self.act('approve_selected', newest, oldest, middle, query='?o=1')

        self.assertEqual([p.caption for p in rotation.queue()],
                         ['oldest', 'middle', 'newest'])
        self.assertEqual(len(mail.outbox), 3)

    def test_one_failure_does_not_stop_the_rest(self):
        now = timezone.now()
        bad = make_pending(caption='bad', date_added=now - timedelta(days=1))
        good = make_pending(caption='good', date_added=now)
        bad.photo.storage.delete(bad.photo.name)

        with mock.patch('potd.admin.logger') as logger:
            response = self.act('approve_selected', bad, good)

        logger.exception.assert_called_once()
        self.assertEqual(Photo.objects.get().caption, 'good')
        self.assertEqual(PendingPhoto.objects.get(), bad)
        self.assertContains(response, 'approve bad')
        self.assertContains(response, 'Approved good')

    def test_a_failure_on_the_change_page_keeps_the_edit(self):
        pending = make_pending()
        pending.photo.storage.delete(pending.photo.name)

        with mock.patch('potd.admin.logger'):
            self.save(pending, '_approve', caption='Better')

        self.assertEqual(PendingPhoto.objects.get().caption, 'Better')
        self.assertFalse(Photo.objects.exists())

    def test_rejecting_from_the_list_asks_first(self):
        a, b, kept = [make_pending(caption=c) for c in (
            'Photo one', 'Photo two', 'Photo three')]

        page = self.act('reject_selected', a, b)

        self.assertEqual(PendingPhoto.objects.count(), 3)
        self.assertContains(page, 'Photo one')
        self.assertContains(page, 'Photo two')
        self.assertNotContains(page, 'Photo three')
        self.assertContains(page, 'name="reason"')

        # The page posts to its own address.
        url, _ = page.redirect_chain[-1]
        response = self.post(url, {'reason': 'Too dark.'}, follow=True)

        self.assertRedirects(response, reverse(LIST))
        self.assertEqual(PendingPhoto.objects.get(), kept)
        self.assertEqual(stored(a, b, kept), [False] * 4 + [True] * 2)
        self.assertEqual(len(mail.outbox), 2)
        for message in mail.outbox:
            self.assertIn('Too dark.', message.body)

    def test_rejecting_from_the_change_page_saves_it_and_asks_first(self):
        pending = make_pending()

        page = self.save(pending, '_reject', caption='Better')

        self.assertEqual(PendingPhoto.objects.get().caption, 'Better')
        self.assertContains(page, 'name="reason"')
        self.post(page.redirect_chain[-1][0], {'reason': ''})
        self.assertFalse(PendingPhoto.objects.exists())
        self.assertIn('glad to see others', mail.outbox[0].body)

    def test_the_reject_page_with_nothing_left_to_reject(self):
        for ids in ('', '?ids=', '?ids=999', '?ids=x,-1'):
            with self.subTest(ids=ids):
                response = self.client.get(reverse(REJECT) + ids, follow=True)
                self.assertRedirects(response, reverse(LIST))
                self.assertContains(response, 'no longer waiting')

    def test_deciding_needs_permission_to_change(self):
        viewer = User.objects.create_user('viewer', 'v@example.com', 'pw',
                                          is_staff=True)
        viewer.user_permissions.add(
            Permission.objects.get(codename='view_pendingphoto'))
        self.client.force_login(viewer)
        pending = make_pending()

        self.assertNotContains(self.client.get(reverse(LIST)),
                               'approve_selected')
        self.assertNotContains(self.client.get(self.change_url(pending)),
                               'name="_approve"')
        url = '%s?ids=%d' % (reverse(REJECT), pending.pk)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(self.save(pending, '_approve').status_code, 403)
        self.assertTrue(PendingPhoto.objects.exists())

    def test_deleting_removes_the_files_and_tells_nobody(self):
        one, two = make_pending(), make_pending()

        self.post(reverse('admin:potd_pendingphoto_delete', args=[one.pk]),
                  {'post': 'yes'})
        self.post(reverse(LIST), {'action': 'delete_selected', 'post': 'yes',
                                  '_selected_action': [two.pk]})

        self.assertFalse(PendingPhoto.objects.exists())
        self.assertEqual(stored(one, two), [False] * 4)
        self.assertEqual(mail.outbox, [])
