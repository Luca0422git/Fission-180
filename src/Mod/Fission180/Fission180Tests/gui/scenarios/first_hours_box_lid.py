# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's box with a lid that fits (hunt of 2026-12-21, first-hours). Real mouse and
keyboard, a new install's settings.

A  A rectangle by eye; the side dimensioned first (40), then the top (60), then the bottom too:
   Fission says the size is already set and adds it as a driven one. 30 high, Shell 2.
B  A sketch on the 2 mm rim, a rectangle over the whole box, extruded 3: it joined the box.
   Ctrl+Z, again as a New Body: a lid.
C  The box hidden with its eye, the lid's underside: Offset 2.2 the wrong way (outside), Ctrl+Z,
   then -2.2: a minus puts it inside (it was refused with "more than 0"). 3 deep, joined to the
   lid.
D  The first sketch at the end: 40 becomes 50. Box, lid and lip follow: the lip still has 0.2 of
   air on every side. Ctrl+Z and Ctrl+Y: both bodies are where they were.
E  Saved, closed, opened, exported: one STL with both.
"""

import FreeCAD as App

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

b.beginner()
s = b.s


def corners():
    points = [p for _i, g in si.lines(h.in_sketch()) for p in (g.StartPoint, g.EndPoint)]
    return min(p.x for p in points), min(p.y for p in points), max(p.x for p in points), max(p.y for p in points)


def box():
    return next(o[2] for o in b.solids() if o[0] == "Body1")


def lid():
    return next(o for o in b.solids() if o[0] == "Body2")


def on_sketch(x, y, z):
    p = h.in_sketch().getGlobalPlacement().inverse().multVec(b.V(x, y, z))
    return p.x, p.y


def a_by_eye():
    b.start("box-lid")
    b.new_design()
    b.plane("XY")
    b.key("r")
    h.settle()
    b.draw((-13, -7), (22, 18))
    b.end_tool()


def a_sizes():
    for number, side in ((40, "right"), (60, "top"), (None, "bottom")):
        x0, y0, x1, y1 = corners()
        line, text = {
            "right": ((x1, (y0 + y1) / 2 + 3), (x1 + 12, (y0 + y1) / 2 + 3)),
            "top": (((x0 + x1) / 2 + 4, y1), ((x0 + x1) / 2 + 4, y1 + 12)),
            "bottom": (((x0 + x1) / 2 + 4, y0), ((x0 + x1) / 2 + 4, y0 - 12)),
        }[side]
        b.key("d")
        h.settle()
        b.at(*line)
        h.settle()
        b.at(*text)
        h.settle()
        if number:
            b.type_text("%d\n" % number)
            h.settle()
    h.check("A the third size is explained", "already set by the 60 mm dimension" in b.said(), b.said())
    b.end_tool()
    x0, y0, x1, y1 = corners()
    h.check("A 60 x 40", b.near(x1 - x0, 60) and b.near(y1 - y0, 40), (x0, y0, x1, y1))
    b.finish()
    b.key("e")
    h.settle()
    b.type_text("30\n")


def a_hollow():
    si.menu_item("MODIFY", "Shell")
    h.settle()
    c = box().Center
    b.on_part(c.x, c.y, 30)
    h.settle()
    b.type_text("2\n")


def b_lid_sketch():
    h.check("A the box", b.near(b.volume(), 72000 - 56 * 36 * 28), b.volume())
    b.ribbon("Create Sketch")
    h.settle()
    b.on_part(box().XMin + 1, box().Center.y, 30)
    h.settle()
    b.key("r")
    h.settle()
    b.draw(on_sketch(box().XMin, box().YMin, 30), on_sketch(box().XMax, box().YMax, 30))
    b.end_tool()
    b.finish()
    b.key("e")
    h.settle()
    b.type_text("3\n")


def b_joined():
    h.check("B it grew on the box (Join)", len(b.solids()) == 1, b.solids())
    b.undo()
    b.key("e")
    h.settle()
    b.choice("New Body")
    b.type_text("3\n")


def b_lid():
    h.check("B a lid of its own", len(b.solids()) == 2 and b.near(lid()[1], 60 * 40 * 3), b.solids())


def c_under():
    from fission180 import body_visibility

    body_visibility.show_body(App.ActiveDocument.getObject("Body"), False)  # (its eye)
    h.view().viewBottom()  # (the ViewCube's BOTTOM)
    h.settle()
    b.ribbon("Create Sketch")
    h.settle()
    b.on_part(box().Center.x + 5, box().Center.y + 5, 30)
    h.settle()


def offset(text):
    b.key("o")
    h.settle()
    b.at(*on_sketch(box().Center.x + 5, box().YMax, 30))
    h.settle()
    b.type_text(text + "\n")
    h.settle()


def width():
    lines = [g for _i, g in si.lines(h.in_sketch())]
    xs = [p.x for g in lines for p in (g.StartPoint, g.EndPoint)]
    return max(xs) - min(xs) if xs else None


def c_offset():
    offset("2.2")
    h.check("C 2.2 goes outside", b.near(width(), 64.4), width())
    b.undo()
    h.check("C Ctrl+Z takes it back", width() is None, width())
    offset("-2.2")
    h.check("C -2.2 goes inside", b.near(width(), 55.6), width())
    b.finish()
    b.key("e")
    h.settle()


def c_lip():
    if not b.panel().profiles or len(b.panel().profiles) != 1:
        b.close_tool()
        b.key("e")
        h.settle()
        b.on_part(box().Center.x + 5, box().Center.y + 5, 30)
        h.settle()
    h.check("C one area is picked", len(b.panel().profiles) == 1, b.said())
    b.type_text("3\n")


def c_made():
    h.check("C the lip hangs under the lid", b.near(lid()[1], 7200 + 55.6 * 35.6 * 3, 0.01) and b.near(lid()[2].ZMin, 27),
            lid())


def d_deeper():
    from fission180 import body_visibility

    body_visibility.show_body(App.ActiveDocument.getObject("Body"), True)
    h.fit()
    b.step("Sketch 1", twice=True)
    b.change_size(40, 50)
    b.finish()


def d_follows():
    h.check("D the box is 50 deep", b.near(box().YLength, 50), box())
    h.check("D the lid follows, lip and all", b.near(lid()[1], 9000 + 55.6 * 45.6 * 3, 0.01), lid())
    b.say_nothing_wrong("D")
    s["volume"] = b.volume()
    b.undo()
    h.check("D Ctrl+Z: 40 again, both in view", b.near(box().YLength, 40) and b.in_view() == {"Body1", "Body2"},
            (box(), b.in_view()))
    b.redo()
    h.check("D Ctrl+Y", b.near(b.volume(), s["volume"]) and b.in_view() == {"Body1", "Body2"}, b.in_view())
    b.save_as_new("box")
    b.close_front()


def e_open():
    b.open_from_home("box")


def e_same():
    h.check("E opened again", b.near(b.volume(), s["volume"]), b.volume())
    b.say_nothing_wrong("E")
    b.export_stl("box")
    h.shot("end")


h.run(
    "first_hours_box_lid",
    [a_by_eye, a_sizes, a_hollow, b_lid_sketch, b_joined, b_lid, c_under, c_offset, c_lip, c_made, d_deeper,
     d_follows, e_open, e_same],
    paced_by="state",
)
