# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quest mode, what the bug hunt of 2026-12-21 found (docs/fission180/dev/hunt-reports/vr-quest.md),
driven through VR's own layers: the right hand aimed, its trigger, A and B, the left hand's Y and X.
Steps for quest_mode_gui.py (after the Quest journey); on their own, in under a minute:

    FISSION180_QUEST_ONLY=hunt tools/fission180/android/quest_mode_check.sh

QH1  The sketch grid you see is the one the laser snaps to, at true size and zoomed in VR; a circle's
     rim lands on its grid line (it was a pixel, half a millimetre, off).
QH2  B with a menu open closes the menu and leaves the running tool alone (Qt never says a menu is
     open on the Quest: B cancelled the tool and the menu stayed).
QH3  A rectangle's sizes typed on the number pad: no Ctrl stays held afterwards, and the Line drawn
     next is a chain of whole lines (it ended in a line 0.02 mm long).
QH4  Extrude's distance typed on the number pad and OK pressed without Enter: the solid has it (Qt had
     no active window, so the box never gave its value: "The distance must not be zero").
QH5  A capital letter typed on VR's keyboard leaves no Shift held.
QH6  B closes a window that does not block the others (Properties) and New Component's panel.
     A menu open over Measure: B closes the menu, not Measure.
QH12 A pressed three times quickly opens, closes and opens the marking menu (the third press went as a
     double click with the first, and opened nothing).
QH9  A wall 15 mm wide can be picked at true size (its edges, 7 mm away, won); the number pad's Next goes
     round a dialog's values (it left the dialog after the last one).
QH10 ≡ > Navigation bar > Fit brings the design in front of you (it moved a camera nobody sees); Orbit, Pan,
     Zoom, Look At and the split views are not offered.
QH11 A press on a button of a dialog that grows at that moment (its field gives its value) clicks it.
QH7  Browser > Rename: a click elsewhere keeps the name typed (the field never heard it lost the keyboard).
QH8  Saving says so as good news, not as a refusal; closing the last design brings no keyboard (Home's
     search box had got the focus, which nobody had asked for), and the Home tab that is open, not a second one.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import quest_journey_steps as qj

V = App.Vector
H = {}


# -- a person's hands ------------------------------------------------------------------------------
def rest(frames=4):
    """The hands' script has run, and VR has shown a few frames more."""
    h.wait_for(lambda: qj.hands().done(), "the pretend hands' script")
    start = qj.frames()
    h.wait_for(lambda: qj.frames() >= start + frames, "%d VR frames" % frames)


def on_design(point, button="trigger"):
    """The laser onto a point of the design, a button pressed and let go there."""
    qj.right_press(qj._right_on_design(tuple(point)), button)
    rest()


def hover(point):
    qj.hands().then(6, right=qj._right_on_design(tuple(point)))
    rest()


def on_panel(panel, x, y, button="trigger"):
    qj.right_press(qj._right_on_panel(panel, x / float(panel.w_px), y / float(panel.h_px)), button)
    rest()


def on_widget(widget, point=None, button="trigger"):
    panel = qj.mirrored(widget)
    if not h.check("QH VR shows %s" % h.describe(widget), panel is not None):
        return
    # (as a person does: the laser onto it, a look whether it is still there, then the trigger; a dialog
    # that just took a value or a pick is still laying itself out)
    before = None
    for _ in range(20):
        h.wait_for(lambda: panel.digest == panel.desktop_digest(), "VR's picture of the dialog to be up to date")
        x, y = panel.panel_pixel(widget.mapTo(panel.widget, point or widget.rect().center()))
        where = (round(x, 3), round(y, 3), panel.region_size(), panel.pose)
        if where == before:
            break
        before = where
        qj.hands().then(4, right=qj._right_on_panel(panel, x / float(panel.w_px), y / float(panel.h_px)))
        rest(8)
    on_panel(panel, x, y, button)


def keys(layer, labels):
    for label in labels:
        on_panel(layer.panel, *layer.key_pixel(label))


def tap_b():
    qj.hands().then(3, right=dict(secondary=True)).then(3, right=dict(secondary=False))
    rest()


