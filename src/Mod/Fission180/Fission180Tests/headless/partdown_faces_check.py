# SPDX-License-Identifier: LGPL-2.1-or-later
"""Faces taken away, moved and given another surface from Partdown files (no window). Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown faces done <n>".

What is compared with is made here from boxes, cylinders and prisms, and after a change with a fresh import."""

import math

import Part

from Fission180Tests.headless.partdown_build_check import V
from Fission180Tests.headless.partdown_features_check import follows, ran, refused, shown
from Fission180Tests.headless.partdown_holes_check import BLOCK, block, cone, drill
from Fission180Tests.headless.partdown_shaping_check import hull


def prism(points, y0, y1):
    """The solid between y0 and y1 over an outline [x, z]."""
    ring = [V(x, y0, z) for x, z in points]
    return Part.Face(Part.makePolygon(ring + ring[:1])).extrude(V(0, y1 - y0, 0))


def taken():
    text = BLOCK + "h = hole(block.top, at: [[5, 6], [-14, 3]], d: 8, depth: 12)\ngone = delete(h[0].wall + h[0].floor)"
    shown("a hole taken away", text, block().cut(drill(8, 12, (-14, 3, 20))))
    text = BLOCK + "c = chamfer(edges(block.top, block.right), 4)\ngone = delete(c)\n"
    shown("a chamfer taken away", text, block())
    # (what the faces beside it became is still theirs)
    shown("a hole beside a chamfer that is gone", text + "h = hole(block.right, at: [2, 18], d: 3, depth: 5)",
          block().cut(drill(3, 5, (30, 2, 18), (-1, 0, 0))))  # fmt: skip
    follows("a hole taken away", "param at: length = 5\n" + BLOCK + "h = hole(block.top, at: [[at, 6], [-14, 3]], d: 8, depth: 12)\n"
            "gone = delete(h[0].wall + h[0].floor)\nf = fillet(edges(h[1].wall, block.top), 1)", {"at": ("5", "9")})  # fmt: skip
    refused("a side of a box taken away", BLOCK + "gone = delete(block.right)", "")


def moved():
    shown("a side moved out", BLOCK + "m = move(block.right, by: [7, 0, 0])", Part.makeBox(67, 40, 20, V(-30, -20, 0)))
    text = BLOCK + "h = hole(block.top, at: [5, 6], d: 8, depth: 12)\nm = move(h.wall + h.floor, by: [-9, 4, 0])\n"
    shown("a hole moved", text, block().cut(drill(8, 12, (-4, 10, 20))))
    shown("a hole moved keeps its name", text + "c = chamfer(edges(h.wall, block.top), 1)",
          block().cut(drill(8, 12, (-4, 10, 20))).cut(cone(10, 8, 1, (-4, 10, 20))))  # fmt: skip
    # a slope: its neighbours grow and shrink to meet it
    ramp = "sketch side on xz { w = polygon([[0, 0], [33, 0], [33, 19], [0, 7]]) }\nramp = extrude(side, 24, both: true)\n"
    more = 12.0 / 33.0 * 6
    shown("the high end of a slope moved", ramp + "m = move(ramp.right, by: [6, 0, 0])",
          prism([(0, 0), (39, 0), (39, 19 + more), (0, 7)], -12, 12))  # fmt: skip
    text = ("param far: length = 6\nparam low: length = -1\n" + BLOCK + "sketch up on block.top { r = rect(12, 40, center: [24, 0]) }\nstep = extrude(up, 9)\n"
            "m = move(between: [x: 17..31, z: low..40], by: [far, 0, 0])\nh = hole(step.top, at: [24 + far, 3], d: 4, depth: 6)")  # fmt: skip
    long = prism([(-30, 0), (36, 0), (36, 29), (24, 29), (24, 20), (-30, 20)], -20, 20)
    shown("all faces between bounds moved", text, long.cut(drill(4, 6, (30, 3, 29))))
    follows("all faces between bounds", text, {"far": ("6", "9")})
    refused("nothing between bounds", BLOCK + "m = move(between: [x: 5..6], by: [1, 0, 0])", "no face")


