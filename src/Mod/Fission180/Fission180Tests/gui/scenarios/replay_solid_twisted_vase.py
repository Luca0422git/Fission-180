# SPDX-License-Identifier: LGPL-2.1-or-later
"""The twisted vase exercise (a polygon swept with a twist, then shelled), real mouse and keyboard,
a new install's settings.

A  Inscribed Polygon: the centre, "40 Tab 8 Enter": eight sides (Tab went to an angle: six sides,
   turned by 8 degrees). A number of sides that cannot be is refused with the reason; Tab once more
   goes to the angle.
B  A line of 120 straight up; Sweep with Twist Angle 90 and Taper Angle 5.
C  Shell, the top face, 2: a wall of 2 (refused at every thickness: "the walls run into each other").
D  The exercise goes on: twist 45, then the first sketch at 50. The wall follows.
E  A round at the foot; undo, redo; saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import x_input as x

b.beginner()
s = b.s


def octagon(radius):
    return 2 * math.sqrt(2) * radius**2


def grown(radius, height=120.0, taper=5.0):
    """The corner radius of the octagon after the taper (each side moves out by height * tan)."""
    return radius + height * math.tan(math.radians(taper)) / math.cos(math.pi / 8)


def body(radius):
    """The solid's volume: the octagon grows evenly along the path; a twist changes nothing."""
    a, c = octagon(radius), octagon(grown(radius))
    return 120.0 / 3 * (a + c + math.sqrt(a * c))


def a_polygon():
    b.start("vase")
    b.new_design()
    b.plane("XY")
    e.menu("CREATE", "Inscribed Polygon")
    b.at(0, 0)
    h.settle()
    b.type_text("40\t")
    h.settle()
    b.type_text("2\n")
    h.settle()
    h.check("A two sides are refused with the reason", "3 to 360 sides" in b.said(), b.said())
    b.type_text("8\n")
    h.settle()
    b.end_tool()


def a_turned():
    first = [g for _i, g in si.lines(h.in_sketch())]
    h.check("A eight sides, not turned", len(first) == 8 and any(
        b.near(p.x, 40, 1e-6) and b.near(p.y, 0, 1e-6) for g in first for p in (g.StartPoint, g.EndPoint)), first)
    e.zoom_out((-130, 0))
    e.menu("CREATE", "Inscribed Polygon")
    b.at(-100, 0)
    h.settle()
    b.type_text("20\t5\t30\n")
    h.settle()
    b.end_tool()
    second = [g for _i, g in si.lines(h.in_sketch())][8:]
    corner = b.V(-100 + 20 * math.cos(math.pi / 6), 10, 0)
    h.check("A radius, sides and angle, Tab after Tab", len(second) == 5 and any(
        (p - corner).Length < 1e-4 for g in second for p in (g.StartPoint, g.EndPoint)), second)
    b.undo()
    h.check("A one Ctrl+Z takes it back", len(si.lines(h.in_sketch())) == 8, si.lines(h.in_sketch()))
    b.finish()


def b_path():
    b.plane("XZ")
    b.key("f6")
    h.settle()
    b.key("l")
    h.settle()
    b.at(0, 0)
    h.settle()
    x.move_to(b.pixel(0, 30))
    h.settle()
    b.type_text("120\n")
    h.settle()
    b.end_tool()
    b.finish()


def b_sweep():
    e.menu("CREATE", "Sweep")
    b.on_part(0, 0, 100)
    h.settle()
    e.value("Twist Angle", "90")
    e.value("Taper Angle", "5")
    e.ok()


def c_shell():
    s["solid"] = b.volume()
    h.check("B the twisted body", b.near(s["solid"] / body(40), 1, 1e-3), (s["solid"], body(40)))
    e.menu("MODIFY", "Shell")
    b.on_part(0, 0, 120)
    h.settle()
    h.check("C nothing is refused", "too thick" not in b.said(), b.said())
    b.finish_with("2")


def wall(solid, radius):
    """(volume, about what a wall of 2 must hold): the outside's area times 2, plus the floor."""
    side = (solid - 0) and 8 * 2 * math.sin(math.pi / 8) * (radius + grown(radius)) / 2 * 120
    return side * 2 + octagon(radius) * 2


def d_twist():
    h.check("C a wall of 2", b.near(b.volume() / wall(1, 40), 1, 0.06), (b.volume(), wall(1, 40)))
    b.say_nothing_wrong("C")
    e.edit("Sweep 1")
    e.value("Twist Angle", "45")
    e.ok()


def d_wider():
    h.check("D less twist, still a wall of 2", b.near(b.volume() / wall(1, 40), 1, 0.05), b.volume())
    e.edit("Sketch 1")
    b.change_size(40, 50)
    b.finish()


def e_foot():
    b.say_nothing_wrong("D")
    h.check("D 10 wider all round", b.near(e.box().XMax, grown(50), 0.35) and b.near(b.volume() / wall(1, 50), 1, 0.05),
            (e.box(), b.volume()))
    s["wide"] = b.volume()
    h.view().viewBottom()
    h.settle()
    b.key("f")
    h.settle()
    b.on_part(5, 5, 0)
    h.settle()
    b.finish_with("3")


def e_undo():
    h.check("E the foot is round", "Fillet 1" in b.titles() and 200 < s["wide"] - b.volume() < 700, b.volume())
    e.back_and_on(1)
    s["volume"] = b.volume()
    b.save_as_new("vase")
    b.close_front()


def e_file():
    b.open_from_home("vase")


def e_same():
    h.check("E opened again: the same vase", b.near(b.volume(), s["volume"], 0.05), b.volume())
    b.say_nothing_wrong("E")
    b.export_stl("vase")
    h.shot("end")


for _step in (c_shell, d_twist, d_wider):
    _step.timeout_s = 120  # (the kernel takes seconds for a twisted wall)

h.run(
    "replay_solid_twisted_vase",
    [a_polygon, a_turned, b_path, b_sweep, c_shell, d_twist, d_wider, e_foot, e_undo, e_file, e_same],
    paced_by="state",
)
