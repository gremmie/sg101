# Detailed design: Rework photo of the day

GitHub issue #38. Requirements were agreed with Brian on 2026-12-21
(`idea-honing.md`). Research is in `research/`. This document stands on its
own.

## 1. Overview

SurfGuitar101's photo of the day (`potd` app) shows one member photo a day,
chosen from a shuffled rotation of 575 photos. Photos are added only by an
admin in the Django admin, after a member emails one in, and each needs
preparing by hand. No photo has been added since 2020.

This rework:

- lets **any active member submit a photo** from the site. The photo is
  resized and thumbnailed automatically, and **waits for admin approval**;
- **schedules approved photos first-in, first-out** as the next photos of the
  day; after its debut, each joins the shuffled rotation at the next
  reshuffle;
- **emails the member** when the photo is approved (with its run date) or
  rejected (with an optional reason);
- **moves all POTD images to a dedicated S3 bucket**, behind Django's
  `Storage` API, so `ImageField` and the admin keep working;
- **replaces the comma-separated `Sequence` and the `Current` singleton**
  with fields on `Photo` and a per-day `DailyPick` table;
- makes **new descriptions Markdown** and drops TinyMCE from the POTD admin;
  the 575 existing HTML descriptions are **kept as they are**, displayed
  unchanged;
- shows the **schedule** in the admin and the **rotation position** on the
  public page.

The app is reworked **in place**. `Photo` keeps its table, ids, comments,
archive URLs and badges.

## 2. Detailed requirements

Consolidated from `idea-honing.md` (Q1–Q11 and the amendments).

### 2.1 Storage (Q1, amended)

- R1.1 All POTD images, new and existing, are stored in a **new S3 bucket
  dedicated to POTD**.
- R1.2 Access is through **a `Storage` subclass of our own** in `core/`, over
  `core.s3.S3Bucket`; **not** `django-storages`, which has no release since
  2025-04-01 and no official Django 5.2 support. `ImageField`, `.url`,
  `.delete()` and the admin's file widget must keep working.
- R1.3 The backend is chosen by Django's `STORAGES` setting: S3 in production,
  local or in-memory in dev and tests. One code path.
- R1.4 Existing photos are copied to the bucket **under the keys the database
  already stores**. No `Photo` rows change.
- R1.5 The bucket has **versioning, and a lifecycle rule expiring noncurrent
  versions after 90 days**. No other backup.
- R1.6 Pending uploads live in the same bucket under their own prefix.
  Rejection deletes them.

### 2.2 Structure (Q2)

- R2.1 Rework `potd` in place. No new app.

### 2.3 Who may submit (Q3)

- R3.1 Any logged-in, **active** member.
- R3.2 At most **3 pending submissions per member** at a time. No time-based
  rate limit.
- R3.3 No Turnstile.

### 2.4 Image rules (Q4, processing amendment)

- R4.1 Reject if the long side is **under 640 px**.
- R4.2 Shrink to fit **1600 px on the long side**. Correct EXIF orientation
  first.
- R4.3 Thumbnail **120 px wide**.
- R4.4 Accept **JPEG, PNG, WebP**. Reject **HEIC** (with the existing
  `user_photos` message) and **GIF**.
- R4.5 Reject files **over 20 MB**, and images whose header dimensions exceed
  **50 MP**, before decoding.
- R4.6 Processing runs **in the upload request**, as in `user_photos`.

### 2.5 Submission form (Q5)

- R5.1 **Title**: required, plain text, 128 characters.
- R5.2 **Description**: optional, site Markdown, rendered when the page is
  shown. The HTML is not stored.
- R5.3 **Rights confirmation**: a required checkbox confirming the member took
  the photo or has permission to share it.
- R5.4 The admin may edit title and description before approving.
- R5.5 **Legacy descriptions stay as HTML.** Existing photos get a blank
  Markdown description, and their HTML moves to `legacy_description`, which is
  displayed unchanged whenever `description` is blank. Nothing overwrites it, so
  clearing a photo's Markdown brings it back. The admin shows the legacy
  HTML read-only for reference. No HTML-to-Markdown converter.
- R5.6 **No TinyMCE** in the POTD admin; the description is a plain textarea
  with Markdown help. (TinyMCE stays for `news` and `bulletins`.)

### 2.6 Scheduling (Q6, amended)

- R6.1 Approved photos debut **first-in, first-out** by approval time, one
  per day, ahead of the rotation.
- R6.2 With no debut waiting, the **shuffled rotation** continues.
- R6.3 After its debut, a photo **joins the rotation at the next reshuffle**.
- R6.4 No admin date picking.

### 2.7 Member notification (Q7)

- R7.1 On approval, an **email** with the date the photo will run.
- R7.2 On rejection, an **email** with the admin's optional reason, or a
  generic polite note if none is given.
