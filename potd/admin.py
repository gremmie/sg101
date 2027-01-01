"""
This file contains the admin definitions for the POTD application.
"""
import logging
import os.path

from django.contrib import admin
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.shortcuts import redirect, render
from django.urls import path, reverse
from django.utils import formats
from django.utils.html import format_html

from core.images.process import prepare_image
from core.images.upload import make_key
from potd import moderation, rotation
from potd.forms import (JPEG_QUALITY, THUMB_SIZE, PendingPhotoAdminForm,
                        PhotoAdminForm)
from potd.models import DailyPick, PendingPhoto, Photo, QueuedPhoto
from potd.moderation import delete_file, delete_files


logger = logging.getLogger(__name__)

IMG_TAG = '<img src="{}" alt="thumbnail" />'


class ReadOnlyMixin:
    """Lets the admin look, and nothing more."""
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class DeletesFilesMixin:
    """Deletes the images of the photos that the admin deletes."""
    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        delete_files([obj])

    def delete_queryset(self, request, queryset):
        photos = list(queryset)
        super().delete_queryset(request, queryset)
        delete_files(photos)


class PhotoAdmin(DeletesFilesMixin, admin.ModelAdmin):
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
            # Browsers may keep a file for a year, so this needs a new name.
            stale = photo.thumb.name
            ext = os.path.splitext(photo.photo.name)[1]
            photo.thumb.save(make_key() + ext, ContentFile(prepared.thumb),
                             save=False)
            photo.save(update_fields=['thumb'])
            if stale:
                delete_file(photo.thumb.storage, stale)
            done += 1
        if done:
            self.message_user(request, 'Thumbnails regenerated: %d.' % done)

    regen_thumbnail.short_description = "Regenerate thumbs for selected photos"


