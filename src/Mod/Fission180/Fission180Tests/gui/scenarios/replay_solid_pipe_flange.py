# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pipe flange exercise (sizes of a DN 50 PN 16 flange), real mouse and keyboard, a new
install's settings.

A  A disc of 165 x 18, a hub of 90 x 27 on it, a 50 hole all the way through,
   concentric with the hub (a click on its round edge; by eye it was 0.37 mm off).
B  One bolt hole of 18 at 62.5 from the middle, Circular Pattern about the hub: "4" typed over the
   view is the Quantity (it made an Angle pattern of 4 degrees: four holes in one spot).
C  A round of 5 at the hub's foot, a chamfer of 2 round the disc.
D  What the exercise does next: 8 bolts instead of 4, a hub of 96 (step 2 of the timeline).
E  Section Analysis on XZ; undo and redo; saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import x_input as x

b.beginner()
s = b.s
PI = math.pi
BARE = PI * (82.5**2 * 18 + 45**2 * 27 - 25**2 * 45)
BOLT = PI * 81 * 18
AT = (math.cos(-0.8), math.sin(-0.8))  # (the side that faces the viewer, between two holes)


def foot(radius, r=5.0):
    """What a round of r adds at the foot of a hub of this radius (Pappus)."""
    out = r - r * (10 - 3 * PI) / (12 - 3 * PI)  # the corner piece's centre, from the round's centre
    return (1 - PI / 4) * r * r * 2 * PI * (radius + r - out)


CHAMFER = PI * (82.5**2 * 2 - 2 / 3.0 * (82.5**2 + 82.5 * 80.5 + 80.5**2))


def a_disc():
    b.start("flange")
    b.new_design()
    b.plane("XY")
    e.circle(0, 0, 165)
    b.finish()
    b.key("e")
    h.settle()
    b.finish_with("18")


def a_hub():
    e.sketch_on(-60, -20, 18)
    e.circle(0, 0, 90)
    b.finish()
    b.key("e")
    h.settle()
    h.check("A the circle alone is picked", len(b.panel().profiles) == 1, b.said())
    b.finish_with("27")


def a_bore():
    b.ribbon("Hole")
    h.settle()
    b.on_part(5, -5, 45)
    h.settle()
    e.round_edge(45, 45)
    h.check("A the bore is concentric with the hub", e.row("Reference").text() == "Concentric", b.said())
    e.value("Diameter", "50")
    e.choose("Extents", "All")
    e.ok()


def b_bolt():
    h.check("A disc, hub and bore", b.near(b.volume(), BARE, 0.01), (b.volume(), BARE))
    e.sketch_on(-60, -20, 18)
    e.circle(62.5, 0, 18)
    e.dimension((62.5, 9), (0, 0), (30, -65), "62.5")
    b.finish()
    b.key("e")
    h.settle()
    b.finish_with("-18")


def b_pattern():
    e.menu("CREATE", "Circular Pattern")
    b.step("Extrude 3")
    h.settle()
    e.pick("Axis")
    b.on_part(45 * AT[0], 45 * AT[1], 35)
    h.settle()
    e.type_over("4\n")


def b_four():
    h.check("B typed 4: four bolt holes round the hub", b.near(b.volume(), BARE - 4 * BOLT, 0.01),
            (b.volume(), BARE - 4 * BOLT))


def edge(radius, z, size, tool):
    tool()
    h.settle()
    spot = h.screen_point(b.V(radius * AT[0], radius * AT[1], z))
    spot.setY(spot.y() - 1)  # (the circle is drawn in short straight pieces, inside itself)
    x.click(spot)
    h.settle()
    b.finish_with(size)


def c_round():
    edge(45, 18, "5", lambda: b.key("f"))
    h.check("C the round at the hub's foot", b.near(b.volume(), BARE - 4 * BOLT + foot(45), 0.05),
            (b.volume(), BARE - 4 * BOLT + foot(45)))
    edge(82.5, 18, "2", lambda: e.menu("MODIFY", "Chamfer"))


def d_eight():
    want = BARE - 4 * BOLT + foot(45) - CHAMFER
    h.check("C the chamfer", b.near(b.volume(), want, 0.05), (b.volume(), want))
    b.step("Circular Pattern 1", twice=True)
    h.settle()
    h.check("D the pattern opens with what it was given", e.row("Quantity").value() == 4, b.said())
    e.type_over("8\n")


def d_hub():
    want = BARE - 8 * BOLT + foot(45) - CHAMFER
    h.check("D eight bolts, round and chamfer kept", b.near(b.volume(), want, 0.05), (b.volume(), want))
    b.step("Sketch 2", twice=True)
    b.change_size(90, 96)
    b.finish()


def e_cut():
    want = BARE + PI * (48**2 - 45**2) * 27 - 8 * BOLT + foot(48) - CHAMFER
    h.check("D a hub of 96: everything after it follows", b.near(b.volume(), want, 0.05), (b.volume(), want))
    b.say_nothing_wrong("D")
    e.section("XZ")
    h.check("E half of it stays in view", b.near(e.kept_by_section() / b.volume(), 0.5, 1e-4),
            (e.kept_by_section(), b.volume()))
    h.shot("section")
    e.ok()


def e_undo():
    e.back_and_on(5)


def e_file():
    s["volume"] = b.volume()
    b.save_as_new("flange")
    b.close_front()
    b.open_from_home("flange")


def e_same():
    h.check("E opened again: the same flange", b.near(b.volume(), s["volume"], 0.01), b.volume())
    b.say_nothing_wrong("E")
    b.export_stl("flange")
    h.shot("end")


h.run(
    "replay_solid_pipe_flange",
    [a_disc, a_hub, a_bore, b_bolt, b_pattern, b_four, c_round, d_eight, d_hub, e_cut, e_undo, e_file, e_same],
    paced_by="state",
)