- R7.3 No private messages (inboxes are capped at 30 and many are full).
- R7.4 The submit page lists the member's **pending submissions**, each with a
  **withdraw** button.

### 2.8 Admin workflow (Q8)

- R8.1 **Email the admins** on each new submission (`email_admins`).
- R8.2 **Approve and Reject** as list actions (bulk) and as **buttons on each
  pending entry's change page**.
- R8.3 **Reject** goes through a **confirmation page** with an optional reason
  (one reason shared when rejecting several), then deletes the files and the
  entry and emails the member.

### 2.9 Admin direct add (Q9)

- R9.1 The admin can still add a `Photo` directly. It gets the **same
  processing**, counts as **approved**, joins the **same debut queue**, and
  awards the badge as usual.

### 2.10 Public pages (Q10)

- R10.1 Replace the `mailto:` with a **"Submit a photo" link** to a new submit
  page, which shows the form and the member's pending list. At 3 pending, an
  explanation replaces the form. The link is **shown to everyone**. The view
  is `login_required`, so a logged-out visitor goes to the login page and
  returns to the form afterwards (`?next=`).
- R10.2 Show the **larger image scaled to the column**, with a click through
  to full size.
- R10.3 No archive gallery or profile listing (no follow-up issues wanted).

### 2.11 Deactivation (Q11)

- R11.1 When `antispam` deactivates a member, their **pending submissions and
  files are deleted**, with no email. Approved photos, including queued ones,
  are left alone.

### 2.12 Schedule visibility (amendment)

- R12.1 Admin: a **summary line** on the pending list (next reshuffle
  expected; queue with run dates).
- R12.2 Admin: a **Queue** list of photos waiting to debut, with a **"Runs
  on"** column.
- R12.3 Admin: a **POTD pending count** in the dashboard bar shown on every
  admin page.
- R12.4 Public page: **"This photo is #200 of 577 in the current rotation.
  The next shuffle is expected around January 2028."** (the month only).

## 3. Architecture overview

```mermaid
flowchart LR
    subgraph Member
      M1[/potd/submit/] -->|POST image + title + desc| F[SubmitForm]
    end
    F -->|validate + process<br/>in request| P[core.images.process]
    P -->|image + thumb| PP[(PendingPhoto)]
    PP -.->|files| S3[(POTD S3 bucket<br/>potd/pending/…)]
    F -->|email_admins| A[Admins]

    subgraph Admin
      PA[PendingPhotoAdmin<br/>approve / reject] -->|approve| PH[(Photo<br/>approved_at, rotation_position=NULL)]
      PA -->|reject + reason| DEL[delete files + row]
      DA[PhotoAdmin direct add] -->|process| PH
    end
    PH -.->|files moved| S3b[(POTD S3 bucket<br/>potd/YYYY/MM/DD/…)]
    PA -->|email| Mem[Member]
    DEL -->|email| Mem

    beat[Celery beat 00:00] --> R[potd.rotation.pick]
    R --> DP[(DailyPick<br/>date unique)]
    R --> PH
    DP --> V[/potd/ and sidebar/]
```

Main boundaries:

| Module | Responsibility |
|---|---|
| `core/storage.py` (new) | `S3Storage`, a Django `Storage` over `core.s3.S3Bucket` |
| `core/s3.py` | gains the single-object read, head and delete calls the storage needs |
| `core/images/process.py` (new) | storage-independent image preparation: validate, orient, shrink, thumbnail. `core/images/upload.py` is refactored onto it |
| `potd/models.py` | `PhotoBase` (abstract) → `Photo`, `PendingPhoto`; `DailyPick`; `QueuedPhoto` (proxy) |
| `potd/rotation.py` (new) | the daily pick, reshuffle, queue and schedule projections |
| `potd/moderation.py` (new) | approve, reject, withdraw, deactivation cleanup, and their emails |
| `potd/forms.py` (new) | `SubmitForm`, and the admin `PhotoAdminForm` sharing its image validation |
| `potd/views.py` | today, archive, submit, withdraw |
| `potd/admin.py` | `PhotoAdmin`, `PendingPhotoAdmin`, `QueuedPhotoAdmin`, `DailyPickAdmin` |

## 4. Components and interfaces

### 4.1 `core.storage.S3Storage`

A `django.core.files.storage.Storage` subclass, `@deconstructible`,
configured through `STORAGES["potd"]["OPTIONS"]`:

```python
class S3Storage(Storage):
    def __init__(self, bucket_name, base_url, region_name, access_key, secret_key,
                 cache_control='max-age=31536000, immutable'): ...
    def _open(self, name, mode='rb') -> File      # GetObject into a SpooledTemporaryFile
    def _save(self, name, content) -> str         # S3Bucket.upload_from_file, ContentType by extension
    def delete(self, name) -> None                # DeleteObject; a missing key is not an error
    def exists(self, name) -> bool                # HeadObject; 404 → False, other errors raise
    def size(self, name) -> int                   # HeadObject ContentLength
    def url(self, name) -> str                    # base_url + quoted key; no network call
```

