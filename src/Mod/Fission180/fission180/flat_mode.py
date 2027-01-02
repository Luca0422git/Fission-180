# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flat mode: the Fission APK on a phone or tablet (no VR runtime there) opens FLAT: Fission's
normal window on the screen, used by touch. Same scope as on the Quest: modeling only. The pure
logic and its tests: flat_mode_core.py, Fission180Tests/unit/test_flat_mode_core.py; the check on
Linux with a pretend phone: tools/fission180/android/flat_mode_check.sh. What it does and why:
docs/fission180/quest-native/flat-mode.md. On a PC and on a Quest nothing here does anything.

The choice (choose(): once, at window start, from quest_mode.at_gui_init, before FreeCAD shows its
main window; never again: two OpenGL contexts drawing through gl4es would break its single state,
docs/fission180/quest-native/gl-audit.md risk 2):
- F180_DISPLAY=flat|vr, or display.txt (one word) in the app's results, files or user folder:
  a person's choice wins;
- a Meta Quest (Android's ro.product.manufacturer says Oculus / Meta): VR, as always, nothing new
  is asked;
- otherwise the VR module's probe() (no OpenGL context needed) is asked once: no OpenXR runtime
  (a phone), or no VR module at all: FLAT; a runtime that answers: VR.
When flat is chosen, Quest mode's window steps are never run (no window goes off the screen) and
VR is never started in this run (the VR command says why).

Flat (at_gui_init, then _start once FreeCAD runs):
- ONE OpenGL context draws Coin: the flat screen's (FlatScreen, a QOpenGLWidget Fission makes
  once and never deletes). FreeCAD's own 3D views never make a context (their Show and Paint
  events never reach their OpenGL widget, nor a Resize unless their scroll area takes it, as in
  Quest mode); they still take touches and picks (Coin picks on the processor). The flat screen
  sits inside the 3D view in front, under the view's own overlays (the ViewCube), lets every
  touch through to it, and draws that view's design with that view's own render manager (its
  camera, headlight, background colour and FreeCAD's selection highlighting). Switching designs
  hands the screen over: it moves into the new view's widget (same window, same context: FreeCAD
  shares OpenGL contexts); a view that closes gives it back first (its Hide). A Coin sensor on the
  view's scene and camera asks for a new picture whenever either changes.
  The other OpenGL widgets (FreeCAD's hidden one, a material preview) stay blank.
- every off-screen renderer stays off as on the Quest (quest_gl: save thumbnail, Capture Image,
  Export's picture, 3MF picture, videos, Neon self-tests); quest_gl's guard on each design's
  scene checks that Coin draws only in the flat screen's context (quest_gl.ALLOWED_CONTEXT).
- the main window full screen (the APK's activity is landscape), Qt's own file dialogs, Qt's
  on-screen keyboard on (Android's keyboard opens for a text box), Fission opens in Fission.
- what the APK cannot do is not offered (quest_shell.install_phone, quest_shell_core.PHONE; Luca,
  2026-12-15: "Make sure that the phone has the correct workspaces"): no FEM module and no
  renderer is in the APK, so the Simulation, Generative Design and Render workspaces, their tabs and their commands are left out
  (the workspace menu says "Simulation, Generative Design and Render are on the PC"), and DWG export (it needs a
  converter program on a PC). Drawings and Manufacture stay. A design with a study or scene settings opens and keeps them.
- Android's Back key (flat_mode_core.BackKey): closes the open menu, then the open dialog, then
  is Esc for the running command; with nothing open, a first press says how to quit and a second
  one closes the main window FreeCAD's way (it asks about unsaved designs).
- the app shell's no-VR status screen is hidden once the window is up (hide_status_screen: a
  native hook FissionActivity's side provides, f180_status_screen_hide; logged when absent).

Never lets an exception out of a timer, a sensor or an event handler: one report line, Fission
goes on.
"""

import os
import time

from . import log, screens, warn
from . import flat_mode_core as core
from .i18n import tr

FULL_SCREEN_TRIES = 3
FOLLOW_MS = 400  # how often the flat screen looks which design is in front (and guards new scenes)
SCREEN_NAME = "Fission180FlatScreen"
STATUS_SCREEN_SYMBOL = "f180_status_screen_hide"  # FissionActivity's native hook (the app shell)
STATE_FILE = "display-state.txt"  # in F180_RESULTS_DIR: "flat: window up (why)"

STATE = {
    "checked": False,
    "display": None,  # flat_mode_core.FLAT / VR (None: not Android, nothing chosen)
    "reason": "",
    "where": "",  # the override's source
    "headset": None,
    "probe": None,
    "hook": None,  # the application-wide event filter
    "screen": None,  # the FlatScreen
    "screen_lost": False,  # deleted with a view (never made again: one context)
    "host": None,  # the OpenGL widget of the 3D view the screen sits in
    "view": None,  # that 3D view (FreeCAD's Python object)
    "sensors": [],
    "follow": None,  # the FOLLOW_MS timer
    "ticks": 0,
    "quiet_views": 0,  # OpenGL widgets kept from making a context
    "handovers": 0,  # times the screen moved into another view
    "back": core.BackKey(),
    "clock": time.monotonic,  # (tests drive it)
    "vr_refused": 0,
    "steps": None,
    "started": False,
    "kind": None,  # phone / tablet
    "main": None,  # FreeCAD's main window
    "full_screen": 0,  # times made full screen
    "status_screen": None,  # what hide_status_screen found
    "quitting": False,
    "app_state": None,  # Qt's application state, as a number (_app_state)
    "gl4es": None,  # Android: gl4es (libgl4es_f180.so), started on the flat screen's context
    "gl4es_needed": False,  # Android: Coin draws only once gl4es started
    "gl4es_said": "",
    "gl_strings": "",  # Android: the graphics chip and driver (_gl_strings), for Report a problem
    "render": core.RENDER_DIRECT,  # Android: how the flat screen draws (flat-render.txt), read once
    "render_said": "",
    "fbo": None,  # the "fbo" fallback (_FboPath), None: direct
    "warned": set(),
}


def _warn_once(what, exc):
    key = "%s: %s" % (what, exc)
    if key in STATE["warned"]:
        return
    STATE["warned"].add(key)
    warn("Flat mode: %s" % key)


def active():
    """True when Fission runs flat (a phone or tablet)."""
    return STATE["display"] == core.FLAT


# -- the choice ---------------------------------------------------------------------------------------
def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read(4096)
    except Exception:
        return None


def _android_prop(name):
    """An Android system property (bionic's __system_property_get), "" when unknown."""
    import ctypes

    libc = ctypes.CDLL("libc.so")
    get = getattr(libc, "__system_property_get")
    get.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    get.restype = ctypes.c_int
    value = ctypes.create_string_buffer(128)  # (PROP_VALUE_MAX is 92)
    get(name.encode("ascii"), value)
    return value.value.decode("utf-8", "replace").strip()


def _headset(which):
    """flat_mode_core.headset_maker of this device: Android's own words; a PC test is the
    pretend headset unless it pretends to be a phone (FISSION180_TEST_PHONE)."""
    from . import quest_mode_core as qcore

    if which == qcore.ANDROID:
        # (first what the app's activity asked Android itself: F180_VR_HEADSET, "1" on a VR headset,
        #  "0" on a phone or tablet, from PackageManager's android.hardware.vr.headtracking; then the
        #  maker's name. On Luca's Moto G the start went to VR without it: 2026-12-14)
        said = str(os.environ.get("F180_VR_HEADSET", "") or "").strip()
        if said in ("0", "1"):
            return said == "1"
        try:
            return core.headset_maker(_android_prop("ro.product.manufacturer"), _android_prop("ro.product.brand"))
        except Exception as exc:
            _warn_once("reading the device's maker", exc)  # no-tr
            return None
    return False if os.environ.get(core.TEST_PHONE_ENV) else True


def _probe(which):
    """(ok, message) of the VR module's probe() (no OpenGL context needed), or None when this
    build has no VR module. A PC test pretending to be a phone gets a phone's answer."""
    from . import quest_mode_core as qcore

    if which != qcore.ANDROID and os.environ.get(core.TEST_PHONE_ENV):
        return False, core.PRETEND_PHONE
    try:
        import importlib
        import importlib.util

        if importlib.util.find_spec("Fission180XR") is None:
            return None
        xr = importlib.import_module("Fission180XR")
        ok, message = xr.probe()
        return bool(ok), str(message)
    except Exception as exc:
        return False, "probe: %s" % exc  # no-tr


def choose():
    """FLAT or VR on Android (and in a PC test of Quest mode), None on a PC; decided once."""
    if STATE["checked"]:
        return STATE["display"]
    STATE["checked"] = True
    from . import quest_mode_core as qcore

    which = qcore.mode()
    if which is None:
        return None
    files = [(path, _read(path)) for path in core.settings_paths(os.environ)]
    choice, where = core.override(os.environ, files)
    headset = _headset(which)
    probe = _probe(which) if core.needs_probe(choice, headset) else None
    display, reason = core.decide(choice, headset, probe, where)
    STATE.update(display=display, reason=reason, where=where, headset=headset, probe=probe)
    if display == core.FLAT or choice is not None or headset is not True:  # (a Quest: as before)
        log(core.describe(display, reason))
    return display


# -- window start (from quest_mode.at_gui_init) -------------------------------------------------------
def at_gui_init():
    """From quest_mode.at_gui_init, before its own steps: True when flat mode took over (Quest
    mode's window steps must then not run). Never raises."""
    try:
        if choose() != core.FLAT:
            return False
        from .compat import QtCore, QtWidgets
        import FreeCADGui as Gui

        app = QtWidgets.QApplication.instance()
        if app is None:
            raise RuntimeError("no QApplication yet")  # no-tr
    except Exception as exc:
        _warn_once("at window start", exc)  # no-tr
        return STATE["display"] == core.FLAT
    from . import quest_mode_core as qcore

    steps = [
        ("VR kept off", _keep_vr_off),  # no-tr
        ("Simulation, Generative Design and Render left on the PC", _phone_shell),  # no-tr
        ("Qt's own file dialogs", lambda: QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_DontUseNativeDialogs, True)),  # no-tr
        ("the phone keyboard on", lambda: app.setAutoSipEnabled(True)),  # no-tr
        ("the main window", lambda: STATE.update(main=Gui.getMainWindow())),  # no-tr
        ("the window hook", lambda: _install_hook(app)),  # no-tr
        ("FreeCAD's hidden OpenGL widget", lambda: _hide_freecad_gl(Gui.getMainWindow())),  # no-tr
        ("opening in Fission", _open_in_fission),  # no-tr
        ("one OpenGL context", _one_gl_context),  # no-tr
        ("the handles in front of the design", _handles_on_top),  # no-tr
        ("quitting cleanly", lambda: app.aboutToQuit.connect(_quitting)),  # no-tr
        ("saving when Fission leaves the front", lambda: app.applicationStateChanged.connect(_app_state)),  # no-tr
        ("the screen once FreeCAD runs", lambda: QtCore.QTimer.singleShot(0, _start)),  # no-tr
    ]
    result = qcore.run_steps(steps, lambda name, exc: _warn_once("at window start: %s" % name, exc))  # no-tr
    STATE["steps"] = result
    log("Flat mode: the window is on the screen, one OpenGL context (the flat screen's)%s"
        % ("" if not result["failed"] else " (not done: %s)" % ", ".join(result["failed"])))
    return True


def _app_state(state):
    """Qt's application state changed (Android: the activity resumed, paused, stopped). Logged;
    once Fission is not in front any more the recovery copies and FreeCAD's settings are written
    at once, as in Quest mode (quest_mode.save_work): Android may end a phone app in the
    background with no warning (a 4 GB phone does, soon), and Qt stops its timers while Fission
    is paused (the copies' 5-minute timer too). 2026-12-14: the interface size chosen on Luca's
    phone was gone after closing and reopening Fission. Never raises."""
    try:
        from . import quest_mode, quest_mode_core as qcore

        before, STATE["app_state"] = STATE["app_state"], qcore.app_state_value(state)
        name = qcore.app_state_name(state)
        log("Flat mode: Fission is %s now (Qt's application state)" % name)
        if qcore.save_on_state(before, state):
            quest_mode.save_work("Fission is %s" % name, who="Flat mode")  # no-tr
    except Exception as exc:
        _warn_once("the application state", exc)  # no-tr


def _phone_shell():
    from . import quest_shell

    quest_shell.install_phone()


def _handles_on_top():
    from . import handle_look

    handle_look.set_flat_on_top(ON_TOP_RANGE)


def _open_in_fission():
    from . import start_in

    start_in.apply(True)


def _one_gl_context():
    from . import quest_gl

    quest_gl.ALLOWED_CONTEXT = screen_context  # (the guard judges Coin's pictures by this one)
    quest_gl.install()


def _hide_freecad_gl(main):
    """FreeCAD's hidden OpenGL widget (MainWindow.cpp) never makes a context."""
    from PySide6 import QtOpenGLWidgets

    for gl in main.findChildren(QtOpenGLWidgets.QOpenGLWidget):
        if gl.objectName() != SCREEN_NAME and gl.parentWidget() is not None and gl.parentWidget().isWindow():
            gl.setUpdatesEnabled(False)
            gl.hide()
            STATE["quiet_views"] += 1


# -- VR is never started in a flat run -----------------------------------------------------------------
def _keep_vr_off():
    """vr_view.start refuses (the VR command, View's VR button): wrapped when vr_view is imported
    (nothing is loaded early for this)."""
    import sys

    from . import quest_mode_core as qcore

    module = sys.modules.get("fission180.vr_view")
    if module is not None:
        _guard_vr(module)
        return
    sys.meta_path.insert(0, qcore.AfterImport({"fission180.vr_view": _guard_vr}))


def _guard_vr(module):
    try:
        original = getattr(module, "start", None)
        if original is None or getattr(original, "_flat_mode", False):
            return

        def start(view=None):
            """Flat mode: VR is never started in this run (one OpenGL context: the screen's)."""
            STATE["vr_refused"] += 1
            text = tr("VR is off on this phone or tablet: Fission runs flat here, and VR never starts "
                      "in this run (one 3D drawing at a time)")
            log("Flat mode: %s" % text)
            try:
                from . import commands

                commands.tell(text)
            except Exception:
                pass
            return False

        start.__wrapped__ = original
        start._flat_mode = True
        module.start = start
    except Exception as exc:
        _warn_once("keeping VR off", exc)  # no-tr


# -- the application-wide hook ----------------------------------------------------------------------
class _Hook:
    cls = None

    @classmethod
    def make(cls):
        if cls.cls is None:
            from .compat import QtCore

            class FlatHook(QtCore.QObject):
                """OpenGL widgets other than the flat screen never make a context; the flat
                screen follows its view's size and leaves a view that hides; Android's Back key.
                Every other event goes on untouched."""

                def eventFilter(self, obj, event):
                    try:
                        return _event(obj, event)
                    except Exception as exc:
                        _warn_once("an event", exc)  # no-tr
                    return False

            cls.cls = FlatHook
        return cls.cls()


_KINDS = {}


def _kinds():
    if not _KINDS:
        from .compat import QtCore

        E = QtCore.QEvent
        _KINDS.update(show=E.Show, resize=E.Resize, paint=E.Paint, hide=E.Hide, press=E.KeyPress,
                      release=E.KeyRelease, back=QtCore.Qt.Key_Back)
    return _KINDS


def _event(obj, event):
    k = _kinds()
    kind = event.type()
    if kind == k["press"] or kind == k["release"]:
        if event.key() == k["back"]:
            if kind == k["press"] and not event.isAutoRepeat():
                back_pressed()
            return True  # (accepted: Android never ends the app behind Fission's back)
        return False
    if kind not in (k["show"], k["resize"], k["paint"], k["hide"]):
        return False
    from .layout_items import is_widget

    if not is_widget(obj):  # (not obj.isWidgetType(): a layout item's object, layout_items.py)
        return False
    if kind == k["show"] and obj is STATE.get("main"):
        _soon_full_screen()
    host = STATE["host"]
    if host is not None and obj is host:
        if kind == k["resize"]:
            _fit_screen()
        elif kind == k["hide"]:
            _park()  # (a design switched away or closing: the screen leaves before the view goes)
    if kind != k["hide"] and obj.inherits("QOpenGLWidget") and obj.objectName() != SCREEN_NAME:
        return _quiet_gl(obj, kind == k["resize"])
    return False


def _quiet_gl(widget, resize):
    """An OpenGL widget other than the flat screen: Qt makes its context in its Show, Resize and
    Paint (qopenglwidget.cpp), so none of them reaches it; a 3D view's Resize still goes to its
    scroll area (Coin's viewport size: picks and the flat screen need it). Its updates stay on:
    its children (the ViewCube, the flat screen) paint. True: not delivered."""
    if not widget.property("fission180_flat_quiet"):
        widget.setProperty("fission180_flat_quiet", True)
        STATE["quiet_views"] += 1
    if resize:
        parent = widget.parentWidget()
        return parent is None or not parent.inherits("QAbstractScrollArea")
    return True


def _install_hook(app):
    hook = _Hook.make()
    app.installEventFilter(hook)
    STATE["hook"] = hook


# -- the flat screen ----------------------------------------------------------------------------------
class _Screen:
    cls = None

    @classmethod
    def make(cls, parent):
        if cls.cls is None:
            from PySide6 import QtOpenGLWidgets

            class FlatScreen(QtOpenGLWidgets.QOpenGLWidget):
                """The one OpenGL context that draws Coin in flat mode: the design of the 3D
                view it sits in, with that view's render manager."""

                def initializeGL(self):
                    STATE["initialized"] = STATE.get("initialized", 0) + 1
                    _start_gl4es(self)

                def paintGL(self):
                    _paint()

            cls.cls = FlatScreen
        return cls.cls(parent)


GL4ES_LIB = "libgl4es_f180.so"


def _gl_strings(lookup, gl4es):
    """The phone's graphics chip and driver, read on the flat screen's context while it is current
    (OpenGL ES's own answers, then gl4es' version): Help > Report a problem shows it (quest_gl's
    report guard) and the log keeps it, for drawing problems that only one chip has. "" when it
    cannot be read. Never raises."""
    import ctypes

    try:
        address = lookup(b"glGetString")
        if not address:
            return ""
        get = ctypes.CFUNCTYPE(ctypes.c_char_p, ctypes.c_uint)(address)

        def text(name):
            value = get(name)
            return value.decode("utf-8", "replace") if value else "?"

        gl4es.f180_glGetString.restype = ctypes.c_char_p
        version = gl4es.f180_glGetString(0x1F02)
        return "%s / %s (%s); gl4es %s" % (text(0x1F02), text(0x1F01), text(0x1F00),  # no-tr
                                          version.decode("utf-8", "replace") if version else "?")
    except Exception:
        return ""


def _loaded_lib(name):
    """The path of an app library already loaded (/proc/self/maps), else its name."""
    try:
        with open("/proc/self/maps", "r", encoding="utf-8") as maps:
            for line in maps:
                path = line.split()[-1] if line.strip() else ""
                if path.endswith("/" + name):
                    return path
    except Exception:
        pass
    return name


def _start_gl4es(screen):
    """Android: gl4es (Coin's desktop OpenGL turned into OpenGL ES) starts on the flat screen's
    context, current in its initializeGL, as Fission180XR's VR start does on VR's context
    (xr_android.cpp startGl), which never runs in a flat run. gl4es is built without its start-up
    constructor: until initialize_gl4es its state is NULL and Coin's first GL call crashes. Once
    per process; never raises (if it fails, the design is not drawn: STATE["gl4es_said"])."""
    try:
        from . import quest_mode_core as qcore

        if qcore.mode() != qcore.ANDROID or STATE["gl4es"] is not None:
            STATE["gl4es_said"] = STATE["gl4es_said"] or "not Android: Coin uses desktop OpenGL"  # no-tr
            return
        STATE["gl4es_needed"] = True
        import ctypes

        gl4es = ctypes.CDLL(_loaded_lib(GL4ES_LIB))
        gles = None
        for name in ("libGLESv3.so", "libGLESv2.so"):
            try:
                gles = ctypes.CDLL(name)
                break
            except OSError:
                continue
        egl = ctypes.CDLL("libEGL.so")
        egl.eglGetProcAddress.restype = ctypes.c_void_p
        egl.eglGetProcAddress.argtypes = [ctypes.c_char_p]

        def lookup(name):
            try:
                if gles is not None:
                    try:
                        return ctypes.cast(getattr(gles, name.decode("ascii")), ctypes.c_void_p).value
                    except AttributeError:
                        pass
                return egl.eglGetProcAddress(name)
            except Exception:
                return None

        def main_size(width, height):
            try:
                ratio = screen.devicePixelRatio()
                width[0], height[0] = int(screen.width() * ratio), int(screen.height() * ratio)
            except Exception:
                width[0], height[0] = 16, 16

        callbacks = (ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_char_p)(lookup),
                     ctypes.CFUNCTYPE(None, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int))(main_size))
        STATE["gl4es_callbacks"] = callbacks  # (kept for the whole run: gl4es calls them later)
        gl4es.set_getprocaddress(callbacks[0])
        gl4es.set_getmainfbsize(callbacks[1])
        gl4es.initialize_gl4es()
        for _ in range(16):  # (gl4es' probe of the context leaves an error behind, as on VR's)
            if gl4es.f180_glGetError() == 0:
                break
        STATE["gl4es"] = gl4es
        STATE["gl4es_said"] = "started on the flat screen's context"  # no-tr
        STATE["gl_strings"] = _gl_strings(lookup, gl4es)
        log("Flat mode: gl4es started on the flat screen's OpenGL ES context (%s)" % STATE["gl_strings"])
        _choose_render(gl4es, lookup)
    except Exception as exc:
        STATE["gl4es_said"] = "could not start: %s" % exc  # no-tr
        warn("Flat mode: gl4es could not start (%s): designs are not drawn in this run" % exc)


def _choose_render(gl4es, lookup):
    """Android, once (gl4es just started): "direct" (default) or the "fbo" fallback
    (flat_mode_core.render_choice: F180_FLAT_RENDER, or flat-render.txt next to display.txt).
    Never raises: the fallback that cannot start leaves the direct path, with one line."""
    try:
        files = [(path, _read(path)) for path in core.render_paths(os.environ)]
        choice, where = core.render_choice(os.environ, files)
        STATE["render"] = choice
        if choice != core.RENDER_FBO:
            STATE["render_said"] = "direct (%s)" % where
            return
        STATE["fbo"] = _FboPath(gl4es, lookup)
        STATE["render_said"] = "fbo (%s)" % where
        log("Flat mode: the design is drawn in a framebuffer of gl4es' and copied into the flat "
            "screen's (fallback chosen by %s)" % where)
    except Exception as exc:
        STATE["render"], STATE["fbo"] = core.RENDER_DIRECT, None
        STATE["render_said"] = "direct (the fbo fallback could not start: %s)" % exc  # no-tr
        warn("Flat mode: the fbo fallback could not start (%s): drawing directly" % exc)


# The real OpenGL ES enums the fallback uses (OpenGL ES 3.0)
GL_FRAMEBUFFER = 0x8D40
GL_READ_FRAMEBUFFER = 0x8CA8
GL_DRAW_FRAMEBUFFER = 0x8CA9
GL_FRAMEBUFFER_BINDING = 0x8CA6
GL_RENDERBUFFER = 0x8D41
GL_RENDERBUFFER_BINDING = 0x8CA7
GL_COLOR_ATTACHMENT0 = 0x8CE0
GL_DEPTH_STENCIL_ATTACHMENT = 0x821A
GL_RGBA8 = 0x8058
GL_DEPTH24_STENCIL8 = 0x88F0
GL_FRAMEBUFFER_COMPLETE = 0x8CD5
GL_COLOR_BUFFER_BIT = 0x4000
GL_NEAREST = 0x2600
GL_SCISSOR_TEST = 0x0C11
GL_VIEWPORT = 0x0BA2


class _FboPath:
    """The "fbo" fallback (flat-render.txt). Qt binds the flat screen's framebuffer with the REAL
    OpenGL ES before paintGL, behind gl4es' back: gl4es believes framebuffer 0 is bound, and each
    time it binds "0" again (Coin's own glBindFramebuffer(0), a framebuffer Coin saved as 0 and
    put back, gl4es' read-backs and accumulation) it binds the REAL 0, not Qt's: that drawing is
    lost (gl4es framebuffers.c gl4es_glBindFramebuffer, readfboEnd, gl4es_setCurrentFBO). Here
    Coin draws into a framebuffer gl4es made and bound itself, so every rebind of gl4es comes back
    to it; then, with the real OpenGL ES, its picture is copied (glBlitFramebuffer) into Qt's.
    The pattern of VR's eyes (xr_view.cpp createSwapchains / renderEye): the framebuffer and its
    depth / stencil buffer through gl4es, the colour attached with the real call. Real state it
    changes (renderbuffer and framebuffer bindings, the scissor test) is put back as it was, so
    gl4es' idea of the state stays true. Raises on any failure (the caller goes back to direct)."""

    REAL = (
        ("glGetIntegerv", None, ("c_uint", "c_void_p")),
        ("glBindFramebuffer", None, ("c_uint", "c_uint")),
        ("glGenRenderbuffers", None, ("c_int", "c_void_p")),
        ("glDeleteRenderbuffers", None, ("c_int", "c_void_p")),
        ("glBindRenderbuffer", None, ("c_uint", "c_uint")),
        ("glRenderbufferStorage", None, ("c_uint", "c_uint", "c_int", "c_int")),
        ("glFramebufferRenderbuffer", None, ("c_uint", "c_uint", "c_uint", "c_uint")),
        ("glCheckFramebufferStatus", "c_uint", ("c_uint",)),
        ("glBlitFramebuffer", None, ("c_int",) * 8 + ("c_uint", "c_uint")),
        ("glIsEnabled", "c_ubyte", ("c_uint",)),
        ("glEnable", None, ("c_uint",)),
        ("glDisable", None, ("c_uint",)),
        ("glGetError", "c_uint", ()),
    )
    GL4ES = (
        ("f180_glGenFramebuffers", ("c_int", "c_void_p")),
        ("f180_glDeleteFramebuffers", ("c_int", "c_void_p")),
        ("f180_glBindFramebuffer", ("c_uint", "c_uint")),
        ("f180_glGenRenderbuffers", ("c_int", "c_void_p")),
        ("f180_glDeleteRenderbuffers", ("c_int", "c_void_p")),
        ("f180_glBindRenderbuffer", ("c_uint", "c_uint")),
        ("f180_glRenderbufferStorage", ("c_uint", "c_uint", "c_int", "c_int")),
        ("f180_glFramebufferRenderbuffer", ("c_uint", "c_uint", "c_uint", "c_uint")),
    )

    def __init__(self, gl4es, lookup):
        """gl4es: its library (ctypes); lookup(b"glXxx"): the address of a REAL OpenGL ES function."""
        import ctypes

        class Real:
            pass

        self.real = Real()
        for name, restype, argtypes in self.REAL:
            address = lookup(name.encode("ascii"))
            if not address:
                raise RuntimeError("no real %s" % name)  # no-tr
            proto = ctypes.CFUNCTYPE(getattr(ctypes, restype) if restype else None,
                                     *[getattr(ctypes, a) for a in argtypes])
            setattr(self.real, name, proto(address))
        for name, argtypes in self.GL4ES:
            function = getattr(gl4es, name)
            function.restype = None
            function.argtypes = [getattr(ctypes, a) for a in argtypes]
        self.gl4es = gl4es
        self.size = core.FboSize()
        self.fbo = self.depth = self.color = 0
        self.target = 0
        self.frames = 0

    def _int(self, what):
        import ctypes

        value = (ctypes.c_int * 4)()
        self.real.glGetIntegerv(what, value)
        return list(value)

    def _make(self, width, height):
        import ctypes

        g, real = self.gl4es, self.real
        ids = (ctypes.c_uint * 1)()
        g.f180_glGenFramebuffers(1, ids)
        self.fbo = ids[0]
        g.f180_glGenRenderbuffers(1, ids)
        self.depth = ids[0]
        real.glGenRenderbuffers(1, ids)
        self.color = ids[0]
        if not (self.fbo and self.depth and self.color):
            raise RuntimeError("no framebuffer names")  # no-tr
        # depth and stencil: gl4es' renderbuffer, attached through gl4es (it tracks it)
        g.f180_glBindRenderbuffer(GL_RENDERBUFFER, self.depth)
        g.f180_glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, width, height)
        g.f180_glBindRenderbuffer(GL_RENDERBUFFER, 0)
        # the colour: a real renderbuffer (gl4es never sees it), the real binding put back
        before = self._int(GL_RENDERBUFFER_BINDING)[0]
        real.glBindRenderbuffer(GL_RENDERBUFFER, self.color)
        real.glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA8, width, height)
        real.glBindRenderbuffer(GL_RENDERBUFFER, before)
        g.f180_glBindFramebuffer(GL_FRAMEBUFFER, self.fbo)
        g.f180_glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, self.depth)
        real.glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, self.color)
        status = real.glCheckFramebufferStatus(GL_FRAMEBUFFER)
        if status != GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError("its framebuffer is not complete (0x%04X)" % status)  # no-tr
        self.size.made(width, height)

    def release(self):
        """Its framebuffer and buffers deleted (made again at the next frame). Never raises."""
        import ctypes

        try:
            ids = (ctypes.c_uint * 1)()
            if self.fbo:
                ids[0] = self.fbo
                self.gl4es.f180_glDeleteFramebuffers(1, ids)
            if self.depth:
                ids[0] = self.depth
                self.gl4es.f180_glDeleteRenderbuffers(1, ids)
            if self.color:
                ids[0] = self.color
                self.real.glDeleteRenderbuffers(1, ids)
        except Exception:
            pass
        self.fbo = self.depth = self.color = 0
        self.size.forget()

    def begin(self, fallback_size=(0, 0)):
        """Before Coin draws: Qt's framebuffer (the real binding Qt made for paintGL) remembered,
        gl4es' framebuffer (made or made again for Qt's size: Qt's real viewport) bound through
        gl4es."""
        self.target = self._int(GL_FRAMEBUFFER_BINDING)[0]
        width, height = self._int(GL_VIEWPORT)[2:4]
        if not core.FboSize.usable(width, height):
            width, height = fallback_size
        if not core.FboSize.usable(width, height):
            raise RuntimeError("the flat screen has no size")  # no-tr
        if self.size.needs(width, height):
            self.release()
            self._make(width, height)
        self.gl4es.f180_glBindFramebuffer(GL_FRAMEBUFFER, self.fbo)

    def end(self):
        """After Coin drew and gl4es sent what it held (gl4es_pre_swap): gl4es back on
        "framebuffer 0" as in the direct path; the picture copied into Qt's framebuffer with the
        real OpenGL ES, Qt's framebuffer bound again (the real one), the scissor test as it was."""
        g, real = self.gl4es, self.real
        width, height = self.size.size
        g.f180_glBindFramebuffer(GL_FRAMEBUFFER, 0)
        for _ in range(16):  # (errors gl4es left behind are not the copy's)
            if real.glGetError() == 0:
                break
        scissor = bool(real.glIsEnabled(GL_SCISSOR_TEST))
        if scissor:
            real.glDisable(GL_SCISSOR_TEST)
        real.glBindFramebuffer(GL_READ_FRAMEBUFFER, self.fbo)
        real.glBindFramebuffer(GL_DRAW_FRAMEBUFFER, self.target)
        real.glBlitFramebuffer(0, 0, width, height, 0, 0, width, height, GL_COLOR_BUFFER_BIT, GL_NEAREST)
        error = real.glGetError()
        real.glBindFramebuffer(GL_FRAMEBUFFER, self.target)
        if scissor:
            real.glEnable(GL_SCISSOR_TEST)
        if error:
            raise RuntimeError("copying the picture into Qt's framebuffer: OpenGL ES error 0x%04X" % error)  # no-tr
        self.frames += 1

    def abandon(self):
        """After a failure: gl4es and the real OpenGL ES back on Qt's framebuffer as in the direct
        path, everything deleted. Never raises."""
        try:
            self.gl4es.f180_glBindFramebuffer(GL_FRAMEBUFFER, 0)
            self.real.glBindFramebuffer(GL_FRAMEBUFFER, self.target)
        except Exception:
            pass
        self.release()


