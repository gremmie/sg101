# Idea honing: Rework photo of the day

Requirements clarification for issue #38, one question at a time.

## Q1. Where should POTD photos be stored?

Options put to Brian (see `research/upload-storage-moderation.md`):

- **A. All local** (`media/potd`, as today). Nothing new; covered by the nightly
  backup; 71 MB over 14 years.
- **B. New uploads to a new S3 bucket, existing photos stay local.** Needs a
  bucket, IAM, env vars, and code that handles both kinds.
- **C. Everything on S3**, existing photos migrated. One storage kind in code,
  plus a one-off production migration; the bucket needs versioning or backup.

**Answer: C — everything on S3.**

- A new bucket dedicated to POTD. New uploads and the existing photos both live
  there; existing photos are copied under **the same keys** the database
  already stores, so no rows change.
- Accessed through **`django-storages`** behind the existing `ImageField`, via
  a named entry in Django's `STORAGES` setting: S3 in production,
  `FileSystemStorage` / `InMemoryStorage` in dev and tests. One code path.
- Image processing (EXIF orientation, size checks, resize, thumbnail, the HEIC
  error) is **reused from `core.images`**, split out of `upload()` so it no
  longer also stores.
- The bucket gets **versioning, with a lifecycle rule expiring noncurrent
  versions after 90 days**, so an accidental delete can be undone; no other
  backup (consistent with `sg101.user.photos`, which has none).
- Pending uploads live in the same bucket under their own prefix; rejection
  deletes the object.

Brian's reasons: uploads stopped in 2020 because each photo had to be prepared
by hand, so automated processing matters more than storage; expected volume is
at most 3–4 photos a month; S3 makes leopard easier to maintain and migrate;
member uploads off the origin feel better for security.

Considered: B (S3 for new uploads only) rejected because it needs dual-storage
code indefinitely. Reusing `core.s3` directly instead of `django-storages`
rejected: it stores absolute URLs under random keys, so the existing photos
would need rewriting, the admin would lose its file widget, and dev and tests
would need a local/S3 switch or boto3 mocks. To confirm in design:
`django-storages`' Django 5.2 support and its public-read configuration.

## Q2. Rework `potd` in place, or build a new `potd2` app?

Options (see `research/rework-vs-potd2.md`):

- **A. Rework in place**: add `PendingPhoto` and a sequence table beside
  `Photo` in the existing app; replace the CSV `Sequence` and the HTML
  description with migrations. Comments, archive URLs, ids and badges are
  untouched.
- **B. New `potd2`**: clean models; then a cutover that moves 575 rows, rewrites
  7,946 comments' content type, preserves or redirects archive URLs, avoids
  re-awarding 575 badges, and removes the old app.

**Answer: A — rework `potd` in place.** New models (`PendingPhoto`, a
sequence table) are added beside `Photo` in the existing app; the CSV
`Sequence` and the HTML description are replaced with migrations. Comments,
archive URLs, ids and badges stay as they are. Fits Q1's same-keys storage
migration, which also leaves the `Photo` table's rows untouched.

## Q3. Who may submit a photo, and how often?

Options suggested: any logged-in member, or only members in good standing
(e.g. an account age or post-count threshold); with a per-member rate limit
(e.g. N pending submissions at a time, or N per week), and whether Turnstile
is needed given every submission is reviewed by an admin.

**Answer:** Any **active member** (logged in, account active). At most **3
pending submissions per member at a time**; no time-based rate limit. **No
Turnstile** to start with — admin review already keeps spam off the site; it
can be added if junk appears.

## Q4. Size and format rules for an upload?

Suggested from the measurements (existing photos: width median 720, p10 550,
min 320; height median 509, max 1208; files median 99 KB):

- Reject below a minimum, e.g. long side < 640 px.
- Resize to fit a maximum box: either 720 px wide (matches every photo since
  ~2007 and the content column) or larger (e.g. 1200 or 1600 long side) for
  high-density screens, displayed scaled down.
- Thumbnail as today: 120 px wide.
- Formats: JPEG, PNG, WebP accepted; GIF?; HEIC rejected with the existing
  message. Upload byte cap before processing, e.g. 20 MB (phone photos run
  3–12 MB).

**Answer:** As suggested:

- Reject if the long side is under **640 px**.
- Shrink to fit **1600 px on the long side**; display scaled to the column
  with CSS.
- Thumbnail **120 px wide**, as today.
- Accept **JPEG, PNG, WebP**. Reject **HEIC** (existing `user_photos` message)
  and **GIF** (resizing loses animation).
- Reject files over **20 MB** before processing.

