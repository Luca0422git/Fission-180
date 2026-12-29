# SPDX-License-Identifier: LGPL-2.1-or-later
"""The start points of a loft's closed profiles, dragged with the mouse (solid and surface Loft).

Two 20 x 20 squares, one 40 above the other (made by the design's steps); everything else is
real input. CREATE > Loft, click inside both squares: a straight block of 16000 mm3 and a ball
on each square. Drag the upper ball to the next corner: each corner of the lower square now lofts
to the next corner of the upper one, a block twisted by a quarter turn. At share t of the height
its section is the square turned and shrunk to 400 ((1 - t)^2 + t^2): 40 x 400 x 2/3 =
10666.67 mm3. Reset Start Points: the block again. Drag once more, OK. Undo takes the loft
away in one step, redo brings it back; the timeline opens it with its balls where they were;
Cancel changes nothing; saved, closed and opened it is the same. Then the same squares with
SURFACE > Loft: the four sides, whose area is that of the twisted block's sides."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import surface_steps as sf
from Fission180Tests.gui import sweep_loft_steps as st

V = App.Vector
BLOCK = 16000.0
TWISTED = 40 * 400 * 2.0 / 3.0
SQUARE = {"polyline": [[10, 10], [-10, 10], [-10, -10], [10, -10], [10, 10]]}
s = {}


def panel():
    return st.panel("loft")


def setup():
    from Fission180Tests.golden.builder import Builder

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("StartPoints")
    builder = Builder(doc)
    builder.run({"op": "sf_curves", "id": "low", "plane": "XY", "curves": [SQUARE]})
    builder.run({"op": "sf_curves", "id": "high", "plane": "XY", "offset": 40, "curves": [SQUARE]})
    doc.recompute()
    doc.clearUndos()
    for name in ("low", "high"):
        s[name] = builder.objects[name]
        s[name].ViewObject.Visibility = True
    h.fit()


def loft_start():
    st.menu("Loft")


def click_low():
    h.fit()
    h.click(V(5, -7, 0))


def click_high():
    p = panel()
    h.check("one profile", p is not None and len(p.profiles) == 1, p and p.profiles)
    h.check("no balls for one profile", p is not None and not p.dots.dots)
    h.click(V(-5, 5, 40))


def dots():
    """The balls of the open dialog as {height: ball}."""
    p = panel() or sf.panel()
    return {round(d.point_at(d.value()).z): d for d in p.dots.dots.values()} if p else {}


def block():
    p = panel()
    h.check("two profiles", p is not None and len(p.profiles) == 2, p and p.profiles)
    h.check("a straight block", st.near(st.total_volume(), BLOCK), st.total_volume())
    h.check("a ball on both squares", sorted(dots()) == [0, 40], dots())
    h.check("nothing to reset yet", not p.reset_starts.isVisible())
    low, high = dots()[0], dots()[40]
    a, b = low.point_at(low.value()), high.point_at(high.value())
    h.check("the balls stand over each other", (V(a.x, a.y, 0) - V(b.x, b.y, 0)).Length < 1e-6, (a, b))
    h.check("on a corner", abs(abs(a.x) - 10) < 1e-6 and abs(abs(a.y) - 10) < 1e-6, a)
    h.shot("1-balls")
    s["next"] = V(-b.y, b.x, 40)  # a quarter turn further round
    s["was"] = b


def drag_high():
    ball = dots()[40]
    middle = (s["was"] + s["next"]) * 0.5
    start = h.screen_point(ball.point_at(ball.value()))
    h.drag(start, h.screen_point(middle))
    h.caught_up(panel())


def half_way():
    ball = dots()[40]
    at = ball.point_at(ball.value())
    want = (s["was"] + s["next"]) * 0.5
    h.check("the ball rests on the middle of the side", (at - want).Length < 1e-6, (at, want))
    h.check("still two profiles picked", len(panel().profiles) == 2, panel().profiles)
    # a little off the corner: it snaps to it
    end = h.screen_point(s["next"])
    h.drag(h.screen_point(at), type(end)(end.x() + 3, end.y() - 2))
    h.caught_up(panel())


def twisted():
    ball = dots()[40]
    at = ball.point_at(ball.value())
    h.check("the ball rests on the next corner", (at - s["next"]).Length < 1e-6, (at, s["next"]))
    h.check("a quarter twist", st.near(st.total_volume(), TWISTED, 1e-6), st.total_volume())
    h.check("Reset Start Points is offered", panel().reset_starts.isVisible())
    h.shot("2-twisted")
    ui.click(panel().reset_starts)


def reset():
    h.caught_up(panel())
    h.check("Reset: the straight block", st.near(st.total_volume(), BLOCK), st.total_volume())
    h.check("Reset goes away", not panel().reset_starts.isVisible())
    ball = dots()[40]
    h.drag(h.screen_point(ball.point_at(ball.value())), h.screen_point(s["next"]))
    h.caught_up(panel())


def again():
    h.check("twisted again", st.near(st.total_volume(), TWISTED, 1e-6), st.total_volume())
    h.task_button("OK")


def kept():
    h.check("dialog closed", not Gui.Control.activeDialog())
    h.check("the balls are gone with it", not dots())
    h.check("kept", st.near(st.total_volume(), TWISTED, 1e-6), st.total_volume())
    st.ctrl("z")


def undone():
    h.check("one Undo takes the loft away", not st.features("loft"), st.features("loft"))
    st.ctrl("y")


def redone():
    h.check("Redo brings it back", st.near(st.total_volume(), TWISTED, 1e-6), st.total_volume())
    h.check("double-click Loft 1", st.edit_in_timeline("Loft 1"))


def editing():
    p = panel()
    h.check("editing", p is not None and p.editing)
    ball = dots().get(40)
    h.check("the balls read back", ball is not None, dots())
    if ball is not None:
        at = ball.point_at(ball.value())
        h.check("the ball stands where it was put", (at - s["next"]).Length < 1e-6, at)
        h.drag(h.screen_point(at), h.screen_point(s["was"]))
        h.caught_up(p)


def edit_cancel():
    h.check("dragged back: the block", st.near(st.total_volume(), BLOCK), st.total_volume())
    h.task_button("Cancel")


def cancelled():
    h.check("Cancel keeps the twist", st.near(st.total_volume(), TWISTED, 1e-6), st.total_volume())
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-start-"), "start.FCStd")
    doc = App.ActiveDocument
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)
    Gui.activeDocument().activeView().viewIsometric()


def reopened():
    h.check("the same after save and open", st.near(st.total_volume(), TWISTED, 1e-6), st.total_volume())
    step = st.features("loft")[0]
    from fission180 import loft

    h.check("its start points too", bool(loft.read(step)[3]["start_points"]))
    App.closeDocument(App.ActiveDocument.Name)


# -- the surface loft ----------------------------------------------------------------------------
def surface_start():
    h.click_empty()
    sf.tab("SURFACE")
    sf.menu("CREATE", "Loft")


def surface_low():
    h.fit()
    h.check("clicked the lower square", h.click_edge(V(10, 3, 0)))


def surface_high():
    h.check("clicked the upper square", h.click_edge(V(10, 3, 40)))


def surface_block():
    sf.settle()
    p = sf.panel()
    h.check("two profiles", p is not None and len(p.groups) == 2, p and p.groups)
    body = sf.step_body()
    h.check("four straight sides", body is not None and st.near(body.Shape.Area, 3200.0), sf.area(body))
    h.check("a ball on both", sorted(dots()) == [0, 40], dots())
    ball = dots()[40]
    at = ball.point_at(ball.value())
    s["snext"] = V(-at.y, at.x, 40)
    # so quick that the ball sees one move only, the last: it was compared with itself, and the loft stayed as it was
    ball._timer.stop()
    h.drag(h.screen_point(at), h.screen_point(s["snext"]))
    ball._timer.start()
    h.wait_for(lambda: not ball.moving(), "the ball to say where it was put")
    h.caught_up(p)


def surface_twisted():
    sf.settle()
    body = sf.step_body()
    # one twisted side: p(u, t) between the edges; its area summed finely
    want = 4 * side_area()
    h.check("four twisted sides", st.near(body.Shape.Area, want, 1e-4), (body.Shape.Area, want))
    h.check("still two profiles", len(sf.panel().groups) == 2, sf.panel().groups)
    sf.ok()


def side_area(n=200):
    """The area of the ruled side from the edge (10,10)-(-10,10) at z 0 to the edge
    (-10,10)-(-10,-10) at z 40."""
    a, b, c, d = V(10, 10, 0), V(-10, 10, 0), V(-10, 10, 40), V(-10, -10, 40)
    total = 0.0
    for i in range(n):
        u = (i + 0.5) / n
        for j in range(n):
            t = (j + 0.5) / n
            du = (b - a) * (1 - t) + (d - c) * t
            dt = (c + (d - c) * u) - (a + (b - a) * u)
            total += du.cross(dt).Length
    return total / (n * n)


def surface_kept():
    h.check("dialog closed", not Gui.Control.activeDialog())
    h.check("double-click Loft 1", st.edit_in_timeline("Loft 1"))


def surface_editing():
    ball = dots().get(40)
    h.check("the balls read back", ball is not None, dots())
    if ball is not None:
        at = ball.point_at(ball.value())
        h.check("where it was put", (at - s["snext"]).Length < 1e-6, at)
    sf.cancel()


def done():
    h.check("dialog closed", not Gui.Control.activeDialog())


h.run(
    "loft_start_points",
    [
        setup,
        loft_start,
        click_low,
        click_high,
        block,
        drag_high,
        half_way,
        twisted,
        reset,
        again,
        kept,
        undone,
        redone,
        editing,
        edit_cancel,
        cancelled,
        reopened,
        setup,
        surface_start,
        surface_low,
        surface_high,
        surface_block,
        surface_twisted,
        surface_kept,
        surface_editing,
        done,
    ],
    paced_by="state",
)
