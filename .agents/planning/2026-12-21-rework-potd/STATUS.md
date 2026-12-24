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

Branch `potd-markdown`, cut from `main` at `c059bc36`. Not yet deployed; it has
a migration, so it needs `make prod-deploy`.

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
