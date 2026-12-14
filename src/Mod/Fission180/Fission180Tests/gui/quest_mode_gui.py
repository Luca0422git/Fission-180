# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quest mode (fission180/quest_mode.py) on a PC: Fission started as if it ran on the Quest
(FISSION180_TEST_QUEST_MODE, read at start), in a real FreeCAD window on a virtual screen.
Run by tools/fission180/android/quest_mode_check.sh, two ways:

    FISSION180_TEST_QUEST_MODE=fake   the pretend headset in Python (fake_xr.py): this script
                                      gives it to vr_view and asks Quest mode to start VR
    FISSION180_TEST_QUEST_MODE=1      the real module Fission180XR (built for this machine, in the
                                      profile's Mod folder) with Monado's simulated headset as
                                      the OpenXR runtime (xr_check.sh's setup): VR starts by
                                      itself at launch, before this script runs

What is checked:
A  at start: Quest mode is on; FreeCAD's BIM and Draft workbenches did not run their start-up
   code (not registered, their 38 MB / 26 MB icon modules never imported), nor Tux (it imports
   BIM's icons); OpenBLAS starts one
   thread; FreeCAD's splash screen is off; Fission is the workbench FreeCAD opened in.
B  windows: the main window is WA_DontShowOnScreen, laid out (visible to Qt) but never on the
   screen; Qt's on-screen keyboard is off; Qt's own file dialogs.
C  VR started by itself, with no design in front (an empty world); frames run; VR's text keyboard
   is one of its layers; every way out of VR is guarded.
D  the VR command, View's VR button, Esc in View and Close VR do not end VR (VR keeps showing
   frames), each refusal said once.
E  a design opened: VR shows it; the desktop 3D view's drawing widget has updates off and keeps
   its real size (VR's laser needs it: a pick at the view's middle finds the box); a change to
   the design and the desktop's redraw request send it no paint event while VR shows frames; it
   never made an OpenGL context (QOpenGLWidget::isValid() false; true on a normal desktop run);
   with the real module, the left eye's picture shows the design (VR draws it).
F  a window opened later (a message box) is off the screen too, and VR shows it as a panel.
G  VR's text keyboard: a dialog asking for a name opens with its name field ready: the keyboard
   comes on the left controller, below it; Shift b o d y space 2 types "Body 2" into the field
   (keys pressed at their pixels on the keyboard's panel); Backspace and 3 make it "Body 3"; a
   password field shows dots on the keyboard, never the text; a number field is the number pad's
   (no keyboard); back on the name, Enter takes it (the dialog's OK) and the keyboard goes.
H  the source cache was emptied once Fission's start settled.
At the end the harness quits: Quest mode closes the off-screen main window FreeCAD's own way
first (Qt's quit does not close off-screen windows), so FreeCAD ends cleanly; the runner checks
that FreeCAD's exit code is 0 and that Fission's crash marker is gone.

The result: quest_mode-result.json in FISSION180_SMOKE_OUT (the harness's), screenshots there.
"""

import os
import sys

if os.environ.get("FISSION180_XR_PATH"):
    sys.path.insert(0, os.environ["FISSION180_XR_PATH"])

import FreeCAD as App  # noqa: E402
import FreeCADGui as Gui  # noqa: E402
from PySide import QtCore, QtWidgets  # noqa: E402

from Fission180Tests.gui import harness as h  # noqa: E402

S = {"paints": 0, "xr": None}


def qm():
    from fission180 import quest_mode

    return quest_mode


def vv():
    from fission180 import vr_view

    return vr_view


def frames():
    return vv().STATE["frames"]


def mark():
    S["mark"] = frames()


def frames_since(n):
    return lambda: vv().running() and frames() >= S.get("mark", 0) + n


def keyboard():
    ctx = vv().context()
    for slot in (ctx.slots if ctx is not None else []):
        if slot.name == "keyboard":
            return slot.layer
    return None


# -- A --------------------------------------------------------------------------------------------
def a_at_start():
    from fission180 import quest_mode_core

    q = qm()
    h.check("A Quest mode is on (FISSION180_TEST_QUEST_MODE)", q.active()
            and q.mode() in (quest_mode_core.TEST, quest_mode_core.TEST_FAKE), q.mode())
    disabled = App.ConfigGet("DisabledAddons").split(";")
    h.check("A BIM's and Draft's start-up code is not run (both in DisabledAddons)",
            "BIM" in disabled and "Draft" in disabled, disabled)
    workbenches = Gui.listWorkbenches()
    h.check("A ... so neither workbench is registered", "BIMWorkbench" not in workbenches
            and "DraftWorkbench" not in workbenches, sorted(workbenches))
    h.check("A ... and their icon modules (38 MB and 26 MB of Python) were never imported",
            "Arch_rc" not in sys.modules and "Draft_rc" not in sys.modules,
            [m for m in ("Arch_rc", "Draft_rc") if m in sys.modules])
    h.check("A Tux's start-up (it imports BIM's icons) is not run either", "Tux" in disabled
            and "NavigationIndicatorGui" not in sys.modules)
    h.check("A OpenBLAS starts one thread", os.environ.get("OPENBLAS_NUM_THREADS") == "1",
            os.environ.get("OPENBLAS_NUM_THREADS"))
    general = App.ParamGet("User parameter:BaseApp/Preferences/General")
    h.check("A FreeCAD's splash screen is off", not general.GetBool("ShowSplasher", True))
    workbench = Gui.activeWorkbench()
    h.check("A FreeCAD opened in Fission", workbench is not None and workbench.name() == "Fission180Workbench",
            workbench.name() if workbench is not None else None)


# -- B --------------------------------------------------------------------------------------------
def b_windows():
    main = Gui.getMainWindow()
    app = QtWidgets.QApplication.instance()
    h.check("B the main window is off the screen (WA_DontShowOnScreen)",
            main.testAttribute(QtCore.Qt.WA_DontShowOnScreen))
    handle = main.windowHandle()
    h.check("B ... laid out and 'visible' to Qt, never put on a screen",
            main.isVisible() and main.width() > 400 and (handle is None or not handle.isExposed()),
            (main.isVisible(), main.size(), handle.isExposed() if handle is not None else None))
    h.check("B Qt's on-screen keyboard is off", not app.autoSipEnabled())
    h.check("B Qt's own file dialogs", QtWidgets.QApplication.testAttribute(QtCore.Qt.AA_DontUseNativeDialogs))
    h.check("B windows made off the screen counted", qm().status()["off_screen"] >= 1, qm().status())


# -- C --------------------------------------------------------------------------------------------
def c_vr():
    from fission180 import quest_mode_core

    if qm().mode() == quest_mode_core.TEST_FAKE:
        from Fission180Tests.gui import fake_xr

        S["xr"] = fake_xr.FakeXR()
        vv().XR_MODULE = S["xr"]
        qm().try_start()


c_vr.done = lambda: vv().running() and frames() >= 20
c_vr.done_what = "VR started by itself, 20 frames shown"
c_vr.timeout_s = 120


def c_running():
    vr = vv()
    ctx = vr.context()
    h.check("C VR started with no design in front (an empty world)", vr.STATE.get("view") is None
            and ctx.view is None, vr.STATE.get("doc"))
    names = [slot.name for slot in ctx.slots]
    h.check("C VR's text keyboard is one of its layers (after the number pad)",
            names == ["menus", "panels", "keypad", "keyboard", "pointer"], names)
    h.check("C ... none switched off", all(slot.on for slot in ctx.slots), names)
    guarded = qm().status()["guarded"]
    h.check("C every way out of VR is guarded", sorted(guarded) == ["close", "escape", "tell", "toggle"], guarded)
    if S["xr"] is not None:
        xr = S["xr"]
        h.check("C the module's contract is kept", not xr.problems and xr.stray_renders == 0, xr.problems)
    mark()


c_running.done = frames_since(5)


# -- D --------------------------------------------------------------------------------------------
def d_ways_out():
    from fission180 import view_ui

    S["refused_before"] = len(qm().status()["refused"])
    Gui.runCommand("Fission180_VR")  # the VR command
    view_ui.toggle_vr()  # View's VR button
    view_ui._escape()  # Esc in the View workspace
    vv().context().close_vr()  # Close VR in the ≡ menu
    mark()


d_ways_out.done = frames_since(30)
d_ways_out.done_what = "30 more frames after the four ways out"


def d_still_on():
    refused = qm().status()["refused"][S["refused_before"]:]
    h.check("D VR is still on", vv().running() and not vv().context().closing)
    h.check("D the VR command, View's button, Esc and Close VR were each refused",
            refused == ["toggle", "toggle", "escape", "close"], refused)


# -- E --------------------------------------------------------------------------------------------
class PaintCounter(QtCore.QObject):
    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.Paint:
                S["paints"] += 1
        except Exception:
            pass
        return False


class EventCounter(QtCore.QObject):
    """Every event Qt delivers (an application-wide filter, as Quest mode's own hook is): how many
    pass that hook per VR frame (a note: the hook's cost is one Python call per event)."""

    def eventFilter(self, obj, event):
        S["events"] = S.get("events", 0) + 1
        return False


def e_design():
    doc = App.newDocument("QuestBox")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 400.0, 200.0, 100.0  # (vr_app's size: well seen by the eye)
    doc.recompute()
    S["doc"] = doc.Name


e_design.done = lambda: vv().STATE.get("doc") == S.get("doc") and vv().context().view is not None
e_design.done_what = "VR shows the new design"


def _gl():
    """(the design's 3D view, its drawing widget: a QOpenGLWidget, which PySide gives as a plain
    QWidget, FreeCAD's subclass being unknown to it)."""
    view = Gui.getDocument(S["doc"]).ActiveView
    return view, view.graphicsView().viewport()


def _gl_made(widget):
    """QOpenGLWidget::isValid(): True once the widget made its OpenGL context. Read through the
    C++ function (Linux): PySide's wrapper of FreeCAD's widget is a plain QWidget and hides it.
    On a normal desktop run it says True for the 3D view (checked by hand, 2026-12-14)."""
    import ctypes

    import shiboken6

    with open("/proc/self/maps", "r", encoding="utf-8") as maps:
        path = next(line.split()[-1] for line in maps if "libQt6OpenGLWidgets.so" in line)
    is_valid = ctypes.CDLL(path)._ZNK13QOpenGLWidget7isValidEv
    is_valid.restype, is_valid.argtypes = ctypes.c_bool, [ctypes.c_void_p]
    return bool(is_valid(shiboken6.getCppPointer(widget)[0]))


def e_quiet_view():
    view, gl = _gl()
    h.check("E the 3D view's drawing widget is an OpenGL widget", gl.inherits("QOpenGLWidget"),
            gl.metaObject().className())
    h.check("E ... with its updates off (it never draws)", not gl.updatesEnabled())
    h.check("E ... counted by Quest mode", qm().status()["quiet_views"] >= 1, qm().status())
    h.check("E ... and its real size (VR's laser drives it at a pixel)", gl.width() > 100 and gl.height() > 100,
            gl.size())
    S["gl_valid"] = _gl_made(gl)
    h.note("gl", "the 3D view's OpenGL widget made its context: %s" % S["gl_valid"])
    S["counter"] = PaintCounter()
    gl.installEventFilter(S["counter"])
    view.graphicsView().installEventFilter(S["counter"])
    S["paints"] = 0
    S["events"], S["events_from"] = 0, frames()
    S["event_counter"] = EventCounter()
    QtWidgets.QApplication.instance().installEventFilter(S["event_counter"])
    doc = App.getDocument(S["doc"])
    doc.getObject("Box").Length = 420.0
    doc.recompute()
    view.redraw()  # (what FreeCAD does when the design changes: asks the view to draw)
    view.fitAll()
    width, height = view.getSize()
    info = view.getObjectInfo((width // 2, height // 2))
    h.check("E the view still picks what is under a pixel without drawing (VR's laser does that)",
            bool(info) and info.get("Object") == "Box", info)
    mark()


e_quiet_view.done = frames_since(40)
e_quiet_view.done_what = "40 more frames after the design changed"


def e_no_paint():
    QtWidgets.QApplication.instance().removeEventFilter(S["event_counter"])
    shown = max(frames() - S["events_from"], 1)
    h.note("events", "%d Qt events in %d VR frames (%.1f per frame) passed the application-wide hook"
           % (S["events"], shown, S["events"] / float(shown)))
    _view, gl = _gl()
    h.check("E no paint event reached the desktop 3D view while VR showed frames", S["paints"] == 0, S["paints"])
    h.check("E ... and its OpenGL context was never made (only VR's own context runs Coin)",
            not S.get("gl_valid") and not _gl_made(gl), (S.get("gl_valid"), _gl_made(gl)))
    if S["xr"] is None:  # (the real module draws: ask for the left eye's next picture)
        vv().context().reset_world()
        vv().snapshot(os.path.join(h.OUT_DIR, "quest-left.ppm"))
        mark()


e_no_paint.done = lambda: S["xr"] is not None or frames_since(10)()
e_no_paint.done_what = "10 frames after asking for the eye's picture"


def e_picture():
    """(the real module) The left eye sees the design: VR draws it, the desktop view never did."""
    if S["xr"] is not None:
        return
    from Fission180Tests.gui import vr_app_steps

    facts = vr_app_steps.eye_picture("quest-left")
    if facts is not None:
        h.check("E the eye sees the design in the middle (VR draws it; the desktop view never did)",
                facts["middle_other"] > 150, facts)


# -- F --------------------------------------------------------------------------------------------
def f_message():
    box = QtWidgets.QMessageBox(Gui.getMainWindow())
    box.setWindowTitle("Quest")
    box.setText("A window opened while VR runs")
    box.open()
    S["box"] = box


def _mirrored(widget):
    from fission180 import vr_panels

    return any(getattr(p, "widget", None) is widget for p in vr_panels.live())


f_message.done = lambda: S["box"].isVisible() and _mirrored(S["box"])
f_message.done_what = "the message box shown in VR as a panel"


def f_off_screen():
    box = S["box"]
    handle = box.windowHandle()
    h.check("F a window opened later is off the screen too", box.testAttribute(QtCore.Qt.WA_DontShowOnScreen))
    h.check("F ... never on a screen", handle is None or not handle.isExposed())
    h.check("F ... and VR shows it as a panel", _mirrored(box))
    box.done(0)


f_off_screen.done = lambda: not S["box"].isVisible() and not _mirrored(S["box"])
f_off_screen.done_what = "the message box gone from VR"


# -- G --------------------------------------------------------------------------------------------
def g_dialog():
    dialog = QtWidgets.QDialog(Gui.getMainWindow())
    dialog.setWindowTitle("Name")
    form = QtWidgets.QFormLayout(dialog)
    name = QtWidgets.QLineEdit("")
    name.setObjectName("QuestName")
    password = QtWidgets.QLineEdit("")
    password.setEchoMode(QtWidgets.QLineEdit.Password)
    number = QtWidgets.QDoubleSpinBox()
    ok = QtWidgets.QPushButton("OK")
    ok.setDefault(True)
    ok.clicked.connect(dialog.accept)
    form.addRow("Name", name)
    form.addRow("Key", password)
    form.addRow("Size", number)
    form.addRow(ok)
    S.update(dialog=dialog, name=name, password=password, number=number, accepted=False)
    dialog.accepted.connect(lambda: S.update(accepted=True))
    dialog.setModal(True)
    dialog.open()
    name.setFocus()


g_dialog.done = lambda: keyboard() is not None and keyboard().visible() and keyboard().field is S["name"]
g_dialog.done_what = "the keyboard comes for the dialog's name field"


def _type(labels, by_pixel=True):
    kb = keyboard()
    for label in labels:
        if by_pixel:
            x, y = kb.key_pixel(label)
            kb._press("left", x, y)  # (what the panels layer calls when the laser presses there)
            kb._release("left", x, y)
        else:
            kb.press_key(label)


def g_keyboard_place():
    from fission180 import vr_keyboard_core as core

    kb = keyboard()
    ctx = vv().context()
    h.check("G the keyboard is on the left controller", kb.panel.parent == ctx.room.left)
    width, height = core.size()
    h.check("G ... at its size (26 x 14.5 cm)", abs(kb.panel.width_m - width) < 1e-9
            and abs(kb.panel.height_m - height) < 1e-9, (kb.panel.width_m, kb.panel.height_m))
    h.check("G no number pad for a name field", not _pad_visible())
    for label in ("a", "Enter", "Hide"):
        x, y = kb.key_pixel(label)
        h.check("G the key %s is where its pixel says" % label, kb._key_at(x, y) == label)
    _type([core.SHIFT, "b", "o", "d", "y", core.SPACE, "2"])


g_keyboard_place.done = lambda: S["name"].text() == "Body 2"
g_keyboard_place.done_what = "Shift b o d y space 2 typed 'Body 2'"


def _pad_visible():
    ctx = vv().context()
    for slot in (ctx.slots if ctx is not None else []):
        if slot.name == "keypad":
            return slot.layer.visible()
    return False


def g_backspace():
    from fission180 import vr_keyboard_core as core

    h.check("G 'Body 2' typed into the name field", S["name"].text() == "Body 2", S["name"].text())
    _type([core.BACKSPACE, "3"])


g_backspace.done = lambda: S["name"].text() == "Body 3"
g_backspace.done_what = "Backspace 3 made it 'Body 3'"


def g_password():
    S["password"].setFocus()


g_password.done = lambda: keyboard().field is S["password"] and keyboard().visible()
g_password.done_what = "the keyboard follows the focus to the password field"


def g_password_typed():
    _type(["s", "k", "x"])


g_password_typed.done = lambda: S["password"].text() == "skx"
g_password_typed.done_what = "s k x typed into the password field"


def g_password_hidden():
    from fission180 import vr_keyboard
    from fission180 import vr_keyboard_core as core

    kb = keyboard()
    line = core.display(*vr_keyboard.field_state(S["password"]))
    h.check("G a password shows dots on the keyboard, never its text",
            line == ("•••", "") and "skx" not in "".join(kb._painted[0]),
            (line, kb._painted[0] if kb._painted else None))
    S["number"].setFocus()


g_password_hidden.done = lambda: not keyboard().visible()
g_password_hidden.done_what = "the keyboard goes for a number field (the number pad's)"


def g_enter():
    S["name"].setFocus()
    S["enter_from"] = "name"


g_enter.done = lambda: keyboard().visible() and keyboard().field is S["name"]
g_enter.done_what = "the keyboard back for the name field"


def g_press_enter():
    from fission180 import vr_keyboard_core as core

    _type([core.ENTER])


g_press_enter.done = lambda: S["accepted"] and not keyboard().visible()
g_press_enter.done_what = "Enter took the name (the dialog's OK) and the keyboard went"


def g_done():
    h.check("G Enter took the name: the dialog accepted 'Body 3'", S["accepted"] and S["name"].text() == "Body 3",
            (S["accepted"], S["name"].text()))
    kinds = [a[0] for a in keyboard().sent]
    h.check("G the keys went as key presses (text and keys)", "text" in kinds and "key" in kinds, kinds[:20])


# -- H --------------------------------------------------------------------------------------------
def h_cache():
    freed = qm().status()["cache_freed"]
    h.check("H the source cache was emptied once the start settled", freed is not None, freed)
    if freed is not None:
        h.note("cache", "files %d, characters %d emptied" % tuple(freed))
    h.check("H VR still on at the end", vv().running())


h_cache.ready = lambda: qm().status()["cache_freed"] is not None
h_cache.ready_what = "the start to settle and the cache to be emptied"


STEPS = [a_at_start, b_windows, c_vr, c_running, d_ways_out, d_still_on, e_design, e_quiet_view, e_no_paint,
         e_picture, f_message, f_off_screen, g_dialog, g_keyboard_place, g_backspace, g_password, g_password_typed,
         g_password_hidden, g_enter, g_press_enter, g_done, h_cache]
h.run("quest_mode", STEPS, paced_by="state")
