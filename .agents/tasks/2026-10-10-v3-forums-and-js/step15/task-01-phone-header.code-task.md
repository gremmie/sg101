# Task: The phone header fits a long username

## Description
Make the V3 header's top bar fit a phone at any username length, so no page
scrolls sideways at 320 or 360 px for a logged-in member. Show Brian the
options measured and on screenshots before choosing; tablets and desktop keep
today's header.

## Background
**The fault, measured several times** (`STATUS.md`: step 6 task 03, step 7
task 03, every walk since, step 14 task 05). Logged in, the top bar's left
menu holds the home icon, "<username>'s Profile", "Private Messages" with
its unread badge (`messages/v3/unread_messages_tag.html`), and a Logout
button in a POST form (`form.logout-form`, `button.link-button`; a POST
because `LogoutView` stopped accepting GET in Django 5.0). The right side
holds the search box. All of it is in `sg101/templates/v3/base.html`, in
`#base-header > .top-bar`, styled in `sg101/scss/_sg101.scss`.

- For `CaptainSpringfield` (18 characters) at 360 the profile link wraps
  and Logout ends at 421-423 px, so **every page scrolls 63 px** for that
  member. Step 14 task 05 found it on all ten moderator pages.
- For a short name it fits at 360 but not at 320: Logout ends at 324-326 px
  (4-9 px of scroll, measured in steps 6 and 14).
- Registration allows usernames of up to 30 characters (`accounts/forms.py`).
  The dev data's longest is 30 (`KawangaNuts99999_OzziLopez_999`).
  Test with 30.

**Options to measure, not assumed** (the plan's guidance; add others if the
measurements suggest them):

- A shorter label below medium: "Profile" rather than "<username>'s
  Profile" (the name could stay for medium up).
- Private Messages as an icon (`fi-mail`) carrying its unread badge, below
  medium.
- The account links moved into the phone menu (`#medium-menu`, the
  `data-responsive-toggle` menu below the banner), leaving home and search
  in the top bar.
- Letting the top bar's left menu wrap (the flex approach of step 14's
  toolbar and section menus).

For each, at 320, 360, 375 and 640, as anonymous, a short-named member and
the 30-character member: the sideways scroll, the top bar's height and rows,
and whether Logout, the unread badge and search are visible. Measure by
injected CSS or a DOM edit on the dev server, and **show Brian screenshots
before choosing**. Screenshots stay in the session scratchpad, never the
repository: they show members' names.

**Phones only.** From medium up the header must be as today: compare boxes
at 640 and 1280 before and after.

**The unread badge must stay visible** wherever messages end up: it is how a
member learns of a new message.

**Logout must stay a POST.** Whatever moves it keeps the form and its CSRF
token.

**Tests,** behaviour only (Brian prefers few CSS tests), in
`core/tests/test_browser.py` or `bio/tests/test_browser.py` on the
`core.tests.browser.BrowserTestCase` base: logged in as a member with a
30-character username, at 320 and 360, the page doesn't scroll sideways and
Logout is visible and works (it logs out). Also check the unread badge shows
at 360 with an unread message. They fail first.

**`main.min.css` is a build artifact:** rebuild with `npm run build:css` in
`sg101/` and commit it with the Sass. The forums tests read the built CSS:
run them before committing.

## Reference Documentation
**Required:**
- Design: .agents/planning/2026-10-10-v3-forums-and-js/design/detailed-design.md

**Additional References (if relevant to this task):**
- .agents/planning/2026-10-10-v3-forums-and-js/implementation/plan.md (Step 15)
- .agents/planning/2026-10-10-v3-forums-and-js/STATUS.md (step 6 task 03: the top bar's row and padding; step 14 task 05: the walk and its 360 findings)

**Note:** You MUST read the detailed design document before beginning implementation. Read additional references as needed for context.

## Technical Requirements
1. At 320 and 360, no page scrolls sideways for a logged-in member with a
   30-character username, and none for anonymous visitors.
2. Logout stays visible (or one tap away, if Brian chooses the phone menu)
   and stays a POST with its CSRF token.
3. The unread messages badge stays visible on a phone.
4. From medium up (640 and 1280) the header is as today.
5. The Sass and the rebuilt `main.min.css` change together, and any template
   change is in `v3/base.html` or its includes, with comments that describe
   the code.

## Dependencies
- Nothing from other steps. A branch `phone-header` cut from `main`.
- The dev stack running; the dev member `KawangaNuts99999_OzziLopez_999`
  for screenshots (or a session for any member whose name is long).

## Implementation Approach
1. Write the browser tests first and watch them fail.
2. Measure the options on dev at 320, 360, 375 and 640, and show Brian
   screenshots; he chooses.
3. Build the choice, rebuild the CSS, and run the affected apps' tests.
4. Mutation-check the new tests, restore byte-identical (checked by hash),
   and run the full suite once under the deprecation gate. Record the task
   in `STATUS.md` and leave everything unstaged for review.

## Acceptance Criteria

1. **A long username fits a phone**
   - Given a member with a 30-character username
   - When any page is loaded at 320 and at 360
   - Then the page doesn't scroll sideways, and Logout is visible or one tap away

2. **Logout still works**
   - Given that member on a phone width
   - When Logout is used
   - Then the member is logged out by a POST

3. **New messages still show**
   - Given a member with an unread private message
   - When a page is loaded at 360
   - Then the unread count is visible in the header

4. **Tablets and desktop are unchanged**
   - Given the header at 640 and 1280
   - When compared with today
   - Then its items' boxes are the same

5. **The tests are seen to fail**
   - Given each new browser test
   - When the change is reverted
   - Then it fails, and passes again with the change restored, and the full suite passes under the deprecation gate

## Metadata
- **Complexity**: Low
- **Labels**: responsive, header, phone, CSS, Sass, Playwright
- **Required Skills**: Sass, Foundation 6 top bar and responsive menus, Django templates, Playwright for Python
