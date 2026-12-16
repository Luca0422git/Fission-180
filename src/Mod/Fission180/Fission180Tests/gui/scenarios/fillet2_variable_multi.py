# SPDX-License-Identifier: LGPL-2.1-or-later
"""Variable radius on several edges of one set (Luca's bug 6, his screenshot of 2026-12-15): a
triangular prism's three top edges picked, Tangent Chain on, Radius Type Variable, Start 1, End
1: Fission 180 refused ("A Variable radius set rounds one edge... Put the other edges in a set
of their own"), Fusion builds it. Only real input: F, three clicks on the top edges, the Radius
Type drop-down, typing the End Radius, a click on the second picked edge (adds a radius point
there), typing its radius, OK, a timeline double-click (the step reopened), Esc.

  * Start 1, End 1 on the three edges: no refusal, the same solid as a constant 1 mm fillet of
    them (OpenCASCADE's own, worked out here);
  * End 3: the three edges are one loop from the first picked edge's start round to it: the
    radius 5/3 and 7/3 at the two corners it passes (one radius there: the round does not
    step), read off the part on the faces either side of each corner;
  * a click on the second edge adds a radius point at its middle (half way round the loop),
    its radius typed 3: 3 measured there;
  * OK: one step; double-clicked in the timeline it opens with Variable, the three picks and
    the point.

A round of radius R on a 90 degree edge has its material gone R down the side face: that is
read off the part (to 1e-3: OpenCASCADE's variable round is an approximated surface)."""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import fillet2_steps as f2
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}
R, H = 10.0, 20.0
CORNERS = [
    V(R * math.cos(math.radians(90 + 120 * k)), R * math.sin(math.radians(90 + 120 * k)), 0)
    for k in range(3)
]


def _top(k):
    a, b_ = CORNERS[k], CORNERS[(k + 1) % 3]
    return V((a.x + b_.x) / 2.0, (a.y + b_.y) / 2.0, H)


def triangle(sketch):
    import Part

    for k in range(3):
        a, b_ = CORNERS[k], CORNERS[(k + 1) % 3]
        sketch.addGeometry(Part.LineSegment(V(a.x, a.y, 0), V(b_.x, b_.y, 0)))
    App.ActiveDocument.recompute()


def panel():
    return b.blend_panel()


def depth_at(point, out):
    """How far down the side face whose outward normal is `out` the material is gone at
    `point` (on the top edge): the round's radius there."""
    shape = h.body().Shape
    lo, hi = 0.0, 8.0
    p = point - out * 1e-9
    for _ in range(50):
        mid = (lo + hi) / 2.0
        if shape.isInside(p + V(0, 0, -mid), 1e-9, True):
            hi = mid
        else:
            lo = mid
    return hi


def outward(a, b_):
    d = b_ - a
    out = V(d.y, -d.x, 0)
    out.normalize()
    if out.dot((a + b_) * 0.5) < 0:
        out = out * -1.0
    return out


def loop_corners(p):
    """The corners round the loop in the run's order (fillet_sets.Layout): [(a, b)] per edge."""
    from fission180 import fillet_sets

    layout = fillet_sets.Layout(p.info, p.refs)
    out = []
    for _name, edge, rev in layout.edges_of(0):
        a, b_ = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
        out.append((b_, a) if rev else (a, b_))
    return layout, out


# -- steps ---------------------------------------------------------------------------------------
def prism_made():
    v = h.solid_volume()
    area = 0.75 * math.sqrt(3.0) * R * R
    h.check("the triangular prism", b.close(v, area * H), v)


def start():
    Gui.Selection.clearSelection()
    h.fit()
    h.press("f")


def pick_1():
    h.click_edge(_top(0))


def pick_2():
    h.click_edge(_top(1))


def pick_3():
    h.click_edge(_top(2))


def picked():
    p = panel()
    if not h.check(
        "Fillet with the three top edges", p is not None and len(p.refs) == 3, p and p.refs
    ):
        return
    h.check("Tangent Chain on", p.chain.isChecked())
    s["base"] = p.info.shape
    s["edges"] = list(p.refs)
    b.choose(p.radius_type, "Variable")


