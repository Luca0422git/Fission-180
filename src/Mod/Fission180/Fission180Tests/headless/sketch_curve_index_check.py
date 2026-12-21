# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools that take a sketch curve take get_sketch's index (curve: i, from 0) or the
sketch's n-th edge (edge: n, from 1), and say so when a number is out of range (AI report
2026-12-20, issue 7: split_body with edge 0 said "The splitting tool no longer exists"). In
real FreeCAD without a window; run by Fission180Tests/unit/test_sketch_curve_index_freecad.py.
Prints "curve index BAD <what>" for every failed check and "curve index done <n>" at the end.

A 40 x 10 x 10 box; a sketch on XY with a construction line (curve 0), a short line (curve 1)
and a line across the box at x = 20 (curve 2). split_body edge 0: refused, out of range;
curve 0: refused, a construction curve; curve 2: two 2000 mm3 halves. get_design says the
split-off body follows the box's earlier steps, and it does (the box made 20 high). A pipe
along curve 1 of a sketch.
"""

import json
import os

import FreeCAD as App

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("curve index %s %s" % ("ok" if ok else "BAD", what), flush=True)


def main():
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    try:
        run()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised %s: %s" % (type(exc).__name__, exc))
    print("curve index done %d" % _count[0], flush=True)


def run():
    from fission180 import bodies
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, args):
        return headless.call(tool, args, host)

    call("new_design", {})
    call("primitive", {"kind": "box", "plane": "XY", "length": 40, "width": 10, "height": 10})
    answer = call("create_sketch", {"plane": "XY", "geometry": [{"line": [0, -5, 40, -5]}]})
    doc = App.ActiveDocument
    sketch = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"][0].Name
    doc.getObject(sketch).toggleConstruction(0)  # curve 0: a construction line
    doc.recompute()
    curves = [{"line": [-5, 5, 5, 5]}, {"line": [20, -5, 20, 15]}]
    answer = call("add_to_sketch", {"sketch": sketch, "curves": curves})
    _print(not answer["is_error"], "the sketch: %s" % answer["text"][:200])
    split = {"body": "Primitive1"}

    answer = call("split_body", dict(split, tool={"sketch": sketch, "edge": 0}))
    text = answer["text"]
    _print(
        answer["is_error"] and "out of range" in text and "curve" in text,
        "edge 0: refused, out of range: %s" % text[:300],
    )
    answer = call("split_body", dict(split, tool={"sketch": sketch, "curve": 0}))
    _print(
        answer["is_error"] and "construction" in answer["text"],
        "curve 0 (construction): refused: %s" % answer["text"][:300],
    )
    answer = call("split_body", dict(split, tool={"sketch": sketch, "curve": 2}))
    _print(not answer["is_error"], "curve 2: split: %s" % answer["text"][:300])
    one = bodies.body_of(doc.getObject("Primitive1"))
    others = [b for b in bodies.solid_bodies(doc) if b is not one]
    volumes = sorted(round(b.Shape.Volume, 3) for b in [one] + others)
    _print(volumes == [2000, 2000], "two halves at x = 20: %s" % volumes)

    answer = call("get_design", {})
    data = json.loads(answer["text"][answer["text"].index("{") :])
    made = [r.get("made_by", "") for r in data["bodies"] if r["id"] != one.Name]
    _print(len(made) == 1 and "follows" in made[0], "get_design says the piece follows: %s" % made)
    call("edit_step", {"step": "Primitive1", "set": {"height": 20}})
    volumes = sorted(round(b.Shape.Volume, 3) for b in [one] + others)
    _print(volumes == [4000, 4000], "the box made 20 high: both pieces follow: %s" % volumes)

    path = call(
        "create_sketch",
        {"plane": "XZ", "geometry": [{"line": [0, 0, 1, 0]}, {"line": [60, 0, 60, 30]}]},
    )
    _print(not path["is_error"], "a path sketch: %s" % path["text"][:200])
    names = [o.Name for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"]
    answer = call(
        "pipe",
        {
            "path": {"sketch": names[-1], "curve": 1},
            "section_size": 2,
            "chain": False,
            "operation": "new_body",
        },
    )
    pipe_body = [b for b in bodies.solid_bodies(doc) if b is not one and b not in others]
    length = pipe_body[0].Shape.BoundBox.ZLength if pipe_body else 0
    _print(
        not answer["is_error"] and abs(length - 30) < 0.5,
        "a pipe along curve 1 (30 mm up): %.2f mm high %s" % (length, answer["text"][:200]),
    )
    App.closeDocument(doc.Name)
