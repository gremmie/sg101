"""Tests for where process_upload() puts an image and what it calls it."""
import datetime
import os
import shutil
import stat
import tempfile
import unittest
from unittest.mock import Mock, call, patch

from django.test import override_settings

from core.images.upload import process_upload
from core.tests.images.imagemakers import opened, oriented_jpeg_bytes


class ProcessUploadTestCase(unittest.TestCase):

    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        os.mkdir(os.path.join(self.media_root, 'user_upload'))
        self.filename = os.path.join(self.media_root, 'image.jpg')
        with open(self.filename, 'wb') as f:
            f.write(oriented_jpeg_bytes(orientation=6, size=(1000, 800)))

    @patch('core.images.upload.Site.objects.get_current')
    @patch('core.images.upload.uuid')
    def test_local_upload(self, uuid_mock, current_mock):
        uuid_mock.uuid4().hex = 'deadbeef'
        current_mock.return_value = Mock(domain='site.com')

        with override_settings(SITE_SCHEME='https', MEDIA_URL='/media/',
                               MEDIA_ROOT=self.media_root,
                               USER_PHOTOS_LOCAL_UPLOAD=True,
                               USER_PHOTOS_LOCAL_UPLOAD_DIR='user_upload'):
            result = process_upload(None, self.filename)

        self.assertEqual(result,
                         ('https://site.com/media/user_upload/deadbeef.jpg',
                          'https://site.com/media/user_upload/deadbeeft.jpg'))
        for name, size in (('deadbeef.jpg', (576, 720)),
                           ('deadbeeft.jpg', (96, 120))):
            path = os.path.join(self.media_root, 'user_upload', name)
            with self.subTest(name=name), open(path, 'rb') as f:
                self.assertEqual(opened(f.read()).size, size)
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o644)

    @override_settings(USER_PHOTOS_LOCAL_UPLOAD=False,
                       USER_PHOTOS_BUCKET='bucket-name',
                       USER_PHOTOS_BASE_URL='base-url',
                       USER_PHOTOS_SECRET_KEY='secret-key',
                       USER_PHOTOS_ACCESS_KEY='access-key',
                       USER_PHOTOS_REGION='region-name')
    @patch('core.images.upload.S3Bucket')
    @patch('core.images.upload.timezone')
    @patch('core.images.upload.uuid')
    def test_s3_upload(self, uuid_mock, now_mock, bucket_mock):
        now_mock.localtime.return_value = datetime.datetime(2025, 4, 20)
        uuid_mock.uuid4().bytes = b'deadbeef'
        sizes = []

        def upload_file(key, filename, metadata):
            with open(filename, 'rb') as f:
                sizes.append(opened(f.read()).size)
            return 'image-url'

        def upload_string(key, data, metadata):
            sizes.append(opened(data).size)
            return 'thumb-url'

        bucket = bucket_mock.return_value
        bucket.upload_from_filename.side_effect = upload_file
        bucket.upload_from_string.side_effect = upload_string

        result = process_upload(Mock(username='pjmoto'), self.filename)

        self.assertEqual(result, ('image-url', 'thumb-url'))
        self.assertEqual(sizes, [(576, 720), (96, 120)])
        metadata = {'user': 'pjmoto', 'date': '2025-04-20 00:00:00'}
        thumb = bucket.upload_from_string.call_args.args[1]
        self.assertEqual(bucket_mock.mock_calls, [
            call(access_key='access-key',
                 secret_key='secret-key',
                 base_url='base-url',
                 bucket_name='bucket-name',
                 region_name='region-name'),
            call().upload_from_filename('ZGVhZGJlZWY.jpg', self.filename,
                                        metadata),
            call().upload_from_string('ZGVhZGJlZWYt.jpg', thumb, metadata),
        ])
