# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo, redo and cancel: the bug hunt of 2026-12-18, part 1 (undo_hunt_steps.tool_steps says
what each tool goes through: Esc and Cancel leave nothing behind; OK is one undo step named
after the tool; Ctrl+Z / Ctrl+Y / three steps back and forth with no ghost step; an edit
from the timeline is one undo step). Real input through the X server.

B1 a block 40 x 30 x 10 at the origin, B2 a block 20 x 20 x 10 at x 60..80; each made in an
undo step of its own (Sketch, Extrude), so there are steps to go back through.

Tools: Offset Plane on B1's top, Extrude of B1's top face, Press Pull of B1's right face,
Fillet of B1's front top edge, Chamfer of its back top edge, Shell with B1's bottom face open.
At the end: a mix of Ctrl+Z, the design saved, closed and opened again: what is on disk is
what was on the screen.

First, E held down (the keyboard repeats it, as when a hand rests on the key a moment) with
B1's top face selected: Extrude opens once and keeps the face (it opened again at every
repeat, each time dropping the dialog before and the face picked for it).
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import undo_hunt_steps as u
from Fission180Tests.gui import x_input as xi

V = App.Vector
st = {}


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("HuntUndo")
    first = commands.ensure_body()
    planes = sketch_ui.origin_planes(first)
    for i, (x0, y0, x1, y1) in enumerate(((0, 0, 40, 30), (60, 0, 80, 20))):
        doc.openTransaction("Sketch")
        sketch = sketch_ui.create_sketch(first, (planes["XY_Plane"], ""))
        h.draw_rectangle(sketch, x0, y0, x1, y1)
        doc.commitTransaction()
        doc.openTransaction("Extrude")
        extrude.make(first, sketch, {"distance": 10.0, "operation": "new_body" if i else "join"})
        doc.recompute()
        doc.commitTransaction()
    Gui.Selection.clearSelection()
    h.fit()
    h.check("X input is available", xi.available())
    h.check("four undo steps to go back through", len(doc.UndoNames) >= 4, doc.UndoNames)


def b1():
    from Fission180Tests.gui import bodies_steps as bs

    return bs.bodies()[0]


def pick(kind, test):
    """Select the face or edge of B1 (its newest step's) that passes test(element)."""
    body = b1()
    # the newest step with a solid (an Offset Plane can be the body's newest step)
    tip = next(
        o
        for o in reversed(body.Group)
        if o.isDerivedFrom("PartDesign::Feature") and not o.Shape.isNull() and o.Shape.Solids
    )
    shape = tip.Shape
    items = shape.Faces if kind == "Face" else shape.Edges
    for i, element in enumerate(items, start=1):
        try:
            if test(element):
                Gui.Selection.addSelection(body, "%s.%s%d" % (tip.Name, kind, i))
                return
        except Exception:
            continue
    h.check("B1 has the %s to select" % kind.lower(), False)


def face_at(normal, coord, value):
    def test(face):
        n = face.normalAt(*face.Surface.parameter(face.CenterOfMass))
        return (n - V(*normal)).Length < 1e-6 and abs(
            getattr(face.CenterOfMass, coord) - value
        ) < 1e-6

    return test


def edge_at(y, z):
    def test(edge):
        a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
        return all(abs(p.y - y) < 1e-6 and abs(p.z - z) < 1e-6 for p in (a, b)) and edge.Length > 39

    return test


def key(letter):
    def press():
        u.into_view()
        xi.tap(letter)

    return press


def ribbon(label):
    return lambda: h.ribbon(label)


def top_z():
    return max(v.Point.z for v in b1().Shape.Vertexes)


def right_x():
    return max(v.Point.x for v in b1().Shape.Vertexes if v.Point.x < 50)


