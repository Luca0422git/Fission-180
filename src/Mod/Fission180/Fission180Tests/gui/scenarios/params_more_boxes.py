# SPDX-License-Identifier: LGPL-2.1-or-later
"""Value boxes that took a number only take a parameter or a formula too, with real input
(the parity round of 2026-12-22).

P  Plane Along Path on a line from (0, -20) to (40, -20): Distance `Share / 2`, Share = 0.5: x = 10;
   "2 * Share + 1" (2) is refused in words; OK; Share = 1: x = 20; opened again: the formula is listed.
C  Chamfer of a surface box's corner (30 x 20 x 10, open at the top), Distance and Angle, Distance 2,
   Angle `Tilt` = 30 deg; Tilt = 45 deg: the bevel follows (areas worked out by hand).
R  A parameter nothing uses is made and changed: no step is computed again; Tilt: the chamfer is.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as s
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import surface4_steps as s4
from Fission180Tests.gui import surface_steps as st

V = App.Vector
S = {}


def doc():
    return App.ActiveDocument


def p_setup():
    from fission180 import parameters

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("MoreBoxes")
    parameters.add_user(doc(), "Share", "", "0.5")
    h.fit()


def p_sketch():
    h.ribbon("Create Sketch")


def p_xy():
    pl.click_square("XY_Plane")


p_xy.done = lambda: h.in_sketch() is not None
p_xy.done_what = "a sketch on XY"


def p_line():
    sk = h.in_sketch()
    a, c = (V(*h.to_sketch(sk, V(x, -20, 0)), 0) for x in (0, 40))
    sk.addGeometry(Part.LineSegment(a, c))
    doc().recompute()
    h.ribbon("Finish Sketch")


def p_plane():
    h.click_empty()
    s.menu("CONSTRUCT", "Plane Along Path")


def p_click_line():
    h.fit()
    h.click_edge(V(10, -20, 0))


def plane_x():
    found = s.datums("PartDesign::Plane")
    return round(found[0].getGlobalPlacement().Base.x, 6) if found else None


p_click_line.done = lambda: plane_x() == 20
p_click_line.done_what = "a plane halfway"


def p_too_far():
    di.type_into(s.construct_panel().fraction, "2 * Share + 1")


def p_refused():
    p = s.construct_panel()
    h.check("P: 2 is refused in words", "from 0 to 1" in p.message.text(), p.message.text())
    di.type_into(p.fraction, "Share / 2")


p_refused.done = lambda: plane_x() == 10
p_refused.done_what = "the plane at x = 10"


def p_ok():
    from fission180 import parameters

    h.shot("P-formula")
    h.task_button("OK")
    parameters.set_user(doc(), "Share", "1")
    doc().recompute()
    h.check("P: Share = 1: the plane follows to x = 20", plane_x() == 20, plane_x())
    s.double_click_timeline(s.datums("PartDesign::Plane")[0])


p_ok.done = lambda: s.construct_panel() is not None and s.construct_panel().editing
p_ok.done_what = "the plane opened for editing"


def p_again():
    p = s.construct_panel()
    text = p.formula_label.text()
    h.check("P: the formula is listed", "Distance = Share / 2" in text, text)
    h.check("P: 0.5 in the box", p.fraction.value() == 0.5, p.fraction.value())
    h.task_button("OK")
    h.check("P: still there after OK", plane_x() == 20, plane_x())


def bevel(angle, d=2.0):
    t = math.tan(math.radians(angle))
    return 1600.0 - (d + d * t) * 10 + d / math.cos(math.radians(angle)) * 10 - d * d * t / 2


def c_setup():
    from fission180 import parameters

    s4.new_design("MoreBoxesChamfer")
    S["box"] = s4.surface_box()
    parameters.add_user(doc(), "Tilt", "deg", "30")
    doc().recompute()
    h.fit()
    st.tab("SURFACE")
    Gui.Selection.clearSelection()
    st.menu("MODIFY", "Chamfer")


def c_corner():
    h.click_edge(V(30, 0, 5))


def c_type():
    p = s4.panel()
    di.choose(p.chamfer_type, p.chamfer_type.itemText(p.chamfer_type.findData("angle")))
    s4.type_main("2")
    di.type_into(p.fields["angle"][0].widget, "Tilt")


def c_shown():
    s4.settle()
    area = st.area(S["box"])
    h.check("C: the preview at 30 deg", s4.near(area, bevel(30), 1e-5), (area, bevel(30)))
    h.check("C: listed", "Angle = Tilt" in s4.panel().formula_label.text())
    h.shot("C-angle")
    st.ok()


def c_follows():
    from fission180 import parameters

    rows = [r for r in parameters.model_parameters(doc()) if r["parameter"] == "Angle"]
    h.check("C: the angle is in Change Parameters", len(rows) == 1 and rows[0]["shown"] == "Tilt", rows)
    parameters.set_user(doc(), "Tilt", "45")
    doc().recompute()
    area = st.area(S["box"])
    h.check("C: Tilt = 45 deg: it follows", s4.near(area, bevel(45), 1e-5), (area, bevel(45)))


class Seen:
    def __init__(self):
        self.names = []

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def r_only_what_depends():
    from fission180 import parameters

    seen = Seen()
    App.addDocumentObserver(seen)
    try:
        parameters.add_user(doc(), "Loose", "mm", "3")
        doc().recompute()
        parameters.set_user(doc(), "Loose", "4")
        doc().recompute()
        h.check("R: only the parameters themselves", set(seen.names) <= {"Parameters"}, seen.names)
        parameters.set_user(doc(), "Tilt", "30")
        doc().recompute()
        h.check("R: Tilt computes the chamfer", len(set(seen.names)) > 1, seen.names)
    finally:
        App.removeDocumentObserver(seen)
    area = st.area(S["box"])
    h.check("R: back at 30 deg", s4.near(area, bevel(30), 1e-5), (area, bevel(30)))


h.run(
    "params_more_boxes",
    [
        p_setup, p_sketch, p_xy, p_line, p_plane, p_click_line, p_too_far, p_refused, p_ok, p_again,
        c_setup, c_corner, c_type, c_shown, c_follows, r_only_what_depends,
    ],
    paced_by="state",
)  # fmt: skip
