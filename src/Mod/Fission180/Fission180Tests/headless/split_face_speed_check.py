# SPDX-License-Identifier: LGPL-2.1-or-later
"""Split Face's look after every recompute keeps its answers per step (efficiency wave, S14-15:
split_face._Looks): an answer is given again only for the very same shape and the same lines,
and it is the answer _merged_away / _still_there give. Real FreeCAD, no window; run by
Fission180Tests/unit/test_split_face_speed_freecad.py. Prints "split check BAD <what>" for every
failed check, "split check done <n>" at the end and "split check time ..." for the record."""

import types

import FreeCAD as App
import Part

from Fission180Tests.headless import work_clock
from fission180 import split_face as sf

V = App.Vector
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("split check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def plate(nx, ny):
    big = Part.makeBox(20 + nx * 23, 20 + ny * 22, 20)
    cuts = [
        Part.makeBox(8, 8, 10, V(10 + ix * 23, 10 + iy * 22, 10))
        for ix in range(nx)
        for iy in range(ny)
    ]
    return big.cut(Part.makeCompound(cuts)) if cuts else big


def lines_on(shape):
    """A line that is an edge of the shape, one across its top face (no edge there: merged),
    one far away (on nothing)."""
    top = max(shape.Faces, key=lambda f: f.CenterOfMass.z)
    box = top.BoundBox
    edge = shape.Edges[0].copy()
    across = Part.LineSegment(
        V(box.XMin + 1, box.YMin + 1, box.ZMax), V(box.XMin + 1, box.YMax - 1, box.ZMax)
    )
    far = Part.LineSegment(V(500, 500, 500), V(501, 500, 500))
    return [edge, across.toShape(), far.toShape()]


class Counted:
    """Counts the calls of split_face's two looks while a check runs."""

    def __init__(self):
        self.calls = 0
        self.merged, self.still = sf._merged_away, sf._still_there_at

    def __enter__(self):
        def merged(lines, shape):
            self.calls += 1
            return self.merged(lines, shape)

        def still(lines, shape):
            self.calls += 1
            return self.still(lines, shape)

        sf._merged_away, sf._still_there_at = merged, still
        return self

    def __exit__(self, *_exc):
        sf._merged_away, sf._still_there_at = self.merged, self.still


def check_answers_and_memo():
    doc = types.SimpleNamespace(Name="SplitCheck")
    step = types.SimpleNamespace(Name="Pad001")
    shape = plate(2, 2)
    lines = lines_on(shape)
    want_merged = sf._merged_away(lines, shape)
    want_kept = sf._still_there(lines, shape)
    _print(want_merged is True, "a line across a face with no edge there: merged away")
    _print(
        len(want_kept) == 1 and want_kept[0] is lines[0], "only the line on an edge is still there"
    )
    with Counted() as counted:
        looks = sf._Looks(doc)
        got = (looks.merged_away(step, lines, shape), looks.still_there(step, lines, shape))
        _print(got[0] == want_merged and got[1] == want_kept, "first pass: the same answers")
        _print(counted.calls == 2, "first pass: worked out (%d)" % counted.calls)
        looks = sf._Looks(doc)  # the next settle: the same shape and lines (new line objects)
        again = [line.copy() for line in lines]
        got = (looks.merged_away(step, again, shape), looks.still_there(step, again, shape))
        _print(counted.calls == 2, "next pass, nothing changed: answered from the kept ones")
        _print(
            got[0] == want_merged and len(got[1]) == 1 and got[1][0] is again[0],
            "...the same answers, with this pass's lines",
        )
        looks = sf._Looks(doc)
        other = plate(2, 2)  # the step recomputed: a new shape, alike
        looks.merged_away(step, again, other)
        _print(counted.calls == 3, "a new shape (the step recomputed): worked out again")
        looks = sf._Looks(doc)
        moved = again[:1] + [again[1].translated(V(0, 1e-7, 0))] + again[2:]
        looks.merged_away(step, moved, other)
        _print(counted.calls == 4, "a line moved by 1e-7 mm: worked out again")
        looks = sf._Looks(doc)
        looks.merged_away(types.SimpleNamespace(Name="Pad002"), moved, other)
        _print(counted.calls == 5, "another step: its own answer")
        _print(
            ("Pad001", "merged") not in sf._LOOKS["SplitCheck"],
            "a step not looked at in a pass is let go",
        )
        sf.forget_looks("SplitCheck")
        _print("SplitCheck" not in sf._LOOKS, "a closed document's answers are let go")
    _print(
        sf._merged_away([], shape) is False and sf._still_there([], shape) == [],
        "no lines: nothing merged, nothing kept",
    )
    empty = Part.Shape()
    _print(
        sf._merged_away(lines, empty) is False and sf._still_there(lines, empty) == [],
        "an empty shape",
    )
    wire = Part.makePolygon([V(0, 0, 0), V(10, 0, 0), V(10, 10, 0)])
    _print(sf._merged_away(lines, wire) is False, "a shape with no faces: nothing merged")


def time_them():
    shape = plate(20, 15)
    lines = lines_on(shape)
    faces = shape.countElement("Face")

    def best(fn, runs=3):
        out = []
        for _ in range(runs):
            start = work_clock.start()
            fn()
            out.append(work_clock.since(start) * 1000.0)
        return min(out), max(out)

    step = types.SimpleNamespace(Name="Pad")
    doc = types.SimpleNamespace(Name="SplitTime")
    looks = sf._Looks(doc)
    looks.merged_away(step, lines, shape)
    looks.still_there(step, lines, shape)

    def settle():
        again = sf._Looks(doc)
        again.merged_away(step, lines, shape)
        again.still_there(step, lines, shape)

    old = best(lambda: (sf._merged_away(lines, shape), sf._still_there(lines, shape)))
    new = best(settle)
    sf.forget_looks("SplitTime")
    print(
        "split check time one later step per settle, %d faces: old %.0f..%.0f ms, "
        "unchanged step %.2f..%.2f ms" % (faces, old[0], old[1], new[0], new[1]),
        flush=True,
    )


def main(timing=False):
    for check in (check_answers_and_memo,) + ((time_them,) if timing else ()):
        try:
            check()
        except Exception as exc:
            _print(False, "%s raised %s" % (check.__name__, exc))
    print("split check done %d" % _count[0], flush=True)