TOOLS = [
    u.Tool(
        "Offset Plane",
        ribbon("Offset Plane"),
        "distance",
        ("5", "10", "8", "12"),
        select=lambda: pick("Face", face_at((0, 0, 1), "z", top_z())),
        changes=False,
    ),
    u.Tool(
        "Extrude",
        key("e"),
        "distance",
        ("3", "6", "5", "8"),
        select=lambda: pick("Face", face_at((0, 0, 1), "z", top_z())),
    ),
    u.Tool(
        "Press Pull",
        key("q"),
        "field",
        ("2", "3", "2", "4"),
        select=lambda: pick("Face", face_at((1, 0, 0), "x", right_x())),
    ),
    u.Tool(
        "Fillet",
        key("f"),
        "radius",
        ("1", "2", "2", "3"),
        select=lambda: pick("Edge", edge_at(0, top_z())),
    ),
    u.Tool(
        "Chamfer",
        ribbon("Chamfer"),
        "distance",
        ("1", "1.5", "1", "2"),
        select=lambda: pick("Edge", edge_at(30, top_z())),
    ),
    u.Tool(
        "Shell",
        ribbon("Shell"),
        "inside",
        ("1", "2", "1", "1.5"),
        select=lambda: pick("Face", face_at((0, 0, -1), "z", 0.0)),
    ),
]


# -- E held down ---------------------------------------------------------------------------------
class _Repeats(QtCore.QObject):
    """Counts the keyboard's repeats of a held key."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def eventFilter(self, obj, event):
        try:
            if event.type() in (
                QtCore.QEvent.KeyPress,
                QtCore.QEvent.KeyRelease,
                QtCore.QEvent.ShortcutOverride,
            ) and event.isAutoRepeat():
                self.count += 1
        except Exception:
            pass
        return False


def held_press():
    Gui.Selection.clearSelection()
    h.fit()
    pick("Face", face_at((0, 0, 1), "z", top_z()))
    st["repeats"] = _Repeats()
    QtWidgets.QApplication.instance().installEventFilter(st["repeats"])
    u.into_view()
    xi.key("e", True)


held_press.done = lambda: st["repeats"].count >= 6
held_press.done_what = "the keyboard to repeat the held E"


def held_release():
    xi.key("e", False)
    QtWidgets.QApplication.instance().removeEventFilter(st["repeats"])


held_release.done = lambda: u.dialog() is not None
held_release.done_what = "the Extrude dialog"


def held_check():
    p = u.dialog()
    h.check(
        "E held down: Extrude open once, with the face selected for it",
        p is not None and bool(getattr(p, "profiles", None)),
        (type(p).__name__, getattr(p, "profiles", None), st["repeats"].count),
    )
    u.into_view()
    xi.tap("escape")


held_check.done = u.closed
held_check.done_what = "Esc to close Extrude"


# -- the end: a mix of undos, saved, closed, opened again -----------------------------------------
def end_undo():
    u.ctrl("z")
    u.ctrl("z")
    u.ctrl("y")
    u.ctrl("z")
    u.ctrl("z")


def end_save():
    st["on_screen"] = u.state()
    doc = App.ActiveDocument
    st["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180_undo_"), "HuntUndo.FCStd")
    doc.saveAs(st["path"])
    App.closeDocument(doc.Name)


end_save.done = lambda: App.ActiveDocument is None
end_save.done_what = "the design to close"


def end_open():
    App.openDocument(st["path"])


end_open.done = lambda: App.ActiveDocument is not None and Gui.ActiveDocument is not None
end_open.done_what = "the design to open again"


def end_check():
    now = u.state()
    for key_ in ("objects", "solids", "timeline"):
        h.check(
            "saved after a mix of undos: the %s on disk are what was on the screen" % key_,
            now[key_] == st["on_screen"][key_],
            (st["on_screen"][key_], now[key_]),
        )


steps = [setup, held_press, held_release, held_check]
for tool in TOOLS:
    steps += u.tool_steps(tool)
steps += [end_undo, end_save, end_open, end_check]

h.run("hunt_undo", steps, paced_by="state")
