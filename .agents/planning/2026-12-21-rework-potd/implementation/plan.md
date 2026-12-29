# Implementation plan: Rework photo of the day (#38)

The design is `../design/detailed-design.md`. Section references (§) point
there.

## Checklist

- [x] Step 1: Rotation rework
- [x] Step 2: Descriptions, fields and admin cleanup
- [x] Step 3: Shared image processing and admin direct add
- [x] Prerequisite for Step 4: Brian creates the POTD bucket (design §8)
- [x] Step 4: Our own S3 storage class
- [ ] Step 5: S3 cutover
- [ ] Step 6: Pending photos with approve and reject
- [ ] Step 7: Member submissions
- [ ] Step 8: Schedule visibility

## How every step is done

- A branch off `main`, named for the step. Pushed; CI green
  (`conclusion=success`) before `main` is fast-forwarded. Brian deploys.
- Tests are written with the code (TDD), and each new test is first seen to
  fail against the fault it guards.
- The full suite passes under the deprecation gate (AGENTS.md § Running
  things) before the step is called done. One test run at a time.
- Anything touching Celery or email is also checked in a browser against the
  running stack, because `CELERY_TASK_ALWAYS_EAGER` hides worker faults.
- Template or Sass changes: `npm run build:css` in `sg101/`, commit the built
  CSS, run the suite (the forums tests pin `main.min.css`), check phone
  overflow at 320/400 px.
- Comments describe the code, not this plan's step numbers.

**Sequencing note.** The design's order (submit form before approval) was
reversed for Steps 6 and 7. Approval ships first, exercised through pending
entries the admin creates, so that `main` is never deployed with a submit page
whose submissions can't be approved.

---

## Step 1: Rotation rework

**Objective.** Replace `Sequence` (the CSV) and `Current` (the singleton) with
`Photo.approved_at`, `Photo.rotation_position` and `DailyPick`, and make the
midnight pick idempotent, with FIFO debuts that join the rotation at the next
reshuffle (§4.3, §4.4, §5.1).

**Guidance.**
- Add the fields and `DailyPick(date unique, photo SET_NULL, position)`.
- Add `potd/rotation.py`: `pick`, `todays_pick`, `current_photo`, `queue`,
  `cursor`, `remaining_in_cycle`, `projected_run_date`,
  `next_reshuffle_date`. `rotation_status` waits for Step 8.
- Migration: positions from `Sequence.seq`, `approved_at` from `date_added`,
  a `DailyPick` for today from `Current`; reversible. Then drop `Current`,
  `Sequence`, `potd/receivers.py` and `PotdConfig.ready()`'s import.
- `PhotoAdmin.save_model` sets `approved_at` on add, so admin-added photos join
  the debut queue. `delete_model` / `delete_queryset` refuse to delete today's
  pick.
- The view, template tag, `can_comment_on`, beat task and `pick_potd` command
  use `rotation`. A read-only `DailyPickAdmin` replaces the `Current` and
  `Sequence` admins.

**Tests.**
- Table-driven `pick()` tests:
  - FIFO debuts, and a debut day not resetting the cursor;
  - a debuted photo waiting for the reshuffle;
  - reshuffle including position-0 photos;
  - idempotency, including the unique-date race;
  - empty queue, empty table, and gaps from deletes.
- Projections checked by simulating N days.
- The migration on a fixture with a known `Sequence` and `Current`: the first
  pick afterwards is the photo that followed `Current`. The reverse migration.
- Update `comments`, `core/tests/test_real_client_ip.py`, the
  `bio/tests/test_receivers.py` table and the `ready()` coverage, which used
  `Current(pk=1)` or `potd.receivers`.

**Integration.** Every consumer of `Current` moves to `rotation`. The badge
receiver is untouched.

**Demo.** On dev data, `manage.py pick_potd` advances from today's photo to
the one that followed it in the old sequence, and a second run the same day
changes nothing. A photo added in the admin becomes the next day's pick, then
waits for the reshuffle.

---

## Step 2: Descriptions, fields and admin cleanup

**Objective.** New descriptions become Markdown, rendered when
shown. Legacy HTML is kept as it is. TinyMCE goes from the POTD
admin (§4.3, §4.8, §5.2, R5.5, R5.6).

