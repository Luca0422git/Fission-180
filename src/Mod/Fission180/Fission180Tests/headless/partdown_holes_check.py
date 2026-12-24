# SPDX-License-Identifier: LGPL-2.1-or-later
"""Holes, threads, and sketches on faces that slope, middle planes and frames, from Partdown files (no window). Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown holes done <n>".

What is compared with is made here from boxes, cylinders and cones, and after a change with a fresh import."""

import math

import FreeCAD as App
import Part

from Fission180Tests.headless.partdown_build_check import V, built, part, say, solid
from Fission180Tests.headless.partdown_features_check import apart, close, follows, ran, refused, shown

BLOCK = "sketch base on xy { r = rect(60, 40) }\nblock = extrude(base, 20)\n"


def block():
    return Part.makeBox(60, 40, 20, V(-30, -20, 0))


def drill(d, depth, at, way=(0, 0, -1)):
    return Part.makeCylinder(d / 2.0, depth, V(*at), V(*way))


def cone(wide, narrow, depth, at, way=(0, 0, -1)):
    return Part.makeCone(wide / 2.0, narrow / 2.0, depth, V(*at), V(*way))


def options():
    lean = math.tan(math.radians(3))
    shown("a hole that is wider at its mouth", BLOCK + "h = hole(block.top, at: [[5, 6], [-14, 3]], d: 8, depth: 12, draft: 3 deg)",
          block().cut(cone(8 + 24 * lean, 8, 12, (5, 6, 20))).cut(cone(8 + 24 * lean, 8, 12, (-14, 3, 20))))  # fmt: skip
    follows("a leaning hole", "param d: length = 8\nparam deep: length = 12\n" + BLOCK +
            "h = hole(block.right, at: [5, 6], d: d, depth: deep, draft: 3 deg)\n"
            "f = chamfer(edges(h.floor), 1)", {"d": ("8", "7"), "deep": ("12", "15")})  # fmt: skip
    refused("a leaning hole right through", BLOCK + "h = hole(block.top, at: [5, 6], d: 8, draft: 3 deg)", "depth")
    # threads that Fission's Hole knows by another word
    from fission180 import thread

    doc, made = built({"a.part": part(BLOCK + 'h = hole(block.top, at: [5, 6], thread: "M8 LH", depth: 12)')})
    tapped = [o for o in doc.Objects if o.TypeId == "PartDesign::Hole"]
    say(not made.findings and tapped[0].ThreadDirection == "Left" and tapped[0].Threaded, "a left-handed thread in a hole")
    left = apart(solid(made), block().cut(drill(6.8, 12, (5, 6, 20))))
    say(left < 1e-3, "its hole has the drill's size (%.2e mm3 off)" % left)
    close()
    text = 'h = hole(block.top, at: [[5, 6], [-14, 3]], thread: "G1/4", depth: deep, thread_depth: 8)\nc = chamfer(edges(h.floor), 0.5)'
    doc, made = built({"a.part": part("param deep: length = 12\n" + BLOCK + text)})
    threads = [o for o in doc.Objects if thread.is_thread(o)]
    row = thread.tables.designations("pipe", "1/4")[0]
    say(not made.findings and len(threads) == 1 and threads[0].Designation == row.label and not threads[0].Modeled
        and len(threads[0].Faces[1]) == 2 and abs(threads[0].Length.Value - 8) < 1e-9, "a pipe thread: %s %s" % (
            [t.Designation for t in threads], [f["reason"] for f in made.findings]))  # fmt: skip
    spans = thread.computed(threads[0])["threads"] if threads else []
    tops = [max((V(*s["base"]) + V(*s["axis"]) * s[k]).z for k in ("z0", "z1")) for s in spans]
    say(bool(tops) and all(abs(t - 20) < 1e-6 for t in tops), "it is counted from the mouth: %s" % tops)
    close()
    follows("a pipe thread", "param deep: length = 12\n" + BLOCK + text, {"deep": ("12", "14")})
    refused("a thread that no table has", BLOCK + 'h = hole(block.top, at: [5, 6], thread: "M8x0.33", depth: 12)', "standard sizes")


