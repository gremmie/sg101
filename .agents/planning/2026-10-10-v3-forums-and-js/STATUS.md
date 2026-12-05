# Project Status — the V3 forums, the post box, and the site's JavaScript

**Last updated:** 2026-11-24
**Methodology:** Prompt-Driven Development (`/agent-sops:pdd`), then
`/agent-sops:code-assist` per task

The record of what each task did and measured. The plan and its checklist are
in `implementation/plan.md`; the decisions behind it are in `idea-honing.md`;
the artifacts are listed in `summary.md`.

**Two rules, carried over from the modernization project's `STATUS.md`, where
both were earned:**

1. **One claim, one home.** A decision lives in exactly one place and everything
   else points at it.
2. **A section is about one task, and it gets closed.** When work is committed,
   its heading names the commit.

## Step 1 task 01 — Playwright in the dev image — DONE 2026-10-12

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step01/task-01-playwright-in-the-dev-image.code-task.md`.
Branch `post-box-vanilla`, cut from `main` at `2fbb8696`.

**What changed.** `playwright==1.63.0` in `requirements_dev.txt`, and in the
Dockerfile's `dev` target only, after its `pip install`:
`ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright` and `RUN playwright install
--with-deps --only-shell chromium`. **Brian chose the fixed path** over
Playwright's default (`/root/.cache/ms-playwright`), so the browser is found
whichever user the container runs as. The `dev` comment's "the three tools it
adds" became "the tools it adds". That line is in the comment block just above
`FROM prod AS dev`, the only line there that moved, and it is a comment.

**Costs, measured on the Mac (Docker Desktop, aarch64)** with `docker build
--no-cache --target <t> -t sg101-<t>:<before|after> .`, timed by wall clock;
size from `docker image ls` (on disk) and `docker image inspect --format
'{{.Size}}'` (content):

| image | before | after |
|---|---|---|
| `dev`, on disk | 2.21 GB | **3.35 GB** |
| `dev`, content | 522,914,685 B | **843,004,078 B** |
| `dev`, no-cache build | 31 s | **56 s** |
| `prod`, on disk | 2.21 GB | 2.21 GB |
| `prod`, content | 521,905,077 B | 521,904,846 B |
| `prod`, no-cache build | 31 s | 30 s |

`/ms-playwright` holds 269 MB (`chromium_headless_shell-1243`, `ffmpeg-1011`),
as research topic 3 measured in a container. One build each, so the times
carry a few seconds of noise. **Only aarch64 has been built**; CI's
`ubuntu-latest` is x86-64 and is the first build there.

**The prod image is unchanged in what it installs.** The two `prod` images
have identical `docker history` layer sizes and an identical `pip freeze`
(md5 `883fe398…`), `requirements.txt` is identical to `main`, and `python -c
"import playwright"` raises `ModuleNotFoundError`. **The 231-byte content
difference is the source copy:** `COPY . /app` carries the edited `Dockerfile`
and `requirements_dev.txt` (9,262 → 10,065 bytes together).

**Chromium launches.** A throwaway script (`sync_playwright()`, headless
launch, a `data:` URL with an inline script, a `pageerror` listener), not
committed:

- in `sg101-dev:after`: title set by the script, no page errors, Chromium
  `153.0.8010.12`;
- **under the bind mount**, after `docker compose build web` and `up -d
  --force-recreate web worker beat`: through `docker compose exec web` as
  root, with `/app` on Docker Desktop's `fakeowner` mount, and again as
  `-u sg101`;
- **mutation:** the same Dockerfile with the `playwright install` line removed
  (piped to `docker build -f -`, so the tree was not touched) fails it with
  `BrowserType.launch: Executable doesn't exist at
  /ms-playwright/chromium_headless_shell-1243/…`.

**Suite and gate:** 1,435 tests OK before (`docker compose exec web`), 1,435
OK after, and 1,435 OK under the deprecation gate as its own run. The only
`WARNING` lines are the suite's existing `email` log output, present before the
change too.

## Step 1 task 02 — the browser test base class and the upload modal test — DONE 2026-10-12

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step01/task-02-browser-test-base-and-upload-modal-test.code-task.md`.
Branch `post-box-vanilla`, on `2de1ffc0`.

**What was added.** `core/tests/browser.py`: `BrowserTestCase(StaticLiveServerTestCase)`,
tagged `browser`. It sets `DJANGO_ALLOW_ASYNC_UNSAFE` in `setUpClass` and puts
back whatever was there before; it holds one Chromium per class and a fresh
context and page per test. `login(user)` copies a `Client.force_login` session
cookie (`sg101_sessionid`) into the context. A `pageerror` listener fails the
test in a cleanup, naming each error. The class-level teardown is done with
`addClassCleanup`, so a failure partway through `setUpClass` still closes what
was opened. `news/tests/test_browser.py`: logged in on `news-submit`, clicking
`a.editor-upload` makes `#upload-modal` visible. `make test-browser` runs only
the tag. No settings module changed.

**Written test first.** Against a stub base class whose `login` did nothing,
the test failed with `Page.click: Timeout 30000ms exceeded`, waiting for the
Upload button: the anonymous request had redirected to the login page. With
the base class it passed in 0.78 s.

**Mutations, each run and reverted (`git checkout` on the template; the base
class restored from a copy and confirmed identical with `cmp`):**

| mutation | result |
|---|---|
| `foundation.min.js` tag removed from `v3/base.html` | **2 failures**: `Locator expected to be visible`, and the collector's `$(...).foundation is not a function` (thrown by `sg101.js`) |
| an inline `<script>throw new Error(…)</script>` after `sg101.js` | **1 failure**, the collector's, naming the error; the modal opened |
| the `addClassCleanup(cls._restore_async_unsafe)` line removed | the env check below reads `after 'true'` |

**The override does not leak.** A throwaway script ran the class through
Django's test runner inside the `web` container, reading the variable before
and after: unset → unset (`None`), and preset to `'preset'` → `'preset'`.

**Counts (`make`, in the dev stack):** `make test-browser` 1 test; `make test
t="--exclude-tag browser"` 1,435; `make test` **1,436**; `make
deprecation-gate` 1,436 OK. Its one non-`email` warning line, `Empty
recipient_list in send_mail`, appeared in task 01's gate run too. `make help`
lists `test-browser` under Development.

**Not yet measured: CI.** The test needs `ajax.googleapis.com` until jQuery is
self-hosted; CI's duration before and after is read on the push.

## Step 2 task 01 — hashed module imports in production's static storage — DONE 2026-10-12

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step02/task-01-hashed-module-imports.code-task.md`.
Branch `post-box-vanilla`, on `8110f467`.

**What changed.** `core/storage.py`: `ManifestStaticFilesStorage`, Django's
class with `support_js_module_import_aggregation = True`. It's a class
attribute that `HashedFilesMixin.__init__` reads, not a constructor argument,
so `STORAGES` `OPTIONS` can't set it; a subclass is the only way.
`production.py` names it. `core/tests/test_settings.py`'s
`test_static_files_are_served_from_a_manifest` now expects it.
`core/tests/test_storage.py` is new: 4 tests, run through `collectstatic`
itself with only the given tree collected into a temporary `STATIC_ROOT`.

**Found while exploring: Django rewrites an `import … from` or `export … from`
only when a semicolon ends it** (Django 5.2.17, `HashedFilesMixin`'s patterns
end `\s*;`). Measured through `collectstatic`:

| entry module | result |
|---|---|
| `import … from './c.js';`, `'../b.js';`, `export … from '../a.js';` | all three hashed, each naming a file that exists |
| `import { b } from '../b.js'` (no `;`), then other code | **left as `'../b.js'`; collectstatic succeeds.** Silent in production |
| the same, then `export { a } from '../a.js';` | the export's rewrite runs on across the line: `collectstatic` raises `ValueError: The file 'm/a.7fe5b7cbaa60.js' could not be found`, so the image build fails |

A first probe that called `post_process` directly showed the third row
writing `../a.7fe5b7cbaa60.7fe5b7cbaa60.js` silently. That was the probe
discarding the exceptions `post_process` yields, not what `collectstatic`
does. **Brian chose a standing real-tree test** over a semicolon lint or the
synthetic test alone: `test_the_site_modules_import_only_hashed_files`
collects `sg101/static/js/v3/` under the new storage. It fails if any relative
`from`/`import` specifier in a hashed module is unhashed or names a file that
wasn't written. Its specifier pattern is written independently of Django's,
so it finds the statements Django skips. **It has no imports to check until
step 2 task 02**; until then it asserts only that `js/v3/sg101.js` was
collected.

**Tests first.** With `STORAGE` pointed at Django's own class: the hashing
test failed (all three specifiers unhashed), the semicolon test found no
`missing` reason (nothing was rewritten to double-hash), and the production
test failed on the class name. The real-tree test passed (no imports yet).

**Mutations, each restored and confirmed identical with `cmp`:**

| mutation | result |
|---|---|
| `support_js_module_import_aggregation = False` | 2 failures: hashing test (unhashed list), and `ValueError not raised` in the build-fails test |
| `sg101/static/js/v3/zz_planted.js` with `import './sg101.js'` and no `;` | real-tree test fails: `('js/v3/zz_planted.408810aaea62.js', './sg101.js', 'unhashed')`; file deleted |
| the helper's `unhashed` branch removed | the missing-semicolon test fails (`[] != [… 'unhashed']`) |

**Production's own `collectstatic`:** `docker build --target prod` (the
Dockerfile runs it under `sg101.settings.production`) succeeded: `1120 static
files copied to '/app/static_root', 1120 post-processed`, and
`staticfiles.json` holds 1,120 entries. The image was removed afterwards.

**Suite and gate:** 1,440 OK each (1,436 + 4), the gate as its own run, no new
warnings.

**For task 02:** every `import`/`export … from` in the new modules must end in
a semicolon. The real-tree test will fail on any that doesn't.

## Step 2 task 02 — the post box as ES modules, on news submit — DONE 2026-10-12

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step02/task-02-post-box-modules.code-task.md`.
Branch `post-box-vanilla`, on `eb49bdf9`.

**What changed.**

- **Modules**, under `sg101/static/js/v3/`, no jQuery, every import ending in
  `;`:
  - `core/http.js`: `postForm` and `RequestError`. The design's `getJSON` is
    left until something calls it.
  - `post_box/editor.js`, `post_box.js` (entry), `preview.js`, `hot_link.js`
    and `uploads.js`.
  - Two small ones the design didn't name: `status.js` (show or hide a modal's
    callout) and `image_form.js` (the post-and-insert flow hot-link and upload
    share; `uploads.js` leaves it when multi-upload arrives).
- **`news/submit_news.html`** loads the entry module in place of
  `jquery.form.min.js` and `post_box.js`.
- **The shared templates are unchanged.** The modules hook onto the old ids
  and classes (`.v3-editor`, `#hot-link-form`, `#photo-status`…), so task 03
  has no leftover hooks to remove there.
- **Hot-link and upload insert at the caret**, on their own line.
- **One behaviour the design didn't name, Claude's call:** a textarea the
  member never focused reports its caret at 0 (a form re-shown with its
  text), so an image goes **at the end** there, as before (`trackCaret` in
  `editor.js`).
- **Preview's `alert()` is gone**; a failure shows in the panel.

**Brian decided 2026-10-12:**

1. **R10's server fix moved here from step 5.** `upload_ajax_v3` now puts
   every message in `error_msg`, as plain messages (not `as_text()` bullets),
   and its `form.save()` exception path logs and returns a generic sentence
   instead of `str(ex)`, mirroring `hotlink_image`. Without it `http.js` could
   only say "Bad Request". The old script reads `error_msg` too, so the other
   ten pages get the reasons now.
2. **CI's coverage runs with `--concurrency=greenlet,thread`** (`ci.yml`, with
   a comment).

**The coverage question, answered.** Measured locally (`coverage run
--source=core/tests,news/tests`, news browser tests):

- **Without the flag:** `core/tests/browser.py` 72%, missing 40–42 and 54–61,
  everything after the first Playwright call; `news/tests/test_browser.py`
  85%.
- **With `greenlet,thread`:** 95% and 100%. The two lines still missing (49,
  the preset-variable branch; 65, `self.fail`) genuinely don't run.
- **`thread` must stay listed:** with `greenlet` alone, `comments/views.py`
  under the browser tests read 29% against 37%, because the live server's
  thread went untraced.
- **CI's exact command** (coverage, `--concurrency=greenlet,thread`, under the
  gate) ran locally: 1,450 OK.

**Tests.** `news/tests/test_browser.py` now has 9 tests in two classes:

- `SubmitPostBoxTestCase`: the modal, bold, link (prompt answered), preview,
  preview's failure (session cookie cleared: the view's "only available to
  logged-in users" shows in the panel), hot-link at the caret, and hot-link
  into a never-focused box.
- `SubmitUploadTestCase`: local upload under a temporary `MEDIA_ROOT`; an
  upload at the caret, and a non-image whose reason shows.
- `user_photos/tests/test_upload_views.py` gained the disabled and non-image
  messages, and the 500 now asserts a generic message and a logged traceback.

**Written first, against the old script:** 5 of the 7 tests then written
passed, and both at-caret tests failed as they should (the image appended
after `second`). Two faults in my own tests surfaced on the way, both fixed:

- **The status callouts start out hidden, already holding "Success! …"**, so
  `to_contain_text('Success')` passed with nothing inserted. Every status
  assertion now also requires `to_be_visible()`.
- **The upload test's temporary `MEDIA_ROOT` lacked `user_photos/`**, so local
  upload raised `FileNotFoundError` (a 500). The class now creates it, as
  `user_photos/tests/test_storage.py` and `core/tests/images/test_real_images.py`
  do.

The three new view tests failed first on the old view, each for the reason
research topic 6 recorded.

**Mutations, each restored and confirmed identical with `cmp`:**

| mutation | caught by |
|---|---|
| `insertAtCursor` always appends | both at-caret tests |
| `X-Requested-With` not sent | 4 tests (hot-link and upload get 405) |
| `http.js` ignores `error_msg` | the non-image test (shows "Bad Request") |
| preview's failure sent to `alert()` | the preview-failure test |
| `upload_ajax_v3`'s form error back under `msg` | the view test and the browser test |
| never-focused check removed | **survived at first** (see below); then the never-focused test |

**The surviving mutation was a test that didn't reproduce the fault.** The
first version set the textarea's value from script, and Chromium then puts
the caret at the end, so "use the selection" and "append" agreed. Rewritten to
re-show the form from the server (submitted without a title through
`form.submit()`, which skips the browser's `required` check), where the caret
really is 0. A first version waited with `wait_for_load_state()`, which
returned on the old page's finished load. The Hot-link click then landed on
the page being navigated away from, so the new page had no active post box;
the mutation run showed the error "Cannot read properties of null". It now
waits inside `expect_navigation()`. **Passed 5 of 5 plain; failed 3 of 3
mutated, with the image at the top**, which is the fault itself.

**A look at the page** (a throwaway browser test, not committed; screenshots
in the session scratchpad): at 360 px and 1280 px, news submit loads the six
modules and **no `jquery.form.min.js`**, the console is empty, the desktop
layout is unchanged, and the preview modal opens at phone width.

**Suite and gate:** 1,450 OK each (1,440 + 2 view tests + 8 browser tests), as
separate runs.

**Two fixes to the shared modals from Brian's review** (`core/v3/post_box_modals.html`,
so every post box page gets them):

- **The hot-link field's placeholder is `https://`**, not `http://`.
- **The help's nested-list example now nests.** Python-Markdown nests a list
  item only when it is indented **4 spaces**. The example used 3, so it
  rendered as one flat list, on jaguar too. Measured with `site_markup`: 3
  spaces flat, 4 nested; 2-space bullets flat, 4-space nested. The example
  now uses 4 spaces and says "if you indent 4 spaces", and rendered from the
  template it nests. **Left alone, deliberately:** making 2- and 3-space
  nesting work would take a third-party extension, and since `Post.html` is
  rendered at save it would also need a data migration. Also left alone: the
  example's bulleted and numbered lists, pasted together, merge into one
  `<ul>`, because Python-Markdown doesn't start a new list on a change of type
  without `sane_lists`.

## Step 2 task 03 — every post box on the modules, the old script deleted — DONE 2026-10-14 (`0d7024fa`)

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step02/task-03-post-box-rollout.code-task.md`.
Branch `post-box-vanilla`, on `03c770cd`; committed `0d7024fa`, after
`758b2747` (the separate dev settings change below).

**Re-measured first, and the lists match the task file:** `grep -rl
'js/v3/post_box.js' . --include='*.html'` named 10 templates (the task's 11
less news submit), and `jquery.form` named 14 (those 10 plus the four forum
templates).

**What changed.**

- **The ten pages** (`bio/edit_profile`, `contests/contest_detail`,
  `downloads/add`, `downloads/download_detail`, `gcalendar/event`,
  `messages/compose`, `messages/view_message`, `news/story`,
  `polls/poll_detail`, `potd/view`): the `jquery.form.min.js` and
  `js/v3/post_box.js` tags became the one entry `<script type="module">`, at
  the same place and indentation. Nothing else on them moved.
- **`sg101/static/js/v3/post_box.js` is deleted.** `static/js/jquery.form.min.js`
  stays (it's in the top-level `static/`, not `sg101/static/`).
- **The shared templates had no hooks used only by the old script**, as task
  02 recorded. **Brian chose to remove two pieces of dead markup**: the
  commented-out `tabs-panel` line in `core/v3/post_box.html`, and the empty
  `#photo-upload-progress` div in `core/v3/post_box_modals.html`.

**`#photo-upload-progress` isn't unreferenced, as I first claimed.** Brian
found it in `static/js/markitup/sets/markdown/set.js:129`, my search having
covered `sg101/static` only. markItUp uses the div as its switch: if it's
there, markItUp calls `ajaxForm` on `#photo-upload-form` and inserts into
`#id_body`. The removal still stands. markItUp is loaded (the `markitup`
bundle in `base.py`) only by the four forum templates, and by
`comments/markdown_preview.html` for its CSS. None of them includes the v3
modals; their upload form is `user_photos/image_forms.html`, which keeps its
div. On a v3 page the div could only have woken markItUp's handler.

**For step 8: the forum pages' jQuery Form isn't dead.** The task file's
"only `post_box.js` calls jQuery Form" was measured over `sg101/static/js`.
Across both static trees, the one non-minified caller left is markItUp's
`set.js` (`ajaxForm`), on the forum pages.

**Test.** `bio/tests/test_browser.py`, `EditProfilePostBoxTestCase`: with
both boxes holding `first\nsecond` and the caret after `first` in one box, a
hot-link from that box's button puts the image there, on its own line at the
caret, and leaves the other box unchanged. One test for the signature (the
second box) and one for `profile_text`. Hot-link only: the active post box is
chosen in the entry module before either form posts, and upload at the caret
is already covered on news submit.

- **Against the old script:** both failed at the at-caret assertion, with the
  image in the right box but appended (`first\nsecond\n![image](…)`).
- **After the switch:** both pass.
- **Mutation:** the entry module set `active` to the page's first
  `.v3-editor textarea` instead of the clicked one. The signature test failed
  (signature unchanged, the image in `profile_text`) and the `profile_text`
  test passed, which is right, since it can't tell the two apart. Restored,
  byte-identical (`shasum`, and an empty `git diff`).

**Production hashes the imports.** `collectstatic` under
`sg101.settings.production` with `SECRET_KEY=build-time-only`, as the
Dockerfile runs it, but with `STATIC_ROOT` overridden to a temporary directory
in the web container (production's `STATIC_ROOT` is inside the bind-mounted
tree). 1,127 manifest entries. Every import in the eight hashed modules names
a hashed file that exists, e.g. `post_box.0fd555f9fd06.js` imports
`./editor.909edb7e6c35.js`, `./hot_link.455fe229c2b3.js`,
`./preview.f39fddda5085.js` and `./uploads.c4e8cbd18d9b.js`, and
`image_form.js` and `preview.js` import `../core/http.f3b4cba2538b.js`. No
`js/v3/post_box.*.js` was collected.

**Suite and gate:** 1,452 OK each (1,450 + the 2 new tests), as separate
runs. `core/tests/test_static.py` passes, so no template names a missing
static file. `make test-browser`: 11 OK.

**A news story can't show the comment form any more** (Brian, during the
walk). `news/story.html` renders it, and loads the post box, only for
`story.version == 0` with `can_comment_on` (comments allowed, under 30 days
old); later stories comment in a forum topic. The dev database's newest
version-0 story is from 2015-11-27 (989 in all), so the branch is
unreachable. The switch there is kept, so no page names the deleted script.
**The walk uses POTD's comment form instead**, the same
`{% render_comment_form_v3 %}`.

**The manual walk (Brian, 2026-10-14)**, on the dev stack with
`USER_PHOTOS_LOCAL_UPLOAD=True`: news submit, profile edit (both boxes),
message compose and POTD's comment form, at phone and desktop widths. Toolbar,
preview, hot-link and upload work on each, and the console shows nothing new.

