# SPDX-License-Identifier: LGPL-2.1-or-later
"""A size from an edge keeps its side: a hole drawn 12 mm inside a plate's right edge stays inside.

FreeCAD's distance from a point to a line has no side: both places 12 mm from the line answer it, and
its solver goes to the one nearer to where the point was. A plate made half as wide took its edge
past the hole, and the hole came out 12 mm outside the plate, with nothing red (2026-12-23: every
sketch sized from a projected edge, once the edge moved more than that size). The same goes for a
circle that touches a line. Fusion keeps the side.

So before a recompute changes a sketch's projected edges or sizes, the side of each such size is
noted (note), and when the sketch comes out with one on the other side (settle), what was drawn is
put back where it was, moved along with the edges it is sized from, and solved from there.
picks.Keeper calls both. No GUI code."""

import math

import FreeCAD as App

from . import log

CHANGES = ("ExternalGeo", "Constraints")  # what a recompute changes before it solves
_NOTED = {}  # (document, sketch) -> (its geometry, {constraint number: _Side}) before this recompute
_SETTLING = set()  # sketches being put right now
NEAR = 1e-7


class _Side:
    """`sign`: the side of the line (its own direction) the point, or the circle's middle, is on;
    `way`: the direction from the line to it."""

    def __init__(self, kind, ends, far, normal):
        self.kind, self.ends = kind, ends
        self.sign = 1 if far > 0 else -1
        self.way = normal * self.sign

    def now(self, ends, normal):
        """The sign that side has on the line of `ends`: a size can be on another line by now, the
        same edge projected again, which may run the other way (projected_curves.py)."""
        if ends[1] == self.ends[1]:
            return self.sign
        return 1 if normal.dot(self.way) > 0 else -1


def note(sketch, prop):
    """Called before property `prop` of `sketch` changes."""
    if prop not in CHANGES or sketch.TypeId != "Sketcher::SketchObject":
        return
    if not sketch.Document.Recomputing:
        return
    key = (sketch.Document.Name, sketch.Name)
    if key in _NOTED or key in _SETTLING or "Invalid" in sketch.State:
        return
    sides = sides_of(sketch)
    _NOTED[key] = (list(sketch.Geometry), sides) if sides else (None, {})


def forget(doc_name):
    for key in [k for k in _NOTED if k[0] == doc_name]:
        del _NOTED[key]


def settle(sketch):
    """`sketch` was computed: a size that went to the other side of its edge is taken back. True when
    one was; the sketch is computed again then."""
    from . import picks

    key = (sketch.Document.Name, sketch.Name)
    # (a timeline operation computes it several times: what it was before the operation counts)
    kept = picks.operating(sketch.Document)
    geometry, sides = (_NOTED.get if kept else _NOTED.pop)(key, (None, None))
    if not sides or len(geometry) != len(sketch.Geometry) or "Invalid" in sketch.State:
        return False
    turned = _turned(sketch, sides)
    if not turned:
        return False
    _SETTLING.add(key)
    came_out = list(sketch.Geometry)
    try:
        sketch.Geometry = _moved_along(sketch, geometry, sides, turned)
        if sketch.solve() == 0 and not _turned(sketch, sides):
            sketch.recompute()
            log("%s: sizes kept on their side of the edge: %d" % (sketch.Label, len(turned)))
            return True
        sketch.Geometry = came_out
        sketch.solve()
        sketch.recompute()
    except Exception as exc:
        log("%s: a size may have changed sides: %s" % (sketch.Label, exc))
    finally:
        _SETTLING.discard(key)
    return False


# -- sides -----------------------------------------------------------------------------------------
def _geo(sketch, number):
    return sketch.Geometry[number] if number >= 0 else sketch.ExternalGeo[-number - 1]


def _is_line(geo):
    return geo.TypeId == "Part::GeomLineSegment"


def _middle(geo):
    """The middle of a circle or an arc, None for anything else."""
    return App.Vector(geo.Center) if geo.TypeId in ("Part::GeomCircle", "Part::GeomArcOfCircle") else None


def _ends(sketch, constraint):
    """((number of the point's curve, which point of it), number of the line) of a size that has two
    sides, or None. Which point 3: the middle (of a circle that touches the line, too)."""
    if constraint.Type not in ("Distance", "Tangent") or constraint.Second < -len(sketch.ExternalGeo):
        return None
    one = (constraint.First, constraint.FirstPos)
    two = (constraint.Second, constraint.SecondPos)
    for point, line in ((one, two), (two, one)):
        if constraint.Type == "Distance" and line[1] != 0:
            continue
        if not _is_line(_geo(sketch, line[0])):
            continue
        round_ = _middle(_geo(sketch, point[0])) is not None
        if constraint.Type == "Distance" and point[1] != 0:
            return point, line[0]
        if round_ and (constraint.Type == "Tangent" or point[1] == 0):
            return (point[0], 3), line[0]
    return None


