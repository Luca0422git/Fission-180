# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillets that change or lie between faces and chamfers with two sizes from Partdown files (no window). Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown rounds done <n>"."""

import math

import Part

from Fission180Tests.headless.partdown_again_check import bring, bring_up, new_doc
from Fission180Tests.headless.partdown_build_check import V, built, part, say, solid
from Fission180Tests.headless.partdown_features_check import close, follows, ran, refused, shown
from Fission180Tests.headless.partdown_holes_check import BLOCK, block
from Fission180Tests.headless.partdown_update_check import step

BACK = "edges(near: [0, 20, 20])"  # the block's long edge at the top and the back

BOTH = """partdown 2
assembly "Both" {
    use one = part("one.part")
    use two = part("two.part")
}
"""


def round_off(base, r, y=20.0, z=20.0, x0=-30.0, x1=30.0):
    """`base` without what lies outside a round of its edge along x at y, z."""
    corner = Part.makeBox(x1 - x0, r, r, V(x0, y - r, z - r)).cut(Part.makeCylinder(r, x1 - x0, V(x0, y - r, z - r), V(1, 0, 0)))
    return base.cut(corner)


def spots(face):
    """Points all over a face."""
    u0, u1, v0, v1 = face.ParameterRange
    points = [face.valueAt(u0 + (u1 - u0) * i / 8.0, v0 + (v1 - v0) * j / 8.0) for i in range(9) for j in range(9)]
    return [p for p in points if face.isInside(p, 1e-6, True)]


def wide(shape, x):
    """How much of the top the round of the back edge takes at x."""
    tops = [v.Point.y for v in shape.slice(V(1, 0, 0), x)[0].Vertexes if abs(v.Point.z - 20) < 1e-4]
    return 20 - max(tops)


def changing():
    base = block()
    edge = next(e for e in base.Edges if (e.CenterOfMass - V(0, 20, 20)).Length < 1e-6)
    both = [base.makeFillet(1.5, 6.0, [edge]), base.makeFillet(6.0, 1.5, [edge])]
    direct = next(s for s in both if abs(wide(s, -29.99) - 1.5) < 1e-2)  # (which end of the edge OpenCASCADE calls the first)
    text = "param big: length = 6\n" + BLOCK + "f = fillet(%s, [big, 1.5], at: [[30, 20, 20], [-30, 20, 20]])" % BACK
    _doc, made = built({"a.part": part(text)})
    if say(not made.findings, "a radius from 1.5 to 6 %s" % [f["reason"] for f in made.findings]):
        shape = solid(made)  # (two wavy faces that lie on each other: FreeCAD cannot subtract them)
        away = max(direct.distToShape(Part.Vertex(p))[0] for f in shape.Faces if type(f.Surface).__name__ != "Plane" for p in spots(f))
        say(abs(shape.Volume - direct.Volume) < 1e-3 and away < 1e-4, "... as OpenCASCADE makes it (%.1e mm3, %.1e mm)" % (
            shape.Volume - direct.Volume, away))  # fmt: skip
    close()
    follows("a radius from 1.5 to 6", text, {"big": ("6", "3")})
    _doc, made = built({"a.part": part(BLOCK + "f = fillet(%s, [2, 5, 3], at: [[-30, 20, 20], [6, 20, 20], [30, 20, 20]])" % BACK)})
    if say(not made.findings, "three radii %s" % [f["reason"] for f in made.findings]):
        shape = solid(made)
        for x, r in ((-29.99, 2), (6, 5), (29.99, 3)):
            say(abs(wide(shape, x) - r) < 2e-2, "at %g it is %g wide (%.4f)" % (x, r, wide(shape, x)))
    close()
    refused("a radius on a part of its edge", BLOCK + "f = fillet(%s, [2, 5], at: [[-30, 20, 20], [6, 20, 20]])" % BACK, "outside its first")
    refused("a point beside its edge", BLOCK + "f = fillet(%s, [2, 5], at: [[-30, 20, 20], [30, 19, 20]])" % BACK, "does not lie on the edge")


def plain():
    text = "param r: length = 4\n" + BLOCK
    shown("a radius with a parameter", text + "f = fillet(%s, r / 2)" % BACK, round_off(block(), 2))
    follows("the radius", text + "f = fillet(%s, r / 2)" % BACK, {"r": ("4", "7")})
    follows("a chamfer", text + "f = chamfer(%s, r)" % BACK, {"r": ("4", "7")})


