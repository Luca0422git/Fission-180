# SPDX-License-Identifier: LGPL-2.1-or-later
"""An outline that is not closed: where it is open is shown, Extrude and Revolve say so, and a
gap a hair wide counts as closed. Real mouse clicks and keys.

A  A 40 x 30 rectangle whose last side stops 0.5 mm short, in an open sketch: no area, a red
   ring on each of the two ends (before: nothing told that it was open).
B  E: the dialog says the outline is open at the red rings and shows them; OK is refused with
   the same words (before: an empty dialog; OK said "click inside a sketch area", and there
   was none). Thin Extrude takes open lines: no rings. Esc.
C  Revolve says it too.
D  The gap is made 0.004 mm: the sketch shades the area, no ring; E takes it by itself; 5 mm,
   OK: 40 x 30 x 5.
E  A sketch of two circles touching from inside: a click in the crescent takes the crescent
   (before: the whole big disc); Shift is not needed for the small disc: both make the disc.
F  Only construction lines: the dialog says that.
G  Undo and Redo of the crescent.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from Fission180Tests.gui import arrow_input as arrows
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(b))


def line(a, b):
    return Part.LineSegment(V(*a, 0), V(*b, 0))


def failing():
    return [o.Name for o in App.ActiveDocument.Objects if "Invalid" in o.State]


def new_sketch(geometry, construction=False):
    from fission180 import commands, sketch_ui

    body = commands.ensure_body()
    sketch = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    sketch.addGeometry(geometry, construction)
    App.ActiveDocument.recompute()
    Gui.ActiveDocument.setEdit(sketch.Name)
    return sketch


def new_design(name):
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument(name)


def session():
    from fission180 import sketch_mode

    return sketch_mode._state.get("session")


def panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def revolve_panel():
    from fission180 import revolve_ui

    p = revolve_ui.RevolvePanel.last
    return p if p is not None and not p._closed else None


def rings(p):
    marks = getattr(getattr(p, "picker", None), "open_rings", None)
    return sorted((round(x, 3), round(y, 3)) for x, y, _z in marks.points) if marks else []


def esc():
    h.press(QtCore.Qt.Key_Escape)


ENDS = [(0.0, 0.0), (0.0, 0.5)]


# -- A
def open_rectangle():
    new_design("OpenOutline")
    s["sk"] = new_sketch([line((0, 0), (40, 0)), line((40, 0), (40, 30)),
                          line((40, 30), (0, 30)), line((0, 30), (0, 0.5))])  # fmt: skip


def red_drawn(point):
    """True when a red ring is on the screen round the point (its pixels, 9 at most away)."""
    return si.colour_near("#eb291f", si.screen_colours(point, 9))


def rings_in_sketch():
    shading = session().shading
    h.check("A nothing is shaded", shading.count == 0, shading.count)
    found = sorted((round(x, 3), round(y, 3)) for x, y, _z in shading.rings.points)
    h.check("A a red ring at each open end", found == ENDS, found)
    h.fit()
    h.shot("1-open-in-sketch")


def rings_drawn():
    h.check("A the rings are on the screen", red_drawn(V(0, 0, 0)) and red_drawn(V(0, 0.5, 0)),
            si.screen_colours(V(0, 0.5, 0), 9))
    h.check("A no ring on a closed corner", not red_drawn(V(40, 30, 0)))
    h.press("e")


# -- B
def extrude_says():
    p = panel()
    h.check("B Extrude opens", p is not None)
    text = p.message.text()
    h.check("B it says the outline is open at the rings",
            "outline is open at the 2 red rings" in text and text.startswith("⚠ Sketch 1 "), text)
    h.check("B the rings are shown", rings(p) == ENDS, rings(p))
    h.check("B ... on the screen", red_drawn(V(0, 0.5, 0)))
    h.shot("2-extrude-says")
    h.task_button("OK")


def ok_refused():
    p = panel()
    h.check("B OK keeps the dialog open and says why",
            p is not None and "outline is open" in p.message.text(), p and p.message.text())
    p.kind.setCurrentIndex(p.kind.findData("thin"))


def thin_no_rings():
    p = panel()
    h.check("B Thin Extrude: no rings", rings(p) == [], rings(p))
    p.kind.setCurrentIndex(p.kind.findData("solid"))


def solid_again():
    h.check("B solid again: the rings are back", rings(panel()) == ENDS, rings(panel()))
    esc()


# -- C
def start_revolve():
    h.check("B Esc closed it", panel() is None)
    h.ribbon("Revolve")


def revolve_says():
    p = revolve_panel()
    h.check("C Revolve opens", p is not None)
    text = p.message.text() if p is not None else ""
    h.check("C it says so too", "outline is open at the 2 red rings" in text, text)
    h.check("C the rings are shown", rings(p) == ENDS, rings(p))
    esc()


# -- D
def hair_gap():
    h.check("C Esc closed it", revolve_panel() is None)
    sketch = s["sk"]
    sketch.delGeometries([3])
    sketch.addGeometry(line((0, 30), (0, 0.004)))
    App.ActiveDocument.recompute()
    Gui.ActiveDocument.setEdit(sketch.Name)


def hair_is_closed():
    shading = session().shading
    h.check("D the area is shaded", shading.count == 1, shading.count)
    h.check("D no ring", shading.rings.points == [], shading.rings.points)
    h.press("e")


def hair_taken():
    p = panel()
    h.check("D Extrude takes it by itself", p is not None and len(p.profiles) == 1,
            p and p.profiles)
    h.check("D no message", p.message.text() == "", p.message.text())
    arrows.type_distance("5")


def ok():
    h.task_button("OK")


def hair_built():
    h.check("D 40 x 30 x 5", near(h.solid_volume(), 6000.0, 1e-4), h.solid_volume())
    h.check("D nothing failing", not failing(), failing())
    # -- E
    new_design("Crescent")
    s["sk"] = new_sketch([Part.Circle(V(0, 0, 0), V(0, 0, 1), 20),
                          Part.Circle(V(10, 0, 0), V(0, 0, 1), 10)])  # fmt: skip


def crescent_sketch():
    h.check("E two areas are shaded", session().shading.count == 2, session().shading.count)
    h.fit()
    h.click(V(-12, 3, 0))


def crescent_picked():
    areas = session().areas
    picked = [round(areas.regions[i].area) for i in areas.picked_indices()]
    h.check("E the crescent is picked in the sketch", len(picked) == 1
            and abs(picked[0] - 300 * math.pi) < 10, picked)
    h.press("e")


def crescent_dialog():
    p = panel()
    h.check("E Extrude has it", p is not None and len(p.profiles) == 1, p and p.profiles)
    arrows.type_distance("5")


def crescent_built():
    want = 300 * math.pi * 5
    h.check("E the crescent, not the disc", near(h.solid_volume(), want, 1e-6),
            (h.solid_volume(), want))
    h.shot("3-crescent")
    Gui.runCommand("Std_Undo")


def undone():
    left = [o.Name for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Pad"]
    h.check("G Undo takes the extrude away", not left, left)
    Gui.runCommand("Std_Redo")


def redone():
    h.check("G Redo brings the crescent back",
            near(h.solid_volume(), 300 * math.pi * 5, 1e-6), h.solid_volume())
    # -- F
    new_design("Construction")
    s["sk"] = new_sketch([line((0, 0), (40, 0)), line((40, 0), (0, 30)),
                          line((0, 30), (0, 0))], construction=True)  # fmt: skip


def construction_e():
    h.check("F no rings on construction lines", session().shading.rings.points == [])
    h.press("e")


def construction_says():
    p = panel()
    text = p.message.text() if p is not None else ""
    h.check("F Extrude says they are construction lines", "only construction lines" in text, text)
    esc()


def end():
    h.check("F Esc closed it", panel() is None)


h.run(
    "sketch_open_outline",
    [open_rectangle, rings_in_sketch, rings_drawn, extrude_says, ok_refused, thin_no_rings, solid_again,
     start_revolve, revolve_says, hair_gap, hair_is_closed, hair_taken, ok, hair_built,
     crescent_sketch, crescent_picked, crescent_dialog, ok, crescent_built, undone, redone,
     construction_e, construction_says, end],
    paced_by="state",
)  # fmt: skip
