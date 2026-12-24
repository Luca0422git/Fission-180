# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft, split, cuts by a plane, rib and thicken from Partdown files (no window). Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown shaping done <n>".

What is compared with is made here from points, prisms and cones, and after a change with a fresh import."""

import math

import Part

from Fission180Tests.headless.partdown_build_check import V
from Fission180Tests.headless.partdown_features_check import follows, ran, refused, shown
from Fission180Tests.headless.partdown_holes_check import BLOCK, block


def hull(low, high):
    """The solid between two rectangles, each (z, x0, x1, y0, y1)."""
    rings = [[V(x0, y0, z), V(x1, y0, z), V(x1, y1, z), V(x0, y1, z)] for z, x0, x1, y0, y1 in (low, high)]
    sides = [Part.Face(Part.makePolygon([rings[0][i], rings[0][(i + 1) % 4], rings[1][(i + 1) % 4], rings[1][i], rings[0][i]]))
             for i in range(4)]  # fmt: skip
    out = Part.Solid(Part.makeShell(sides + [Part.Face(Part.makePolygon(r + r[:1])) for r in rings]))
    return out if out.Volume > 0 else out.reversed()


def drafts():
    a, b = 20 * math.tan(math.radians(5)), 8 * math.tan(math.radians(5))
    shown("draft from below", BLOCK + "d = draft(block.sides, angle: 5 deg, from: xy)",
          hull((0, -30, 30, -20, 20), (20, -30 + a, 30 - a, -20 + a, 20 - a)))  # fmt: skip
    shown("draft of two sides, from the top down", BLOCK + "d = draft(block.left + block.right, angle: 5 deg, from: block.top)",
          hull((0, -30 - a, 30 + a, -20, 20), (20, -30, 30, -20, 20)))  # fmt: skip
    c = a - b
    up = hull((8, -30, 30, -20, 20), (20, -30 + c, 30 - c, -20 + c, 20 - c))
    shown("draft both ways from a plane between", BLOCK + "d = draft(block.sides, angle: 5 deg, from: xy(8), both: true)",
          up.fuse(hull((0, -30 + b, 30 - b, -20 + b, 20 - b), (8, -30, 30, -20, 20))))  # fmt: skip
    t = 40 * math.tan(math.radians(4))
    # xz looks along -y: narrower towards the front
    front = Part.Face(Part.makePolygon([V(-30, 20, 0), V(30, 20, 0), V(30 - t, -20, 0), V(-30 + t, -20, 0), V(-30, 20, 0)]))
    shown("draft from a plane that looks to the front", BLOCK + "d = draft(block.left + block.right, angle: 4 deg, from: xz(-20))",
          front.extrude(V(0, 0, 20)))  # fmt: skip
    follows("a draft and a boss on a face that leans", "param lean: angle = 5\nparam at: length = 8\n" + BLOCK +
            "d = draft(block.sides, angle: lean, from: xy(at))\nf = fillet(edges(block.right, block.top), 3)\n"
            "h = hole(block.front, at: [[3, 0, 9]], d: 6, depth: 5)", {"lean": ("5", "3"), "at": ("8", "4")})  # fmt: skip
    refused("a face that leans already", BLOCK + "d = draft(block.sides, angle: 5 deg, from: xy)\ne = draft(block.right, angle: 2 deg, from: xy)", "leans")


def halves():
    tilted = "sketch side on xz { w = polygon([[0, 0], [37, 0], [37, 21], [0, 9]]) }\nramp = extrude(side, 30, both: true)\n"
    ramp = Part.Face(Part.makePolygon([V(0, -15, 0), V(37, -15, 0), V(37, -15, 21), V(0, -15, 9), V(0, -15, 0)])).extrude(V(0, 30, 0))
    shown("a cut of all above a plane", tilted + "c = cut(above: xy(10))", ramp.common(Part.makeBox(100, 100, 10, V(-50, -50, 0))))
    shown("a cut of all below a plane", tilted + "c = cut(below: yz(12))", ramp.common(Part.makeBox(100, 100, 100, V(12, -50, 0))))
    # xz(4) lies at y = -4 and looks to the front
    shown("a cut of all in front of a plane", tilted + "c = cut(above: xz(4))", ramp.common(Part.makeBox(100, 100, 100, V(-50, -4, 0))))
    text = "param which: count = 0 in 0..1\nparam at: length = 10\n" + BLOCK + ("s = split(by: yz(at), half: which)\n"
                                                                              "h = hole(s.floor, at: [[at, 6, 8]], d: 4, depth: 5)")
    pin = Part.makeCylinder(2, 5, V(10, 6, 8), V(-1, 0, 0))
    shown("the lower half of a split", text, Part.makeBox(40, 40, 20, V(-30, -20, 0)).cut(pin))
    pin = Part.makeCylinder(2, 5, V(10, 6, 8), V(1, 0, 0))
    shown("the upper half of a split", text.replace("= 0", "= 1"), Part.makeBox(20, 40, 20, V(10, -20, 0)).cut(pin))
    follows("a split", text, {"at": ("10", "-3")})
    follows("the half of a split", text[: text.index("h = hole")], {"which": ("0", "1")})


def ribs():
    post = BLOCK + "sketch p on block.top { r = rect(10, 20) }\npost = extrude(p, high)\n"
    body = block().fuse(Part.makeBox(10, 20, 30, V(-5, -10, 20)))
    gusset = Part.Face(Part.makePolygon([V(5, -2, 44), V(28, -2, 20), V(5, -2, 20), V(5, -2, 44)])).extrude(V(0, 4, 0))
    line = "param t: length = 4\nparam high: length = 30\n" + post + "b = rib([[5, 44], [28, 20]], on: xz, thickness: t%s)"
    shown("a rib", line % "", body.fuse(gusset))
    shown("a rib that is told where to grow", line % ", toward: [-24, -23]", body.fuse(gusset))
    refused("a rib that grows aslant", line % ", toward: [0, -1]", "square")
    follows("a rib", line.replace("44]", "high + 14]") % "", {"t": ("4", "3"), "high": ("30", "25")})


def layers():
    cup = "sketch s on xy { c = circle(d: 30) }\nrod = extrude(s, 25)\nl = thicken(rod.sides, t, side: %s)"
    rod, head = Part.makeCylinder(15, 25), "param t: length = 2\n"
    shown("a layer outside", head + cup % "outside", Part.makeCylinder(17, 25).cut(rod))
    shown("a layer inside", head + cup % "inside", rod.cut(Part.makeCylinder(13, 25)))
    follows("a layer", head + cup % "outside", {"t": ("2", "3.5")})
    refused("a layer on both sides", head + cup % "both", "both")


def main():
    ran("shaping", drafts, halves, ribs, layers)
