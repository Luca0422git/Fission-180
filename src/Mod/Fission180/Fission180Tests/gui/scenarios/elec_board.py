# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 2D PCB editor in the real window, with mouse and keys (electronics_pcb_ui.py).

  A  An electronics design with a schematic (connector, resistor, LED): its 2D PCB opens with its ribbon tab
  B  Update from Schematic: the window lists the parts; Update brings them, waiting beside the board
  C  Board Shape: two clicks and typed numbers
  D  Parts are dragged to their places; M, right click turns
  E  R: a trace from pad to pad by clicks; Space changes the layer with a via; Ctrl+Z and Ctrl+Y
  F  U takes a trace back; Del on a part of the schematic says why not
  G  Copper Pour from Outline; Ctrl+D: the rule check
  H  F: from below, and back; Design Rules and Layer Stack windows; Dark, Light, Neon Lights
  I  Ctrl+1: the schematic, where a chosen part is chosen on the board too
  J  Saved, closed, opened: the same board
  K  Ripup All, then the Autorouter: all routed again in one undo step
  L  Board Shape from a sketch: the board is as big as the sketch; then the sketch grows and the board with it
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

MM = 1_000_000
keep = {}
PLACES = {"J1": (5, 10), "R1": (14, 6), "D1": (23, 10)}


def ui():
    from fission180 import electronics_pcb_ui

    return electronics_pcb_ui


def ops():
    from fission180.ecad import board_ops

    return board_ops


def page():
    return ui().current()


def canvas():
    return page().canvas


def board():
    return page().design.board


def part(name):
    return ops().footprint(page().design, name)


def pad(name, number):
    from fission180.ecad import place

    one = part(name)
    return place.pad_position(one, next(p for p in one.pads if p.number == number))


def pixel(x, y):
    px, py = canvas().view.to_px(x, y)
    return QtCore.QPoint(round(px), round(py))


def to(x, y):
    h.pointer_to(canvas(), pixel(x, y))
    QtTest.QTest.mouseMove(canvas(), pixel(x, y))
    h.settle()


def click(x, y, button=QtCore.Qt.LeftButton, mods=QtCore.Qt.NoModifier):
    to(x, y)
    QtTest.QTest.mouseClick(canvas(), button, mods, pixel(x, y))
    h.settle()


