"""
Views for the POTD application.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.functions import get_ip
from potd import moderation, rotation
from potd.forms import SubmitForm
from potd.models import DailyPick, PendingPhoto, Photo


def view(request):
    potd = DailyPick.objects.current_photo()
    return render(request, 'potd/view.html', {
        'potd': potd,
        'is_current': True,
        'rotation': rotation.rotation_status(),
        })


def archive(request, id):
    photo = get_object_or_404(Photo, pk=id)
    return render(request, 'potd/view.html', {
        'potd': photo,
        'is_current': False,
        })


@login_required
def submit(request):
    """Takes a photo from a member, and shows the ones they have waiting."""
    pending = PendingPhoto.objects.filter(user=request.user)
    form = None
    if len(pending) < moderation.MAX_PENDING:
        form = SubmitForm(request.POST or None, request.FILES or None,
                          user=request.user)
        if form.is_valid():
            moderation.submit(form.save(commit=False), get_ip(request))
            messages.success(
                request, "Thank you! Your photo is waiting for the staff to look "
                "at it. We'll email you when they have.")
            return redirect('potd-submit')
    elif request.method == 'POST':
        messages.warning(request, 'That photo was not sent.')

    return render(request, 'potd/submit.html', {
        'form': form,
        'pending': pending,
        'max_pending': moderation.MAX_PENDING,
        })


@login_required
@require_POST
def withdraw(request, pk):
    try:
        moderation.withdraw(request.user, pk)
    except PendingPhoto.DoesNotExist:
        # A second click, or an admin got to it first.
        messages.warning(request, 'That photo is no longer waiting.')
    else:
        messages.success(request, 'Your photo has been withdrawn.')
    return redirect('potd-submit')