def _across(sketch, ends):
    """(how far the point is from the line, below 0 on its right; the line's normal)."""
    (curve, which), line = ends
    geo = _geo(sketch, line)
    start = App.Vector(geo.StartPoint)
    way = App.Vector(geo.EndPoint) - start
    if way.Length < NEAR:
        return 0.0, App.Vector()
    way.normalize()
    normal = App.Vector(-way.y, way.x, 0)
    return (App.Vector(sketch.getPoint(curve, which)) - start).dot(normal), normal


def sides_of(sketch):
    """{number of a constraint: _Side} of the sizes that could be answered on either side."""
    found = {}
    for i, constraint in enumerate(sketch.Constraints):
        if constraint.Type not in ("Distance", "Tangent"):
            continue
        try:
            if not constraint.Driving or not sketch.getActive(i):
                continue
            ends = _ends(sketch, constraint)
            if ends is None:
                continue
            far, normal = _across(sketch, ends)
        except Exception:
            continue
        if abs(far) > NEAR:
            found[i] = _Side(constraint.Type, ends, far, normal)
    return found


def _turned(sketch, sides):
    """The numbers of the constraints that are on another side now."""
    turned = []
    constraints = sketch.Constraints
    for i, side in sides.items():
        if i >= len(constraints) or constraints[i].Type != side.kind:
            continue
        ends = _ends(sketch, constraints[i])
        if ends is None or ends[0] != side.ends[0]:
            continue
        far, normal = _across(sketch, ends)
        if abs(far) > NEAR and (far > 0) != (side.now(ends, normal) > 0):
            turned.append(i)
    return turned


# -- where to solve from -----------------------------------------------------------------------------
def _together(sketch):
    """{number of a drawn curve: the first of those it is joined to by any constraint}"""
    lead = list(range(len(sketch.Geometry)))

    def first(i):
        while lead[i] != i:
            i = lead[i]
        return i

    for constraint in sketch.Constraints:
        mine = [n for n in (constraint.First, constraint.Second, constraint.Third) if 0 <= n < len(lead)]
        for other in mine[1:]:
            lead[first(other)] = first(mine[0])
    return {i: first(i) for i in range(len(lead))}


def _moved_along(sketch, before, sides, turned):
    """What was drawn, as it was `before` this recompute, each group that hangs together moved so
    that its sizes from edges are right (the least move that does it)."""
    groups = _together(sketch)
    constraints = sketch.Constraints
    wanted = {}  # group -> [(normal, how far to go along it)]
    now = list(sketch.Geometry)
    for i in set(sides):
        ends = _ends(sketch, constraints[i]) if i < len(constraints) else None
        if ends is None or ends[0] != sides[i].ends[0]:
            continue
        (curve, which), line = ends
        if curve < 0 or line >= 0:
            continue
        far, normal = _across(sketch, ends)
        size = abs(constraints[i].Value) if constraints[i].Type == "Distance" else abs(far)
        if which == 3 and constraints[i].Type == "Distance" and 0 in (
            constraints[i].FirstPos, constraints[i].SecondPos) and constraints[i].FirstPos == constraints[i].SecondPos:  # fmt: skip
            size += float(now[curve].Radius)
        stood = App.Vector(_point_of(before[curve], which))
        geo = _geo(sketch, line)
        was = (stood - App.Vector(geo.StartPoint)).dot(normal)
        wanted.setdefault(groups[curve], []).append((normal, sides[i].now(ends, normal) * size - was))
    moves = {group: _least(rows) for group, rows in wanted.items()}
    turned_groups = {groups[e] for i in turned for e in (sides[i].ends[0][0], sides[i].ends[1]) if e >= 0}
    drawn = []
    for n, geo in enumerate(now):
        if groups[n] in turned_groups:
            geo = before[n].copy()
            move = moves.get(groups[n])
            if move is not None:
                geo.translate(move)
        drawn.append(geo)
    return drawn


def _point_of(geo, which):
    if which == 3:
        return geo.Center
    if which == 1 and geo.TypeId == "Part::GeomPoint":
        return App.Vector(geo.X, geo.Y, 0)
    return geo.StartPoint if which == 1 else geo.EndPoint


def _least(rows):
    """The shortest move with `move . normal = far` for each (normal, far), as near as it goes."""
    import numpy as np

    a = np.array([[n.x, n.y] for n, _far in rows])
    b = np.array([far for _n, far in rows])
    x, y = np.linalg.lstsq(a, b, rcond=None)[0]
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    return App.Vector(float(x), float(y), 0)