def _fbo_failed(exc):
    """The fbo fallback failed: the direct path from now on (one line), a new picture asked for."""
    fbo, STATE["fbo"] = STATE["fbo"], None
    STATE["render"] = core.RENDER_DIRECT
    STATE["render_said"] = "direct (the fbo fallback failed: %s)" % exc  # no-tr
    warn("Flat mode: the fbo fallback failed (%s): drawing directly from now on" % exc)
    if fbo is not None:
        fbo.abandon()
    try:
        screen = STATE["screen"]
        if screen is not None:
            screen.update()
    except Exception:
        pass


def _screen_pixels():
    """The flat screen's size in pixels (Qt's framebuffer), (0, 0) when unknown."""
    try:
        screen = STATE["screen"]
        ratio = screen.devicePixelRatio()
        return int(screen.width() * ratio), int(screen.height() * ratio)
    except Exception:
        return 0, 0


def screen_context():
    """The flat screen's OpenGL context (None before it made one): the one Coin may draw in."""
    screen = STATE["screen"]
    try:
        return screen.context() if screen is not None else None
    except Exception:
        return None


def _paint():
    """The flat screen's paintGL: the design in front, drawn by its 3D view's render manager
    (camera, headlight, background, FreeCAD's render action: selection highlighting)."""
    try:
        view = STATE["view"]
        if view is None:
            return
        if STATE["gl4es_needed"] and STATE["gl4es"] is None:
            return  # (Android without gl4es started: Coin's first GL call would crash the app)
        manager = view.getViewer().getSoRenderManager()
        fbo = STATE["fbo"] if STATE["gl4es"] is not None else None
        if fbo is not None:
            try:
                fbo.begin(_screen_pixels())
            except Exception as exc:
                _fbo_failed(exc)
                fbo = None
        with _on_top_layer():
            manager.render(True, True)
        if STATE["gl4es"] is not None:
            STATE["gl4es"].gl4es_pre_swap()  # (gl4es' held glBegin/glEnd and glBitmap batches: drawn now)
        if fbo is not None:
            try:
                fbo.end()
            except Exception as exc:
                _fbo_failed(exc)
        STATE["paints"] = STATE.get("paints", 0) + 1
    except Exception as exc:
        _warn_once("drawing the design", exc)  # no-tr


