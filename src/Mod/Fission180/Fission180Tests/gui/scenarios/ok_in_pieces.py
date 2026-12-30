# SPDX-License-Identifier: LGPL-2.1-or-later
"""OK right after a value was typed, before its preview: the design is computed a few steps at a time with the small
window up (in_pieces_ui.py by proposed_operation._built_at_ok), and Stop leaves the dialog open.

Home, a block 40 x 40, its top at z 40, and five plates of the same size under it, each with a copy beside it. A Hole in
the middle of Home, All, and a Revolve (a turned rod along the same line) go through all six.

For each of the two, its dialog open and its preview there:
  A  a value typed, OK at once: there are safe points in the hole's or the revolve's own work and between the steps; the
     design is what one recompute makes of the value, each step computed once; one Undo takes it back
  B  Stop in the middle: the dialog is open and says so, some steps wait, nothing is computed by itself. Cancel: all is
     as it was before the dialog, nothing waits
  C  Stop in the middle, then OK: as A
  D  Stop, then another value typed: its preview is whole; OK: that value everywhere
  E  Ctrl+Z in the middle: the dialog is closed and all is as it was before
"""

import FreeCAD as App
import FreeCADGui as Gui
from Fission180Tests.gui import harness as h
from PySide6 import QtCore, QtTest, QtWidgets

V = App.Vector
PLATES = 5
s = {"at": None, "points": [], "computed": []}


def doc():
    return App.ActiveDocument


def panel():
    from fission180 import taskui

    return taskui.current()


def _block(name, z, height):
    body = doc().addObject("PartDesign::Body", name)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = 40.0, 40.0, height
    box.Placement = App.Placement(V(-20, -20, z), App.Rotation())
    return body


def new_design():
    import Part

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("OkInPieces").UndoMode = 1
    home = _block("Home", 0, 40.0)
    for i in range(PLATES):
        plate = _block("Plate%d" % i, -20 * (i + 1), 10.0)
        beside = doc().addObject("Part::Mirroring", "Beside%d" % i)
        beside.Source, beside.Base, beside.Normal = plate, V(30, 0, 0), V(1, 0, 0)
    sketch = home.newObject("Sketcher::SketchObject", "Sketch")
    points = V(0, 60, 0), V(4, 60, 0), V(4, -140, 0), V(0, -140, 0)
    for one, other in zip(points, points[1:] + points[:1]):
        sketch.addGeometry(Part.LineSegment(one, other), False)
    sketch.Placement = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 90))
    doc().recompute()
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", home)
    h.fit()
    s["whole"] = design()
    App.addDocumentObserver(Computed())


class Computed:
    def slotRecomputedObject(self, obj):
        s["computed"].append(obj.Name)


def design():
    """What there is: the size of every body and copy, and what is not right."""
    names = ["Home"] + ["%s%d" % (what, i) for i in range(PLATES) for what in ("Plate", "Beside")]
    shapes = [doc().getObject(name).Shape for name in names]
    return tuple((len(shape.Faces), round(shape.Volume, 4)) for shape in shapes)


def waiting():
    from fission180 import in_pieces

    return in_pieces.waiting(doc())


# -- the two dialogs --------------------------------------------------------------------------------
class Hole:
    name, first, value, another, field = "Hole", "5", "9", "7", "diameter"

    def open(self):
        top = next(i for i, f in enumerate(doc().Home.Shape.Faces, 1) if abs(f.CenterOfMass.z - 40) < 1e-6)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc().Name, "Home", "Face%d" % top, 0, 0, 40)
        Gui.runCommand("Fission180_Hole")

    def through_all(self):
        p = panel()
        p.extent.setCurrentIndex(p.extent.findData("all"))


class Revolve:
    name, first, value, another, field = "Revolve", "90", "200", "120", "angle"

    def open(self):
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc().getObject("Sketch"))
        Gui.runCommand("Fission180_Revolve")

    def through_all(self):
        p = panel()
        if p.axis is None:
            lines = enumerate(doc().Sketch.Geometry, 1)
            edge = next(i for i, g in lines if abs(g.StartPoint.x) + abs(g.EndPoint.x) < 1e-6)
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(doc().Name, "Sketch", "Edge%d" % edge)
        p.operation.setCurrentIndex(p.operation.findData("cut"))
        p.operation.activated.emit(p.operation.currentIndex())


# -- what a person does -----------------------------------------------------------------------------
def typed(text):
    w = getattr(panel(), panel_of().field).widget
    w = w.findChild(QtWidgets.QLineEdit) or w
    w.setFocus()
    QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(w, text)


def panel_of():
    return s["dialog"]