- **Two console messages on every modal are Foundation's, and pre-existing.**
  Chrome refuses Reveal's `aria-hidden="true"` on `<body>` as a modal opens
  (an error), and on `.reveal-overlay`, which holds the modal Reveal then
  focuses (a warning). Both are in the vendored `foundation.min.js`
  (`_makeOverlay`, and `open`'s `t("body")…attr("aria-hidden", …)`); the post
  box modules set neither `aria-hidden` nor focus. **Brian put the fix in
  step 3** (`implementation/plan.md`, step 3 guidance), which already patches
  `foundation.min.js`.
- **Network, spot-checked on compose by a headless probe** at 375 and 1280
  px, logged in through a session made directly (so `last_login` was left
  alone) and deleted afterwards: all eight modules 200, no request for
  `jquery.form.min.js` or the old `v3/post_box.js`, no page errors. The only
  non-2xx is a 404 for a sidebar POTD thumbnail missing from dev's `media/`.

**Step 2 is complete. Steps 1 and 2 are deployed** (2026-10-14). `main`
merged into `post-box-vanilla` (`3244bed3`), CI green there, and `main`
fast-forwarded to it, CI green again. Brian deployed with `git pull` and
`make prod-up` (no migrations), and the live post box works.

**Separate change, its own commit:** `sg101/settings/dev.py` reads
`USER_PHOTOS_LOCAL_UPLOAD` from the environment (default `False`;
production pins it `False`), and `.env.example` documents it. Before that it
was a constant, and `.env` couldn't turn it on.

## Step 3 task 01 — jQuery 3.7.1 and jQuery UI 1.13.3, served from the site — DONE 2026-10-15 (`bea6525f`)

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step03/task-01-self-hosted-jquery-3.code-task.md`.
Branch `jquery-3`, on `8f282a3c` (the step's task files); committed `bea6525f`.

**What changed.**

- **`sg101/static/js/vendor/`** (new): `jquery-3.7.1.min.js`, and
  `jquery-ui-1.13.3/` holding `jquery-ui.min.js`, the `redmond` theme's
  `jquery-ui.min.css` and the 13 images it names, all from code.jquery.com.
  The two `.js` files' SRI hashes both appear on releases.jquery.com
  (`sha256-/JqT3SQf…` and `sha256-sw0iNNXm…`). `README.md` lists each file's
  version, source and SHA-256 (16 rows, rechecked against the files), and the
  Foundation edit.
- **`v3/base.html`** loads jQuery from `{% static %}`. **`settings/base.py`**:
  both `jquery-ui` entries name the local files. The old design's `jquery`
  1.11.1 entry is unchanged.
- **`foundation.min.js`**: `(window).load(function` → `(window).on("load",function`,
  the one occurrence. **`comments.js`**: `.size()` → `.length`.
- The two browser-test docstrings that said the tests need Google's CDN are
  shortened to their first line.

**The vendored Foundation JavaScript is 6.2.0, not 6.3.1.** The design, the
research, the plan and both task files said 6.3.1. The file reports
`Foundation.version` `"6.2.0"`, was last changed 2016-03-03 ("Update to
Foundation 6.2", `4b6639d5`), and its SHA-256 (`a34cbbdb…53813`) equals
`foundation-sites@6.2.0`'s `dist/foundation.min.js` from jsDelivr. 6.2.1–6.2.4
don't match. Only the Sass is 6.3.1 (`sg101/package.json`). Research topic 8's
fixes still hold, since its probe ran against this file. Corrected in design
§4.3 and task 02's Background (whose 6.9.0 comparison needs the right base),
and recorded in the vendor README. **Then everywhere else, on Brian's call**
(2026-10-15): edited in place in the design (overview, R3, R7, both diagrams,
Appendix A and D), `summary.md`, `research/research-plan.md` and task 01's file.
The records (`rough-idea.md`, `idea-honing.md`, research topics 7 and 8) keep
their text with a dated correction beside it. Research topic 7's CSS comparison
is unaffected, because it compares Sass.

**Tests.** All browser tests, using `BrowserTestCase`, which also fails a test
on any uncaught page error.

| Test | Today's tree (2.2.4, UI 1.11.0) | After | Mutation, and what it showed |
|---|---|---|---|
| `news` `SubmitJQueryTestCase.test_page_runs_jquery_3_7_1` | **fails**, `'2.2.4' != '3.7.1'` | passes | (the red run) |
| `news` `SubmitJQueryTestCase.test_page_requests_nothing_from_googles_cdn` | **fails**, lists Google's 2.2.4 URL | passes | (the red run) |
| `news` `SubmitPostBoxTestCase.test_upload_button_opens_the_upload_modal` (step 1's) | passes | passes | Foundation patch reverted: modal not visible, and an uncaught page error |
| `bio` `EditProfileDatepickerTestCase` (new) | passes | passes | 1.11.0 still passes (research predicted it). A `beforeShow` that moves the widget to (0, 0): fails, top −743 against the field's 379 |
| `bio` `MemberSearchAutocompleteTestCase` (new) | passes | passes | `jquery-ui` JS back to Google's 1.11.0: fails, menu top 0 against 519.5, and `r.getClientRects is not a function`, research's fault exactly |
| `polls` `PollCommentTestCase` (new file) | — | passes | `.size()` put back: fails, no `1.`, and `$(...).size is not a function` |

Each mutated file was restored from a copy and `cmp` showed it byte-identical.
The placement tests assert the widget's top within 5 px of the field's bottom,
and left edges within 5 px.

**The comment test is on a poll, not a news story** as the task file said.
News stories take comments only at `version == 0`; current stories are
`NEWS_VERSION = 2` and discuss in a forum topic, so a new story renders no
comment form. `comments.js` also runs on downloads, POTD and contests. A
browser test replaced the task's manual comment on dev, so nothing was written
to the dev database.

**Old-design forum pages, on dev.** A headless probe logged in through a
session made directly and deleted afterwards (checked), and loaded `topic`,
`new_topic`, `new_post` and `edit_post`. Each ran jQuery 1.11.1 with jQuery UI
1.13.3, and **no page error** on any. The only non-2xx responses were dev
`media/` files (two avatars, one POTD thumbnail). The probe's first run named
Django's `ModelBackend` in the session, not the site's
`accounts.backends.CaseInsensitiveModelBackend`, so the three posting pages
redirected to login and weren't checked. Fixed and re-run; the figures above
are from that run.

**Production-style `collectstatic`**, under `sg101.settings.production` with
`STATIC_ROOT` overridden to a temporary directory in a throwaway container:
succeeds. All three vendored files and `foundation.min.js` get hashed names,
and all 13 image `url()`s in the hashed theme CSS are rewritten to hashed names
that exist.

**Suite and gate**, as separate runs: 1457 tests OK each. The two `celery`
`ERROR` log lines in both are tests that make SMTP refuse on purpose.

**Brian's manual check on dev (2026-10-15): looks good.** Two things it
turned up, neither from this change:

- **The home page slideshow is empty on dev.** `{% slideshow_images %}` reads
  `MEDIA_ROOT/slideshow/`, which dev's `media/` lacks (git-ignored; production's
  copy is only on leopard). Five numbered placeholders were generated into dev's
  `media/slideshow/`. Dev's cache is `LocMemCache`, per process, so clearing the
  `home_slideshow` fragment from `manage.py shell` does nothing; restarting
  `web` empties it.
- **Orbit (the phone-width banner) shows nothing if the page loads at desktop
  width and the window is then narrowed. Not a regression.** Measured headless,
  each way on jQuery 3.7.1 and with the request swapped for Google's 2.2.4:
  loaded at 375 px, both show the logo, advance to the second slide within
  6 s, and raise no error. Loaded at 1280 px and narrowed to 375, both leave
  `.orbit-container` at `height: 0px` and the slides at `max-height: 0px`,
  still rotating. The banner is `hide-for-medium`, so Orbit initialises hidden,
  measures 0, and doesn't re-measure. A phone loads at phone width, so visitors
  don't meet it. To check Orbit by hand, narrow the window *then* reload.
  Not fixed; it's Foundation 6.2.0's behaviour.
  **Correction (2026-11-04):** "visitors don't meet it" overlooks a phone
  turned from landscape (usually 640 px or wider, medium) to portrait. That is
  inferred, not seen. The fix is plan step 13.

**Not done here:** the manual walk of the menus, Orbit and Cycle (task 03),
and Reveal's `aria-hidden` (task 02).

## Step 3 task 02 — Reveal stops hiding the open modal from assistive technology — DONE 2026-10-16 (`1fdb2e58`)

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step03/task-02-reveal-aria-hidden.code-task.md`.
Branch `jquery-3`, on `f8939e80`; committed `1fdb2e58`.

**The three measurements.**

1. **Foundation 6.3.0 already removed both settings, and 6.9.0 has neither.**
   `js/foundation.reveal.js` from jsDelivr for 6.2.0, 6.3.0, 6.3.1 and
   6.4–6.9: from 6.3.0 on, `_makeOverlay` creates the overlay with no
   `aria-hidden`, `open` doesn't touch `<body>`'s, and `close` leaves `<body>`
   alone. No version adds `aria-modal` or `inert`. 6.3.0's only addition was a
   shared focus trap (`Keyboard.trapFocus`). Our 6.2.0 already keeps Tab inside
   an open modal with its own `tab_forward`/`tab_backward`.
2. **What browsers do with `aria-hidden` on `<body>`.** The ARIA editor's
   draft (`w3c.github.io/aria/#aria-hidden`, read 2026-10-15): authors MUST NOT
   use it on `html` or `body`, and user agents MUST NOT expose the hidden state
   there. `aria-hidden="false"` is now a synonym of unset. Chrome refuses it,
   which is the error we saw. Firefox fixed it in Bugzilla 1880578 (Firefox
   139), and WebKit in bug 269523 (2024). **The Firefox and WebKit rows come from
   their bug trackers, not a measurement:** the installed Playwright has no
   `page.accessibility`, and only Chrome's tree is reachable, over CDP. So the
   setting does nothing on current browsers. On older ones it hides the whole
   page, the open modal included.
3. **The overlay doesn't need hiding.** It's an empty `div` holding only the
   modal, so hiding it can only hide the modal. Chrome refuses that too,
   because focus is inside. `inert` would be new behaviour, not a replacement.

**Measured in Chrome before the change** (dev, news submit, upload modal,
probe logged in through a session made and deleted for it): on open, `<body>`
is `aria-hidden="true"` and the modal's ancestors with `aria-hidden="true"`
are the overlay and `<body>`. Chrome's accessibility tree (CDP
`Accessibility.getFullAXTree`) shows both refused: the dialog not ignored,
and 1,255 of 1,332 nodes exposed, the page behind included. Both console
messages appear. After close, `<body>` is left with `aria-hidden="false"`.

**Brian chose option A** (2026-10-15): do what Foundation 6.3.0 did, no
`aria-modal` (B) and no `inert` (C), as the smallest hand edit that matches
upstream and meets the requirement.

**What changed.**

- **`foundation.min.js`**, three edits, each checked to occur once: the
  overlay's `.attr({tabindex:-1,"aria-hidden":!0})` → `.attr({tabindex:-1})`;
  `open`'s `<body>` `.attr("aria-hidden",…)` removed; `close`'s
  `t("body").attr({"aria-hidden":!1,tabindex:""})` → `.attr({tabindex:""})`.
  `tabindex` is left as 6.2.0 has it.
- **Vendor README** records them next to task 01's patch.
- **Two browser tests** in `news` `SubmitPostBoxTestCase`:
  `test_an_open_modal_is_not_hidden_from_assistive_technology` (no ancestor of
  the open upload modal has `aria-hidden="true"`), and
  `test_closing_a_modal_leaves_body_as_it_was` (`<body>`'s `aria-hidden` after
  close equals before). The second closes with the modal's close button.
  Escape pressed straight after opening arrives before Reveal binds its key
  handler (in a `setTimeout`), so the modal stays open.

**Tests, red then green, and the mutations.** Before the change: the first
failed with `['DIV', 'BODY']`, the second with `'false' != None`. After it,
both pass. Each of Reveal's settings put back alone, restored from a copy and
`cmp`-checked after each:

| Put back | Fails |
|---|---|
| `<body>` `aria-hidden` on open | both: `['BODY']`, and `'true' != None` (nothing resets it on close any more) |
| the overlay's `aria-hidden` | the first: `['DIV']` |
| `<body>` `aria-hidden="false"` on close | the second: `'false' != None` |

**A console assertion was written and removed, because it couldn't fail.** The
first test also asserted that no console message mentions `aria-hidden`. With
the two assertions swapped and the `<body>` setting put back, it passed. The
DOM assertion caught the mutation. Measured on the unpatched file: with the
modal open 2.5 s, Chrome logs **nothing**; both messages appear only once
something requests the accessibility tree (the probe's CDP call; in a person's
browser, DevTools or assistive technology). A headless test never does, so the
test checks the attributes, and a comment says why. **The message check is
the probe's instead.** After the change, with the tree requested, no console
message at all, `<body>` has no `aria-hidden` before, during or after, no
ancestor of the open modal is hidden, and the dialog is exposed.

**Suite and gate**, as separate runs, before the follow-up below: 1459 tests OK each (18 browser tests).

**Found, not fixed: the upload dialog's accessible name is `""`**, a
Font Awesome glyph. Reveal sets `aria-labelledby` to its opening link, whose
only content is the icon. The other modals weren't checked. Not in this
task's scope.

**Then a third `aria-hidden`, found by Brian on dev (2026-10-16): closing a
modal with the mouse.** Chrome's console: `Blocked aria-hidden on an element
because its descendant retained focus`, focus on `<button.button>`, ancestor
`div.small.reveal#preview-modal`. `close` ends by marking the modal itself
`aria-hidden="true"`. 6.2.0 moves focus back to the opening link only for
Escape and Enter. A mouse click leaves it on the button inside. Measured
with the probe (preview modal, accessibility tree requested), identical on
task 01's committed file and on task 02's change, so **it predates this task**:

| Closed by | Focus after | Chrome |
|---|---|---|
| mouse click on "Close" | lost to `<body>` | the warning |
| Enter on "Close" | the Preview link | nothing |
| Escape | the Preview link | nothing |

Upstream, 6.4.0 added `this.$anchor.focus()` at the end of `close`, and 6.5.0
made it `this.$activeAnchor`, recorded in `open` as the focused opening link,
else all of them. **Brian chose the 6.5.0 port** (option 1 of three; the
others were 6.4.0's version, which on profile edit's two shared-modal post
boxes ends on the wrong one, and leaving it). Two more edits to
`foundation.min.js`: `open` records `$activeAnchor` first; `close` ends with
`this.$activeAnchor.focus()`. With an overlay, `close`'s hide finishes after
it returns, so focus moves before `aria-hidden` is set. README records both.

**Test:** `bio` `EditProfilePostBoxTestCase.test_closing_a_modal_by_mouse_returns_focus_to_the_link_that_opened_it`:
open the preview from the **first** post box, close it with a mouse click on
"Close", and that box's Preview link is focused. Red before (`Locator
expected to be focused`), green after. **The first box, not the second as
first written:** `$anchor` holds both links in page order, and focusing each
in turn ends on the second. So the second box's link would pass with 6.4.0's
version too. Mutations, each restored and `cmp`-checked: the `focus()` call
removed, fails; `this.$anchor.focus()` (6.4.0), fails.

**Probe after the change:** all three close paths leave focus on the Preview
link with no message, and each of the four post box modals (hot-link, upload,
preview, help) closed with its × returns focus to its own link with no message.

Suite and gate after: 1460 OK each (19 browser tests).

**Left for task 03:** every post box modal opened and closed by hand with the
console open. The fix is in Reveal itself, so it reaches every modal.

## Step 3 task 03 — the jQuery 3 walk, two more Foundation fixes, the menu icon a button — DONE 2026-10-17

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step03/task-03-jquery-3-walk-and-ship.code-task.md`.
Branch `jquery-3`, on `89239ee7`.

**The walk, by a headless probe** on the dev stack at 375 × 812 and 1280 ×
900, each width loaded at that width. It logged in as a fixed user (pk 2)
through a session made directly and deleted afterwards (`last_login`
unchanged, checked), and hid the dev debug toolbar, whose `#djDebugRoot`
sits over the phone menu and takes its clicks. A snapshot was taken first
(`sg101-20261017-144908-before-jquery3-walk.dump`). The comments it posted
were deleted at the end, and a count afterwards found none.

| Checked | Result |
|---|---|
| `jQuery.fn.jquery`, and requests to `googleapis.com` | `3.7.1`, none, at both widths |
| Cycle, home page | advances (placeholder 4 → 5), both widths |
| Orbit, loaded at 375 | 94.7 px high, rotates on its own, next button works |
| Dropdowns, 1280 | Forums opens on hover and closes on leave; Site → Polls navigates |
| Drilldown, 375 | the icon opens the menu; Surf Music, Back, then Site → Polls navigate. **A page error on the icon tap**, below |
| Comment on a download (985) and on the POTD | posted and numbered, both widths. Dev has no open poll; `PollCommentTestCase` covers polls |
| Post box modals: hot-link, upload, preview, help, closed with ×; preview also with its Close button and Escape; news submit, and both boxes of profile edit | with Chrome's accessibility tree requested (CDP), no ancestor of an open modal `aria-hidden`, `<body>`'s `aria-hidden` unchanged after close, no console message. **Escape on profile edit's first box returned focus to the second box's link**, below |

The only console errors were 404s for files dev's `media/` lacks (the probe
reported every other 4xx response separately, and there were none). The
probe's `#medium-menu` visibility check read false at both widths because
that box is 0 px high (its children float); the links in it are visible.

**1. The phone menu icon raised `Syntax error, unrecognized expression: #` on
every tap, on jQuery 3 only.** Swapping in Google's 2.2.4 removed it. The
icon was `<span class="menu-icon dark" data-toggle>`, the markup 6.2.0's docs
show, and 6.2.0's `[data-toggle]` click handler built `"#" + ""`. jQuery 2's
quick-ID regex takes `#` as an empty ID (`#([\w-]*)`), jQuery 3's needs a
character (`#([\w-]+)`), so it goes to the selector engine, which throws. The
menu still opened, because ResponsiveToggle binds the icon itself. Foundation
6.3.0 added the guard. The file's eleven other `"#"+…` selectors are in
plugins no template uses (accordion, tabs, slider, sticky, Abide's
`equalto`, `data-toggle-focus`, tab bar).

**2. Task 02's focus port was incomplete.** 6.2.0's three keyboard handlers
(Escape on the window, Escape on the modal, Enter on a `[data-close]` button,
from a `setTimeout(…, 1)`) each focus `$anchor` after `close` has focused
`$activeAnchor`, so on profile edit focus ends on the last box's link. A
focus trail measured it on the unpatched file: Enter, box 1 then box 2 15 ms
later; Escape, box 1 then box 2 in the same millisecond. 6.4.0 had removed
all three when it put the focus call into `close`; task 02 ported only that
half. News submit, with one box, never showed it.

**Brian chose (2026-10-17): both upstream ports, and the template change as
well**, then also the icon as a `<button>`, which it should have been: a
`<span>` takes no keyboard focus, so a keyboard user at phone width couldn't
open the menu at all.

**What changed.**

- **`foundation.min.js`**, four edits, each checked for its occurrence count
  (1, 2, 1): the `[data-toggle]` guard; the `$anchor.focus()` dropped from
  both Escape handlers; the Enter-on-close `setTimeout` branch → `||`. 6.4.0
  deleted the modal's whole keydown handler, which 6.3.0's
  `Keyboard.trapFocus` had replaced; 6.2.0 has no `trapFocus`, and that
  handler holds its Tab trap, so only the focus moves went. Vendor README
  records them.
- **`v3/base.html`**: `<button class="menu-icon dark" type="button"
  data-toggle="medium-menu" aria-label="Menu">`. The value is what
  Foundation 6.9.0's docs ask for, and 6.9.0's ResponsiveToggle accepts it
  or empty. With it, the triggers handler finds `#medium-menu`, which has no
  `toggle.zf.trigger` handler, and does nothing. **Unchanged look, measured:**
  the same box (20 × 16 at 8, 271), the same computed padding, border,
  background and display (Foundation's global `button` reset is in the built
  CSS), and the menu bar's screenshots are byte-identical. No Sass changed.

**Tests**, red before and green after:

| Test | Before |
|---|---|
| `core` `PhoneMenuTestCase.test_tapping_the_menu_icon_opens_the_menu` (new file) | fails: the `#` page error |
| `…test_an_empty_data_toggle_raises_no_error` (clicks an injected bare `data-toggle`) | added once the template named the menu, so the guard has its own test |
| `…test_the_menu_icon_opens_the_menu_from_the_keyboard` | fails: the span isn't focusable |
| `bio` `EditProfilePostBoxTestCase.test_closing_a_modal_with_escape_…` | fails: focus on box 2 |
| `…test_escape_with_focus_outside_the_modal_…` | (written for the mutation below) |
| `…test_closing_a_modal_with_enter_…` | **passed at first, and couldn't fail**: `to_be_focused` checked before 6.2.0's 1 ms timer moved focus. Now waits for a timer queued after it; fails |

Mutations, each alone, restored from a copy and `cmp`-checked:

| Put back | Fails |
|---|---|
| no `[data-toggle]` guard | the empty `data-toggle` test (`#` page error) |
| `$anchor.focus()` in the modal's Escape handler | the Escape test |
| `$anchor.focus()` in the window's Escape handler | **nothing at first**: with focus inside, the modal's handler closes first, and `close` unbinds the window's before the key bubbles to it. The focus-outside test, added for it, fails |
| the Enter `setTimeout` | the Enter test |
| the icon a `<span>` | the keyboard test |
| bare `data-toggle` in the template | **nothing, and by design**: with the guard, bare and named behave the same |

**The probe again after the change:** every row passes but the 404s and the
0-height box above, and Escape on profile edit's first box returns focus to
its own link.

**Suite and gate**, as separate runs: 1466 tests OK each. `make test-browser`:
25 OK.

**Brian's hand check on dev (2026-10-17): works** — at phone width, Tab to
the menu icon and Enter opens the menu; on profile edit, Escape on the first
box's preview returns focus to its own link.

**Step 3 is complete and deployed** (2026-10-17). `main` merged into
`jquery-3` (`609896c6`), CI green there, and `main` fast-forwarded to it, CI
green again. Brian deployed with `git pull` and `make prod-up` (no
migrations), and the live menu and post box modals work.

- **Console errors on Brian's first live load, gone after a hard refresh.**
  The text wasn't kept. Measured afterwards: the HTML is `cf-cache-status:
  DYNAMIC` with no `Cache-Control`, `Last-Modified` or `ETag`, every script
  and stylesheet it names is content-hashed and 200, and the live
  `foundation.min.f1df7c78409f.js` is the committed file (its hash, and it
  holds the `[data-toggle]` guard). So a fresh load can't pair new HTML with
  old assets. Most likely a page held from before the deploy (an open tab, or
  the back/forward cache). Not reproduced.

## Step 4 task 01 — the smiley picker modal and its toolbar button — DONE 2026-10-17

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step04/task-01-smiley-picker-modal.code-task.md`.
Branch `smileys`, on `cea6761d` (the step's task files).

**Brian's decisions (2026-10-17):** render the picker into the page rather
than fetch it on open (the task file's Background holds the measurements);
**the icon is ☺** (U+263A with U+FE0E, candidate B of three screenshotted at
375 px: the site's `smile.gif`, ☺, Foundation's `fi-like`); and test the two
shared templates directly, plus one page in a browser, rather than every page
that includes the modals.

**What changed.**

- **`{% smiley_picker %}`** in `smiley/templatetags/smiley_tags.py`, beside
  `smiley_farm`: `get_smilies()` then `get_smilies(extra=True)`, into
  `smiley/smiley_picker.html`. Each smiley is `<button type="button"
  data-code>` around `<img loading="lazy" alt="code" title="title code">`,
  the code escaped by autoescaping.
- **`#smiley-modal`** in `post_box_modals.html` (which now loads
  `smiley_tags`), built like the help modal: `small reveal modal-scrollable`,
  ×, and a **Done** button. Done has no `aria-label`, so its name is its text.
- **The toolbar button**, before hot-link: `<a class="editor-smiley"
  data-open="smiley-modal" aria-label="Smileys">` around `<span
  class="size-21">☺︎</span>`. Shown on small screens. No Sass changed.

**Tests**, all red first (the tag didn't exist; no button; no modal):

| Test | Asserts |
|---|---|
| `smiley` `SmileyPickerTestCase` (new file; the app had no tests) | the exact button order is the main set then the extras; one button per smiley; every image lazy with alt text; a code `:"<&:`, created for the test since no real code holds those characters, renders `data-code=":&quot;&lt;&amp;:"` |
| `core` `PostBoxTestCase.test_toolbar_has_a_smiley_button_shown_on_small_screens` | opens `smiley-modal`, named "Smileys", no `hide-for-small-only` |
| `core` `PostBoxModalsTestCase` (new) | the include holds `#smiley-modal` with the picker and a Done button that closes |
| `news` `SubmitSmileyPickerTestCase` (browser) | the button opens the modal with every smiley; Done closes it |

The smiley tests clear the cache in `setUp`: `get_smilies` caches for an hour
and the test `LocMemCache` outlives a test. The first core test class was
written under the name of an existing `PostBoxTestCase` further down the same
file, which shadowed it, so its tests never ran; caught by the run count, and
merged into the existing class.

**The order test first classified codes as main or extra, and failed on real
data: `:lol:` is two rows**, main "LOL" (pk 13) and extra "Laughing" (pk 30),
in the fixture and on dev. It now compares the whole sequence. Below for what
the duplicate does.

Mutations, each alone, restored from a copy and `cmp`-checked; all ten caught:

| Mutation | Fails |
|---|---|
| extras first | order |
| extras dropped | order, one-button, lazy, browser |
| `{{ s.code\|safe }}` | escaping |
| no `loading="lazy"` | lazy |
| no `alt` | lazy |
| button `hide-for-small-only` | toolbar |
| button without `data-open` | toolbar, browser |
| button without `aria-label` | toolbar |
| no `{% smiley_picker %}` in the modal | modal include, browser |
| Done relabelled | modal include, browser |

**On dev, by a headless probe** (session made and deleted, toolbar hidden as
in step 3 task 03): at 375 and 1280, **0 smiley image requests before the
modal opens and 85 after**, no page errors. The toolbar's six buttons fit at
375. At phone width Reveal shows a `small` modal full-screen. A few blank
cells in the screenshots aren't missing files (none is, checked against
`MEDIA_ROOT`); probably animated GIFs on a blank frame, not confirmed.

**The duplicate `:lol:`, fixed in the data by Brian (2026-10-17).**
`get_smiley_regexes` builds one regex per row and the first match wins, so
`:lol:` rendered as "Laughing" (`icon_lol.gif`), measured through
`site_markup` on dev, and the main set's "LOL" image was never shown. Brian
changed Laughing's code to `:laugh:` in the admin on dev and production.
Posts saved before keep the HTML they were rendered with. The `smilies.json`
fixture is changed to match.

**Then: nothing cleared the smiley caches on an admin edit**, so production
kept the old regexes in Redis for up to an hour. Brian asked for it here.
`smiley/models.py` lists the manager's five keys in `CACHE_KEYS`
(`smiley_map`, `smileys`, `smileys_extra`, `smiley_regexes_rel`,
`smiley_regexes_abs`; nothing else holds smiley data past one call, since
`SiteMarkup` and `SmilifyHtml` are built per use), and `post_save` and
`post_delete` receivers delete them. The admin's bulk delete still sends
`post_delete` per row. `smiley` `SmileyCacheTestCase` (new): one test per
cached view, each caching it, editing a smiley and seeing the edit, plus a
delete. All six red first; **the delete test passed at first and couldn't
fail**: `delete()` sets `pk` to `None`, so it checked `None` was absent. It
keeps the pk first now. Mutations: each key dropped from the list, each
receiver removed; all seven caught.

**Brian's review of the look (2026-10-17):** a "More smileys" heading before
the extras (of a rule or a heading, mocked up at both widths), space above
Done, and padding round each smiley. The tag now passes `main` and `extra`
separately. Sass in `_sg101.scss`: `.smiley-picker` (1 rem below, buttons
0.25 rem × 0.5 rem padding and `cursor: pointer`, since Foundation's button
reset leaves the arrow) and `.smiley-picker-heading`. **Then hover and pressed
states**, Brian's request: Foundation's global reset strips a bare `<button>`
of every visual cue, so a click showed nothing. `:hover` is `$light-gray`
(#e6e6e6), `:active` `$medium-gray` (#cacaca); screenshotted at rest, hovered,
pressed and keyboard-focused (Chrome's focus ring, `outline: auto`; Foundation
removes the outline only after mouse input). **A rebuild of the
unchanged Sass reproduced the committed `main.min.css` byte for byte first;**
after each change the built file differs from the committed one only by the new `.smiley-picker` rules.
Test: `test_the_extras_are_headed_more_smileys`, red first; mutations
(heading removed, heading above the main set) both caught. The later
screenshots show images in the cells that were blank before, so those were
animated GIFs on a blank frame.

**Suite and gate**, as separate runs: 1480 tests OK each.

## Step 4 task 02 — clicking a smiley inserts it; the picker non-modal and draggable — DONE 2026-10-18

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step04/task-02-smileys-module.code-task.md`.
Branch `smileys`, on `3d737781`.

**What changed.**

- **`editor.js`**: `insertAtCursor(…, { padded })`, beside `ownLine`. A space
  goes before the code unless it starts the text or follows whitespace, and
  after unless it ends the text or whitespace follows; the caret ends after
  the trailing space, so the next smiley lands after it.
- **`post_box/smileys.js`** (new): a click on a `[data-code]` button inserts
  that code, padded, into the active post box. Focus stays on the picker.
  Dragging by the title (`.smiley-modal-title`) uses pointer events to set the
  modal's `top` and `left`, only at Foundation's medium breakpoint and up
  (`matchMedia('(min-width: 40em)')`, checked as each drag starts). The title
  can't leave the window vertically, and at least 100 px of it stays on screen
  across; its edges are measured as the drag starts, since it sits inside the
  modal's padding (the first version clamped the modal and left 68 px of the
  title, which the test caught).
- **`post_box.js`**: wires `initSmileys`, and focusing a textarea makes it the
  active box. Every modal sees that; only the overlay-less picker can be open
  while it happens.
- **`post_box_modals.html`**: `data-overlay="false"
  data-close-on-click="false"` on `#smiley-modal`, and the title's class. No
  change to `foundation.min.js` (measured before the task, recorded in its
  file).
- **Sass**: `.smiley-modal-title` at medium and up: `cursor: move`,
  `touch-action: none`, `user-select: none` (a drag doesn't select the title's
  text). The rebuilt CSS differs from the committed one by that rule only.

**Tests**, red first except the render test:

| Test | Asserts |
|---|---|
| `core` `SmileyPaddingTestCase` (new) | the strings the browser tests expect render one image per code through `site_markup`, including `ab :-) :-) cd`; `ab:-)cd` stays text. It checks the renderer against the picker's output, so it passed before the picker existed |
| `news` `SubmitSmileyPickerTestCase` (6 cases, 7 new tests) | mid-word, end, start, between spaces and empty text, exact results; two different smileys and the same one twice, each spaced once; the picker stays open after a click; no overlay, and a click in the post focuses it with the picker open; dragging the title moves the modal by the drag at 1280; dragged far up-left and far down-right, the title stays on screen; at 375 a drag moves nothing |
| `bio` `EditProfilePostBoxTestCase.test_smileys_go_into_the_box_last_clicked_into` | picker opened from the first box, caret placed in the second, a smiley goes into the second only |

Mutations, each alone, restored from a copy and `cmp`-checked:

| Mutation | Fails |
|---|---|
| picker inserts unpadded | padding cases, two in a row, the profile edit test |
| no space before | the same |
| no space after | padding cases, two in a row |
| drag handler not installed | drag |
| drag on phones too | the phone test |
| drag unclamped | off-screen |
| focus not tracked | the profile edit test |
| overlay back | post usable, drag (the overlay takes the pointer) |
| `data-close-on-click` removed | post usable |
| the picker closes after a smiley | stays open, padding cases, two in a row |
| the renderer's lookbehind removed | **nothing at first**: two *different* codes are each matched by their own regex, so the lookbehind only matters for the same code twice, whose first match takes the shared space. `ab :-) :-) cd` added to the render test (and a same-code browser test beside it); then it fails |

**Accepted, not fixed:** Reveal keeps Tab inside an open modal, so a
keyboard user can't Tab from the picker into the post; Escape closes it and
returns focus to the button. A window resize re-centres a dragged picker
(recorded in the task file).

**Then a title bar, Brian's review (2026-10-18).** He asked for something on
the title that says it drags. Mocked up at 1280: a grey band with a grip, the
site's primary blue, a dotted texture; then blue with a grip in 70% white or
light blue (#8fc3e6). **His choice: blue, grip in 70% white.** The title is
now the modal's first child (`div.smiley-modal-title`, out of the Foundation
row) spanning the modal's padding, `$primary-color` behind white text at
`$lead-font-size`, with the × inside it in white. It is `position: sticky`:
the picker scrolls when taller than its 80% `max-height`, which would have
carried the drag handle and the × out of reach. The grip
(`span.smiley-modal-grip`, two columns of three CSS-drawn dots, not a glyph)
shows only at medium and up, where dragging works.

The × on the handle needed one code change, test first: the drag handler
captured the pointer on any press, so the click never reached the ×
(`test_the_close_button_in_the_title_bar_closes_the_picker` failed: "expected
to be hidden"). Presses that start on a button are now left alone.

New tests: the × closes the picker; the grip is visible at 1280 and hidden at
375 (added to the drag and phone tests); the title stays at the modal's top
after the picker scrolls. That one first failed for a reason of its own: the
test server serves no media, so the picker held no image heights and never
overflowed at 600 px; it runs at 300 px. Mutations, built CSS or module
edited, restored and `cmp`-checked: not sticky, fails the scroll test; button
presses start drags, fails the × test; grip hidden everywhere, fails the drag
test. On dev with images loaded: screenshots at 1280 × 900, 375 × 812, and
1280 × 500 scrolled 200 px with the bar still on top; no page errors.

**Suite and gate**, as separate runs: 1493 tests OK each.

## Step 4 task 03 — the smiley walk, the download page's doubled modals — DONE 2026-10-19

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step04/task-03-smileys-walk-and-ship.code-task.md`.
Branch `smileys`, on `0c95789e`.

**The walk, by a headless probe** on the dev stack at 375 × 812 and 1280 ×
900, logged in as pk 2 through a session made directly and deleted after
(`last_login` unchanged, checked), with the dev debug toolbar hidden, as in
step 3 task 03. A snapshot was taken first
(`sg101-20261019-190742-before-smileys-walk.dump`). Nothing was posted; the
message it viewed was already read. Eight pages, every one that includes the
post box modals: news submit, profile edit (both boxes), message compose,
message view, a download's comment form (985), calendar add, downloads add.

| Checked | Result |
|---|---|
| **The demo**, news submit at 1280: smileys at the start, after "up", at the end, then preview | `:argh: Surf is up :-( and the reverb is wet :no:`; the preview holds three smiley images |
| Toolbar on one row | 6 buttons at 375, the last ending at x 323; 13 at 1280 |
| Smiley image requests | 0 before the picker opens, 85 after, every page, both widths |
| Done reachable, and closes | every page and box, both widths; at 375 the picker is full-screen and scrolls (941 px of content in 812) |
| A smiley goes into the box it was opened from | every page; profile edit's two boxes each separately |
| At 1280: drag the picker aside, click into line two of the post, insert | the post takes focus with the picker open, and the smiley lands in line two |
| Page errors, console errors | none but 404s for files dev's `media/` lacks (a POTD thumbnail, an avatar) |

**Lazy loading outside Chromium, by Brian (2026-10-19):** in Firefox and
Safari, no smiley image is requested until the picker opens.

**Against the old forums' "More Smileys" window** (`core/comment_dialogs.html`,
a jQuery UI dialog, opened on a new-post page): that holds only the extra set
in a narrow box; the picker holds both sets. Both drag and stay open while
smileys go in.

**Seen, and left as task 02 designed it:** the drag keeps 100 px of the title
bar on screen, so a picker dragged far down or right can put Done, or the ×,
outside the window. Dragging the bar back brings them in. The probe met it at
first by dragging 500 px.

**The download page held every post box modal twice**, the picker among them:
`download_detail.html` included `post_box_modals.html` beside a comment form
that includes it too (both since 2016), so each modal id appeared twice. The
picker still worked there (the probe inserted at both widths); the others went
unchecked. **Brian chose to fix it here (2026-10-19):** the page's own include
is gone, which leaves the modals to signed-in members, as on the other four
pages with a comment form. `downloads` `DownloadBrowseTests.test_details_has_one_of_each_post_box_modal`
failed first, 2 of each of the five modals, and passes after. The probe again
on that page: one picker, every check passes at both widths.

**Suite and gate**, as separate runs: 1494 tests OK each. `make test-browser`: 37 OK.

**Step 4 is complete and deployed** (2026-10-19). Committed `17974260`
(the fix) and `03ec9cca` (this record); `main` merged into `smileys`
(`0fdcd154`), CI green there, and `main` fast-forwarded to it, CI green
again. Brian deployed with `git pull` and `make prod-up` (no migrations, no
CSS rebuild). Measured on leopard afterwards: the checkout on `0fdcd154`,
`web` and `worker` restarted and healthy, and the running image holds
`smileys.js`, the picker in `post_box_modals.html`, and no modals include in
`download_detail.html`. **Brian's spot check on the live site:** smileys
insert, and the preview shows them as images. #9 closed, naming `0fdcd154`;
branch `smileys` deleted.

## Step 5 task 01 — the over-quota test, three quota-counter leaks, and HEIC measured — DONE 2026-10-29

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step05/task-01-upload-error-paths-and-heic.code-task.md`.
Branch `multi-upload`, with `main` merged in.

**The over-quota test.** `UploadAjaxV3Tests.test_over_quota_says_why`
(`user_photos/tests/test_upload_views.py`) posts a real JPEG through the
real `UploadForm` and the real rate limit in the test redis, with
`USER_PHOTOS_RATE_LIMIT=(0, 60)`, and expects a 400 whose payload is
exactly `{'url': '', 'error_msg': "You've exceeded your upload quota.
Please try again later."}`. It passed on first run, since step 2 already
fixed the view, so it was mutation-verified: `upload_ajax_v3` changed to
skip `__all__` when flattening `form.errors` fails this test alone
(`error_msg` `''`); `test_a_file_that_is_not_an_image_says_why` stays
green, so it does not cover this path. The view was restored byte-identical
(SHA-1 checked). A first attempt at the mutation did not apply (the same
two lines are in the hot-link view, line 249) and no result was taken from
that run.

**The quota counter leaked, and now does not.** `UploadForm.clean()` runs
the rate limit even when the file is invalid, so the not-an-image test was
already incrementing `user_photos:counts:uploader` in the test redis (db 14)
for a day: one run of the class left it at 1, TTL 86400. The class's
`setUp` now deletes that key and deletes it again on cleanup, as
`core/tests/test_redis_ttls.py` does; after a run, none is left.

**Two more leaks, older, fixed the same way.** After a full suite run db
14 held `user_photos:counts:pjmoto` at 6 (`SubmitUploadTestCase`,
`news/tests/test_browser.py`, which uploads for real) and
`user_photos:counts:test_user` at 1 (`HotlinkImageTestCase`,
`user_photos/tests/test_views.py`), each for a day. The `pjmoto` one
mattered to task 03: its browser tests will upload up to ten files a run
under a limit of 50 a day, so reruns would have failed as if the upload
were broken. Brian asked for both fixed, place and time his choice of
mine; each class's `setUp` now deletes its user's key and deletes it again
on cleanup. Both classes increment the counter after `setUp`, so an empty
db 14 after running them shows the cleanup at work: it was empty.

**HEIC, at the server.** Sample: an 800 × 600 JPEG from
`core/tests/images/imagemakers.py`, converted with `sips -s format heic`
on macOS 26.7 (176,534 bytes, `ftyp` brand `heic`, HEVC Main Still). Not a
photo from a phone: no depth map, no image sequence. Posted to
`upload_ajax_v3` in the dev `web` container through `RequestFactory`, as
an unsaved user (no session, no `last_login`), with
`USER_PHOTOS_LOCAL_UPLOAD=True` forced; the probe's quota key was deleted
after.

| Sent as | Status | `error_msg` |
|---|---|---|
| `IMG_0001.HEIC`, `image/heic` | 400 | Upload a valid image. The file you uploaded was either not an image or a corrupted image. |
| `IMG_0001.HEIC`, `application/octet-stream` | 400 | the same |
| control: the source JPEG, same form | valid | — |

Pillow 12.3.0, `pillow_heif` not installed. Nothing names HEIC, so a member
is told their photo is not an image or is corrupted.

**HEIC, in the browser, by Brian (2026-10-29)** on macOS, a local page with
two file inputs, picking the same sample:

| | A: no `accept` (the post box today) | B: `accept="image/jpeg,image/png,image/gif,image/webp"` |
|---|---|---|
| Chrome | `sample.heic`, `image/heic`, 176,534 bytes | the file cannot be selected |
| Safari | `sample.heic`, `image/heic`, 176,534 bytes | selectable; arrives as `samplesyj4tn.jpg`, `image/jpeg`, 219,587 bytes |

So with `accept` listing JPEG and not HEIC, **Safari on macOS converts the
HEIC to JPEG itself**; Chrome greys it out and says nothing. Unmeasured:
iOS (task 04's phone check), Firefox, and whether dropping a file on the
input in Chrome gets past `accept`. An explicit list also stops other
formats Pillow reads today (BMP, TIFF) from being picked.

**Options, for Brian:**

1. **Leave as is.** A HEIC is rejected as "not an image or corrupted".
2. **A clearer server message.** Recognise a HEIC (its `ftyp` brand, or the
   extension) and say so: e.g. "HEIC photos aren't supported yet. Please
   choose a JPEG, PNG or GIF." Covers every browser and route, converts
   nothing.
3. **`accept` on the upload input.** Safari converts; Chrome refuses the
   file without a reason; the server still rejects anything that gets past
   it. Combines with 2.
4. **Accept HEIC on the server:** `pillow-heif`, a new dependency, **and**
   conversion to JPEG, since `core/images/upload.py` keeps the original
   format and extension and only Safari shows a HEIC.

**Brian's choice (2026-10-29): options 2 and 3, in task 02.** The
explicit `accept` list goes on the input that task 02 already rewrites
(adding `multiple`), and the server message with it. Task 02's file now
carries both, with the detection rule (`ftyp` major brand `heic`, `heix`,
`hevc` or `hevx`, or `heic` among the compatible brands; not `mif1` alone,
which AVIF shares) and its tests. The message's wording is for Brian to
approve there. Option 4 is not scheduled.

**Suite and gate**, as separate runs, with every change above: 1513 tests
OK each. After the suite, db 14 holds no `user_photos:*` key.

Committed: not yet; left unstaged for review.

## Step 5 task 02 — the upload modal's file list, its `accept` list, and the HEIC message — DONE 2026-10-30

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step05/task-02-multi-file-list.code-task.md`.
Branch `multi-upload`.

**Wording, Brian's (2026-10-30):** the HEIC message "HEIC photos aren't
supported. Please choose a JPEG, PNG or GIF."; the modal's text "Choose one
or more images from your computer or device. Each image is resized when
uploaded, and its image code is placed in your post." (which also loses the
old "placed your post"); after trying it on dev, Brian changed its first
sentence to "You can upload up to 10 images from your computer or
device." The cap message ("You can upload up to 10 images
at a time; 2 were left out.", "1 was" for one) and the placeholder ("No
preview" on a light-gray square) as proposed.

**The HEIC message.** `user_photos/forms.py` gains `is_heic(f)`, which
reads the file's first `ftyp` box, and `UploadImageField`, an `ImageField`
whose `to_python` swaps Django's `invalid_image` error for the HEIC
message when the header says HEIC. HEIC means a major brand `heic`, `heix`,
`hevc` or `hevx`, or `heic` among the compatible brands; not `mif1` alone,
which AVIF shares. It runs only after Pillow has failed, so a valid upload
pays nothing. `UploadForm` uses it, so the old `upload_ajax` gets the
message too. View tests, written first, in `UploadAjaxV3Tests`: an `ftyp`
header (the test file's `ftyp()` builder; no encoder needed) with major
brand `heic`, with `heix`, with `mif1` but `heic` compatible, each named;
an `avif` / `mif1` / `miaf` file keeps "Upload a valid image." The first
three failed with today's message before the change. Also checked against
task 01's real `sips` HEIC, both as an in-memory upload and as a
`TemporaryUploadedFile` on disk: the HEIC message each time; the source
JPEG still valid.

| Mutation in `forms.py` | Failed |
|---|---|
| `mif1` counted as HEIC | `test_another_ftyp_file_is_not_called_heic` |
| major brand only, compatible brands not read | `test_heic_among_the_compatible_brands_is_named` |
| `heic` the only brand | `test_a_heic_variant_brand_is_named` |
| the swap never happens | the three HEIC tests |
| `UploadForm` back on `forms.ImageField` | the three HEIC tests |

Restored byte-identical (SHA-1 checked).

**The list.** `post_box_modals.html`: the input takes
`multiple accept="image/jpeg,image/png,image/gif,image/webp"`, with
`<ul id="photo-upload-list">` below it. `uploads.js` no longer uses
`image_form.js` (hot-link still does, unchanged): each `change` adds the
chosen files to an array of `{file, url, item}` up to 10 and clears the
input; each entry is a thumbnail from `URL.createObjectURL`, the name, and
a remove button labelled "Remove <name>". A thumbnail whose `<img>` fails to
load becomes the placeholder and stays. Remove revokes its URL; the reset
`initUploads` returns, called as the modal opens, revokes them all. **Until
task 03, Upload sends the first file in the list**, as a `FormData` of the
form with `image_file` set to it, and clears the list on success; both
older upload browser tests pass unchanged.

The remove buttons first carried Foundation's `close-button` class. That
positions absolutely in the modal's corner, so they stacked on one another
(a click timed out) and made the modal's own × locator ambiguous. They
have their own `upload-remove` style.

Browser tests, written first, `news.tests.test_browser.SubmitUploadListTestCase`:
the input's `accept` and `multiple`; 2 then 3 chosen gives 5, and the input
is empty after; a thumbnail is a loaded `blob:` image; 12 chosen keeps the
first 10 and says 2 were left out; 9 listed then 2 chosen keeps 10 and says
1; removing the second of 3 leaves the other two and revokes exactly that
thumbnail's URL; a text file shows the placeholder, no `<img>`, and stays;
closing and reopening the modal empties the list and revokes every URL
made. Object URLs are recorded by wrapping `URL.createObjectURL` and
`revokeObjectURL` in an init script. Before the change: 5 errors, the
input refusing several files, and 3 failures.

| Mutation in `uploads.js` | Failed |
|---|---|
| no cap | both cap tests |
| the cap ignores what is listed | `test_the_cap_counts_what_is_already_listed` |
| input not cleared | `test_choices_add_up` |
| remove does not revoke | `test_remove_takes_out_that_file_and_releases_its_thumbnail` |
| reset does not revoke | `test_reopening_the_modal_empties_the_list_and_releases_every_thumbnail` |
| no placeholder | `test_a_file_that_cannot_be_drawn_shows_a_placeholder` |

Restored byte-identical (SHA-1 checked).

**Remove closed the whole modal, found by Brian on dev (2026-10-30).** The
remove handler takes the entry, and its button, out of the page during the
click. Reveal's overlay handler then sees a target that is neither the
modal nor inside it, and closes the modal. The remove test had passed
regardless: it read the list's names, and Playwright reads them from a
hidden modal too. It now asserts the modal is still visible, and failed
first. **Fixed, Brian's choice (option A over a `stopPropagation` in
`uploads.js`), by backporting Foundation 6.3.1's guard** (checked in
`node_modules/foundation-sites/js/foundation.reveal.js`, 6.3.1) into the
vendored 6.2.0 `foundation.min.js`: both of Reveal's click-to-close
handlers, the overlay's and the overlay-less body's, gain
`||!t.contains(document,i.target)`, so a click whose target has left the
page is not a click outside. Each edit was matched exactly once in its
handler. Reverting the overlay guard alone fails the remove test again;
restored byte-identical. **The body handler's guard has no test:** Reveal
uses it only for a modal with `data-overlay="false"` that closes on click,
and the site has none (the smiley picker, the only overlay-less one, has
`data-close-on-click="false"`). It is upstream's code unchanged.

**A file already listed was listed again, found by Brian on dev
(2026-10-30).** The server would not have stored it twice (`UploadForm.save()`
returns the member's existing photo for an identical file), but the post
would have had its code twice and the upload counted twice against the
quota. **Brian's choice: skip it and say so.** A page never sees a file's
path, so a file is the same if its name, size and `lastModified` match;
two different files with one name are both kept. A skipped file does not
count toward the 10. The message names them ("b.png is already in the
list."; "a.png, b.png and c.png are already in the list.") and is joined
with the cap message when both apply. The duplicate tests choose real files
from disk, since a file handed to Playwright as bytes is not certain to
keep its `lastModified` from one choice to the next. Five tests, written
first: four failed with the duplicate listed; the fifth (a removed file can
be chosen again) passed before and guards against remembering too much.
A sixth, two different `IMG_0001.png`s both listed, was added because
without it a name-only key passed everything.

| Mutation in `uploads.js` | Failed |
|---|---|
| no duplicate check | the four duplicate tests |
| skipped files count against the cap | `does_not_count_against_the_cap`, `a_skipped_file_and_the_cap_are_both_reported` |
| the key is the name alone | `test_different_files_with_one_name_are_both_listed` |
| a removed file stays remembered | `test_a_file_removed_can_be_chosen_again` |
| only the first message shown | `test_a_skipped_file_and_the_cap_are_both_reported` |

Restored byte-identical (SHA-1 checked).

**Sass** in `sg101/scss/_sg101.scss` (`.upload-list`, `.upload-thumb`,
`.upload-placeholder`, `.upload-name`, `.upload-remove`): 64 px thumbnails,
`object-fit: cover`, names that wrap anywhere. Rebuilt; `main.min.css`
changed with it. Sass prints 17 deprecation warnings with and without the
change.

**Looked at on the dev stack** at 375 × 812 and 1280 × 900, through a
session made directly and deleted after (`last_login` unchanged), with the
debug toolbar hidden: three PNGs (one portrait, one with a 60-character
name) and a text file. No horizontal scroll at either width, no page
errors; the portrait crops square, the long name wraps beside its
thumbnail, the text file shows the placeholder.

**The native input's "No file chosen".** Cleared after each choice, the
input reads "No file chosen" beside a full list. Brian chose (2026-10-30)
to hide it behind a styled "Choose images" button in task 03, whose file
now asks for it.

**Suite and gate**, as separate runs: 1525 tests OK each. `--tag browser`:
45 OK. After the suite, db 14 holds no `user_photos:*` key. All three
again after the Reveal backport: 1525, 1525, 45, OK each; and after the
duplicate handling: 1531, 1531, 51, OK each, db 14 again empty.

Committed: not yet; left unstaged for review.

## The hot-link and upload modals' buttons: Cancel left, the action right — 2026-10-30

Brian's call, after task 02: in both modals Cancel now comes first and the
primary action (Hot-Link, Upload) last, on the right of the `text-right`
row. Only these two modals have a pair; preview, help and the smiley picker
have one button each. `SubmitPostBoxTestCase.test_cancel_comes_before_the_primary_action`
reads each row's labels; it failed on both modals in the old order.

Enter in a field submits through the form's first *submit* button. Cancel
is `type="button"`, so Enter still hot-links. No test pressed Enter before;
`test_enter_in_the_address_hot_links` does, and fails if the hot-link
modal's Cancel is made `type="submit"` (Enter then closes the modal);
restored byte-identical.

**A void run, my mistake.** I started the full runs in the background and
then ran single tests in the foreground while they went on. Both use the
test database `test_sg101`, so each destroyed or shared the other's: the
background run ended 13 browser errors and 357 gate errors, and a
foreground run of the Enter test read "Please login to use this service".
All of it was discarded; the checks above and the runs below were made with
nothing else running.

Suite and gate, as separate runs with nothing else running: 1533 tests OK
each; `--tag browser`: 53 OK; db 14 empty after.

**The two bio pages, at Brian's request (2026-10-30).** `bio/edit_profile.html`
(Save) and `bio/avatar.html` (Update Avatar) put the action first; Cancel
now comes first on both. Their rows are left-aligned, like
`messages/report_message.html`, which already had Cancel first, so the
order is swapped and the alignment left as it is. Cancel there is a link,
so it takes no part in submitting the form. `bio` `ProfileTest.test_cancel_comes_before_the_primary_action`
compares the two positions in each page; it failed on both before the swap.
Suite and gate, separate runs: 1534 tests OK each; `--tag browser`: 53 OK.

## Step 5 task 03 — the upload queue, and "Choose images" — DONE 2026-11-01 (`21e69dc1`)

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step05/task-03-sequential-upload-queue.code-task.md`.
Branch `multi-upload`.

**The queue.** `uploads.js` sends the list to `upload_ajax_v3` one request at
a time, in order. A success inserts the code and marks the entry ✓; a failure
marks it ✗ with the server's reason and the queue goes on. While it runs,
Upload is disabled and reads "Uploading 2 of 3…"; "Choose images" and the input
are disabled, and so is remove on entries sent or in flight. A waiting entry
can still be removed: it is not sent, and the total shrinks. The batch ends
with "2 of 3 added", in the success style only if all were added. Uploaded
entries leave the list and release their object URLs; failed ones stay, and
Upload sends them again.

**Decisions the task file left open.**

- **Closing the modal during a batch stops what has not been sent (Brian,
  2026-11-01; over carrying on, or refusing to close).** The file in flight
  finishes and its code goes in, since the server may already have it. The
  loop checks the form's `offsetParent` between files, so it needs no jQuery
  listener and covers Cancel, ×, Esc and a click outside alike; only Cancel
  was tested. Opening the modal is the reset, and it does nothing to a running
  batch except stop it: the file in flight and the rest stay listed, and the
  rest can be uploaded when it lands.
- **The summary replaces "Success! The image code was added to your post."**
  One file reads "1 of 1 added". Two older upload tests changed to match.
- **A 200 that is not the expected JSON** shows "Something went wrong with this
  image. Please try again.", not the parser's message.
- **The codes go into the textarea the batch began from**, not the active one:
  opening the modal from another post box changes the active one while the file
  in flight has yet to land.
- **"Choose images" is a `<button type="button">` that calls `input.click()`**,
  not a `<label>`: focus, Enter, Space and `disabled` are then the browser's.
  The input has `show-for-sr` and `tabindex="-1"`, so there is one tab stop.

**Clicking elsewhere mid-batch, measured.** The modal's overlay means the post
can be reached only by closing the modal, which stops the batch, so at most one
code can arrive after that. On the dev stack, with uploads intercepted: 2 files,
the modal closed with the first in flight, then a selection made in the post
and the first answered. 1 request was made, and the code **replaced the selected
text**: `keep SELECTED keep` became `keep \n![image](…)\n keep`. Left as it is;
that is what `insertAtCursor` does for every caller, and it now needs a selection
made within one upload's time. A caret moved there is simply followed
(`test_a_code_in_flight_goes_where_the_caret_has_moved_to`).

**Tests, written first.** `news.tests.test_browser.SubmitUploadQueueTestCase`
(20) and one in `bio.tests.test_browser.EditProfilePostBoxTestCase`, for the two
post boxes. `LocalUploadTestCase` is split out of `SubmitUploadTestCase` to
share its temporary `MEDIA_ROOT` and quota cleanup. Order is checked by opening
the stored file each code points at and reading its color, not by counting
codes. One at a time is checked by holding each upload in `page.route`. Before
the change, 20 of the 22 tests then run failed; the two that passed (the empty-list
message; a code following a moved caret) are covered by the mutations below.

| Mutation | Failed |
|---|---|
| sends not awaited (parallel) | 13 tests, among them `one_request_at_a_time` |
| stop at the first failure | `a_failure_says_why`, `no_response_marks_that_file` |
| list order reversed | 7, among them `codes_land_in_list_order` |
| removed from the page but not from the array | `a_file_removed_before_upload`, `a_waiting_file_removed`, `a_failed_file_removed` |
| no check for removal in the loop | `a_waiting_file_removed` |
| closing does not stop | `closing_during_a_batch` |
| reopening does not stop; reset wipes a running batch | `reopening_during_a_batch`, each |
| active textarea read at insert | `a_code_in_flight_goes_into_the_box` |
| caret reset before inserting | `a_code_in_flight_goes_where_the_caret`, `codes_land_in_list_order` |
| uploaded entries stay listed | 7 |
| remove left enabled in flight | `one_request_at_a_time` |
| remove left disabled after failing | `a_failed_file_removed`, `a_failure_says_why` |
| "Choose images" left enabled; input left enabled | `one_request_at_a_time`, each |
| total ignores removals; remove does not refresh it | `a_waiting_file_removed`, each |
| ✗ not cleared on retry | `the_mark_of_a_failed_file_clears` |
| parser's message shown | `an_answer_that_cannot_be_read` |
| summary always success; never success | `a_failure_says_why`; `codes_land_in_list_order` |
| empty-list check gone | `upload_with_an_empty_list` |
| the button does nothing | the three button tests, "No file dialog opened." |
| removal does not revoke | `files_leaving_the_list`, `remove_takes_out_that_file` |
| input not hidden; `display: none` | `the_native_input_is_hidden`, each |
| input a tab stop | `the_input_is_not_a_second_tab_stop` |

27 in all. Restored byte-identical each time (compared with a saved copy).
The battery's two extra keyboard-test errors are not counted as results. Their
output was not kept; the race below is the likely cause, seen in the suite run's
identical test and traceback.

**A flaky test, and its cause measured.** The keyboard test timed out waiting
for the file dialog in 2 of the battery's 27 runs, once under a mutation that
could not touch it, then again in a full suite run. It did not recur in 20 runs
without load. In a throwaway loop of open, focus, Enter, with 8 busy processes
in the container, **31 of 120 presses got no `filechooser` event**. At each
miss the button had the focus, the key was not prevented and the button's click
fired, so the page was right: two guesses (Reveal moving the focus; Reveal's
`preventDefault` while it has no focusable elements) were wrong. With the
listener added before the page loaded, under the same load: **0 of 120**.
`page.on('filechooser')` turns on interception without waiting for it, so
`expect_file_chooser` just before a fast key press can lose. The class now
listens from `setUp`; six runs of the three button tests under load passed.

**Looked at on the dev stack** at 375 × 812 and 1280 × 900, through a session
made directly and deleted after (`last_login` unchanged), the debug toolbar
hidden, uploads intercepted so nothing reached S3: no horizontal scroll, no page
errors, the disabled controls and the ✗ with its long reason as intended.
**Not tried:** the task's throttled upload by hand on a real upload; held routes
stood in for it. Task 04's walk and Brian's phone check come next.

**Sass:** `.upload-detail`, `.upload-result`, a disabled `.upload-remove`.
Rebuilt; `main.min.css` changed with it.

**Two additions, after Brian tried it on dev (2026-11-01).** Both his, from what
he saw with a throttled connection.

- **Five minutes for an upload.** `core/http.js`'s 30 s covers sending the
  file, so at 400 kbps anything over about 1.5 MB failed with "The server took
  too long to answer", and a retry failed the same way. Research topic 1 had
  closed the member's upload time as covered by Cloudflare's buffering, which is
  true of gunicorn and not of a timer in the browser. A 6.5 MB photo needs about
  1.7 Mbps to beat 30 s, and about 175 kbps to beat five minutes. `uploads.js`
  passes `timeoutMs`; preview and hot-link keep 30 s. **This has been live for
  single uploads since step 2.** A connection that truly hangs now takes five
  minutes to show its ✗; closing the modal stops the rest, not that file.
- **"Uploading…" with a spinner on the row being sent.** The button's label
  moves only between files, so a slow file looked like nothing happening. The
  spinner is CSS (`.upload-sending::before`), not `static/icons/ajax_busy.gif`:
  JS cannot use `{% static %}` and production's names are hashed, it takes the
  theme's color and the text's size, and step 12 retires the old pages' assets.
  It does not spin under `prefers-reduced-motion`; **that rule has no test.**

Without throttling the progress is barely visible on dev: recorded frame by
frame, 3 files of 55 KB took 0.23 s and 2 of 5.4 MB took 0.29 s, stored locally
with no S3. At 50 KB/s and 400 ms latency, 2 of 216 KB took 9.6 s, about 4.8 s
per label.

Tests, written first: `test_a_slow_upload_has_five_minutes` (Playwright's fake
clock, still sending at 299 s, failed by 301 s),
`test_the_row_being_sent_says_so_with_a_spinner`,
`test_a_failed_row_loses_its_spinner`, which guards and passed before the change.

| Mutation | Failed |
|---|---|
| the default 30 s; 4 minutes; 50 minutes | `a_slow_upload_has_five_minutes`, each |
| the row not marked as sending | `a_slow_upload`, `the_mark_of_a_failed_file_clears`, `the_row_being_sent` |
| sending class left on after success | `the_row_being_sent` |
| sending class left on after failure | `a_failed_row_loses_its_spinner` |
| no animation in the built CSS | `the_row_being_sent` |

Restored byte-identical.

**Suite and gate**, as separate runs with nothing else running: 1558 tests OK
each; `--tag browser`: 77 OK. After them db 14 holds no `user_photos:*` key.

## The debug toolbar hidden by default in dev — 2026-11-01

Brian's request: it sits over the page and he no longer uses it. `dev.py` reads
`DEBUG_TOOLBAR` (default off) into `SHOW_DEBUG_TOOLBAR`, and only
`SHOW_TOOLBAR_CALLBACK` looks at it; the app, middleware and `__debug__/` URLs
stay as they were. The callback used to return `DEBUG`, which `base.py` sets
to `True` outright, so that check decided nothing in dev and is gone.
`tools/site_smoke.py`'s check now passes when the toolbar's presence matches
the setting. To turn it on: `DEBUG_TOOLBAR=True` in `.env`, then
`docker compose up -d web`.

Three tests in `core.tests.test_settings.DebugToolbarWiringTests`. Default on
fails `hidden_unless_asked_for`; returning `DEBUG` fails it and
`debug_toolbar_false_hides_it`; never shown fails `debug_toolbar_shows_it`.
Restored byte-identical.

Measured through the real route, reading `http://localhost:8000/`: no `djDebug`
by default; with the line added to `.env` and `up -d web`, present; with `.env`
restored (byte-identical) and `up -d web`, gone. The smoke check, run alone,
passed at each. The rest of `site_smoke.py` was not run.

## Step 5 task 04 — the upload walk, the phone check, and shipping — DONE 2026-11-01

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step05/task-04-upload-walk-and-ship.code-task.md`.
Branch `multi-upload`, on `7cf1dda5`. 
**The walk, by a headless probe** on the dev stack (2026-11-01), logged in as
pk 2 through a session made directly and deleted after (`last_login`
unchanged, checked), the toolbar off. Snapshot first:
`sg101-20261101-183222-before-uploads-walk.dump`.

**The demo, with real uploads to local storage,** on news submit at 1280: 4 PNGs
and `notes.txt` chosen, the second PNG removed, Upload. 3 codes landed in order
on their own lines between `first` and `second`; the summary read "3 of 4
added"; `notes.txt` stayed listed with "✗ Upload a valid image…". No page errors.

**A real slow upload, past the old limit:** a 2.43 MB JPEG through Chromium's
throttling at 50 KB/s with 400 ms latency took 49.2 s and was added. Under the
30 s limit it would have failed. This did not go through Cloudflare; that is
for the live spot check.

**Closing during a batch**, 2 files with the first held: by ×, by Esc and by a
click outside, the modal closed and 1 request was made each way. Task 03 had
tested only Cancel, and the probe below closes with it too.

**Every page with a post box, at 375 × 812 and 1280 × 900:** news submit,
profile edit (both boxes), message compose, message view (a message already
read), a download's comment form (985), calendar add, downloads add. On each, 10
files with long names and uploads answered by the probe, the second with a 400:

| Checked | Result |
|---|---|
| Horizontal scroll of the page; modal wider than itself | none, everywhere |
| Upload scrolled to, inside the window, and clicked | everywhere |
| Summary and what stayed | "9 of 10 added", 1 entry listed, everywhere |
| Codes in the box it was opened from | 9, everywhere; profile edit's boxes each separately |
| Cancel reached and closes | everywhere |
| Page errors, console errors, failed requests other than `/media/` | none |

**A comment form on a poll was not walked:** poll 20 had no post box in the page
(no other poll tried). The download's comment form is the same template.

**The phone check moves to the live site, Brian's choice (2026-11-01).** His phone
could not reach the dev stack, on the home Wi-Fi or with the Mac on the phone's
hotspot; the cause was not found. Every check of that port was made from the Mac
itself, so no other device has been seen to reach it. The task file allows either
place, and thumbnails are made on the phone, so the measurement holds. Step 5
ships before that result; a poor one would make the canvas downscale a follow-up.

**Thumbnails, no answer yet.** In headless Chromium on the Mac, 10 synthetic
12 MP JPEGs of 5.9 MB each decode in 219 ms (`img.decode()`). That says nothing
about a phone. An earlier figure from this probe, 0.05 s, measured only
`img.complete`, which holds once the header is read, and was thrown away.

**The probe's own faults, none in the product.** It first crashed after the real
uploads and before its cleanup, which left 4 photos, 8 files and 5 counts on the
quota in dev. They were removed by hand: 184 photos for pk 2 as before, the quota
from 29 to 24 with its expiry kept. Its first page results also read a previous
batch's summary from the hidden callout, the trap noted at the top of
`news/tests/test_browser.py`, and reported box 2 of profile edit as not inserting;
waiting for the callout to be visible cleared it. The final page run made 0
photos and 0 files and left the quota as it was.

**Suite and gate, one last time on the branch**, as separate runs with nothing
else running: 1561 tests OK each; `--tag browser`: 77 OK. The merge is a
fast-forward: `main` has nothing the branch lacks. No migrations, and nothing
changed in the requirements, the Dockerfile or the Compose files.

**Safari on macOS, by Brian (2026-11-01):** on the dev stack, from a list of checks
(a mixed batch, Choose images by mouse and keyboard, remove, closing mid-batch,
Responsive Design Mode at an iPhone size, a HEIC file from Finder): "safari looks
good". Which of them he ran was not itemized.

**Step 5 is complete and deployed** (2026-11-01). `main` was fast-forwarded to
`multi-upload` at `c49208f4`, CI green on both. Brian deployed. The live stylesheet, read over public HTTP, holds the spinner's `upload-spin`. The checkout and
containers on leopard were not read from here: an SSH read was refused by this
session's permissions, so the deployed revision is Brian's report.

**Brian's live checks (2026-11-01):** "spot check and phone check look good". The
spot check was two images in one batch through Cloudflare. The phone check was 10
library photos on a Pixel 8 in Chrome: **all the thumbnails showed in about a
second**, by his estimate. **The canvas downscale is not needed:** no problem was
seen, and the task adds it only if the result calls for it. A Pixel 8 is a recent
phone, so this says little about an older one, and iOS was not tried.

Found along the way, not part of this step: new S3 photos have no image content
type, #40.

## #40: new S3 photos stored without an image content type — new uploads fixed 2026-11-01

Found by Brian after step 5's merge: a new PNG opened directly in Chrome downloaded
instead of showing. Not this plan's work; it is here because that is where it
turned up. The issue holds the cause and the headers measured.

`S3Bucket._put` now sets `ContentType` from the key. It uses
`mimetypes.MimeTypes(filenames=())` with `strict=False`, Python's own tables and
not the system's. Measured in the `web` container: WebP comes back from a strict
lookup only because `/etc/mime.types` supplies it, and from the built-in tables
only non-strictly. A key of no known type sends no `ContentType`, as before.

`core.tests.test_s3.S3BucketContentTypeTestCase`, written first: each format, the
key and not the temporary file's name deciding, and one test through a real boto3
client with botocore's `Stubber`, so botocore checks the argument, which the file's
mock-based tests cannot.

| Mutation in `core/s3.py` | Failed |
|---|---|
| never set | the format, file object, named file and Stubber tests |
| a strict lookup | `each_image_format` (WebP), the Stubber test |
| `Content_Type` | the same four as never set |
| set even when unknown | `a_key_of_no_known_type`, and four existing upload tests |
| guessed from the bucket's name | the same four as never set |

Restored byte-identical.

Suite and gate, as separate runs: 1566 tests OK each.

**The objects already stored, measured (2026-11-02), not changed.** Part 2 of #40
writes to the production bucket and waits on Brian. Every object was listed and read
with `HEAD`, through the production credentials in dev's `.env`, at Brian's request:
43,655 objects, 21,828 photos and 21,827 thumbnails (told apart by key length, 22 or
32 characters against 23 or 33, which is inferred, and every key was one or the
other).

| | Mislabelled | Of how many |
|---|---|---|
| Thumbnails | 21,827 (`application/octet-stream` before 2026, `binary/octet-stream` in 2026) | all of them, since 2013 |
| Photos, 2026 | 72 `binary/octet-stream`, from the rewrite | all of 2026's still stored |
| Photos, before 2026 | 90 `application/octet-stream`: 68 `.webp`, and the 22 below | 21,756 |

Of the 162 photos, 140 get a type from the key. 22 do not: 11 with no extension, 7
`.jfif`, 4 `.jpg fog`. Across photos and thumbnails together 21,945 can be typed from the key and 44 cannot. 29 `.bmp` photos are
`image/x-ms-bmp`, not `image/bmp`, which is not a fault a browser minds. A thumbnail
is shown in an `<img>`, where the label does not matter, and is rarely opened alone.

An upload made after the fix does not appear above because Brian deleted his two test
photos first, which also made a first reading look wrong: they answered 403 and 404
because they were gone. A first run left botocore's debug log in the session's
scratch file, holding the access key ID, not the secret; it was deleted.

**The repair tool (2026-11-02), applied; see below.** `tools/fix_s3_content_types.py`
handles the 140 photos, Brian's choice; thumbnails and the 22 are left alone. A dry
run by default; `--apply` copies each object onto itself, and `--limit` takes a few
first. The copy sets the ACL and metadata again, carries the other headers, and is
conditional on the ETag read. A photo that is not public is left alone. After each
copy it reads the object back, with credentials and over plain https, and the first
one not as expected stops the run. `core.s3.content_type_for` is new, so the tool and
`_put` share one answer.

**Its dry run against the bucket:** 43,655 objects, 21,828 photos, 140 to repair, all
140 public, 22 with no type from the key. 68 `application/octet-stream` to
`image/webp`; of `binary/octet-stream`, 55 to `image/jpeg`, 16 to `image/png`, 1 to
`image/webp`. So every 2026 photo has a usable key, and before 2026 only `.webp` does.

`core.tests.test_fix_s3_content_types`, 12 tests, written with the tool and not
first, so all of it mutation-checked: 18 mutations, among them the ACL, the metadata
and the directive dropped, a dry run that writes, thumbnails selected, private photos
published, the read-back skipped. 17 failed at once. The other, the public status
unchecked, survived, because the "made private" case also served a wrong type; that
case now keeps the type and the mutation fails it. The copy's arguments go through a
real boto3 client with `Stubber`. The tests meet no real copy; `--limit` was for that.

Suite and gate, as separate runs: 1578 tests OK each.

**Applied by Brian (2026-11-02), 140 photos.** First `--apply --limit 3`, one of each
change. Read separately over plain https, each answered 200 with its new type, its
`date` and `user` metadata, and bytes that are a valid image; its Last-Modified had
moved, as expected. Brian opened the WebP in the browser and it displayed. Then
`--apply` for the other 137, which reported no failure: 67 to `image/webp`, 54 to
`image/jpeg`, 15 to `image/png`, 1 more to `image/webp`. The dry run afterwards: **0 to
repair**, the same 22 left alone. 10 of the 137 chosen at random answered 200 with the
right type. Whether each still shows in its post was not checked one by one; the URLs
and the public read are unchanged. 21,827 thumbnails and 22 photos stay mislabelled, by
decision.

**Seen by Brian:** both test photos, opened from the site after the fix, displayed
in the browser.

**Measured live (2026-11-02), new uploads now right:** two images Brian uploaded
through the site after deploying, stored a second apart, read back from S3 with
`HEAD`: a JPEG `image/jpeg`, a PNG `image/png`. Both open as intact images, resized
to 660 wide. Before the fix, the newest JPEGs measured `binary/octet-stream`.

## Step 6 task 01 — the forums index and a forum's topic list on V3 — DONE 2026-11-04

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step06/task-01-forum-index-pages.code-task.md`.
Branch `v3-forums-release-1`, on `c1639add`. Not deployed: this branch ships
with steps 7 and 8.

**`v3-dev`'s hashes in `research/v3-dev-forums.md` predate the history
rewrite.** `d8ec4821` is `77e719a2` now; the merge base `24f83e72` is unchanged.

**What each side changed since the merge base, measured file by file.** Of the 14
templates, `main` changed 6, all by the `staticfiles` line, plus one more change:
`3155590f` dropped the member map link from `accounts/user_stats_tag.html` when it
pruned the `membermap` app. `v3-dev`'s copy still links `membermap-index`, which
would have made `/forums/` a `NoReverseMatch`; the port keeps `main`'s sentence.
`v3-dev` had also commented out the index's two `{% cache %}` blocks; **they are
restored (Brian, 2026-11-04)**, so production does the work it does today.

**The fragment split, grepped again:** as the task file has it. `jump_box` is also
on `topic.html`, which is old until task 02, so that page has the input-group
markup without Foundation's styles for now; its Go button was walked and works.

**The four V3 variants** are `v3-dev`'s markup in `sg101/templates/forums/v3/`;
the originals are byte-identical to `main` (`git diff --exit-code main`, with
`forum_query.js`, `jump_box.js`, `pagination.html`, `topic_list.html` and
`topic.html`). `last_post_info`, `topic_icons` and `forum_navigation` are now
`simple_tag(takes_context=True)`, through one helper choosing on `V3_DESIGN`:
an `inclusion_tag` fixes its template at registration. Each renders the same
values as before, in a context of their own.

**The Sass:** the blue, surf green and shell pink families, `.shiny`, `.green3`,
`.inline-forms`. **`.post-odd` left out (Brian, 2026-11-04):** no `v3-dev`
template uses it, and task 02 alternates with `:nth-child`. The cards are task
02's. Rebuilt; split on `}`, `main.min.css` differs from `HEAD` by exactly those
three rules.

**Tests, written first:** `V3PagesTestCase` in `forums/tests/test_views.py`, 7
tests. Against the old templates, the three for the new behaviour failed (V3 per
role, pagination, the V3 fragments); the other four passed, as they pin what must
not change (the moderator's link, the index's stats blocks, the old pages and
their fragments). Its `setUp` clears the cache: the index's cached blocks render
no template on a hit. Three `core` tag tests asserted the old markup of
`max_users` and `whos_online` (the `<div id>` wrappers, one-line sentences); they
now compare with whitespace collapsed, and `max_users` with no stats renders
nothing, as the V3 fragment has no wrapper.

**Mutations, 11, all caught, each file restored and its hash checked:** each view
without `V3_DESIGN`; `page_nav` back in the context; the old pagination include;
the tag helper always V3, and never; the index's old `forum_query`; the member map
link back; `whos_online` gone; the moderate link for everyone; `topic.html` on
`v3/base.html`. The `V3_DESIGN` mutations first surfaced as `KeyError`s; the
assertion now reads `.get()` and fails as an assertion (rechecked).

**Suite and gate**, separate runs: 1587 tests OK each.

**The walk, by a headless probe** in the web container on the dev stack, at 375 ×
900 and 1280 × 900, anonymous and as a dev superuser through a session made
directly and deleted after (it opened one topic, which marks it read for that
account): the index, `gear`'s topic list (the forum with the most topics), the
unanswered list and a topic. 90 checks: both Go boxes navigate on both designs,
breadcrumbs, both paginations, the icon font, the arrows, the moderate link, the
old pages' PNGs and `forum-nav` headings. No page errors, and no failed requests
other than `/media/` (dev has no copies). 6 failed:

- **4, the old design at 375**: the unanswered list and the topic are 950 px wide,
  as today.
- **2, a finding: `gear`'s topic list is 394 px wide at 375**, 19 over. Long
  usernames in Last Post have no break point: the widest cell's minimum is 188 px
  ("SurfbobGremmiepants610"), beside a 150 px topic name ("Prophet/Echobrain?").
  `surf-music`'s fits (355 px), and so did the index. This is `v3-dev`'s layout
  meeting today's data, not the port. Fixed below.

**The phone fix (Brian, 2026-11-04): `overflow-wrap: anywhere`.** Both tables
carry `forum-table`; below medium (`small only`) its cells take `anywhere` and
the last column a width of 10 rem. `anywhere` alone fixed the overflow but let
the table squeeze Last Post to 91 px, splitting "johnnyanguish" and wrapping the
date over three lines; with the width, the date holds one line, ordinary names
stay whole and only the 22-character name breaks. Unscoped, it also split names
in the Author column at 1280, where nothing overflowed, so it stops at medium.
After it: the probe's 90 checks fail only the 4 old-design ones, and `gear` and
the index have no horizontal scroll at 320, 360, 375, 414 or 639. The suite and
the gate were rerun after it: 1587 OK each.

**Open, for task 03 (Brian, 2026-11-04): the forum tables overflow at tablet
widths.** From 640 to 1024 the sidebar sits beside the content, which leaves the
table 480 px at 640 and 768 px at 1024, and `v3-dev` shows all five columns from
medium up. `gear`'s table is 774 px wide there. Measured horizontal scroll, with
the phone fix in place (it does not reach these widths):

| Width | `gear` | the index |
|---|---|---|
| 640 | 309 px | 71 px |
| 768 | 213 px | 0 |
| 1023 / 1024 | 22 / 21 px | 0 |
| 1280 | 0 | 0 |

`/news/` and `/profile/members/` have none at 640 or 1024. **One remedy was
measured, by CSS injected into the page, no file changed:** the extra columns
(Replies, Author, Views; the index's Topics, Posts) shown from large rather than
medium, and the phone rule up to large. Overflow 0 at 640, 768 and 1023 on both
pages. At 1024 `gear` stays 21 over, two long names side by side in Author and
Last Post (208 px each); a 10 rem Author column was proposed for that and not
measured. It hides the counts and the author from tablets, a change to `v3-dev`'s
design, which is why it waits for the screenshot review.
**Decided in task 03 (Brian, 2026-11-04): a step of its own, plan step 14,**
with the post box toolbar's tablet overflow found there.

## Step 6 task 02 — the topic page and the post card on V3 — DONE 2026-11-04

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step06/task-02-topic-page.code-task.md`.
Branch `v3-forums-release-1`, on `40002da6`. Not deployed.

**The templates.** `topic.html` changed on `main` since the merge base only by
its `staticfiles` line; `display_post_v3.html` and `new_post_form.html` exist
only on `v3-dev`. Everything they call exists on `main`. Ported from `v3-dev`
with `{% load static %}`, the two `{% cycle %}` lines gone, one card class
(`sg101-card`, `sg101-card-divider`), and the scripts cut to the post box
module (only when the reply form is on the page, as on news submit) and the
inline `jump_box.js`. Dropped: jQuery UI (only message compose's autocomplete
uses it), `jquery.form`, `forums.js` and the 2017 `post_box.js`. The modals are
included once, by `new_post_form.html`.

**The task file was off on one point:** `display_post.html`'s only other user
is `edit_post.html`, not the list and moderator pages. It stays either way.

**Found, not done here: today's page links an oversized image to its full
size.** `main`'s `topic.html` shrinks any post image over 660 px after
`imagesLoaded` and wraps it in a link to the original; `v3-dev` dropped the
script, and Foundation's `img { max-width: 100% }` only shrinks. Added to R14
and step 7 (Brian, 2026-11-04), then **taken out again the same day (Brian):
the link would show nothing more.** Measured on the dev copy of production's
data: of 32,946 posts with images, all but about 200 images are on the site's
own photo storage (S3 or `/media/user_photos`); since 2024, 3,477 of 3,478.
Uploads and hot-links alike are resized to fit 660 × 720, and a `Photo` keeps
only that image and a thumbnail, so there is no larger original to link to.
The browser fits each to its card. The exceptions, about 200 images
hot-linked straight from Dropbox, Google and others, mostly older, are not
resized, and the card shows them shrunk.

**Replies are lost on this branch until step 7.** `forums.js` is what turns
the reply form's submit into quick reply; the form itself posts to `.`, which
`topic_index` ignores. Expected by the plan; it matters only when trying a reply
on dev.

**The cards.** Each post is a row with an author card (from medium up) and a
body card. `#forum-topic-post-container > .row:nth-child(even)` colours both
cards and their dividers blue at 50%; the rest are surf green at 50%. The
minifier writes `(even)` as `(2n)`. `main.min.css`, split on `}`, gains exactly
those rules.

**Tests, written first.** Six render tests in `V3PagesTestCase` and a browser
test, `forums/tests/test_browser.py`. Against the old page the five for new
behaviour failed, the browser test by timing out on a V3 post box that wasn't
there; the other two (no post box for anonymous visitors, the edit page's old
card) passed, as they pin what must not change, and were seen to fail under
their mutations below. **The browser
test types and clicks Bold** rather than only collecting page errors: a module
that fails to load logs a console error and raises no page error. Task 01's
unconverted-pages test now takes the edit page in place of the topic.

**Mutations, 13, each file restored and its hash checked.** Caught: the topic
view without `V3_DESIGN` or with `page_nav`; `topic.html` on `base.html`; a
`{% cycle %}` back; a numbered card class; the `nth-child` rule broken; the
modals included twice; the module loaded for anonymous visitors; a module
import broken (by the browser test); quick reply on the old card; the edit page
on the V3 card; `forums.js` back (by the render test). **Two misses, one
fixed:**

- **The CSS check first missed its own mutation.** It looked for
  `…nth-child(2n) .sg101-card`, which also begins the divider's selector, so
  breaking the card's left it passing. It now requires the selector to end at
  the card; that and a second mutation (the card selector removed, the
  divider's kept) are caught.
- **The browser test does not see `forums.js` back.** On V3 markup it finds
  nothing to bind and raises nothing. The render test catches it; the task
  allowed the browser test either this or the broken import.

**An existing test now fails by design: `bio`'s
`UnverifiedAddressIsNotDisplayedTestCase.test_forum_post`.** It asserts the
verified address's `mailto` on a forum post, and the V3 card has no email link
until step 7 (R14). Its guarantee, no unverified address, still holds. **Marked
`@expectedFailure` (Brian, 2026-11-04)**, so step 7's link turns it into an
unexpected success, which fails the suite. Checked: with a `mailto` added to
the card for one run, `FAILED (unexpected successes=1)`; restored by hash.

**Suite and gate**, separate runs: 1594 tests, OK with 1 expected failure, each.

**The walk, by a headless probe** on the dev stack, logged in as a dev
superuser through a session made directly and deleted after (each topic opened
is marked read for that account): the last page of topic 41535 (5 posts on it)
and of 41524 (6), at 375 × 900 and 1280 × 900. 22 checks, all passing: the body
cards alternate green, blue from the first; a row appended to the container
takes the next colour; one post box, and Bold works; no page errors, no failed
requests other than `/media/`, no horizontal scroll. Two cards were looked at by
eye at each width.

## Step 6 task 03 — the screenshot review, the phone toolbar — DONE 2026-11-04

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step06/task-03-screenshot-review.code-task.md`.
Branch `v3-forums-release-1`, on `5ba90760`.

**The shots.** A headless probe on the dev stack (data to 2026-10-07; snapshot
`before-forums-review` taken first), the debug toolbar off. Subjects by id:
forum 7 (`gear`, 8684 topics), topic 41216 (72 posts, 4 pages, unlocked; its
last page, which has the reply box), member `Klas` (no groups, able to reply),
moderator `CaptainSpringfield` (Forum Moderators). Sessions made directly and
deleted after; opening a topic marks it read for that account. 18 page shots,
the three pages at 360 and 1280 for anonymous, member and moderator, plus the
member's at 640 and 1024 for task 01's open question, all in the session
scratchpad: they show members' posts, avatars and, to the moderator, posters'
IP addresses. Nothing reached the repository; the stand-in video button was
injected by the probe, not written to a template.

**The phone toolbar, measured: seven buttons do not fit.** Foundation's menu
doesn't wrap, and a fieldset never shrinks below its contents, so a toolbar
too wide widens the page. On the topic's reply box, at 360:

| | Toolbar | Fieldset / its room | Page scroll |
|---|---|---|---|
| Today, 6 buttons | 313 px | 355 / 340 | 5 px |
| 7, with a stand-in | 366 px | 408 / 340 | 58 px |
| 7, side padding 0.5 rem | fits | 340 / 340 | 0 |

So **today's six already overran the forum reply box at 360.** `flex-wrap` did
nothing: this build's menu lays its items out as table cells.

**Found in the shots:**

- **A long link in a post is cut off.** The card hides what overflows it, so
  the page doesn't scroll and the end of the URL simply isn't there. A first
  test with a hyphenated URL passed before the fix; a browser breaks lines at
  hyphens. The test now uses a run with no break point.
- **The post box toolbar overflows at tablet widths on every page with one**:
  all 13 buttons, 661 px, from medium up. News submit scrolls 211 px at 640 and
  115 at 768; the forum reply box 238 and 142; none at 1024 or wider.
- **The phone header overflows with a long username.** For
  `CaptainSpringfield` at 360 the profile link wraps and Logout ends at 421
  px, on every V3 page; for `Klas` it fits at 360, not at 320 (324). First
  read as moderator-only; it is the name's length. Registration allows 30
  characters of `\w`, so a name never breaks.
- **Expected gaps, not faults:** the post tools, signatures, PM and email
  links and attachments (step 7); the empty Video Attachments box (step 8);
  missing avatars and photo of the day (dev has no media).

**Decisions (Brian, 2026-11-04), each the recommendation:**

- **The toolbar:** side padding 0.5 rem below medium. **Done.**
- **Long words in posts:** `overflow-wrap: anywhere` on the card's sections.
  **Done.**
- **Tablet widths:** the tables and the toolbar together, as **plan step 14**.
- **The header:** **plan step 15**, independent of the rest.
- **The look:** approved with one change, the header's ragged right edge,
  below. No other changes (Brian, 2026-11-04).

**The two fixes**, in `_sg101.scss`, rebuilt; `main.min.css` gains exactly
those two rules. Browser tests in `forums/tests/test_browser.py`, at 360: the
reply box leaves no horizontal scroll (failed first, 5 px), and a post's
unbroken 180-character link stays inside its card (failed first, 1142 px).
Each rule removed from the built CSS fails its test; restored by hash. On the
dev topic afterwards, with and without the stand-in: no horizontal scroll at
360 or 375, and no post cut off. At 320 Logout still overruns by 4 px, which
is step 15.
All 80 browser tests pass with the padding, which every post box takes. Suite
and gate, separate runs: 1596 tests, OK with 1 expected failure, each.

**The header's right edge (Brian, from a screenshot at about 1190 px):** the
menu bar ran past the forum's right edge and the banner stopped short of it.
Measured at 1280, where the page's row is 40-1240 and the content's edges are
55 and 1225: the banner ended at 1205 (the 750 px image left-aligned in a 770
px column), the menu bar spanned 40-1240 (its wrapper was `small-12` without
`columns`, so it had no gutters), and the top bar spanned the window (Search
ending at 1272; at 1920, 1912 against content at 1545). Three changes in
`v3/base.html`, all kept (Brian, 2026-11-04):

1. The menu bar's wrapper takes `columns`.
2. The banner's column takes `text-right`, so the slack sits between logo and
   banner: the gap goes from 41 to 61 px at 1280.
3. The top bar's contents sit in a `row` and `columns`, and
   `#base-header > .top-bar` loses its side padding, so the row's gutters set
   its edges; its background still spans the window.

After: Search, banner, menu bar and content end on the same pixel at 768,
1190, 1280 and 1920 (753, 1175, 1225, 1545), and the logo and menu bar start
together. At 360 the menu bar is inset 10 px to the content's gutter where it
had run edge to edge; nothing scrolls sideways at any width measured.
`main.min.css` gains the one rule. **Test:** `HeaderAlignmentTestCase` in
`core/tests/test_browser.py` compares the three right edges with the content's
at 1190, 1280 and 1920, each block separately. It failed before the change;
each of four mutations was caught by its own block only: the menu bar without
`columns`, the banner not right-aligned, the top bar's contents outside the
row, and the padding rule removed, which shows only at 1190, where the row
fills the window. Restored by hash. Suite and gate, separate runs, browser
tests included: 1597 tests OK with 1 expected failure each.

**Step 6 is complete** (2026-11-04): the forums index, a forum's topic list
and the topic page are on V3, reviewed, and ticked in the plan. Not deployed:
the branch carries steps 7 and 8 before forums release 1 ships. Carried
forward: plan step 7 (R14, and removing bio's `@expectedFailure`; the
full-size image link was taken back out, under task 02 above), step 8 (the reply form's help link), steps 14 and
15 (tablet widths, the phone header), and step 13 (the phone banner).

## Step 7 task 01 — the complete post card — DONE 2026-11-06

`display_post_v3.html` has every R14 item, item for item against
`display_post.html`, which is unchanged (`edit_post.html` uses it). Flag and
delete are `<button type="button">`s with `data-post-id`; they do nothing
until task 02's `topic.js`. The post's row is `id="post-N"`, and an empty
`<span id="pN">` inside it takes the `#pN` that `goto_post` and old links end
in. **Permalinks had been landing at the top of the page on this branch since
step 6**, as the V3 card had neither anchor.

**Decisions (Brian, 2026-11-06), each the recommendation:**

- **Flag: signed-in viewers only.** Today's card shows it to everyone and
  `flag_post` refuses an anonymous visitor.
- **Edit: an inline condition in the card**, the author or a moderator.
  `post_edit_button` stays for the old card. A `forums/v3/` variant chosen on
  `V3_DESIGN` would have given quick-replied posts the old PNG:
  `quick_reply_ajax`'s context has no `V3_DESIGN`.
- **PM and email: in a tools row under the post, at every width.** The author
  card is `show-for-medium`, so links only there would be gone on phones.

**Provisional icons, for task 03's review:** quote `fi-comment-quotes`, edit
`fi-pencil`, flag `fi-flag`, delete `fi-trash`, PM `fi-comment`, email
`fi-mail`, acquaintance `fi-check`, spammer `fi-skull`. Each has a `title`
and a `show-for-sr` label.

**The stranger highlight** is the old colour, `#fff6bf`, on the post's header
bar. The rule is `#forum-topic-post-container > .row
.sg101-card-divider.stranger`: as specific as the even-row rule and after it.
One notch less specific loses on blue rows only (a mutation, below).
`main.min.css` gained that rule and the tools row's, below; it lost none.

**Tests.** `PostCardTestCase` in `forums/tests/test_views.py`, 17 tests, and two more below: each
item for the viewers who may see it and absent for the others. The viewers are
anonymous, a member, the author and a moderator, on an active member's post
and on a stranger's. New profiles default to stranger with the email hidden,
so the tests set both. Also covered: a moderator's quick reply returns edit,
delete, flag and the IP link. Five browser tests in `forums/tests/test_browser.py` (three are below):
a permalink to post 40 of 40 lands on page 2 with the post in the viewport,
and a stranger's header differs from an ordinary one on both card colours and
matches itself across them. bio's `test_forum_post` lost its
`@expectedFailure` and passes.

Before the card: 27 failures and 1 error. The error was the colour test not
finding `#post-N`, so its colour assertion was proved by mutation instead.
**Eleven mutations, each caught by its own test, each file restored by hash:**
delete, the IP link, edit or flag shown too widely; stranger tools on the
moderator's own post or on a member's; email despite `hide_email`; no `pN`
(both the render test and the permalink test, run separately); no `stranger`
class; the CSS rule removed (headers equal, surf green); the rule one notch
less specific (headers equal, blue).

**On dev, as a moderator, at 360 and 1280:** a stranger's post, one with
attachments, and one edited with a signature all render every item, with no
page error and no sideways scroll.

**The name, the signature and "Last edited" (Brian, 2026-11-06):**

- **The author's name is bold**, in the author card and in the phone's
  header: wrapped in `<strong>` in the card, as `profile_link` is used
  site-wide.
- **The signature follows a short, light rule** in place of the "&mdash;",
  which had sat on a line of its own as the signature is its own paragraph.
  The rule is a third of the post's width, on the left, at 15% black; a
  full-width rule was tried and Brian chose the short one.
- **The signature steps back:** 0.875 rem and `#555`, about 6:1 against the
  lighter card colour, with its paragraphs 0.5 rem apart.
- **"Last edited" moved above the rule**, under the post it describes, in the
  signature's size and grey (`.forum-post-edited`). Under the signature it had
  read as the signature's last line. The header bar, beside "Posted on", was
  the other place considered; it would wrap for a moderator and add a fourth
  line on a phone.

- **The author card's details follow suit** (Brian, 2026-11-06): its
  section's `quiet` (which made it `smaller`, about 13.3 px, and left it
  near-black) became `.forum-post-author-details`, in the same rule as the
  signature and the edit note. The name above stays bold and full size.
- **"Last edited" is in the viewer's time zone.** It used Django's `date`
  filter, and nothing activates a member's zone, so it rendered in
  `TIME_ZONE` (Chicago), 24-hour with seconds, for everyone, while "Posted
  on" above it used `forum_date` and the member's zone and 12/24-hour
  preference. Today's card does the same. Now `forum_date` for both. **Test:**
  a member in `Australia/Sydney` on 12-hour time, a post made at 02:00 UTC on
  2026-01-15 and edited at 03:00: it reads "Jan 15 2026 02:00 PM". Before the
  fix the same page read "Posted on Jan 15 2026 01:00 PM" and "Last edited:
  Jan 14, 2026 21:00:00". The test's first version set only the edit time,
  earlier than the post's creation, so the card showed no edit note and the
  test failed for that reason; caught by printing the rendered note, and the
  creation time added.

**`quiet` means two things.** Blueprint's `.quiet` is `color: #666`, which
is why "Last edited" is grey on today's pages. V3's, in `_sg101.scss` since
the first V3 commit (`2c46c1fe`, 2016), is `font-size: smaller` with no
colour, so on V3 it is smaller and not greyer. The card's other `quiet`
items ("Posted on", the author card, the IP) are the same. Greying V3's
`quiet` would change every V3 page that uses it (the topic page, photo of the
day, the store, the Yahoo group archive), so "Last edited" took its own class
instead. Whether V3's `quiet` should be grey: **yes, everywhere, in plan
step 8** (Brian, 2026-11-09).

**Tests:** in `PostCardTestCase`, the name's link is wrapped in `<strong>`
twice; the signature section opens with the `<hr />`; "Last edited" comes
before it. In the browser, at 1280, the signature, the edit note and the author's
details are each smaller than the post's text and a different colour, and the rule is under
half the section's width. Written after the change, so eight mutations, each
caught and restored by hash: the author card's name not bold (1 of 2); no
rule; the edit note back under the signature; the edit note unstyled (16 px,
the post's size); the author details out of the shared rule (16 px); the
signature full size; the signature not grey
(`rgb(10, 10, 10)`, the post's colour); the rule full width (618 px against
325).

**Seen on dev, for step 8: an attached video is wider than the card on a
phone**, and the card hides the overflow. At 360 an embed's title ends
mid-word. The embed's `<iframe>` has a fixed width. Brian chose step 8 for
the fix, which is about video attachments.

**The tools row sat above empty card** wherever the author card was the
taller: the post card stretches to match (`height: 100%`) and the spare height
fell below its tools. **Brian chose (2026-11-06) to put the spare height above
the tools.** `.sg101-card` is a column flexbox, its `.card-section`s grow, and
the tools row doesn't. On phones the author card stays hidden:
`.show-for-medium` is `display: none !important`, which beats the `flex`.
`main.min.css` gains three rules and `.sg101-card{height:100%}` becomes one
with `display:flex;flex-direction:column`. **Test:**
`test_the_tools_sit_on_the_bottom_of_a_short_post`, at 1280, a one-line post
beside an author card with a location and a flag. It failed first with 118 px
under the tools; removing the `flex-grow` or the `display: flex` from the
built CSS each brings back the same 118 px, restored by hash. On the three dev
posts afterwards, the gap is 1 px (the border) at 360 and 1280, and the author
card hidden at 360 and shown at 1280.

**The tools row's layout (Brian, 2026-11-06):** right-aligned, more padding,
and the stranger tools on a line of their own. The row is a wrapping flexbox
with `space-between`: Top stays on the left, and the icons, now in a
`.forum-post-tool-icons` group, go right. Each icon is 1.25 rem with 0.25 rem
by 0.5 rem padding, which is also a bigger target to tap. The stranger tools
take `flex-basis: 100%` and `text-align: right`. **Test:**
`test_the_tools_sit_right_with_the_stranger_tools_below`, as a moderator on a
stranger's post at 1280: both lines end at the section's right edge, and the
stranger tools start below the icons. A first version also checked the delete
button sat past halfway; that passed before the change, so it was replaced.
Removing `justify-content` from the built CSS leaves the icons 425 px short of
the edge; removing the stranger rule leaves those tools 276 px short, beside
the icons. Both restored by hash. Re-shot on dev at 360 and 1280: as intended,
no sideways scroll, the tools still on the card's bottom edge.

**Found, not fixed (#41): `flag_icon` 500s on a country code it doesn't know.**
`bio_tags.flag_icon` sets `name` only when the code is in `FLAG_DATA`, so any
other code raises `UnboundLocalError` and the page fails. The keys are
lowercase; the test first used `'US'` and got a 500. No dev profile has a
code outside the data (counted 2026-11-06), so it is dormant.

Suite and gate, separate runs, browser tests included: 1622 tests, OK, each.

## Step 7 task 02 — `topic.js`: quick reply, flag and delete — DONE 2026-11-06

`sg101/static/js/v3/forums/topic.js`, an ES module with no jQuery, loaded
on every V3 topic page (flag and delete are on every page; the reply box only
on the last). Every request goes through `core/http.js`; nothing calls
`alert()`.

- **Quick reply** takes the reply form's `submit`, so Enter works as well as
  the button. It sends `new FormData(form)` (body, `topic_id`, any
  `attachment` inputs) to `/forums/quick-reply/`, appends the returned card to
  `#forum-topic-post-container`, and clears the box. On failure the text
  stays and the message shows in a red callout above the button. The button
  is disabled and relabelled while it posts.
- **Flag and delete** keep today's `confirm()` wording. The server's reply,
  either way, shows in a callout at the end of that post's body. They are
  handled by one listener on the container, so a quick-replied post's tools
  work at once. **A fix, not parity:** `forums.js` bound them once at load,
  so a quick-replied post's tools did nothing until a reload.
- **Delete topic** keeps its `confirm()`; cancelling stops the submit.
  Without the script (this branch since step 6) the button deleted at once.

**Decisions (Brian, 2026-11-06), each the recommendation:**

- **The module lives at `js/v3/forums/topic.js`**, not `forums/static/js/`
  as the plan and design §4.4 say. From there it imports `../core/http.js`
  as the post box modules do, and `test_the_site_modules_import_only_hashed_files`
  covers it unchanged (it collects only `sg101/static/js/v3`). Step 8's and
  later modules follow it.
- **A deleted post fades (1.5 s, Web Animations) and is then removed**, so
  later posts re-alternate their colours. Today's page only hid it.

**A bug found on dev, after the tests passed:** the flag's callout went into
the author card. `post.querySelector('.medium-9 .card-section')` matches
against the whole document, and the page's own content column is a
`.medium-9`, so the post's first `.card-section`, the author card's,
matched. At 360 that card is hidden and the reply was never seen; from medium
up it would have shown in the author column. The browser test had checked
the callout's text anywhere in the post, which passes for hidden text. The
selector is now `:scope > .medium-9 .card-section`, and the test checks the
callout is visible inside the post's own card, at 1280 and in a new test at
360. Both failed before the fix.

**Tests.** `TopicScriptTestCase` in `forums/tests/test_browser.py`, 8 tests.
Each records every dialog, so an `alert()` fails it. Quick reply appends a
post in the next colour, clears the box, and a `window` marker survives (no
reload). A refused reply (the topic locked after the page loads, 403) keeps
its text and shows the message. Flag shows the reply in the post's card, at
1280 and 360; a cancelled flag sends nothing. A moderator's delete removes the
post from the page and the database. Flag works on a quick-replied post. A
cancelled topic delete leaves the topic. Plus a render test: `topic.js` loads
once on page 1 of 2, anonymous and signed in. All failed before the module.

**Eight mutations, each caught by its test and restored by hash:** the append
removed (2 posts, not 3); the box cleared on failure; the tools bound per
button at load (the quick-replied post's flag shows nothing); the script tag
removed (the render test, and flag); the delete-topic confirm not wired (no
dialog); `alert()` for the flag's reply; the selector without `:scope` (the
360 test); the `http.js` import without its semicolon (the real-tree test
names `js/v3/forums/topic.<hash>.js` importing the unhashed file).

**On dev**, as a moderator at 360 and 1280, with the flag and quick-reply
requests answered in the browser (`page.route`), so the database was
unchanged (posts, flags and topics counted before and after): the flag's
reply shows at the end of the post, green, and a refused reply keeps its text
under a red callout. No page errors.

`forums.js` stays: the old-design new topic, reply and edit forms load it
until step 8.

Suite and gate, separate runs, browser tests included: 1631 tests, OK, each.

## Step 7 task 03 — the walk, the icons, own-post tools — DONE 2026-11-09

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step07/task-03-walk.code-task.md`.
Branch `v3-forums-release-1`, on `532766a1`.

**The walk, by a headless probe** on the dev stack (data to 2026-10-07), the
debug toolbar off, mail to the console backend (`.env` sets no
`EMAIL_BACKEND`), so a flag sent nothing. Snapshot first:
`sg101-20261109-123029-before-step7-walk.dump`. Subjects by id: topic 41216's
last page (page 4), post 483917 for the permalink (30th of 72, so page 2),
post 485644 (topic 41534, email shown), post 485470 (a stranger's, topic
41505), member `Klas` (pk 7), moderator `CaptainSpringfield` (pk 12).
Sessions made directly through `AUTHENTICATION_BACKENDS[0]` and deleted after;
`last_login` unchanged, checked. At 360 and 1280, each role in its own
context, recording dialogs, page errors and main-frame navigations:

| Role | Checked | 360 | 1280 |
|---|---|---|---|
| anonymous | reads page 4; no flag button | ✓ | ✓ |
| member | permalink lands on page 2 with the post at the top | ✓ | ✓ (see below) |
| member | quick reply appends, next card colour, box cleared, no reload | ✓ | ✓ |
| member | flag: the reply in the post's own card, no reload | ✓ | ✓ |
| moderator | delete removes the member's reply in place, no reload | ✓ | ✓ |
| moderator | delete topic asks; cancel stays on the page | ✓ | ✓ |
| all | dialogs `confirm` only, no `alert()`; no page errors | ✓ | ✓ |

Two checks failed first, neither in the card. **At 1280 the permalink check
failed** on the post's top at −0.x px: it lands, and the probe's `top >= 0`
was too strict. **At 360 the moderator's page scrolls sideways** by 63 px:
the header's Logout ends at 423 for the long username, which is plan step 15.
The member's page at 360 has none.

**What the walk left in the dev database: nothing.** Its two replies were
deleted by the walk itself, and their flags with them (cascade). Topic and
forum counts and `last_post` matched the before-state. Put back by hand: the
view counts of the three topics opened, two `TopicLastVisit` rows, and the
`end_date` of three `ForumLastVisit` rows. Two were recorded before the walk.
The third, the moderator's for forum 6, opened by the stranger's post, was
not, and took its value from the snapshot. A state record taken
after cleanup was identical to the one before. **Redis had drifted before the
walk:** `rebuild_redis --check` found 11 problems, with the public post count 5
high and the topic count 2 high, where the walk added 2 posts and no topics.
Rebuilt; it matches.

**Decisions (Brian, 2026-11-09), each the recommendation:**

- **Quote is `fi-quote`**, the bare “ ” mark. `fi-comment-quotes` and PM's
  `fi-comment` were both speech bubbles, side by side in the tools row.
- **The other six icons stay:** edit `fi-pencil`, flag `fi-flag`, delete
  `fi-trash`, email `fi-mail`, acquaintance `fi-check`, spammer `fi-skull`.
- **Flag, PM and email are hidden on your own post.** The old card shows all
  three, and the walk flagged the member's own reply. A quick reply is
  always the poster's own, so it now has none of them.
- **The phone layout and the anonymous flag** were settled in task 01 (under
  task 01 above) and looked right in the shots: the moderator's six icons fit
  at 360.

**Tests.** In `PostCardTestCase`, flag, PM and email are now absent for the
post's author as well as for anonymous visitors. The quick-reply test checks
the moderator's own reply has none of the three. All four failed before the
template change, each only on the author. **Browser:** `TopicScriptTestCase`'s
posts are now another member's (`author`), as the member flagged their own.
`test_flag_works_on_a_quick_reply` became
`test_tools_work_on_a_quick_reply`, a moderator deleting their own quick
reply, since nobody else's quick reply is on the page. **bio's
`test_forum_post`** now views the topic as another member, as the post's
author no longer sees a `mailto` on it. Its point is the address shown to
other people.

**Three mutations, each caught and restored by hash:** flag shown on your own
post (the flag test and the quick-reply test); PM and email shown on it (the
PM, email and quick-reply tests); the tools bound to each post at load
instead of the container (`test_tools_work_on_a_quick_reply`, which fails on the
post still being there, after the reply was appended).

**Re-shot** at 360 and 1280: Klas's own post shows quote and edit only; on
others' posts the member gets quote, flag, PM, email and the moderator all
six. No page errors; the moderator's 63 px at 360 is the header again.
Screenshots stay in the session scratchpad.

**Still open, carried forward:** V3's `.quiet` turning grey (plan step 8);
#41 (`flag_icon`); the header at 360 (plan step 15).

Suite and gate, separate runs, browser tests included: 1631 tests, OK, each.

**Step 7 is complete** (2026-11-09): the V3 topic page has every capability
of today's, run by `topic.js`, walked on dev and ticked in the plan. Not
deployed: forums release 1 ships at the end of step 8.

## Step 8 task 01 — `.quiet` is one grey — DONE 2026-11-10, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step08/task-01-quiet-grey.code-task.md`.
Branch `v3-forums-release-1`, on `12c3d891`.

**Brian chose `#555` at `0.875rem`** (2026-11-10), the post card's own grey,
over the plan's Blueprint `#666` at `smaller`. He chose after a three-way
comparison on dev (today, `#666`, `#555`; topic page, photo of the day,
store; 360 and 1280), each variant injected into the page by the probe. With
`#666` the card had two greys: the posted date lighter than the author details
and edit note beside it.

**The fold-back follows from that choice.** `.quiet` in `_sg101.scss` is now
`color: #555; font-size: 0.875rem`. The card's author details, edit note and
signature carry `quiet` and keep their own classes for the closer paragraph
spacing and the short rule only.

**A link keeps the link colour when `quiet` is around it, not on it** (Brian).
`<a class="quiet">` turns the link grey, because a class rule beats `a`, so the
"Top" links lost their green. The class moved to a wrapper, as the store's
"Back to Top" already had it: `<span class="quiet"><a href="#top">` in
`display_post_v3.html` and `topic.html`, `<p class="quiet"><a href="#top">` in
`ygroup/v3/thread.html`. The comment on `.quiet` says so.

**Pages it reaches** (templates grepped): the topic page and post card,
`ygroup/v3/thread.html` and `post.html`, photo of the day, the store, and the
band map (`bandmap/map.html`, through `bandmap_base.html`, not in the task
file's list). Old-design pages use Blueprint's rule and are unchanged.

**Contrast**, computed from the Sass colours with the cards at 50% over white,
not measured from pixels: `#555` is 7.46 on white, 6.14 on the odd (surf
green) card, 6.11 on the even (blue) card, 6.81 on the stranger highlight.
`#666` would have been 5.74, 4.73, 4.71 and 5.25.

**Measured on dev after the change**, computed style: every `.quiet` on the
five pages is `rgb(85, 85, 85)` at 14 px; the "Top" and "Back to Top" links
are `rgb(50, 147, 166)` at 14 px. Before: `.quiet` was the body colour at
13.33 px. Before and after shots at 360 and 1280 are in the session
scratchpad, not the repository. A second `npm run build:css` left
`main.min.css` byte-identical.

**Also fixed:** `<i … /></i>` in `ygroup/v3/thread.html` and `post.html` (the
permalink icon) became `<i …></i>`. Browsers tolerated it; Django's
`assertContains(html=True)` refused to parse the page.

**Tests.** `PostCardTestCase.test_quiet_text_is_one_grey` (every `.quiet` on
the topic page, at least six, is `#555` at 14 px),
`test_the_top_links_look_like_links` (both "Top" links have a card link's
colour at 14 px), and `ygroup/tests/test_views.py`, the app's first test (the
thread's "Top" is a link inside `p.quiet`). The red run failed all three. The
view test `test_a_rule_then_the_signature_after_the_edit_note` matched the
signature's exact class list; its regex now allows more classes.

**Mutations**, each restored byte-identical (CSS rebuilt and checked): `.quiet`
without its colour (7 subtests fail); the card's "Top" and the topic's "Top"
each with the class back on the link (fail on colour, `rgb(85, 85, 85)`
against `rgb(50, 147, 166)`); the edit note without `quiet` (caught by
`test_what_is_about_the_post_steps_back_from_it`); the thread's "Top" back on
the link (the ygroup test). Five of five caught.

**Probe footprint.** The shots were taken anonymously; each view of topic
41216 adds to `view_count`, which was read first (9820) and set back after
each run. No other writes. For the before shots of the Yahoo group thread and
the band map the change was stashed and popped; the diff's hash matched
before and after.

Suite and gate, separate runs, browser tests included: 1634 tests, OK, each.

## Step 8 task 02 — the video button and the attachment list — DONE 2026-11-11, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step08/task-02-video-button.code-task.md`.
Branch `v3-forums-release-1`, on `e8f8b9e7`.

**What it is.** `{% post_box field video=True %}` adds a video button
(`fi-video`, Brian's suggestion; shown on phones). `post_box_modals.html`
included `with video=True` adds the video modal and a
`<template id="attachment-entry">`. `post_box/video.js` POSTs `q` to
`/oembed/fetch/`, fills a copy of that template (embed, Remove, hidden
`attachment` input) into the active post box's form's `[data-attachments]`
list, and closes the modal; an error shows in the modal's callout, the URL kept.
Remove is one listener on the document, so it works on server-rendered entries
too (the edit form, task 03). `{% post_attachments form %}` (in `forum_tags`:
it needs the forum form, and `core` imports no app) renders the list from a
bound form's posted ids in posted order, unknown ids left out, or an unbound
edit form's `post.attachments` by `attachment__order`. The entry markup is one
include, `core/v3/attachment_entry.html`, used by the tag and by the
`<template>`, so server and script can't drift.

**Where the module loads.** `post_box.js` imports `video.js`; `initVideo` is a
no-op without `#video-form`, like `hot_link.js`. One entry module for the post
box, at the cost of about 2 KB on pages without video.

**Quick reply.** `new_post_form.html` has the button, the list in its "Video
Attachments" fieldset (the old empty `#attachment` div is gone) and the modals
`with video=True`. `topic.js` empties the list after an accepted reply; a
refused reply keeps it, as it keeps the text.

**Video width: every YouTube and Vimeo player fills its column at 16:9**
(Brian, 2026-11-11), by one rule in `_sg101.scss`: `iframe[src*="youtube"],
iframe[src*="vimeo"]` get `width: 100%; height: auto; aspect-ratio: 16 / 9`.
Any other embed keeps its provider's size, capped by `max-width: 100%` on
`.forum-attachment iframe` (SoundCloud and ReverbNation, 35 rows, fixed height).

How it got there. Brian first chose the cap alone, over scaling each embed at
its own ratio, on my claim that a 16:9 box would distort the ~40% of embeds
that are 393x295. **That claim was wrong:** a YouTube or Vimeo iframe holds a
player, which letterboxes the video inside whatever box it is given; nothing
stretches. Then dev showed that `sg101.js` already wrapped every YouTube and
Vimeo iframe on a V3 page (src containing `youtube` or `vimeo`) in
Foundation's `.flex-video`, 4:3 and full width, once, at page load: 16:9
videos letterboxed top and bottom at every width, and iframes added later
(the attachment list, a quick reply's post) not wrapped at all. Brian asked
whether to do it differently; the jQuery block is deleted and the CSS rule
replaces it, so a player is the same shape whenever it arrives. The selector
matches what `sg101.js` matched, so the store's two `youtube-nocookie.com`
embeds are still covered.

Dev data, measured: 14,828 `Oembed` rows; iframe sources 14,209
`www.youtube.com/embed/`, 61 `player.vimeo.com/video/`, 32 SoundCloud, 3
ReverbNation, 523 not an iframe (old link markup). Other V3 iframes: news
`Story.short_text` (22 YouTube, 1 Vimeo), the store (2 `youtube-nocookie`),
the calendar (Google, untouched). Old-design pages don't load `main.min.css`.

Measured on dev, anonymous, before and after, at 360 and 1280 (topics 41527
16:9, 41530 4:3, 41499 SoundCloud, a Vimeo topic; news stories 641 and 605;
the store): every YouTube and Vimeo iframe went from 4:3 to 16:9 at its
column's full width, e.g. 306x230 to 306x172 in a card at 360, 619x464 to
619x348 at 1280, the store 870x653 to 870x489; SoundCloud unchanged (306x295
at 360, 480x295 at 1280); no page scrolls sideways at either width. A 4:3
video now shows bars at its sides. Shots in the session scratchpad.

**Toolbar at 360**, measured on dev: 7 phone buttons (link, smiley, hot-link,
upload, video, preview, help), one row, the menu not overflowing. The page
does scroll 9 px for the probe's member: the header's logout button (plan
step 15), not the toolbar. `test_the_reply_box_fits_a_phone` covers the
toolbar in the suite.

**Tests.** `core/tests/templatetags/test_core_tags.py`: button only with
`video=True` and shown on phones; modal and `<template>` only with
`video=True`, the form posting `q` to `oembed-fetch_media`.
`forums/tests/test_forum_tags.py` (new): empty list; posted ids in posted
order with an unknown one skipped (fixture order is not id order); an edit
form in `order` (neither id nor embed order); a posted edit form shows what
was posted. `VideoAttachmentTestCase` in `forums/tests/test_browser.py`, from
`Oembed` rows so nothing leaves the test (the players' own requests answered by
`context.route`), errors by `page.route`: an added video's id is in the
reply's request, the post shows it, the list empties; a removed one isn't
sent; a 400 shows its message in the modal with no dialog; a refused reply
keeps the list; at 360 a posted video fits its card and an added one fits the
screen; a posted YouTube video fills its card at 16:9 at 360 and 1280, with
nothing holding a taller space below it; Vimeo too; an added video and its
quick reply's post are 16:9; a SoundCloud player at 360 keeps 295 px and fits.
Red runs: all 13 first tests failed (two negative tests passed before any
code, as they must); of the 16:9 tests, all but SoundCloud's (unchanged
behaviour) failed against the 4:3 wrapper.

**Mutations**, each restored byte-identical (`main.min.css` rebuilt and
hash-checked), 18 of 18 caught: button always shown; button
`hide-for-small-only`; modal always shown; reply sent without attachments;
list not cleared; list cleared on failure too; posted order reversed; edit
order by attachment id; unknown ids kept (KeyError); Remove does nothing;
error not shown; no width cap; the jQuery wrap put back; no `aspect-ratio`;
no `width: 100%`; YouTube not matched; Vimeo not matched; every iframe matched.
Two were first survivors, both test gaps, not bad mutations. The width cap's:
the list test measured the iframe against its own list, and a fieldset widens
to fit a 480 px iframe, so the list grew with it; it now measures against the
window and the page's scroll. The jQuery wrap's: under the new rule a wrapped
iframe is still 16:9, inside a 4:3 wrapper that leaves an empty band below
it, and the test measured only the iframe; it now also checks the height of
what holds it.

**Probe footprint.** Dev, as an existing member through a session made
directly (no login signals), the quick-reply request blocked by `page.route`,
the video added from a saved `Oembed` row. Saved first and restored after,
checked equal: the member's `ForumLastVisit` and `TopicLastVisit` rows for the
topic opened, and the view counts of topics 41527, 41499, 41530. The session
row was deleted. Screenshots stay in the session scratchpad. The before/after
width probe was anonymous; its only writes were the four topics' view
counts, read first and restored, checked equal.

**A race in the first draft of these tests.** One full-suite run errored in
two of them: `deadlock detected` flushing `test_sg101`, then the next test's
setUp hitting the user the failed flush left behind. `reply()` returned once
the quick-reply request was sent, so `test_a_removed_video_is_not_sent` could
end while the live server was still saving the post, and the teardown's
TRUNCATE deadlocked with it. `reply()` now waits for the response to finish.
`forums.tests.test_browser` then passed three runs in a row, and the suite
and gate below.

Suite and gate, separate runs, browser tests included: 1653 tests, OK, each.

## Step 8 task 03 — the posting forms on V3, `forums.js` removed — DONE 2026-11-12, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step08/task-03-posting-forms.code-task.md`.
Branch `v3-forums-release-1`, on `1828db61`.

**The three pages are V3.** `new_topic`, `new_post` and `edit_post` set
`V3_DESIGN` and extend `v3/base.html`. They share one form template,
`forums/v3/post_form.html`: the subject (new topic, and editing a first
post), the post box with the video button, sticky and locked for moderators,
the submit button (`#forum-post-submit`), and the Video Attachments fieldset
holding `{% post_attachments form %}`; the modals are included `with
video=True`. The template renders only the fields it names. `new_post` shows
"This topic is locked." or the no-permission text in a callout when the
member can't post. `edit_post` shows the post on `display_post_v3.html`
inside the topic page's `#forum-topic-post-container`, and loads `topic.js`,
so the card's flag and delete work as they did with `forums.js` (my choice;
tested). The subject inputs lost their inline widths (`width:70%`, `90%`);
the body widgets keep their unused `markItUp smileyTarget` classes, as the
quick reply's always had.

**Quick Search** is `sg101/static/js/v3/forums/quick_search.js`: the subject
GETs `/search/topics/` through a new `get()` in `core/http.js`, the fragment
goes under the subject (`[data-quick-search]`), errors and an empty subject
show in a `status.js` callout, the button disables while searching, and Hide
removes the results. The fragment (`search/search_topics.html`) gets
Foundation's `fieldset` and a `small secondary button` Hide, now also under
"No results found". `search/urls.py`, `search/views.py` and the quick search
tests' comments name the new module instead of `forums.js`.

**Quick Search beside the subject (Brian, 2026-11-12):** from medium up the
button sits on the subject's line, in a `.quick-search-field` flex row
(`_sg101.scss`); stretched, it takes the input's height, since both keep
Foundation's bottom margin. On a phone it stays under the subject. The label
moves out to sit above the row only when Quick Search is on, so the
first post's edit page keeps the label that wraps its input. **The button
reads as the magnifying glass and "Search" (Brian, 2026-11-12)**, its title
still "Search for similar topics". While a search runs, only the words, in a
`<span>`, change to "Searching…", so the icon stays. The icon comes first, as
leading icons name the action (trailing ones mean direction: an arrow, a
caret). From medium up the button is a flex box, to centre its words when
stretched, and a flex box drops the space between icon and `<span>`: Brian saw
none on desktop. The space is gone from the markup and the icon has a 0.4em
right margin at every width instead.

**Hidden fields removed:** `NewTopicForm`'s `attachment` and `PostForm`'s
`post_id`, with their comments. **`KeyError` fixed:**
`AttachmentProcessor.save_attachments` skips an id with no `Oembed` row,
numbering the rest from 0; the failing test came first (red run:
`KeyError: 999999`).

**"Need help?" (Brian, 2026-11-12): removed.** It first moved into the video
modal, opening topic 18843 ("Embedding Videos") in a new tab. On testing, that topic's
images are broken and its advice dated, so Brian dropped the link: nothing links to
the topic now, and the tests assert it. The modal's own text explains how to attach.

**Deleted**, each after a grep of every template, both static trees, Python
and tests: `forums/static/js/forums.js`; `forums/views/attachments.py`
(`fetch_attachments` was all it held) and the URL `forums-fetch_attachments`;
`oembed.views.fetch_saved_media` and `oembed-fetch_saved_media`; the
`show_form` tag and `forums/show_form.html`; `forums/display_post.html`. Its
last user gone, **also deleted (Brian: delete the orphans too)**: the
`post_edit_button` tag and `forums/post_edit_button.html` (only
`display_post.html` used them), and `user_photos/image_forms.html` (only
`show_form.html` included it). The `{# show_form ... #}` comment in
`topic.html` went too. No tests existed for the two endpoints.

**Left orphaned, not deleted (outside this task):** with
`image_forms.html` gone, no template loads markItUp (grep: only
`comments/markdown_preview.html` mentions it, and it loads nothing), so
`static/js/markitup/` and its `set.js` image dialogs, `jquery.form`, and the
old `user_photos.views.upload_ajax` (`user_photos-upload_ajax`, still
tested) have no page using them. The plan's later step already removes
markItUp and its `script_tags` entries (plan.md, around line 528);
`upload_ajax` and `jquery.form.min.js` are not on that list.

**Tests.** `PostingPagesTestCase` (`forums/tests/test_views.py`): each page
V3 with the video post box, the video modal, the list, `post_box.js` once, the
help link once, and no `forums.js`, `jquery.form`, markItUp or jQuery UI; new
topic has the subject, Quick Search and its module, sticky and locked only
for a moderator; new post has neither; `?quote=` fills the body (the
form's value, exactly); a locked topic says so with no post box; edit shows the
V3 card, and the subject only for a first post; edit lists the saved videos
in `order`, once each; a new topic, a new post and an edit re-shown after an
error keep what was posted; an unknown id is skipped and the post saves; the
forms carry no field beyond `name` and `body`; the old URLs 404 and the
deleted files are gone. Two `V3PagesTestCase` tests used new topic and edit
post as their old-design examples; they now use `mod_forum` and
`mod_topic_move`. `test_edit_page_keeps_the_old_card` is removed. The help
link, now removed: a core tag test and the posting and topic pages' tests
assert nothing links to topic 18843. `PostingPagesBrowserTestCase`: start a topic with a video,
reply with a quote and a second video, edit the reply to add the first
(saved attachments `[two, one]`, no request to a removed endpoint, no
dialog); Quick Search results under the subject and Hide; its error in a
callout; an empty subject asks for one and sends nothing; the button
beside the subject at 1280 (same top and height, within 24 px of it) and
under it at 360, with no sideways scroll; the icon and "Search", becoming
"Searching…" with the icon kept while the request is held, then back; the
same gap, at least 3 px, between icon and words at 1280 and 360 (red run: 0 px
at 1280). **One flaky run, fixed:** the layout test first shrank a page
loaded at 1280 to 360 and measured the subject and the button with two
`bounding_box()` calls. A resize reflows the header, and in one full gate run
of three the reflow fell between them: "422 not greater than or equal to
597.875", the subject 176 px lower than the button that sat under it. Passed 5
of 5 alone; a probe subclassing the case reproduced it. Both layout tests now
load the page fresh at each width and take both boxes in one `evaluate`
(`boxes()` in `test_browser.py`), so a reflow cannot split a measurement;
ten runs in a row passed, and the three layout mutations are still caught. (A
guess that the header's known 2 px overflow at 360 was to blame was wrong: the
probe found no overflow at 360, fonts loaded or blocked.) a moderator flags
from the edit page's card. `add_video` and `PLAYERS` are now module level in
`test_browser.py`, shared with `VideoAttachmentTestCase`.

Red run: 19 of the new tests failed or errored. Those that passed before any
change guard behaviour the move must keep: the quote, the moderator fields,
the locked text, the first post's subject, and new post without a subject.

**Mutations**, each restored byte-identical, 20 of 20 caught: `new_post`
without `V3_DESIGN`; `?quote=` ignored; the `KeyError` fix undone; the form
without the attachment list; without the video button; without sticky; edit
without the card; edit without `topic.js`; new topic without
`quick_search.js`; the search error not shown; Hide doing nothing; an empty
subject sent; the help link back in the modal (5 failures across the
three tests); the help link back under the quick reply's list; the layout
rule without flex; the layout rule at every width; the busy text set on the whole button
(the icon lost); the icon's margin from medium up only (0 px at 360); `PostForm.post_id` back; `NewTopicForm`'s hidden
`attachment` back. The last two first ran against the edit page's HTML and
`post_id` **survived**: the new template renders only the fields it names,
so a hidden field added back never reaches the page; the mutation could not
reproduce the fault there. The form-level test was added so a template that
renders every field can't bring the double-sent ids back; both are caught
by it.

**Dev check**, 360 and 1280, as a member (the author of post 485249, two
videos, not a first post) and a moderator: every page V3 with the video
button; new post `?quote=` filled; edit lists both videos (scrolled into
view, all four iframes load: 619x348 in the card, 786x442 in the list);
the moderator's new topic has Sticky and Locked. The only sideways scroll at
360 is the header's logout button (2 px for the member, 63 px for the
moderator; plan step 15). Console 404s are dev media missing (a photo of
the day thumbnail, an avatar), not these pages. Dev's search index holds 4
documents, so the Quick Search answered "No results found", rendered with
Hide. **Footprint:** two sessions made directly, deleted after; GETs that
write nothing; one Quick Search, which logs a line. Screenshots stay in the
session scratchpad. On Brian's dev run, `reindex_search --model forums.topic`
indexed 35344 topics, so Quick Search there now finds real matches.
Screenshots of the new topic form at 1280 and 360 match the layout above.

Suite and gate, separate runs, browser tests included: 1676 tests, OK, each.

## Step 8 task 04 — the confirmation pages on V3, and `nav.js` — DONE 2026-11-14, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step08/task-04-confirmation-pages-and-nav.code-task.md`.
Branch `v3-forums-release-1`, on `798f5610`.

**The three confirmation pages are V3.** `new_topic_thanks`,
`favorites_status` and `subscription_status` set `V3_DESIGN`, and their
templates extend `v3/base.html`; nothing else in them changed but two slips
of wording, both approved by Brian: the thanks page no longer shows a space
inside the opening quote (`&quot;` and the link were a line apart), and the
subscription page says "unsubscribed **from**", not "to". The `v3-dev`
versions were identical to today's, so there was nothing to port.

**`sg101/static/js/v3/forums/nav.js`** drives both select boxes: each is
marked `data-forum-nav`, and its Go button takes the browser to the chosen
option's URL. **Brian chose a click on Go** over a `<form>` and its `submit`:
with no server endpoint to send the choice to, a form makes nothing work with
JavaScript off, so it gains nothing. The jump box lost its unused
`<form action=".">` wrapper, and both boxes lost their ids, which nothing else
used. Each `<select>` gained an `aria-label` ("Forum", "Topics"), since
neither has a visible label (my addition, not in the task file).
`index.html`, `forum_index.html` (which now loads `static`) and `topic.html`
load the module. **`jump_box.js` is deleted.**

**`forum_query.js` stays until step 9.** `topic_list.html`, `post_list.html`
and `manage_topics.html`, still on `base.html`, include it with the old
`forums/forum_query.html`. Step 9 converts those pages and **deletes
`forum_query.js`**;
`ForumNavTestCase.test_old_pages_keep_the_inline_forum_query_script` will
then fail by design and goes with it.

**Tests.** `ConfirmationPagesTestCase` (`test_views.py`) follows each POST's
redirect (new topic; favorite and unfavorite; subscribe and unsubscribe) and
checks the V3 template and flag, the V3 crumb, the link to the topic, and the
wording of each branch. `ForumNavTestCase` checks that the three V3 pages
load `nav.js` once with one `data-forum-nav` box and no inline navigation
script, that the `jump_box.js` template is gone, and that an old list page
still gets `forum_query.js`. `ForumNavBrowserTestCase` (`test_browser.py`)
chooses and clicks Go from the topic page's and the forum page's jump box and
the index's query box, and expects the chosen URL. Red run: 9 of the 10
failed; the old-page test passed, as it guards what must stay.

**Mutations**, each restored byte-identical, 13 of 13 caught: each of the
three views without `V3_DESIGN`; the subscription page back on `base.html`;
the space back inside the quote; "unsubscribed to" back; `nav.js`'s selector
broken; `nav.js` going to the first option whatever is chosen; the index with
the inline script and no `nav.js`; the query box without `data-forum-nav`;
the topic page without `nav.js`; the old topic list without
`forum_query.js`; `jump_box.js` restored.

**Dev check**, 360 and 1280: the three confirmation pages as a member
(topic 41482), the index and a forum page anonymously. Every page V3 with its
crumb; the select and Go on one row at both widths; Go went to
`/forums/unanswered/` from the index and `/forums/forum/gear/` from a forum
page. The only sideways scroll is the header's logout button at 360 for the
member (2 px; plan step 15). Console 404s are dev's missing photo of the day
thumbnail. The topic page's jump box was not opened on dev (viewing a topic
bumps `view_count`); it is the same include as the forum page's and is
covered by the browser test. **Footprint:** the probe ran three times
and a width probe once, each with one session made directly and deleted
after, `last_login` unchanged; GETs that write nothing. Screenshots
stay in the session scratchpad.

Browser tests (`make test-browser`), suite and gate, separate runs: 117
browser tests OK; suite and gate 1685 tests, OK, each.

## Step 8 task 05 — the release 1 walk, the worker's mail, shipping — walked 2026-11-16, shipped 2026-11-18

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step08/task-05-walk-and-ship.code-task.md`.
Branch `v3-forums-release-1`, on `a4682a9e`.

**Setup.** A headless Chromium probe on the dev stack (data to 2026-10-07),
the debug toolbar off (`DEBUG_TOOLBAR=False`), mail to the console backend
(`.env` sets no `EMAIL_BACKEND`). Snapshot first:
`sg101-20261116-184642-before-release1-walk.dump`. Subjects by id: member
`Klas` (pk 7), subscriber `Tiki` (pk 6), moderator `CaptainSpringfield`
(pk 12), forum 4 (`shallow-end`) for the demo, topic 41216 page 4 for a long
existing topic. Videos: two YouTube `Oembed` rows already in dev's table
(5320, 5322), so `/oembed/fetch/` answered from the database and nothing went
to YouTube; the players' own requests were answered in the browser. Sessions
were made directly through `AUTHENTICATION_BACKENDS[0]` and deleted after;
`last_login` was unchanged (checked). **The worker was restarted first:** it
had been up 13 days, so it was still running modules from before the branch's
changes. **Redis had drifted before the walk** (`rebuild_redis --check`: 9
problems, the public post and topic counts each 2 high). It was rebuilt
before the walk so the check after it would mean something; the drift is
#43.

**The demo**, as the member at 1280, real writes: new topic with video 1 →
the thanks page (topic 41542) → the topic shows one embed → the first post's
quote tool opens `new_post?quote=` with `*Klas wrote:*` and the quoted text →
reply with video 2 → the reply shows one embed → its edit tool opens
`edit_post` with the one video listed; video 1 added, 2 listed → after saving,
the reply shows **two** embeds → Save to favorites → `favorites_status` → back
on the topic, Subscribe via Email (Klas was not auto-subscribed) →
`subscription_status`. Every page in the path is V3. No page errors, no
dialogs, no sideways scroll.

**The subscription mail, sent by a real worker.** The subscriber subscribed
from the topic page; then the member sent a quick reply (200). The worker's
log shows `forums.tasks.new_post_task` received and succeeded. The console
backend printed the mail (subject `[SurfGuitar101.com] Topic Reply: <topic
name>`, from `admin@surfguitar101.com`), and the mail log line recorded
`category=topic_notification outcome=sent`. The demo's own reply sent no mail,
as the topic's only subscriber then was its poster, who is excluded.

**The walk**: 10 pages (`index`, `forum_index`, the demo topic, topic
41216's page 4, `new_topic`, `new_post`, `edit_post`, `new_topic_thanks`,
`favorite_status`, `subscription_status`), × anonymous, member and moderator
× 360 and 1280: 60 loads, all 200.

| Role | Pages | V3 | Page errors | Sideways scroll |
|---|---|---|---|---|
| anonymous | 4 open; the 6 that need a login go to `/accounts/login/?next=`, which is V3 too | ✓ | none | none |
| member | all 10 | ✓ | none | none |
| moderator | all 10 | ✓ | none | **63 px at 360**, none at 1280 |

The moderator's 63 px is the header: the logout form ends at 423 for the long
username, the same 63 px as step 7 task 03 (plan step 15). The page bodies
don't overflow. No `blueprint` stylesheet on any page. The only failed requests
are dev's missing media: the photo of the day thumbnail and 6 members'
avatars, all 404. Screenshots (71) stay in the session scratchpad.

**What the walk left in the dev database: nothing.** The demo topic (3 posts,
its attachments' links, subscriptions and favorites) was deleted through
`forums.views.main._delete_topic`, the function the moderator's delete
runs. A state record (table counts, every forum's counts and `last_post`, the
opened topics, the three members' `last_login`, post count, subscriptions,
favorites, and all their `ForumLastVisit` and `TopicLastVisit` rows) was
diffed before and after. Four differences, all put back by hand: topic 41216's
`view_count` (+6, one per signed-in role and width); four `ForumLastVisit`
rows (forums 4 and 7 for the member and the moderator) back to their values
from before; the subscriber's new forum 4 row deleted; and **the member's
`forum_post_count` (+3)**. `_delete_topic` leaves authors' counts alone on
purpose, as its docstring says; filed as #42. The record after
cleanup was identical to the one before. Redis then read 3 posts and 1 topic
high, exactly the deleted topic, since deletions never decrement those counts
(#43). Rebuilt, and it matches.

**Found, not fixed, filed 2026-11-16:**

- **#42:** deleting a topic leaves its posts in the authors' post counts
  (deliberate per `_delete_topic`'s docstring; filed as an enhancement to
  revisit that choice).
- **#43:** Redis's public post and topic counts are `INCR`-only, recounted only
  when the key is missing, so every deletion leaves them high on production
  too. This is the drift found before this walk and before step 7's.

**Still open, carried forward:** #41 (`flag_icon`); #42; #43;
`forum_query.js`, deleted in step 9; steps 13 (phone banner), 14 (tablet
widths) and 15 (phone header, the moderator's 63 px above).

Suite and gate, separate runs, after the walk: 1685 tests, OK, each.

**Brian's style pass, 2026-11-17 to 11-18, after the walk.** Three commits,
CSS and one template, before merging:

- `1a988774`: tables. Opaque white and light-green rows (the translucent
  stripe stacked to twice its strength), collapsed mid-green cell borders,
  links hover red and underlined.
- `180ab513`: topic posts. Opaque colours cycling by position through white,
  light foam green and light sonic blue, each post's header a stronger shade
  of its body (the translucent header stacked on its card the same way);
  darker header links (the site green was about 3:1 there); a gap between
  posts. Two tests that pinned the old two-colour CSS and the header's link
  colour were updated and mutation-checked.
- `10354c72`: post tools grey (#767676) until hovered or focused; the edit
  note italic; the author card grouped as avatar, facts, and the flag leading
  the badge row. A narrower author column was measured and dropped: at
  `large-2` a window just over 1024 px leaves about 130 px for a 100 px avatar.

Suite and gate, separate runs, after the style pass: 1685 tests, OK, each.

**Shipped 2026-11-18.** `main` merged into the branch (`e7620c53`), CI green;
`main` fast-forwarded to it, CI green. Brian deployed (`git pull`,
`make prod-up`; no migrations) and checked live: the site looks right. Branch
`v3-forums-release-1` deleted, remote and local. **Forums release 1 is live;
step 8 is complete.**

## #44: years-old posts marked new — fixed 2026-11-20 (`061b67b4`)

Seen by Brian on the dev stack, after a test reply in topic 23946 (501 posts,
26 pages, from May 2014). Not this plan's work: the read-tracking logic is
from 2009, and the old forums showed the same per-post marker (`icons/new.png`
in `display_post.html`, present at `cutover-2026-10-07`). V3's shiny
`fi-burst-new` only made it noticeable. The issue holds the cases and the
replay.

**The cause.** Read tracking keeps a window of at most 14 days per forum
(`THRESHOLD`), but only the forums index enforced it, and only when its
catch-up ran. Two paths escaped it. Reading an earlier page of an old topic
recorded a `TopicLastVisit` dated from that page's last post. Reaching a topic
without loading the forums index left a stale window, and every post after its
`end_date` counted as new.

**Replayed on topic 23946, measured.** The viewer's records were restored to
their state just before the reply was seen, and the pages were requested in
order inside a transaction that was rolled back; the records were compared
before and after, and were unchanged. On the old code, page 1 showed 0 of 20
posts as new and recorded its last post (2014-07-05) as the visit. Pages 2, 13
and 25 each showed 20 of 20, and page 26 showed the new reply. With the fix,
only the reply. So the burst first reported on page 1 was on a later page;
from the records' state page 1 cannot show it. One input was assumed: the
forum window as the 2026-11-19 catch-up left it. Any later `end_date` gives
the same result for posts from 2014.

**The fix.** `read_floor()` in `forums/unread.py`: the later of `begin_date`
and 14 days ago. The topic page, a forum's topic list, the Unread Topics page
and "jump to first unread" apply it where they read the records, so stale rows
need no data migration. A clamp where `_update_last_visit` writes was tried
first and removed, once no test could tell it apart from no clamp.

**A behaviour change, Brian's choice.** For a topic with no
`TopicLastVisit`, the topic list counted posts after `begin_date` as unread,
and the topic page only those after `end_date`. A topic could be listed as new
with no new post on its page. The topic page now follows the list. The
characterization test that pinned the old rule is now
`test_without_tlv_posts_after_begin_date_are_unread`.

**Tests**, in `forums/tests/test_unread.py`: `UnreadFloorTests` (6) and
`TopicListFloorTests` (5), and the changed test. All were written first and
seen to fail on their intended assertion.

| Mutation | Failed |
|---|---|
| the topic page ignores the floor (`begin_date` only) | `stale_window_without_tlv`, `ancient_begin_date` |
| the floor ignores `begin_date` | `catchup_inside_threshold`, `without_tlv_posts_after_begin_date`, `topic_updated_before_window_is_read` |
| the topic page without a TLV uses `end_date` | `without_tlv_posts_after_begin_date`, `reading_an_earlier_page`, `with_tlv_posts_after_last_visit` |
| the topic list's per-topic check uses `begin_date` | both `topic_list` tests, once each had a recent second topic; at first the whole-forum shortcut hid it |
| the Unread Topics page filters on `begin_date` | `unread_topics_page` |
| the jump starts from `begin_date` | both `jump_to_unread` tests |
| the jump ignores the floor when a TLV exists | `jump_to_unread_ignores_a_tlv` |
| the topic list's shortcut uses `begin_date` | none: it only saves work, and each topic is checked against the floor after it |

Restored byte-identical.

**In production**, `forum_cleanup` (`core.tasks.cleanup`, Celery beat) deletes
`TopicLastVisit` rows older than 28 days and `ForumLastVisit` rows whose
`end_date` is. That limits how long a stale record lasts, but the first path
wrote a new one on every visit to an earlier page.

**Not checked:** the fix in a browser; the replay stands in for it.

Suite and gate, separate runs: 1700 tests, OK, each. CI green on `061b67b4`.

**Shipped 2026-11-20.** `main` fast-forwarded to the branch, CI green on
`c22e61c1`. Brian deployed (`git pull`, `make prod-up`; no migrations) and
checked live: reading an earlier page of an old topic with a new post no
longer marks its later posts as new. Branch `fix-unread-floor` deleted, remote
and local.

## Step 9 task 01 — the unread, unanswered and active topic lists on V3 — DONE 2026-11-22, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step09/task-01-topic-lists.code-task.md`.
Branch `v3-forums-release-2`, on `61eec6cc`.

**`topic_list.html` is V3**, built from `forum_index.html`'s table and its
V3 pagination above and below. `unread_topics`, `unanswered_topics` and
`active_topics` set `V3_DESIGN` and no longer render `page_nav`;
`mod_forum` still does, until step 10. The page loads `nav.js` with the V3
forum query box, and no longer includes `forum_query.js`.

**Brian's choices.** The forum shows as a grey (`.quiet`) "in <Forum>" line
under each title, at every width, rather than the old page's Forum column, so
a phone keeps the forum page's two columns. The page gains an `<h2>` with its
title, as the forum page has; "Mark All Forums Read" stays below the table
only, now a secondary button. Unread titles still link to "jump to first
unread", and the empty text is unchanged.

**Three tests used the unanswered list as their old page**, and were
repointed rather than deleted: `test_old_pages_keep_the_old_fragments` checks
the old `forum_query` on "my posts" and the old `navigation_tag` and
`last_post_info` on `mod_forum`;
`test_unconverted_pages_stay_on_the_old_design` drops the list; and
`test_old_pages_keep_the_inline_forum_query_script` requests "my posts".
**The old `forums/topic_icons_tag.html` is now rendered by no page**
(`mod_forum` doesn't use the tag), so the fragment test no longer checks it;
step 12 deletes the old variants.

**Tests.** `TopicListsTestCase` (`test_views.py`), 7 tests, written first.
The active list reads its topic ids from Redis, so its test writes
`forums.latest`'s set itself and deletes it after. Red run: 4 failed (9
failures across subtests), each on V3, the forum line or V3 pagination. The
other 3 passed, as they guard behaviour the old page already had: unread
title links, the catch-up button, the empty text.

| Mutation | Failed |
|---|---|
| `unanswered_topics` without `V3_DESIGN` | `each_list_is_v3`, `anonymous_visitors` |
| unread titles link to the topic | `unread_titles_jump` |
| the catch-up button on every list | `only_a_non_empty_unread_list` |
| the catch-up button on an empty unread list | `only_a_non_empty_unread_list` |
| no forum line | `each_topic_names_its_forum` (3 subtests) |
| the old pagination below the table | `pagination_is_v3` |
| `nav.js` not loaded | `each_list_is_v3`, `anonymous_visitors` |
| the empty text changed | `an_empty_list_says_so`, `only_a_non_empty_unread_list` |

Restored byte-identical.

**On dev**, headless Chromium at 360 and 1280: the active and unanswered lists
anonymously, the unread list as Brian. All 200, no page errors, no sideways
scroll. Brian's `ForumLastVisit` and `TopicLastVisit` rows and `last_login`
were compared before and after: unchanged. Brian had no unread topics on dev,
so the catch-up button was seen only in the tests. Screenshots stay in the
session scratchpad.

Browser tests: 121, OK. Suite and gate, separate runs: 1707 tests, OK, each.

## Step 9 task 02 — "my posts" and a member's posts on V3 — DONE 2026-11-23, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step09/task-02-post-lists.code-task.md`.
Branch `v3-forums-release-2`, on `876bcf98`.

**`post_list.html` is V3.** `_user_posts`, behind `my_posts` and
`posts_for_user`, sets `V3_DESIGN` and no longer renders `page_nav`; the page
has V3 pagination above and below, an `<h2>` with its title (as task 01's
lists), and the V3 forum query box with `nav.js`.

**Brian's choices.** Each post is a **plain** `sg101-card`: the default light
green header, a white body, and the card's own bottom margin as the gap, so
no Sass changed. **Each card sits in a plain `<div>` of its own**, which is
load-bearing: `.sg101-card` is `height: 100%`, so the post card matches the
author card on the topic page, and without a wrapper that resolves against
the whole content column. See below. The topic page's colour cycling stays scoped to its post
container. The header is forum » topic » date, the date linking to the post
in context. The body is **the post's cached HTML only**, as the old list
showed: no video attachments, no "last edited" note. The empty text is
unchanged.

**Two tests repointed again.** Task 01 moved
`test_old_pages_keep_the_old_fragments` (its `forum_query` half) and
`test_old_pages_keep_the_inline_forum_query_script` onto "my posts"; they now
request the favorites page, old until task 03.

**Tests.** `PostListsTestCase` (`test_views.py`), 8 tests, written first. A
private forum is made by giving Gear's category a group, as
`PrivateCategoryTests` does. Red run: 6 failed, each on V3, the cards, the
links or V3 pagination. The other 2 passed, as they guard behaviour the old
page already had: a card shows the body only, and visitors who aren't logged
in are sent to log in.

| Mutation | Failed |
|---|---|
| `_user_posts` without `V3_DESIGN` | `both_lists_are_v3`, `no_posts_is_told_so` |
| oldest first | `newest_first` |
| no link to the post | `links_its_forum_topic_and_post` (2 subtests) |
| no link to the forum | `links_its_forum_topic_and_post` |
| the old pagination below | `pagination_is_v3` |
| `nav.js` not loaded | `both_lists_are_v3`, `no_posts_is_told_so` |
| attachments shown in the card | `shows_the_body_only` |
| the empty text changed | `no_posts_is_told_so` |
| posts not limited to the forums the reader can see | `cannot_see_are_left_out` |

Restored byte-identical.

**Found by Brian on dev, after the first report: every card as tall as the
column.** The screenshots below were taken with the wrapper `<div>`; I then
removed it as unused, ran the tests, and reported that nothing should look
different. It did: one line of text, then about 900 px of empty card. The
cause is the `height: 100%` above. `PostListBrowserTestCase`
(`test_browser.py`) now checks that each card ends within 50 px of its text
and that the next follows with only the gap. Without the wrapper it failed
(908 px below the text); with it back, it passes. Measured after the fix:
cards 116 to 141 px at 1280, 188 to 264 px at 360.

**On dev**, headless Chromium at 360 and 1280, as Brian: his posts, and
normj's (the first other poster in topic 23946, chosen by query). All 200,
20 cards each, no page errors, no sideways scroll, and no image in a card past
the viewport's edge; normj's first page has photos, which fit at 360. Brian's
`ForumLastVisit` and `TopicLastVisit` rows and `last_login` were compared
before and after: unchanged. Screenshots stay in the session scratchpad.

Browser tests: 122, OK. Suite and gate, separate runs: 1716 tests, OK, each.

## Step 9 task 03 — favorites and subscriptions on V3, `check_all.js`, `forum_query.js` deleted — DONE 2026-11-23, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step09/task-03-manage-topics.code-task.md`.
Branch `v3-forums-release-2`, on `6d3acf46`.

**`manage_topics.html` is V3.** `manage_favorites` and `manage_subscriptions`
set `V3_DESIGN`; the page has an `<h2>` with its title, the V3 forum query box
with `nav.js`, and V3 pagination above and below.

**Brian's choices.**

- **The checkbox column first**, then the topic with the grey "in <Forum>"
  line under it, as task 01's lists; no Forum column.
- **One module, opt-in:** `sg101/static/js/v3/forums/check_all.js`. A box
  marked `data-check-all` ticks or unticks every `data-check-item` box in its
  form, and unticking one unticks the master, as `forums_mod.js` does. A form
  with `data-none-checked` shows that warning (an `alert()`) instead of
  submitting when nothing is ticked; one with `data-confirm` asks that
  question first. The wording stays in the template, unchanged. Step 10's
  `mod_forum` can use the checkbox half alone.
- **The hidden `page` input is dropped**; both views ignored it.

Each checkbox has an `aria-label` ("Select all", "Select <topic>"), since
neither has a visible label (my addition). The views' `delete_all` branch,
which no page sends, is unchanged and still tested in `test_subscriptions.py`.

**A phone fix found on dev.** At 360 the checkbox column took half the table:
`forum-table`'s phone rule fixes the last column at 10rem, here the topic, so
the spare width went to the checkboxes (179 px). The checkbox cells take
`.forum-table-check`, `width: 1%`, in `_sg101.scss`, rebuilt into
`main.min.css`: 34 px against the topic's 305 at 360, and 34 against 835 at
1280. A second rule giving the topic cell `width: auto` was written with it,
then removed: with it gone the phone test still passed, so it did nothing.

**`forum_query.js` and the old `forums/forum_query.html` are deleted**;
nothing references either. `test_old_pages_keep_the_inline_forum_query_script`
became `test_the_forum_query_script_and_its_old_box_are_gone`, and
`test_old_pages_keep_the_old_fragments` keeps only its `mod_forum` half.

**Tests**, written first. `ManageTopicsTestCase` (`test_views.py`, 6) and
`ManageTopicsBrowserTestCase` (`test_browser.py`, 6, the phone width test
written when the problem was found). Red run: 12 failures and 3 browser
timeouts (no checkbox to tick on the old page). Two passed, as they guard
behaviour the old page already had: the nothing-ticked warning and the empty
list. The phone test failed at 179 px before the Sass.

| Mutation | Failed |
|---|---|
| the master changes no box | `master_checks_and_unchecks`, `unticking_one_box` |
| unticking a box leaves the master ticked | `unticking_one_box` |
| no nothing-ticked check | `nothing_ticked_warns` |
| no question asked | `dismissing_the_question`, `accepting_the_question` |
| `manage_favorites` without `V3_DESIGN` | `both_pages_are_v3` |
| `check_all.js` not loaded | `both_pages_are_v3`, and all five behaviour tests |
| the question reworded | `form_carries_the_warning_and_the_question`, `dismissing_the_question` |
| the checkbox column's width dropped (built CSS) | `on_a_phone_the_checkboxes` |
| `forum_query.js` put back | `forum_query_script_and_its_old_box_are_gone` |

Restored byte-identical.

**On dev**, headless Chromium at 360 and 1280, as Brian: his favorites (53, so
three pages) and subscriptions (none). All 200, no page errors, no sideways
scroll; the master ticked all 20 boxes, and nothing was posted. His favorites,
subscriptions and `last_login` were compared before and after: unchanged.
Screenshots stay in the session scratchpad.

Browser tests: 128, OK. Suite and gate, separate runs: 1728 tests, OK, each.

## #45: pagination, First and Last on phones, Previous and Next as buttons — DONE 2026-11-24, unstaged for review

From member feedback (forum topic 23946): Previous and Next were too subtle,
and there was no way to the last page; a member clicked Next 28 times. On a
phone the site showed only Previous and Next (`$pagination-mobile-items` and
`$pagination-mobile-current-item` are both `false`), not even the current
page. Done on the release 2 branch, `v3-forums-release-2`, so it ships with
the list pages.

**Brian's choices.** First and Last **on phones only**: desktop's numbers
already reach page 1 and the last page (`tail=2`), so there they would sit
beside "1" and "28". A phone shows **"N of M"** between the buttons. The
buttons are **small and blue**, greyed at the ends rather than hidden, so the
row doesn't shift. Then, at Brian's suggestion, **Foundation icons**: on a
phone icons alone, and on desktop an icon and a word. The glyphs are the
media player's, whose names run the other way from the buttons': First is
`fi-previous` (skip to start), Previous `fi-rewind`, Next `fi-fast-forward`,
Last `fi-next` (skip to end). The template says so.

**The fragment, `core/v3/pagination.html`**, is shared by 16 templates, ten
outside the forums. Each button link has an `aria-label` ("First page",
...); a greyed button is `aria-hidden`. `title`s were added and then dropped,
Brian's choice: phone browsers never show them, a long press shows the link's
address instead, and on desktop the buttons already carry their word. The
global phone setting is unchanged, since the search page and the ygroup
archive use Foundation's pagination without this fragment; the fragment's
items are shown by class instead.

**Sass** (`_sg101.scss`, rebuilt): show the buttons and the status by class on
a phone, and undo what Foundation's pagination gives every link (black text,
its own padding, a green hover). The glyphs are 1.4em, small otherwise. That
made the buttons 40 px tall against 34.4 px with words; measured with
alternatives, the height came from the icon's size, not its alignment, and
`margin: -0.2em 0` on an inline-block icon brings it to 35.3 px.

**Found by Brian on dev: on a phone Next was wider than the rest.** The gap
between an icon and its word was a margin on whichever came second. Previous
is icon then word, so its gap sat on the hidden word; Next is word then icon,
so its gap sat on the icon and stayed: 44.7 px against 38 to 39 px. The gap
now applies only from medium up, where the words show: 38 to 39 px for all
four at 360, and Previous and Next keep their gap at 1280 (89.5 and 69.4 px).
`test_on_a_phone_the_icon_buttons_are_the_same_width` failed first (6.7 px
apart) and passes after. **Not tested:** the desktop gap itself; its loss would
only crowd the word against its icon.

**The word version, measured first:** five text buttons wrapped onto two
lines at 360 (about 345 px of items in 340). "Prev" and tighter phone padding
fitted them; the icons replaced both. With icons the phone row is 208 px of
300 at 320.

**Tests.** `core/tests/test_v3_pagination.py` (5, the fragment's markup on the
first, a middle and the last page) and `PaginationBrowserTestCase`
(`forums/tests/test_browser.py`, 5, a three-page topic). The phone test runs
at 320 and checks the pagination itself rather than the page: signed in, the
header's Logout button overflows at 320 on its own (9 px, plan step 15). Two
test mistakes were found and fixed along the way: a "one line" check that
compared exact tops (the status sits 2 px lower than the buttons), and an
icon-height check run at 360, where hiding the only content empties the
button. Two checks were added before the mutation battery, as nothing tested
them: the buttons' text colour, and that an icon doesn't make its button
taller.

| Mutation | Failed |
|---|---|
| First always greyed | `middle_page_links_every_way`, `last_page_greys_out`, the phone test |
| Last shown on wider screens | the three page tests, `wider_screen` |
| no page status | `phone_is_told_which_page`, the phone test, `last_goes_to_the_last_page` |
| Last links the next page | `middle_page`, `first_page`, `last_goes_to_the_last_page` |
| First's and Last's icons swapped | `middle_page`, `last_page` |
| a greyed button left to screen readers | `first_page_greys_out` |
| the buttons not shown by class on a phone (built CSS) | the phone test, `last_goes_to_the_last_page` |
| the buttons' white text dropped (built CSS) | `look_like_the_pages_other_buttons` |
| the icon's negative margin dropped (built CSS) | `icon_does_not_make_its_button_taller` |

Restored byte-identical.

**On dev**, topic 23946 (26 pages) at 320, 360 and 1280, logged out:
screenshots of each in the session scratchpad.

Browser tests: 134, OK. Suite and gate, separate runs: 1739 tests, OK, each.

## #46: denser forum tables and post chrome on wider screens — DONE 2026-11-24

From member feedback (forum topic 23946, post 486387): on a laptop the forums
took too much room. Done on `v3-forums-release-2`.

**Measured first, at 1280.** The cell padding was modest (8/10 px); rows were
tall from their content: category headings 31 px, forum names 25 px and topic
titles 20 px, each with 8 px below; a 16 px margin after each forum's
description, inside the cell; 36 px icons, taller than a topic title; and the
Last Post date wrapping, so that cell took three lines. A thread's short posts
are as tall as their author card, and each post's header bars and tools row
are mostly padding around one small line.

**The changes, from medium (640 px) up; phones keep Foundation's defaults.**
Category headings 22 px (`h3.forum-category`, a new class), forum names
18 px, topic titles 17 px, 4 px under each; 8 px after a description; cell
padding 6/10 px; icons in cells 24 px; the Last Post date and time on one line
(`.forum-last-post-time`, a span in `forums/v3/last_post_info.html`, so the
favorites page's topic titles, its last column, still wrap). In a thread,
post header bars and the tools row 8 px top and bottom, the author card
12 px; the post's text keeps its 16 px.

**Brian's choices, from prototypes injected into dev pages.** The gap after a
description, 8 px of the 0, 4, 8 and 16 px compared, for readability; the
heading gap 4 px rather than 2. The page titles (`h2`, 40 px) are left: every
V3 page shares them. The thread trim was in the issue as out of scope; Brian
asked to revisit it, and it went in at about 7%, the text untouched. A smaller
author card, the one change that would shorten short posts much further, was
not taken.

**Measured after, first eight rows:**

| Page | 1280 before | 1280 after | 360 |
|---|---|---|---|
| Forums index | 933 px | 709 px (−24%) | unchanged |
| Gear | 920 px | 669 px (−27%) | unchanged |
| Topic 23946, page 25 | 2,348 px | 2,180 px (−7%) | unchanged |

Phones were compared row by row against the committed stylesheet, with the
changes stashed: identical on the index, Gear, the thread and the unanswered
list. At tablet widths the forum tables already overflow (Gear 303 px at 640,
108 at 900); with these changes 277 and 82. That is plan step 14.

**Tests.** `ForumDensityBrowserTestCase` (`test_browser.py`), 3, Brian's call
to keep them few: the exact sizes are the stylesheet's, and a test per value
would only restate it. They check that phones keep today's spacing, that the
date stays on one line only on wider screens, and one desktop value each for
the tables and the thread, which proves the rebuilt stylesheet is served. The
date test first counted the span's client boxes, but Chromium gives one per
link and one for the space between, all on one line; it now checks they share
a top.

| Mutation | Failed |
|---|---|
| the rules applied on phones too | `phones_keep_todays_spacing`, `last_posts_date` |
| no `nowrap` on the date | `last_posts_date` |
| no thread trim | `tighter_layout` |
| the stylesheet not rebuilt | `last_posts_date`, `tighter_layout` |

Restored byte-identical.

Browser tests: 137, OK. Suite and gate, separate runs: 1742 tests, OK, each.

## #47: a tighter box for the forum's posting forms — DONE 2026-11-24, unstaged for review

From member feedback (forum topic 23946, post 486387); Brian agreed to
tighten the Reply to Topic box. Done on `v3-forums-release-2`.

**Measured first, at 1280.** The reply box (`forums/new_post_form.html`) was
485 px. Its empty space was Foundation's fieldset defaults: 20 px of padding
all round; the Reply button's 16 px margin and the Video Attachments box's
18 px between them; that box, 65 px while empty, then 18 px and 20 px more
below it. The toolbar (44 px) and the 10-row writing area (202 px) are the
writing space and were left alone.

**Brian's choices, from prototypes injected into the page.** Version A:
padding 12 px; the Video Attachments box 12 px above it and none below, and
4/8 px inside, so the empty box is a slim strip; the submit button's bottom
margin 0. Applied to **all four forum forms**: the reply box and, through
`forums/v3/post_form.html`, the new topic, new post and edit post pages. A
class on the outer fieldset, `forum-post-form`, scopes it; the site's other
`.fieldset` forms keep Foundation's. At every width, not only desktop: on a
phone the narrower padding gives the writing area room.

Version B, the Reply button moved below the attachments, was measured (413 px)
and not taken: all four forum forms put the submit button first, and the
reply box alone would have broken that. If wanted, it is a change to all four.

**Then, at Brian's request, the Video Attachments box shows only while it
holds a video.** Its entries are `.forum-attachment-entry` elements in the
`data-attachments` list: the server renders a post's existing ones, and
`post_box/video.js` appends and removes them; quick reply empties the list.
So one CSS rule, `:not(:has(.forum-attachment-entry))`, hides the box, and
the browser follows each change with no script. A browser without `:has()`
(before Chrome 105, Safari 15.4, Firefox 121) shows the empty box as before.
With nothing attached, the toolbar's video button is the form's only mention
of video, as it was always the only way to attach one.

**A scoping bug, caught by the full runs.** The rules first named the box as
any `.fieldset` inside the form. The new topic page's Quick Search puts its
results in another fieldset in the same form, so the hiding rule hid them:
`test_quick_search_shows_matches_under_the_subject` and
`test_quick_search_is_an_icon_and_search_and_says_searching_while_busy`
failed in all three runs. The padding from version A had reached that box
too, unnoticed, since it stayed visible. The Video Attachments box now has
its own class, `forum-post-attachments`, in both templates, and the rules
name it; the Quick Search results keep Foundation's fieldset. Passing counts
had been written into this entry before the runs were read; they were taken
out, and the ones below are from the runs after the fix.

**Measured after,** with the empty Video Attachments box hidden: the reply box
and the new post page's form 352 px at 1280 (485 before, −27%), 351 px at 360;
the new topic form 465 px at 1280, 515 at 360, taller for its subject and, for
a moderator, Sticky and Locked. With the box still showing, version A alone
was 401 px. The writing area is
844 px wide at 1280 and 314 at 360. No page errors, no sideways scroll. The
probes signed in as Brian; his read-tracking rows for the forum and topic, and
the topic's view count, were recorded and restored.

**Tests**, kept few as for #46: `PostFormDensityBrowserTestCase`
(`test_browser.py`, 2): the reply box and the new post page get the tighter
box, and the search page's fieldset keeps Foundation's 20 px. In
`VideoAttachmentTestCase`, 2 more: the reply box's Video Attachments box is
hidden, shows once a video is added through the toolbar, and hides again
after Remove; and the edit page of a post with a video shows it. The first
failed before the rule; the second passed, as it guards the box a video
needs.

| Mutation | Failed |
|---|---|
| the reply box without the class | `reply_box_and_the_posting_pages` |
| the posting pages without the class | `reply_box_and_the_posting_pages` |
| the rule on every fieldset | `other_fieldsets_keep_foundations_padding` |
| the stylesheet not rebuilt | `reply_box_and_the_posting_pages` |
| the hiding rule dropped (built CSS) | `shows_only_while_it_holds_a_video` |
| the box hidden always (built CSS) | `shows_only_while_it_holds_a_video`, `editing_a_post_with_a_video`, two existing video tests |
| the hiding rule on every fieldset in the form, the bug (built CSS) | both quick search tests |

Restored byte-identical.

Browser tests: 141, OK. Suite and gate, separate runs: 1746 tests, OK, each.


## Step 9 task 04 — the release 2 walk and shipping — walked and shipped 2026-11-24

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step09/task-04-walk-and-ship.code-task.md`.
Branch `v3-forums-release-2`, on `9e246f3c`.

**Setup.** A headless Chromium probe in the `web` container against the dev
server (data to 2026-10-07, plus dev's own test posts to 2026-11-20), the
debug toolbar off (`DEBUG_TOOLBAR=False`). Snapshot first:
`sg101-20261124-183928-before-release2-walk.dump`. Subjects by id: member
`dp` (pk 32, 13 favorites and 13 subscriptions, so the demo needed no data
added), moderator `CaptainSpringfield` (pk 12, as in release 1), and `Tiki`
(pk 6) for a member's posts. Sessions were made directly through
`AUTHENTICATION_BACKENDS[0]` in the `cached_db` store and deleted after;
`last_login` was unchanged (checked). Nothing in release 2 is deferred work,
so no worker check.

**The walk**: the seven URLs × anonymous, member and moderator × 360 and
1280: 42 loads, all 200.

| Role | Pages | V3 | Page errors | Sideways scroll |
|---|---|---|---|---|
| anonymous | unanswered and active open; the 5 that need a login go to `/accounts/login/?next=`, which is V3 too | ✓ | none | none |
| member | all 7 | ✓ | none | none |
| moderator | all 7 | ✓ | none | **63 px at 360**, none at 1280 |

The moderator's 63 px is the header again (the long username's logout link
ends at 423), the same as step 8 task 05; plan step 15. No page loads a
`blueprint` stylesheet or `forum_query.js`, and every signed-in page has the
forum query box. The only failed request is dev's missing photo of the day
thumbnail (404). The probe's own selector missed the post cards on the two
post lists; the screenshots show them, with pagination (the member's "1 of 177"). Screenshots
(44) stay in the session scratchpad.

**The demo**, as the member at 1280: all seven URLs open with their
headings; on Favorites, one topic checked and Delete Selected → the confirm
dialog (accepted) → back on `/forums/favorites/` with 12 topics, the removed
one gone. **The forum query box**, from `/forums/unanswered/`, each entry
chosen and Go clicked: anonymous 2 entries, member and moderator 6 each, every
one landed on its own URL.

**What the walk left in the dev database: nothing.** A state record (table
counts, every forum's counts and `last_post`, and for both walkers
`last_login`, post count, favorites, subscriptions, and all their
`ForumLastVisit` and `TopicLastVisit` rows) was diffed before and after. Two
differences, both expected and put back: the member's 15 new
`ForumLastVisit` rows, which the unread list creates for every forum without
one (deleted), and the removed favorite (re-added). The record after cleanup
was byte-identical to the one before.

**Still open, carried forward:** #41 (`flag_icon`); #42; #43; steps 13
(phone banner), 14 (tablet widths) and 15 (phone header, the moderator's
63 px above).

Suite under the gate, after the walk: 1746 tests, OK.

**Shipped 2026-11-24.** Docs committed (`e7a74162`); `main` had nothing new
to merge. CI green on the branch; `main` fast-forwarded to it, CI green.
Brian deployed (`git pull`, `make prod-up`; no migrations) and checked live:
the changes look good. #45, #46 and #47 closed. Branch `v3-forums-release-2`
deleted, remote and local. **Forums release 2 is live; step 9 is complete.**

## Step 10 task 01 — the moderate-forum page on V3, `check_all.js` in place of `forums_mod.js` — DONE 2026-11-25, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step10/task-01-mod-forum.code-task.md`.
Branch `v3-forums-release-3`, on `2e49c89e`.

**`mod_forum.html` is V3.** `mod_forum` sets `V3_DESIGN` and no longer
renders `page_nav` (so `render_to_string` left `forums/views/main.py`); the
page has the V3 crumb, an `<h2>` "Moderate Forum: <forum>", V3 pagination
above and below, and the step 9 table: the checkbox column first
(`.forum-table-check`), the topic with its V3 icons, Replies and Author from
medium up, and Last Post. **`check_all.js` replaces `forums_mod.js`**, which
is deleted; nothing references it.

**A bug in production, found while measuring: Toggle Sticky, Toggle Lock and
Delete could not submit.** `MoveTopicForm`'s forum select renders with
`required` (Django 1.8 didn't render it; 5.2 does), and the form had no
`novalidate`, so the browser refused every button until a forum was chosen
in the Move select. A first dev probe clicked Toggle Lock and nothing
reached the server; dev was checked against the 11-24 snapshot (Gear's 21
locked topics, same ids) and was unchanged. The three buttons now carry
`formnovalidate`; Move keeps the browser's check, and the server's "This
field is required." still shows. When it broke was not measured; the
cutover (2026-10-08) is the likely date.

**Brian's choices, 2026-11-25.**

- **A bulk action returns to its page.** The form posted to `.`, dropping
  `?page=`; the page went in a hidden `page` field the view never read
  (`get_page_num` reads `GET`), so the redirect went to page 1 (measured on
  Gear page 3, nothing submitted). The form now posts to `?page=N`, the hidden
  field is gone, and **the redirect is clamped to the last page**: deleting or
  moving every topic on the last page would otherwise redirect to a page that
  no longer exists, a 404 (seen in the red run).
- **Delete asks first, and only Delete.** `check_all.js` gained a per-button
  `data-confirm`, read from `event.submitter` before the form's own: "Are you
  sure you want to delete the selected topics?". After testing on dev, Brian
  asked for Delete in red with a trash icon: it is now a `<button>` (an icon
  can't go in an `<input>`), `alert button`, `fi-trash` before the word, same
  name and value. The markup test checks both, and fails without `alert`.
  The icon's gap is the topic page's: `.forum-mod-controls .button i` joins
  the `.topic-actions` rule (`0.4em`, 5.76 px on Foundation's 0.9rem button
  text), rebuilt into `main.min.css`;
  `test_the_delete_icon_is_spaced_from_its_word` failed at 0 px before it.
  Then Toggle Sticky (`fi-asterisk`) and Toggle Lock (`fi-lock`) got icons
  the same way, at Brian's request; Brian declined a hotfix for the
  `required` select bug, so it ships with release 3.
- **Nothing ticked warns**, through the existing `data-none-checked`: "Please
  select some topics.". Both wordings are mine, for Brian's review.
- **Move joined to its select**: three buttons, then a Foundation input group
  with the "Move To:" button on the left of the forum select (first built
  with "Move" on the right; Brian moved it back to "Move To:" on the left). The select gets
  `input-group-field` and an `aria-label` in the view; `MoveTopicForm` is
  shared with the move-topic page, and Django copies fields per form.
  `test_the_move_control_is_a_bare_select` now allows the group's own two
  `<div>`s and still rejects any wrapper from rendering the field.
- **Phone columns as the step 9 lists**: checkbox, topic, Last Post.

**The step 9 old-page tests** now use the move-topic page, old until task 02.

**Tests**, written first. `ModForumPageTests` (`test_moderation.py`, 7) and
`ModForumBrowserTestCase` (`test_browser.py`, 6). Red run: 7 failures and 4
browser timeouts; `test_a_bulk_action_returns_to_its_page` passed already, as
the view handles a `?page=` it is given; the fault was the form's action,
which `test_the_form_posts_back_to_its_page` covers. The Lock browser test was
the one that exposed the `required` select.

| Mutation | Failed |
|---|---|
| the button's `data-confirm` ignored | both Delete question tests |
| Lock without `formnovalidate` | `lock_asks_nothing_and_locks` |
| the action without the page | `form_posts_back_to_its_page` |
| the redirect not clamped | `emptying_the_last_page` |
| the redirect drops the page | `bulk_action_returns_to_its_page` |
| every button asks | `lock_asks_nothing`, `checkboxes_and_buttons_carry_their_checks` |
| no `data-none-checked` | `nothing_ticked_warns`, `checkboxes_and_buttons` |
| no master checkbox | `checkboxes_and_buttons`, both master tests |
| `V3_DESIGN` not passed | `page_is_v3` |
| the select not in the input group | `move_joins_its_select` |

Restored byte-identical. A `form:has([data-confirm])` selector clause was
written and removed before the battery: no form needs it, so no test could
fail without it.

**On dev**, headless Chromium as the moderator on Gear page 3, POSTs aborted
in the browser: no page errors; no sideways scroll at 1280, 63 px at 360 (the
moderator's header, plan step 15; the old page overflowed 590 px).
Screenshots stay in the session scratchpad.

Suite under the gate, after the button icons: 1761 tests, OK.

## Step 10 task 02 — split topic and move topic on V3 — DONE 2026-11-25, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step10/task-02-split-and-move.code-task.md`.
Branch `v3-forums-release-3`, on `dc786e83`.

**Both pages are V3.** `mod_topic_split` and `mod_topic_move` set
`V3_DESIGN`; each page has the V3 crumb and an `<h2>` naming the topic
("Split Topic: …", "Move Topic: …"), and its form in the posting forms'
tighter fieldset (`forum-post-form`, #47), with the fields rendered one by
one as labels around their inputs. Split's `custom_js` block emitted
`{{ form.media }}`, empty for these fields; it is gone. The permission
behaviour is unchanged: split still redirects a non-moderator to the topic,
and move refuses one with a 403.

**Brian's choices, 2026-11-25.**

- **Split shows its posts as simple cards**, one plain `sg101-card` per post
  (`forum-split-post`), each in its own wrapper `<div>` as on the post lists
  (the card is `height: 100%`). The header is the checkbox (every post but the
  first, with an `aria-label`), the author, the date linking to the post in
  context, and the IP; the body is the cached `post.html`. Chosen over the
  topic page's full post cards and over a compact table of excerpts.
- **Split starts on the topic's own forum** (`initial`), not on an empty
  choice.
- **The two split buttons come before and after the posts.** The page lists
  every post, unpaginated as before: on dev, topics run to a median of 6
  posts, 26 at the 90th percentile, 98 at the 99th, and 7,649 at most; a
  155-post topic's split page is 52,112 px tall at 1280.

**The step 9 old-page tests.** With `move_topic` converted, no page renders
the old forum navigation fragment, so `test_old_pages_keep_the_old_fragments`
is deleted; `test_unconverted_pages_stay_on_the_old_design` now uses the post
IP page, old until task 03.

**Tests**, written first. `SplitAndMovePageTests` (`test_moderation.py`, 8).
Red run: 4 failed (V3, the cards, the preselected forum, and the empty-split
error rendered on the old base). Three passed, as they guard behaviour the old
pages already had: the checkboxes, the split-at error, and move's 403. The
button test was added with Brian's choice, and failed before the second set.

| Mutation | Failed |
|---|---|
| split without `V3_DESIGN` | `both_pages_are_v3` |
| move without `V3_DESIGN` | `both_pages_are_v3` |
| no initial forum | `split_starts_on_the_topics_forum` |
| a checkbox on the first post | `every_post_but_the_first_has_a_checkbox` |
| no IP | `split_shows_each_post_as_a_card_with_its_ip` |
| no card class | `split_shows_each_post_as_a_card_with_its_ip` |
| no form errors | both error tests |
| move lets a member in | `move_is_refused_to_a_member` |

Restored byte-identical.

**On dev**, headless Chromium as the moderator, topics 41523 (6 posts) and
34348 (155), POSTs aborted in the browser: all 200, no page errors, no
sideways scroll at 1280, 63 px at 360 (the moderator's header, plan step 15).
Screenshots stay in the session scratchpad: they show members' IPs.

Suite under the gate: 1768 tests, OK.

## Step 10 task 03 — the post IP, stranger and spammer pages on V3; no forum template on `base.html` — DONE 2026-11-25, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step10/task-03-ip-stranger-spammer.code-task.md`.
Branch `v3-forums-release-3`, on `a198d237`.

**The four pages are V3.** `post_ip.html`, `stranger.html`, `spammer.html`
and `spammer_nailed.html` extend `v3/base.html`, and their four views
(`post_ip_info` in `main.py`; `spammer`, `spammer_nailed`, `stranger` in
`spam.py`) set `V3_DESIGN`. Their wording and branches are unchanged; none
had a crumb, and none has one now. **With them, no template under
`sg101/templates/forums/` extends `base.html`**, the plan's grep, now a test.

**`V3_DESIGN` matters here though no forum fragment does.** The header's and
sidebar's tags switch on it (`unread_messages`, `birthday_block`, the polls,
photo of the day and others), so without it a V3 page renders their old
templates. The tests check `messages/v3/unread_messages_tag.html`; the
birthday block was tried first and dropped, as it sits in a `{% cache %}`
block and renders only on a cold cache.

**Brian's choices, 2026-11-25.**

- **The IP links to ARIN's RDAP search**,
  `https://search.arin.net/rdap/?query=<ip>`. The old link,
  `http://www.dnsstuff.com/tools/whois/?ip=<ip>`, now 301s to HTTPS and then
  to dnsstuff's general `/freetools` page, dropping the address (measured
  with `192.0.2.1`). ARIN and ipinfo.io both answered 200 with the address
  kept, for IPv4 and IPv6 (`192.0.2.1`, `2001:db8::1`); ARIN's follows
  referrals to the other registries. Chosen over ipinfo.io and over no link;
  then, after trying it on dev, Brian asked for the location too: a
  "location" link to `https://ipinfo.io/<ip>` follows the address.
- **Deactivate is a red `alert button`, promote a blue `button`.**

**The step 9 old-page test** is gone with the last old forum page, and so is
its `assertOldDesign` helper; `test_no_forum_template_extends_the_old_base`
(`V3PagesTestCase`) takes its place, reading every template under
`sg101/templates/forums/`.

**Tests**, written first. `ModToolPagesTests` (`test_moderation.py`, 6) and
the static check. Red run: 10 failures across subtests, each on V3, the
buttons or the link; the static check named exactly the four templates.
`post_ip_info` had no view test before; it now has two (the IP's posters and
the ARIN link; a member's 403). The first draft of the refusal tests looked
for no `type="submit"` at all and failed on the header's search and logout
buttons; they now look for each page's own button.

| Mutation | Failed |
|---|---|
| `post_ip` on the old base | `all_four_pages_are_v3`, the static check |
| `spammer_nailed` on the old base | `all_four_pages_are_v3`, the static check |
| `stranger` without `V3_DESIGN` | `all_four_pages_are_v3` |
| `post_ip_info` without `V3_DESIGN` | `all_four_pages_are_v3` |
| Deactivate not red | `deactivate_is_a_red_button_and_promote_a_blue_one` |
| promote unstyled | same |
| the old whois link | `post_ip_lists_the_ips_posters_and_links_arin` |
| the spammer button always shown | both refusal tests |
| the promote button always shown | both refusal tests |
| `post_ip_info` lets a member in | `post_ip_is_refused_to_a_member` |

Restored byte-identical.

**On dev**, headless Chromium as the moderator, a stranger's post (485470)
and user 6 for the nailed page, opened only, POSTs aborted in the browser:
all 200, no page errors, no sideways scroll at 1280, 63 px at 360 (the
moderator's header, plan step 15). Screenshots stay in the session
scratchpad.

Suite under the gate, with the location link: 1774 tests, OK.

## Step 10 task 04 — the release 3 walk and shipping — walked and shipped 2026-11-25

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step10/task-04-walk-and-ship.code-task.md`.
Branch `v3-forums-release-3`, on `573cfd0d`.

**Setup.** A headless Chromium probe in the `web` container against the dev
server, the debug toolbar off. **Brian chose the cleanup**: a snapshot taken
just before the walk and restored after it, in place of undoing each change
by hand, since the demo writes (locks, a split, a move, a promotion, and with
them search, Redis and read-tracking). Snapshot:
`sg101-20261125-195104-before-release3-walk.dump`. Subjects by id: moderator
`CaptainSpringfield` (pk 12, moderates Gear), member `dp` (pk 32, moderates
nothing), Gear (forum 7), topics 41534 and 41437 to lock (the first two on
Gear's page 1 neither sticky nor locked), topic 41523 (6 posts) to split,
The Shallow End (forum 4) to move to, and the stranger `MickBanger`'s post
485470. Sessions made through `AUTHENTICATION_BACKENDS[0]`. These views queue
no Celery work on the demo's paths (the only `email_admins` is on
deactivation, not pressed), so no worker check.

**The walk**: the seven pages × anonymous, member and moderator × 360 and
1280: 42 loads.

| Role | Result |
|---|---|
| anonymous | all 7 go to `/accounts/login/?next=`, V3 |
| member | `mod_forum`, `move_topic`, `post_ip`: a bare 403, as before; split redirects to the topic (V3); stranger and spammer render V3 with "Sorry, but you don't have permission"; the nailed page rendered V3 (see below) |
| moderator | all 7 V3; **63 px at 360** (the header, plan step 15), none at 1280 |

No page errors, no `blueprint` stylesheet; the only failed request is dev's
missing photo of the day thumbnail (404). No template under
`sg101/templates/forums/` extends `base.html`; outside the forums only the
three shoutbox templates do (step 11). `forums_mod.js` is gone. Screenshots
(46) stay in the session scratchpad: the IP pages show members' addresses.

**The demo**, as the moderator at 1280: on Gear's moderate page, 41534 and
41437 ticked, Toggle Lock → back on `?page=1`, both rows with the lock icon,
no dialog; split 41523 with the forum preselected as Gear, its last two
posts ticked, Split Selected Posts → on the topic, the posts in a new topic
41543 (2 posts), 41523 left with 4; move 41543 to The Shallow End → on the
topic, its crumb naming the new forum; promote the stranger → on the post,
and the stranger page then says the user is no longer a stranger. The
database agreed at each step.

**What the walk left in the dev database: nothing.** The snapshot was
restored, the search index rebuilt (`reconcile_search` clean) and Redis
rebuilt (`rebuild_redis --check`: matches). A state record (table counts,
every forum's counts and `last_post`, the three demo topics, the split
topic's posts, the stranger's status, both walkers' `last_login` and
read-tracking rows) was byte-identical before and after.

**Found in the walk, fixed at Brian's request: the spammer-nailed page had
no permission check.** Any signed-in member could open
`/forums/spammer/nailed/<user id>/` for any account and learn whether it had
been deactivated for spam. It has always been so. The view now refuses with
a 403 anyone who moderates no forum, through a new
`forums.permissions.can_moderate_any` (a superuser, or a moderator of at
least one forum: the nailed page has no forum of its own, the spammer's
posts being gone). Two tests in `ModToolPagesTests`: a member gets a 403
(failed before the check), and a group moderator of one forum gets the page
(guards against a check too strict); the second clears the permission cache,
which keeps each forum's moderator groups for four hours across tests.
Mutations: the check removed fails the first; `can_moderate_any` allowing
only superusers fails the second.

**Still open, carried forward:** #41 (`flag_icon`); #42; #43; steps 11
(shoutbox), 12 (`base.html` and `V3_DESIGN`), 13 (phone banner), 14 (tablet
widths) and 15 (phone header, the moderator's 63 px above).

Suite under the gate, after the walk and the fix: 1776 tests, OK.

**Shipped 2026-11-25.** `main` had nothing new to merge; CI green on the
branch (`3e37a0a4`); `main` fast-forwarded to it, CI green. Brian deployed
(`git pull`, `make prod-up`; no migrations) and checked live: it looks good.
#17 closed. Branch `v3-forums-release-3` deleted, remote and local.
**Forums release 3 is live; step 10 is complete, and with it
every forum page is V3.**

## Step 11 task 01 — the shouts archived — DONE 2026-11-25 (`8813fd17`)

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step11/task-01-archive-the-shouts.code-task.md`.
Branch `retire-shoutbox`, cut from `main` at `95ce0681`.

**What was left running.** Members stopped seeing the shoutbox when the last
page extending the old `base.html` went V3, but the app was installed,
`/shout/` was mounted with seven routes (history and single-shout pages still
rendered; the `shout`, `edit`, `delete` and `flag` endpoints still took POSTs
from signed-in members), and the tables held their data. Production's last
shout is from 2026-11-11, after the cutover.

**The export.** The command was dry-run on dev first (1,890 shouts, LF line
endings, authors as usernames), then Brian ran it on leopard, with `exec -T`
rather than `make prod-manage`, whose `exec` without `-T` would hand the JSON
back through a TTY with CRLF endings:
`dumpdata shoutbox.Shout --natural-foreign --indent 2`. Production counted
**1,894** at the export; the file holds 1,894, 2011-02-26 to 2026-11-11, by
332 members, every author a username, every id unique.

**Brian's choices, 2026-11-25.**

- **Shouts only**, as the repository is public: the flags (who reported
  which shout, never public) were not exported. The plan's `dumpdata
  shoutbox` was narrowed to match.
- **Four email addresses redacted.** Shouts 116, 667, 757 and 1854
  (2011–2018) each gave a member's address, as text and as a `mailto:` link
  whose text was the address cut short. Each became `[email removed]`,
  edited as text so `dumpdata`'s formatting is kept; a parse of both files
  showed only those four objects differ. No IPv4 address was in the export.

**`archive/shoutbox/`**: `shouts.json`, a `README.md` (what it was, the fields,
the command, what was left out and why) and a `MANIFEST.json` (count, authors,
date range, the export's count, the redacted ids, and the byte count and
SHA-256 of the redacted file), after `archive/wiki/`.

## Step 11 task 02 — the shoutbox app removed — DONE 2026-11-25, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step11/task-02-remove-the-app.code-task.md`.
Branch `retire-shoutbox`, on `8813fd17`.

**Removed:** `shoutbox/` (models, views, forms, admin, tags, its one
migration, its static files) and `sg101/templates/shoutbox/` (six
templates); `'shoutbox'` from `INSTALLED_APPS`; the `/shout/` include;
`ShoutFlag` and `flagged_shouts` from `custom_admin_tags.py` and the admin
dashboard template; the shout deletion in `deactivate_spammer`, and the shout
from its test; and the old `base.html`'s `shoutbox_tags` load, `{% shoutbox
%}`, `css/shoutbox.css` and `js/shoutbox.js`. **`js/shoutbox.js` never
existed**: `base.html` had been loading a missing file.
`jquery.cycle.all3.0.3.js`, there perhaps only for the shoutbox's scroller,
is one of `base.html`'s own assets and goes with it in step 12. **No template
now extends `base.html`.** `AGENTS.md`'s "two page designs" note is
rewritten to say so; `.agents/summary/` is a dated snapshot and is left.

**The grep.** `git grep -il shout` outside the planning record and the
archive finds only the new test; the six hits in `archive/wiki/` are "Banzai
Washout".

**The tables must be dropped before this deploys** (`migrate shoutbox zero`
on leopard, while the deployed code still has the app; task 03), as the
flatpages removal did (`fdb9b5f5`, #33). `makemigrations --check`: no
changes.

**Tests.** `core/tests/test_pruned.py` lists the shoutbox with the other
removed apps: not installed, `/shout/` and `/shout/view/history/` 404, and
`shoutbox-history` and `shoutbox-shout` don't reverse. All three failed
before the removal. The dashboard tag test drops its `ShoutFlag` patch and
asserts no "Shouts" line; it passed before too, as an unpatched count of 0
hid the line, so it guards against the line returning (a "Shouts" line added
to the template fails it). `deactivate_spammer`'s test keeps its other
checks.

Suite under the gate: 1776 tests, OK.

## Step 11 task 03 — the tables dropped and the removal shipped — shipped 2026-11-25

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step11/task-03-drop-the-tables-and-ship.code-task.md`.
Branch `retire-shoutbox`, on `46da51e3` (CI green).

**In order, on leopard (Brian):** the re-count against the deployed code,
**1,894**, matching the archive, so no shout was posted between the export
and the drop; then `make prod-manage cmd="migrate shoutbox zero"`, run while
the deployed code still had the app. `main` had nothing new to merge.

**Shipped 2026-11-25.** `main` fast-forwarded to `46da51e3` (the same
commit CI had passed on the branch), and Brian deployed (`git pull`, `make
prod-up`; no migrations) straight after, to close the window in which
`/shout/` answered 500 with its tables gone; CI on `main` then passed too. Checked live: `/shout/` answers
404. Branch `retire-shoutbox` deleted, remote and local. **The shoutbox is
gone; step 11 is complete.** With it, no template
extends `base.html`, which step 12 deletes.

## Step 12 task 01 — `base.html` and its assets removed — DONE 2026-11-26, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step12/task-01-retire-base-html.code-task.md`.
Branch `retire-base-html`, on `161ac3b0`.

**Removed:** `sg101/templates/base.html`, `sg101/templates/navbar.html`,
`static/css/blueprint/` (screen, print, ie), `static/css/base.css`,
`static/themes/` (only `kds/`: `sgLogo.png`, `bg.png`, `headerbg.png`), and
the `jquery` entry in `GPP_THIRD_PARTY_JS` (Google's CDN jQuery 1.11.1).

**The grep, before deleting.** Each path and basename across the tracked
tree, `.agents/` and `archive/` excepted. Every hit was inside the deleted
files themselves (`base.html` names the CSS, the theme logo, `navbar.html`
and `script_tags "jquery"`; `base.css` names the two theme backgrounds),
or a test asserting absence (`news/tests/test_browser.py`: nothing from
Google's CDN), or a docstring rewritten below. `tools/ssg101/` extends its
own `base.html` in its own template directory, out of scope.
`DOCKER.md`'s "blueprint" is the English word.

**Tests changed:**

- The nine `assertTemplateNotUsed(response, 'base.html')` in the forum tests
  are gone; each was paired with `assertTemplateUsed(response,
  'v3/base.html')`, which stays.
- `test_no_forum_template_extends_the_old_base` (step 10 task 03) is gone:
  with the file deleted, a template extending it fails when rendered.
- `test_script_tags` no longer asks for `jquery` (`markitup` waits for task
  02).
- **The two-design tests became one (Brian's option A).** The wiki-link,
  calendar-link and logout tests each rendered the forums index as "the
  `base.html` design" and a V3 page; since release 1 both rendered the same
  base. Each now renders one V3 page, and its docstring says why.
  `V3PagesTestCase`'s docstring no longer mentions unconverted pages.

**`AGENTS.md`** says `base.html` is gone and that `V3_DESIGN` remains until
task 03.

**Not done, by decision (Brian, 2026-11-26).** The plan's two new tests,
the URL walk over argument-free routes and a static "nothing extends
`base.html`" check, were dropped. The task is to prove the old files can
go; the proof is the grep above, the suite, and task 04's browser walk.
The walk covered only argument-free routes (114 of 461 named, measured),
which leaves out topics, profiles and stories, and most of it redirects or
renders an empty database; it also needed a skip for `donations-ipn`, which
posts to PayPal on any request. A permanent guard for future deletions
would be its own improvement. Tasks 02 and 03's files were changed to
match: no walk; task 03's `V3_DESIGN` check is a recorded grep, and its
write-first test is a tag rendered from a bare `Context()`.

**No new test, so nothing to watch fail.** Suite under the gate: 1773 tests,
OK; step 11 ended at 1776, and the three fewer are the forums static check
and the two forums-index navigation tests.

## Step 12 task 02 — markItUp, the smiley farm and the old design's orphans removed — DONE 2026-11-26, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step12/task-02-markitup-smiley-farm-and-orphans.code-task.md`.
Branch `retire-base-html`, on `4ac5723e`.

**markItUp:** `static/js/markitup/`; its `GPP_THIRD_PARTY_JS` and
`GPP_THIRD_PARTY_CSS` entries; the old preview endpoint `/comments/markdown/`
(`markdown_preview`, its URL, `comments/markdown_preview.html` and
`MarkdownPreviewTestCase`), which only markItUp's `set.js` called; the
`markItUp smileyTarget` class on the six body textareas (comments,
downloads, news, and three in forums). The post box finds its textarea by
tag inside `.v3-editor`, and no JS or CSS read either class. Also
`.markItUpEditor` from `_sg101.scss`, and `gcalendar/static/css/gcalendar.css`
with its link in `gcalendar/event.html`: the file held only markItUp
rules, and the calendar's form never carried the class. **The rebuilt
`main.min.css` differs from the committed one by exactly that rule**
(`.markItUpEditor{…}` removed, the rest byte-identical, checked).
`/comments/markdown/v3/` and its tests are unchanged.

**The smiley farm:** `smiley/views.py` and `smiley/urls.py`, which held
only the farm, the `smiley/` include in `sg101/urls.py`, the `smiley_farm`
tag and `smiley/smiley_farm.html`. No test used them. The picker stays.

**Templates nothing rendered** (each name grepped across Python, templates,
Apache config, the Makefile and `tools/`): `core/pagination.html`,
`core/pagination_query.html`, `core/django_pagination.html`,
`core/rfb_block.html`, `core/social_block.html`, `ygroup/pagination.html`,
`sopa.html` (the 2012 SOPA protest page; Brian chose delete over archive),
and `forums/pagination.html` with its tag `forum_page_navigation`, which no
template called. **The task file was wrong** that pages still included
it. Its four `assertTemplateNotUsed` lines in the forum tests went with it.
`offline.html` stays: Apache serves it in maintenance mode.

**Old static files nothing loaded:** `static/js/jquery.form.min.js`,
`jquery.cycle.all.min.js` (the home page loads `all3.0.3`),
`jquery.imagesloaded.min.js` and `jquery.jeditable.mini.js` with their
settings entries, and `static/css/pagination.css` and `tab-nav.css`, which
leaves `static/css/` empty and gone. `icons/new.png` is used only by
`forums/topic_icons_tag.html`, which task 03 deletes.

**The final grep** for every removed name finds only the forum tests'
absence assertions (`jquery.form`, `markitup`) and Foundation's internal
`ImagesLoaded`.

**No new tests** (Brian, 2026-11-26), not even `test_pruned` entries for
the two removed URLs: they could only come back by being written again on
purpose, which such a test wouldn't stop. `test_script_tags` no longer asks
for `markitup`.

Suite under the gate: 1770 tests, OK (task 01 left 1773; the three fewer
are `MarkdownPreviewTestCase`'s tests).

## Step 12 task 03 — the `V3_DESIGN` flag retired — DONE 2026-11-26, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step12/task-03-retire-v3-design.code-task.md`.
Branch `retire-base-html`, on `2eca4e92`.

**The tags.** The seven header and sidebar tags (`latest_contests_block`,
`birthday_block`, `countdown_events`, `monthly_goal`, `unread_messages`,
`latest_poll_block`, `photo_of_the_day`) load their `v3/` template
unconditionally. `render_fragment` is gone: `last_post_info`,
`topic_icons` and `forum_navigation` are plain `inclusion_tag`s naming
`forums/v3/…` (only `last_post_info` still takes the context, for the
user). `current_news` no longer puts the flag in its context.

**Deleted:** the ten old variants (`contests/latest_contests_block_tag.html`,
`core/birthday_block.html`, `countdown/countdown_tag.html`,
`donations/monthly_goal_tag.html`, `messages/unread_messages_tag.html`,
`polls/latest_poll_block_tag.html`, `potd/potd_block.html`,
`forums/last_post_info.html`, `forums/navigation_tag.html`,
`forums/topic_icons_tag.html`), and `static/icons/new.png`, which only the
old `topic_icons_tag.html` used. `side_block.html`, which the old variants
extended, stays: `core/mp3comp_block.html` extends it.

**The flag, from 25 files:** 87 dict entries, the 7 `extra_context` kwargs
in `accounts/urls.py`, and 13 `context['V3_DESIGN'] = True` lines. Ten of
those were the only thing their `get_context_data` did, so the override
went (`UsernameSentView`, `ContactThanksView`, `ContestListView`,
`ContestDetailView`, `ThanksView`, `HomePageView`, `StoreView`,
`PhotoView`, `ThreadIndexView`, ygroup's `PostView`). Three `render()`
calls left with `{}` lost the argument, and bandmap's inline one too.

**`git grep V3_DESIGN`** outside `.agents/` and `archive/` finds one line:
`AGENTS.md` saying the flag is gone, rewritten for that.

**Tests.** Written first: `core/tests/templatetags/test_shared_tags.py`
renders each of the seven tags from a bare context and asserts its `v3/`
template. Red run: 7 failures, each naming the old template. The forum
fragments needed no new test: `V3PagesTestCase` already asserts
`forums/v3/…` on real pages, which stopped setting the flag. Removed:
the contests and birthday `_v3` twins (duplicates once there is one
variant), the six asserts on `response.context['V3_DESIGN']`, and nine
`assertTemplateNotUsed` lines for templates already gone: the old
fragments, and `forum_query.html`, `forum_query.js`, `display_post.html`
and `show_form.html` from steps 8 and 9 (Brian: drop them here).

**Mutations, each restored byte-identical (checksummed):**

1. `unread_messages` pointed back at its restored old template:
   `test_shared_tags` fails on that tag alone.
2. `topic_icons` pointed back at its restored old template:
   `V3PagesTestCase.test_v3_pages_get_the_v3_fragments` fails on the
   fragment, and on the page's `fi-asterisk`, which the old fragment
   doesn't emit.

Suite under the gate: 1769 tests, OK (task 02 left 1770: two `_v3` twins
removed, one new test).

## Step 12 task 04 — the one-design walk and shipping — walked and shipped 2026-11-26

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step12/task-04-walk-and-ship.code-task.md`.
Branch `retire-base-html`, on `a91278bd` (CI green).

**Setup.** A headless Chromium probe in the `web` container against the dev
server, the debug toolbar off. Snapshot first:
`sg101-20261126-194237-before-step12-walk.dump`. Subjects by id: member
`dp` (pk 32), topic 41535, story 1845, download 985, poll 20, `Tiki`'s
profile. The member's session was made directly through
`AUTHENTICATION_BACKENDS[0]`; every POST except the preview was aborted.
**The six sidebar fragment caches were deleted first** (their keys didn't
change with the tags, so a cached block would have shown what the old code
rendered, not this branch).

**The walk**: twelve pages (home, forums index, a topic, the news index, a
story, a profile, a download, a closed poll, news submit, the calendar's
add-event page, PM compose, the profile editor) × anonymous and member ×
360 and 1280: 48 loads, all 200, every one on the V3 stylesheet. The seven
that need a login send the anonymous visitor to the V3 login page.

- **No request for Blueprint, `css/base.css`, markItUp, jQuery 1.11 or
  Google's CDN** on any page. No page errors, no failed requests.
- **The sidebar** (photo of the day, polls, contests, donations) on every
  page at 1280; at 360 it is hidden, as designed (`show-for-medium` in
  `v3/base.html`, unchanged).
- **Sideways scroll: 34 px at 360 on the home page and the news index**,
  both roles; nowhere else. **It predates this step**: the same probe on
  `main` (`161ac3b0`) measures the same 384 px right edge. Story 1841's
  Bandcamp link wraps, but its longest unbreakable piece is about 374 px,
  so the column can't narrow below it: 74 px at 320, 4 at 390, none from
  412 (Brian saw the link wrap on his phone preset). The image scales and
  isn't the cause. Filed as #50, not fixed here.

**The widgets**, as the member at 1280: the smiley picker opens and the
preview renders (news submit's post box; poll 20 is closed and shows
none), the datepicker opens on the profile editor, and the PM autocomplete
suggests names. The first datepicker screenshot looked translucent; re-shot
1.5 s later it is opaque and on top (jQuery UI's fade-in, caught mid-way).

**What the walk left in the dev database: nothing.** The state record
(every model's row count, `dp`'s `last_login`, `ForumLastVisit` and
`TopicLastVisit` rows, the topic's views, every forum's counts and
`last_post`, the download's hits) was diffed before and after: `dp`'s 15
new `ForumLastVisit` rows (the forums index creates them for a member with
none) were deleted, the topic's view count put back from 216 to 208, and
one session left by an aborted first run deleted. After that the record
was identical, and no session for `dp` remained. Screenshots (52) stay in
the session scratchpad; some show a member's profile form.

**The suite** was not run again: no code changed after task 03's gated run
(1769 tests, OK), and CI passed on the same commit.

**#18, drafted for Brian:** narrow rather than close. What remains is
jQuery itself, which Foundation 6.2's JavaScript needs, and jQuery UI's
datepicker and autocomplete.

**Shipped 2026-11-26.** Docs committed (`1433be5a`); `main` had nothing new
to merge. CI green on the branch; `main` fast-forwarded to `1433be5a` and
pushed (Brian said to, after the permission check stopped the first try);
CI green on `main` too.
Brian deployed (`git pull`, `make prod-up`; no migrations) and checked
live: it looks good. **#18 narrowed, not closed** (comment posted): what
remains is jQuery itself, which Foundation needs, and jQuery UI's
datepicker and autocomplete. **`base.html`, its assets and `V3_DESIGN` are
gone from production; step 12 is complete.**

**Still open, carried forward:** #41 (`flag_icon`); #42; #43; #50 (a long
link in a news story scrolls narrow phones sideways); steps 13 (phone
banner), 14 (tablet widths) and 15 (phone header).

## Step 13 task 01 — the phone banner re-measures — DONE 2026-11-26, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step13/task-01-orbit-remeasures.code-task.md`.
Branch `orbit-remeasure`, on `e69ed9e5`.

**Upstream, read first.** `js/foundation.orbit.js` at v6.2.0, v6.3.0,
v6.3.1, v6.4.0, v6.4.3, v6.5.0 and v6.5.3 (raw from GitHub). **6.3.0 added
the fix and 6.4 and 6.5 keep it**: `_init` sets `data-resize` and an id on
the Orbit, and `_events` binds `resizeme.zf.trigger` to `_prepareForOrbit`.
6.3.0 also changed the measuring: `_prepareForOrbit` stopped capping each
slide's `max-height` (`_setSlideHeight`), and `_setWrapperHeight` hides all
but the active slide rather than all but the first. The vendored 6.2.0
already fires `resizeme.zf.trigger` on `[data-resize]` elements for other
plugins.

**Brian chose the port (option A)** over a `changed.zf.mediaquery` handler
in `sg101.js`: the port is Foundation's own fix, needs no clearing step
(nothing caps the heights any more), and fixes 6.2.0's re-measure hiding
the shown slide. The four edits to `sg101/static/js/v3/foundation.min.js`
are recorded as the seventh hand edit in `sg101/static/js/vendor/README.md`.

**Tests**, in `core/tests/test_browser.py` (`PhoneBannerTestCase`), written
first. Red run: the two narrowing tests timed out with the banner at 0;
the loaded-at-402 test passed (102 px, next button works), pinning today's
behaviour. Green: all three, and the class passed three more runs.

**Measured after the port**, headless on the dev server: loaded at 1280
and narrowed to 402, the banner is 101 px; with the second slide showing,
widened and narrowed again, it stays the shown slide; narrowed further to
360 the banner re-measures to 91 px (6.2.0 never re-measured at all);
autoplay still rotates; no page error. **The hidden slide**: at re-measure
the inactive slide measures 0, so the banner takes the active slide's
height. The two differ by at most 2 px (89 and 91 at 360), so nothing
visibly clips.

**Mutations, each restored byte-identical (checksummed):** each of the four
edits reverted alone.

1. No `data-resize`: both narrowing tests fail.
2. No `resizeme` binding: both fail.
3. The `max-height` cap back: both fail (the re-measure reads 0).
4. All-but-first hiding back: **at first nothing failed**. The slide test
   checked visibility before Foundation's debounced resize trigger had
   fired. It now waits for `resizeme.zf.trigger` after narrowing, and the
   mutation fails it alone.

Suite under the gate: 1772 tests, OK (1769 plus the three).

**Brian's dev check:** the banner appears on narrowing without a reload.
At first it didn't rotate for him: measured headless, the narrowed banner
rotates every 5 s exactly as one loaded at 402, but **the mouse resting on
it pauses it** (Foundation's `pauseOnHover`, default on, unchanged by the
port; 12 s hovered stayed on slide 0, rotated within 5 s of the mouse
leaving). With the pointer off the banner it rotated for him too. A phone
has no hover.

## Step 13 task 02 — the dev walk, Brian's phone check and shipping — walked and shipped 2026-11-26

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step13/task-02-walk-and-ship.code-task.md`.
Branch `orbit-remeasure`, on `08fa6c6e` (CI green).

**The walk**, headless Chromium in the `web` container against the dev
server, anonymous, the debug toolbar off: the home page, the forums index,
topic 41535 and the polls page, each loaded at 1280, narrowed to 402, 375
and 360, then widened back to 1280.

| Width | Banner | Next button | Page errors |
|---|---|---|---|
| loaded at 1280 | hidden | — | none |
| 402 | 101 px, logo showing | moves | none |
| 375 | 95 px (the second slide, after Next at 402) | moves | none |
| 360 | 89 px, logo showing | moves | none |
| back to 1280 | hidden; the desktop logo 200 px | — | none |

The same on all four pages. The only sideways scroll is the home page's 19
px at 375 and 34 px at 360: story 1841, #50, which predates this step.
Screenshots (16) stay in the session scratchpad. **The walk left the dev
database as found**: the topic's one anonymous view (208 → 209) was put
back.

**Brian's phone check**, on the dev server at the Mac's LAN address (Chrome
on the phone needed the local-network permission first): in landscape the
banner is hidden and the desktop header shows; turned upright, without a
reload, the banner appears above the menu; left alone, it slides to the
next image. **The landscape-to-portrait case, inferred since step 3, is
now seen working.**

**The suite** was not run again: no code changed after task 01's gated run
(1772 tests, OK), and CI passed on the same commit.

**Shipped 2026-11-26.** Docs committed (`a25ea882`); `main` had nothing new
to merge. CI green on the branch; `main` fast-forwarded to `a25ea882` and
pushed on Brian's word; CI green on `main` too. Brian deployed (`git pull`, `make prod-up`; no
migrations) and checked on his phone at surfguitar101.com: it works as
expected. **The phone banner re-measures in production; step 13 is
complete.**

**Still open, carried forward:** #41 (`flag_icon`); #42; #43; #50 (a long
link in a news story scrolls narrow phones sideways); steps 14 (tablet
widths) and 15 (phone header).

## Step 14 task 01 — tablet widths measured, remedies chosen — DONE 2026-11-28, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step14/task-01-measure-tablet-widths.code-task.md`.
Branch `tablet-widths`, on `b5161d6f`. No code changed.

**The probe**: headless Chromium in the `web` container against the dev
server, the debug toolbar off, every non-GET request aborted by a context
route, each width a fresh load with every box measured in one `evaluate`.
Sessions for member `dp` (pk 32) and moderator `CaptainSpringfield` (pk 12,
moderates Gear) made directly through `AUTHENTICATION_BACKENDS[0]` and
deleted after. Snapshot first: `sg101-20261128-151140-before-step14-measure.dump`.
Widths 360, 640, 768, 1023, 1024 and 1280. Overflow is
`scrollWidth - clientWidth` on the document; its cause is the outermost
element whose box passes the viewport, or, where no box does, the text node
that does.

**The pages** (task 05 re-walks the same list):

- anonymous, 53: the home page, about, colophon, both policies, store,
  login, register, password reset, username query, band map, calendar,
  contact, contests and one contest, donations, the forums index, Gear,
  Surf Music, topics 41534 and 24295, active topics, unanswered, links (index,
  a category, a link, new, popular), news (date, archive, categories, a
  category, story 1845, tags), podcast and episode 15, polls and poll 20,
  photo of the day. Twelve more send anonymous visitors to the login page and
  were measured as the member instead.
- member, 30 + 15: those twelve (the five downloads pages, posts for a user,
  members, two profiles, one for the 30-character
  `KawangaNuts99999_OzziLopez_999`, search, a gallery, `markdown_help`), plus
  a user photo, contests and podcast; and the home page, forums index, Gear,
  topic 41534, unread, favorites, subscriptions, my posts, new topic, new
  post, edit post, poll 20, story 1845, news submit, downloads add, calendar
  add and change, links add, band map add, the five message pages and a
  message, profile (me, edit, elsewhere, avatar), password change, photo
  upload.
- moderator, 10: the home page, Gear, topic 41534, `mod_forum` for Gear,
  split, move, post IP, stranger, spammer, edit post.

642 loads, all V3, no page errors. **`/core/markdown_help/` isn't a page:**
it renders `core/markdown_help.html` without `v3/base.html`, for the old
comment dialog (`core/comment_dialogs.html`). Left out.

**Nothing overflows at 1023 or 1024 any more.** Step 6's 21 px at 1024
(Gear, two long names side by side) measures 0, so the 10 rem Author column
proposed for it isn't needed. All the overflow is at 640 and 768:

| Cause | Pages | 640 | 768 |
|---|---|---|---|
| Forum tables | Gear, active topics (277); unanswered (219); Surf Music (210); `mod_forum` (237); the index (33 anonymous, 16 member) | up to 277 | up to 181 |
| Post box toolbar: 14 buttons, 714 px (forum posting); 13, 661 px (elsewhere) | topic reply box, new topic, new post, edit post (277); news submit, calendar add, PM compose, profile edit (211); downloads add, PM view (238) | 211-277 | 115-181 |
| Downloads nav menu, 531 px | every downloads page | 83 | 0 |
| Links nav menu | links pages (18 anonymous, 4 items); links add (94 member, 5 items) | 18-94 | 0 |
| An `h2` with one long unbroken word | a profile for a 30-character username (196); post IP (55) | 55-196 | 0-100 |

Unread, favorites, subscriptions and my posts don't overflow at any width.
The topic page's overflow is all from the reply box: with the toolbar
remedy injected it is 0.

**Candidates, by injected CSS** (no file changed), measured at all six
widths. Each left 360 and 1280 identical to before (overflow, visible
columns, toolbar buttons and rows):

| | Tables, worst at 640 | |
|---|---|---|
| T1 | 0 everywhere | the extra columns hidden until large; the phone rule up to large |
| T2 | 26 px (Gear, Surf Music, active, unanswered) | every column kept; the phone rule up to large |
| T3 | 0 everywhere | Author kept, Replies and Views hidden; names split mid-word at 640 |

| | Toolbar, worst at 640 | |
|---|---|---|
| B1 | 0 (toolbar's part) | the seven formatting buttons hidden until large |
| B2 | 53 px (forum posting) | the phone's 0.5 rem side padding up to large; 490 px |
| B3 | 0 (toolbar's part) | the menu a wrapping flex row at every width |

With B1 or B3, downloads add keeps 83 px (its nav menu) and the PM view 28
(`table.pm`). B3's rows: the forum box 2 from 640 to 1024 and 1 at 1280;
news submit 2 at 640 and 768, 1 from 1023. **At 1024 the forum box's 14
buttons need 714 px and get 712**, so the last wraps alone, where before the
page fit on one row. Task 03 shows Brian.

**Brian's choices, 2026-11-28, from screenshots** (57, in the session
scratchpad; they show members' posts and names):

- **Tables: T1.** Task 02.
- **Toolbar: B3.** Task 03.
- **The nav menus and long titles: folded into step 14,** as a new task 04
  (`task-04-nav-menus-and-titles`); the walk and ship became task 05.
- **Phone-only finds: filed.** #51, the private message view (`table.pm`,
  143 px at 360); #52, the podcast episode player (jPlayer's 420 px
  container, 70 px at 360). Also seen at 360, already known: #50 (home and
  news, 34 px) and the moderator's header (63 px, step 15).

**What the probe left in the dev database: nothing.** The snapshot was
restored, the search index rebuilt (`reconcile_search` clean) and Redis
rebuilt (`rebuild_redis --check`: matches). The two probe sessions were
deleted from the cache and the database.

## Step 14 task 02 — the forum tables fit tablet widths — DONE 2026-11-28, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step14/task-02-forum-tables.code-task.md`.
Branch `tablet-widths`.

**What changed.**

- `forums/index.html`, `forum_index.html`, `topic_list.html`,
  `mod_forum.html`: the extra columns (Replies, Author, Views; the index's
  Topics and Posts) are `show-for-large`, not `show-for-medium`. From 640 to
  1023 a topic table shows Topics and Last Post, `mod_forum` its checkboxes,
  Topics and Last Post. Phones are unchanged.
- The Author cell gets a class, `forum-table-author`, and
  `_sg101.scss` gives it `overflow-wrap: anywhere` from 1024 to 1199 only
  (`breakpoint(large only)`). The rebuilt `main.min.css` comes with it.

**Two departures from the task file, each measured and Brian's call
(2026-11-28):**

1. **The phone wrap rule was not extended to tablets.** T1 as chosen in task
   01 had it, but with the columns hidden it does nothing: the mutation
   removing it survived, and on dev's real tables (the index, Gear, Surf
   Music, active, unanswered) overflow measured 0 at 640, 768, 1023, 1024
   and 1280 with and without it. Brian: drop it. The phone rule and its
   comment are as before.
2. **1024 to 1099 with two long names.** The test's worst case, a topic
   whose author and last poster both have 30-character names, overflowed
   at 1024, where every column shows again: 39-41 px on a topic list, 7-9
   on `mod_forum`, 0 from 1100. Task 01's real data had none. Measured by
   injected CSS in a throwaway test, names split as counted by
   `getClientRects`:

   | At 1024 and up | Overflow 1024-1099 | Names split, 1024 to 1440 |
   |---|---|---|
   | nothing | 39 / 7 px | none |
   | the phone rule at every width | 0 | 3 of 6, even at 1440 |
   | `anywhere` on the Author cell | 0 | 1 of 6, even at 1440 |

   Brian chose the Author cell, at large only (1024-1199). At 1024 the
   30-character author name breaks into three lines; at 1200 and 1280 it
   is on one. In the dev data 157 of 15,302 members have names of 20
   characters or more; they started 556 of 35,831 topics.

**Tests.** `forums/tests/test_browser.py`, `TabletTablesBrowserTestCase`,
4 tests. The data: a topic started by `KawangaNuts99999_OzziLopez_999` with
the last reply from `michelschmittventuresguitarari`, and a one-post topic
for the unanswered list; logged in as a superuser.

- `test_no_forum_table_scrolls_a_tablet_sideways`: the index, a forum, the
  unanswered list and `mod_forum` at 640, 768, 1023 and 1024: no sideways
  scroll.
- `test_the_counts_and_author_show_from_1024`: a forum's visible headings
  at 360, 640, 1023 (Topics, Last Post) and 1024 (all five).
- `test_the_index_shows_its_counts_from_1024`: 1023 and 1024.
- `test_a_long_author_name_breaks_only_just_past_1024`: the 30-character
  name on more than one line at 1024, on one at 1200 and 1280.

Written first, they failed as expected: 16 failures, overflow of up to 329
px at 640, 233 at 768 and 41-42 at 1023 and 1024, and five columns at 640
and 1023.

**Mutations**, each restored byte-identical (checked by `shasum`):

| Mutation | Caught by |
|---|---|
| M1 the topic tables' columns back to `show-for-medium` | no-scroll (640), headings (640, 1023) |
| M2 the index's back to `show-for-medium` | index headings (1023) |
| M3 the phone rule kept phone-only (before it was dropped) | **survived**, which led to dropping it |
| M4 the Author cell's `overflow-wrap` removed | no-scroll (1024 × 3), long name (1024) |
| M5 the Author rule at `large up` | long name (1200, 1280) |

**A first mutation run was invalid and redone:** its backup step copied
nothing (zsh didn't split an unquoted file list), so the five mutations
stacked, and one `sed` also changed `table.sg101-stack`'s
`breakpoint(medium down)`. The working tree was rebuilt and checked line by
line against `git diff`, and the battery rerun from a bash script whose
restore is checked by `shasum`. The table above is from that rerun.

`forums`: 327 tests, OK, before the mutation runs. **The full suite under
the deprecation gate, once, after: 1776 tests, OK.**

## Step 14 task 03 — the post box toolbar fits tablet widths — DONE 2026-11-28, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step14/task-03-post-box-toolbar.code-task.md`.
Branch `tablet-widths`.

**What changed.** `_sg101.scss`:

- `.v3-editor .menu` is a wrapping flex row (`display: flex; flex-wrap:
  wrap`), at every width. Foundation's menu laid its items out as table
  cells, which never wrap, and a fieldset never shrinks below its contents,
  so the toolbar widened the page.
- The buttons' side padding is 0.625rem from medium up (Foundation's 1rem
  before); phones keep their 0.5rem.

The rebuilt `main.min.css` comes with it. No template changed: every button
still shows from medium up, and phones keep their seven.

**Measured on dev, wrapping alone, before the padding change** (member `dp`, session made through
`AUTHENTICATION_BACKENDS[0]` and deleted after, POSTs aborted):

| Width | Forum reply box (14 buttons, 714 px) | News submit (13, 661 px) |
|---|---|---|
| 640 | 2 rows, room 424 | 2 rows, room 450 |
| 1023 | 2 rows, room 711 | 1 row, room 737 |
| 1024 | 2 rows, room 712 | 1 row |
| 1050 and up | 1 row | 1 row |

Overflow 0 at every width. At 1280 the toolbar is one row, 844 px, as
before (screenshot checked).

**The padding, Brian's call (2026-11-28).** With wrapping alone, the forum
box's Help button sat on a row of its own from 1023 to about 1030 (714 px
wanted, 711-712 given). A 0.9375rem padding to fix just that was measured
and declined. Brian then asked whether the buttons were too far apart: at
1rem each icon (about 21 px) sat 32 px from the next, and the row read as
separate links rather than one toolbar. Measured on the forum reply box by
injected CSS, from medium up:

| Side padding | Toolbar | Button | 640 | 1024 | 1280 |
|---|---|---|---|---|---|
| 1rem (before) | 714 px | 46 x 43 | 2 rows | 2 rows (Help alone) | 1 row |
| 0.75rem | 602 px | 38 x 43 | 2 rows | 1 row | 1 row |
| 0.625rem | 546 px | 34 x 43 | 2 rows | 1 row | 1 row |

**Brian chose 0.625rem**, the phone's button width at every width. It also
ends the lone Help button at 1024. **Grouping the buttons** (formatting,
inserting, tools) is filed as #53.

**Phones keep 0.5rem, measured:** at 320 the forum box's seven buttons
need 254 px of 274 at 0.5rem and wrap to two rows at 0.625rem (282). News
submit's six fit either way. A 6 px sideways scroll at 320 for a logged-in
member, on both pages and either padding, is the header's Logout item
(right edge 326 px): plan step 15.

**Tests.**

- `forums` `TopicPageTestCase.test_the_reply_box_fits_a_tablet`: 640, 768,
  1023, 1024, no sideways scroll.
- `TopicPageTestCase.test_the_toolbar_wraps_only_where_it_must`: 7 buttons
  on 1 row at 320, all 14 on more than one row at 640, 14 on 1 row at 1024
  and at 1280.
- `TopicPageTestCase.test_a_wrapped_toolbar_still_works`: at 640, Bold
  wraps the selection and Help, on the second row, opens its modal. It
  passed before the change too: it guards that wrapping doesn't break the
  buttons, which an overflowing toolbar didn't either.
- `news` `SubmitPostBoxTestCase.test_the_post_box_fits_a_tablet`: 640, 768,
  1023.

Written first, the three others failed: 277 and 181 px at 640 and 768 on
the reply box, 211 and 115 on news submit, one row at 640.

**Mutations**, from a bash script whose restore is checked by `shasum`,
each restored byte-identical:

| Mutation | Caught by |
|---|---|
| N1 the flex rule removed | both fit tests (640, 768), wraps-only-where |
| N2 `flex-wrap` removed | both fit tests (640, 768), wraps-only-where |
| N3 `> li { display: block }` removed | **survived**: a flex container makes its children blocks itself, so the rule was dropped |
| N4 the phone padding removed (before the 0.625rem change) | wraps-only-where (360 wraps to 2 rows) |
| P1 the 0.625rem padding removed | wraps-only-where (1024 back to 2 rows) |
| N4b the phone padding removed (after it) | **survived** with the phone check at 360, where 0.625rem fits; caught once the check moved to 320 |

N2's first run didn't mutate (its anchor text occurs twice, and the
script's guard refused it); it was rerun with a unique anchor, as was N1
after N3's rule went.

**The full suite under the deprecation gate, once, after the padding change:
1780 tests, OK.**

## Step 14 task 04 — the section menus and long page titles fit tablet widths — DONE 2026-12-05, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step14/task-04-nav-menus-and-titles.code-task.md`.
Branch `tablet-widths`.

**What changed.** `_sg101.scss`, with the rebuilt `main.min.css`:

- `.menu-centered > .menu` is a centred, wrapping flex row from medium up.
  That covers the downloads, links and news section menus. Foundation laid
  them out as table cells, which never wrap. Phones keep the vertical list.
- `h2` gets `overflow-wrap: anywhere`, site-wide. A word breaks only where
  it would otherwise overflow.

No template changed.

**The candidates, by injected CSS on dev** (headless Chromium in `web`,
every non-GET aborted, sessions for `dp` and `CaptainSpringfield` made
through `AUTHENTICATION_BACKENDS[0]` and deleted after). Overflow at 640:

| | Downloads (member) | Links, anonymous / member | Profile, 30-char name | Post IP |
|---|---|---|---|---|
| today | 83 | 18 / 94 | 196 | 302 |
| M1 `large-horizontal` (vertical to 1023) | 0 | 0 / 0 | | |
| M2 wrapping flex row | 0 | 0 / 0 | | |
| M3 0.5rem side padding at medium | 3 | 0 / 14 | | |
| `h2` `overflow-wrap: anywhere` | | | 0 | 0 |

M1 and M2 measured 0 at 768 and 1023 as well. M2's rows: two at 640 and
768 (one for anonymous links at 768), one at 1023. Today at 768
"Highest Rated" breaks over two lines inside its cell, and with M2 it moves
to the second row instead. M1 stacks five 24 px items, 232 px tall, from
640 to 1023. News doesn't overflow at any width. At 640 its "Submit News"
broke inside its cell, and with M2 it goes to a second row.

**A longer post IP than task 01's**, an IPv6 address on a Gear post (not
quoted), overflowed by 206 px at 768 and **15 at 1023**, where task 01 had
found none. With the `h2` rule: 0 at 640, 768, 1023 and 1280. Its 63 px at
360 is unchanged with or without it: the moderator's header, plan step 15.

**Brian's choices, 2026-12-05, from screenshots** (in the session
scratchpad): **M2, the news menu included, and the `h2` rule on every
`h2`** rather than a class on the dozen titles that print a member's
string (usernames, IPs, topic, forum and event names).

**360 and 1280 unchanged, measured on the real build:** every menu item's
box on downloads (member) and links (anonymous and member) is identical to
today's at 360, 1023 and 1280. At 640 and 768 they match the injected M2.
The news menu was measured by overflow and row count only (one row from 768
up, as today), not box by box. With the `h2` rule the profile and post IP
titles have the same height at 1280 as before.

**Tests**, at 640, 768 and 1023, no sideways scroll:

- `downloads/tests/test_browser.py` (new),
  `NavigationMenuBrowserTestCase.test_the_menu_fits_a_tablet`: the index,
  as a member.
- `weblinks/tests/test_browser.py` (new),
  `NavigationMenuBrowserTestCase.test_a_members_menu_fits_a_tablet`: links
  add, as a member (the five-item menu).
- `bio` `ViewProfileBrowserTestCase.test_a_long_username_fits_a_tablet`: a
  profile for `KawangaNuts99999_OzziLopez_999`.

Written first, they failed with task 01's numbers: 83, 94, and 196 and 100.

**Mutations**, on the built `main.min.css`, each restored and checked
byte-identical by `sha256`:

| Mutation | Caught by |
|---|---|
| A the menu flex rule removed | downloads and links (640) |
| B `flex-wrap` removed | downloads and links (640) |
| C `justify-content` removed | **survived**: no test checks position. Centring is covered by the box-by-box comparison above, not by a test (Brian prefers few CSS tests) |
| D the `h2` rule removed | profile (640, 768) |

**The full suite under the deprecation gate, once, after the mutations: 1783
tests, OK.**

## Step 14 task 05 — the tablet-width walk and shipping — walked and shipped 2026-12-05

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step14/task-05-walk-and-ship.code-task.md`.
Branch `tablet-widths`, on `347e4768` (CI green).

**Task 01's probe and logs were gone** with its session scratchpad, so the
probe was rebuilt from task 01's page list above. **So that before and after
come from one measurer, it ran twice:** on `b5161d6f` (the step 14 task
files, no step 14 code) checked out in place, and on `347e4768`. Headless
Chromium in `web` against the dev server, the debug toolbar off, every
non-GET aborted by a context route. Sessions for `dp` (pk 32) and
`CaptainSpringfield` (pk 12) were made through `AUTHENTICATION_BACKENDS[0]`
and deleted after. The ten fragment caches (the sidebar's five, the home
slideshow, the forum index's two, member flags, top donors) were deleted
before each run. Snapshot first:
`sg101-20261205-145220-before-step14-walk.dump`.

**The pages:** 41 anonymous, 46 member (task 01's twelve login-only pages
among them) and 10 moderator, at 360, 640, 768, 1023, 1024 and 1280: 582
loads per run. All 200, all V3, no page errors, no redirects, in both runs.
`markdown_help` was left out, as in task 01. The post IP, stranger, spammer
and edit subjects are the newest Gear post not by the moderator (485647).

**Sideways scroll, before → after.** All 44 pages that scrolled at any
width are listed. Every other page measured 0 everywhere, both times.

| Page | 640 | 768 | 1023 / 1024 |
|---|---|---|---|
| Gear, active topics (anonymous, member, moderator) | 277 → 0 | 181 → 0 | 0 |
| Surf Music | 210 → 0 | 114 → 0 | 0 |
| unanswered | 219 → 0 | 123 → 0 | 0 |
| `mod_forum` | 237 → 0 | 141 → 0 | 0 |
| the forums index (anonymous / member) | 33 / 16 → 0 | 0 | 0 |
| topic 41534, new topic, new post, edit post (both roles) | 277 → 0 | 181 → 0 | 0 |
| news submit, calendar add, PM compose, profile edit, download details | 211 → 0 | 115 → 0 | 0 |
| downloads add, a PM | 238 → 0 | 142 → 0 | 0 |
| the five downloads list pages | 83 → 0 | 0 | 0 |
| five links pages (anonymous) / links add (member) | 18 / 94 → 0 | 0 | 0 |
| a profile for a 30-character username | 196 → 0 | 100 → 0 | 0 |
| post IP (moderator) | 55 → 0 | 0 | 0 |

These match task 01's numbers. **After: no page scrolls sideways at 640,
768, 1023 or 1024.**

**360 and 1280 unchanged:** scroll, visible table columns and the toolbar's
buttons and rows are identical before and after on all 97 page and role
pairs at both widths (0 differences). What scrolls at 360 is what task 01
found, unchanged:

- the home page, news date and a tag page, 34 px: #50
- the podcast episode, 70: #52
- a PM, 6: #51 (task 01's 143 was a different message)
- the moderator's header, 63, on all ten moderator pages: step 15

None scrolls at 1280.

**Columns and toolbar, after.** The topic tables show 2 columns from 640
to 1023 (`mod_forum` 3), and 5 (the index 4) from 1024. Favorites and
subscriptions keep their 2. Each toolbar keeps every button (14 forum, 13
elsewhere): 2 rows at 640, 1 from 1023, where before it was one
overflowing row. Screenshots (84, both runs, nine demo pages at 640, 768
and 1024) stay in the session scratchpad. At 768 the forum box's Help
button sits alone on the second row.

**The walk left the dev database as found:** the snapshot was restored,
`reindex_search` rebuilt 518,286 documents, `reconcile_search` is clean and
`rebuild_redis --check` matches. The working tree was clean after both
checkouts.

**The suite** was not run again: no code has changed since task 04's gated
run (1783 tests, OK), and CI passed on `347e4768`.

**Shipped 2026-12-05.** Docs committed (`59ba0d14`); `main` had nothing
new to merge. CI green on the branch; `main` fast-forwarded to `59ba0d14`
and pushed on Brian's word; CI green on `main` too. Brian deployed (`git
pull`, `make prod-up`; no migrations) and checked surfguitar101.com at a
tablet width: it looks good. **Every V3 page fits from 640 to 1024 in
production; step 14 is complete.**

**Still open, carried forward:** #41 (`flag_icon`); #42; #43; #50 (a long
link in a news story, phones); #51 (`table.pm`, phones); #52 (the podcast
player, phones); #53 (grouping the toolbar's buttons); step 15 (the phone
header).

## Step 15 task 01 — the phone header fits a long username — DONE 2026-12-05, unstaged for review

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step15/task-01-phone-header.code-task.md`.
Branch `phone-header`, cut from `main` at `8d7ed409` (the task files).

**What changed.**

- `v3/base.html`, the top bar's account links, below medium only:
  - The profile link reads "Profile". The username and "'s " sit in a
    `show-for-medium` span.
  - Private Messages is an envelope (`fi-mail`, `hide-for-medium`) with its
    unread badge.
- `_sg101.scss`: the label's span, `.messages-label`, is hidden on a phone
  by Foundation's `element-invisible`, so screen readers still read "Private
  Messages". The rebuilt `main.min.css` comes with it.
- From medium up the markup renders as before. Logout is unchanged: still a
  POST with its CSRF token.

**The label comes before the icon in the markup.** With the icon first,
Foundation's `.menu > li > a i + span` gave the label `vertical-align:
middle`, which made the link 1 px taller and moved the header 1-2 px at
640-1280 for members with a badge or a long name. Measured, then fixed by
the order; the template comment says why.

**The options, measured on dev by DOM edits** (headless Chromium in `web`,
GETs only, sessions for `dp`, `CaptainSpringfield` and
`KawangaNuts99999_OzziLopez_999` made through `AUTHENTICATION_BACKENDS[0]`
and deleted after). Every member was given an unread badge of "12", the
widest case. Sideways scroll at 320 / 360, and the top bar's height:

| | `dp` | `CaptainSpringfield` | 30 characters | Bar |
|---|---|---|---|---|
| today | 6 / 0 | 103 / 63 | 236 / 196 | 134 |
| A "Profile" | 6 / 0 | 6 / 0 | 6 / 0 | 134 (labels break over two lines) |
| B envelope | 0 / 0 | 59 / 19 | 193 / 153 | 127 |
| **A + B** | **0 / 0** | **0 / 0** | **0 / 0** | **104**, anonymous's height |
| C account links into the phone menu | 0 | 0 | 0 | 104, Logout and badge hidden |
| D the bar wraps | 0 | 0 | 0 | 149, 203 for 30 characters |

**Brian chose A + B (2026-12-05)** from screenshots (session scratchpad; they
show members' names).

**Measured on the real build, before (`main`, by `git stash`) and after**,
at 320, 360, 375, 640, 768, 1024 and 1280, for anonymous and the three
members:

- At 320-375, the scroll is 0 for everyone and the bar 104 px.
- **From 640 up, every header item's box (text, left, top, width, height)
  and the bar's height are identical** to `main` for all four roles.
- Anonymous is identical at every width.

**Tests**, `core/tests/test_browser.py`. `PhoneHeaderTestCase` logs in as a
30-character member with an unread message:

- `test_the_header_fits_a_phone`: at 320 and 360, Logout visible and no
  sideways scroll. Failed first: 236 and 196 px.
- `test_logout_works_on_a_phone`: at 320, Logout logs out.
- `test_an_unread_message_shows_on_a_phone`: the badge reads 1 and is
  visible.
- `test_the_messages_link_shows_with_nothing_unread`: the envelope shows
  with no badge.
- `test_the_messages_link_keeps_its_name_on_a_phone`: the link's accessible
  name starts "Private Messages".

`AnonymousPhoneHeaderTestCase.test_the_header_fits_a_phone`: 320 and 360.
The logout, badge and anonymous tests passed before the change too. They
guard what the fix must not break.

**Mutations**, from a script whose restores are checked by `sha256`, each
restored byte-identical:

| Mutation | Caught by |
|---|---|
| M1 the username shown on a phone | fits (320, 360) |
| M2 the label's phone rule removed | fits (320) |
| M3 the envelope removed | **survived at first** (the label hidden, the link vanished with nothing unread); `test_the_messages_link_shows_with_nothing_unread` was added, and catches it |
| M4 the envelope shown from medium up | **survived**: no test checks the desktop header's look (Brian prefers few CSS tests); the box comparison above covers it |
| M5 the label removed | the accessible name |

**The full suite under the deprecation gate, once, after the mutations: 1789
tests, OK.**

## Step 15 task 02 — the phone walk and shipping — walked and shipped 2026-12-05

Task file: `.agents/tasks/2026-10-10-v3-forums-and-js/step15/task-02-walk-and-ship.code-task.md`.
Branch `phone-header`, on `5a748dba` (CI green).

**The walk** is step 14 task 05's probe with two changes. The widths are
320, 360, 640 and 1280. A fourth role was added: the 30-character member
(`KawangaNuts99999_OzziLopez_999`), walking the member's 46 pages. It also
records the header: the top bar's height, and whether Logout, the unread
badge and search are visible and inside the window. It ran twice, before
(`main`, `8d7ed409`, no step 15 code) and after (`5a748dba`), with the same
hygiene:

- POSTs aborted
- sessions made through `AUTHENTICATION_BACKENDS[0]` and deleted after
- the fragment caches deleted before each run
- snapshot first: `sg101-20261205-161152-before-step15-walk.dump`

In the dev data `CaptainSpringfield` has one unread message, so the real
badge was walked.

**143 page and role pairs, 572 loads per run.** No page errors and the same
statuses in both runs. All V3 but one: the 30-character member opening
`dp`'s edit-post page gets the bare 403 page, before and after.

**Sideways scroll at 320 / 360, before → after:**

| Role | Pages | Before | After |
|---|---|---|---|
| moderator | 9 of 10 | 103 / 63 | **0 / 0** |
| 30-character member | 44 of 46 | 236 / 196 | **0 / 0** |
| `dp` | 44 of 46 | 6 / 0 | **0 / 0** |
| every role | the home page | 74 / 34 (`dp`, anonymous); the header's, larger, for the other two | 74 / 34: #50 |
| anonymous | news date, a tag page | 74 / 34 | 74 / 34: #50 |
| anonymous | podcast episode 15 | 110 / 70 | 110 / 70: #52 |
| `dp` | a PM | 46 / 6 | 46 / 6: #51 |

**After, nothing in the header scrolls a phone.** What remains at 320 and
360 is the three filed issues, by what they measured before.

**On a phone, after:** the top bar is 104 px for every member at 320 and
360, Logout is visible and inside the window on every page, and the
moderator's badge (1) shows.

**640 and 1280 unchanged:** scroll, table columns, toolbar, bar height and
every header item's box (text, position, size) are identical before and
after on all 143 pairs (0 differences).

Screenshots (88, the top bar for eleven pages at 320 and 360) stay in the
session scratchpad. **The walk left the dev database as found:** the
snapshot was restored, `reindex_search` rebuilt 518,286 documents,
`reconcile_search` is clean and `rebuild_redis --check` matches. The
working tree was clean after both checkouts.

**Brian's phone check**, on the dev server at the Mac's LAN address, logged
in as `Brian`, with a test PM from `dp` sent to him on dev for the purpose
(message 33172, dev only): the header fits, Logout works, the unread badge
showed beside the envelope and cleared once the message was read. Passed.

**The suite** was not run again: no code has changed since task 01's gated
run (1789 tests, OK), and CI passed on `5a748dba`.

**Shipped 2026-12-05.** Docs committed (`4a9d366b`); `main` had nothing
new to merge. CI green on the branch; `main` fast-forwarded to `4a9d366b`
and pushed on Brian's word; CI green on `main` too. Brian deployed (`git
pull`, `make prod-up`; no migrations) and checked surfguitar101.com on his
phone, logged in: it looks good. **The phone header fits a long username in
production; step 15 is complete, and with it every step of this plan.**

**Still open, carried forward:** #41 (`flag_icon`); #42; #43; #50 (a long
link in a news story, phones); #51 (`table.pm`, phones); #52 (the podcast
player, phones); #53 (grouping the toolbar's buttons).
