"""
This file contains the admin definitions for the POTD application.
"""
import os.path

from django.contrib import admin
from django.contrib import messages
from django.core.files.base import ContentFile
from django.utils.html import format_html

from core.images.process import prepare_image
from potd.forms import JPEG_QUALITY, THUMB_SIZE, PhotoAdminForm
from potd.models import Photo
from potd.models import DailyPick


IMG_TAG = '<img src="{}" alt="thumbnail" />'


class PhotoAdmin(admin.ModelAdmin):
    form = PhotoAdminForm
    fields = ['photo', 'caption', 'description', 'rights_confirmed', 'user',
              'potd_count']
    readonly_fields = ['legacy_description']
    raw_id_fields = ['user']
    list_display = ['__str__', 'thumbnail', 'approved_at', 'rotation_position']
    actions = ['regen_thumbnail']
    search_fields = ['caption', 'description', 'legacy_description']

    def get_fields(self, request, obj=None):
        fields = list(super().get_fields(request, obj))
        if obj and obj.legacy_description:
            fields.insert(fields.index('description') + 1, 'legacy_description')
        return fields

    def thumbnail(self, obj):
        return format_html(IMG_TAG, obj.thumb.url)

    def has_delete_permission(self, request, obj=None):
        """
        Today's photo can't be deleted, which would leave the site without one
        until midnight. The admin asks this for each photo in a bulk delete too.
        """
        if obj is not None and obj == DailyPick.objects.current_photo():
            return False
        return super().has_delete_permission(request, obj)

    def regen_thumbnail(self, request, qs):
        """
        Regenerates the thumbnail for the selected photos.
        """
        done = 0
        for photo in qs:
            # None of the rules for a new photo apply: the old ones include a
            # GIF, and some that are smaller than we now ask for.
            try:
                with photo.photo.open('rb') as fp:
                    prepared = prepare_image(fp, thumb_size=THUMB_SIZE,
                                             quality=JPEG_QUALITY)
            except (OSError, ValueError, SyntaxError) as e:
                self.message_user(request, "Couldn't read the image of %s: %s" %
                                  (photo, e), messages.ERROR)
                continue
            photo.thumb.delete(save=False)
            photo.thumb.save(os.path.basename(photo.photo.name),
                             ContentFile(prepared.thumb), save=False)
            photo.save(update_fields=['thumb'])
            done += 1
        if done:
            self.message_user(request, 'Thumbnails regenerated: %d.' % done)

    regen_thumbnail.short_description = "Regenerate thumbs for selected photos"


class DailyPickAdmin(admin.ModelAdmin):
    """The history of picks, which only the daily pick writes."""
    list_display = ('date', 'photo', 'thumbnail', 'position')
    list_select_related = ('photo', )
    date_hierarchy = 'date'

    def thumbnail(self, obj):
        return format_html(IMG_TAG, obj.photo.thumb.url) if obj.photo else ''

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Photo, PhotoAdmin)
admin.site.register(DailyPick, DailyPickAdmin)
