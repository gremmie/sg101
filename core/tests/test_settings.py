"""Tests for 12-factor env-var settings loading.

Configuration comes from environment variables. These verify the two properties
that matter:

  * a value set in the environment flows through to the Django setting, and
  * a missing REQUIRED variable (SECRET_KEY) makes the app refuse to start
    (ImproperlyConfigured) rather than booting with a bad/empty value.

Each case imports the settings in a fresh subprocess so we can control the
environment without disturbing the already-configured test process. DOTENV_PATH
points read_env() at a nonexistent file, so the environment we pass is the only
source of config.
"""
import copy
import importlib
import json
import os
import subprocess
import sys

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NO_DOTENV = os.path.join(ROOT, 'this-dotenv-does-not-exist.env')

# Accessing a setting forces the settings module -- and thus base.py's env-var
# reads -- to load.
SNIPPET = (
    "from django.conf import settings\n"
    "import sys\n"
    "sys.stdout.write('SECRET_KEY=' + settings.SECRET_KEY)\n"
)


# The two modules the site actually deploys. Both are asserted about below, for
# the same reason each time: what they configure is never exercised by the suite,
# which runs under `test`.
DEPLOYMENT_SETTINGS = ['sg101.settings.dev', 'sg101.settings.production']

SEARCH_LOGGING_SNIPPET = (
    "import json\n"
    "import sys\n"
    "from django.conf import settings\n"
    "config = settings.LOGGING\n"
    "sys.stdout.write(json.dumps({\n"
    "    'handler': config['handlers']['search'],\n"
    "    'logger': config['loggers']['search'],\n"
    "}))\n"
)