**Guidance.**
- Rename `description` to `legacy_description` and add a blank `description` for
  Markdown; reversible.
- `Photo.description_html` is a property: the Markdown rendered on each use, or
  the legacy HTML when there is none. `view.html` uses it.
- `date_added` → `DateTimeField`. Add `rights_confirmed` (default `False`).
- `PhotoAdmin`: remove the TinyMCE `Media`, add Markdown help text and a
  read-only "Legacy description (HTML)" field shown only for legacy rows.

**Tests.**
- The migration moves and blanks, and reverses.
- Saving a legacy photo with only the title changed keeps its HTML.
- Typing Markdown replaces the HTML; a new photo renders on add.
- The admin page has no TinyMCE script, and the legacy field appears only when
  relevant.
- The view renders `description_html` (sanitised for Markdown rows).

**Integration.** Builds on Step 1's `PhotoAdmin`. No change to how the page
looks for existing photos.

**Demo.** In the admin, edit an old photo's title: its description is
unchanged on `/potd/archive/<id>/`. Add a Markdown description to another and
see it rendered.

---

## Step 3: Shared image processing and admin direct add

**Objective.** One storage-independent image pipeline used by `user_photos` and
POTD. Admin-added photos get it, and the page shows the larger images properly
(§4.2, §4.6, R4, R9.1, R10.2).

**Guidance.**
- `core/images/process.py`: `prepare_image()` and `ImageRejected`, with the
  order in §4.2.
- `core.images.upload.upload()` / `_process_local_upload()` keep their
  signatures and call it for processing.
- `potd/forms.py`: `PotdImageField` (extends `UploadImageField`, adds the 20
  MB check and POTD limits) and `PhotoAdminForm`, which processes an uploaded
  file and has a required rights checkbox (sets `rights_confirmed`). The
  processed files are saved under `make_key()` names (design §4.6, "Object
  naming").
- Rebuild the "Regenerate thumbs" action on `prepare_image` reading
  `photo.open()`. Remove `Photo.generate_thumb()` and `scale_image()`, and
  update `tools/image_smoke.py` and `core/tests/images/test_real_images.py`.
- `view.html`: the image is `max-width: 100%` and wrapped in a link to
  `photo.url`. Sass and CSS rebuild.

**Tests.**
- `prepare_image` with real images:
  - each accepted format, HEIC and GIF rejected;
  - the EXIF orientations, the 640 px minimum checked after orientation;
  - the 50 MP limit refused before decoding;
  - the 1600 px fit, a 120 px wide thumbnail, format preserved.
- `user_photos` and `core.images.upload` tests unchanged and green.
- Admin add: the stored image is resized, the thumbnail exists,
  `approved_at` is set and the photo is queued. The rights checkbox is
  required.
- View: the image link targets the full-size URL. Phone overflow check.

**Integration.** `PhotoAdmin` from Steps 1–2 gains the form. Step 1's queue
schedules the photo.

**Demo.** Add a 12 MP phone photo in the admin: it's stored at 1600 px with a
120 px thumbnail, scales to the column on a phone and opens full size on
click, and `pick_potd` the next day shows it.

---

## Prerequisite for Step 4: the POTD bucket (Brian)

Done before Step 4 can finish; an empty bucket changes nothing on the site.
Design §8:

1. Create the bucket: a name without dots (e.g. `sg101-potd`), `us-west-1`,
   Object Ownership "bucket owner enforced", Block Public Access relaxed only
   as far as a bucket policy needs.
2. Add a bucket policy granting public `s3:GetObject` on `<bucket>/*`.
3. Enable versioning, with a lifecycle rule expiring noncurrent versions
   after 90 days (and expired delete markers).
4. IAM: `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject` on `<bucket>/*` for
   the site's key (a new key, or the existing one's policy extended), plus
   `s3:ListBucket` on `<bucket>` itself. Without it S3 answers a `HEAD` on a
   missing key with 403, not 404, and `exists()` raises on every save.
5. Put the `POTD_*` values in the Mac's `.env` for the smoke test. **Not yet in
   leopard's**; that's Step 5.

## Step 4: Our own S3 storage class

