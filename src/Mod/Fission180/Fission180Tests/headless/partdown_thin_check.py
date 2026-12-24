# SPDX-License-Identifier: LGPL-2.1-or-later
"""Lips, grooves and bent walls from Partdown files (no window). Run by Fission180Tests/unit/test_partdown_freecad.py.
Prints "partdown OK|BAD <what>" per check and "partdown thin done <n>".

What is compared with is made here from boxes, cylinders and prisms, and after a change with a fresh import."""

import Part

from fission180.partdown import faces
from Fission180Tests.headless.partdown_build_check import V, built, part, say
from Fission180Tests.headless.partdown_features_check import close, follows, ran, refused, shown
from Fission180Tests.headless.partdown_holes_check import BLOCK, block, drill

TRAY = BLOCK + "tray = shell(open: block.top, wall: 4)\n"


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def tray():
    return block().cut(box(-26, 26, -16, 16, 4, 20))


def frame(a, b, z0, z1):
    """The ring between a and b mm out of the tray's inside, from z0 to z1."""
    outer = box(-26 - b, 26 + b, -16 - b, 16 + b, z0, z1)
    return outer.cut(box(-26 - a, 26 + a, -16 - a, 16 + a, z0, z1)) if a or b else outer


def lips():
    shown("a lip along one side", BLOCK + "m = lip(block.top, along: block.right, width: 3, height: 2)", block().fuse(box(27, 30, -20, 20, 20, 22)))
    shown("a groove along two sides that meet", BLOCK + "m = lip(block.top, along: block.right + block.back, width: 3, height: -2)",
          block().cut(box(27, 30, -20, 20, 18, 20)).cut(box(-30, 30, 17, 20, 18, 20)))  # fmt: skip
    shown("a lip along two sides apart", BLOCK + "m = lip(block.top, along: block.right + block.left, width: 3, height: 2)",
          block().fuse(box(27, 30, -20, 20, 20, 22)).fuse(box(-30, -27, -20, 20, 20, 22)))  # fmt: skip
    shown("a lip round a hole", BLOCK + "h = hole(block.top, at: [4, 5], d: 9)\nm = lip(block.top, along: h, width: 2, height: 3)",
          block().fuse(drill(13, 23, (4, 5, 23))).cut(drill(9, 23, (4, 5, 23))))  # fmt: skip
    text = "param wide: length = 1.5\nparam up: length = 1\n" + TRAY + "rim = lip(block.top, along: tray, width: wide, height: up)"
    shown("a lip on the rim of a tray", text, tray().fuse(frame(0, 1.5, 20, 21)), notes=True)
    follows("a lip on the rim of a tray", text, {"wide": ("1.5", "2.5"), "up": ("1", "2")}, notes=True)
    text = "param deep: length = -1\n" + TRAY + "rim = lip(block.top, along: tray, width: 1.5, height: deep)"
    shown("a groove in the rim of a tray", text, tray().cut(frame(0, 1.5, 19, 20)), notes=True)
    follows("a groove in the rim of a tray", text, {"deep": ("-1", "-3")}, notes=True)


def strips_that_stop():
    # a post as high as the rim, in the middle of a wall: the strip leaves it out, or goes round it
    post = "sketch p on xy { r = rect(8, 10, center: [0, 13]) }\npost = extrude(p, 20)\n"
    whole = tray().fuse(box(-4, 4, 8, 18, 0, 20))
    text = TRAY + post + "rim = lip(block.top, along: tray, width: 1.5, height: 1)"
    shown("a lip that stops at a post", text, whole.fuse(frame(0, 1.5, 20, 21).cut(box(-4, 4, 10, 20, 0, 30))), notes=True)
    text = TRAY + post + "rim = lip(block.top, along: tray + post, width: 1.5, height: 1)"
    inner = box(-26, 26, -16, 16, 20, 21).cut(box(-4, 4, 8, 16, 20, 21))
    outer = box(-27.5, 27.5, -17.5, 17.5, 20, 21).cut(box(-2.5, 2.5, 9.5, 17.5, 20, 21))
    shown("a lip that goes round the post", text, whole.fuse(outer.cut(inner)), notes=True)
    doc, made = built({"a.part": part(TRAY + "rim = lip(block.top, along: tray, width: 1.5, height: 1)")})
    say(any("square corner" in f["reason"] for f in made.findings), "a note about the sharp corners")
    half = "param upper: count = 0 in 0..1\n" + TRAY + "rim = lip(block.top, along: tray, width: 1.5, height: [1, 0, -2][upper])\n"
    follow = half.replace("0..1", "0..2").replace("= 0 in", "= 1 in") + "h = hole(block.front, at: [0, 9], d: 3, depth: 2)"
    shown("no height, no step", follow, tray().cut(drill(3, 2, (0, -20, 9), (0, 1, 0))), notes=True)
    shown("a height out of a list", half, tray().fuse(frame(0, 1.5, 20, 21)), notes=True)
    refused("a lip as wide as the wall", TRAY + "rim = lip(block.top, along: tray, width: 4, height: 1)", "less than the wall")
    refused("a lip along faces that are elsewhere", BLOCK + "m = lip(block.top, along: block.bottom, width: 3, height: 2)", "do not meet")


