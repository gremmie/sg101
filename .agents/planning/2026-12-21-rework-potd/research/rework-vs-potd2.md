# Research: rework `potd` in place, or build `potd2`

Brian raised building a new app from scratch and migrating the data to it
afterwards. These are the costs as the measurements stand on 2026-12-21. This
is research, not a decision.

## What a separate app would have to carry over

| Item | Size | Difficulty |
|---|---|---|
| Photo rows | 575 | trivial copy |
| Files | 71 MB, two path layouts | copy or reference in place |
| **Comments** | **7,946** generic-FK rows on `potd.photo` | must rewrite `content_type` and `object_id` on each one, in the same migration as the copy, or the comment threads vanish from every archived photo |
| `/potd/archive/<id>/` URLs | 575 public URLs, likely linked from forum posts | keep the ids, or add redirects from old ids |
| Badges | POTD pin counts | `bio.receivers.on_photo_save` increments on *every create*, so a copy that creates 575 rows through the ORM with receivers connected **adds 575 pins**. It needs `bulk_create`, which skips signals, or a disconnected receiver. |
| `potd_count`, `date_added`, `user` | per row | copy |
| Current photo and rotation position | 1 + sequence | carry over or reshuffle |
| Every external reference | see `existing-potd.md` § "What else depends on it" | edit each one |
| The old app | | remove it: models, migrations and `INSTALLED_APPS` entry, after the data moves |

## Comparison

| | Rework `potd` in place | New `potd2` app |
|---|---|---|
| Comments, URLs, ids, badges | unchanged | must be migrated, and each is a silent-loss risk |
| Replacing `Sequence` | an ordinary data migration inside the app | free in the new app; the old one goes away |
| Clean slate for models | constrained by the existing table: add or alter fields with migrations | yes |
| Running both at once | n/a | two apps share the sidebar, beat task and URLs until cutover |
| Size of the change | many small, deployable steps | one big cutover step at the end |
| App label `potd` | kept | changes, unless `potd2` takes `label='potd'` after removing the old one, which brings back the migration-history problem |

## Observation

Little in the current app is worth throwing away. The model is small, and what
needs replacing (the CSV `Sequence`, the TinyMCE-HTML description, the
singletons) can each be replaced in place with a migration. The parts a new app
would have to re-create carefully are exactly the ones with member-visible
history: comments, archive URLs and pins. **That favours rework in place**,
with new models (`PendingPhoto`, a sequence table) added beside `Photo` inside
the same app. A `potd2` is worth it only if the desired `Photo` model differs
enough that altering the table is harder than copying it, and nothing measured
so far suggests that.
