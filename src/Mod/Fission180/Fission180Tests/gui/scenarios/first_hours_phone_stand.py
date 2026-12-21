# SPDX-License-Identifier: LGPL-2.1-or-later
"""A beginner's phone stand: the side drawn with lines, not closed (hunt of 2026-12-21,
first-hours). Real mouse and keyboard, a new install's settings.

A  XZ, L, six lines of the side, Esc: 10 mm are missing at the back. Finish Sketch: the sketch
   can still be seen (its lines are blue, not FreeCAD's near-black on the dark view); the
   file's own LineColor is untouched and Undo has nothing new.
B  E: Extrude says the shape in Sketch 1 is not closed, how far its ends are apart and what to
   do; OK and a number typed keep saying it. Revolve and Press Pull say it too.
C  The sketch opened again from the timeline, the missing line drawn, Finish Sketch, E, 50:
   the stand.
D  A round between foot and back (F, the inside edge, 5); then the first sketch again: a
   dimension on the front edge (D), 10 becomes 15: the round follows. Ctrl+Z five times and Ctrl+Y five times: the same stand.
E  Saved, closed, opened, exported.
"""

import FreeCAD as App

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

b.beginner()
s = b.s
SIDE = ((0, 0), (80, 0), (80, 10), (20, 10), (40, 70), (30, 70), (0, 10))


def drawn_colour(sketch):
    """The colour the sketch's lines are really drawn with (Coin's material)."""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setName("LineMaterial")
    search.setSearchingAll(True)
    search.apply(sketch.ViewObject.RootNode)
    return tuple(round(c, 2) for c in search.getPath().getTail().diffuseColor.getValues()[0].getValue())


def a_open_shape():
    b.start("phone-stand")
    b.new_design()
    b.plane("XZ")
    b.key("l")
    h.settle()
    b.draw(*SIDE)
    b.key("escape")
    h.settle()
    b.key("escape")
    h.settle()
    b.button("Finish Sketch")


def a_seen():
    sketch = App.ActiveDocument.getObject("Sketch")
    colour = drawn_colour(sketch)
    h.check("A the sketch's lines can be seen on the dark view", max(colour) > 0.6, colour)
    h.check("A its own LineColor is FreeCAD's still", max(sketch.ViewObject.LineColor[:3]) < 0.3,
            sketch.ViewObject.LineColor)
    h.shot("open-shape")


def says_open(where):
    text = b.said()
    h.check("B %s says the shape is open and what to do" % where,
            "The shape in Sketch 1 is not closed: its two ends are 10 mm apart" in text
            and "Double-click Sketch 1 in the timeline" in text, text)


def escape():
    for _i in range(3):
        if b.panel() is None:
            return
        b.key("escape")
        h.settle()
    h.check("Esc closes the dialog", b.panel() is None, b.panel())


def b_extrude():
    b.key("e")
    h.settle()
    says_open("Extrude")
    b.button("OK")
    h.settle()
    says_open("Extrude after OK")
    b.type_text("50")
    h.settle()
    says_open("Extrude after a number")
    escape()


def b_others():
    si.menu_item("CREATE", "Revolve")
    h.settle()
    says_open("Revolve")
    escape()
    b.key("q")
    h.settle()
    says_open("Press Pull")
    escape()


def c_close_it():
    b.step("Sketch 1", twice=True)
    h.check("C the sketch is open again", h.in_sketch() is not None)
    b.key("l")
    h.settle()
    b.draw(SIDE[-1], SIDE[0])
    b.key("escape")
    h.settle()
    b.button("Finish Sketch")
    b.key("e")
    h.settle()
    h.check("C the shape is picked, by the name the timeline shows", "1 profile of Sketch 1" in b.said(), b.said())
    b.type_text("50\n")


def c_made():
    # 80 x 10 foot + the back between (0,10) (20,10) (40,70) (30,70): 15 x 60; times 50
    h.check("C the stand", b.near(b.volume(), 50 * (800 + 900)), b.volume())


def d_round():
    from Fission180Tests.gui import x_input as x

    edge = h.screen_point(b.V(20, -25 if b.solids()[0][2].YMin < -1 else 25, 10))
    x.click(edge)
    h.settle()
    b.key("f")
    h.settle()
    b.type_text("5\n")


def d_rounded():
    s["rounded"] = b.volume()
    h.check("D a round between foot and back", 0 < s["rounded"] - 85000 < 1000 and not b.broken(),
            (s["rounded"], b.titles()))


def d_thicker():
    b.step("Sketch 1", twice=True)
    b.key("d")
    h.settle()
    b.at(80, 5)
    h.settle()
    b.at(70, 5)  # (the free space beside it lies under the Sketch Palette)
    h.settle()
    b.type_text("15\n")
    h.settle()
    b.key("escape")
    b.key("escape")
    h.settle()
    b.button("Finish Sketch")


def d_followed():
    s["thicker"] = b.volume()
    h.check("D the foot is thicker, the round is still there, nothing in error",
            s["thicker"] > s["rounded"] + 5000 and not b.broken(), (s["thicker"], b.broken()))
    b.undo(5)
    h.check("D five steps back: nothing in error", not b.broken(), b.broken())
    b.redo(5)
    h.check("D five steps on: the same stand", b.near(b.volume(), s["thicker"]) and not b.broken(),
            (b.volume(), s["thicker"], b.broken()))


def e_save():
    b.save_as_new("phone stand")
    b.close_front()


def e_open():
    b.open_from_home("phone stand")


def e_same():
    h.check("E opened again: the same stand", b.near(b.volume(), s["thicker"]) and not b.broken(),
            (b.volume(), b.broken()))
    b.export_stl("phone stand")
    h.shot("end")


h.run(
    "first_hours_phone_stand",
    [a_open_shape, a_seen, b_extrude, b_others, c_close_it, c_made, d_round, d_rounded, d_thicker, d_followed,
     e_save, e_open, e_same],
    paced_by="state",
)