# Fission's on-top layer (drag arrows, angle discs, Create Sketch's plane squares: handle_look's
# top_root) in this part of the depth buffer, in front of the design (which uses all of it)
ON_TOP_RANGE = (0.0, 0.001)


def _on_top_layer():
    """FreeCAD's on-top flag set while the flat screen draws (vr_scene's _OnTopFlag, as VR does):
    the render manager has no on-top pass of its own, so FreeCAD's So3DAnnotation layer (Fission's
    drag arrows, angle discs, Create Sketch's plane squares) only queued itself for a pass that
    never came, and was never drawn on a phone (2026-12-15). With the flag set it is drawn where
    it is; handle_look's on_top nodes keep it in front (set_flat_on_top at the start)."""
    try:
        from . import vr_scene

        return vr_scene._on_top_flag().on()
    except Exception as exc:
        _warn_once("the on-top layer", exc)  # no-tr
        import contextlib

        return contextlib.nullcontext()


def _make_screen(main):
    from .compat import QtCore

    screen = _Screen.make(main)
    screen.setObjectName(SCREEN_NAME)
    screen.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)  # (touches reach the 3D view)
    screen.setFocusPolicy(QtCore.Qt.NoFocus)
    screen.hide()
    screen.destroyed.connect(_screen_destroyed)
    STATE["screen"] = screen
    return screen


