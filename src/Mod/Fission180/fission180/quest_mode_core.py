# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pure logic of Fission's Quest mode (fission180/quest_mode.py; the Quest-native plan's
W5, docs/fission180/quest-native/qt-on-quest.md section 11 rows 5, 6 and 8): when Fission runs ON
a Meta Quest (Android), VR is the only screen. Unit tested in
Fission180Tests/unit/test_quest_mode_core.py; nothing here imports FreeCAD or Qt.

- mode(): is this the Quest? Python 3.11 on Android says sys.platform "linux", so the sign is
  sys.getandroidapilevel (it exists only in a CPython built for Android). Tests on a PC switch
  Quest mode on with FISSION180_TEST_QUEST_MODE: "1" (the real VR module, e.g. with Monado's
  pretend headset) or "fake" (the pretend headset of Fission180Tests/gui/fake_xr.py).
- What Quest mode changes at start (each one only on the Quest): the start-up code of FreeCAD's
  BIM and Draft workbenches (and of Tux, which loads BIM's icons) is not run (two icon files of
  38 and 26 MB of Python that cost about 200 MiB: docs/fission180/quest-native/efficiency/
  startup.md E1-01, E1-05), numpy's OpenBLAS starts one thread instead of one per core (E1-07).
- Restarts: VR is started again when it ends while Fission is not quitting, sooner after a short
  run, later after repeated failures (a clock the caller gives: tests drive it).
- Freezes: when Python's long-lived objects are set aside from the garbage collector (gc.freeze),
  so a full collection no longer walks them all (a stall of several VR frames): once the start
  has settled and after a design opened; looked at again after one closed.
- exit_refused(why): what Fission says when a person's way out of VR is refused (there is no
  desktop to go back to; ≡ > Quit Fission 180, QUIT_LABEL, ends Fission).
- Leaving Fission without losing work: save_on_state (Fission left the front: write the recovery
  copies and the settings now), quit_plan (ASK the save questions, or KEEP the copies and close
  the designs unasked when nobody can answer), copies_words; the files a person can pull from the
  headset: results_dir, android_results_dir, progress_line.
- run_steps: the start-up steps of Quest mode, each one on its own (a step that raises is told
  and the others still run; a step that needs an earlier one is skipped when that one did not
  happen: no window goes off the screen unless VR's start is scheduled).
- window_size(): the size of Fission's window, which nobody sees: its flat pages (Home, a drawing, a
  circuit) are screens in the room, whose text is this size only when the page is not larger.
- Parts of the window VR never shows (efficiency/qt-ui.md E8-06): their names (UNSEEN_PARTS)
  and view_frame, the frame a 3D view sits in; Quest mode switches their updates off.
- One OpenGL context (gl-audit.md risk 2, qt-on-quest.md 5; fission180/quest_gl.py): CoinWatch
  tells when Coin draws a design in an OpenGL context that is not VR's; no_pictures says what is
  not made on the Quest and why; GL_SITES lists every place in Fission's Python that makes an
  OpenGL context or draws Coin off screen, with what Quest mode does there (a unit test finds
  them all in the source: a new one must be listed); AfterImport runs a function on a module
  as soon as it is imported (the guards wrap modules only when something loads them).
- Dialogs that switch WA_DontShowOnScreen themselves (Qt's message box, error message, colour and
  font dialogs: SELF_SWITCHING): not modal to Qt while they are up (a closed one stayed on Qt's
  list of modal windows and, once deleted, crashed Fission); Boxes keeps their modality to give
  back and says which one VR treats as modal.
