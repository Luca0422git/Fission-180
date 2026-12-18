# SPDX-License-Identifier: LGPL-2.1-or-later
"""Trim on a fit point spline and an ellipse, with the mouse (the second sketch bug hunt,
2026-12-18). Trim refused every piece of both: "this piece cannot be removed without moving
10 other curve(s)" (the curve's own fit points, control circles and axes were counted as other
curves). Fixed, what was left lost those helpers (nothing to drag, nothing to dimension), an
ellipse's trim stopped at its own axis ends, and the dimensions of its axes went.

  A  A rectangle, then a Fit Point Spline across it from the CREATE menu (four clicks, Enter).
  B  T, then a click on the spline's end outside the rectangle: that piece goes; the spline
     now starts on the rectangle's left side; its fit points are still shown and its control
     circles still hidden; the sketch solves, nothing conflicting or redundant. One Ctrl+Z
     brings the whole spline back with its points.
  C  An Ellipse from the CREATE menu round the middle of the rectangle's right side, its two
     axes dimensioned; T and a click on its half inside the rectangle (away from its axes):
     the half outside is left, from side to side, with its two axes (no focus points) and
     their dimensions; as fully defined as before.
  D  Finish Sketch, save, close, open, edit the sketch again: the spline piece and the ellipse
     arc are there with their helpers; the sketch solves.
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import x_input as x

V = App.Vector
s = st.s
TL, BR = V(0, 10, 0), V(60, -20, 0)
FIT = (V(-12, -5, 0), V(15, 6, 0), V(40, -16, 0), V(72, -4, 0))
CENTRE = V(60, -5, 0)


def sk():
    return App.ActiveDocument.getObject(s["name"])


def px(point):
    return h.screen_point(st.g(point))


def click(point):
    x.click(px(point))
    h.settle()


def helpers():
    from fission180 import sketch_draw_helpers

    return sketch_draw_helpers


def of_kind(kind):
    """The sketch's curves of `kind` that are no helper of another curve."""
    own = {c.First for c in sk().Constraints if c.Type == "InternalAlignment"}
    return [
        i for i, g in enumerate(sk().Geometry) if g.TypeId == "Part::Geom" + kind and i not in own
    ]


def ends(geo):
    g = sk().Geometry[geo]
    return g.value(g.FirstParameter), g.value(g.LastParameter)


def on_curve(geo, frac):
    g = sk().Geometry[geo]
    return g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * frac)


def dof():
    sk().solve()
    return int(sk().DoF)


def sizes():
    return sorted(round(c.Value, 6) for c in sk().Constraints if c.Type == "Distance")


def stop_tool():
    st.esc()
    st.esc()
    Gui.Selection.clearSelection()


def spline_shown(tag, spline):
    roles = helpers().aligned_to(sk(), spline)
    knots = roles.get("BSplineKnotPoint", [])
    poles = roles.get("BSplineControlPoint", [])
    hidden = helpers().hidden(sk())
    h.check("%s the spline's fit points are shown" % tag, knots and not set(knots) & hidden, (knots, sorted(hidden)))
    h.check("%s its control circles are hidden" % tag, poles and set(poles) <= hidden, (poles, sorted(hidden)))


# -- A ------------------------------------------------------------------------------------
def setup():
    h.check("the X server takes test input (XTEST)", x.available())
    s["name"] = s["sk"].Name
    h.fit(iso=False)


def rect():
    si.menu_item("CREATE", "2-Point Rectangle")


def r1():
    click(TL)


def r2():
    click(BR)


def r_made():
    stop_tool()
    h.check("A the rectangle (4 lines)", len(of_kind("LineSegment")) == 4, len(of_kind("LineSegment")))


def spline():
    si.menu_item("CREATE", "Fit Point Spline")


def spline_points():
    for p in FIT:
        click(p)


def spline_enter():
    st.enter()


def spline_made():
    stop_tool()
    found = of_kind("BSplineCurve")
    h.check("A one spline", len(found) == 1, found)
    if not found:
        return
    s["spline"] = found[0]
    a, b = ends(found[0])
    h.check("A it starts left of the rectangle and ends right of it", a.x < -5 and b.x > 65, (a, b))
    spline_shown("A", found[0])
    st.sketch_ok("A")
    s["whole"] = (a, b)
    s["n_whole"] = len(sk().Geometry)


# -- B ------------------------------------------------------------------------------------
def trim_key():
    h.press("t")


def trim_runs():
    h.settle("Trim")
    tool = st.tool()
    h.check(
        "B T starts Trim",
        tool is not None and type(tool).__name__ == "Trim",
        type(tool).__name__ if tool is not None else None,
    )


def trim_spline_end():
    p = on_curve(s["spline"], 0.03)
    h.check("B the click is left of the rectangle", p.x < -1, p)
    click(p)


def spline_trimmed():
    h.settle("the trim")
    h.shot("B-spline-trimmed")
    found = of_kind("BSplineCurve")
    h.check("B one spline is left", len(found) == 1, found)
    if not found:
        return
    a, b = ends(found[0])
    h.check("B it now starts on the rectangle's left side", abs(a.x) < 1e-6, a)
    h.check("B ...and still ends where it did", (b - s["whole"][1]).Length < 1e-6, (b, s["whole"][1]))
    spline_shown("B", found[0])
    st.sketch_ok("B")


def b_undo():
    stop_tool()
    st.undo()


def b_undone():
    h.settle("the undo")
    found = of_kind("BSplineCurve")
    h.check("B one Ctrl+Z brings the whole spline back", len(found) == 1, found)
    if found:
        a, b = ends(found[0])
        h.check(
            "B ...from end to end",
            (a - s["whole"][0]).Length < 1e-6 and (b - s["whole"][1]).Length < 1e-6,
            (a, b),
        )
        spline_shown("B (undone)", found[0])
    h.check("B ...with all its points", len(sk().Geometry) == s["n_whole"], len(sk().Geometry))


