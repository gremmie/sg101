"""Unit tests for the S3Bucket wrapper.

These mock boto3 and assert on the calls made to it, so they prove we call the
API the way we intend to -- not that the calls succeed against a real bucket.
Nothing here can catch a wrong argument name that boto3 would reject at runtime;
that is what the S3 mode of tools/image_smoke.py is for.

"""
import io
import unittest

from unittest.mock import call, patch, mock_open, Mock

from botocore.exceptions import ClientError
from botocore.response import StreamingBody
from botocore.stub import Stubber

from core.s3 import S3Bucket


class S3BucketTestCase(unittest.TestCase):

    def _bucket(self, mock_boto3):
        """Build an S3Bucket against the patched boto3 and return it together
        with the client mock its calls land on.

        """
        bucket = S3Bucket('access', 'secret', 'base_url', 'bucket_name')
        return bucket, mock_boto3.client.return_value

    @patch('core.s3.boto3')
    def test_client_is_built_for_the_region(self, mock_boto3):
        bucket, _ = self._bucket(mock_boto3)

        self.assertEqual(bucket.region_name, 'us-west-1')
        self.assertEqual(mock_boto3.client.mock_calls, [
            call('s3',
                 region_name='us-west-1',
                 aws_access_key_id='access',
                 aws_secret_access_key='secret'),
        ])
        self.assertEqual(bucket.base_url, 'base_url/')
        self.assertEqual(bucket.name, 'bucket_name')

    @patch('core.s3.boto3')
    def test_upload_from_file(self, mock_boto3):
        bucket, client = self._bucket(mock_boto3)

        mock_fp = Mock()
        metadata = {
            'user': 1234,
            'date': '6/24/2025',
        }
        url = bucket.upload_from_file('key_name', mock_fp, metadata)

        self.assertEqual(client.mock_calls, [
            call.put_object(Bucket='bucket_name',
                            Key='key_name',
                            Body=mock_fp,
                            Metadata={'user': '1234', 'date': '6/24/2025'},
                            ACL='public-read'),
        ])
        self.assertEqual(url, 'base_url/bucket_name/key_name')

    @patch('core.s3.boto3')
    def test_upload_from_filename(self, mock_boto3):
        bucket, client = self._bucket(mock_boto3)

        metadata = {
            'user': 1234,
            'date': '6/24/2025',
        }
        opener = mock_open(read_data=b'image bytes')
        with patch('core.s3.open', opener, create=True):
            url = bucket.upload_from_filename('key_name', 'filename', metadata)

        opener.assert_called_once_with('filename', 'rb')
        self.assertEqual(client.mock_calls, [
            call.put_object(Bucket='bucket_name',
                            Key='key_name',
                            Body=opener.return_value,
                            Metadata={'user': '1234', 'date': '6/24/2025'},
                            ACL='public-read'),
        ])
        self.assertEqual(url, 'base_url/bucket_name/key_name')

    @patch('core.s3.boto3')
    def test_upload_from_string(self, mock_boto3):
        bucket, client = self._bucket(mock_boto3)

        metadata = {
            'user': 1234,
            'date': '6/24/2025',
        }
        url = bucket.upload_from_string('key_name', 'content', metadata)

        self.assertEqual(client.mock_calls, [
            call.put_object(Bucket='bucket_name',
                            Key='key_name',
                            Body='content',
                            Metadata={'user': '1234', 'date': '6/24/2025'},
                            ACL='public-read'),
        ])
        self.assertEqual(url, 'base_url/bucket_name/key_name')

    @patch('core.s3.boto3')
    def test_upload_without_metadata_or_acl(self, mock_boto3):
        """Both are optional, and neither key should be sent when not asked
        for -- an unwanted ACL='public-read' is rejected outright by a bucket
        with public access blocked.

        """
        bucket, client = self._bucket(mock_boto3)

        bucket.upload_from_string('key_name', 'content', public=False)

        self.assertEqual(client.mock_calls, [
            call.put_object(Bucket='bucket_name',
                            Key='key_name',
                            Body='content'),
        ])

    @patch('core.s3.boto3')
    def test_delete_zero_keys(self, mock_boto3):
        bucket, client = self._bucket(mock_boto3)

        result = bucket.delete_keys([])

        self.assertEqual(result, 0)
        self.assertEqual(client.mock_calls, [])

    @patch('core.s3.boto3')
    def test_delete_keys(self, mock_boto3):
        bucket, client = self._bucket(mock_boto3)

        urls = [
            'base_url/bucket_name/foo',
            'base_url/bucket_name/bar',
            'baz',
        ]
        client.delete_objects.return_value = {}

        result = bucket.delete_keys(urls)

        # Two of the three URLs address this bucket. The third is somewhere
        # else and is not this bucket's to delete, so it is not counted as
        # deleted -- the boto v2 implementation returned 3 here.
        self.assertEqual(result, 2)
        self.assertEqual(client.mock_calls, [
            call.delete_objects(
                Bucket='bucket_name',
                Delete={'Objects': [{'Key': 'foo'}, {'Key': 'bar'}],
                        'Quiet': True}),
        ])

    @patch('core.s3.boto3')
    def test_delete_keys_counts_errors_against_the_total(self, mock_boto3):
        bucket, client = self._bucket(mock_boto3)

        urls = [
            'base_url/bucket_name/foo',
            'base_url/bucket_name/bar',
        ]
        client.delete_objects.return_value = {
            'Errors': [{'Key': 'bar', 'Code': 'AccessDenied'}],
        }

        self.assertEqual(bucket.delete_keys(urls), 1)

    @patch('core.s3.boto3')
    def test_delete_keys_no_url_addresses_this_bucket(self, mock_boto3):
        """Nothing to delete means no request at all; delete_objects rejects an
        empty Objects list.

        """
        bucket, client = self._bucket(mock_boto3)

        result = bucket.delete_keys(['somewhere/else/foo', 'baz'])

        self.assertEqual(result, 0)
        self.assertEqual(client.mock_calls, [])

    @patch('core.s3.boto3')
    def test_delete_keys_batches_at_the_api_limit(self, mock_boto3):
        """S3's DeleteObjects takes at most 1000 keys per request and boto3 does
        not chunk for us. Three members own enough photos to exceed that in one
        delete, reachable from the admin action and from antispam deactivation.

        """
        bucket, client = self._bucket(mock_boto3)

        urls = ['base_url/bucket_name/key%d' % i for i in range(2500)]
        client.delete_objects.return_value = {}

        result = bucket.delete_keys(urls)

        self.assertEqual(result, 2500)
        self.assertEqual(client.delete_objects.call_count, 3)

        sizes = [len(c.kwargs['Delete']['Objects'])
                 for c in client.delete_objects.call_args_list]
        self.assertEqual(sizes, [1000, 1000, 500])

        # Every key is sent exactly once, in order, across the batches.
        sent = [obj['Key']
                for c in client.delete_objects.call_args_list
                for obj in c.kwargs['Delete']['Objects']]
        self.assertEqual(sent, ['key%d' % i for i in range(2500)])

    @patch('core.s3.boto3')
    def test_base_url_already_ending_in_slash_is_not_doubled(self, mock_boto3):
        bucket = S3Bucket('access', 'secret', 'base_url/', 'bucket_name')

        self.assertEqual(bucket.base_url, 'base_url/')
        self.assertEqual(bucket.upload_from_string('key_name', 'content'),
                         'base_url/bucket_name/key_name')