def frames():
    rod = "sketch disc on xy { c = circle(d: 46) }\nrod = extrude(disc, 20)\n"
    round_ = Part.makeCylinder(23, 20)
    text = rod + 'frame side = place(origin: [23, 0, 7], z: [1, 0, 0])\nh = hole(side, at: [0, 0], d: 5, depth: 14)'
    # (the volume of a round wall with a round hole is measured to about 1e-3 mm3: it changes with where the walls begin)
    shown("a hole on a frame at a round side", text, round_.cut(drill(5, 14, (23, 0, 7), (-1, 0, 0))), limit=5e-3)
    shown("the same with a countersink", text.replace("depth: 14", "depth: 14, countersink_d: 9"),
          round_.cut(drill(5, 14, (23, 0, 7), (-1, 0, 0))).cut(cone(9, 0, 4.5, (23, 0, 7), (-1, 0, 0))))
    follows("a hole on a frame", "param d: length = 46\nparam high: length = 7\nparam aside: length = 3\n" + rod.replace("46)", "d)") +
            "frame side = place(origin: [d / 2, 0, high], z: [1, 0, 0])\nh = hole(side, at: [aside, 1], d: 5, depth: 14)",
            {"d": ("46", "41"), "high": ("7", "11"), "aside": ("3", "-4")})  # fmt: skip
    # the part goes on above the frame: the hole comes from outside
    text = BLOCK + "frame inside = place(origin: [4, 5, 9], z: [0, 0, 1])\nh = hole(inside, at: [2, 1], d: 6, depth: 5, counterbore_d: 10, counterbore_depth: 2)"
    doc, made = built({"a.part": part(text)})
    left = apart(solid(made), block().cut(drill(6, 16, (6, 6, 20))).cut(drill(10, 13, (6, 6, 20))))
    say(left < 1e-3 and [f["level"] for f in made.findings] == ["note"], "a hole on a frame inside the part (%.2e mm3 off): %s" % (
        left, [f["reason"][:70] for f in made.findings]))  # fmt: skip
    close()
    follows("a hole on a frame inside", "param deep: length = 5\nparam x: length = 4\n" + BLOCK +
            "frame inside = place(origin: [x, 5, 9], z: [0, 0, 1])\nh = hole(inside, at: [2, 1], d: 6, depth: deep)",
            {"deep": ("5", "6.5"), "x": ("4", "-3")}, notes=True)  # fmt: skip
    # a frame that leans, by a formula
    lean = math.radians(25)
    way = V(math.sin(lean), 0, math.cos(lean))
    seat = App.Placement(V(3, 0, 20), App.Rotation(V(math.cos(lean), 0, -math.sin(lean)), V(0, 1, 0), way, "ZXY"))
    pocket = Part.makeBox(10, 8, 30, V(-5, -4, -6))
    pocket.transformShape(seat.toMatrix())
    text = BLOCK + ("frame seat = place(origin: [3, 0, 20], z: [sin(lean), 0, cos(lean)], x: [cos(lean), 0, 0 - sin(lean)])\n"
                    "sketch p on seat { r = rect(10, 8) }\npocket = cut(p, depth: 6)\n")  # fmt: skip
    low = Part.makeBox(10, 8, 6, V(-5, -4, -6))
    low.transformShape(seat.toMatrix())
    shown("a pocket on a frame that leans", "param lean: angle = 25\n" + text, block().cut(low))
    follows("a pocket on a frame that leans", "param lean: angle = 25\n" + text, {"lean": ("25", "14")})
    # frames on a face and on an axis
    shown("a sketch on a frame of a face", BLOCK + "frame f = place(block.right, at: [6, 12], x: [0, 0, 1])\n"
          "sketch p on f { r = rect(8, 4, center: [1, 0]) }\nboss = extrude(p, 5)",
          block().fuse(Part.makeBox(5, 4, 8, V(30, 4, 9))))  # fmt: skip
    follows("a sketch on a frame of a face", "param at: length = 6\nparam long: length = 60\n" + BLOCK.replace("60", "long") +
            "frame f = place(block.right, at: [at, 12], x: [0, 0, 1])\nsketch p on f { r = rect(8, 4) }\nboss = extrude(p, 5)",
            {"at": ("6", "-3"), "long": ("60", "66")})  # fmt: skip
    text = (BLOCK + "h = hole(block.top, at: [at, 6], d: 8, depth: 12)\nframe f = axis(h, at: block.top)\n"
            "sketch p on f { r = ngon(4, across: 20) }\nboss = extrude(p, 5)")  # fmt: skip
    follows("a sketch on the axis of a hole", "param at: length = 9\n" + text, {"at": ("9", "-7")})