"""

import sys
from .i18n import tr

TEST_ENV = "FISSION180_TEST_QUEST_MODE"
ON_WORDS = ("1", "true", "yes", "on", "real")
FAKE_WORDS = ("fake", "pretend")

ANDROID = "android"  # Fission runs on the Quest
TEST = "test"  # a PC test run with the real VR module (Monado's pretend headset)
TEST_FAKE = "test-fake"  # a PC test run with the pretend headset in Python (fake_xr)

# FreeCAD modules whose start-up code (InitGui.py) is not run on the Quest. Their importers
# (Draft's DXF / SVG, used by Fission's Insert and drawing export) still load when used: only
# the workbench registration and the icon modules go (startup.md E1-01 and E1-05: 0 missing
# commands). Tux too: its InitGui.py imports BIM's 38 MB icon module (Arch_rc) to detect an old
# BIM add-on, and its navigation indicator and toolbar keeper are for the desktop's status bar
# and toolbars, which nobody sees on the Quest.
SKIPPED_GUI_ADDONS = ("BIM", "Draft", "Tux")

# Environment variables set on the Quest before the libraries that read them start, unless the
# launcher already set them (startup.md E1-07: Fission's numpy work is small vectors).
ENV_DEFAULTS = (("OPENBLAS_NUM_THREADS", "1"),)

# VR started again after it ended: wait these many seconds after the 1st, 2nd... failure in a
# row (the last one repeats); a start that ran RESET_AFTER_S or longer clears the count.
RETRY_DELAYS_S = (0.0, 1.0, 2.0, 4.0, 8.0, 15.0, 30.0)
RESET_AFTER_S = 60.0


def android_api_level(system=None):
    """The Android API level this Python runs on, or None (not Android). system: the sys module
    (tests pass a stand-in)."""
    system = sys if system is None else system
    getter = getattr(system, "getandroidapilevel", None)
    if getter is None:
        return None
    try:
        return int(getter())
    except Exception:
        return 0


def mode(environ=None, system=None):
    """ANDROID, TEST, TEST_FAKE or None (a PC: nothing changes). environ: os.environ (tests pass
    a dict)."""
    if android_api_level(system) is not None:
        return ANDROID
    if environ is None:
        import os

        environ = os.environ
    value = str(environ.get(TEST_ENV, "") or "").strip().lower()
    if value in ON_WORDS:
        return TEST
    if value in FAKE_WORDS:
        return TEST_FAKE
    return None


def describe(which, system=None):
    """The start-up line's words for a mode."""
    if which == ANDROID:
        level = android_api_level(system)
        return "the Quest (Android API %s)" % (level if level else "?")  # no-tr
    if which == TEST:
        return "a test on a PC (%s=1: the real VR module)" % TEST_ENV  # no-tr
    if which == TEST_FAKE:
        return "a test on a PC (%s=fake: the pretend headset)" % TEST_ENV  # no-tr
    return "off"


def disabled_addons(current, add=SKIPPED_GUI_ADDONS):
    """FreeCAD's DisabledAddons configuration value (names separated by ";", what
    --disable-addon gives) with the names in `add` too, each once, in order, no empty names."""
    names = []
    for name in str(current or "").split(";") + list(add):
        name = name.strip()
        if name and name not in names:
            names.append(name)
    return ";".join(names)


def env_to_set(environ, defaults=ENV_DEFAULTS):
    """[(name, value)] of the defaults the environment does not have yet."""
    return [(name, value) for name, value in defaults if not str(environ.get(name, "") or "").strip()]


def cache_chars(cache):
    """Characters of source held in Python's linecache (its dict: file name -> (size, mtime,
    lines, full name); lazy entries are 1-tuples and hold no lines)."""
    total = 0
    for entry in dict(cache).values():
        try:
            lines = entry[2] if len(entry) >= 3 else ()
            total += sum(len(line) for line in lines)
        except Exception:
            continue
    return total


