# SPDX-License-Identifier: LGPL-2.1-or-later
"""Geometry the 2026-12-21 hunts found and left, in real FreeCAD without a window
(Fission180Tests/unit/test_left_geometry_freecad.py runs it). Sizes are worked out here by
hand, never with the code under test.

1  A sweep or a pipe whose path is made tighter by a later change of its sketch runs through
   itself: the timeline's yellow note says so, and goes when the path is round enough again.

Prints "left geometry OK|BAD <what>" per check and "left geometry done <n>".
"""

import math
import traceback

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
_checks = {"n": 0}


def _print(ok, what):
    _checks["n"] += 1
    print("left geometry %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _bend(body, radius):
    """A half circle in XZ from the origin on, its radius a dimension."""
    path = body.newObject("Sketcher::SketchObject", "Path")
    path.Placement = App.Placement(V(), App.Rotation(V(1, 0, 0), 90))
    circle = Part.Circle(V(radius, 0, 0), V(0, 0, 1), radius)
    path.addGeometry(Part.ArcOfCircle(circle, 0, math.pi))
    path.addConstraint(Sketcher.Constraint("PointOnObject", 0, 3, -1))
    path.addConstraint(Sketcher.Constraint("Coincident", 0, 2, -1, 1))
    path.addConstraint(Sketcher.Constraint("Radius", 0, radius))
    return path


def tighter_paths():
    from fission180 import pipe, sweep, timeline_ops

    for kind, more in (
        ("sweep", {}),
        ("sweep", {"twist": 30}),
        ("sweep cut", {"operation": "cut"}),
        ("pipe", {}),
        ("pipe", {"hollow": True, "thickness": 1}),
        ("pipe cut", {"operation": "cut"}),
    ):
        doc = App.newDocument("lgTighter")
        body = doc.addObject("PartDesign::Body", "Body")
        if more.get("operation") == "cut":
            box = body.newObject("PartDesign::AdditiveBox", "Box")
            box.Length, box.Width, box.Height = 60, 40, 40
            box.Placement.Base = V(-20, -20, 0)
        path = _bend(body, 8)
        if kind.startswith("pipe"):
            doc.recompute()
            step = pipe.build([(path, "Edge1")], dict({"section_size": 10, "operation": "join"}, **more))
        else:
            disc = body.newObject("Sketcher::SketchObject", "Disc")
            disc.addGeometry(Part.Circle(V(), V(0, 0, 1), 5))
            doc.recompute()
            step = sweep.build([(disc, "")], [(path, "Edge1")], [], dict({"operation": "join"}, **more))
        said = []
        for radius in (8, 3, 5.5):
            path.setDatum(2, App.Units.Quantity("%s mm" % radius))
            doc.recompute()
            said.append(timeline_ops.problem(step))
        yellow = said[1][0] == "warning" and "3.00 mm" in said[1][1] and "through itself" in said[1][1]
        _print(
            said[0] == said[2] == ("", "") and yellow,
            "%s %s: its path made tighter and rounder again: %s" % (kind, more, said),
        )
        App.closeDocument(doc.Name)


CASES = [tighter_paths]


def main():
    for case in CASES:
        try:
            case()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s: %s: %s" % (case.__name__, type(exc).__name__, exc))
    print("left geometry done %d" % _checks["n"], flush=True)