def _screen_destroyed(*_args):
    STATE["screen"] = None
    STATE["host"] = None
    if STATE["quitting"] or not _main_visible():
        return  # (Fission is closing: the main window goes, the screen with it)
    STATE["screen_lost"] = True
    warn("Flat mode: the flat screen was deleted with a 3D view; designs are no longer drawn in this "
         "run (a second OpenGL context is never made: restart Fission)")


def _main_visible():
    try:
        main = STATE.get("main")
        return main is not None and main.isVisible()
    except Exception:
        return False


def _active_3d_view():
    """(view, its OpenGL widget) of the design in front, or (None, None)."""
    import FreeCADGui as Gui

    view = Gui.activeView()
    if view is None or not hasattr(view, "graphicsView") or not hasattr(view, "getViewer"):
        return None, None
    gl = view.graphicsView().viewport()
    return (view, gl) if gl is not None else (None, None)


def _fit_screen():
    screen, host = STATE["screen"], STATE["host"]
    if screen is not None and host is not None:
        screen.setGeometry(host.rect())


def _park():
    """The screen leaves the view it sat in (hidden, in the main window: same window, same
    context)."""
    screen = STATE["screen"]
    _unwatch()
    STATE["host"] = None
    STATE["view"] = None
    if screen is None:
        return
    import FreeCADGui as Gui

    screen.hide()
    main = Gui.getMainWindow()
    if main is not None and screen.parentWidget() is not main:
        screen.setParent(main)