def tool(label):
    """Y, then the laser + trigger on a tool of the palette (its group fanned out when needed)."""
    if qj.open_panel() != "y":
        qj.left_tap("secondary")
        h.wait_for(qj._palette_open(), "Y opened the palette")
    rest(3)
    target = qj.tool_target(label)
    if target is None:
        items = qj.menus().palette.items
        group = next((i for i, item in enumerate(items) if any(c is not None and c.label == label for c in item)), None)
        if not h.check("QH %s is on the palette" % label, group is not None):
            return
        qj.palette_click(("group", group))
        rest(3)
        target = qj.tool_target(label)
    qj.palette_click(target)
    rest()


def new_design():
    before = set(App.listDocuments())
    qj.left_tap("menu")
    h.wait_for(lambda: qj.open_panel() == "menu" and qj.menus().menu.shown, "≡ opened the menu")
    qj.menu_click(("quick", "New"))
    h.wait_for(lambda: set(App.listDocuments()) - before and qj.ctx().view is not None
               and qj.vv().STATE.get("doc") == App.ActiveDocument.Name, "≡ New: a design VR shows")
    rest()


def sketch():
    tool("Create Sketch")
    h.wait_for(lambda: qj.picker() is not None, "Create Sketch's plane squares")
    on_design(qj.picker().spot("XY_Plane", 0.6, 0.6))
    h.wait_for(lambda: h.in_sketch() is not None, "a sketch open")


def at(x, y):
    return h.in_sketch().getGlobalPlacement().multVec(V(x, y, 0))


def corners(first=0):
    out = set()
    for geo in h.in_sketch().Geometry[first:]:
        if geo.TypeId == "Part::GeomLineSegment":
            out |= {(round(p.x, 6) + 0.0, round(p.y, 6) + 0.0) for p in (geo.StartPoint, geo.EndPoint)}
    return out


def held_keys():
    return QtWidgets.QApplication.keyboardModifiers()


# -- the steps ---------------------------------------------------------------------------------------
def qh_start():
    from fission180 import sketch_infer, vr_settings

    # Fusion's grid snap, as Fission has it (the harness turns it off for the older scenarios)
    H["full"] = bool(sketch_infer.setting("GridSnapFull"))
    App.ParamGet(sketch_infer.PARAMS).SetBool("GridSnapFull", True)
    H["smoothing"] = vr_settings.smoothing()
    vr_settings.set_smoothing("off")
    qj.ctx().apply_settings()
    qj.J.setdefault("doc", None)
    qj.J["hands"] = None  # (the journey put its hands away)
    qj.hands()
    new_design()
    sketch()


def qh1_grid():
    from fission180 import pointer, vr_math

    h.check("QH1 at true size the sketch's grid has a line every 10 mm", pointer.grid_step() == 10.0,
            pointer.grid_step())
    tool("2-Point Rectangle")
    # (on the right: the number pad comes on the left hand with the first click, and stood in front of
    # points on the left with Monado's headset)
    on_design(at(31, -22))
    on_design(at(62, -43))
    h.check("QH1 a rectangle drawn with the laser is on the grid lines nearest to it",
            corners() == {(30.0, -20.0), (60.0, -20.0), (60.0, -40.0), (30.0, -40.0)}, corners())
    tap_b()
    tool("Center Diameter Circle")
    on_design(at(30, 40))
    on_design(at(57, 40))
    circle = h.in_sketch().Geometry[-1]
    h.check("QH1 a circle's rim lands on its grid line",
            circle.TypeId == "Part::GeomCircle" and abs(circle.Radius - 30.0) < 1e-3, circle)
    tap_b()
    camera = Gui.ActiveDocument.ActiveView.getCameraNode()
    for height in (1784.7, 60.0, 1784.7):  # (the 3D view's own camera changes: a fit, say)
        camera.height.setValue(height)
        rest()
    tool("Center Diameter Circle")
    on_design(at(-40, 40))
    on_design(at(-30, 40))
    circle = h.in_sketch().Geometry[-1]
    h.check("QH1 the grid stays VR's when the 3D view's own camera changes: a small circle has its size",
            circle.TypeId == "Part::GeomCircle" and abs(circle.Radius - 10.0) < 1e-3, circle)
    count = h.in_sketch().GeometryCount
    on_design(at(70, -30))
    on_design(at(71.5, -30))
    h.check("QH1 a second click on the centre makes no circle of no size", h.in_sketch().GeometryCount == count,
            h.in_sketch().Geometry[count:])
    on_design(at(76, -30))
    h.check("QH1 ... the next one, off it, makes the smallest the grid has",
            [round(geo.Radius, 2) for geo in h.in_sketch().Geometry[count:]] == [10.0], h.in_sketch().Geometry[count:])
    tap_b()
    world = qj.ctx().world
    vr_math.zoom_about(world, world.to_room((0.0, 0.0, 0.0)), 5.0)
    rest()
    h.check("QH1 zoomed in 5 times in VR the grid is finer", pointer.grid_step() == 2.0, pointer.grid_step())
    count = h.in_sketch().GeometryCount
    tool("2-Point Rectangle")
    on_design(at(3.9, 4.2))
    on_design(at(12.2, 9.7))
    h.check("QH1 ... and the laser snaps to it", corners(count) == {(4.0, 4.0), (12.0, 4.0), (12.0, 10.0), (4.0, 10.0)},
            corners(count))
    tap_b()
    vr_math.zoom_about(world, world.to_room((0.0, 0.0, 0.0)), 0.2)
    rest()
    h.check("QH1 ... back at true size it is 10 mm again", pointer.grid_step() == 10.0, pointer.grid_step())


