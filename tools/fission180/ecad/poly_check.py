#!/usr/bin/env python3
"""Checks fission180/ecad/poly.py against shapely (the judge): thousands of random and nasty cases, and the speed.

    <a python with shapely> tools/fission180/ecad/poly_check.py [cases] [seed]     (FreeCAD's own python has it)

For each case and operation: the area of the symmetric difference of the two answers must be no more than what rounding to
whole numbers can move (the length of the edges times about two units), and what comes out must be sound polygons.
"""

import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src/Mod/Fission180"))

import shapely  # noqa: E402
from shapely.geometry import MultiPolygon, Polygon  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

from fission180.ecad import poly  # noqa: E402


def judge(polygons):
    made = [Polygon(p[0], p[1:]) for p in polygons if len(p[0]) > 2]
    return (
        unary_union([shapely.make_valid(one) if not one.is_valid else one for one in made])
        if made
        else Polygon()
    )


def blob(rnd, x, y, size, corners, whole=1):
    """A ring round (x, y) that does not cross itself."""
    turns = sorted(rnd.uniform(0, 2 * math.pi) for _ in range(corners))
    return [
        (round((x + size * rnd.uniform(0.3, 1) * math.cos(t)) / whole) * whole,
         round((y + size * rnd.uniform(0.3, 1) * math.sin(t)) / whole) * whole) for t in turns]  # fmt: skip


