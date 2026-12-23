# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: which point, edge or face of the cage is under the mouse, in a box or in a lasso, and the
picks that grow out of others (loop, ring, grow, shrink). No Qt, no FreeCAD: numpy only.

Everything works on a Picture: what the view draws now (form_view makes one for each display mode),
so what is picked is what is seen."""

import numpy as np

from . import form_cage as fc

POINT_PX, EDGE_PX = 9.0, 7.0  # how near a click has to be (screen pixels)
KINDS = ("points", "edges", "faces")


class Picture:
    """points: (k, 3) places. tris: (t, 3) numbers of them. source: the cage's face each triangle is
    of. verts: for each of the cage's points the place it is drawn at. edges: the cage's edges, and
    chains: for each the row of places it is drawn along. hidden: faces that are not shown."""

    def __init__(self, points, tris, source, verts, edges, chains, hidden=(), cage=None):
        self.points = np.asarray(points, dtype=float)
        self.tris, self.source = np.asarray(tris, dtype=np.int64), np.asarray(source, dtype=np.int64)
        self.verts, self.edges = np.asarray(verts, dtype=np.int64), list(edges)
        starts, ends, owner = [], [], []
        for number, chain in enumerate(chains):
            starts += chain[:-1]
            ends += chain[1:]
            owner += [number] * (len(chain) - 1)
        self.segments = np.array([starts, ends], dtype=np.int64).reshape(2, -1).T
        self.owner = np.array(owner, dtype=np.int64)
        self.show_edge = np.ones(len(self.edges), dtype=bool)
        self.show_vert = np.ones(len(self.verts), dtype=bool)
        if hidden and cage is not None:
            hidden = set(hidden)
            self.tris, self.source = (a[~np.isin(self.source, list(hidden))]
                                      for a in (self.tris, self.source))  # fmt: skip
            seen = {i for f, face in enumerate(cage.faces) if f not in hidden for i in face}
            self.show_vert = np.array([i in seen for i in range(len(self.verts))], dtype=bool)
            self.show_edge = np.array([a in seen and b in seen for a, b in self.edges], dtype=bool)


class Camera:
    """matrix: Coin's (row vectors), width, height: the view's size in pixels; y goes up."""

    def __init__(self, matrix, width, height):
        self.matrix = np.asarray(matrix, dtype=float)
        self.width, self.height = float(width), float(height)

    def project(self, points):
        """(n, 3): x and y in pixels, and the depth (-1 near .. 1 far)."""
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        flat = np.c_[points, np.ones(len(points))] @ self.matrix
        w = np.where(np.abs(flat[:, 3]) < 1e-12, 1e-12, flat[:, 3])
        out = flat[:, :3] / w[:, None]
        out[:, 0] = (out[:, 0] + 1.0) * 0.5 * self.width
        out[:, 1] = (out[:, 1] + 1.0) * 0.5 * self.height
        return out


def _depths(screen, tris, xy):
    """(numbers of the triangles over pixel xy, how deep each is there)."""
    a, b, c = (screen[tris[:, i]] for i in range(3))
    x, y = xy
    low = np.minimum(np.minimum(a, b), c)
    high = np.maximum(np.maximum(a, b), c)
    near = np.nonzero((low[:, 0] <= x) & (high[:, 0] >= x) & (low[:, 1] <= y) & (high[:, 1] >= y))[0]
    if not len(near):
        return near, np.zeros(0)
    a, b, c = a[near], b[near], c[near]
    whole = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    whole = np.where(np.abs(whole) < 1e-12, np.inf, whole)
    u = ((x - a[:, 0]) * (c[:, 1] - a[:, 1]) - (y - a[:, 1]) * (c[:, 0] - a[:, 0])) / whole
    v = ((b[:, 0] - a[:, 0]) * (y - a[:, 1]) - (b[:, 1] - a[:, 1]) * (x - a[:, 0])) / whole
    inside = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & np.isfinite(whole)
    depth = a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2])
    return near[inside], depth[inside]


def _slack(screen):
    """How much deeper than the surface in front of it a line on that surface may seem."""
    if not len(screen):
        return 0.0
    return 0.02 * float(screen[:, 2].max() - screen[:, 2].min()) + 1e-6


def _from_segments(xy, a, b):
    """(distance of the pixel from each line piece, how far along it the nearest place is)."""
    way = b[:, :2] - a[:, :2]
    length2 = np.maximum((way**2).sum(1), 1e-12)
    t = np.clip(((xy[0] - a[:, 0]) * way[:, 0] + (xy[1] - a[:, 1]) * way[:, 1]) / length2, 0, 1)
    at = a[:, :2] + way * t[:, None]
    return np.hypot(at[:, 0] - xy[0], at[:, 1] - xy[1]), t


def at(picture, camera, xy, kinds=KINDS, scale=1.0, through=False):
    """(kind, number or edge) under the pixel, or None. A point counts before an edge and an edge
    before a face, as far as each kind is asked for. scale: device pixels in one screen pixel.
    through: also what the body itself hides."""
    screen = camera.project(picture.points)
    over, depth = _depths(screen, picture.tris, xy)
    front = float(depth.min()) if len(over) else np.inf
    limit = np.inf if through else front + _slack(screen)
    if "points" in kinds and len(picture.verts):
        p = screen[picture.verts]
        far = np.hypot(p[:, 0] - xy[0], p[:, 1] - xy[1])
        far = np.where(picture.show_vert & (p[:, 2] <= limit), far, np.inf)
        if far.min() <= POINT_PX * scale:
            near = np.nonzero(far <= far.min() + 1.0)[0]  # (of two in one place the nearer to the eye)
            return "points", int(near[np.argmin(p[near, 2])])
    if "edges" in kinds and len(picture.segments):
        a, b = screen[picture.segments[:, 0]], screen[picture.segments[:, 1]]
        far, t = _from_segments(xy, a, b)
        deep = a[:, 2] + (b[:, 2] - a[:, 2]) * t
        far = np.where(picture.show_edge[picture.owner] & (deep <= limit), far, np.inf)
        if far.min() <= EDGE_PX * scale:
            near = np.nonzero(far <= far.min() + 1.0)[0]
            return "edges", picture.edges[int(picture.owner[near[np.argmin(deep[near])]])]
    if "faces" in kinds and len(over):
        return "faces", int(picture.source[over[np.argmin(depth)]])
    return None


# ---------------------------------------------------------------- a box or a lasso
def _in_polygon(xy, polygon):
    x, y = xy[:, 0], xy[:, 1]
    inside = np.zeros(len(xy), dtype=bool)
    for (x0, y0), (x1, y1) in zip(polygon, np.roll(polygon, -1, axis=0)):
        cross = (y0 > y) != (y1 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            inside ^= cross & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
    return inside


def _cross_polygon(a, b, polygon):
    """Whether each line piece a-b crosses the polygon's outline."""
    out = np.zeros(len(a), dtype=bool)
    for c, d in zip(polygon, np.roll(polygon, -1, axis=0)):
        def side(p, q, r):
            return (q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (
                q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0])  # fmt: skip

        out |= ((side(a, b, c) > 0) != (side(a, b, d) > 0)) & ((side(c, d, a) > 0) != (side(c, d, b) > 0))
    return out