def between():
    ridge = BLOCK + "sketch up on block.top { r = rect(8, 40) }\nridge = extrude(up, high)\n"
    ridge = "param high: length = 25\n" + ridge
    half = Part.makeBox(8, 40, 21, V(-4, -20, 20)).fuse(Part.makeCylinder(4, 40, V(0, -20, 41), V(0, 1, 0)))
    text = ridge + "f = fillet(full: ridge.top, between: [ridge.right, ridge.left])"
    shown("the whole top of a wall", text, block().fuse(half))
    follows("the whole top of a wall", text, {"high": ("25", "12")})
    corner = Part.makeBox(9, 40, 9, V(21, -20, 11)).cut(Part.makeCylinder(9, 40, V(21, -20, 11), V(0, 1, 0)))
    text = "param r: length = 9\n" + BLOCK + "f = fillet(between: [block.right, block.top], r: r)"
    shown("between two faces that meet", text, block().cut(corner))
    text = "param r: length = 9\n" + BLOCK + "c = chamfer(edges(block.top, block.right), 4)\nf = fillet(between: [block.right, block.top], r: r)"
    shown("over a chamfer between them", text, block().cut(corner))
    follows("over a chamfer between them", text, {"r": ("9", "12")})
    refused("too small to reach over the chamfer", text.replace("= 9", "= 3"), "too small")
    notch = "sketch n on block.top { r = rect(20, 12, center: [25, 0]) }\nnotch = cut(n, depth: 15)\n"
    base = block().cut(Part.makeBox(20, 12, 15, V(15, -6, 5)))
    text = BLOCK + notch + "f = fillet(between: [block.right, block.top], r: 3%s)"
    refused("two places without a point", text % "", "2 places")
    one = Part.makeBox(3, 14, 3, V(27, 6, 17)).cut(Part.makeCylinder(3, 14, V(27, 6, 17), V(0, 1, 0)))
    shown("one of two places", text % ", near: [30, 15, 20]", base.cut(one))


def frustum(inset, down):
    """The block with a chamfer round its top: so far in on the top, so far down on the sides."""
    def ring(z, d):
        points = [V(x, y, z) for x, y in ((-30 + d, -20 + d), (30 - d, -20 + d), (30 - d, 20 - d), (-30 + d, 20 - d))]
        return Part.makePolygon(points + points[:1])

    return Part.makeBox(60, 40, 20 - down, V(-30, -20, 0)).fuse(Part.makeLoft([ring(20 - down, 0), ring(20, inset)], True, True))


def uneven():
    text = "param a: length = 1.5\nparam b: length = 4\n" + BLOCK + "c = chamfer(edges(block.top, block.sides), [a, b], along: %s)"
    shown("two sizes, the first on the top", text % "block.top", frustum(1.5, 4))
    shown("two sizes, the first on the sides", text % "block.sides", frustum(4, 1.5))
    follows("two sizes", text % "block.top", {"a": ("1.5", "3"), "b": ("4", "2.5")})
    text = "param tilt: angle = 60 deg\n" + BLOCK + "c = chamfer(edges(block.top, block.sides), 2, along: block.top, angle: tilt)"
    shown("a size and an angle", text, frustum(2, 2 * math.tan(math.radians(60))))
    follows("a size and an angle", text, {"tilt": ("60 deg", "35 deg")})
    refused("two sizes that no face tells apart", BLOCK + "c = chamfer(edges(block.top, block.right), [1, 2], along: block.top + block.right)",
            "one of the two faces")  # fmt: skip
    soft = BLOCK + "v = fillet(edges(block, vertical), 6)\n"
    refused("a chamfer that is to end", soft + "c = chamfer(edges(block.top, block.front), 1, run_on: false)", "always runs on")


def brought_up():
    """A newer file changes the sizes of the steps that stand there, and a size changed by hand stays."""
    uneven = BLOCK + """c = chamfer(edges(block.top, block.sides), [%s, 4], along: block.top)
a = chamfer(edges(block.bottom, block.sides), %s, along: block.sides, angle: 50 deg)
"""
    radii = BLOCK + "f = fillet(" + BACK + ", [%s, 5, 3], at: [[30, 20, 20], [6, 20, 20], [-30, 20, 20]])"
    doc = new_doc("Rounds")
    
    def texts(c, a, f):
        return {"one.part": part(uneven % (c, a)), "two.part": part(radii % f), "main.asm": BOTH}

    bring(doc, texts(1.5, 3, 1))
    keys = ("one.part#c", "one.part#a", "two.part#f")
    known = [step(doc, key).ID for key in keys]
    _found, report = bring_up(doc, texts(2, 2.5, 4))
    c, a, f = (step(doc, key) for key in keys)
    say(report["ok"] and [o.ID for o in (c, a, f)] == known, "the steps are the same ones after the update")
    sizes = [float(getattr(o, p)) for o, p in ((c, "Size1"), (c, "SizeB1"), (a, "Size1"), (a, "Angle1"))]
    say(sizes == [2.0, 4.0, 2.5, 50.0], "their sizes are the new ones %s" % sizes)
    radii_now = [float(getattr(f, p)) for p in ("StartRadius1", "PointRadius1_1", "EndRadius1")]
    say(radii_now in ([4.0, 5.0, 3.0], [3.0, 5.0, 4.0]), "and the three radii too %s" % radii_now)
    a.Angle1 = 40
    doc.recompute()
    bring_up(doc, texts(1, 2.5, 4))
    c, a = (step(doc, key) for key in keys[:2])
    say(float(a.Angle1) == 40.0 and float(c.Size1) == 1.0, "an angle changed by hand stays (%s, %s)" % (a.Angle1, c.Size1))
    close()


def main():
    ran("rounds", plain, changing, between, uneven, brought_up)
