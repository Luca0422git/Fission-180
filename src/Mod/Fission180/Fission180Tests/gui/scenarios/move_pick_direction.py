# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move/Copy > Translate > Direction (insert / export hunt, 2026-12-18), only real input.
Fusion's Translate has a Direction: Design XYZ (X / Y / Z Distance along the design's axes)
or Pick Direction: "select an edge or axis to move along, then specify Distance". Fission 180
had the first only, so a body could not be moved along a slanted edge.

The body: a box 0..40 x 0..30 x 10, drawn and extruded.

A  M, click the body, Move Type Translate: Direction shows Design XYZ with X / Y / Z
   Distance; X Distance 5 moves +X (a negative one -X): the arrows' way. Back to 0.
B  Direction Pick Direction: X / Y / Z Distance go, Edge / Axis and Distance come; the box
   waits for its click. Click the box's upright edge at (40, 0, 5): it is taken, an arrow
   stands at the middle of the body pointing up (+Z).
C  Distance 15: the body moves up 15 (z 15..25). -5: down 5 (z -5..5).
D  Drag the arrow up: the Distance grows. Type 15 again. OK: one Move step.
E  Double-click the step in the timeline: Translate, Pick Direction, the edge, Distance 15.
   Cancel: still z 15..25.
F  M, the body, Translate, Pick Direction: the origin axes are drawn; click the Y axis:
   Distance 10 moves +Y (y 10..40). OK.
