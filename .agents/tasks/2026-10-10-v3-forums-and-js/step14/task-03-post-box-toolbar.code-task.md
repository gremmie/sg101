# Task: The post box toolbar fits tablet widths

## Description
Build the toolbar remedy Brian chose in task 01 (B3: the toolbar wraps onto a
second row), so that no page with a post
box scrolls sideways from 640 to 1023 px, while the phone toolbar and the
desktop toolbar stay as they are today.

## Background
**The toolbar** is `sg101/templates/core/v3/post_box.html`, a Foundation
`ul.menu` inside `.v3-editor`. It has 13 buttons, or 14 when the `video`
flag adds Attach Video (on forum posting pages). Below medium, seven of them
show: link, smiley, hot-link, upload, video, preview and help. The other
seven carry `hide-for-small-only`. From medium up all of them show, on one
line, and the menu doesn't wrap: this build lays out a menu's items as table
cells, so `flex-wrap` alone does nothing (step 6 task 03). A fieldset never
shrinks below its contents, so on the forum reply box a toolbar that is too
wide widens the page.

**The Sass** is `.v3-editor .menu > li > a` in `sg101/scss/_sg101.scss`,
0.5 rem side padding under `breakpoint(small only)`. That is what makes
seven buttons fit at 360.

**Where the post box appears**, which is every page this change reaches:
the forum posting pages (`forums/v3/post_form.html`, `new_post_form.html`
on the topic page), `comments/v3/comment_form.html`, `messages/compose.html`
and `view_message.html`, `bio/edit_profile.html`, `gcalendar/event.html`,
`news/submit_news.html` and `downloads/add.html`. The modals' JavaScript
(`sg101/static/js/v3/post_box*.js`, smileys, video) finds buttons by class,
not by position. Check that nothing depends on the buttons being on one line
(the smiley picker's position, for example).

**The remedy, chosen in task 01 (Brian, 2026-11-28): B3, a toolbar that
wraps.** Every button is kept, and the menu wraps onto a second row when it
doesn't fit. Prototyped by injected CSS at every width:
`.v3-editor .menu { display: flex; flex-wrap: wrap }` and
`.v3-editor .menu > li { display: block }`. Measured: 0 overflow on every post
box page at 640, 768, 1023 and 1024, and 360 and 1280 unchanged (one row).
The forum box takes two rows from 640 to 1024. News submit takes two rows at
640 and 768, and one at 1023. Rejected: B1, the phone's seven buttons until
large, and B2, the tighter padding up to large (53 px over on forum pages).

**A check for Brian:** at 1024 the forum box's 14 buttons need 714 px and
have 712, so its last button wraps alone onto a second row, where today the
page fits on one. Show him. If he wants one row there, measure a slightly
smaller side padding from medium up rather than guessing it.

**Two leftovers aren't the toolbar's:** downloads add's 83 px at 640 is the
downloads nav menu (task 04), and the PM view's 28 px at 640 is `table.pm`
(#51, phones).

**Tests.** `forums.tests.test_browser.TopicPageTestCase.test_the_reply_box_fits_a_phone`
covers 360 and must still pass. `core/tests/templatetags/test_core_tags.py`
pins the buttons' classes and which show on small screens, so update it if
the classes change. New browser tests at 640: news submit and a topic's
reply box (the fieldset case, which is the worst) don't scroll sideways.
Measure on a fresh load per width, all boxes in one `evaluate`.

**`main.min.css` is a build artifact.** Rebuild it with `npm run build:css`
in `sg101/` and commit it with the Sass.

## Reference Documentation
**Required:**
- Design: .agents/planning/2026-10-10-v3-forums-and-js/design/detailed-design.md

**Additional References (if relevant to this task):**
- .agents/planning/2026-10-10-v3-forums-and-js/implementation/plan.md (Step 14)
- .agents/planning/2026-10-10-v3-forums-and-js/STATUS.md (step 14 task 01: the choice; step 6 task 03: the phone toolbar and why the menu doesn't wrap; step 8 task 02: the video button)

**Note:** You MUST read the detailed design document before beginning implementation. Read additional references as needed for context.

## Technical Requirements
1. At 640, 768 and 1023, news submit and a topic's reply box don't scroll
   sideways, with the 14-button toolbar on the reply box.
2. Every other post box page fits at those widths too (checked in the task 04
   walk, not necessarily each by a test).
3. At 360 the toolbar shows the same seven buttons on one line as today. At
   1280 all buttons show on one line as today. From 640 to 1023 all buttons
   show, on as many rows as they need.
4. Every button still opens its modal or applies its markup at a tablet
   width.
5. The Sass and the rebuilt `main.min.css` are changed together. The
   comments describe the code.

## Dependencies
- Task 01: Brian's choice of remedy (B3), recorded in `STATUS.md`.
- The `tablet-widths` branch. Task 02 is not needed first.

## Implementation Approach
1. Write the browser tests first: no horizontal scroll at 640 on news submit
   and on a topic's reply box. Run them and watch them fail.
2. Build the chosen remedy in `post_box.html` and/or the Sass, then rebuild
   the CSS.
3. Run `core` and `forums` against the running stack, including the phone
   toolbar test and the template tag tests.
4. Mutation-check the new tests: revert the change and see them fail.
   Restore byte-identical.
5. Run the full suite once under the gate. Record the task in `STATUS.md`
   and leave everything unstaged for review.

## Acceptance Criteria

1. **The toolbar fits at tablet widths**
   - Given news submit and a topic's reply box
   - When each is loaded at 640, 768 and 1023
   - Then the page doesn't scroll sideways

2. **Phones and desktop keep today's toolbar**
   - Given a post box at 360 and at 1280
   - When its visible buttons are checked
   - Then the phone shows the same seven on one line, and the desktop shows all of them

3. **The buttons still work**
   - Given a post box at a tablet width
   - When a formatting button and a modal button are used
   - Then the markup is inserted and the modal opens

4. **The tests are seen to fail**
   - Given each new browser test
   - When the remedy is reverted
   - Then the test fails, and passes again with it restored, and the full suite passes under the deprecation gate

## Metadata
- **Complexity**: Medium
- **Labels**: responsive, post box, CSS, Sass, Foundation, Playwright
- **Required Skills**: Sass, Foundation 6 menu and visibility classes, Django templates, Playwright for Python
