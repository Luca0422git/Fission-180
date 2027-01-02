# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tying the copies of a sketch pattern to their originals (wave 7, the book parity report).

Fusion's sketch pattern keeps its copies where the pattern puts them: they follow the
original, and a sketch that was fully constrained stays so. Fission 180's copies were only
Equal to the original: 25 to 79 loose degrees of freedom, copies that drifted by micrometres
(profiles did not close) and later dimensions that did not move them (the report: Tensegrity,
Drone, Hot End, Tesla).

FreeCAD's solver has no pattern constraint. Each copy is tied point by point, with ordinary
constraints kept out of sight (FreeCAD's "virtual space"):

- a copy that is MOVED (Rectangular Pattern) along the sketch's axes: its point is a
  horizontal and a vertical distance from the original's point (Horizontal / Vertical
  between the two points where that distance is 0); along a LINE of the sketch (Direction 1
  or 2 a line): hidden "legs" from the original's point to the copy's, one per direction,
  each at a fixed angle to its direction line (0, or 90 degrees for Direction 2 at right
  angles) and of the pattern's length, so turning the line later turns the copies with it
  (Legs);
- a copy that is TURNED (Circular Pattern): a construction line from the centre to the
  original's point and one to the copy's point (the "spokes"), Equal in length and at the
  pattern's angle to each other. The spokes are hidden helper lines (sketch_helpers.py). A
  point on the centre itself stays on its original;
- lines by both ends, circles by their centre plus Equal, arcs by both ends plus Equal,
  points by themselves; points the originals share are tied once
  (sketch_pattern_core.tie_plan, unit tested).

