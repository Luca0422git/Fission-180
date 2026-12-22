# SPDX-License-Identifier: LGPL-2.1-or-later
"""The V-belt pulley exercise, real mouse and keyboard, a new install's settings.

A  The half section with its groove drawn as one chain on XZ, Revolve.
B  One lightening hole of 12, cut through; Circular Pattern, "6" typed.
C  The key slot: a rectangle over the bore's edge, cut through all; a chamfer of 2 round the top.
D  The exercise goes on: 5 holes instead of 6; Press Pull takes the top 5 up.
E  Split Body along XY into two halves: the origin square lies over the pulley's top face, and the
   click takes the square (it took the face, "does not cut the body in two").
F  Undo, redo; saved, closed, opened, exported with both halves.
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
# the ring 60 / 10 x 40, less the groove (a triangle 20 high and 20 deep; its middle at 160/3)
WHEEL = PI * (3600 - 100) * 40 - 2 * PI * (60 - 20 / 3.0) * 200
HOLE = PI * 36 * 40
KEY = 40 * (6 * 10 - (6 * 8 + 100 * math.asin(0.6)) / 2)
CHAMFER = 2 * PI * (60 - 2 / 3.0) * 2


def a_section():
    b.start("pulley")
    b.new_design()
    b.plane("XZ")
    e.zoom_out((0, -30), (70, 40))
    b.key("l")
    h.settle()
    b.draw((10, -20), (60, -20), (60, -10), (40, 0), (60, 10), (60, 20), (10, 20), (10, -20))
    b.end_tool()
    b.finish()


def a_turned():
    e.menu("CREATE", "Revolve")
    b.on_part(0, 0, 45)
    h.settle()
    e.ok()
    e.from_above()


def b_hole():
    h.check("A the wheel", b.near(b.volume(), WHEEL, 0.01), (b.volume(), WHEEL))
    e.sketch_on(20, -20, 20)
    e.circle(28, 0, 12)
    b.finish()
    through()


def through():
    b.key("e")
    h.settle()
    e.choose("Extent Type", "All")
    e.choose("Operation", "Cut")
    b.button("Flip")
    h.settle()
    e.ok()


def b_six():
    h.check("B one hole", b.near(b.volume(), WHEEL - HOLE, 0.01), (b.volume(), WHEEL - HOLE))
    e.menu("CREATE", "Circular Pattern")
    b.step("Extrude 1")
    h.settle()
    e.pick("Axis")
    b.on_part(60 * math.cos(-0.8), 60 * math.sin(-0.8), 15)
    h.settle()
    e.type_over("6\n")


def c_key():
    h.check("B six holes", b.near(b.volume(), WHEEL - 6 * HOLE, 0.01), (b.volume(), WHEEL - 6 * HOLE))
    e.sketch_on(-20, 20, 20)
    b.key("r")
    h.settle()
    b.at(-13, -3)
    h.settle()
    b.type_text("8\t6\n")
    h.settle()
    b.end_tool()
    b.finish()
    through()


def c_chamfer():
    want = WHEEL - 6 * HOLE - KEY
    h.check("C the key slot", b.near(b.volume(), want, 0.01), (b.volume(), want))
    e.menu("MODIFY", "Chamfer")
    e.round_edge(60, 20)
    b.finish_with("2")


def d_five():
    want = WHEEL - 6 * HOLE - KEY - CHAMFER
    h.check("C the chamfer", b.near(b.volume(), want, 0.01), (b.volume(), want))
    e.edit("Circular Pattern 1")
    e.type_over("5\n")


def d_higher():
    want = WHEEL - 5 * HOLE - KEY - CHAMFER
    h.check("D five holes", b.near(b.volume(), want, 0.01), (b.volume(), want))
    b.key("q")
    h.settle()
    b.on_part(30, -40, 20)
    h.settle()
    b.finish_with("5")


def e_split():
    h.check("D the top is 5 higher", b.near(e.box().ZMax, 25, 1e-4) and len(b.solids()) == 1, b.solids())
    b.say_nothing_wrong("D")
    s["whole"] = b.volume()
    e.menu("MODIFY", "Split Body")
    b.on_part(60 * math.cos(-0.8), 60 * math.sin(-0.8), 15)
    h.settle()
    point = pl.square_point("XY_Plane")
    if h.check("E the XY square over the top face takes the mouse", point is not None):
        x.click(h.screen_point(point))
        h.settle()
    h.check("E it is the tool", "XY" in e.row("Splitting Tool(s)").text(), b.said())
    e.ok()


def f_halves():
    halves = b.solids()
    h.check("E two halves, nothing lost", len(halves) == 2 and b.near(b.volume(), s["whole"], 0.01), halves)
    h.check("E one below, one above", sorted((round(o[2].ZMin, 3), round(o[2].ZMax, 3)) for o in halves)
            == [(-20.0, 0.0), (0.0, 25.0)], halves)
    e.back_and_on(3)


def f_file():
    s["volume"] = b.volume()
    b.save_as_new("pulley")
    b.close_front()
    b.open_from_home("pulley")


def f_same():
    h.check("F opened again: the same", b.near(b.volume(), s["volume"], 0.01) and len(b.solids()) == 2, b.solids())
    b.say_nothing_wrong("F")
    b.export_stl("pulley")
    h.shot("end")


h.run(
    "replay_solid_belt_pulley",
    [a_section, a_turned, b_hole, b_six, c_key, c_chamfer, d_five, d_higher, e_split, f_halves, f_file, f_same],
    paced_by="state",
)