PLATE = "sketch s on xy { r = rect(60, 40) }\nsheet = extrude(s, 2)\n"


def plate(x0=-30, x1=30, y0=-20, y1=20, t=2):
    return box(x0, x1, y0, y1, 0, t)


def bent(side, x0, x1, flat, radius=2.0, t=2.0, angle=90.0, down=False):
    """A bend and a wall over the edge y = side (it looks to +y), from x0 to x1: the wall's flat part is `flat` long."""
    ring = Part.makeCylinder(radius + t, x1 - x0, V(x0, side, t + radius), V(1, 0, 0), 360)
    ring = ring.cut(Part.makeCylinder(radius, x1 - x0, V(x0, side, t + radius), V(1, 0, 0), 360))
    far = 3 * (radius + t)
    wedge = Part.Face(Part.Wire([
        Part.makeLine(V(x0, side, t + radius), V(x0, side, t + radius - far)),
        turned_line(x0, side, t + radius, far, 0, angle),
        turned_line(x0, side, t + radius, far, angle, None),
    ])).extrude(V(x1 - x0, 0, 0))  # fmt: skip
    wall = Part.makeBox(x1 - x0, t, flat, V(x0, side + radius, t + radius))
    wall.rotate(V(0, side, t + radius), V(1, 0, 0), angle - 90)
    out = ring.common(wedge).fuse(wall)
    return out.mirror(V(0, 0, t / 2.0), V(0, 0, 1)) if down else out


def turned_line(x, y, z, far, angle, to):
    """An arc of a large circle about (y, z) from straight down on by `angle`, or (to None) the line back to the middle."""
    from math import cos, radians, sin

    def spot(a):
        return V(x, y + far * sin(radians(a)), z - far * cos(radians(a)))

    if to is None:
        return Part.makeLine(spot(angle), V(x, y, z))
    return Part.Arc(spot(0), spot(to / 2.0), spot(to)).toShape()


def walls():
    shown("a wall at a side", PLATE + "w = flange(sheet.back, 15)", plate().fuse(bent(20, -30, 30, 11)))
    shown("a wall bent the other way", PLATE + "w = flange(sheet.back, 15, angle: -90 deg)", plate().fuse(bent(20, -30, 30, 11, down=True)))
    shown("a wall flush with the side", PLATE + "w = flange(sheet.back, 15, flush: true, radius: 3)",
          plate(y1=15).fuse(bent(15, -30, 30, 10, radius=3)))  # fmt: skip
    shown("the length of the flat part", PLATE + "w = flange(sheet.back, flat: 9, angle: 35 deg)", plate().fuse(bent(20, -30, 30, 9, angle=35)))
    shown("the length of the flat part, said with a word", PLATE + "w = flange(sheet.back, 9, flat: true, angle: 120 deg)",
          plate().fuse(bent(20, -30, 30, 9, angle=120)))  # fmt: skip
    text = ("param t: length = 2\nparam long: length = 15\nparam bow: length = 3\nsketch s on xy { r = rect(60, 40) }\nsheet = extrude(s, t)\n"
            "w = flange(sheet.back, long, radius: bow)\nh = hole(w.start, at: [6, 0], d: 4)")  # fmt: skip
    follows("a wall at a side", text, {"t": ("2", "1.5"), "long": ("15", "22"), "bow": ("3", "4")})
    refused("a length on the outside with a slanted wall", PLATE + "w = flange(sheet.back, 15, angle: 45 deg)", "from which point")
    refused("a wall wider than its bend", PLATE + "w = flange(sheet.back, 15, wider: 3)", "wider")
    refused("no length", PLATE + "w = flange(sheet.back, angle: 40 deg)", "needs its length")


