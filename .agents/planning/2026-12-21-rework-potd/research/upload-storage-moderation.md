# Research: uploads, S3 storage and moderation patterns already in the repo

Measured 2026-12-21 on `main` (9961bcb4).

## Member image upload today: `user_photos` + `core.images.upload`

- `user_photos/forms.py`: `UploadForm` with `UploadImageField`, a Pillow
  `ImageField` that gives a specific error for HEIC (iPhone photos), which
  Pillow can't read. Includes a Redis rate limit (`USER_PHOTOS_RATE_LIMIT`,
  50/day).
- `core/images/upload.py` `process_upload()`: corrects EXIF orientation
  (`orient_image`), shrinks to `USER_PHOTOS_MAX_SIZE` (660×720) with
  `thumbnail()` if either side exceeds it, makes a 120×120 thumbnail, then
  either
  - uploads both to S3 via `core.s3.S3Bucket` under a random key
    (`make_key()`), and stores **absolute URLs** in the row, or
  - with `USER_PHOTOS_LOCAL_UPLOAD`, copies them under
    `MEDIA_ROOT/user_photos/` and stores absolute local URLs.
- `user_photos/storage.py` deletes either kind, telling S3 from local **by URL
  prefix** (`core.s3.bucket_url_prefix`). A queryset can mix both, and the
  module is written to cope.
- Settings: `USER_PHOTOS_BUCKET` (`sg101.user.photos`), `USER_PHOTOS_BASE_URL`
  (`https://s3-us-west-1.amazonaws.com`), `USER_PHOTOS_REGION`, keys from
  `AWS_ACCESS_KEY` / `AWS_SECRET_KEY`. `base.py` refuses to boot if the upload
  host isn't in `USER_IMAGES_SOURCES`. **That check exists because member
  photos get pasted into posts.** POTD images are rendered only by the site's
  own templates, so they don't need that coupling. There's no CSP, so any host
  renders.
- `tools/image_smoke.py` and the Step 15 S3 smoke tool exercise the real
  bucket.

**This is the "support both local and S3" precedent:** it works, but it took a
whole module of path-confinement and prefix-matching code (`storage.py`) to
delete safely from both.

## Storage options for POTD

```mermaid
flowchart LR
    subgraph today
      A[potd.Photo ImageField] --> B[FileSystemStorage<br/>media/potd on leopard]
      B --> C[Apache /media/ alias]
      B --> D[nightly backup.sh<br/>sync to backup bucket]
    end
    subgraph "S3 option"
      E[ImageField with storage=S3 backend] --> F[new bucket e.g. sg101.potd]
      F --> G[public object URL]
      F -. not covered .-> D
    end
```

Things that matter when choosing:

- **Backups cover `media/` only.** `backup/backup.sh` syncs `/media` to the
  backup media bucket. The existing site buckets (`sg101.user.photos`,
  `sg101.forum.photos`) are explicitly *not* backup targets (Step 20 task 06),
  and nothing backs them up. A new POTD bucket would need versioning or its own
  backup story, or the photos would be the one moderated, curated content with
  no copy anywhere else.
- **Scale is tiny.** 71 MB and 575 photos over 14 years, under 1 MB a year at
  the historical rate. Disk on leopard isn't a constraint, so S3's main payoff
  (offloading bytes) is small.
- **`django-storages` isn't installed.** `requirements.txt` has `boto3` only;
  `core.s3.S3Bucket` is a hand-rolled wrapper. A Django `ImageField` on S3
  would need either `django-storages` (a new dependency, but it keeps
  `FileField` semantics such as `.url`, `.delete()` and `upload_to`) or the
  `user_photos` pattern of storing URL strings.
- **IAM:** the current `AWS_ACCESS_KEY` user is presumably scoped to
  `sg101.user.photos`. A new bucket means a policy change, bucket creation
  with public-read or a bucket policy, and env vars in `.env` /
  `.env.example`. These are dashboard or CLI steps that Brian runs.
- **Moving the 71 MB of existing photos to S3** is mechanically easy (copy,
  then rewrite the `photo` / `thumb` names). The cost is in *running* it
  against production and verifying it, not in the code.
- **Keeping everything local** needs nothing new: `FileSystemStorage`, the
  Apache alias and the nightly backup already work.

## Moderation pattern: `*Base` → `Pending*` + live model

`downloads`, `news` and `weblinks` share this shape (AGENTS.md: "extend that;
don't add `is_approved`"):

- `DownloadBase(models.Model)` is abstract and holds the shared fields;
  `PendingDownload(DownloadBase)` and `Download(DownloadBase)` add their own.
- `PendingDownloadAdmin.approve_downloads` is an admin action. For each
  pending row it builds a live row by copying fields, moves the file (it
  renames, and sets `pending.file = None` so deleting the pending row
  doesn't delete the file), saves the live row, and deletes the pending one.
- **Rejection is just the admin's delete.** Whether the file goes with it
  depends on the model: Django doesn't delete `FileField` files on row
  delete, so a reject action that deletes the photo has to do it explicitly.

For POTD the live model is `Photo`, and its `post_save` already does "insert
as tomorrow" and "award the badge". Approval creating a `Photo` therefore gets
both for free, as long as those receivers keep firing on create.

## Upload path constraints

- **Cloudflare buffers POST bodies** (AGENTS.md; a dashboard Configuration
  Rule), so a slow phone upload doesn't hit gunicorn's 30-second sync-worker
  timeout. If the rule is lost, uploads fail as `502`.
- **Turnstile** (`antispam/turnstile.py`) and the narrow decorators in
  `antispam/decorators.py` are the shapes for new member-facing forms.
- **Member text** has to go through `core.markup` and be stored with a
  rendered `html` sibling, not the raw-HTML-`|safe` that `Photo.description`
  uses for admin-authored text.
