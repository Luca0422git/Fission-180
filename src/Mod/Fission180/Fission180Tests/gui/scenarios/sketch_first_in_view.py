# SPDX-License-Identifier: LGPL-2.1-or-later
"""The first sketch of an empty design, much larger than what the empty view shows. Real mouse
and keyboard, a new install's settings.

A  New design, Create Sketch on XY; zoomed out in the sketch, a rectangle 400 x 300 drawn; E:
   Extrude opens and the whole area is in the picture (FreeCAD puts the camera back where it
   was before the sketch: close to the origin, in the middle of the area).
B  Extrude's OK: the box is there. The view brought close to one corner, its sketch opened and
   finished: the camera stays where the person had put it.
C  A second new design, a rectangle of 2 x 2 drawn zoomed in; Finish Sketch: it can be seen,
   not a speck.
"""

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h

b.beginner()
s = b.s


def across():
    """The height of what the camera shows, in mm."""
    return float(h.view().getCameraNode().height.getValue())


def look(size):
    """The sketch seen from as far as shows `size` mm (what the wheel does in many turns)."""
    h.view().getCameraNode().height.setValue(size)
    h.settle()


def spots(points):
    """Where 3D points are drawn, as shares of the view's width and height."""
    w, hh = h.view().getSize()
    out = []
    for p in points:
        x, y = h.view().getPointOnViewport(b.V(*p))
        out.append((x / float(w), y / float(hh)))
    return out


def a_start():
    b.start("first-sketch")
    b.new_design()
    s["empty"] = across()
    b.plane("XY")


def a_draw():
    look(600)
    b.key("r")
    h.settle()
    b.draw((-200, -150), (200, 150))
    b.end_tool()
    b.key("e")
    h.settle()


def corners(x, y):
    return [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)]


def seen(tag, points):
    """The points are in the picture and fill a good part of it."""
    got = spots(points)
    h.shot("%s-seen" % tag)
    h.check(
        "%s the whole area is in the picture" % tag,
        all(0.0 < x < 1.0 and 0.0 < y < 1.0 for x, y in got),
        (s["empty"], across(), got),
    )
    wide = max(x for x, _y in got) - min(x for x, _y in got)
    tall = max(y for _x, y in got) - min(y for _x, y in got)
    h.check("%s ...and fills a good part of it" % tag, max(wide, tall) > 0.3, (wide, tall))


def a_seen():
    h.check("A Extrude is open", b.panel() is not None and b.panel().title == "Extrude", b.panel())
    seen("A", corners(200, 150))
    b.finish_with("20")


def b_made():
    h.check("B the box is made", len(b.solids()) == 1, b.solids())
    look(40)
    s["placed"] = h.view().getCamera()
    b.step("Sketch 1", twice=True)


b_made.done = lambda: h.in_sketch() is not None
b_made.done_what = "a double-click on its step opened the sketch"


def b_finish():
    b.finish()
    h.check("B the sketch is closed", h.in_sketch() is None, h.in_sketch())
    h.check("B the camera is where the person had put it", abs(across() - 40.0) < 0.5, across())


def c_draw():
    b.new_design()
    b.plane("XY")
    look(6)
    b.key("r")
    h.settle()
    b.draw((-1, -1), (1, 1))
    b.end_tool()
    b.finish()


def c_seen():
    h.check("C the sketch is closed", h.in_sketch() is None, h.in_sketch())
    seen("C", corners(1, 1))


h.run(
    "sketch_first_in_view",
    [a_start, a_draw, a_seen, b_made, b_finish, c_draw, c_seen],
    paced_by="state",
)