def _run(env_overrides, snippet=SNIPPET):
    """Load settings in a subprocess; return (returncode, stdout, stderr).

    snippet defaults to reading SECRET_KEY back out; pass another to read a
    different setting, since any attribute access is enough to force the
    settings module -- and base.py's env-var reads -- to load.
    """
    env = os.environ.copy()
    env['DJANGO_SETTINGS_MODULE'] = 'sg101.settings.docker_test'
    env['DOTENV_PATH'] = NO_DOTENV
    for key, value in env_overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    proc = subprocess.Popen(
        [sys.executable, '-c', snippet],
        cwd=ROOT, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    out, err = proc.communicate()
    return proc.returncode, out.decode('utf-8', 'replace'), err.decode('utf-8', 'replace')


class EnvVarSettingsTests(SimpleTestCase):

    def test_secret_key_read_from_environment(self):
        """A SECRET_KEY set in the environment reaches settings.SECRET_KEY."""
        code, out, err = _run({'SECRET_KEY': 'sentinel-from-env-12345'})
        self.assertEqual(code, 0, msg=err)
        self.assertIn('SECRET_KEY=sentinel-from-env-12345', out)

    def test_missing_required_var_fails_loudly(self):
        """With SECRET_KEY unset, importing settings raises ImproperlyConfigured."""
        code, out, err = _run({'SECRET_KEY': None})
        self.assertNotEqual(code, 0)
        self.assertIn('ImproperlyConfigured', err)
        self.assertIn('SECRET_KEY', err)


class UserPhotoUploadSettingsTests(SimpleTestCase):
    """The upload destination and the user-content whitelist have to agree.

    USER_IMAGES_SOURCES lists the hosts members may reference in posts, enforced
    by core.html.image_check() at submit time. Uploading a photo is only useful
    because the detail page hands the member markup to paste into a post, so an
    upload host missing from that list produces a photo that uploads, appears in
    its gallery, and cannot be posted. Settings refuse to load instead.
    """

    def test_defaults_reproduce_the_previous_hardcoded_values(self):
        """With nothing set, the env-backed settings match what they replaced."""
        code, out, err = _run({
            'SECRET_KEY': 'x',
            'USER_PHOTOS_BUCKET': None,
            'USER_PHOTOS_BASE_URL': None,
            'USER_PHOTOS_REGION': None,
        }, snippet=(
            "from django.conf import settings\n"
            "import sys\n"
            "sys.stdout.write('|'.join([settings.USER_PHOTOS_BUCKET,\n"
            "                           settings.USER_PHOTOS_BASE_URL,\n"
            "                           settings.USER_PHOTOS_REGION]))\n"
        ))
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(
            out.strip(),
            'sg101.user.photos|https://s3-us-west-1.amazonaws.com|us-west-1')

    def test_all_three_are_read_from_the_environment(self):
        """Each of the three overrides reaches its setting.

        The base URL override uses a host that is already whitelisted, so this
        exercises the override rather than the guard below.
        """
        code, out, err = _run({
            'SECRET_KEY': 'x',
            'USER_PHOTOS_BUCKET': 'bucket-from-env',
            'USER_PHOTOS_BASE_URL': 'https://s3.amazonaws.com',
            'USER_PHOTOS_REGION': 'region-from-env',
        }, snippet=(
            "from django.conf import settings\n"
            "import sys\n"
            "sys.stdout.write('|'.join([settings.USER_PHOTOS_BUCKET,\n"
            "                           settings.USER_PHOTOS_BASE_URL,\n"
            "                           settings.USER_PHOTOS_REGION]))\n"
        ))
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(
            out.strip(),
            'bucket-from-env|https://s3.amazonaws.com|region-from-env')

    def test_upload_host_outside_the_whitelist_refuses_to_boot(self):
        code, out, err = _run({
            'SECRET_KEY': 'x',
            'USER_PHOTOS_BASE_URL': 'https://elsewhere.example.com',
        })
        self.assertNotEqual(code, 0)
        self.assertIn('ImproperlyConfigured', err)
        self.assertIn('USER_IMAGES_SOURCES', err)
        self.assertIn('elsewhere.example.com', err)



class EmailAllowlistSettingsTests(SimpleTestCase):
    """EMAIL_ALLOWLIST is read from the environment as the backend reads it.

    Read through core.mail_backends.allowlist() rather than the raw setting,
    because what matters is the set of addresses the backend ends up allowing
    from a value typed into .env, spaces and capitals included.
    """

    SNIPPET = (
        "from core.mail_backends import allowlist\n"
        "import sys\n"
        "sys.stdout.write(','.join(sorted(allowlist())))\n"
    )

    def test_a_comma_separated_list_reaches_the_backend(self):
        code, out, err = _run({
            'SECRET_KEY': 'x',
            'EMAIL_ALLOWLIST': 'Tester@Example.com, brian@example.com',
        }, snippet=self.SNIPPET)
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(out, 'brian@example.com,tester@example.com')

    def test_unset_or_empty_allows_nobody(self):
        for value in (None, ''):
            with self.subTest(EMAIL_ALLOWLIST=value):
                code, out, err = _run({'SECRET_KEY': 'x',
                                       'EMAIL_ALLOWLIST': value},
                                      snippet=self.SNIPPET)
                self.assertEqual(code, 0, msg=err)
                self.assertEqual(out, '')

class SettingsImportIsolationTests(SimpleTestCase):
    """Importing a settings module must not reconfigure the running one.

    `from base import *` binds base's own mutable objects, so a module that
    edits MIDDLEWARE, INSTALLED_APPS or TEMPLATES in place edits them for
    whatever configuration is already live. Both deployment modules once did:
    an insert spliced the debug toolbar's middleware into every test that ran
    after the import -- harmless until debug-toolbar shipped a model, then 105
    errors from an app the registry never saw. production.py's version edited
    TEMPLATES, which changed how every later test loaded templates and never
    failed anything.

    No test reads a value out of these modules any more -- the ones that need
    what a deployment module configures load it in a subprocess. This case
    imports them because the import is the thing under test.

    Both are covered because the property belongs to the whole package, not to
    whichever module currently happens to edit something.

    Each module is reloaded so the assertion faces a real import rather than
    sys.modules handing back a module some earlier test already ran.
    """

    def live_settings(self):
        return (list(settings.MIDDLEWARE),
                list(settings.INSTALLED_APPS),
                copy.deepcopy(settings.TEMPLATES))

    def test_importing_deployment_settings_leaves_the_live_ones_alone(self):
        before = self.live_settings()
        for name in DEPLOYMENT_SETTINGS:
            with self.subTest(settings=name):
                sys.modules.pop(name, None)
                importlib.import_module(name)
                self.assertEqual(self.live_settings(), before)


class SearchLoggingSettingsTests(SimpleTestCase):
    """Where the deployed configuration sends search records.

    The suite runs under `test`, which configures no search logger, so the only
    way to cover "search logging lands in its own file and nowhere else" is to
    read the configuration the site deploys.

    Each module is loaded in a subprocess rather than imported, and what is read
    is that module's own LOGGING. Both matter: the subprocess keeps a settings
    module out of the running process, and reading the module's own value is
    what makes a deployment module that quietly stops using a shared
    configuration fail here rather than pass on the shared one.
    """

    def search_logging(self, module):
        """The `search` handler and logger as `module` configures them."""
        code, out, err = _run({'DJANGO_SETTINGS_MODULE': module,
                               'SECRET_KEY': 'x'},
                              snippet=SEARCH_LOGGING_SNIPPET)
        # Checked before the output is parsed: a subprocess that never loaded
        # settings would otherwise be asserted about vacuously.
        self.assertEqual(code, 0, msg=err)
        return json.loads(out)

    def test_search_gets_its_own_file(self):
        for name in DEPLOYMENT_SETTINGS:
            with self.subTest(settings=name):
                handler = self.search_logging(name)['handler']
                self.assertTrue(handler['filename'].endswith('search.log'))

    def test_search_does_not_reach_the_site_log(self):
        # propagate False is what keeps the root logger, and so sg101.log,
        # from collecting a copy of every search.
        for name in DEPLOYMENT_SETTINGS:
            with self.subTest(settings=name):
                logger_config = self.search_logging(name)['logger']
                self.assertFalse(logger_config['propagate'])
                self.assertEqual(logger_config['handlers'], ['search'])


# Builds a toolbar against a bare HttpRequest and reports which panels came out
# enabled. No view runs and no query is issued, which is the point: the panel
# set is a property of the configuration, so reading it must not depend on the
# database being populated.
TOOLBAR_WIRING_SNIPPET = (
    "import json\n"
    "import sys\n"
    "import django\n"
    "django.setup()\n"
    "from django.conf import settings\n"
    "from django.http import HttpRequest\n"
    "from debug_toolbar.toolbar import DebugToolbar\n"
    "request = HttpRequest()\n"
    "request.META['REMOTE_ADDR'] = '127.0.0.1'\n"
    "request.path = '/'\n"
    "toolbar = DebugToolbar(request, lambda r: None)\n"
    "sys.stdout.write(json.dumps({\n"
    "    'first_middleware': settings.MIDDLEWARE[0],\n"
    "    'installed': 'debug_toolbar' in settings.INSTALLED_APPS,\n"
    "    'disabled_panels': sorted(\n"
    "        settings.DEBUG_TOOLBAR_CONFIG.get('DISABLE_PANELS', [])),\n"
    "    'enabled_panels': sorted(p.panel_id for p in toolbar.enabled_panels),\n"
    "    'all_panels': sorted(p.panel_id for p in toolbar.panels),\n"
    "}))\n"
)

# What the toolbar's own middleware asks before showing itself.
TOOLBAR_SHOWN_SNIPPET = (
    "import json\n"
    "import sys\n"
    "from django.conf import settings\n"
    "shown = settings.DEBUG_TOOLBAR_CONFIG['SHOW_TOOLBAR_CALLBACK'](None)\n"
    "sys.stdout.write(json.dumps(shown))\n"
)

REDIRECTS_PANEL = 'debug_toolbar.panels.redirects.RedirectsPanel'
REDIRECTS_PANEL_ID = 'RedirectsPanel'
PROFILING_PANEL = 'debug_toolbar.panels.profiling.ProfilingPanel'
PROFILING_PANEL_ID = 'ProfilingPanel'


class DebugToolbarWiringTests(SimpleTestCase):
    """How the debug toolbar is wired into the dev settings.

    Properties the suite cannot see for itself: it runs under `test`, which
    installs no toolbar at all. They are read out of the dev module in a
    subprocess, for the reason the whole file uses one -- importing a deployment
    module here would splice its middleware into the running configuration.

    The middleware position is load-bearing and was measured rather than argued.
    From index 1 the toolbar sits *inside* CommonMiddleware, so an APPEND_SLASH
    request records as the inner 404 it really is and the 301 never reaches the
    history panel; from index 0 HistoryPanel records the 301. That only holds
    with RedirectsPanel off, because that panel answers the redirect with a 200
    interstitial rather than passing it through -- so position and panel are one
    decision.

    The panel is read as the toolbar itself resolves it, not out of the config
    dict alone. DISABLE_PANELS does not remove a panel from the list; it decides
    which panels come out enabled, and only an enabled panel intercepts
    anything.

    ProfilingPanel is asserted off by default but still on the toolbar, so it
    can be switched on for one page. Enabled for every request it makes
    concurrent requests fail -- cProfile allows one profiler at a time, and
    runserver is threaded -- and it was enabled when runserver was OOM-killed.
    The toolbar disables both panels by default, so an empty DISABLE_PANELS
    does not mean "leave the defaults alone" -- it means "turn both on".
    Mutating the configuration shows which assertion catches what:

      * toolbar moved to index 1 -> the middleware case alone. The panels are
        unaffected by where the middleware sits.
      * DISABLE_PANELS emptied -> the config case, and both panels come out
        enabled.
      * the DISABLE_PANELS key misspelled -> the config case alone. The
        toolbar's defaults then disable the same two panels, so nothing a
        browser shows changes; only the config dict sees the typo.
      * ProfilingPanel dropped from DISABLE_PANELS -> the config case and the
        profiling case.

    The toolbar is hidden unless DEBUG_TOOLBAR is set, and these wiring cases
    hold either way: only SHOW_TOOLBAR_CALLBACK reads it.
    """

    def toolbar_wiring(self):
        code, out, err = _run({'DJANGO_SETTINGS_MODULE': 'sg101.settings.dev',
                               'SECRET_KEY': 'x'},
                              snippet=TOOLBAR_WIRING_SNIPPET)
        # Checked before parsing: a subprocess that never loaded settings would
        # otherwise be asserted about vacuously.
        self.assertEqual(code, 0, msg=err)
        return json.loads(out)

    def test_toolbar_is_installed_and_first_in_middleware(self):
        wiring = self.toolbar_wiring()
        self.assertTrue(wiring['installed'])
        self.assertEqual(wiring['first_middleware'],
                         'debug_toolbar.middleware.DebugToolbarMiddleware')

    def test_redirects_and_profiling_panels_are_turned_off(self):
        self.assertEqual(self.toolbar_wiring()['disabled_panels'],
                         sorted([PROFILING_PANEL, REDIRECTS_PANEL]))

    def test_redirects_panel_is_not_enabled_on_the_toolbar(self):
        """Off where it counts: the panel set the toolbar actually consults."""
        wiring = self.toolbar_wiring()
        self.assertIn(REDIRECTS_PANEL_ID, wiring['all_panels'])
        self.assertNotIn(REDIRECTS_PANEL_ID, wiring['enabled_panels'])

    def test_profiling_panel_is_available_but_not_enabled(self):
        """Switched on per page from the toolbar, never for every request."""
        wiring = self.toolbar_wiring()
        self.assertIn(PROFILING_PANEL_ID, wiring['all_panels'])
        self.assertNotIn(PROFILING_PANEL_ID, wiring['enabled_panels'])

    def test_the_panel_that_does_its_job_stays_enabled(self):
        """HistoryPanel replaces RedirectsPanel."""
        self.assertIn('HistoryPanel', self.toolbar_wiring()['enabled_panels'])

    def toolbar_shown(self, **env):
        """Whether the dev settings show the toolbar, given these variables."""
        code, out, err = _run({'DJANGO_SETTINGS_MODULE': 'sg101.settings.dev',
                               'SECRET_KEY': 'x', **env},
                              snippet=TOOLBAR_SHOWN_SNIPPET)
        self.assertEqual(code, 0, msg=err)
        return json.loads(out)

    def test_the_toolbar_is_hidden_unless_asked_for(self):
        self.assertIs(self.toolbar_shown(DEBUG_TOOLBAR=None), False)

    def test_debug_toolbar_shows_it(self):
        self.assertIs(self.toolbar_shown(DEBUG_TOOLBAR='True'), True)

    def test_debug_toolbar_false_hides_it(self):
        self.assertIs(self.toolbar_shown(DEBUG_TOOLBAR='False'), False)


DEPLOYED_LOGGING_SNIPPET = (
    "import json\n"
    "import sys\n"
    "from django.conf import settings\n"
    "sys.stdout.write(json.dumps(settings.LOGGING, default=str))\n"
)

# The differences between the two deployments' logging, as sg101/settings/
# logging_config.py's TARGETS table expresses them. Spelled out here rather than
# imported from the helper: a test that reads its expectations out of the thing
# under test cannot fail when that thing changes.
EXPECTED_LOGGING_DIFFERENCES = {
    'disable_existing_loggers',
    'handlers.auth.level',
    'handlers.email.level',
    'handlers.search.level',
    'handlers.turnstile.level',
    'loggers.auth.level',
    'loggers.django.request',
    'root.level',
    # Production rotates nothing from inside the application: logrotate on the
    # host renames once for every process, so the handler only has to notice.
    # WatchedFileHandler takes neither size nor count, hence three keys each.
    'handlers.file.class',
    'handlers.file.maxBytes',
    'handlers.file.backupCount',
    'handlers.auth.class',
    'handlers.auth.maxBytes',
    'handlers.auth.backupCount',
    'handlers.email.class',
    'handlers.email.maxBytes',
    'handlers.email.backupCount',
    'handlers.search.class',
    'handlers.search.maxBytes',
    'handlers.search.backupCount',
    'handlers.turnstile.class',
    'handlers.turnstile.maxBytes',
    'handlers.turnstile.backupCount',
}

FILE_HANDLERS = ('file', 'auth', 'email', 'search', 'turnstile')
WATCHED = 'logging.handlers.WatchedFileHandler'
ROTATING = 'logging.handlers.RotatingFileHandler'


# Where each module's own logger object actually sends records, under the
# production dict. The point is the *object*: a logger can be renamed, or have
# its parent reassigned underneath it -- celery's get_task_logger() does exactly
# that -- and a name-based check cannot see either.
#
# The snippet imports the module first, so anything done to the logger at import
# time has happened before the destinations are read.
LOGGER_ROUTING_SNIPPET = (
    "import json\n"
    "import importlib\n"
    "import logging\n"
    "import os\n"
    "import sys\n"
    "import django\n"
    "django.setup()\n"
    "MODULES = json.loads(os.environ['ROUTING_MODULES'])\n"
    "def destinations(logger):\n"
    "    out, c = [], logger\n"
    "    while c:\n"
    "        for h in c.handlers:\n"
    "            f = getattr(h, 'baseFilename', None)\n"
    "            out.append(os.path.basename(f) if f else type(h).__name__)\n"
    "        c = c.parent if c.propagate else None\n"
    "    return sorted(out)\n"
    "result = {}\n"
    "for path in MODULES:\n"
    "    module_name, attr = path.rsplit(':', 1)\n"
    "    module = importlib.import_module(module_name)\n"
    "    result[path] = destinations(getattr(module, attr))\n"
    "sys.stdout.write(json.dumps(result))\n"
)

# Every module-level logger that is meant for a file of its own, and where its
# records must land. sg101.log appears beside email.log because that logger
# propagates on purpose -- the audit trail and the place anyone debugging looks
# first. `console` is production's container output.
EXPECTED_ROUTING = {
    'core.tasks:logger': ['StreamHandler', 'email.log', 'sg101.log'],
    'accounts.forms:email_logger': ['StreamHandler', 'email.log', 'sg101.log'],

    'accounts.forms:logger': ['auth.log'],
    'accounts.utils:logger': ['auth.log'],
    'accounts.views:logger': ['auth.log'],
    'antispam.receivers:logger': ['auth.log'],

    'search.tasks:logger': ['search.log'],
    'search.reconcile:logger': ['search.log'],
    'search.views:logger': ['search.log'],

    'antispam.turnstile:logger': ['turnstile.log'],

    # The rest are named by module and belong in the site log.
    'accounts.stats:logger': ['StreamHandler', 'sg101.log'],
    'core.whos_online:logger': ['StreamHandler', 'sg101.log'],
    'forums.latest:logger': ['StreamHandler', 'sg101.log'],
    'user_photos.storage:logger': ['StreamHandler', 'sg101.log'],
}


# How every configured handler writes one fixed instant, after django.setup() has
# set the process's local time to TIME_ZONE. Libraries' NullHandlers write
# nothing and are skipped; any other handler without a formatter gets logging's
# default, which writes local time, and is reported as such. Also reports that local offset, so a
# test can show the process was not already in UTC -- if it were, UTC output
# would prove nothing.
TIMESTAMP_SNIPPET = (
    "import json\n"
    "import logging\n"
    "import os\n"
    "import sys\n"
    "import time\n"
    "import django\n"
    "django.setup()\n"
    "epoch = float(os.environ['PROBE_EPOCH'])\n"
    "record = logging.LogRecord('probe', logging.ERROR, 'probe', 1, 'probe', None, None)\n"
    "record.created, record.msecs = epoch, 0\n"
    "loggers = [logging.root] + [l for l in logging.root.manager.loggerDict.values()\n"
    "                            if isinstance(l, logging.Logger)]\n"
    "stamps = {}\n"
    "for logger in loggers:\n"
    "    for h in logger.handlers:\n"
    "        if isinstance(h, logging.NullHandler):\n"
    "            continue\n"
    "        f = getattr(h, 'baseFilename', None)\n"
    "        name = os.path.basename(f) if f else type(h).__name__\n"
    "        stamps[name] = (h.formatter or logging.Formatter()).formatTime(record)\n"
    "sys.stdout.write(json.dumps({'offset': time.localtime(epoch).tm_gmtoff,\n"
    "                             'stamps': stamps}))\n"
)


# Every character Python's str.splitlines() treats as a line boundary, which is
# more than a log reader splitting on newline alone would. Each is put in a
# message and the result, as each file handler formats it, is read back.
LINE_BREAKS = '\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029'

LINE_BREAK_SNIPPET = (
    "import json\n"
    "import logging\n"
    "import os\n"
    "import sys\n"
    "import django\n"
    "django.setup()\n"
    "message = 'before' + os.environ['PROBE_BREAKS'] + 'after'\n"
    "record = logging.LogRecord('probe', logging.ERROR, 'probe', 1, message, None, None)\n"
    "out = {}\n"
    "for logger in [logging.root, logging.getLogger('auth')]:\n"
    "    for h in logger.handlers:\n"
    "        f = getattr(h, 'baseFilename', None)\n"
    "        if f:\n"
    "            out[os.path.basename(f)] = h.format(record)\n"
    "sys.stdout.write(json.dumps(out))\n"
)


class AuthLogLineTests(SimpleTestCase):
    """Every record in auth.log is one line.

    fail2ban reads auth.log a line at a time, and several of its messages carry
    what a client typed -- a username, an address, a confirmation key. A line
    break in one of them would begin a line of the client's choosing: measured
    2026-09-30, a username holding a newline and a dated failure line put that
    line in auth.log, and fail2ban's filter matched it.

    sg101.log is left alone: its tracebacks are meant to span lines.
    """

    def formatted(self, module):
        code, out, err = _run({'DJANGO_SETTINGS_MODULE': module,
                               'SECRET_KEY': 'x',
                               'DB_ENGINE': 'postgresql',
                               'PROBE_BREAKS': LINE_BREAKS},
                              snippet=LINE_BREAK_SNIPPET)
        self.assertEqual(code, 0, msg=err)
        return json.loads(out)

    def test_auth_log_escapes_every_line_break(self):
        for module in DEPLOYMENT_SETTINGS:
            with self.subTest(module=module):
                line = self.formatted(module)['auth.log']
                self.assertEqual(line.splitlines(), [line])
                self.assertIn('before\\n\\r', line)

    def test_the_site_log_keeps_its_line_breaks(self):
        for module in DEPLOYMENT_SETTINGS:
            with self.subTest(module=module):
                self.assertIn(LINE_BREAKS, self.formatted(module)['sg101.log'])


class LogTimestampTests(SimpleTestCase):
    """Every log line's time is UTC, in both deployments.

    Django sets the process's local time to TIME_ZONE, America/Chicago, and the
    format carries no offset. The production host runs in UTC, and fail2ban on
    it reads auth.log's times as its own; given Chicago times it can only guess,
    warning on every line.
    """

    # 2026-09-29 22:30:00 UTC, 17:30 in Chicago.
    EPOCH = 1790721000
    UTC = '2026-09-29 22:30:00,000'

    def test_every_handler_writes_utc(self):
        for module in DEPLOYMENT_SETTINGS:
            with self.subTest(module=module):
                code, out, err = _run({'DJANGO_SETTINGS_MODULE': module,
                                       'SECRET_KEY': 'x',
                                       'DB_ENGINE': 'postgresql',
                                       'PROBE_EPOCH': str(self.EPOCH)},
                                      snippet=TIMESTAMP_SNIPPET)
                self.assertEqual(code, 0, msg=err)
                result = json.loads(out)
                self.assertNotEqual(result['offset'], 0,
                                    'the process is in UTC already; this proves nothing')
                self.assertIn('auth.log', result['stamps'])
                for handler, stamp in sorted(result['stamps'].items()):
                    with self.subTest(handler=handler):
                        self.assertEqual(stamp, self.UTC)


class DeployedLoggingTests(SimpleTestCase):
    """What the two deployments' LOGGING may and may not disagree about.

    Both dicts come from logging_config.for_target(). That is the point of the
    helper -- they ran to ~145 near-identical lines each, and adding a logger
    meant editing both by hand.

    Each module is loaded in a subprocess and its *own* LOGGING is read, for the
    reason the search-logging case above gives: reading the module's value is
    what makes a deployment module that quietly stopped using the shared helper
    fail here, rather than pass on the helper's own output.
    """

    def deployed_logging(self, module):
        code, out, err = _run({'DJANGO_SETTINGS_MODULE': module,
                               'SECRET_KEY': 'x'},
                              snippet=DEPLOYED_LOGGING_SNIPPET)
        self.assertEqual(code, 0, msg=err)
        return json.loads(out)

    def differences(self):
        """Every leaf key where the two deployed dicts disagree."""
        def walk(a, b, path=''):
            found = set()
            if isinstance(a, dict) and isinstance(b, dict):
                for key in set(a) | set(b):
                    here = '{}.{}'.format(path, key) if path else key
                    if key not in a or key not in b:
                        found.add(here)
                    else:
                        found |= walk(a[key], b[key], here)
            elif a != b:
                found.add(path)
            return found

        return walk(self.deployed_logging('sg101.settings.dev'),
                    self.deployed_logging('sg101.settings.production'))

    def test_the_deployments_differ_only_where_intended(self):
        """A new logger added to one module and not the other lands here."""
        self.assertEqual(self.differences(), EXPECTED_LOGGING_DIFFERENCES)

    def test_production_never_rotates_from_inside_the_application(self):
        """The race this fixes: many processes, one file, each rotating alone.

        jaguar served the site from a single mod_wsgi daemon, so a handler that
        renames the file it writes was safe. Production now runs gunicorn's
        workers plus the Celery worker and beat over one mounted directory, and
        a rename by one of them leaves the rest writing a file that no longer
        has that name.
        """
        production = self.deployed_logging('sg101.settings.production')
        for name in FILE_HANDLERS:
            with self.subTest(handler=name):
                handler = production['handlers'][name]
                self.assertEqual(handler['class'], WATCHED)
                # WatchedFileHandler's constructor takes neither; dictConfig
                # passes leftover keys through as keyword arguments.
                self.assertNotIn('maxBytes', handler)
                self.assertNotIn('backupCount', handler)

    def test_development_still_rotates_for_itself(self):
        """Development has no host logrotate to hand rotation to."""
        dev = self.deployed_logging('sg101.settings.dev')
        for name in FILE_HANDLERS:
            with self.subTest(handler=name):
                handler = dev['handlers'][name]
                self.assertEqual(handler['class'], ROTATING)
                self.assertIn('maxBytes', handler)
                self.assertIn('backupCount', handler)

    def test_the_third_party_trees_are_configured_and_so_survive(self):
        """Otherwise disable_existing_loggers silences them, by import order.

        dictConfig disables every existing logger it was not told about, but
        resets rather than disables the descendants of one it was. Naming the
        parent therefore keeps a whole tree alive.

        Both were found the same way and both had the same shape. celery:
        celery.app.trace already existed when LOGGING was applied and was
        disabled -- taking a task's `succeeded` line with it -- while
        celery.worker.strategy had not been imported and survived, which is why
        a task logged `received` and nothing after. gunicorn: gunicorn.access
        and gunicorn.error are built before a worker loads the Django app, so
        both were disabled, and "Error handling request" had nowhere to go.
        """
        for module in DEPLOYMENT_SETTINGS:
            for tree in ('celery', 'gunicorn'):
                with self.subTest(settings=module, logger=tree):
                    self.assertIn(tree, self.deployed_logging(module)['loggers'])

    def test_both_deployments_log_to_the_container_as_well_as_to_files(self):
        """`docker compose logs worker` is how a running service is read.

        Both, not just production: with Celery's root hijack off, root's
        handlers are the only thing putting a worker's records anywhere, and a
        development stack whose containers went quiet would be worse than the
        problem being fixed.
        """
        for module in DEPLOYMENT_SETTINGS:
            with self.subTest(settings=module):
                root = self.deployed_logging(module)['root']['handlers']
                self.assertIn('console', root)
                self.assertIn('file', root)

    def test_every_logger_reaches_the_file_it_is_meant_for(self):
        """The routing, read off the logger objects the code actually uses.

        This is the check that was missing. `search/tasks.py` spent its whole
        life logging into the worker's log instead of search.log, because
        celery's get_task_logger() reparents what it returns onto celery.task;
        nothing failed, because nothing looked. Every assertion here is about a
        destination, not a name -- a renamed or reparented logger changes where
        records go while the name stays plausible.
        """
        env = {'DJANGO_SETTINGS_MODULE': 'sg101.settings.production',
               'SECRET_KEY': 'x',
               'DB_ENGINE': 'postgresql',
               'ROUTING_MODULES': json.dumps(sorted(EXPECTED_ROUTING))}
        code, out, err = _run(env, snippet=LOGGER_ROUTING_SNIPPET)
        self.assertEqual(code, 0, msg=err)
        actual = json.loads(out)

        for path in sorted(EXPECTED_ROUTING):
            with self.subTest(logger=path):
                self.assertEqual(actual[path], sorted(EXPECTED_ROUTING[path]))

    def test_production_is_the_quieter_of_the_two(self):
        """The direction of the level differences, which the set above cannot say."""
        dev = self.deployed_logging('sg101.settings.dev')
        production = self.deployed_logging('sg101.settings.production')
        for app_log in ('auth', 'search', 'email', 'turnstile'):
            with self.subTest(handler=app_log):
                self.assertEqual(dev['handlers'][app_log]['level'], 'DEBUG')
                self.assertEqual(production['handlers'][app_log]['level'], 'INFO')
        self.assertEqual(dev['root']['level'], 'DEBUG')
        self.assertEqual(production['root']['level'], 'INFO')

    def test_only_production_mails_request_errors(self):
        self.assertNotIn('django.request',
                         self.deployed_logging('sg101.settings.dev')['loggers'])
        self.assertEqual(
            self.deployed_logging('sg101.settings.production')
                ['loggers']['django.request']['handlers'],
            ['mail_admins'])

    def test_an_unknown_target_fails_loudly(self):
        from sg101.settings import logging_config
        with self.assertRaises(ImproperlyConfigured):
            logging_config.for_target('staging', log_dir='/tmp')


DEPLOYED_BACKENDS_SNIPPET = (
    "import json\n"
    "import sys\n"
    "from django.conf import settings\n"
    "sys.stdout.write(json.dumps({\n"
    "    'engine': settings.DATABASES['default']['ENGINE'],\n"
    "    'options': settings.DATABASES['default'].get('OPTIONS', {}),\n"
    "    'cache': settings.CACHES['default'].get('LOCATION', ''),\n"
    "    'has_socket_setting': hasattr(settings, 'REDIS_UNIX_SOCKET'),\n"
    "    'broker': settings.CELERY_BROKER_URL,\n"
    "}))\n"
)


REDIS_SNIPPET = (
    "import json\n"
    "import sys\n"
    "from django.conf import settings\n"
    "sys.stdout.write(json.dumps({\n"
    "    'has_socket_setting': hasattr(settings, 'REDIS_UNIX_SOCKET'),\n"
    "    'broker': settings.CELERY_BROKER_URL,\n"
    "}))\n"
)

# Every module in the package, not only the two that deploy: base is where the
# socket default lived and test carried its own copy. Neither names a database,
# so neither can be read with DEPLOYED_BACKENDS_SNIPPET.
ALL_SETTINGS = ['sg101.settings.base', 'sg101.settings.test',
                'sg101.settings.docker_test'] + DEPLOYMENT_SETTINGS


class DeployedBackendsTests(SimpleTestCase):
    """Which database and cache the deployed modules actually name.

    Neither is exercised by the suite, which runs under `test` against its own
    database and a locmem cache, so the only way to cover "production connects
    to the things that exist" is to read what the module configures.

    Both modules went five Django versions naming MySQL over a unix socket on a
    host that no longer runs either, which nothing noticed because nothing
    loaded them.
    """

    def deployed_backends(self, module, **env):
        code, out, err = _run(dict({'DJANGO_SETTINGS_MODULE': module,
                                    'SECRET_KEY': 'x'}, **env),
                              snippet=DEPLOYED_BACKENDS_SNIPPET)
        self.assertEqual(code, 0, msg=err)
        return json.loads(out)

    def test_both_deployments_read_the_engine_from_the_environment(self):
        for name in DEPLOYMENT_SETTINGS:
            with self.subTest(settings=name):
                backends = self.deployed_backends(name, DB_ENGINE='postgresql')
                self.assertEqual(backends['engine'],
                                 'django.db.backends.postgresql')

    def test_both_deployments_default_to_postgresql(self):
        """With DB_ENGINE unset, not just set to the right thing.

        Compose sets DB_ENGINE for every container, which hid that dev's
        default was MySQL long after nothing could reach a MySQL server.
        """
        for name in DEPLOYMENT_SETTINGS:
            with self.subTest(settings=name):
                backends = self.deployed_backends(name, DB_ENGINE=None)
                self.assertEqual(backends['engine'],
                                 'django.db.backends.postgresql')

    def test_mysql_is_not_an_engine(self):
        """Asking for it fails at settings load, not at the first query."""
        from sg101.settings import databases
        with self.assertRaises(ImproperlyConfigured):
            databases.for_engine('mysql')

    def test_no_deployment_hardcodes_a_unix_socket(self):
        """A socket does not cross a container boundary, so naming one is a bug.

        The engine's own OPTIONS are checked rather than the whole dict: this is
        where `unix_socket` lived, and where a copy of the old configuration
        would land again. The cache is checked in the same case because it grew
        the same defect from the same cause; only production names one, since
        dev inherits base's locmem cache and a locmem cache has no LOCATION.
        """
        for name in DEPLOYMENT_SETTINGS:
            with self.subTest(settings=name):
                backends = self.deployed_backends(name, DB_ENGINE='postgresql')
                self.assertNotIn('unix_socket', backends['options'])
                self.assertFalse(backends['cache'].startswith('unix://'),
                                 msg=backends['cache'])

    def test_no_deployment_reaches_redis_through_a_socket(self):
        """Redis is a separate service, and a socket does not cross a container.

        base.py used to default REDIS_UNIX_SOCKET to jaguar's path and point the
        broker URL at it, so every container module had to switch it back off by
        hand -- the dead architecture was the default and the live ones were the
        exceptions. The setting is gone rather than inverted: with nothing able
        to supply a socket, the branch that consumed it was unreachable.

        Asserted as absence, not falsity, because a falsy value is what the old
        explicit nulls looked like.
        """
        for name in DEPLOYMENT_SETTINGS:
            with self.subTest(settings=name):
                backends = self.deployed_backends(name, DB_ENGINE='postgresql')
                self.assertFalse(backends['has_socket_setting'],
                                 msg='REDIS_UNIX_SOCKET is back')
                self.assertNotIn('socket', backends['broker'])

    def test_every_settings_module_reaches_redis_over_tcp(self):
        """Including base and test, which no deployment loads on its own.

        base.py is where the socket default lived, and settings/test.py carried
        its own copy for a bare-metal run that no longer exists. Neither is in
        DEPLOYMENT_SETTINGS, so the inversion would have gone uncovered exactly
        where it was made.
        """
        for name in ALL_SETTINGS:
            with self.subTest(settings=name):
                code, out, err = _run({'DJANGO_SETTINGS_MODULE': name,
                                       'SECRET_KEY': 'x'},
                                      snippet=REDIS_SNIPPET)
                self.assertEqual(code, 0, msg=err)
                config = json.loads(out)
                self.assertFalse(config['has_socket_setting'],
                                 msg='REDIS_UNIX_SOCKET is back')
                self.assertTrue(config['broker'].startswith('redis://'),
                                msg=config['broker'])

    def test_production_broker_is_its_own_redis_database(self):
        """db 0 is kept state and db 2 the cache; the broker is db 1."""
        backends = self.deployed_backends('sg101.settings.production',
                                          DB_ENGINE='postgresql',
                                          REDIS_HOST='redis')
        self.assertEqual(backends['broker'], 'redis://redis:6379/1')


DEPLOYED_STATIC_SNIPPET = (
    "import json\n"
    "import sys\n"
    "from django.conf import settings\n"
    "sys.stdout.write(json.dumps({\n"
    "    'middleware': list(settings.MIDDLEWARE),\n"
    "    'static_root': settings.STATIC_ROOT,\n"
    "    'proxy_ssl_header': settings.SECURE_PROXY_SSL_HEADER,\n"
    "    'ssl_redirect': settings.SECURE_SSL_REDIRECT,\n"
    "    'hsts_seconds': settings.SECURE_HSTS_SECONDS,\n"
    "    'hsts_subdomains': settings.SECURE_HSTS_INCLUDE_SUBDOMAINS,\n"
    "    'hsts_preload': settings.SECURE_HSTS_PRELOAD,\n"
    "    'staticfiles_backend': settings.STORAGES['staticfiles']['BACKEND'],\n"
    "}))\n"
)

SECURITY_MIDDLEWARE = 'django.middleware.security.SecurityMiddleware'
WHITENOISE_MIDDLEWARE = 'whitenoise.middleware.WhiteNoiseMiddleware'
REAL_CLIENT_IP_MIDDLEWARE = 'core.middleware.RealClientIP'


class ProductionStaticAndSecurityTests(SimpleTestCase):
    """How production serves static files, and what it tells the browser.

    None of this is exercised by the suite: it runs under `test`, which serves
    no static files and sets no security headers. Read out of the production
    module in a subprocess, like the rest of this file.
    """

    def production_settings(self):
        code, out, err = _run({'DJANGO_SETTINGS_MODULE': 'sg101.settings.production',
                               'SECRET_KEY': 'x'},
                              snippet=DEPLOYED_STATIC_SNIPPET)
        self.assertEqual(code, 0, msg=err)
        return json.loads(out)

    def test_whitenoise_sits_directly_after_the_security_middleware(self):
        """Order is the point: SecurityMiddleware's headers must still reach
        the responses WhiteNoise serves, and WhiteNoise must come before
        anything that would otherwise handle a static URL."""
        middleware = self.production_settings()['middleware']
        self.assertEqual(middleware[1], SECURITY_MIDDLEWARE)
        self.assertEqual(middleware[2], WHITENOISE_MIDDLEWARE)

    def test_the_client_address_is_corrected_before_anything_reads_it(self):
        """REMOTE_ADDR is the proxy until this runs, and six applications
        record what it says. First, so that no middleware or view added later
        can read the address before it is the client's."""
        middleware = self.production_settings()['middleware']
        self.assertEqual(middleware[0], REAL_CLIENT_IP_MIDDLEWARE)

    def test_static_root_is_not_the_test_directory(self):
        """base.py's value is a /tmp path meant for the suite; shipping it
        would put collectstatic's output somewhere the system may clear."""
        static_root = self.production_settings()['static_root']
        self.assertFalse(static_root.startswith('/tmp'), msg=static_root)
        self.assertTrue(static_root.endswith('static_root'), msg=static_root)

    def test_the_scheme_is_taken_from_the_proxy(self):
        """TLS is terminated ahead of the application, so without this every
        request looks insecure to Django."""
        self.assertEqual(self.production_settings()['proxy_ssl_header'],
                         ['HTTP_X_FORWARDED_PROTO', 'https'])

    def test_https_is_enforced(self):
        """Plain HTTP is redirected, and browsers are told to remember that.

        The redirect is only safe because the proxy sets X-Forwarded-Proto on
        every request it forwards; without it Django sees every request as
        insecure and redirects it to itself.

        HSTS is the week the old host sent, set here rather than in the proxy
        so there is one header with one value. It stays off subdomains and out
        of the preload list: browsers cache both for the full duration, and
        other hosts under this domain are not this application's to promise.
        """
        settings_read = self.production_settings()
        self.assertTrue(settings_read['ssl_redirect'])
        self.assertEqual(settings_read['hsts_seconds'], 604800)
        self.assertFalse(settings_read['hsts_subdomains'])
        self.assertFalse(settings_read['hsts_preload'])

    def test_static_files_are_served_from_a_manifest(self):
        """The hashed names are what let WhiteNoise mark assets immutable.

        core's subclass rather than Django's own, so that JavaScript modules
        import each other by hashed name too (core/tests/test_storage.py).
        """
        self.assertEqual(
            self.production_settings()['staticfiles_backend'],
            'core.storage.ManifestStaticFilesStorage')


POTD_STORAGE_SNIPPET = (
    "import json\n"
    "import sys\n"
    "from django.conf import settings\n"
    "sys.stdout.write(json.dumps([settings.STORAGES['potd'],\n"
    "                             settings.POTD_S3_STORAGE]))\n"
)

# What a deployment that has moved to the bucket does as it starts.
POTD_ON_S3_SNIPPET = (
    "import django\n"
    "from django.conf import settings\n"
    "settings.STORAGES = {**settings.STORAGES,\n"
    "                     'potd': settings.POTD_S3_STORAGE}\n"
    "django.setup()\n"
)


class PotdStorageSettingsTests(SimpleTestCase):
    """Where the photo of the day's images are kept."""
    ENV = {
        'SECRET_KEY': 'x',
        'POTD_BUCKET': 'a-bucket',
        'POTD_BASE_URL': 'https://a-bucket.example.com/',
        'POTD_REGION': 'eu-west-9',
        'POTD_ACCESS_KEY': 'potd-access',
        'POTD_SECRET_KEY': 'potd-secret',
        'POTD_USE_S3': None,
    }

    def current_storage(self, module, use_s3):
        code, out, err = _run(
            {**self.ENV, 'DJANGO_SETTINGS_MODULE': module,
             'POTD_USE_S3': use_s3}, snippet=POTD_STORAGE_SNIPPET)
        self.assertEqual(code, 0, msg=err)
        return json.loads(out)

    def test_the_switch_moves_production_to_the_bucket(self):
        current, s3 = self.current_storage('sg101.settings.production', 'True')
        self.assertEqual(current, s3)
        self.assertEqual(current['BACKEND'], 'core.storage.S3Storage')

    def test_the_switch_can_be_off_by_name(self):
        current, _ = self.current_storage('sg101.settings.production', 'False')
        self.assertEqual(current['BACKEND'],
                         'django.core.files.storage.FileSystemStorage')

    def test_development_ignores_the_switch(self):
        current, _ = self.current_storage('sg101.settings.dev', 'True')
        self.assertEqual(current['BACKEND'],
                         'django.core.files.storage.FileSystemStorage')

    def test_production_will_not_start_switched_to_an_unnamed_bucket(self):
        code, _, err = _run(
            {**self.ENV, 'DJANGO_SETTINGS_MODULE': 'sg101.settings.production',
             'POTD_USE_S3': 'True', 'POTD_BUCKET': None},
            snippet="import django; django.setup()")
        self.assertNotEqual(code, 0)
        self.assertIn('S3Storage needs a bucket_name', err)

    def test_the_deployments_use_local_disk_and_know_the_bucket(self):
        """Development especially: its database can be a copy of production's,
        with the same keys, so a bucket in .env must not be written to."""
        for module in DEPLOYMENT_SETTINGS:
            with self.subTest(module=module):
                code, out, err = _run(
                    {**self.ENV, 'DJANGO_SETTINGS_MODULE': module},
                    snippet=POTD_STORAGE_SNIPPET)
                self.assertEqual(code, 0, msg=err)
                current, s3 = json.loads(out)
                self.assertEqual(current, {
                    'BACKEND': 'django.core.files.storage.FileSystemStorage'})
                self.assertEqual(s3, {
                    'BACKEND': 'core.storage.S3Storage',
                    'OPTIONS': {
                        'bucket_name': 'a-bucket',
                        'base_url': 'https://a-bucket.example.com/',
                        'region_name': 'eu-west-9',
                        'access_key': 'potd-access',
                        'secret_key': 'potd-secret',
                    }})

    def test_the_site_will_not_start_on_a_half_configured_bucket(self):
        code, _, err = _run(self.ENV, snippet=POTD_ON_S3_SNIPPET)
        self.assertEqual(code, 0, msg=err)

        # The user photos' key is no stand-in: it can't reach this bucket.
        for name, option in (('POTD_BUCKET', 'bucket_name'),
                             ('POTD_BASE_URL', 'base_url'),
                             ('POTD_ACCESS_KEY', 'access_key')):
            with self.subTest(name=name):
                code, _, err = _run({**self.ENV, 'AWS_ACCESS_KEY': 'other',
                                     name: None}, snippet=POTD_ON_S3_SNIPPET)
                self.assertNotEqual(code, 0)
                self.assertIn('ImproperlyConfigured', err)
                self.assertIn(option, err)
