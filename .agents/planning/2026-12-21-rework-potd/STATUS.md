# Project Status: Rework photo of the day (#38)

The record of what each step did and measured. The plan and its checklist are
in `implementation/plan.md`; the design is `design/detailed-design.md`. Where
this file and the design disagree, this file is newer.

One claim, one home; a section is about one step, and it gets closed.

## Step 1: Rotation rework

Commit `c059bc36`, **deployed 2026-12-23**. That evening production showed the
same photo as before the deploy, with photo 28 next.

**What changed.** `potd/rotation.py` replaces `potd/tools.py`, and
`potd/receivers.py` is gone. `Photo` gains `approved_at` and
`rotation_position`; `DailyPick` replaces `Current` and `Sequence`. Three
migrations: 0002 adds, 0003 moves the data (reversible), 0004 drops.

**Where it departs from the design:**

- `Photo.approved_at` defaults to now, so the admin sets nothing.
- Today's photo is `DailyPick.objects.current_photo()`, not a function in
  `rotation`, which imports the models and would make a cycle.
- Projected dates count from the first day with no pick, which is today when
  today's pick is late. That removes the "one day early" case in `summary.md`.
- Today's photo is protected by `PhotoAdmin.has_delete_permission()`, not
  `delete_model` / `delete_queryset`. Django asks it for every photo in a bulk
  delete. The refusal reads "your account doesn't have permission to delete",
  which doesn't name the real reason.

**`manage.py pick_potd` no longer moves on to another photo** when today
already has one.

**Measured, 2026-12-23.**

- Production and dev both held 575 ids in the sequence, matching the photos
  exactly, no duplicates, with today's photo at place 130.
- On the dev database the migration put photos 28, 215 and 362 next, the three
  that followed in the old sequence. It went back to 0001 (2,219 characters,
  the same current photo) and forward again to the same result.
- Eight simultaneous picks for one date gave one `DailyPick` and one count.
- The real worker ran `pick_potd` over the broker.
- 30 deliberate defects: 29 caught. The survivor drops the check for an
  existing pick, and the unique date then gives the same answer. One defect was
  caught only after the migration test was tightened to pin positions from 1.

## Step 2: Descriptions, fields and admin cleanup

Commit `9e683ab5`, **deployed 2026-12-23**.

**What changed.** `Photo.description` is Markdown and optional. The HTML it held
is in `legacy_description`. `Photo.description_html` is a property that renders
the Markdown, or returns the legacy HTML when there is none. `date_added` has a
time, `rights_confirmed` is new, and the POTD admin no longer loads TinyMCE.
One migration, 0005.

**The rendered HTML is not stored**, where the design had stored it. The
decision is in `idea-honing.md`; the design and plan are corrected to match.

**`date_added` is converted with explicit SQL.** Django's own conversion runs in
a UTC session and reads each date as midnight UTC: 2015-02-03 came out as
2015-02-02 18:00 in Chicago, so every photo would have shown the day before.

**Markdown descriptions are left-aligned in a block centered under the photo**
(`.potd-description`). Brian found while testing that the page's centering put
list bullets and quote bars at the far left, away from their text. One-line
descriptions look the same as before, and legacy descriptions stay centered. No
sideways scroll at 320 or 400 px.

**Reversing 0005 drops any Markdown written since**; the legacy HTML and the
dates come back exactly.

**Measured on the dev database, 2026-12-23.** After migrating, 0 of 575
descriptions and 0 of 575 dates differed. After reversing, the data was
byte-identical to the original. Rendering takes 1.1 ms for 300 characters and
3.2 ms for 1,100, with no queries. 17 deliberate defects, all caught.

## Step 3: Shared image processing and admin direct add

Commit `c726aaa9`, **deployed 2026-12-24**. No migration.

**What changed.** `core/images/process.py` has `prepare_image()`, used by
`core/images/upload.py` for member photos and by `potd/forms.py` for the admin's
photo form. `Photo.generate_thumb()` is gone. The photo page links the image to
its full-size file.

**Where it departs from the design:**

