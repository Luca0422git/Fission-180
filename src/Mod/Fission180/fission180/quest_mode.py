# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quest mode: Fission running ON a Meta Quest (Android), where VR is the only screen (the
Quest-native plan's W5, docs/superpowers/plans/2026-12-14-quest-native.md; what it does and why:
docs/fission180/quest-native/quest-mode.md; Qt's side: docs/fission180/quest-native/qt-on-quest.md
sections 4.3, 4.5, 6 and 11 rows 5, 6, 8). On a PC nothing here does anything: every entry point
returns at once unless quest_mode_core.mode() says Quest (Android's sys.getandroidapilevel, or a
PC test's FISSION180_TEST_QUEST_MODE).

At start (Init.py, at_init, before any workbench's InitGui.py runs):
- FreeCAD's BIM and Draft workbenches (and Tux, which loads BIM's icons) do not run their
  start-up code (about 200 MiB of icon source at every start: efficiency/startup.md E1-01,
  E1-05; their importers still load when used);
- numpy's OpenBLAS starts one thread (E1-07); FreeCAD's splash screen is off (a window nobody
  can see).

At window start (InitGui.py, at_gui_init, before FreeCAD shows its main window):
- every top-level window is WA_DontShowOnScreen: the main window now, every later one (dialogs,
  menus, messages, drop-down lists) as it is shown, through one application-wide event filter.
  Qt lays them out and paints them into memory as usual, never on a screen; VR's panels show
  them (QWidget.grab) and click through them;
- Qt's own on-screen keyboard is off (QApplication.autoSipEnabled): the Android phone keyboard
  does not belong in VR; VR's keyboard (vr_keyboard.py) types instead;
- the desktop 3D view never draws and never makes an OpenGL context, so only VR's own context
  ever runs Coin (gl4es' one-context rule, qt-on-quest.md 5.4): each QOpenGLWidget gets
  setUpdatesEnabled(False) (Qt then never sends it a paint event: QWidget.update / repaint
  return at once, the repaint manager skips it, so FreeCAD's QuarterWidget.paintEvent, the only
  place it draws, never runs), and the Show and Resize events in which Qt would make its context
  never reach it (_gl_event). Not a 0 x 0 size: VR's laser drives the 3D view with mouse events
  at the pixel under the laser (vr_pointer.py), which needs the view's real size. The frame each
  3D view sits in (its QMdiSubWindow: the view, its stack, its viewer) gets its updates off too
  (quiet_view_frame): VR draws the design itself and never shows that frame;
- Fission is the workbench FreeCAD opens in (start_in), Qt's own file dialogs are used;
- when the application is asked to quit, FreeCAD's main window is closed first, its own way (Qt
  closes only windows that are on a screen: _quit_asked);
- a pop-up that closes lets the keyboard focus go (Qt gives it back only to an active window,
  and none ever is on the Quest: _popup_hidden);
- a message box that closes is no longer QApplication.activeModalWidget() (Qt's off-screen
  message box hide skips that step: _modal_hidden);
- one OpenGL context, VR's (quest_gl.py): FreeCAD's save thumbnail (set off in at_init), the
  Neon self-tests and every off-screen picture of the 3D view (Capture Image, the AI's
  screenshot, Export Everything's picture, videos, simulation pictures) are off with a plain
  sentence; the report's OpenGL line is read through VR's context; a guard on each design's
  scene logs once if Coin ever draws it in another context.
Each of these is a step of its own (quest_mode_core.run_steps): one that raises is told and the
rest still run; VR's start is scheduled first and no window goes off the screen unless it was.

Once FreeCAD runs (a moment after Fission's own start):
- VR starts by itself (FISSION180_TEST_QUEST_MODE=fake: once the test gave vr_view.XR_MODULE
  its pretend headset and called try_start), with no design in front too (an empty world until
  one is opened from the ≡ menu), showing every window as a panel although each is off the
  screen (vr_windows' OFF_SCREEN_SHOWN). It is VR-only: the VR command, View's VR button, Esc in
  View and Close VR do not end it (one report line says why); a problem starting it goes to the
  report view, never into a box nobody can see. When VR ends without Fission quitting (the
  headset left), it is started again (at once after a long session, later after repeated
  failures: quest_mode_core.Restarts);
- VR's text keyboard (vr_keyboard.py) is one of VR's layers;
- the parts of the main window VR never shows (the ribbon bar, the status bar, the navigation
  bar, the resize grips: quest_mode_core.UNSEEN_PARTS) get their updates off, so Qt no longer
  paints them into memory on every change for nobody (efficiency/qt-ui.md E8-06); looked for
  again once the start has settled. What VR shows keeps painting: the browser, the timeline,
  the task panel, and the ribbon's drop-down menus, windows of their own (quiet_unseen_parts);
- once Fission's start has settled, Python's cache of source lines is emptied (E1-01: PySide's
  import check fills it; a later traceback reads the file again);
- every second, the OpenGL guard is put on the scene of any design opened since (quest_gl).

Never lets an exception out of a timer or handler: one report line, Fission goes on.
"""

import os
import time

from . import log, warn
from . import quest_mode_core as core

WATCH_MS = 1000  # how often Quest mode looks whether VR still runs
SETTLE_POLL_MS = 250  # how often it looks whether Fission's start has settled (to empty the cache)
SETTLE_MAX_POLLS = 240  # (a minute: then it empties the cache anyway)
SPLASH = ("User parameter:BaseApp/Preferences/General", "ShowSplasher")

STATE = {
    "mode": None,  # quest_mode_core.mode() (None: a PC)
    "checked": False,
    "hook": None,  # the application-wide event filter (_WindowHook)
    "off_screen": 0,  # windows made WA_DontShowOnScreen
    "quiet_views": 0,  # OpenGL widgets with their updates switched off
    "quiet_parts": 0,  # widgets VR never shows with their updates switched off (E8-06)
    "unseen_found": (),  # the kinds of quest_mode_core.UNSEEN_PARTS found so far
    "restarts": None,  # quest_mode_core.Restarts
    "watch": None,  # the WATCH_MS timer
    "launched": False,
    "quitting": False,
    "guarded": [],  # the ways out of VR guarded ("toggle", "close", "escape", "tell")
    "refused": [],  # the ways out refused (why), in order (tests)
    "told": set(),  # VR start problems already reported
    "cache_freed": None,  # (files, characters) emptied from linecache
    "focus_freed": 0,  # pop-ups hidden with the keyboard focus still in them (_popup_hidden)
    "modal_freed": 0,  # closed message boxes taken off Qt's list of modal windows (_modal_hidden)
    "gui_steps": None,  # quest_mode_core.run_steps' result at window start
    "launch_steps": None,  # ... and when VR was launched
    "warned": set(),
}


def _warn_once(what, exc):
    key = "%s: %s" % (what, exc)
    if key in STATE["warned"]:
        return
    STATE["warned"].add(key)
    warn("Quest mode: %s" % key)


def mode():
    """quest_mode_core.mode(), read once."""
    if not STATE["checked"]:
        STATE["mode"] = core.mode()
        STATE["checked"] = True
    return STATE["mode"]


def active():
    """True when Fission runs on the Quest (or a PC test asked for Quest mode)."""
    return mode() is not None


# -- Init.py: before any workbench's start-up ------------------------------------------------------
def at_init():
    """From Init.py. On the Quest: the start-up settings above. True when Quest mode is on."""
    try:
        if not active():
            return False
        import FreeCAD as App

        for name, value in core.env_to_set(os.environ):
            os.environ[name] = value
        App.ConfigSet("DisabledAddons", core.disabled_addons(App.ConfigGet("DisabledAddons")))
        App.ParamGet(SPLASH[0]).SetBool(SPLASH[1], False)
        log("Quest mode: %s. VR is the only screen; the start-up code of FreeCAD's %s is not run"
            % (core.describe(mode()), ", ".join(core.SKIPPED_GUI_ADDONS)))
        try:
            from . import quest_gl

            quest_gl.at_init()  # (FreeCAD's save thumbnail off: one OpenGL context, VR's)
        except Exception as exc:
            _warn_once("the save thumbnail", exc)
        return True
    except Exception as exc:
        _warn_once("at start", exc)
        return False


# -- InitGui.py: before FreeCAD shows its main window ---------------------------------------------
def _qt():
    from .compat import QtCore, QtWidgets

    return QtCore, QtWidgets


class _Hook:
    """Builds the application-wide event filter lazily (Qt is not loaded by Init.py)."""

    cls = None

    @classmethod
    def make(cls):
        if cls.cls is None:
            QtCore, _QtWidgets = _qt()
            show, resize, quit_event = QtCore.QEvent.Show, QtCore.QEvent.Resize, QtCore.QEvent.Quit
            hide, popup, non_modal = QtCore.QEvent.Hide, QtCore.Qt.Popup, QtCore.Qt.NonModal
            application = QtCore.QCoreApplication

            class WindowHook(QtCore.QObject):
                """A window shown goes off the screen; an OpenGL widget never makes its OpenGL
                context (_gl_event); a pop-up hidden does not keep the keyboard focus
                (_popup_hidden); a message box closed is no longer Qt's modal window
                (_modal_hidden); the application asked to quit: FreeCAD's main window closes
                first (_quit_asked). Every other event goes on untouched. (An application-wide
                filter sees each event before the widget's own filters and handlers.)"""

                def eventFilter(self, obj, event):
                    try:
                        kind = event.type()
                        if kind == show or kind == resize:
                            if obj.isWidgetType():
                                if obj.inherits("QOpenGLWidget"):
                                    return _gl_event(obj, kind == show)
                                if kind == show and obj.isWindow():
                                    _off_screen(obj)
                        elif kind == hide:
                            if obj.isWidgetType() and obj.isWindow():
                                if obj.windowType() == popup:
                                    _popup_hidden(obj)
                                elif obj.windowModality() != non_modal:
                                    _modal_hidden(obj)
                        elif kind == quit_event and isinstance(obj, application):
                            return _quit_asked()
                    except Exception as exc:
                        _warn_once("a window shown", exc)
                    return False

            cls.cls = WindowHook
        return cls.cls()


def _off_screen(widget):
    """WA_DontShowOnScreen on a window: laid out and painted as usual, never on a screen."""
    QtCore, _QtWidgets = _qt()
    if widget is None or widget.testAttribute(QtCore.Qt.WA_DontShowOnScreen):
        return False
    widget.setAttribute(QtCore.Qt.WA_DontShowOnScreen, True)
    STATE["off_screen"] += 1
    return True


def _popup_hidden(popup):
    """A pop-up (a menu, a combo box's list) was hidden. Qt gave it the keyboard focus when it
    opened (a pop-up counts as active) and, when it closes, gives the focus back only to the
    active window: on the Quest none is ever active (no window is on a screen), so the focus
    stayed in the hidden pop-up, and VR's number pad, which looks for the window the laser
    clicked only while no widget has the focus (vr_keypad.focus_field), never came for a
    number field after the first drop-down list (seen in quest_mode_gui.py, step G). The focus
    is let go here instead: no widget has it, as with no active window. True when it was."""
    _QtCore, QtWidgets = _qt()
    focus = QtWidgets.QApplication.focusWidget()
    if focus is None or not (focus is popup or popup.isAncestorOf(focus)):
        return False
    other = QtWidgets.QApplication.activePopupWidget()
    if other is not None and other is not popup:
        return False  # (a menu above it still open: Qt's own focus handling holds)
    focus.clearFocus()
    STATE["focus_freed"] += 1
    return True


# QGuiApplicationPrivate::hideModalWindow(QWindow *), exported by Qt's Gui library (GCC / Clang:
# Linux, Android; Quest mode never runs on Windows)
HIDE_MODAL_WINDOW = "_ZN22QGuiApplicationPrivate15hideModalWindowEP7QWindow"
QT_GUI_NAMES = ("libQt6Gui_arm64-v8a.so", "libQt6Gui.so.6", "libQt6Gui.so")
_QT_GUI = {}  # "hide_modal": the ctypes function, or None (looked for once)


def _modal_hidden(window):
    """A modal window (a dialog, a message box) was hidden. Qt keeps a list of the modal windows
    shown (QApplication.activeModalWidget() is its first): an off-screen window
    (WA_DontShowOnScreen) goes on it when shown and comes off when hidden, if it is still off the
    screen at that moment (qtbase v6.8.3 src/widgets/kernel/qwidget.cpp:8106-8117, 8239-8249). A
    QMessageBox is not: Qt 6.8 sets its WA_DontShowOnScreen back to "a native dialog is in use"
    (no) at every show and every hide (src/widgets/dialogs/qmessagebox.cpp:1673), before the hide
    reaches that list. On show the hook puts the attribute back in the Show event, which comes
    before Qt shows the window, so the box went on the list off the screen; on hide nothing comes
    in between, so the hide took the on-screen way, which takes a window off the list only when
    its QWindow was visible (src/gui/kernel/qwindow.cpp:352-358, 404-408); off the screen it
    never was. The closed box stayed QApplication.activeModalWidget() for the rest of the session
    (the AI refused to act, Esc in View, the VR keyboard's dialog field, measure, animation all
    saw a dialog nobody could see). Here the step Qt skipped is done, the same call its
    off-screen hide makes (QGuiApplicationPrivate::hideModalWindow): no event, nothing shown.
    A window whose attribute is still on was taken off by Qt itself and is left alone. True when
    it was taken off now."""
    QtCore, _QtWidgets = _qt()
    if window.isVisible() or window.testAttribute(QtCore.Qt.WA_DontShowOnScreen):
        return False
    handle = window.windowHandle()
    hide_modal = _hide_modal_window() if handle is not None else None
    if hide_modal is None:
        return False
    import shiboken6

    hide_modal(shiboken6.getCppPointer(handle)[0])
    STATE["modal_freed"] += 1
    return True


def _hide_modal_window():
    """Qt's QGuiApplicationPrivate::hideModalWindow from the Qt Gui library already loaded
    (ctypes), or None (said once in the report view; a closed message box then stays Qt's modal
    window, as before)."""
    if "hide_modal" in _QT_GUI:
        return _QT_GUI["hide_modal"]
    _QT_GUI["hide_modal"] = None
    import ctypes

    for library in _qt_gui_libraries(ctypes):
        function = getattr(library, HIDE_MODAL_WINDOW, None)
        if function is not None:
            function.restype = None
            function.argtypes = [ctypes.c_void_p]
            _QT_GUI["hide_modal"] = function
            return function
    _warn_once("a closed message box", "Qt's hideModalWindow was not found (it stays Qt's modal window)")
    return None


def _qt_gui_libraries(ctypes):
    """The program (its libraries' exported names), then Qt's Gui library by its names, then by
    the path it was loaded from (/proc/self/maps)."""
    for name in (None,) + QT_GUI_NAMES + ("/proc/self/maps",):
        paths = [name]
        if name == "/proc/self/maps":
            paths = []
            try:
                with open(name) as maps:
                    for line in maps:
                        parts = line.split(None, 5)
                        path = parts[5].strip() if len(parts) == 6 else ""
                        if os.path.basename(path).startswith("libQt6Gui") and path not in paths:
                            paths.append(path)
            except OSError:
                continue
        for path in paths:
            try:
                yield ctypes.CDLL(path)
            except OSError:
                continue


def quiet_view(widget):
    """A 3D view's drawing widget (a QOpenGLWidget) never draws: its updates off (see the
    module's text). True when it was switched off now."""
    if widget is None or not widget.updatesEnabled():
        return False
    widget.setUpdatesEnabled(False)
    STATE["quiet_views"] += 1
    return True


def quiet_view_frame(widget):
    """The frame a 3D view's drawing widget sits in (quest_mode_core.view_frame: its
    QMdiSubWindow, with the view, its stack and its viewer inside) gets its updates off too: VR
    draws the design itself and never shows this frame, yet Qt repainted it on every change of
    the design (efficiency/qt-ui.md E8-06's verification: 4 widgets of about 1.2 million pixels
    each), and the navigation bar, a resize grip and the empty task panel over it with it. Mouse
    events still reach the view (VR's laser). A view in a window of its own is left alone (VR
    may show a window). True when it was switched off now; never raises (a Show event of the
    drawing widget must still be kept from it: _gl_event)."""
    try:
        frame = core.view_frame(widget)
        if frame is None or not frame.updatesEnabled():
            return False
        frame.setUpdatesEnabled(False)
        STATE["quiet_parts"] += 1
        return True
    except Exception as exc:
        _warn_once("the 3D view's frame", exc)
        return False


def _unseen_parts(main):
    """{kind: [widgets]} of the parts of the main window VR never shows (quest_mode_core.
    UNSEEN_PARTS) that exist now, each looked for among its parent's own children only (no
    search through the whole window): the ribbon's tool bar, FreeCAD's status bar (hidden in
    Fission, as in Fusion), the navigation bar on the 3D views' area, the resize grips."""
    QtCore, QtWidgets = _qt()
    own = QtCore.Qt.FindDirectChildrenOnly
    area = main.centralWidget()  # (FreeCAD's 3D views' area: the navigation bar sits on it)
    return {
        "the ribbon bar": main.findChildren(QtWidgets.QToolBar, core.RIBBON_BAR, own),
        # (no name: an empty one finds only widgets with an empty name, and FreeCAD's is named)
        "the status bar": main.findChildren(QtWidgets.QStatusBar, options=own),
        "the navigation bar": area.findChildren(QtWidgets.QWidget, core.NAV_BAR, own) if area is not None else [],
        "the resize grips": main.findChildren(QtWidgets.QWidget, core.RESIZE_GRIP, own),
    }


def quiet_unseen_parts():
    """The parts of the main window VR never shows get their updates off (see the module's
    text): on the Quest Qt painted them into memory for nobody, the navigation bar and its
    buttons and a resize grip on every change of the design, the ribbon and the grips 43-51
    times on each ribbon tab switch, with the navigation bar 72-74 times on each workspace switch
    (84-90 with the 3D view's frame: quiet_view_frame; efficiency/qt-ui.md E8-06). A child made later
    in one of them (a ribbon tab built again) has its updates off too; a drop-down menu made
    later is a window of its own and keeps them on (qwidget.cpp setParent). VR shows none of
    them: the browser, the timeline and the task panel are not among them. The number of parts
    switched off now (0: already off, or none there yet)."""
    import FreeCADGui as Gui

    main = Gui.getMainWindow()
    if main is None:
        return 0
    count = 0
    found = set(STATE["unseen_found"])
    for kind, widgets in _unseen_parts(main).items():
        for widget in widgets:
            found.add(kind)
            if widget.updatesEnabled():
                widget.setUpdatesEnabled(False)
                count += 1
    STATE["unseen_found"] = tuple(kind for kind in core.UNSEEN_PARTS if kind in found)
    STATE["quiet_parts"] += count
    return count


def _quit_asked():
    """The application is asked to quit (FreeCAD's Exit, the test's end; on Android the
    launcher's, if it quits this way). Qt then closes only the windows that are on a screen
    (QApplicationPrivate::tryCloseAllWidgetWindows and QApplication::event(Quit) skip
    WA_DontShowOnScreen ones, qtbase v6.8.3 src/widgets/kernel/qapplication.cpp:1599-1600,
    1681-1682): FreeCAD's main window would never be closed (no "save changes?", no window
    layout kept) and be torn down while still open at the end (a crash, seen in this sandbox).
    So it is closed here first, FreeCAD's own way (a question about an unsaved design is a panel
    in VR, which still runs). True: the quit is refused (a design was not let go)."""
    import FreeCADGui as Gui

    main = Gui.getMainWindow()
    if main is None or not main.isVisible():
        return False
    if main.close():
        STATE["quitting"] = True
        return False
    log("Quest mode: quitting was cancelled (a design is still open)")
    return True


def _gl_event(widget, shown):
    """A QOpenGLWidget is shown or resized. Qt 6.8.3 makes such a widget's OpenGL context (and
    FreeCAD then runs its initializeGL and draws once) in its resizeEvent, in event(Show) when
    its window is composed with Qt's RHI (FreeCAD's main window always is: MainWindow.cpp makes a
    hidden OpenGL widget for that, and Qt then creates the RHI even off the screen) and in
    paintEvent (qtbase src/openglwidgets/qopenglwidget.cpp:1504, 1724, 1532; seen here with gdb).
    So its updates go off (no paint event ever) and its Show never reaches it; nor does its
    Resize, unless it is a scroll area's viewport (FreeCAD's 3D view): the scroll area takes that
    one itself (QAbstractScrollArea::viewportEvent: Coin's viewport size, which VR's laser needs)
    and never passes it to QOpenGLWidget::resizeEvent. True: the event is not delivered. On its
    Show (once a view is made), the frame it sits in is switched off too (quiet_view_frame)."""
    quiet_view(widget)
    if shown:
        quiet_view_frame(widget)
        return True
    parent = widget.parentWidget()
    return parent is None or not parent.inherits("QAbstractScrollArea")


def _hide_freecad_gl(main):
    """FreeCAD's hidden OpenGL widget (MainWindow.cpp: it makes Qt compose the window with
    OpenGL from the start): never shown here, so it never makes a context."""
    from PySide6 import QtOpenGLWidgets

    for gl in main.findChildren(QtOpenGLWidgets.QOpenGLWidget):
        if gl.parentWidget() is not None and gl.parentWidget().isWindow():
            quiet_view(gl)
            gl.hide()


def _windows_up_off_screen(app):
    for widget in app.topLevelWidgets():  # (anything already up: the splash on a PC test)
        if widget.isVisible():
            _off_screen(widget)


def _install_hook(app):
    hook = _Hook.make()
    app.installEventFilter(hook)
    STATE["hook"] = hook


def _open_in_fission():
    from . import start_in

    start_in.apply(True)  # (FreeCAD opens in Fission: there is nothing else on the Quest)


def _one_gl_context():
    from . import quest_gl

    quest_gl.install()


def at_gui_init():
    """From InitGui.py (the end of it). On the Quest: the window settings above, and VR's start
    once FreeCAD runs. Each step on its own (quest_mode_core.run_steps): one that raises is told
    in the report view and the others still run. VR's start is scheduled first, and no window
    goes off the screen unless it was (and the hook that closes an off-screen main window at
    quit is in): a failed step never leaves every window off the screen with no VR. True when
    Quest mode is on and VR's start is scheduled."""
    try:
        if not active():
            return False
        QtCore, QtWidgets = _qt()
        import FreeCADGui as Gui

        app = QtWidgets.QApplication.instance()
        if app is None:
            raise RuntimeError("no QApplication yet")
    except Exception as exc:
        _warn_once("at window start", exc)
        return False
    launch = "VR's start"
    hook = "the window hook"
    steps = [
        # after Fission's own start (InitGui.py scheduled it before this runs)
        (launch, lambda: QtCore.QTimer.singleShot(0, _launch)),
        ("the phone keyboard off", lambda: app.setAutoSipEnabled(False)),  # (VR has its own)
        ("Qt's own file dialogs", lambda: QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_DontUseNativeDialogs, True)),
        ("quitting cleanly", lambda: app.aboutToQuit.connect(_quitting)),
        (hook, lambda: _install_hook(app), launch),
        ("the main window off the screen", lambda: _off_screen(Gui.getMainWindow()), hook),
        ("FreeCAD's hidden OpenGL widget", lambda: _hide_freecad_gl(Gui.getMainWindow())),
        ("the windows already up off the screen", lambda: _windows_up_off_screen(app), hook),
        ("opening in Fission", _open_in_fission),
        ("one OpenGL context", _one_gl_context),
    ]
    result = core.run_steps(steps, lambda name, exc: _warn_once("at window start: %s" % name, exc))
    STATE["gui_steps"] = result
    if launch not in result["done"]:
        return False
    log("Quest mode: windows off the screen, the 3D view does not draw, VR starts by itself%s"
        % ("" if not result["failed"] and not result["skipped"]
           else " (not done: %s)" % ", ".join(result["failed"] + result["skipped"])))
    return True


# -- VR: started by itself, VR-only ---------------------------------------------------------------
def _vr():
    from . import vr_view

    return vr_view


def _refused(why):
    STATE["refused"].append(why)
    del STATE["refused"][:-50]
    log(core.exit_refused(why))


def _guard_exits(vr_view):
    """A person's ways out of VR do not end it (there is no desktop to go back to); start
    problems go to the report view only (a box would be a window nobody can see until VR runs).
    The headset leaving, a VR failure and Fission quitting still end it (vr_view.stop itself is
    left as it is)."""
    guarded = STATE["guarded"]
    if "toggle" not in guarded and callable(getattr(vr_view, "toggle", None)):
        original_toggle = vr_view.toggle

        def toggle(view=None):
            """Quest mode: the VR command and View's VR button start VR, never end it."""
            try:
                if vr_view.running() and not STATE["quitting"]:
                    _refused("toggle")
                    return True
            except Exception as exc:
                _warn_once("the VR command", exc)
            return original_toggle(view)

        toggle.__wrapped__ = original_toggle
        vr_view.toggle = toggle
        guarded.append("toggle")
    context = getattr(vr_view, "Context", None)
    if "close" not in guarded and callable(getattr(context, "close_vr", None)):
        original_close = context.close_vr

        def close_vr(self):
            """Quest mode: Close VR (the ≡ menu) does not end VR."""
            if STATE["quitting"]:
                return original_close(self)
            _refused("close")
            return None

        close_vr.__wrapped__ = original_close
        context.close_vr = close_vr
        guarded.append("close")
    try:
        from . import view_ui

        if "escape" not in guarded and callable(getattr(view_ui, "_vr_stop", None)):
            original_stop = view_ui._vr_stop

            def _vr_stop():
                """Quest mode: Esc in the View workspace leaves View, VR stays on."""
                if vr_view.running() and not STATE["quitting"]:
                    _refused("escape")
                    return None
                return original_stop()

            _vr_stop.__wrapped__ = original_stop
            view_ui._vr_stop = _vr_stop
            guarded.append("escape")
    except Exception as exc:
        _warn_once("Esc in View", exc)
    if "tell" not in guarded and callable(getattr(vr_view, "_tell", None)):
        original_tell = vr_view._tell

        def _tell(text):
            """Quest mode: a VR start problem goes to the report view, once per kind."""
            if text in STATE["told"]:
                return
            STATE["told"].add(text)
            warn("VR: %s" % text)

        _tell.__wrapped__ = original_tell
        vr_view._tell = _tell
        guarded.append("tell")
    missing = [name for name in ("toggle", "close", "escape", "tell") if name not in guarded]
    if missing:
        warn("Quest mode: VR's %s could not be guarded (vr_view / view_ui changed?)" % ", ".join(missing))


def _empty_start():
    vr_view = _vr()
    if hasattr(vr_view, "EMPTY_START"):
        vr_view.EMPTY_START = True  # (VR starts with no design in front: an empty world)
    else:
        warn("Quest mode: vr_view has no EMPTY_START: VR waits for a design to start")


def _all_windows_in_vr():
    from . import vr_windows

    if hasattr(vr_windows, "OFF_SCREEN_SHOWN"):
        vr_windows.OFF_SCREEN_SHOWN = True  # (every window is off the screen: VR shows them all)
    else:
        warn("Quest mode: vr_windows has no OFF_SCREEN_SHOWN: VR shows no dialogs")


def _keyboard_layer():
    layers = getattr(_vr(), "LAYER_MODULES", None)
    if isinstance(layers, list) and "vr_keyboard" not in layers:
        at = layers.index("vr_pointer") if "vr_pointer" in layers else len(layers)
        layers.insert(at, "vr_keyboard")  # (after the number pad: its fields come first)


def _prepare_steps():
    """VR made ready for the Quest, step by step (_launch runs them, each on its own)."""
    return [
        ("VR with no design in front", _empty_start),
        ("every window shown in VR", _all_windows_in_vr),
        ("VR's text keyboard", _keyboard_layer),
        ("VR's ways out guarded", lambda: _guard_exits(_vr())),
    ]


def _start_watch():
    QtCore, _QtWidgets = _qt()
    timer = QtCore.QTimer()
    timer.setInterval(WATCH_MS)
    timer.timeout.connect(_watch)
    timer.start()
    STATE["watch"] = timer


def _guard_scenes():
    from . import quest_gl

    quest_gl.guard_views()


def _launch():
    """Once FreeCAD runs: VR starts, a watch keeps it on, the source cache is emptied when the
    start has settled. Each step on its own (a VR hook that could not be set does not keep VR
    from starting, nor the watch from running). Never raises."""
    try:
        if STATE["launched"] or STATE["quitting"]:
            return
        STATE["launched"] = True
        STATE["restarts"] = core.Restarts()
    except Exception as exc:
        _warn_once("starting VR", exc)
        return
    steps = [(name, fn) for name, fn in _prepare_steps()] + [
        ("VR started", try_start),
        ("the watch", _start_watch),
        ("the OpenGL guard", _guard_scenes),
        ("the parts VR never shows quiet", quiet_unseen_parts),
        ("the source cache", lambda: _empty_cache_when_settled(0)),
    ]
    STATE["launch_steps"] = core.run_steps(steps, lambda name, exc: _warn_once("starting VR: %s" % name, exc))


def try_start(now=None):
    """Starts VR when it is off and a start is due (quest_mode_core.Restarts). True when VR runs
    afterwards. Never raises."""
    try:
        vr_view = _vr()
        restarts = STATE["restarts"]
        if restarts is None or STATE["quitting"]:
            return vr_view.running()
        now = time.monotonic() if now is None else now
        if vr_view.running():
            if restarts.started_at is None:
                restarts.started(now)
            return True
        if not restarts.due(now):
            return False
        if mode() == core.TEST_FAKE and getattr(vr_view, "XR_MODULE", None) is None:
            return False  # (a PC test with the pretend headset: it starts VR once it gave it)
        if not vr_view.available():
            if restarts.failed(now, "no VR module"):
                warn("Quest mode: this build has no VR module (Fission180XR): nothing can be shown")
            return False
        if vr_view.start():
            restarts.started(now)
            log("Quest mode: VR started (%s)" % (vr_view.STATE.get("doc") or "no design in front yet"))
            return True
        if restarts.failed(now, "start"):
            log("Quest mode: VR did not start; trying again in %.0f s" % restarts.delay())
        return False
    except Exception as exc:
        _warn_once("starting VR", exc)
        return False


def _watch():
    """Every WATCH_MS: VR that ended without Fission quitting is started again."""
    try:
        if STATE["quitting"]:
            return
        _guard_scenes()  # (a design opened since: the OpenGL guard on its scene too)
        vr_view = _vr()
        restarts = STATE["restarts"]
        now = time.monotonic()
        if vr_view.running():
            if restarts.started_at is None:
                restarts.started(now)
            return
        if restarts.started_at is not None:
            restarts.ended(now)
            log("Quest mode: VR ended (%s); starting it again" % (vr_view.status() or "the headset left"))
        try_start(now)
    except Exception as exc:
        _warn_once("watching VR", exc)


def _quitting():
    """Fission quits: VR ends cleanly (its session, its OpenGL context) and is not started again."""
    try:
        STATE["quitting"] = True
        timer, STATE["watch"] = STATE.get("watch"), None
        if timer is not None:
            timer.stop()
        hook, STATE["hook"] = STATE.get("hook"), None
        if hook is not None:
            _QtCore, QtWidgets = _qt()
            app = QtWidgets.QApplication.instance()
            if app is not None:
                app.removeEventFilter(hook)
        try:
            from . import quest_gl

            quest_gl.remove()
        except Exception as exc:
            _warn_once("quitting (the OpenGL guards)", exc)
        vr_view = _vr()
        if vr_view.running():
            vr_view.stop()
    except Exception as exc:
        _warn_once("quitting", exc)


# -- memory: the source cache once the start has settled ------------------------------------------
def empty_source_cache():
    """Empties Python's linecache (PySide's import check fills it with the source of every
    module imported: startup.md E1-01). (files, characters) emptied."""
    import linecache

    files, chars = len(linecache.cache), core.cache_chars(linecache.cache)
    linecache.clearcache()
    STATE["cache_freed"] = (files, chars)
    log("Quest mode: start-up source cache emptied (%d files, %.1f million characters)" % (files, chars / 1e6))
    return files, chars


def _empty_cache_when_settled(polls):
    """Once Fission's start has settled: the parts VR never shows looked for once more (any the
    start made after VR's start: quiet_unseen_parts), then the source cache emptied."""
    try:
        from . import shell

        if shell.settling() and polls < SETTLE_MAX_POLLS:
            QtCore, _QtWidgets = _qt()
            QtCore.QTimer.singleShot(SETTLE_POLL_MS, lambda: _empty_cache_when_settled(polls + 1))
            return
        try:
            quiet_unseen_parts()
        except Exception as exc:
            _warn_once("the parts VR never shows", exc)
        empty_source_cache()
    except Exception as exc:
        _warn_once("emptying the source cache", exc)


def status():
    """What Quest mode did (tests, diagnostics)."""
    restarts = STATE.get("restarts")
    return {
        "mode": mode(),
        "off_screen": STATE["off_screen"],
        "quiet_views": STATE["quiet_views"],
        "quiet_parts": STATE["quiet_parts"],
        "unseen_found": list(STATE["unseen_found"]),
        "guarded": list(STATE["guarded"]),
        "refused": list(STATE["refused"]),
        "vr_starts": restarts.starts if restarts is not None else 0,
        "vr_ends": restarts.ends if restarts is not None else 0,
        "cache_freed": STATE["cache_freed"],
        "launched": STATE["launched"],
        "focus_freed": STATE["focus_freed"],
        "modal_freed": STATE["modal_freed"],
        "gui_steps": STATE.get("gui_steps"),
        "launch_steps": STATE.get("launch_steps"),
    }
