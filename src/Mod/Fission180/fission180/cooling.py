# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling in the design (piece E): from a study's bodies and items to the air solver's
case (air_grid_core), the pre-check, the solve and the results kept in the design. The rules are in
cooling_core.py, the dialogs in cooling_ui.py, the air drawn in the view in cooling_view.py.

The bodies go to the solver as closed meshes, the air is everything around and between them, so the
inside of a case is found by itself. The solver's grid runs along x, y and z: a design that stands
turned is worked out along its own faces (Plan.turn, a rotation; "frame" below is that system)."""

import math
import os
import re
import subprocess
import time

import FreeCAD as App

from . import bodies, log, simulation, simulation_own, warn
from . import cooling_core as core
from .simulation_core import SimulationError

AIR_PROP = "CoolingAir"  # the result object's file with the air (air_grid_core.save_result)
HAIR = 0.02  # mm: an opening's box is this much thicker than the wall it goes through
_AIR = {}  # (design, study) -> (stamp, air_grid_core.Result)


def _grid():
    from . import air_grid_core

    if air_grid_core.np is None:
        raise SimulationError("Electronics Cooling needs numpy, which this Fission 180 does not have.")
    try:
        import scipy.sparse.linalg  # noqa: F401
    except ImportError:
        raise SimulationError("Electronics Cooling needs scipy, which this Fission 180 does not have.")
    return air_grid_core


def _np():
    return _grid().np


def solver(case, options, progress):
    """The air and heat solver (tests put a quick stand-in here)."""
    from . import air_heat_core, own_process

    return own_process.run(air_heat_core.solve, case, options, progress=progress, stopped=_grid().Stopped)


# -- the airflow settings ----------------------------------------------------------------------------
def settings(study):
    """The study's airflow settings (cooling_core.AIR)."""
    return core.air_settings(simulation.study_data(study).get("cooling"))


def shown_of(study):
    """cooling_of for what a person or Claude reads: with whether it is out of date ("stale")."""
    done = cooling_of(study)
    return dict(done, stale=simulation.out_of_date(study)) if done else done


def set_settings(study, new):
    """Change some of them ({"room": 35.0}); a value that cannot be raises SimulationError."""
    problems = core.air_problems(new)
    if problems:
        raise SimulationError(" ".join(problems))
    data = simulation.study_data(study)
    now = core.air_settings(dict(core.air_settings(data.get("cooling")), **new))
    data["cooling"] = {key: value for key, value in now.items() if value != core.AIR[key]}
    if not data["cooling"]:  # (the same study as one whose settings nobody opened: its results stay in date)
        del data["cooling"]
    simulation._save(study, simulation.STUDY_PROP, data)
    return now


# -- openings from picks -----------------------------------------------------------------------------
class Opening:
    """Where air goes through for a Fan or Vent item: a flat box in the design's coordinates.
    middle, along (unit vector through it), across: two unit vectors in it, half: its half sizes
    along those two, depth: (from, to) along `along` measured from middle. body: a fan or grille
    drawn as a body (its pick), which goes from the calculation; whole: the body picked, also when its rim stays."""

    whole = None

    def __init__(self, middle, along, across, half, depth, round_, body=None):
        self.middle, self.along, self.across = middle, along, across
        self.half, self.depth, self.round, self.body = half, depth, round_, body

    @property
    def area(self):
        """mm²"""
        return 4.0 * self.half[0] * self.half[1] * (math.pi / 4.0 if self.round else 1.0)

    def corners(self):
        a, b = (v * h for v, h in zip(self.across, self.half))
        return [
            self.middle + self.along * d + a * i + b * j for d in self.depth for i in (-1, 1) for j in (-1, 1)
        ]


NOT_AN_OPENING = (
    "%s: what was clicked is no opening. Click the inside of a hole, a flat face, or a fan or grille drawn as a body."
)


def _plane(face):
    """(a point, the outward unit normal) of a flat face, None for another."""
    if "Plane" not in type(face.Surface).__name__:
        return None
    u0, u1, v0, v1 = face.ParameterRange
    normal = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    return face.CenterOfMass, normal


def _across(normal, edges=()):
    """Two unit vectors in the plane of `normal`: along x, y or z when the plane is square to one
    of them, else along the longest straight edge."""
    axes = [App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)]
    flat = [a for a in axes if abs(a.dot(normal)) < 1e-6]
    if flat:
        first = flat[0]
    else:
        straight = [e for e in edges if "Line" in type(e.Curve).__name__]
        if straight:
            longest = max(straight, key=lambda e: e.Length)
            first = longest.Vertexes[-1].Point - longest.Vertexes[0].Point
        else:
            first = min(axes, key=lambda a: abs(a.dot(normal))).cross(normal)
        first = first - normal * first.dot(normal)
        first.normalize()
    return first, normal.cross(first)


def _circle(edges):
    """(centre, radius) when all edges lie on one circle."""
    found = None
    for edge in edges:
        curve = edge.Curve
        if "Circle" not in type(curve).__name__:
            return None
        if found and ((curve.Center - found[0]).Length > 1e-4 or abs(curve.Radius - found[1]) > 1e-4):
            return None
        found = found or (curve.Center, curve.Radius)
    return found


def _points(edges):
    out = []
    for edge in edges:
        out += [v.Point for v in edge.Vertexes]
        if "Line" not in type(edge.Curve).__name__:
            out += edge.discretize(24)
    return out


def _flat_opening(point, normal, edges, depth):
    """The Opening of a closed outline (its edges) in the plane of `normal`."""
    across = _across(normal, edges)
    circle = _circle(edges)
    if circle and sum(e.Length for e in edges) > 0.6 * 2 * math.pi * circle[1]:
        return Opening(circle[0], normal, across, (circle[1],) * 2, depth, True)
    rows = [[(p - point).dot(a) for a in across] for p in _points(edges)]
    lo, hi = [min(c) for c in zip(*rows)], [max(c) for c in zip(*rows)]
    middle = point + across[0] * ((lo[0] + hi[0]) / 2.0) + across[1] * ((lo[1] + hi[1]) / 2.0)
    return Opening(middle, normal, across, ((hi[0] - lo[0]) / 2.0, (hi[1] - lo[1]) / 2.0), depth, False)


def _inner_wires(face):
    outer = face.OuterWire
    return [w for w in face.Wires if not w.isSame(outer)]


def _hole_opening(shape, face):
    """The hole that `face` is the inside of: a flat face beside it has a hole whose edge it
    shares. None when there is none, or when it is the hollow of an open box: a flat inside face of
    a hole lies between two faces with that hole (the wall's two sides)."""
    edges = {e.hashCode(): e for e in face.Edges}
    if _plane(face) is not None and sum(
        any(e.hashCode() in edges and e.isSame(edges[e.hashCode()]) for w in _inner_wires(other) for e in w.Edges)
        for other in shape.Faces if not other.isSame(face)
    ) < 2:
        return None
    best = None
    for other in shape.Faces:
        if other.isSame(face):
            continue
        plane = _plane(other)
        if plane is None:
            continue
        for wire in _inner_wires(other):
            if not any(e.hashCode() in edges and e.isSame(edges[e.hashCode()]) for e in wire.Edges):
                continue
            point, normal = plane
            along = [(p - point).dot(normal) for p in _points(face.Edges)]
            found = _flat_opening(point, normal, wire.Edges, (min(along + [0.0]), max(along + [0.0])))
            if best is None or found.area < best.area:  # (a countersink: the narrow end)
                best = found
    return best


def _face_opening(shape, face):
    found = _hole_opening(shape, face)
    if found is not None:
        return found
    plane = _plane(face)
    if plane is None:
        return None
    point, normal = plane
    holes = _inner_wires(face)
    if holes:  # (the field of holes of a grille)
        field = _flat_opening(point, normal, [e for w in holes for e in w.Edges], (0.0, 0.0))
        if len(holes) > 1:
            field.round = False
        field.holes = sum(_wire_area(w) for w in holes)
        field.hole = min(4.0 * _wire_area(w) / w.Length for w in holes)  # (a round hole's width, about a slot's)
        return field
    return _flat_opening(point, normal, face.OuterWire.Edges, (0.0, 0.0))


class _Rays:
    """Where lines straight into a body, square to a face (point, along: outwards, across), go through its surface."""

    def __init__(self, shape, point, along, across):
        np = _np()
        size = max(shape.BoundBox.DiagonalLength, 1e-6)
        points, triangles = shape.tessellate(max(min(size * 0.001, 0.2), 0.01))
        frame = np.array([tuple(across[0]), tuple(across[1]), tuple(along * -1.0)], float)
        points = (np.array([(p.x, p.y, p.z) for p in points], float).reshape(-1, 3) - np.array(tuple(point))) @ frame.T
        a, b, c = (points[np.array(triangles, int).reshape(-1, 3)[:, k]] for k in range(3))
        double = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
        seen = np.abs(double) > 1e-9 * size
        self.a, self.b, self.c, self.double = a[seen], b[seen], c[seen], double[seen]

    def depths(self, u, v):
        """How deep below the face the line at (u, v) meets the surface, from the outside in."""
        np = _np()
        a, b, c = self.a, self.b, self.c
        one = ((b[:, 0] - u) * (c[:, 1] - v) - (c[:, 0] - u) * (b[:, 1] - v)) / self.double
        two = ((c[:, 0] - u) * (a[:, 1] - v) - (a[:, 0] - u) * (c[:, 1] - v)) / self.double
        hit = (one >= 0) & (two >= 0) & (one + two <= 1)
        deep = np.sort(one[hit] * a[hit, 2] + two[hit] * b[hit, 2] + (1 - one[hit] - two[hit]) * c[hit, 2])
        return deep[np.append(True, np.diff(deep) > 1e-4)] if len(deep) else deep  # (an edge of two triangles: once)


