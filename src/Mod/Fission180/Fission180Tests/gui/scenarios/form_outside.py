# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a FORM tool picks in the design, with real clicks: a tool made for this test takes a sketch's
curves, a plane and an axis, one box after the other.

A  A sketch with a rectangle 30 x 20 and a circle; Create Form; the tool. A click on one side of the
   rectangle takes all four (4 corners, closed, 100 mm); the circle is another curve.
B  The next box waits for a plane: the origin's squares are there; a click on XZ's.
C  An axis: a click on the rectangle's side again: straight, along X. OK keeps the answer; Esc of a
   second one leaves nothing drawn."""

import FreeCAD as App
import numpy as np
from PySide import QtCore

from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

V = App.Vector
got = {}


def tool():
    from fission180 import form_cage as fc
    from fission180 import form_tools as ft

    def run(cage, picks, values, context):
        got.update(picks=picks)
        return ft.join(cage, fc.box(5, 5, 5, (1, 1, 1), (0, 0, 30)))

    ft.load()
    ft.TOOLS["Extrude"] = ft.Tool(
        "Extrude", [ft.Need("curves", "Profile", most=2), ft.Need("plane", "Plane", most=1),
                    ft.Need("axis", "Axis", most=1)], [], run, needs_cage=False)  # fmt: skip


def a_sketch():
    import Sketcher  # noqa: F401
    from Fission180Tests.gui import form_steps  # noqa: F401
    from fission180 import commands

    body = commands.ensure_body()
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    h.draw_rectangle(sketch, -40, -10, -10, 10)
    h.draw_circle(sketch, 25, 0, 10)
    App.ActiveDocument.recompute()
    h.fit()


def a_form():
    h.ribbon("Create Form")


def a_tool():
    tool()
    from Fission180Tests.gui import bodies_steps as s

    s.menu("CREATE", "Extrude")


def a_side():
    h.click(V(-25, -10, 0))


def a_whole():
    one = f.picked("curves")
    h.check("one curve picked", len(one) == 1, one)
    c = one[0]
    h.check("all four sides", c.closed and len(c.corners) == 4 and abs(c.shape.Length - 100) < 1e-6,
            (c.closed, c.corners, c.shape.Length))  # fmt: skip
    h.check("the sketch's plane", np.allclose(c.frame[:, 3], (0, 0, 1)), c.frame)
    h.click(V(25, 10, 0))


def a_circle():
    two = f.picked("curves")
    h.check("the circle too", len(two) == 2 and two[1].closed and not two[1].corners
            and len(two[1].points) == 48, two[1:] and (two[1].corners, len(two[1].points)))  # fmt: skip
    h.check("the next box waits", f.panel().active == "plane", f.panel().active)
    h.shot("squares")
    picker = f.panel().outside.planes
    h.check("the origin's squares", picker is not None)
    role = next(r for r in picker.objects if r.startswith("XZ"))
    base, _normal, u, v = picker._frame(role)
    at = min((base + u * a + v * b for a in np.linspace(-60, 60, 121) for b in np.linspace(-60, 60, 121)
              if picker.on_square(role, u * a + v * b)), key=lambda p: -p.z)  # fmt: skip
    got["at"] = at
    h.click(at)


def b_plane():
    p = f.picked("plane")
    h.check("XZ picked", len(p) == 1 and abs(abs(p[0].frame[1, 3]) - 1) < 1e-9, p and p[0].frame)
    h.check("the squares are gone, the axes there", f.panel().outside.planes is None
            and f.panel().outside.axes is not None)  # fmt: skip
    h.shot("axes")
    h.click(V(-25, 10, 0))


def c_axis():
    a = f.picked("axis")
    h.check("an axis along X", len(a) == 1 and abs(abs(a[0].frame[0, 3]) - 1) < 1e-9, a and a[0].frame)
    h.check("the tool ran with all three", {k: len(got["picks"][k]) for k in ("curves", "plane", "axis")}
            == {"curves": 2, "plane": 1, "axis": 1})  # fmt: skip
    h.shot("picked")
    h.task_button("OK")


def c_again():
    h.check("the body is there", len(f.cage().faces) == 6 and f.panel() is None)
    from Fission180Tests.gui import bodies_steps as s

    s.menu("CREATE", "Extrude")


def c_esc():
    h.press(QtCore.Qt.Key_Escape)


def c_end():
    h.check("Esc: nothing more", len(f.cage().faces) == 6 and f.panel() is None)


h.run("form_outside", [i.new_design("FormOutside"), a_sketch, a_form, a_tool, a_side, a_whole, a_circle,
                       b_plane, c_axis, c_again, c_esc, c_end], paced_by="state")  # fmt: skip
