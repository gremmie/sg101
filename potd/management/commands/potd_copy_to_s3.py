"""
potd_copy_to_s3 is a custom manage.py command for the POTD application.
It copies the photos' files from local disk to their S3 bucket, under the names
the database already has for them. It changes nothing in the database or on disk,
and it doesn't matter which of the two the site is using.

It can be run again at any time: a file already in the bucket at the same size
is skipped. With --verify it only checks that every file is there.

"""
import os

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import FileSystemStorage, storages
from django.core.management.base import BaseCommand, CommandError

from potd.models import Photo


# How many files go by between reports of how many have been checked.
PROGRESS_EVERY = 100


def referenced_names():
    """The names of all the photos' files, each of them once."""
    names = set()
    for pair in Photo.objects.values_list('photo', 'thumb'):
        names.update(name for name in pair if name)
    return sorted(names)


class Command(BaseCommand):
    help = "Copies the POTD files from local disk to their S3 bucket."

    def add_arguments(self, parser):
        parser.add_argument(
            '--verify', action='store_true',
            help='copy nothing; fail unless every file is in the bucket, at '
                 'the size it has on disk')

    def handle(self, *args, **options):
        # Another deployment's database can be a copy of production's, whose
        # names would then address production's files.
        if os.environ['DJANGO_SETTINGS_MODULE'] != 'sg101.settings.production':
            raise CommandError('This runs only with the production settings.')

        try:
            bucket = storages.create_storage(settings.POTD_S3_STORAGE).bucket
        except ImproperlyConfigured as e:
            raise CommandError('%s Set the POTD_* variables.' % e) from e

        disk = FileSystemStorage()
        names = referenced_names()
        same = copied = bucket_only = failed = 0

        for number, name in enumerate(names, 1):
            head = bucket.head(name)
            if not disk.exists(name):
                if head:
                    # Added since the site began to use the bucket.
                    bucket_only += 1
                else:
                    failed += 1
                    self.stderr.write('%s: not on disk or in the bucket' % name)
            elif head and head['ContentLength'] == disk.size(name):
                same += 1
            elif options['verify']:
                failed += 1
                self.stderr.write('%s: %s' % (
                    name, 'wrong size in the bucket' if head
                    else 'not in the bucket'))
            else:
                with disk.open(name) as f:
                    bucket.upload_from_file(name, f)
                copied += 1
                self.stdout.write('[%d/%d] %s: copied' % (
                    number, len(names), name))

            if number % PROGRESS_EVERY == 0:
                self.stdout.write('%d of %d checked' % (number, len(names)))

        self.stdout.write(
            '%d files: %d already in the bucket, %d copied, %d only in the '
            'bucket, %d failed' % (len(names), same, copied, bucket_only, failed))
        if failed:
            raise CommandError('%d of %d files failed.' % (failed, len(names)))
