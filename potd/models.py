"""
Models for the Photo Of The Day (POTD) application.

"""
import os
from PIL import ImageFile
from PIL import Image
from io import BytesIO

from django.db import models
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe

from core.markup import site_markup

POTD_THUMB_WIDTH = 120

def scale_image(image):
    (w, h) = image.size
    if w <= POTD_THUMB_WIDTH:
        return image
    scale_factor = float(POTD_THUMB_WIDTH) / w
    new_height = int(scale_factor * h)
    return image.resize((POTD_THUMB_WIDTH, new_height), Image.Resampling.LANCZOS)


class Photo(models.Model):
    """Model to represent a POTD"""
    photo = models.ImageField(upload_to='potd/%Y/%m/%d')
    thumb = models.ImageField(upload_to='potd/%Y/%m/%d/thumbs', blank=True, null=True)
    caption = models.CharField('title', max_length=128)
    description = models.TextField(blank=True,
            help_text='Optional. Markdown, as in a forum post.')
    # Descriptions were HTML before they were Markdown. This is shown for a
    # photo that has no Markdown description.
    legacy_description = models.TextField('Legacy description (HTML)',
                                          blank=True, editable=False)
    user = models.ForeignKey(User, related_name='potd_set',
                             on_delete=models.CASCADE)
    date_added = models.DateTimeField()
    rights_confirmed = models.BooleanField(default=False,
            help_text='The member took this photo or has permission to share it.')
    potd_count = models.IntegerField(default=0)
    approved_at = models.DateTimeField(default=timezone.now, editable=False)
    # None: approved, waiting to debut.
    # 0: has debuted, and joins the rotation at the next reshuffle.
    # 1 and up: its place in the current rotation.
    rotation_position = models.IntegerField(null=True, editable=False,
                                            db_index=True)

    class Meta:
        ordering = ('-date_added', '-caption')

    def __str__(self):
        return u'%s (%s)' % (self.caption, self.pk)

    def get_absolute_url(self):
        return reverse('potd-archive', args=[str(self.id)])

    def save(self, *args, **kwargs):
        if not self.pk:
            self.generate_thumb()
            self.date_added = timezone.now()

        super(Photo, self).save(*args, **kwargs)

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

    def generate_thumb(self):
        if self.thumb:
            self.thumb.delete(save=False)

        parser = ImageFile.Parser()
        for chunk in self.photo.chunks():
            parser.feed(chunk)
        image = parser.close()
        # Capture the format BEFORE scaling and keep it for the save below.
        # scale_image() calls resize(), which returns a new image whose .format
        # is None -- only in-place helpers like thumbnail() carry it over. Move
        # this line after the scale and every thumbnail save loses its format.
        format = image.format
        image = scale_image(image)
        s = BytesIO()
        image.save(s, format)
        thumb_name = os.path.basename(self.photo.path)
        self.thumb.save(thumb_name, ContentFile(s.getvalue()), save=False)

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
