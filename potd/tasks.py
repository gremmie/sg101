"""
Celery tasks for the POTD app.

"""

from celery import shared_task

from potd import rotation


@shared_task
def pick_potd():
    rotation.pick()
