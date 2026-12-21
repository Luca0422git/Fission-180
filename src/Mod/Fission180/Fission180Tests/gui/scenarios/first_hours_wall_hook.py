# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's wall hook, and the steps deleted that others need (hunt of 2026-12-21,
first-hours). Real mouse and keyboard, a new install's settings.

A  Two lines on YZ, their corner rounded 12 with the sketch's Fillet, a Pipe of 8 along them.
B  The wall plate on XZ, 5: it runs into the hook, so Extrude turned to Cut by itself. The
   extrude is edited: Join.
C  Two countersunk screw holes, all through.
D  Pipe 1 deleted: only the hook goes; the plate keeps both holes where they were (they swung
   out of the plate, or the deleted hook stayed in the part and nothing said why). Ctrl+Z,
   Ctrl+Y, Ctrl+Z, and once more.
E  The hook's sketch deleted: the hook stays as it was and its step is red and says why (it said
   nothing). Ctrl+Z.
F  The plate's sketch deleted: the plate goes, its steps are red with reasons. Ctrl+Z.
G  Everything in the plate's sketch deleted (Ctrl+A, Delete), Finish Sketch, Ctrl+Z twice at most:
   the same hook. Saved, closed, opened, exported.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

b.beginner()
s = b.s
PLATE = 20 * 60 * 5


def a_path():
    b.start("wall-hook")
    b.new_design()
    b.plane("YZ")
    b.key("l")
    h.settle()
    b.draw((0, 0), (30, 0), (30, 20))
    b.end_tool()
    si.menu_item("MODIFY", "Fillet")
    h.settle()
    b.at(30, 0)
    h.settle()
    b.type_text("12\n")
    h.settle()
    b.key("escape")
    h.settle()
    b.finish()


def a_pipe():
    si.menu_item("CREATE", "Pipe")
    h.settle()
    b.type_text("8")
    b.on_part(0, 10, 0)
    h.settle()
    b.finish_with()


def a_made():
    want = math.pi * 16 * (18 + math.pi / 2 * 12 + 8)
    h.check("A the hook", b.near(b.volume(), want, 0.01), (b.volume(), want))


def b_plate():
    b.plane("XZ")
    b.key("r")
    h.settle()
    b.draw((-10, -20), (10, 40))
    b.end_tool()
    b.finish()
    b.key("e")
    h.settle()
    b.finish_with("5")


def b_cut():
    h.check("B it cut the hook (as Fusion does into material)", b.volume() < 2100, b.volume())
    b.step("Extrude 1", twice=True)
    b.choice("Join")
    b.finish_with()


def c_first():
    h.check("B Edit Extrude > Join: a plate with the hook", b.volume() > PLATE, b.volume())
    b.key("h")
    h.settle()
    b.on_part(4, 0, 32)
    h.settle()
    b.choice("All")
    b.choice("Countersink")
    b.finish_with()


def c_second():
    s["one"] = b.volume()
    b.key("h")
    h.settle()
    b.on_part(4, 0, -14)
    h.settle()
    b.finish_with()


def d_delete():
    s["whole"] = b.volume()
    s["hole"] = s["one"] - s["whole"]
    h.check("C two holes of one size", s["hole"] > 90, s["hole"])
    for i in range(2):
        b.step("Pipe 1")
        b.key("delete")
        h.settle()
        gone("D deleted %d" % (i + 1))
        b.undo()
        whole("D Ctrl+Z %d" % (i + 1))
        b.redo()
        gone("D Ctrl+Y %d" % (i + 1))
        b.undo()
        whole("D Ctrl+Z again %d" % (i + 1))


def gone(where):
    h.check("%s: the plate alone, with both holes" % where, b.near(b.volume(), PLATE - 2 * s["hole"], 0.05),
            (b.volume(), PLATE - 2 * s["hole"]))
    b.say_nothing_wrong(where)


def whole(where):
    h.check("%s: the whole hook" % where, b.near(b.volume(), s["whole"], 0.01), (b.volume(), s["whole"]))
    b.say_nothing_wrong(where)


def e_path_deleted():
    b.step("Sketch 1")
    b.key("delete")


# FreeCAD writes the reasons of the steps it could not build to the Report view on purpose
e_path_deleted.known = True


def e_said():
    got = b.warnings()
    h.check("E the hook stays, its step says its path is gone",
            b.near(b.volume(), s["whole"], 0.01) and "path is gone" in got.get("Pipe 1", ""), (b.volume(), got))
    b.undo()
    whole("E Ctrl+Z")


def f_plate_deleted():
    b.step("Sketch 2")
    b.key("delete")


f_plate_deleted.known = True


def f_said():
    got = b.warnings()
    h.check("F the plate's steps say why", {"Extrude 1", "Hole 1", "Hole 2"} <= set(got), got)
    h.check("F no FreeCAD words", not any("AttachEngine" in t or "Exception" in t for t in got.values()), got)
    b.undo()
    whole("F Ctrl+Z")


def g_emptied():
    b.step("Sketch 2", twice=True)
    b.key("a", "ctrl")
    b.key("delete")
    h.settle()
    h.check("G the sketch is empty", h.in_sketch().GeometryCount == 0, h.in_sketch().GeometryCount)
    b.finish()


g_emptied.known = True


def g_back():
    b.undo()
    if not b.near(b.volume(), s["whole"], 0.01):
        b.undo()
    whole("G Ctrl+Z")
    b.save_as_new("hook")
    b.close_front()


g_back.known = True


def g_open():
    b.open_from_home("hook")


def g_same():
    whole("G opened again")
    b.export_stl("hook")
    h.shot("end")


h.run(
    "first_hours_wall_hook",
    [a_path, a_pipe, a_made, b_plate, b_cut, c_first, c_second, d_delete, e_path_deleted, e_said, f_plate_deleted,
     f_said, g_emptied, g_back, g_open, g_same],
    paced_by="state",
)