- **No ACLs.** The bucket has Object Ownership "bucket owner enforced", and a
  bucket policy grants public `GetObject`. `upload_from_file(..., public=…)`
  must therefore not send an ACL for this bucket. `S3Bucket` gains a way to
  skip the ACL (a constructor flag), because `sg101.user.photos` keeps its
  current behaviour.
- **`get_available_name`** keeps Django's default behaviour (append random
  characters on a collision), which costs one `exists()` per save.
- **`url()`** takes a configured **base URL up to the key**, not the
  `bucket_url_prefix(base_url, bucket)` path style, so a virtual-hosted URL
  (`https://<bucket>.s3.<region>.amazonaws.com/`) works. The bucket name must
  have **no dots** (for example `sg101-potd`), or virtual-hosted TLS fails.
- `core.s3.content_type_for()` already gives the content type.

`Photo.photo` / `.thumb` and `PendingPhoto.photo` / `.thumb` use
`storage=potd_storage`, a module-level callable returning `storages["potd"]`.
Migrations record the callable, not the backend.

Settings (`base.py`, via `django-environ`; added to `.env.example`):

```python
POTD_S3_STORAGE = {          # the bucket, for a deployment to use as STORAGES['potd']
    'BACKEND': 'core.storage.S3Storage',
    'OPTIONS': {...},        # from POTD_BUCKET, POTD_BASE_URL, POTD_REGION,
}                            # POTD_ACCESS_KEY, POTD_SECRET_KEY
STORAGES = {
    'default': {...},            # unchanged
    'staticfiles': {...},        # unchanged
    'potd': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
}
```

- `production.py` sets `STORAGES['potd']` to `POTD_S3_STORAGE`. `S3Storage`
  itself refuses an empty option, and the models build it as they load, so a
  half-configured site doesn't start. The key doesn't fall back to the user
  photos' one, which can't reach this bucket.
- **`dev.py` always uses `FileSystemStorage`**, even with `POTD_BUCKET` in
  `.env`: dev's database is a copy of production's with the same keys, so
  regenerating a thumbnail would delete the one production is using.
- `test.py` / `docker_test.py` use `django.core.files.storage.InMemoryStorage`.

### 4.2 `core.images.process`

Storage-independent preparation, shared by `potd` and (after refactoring)
`core.images.upload`:

```python
class ImageRejected(ValueError): ...           # message suitable for a form error

@dataclass
class PreparedImage:
    image: bytes; thumb: bytes; ext: str       # '.jpg' | '.png' | '.webp'
    size: tuple[int, int]

def prepare_image(fp, *, max_size, thumb_size, min_long_side=None,
                  max_pixels=None, formats=None) -> PreparedImage
```

Order: open (header only) → check format against `formats` → check
`width*height <= max_pixels` → `load()` → `orient_image` → check the long
side ≥ `min_long_side` (after orientation) → `thumbnail(max_size)` if
`exceeds` → encode in the source format (JPEG at quality 88) → thumbnail
`thumb_size` from the shrunk image → encode.

- POTD calls it with `max_size=(1600, 1600)`, `thumb_size=(120, <large>)` (120
  px **wide**, as today), `min_long_side=640`, `max_pixels=50_000_000`,
  `formats={'JPEG', 'PNG', 'WEBP'}`.
- `core.images.upload.upload()` / `_process_local_upload()` keep their
  signatures and call `prepare_image` for the processing half, so
  `user_photos` behaves the same. Its tests and `tools/image_smoke.py` pin
  that.

### 4.3 Models (`potd/models.py`)

```python
class PhotoBase(models.Model):
    photo = models.ImageField(storage=potd_storage, upload_to=...)
    thumb = models.ImageField(storage=potd_storage, upload_to=..., blank=True)
    caption = models.CharField('title', max_length=128)
    description = models.TextField(blank=True)        # Markdown source
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name=...)
    date_added = models.DateTimeField()                # submission time
    rights_confirmed = models.BooleanField(default=False)
    class Meta: abstract = True
    # description_html: a property, site_markup(description)

class PendingPhoto(PhotoBase):           # related_name='pending_potd_set'
    photo upload_to 'potd/pending/%Y/%m/%d', thumb 'potd/pending/%Y/%m/%d/thumbs'
    ip_address = models.GenericIPAddressField(null=True)   # as PendingDownload; via core.functions.get_ip
    class Meta: ordering = ('date_added',)

class Photo(PhotoBase):                  # related_name='potd_set' (unchanged)
    photo upload_to 'potd/%Y/%m/%d', thumb 'potd/%Y/%m/%d/thumbs'  (unchanged)
    potd_count = models.IntegerField(default=0)                     (unchanged)
    legacy_description = models.TextField(blank=True, editable=False)   # HTML
    # description_html falls back to legacy_description when there's no Markdown
    approved_at = models.DateTimeField(db_index=True)
    rotation_position = models.IntegerField(null=True, db_index=True)
    # NULL  = approved, waiting to debut (the queue)
    # 0     = debuted this cycle, joins at the next reshuffle
    # 1..N  = place in the current shuffled cycle

class QueuedPhoto(Photo):                # proxy: Photo.objects.filter(rotation_position=None)
    class Meta: proxy = True             #        .order_by('approved_at', 'pk')

class DailyPick(models.Model):
    date = models.DateField(unique=True)                       # local date (TIME_ZONE)
    photo = models.ForeignKey(Photo, null=True, on_delete=models.SET_NULL)
    position = models.IntegerField(null=True)                  # NULL for a debut
    class Meta: ordering = ('-date',)
```

