# SPDX-License-Identifier: LGPL-2.1-or-later
"""sketch_solved.solve gives what sketch.solve() gives, in real FreeCAD without a window. Run by
Fission180Tests/unit/test_sketch_solved_freecad.py. Prints "solved OK|BAD <what>" per check and
"solved done <n>" at the end.

1 A sketch of 104 lines, changed at random 80 times (constraints that fit, repeat or fight, values,
  curves added and taken away, undo, redo, aborted steps, FreeCAD's own solves in between); after
  each change sketch_solved.solve, often twice: its code, the degrees of freedom, the conflicting
  and redundant constraints and the places of all curves are those of a second FreeCAD solve.
2 It does spare solves: asked again about a sketch that did not change it does not solve.
3 A small sketch is always solved.
"""

import random

import FreeCAD as App
import Part
import Sketcher

V = App.Vector
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("solved %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail), flush=True)
    return ok


def rectangles(doc, n):
    sk = doc.addObject("Sketcher::SketchObject", "S")
    geo, con = [], []
    for k in range(n):
        x, y = 14 * (k % 8), 11 * (k // 8)
        p = [V(x, y, 0), V(x + 10, y, 0), V(x + 10, y + 7, 0), V(x, y + 7, 0)]
        for i in range(4):
            geo.append(Part.LineSegment(p[i], p[(i + 1) % 4]))
            con.append(Sketcher.Constraint("Coincident", 4 * k + i, 2, 4 * k + (i + 1) % 4, 1))
            con.append(Sketcher.Constraint("Horizontal" if i % 2 == 0 else "Vertical", 4 * k + i))
    sk.addGeometry(geo, False)
    sk.addConstraint(con)
    doc.recompute()
    return sk


def state(sk):
    out = [sk.DoF, list(sk.ConflictingConstraints), list(sk.RedundantConstraints)]
    out.append(list(sk.MalformedConstraints))
    places = []
    for g in sk.Geometry:
        for p in (g.StartPoint, g.EndPoint) if hasattr(g, "StartPoint") else (g.Center,):
            places += [round(p.x, 7), round(p.y, 7)]
    return out + [places]


def section_1():
    from fission180 import sketch_solved

    doc = App.newDocument("Solved")
    doc.UndoMode = 1
    sk = rectangles(doc, 26)
    rng = random.Random(7)
    wrong = []

    def change():
        kind = rng.choice(
            [
                "fit",
                "repeat",
                "fight",
                "value",
                "draw",
                "take",
                "undo",
                "redo",
                "abort",
                "raw",
                "none",
            ]
        )
        n = sk.GeometryCount
        g = 4 * rng.randrange(max(1, n // 4))
        if kind in ("undo", "redo"):
            getattr(doc, kind)()
            return kind
        if kind in ("raw", "none"):
            if kind == "raw":
                sk.solve()
            return kind
        doc.openTransaction(kind)
        try:
            if kind == "fit":
                sk.addConstraint(Sketcher.Constraint("DistanceX", g, 1, g, 2, rng.uniform(4, 12)))
            elif kind == "repeat":
                sk.addConstraint(Sketcher.Constraint("Parallel", g, g + 2))
            elif kind == "fight":
                sk.addConstraint(Sketcher.Constraint("Vertical", g))
            elif kind == "value":
                sizes = [i for i, c in enumerate(sk.Constraints) if c.Type == "DistanceX"]
                if sizes:
                    sk.setDatum(rng.choice(sizes), App.Units.Quantity("%f mm" % rng.uniform(3, 13)))
            elif kind == "draw":
                sk.addGeometry(Part.Circle(V(rng.uniform(0, 90), 80, 0), V(0, 0, 1), 3), False)
            elif kind in ("take", "abort"):
                sk.delConstraint(rng.randrange(sk.ConstraintCount), rng.random() < 0.5)
        except Exception:
            pass
        if kind == "abort":
            doc.abortTransaction()
        else:
            doc.commitTransaction()
        return kind

    for step in range(80):
        kind = change()
        codes = [sketch_solved.solve(sk) for _ in range(rng.choice([1, 2, 3]))]
        mine = [codes[-1]] + state(sk)
        real = [sk.solve()] + state(sk)
        if mine != real:
            wrong.append((step, kind, mine[:5], real[:5]))
    _print(not wrong, "1 the same answers, the same sketch", wrong[:3])
    _print(sketch_solved._state["spared"] > 20, "2 solves were spared", sketch_solved._state)
    App.closeDocument(doc.Name)
    _print(
        not any(k[0] == "Solved" for k in sketch_solved._known), "2 a closed design is forgotten"
    )


def section_3():
    from fission180 import sketch_solved

    doc = App.newDocument("Small")
    sk = rectangles(doc, 3)
    before = dict(sketch_solved._state)
    _print(sketch_solved.solve(sk) == 0 and sketch_solved.solve(sk) == 0, "3 a small sketch solves")
    _print(sketch_solved._state == before, "3 and nothing is remembered of it")
    App.closeDocument(doc.Name)


def main():
    for section in (section_1, section_3):
        try:
            section()
        except Exception as exc:
            import traceback

            _print(False, section.__name__, "%s %s" % (exc, traceback.format_exc()))
    print("solved done %d" % _count[0], flush=True)
