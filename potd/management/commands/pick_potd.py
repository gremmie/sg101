"""
pick_potd is a custom manage.py command for the POTD application.
Calling it will pick today's POTD, if today doesn't have one yet.

"""
from django.core.management.base import BaseCommand

from potd import rotation


class Command(BaseCommand):
    help = "Chooses today's POTD, if it hasn't been chosen yet."

    def handle(self, *args, **options):
        rotation.pick()
