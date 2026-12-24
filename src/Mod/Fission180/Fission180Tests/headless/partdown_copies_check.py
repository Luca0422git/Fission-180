# SPDX-License-Identifier: LGPL-2.1-or-later
"""Copies of features, revolves about a moved axis and shells with thicker walls from Partdown files (no window). Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown copies done <n>".

What is compared with is made here from boxes, cylinders and turned faces, and after a change with a fresh import."""

import Part

from Fission180Tests.headless.partdown_build_check import V, built, part, say, solid
from Fission180Tests.headless.partdown_features_check import close, follows, ran, refused, shown
from Fission180Tests.headless.partdown_holes_check import BLOCK, block

PIN = BLOCK + "sketch dot on block.top { c = circle(d: 5, center: [-22, -11]) }\npin = extrude(dot, 6)\n"


def pin(x=0.0, y=0.0, z=0.0):
    """The pin of PIN, moved so far."""
    return Part.makeCylinder(2.5, 6, V(-22 + x, -11 + y, 20 + z))


def turned():
    face = Part.Face(Part.makePolygon([V(24, 0, 2), V(31, 0, 2), V(31, 0, 9), V(24, 0, 9), V(24, 0, 2)]))
    text = "sketch side on xz { r = rect(7, 7, center: [27.5, 5.5]) }\n"
    shown("a revolve about a line beside the y of its sketch", text + "ring = revolve(side, axis: y, at: 21)",
          face.revolve(V(21, 0, 0), V(0, 0, 1), 360))  # fmt: skip
    shown("a revolve about a line below the x of its sketch", text + "ring = revolve(side, axis: x, at: -4)",
          face.revolve(V(0, 0, -4), V(1, 0, 0), 360))  # fmt: skip
    groove = Part.Face(Part.makePolygon([V(4, 0, 17), V(9, 0, 17), V(9, 0, 30), V(4, 0, 30), V(4, 0, 17)]))
    shown("a groove about a moved axis", BLOCK + "sketch side on xz { r = rect(5, 13, center: [6.5, 23.5]) }\ng = cut(side, axis: y, at: 1.5)",
          block().cut(groove.revolve(V(1.5, 0, 0), V(0, 0, 1), 360)))  # fmt: skip
    follows("a revolve about a moved axis", "param far: length = 21\n" + text + "ring = revolve(side, axis: y, at: far)", {"far": ("21", "17.5")})


def rows():
    shown("a row in a slanted direction", PIN + "r = repeat(pin, count: 4, by: [11, 6, 0])",
          block().fuse([pin(11 * i, 6 * i) for i in range(4)]))  # fmt: skip
    shown("a row that climbs", PIN + "r = repeat(pin, count: 3, by: [14, 3, -1.5])",
          block().fuse([pin(14 * i, 3 * i, -1.5 * i) for i in range(3)]))  # fmt: skip
    follows("a row in a slanted direction", "param aside: length = 6\nparam many: count = 3\n" + PIN +
            "r = repeat(pin, count: many, by: [2 * aside, aside, 0])", {"aside": ("6", "7.5"), "many": ("3", "4")})  # fmt: skip
    spots = [(0, 0, 0), (12, 0, 0), (12, 14, -2), (37, 9, 0)]
    shown("copies at single points", PIN + "r = repeat(pin, at: %s)" % [list(p) for p in spots],
          block().fuse([pin(*p) for p in spots]))  # fmt: skip
    # (the first point is the original's, wherever that is)
    shown("copies at points that do not start at the origin", PIN + "r = repeat(pin, at: [[3, 3, 1], [20, 5, 1], [30, 21, 1], [3, 3, 1]])",
          block().fuse([pin(), pin(17, 2), pin(27, 18)]))  # fmt: skip
    follows("copies at single points", "param x: length = 12\n" + PIN + "r = repeat(pin, at: [[0, 0, 0], [x, 4, 0], [2 * x, 9, 0]])",
            {"x": ("12", "15")})  # fmt: skip


