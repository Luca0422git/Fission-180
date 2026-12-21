# SPDX-License-Identifier: LGPL-2.1-or-later
"""Units, commas and nonsense typed into the value boxes while drawing (bug hunt 2026-12-21).

FreeCAD's own tools (Line, Rectangle, Circle): their number boxes keep the design's unit behind
what is typed and leave out what they do not understand, without a word. "2 in" made 2 mm,
"20 mm" 20 in in a design in inches, "20,5" 205 mm. A letter or a comma after a number now goes
to Fission 180's text box, which reads what every other value box reads.
A  Line: `2 in` 50.8 mm; `20,5` 20.5 mm; `1/2 in` 12.7 mm.
   Line `0` and Circle `-5`: nothing is drawn, and it says why (it said nothing).
B  Circle: `2 in` and a click in the view instead of Enter: 50.8 mm across.
C  Circle: a name typed with the hand moving the mouse a little: `Wid=12` is 12 across and makes
   Wid (every move of the mouse threw the letters away: the circle came out 2 across).
D  Line: `1e999` is refused in words, nothing is drawn; `20` typed after it draws 20.
E  A design in inches: Rectangle `20 mm` Tab `30 mm` Enter: 20 x 30 mm.

Fission 180's own boxes:
F  Edge Polygon: 1e999 sides refused with the tool and its edge kept (the tool ended), then 5
   typed: a pentagon (5 was added behind the refused text); `2*4`: an octagon.
G  Midpoint Line: 1e300, 10/0 refused in words with the click kept (the shape was dropped
   without a word); the text rubbed out, 45 as the angle with the pointer behind: 45 degrees (it was drawn to the
   pointer, at the pointer's angle).
H  Conic: -nan as rho refused; `1/2` taken.
"""

import math

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
LINE, CIRCLE = "Part::GeomLineSegment", "Part::GeomCircle"
FROM, TO = V(-20, 5, 0), V(10, 14, 0)


def menu(name):
    def step():
        s["count"] = len(st.sketch().Geometry)
        si.menu_item("CREATE", name)

    step.__name__ = "menu"
    return step


def click(point):
    def step():
        st.click(point)

    step.__name__ = "click"
    return step


def hover(point):
    def step():
        st.hover(point)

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
    st.esc()
    sk = st.sketch()
    App.ActiveDocument.openTransaction("Clear")
    sk.deleteAllGeometry()
    App.ActiveDocument.commitTransaction()


def only(kind):
    got = [g for g in st.sketch().Geometry if g.TypeId == kind]
    return got[0] if got else None


def line_is(what, length):
    def step():
        g = only(LINE)
        h.check("%s: a line" % what, g is not None)
        if g is not None:
            h.check("%s: %g mm long" % (what, length), st.near(g.length(), length, 1e-5), g.length())
        st.sketch_ok(what)

    step.__name__ = "line_is"
    return step


def circle_is(what, across):
    def step():
        g = only(CIRCLE)
        h.check("%s: a circle" % what, g is not None)
        if g is not None:
            h.check("%s: %g across" % (what, across), st.near(2 * g.Radius, across, 1e-5), g.Radius)
        st.sketch_ok(what)

    step.__name__ = "circle_is"
    return step


def line(what, text, length):
    return [menu("Line"), click(FROM), hover(TO), keys(text), line_is(what, length), clear]


def d_refused():
    h.check("D: nothing is drawn", not st.sketch().GeometryCount, st.sketch().GeometryCount)
    h.check("D: it says why", "too big" in si.tooltip(), si.tooltip())


def no_size():
    h.check("A: 0 or less draws nothing", not st.sketch().GeometryCount)
    h.check("A: ...and it says why", "more than 0" in si.tooltip(), si.tooltip())


def c_parameter():
    from fission180 import parameters

    got = {r["name"]: r["value"] for r in parameters.user_rows(App.ActiveDocument)}
    h.check("C: the parameter Wid is 12", st.near(got.get("Wid", 0), 12.0), got)


def inches():
    App.ActiveDocument.UnitSystem = "Imperial decimal (in, lb)"


def e_drawn():
    pts = [g.StartPoint for g in st.sketch().Geometry if g.TypeId == LINE]
    h.check("E: a rectangle", len(pts) == 4, len(pts))
    if pts:
        w = max(p.x for p in pts) - min(p.x for p in pts)
        d = max(p.y for p in pts) - min(p.y for p in pts)
        h.check("E: 20 x 30 mm", st.near(w, 20, 1e-5) and st.near(d, 30, 1e-5), (w, d))


