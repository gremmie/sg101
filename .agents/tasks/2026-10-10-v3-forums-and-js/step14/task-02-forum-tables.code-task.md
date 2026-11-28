# Task: The forum tables fit tablet widths

## Description
Build the table remedy Brian chose in task 01 (T1: the extra columns shown
from large), so that no forum table scrolls the page sideways from 640 to
1023 px, while phones and desktop widths keep today's layout. Task 01 found
that the topic page's overflow is the reply box toolbar's alone (task 03).

## Background
**The tables.** Four templates hold the `table.forum-table` with extra
columns shown `show-for-medium`:

- `sg101/templates/forums/index.html`: Topics, Posts
- `forums/forum_index.html`: Replies, Author, Views
- `forums/topic_list.html`: Replies, Author, Views. This template serves the
  unread, favorites, subscriptions and unanswered lists.
- `forums/mod_forum.html`: Replies, Author

`grep` for `forum-table` in case another template uses the class.

**The Sass** is in `sg101/scss/_sg101.scss`:

- the phone rule, `table.forum-table` under `breakpoint(small only)`
  (`overflow-wrap: anywhere`, `td:last-child` 10 rem), with a comment on why
  it stops at medium: unscoped, it split names in the Author column at 1280
- `.forum-table-check` at 1%
- #46's density block under `breakpoint(medium)`

Whatever changes, the comments must still describe the code.

**The remedy, chosen in task 01 (Brian, 2026-11-28): T1.** Every extra
column is shown from large (1024) instead of medium: Replies, Author and Views,
and the index's Topics and Posts. Change the classes in the templates
(Foundation 6's `show-for-large`), not by overriding `show-for-medium` in Sass.
The phone rule (`overflow-wrap: anywhere`, last column 10 rem) extends up to
large (`breakpoint(medium down)`). Measured with injected CSS: overflow 0 at
640, 768, 1023 and 1024 on every table page, and 360 and 1280 unchanged.
Rejected: T2, every column kept with the wrap rule (26 px over at 640), and
T3, Author kept (fits, but splits names mid-word at 640). The 1024 overflow
step 6 found is gone, measured 0 on 2026-11-28, so the 10 rem Author column
isn't needed. `STATUS.md` ("Step 14 task 01") has the measurements.

**Tests** go in `forums/tests/test_browser.py`. Use the `boxes()` helper and
measure on a fresh load per width. `ForumDensityBrowserTestCase` and
`ManageTopicsBrowserTestCase` have existing phone and desktop checks that
must still pass. Brian prefers few CSS tests: test the behaviour (the page
doesn't scroll, phones unchanged), not every value. A test that the forum
tables fit needs long usernames, such as a 30-character name as both a
topic's author and its last poster. Two long names side by side caused the
1024 overflow in step 6.

**`main.min.css` is a build artifact.** Run `npm run build:css` in `sg101/`
and commit the rebuilt file with the Sass. Forum tests pin selectors and
computed values in it, so run `forums` before committing.

## Reference Documentation
**Required:**
- Design: .agents/planning/2026-10-10-v3-forums-and-js/design/detailed-design.md

**Additional References (if relevant to this task):**
- .agents/planning/2026-10-10-v3-forums-and-js/implementation/plan.md (Step 14)
- .agents/planning/2026-10-10-v3-forums-and-js/STATUS.md (step 14 task 01: the choice; step 6 task 01: the phone rule and why it is scoped; step 9: #46)

**Note:** You MUST read the detailed design document before beginning implementation. Read additional references as needed for context.

## Technical Requirements
1. At 640, 768 and 1023, the forums index, `gear` (or a test forum with long
   names), a topic list and `mod_forum` don't scroll sideways.
2. At 1024, the same holds, including two long names side by side.
3. At 360 and 1280 the tables are as today: the same columns, and the phone
   rule's wrapping only on phones.
4. From 640 to 1023 the topic tables show Topics and Last Post, and
   `mod_forum` shows its checkboxes, Topics and Last Post.
5. The Sass and the rebuilt `main.min.css` are changed together. The
   comments describe the code and say nothing of step numbers.

## Dependencies
- Task 01: Brian's choice of remedy (T1), recorded in `STATUS.md`.
- The `tablet-widths` branch.

## Implementation Approach
1. Write the browser tests first: no horizontal scroll at 640 (and at 1024
   with two long names) on the forums index and a topic list. Run them and
   watch them fail.
2. Build the chosen remedy in the templates and the Sass, then rebuild the
   CSS.
3. Run `forums` against the running stack, including the existing phone and
   density tests.
4. Mutation-check each new test: revert the template classes, then
   separately the Sass, and see each test fail. Restore byte-identical.
5. Run the full suite once under the gate. Record the task in `STATUS.md`
   and leave everything unstaged for review.

## Acceptance Criteria

1. **The tables fit at tablet widths**
   - Given the forums index, a forum with long names, a topic list and `mod_forum`
   - When each is loaded at 640, 768, 1023 and 1024
   - Then the page doesn't scroll sideways

2. **Phones and desktop keep today's tables**
   - Given the same pages at 360 and 1280
   - When their columns and wrapping are checked
   - Then they match today's

3. **The tests are seen to fail**
   - Given each new browser test
   - When the template change or the Sass change is reverted
   - Then the test fails, and passes again with the change restored

4. **The stylesheet ships with the Sass**
   - Given the changed Sass
   - When `npm run build:css` is run
   - Then the rebuilt `main.min.css` is part of the change, and the full suite passes under the deprecation gate

## Metadata
- **Complexity**: Medium
- **Labels**: responsive, forums, CSS, Sass, Foundation, Playwright
- **Required Skills**: Sass, Foundation 6 visibility classes and breakpoints, Django templates, Playwright for Python
