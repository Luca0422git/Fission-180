# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flange on the Front plane goes where an Extrude goes (2026-12-22: it went to -Y, Extrude of the
same sketch to +Y). Real mouse and keyboard.

A  A rectangle on the Front plane (XZ), Flange, OK: the plate lies from y = 0 to 1. Ctrl+Z and
   Ctrl+Y: gone, and back in the same place.
B  An extrude of the same rectangle would go there too.
C  An open line on the Front plane, Flange, 25: from y = 0 to 25, and its arrow points there.
"""

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p

b.beginner()


def spans():
    """[y from, y to] of every body."""
    import FreeCAD as App

    found = [o.Shape.BoundBox for o in App.ActiveDocument.Objects
             if o.TypeId == "PartDesign::Body" and not o.Shape.isNull() and o.Shape.Solids]
    return sorted([round(box.YMin, 4) + 0.0, round(box.YMax, 4) + 0.0] for box in found)


def sheet_tab():
    from fission180 import shell

    b.click_widget(shell.ribbon().tab_buttons["sheet_metal"])
    h.settle()


def a_plate():
    b.start("sheetmetal-front")
    b.new_design()
    b.plane("XZ")
    b.key("r")
    b.at(0, 0)
    p.typed("60\t40\n")
    b.end_tool()
    b.finish()
    sheet_tab()
    b.ribbon("Flange")
    h.settle()
    if not b.panel().refs:
        b.on_part(30, 0, 20)
        h.settle()
    b.button("OK")
    h.settle()
    h.check("A the plate goes to +Y", spans() == [[0, 1]], spans())
    b.undo()
    h.settle()
    h.check("A one Ctrl+Z", spans() == [], spans())
    b.redo()
    h.settle()
    h.check("A and back in the same place", spans() == [[0, 1]], spans())


def b_extrude():
    import FreeCAD as App

    from fission180 import extrude

    sketch = next(o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject")
    h.check("B an extrude of its sketch goes to +Y too", extrude.new_extrude_side(sketch) == -1.0)
    b.say_nothing_wrong("B")


def c_contour():
    b.new_design()
    b.plane("XZ")
    b.key("l")
    b.at(0, 0)
    b.at(30, 0)
    b.at(30, 20)
    b.end_tool()
    b.finish()
    sheet_tab()
    b.ribbon("Flange")
    h.settle()
    if not b.panel().refs:
        b.on_part(15, 0, 0)
        h.settle()
    p.typed("25")
    h.settle()
    _start, normal = b.panel()._contour_arrow()
    h.check("C the arrow points to +Y", normal.y > 0.999, normal)
    b.button("OK")
    h.settle()
    h.check("C the strip goes to +Y", spans() == [[0, 25]], spans())


h.run("sheetmetal_front_plane", [a_plate, b_extrude, c_contour], paced_by="state")