class Restarts:
    """When to try starting VR again (the caller's clock: seconds, e.g. time.monotonic()).

    failed(now, message): a start failed; True when the message is new (worth a log line: the
    same failure again is not logged again). started(now): it started. ended(now): it ran and
    ended (the headset left; not a quit). due(now): a start may be tried now. delay(): seconds
    to wait after the failures so far."""

    def __init__(self, delays=RETRY_DELAYS_S, reset_after=RESET_AFTER_S):
        self.delays = tuple(float(d) for d in delays) or (0.0,)
        self.reset_after = float(reset_after)
        self.failures = 0  # in a row
        self.next_at = 0.0  # a start may be tried from then on
        self.started_at = None  # when the running session started (None: VR is off)
        self.messages = set()  # the failures already told
        self.starts = 0
        self.ends = 0

    def delay(self):
        index = min(max(self.failures - 1, 0), len(self.delays) - 1)
        return self.delays[index] if self.failures else 0.0

    def due(self, now):
        return self.started_at is None and float(now) >= self.next_at

    def failed(self, now, message=""):
        self.failures += 1
        self.started_at = None
        self.next_at = float(now) + self.delay()
        key = str(message or "")
        if key in self.messages:
            return False
        self.messages.add(key)
        return True

    def started(self, now):
        self.starts += 1
        self.started_at = float(now)

    def ended(self, now):
        """The session that ran ended without Fission quitting: a long run starts the count
        afresh (the next try is at once), a short one counts as a failure (no fast loop)."""
        self.ends += 1
        ran = float(now) - self.started_at if self.started_at is not None else 0.0
        self.started_at = None
        if ran >= self.reset_after:
            self.failures = 0
            self.messages.clear()
            self.next_at = float(now)
            return
        self.failures += 1
        self.next_at = float(now) + self.delay()


# -- Python's garbage collector: the long-lived objects set aside ---------------------------------
FREEZE = "freeze"  # gc.collect(), then gc.freeze(): what is new since the last time set aside
REFREEZE = "refreeze"  # gc.unfreeze() first: a design closed, its objects are looked at once more


class Freezes:
    """When Quest mode sets Python's long-lived objects aside from the garbage collector
    (gc.freeze: a full collection walked all ~165,000 of them, 35-60 ms here, efficiency/
    startup.md; on the Quest several VR frames). First once Fission's start has settled
    (settled(names)), then again after a design opened: look(names, busy), once a second,
    answers FREEZE when the designs open have changed and stayed the same for a whole look
    (the design is read and shown) and nothing is being opened or recomputed (busy);
    REFREEZE when one of them was closed since (its objects, set aside, must be looked at again
    or what only the collector frees would be kept for good); None otherwise. names: the
    names of the designs open now."""

    def __init__(self):
        self.frozen = None  # the designs open at the last freeze (None: not yet: the start)
        self.seen = None  # the designs open at the last look
        self.count = 0  # freezes done

    def settled(self, names):
        """The start has settled: freeze now (the caller does it). FREEZE."""
        self.frozen = self.seen = frozenset(names)
        self.count += 1
        return FREEZE

    def look(self, names, busy=False):
        if self.frozen is None or busy:
            return None
        names = frozenset(names)
        if names != self.seen:
            self.seen = names  # (changed: wait one look for it to stay so)
            return None
        if names == self.frozen:
            return None
        closed = bool(self.frozen - names)
        self.frozen = names
        self.count += 1
        return REFREEZE if closed else FREEZE


# A person's ways out of VR, which Quest mode refuses: VR is the only screen there. (The ≡ menu's
# Close VR is not refused: on the Quest it is QUIT_LABEL, and it quits Fission.)
EXITS = {
    "toggle": tr("the VR command or View's VR button"),
    "escape": tr("Esc in the View workspace"),
}
QUIT_LABEL = tr("Quit Fission 180")  # the ≡ menu's Close VR on the Quest (vr_menus_core.QUIT_LABEL)


def exit_refused(why):
    """The report line when a way out of VR is refused on the Quest."""
    what = EXITS.get(why, str(why))
    return (tr("Quest: {what} does not end VR here (VR is the only screen on the Quest; "
            "≡ > {command} ends Fission)", what=what, command=QUIT_LABEL))


# -- leaving Fission without losing work: a pause, a system kill, Quit ----------------------------
# On the Quest Fission can be paused (the headset taken off, Meta's menu) and then ended by the
# system with no warning (memory, another VR app, Quit from Meta's menu), and Qt stops its timers
# while paused, so the recovery copies' 5-minute timer does not run then. So Quest mode writes the
# recovery copies and FreeCAD's settings as soon as Fission leaves the front, and when Fission is
# ended while nobody can answer a question (the Quest asked it to quit, or VR is not running) it
# keeps every changed design's recovery copy for the next start (Home offers it, as after a
# crash) and closes the designs without asking.
APP_ACTIVE = 4  # Qt.ApplicationActive: Fission is in front (Android: the activity is resumed)
APP_STATES = {0: "suspended", 1: "hidden", 2: "inactive", 4: "active"}  # Qt.ApplicationState
ASK = "ask"  # quit_plan: FreeCAD's and Fission's save questions, as VR panels
KEEP = "keep"  # quit_plan: recovery copies kept for the next start, the designs closed unasked


