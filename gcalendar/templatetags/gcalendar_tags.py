"""Template tags for the gcalendar application."""
from django import template
from django.utils import timezone

from gcalendar.models import Event


register = template.Library()


@register.inclusion_tag('gcalendar/v3/upcoming_events_block_tag.html')
def upcoming_events_block(count=5):
    """The next few events on the site's calendar, for the sidebar.

    Only events on the calendar as approved are listed: one with a change or a
    deletion waiting on the staff drops out until the staff deal with it.
    Events added straight to the Google calendar are not in the database, so
    they never show here. An event that has started but not ended still shows.
    """
    events = Event.objects.filter(
        status=Event.ON_CAL,
        end_date__gte=timezone.localdate(),
    ).order_by('start_date', 'start_time', 'pk')[:count]
    return {'events': events}
