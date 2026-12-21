# SPDX-License-Identifier: LGPL-2.1-or-later
"""Clicks on the same spot, and an arc slot too wide for its arc (bug hunt 2026-12-21).

A  Fit Point Spline: a double-click on every point, then Enter: a spline through the three
   points (FreeCAD cannot make a curve through a point twice in a row: the whole spline went,
   and after a double-click on the FIRST point every further click failed).
B  Fit Point Spline: the same spot twice, Enter: nothing is made, nothing left behind.
C  Control Point Spline: a double-click on the first point makes no spline of no length.
D  Center Point Arc Slot with the width clicked on the arc's centre, then typed (100 on a
   radius of 20): refused in words, nothing added, the tool goes on, and the sketch still
   solves (the inner arc of no size was left out and its constraints broke the sketch for
   good). Then a width that fits: a slot.
F  Fit Point Spline clicked onto an arc's start, its end and a free spot: a spline through the
   three (the second and later points caught by a sketch point were deleted again: the spline
   could not be made, or left the sketch with constraints on the wrong curves).
G  Ellipse with the third click straight beside the end of its first axis: no ellipse goes
   through there; refused in words (it came out 1.5 million km long).
H  A double-click by a hand not quite still, off the grid, with FreeCAD's Circle, Line and
   polygon and Fission 180's Midpoint Line, 2-Point Circle and slot: one click, nothing drawn
   yet (each made a shape of 0.3 mm that nobody sees); the next click draws the shape.
E  Edge Polygon drawn twice on the same spot: one polygon, no second construction circle.
"""

import FreeCAD as App
import Part
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
BSPLINE = "Part::GeomBSplineCurve"
ARC = "Part::GeomArcOfCircle"


def curves(kind):
    return [g for g in st.sketch().Geometry if g.TypeId == kind]


def double(point):
    """A double-click by a hand that is not quite still: the second press one pixel on."""

    def step():
        st.hover(point)
        first = h.screen_point(st.g(point))
        second = first + QtCore.QPoint(1, 0)
        gl = h.gl_widget()
        left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
        for kind, at, button, held in (
            (QtCore.QEvent.MouseButtonPress, first, left, left),
            (QtCore.QEvent.MouseButtonRelease, first, left, none),
            (QtCore.QEvent.MouseMove, second, none, none),
            (QtCore.QEvent.MouseButtonDblClick, second, left, left),
            (QtCore.QEvent.MouseButtonRelease, second, left, none),
        ):
            event = QtGui.QMouseEvent(
                kind,
                QtCore.QPointF(at),
                QtCore.QPointF(gl.mapToGlobal(at)),
                button,
                held,
                QtCore.Qt.NoModifier,
            )
            QtWidgets.QApplication.sendEvent(gl, event)
            QtWidgets.QApplication.processEvents()

    step.__name__ = "double_click"
    return step


def click(point):
    def step():
        st.click(point)

    step.__name__ = "click"
    return step


def menu(name):
    def step():
        si.menu_item("CREATE", name)

    step.__name__ = "menu"
    return step


def keys(text):
    def step():
        st.keys(text)

    step.__name__ = "keys"
    return step


def too_wide(step):
    """FreeCAD notes the broken slot in its (quiet) notification list before it is taken back."""
    step.notes_ok = ("malformed",)
    return step


def clear():
    st.esc()
    st.esc()
    sk = st.sketch()
    App.ActiveDocument.openTransaction("Clear")
    sk.deleteAllGeometry()
    App.ActiveDocument.commitTransaction()


def fit_made():
    got = curves(BSPLINE)
    h.check("A: the spline is there", len(got) == 1, len(got))
    if got:
        ends = got[0].StartPoint, got[0].EndPoint
        ok = st.vnear(ends[0], V(5, 5, 0), 0.6) and st.vnear(ends[1], V(50, 5, 0), 0.6)
        h.check("A: from the first point to the last", ok, ends)
        near = got[0].toShape().distToShape(Part.Vertex(V(30, 20, 0)))
        h.check("A: through the middle one", near[0] < 0.6, near[0])
    st.sketch_ok("A")


def nothing(letter):
    def step():
        sk = st.sketch()
        h.check("%s: nothing is left" % letter, not sk.GeometryCount, sk.GeometryCount)
        st.sketch_ok(letter)

    step.__name__ = "nothing"
    return step


def control_made():
    got = curves(BSPLINE)
    h.check("C: one spline", len(got) == 1, len(got))
    if got:
        h.check("C: with the three points clicked", got[0].NbPoles == 3, got[0].NbPoles)
    st.sketch_ok("C")


def refused(how):
    def step():
        sk = st.sketch()
        h.check("D: %s: nothing was added" % how, not sk.GeometryCount, sk.GeometryCount)
        h.check("D: %s: nor a constraint" % how, not sk.ConstraintCount, sk.ConstraintCount)
        h.check("D: %s: it says why" % how, "too wide" in si.tooltip(), si.tooltip())
        h.check("D: %s: nothing to Redo" % how, not App.ActiveDocument.RedoNames)
        h.check("D: %s: the tool goes on" % how, st.session().tool_running())
        st.sketch_ok("D: " + how)

    step.__name__ = "refused"
    return step