def slopes():
    wedge = "sketch side on xz { w = polygon([[0, 0], [40, 0], [40, high], [0, 8]]) }\nramp = extrude(side, 30, both: true)\n"
    corner = [V(0, -15, 0), V(40, -15, 0), V(40, -15, 22), V(0, -15, 8), V(0, -15, 0)]
    body = Part.Face(Part.makePolygon(corner)).extrude(V(0, 30, 0))
    up = V(40, 0, 14).normalize()
    way = V(-14, 0, 40).normalize()

    def foot(p):
        return p - way * (p - V(0, 0, 8)).dot(way)

    head = "param high: length = 22\n" + wedge
    shown("holes at points of the part on a face that slopes", head + "h = hole(ramp.side(edge[2]), at: [[18, 1, 13], [9, 5, 11]], d: 3, depth: 4)",
          body.cut(drill(3, 4, foot(V(18, 1, 13)), way * -1)).cut(drill(3, 4, foot(V(9, 5, 11)), way * -1)))  # fmt: skip
    follows("holes on a face that slopes", "param x: length = 20\n" + head +
            "h = hole(ramp.side(edge[2]), at: [[x, 0, 14], [9, 5, 11]], d: 3, depth: 4)",
            {"high": ("22", "15"), "x": ("20", "24")})  # fmt: skip
    text = "sketch p on ramp.side(edge[2]) at [x, 2, 17] { r = rect(8, 12, center: [1, 0]) }\npocket = cut(p, depth: 2)"
    # (seen from outside its x is level: along -y; its y goes up the slope)
    across = V(0, 0, 1).cross(way).normalize()
    at = foot(V(26, 2, 17))
    box = Part.makeBox(8, 12, 4, V(-3, -6, -2))
    box.transformShape(App.Placement(at, App.Rotation(across, way.cross(across), way, "ZXY")).toMatrix())
    doc, made = built({"a.part": part("param x: length = 26\n" + head + text)})
    left = apart(solid(made), body.cut(box))
    say(left < 1e-3 and len(made.findings) == 1 and "slopes" in made.findings[0]["reason"] and abs(way.cross(across).dot(up) - 1) < 1e-9,
        "a pocket on a face that slopes (%.2e mm3 off): %s" % (left, [f["reason"][:60] for f in made.findings]))  # fmt: skip
    close()
    follows("a pocket on a face that slopes", "param x: length = 26\n" + head + text, {"x": ("26", "21"), "high": ("22", "17")}, notes=True)
    shown("a sketch on the plane between two faces", BLOCK.replace("(60, 40)", "(60, 40, center: [4, 0])") +
          "sketch p on mid(block.left, block.right) { r = rect(6, 4, center: [2, 21]) }\nfin = extrude(p, 9)",
          Part.makeBox(60, 40, 20, V(-26, -20, 0)).fuse(Part.makeBox(9, 6, 4, V(4, -1, 19))))
    follows("a sketch on the plane between two faces", "param long: length = 60\n" + BLOCK.replace("60", "long") +
            "sketch cut_out on xz { r = rect(10, 50, center: [12, 0]) }\nslot = cut(cut_out)\n"
            "sketch p on mid(block.left, slot.wall(left)) { r = rect(6, 4, center: [2, 21]) }\nfin = extrude(p, 5, both: true)",
            {"long": ("60", "70")})  # fmt: skip