def reshaped():
    text = "param high: length = 26\n" + BLOCK + "m = move(block.top, to: xy(high))\nh = hole(block.top, at: [3, 4], d: 5, depth: 6)"
    tall = Part.makeBox(60, 40, 26, V(-30, -20, 0))
    shown("a top brought to a plane", text, tall.cut(drill(5, 6, (3, 4, 26))))
    follows("a top brought to a plane", text, {"high": ("26", "15")})
    two = BLOCK + "sketch up on block.top { a = rect(10, 40, center: [-25, 0])\nb = rect(14, 40, center: [23, 0]) }\nposts = extrude(up, 9)\n"
    high = "param more: length = 5\n" + two.replace("a = rect(10, 40, center: [-25, 0])\n", "") + (
        "sketch other on block.top { a = rect(10, 40, center: [-25, 0]) }\npost = extrude(other, 9 + more)\nm = move(posts.end, to: post.end)")
    shown("a top brought to another", high, prism([(-30, 0), (30, 0), (30, 34), (16, 34), (16, 20), (-20, 20), (-20, 34), (-30, 34)], -20, 20))
    follows("a top brought to another", high, {"more": ("5", "2")})
    shown("a face stays itself when it grows", BLOCK + "m = move(block.top, by: [0, 0, 31])\nh = hole(block.front, at: [4, 40], d: 5, depth: 6)",
          Part.makeBox(60, 40, 51, V(-30, -20, 0)).cut(drill(5, 6, (4, -20, 40), (0, 1, 0))))  # fmt: skip


TUB = "param lean: angle = 6\nparam high: length = 18\nsketch base on xy { r = %s }\ntub = extrude(base, high%s, draft: lean)\n"


def tub(high=18.0, z=0.0, right=0.0):
    """A block of 60 x 40 at z, narrower by 6 degrees over its height (down for a negative one). `right`: its right side
    further out."""
    a = abs(high) * math.tan(math.radians(6))
    rings = [(z, -30, 30 + right, -20, 20), (z + high, -30 + a, 30 + right - a, -20 + a, 20 - a)]
    return hull(*sorted(rings))


def between(shape, one, other=None):
    """The edges of a solid that lie in the planes `one` and `other`, each (point, way), or in the one."""
    planes = [p for p in (one, other) if p is not None]
    return [e for e in shape.Edges if all(abs((v.Point - V(*at)).dot(V(*way))) < 1e-6 for v in e.Vertexes for at, way in planes)]


def upright(shape):
    return [e for e in shape.Edges if len({round(v.Z, 6) for v in e.Vertexes}) == 2 and len(e.Vertexes) == 2]


def leaning():
    """The sides that an extrude or a cut with draft makes."""
    t, up = math.tan(math.radians(6)), (0, 0, 1)
    side = ((30, 0, 0), (math.cos(math.radians(6)), 0, math.sin(math.radians(6))))
    text, wanted = TUB % ("rect(60, 40)", ""), tub()
    shown("rounds on the edges of leaning sides", text + "f = fillet(edges(tub.sides, tub.sides), 3)",
          wanted.makeFillet(3, upright(wanted)), limit=2e-2)  # fmt: skip
    chamfered = wanted.makeChamfer(2, between(wanted, ((0, 0, 18), up), side))
    shown("a chamfer on one leaning side", text + "c = chamfer(edges(tub.end, tub.side(right)), 2)", chamfered)
    round_ = Part.makeCone(20, 20 - 18 * t, 18)
    shown("a chamfer on a leaning round side", TUB % ("circle(d: 40)", "") + "c = chamfer(edges(tub.end, tub.sides), 2)",
          round_.makeChamfer(2, [e for e in round_.Edges if e.BoundBox.ZMin > 17]))  # fmt: skip
    # half on each side of the plane, where the solid keeps its size
    two = tub(9).fuse(tub(-9))
    low = [e for s in two.Solids for e in s.Edges if abs(e.BoundBox.ZMax + 9) < 1e-6 and e.BoundBox.XMin > 28]
    shown("a chamfer on a side that leans both ways", TUB % ("rect(60, 40)", ", both: true") + "c = chamfer(edges(tub.start, tub.side(right)), 2)",
          two.makeChamfer(2, low))  # fmt: skip
    down = tub(-18, -4)
    shown("a chamfer below a plane", TUB % ("rect(60, 40)", ", from: 4, down: true") + "c = chamfer(edges(tub.start, tub.side(right)), 2)",
          down.makeChamfer(2, [e for e in down.Edges if e.BoundBox.ZMin > -4.001 and e.BoundBox.XMin > 29]))  # fmt: skip
    way = V(*side[1])
    shown("a hole into a leaning side", text + "h = hole(tub.side(right), at: [[30, 3, 9]], d: 6, depth: 5)",
          wanted.cut(drill(6, 5, V(30, 3, 9) - way * (9 * way.z), way * -1.0)))  # fmt: skip
    shown("a leaning side made larger", text + "o = offset(tub.side(right), by: 2)", tub(right=2 / math.cos(math.radians(6))))
    shown("a leaning side moved", text + "m = move(tub.side(right), by: [2, 0, 0])", tub(right=2.0))
    shown("a top moved over leaning sides", text + "m = move(tub.end, by: [0, 0, 5])", tub(23))
    # a sketch on it: x level, y up the slope
    foot = way * (30 * way.x)  # (where the part's origin lands on it)
    knob = Part.makeCylinder(3, 5, foot + V(0, 2, 0) + V(-way.z, 0, way.x) * 13, way)
    shown("a knob on a leaning side", text + "sketch k on tub.side(right) { c = circle(d: 6, center: [2, 13]) }\nknob = extrude(k, 5)",
          wanted.fuse(knob), notes=True)  # fmt: skip


