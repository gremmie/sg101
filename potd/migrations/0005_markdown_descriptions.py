"""
Descriptions become Markdown, and date_added gains a time.

The existing descriptions are HTML, so the column is renamed to keep them and
a new, empty one takes its name.
"""
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('potd', '0004_delete_current_sequence'),
    ]

    operations = [
        migrations.RenameField(
            model_name='photo',
            old_name='description',
            new_name='legacy_description',
        ),
        migrations.AlterField(
            model_name='photo',
            name='legacy_description',
            field=models.TextField(blank=True, editable=False, verbose_name='Legacy description (HTML)'),
        ),
        migrations.AddField(
            model_name='photo',
            name='description',
            field=models.TextField(blank=True, default='', help_text='Optional. Markdown, as in a forum post.'),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name='photo',
            name='caption',
            field=models.CharField(max_length=128, verbose_name='title'),
        ),
        migrations.AddField(
            model_name='photo',
            name='rights_confirmed',
            field=models.BooleanField(default=False, help_text='The member took this photo or has permission to share it.'),
        ),
        # Left to itself Django reads each date as midnight UTC, which is the
        # evening before in TIME_ZONE.
        migrations.RunSQL(
            sql=[(
                'ALTER TABLE potd_photo ALTER COLUMN date_added '
                'TYPE timestamp with time zone '
                'USING date_added::timestamp AT TIME ZONE %s',
                [settings.TIME_ZONE])],
            reverse_sql=[(
                'ALTER TABLE potd_photo ALTER COLUMN date_added TYPE date '
                'USING (date_added AT TIME ZONE %s)::date',
                [settings.TIME_ZONE])],
            state_operations=[
                migrations.AlterField(
                    model_name='photo',
                    name='date_added',
                    field=models.DateTimeField(),
                ),
            ],
        ),
    ]
