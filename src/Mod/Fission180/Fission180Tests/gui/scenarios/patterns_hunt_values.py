# SPDX-License-Identifier: LGPL-2.1-or-later
"""Values a careless beginner types into the pattern dialogs, and Change Parameters afterwards
(hunt of 2026-12-21), only real input in the dialogs:

1. A 40 x 30 x 10 box with a through hole r 2 at (20, 8).
2. Rectangular Pattern of the hole along X. Distance 0: refused with the reason, OK keeps the
   dialog open and says why. Quantity 0: never less than the original. Quantity
   1: one hole, the box in its place. Distance -10, Quantity 2: a hole at x = 10. Direction
   Type Symmetric: 10, 20, 30. OK pressed twice in a row makes one step.
3. Ctrl+Z / Ctrl+Y.
4. Change Parameters (its document side): Quantity shows 2, 3 gives five evenly spaced holes
   over the same distance; edit from the timeline: the dialog shows 3; Esc changes nothing.

Hand-derived: box 12000; a through hole r 2 removes pi 2^2 10.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import plane_input as pl

V = App.Vector
R = 2.0
ONE = [(20, 8)]


def centres():
    return ps.circle_centres(h.body().Shape, R, z=10)


def in_place():
    box = h.body().Shape.BoundBox
    return max(abs(box.XMin), abs(box.YMin), abs(box.XMax - 40), abs(box.YMax - 30)) < 1e-6


def start():
    Gui.Selection.clearSelection()
    h.ribbon("Rectangular Pattern")


def pick():
    ps.timeline_click("Extrude 2")


def box():
    ps.click_box("direction")


def axis():
    h.fit()
    pl.click_on_plane(V(-12, 0, 0))


def zero_distance():
    p = ps.panel()
    h.check("X axis picked", p and p.options["direction"] is not None)
    ps.type_value(p.distance_field.widget, "0")


def zero_refused():
    p = ps.panel()
    h.check("a distance of 0 is refused", "must not be 0" in p.message.text(), p.message.text())
    h.task_button("OK")


def zero_still_open():
    p = ps.panel()
    h.check("OK keeps the dialog open", p is not None)
    # (the last good preview stays beside the reason, as in patterns_params)
    h.check("OK says why again", "must not be 0" in p.message.text(), p.message.text())
    h.check("the part in its place", in_place(), centres())
    ps.type_value(p.distance_field.widget, "-10")
    ps.type_quantity(p.quantity, "0")


def zero_quantity():
    p = ps.panel()
    h.check("Quantity 0: the original stays", p.quantity.value() >= 1, p.quantity.value())
    ps.type_quantity(p.quantity, "1")


def one():
    h.check("Quantity 1: one hole, in its place", centres() == ONE and in_place(), centres())
    ps.type_quantity(ps.panel().quantity, "60")


def crowded():
    """60 holes over 10 mm lie over each other: said at once, not built until OK."""
    p = ps.panel()
    h.check("60 copies on 10 mm: drawn light", p.light and p.ghosts.count == 59, p.info.text())
    h.check("it says that they lie over each other", "over each other" in p.info.text(), p.info.text())
    h.check("the part still has its one hole", centres() == ONE, centres())
    ps.type_quantity(p.quantity, "2")


def backwards():
    h.check("Distance -10: a hole at x = 10", centres() == [(10, 8), (20, 8)], centres())
    b.choose(ps.panel().direction_type, "Symmetric")


def symmetric():
    h.check("Symmetric: 10, 20, 30", centres() == [(10, 8), (20, 8), (30, 8)], centres())
    h.task_button("OK")
    if ps.panel() is not None:
        h.task_button("OK")


def after_ok():
    h.check("the dialog closed", not Gui.Control.activeDialog())
    h.check("one pattern step", len(ps.patterns()) == 1, len(ps.patterns()))
    h.check("three holes", centres() == [(10, 8), (20, 8), (30, 8)] and in_place(), centres())
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def undone():
    h.check("Ctrl+Z: one hole, no pattern", centres() == ONE and not ps.patterns(), centres())
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


def redone():
    from fission180 import parameters

    h.check("Ctrl+Y: three holes", centres() == [(10, 8), (20, 8), (30, 8)], centres())
    doc = App.ActiveDocument
    feature = ps.patterns()[0]
    rows = [r for r in parameters.model_parameters(doc) if r["object"] == feature.Name]
    row = next(r for r in rows if r["label"] == "Quantity")
    h.check("Change Parameters shows Quantity 2", row["value"] == 2, row["value"])
    said = parameters.change_checked(
        doc, feature, row["path"], lambda: parameters.set_model(doc, row, "3"), "Quantity = 3"
    )
    h.check("Quantity 3 taken", said == "", said)


def five():
    want = [(10, 8), (15, 8), (20, 8), (25, 8), (30, 8)]
    h.check("five holes, evenly on both sides", centres() == want, centres())
    ps.timeline_double_click("Rectangular Pattern 1")


def edit_shows():
    p = ps.panel()
    h.check("the dialog shows Quantity 3", p and p.quantity.value() == 3, p and p.quantity.value())
    h.press(QtCore.Qt.Key_Escape)


def after_esc():
    h.check("Esc: five holes still", len(centres()) == 5 and in_place(), centres())


h.run(
    "patterns_hunt_values",
    b.box_steps("PatternHuntValues")
    + ps.make_cut("hole", (20, 8), R)
    + [
        start,
        pick,
        box,
        axis,
        zero_distance,
        zero_refused,
        zero_still_open,
        zero_quantity,
        one,
        crowded,
        backwards,
        symmetric,
        after_ok,
        undone,
        redone,
        five,
        edit_shows,
        after_esc,
    ],
    paced_by="state",
)
