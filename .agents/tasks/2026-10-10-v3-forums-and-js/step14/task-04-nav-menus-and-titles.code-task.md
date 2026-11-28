# Task: The downloads and links menus and long page titles fit tablet widths

## Description
Make the remaining tablet-width overflow that task 01 found outside the forum
tables and the post box toolbar fit from 640 to 1023 px: the downloads and
links navigation menus, and page titles holding one long unbroken word. Phones
and desktop keep today's layout.

## Background
**Folded into step 14 by Brian (2026-11-28),** since the step's objective is
that no V3 page scrolls sideways from 640 to 1023. Measured in task 01
(`STATUS.md`, "Step 14 task 01"), all at 640 and none at 1023 or wider:

- **The downloads nav menu**, `sg101/templates/downloads/navigation.html`, on
  every downloads page: 83 px at 640, 0 at 768. A `ul.vertical
  medium-horizontal menu size-24` of five items (Categories, New, Popular,
  Highest Rated, Add), 531 px wide in `div.menu-centered`. At 360 it is
  vertical and fits.
- **The links nav menu**, `sg101/templates/weblinks/navigation.html`, the
  same markup: 18 px at 640 for anonymous visitors (four items), and 94 px on
  links add for a member (five items, Add Link). Measure a member on every
  links page too, since the item count depends on login.
- **Page titles with a long unbroken word.** The `h2` is 40 px from medium
  up, and a word in it can't break:
  - `bio/view_profile.html`, "User Profile for <username>": 196 px at 640
    and 100 at 768 for a 30-character username.
  - `forums/post_ip.html`, "Post IP Address Info: <address>": 55 px at 640
    for a long address. Don't quote the address anywhere; it is member data.

  At 360 Foundation's smaller `h2` fits. Look for other `h2`s that print a
  username or a member-supplied string, such as user photo galleries or
  posts for a user.

**Candidates to measure, not assumed:**

- **Menus:** keep them vertical until large (`large-horizontal`, if this
  build's responsive menu classes have it, or Sass), let the horizontal menu
  wrap (the same table-cell layout as the toolbar, so the flex change task 03
  uses), or smaller side padding at medium. Show Brian screenshots if the look
  differs much. The two menus share markup, so one rule should serve both.
- **Titles:** `overflow-wrap: anywhere` on `h2`, either site-wide or scoped
  to the titles that print member strings. Site-wide is simpler. Check that
  no other title breaks differently at 1280.

**`news/base.html` has a `menu-centered` too.** Measure it; it didn't
overflow in task 01.

**Tests,** behaviour only (Brian prefers few CSS tests): at 640, the
downloads index and links add for a member don't scroll sideways, and a
profile for a 30-character username doesn't either. Each fails first. Put
them in the apps' own `tests/test_browser.py` (create one on the
`core.tests.browser.BrowserTestCase` base if the app has none).

**`main.min.css` is a build artifact:** rebuild it with `npm run build:css`
in `sg101/` and commit it with the Sass.

## Reference Documentation
**Required:**
- Design: .agents/planning/2026-10-10-v3-forums-and-js/design/detailed-design.md

**Additional References (if relevant to this task):**
- .agents/planning/2026-10-10-v3-forums-and-js/STATUS.md (step 14 task 01: the measurements; step 6 task 01: `overflow-wrap: anywhere` vs `break-word`)

**Note:** You MUST read the detailed design document before beginning implementation. Read additional references as needed for context.

## Technical Requirements
1. At 640, 768 and 1023, every downloads and links page, as anonymous and
   as a member, doesn't scroll sideways.
2. At the same widths, a profile for a 30-character username and the post
   IP page don't scroll sideways.
3. At 360 and 1280 the menus and titles look as today.
4. The Sass and the rebuilt `main.min.css` are changed together, with
   comments that describe the code.

## Dependencies
- Task 01's measurements. Independent of tasks 02 and 03, apart from sharing
  task 03's menu-wrapping approach if it is chosen here too.
- The `tablet-widths` branch.

## Implementation Approach
1. Write the browser tests first and watch them fail.
2. Measure the candidates with injected CSS at 360, 640, 768, 1023 and 1280,
   and show Brian before choosing if the menus' look changes.
3. Build the choice in Sass (and templates, if a class changes), then
   rebuild the CSS.
4. Run the affected apps' tests, mutation-check the new ones, restore
   byte-identical, and run the full suite once under the gate. Record the
   task in `STATUS.md` and leave everything unstaged for review.

## Acceptance Criteria

1. **The menus fit at tablet widths**
   - Given the downloads and links pages, anonymous and as a member
   - When each is loaded at 640, 768 and 1023
   - Then the page doesn't scroll sideways

2. **Long titles fit at tablet widths**
   - Given a profile for a 30-character username and the post IP page
   - When each is loaded at 640, 768 and 1023
   - Then the page doesn't scroll sideways

3. **Phones and desktop are unchanged**
   - Given the same pages at 360 and 1280
   - When they are compared with today
   - Then the menus and titles are the same

4. **The tests are seen to fail**
   - Given each new browser test
   - When the change is reverted
   - Then it fails, and passes again with the change restored, and the full suite passes under the deprecation gate

## Metadata
- **Complexity**: Low
- **Labels**: responsive, downloads, weblinks, bio, CSS, Sass, Playwright
- **Required Skills**: Sass, Foundation 6 menu, Playwright for Python
