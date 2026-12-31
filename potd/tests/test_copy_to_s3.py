"""Tests for the potd_copy_to_s3 management command.

The disk is a real directory and the bucket is a stand-in that keeps its objects
in a dict. What S3Bucket sends to S3 is core/tests/test_s3.py's subject.
"""
import os
import shutil
import tempfile
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from potd.management.commands import potd_copy_to_s3
from potd.tests.factories import make_photo


S3_STORAGE = {
    'BACKEND': 'core.storage.S3Storage',
    'OPTIONS': {
        'bucket_name': 'a-bucket',
        'base_url': 'https://a-bucket.example.com/',
        'region_name': 'us-west-1',
        'access_key': 'access',
        'secret_key': 'secret',
    },
}


class FakeBucket:
    def __init__(self):
        self.objects = {}
        self.uploaded = []

    def head(self, key):
        if key in self.objects:
            return {'ContentLength': len(self.objects[key])}
        return None

    def upload_from_file(self, key, fp):
        self.uploaded.append(key)
        self.objects[key] = fp.read()


def settings_module(name):
    return mock.patch.dict(os.environ, DJANGO_SETTINGS_MODULE=name)


@settings_module('sg101.settings.production')
@override_settings(POTD_S3_STORAGE=S3_STORAGE)
class CopyToS3Tests(TestCase):

    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media)
        media = override_settings(MEDIA_ROOT=self.media)
        media.enable()
        self.addCleanup(media.disable)

        self.bucket = FakeBucket()
        patcher = mock.patch('core.storage.S3Bucket', return_value=self.bucket)
        self.s3_bucket = patcher.start()
        self.addCleanup(patcher.stop)

        make_photo(photo='potd/a.jpg', thumb='potd/thumbs/a.jpg')
        self.write('potd/a.jpg', b'photo')
        self.write('potd/thumbs/a.jpg', b'thumbnail')

    def write(self, name, data):
        path = os.path.join(self.media, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)

    def run_command(self, *args):
        out = StringIO()
        call_command('potd_copy_to_s3', *args, stdout=out, stderr=out)
        return out.getvalue()

    def assertFails(self, *args, naming):
        out = StringIO()
        with self.assertRaises(CommandError):
            call_command('potd_copy_to_s3', *args, stdout=out, stderr=out)
        self.assertIn(naming, out.getvalue())

    def test_files_are_copied_under_their_own_names(self):
        out = self.run_command()
        self.assertEqual(self.bucket.objects, {
            'potd/a.jpg': b'photo', 'potd/thumbs/a.jpg': b'thumbnail'})
        self.assertEqual(self.s3_bucket.call_args.kwargs['bucket_name'],
                         'a-bucket')
        self.assertIn('2 files', out)
        self.assertIn('2 copied', out)

    def test_a_file_that_two_photos_share_is_copied_once(self):
        make_photo(photo='potd/a.jpg', thumb='potd/thumbs/a.jpg')
        self.run_command()
        self.assertCountEqual(self.bucket.uploaded,
                              ['potd/a.jpg', 'potd/thumbs/a.jpg'])

    def test_a_photo_can_have_no_thumbnail(self):
        make_photo(photo='potd/a.jpg', thumb=None)
        make_photo(photo='potd/a.jpg', thumb='')
        self.assertIn('2 files', self.run_command())

    def test_a_file_already_there_at_the_same_size_is_skipped(self):
        self.bucket.objects['potd/a.jpg'] = b'PHOTO'
        self.run_command()
        self.assertEqual(self.bucket.uploaded, ['potd/thumbs/a.jpg'])

    def test_a_file_there_at_another_size_is_replaced(self):
        self.bucket.objects['potd/a.jpg'] = b'pho'
        self.run_command()
        self.assertEqual(self.bucket.objects['potd/a.jpg'], b'photo')

    def test_a_file_only_in_the_bucket_is_left_there(self):
        """As one added after the site moved to the bucket is."""
        make_photo(photo='potd/new.jpg', thumb='')
        self.bucket.objects['potd/new.jpg'] = b'new'
        for args in ((), ('--verify',)):
            with self.subTest(args=args):
                self.assertIn('1 only in the bucket', self.run_command(*args))
        self.assertEqual(self.bucket.objects['potd/new.jpg'], b'new')

    def test_a_file_that_is_nowhere_fails_after_the_rest_are_copied(self):
        make_photo(photo='potd/A-lost.jpg', thumb='')
        self.assertFails(naming='potd/A-lost.jpg')
        self.assertCountEqual(self.bucket.uploaded,
                              ['potd/a.jpg', 'potd/thumbs/a.jpg'])
        self.assertFails('--verify', naming='potd/A-lost.jpg')

    def test_verify_passes_after_a_copy(self):
        self.run_command()
        self.bucket.uploaded.clear()
        self.assertIn('2 files', self.run_command('--verify'))
        self.assertEqual(self.bucket.uploaded, [])

    def test_verify_fails_on_a_missing_or_short_object_and_copies_nothing(self):
        for problem, objects in (
                ('not in the bucket', {'potd/thumbs/a.jpg': b'thumbnail'}),
                ('wrong size in the bucket', {
                    'potd/thumbs/a.jpg': b'thumbnail', 'potd/a.jpg': b'pho'})):
            with self.subTest(problem):
                self.bucket.objects = objects
                self.assertFails('--verify', naming='potd/a.jpg: ' + problem)
                self.assertEqual(self.bucket.uploaded, [])

    def test_each_copy_says_how_far_along_it_is(self):
        out = self.run_command()
        self.assertIn('[1/2] potd/a.jpg: copied', out)
        self.assertIn('[2/2] potd/thumbs/a.jpg: copied', out)

    def test_progress_shows_even_when_nothing_is_copied(self):
        make_photo(photo='potd/b.jpg', thumb='')
        self.write('potd/b.jpg', b'another')
        self.run_command()
        with mock.patch.object(potd_copy_to_s3, 'PROGRESS_EVERY', 2):
            for args in ((), ('--verify',)):
                with self.subTest(args=args):
                    out = self.run_command(*args)
                    self.assertEqual(out.count(' checked'), 1)
                    self.assertIn('2 of 3 checked', out)

    def test_it_runs_only_in_production(self):
        """Any other database can hold production's names with other files."""
        for module in ('sg101.settings.dev', 'sg101.settings.docker_test'):
            for args in ((), ('--verify',)):
                with self.subTest(module=module, args=args), \
                        settings_module(module), \
                        self.assertRaisesMessage(CommandError, 'production'):
                    self.run_command(*args)
        self.s3_bucket.assert_not_called()

    def test_a_missing_setting_is_named(self):
        storage = {**S3_STORAGE,
                   'OPTIONS': {**S3_STORAGE['OPTIONS'], 'bucket_name': ''}}
        with override_settings(POTD_S3_STORAGE=storage), \
                self.assertRaisesMessage(CommandError, 'bucket_name'):
            self.run_command()
