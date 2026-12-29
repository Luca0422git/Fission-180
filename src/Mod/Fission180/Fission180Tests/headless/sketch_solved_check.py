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
4 Constraints put in and taken out by Fission 180's own steps (what a drawn rectangle snapped to, a
  used up corner, a conic) cost a few solves, not one or two for each constraint, and leave the
  sketch as one by one did, names and formulas too.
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


class Counting:
    """A sketch that counts what makes FreeCAD solve it while it is open: solve(), a constraint
    added alone, constraints deleted without saying that the caller solves."""

    def __init__(self, sketch):
        self.__dict__.update(_sk=sketch, solves=0)

    def __getattr__(self, name):
        return getattr(self._sk, name)

    def __setattr__(self, name, value):
        if name == "solves":
            self.__dict__[name] = value
        else:
            setattr(self._sk, name, value)

    def solve(self):
        self.solves += 1
        return self._sk.solve()

    def addConstraint(self, given):
        if not isinstance(given, (list, tuple)):
            self.solves += 1
        return self._sk.addConstraint(given)

    def delConstraint(self, index, no_solve=False):
        self.solves += not no_solve
        return self._sk.delConstraint(index, no_solve)

    def delConstraints(self, indices, update=True, no_solve=False):
        self.solves += not no_solve
        return self._sk.delConstraints(indices, update, no_solve)


def said(sk):
    return [(c.Type, c.First, c.FirstPos, c.Second, c.SecondPos, c.Name) for c in sk.Constraints]


def section_4():
    from fission180 import sketch_infer, sketch_solved

    # constraints out of the middle: the others keep their names, values and formulas
    doc = App.newDocument("Fewer")
    doc.UndoMode = 1
    sk = rectangles(doc, 2)
    names = ("Wide", "", "High", "")
    for geo, name in zip((0, 4, 1, 5), names):
        i = sketch_solved.add(sk, Sketcher.Constraint("Distance", geo, sk.Geometry[geo].length()))
        if name:
            sk.renameConstraint(i, name)
    sk.setExpression("Constraints[17]", "Constraints.Wide * 1")
    sk.setExpression("Constraints.High", "Constraints.Wide * 0.7")
    first = len(sk.Constraints)
    before = said(sk)
    doc.openTransaction("Held")
    sk.addConstraint([Sketcher.Constraint("Block", 0), Sketcher.Constraint("Block", 1)])
    sketch_solved.take_out(sk, (first, first + 1, first))
    doc.commitTransaction()
    _print(said(sk) == before, "4 what was held a moment is gone, the rest stays", said(sk)[-5:])
    sketch_solved.take_out(sk, [1, 3])  # (two sides of the first rectangle: no longer level / upright)
    engine = {path.lstrip("."): text.lstrip(".") for path, text in sk.ExpressionEngine}
    _print(
        engine == {"Constraints[15]": "Constraints.Wide * 1", "Constraints.High": "Constraints.Wide * 0.7"},
        "4 the formulas follow their dimensions",
        engine,
    )
    _print([c for i, c in enumerate(before) if i not in (1, 3)] == said(sk), "4 the right ones went")
    sketch_solved.take_out(sk, [])
    App.closeDocument(doc.Name)

    # a rectangle put exactly on two grid crossings: its corners move, its constraints come
    doc = App.newDocument("Snapped")
    doc.UndoMode = 1
    sk = doc.addObject("Sketcher::SketchObject", "S")
    p = [V(0.03, 0.02, 0), V(40.02, 0.02, 0), V(40.02, 24.96, 0), V(0.03, 24.96, 0)]
    sk.addGeometry([Part.LineSegment(p[i], p[(i + 1) % 4]) for i in range(4)], False)
    sk.addConstraint([Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1) for i in range(4)])
    sk.addConstraint([Sketcher.Constraint("Horizontal", 0), Sketcher.Constraint("Horizontal", 2)])
    sk.addConstraint([Sketcher.Constraint("Vertical", 1), Sketcher.Constraint("Vertical", 3)])
    middle = sk.addGeometry(Part.Point(V(20.025, 12.49, 0)), True)
    sk.addConstraint([Sketcher.Constraint("Symmetric", 0, 1, 2, 1, middle, 1)])
    other = sk.addGeometry(Part.LineSegment(V(60, 0, 0), V(60, 30, 0)), False)
    doc.recompute()
    kept = said(sk)

    class Session:
        pass

    session = Session()
    session.sketch, session.doc = Counting(sk), doc
    infer = sketch_infer.Inference.__new__(sketch_infer.Inference)
    infer.session = session
    # (the middle first: the corners then no longer stand where they were put)
    moves = [((middle, 1), (20.0, 12.5)), ((0, 1), (0.0, 0.0)), ((2, 1), (40.0, 25.0))]
    got = infer._transaction(
        "Rectangle", moves, [Sketcher.Constraint("Coincident", 0, 1, -1, 1)], pinned=(other,)
    )
    _print(got == ["Coincident"], "4 the corner sits on the origin", got)
    _print(said(sk)[:-1] == kept and said(sk)[-1][0] == "Coincident", "4 nothing else is left behind")
    _print(
        (sk.getPoint(2, 1) - V(40, 25, 0)).Length < 1e-7
        and (sk.getPoint(middle, 1) - V(20, 12.5, 0)).Length < 1e-7,
        "4 the rectangle is on its crossings",
        (sk.getPoint(2, 1), sk.getPoint(middle, 1)),
    )
    _print(session.sketch.solves <= 6, "4 one solve for each point held, not five", session.sketch.solves)
    App.closeDocument(doc.Name)


def main():
    for section in (section_1, section_3, section_4):
        try:
            section()
        except Exception as exc:
            import traceback

            _print(False, section.__name__, "%s %s" % (exc, traceback.format_exc()))
    print("solved done %d" % _count[0], flush=True)