**Objective.** `core.storage.S3Storage`, a Django `Storage` over
`core.s3.S3Bucket`, selected by `STORAGES["potd"]`, with production still on
local disk (§4.1).

**Guidance.**
- `S3Bucket` gains: an option to send no ACL; single-object get, head and
  delete; `CacheControl`.
- `S3Storage` implements `_open`, `_save`, `delete`, `exists`, `size`, `url`;
  `@deconstructible`; options from settings.
- Add the `POTD_*` settings and `.env.example` entries. `STORAGES["potd"]`:
  `FileSystemStorage` in base, dev and production for now; `InMemoryStorage`
  in the test settings. Production's boot check for `POTD_BUCKET` /
  `POTD_BASE_URL` activates only when the backend is `S3Storage`.
- The `potd_storage` callable on `Photo.photo` / `.thumb` (migration). Paths
  are unchanged.
- Extend the real-bucket smoke tool with a POTD mode.

**Tests.**
- `S3Storage` against a stubbed client, asserting arguments: no ACL;
  `CacheControl` and `ContentType` sent; 404 → `exists()` False and
  `delete()` silent; other errors raise; `url()` makes no network call and
  quotes keys; `_open` round-trips bytes.
- `S3Bucket`'s existing behaviour for `sg101.user.photos` (ACL sent) is
  unchanged.
- Settings: production boot refuses `S3Storage` with no bucket.
- The whole POTD suite runs on `InMemoryStorage`.

**Integration.** The fields from Steps 1–3 now resolve storage through
`STORAGES`. Behaviour is identical on local disk.

**Demo.** Against the real POTD bucket (the prerequisite), the smoke tool
saves an object with no ACL, reads it back, fetches it publicly without
signing, and deletes it. That proves the public-read policy and the no-ACL
upload together. Dev with no bucket in `.env` still works on local disk.

**Done when** the unit tests pass under the gate **and** the smoke tool passes
against the real bucket.

---

## Step 5: S3 cutover

**Objective.** All POTD images are served from the new bucket, under their
existing keys (§5.4, §8, R1.4, R1.5).

**Guidance.**
- `manage.py potd_copy_to_s3 [--verify]`: copy every referenced name under
  exactly its key (via `S3Bucket`, bypassing `get_available_name`), skip
  objects already present at the same size; `--verify` HEADs every key,
  compares sizes and exits non-zero on any miss.
