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
O  designs (fission180/quest_android.py; the runner sets F180_SHARED_DOCUMENTS to a folder of the
   run and F180_ALL_FILES_ACCESS=1, as the app's activity does on Android): designs are saved to
   and opened from <shared Documents>/Fission 180 Designs (the project folder, where Save, the
   Data Panel and the file dialogs start); recovery copies stay in the private folder; without
   all-files access the app's own folder as before, with a notice; given again, the shared one.
N  (pretend headset) VR cannot start (the module answers as on a phone: no VR runtime): the
   status screen (plain Android text; here its words reach a stand-in for the app's native
   module) says so at once, with the start steps reached (Python, FreeCAD, Fission, Quest mode),
   where designs go and where the logs are; when VR then starts (C) it is hidden.
C  VR started by itself, with no design in front (an empty world); frames run; VR's text keyboard
   and its message line are among its layers; every way out of VR is guarded.
D  the VR command, View's VR button and Esc in View do not end VR (VR keeps showing frames), each
   refusal said once, in the report view and in VR's message line; the ≡ menu's Close VR reads
   "Quit Fission 180" (it quits Fission: quest_exit_gui.py checks that, run by the same runner).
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
I  one OpenGL context, VR's (fission180/quest_gl.py): FreeCAD's save thumbnail is off (a saved
   design has none, and saving made no context); the OpenGL guard is on the design's scene and
   saw no picture drawn outside VR's context (with the real module: it saw VR's own); Capture
   Image, the AI's screenshot, Export Everything's picture, Publish Video, a simulation's
   animation and report pictures, the Neon self-test and self-check say they are off on the
   Quest; the AI's render takes its software renderer; the report's OpenGL line is read through
   VR's context; FreeCAD's own off-screen picture of the design (view.saveImage, called raw)
   makes the guard say so once in the report view, and only once.
J  pop-ups made off the screen by the hook still reach VR: a menu, a combo box's drop-down list
   (on its dialog's panel); a tooltip is off the screen too (VR leaves tooltip windows out, on the
   PC as well), and its text shows in VR's message line (vr_messages: on the Quest every tooltip
   was shown on purpose), in the warning colour.
G  (also) the keyboard and the number pad never overlap while both are shown (the moment the
   focus moves from a text field to a number field).
K  (pretend headset) the headset ends the VR session: Quest mode starts VR again, the design in
   front, the keyboard among its layers.
H  the source cache was emptied once Fission's start settled.
L  a real design (examples/pi5-case) and a second 3D view of it (Std_ViewCreate): no 3D view of
   any design made its OpenGL context, and the memory in use grew by less than L_MB_LIMIT (a
   design's 3D view with its context costs about 45-50 MB more here, and on the Quest gl4es has
   one context: docs/fission180/quest-native/efficiency/memory.md E5-01); each 3D view's frame
   has its updates off (M), the second view's too.
M  the parts of the main window VR never shows have their updates off (efficiency/qt-ui.md
   E8-06): the ribbon bar, the status bar, the navigation bar, the resize grips and each 3D
   view's frame; what VR shows (the browser, the timeline, the task panel) has no part with
   updates off above it. A design with a body (a sketch and a Pad): a change of the Pad's
   length (an undo step, a recompute: on the desktop it repaints the 3D view's frame, the
   navigation bar, a grip and the task panel over the view) sends none of them a paint event,
   nor the ViewCube, while the browser still repaints. A ribbon drop-down menu (built the first
   time it opens, after the ribbon went quiet) is a window of its own that still paints: VR
   shows it and its picture is not blank.
N  VR's message line (fission180/vr_messages.py) on the right controller: a tool picked in VR that
   cannot start here (Line with no sketch open, run as the Y palette runs it) says why there, in
   the warning colour, with a short buzz on the right controller; a step that fails in a recompute
   (the Pad 0 mm long) says so there; a sketch tool's prompt (Midpoint Line in the design's sketch)
   is the line's text while the tool runs; with the sketch closed and a face selected, the
   selection read-out is. The ≡ menu's Messages page lists them, newest first (the refusal, the
   failed step, the tool's prompt); the stick scrolls it; Back goes back to the ≡ menu.
QJ the Quest journey (Fission180Tests/gui/quest_journey_steps.py, run last, in a design of its own): a
   whole modeling session driven only the way a person in the headset can: ≡ New; Y > Create
   Sketch and the laser on the XY square; a 2-point rectangle drawn with two laser clicks; Sketch
   Dimension, 60 typed on the VR keyboard into its box, Enter; Finish Sketch; Extrude, 10 Enter on
   the number pad; Fillet on an edge the laser picks, 2 Enter; Change Parameters (the palette's
   MODIFY fanned out by the laser): the extrude's cell double-clicked, 15 typed, OK; ≡ Save
   through Fission's dialog, the name typed; ≡ > File > Export, STEP, its name typed; ≡ x closes
   the design and ≡ Open opens it again through Qt's file dialog (a double-click into the folder,
   the file name typed): the same features, sizes and volume, and the STEP file holds the solid.
   Steps waiting for a fix made elsewhere are listed in its WAITING_FOR (a note says so).
