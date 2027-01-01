# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hole > From Sketch at sketch points that lie on the part's own corner, on its edge and in the middle of its face, only
real input: a click on each of them takes the point. (The part's corner and edge lie in the same place, lit up first and
are nothing to drill at, so the click did nothing and the hole was missing without a word: random part 1000021 of seed 23,
2027-01-01.)

A 40 x 30 x 10 box, through holes of 4 mm: the one on the corner takes a quarter of a hole, the one on the edge a half."""

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps as hs

V = App.Vector
CORNER, EDGE, MIDDLE = V(40, 0, 10), V(15, 0, 10), V(20, 15, 10)
TAKEN = {"corner": 0.25, "edge": 0.5, "middle": 1.0}


def sketch_on_top():
    h.fit()
    h.ribbon("Create Sketch")


def click_top():
    h.click(V(30, 20, 10))


def draw():
    sk = h.in_sketch()
    h.check("sketch open on the top face", sk is not None)
    if sk is not None:
        for p in (CORNER, EDGE, MIDDLE):
            x, y = h.to_sketch(sk, p)
            sk.addGeometry(Part.Point(V(x, y, 0)))
        App.ActiveDocument.recompute()


def finish():
    h.ribbon("Finish Sketch")


def ribbon_hole():
    h.fit()
    Gui.Selection.clearSelection()
    h.ribbon("Hole")


def from_sketch():
    p = hs.hole_panel()
    h.check("Hole dialog open", p is not None)
    if p:
        b.choose(p.placement, "From Sketch (Multiple Holes)")
        b.choose(p.extent, "All")
        hs.type_into(p.diameter.widget, "4")


def click(point, element=""):
    """Click the sketch's point; element: where the part's own corner lights up over it, a few pixels beside."""

    def clicks():
        beside = part_over(point, element) if element else (0, 0)
        h.check("the part's own corner lies over the point there", beside is not None)
        h.click(point, nudge=beside)

    clicks.__name__ = "click_%g_%g" % (point.x, point.y)
    return clicks


def part_over(point, element):
    """(pixels to the right, and down) from the point to where the part's own element is what the pointer meets."""
    spot, gl = h.screen_point(point), h.gl_widget()
    ratio = gl.devicePixelRatioF()
    for dx, dy in sorted(((i, j) for i in range(-6, 7) for j in range(-6, 7)), key=lambda d: d[0] ** 2 + d[1] ** 2):
        info = h.view().getObjectInfo((int((spot.x() + dx) * ratio), int((gl.height() - spot.y() - dy) * ratio)))
        if info and str(info.get("Component", "")).startswith(element) and "Sketch" not in info["Object"]:
            return dx, dy
    return None


def count(*taken):
    def counted():
        p = hs.hole_panel()
        made = len(hs.centres_all(p.target)) if p and p.target is not None else 0
        h.check("holes at the %s" % " and the ".join(taken), made == len(taken), (made, hs.message(p) if p else None))
        want = hs.BOX - sum(TAKEN[name] for name in taken) * hs.cylinder(4, 10)
        h.check("the part has just these holes", hs.close(h.solid_volume(), want), (h.solid_volume(), want))

    counted.__name__ = "count_%s" % "_".join(taken)
    return counted


def around(k):
    """One more click near the corner, k spots round it: each takes the hole away or puts it back."""

    def clicked():
        spots = [d for d in RING if lights(CORNER, d, "Vertex")]
        h.check("the corner lights up around its spot", len(spots) > k, spots)
        p = hs.hole_panel()
        s["before"] = len(hs.centres_all(p.target))
        s["at"] = spots[k % len(spots)] if spots else (0, 0)
        h.click(CORNER, nudge=s["at"])

    def counted():
        p = hs.hole_panel()
        made = len(hs.centres_all(p.target))
        h.check("a click %s pixels beside the corner counts" % (s["at"],), made == (5 - s["before"]), (s["before"], made))

    clicked.__name__, counted.__name__ = "around_%d" % k, "around_%d_counted" % k
    return clicked, counted


def lights(point, beside, element):
    spot, gl = h.screen_point(point), h.gl_widget()
    ratio = gl.devicePixelRatioF()
    at = (int((spot.x() + beside[0]) * ratio), int((gl.height() - spot.y() - beside[1]) * ratio))
    info = h.view().getObjectInfo(at)
    return bool(info) and str(info.get("Component", "")).startswith(element)


RING = [(0, 0), (4, 0), (0, 4), (-4, 0), (0, -4), (3, 3), (-3, 3), (3, -3), (-3, -3), (2, 4), (-2, 4), (2, -4), (-2, -4)]
s = {}


def ok():
    h.task_button("OK")


def after_ok():
    want = hs.BOX - sum(TAKEN.values()) * hs.cylinder(4, 10)
    h.check("all three stay after OK", hs.close(h.solid_volume(), want), (h.solid_volume(), want))


h.run(
    "hole_point_on_corner",
    b.box_steps("HolePointOnCorner")
    + [
        sketch_on_top,
        click_top,
        draw,
        finish,
        ribbon_hole,
        from_sketch,
        click(MIDDLE),
        count("middle"),
        click(CORNER, "Vertex"),
        count("middle", "corner"),
        click(EDGE),
        count("middle", "corner", "edge"),
    ]
    + [step for k in range(6) for step in around(k)]
    + [
        ok,
        after_ok,
    ],
    paced_by="state",
)