def app_state_value(state):
    """Qt's application state as a number (PySide gives an enum, tests pass numbers); None when
    it is not one."""
    value = getattr(state, "value", state)
    try:
        return int(value)
    except Exception:
        return None


def app_state_name(state):
    """'active', 'inactive', 'hidden', 'suspended' (or the number), for the log."""
    value = app_state_value(state)
    return APP_STATES.get(value, "state %s" % (value if value is not None else state))  # no-tr


def save_on_state(before, after):
    """True when the application state changed to one that is not Active (paused, hidden,
    suspended: the Quest may end Fission from now on with no warning, and Qt's timers stop):
    the moment to write the recovery copies and FreeCAD's settings. before / after: Qt's states
    (before None: not known yet)."""
    now = app_state_value(after)
    if now is None or now == APP_ACTIVE:
        return False
    return app_state_value(before) != now


def quit_plan(exit_asked, vr_running, app_state):
    """How Fission ends when the application is asked to quit on the Quest. ASK: FreeCAD's and
    Fission's save questions (VR runs and Fission is in front: they are VR panels the person can
    answer). KEEP: nobody can answer (the Quest asked Fission to quit: OpenXR's EXITING; VR is
    not running; Fission is not in front, e.g. Android ending a paused Fission): every changed
    design's recovery copy is written and kept, the designs close without a question.
    app_state: Qt's state, None when not known (then only the other two count)."""
    if exit_asked or not vr_running:
        return KEEP
    state = app_state_value(app_state)
    if state is not None and state != APP_ACTIVE:
        return KEEP
    return ASK


def copies_words(written):
    """recovery.save_all's answer in words (-1: postponed, a command runs; None: not written)."""
    if written is None:
        return "no recovery copy written"  # no-tr
    if written < 0:
        return "the recovery copies postponed (a command is running)"  # no-tr
    if written == 0:
        return "no recovery copy needed (no change since the last one)"  # no-tr
    return "%d recovery cop%s written" % (written, "y" if written == 1 else "ies")  # no-tr


# -- files a person can pull from the headset (adb pull) ------------------------------------------
# On the Quest the app's results folder (F180_RESULTS_DIR: the activity sets it to the app's
# external files folder, /sdcard/Android/data/org.fission180.Fission180/files/..., which `adb pull`
# reaches; FreeCAD's own user folder is private storage, which a release APK keeps from adb) holds
# what helps find out why a first start went wrong: start-progress.txt (each start-up milestone),
# vr-status.txt (VR's last start, problem or end), the crash folder and Report a Problem's file.
RESULTS_ENV = "F180_RESULTS_DIR"
PROGRESS_FILE = "start-progress.txt"
VR_STATUS_FILE = "vr-status.txt"


def results_dir(environ=None):
    """F180_RESULTS_DIR when it is set to an absolute folder, else None. Quest mode writes its
    two files there (Android always sets it; on a PC only a test does)."""
    if environ is None:
        import os

        environ = os.environ
    path = str(environ.get(RESULTS_ENV, "") or "").strip()
    return path if path.startswith("/") else None


def android_results_dir(environ=None, system=None):
    """The results folder on Android only (None on a PC, whatever the environment says): where
    the crash folder and Report a Problem's file go on the Quest."""
    if android_api_level(system) is None:
        return None
    return results_dir(environ)


def progress_line(now, text):
    """One line of start-progress.txt: local time, then what happened."""
    import time

    return "%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)), " ".join(str(text).split()))


