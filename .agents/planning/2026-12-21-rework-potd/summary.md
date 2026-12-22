# Summary: Rework photo of the day (#38)

Prompt-Driven Development, 2026-12-21 to 12-22, with Brian.

## Artifacts

- `rough-idea.md`: issue #38's text
- `idea-honing.md`: requirements Q1–Q11 and their amendments (our own storage
  class; processing in the request; the debut rule; schedule visibility;
  legacy descriptions; the submit link)
- `research/`
  - `existing-potd.md`: the app, its data (575 photos, 71 MB, none added since
    2020) and everything that depends on it
  - `upload-storage-moderation.md`: `user_photos` and `core.s3`, storage
    options, the `Pending*` pattern
  - `rework-vs-potd2.md`: why rework in place
  - `django-storages.md`: release status, configuration, and the own-`Storage`
    alternative
  - `rotation-and-queue.md`: replacing `Sequence` / `Current`
  - `descriptions-thumbnails-email.md`: legacy HTML, thumbnail timing,
    notification email
- `design/detailed-design.md`: the standalone design
- `implementation/plan.md`: eight steps with a checklist

## The design in brief

- Any active member submits a photo (at most 3 pending) with a title, a
  Markdown description and a rights confirmation. It's validated, oriented,
  shrunk to 1600 px and thumbnailed in the request.
- Admins approve or reject in the Django admin, from the list or each entry's
  page; rejection asks for an optional reason. Members get an email either
  way. Admins are emailed about, and see a dashboard count of, new
  submissions.
- Approved photos debut first-in, first-out, then join the shuffled rotation
  at the next reshuffle. `Photo.approved_at`, `Photo.rotation_position` and a
  per-day `DailyPick` replace the CSV `Sequence` and the `Current` singleton.
  The pick is idempotent, and run dates and the next reshuffle are
  projectable.
- All images move to a new S3 bucket (versioned, with a 90-day noncurrent
  expiry) through our own Django `Storage` over `core.s3`. `ImageField` and the
  admin keep working, and existing files keep their keys.
- Legacy descriptions stay HTML; new ones are Markdown; TinyMCE leaves the POTD
  admin.
- The public page links to the submit form for everyone, scales the larger
  image with click-to-enlarge, and shows "#k of N in the current rotation …
  next shuffle around Month YYYY". The admin shows the queue with run dates.

## Implementation approach

1. rotation
2. descriptions
3. image processing and admin add
4. storage class
5. S3 cutover
6. approve and reject
7. member submissions
8. schedule displays

Each step is its own branch and deploy. Steps 6 and 7 are reversed from the
design's narrative order, so a submit page never ships without approval.

## Next steps

1. Optionally turn steps into code tasks (`/agent-sops:code-task-generator`),
   then implement each with `/agent-sops:code-assist`, starting with Step 1.
2. **Before Step 4 can finish**, Brian creates the bucket, its policy,
   versioning with the lifecycle rule and IAM (design §8, and the plan's
   "Prerequisite for Step 4"). Step 4's smoke test against the real bucket is
   what proves the public-read policy and no-ACL uploads before any photo
   moves. Leopard's env vars wait for Step 5.
3. Commit the planning directory when ready (it's uncommitted).

## Areas that may need refinement

- `S3Bucket`'s no-ACL option and the bucket's public-read policy are proven
  only against the real bucket, which is why the bucket is a prerequisite for
  Step 4.
- The approval email's run date assumes the midnight pick for today has
  already run. Approving between midnight and the pick, in the brief window
  after a worker outage, makes it one day early.
- Clearing a legacy description isn't possible by blanking it (an accepted
  edge).
- The 7 unreferenced files in `media/potd` aren't copied, so they go when
  `media/potd` is removed, except from backup history.