def leaning_walls():
    """The walls of a cut with draft."""
    a = 8 * math.tan(math.radians(6))
    text = "param lean: angle = 6\nparam deep: length = 8\n" + BLOCK + "sketch p on block.top { r = rect(20, 12) }\nc = cut(p, depth: deep, draft: lean)\n"
    hollow = hull((12, -10 + a, 10 - a, -6 + a, 6 - a), (20, -10, 10, -6, 6))
    shown("rounds on the edges of leaning walls", text + "f = fillet(edges(c.walls, c.walls), 1.5)", block().cut(hollow.makeFillet(1.5, upright(hollow))), limit=2e-2)
    cup = block().cut(hollow)
    shown("a chamfer on the rim of one leaning wall", text + "f = chamfer(edges(c.wall(right), block.top), 1)",
          cup.makeChamfer(1, [e for e in cup.Edges if e.BoundBox.ZMin > 19.99 and 9 < e.BoundBox.XMin < 11]), limit=2e-2)  # fmt: skip
    shown("a pocket with leaning walls moved", text + "m = move(c.walls + c.floor, by: [4, 3, 0])", block().cut(hollow.translated(V(4, 3, 0))))
    follows("a pocket with leaning walls", text + "f = fillet(edges(c.walls, c.walls), 1.5)\ng = chamfer(edges(c.wall(right), block.top), 1)",
            {"lean": ("6", "3"), "deep": ("8", "11")})  # fmt: skip
    refused("a narrow cut with draft right through", BLOCK + "sketch p on block.top { r = rect(20, 12) }\nc = cut(p, draft: 6 deg)", "depth:")


def leaning_follows():
    text = TUB % ("rect(60, 40)", "")
    changes = {"lean": ("6", "3"), "high": ("18", "25")}
    follows("rounds and a chamfer on leaning sides", text + "f = fillet(edges(tub.sides, tub.sides), 3)\nc = chamfer(edges(tub.end, tub.sides), 1)", changes)
    follows("a hole and a move of leaning sides", text + "m = move(tub.side(right), by: [2, 0, 0])\nh = hole(tub.side(bottom), at: [[3, -20, 9]], d: 6, depth: 5)", changes)
    # with a hole in it, Fission's own extrude makes it
    follows("a leaning ring", TUB % ("rect(60, 40) - circle(d: 16)", "") + "c = chamfer(edges(tub.end, tub.side(right)), 2)", changes)


def leaning_again():
    """A line about the leaning sides that comes with an update."""
    import FreeCAD as App

    from Fission180Tests.headless.partdown_again_check import bring, bring_up, new_doc
    from Fission180Tests.headless.partdown_build_check import built, part, say, solid
    from Fission180Tests.headless.partdown_features_check import apart

    for what, plan in (("", "rect(60, 40)"), (" with a hole", "rect(60, 40) - circle(d: 16)")):
        text = TUB % (plan, "")
        more = text.replace("angle = 6", "angle = 4") + "c = chamfer(edges(tub.end, tub.side(right)), 2)\n"
        doc = new_doc("Leaning")
        bring(doc, {"a.part": part(text)})
        _found, report = bring_up(doc, {"a.part": part(more)})
        say(report["ok"], "a chamfer%s comes later %s" % (what, [f["reason"] for f in report["findings"]]))
        got = next(o for o in doc.Objects if o.TypeId == "PartDesign::Body").Shape.copy()
        other, made = built({"a.part": part(more)})
        gap = apart(got, solid(made))
        say(gap < 1e-3, "it is what a fresh import gives%s (%.1e mm3 off)" % (what, gap))
        App.closeDocument(other.Name)
        App.closeDocument(doc.Name)


def main():
    ran("faces", taken, moved, reshaped, leaning, leaning_walls, leaning_follows, leaning_again)