def case(rnd):
    """A list of polygons of one kind of trouble."""
    kind = rnd.randrange(7)
    room = rnd.choice([6, 12, 40, 1000, 10**6, 10**8])
    many = rnd.choice([1, 2, 5, 25])
    out = []
    for _ in range(many):
        x, y = rnd.randrange(room), rnd.randrange(room)
        size = max(2, room // rnd.choice([1, 2, 5]))
        if kind == 0:  # triangles on a coarse grid: many equal, touching, collinear edges
            out.append([[(rnd.randrange(room), rnd.randrange(room)) for _ in range(3)]])
        elif kind == 1:  # rectangles side by side and on each other
            step = max(1, room // 6)
            a, b = rnd.randrange(6) * step, rnd.randrange(6) * step
            c, d = a + step * rnd.randrange(1, 4), b + step * rnd.randrange(1, 4)
            out.append([[(a, b), (c, b), (c, d), (a, d)]])
        elif kind == 2:
            out.append([blob(rnd, x, y, size, rnd.randrange(3, 40))])
        elif kind == 3:  # with a hole
            ring = [
                (
                    x + round(size * math.cos(t / 9 * math.pi)),
                    y + round(size * math.sin(t / 9 * math.pi)),
                )
                for t in range(18)
            ]
            out.append([ring, [(x + (p - x) // 2, y + (q - y) // 2) for p, q in ring]])
        elif kind == 4:  # the same one again, moved by 0 or 1
            ring = out[0][0] if out else blob(rnd, x, y, size, 12)
            a, b = rnd.randrange(2), rnd.randrange(2)
            out.append([[(p + a, q + b) for p, q in ring]])
        elif kind == 5:  # thin slivers
            a, b = rnd.randrange(room), rnd.randrange(room)
            out.append(
                [
                    [
                        (x, y),
                        (a, b),
                        (a + rnd.randrange(3), b + rnd.randrange(3)),
                        (x + rnd.randrange(3), y),
                    ]
                ]
            )
        else:  # round things
            n = rnd.choice([8, 16, 32])
            out.append([[(x + round(size * math.cos(2 * math.pi * t / n)), y + round(size * math.sin(2 * math.pi * t / n))) for t in range(n)]])  # fmt: skip
    return [p for p in out if Polygon(p[0], p[1:]).is_valid and abs(poly.ring_area(p[0])) > 0]


def sound(polygons):
    for p in polygons:
        one = Polygon(p[0], p[1:])
        if not one.is_valid:
            return shapely.is_valid_reason(one)
        if poly.ring_area(p[0]) <= 0 or any(poly.ring_area(h) >= 0 for h in p[1:]):
            return "a ring turns the wrong way"
    made = [Polygon(p[0], p[1:]) for p in polygons]
    if len(made) > 1 and not MultiPolygon(made).is_valid:
        return "polygons overlap: " + shapely.is_valid_reason(MultiPolygon(made))
    return ""


def compare(name, got, want, loose):
    wrong = sound(got)
    mine = judge(got) if wrong else MultiPolygon([Polygon(p[0], p[1:]) for p in got])
    off = mine.symmetric_difference(want).area
    return wrong or (
        ""
        if off <= loose
        else "%s: off by %g, allowed %g (area %g)" % (name, off, loose, want.area)
    )


def cases_only(cases, seed):
    """The random cases; how many were wrong."""
    bad = 0
    for number in range(seed, seed + cases):
        rnd = random.Random(number)
        a, b = case(rnd), case(rnd)
        if not a:
            continue
        sa, sb = judge(a), judge(b)
        edge = sa.length + sb.length + sum(Polygon(p[0], p[1:]).length for p in a + b)
        loose = 2.0 * edge + 4
        jobs = [
            ("union", lambda: poly.union(a, b), lambda: sa.union(sb), loose),
            ("difference", lambda: poly.difference(a, b), lambda: sa.difference(sb), loose),
            ("intersection", lambda: poly.intersection(a, b), lambda: sa.intersection(sb), loose),
            ("exclusive", lambda: poly.exclusive(a, b), lambda: sa.symmetric_difference(sb), loose),
        ]
        reach = math.sqrt(sa.area + 1) * rnd.choice([0.02, 0.05, 0.2])
        by = max(3, round(reach))
        fine = max(1, by // 60)
        full = {"quad_segs": 200}
        jobs.append(
            (
                "grown",
                lambda: poly.offset(a, by, fine),
                lambda: sa.buffer(by, **full),
                (edge + 7 * by * len(a)) * (fine + 2.5) + 10,
            )
        )
        ua = poly.union(a)
        jobs.append(
            (
                "shrunk",
                lambda: poly.offset(ua, -by, fine),
                lambda: judge(ua).buffer(-by, **full),
                (edge + 7 * by * len(a)) * (fine + 2.5) + 10,
            )
        )
        for name, mine, theirs, allowed in jobs:
            try:
                wrong = compare(name, mine(), theirs(), allowed)
            except Exception as error:
                if isinstance(error, shapely.errors.GEOSException):
                    continue
                wrong = "%s: %s: %s" % (name, type(error).__name__, error)
            if wrong:
                bad += 1
                print("seed %d: %s: %s" % (number, name, wrong))
    return bad


def main(cases=3000, seed=1):
    bad = cases_only(cases, seed)
    print("%d cases, %d wrong" % (cases, bad))
    rnd = random.Random(5)
    many = [[[(x + round(400_000 * math.cos(t * math.pi / 8)), y + round(400_000 * math.sin(t * math.pi / 8))) for t in range(16)]]
            for x, y in ((rnd.randrange(60_000_000), rnd.randrange(60_000_000)) for _ in range(5000))]  # fmt: skip
    start = time.time()
    made = poly.union(many)
    took = time.time() - start
    want = unary_union([Polygon(p[0]) for p in many])
    print(
        "union of 5000 discs of 16 corners: %.2f s, %d polygons, area %.9f of shapely's"
        % (took, len(made), poly.area(made) / want.area)
    )
    start = time.time()
    shrunk = poly.offset(made, -100_000)
    print(
        "shrunk: %.2f s; sound: %s" % (time.time() - start, sound(shrunk) or sound(made) or "yes")
    )
    return bad


if __name__ == "__main__":
    sys.exit(1 if main(*(int(one) for one in sys.argv[1:])) else 0)
