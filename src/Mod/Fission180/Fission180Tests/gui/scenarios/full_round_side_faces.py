# SPDX-License-Identifier: LGPL-2.1-or-later
"""Full Round Fillet: the side faces picked by hand, real mouse and keyboard. The top of a post of
20 x 20 x 30 has two pairs of side faces; the ones found are not always the ones meant.

A  The top clicked: rounded between the pair found. Side Faces, then the other two walls: rounded the
   other way, as big. One wall clicked twice: taken back.
B  OK; opened again it keeps them. Undo, redo.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h

b.beginner()
s = b.s
ROUND = 20 * 20 * 30 - (200 - 50 * math.pi) * 20


def ridge():
    """"x" / "y": the way the round's highest line runs; None without one."""
    shape = e._bodies()[0].Shape
    round_ = [f for f in shape.Faces if f.Surface.TypeId == "Part::GeomCylinder"]
    if not round_:
        return None
    axis = round_[0].Surface.Axis
    return "x" if abs(axis.x) > 0.99 else "y" if abs(axis.y) > 0.99 else "?"


def a_post():
    b.start("post")
    b.new_design()
    b.plane("XY")
    e.menu("CREATE", "Center Rectangle")
    b.at(0, 0)
    h.settle()
    b.type_text("20\t20\n")
    h.settle()
    b.end_tool()
    b.finish()
    e.from_above()
    b.key("e")
    h.settle()
    e.type_over("30\n")
    e.from_above()


def a_round():
    e.menu("MODIFY", "Fillet")
    e.choose("Type", "Full Round Fillet")
    b.on_part(0, 0, 30)
    h.caught_up(b.panel())
    s["found"] = ridge()
    h.check("A rounded between two walls", s["found"] in ("x", "y") and b.near(b.volume(), ROUND, 0.01),
            (s["found"], b.volume(), ROUND))
    e.pick("Side Faces")
    h.check("A it says what to click", "two side faces" in b.said(), b.said())
    walls = {"x": [(10, 0, 10)], "y": [(0, -10, 10)]}[s["found"]]
    for _again in range(3):  # (picked, taken back, picked)
        b.on_part(*walls[0])
        h.settle()
    h.check("A one of two", e.row("Side Faces").text() == "1 of 2 picked", e.row("Side Faces").text())
    e.from_behind()
    b.on_part(*{"x": (-10, 0, 10), "y": (0, 10, 10)}[s["found"]])
    h.caught_up(b.panel())
    other = "y" if s["found"] == "x" else "x"
    h.check("A rounded the other way", ridge() == other and b.near(b.volume(), ROUND, 0.01), (ridge(), b.volume(), b.said()))
    h.shot("other")
    e.ok()


def b_again():
    other = "y" if s["found"] == "x" else "x"
    h.check("B kept", ridge() == other, ridge())
    e.edit("Fillet 1")
    h.check("B opened again: two selected", e.row("Side Faces").text() == "2 selected", b.said())
    e.ok()
    h.check("B still the other way", ridge() == other, ridge())
    e.back_and_on(1)
    b.say_nothing_wrong("B")


h.run("full_round_side_faces", [a_post, a_round, b_again], paced_by="state")
