# Research: the existing `potd` app

Measured 2026-12-21 against the code on `main` (9961bcb4), the dev database, and
production on leopard (read-only queries and `du`/`find` over `media/potd`).

## Code

About 420 lines of app code, 212 of tests. One migration (`0001_initial`, the
backfilled initial migration from the modernization).

| File | What it does |
|---|---|
| `potd/models.py` | `Photo`, `Current` (singleton, pk=1), `Sequence` (singleton, pk=1) and their managers; `Photo.generate_thumb()` |
| `potd/tools.py` | `get_sequence()`, `new_sequence()`, `pick_potd()`, the midnight rotation |
| `potd/tasks.py` | Celery task wrapping `pick_potd()`; `CELERY_BEAT_SCHEDULE["potd"]` runs it at 00:00 `TIME_ZONE` |
| `potd/receivers.py` | `post_save` → `Sequence.objects.insert_photo()`, `post_delete` → `remove_photo()` |
| `potd/views.py` | `/potd/` (today's) and `/potd/archive/<id>/` |
| `potd/admin.py` | `PhotoAdmin` (TinyMCE on `description`, a "regenerate thumbs" action), `CurrentAdmin`, `SequenceAdmin` |
| `potd/templatetags/potd_tags.py` | `{% photo_of_the_day %}`, the sidebar block on every page |
| `potd/management/commands/pick_potd.py` | the same rotation from `manage.py` |
| `sg101/templates/potd/view.html`, `potd/v3/potd_block.html` | the page and the sidebar block |

### Models

```python
class Photo(models.Model):
    photo = models.ImageField(upload_to='potd/%Y/%m/%d')
    thumb = models.ImageField(upload_to='potd/%Y/%m/%d/thumbs', blank=True, null=True)
    caption = models.CharField(max_length=128)      # used as the title
    description = models.TextField()                 # HTML from TinyMCE, rendered |safe
    user = models.ForeignKey(User, related_name='potd_set', on_delete=CASCADE)
    date_added = models.DateField()
    potd_count = models.IntegerField(default=0)

class Current(models.Model):     # always pk=1
    potd = models.ForeignKey(Photo, on_delete=CASCADE)

class Sequence(models.Model):    # always pk=1
    seq = models.CharField(max_length=4096)  # comma-separated Photo ids
```

### How the rotation works

```mermaid
flowchart TD
    beat[Celery beat 00:00] --> pick[tools.pick_potd]
    pick --> c{Current exists,<br/>sequence non-empty,<br/>current not last?}
    c -- no --> shuffle[new_sequence:<br/>shuffle all Photo ids,<br/>write CSV to Sequence]
    shuffle --> first[Current = seq 0]
    c -- yes --> next[Current = seq index current + 1]
    first --> count[potd_count += 1]
    next --> count
    save[Photo post_save] --> ins[insert id just after Current<br/>= tomorrow's photo]
    del[Photo post_delete] --> rem[remove id from sequence]
```

The issue's "approve → becomes tomorrow's POTD" **already exists for photos an
admin adds**: `insert_photo()` puts a new id right after the current one.

### Weak points

1. **`Sequence.seq` is a 4,096-character CSV.** It holds 575 ids in 2,219
   characters today. At about 4.9 characters per id, it overflows at about 830
   photos, and the overflow fails on a CharField `max_length` that Postgres
   enforces. This is the "better way to store the shuffled list" the issue
   points at.
2. **`insert_photo()` runs on every `post_save`, not only on create.** Editing
   an old photo's caption in the admin is a no-op only because of
   `if photo_id not in seq`. Several approvals on one day each go "just after
   current", so they stack in reverse order of approval: the newest approval
   shows first.
3. **Singletons by convention.** `Current` and `Sequence` are fetched by `pk=1`
   with no constraint. Tests and other apps' tests (`comments`,
   `core/tests/test_real_client_ip.py`) create `Current(pk=1, …)` by hand.
4. **`pick_potd()` errors are only logged.** If the current photo isn't in the
   sequence (for example after a hand edit), it logs and returns, so the same
   photo stays up every day until someone notices. A missing next photo does
   the same.
5. **`description` is raw HTML rendered `|safe`.** That's fine while only admins
   write it in TinyMCE. **It can't be how member-submitted text is stored.**
   Members' text needs the site's Markdown path (`core.markup`, rendered into a
   sibling `html` field, as `Post.body`/`html` does).
6. **The thumbnail is 120 px wide, generated on first save**, with a
   format-preservation subtlety commented in `generate_thumb()`.
7. **`date_added` is a `DateField` set from `timezone.now()`**, so it gets a
   datetime truncated by Django. Harmless.

## Data (production, 2026-12-21)

| Measure | Value |
|---|---|
| `Photo` rows | **575**, from 227 members |
| Added per year | 78 (2006), 103 (2007) … 9 (2018), 7 (2019), **1 (2020), none since** |
| Most recent | id 610, 2020-09-26 |
| Files under `media/potd` | 1,155 files, **71 MB**; every referenced file present; 7 unreferenced |
| Distinct files referenced | 574 photos + 574 thumbs (one row shares its file with another) |
| Path layouts | old `potd/1.0/<name>` + `<name>-t.jpg` thumbs; newer `potd/YYYY/MM/DD/` + `thumbs/` |
| Formats | 859 jpg, 7 jpeg, 2 gif |
| Width (px) | min 320, p10 550, **median 720, p90 720**, max 950 |
| Height (px) | min 240, p10 400, median 509, p90 720, max 1208 |
| File size | median 99 KB, max 326 KB |
| Comments on POTD photos | **7,946** (generic FK, `content_type = potd.photo`) |

**Submissions stopped in 2020.** The only way to submit is the `mailto:` at
the bottom of `view.html`. The new upload screen is what brings submissions
back, not a nicety.

Photos were evidently hand-sized to about 720 px wide, the width of the content
column. That's a natural "resize if bigger" target.

## What else depends on it

| Where | Dependency |
|---|---|
| `comments` | 7,946 rows point at `potd.Photo` by content type + `object_id`. `Photo.can_comment_on()` limits comments to today's photo. |
| `bio/receivers.py` | `post_save` on `potd.Photo` with `created=True` → `award_badge(POTD_PIN)`, which **increments a count** each time it's called |
| `v3/base.html` | `{% photo_of_the_day %}` on every page |
| `sg101/urls.py` | `path('potd/', include('potd.urls'))` |
| `CELERY_BEAT_SCHEDULE` | `potd.tasks.pick_potd` at midnight |
| Tests elsewhere | `comments/tests/test_views.py`, `comments/tests/test_templatetags.py`, `core/tests/test_real_client_ip.py`, `core/tests/templatetags/test_shared_tags.py`, `bio/tests/test_receivers.py`, `core/tests/images/test_real_images.py` |
| Tools | `tools/site_smoke.py` (`/potd/`), `tools/image_smoke.py` (exercises `generate_thumb`) |
| Backups | `media/potd` is in `media/`, synced nightly to the backup media bucket by `backup/backup.sh` |
| `.gitignore`, `.dockerignore` | `media/potd` |

Search doesn't index POTD.