"""

import FreeCAD as App

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

V = App.Vector


def body():
    found = s.bodies()
    return found[0] if found else None


def moves():
    return s.steps_of_kind("MoveCopy")


def box_is(name, expect, tol=1e-6):
    box = body().Shape.BoundBox
    got = [box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax]
    ok = all(abs(a - c) <= tol for a, c in zip(got, expect))
    return h.check(name, ok, (got, expect))


def panel():
    return s.panel()


def shown(widget):
    return widget is not None and widget.isVisibleTo(widget.window())


# -- A --------------------------------------------------------------------------------------------
def a_press_m():
    h.click_empty()
    h.fit()
    h.press("m")


a_press_m.done = lambda: panel() is not None
a_press_m.done_what = "the Move/Copy dialog"


def a_click_body():
    h.click(V(20, 15, 10))


a_click_body.done = lambda: panel() is not None and panel().options["bodies"] == [body()]
a_click_body.done_what = "the body picked"


def a_translate():
    p = panel()
    b.choose(p.move_type, "Translate")
    h.check("A Direction shown", shown(p.direction), p.direction.isVisible())
    h.check("A Design XYZ first", p.direction.currentText() == "Design XYZ", p.direction.currentText())
    h.check("A X Distance shown", shown(p.distance_fields[0].widget))
    h.check("A Distance (Pick Direction's) hidden", not shown(p.distance.widget))
    s.type_value(p.distance_fields[0].widget, "5")


def a_plus_x():
    box_is("A X Distance 5 moves +X", [5, 0, 0, 45, 30, 10])
    s.type_value(panel().distance_fields[0].widget, "-5")


def a_minus_x():
    box_is("A X Distance -5 moves -X", [-5, 0, 0, 35, 30, 10])
    s.type_value(panel().distance_fields[0].widget, "0")


# -- B --------------------------------------------------------------------------------------------
def b_pick_direction():
    p = panel()
    b.choose(p.direction, "Pick Direction")
    h.check("B X Distance hidden", not shown(p.distance_fields[0].widget))
    h.check("B Edge / Axis shown", shown(p.fields["dir"].widget))
    h.check("B Distance shown", shown(p.distance.widget))
    h.check("B the Edge / Axis box waits", p.active == "dir", p.active)
    h.fit()


def b_click_edge():
    h.click(V(40, 0, 5))


b_click_edge.done = lambda: panel() is not None and panel().options["dir_vec"] is not None
b_click_edge.done_what = "the edge taken"


def b_check():
    p = panel()
    way = p.options["dir_vec"]
    h.check("B the edge is upright, positive up", abs(way[2] - 1) < 1e-9, way)
    h.check("B the box names it", "Edge" in p.fields["dir"].button.text(), p.fields["dir"].button.text())
    arrow = p.dir_handle
    if h.check("B an arrow is drawn", arrow is not None):
        h.check(
            "B at the middle of the body, pointing up",
            (arrow.origin - V(20, 15, 5)).Length < 1e-6 and abs(arrow.direction.z - 1) < 1e-9,
            (arrow.origin, arrow.direction),
        )
    h.shot("B-arrow")


# -- C --------------------------------------------------------------------------------------------
def c_up():
    s.type_value(panel().distance.widget, "15")


def c_check_up():
    box_is("C Distance 15 moves up 15", [0, 0, 15, 40, 30, 25])
    s.type_value(panel().distance.widget, "-5")


def c_check_down():
    box_is("C Distance -5 moves down 5", [0, 0, -5, 40, 30, 5])


# -- D --------------------------------------------------------------------------------------------
def d_drag():
    arrow = panel().dir_handle
    if h.check("D the arrow", arrow is not None):
        start = arrow.base_point() + arrow.direction * (0.6 * arrow.size)
        h.drag(h.screen_point(start), h.screen_point(start + V(0, 0, 8)))


def d_check():
    p = panel()
    h.check("D dragged up: the Distance grew", p.options["distance"] > -2, p.options["distance"])
    s.type_value(p.distance.widget, "15")


def d_ok():
    box_is("D Distance 15 again", [0, 0, 15, 40, 30, 25])
    h.task_button("OK")


d_ok.done = lambda: panel() is None
d_ok.done_what = "the dialog closed"


def d_done():
    h.check("D one Move step", len(moves()) == 1, moves())
    box_is("D moved up 15", [0, 0, 15, 40, 30, 25])


# -- E --------------------------------------------------------------------------------------------
def e_edit():
    s.timeline_double_click(moves()[0])


e_edit.done = lambda: panel() is not None
e_edit.done_what = "the Move dialog"


def e_check():
    p = panel()
    h.check("E Translate", p.move_type.currentText() == "Translate", p.move_type.currentText())
    h.check("E Pick Direction", p.direction.currentText() == "Pick Direction", p.direction.currentText())
    h.check("E the edge", "Edge" in p.fields["dir"].button.text(), p.fields["dir"].button.text())
    h.check("E Distance 15", abs(p.options["distance"] - 15) < 1e-9, p.options["distance"])
    h.task_button("Cancel")


e_check.done = lambda: panel() is None
e_check.done_what = "the dialog closed"


def e_after():
    box_is("E Cancel: still up 15", [0, 0, 15, 40, 30, 25])


# -- F --------------------------------------------------------------------------------------------
def f_open():
    h.click_empty()
    h.fit()
    h.press("m")


f_open.done = lambda: panel() is not None
f_open.done_what = "the Move/Copy dialog"


def f_click_body():
    h.click(V(20, 15, 25))


f_click_body.done = lambda: panel() is not None and panel().options["bodies"] == [body()]
f_click_body.done_what = "the body picked"


def f_pick_direction():
    p = panel()
    b.choose(p.move_type, "Translate")
    b.choose(p.direction, "Pick Direction")
    h.check("F the Edge / Axis box waits", p.active == "dir", p.active)
    h.fit()


f_pick_direction.done = lambda: panel() is not None and panel().axis_picker is not None
f_pick_direction.done_what = "the origin axes drawn"


def f_click_y_axis():
    """Click the Y axis where the body does not hide it (as a person aims at a visible
    part of the line; where the part hides it the click is the part's)."""
    picker = panel().axis_picker
    _feature, start, end = picker.axes["Y_Axis"]
    spots = [start + (end - start) * f for f in (0.95, 0.9, 0.85, 0.8, 0.3, 0.25, 0.2, 0.15)]
    free = [p for p in spots if not h.under_mouse(p)]
    h.check("F a visible spot of the Y axis", bool(free), [h.under_mouse(p) for p in spots])
    h.click(free[0] if free else spots[0])


f_click_y_axis.done = lambda: panel() is not None and panel().options["dir_vec"] is not None
f_click_y_axis.done_what = "the Y axis taken"


def f_type():
    p = panel()
    way = p.options["dir_vec"]
    h.check("F the Y axis: +Y", abs(way[1] - 1) < 1e-9, way)
    s.type_value(p.distance.widget, "10")


def f_check():
    box_is("F Distance 10 moves +Y", [0, 10, 15, 40, 40, 25])
    h.task_button("OK")


f_check.done = lambda: panel() is None
f_check.done_what = "the dialog closed"


def f_done():
    h.check("F two Move steps", len(moves()) == 2, moves())
    box_is("F moved +Y 10", [0, 10, 15, 40, 40, 25])
    h.shot("end")


h.run(
    "move_pick_direction",
    [i.new_design("MovePickDirection")]
    + s.box_steps("box", (0, 0, 40, 30), 10, i.XY_CLICK)
    + [
        a_press_m,
        a_click_body,
        a_translate,
        a_plus_x,
        a_minus_x,
        b_pick_direction,
        b_click_edge,
        b_check,
        c_up,
        c_check_up,
        c_check_down,
        d_drag,
        d_check,
        d_ok,
        d_done,
        e_edit,
        e_check,
        e_after,
        f_open,
        f_click_body,
        f_pick_direction,
        f_click_y_axis,
        f_type,
        f_check,
        f_done,
    ],
    paced_by="state",
)
