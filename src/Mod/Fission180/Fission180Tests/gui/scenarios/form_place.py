# SPDX-License-Identifier: LGPL-2.1-or-later
"""CREATE with the mouse: shapes placed by clicks on a plane, their height dragged, faces drawn corner by
corner.

A  Box: the XY square, a click for the middle, one for the corner: Length and Width are twice the way
   between them, on round numbers; the Height arrow dragged; OK.
B  Cylinder on the box's design plane by numbers typed right after the plane: the placing ends.
C  Torus: three clicks: middle, ring, tube.
D  Face on nothing: four clicks; Ctrl+Z takes the last back; clicked again; OK: one face. Another one on
   two of its points: joined to it (6 points, 2 faces)."""

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

V = App.Vector
keep = {}


def a_open():
    h.ribbon("Box")


def a_plane():
    h.click(f.plane_spot())


def a_middle():
    keep["pixel"] = f.panel().handles._step((0, 0, 0))
    unit = keep["pixel"]
    h.check("nothing made yet", f.panel().result is None and "middle" in f.panel().message.text(),
            f.panel().message.text())  # fmt: skip
    keep["a"], keep["b"] = V(-10 * unit, -6 * unit, 0), V(6 * unit, 4 * unit, 0)
    h.click(keep["a"])


def a_size():
    h.check("the next click is the size", "size" in f.panel().message.text(), f.panel().message.text())
    h.move(h.screen_point(keep["b"]))
    h.shot("placing")
    h.click(keep["b"])


def a_placed():
    v, unit = f.panel().values, keep["pixel"]
    h.check("its middle", abs(v["x"] - keep["a"].x) < 1.01 * unit and abs(v["y"] - keep["a"].y) < 1.01 * unit, v)
    h.check("its size", abs(v["length"] - 32 * unit) < 2.1 * unit and abs(v["width"] - 20 * unit) < 2.1 * unit, v)
    h.check("shown", f.panel().result is not None and len(f.session().shown.cage.faces) == 24)
    keep["height"] = v["height"]
    h.shot("placed")
    arrow = f.panel().arrows["height"]
    a, b = arrow.base_point(), arrow.tip_point()
    grab = a + (b - a) * 0.6
    h.uncover(grab)
    h.drag(h.screen_point(grab), h.screen_point(grab + V(0, 0, 10 * unit)))


def a_height():
    v = f.panel().values
    h.check("higher", v["height"] > keep["height"] + 7 * keep["pixel"], (v["height"], keep["height"]))
    h.task_button("OK")


def b_cylinder():
    h.check("Body1", [b.name for b in f.session().visit.bodies] == ["Body1"],
            [b.name for b in f.session().visit.bodies])  # fmt: skip
    s.menu("CREATE", "Cylinder")


def b_typed():
    f.type_in("diameter", "12")


def b_done():
    h.check("typed: no more clicks wanted", f.panel().result is not None and not f.panel().message.text(),
            f.panel().message.text())  # fmt: skip
    h.task_button("OK")


def c_torus():
    h.check("two bodies", len(f.session().visit.bodies) == 2)
    s.menu("CREATE", "Torus")


def c_click(x, y):
    def click():
        h.click(V(x * keep["pixel"], y * keep["pixel"], 0))

    return click


def c_done():
    v = f.panel().values
    h.check("ring and tube", abs(v["diameter 1"] - 16 * keep["pixel"]) < 2.1 * keep["pixel"]
            and abs(v["diameter 2"] - 4 * keep["pixel"]) < 3.1 * keep["pixel"], v)  # fmt: skip
    h.press(QtCore.Qt.Key_Escape)


def d_empty():
    h.ribbon("Finish Form")


def d_new():
    h.ribbon("Create Form")


def d_face():
    s.menu("CREATE", "Face")


def d_corners():
    unit = keep["pixel"] * 10
    keep["corners"] = [V(-2 * unit, -unit, 0), V(unit, -unit, 0), V(unit, unit, 0), V(-2 * unit, unit, 0)]
    for p in keep["corners"][:3]:
        h.click(p)
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def d_back():
    h.check("Ctrl+Z: two corners, still open", f.panel() is not None and len(f.panel().handles.corners) == 2,
            f.panel() and f.panel().handles.corners)  # fmt: skip
    for p in keep["corners"][2:]:
        h.click(p)


def d_one():
    h.check("a face", f.panel().result is not None and len(f.session().shown.cage.faces) == 1,
            f.panel().message.text())  # fmt: skip
    h.shot("face")
    h.task_button("OK")


def d_again():
    s.menu("CREATE", "Face")


def d_more():
    unit = keep["pixel"] * 10
    for p in (keep["corners"][2], keep["corners"][1], V(3 * unit, -unit, 0), V(3 * unit, unit, 0)):
        h.click(p)


def d_two():
    h.task_button("OK")


def d_end():
    c = f.cage()
    h.check("two faces, joined", (len(c.faces), len(c.points), c.problems()) == (2, 6, []),
            (len(c.faces), len(c.points), c.problems()))  # fmt: skip
    h.shot("faces")


h.run("form_place",
      [i.new_design("FormPlace"), lambda: h.ribbon("Create Form"), a_open, a_plane, a_middle, a_size, a_placed,
       a_height, b_cylinder, lambda: h.click(f.plane_spot()), b_typed, b_done, c_torus,
       lambda: h.click(f.plane_spot()), c_click(12, 12), c_click(20, 12), c_click(22, 12), c_done, d_empty,
       d_new, d_face, d_corners, d_back, d_one, d_again, d_more, d_two, d_end], paced_by="state")  # fmt: skip
