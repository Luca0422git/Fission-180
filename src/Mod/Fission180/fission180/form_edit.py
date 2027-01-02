# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: what Edit Form does to the cage (no Qt, no FreeCAD: numpy only): moving, turning and
scaling picked points in a frame, Soft Modification, and pulling new faces out of picked faces or rim
edges (Alt + drag).

A transform is nine numbers of one frame: move (mm along its axes), turn (degrees about them, X then
Y then Z), scale (factors). Scale comes first, then the turns, then the move, all from the places the
points had when the picks were made: so the boxes of the dialog always say what was done to them."""

import math

import numpy as np

from . import form_cage as fc
from . import form_pick
from .i18n import tr

NONE = {**{("move", i): 0.0 for i in range(3)}, **{("turn", i): 0.0 for i in range(3)},
        **{("scale", i): 1.0 for i in range(3)}}  # fmt: skip
WORLD, VIEW, SELECTION, LOCAL = SPACES = (tr("World Space"), tr("View Space"), tr("Selection Space"), tr("Local Per Entity"))
EXTENTS = (tr("Distance"), tr("Face Count"))
TRANSITIONS = (tr("Smooth", about="transition: not sudden"), tr("Linear"), tr("Bulge"))


class Frame:
    """centre and three unit axes (the rows of `axes`), at right angles."""

    def __init__(self, centre, axes=np.eye(3)):
        self.centre, self.axes = np.asarray(centre, dtype=float), np.asarray(axes, dtype=float)

    def matrix(self, values):
        """The turn and scale as one matrix for row vectors, and the move."""
        turn = np.eye(3)
        for i in range(3):
            a = math.radians(values["turn", i])
            u, v = (i + 1) % 3, (i + 2) % 3
            one = np.eye(3)
            one[u, u] = one[v, v] = math.cos(a)
            one[u, v], one[v, u] = math.sin(a), -math.sin(a)
            turn = turn @ one
        whole = np.diag([values["scale", i] for i in range(3)]) @ turn
        return self.axes.T @ whole @ self.axes, np.array([values["move", i] for i in range(3)]) @ self.axes

    def apply(self, points, values):
        whole, move = self.matrix(values)
        return (points - self.centre) @ whole + self.centre + move


def axes_from(z, x=None):
    """Three axes with the third along z and the first as near to x as can be (X of the form when
    none is given, so a level face has the form's own axes)."""
    z = np.asarray(z, dtype=float)
    size = np.linalg.norm(z)
    if size < 1e-12:
        return np.eye(3)
    z = z / size
    for one in (x, (1.0, 0, 0), (0, 1.0, 0)):
        if one is None:
            continue
        one = np.asarray(one, dtype=float)
        flat = one - z * (one @ z)
        if np.linalg.norm(flat) > 1e-3 * max(np.linalg.norm(one), 1e-12):
            flat = flat / np.linalg.norm(flat)
            return np.array([flat, np.cross(z, flat), z])
    return np.eye(3)


def _area(places):
    """The normal of a face, as long as twice its area."""
    return np.cross(places, np.roll(places, -1, axis=0)).sum(0)


def entity_frame(cage, kind, one, places):
    """Frame of one picked thing on the surface: Z away from the body, X along an edge."""
    if kind == "faces":
        spots = places[list(cage.faces[one])]
        return Frame(spots.mean(0), axes_from(_area(spots - spots.mean(0))))
    if kind == "bodies":
        spots = places[sorted({p for f in one for p in cage.faces[f]})]
        return Frame((spots.min(0) + spots.max(0)) / 2)
    around = cage.around()
    at = [one] if kind == "points" else list(one)
    beside = {f for p in at for f in around[p]} if kind == "points" else set(cage.edges()[fc.edge(*one)])
    spots = places[at]
    normal = sum(_area(places[list(cage.faces[f])] - spots.mean(0)) for f in sorted(beside))
    return Frame(spots.mean(0), axes_from(normal, spots[1] - spots[0] if kind == "edges" else None))


def entities(picks):
    return [(kind, one) for kind in ("bodies", "faces", "edges", "points") for one in picks.get(kind, ())]


def frame(cage, picks, space, places=None, eye=None):
    """The manipulator's frame. places: where the cage's points are drawn. eye: the view's three axes
    (right, up, towards the eye)."""
    places = cage.points if places is None else places
    all_of = entities(picks)
    if not all_of:
        return None
    ours = [entity_frame(cage, kind, one, places) for kind, one in all_of]
    if len(ours) == 1:
        centre = ours[0].centre
    else:
        spots = places[form_pick.points_of(cage, picks)]
        centre = spots.mean(0)
    if space == WORLD:
        return Frame(centre)
    if space == VIEW:
        return Frame(centre, np.eye(3) if eye is None else eye)
    if len(ours) == 1:
        return ours[0]
    z = sum(f.axes[2] for f in ours)
    along = ours[0].axes[0] if all(k == "edges" for k, _o in all_of) else None
    return Frame(centre, axes_from(z, along) if np.linalg.norm(z) > 1e-6 else np.eye(3))


# ---------------------------------------------------------------- soft modification
def soft_weights(cage, moving, extent="Distance", reach=10.0, transition="Smooth"):
    """How much of the move each point takes (1: picked, 0: stays). Distance: along the cage's
    edges, mm; Face Count: faces away."""
    count = len(cage.points)
    far = np.full(count, np.inf)
    far[list(moving)] = 0.0
    edges = np.array(list(cage.edges()), dtype=np.int64).reshape(-1, 2)
    if extent == "Face Count":
        steps = min(int(reach), count)
        for _ in range(steps):  # (a point across a face counts as one face away)
            new = far.copy()
            for face in cage.faces:
                near = far[list(face)].min() + 1
                for p in face:
                    if near < new[p]:
                        new[p] = near
            far = new
        reach = float(int(reach) + 1)
    else:
        size = np.linalg.norm(cage.points[edges[:, 0]] - cage.points[edges[:, 1]], axis=1)
        for _ in range(count):
            new = far.copy()
            np.minimum.at(new, edges[:, 0], far[edges[:, 1]] + size)
            np.minimum.at(new, edges[:, 1], far[edges[:, 0]] + size)
            if np.array_equal(new, far):
                break
            far = new
    if reach <= 0:
        return (far == 0).astype(float)
    t = np.clip(1.0 - far / reach, 0.0, 1.0)
    if transition == "Smooth":
        return t * t * (3.0 - 2.0 * t)
    if transition == "Bulge":
        return np.sqrt(np.clip(1.0 - (1.0 - t) ** 2, 0.0, 1.0))
    return t


# ---------------------------------------------------------------- the transform
class Move:
    """Everything of a transform that does not change during a drag. points(values): the cage's
    points then."""

    def __init__(self, cage, picks, frame_, space=SELECTION, places=None, soft=None):
        self.whole, self.start = cage, cage.points
        self.moving = [p for p in form_pick.points_of(cage, picks) if p not in cage.frozen]
        self.frame = frame_
        if soft:
            self.weight = soft_weights(cage, self.moving, **soft)
        else:
            self.weight = np.zeros(len(cage.points))
            self.weight[self.moving] = 1.0
        self.weight[list(cage.frozen)] = 0.0
        self.sides = _sides(cage, self.moving)
        self.parts = None
        if space == LOCAL and len(entities(picks)) > 1:
            places = cage.points if places is None else places
            self.parts = [(entity_frame(cage, kind, one, places), form_pick.points_of(cage, {kind: [one]}))
                          for kind, one in entities(picks)]  # fmt: skip

    def points(self, values):
        at = np.nonzero(self.weight)[0]
        old, out = self.start[at], self.start.copy()
        if self.parts is None:
            new = self.frame.apply(old, values)
        else:  # (each thing about itself; a point of two things goes to the middle of both places)
            total, many = np.zeros_like(self.start), np.zeros(len(self.start))
            for one, points in self.parts:
                total[points] += one.apply(self.start[points], values)
                many[points] += 1
            held = many > 0
            shift = np.zeros_like(self.start)
            shift[held] = total[held] / many[held][:, None] - self.start[held]
            if not held[at].all():  # (soft: the points round about follow the nearest picked one)
                ours = np.nonzero(held)[0]
                for p in at[~held[at]]:
                    near = ours[np.argmin(((self.start[ours] - self.start[p]) ** 2).sum(1))]
                    shift[p] = shift[near]
            new = old + shift[at]
        out[at] = old + (new - old) * self.weight[at][:, None]
        for side, leader in self.sides:
            out = side.places(out, leader)
        return out

    def cage(self, values):
        """The cage then. Its symmetries' notes of which body they are for go along, else a body
        dragged past another one would be taken for that one."""
        moved = self.whole.copy(self.points(values))
        if not moved.symmetry:
            return moved
        from . import form_symmetry

        return form_symmetry.settled(self.whole, moved)


def _sides(cage, moving):
    """[(form_symmetry.Drag, the point that leads)] for each symmetry the moved points are in."""
    if not cage.symmetry:
        return []
    from . import form_symmetry

    out = []
    for cluster in form_symmetry.clusters(cage):
        mine = [p for p in moving if p in cluster.points]
        if mine:
            out.append((form_symmetry.Drag(cage, form_symmetry.Partners(cage, cluster)), mine[0]))
    return out


def partners(cage, picks):
    """What moves along on the other sides: {kind: [...]} without the picks themselves, and the edges
    on the mirrors: ({}, []) without a symmetry."""
    if not cage.symmetry:
        return {}, []
    from . import form_symmetry

    more, on = {}, []
    picks = {k: list(v) for k, v in picks.items() if k in form_pick.KINDS and v}
    for cluster in form_symmetry.clusters(cage):
        found = form_symmetry.Partners(cage, cluster)
        for kind, some in found.picks(picks).items():
            had = set(picks[kind])
            more[kind] = more.get(kind, []) + [one for one in some if one not in had]
        for g in range(1, len(found.moves)):
            if np.linalg.det(found.moves[g][:3, :3]) < 0:
                still = found.points[g] == np.arange(len(cage.points))
                on += [e for e in cage.edges() if still[e[0]] and still[e[1]]]
    return more, on


# ---------------------------------------------------------------- Alt + drag: new faces
def pull_out(cage, picks, keep_creases=False):
    """extrude, on every side of a symmetrical form."""
    if not cage.symmetry:
        return extrude(cage, picks, keep_creases)
    from . import form_symmetry

    made, after = form_symmetry.apply(lambda c, p, _n: extrude(c, p, keep_creases), cage, picks)
    return made, after or {}


def extrude(cage, picks, keep_creases=False):
    """(new cage, picks): the picked faces lifted off with new faces round them, or new faces on the
    picked rim edges; everything still lies where it was, so a drag pulls it out. The picks after it
    are the same faces, or the new outer edges. keep_creases: a crease beside the picks goes along
    (the edges out from its ends are creases too)."""
    faces = sorted(set(picks.get("faces", ())))
    rim = set(cage.rim())
    edges = [fc.edge(*e) for e in picks.get("edges", ())]
    if faces:
        return _lift(cage, faces, keep_creases)
    if edges:
        if any(e not in rim for e in edges):
            raise fc.FormError(tr("Only faces, or edges on an open rim, can be pulled into new faces."))
        return _hem(cage, edges, keep_creases)
    raise fc.FormError(tr("Pick faces, or edges on an open rim, to pull new faces out of."))


def _lift(cage, faces, keep_creases):
    sides = {}
    for f in faces:
        face = cage.faces[f]
        for i, a in enumerate(face):
            b = face[(i + 1) % len(face)]
            sides.setdefault(fc.edge(a, b), []).append((a, b))
    border = [ways[0] for e, ways in sides.items() if len(ways) == 1]
    if not border:
        raise fc.FormError(tr("The whole body is picked: there is nothing to pull it out of."))
    points = cage.points.tolist()
    top = {}  # (picked face, old point) -> its copy that goes along
    for p in sorted({p for way in border for p in way}):
        # (faces that meet at a corner only come away each on its own, else four walls would share an edge)
        for group in _fans_at(cage, p, faces):
            top.update({(f, p): len(points) for f in group})
            points.append(list(points[p]))
    new = list(cage.faces)
    for f in faces:
        new[f] = tuple(top.get((f, p), p) for p in cage.faces[f])
    owner = {fc.edge(a, cage.faces[f][(i + 1) % len(cage.faces[f])]): f
             for f in faces for i, a in enumerate(cage.faces[f])}  # fmt: skip
    up = lambda e: fc.edge(*(top.get((owner[e], p), p) for p in e))  # noqa: E731
    creases = set()
    flat = {fc.edge(a, b) for a, b in border}
    for e in cage.creases:
        if e in sides and e not in flat:
            creases.add(up(e))
        else:
            creases.add(e)
            if e in flat and keep_creases:
                creases.add(up(e))
    for a, b in border:
        f = owner[fc.edge(a, b)]
        new.append((a, b, top[f, b], top[f, a]))
    if keep_creases:
        for (_f, p), q in top.items():
            if any(p in e for e in cage.creases):
                creases.add(fc.edge(p, q))
    knots = dict(cage.knots)  # (the sides of the lifted faces count as much as they did)
    knots.update({up(e): k for e, k in cage.knots.items() if e in sides})
    out = fc.Cage(points, new, creases, cage.corners, cage.tees, cage.frozen, cage.symmetry, knots)
    return out, {"faces": faces, "edges": [], "points": []}


def _fans_at(cage, point, faces):
    """The picked faces at a point, as groups that hang together over edges between two of them."""
    left, there, out = {f for f in faces if point in cage.faces[f]}, cage.edges(), []
    while left:
        group, todo = set(), [min(left)]
        while todo:
            f = todo.pop()
            if f not in left:
                continue
            left.discard(f)
            group.add(f)
            face = cage.faces[f]
            k = face.index(point)
            for other in (face[k - 1], face[(k + 1) % len(face)]):
                todo += [g for g in there[fc.edge(point, other)] if g in left]
        out.append(sorted(group))
    return out


def _hem(cage, edges, keep_creases):
    points, new, top, after = cage.points.tolist(), list(cage.faces), {}, []
    creases = set(cage.creases)
    for e in edges:
        face = cage.faces[cage.edges()[e][0]]
        i = next(i for i in range(len(face)) if fc.edge(face[i], face[(i + 1) % len(face)]) == e)
        a, b = face[i], face[(i + 1) % len(face)]
        for p in (a, b):
            if p not in top:
                top[p] = len(points)
                points.append(list(points[p]))
        new.append((b, a, top[a], top[b]))
        after.append(fc.edge(top[a], top[b]))
    if keep_creases:
        creases |= {fc.edge(p, q) for p, q in top.items() if any(p in e for e in cage.creases)}
    out = fc.Cage(points, new, creases, cage.corners, cage.tees, cage.frozen, cage.symmetry,
                  cage.knots)  # fmt: skip
    return out, {"faces": [], "edges": after, "points": []}
