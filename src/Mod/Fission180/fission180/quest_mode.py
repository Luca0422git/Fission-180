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
- one window is Qt's active one, as on a PC (make_active: the window shown last, or the one the
  laser clicked, else the main window). Qt takes that from the system, and the system never
  activates a window that is not on a screen: with none active, no widget had the keyboard, a
  field was never told it lost it, and a value typed for Extrude was dropped when OK was pressed
  without Enter (the desktop's field takes its value when it loses the keyboard);
- a pop-up that closes gives the keyboard focus back to the active window (_popup_hidden);
- a message box that closes is no longer QApplication.activeModalWidget() (Qt's off-screen
  message box hide skips that step, and once the box was deleted the next look at Qt's list of
  modal windows crashed Fission: _modal_hidden). If Qt's hideModalWindow cannot be found, a
  message box (and Qt's error message, colour and font dialogs, which switch the off-screen
  attribute themselves) is instead not modal to Qt while it is up, its modality given back when
  it is hidden, and VR treats the one up as modal (_box_shown, modal_box);
- one OpenGL context, VR's (quest_gl.py): FreeCAD's save thumbnail (set off in at_init), the
  Neon self-tests and every off-screen picture of the 3D view (Capture Image, the AI's
  screenshot, Export Everything's picture, videos, simulation pictures) are off with a plain
  sentence; the report's OpenGL line is read through VR's context; a guard on each design's
  scene logs once if Coin ever draws it in another context;
- the Quest's shell (quest_shell.py): a start card in VR while nothing is in front; what the Quest
  leaves out (Simulation, DWG, video export, the palette's VR item) is not offered; no update check (the Quest app is updated
  from the PC); no folder windows (the messages say where files are; 3D Print saves a file).
Each of these is a step of its own (quest_mode_core.run_steps): one that raises is told and the
rest still run; VR's start is scheduled first and no window goes off the screen unless it was.

Once FreeCAD runs (a moment after Fission's own start):
- VR starts by itself (FISSION180_TEST_QUEST_MODE=fake: once the test gave vr_view.XR_MODULE
  its pretend headset and called try_start), with no design in front too (an empty world until
  one is opened from the ≡ menu), showing every window as a panel although each is off the
  screen (vr_windows' OFF_SCREEN_SHOWN). It is VR-only: the VR command, View's VR button and Esc in
  View do not end it (one report line and VR's message line say why; ≡ Close VR is Quit Fission
  180 there and quits Fission); a problem
  starting it goes to the report view, never into a box nobody can see. When VR ends without
  Fission quitting (the headset left), it is started again (at once after a long session, later
  after repeated failures: quest_mode_core.Restarts);
- VR's text keyboard (vr_keyboard.py) is one of VR's layers;
- VR's message line (vr_messages.py, on the PC's VR too) also shows the text of Qt's tooltips
  (SCAN_TOOLTIPS): with no mouse on the Quest every tooltip is one Fission showed on purpose (a
  refusal); a refused way out of VR is said there too, not only in the report view;
- the parts of the main window VR never shows (the ribbon bar, the status bar, the navigation
  bar, the resize grips: quest_mode_core.UNSEEN_PARTS) get their updates off, so Qt no longer
  paints them into memory on every change for nobody (efficiency/qt-ui.md E8-06); looked for
  again once the start has settled. What VR shows keeps painting: the browser, the timeline,
  the task panel, and the ribbon's drop-down menus, windows of their own (quiet_unseen_parts);
- once Fission's start has settled, Python's cache of source lines is emptied (E1-01: PySide's
  import check fills it; a later traceback reads the file again), then Python's long-lived
  objects are set aside from its garbage collector (gc.freeze, set_aside): a full collection
  walked all ~165,000 of them (35-60 ms here, several VR frames on the Quest); again once a
  design opened has settled, and after one closed (given back to the collector first);
- the browser and the timeline are seen only in VR's X panel: while it is closed they rest
  (vr_windows.REST_WHILE_X_CLOSED: no read of the design for rows nobody sees, efficiency/
  qt-ui.md E8-03's safe way; read once when it opens);
- the ViewCube is held off (viewcube_ui.hold: VR never shows it; its timer followed the camera
  25 times a second for nobody);
- every second, the OpenGL guard is put on the scene of any design opened since (quest_gl).

Leaving Fission without losing work (docs/fission180/quest-native/quest-mode.md section 16):
- when Fission leaves the front (Qt's application state: Android's pause and stop), a recovery
  copy of every changed design and FreeCAD's settings are written at once (_app_state: Qt stops
  the copies' 5-minute timer while paused, and the Quest may end a paused app with no warning);
- when the Quest asks Fission to quit (OpenXR's EXITING: the VR module's exit_asked()), VR is not
  started again: every changed design's copy is kept for the next start, the designs close
  without a question nobody could answer, Fission quits (_leave); the same before the main
  window closes whenever the application is asked to quit while nobody can answer (_quit_asked);
- the ≡ menu's Close VR is "Quit Fission 180" (quit_fission): the save questions come first, as
  VR panels;
- start-progress.txt and vr-status.txt in the app's results folder (F180_RESULTS_DIR, which
  `adb pull` reaches) say how far the start got and what VR did last.

On Android (fission180/quest_android.py): designs go to the shared Documents folder when Fission
may use it (else the app's own folder, with a notice), and when VR cannot start (a phone has no VR
runtime; on the Quest, starts that keep failing) a plain Android status screen says why, which start
steps were reached and where the logs are; it goes when VR starts. First of all at window start, on
a phone too, Fission's symbol fonts go first in Qt's Android fallback lists (android_fonts.py: Qt
could not find Android's own symbols and drew boxes for the backspace key's sign, the ribbon's
triangles, ...).

Never lets an exception out of a timer or handler: one report line, Fission goes on.
"""

import os
import sys
import time

from . import log, screens, warn
from . import quest_mode_core as core

WATCH_MS = 1000  # how often Quest mode looks whether VR still runs
SETTLE_POLL_MS = 250  # how often it looks whether Fission's start has settled (to empty the cache)
SETTLE_MAX_POLLS = 240  # (a minute: then it empties the cache anyway)
SPLASH = ("User parameter:BaseApp/Preferences/General", "ShowSplasher")  # no-tr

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
    "last_problem": None,  # what VR said when it last did not start (the status screen)
    "cache_freed": None,  # (files, characters) emptied from linecache
    "freezes": core.Freezes(),  # when long-lived objects are set aside from Python's collector
    "frozen": None,  # {objects, times, ms} of the last set_aside
    "activated": 0,  # times a window was made Qt's active one (make_active)
    "focus_freed": 0,  # pop-ups hidden with the keyboard focus still in them (_popup_hidden)
    "modal_freed": 0,  # closed message boxes taken off Qt's list of modal windows (_modal_hidden)
    "boxes": core.Boxes(),  # message boxes up now, not modal to Qt (_box_shown: no hideModalWindow)
    "gui_steps": None,  # quest_mode_core.run_steps' result at window start
    "launch_steps": None,  # ... and when VR was launched
    "warned": set(),
    "app_state": None,  # Qt's application state, as a number (None: no change seen yet)
    "saves": [],  # (why, copies written, settings saved) of each save_work (tests; the last 20)
    "exit_asked": False,  # a VR session ended because the Quest asked Fission to quit (EXITING)
    "leaving": False,  # Fission is being ended with nobody to answer: VR is not started again
    "left": None,  # quest_mode_core.run_steps' result of _keep_work_and_close
    "quit_asked": 0,  # ≡ > Quit Fission 180 chosen (quit_fission)
    "progress": set(),  # start-progress.txt lines written once (_progress_once)
    "fonts": None,  # android_fonts.install()'s answer at window start (None: not run)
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


def _android(name, *args):
    """quest_android.NAME(*ARGS) (the status screen, the designs folder); never raises."""
    try:
        from . import quest_android

        return getattr(quest_android, name)(*args)
    except Exception as exc:
        _warn_once("the Android side (%s)" % name, exc)  # no-tr
        return None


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
        _progress("Init.py: Quest mode on (%s)" % core.describe(mode()), first=True)  # no-tr
        _android("step", "Fission")  # (the status screen's start steps)
        try:
            from . import quest_gl

            quest_gl.at_init()  # (FreeCAD's save thumbnail off: one OpenGL context, VR's)
        except Exception as exc:
            _warn_once("the save thumbnail", exc)  # no-tr
        return True
    except Exception as exc:
        _warn_once("at start", exc)  # no-tr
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
            from .layout_items import is_widget  # (not obj.isWidgetType(): Qt can hand over a
            # layout item's Python object for a widget, layout_items.py)

            class WindowHook(QtCore.QObject):
                """A window shown goes off the screen; an OpenGL widget never makes its OpenGL
                context (_gl_event); a pop-up hidden does not keep the keyboard focus
                (_popup_hidden); a message box closed is no longer Qt's modal window
                (_modal_hidden; without Qt's hideModalWindow: not modal to Qt while it is up,
                _box_shown, _box_hidden); the application asked to quit: FreeCAD's main window closes
                first (_quit_asked). Every other event goes on untouched. (An application-wide
                filter sees each event before the widget's own filters and handlers.)"""

                def eventFilter(self, obj, event):
                    try:
                        kind = event.type()
                        if kind == show or kind == resize:
                            if is_widget(obj):
                                if kind == show and obj.isWindow():
                                    _window_shown(obj)
                                if obj.inherits("QOpenGLWidget"):
                                    return _gl_event(obj, kind == show)
                                if kind == show and obj.isWindow():
                                    if core.self_switching(obj.inherits):
                                        _box_shown(obj)  # (before it goes off the screen)
                                    _off_screen(obj)
                        elif kind == hide:
                            if is_widget(obj) and obj.isWindow():
                                _window_hidden(obj)
                                if obj.windowType() == popup:
                                    _popup_hidden(obj)
                                else:
                                    if core.self_switching(obj.inherits):
                                        _box_hidden(obj)  # (only without hideModalWindow)
                                    if obj.windowModality() != non_modal:
                                        _modal_hidden(obj)
                        elif kind == quit_event and isinstance(obj, application):
                            return _quit_asked()
                    except Exception as exc:
                        _warn_once("a window shown", exc)  # no-tr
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


def _takes_keyboard(window):
    """Windows the system would make active when shown (not a pop-up, a tooltip, a splash screen,
    or one that asks not to be)."""
    QtCore, _QtWidgets = _qt()
    if window.windowType() in (QtCore.Qt.Popup, QtCore.Qt.ToolTip, QtCore.Qt.SplashScreen, QtCore.Qt.Desktop):
        return False
    return not (window.testAttribute(QtCore.Qt.WA_ShowWithoutActivating)
                or window.windowFlags() & QtCore.Qt.WindowDoesNotAcceptFocus)


def make_active(window):
    """`window` is Qt's active window from now on (see the module's text), as the system makes one
    active on a PC: its focus widget gets the keyboard, the one that had it is told it lost it.
    A dialog that blocks `window` stays the active one. True when it was changed. Never raises."""
    try:
        import shiboken6

        if not active() or window is None or not shiboken6.isValid(window):
            return False
        _QtCore, QtWidgets = _qt()
        window = window.window()
        if not window.isVisible() or not _takes_keyboard(window):
            return False
        modal = modal_box() or QtWidgets.QApplication.activeModalWidget()
        if modal is not None and modal.isVisible() and modal is not window and not modal.isAncestorOf(window):
            window = modal
        if QtWidgets.QApplication.activeWindow() is window:
            return False
        QtWidgets.QApplication.setActiveWindow(window)
        STATE["activated"] += 1
        return True
    except Exception as exc:
        _warn_once("the active window", exc)  # no-tr
        return False


def _window_shown(window):
    """A window is being shown: the active one once it is (this is before Qt shows it)."""
    QtCore, _QtWidgets = _qt()
    if _takes_keyboard(window):
        QtCore.QTimer.singleShot(0, window, lambda: make_active(window))


def _window_hidden(window):
    """The active window was hidden: the one it was opened from is active again, else a dialog
    still up, else the main window."""
    _QtCore, QtWidgets = _qt()
    if QtWidgets.QApplication.activeWindow() is not window:
        return
    QtWidgets.QApplication.setActiveWindow(None)  # (never a window that is about to go)
    parent = window.parentWidget()
    while parent is not None and not (parent.window().isVisible() and _takes_keyboard(parent.window())):
        parent = parent.window().parentWidget()
    if parent is None or not make_active(parent):
        _keep_one_active()


def _keep_one_active():
    """No window is active: the main window is (at start, after the system took it away). Never
    raises (the watch that keeps VR running calls it)."""
    try:
        from . import main_window

        _QtCore, QtWidgets = _qt()
        if active() and QtWidgets.QApplication.activeWindow() is None:
            return make_active(main_window())
    except Exception as exc:
        _warn_once("the active window", exc)  # no-tr
    return False


def _popup_hidden(popup):
    """A pop-up (a menu, a combo box's list) was hidden. Qt gave it the keyboard focus when it
    opened (a pop-up counts as active) and, when it closes, gives it back to the active window
    only for the pop-ups it lists, those on a screen: the focus stayed in the hidden pop-up,
    and VR's number pad never came for a number field after the first drop-down list (seen in
    quest_mode_gui.py, step G). It goes back here instead. True when it did."""
    QtCore, QtWidgets = _qt()
    focus = QtWidgets.QApplication.focusWidget()
    if focus is None or not (focus is popup or popup.isAncestorOf(focus)):
        return False
    other = QtWidgets.QApplication.activePopupWidget()
    if other is not None and other is not popup:
        return False  # (a menu above it still open: Qt's own focus handling holds)
    focus.clearFocus()
    window = QtWidgets.QApplication.activeWindow()
    back = window.focusWidget() if window is not None else None
    if back is not None and back.isVisible():
        back.setFocus(QtCore.Qt.PopupFocusReason)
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
    (ctypes), or None (said once in the report view; message boxes are then not modal to Qt while
    they are up instead: _box_shown)."""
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
    _warn_once("a closed message box", "Qt's hideModalWindow was not found (message boxes are not modal to Qt "  # no-tr
               "while they are up instead: _box_shown)")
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


def _key(widget):
    import shiboken6

    return int(shiboken6.getCppPointer(widget)[0])


def _box_shown(box):
    """A message box (or Qt's error message, colour or font dialog) is shown. These switch
    WA_DontShowOnScreen themselves (to "a native dialog is in use": off on the Quest) when they
    are shown and hidden, so Qt hid them as windows that were on a screen and never took a modal
    one off its list of modal windows (quest_mode_core.SELF_SWITCHING has the Qt source lines):
    a closed box stayed "the active modal window", and a deleted one (QMessageBox.question's, or
    one with WA_DeleteOnClose) left a dangling pointer there that crashed Fission at the next
    QApplication.activeModalWidget() (VR's keyboard asks every frame; seen in quest_mode_gui.py,
    step F). So while it is up it is not modal to Qt (its own event loop, exec(), does not need
    that); its modality is kept and given back when it is hidden (_box_hidden), and VR treats
    the one up as modal (modal_box: vr_panels.MODAL_BOX). True when it was made non-modal.
    Only when Qt's hideModalWindow is not found: with it, a box stays modal to Qt while it is up
    (QApplication.activeModalWidget() is the box, as on a PC) and _modal_hidden takes it off Qt's
    list when it is hidden (verified with the pretend headset and with Monado)."""
    QtCore, QtWidgets = _qt()
    modality = box.windowModality()
    if modality == QtCore.Qt.NonModal or _hide_modal_window() is not None:
        return False
    STATE["boxes"].shown(_key(box), box, modality, box.testAttribute(QtCore.Qt.WA_SetWindowModality))
    # (QWidget's own: QMessageBox.setWindowModality sets its parent again, which hides it)
    QtWidgets.QWidget.setWindowModality(box, QtCore.Qt.NonModal)
    return True


def _box_hidden(box):
    """A message box made non-modal while it was up is hidden: its modality given back (what its
    code set: QDialog.open and exec reset it themselves afterwards). True when it was one."""
    QtCore, QtWidgets = _qt()
    kept = STATE["boxes"].hidden(_key(box))
    if kept is None:
        return False
    modality, flag = kept
    QtWidgets.QWidget.setWindowModality(box, modality)
    box.setAttribute(QtCore.Qt.WA_SetWindowModality, flag)
    return True


def _up(box):
    import shiboken6

    return shiboken6.isValid(box) and box.isVisible()


def modal_box():
    """The message box up now that VR treats as modal (Qt is told it is not: _box_shown), or
    None. Never raises."""
    try:
        return STATE["boxes"].top(_up)
    except Exception as exc:
        _warn_once("the message box up", exc)  # no-tr
        return None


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
        _warn_once("the 3D view's frame", exc)  # no-tr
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
    in VR, which still runs). When nobody can answer a question (quest_mode_core.quit_plan: the
    Quest asked Fission to quit, VR is not running, Fission is not in front, e.g. Android ending
    a paused Fission), every changed design's recovery copy is written and kept and the designs
    close without one first (_keep_work_and_close): a question nobody answers would keep Fission
    from ending until Android kills it. True: the quit is refused (a design was not let go)."""
    import FreeCADGui as Gui

    main = Gui.getMainWindow()
    if main is None or not main.isVisible():
        return False
    if _quit_plan() == core.KEEP and STATE["left"] is None:
        if _still_working():
            QtCore, QtWidgets = _qt()
            QtCore.QTimer.singleShot(100, QtWidgets.QApplication.quit)
            return True
        _keep_work_and_close("Fission is asked to quit while nobody can answer")  # no-tr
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
    from .layout_items import is_widget

    for widget in app.topLevelWidgets():  # (anything already up: the splash on a PC test)
        if is_widget(widget) and widget.isVisible():  # (is_widget: layout_items.py)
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


def _symbol_fonts():
    """Fission's symbol fonts first in Qt's Android fallback lists (android_fonts.py). Never raises."""
    try:
        from . import android_fonts

        STATE["fonts"] = android_fonts.install()
    except Exception as exc:
        _warn_once("the symbol fonts", exc)  # no-tr


def _flat():
    """True when flat mode took over (a phone or tablet: Fission's window on the screen, VR never
    started); Quest mode's window steps are then not run. Never raises."""
    try:
        from . import flat_mode

        return flat_mode.at_gui_init()
    except Exception as exc:
        _warn_once("flat mode", exc)  # no-tr
        return False


def _quest_shell():
    from . import quest_shell

    quest_shell.install()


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
            raise RuntimeError("no QApplication yet")  # no-tr
    except Exception as exc:
        _warn_once("at window start", exc)  # no-tr
        return False
    _symbol_fonts()  # (first: before any window of the phone or VR draws text; a phone too)
    # (Android: designs in the shared Documents folder; before the flat check, so a phone gets it
    # too, and before flat mode hides the status screen: its notice is told in the window then)
    _android("apply_designs_folder")
    if _flat():  # (FLAT HOOK: a phone or tablet, no VR runtime: fission180/flat_mode.py)
        return False
    launch = "VR's start"  # no-tr
    hook = "the window hook"  # no-tr
    steps = [
        # after Fission's own start (InitGui.py scheduled it before this runs)
        (launch, lambda: QtCore.QTimer.singleShot(0, _launch)),
        ("the phone keyboard off", lambda: app.setAutoSipEnabled(False)),  # (VR has its own)  # no-tr
        ("Qt's own file dialogs", lambda: QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_DontUseNativeDialogs, True)),  # no-tr
        ("the designs folder", lambda: None),  # (done above, before the flat check)  # no-tr
        ("quitting cleanly", lambda: app.aboutToQuit.connect(_quitting)),  # no-tr
        ("saving when Fission leaves the front", lambda: app.applicationStateChanged.connect(_app_state)),  # no-tr
        (hook, lambda: _install_hook(app), launch),
        ("the main window off the screen", lambda: _off_screen(Gui.getMainWindow()), hook),  # no-tr
        ("FreeCAD's hidden OpenGL widget", lambda: _hide_freecad_gl(Gui.getMainWindow())),  # no-tr
        ("the windows already up off the screen", lambda: _windows_up_off_screen(app), hook),  # no-tr
        ("opening in Fission", _open_in_fission),  # no-tr
        ("one OpenGL context", _one_gl_context),  # no-tr
        ("the Quest's shell", _quest_shell),  # no-tr
    ]
    result = core.run_steps(steps, lambda name, exc: _warn_once("at window start: %s" % name, exc))  # no-tr
    STATE["gui_steps"] = result
    _progress("window start: %d steps done%s" % (len(result["done"]), "" if launch in result["done"]  # no-tr
                                                 else " (VR's start could not be scheduled)"))  # no-tr
    if launch not in result["done"]:
        return False
    _android("step", "Quest mode")  # no-tr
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
    text = core.exit_refused(why)
    log(text)
    try:  # (and in VR's message line: the report view is not seen in the headset)
        from . import vr_messages

        vr_messages.say(text, "refusal")
    except Exception as exc:
        _warn_once("VR's message line", exc)  # no-tr


def _guard_exits(vr_view):
    """A person's ways out of VR do not end it (there is no desktop to go back to); the ≡ menu's
    Close VR quits Fission instead (Quit Fission 180: quit_fission); start problems go to the
    report view only (a box would be a window nobody can see until VR runs). The headset
    leaving, a VR failure and Fission quitting still end it (vr_view.stop itself is left as it
    is)."""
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
                _warn_once("the VR command", exc)  # no-tr
            return original_toggle(view)

        toggle.__wrapped__ = original_toggle
        vr_view.toggle = toggle
        guarded.append("toggle")
    context = getattr(vr_view, "Context", None)
    if "close" not in guarded and callable(getattr(context, "close_vr", None)):
        original_close = context.close_vr

        def close_vr(self):
            """Quest mode: the ≡ menu's Close VR is Quit Fission 180 (_quit_in_menu) and quits
            Fission, its save questions first as VR panels (quit_fission)."""
            if STATE["quitting"]:
                return original_close(self)
            quit_fission()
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
        _warn_once("Esc in View", exc)  # no-tr
    if "tell" not in guarded and callable(getattr(vr_view, "_tell", None)):
        original_tell = vr_view._tell

        def _tell(text):
            """Quest mode: a VR start problem goes to the report view, once per kind (and to
            vr-status.txt in the results folder)."""
            _vr_status("problem: %s" % text)  # no-tr
            STATE["last_problem"] = text  # (the status screen says it when VR cannot start)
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
        vr_view.EMPTY_START = True  # (VR starts with no design in front: Home's screen, or an empty world)
    else:
        warn("Quest mode: vr_view has no EMPTY_START: VR waits for a design to start")


def _all_windows_in_vr():
    from . import vr_windows

    if hasattr(vr_windows, "OFF_SCREEN_SHOWN"):
        vr_windows.OFF_SCREEN_SHOWN = True  # (every window is off the screen: VR shows them all)
    else:
        warn("Quest mode: vr_windows has no OFF_SCREEN_SHOWN: VR shows no dialogs")


def _tooltips_in_vr():
    from . import vr_messages

    if hasattr(vr_messages, "SCAN_TOOLTIPS"):
        vr_messages.SCAN_TOOLTIPS = True  # (no mouse on the Quest: every tooltip was shown on purpose)
    else:
        warn("Quest mode: vr_messages has no SCAN_TOOLTIPS: tooltips are not shown in VR")


def _modal_boxes_in_vr():
    from . import vr_panels

    if hasattr(vr_panels, "MODAL_BOX"):
        vr_panels.MODAL_BOX = modal_box  # (VR treats the message box up as modal: _box_shown)
    else:
        warn("Quest mode: vr_panels has no MODAL_BOX: VR does not see message boxes as modal")


def _keyboard_layer():
    layers = getattr(_vr(), "LAYER_MODULES", None)
    if isinstance(layers, list) and "vr_keyboard" not in layers:
        at = layers.index("vr_pointer") if "vr_pointer" in layers else len(layers)
        layers.insert(at, "vr_keyboard")  # (after the number pad: its fields come first)


def _quit_in_menu():
    from . import vr_menus_core

    if hasattr(vr_menus_core, "QUIT_LABEL"):
        vr_menus_core.QUIT_LABEL = core.QUIT_LABEL  # (its action quits: _guard_exits' close_vr)
    else:
        warn("Quest mode: vr_menus_core has no QUIT_LABEL: the ≡ menu says Close VR (it quits)")


def _x_panel_rests():
    from . import vr_windows

    if hasattr(vr_windows, "REST_WHILE_X_CLOSED"):
        vr_windows.REST_WHILE_X_CLOSED = True  # (the browser and timeline are seen only in it)
    else:
        warn("Quest mode: vr_windows has no REST_WHILE_X_CLOSED: the browser and timeline read every change")


def _viewcube_held():
    from . import viewcube_ui

    viewcube_ui.hold("quest", True)  # (its camera follow, 25 times a second, for a cube nobody sees)


def _prepare_steps():
    """VR made ready for the Quest, step by step (_launch runs them, each on its own)."""
    return [
        ("the window's size", _window_size),  # no-tr
        ("VR with no design in front", _empty_start),  # no-tr
        ("every window shown in VR", _all_windows_in_vr),  # no-tr
        ("message boxes modal in VR", _modal_boxes_in_vr),  # no-tr
        ("VR's text keyboard", _keyboard_layer),  # no-tr
        ("tooltips in VR's message line", _tooltips_in_vr),  # no-tr
        ("VR's ways out guarded", lambda: _guard_exits(_vr())),  # no-tr
        ("the ≡ menu's Quit", _quit_in_menu),  # no-tr
        ("the browser and timeline rest while the X panel is closed", _x_panel_rests),  # no-tr
        ("the ViewCube off", _viewcube_held),  # no-tr
    ]


def _window_size():
    """The unseen window at the size VR's screens are made for (quest_mode_core.window_size): how large
    Android makes it is the headset's business, and a larger page would have smaller text."""
    import FreeCADGui as Gui

    QtCore, _QtWidgets = _qt()
    main = Gui.getMainWindow()
    screen = screens.of(main).availableGeometry()
    before = main.width(), main.height()
    size = core.window_size(screen.width(), screen.height())
    if before != size:
        main.setWindowState(QtCore.Qt.WindowNoState)
        main.setGeometry(QtCore.QRect(screen.topLeft(), QtCore.QSize(*size)))
    log("Quest mode: the window is %d x %d (it was %d x %d; the screen %d x %d, %.2f pixels to a point)"
        % ((main.width(), main.height()) + before + (screen.width(), screen.height(), main.devicePixelRatioF())))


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
        ("the watch", _start_watch),  # no-tr
        ("the OpenGL guard", _guard_scenes),  # no-tr
        ("the active window", _keep_one_active),  # no-tr
        ("the parts VR never shows quiet", quiet_unseen_parts),  # no-tr
        ("the source cache", lambda: _empty_cache_when_settled(0)),  # no-tr
    ]
    STATE["launch_steps"] = core.run_steps(steps, lambda name, exc: _warn_once("starting VR: %s" % name, exc))


def try_start(now=None):
    """Starts VR when it is off and a start is due (quest_mode_core.Restarts). True when VR runs
    afterwards. Never raises."""
    try:
        vr_view = _vr()
        restarts = STATE["restarts"]
        if restarts is None or STATE["quitting"] or STATE["leaving"]:
            return vr_view.running()
        now = time.monotonic() if now is None else now
        if vr_view.running():
            if restarts.started_at is None:
                restarts.started(now)
                _android("vr_started")
            return True
        if not restarts.due(now):
            return False
        if mode() == core.TEST_FAKE and getattr(vr_view, "XR_MODULE", None) is None:
            return False  # (a PC test with the pretend headset: it starts VR once it gave it)
        if not vr_view.available():
            if restarts.failed(now, "no VR module"):  # no-tr
                warn("Quest mode: this build has no VR module (Fission180XR): nothing can be shown")
                _vr_status("problem: this build has no VR module (Fission180XR)")  # no-tr
            _android("vr_failed", "no VR module")  # no-tr
            return False
        _progress_once("vr tried", "VR start tried")  # no-tr
        STATE["last_problem"] = None
        if vr_view.start():
            restarts.started(now)
            text = "VR started (%s)" % (vr_view.STATE.get("doc") or "no design in front yet")  # no-tr
            log("Quest mode: %s" % text)
            _vr_status(text)
            _progress_once("vr started", "VR started")  # no-tr
            _android("vr_started")
            return True
        if restarts.failed(now, "start"):
            log("Quest mode: VR did not start; trying again in %.0f s" % restarts.delay())
        _android("vr_failed", STATE.get("last_problem") or "VR did not say why")  # no-tr
        return False
    except Exception as exc:
        _warn_once("starting VR", exc)
        return False


def _watch():
    """Every WATCH_MS: VR that ended without Fission quitting is started again; VR that ended
    because the Quest asked Fission to quit (OpenXR's EXITING) is not: Fission keeps the work and
    quits (_leave)."""
    try:
        if STATE["quitting"] or STATE["leaving"]:
            return
        _keep_one_active()
        _guard_scenes()  # (a design opened since: the OpenGL guard on its scene too)
        _set_aside_after_open()  # (a design opened since: its objects set aside once it settled)
        vr_view = _vr()
        restarts = STATE["restarts"]
        now = time.monotonic()
        if vr_view.running():
            if restarts.started_at is None:
                restarts.started(now)
                _android("vr_started")
            return
        if _exit_asked():
            _leave("the Quest asked Fission 180 to quit")  # no-tr
            return
        if restarts.started_at is not None:
            restarts.ended(now)
            ended = vr_view.status() or "the headset left"  # no-tr
            log("Quest mode: VR ended (%s); starting it again" % ended)
            _vr_status("VR ended (%s); starting it again" % ended)  # no-tr
        try_start(now)
    except Exception as exc:
        _warn_once("watching VR", exc)


def _quitting():
    """Fission quits: VR ends cleanly (its session, its OpenGL context) and is not started again."""
    try:
        STATE["quitting"] = True
        _progress("Fission quits")  # no-tr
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
            _warn_once("quitting (the OpenGL guards)", exc)  # no-tr
        vr_view = _vr()
        if vr_view.running():
            vr_view.stop()
    except Exception as exc:
        _warn_once("quitting", exc)


# -- leaving Fission without losing work (a pause, a system kill, Quit) ----------------------------
def _app_state(state):
    """Qt's application state changed (Android: the activity resumed, paused, stopped). Logged;
    once Fission is not in front any more (quest_mode_core.save_on_state) the recovery copies and
    FreeCAD's settings are written at once: Qt stops its timers while Fission is paused (the
    copies' 5-minute timer too), and the Quest may end a paused Fission with no warning. Never
    raises."""
    try:
        before, STATE["app_state"] = STATE["app_state"], core.app_state_value(state)
        name = core.app_state_name(state)
        log("Quest mode: Fission is %s now (Qt's application state)" % name)
        if core.save_on_state(before, state):
            save_work("Fission is %s" % name)  # no-tr
    except Exception as exc:
        _warn_once("the application state", exc)  # no-tr


def save_work(why, even_busy=False, who="Quest mode"):  # no-tr
    """Every changed design's recovery copy (versions_ui's Recovery: a design with no change
    since its last copy is not written again; even_busy: also while a command runs) and
    FreeCAD's settings (user.cfg: FreeCAD writes it only at a clean exit) written now, each part
    on its own; one report line says what was done (`who`: the mode that asks, flat mode on a
    phone too). save_all's answer (None: no copy could be written). Never raises."""
    written, settings = None, False
    try:
        from . import versions_ui

        recovery = versions_ui.recovery()
        if recovery is not None:
            written = recovery.save_all(forced=False, even_busy=even_busy)
    except Exception as exc:
        warn("%s: %s: the recovery copies: %s" % (who, why, exc))
    try:
        import FreeCAD as App

        App.saveParameter()
        settings = True
    except Exception as exc:
        warn("%s: %s: FreeCAD's settings: %s" % (who, why, exc))
    log("%s: %s: %s; FreeCAD's settings %s"
        % (who, why, core.copies_words(written), "saved" if settings else "not saved"))
    STATE["saves"].append((why, written, settings))
    del STATE["saves"][:-20]
    return written


def _exit_asked():
    """True once a VR session ended because the Quest asked Fission to quit (OpenXR's EXITING,
    e.g. Quit from Meta's menu): the VR module's exit_asked(), which it keeps until VR starts
    again. Read without importing anything (no module loaded: False). Never raises."""
    if STATE["exit_asked"]:
        return True
    try:
        import sys

        xr = getattr(_vr(), "XR_MODULE", None) or sys.modules.get("Fission180XR")
        asked = getattr(xr, "exit_asked", None)
        if callable(asked) and asked():
            STATE["exit_asked"] = True
            log("Quest mode: the Quest asked Fission to quit (the VR session ended with EXITING)")
    except Exception as exc:
        _warn_once("why VR ended", exc)  # no-tr
    return STATE["exit_asked"]


def _quit_plan():
    """quest_mode_core.quit_plan for now: ASK or KEEP. VR stopped because Fission's window closed
    (vr_view.closing(): the PC's VR round 4 stops VR at mainWindowClosed, merged 2026-12-15) counts
    as running: that close was the person's own (≡ > Quit Fission 180), its questions answered as
    VR panels, so nothing is kept as if nobody could answer (quest_exit_gui Y3)."""
    try:
        vr_view = _vr()
        running = vr_view.running() or bool(getattr(vr_view, "closing", lambda: False)())
    except Exception:
        running = False
    return core.quit_plan(_exit_asked(), running, STATE["app_state"])


def _keep_work_and_close(why):
    """Nobody can answer a question any more (quest_mode_core.quit_plan KEEP): every changed
    design's recovery copy is written (even while a command runs) and kept for the next start,
    where Fission offers it as after a crash; FreeCAD's settings are written; an edit in
    progress is left (closing a design with a sketch tool running crashes FreeCAD: commands.
    leave_edit); every design closes without a question. VR is not started again. Each part on
    its own. Never raises."""
    STATE["leaving"] = True

    def keep():
        from . import versions_ui

        recovery = versions_ui.recovery()
        if recovery is not None:
            recovery.keep_copies()  # (before the designs close: a close drops its copy otherwise)

    def leave_edit():
        from . import commands

        commands.leave_edit()

    def close_designs():
        import FreeCAD as App

        from . import versions_ui

        for name in list(App.listDocuments()):
            doc = App.getDocument(name)
            if doc is not None:
                versions_ui.close_without_asking(doc)

    steps = [
        ("the recovery copies and settings", lambda: save_work(why, even_busy=True)),  # no-tr
        ("the copies kept", keep),  # no-tr
        ("the edit left", leave_edit),  # no-tr
        ("the designs closed", close_designs),  # no-tr
    ]
    STATE["left"] = core.run_steps(steps, lambda name, exc: _warn_once("%s: %s" % (why, name), exc))
    return STATE["left"]


def _still_working():
    """A long piece of work is going on (a lattice, a mesh step): it is stopped, and no design closes
    before it has ended (FreeCAD crashed: the design went while it was being worked out)."""
    progress_window = sys.modules.get(__package__ + ".progress_window")  # (never opened: nothing goes on)
    if progress_window is None or not progress_window.working():
        return False
    progress_window.stop_all()
    return True


def _leave(why):
    """The Quest asked Fission to quit (OpenXR's EXITING): the work is kept (_keep_work_and_close:
    no question, VR is gone) and Fission quits right after; VR is never started again. Never
    raises."""
    try:
        if STATE["left"] is not None:
            return
        if _still_working():
            return  # (asked again at the next look: _exit_asked)
        log("Quest mode: %s: the work is kept as recovery copies and Fission quits" % why)
        _progress("leaving: %s" % why)  # no-tr
        _vr_status("VR ended: %s; Fission quits" % why)  # no-tr
        _keep_work_and_close(why)
        QtCore, _QtWidgets = _qt()
        QtCore.QTimer.singleShot(0, _quit_app)  # (what closing the designs set going runs first)
    except Exception as exc:
        _warn_once("leaving", exc)


def _quit_app():
    try:
        _QtCore, QtWidgets = _qt()
        QtWidgets.QApplication.quit()  # (_quit_asked closes the main window: no design is left)
    except Exception as exc:
        _warn_once("quitting", exc)


def quit_fission():
    """≡ > Quit Fission 180 (Quest mode: the ≡ menu's Close VR, renamed): FreeCAD's main window
    is closed its own way while VR still runs, so a changed design's question (Fission's Close
    dialog, its Save dialog, FreeCAD's own) is a VR panel the person answers with the laser; once
    every design is let go FreeCAD quits (MainWindow::closeEvent, QuitOnClosed). Cancel keeps
    Fission open. True when the window closed at once (nothing to ask). Never raises."""
    try:
        import FreeCADGui as Gui

        STATE["quit_asked"] += 1
        main = Gui.getMainWindow()
        if main is None:
            return False
        log("Quest mode: %s (the ≡ menu)" % core.QUIT_LABEL)
        _progress("quit asked: %s" % core.QUIT_LABEL)  # no-tr
        closed = bool(main.close())
        if closed:
            STATE["quitting"] = True
        return closed
    except Exception as exc:
        _warn_once("quitting", exc)
        return False


# -- files a person can pull from the headset (quest_mode_core.results_dir) -----------------------
def _results_file(name):
    folder = core.results_dir()
    return os.path.join(folder, name) if folder else None


def _progress(text, first=False):
    """One line in <F180_RESULTS_DIR>/start-progress.txt (first: a new file, this start's), so a
    start that hangs shows where it stopped without logcat. Nothing without a results folder
    (a PC). Never raises."""
    try:
        path = _results_file(core.PROGRESS_FILE)
        if path is None:
            return False
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w" if first else "a", encoding="utf-8") as handle:
            handle.write(core.progress_line(time.time(), text))
        return True
    except Exception as exc:
        _warn_once("writing %s" % core.PROGRESS_FILE, exc)  # no-tr
        return False


def _progress_once(key, text):
    if key in STATE["progress"]:
        return False
    STATE["progress"].add(key)
    return _progress(text)


def _vr_status(text):
    """<F180_RESULTS_DIR>/vr-status.txt: VR's latest start, problem or end, one line, replaced
    each time. Nothing without a results folder (a PC). Never raises."""
    try:
        path = _results_file(core.VR_STATUS_FILE)
        if path is None:
            return False
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(core.progress_line(time.time(), text))
        return True
    except Exception as exc:
        _warn_once("writing %s" % core.VR_STATUS_FILE, exc)  # no-tr
        return False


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
            _warn_once("the parts VR never shows", exc)  # no-tr
        try:
            empty_source_cache()
        except Exception as exc:
            _warn_once("emptying the source cache", exc)  # no-tr
        _set_aside_at_start()
    except Exception as exc:
        _warn_once("emptying the source cache", exc)  # no-tr


# -- Python's garbage collector: the long-lived objects set aside (gc.freeze) ---------------------
def _design_names():
    import FreeCAD as App

    return list(App.listDocuments())


def set_aside(action, why, collector=None):
    """quest_mode_core.Freezes' answer done: Python's garbage collector collects once (the
    start's or the new design's garbage is freed, not kept for good), then the objects that live
    on (FreeCAD's and Fission's modules, classes, the windows, the design's objects) are set aside
    (gc.freeze): a full collection walked all ~165,000 of them, 35-60 ms of the main thread
    here and several VR frames on the Quest, and now walks only what is new since. A design
    closed (REFREEZE): its objects are given back to the collector first (gc.unfreeze), or what
    only the collector frees (objects in a loop of references) would be kept for good. True when
    done. collector: Python's gc module (tests give a stand-in)."""
    if action not in (core.FREEZE, core.REFREEZE):
        return False
    gc = collector
    if gc is None:
        import gc

    started = time.monotonic()
    if action == core.REFREEZE:
        gc.unfreeze()
    gc.collect()
    gc.freeze()
    took = (time.monotonic() - started) * 1000.0
    STATE["frozen"] = {"objects": gc.get_freeze_count(), "times": STATE["freezes"].count, "ms": round(took, 1)}
    log("Quest mode: %d long-lived Python objects set aside from the garbage collector (%s; %.0f ms)"
        % (STATE["frozen"]["objects"], why, took))
    return True


def _set_aside_at_start():
    """Once Fission's start has settled (after the source cache went): set_aside."""
    try:
        set_aside(STATE["freezes"].settled(_design_names()), "the start has settled")  # no-tr
    except Exception as exc:
        _warn_once("setting long-lived objects aside", exc)  # no-tr


def _set_aside_after_open():
    """From the watch (once a second): a design opened (or closed) and settled: set_aside."""
    try:
        from . import doc_epoch

        action = STATE["freezes"].look(_design_names(), busy=doc_epoch.busy())
        if action is not None:
            set_aside(action, "a design was closed" if action == core.REFREEZE else "a design was opened")  # no-tr
    except Exception as exc:
        _warn_once("setting long-lived objects aside", exc)  # no-tr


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
        "frozen": STATE["frozen"],
        "launched": STATE["launched"],
        "focus_freed": STATE["focus_freed"],
        "modal_freed": STATE["modal_freed"],
        "boxes_made": STATE["boxes"].made,
        "gui_steps": STATE.get("gui_steps"),
        "launch_steps": STATE.get("launch_steps"),
        "app_state": STATE.get("app_state"),
        "saves": list(STATE.get("saves") or ()),
        "exit_asked": STATE.get("exit_asked"),
        "leaving": STATE.get("leaving"),
        "left": STATE.get("left"),
        "quit_asked": STATE.get("quit_asked"),
    }
