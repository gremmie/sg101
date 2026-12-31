"""Forms for the POTD application."""
from django import forms
from django.contrib.admin.widgets import AdminFileWidget
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile

from core.images.process import ImageRejected, prepare_image
from core.images.upload import make_key
from potd.models import PendingPhoto, Photo
from user_photos.forms import UploadImageField


MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 50_000_000
MIN_LONG_SIDE = 640
MAX_SIZE = (1600, 1600)
# 120 wide and as tall as that makes it.
THUMB_SIZE = (120, 100_000)
FORMATS = {'JPEG', 'PNG', 'WEBP'}
JPEG_QUALITY = 88


class PotdImageField(UploadImageField):
    """An image field that turns away a file too large to be worth reading."""
    accepted = 'JPEG, PNG or WebP'

    def to_python(self, data):
        if data and data.size > MAX_BYTES:
            raise forms.ValidationError(
                'That file is larger than 20 MB, which is our limit.',
                code='too_large')
        return super().to_python(data)


class PhotoAdminForm(forms.ModelForm):
    """Adds or edits a Photo, resizing and thumbnailing a new image."""
    photo = PotdImageField(
        widget=AdminFileWidget,
        help_text='A %s, at least %d pixels on its longer side. It is resized '
                  'for you.' % (PotdImageField.accepted, MIN_LONG_SIDE))

    class Meta:
        model = Photo
        fields = ['photo', 'caption', 'description', 'rights_confirmed', 'user',
                  'potd_count']

    thumb_file = None

    def clean_photo(self):
        photo = self.cleaned_data['photo']
        if not isinstance(photo, UploadedFile):
            return photo    # an edit that keeps the image it had

        try:
            prepared = prepare_image(
                photo, max_size=MAX_SIZE, thumb_size=THUMB_SIZE,
                min_long_side=MIN_LONG_SIDE, max_pixels=MAX_PIXELS,
                formats=FORMATS, quality=JPEG_QUALITY)
        except ImageRejected as e:
            raise forms.ValidationError(str(e), code='rejected') from e
        except (OSError, ValueError, SyntaxError) as e:
            # The field has read the header, but not the pixels.
            raise forms.ValidationError(
                "We couldn't read that image. The file may be damaged.",
                code='unreadable') from e

        name = make_key() + prepared.ext
        self.thumb_file = ContentFile(prepared.thumb, name)
        return ContentFile(prepared.image, name)

    def clean(self):
        cleaned_data = super().clean()
        # Not asked of an edit that leaves the image alone: nobody may know who
        # took one of the old photos.
        if self.thumb_file and not cleaned_data.get('rights_confirmed'):
            self.add_error('rights_confirmed',
                           'Please confirm this for a new image.')
        return cleaned_data

    def save(self, commit=True):
        if self.thumb_file:
            self.instance.thumb = self.thumb_file
        return super().save(commit)


class PendingPhotoAdminForm(PhotoAdminForm):
    """The same for a photo that is waiting for approval."""
    class Meta:
        model = PendingPhoto
        fields = ['photo', 'caption', 'description', 'rights_confirmed', 'user']