def tabs():
    slots = [box(a, b, 19, 20, 0, 2) for a, b in ((-24, -22), (25, 27))]
    whole = plate().fuse(bent(20, -22, 25, 11)).cut(slots[0]).cut(slots[1])
    # (seen from outside, from behind: the left end is at +x)
    shown("a bend that is shorter on both sides", PLATE + "w = flange(sheet.back, 15, inset: [5, 8])", whole, notes=True)
    shown("no slots", PLATE + "w = flange(sheet.back, 15, inset: [5, 8], relief: 0)", plate().fuse(bent(20, -22, 25, 11)))
    shown("a tab in the middle", PLATE + "w = flange(sheet.back, 15, width: 16, relief: 0)", plate().fuse(bent(20, -8, 8, 11)))
    text = "param at: length = 7\nparam wide: length = 16\n" + PLATE + "w = flange(sheet.back, 15, width: wide, at: [at, 20, 0], relief: 1)"
    slots = [box(a, a + 1, 19, 20, 0, 2) for a in (-2, 15)]
    shown("a tab at a point", text, plate().fuse(bent(20, -1, 15, 11)).cut(slots[0]).cut(slots[1]), notes=True)
    follows("a tab at a point", text, {"at": ("7", "-11"), "wide": ("16", "20")}, notes=True)
    rounded = bent(20, -30, 30, 11)
    ends = [e for e in rounded.Edges if abs(e.Length - 2) < 1e-6 and abs(e.CenterOfMass.z - 15) < 1e-6]
    shown("the corners of the wall", PLATE + "w = flange(sheet.back, 15, corner: 4)", plate().fuse(rounded.makeFillet(4, ends)))
    follows("the corners", "param c: length = 4\n" + PLATE + "w = flange(sheet.back, 15, corner: c)", {"c": ("4", "6")})


def names():
    wall = plate().fuse(bent(20, -30, 30, 11))  # (its outside is y = 24, its inside y = 22, its free end z = 15)
    text = PLATE + "w = flange(sheet.back, 15)\n"
    for word, size, spot in (("start", 3, (30, 24, 9)), ("end", 3, (30, 22, 9))):
        # (x of a face that looks to the back runs to the left)
        point = V(8, spot[1], 9)
        way = V(0, -1 if word == "start" else 1, 0)
        shown("a hole in the %s of a wall" % word, text + "h = hole(w.%s, at: [8, %d, 9], d: %d, depth: 1)" % (word, spot[1], size),
              wall.cut(drill(size, 1, tuple(point), tuple(way))))  # fmt: skip
    shown("the free end of a wall", text + "o = offset(w.side(top), by: 5)", plate().fuse(bent(20, -30, 30, 16)))
    text = PLATE + "w = flange(sheet.back, 15, inset: [5, 8], relief: 0)\n"
    shown("the left side of a wall", text + "o = offset(w.side(left), by: 2)", plate().fuse(bent(20, -22, 25, 11)).fuse(bent(20, 25, 27, 11)), 0.5)
    shown("the right side of a wall", text + "o = offset(w.side(right), by: -3)", plate().fuse(bent(20, -19, 25, 11)), 0.5)
    again = PLATE + "w = flange(sheet.back, 15)\nlip = flange(w.side(top), 10, angle: -90 deg)\n"
    second = bent(15, -30, 30, 6).mirror(V(), V(0, 1, -1))  # (up where it was to the back, and back where it was up)
    second.translate(V(0, 22, 0))
    shown("a wall on a wall, bent outward", again, wall.fuse(second))
    second = bent(15, -30, 30, 6, down=True).mirror(V(), V(0, 1, -1))
    second.translate(V(0, 22, 0))
    shown("a wall on a wall, bent inward", again.replace("-90 deg", "90 deg"), wall.fuse(second))
    follows("a wall on a wall", again.replace("extrude(s, 2)", "extrude(s, t)").replace("sketch s", "param t: length = 2\nsketch s"), {"t": ("2", "3")})
    # two walls beside each other, and the side of the plate that is one face with the side of a wall
    corner = PLATE + "w = flange(sheet.back, 15, inset: [6, 0], relief: 0)\nv = flange(sheet.right, 15, inset: [0, 6], relief: 0)"
    other = bent(30, -14, 20, 11)
    other.rotate(V(), V(0, 0, 1), -90)
    shown("walls on two sides", corner, plate().fuse(bent(20, -30, 24, 11)).fuse(other))
    doc, made = built({"a.part": part(PLATE + "w = flange(sheet.back, 15, inset: 5, relief: 1)")})
    builder = next(iter(made.builders.values()))
    found = {word: faces.find([{"step": "w", "face": word}], builder.traces, builder.shape()) for word in ("bend", "relief", "sides", "start", "end")}
    say({k: len(v) for k, v in found.items()} == {"bend": 2, "relief": 4, "sides": 3, "start": 1, "end": 1}, "the names of its faces: %s" % found)
    close()


def main():
    ran("thin", lips, strips_that_stop, walls, tabs, names)