def _unwatch():
    sensors, STATE["sensors"] = STATE["sensors"], []
    for sensor in sensors:
        try:
            sensor.detach()
        except Exception:
            pass


def _changed(_data, _sensor):
    """A Coin sensor: the design or its camera changed: a new picture."""
    try:
        screen = STATE["screen"]
        if screen is not None and STATE["host"] is not None:
            screen.update()
    except Exception as exc:
        _warn_once("a change of the design", exc)  # no-tr


def _watch(view):
    from pivy import coin

    manager = view.getViewer().getSoRenderManager()
    for node in (manager.getSceneGraph(), manager.getCamera()):
        if node is None:
            continue
        sensor = coin.SoNodeSensor(_changed, None)
        sensor.attach(node)
        STATE["sensors"].append(sensor)


def follow():
    """The screen sits in the 3D view of the design in front (moved there when another one came
    in front), or is parked when the design in front has no 3D view. Never raises."""
    try:
        screen = STATE["screen"]
        if screen is None or STATE["quitting"]:
            return
        view, gl = _active_3d_view()
        if gl is not None and not gl.isVisible():
            view, gl = None, None
        if gl is STATE["host"]:
            return
        _park()
        if gl is None:
            return
        screen.setParent(gl)
        STATE["host"], STATE["view"] = gl, view
        _fit_screen()
        screen.lower()  # (under the view's own overlays: the ViewCube)
        screen.show()
        _watch(view)
        STATE["handovers"] += 1
        screen.update()
        _memory("a design in front")  # no-tr
    except Exception as exc:
        _warn_once("following the design in front", exc)  # no-tr