Notes:

- **`caption` keeps its column name**, with the label "Title", to avoid
  renaming a field that templates, admin and tests use. `Photo.description`
  changes meaning (HTML → Markdown source); the legacy migration (§5.2) moves
  the existing HTML out of it.
- **`description_html` is a property**, not a column. It renders and sanitises
  the Markdown on each use (about 1 ms for 300 characters, no queries, measured
  2026-12-23), or returns `legacy_description` as it is. A stored copy would go
  stale whenever the rendering rules changed.
- **`date_added` becomes a `DateTimeField`.** Existing dates convert at
  midnight local time. The template shows it with `|date:"d F Y"` as now.
- **`rights_confirmed`** is `True` on everything submitted through the form or
  the admin (the admin form has the same checkbox). Legacy rows migrate as
  `False`, meaning "not recorded".
- **`DailyPick.position`** records the rotation position *at pick time*, so the
  rotation's cursor survives later deletes and reshuffles (§4.4). `SET_NULL`
  keeps the history row if a photo is deleted.
- `Current` and `Sequence` are removed, along with `potd/receivers.py`.
  `bio.receivers.on_photo_save` (badge on create) stays and fires for
  approvals and direct adds alike.
- `Photo.can_comment_on()` becomes "is today's pick".
  `Photo.get_absolute_url()` is unchanged.

### 4.4 Rotation (`potd/rotation.py`)

```python
def todays_pick(today=None) -> DailyPick | None     # latest DailyPick with date <= today
def current_photo(today=None) -> Photo | None
def pick(today=None) -> DailyPick                    # idempotent; the beat task and manage.py command
def queue() -> QuerySet[Photo]                       # rotation_position IS NULL, by approved_at, pk
def cursor() -> int                                  # position of latest DailyPick with position not NULL, else 0
def remaining_in_cycle() -> int                      # Photos with rotation_position > cursor()
def projected_run_date(photo, today=None) -> date    # for a queued photo
def next_reshuffle_date(today=None) -> date
def rotation_status(photo, today=None) -> RotationStatus | None   # for the public line
```

**`pick(D)`**, inside `transaction.atomic()`:

1. If a `DailyPick` for D exists, return it. The unique constraint on `date`
   backs this up: an `IntegrityError` from a concurrent run is treated as "done".
2. If `queue()` is non-empty, take its first photo, set its
   `rotation_position = 0`, and record `DailyPick(D, photo, position=None)`.
3. Else take the photo with the lowest `rotation_position > cursor()`, and
   record `DailyPick(D, photo, position=photo.rotation_position)`.
4. If there is none, **reshuffle**: every `Photo` with a non-NULL position (0s
   included) gets a new random position 1..N in one `bulk_update`. Take
   position 1 and record it.
5. If there are no photos at all, record nothing and return `None`.
6. `potd_count += 1` on the chosen photo (an `F()` update).

The cursor comes from `DailyPick.position`, not from today's photo, so a
debut day (position NULL) doesn't reset the rotation. A photo given 0 at its
debut sits below any cursor ≥ 1, so it isn't picked again until the next
reshuffle (R6.3).

**Projections** (one photo per day; `tomorrow = D + 1`):

- A queued photo at index *k* (0-based) of `queue()` runs on
  `tomorrow + k`, or on *today* if today's pick hasn't run yet. In practice the
  midnight beat has always run by the time an admin approves.
- `next_reshuffle_date = tomorrow + len(queue()) + remaining_in_cycle()`.
- `rotation_status(photo)`:
  - for a rotation pick: `#position of N`, where N is the number of photos with
    position ≥ 1, plus the reshuffle month;
  - for a debut day: "This is this photo's first appearance as photo of the
    day. It joins the rotation at the next shuffle, expected around …".

**Missed midnights:** if the beat didn't run (worker down), the site keeps
showing the latest pick, and the next run picks for its own date only. Days
are not backfilled.