# -- start-up steps that never stop each other ----------------------------------------------------
def run_steps(steps, on_error=None):
    """Runs the steps in order: each (name, fn) or (name, fn, needs), needs being the name of an
    earlier step that must have run without raising (else this one is skipped: e.g. no window
    goes off the screen unless VR's start was scheduled). A step that raises is passed to
    on_error(name, exc) (which itself never stops the others) and the next one runs.
    {"done": [names], "failed": [names], "skipped": [names]}."""
    result = {"done": [], "failed": [], "skipped": []}
    for step in steps:
        name, fn = step[0], step[1]
        needs = step[2] if len(step) > 2 else None
        if needs is not None and needs not in result["done"]:
            result["skipped"].append(name)
            continue
        try:
            fn()
        except Exception as exc:
            result["failed"].append(name)
            if on_error is not None:
                try:
                    on_error(name, exc)
                except Exception:
                    pass
            continue
        result["done"].append(name)
    return result


# -- parts of the main window VR never shows ------------------------------------------------------
# VR shows Fission's browser, timeline and task panel (pictures of them: vr_windows) and every
# window of its own (dialogs, menus, drop-down lists); it reads the ribbon only as data (its
# entries, tabs and document tabs: vr_menus) and draws the design itself. These parts of
# FreeCAD's main window it never shows, so on the Quest their updates are off: Qt no longer
# paints them into memory for nobody (efficiency/qt-ui.md E8-06). Their drop-down menus are
# windows of their own and keep painting (Qt never passes "updates off" to a window).
RIBBON_BAR = "Fission180RibbonBar"  # the ribbon's tool bar (shell.py)
NAV_BAR = "Fission180NavBar"  # the navigation bar on the 3D views' area (navbar_ui.py)
RESIZE_GRIP = "Fission180ResizeGrip"  # the window's edges (titlebar_ui.py)
VIEW_FRAME = "QMdiSubWindow"  # what a 3D view sits in inside the main window
UNSEEN_PARTS = ("the ribbon bar", "the status bar", "the navigation bar", "the resize grips")  # no-tr


WINDOW_W, WINDOW_H = 1540, 920  # (a page of 1540 x 880: vr_home_core's normal size, 1.4 x 0.8 m, to the pixel)


def window_size(screen_w, screen_h):
    """(width, height) of Fission's window on a screen of this many (logical) pixels: never larger than
    the screen (Qt keeps menus and drop-downs on it)."""
    return min(WINDOW_W, max(int(screen_w), 1)), min(WINDOW_H, max(int(screen_h), 1))


def view_frame(widget):
    """The frame a 3D view's drawing widget sits in inside the main window: its nearest
    VIEW_FRAME above it (the view, its stack and its viewer are inside), or None when there is
    none before the widget's window (a view in a window of its own, a dialog's widget, FreeCAD's
    hidden one: VR may show a window, so it is left alone). Any object with parentWidget(),
    isWindow() and inherits(name) does (Qt's widgets; tests pass stand-ins)."""
    node = widget.parentWidget() if widget is not None else None
    while node is not None and not node.isWindow():
        if node.inherits(VIEW_FRAME):
            return node
        node = node.parentWidget()
    return None


# -- one OpenGL context: VR's ---------------------------------------------------------------------
class CoinWatch:
    """Coin's pictures of a design (a GL render traversal of its scene), each judged by the
    OpenGL context it ran in: VR's (fine) or any other one (on the Quest that disturbs gl4es'
    single OpenGL state). render(current, vr) -> True the first time a picture is drawn outside
    VR's context (worth one log line), False otherwise. current / vr: anything comparable that
    names a context (its address), None for none (no context current; VR not running)."""

    def __init__(self):
        self.renders = 0
        self.in_vr = 0
        self.outside = 0
        self.told = False
        self.first = None  # (current, vr) of the first picture outside VR's context

    def render(self, current, vr):
        self.renders += 1
        if current is not None and vr is not None and current == vr:
            self.in_vr += 1
            return False
        self.outside += 1
        if self.told:
            return False
        self.told = True
        self.first = (current, vr)
        return True


def coin_outside_vr(current, vr):
    """The one log line when Coin drew a design outside VR's OpenGL context."""
    where = "no OpenGL context current" if current is None else "OpenGL context %s" % current  # no-tr
    vr_words = "VR is not running" if vr is None else "VR's is %s" % vr  # no-tr
    return ("Quest mode: Coin drew a design in an OpenGL context that is not VR's (%s; %s): on the "  # no-tr
            "Quest that disturbs gl4es' single OpenGL state (said once)" % (where, vr_words))