def _seen(screen, tris, places):
    """Which of the places (pixels with their depth) nothing in front hides."""
    slack, out = _slack(screen), np.ones(len(places), dtype=bool)
    for i, (x, y, z) in enumerate(places):
        _over, depth = _depths(screen, tris, (x, y))
        out[i] = not len(depth) or z <= depth.min() + slack
    return out


def inside(picture, camera, polygon, crossing=False, kinds=KINDS, through=False):
    """{kind: [...]} : what lies in the polygon (pixels) whole, or, crossing, at least in part.
    Without `through` only what is seen from here."""
    screen, polygon = camera.project(picture.points), np.asarray(polygon, dtype=float)
    isin = _in_polygon(screen, polygon)
    out = {}
    if "points" in kinds:
        found = np.nonzero(isin[picture.verts] & picture.show_vert)[0]
        if not through and len(found):
            found = found[_seen(screen, picture.tris, screen[picture.verts[found]])]
        out["points"] = [int(i) for i in found]
    if "edges" in kinds:
        a, b = picture.segments[:, 0], picture.segments[:, 1]
        count = len(picture.edges)
        if crossing:
            touched = isin[a] | isin[b] | _cross_polygon(screen[a], screen[b], polygon)
            taken = np.bincount(picture.owner, touched, count) > 0
        else:
            taken = np.bincount(picture.owner, ~(isin[a] & isin[b]), count) == 0
        found = np.nonzero(taken & picture.show_edge)[0]
        if not through and len(found):
            first = np.searchsorted(picture.owner, found)
            last = np.searchsorted(picture.owner, found, side="right")
            middle = (first + last) // 2
            place = screen[np.where(last - first > 1, picture.segments[middle, 0],
                                    picture.segments[first, 0])]  # fmt: skip
            single = last - first == 1
            place[single] = (place[single] + screen[picture.segments[first[single], 1]]) / 2
            found = found[_seen(screen, picture.tris, place)]
        out["edges"] = [picture.edges[int(i)] for i in found]
    if "faces" in kinds and len(picture.tris):
        count = int(picture.source.max()) + 1
        a, b, c = picture.tris.T
        there = np.bincount(picture.source, minlength=count) > 0
        if crossing:
            touched = isin[a] | isin[b] | isin[c]
            for p, q in ((a, b), (b, c), (c, a)):
                touched |= _cross_polygon(screen[p], screen[q], polygon)
            for corner in polygon[:1]:  # (a small box wholly inside one face)
                touched[_depths(screen, picture.tris, corner)[0]] = True
            taken = np.bincount(picture.source, touched, count) > 0
        else:
            taken = (np.bincount(picture.source, ~(isin[a] & isin[b] & isin[c]), count) == 0) & there
        found = np.nonzero(taken)[0]
        if not through and len(found):
            middle = (screen[a] + screen[b] + screen[c]) / 3
            many = np.maximum(np.bincount(picture.source, minlength=count), 1)
            whole = np.stack([np.bincount(picture.source, middle[:, d], count) / many
                              for d in range(3)], 1)  # fmt: skip
            found = found[_seen(screen, picture.tris, whole[found])]
        out["faces"] = [int(i) for i in found]
    elif "faces" in kinds:
        out["faces"] = []
    return out