`potd/tasks.py` and `management/commands/pick_potd.py` call `rotation.pick()`.

### 4.5 Moderation (`potd/moderation.py`)

```python
MAX_PENDING = 3
def submit(user, form, ip) -> PendingPhoto
def approve(pending: PendingPhoto) -> Photo
def reject(pending: PendingPhoto, reason: str = '') -> None
def withdraw(user, pending_id) -> None
def delete_pending_for(user) -> int          # deactivation; no email
```

- **`approve`**, in `transaction.atomic()`:
  - create `Photo` from the pending fields, with `approved_at=now`,
    `rotation_position=None`, `date_added` kept from the submission;
  - **move** the files: copy each to the `Photo` `upload_to` path via the
    storage (open, then save), then delete the pending objects
    (`transaction.on_commit`);
  - delete the `PendingPhoto`;
  - send the approval email on commit, with `projected_run_date(photo)`.

  If S3 fails part-way, the transaction rolls back the rows. A copied object
  left behind is an orphan, not a loss; deletes happen only after commit.
- **`reject`** deletes the files and the row, and emails the member the reason
  or the generic note (skipped if the member is inactive).
- **`withdraw`** checks ownership, deletes the files and the row, and sends no
  email.
- **`delete_pending_for`** is called from `antispam.utils.deactivate_spammer`
  next to its existing `delete_photos(...)` call.

The **files of a deleted row are deleted explicitly** (`photo.delete(save=False)`,
`thumb.delete(save=False)`), because Django doesn't delete files with rows.
Deleting a `Photo` in the admin does the same via `PhotoAdmin.delete_model` /
`delete_queryset`, with versioning as the safety net (R1.5).

**Emails** go through `core.functions.send_mail` with a new
`EmailCategory.POTD_DECISION`, classified `SUBJECT_SAFE`. Subjects never
include the member's title. Bodies are templates under
`sg101/templates/potd/email/`.

### 4.6 Forms (`potd/forms.py`)

- **`PotdImageField`** extends `user_photos.forms.UploadImageField` (which
  carries the HEIC message), with a 20 MB size check and the format and
  pixel checks from `prepare_image`. `ImageRejected` becomes a
  `ValidationError`.
- **`SubmitForm`**: `photo`, `caption` (label "Title"), `description`
  (Markdown, using the site's post box as forum posts do), `rights` (a
  required `BooleanField`). `clean()` enforces `MAX_PENDING`. A race that lets
  a fourth submission through is harmless.
- **`PhotoAdminForm`** for `PhotoAdmin` uses the same field and processing
  when a file is uploaded, and the same rights checkbox.

Processing happens in `clean_photo()`. The prepared bytes are attached to the
form and saved as `ContentFile`s named `<make_key()><ext>`: by
`moderation.submit()` for a submission, and by `PhotoAdmin.save_model()` for an
admin direct add.

**Object naming.** Every new image gets a **random name**:
`core.images.upload.make_key()` (a UUID4 as 22 URL-safe base64 characters,
the generator `user_photos` uses), plus the extension of the processed format
(`.jpg`, `.png` or `.webp`). The thumbnail shares the image's name in a
`thumbs/` subfolder. The fields' `upload_to` supplies the dated folder.

| Case | Image key | Thumbnail key |
|---|---|---|
| Submitted (pending), dated by submission | `potd/pending/2026/12/22/q3Zr8x0VRk2c9JbH1aY4Tw.jpg` | `potd/pending/2026/12/22/thumbs/q3Zr8x0VRk2c9JbH1aY4Tw.jpg` |
| Approved, dated by approval | `potd/2026/12/24/q3Zr8x0VRk2c9JbH1aY4Tw.jpg` | `potd/2026/12/24/thumbs/q3Zr8x0VRk2c9JbH1aY4Tw.jpg` |
| Admin direct add, dated by the add | `potd/2026/12/24/<make_key()>.jpg` | `potd/2026/12/24/thumbs/<make_key()>.jpg` |
| Existing photos | **unchanged**, e.g. `potd/2019/10/27/<name>.jpg`, `potd/1.0/<name>.jpg` and `<name>-t.jpg` | unchanged |

- **Approval keeps the random name.** It copies the objects into the `Photo`
  folder, then deletes the pending ones on commit.
- **Existing keys are kept exactly,** so the S3 migration changes no rows. That
  is why keys keep the `potd/` prefix even though the bucket is dedicated.
- **Why random names:**
  - The bucket policy makes every object public, pending ones included (the
    admin previews them by plain URL). A 128-bit random name makes an
    unapproved photo's URL unguessable.
  - It sidesteps member filenames (spaces, non-ASCII, `IMG_0001.jpg` from two
    members at once).
  - It matches `user_photos`.