- `prepare_image()` takes a `quality`. Given one, it always re-encodes, which
  removes the metadata (a phone's GPS position included) and keeps the color
  profile. POTD passes 88. Member photos pass none and behave as before: Pillow's
  default quality, and **a member photo that already fits keeps its metadata,
  GPS included**. That is not fixed here.
- Phones write JPEGs that hold more than one picture, which Pillow calls `MPO`.
  They are accepted and stored as plain JPEGs.
- The rights checkbox is required only when an image is uploaded, new or
  replacement. An old photo can be edited without it.
- `core/tests/images/test_upload.py` was rewritten, not left unchanged: it
  asserted the exact Pillow calls that moved. It still pins the S3 arguments,
  keys, URLs and file permissions, now with real images.
- No Sass change: Foundation already limits images to the column.
- The thumbnail is set in `PhotoAdminForm.save()`, not `PhotoAdmin.save_model()`.

**"Regenerate thumbs" applies none of the rules for new photos**, since one of
the 575 is a GIF. A photo it can't read is reported and skipped.

**Measured, 2026-12-24.** A 12 MP rotated multi-picture JPEG added through the
admin in a browser took 0.25 s and was stored upright at 1200 x 1600 with a
120 x 160 thumbnail. No sideways scroll at 320 or 400 px. 37 deliberate defects:
36 caught, and the survivor (POTD passing no `quality`) is now caught by a test
added for it.

**Memory.** A rotated 50 MP JPEG took a process peak of about 400 MB here.
Step 7 has what was done about it.

## Step 4: Our own S3 storage class

Commit `4cd9bebb`, **deployed 2026-12-29**. Migration `0006_photo_storage` runs no
SQL.

**What changed.** `core.storage.S3Storage`, over new `S3Bucket` calls (`get`,
`head`, `delete_key`, no ACL, `Cache-Control`). The POTD image fields take
`STORAGES['potd']`: local disk in dev and production, memory in the suite.
`POTD_S3_STORAGE` in `base.py` describes the bucket; nothing uses it yet but
`tools/image_smoke.py --potd-s3`, which touches no database.

**Where it departs from the design** (Brian agreed, 2026-12-29):

- **Dev never uses the bucket**, whatever `.env` says. Its database has
  production's keys, so regenerating a thumbnail would delete production's.
- "Regenerate thumbs" gives the thumbnail a new random name, and stores it
  before deleting the old one. Files are cached for a year as `immutable`, so
  one replaced under its old name would go on showing.
- No fallback to the user photos' key: the bucket has its own.
- The check for missing settings is in `S3Storage`, not `production.py`.
- **Deleting a photo in the admin now deletes its two files**, after the
  commit. The design asked for it (§4.5) but no step had it. A file that another
  row uses is kept: two of the 576 rows share `potd/1.0/hearteaters.jpg` and its
  thumbnail, which "Regenerate thumbs" respects too. A file that can't be
  deleted is logged and left. Deleting a *user* still leaves the files of their
  photos, because that cascade doesn't pass through the photo admin.

**Two traps, both tested.** `put_object` uploads from the file's current
position, so a file already read to its end would be stored empty; `_save()`
rewinds. Django can't reopen a closed file that isn't on disk, so `S3File`
fetches it again.

**The client is built on first use**: it took 13 MB, and a process that only
links to images doesn't need one.

**Measured against the real bucket, 2026-12-29:** 5 of 5. A missing key is a
404, so the `s3:ListBucket` grant works; an upload with no ACL is publicly
readable, with the right type and `Cache-Control`; it reads back twice; once
deleted, the public URL answers 403. 29 deliberate defects, all caught, one only
after its test was tightened.

## Step 5: S3 cutover

Commits `aa39c022` and `5d906287`, **deployed 2026-12-31**, and the site has
served these images from the bucket since. No migration.

**What changed.** `manage.py potd_copy_to_s3 [--verify]` copies every file the
database names from disk to the bucket. `POTD_USE_S3`, read only by
`production.py`, moves the site to the bucket.

**Where it departs from the design** (Brian agreed, 2026-12-30):

- **The switch is a variable of its own**, not the presence of `POTD_BUCKET`.
  The copy needs the bucket's settings, and has to run before the site moves.
- The copy runs only with the production settings, for the same reason that dev
  never uses the bucket.
- A file that is in the bucket but not on disk is counted, not an error: one
  added after the switch is like that. So both modes can be run again later.

**The runbook, on leopard:**

1. Put the `POTD_*` bucket values in `.env`, without `POTD_USE_S3`.
2. `git pull`, then `make prod-up`.
3. `make prod-manage cmd="potd_copy_to_s3"`, then
   `make prod-manage cmd="potd_copy_to_s3 --verify"`.
4. Set `POTD_USE_S3=True` in `.env`, `make prod-up`, and `--verify` again. If a
   photo was added since the copy, run the copy again first.
5. In a browser: `/potd/`, an archive page and the sidebar load their images from
   the bucket, and a photo added in the admin lands there.

`make prod-up`, not a restart, because a container keeps the `.env` it was
created with. To go back, unset `POTD_USE_S3` and `make prod-up`; the files of a
photo added since the switch are only in the bucket.

**Before `media/potd` is removed from leopard:** 13 forum posts from 2011-2013
show images straight from `/media/potd/` (counted in the dev database). They need
a redirect to the bucket in Apache, or they break. Issue #72 tracks both.

**Measured, 2026-12-30.** The dev database names 1,150 files. The real client,
against a local HTTP server, sent a 3 MB file from disk whole, with its type and
`Cache-Control` and no ACL. 19 deliberate defects, all caught, one only after its
test was tightened.

**Measured on leopard, 2026-12-31.** The copy took 1 min 1 s and `--verify` 21 s.
It reported 0 failed both before and after the switch. Brian checked in a browser
that the sidebar and today's photo come from the bucket, and so did a photo added
in the admin and then deleted. An archive page (photo 28) links to the bucket
too, and its image loads.

## Step 6: Pending photos with approve and reject

Commit `fcc1514a`, **deployed 2026-12-31**. One migration, 0007, which adds the
`PendingPhoto` table and runs no SQL on `Photo`.

**What changed.** `PendingPhoto` holds a photo that is waiting for a decision,
with its files under `potd/pending/`. `potd/moderation.py` approves or rejects
it and emails the member, as category `potd_decision`. The admin has a list of
pending photos with both actions, both as buttons on each photo's page, and a
page that asks for a reason before rejecting. Until Step 7, only an admin can
create a pending photo.

**Where it departs from the design** (Brian agreed, 2026-12-31):

- **The buttons on a photo's page save the form first.** Separate approve and
  reject URLs would have dropped a title that had just been corrected. There is
  one extra URL, `reject/?ids=…`, which both routes to a rejection use.
- `Photo.date_added` is a default now, not set in `save()`, so an approved photo
  keeps the date it was submitted.
- Approving several takes the oldest submission first, however the list is
  sorted. One that fails is reported, and the rest go on.
- An inactive member gets no email about an approval either.
- **Deleting a pending photo, rather than rejecting it, emails nobody.** Its
  files go too.
- `PhotoBase` holds only the fields that are the same in both models. The images
  and the user differ, in folder and in reverse name.

**Two clicks can't approve a photo twice.** `moderation` locks the row, and so
does the admin before it saves the form: saving a copy read before the first
click had committed would have put the row back.

**An email that can't be queued doesn't undo the decision.** It is logged. The
callback must be a function and not a `partial`, because Django's log message
reads its name, and would raise an error of its own.

**An approval that fails while copying can leave a copied file behind**, which
nothing refers to. The photo stays pending.

**Measured on the dev stack, 2026-12-31.** In a browser, a photo with quotes and
`&` in its corrected title was approved, and the real worker sent the email with
the title intact and the right date. Four simultaneous approvals of another gave
one photo, one email and one badge. Two were rejected together with a reason, and
no pending file was left. A trial `pick` for the next day chose the first one
approved. 34 deliberate defects, all caught.

**Measured on leopard, 2026-12-31.** One photo was rejected and another approved,
the first of each against the real bucket. `email.log` has both emails as
`potd_decision`, `outcome=sent`, with their subjects readable. Brian checked that
the approved photo's image loads from the bucket, and that the admin gave its
date as 2027-01-01. Not checked: that the rejected photo's files are gone from
the bucket.

## Step 7: Member submissions

Commit `19658cfb`, **deployed 2027-01-01**. No migration.

**What changed.** `/potd/submit/` takes a photo from a member and lists the ones
they have waiting, each with a Withdraw button. The photo page links to it in
place of the `mailto:`. The admins are emailed about each submission, and the
admin dashboard counts them. Deactivating a spammer deletes their waiting photos.

**Where it departs from the design** (Brian agreed, 2026-12-31):

- **Only a JPEG may be up to 50 MP; a PNG or WebP may be 25.** Pillow can decode
  a JPEG at a reduced size, and `prepare_image()` now asks it to, which forum
  photos get too. It can't for the others.
- Withdrawing a photo that isn't there, or isn't theirs, says it is no longer
  waiting, where the design had a 404. A second click would have shown that.
- Images in a description must come from the allowed hosts over https, as in news
  and downloads.
- The link also shows when there is no photo of the day.
- The limit of 3 is checked in the view and not the form, so a fourth photo is
  refused before it is processed.

**Peak memory of one upload, rotated, measured 2026-12-31** (the process, which
starts at about 20 MB):

| Image | Before | After |
|---|---|---|
| JPEG, 50 MP | 405 MB | 119 MB |
| JPEG, 12 MP | 116 MB | 116 MB |
| PNG, 25 MP | 213 MB | 214 MB |
| WebP, 50 MP | 797 MB | refused |
| WebP, 25 MP | not measured | 407 MB |

**Measured on the dev stack, 2026-12-31.** In a browser, a 12 MP sideways photo
took 0.3 s to submit. The limit, withdrawing, the dashboard count and an approval
all worked, and the real worker sent the admins' and the member's emails. No
sideways scroll at 320 or 400 px. 34 deliberate defects, all caught, two (the PNG
and WebP limits) only after a test was added.

**Found on the way:** `test_year_range` failed from 6 pm to midnight on New
Year's Eve, because it expected the UTC year. The page was right. The test now
pins that moment.

**Checked in production, 2027-01-01.** Brian submitted a photo: its thumbnail
loaded from the bucket, the admin email's link opened it, and the dashboard
counted it. Withdrawing it made the count go away.

## Step 8: Schedule visibility

Commit `d367fd4c`, **deployed 2027-01-01**. It was the last step of the plan. One
migration, 0008, which registers the `QueuedPhoto` proxy and runs no SQL on
`Photo`.

**What changed.** The pending list in the admin opens with the date of the next
shuffle and each waiting photo's run date. A new read-only list, "Queued photos",
shows the waiting photos in the order they debut, with a "Runs on" column.
`/potd/` says where the photo falls in the rotation, or that it is a debut, and
the month of the next shuffle.

**Where it departs from the design** (Brian agreed, 2027-01-01):

- **The number on the page is counted, not the stored position.** Positions keep
  their gaps when a photo is deleted, so the design's version could have said
  "#575 of 574". Deleting an earlier photo can make a number repeat for a day.
- **Archive pages don't have the line.** It would say when an old photo is due
  again, and the debut wording would be wrong there after the day itself.
- `rotation_status()` takes no photo, since it only ever describes the latest
  pick.

**Measured on the dev stack, 2027-01-01.** With three photos waiting, the dates
shown were those of a trial `pick` for each of the next three days, which was
rolled back. In a browser, `/potd/` showed the debut wording for that day's photo
and "#137 of 575" for the day before's. No sideways scroll at 320 or 400 px. 26
deliberate defects, all caught, one (the Queue's sort links) only after its test
was corrected.

**Checked in production, 2027-01-01.** `/potd/` shows the debut wording for the
day's photo, with the next shuffle around March 2028. The two admin pages were
not checked for this record.
