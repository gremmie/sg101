# Task: Measure every V3 page at tablet widths, and let Brian choose the remedies

## Description
Measure horizontal scroll on every V3 page at 640, 768, 1023 and 1024 px.
Prototype the candidate remedies for the forum tables and the post box toolbar
with CSS injected into the page, then show Brian screenshots so he can choose
one remedy for each. The findings and his choices go in `STATUS.md`. **No
file in the repository changes in this task** apart from `STATUS.md`.

## Background
**Why measure again.** Step 6 took the plan's numbers (`STATUS.md`, step 6
tasks 01 and 03), and three later changes moved them:

- **#46 (release 2)** made the forum tables denser from medium up: smaller
  headings, 6/10 px cell padding, 24 px icons, and the Last Post date on one
  line (`.forum-last-post-time`). After it, `gear` scrolled 277 px at 640 and
  82 at 900 (`STATUS.md`, step 9, #46). The date that no longer wraps may have
  made 1024 worse.
- **Step 8** added the video button. The toolbar is now 14 buttons on forum
  posting pages (`{% if video %}`) and 13 elsewhere.
- **Step 7** made the topic page's author card `show-for-medium`
  (`display_post_v3.html`). The topic page has never been measured at tablet
  widths.

**The layout.** `v3/base.html` puts the sidebar (`medium-3 columns
show-for-medium`) beside the content (`small-12 medium-9 columns`) from
medium (640) up. At 640 that leaves the content about 450-480 px.

**The candidates, from the plan (step 14 guidance):**

- **Tables:** the extra columns (`show-for-medium` on Replies, Author and
  Views; the index's Topics and Posts) shown from large instead, and the phone
  rule in `table.forum-table` (`overflow-wrap: anywhere`, last column 10 rem)
  stretched up to large. Measured in step 6, that left `gear` 21 px over at
  exactly 1024, from two long names side by side. A 10 rem Author column was
  proposed for that but never measured. Hiding the counts and the author on
  tablets departs from `v3-dev`'s design. Say so when showing Brian.
- **Toolbar:** `.v3-editor .menu > li > a` has 0.5 rem side padding below
  medium only. The menu lays out its items as table cells, so `flex-wrap`
  alone does nothing (step 6 task 03). Options: more buttons
  `hide-for-small-only` → hidden until large; the tighter padding up to
  large; or a menu that wraps (for example `display: flex; flex-wrap: wrap`
  on the `ul` with the `li`s made flex items, not table cells). Measure each
  one at 640, which is the hardest width.

**The pages.** Every V3 page. At least:

- forums: the index, a forum with long names (`gear`), a topic, the posting
  pages (new topic, reply, edit), the topic lists (unread, favorites,
  subscriptions, unanswered) and the post lists, plus, as a moderator,
  `mod_forum`, split, move and the post IP page
- post box pages: `news/submit_news.html`, `downloads/add.html`,
  `gcalendar/event.html`, `bio/edit_profile.html`, `messages/compose.html`
  and `view_message.html`, a page with `comments/v3/comment_form.html`
  (polls take comments, news doesn't)
- the rest: the home page, news, a profile, members, downloads, links,
  podcast, polls, calendar, contests and donations

Use `grep` on `sg101/urls.py` for the prefixes (`bio` → `/profile/`, and so
on). Anything outside the tables and the toolbar that overflows goes to
Brian: he decides whether it is folded into this step or filed as an issue.
#50 (a long link in a news story, phones only) is already filed.

**Probe hygiene,** from earlier walks:

- Hide the debug toolbar (`.env` `DEBUG_TOOLBAR`).
- Answer writes with `ctx.route(lambda url: True, guard)` and abort POSTs.
- A member's visits create `ForumLastVisit` and `TopicLastVisit` rows, and
  topic views bump `view_count`. Take a snapshot first, or record and
  restore.
- Measure each width on a fresh load, all boxes in one `evaluate`.
- Screenshots go in the session scratchpad only, never the repository
  (member data, moderators' IP views).
- Probe sessions use `settings.AUTHENTICATION_BACKENDS[0]`.

The walk subjects from release 2 are the member `dp` (pk 32), the moderator
`CaptainSpringfield` (pk 12) and `Tiki` (pk 6).

## Reference Documentation
**Required:**
- Design: .agents/planning/2026-10-10-v3-forums-and-js/design/detailed-design.md

**Additional References (if relevant to this task):**
- .agents/planning/2026-10-10-v3-forums-and-js/implementation/plan.md (Step 14)
- .agents/planning/2026-10-10-v3-forums-and-js/STATUS.md (step 6 tasks 01 and 03: the original measurements and the injected-CSS remedy; step 9: #46's density changes; step 12 task 04 and step 13 task 02: walks and their cleanup)

**Note:** You MUST read the detailed design document before beginning implementation. Read additional references as needed for context.

## Technical Requirements
1. Measure horizontal scroll (`scrollWidth - clientWidth` on the document)
   for every page above at 640, 768, 1023 and 1024, as anonymous, a member
   and a moderator where the page differs by role. For each page that
   overflows, record which element is the widest.
2. Prototype each table candidate and each toolbar candidate with injected
   CSS, and measure them at the same widths on the affected pages.
3. Check that the candidates leave 360 and 1280 unchanged.
4. Show Brian screenshots of the before and of each candidate. He chooses
   one table remedy and one toolbar remedy, and decides on anything else
   found.
5. Record the measurements, the candidates and his choices in `STATUS.md`
   under a "Step 14 task 01" heading. Update tasks 02 and 03's files if a
   choice changes what they say.
6. Leave the dev database as found.

## Dependencies
- Step 13 shipped (`main` at `8aafc23f` or later).
- The branch `tablet-widths`, cut from `main` after these task files are
  committed there.
- The dev stack running.

## Implementation Approach
1. Snapshot the dev database, check `.env`, and write the probe in the
   scratchpad.
2. Measure the pages as they are. Present the table of overflow to Brian
   before prototyping, so a surprise can change the plan early.
3. Prototype the candidates, measure them, and take screenshots.
4. Stop for Brian's choices. Record them, and adjust tasks 02 and 03.
5. Restore the database (or show it unchanged) and leave `STATUS.md`
   unstaged for review.

## Acceptance Criteria

1. **Every V3 page is measured at the four widths**
   - Given the list of pages above
   - When each is loaded fresh at 640, 768, 1023 and 1024
   - Then its horizontal scroll and, if any, its widest element are recorded

2. **Each candidate is measured, not assumed**
   - Given each table and toolbar candidate injected into the page
   - When the affected pages are measured at the four widths and at 360 and 1280
   - Then the overflow for each is recorded, with phones and desktop unchanged

3. **Brian chooses from screenshots**
   - Given the before and candidate screenshots in the scratchpad
   - When Brian reviews them
   - Then his table and toolbar choices, and his call on anything else found, are recorded in `STATUS.md`

4. **The walk leaves no trace**
   - Given the end of the task
   - When the dev database and the working tree are checked
   - Then the database is as found, and only `STATUS.md` (and task files, if a choice required it) changed

## Metadata
- **Complexity**: Medium
- **Labels**: responsive, measurement, CSS, Foundation, Playwright, review
- **Required Skills**: Playwright for Python, CSS layout, Foundation 6 grid and menu