Splines, ellipses and conic arcs are tied through the helper curves FreeCAD keeps for
them (its internal geometry): a spline's control-point circles (centre and Equal: the pole
and its weight), an ellipse's or hyperbola's major axis (both ends) and minor axis (Equal),
a parabola's focal axis; a conic arc's ends by one distance each (they slide along their
curve). A curve without those helpers gets them first (hidden: the sketch looks the same).
Until 0.1.0-beta.4.5.0 these copies were placed but not tied.
"""

import math

from . import log
from . import sketch_pattern_core as core
from .i18n import tr

ZERO = 1e-9
AT_CENTRE = 1e-7


def _con(*args):
    import Sketcher

    return Sketcher.Constraint(*args)


HALF_TURN = 1e-9  # rad: an arc this near half a turn is a half circle


def _half_circle(geometry, geo):
    """The sweep of arc `geo` when it is a half circle, else None."""
    try:
        g = geometry[geo]
        if g.TypeId != "Part::GeomArcOfCircle":
            return None
        sweep = float(g.LastParameter - g.FirstParameter)
        return sweep if abs(sweep - math.pi) <= HALF_TURN else None
    except Exception:
        return None


def _point(sketch, geo, pos):
    """The sketch point (x, y) of (geo, pos); the origin for (-1, 1)."""
    if geo == -1 and pos == 1:
        return (0.0, 0.0)
    from .sketch_build import geometry

    return _point_of(geometry(sketch, geo), pos)


def _point_of(g, pos):
    """The point (x, y) of curve `g` at `pos` (1 start, 2 end, else its centre)."""
    if g.TypeId == core.POINT:
        return (g.X, g.Y)
    if pos == 1:
        p = g.StartPoint
    elif pos == 2:
        p = g.EndPoint
    else:
        p = g.Center
    return (p.x, p.y)


def supported(sketch, geo):
    try:
        return sketch.Geometry[geo].TypeId in core.TIED_TYPES
    except Exception:
        return False


def plan(sketch, picked):
    """sketch_pattern_core.tie_groups for the picked curves that can be tied:
    (types, (points, singles, equals, joins))."""
    types = {g: sketch.Geometry[g].TypeId for g in picked if supported(sketch, g)}
    coincidents = []
    for c in sketch.Constraints:
        if c.Type == "Coincident" and c.First in types and c.Second in types:
            coincidents.append((c.First, c.FirstPos, c.Second, c.SecondPos))
    return types, core.tie_groups(types, coincidents)


# -- the helper curves of splines and conics --------------------------------------------------
def helpers_of(sketch, geo, constraints=None, facades=None, geometry=None):
    """{(role, index): helper geo} of the helper curves of curve `geo` that carry its ties
    (sketch_pattern_core.HELPER_TIES; index: a control point's pole, else 0)."""
    constraints = sketch.Constraints if constraints is None else constraints
    facades = sketch.GeometryFacadeList if facades is None else facades
    geometry = sketch.Geometry if geometry is None else geometry
    out = {}
    poles = None
    for c in constraints:
        if c.Type != "InternalAlignment" or c.Second != geo or not 0 <= c.First < len(facades):
            continue
        role = str(facades[c.First].InternalType)
        if role not in core.HELPER_TIES:
            continue
        index = 0
        if role == "BSplineControlPoint":
            if poles is None:
                poles = [(p.x, p.y) for p in geometry[geo].getPoles()]
            centre = geometry[c.First].Center
            index = core.nearest_index((centre.x, centre.y), poles)
        out[(role, index)] = c.First
    return out


def all_helpers(sketch, geo, constraints=None):
    """Every helper curve of `geo` (InternalAlignment), the ones without ties too."""
    constraints = sketch.Constraints if constraints is None else constraints
    return [
        c.First
        for c in constraints
        if c.Type == "InternalAlignment" and c.Second == geo and c.First >= 0
    ]


def helpers_by_owner(constraints):
    """{curve: [its helper curves]} of every curve with helpers (one pass)."""
    out = {}
    for c in constraints:
        if c.Type == "InternalAlignment" and c.First >= 0 and c.Second >= 0:
            out.setdefault(c.Second, []).append(c.First)
    return out


def ensure_helpers(sketch, geos):
    """The splines and conics of `geos` that lack the helper curves their ties need get
    them (FreeCAD's exposeInternalGeometry), hidden (sketch_helpers: the sketch looks as
    before). Returns the helper curves added."""
    from . import sketch_helpers, sketch_spline_edit

    added = []
    kinds = {}
    geometry = sketch.Geometry
    for geo in geos:
        if 0 <= geo < len(geometry):
            kinds[geo] = geometry[geo].TypeId
    for geo in geos:
        try:
            roles = core.HELPER_ROLES.get(kinds.get(geo))
            if not roles:
                continue
            have = {role for role, _ in helpers_of(sketch, geo)}
            if all(role in have for role in roles):
                continue
            before = len(sketch.Geometry)
            sketch_spline_edit.expose(sketch, geo)
            new = list(range(before, len(sketch.Geometry)))
            sketch_helpers.hide(sketch, new)
            added += new
        except Exception as exc:
            log("pattern ties: helper curves of curve %d: %s" % (geo, exc))
    if added:
        log("pattern ties: %d hidden helper curve(s) added to splines / conics" % len(added))
    return added


def expose_copy(sketch, original, copy):
    """Give the copy of a spline or conic its helper curves, as the original's: hidden
    where the original's are; the size constraints FreeCAD puts on new control points
    (Weight, Equal) are taken off again: the copy's weights are tied to the original's.
    (Call it for the copies of splines and conics only: it reads the whole sketch.)"""
    from . import sketch_helpers, sketch_spline_edit

    first_con = len(sketch.Constraints)
    before = len(sketch.Geometry)
    sketch_spline_edit.expose(sketch, copy)
    if len(sketch.Geometry) == before:
        return
    constraints = sketch.Constraints
    extra = [
        i
        for i in range(first_con, len(constraints))
        if constraints[i].Type != "InternalAlignment"
    ]
    if extra:
        sketch.delConstraints(extra, False, True)
    hidden = sketch_helpers.hidden(sketch)
    constraints = sketch.Constraints
    facades = sketch.GeometryFacadeList
    geometry = sketch.Geometry
    theirs = helpers_of(sketch, original, constraints, facades, geometry)
    mine = helpers_of(sketch, copy, constraints, facades, geometry)
    to_hide = [mine[key] for key in mine if key in theirs and theirs[key] in hidden]
    others = set(all_helpers(sketch, copy, constraints)) - set(mine.values())
    if any(h in hidden for h in all_helpers(sketch, original, constraints)):
        to_hide += [g for g in others]
    if to_hide:
        sketch_helpers.hide(sketch, to_hide)


def helper_pairs(sketch, picked, mapping, constraints=None, facades=None, geometry=None):
    """[(original helper, copy helper, role)] of the picked splines and conics in one copy
    (`mapping` {original: copy})."""
    out = []
    for g in picked:
        try:
            kind = (geometry if geometry is not None else sketch.Geometry)[g].TypeId
            if core.HELPER_ROLES.get(kind) is None:
                continue
            theirs = helpers_of(sketch, g, constraints, facades, geometry)
            mine = helpers_of(sketch, mapping[g], constraints, facades, geometry)
        except Exception as exc:
            log("pattern ties: curve %d: %s" % (g, exc))
            continue
        for key, h in sorted(theirs.items()):
            if key in mine:
                out.append((h, mine[key], key[0]))
    return out


def _tangent(sketch, item):
    """The direction a conic arc runs at its end `item` (geo, pos)."""
    from .sketch_build import geometry

    g = geometry(sketch, item[0])
    t = g.tangent(g.FirstParameter if item[1] == 1 else g.LastParameter)
    t = t[0] if isinstance(t, (list, tuple)) else t
    return (t.x, t.y)


def moved_ties(sketch, original, copy, offset, only=None):
    """The constraints that keep point `copy` (geo, pos) at `offset` (dx, dy) from point
    `original` (only "x" or "y": that coordinate alone, for a point that slides along its
    curve)."""
    out = []
    for axis, value, level, distance in (
        ("x", offset[0], "Vertical", "DistanceX"),
        ("y", offset[1], "Horizontal", "DistanceY"),
    ):
        if only is not None and axis != only:
            continue
        # (same x: FreeCAD's "Vertical" between two points; same y: "Horizontal")
        if abs(value) < ZERO:
            out.append(_con(level, original[0], original[1], copy[0], copy[1]))
        elif value > 0:
            out.append(_con(distance, original[0], original[1], copy[0], copy[1], value))
        else:
            out.append(_con(distance, copy[0], copy[1], original[0], original[1], -value))
    return out


class Spokes:
    """The hidden lines from a circular pattern's centre: one to each tied point of the
    originals (made when first needed), one to each tied point of each copy.

    The points are read from the sketch's curves as they were when the first spoke was
    needed (the originals and copies are in the sketch then, and adding a line moves
    nothing), and the lines are added together by add() once all are known: their indices
    follow each other in the order they were asked for, as one by one. Each point read the
    whole sketch again and each line was added on its own: 0.5-1.4 s per Circular Pattern
    OK (S14-11)."""

    def __init__(self, sketch, centre_item, centre):
        self.sketch = sketch
        self.centre_item = tuple(centre_item)
        self.centre = centre
        self.of_original = {}
        self.lines = []
        self.geos = list(sketch.Geometry)
        self.first = len(self.geos)  # the index the first spoke gets
        self.ends = []  # where the spokes go, in order

    def _point(self, item):
        geo, pos = item
        if geo < 0:
            return _point(self.sketch, geo, pos)
        return _point_of(self.geos[geo], pos)

    def _line(self, to_item):
        self.ends.append(self._point(to_item))
        return self.first + len(self.ends) - 1

    def add(self):
        """Add the spokes worked out, in one call; their indices (self.lines)."""
        import FreeCAD as App
        import Part

        if not self.ends:
            return self.lines
        lines = [
            Part.LineSegment(
                App.Vector(self.centre[0], self.centre[1], 0), App.Vector(p[0], p[1], 0)
            )
            for p in self.ends
        ]
        ids = self.sketch.addGeometry(lines, True)
        ids = list(ids) if isinstance(ids, (list, tuple)) else [ids]
        wanted = list(range(self.first, self.first + len(lines)))
        if ids != wanted:
            raise RuntimeError(tr("the pattern's hidden lines are not where they were expected"))
        self.lines = ids
        return ids

    def _ends(self, spoke, item):
        c = self.centre_item
        return [
            _con("Coincident", spoke, 1, c[0], c[1]),
            _con("Coincident", spoke, 2, item[0], item[1]),
        ]

    def at_centre(self, item):
        p = self._point(item)
        return math.hypot(p[0] - self.centre[0], p[1] - self.centre[1]) <= AT_CENTRE

    def ties(self, original, copy, degrees, only=None):
        """The constraints that keep point `copy` at `original` turned by `degrees` (only
        "angle" or "length": that one, for a point that slides along its curve)."""
        if self.at_centre(original):
            return [_con("Coincident", copy[0], copy[1], original[0], original[1])]
        out = []
        base = self.of_original.get(original)
        if base is None:
            base = self.of_original[original] = self._line(original)
            out += self._ends(base, original)
        spoke = self._line(copy)
        out += self._ends(spoke, copy)
        if only in (None, "length"):
            out.append(_con("Equal", base, spoke))
        if only in (None, "angle"):
            out.append(_con("Angle", base, 1, spoke, 1, core.wrap_turn(degrees)))
        return out

    def spoke_of(self, item):
        p = self._point(item)
        return (p[0] - self.centre[0], p[1] - self.centre[1])


class Legs:
    """The hidden lines that tie a moved copy to a direction LINE (not the sketch's axes):
    from the original's point along Direction 1, then along Direction 2, to the copy's
    point; each at its angle to its direction line (FreeCAD's Angle of two lines, signed:
    the leg runs the way the direction does, so the angle is 0, or 90 degrees for a
    Direction 2 at right angles to Direction 1) and as long as the pattern says. Turning
    the line turns the legs, and the copies follow. Points and lines are worked out first
    and added together (add), as Spokes."""

    def __init__(self, sketch, directions):
        self.sketch = sketch
        self.directions = directions  # ((ref geo, angle, unit), (ref geo, angle, unit))
        self.geos = list(sketch.Geometry)
        self.first = len(self.geos)
        self.ends = []  # (start, end) sketch points of each leg, in order
        self.lines = []

    def _point(self, item):
        geo, pos = item
        if geo < 0:
            return _point(self.sketch, geo, pos)
        return _point_of(self.geos[geo], pos)

    def ties(self, original, copy, offset, only=None):
        """The constraints that keep point `copy` at `offset` from `original` along the
        directions (only: "x" / "y" for a point that slides along its curve: the leg of
        the direction it slides most along, as sketch_pattern_core.single_tie)."""
        (ref1, angle1, u1), (ref2, angle2, u2) = self.directions
        a, b = core.offset_parts(offset, u1, u2)
        legs = [(a, ref1, angle1, u1), (b, ref2, angle2, u2)]
        legs = [leg for leg in legs if abs(leg[0]) > ZERO]
        if not legs:
            return [_con("Coincident", copy[0], copy[1], original[0], original[1])]
        start = self._point(original)
        out = []
        here = original  # (geo, pos) of the point the next leg starts at
        for i, (value, ref, angle, u) in enumerate(legs):
            last = i == len(legs) - 1
            end = (start[0] + u[0] * value, start[1] + u[1] * value)
            index = self.first + len(self.ends)
            forward = value > 0  # the leg runs the direction's way: start here, end there
            self.ends.append((start, end) if forward else (end, start))
            at_here, at_there = (1, 2) if forward else (2, 1)
            out.append(_con("Coincident", index, at_here, here[0], here[1]))
            if last:
                out.append(_con("Coincident", index, at_there, copy[0], copy[1]))
            out.append(_con("Angle", ref, index, angle))
            out.append(_con("Distance", index, abs(value)))
            here, start = (index, at_there), end
        return out

    def add(self):
        import FreeCAD as App
        import Part

        if not self.ends:
            return self.lines
        lines = [
            Part.LineSegment(App.Vector(a[0], a[1], 0), App.Vector(b[0], b[1], 0))
            for a, b in self.ends
        ]
        ids = self.sketch.addGeometry(lines, True)
        ids = list(ids) if isinstance(ids, (list, tuple)) else [ids]
        if ids != list(range(self.first, self.first + len(lines))):
            raise RuntimeError(tr("the pattern's hidden lines are not where they were expected"))
        self.lines = ids
        return ids


def directions_of(sketch, refs, vectors):
    """((ref geo, angle, unit), (ref geo, angle, unit)) for Legs, or None when both
    directions are the sketch's axes (the copies are tied by X and Y distances then).
    refs: the two directions as the tool keeps them (a geometry index, or "perpendicular"
    for Direction 2 at right angles to Direction 1); vectors: their unit vectors now."""
    ref1, ref2 = refs
    if ref1 in (-1, -2) and ref2 in (-1, -2):
        return None
    if not isinstance(ref1, int):
        return None
    first = (ref1, 0.0, tuple(vectors[0]))
    if ref2 == "perpendicular" or not isinstance(ref2, int):
        second = (ref1, math.pi / 2.0, tuple(vectors[1]))
    else:
        second = (ref2, 0.0, tuple(vectors[1]))
    return first, second


def build(sketch, picked, moves, mappings, centre_item=None, joined=None, directions=None,
          skip=()):
    """The tie constraints of the copies: (constraints, helper lines, tied, untied).
    moves: the copies' moves (sketch_pattern_core); mappings: per move {original: copy} of
    the picked curves; centre_item: the circular pattern's centre (geo, pos); joined: per
    move, which copies still need the Coincidents their curves share (True: all, False:
    none, a set: those copies; an edit keeps the copies it can, with theirs); directions:
    directions_of (legs to direction lines), None for X and Y distances; skip: copies not
    to tie (the user changed them: a trim). Adds the hidden lines to the sketch (the caller
    hides them and adds the constraints). A spline's or conic's copies must have their
    helper curves (expose_copy) before this."""
    types, (points, singles, equals, joins) = plan(sketch, picked)
    constraints = []
    spokes = None
    legs = None
    constraints_now = sketch.Constraints
    facades = sketch.GeometryFacadeList
    geometry = sketch.Geometry
    skip = set(skip)
    tangents = {}
    for item in singles:
        try:
            tangents[item] = _tangent(sketch, item)
        except Exception as exc:
            log("pattern ties: end %s: %s" % (item, exc))
    if joined is None:
        joined = [True] * len(moves)
    for move, mapping, join in zip(moves, mappings, joined):
        turn = move[0] != "move"
        if turn and spokes is None:
            spokes = Spokes(sketch, centre_item, move[1])
        if not turn and directions is not None and legs is None:
            legs = Legs(sketch, directions)

        def tie(original, copy, only=None):
            if turn:
                return spokes.ties(original, copy, move[2], only)
            if legs is not None:
                return legs.ties(original, copy, move[1], only)
            return moved_ties(sketch, original, copy, move[1], only)

        for g1, p1, g2, p2 in joins:
            c1, c2 = mapping[g1], mapping[g2]
            if c1 in skip or c2 in skip:
                continue
            if join is True or (join not in (True, False) and (c1 in join or c2 in join)):
                constraints.append(_con("Coincident", c1, p1, c2, p2))
        live = [g for g in picked if mapping.get(g) not in skip]
        pairs = helper_pairs(sketch, live, mapping, constraints_now, facades, geometry)
        for h, hc, role in pairs:
            positions, equal = core.HELPER_TIES[role]
            for pos in positions:
                constraints += tie((h, pos), (hc, pos))
            if equal:
                constraints.append(_con("Equal", h, hc))
        for geo in equals:
            if mapping[geo] in skip:
                continue
            sweep = _half_circle(geometry, geo)
            if sweep is not None:
                # A half circle tied by its two ends: Equal says nothing the ends do not (its
                # centre could slide across the chord: a slot's end, the Carabiner). Its
                # angle does: the ends and the half turn set it.
                constraints.append(_con("Angle", mapping[geo], sweep))
            else:
                constraints.append(_con("Equal", geo, mapping[geo]))
        for geo, pos in points:
            if mapping[geo] not in skip:
                constraints += tie((geo, pos), (mapping[geo], pos))
        for geo, pos in singles:
            tangent = tangents.get((geo, pos))
            if tangent is None or mapping[geo] in skip:
                continue
            spoke = spokes.spoke_of((geo, pos)) if turn else None
            try:
                only = core.single_tie(tangent, spoke)
            except Exception:
                only = "length"  # (a point on the centre: the Coincident ties it)
            if legs is not None and not turn:
                only = None  # (a leg ties both ways: the point's own curve takes one)
            constraints += tie((geo, pos), (mapping[geo], pos), only)
    tied = sorted(types)
    untied = [g for g in picked if g not in types]
    lines = spokes.add() if spokes is not None else []
    if legs is not None:
        lines = lines + legs.add()
    if tied:
        log(
            "pattern ties: %d curve(s) per copy tied by %d point(s) (%d sliding), %d "
            "constraint(s), %d hidden line(s)"
            % (len(tied), len(points), len(singles), len(constraints), len(lines))
        )
    return constraints, lines, tied, untied
