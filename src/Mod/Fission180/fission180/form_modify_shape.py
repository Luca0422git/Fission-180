# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form > MODIFY: what moves points and joins nothing: Smooth, Cylindrify, Pull, Flatten, Straighten,
Match, Interpolate (no Qt, no FreeCAD: numpy only).

How Fusion does them: docs/fission180/parity/form-modify.md. "control" moves the control points
themselves, "surface" moves them so that the surface above them gets there."""

import numpy as np

from . import form_cage as fc, form_modify_base as fb, form_subdiv as fs
from .i18n import tr


def _kind(cage, kind):
    fb.choice(kind, "The kind of points", ("control", "surface"))  # no-tr
    return cage.points if kind == "control" else fb.Surface(cage).places()


def _free(cage, points):
    if not set(points) - cage.frozen:
        raise fc.FormError(tr("All of the picked points are frozen. UnFreeze them first."))


def _move(cage, places, kind):
    """The cage with the places reached; a cage folded flat onto itself is refused."""
    out = fb.move_to(cage, places, kind)
    return fb.done(out)


# -------------------------------------------------------------------- Smooth
def smooth(cage, faces, rate=0.5):
    """Smooth: each point of the picked faces goes `rate` (0 to 1) of the way to the mean of the points
    beside it; at a rim or a crease the mean of those along it; corners stay. -> (Cage, the faces)."""
    faces = fb.pick_faces(cage, faces)
    rate = fb.number(rate, "The smoothing rate", 0, 1)  # no-tr
    if rate == 0:
        raise fc.FormError(tr("At a rate of 0 nothing would change."))
    points = {p for n in faces for p in cage.faces[n]}
    _free(cage, points)
    sharp, around, beside = {}, cage.around(), cage.neighbours()
    rim = {p for e in cage.rim() for p in e}
    for a, b in cage.creases | set(cage.rim()):
        sharp.setdefault(a, []).append(b)
        sharp.setdefault(b, []).append(a)
    places = {}
    for p in points:
        line = sharp.get(p, [])
        if p in cage.corners or len(line) > 2 or (p in rim and len(around[p]) == 1):
            continue
        near = line if len(line) == 2 else sorted(beside[p])
        places[p] = cage.points[p] * (1 - rate) + cage.points[near].mean(axis=0) * rate
    if not places:
        raise fc.FormError(tr("These faces only have sharp corners, which Smooth keeps."))
    return fb.done(fb.moved(cage, places)), fb.picked(faces=faces)


# -------------------------------------------------------------------- Flatten, Straighten
def _line_fit(places):
    middle = places.mean(axis=0)
    _u, size, axes = np.linalg.svd(places - middle, full_matrices=True)
    return middle, np.append(size, [0.0] * (3 - len(size))), axes


def flatten(cage, points, direction="fit", plane=None, kind="control"):
    """Flatten: the points go straight onto one plane. "fit": the one nearest to them (4 points or
    more). "plane": `plane` = (a place on it, its direction). "parallel": the one along `plane`
    through their mean (2 or more). -> (Cage, the points)."""
    fb.choice(direction, "The direction", ("fit", "plane", "parallel"))  # no-tr
    points = fb.pick_points(cage, points, {"fit": 4, "plane": 1, "parallel": 2}[direction])
    _free(cage, points)
    now = _kind(cage, kind)[points]
    if direction == "fit":
        middle, size, axes = _line_fit(now)
        if size[1] <= 1e-9 * max(size[0], 1e-9):
            raise fc.FormError(tr("The points lie on one line, so they fit many planes. Select a plane."))
        normal = axes[2]
    else:
        origin, normal = _pair(plane, "plane")
        middle = origin if direction == "plane" else now.mean(axis=0)
    goal = now - np.outer((now - middle) @ normal, normal)
    return _move(cage, dict(zip(points, goal)), kind), fb.picked(points)


def straighten(cage, points, direction="fit", line=None, kind="control"):
    """Straighten: the points go straight onto one line. "fit": the one nearest to them (3 or more).
    "line": `line` = (a place on it, its direction). "parallel": the one along `line` through their
    mean (2 or more). "points": `line` = two places it runs through. -> (Cage, the points)."""
    fb.choice(direction, "The direction", ("fit", "line", "parallel", "points"))  # no-tr
    points = fb.pick_points(cage, points, {"fit": 3, "line": 1, "parallel": 2, "points": 1}[direction])
    _free(cage, points)
    now = _kind(cage, kind)[points]
    if direction == "fit":
        middle, size, axes = _line_fit(now)
        if size[0] - size[1] <= 1e-9 * max(size[0], 1e-9):
            raise fc.FormError(tr("The points lie evenly round one place, so they fit many lines. Select "
                               "a line."))  # fmt: skip
        way = axes[0]
    elif direction == "points":
        try:
            a, b = line
        except (TypeError, ValueError):
            raise fc.FormError(tr("Select two points for the line.")) from None
        middle, b = fb.position(a, "The first point"), fb.position(b, "The second point")  # no-tr
        way = fb.vector(b - middle, tr("The line through these points"))
    else:
        middle, way = _pair(line, "line")
        middle = middle if direction == "line" else now.mean(axis=0)
    goal = middle + np.outer((now - middle) @ way, way)
    return _move(cage, dict(zip(points, goal)), kind), fb.picked(points)


def _pair(value, what):
    try:
        place, way = value
    except (TypeError, ValueError):
        raise fc.FormError(tr("Select a plane.") if what == "plane" else tr("Select a line.")) from None
    return fb.position(place, "The place of a " + what), fb.vector(way, "The direction of a " + what)  # no-tr


# -------------------------------------------------------------------- Cylindrify
def cylindrify(cage, faces, auto=False):
    """Cylindrify: the surface over the picked faces of a strut or a hole becomes round: the cylinder
    that fits it best. auto: with the whole ring of faces round it. -> (Cage, the faces)."""
    faces = fb.pick_faces(cage, faces)
    if auto:
        rings = [r for r in _rings(cage, faces) if r]
        faces = sorted(set(faces).union(*rings))
    points = sorted({p for n in faces for p in cage.faces[n]})
    _free(cage, points)
    now = fb.Surface(cage).places()
    area = np.array([np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0) / 2
                     for p in (now[list(cage.faces[n])] for n in faces)])  # fmt: skip
    _values, axes = np.linalg.eigh(area.T @ area)
    spread = np.maximum(_values, 0)
    if spread[1] <= 1e-6 * max(spread[2], 1e-30):
        raise fc.FormError(tr("The picked faces are flat. Pick faces that go round a strut or a hole."))
    if spread[0] > 0.3 * spread[1]:
        raise fc.FormError(tr("The picked faces do not go round one axis. Pick the faces of one strut or "
                           "hole."))  # fmt: skip
    axis, places = axes[:, 0], now[points]
    for _ in range(20):  # the axis that leaves the points the same distance away (Gauss-Newton)
        u = np.cross(axis, np.eye(3)[int(np.argmin(abs(axis)))])
        u /= np.linalg.norm(u)
        v = np.cross(axis, u)
        middle = places.mean(axis=0)
        x, y, z = ((places - middle) @ d for d in (u, v, axis))
        fit = np.linalg.lstsq(np.stack([2 * x, 2 * y, np.ones_like(x)], axis=1), x * x + y * y,
                              rcond=1e-9)[0]  # fmt: skip
        dx, dy = x - fit[0], y - fit[1]
        r = np.hypot(dx, dy)
        if r.min() <= 1e-9 * max(r.max(), 1e-9):
            raise fc.FormError(tr("The picked faces do not go round one axis. Pick the faces of one strut "
                               "or hole."))  # fmt: skip
        system = np.stack([dx / r, dy / r, dx / r * z, dy / r * z, np.ones_like(r)], axis=1)
        turn = np.linalg.lstsq(system, r - r.mean(), rcond=1e-9)[0]
        step = np.clip(turn[2:4], -0.2, 0.2)
        axis = axis + step[0] * u + step[1] * v
        axis /= np.linalg.norm(axis)
        if abs(step).max() < 1e-12:
            break
    away = places - middle - fit[0] * u - fit[1] * v
    along = np.outer(away @ axis, axis)
    out = away - along
    size = np.linalg.norm(out, axis=1, keepdims=True)
    goal = middle + fit[0] * u + fit[1] * v + along + out / size * size.mean()
    return _move(cage, dict(zip(points, goal)), "surface"), fb.picked(faces=faces)


def _rings(cage, faces):
    """For each picked face the shorter of the two rows of faces through it that come back to it."""
    edges = cage.edges()
    for start in faces:
        best = None
        for side in (0, 1):
            if len(cage.faces[start]) != 4:
                continue
            row, n, i = [start], start, side
            while len(row) <= len(cage.faces):
                face = cage.faces[n]
                e = fc.edge(face[i], face[(i + 1) % 4])
                other = [m for m in edges[e] if m != n]
                if not other or len(cage.faces[other[0]]) != 4:
                    break
                n = other[0]
                if n == start:
                    if best is None or len(row) < len(best):
                        best = row
                    break
                face = cage.faces[n]
                i = (next(j for j in range(4) if fc.edge(face[j], face[(j + 1) % 4]) == e) + 2) % 4
                row.append(n)
        yield best


# -------------------------------------------------------------------- Pull
class Triangles:
    """A target of Pull and Match made of triangles: closest(places) -> (places on it, directions
    out of it there); found: which triangle each was on, or its name in `names`. Anything with such a `closest` can be a target (a body's exact faces too)."""

    def __init__(self, points, triangles, names=None):
        self.corners = np.asarray(points, dtype=float)[np.asarray(triangles, dtype=int)]
        a, b, c = (self.corners[:, i] for i in range(3))
        self.normals = np.cross(b - a, c - a)
        size = np.linalg.norm(self.normals, axis=1)
        good = size > 1e-12 * max(1e-12, size.max() if len(size) else 0)
        if not good.any():
            raise fc.FormError(tr("The target has no surface."))
        self.corners, self.normals = self.corners[good], self.normals[good] / size[good, None]
        self.names = (np.arange(len(good)) if names is None else np.asarray(names))[good]
        self.middles, self.found = self.corners.mean(axis=1), []
        self.reach = np.linalg.norm(self.corners - self.middles[:, None], axis=2).max(axis=1)

    def closest(self, places):
        out, ways, self.found = [], [], []
        for x in np.asarray(places, dtype=float).reshape(-1, 3):
            away = np.linalg.norm(self.middles - x, axis=1)
            some = np.flatnonzero(away - self.reach <= (away + self.reach).min())  # (the others are further)
            a, b, c = (self.corners[some, i] for i in range(3))
            normals = self.normals[some]
            best = x - ((x - a) * normals).sum(axis=1)[:, None] * normals
            inside = np.ones(len(a), dtype=bool)
            for p, q in ((a, b), (b, c), (c, a)):
                inside &= (np.cross(q - p, best - p) * normals).sum(axis=1) >= 0
            near = np.where(inside, ((best - x) ** 2).sum(axis=1), np.inf)
            for p, q in ((a, b), (b, c), (c, a)):
                way = q - p
                t = np.clip(((x - p) * way).sum(axis=1) / (way * way).sum(axis=1), 0, 1)
                spot = p + t[:, None] * way
                far = np.where(inside, np.inf, ((spot - x) ** 2).sum(axis=1))
                best = np.where((far < near)[:, None], spot, best)
                near = np.minimum(near, far)
            i = int(np.argmin(near))
            out.append(best[i])
            ways.append(normals[i])
            self.found.append(self.names[some[i]])
        return np.array(out).reshape(-1, 3), np.array(ways).reshape(-1, 3)


def pull(cage, points, targets, kind="surface"):
    """Pull: each picked point goes to the nearest place on the targets (Triangles, or anything with
    closest(places)). -> (Cage, the points)."""
    points = fb.pick_points(cage, points)
    _free(cage, points)
    targets = list(targets) if isinstance(targets, (list, tuple)) else [targets]
    if not targets or any(not hasattr(t, "closest") for t in targets):
        raise fc.FormError(tr("Select a body to pull the points to."))
    now = _kind(cage, kind)[points]
    found = np.array([np.asarray(t.closest(now)[0], dtype=float) for t in targets])
    best = np.argmin(((found - now) ** 2).sum(axis=2), axis=0)
    goal = found[best, np.arange(len(points))]
    return _move(cage, dict(zip(points, goal)), kind), fb.picked(points)


# -------------------------------------------------------------------- Interpolate
def interpolate(cage, kind="control", points=None):
    """Interpolate a whole form (points: only these, those of the bodies meant). "control": the surface goes through the places the control points are
    at now. "surface": the control points go onto the surface. -> (Cage, nothing)."""
    fb.choice(kind, "The kind of points", ("control", "surface"))  # no-tr
    points = fb.pick_points(cage, range(len(cage.points)) if points is None else points)
    _free(cage, points)
    points = [p for p in points if p not in cage.frozen]
    if kind == "surface":
        surface = fb.Surface(cage).places()
        return fb.done(fb.moved(cage, {p: surface[p] for p in points})), fb.picked()
    try:
        out = fb.surface_to(cage, {p: cage.points[p] for p in points})
    except fc.FormError:
        raise fc.FormError(tr("The surface cannot go through all the points of this form. Subdivide it "
                           "first.")) from None  # fmt: skip
    return fb.done(out), fb.picked()


# -------------------------------------------------------------------- Match
def _along(curve):
    curve = np.asarray(curve, dtype=float).reshape(-1, 3)
    if len(curve) < 2 or not np.isfinite(curve).all():
        raise fc.FormError(tr("Select a curve or an edge to match."))
    size = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
    if size[-1] < 1e-9:
        raise fc.FormError(tr("The curve to match has no length."))
    return curve, size


def match(cage, edges, curve, continuity="G0", face=None, uniform=True, weight=1.0, flip=False,
          alternate=False):  # fmt: skip
    """Match: a line of rim edges goes onto a curve (a row of places along it; closed when the last is
    the first). uniform: its points evenly along the curve, else as they are spaced now. "G1": the
    surface also leaves the curve along the `face` there (a target with closest()), `weight` times as
    far as now; alternate: the other way. "G2": as G1, where the face is flat across the curve (a
    form's surface has no curvature across its rim). flip: the curve runs the other way.
    -> (Cage, the edges)."""
    edges = fb.pick_edges(cage, edges)
    fb.choice(continuity, "The continuity", ("G0", "G1", "G2"))  # no-tr
    weight = fb.number(weight, "The tangency weight", 0.01, 100)  # no-tr
    line, closed = fb.rim_line(cage, edges, picked=True)
    if any(p in cage.tees for p in line):
        raise fc.FormError(tr("A T point lies on this rim, which cannot be matched."))
    try:
        curve, size = _along(curve)
    except (TypeError, ValueError) as err:
        raise err if isinstance(err, fc.FormError) else fc.FormError(
            tr("Select a curve or an edge to match.")) from None  # fmt: skip
    if closed != (np.linalg.norm(curve[0] - curve[-1]) < 1e-6 * size[-1]):
        raise fc.FormError(tr("The rim runs all the way round and the curve does not, or the other way "
                           "about."))  # fmt: skip
    if continuity != "G0" and not hasattr(face, "closest"):
        raise fc.FormError(tr("{continuity} needs a face of a body beside the edge. A sketch curve can only be "
                           "matched with Connected (G0).", continuity=continuity))  # fmt: skip
    steps, loop = len(edges), line + line[:1] if closed else line
    made = fs.Refined(cage, 3)
    rim = [made.lines[fc.edge(a, b)][:: 1 if a < b else -1] for a, b in zip(loop, loop[1:])]
    rows = [p for part in rim for p in part[:-1]] + ([] if closed else [rim[-1][-1]])
    spread = [i + k / (len(part) - 1) for i, part in enumerate(rim) for k in range(len(part) - 1)]
    spread += [] if closed else [len(rim)]  # (each place: the edge it is on and how far along)
    first = np.cumsum([0] + [len(part) - 1 for part in rim])[: len(line)].tolist()
    before = made.points[[part[0] for part in rim] + [rim[-1][-1]]]
    if uniform:
        marks = np.linspace(0, 1, steps + 1)
    else:
        marks = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(before, axis=0), axis=1))])
        if marks[-1] < 1e-12:
            raise fc.FormError(tr("The rim has no length."))
        marks = marks / marks[-1]
    fine = np.interp(spread, np.arange(steps + 1), marks)

    def on(t):
        t = np.asarray(t) * size[-1]
        t = t % size[-1] if closed else t
        return np.stack([np.interp(t, size, curve[:, d]) for d in range(3)], axis=1)

    now, best = made.points[rows], None
    for back in (False, True):
        starts = np.arange(0, 1, 1 / (8 * steps)) if closed else (0.0,)
        for start in starts:
            goal = on(start + (1 - fine if back else fine))
            cost = float(((goal - now) ** 2).sum())
            if best is None or cost < best[0]:
                best = (cost, start, back)
    back = best[2] != bool(flip)
    goal = on(best[1] + (1 - fine if back else fine))
    frozen = [p for p in line if p in cage.frozen]
    if frozen:
        raise fc.FormError(tr("Points of this rim are frozen. UnFreeze them first."))
    unit = np.zeros((len(cage.points), len(line)))
    unit[line, np.arange(len(line))] = 1.0
    matrix = made.places(unit)[rows]
    corner = fb.Surface(cage)  # (the rim's own points exactly, the places between as near as it goes)
    exact = corner.follow(line)
    middle = first
    points = cage.points.copy()
    points[line] += np.linalg.lstsq(exact, goal[middle] - corner.places()[line], rcond=1e-10)[0]
    if not closed or len(line) >= 3:
        points[line] = _refit(cage, points, line, matrix, rows, goal, made, closed)
    if continuity != "G0":
        points = _tangent(cage, points, line, closed, face, weight, alternate, continuity)
    return fb.done(cage.copy(points)), fb.picked(edges=edges)


