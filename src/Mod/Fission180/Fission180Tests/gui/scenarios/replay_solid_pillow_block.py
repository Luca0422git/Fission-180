# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pillow block exercise (a bearing stand), real mouse and keyboard, a new install's settings.

A  One sketch on XZ: a centre rectangle, two circles, two lines that touch the big one; the height
   dimensioned from the origin; three areas extruded 20, symmetric ("10" each way).
B  A counterbored bolt hole: X and Y are the design's own on a part drawn on XZ (X showed minus the
   place); Mirror over YZ, picked in the browser.
C  The exercise goes on: the bore 32 instead of 30, Press Pull makes the foot 5 longer.
D  A Section Analysis along XZ keeps half.
E  The cap: a plane 40 over the foot, Split Body along it.
F  Undo, redo; saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch_input as si

b.beginner()
s = b.s
PI = math.pi


def block(bore):
    """The part without bolt holes, by hand: the foot, the upright up to 45, the half round."""
    return 20 * (120 * 10 + 50 * 40 + PI * 625 / 2 - PI * bore * bore / 4)


BOLT = PI * 4.5**2 * 10 + PI * (7.5**2 - 4.5**2) * 5


def a_sketch():
    b.start("pillow")
    b.new_design()
    b.plane("XZ")
    e.zoom_out((-70, -20), (70, 80))
    e.menu("CREATE", "Center Rectangle")
    b.at(0, 0)
    h.settle()
    b.type_text("120\t10\n")
    h.settle()
    b.end_tool()
    e.circle(0, 40, 50)
    e.circle(0, 40, 30)


def a_sides():
    for x in (25, -25):
        b.key("l")
        h.settle()
        b.at(x, 5)
        h.settle()
        b.at(x, 40)
        h.settle()
        b.end_tool()
    e.dimension((0, 40), (0, 0), (-50, 20), 45)
    sk = h.in_sketch()
    h.check("A the bore is 45 up", b.near(si.circles(sk)[0][1].Center.y, 45, 1e-4), si.circles(sk))
    b.finish()


def a_solid():
    e.from_above()
    b.key("e")
    h.settle()
    for x, z in ((50, 0), (23, 8), (0, 65)):
        b.on_part(x, 0, z)
        h.settle()
    e.choose("Direction", "Symmetric")
    e.type_over("10\n")


def b_bolt():
    h.check("A the block", b.near(b.volume(), block(30), 0.01) and len(b.solids()) == 1, (b.solids(), block(30)))
    e.from_above()
    b.key("h")
    h.settle()
    b.on_part(45, 0, 5)
    h.settle()
    shown = [e.row(k).text() for k in ("X", "Y")]
    h.check("B X and Y are the design's", abs(float(shown[0].split()[0]) - 45) < 0.6, shown)
    e.value("X", "45")
    e.value("Y", "0")
    e.choose("Hole Type", "Counterbore")
    e.choose("Extents", "All")
    e.value("Diameter", "9")
    e.value("Counterbore Diameter", "15")
    e.ok()


def b_mirror():
    h.check("B the bolt hole", b.near(b.volume(), block(30) - BOLT, 0.01), (b.volume(), block(30) - BOLT))
    b.ribbon("Mirror")
    h.settle()
    b.step("Hole 1")
    h.settle()
    e.pick("Mirror Plane")
    pl.pick_in_browser("YZ_Plane")
    h.settle()
    e.ok()


def c_bore():
    h.check("B two of them", b.near(b.volume(), block(30) - 2 * BOLT, 0.01), (b.volume(), block(30) - 2 * BOLT))
    e.edit("Sketch 1")
    b.change_size(30, 32)
    b.finish()


def c_longer():
    h.check("C the bore is 32", b.near(b.volume(), block(32) - 2 * BOLT, 0.01), (b.volume(), block(32) - 2 * BOLT))
    e.from_above()
    b.key("q")
    h.settle()
    b.on_part(60, 0, 0)
    h.settle()
    e.type_over("5\n")


def d_look_inside():
    s["volume"] = block(32) - 2 * BOLT + 5 * 10 * 20
    h.check("C the foot is 5 longer", b.near(b.volume(), s["volume"], 0.01) and b.near(e.box().XMax, 65, 1e-4),
            (b.volume(), s["volume"], e.box()))
    b.ribbon("Section Analysis")
    h.settle()
    pl.pick_in_browser("XZ_Plane")
    h.settle()
    e.ok()
    h.check("D half stays", b.near(e.kept_by_section(), s["volume"] / 2, 0.05), (e.kept_by_section(), s["volume"] / 2))
    h.shot("section")
    b.undo(1)


def e_plane():
    e.from_above()
    e.menu("CONSTRUCT", "Offset Plane")
    b.on_part(35, -5, 5)
    h.settle()
    e.type_over("40\n")


def e_cap():
    b.say_nothing_wrong("E")
    e.menu("MODIFY", "Split Body")
    b.on_part(0, -10, 65)
    h.settle()
    pl.pick_in_browser("Plane 1")
    h.settle()
    e.ok()


def f_two():
    cap = 20 * PI * (625 - 256) / 2
    halves = sorted(b.solids(), key=lambda o: o[1])
    h.check("E the cap is a body of its own", len(halves) == 2 and b.near(halves[0][1], cap, 0.01)
            and b.near(b.volume(), s["volume"], 0.01), (halves, cap))
    e.back_and_on(3)


def f_file():
    e.save_close_open("pillow")


def f_same():
    h.check("F opened again: the same", b.near(b.volume(), s["volume"], 0.01) and len(b.solids()) == 2, b.solids())
    b.say_nothing_wrong("F")
    b.export_stl("pillow")
    h.shot("end")


h.run(
    "replay_solid_pillow_block",
    [a_sketch, a_sides, a_solid, b_bolt, b_mirror, c_bore, c_longer, d_look_inside, e_plane, e_cap, f_two, f_file, f_same],
    paced_by="state",
)
