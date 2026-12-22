# SPDX-License-Identifier: LGPL-2.1-or-later
"""The fan duct exercise (a 120 mm fan on a round hose), real mouse and keyboard, a new install's
settings.

A  Center Rectangle "120 Tab 120", Offset Plane 60, a circle of 98 on it, Loft from one to the other.
B  Shell 2 with both ends taken away (refused at every thickness: the sides meet square below and
   smoothly at the circle).
C  The fan's plate: a circle of 115 on the lower rim; the corners and the rim extruded 4 down.
D  One screw hole of 4.5 at 52.5 / 52.5, Rectangular Pattern 2 x 2, 105 apart.
E  The exercise goes on: the plane 80 up instead of 60, a hose of 90: wall, plate and holes follow.
F  Section Analysis; undo, redo; saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import x_input as x

b.beginner()
s = b.s
PI = math.pi
PLATE = 4 * (120 * 120 - PI * 57.5**2)
SCREW = PI * 2.25**2 * 4


def a_square():
    b.start("duct")
    b.new_design()
    b.plane("XY")
    e.zoom_out((-70, -70), (70, 70))
    e.menu("CREATE", "Center Rectangle")
    b.at(0, 0)
    h.settle()
    b.type_text("120\t120\n")
    h.settle()
    b.end_tool()
    b.finish()


def a_plane():
    e.menu("CONSTRUCT", "Offset Plane")
    x.click(h.screen_point(pl.square_point("XY_Plane")))
    h.settle()
    b.finish_with("60")
    e.from_above()


def a_circle():
    e.sketch_on(30, 30, 60)
    e.circle(0, 0, 98)
    b.finish()
    e.eye("Plane 1")
    e.from_above()


def a_loft():
    e.menu("CREATE", "Loft")
    b.on_part(10, 10, 60)
    h.settle()
    b.on_part(55, -55, 0)
    h.settle()
    e.ok()


def b_shell():
    s["solid"] = b.volume()
    low, high = PI * 49**2 * 60, 120 * 120 * 60
    h.check("A the loft", low < s["solid"] < high and len(b.solids()) == 1, b.solids())
    e.menu("MODIFY", "Shell")
    b.on_part(0, 0, 60)
    h.settle()
    e.from_below()
    b.on_part(0, 0, 0)
    h.settle()
    h.check("B a wall can be made", "⚠" not in b.said(), b.said())
    b.finish_with("2")


def wall_misses(thickness):
    """The largest error of the wall, measured from points on the inside to the outside."""
    import Part

    faces = [f for f in e._bodies()[0].Shape.Faces if "BSpline" in f.Surface.TypeId]
    middle = b.V(0, 0, 0)

    def reach(face):
        u0, u1, v0, v1 = face.ParameterRange
        point = face.valueAt((u0 + u1) / 2, (v0 + v1) / 2)
        return face.normalAt((u0 + u1) / 2, (v0 + v1) / 2).dot(b.V(point.x, point.y, 0) - middle)

    outside = Part.Compound([f for f in faces if reach(f) > 0])
    inside = [f for f in faces if reach(f) < 0]
    worst = 0.0
    for face in inside:
        u0, u1, v0, v1 = face.ParameterRange
        for ku in (0.05, 0.3, 0.5, 0.8, 0.95):
            for kv in (0.1, 0.4, 0.6, 0.9):
                point = face.valueAt(u0 + (u1 - u0) * ku, v0 + (v1 - v0) * kv)
                worst = max(worst, abs(outside.distToShape(Part.Vertex(point))[0] - thickness))
    return worst if inside else None


def c_plate():
    off = wall_misses(2)
    h.check("B the wall is 2 everywhere", off is not None and off < 0.01, off)
    s["duct"] = b.volume()
    e.sketch_on(59, -20, 0)
    e.circle(0, 0, 115)
    b.finish()
    e.from_below()
    b.key("e")
    h.settle()
    if b.panel().profiles:  # (the circle's disc is taken along: not wanted here)
        b.on_part(5, 5, 0)
        h.settle()
    h.check("C nothing is picked yet", not b.panel().profiles, b.said())


def c_corners():
    b.on_part(54, -54, 0)  # (one area, all round the circle)
    h.settle()
    b.on_part(59, -20, 0)  # (the wall's own rim)
    h.settle()
    h.check("C the corners and the rim are picked", len(b.panel().profiles) == 2, b.said())
    b.finish_with("4")


def d_screw():
    want = s["duct"] + PLATE
    h.check("C the plate", b.near(b.volume(), want, 0.05) and len(b.solids()) == 1, (b.volume(), want))
    e.from_below()
    e.sketch_on(59, -20, -4)
    e.circle(50, 50, 4.5)


def d_place():
    from Fission180Tests.gui import sketch_input as si

    at = si.circles(h.in_sketch())[-1][1].Center
    e.dimension((at.x, at.y), (0, 0), (at.x / 2, 75), "52.5")
    s["placed"] = si.circles(h.in_sketch())[-1][1].Center
    b.finish()
    e.from_below()
    b.key("e")
    h.settle()
    b.finish_with("-4")


h.run("replay_solid_fan_duct", [a_square, a_plane, a_circle, a_loft, b_shell, c_plate, c_corners, d_screw, d_place], paced_by="state")
