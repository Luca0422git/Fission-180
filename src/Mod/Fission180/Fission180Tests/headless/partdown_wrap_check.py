# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shapes that Partdown files bend round a cylinder (no window). Run by Fission180Tests/unit/test_partdown_freecad.py.
Prints "partdown OK|BAD <what>" per check and "partdown wrap done <n>".

A rectangle rolled on is a piece of a ring, whose angles are its lengths divided by the radius."""

import math

import Part

from Fission180Tests.headless.partdown_build_check import V, built, part, say, solid
from Fission180Tests.headless.partdown_features_check import close, follows, ran, refused, shown

CUP = "sketch c on xy { r = circle(d: 50) }\ncup = extrude(c, 30)\n"


def patch(low, high, z0, z1, r0, r1, front=-90.0, radius=25.0):
    """What a rectangle from `low` to `high` along the round and z0 to z1 up becomes between two radii."""
    turn = math.degrees(1.0 / radius)
    size, base, up = z1 - z0, V(0, 0, z0), V(0, 0, 1)
    outer = Part.makeCylinder(r1, size, base, up, (high - low) * turn)
    piece = outer.cut(Part.makeCylinder(r0, size, base, up)) if r0 else outer
    piece.rotate(V(0, 0, 0), up, front + low * turn)
    return piece


def rolled():
    cup = Part.makeCylinder(25, 30)
    label = "param high: length = 1.5\nparam far: length = 12\n" + CUP
    label += "sketch l on xz { r = rect(far + 3, 6, center: [3 + (far + 3) / 2, 11]) }\n"
    text = label + "raised = extrude(l, high, wrap: cup.sides)"
    shown("a label beside the middle", text, cup.fuse(patch(3, 18, 8, 14, 24, 26.5)), 1e-2)
    follows("a label beside the middle", text, {"high": ("1.5", "2.5"), "far": ("12", "40")}, 1e-2)
    text = label + "sunk = cut(l, depth: high, wrap: cup.sides)"
    shown("a label sunk in", text, cup.cut(patch(3, 18, 8, 14, 23.5, 27)), 1e-2)
    text = CUP + "sketch l on yz { r = rect(10, 6, center: [35, 15]) }\nraised = extrude(l, 1, wrap: cup.sides)"
    shown("further round than the cup is wide, from the side", text, cup.fuse(patch(30, 40, 12, 18, 24, 26, front=0)), 1e-2)
    row = "raised = extrude(l, 1, wrap: cup.sides)"
    text = CUP + "sketch l on xz { " + "\n".join("r%d = rect(12, 4, center: [%d, 10])" % (i, 30 * i) for i in range(5)) + " }\n" + row
    ring = cup
    for i in range(5):
        ring = ring.fuse(patch(30 * i - 6, 30 * i + 6, 8, 12, 24, 26))
    shown("a row that is nearly a whole turn long", text, ring, 1e-2)


def inside():
    ring = Part.makeCylinder(25, 30).cut(Part.makeCylinder(20, 30))
    text = CUP + "sketch b on xy { r = circle(d: 40) }\nbore = cut(b)\nsketch l on xz { r = rect(10, 6, center: [7, 11]) }\n"
    # read from the front it lies on the far side, and there +x is still to the right
    far = patch(-12, -2, 8, 14, 19, 21, front=90, radius=20)
    shown("inside a ring", text + "raised = extrude(l, 1, wrap: bore.walls)", ring.fuse(far.cut(Part.makeCylinder(30, 30).cut(Part.makeCylinder(20, 30)))), 1e-2)  # fmt: skip


def names():
    text = CUP + "sketch l on xz { r = rect(10, 6, center: [0, 15]) }\nraised = extrude(l, 2, wrap: cup.sides)\n"
    _doc, made = built({"a.part": part(text + "soft = fillet(edges(raised.end, raised.sides), 0.5)")})
    if say(not made.findings, "the edges of a label can be rounded %s" % [f["reason"] for f in made.findings]):
        whole = Part.makeCylinder(25, 30).fuse(patch(-5, 5, 12, 18, 24, 27))
        less = whole.Volume - solid(made).Volume
        around = 2 * (10 * 27 / 25.0 + 6)
        say(0 < less < 0.25 * (1 - math.pi / 4) * around * 1.1 and less > 0.25 * (1 - math.pi / 4) * around * 0.8,
            "... all four of them (%.4f mm3 less)" % less)  # fmt: skip
    close()


def not_told():
    cone = "sketch c on xz { r = polygon([[0, 0], [25, 0], [20, 30], [0, 30]]) }\ncup = revolve(c, axis: y)\n"
    label = "sketch l on xz { r = rect(10, 6, center: [0, 15]) }\n"
    refused("a label on a cone", cone + label + "raised = extrude(l, 1, wrap: cup.near([22.5, 0, 15]))", "another face than a cylinder")
    beside = "sketch l on xz(5) { r = rect(10, 6, center: [0, 15]) }\n"
    refused("a sketch beside the axis", CUP + beside + "raised = extrude(l, 1, wrap: cup.sides)", "through the axis")
    high = "sketch l on xz { r = rect(10, 6, center: [0, 29]) }\n"
    refused("a label over the rim", CUP + high + "raised = extrude(l, 1, wrap: cup.sides)", "past the edge")
    wavy = "[[[-40, -30, 9], [40, -30, 12]], [[-40, 30, 12], [40, 30, 9]]]"
    for what, line in (("a panel", "skin(%s, thick: 1)" % wavy), ("a sewn body", "sew([%s])" % wavy),
                       ("a cut with a surface", "cut(surface: %s, toward: [0, 0, 1])" % wavy),
                       ("faces moved to a surface", "move(cup.end, to: wave)")):  # fmt: skip
        refused(what, CUP + "let wave = %s\nx = " % wavy + line, "not how it runs between them")
    refused("a smooth face over a hole", CUP + "x = fill(cup.end)", "how high the new face stands")


def main():
    ran("wrap", rolled, inside, names, not_told)