def _touch(main):
    """Phone and tablet gestures (touch_input: tap selects, one finger orbits, two fingers pan,
    pinch zooms, a long press opens the marking menu, finger scrolling in panels, a bigger pick
    radius). Never raises."""
    try:
        from . import touch_input

        STATE["touch"] = touch_input.install(main)
        if not STATE["touch"]:
            log("Flat mode: touch gestures are off (this Qt has no touch support)")
    except Exception as exc:
        _warn_once("the touch controls", exc)  # no-tr


def _memory(when):
    """How much memory the app uses now (memory_note: the log and memory.txt). Never raises."""
    try:
        from . import memory_note

        memory_note.note(when)
    except Exception as exc:
        _warn_once("writing down memory", exc)  # no-tr


def _full_screen():
    """The main window full screen (FreeCAD shows it maximized or as it was last: after its own
    show, once more; a few times at most, so a person's own choice later stays)."""
    try:
        main = STATE.get("main")
        if main is None or STATE["full_screen"] >= FULL_SCREEN_TRIES or STATE["quitting"]:
            return
        if not main.isFullScreen():
            STATE["full_screen"] += 1
            main.showFullScreen()
        screen = screens.of(main)
        geometry = screen.availableGeometry() if screen is not None else main.geometry()
        # (Android's own size first, the screen's shorter side in dp: Qt's pixels are not dp any more
        #  once an interface size is chosen; a 60 % phone looked like a tablet)
        said = str(os.environ.get("F180_SCREEN_DP", "") or "").strip()
        kind = (core.screen_kind(int(said), int(said)) if said.isdigit() and int(said) > 0
                else core.screen_kind(geometry.width(), geometry.height()))
        if kind != STATE["kind"]:
            STATE["kind"] = kind
            log("Flat mode: full screen on a %s (%d x %d device-independent pixels)"
                % (kind, geometry.width(), geometry.height()))
    except Exception as exc:
        _warn_once("full screen", exc)  # no-tr