def variable_one_one():
    p = panel()
    if p is None:
        return
    text = p.message.text()
    h.check("no refusal (it said: a Variable radius set rounds one edge)", text == "", text)
    h.check(
        "Start 1, End 1",
        p.options.get("start") == 1.0 and p.options.get("end") == 1.0,
        p.options,
    )
    h.check("the row says it", "3 picks · variable 1 → 1 mm" in f2.row_texts(p)[0], f2.row_texts(p))
    shape = s["base"]
    const = shape.makeFillet(1.0, [shape.getElement(n) for n in s["edges"]]).Volume
    v = h.solid_volume()
    h.check(
        "the same solid as a constant 1 mm fillet of the three edges", b.close(v, const), (v, const)
    )
    h.check("an arrow at the start and one at the end", len(p.arrows) == 2, len(p.arrows))
    h.check("Fission 180's step", f2.is_sets(p.target), p.target)
    h.shot("1-one-one")
    b.type_into(p.end_field.widget, "3")


def end_three():
    p = panel()
    if p is None:
        return
    h.check("End 3", p.options.get("end") == 3.0, p.options)
    h.check("no refusal", p.message.text() == "", p.message.text())
    layout, corners = loop_corners(p)
    h.check("one loop round the top", len(layout.runs) == 1 and layout.runs[0]["closed"])
    # the corners the loop passes: B (end of edge 1, start of edge 2), C (edge 2 / edge 3)
    for k, expect in ((0, 5.0 / 3.0), (1, 7.0 / 3.0)):
        a, b_ = corners[k]
        c, d = corners[k + 1]
        here = depth_at(b_, outward(a, b_))
        there = depth_at(c, outward(c, d))
        h.check(
            "corner %d: %.4f on one side, %.4f on the other: one radius (%.4f)"
            % (k + 2, here, there, expect),
            abs(here - expect) < 1e-3 and abs(there - expect) < 1e-3,
        )
    h.shot("2-one-to-three")
    a, b_ = corners[1]
    s["second"] = (a, b_)
    h.click_edge((a + b_) * 0.5)  # the second edge of the loop: a radius point there


def point_added():
    p = panel()
    if p is None:
        return
    points = p.options.get("points", [])
    h.check("a click on the second edge adds a radius point there", len(points) == 1, points)
    h.check("the three edges are still picked", len(p.refs) == 3, p.refs)
    if points:
        h.check("half way round the loop", abs(points[0][0] - 0.5) < 0.03, points)
        h.check("on the loop (run 1)", len(points[0]) == 2 or points[0][2] == 0, points)
    if p.point_rows:
        f2.type_point(p, 0, radius=3)


def point_three():
    p = panel()
    if p is None:
        return
    points = p.options.get("points", [])
    h.check("its radius typed: 3", points and abs(points[0][1] - 3.0) < 1e-9, points)
    a, b_ = s["second"]
    r = depth_at((a + b_) * 0.5, outward(a, b_))  # (the loop's middle: edge 2's)
    h.check("3 measured at the point", abs(r - 3.0) < 0.02, r)
    h.check("three arrows: start, point, end", len(p.arrows) == 3, len(p.arrows))
    s["v"] = h.solid_volume()
    h.task_button("OK")


def after_ok():
    h.check("OK finished the command", not Gui.Control.activeDialog())
    steps = f2.steps()
    h.check("one step", len(steps) == 1, steps)
    h.check("the part kept", b.close(h.solid_volume(), s["v"]), (h.solid_volume(), s["v"]))
    h.check("valid solid", h.body().Shape.isValid())
    h.check("no kernel errors", not f2.report_errors(), f2.report_errors())
    b.timeline_double_click("Fillet 1", click_first=True)


def reopened():
    p = panel()
    h.check("the step reopens in the dialog", p is not None and not p.created)
    if p is None:
        return
    h.check(
        "Variable, three picks, End 3 and the point",
        p.radius_type.currentText() == "Variable"
        and len(p.refs) == 3
        and abs(p.end_field.value() - 3.0) < 1e-9
        and len(p.point_rows) == 1,
        (p.radius_type.currentText(), p.refs, p.options),
    )
    h.check("no refusal", p.message.text() == "", p.message.text())
    h.press(QtCore.Qt.Key_Escape)


def end():
    h.check("Esc: unchanged", b.close(h.solid_volume(), s["v"]))
    h.check("dialog closed", not Gui.Control.activeDialog())
    h.check("no kernel errors", not f2.report_errors(), f2.report_errors())
    h.shot("3-end")


h.run(
    "fillet2_variable_multi",
    b.box_steps("VariableMulti", height=H, profile=triangle)
    + [
        prism_made,
        start,
        pick_1,
        pick_2,
        pick_3,
        picked,
        variable_one_one,
        end_three,
        point_added,
        point_three,
        after_ok,
        reopened,
        end,
    ],
    paced_by="state",
)