def kept(what, word, step_no):
    def step():
        tool = st.tool()
        h.check("%s: the tool keeps its clicks" % what, tool is not None and tool.step == step_no)
        if tool is not None:
            h.check("%s: it says why" % what, word in tool.hint_text(), tool.hint_text())

    step.__name__ = "kept"
    return step


def sides(n):
    def step():
        got = [g for g in st.sketch().Geometry if g.TypeId == LINE]
        h.check("F: %d sides" % n, len(got) == n, len(got))
        st.sketch_ok("F")

    step.__name__ = "sides"
    return step


def g_angle():
    g = only(LINE)
    h.check("G: a line", g is not None)
    if g is not None:
        d = g.EndPoint - g.StartPoint
        angle = math.degrees(math.atan2(d.y, d.x)) % 180.0
        h.check("G: at 45 degrees", st.near(angle, 45.0, 1e-5), angle)
        h.check("G: its angle dimension too", "Angle" in si.constraint_types(st.sketch()))


def h_conic():
    from fission180 import sketch_build

    sk = st.sketch()
    found = [i for i in range(len(sk.Geometry)) if sketch_build.is_conic(sk, i)]
    h.check("H: a conic", len(found) == 1, found)
    if found:
        rho = sketch_build.conic_rho(sk, found[0])
        h.check("H: rho 1/2", st.near(rho, 0.5, 1e-6), rho)


def rub_out():
    """Everything typed taken out again: the box shows the pointer's value, nothing is refused
    (an empty box said "Type a value." to every click)."""
    for _ in range(4):
        si.key(QtCore.Qt.Key_Backspace)


def finish():
    h.ribbon("Finish Sketch")


POLYGON = [menu("Edge Polygon"), click(V(0, 0, 0)), click(V(20, 0, 0)), hover(V(10, 10, 0))]

h.run(
    "sketch_value_units",
    si.watched(
        st.start_steps("SketchValueUnits")
        + line("A: 2 in", "2 in\n", 50.8)
        + line("A: 20,5", "20,5\n", 20.5)
        + line("A: 1/2 in", "1/2 in\n", 12.7)
        + [menu("Line"), click(FROM), hover(TO), keys("0\n"), no_size, clear]
        + [menu("Center Diameter Circle"), click(FROM), hover(TO), keys("-5\n"), no_size, clear]
        + [
            menu("Center Diameter Circle"),
            click(FROM),
            hover(TO),
            keys("2 in"),
            click(V(30, 14, 0)),
            circle_is("B: 2 in, then a click", 50.8),
            clear,
            menu("Center Diameter Circle"),
            click(FROM),
            hover(TO),
            keys("Wi"),
            hover(V(12, 15, 0)),
            keys("d=1"),
            hover(V(13, 14, 0)),
            keys("2\n"),
            circle_is("C: Wid=12", 12.0),
            c_parameter,
            clear,
            menu("Line"),
            click(FROM),
            hover(TO),
            keys("1e999\n"),
            d_refused,
            keys("20\n"),
            line_is("D: then 20", 20.0),
            clear,
            inches,
            menu("2-Point Rectangle"),
            click(FROM),
            hover(TO),
            keys("20 mm\t30 mm\n"),
            e_drawn,
            clear,
        ]
        + POLYGON
        + [keys("1e999\n"), kept("F: 1e999 sides", "at most 64", 2), keys("5\n"), sides(5), clear]
        + POLYGON
        + [
            keys("2*4\n"),
            sides(8),
            clear,
            menu("Midpoint Line"),
            click(V(0, 5, 0)),
            hover(V(-20, -5, 0)),
            keys("1e300\n"),
            kept("G: 1e300", "too big a length", 1),
            keys("10/0\n"),
            kept("G: 10/0", "division by 0", 1),
            rub_out,
            keys("\t45\n"),
            g_angle,
            clear,
            menu("Conic Curve"),
            click(V(-20, 0, 0)),
            click(V(20, 0, 0)),
            click(V(0, 30, 0)),
            hover(V(0, 12, 0)),
            keys("-nan\n"),
            kept("H: -nan", "Not a number", 3),
            keys("1/2\n"),
            h_conic,
            clear,
            finish,
        ]
    ),
    paced_by="state",
)