# ---------------------------------------------------------------- picks out of picks
def _next_edge(cage, came, point, edges, joined, around):
    """The edge that goes on straight from edge `came` through `point`, or None."""
    others = [fc.edge(point, q) for q in joined[point] if fc.edge(point, q) != came]
    if len(edges[came]) == 1:  # along a rim
        rim = [e for e in others if len(edges[e]) == 1]
        return rim[0] if len(rim) == 1 else None
    if len(joined[point]) != 4 or len(around[point]) != 4:
        return None  # (a star point, a rim, the end of a line)
    beside = set(edges[came])
    ahead = [e for e in others if not beside & set(edges[e])]
    return ahead[0] if len(ahead) == 1 else None


def loop(cage, start):
    """The edges in one line with `start`, in order; a closed loop comes back to it."""
    start = fc.edge(*start)
    edges, joined, around = cage.edges(), cage.neighbours(), cage.around()
    if start not in edges:
        return []
    ways = []
    for point in (start[1], start[0]):
        found, e, p = [], start, point
        while True:
            e = _next_edge(cage, e, p, edges, joined, around)
            if e is None or e in found:
                break
            if e == start:
                return [start] + found
            found.append(e)
            p = e[0] if e[1] == p else e[1]
        ways.append(found)
    return ways[1][::-1] + [start] + ways[0]


def loop_grow(cage, start):
    """The edge and the next one in its line at each end."""
    start = fc.edge(*start)
    edges, joined, around = cage.edges(), cage.neighbours(), cage.around()
    if start not in edges:
        return []
    beside = [_next_edge(cage, start, p, edges, joined, around) for p in start]
    return [start] + [e for e in beside if e is not None]


def face_row(cage, first, second):
    """The faces in one row with two that lie side by side, across four-cornered faces; [] when
    they do not."""
    shared = [e for e, on in cage.edges().items() if first in on and second in on]
    if first == second or not shared:
        return []
    across = set(ring(cage, shared[0]))
    row = []
    for n in sorted({f for e in across for f in cage.edges()[e]}):
        face = cage.faces[n]
        sides = [fc.edge(a, face[(i + 1) % len(face)]) in across for i, a in enumerate(face)]
        if len(face) == 4 and (sides[0] and sides[2] or sides[1] and sides[3]):
            row.append(n)
    return row if first in row and second in row else []


