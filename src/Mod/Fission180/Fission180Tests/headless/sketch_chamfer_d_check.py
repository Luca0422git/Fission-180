# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI's sketch Chamfer of a line and an arc joined at BOTH ends (a "D"), in real FreeCAD
through the AI tools' executor (fission180.ai.headless.call: sketch_modify kind chamfer): the
corner cut is the one asked for. 2026-12-15: sketch_chamfer_core.line_arc_corner took the last
joint it found, so a chamfer asked at (-10, 0) cut the corner at (10, 0). Run by
Fission180Tests/unit/test_sketch_chamfer_d_freecad.py. Prints "chamfer d OK|BAD <what>" per check
and "chamfer d done <n>" at the end."""

import math

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
LINE, ARC = "Part::GeomLineSegment", "Part::GeomArcOfCircle"
_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("chamfer d %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def _call(tool, args):
    from fission180.ai import headless

    return headless.call(tool, args)


def _flagged(sk):
    out = {}
    for name in ("Conflicting", "Redundant", "MalformedConstraints", "PartiallyRedundantConstraints"):
        found = list(getattr(sk, name, []) or [])
        if found:
            out[name] = found
    return out


def _ends(sk):
    out = set()
    for i, g in enumerate(sk.Geometry):
        if g.TypeId not in (LINE, ARC) or sk.getConstruction(i):
            continue
        for p in (g.StartPoint, g.EndPoint):
            out.add((round(p.x, 5) + 0.0, round(p.y, 5) + 0.0))
    return out


def _d_shape(sk, reverse_line):
    """Line (-10, 0)-(10, 0) (or reversed) and the upper half circle r 10 round the origin,
    joined at both ends."""
    sk.deleteAllGeometry()
    a, b = (V(10, 0, 0), V(-10, 0, 0)) if reverse_line else (V(-10, 0, 0), V(10, 0, 0))
    line = sk.addGeometry(Part.LineSegment(a, b), False)
    arc = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10), 0, math.pi), False)
    # the arc starts at (10, 0) and ends at (-10, 0)
    line_at = {(10.0, 0.0): 1 if reverse_line else 2, (-10.0, 0.0): 2 if reverse_line else 1}
    sk.addConstraint(Sketcher.Constraint("Coincident", line, line_at[(10.0, 0.0)], arc, 1))
    sk.addConstraint(Sketcher.Constraint("Coincident", line, line_at[(-10.0, 0.0)], arc, 2))
    App.ActiveDocument.recompute()
    return sk


def main():
    answer = _call("new_design", {"name": "ChamferD"})
    _print(not answer["is_error"], "new_design (%s)" % answer["text"][:100])
    # (an AI must name every body and sketch it makes before it goes on: fission180/ai/naming.py)
    for obj in App.ActiveDocument.Objects:
        if obj.TypeId == "PartDesign::Body":
            _call("rename", {"target": obj.Name, "name": "D plate"})
    answer = _call("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 10, 10]}]})
    _print(not answer["is_error"], "create_sketch (%s)" % answer["text"][:100])
    sk = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"][-1]
    _call("rename", {"target": sk.Name, "name": "D shape sketch"})
    for reverse_line in (False, True):
        for corner, other in (((-10.0, 0.0), (10.0, 0.0)), ((10.0, 0.0), (-10.0, 0.0))):
            tag = "line %s, chamfer at %s" % ("(10,0)->(-10,0)" if reverse_line else "(-10,0)->(10,0)", corner)
            _d_shape(sk, reverse_line)
            answer = _call(
                "sketch_modify",
                {"sketch": sk.Name, "kind": "chamfer", "points": [list(corner)], "distance": 2},
            )
            _print(not answer["is_error"], "%s: done (%s)" % (tag, answer["text"][:160]))
            App.ActiveDocument.recompute()
            ends = _ends(sk)
            _print(corner not in ends, "%s: that corner is cut (ends %s)" % (tag, sorted(ends)))
            _print(other in ends, "%s: the other corner stays sharp (ends %s)" % (tag, sorted(ends)))
            code = sk.solve()
            _print(code == 0 and not _flagged(sk), "%s: solves, nothing flagged %s" % (tag, _flagged(sk)))
    print("chamfer d done %d" % _count[0], flush=True)
