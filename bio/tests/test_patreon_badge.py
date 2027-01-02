"""
Tests for the Patreon badge.
"""
import importlib
import os

from django.apps import apps as global_apps
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from bio.models import Badge
from bio.models import BadgeOwnership

migration = importlib.import_module('bio.migrations.0002_patreon_badge')


class PatreonBadgeTests(TestCase):

    def setUp(self):
        self.badge = Badge.objects.get(numeric_id=migration.NUMERIC_ID)
        self.user = User.objects.create_user('kelp', '', 'pw')

    def test_its_image_is_committed(self):
        path = os.path.join(settings.PROJECT_PATH, '..', 'media',
                            self.badge.image.name)
        self.assertTrue(os.path.exists(path), path)

    def test_an_admin_can_award_it(self):
        admin = User.objects.create_superuser('boss', '', 'pw')
        self.client.force_login(admin)
        url = reverse('admin:bio_userprofile_change',
                      args=[self.user.profile.pk])

        # Send the form back as the page gave it, plus the badge.
        response = self.client.get(url)
        form = response.context['adminform'].form
        data = {name: form[name].value() for name in form.fields}
        del data['avatar']
        # A browser sends nothing for an empty field or an unticked box.
        data = {name: value for name, value in data.items()
                if value is not None and value is not False}
        formset = response.context['inline_admin_formsets'][0].formset
        prefix = formset.prefix
        data.update({
            f'{prefix}-TOTAL_FORMS': 1,
            f'{prefix}-INITIAL_FORMS': 0,
            f'{prefix}-0-profile': self.user.profile.pk,
            f'{prefix}-0-badge': self.badge.pk,
            f'{prefix}-0-count': 1,
        })
        response = self.client.post(url, data)

        self.assertRedirects(response,
                             reverse('admin:bio_userprofile_changelist'))
        response = self.client.get(
            reverse('bio-view_profile', args=[self.user.username]))
        self.assertContains(response, self.badge.image.url)
        self.assertContains(response, 'Patreon Pin')

    def test_running_again_creates_no_duplicates(self):
        migration.add_badge(global_apps, None)

        self.assertEqual(
            Badge.objects.filter(numeric_id=migration.NUMERIC_ID).count(), 1)

    def test_the_fixture_creates_no_duplicates(self):
        """A new database is migrated and then given the fixture."""
        call_command('loaddata', 'badges.json', verbosity=0)

        self.assertEqual(
            Badge.objects.filter(numeric_id=migration.NUMERIC_ID).count(), 1)

    def test_reversing_removes_it_when_nobody_has_it(self):
        migration.remove_unowned(global_apps, None)

        self.assertFalse(
            Badge.objects.filter(numeric_id=migration.NUMERIC_ID).exists())

    def test_reversing_keeps_it_when_somebody_has_it(self):
        BadgeOwnership.objects.create(profile=self.user.profile,
                                      badge=self.badge)

        migration.remove_unowned(global_apps, None)

        self.assertTrue(
            Badge.objects.filter(numeric_id=migration.NUMERIC_ID).exists())