def rings():
    around = [pin()]
    for i in (1, 2):
        one = pin()
        one.rotate(V(-10, -4, 0), V(0, 0, 1), 40 * i)
        around.append(one)
    shown("copies about an axis of its own", PIN + "r = spin(pin, count: 3, about: place(origin: [-10, -4, 0], z: [0, 0, 1]), step: 40 deg)",
          block().fuse(around))  # fmt: skip
    one = pin()
    one.rotate(V(0, 0, 24), V(1, 0, 1), 180)
    shown("a copy about an axis that leans", PIN + "r = spin(pin, count: 2, about: place(origin: [0, 0, 24], z: [1, 0, 1]))",
          block().fuse([pin(), one]))  # fmt: skip
    follows("copies about a moved axis", "param x: length = -10\nparam turn: angle = 40\nparam many: count = 3\n" + PIN +
            "r = spin(pin, count: many, about: place(origin: [x, -4, 0], z: [0, 0, 1]), step: turn)",
            {"x": ("-10", "-8"), "turn": ("40", "50"), "many": ("3", "4")})  # fmt: skip


def images():
    text = PIN + "m = mirror(pin, across: yz(-6))"
    shown("a mirror across a moved plane", text, block().fuse([pin(), pin(32)]))
    low = BLOCK + "sketch dot on block.front { c = circle(d: 5, center: [4, 9]) }\nbore = cut(dot, depth: 7)\nm = mirror(bore, across: %s)"
    hole = Part.makeCylinder(2.5, 7, V(4, -20, 9), V(0, 1, 0))
    shown("a mirror across a plane at a height", low % "xy(11)", block().cut(hole).cut(Part.makeCylinder(2.5, 7, V(4, -20, 13), V(0, 1, 0))))
    # (across the right side, at x = 30)
    side = BLOCK + "sketch bar on block.top { r = rect(12, 8, center: [24, 0]) }\nbar = extrude(bar, 5)\nm = mirror(bar, across: block.right)"
    shown("a mirror across a face", side.replace("bar = extrude(bar", "b = extrude(bar").replace("mirror(bar", "mirror(b"),
          block().fuse(Part.makeBox(24, 8, 5, V(18, -4, 20))))  # fmt: skip
    follows("a mirror across a moved plane", "param at: length = -6\n" + PIN + "m = mirror(pin, across: yz(at))", {"at": ("-6", "2")})
    stud = BLOCK + "sketch dot on block.top { c = circle(d: 10, center: [-15, 0]) }\nstud = extrude(dot, 14)\n"
    turns = "t%s = thread(%s.sides, pitch: 2, depth: 0.9, angle: 60 deg, root: 0.4, length: 9, from: %s.top)\n"
    text = stud + turns % ("", "stud", "stud") + "m = mirror(stud + t, across: yz)"
    twin = stud + turns % ("", "stud", "stud") + (
        "sketch dot2 on block.top { c = circle(d: 10, center: [15, 0]) }\nstud2 = extrude(dot2, 14)\n") + turns % ("2", "stud2", "stud2")
    doc, made = built({"a.part": part(text)})
    got, steps = solid(made), [o for o in doc.Objects if getattr(o, "Fission180Type", "") == "Thread"]
    say(not made.findings and [bool(o.LeftHanded) for o in steps] == [False, False], "a mirrored thread keeps its hand: %s" % [
        f["reason"] for f in made.findings])  # fmt: skip
    volume, high = got.Volume, got.common(Part.makeBox(40, 40, 6, V(0, -20, 28))).Volume
    close()
    _doc, made = built({"a.part": part(twin)})
    other = solid(made)
    same = other.common(Part.makeBox(40, 40, 6, V(0, -20, 28))).Volume
    say(abs(volume - other.Volume) < 0.05 and abs(high - same) < 0.05, "and is cut at the same end: %.3f %.3f, %.3f %.3f" % (
        volume, other.Volume, high, same))  # fmt: skip
    close()


    short = stud + (turns % ("", "stud", "stud")).replace("length: 9", "length: 4").replace("pitch: 2", "pitch: p") + "m = mirror(stud + t, across: yz)"
    follows("a mirrored thread", "param p: length = 2\n" + short, {"p": ("2", "1.6")}, limit=0.05)