def qh2_menu():
    count = h.in_sketch().GeometryCount
    tool("2-Point Rectangle")
    on_design(at(70, 10))
    on_design(at(90, 60), "primary")
    h.check("QH2 A opens the marking menu", len(qj._marking_menus()) == 1, len(qj._marking_menus()))
    tap_b()
    h.check("QH2 B closes the menu", not qj._marking_menus(), len(qj._marking_menus()))
    on_design(at(90, 30))
    h.check("QH2 ... and the rectangle being drawn goes on", h.in_sketch().GeometryCount == count + 4
            and corners(count) == {(70.0, 10.0), (90.0, 10.0), (90.0, 30.0), (70.0, 30.0)}, corners(count))
    tap_b()


def qh3_typed():
    from fission180 import vr_keypad_core as core

    tool("2-Point Rectangle")
    on_design(at(0, 60))
    hover(at(40, 80))
    keys(qj.keypad(), ["4", "2", core.NEXT, "2", "1", core.ENTER])
    h.check("QH3 the sizes typed: 42 x 21", {(0.0, 60.0), (42.0, 81.0)} <= corners(), corners())
    h.check("QH3 no key stays held after it", held_keys() == QtCore.Qt.NoModifier, held_keys())
    count = h.in_sketch().GeometryCount
    tool("Line")
    for point in ((0, -60), (40, -60), (40, -90)):
        on_design(at(*point))
    lines = [geo.length() for geo in h.in_sketch().Geometry[count:]]
    h.check("QH3 the Line drawn next: two whole lines, end to end", [round(n, 6) for n in lines] == [40.0, 30.0],
            lines)
    tap_b()
    tap_b()


def qh4_extrude():
    new_design()
    sketch()
    tool("2-Point Rectangle")
    on_design(at(0, 0))
    on_design(at(60, 40))
    tool("Finish Sketch")
    h.wait_for(lambda: h.in_sketch() is None, "the sketch closed")
    tool("Extrude")
    h.wait_for(lambda: qj.task_name() == "ExtrudePanel" and qj._pad_on_view_box(), "Extrude, its box on the number pad")
    keys(qj.keypad(), ["1", "5"])
    on_widget(qj.ok_button())


qh4_extrude.done = lambda: qj.task_panel() is None
qh4_extrude.done_what = "OK, with the distance typed and no Enter, closed Extrude"


def qh4_check():
    h.check("QH4 15 typed on the number pad, then OK without Enter: the solid is 15 mm tall",
            abs(qj.volume() - 36000.0) < 1e-3, qj.volume())
    front = QtWidgets.QApplication.activeWindow()
    h.check("QH4 Qt has an active window (Fission's main one)", front is not None and front is Gui.getMainWindow(), front)


