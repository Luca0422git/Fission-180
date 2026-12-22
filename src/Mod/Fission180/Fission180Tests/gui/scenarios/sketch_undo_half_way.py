# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo in the middle of a shape (bug hunt 2026-12-21). A rectangle, the next tool's first
click on its corner, Ctrl+Z: the rectangle goes, and FreeCAD's tool still held the corner by
its number. The next clicks tied the new shape to itself: a rectangle of no size, two circles
at once, constraints with invalid numbers, a sketch that never solved again.

Now the tool starts afresh after an Undo or Redo (SketchSession.restart_tool), as Fission 180's
own tools and the Line tool do. For each of FreeCAD's drawing tools: the first Ctrl+Z takes back
the click of the shape just begun and leaves the rectangle whole (sketch_mode.take_back_click,
2026-12-22), the second takes the rectangle; the tool still runs, its next clicks draw one clean
shape and nothing else.

Spline: three points, Ctrl+Z takes them back; three others and Enter make one spline through
those three (it was lost, or made through the points that were gone); after an Undo of a
half-drawn one Redo leaves no loose points behind.
Fission 180's own tool: after the Undo the prompt asks for the first point again.
"""

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
CORNER = V(10, 20, 0)
CLICKS = [V(40, -10, 0), V(20, -30, 0), V(30, -40, 0), V(52, 5, 0)]

# menu entry, clicks, curves a clean shape has: {TypeId's end: how many}
TOOLS = [
    ("2-Point Rectangle", 2, {"LineSegment": 4}),
    ("Center Rectangle", 2, {"LineSegment": 4, "Point": 1}),
    ("Center Diameter Circle", 2, {"Circle": 1}),
    ("3-Point Circle", 3, {"Circle": 1}),
    ("3-Point Arc", 3, {"ArcOfCircle": 1}),
    ("Center Point Arc", 3, {"ArcOfCircle": 1}),
    ("Inscribed Polygon", 2, {"LineSegment": 6, "Circle": 1}),
    ("Circumscribed Polygon", 2, {"LineSegment": 7, "Circle": 2}),
    ("Ellipse", 3, {"Ellipse": 1, "LineSegment": 2}),
    ("Center Point Arc Slot", 4, {"ArcOfCircle": 4}),
]


def kinds():
    out = {}
    for g in st.sketch().Geometry:
        name = g.TypeId.replace("Part::Geom", "")
        out[name] = out.get(name, 0) + 1
    return out


def sound(where):
    """The sketch solves, and every constraint names curves that are there."""
    st.sketch_ok(where)
    sk = st.sketch()
    h.check("%s: no malformed constraint" % where, not sk.MalformedConstraints)
    count = len(sk.Geometry)
    bad = [c.Type for c in sk.Constraints if max(c.First, c.Second, c.Third) >= count]
    h.check("%s: every constraint is on curves that are there" % where, not bad, bad)


def clear():
    st.esc()
    st.esc()
    doc, sk = App.ActiveDocument, st.sketch()
    doc.openTransaction("Clear")
    sk.deleteAllGeometry()
    doc.commitTransaction()
    h.check("cleared", not sk.GeometryCount and not sk.ConstraintCount, sk.ConstraintCount)


def rectangle():
    si.menu_item("CREATE", "2-Point Rectangle")


def corner_a():
    st.click(V(-30, -10, 0))


def corner_b():
    st.click(CORNER)


def tool_steps(name, clicks, wanted):
    def start():
        h.check("%s: a rectangle to start on" % name, kinds() == {"LineSegment": 4}, kinds())
        si.menu_item("CREATE", name)

    def first():
        st.click(CORNER)

    def undo_click():
        st.undo()

    def click_undone():
        h.check(
            "%s: the first Undo takes the click, not the rectangle" % name,
            kinds() == {"LineSegment": 4},
            kinds(),
        )
        h.check("%s: the tool runs on after it" % name, st.session().tool_running())

    def undo():
        st.undo()

    def undone():
        h.check("%s: Undo takes the rectangle" % name, not st.sketch().GeometryCount, kinds())
        h.check("%s: the tool still runs" % name, st.session().tool_running())

    def click(i):
        def step():
            # (the fourth point is no ellipse's: straight beside the end of its first axis)
            st.click(V(30, -28, 0) if name == "Ellipse" and i == 2 else CLICKS[i])

        step.__name__ = "click_%d" % (i + 1)
        return step

    def drawn():
        h.check("%s: one shape, whole" % name, kinds() == wanted, kinds())
        sound(name)

    return (
        [rectangle, corner_a, corner_b, start, first, undo_click, click_undone]
        + [undo, undone]
        + [click(i) for i in range(clicks)]
        + [drawn, clear]
    )


# == the splines ================================================================================
def spline_steps(name):
    def start():
        si.menu_item("CREATE", name)

    def place(points):
        def step(p):
            def go():
                st.click(p)

            go.__name__ = "point"
            return go

        return [step(p) for p in points]

    def undo():
        st.undo()

    def undone():
        h.check("%s: Undo takes the points" % name, not st.sketch().GeometryCount, kinds())
        h.check("%s: nothing to Redo" % name, not App.ActiveDocument.RedoNames)
        h.check("%s: the tool still runs" % name, st.session().tool_running())

    def enter():
        st.enter()

    def made():
        curves = [g for g in st.sketch().Geometry if g.TypeId == "Part::GeomBSplineCurve"]
        h.check("%s: one spline" % name, len(curves) == 1, kinds())
        if curves:
            ends = curves[0].StartPoint, curves[0].EndPoint
            ok = st.vnear(ends[0], V(-20, -20, 0), 0.6) and st.vnear(ends[1], V(20, -20, 0), 0.6)
            h.check("%s: through the points clicked after the Undo" % name, ok, ends)
        sound(name)

    before = [V(-30, 5, 0), V(4, 15, 0), V(30, 5, 0)]
    after = [V(-20, -20, 0), V(4, -11, 0), V(20, -20, 0)]
    return [start] + place(before) + [undo, undone] + place(after) + [enter, made, clear]


# == Fission 180's own tool ================================================================
def own_open():
    si.menu_item("CREATE", "Midpoint Line")


def own_first():
    st.click(V(30, 30, 0))


def own_undo():
    h.check("the prompt asks for the end", "click the end" in st.tool().hint_text())
    st.undo()


def own_undone():
    tool = st.tool()
    h.check("Midpoint Line starts over", tool is not None and tool.step == 0, st.tool_title())
    h.check(
        "...and says so: the prompt asks for the middle again",
        tool is not None and "click the middle" in tool.hint_text(),
        tool and tool.hint_text(),
    )


def finish():
    st.esc()
    h.ribbon("Finish Sketch")


steps = st.start_steps("SketchUndoHalfWay")
for _name, _clicks, _wanted in TOOLS:
    steps += tool_steps(_name, _clicks, _wanted)
for _name in ("Fit Point Spline", "Control Point Spline"):
    steps += spline_steps(_name)
steps += [rectangle, corner_a, corner_b, own_open, own_first, own_undo, own_undone, finish]

h.run("sketch_undo_half_way", si.watched(steps), paced_by="state")