## Q5. What does the submitter fill in, and in what format?

Today: `caption` (128 chars, shown as the title) and `description` (HTML from
TinyMCE, rendered `|safe`). Suggested for submissions: a required title (128
chars) and an optional description in the site's Markdown (as forum posts),
rendered to a sibling `html` field at save time; admin may edit both before
approving.

**Answer:** As suggested, plus a confirmation:

- **Title**: required, plain text, 128 chars.
- **Description**: optional, site Markdown (as forum posts), rendered to a
  sibling `html` field at save time.
- **Rights confirmation**: a required checkbox confirming the member took the
  photo or has permission to share it.
- The admin may edit title and description before approving.

The existing 575 HTML descriptions (convert to Markdown vs keep as legacy
rendered HTML) are left to the design.

## Q6. How are approved photos scheduled?

Today a newly-saved `Photo` is inserted directly after the current one, so
several added on one day show newest-first, and afterwards each is part of the
shuffled rotation. Suggested: approved photos join a **first-in, first-out
queue of debuts**; each midnight, if the queue is non-empty the oldest
approval becomes the POTD, otherwise the shuffled rotation continues; after
its debut a photo joins the rotation like any other.

**Answer:** **FIFO queue of debuts**, as suggested: each midnight the
earliest-approved, not-yet-shown photo becomes the POTD; with none waiting the
shuffled rotation continues; after its debut a photo joins the rotation. **No
admin date picking.**

## Q7. Should the member be told what happened to their submission?