def _wall_only(opening, obj, shape, plate=None):
    """A flat face without a hole stands for a grille or fan that is not drawn: air goes through the wall behind the
    face, but not down the side walls behind its edges, nor where another body lies against the wall. The opening is
    made as small as that, and as deep as the wall. plate: the body is a plate of this thickness, whatever holes it has."""
    np = _np()
    point, along, across = opening.middle, opening.along, opening.across
    mine, size = _Rays(shape, point, along, across), max(opening.half)
    box = shape.BoundBox
    beside = []
    for body in simulation.design_bodies(obj.Document):
        if body.Name in (obj.Name, getattr(bodies.body_of(obj), "Name", "")):
            continue
        other = bodies.global_shape(body, copy=False)
        if box.intersect(other.BoundBox):
            beside.append(_Rays(other, point, along, across))

    def thick(u, v):
        """The wall's thickness there, None where it is not the clicked face or another body is right behind."""
        deep = np.array([0.0, plate]) if plate else mine.depths(u, v)
        if not len(deep) or np.abs(deep).min() > 1e-3 * size:
            return None
        behind = deep[deep > 1e-3 * size]
        if not len(behind):
            return None
        at = behind[0] + 1e-3 * size
        return None if any(np.count_nonzero(b.depths(u, v) > at) % 2 for b in beside) else float(behind[0])

    # (never on the middle line: the edges of triangles lie there)
    steps = (np.arange(24) + 0.4871) / 24.0 * 2.0 - 1.0
    if opening.round:
        steps = steps * math.sqrt(0.5)
    us, vs = steps * opening.half[0], steps * opening.half[1]
    found = np.array([[thick(u, v) or np.nan for v in vs] for u in us])
    if np.isnan(found).all():
        return opening
    wall = float(np.nanmin(found))

    def open_(u, v):
        there = thick(u, v)
        return there is not None and there <= 1.5 * wall

    good = np.nan_to_num(found, nan=np.inf) <= 1.5 * wall

    def edge(n, sign):
        """How far the wall goes from the middle, along across[n]."""
        rows = np.flatnonzero(good.any(axis=1 - n))
        k = rows[-1] if sign > 0 else rows[0]
        side = np.flatnonzero(good.take(k, axis=n))
        fixed = (vs, us)[n][side[len(side) // 2]]
        at = lambda t: open_(t, fixed) if n == 0 else open_(fixed, t)  # noqa: E731
        inner, outer = (us, vs)[n][k], sign * opening.half[n] * (1.0 - 1e-6)
        if at(outer):
            return sign * opening.half[n]
        for _ in range(24):
            middle = 0.5 * (inner + outer)
            inner, outer = (middle, outer) if at(middle) else (inner, middle)
        return inner

    ends = [(edge(n, -1), edge(n, 1)) for n in (0, 1)]
    depth = (-float(found[good].max()), 0.0)
    if opening.round:
        radius = min(abs(e) for pair in ends for e in pair)
        return Opening(point, along, across, (radius,) * 2, depth, True)
    middle = point + across[0] * float(sum(ends[0]) / 2.0) + across[1] * float(sum(ends[1]) / 2.0)
    return Opening(middle, along, across, tuple(float(hi - lo) / 2.0 for lo, hi in ends), depth, False)


def drawn_share(picks):
    """How much of the picked faces or bodies is drawn as holes (%), None when they have none."""
    found = openings_at(picks, "Vent", kind="vent")
    if not found or not all(getattr(o, "holes", 0.0) for o in found):
        return None
    return min(100.0, 100.0 * sum(o.holes for o in found) / sum(o.area for o in found))


def _wire_area(wire):
    import Part

    try:
        return Part.Face(wire).Area
    except Exception:
        return 0.0


def _body_opening(shape, turn, vent=False):
    """A fan or grille drawn as a body: its box along the frame, air going along its thinnest. A square fan blows
    through the circle in it; a grille or filter is as it is drawn."""
    rows = [App.Vector(*turn[k]) for k in range(3)]
    box = _box_in(shape, turn)
    size = [box[1][k] - box[0][k] for k in range(3)]
    n = size.index(min(size))
    a, b = [k for k in range(3) if k != n]
    middle = App.Vector(0, 0, 0)
    for k in range(3):
        middle += rows[k] * ((box[0][k] + box[1][k]) / 2.0)
    square = abs(size[a] - size[b]) <= 0.02 * max(size[a], size[b])
    if square and vent:  # (round when nothing of it is near the corners)
        corner = 0.45 * (size[a] + size[b]) / 2.0
        square = not any(
            abs((p - middle).dot(rows[a])) > corner and abs((p - middle).dot(rows[b])) > corner
            for p in shape.tessellate(max(0.002 * size[a], 0.01))[0]
        )
    return Opening(middle, rows[n], (rows[a], rows[b]), (size[a] / 2.0, size[b] / 2.0),
                   (-size[n] / 2.0, size[n] / 2.0), square)


def _measure_holes(opening, shape):
    """What is open of a grille drawn as a body, seen along its thinnest side: opening.holes (mm²) and opening.hole (how
    wide they are: four times their area over the length of their rims), as _face_opening has them of a face. Nothing for a
    plain plate, nor for one nobody can see through (slanted slats)."""
    np = _np()
    turn = [tuple(v) for v in opening.across] + [tuple(opening.along)]
    middle = np.asarray(turn, float) @ np.array(tuple(opening.middle))
    count = 400  # (a hole of 1 % of the width still has four lines through it)
    at = [middle[n] + opening.half[n] * ((np.arange(count) + 0.5) / count * 2.0 - 1.0) for n in (0, 1)] + [middle[2:]]
    solid = np.zeros(count * count, bool)
    solid[_through(_mesh_of(shape, turn, max(opening.half)), at, 2)[0]] = True
    open_ = ~solid.reshape(count, count)
    if opening.round:
        u, v = np.meshgrid(*[(a - middle[n]) / opening.half[n] for n, a in enumerate(at[:2])], indexing="ij")
        open_ &= u**2 + v**2 < 0.98  # (what is outside the circle is no hole)
    cell = [2.0 * opening.half[n] / count for n in (0, 1)]
    area = float(open_.sum()) * cell[0] * cell[1]
    if area < 1e-3 * opening.area:
        return
    framed = np.pad(open_, 1)
    rims = (framed[1:] != framed[:-1]).sum() * cell[1] + (framed[:, 1:] != framed[:, :-1]).sum() * cell[0]
    opening.holes, opening.hole = area, 4.0 * area / float(rims)


def _over_a_hole(one, obj, shape):
    """A filter, a grille or a lid that lies over the edge of its hole: only what is over the hole lets air through, the rim
    stays (cut away, air would slip in under it). None when it does not lie on anything."""
    depth = one.depth[1] - one.depth[0]
    best = None
    for side in (1.0, -1.0):
        along = one.along * side
        flat = Opening(one.middle + along * (depth / 2.0), along, one.across, one.half, (0.0, 0.0), one.round)
        small = _wall_only(flat, obj, shape, depth)
        if small.area < 0.98 * (best or one).area:
            best = small
    return best


LOST = "%s lost what it was on: edit it and pick again."
FOUND_AGAIN = "The design changed: what %s %s on was found again by its shape. Look whether it is the right place."


def picks_of(item):
    """[(object, element name)] an item is on as the design is now: a face that got another number in an edit is found again
    by its shape (simulation.resolve_picks)."""
    resolved = simulation.resolve_picks(item)
    if not resolved or any(not names for _obj, names, _moved in resolved):
        raise SimulationError(LOST % item.Label)
    return [(obj, name) for obj, names, _moved in resolved for name in names]


def _found_again(labels):
    return FOUND_AGAIN % (", ".join(labels), "is" if len(labels) == 1 else "are")


def openings_of(item, turn=None):
    """[Opening] of a Fan or Vent item, one for each hole, face or body it is on (two faces of
    one hole are one opening)."""
    return openings_at(picks_of(item), item.Label, turn, simulation.item_data(item)["kind"])


def openings_at(picks, label="Fan", turn=None, kind="fan"):
    found = []
    for obj, sub in picks:
        shape = bodies.global_shape(obj, copy=False)
        if not sub:
            one = _body_opening(shape, turn or IDENTITY, kind == "vent")
            small = _over_a_hole(one, obj, shape) if kind == "vent" else None
            if small is not None:  # (a wall with a grille, like a flat face)
                one = small
            else:
                one.body = bodies.body_of(obj) or obj
            one.whole = bodies.body_of(obj) or obj
            if kind == "vent":
                _measure_holes(one, shape)
        else:
            face = shape.getElement(sub.split(".")[-1])
            one = _face_opening(shape, face)
            if one is not None and one.depth == (0.0, 0.0):
                wall = _wall_only(one, obj, shape)
                if hasattr(one, "holes"):  # (a grille's field stays as it is drawn, and is as deep as its wall)
                    one.depth = wall.depth
                else:
                    one = wall
        if one is None:
            raise SimulationError(NOT_AN_OPENING % label)
        for other in found:
            if (other.middle - one.middle).Length < 1e-3 and abs(other.area - one.area) < 1e-3 * one.area:
                break
        else:
            found.append(one)
    return found


# -- the frame ---------------------------------------------------------------------------------------
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def frame_of(shapes):
    """The rotation (three rows: the frame's axes in design coordinates) whose axes most flat
    faces look along; the design's own axes when they are as good."""
    kinds = []  # [direction, area]
    for shape in shapes:
        for face in shape.Faces:
            plane = _plane(face)
            if plane is None:
                continue
            normal, area = plane[1], face.Area
            for row in kinds:
                if abs(row[0].dot(normal)) > 0.99999:
                    row[1] += area
                    break
            else:
                kinds.append([normal, area])
    total = sum(area for _n, area in kinds)
    straight = sum(area for n, area in kinds if max(abs(n.x), abs(n.y), abs(n.z)) > 0.99999)
    if not kinds or straight >= 0.98 * total:
        return IDENTITY
    kinds.sort(key=lambda row: -row[1])
    first = kinds[0][0]
    beside = [n for n, _a in kinds[1:] if abs(n.dot(first)) < 1e-3]
    second = beside[0] if beside else _across(first)[0]
    second = second - first * second.dot(first)
    second.normalize()
    axes = [first, second, first.cross(second)]
    # (each frame axis named after the design axis it is nearest to)
    rows, left = [], list(axes)
    for want in (App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)):
        one = max(left, key=lambda a: abs(a.dot(want)))
        left = [a for a in left if a is not one]
        rows.append(one if one.dot(want) >= 0 else one * -1.0)
    if rows[0].cross(rows[1]).dot(rows[2]) < 0:
        rows[2] = rows[2] * -1.0
    found = tuple(tuple(r) for r in rows)
    turned = sum(a for n, a in kinds if max(abs(n.dot(r)) for r in rows) > 0.99999)
    return found if turned > straight else IDENTITY


def _turned(turn, vector):
    return [sum(row[k] * vector[k] for k in range(3)) for row in turn]


def _box_in(shape, turn):
    """(lowest, highest) corner of a shape in the frame, exact to its outline."""
    if turn is not IDENTITY and turn != IDENTITY:
        shape = shape.copy()
        shape.transformShape(_matrix(turn), True)
    try:
        box = shape.optimalBoundingBox(False)
    except Exception:
        box = shape.BoundBox
    return (box.XMin, box.YMin, box.ZMin), (box.XMax, box.YMax, box.ZMax)


def sizes_of(shape):
    """A body's sizes along its own sides (a board's thickness is the smallest)."""
    lo, hi = _box_in(shape, frame_of([shape]))
    return [b - a for a, b in zip(lo, hi)]


def _matrix(turn):
    m = App.Matrix()
    for i in range(3):
        for j in range(3):
            setattr(m, "A%d%d" % (i + 1, j + 1), turn[i][j])
    return m


# -- the case ----------------------------------------------------------------------------------------
class Part:
    """One body in the case. index: its place in Case.solids."""

    def __init__(self, body, key, shape):
        self.body, self.key, self.shape = body, key, shape
        self.power = 0.0
        self.limit = None
        self.emissivity = None
        self.material, self.conductivity = "", None
        self.board = None  # the options of its Circuit Board
        self.index = None


class Plan:
    """A study as the solver takes it: case, parts, turn (the frame), the Fan and Vent items'
    openings by their names in the case, notes."""

    def __init__(self):
        self.case, self.parts, self.turn = None, [], IDENTITY
        self.openings, self.notes, self.box = {}, [], None
        self.cells = 0
        self.leads_out = set()  # the vents inside the space where +axis leads out of the case
        self.airy = {}  # body name -> the Fan or Vent it was picked for as a whole: no place for heat
        self.stand_in = {}  # body name -> the Fan or Vent it stands for: no part of the calculation, or cut open
        self.assumed = []  # what is taken for a Vent nobody described, as sentences
        self.unsized_doubt = 0.0  # by which part of their rise parts may be warmer because of `unsized`
        self.unsized = []  # grilles whose hole size nobody gave, where only warm air's lift moves the air

    def to_frame(self, points):
        np = _np()
        return np.asarray(points, float) @ np.asarray(self.turn, float).T


def _items(study):
    out = []
    for item in simulation.items(study, "load", simulation.active_case(study)):
        if not item.Suppressed:
            data = simulation.item_data(item)
            if data["kind"] in core.KINDS:
                out.append((item, data["kind"], simulation.current_options(item)))
    return out


def _parts(study):
    """The study's bodies with what its items say of them."""
    from . import simulation_core

    found = simulation.study_bodies(study)
    keys = simulation._body_keys(found)
    parts = {}
    for body in found:
        part = Part(body, keys.get(body.Name, body.Label), bodies.global_shape(body, copy=False))
        name, props, _source = simulation.study_material(study, body)
        part.material = name
        value = props.get("conductivity")
        part.conductivity = float(value) if simulation_core._number_ok(value) and value > 0 else None
        parts[body.Name] = part
    outside = []
    for item, kind, opts in _items(study):
        if kind in ("fan", "vent"):
            continue
        for obj, _sub in picks_of(item):
            body = bodies.body_of(obj) or obj
            part = parts.get(body.Name)
            if part is None:
                outside.append((item.Label, body.Label))
                continue
            if kind == "part_heat":
                part.power += float(opts["power"])
            if kind == "temperature_limit" or (kind == "part_heat" and opts["limited"]):
                limit = float(opts["limit"])
                part.limit = limit if part.limit is None else min(part.limit, limit)
            if kind == "circuit_board":
                part.board = opts
            if kind == "surface_finish":
                part.emissivity = float(opts["emissivity"])
    return list(parts.values()), outside


def _mesh_of(shape, turn, size):
    np = _np()
    points, triangles = shape.tessellate(max(min(size * 0.001, 0.2), 0.01))
    points = np.array([(p.x, p.y, p.z) for p in points], float).reshape(-1, 3) @ np.asarray(turn, float).T
    return points, np.array(triangles, int).reshape(-1, 3)


def _axis_of(vector, limit=0.9999):
    """(axis number, sign) of a frame vector that runs along x, y or z, else None."""
    n = max(range(3), key=lambda k: abs(vector[k]))
    size = math.sqrt(sum(c * c for c in vector))
    return (n, 1 if vector[n] > 0 else -1) if size and abs(vector[n]) >= limit * size else None


TURNED_AWAY = (
    "%s does not look along one of the case's sides, and air can only be blown or let through straight there: turn the "
    "hole or the fan, or leave it a plain hole."
)


HEAT_IN_AN_OPENING = (
    "%s is on %s, which stands for %s: air goes through there, and its heat would be lost. Put the heat on another body."
)
NEARLY_SHUT = 5.0  # %: a Vent on a wall with a few small holes


def _hole_doubt(ag, free):
    """How much warmer (0 .. 1 of the rise) fine holes nobody measured may make it."""
    return core.hole_doubt(ag.grille_loss(free), float(ag.grille_loss(free, 1.0, 1e-9)))


def _very_shut(ag, free):
    """The solver takes every grille as 1 % open or more (grille_loss): the loss of one with less."""
    return {"loss": float(ag.grille_loss(0.01)) * (0.01 / free) ** 2} if free < 0.01 else {}


def plan(study, meshes=True):
    """The Plan of a study. Raises SimulationError with a sentence for what cannot be solved."""
    ag = _grid()
    out = Plan()
    out.parts, _outside = _parts(study)
    if not out.parts:
        raise SimulationError("The study has no solid body: draw the parts first.")
    air = settings(study)
    turn = out.turn = frame_of([p.shape for p in out.parts])
    boxes = [_box_in(p.shape, turn) for p in out.parts]
    lo = [min(b[0][k] for b in boxes) for k in range(3)]
    hi = [max(b[1][k] for b in boxes) for k in range(3)]
    out.box = (lo, hi)
    size = max(b - a for a, b in zip(lo, hi))
    grilles = set()
    fans, vents = [], []
    for item, kind, opts in _items(study):
        if kind not in ("fan", "vent"):
            continue
        found = openings_of(item, turn)
        for n, opening in enumerate(found):
            name = item.Label if len(found) == 1 else "%s (%d)" % (item.Label, n + 1)
            _holds_nothing(opening, out.parts, boxes, name)
            box_lo, box_hi, axis, way = _opening_box(opening, turn, (lo, hi), name)
            out.openings[name] = (item, opening)
            if opening.whole is not None:
                out.airy[opening.whole.Name] = item.Label
            if kind == "vent":
                if way < 0:
                    out.leads_out.add(name)
                if opening.body is not None:
                    grilles.add(opening.body.Name)
                    out.stand_in[opening.body.Name] = item.Label
                drawn = min(100.0, 100.0 * getattr(opening, "holes", 0.0) / opening.area)
                free = opts["free"] or drawn or core.FREE_UNDRAWN
                if opts["free"] is None and drawn < NEARLY_SHUT:
                    out.assumed.append(core.nearly_shut_words(name, drawn) if drawn else core.undrawn_words(name))
                hole = opts["hole"] or getattr(opening, "hole", 0.0)  # (given, or as wide as they are drawn)
                if core.asks_hole(dict(opts, free=free, hole=hole)):
                    out.unsized.append(name)
                    out.unsized_doubt = max(out.unsized_doubt, _hole_doubt(ag, free / 100.0))
                vents.append(ag.Vent(name, box_lo, box_hi, axis=axis, free=free / 100.0, hole=hole or None,
                                     resistance=float(opts["filter"]), round=opening.round, **_very_shut(ag, free / 100.0)))
                continue
            if opening.body is not None:
                out.stand_in[opening.body.Name] = item.Label
            given = {"flow": opts["flow"] * core.FLOW_SI}
            if opts["given"] == "curve":
                given = {"curve": [(0.0, opts["stall"]), (opts["free_flow"] * core.FLOW_SI, 0.0)]}
            fans.append(ag.Fan(name, box_lo, box_hi, way=-way if opts["flip"] else way, axis=axis,
                               round=opening.round, **given))
    if fans or not air["natural"]:
        out.unsized, out.unsized_doubt = [], 0.0  # (a fan's air is fast enough for the handbook's number)
    for item, kind, _opts in _items(study):  # (its heat would be nowhere in the calculation)
        for obj, _sub in picks_of(item) if kind == "part_heat" else ():
            body = bodies.body_of(obj) or obj
            if body.Name in out.airy:
                raise SimulationError(HEAT_IN_AN_OPENING % (item.Label, body.Label, out.airy[body.Name]))
    order = sorted(range(len(out.parts)), key=lambda k: -out.parts[k].shape.Volume)  # (small ones win)
    solids = []
    for k in order:
        part = out.parts[k]
        if part.body.Name in grilles:
            continue
        part.index = len(solids)
        (a, b) = boxes[k]
        conductivity = part.conductivity
        if part.board is not None:
            thick = min(range(3), key=lambda n: b[n] - a[n])
            along, through = core.board_conductivity(part.board, b[thick] - a[thick])
            conductivity = tuple(through if n == thick else along for n in range(3))
            part.conductivity = along
        if conductivity is None:
            raise SimulationError(core.material_problems(part.material, {})[0])
        if part.emissivity is None:
            part.emissivity = 0.9 if part.board else core.emissivity_of(part.material, part.conductivity)
        solids.append(ag.Solid(part.key, mesh=_mesh_of(part.shape, turn, size) if meshes else None,
                               boxes=() if meshes else [(a, b)], conductivity=conductivity,
                               power=part.power, emissivity=part.emissivity))
    down = _turned(turn, air["down"])
    pull = [c * ag.GRAVITY if air["natural"] else 0.0 for c in down]
    space_lo, space_hi = ag.open_air(lo, hi, [c * ag.GRAVITY for c in down])
    space_lo, space_hi = list(space_lo), list(space_hi)
    sides = {key: ag.Side("open") for key in ag.SIDES}
    if air["stands"] == "table":
        stands = _axis_of(down)
        if stands is None:
            out.notes.append("The case stands slanted to its own sides, so it is taken as free in the air, not on a table.")
        else:
            n, sign = stands
            (space_hi if sign > 0 else space_lo)[n] = (hi if sign > 0 else lo)[n]
            sides["xyz"[n] + ("+" if sign > 0 else "-")] = ag.Side("wall")
    out.cells = core.cells_of(air["grid"])
    out.case = ag.Case(tuple(space_lo), tuple(space_hi), solids, fans, vents, sides, ambient=air["room"],
                       gravity=tuple(pull), pressure=core.air_pressure(air["altitude"]))
    out.radiation = air["radiation"]
    return out


def _holds_nothing(opening, parts, boxes, name):
    """A fan or grille drawn as a body has no other body inside: the case itself was clicked."""
    if opening.body is None:
        return
    mine = [b for p, b in zip(parts, boxes) if p.body.Name == opening.body.Name]
    for part, (a, b) in zip(parts, boxes):
        if mine and part.body.Name != opening.body.Name and all(
            mine[0][0][k] < a[k] and b[k] < mine[0][1][k] for k in range(3)
        ):
            raise SimulationError(
                "%s is on the whole body %s, which has %s inside: edit it, switch Body Selection off and click the hole "
                "itself." % (name, opening.body.Label, part.key)
            )


def _opening_box(opening, turn, box, name):
    """(lo, hi, axis, way) of an Opening in the frame; way: +1 when it leads into the case along
    +axis (a fan's way until it is flipped)."""
    along = _axis_of(_turned(turn, opening.along))
    if along is None:
        raise SimulationError(TURNED_AWAY % name)
    axis = along[0]
    if not opening.round and any(_axis_of(_turned(turn, a)) is None for a in opening.across):
        raise SimulationError(TURNED_AWAY % name)
    if opening.round:
        middle, half = _turned(turn, opening.middle), opening.half[0]
        depth = sorted(middle[axis] + d * along[1] for d in opening.depth)
        lo, hi = [c - half for c in middle], [c + half for c in middle]
        lo[axis], hi[axis] = depth
    else:
        corners = [_turned(turn, c) for c in opening.corners()]
        lo, hi = [min(c) for c in zip(*corners)], [max(c) for c in zip(*corners)]
    way = _inwards(lo[axis], hi[axis], box, axis)
    lo[axis] -= HAIR
    hi[axis] += HAIR
    return tuple(lo), tuple(hi), axis, way


def _inwards(low, high, box, axis):
    """+1 when an opening from low to high on `axis` leads into the case along +axis, else -1; in the very middle +1."""
    return 1 if 0.5 * (low + high) <= 0.5 * (box[0][axis] + box[1][axis]) + 1e-6 else -1


def fan_way(study, opening, flip=False):
    """The direction (design coordinates) a fan on this opening blows in: the solver's (_opening_box)."""
    shapes = [bodies.global_shape(b, copy=False) for b in simulation.study_bodies(study)]
    turn = frame_of(shapes)
    boxes = [_box_in(shape, turn) for shape in shapes]
    box = [min(b[0][k] for b in boxes) for k in range(3)], [max(b[1][k] for b in boxes) for k in range(3)]
    middle = _turned(turn, opening.middle + opening.along * (sum(opening.depth) / 2.0))
    axis, sign = _axis_of(_turned(turn, opening.along), 0.0)
    return opening.along * float(sign * _inwards(middle[axis], middle[axis], box, axis) * (-1 if flip else 1))


# -- the pre-check -----------------------------------------------------------------------------------
def precheck(study, case="active"):
    """[(level, sentence)] of a study of this type (simulation.precheck asks)."""
    out = []
    found = simulation.study_bodies(study)
    if not found:
        return [("error", "The study has no solid body: draw the parts first.")]
    if len(simulation.load_cases(study)) > 1:
        out.append(("error", "An Electronics Cooling study solves one setup: delete the other load cases and use Clone Study "
                    "for another setup."))
    for item in simulation.lost_items(study):
        out.append(("error", LOST % item.Label))
    if out:
        return out
    moved = [item.Label for item, _kind, _opts in _items(study) if any(m for _o, _n, m in simulation.resolve_picks(item))]
    if moved:
        out.append(("warning", _found_again(moved)))
    parts, outside = _parts(study)
    for label, body in outside:
        out.append(("error", "%s is on %s, which is not in the study: tick it In Study (Study Materials), or change %s."
                    % (label, body, label)))
    for part in parts:
        if part.conductivity is None and part.board is None:
            out += [("error", text) for text in core.material_problems(part.material, {})]
    if not any(part.power > 0 for part in parts):
        out.append(("error", "Nothing makes heat: COOLING > Cooling, Heat Source, and click the chips."))
    if any(level == "error" for level, _t in out):
        return list(dict.fromkeys(out))
    try:
        made = plan(study)
        out += [("warning", note) for note in made.notes + made.assumed + [core.hole_words(name) for name in made.unsized]]
        out += [("warning", "%s stands for %s and gets no temperature of its own: it cannot be held against its limit."
                 % (part.key, made.stand_in[part.body.Name])) for part in made.parts
                if part.limit is not None and part.body.Name in made.stand_in]
        out += _air_checks(made, settings(study))
    except (SimulationError, _grid().BadCase) as exc:
        out.append(("error", core.grid_words(str(exc), settings(study)["grid"])))
    hot = [p.key for p in parts if p.power > 0 and p.limit is None]
    if hot and len(hot) == len([p for p in parts if p.power > 0]):
        out.append(("warning", "No heat source has a highest temperature: the results cannot say whether %s stays cool enough."
                    % (hot[0] if len(hot) == 1 else "the parts")))
    return list(dict.fromkeys(out))


def _air_checks(made, air):
    """What the grid says before anything is solved: walls it cannot hold, closed off places, openings that lead
    nowhere, gaps too narrow for it."""
    ag, np = _grid(), _np()
    case, out = made.case, []
    for n, one in enumerate(case.fans):  # (the solver refuses it too, but only after Solve)
        for other in case.fans[n + 1:]:
            if ag.same_hole(one, other):
                raise ag.BadCase(ag.one_hole(one.name, other.name))
    grid = ag.make_grid(case, ag.Options(cells=made.cells))
    label, openings, notes = ag.rasterize(case, grid)
    lost = _lost(case, grid, openings, label, air["grid"] == "fine")
    out += [row[:2] for row in lost]
    said = [n for n in list(grid.notes) + list(notes) if not core.said_by_lost(n, [row[:2] for row in lost])]
    shut = [[case.side(ag.SIDES[2 * n + end]).kind == "wall" for end in (0, 1)] for n in range(3)]
    said += ["A gap of %.2g mm has only %d cells across it" % (wide, cells) for cells, wide, _n in ag.narrow_gaps(grid, label, shut)[:1]]
    warned = [core.grid_words(n, air["grid"]) for n in said]
    warned = [n for n in dict.fromkeys(warned) if n]
    if _coarse_outside(case, grid):
        warned.append(core.COARSE_OUTSIDE)
    out += [("error" if "closed off" in n else "warning", n) for n in warned]
    if not case.fans and not air["natural"]:
        out.append(("warning", "The air stands still: there is no fan, and warm air does not rise (Airflow Settings). Heat "
                    "only creeps through it."))
    blocked = [o for o in openings if o.fan]
    region = regions(label < 0, blocked)
    outer = {int(r) for r in np.unique(_rim(region, case)) if r >= 0}
    # which places a fan joins, and whether each has another way out
    for o in blocked:
        before, after = _beside(region, o)
        for one, other, does in ((before, after, "draws from"), (after, before, "blows into")):
            if one >= 0 and one not in outer and one != other and not any(
                one in _beside(region, p) for p in blocked if p is not o
            ):
                out.append(("error", "%s %s a closed space: air must also be able to %s it. Add a hole or a Vent."
                            % (o.what.name, does, "leave" if does == "blows into" else "enter")))
    shut = []
    for part in made.parts:
        if part.power <= 0 or part.index is None:
            continue
        near = _touched_air(region, label == part.index)
        if near and not near & outer and not any(near & set(_beside(region, o)) for o in blocked):
            shut.append(part.key)
        elif not near:
            shut.append(part.key)
    if shut:
        out.append(("warning", "%s %s shut in: no air gets out of the case there, so the heat only leaves through its walls."
                    % (", ".join(shut[:4]) + (" and others" if len(shut) > 4 else ""), "is" if len(shut) == 1 else "are")))
    return out


def _through(mesh, centers, axis):
    """(column, goes in at, comes out at) of the lines along `axis` through the cells' middles that meet a closed mesh:
    what the grid is asked to hold. A column is numbered over the two other directions, in their order."""
    np = _np()
    n1, n2 = [n for n in range(3) if n != axis]
    corners = np.asarray(mesh[0], float)[np.asarray(mesh[1], int).reshape(-1, 3)]
    u, v = (centers[n] + 1.3e-5 * (np.gradient(centers[n]) if len(centers[n]) > 1 else 1.0) for n in (n1, n2))
    first = [np.searchsorted(c, corners[:, :, n].min(axis=1)) for c, n in ((u, n1), (v, n2))]
    count = [np.searchsorted(c, corners[:, :, n].max(axis=1)) - f for (c, n), f in zip(((u, n1), (v, n2)), first)]
    many = count[0] * count[1]
    which = np.repeat(np.arange(len(many)), many)
    nth = np.arange(len(which)) - np.repeat(np.cumsum(many) - many, many)
    i, j = first[0][which] + nth // count[1][which], first[1][which] + nth % count[1][which]
    a, b, c = (corners[which, k] for k in range(3))
    x, y = u[i], v[j]
    double = (b[:, n1] - a[:, n1]) * (c[:, n2] - a[:, n2]) - (c[:, n1] - a[:, n1]) * (b[:, n2] - a[:, n2])
    with np.errstate(divide="ignore", invalid="ignore"):
        one = ((b[:, n1] - x) * (c[:, n2] - y) - (c[:, n1] - x) * (b[:, n2] - y)) / double
        two = ((c[:, n1] - x) * (a[:, n2] - y) - (a[:, n1] - x) * (c[:, n2] - y)) / double
        hit = (np.abs(double) > 1e-12) & (one >= 0) & (two >= 0) & (one + two <= 1)
    deep = one[hit] * a[hit, axis] + two[hit] * b[hit, axis] + (1 - one[hit] - two[hit]) * c[hit, axis]
    column = i[hit] * len(v) + j[hit]
    order = np.lexsort((deep, column))
    column, deep = column[order], deep[order]
    _u, start, size = np.unique(column, return_index=True, return_counts=True)
    into = np.concatenate([np.arange(s, s + n, 2) for s, n in zip(start, size) if n % 2 == 0] or [np.zeros(0, int)])
    return column[into], deep[into], deep[into + 1]


def _as_thick_beside(column, thick, shape):
    """Which pieces of a body are a wall there: about as thick one column on, in both directions. (The rim of a round
    body gets thinner that way: a grid of boxes loses it, and nothing is missing.)"""
    np = _np()
    count = shape[0] * shape[1]
    least, most = np.full(count, np.inf), np.zeros(count)
    np.minimum.at(least, column, thick)
    np.maximum.at(most, column, thick)
    i, j = np.divmod(column, shape[1])
    ways = []
    for di, dj in ((1, 0), (0, 1)):
        alike = np.zeros(len(column), bool)
        for sign in (1, -1):
            k, m = i + sign * di, j + sign * dj
            there = (k >= 0) & (k < shape[0]) & (m >= 0) & (m < shape[1])
            beside = np.where(there, k * shape[1] + m, column)
            for size in (least, most):
                alike |= there & (np.abs(np.where(np.isfinite(size[beside]), size[beside], 0.0) - thick) < 0.2 * thick)
        ways.append(alike)
    return ways[0] & ways[1]


GAP_DRAWN = 0.05  # mm: parts closer than this are taken as touching (round parts are drawn with flat sides)


FALSE_TOUCH = 0.05  # two parts touch on the grid by this much more than they are drawn to: said, and not judged
AIR_CARRIES = 0.026  # W/(m K), still air
STILL_AIR, SHINE = 5.0, 6.0  # W/(m2 K) that a warm face gives to still air, and shines off when it is black: only for how much of
# what is lost reaches a part that stands apart (_joined)
OPEN_AIR = 10.0  # mm: two parts with less air between them are joined by it
LAYER_FINE = 0.25  # mm: a sleeve of 0.3 mm is there on the Fine grid, one of 0.15 mm on none


def _coarse_outside(case, grid):
    """True when fewer than two cells lie in the warm air that creeps up the outside of the case. A block held warm then gave
    the air 5 % less (cells of 9 mm) to 12 % more (5 mm) than with cells of 1 mm at its walls."""
    ag, np = _grid(), _np()
    pull = np.abs(np.asarray(case.gravity, float))
    if not pull.max() > 0 or any(s.mesh is None or not len(s.mesh[0]) for s in case.solids):
        return False
    corners = np.concatenate([np.asarray(s.mesh[0], float) for s in case.solids])
    low, high, down = corners.min(axis=0), corners.max(axis=0), int(pull.argmax())
    room = ag.air_at(case.ambient)
    layer = core.warm_layer(high[down] - low[down], room.viscosity / room.density, room.conductivity / room.density / room.heat,
                            case.ambient)
    for n in range(3):
        middles = grid.centers()[n]
        for end, near in ((0, (middles < low[n]) & (middles > low[n] - layer)), (1, (middles > high[n]) & (middles < high[n] + layer))):
            if n != down and case.side(ag.SIDES[2 * n + end]).kind == "open" and near.sum() < 2:
                return True
    return False


def _pieces(case, grid):
    """Per axis: (column, low, high, body before, body after) of all that lies between the bodies as they are drawn, along the
    lines through the cells' middles: air, or nothing at all (high - low about 0) where they touch; and, per body, what _through
    says of it. A column is numbered over the two other directions."""
    np, middles = _np(), grid.centers()
    out = []
    for axis in range(3):
        found = [_through(s.mesh, middles, axis) for s in case.solids]
        whose = np.repeat(np.arange(len(found)), [len(row[0]) for row in found])
        column, into, end = (np.concatenate(part) for part in zip(*found))
        order = np.lexsort((into, column))
        column, into, end, whose = column[order], into[order], end[order], whose[order]
        far = 4.0 * (grid.edges[axis][-1] - grid.edges[axis][0])
        until = np.maximum.accumulate(end + column * far)  # (a body inside another ends nothing)
        last = np.maximum.accumulate(np.where(end + column * far >= until, np.arange(len(end)), 0))
        same = column[1:] == column[:-1]
        out.append((column[1:][same], (until - column * far)[:-1][same], into[1:][same], whose[last][:-1][same], whose[1:][same], found))
    return out


def _lost(case, grid, openings, label, finest=False, ways=None):
    """[(level, sentence, names of the bodies)] of what is drawn but not there on the grid, whatever the grid's maker says of it: walls the air
    would blow through, closed cases that are open, gaps across which parts would touch, thin layers between parts.
    ways: a dict that gets what _joined asks for: {"touch": {(body, body): mm2 that touch as drawn}, "gap", "layer": {(body, body):
    W/K that really get through where the grid has them touch}, "false": {(body, body): mm2 of that}, "thin": {(body, body): [mm2 / mm, mm2]} of
    the thin air between that the grid does have, "far": {(body, body): [W/K]} through wider air, "open": m2 of each body beside no thin air}."""
    ag, np = _grid(), _np()
    drawn = ag.rasterize(case, grid, openings=False)[0]  # (before the vents and fans are cut)
    middles = grid.centers()
    wide = [np.diff(e) for e in grid.edges]
    count = len(case.solids)
    layers = {}  # body -> (mm2 of it that lie between two others and have no cell of their own: they touch there; mm)
    walls, gaps = {}, {}  # body -> [area lost, share of its walls]; (body, body) -> [area lost, mm]
    leaks = {}  # body -> the area the air could get through
    ways = {} if ways is None else ways
    ways.update({key: {} for key in ("touch", "gap", "layer", "false", "thin", "far")}, open=np.zeros(count))
    stops = []
    if not case.solids or any(s.mesh is None or not len(s.mesh[1]) for s in case.solids):
        return []
    corners = np.concatenate([np.asarray(s.mesh[0], float) for s in case.solids])
    size = np.maximum(np.ptp(corners, axis=0), 1e-6)  # of all the parts together
    shine = np.array([max(1e-3, float(s.emissivity)) for s in case.solids])

    def add(table, one, other, *values):
        """Adds each value up per pair of bodies."""
        key = np.minimum(one, other) * count + np.maximum(one, other)
        for pair in np.unique(key).tolist():
            row = table.setdefault(divmod(pair, count), [0.0] * len(values))
            for k, value in enumerate(values):
                row[k] += float(value[key == pair].sum())

    for axis, (column, low, high, before, after, found) in enumerate(_pieces(case, grid)):
        n1, n2 = [n for n in range(3) if n != axis]
        area = np.outer(wide[n1], wide[n2]).ravel()
        cells = np.moveaxis(drawn, axis, 0).reshape(len(middles[axis]), -1)
        some_air = np.concatenate([np.zeros((1, cells.shape[1]), int), np.cumsum(cells < 0, axis=0)])
        changes = np.concatenate([np.zeros((1, cells.shape[1]), int), np.cumsum(cells[1:] != cells[:-1], axis=0)])
        stop = np.zeros((len(middles[axis]) + 1, cells.shape[1]), bool)
        for n, (line, into, out) in enumerate(found):
            all_of_it = area[line].sum()
            ways["open"][n] += 2.0 * all_of_it * 1e-6
            at = np.searchsorted(middles[axis], into)
            none = (at == np.searchsorted(middles[axis], out)) & (at > 0) & (at < len(middles[axis])) & (out - into > 1e-6)
            flat = _as_thick_beside(line, out - into, (len(middles[n1]), len(middles[n2])))[none]
            thick = (out - into)[none]
            at, line = at[none], line[none]
            one, other = cells[at - 1, line], cells[at, line]
            gone = (one >= 0) & (other >= 0) & (one != other) & (one != n) & (other != n)
            if gone.any():
                row = layers.setdefault(n, [0.0, 0.0, set()])
                row[0], row[1] = row[0] + area[line[gone]].sum(), max(row[1], float(np.median(thick[gone])))
                row[2] |= {tuple(sorted(p)) for p in zip(one[gone].tolist(), other[gone].tolist())}
                through = float(np.min(case.solids[n].conductivity)) * area[line] / thick * 1e-3
                add(ways["layer"], one[gone], other[gone], through[gone])
                add(ways["false"], one[gone], other[gone], area[line[gone]])
            free = (cells[at - 1, line] < 0) & (cells[at, line] < 0)
            stop[at[free], line[free]] = True
            if free.any():
                leaks[n] = leaks.get(n, 0.0) + area[line[free]].sum()
            free &= flat
            if free.any():
                row = walls.setdefault(n, [0.0, 0.0, 0.0])
                gone = area[line[free]].sum()
                row[0], row[1] = max(row[0], gone), max(row[1], gone / all_of_it)
                row[2] = max(row[2], gone / (size[n1] * size[n2]))
        stops.append(stop.reshape((len(middles[axis]) + 1,) + tuple(len(middles[n]) for n in (n1, n2))))
        gap, here, two = high - low, area[column], before != after
        touch = two & (gap <= GAP_DRAWN)
        add(ways["touch"], before[touch], after[touch], here[touch])
        first, last = np.searchsorted(middles[axis], low), np.searchsorted(middles[axis], high)
        inside = (gap > GAP_DRAWN) & (first > 0) & (last < len(middles[axis]))
        first, last, column, gap, here, two, before, after = (v[inside] for v in (first, last, column, gap, here, two, before, after))
        none = some_air[last, column] == some_air[first, column]  # (every cell there is filled, or there is none)
        one, other = cells[first - 1, column], cells[last, column]
        none &= (one >= 0) & (other >= 0) & (changes[last, column] - changes[first - 1, column] <= 1)  # (no third part between)
        none &= (one != other) | ~two  # (a pin the grid does not have at all: no bridge)
        if none.any():
            add(gaps, one[none], other[none], here[none], (here * gap)[none])
            add(ways["false"], one[none], other[none], here[none])
            add(ways["gap"], one[none], other[none], (AIR_CARRIES * here / gap)[none] * 1e-3)
        near = two & ~none & (gap <= OPEN_AIR)
        if near.any():
            add(ways["thin"], before[near], after[near], (here / gap)[near], here[near])
        far = two & ~none & ~near
        if far.any():
            faces = SHINE / (1.0 / shine[before] + 1.0 / shine[after] - 1.0)
            add(ways["far"], before[far], after[far], (here * (AIR_CARRIES / gap * 1e3 + faces))[far] * 1e-6)
        shut = two & (gap <= OPEN_AIR)
        for body in (before, after):
            np.subtract.at(ways["open"], body[shut], here[shut] * 1e-6)
        ways["open"] = ways["open"].clip(0.0)
    # places that are cut off from the room as drawn, and open on the grid
    opened = False
    if any(stop.any() for stop in stops):
        there = regions(label < 0, openings)
        outer = np.unique(_rim(there, case))
        real = regions(label < 0, openings, stops)
        room = np.unique(_rim(real, case))
        inside = np.isin(there, outer[outer >= 0]) & (real >= 0) & ~np.isin(real, room[room >= 0])
        opened = int(np.bincount(real[inside]).max()) >= 8 if inside.any() else False
    name = [s.name for s in case.solids]
    much = [n for n, row in walls.items() if row[1] > 0.25 and row[2] > 0.05]
    if opened and not much:
        much = [max(leaks, key=leaks.get)]
    said = []
    if much:
        said.append(("error", core.lost_wall_words([name[n] for n in much], opened, finest), [name[n] for n in much]))
    few = [name[n] for n, row in walls.items() if row[1] > 0.05 and n not in much]
    if few:
        said.append(("warning", core.lost_part_words(few), few))
    # (measured against what these two really have in common, never against the size of the parts: heat needs no large bridge)
    counts = lambda pair, lost: lost > FALSE_TOUCH * ways["touch"].get(pair, [0.0])[0]  # noqa: E731
    between = {name[n]: thick for n, (lost, thick, pairs) in layers.items() if n not in much and any(counts(pair, lost) for pair in pairs)}
    if between:
        said.append(("warning", core.lost_layer_words(list(between), not finest and max(between.values()) > LAYER_FINE), list(between)))
    near = [(name[a], name[b], row[1] / row[0]) for (a, b), row in gaps.items() if counts((a, b), row[0])]
    if near:
        helps = not finest and any(wide > ag.TOUCH for _a, _b, wide in near)
        said.append(("warning", core.lost_gap_words(near, helps), sorted({n for row in near for n in row[:2]})))
    return said


def _joined(why, label, solids, ways, close=()):
    """(why {part: reason} with every part that touches one of them, over any number of parts: the heat goes on through them, so
    what is lost beside one says nothing of the others; {part: (K, reason, (part, part, mm of air) or None)} for the others that
    it reaches through air: by how much what is lost may make them warmer, at most, and across which thin air; reason None: they
    stand apart).

    That K is a bound, no guess. Where the grid has two parts touch and really only `ways["gap"]` W/K get through, the real
    parts differ by no more than all the watts there are / W/K; and no part anywhere gets warmer by more than the one beside
    the gap does. It holds in full for all that touches or has air under OPEN_AIR between. A part that stands apart
    gets a share of it: what wide air and radiation carry to it, against that and what its own open faces give off."""
    np = _np()
    names = [s.name for s in solids]
    index = {name: n for n, name in enumerate(names)}
    touch = set(ways["touch"]) | set(ways["false"])
    for axis in range(3):
        cells = np.moveaxis(label, axis, 0)
        meet = (cells[:-1] >= 0) & (cells[1:] >= 0) & (cells[:-1] != cells[1:])
        found = np.unique(np.stack([cells[:-1][meet], cells[1:][meet]], axis=1), axis=0)
        touch |= {(min(p), max(p)) for p in found.tolist()}
    beside = {}
    for a, b in touch:
        beside.setdefault(a, {})[b] = beside.setdefault(b, {})[a] = None
    out = dict(why)
    for start, given in (("gap", "gap"), ("thin", "near thin")):
        todo = [index[name] for name, reason in why.items() if reason == start and name in index]
        seen = set(todo)
        while todo:
            for n in beside.get(todo.pop(), ()):
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
                    out.setdefault(names[n], given)
    lost = {index[name]: reason for name, reason in out.items() if name in index and reason in ("gap", "thin", "near thin")}
    if not lost:
        return out, {}
    # the drop over all that is lost, one after the other: more it cannot be
    through = {}
    for table in (ways["gap"], ways["layer"]):
        for pair, row in table.items():
            if pair[0] != pair[1]:
                through[pair] = through.get(pair, 0.0) + row[0]
    for one, other, mm in close:  # (hairs of air that count as touching here; the solver found them)
        pair = tuple(sorted((index[one], index[other])))
        if pair[0] != pair[1]:
            through[pair] = through.get(pair, 0.0) + AIR_CARRIES * ways["touch"].get(pair, [0.0])[0] / max(mm, 1e-3) * 1e-3
    watts = sum(float(s.power or 0.0) for s in solids)
    known = "thin" not in why.values() or ways["layer"]  # (of a part that is only too thin nobody knows what gets through)
    most = sum(watts / max(w, 1e-12) for w in through.values()) if through and known else float("inf")
    # on through thin air, and from there over all that touches
    joined = {n: dict(row) for n, row in beside.items()}
    for (a, b), (per_mm, mm2) in ways["thin"].items():
        if b not in joined.setdefault(a, {}):
            joined[a][b] = joined.setdefault(b, {})[a] = mm2 / per_mm
    group, via, reason = {n: 0 for n in lost}, {}, dict(lost)
    for n in range(len(solids)):
        todo = list(lost) if n == 0 else [] if n in group else [n]
        for one in todo:
            group.setdefault(one, n + 1)
        while todo:
            one = todo.pop(0)
            for other, mm in joined.get(one, {}).items():
                if other not in group:
                    group[other] = group[one]
                    if one in reason:
                        reason[other] = "gap" if reason[one] == "gap" else "near thin"
                        via[other] = (names[other], names[one], mm) if mm else via.get(one)
                    todo.append(other)
        if n == 0 and 0 not in group:
            group[0], todo = 1, [0]
            while todo:
                for other in joined.get(todo.pop(0), {}):
                    if other not in group:
                        group[other] = 1
                        todo.append(other)
    # what is joined takes it in full; a part that stands apart, what comes over. (In a group of parts the one that gets the most
    # from outside is the one that gets warmest.) No part can be warmer than all the watts would make its own open faces
    top = {n: min(most, watts / max(STILL_AIR * ways["open"][n], 1e-12)) for n in range(len(solids))}
    warm = {g: float("inf") for g in group.values()}
    for _again in range(6):  # (each time from what is surely enough to what still is)
        found = dict.fromkeys(warm, 0.0)
        for n, g in group.items():
            far = [(w, a + b - n) for (a, b), (w,) in ways["far"].items() if n in (a, b) and group[a + b - n] != g]
            if g and far:
                comes = sum(w * min(top[other], warm[group[other]] if group[other] else top[other]) for w, other in far)
                found[g] = max(found[g], comes / (sum(w for w, _other in far) + STILL_AIR * ways["open"][n]))
        warm = found
    reach = {}
    for n, g in group.items():
        if n not in lost and (g == 0 or warm[g] > 0):
            reach[names[n]] = (warm[g] if g else most, reason[n] if g == 0 else None, via.get(n))
    return out, reach


SLOT_DEEP = 3.0  # times as deep as wide: a slot in a wall is no more, the way between cooling fins is
ONE_WAY = 0.02  # of a slot's air may come back in it; more: warm air moves there by itself as well


def _narrow_runs(case, grid, label):
    """[(cells across, mm, axis, body or -1, cells)] of the gaps that narrow_gaps counts, each with the flat indices of its
    cells; body: the one that has the gap on both sides (a slot, a hole), -1 between two."""
    ag, np = _grid(), _np()
    index, out = np.arange(label.size).reshape(label.shape), []
    for n in range(3):
        lab, at, e = np.moveaxis(label, n, 0), np.moveaxis(index, n, 0), grid.edges[n]
        shut = [case.side(ag.SIDES[2 * n + end]).kind == "wall" for end in (0, 1)]
        m, none = lab.shape[0], np.full(lab.shape[1:], -1)
        for cells in range(1, min(ag.SURE_GAP, m + 1)):
            for i in range(m - cells + 1):
                if e[i + cells] - e[i] < 0.5:  # (as in narrow_gaps)
                    continue
                low, high = lab[i - 1] if i else none, lab[i + cells] if i + cells < m else none
                both = ((low >= 0) if i else shut[0]) & ((high >= 0) if i + cells < m else shut[1]) & (lab[i : i + cells] < 0).all(axis=0)
                if not both.any():
                    continue
                for body in np.unique(np.where((low == high) & (low >= 0), low, -1)[both]).tolist():
                    mine = both & (np.where((low == high) & (low >= 0), low, -1) == body)
                    out.append((cells, float(e[i + cells] - e[i]), n, body, at[i : i + cells][:, mine].ravel()))
    return out


def wider_than_drawn(case, grid, runs):
    """How many times wider than drawn each of the _narrow_runs is on the grid (1.0: as drawn, narrower, or not a straight
    gap): where two faces lie close together the grid has one line for both, and a slot of 1.6 mm can become one of 2.4."""
    np, shape = _np(), grid.shape
    drawn = []
    for axis, (column, low, high, _before, _after, _found) in enumerate(_pieces(case, grid)):
        width = np.zeros((shape[axis], int(np.prod(shape)) // shape[axis]))
        middles = grid.centers()[axis]
        first, last = np.searchsorted(middles, low), np.searchsorted(middles, high)
        there = last > first
        width[first[there], column[there]] = (high - low)[there]
        drawn.append(np.moveaxis(width.reshape([shape[axis]] + [shape[n] for n in range(3) if n != axis]), 0, axis).ravel())
    out = []
    for _cells, mm, axis, _body, at in runs:
        found = drawn[axis][at]
        found = found[found > 0]
        straight = len(found) and np.percentile(found, 90) <= 1.1 * np.percentile(found, 10)
        out.append(max(1.0, mm / float(np.median(found))) if straight else 1.0)
    return out


def _given_flow(case, grid, label, openings, velocity):
    """(cells of the slots and holes through which a fan's fixed flow must go, names of the vents in them, doubt about how
    the air divides between them) and the runs they were chosen from. More air than in reality cannot go through those,
    however few cells they have. Empty as soon as anything is unclear: a fan with a data sheet, another way out, air that also comes
    back, a gap between two bodies, a deep way as between fins, a body that makes heat."""
    ag, np = _grid(), _np()
    runs = _narrow_runs(case, grid, label)
    air, wide = label < 0, [np.diff(e) for e in grid.edges]
    nothing = np.zeros(label.shape, bool), set(), 0.0
    if not case.fans or any(fan.flow is None for fan in case.fans):
        return nothing, runs
    blowing = [o for o in openings if o.fan]
    beside_fan = np.zeros(label.shape, bool)
    for o in blowing:
        cells = np.moveaxis(beside_fan, o.axis, 0)
        for at in (o.plane - 1, o.plane):
            if 0 <= at < cells.shape[0]:
                cells[at][o.faces] = True
    slots = np.zeros(label.size, bool)
    for _cells, _wide, _n, body, at in runs:
        if body >= 0 and not case.solids[body].power:
            slots[at] = True
    slots = slots.reshape(label.shape)
    own = np.zeros(label.shape, bool)  # (the fans' own holes: as deep as the wall goes round them, no further)
    for o in blowing:
        cells, into = np.moveaxis(label, o.axis, 0), np.moveaxis(own, o.axis, 0)
        rim = np.zeros(o.faces.shape, bool)
        rim[1:] |= o.faces[:-1]
        rim[:-1] |= o.faces[1:]
        rim[:, 1:] |= o.faces[:, :-1]
        rim[:, :-1] |= o.faces[:, 1:]
        rim &= ~o.faces
        for at, step in ((o.plane - 1, -1), (o.plane, 1)):
            wall = None
            while 0 <= at < len(cells) and rim.any() and (cells[at][o.faces] < 0).all():
                round_it = np.unique(cells[at][rim])
                if len(round_it) != 1 or round_it[0] < 0 or (wall is not None and round_it[0] != wall):
                    break
                wall = round_it[0]
                into[at][o.faces] = True
                at += step
    own &= slots
    slots &= ~own
    across = np.full(label.size, np.inf)
    for _cells, mm, _n, _body, at in runs:
        across[at] = np.minimum(across[at], mm)
    across = across.reshape(label.shape)
    good, through, holes, there = [], {}, slots, slots
    while slots.any():
        there = regions(air & ~slots, blowing)
        room = np.unique(_rim(there, case))
        there = np.where(np.isin(there, room[room >= 0]), -2, there)  # (the room: -2)
        holes = regions(slots)
        through = {int(h): {} for h in np.unique(holes[slots])}  # hole -> {region: [net out of the region, |there|, |back|, area, axis]}
        for n in range(3):
            h, t, v = (np.moveaxis(a, n, 0) for a in (holes, there, velocity[..., n]))
            face = np.multiply.outer(*[wide[k] for k in range(3) if k != n]) * 1e-6
            for one, other, sign in ((h[1:], t[:-1], 1.0), (h[:-1], t[1:], -1.0)):  # (sign: from the region into the hole)
                meet = (one >= 0) & ((other >= 0) | (other == -2))
                flux = (sign * (v[1:] if sign > 0 else v[:-1]) * face)[meet]
                size = np.broadcast_to(face, one.shape)[meet]
                for hole in np.unique(one[meet]).tolist():
                    for side in np.unique(other[meet][one[meet] == hole]).tolist():
                        mine = (one[meet] == hole) & (other[meet] == side)
                        row = through[hole].setdefault(side, [0.0, 0.0, 0.0, set()])
                        row[0] += flux[mine].clip(0.0).sum()
                        row[1] += (-flux[mine]).clip(0.0).sum()
                        row[2] += size[mine].sum()
                        row[3].add(n)
        good = []
        for hole, sides in through.items():
            inside = [side for side in sides if side != -2]
            if len(sides) == 2 and len(inside) == 1 and sides[-2][3] == sides[inside[0]][3] and len(sides[-2][3]) == 1:
                (n,) = sides[-2][3]
                mine = holes == hole
                along = np.nonzero(mine.any(axis=tuple(k for k in range(3) if k != n)))[0]
                if grid.edges[n][along.max() + 1] - grid.edges[n][along.min()] <= SLOT_DEEP * across[mine].min():
                    good.append((hole, inside[0]))
        kept = np.isin(holes, [hole for hole, _side in good]) & slots
        if kept.sum() == slots.sum():
            break
        slots, good = kept, []
    split, fewest, widest = 0.0, {}, {}
    for run, much in zip(runs, wider_than_drawn(case, grid, runs)) if good else ():
        for hole in np.unique(holes.ravel()[run[4]]).tolist():
            fewest[hole] = min(run[0], fewest.get(hole, run[0]))
            widest[hole] = max(much, widest.get(hole, 1.0))
    for side in {side for _hole, side in good}:
        mine = [hole for hole, where in good if where == side]
        given = 0.0
        for o in blowing:
            before, after = ({int(x) for x in np.unique(np.moveaxis(there, o.axis, 0)[at][o.faces])} for at in (o.plane - 1, o.plane))
            given += o.what.flow * o.what.way * ((side in after) - (side in before))
        out, back = (sum(through[hole][side][k] for hole in mine) for k in (0, 1))
        if min(out, back) > ONE_WAY * max(out, back) or abs(out - back - given) > 0.1 * abs(given) or not given:
            return nothing, runs
        size = np.array([through[hole][side][2] for hole in mine])
        more = np.array([1.0 + ag.gap_error(fewest[hole]) for hole in mine])
        wider = np.array([widest.get(hole, 1.0) for hole in mine])
        # each slot takes its part of the air: on the grid by size * more, really by size / wider. The one that gets the
        # most too much counts: what lies in its air is cooled too well
        split = max(split, float((more * wider).max() * (size / wider).sum() / (size * more).sum()) - 1.0)
    inside = {o.what.name for o in openings if not o.fan and slots.any() and 0 < o.plane <= slots.shape[o.axis]
              and np.moveaxis(slots, o.axis, 0)[o.plane - 1][o.faces].all()}
    return (slots | own, inside, float(split)), runs


def _gap_notes(result, case, openings):
    """(the solver's notes without its words on gaps and vents whose air is given anyway, the doubt about how that air
    divides between them, (doubt, mm as drawn, mm on the grid) of the gap that is so much wider there, or None)."""
    (given, vents, split), runs = _given_flow(case, result.grid, result.solid, openings, result.velocity)
    left = [run for run in runs if not given.ravel()[run[4]].all()]
    wide = [(much * (1.0 + _grid().gap_error(run[0])) - 1.0, run[1] / much, run[1])
            for run, much in zip(left, wider_than_drawn(case, result.grid, left)) if much > core.WIDER_TOLD]
    wide = max(wide) if wide else None
    if not given.any():
        return list(result.notes), 0.0, wide
    left = [run[:2] for run in left]
    notes = [note for note in result.notes if not core.on_a_gap(note) and core.narrow_opening(note) not in vents]
    if left:
        notes.append("A gap of %.2g mm has only %d cells across it" % (min(left)[1], min(left)[0]))
    return notes, split, wide


def regions(air, fans=(), stops=None):
    """The number of the connected space each air cell is in (-1: solid); a fan's plane counts as
    shut (what it joins is asked with _beside). stops: per axis, the cells no air passes into from the cell before."""
    np = _np()
    count = air.size
    index = np.arange(count).reshape(air.shape)
    pairs = []
    for axis in range(3):
        cells, open_ = np.moveaxis(index, axis, 0), np.moveaxis(air, axis, 0)
        joined = open_[:-1] & open_[1:]
        for o in fans:
            if o.axis == axis and 0 < o.plane <= joined.shape[0]:
                joined[o.plane - 1] &= ~o.faces
        if stops is not None:
            joined &= ~stops[axis][1:-1]
        pairs.append((cells[:-1][joined], cells[1:][joined]))
    a, b = (np.concatenate(side) for side in zip(*pairs))
    label = np.arange(count)
    while True:
        low = np.minimum(label[a], label[b])
        new = label.copy()
        np.minimum.at(new, label[a], low)
        np.minimum.at(new, label[b], low)
        while True:
            jumped = new[new]
            if (jumped == new).all():
                break
            new = jumped
        if (new == label).all():
            break
        label = new
    return np.where(air, label.reshape(air.shape), -1)


def _rim(region, case):
    """The regions at the open sides of the space."""
    np = _np()
    rows = []
    for n, letter in enumerate("xyz"):
        for at, sign in ((0, "-"), (-1, "+")):
            if case.side(letter + sign).kind == "open":
                rows.append(np.take(region, at, axis=n).ravel())
    return np.concatenate(rows) if rows else np.array([-1])


def _beside(region, opening):
    """(region before, region after) an opening's plane, along its axis; -1: none."""
    np = _np()
    cells = np.moveaxis(region, opening.axis, 0)
    out = []
    for at in (opening.plane - 1, opening.plane):
        found = cells[at][opening.faces] if 0 <= at < cells.shape[0] else np.array([-1])
        found = found[found >= 0]
        out.append(int(np.bincount(found).argmax()) if len(found) else -1)
    if getattr(opening.what, "way", 1) < 0:
        out.reverse()
    return tuple(out)


def _touched_air(region, mask):
    np = _np()
    near = set()
    for axis in range(3):
        cells, solid = np.moveaxis(region, axis, 0), np.moveaxis(mask, axis, 0)
        for one, other in ((cells[:-1], solid[1:]), (cells[1:], solid[:-1])):
            near.update(int(r) for r in np.unique(one[other]) if r >= 0)
    return near


# -- the solve ---------------------------------------------------------------------------------------
class Job(simulation_own.OwnJob):
    STAGES = (
        ("model", "Reading the design"),
        ("air", "Working out the airflow and the heat"),
        ("parts", "Colouring the parts"),
        ("results", "Reading the results"),
    )

    def __init__(self, study):
        super().__init__(study)
        self.analysis = None
        self.process = None
        self.live = {}  # what the running solve says of itself (round, highest temperature)

    def stage_model(self):
        checks = precheck(self.study)
        errors = [text for level, text in checks if level == "error"]
        if errors:
            raise SimulationError(" ".join(errors))
        repaired = simulation.repair_picks(self.study)
        if repaired:
            self.notes.append(_found_again(repaired))
        simulation.refresh_signatures(self.study)
        self.signature = simulation.signature(self.study)
        yield
        self.plan = plan(self.study)
        self.notes += self.plan.notes
        yield

    def stage_air(self):
        ag = _grid()
        options = ag.Options(cells=self.plan.cells, radiation=self.plan.radiation)
        key = settings(self.study)["grid"]

        def progress(share, words=None, live=None):
            self.live = live or self.live
            return self.tell(share, words)

        def work():
            try:
                return solver(self.plan.case, options, progress)
            except ag.Stopped:
                return None
            except ag.BadCase as exc:
                raise SimulationError(core.grid_words(str(exc), key))

        yield self.background(work)
        if self.given is None and not self._cancel:
            raise SimulationError("The air solver stopped without a result.")
        self.result = self.given

    def stage_parts(self):
        import Part as part_module

        solids, self.owners = [], []
        for part in self.plan.parts:
            if part.index is None:
                continue
            for solid in part.shape.Solids:
                solids.append(solid)
                self.owners.append(part)
        path = os.path.join(self.work, "parts.brep")
        part_module.makeCompound(solids).exportBrep(path)
        sizes = [_colour_size(s, self.plan.box) for s in solids]
        gmsh = simulation._binary("gmsh")
        yield

        def work():
            found = self._gmsh(gmsh, path, sizes)
            missing = set(range(len(solids))) - set(found[2].tolist())
            if missing:
                found = _with_blocks(found, missing, self.owners, self.result, self.plan)
            return found

        yield self.background(work)
        self.points, self.tets, self.tet_solid = self.given

    def _gmsh(self, gmsh, path, sizes):
        """(points, tetrahedra, the solid each is in) of the parts; none for a solid Gmsh could not
        mesh. The parts are meshed as they are, not glued: only the colours are drawn on it."""
        np = _np()
        geo = os.path.join(self.work, "parts.geo")
        out = os.path.join(self.work, "parts.msh")
        with open(geo, "w", encoding="utf-8") as f:
            f.write('Merge "parts.brep";\nMesh.MeshSizeFromCurvature = 12;\nMesh.MeshSizeExtendFromBoundary = 1;\n')
            f.write("Mesh.ElementOrder = 1;\nMesh.MshFileVersion = 2.2;\nGeneral.AbortOnError = 0;\n")
            for k, size in enumerate(sizes, 1):
                f.write("MeshSize { PointsOf { Volume{%d}; } } = %.6g;\n" % (k, size))
            f.write("Mesh.MeshSizeMin = %.6g;\nMesh.MeshSizeMax = %.6g;\n" % (min(sizes) / 5.0, max(sizes)))
        try:
            self.process = subprocess.Popen(
                [gmsh, "-", "-3", geo, "-format", "msh2", "-o", out],
                cwd=self.work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **simulation._no_window()
            )
            if self._cancel:
                self.process.kill()
            text, _e = self.process.communicate(timeout=600)
            if self.process.returncode:
                log("cooling: Gmsh: %s" % simulation._last_lines((text or b"").decode("utf-8", "replace")))
        except (OSError, subprocess.TimeoutExpired) as exc:
            warn("cooling: Gmsh: %s" % exc)
            if self.process is not None:
                self.process.kill()
        finally:
            self.process = None
        if os.path.isfile(out):
            return read_msh(out)
        return np.zeros((0, 3)), np.zeros((0, 4), int), np.zeros(0, int)

    def stage_results(self):
        np = _np()
        points, tets = self.points, self.tets
        temperatures = np.full(len(points), np.nan)
        turned = self.plan.to_frame(points)
        for part in {id(p): p for p in self.owners}.values():
            mine = np.isin(self.tet_solid, [k for k, p in enumerate(self.owners) if p is part])
            nodes = np.unique(tets[mine])
            temperatures[nodes] = solid_temperature(self.result, part.index, turned[nodes])
        used = np.unique(tets)
        renumber = np.full(len(points), -1)
        renumber[used] = np.arange(len(used))
        points, temperatures, tets = points[used], temperatures[used], renumber[tets]
        if not len(tets) or not np.isfinite(temperatures).any():
            raise SimulationError("The parts could not be coloured: no mesh of them was made.")
        temperatures = np.where(np.isfinite(temperatures), temperatures, self.plan.case.ambient)
        yield
        path = os.path.join(self.work, "air.npz")
        yield self.background(lambda: self.result.save(path))
        yield from self._keep(points, tets, temperatures, path)

    def _keep(self, points, tets, temperatures, path):
        """The run in the design: a hidden analysis with one result object, as the other studies'."""
        import Fem
        import ObjectsFem

        doc, study = self.doc, self.study
        mesh = Fem.FemMesh()
        for k, (x, y, z) in enumerate(points.tolist(), 1):
            mesh.addNode(x, y, z, k)
            if not k % 500:
                yield
        for k, row in enumerate((tets + 1).tolist(), 1):
            mesh.addVolume(row, k)
            if not k % 500:
                yield
        simulation._close_open_transaction(doc)
        analysis = self.analysis = ObjectsFem.makeAnalysis(doc, "SimRun")
        simulation._LIVE_RUNS.add((doc.Name, analysis.Name))
        bodies.mark(analysis, simulation.RUN)
        analysis.Label = "%s run" % study.Label
        mesh_object = ObjectsFem.makeMeshResult(doc, "SimResults_Mesh")
        self.made = [analysis, mesh_object]
        mesh_object.FemMesh = mesh
        result = ObjectsFem.makeResultMechanical(doc, "SimResults")
        self.made.append(result)
        for obj in (mesh_object, result):
            bodies.mark(obj, simulation.HELPER)
        for obj in self.made:
            bodies.hide_from_timeline(obj)
            simulation._hide(obj)
        result.Mesh = mesh_object
        result.NodeNumbers = list(range(1, len(points) + 1))
        result.addProperty("App::PropertyFloatList", simulation.HEAT_PROPS["temperature"], "Fission180", "per node")
        setattr(result, simulation.HEAT_PROPS["temperature"], temperatures.tolist())
        result.addProperty("App::PropertyFileIncluded", AIR_PROP, "Fission180", "the air around the parts")
        setattr(result, AIR_PROP, path)
        result.addProperty("App::PropertyString", simulation.CASE_PROP, "Fission180", "result set")
        setattr(result, simulation.CASE_PROP, simulation.active_case(study))
        result.Label = "%s results" % study.Label
        analysis.addObject(result)
        yield
        self.summary = self._summary(points, tets, temperatures)
        simulation._remove_run(study, "SimRun")
        simulation._remove_run(study, "SimMeshRun")
        study.SimRun = analysis
        simulation._save(study, simulation.RESULT_PROP, self.summary)
        simulation.apply_keep_results(study)
        simulation._untouch(study)
        simulation._LIVE_RUNS.discard((doc.Name, analysis.Name))
        self.analysis, self.made = None, []
        _AIR[(doc.Name, study.Name)] = (self.summary["solved"], self.result)
        log("cooling: %s solved: %d cells, %s" % (study.Label, self.result.grid.cells, self.result.words))

    def _summary(self, points, tets, temperatures):
        np = _np()
        r = self.result
        by_index = {p.index: p for p in self.plan.parts if p.index is not None}
        grid, room = settings(self.study)["grid"], self.plan.case.ambient
        ways = {}
        label, openings, _notes = _grid().rasterize(self.plan.case, r.grid)
        lost = _lost(self.plan.case, r.grid, openings, label, finest=grid == "fine", ways=ways)
        notes, split, wide = _gap_notes(r, self.plan.case, openings)
        missing = [row[:2] for row in lost]
        self.notes += self.plan.assumed + [text for _level, text in missing]
        why = {}  # the parts whose number says nothing of the real part (core.WHY)
        for level, text, names in lost:
            kind = "wall" if level == "error" else "gap" if core.LOST_GAPS in text else "thin"
            why.update({name: kind for name in ([p.key for p in by_index.values()] if kind == "wall" else names)})
        known = {name for name, kind in why.items() if kind == "gap"}
        close = [row for row in getattr(r, "touching", None) or [] if not known.issuperset(row[:2])]
        if close:  # (the solver finds narrower ones than _lost; no grid has them)
            self.notes.append(core.lost_gap_words(close, False))
            why.update({name: "gap" for row in close for name in row[:2]})
        for name in filter(None, map(core.lost_part, notes)):
            why.setdefault(name, "thin")
        why, reach = _joined(why, r.solid, self.plan.case.solids, ways, close)
        said = [(note, core.grid_words(note, grid)) for note in notes
                if not core.said_by_lost(note, missing) and not core.only_time(note) and not core.closed_gap(note)]
        # (coarse gaps let too much air through, turbulent air takes up heat within a band, fine holes brake it, the air
        # outside is known roughly: parts may be warmer)
        if split > core.SPLIT_TOLD and split > core.grid_doubt(notes):
            self.notes.append(core.split_words(split, grid))
        if wide:
            self.notes.append(core.wider_words(*wide, grid))
        air_doubt = max(split, wide[0] if wide else 0.0, core.grid_doubt(notes)) + core.turbulent_doubt(r.words) + self.plan.unsized_doubt
        if _coarse_outside(self.plan.case, r.grid):
            self.notes.append(core.COARSE_OUTSIDE)
            air_doubt += core.COARSE_OUTSIDE_DOUBT
        air_doubt = min(1.0, air_doubt)
        parts, rows, across, less = [], {}, [], {}
        without = [(p, "opening") for p in self.plan.parts if p.index is None and p.limit is not None]  # no temperature
        for n, solved in enumerate(r.solids):
            part = by_index[n]
            highest = solved.highest if solved.highest == solved.highest else None
            peak = solved.peak if solved.steady == "swings" else highest  # (a part that swings is judged on its highest)
            unsure = solved.unsure if solved.unsure is not None and solved.unsure == solved.unsure else None
            rows[part.key] = {
                "name": part.body.Name,
                "material": part.material,
                "temperature_min": solved.lowest,
                "temperature_max": solved.highest,
                "conductivity": part.conductivity,
            }
            if highest is None:
                if part.body.Name not in self.plan.stand_in:
                    self.notes.append("%s is too small for the grid: it has no temperature of its own." % part.key)
                rows[part.key].update(temperature_min=None, temperature_max=None)
                if part.limit is not None:
                    without.append((part, "opening" if part.body.Name in self.plan.stand_in else "small"))
                continue
            warmer = air_doubt * max(0.0, peak - room)
            if part.key in reach and part.key not in why:
                more, reason, air = reach[part.key]
                if reason and more > (unsure or 0.0) + warmer:
                    why[part.key] = reason
                    if air and air not in across:
                        across.append(air)
                else:  # (less than what is in doubt already, or it stands apart: it counts as one more doubt)
                    warmer += more
                    less[part.key] = more
            parts.append(
                {
                    "label": part.key,
                    "name": part.body.Name,
                    "highest": highest,
                    "mean": solved.mean,
                    "power": part.power,
                    "to_air": solved.to_air,
                    "radiated": solved.radiated,
                    "limit": part.limit,
                    "unsure": unsure,
                    "vague": bool(getattr(solved, "vague", False)),  # the solver's own "too much to judge"
                    "swing": solved.swing,
                    "peak": peak,
                    "warmer": warmer,  # by what the notes say it may be more than shown ("unsure" is the grid alone)
                    "why": why.get(part.key),
                    "state": core.part_state(peak, part.limit, (unsure or 0.0) + warmer),
                }
            )
        for part, reason in without:  # (a limit that cannot be judged is never left out)
            row = dict.fromkeys(("highest", "mean", "to_air", "radiated", "unsure", "swing", "peak"))
            parts.append(dict(row, label=part.key, name=part.body.Name, power=part.power, limit=part.limit, vague=True,
                              warmer=0.0, why=reason, state="rough"))
        if across:
            self.notes.append(core.across_words(sorted(across, key=lambda row: row[2])))
        if any(more >= 0.5 for more in less.values()):
            self.notes.append(core.less_words(less))
        lowest, hottest = int(np.argmin(temperatures)), int(np.argmax(temperatures))
        air = r.solid < 0
        speed = np.sqrt((r.velocity**2).sum(-1))
        number = lambda v: float(v) if v is not None and v == v else None  # noqa: E731
        return {
            "type": core.KIND,
            "solved": time.strftime("%Y-%m-%d %H:%M:%S"),
            "signature": self.signature,
            "mesh": {"nodes": len(points), "elements": len(tets), "size": None, "order": "linear"},
            "stats": {
                "temperature": {
                    "min": float(temperatures[lowest]),
                    "max": float(temperatures[hottest]),
                    "min_index": lowest,
                    "max_index": hottest,
                    "min_at": [float(c) for c in points[lowest]],
                    "max_at": [float(c) for c in points[hottest]],
                    "count": len(points),
                }
            },
            "bodies": rows,
            "safety_basis": None,
            "words": [],
            "reactions": {},
            "notes": core.gaps_first(dict.fromkeys(self.notes + [words for _note, words in said if words])),
            "cooling": {
                "converged": bool(r.converged),
                "steady": r.steady,
                "words": core.solver_words(r.words),
                "rough": core.gaps_first(dict.fromkeys([words for _note, words in said if words] + self.notes
                                                       + [core.hole_words(name) for name in self.plan.unsized])),
                "grid": grid,
                "parts": sorted(parts, key=lambda p: -(p["highest"] if p["highest"] is not None else -1e9)),
                "fans": [
                    {"label": f.name, "flow": number(f.flow), "pressure": number(f.pressure), "speed": number(f.speed),
                     "temperature": number(f.temperature)}
                    for f in r.fans
                ],
                "vents": [
                    dict({k: number(v) for k, v in vent_flow(r, self.plan, v).items()},
                         label=v.name, pressure=number(v.pressure), heat=number(v.heat))
                    for v in r.vents
                ],
                "balance": dict({k: number(getattr(r.balance, k))
                                 for k in ("made", "by_air", "by_sides", "by_radiation", "missing", "air_missing")},
                                given=float(sum(p.power for p in self.plan.parts))),
                "room": self.plan.case.ambient,
                "fastest": float(speed.max()),
                "air_hottest": float(r.temperature[air].max()) if air.any() else None,
                "cells": int(r.grid.cells),
                "turn": [list(row) for row in self.plan.turn],
                "down": settings(self.study)["down"],
                "box": [list(c) for c in self.plan.box],
                "openings": [
                    {
                        "label": name,
                        "middle": _turned(self.plan.turn, o.middle + o.along * (sum(o.depth) / 2.0)),
                        "a": _turned(self.plan.turn, o.across[0] * o.half[0]),
                        "b": _turned(self.plan.turn, o.across[1] * o.half[1]),
                    }
                    for name, (_item, o) in self.plan.openings.items()
                ],
            },
            "seconds": round(time.time() - self.started, 2),
            "results_kept": bool(simulation.settings(self.study)["keep_results"]),
        }

    def cancel(self):
        super().cancel()
        process = self.process
        if process is not None:
            try:
                process.kill()
            except Exception:
                pass

    def drop(self):
        for obj in reversed(getattr(self, "made", [])):
            if bodies.alive(obj):
                simulation._LIVE_RUNS.discard((self.doc.Name, obj.Name))
                self.doc.removeObject(obj.Name)
        self.made = []


def make_job(study):
    return Job(study)


def _colour_size(solid, box):
    """The size (mm) of the coloured triangles on a solid: small enough for its own shape."""
    whole = math.dist(*box)
    b = solid.BoundBox
    edges = sorted((b.XLength, b.YLength, b.ZLength))
    return max(min(edges[2] / 12.0, edges[1] / 4.0 + 1e-9), whole / 250.0)


def read_msh(path):
    """(points, tetrahedra, solid number from 0) of a Gmsh 2.2 text mesh."""
    np = _np()
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    nodes = re.search(r"\$Nodes\s+(\d+)\s+(.*?)\$EndNodes", text, re.S)
    elements = re.search(r"\$Elements\s+(\d+)\s+(.*?)\$EndElements", text, re.S)
    if nodes is None or elements is None or not int(nodes.group(1)):
        return np.zeros((0, 3)), np.zeros((0, 4), int), np.zeros(0, int)
    rows = np.array(nodes.group(2).split(), float).reshape(-1, 4)
    ids = rows[:, 0].astype(int)
    place = np.zeros(ids.max() + 1, int)
    place[ids] = np.arange(len(ids))
    found = [line.split() for line in elements.group(2).splitlines()]
    tets = np.array([row[-4:] + [row[4]] for row in found if len(row) > 5 and row[1] == "4"], int).reshape(-1, 5)
    return rows[:, 1:], place[tets[:, :4]], tets[:, 4] - 1


_CUBE = ((0, 1, 3, 4), (1, 2, 3, 6), (1, 4, 5, 6), (3, 4, 6, 7), (1, 3, 4, 6))


def vent_flow(result, made, vent):
    """{flow_in, flow_out (m³/s, into and out of the case), temperature (of the air that leaves it)} of a VentResult. For
    a vent that is not at the space's own side the solver only knows +axis ("in") and -axis."""
    one = next((v for v in made.case.vents if v.name == vent.name), None)
    if one is None or vent.name not in made.leads_out or one.hi[one.axis] >= made.case.hi[one.axis] - 1e-6:
        return {"flow_in": vent.flow_in, "flow_out": vent.flow_out, "temperature": vent.temperature_out}
    np = _np()
    axis, edges = one.axis, result.grid.edges
    plane = int(np.argmin(np.abs(edges[axis] - 0.5 * (one.lo[axis] + one.hi[axis]))))
    others = [n for n in range(3) if n != axis]
    a, b = np.meshgrid(*(0.5 * (edges[n][1:] + edges[n][:-1]) for n in others), indexing="ij")
    (ha, ma), (hb, mb) = ((0.5 * (one.hi[n] - one.lo[n]), 0.5 * (one.hi[n] + one.lo[n])) for n in others)
    u, v = (a - ma) / ha, (b - mb) / hb
    layer = max(plane - 1, 0)  # (the cells just before it: the air that leaves comes from there)
    here = (np.hypot(u, v) < 1.0 if one.round else (np.abs(u) < 1.0) & (np.abs(v) < 1.0)) & (
        result.solid.take(layer, axis=axis) < 0)
    out = np.maximum(result.velocity[..., axis].take(layer, axis=axis), 0.0) * here
    out = out * np.outer(*(np.diff(edges[n]) for n in others))
    warm = float((out * result.temperature.take(layer, axis=axis)).sum() / out.sum()) if out.sum() > 0 else math.nan
    return {"flow_in": vent.flow_out, "flow_out": vent.flow_in, "temperature": warm}


def _with_blocks(found, missing, owners, result, made):
    """The solver's own cells, as tetrahedra, for the parts Gmsh could not mesh."""
    np = _np()
    points, tets, solid = found
    done = set()
    for k in sorted(missing):
        part = owners[k]
        if part.index in done or any(owners[s] is part for s in set(solid.tolist())):
            continue
        done.add(part.index)
        i, j, m = np.nonzero(result.solid == part.index)
        if not len(i):
            continue
        corner = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)])
        cells = np.stack([i, j, m], axis=1)[:, None, :] + corner[None]
        shape = [n + 1 for n in result.grid.shape]
        flat = np.ravel_multi_index(cells.reshape(-1, 3).T, shape)
        used, back = np.unique(flat, return_inverse=True)
        a, b, c = np.unravel_index(used, shape)
        places = np.stack([result.grid.x[a], result.grid.y[b], result.grid.z[c]], axis=1) @ np.asarray(made.turn, float)
        new = back.reshape(-1, 8)[:, np.array(_CUBE)].reshape(-1, 4) + len(points)
        points = np.vstack([points, places])
        tets = np.vstack([tets, new])
        solid = np.concatenate([solid, np.full(len(new), k)])
    return points, tets, solid


