# Task: Walk every V3 page at tablet widths, and ship step 14

## Description
Re-walk every page task 01 measured, at 640, 768, 1023 and 1024 and at 360
and 1280, and show that none scrolls sideways at the tablet widths and that
phones and desktop are unchanged. Then tick step 14, merge, and hand Brian
the deploy.

## Background
**The plan's demo:** in dev tools at a tablet width, the forums and a post
box page fit.

**The walk** is task 01's probe, rerun against the dev server with the
changes in place. It covers the same pages, roles and widths, so the before
and after line up row for row. At each page and width, record:

- horizontal scroll
- page errors
- for the tables, which columns show
- for the toolbar, which buttons show and how many lines it takes

Screenshots stay in the session scratchpad, never the repository. The same
probe hygiene applies as in task 01:

- debug toolbar off
- writes answered by a route guard, POSTs aborted
- a snapshot first, or `ForumLastVisit`, `TopicLastVisit` and `view_count`
  recorded and restored
- the sidebar's fragment caches deleted before the walk (their keys don't
  change when the code does; step 12 task 04)

Task 01's phone-only finds were filed (#51, the PM view; #52, the podcast
player) and stay as they are: 360 is compared with the before, not
required to be 0. The probe and its logs are in task 01's session
scratchpad; if that is gone, rebuild it from `STATUS.md`'s page list.

**Shipping.**

- Run the full suite once, under the deprecation gate (`AGENTS.md`).
- Tick step 14 in `implementation/plan.md` and record it in `STATUS.md`,
  carrying forward what is still open: #41, #42, #43, #50, #51, #52 and
  step 15.
- Push the branch and check CI. Watch it in a separate Bash call run in the
  background, using the full SHA. Only `conclusion=success` is a pass.
- Merge `main` into the branch if it has moved. Fast-forward `main` to the
  branch and push **only when Brian explicitly says to push `main`**. Check
  CI again.
- **Brian deploys** (`git pull`, then `make prod-up`; no migrations). This
  session doesn't ssh to leopard. Brian checks live at a tablet width.
  Record the deploy and his check in `STATUS.md`. Delete the branch, remote
  and local, when he says to.

The branch is `tablet-widths`.

## Reference Documentation
**Required:**
- Design: .agents/planning/2026-10-10-v3-forums-and-js/design/detailed-design.md

**Additional References (if relevant to this task):**
- .agents/planning/2026-10-10-v3-forums-and-js/implementation/plan.md (Step 14 demo)
- .agents/planning/2026-10-10-v3-forums-and-js/STATUS.md (step 14 task 01: the before measurements; step 12 task 04 and step 13 task 02: walks, cleanup and shipping)
- .agents/planning/2026-07-04-modernizing-sg101/cutover-runbook.md § D9 (deploys)

**Note:** You MUST read the detailed design document before beginning implementation. Read additional references as needed for context.

## Technical Requirements
1. A walk of every page from task 01 at 640, 768, 1023, 1024, 360 and 1280,
   recording horizontal scroll, page errors, table columns and toolbar
   buttons and lines.
2. No horizontal scroll from 640 to 1024 on any walked page.
3. 360 and 1280 match task 01's before measurements.
4. The dev database left as found.
5. The full suite passes under the deprecation gate. Step 14 is ticked and
   recorded. CI is green on the branch and on `main`.
6. Brian deploys, and `STATUS.md` records the deploy and his live check.

## Dependencies
- Tasks 02, 03 and 04.
- The dev stack running.

## Implementation Approach
1. Snapshot the database, clear the sidebar caches, and rerun task 01's
   probe.
2. Put the before and after tables side by side for Brian, with screenshots.
3. Restore the database, run the full suite under the gate, tick the step,
   and leave the docs unstaged for review.
4. Commit and push after Brian says to; then `main`, the deploy and the
   live check.

## Acceptance Criteria

1. **Every V3 page fits at tablet widths**
   - Given every page task 01 measured
   - When each is loaded at 640, 768, 1023 and 1024
   - Then none scrolls sideways and none logs a page error

2. **Phones and desktop are unchanged**
   - Given the same pages at 360 and 1280
   - When compared with task 01's before measurements
   - Then the columns, the toolbar and the scroll are the same

3. **The walk leaves no trace**
   - Given the end of the walk
   - When the dev database and the working tree are checked
   - Then nothing has changed, and no screenshot is in the repository

4. **Step 14 ships**
   - Given the suite passing under the gate and CI green
   - When Brian deploys `main`
   - Then step 14 is ticked, and `STATUS.md` records the deploy and his live check

## Metadata
- **Complexity**: Low
- **Labels**: responsive, review, Playwright, release
- **Required Skills**: Playwright for Python, Docker Compose, git