Options: a private message (the site's `messages` app) on approval, naming the
day it will run, and/or on rejection, optionally with a reason the admin types;
or email; and whether the member can see their own pending submissions on the
site (e.g. on the upload page).

**Answer:** **Email for outcomes, plus a pending list on the site.**

- On **approval**: an email (via the existing `core.tasks.send_mail`
  transactional path) with the date the photo will run.
- On **rejection**: an email with an optional reason the admin types; a
  generic polite note if the reason is left blank.
- The **upload page lists the member's pending submissions**, with a button to
  withdraw one.

Private messages were rejected: the inbox limit is 30 (`MSG_BOX_LIMIT`,
enforced only by the compose form), many members' inboxes are full, and a
site-created message would either bypass the quota or not be delivered.

## Q8. How does the admin learn about and act on submissions?

Options: notification of a new submission (email to the site admins, a count in
the admin, or nothing — check periodically); approve and reject as Django
admin actions on the pending list (bulk) vs buttons on each pending entry's
page; where the rejection reason is typed (a field on the pending entry, or an
intermediate confirmation page).

**Answer:** As suggested:

- **Email the admins on each new submission**, via `core.functions.email_admins`
  (the pattern pending downloads and links use).
- **Approve and Reject** available both as **list actions** on the pending list
  (bulk) and as **buttons on each pending entry's admin page**, where the admin
  sees the full image and can edit title and description first.
- **Reject goes through a confirmation page** with an optional reason box (one
  shared reason when rejecting several), then deletes the photo and pending
  entry and emails the member.

## Q9. Can admins still add a photo directly, bypassing the pending queue?

Today photos are only added through the admin's `Photo` form. Options: keep a
direct add in the admin, going through the same processing (resize, thumbnail)
and joining the same debut queue; or require every photo, including the
admin's own, to go through the member upload form and approval.

**Answer:** **A — keep direct add in the admin.** It goes through the same
processing (EXIF orientation, shrink to 1600 px, thumbnail), is treated as
already approved, joins the same debut queue, and awards the member's badge as
usual. The admin sets the member on the form, as today.

## Q10. Any changes to the public pages beyond the upload screen?

Today: `/potd/` (today's photo + comments), `/potd/archive/<id>/` (a past photo;
no index of past photos), the sidebar block, and a `mailto:` asking for photos.
Candidates: replace the `mailto:` with a "Submit a photo" link; show the larger
image scaled to the column (click to view full size?); a browsable archive
(gallery of thumbnails, paginated); a member's POTDs on their profile. Or keep
scope to upload + moderation and leave the pages as they are.

**Answer:** **1 and 2.**

1. Replace the `mailto:` with a **"Submit a photo" link** to a new page (e.g.
   `/potd/submit/`), for logged-in members: the upload form (photo, title,
   description, rights checkbox) and, below it, the member's pending
   submissions, each with a withdraw button. At 3 pending, the form is
   replaced by a short explanation. Anonymous visitors are told to log in.
2. **Show the larger image scaled to the column**, with a click to view it at
   full size.

3 (browsable archive) and 4 (POTDs on a member's profile) are out of scope, and
no follow-up issues are wanted yet.

## Q11. What happens to a member's pending submissions if their account is deactivated?

`antispam` deactivates spammers and already deletes their `user_photos`.
Suggested: deactivation deletes the member's pending POTD submissions and their
files, without emailing them; approved photos are left alone (as today).

**Answer:** As suggested. Deactivation **deletes the member's pending
submissions and their files**, with no email. **Approved photos are left
alone**, including any still waiting in the debut queue; the admin removes those
by hand if needed.


## Amendments after design research

### Q1 amended: our own `Storage` class, not `django-storages`

Research (`research/django-storages.md`) found `django-storages`' latest
release is 1.14.6 (2025-04-01), with Django 5.2 support only in its unreleased
changelog. Q1's reasons for it were all benefits of Django's `Storage` API, not
of the package. **Decision (Brian, 2026-12-21): a `Storage` subclass of our own
in `core/`, over the existing `core.s3.S3Bucket`**, on the condition — which
holds — that it keeps `ImageField` and the Django admin's file widget working.
Everything else in Q1 stands: new dedicated bucket, same-key migration of the
existing photos, `STORAGES`-selected backend per environment, versioning with a
90-day noncurrent-version expiry.

### Processing runs in the request

Resize, EXIF orientation and thumbnail creation run synchronously in the upload
request, as `user_photos` already does. Measured 2026-12-21 in the dev web
container: a 12 MP, 9.7 MB worst-case JPEG decoded, shrunk to 1600 px,
re-encoded and thumbnailed in 0.12 s. Cloudflare buffers the request body, so a
slow client doesn't count against gunicorn's 30 s. A deferred Celery task was
rejected: it would lose immediate validation errors, and
`CELERY_TASK_ALWAYS_EAGER` hides worker faults in tests. Safeguard: reject
images whose header dimensions exceed a pixel limit (e.g. 50 MP) before
decoding. Pillow's own bomb guard errors only at about 179 MP.

### Q6 amended: after its debut, a photo waits for the next reshuffle

Brian found "debuted photos run again at the end of the current cycle"
surprising. **Decision: after its debut, a photo joins the rotation at the
next reshuffle**, like every other photo; it isn't placed in the remainder of
the current cycle. Reshuffle cost was checked: about 600 rows in one
`bulk_update`, once per cycle (about 19 months). Negligible.

### Schedule visibility

The next reshuffle date, and each queued photo's run date, are computable:
one photo is used per day, so next reshuffle = tomorrow + queued debuts +
photos remaining in the cycle. These are projections: each later approval
pushes the reshuffle back one day. **Decision: show all three in the admin**:

1. a summary line on the pending-photos list (next reshuffle, queue with run
   dates), via `changelist_view` `extra_context` and a `change_list.html`
   override (precedent: `gcalendar`);
2. a **Queue** admin list: a proxy model of `Photo` showing photos waiting
   to debut, with a computed "Runs on" column;
3. a **POTD pending count in the admin dashboard bar**
   (`core/templatetags/custom_admin_tags.py`), beside downloads and links.

**On the public page, both count and date**, e.g. "This photo is #200 of 577
in the current rotation. The next shuffle is expected around January 2028."
The date is shown to the month because it drifts.

### Q5 amended: legacy descriptions stay HTML; no TinyMCE

Measured 2026-12-21: feeding the existing HTML through the site's Markdown
breaks links in 28 rows, and converting only `<a>` tags gives 45 mismatches.
A real converter would be 80–100 lines or two new dependencies. **Decision
(Brian): no converter.** Existing photos get a blank Markdown description,
with their HTML moved unchanged into `description_html`, which is what the
page displays. The rendered HTML is re-made only when the Markdown source
changes, so saving a legacy photo keeps its HTML. The admin shows the legacy
HTML read-only. **TinyMCE is dropped from the POTD admin**; it remains for
`news` and `bulletins`.

### Q10 amended: the submit link is shown to everyone

**Decision (Brian):** the "Submit a photo" link is shown to logged-out visitors
too. The view is `login_required`, so a logged-out click goes to the login page
and returns to the form. Showing it to everyone makes the feature discoverable
and gives visitors a reason to register; hiding a link wouldn't protect the
view in any case.

### Q5 amended again, 2026-12-23: the rendered HTML is not stored

**Decision (Brian):** `description` holds Markdown only and is rendered when the
page is shown. The old HTML moves to `legacy_description`, which is shown when
`description` is blank. This replaces the stored `description_html` and the
re-render-only-when-changed rule above. The reason: a stored copy goes stale
when the rendering rules change. The forums keep theirs, where a page renders
many posts at once.