def solid_temperature(result, index, points):
    """The temperature of a body at points (frame, mm): between the cells of that body around each
    point, the nearest one's where none is around it."""
    np = _np()
    grid, mask = result.grid, result.solid == index
    if not mask.any():
        return np.full(len(points), np.nan)
    low, share = [], []
    for n, centres in enumerate(grid.centers()):
        i = np.clip(np.searchsorted(centres, points[:, n]) - 1, 0, max(len(centres) - 2, 0))
        j = np.minimum(i + 1, len(centres) - 1)
        wide = np.maximum(centres[j] - centres[i], 1e-12)
        low.append((i, j))
        share.append(np.clip((points[:, n] - centres[i]) / wide, 0.0, 1.0))
    total, weight = np.zeros(len(points)), np.zeros(len(points))
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                w = 1.0
                for s, side in zip(share, (a, b, c)):
                    w = w * (s if side else 1.0 - s)
                at = low[0][a], low[1][b], low[2][c]
                w = np.where(mask[at], w + 1e-9, 0.0)
                total += w * np.where(mask[at], result.temperature[at], 0.0)
                weight += w
    out = np.where(weight > 1e-6, total / np.maximum(weight, 1e-12), np.nan)
    bad = ~np.isfinite(out)
    if bad.any():
        out[bad] = result.temperature_at(points[bad], solid=index)
        bad = ~np.isfinite(out)
    if bad.any():  # (far from every cell of it: the grid is much coarser than the part)
        cells = np.stack([c[k] for c, k in zip(grid.centers(), np.nonzero(mask))], axis=1)
        values = result.temperature[mask]
        for k in np.flatnonzero(bad):
            out[k] = values[((cells - points[k]) ** 2).sum(1).argmin()]
    return out


