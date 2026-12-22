# SPDX-License-Identifier: LGPL-2.1-or-later
"""CREATE > Sweep with a guide rail shorter than its path: the Extent row, real input.

Ready sketches: a circle of radius 5 at the origin, a path 30 up, a rail from 5 beside it to 11
beside it, 20 up. Extent stands on Perpendicular to Path: a cone 20 high (it leaned over, 41
high, before 2026-12-22), and the blue ball sits at its end, on the path at 20, not at 30. The
ball dragged half way: 10 high. Full Extents: the ball goes to the path's end. Back, OK; a
double click on the timeline reads the choice back; Esc leaves the part."""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sweep_loft_steps as st

V = App.Vector
s = {}


def cone(height):
    a, b = 5.0, 5.0 + 0.3 * height
    return math.pi * height / 3 * (a * a + a * b + b * b)


def panel():
    return st.panel("sweep")


def ball():
    p = panel()
    handle = p.handles.get("distance") if p is not None else None
    return handle.point_at(handle.value()) if handle is not None else V(0, 0, -1)


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("SweepRailExtent")
    body = doc.addObject("PartDesign::Body", "Body")
    upright = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 90))
    for label, geometry, place in (
        ("Ring", Part.Circle(V(0, 0, 0), V(0, 0, 1), 5), App.Placement()),
        ("Path", Part.LineSegment(V(0, 0, 0), V(0, 30, 0)), upright),
        ("Rail", Part.LineSegment(V(5, 0, 0), V(11, 20, 0)), upright),
    ):
        sketch = body.newObject("Sketcher::SketchObject", label)
        sketch.Placement = place
        sketch.addGeometry(geometry, False)
    doc.recompute()
    h.fit()


def start():
    st.menu("Sweep")


def pick_profile():
    p = panel()
    h.check("the Sweep dialog is open", p is not None)
    h.check("no Extent for a single path", not p.extent.isVisible())
    if not p.profiles:
        h.click(V(-2, -2, 0))


def pick_path():
    h.check("the circle is the profile", len(panel().profiles) == 1, panel().profiles)
    h.check("clicked the path", h.click_edge(V(0, 0, 25)))


def pick_rail():
    ui.choose(panel().type, "Path + Guide Rail")
    h.check("clicked the rail", h.click_edge(V(9.5, 0, 15)))


def perpendicular():
    p = panel()
    h.check("Extent is shown", p.extent.isVisible())
    h.check("it ends square to the path", p.extent.currentText() == "Perpendicular to Path")
    h.check("a cone 20 high", abs(h.solid_volume() - cone(20)) < 0.5, h.solid_volume())
    h.check("the ball at its end", (ball() - V(0, 0, 20)).Length < 1e-6, ball())
    h.shot("sweep_rail_extent")
    s["drag"] = st.drag_ball_to(p.handles["distance"], V(0, 0, 10))


def dragged():
    p = panel()
    value = p.distance.value()
    h.check("dragged half way", abs(value - 0.5) < 0.06, value)
    height = 20 * value
    h.check("the cone follows", abs(h.solid_volume() - cone(height)) < 0.5, h.solid_volume())
    # (the ball stays under the mouse, the value is rounded to 0.001 of the 20 mm)
    h.check("the ball at its end", abs(ball().z - height) <= 0.0005 * 20 + 1e-6, ball())
    ui.choose(p.extent, "Full Extents")


def full():
    p = panel()
    h.check("Full Extents: the path's end counts", abs(ball().z - 30 * p.distance.value()) < 1e-6)
    ui.choose(p.extent, "Perpendicular to Path")


def back():
    h.check("back", abs(ball().z - 20 * panel().distance.value()) < 1e-6, ball())
    s["volume"] = h.solid_volume()
    h.task_button("OK")


def made():
    h.check("OK closes it", panel() is None)
    h.check("the part is as shown", st.near(st.total_volume(), s["volume"], 1e-6))
    st.edit_in_timeline("Sweep 1")


def edited():
    p = panel()
    if h.check("a double click opens it", p is not None):
        h.check("its Extent", p.extent.currentText() == "Perpendicular to Path")
        ui.choose(p.extent, "Full Extents")


def escape():
    h.check("the preview changed", not st.near(h.solid_volume(), s["volume"], 1e-4))
    st.esc()


def left_alone():
    h.check("Esc closes it", panel() is None)
    h.check("the part is as it was", st.near(st.total_volume(), s["volume"], 1e-6))
    h.check("no pop-up", not h.popups(), h.popups())


h.run(
    "sweep_rail_extent",
    [
        setup,
        start,
        pick_profile,
        pick_path,
        pick_rail,
        perpendicular,
        dragged,
        full,
        back,
        made,
        edited,
        escape,
        left_alone,
    ],
    paced_by="state",
)
