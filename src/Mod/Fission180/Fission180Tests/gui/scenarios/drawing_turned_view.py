# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view turned on its sheet is worked on like any other (drawings bug hunt 3, 2026-12-21).
Real input. The plate (drawing2_steps), the length of its bottom edge dimensioned, then
MODIFY > Rotate by 90 degrees:

  A  the dimension turns with the view and still says 80 (TechDraw measures along the paper: 0)
  B  a click on a hole where it is now: Dimension gives its diameter, Center Mark puts the mark on
     it (a click found nothing there, and the mark landed beside the hole)
  C  Ctrl+Z three times: as it was before the turn"""

import math

from PySide import QtCore

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

EDGE = (0.0, -25.0)
state = {}


def text(dim):
    from fission180 import drawing

    return drawing.dimension_text(dim)


def on_paper(u, v):
    """Where a point of the plate's view is on the sheet once turned by 90 degrees."""
    from fission180 import drawing

    x, y = drawing.view_position(w.base())
    return x - v, y + u


def a_command():
    state["before"] = w.STORE["len"].Type
    w.menu("MODIFY", "Rotate")


def a_pick():
    w.click(0, 0)


def a_angle():
    p = d.panel_of("RotatePanel")
    if h.check("the Rotate dialog has the view", p is not None and len(p.picked) == 1, d.panel()):
        d.type_into(p.angle, "90")


def a_ok():
    d.ok()


def a_turned():
    dim = w.STORE["len"]
    h.check("turned by 90", abs(w.base().Rotation.Value - 90) < 1e-6, w.base().Rotation)
    h.check("the length still says 80", text(dim) == "80" and bool(dim.Visibility), text(dim))
    h.check("it stands beside the turned edge", dim.X.Value > 35 and abs(dim.Y.Value) < 1,
            (dim.X, dim.Y))
    h.shot("a-turned")


def b_dimension():
    state["dims"] = [x.Name for x in w.dims()]
    d.click_at(380, 250)
    d.key("d")


def b_hole():
    x, y = on_paper(*w.HOLE2)
    d.click_at(x, y + w.HOLE_R)


def b_place():
    d.click_at(60, 260)


def b_end():
    d.key(QtCore.Qt.Key_Escape)


def b_made():
    new = [x for x in w.dims() if x.Name not in state["dims"]]
    h.check("the hole's diameter", len(new) == 1 and text(new[0]) == "⌀10",
            [(x.Type, text(x)) for x in new])


def b_mark():
    w.menu("GEOMETRY", "Center Mark")


def b_mark_hole():
    x, y = on_paper(*w.HOLE2)
    d.click_at(x, y + w.HOLE_R)


def b_marked():
    x, y = on_paper(*w.HOLE2)
    bx, by = on_paper(0, 0)
    lines = [
        e.BoundBox.Center for e in w.base().getVisibleEdges(True) if abs(e.Length - 16) < 1e-3
    ]
    hits = [c for c in lines if math.hypot(c.x - (x - bx), c.y - (y - by)) < 0.01]
    h.check("both lines of the mark cross in the hole", len(hits) == 2,
            [(round(c.x, 2), round(c.y, 2)) for c in lines])
    h.shot("b-marked")


def c_undo():
    d.undo()


def c_back():
    dim = w.STORE["len"]
    h.check("as before the turn", abs(w.base().Rotation.Value) < 1e-6 and len(w.dims()) == 1,
            (w.base().Rotation, w.dims()))
    h.check("the length too", (dim.Type, text(dim)) == (state["before"], "80"), (dim.Type, text(dim)))


h.run(
    "drawing_turned_view",
    [w.new_design("Turn")]
    + w.sheet_steps()
    + [d.wait_geometry(1500)]
    + w.dimension_steps("len", [EDGE], (0.0, -40.0), "DistanceX")
    + [a_command, a_pick, a_angle, a_ok, a_turned]
    + [b_dimension, b_hole, b_place, b_end, b_made, b_mark, b_mark_hole, b_end, b_marked]
    + [c_undo, c_undo, c_undo, c_back],
    paced_by="state",
)