def _refit(cage, points, line, matrix, rows, goal, made, closed):
    """The rim's points so that the whole rim lies nearest the curve; the ends of an open one stay
    where they are."""
    off = goal - made.places(points)[rows]
    fixed = [] if closed else [0, len(line) - 1]
    free = [i for i in range(len(line)) if i not in fixed]
    out = points[line].copy()
    if free:
        out[free] += np.linalg.lstsq(matrix[:, free], off, rcond=1e-9)[0]
    return out


def _tangent(cage, points, line, closed, face, weight, alternate, continuity):
    """The points one row in from the rim, along the face there: across a rim the surface runs along
    the way from each of the rim's points to the one beside it (it is a cubic B-spline whose next
    row beyond the rim is the mirror image)."""
    chosen, beside, places = set(line), cage.neighbours(), {}
    ends = {fc.edge(a, b) for a, b in cage.rim()}
    ways = points[line]
    after, before = np.roll(ways, -1, axis=0), np.roll(ways, 1, axis=0)
    if not closed:
        after[-1], before[0] = ways[-1], ways[0]
    _spots, out = face.closest(ways)
    steps = []  # (the point beside, the way along the face and across the curve, how far)
    for i, p in enumerate(line):
        near = [q for q in beside[p] if q not in chosen]
        inner = [q for q in near if fc.edge(p, q) not in ends] or near
        if len(inner) != 1:
            raise fc.FormError(tr("The rim has a corner or a star point there, where a tangent match does "
                               "not work. Use Connected (G0)."))  # fmt: skip
        q = inner[0]
        if q in cage.frozen or q in (s[0] for s in steps):
            raise fc.FormError(tr("The points beside this rim are frozen, or shared. Use Connected (G0)."))
        run = after[i] - before[i]
        normal = np.asarray(out[i], dtype=float)
        across = np.cross(normal, run)
        size = np.linalg.norm(across)
        if size < 1e-12:
            raise fc.FormError(tr("The curve does not lie along the face beside it."))
        across /= size
        step = cage.points[q] - cage.points[p]
        steps.append((q, across, float(np.dot(step, across)), np.linalg.norm(step)))
    sign = 1.0 if sum(s[2] for s in steps) >= 0 else -1.0  # (one side of the curve for the whole rim)
    for i, (q, across, _dot, length) in enumerate(steps):
        if continuity == "G2":
            some = ways[i] - sign * across * np.array([[0.0], [0.25], [0.5]]) * length
            bend = np.asarray(face.closest(some)[0], dtype=float)
            if np.linalg.norm(bend[0] - 2 * bend[1] + bend[2]) > 1e-4 * max(length, 1e-9):
                raise fc.FormError(tr("The face is curved across this edge. A form's surface has no "
                                   "curvature across its rim, so only Tangent (G1) fits."))  # fmt: skip
        places[q] = ways[i] + (-sign if alternate else sign) * across * length * weight
    for q, place in places.items():
        points[q] = place
    return points