# -- the results -------------------------------------------------------------------------------------
def cooling_of(study, case=None):
    """The summary's "cooling" part ({} without results)."""
    return simulation.summary(study, case).get("cooling") or {}


def air_result(study):
    """The solver's Result kept with the study's last solve (air speeds, temperatures anywhere), or
    None: not solved, or not kept in the file."""
    done = simulation.summary(study)
    if not done:
        return None
    key = (study.Document.Name, study.Name)
    kept = _AIR.get(key)
    if kept is not None and kept[0] == done.get("solved"):
        return kept[1]
    obj = simulation.result_object(study)
    path = getattr(obj, AIR_PROP, "") if obj is not None else ""
    if not path or not os.path.isfile(path):
        return None
    result = _grid().load_result(path)
    _AIR[key] = (done.get("solved"), result)
    return result


def units(doc):
    """{family: unit} of the design, as its dialogs show them."""
    from . import simulation_results, simulation_setup_core

    return simulation_setup_core.unit_set(simulation_results.design_length_unit(doc))


def said(study, case=None):
    """The results' sentences in the design's units (simulation_results.said asks)."""
    found = cooling_of(study, case)
    return core.sentences(found, units(study.Document)) if found else []


def report_rows(study):
    """The settings the report lists for this type."""
    air = settings(study)
    shown_units = units(study.Document)
    from .simulation_setup_core import format_quantity

    def text(key, family):
        return format_quantity(air[key], family, 4, shown_units.get(family))

    rows = [
        ("Room temperature", text("room", "temperature")),
        ("Natural airflow", "On, down is (%s)" % ", ".join(core._fmt(c) for c in air["down"]) if air["natural"] else "Off"),
        ("The case stands", dict(core.STANDS)[air["stands"]]),
        ("Heat radiation", "On" if air["radiation"] else "Off"),
        ("Above the sea", text("altitude", "altitude")),
        ("Grid", dict((row[0], row[1]) for row in core.GRIDS)[air["grid"]]),
    ]
    cells = cooling_of(study).get("cells")
    return rows + ([("Cells", "%d" % cells)] if cells else [])


def shown(study, session):
    if App.GuiUp:
        from . import cooling_view

        cooling_view.shown(study, session)


def hidden(study, session):
    if App.GuiUp:
        from . import cooling_view

        cooling_view.hidden(study, session)
