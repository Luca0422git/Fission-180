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
5 The time FreeCAD writes into what it saves is no change of the sketch: a solve that took long is
  remembered too.
6 A dimension that would say a thing twice comes in as a driven one with two solves fewer, and the
  search for what a refused constraint fights ends after a second.
7 OK of the sketch Fillet in a big sketch: solved once for the corner and once with the radius, not five times,
  and every curve is where it was with five.
"""

import io
import random
import zipfile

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


class Ticking(Counting):
    """A sketch whose saved form carries another time whenever it is asked for."""

    def dumpPropertyContent(self, name, **how):
        self.__dict__["hour"] = self.__dict__.get("hour", 0) + 1
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(bytes(self._sk.dumpPropertyContent(name, **how)))) as was:
            with zipfile.ZipFile(out, "w") as now:
                for one in was.namelist():
                    now.writestr(zipfile.ZipInfo(one, (2020, 1, 1, self.hour % 24, 0, 0)), was.read(one))
        return out.getvalue()


def section_5():
    from fission180 import sketch_solved

    doc = App.newDocument("Ticking")
    sk = Ticking(rectangles(doc, 26))
    sketch_solved.forget(sk)
    codes = [sketch_solved.solve(sk) for _ in range(3)]
    _print(codes == [0, 0, 0] and sk.solves == 1, "5 solved once, asked three times", (codes, sk.solves))
    sk.addConstraint([Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 9.0)])
    _print(sketch_solved.solve(sk) == 0 and sk.solves == 2, "5 a changed one is solved", sk.solves)
    _print(abs(sk.Geometry[0].length() - 9) < 1e-7, "5 and has its new size", sk.Geometry[0].length())
    App.closeDocument(doc.Name)


class Open(Counting):
    """... and switching a constraint on, off or to driven, which solve an open sketch too."""

    def setDriving(self, index, driving):
        self.solves += 1
        return self._sk.setDriving(index, driving)

    def setActive(self, index, active):
        self.solves += 1
        self.__dict__.setdefault("switched", set()).add(index)
        return self._sk.setActive(index, active)


def section_6():
    from fission180 import sketch_constrain_tools as tools
    from fission180 import sketch_dimension_tool as dimension
    from fission180 import sketch_explain as explain
    from fission180 import sketch_geometry

    doc = App.newDocument("Driven")
    sk = Open(rectangles(doc, 3))
    width = lambda geo: Sketcher.Constraint("DistanceX", geo, 1, geo, 2, 10.0)  # noqa: E731
    sk.addConstraint([width(0)])
    sk.solve()
    places, before = sketch_geometry.snapshot(sk), said(sk)
    again = Sketcher.Constraint("DistanceX", 2, 2, 2, 1, 10.0)  # (the opposite side)
    sk.solves = 0
    refused = tools.add_forms(sk, "Sketch Dimension", [[again]], solve=False)
    full = sk.solves
    _print(not refused.ok and len(sk.Constraints) - 1 in refused.culprits, "6 the width is set already", refused.text)
    _print(said(sk) == before, "6 nothing of the try is left")
    sk.solves = 0
    index = dimension.add_driven(sk, again)
    _print(sk.solves <= 2, "6 a driven dimension: two solves", sk.solves)
    _print(
        index == len(before) and not sk.Constraints[index].Driving and abs(sk.Constraints[index].Value - 10) < 1e-9,
        "6 it is driven and shows the size",
        said(sk)[-1],
    )
    _print(not sketch_geometry.moved(sk, places), "6 no curve moved")
    _print(sk.solve() == 0 and not sk.RedundantConstraints, "6 the sketch is sound", state(sk)[:3])
    sk.delConstraint(index, True)
    sk.solves = 0
    other = tools.add_forms(sk, "Sketch Dimension", [[again]])
    _print(sk.solves == full + 1, "6 the caller solves: one fewer", (full, sk.solves))
    _print((other.text, other.culprits) == (refused.text, refused.culprits), "6 and the same is said")
    _print(sk.solve() == 0 and said(sk) == before, "6 the sketch is as it was")

    # a corner far off, both ways: the solver finds no solution or names nothing
    first = len(sk.Constraints)
    sk.addConstraint([width(4), Sketcher.Constraint("DistanceX", 6, 2, 6, 1, 4.0)])
    sizes, places = tools._sizes(sk), sketch_geometry.snapshot(sk)
    found = tools._fights(sk, [first + 1], sizes, places)
    _print(first in found and len(sk.switched) > 1, "6 what it fights is found", (found, sk.switched))
    sk.switched.clear()
    seconds, explain.PROBE_SECONDS = explain.PROBE_SECONDS, -1.0
    try:
        found = tools._fights(sk, [first + 1], sizes, places)
    finally:
        explain.PROBE_SECONDS = seconds
    _print(found == [] and not sk.switched, "6 no time left: no more tries", (found, sk.switched))
    App.closeDocument(doc.Name)


def _filleted(name, remembered):
    """(solves, what the sketch is then) for OK of the Fillet tool on two corners of a sketch of 104 lines."""
    from fission180 import sketch_fillet_tool, sketch_solved
    from fission180.ai.actions.sketch_actions import _tool

    class Fillet(sketch_fillet_tool.SketchFillet):
        """(what shows something, left out)"""

        def _calm(self, *_a):
            pass

        _tell = after_make = stop = say = _enter_step = _merge_twins = _calm

    doc = App.newDocument(name)
    doc.UndoMode = 1
    real = sketch_solved.solve
    try:
        sk = Counting(rectangles(doc, 26))
        # (its corner on the origin: a rectangle that is free to slide is put by FreeCAD's solver a
        # little to the left or to the right, once so and once so, in the same sketch)
        sk.addConstraint([Sketcher.Constraint("Coincident", 0, 1, -1, 1)])
        sk.addConstraint([Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 9.7)])
        real(sk)
        real(sk)  # (as after a step: the sketch is solved, and nothing changed since)
        sk.solves = 0
        corners = [([g, g + 1], [(sk.Geometry[g].EndPoint.x - 3, sk.Geometry[g].EndPoint.y),
                                 (sk.Geometry[g].EndPoint.x, sk.Geometry[g].EndPoint.y + 3)]) for g in (0, 40)]
        tool = _tool(Fillet, sk, corners=corners, _make_radius=1.3, radius=1.3)
        tool.preview = type("Preview", (), {"clear": lambda self: None})()
        if not remembered:
            sketch_solved.solve = lambda sketch: sketch.solve()
        tool.make()
        arcs = [g for g in sk.Geometry if g.TypeId == "Part::GeomArcOfCircle"]
        exact = [tuple(p) for g in sk.Geometry if hasattr(g, "StartPoint") for p in (g.StartPoint, g.EndPoint)]
        return sk.solves, len(arcs), [round(a.Radius, 9) for a in arcs], [sk.DoF, list(sk.ConflictingConstraints), list(sk.RedundantConstraints), said(sk)], exact
    finally:
        sketch_solved.solve = real
        App.closeDocument(doc.Name)


def section_7():
    often, few = _filleted("FilletOften", False), _filleted("FilletFew", True)
    _print(few[1:3] == (2, [1.3, 1.3]), "7 two corners are round", few[1:3])
    _print(few[0] <= 2 and few[0] < often[0], "7 solved once or twice", (few[0], often[0]))
    _print(few[3] == often[3], "7 the same constraints and freedom", (few[3][:3], often[3][:3]))
    apart = max((abs(a - b) for p, q in zip(few[4], often[4]) for a, b in zip(p, q)), default=0.0)
    _print(len(few[4]) == len(often[4]) and apart <= 1e-11, "7 every curve at the same place", apart)


def _offset(name, remembered):
    """(solves, writes of all curves, what the sketch is then) of OK of the Offset tool in a sketch of 104 lines."""
    from fission180 import sketch_helpers, sketch_offset_tool, sketch_solved
    from fission180.ai.actions.sketch_actions import _tool

    doc = App.newDocument(name)
    real, unseen = sketch_solved.solve, sketch_helpers.unseen
    try:
        sk = Counting(rectangles(doc, 26))
        real(sk)
        real(sk)  # (as after a step: the sketch is solved, and nothing changed since)
        sk.solves = 0
        tool = _tool(sketch_offset_tool.SketchOffset, sk, curves=[0, 1, 2, 3], _model=None, side=1)
        tool._pending = (1.0, tool.results(1.0))
        if not remembered:
            sketch_solved.solve = lambda sketch: sketch.solve()
            sketch_helpers.unseen = lambda curve: curve
        writes, hide = [], sketch_helpers.hide

        def watched(sketch, geos):
            writes.append(any(sk.GeometryFacadeList[g].GeometryLayerId != sketch_helpers.HIDDEN_LAYER for g in geos))
            hide(sketch, geos)

        sketch_helpers.hide = watched
        try:
            tool.build(False)
        finally:
            sketch_helpers.hide = hide
        sketch_solved.solve(sk)  # (the end of the step)
        exact = [tuple(p) for g in sk.Geometry for p in (g.StartPoint, g.EndPoint)]
        state = sk.DoF, list(sk.ConflictingConstraints), list(sk.RedundantConstraints), said(sk)
        return sk.solves, sum(writes), sorted(sketch_helpers.hidden(sk)), state, exact
    finally:
        sketch_solved.solve, sketch_helpers.unseen = real, unseen
        App.closeDocument(doc.Name)


def section_8():
    often, few = _offset("OffsetOften", False), _offset("OffsetFew", True)
    _print(few[0] == 1 and few[0] < often[0], "8 an Offset is solved once", (few[0], often[0]))
    _print(few[1] == 0 and often[1] == 1, "8 its helper lines are hidden from the start", (few[1], often[1]))
    _print(len(few[2]) == 4 and few[2] == often[2], "8 the same helper lines", (few[2], often[2]))
    _print(few[3] == often[3], "8 the same constraints and freedom", (few[3][:3], often[3][:3]))
    apart = max((abs(a - b) for p, q in zip(few[4], often[4]) for a, b in zip(p, q)), default=0.0)
    _print(len(few[4]) == len(often[4]) and apart <= 1e-11, "8 every curve at the same place", apart)


def main():
    for section in (section_1, section_3, section_4, section_5, section_6, section_7, section_8):
        try:
            section()
        except Exception as exc:
            import traceback

            _print(False, section.__name__, "%s %s" % (exc, traceback.format_exc()))
    print("solved done %d" % _count[0], flush=True)