class PendingPhotoAdmin(DeletesFilesMixin, admin.ModelAdmin):
    """
    Photos waiting for a decision. Deleting one, rather than rejecting it, tells
    the member nothing.
    """
    form = PendingPhotoAdminForm
    fields = ['photo', 'caption', 'description', 'rights_confirmed', 'user']
    readonly_fields = ['image', 'date_added', 'ip_address']
    raw_id_fields = ['user']
    list_display = ['caption', 'thumbnail', 'user', 'date_added', 'ip_address']
    list_select_related = ['user']
    actions = ['approve_selected', 'reject_selected']

    def get_fields(self, request, obj=None):
        fields = list(super().get_fields(request, obj))
        return ['image', *fields, 'date_added', 'ip_address'] if obj else fields

    def get_object(self, request, object_id, from_field=None):
        """
        Locks the row for a request that may change it. A second click on
        Approve then waits for the first, and finds the photo gone, where saving
        its own copy would put the photo back.
        """
        obj = super().get_object(request, object_id, from_field)
        if obj and request.method == 'POST':
            obj = PendingPhoto.objects.select_for_update().filter(
                pk=obj.pk).first()
        return obj

    def get_urls(self):
        return [
            path('reject/', self.admin_site.admin_view(self.reject_view),
                 name='potd_pendingphoto_reject'),
        ] + super().get_urls()

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {
            'schedule': rotation.schedule_summary(), **(extra_context or {})})

    def thumbnail(self, obj):
        return format_html(IMG_TAG, obj.thumb.url)

    def image(self, obj):
        return format_html('<img src="{}" alt="" style="max-width: 100%" />',
                           obj.photo.url)

    @admin.action(description='Approve selected photos', permissions=['change'])
    def approve_selected(self, request, qs):
        # They debut in the order they are approved.
        for pending in qs.order_by('date_added', 'pk'):
            self.approve(request, pending)

    @admin.action(description='Reject selected photos', permissions=['change'])
    def reject_selected(self, request, qs):
        return self.confirm_rejection(qs)

    def response_change(self, request, obj):
        """Handles the page's own buttons, once the form has been saved."""
        if '_approve' in request.POST:
            self.approve(request, obj)
            return redirect('admin:potd_pendingphoto_changelist')
        if '_reject' in request.POST:
            return self.confirm_rejection([obj])
        return super().response_change(request, obj)

    def approve(self, request, pending):
        photo = self.decide(request, pending, 'approve', moderation.approve)
        if photo:
            day = rotation.projected_run_date(photo)
            self.message_user(request, 'Approved %s. It will be shown on %s.' % (
                photo.caption, formats.date_format(day, 'l, F j, Y')))

    def decide(self, request, pending, verb, decision):
        """
        Returns what decision(pending) does, or None if it failed, which the
        admin is told.
        """
        try:
            return decision(pending)
        except PendingPhoto.DoesNotExist:
            self.message_user(request, '%s is no longer waiting.' %
                              pending.caption, messages.WARNING)
        except Exception:
            logger.exception("Couldn't %s the pending POTD %s", verb, pending.pk)
            self.message_user(
                request, "Couldn't %s %s. It is still waiting, so you can try "
                'again.' % (verb, pending.caption), messages.ERROR)

    def confirm_rejection(self, photos):
        ids = ','.join(str(p.pk) for p in photos)
        return redirect(
            '%s?ids=%s' % (reverse('admin:potd_pendingphoto_reject'), ids))

    def reject_view(self, request):
        """Asks for a reason, then rejects the photos named in the URL."""
        if not self.has_change_permission(request):
            raise PermissionDenied

        ids = [i for i in request.GET.get('ids', '').split(',') if i.isdecimal()]
        photos = list(PendingPhoto.objects.filter(pk__in=ids)
                      .select_related('user'))
        if not photos:
            self.message_user(request, 'Those photos are no longer waiting.',
                              messages.WARNING)
            return redirect('admin:potd_pendingphoto_changelist')

        if request.method != 'POST':
            return render(request, 'admin/potd/pendingphoto/reject.html', {
                **self.admin_site.each_context(request),
                'title': 'Reject photos',
                'opts': self.opts,
                'photos': photos,
            })

        reason = request.POST.get('reason', '')

        def reject(pending):
            moderation.reject(pending, reason)
            return True

        done = sum(1 for pending in photos
                   if self.decide(request, pending, 'reject', reject))
        if done:
            self.message_user(request, 'Photos rejected: %d.' % done)
        return redirect('admin:potd_pendingphoto_changelist')


class QueuedPhotoAdmin(ReadOnlyMixin, admin.ModelAdmin):
    """The photos waiting to debut, next one first."""
    list_display = ['title', 'thumbnail', 'user', 'approved_at', 'runs_on']
    list_display_links = None
    list_select_related = ['user']
    ordering = ['approved_at', 'pk']
    sortable_by = []

    def get_queryset(self, request):
        return super().get_queryset(request).filter(rotation_position=None)

    def title(self, obj):
        return format_html('<a href="{}">{}</a>', reverse(
            'admin:potd_photo_change', args=[obj.pk]), obj.caption)

    def thumbnail(self, obj):
        return format_html(IMG_TAG, obj.thumb.url)

    def runs_on(self, obj):
        return rotation.projected_run_date(obj)


class DailyPickAdmin(ReadOnlyMixin, admin.ModelAdmin):
    """The history of picks, which only the daily pick writes."""
    list_display = ('date', 'photo', 'thumbnail', 'position')
    list_select_related = ('photo', )
    date_hierarchy = 'date'

    def thumbnail(self, obj):
        return format_html(IMG_TAG, obj.photo.thumb.url) if obj.photo else ''


admin.site.register(Photo, PhotoAdmin)
admin.site.register(PendingPhoto, PendingPhotoAdmin)
admin.site.register(QueuedPhoto, QueuedPhotoAdmin)
admin.site.register(DailyPick, DailyPickAdmin)
