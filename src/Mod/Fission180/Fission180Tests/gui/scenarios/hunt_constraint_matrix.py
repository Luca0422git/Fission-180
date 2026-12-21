# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bug hunt 2026-12-21 (sketch constraints): every constraint tool on every kind of pick,
the wrong ones too. For each tool and each combination of picks (curves of every kind,
their end and centre points, a sketch point, the origin and the axes, a construction line):

- a pick the tool does not take is told why in words (never an exception, never empty);
- one it takes is added or refused in one undo step: a refusal leaves the sketch exactly as
  it was (no constraint left, no curve moved, no undo step); one added leaves a sketch that
  solves with no conflicting or redundant constraint, no curve squeezed to nothing, and Undo
  puts the sketch back as it was;
- a refusal is said in plain words (never a raw exception text).

Driven through the running tool's own pick handling (tool.fits / why_not / apply), the same
code a click reaches, so thousands of combinations run in a few minutes."""

import itertools
import re

import FreeCAD as App

from Fission180Tests.gui import book_sketch_b_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
PROBLEMS = []


def reference():
    import Part

    sk = b.sk()
    s["L1"] = b.add(Part.LineSegment(V(-60, 10, 0), V(-30, 25, 0)))
    s["L2"] = b.add(Part.LineSegment(V(-55, -20, 0), V(-20, -35, 0)))
    s["LH"] = b.add(Part.LineSegment(V(10, 40, 0), V(45, 40, 0)))
    b.con("Horizontal", s["LH"])
    s["LC"] = b.add(Part.LineSegment(V(0, -70, 0), V(5, 70, 0)), True)
    s["C"] = b.add(Part.Circle(V(40, -30, 0), V(0, 0, 1), 8))
    s["A"] = b.add(Part.ArcOfCircle(Part.Circle(V(-40, 50, 0), V(0, 0, 1), 10), 0.3, 2.5))
    s["E"] = b.add(Part.Ellipse(V(70, 10, 0), 12, 6))
    ell = Part.Ellipse(V(80, -60, 0), 10, 5)
    s["AE"] = b.add(Part.ArcOfEllipse(ell, 0.2, 2.2))
    spline = Part.BSplineCurve()
    spline.buildFromPoles([V(x, y, 0) for x, y in ((-90, -60), (-80, -45), (-70, -50), (-62, -40))])
    s["S"] = b.add(spline)
    s["P"] = b.add(Part.Point(V(25, 5, 0)))
    App.ActiveDocument.recompute()
    s["kinds"] = {i: g.TypeId for i, g in enumerate(sk.Geometry)}
    b.clean("the reference sketch")
    s["curves"], s["constraints"] = sk.Geometry, sk.Constraints
    b.watch_modals()


def items():
    """Every pick: (geo, pos)."""
    sk = b.sk()
    from fission180 import sketch_build as build

    helpers = set(build.internal_geometry(sk))
    out = [(-1, 1), (-1, 0), (-2, 0)]
    for i, g in enumerate(sk.Geometry):
        if i in helpers:
            continue
        kind = g.TypeId
        if kind == "Part::GeomPoint":
            out.append((i, 1))
            continue
        out.append((i, 0))
        if kind in ("Part::GeomCircle", "Part::GeomEllipse"):
            out.append((i, 3))
        elif kind == "Part::GeomBSplineCurve":
            out += [(i, 1), (i, 2)]
        else:
            out += [(i, 1), (i, 2)]
            if kind != "Part::GeomLineSegment":
                out.append((i, 3))
    return out


def snapshot(sk):
    geo = []
    for g in sk.Geometry:
        try:
            if g.TypeId == "Part::GeomPoint":
                geo.append((g.X, g.Y))
            else:
                geo.append(
                    tuple(round(c, 6) for v in (g.StartPoint, g.EndPoint) for c in (v.x, v.y))
                    if hasattr(g, "StartPoint")
                    else (round(g.Center.x, 6), round(g.Center.y, 6), round(g.Radius, 6))
                    if hasattr(g, "Radius")
                    else (round(g.Center.x, 6), round(g.Center.y, 6))
                )
        except Exception as exc:
            geo.append(("?", str(exc)))
    cons = [(c.Type, c.First, c.FirstPos, c.Second, c.SecondPos, c.Third) for c in sk.Constraints]
    return geo, cons


def close(a, b_, tol=1e-4):
    if len(a) != len(b_):
        return False
    for x, y in zip(a, b_):
        if len(x) != len(y):
            return False
        for p, q in zip(x, y):
            if isinstance(p, str) or isinstance(q, str):
                if p != q:
                    return False
            elif abs(p - q) > tol:
                return False
    return True


def problem(text):
    if len(PROBLEMS) < 400:
        PROBLEMS.append(text)
    App.Console.PrintMessage("[Fission 180] MATRIX %s\n" % text)


RAW = ("could not be added (", "Traceback", "Error", "error:", "<", "None")


def run_tool(command, label):
    from fission180 import sketch_constrain_tools as ct
    from fission180 import sketch_draw

    doc = App.ActiveDocument
    sk = b.sk()
    sketch_draw.run(ct.TOOLS[command])
    tool = st.tool()
    if tool is None:
        problem("%s: did not start" % label)
        return
    base = snapshot(sk)
    base_undo = doc.UndoCount
    all_items = items()
    needs = tool.needs
    tried = refused = added = 0
    names = {v: k for k, v in s.items() if isinstance(v, int)}

    def nm(item):
        g, p = item
        return "%s.%d" % (names.get(g, str(g)), p)

    if needs == 3:
        combos = (
            (a, c, m)
            for a, c in itertools.combinations(all_items, 2)
            for m in all_items
            if m not in (a, c) and (m[1] == 0 or m in ((-1, 1), (s["P"], 1)))
        )
    elif command == "Fission180_SketchHorizontalVertical":
        combos = itertools.chain(
            ((i,) for i in all_items), itertools.permutations(all_items, 2)
        )
    else:
        combos = (
            itertools.permutations(all_items, needs) if needs > 1 else ((i,) for i in all_items)
        )
    for picks in combos:
        picks = list(picks)
        # the picks the tool takes, one by one; the first it does not take: why_not
        ok = True
        for k in range(len(picks)):
            try:
                fits = tool.fits(picks[:k], picks[k])
            except Exception as exc:
                problem("%s fits %s raised %r" % (label, [nm(p) for p in picks[: k + 1]], exc))
                ok = False
                break
            if not fits:
                if k == len(picks) - 1 or k == 0:
                    try:
                        why = tool.why_not(picks[:k], picks[k])
                        if not why or any(r in why for r in RAW[:3]):
                            problem("%s why_not %s: %r" % (label, [nm(p) for p in picks], why))
                    except Exception as exc:
                        problem(
                            "%s why_not %s raised %r" % (label, [nm(p) for p in picks[: k + 1]], exc)
                        )
                ok = False
                break
            if k < len(picks) - 1 and tool.complete(picks[: k + 1]):
                ok = False  # (complete earlier: a one-pick H/V; tried as its own combo)
                break
        if not ok or not tool.complete(picks):
            continue  # (one point is not a whole Horizontal/Vertical: a click waits for more)
        tried += 1
        before_undo = doc.UndoCount
        try:
            outcome = tool.apply([picks])
        except Exception as exc:
            problem("%s apply %s raised %r" % (label, [nm(p) for p in picks], exc))
            outcome = None
        sk.solve()
        now = snapshot(sk)
        text = (outcome.text or outcome.note) if outcome is not None else ""
        if text and any(r in text for r in RAW[:3]):
            problem("%s %s raw text: %s" % (label, [nm(p) for p in picks], text))
        changed = now[1] != base[1] or not close(now[0], base[0])
        if outcome is not None and not outcome.ok:
            refused += 1
            if not text:
                problem("%s %s refused without a word" % (label, [nm(p) for p in picks]))
            if changed:
                problem(
                    "%s %s refused but the sketch changed: %s"
                    % (label, [nm(p) for p in picks], now[1][len(base[1]) :] or "curves moved")
                )
            if doc.UndoCount != before_undo:
                problem("%s %s refused but an undo step was made" % (label, [nm(p) for p in picks]))
        if doc.UndoCount != before_undo or changed:
            added += 1
            code = sk.solve()
            bad = list(sk.ConflictingConstraints) + list(sk.RedundantConstraints)
            if code != 0 or bad:
                problem(
                    "%s %s left a sketch that does not solve: code %s, bad %s, new %s (%s)"
                    % (label, [nm(p) for p in picks], code, bad, now[1][len(base[1]) :], text)
                )
            for i, g in enumerate(sk.Geometry):
                try:
                    if g.TypeId == "Part::GeomLineSegment" and g.length() < 1e-3:
                        problem("%s %s squeezed line %d" % (label, [nm(p) for p in picks], i))
                    if hasattr(g, "Radius") and g.Radius < 1e-3:
                        problem("%s %s squeezed circle %d" % (label, [nm(p) for p in picks], i))
                except Exception:
                    pass
            if doc.UndoCount == before_undo:
                problem("%s %s changed the sketch with no undo step" % (label, [nm(p) for p in picks]))
            else:
                while doc.UndoCount > before_undo:
                    doc.undo()
                sk.solve()
                back = snapshot(sk)
                if back[1] != base[1] or not close(back[0], base[0]):
                    problem(
                        "%s %s: Undo did not put the sketch back (%s)"
                        % (
                            label,
                            [nm(p) for p in picks],
                            "constraints" if back[1] != base[1] else "curves",
                        )
                    )
                    rebuild(base)
        tool = st.tool() or tool
        if not tool.active:
            sketch_draw.run(ct.TOOLS[command])
            tool = st.tool()
    App.Console.PrintMessage(
        "[Fission 180] MATRIX %s: %d tried, %d refused, %d changed the sketch\n"
        % (label, tried, refused, added)
    )
    st.esc()


def rebuild(base):
    """Put the reference sketch back after an Undo that did not (so the next tries are fair)."""
    sk = b.sk()
    App.Console.PrintMessage("[Fission 180] MATRIX rebuilding the sketch\n")
    if len(sk.Geometry) == len(s["curves"]):
        sk.Constraints = s["constraints"]
        sk.Geometry = s["curves"]
        sk.solve()


def make_step(command, label):
    def step():
        run_tool(command, label)

    step.__name__ = "matrix_" + label.replace("/", "_")
    step.timeout_s = 280
    return step


TOOLS = [
    ("Fission180_SketchCoincident", "Coincident"),
    ("Fission180_SketchCollinear", "Collinear"),
    ("Fission180_SketchConcentric", "Concentric"),
    ("Fission180_SketchMidpoint", "Midpoint"),
    ("Fission180_SketchFix", "Fix"),
    ("Fission180_SketchParallel", "Parallel"),
    ("Fission180_SketchPerpendicular", "Perpendicular"),
    ("Fission180_SketchHorizontalVertical", "HV"),
    ("Fission180_SketchTangent", "Tangent"),
    ("Fission180_SketchCurvature", "Curvature"),
    ("Fission180_SketchEqual", "Equal"),
    ("Fission180_SketchSymmetry", "Symmetry"),
]


def verdict():
    h.check(
        "every constraint tool on every pick: no problem found",
        not PROBLEMS,
        "%d problems; first: %s" % (len(PROBLEMS), PROBLEMS[:40]),
    )
    b.no_modal("the whole matrix")


# FreeCAD's own drawing of a spline works out its curvature at the very end of it, which
# rounding can put a hair past the end (EditModeGeometryCoinConverter.cpp: "just a
# visualisation matter"): a line in the Report view that only its C++ can keep out.
h.IGNORED_ERRORS += (re.compile(r"LProp_CLProps::CurvatureNotDefined"),)

h.run(
    "hunt_constraint_matrix",
    st.start_steps("HuntConstraintMatrix")
    + [reference]
    + [make_step(c, l) for c, l in TOOLS]
    + [verdict],
    paced_by="state",
)
