# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's AutoConstrain (SKETCH > CONSTRAINTS), without Qt: constraints and dimensions that
define a sketch fully, offered as results to choose from before anything changes.

Fusion (Autodesk help "Automatically constrain and dimension your sketch", read as search
excerpts, the pages cannot be opened from here): results in tiles, each with how many
constraints and dimensions it adds and whether the sketch is fully constrained then; a datum
the places are measured from; Modify Geometry with a Tolerance lets it move curves a little;
Finish with AutoConstrain in the Finish Sketch menu. How its results are chosen is not
published (sketch_autoconstrain_core.py has Fission 180's rules).

The trying out happens in a copy of the sketch in a hidden document (propose()), so the
design is not touched, no undo step is made and nothing flickers: the solver takes each relation
and dimension, best first, and only what takes away freedom without moving a curve is kept.
What the sketch has already stays; only a relation said better by a new one goes (the
Coincident of two ends that become Tangent, a Horizontal that a Symmetry says).
apply() puts a result into the sketch, inside the caller's undo step.
"""

import math
import time

from . import log, warn
from . import sketch_autoconstrain_core as core
from .i18n import tr

EXACT = 1e-3  # mm: what the drawing looks like already, without Modify Geometry
BUDGET = 9.0  # seconds: a sketch of hundreds of curves gives what was found by then
DEFAULT_TOLERANCE = 0.1  # mm
MAX_TOLERANCE = 5.0

LINE, CIRCLE, ARC = "Part::GeomLineSegment", "Part::GeomCircle", "Part::GeomArcOfCircle"
POINT = "Part::GeomPoint"
SPLINE = "Part::GeomBSplineCurve"
ENDED = ("Part::GeomArcOfEllipse", "Part::GeomBSplineCurve", "Part::GeomArcOfHyperbola")
ENDED += ("Part::GeomArcOfParabola",)


class AutoConstrainError(ValueError):
    """The reason, in words for the person."""


class Result:
    """One proposal: `accepted` (constraint args), `dropped` (indices of constraints of the
    sketch these replace), `left` (degrees of freedom still open), `loose` (curves that can
    still move), `whole` False when the time ran out."""

    def __init__(self, style, accepted, dropped, left, loose, whole):
        self.style = style
        self.accepted = accepted
        self.dropped = dropped
        self.left = left
        self.loose = loose
        self.whole = whole
        self.key = frozenset()
        self.curves = {}  # {curve: its description} as the result leaves them
        self.moved = {}  # {curve: Part curve} of those Modify Geometry moves

    @property
    def title(self):
        return core.TITLES[self.style]

    @property
    def text(self):
        return core.said(self.accepted, self.left)


# -- reading the sketch -----------------------------------------------------------------------
def _xy(v):
    return (float(v.x), float(v.y))


def _unit(x, y):
    n = math.hypot(x, y)
    return (x / n, y / n) if n > 1e-12 else (1.0, 0.0)


def describe(index, g, construction=False, helper=False):
    """A Part curve as sketch_autoconstrain_core's dict."""
    c = {
        "id": index,
        "kind": "other",
        "pts": {},
        "out": {},
        "construction": construction,
        "helper": helper,
        "fixed": index < 0,
    }
    kind = g.TypeId
    if kind == LINE:
        a, b = _xy(g.StartPoint), _xy(g.EndPoint)
        u = _unit(b[0] - a[0], b[1] - a[1])
        c.update(kind="line", pts={1: a, 2: b}, out={1: u, 2: (-u[0], -u[1])})
    elif kind == POINT:
        c.update(kind="point", pts={1: (float(g.X), float(g.Y))})
    elif kind == CIRCLE:
        c.update(kind="circle", pts={3: _xy(g.Center)}, r=float(g.Radius))
    elif kind == ARC:
        o = _xy(g.Center)
        # (the sketch's own start and end: counter-clockwise, whichever way the axis points)
        up = g.Axis.z >= 0
        a, b = (_xy(g.StartPoint), _xy(g.EndPoint)) if up else (_xy(g.EndPoint), _xy(g.StartPoint))
        ra, rb = _unit(a[0] - o[0], a[1] - o[1]), _unit(b[0] - o[0], b[1] - o[1])
        c.update(
            kind="arc",
            pts={1: a, 2: b, 3: o},
            r=float(g.Radius),
            out={1: (-ra[1], ra[0]), 2: (rb[1], -rb[0])},
        )
    else:
        if kind in ENDED:
            c["pts"] = {1: _xy(g.StartPoint), 2: _xy(g.EndPoint)}
        if hasattr(g, "Center"):
            c["pts"][3] = _xy(g.Center)
    return c


def _args_of(c):
    """A sketch's constraint as args, for what it says about the drawing (relations only)."""
    kind = c.Type
    a, b = (c.First, c.FirstPos), (c.Second, c.SecondPos)
    if kind == "Coincident":
        return (kind,) + a + b
    if kind in ("Horizontal", "Vertical"):
        return (kind, c.First) if c.FirstPos == 0 else (kind,) + a + b
    if kind == "PointOnObject":
        return (kind,) + a + (c.Second,)
    if kind == "Tangent" and c.FirstPos and c.SecondPos:
        return (kind,) + a + b
    if kind in ("Tangent", "Parallel", "Perpendicular", "Equal") and not c.FirstPos:
        return (kind, c.First, c.Second)
    return None


def read(sketch, datum=core.ORIGIN, tol=EXACT):
    """The Drawing of `sketch`: its curves, projected curves and relations as they are."""
    helpers = {c.First for c in sketch.Constraints if c.Type == "InternalAlignment"}
    curves = [
        describe(i, g, bool(sketch.getConstruction(i)), i in helpers)
        for i, g in enumerate(sketch.Geometry)
    ]
    curves += [describe(-3 - k, g) for k, g in enumerate(list(sketch.ExternalGeo)[2:])]
    existing = [_args_of(c) for c in sketch.Constraints if c.Driving and c.IsActive]
    return core.Drawing(curves, [a for a in existing if a], datum, tol)


def _constraint(args):
    import Sketcher

    return Sketcher.Constraint(*args)


# -- trying out ---------------------------------------------------------------------------------
class _Entry:
    """One constraint of the copy: `con` (a Sketcher constraint in the sketch's numbers),
    `args` for a new one, `index` of an old one."""

    def __init__(self, con, args=None, index=None):
        self.con = con
        self.args = args
        self.index = index

    def curves(self):
        c = self.con
        out = [c.First, c.Second, c.Third]
        return [g for g in out if g > -2000]


class _Trial:
    """A copy of some of the sketch's curves with constraints on them, to solve. Projected
    curves (and a datum point of another part of the sketch) are copied in fixed."""

    def __init__(self, doc, geometry, own, entries, fixed):
        import FreeCAD as App
        import Part
        import Sketcher

        self.doc = doc
        self.entries = list(entries)
        self.sketch = doc.addObject("Sketcher::SketchObject", "Trial")
        self.numbers = {}
        curves, self.locks = [], []
        for g in own:
            self.numbers[g] = len(curves)
            curves.append(geometry[g])
        for g, shape in sorted(fixed.items()):
            n = self.numbers[g] = len(curves)
            curves.append(shape)
            self.locks += self._locked(n, shape)
        self.sketch.addGeometry(curves, False)
        self.start = list(self.sketch.Geometry)
        self.App, self.Part = App, Part
        self.left = None
        self.code = 0

    @staticmethod
    def _locked(n, shape):
        """Constraints that hold curve `n` where it is. Not a Block when it can be said in
        sizes: FreeCAD's Block gives way to a size that contradicts or repeats it."""
        import Sketcher

        c = describe(n, shape)
        if c["kind"] not in ("point", "line", "circle"):
            return [Sketcher.Constraint("Block", n)]
        out = []
        for pos, (x, y) in c["pts"].items():
            out.append(Sketcher.Constraint("DistanceX", -1, 1, n, pos, x))
            out.append(Sketcher.Constraint("DistanceY", -1, 1, n, pos, y))
        if c["kind"] == "circle":
            out.append(Sketcher.Constraint("Radius", n, c["r"]))
        return out

    def _renumbered(self, con):
        import Sketcher

        c = Sketcher.Constraint()
        c.restoreContent(con.dumpContent())
        for name in ("First", "Second", "Third"):
            g = getattr(c, name)
            if g in self.numbers:
                setattr(c, name, self.numbers[g])
        return c

    def solve(self, entries):
        """(fits, degrees of freedom left) with `entries`."""
        cons = [self._renumbered(e.con) for e in entries]
        self.sketch.Constraints = []
        self.sketch.Geometry = self.start
        self.sketch.addConstraint(cons + self.locks)
        self.code = self.sketch.solve()
        bad = (
            self.code != 0
            or self.sketch.ConflictingConstraints
            or self.sketch.RedundantConstraints
            or self.sketch.PartiallyRedundantConstraints
            or self.sketch.MalformedConstraints
        )
        return not bad, int(self.sketch.DoF)

    def moved(self):
        """How far the solver moved a point of a curve (mm)."""
        far = 0.0
        for a, b in zip(self.start, self.sketch.Geometry):
            if a.TypeId == "Part::GeomBSplineCurve":
                pairs = list(zip(a.getPoles(), b.getPoles()))
            else:
                da, db = describe(0, a), describe(0, b)
                pairs = [
                    (self.App.Vector(p[0], p[1]), self.App.Vector(*db["pts"][k]))
                    for k, p in da["pts"].items()
                ]
                far = max(far, abs(da.get("r", 0.0) - db.get("r", 0.0)))
            for p, q in pairs:
                far = max(far, (p - q).Length)
        return far

    def loose(self):
        """The curves that can still move (the sketch's numbers)."""
        back = {n: g for g, n in self.numbers.items()}
        try:
            found = {back.get(g) for g, _p in self.sketch.getGeometryWithDependentParameters()}
        except Exception:
            return []
        return sorted(g for g in found if g is not None and g >= 0)

    def remove(self):
        try:
            self.doc.removeObject(self.sketch.Name)
        except Exception:
            pass


class _Search:
    """The way to one result: tries candidates in a _Trial, keeps those that fit."""

    def __init__(self, trial, reach, deadline):
        self.trial = trial
        self.reach = reach  # how far a curve may move (mm)
        self.deadline = deadline
        self.late = False
        ok, self.left = trial.solve(trial.entries)
        self.ok = ok

    def _with(self, part):
        """The entries after the candidates `part`: what they drop out, they in."""
        gone = {d for c in part for d in c.drops}
        entries = [
            e for e in self.trial.entries if not (gone and (e.args or _args_of(e.con)) in gone)
        ]
        return entries + [_Entry(_constraint(c.args), c.args) for c in part]

    def _try(self, part):
        entries = self._with(part)
        ok, left = self.trial.solve(entries)
        if not ok or left > self.left or (left == self.left and not any(c.drops for c in part)):
            return False
        if self.trial.moved() > self.reach:
            return False
        self.trial.entries, self.left = entries, left
        return True

    def take(self, candidates, stop_at_zero=False):
        def fits(part):
            if self.late or (stop_at_zero and self.left == 0):
                return False
            if time.monotonic() > self.deadline:
                self.late = True
                return False
            if self._try(part):
                return True
            if len(part) == 1:
                for args in part[0].instead:
                    if self._try([core.Candidate(args)]):
                        return True
            return False

        if not stop_at_zero:
            core.keep_all_that_fit(candidates, fits)
            return
        # sizes: more are listed than are needed. As many as there is freedom left, at a time
        rest = list(candidates)
        while rest and self.left > 0 and not self.late:
            part, rest = rest[: self.left], rest[self.left :]
            core.keep_all_that_fit(part, fits)


def _parts(count, entries, datum):
    """The sketch's curves in parts that no constraint ties together, the datum's first."""
    groups = core.Groups()
    for g in range(count):
        groups.of(g)
    for e in entries:
        own = [g for g in e.curves() if g >= 0]
        for g in own[1:]:
            if (own[0], g) != (datum[0], datum[0]):
                groups.join(own[0], g)
    parts = {}
    for g in range(count):
        parts.setdefault(groups.of(g), []).append(g)
    return sorted(parts.values(), key=lambda p: (datum[0] not in p, p))


def _search(doc, sketch, style, datum, tol, reach, deadline, fix=False):
    drawing = read(sketch, datum, tol)
    geometry = list(sketch.Geometry)
    projected = {-3 - k: g for k, g in enumerate(list(sketch.ExternalGeo)[2:])}
    old = [
        _Entry(c, None, i)
        for i, c in enumerate(sketch.Constraints)
        if c.Driving and c.IsActive  # (a driven size says nothing to the solver)
    ]
    trial = _Trial(doc, geometry, range(len(geometry)), old, projected)
    try:
        search = _Search(trial, reach, deadline)
        if not search.ok:
            raise AutoConstrainError(
                tr("the sketch's own constraints do not fit together: fix those shown in red first")
            )
        if search.left == 0:  # (asked here: the open sketch's own DoF can be an old answer)
            raise AutoConstrainError(tr("the sketch is fully constrained already: nothing is missing"))
        search.take(core.relations(drawing, style))
        entries, late = trial.entries, search.late
        if style == core.SYMMETRIC and not any(
            e.args and e.args[0] == "Symmetric" for e in entries
        ):
            return None  # (nothing is alike on two sides: no result of its own)
        settled = list(trial.sketch.Geometry)[: len(geometry)] if tol > EXACT else geometry
        if tol > EXACT:
            # (the last try may have been one that did not fit: the curves as they are now)
            trial.solve(entries)
            settled = list(trial.sketch.Geometry)[: len(geometry)]
    finally:
        trial.remove()
    if tol > EXACT:
        # (a relation can say something new where a curve was drawn and nothing where it is now)
        entries, _left = _together(doc, settled, old, entries, 0, projected, reach, deadline)
    # what was taken says which points stand in one row; sizes are read off the settled curves
    helpers = {c.First for c in sketch.Constraints if c.Type == "InternalAlignment"}
    curves = [
        describe(i, g, bool(sketch.getConstruction(i)), i in helpers) for i, g in enumerate(settled)
    ] + [describe(g, c) for g, c in projected.items()]
    said = [e.args or _args_of(e.con) for e in entries]
    drawing = core.Drawing(curves, [a for a in said if a], datum, EXACT)
    splines = [g for g, c in enumerate(settled) if fixable(sketch, g, c) and g not in helpers]
    out, left, loose = [], 0, []
    held = dict(projected)
    for part in _parts(len(geometry), entries, datum):
        inside = set(part)
        mine = [e for e in entries if inside & set(e.curves())]
        trial = _Trial(doc, settled, part, mine, {g: c for g, c in held.items() if g not in inside})
        try:
            search = _Search(trial, max(EXACT, reach) if tol > EXACT else reach, deadline)
            search.take(core.dimensions(drawing, style, inside), stop_at_zero=True)
            if fix and search.left:
                search.take([core.Candidate(("Block", g)) for g in splines if g in inside])
            late = late or search.late
            out += trial.entries
            left += search.left
            if search.left:
                trial.solve(trial.entries)  # (the last try may have been one that did not fit)
                loose += [g for g in trial.loose() if g in inside and g not in helpers]
        finally:
            trial.remove()
        if datum[0] in inside:
            held[datum[0]] = settled[datum[0]]  # (placed now: the other parts measure from it)
    out, left = _together(doc, settled, old, out, left, projected, max(reach, EXACT), deadline)
    kept = {e.index for e in out if e.index is not None}
    dropped = [e.index for e in old if e.index not in kept]
    result = Result(style, [e.args for e in out if e.args], dropped, left, loose, not late)
    result.key = core.signature(result.accepted, drawing)
    result.curves = drawing.curves
    if tol > EXACT:
        from .sketch_geometry import same_curve

        result.moved = {
            g: b for g, (a, b) in enumerate(zip(geometry, settled)) if not same_curve(a, b, EXACT)
        }
    return result


def _together(doc, geometry, old, entries, left, projected, reach, deadline):
    """The parts' constraints checked on the whole sketch (it is what they go into): (entries,
    degrees of freedom). When they do not fit together the new ones are taken again, one after
    the other."""
    # (in apply()'s order, what the sketch has first: the solver's answer depends on it)
    entries = sorted(entries, key=lambda e: len(old) + 1e6 if e.index is None else e.index)
    trial = _Trial(doc, geometry, range(len(geometry)), entries, projected)
    try:
        ok, found = trial.solve(entries)
        if ok and trial.moved() <= reach:
            return entries, found
        gone = {e.index for e in old} - {e.index for e in entries}
        trial.entries = [e for e in old if e.index not in gone]
        search = _Search(trial, reach, max(deadline, time.monotonic() + 3.0))
        search.take([core.Candidate(e.args) for e in entries if e.args])
        return trial.entries, search.left
    finally:
        trial.remove()


def propose(sketch, datum=core.ORIGIN, tolerance=0.0, styles=core.STYLES, fix_splines=False):
    """[Result], the one with the fewest dimensions that leaves the least open first. The
    sketch is not touched. Raises AutoConstrainError with the reason when there is nothing to
    propose. `tolerance`: Modify Geometry's, 0 = no curve moves. `fix_splines`: a spline sizes
    alone leave free is fixed where it is (Fix/Unfix frees it again)."""
    from . import preview

    if not sketch.GeometryCount:
        raise AutoConstrainError(tr("the sketch is empty: draw something first"))
    if tolerance < 0 or tolerance > MAX_TOLERANCE:
        raise AutoConstrainError(tr("the tolerance goes from 0 to {most} mm", most="%g" % MAX_TOLERANCE))
    if datum != core.ORIGIN and datum not in read(sketch).points:
        raise AutoConstrainError(tr("the datum is a point of the sketch or its origin"))
    tol = max(EXACT, float(tolerance))
    reach = 10 * EXACT if tolerance <= 0 else 3 * tol
    doc = _open_scratch()
    results, reason = [], None
    started = time.monotonic()
    try:
        with preview.quiet():
            for n, style in enumerate(styles):
                deadline = started + BUDGET * (n + 1) / len(styles)
                try:
                    found = _search(doc, sketch, style, datum, tol, reach, deadline, fix_splines)
                except AutoConstrainError as exc:
                    reason = exc
                    break
                if (
                    found is not None
                    and found.accepted
                    and not any(r.key == found.key for r in results)
                ):
                    results.append(found)
    finally:
        _close_scratch(doc)
    if reason is not None:
        raise reason
    if not results:
        raise AutoConstrainError(tr("nothing was found to add"))
    results.sort(key=lambda r: (r.left, core.counts(r.accepted)[1]))
    log(
        "AutoConstrain: %d result(s) for %s in %.1f s: %s"
        % (
            len(results),
            sketch.Label,
            time.monotonic() - started,
            "; ".join("%s (%s)" % (r.title, r.text) for r in results),
        )
    )
    return results


def _open_scratch():
    """A hidden throw-away document; the design stays the active one."""
    import FreeCAD as App

    active = App.ActiveDocument.Name if App.ActiveDocument is not None else None
    doc = App.newDocument("Fission180AutoConstrain", "scratch", True, True)
    try:
        doc.UndoMode = 0
    except Exception:
        pass
    if active:
        try:
            App.setActiveDocument(active)
        except Exception as exc:
            warn("AutoConstrain: %s" % exc)
    return doc


def _close_scratch(doc):
    import FreeCAD as App

    try:
        App.closeDocument(doc.Name)
    except Exception as exc:
        warn("AutoConstrain: %s" % exc)


# -- into the sketch ------------------------------------------------------------------------------
def apply(sketch, result):
    """Add `result` to the sketch (inside the caller's undo step). Returns the indices of the
    new constraints. Raises AutoConstrainError when the sketch does not solve with it."""
    for index in sorted(result.dropped, reverse=True):
        sketch.delConstraint(index, True)
    if result.moved:  # (Modify Geometry: from where the search left them, not found anew)
        from .sketch_geometry import set_geometry

        set_geometry(sketch, result.moved)
    first = len(sketch.Constraints)
    sketch.addConstraint([_constraint(args) for args in result.accepted])
    if sketch.solve() != 0 or sketch.ConflictingConstraints or sketch.RedundantConstraints:
        raise AutoConstrainError(tr("the sketch does not solve with this result"))
    new = list(range(first, len(sketch.Constraints)))
    try:
        place_labels(sketch, first, result)
    except Exception as exc:
        warn("AutoConstrain: the labels: %s" % exc)
    return new


def layout(curves, accepted):
    """Where the texts of the dimensions in `accepted` go: {position in the list: (x, y)}. The
    level and upright ones side by side below and left of the drawing, small ones nearest, so
    none lies on another; a line's length beside it, a circle's size off its rim.
    `curves`: {curve: description} (Drawing.curves)."""
    points = {core.ORIGIN: (0.0, 0.0)}
    for c in curves.values():
        for pos, p in c["pts"].items():
            points[(c["id"], pos)] = p
    rim = list(points.values())
    for c in curves.values():
        if c["kind"] == "circle":
            (x, y), r = c["pts"][3], c["r"]
            rim += [(x - r, y - r), (x + r, y + r)]
    low = (min(p[0] for p in rim), min(p[1] for p in rim))
    high = (max(p[0] for p in rim), max(p[1] for p in rim))
    gap = max(0.07 * math.hypot(high[0] - low[0], high[1] - low[1]), 1e-3)
    rows = {"DistanceX": 0, "DistanceY": 0}
    out, turn = {}, 0
    sizes = [i for i, args in enumerate(accepted) if args[0] in core.DIMENSIONS]
    for i in sorted(sizes, key=lambda i: (accepted[i][-1], i)):
        args = accepted[i]
        kind = args[0]
        if kind in rows:
            p, q = points[tuple(args[1:3])], points[tuple(args[3:5])]
            rows[kind] += 1
            off = gap * (0.3 + rows[kind])
            if kind == "DistanceX":
                out[i] = ((p[0] + q[0]) / 2.0, low[1] - off)
            else:
                out[i] = (low[0] - off, (p[1] + q[1]) / 2.0)
        elif kind in ("Radius", "Diameter"):
            c = curves[args[1]]
            way = math.radians(40 + 25 * (turn % 3))
            if c["kind"] == "arc":  # (its label off the arc that is drawn, not the rest)
                a, b = [
                    math.atan2(c["pts"][k][1] - c["pts"][3][1], c["pts"][k][0] - c["pts"][3][0])
                    for k in (1, 2)
                ]
                way = a + ((b - a) % (2 * math.pi)) / 2.0
            turn += 1
            (x, y), far = c["pts"][3], c["r"] + gap
            out[i] = (x + far * math.cos(way), y + far * math.sin(way))
        elif kind == "Distance":
            c = curves[args[1]]
            (ax, ay), (bx, by) = c["pts"][1], c["pts"][2]
            u = c["out"][1]
            out[i] = ((ax + bx) / 2.0 - gap * u[1], (ay + by) / 2.0 + gap * u[0])
        elif kind == "Angle":
            first, second = curves[args[1]], curves[args[3]]
            x, y = first["pts"][args[2]]
            u, v = first["out"][args[2]], second["out"][args[4]]
            way = _unit(u[0] + v[0], u[1] + v[1])
            out[i] = (x + 1.5 * gap * way[0], y + 1.5 * gap * way[1])
    return out


def place_labels(sketch, first, result):
    """The new dimensions' texts where layout() (and the preview) has them; `first`: the
    index of the result's first constraint."""
    from . import sketch_dimension_core as dims

    points = {core.ORIGIN: (0.0, 0.0)}
    for c in result.curves.values():
        for pos, p in c["pts"].items():
            points[(c["id"], pos)] = p
    for i, cursor in layout(result.curves, result.accepted).items():
        args = result.accepted[i]
        kind = args[0]
        if kind in ("DistanceX", "DistanceY"):
            place = dims.linear_label(
                kind, points[tuple(args[1:3])], points[tuple(args[3:5])], cursor
            )
        elif kind == "Distance":
            place = dims.linear_label(kind, points[(args[1], 1)], points[(args[1], 2)], cursor)
        elif kind in ("Radius", "Diameter"):
            c = result.curves[args[1]]
            place = dims.radial_label(c["pts"][3], c["r"], cursor)
        else:
            corner = points[tuple(args[1:3])]
            place = (math.hypot(cursor[0] - corner[0], cursor[1] - corner[1]), 0.0)
        sketch.setLabelDistance(first + i, place[0])
        sketch.setLabelPosition(first + i, place[1])


def fixable(sketch, n, geometry):
    """Curve `n` is one no size holds, so fix_splines may fix it: a spline, or an ellipse without
    its two axis lines (a DXF's or SVG's: sizes take hold of an ellipse by them)."""
    if geometry.TypeId == SPLINE:
        return True
    if geometry.TypeId not in ("Part::GeomEllipse", "Part::GeomArcOfEllipse"):
        return False
    lines = {c.First for c in sketch.Constraints
             if c.Type == "InternalAlignment" and c.Second == n}  # fmt: skip
    return not any(sketch.Geometry[g].TypeId == "Part::GeomLineSegment" for g in lines)


def free_spline(sketch, result):
    """True when a spline (or an ellipse without axes) is among the curves `result` leaves free
    (sizes do not hold its middle: fix_splines does)."""
    try:
        return any(fixable(sketch, g, sketch.Geometry[g]) for g in result.loose)
    except Exception:
        return False


def curve_words(sketch, curves, limit=4):
    """ "Spline 3 and Line 5" for curves that can still move."""
    from . import sketch_explain, sketch_explain_core

    if not curves:
        return tr("a curve")  # (FreeCAD did not say which)
    names, _kinds = sketch_explain.names(sketch)
    return sketch_explain_core.join_list(
        [sketch_explain_core.curve_name(g, names) for g in curves], limit
    )