def groove(r, pitch, length, depth, root, half, internal=False):
    """What a thread takes away from a rod of radius r (a hole, for `internal`), by hand: in every cut across the axis
    lies the same area, the groove's width at each radius times the turn that it covers."""
    slope = math.tan(math.radians(half))

    def moment(x):  # the integral of rho * w(rho), w = root + 2 slope |rho - its bottom|
        bottom = r + depth if internal else r - depth
        sign = -1.0 if internal else 1.0
        return (root - sign * 2 * slope * bottom) * x * x / 2 + sign * 2 * slope * x**3 / 3

    low, high = (r, r + depth) if internal else (r - depth, r)
    return length * 2 * math.pi / pitch * (moment(high) - moment(low))


def threads():
    from fission180 import mass_exact, thread

    h = math.sqrt(3) / 2
    rod = "sketch base on xy { c = circle(d: 20) }\nfoot = extrude(base, 5)\nsketch s on foot.top { c = circle(d: d) }\nrod = extrude(s, 20)\n"

    def volume(text, gone, whole, what, limit=2e-4):
        doc, made = built({"a.part": part(text)})
        got = solid(made)
        found = whole - mass_exact.volume(got)
        say(not made.findings and abs(found - gone) < limit * whole and got.isValid() and len(got.Solids) == 1,
            "%s: %.3f mm3 taken away, %.3f by hand %s" % (what, found, gone, [f["reason"] for f in made.findings]))  # fmt: skip
        return doc, got

    whole = math.pi * (100 * 5 + 36 * 20)
    text = "param d: length = 12\n" + rod + "t = thread(rod.sides, from: rod.end, length: 13, pitch: 1.5)"
    doc, got = volume(text, groove(6, 1.5, 13, 5 / 8 * h * 1.5, 1.5 / 4, 30), whole, "a metric thread")
    low = got.common(Part.makeBox(40, 40, 7, V(-20, -20, 5))).Volume
    say(abs(low - math.pi * 36 * 7) < 1e-3, "it ends 13 mm below the top: %.4f mm3 of rod below it" % low)
    crest = max(math.hypot(v.X, v.Y) for v in got.Vertexes if v.Z > 6)
    say(abs(crest - 6) < 1e-6, "the rod keeps its size: %.6f" % (2 * crest))
    step = next(o for o in doc.Objects if thread.is_thread(o))
    say(step.Modeled and not step.LeftHanded and step.Label == "T", "it is one Thread step: %s" % step.Label)
    close()
    text = "param d: length = 30\n" + rod.replace("20) }", "50) }", 1) + "t = thread(rod.sides, pitch: 4, depth: 1.5, angle: 40 deg, root: 1.2, hand: left)"
    doc, got = volume(text, groove(15, 4, 20, 1.5, 1.2, 20), math.pi * (625 * 5 + 225 * 20), "a thread of one's own")
    step = next(o for o in doc.Objects if thread.is_thread(o))
    say(step.LeftHanded, "it is left-handed")
    close()
    text = "sketch b on xy { c = circle(d: 30) }\nnut = extrude(b, 12)\nh = hole(nut.top, at: [0, 0], d: 10)\nt = thread(h.wall, pitch: 2)"
    volume(text, groove(5, 2, 12, 5 / 8 * h * 2, 2 / 8, 30, True), math.pi * (225 - 25) * 12, "a thread in a hole")
    close()
    text = ("param d: length = 12\nparam p: length = 2\nparam long: length = 10\n" + rod +
            "c = chamfer(edges(rod.end), 1.5)\nt = thread(rod.sides, pitch: p, length: long, from: rod.end)")  # fmt: skip
    follows("a thread behind a chamfer", text, {"d": ("12", "14"), "p": ("2", "1.5"), "long": ("10", "13")}, limit=0.05)
    refused("a thread whose turns touch", "param d: length = 12\n" + rod + "t = thread(rod.sides, pitch: 1, depth: 1.5)", "next turn")
    refused("a length from no end", "param d: length = 12\n" + rod + "t = thread(rod.sides, pitch: 1, length: 9)", "which end")


def main():
    ran("holes", options, frames, slopes, threads)
