# SPDX-License-Identifier: LGPL-2.1-or-later
"""A rectangle drawn on an edge that is there already shares it, with real clicks (Luca's
sketch, 2026-12-15: lines 0 and 4 were one line twice, (50,0)-(100,0); Trim and the profiles
then tripped over the twin). sketch_used_up.absorb, after FreeCAD's rectangle
(sketch_infer._absorb_twins) and Fission 180's 3-Point Rectangle (DrawTool.absorbs_twins).

An outline 100 x 20, corners (0, 0) and (100, 20), each side level / upright.

A  CREATE > 2-Point Rectangle (FreeCAD's): click (40, 20) on the top edge, then (60, 30):
   three new lines, not four (the top edge is the rectangle's bottom), its corners (40, 20)
   and (60, 20) on the edge, no two lines on one place, the sketch solves with no redundant
   constraint. Ctrl+Z takes the whole rectangle back in one step; Ctrl+Y brings it again
   (three lines).
B  CREATE > 3-Point Rectangle (Fission 180's): click (70, 20) and (90, 20) on the top edge,
   then (90, 28): three new lines, the same checks.
"""

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
LINE = "Part::GeomLineSegment"


def outline():
    import Part
    import Sketcher

    sk = st.sketch()
    p = [V(0, 0, 0), V(100, 0, 0), V(100, 20, 0), V(0, 20, 0)]
    App.ActiveDocument.openTransaction("outline")
    geos = [sk.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4])) for i in range(4)]
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint("Coincident", geos[i], 2, geos[(i + 1) % 4], 1))
    for i, kind in enumerate(("Horizontal", "Vertical", "Horizontal", "Vertical")):
        sk.addConstraint(Sketcher.Constraint(kind, geos[i]))
    App.ActiveDocument.commitTransaction()
    App.ActiveDocument.recompute()
    sk.solve()
    h.fit(iso=False)


def overlaps():
    """[(i, j)] of lines lying on one another."""
    geos = st.sketch().Geometry
    out = []
    for i in range(len(geos)):
        for j in range(i + 1, len(geos)):
            a, b = geos[i], geos[j]
            if a.TypeId != LINE or b.TypeId != LINE:
                continue
            d = a.EndPoint - a.StartPoint
            u = d * (1.0 / d.Length)

            def off(p):
                w = p - a.StartPoint
                return abs(u.x * w.y - u.y * w.x)

            if off(b.StartPoint) > 1e-6 or off(b.EndPoint) > 1e-6:
                continue
            t = sorted(((b.StartPoint - a.StartPoint).dot(u), (b.EndPoint - a.StartPoint).dot(u)))
            if min(d.Length, t[1]) - max(0.0, t[0]) > 1e-6:
                out.append((i, j))
    return out


def on_top_edge(point):
    """The new corner nearest `point` (a click on the edge lands at the pointer's x: within
    half a millimetre of it) lies exactly on the top edge and is tied onto it."""
    sk = st.sketch()
    corners = [
        (geo, pos)
        for geo in range(s["count"], len(sk.Geometry))
        for pos in (1, 2)
        if sk.Geometry[geo].TypeId == LINE
    ]

    def at(key):
        g = sk.Geometry[key[0]]
        return g.StartPoint if key[1] == 1 else g.EndPoint

    near = [k for k in corners if (at(k) - point).Length < 0.5]
    if not near or any(abs(at(k).y - 20.0) > 1e-9 for k in near):
        return False
    for c in sk.Constraints:
        if c.Type == "PointOnObject" and c.Second == 2 and (c.First, c.FirstPos) in near:
            return True
        if c.Type == "Coincident" and {(c.First, c.FirstPos), (c.Second, c.SecondPos)} & set(near):
            other = [k for k in ((c.First, c.FirstPos), (c.Second, c.SecondPos)) if k not in near]
            if other and other[0][0] == 2:
                return True
    return False


def checked(where):
    new = list(range(s["count"], len(st.sketch().Geometry)))
    lines = [i for i in new if st.sketch().Geometry[i].TypeId == LINE]
    h.check("%s: three new lines, not four" % where, len(lines) == 3 and len(new) == 3, new)
    h.check("%s: no two lines on one place" % where, not overlaps(), overlaps())
    st.sketch_ok(where)


# == A: FreeCAD's 2-Point Rectangle ============================================================
def a_open():
    s["count"] = len(st.sketch().Geometry)
    si.menu_item("CREATE", "2-Point Rectangle")


def a_first():
    st.click(V(40, 20, 0), towards=V(0.3, -1.0, 0))


def a_second():
    st.click(V(60, 30, 0), towards=V(1.0, 1.0, 0))


def a_check():
    checked("A")
    h.check("A its corner (40, 20) sits on the edge", on_top_edge(V(40, 20, 0)))
    h.check("A its corner (60, 20) sits on the edge", on_top_edge(V(60, 20, 0)))
    h.shot("A-rectangle-on-edge")
    st.esc()


def a_undo():
    s["after"] = len(st.sketch().Geometry)
    st.undo()


def a_undone():
    h.check(
        "A one Ctrl+Z takes the whole rectangle back",
        len(st.sketch().Geometry) == s["count"],
        len(st.sketch().Geometry) - s["count"],
    )
    st.redo()


def a_redone():
    h.check(
        "A Ctrl+Y brings it again (three lines)",
        len(st.sketch().Geometry) == s["after"],
        len(st.sketch().Geometry) - s["count"],
    )
    h.check("A ...still no twin", not overlaps(), overlaps())


# == B: Fission 180's 3-Point Rectangle =========================================================
def b_open():
    s["count"] = len(st.sketch().Geometry)
    si.menu_item("CREATE", "3-Point Rectangle")


def b_clicks():
    h.check("B Fission 180's 3-Point Rectangle runs", st.tool_title() == "3-Point Rectangle")
    st.click(V(70, 20, 0), towards=V(0.3, -1.0, 0))
    st.click(V(90, 20, 0), towards=V(0.3, -1.0, 0))
    st.click(V(90, 28, 0), towards=V(1.0, 1.0, 0))


def b_check():
    checked("B")
    st.esc()


h.run(
    "sketch_rectangle_on_edge",
    st.start_steps("RectangleOnEdge")
    + [
        outline,
        a_open,
        a_first,
        a_second,
        a_check,
        a_undo,
        a_undone,
        a_redone,
        b_open,
        b_clicks,
        b_check,
    ],
    paced_by="state",
)