def qh5_dialog():
    dialog = H["dialog"] = QtWidgets.QDialog(Gui.getMainWindow())
    layout = QtWidgets.QVBoxLayout(dialog)
    H["name"] = QtWidgets.QLineEdit()
    H["taken"] = []
    H["name"].editingFinished.connect(lambda: H["taken"].append(H["name"].text()))
    H["other"] = QtWidgets.QPushButton("Other")
    layout.addWidget(H["name"])
    layout.addWidget(H["other"])
    H["name"].setFocus()
    dialog.show()


qh5_dialog.done = lambda: qj.keyboard().visible() and qj.keyboard().field is H["name"]
qh5_dialog.done_what = "the keyboard on a dialog's name field"


def qh5_capital():
    from fission180 import vr_keyboard_core as core

    h.check("QH5 the dialog shown is Qt's active window", QtWidgets.QApplication.activeWindow() is H["dialog"],
            QtWidgets.QApplication.activeWindow())
    keys(qj.keyboard(), ["a", core.SHIFT, "b"])
    h.check("QH5 typed: aB", H["name"].text() == "aB", H["name"].text())
    h.check("QH5 no Shift stays held after a capital letter", held_keys() == QtCore.Qt.NoModifier, held_keys())
    on_widget(H["other"])
    h.check("QH5 a click elsewhere in the dialog: the field gives its text, as on a PC", H["taken"] == ["aB"], H["taken"])
    H["dialog"].close()


qh5_capital.done = lambda: QtWidgets.QApplication.activeWindow() is Gui.getMainWindow()
qh5_capital.done_what = "the dialog closed: Fission's main window is Qt's active one again"


def qh11_dialog():
    """A dialog that grows when its field gives its value, as a command's does."""
    dialog = H["dialog"] = QtWidgets.QDialog(Gui.getMainWindow())
    layout = QtWidgets.QVBoxLayout(dialog)
    H["ok"] = QtWidgets.QPushButton("Go")
    H["clicked"] = []
    H["ok"].clicked.connect(lambda: H["clicked"].append(True))
    field = H["name"] = QtWidgets.QLineEdit("a name")
    more = H["more"] = QtWidgets.QLabel("\n".join(["what the value changed"] * 14))
    more.hide()
    field.editingFinished.connect(lambda: (more.show(), dialog.adjustSize()))
    for widget in (H["ok"], field, more):
        layout.addWidget(widget)
    field.setFocus()
    dialog.show()


qh11_dialog.done = lambda: qj.keyboard().visible() and qj.keyboard().field is H["name"]
qh11_dialog.done_what = "the dialog shown, its field ready"


def qh11_press():
    keys(qj.keyboard(), ["s"])
    panel = qj.mirrored(H["ok"])
    x, y = panel.panel_pixel(H["ok"].mapTo(panel.widget, H["ok"].rect().center()))
    aimed = qj._right_on_panel(panel, x / float(panel.w_px), y / float(panel.h_px))
    qj.hands().then(4, right=aimed).then(25, right=dict(trigger=1.0)).then(3, right=dict(trigger=0.0))
    rest()  # (the trigger held a third of a second, as a finger does)
    h.check("QH11 the press took the value and the dialog grew", H["more"].isVisible())
    h.check("QH11 ... and the button under the trigger was still clicked", H["clicked"] == [True], H["clicked"])
    rest(20)
    panel = qj.mirrored(H["ok"])
    h.check("QH11 ... then its panel shows all of it", panel is not None
            and panel.region_size() == (H["dialog"].width(), H["dialog"].height()),
            (panel.region_size() if panel is not None else None, H["dialog"].size()))
    H["dialog"].close()


def _properties():
    return next((w for w in QtWidgets.QApplication.topLevelWidgets()
                 if w.isVisible() and type(w).__name__ == "PropertiesDialog"), None)


def qh6_windows():
    tool("Properties")
    h.wait_for(lambda: _properties() is not None and qj.mirrored(_properties()) is not None, "Properties shown in VR")
    tap_b()
    h.check("QH6 B closes Properties", _properties() is None, _properties())
    tool("New Component")
    h.wait_for(lambda: qj.task_name() == "NewComponentPanel", "New Component's panel")
    tap_b()
    h.check("QH6 B cancels New Component", qj.task_panel() is None, qj.task_name())


