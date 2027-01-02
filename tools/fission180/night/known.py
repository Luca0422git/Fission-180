#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Checks the calculated half of the night runs (README.md) against parts whose volume anybody can work out by hand:
a test whose own sums are wrong finds bugs that are none. numpy only; night.py runs it first and stops when one is off.

    known.py        prints the parts, exit code 1 when one is wrong"""

import math
import sys

import recipe as recipes
import sums

PI = math.pi
CORNER = 1.0 - PI / 4.0  # what a round takes off a square corner, for a radius of 1

BLOCK = {"id": "b", "do": "extrude", "op": "base", "plane": "XY", "offset": 0, "distance": 20,
         "shape": {"kind": "rect", "at": [0, 0], "size": [60, 40]}}  # fmt: skip
DISC = {"id": "b", "do": "extrude", "op": "base", "plane": "XY", "offset": 0, "distance": 20,
        "shape": {"kind": "circle", "at": [0, 0], "d": 50}}  # fmt: skip
HOLE = {"id": "h", "do": "hole", "on": {"step": "b", "end": "top"}, "at": [[0, 0]], "d": 10, "through": True}


def corners(points, plane="XY"):
    return {"id": "b", "do": "extrude", "op": "base", "plane": plane, "offset": 0, "distance": 10,
            "shape": {"kind": "corners", "at": [0, 0], "corners": points}}  # fmt: skip


def corner(**more):
    return dict({"id": "c", "do": "corner", "of": "b"}, **more)


def shell(*ends, thick=2):
    return {"id": "s", "do": "shell", "thick": thick, "open": list(ends)}


def boss(across, **more):
    return dict({"id": "o", "do": "extrude", "op": "join", "plane": "XY", "on": {"step": "b", "end": "top"},
                 "distance": 10, "shape": {"kind": "circle", "at": [0, 0], "d": across}}, **more)  # fmt: skip


L = corners([[0, 0], [60, 0], [60, 20], [20, 20], [20, 50], [0, 50]])
U = corners([[0, 0], [60, 0], [60, 40], [45, 40], [45, 10], [15, 10], [15, 40], [0, 40]], "XZ")


def rounded(length, width, height, r):
    """A box whose four top edges are round."""
    return length * width * height - CORNER * r * r * 2 * (length + width) + 4 * r**3 * (5 / 3 - PI / 2)


def rim_round(radius, size):
    """What a round takes off the rim of a disc (Pappus: its cross-section times the way of its middle). The
    cross-section is a square without a quarter of a circle, and so is its middle."""
    inward = size * (0.5 - PI / 4.0 * (1.0 - 4.0 / (3.0 * PI))) / CORNER
    return size * size * CORNER * 2.0 * PI * (radius - inward)


def parts():
    """[(name, steps, volume)]"""
    slope = 25 - 20 * math.tan(math.radians(10))
    # (a boss that gets narrower by 10 degrees, and its hollow: from 2 mm under the face to 2 mm under the boss's top)
    steep = math.tan(math.radians(10))
    cone = lambda one, two, long: PI * long * (one * one + one * two + two * two) / 3.0  # noqa: E731
    wall = 6 - 2 / math.cos(math.radians(10))
    cones = 48000 - 56 * 36 * 16 + cone(6, 6 - 10 * steep, 10) - cone(wall + 2 * steep, wall - 8 * steep, 10)
    # (what is left of the bevel is as thick as the walls: the hollow gets narrower for the last 1.83 mm)
    slant = lambda most, deep: sum(  # noqa: E731  (a box of 60 x 40 whose sides lean in by up to `most` on top)
        (60 - 2 * (most - b)) * (40 - 2 * (most - b)) for b in (deep * (k + 0.5) / 2000 for k in range(2000))) * deep / 2000
    last = 1 + 2 * math.sqrt(2.0) - 2
    rim = 60 * 40 * 19 + slant(1, 1) - 56 * 36 * (18 - last) - slant(1 + 2 * math.sqrt(2.0), last)
    tip = 5 / math.tan(math.radians(59))
    turned = {"id": "b", "do": "turn", "op": "base",
              "shape": {"kind": "corners", "at": [0, 0],
                        "corners": [[5, 0], [20, 0], [20, 8], [12, 8], [12, 30], [5, 30]]}}  # fmt: skip
    inner = lambda kind, size: corner(kind=kind, size=size, what="upright", corners=[3])  # noqa: E731
    hollow = 18000 - (56 * 16 + 16 * 30) * 8  # (the L with walls of 2, open on top)
    # (the hollow's corner over an inside corner of the L is sharp; a round of 4 there is one of 6 for the hollow, and
    # a bevel of 4 cuts it off at the same angle, 2 mm further in)
    bevelled = (4.0 + 2.0 * (2.0 - math.sqrt(2.0))) ** 2 / 2.0
    return [
        ("a block with a hole", [BLOCK, HOLE], 48000 - PI * 25 * 20),
        ("an L", [L], 18000),
        ("a U, standing", [U], (60 * 40 - 30 * 30) * 10),
        ("four rounds", [BLOCK, corner(kind="round", size=5, what="upright", corners=[0, 1, 2, 3])],
         48000 - 4 * CORNER * 25 * 20),
        ("two bevels", [BLOCK, corner(kind="bevel", size=4, what="upright", corners=[0, 2])], 48000 - 2 * 8 * 20),
        ("the L's inside corner round", [L, inner("round", 6)], 18000 + CORNER * 36 * 10),
        ("the L's inside corner bevelled", [L, inner("bevel", 6)], 18000 + 18 * 10),
        ("a disc with a round rim", [DISC, corner(kind="round", size=4, what="top")], PI * 625 * 20 - rim_round(25, 4)),
        ("a disc with a bevelled rim", [DISC, corner(kind="bevel", size=4, what="top")],
         PI * 625 * 16 + PI * 4 / 3 * (625 + 21 * 21 + 25 * 21)),
        ("an open box", [BLOCK, shell("top")], 48000 - 56 * 36 * 18),
        ("an open box with a bevelled rim", [BLOCK, corner(kind="bevel", size=1, what="top"), shell("top")], rim),
        ("an open box with a small round rim", [BLOCK, corner(kind="round", size=1, what="top"), shell("top")],
         rounded(60, 40, 20, 1) - 56 * 36 * 18),
        ("an open box with a large round rim", [BLOCK, corner(kind="round", size=6, what="top"), shell("top")],
         rounded(60, 40, 20, 6) - rounded(56, 36, 16, 4) - 48 * 28 * 2),
        ("a closed box", [BLOCK, shell()], 48000 - 56 * 36 * 16),
        ("a hollow box with a boss", [BLOCK, boss(12), shell()], 48000 - 56 * 36 * 16 + PI * (36 - 16) * 10),
        ("a hollow box with a tapered boss", [BLOCK, boss(12, taper=-10.0), shell()], cones),
        ("a hollow box with a row of bosses",
         [BLOCK, dict(boss(6), shape={"kind": "circle", "at": [-20, 5], "d": 6}),
          {"id": "r", "do": "row", "of": ["o"], "uses": ["o"], "by": [[12, 0], 3]}, shell()],
         48000 - 56 * 36 * 16 + 3 * PI * (9 - 1) * 10),
        ("a hollow L", [L, shell("top")], hollow),
        ("a hollow L, inside corner round", [L, inner("round", 4), shell("top")],
         hollow + CORNER * 16 * 10 - CORNER * 36 * 8),
        ("a hollow L, inside corner bevelled", [L, inner("bevel", 4), shell("top")], hollow + 8 * 10 - bevelled * 8),
        ("a cone", [dict(DISC, taper=-10)], PI * 20 / 3 * (625 + slope**2 + 25 * slope)),
        ("a countersunk hole", [BLOCK, dict(HOLE, head="sink", head_d=16, head_angle=90)],
         48000 - PI * 25 * 20 - (PI * (64 + 25 + 40) - PI * 25 * 3)),
        ("a counterbored hole with a tip",
         [BLOCK, dict(HOLE, through=False, depth=10, tip=118, head="bore", head_d=16, head_deep=4)],
         48000 - PI * 25 * 10 - PI * 25 * tip / 3 - PI * (64 - 25) * 4),
        ("two rows of holes",
         [BLOCK, dict(HOLE, at=[[-20, -10]], d=5), {"id": "p", "do": "row", "of": ["h"], "by": [[12, 0], 4], "and": [[0, 20], 2]}],
         48000 - 8 * PI * 6.25 * 20),
        ("a boss with a copy beside it, rounded",
         [BLOCK, boss(0, shape={"kind": "rect", "at": [15, 0], "size": [12, 10]}), {"id": "p", "do": "around", "of": ["o"], "n": 2},
          corner(of="o", kind="round", size=2, what="upright", corners=[0, 1, 2, 3])],
         48000 + 2 * 1200 - CORNER * 4 * 4 * 10),
        ("a turned part", [turned], PI * ((400 - 25) * 8 + (144 - 25) * 22)),
    ]  # fmt: skip


def without_answer():
    """[(name, steps)]: the sums have no right answer for these, and have to say so (they are never made up then)."""
    half = {"id": "p", "do": "around", "of": ["o"], "n": 2}
    bar = boss(0, shape={"kind": "rect", "at": [0, 0], "size": [30, 10]})
    bevel = corner(id="t", of="o", kind="bevel", size=3, what="top")  # (the copy has none: it does something)
    return [
        ("a boss under its own copy, rounded", [BLOCK, bar, bevel, half, corner(of="o", kind="round", size=2, what="upright", corners=[0, 1, 2, 3])]),
    ]  # fmt: skip


def wrong(say=lambda text: None):
    """The names of the parts whose calculated volume is not the right one."""
    out = []
    for name, steps in without_answer():
        ok = recipes.makeable(steps[:-1]) and not recipes.makeable(steps)
        say("%-36s has no calculated answer%s" % (name, "" if ok else "   WRONG"))
        if not ok:
            out.append(name)
    for gap in (0.14, -0.5):  # the wall round a blind hole (5 + 2 mm) beside the block's own (2 mm)
        name = "a shelled hole %+.2f mm from the wall" % gap
        ok = recipes.falls_apart([BLOCK, dict(HOLE, at=[[0, 11 - gap]], through=False, depth=8), shell("top")]) == (gap > 0)
        say("%-36s %s%s" % (name, "hangs on nothing" if gap > 0 else "holds", "" if ok else "   WRONG"))
        if not ok:
            out.append(name)
    for name, steps, want in parts():
        have, may = sums.volume(recipes.Part(steps), recipes.box_of(steps))
        ok = abs(have - want) < may and recipes.makeable(steps)
        say("%-36s %10.1f, by hand %10.1f (may be off %.1f)%s" % (name, have, want, may, "" if ok else "   WRONG"))
        if not ok:
            out.append(name)
    return out


if __name__ == "__main__":
    sys.exit(1 if wrong(print) else 0)