def ring(cage, start):
    """The edges beside each other across four-cornered faces, from `start` both ways."""
    start = fc.edge(*start)
    edges = cage.edges()
    if start not in edges:
        return []
    ways = []
    for first in edges[start][:2]:
        found, e, f = [], start, first
        while True:
            face = cage.faces[f]
            if len(face) != 4:
                break
            i = next(i for i in range(4) if fc.edge(face[i], face[(i + 1) % 4]) == e)
            e = fc.edge(face[(i + 2) % 4], face[(i + 3) % 4])
            if e == start:
                return [start] + found
            if e in found:
                break
            found.append(e)
            on = [g for g in edges[e] if g != f]
            if not on:
                break
            f = on[0]
        ways.append(found)
    ways += [[]] * (2 - len(ways))
    return ways[1][::-1] + [start] + ways[0]


def _edges_at(cage):
    found = {}
    for e in cage.edges():
        for p in e:
            found.setdefault(p, []).append(e)
    return found


def grow(cage, picks):
    """Everything that touches what is picked, of the same kinds, too."""
    around, at_point = cage.around(), _edges_at(cage)
    faces = {g for f in picks.get("faces", ()) for p in cage.faces[f] for g in around[p]}
    edges = {e for one in picks.get("edges", ()) for p in one for e in at_point.get(p, ())}
    joined = cage.neighbours()
    points = {q for p in picks.get("points", ()) for q in joined[p] | {p}}
    return {"points": sorted(points), "edges": sorted(edges), "faces": sorted(faces)}


def shrink(cage, picks):
    """Without the outermost of what is picked."""
    around, at_point, joined = cage.around(), _edges_at(cage), cage.neighbours()
    faces, edges = set(picks.get("faces", ())), {fc.edge(*e) for e in picks.get("edges", ())}
    points = set(picks.get("points", ()))
    return {
        "faces": sorted(f for f in faces if all(g in faces for p in cage.faces[f] for g in around[p])),
        "edges": sorted(e for e in edges
                        if any(all(q in edges for q in at_point[p]) for p in e)
                        or all(sum(q in edges for q in at_point[p]) > 1 for p in e)),
        "points": sorted(p for p in points if joined[p] <= points),
    }  # fmt: skip


def invert(cage, picks, kinds, hidden=()):
    """What is not picked, of the kinds that are (all of `kinds` when nothing is)."""
    used = [k for k in KINDS if picks.get(k)] or [k for k in kinds if k in KINDS]
    hidden, out = set(hidden), {k: [] for k in KINDS}
    seen = {p for f, face in enumerate(cage.faces) if f not in hidden for p in face}
    if "faces" in used:
        out["faces"] = [f for f in range(len(cage.faces))
                        if f not in hidden and f not in set(picks.get("faces", ()))]  # fmt: skip
    if "edges" in used:
        had = {fc.edge(*e) for e in picks.get("edges", ())}
        out["edges"] = [e for e in cage.edges() if e not in had and e[0] in seen and e[1] in seen]
    if "points" in used:
        out["points"] = sorted(seen - set(picks.get("points", ())))
    return out


def after(cage, picks, back=False):
    """Select Next: the pick moves one on, along its loop (an edge: to the next one of its ring; a
    face: to the neighbour across; a point: along the line it lies on)."""
    out = {k: [] for k in KINDS}
    edges = cage.edges()
    for e in picks.get("edges", ()):
        row = ring(cage, e)
        i = row.index(fc.edge(*e)) + (-1 if back else 1)
        out["edges"].append(row[i % len(row)])
    faces = picks.get("faces", ())
    if faces:
        face, last = cage.faces[faces[-1]], faces[-1]
        side = fc.edge(face[0], face[1]) if back else fc.edge(face[2 % len(face)], face[3 % len(face)])
        out["faces"] = [g for g in edges.get(side, ()) if g != last] or [last]
    points = picks.get("points", ())
    if points:
        near = sorted(cage.neighbours()[points[-1]])
        out["points"] = [near[0] if back else near[-1]]
    return out


def points_of(cage, picks):
    """The cage's points that what is picked stands on (what a drag moves)."""
    found = set(picks.get("points", ()))
    found.update(p for e in picks.get("edges", ()) for p in e)
    found.update(p for f in picks.get("faces", ()) for p in cage.faces[f])
    found.update(p for body in picks.get("bodies", ()) for f in body for p in cage.faces[f])
    return sorted(found)
