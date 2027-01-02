# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flat mode (fission180/flat_mode.py) on a PC: Fission started as if it ran on a PHONE (Android,
no VR runtime): FISSION180_TEST_QUEST_MODE=fake (Quest mode's start-up, as on Android) and
FISSION180_TEST_PHONE=1 (the device is not a headset and the VR module's probe answers "no VR
runtime"), in a real FreeCAD window on a virtual screen. Run by
tools/fission180/android/flat_mode_check.sh.

What is checked:
A  flat mode was chosen at window start, for the pretend phone's reason; Quest mode did not run
   its window steps (no window off the screen, VR's start never scheduled).
B  the main window is on the screen (not WA_DontShowOnScreen, exposed), full screen; Qt's
   on-screen keyboard is on (Android's keyboard opens for a text box); Qt's own file dialogs.
   The screen's size and the interface size are in the log. Settings reach the settings file
   at once (a phone ends an app without a clean exit): when Fission leaves the front (Qt's
   application state) and when Preferences keeps a change.
   Fission's symbol fonts went in at window start (android_fonts: Android drew boxes for the
   backspace key's sign and the ribbon's triangles), first in Qt's Android fallback lists, and
   every character Fission shows (android_fonts_core.ui_characters) gets a glyph from Qt here
   (the GUI tests' fonts are DejaVu only: ten technical signs need Fission's Noto fonts). Qt's
   Android lookup itself is checked by tools/fission180/android/android_fonts_check.sh.
C  a design (a box): the flat screen sits in its 3D view, has an OpenGL context and draws it
   (its picture is not blank: the box's colours are in it); the 3D view's own OpenGL widget made
   no context; a pick at the view's middle still finds the box (touches go to the view).
C2 FreeCAD's on-top layer (So3DAnnotation: drag arrows, angle discs, Create Sketch's plane squares)
   is drawn: a red cube put in it shows in the flat screen's picture.
D  one OpenGL context draws Coin: every picture of the design was drawn in the flat screen's
   context (quest_gl's guard), and no other OpenGL widget made a context. A second design: the
   screen moves into its view (same context), draws it; back to the first: the same.
E  the off-screen renderers stay off as on the Quest: FreeCAD's save thumbnail, Capture Image (its
   message in plain words: what cannot be done on a phone and what to do instead, no "OpenGL").
F  Android's Back key: closes an open dialog (Esc), is never left to Android (accepted); with
   nothing open the first press says how to quit and does not quit.
G  VR is never started: the VR command (with a pretend headset given to vr_view) is refused,
   Quest mode's own start refuses too, VR is off at the end.
H  with nothing changing, the flat screen draws nothing (no picture loop).
I  the phone's workspaces (quest_shell_core.PHONE: no FEM, no CAM in the APK): the workspace menu
   offers Design, Animation, Drawing and View, not Simulation nor Render, and one line says
   they are on the PC; no SETUP, RESULTS, MILLING or RENDER tab is made; none of their commands is in the
   command search or Preferences' keyboard shortcuts; DRAWING > EXPORT and the Export dialog offer
   no DWG (it needs a program on a PC), drawings stay (New Drawing, Export PDF / DXF). New
   Simulation Study, New Setup and the workspace switch itself only say where they are: the design
   stays in Design; Ctrl+] passes them by. A design with a study, a setup and scene settings, saved, closed and opened again,
   keeps them.
J  Save on the phone: the Save window's buttons in Android's order (Cancel before Save: played
   here, versions_input.use_button_layout; Qt on the phone lays them out so); Save is its Enter
   button; a name typed and the Enter key in it (what Android's keyboard sends: Qt's Key_Return):
   the design is saved under that name (it was Cancel: the window closed without saving, Luca on
   the Quest, 2026-12-15).
At the end the harness quits (Qt closes the on-screen main window FreeCAD's own way).

The result: flat_mode-result.json in FISSION180_SMOKE_OUT (the harness's), screenshots there.
"""

import os  # noqa: E402
import re  # noqa: E402
import tempfile  # noqa: E402

import FreeCAD as App  # noqa: E402
import FreeCADGui as Gui  # noqa: E402
from PySide import QtCore, QtGui, QtWidgets  # noqa: E402

from Fission180Tests.gui import harness as h  # noqa: E402
from Fission180Tests.gui import versions_input as vi  # noqa: E402

S = {}


def fm():
    from fission180 import flat_mode

    return flat_mode


def qm():
    from fission180 import quest_mode

    return quest_mode


def _gl_made(widget):
    """QOpenGLWidget::isValid() through the C++ function (PySide gives FreeCAD's widget as a plain
    QWidget): True once the widget made its OpenGL context (quest_mode_gui.py's way)."""
    import ctypes

    import shiboken6

    with open("/proc/self/maps", "r", encoding="utf-8") as maps:
        path = next(line.split()[-1] for line in maps if "libQt6OpenGLWidgets.so" in line)
    is_valid = ctypes.CDLL(path)._ZNK13QOpenGLWidget7isValidEv
    is_valid.restype, is_valid.argtypes = ctypes.c_bool, [ctypes.c_void_p]
    return bool(is_valid(shiboken6.getCppPointer(widget)[0]))


def _address(obj):
    import shiboken6

    return int(shiboken6.getCppPointer(obj)[0]) if obj is not None else None


def _gl_widgets():
    return [w for w in QtWidgets.QApplication.allWidgets() if w.inherits("QOpenGLWidget")]


def _made_contexts():
    return [(w.objectName() or w.metaObject().className()) for w in _gl_widgets() if _gl_made(w)]


def _screen():
    return fm().STATE["screen"]


def _view_gl(doc_name):
    view = Gui.getDocument(doc_name).ActiveView
    return view, view.graphicsView().viewport()


# -- A --------------------------------------------------------------------------------------------
def a_chosen():
    from fission180 import flat_mode_core

    status = fm().status()
    h.check("A flat mode was chosen", fm().active() and status["display"] == flat_mode_core.FLAT, status)
    h.check("A ... because the pretend phone has no VR runtime", "no VR runtime" in status["reason"]
            and status["headset"] is False and status["probe"] is not None and not status["probe"][0],
            (status["reason"], status["headset"], status["probe"]))
    h.check("A ... said in the report view", "Flat mode:" in h.report_text())
    q = qm().status()
    h.check("A Quest mode ran none of its window steps (no window off the screen, VR's start not "
            "scheduled)", q["off_screen"] == 0 and q["gui_steps"] is None and not q["launched"], q)
    steps = status["steps"] or {}
    h.check("A every flat step was done", steps.get("failed") == [] and steps.get("skipped") == [], steps)


a_chosen.ready = lambda: fm().status()["start_steps"] is not None
a_chosen.ready_what = "flat mode's start once FreeCAD runs"


# -- B --------------------------------------------------------------------------------------------
def b_window():
    main = Gui.getMainWindow()
    app = QtWidgets.QApplication.instance()
    h.check("B the main window is on the screen (not WA_DontShowOnScreen)",
            not main.testAttribute(QtCore.Qt.WA_DontShowOnScreen))
    handle = main.windowHandle()
    h.check("B ... shown and exposed", main.isVisible() and handle is not None and handle.isExposed(),
            (main.isVisible(), handle.isExposed() if handle is not None else None))
    h.check("B ... full screen", main.isFullScreen(), (str(main.windowState()), main.geometry()))
    h.check("B Qt's on-screen keyboard is on (Android's keyboard opens for a text box)", app.autoSipEnabled())
    h.check("B Qt's own file dialogs", QtWidgets.QApplication.testAttribute(QtCore.Qt.AA_DontUseNativeDialogs))
    start = fm().status()["start_steps"] or {}
    h.check("B the screen's start steps were done", start.get("failed") == [], start)
    h.check("B a phone or a tablet was named", fm().status()["kind"] in ("phone", "tablet"), fm().status()["kind"])
    from fission180 import memory_note, touch_input

    h.check("B the touch gestures are on (touch_input)", touch_input.installed(), touch_input.installed())
    h.check("B memory was written down when the window came up",
            any(n.startswith("Memory (window up") for n in memory_note.STATE["notes"]), memory_note.STATE["notes"][:2])
    h.note("status screen", str(fm().status()["status_screen"]))
    h.check("B gl4es is left alone on a PC (desktop OpenGL; on Android it starts on the flat screen's context)",
            fm().status()["gl4es"] in ("", "not Android: Coin uses desktop OpenGL") and fm().STATE["gl4es"] is None,
            fm().status()["gl4es"])
    import os

    path = os.path.join(os.environ.get("F180_RESULTS_DIR", ""), fm().STATE_FILE)
    text = open(path, encoding="utf-8").read() if os.path.isfile(path) else None
    h.check("B the results folder says flat with the window up (display-state.txt)",
            text is not None and text.startswith("flat: window up"), text)


def _box(char, font):
    """True when Qt draws CHAR in FONT as a box (no font of its lookup has it)."""
    layout = QtGui.QTextLayout(char, font)
    layout.beginLayout()
    layout.createLine()
    layout.endLayout()
    runs = layout.glyphRuns()
    return not runs or any(0 in run.glyphIndexes() for run in runs)


def b_symbols():
    import fission180
    from fission180 import android_fonts, android_fonts_core

    state = android_fonts.STATE
    families = android_fonts_core.families()
    h.check("B Fission's symbol fonts went in at window start (android_fonts)",
            qm().STATE["fonts"] is True and state["installed"] and state["families"] == families,
            (qm().STATE["fonts"], state["families"], state["failed"]))
    listed = os.environ.get("QT_ANDROID_FONTS", "").split(";")
    h.check("B ... right after the interface font in Qt's Android fallback lists", listed[1:1 + len(families)] == families
            and all(v.split(";")[1:1 + len(families)] == families for v in state["environment"].values()), state["environment"])
    chars = sorted(android_fonts_core.ui_characters(os.path.dirname(fission180.ROOT)), key=ord)
    font = QtWidgets.QApplication.font()
    # (the letters of whole languages are the device's: Android has the fonts, this computer may not;
    # android_fonts_check.sh looks at them with Android's own)
    boxes = [c for c in chars if not android_fonts_core.device_draws(c) and _box(c, font)]
    h.check("B every character Fission shows gets a glyph (%d, the keys' ⌫ and the ribbon's ▾ too)" % len(chars),
            len(chars) > 40 and not boxes, " ".join(android_fonts_core.describe(c) for c in boxes))


def _settings_file():
    path = App.ConfigGet("UserParameter")
    return open(path, encoding="utf-8").read() if path and os.path.isfile(path) else ""


def b_settings_kept():
    h.check("B the screen's size and the interface size were written down",
            "Flat mode: the screen is" in h.report_text() and "interface size" in h.report_text())
    group = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180")
    group.SetString("FlatSaveProbe", "left-the-front")
    saves = len(qm().STATE["saves"])
    fm()._app_state(QtCore.Qt.ApplicationState.ApplicationInactive)
    h.check("B leaving the front saves (the recovery copies and FreeCAD's settings)",
            len(qm().STATE["saves"]) == saves + 1 and qm().STATE["saves"][-1][2] is True, qm().STATE["saves"][-1:])
    h.check("B ... the settings file has what was set before",
            "left-the-front" in _settings_file(), App.ConfigGet("UserParameter"))
    fm()._app_state(QtCore.Qt.ApplicationState.ApplicationActive)
    h.check("B ... back in front: nothing more saved", len(qm().STATE["saves"]) == saves + 1,
            qm().STATE["saves"][-2:])
    group.RemString("FlatSaveProbe")
    from fission180 import preferences_ui

    preferences_ui.save({"interface_size": "60"})
    h.check("B Preferences' OK writes the settings file at once (the interface size)",
            '<FCText Name="InterfaceSize">60</FCText>' in _settings_file())
    preferences_ui.save({"interface_size": "100"})


def b_on_screen():
    from fission180 import screens
    from fission180 import home_notices_ui, marking_menu

    main = Gui.getMainWindow()
    area = main.frameGeometry()
    menu = marking_menu.open_at(QtCore.QPoint(area.center().x(), area.bottom() - 10))
    rect = marking_menu.screen_rect(menu)
    h.check("B a right click at the window's bottom: the whole menu is on the screen (moved up)",
            area.contains(rect), (rect, area))
    # (Android draws a window of its own opaque, mask or not: Luca's phone, a blue-grey rectangle)
    h.check("B ... it is drawn inside the main window, cut to its ring (not a window of its own)",
            not menu.isWindow() and not menu.mask().isEmpty(), (menu.isWindow(), menu.mask().boundingRect()))
    from PySide6 import QtTest

    outside = QtCore.QPoint(area.left() + 40, area.top() + area.height() // 2)  # (the browser)
    target = QtWidgets.QApplication.widgetAt(outside) or main
    QtTest.QTest.mousePress(target, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, target.mapFromGlobal(outside))
    h.check("B ... a click outside it closes it, as a popup's", marking_menu.open_overlay() is None)
    marking_menu.open_at(QtCore.QPoint(area.center().x(), area.center().y()))
    shown = marking_menu.open_overlay() is not None
    fm().back_pressed()
    h.check("B ... Android's Back closes it", shown and marking_menu.open_overlay() is None, shown)
    sheet = home_notices_ui.CheatSheet(main, "# Cheat sheet")
    screen = screens.of(main).availableGeometry()
    h.check("B the cheat sheet is no taller or wider than the screen",
            sheet.height() <= screen.height() - 40 and sheet.width() <= screen.width() - 40,
            (sheet.size(), screen))
    sheet.deleteLater()


# -- C --------------------------------------------------------------------------------------------
def c_design():
    doc = App.newDocument("FlatBox")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40.0, 20.0, 10.0
    doc.recompute()
    S["doc"] = doc.Name
    S["paints"] = fm().status()["paints"]


def _shows(doc_name):
    view, gl = _view_gl(doc_name)
    return fm().STATE["host"] is gl and fm().status()["paints"] > S.get("paints", 0)


c_design.done = lambda: _shows(S["doc"])
c_design.done_what = "the flat screen in the new design's 3D view, drawn"


def c_fit():
    view, _gl = _view_gl(S["doc"])
    view.viewIsometric()
    view.fitAll()
    S["paints"] = fm().status()["paints"]


c_fit.done = lambda: fm().status()["paints"] > S["paints"]
c_fit.done_what = "the flat screen drawn again after the camera moved (a Coin sensor asked for it)"


def _colours(image, step=5):
    """({colour: pixels} sampled every `step` pixels, the share of pixels not the background's
    (the corner's))."""
    seen = {}
    background = image.pixel(1, 1) & 0xFFFFFF
    other = total = 0
    for y in range(0, image.height(), step):
        for x in range(0, image.width(), step):
            colour = image.pixel(x, y) & 0xFFFFFF
            seen[colour] = seen.get(colour, 0) + 1
            total += 1
            other += colour != background
    return seen, other / float(max(total, 1))


def c_drawn():
    view, gl = _view_gl(S["doc"])
    screen = _screen()
    h.check("C the flat screen sits in the design's 3D view", screen is not None and screen.parentWidget() is gl
            and screen.isVisible() and screen.size() == gl.size(),
            (screen.size() if screen else None, gl.size()))
    h.check("C ... it has an OpenGL context", fm().screen_context() is not None and _gl_made(screen))
    h.check("C ... the 3D view's own OpenGL widget made none", not _gl_made(gl))
    h.check("C ... touches go through it to the view", screen.testAttribute(QtCore.Qt.WA_TransparentForMouseEvents))
    image = screen.grabFramebuffer()
    colours, share = _colours(image)
    h.check("C ... its picture is not blank (the box is drawn: its faces' shades over a tenth of it)",
            len(colours) >= 3 and share > 0.1, (len(colours), round(share, 3)))
    image.save(h.OUT_DIR + "/flat_mode-screen.png")
    h.shot("design")
    width, height = view.getSize()
    info = view.getObjectInfo((width // 2, height // 2))
    h.check("C a pick at the view's middle finds the box (picks need no drawing)",
            bool(info) and info.get("Object") == "Box", info)


# -- D --------------------------------------------------------------------------------------------
def c_on_top():
    """FreeCAD's on-top layer (So3DAnnotation: Fission's drag arrows, angle discs, Create Sketch's
    plane squares) is drawn by the flat screen: a red cube put in it shows (2026-12-15: on a phone
    the layer only queued itself for FreeCAD's own pass, which never runs there: no arrows)."""
    from pivy import coin

    view, _gl = _view_gl(S["doc"])
    kind = coin.SoType.fromName("So3DAnnotation")
    h.check("C FreeCAD has its on-top layer (So3DAnnotation)", not kind.isBad())
    if kind.isBad():
        return
    layer = kind.createInstance()
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    colour = coin.SoBaseColor()
    colour.rgb = (1.0, 0.0, 0.0)
    place = coin.SoTranslation()
    place.translation = (20.0, 10.0, 12.0)
    cube = coin.SoCube()
    cube.width = cube.height = cube.depth = 12.0
    for node in (light, colour, place, cube):
        layer.addChild(node)
    root = view.getSceneGraph()
    root.addChild(layer)
    try:
        image = _screen().grabFramebuffer()  # (draws a new picture: paintGL)
        red = 0
        for y in range(0, image.height(), 3):
            for x in range(0, image.width(), 3):
                c = image.pixel(x, y)
                red += ((c >> 16) & 255) > 200 and ((c >> 8) & 255) < 60 and (c & 255) < 60
        image.save(h.OUT_DIR + "/flat_mode-on-top.png")
        h.check("C ... a cube in it is drawn by the flat screen (red pixels in its picture)", red > 20, red)
    finally:
        root.removeChild(layer)


def d_one_context():
    from fission180 import quest_gl

    status = quest_gl.status()
    h.check("D Coin drew the design, every picture in the flat screen's context (quest_gl's guard)",
            status["renders"] > 0 and status["renders_in_vr"] == status["renders"]
            and status["renders_outside_vr"] == 0, status)
    made = _made_contexts()
    h.check("D ... and only the flat screen made an OpenGL context", made == [fm().SCREEN_NAME], made)
    S["context"] = _address(fm().screen_context())
    h.check("D the flat screen's start looked at gl4es and left it alone on a PC",
            fm().status()["gl4es"] == "not Android: Coin uses desktop OpenGL", fm().status()["gl4es"])


def d_second():
    doc = App.newDocument("FlatCylinder")
    doc.addObject("Part::Cylinder", "Cylinder")
    doc.recompute()
    S["doc2"] = doc.Name
    S["paints"] = fm().status()["paints"]
    S["handovers"] = fm().status()["handovers"]


d_second.done = lambda: _shows(S["doc2"])
d_second.done_what = "the flat screen moved into the second design's view, drawn"


def d_second_seen():
    from fission180 import quest_gl

    h.check("D a second design: the screen was handed over", fm().status()["handovers"] > S["handovers"],
            fm().status()["handovers"])
    h.check("D ... with the same OpenGL context", _address(fm().screen_context()) == S["context"])
    made = _made_contexts()
    h.check("D ... still the only one made", made == [fm().SCREEN_NAME], made)
    h.check("D ... every picture still in it", quest_gl.status()["renders_outside_vr"] == 0, quest_gl.status())
    h.shot("second")
    # back to the first design (as its tab does)
    _view, gl = _view_gl(S["doc"])
    for mdi in Gui.getMainWindow().findChildren(QtWidgets.QMdiArea):
        for sub in mdi.subWindowList():
            if sub.isAncestorOf(gl):
                mdi.setActiveSubWindow(sub)
    S["paints"] = fm().status()["paints"]


d_second_seen.done = lambda: _shows(S["doc"])
d_second_seen.done_what = "the flat screen back in the first design's view, drawn"


def d_back_to_first():
    h.check("D back to the first design: same context", _address(fm().screen_context()) == S["context"])
    h.check("D ... still the only one made", _made_contexts() == [fm().SCREEN_NAME], _made_contexts())
    App.closeDocument(S["doc2"])  # (the screen is not in its view now)
    S["paints"] = fm().status()["paints"]


d_back_to_first.done = lambda: S["doc2"] not in App.listDocuments()
d_back_to_first.done_what = "the second design closed"


def d_close_shown():
    """The design the screen sits in is closed: the screen leaves its view first (its Hide) and
    lives on (one context for the whole run)."""
    S["handovers"] = fm().status()["handovers"]
    App.closeDocument(S["doc"])


d_close_shown.done = lambda: S["doc"] not in App.listDocuments() and fm().STATE["host"] is None
d_close_shown.done_what = "the design shown closed, the screen parked"


def d_reopen():
    h.check("D closing the design shown kept the screen (parked, not deleted with the view)",
            _screen() is not None and not fm().status()["screen_lost"], fm().status())
    doc = App.newDocument("FlatBox2")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40.0, 20.0, 10.0
    doc.recompute()
    S["doc"] = doc.Name
    S["paints"] = fm().status()["paints"]


d_reopen.done = lambda: _shows(S["doc"])
d_reopen.done_what = "a new design drawn by the same screen"


def d_reopen_seen():
    h.check("D ... a new design is drawn with the same context", _address(fm().screen_context()) == S["context"]
            and _made_contexts() == [fm().SCREEN_NAME], _made_contexts())


# -- E --------------------------------------------------------------------------------------------
def e_off_screen_renderers():
    from fission180 import capture_ui, quest_gl

    group = App.ParamGet("User parameter:BaseApp/Preferences/Document")
    h.check("E FreeCAD's save thumbnail is off", not group.GetBool("SaveThumbnail", True))
    words = ""
    try:
        capture_ui.save(None, "/tmp/never.png")
        refused = False
    except IOError as exc:
        refused, words = True, str(exc)
    except Exception as exc:
        refused = "error: %s" % exc
    h.check("E Capture Image takes no picture of the 3D view", refused is True, refused)
    h.check("E ... and says so in a phone's words (not the Quest's)", "phone or tablet" in words
            and "Quest" not in words, words)
    h.check("E ... plainly: no graphics words, and what to do instead (a screenshot)",
            "OpenGL" not in words and "context" not in words and "screenshot" in words, words)
    h.check("E the guards are in", "capture_ui:save" in quest_gl.status()["wrapped"], quest_gl.status()["wrapped"])


# -- F --------------------------------------------------------------------------------------------
def _back(target=None):
    target = target or QtWidgets.QApplication.focusWidget() or Gui.getMainWindow()
    accepted = []
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        event = QtGui.QKeyEvent(kind, QtCore.Qt.Key_Back, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(target, event)
        accepted.append(event.isAccepted())
    return accepted


def f_dialog():
    box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, "Flat", "Back closes me",
                                QtWidgets.QMessageBox.Ok, Gui.getMainWindow())
    box.open()
    S["box"] = box


f_dialog.done = lambda: S["box"].isVisible()
f_dialog.done_what = "a message box open"


def f_back_closes():
    S["accepted"] = _back(S["box"])


f_back_closes.done = lambda: not S["box"].isVisible()
f_back_closes.done_what = "Back closed the message box"


def f_back_seen():
    backs = fm().status()["backs"]
    h.check("F Back closed the open dialog (as Esc)", backs[-1:] == ["close_dialog"], backs)
    h.check("F ... the key was taken (never left to Android, which would end the app)",
            all(S["accepted"]), S["accepted"])
    main = Gui.getMainWindow()
    _back(main)
    backs = fm().status()["backs"]
    h.check("F with nothing open, Back says how to quit and does not quit", backs[-1:] == ["hint_quit"]
            and main.isVisible(), backs)


# -- G --------------------------------------------------------------------------------------------
def g_vr_never():
    from Fission180Tests.gui import fake_xr
    from fission180 import vr_view

    xr = fake_xr.FakeXR()
    vr_view.XR_MODULE = xr
    try:
        refused_before = fm().status()["vr_refused"]
        answer = vr_view.toggle()
        started = qm().try_start()
    finally:
        vr_view.XR_MODULE = None
    h.check("G the VR command does not start VR on the phone", answer is False and xr.starts == 0
            and fm().status()["vr_refused"] > refused_before, (answer, xr.starts, fm().status()["vr_refused"]))
    h.check("G ... nor Quest mode's own start", started is False and xr.starts == 0, (started, xr.starts))
    h.check("G VR is off", not vr_view.running())
    h.check("G Quest mode never started VR", qm().status()["vr_starts"] == 0, qm().status()["vr_starts"])
    h.check("G the design is still drawn, in the one context", _made_contexts() == [fm().SCREEN_NAME],
            _made_contexts())


def h_idle_start():
    S["idle_paints"] = fm().status()["paints"]
    S["idle_ticks"] = fm().STATE["ticks"]


h_idle_start.done = lambda: fm().STATE["ticks"] >= S["idle_ticks"] + 3
h_idle_start.done_what = "three looks of the flat screen's watch (about a second) with nothing changing"


def h_idle():
    grown = fm().status()["paints"] - S["idle_paints"]
    h.check("H nothing changes, nothing is drawn (no picture loop through the Coin sensor)", grown <= 1, grown)


# -- I --------------------------------------------------------------------------------------------
# what Fission names its workspaces (ribbon_ui.WORKSPACES, the Drawing submenu)
PHONE_WORKSPACES = ("Design", "Animation", "Manufacture", "Drawing", "View")
GONE_WORKSPACES = ("Simulation", "Generative Design", "Render")
GONE_TABS = ("sim_setup", "sim_results", "gen_design", "rnd_render")
GONE_KINDS = re.compile(r"^Fission180_(Sim|Gen(?=[A-Z])|Render|DrawingExportDWG$|DrawingPrint$)")


def _phone():
    from fission180 import quest_shell_core

    return quest_shell_core.PHONE


def _ribbon():
    from fission180 import shell

    return shell.ribbon()


def i_hooks():
    from fission180 import quest_shell

    status = quest_shell.status()
    h.check("I the phone's leave-out is in (flat mode's start), nothing of it missing",
            status["phone"] and not status["missing"] and not status["installed"], status)
    wanted = ("ribbon_ui.LEAVE_OUT", "search_ui.LEAVE_OUT", "preferences_ui.LEAVE_OUT", "export_ui.LEAVE_OUT",
              "simulation_ui:enter_workspace", "render_ui:enter_workspace", "manufacture_post_ui.EDITOR",
              "update_ui:_start_if_due", "update_ui:start_check", "update_ui:install_now", "home_ui.HERE")
    h.check("I ... in the ribbon, the command search, the shortcuts, the Export dialog, these workspaces and "
            "the update check (a newer .apk offered: android_update)",
            all(w in status["done"] for w in wanted), status["done"])
    h.check("I ... the Quest's own shell is not (drawings stay on a phone)",
            "home_ui.LEAVE_OUT" not in status["done"] and "vr_menus.LEAVE_OUT" not in status["done"],
            status["done"])


def i_workspace_menu():
    seen = {}

    def read(menu):
        seen["texts"] = [a.text() for a in menu.actions() if not a.isSeparator() and a.isVisible()]
        seen["enabled"] = {a.text(): a.isEnabled() for a in menu.actions() if not a.isSeparator()}

    button = _ribbon().workspace
    h.choose_from(button.click, [], "the workspace menu", read=read)
    texts = seen.get("texts", [])
    h.note("workspaces", "workspace menu: %s" % texts)
    h.check("I the workspace menu offers Design, Animation, Manufacture, Drawing and View",
            all(name in texts for name in PHONE_WORKSPACES), texts)
    h.check("I ... not Simulation nor Render", not any(name in texts for name in GONE_WORKSPACES), texts)
    h.check("I ... one plain line says where they are (not a choice)",
            _phone().ON_THE_PC in texts and seen["enabled"].get(_phone().ON_THE_PC) is False, seen.get("enabled"))


def i_not_offered():
    from fission180 import preferences_ui, search_ui

    ribbon = _ribbon()
    tabs = list(ribbon.tab_buttons)
    h.check("I no SETUP, RESULTS or RENDER tab is made (the design's, MILLING and DRAWING's are)",
            not any(t in tabs for t in GONE_TABS) and all(t in tabs for t in ("solid", "drawing", "anim_animation",
                                                                                 "cam_milling")),
            tabs)
    names = [e["name"] for e in search_ui._build_entries()]
    gone = sorted({n for n in names if GONE_KINDS.match(n) or _phone().left_out_command(n)})
    h.check("I the command search finds none of Simulation's or Render's commands, nor Export DWG",
            names and not gone, gone)
    h.check("I ... drawings stay in it (New Drawing, Export PDF)", "Fission180_NewDrawing" in names
            and "Fission180_DrawingExportPDF" in names)
    rows = [row[2] for row in preferences_ui.shortcut_rows()]
    gone = sorted(n for n in rows if GONE_KINDS.match(n))
    h.check("I Preferences' keyboard shortcuts list none of them", rows and not gone, gone)
    export = [w for w in ribbon.page_groups.get("drawing", []) if w.group["id"] == "d_export"]
    labels = [a.text().split("\t")[0] for a in export[0].menu.actions() if not a.isSeparator()] if export else []
    h.check("I DRAWING > EXPORT offers PDF, DXF and CSV, no DWG (it needs a program on a PC)",
            labels == ["Export PDF", "Export DXF", "Export CSV"], labels)
    from fission180 import export_ui

    dialog = export_ui.ExportDialog(App.ActiveDocument)
    try:
        types = [dialog.type.itemText(i) for i in range(dialog.type.count())]
    finally:
        dialog.deleteLater()
    h.check("I the Export dialog offers no DWG (STEP, STL, DXF stay)", "DWG" not in types
            and all(t in types for t in ("STEP", "DXF")) and any(t.startswith("STL") for t in types), types)


def i_refused():
    from fission180 import ribbon_ui, workspace_switch

    from fission180 import quest_shell_core

    S["said"] = h.report_text().count(quest_shell_core.PHONE_REFUSED)
    available = set(Gui.listCommands())
    ran = []
    for name in ("Fission180_SimNewStudy",):
        if name in available:
            Gui.runCommand(name)
            ran.append(name)
    ribbon_ui.switch_workspace("simulation")
    ribbon_ui.switch_workspace("render")
    h.check("I New Simulation Study is still a FreeCAD command (it runs, refused)", len(ran) == 1, ran)
    h.check("I ... and with the workspace switch the design stays in Design", workspace_switch.current() == "design"
            and _ribbon().workspace.text() == "DESIGN ▾", (workspace_switch.current(), _ribbon().workspace.text()))
    visible = [t for t, b in _ribbon().tab_buttons.items() if b.isVisible()]
    h.check("I ... the design's tabs still show", "solid" in visible, visible)


def _told():
    from fission180 import quest_shell_core

    return h.report_text().count(quest_shell_core.PHONE_REFUSED) - S["said"]


i_refused.done = lambda: _told() >= 3
i_refused.done_what = "the three refusals in the report view"


def i_refused_told():
    h.check("I ... each time a person reads where they are (3 refusals: one line each)", _told() == 3, _told())


def i_step_on():
    from fission180 import layout_ui

    layout_ui.step_workspace(1)


i_step_on.done = lambda: _workspace_now() == "animation"
i_step_on.done_what = "Ctrl+] from Design: Animation, past what is on the PC"


def i_step_back():
    from fission180 import layout_ui

    layout_ui.step_workspace(-1)


i_step_back.done = lambda: _workspace_now() == "design"
i_step_back.done_what = "Ctrl+[: Design again"


def _workspace_now():
    from fission180 import workspace_switch

    return workspace_switch.current()


def i_keeps_make():
    from fission180 import bodies, manufacture, render, simulation

    doc = App.newDocument("FlatStudy")
    body = bodies.new_body(doc, "Body1")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 30.0, 20.0, 10.0
    doc.recompute()
    simulation.create_study(doc)
    manufacture.create_setup(doc)
    render.change_scene(doc, {"environment": "evening", "brightness": 80.0})
    doc.recompute()
    S["kept_path"] = os.path.join(h.OUT_DIR, "flat_mode-study-and-setup.FCStd")
    doc.saveAs(S["kept_path"])
    S["kept"] = doc.Name
    S["kept_counts"] = (len(simulation.studies(doc)), len(manufacture.setups(doc)))
    S["paints"] = fm().status()["paints"]


i_keeps_make.done = lambda: _shows(S["kept"])
i_keeps_make.done_what = "a design with a study and a setup saved, drawn"


def i_keeps_close():
    App.closeDocument(S["kept"])


i_keeps_close.done = lambda: S["kept"] not in App.listDocuments()
i_keeps_close.done_what = "the design with a study and a setup closed"


def i_keeps_open():
    S["paints"] = fm().status()["paints"]
    S["kept"] = App.openDocument(S["kept_path"]).Name


i_keeps_open.done = lambda: _shows(S["kept"])
i_keeps_open.done_what = "the design with a study and a setup opened again, drawn"


def i_keeps_seen():
    from fission180 import manufacture, render, simulation, workspace_switch

    doc = App.getDocument(S["kept"])
    counts = (len(simulation.studies(doc)), len(manufacture.setups(doc)))
    h.check("I a design with a study and a setup opens on the phone and keeps them",
            S["kept_counts"] == (1, 1) and counts == (1, 1), (S["kept_counts"], counts))
    scene = render.scene_settings(doc)
    h.check("I ... and its scene settings (Render is on the PC)", (scene["environment"], scene["brightness"])
            == ("evening", 80.0), (scene["environment"], scene["brightness"]))
    h.check("I ... in Design", workspace_switch.current(doc) == "design", workspace_switch.current(doc))
    Gui.runCommand("Fission180_SimNewStudy")
    h.check("I ... New Simulation Study there makes no study and leaves Design",
            len(simulation.studies(doc)) == 1 and workspace_switch.current(doc) == "design",
            (len(simulation.studies(doc)), workspace_switch.current(doc)))
    App.closeDocument(doc.Name)


i_keeps_seen.done = lambda: S["kept"] not in App.listDocuments()
i_keeps_seen.done_what = "the design with a study and a setup closed"


# -- J --------------------------------------------------------------------------------------------
def j_save():
    from fission180 import versions_ui

    S["project"] = tempfile.mkdtemp(prefix="fission180-flat-save-")
    versions_ui.set_project_folder(S["project"])
    vi.use_button_layout(vi.ANDROID)
    document = App.newDocument("PhoneSave")
    S["save_doc"] = document.Name
    document.addObject("Part::Box", "Box")
    document.recompute()
    Gui.runCommand("Fission180_Save")


j_save.done = lambda: vi.save_dialog() is not None
j_save.done_what = "the Save window of a new design"


def j_enter():
    d = vi.save_dialog()
    S["save_buttons"] = (vi.button_order(d), vi.enter_buttons(d))
    h.check("J the Save window's buttons in Android's order (Cancel, Save)", S["save_buttons"][0] == ["Cancel", "Save"],
            S["save_buttons"])
    h.check("J ... Save is its Enter button", S["save_buttons"][1] == ["Save"], S["save_buttons"])
    field = vi.child(d, "Fission180SaveName")
    vi.type_into(field, "phonesave")
    vi.enter(field)


j_enter.done = lambda: vi.save_dialog() is None or bool(vi.save_dialog().message.text())
j_enter.done_what = "the Save window closed (or saying why not)"


def j_saved():
    path = os.path.join(S["project"], "phonesave.FCStd")
    document = App.getDocument(S["save_doc"]) if S["save_doc"] in App.listDocuments() else None
    h.check("J Enter in the name saved the design under that name (as the Save button)",
            vi.save_dialog() is None and document is not None and os.path.isfile(path)
            and os.path.normcase(document.FileName) == os.path.normcase(path),
            (S["save_buttons"], document.FileName if document is not None else None, os.listdir(S["project"])))
    vi.use_button_layout(None)


STEPS = [a_chosen, b_window, b_symbols, b_settings_kept, b_on_screen, c_design, c_fit, c_drawn, c_on_top, d_one_context, d_second, d_second_seen, d_back_to_first,
         d_close_shown, d_reopen, d_reopen_seen, e_off_screen_renderers, f_dialog, f_back_closes, f_back_seen, g_vr_never,
         h_idle_start, h_idle, i_hooks, i_workspace_menu, i_not_offered, i_refused, i_refused_told, i_step_on, i_step_back, i_keeps_make,
         i_keeps_close, i_keeps_open, i_keeps_seen, j_save, j_enter, j_saved]
h.run("flat_mode", STEPS, paced_by="state")