def _soon_full_screen():
    try:
        from .compat import QtCore

        QtCore.QTimer.singleShot(0, _full_screen)
    except Exception as exc:
        _warn_once("full screen", exc)  # no-tr


def _soon_follow(*_args):
    try:
        from .compat import QtCore

        QtCore.QTimer.singleShot(0, follow)
    except Exception as exc:
        _warn_once("following a design switch", exc)  # no-tr


def _guard_scenes():
    from . import quest_gl

    quest_gl.guard_views()


def _tick():
    try:
        STATE["ticks"] += 1
        follow()
        if STATE["ticks"] % 3 == 1:
            _guard_scenes()  # (a design opened since: the OpenGL guard on its scene too)
    except Exception as exc:
        _warn_once("the watch", exc)  # no-tr


def _start():
    """Once FreeCAD runs: the main window full screen, the flat screen made and put in the design
    in front, the watch, the status screen hidden. Never raises."""
    try:
        if STATE["started"] or STATE["quitting"]:
            return
        STATE["started"] = True
        from .compat import QtCore
        import FreeCADGui as Gui

        main = Gui.getMainWindow()
        STATE["main"] = main
    except Exception as exc:
        _warn_once("starting", exc)
        return
    from . import quest_mode_core as qcore

    def watch():
        timer = QtCore.QTimer()
        timer.setInterval(FOLLOW_MS)
        timer.timeout.connect(_tick)
        timer.start()
        STATE["follow"] = timer
        from .compat import QtWidgets

        for mdi in main.findChildren(QtWidgets.QMdiArea):  # (a design switch: followed at once)
            mdi.subWindowActivated.connect(_soon_follow)

    steps = [
        ("full screen", _full_screen),  # no-tr
        ("the flat screen", lambda: _make_screen(main)),  # no-tr
        ("the design in front", follow),  # no-tr
        ("the watch", watch),  # no-tr
        ("the OpenGL guard", _guard_scenes),  # no-tr
        ("the touch controls", lambda: _touch(main)),  # no-tr
        ("the status screen hidden", hide_status_screen),  # no-tr
        ("memory written down", lambda: _memory("window up")),  # no-tr
        ("the screen's size written down", _say_size),  # no-tr
    ]
    STATE["start_steps"] = qcore.run_steps(steps, lambda name, exc: _warn_once("starting: %s" % name, exc))  # no-tr


def _say_size():
    """One log line: the screen in pixels, the system's pixel ratio and the interface size this run
    uses (Preferences > General > Interface size, fission180/interface_scale.py), so a phone's log
    shows whether a chosen size reached Qt."""
    from .compat import QtWidgets
    import FreeCAD as App

    from . import interface_scale

    screen = QtWidgets.QApplication.primaryScreen()
    ratio = screen.devicePixelRatio()
    size = screen.size()
    chosen = App.ParamGet(interface_scale.PARAMS).GetString(interface_scale.KEY, interface_scale.DEFAULT)
    log("Flat mode: the screen is %d x %d pixels, %d x %d for Qt (pixel ratio %.3g); interface size %s %%, "
        "Qt's scale factor %s"
        % (round(size.width() * ratio), round(size.height() * ratio), size.width(), size.height(), ratio,
           chosen, os.environ.get("QT_SCALE_FACTOR") or "none (1)"))