_ONE_CONTEXT = tr("on the Quest only VR may draw the design (one OpenGL context: VR's)")
# What is not made on the Quest, and the words that say so (no word a test reads as an error)
NO_PICTURES = {
    "capture": tr("Capture Image is not available on the Quest: {reason}, so the 3D view takes no pictures"),
    "ai_screenshot": ("The 3D view takes no pictures on the Quest ({reason}). Use the render tool with "  # no-tr
                      "renderer software (or auto) for a picture of the design"),
    "export_picture": tr("Export Everything writes no picture on the Quest ({reason}); the other files are written"),
    "video": tr("Publishing a video is not available on the Quest: {reason}, so the 3D view renders no frames"),
    "sim_animation": (tr("Saving a simulation animation is not available on the Quest: {reason}, so the 3D "
                      "view renders no frames")),
    "sim_report": tr("The simulation report has no pictures of the 3D view on the Quest ({reason})"),
    "neon_self_test": "not tried on the Quest ({reason}; its test picture would need a context of its own)",  # no-tr
    "neon_self_check": ("The Neon self-check is not run on the Quest: it measures the desktop 3D "  # no-tr
                        "view, which never draws there ({reason})"),
    "gpu": "the Quest's (not read here: {reason})",  # no-tr
}


def no_pictures(what):
    """The plain sentence for something Quest mode turns off to keep one OpenGL context."""
    text = NO_PICTURES.get(what) or tr("{what}: not on the Quest ({reason})", what=what)
    return text.replace("{reason}", _ONE_CONTEXT)


# Every place in Fission's Python (fission180/, the tests aside) that makes an OpenGL context,
# makes one current, or has Coin draw off screen ("file:function" as the unit test finds it:
# a call of saveImage / grabFramebuffer / makeCurrent / doneCurrent, or a new QOpenGLContext /
# QOffscreenSurface / QOpenGLFramebufferObject), with what Quest mode does there
# (fission180/quest_gl.py). Unit test: QuestGlSitesTest.
# no-tr: begin (for the unit test, nobody else reads them)
GL_SITES = {
    "capture_ui.py:save": "refused on the Quest (Capture Image's dialog and the AI's screenshot "
                          "say why); Capture Image's command says why before its dialog",
    "export_ui.py:export_everything.screenshot": "not called on the Quest (export.export_everything "
                                                 "gets no picture function: the other files are written)",
    "ai/actions/make_actions.py:export_everything.picture": "the same (AI's Export Everything)",
    "animation_video.py:Job._render": "never reached on the Quest: animation_video.check refuses "
                                      "the video (Publish Video and the AI's publish say why)",
    "simulation_results_panels.py:save_animation": "refused on the Quest (its dialog says why)",
    "simulation_results_panels.py:_setup_picture": "no picture on the Quest (the report has none)",
    "simulation_results_panels.py:_pictures_of": "no pictures on the Quest (the report has none)",
    "simulation_results_panels.py:_pictures": "no pictures on the Quest (the report has none)",
    "neon_shader.py:_render": "never reached on the Quest: neon_shader.check answers 'not tried' "
                              "(Hologram is the flat see-through look)",
    "view_effects.py:_with_context": "never reached on the Quest: view_effects.refused answers for "
                                     "it, so no effect is ever attached",
    "neon_selfcheck.py:gpu_string": "answers without a context on the Quest",
    "report_ui.py:_read_gl": "reads the OpenGL strings through VR's own context on the Quest",
    "vr_view.py:_Context.__init__": "VR's own context: the one that may draw Coin",
    "vr_view.py:_Context.makeCurrent": "VR's own context",
    "vr_view.py:_Context.doneCurrent": "VR's own context",
    "vr_view.py:_call": "VR's own context, current around every call into the VR module",
    "quest_gl.py:vr_gl_strings": "Quest mode's: VR's own context, for the report's OpenGL line",
}
# no-tr: end
GL_CALLS = ("saveImage", "grabFramebuffer", "makeCurrent", "doneCurrent")
GL_MAKERS = ("QOpenGLContext", "QOffscreenSurface", "QOpenGLFramebufferObject")


