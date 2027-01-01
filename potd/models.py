"""
Models for the Photo Of The Day (POTD) application.

"""
from django.db import models
from django.contrib.auth.models import User
from django.core.files.storage import storages
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe

from core.markup import site_markup


def potd_storage():
    """Where the images are kept. Migrations record this function, so they don't
    depend on which storage a deployment uses."""
    return storages['potd']


class PhotoBase(models.Model):
    """What a photo has whether or not it has been approved."""
    caption = models.CharField('title', max_length=128)
    description = models.TextField(blank=True,
            help_text='Optional. Markdown, as in a forum post.')
    date_added = models.DateTimeField(default=timezone.now, editable=False)
    rights_confirmed = models.BooleanField(default=False,
            help_text='The member took this photo or has permission to share it.')

    class Meta:
        abstract = True

    def __str__(self):
        return '%s (%s)' % (self.caption, self.pk)


class PendingPhoto(PhotoBase):
    """
    A photo waiting for an admin to approve or reject it, which potd.moderation
    does.

    """
    photo = models.ImageField(storage=potd_storage,
                              upload_to='potd/pending/%Y/%m/%d')
    thumb = models.ImageField(storage=potd_storage,
                              upload_to='potd/pending/%Y/%m/%d/thumbs')
    user = models.ForeignKey(User, related_name='pending_potd_set',
                             on_delete=models.CASCADE)
    ip_address = models.GenericIPAddressField('IP address', null=True,
                                              editable=False)

    class Meta:
        ordering = ('date_added', 'pk')


class Photo(PhotoBase):
    """Model to represent a POTD"""
    photo = models.ImageField(storage=potd_storage, upload_to='potd/%Y/%m/%d')
    thumb = models.ImageField(storage=potd_storage,
                              upload_to='potd/%Y/%m/%d/thumbs',
                              blank=True, null=True)
    # Descriptions were HTML before they were Markdown. This is shown for a
    # photo that has no Markdown description.
    legacy_description = models.TextField('Legacy description (HTML)',
                                          blank=True, editable=False)
    user = models.ForeignKey(User, related_name='potd_set',
                             on_delete=models.CASCADE)
    potd_count = models.IntegerField(default=0)
    approved_at = models.DateTimeField(default=timezone.now, editable=False)
    # None: approved, waiting to debut.
    # 0: has debuted, and joins the rotation at the next reshuffle.
    # 1 and up: its place in the current rotation.
    rotation_position = models.IntegerField(null=True, editable=False,
                                            db_index=True)

    class Meta:
        ordering = ('-date_added', '-caption')

    def get_absolute_url(self):
        return reverse('potd-archive', args=[str(self.id)])

    @property
    def description_html(self):
        """
        The description, ready for a template. Markdown is rendered and
        sanitized here on each use. The legacy HTML was written by the admins
        and is trusted as it is.

        """
        return mark_safe(site_markup(self.description) if self.description
                         else self.legacy_description)

    def can_comment_on(self):
        current = DailyPick.objects.current_photo()
        return current is not None and current.pk == self.pk

    def ogp_tags(self):
        """
        Returns a dict of Open Graph Protocol meta tags.

        """
        desc = "Photo of the day: %s." % self.caption
        return {
            'og:title': self.caption,
            'og:type': 'article',
            'og:url': self.get_absolute_url(),
            'og:image': self.photo.url,
            'og:description': desc,
        }


class QueuedPhoto(Photo):
    """A photo waiting to debut, so that the admin can list them separately."""
    class Meta:
        proxy = True


class DailyPickManager(models.Manager):
    """
    Manager for the DailyPick model.

    """
    def current_photo(self):
        """
        Returns the photo of the day, or None if there isn't one.

        This is the latest pick rather than today's, so that a photo stays up
        if a day's pick is late.

        """
        pick = self.select_related('photo').order_by('-date').first()
        return pick.photo if pick else None


class DailyPick(models.Model):
    """This model records which photo was the POTD on a given day."""
    date = models.DateField(unique=True)
    photo = models.ForeignKey(Photo, null=True, on_delete=models.SET_NULL)
    # The photo's rotation_position when it was picked, None for a debut. The
    # rotation resumes after the latest of these, so it has to outlive both the
    # photo and the photo's own position, which changes at a reshuffle.
    position = models.IntegerField(null=True)

    objects = DailyPickManager()

    class Meta:
        ordering = ('-date', )

    def __str__(self):
        return '%s: %s' % (self.date, self.photo)