def b_trim_again():
    h.press("t")
    h.settle("Trim")
    click(on_curve(of_kind("BSplineCurve")[0], 0.03))


def b_again():
    h.settle("the trim")
    stop_tool()
    found = of_kind("BSplineCurve")
    h.check("B trimmed again: it starts on the left side", found and abs(ends(found[0])[0].x) < 1e-6)


# -- C ------------------------------------------------------------------------------------
def ellipse():
    si.menu_item("CREATE", "Ellipse")


def e_centre():
    click(CENTRE)


def e_major():
    click(CENTRE + V(15, 0, 0))


def e_minor():
    click(CENTRE + V(0, 6, 0))


def e_made():
    stop_tool()
    found = of_kind("Ellipse")
    h.check("C one ellipse", len(found) == 1, found)
    if not found:
        return
    s["ellipse"] = found[0]
    roles = helpers().aligned_to(sk(), found[0])
    h.check(
        "C its two axes, no focus points",
        sorted(roles) == ["EllipseMajorDiameter", "EllipseMinorDiameter"],
        sorted(roles),
    )


def e_dimensions():
    """Its axes dimensioned, its centre placed (as Fusion's dimensions do)."""
    import Sketcher

    e = s["ellipse"]
    roles = helpers().aligned_to(sk(), e)
    doc = App.ActiveDocument
    doc.openTransaction("ellipse dimensions")
    sk().addConstraint(Sketcher.Constraint("Distance", roles["EllipseMajorDiameter"][0], 30.0))
    sk().addConstraint(Sketcher.Constraint("Distance", roles["EllipseMinorDiameter"][0], 12.0))
    sk().addConstraint(Sketcher.Constraint("DistanceX", -1, 1, e, 3, CENTRE.x))
    sk().addConstraint(Sketcher.Constraint("DistanceY", -1, 1, e, 3, CENTRE.y))
    doc.commitTransaction()
    doc.recompute()
    s["dof"] = dof()
    s["sizes"] = sizes()


def e_trim():
    h.press("t")
    h.settle("Trim")
    a = math.radians(135)
    g = sk().Geometry[s["ellipse"]]
    p = V(
        g.Center.x + g.MajorRadius * math.cos(a), g.Center.y + g.MinorRadius * math.sin(a), 0
    )
    click(p)


def e_trimmed():
    h.settle("the trim")
    h.shot("C-ellipse-trimmed")
    stop_tool()
    arcs = of_kind("ArcOfEllipse")
    h.check("C an ellipse arc is left", len(arcs) == 1 and not of_kind("Ellipse"), (arcs, of_kind("Ellipse")))
    if not arcs:
        return
    a, b = ends(arcs[0])
    g = sk().Geometry[arcs[0]]
    mid = g.value((g.FirstParameter + g.LastParameter) / 2)
    h.check(
        "C it is the half outside the rectangle, from side to side",
        abs(a.x - 60) < 1e-6 and abs(b.x - 60) < 1e-6 and mid.x > 70,
        (a, b, mid),
    )
    roles = helpers().aligned_to(sk(), arcs[0])
    h.check(
        "C it keeps its two axes, no focus points",
        sorted(roles) == ["EllipseMajorDiameter", "EllipseMinorDiameter"],
        sorted(roles),
    )
    h.check("C ...and their dimensions", sizes() == s["sizes"], (sizes(), s["sizes"]))
    h.check("C it is as fully defined as before", dof() == s["dof"], (dof(), s["dof"]))
    st.sketch_ok("C")
    s["final"] = (
        [g.TypeId for g in sk().Geometry],
        sorted(helpers().hidden(sk())),
        sizes(),
    )


# -- D ------------------------------------------------------------------------------------
def finish():
    h.ribbon("Finish Sketch")


def d_save():
    path = os.path.join(tempfile.mkdtemp(prefix="f180-trim-curves-"), "trim_curves.FCStd")
    s["path"] = path
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)


def d_open():
    App.openDocument(s["path"])


d_open.done = (
    lambda: App.ActiveDocument is not None and App.ActiveDocument.getObject(s["name"]) is not None
)
d_open.done_what = "the saved design is open"


def d_edit():
    Gui.ActiveDocument.setEdit(sk())


d_edit.done = lambda: h.in_sketch() is not None
d_edit.done_what = "the sketch is open again"


def d_check():
    s["sk"] = sk()  # (the reopened design's sketch)
    now = (
        [g.TypeId for g in sk().Geometry],
        sorted(helpers().hidden(sk())),
        sizes(),
    )
    h.check("D after save and open the curves, hidden helpers and dimensions are the same", now == s["final"], (now, s["final"]))
    spline_shown("D", of_kind("BSplineCurve")[0])
    st.sketch_ok("D")
    h.expect_no_errors("Trim on a spline and an ellipse")


h.run(
    "sketch_trim_curves",
    st.start_steps("TrimCurves")
    + [
        setup,
        rect,
        r1,
        r2,
        r_made,
        spline,
        spline_points,
        spline_enter,
        spline_made,
        trim_key,
        trim_runs,
        trim_spline_end,
        spline_trimmed,
        b_undo,
        b_undone,
        b_trim_again,
        b_again,
        ellipse,
        e_centre,
        e_major,
        e_minor,
        e_made,
        e_dimensions,
        e_trim,
        e_trimmed,
        finish,
        d_save,
        d_open,
        d_edit,
        d_check,
    ],
    paced_by="state",
)
