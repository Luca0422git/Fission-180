# SPDX-License-Identifier: LGPL-2.1-or-later
"""The box with a hinged lid, real mouse and keyboard, a new install's settings.

A  A box of 80 x 50 x 25, shelled. The lid: a sketch on the rim, both its areas clicked (the rim and
   the opening inside it: the opening could not be picked), New Body, 3 thick.
B  The hinge: a circle on the side; with the lid hidden 20 of it joined to the box, mirrored; with
   the box hidden the same area again, from an Offset, joined to the lid.
C  Combine cuts the lid free of the box's hinge (Keep Tools); one Hole through all three, concentric
   (it drilled the box's half and stopped at the lid's, without a word).
D  The exercise goes on: the box 100 long (step 1), the lid's hinge longer to fit.
E  Undo, redo; saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl

b.beginner()
s = b.s
PI = math.pi
# the hinge: a circle of 8 whose middle is 3 behind the back wall and level with the rim. The part
# of it in front of the back of the box (half below the rim, inside the wall; half above, in the lid)
SLIVER = (16 * math.acos(0.75) - 3 * math.sqrt(7)) / 2
AREA = 16 * PI - SLIVER  # what is clicked: the circle without the half in the side face
PIN = PI * 1.5**2


def right(name, length, middle):
    """Box and lid by hand, with hinges of 20, `middle` and 20."""
    box = length * 50 * 25 - (length - 4) * 46 * 23 + 40 * (AREA - PIN)
    lid = length * 50 * 3 + middle * (AREA - SLIVER - PIN) - 40 * SLIVER
    got = [o[1] for o in b.solids()]
    h.check(name, len(got) == 2 and b.near(got[0], box, 0.01) and b.near(got[1], lid, 0.01), (got, box, lid))
    b.say_nothing_wrong(name)


def a_box():
    b.start("hinge")
    b.new_design()
    b.plane("XY")
    e.zoom_out((-60, -40), (60, 40))
    e.menu("CREATE", "Center Rectangle")
    b.at(0, 0)
    h.settle()
    b.type_text("80\t50\n")
    h.settle()
    b.end_tool()
    b.finish()
    e.from_above()
    b.key("e")
    h.settle()
    e.type_over("25\n")


def a_shell():
    e.menu("MODIFY", "Shell")
    b.on_part(0, 0, 25)
    h.settle()
    e.type_over("2\n")


def a_lid():
    h.check("A the open box", b.near(b.volume(), 19592, 0.01), b.volume())
    e.sketch_on(39, 0, 25)
    b.finish()
    b.key("e")
    h.settle()
    b.on_part(39, 0, 25)
    h.settle()
    b.on_part(5, -5, 25)
    h.settle()
    h.check("A the rim and the opening are picked", e.row("Profiles").text() == "2 selected", b.said())
    e.choose("Operation", "New Body")
    e.type_over("3\n")


def b_circle():
    h.check("A the lid is a full plate", [round(o[1], 2) for o in b.solids()] == [19592, 12000], b.solids())
    e.sketch_on(40, 0, 10)
    e.circle(28, 26, 8)
    e.dimension((28, 26), (0, 0), (12, -8), 28)
    e.dimension((28, 26), (0, 0), (40, 12), 25)
    b.finish()


def b_ends():
    e.eye("Body2")
    e.from_behind()
    b.key("e")
    h.settle()
    b.on_part(40, 30, 25)
    h.settle()
    e.type_over("-20\n")
    b.ribbon("Mirror")
    h.settle()
    b.step("Extrude 3")
    h.settle()
    e.pick("Mirror Plane")
    pl.pick_in_browser("YZ_Plane")
    h.settle()
    e.ok()


def b_middle():
    h.check("B two hinge parts on the box, the hidden lid left alone",
            [round(o[1], 2) for o in b.solids()] == [round(19592 + 40 * AREA, 2), 12000], b.solids())
    for name in ("Body1", "Body2", "Sketch 3"):
        e.eye(name)
    b.key("e")
    h.settle()
    b.on_part(40, 30, 25)
    h.settle()
    e.choose("Start", "Offset")
    e.value("Offset", "-20.5")
    e.value("Distance", "-39")
    e.choose("Operation", "Join")
    e.ok()
    e.eye("Body1")


def c_free():
    h.check("B the middle one on the lid", len(b.solids()) == 2
            and b.near(b.solids()[1][1], 12000 + 39 * (AREA - SLIVER), 0.01), b.solids())
    e.from_above()
    e.menu("MODIFY", "Combine")
    b.on_part(0, 0, 28)
    h.settle()
    b.on_part(0, -25, 10)
    h.settle()
    e.choose("Operation", "Cut")
    e.tick("Keep Tools")
    e.ok()


def c_pin():
    b.key("h")
    h.settle()
    b.on_part(40, 28.5, 25)
    h.settle()
    e.on_edge(40, 28 + 4 * math.cos(0.3), 25 + 4 * math.sin(0.3))
    h.check("C the hole is in the middle of the hinge", e.row("Reference").text() == "Concentric",
            (e.row("Reference").text(), b.said()))
    e.choose("Extents", "All")
    e.value("Diameter", "3")
    h.check("C it cuts the box and the lid", "Bodies to Cut" in b.said() and "Body2" in b.said(), b.said())
    h.shot("pin")
    e.ok()


def d_longer():
    right("C a box and a lid with a pin hole through both", 80, 39)
    h.shot("hinge")
    e.edit("Sketch 1")
    b.change_size(80, 100)
    b.finish()


def d_fits():
    e.edit("Extrude 4")
    e.value("Distance", "-59")
    e.ok()


def e_undo():
    right("D 100 long, the hinge fits again", 100, 59)
    e.back_and_on(3)
    e.save_close_open("hinge")


def e_same():
    right("E opened again: the same", 100, 59)
    b.export_stl("hinge")
    h.shot("end")


h.run(
    "replay_solid_hinged_box",
    [a_box, a_shell, a_lid, b_circle, b_ends, b_middle, c_free, c_pin, d_longer, d_fits, e_undo, e_same],
    paced_by="state",
)
