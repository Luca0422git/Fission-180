# SPDX-License-Identifier: LGPL-2.1-or-later
"""Everything in a sketch on a face selected with a window, then Delete (the bug hunt of
2026-12-21): the projected edges went first, then FreeCAD's Delete was asked for corners that
were gone with them, and the whole program crashed.

Setup (in code): a block 60 x 40 x 20 and an open sketch on its top (Auto project puts the face's
four edges in) with a rectangle, a circle and a line that starts at the face's corner.

  A  a window round everything, Delete: nothing is left, nothing is said to be wrong; one Undo
     brings everything back, Redo takes it away again, Undo
  B  a distance from the rectangle to the projected left edge, then one between two of the
     rectangle's corners: that second one and the projected edge selected, Delete: these two and
     the distance on the projected edge go, no other constraint
  C  the circle's centre clicked, Delete: the circle stays, a tip says why, no undo step is left
     (an empty one was)
  D  the block still stands, Finish Sketch works
"""

import FreeCAD as App
import FreeCADGui as Gui
import Sketcher
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}


def sketch():
    return s["sketch"]


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("DeleteEverything")
    body = commands.ensure_body()
    base = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    h.draw_rectangle(base, 0, 0, 60, 40)
    doc.recompute()
    extrude.make(body, base, {"distance": 20.0})
    doc.recompute()
    top = [i for i, f in enumerate(body.Tip.Shape.Faces) if abs(f.CenterOfMass.z - 20) < 1e-6]
    made = s["sketch"] = sketch_ui.create_sketch(body, (body.Tip, "Face%d" % (top[0] + 1)))
    h.draw_rectangle(made, 10, 8, 30, 24)
    h.draw_circle(made, 44, 20, 6)
    doc.recompute()
    h.fit()
    sketch_ui.open_sketch(made)


def line_key():
    h.check("four edges projected", len(sketch().ExternalGeo) == 6, sketch().ExternalGeo)
    h.press("l")


def line_from():
    si.click(V(60, 40, 20))


def line_to():
    si.click(V(52, 32, 20))


def line_end():
    h.press(QtCore.Qt.Key_Escape)
    h.press(QtCore.Qt.Key_Escape)
    s["all"] = state()
    h.check("six curves", s["all"][0] == 6, s["all"])


def state():
    """(curves, projected curves, constraints) of the sketch."""
    k = sketch()
    return len(k.Geometry), len(k.ExternalGeo) - 2, len(k.Constraints)


def window():
    h.click_empty()
    h.drag(h.screen_point(V(-4, -4, 20)), h.screen_point(V(64, 44, 20)))


def a_delete():
    from fission180 import sketch_select

    names = sketch_select.selected_names(sketch())
    h.check(
        "A the window takes the curves and the projected edges",
        sum(n.startswith("Edge") for n in names) == 6
        and sum(n.startswith("ExternalEdge") for n in names) == 4,
        names,
    )
    s["undo"] = len(App.ActiveDocument.UndoNames)
    h.press(QtCore.Qt.Key_Delete)


def a_gone():
    h.check("A Delete: nothing is left", state() == (0, 0, 0), state())


def undo():
    Gui.runCommand("Std_Undo")


def redo():
    Gui.runCommand("Std_Redo")


def a_back():
    h.check("A one Undo brings everything back", state() == s["all"], (state(), s["all"]))


def b_select():
    k = sketch()
    left = next(
        i
        for i, g in enumerate(list(k.ExternalGeo)[2:])
        if abs(g.StartPoint.x) < 1e-6 and abs(g.EndPoint.x) < 1e-6
    )
    k.addConstraint(Sketcher.Constraint("Distance", 0, 1, -3 - left, 10.0))
    k.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 20.0))
    k.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 16.0))
    k.solve()
    s["types"] = si.constraint_types(k)
    doc = App.ActiveDocument
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, k.Name, "ExternalEdge%d" % (left + 1))
    Gui.Selection.addSelection(doc.Name, k.Name, "Constraint%d" % (len(k.Constraints) - 1))
    h.press(QtCore.Qt.Key_Delete)


def b_check():
    types = si.constraint_types(sketch())
    wanted = [t for t in s["types"] if t not in ("Distance", "DistanceX")]
    h.check("B only the two distances went", types == wanted, (types, wanted))
    h.check("B ...and one projected edge", state()[:2] == (6, 3), state())


def c_centre():
    si.click(V(44, 20, 20))


def c_delete():
    s["steps"], s["now"] = App.ActiveDocument.UndoNames[:], state()
    h.press(QtCore.Qt.Key_Delete)


def c_said():
    h.check("C a point of a curve: it stays", state() == s["now"], state())
    h.check("C ...a tip says why", "goes with its curve" in si.tooltip(), si.tooltip())
    h.check("C ...no empty undo step", App.ActiveDocument.UndoNames == s["steps"])


def d_finish():
    h.ribbon("Finish Sketch")


def d_check():
    h.check("D the sketch closed", h.in_sketch() is None)
    h.check("D the block stands", abs(h.solid_volume() - 48000) < 1e-6, h.solid_volume())


h.run(
    "sketch_delete_everything",
    si.watched(
        [
            setup,
            line_key,
            line_from,
            line_to,
            line_end,
            window,
            a_delete,
            a_gone,
            undo,
            a_back,
            redo,
            a_gone,
            undo,
            a_back,
            b_select,
            b_check,
            c_centre,
            c_delete,
            c_said,
            d_finish,
            d_check,
        ]
    ),
    paced_by="state",
)