def hollows():
    def tray(wall, floor, left, right):
        return block().cut(Part.makeBox(60 - left - right, 40 - 2 * wall, 20 - floor, V(-30 + left, -20 + wall, floor)))

    text = "h = shell(open: block.top, wall: 2, except: [[block.bottom, %s], [block.left + block.right, 3]])"
    shown("a shell with thicker walls", BLOCK + text % 5, tray(2, 5, 3, 3))
    shown("a shell with a thinner floor", BLOCK + "h = shell(open: block.top, wall: 3, except: [[block.bottom, 1.5]])", tray(3, 1.5, 3, 3))
    follows("a shell with thicker walls", "param low: length = 5\nparam wall: length = 2\n" + BLOCK +
            "h = shell(open: block.top, wall: wall, except: [[block.bottom, low]])", {"low": ("5", "4"), "wall": ("2", "2.5")})  # fmt: skip


def bore(d, depth, x, y, z):
    return Part.makeCylinder(d / 2.0, depth, V(x, y, z - depth))


def named():
    """Faces, sketches and holes on one copy."""
    three = BLOCK + "h = hole(block.top, at: [[-20, 2], [0, 2], [20, 2]], d: 6, depth: 8)\n"
    holes = block().cut(bore(6, 8, -20, 2, 20)).cut(bore(6, 8, 0, 2, 20)).cut(bore(6, 8, 20, 2, 20))
    shown("a chamfer on one of three holes", three + "f = chamfer(edges(h[1].wall, block.top), 1)",
          holes.cut(Part.makeCone(3, 4, 1, V(0, 2, 19))))  # fmt: skip
    refused("a hole that is not there", three + "f = chamfer(edges(h[3].wall, block.top), 1)", "there are 3")
    shown("the words of a hole", BLOCK + "h = hole(block.top, at: [4, 2], d: 6, depth: 12, counterbore_d: 12, counterbore_depth: 5)\n"
          "f = chamfer(edges(h.counterbore_wall, block.top), 1)", block().cut(bore(6, 12, 4, 2, 20)).cut(bore(12, 5, 4, 2, 20)).cut(
              Part.makeCone(6, 7, 1, V(4, 2, 19))))  # fmt: skip
    ring = "sketch many on block.top { r = spin(circle(d: 6, center: [11, 0]), count: 3) }\npins = extrude(many, 5)\n"
    pegs = [Part.makeCylinder(3, 5, V(11, 0, 20)) for _i in range(3)]
    for i, peg in enumerate(pegs):
        peg.rotate(V(), V(0, 0, 1), 120 * i)
    where = pegs[1].CenterOfMass
    shown("a chamfer on one shape of a set", BLOCK + ring + "f = chamfer(edges(pins.side(r[1].rim), pins.end), 1)",
          block().fuse([pegs[0], pegs[2], Part.makeCylinder(3, 4, V(where.x, where.y, 20)), Part.makeCone(3, 2, 1, V(where.x, where.y, 24))]))
    row = PIN + "r = repeat(pin, count: 3, by: [15, 4, 0])\n"
    pins = block().fuse([pin(), pin(15, 4), pin(30, 8)])
    shown("a chamfer on one copy", row + "f = chamfer(edges(r[0].pin.end, r[0].pin.sides), 0.5)",
          block().fuse([pin(), pin(30, 8)]).fuse(pin(15, 4).cut(_rim(-7, -7, 26))))  # fmt: skip
    shown("holes on one copy", row + "g = hole(local(r[1].pin.top), at: [-22, -11], d: 2, depth: 3)", pins.cut(bore(2, 3, 8, -3, 26)))
    shown("a hole on the face of a copy, told from the part", row + "g = hole(r[1].pin.top, at: [8, -3], d: 2, depth: 3)",
          pins.cut(bore(2, 3, 8, -3, 26)))  # fmt: skip
    shown("a hole on a copy of a copy", row + "m = mirror(pin + r, across: xz)\ng = hole(local(m.r[1].pin.top), at: [-22.5, -11, 0], d: 2, depth: 3)",
          pins.fuse([p.mirror(V(), V(0, 1, 0)) for p in (pin(), pin(15, 4), pin(30, 8))]).cut(bore(2, 3, 7.5, 3, 26)))  # fmt: skip
    text = ("param aside: length = 15\nparam many: count = 3\n" + PIN + "r = repeat(pin, count: many, by: [aside, 4, 0])\n"
            "sketch w on local(r[1].pin.top) { q = rect(3, 1, center: [-22, -11]) }\nslot = cut(w, depth: 2)")  # fmt: skip
    shown("a pocket on one copy", text, pins.cut(Part.makeBox(3, 1, 2, V(6.5, -3.5, 24))))
    follows("a pocket on one copy", text, {"aside": ("15", "13"), "many": ("3", "4")})
    text = ("param many: count = 5\nparam x: length = 18\n" + BLOCK + "sketch dot on block.top { c = circle(d: 7, center: [x, 0]) }\n"
            "pin = extrude(dot, 6)\nr = spin(pin, count: many, about: z)\n"
            "sketch w on local(r[0].pin.top) { q = rect(4, 1, center: [x, 0.5]) }\nslot = cut(w, depth: 2)")  # fmt: skip
    pegs = [Part.makeCylinder(3.5, 6, V(18, 0, 20)) for _i in range(5)]
    for i, peg in enumerate(pegs):
        peg.rotate(V(), V(0, 0, 1), 72 * i)
    slot = Part.makeBox(4, 1, 2, V(16, 0, 24))
    slot.rotate(V(), V(0, 0, 1), 72)
    shown("a pocket on a copy that is turned", text, block().fuse(pegs).cut(slot))
    follows("a pocket on a copy that is turned", text, {"many": ("5", "4"), "x": ("18", "15")})
    refused("which way is right on a turned copy", text[: text.index("sketch w")] + "f = chamfer(edges(r[0].pin.right), 1)", "turned")
    refused("two numbers on a mirrored face", row + "m = mirror(r, across: xz)\ng = hole(local(m.r[0].pin.top), at: [-22, -11], d: 2, depth: 3)",
            "mirrored")  # fmt: skip


