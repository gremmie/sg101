"""
Storage backends: static files in production, and media in an S3 bucket.

"""
import shutil
import tempfile
from urllib.parse import urljoin

from django.contrib.staticfiles import storage
from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import File
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible
from django.utils.encoding import filepath_to_uri
from django.utils.functional import cached_property

from core.s3 import S3Bucket


# How much of an object is held in memory before it goes to a temporary file.
SPOOL_BYTES = 1024 * 1024


class ManifestStaticFilesStorage(storage.ManifestStaticFilesStorage):
    """Django's manifest storage, with import specifiers in JavaScript modules
    rewritten to hashed names as well.

    Without this, a hashed module would import its siblings by their plain
    names, which are cached on a different lifetime, and a deploy could leave a
    browser running a new module against an old one.

    Django rewrites `import … from '…'` and `export … from '…'` only when a
    semicolon ends the statement. Without one, the specifier keeps its plain
    name and nothing fails; core/tests/test_storage.py checks the site's
    modules for that. (If another `from` statement follows, collectstatic
    fails instead, naming a file that does not exist.)
    """
    support_js_module_import_aggregation = True


class S3File(File):
    """An object read from a bucket.

    A model's field keeps the file it opened and opens it again when asked.
    Django's File can only do that after a close() if the file is on disk, so
    this fetches the object again.
    """
    def __init__(self, bucket, name):
        self.bucket = bucket
        super().__init__(self._fetch(name), name)

    def _fetch(self, name):
        spooled = tempfile.SpooledTemporaryFile(max_size=SPOOL_BYTES)
        shutil.copyfileobj(self.bucket.get(name), spooled)
        spooled.seek(0)
        return spooled

    def open(self, mode='rb'):
        if self.closed:
            self.file = self._fetch(self.name)
        else:
            self.seek(0)
        return self


@deconstructible
class S3Storage(Storage):
    """Files in an S3 bucket whose policy lets anyone read them.

    base_url is everything that comes before the key in an object's URL. Files
    are cached by browsers for a year, so one must never be replaced under the
    same name.
    """
    def __init__(self, bucket_name, base_url, region_name, access_key,
                 secret_key, cache_control='max-age=31536000, immutable'):
        # A model field builds its storage as the models load, so this stops
        # the site from starting rather than from uploading.
        for option, value in (('bucket_name', bucket_name),
                              ('base_url', base_url),
                              ('region_name', region_name),
                              ('access_key', access_key),
                              ('secret_key', secret_key)):
            if not value:
                raise ImproperlyConfigured('S3Storage needs a %s.' % option)
        self.base_url = base_url.rstrip('/') + '/'
        self._bucket_args = {
            'access_key': access_key,
            'secret_key': secret_key,
            'base_url': base_url,
            'bucket_name': bucket_name,
            'region_name': region_name,
            'use_acl': False,
            'cache_control': cache_control,
        }

    @cached_property
    def bucket(self):
        """Built when first needed: its client takes about 13 MB, and a process
        that only links to files does without one."""
        return S3Bucket(**self._bucket_args)

    def _open(self, name, mode='rb'):
        if mode != 'rb':
            raise ValueError('S3Storage opens files only for reading.')
        return S3File(self.bucket, name)

    def _save(self, name, content):
        # The upload starts from the file's current position.
        content.seek(0)
        self.bucket.upload_from_file(name, content)
        return name

    def delete(self, name):
        self.bucket.delete_key(name)

    def exists(self, name):
        return self.bucket.head(name) is not None

    def size(self, name):
        head = self.bucket.head(name)
        if head is None:
            raise FileNotFoundError(name)
        return head['ContentLength']

    def url(self, name):
        return urljoin(self.base_url, filepath_to_uri(name))
