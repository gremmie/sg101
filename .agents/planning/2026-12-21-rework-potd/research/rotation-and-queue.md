# Research: replacing `Sequence` / `Current` with a rotation and a debut queue

Inputs: `existing-potd.md` (how it works today) and requirements Q6 (FIFO debut
queue, then the shuffled rotation; no date picking) and Q9 (admin direct-add
counts as approved).

## What has to be represented

1. **Today's photo**: today `Current`, a singleton fetched by `pk=1`.
2. **The shuffled order and where we are in it**: today the `Sequence` CSV,
   capped at about 830 ids.
3. **The debut queue**: approved photos not yet shown, in approval order. This
   doesn't exist today; "insert after current" stands in for it, newest-first.
4. Optionally, **history**: which photo ran on which date. Not stored today;
   `potd_count` is the only trace.

## Option 1: a sequence table

`RotationSlot(position int unique, photo FK unique)`, plus `Current`. A
reshuffle deletes and recreates the rows in random order. The debut queue is a
second table, or a flag on `Photo`.

This is a direct translation of the CSV. It keeps two singleton-ish concepts
(`Current`, "position of current").

## Option 2: fields on `Photo`, plus a daily pick table

```python
class Photo(models.Model):
    ...
    approved_at = models.DateTimeField()            # debut queue order (Q6)
    rotation_position = models.IntegerField(null=True, db_index=True)
                                                    # null = not yet debuted

class DailyPick(models.Model):                      # replaces Current
    date = models.DateField(unique=True)            # one pick per local date
    photo = models.ForeignKey(Photo, on_delete=models.PROTECT)
```

The pick, run at midnight:

```mermaid
flowchart TD
    start[pick for local date D] --> done{DailyPick for D exists?}
    done -- yes --> stop[do nothing: idempotent]
    done -- no --> q{photo with rotation_position null?}
    q -- yes --> debut[earliest approved_at<br/>assign it a rotation_position]
    q -- no --> nxt{photo with position ><br/>today's photo's position?}
    nxt -- yes --> take[lowest such position]
    nxt -- no --> shuffle[reshuffle: random positions<br/>for every debuted photo]
    shuffle --> first[lowest position]
    debut --> rec[DailyPick D, potd_count += 1]
    take --> rec
    first --> rec
```

What it gives:

- **No length cap and no singleton by convention.** Today's photo is the
  `DailyPick` for today's date (or the latest one).
- **Idempotent.** A beat that fires twice, or a manual `pick_potd` run after
  midnight, can't skip a photo; today it would advance twice. A missed
  midnight (worker down) is picked up the next time it runs.
- **History** for free: which photo ran on which day, which a future archive or
  profile view could use.
- **The run date for the approval email is computable.** A photo approved now
  runs on tomorrow + (number of queued photos approved before it). This holds
  as long as nothing is reordered, and with no date picking (Q6) nothing is.
- `comments`' "only today's photo" rule becomes "is the `DailyPick` for today".
- A **reshuffle** is a `random.shuffle` of about 600 ids and a `bulk_update`:
  trivial.
- **A debuted photo's slot:** when a photo debuts it needs a
  `rotation_position`. Giving it the end of the current cycle (`max + 1`) means
  it comes round again at the end of this cycle, not after a full cycle of 575
  days. A random remaining slot would also work. That's a design choice.

**Migration from today:** every existing photo gets `approved_at = date_added`
and a `rotation_position` from its index in the current `Sequence` (so the
rotation continues where it is, with no visible jump). Today's `Current`
becomes a `DailyPick` for today's date. Then `Sequence` and `Current` are
dropped. Their admin pages go too, replaced by a read-only list of
`DailyPick`s and the queue.

## Things the receivers do now that must keep working

- `bio.receivers.on_photo_save` awards the POTD pin on **create**. Approval and
  admin direct-add both create a `Photo`, so the pin follows (Q9).
- `potd.receivers` insert into and remove from `Sequence`. **They go away**:
  the queue is a query (`rotation_position IS NULL`), so there's nothing to keep
  in step. Their tests (`potd/tests/test_receivers.py`) and the Step 19
  coverage task's mutation check on `PotdConfig.ready()` change accordingly.
- **Deleting a photo that's today's pick:** `DailyPick.photo` must not cascade
  silently. `PROTECT`, or a decision to allow it and fall back to "no photo
  today", is a design choice. Today `Current` cascades, which leaves the site
  showing "no photo" until midnight.

**Recommendation for the design: Option 2.**
