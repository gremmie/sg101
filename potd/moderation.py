"""
Decides what becomes of the photos that members submit, and tells them.

"""
from functools import partial
import logging
import os.path

from django.conf import settings
from django.contrib.sites.models import Site
from django.core.files.base import File
from django.db import transaction
from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import reverse

from core.email_categories import EmailCategory
from core.functions import email_admins, send_mail
from potd import rotation
from potd.models import PendingPhoto, Photo


logger = logging.getLogger(__name__)

# How many photos a member may have waiting at once.
MAX_PENDING = 3


def submit(pending, ip_address):
    """
    Saves a photo that a member has sent in, which SubmitForm has made, and tells
    the admins.

    """
    pending.ip_address = ip_address
    with transaction.atomic():
        pending.save()
        _on_commit(send_submitted, pending)


def withdraw(user, pk):
    """
    Deletes a pending photo for the member who sent it. Raises
    PendingPhoto.DoesNotExist if it isn't theirs, or has already been handled.

    """
    with transaction.atomic():
        _discard(PendingPhoto.objects.select_for_update().get(pk=pk, user=user))


def delete_pending_for(user):
    """Deletes a member's pending photos without telling them."""
    with transaction.atomic():
        for pending in PendingPhoto.objects.select_for_update().filter(user=user):
            _discard(pending)


def approve(pending):
    """
    Makes a pending photo a Photo, the last in the queue to debut, and returns
    it. Raises PendingPhoto.DoesNotExist if it has already been handled.

    """
    with transaction.atomic():
        pending = _lock(pending)
        photo = Photo(caption=pending.caption, description=pending.description,
                      user=pending.user, date_added=pending.date_added,
                      rights_confirmed=pending.rights_confirmed)
        with pending.photo.open('rb') as image, pending.thumb.open('rb') as thumb:
            photo.photo = _copy(image)
            photo.thumb = _copy(thumb)
            photo.save()
        _discard(pending)
        _on_commit(send_approval, photo, rotation.projected_run_date(photo))
    return photo


def reject(pending, reason=''):
    """
    Deletes a pending photo. The member is given the reason, or a general note
    without one. Raises PendingPhoto.DoesNotExist if it has already been
    handled.

    """
    with transaction.atomic():
        pending = _lock(pending)
        _discard(pending)
        _on_commit(send_rejection, pending, reason.strip())


def send_submitted(pending):
    email_admins('New photo of the day submission', """Hello,

%s has sent in a photo of the day for your approval: "%s"

%s
""" % (pending.user.username, pending.caption,
       _full_url('admin:potd_pendingphoto_change', pending.pk)))


def send_approval(photo, run_date):
    _send(photo, 'Your photo has been approved', 'potd/email/approved.txt',
          {'run_date': run_date})


def send_rejection(pending, reason):
    _send(pending, 'About the photo you sent us', 'potd/email/rejected.txt',
          {'reason': reason})


def delete_files(photos):
    """
    Deletes the images of photos whose rows are being deleted, which Django
    leaves behind. It waits for the commit, so that a rollback loses nothing.

    """
    for photo in photos:
        for field in (photo.photo, photo.thumb):
            if field:
                transaction.on_commit(
                    partial(delete_file, field.storage, field.name))


def delete_file(storage, name):
    """
    Deletes an image that a photo no longer uses, unless another one does: two
    of the oldest photos share theirs. A failure is logged and the file is left.

    """
    if Photo.objects.filter(Q(photo=name) | Q(thumb=name)).exists():
        return
    try:
        storage.delete(name)
    except Exception:
        logger.exception("Couldn't delete the POTD image %s", name)


def _lock(pending):
    """
    Reads a pending photo again and holds it until the transaction ends, so that
    two requests can't both decide on it.

    """
    return PendingPhoto.objects.select_for_update().get(pk=pending.pk)


def _copy(field):
    """A stored image, to be saved again under the same name elsewhere."""
    return File(field.file, os.path.basename(field.name))


def _discard(pending):
    pending.delete()
    delete_files([pending])


def _on_commit(send, *args):
    # The decision stands even if the email can't be queued, so that error is
    # logged and goes no further. Django's message needs a function's name, which
    # a partial doesn't have.
    transaction.on_commit(lambda: send(*args), robust=True)


def _full_url(view, *args):
    return '%s://%s%s' % (settings.SITE_SCHEME, Site.objects.get_current().domain,
                          reverse(view, args=args))


def _send(photo, subject, template, context):
    """Emails the member who sent the photo. The subject is logged, so it can't
    include the title."""
    if not photo.user.is_active:
        return

    site = Site.objects.get_current()
    body = render_to_string(template, {
        'username': photo.user.username,
        'title': photo.caption,
        'site_name': site.name,
        'potd_link': _full_url('potd-view'),
        **context})
    send_mail('%s: %s' % (site.name, subject), body,
              settings.DEFAULT_FROM_EMAIL, [photo.user.email],
              category=EmailCategory.POTD_DECISION)
