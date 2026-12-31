"""Tests for approving and rejecting pending photos."""
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.utils import timezone

import bio.badges
from bio.models import BadgeOwnership
from core.email_categories import EmailCategory
from potd import moderation, rotation
from potd.models import DailyPick, PendingPhoto, Photo
from potd.tests.factories import make_pending, make_photo, read, stored


# Member text that HTML escaping or a careless subject line would mangle.
AWKWARD = 'Dick\'s "King" & <Co>'


class ApproveTests(TestCase):

    fixtures = ['badges.json']

    def approve(self, pending):
        with self.captureOnCommitCallbacks(execute=True):
            return moderation.approve(pending)

    def test_the_photo_is_queued_with_what_was_submitted(self):
        submitted = timezone.now() - timedelta(days=3)
        pending = make_pending(caption=AWKWARD, description='*Hi*',
                               date_added=submitted)
        make_photo(1)

        before = timezone.now()
        photo = self.approve(pending)

        photo.refresh_from_db()
        self.assertEqual(
            (photo.caption, photo.description, photo.date_added, photo.user,
             photo.rights_confirmed, photo.potd_count),
            (AWKWARD, '*Hi*', submitted, pending.user, True, 0))
        self.assertGreaterEqual(photo.approved_at, before)
        self.assertEqual(list(rotation.queue()), [photo])
        self.assertFalse(PendingPhoto.objects.exists())

    def test_the_files_are_moved_and_keep_their_name(self):
        pending = make_pending()
        image, thumb = read(pending.photo), read(pending.thumb)
        self.assertRegex(pending.photo.name,
                         r'^potd/pending/\d{4}/\d\d/\d\d/a\w*\.png$')
        self.assertRegex(pending.thumb.name,
                         r'^potd/pending/\d{4}/\d\d/\d\d/thumbs/a\w*\.png$')

        with self.captureOnCommitCallbacks() as callbacks:
            photo = moderation.approve(pending)
        # The pending files go only when the rows are certain.
        self.assertEqual(stored(pending), [True, True])
        for callback in callbacks:
            callback()

        self.assertRegex(photo.photo.name, r'^potd/\d{4}/\d\d/\d\d/a\w*\.png$')
        self.assertRegex(photo.thumb.name,
                         r'^potd/\d{4}/\d\d/\d\d/thumbs/a\w*\.png$')
        self.assertEqual((read(photo.photo), read(photo.thumb)), (image, thumb))
        self.assertEqual(stored(pending), [False, False])

    def test_the_member_is_told_the_day_it_will_run(self):
        # Today is taken and one photo is ahead: the day after tomorrow.
        today = timezone.localdate()
        DailyPick.objects.create(date=today, photo=make_photo(1), position=1)
        make_photo(approved=-5000)

        with mock.patch('potd.moderation.send_mail') as send_mail:
            self.approve(make_pending(caption=AWKWARD))

        (subject, body, _, to), kwargs = send_mail.call_args
        send_mail.assert_called_once()
        self.assertEqual(to, ['potd_user@example.com'])
        self.assertEqual(kwargs['category'], EmailCategory.POTD_DECISION)
        self.assertNotIn('King', subject)
        self.assertIn(AWKWARD, body)
        day = today + timedelta(days=2)
        self.assertIn('%s %d, %d' % (day.strftime('%A, %B'), day.day, day.year),
                      body)
        self.assertRegex(body, r'https?://\S+/potd/\s')

    def test_nothing_is_sent_until_the_commit(self):
        with self.captureOnCommitCallbacks():
            moderation.approve(make_pending())
        self.assertEqual(mail.outbox, [])

    def test_the_badge_is_awarded_once(self):
        pending = make_pending()

        self.approve(pending)
        with self.assertRaises(PendingPhoto.DoesNotExist):
            self.approve(PendingPhoto(pk=pending.pk))

        owned = BadgeOwnership.objects.get(
            badge__numeric_id=bio.badges.POTD_PIN, profile=pending.user.profile)
        self.assertEqual(owned.count, 1)
        self.assertEqual(Photo.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_a_photo_handled_since_it_was_read_is_not_approved_again(self):
        pending = make_pending()
        stale = PendingPhoto.objects.get()

        self.approve(pending)
        with self.assertRaises(PendingPhoto.DoesNotExist):
            self.approve(stale)

        self.assertEqual(Photo.objects.count(), 1)

    def test_what_is_approved_is_what_is_stored(self):
        stale = make_pending(caption='Old')
        PendingPhoto.objects.update(caption='Corrected')

        self.assertEqual(self.approve(stale).caption, 'Corrected')

    def test_a_storage_failure_leaves_it_pending(self):
        pending = make_pending()
        storage = pending.photo.storage
        real_save = storage._save

        def fail_on_the_thumbnail(name, content):
            if 'thumbs' in name:
                raise RuntimeError('storage is down')
            return real_save(name, content)

        with mock.patch.object(storage, '_save', fail_on_the_thumbnail):
            with self.assertRaisesMessage(RuntimeError, 'storage is down'):
                self.approve(pending)

        self.assertEqual(PendingPhoto.objects.get(), pending)
        self.assertEqual(stored(pending), [True, True])
        self.assertFalse(Photo.objects.exists())
        self.assertFalse(BadgeOwnership.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_an_inactive_member_gets_no_email(self):
        pending = make_pending()
        User.objects.update(is_active=False)

        self.approve(pending)

        self.assertEqual(Photo.objects.count(), 1)
        self.assertEqual(mail.outbox, [])

    def test_a_queue_that_is_down_does_not_undo_an_approval(self):
        pending = make_pending()

        with mock.patch('potd.moderation.send_mail',
                        side_effect=RuntimeError('no broker')):
            self.approve(pending)

        self.assertEqual(Photo.objects.count(), 1)
        self.assertEqual(stored(pending), [False, False])


class RejectTests(TestCase):

    def reject(self, pending, *args):
        with self.captureOnCommitCallbacks(execute=True):
            moderation.reject(pending, *args)

    def test_the_row_and_the_files_go(self):
        pending, kept = make_pending(), make_pending()

        with self.captureOnCommitCallbacks() as callbacks:
            moderation.reject(pending)
        self.assertEqual(stored(pending), [True, True])
        for callback in callbacks:
            callback()

        self.assertEqual(PendingPhoto.objects.get(), kept)
        self.assertEqual(stored(pending, kept), [False, False, True, True])
        self.assertFalse(Photo.objects.exists())

    def test_the_member_is_told_the_reason(self):
        with mock.patch('potd.moderation.send_mail') as send_mail:
            self.reject(make_pending(caption=AWKWARD), "It's <blurry> & dark.")

        (subject, body, _, to), kwargs = send_mail.call_args
        send_mail.assert_called_once()
        self.assertEqual(to, ['potd_user@example.com'])
        self.assertEqual(kwargs['category'], EmailCategory.POTD_DECISION)
        self.assertNotIn('King', subject)
        self.assertIn(AWKWARD, body)
        self.assertIn("It's <blurry> & dark.", body)
        self.assertNotIn('glad to see others', body)

    def test_without_a_reason_there_is_a_general_note(self):
        self.reject(make_pending(caption=AWKWARD), '  \n')

        body = mail.outbox[0].body
        self.assertIn(AWKWARD, body)
        self.assertIn('glad to see others', body)

    def test_an_inactive_member_gets_no_email(self):
        pending = make_pending()
        User.objects.update(is_active=False)

        self.reject(pending)

        self.assertFalse(PendingPhoto.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_a_photo_already_approved_is_not_rejected(self):
        pending = make_pending()
        stale = PendingPhoto.objects.get()
        with self.captureOnCommitCallbacks(execute=True):
            moderation.approve(pending)

        with self.assertRaises(PendingPhoto.DoesNotExist):
            self.reject(stale)

        self.assertEqual(len(mail.outbox), 1)
