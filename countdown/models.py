from django.core.cache import cache
from django.core.cache.utils import make_template_fragment_key
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.db import models


class ActiveEventManager(models.Manager):
    """Manager for all active events."""
    def get_queryset(self):
        return super(ActiveEventManager, self).get_queryset().filter(
                is_active=True)


class Event(models.Model):
    """Model for events we are counting down for."""
    name = models.CharField(max_length=64)
    url = models.URLField(max_length=200)
    event_date = models.DateTimeField()
    is_active = models.BooleanField(db_index=True)

    objects = models.Manager()
    active_objects = ActiveEventManager()

    def __str__(self):
        return u"{} on {}".format(
            self.name, self.event_date.strftime('%m/%d/%Y'))

    class Meta:
        ordering = ['event_date']


@receiver(post_save, sender=Event)
@receiver(post_delete, sender=Event)
def clear_countdown(sender, **kwargs):
    """Drop the cached header countdown, so an edit in the admin shows at once."""
    cache.delete(make_template_fragment_key('countdown_v3'))