At the end the harness quits: Quest mode closes the off-screen main window FreeCAD's own way
first (Qt's quit does not close off-screen windows), so FreeCAD ends cleanly; the runner checks
that FreeCAD's exit code is 0 and that Fission's crash marker is gone.

The result: quest_mode-result.json in FISSION180_SMOKE_OUT (the harness's), screenshots there.
"""

import ctypes
import gc
import os
import shutil
import sys
import tempfile
import zipfile

if os.environ.get("FISSION180_XR_PATH"):
    sys.path.insert(0, os.environ["FISSION180_XR_PATH"])

import FreeCAD as App  # noqa: E402
import FreeCADGui as Gui  # noqa: E402
from PySide import QtCore, QtWidgets  # noqa: E402

from Fission180Tests.gui import harness as h  # noqa: E402
from Fission180Tests.gui import quest_journey_steps  # noqa: E402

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


# -- O --------------------------------------------------------------------------------------------
def o_designs():
    from fission180 import quest_android, versions, versions_ui

    documents = os.environ.get("F180_SHARED_DOCUMENTS")
    if not documents:
        h.note("designs", "F180_SHARED_DOCUMENTS is not set (run through quest_mode_check.sh): not checked")
        return
    shared = os.path.join(documents, "Fission 180 Designs")
    h.check("O designs go to the shared Documents folder (all-files access given)",
            versions_ui.project_folder() == shared and os.path.isdir(shared), versions_ui.project_folder())
    h.check("O ... Save and Fission's file dialogs start there", versions_ui.start_folder() == shared,
            versions_ui.start_folder())
    recovery = versions_ui.recovery_folder()
    h.check("O ... recovery copies stay in the app's private folder", not versions.inside(documents, recovery),
            recovery)
    h.check("O ... no notice (the shared folder is used)", quest_android.status()["notices"] == [],
            quest_android.status()["notices"])
    # Without all-files access: the app's own folder (as before), a notice; then given again.
    saved = (list(quest_android.STATE["notices"]), list(quest_android.screen().notices))
    folder = quest_android.apply_designs_folder({"F180_SHARED_DOCUMENTS": documents, "F180_ALL_FILES_ACCESS": "0"})
    h.check("O without all-files access: the app's own folder, as before",
            folder == versions_ui.standard_designs_folder() == versions_ui.project_folder()
            and versions_ui.QUEST_DESIGNS_FOLDER is None, folder)
    notices = quest_android.status()["notices"]
    h.check("O ... with a notice that says how to give the access",
            len(notices) == 1 and "All files access" in notices[0] and "appops" in notices[0], notices)
    said = h.new_errors()  # (expected here: taken so the step's own error check does not count it)
    h.check("O ... and one report line (a warning)", len(said) == 1
            and "designs are saved in the app's own folder" in said[0], said)
    quest_android.STATE["notices"][:], quest_android.screen().notices[:] = saved
    folder = quest_android.apply_designs_folder()
    h.check("O access given again: the shared folder", folder == shared == versions_ui.project_folder(), folder)


# -- N --------------------------------------------------------------------------------------------
NO_RUNTIME = "the headset's VR runtime did not answer (XrResult -51)"  # (Fission180XR on a phone)


def n_no_vr():
    from fission180 import quest_android, quest_mode_core

    if qm().mode() != quest_mode_core.TEST_FAKE:
        h.note("status screen", "with Monado VR starts at launch: the pretend headset's run checks the screen")
        return
    from Fission180Tests.gui import fake_xr

    class NoRuntime(fake_xr.FakeXR):
        def start(self, root_address, cache_context, resolution_scale=1.0):
            self._note("start")
            return False, NO_RUNTIME

    S["screen"] = []
    quest_android.BRIDGE = S["screen"].append
    vv().XR_MODULE = NoRuntime()
    qm().try_start()
    S["vr_said"] = h.new_errors()  # (expected: VR's start problem, told once; checked in n_screen)


n_no_vr.done = lambda: S.get("screen") is None or bool(S["screen"])  # (Monado: no screen asked for)
n_no_vr.done_what = "the status screen shown"


def n_screen():
    if S.get("screen") is None:
        return
    text = S["screen"][-1]
    lines = text.splitlines()
    h.check("N VR could not start: the status screen says so at once (no VR runtime)",
            "VR could not start on this device: this device has no VR runtime." in lines, text)
    h.check("N ... with VR's own words", "(VR said: %s)" % NO_RUNTIME in lines, text)
    h.check("N ... the start steps reached", all("  [x] %s" % name in lines
                                                 for name in ("Python", "FreeCAD", "Fission", "Quest mode"))
            and "  [!] VR" in lines, text)
    h.check("N ... where designs go and where the logs are",
            any(line.startswith("Designs: ") for line in lines) and any("adb logcat" in line for line in lines), text)
    h.check("N ... shown once (each failure again has the same words)", len(S["screen"]) == 1, len(S["screen"]))
    said = S.get("vr_said") or []
    h.check("N ... and VR's problem told once in the report view", len(said) == 1 and NO_RUNTIME in said[0], said)
    h.check("N VR is not running", not vv().running())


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
    h.check("C VR's text keyboard is one of its layers (after the number pad), the message line the last",
            names == ["menus", "panels", "keypad", "keyboard", "pointer", "messages"], names)
    h.check("C ... none switched off", all(slot.on for slot in ctx.slots), names)
    guarded = qm().status()["guarded"]
    h.check("C every way out of VR is guarded", sorted(guarded) == ["close", "escape", "tell", "toggle"], guarded)
    if S.get("screen"):
        h.check("N VR started: the status screen is hidden", S["screen"][-1] == "", S["screen"][-1:])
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
    mark()


d_ways_out.done = frames_since(30)
d_ways_out.done_what = "30 more frames after the three ways out"


def d_still_on():
    from fission180 import quest_mode_core, vr_menus_core

    refused = qm().status()["refused"][S["refused_before"]:]
    h.check("D VR is still on", vv().running() and not vv().context().closing)
    h.check("D the VR command, View's button and Esc were each refused",
            refused == ["toggle", "toggle", "escape"], refused)
    h.check("D the ≡ menu's Close VR reads Quit Fission 180 (it quits: quest_exit_gui.py)",
            vr_menus_core.QUIT_LABEL == "Quit Fission 180", vr_menus_core.QUIT_LABEL)
    said = [quest_mode_core.exit_refused(why) for why in ("toggle", "escape")]
    listed = [(kind, text) for _stamp, kind, text in vm().history()]
    h.check("D ... each said in VR's message line too (the report view is not seen in the headset)",
            all(("refusal", text) in listed for text in said) and all(_line_has(text) for text in said),
            [text for text in said if ("refusal", text) not in listed or not _line_has(text)])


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


# -- M --------------------------------------------------------------------------------------------
def _frame_of(view):
    """The QMdiSubWindow a design's 3D view sits in, or None."""
    node = view.graphicsView()
    while node is not None and not node.isWindow():
        if node.inherits("QMdiSubWindow"):
            return node
        node = node.parentWidget()
    return None


def _unseen_parts():
    """{label: widget} of the main window's parts VR never shows, looked up here on their own
    (not with Quest mode's lookup): the ribbon bar, the status bar, the navigation bar, the resize
    grips, each 3D view's frame, the ViewCubes (inside the 3D view's drawing widget)."""
    main = Gui.getMainWindow()
    parts = {
        "the ribbon bar": main.findChild(QtWidgets.QToolBar, "Fission180RibbonBar"),
        "the status bar": main.statusBar(),
        "the navigation bar": main.findChild(QtWidgets.QWidget, "Fission180NavBar"),
    }
    for i, grip in enumerate(main.findChildren(QtWidgets.QWidget, "Fission180ResizeGrip")):
        parts["resize grip %d" % i] = grip
    for name in App.listDocuments():
        for i, view in enumerate(_views_of(name)):
            parts["the 3D view frame of %s (%d)" % (name, i)] = _frame_of(view)
    for i, cube in enumerate(main.findChildren(QtWidgets.QWidget, "Fission180ViewCube")):
        parts["ViewCube %d" % i] = cube
    return parts


class UnseenPaints(QtCore.QObject):
    """Paint events that reach a widget inside one of the parts VR never shows (a window of
    its own, a menu, is not inside: its own window); `total`: every paint event (it listens)."""

    def __init__(self, parts):
        super().__init__()
        self.kept = dict(parts)  # (held: PySide gives the same Python object for a widget only while one lives)
        self.parts = {id(widget): label for label, widget in parts.items() if widget is not None}
        self.seen = {}
        self.total = 0

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.Paint and obj.isWidgetType():
                self.total += 1
                node = obj
                while node is not None:
                    label = self.parts.get(id(node))
                    if label is not None:
                        key = "%s: %s" % (label, obj.metaObject().className())
                        self.seen[key] = self.seen.get(key, 0) + 1
                        break
                    if node.isWindow():
                        break
                    node = node.parentWidget()
        except Exception:
            pass
        return False


def _off_above(widget):
    """The widgets with updates off from `widget` up to its window (VR's picture of it would be
    blank)."""
    found = []
    node = widget
    while node is not None:
        if not node.updatesEnabled():
            found.append("%s#%s" % (node.metaObject().className(), node.objectName()))
        if node.isWindow():
            break
        node = node.parentWidget()
    return found


def _task_view():
    for widget in Gui.getMainWindow().findChildren(QtWidgets.QWidget):
        if widget.metaObject().className() == "Gui::TaskView::TaskView":
            return widget
    return None


def m_design():
    """A design with a body: a sketch (a square) and a Pad, as Extrude makes them."""
    import Part

    doc = App.newDocument("QuestPads")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    xy = [f for f in body.Origin.OriginFeatures if getattr(f, "Role", "") == "XY_Plane"][0]
    sketch.AttachmentSupport = [(xy, "")]
    sketch.MapMode = "FlatFace"
    corners = [App.Vector(0, 0, 0), App.Vector(60, 0, 0), App.Vector(60, 40, 0), App.Vector(0, 40, 0)]
    for k in range(4):
        sketch.addGeometry(Part.LineSegment(corners[k], corners[(k + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10.0
    doc.recompute()
    S["pads"] = doc.Name


m_design.done = lambda: vv().STATE.get("doc") == S.get("pads") and vv().context().view is not None
m_design.done_what = "VR shows the design with a Pad"


def m_unseen_quiet():
    from fission180 import browser_ui, timeline_ui

    parts = _unseen_parts()
    for label in ("the ribbon bar", "the status bar", "the navigation bar"):
        widget = parts[label]
        h.check("M %s has its updates off (VR never shows it)" % label, widget is not None
                and not widget.updatesEnabled(), widget)
    grips = [w for label, w in parts.items() if label.startswith("resize grip")]
    h.check("M ... and the resize grips", bool(grips) and not any(g.updatesEnabled() for g in grips), len(grips))
    frames = [w for label, w in parts.items() if label.startswith("the 3D view frame")]
    h.check("M ... and the 3D view's frame (VR draws the design itself)", bool(frames)
            and all(f is not None and not f.updatesEnabled() for f in frames), frames)
    status = qm().status()
    counted, kinds = status.get("quiet_parts", 0), status.get("unseen_found", ())
    h.check("M ... counted by Quest mode, every kind found", counted >= 11 and len(kinds) == 4, (counted, kinds))
    shown = {"the browser": browser_ui.widget(), "the timeline": timeline_ui.widget(), "the task panel": _task_view()}
    for label, widget in shown.items():
        h.check("M what VR shows keeps painting: %s has no part with updates off above it" % label,
                widget is not None and not _off_above(widget), _off_above(widget) if widget is not None else None)
    S["unseen_counter"] = UnseenPaints(parts)
    QtWidgets.QApplication.instance().installEventFilter(S["unseen_counter"])
    doc = App.getDocument(S["pads"])
    doc.openTransaction("Quest length")  # (a change as a person makes it: an undo step, a recompute)
    doc.getObject("Pad").Length = 15.0
    doc.commitTransaction()
    doc.recompute()
    browser_ui.widget().viewport().update()  # (the browser still repaints: the counter listens)
    mark()


m_unseen_quiet.done = frames_since(40)
m_unseen_quiet.done_what = "40 more frames after the design changed"


def m_no_paint():
    counter = S.pop("unseen_counter")
    QtWidgets.QApplication.instance().removeEventFilter(counter)
    h.check("M the paint counter listened: the browser (VR shows it) still repainted", counter.total >= 1,
            counter.total)
    h.check("M no paint event reached the parts VR never shows after the change (nor the ViewCube)",
            not counter.seen, counter.seen)


def _ribbon_group():
    """A visible group of the ribbon's active tab (ribbon_ui.GroupWidget: its name opens the
    group's drop-down menu)."""
    holder = Gui.getMainWindow().findChild(QtWidgets.QToolBar, "Fission180RibbonBar")
    for widget in holder.findChildren(QtWidgets.QWidget):
        if hasattr(widget, "open_menu") and hasattr(widget, "group") and widget.isVisible():
            return widget
    return None


def _panel_of(widget):
    from fission180 import vr_panels

    return next((p for p in vr_panels.live() if getattr(p, "widget", None) is widget), None)


def m_ribbon_menu():
    """A ribbon group's drop-down menu opened (as its name opens it, without a modal loop: the
    menu is built now, the first time, after the ribbon went quiet)."""
    group = _ribbon_group()
    S["ribbon_group"] = group.group.get("title") if group is not None else None
    menu = group.menu
    menu.popup(group.label.mapToGlobal(QtCore.QPoint(0, group.label.height())))
    S["ribbon_menu"] = menu


m_ribbon_menu.done = lambda: (S["ribbon_menu"].isVisible() and _panel_of(S["ribbon_menu"]) is not None
                              and _panel_of(S["ribbon_menu"])._digest is not None)
m_ribbon_menu.done_what = "the ribbon's drop-down menu shown in VR (its picture taken)"


def m_ribbon_menu_seen():
    menu = S["ribbon_menu"]
    h.check("M a ribbon drop-down menu is a window of its own that keeps painting",
            menu.isWindow() and menu.updatesEnabled() and _off(menu), S.get("ribbon_group"))
    panel = _panel_of(menu)
    h.check("M ... VR shows it as a panel", panel is not None)
    image = menu.grab().toImage()  # (what VR's panel takes: MirrorPanel.refresh)
    w, h_ = image.width(), image.height()
    colours = {image.pixel(x, y) for x in range(0, w, max(1, w // 16)) for y in range(0, h_, max(1, h_ // 16))}
    h.note("ribbon_menu", "%s: %d x %d, %d colours" % (S.get("ribbon_group"), w, h_, len(colours)))
    h.check("M ... and its picture is not blank (its entries drawn)", w > 8 and h_ > 8 and len(colours) >= 5,
            (w, h_, len(colours)))
    menu.close()


m_ribbon_menu_seen.done = lambda: not S["ribbon_menu"].isVisible() and _panel_of(S["ribbon_menu"]) is None
m_ribbon_menu_seen.done_what = "the ribbon's drop-down menu gone from VR"


# -- I --------------------------------------------------------------------------------------------
def qg():
    from fission180 import quest_gl

    return quest_gl


def i_one_context():
    general = App.ParamGet("User parameter:BaseApp/Preferences/Document")
    h.check("I FreeCAD's save thumbnail is off", not general.GetBool("SaveThumbnail", True),
            qg().status()["thumbnail_was"])
    status = qg().status()
    h.check("I the OpenGL guard is on the design's scene", status["scenes"] >= 1, status)
    h.check("I ... and saw no picture of it drawn outside VR's context", status["renders_outside_vr"] == 0
            and not status["told_outside"], status)
    if S["xr"] is None:  # (the real module draws the design: the guard sees VR's own pictures)
        h.check("I ... and saw VR draw it in VR's own context", status["renders_in_vr"] > 0, status)
    h.note("guard", "the guard's callback ran %d times (%d GL pictures, %d in VR's context) by frame %d"
           % (status["calls"], status["renders"], status["renders_in_vr"], frames()))
    S["save_dir"] = tempfile.mkdtemp(prefix="fission180-quest-")
    path = os.path.join(S["save_dir"], "QuestBox.FCStd")
    App.getDocument(S["doc"]).saveAs(path)
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
    h.check("I a saved design has no thumbnail (none drawn)", "GuiDocument.xml" in names
            and not any(n.startswith("thumbnails/") for n in names), names)
    _view, gl = _gl()
    h.check("I ... and saving made no OpenGL context for the 3D view", not _gl_made(gl))
    h.check("I ... nor drew the design outside VR's context", qg().status()["renders_outside_vr"] == 0,
            qg().status())


i_one_context.ready = lambda: qg().status()["scenes"] >= 1
i_one_context.ready_what = "the OpenGL guard on the design's scene (Quest mode's 1 s watch)"


def _raises(fn, *args):
    try:
        fn(*args)
    except Exception as exc:
        return exc
    return None


def i_turned_off():
    from fission180 import capture_ui, export
    from fission180.ai import bridge, executor

    words = "not available on the Quest"
    doc = App.getDocument(S["doc"])
    body = doc.addObject("PartDesign::Body", "QuestBody")  # (Export Everything and the AI's
    block = body.newObject("PartDesign::AdditiveBox", "QuestBlock")  # software render take bodies)
    block.Length, block.Width, block.Height = 40.0, 30.0, 20.0
    doc.recompute()
    target = os.path.join(S["save_dir"], "capture.png")
    exc = _raises(capture_ui.save, target, 96, 64)
    h.check("I Capture Image's picture is refused with a plain sentence", isinstance(exc, IOError)
            and words in str(exc) and not os.path.exists(target), exc)
    before = qg().status()["refused"].get("capture", 0)
    Gui.runCommand("Fission180_CaptureImage")
    box = qg().STATE["box"]
    h.check("I ... and its command says so in a message (a panel in VR) before any dialog",
            qg().status()["refused"].get("capture", 0) == before + 1 and capture_ui._state.get("dialog") is None
            and box is not None and box.isVisible() and words in box.text(), qg().status()["refused"])
    S["capture_box"] = box
    host = bridge.GuiHost()
    answer = executor.run("screenshot", {"width": 96, "height": 64}, host)
    h.check("I the AI's screenshot is refused and told what to use", answer.get("is_error")
            and "renderer software" in answer.get("text", ""), answer.get("text"))
    answer = executor.run("render", {"width": 96, "height": 64}, host)
    h.check("I the AI's render takes its software renderer (no second OpenGL context)",
            not answer.get("is_error") and "software renderer" in answer.get("text", "")
            and bool(answer.get("image_png_base64")), answer.get("text"))
    answer = executor.run("render", {"width": 96, "height": 64, "renderer": "window"}, host)
    h.check("I ... and the window renderer is refused with the reason", answer.get("is_error")
            and "renderer software" in answer.get("text", ""), answer.get("text"))
    asked = []
    folder = os.path.join(S["save_dir"], "export")
    written = export.export_everything(doc, folder, [body], asked.append, "QuestBox")
    h.check("I Export Everything writes its files without the picture", not asked and "png" not in written
            and "step" in written and os.path.isfile(written["step"]), sorted(written))
    from fission180 import animation_video

    exc = _raises(animation_video.check, App.getDocument(S["doc"]), {})
    h.check("I Publish Video is refused with a plain sentence", exc is not None and words in str(exc), exc)
    from fission180 import simulation_results_panels as sim

    exc = _raises(sim.save_animation, None, os.path.join(S["save_dir"], "a.gif"))
    h.check("I a simulation's animation is refused with a plain sentence", isinstance(exc, ValueError)
            and words in str(exc), exc)
    h.check("I a simulation report has no pictures", sim._pictures(None, S["save_dir"], (96, 64)) == []
            and sim._setup_picture(None, None, S["save_dir"], (96, 64)) == [])
    from fission180 import neon_selfcheck, neon_shader

    neon_shader.reset()
    ok, why = neon_shader.self_test()
    h.check("I the Neon rim light's self-test is not tried (no context of its own)",
            not ok and "not tried on the Quest" in why, why)
    report = neon_selfcheck.run()
    h.check("I the Neon self-check is not run (it measures the desktop 3D view)",
            "not run on the Quest" in report, report)
    reads = qg().status()["vr_reads"]
    gpu = neon_selfcheck.gpu_string()
    from fission180 import report_ui

    report_ui._state["gl"] = None
    line = report_ui.gl_info()
    h.check("I the graphics are read through VR's own context (the report's OpenGL line too)",
            qg().status()["vr_reads"] == reads + 2 and line not in ("", "unknown") and gpu == line, (gpu, line))
    status = qg().status()
    h.check("I every guard is in (none renamed)", not status["missing"] and len(status["wrapped"]) >= 15,
            status)
    h.check("I none of this drew the design outside VR's context", status["renders_outside_vr"] == 0, status)



def i_capture_box():
    box = S["capture_box"]
    h.check("I Capture Image's message is shown in VR as a panel", _mirrored(box))
    box.done(0)


i_capture_box.ready = lambda: _mirrored(S["capture_box"])
i_capture_box.ready_what = "Capture Image's message shown in VR"
i_capture_box.done = lambda: not S["capture_box"].isVisible() and not _mirrored(S["capture_box"])
i_capture_box.done_what = "Capture Image's message gone from VR"


def _guard_lines():
    return h.report_text().count("drew a design in an OpenGL context that is not VR's")


def i_guard():
    """FreeCAD's own off-screen picture (what Std_ViewScreenShot and TechDraw's 3D view do): the
    guard sees Coin draw the design in another context and says so once."""
    view, _gl_widget = _gl()
    S["guard_lines"] = _guard_lines()
    for k in range(2):
        view.saveImage(os.path.join(S["save_dir"], "raw%d.png" % k), 96, 64, "Current")


i_guard.done = lambda: _guard_lines() >= 1
i_guard.done_what = "the guard's line in the report view"


def i_guard_once():
    status = qg().status()
    h.check("I FreeCAD's own off-screen picture: the guard saw Coin draw outside VR's context",
            status["told_outside"] and status["renders_outside_vr"] >= 2, status)
    h.check("I ... and said so once (not for each picture)", _guard_lines() == 1, _guard_lines())
    _view, gl = _gl()
    h.check("I ... the 3D view's own context still never made", not _gl_made(gl))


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
    h.check("F ... and it is Qt's modal window while open", QtWidgets.QApplication.activeModalWidget() is box,
            QtWidgets.QApplication.activeModalWidget())
    S["modal_freed"] = qm().status()["modal_freed"]
    box.done(0)


f_off_screen.done = lambda: not S["box"].isVisible() and not _mirrored(S["box"])
f_off_screen.done_what = "the message box gone from VR"


def f_closed():
    modal = QtWidgets.QApplication.activeModalWidget()
    h.check("F a closed message box is no longer Qt's modal window (QApplication.activeModalWidget())",
            modal is None, None if modal is None else (modal.metaObject().className(), modal.windowTitle()))
    h.check("F ... taken off Qt's list of modal windows by Quest mode (Qt's off-screen hide skips it)",
            qm().status()["modal_freed"] == S["modal_freed"] + 1, (S["modal_freed"], qm().status()["modal_freed"]))


# -- J --------------------------------------------------------------------------------------------
def _off(widget):
    handle = widget.windowHandle()
    return widget.testAttribute(QtCore.Qt.WA_DontShowOnScreen) and (handle is None or not handle.isExposed())


def j_menu():
    main = Gui.getMainWindow()
    menu = QtWidgets.QMenu(main)
    menu.addAction("Quest item one")
    menu.addAction("Quest item two")
    menu.popup(main.mapToGlobal(QtCore.QPoint(120, 120)))
    S["menu"] = menu


j_menu.done = lambda: S["menu"].isVisible() and _mirrored(S["menu"])
j_menu.done_what = "the menu shown in VR as a panel"


def j_menu_seen():
    menu = S["menu"]
    h.check("J a menu (a pop-up) is off the screen", _off(menu))
    h.check("J ... and VR shows it as a panel", _mirrored(menu))
    S["freed"] = qm().status()["focus_freed"]
    menu.close()


j_menu_seen.done = lambda: not S["menu"].isVisible() and not _mirrored(S["menu"])
j_menu_seen.done_what = "the menu gone from VR"


def _focus_in(window):
    focus = QtWidgets.QApplication.focusWidget()
    return focus is not None and (focus is window or window.isAncestorOf(focus))


def j_menu_closed():
    h.check("J a closed menu keeps no keyboard focus (no window is active on the Quest to take it back)",
            not _focus_in(S["menu"]), QtWidgets.QApplication.focusWidget())


def j_combo():
    dialog = QtWidgets.QDialog(Gui.getMainWindow())
    dialog.setWindowTitle("Choose")
    layout = QtWidgets.QVBoxLayout(dialog)
    combo = QtWidgets.QComboBox()
    combo.addItems(["Steel", "Aluminium", "Plastic"])
    layout.addWidget(combo)
    dialog.open()
    S.update(choose=dialog, combo=combo)


j_combo.done = lambda: S["choose"].isVisible() and _mirrored(S["choose"])
j_combo.done_what = "the dialog with a combo box shown in VR"


def _drop_down():
    return S["combo"].view().window()


def j_combo_open():
    S["combo"].showPopup()


j_combo_open.done = lambda: _drop_down().isVisible() and _mirrored(_drop_down())
j_combo_open.done_what = "the combo box's drop-down list shown in VR"


def j_combo_seen():
    from fission180 import vr_windows

    drop = _drop_down()
    h.check("J a combo box's drop-down list is a pop-up window of its own", drop.isWindow()
            and drop is not S["choose"] and vr_windows.window_kind(drop) == "popup",
            drop.metaObject().className())
    h.check("J ... off the screen", _off(drop))
    h.check("J ... and VR shows it as a panel", _mirrored(drop))
    S["combo"].hidePopup()


j_combo_seen.done = lambda: not _drop_down().isVisible() and not _mirrored(_drop_down())
j_combo_seen.done_what = "the drop-down list gone from VR"


def j_combo_closed():
    h.check("J a closed drop-down list keeps no keyboard focus either (VR's number pad looks for the "
            "field the laser clicked only while no widget has it)", not _focus_in(_drop_down()),
            QtWidgets.QApplication.focusWidget())
    h.check("J ... let go by Quest mode", qm().status()["focus_freed"] >= S["freed"] + 1, qm().status())
    S["choose"].done(0)


j_combo_closed.done = lambda: not S["choose"].isVisible() and not _mirrored(S["choose"])
j_combo_closed.done_what = "the dialog gone from VR"


def vm():
    from fission180 import vr_messages

    return vr_messages


def _messages_layer():
    ctx = vv().context()
    for slot in (ctx.slots if ctx is not None else []):
        if slot.name == "messages":
            return slot.layer
    return None


def _line_has(text):
    """VR's message line drew `text`, shows it, or has it waiting its turn."""
    layer = _messages_layer()
    if layer is None:
        return False
    return (any(t == text for t, _kind in vm().drawn()) or (vm().showing() or ("", ""))[0] == text
            or any(e.text == text for e in layer.line.queue))


def _drawn(text):
    """VR's message line drew `text` (as a message): its kind, else None."""
    return next((kind for t, kind in reversed(vm().drawn()) if t == text), None)


def _tooltip():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget.isVisible() and widget.windowType() == QtCore.Qt.ToolTip and widget.metaObject().className() == "QTipLabel":
            return widget
    return None


def j_tooltip():
    main = Gui.getMainWindow()
    QtWidgets.QToolTip.showText(main.mapToGlobal(QtCore.QPoint(60, 60)), "A Quest tooltip", main)


j_tooltip.done = lambda: _tooltip() is not None and _drawn("A Quest tooltip") is not None
j_tooltip.done_what = "Qt's tooltip shown, its text drawn in VR's message line"


def j_tooltip_seen():
    tip = _tooltip()
    h.check("J a tooltip is off the screen too", _off(tip))
    # vr_windows leaves Qt.ToolTip windows out, on the PC too (vr-only-gaps.md gap 2): their text goes
    # to VR's message line instead (on the Quest only: there every tooltip was shown on purpose)
    h.note("tooltip", "VR shows tooltip windows as panels: %s (their text: VR's message line)" % _mirrored(tip))
    h.check("J ... its text shows in VR's message line, in the warning colour",
            _drawn("A Quest tooltip") == "refusal", vm().drawn()[-3:])
    QtWidgets.QToolTip.hideText()


j_tooltip_seen.done = lambda: _tooltip() is None
j_tooltip_seen.done_what = "the tooltip gone"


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
    _laser_click(S["number"])  # (the number field clicked with the laser: the number pad's)


g_password_hidden.done = _pad_visible
g_password_hidden.done_what = "the number pad comes for the number field clicked"


def _laser_click(widget):
    """A trigger press and release on the widget through its window's panel in VR (what the
    panels layer calls when the laser points there)."""
    from fission180 import vr_panels

    window = widget.window()
    panel = next(p for p in vr_panels.live() if getattr(p, "widget", None) is window)
    x, y = panel.panel_pixel(widget.mapTo(window, widget.rect().center()))
    panel._press("left", x, y)
    panel._release("left", x, y)


def _plane_rect(panel):
    """(x0, y0, x1, y1) of a panel on the left controller, in the panels' plane."""
    from fission180 import vr_math as m
    from fission180 import vr_panels

    local = m.pose_mul(m.pose_inverse(vr_panels.hand_frame()), panel.pose)[0]
    w, h_ = panel.width_m / 2.0, panel.height_m / 2.0
    return (local[0] - w, local[1] - h_, local[0] + w, local[1] + h_)


def _pad_panel():
    for slot in vv().context().slots:
        if slot.name == "keypad":
            return slot.layer.panel
    return None


def g_pad_and_keyboard():
    from fission180 import vr_keyboard_core as core

    kb, pad = keyboard(), _pad_panel()
    both = kb.visible() and pad is not None and pad.visible
    h.note("grace", "keyboard and number pad both shown at this moment: %s" % both)
    a, b = _plane_rect(kb.panel), _plane_rect(pad)
    h.check("G the keyboard and the number pad never overlap (both on screen when the focus moves)",
            not core.overlap(a, b), (a, b))
    h.check("G ... the keyboard below the pad", a[3] <= b[1] + 1e-9, (a, b))


g_pad_and_keyboard.done = lambda: not keyboard().visible()
g_pad_and_keyboard.done_what = "the keyboard goes for a number field (the number pad's)"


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


# -- K --------------------------------------------------------------------------------------------
def k_headset_ends():
    """(the pretend headset) The headset ends the VR session (on the Quest: the person took it
    off long enough, or the runtime stopped it): Quest mode starts VR again."""
    if S["xr"] is None:
        h.note("restart", "with Monado the session is not ended here (the pretend headset's run checks it)")
        return
    S["ends_before"] = qm().status()["vr_ends"]
    S["starts_before"] = qm().status()["vr_starts"]
    S["xr"].end = "the pretend headset ended the session (test)"


def _back():
    status = qm().status()
    return (vv().running() and status["vr_ends"] > S["ends_before"] and status["vr_starts"] > S["starts_before"]
            and vv().STATE["frames"] >= 5)


k_headset_ends.done = lambda: S["xr"] is None or _back()
k_headset_ends.done_what = "VR started again by Quest mode, 5 frames shown"


def k_back():
    if S["xr"] is None:
        return
    status = qm().status()
    h.check("K the headset ended the session and Quest mode started VR again",
            status["vr_ends"] == S["ends_before"] + 1 and status["vr_starts"] == S["starts_before"] + 1
            and vv().running(), status)
    h.check("K ... said in the report view", "Quest mode: VR ended" in h.report_text())
    h.check("K ... the design in front shown again", vv().STATE.get("doc") == S["doc"], vv().STATE.get("doc"))
    names = [slot.name for slot in vv().context().slots]
    h.check("K ... with the keyboard among its layers", "keyboard" in names, names)
    xr = S["xr"]
    h.check("K ... the module's contract kept", not xr.problems and xr.stray_renders == 0, xr.problems)


# -- H --------------------------------------------------------------------------------------------
def h_cache():
    freed = qm().status()["cache_freed"]
    h.check("H the source cache was emptied once the start settled", freed is not None, freed)
    if freed is not None:
        h.note("cache", "files %d, characters %d emptied" % tuple(freed))
    h.check("H VR still on at the end", vv().running())


h_cache.ready = lambda: qm().status()["cache_freed"] is not None
h_cache.ready_what = "the start to settle and the cache to be emptied"


# -- L --------------------------------------------------------------------------------------------
PI5 = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "examples", "pi5-case", "pi5_case.FCStd")
L_MB_LIMIT = 25.0  # (measured: 17.4 MB with the second view in Quest mode; the design alone 59 MB on the desktop)


class _MallInfo2(ctypes.Structure):
    _fields_ = [(name, ctypes.c_size_t) for name in (
        "arena", "ordblks", "smblks", "hblks", "hblkhd", "usmblks", "fsmblks", "uordblks", "fordblks", "keepcost")]


def _malloc_in_use():
    """glibc's bytes in use (mallinfo2: small blocks and mmapped ones), or None (not glibc)."""
    try:
        libc = ctypes.CDLL("libc.so.6")
        libc.mallinfo2.restype = _MallInfo2
        info = libc.mallinfo2()
        return int(info.uordblks + info.hblkhd)
    except Exception:
        return None


def _views_of(name):
    gdoc = Gui.getDocument(name) if name in App.listDocuments() else None
    return list(gdoc.mdiViewsOfType("Gui::View3DInventor")) if gdoc is not None else []


def l_open():
    """pi5_case (a copy) opened, then a second 3D view of it."""
    gc.collect()
    S["malloc_before"] = _malloc_in_use()
    folder = tempfile.mkdtemp(prefix="fission180-quest-pi5-")
    path = os.path.join(folder, "pi5_case.FCStd")
    shutil.copyfile(PI5, path)
    S["pi5"] = App.openDocument(path).Name
    mark()


l_open.done = lambda: len(_views_of(S.get("pi5"))) >= 1 and frames_since(10)()
l_open.done_what = "pi5_case open in a 3D view, 10 frames shown"


def l_second_view():
    Gui.runCommand("Std_ViewCreate")  # (of the design in front: pi5_case, just opened)
    mark()


l_second_view.done = lambda: len(_views_of(S["pi5"])) >= 2 and frames_since(40)()
l_second_view.done_what = "a second 3D view of pi5_case, 40 frames shown"


def l_no_context():
    views = _views_of(S["pi5"])
    h.check("L pi5_case has two 3D views", len(views) == 2, len(views))
    made = []
    for name in App.listDocuments():
        for view in _views_of(name):
            gl = view.graphicsView().viewport()
            if not gl.inherits("QOpenGLWidget") or _gl_made(gl) or gl.updatesEnabled():
                made.append((name, gl.metaObject().className(), gl.updatesEnabled()))
    h.check("L no 3D view of any design made its OpenGL context (each a quiet view)", not made, made)
    loud = [(name, _frame_of(view)) for name in App.listDocuments() for view in _views_of(name)
            if _frame_of(view) is None or _frame_of(view).updatesEnabled()]
    h.check("L ... and each 3D view's frame has its updates off, the second view's too (M)", not loud, loud)
    gc.collect()
    after = _malloc_in_use()
    if S.get("malloc_before") is not None and after is not None:
        grown = (after - S["malloc_before"]) / 1e6
        h.note("memory", "pi5_case and a second 3D view: %.1f MB more in use" % grown)
        h.check("L ... and the memory in use grew by less than %.0f MB" % L_MB_LIMIT, grown < L_MB_LIMIT,
                "%.1f MB" % grown)
    h.check("L VR still on", vv().running())


# -- N --------------------------------------------------------------------------------------------
def n_refused():
    """A tool picked in VR that cannot start here: Line with no sketch open, run as the Y palette
    runs a tool (ribbon_ui.run, what the ribbon's button runs)."""
    from fission180 import ribbon_ui

    ctx = vv().context()
    S["buzzes_before"] = len(ctx.buzzes)
    ribbon_ui.run(("Sketcher_CreateLine", None), "Line")


def _refusal_drawn():
    return next((t for t, kind in reversed(vm().drawn()) if "cannot start here" in t), None)


n_refused.done = lambda: _refusal_drawn() is not None
n_refused.done_what = "the refusal drawn in VR's message line"


def n_refused_seen():
    text = _refusal_drawn()
    S["refusal"] = text
    h.check("N a tool that cannot start says why in VR's message line, in the warning colour",
            _drawn(text) == "refusal", text)
    layer = _messages_layer()
    ctx = vv().context()
    h.check("N ... on the right controller (the line's picture hangs under its scale label)",
            layer.drawn is not None and layer.drawn.parent is ctx.room.right and layer.drawn.size[0] > 0.02,
            layer.drawn.size if layer.drawn is not None else None)
    buzzes = ctx.buzzes[S["buzzes_before"]:]
    h.check("N ... with a short buzz on the right controller (look at the line)",
            any(hand == 1 for hand, _seconds, _strength in buzzes), buzzes)
    h.check("N ... the desktop's tip told it too (commands.tell still ran: its report line)",
            text in h.report_text(), text)


def n_failure():
    """A step that fails in a recompute: the Pad made 0 mm long."""
    doc = App.getDocument(S["pads"])
    doc.getObject("Pad").Length = 0.0
    doc.recompute()


def _failure_drawn():
    return next((t for t, kind in reversed(vm().drawn()) if t.startswith("Pad failed")), None)


n_failure.done = lambda: _failure_drawn() is not None
n_failure.done_what = "the failed Pad said in VR's message line"


def n_failure_seen():
    text = _failure_drawn()
    S["failure"] = text  # (no note of it: the harness takes a report line saying "failed" for an error)
    h.check("N a step that fails in a recompute says so in VR's message line, in the warning colour",
            _drawn(text) == "error", text)
    doc = App.getDocument(S["pads"])
    doc.getObject("Pad").Length = 15.0
    doc.recompute()


n_failure_seen.done = lambda: "Invalid" not in App.getDocument(S["pads"]).getObject("Pad").State
n_failure_seen.done_what = "the Pad built again"


def n_sketch():
    """The design's sketch opened for editing (as a double-click on it does)."""
    doc = App.getDocument(S["pads"])
    Gui.getDocument(doc.Name).setEdit(doc.getObject("Sketch").Name)


def _session():
    from fission180 import sketch_mode

    return sketch_mode.current()


n_sketch.done = lambda: _session() is not None
n_sketch.done_what = "Fission's sketch mode on in the sketch"


def n_tool():
    Gui.runCommand("Fission180_SketchMidpointLine")


def _tool():
    from fission180 import sketch_draw

    return sketch_draw.current_tool()


def _prompt():
    tool = _tool()
    hint = getattr(tool, "hint", None) if tool is not None else None
    return getattr(hint, "prompt", "") if hint is not None else ""


n_tool.done = lambda: bool(_prompt()) and vm().showing() == (_prompt(), "prompt")
n_tool.done_what = "the Midpoint Line tool's prompt shown in VR's message line"


def n_tool_seen():
    prompt = _prompt()
    S["prompt"] = prompt
    h.check("N a sketch tool's prompt (beside the pointer on the desktop) is VR's message line's text",
            vm().showing() == (prompt, "prompt") and "Midpoint" in prompt, (vm().showing(), prompt))
    layer = _messages_layer()
    h.check("N ... drawn, not fading (it lasts as long as the tool runs)",
            layer.drawn is not None and layer.drawn.shown and layer.drawn.alpha == 1.0,
            (layer.drawn.shown, layer.drawn.alpha) if layer.drawn is not None else None)
    from fission180 import sketch_mode

    sketch_mode.finish_sketch()


n_tool_seen.done = lambda: _session() is None and Gui.ActiveDocument.getInEdit() is None
n_tool_seen.done_what = "the sketch finished"


def n_readout():
    """A face of the Pad selected: the selection read-out says its area."""
    h.check("N the tool's prompt left VR's message line with the tool", (vm().showing() or ("", ""))[1] != "prompt",
            vm().showing())
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.getDocument(S["pads"]).getObject("Pad"), "Face6")


def _readout():
    from fission180 import properties_readout_ui, vr_messages_core

    return vr_messages_core.clean(properties_readout_ui.text())


n_readout.done = lambda: bool(_readout()) and vm().showing() == (_readout(), "readout")
n_readout.done_what = "the selection read-out shown in VR's message line"


def n_readout_seen():
    h.note("readout", _readout())
    h.check("N the selection read-out is VR's message line's text (no message to show)",
            vm().showing() == (_readout(), "readout"), (vm().showing(), _readout()))
    Gui.Selection.clearSelection()


n_readout_seen.done = lambda: (vm().showing() or ("", ""))[1] != "readout"
n_readout_seen.done_what = "the read-out gone from the line with the selection"


def _menu_ui():
    for slot in vv().context().slots:
        if slot.name == "menus":
            return slot.layer.menu
    return None


def n_menu():
    vv().context().open_panel.open("menu")


n_menu.done = lambda: _menu_ui() is not None and _menu_ui().shown and _menu_ui().model is not None
n_menu.done_what = "the ≡ menu open"


def _laser_click_menu(action):
    """The laser + trigger on a button of the ≡ menu (what the panels layer calls)."""
    panel, x, y = _menu_ui().spot(action)
    panel.on_press("left", x, y)
    panel.on_release("left", x, y)


def n_messages():
    _laser_click_menu(("messages_page",))


def _page():
    from fission180 import vr_menus_core

    menu = _menu_ui()
    return menu.model if menu is not None and isinstance(menu.model, vr_menus_core.MessagesMenu) else None


n_messages.done = lambda: _page() is not None and _menu_ui().panel is not None and _menu_ui().panel.visible
n_messages.done_what = "the ≡ menu's Messages page shown"


def n_messages_seen():
    from fission180 import vr_messages_core

    page, menu = _page(), _menu_ui()
    entries = list(menu.data[1])  # (what the page was made from: vr_messages.history(), newest first)
    texts = [text for _stamp, _kind, text in entries]
    kinds = dict((text, kind) for _stamp, kind, text in entries)
    h.check("N ≡ Messages lists the refused tool, as a refusal", kinds.get(S.get("refusal")) == "refusal",
            S.get("refusal"))
    h.check("N ... the failed step, as a problem", kinds.get(S.get("failure")) == "error", S.get("failure"))
    h.check("N ... the sketch tool's prompt (Fission's report line of it)",
            any(S.get("prompt") and S["prompt"] in text for text in texts), S.get("prompt"))
    order = [texts.index(S[key]) if S.get(key) in texts else -1 for key in ("refusal", "failure")]
    h.check("N ... newest first", -1 not in order and order[1] < order[0], order)
    first = vr_messages_core.wrap(texts[0], vr_menus_core().message_chars(), 3)[0] if texts else None
    h.check("N ... its newest message at the top, with its time",
            bool(page.lines) and page.lines[0][2] == first and page.lines[0][1] == entries[0][0],
            (page.lines[:1], first))
    out = {}
    menu.state(out)
    h.check("N ... (the menu's state says so)", out.get("menu_page") == "messages" and bool(out.get("messages")),
            out.get("menu_page"))
    S["scroll_limit"] = page.scroll_limit
    if page.scroll_limit:
        menu.panel.on_wheel(-1)  # (the right stick pulled back over the page: further down the list)


n_messages_seen.done = lambda: not S["scroll_limit"] or (_page() is not None and _page().scroll > 0)
n_messages_seen.done_what = "the Messages page scrolled by the stick"


def n_back():
    if S["scroll_limit"]:
        h.check("N the stick scrolls the Messages page",
                _page().scroll == min(vr_menus_core().SCROLL_LINES, S["scroll_limit"]), _page().scroll)
    _laser_click_menu(("back",))


n_back.done = lambda: _menu_ui().page == "main" and _page() is None
n_back.done_what = "back on the ≡ menu's main page"


def n_closed():
    h.check("N Back goes back to the ≡ menu (it stays open)", _menu_ui().shown)
    vv().context().open_panel.close()


n_closed.done = lambda: not _menu_ui().shown
n_closed.done_what = "the ≡ menu closed"


def vr_menus_core():
    from fission180 import vr_menus_core as core

    return core


STEPS = [a_at_start, b_windows, o_designs, n_no_vr, n_screen, c_vr, c_running, d_ways_out, d_still_on, e_design, e_quiet_view, e_no_paint,
         e_picture, i_one_context, i_turned_off, i_capture_box, i_guard, i_guard_once, f_message, f_off_screen,
         f_closed, j_menu,
         j_menu_seen, j_menu_closed, j_combo, j_combo_open, j_combo_seen, j_combo_closed, j_tooltip,
         j_tooltip_seen, g_dialog, g_keyboard_place,
         g_backspace, g_password, g_password_typed, g_password_hidden, g_pad_and_keyboard, g_enter, g_press_enter,
         g_done, k_headset_ends, k_back, h_cache, l_open, l_second_view, l_no_context, m_design, m_unseen_quiet,
         m_no_paint, m_ribbon_menu, m_ribbon_menu_seen, n_refused, n_refused_seen, n_failure, n_failure_seen,
         n_sketch, n_tool, n_tool_seen, n_readout, n_readout_seen, n_menu, n_messages, n_messages_seen, n_back,
         n_closed]
STEPS += quest_journey_steps.STEPS  # (last: the Quest journey, in a design of its own)
h.run("quest_mode", STEPS, paced_by="state")
