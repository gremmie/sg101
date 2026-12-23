# Project Status: Rework photo of the day (#38)

The record of what each step did and measured. The plan and its checklist are
in `implementation/plan.md`; the design is `design/detailed-design.md`. Where
this file and the design disagree, this file is newer.

One claim, one home; a section is about one step, and it gets closed.

## Step 1: Rotation rework

Branch `potd-rotation`, cut from `main` at `075eb3e9`. Not yet deployed; it has
migrations, so it needs `make prod-deploy`.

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