def _browser():
    from fission180 import browser_ui

    return browser_ui.widget()


def _row(name):
    tree = _browser()
    label = next(text for text in tree.labels() if text.startswith(name))
    return tree.visualItemRect(tree.row(label)).center()


def _rename_field():
    return next((e for e in _browser().findChildren(QtWidgets.QLineEdit, "Fission180Rename") if e.isVisible()), None)


def qh6_measure():
    top = qj.body_solid().Shape.BoundBox
    tool("Measure")
    h.wait_for(lambda: qj.task_name() == "MeasurePanel", "Measure")
    spot = V(top.Center.x, top.Center.y, top.ZMax)
    on_design(spot, "primary")
    h.check("QH6 A opens the marking menu over Measure", len(qj._marking_menus()) == 1, len(qj._marking_menus()))
    tap_b()
    h.check("QH6 B closes the menu only: Measure stays", not qj._marking_menus() and qj.task_name() == "MeasurePanel",
            (len(qj._marking_menus()), qj.task_name()))
    tap_b()
    h.check("QH6 B again cancels Measure", qj.task_panel() is None, qj.task_name())


def qh12_quick():
    """A three times in a row, faster than two clicks of a double click: open, closed, open."""
    top = qj.body_solid().Shape.BoundBox
    aimed = qj._right_on_design((top.Center.x, top.Center.y, top.ZMax))
    qj.hands().then(30, right=aimed)
    rest()
    taps = []
    kind, was = vr_pointer_button()
    kind.button = lambda self, name, down: (taps.append((self.doubles, name, down)), was(self, name, down))[1]
    try:
        for _ in range(3):
            qj.hands().then(4, right=dict(primary=True)).then(6, right=dict(primary=False))
        rest(12)
    finally:
        kind.button = was
    h.check("QH12 A three times quickly: the marking menu opened, closed and opened again", len(qj._marking_menus()) == 1,
            (len(qj._marking_menus()), taps))
    if qj._marking_menus():
        tap_b()


def vr_pointer_button():
    from fission180 import vr_pointer

    return vr_pointer.Pointer, vr_pointer.Pointer.button


def qh9_faces():
    """The body of QH4: 60 x 15 x 40, its wall towards you 15 mm wide."""
    from fission180 import vr_keypad_core as core

    from fission180 import home_ui, main_window

    H["window"], H["area"] = main_window(), home_ui._area()
    box = qj.body_solid().Shape.BoundBox
    tool("Extrude")
    h.wait_for(lambda: qj.task_name() == "ExtrudePanel", "Extrude")
    on_design(V(box.Center.x, box.Center.y, box.ZMax))
    panel = qj.task_panel()
    h.wait_for(lambda: panel.profiles, "Extrude took the click")  # (it reads the selection a moment after it)
    h.check("QH9 the middle of a wall 15 mm wide is the wall, not its edge", len(panel.profiles) == 1,
            (panel.profiles, panel.message.text()))
    boxes = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QAbstractSpinBox)
             if w.isVisible() and qj.mirrored(w) is not None]
    on_widget(boxes[0])
    first = (h.describe(QtWidgets.QApplication.focusWidget()), qj.keypad().visible(), qj.mirrored(boxes[0]).region_size())
    seen = []
    for _ in range(len(boxes) + 1):
        seen.append(boxes.index(qj.keypad().field) if qj.keypad().field in boxes else None)
        keys(qj.keypad(), [core.NEXT])
    h.check("QH9 Next goes round the dialog's values", len(boxes) > 1 and seen == list(range(len(boxes))) + [0],
            (seen, h.describe(QtWidgets.QApplication.focusWidget()), first))
    tap_b()
    if qj.task_panel() is not None:  # (B left the field first)
        tap_b()


qh9_faces.done = lambda: qj.task_panel() is None
qh9_faces.done_what = "B cancelled Extrude"


def qh9_window():
    """(The walk along the Tab order, for Next, made the main window a child of the dialog's: focus_chain.)"""
    from fission180 import _alive, main_window

    h.check("QH9 the dialog gone, what Fission keeps of the window is still good",
            _alive(H["window"]) and main_window() is H["window"] and _alive(H["area"]), (H["window"], H["area"]))