- Django's `get_available_name()` collision check (one `HEAD` per save) stays
  as a backstop.
- Excluding `potd/pending/*` from the public policy was considered and not
  chosen: the admin would then need signed URLs to preview pending photos.

### 4.7 Views and URLs (`potd/urls.py`, mounted at `/potd/`)

| URL | View | Notes |
|---|---|---|
| `''` | `view` | today's photo (`rotation.current_photo()`) + rotation line |
| `archive/<int:id>/` | `archive` | unchanged |
| `submit/` | `submit` | `login_required`; GET form + pending list; POST → `moderation.submit`, then redirect with a success message |
| `submit/<int:pk>/withdraw/` | `withdraw` | POST only, `login_required`, owner only |

Inactive users can't log in, which covers R3.1. `view.html` replaces the
`mailto:` paragraph with the submit link, **shown to everyone**, with no
`is_authenticated` branch. For a logged-out visitor, `login_required`
redirects to the login page with `?next=/potd/submit/` and back to the form
afterwards. Hiding a link would not protect the view anyway. The image is `max-width: 100%` and wrapped in a link to
`photo.url`, which opens full size. The Sass changes go through
`npm run build:css`, and the suite runs before committing them: the forums
tests pin selectors and computed colours in `main.min.css`.

### 4.8 Admin (`potd/admin.py`)

- **`PhotoAdmin`**:
  - uses `PhotoAdminForm`; **the TinyMCE `Media` class is removed**, and the
    description is a plain textarea with Markdown help;
  - for a legacy photo (non-blank `legacy_description`), a
    read-only **"Legacy description (HTML)"** field shows the stored HTML as
    text, for reference when rewriting;
  - `list_display`: title, thumbnail, user, `approved_at`, `rotation_position`,
    `potd_count`;
  - keeps the "Regenerate thumbs" action (rebuilt on `prepare_image` from
    `photo.open()`);
  - `delete_model` / `delete_queryset` refuse to delete today's pick (with a
    message) and delete files.
- **`PendingPhotoAdmin`**:
  - `list_display`: thumbnail, title, user, submitted, IP;
  - actions `approve_selected` and `reject_selected`. Reject returns a
    `TemplateResponse` confirmation page with a reason box, and the second POST
    performs the rejection, the same pattern as Django's own delete-selected
    confirmation;
  - the change form shows the full image and **Approve / Reject buttons** via
    a `change_form.html` override and two `get_urls()` views (precedent:
    `gcalendar/admin.py`);
  - `changelist_view` adds `rotation.schedule_summary()` as `extra_context`,
    rendered by `sg101/templates/admin/potd/pendingphoto/change_list.html`.
- **`QueuedPhotoAdmin`**: read-only list of `queue()` with thumbnail, title,
  user, approved, a computed **"Runs on"** column, and a link to the `Photo`.
- **`DailyPickAdmin`**: read-only history (date, photo, position).
- **Dashboard**: `admin_dashboard` gains `new_potd =
  PendingPhoto.objects.count()`, and `core/admin_dashboard.html` gets a
  "POTD" item linking to the pending list.

### 4.9 Notifications to admins

`moderation.submit()` calls `email_admins('New photo of the day submission', …)`
with the member's username and the admin change URL, the same shape as
downloads and links.

## 5. Data models and migrations

### 5.1 Rotation migration (schema + data, one deploy)

1. Add `Photo.approved_at` (nullable at first) and `Photo.rotation_position`,
   and create `DailyPick`.
2. Data:
   - `approved_at = date_added` at local midnight;
   - `rotation_position` = 1 + the photo's index in `Sequence.seq`; photos
     missing from the sequence (there should be none) get 0;
   - `DailyPick(today, Current.potd, position=its rotation_position)`, so the
     next pick continues from today's photo.
3. Make `approved_at` non-null. Drop `Current` and `Sequence`.

Reverse: rebuild `Sequence.seq` from positions ordered ascending, and
`Current` from the latest pick.

### 5.2 Legacy descriptions (data)

- `description` (TinyMCE HTML) is **renamed** to `legacy_description`, and a new
  blank `description` is added. Reversing drops any Markdown written since.
- `date_added` is converted with explicit SQL in `TIME_ZONE`. Django's own
  conversion reads each date as midnight UTC, which is the evening before here.
- No conversion and no sanitising pass: the page keeps serving exactly the
  HTML it serves today.
- Why no converter: measured 2026-12-21, feeding the HTML through the site's
  Markdown breaks links in 28 rows (autolink rewrites `href` values), and
  converting only `<a>` tags gives 45 mismatches (Markdown isn't processed
  inside raw HTML blocks). A full converter would be 80–100 lines, or two new
  dependencies (`markdownify` + BeautifulSoup), for descriptions that are
  rarely if ever edited.

### 5.3 Moderation schema