- `production.py` switches `STORAGES["potd"]` to `POTD_S3_STORAGE` when `POTD_BUCKET`
  is set. The bucket already exists (Step 4's prerequisite). Brian's runbook,
  done in this order:
  1. Deploy this step with leopard's `.env` not yet set.
  2. Run the copy, then `--verify`.
  3. Set the `POTD_*` vars in leopard's `.env` and restart.
  4. Browser check.
- Remove `media/potd` from leopard after a settling period. That's a separate
  check-in.

**Tests.**
- The copy command against `InMemoryStorage` / a stubbed bucket: exact keys,
  skip-if-same-size, and `--verify` failing on a missing or short object.
- A settings test that production selects `S3Storage` when configured.

**Integration.** Uses Step 4's storage, the bucket proven by Step 4's smoke
test, and the smoke tool. No row changes.

**Demo.**
- `--verify` reports all 1,148 referenced keys present.
- `/potd/`, an archive page and the sidebar load their images from the bucket
  host (checked in the browser's network panel).
- A new admin add lands in the bucket.

---

## Step 6: Pending photos with approve and reject

**Objective.** The moderation model and the admin workflow, with member emails,
exercised through pending entries created in the admin (§4.3, §4.5, §4.8, R2.8,
R7.1, R7.2).

**Guidance.**
- Factor `PhotoBase` (abstract) out of `Photo`. Add `PendingPhoto(PhotoBase)`
  with `ip_address` and its own `potd/pending/…` `upload_to`; migration.
- `potd/moderation.py`: `approve` (atomic; copy files to the `Photo` path,
  deleting pending objects on commit; email on commit with
  `projected_run_date`), `reject` (delete files and row, email with the reason
  or the generic note, none if inactive).
- Explicit file deletion on `Photo` delete in the admin.
- `PendingPhotoAdmin`:
  - list actions approve and reject;
  - reject confirmation page with a reason box;
  - change-form Approve / Reject buttons (`change_form.html` override plus
    `get_urls`, after `gcalendar`);
  - admin add of a pending entry uses `PhotoAdminForm`'s processing.
- `EmailCategory.POTD_DECISION` in `SUBJECT_SAFE`; email templates under
  `sg101/templates/potd/email/`. Subjects carry no member text.

**Tests.**
- Approve:
  - creates the `Photo` queued with `approved_at`, moves both files and
    deletes the pending ones;
  - awards the badge exactly once;
  - sends one email with the right date and category;
  - an S3 failure mid-approve rolls back and leaves the pending entry.
- Reject, with and without a reason: files gone, row gone, email body right;
  no email to an inactive member.
- Admin: actions, the confirmation page round trip, the change-form buttons.
- `test_every_category_is_classified` passes.

**Integration.** Approved photos enter Step 1's queue. Processing from Step 3,
storage from Steps 4–5.

**Demo.**
- An admin creates a pending entry and approves it: the member gets an email
  naming tomorrow, the photo is in the queue, and `pick_potd` shows it.
- Another is rejected with a reason: the email arrives (via the worker, in the
  browser check), and the S3 objects are gone.

---

## Step 7: Member submissions

**Objective.** Members submit from the site (§4.6, §4.7, §4.9, R3, R5, R7.4,
R8.1, R10.1, R11.1, R12.3).

**Guidance.**
- `SubmitForm`: `PotdImageField`, title, Markdown description (post box),
  required rights checkbox; `clean()` enforces 3 pending.
- `moderation.submit` saves the processed bytes under `make_key()` names,
  records `get_ip`, and calls `email_admins`. `moderation.withdraw`.
- Views `submit` (`login_required`; form and the member's pending list; at 3,
  an explanation replaces the form) and `withdraw` (POST, owner only). URLs.
- `view.html`: the `mailto:` paragraph becomes the "Submit a photo" link,
  shown to everyone.
- `admin_dashboard`: a POTD pending count and link.
- `antispam.utils.deactivate_spammer` calls `moderation.delete_pending_for`.

**Tests.**
- Submit:
  - a logged-out request redirects to login with `next`;
  - each image rejection shows its message;
  - success stores a processed pending entry and emails the admins;
  - the fourth submission is refused.
- Withdraw: POST only; another member's pk gives 404; files deleted.
- The link renders for logged-out visitors. The dashboard count appears.
- Deactivation removes pending entries and files and sends no email, while
  approved photos stay.

**Integration.** Feeds Step 6's pending list and workflow, end to end.

**Demo.**
- On the running stack, a member uploads a phone photo from `/potd/` → Submit
  a photo, sees it listed as pending, and withdraws another.
- The admin sees "POTD: 1" in the dashboard and the admin email, approves it,
  and the member's run-date email arrives.
- Phone overflow is checked on the submit page.

---

## Step 8: Schedule visibility

**Objective.** The projections become visible: the admin summary, the Queue
list and the public rotation line (§4.4 `rotation_status`, §4.8, R12.1, R12.2,
R12.4).

**Guidance.**
- `rotation.schedule_summary()` and `rotation.rotation_status()`.
- `PendingPhotoAdmin.changelist_view` `extra_context`, plus
  `admin/potd/pendingphoto/change_list.html`.
- `QueuedPhoto` proxy and a read-only `QueuedPhotoAdmin` with a "Runs on"
  column.
- `view.html` line:
  - on a rotation day: "This photo is #k of N in the current rotation. The
    next shuffle is expected around Month YYYY.";
  - on a debut day: the first-appearance wording.

**Tests.**
- `rotation_status` on rotation and debut days.
- The summary and "Runs on" column agree with a simulation of the next picks.
- The month formatting.
- The view renders each wording. The proxy admin lists only queued photos, in
  order.

**Integration.** Reads Step 1's rotation and Step 6/7's queue. Displays only,
with no state changes.

**Demo.** With two photos queued, the pending list's summary and the Queue's
"Runs on" dates match what `pick_potd` produces on the following days. The
public page shows "#k of N … around Month YYYY", and the debut wording on a
debut day.