def qh10_fit():
    world = qj.ctx().world
    qj.left_tap("menu")
    h.wait_for(lambda: qj.open_panel() == "menu" and qj.menus().menu.shown, "≡ opened the menu")
    qj.menu_click(("view_page",))
    rest(10)
    shown = {text: action for action, text, _checked in qj.palette_state()["menu"]}
    h.check("QH10 the navigation bar page offers nothing that only moves the desktop's camera",
            not {"Constrained Orbit", "Pan", "Zoom", "Look At", "Multiple Views"} & set(shown), sorted(shown))
    qj.menu_click(shown["Fit"])
    rest(10)
    box = qj.body_solid().Shape.BoundBox
    size = max(box.XLength, box.YLength, box.ZLength) * world.scale / 1000.0
    h.check("QH10 Fit brings the design in front of you, 45 cm long", abs(size - 0.45) < 0.01
            and (V(*world.centre_mm) - box.Center).Length < 1.0, (size, world.centre_mm))
    qj.ctx().reset_world()
    tap_b()
    tap_b()
    h.check("QH10 back at true size", world.scale == 1.0, world.scale)


def _menu_seen():
    """The menu is open and VR's panel shows it as it is now, where it stays (as on_widget waits)."""
    menu = _menu()
    panel = qj.mirrored(menu) if menu is not None else None
    if panel is None or panel.digest is None or panel.digest != panel.desktop_digest():
        H["menu_at"] = None
        return False
    now = (panel.region_size(), panel.pose)
    if (H.get("menu_at") or (None,))[0] != now:
        H["menu_at"] = (now, qj.frames())
    return qj.frames() >= H["menu_at"][1] + 8


def qh7_menu():
    """(The browser's menu runs a loop of its own: the click is sent without waiting for it.)"""
    qj.left_tap("primary")
    h.wait_for(lambda: qj.open_panel() == "x" and qj.mirrored(_browser()) is not None, "X shows the browser")
    rest(8)
    panel = qj.mirrored(_browser())
    x, y = panel.panel_pixel(_browser().viewport().mapTo(panel.widget, _row("Body1")))
    qj.right_press(qj._right_on_panel(panel, x / float(panel.w_px), y / float(panel.h_px)), "primary")


def _menu():
    from fission180 import vr_pointer

    popup = vr_pointer.open_popup()
    return popup if isinstance(popup, QtWidgets.QMenu) else None


qh7_menu.done = _menu_seen
qh7_menu.done_what = "A on the body's row: its menu, shown in VR"


def qh7_rename():
    menu = _menu()
    action = next(a for a in menu.actions() if a.text() == "Rename")
    panel = qj.mirrored(menu)
    x, y = panel.panel_pixel(menu.actionGeometry(action).center())
    qj.right_press(qj._right_on_panel(panel, x / float(panel.w_px), y / float(panel.h_px)), "trigger")
    H["clock"] = QtCore.QElapsedTimer()


qh7_rename.done = lambda: _rename_field() is not None and qj.keyboard().visible() and qj.keyboard().field is _rename_field()
qh7_rename.done_what = "Rename: the name's field, the keyboard on it"


def qh7_type():
    H["clock"].start()
    keys(qj.keyboard(), ["b", "o", "x"])


qh7_type.done = lambda: H["clock"].elapsed() > 700  # (the field ignores a lost focus for 0.6 s: inline_edit.GRACE_MS)
qh7_type.done_what = "the field's grace time over"


def qh7_elsewhere():
    on_widget(_browser().viewport(), _row("Origin"))


qh7_elsewhere.done = lambda: _rename_field() is None
qh7_elsewhere.done_what = "a click on another row closed the name's field"


def qh7_check():
    h.check("QH7 the name typed was kept", any(text.startswith("box") for text in _browser().labels()),
            _browser().labels()[-4:])


def qh8_close():
    from fission180 import commands, vr_messages, vr_messages_core

    commands.tell("Saved box (v1)")
    kinds = [kind for _stamp, kind, text in vr_messages.history() if text == "Saved box (v1)"]
    h.check("QH8 a save is no refusal in VR's message line", kinds and set(kinds) == {vr_messages_core.INFO}, kinds)
    for name in list(App.listDocuments()):
        App.closeDocument(name)