`PendingPhoto` table; `date_added` → `DateTimeField`; `rights_confirmed`.

### 5.4 Moving existing files to S3

`manage.py potd_copy_to_s3 [--verify]`:

- For every distinct name in `Photo.photo` / `Photo.thumb` (574 + 574 today),
  read it from the local `FileSystemStorage` and write it to the S3 storage
  **under exactly that key** (via `S3Bucket` directly, bypassing
  `get_available_name`). Skip keys that already exist with the same size.
- `--verify` checks with `HeadObject` that every referenced key exists and its
  size matches the local file. It exits non-zero on any miss.
- All 1,150 names are plain ASCII (`[A-Za-z0-9._/-]`, measured 2026-12-21).
  The 7 unreferenced files are not copied.

Cutover order: deploy the storage code with production still on
`FileSystemStorage` → run the copy → run `--verify` → set the `POTD_*` env
vars and switch `STORAGES['potd']` → browser check → after a settling period,
remove `media/potd` from leopard. The nightly backup history keeps the
pre-cutover copies.

```mermaid
erDiagram
    USER ||--o{ PHOTO : "potd_set"
    USER ||--o{ PENDINGPHOTO : "pending_potd_set"
    PHOTO ||--o{ DAILYPICK : "picked on"
    PHOTO ||--o{ COMMENT : "generic FK (unchanged)"
    PHOTO {
        int id PK
        file photo
        file thumb
        string caption
        text description
        text legacy_description
        datetime date_added
        datetime approved_at
        int rotation_position "NULL queued, 0 debuted, 1..N cycle"
        int potd_count
        bool rights_confirmed
    }
    PENDINGPHOTO {
        int id PK
        file photo
        file thumb
        string caption
        text description
        datetime date_added
        bool rights_confirmed
        inet ip_address
    }
    DAILYPICK {
        date date UK
        int photo_id FK "SET NULL"
        int position "NULL on a debut"
    }
```

## 6. Error handling

| Situation | Behaviour |
|---|---|
| Not an image, HEIC, GIF, too small, too many pixels, over 20 MB | form error naming the problem; nothing stored |
| A 4th pending submission | form error: "You already have 3 photos waiting for review" |
| S3 failure during submit | the error propagates as a 500 (as `user_photos`), logged; no row is created, because files are saved before the row inside one atomic block and the row insert is last |
| S3 failure during approve | the transaction rolls back; the admin sees the error; at worst an orphaned copied object |
| Reject/withdraw file delete fails | logged; the row is still deleted (an orphan in S3, noncurrent after 90 days if it was overwritten; an orphan otherwise) |
| `pick()` runs twice for a date | no-op (unique `date`) |
| No photos at all | `pick()` records nothing; the page says there is no photo today |
| Deleting today's pick in the admin | refused with a message |
| Missed midnight | the latest pick keeps showing; no backfill |
| Email send fails | `send_mail` task retries (existing); the moderation action has already committed |
| Production without `POTD_BUCKET` / `POTD_BASE_URL` | refuses to boot (`ImproperlyConfigured`) |

## 7. Testing strategy

- **Every app's tests run under the deprecation gate** (AGENTS.md), with
  `STORAGES['potd']` = `InMemoryStorage` in test settings.
- **`core.storage.S3Storage`**: unit tests against a stubbed `S3Bucket` /
  boto3 client, asserting call arguments: no ACL, CacheControl, ContentType,
  404 handling in `exists`/`delete`, `url()` with no network. Plus an
  **extension of the real-bucket smoke tool** (`tools/image_smoke.py`, or the
  Step 15 S3 smoke tool) that saves, reads, fetches publicly and deletes one
  object in the POTD bucket, run once the bucket exists.
- **`core.images.process`**: real images from the existing fixture builders
  (`core/tests/images/`): each format, EXIF orientations, the min/max/pixel
  limits, the thumbnail width, format preservation. `user_photos` and
  `core.images.upload` tests stay green unchanged.
- **Rotation**: table-driven tests of `pick()`:
  - debut ordering and the FIFO rule;
  - a debut day doesn't reset the cursor;
  - a debuted photo waits for the reshuffle;
  - reshuffle including 0s;
  - idempotency (two calls, one pick);
  - empty queue and empty table;
  - a deleted photo's gap;
  - projections against the picks that later happen (simulate N days and
    compare each projected date).
- **Migrations**: test the rotation data migration on a fixture with a known
  `Sequence` and `Current`: the next pick after migrating is the photo that
  followed `Current`. Test the reverse. Test the legacy-description migration
  (HTML moved to `legacy_description`, source blanked, reversible), and that
  saving a legacy photo without touching its description keeps the HTML,
  while typing Markdown replaces it.
- **Moderation**: approve (row moved, files moved, badge awarded once, email
  with the right date, category `POTD_DECISION`), reject with and without a
  reason, withdraw (owner only), deactivation cleanup (no email), the 3-pending
  limit.