def edges():
    """Edges told by a point."""
    steps = BLOCK + "sketch up on block.top { r = rect(20, 40, center: [20, 0]) }\nstep = extrude(up, 10)\n"
    body = block().fuse(Part.makeBox(20, 40, 10, V(10, -20, 20)))

    def wedge(x, z):
        """What a chamfer of 2 takes along y from the corner that looks to +x and up."""
        return Part.Face(Part.makePolygon([V(x, -20, z), V(x - 2, -20, z), V(x, -20, z - 2), V(x, -20, z)])).extrude(V(0, 40, 0))

    shown("a chamfer on the edge that is hit", steps + "c = chamfer(edges(near: [30, 7, 30]), 2)", body.cut(wedge(30, 30)))
    # (nothing is hit: the front edge of the step has its middle closest, though the right one passes closer by)
    front = Part.Face(Part.makePolygon([V(10, -20, 30), V(10, -18, 30), V(10, -20, 28), V(10, -20, 30)])).extrude(V(20, 0, 0))
    shown("a chamfer on an edge by its middle", steps + "c = chamfer(edges(near: [27, -16, 31]), 2)", body.cut(front))
    left = Part.Face(Part.makePolygon([V(-30, -20, 20), V(-28, -20, 20), V(-30, -20, 18), V(-30, -20, 20)])).extrude(V(0, 40, 0))
    shown("a chamfer between faces near a point, on a lower step", steps + "c = chamfer(edges(step.top + block.top, block.sides, near: [-29, 1, 21]), 2)",
          body.cut(left))  # fmt: skip
    refused("a point at a corner", steps + "c = chamfer(edges(near: [30, 20, 30]), 2)", "more than one")


def _rim(x, y, z):
    """What a chamfer of 0.5 takes from the top of a pin of 5 mm."""
    return Part.makeCylinder(2.5, 0.5, V(x, y, z - 0.5)).cut(Part.makeCone(2.5, 2, 0.5, V(x, y, z - 0.5)))


def main():
    ran("copies", turned, rows, rings, images, hollows, named, edges)
