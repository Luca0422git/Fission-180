# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is drawn is what was clicked (bug hunt 2026-12-21).

A  A circle's second click on the side of a rectangle that is not beside its centre: FreeCAD
   made the circle tangent to that side whatever was clicked, so the centre jumped 18 mm away,
   or the rectangle got half as high again. Now the centre stays, the circle goes through the
   click and the rectangle keeps its size.
B  ...on the side the centre faces: tangent, as before, and the centre stays exactly there.
C  ...on another circle, not tangent: both keep their size.
Then with Fusion's Snap as a new user has it (every free point on a grid crossing, 10 mm):
D  A circle over four squares is 80 across (it was 79.8).
   2-Point Circle from -20 to 20 on the X axis: 40 across (Fission 180's own tools left the grid
   out on an axis: 40.09).
E  Center Rectangle and Inscribed Polygon: the centre and the corner both sit on their
   crossings (moving the corner there took the centre 0.05 mm along).
F  A rectangle whose corners one line of the grid would catch gets one square of the grid as its
   width (it was 0.1 mm wide: nobody sees that, and it is in the profiles). One with its size
   typed, 20 by 0.1, is made. (Before the Snap is on: one clicked a pixel wide is refused in
   words, nothing is added.)
G  Text open and Line picked: Line has the clicks (they drew the text's frame).
"""

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import text_input as ti

V = App.Vector
LINE, CIRCLE = "Part::GeomLineSegment", "Part::GeomCircle"


def menu(name):
    def step():
        si.menu_item("CREATE", name)

    step.__name__ = "menu"
    return step


def click(x, y):
    def step():
        st.click(V(x, y, 0))

    step.__name__ = "click"
    return step


def hover(x, y):
    def step():
        st.hover(V(x, y, 0))

    step.__name__ = "hover"
    return step


def keys(text):
    def step():
        st.keys(text)

    step.__name__ = "keys"
    return step


def clear():
    st.esc()
    st.esc()
    sk = st.sketch()
    App.ActiveDocument.openTransaction("Clear")
    sk.deleteAllGeometry()
    App.ActiveDocument.commitTransaction()


def of(kind):
    return [g for g in st.sketch().Geometry if g.TypeId == kind]


def extent():
    pts = [p for g in of(LINE) for p in (g.StartPoint, g.EndPoint)]
    if not pts:
        return None
    xs, ys = [p.x for p in pts], [p.y for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def size_kept(what):
    got = extent()
    ok = got is not None and all(abs(a - b) < 1e-5 for a, b in zip(got, (0, 0, 40, 20)))
    h.check("%s: the rectangle keeps its size" % what, ok, got)


def circle_at(what, centre, radius, tol, tangent, rectangle=True):
    def step():
        g = of(CIRCLE)[-1]
        h.check("%s: the centre is where it was clicked" % what, st.vnear(g.Center, centre, 1e-5),
                g.Center)
        h.check("%s: %g mm radius" % (what, radius), abs(g.Radius - radius) < tol, g.Radius)
        has = "Tangent" in si.constraint_types(st.sketch())
        h.check("%s: tangent %s" % (what, "too" if tangent else "is not claimed"), has == tangent)
        if rectangle:
            size_kept(what)
        st.sketch_ok(what)

    step.__name__ = "circle_at"
    return step


def first_circle_kept():
    h.check("C: the first circle keeps its size", abs(of(CIRCLE)[0].Radius - 20) < 1e-5,
            of(CIRCLE)[0].Radius)


def new_users_snap():
    from fission180 import sketch_infer

    App.ParamGet(sketch_infer.PARAMS).SetBool("GridSnapFull", True)


def grid_circle():
    g = of(CIRCLE)[0]
    h.check("D: 80 across", abs(g.Radius - 40) < 1e-6, 2 * g.Radius)
    h.check("D: the centre on its crossing", st.vnear(g.Center, V(-30, 10, 0), 1e-6), g.Center)


def axis_circle():
    g = of(CIRCLE)[0]
    h.check("D: on the axis, 40 across", abs(g.Radius - 20) < 1e-6, 2 * g.Radius)
    h.check("D: round the origin", st.vnear(g.Center, V(0, 0, 0), 1e-6), g.Center)


def grid_rectangle():
    got = extent()
    ok = got is not None and all(abs(a - b) < 1e-5 for a, b in zip(got, (-70, 0, 10, 20)))
    h.check("E: 80 by 20 round its centre", ok, got)


def grid_polygon():
    g = of(CIRCLE)[0]
    h.check("E: the polygon's centre on its crossing", st.vnear(g.Center, V(-30, 10, 0), 1e-5),
            g.Center)
    corner = min((l.StartPoint - V(10, 10, 0)).Length for l in of(LINE))
    h.check("E: its corner on the other", corner < 1e-5, corner)
    st.sketch_ok("E")


def sliver():
    sk = st.sketch()
    h.check("F: nothing was added", not sk.GeometryCount, sk.GeometryCount)
    h.check("F: it says why", "no height or no width" in si.tooltip(), si.tooltip())
    h.check("F: the tool goes on", st.session().tool_running())


def one_square():
    got = extent()
    ok = got is not None and all(abs(a - b) < 1e-5 for a, b in zip(got, (-30, 10, -20, 40)))
    h.check("F: one square of the grid wide", ok, got)


def typed_thin():
    got = extent()
    ok = got is not None and abs(got[2] - got[0] - 20) < 1e-5 and abs(got[3] - got[1] - 0.1) < 1e-5
    h.check("F: 20 by 0.1 typed is made", ok, got)


def line_drawn():
    h.check("G: the Text panel is gone", ti.dialog() is None)
    h.check("G: the line is there", len(of(LINE)) == 1, st.sketch().GeometryCount)
    h.check("G: no text", not ti.texts(st.sketch()))


def finish():
    st.esc()
    h.ribbon("Finish Sketch")


RECTANGLE = [menu("2-Point Rectangle"), click(0, 0), click(40, 20)]
CIRCLE_TOOL = menu("Center Diameter Circle")

h.run(
    "sketch_as_clicked",
    si.watched(
        st.start_steps("SketchAsClicked")
        + RECTANGLE
        + [CIRCLE_TOOL, click(-30, 10), click(13, 0)]
        + [circle_at("A", V(-30, 10, 0), 44.15, 0.6, False), clear]
        + RECTANGLE
        + [CIRCLE_TOOL, click(-30, 10), click(13, 20)]
        + [circle_at("A, the far side", V(-30, 10, 0), 44.15, 0.6, False), clear]
        + RECTANGLE
        + [CIRCLE_TOOL, click(-30, 10), click(0, 6)]
        + [circle_at("B", V(-30, 10, 0), 30, 1e-5, True), clear]
        + [CIRCLE_TOOL, click(0, 0), click(20, 0), click(-40, 10), click(14.14, 14.14)]
        + [circle_at("C", V(-40, 10, 0), 54.3, 0.6, False, rectangle=False)]
        + [first_circle_kept, clear]
        + [menu("2-Point Rectangle"), click(-26, 14), click(-25.75, 36), sliver, clear]
        + [new_users_snap]
        + [CIRCLE_TOOL, click(-30, 10), click(12, 14), grid_circle, clear]
        + [menu("2-Point Circle"), click(-20, 0), click(20, 0), axis_circle, clear]
        + [menu("Center Rectangle"), click(-30, 10), click(12, 24), grid_rectangle, clear]
        + [menu("Inscribed Polygon"), click(-30, 10), click(12, 14), grid_polygon, clear]
        + [menu("2-Point Rectangle"), click(-30, 10), click(-28, 40), one_square]
        + [clear, menu("2-Point Rectangle"), click(-30, 10), hover(0, 30), keys("20\t0.1\n"), typed_thin, clear]
        + [menu("Text"), menu("Line"), click(0, -20), click(20, -20), line_drawn, finish]
    ),
    paced_by="state",
)