- **Admin**: approve/reject actions, the confirmation page, the change-form
  buttons, the queue's "Runs on" column, the dashboard count, refusing to
  delete today's pick.
- **Views**: submit (a logged-out request redirects to login with `next`;
  the link renders for logged-out visitors; form errors; success), withdraw (POST
  only, owner only), the public rotation line on a rotation day and a debut
  day, the submit link replacing the `mailto:`.
- **Tests elsewhere that create `Current(pk=1, …)`** (`comments`,
  `core/tests/test_real_client_ip.py`) move to `DailyPick`.
  `bio/tests/test_receivers.py` and the `ready()` mutation coverage drop
  `potd.receivers`.
- **Mutation-verify** each new test: a passing test counts only once it has
  been seen to fail against the fault it guards.
- **Browser checks on the running stack**, because `CELERY_TASK_ALWAYS_EAGER`
  hides worker faults: submit from a phone-sized photo, approve, reject (emails
  arrive via the worker), the midnight pick via `manage.py pick_potd`, and
  phone overflow at 320/400 px on the submit and view pages.

## 8. Operational tasks (Brian runs; the code can't)

1. Create the bucket (name without dots, e.g. `sg101-potd`, `us-west-1`):
   - Object Ownership "bucket owner enforced";
   - Block Public Access relaxed only as far as a bucket policy needs;
   - a bucket policy granting public `s3:GetObject` on `arn:aws:s3:::<bucket>/*`.
2. Enable **versioning**, and a lifecycle rule **expiring noncurrent versions
   after 90 days** (plus expired delete markers).
3. IAM: grant the site's key `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject`
   on `<bucket>/*` (`HeadObject` is covered by `GetObject`), and
   `s3:ListBucket` on `<bucket>` itself: without it S3 answers a `HEAD` on a
   missing key with 403, not 404, and `exists()` raises. Either a new key
   (`POTD_ACCESS_KEY`/`POTD_SECRET_KEY`) or the existing one's policy extended.
4. Set the `POTD_*` env vars in leopard's `.env`; deploy with `make
   prod-deploy` (migrations).
5. Run `potd_copy_to_s3`, then `--verify`, during the storage cutover.

## Appendices

### A. Technology choices

| Choice | Pros | Cons |
|---|---|---|
| Own `Storage` over `core.s3` | no new dependency; one S3 path in the repo; reuses code proven against the real bucket; `ImageField` and admin keep working | ~60–100 lines to own and test |
| `django-storages` (rejected) | mature, featureful | no release since 2025-04-01; Django 5.2 only unreleased; two S3 paths |
| Fields on `Photo` + `DailyPick` | no length cap; idempotent pick; history; projections are counts | a migration of existing state |
| CSV `Sequence` / separate sequence table (rejected) | familiar | cap at about 830 ids (CSV); keeps singleton conventions |
| Legacy HTML kept, new descriptions Markdown | no converter; rendering unchanged; no risk | two kinds of row; legacy text edited only by rewriting |
| Processing in the request | immediate errors; testable; matches `user_photos` | holds a worker for about a second (measured 0.12 s locally) |

### B. Research findings

- 575 photos from 227 members. None added since 2020. 71 MB on disk, every
  referenced file present, 7 orphans. Width median 720 px.
- 7,946 comments are attached to POTD photos by generic FK. Archive URLs are
  public. The badge receiver increments on every create. These made a
  `potd2` app costly.
- `Sequence.seq` holds 575 ids in 2,219 of 4,096 characters, so it overflows
  at about 830.
- `insert_photo()` already gave "new photo runs tomorrow", but newest-first and
  on every save.
- The backup covers `media/` only. Site S3 buckets have no backup.
- 403 of 575 descriptions contain HTML, using ten simple tags.
- `django-storages` 1.14.6 depends only on stable Django APIs; its 5.2 gap is
  a classifier, not code.

### C. Alternative approaches considered

- **A new `potd2` app**: rejected (comments, URLs, badges and two apps in
  parallel); see `research/rework-vs-potd2.md`.
- **S3 for new uploads only**: rejected (dual-storage code indefinitely).
- **Keep everything local**: rejected for maintenance, migration and security
  reasons Brian gave.
- **Thumbnail at approval**: rejected; the image is opened at upload anyway.
- **Debuted photos placed at the end of the current cycle**: rejected by Brian;
  they wait for the next reshuffle.
- **Private-message notifications**: rejected (inbox cap of 30, many full).
- **Processing in a Celery task**: rejected (late errors, eager-mode blind
  spot).
- **Converting legacy descriptions to Markdown**: rejected by Brian. Simple
  approaches break links (measured: 28 and 45 rows); a full converter costs
  code or dependencies for text that's rarely edited.
