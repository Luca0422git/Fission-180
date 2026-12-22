# SPDX-License-Identifier: LGPL-2.1-or-later
"""The bottle with a threaded cap, real mouse and keyboard, a new install's settings.

A  The half drawn as one chain of lines on XZ, Revolve, a round of 8 on the shoulder, Shell 2 open
   at the top.
B  The cap: a circle of 28 on the bottle's rim, 3 up as a New Body. The bottle hidden with its
   eye; on the cap's underside a circle on its rim (28) and one of 17.5. The ring between them is
   clicked and pulled 14 down (the click took the whole face: a cap without its hole).
C  Thread, Modeled: M20x2.5 inside the cap and on the neck.
D  Interference of cap and bottle; Section Analysis; the shoulder's round changed to 12.
E  Undo, redo; saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h

b.beginner()
s = b.s
PI = math.pi


def of(label):
    return next((o[1] for o in b.solids() if o[0] == label), 0.0)


def a_half():
    b.start("bottle")
    b.new_design()
    b.plane("XZ")
    e.zoom_out((-40, -5), (40, 170))
    b.key("l")
    h.settle()
    b.draw((0, 0), (30, 0), (30, 90), (10, 120), (10, 140), (0, 140), (0, 0))
    b.end_tool()
    b.finish()


def a_turned():
    e.menu("CREATE", "Revolve")
    b.on_part(0, 0, 70)
    h.settle()
    e.ok()
    e.from_above()


def a_round():
    want = PI * (900 * 90 + 10 * (900 + 300 + 100) + 100 * 20)
    h.check("A the bottle's body", b.near(b.volume(), want, 0.01), (b.volume(), want))
    b.key("f")
    h.settle()
    e.round_edge(30, 90)
    b.finish_with("8")


def a_hollow():
    e.menu("MODIFY", "Shell")
    b.on_part(0, 0, 140)
    h.settle()
    b.finish_with("2")


def b_lid():
    # the walls' area times 2, about: cylinder, cone, neck, floor
    want = 2 * (PI * 58 * 90 + PI * 38 * math.hypot(20, 30) + PI * 18 * 20 + PI * 900)
    h.check("A a wall of 2", b.near(b.volume() / want, 1, 0.03), (b.volume(), want))
    e.sketch_on(-6.3, 6.3, 140)
    e.circle(0, 0, 28)
    b.finish()
    b.key("e")
    h.settle()
    e.choose("Operation", "New Body")
    b.finish_with("3")


def b_under():
    h.check("B the lid is a body of its own", b.near(of("Body2"), PI * 196 * 3, 0.01), b.solids())
    e.eye("Body1")
    e.from_below()
    e.sketch_on(3, 3, 140)
    e.circle(0, 0, 28)
    e.circle(0, 0, 17.5)
    b.finish()


def b_ring():
    e.from_below()
    b.key("e")
    h.settle()
    b.on_part(8, 8, 140)
    h.settle()
    picked = [(o.Label, sub) for o, sub in b.panel().profiles]
    h.check("B the ring is a profile of the sketch", len(picked) == 1 and picked[0][1].startswith("InternalFace"), picked)
    b.finish_with("14")


def c_inside():
    want = PI * (196 * 17 - 8.75**2 * 14)
    h.check("B the cap has its hole", b.near(of("Body2"), want, 0.01), (of("Body2"), want))
    e.menu("CREATE", "Thread")
    side = 8.75 / math.sqrt(2)
    b.on_part(-side, side, 127.5)
    h.settle()
    h.check("C it knows a hole", "Inside thread" in b.said(), b.said())
    e.choose("Size", "20")
    e.tick("Modeled")
    e.ok()


def c_outside():
    s["cap"] = of("Body2")
    h.check("C the cap is threaded", s["cap"] < PI * (196 * 17 - 8.75**2 * 14) - 300, s["cap"])
    e.eye("Body2")
    e.eye("Body1")
    e.from_above()
    s["plain"] = of("Body1")
    e.menu("CREATE", "Thread")
    b.on_part(10 * math.cos(-0.8), 10 * math.sin(-0.8), 133)
    h.settle()
    h.check("C the neck is an M20", e.row("Designation").currentText() == "M20x2.5", b.said())
    e.tick("Modeled")
    e.ok()


def d_both():
    h.check("C the neck is threaded", 500 < s["plain"] - of("Body1") < 1500, (s["plain"], of("Body1")))
    e.eye("Body2")
    h.check("D both in view", b.in_view() == {"Body1", "Body2"}, b.in_view())
    e.menu("INSPECT", "Interference")
    b.on_part(25, -25, 40)
    h.settle()
    b.on_part(10, -10, 135)
    h.settle()
    b.button("Compute")
    h.settle()
    h.check("D Interference gives an answer", "interference" in b.said().lower(), b.said())
    b.button("OK")
    h.settle()


def d_section():
    e.section("XZ")
    kept = e.kept_by_section()
    h.check("D the section shows half of both", b.near(kept / b.volume(), 0.5, 0.01), (kept, b.volume()))
    h.shot("section")
    e.ok()
    e.eye("Section1")


def d_rounder():
    s["before"] = b.volume()
    e.edit("Fillet 1")
    e.value("Radius", "12")
    e.ok()


def e_undo():
    h.check("D a round of 12: less wall, cap and threads kept", 0 < s["before"] - b.volume() < 600
            and b.near(of("Body2"), s["cap"], 0.01), (s["before"], b.volume(), of("Body2")))
    b.say_nothing_wrong("D")
    e.back_and_on(2)
    s["volume"] = b.volume()
    b.save_as_new("bottle")
    b.close_front()


def e_open():
    b.open_from_home("bottle")


def e_same():
    h.check("E opened again: the same", b.near(b.volume(), s["volume"], 0.05), (b.volume(), s["volume"]))
    b.say_nothing_wrong("E")
    b.export_stl("bottle")
    h.shot("end")


h.run(
    "replay_solid_bottle_and_cap",
    [a_half, a_turned, a_round, a_hollow, b_lid, b_under, b_ring, c_inside, c_outside, d_both, d_section,
     d_rounder, e_undo, e_open, e_same],
    paced_by="state",
)
