# Task: Walk the site on a phone, and ship step 15

## Description
Re-walk the site with the new header at phone widths, have Brian check it on
his phone, then tick step 15, merge and hand Brian the deploy. Step 15 is
the plan's last step.

## Background
**The plan's demo:** a long-named member's pages fit a phone.

**The walk** is step 14 task 05's probe (`walk.py`, in that session's
scratchpad; if it is gone, rebuild it from the page list in `STATUS.md`,
step 14 task 01), run twice, before (on `main`) and after (on the branch),
so the numbers come from one measurer. Add 320 to its widths, and a session
for the 30-character member (`KawangaNuts99999_OzziLopez_999`) beside `dp`
and `CaptainSpringfield`. At each page and width record:

- the sideways scroll
- page errors
- the header's height, and whether Logout, the unread badge and search are
  visible

The same probe hygiene applies:

- debug toolbar off
- POSTs aborted by a context route
- a snapshot first, restored after (then `reindex_search`, `rebuild_redis
  --noinput`, and their checks)
- the fragment caches deleted before each run

**What should change:** the 63 px at 360 on every moderator page, and the
4-9 px at 320 for members, to 0. **What should not:** 640 to 1280 on every
page, and the phone overflow that has its own issue: #50 (a news story's
long link, 34 px at 360), #51 (`table.pm`), #52 (the podcast player).

**Brian's phone check** on the dev server at the Mac's LAN address (dev
`ALLOWED_HOSTS` is `*`; Chrome on his phone needs the Local Network
permission), logged in: the header fits, Logout works, an unread message
shows.

**Shipping.**

- No suite rerun is needed if no code changed since task 01's gated run and
  CI passed on the same commit; say so in `STATUS.md`.
- Tick step 15 in `implementation/plan.md` and record it in `STATUS.md`,
  carrying forward what is still open: #41, #42, #43, #50, #51, #52, #53.
- Push the branch and check CI: watch it in a separate Bash call run in the
  background, using the full SHA. Only `conclusion=success` is a pass.
- Merge `main` into the branch if it has moved. Fast-forward `main` and push
  **only when Brian explicitly says to push `main`**. Check CI again.
- **Brian deploys** (`git pull`, then `make prod-up`; no migrations) and
  checks live on his phone. Record the deploy and his check in `STATUS.md`.
  Delete the branch, remote and local, when he says to.

The branch is `phone-header`.

## Reference Documentation
**Required:**
- Design: .agents/planning/2026-10-10-v3-forums-and-js/design/detailed-design.md

**Additional References (if relevant to this task):**
- .agents/planning/2026-10-10-v3-forums-and-js/STATUS.md (step 14 task 05: the walk; step 13 task 02: Brian's phone check on dev)
- .agents/planning/2026-07-04-modernizing-sg101/cutover-runbook.md § D9 (deploys)

**Note:** You MUST read the detailed design document before beginning implementation. Read additional references as needed for context.

## Technical Requirements
1. A walk of every page from step 14's list at 320, 360, 640 and 1280, as
   anonymous, `dp`, the moderator and the 30-character member, before and
   after.
2. No sideways scroll at 320 or 360 from the header on any walked page; the
   phone overflow with its own issue unchanged.
3. 640 and 1280 unchanged.
4. The dev database left as found.
5. Brian's phone check passes on dev.
6. Step 15 ticked and recorded; CI green on the branch and on `main`; Brian
   deploys, and `STATUS.md` records the deploy and his live check.

## Dependencies
- Task 01.
- The dev stack running; Brian's phone on the same network for the dev check.

## Implementation Approach
1. Snapshot, clear the fragment caches, run the walk on `main` and on the
   branch, restore.
2. Put the before and after side by side for Brian, with screenshots.
3. Brian's phone check on dev.
4. Tick the step and leave the docs unstaged for review; commit and push
   after Brian says to; then `main`, the deploy and the live check.

## Acceptance Criteria

1. **Every page fits a phone, header included**
   - Given every page in the walk, for each role
   - When loaded at 320 and 360
   - Then the header causes no sideways scroll, and only #50, #51 and #52's pages scroll, by what they did before

2. **Tablets and desktop are unchanged**
   - Given the same pages at 640 and 1280
   - When compared with the before run
   - Then the scroll and the header's layout are the same

3. **The walk leaves no trace**
   - Given the end of the walk
   - When the dev database and the working tree are checked
   - Then nothing has changed, and no screenshot is in the repository

4. **Step 15 ships**
   - Given Brian's phone check passing and CI green
   - When Brian deploys `main`
   - Then step 15 is ticked, and `STATUS.md` records the deploy and his live check

## Metadata
- **Complexity**: Low
- **Labels**: responsive, phone, review, Playwright, release
- **Required Skills**: Playwright for Python, Docker Compose, git