class S3BucketContentTypeTestCase(unittest.TestCase):
    """S3 labels an object binary/octet-stream unless told otherwise, and a
    browser downloads such an object rather than showing it.

    """
    def _put_kwargs(self, mock_boto3, upload):
        bucket = S3Bucket('access', 'secret', 'base_url', 'bucket_name')
        upload(bucket)
        client = mock_boto3.client.return_value
        client.put_object.assert_called_once()
        return client.put_object.call_args.kwargs

    def test_each_image_format_gets_its_type(self):
        # WebP is the one the system's tables have to supply unless asked for
        # non-strictly, so it is what fails on an image without them.
        cases = [('a.jpg', 'image/jpeg'), ('a.jpeg', 'image/jpeg'),
                 ('a.JPG', 'image/jpeg'), ('a.png', 'image/png'),
                 ('a.gif', 'image/gif'), ('a.webp', 'image/webp')]
        for key, expected in cases:
            with self.subTest(key=key), patch('core.s3.boto3') as mock_boto3:
                kwargs = self._put_kwargs(
                    mock_boto3, lambda b: b.upload_from_string(key, 'content'))
                self.assertEqual(kwargs['ContentType'], expected)

    @patch('core.s3.boto3')
    def test_a_file_object_gets_its_type(self, mock_boto3):
        kwargs = self._put_kwargs(
            mock_boto3, lambda b: b.upload_from_file('a.png', Mock()))
        self.assertEqual(kwargs['ContentType'], 'image/png')

    @patch('core.s3.boto3')
    def test_a_named_file_gets_its_type_from_the_key(self, mock_boto3):
        # The file on disk is a temporary one, whose name says nothing.
        def upload(bucket):
            with patch('core.s3.open', mock_open(read_data=b'x'), create=True):
                bucket.upload_from_filename('a.gif', '/tmp/upload.bin')
        kwargs = self._put_kwargs(mock_boto3, upload)
        self.assertEqual(kwargs['ContentType'], 'image/gif')

    @patch('core.s3.boto3')
    def test_a_key_of_no_known_type_leaves_it_to_s3(self, mock_boto3):
        kwargs = self._put_kwargs(
            mock_boto3, lambda b: b.upload_from_string('key_name', 'content'))
        self.assertNotIn('ContentType', kwargs)

    def test_boto3_itself_accepts_the_call(self):
        """A real client, stubbed at its network edge, so botocore validates the
        argument names and types that a mock would take from anything."""
        bucket = S3Bucket('access', 'secret', 'https://example.com/', 'bucket_name')
        with Stubber(bucket.client) as stubber:
            stubber.add_response('put_object', {}, {
                'Bucket': 'bucket_name',
                'Key': 'a.webp',
                'Body': b'content',
                'ACL': 'public-read',
                'ContentType': 'image/webp',
            })
            bucket.upload_from_string('a.webp', b'content')
            stubber.assert_no_pending_responses()


