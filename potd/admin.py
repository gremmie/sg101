"""
This file contains the admin definitions for the POTD application.
"""
from django.contrib import admin
from django.conf import settings
from django.utils.html import format_html

from potd.models import Photo
from potd.models import DailyPick


IMG_TAG = '<img src="{}" alt="thumbnail" />'


class PhotoAdmin(admin.ModelAdmin):
    fields = ['photo', 'caption', 'description', 'user', 'potd_count']
    raw_id_fields = ['user']
    list_display = ['__str__', 'thumbnail', 'approved_at', 'rotation_position']
    actions = ['regen_thumbnail']
    search_fields = ['caption', 'description']

    class Media:
        js = settings.GPP_THIRD_PARTY_JS['tiny_mce']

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
        for photo in qs:
            photo.generate_thumb()
            photo.save()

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
