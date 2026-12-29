"""Tests for core.storage.S3Storage.

The bucket's client is real and stubbed at its network edge, so botocore checks
the arguments. Whether the live bucket accepts them is for
tools/image_smoke.py --potd-s3 to say.

"""
import io
from unittest import mock

from botocore.exceptions import ClientError
from botocore.response import StreamingBody
from botocore.stub import Stubber
from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile
from django.test import SimpleTestCase

from core.storage import S3Storage


OPTIONS = {
    'bucket_name': 'a-bucket',
    'base_url': 'https://a-bucket.example.com',
    'region_name': 'us-west-1',
    'access_key': 'access',
    'secret_key': 'secret',
}
WHERE = {'Bucket': 'a-bucket', 'Key': 'potd/a.jpg'}


class S3StorageTests(SimpleTestCase):

    def setUp(self):
        self.storage = S3Storage(**OPTIONS)
        self.stubber = Stubber(self.storage.bucket.client)
        self.stubber.activate()
        self.addCleanup(self.stubber.deactivate)
        self.addCleanup(self.stubber.assert_no_pending_responses)

    def missing(self):
        self.stubber.add_client_error('head_object', '404',
                                      http_status_code=404,
                                      expected_params=WHERE)

    def found(self, size=7):
        self.stubber.add_response('head_object', {'ContentLength': size}, WHERE)

    def serve(self, data):
        self.stubber.add_response(
            'get_object',
            {'Body': StreamingBody(io.BytesIO(data), len(data))}, WHERE)

    def test_save_sends_the_whole_file_and_no_acl(self):
        """Even when something has already read the file to its end."""
        content = ContentFile(b'content')
        content.read()
        self.missing()
        sent = {}

        def put_object(**kwargs):
            sent.update(kwargs, Body=kwargs['Body'].read())

        with mock.patch.object(self.storage.bucket.client, 'put_object',
                               put_object):
            name = self.storage.save('potd/a.jpg', content)

        self.assertEqual(name, 'potd/a.jpg')
        self.assertEqual(sent, {
            **WHERE, 'Body': b'content', 'ContentType': 'image/jpeg',
            'CacheControl': 'max-age=31536000, immutable'})

    def test_botocore_accepts_the_upload(self):
        content = ContentFile(b'content')
        self.missing()
        self.stubber.add_response('put_object', {}, {
            **WHERE, 'Body': content, 'ContentType': 'image/jpeg',
            'CacheControl': 'max-age=31536000, immutable'})
        self.storage.save('potd/a.jpg', content)

    def test_open_reads_the_object(self):
        self.serve(b'content')
        with self.storage.open('potd/a.jpg') as f:
            self.assertEqual((f.name, f.size, f.read()),
                             ('potd/a.jpg', 7, b'content'))

    def test_a_closed_file_can_be_opened_again(self):
        """As one on disk can. A model's field keeps the file it opened."""
        self.serve(b'content')
        self.serve(b'content')
        f = self.storage.open('potd/a.jpg')
        for _ in range(2):
            with f.open('rb'):
                self.assertEqual(f.read(), b'content')

    def test_opening_an_open_file_rewinds_it(self):
        self.serve(b'content')
        with self.storage.open('potd/a.jpg') as f:
            f.read()
            self.assertEqual(f.open().read(), b'content')

    def test_a_file_cannot_be_opened_for_writing(self):
        with self.assertRaises(ValueError):
            self.storage.open('potd/a.jpg', 'wb')

    def test_opening_a_missing_file(self):
        self.stubber.add_client_error('get_object', 'NoSuchKey',
                                      http_status_code=404)
        with self.assertRaises(FileNotFoundError):
            self.storage.open('potd/a.jpg')

    def test_exists(self):
        self.found()
        self.assertTrue(self.storage.exists('potd/a.jpg'))
        self.missing()
        self.assertFalse(self.storage.exists('potd/a.jpg'))

    def test_exists_does_not_take_a_refusal_for_an_answer(self):
        self.stubber.add_client_error('head_object', '403',
                                      http_status_code=403)
        with self.assertRaises(ClientError):
            self.storage.exists('potd/a.jpg')

    def test_size(self):
        self.found(size=1234)
        self.assertEqual(self.storage.size('potd/a.jpg'), 1234)
        self.missing()
        with self.assertRaises(FileNotFoundError):
            self.storage.size('potd/a.jpg')

    def test_delete(self):
        # S3 answers the same whether or not the key was there.
        self.stubber.add_response('delete_object', {}, WHERE)
        self.storage.delete('potd/a.jpg')


class S3StorageWithoutABucketTests(SimpleTestCase):

    def test_url_quotes_the_key_and_builds_no_client(self):
        with mock.patch('core.s3.boto3') as boto3:
            storage = S3Storage(**OPTIONS)
            self.assertEqual(
                storage.url('potd/1.0/a b+c#1.jpg'),
                'https://a-bucket.example.com/potd/1.0/a%20b%2Bc%231.jpg')
        boto3.client.assert_not_called()

    def test_every_option_is_required(self):
        for option in OPTIONS:
            with self.subTest(option=option):
                with self.assertRaisesMessage(ImproperlyConfigured, option):
                    S3Storage(**{**OPTIONS, option: ''})