class S3BucketSingleObjectTestCase(unittest.TestCase):
    """The calls that address one object by its key.

    Made on a real client, stubbed at its network edge, so botocore validates
    the arguments and raises its own exceptions.
    """
    def setUp(self):
        self.bucket = S3Bucket('access', 'secret', 'https://example.com/',
                               'bucket_name', use_acl=False,
                               cache_control='max-age=60')
        self.stubber = Stubber(self.bucket.client)
        self.stubber.activate()
        self.addCleanup(self.stubber.deactivate)
        self.addCleanup(self.stubber.assert_no_pending_responses)
        self.where = {'Bucket': 'bucket_name', 'Key': 'a/b.jpg'}

    def test_an_upload_can_send_no_acl_and_a_cache_control(self):
        self.stubber.add_response('put_object', {}, {
            **self.where, 'Body': b'content', 'ContentType': 'image/jpeg',
            'CacheControl': 'max-age=60'})
        self.bucket.upload_from_string('a/b.jpg', b'content')

    def test_get(self):
        self.stubber.add_response(
            'get_object', {'Body': StreamingBody(io.BytesIO(b'content'), 7)},
            self.where)
        self.assertEqual(self.bucket.get('a/b.jpg').read(), b'content')

    def test_get_of_a_missing_key(self):
        self.stubber.add_client_error('get_object', 'NoSuchKey',
                                      http_status_code=404,
                                      expected_params=self.where)
        with self.assertRaises(FileNotFoundError):
            self.bucket.get('a/b.jpg')

    def test_head(self):
        self.stubber.add_response('head_object', {'ContentLength': 7},
                                  self.where)
        self.assertEqual(self.bucket.head('a/b.jpg')['ContentLength'], 7)

    def test_head_of_a_missing_key(self):
        # A HEAD response has no body, so its code is the bare status.
        self.stubber.add_client_error('head_object', '404',
                                      http_status_code=404,
                                      expected_params=self.where)
        self.assertIsNone(self.bucket.head('a/b.jpg'))

    def test_delete_key(self):
        self.stubber.add_response('delete_object', {}, self.where)
        self.bucket.delete_key('a/b.jpg')

    def test_any_other_error_is_raised(self):
        for operation, method in (('get_object', self.bucket.get),
                                  ('head_object', self.bucket.head),
                                  ('delete_object', self.bucket.delete_key)):
            with self.subTest(operation=operation):
                self.stubber.add_client_error(operation, '403',
                                              http_status_code=403)
                with self.assertRaises(ClientError):
                    method('a/b.jpg')
