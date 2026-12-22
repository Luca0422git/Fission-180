# SPDX-License-Identifier: LGPL-2.1-or-later
"""The case for a circuit board, sized by parameters; real mouse and keyboard, a new install's
settings.

A  Four user parameters; a centre rectangle whose sizes are formulas; Extrude with the parameter's
   name typed over the view: "Height" (its H opened Hole, nothing was extruded).
B  The four upright edges rounded; Shell of the whole body, "Wall" typed; a plane 5 under the top,
   Split Body: a case and its lid. The lid and the plane hidden.
C  A standoff, 6 from two walls of the floor; a Hole concentric in it; both patterned 2 x 2, the
   distances are formulas.
D  Vents: a slit cut by "-Wall" and patterned.
E  The board changes: 100 long, walls of 3, 25 high. Everything follows.
F  Undo, redo; saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl

b.beginner()
s = b.s
PI = math.pi


def case(length, width, wall, height):
    """(case, lid) by hand: the shelled box with corners of 4, cut 5 under its top; four
    standoffs with their holes; five slits."""
    out = (length + 2 * wall) * (width + 2 * wall) - (4 - PI) * 16
    inside = length * width - (4 - PI) * (4 - wall) ** 2
    lid = out * 5 - inside * (5 - wall)
    low = out * (height - 5) - inside * (height - 5 - wall)
    posts = 4 * (PI * 9 * 5 - PI * 1.25**2 * 4)
    return low + posts, lid, 5 * 2 * 6 * wall


def right(name, *sizes, posts=True, vents=True):
    low, lid, slits = case(*sizes)
    want = (low - (slits if vents else 0), lid)
    got = [o[1] for o in b.solids()]
    h.check(name, len(got) == 2 and all(b.near(g, w, 0.01) for g, w in zip(got, want)), (got, want))
    b.say_nothing_wrong(name)


def a_parameters():
    b.start("pcb")
    b.new_design()
    e.menu("MODIFY", "Change Parameters")
    for name, size in (("Board_L", 80), ("Board_W", 50), ("Wall", 2), ("Height", 20)):
        b.button("+ User Parameter")
        h.settle()
        b.type_text("%s\t\t%d\n" % (name, size))
        h.settle()
    b.button("OK")
    h.settle()


def a_box():
    b.plane("XY")
    e.zoom_out((-60, -40), (60, 40))
    e.menu("CREATE", "Center Rectangle")
    b.at(0, 0)
    h.settle()
    b.type_text("Board_L + 2*Wall\tBoard_W + 2*Wall\n")
    h.settle()
    b.end_tool()
    h.check("A the formulas give 84 x 54", sorted(b.sizes().values()) == [54.0, 84.0], b.sizes())
    b.finish()
    e.from_above()
    b.key("e")
    h.settle()
    e.type_over("Height\n")


def b_corners():
    h.check("A 'Height' typed over the view: 20 high", b.near(b.volume(), 84 * 54 * 20, 0.01), (b.solids(), b.said()))
    e.menu("MODIFY", "Fillet")
    for x, y in ((42, -27), (-42, -27), (42, 27)):
        b.on_part(x, y, 10)
        h.settle()
    e.from_behind()
    b.on_part(-42, 27, 10)
    h.settle()
    e.type_over("4\n")
    e.from_above()


def b_hollow():
    h.check("B four round corners", b.near(b.volume(), (84 * 54 - (4 - PI) * 16) * 20, 0.01), b.volume())
    e.menu("MODIFY", "Shell")
    pl.pick_in_browser("Body1")
    h.settle()
    e.type_over("Wall\n")
    e.menu("CONSTRUCT", "Offset Plane")
    b.on_part(10, -10, 20)
    h.settle()
    e.type_over("-5\n")


def b_lid():
    e.menu("MODIFY", "Split Body")
    b.on_part(42, 0, 8)
    h.settle()
    b.on_part(0, -30, 15)  # the plane where it stands out in front of the wall
    h.settle()
    h.check("B the plane is the tool", "Plane1" in e.row("Splitting Tool(s)").text().replace(" ", ""),
            (e.row("Splitting Tool(s)").text(), b.said()))
    e.ok()
    for name in ("Body2", "Plane 1"):
        e.eye(name)


def c_standoff():
    h.check("B a case and a lid", len(b.solids()) == 2 and b.in_view() == {"Body1"}, (b.solids(), b.in_view()))
    e.sketch_on(0, 0, 2)
    e.circle(-30, 14, 6)
    e.dimension((-30, 14), (-40, 0), (-35, 5), 6)
    e.dimension((-34, 14), (0, 25), (-25, 20), 6)
    b.finish()
    b.key("e")
    h.settle()
    e.type_over("5\n")


def c_screw():
    b.key("h")
    h.settle()
    b.on_part(-34, 19, 7)
    h.settle()
    e.round_edge(3, 7, -34, 19)
    e.choose("Drill Point", "Flat")
    e.value("Diameter", "2.5")
    e.value("Depth", "4")
    e.ok()


def c_four():
    b.ribbon("Rectangular Pattern")
    h.settle()
    for name in ("Extrude 2", "Hole 1"):
        b.step(name)
        h.settle()
    e.pick("Direction")
    b.on_part(0, -27, 15)
    h.settle()
    e.value("Distance", "Board_L - 12")
    e.value("Quantity", "2", 2)
    e.value("Distance", "-(Board_W - 12)", 2)
    e.ok()


def d_slit():
    right("C four standoffs with holes", 80, 50, 2, 20, vents=False)
    e.sketch_on(0, -27, 5)
    b.key("r")
    h.settle()
    b.at(-20, 4)
    h.settle()
    b.type_text("2\t6\n")
    h.settle()
    b.end_tool()
    b.finish()
    b.key("e")
    h.settle()
    e.type_over("-Wall\n")


def d_five():
    b.ribbon("Rectangular Pattern")
    h.settle()
    b.step("Extrude 3")
    h.settle()
    e.pick("Direction")
    b.on_part(0, -27, 15)
    h.settle()
    e.value("Quantity", "5")
    e.value("Distance", "32")
    e.ok()


def e_bigger():
    right("D five vents", 80, 50, 2, 20)
    h.shot("case")
    e.menu("MODIFY", "Change Parameters")
    for name, size in (("Board_L", 100), ("Wall", 3), ("Height", 25)):
        e.parameter(name, size)
    b.button("OK")
    h.settle()


def f_follows():
    right("E everything follows the board", 100, 50, 3, 25)
    h.check("E 106 x 56 x 25", b.near(e.box().XLength, 106, 1e-3) and b.near(e.box().ZLength, 25, 1e-3), e.box())
    h.shot("bigger")
    e.back_and_on(3)
    e.save_close_open("pcb")


def f_same():
    right("F opened again: the same", 100, 50, 3, 25)
    e.eye("Body2")  # what is hidden is left out of the file
    b.export_stl("pcb")
    h.shot("end")


h.run(
    "replay_solid_pcb_case",
    [a_parameters, a_box, b_corners, b_hollow, b_lid, c_standoff, c_screw, c_four, d_slit, d_five, e_bigger,
     f_follows, f_same],
    paced_by="state",
)