# -- Android's Back key -------------------------------------------------------------------------------
def _busy():
    """A command runs: a task panel is open, or a design is in edit (a sketch)."""
    import FreeCADGui as Gui

    try:
        if Gui.Control.activeDialog():
            return True
    except Exception:
        pass
    try:
        gdoc = Gui.ActiveDocument
        return gdoc is not None and gdoc.getInEdit() is not None
    except Exception:
        return False


def _open_dialog():
    """The dialog a person sees in front (a modal one first), or None."""
    from .compat import QtWidgets
    import FreeCADGui as Gui

    app = QtWidgets.QApplication
    modal = app.activeModalWidget()
    if modal is not None and modal.isVisible():
        return modal
    main = Gui.getMainWindow()
    active = app.activeWindow()
    if active is not None and active is not main and active.isVisible() and isinstance(active, QtWidgets.QDialog):
        return active
    for widget in app.topLevelWidgets():
        # (the type first: Qt can hand over a layout item's Python object, layout_items.py)
        if isinstance(widget, QtWidgets.QDialog) and widget is not main and widget.isVisible():
            return widget
    return None


def _send_escape():
    from .compat import QtCore, QtGui, QtWidgets

    target = QtWidgets.QApplication.focusWidget()
    if target is None:
        _view, target = _active_3d_view()
    if target is None:
        import FreeCADGui as Gui

        target = Gui.getMainWindow()
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(target, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))


def _overlay_menu():
    """The right-click menu shown inside the main window (a child, not a popup: marking_menu's
    overlay), or None."""
    try:
        from . import marking_menu

        return marking_menu.open_overlay()
    except Exception:
        return None


def back_pressed(now=None):
    """Android's Back key (flat_mode_core.BackKey): the action taken. Never raises."""
    try:
        from .compat import QtWidgets
        import FreeCADGui as Gui

        popup = QtWidgets.QApplication.activePopupWidget() or _overlay_menu()
        dialog = _open_dialog() if popup is None else None
        busy = _busy() if popup is None and dialog is None else False
        now = STATE["clock"]() if now is None else now
        action = STATE["back"].press(now, popup is not None, dialog is not None, busy)
        if action == core.CLOSE_POPUP:
            popup.close()
        elif action == core.CLOSE_DIALOG:
            if isinstance(dialog, QtWidgets.QDialog):
                dialog.reject()
            else:
                dialog.close()
        elif action == core.ESCAPE:
            _send_escape()
        elif action == core.HINT_QUIT:
            from . import commands

            commands.tell(core.HINT_TEXT)
        elif action == core.QUIT:
            log("Flat mode: Back pressed twice: quitting (FreeCAD asks about unsaved designs)")
            main = Gui.getMainWindow()
            if main is not None:
                main.close()
        return action
    except Exception as exc:
        _warn_once("the Back key", exc)  # no-tr
        return None


# -- the app shell's status screen --------------------------------------------------------------------
def hide_status_screen():
    """HOOK for the app shell: FissionActivity's no-VR status screen goes once Fission's window is
    up. PySide has no Java bridge on Android, so the shell provides a native function
    f180_status_screen_hide() (void, no arguments) in one of its libraries; it is looked for in
    the app's native libraries already loaded. What was found is in STATE["status_screen"]."""
    import ctypes

    folder = os.environ.get("F180_NATIVE_LIBS", "")
    found = "no native hook %s (the app shell has none yet)" % STATUS_SCREEN_SYMBOL  # no-tr
    try:  # (the app shell's status screen: quest_android, through the app's _f180android module)
        from . import quest_android

        bridge = quest_android.window_up()
        if bridge is not None:
            found, folder = "hidden (quest_android: %s)" % bridge, ""  # no-tr
    except Exception as exc:
        _warn_once("hiding the status screen", exc)  # no-tr
    if folder:
        paths = []
        try:
            with open("/proc/self/maps", "r", encoding="utf-8") as maps:
                for line in maps:
                    path = line.split()[-1] if line.strip() else ""
                    if path.startswith(folder) and path.endswith(".so") and path not in paths:
                        paths.append(path)
        except Exception:
            paths = []
        for path in paths:
            try:
                function = getattr(ctypes.CDLL(path), STATUS_SCREEN_SYMBOL)
            except Exception:
                continue
            function.restype, function.argtypes = None, []
            function()
            found = "hidden (%s in %s)" % (STATUS_SCREEN_SYMBOL, os.path.basename(path))  # no-tr
            break
    STATE["status_screen"] = found
    log("Flat mode: the app shell's status screen: %s" % found)
    _write_state()
    return found


def _write_state():
    """display-state.txt in the results folder (next to the shell's install-status.txt): what
    this start chose and why, for `adb pull` and for the shell (a second way to know the window
    is up). Never raises."""
    folder = os.environ.get("F180_RESULTS_DIR", "")
    if not folder:
        return
    try:
        with open(os.path.join(folder, STATE_FILE), "w", encoding="utf-8") as handle:
            handle.write("%s: window up (%s)\n" % (STATE["display"], STATE["reason"]))  # no-tr
    except Exception as exc:
        _warn_once("writing %s" % STATE_FILE, exc)  # no-tr


# -- quitting -----------------------------------------------------------------------------------------
def _quitting():
    try:
        STATE["quitting"] = True
        timer, STATE["follow"] = STATE.get("follow"), None
        if timer is not None:
            timer.stop()
        _unwatch()
        hook, STATE["hook"] = STATE.get("hook"), None
        if hook is not None:
            from .compat import QtWidgets

            app = QtWidgets.QApplication.instance()
            if app is not None:
                app.removeEventFilter(hook)
        from . import quest_gl

        quest_gl.remove()
    except Exception as exc:
        _warn_once("quitting", exc)


def status():
    """What flat mode did (tests, diagnostics)."""
    screen = STATE["screen"]
    return {
        "display": STATE["display"],
        "reason": STATE["reason"],
        "headset": STATE["headset"],
        "probe": STATE["probe"],
        "quiet_views": STATE["quiet_views"],
        "handovers": STATE["handovers"],
        "paints": STATE.get("paints", 0),
        "initialized": STATE.get("initialized", 0),
        "screen": screen is not None,
        "screen_lost": STATE["screen_lost"],
        "host": STATE["host"] is not None,
        "vr_refused": STATE["vr_refused"],
        "backs": list(STATE["back"].presses),
        "kind": STATE["kind"],
        "status_screen": STATE["status_screen"],
        "gl4es": STATE["gl4es_said"],
        "render": STATE["render_said"],
        "steps": STATE["steps"],
        "start_steps": STATE.get("start_steps"),
    }