def drag(x1, y1, x2, y2):
    to(x1, y1)
    QtTest.QTest.mousePress(canvas(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pixel(x1, y1))
    for n in range(1, 5):
        QtTest.QTest.mouseMove(canvas(), pixel(x1 + (x2 - x1) * n / 4, y1 + (y2 - y1) * n / 4))
        h.settle()
    keep["wires"] = page().live.wires.airwires()
    QtTest.QTest.mouseRelease(canvas(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pixel(x2, y2))
    h.settle()


def key(which, mods=QtCore.Qt.NoModifier):
    QtTest.QTest.keyClick(h.keyboard_target() if QtWidgets.QApplication.focusWidget() else canvas(), which, mods)
    h.settle()


def window(name):
    return next((one for one in h.top_widgets() if one.objectName() == name and one.isVisible()), None)


def ok(name):
    box = window(name).findChild(QtWidgets.QDialogButtonBox)
    QtTest.QTest.mouseClick(box.button(QtWidgets.QDialogButtonBox.Ok), QtCore.Qt.LeftButton)
    h.settle()


def run(name):
    """A command of a ribbon menu."""
    active = Gui.Command.get(name).isActive()
    h.check("%s can run" % name, active, active)
    Gui.runCommand(name)
    h.settle()


# ------------------------------------------------------------------------------------------------- A
def a_open():
    from fission180 import electronics, electronics_ui
    from Fission180Tests import ecad_lamp

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("ElecBoard")
    obj = electronics.create(doc, "Lamp", design=ecad_lamp.schematic("Lamp"))
    electronics_ui.open_editor("elec_pcb", obj)


a_open.done = lambda: page() is not None and page().isVisible()
a_open.done_what = "the 2D PCB is in front"


def a_checks():
    from fission180 import electronics_ui

    h.check("A1 the ribbon shows 2D PCB", electronics_ui.STATE["kind"] == "elec_pcb", electronics_ui.STATE["kind"])
    h.check("A2 the picture is large", canvas().width() > 500 and canvas().height() > 400, canvas().size())
    active = [name for name in ui().COMMANDS if name in Gui.listCommands() and Gui.Command.get(name).isActive()]
    grey = set(ui().COMMANDS) - set(active) - (set() if _propose() else {"Fission180_ElecPcb" + one for one in ("Auto", "QuickWire", "QuickNet")})
    h.check("A3 its commands work", not grey, sorted(grey))
    h.check("A4 the schematic's parts are there at the first look", len(board().footprints) == 3 and "3 parts" in page().words.text(),
            page().words.text())


a_checks.done = lambda: Gui.Command.get("Std_Undo").getAction()[0].isEnabled()
a_checks.done_what = "Undo is there to be used"


def a_undo():
    canvas().setFocus()
    key(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)
    h.check("A5 one Ctrl+Z takes them back", not board().footprints, len(board().footprints))
    h.shot("empty")


# ------------------------------------------------------------------------------------------------- B, C
def b_update():
    h.ribbon("Update from Schematic")


b_update.done = lambda: window("Fission180ElecUpdate") is not None
b_update.done_what = "the window with what changes"


def b_take():
    listed = window("Fission180ElecUpdate").list
    texts = [listed.topLevelItem(n).text(0) for n in range(listed.topLevelItemCount())]
    h.check("B1 it lists three new parts", any("New parts (3)" in text for text in texts), texts)
    h.shot("update")
    ok("Fission180ElecUpdate")


b_take.done = lambda: len(board().footprints) == 3
b_take.done_what = "three parts on the board"


def c_shape():
    h.check("B2 four pads' airwires", page().open_count == 3, page().open_count)
    canvas().go_to((-30 * MM, -10 * MM, 50 * MM, 40 * MM))
    h.settle()
    h.ribbon("Board Shape")
    h.settle()
    h.check("C1 the tool", canvas().tool.name == "Board Outline", canvas().tool.name)
    click(0, 0)
    to(20 * MM, 15 * MM)
    key(QtCore.Qt.Key_3)
    box = canvas().box
    h.check("C  a number opens a box to type in, with the keyboard", box is not None and box.hasFocus(), QtWidgets.QApplication.focusWidget())
    QtTest.QTest.keyClicks(box, "0 x 20")
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Return)
    h.settle()
    box = ops().outline_box(page().design)
    h.check("C2 30 x 20 mm", box and [round(v / MM) for v in box] == [0, 0, 30, 20], box)
    h.check("C3 the tool is over", canvas().tool is canvas().idle, canvas().tool.name)


# ------------------------------------------------------------------------------------------------- D
def d_place():
    canvas().go_to((-30 * MM, -5 * MM, 40 * MM, 25 * MM))
    h.settle()
    for name, (x, y) in PLACES.items():
        one = part(name)
        spot = pad(name, "1")
        off = spot[0] - one.x, spot[1] - one.y
        drag(spot[0], spot[1], x * MM + off[0], y * MM + off[1])
        one = part(name)
        near = abs(one.x - x * MM) <= MM and abs(one.y - y * MM) <= MM
        h.check("D1 %s is where it was dropped" % name, near, (one.x / MM, one.y / MM))
        at = [spot for wire in keep["wires"] for spot in wire[1:3]]
        h.check("D2 its airwires came along", any(abs(p[0] - one.x) < 4 * MM and abs(p[1] - one.y) < 4 * MM for p in at), at)
    page().canvas.fit()
    h.settle()
    canvas().setFocus()
    key(QtCore.Qt.Key_Escape)
    click(*pad("D1", "1"))
    h.check("D3 a click chooses the part", canvas().selection and page().chosen_uids() == [part("D1").uid], canvas().selection)
    key(QtCore.Qt.Key_M)
    h.check("D4 M moves it", canvas().tool.name == "Move", canvas().tool.name)
    x, y = PLACES["D1"]
    to(x * MM, y * MM)
    click(x * MM, y * MM, QtCore.Qt.RightButton)
    h.shot("on_the_pointer")
    click(x * MM, y * MM)
    key(QtCore.Qt.Key_Escape)
    key(QtCore.Qt.Key_Escape)
    h.check("D5 a right click turned it", part("D1").angle % 180 == 90, part("D1").angle)
    h.shot("placed")


# ------------------------------------------------------------------------------------------------- E
def net_pads(net):
    return [(fp.reference, p.number) for fp in board().footprints for p in fp.pads if p.net == net]


def names():
    return sorted({p.net for fp in board().footprints for p in fp.pads if p.net and p.net != "GND"})


def e_route():
    canvas().setFocus()
    key(QtCore.Qt.Key_R)
    h.check("E1 R starts Route Manual", canvas().tool.name == "Route Manual", canvas().tool.name)
    for net in names():
        a, b = net_pads(net)
        click(*pad(*a))
        x, y = pad(*b)
        to((pad(*a)[0] + x) // 2, (pad(*a)[1] + y) // 2)
        if net == names()[0]:
            h.shot("routing")
        click(x, y)
    h.check("E2 only GND is left", page().open_count == 1, page().open_count)
    a, b = net_pads("GND")
    start, end = pad(*a), pad(*b)
    if a[0] != "D1":
        start, end = end, start
    click(*start)
    to(27 * MM, 13 * MM)
    key(QtCore.Qt.Key_Space)
    h.check("E3 Space: the other layer", page().look.active == "B.Cu", page().look.active)
    click(27 * MM, 17 * MM)
    click(*end)
    h.check("E4 everything is routed", page().open_count == 0, page().open_count)
    h.check("E5 a via", len(board().vias) == 1, len(board().vias))
    key(QtCore.Qt.Key_Escape)
    keep["tracks"] = len(board().tracks)
    h.shot("routed")


def e_undo():
    key(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


e_undo.done = lambda: not board().vias and page().open_count == 1
e_undo.done_what = "Ctrl+Z takes the last trace back"


def e_redo():
    key(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


e_redo.done = lambda: len(board().vias) == 1 and page().open_count == 0
e_redo.done_what = "Ctrl+Y brings it again"


# ------------------------------------------------------------------------------------------------- F
def f_ripup():
    canvas().setFocus()
    key(QtCore.Qt.Key_Escape)
    long = max((one for one in board().tracks if one.layer == "F.Cu"), key=ops().track_length)
    click((long.x1 + long.x2) // 2, (long.y1 + long.y2) // 2)
    h.check("F1 the trace is chosen", page().chosen_uids() == [long.uid], canvas().selection)
    key(QtCore.Qt.Key_U)
    h.check("F2 U takes it back", long.uid not in [one.uid for one in board().tracks] and page().open_count == 1, page().open_count)


f_ripup.done = lambda: page().open_count == 1
f_ripup.done_what = "one connection is open"


def f_back():
    key(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


f_back.done = lambda: page().open_count == 0
f_back.done_what = "Ctrl+Z puts the trace back"


def f_delete():
    click(*pad("R1", "1"))
    key(QtCore.Qt.Key_Delete)
    h.check("F3 a part of the schematic stays", len(board().footprints) == 3, len(board().footprints))
    h.check("F4 and it says why", "in the schematic" in page().words.text(), page().words.text())
    key(QtCore.Qt.Key_Escape)


# ------------------------------------------------------------------------------------------------- G
def g_pour():
    run("Fission180_ElecPcbPourOutline")


g_pour.done = lambda: window("Fission180ElecPour") is not None
g_pour.done_what = "the Copper Pour window"


def g_take():
    box = window("Fission180ElecPour").box.box("Signal")
    h.check("G1 GND is offered first", box.currentText() == "GND", box.currentText())
    h.shot("pour_window")
    bar = h.Gui.getMainWindow().findChild(QtWidgets.QWidget, "Fission180NavBar")
    h.check("G  the 3D view's bar is away", bar is None or not bar.isVisible(), bar)
    ok("Fission180ElecPour")


g_take.done = lambda: len(board().zones) == 1
g_take.done_what = "the pour is there"


def g_check():
    from fission180.ecad import drc

    zone = board().zones[0]
    h.check("G2 it is filled", zone.fresh and all(zone.filled.get(name) for name in zone.layers), (zone.fresh, zone.layers, list(zone.filled)))
    canvas().setFocus()
    key(QtCore.Qt.Key_D, QtCore.Qt.ControlModifier)
    keep["drc"] = drc


g_check.done = lambda: page().found is not None
g_check.done_what = "the rule check has run"


def g_checked():
    bad = [one.text for one in page().found if one.severity == "error"]
    h.check("G3 no error on this board", bad == [], bad)
    h.check("G4 the Errors panel is in front", page().panels.currentWidget() is page().errors, page().panels.currentWidget())
    h.shot("checked")


def _carry(name, x, y):
    """The part dragged to there (mm), by its first pad."""
    one, spot = part(name), pad(name, "1")
    drag(*spot, x * MM + spot[0] - one.x, y * MM + spot[1] - one.y)


def g_move():
    page().panels.setCurrentIndex(0)
    keep["at"] = {name: (part(name).x, part(name).y) for name in PLACES}
    x, y = keep["at"]["J1"]
    _carry("J1", x / MM, y / MM + 3)
    h.check("G5 a part that is moved in a pour is not judged by the old copper",
            part("J1").y != y and "zone" not in page().words.text() and not [one for one in page().marks if "zone" in one.text], page().words.text())
    _carry("R1", part("D1").x / MM, part("D1").y / MM)
    keep["said"] = page().words.text()
    h.check("G6 one part on another: the line under the picture says it", bool(page().marks) and "D1" in keep["said"], keep["said"])
    canvas().setFocus()
    key(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


g_move.done = lambda: (part("R1").x, part("R1").y) == keep["at"]["R1"]
g_move.done_what = "Ctrl+Z puts R1 back"


def g_moved():
    h.check("G7 after Ctrl+Z that line is gone", page().words.text() != keep["said"] and not page().marks, page().words.text())
    key(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


g_moved.done = lambda: (part("J1").x, part("J1").y) == keep["at"]["J1"]
g_moved.done_what = "Ctrl+Z puts J1 back"


# ------------------------------------------------------------------------------------------------- H
def h_below():
    canvas().setFocus()
    key(QtCore.Qt.Key_F)
    h.check("H1 F: from below", canvas().view.flip and page().look.active == "B.Cu", page().look.active)
    h.shot("below")
    key(QtCore.Qt.Key_F)
    h.check("H2 F: from above", not canvas().view.flip, canvas().view.flip)


def h_rules():
    run("Fission180_ElecPcbRules")


h_rules.done = lambda: window("Fission180ElecRules") is not None
h_rules.done_what = "the Design Rules window"


def h_classes():
    h.shot("rules")
    window("Fission180ElecRules").tabs.setCurrentIndex(1)
    h.settle()
    h.shot("classes")
    window("Fission180ElecRules").reject()


h_classes.done = lambda: window("Fission180ElecRules") is None
h_classes.done_what = "it is closed"


def h_stack():
    run("Fission180_ElecPcbStack")


h_stack.done = lambda: window("Fission180ElecStack") is not None
h_stack.done_what = "the Layer Stack Manager"


def h_stacked():
    h.shot("stack")
    window("Fission180ElecStack").reject()
    page().show_panel(page().layers)
    h.settle()
    h.shot("layers")


h_stacked.done = lambda: window("Fission180ElecStack") is None
h_stacked.done_what = "it is closed"


# ------------------------------------------------------------------------------------------------- I
def i_schematic():
    canvas().setFocus()
    keep["page"] = page()
    click(*pad("R1", "1"))
    key(QtCore.Qt.Key_1, QtCore.Qt.ControlModifier)


def _sch():
    from fission180 import electronics_sch_ui

    return electronics_sch_ui.current()


i_schematic.done = lambda: _sch() is not None
i_schematic.done_what = "Ctrl+1: the schematic"


def i_probe():
    design = _sch().design
    symbol = next(one for one in design.schematic.top.symbols if ops().model.field_text(one, "Reference") == "D1") if hasattr(
        ops().model, "field_text") else next(one for one in design.schematic.top.symbols if any(f.value == "D1" for f in one.fields))
    _sch().canvas.choose([symbol.uid])
    h.settle()
    there = keep["page"]
    h.check("I1 the LED is chosen on the board too", there.chosen_uids() == [ops().footprint(design, "D1").uid], there.canvas.selection)
    key(QtCore.Qt.Key_2, QtCore.Qt.ControlModifier)


i_probe.done = lambda: page() is not None
i_probe.done_what = "Ctrl+2: the board"


# ------------------------------------------------------------------------------------------------- J
def j_save():
    from fission180.ecad import store

    keep["text"] = store.dump(page().design)
    keep["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180-elec-board-"), "lamp.FCStd")
    doc = App.ActiveDocument
    doc.recompute()
    doc.saveAs(keep["path"])
    App.closeDocument(doc.Name)


j_save.done = lambda: page() is None
j_save.done_what = "the tab closed with the design"


def j_open():
    from fission180 import electronics, electronics_ui

    doc = App.openDocument(keep["path"])
    electronics_ui.open_editor("elec_pcb", electronics.designs(doc)[0])


j_open.done = lambda: page() is not None
j_open.done_what = "the board opens again"


def j_same():
    from fission180.ecad import store

    now = store.dump(page().design)
    h.check("J1 the same design", now == keep["text"], [name for name in now if now[name] != keep["text"].get(name)])
    h.check("J2 everything is still routed", page().open_count == 0, page().open_count)
    h.shot("reopened")


# ------------------------------------------------------------------------------------------------- K
def _propose():
    from fission180.ecad import autoroute

    return hasattr(autoroute, "propose")


def k_unroute():
    run("Fission180_ElecPcbRipupAll")
    h.check("K1 nothing is routed", not board().tracks and not board().vias, len(board().tracks))
    if _propose():
        run("Fission180_ElecPcbAuto")


k_unroute.done = lambda: not _propose() or window("Fission180ElecAutorouter") is not None
k_unroute.done_what = "the Autorouter's window"


def k_route():
    if _propose():
        h.shot("autorouter")
        ok("Fission180ElecAutorouter")


k_route.done = lambda: window("Fission180ElecAutorouter") is None
k_route.done_what = "the Autorouter is through"


def k_routed():
    if not _propose():
        h.check("K2 the Autorouter is grey while it is missing", not Gui.Command.get("Fission180_ElecPcbAuto").isActive())
        return
    h.check("K2 all routed", page().open_count == 0, page().open_count)
    words = page().words
    h.check("K2 and that is told in the colour of all text", " routed, " in words.text() and words.property("told") is False, words.text())
    h.shot("autorouted")
    canvas().setFocus()
    key(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)
    h.check("K3 one Ctrl+Z takes all of it back", not board().tracks, len(board().tracks))


def _on_a_wire(net=None):
    """A click in the middle of an airwire."""
    wire = next(one for one in page().live.wires.airwires() if net in (None, one[0]))
    (x1, y1), (x2, y2) = wire[1], wire[2]
    click((x1 + x2) / 2, (y1 + y2) / 2)
    return wire[0]


def k_wire():
    canvas().fit()
    keep["open"] = page().open_count
    run("Fission180_ElecPcbQuickWire")
    keep["net"] = _on_a_wire(next(one[0] for one in page().live.wires.airwires() if one[0] != "GND"))


k_wire.done = lambda: page().open_count == keep["open"] - 1 and window("Fission180ElecAutorouter") is None
k_wire.done_what = "QuickRoute Airwire has routed one connection"


def k_net():
    h.check("K4 of the clicked net alone", {one.net for one in board().tracks} == {keep["net"]}, {one.net for one in board().tracks})
    keep["open"] = page().open_count
    run("Fission180_ElecPcbQuickNet")
    keep["net"] = _on_a_wire()


k_net.done = lambda: not [1 for one in page().live.wires.airwires() if one[0] == keep["net"]] and window("Fission180ElecAutorouter") is None
k_net.done_what = "QuickRoute Signal has routed the net"


def k_lock():
    h.check("K5 the whole signal is routed", page().open_count < keep["open"], page().open_count)
    canvas().tool.key("Esc")
    run("Fission180_ElecPcbSelect")
    run("Fission180_ElecPcbLockAll")
    h.check("K6 all parts are locked", all(one.locked for one in board().footprints), "")
    h.shot("locked")
    run("Fission180_ElecPcbLockAll")
    run("Fission180_ElecPcbRipupAll")


def k_many():
    """QuickRoute Multiple: an airwire of each of two signals, then Enter."""
    page().canvas.choose([])
    run("Fission180_ElecPcbQuickMany")


k_many.done = lambda: canvas().tool.name == "QuickRoute Multiple"
k_many.done_what = "airwires can be gathered"


def k_gather():
    nets = sorted({one[0] for one in page().live.wires.airwires()})[:2]
    keep["nets"] = [_on_a_wire(net) for net in nets]
    h.check("K7 two signals gathered", len(set(keep["nets"])) == 2 and canvas().tool.nets == keep["nets"], canvas().tool.nets)
    canvas().tool.key("Enter")


k_gather.done = lambda: set(keep["nets"]) <= {one.net for one in board().tracks} and window("Fission180ElecAutorouter") is None
k_gather.done_what = "both signals have been routed"


def k_slice():
    one = max(board().tracks, key=lambda t: abs(t.x2 - t.x1) + abs(t.y2 - t.y1))
    x, y, count = (one.x1 + one.x2) / 2, (one.y1 + one.y2) / 2, len(board().tracks)
    long = ((one.x2 - one.x1) ** 2 + (one.y2 - one.y1) ** 2) ** 0.5
    dx, dy = -(one.y2 - one.y1) / long * MM / 5, (one.x2 - one.x1) / long * MM / 5
    canvas().tool.key("Esc")
    page().start_slice()
    canvas().tool.press(x + dx, y + dy)
    canvas().tool.press(x - dx, y - dy)
    h.check("K8 the trace is two", len(board().tracks) > count, (count, len(board().tracks)))
    h.expect_no_errors("Slice")
    page().select()
    run("Fission180_ElecPcbRipupAll")


# ------------------------------------------------------------------------------------------------- L
def l_sketch():
    import Part
    import Sketcher

    doc = App.ActiveDocument
    doc.openTransaction("Sketch")
    sketch = doc.addObject("Sketcher::SketchObject", "Edge")
    corners = [App.Vector(x, y, 0) for x, y in ((0, 0), (50, 0), (50, 35), (0, 35))]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        sketch.addGeometry(Part.LineSegment(a, b), False)
    for n in range(4):
        sketch.addConstraint(Sketcher.Constraint("Coincident", n, 2, (n + 1) % 4, 1))
    sketch.addConstraint([Sketcher.Constraint(kind, n) for n, kind in enumerate(("Horizontal", "Vertical", "Horizontal", "Vertical"))])
    keep["wide"] = sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 50.0))
    keep["sketch"] = sketch.Name
    doc.recompute()
    doc.commitTransaction()
    page().start_outline()
    page().commands["outline_from_sketch"]()


l_sketch.done = lambda: window("Fission180ElecFromSketch") is not None
l_sketch.done_what = "the window that asks for the sketch"


def l_take():
    ok("Fission180ElecFromSketch")


l_take.done = lambda: window("Fission180ElecFromSketch") is None
l_take.done_what = "it is closed"


def size():
    from fission180.ecad import outline

    x1, y1, x2, y2 = outline.box(outline.loops(board())[0])
    return (x2 - x1) / MM, (y2 - y1) / MM


def l_grow():
    h.check("L1 the board is the sketch's", size() == (50, 35), size())
    doc = App.ActiveDocument
    doc.openTransaction("Wider")
    doc.getObject(keep["sketch"]).setDatum(keep["wide"], App.Units.Quantity("60 mm"))
    doc.recompute()
    doc.commitTransaction()


l_grow.done = lambda: abs(size()[0] - 60) < 0.01
l_grow.done_what = "the board has grown with the sketch"


def l_looks():
    from fission180 import theme

    h.shot("from_sketch")
    for look in ("light", "neon", "dark"):
        theme.set_theme(look)
        h.settle()
        h.shot("look_" + look)


# ------------------------------------------------------------------------------------------------- M
def m_fan():
    Gui.runCommand("Fission180_ElecPcbFanoutNet")


m_fan.done = lambda: window("Fission180ElecFanout") is not None
m_fan.done_what = "the Fanout window"


def m_take():
    h.shot("fanout")
    keep["vias"] = len(board().vias)
    ok("Fission180ElecFanout")


m_take.done = lambda: window("Fission180ElecFanout") is None
m_take.done_what = "it is closed"


def m_corner():
    h.check("M1 the surface pads of GND have a via", len(board().vias) > keep["vias"] and board().vias[-1].net == "GND", len(board().vias))
    page().canvas.fit()
    h.shot("fanned")
    run("Fission180_ElecPcbMiter")
    h.check("M2 Miter waits for a corner", page().canvas.tool.name == "Miter", (page().canvas.tool.name, page().words.text()))
    h.shot("miter")


# ------------------------------------------------------------------------------------------------- N
def n_dimension():
    canvas().key("Esc")
    page().canvas.fit()
    run("Fission180_ElecPcbDimension")
    a, b = pad("R1", "1"), pad("R1", "2")
    for x, y in (a, b, ((a[0] + b[0]) // 2 + 3 * MM, (a[1] + b[1]) // 2 + 3 * MM)):
        click(x, y)
    key(QtCore.Qt.Key_Escape)
    said = [one.extra[0] for one in board().graphics if one.text == "dimension"]
    h.check("N1 a dimension is on the board", len(said) == 1 and " mm" in said[0], said)
    h.check("N2 and the undo step has its name", App.ActiveDocument.UndoNames[:1] == ["Dimension"], App.ActiveDocument.UndoNames[:2])
    h.shot("dimension")


def n_replace():
    canvas().choose([part("R1").uid])
    run("Fission180_ElecPcbReplace")


n_replace.done = lambda: window("Fission180ElecPcbReplace") is not None
n_replace.done_what = "the Replace window"


def n_take():
    box = window("Fission180ElecPcbReplace")
    keep["was"] = part("R1").name
    box.choose("R_0603" if keep["was"] != "R_0603" else "R_1206")
    h.shot("replace")
    ok("Fission180ElecPcbReplace")


n_take.done = lambda: window("Fission180ElecPcbReplace") is None
n_take.done_what = "it is closed"


def n_pair():
    now = part("R1").name
    h.check("N3 R1 has another footprint, also in the schematic", now != keep["was"] and any(
        field.value.endswith(now) for sheet in page().design.schematic.sheets.values() for one in sheet.symbols
        for field in one.fields if field.name == "Footprint"), now)
    Gui.runCommand("Std_Undo")
    h.check("N4 one Undo gives the old one back", part("R1").name == keep["was"], part("R1").name)
    run("Fission180_ElecPcbPair")
    h.check("N5 Route Differential Pair waits for a pad", page().canvas.tool.name == "Route Differential Pair")
    click(*pad("R1", "1"))
    h.check("N6 and says why this is none", "pair" in page().words.text(), page().words.text())
    key(QtCore.Qt.Key_Escape)
    run("Fission180_ElecPcbMultiple")
    click(*pad("R1", "1"))
    click(*pad("R1", "2"))
    h.check("N7 Route Multiple gathers pads", len(page().canvas.tool.gathered) == 2)
    key(QtCore.Qt.Key_Return)
    x, y = pad("R1", "1")
    to(x + 5 * MM, y + 6 * MM)
    page().canvas.tool.settle()
    h.check("N8 the traces hang on the pointer", page().canvas.tool.busy, page().words.text())
    key(QtCore.Qt.Key_Space)
    h.check("N9 Space: a via for each, and on they go on the other side",
            page().look.active == "B.Cu" and len(page().canvas.tool.bundle.pieces()) > 2, page().words.text())
    page().canvas.tool.settle()
    h.shot("multiple")
    key(QtCore.Qt.Key_Escape)


h.run(
    "elec_board",
    [a_open, a_checks, a_undo, b_update, b_take, c_shape, d_place, e_route, e_undo, e_redo, f_ripup, f_back, f_delete, g_pour, g_take, g_check,
     g_checked, g_move, g_moved, h_below, h_rules, h_classes, h_stack, h_stacked, i_schematic, i_probe, j_save, j_open, j_same,
     k_unroute, k_route, k_routed, k_wire, k_net, k_lock, k_many, k_gather, k_slice, l_sketch, l_take, l_grow, l_looks, m_fan, m_take, m_corner,
     n_dimension, n_replace, n_take, n_pair],
    paced_by="state",
)