def ok_at_once(text, end=None, at=3):
    """`text` typed (or none) and OK, each step a piece of its own; end(window) at the safe point number `at`."""
    from fission180 import in_pieces, in_pieces_ui

    kept = in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS
    s["points"], s["computed"] = [], []

    def safe(window, done, total):
        s["points"].append((done, total, window.dialog.isVisible()))
        if end is not None and len(s["points"]) == at:
            end(window.dialog)

    if text:
        typed(text)
    h.check("the value waits when OK is pressed", bool(panel().dirty) == bool(text))
    in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS, in_pieces_ui.ON_SAFE_POINT = 1, 0.0, 0, safe
    try:
        panel().accept()
    finally:
        in_pieces.FIRST, in_pieces.PIECE_S, in_pieces_ui.SHOW_MS = kept
        in_pieces_ui.ON_SAFE_POINT = None


def stop(dialog):
    s["half"] = waiting()
    next(b for b in dialog.findChildren(QtWidgets.QPushButton) if b.text() == "Stop").click()


def ctrl_z(dialog):
    s["half"] = waiting()
    QtTest.QTest.keyClick(dialog, QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


# -- the steps of the scenario ------------------------------------------------------------------------
def steps(dialog):
    letter = dialog.name + " "

    def opened():
        s["dialog"], s["undo"] = dialog, len(doc().UndoNames)
        dialog.open()

    def all_of_them():
        h.caught_up(panel())
        dialog.through_all()
        typed(dialog.first)  # (a dialog begins with the values of the one before)

    def preview_there():
        h.caught_up(panel())
        h.check(letter + "the preview goes through all six", all(faces > 6 for faces, _size in design()), design())

    def a():
        ok_at_once(dialog.value)

    def a_done():
        h.check(letter + "A OK closes the dialog", panel() is None)
        before = sum(1 for done, _total, _shown in s["points"] if not done)
        h.check(letter + "A stops before the steps and between them", 3 <= before < len(s["points"]), s["points"])
        h.check(letter + "A the small window is there", s["points"] and s["points"][-1][2], s["points"][-1:])
        s["made"] = design()
        wrong = [obj.Name for obj in doc().Objects if not obj.isValid()]
        h.check(letter + "A nothing waits, nothing is in error", not waiting() and not wrong, (waiting(), wrong))
        for obj in doc().Objects:
            obj.touch()
        doc().recompute()
        h.check(letter + "A as one recompute makes it", design() == s["made"] != s["whole"], (design(), s["made"]))
        often = {n: s["once"].count(n) for n in s["once"] if s["once"].count(n) > 1}
        h.check(letter + "A no step is computed twice", not often, often)

    def a_once():
        s["once"] = list(s["computed"])

    def undone():
        doc().undo()

    def as_before(which):
        def check():
            h.caught_up(panel())
            h.check(letter + which + ": as before the dialog", design() == s["whole"], design())
            h.check(letter + which + ": nothing waits", panel() is None and not waiting(), waiting())
            names = doc().UndoNames
            h.check(letter + which + ": no undo step more", len(names) == s["undo"], (s["undo"], names))

        check.__name__ = which
        return check

    def b():
        ok_at_once(dialog.value, stop, at=8)
        s["then"] = list(s["computed"])

    def b_stopped():
        from fission180 import proposed_operation

        h.caught_up(panel())
        text = panel().message.text() if panel() is not None else "closed"
        h.check(letter + "B the dialog says so and stays", proposed_operation.STOPPED in text, text)
        h.check(letter + "B some steps were computed, some wait", s["then"] and waiting(), (s["then"], waiting()))
        h.check(letter + "B nothing is computed by itself", s["computed"] == s["then"], s["computed"][len(s["then"]):])

    def cancel():
        h.task_button("Cancel")

    def c_ok():
        ok_at_once("")

    def c_done():
        h.check(letter + "C OK closes the dialog", panel() is None)
        h.check(letter + "C the design of A", design() == s["made"] and not waiting(), (design(), s["made"], waiting()))

    def d_another():
        typed(dialog.another)

    def d_preview():
        h.caught_up(panel())
        s["another"] = design()
        same = [one == other for one, other in zip(s["another"], s["made"])]
        h.check(letter + "D the preview is whole", not waiting() and not any(same), (waiting(), same))
        h.check(letter + "D nothing says stopped", "Stopped" not in panel().message.text(), panel().message.text())
        h.task_button("OK")

    def d_done():
        h.check(letter + "D that value everywhere", panel() is None and design() == s["another"], design())

    def e():
        ok_at_once(dialog.value, ctrl_z, at=8)

    a_done.__name__ = "a_done"
    begin = [opened, all_of_them, preview_there]
    return (
        begin + [a, a_once, a_done, undone, as_before("A undone")]
        + begin + [b, b_stopped, cancel, as_before("B cancelled")]
        + begin + [b, b_stopped, c_ok, c_done, undone, as_before("C undone")]
        + begin + [b, d_another, d_preview, d_done, undone, as_before("D undone")]
        + begin + [e, as_before("E")]
    )  # fmt: skip


h.run("ok_in_pieces", [new_design] + steps(Hole()) + steps(Revolve()), paced_by="state")
