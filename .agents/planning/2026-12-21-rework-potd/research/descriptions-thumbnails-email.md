# Research: legacy descriptions, thumbnail timing, notification email

Measured 2026-12-21 on the dev database (the same 575 rows as production).

## The 575 existing descriptions are HTML

| Measure | Value |
|---|---|
| Rows with any HTML tag | 403 of 575; 1 empty |
| Tags used (rows containing each) | `p` 273, `br` 117, `a` 55, `span` 44, `div` 22, `em` 5, `strong` 5, `ul` 1, `li` 1, `i` 1 |
| Attributes | `href` 69, `target` 9, `class` 8, `dir` 2, `style` 2, `data-*` a handful (pasted from other sites) |
| Length | median 132 chars, p90 296, max 1,085 |
| Caption length | max 61 (the field allows 128) |

Requirement Q5 makes new descriptions Markdown, rendered into a sibling `html`
field. For the old rows:

- **A. Convert to Markdown.** With only these ten tags, a converter on the
  stdlib `html.parser` is small:
  - `p` → blank-line paragraphs
  - `br` → a newline (the site's Markdown has `nl2br`)
  - `a` → `[text](href)`
  - `em`/`i` → `*…*`, `strong` → `**…**`
  - `ul`/`li` → `- ` items
  - `span`/`div` → unwrap, dropping `class`, `style` and `data-*` attributes

  It can be **verified mechanically**: render each converted row back through
  `core.markup` and compare the visible text and the links with the original's.
  Rows that don't match are listed for hand-fixing. After that, every row has
  one format, and the admin can edit any of them.
- **B. Keep legacy HTML.** Copy each old description into the new `html` field
  as it is and leave the Markdown source empty, or flag the row. That's two
  formats forever. Editing an old row in the admin would have to avoid
  re-rendering from an empty source and wiping the description.

**Recommendation for the design: A**, as a data migration, with the old HTML
kept in the migration's reverse path, and the verification run against a
production snapshot before deploying.

## When to make the thumbnail

The issue suggests "consider creating the thumbnail [at approval]".

- Size validation (Q4: reject under 640 px) means **the image is opened at
  upload anyway**. EXIF rotation and the 1600 px shrink also have to happen
  before anything is stored, so the stored original is already the final
  image.
- The admin needs to **see** pending photos. The full image works for that,
  scaled down in the admin.
- So thumbnailing at approval saves one 120 px JPEG per rejected submission (a
  few KB, deleted on reject anyway). The cost is a second code path: approval
  would have to read the image back from S3.

**Recommendation for the design: make the thumbnail at upload**, in the same
processing pass. Approval then only moves the files and creates the `Photo`.

## Notification email

- Member emails (Q7) go through `core.functions.send_mail` → the `send_mail`
  Celery task (retries, `acks_late`), with an `EmailCategory`.
- **A new category is needed**, e.g. `POTD_DECISION`, classified in exactly
  one of `SUBJECT_SAFE` or `SUBJECT_REDACTED`
  (`test_every_category_is_classified` enforces this). It's `SUBJECT_SAFE` as
  long as the subject doesn't contain the member's title, e.g. "Your photo of
  the day submission was approved".
- Admin notification of new submissions (Q8) uses `email_admins()`, already
  categorised `ADMIN_NOTIFICATION`.
- `CELERY_TASK_ALWAYS_EAGER` in tests hides worker faults (AGENTS.md), so
  approval and rejection need a browser check against the running stack.
- A deactivated member (Q11) is never emailed.