qh8_close.done = lambda: not App.listDocuments() and qj.vv().STATE.get("doc") is None
qh8_close.done_what = "every design closed"


def qh8_check():
    rest(20)
    h.check("QH8 no design in front: no keyboard until its box is clicked", not qj.keyboard().visible(),
            h.describe(qj.keyboard().field) if qj.keyboard().field is not None else None)
    from fission180 import home_ui

    pages = [s for s in home_ui._area().subWindowList() if isinstance(s.widget(), home_ui.HomeView)]
    h.check("QH8 there is one Home tab, not two", len(pages) == 1 and pages[0] is home_ui.subwindow(), pages)


def qh13_big_mesh():
    """The laser over a mesh of 160,000 triangles (a lattice has millions): a move only looks into the
    pieces its line goes through, though the desktop's view, which tells Coin where they are, never
    draws here (every triangle was tried at every move: 3.4 pictures a second)."""
    import Mesh
    from fission180 import mesh_fast
    from pivy import coin

    new_design()
    looked, made, separator = [0], [], coin.SoSeparator

    def hear(_data, action):
        if action.isOfType(coin.SoRayPickAction.getClassTypeId()):
            looked[0] += 1

    def counted():
        node, ear = separator(), coin.SoCallback()
        ear.setCallback(hear, None)
        node.addChild(ear)
        made.append(ear)
        return node

    coin.SoSeparator = counted  # (the pieces are made with an ear in each)
    try:
        body = App.ActiveDocument.addObject("Mesh::Feature", "Big")
        body.Mesh = Mesh.createSphere(20.0, 400)
        rest(20)
    finally:
        coin.SoSeparator = separator
    fast = mesh_fast._STATE["drawings"].get((body.Document.Name, body.Name))
    h.check("QH13 the big mesh is drawn in pieces", fast is not None and fast.switch.whichChild.getValue() == 1
            and len(made) > 100, (body.Mesh.CountFacets, len(made)))
    if qj.open_panel():
        qj.ctx().open_panel.close()  # (≡, still open after New, is in front of the design)
    hover(V(-7.0, -19.0, 3.0))  # (the pointer of this design's view)
    pointer, moves = qj.slot("pointer").pointer, []
    move = pointer.move
    pointer.move = lambda *args: (moves.append(args), move(*args))[1]
    looked[0] = 0
    try:
        for k in range(6):
            hover(V(-5.0 + 2 * k, -19.0, 3.0))
    finally:
        del pointer.move
    each = looked[0] / float(max(len(moves), 1))
    # (two looks a move: the pointer's own and FreeCAD's)
    h.check("QH13 a move of the laser looks into few of its pieces", moves and 0 < each < 0.3 * len(made),
            (each, len(made), len(moves), qj.ctx().laser.claimed, getattr(qj.ctx().laser, "panel", None)))
    App.closeDocument(body.Document.Name)


qh13_big_mesh.done = lambda: not App.listDocuments() and qj.vv().STATE.get("doc") is None
qh13_big_mesh.done_what = "the big mesh's design closed"


def qh_end():
    from fission180 import sketch_infer, vr_input, vr_settings

    App.ParamGet(sketch_infer.PARAMS).SetBool("GridSnapFull", H.get("full", False))
    vr_settings.set_smoothing(H.get("smoothing") or "strong")
    qj.ctx().apply_settings()
    qj.hands().clear()
    qj.J["hands"] = None
    vr_input.TEST = None
    h.check("QH ran to the end, VR still on", qj.vv().running())


STEPS = [qh_start, qh1_grid, qh2_menu, qh3_typed, qh4_extrude, qh4_check, qh5_dialog, qh5_capital, qh11_dialog, qh11_press, qh6_windows, qh6_measure, qh12_quick,
         qh9_faces, qh9_window, qh10_fit,
         qh7_menu, qh7_rename, qh7_type, qh7_elsewhere, qh7_check, qh8_close, qh8_check, qh13_big_mesh, qh_end]
