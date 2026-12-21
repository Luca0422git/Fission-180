# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D Sketch and Undo (the bug hunt of 2026-12-21).

A sketch on XY seen from a corner, 3D Sketch on.

  A  L: the origin, then 20 up (the ZX plane), then 25 along X; Ctrl+Z in the middle of it: the
     3D Line still draws (FreeCAD's flat Line had taken its place): a line from (10, 0, 30) to
     (30, 0, 12) stands in space, the sketch has no flat line
  B  a click on that line's end shows its arrows; 5 typed: moved; Ctrl+Z: the point is back and
     so are the arrows and what the box says (they stayed where the undone move had put them);
     8, then 0 typed: back where it was ("more than 0" was said)
  C  Ctrl+Z takes the line away: the arrows go with its point
  D  Ctrl+Z until nothing is left to undo: the sketch stays open, still in 3D Sketch
  E  L, seen from a side where the manipulator's squares overlap on the screen: a click in the
     middle of its ZX square draws on ZX (it drew on XY)
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
s = {}


def session():
    from fission180 import sketch_mode

    return sketch_mode.current()


def layer():
    return session().sketch3d if session() is not None else None


def points():
    from fission180 import sketch3d

    obj = sketch3d.curves_of(s["sketch"])
    return sketch3d.resolved_points(obj, s["sketch"]) if obj is not None else []


def lines():
    from fission180 import sketch3d

    obj = sketch3d.curves_of(s["sketch"])
    return len(obj.Lines) // 2 if obj is not None else 0


def near(p, q, tol=0.4):
    return all(abs(a - b) <= tol for a, b in zip(p, q))


def setup():
    from fission180 import commands, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("Sketch3DUndo")
    body = commands.ensure_body()
    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    s["sketch"] = sketch_ui.create_sketch(body, xy)
    sketch_ui.open_sketch(s["sketch"])
    h.view().viewIsometric()
    camera = h.view().getCameraNode()
    camera.height.setValue(90.0)
    camera.position.setValue(*(V(5, 0, 10) + V(1, -1, 1) * 100))


def three_d():
    si.palette_click("Fission180Palette_sketch3d")


def click(x, y, z):
    def step():
        si.click(V(x, y, z))

    return step


def zx_plane():
    corners = session().tool.manipulator.corners["ZX"]
    si.click(V(*[sum(c[i] for c in corners) / 4.0 for i in range(3)]))


def key(k):
    def step():
        h.press(k)

    return step


def typed(text):
    def step():
        h.keyboard_text(text)
        h.keyboard(QtCore.Qt.Key_Return)

    return step


def undo():
    Gui.runCommand("Std_Undo")


def a_two():
    h.check("A two 3D lines", lines() == 2, points())


def a_check():
    h.check("A the 3D Line still draws after Ctrl+Z", lines() == 2, points())
    h.check("A ...no flat line", not s["sketch"].Geometry, s["sketch"].Geometry)
    ends = points()[-2:]
    h.check(
        "A ...from click to click",
        len(ends) == 2 and near(ends[0], (10, 0, 30)) and near(ends[1], (30, 0, 12)),
        ends,
    )
    s["end"] = ends[-1]


def b_pick():
    si.click(V(*s["end"]))


def triad_at(where, name, said):
    triad = layer().triad
    h.check("%s: the arrows are shown" % name, triad is not None)
    if triad is not None:
        shown = triad.at.translation.getValue().getValue()
        h.check("%s: the point" % name, near(points()[-1], where, 1e-6), points()[-1])
        h.check("%s: the arrows are on it" % name, near(shown, where, 1e-3), (shown, where))
        h.check("%s: the box" % name, triad.box.text() == said, triad.box.text())


def b_moved():
    x, y, z = s["end"]
    triad_at((x, y, z + 5), "B moved 5", "Z 5 mm")


def b_back():
    triad_at(s["end"], "B undone", "Z 0 mm")


def b_zero():
    triad_at(s["end"], "B 0 typed", "Z 0 mm")


def c_check():
    h.check("C the line is gone", lines() == 1, points())
    h.check("C ...and the arrows with it", layer().triad is None)


def d_check():
    h.check("D nothing is left", lines() == 0, points())
    h.check("D the sketch is open", h.in_sketch() is not None)
    h.check("D ...still in 3D Sketch", layer() is not None and layer().on)


def e_line():
    h.view().setViewDirection((-0.2, 1.0, -1.0))
    h.view_still()
    h.press("l")


def e_check():
    h.check("E the ZX plane is taken", layer().plane == "ZX", layer().plane)
    h.press(QtCore.Qt.Key_Escape)


def finish():
    h.ribbon("Finish Sketch")


h.run(
    "sketch3d_undo",
    si.watched(
        [
            setup,
            three_d,
            key("l"),
            click(0, 0, 0),
            zx_plane,
            click(0, 0, 20),
            click(25, 0, 20),
            a_two,
            undo,
            click(10, 0, 30),
            click(30, 0, 12),
            key(QtCore.Qt.Key_Escape),
            a_check,
            b_pick,
            typed("5"),
            b_moved,
            undo,
            b_back,
            typed("8"),
            typed("0"),
            b_zero,
            undo,
            undo,
            undo,
            c_check,
            undo,
            undo,
            d_check,
            e_line,
            zx_plane,
            e_check,
            finish,
        ]
    ),
    paced_by="state",
)