class AfterImport:
    """A finder for sys.meta_path that runs after[name](module) once a module of that name has
    been executed (imported). It finds nothing itself: the other finders do; only the loader's
    exec_module is wrapped, so the module is the same as without it. after[name] must never
    raise (a raise would fail the import)."""

    def __init__(self, after):
        self.after = dict(after)

    def find_spec(self, name, path=None, target=None):
        call = self.after.get(name)
        if call is None:
            return None
        spec = None
        for finder in list(sys.meta_path):
            if finder is self or isinstance(finder, AfterImport):
                continue
            find = getattr(finder, "find_spec", None)
            if find is None:
                continue
            try:
                spec = find(name, path, target)
            except Exception:
                spec = None
            if spec is not None:
                break
        loader = getattr(spec, "loader", None) if spec is not None else None
        exec_module = getattr(loader, "exec_module", None)
        if exec_module is None:
            return None  # (let the normal import go its way)

        def exec_then_call(module):
            exec_module(module)
            call(module)

        loader.exec_module = exec_then_call  # (the loader is this module's own)
        return spec


# -- dialogs that switch WA_DontShowOnScreen themselves -------------------------------------------
# Qt's message box, error message, colour and font dialogs set WA_DontShowOnScreen to "a native
# dialog is in use" each time they are shown or hidden (qtbase v6.8.3 src/widgets/dialogs/
# qmessagebox.cpp:1670-1673, qerrormessage.cpp:415-418, qcolordialog.cpp:2159-2168,
# qfontdialog.cpp:963-968). On the Quest (Qt's own dialogs, never a native one) they clear it, so
# Qt hides them as windows that were on a screen, a path that never takes a window off Qt's list
# of modal windows (QWidgetPrivate::hide_sys, qwidget.cpp:8239-8267: only the off-screen path
# does; a window that was never on a screen has nothing else to take it off). A closed modal one
# stayed "the active modal window" (VR refused clicks on every other window), and once deleted
# (QMessageBox.question's box, one with WA_DeleteOnClose) Qt kept a dangling pointer there: the
# next QApplication.activeModalWidget() (VR's keyboard asks every frame) crashed Fission (SIGSEGV
# in QMetaObject::cast; seen in this sandbox). So on the Quest such a dialog is not modal to Qt
# while it is up; Quest mode keeps its modality and gives it back when it is hidden, and VR
# treats the one that is up as modal (Boxes).
SELF_SWITCHING = ("QMessageBox", "QErrorMessage", "QColorDialog", "QFontDialog")


def self_switching(inherits):
    """True for a window of a SELF_SWITCHING kind. inherits(class name) -> bool (QObject.inherits;
    tests pass a stand-in)."""
    return any(inherits(name) for name in SELF_SWITCHING)


class Boxes:
    """The SELF_SWITCHING dialogs that are up now, made non-modal to Qt while they are, newest
    last. shown(key, box, modality, flag): one came up (its modality and whether it was set by
    hand, WA_SetWindowModality, kept to give back); hidden(key) -> (modality, flag) to give back,
    or None (not one of them); top(alive) -> the newest one still up (alive(box) -> bool: not
    deleted, still shown), which VR treats as modal; the others found gone are forgotten."""

    def __init__(self):
        self.up = []  # [(key, box, modality, flag)]
        self.made = 0  # dialogs made non-modal so far (tests, diagnostics)

    def shown(self, key, box, modality, flag):
        self.hidden(key)
        self.up.append((key, box, modality, bool(flag)))
        self.made += 1

    def hidden(self, key):
        for i, (k, _box, modality, flag) in enumerate(self.up):
            if k == key:
                del self.up[i]
                return modality, flag
        return None

    def top(self, alive):
        while self.up:
            box = self.up[-1][1]
            try:
                ok = alive(box)
            except Exception:
                ok = False
            if ok:
                return box
            self.up.pop()
        return None
