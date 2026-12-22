# SPDX-License-Identifier: LGPL-2.1-or-later
"""The wrench exercise, real mouse and keyboard, a new install's settings.

A  Two circles (40 and 30, 120 apart), two level lines, a hexagon of 19 across its flats typed as
   "9.5 Tab 6 Tab 30": radius, sides, angle. Three areas extruded 8.
B  A slot of 50 x 10 on the handle, 2 deep; Midplane between top and bottom; Mirror of the slot.
C  The open jaw: a rectangle over the head's edge; Extrude takes both its areas; cut through.
D  The exercise goes on: 10 thick (step 2 of the timeline): the plane and the mirrored slot follow;
   a 17 mm hexagon; a round of 5 where the handle meets the heads.
E  Undo, redo, saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import x_input as x

b.beginner()
s = b.s
PI = math.pi


def segment(r, half):
    """The area of a circle's part beyond a chord of half length `half`."""
    a = math.asin(half / r)
    return r * r * a - half * math.sqrt(r * r - half * half)


def outline(flats):
    """The wrench seen from above: heads of 20 and 15, a handle 20 wide between them."""
    handle = 20 * 120
    # the handle from centre to centre, less what lies in the heads already
    in_big = 20 * math.sqrt(300) + segment(20, 10)
    in_small = 20 * math.sqrt(125) + segment(15, 10)
    return PI * 400 + PI * 225 + handle - in_big - in_small - 2 * math.sqrt(3) * (flats / 2) ** 2


SLOT = 50 * 10 + PI * 25
JAW = 2 * (10 * math.sqrt(300) / 2 + 200 * math.asin(0.5))


def a_shape():
    b.start("wrench")
    b.new_design()
    b.plane("XY")
    e.zoom_out((-30, -20), (150, 20))
    e.circle(0, 0, 40)
    e.circle(120, 0, 30)
    for py in (10, -10):
        b.key("l")
        h.settle()
        b.at(0, py)
        h.settle()
        b.at(120, py)
        h.settle()
        b.end_tool()


def a_hexagon():
    e.menu("CREATE", "Circumscribed Polygon")
    b.at(120, 0)
    h.settle()
    b.type_text("9.5\t6\t30\n")
    h.settle()
    b.end_tool()
    sides = [g for _i, g in si.lines(h.in_sketch())][2:]
    level = [g for g in sides if b.near(g.StartPoint.y, g.EndPoint.y, 1e-6)]
    h.check("A a hexagon, turned by 30 degrees, 19 across", len(sides) == 6 and len(level) == 2 and b.near(
        abs(level[0].StartPoint.y - level[1].StartPoint.y), 19, 1e-6), sides)
    b.finish()


def a_solid():
    b.key("f6")
    h.settle()
    x.wheel(-3, h.screen_point(b.V(0, 0, 0)))  # (smaller: clear of the dialog on the right)
    h.settle()
    b.key("e")
    h.settle()
    for spot in ((-15, 0), (60, 0), (120, 13)):
        b.on_part(spot[0], spot[1], 0)
        h.settle()
    b.finish_with("8")


def b_slot():
    h.check("A the wrench", b.near(b.volume(), outline(19) * 8, 0.01), (b.volume(), outline(19) * 8))
    b.key("f6")
    h.settle()
    e.sketch_on(60, 0, 8)
    e.menu("CREATE", "Center to Center Slot")
    b.at(40, 0)
    h.settle()
    b.at(90, 0)
    h.settle()
    b.type_text("10\n")
    h.settle()
    b.end_tool()
    b.finish()
    b.key("e")
    h.settle()
    b.finish_with("-2")


def b_plane():
    want = outline(19) * 8 - SLOT * 2
    h.check("B the slot", b.near(b.volume(), want, 0.01), (b.volume(), want))
    e.menu("CONSTRUCT", "Midplane")
    b.on_part(-12, 0, 8)
    h.settle()
    e.from_below()
    b.on_part(-12, 0, 0)
    h.settle()
    e.ok()
    e.from_above()


def b_mirror():
    e.menu("CREATE", "Mirror")
    b.step("Extrude 2")
    h.settle()
    e.pick("Mirror Plane")
    b.on_part(0, -21.5, 4)
    h.settle()
    h.check("B the plane is taken", e.row("Mirror Plane").text() == "Plane 1", b.said())
    e.ok()
    e.eye("Plane 1")


def c_jaw():
    want = outline(19) * 8 - SLOT * 4
    h.check("B the slot on both sides", b.near(b.volume(), want, 0.01), (b.volume(), want))
    e.sketch_on(-12, 0, 8)
    b.key("r")
    h.settle()
    b.at(-30, -10)
    h.settle()
    b.at(0, 10)
    h.settle()
    b.end_tool()
    b.finish()
    b.key("e")
    h.settle()
    h.check("C what was drawn is picked, both areas", len(b.panel().profiles) == 2, b.said())
    e.choose("Extent Type", "All")
    e.choose("Operation", "Cut")
    b.button("Flip")
    h.settle()
    e.ok()


def d_thicker():
    want = outline(19) * 8 - SLOT * 4 - JAW * 8
    h.check("C the jaw is open", b.near(b.volume(), want, 0.01), (b.volume(), want))
    e.edit("Extrude 1")
    e.value("Distance", "10")
    e.ok()


def d_smaller():
    want = (outline(19) - JAW) * 10 - SLOT * 4
    h.check("D 10 thick: jaw through, slots 2 deep on both sides", b.near(b.volume(), want, 0.01),
            (b.volume(), want))
    e.edit("Sketch 1")
    b.change_size(9.5, 8.5)
    b.finish()


def d_rounds():
    want = (outline(17) - JAW) * 10 - SLOT * 4
    h.check("D a 17 mm hexagon", b.near(b.volume(), want, 0.01), (b.volume(), want))
    b.say_nothing_wrong("D")
    s["sharp"] = b.volume()
    b.key("f6")
    h.settle()
    b.key("f")
    h.settle()
    b.on_part(math.sqrt(300), -10, 5)
    h.settle()
    b.on_part(120 - math.sqrt(125), -10, 5)
    h.settle()
    b.finish_with("5")


def e_undo():
    h.check("D two rounds fill the corners", 20 < b.volume() - s["sharp"] < 200, b.volume() - s["sharp"])
    e.back_and_on(4)
    s["volume"] = b.volume()
    b.save_as_new("wrench")
    b.close_front()


def e_open():
    b.open_from_home("wrench")


def e_same():
    h.check("E opened again: the same", b.near(b.volume(), s["volume"], 0.01), (b.volume(), s["volume"]))
    b.say_nothing_wrong("E")
    b.export_stl("wrench")
    h.shot("end")


h.run(
    "replay_solid_wrench",
    [a_shape, a_hexagon, a_solid, b_slot, b_plane, b_mirror, c_jaw, d_thicker, d_smaller, d_rounds, e_undo,
     e_open, e_same],
    paced_by="state",
)