def slot_made():
    h.check("D: a width that fits makes the slot", len(curves(ARC)) == 4, len(curves(ARC)))
    st.sketch_ok("D")


def on_arc():
    """The arc's start or end, where the pointer catches it."""
    return [g for g in st.sketch().Geometry if g.TypeId == ARC][0]


def on_arc_start():
    st.click(on_arc().StartPoint + V(0.7, 0.4, 0))


def on_arc_end():
    st.click(on_arc().EndPoint + V(0.7, 0.4, 0))


def arc_spline():
    got = curves(BSPLINE)
    h.check("F: the spline is there", len(got) == 1, len(got))
    arcs = curves(ARC)
    if got and arcs:
        shape = got[0].toShape()
        for name, point in (("start", arcs[0].StartPoint), ("end", arcs[0].EndPoint)):
            far = shape.distToShape(Part.Vertex(point))[0]
            h.check("F: through the arc's %s" % name, far < 1e-5, far)
    points = [g for g in st.sketch().Geometry if g.TypeId == "Part::GeomPoint"]
    h.check("F: with its three points", len(points) == 3, len(points))
    h.check("F: no malformed constraint", not st.sketch().MalformedConstraints)
    st.sketch_ok("F")


def no_ellipse():
    h.check("G: nothing was added", not st.sketch().GeometryCount, st.sketch().GeometryCount)
    h.check("G: it says why", "no ellipse goes through" in si.tooltip(), si.tooltip())
    h.check("G: the tool goes on", st.session().tool_running())


def ellipse():
    got = curves("Part::GeomEllipse")
    h.check("G: then a good one", len(got) == 1, len(got))
    if got:
        h.check("G: 20 by 10", abs(got[0].MajorRadius - 20) < 0.6, got[0].MajorRadius)


def one_click(name):
    def step():
        sk = st.sketch()
        h.check("H: %s: a double-click draws nothing" % name, not sk.GeometryCount,
                [g.TypeId for g in sk.Geometry])
        h.check("H: %s: the tool goes on" % name, st.session().tool_running())

    step.__name__ = "one_click"
    return step


def big(name):
    def step():
        sk = st.sketch()
        sizes = [g.length() for g in sk.Geometry if hasattr(g, "length")]
        h.check("H: %s: the next click draws it" % name, sizes and max(sizes) > 20, sizes)
        st.sketch_ok("H: " + name)

    step.__name__ = "big"
    return step


def polygon_once():
    sk = st.sketch()
    circles = curves("Part::GeomCircle")
    h.check("E: a polygon", sk.GeometryCount == 7 and len(circles) == 1, sk.GeometryCount)


def polygon_twice():
    sk = st.sketch()
    circles = curves("Part::GeomCircle")
    h.check(
        "E: drawn again on the same spot it adds nothing",
        sk.GeometryCount == 7 and len(circles) == 1,
        (sk.GeometryCount, len(circles)),
    )
    st.sketch_ok("E")


def finish():
    st.esc()
    h.ribbon("Finish Sketch")


SHAKY = []
for _name in (
    "Center Diameter Circle",
    "Line",
    "Inscribed Polygon",
    "Midpoint Line",
    "2-Point Circle",
):
    SHAKY += [menu(_name), double(V(-26, 14, 0)), one_click(_name), click(V(15, 24, 0))]
    SHAKY += [big(_name), clear]
ARMS = [click(V(0, 0, 0)), click(V(20, 0, 0)), click(V(0, 20, 0))]
EDGE = [click(V(-20, -30, 0)), click(V(0, -30, 0)), click(V(-10, -15, 0))]

h.run(
    "sketch_same_spot",
    si.watched(
        st.start_steps("SketchSameSpot")
        + [
            menu("Fit Point Spline"),
            double(V(5, 5, 0)),
            double(V(30, 20, 0)),
            double(V(50, 5, 0)),
            keys("\n"),
            fit_made,
            clear,
            menu("Fit Point Spline"),
            click(V(5, 5, 0)),
            click(V(5, 5, 0)),
            keys("\n"),
            nothing("B"),
            clear,
            menu("Control Point Spline"),
            double(V(5, 5, 0)),
            click(V(30, 20, 0)),
            click(V(50, 5, 0)),
            keys("\n"),
            control_made,
            clear,
            menu("Center Point Arc Slot"),
        ]
        + ARMS
        + [too_wide(click(V(0, 0, 0))), refused("the width clicked on the centre")]
        + ARMS
        + [too_wide(keys("100\n")), refused("100 typed")]
        + ARMS
        + [keys("6\n"), slot_made, clear]
        + [menu("3-Point Arc"), click(V(-30, 10, 0)), click(V(10, 21, 0)), click(V(-10, -6, 0))]
        + [menu("Fit Point Spline"), on_arc_start, on_arc_end, click(V(24, 43, 0)), keys("\n")]
        + [arc_spline, clear, menu("Ellipse")]
        + [click(V(30, -10, 0)), click(V(50, -20, 0)), click(V(40, -40, 0)), no_ellipse]
        + [click(V(30, -10, 0)), click(V(50, -10, 0)), click(V(30, 0, 0)), ellipse, clear]
        + SHAKY
        + [menu("Edge Polygon")]
        + EDGE
        + [polygon_once]
        + EDGE
        + [polygon_twice, finish]
    ),
    paced_by="state",
)
