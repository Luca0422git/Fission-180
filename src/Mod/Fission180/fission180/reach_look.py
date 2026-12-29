# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does a solid reach into a body? Told from triangles, without OpenCASCADE's boolean.

Every typed value of an Extrude, a Pipe, a Hole asks of each body whether the new solid goes into it. The
kernel answered by cutting the two, body after body: on a big design the dialog of an Extrude waited
seconds for that alone. Here both are looked at along a grid of parallel rays
through their triangles, those the 3D view has already where it drew the body. The triangles only show
where the skins are, to within some room: they lie inside a round face and outside a hollow one, by more the
rougher the body was drawn. So only the clear cases are answered here. Surely in: what the two share is more
than was asked also when it is made smaller by that room on every side. Surely apart: their triangles stay
farther from each other than that room. All between (two that touch, a pin in its hole, a shallow cut) goes to
the kernel as before.

COUNTS: what was done (tests count it). Needs FreeCAD and numpy; no Qt."""

import math

import FreeCAD as App

from . import shape_checks

RAYS = 32  # along each side of the room both are in
TURNS = 4  # looks, each at the room round what the one before found
HELD = 0.7  # steady: so much of the volume must be left when it is made smaller by the room
SHARE, LEAST = 5e-3, 0.05  # the room a drawn body needs: of its diagonal, and at least so many mm
FINE = (0.003, 0.01)  # mm: how far the triangles of the new solid, made here, may lie off it ...
TIMES = 5.0  # ... and the room for that, so many times as much
PAIRS = 60000  # pairs of triangles looked at for that; more: the kernel
CLEAR = 0.02  # mm on top of what is measured
BULGE = shape_checks.BULGE
THIN = 0.1  # mm: a room thinner than this is a matter for the kernel (triangles are not that exact)
KEEP = 200  # shapes whose triangles are kept
COUNTS = {"met": 0, "apart": 0, "unsure": 0, "nets": 0}
_NETS = {}  # {(hashCode, own): _Net}, the oldest first
_SKIES = ((1, 2, 0), (2, 0, 1), (0, 1, 2))  # rays along x, y, z: (across, across, along), right handed


def forget():
    _NETS.clear()


class _Net:
    """The triangles of a shape where it stands, face by face as they are asked for."""

    def __init__(self, shape, own):
        import numpy as np

        self.shape = shape
        box = shape_checks.box(shape)
        sides = box.XLength, box.YLength, box.ZLength
        if own:  # (the new solid: its triangles are made here, on a copy, so how good they are is known)
            self.fine = min(max(min(sides) / 1000.0, FINE[0]), FINE[1])
            self.room = max(TIMES * self.fine, LEAST)
            shape = shape.copy(False)
        else:
            self.fine = max(1e-3, sum(sides) / 600.0)  # (the 3D view's)
            self.room = max(SHARE * box.DiagonalLength, LEAST)
        self.solid = shape
        self.faces = shape_checks.face_boxes(shape)
        self.boxes = np.array(
            [(b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax) for _face, b in self.faces], dtype=float
        ).reshape(-1, 6)
        # (a drawn face says the box of its triangles: the face itself may bulge out of it)
        self.bulge = BULGE * np.sqrt(((self.boxes[:, 3:] - self.boxes[:, :3]) ** 2).sum(1))
        self.whole = None  # all triangles, once most were wanted
        self.kept, self.off = {}, {}  # {face number: its triangles}, {face number: _off}

    def _face(self, i):
        found = self.kept.get(i)
        if found is None:
            import numpy as np

            from . import surface_analysis

            points, triangles = surface_analysis.drawn_mesh(self.faces[i][0], self.fine)
            points = np.array([(p.x, p.y, p.z) for p in points], dtype=float).reshape(-1, 3)
            found = self.kept[i] = points[np.array(triangles, dtype=int).reshape(-1, 3)]
            COUNTS["nets"] += 1
        return found

    def _off(self, i):
        """How far face i's triangles may lie off the face itself (mm), looked at in some of them."""
        found = self.off.get(i)
        if found is None:
            face = self.faces[i][0]
            if type(face.Surface).__name__ == "Plane":
                found = _off_its_edges(face, self._face(i), self.fine)
            else:
                found = _off_its_surface(face, self._face(i))
            self.off[i] = found = 1.5 * found
        return found

    def near(self, low, high):
        """(the triangles of the faces that come into the room low..high, the room they need)."""
        import numpy as np

        there = self._about(low, high, 0.0)
        there = [i for i in there if self._meets(i, low, high, self.need([i]))]
        if not len(there):
            return np.zeros((0, 3, 3)), self.room
        return np.concatenate([self._face(int(i)) for i in there]), self.need(there)

    def _about(self, low, high, room):
        """The numbers of the faces that may come into the room low..high, or as near to it as `room`."""
        import numpy as np

        b, more = self.boxes, np.maximum(self.bulge, room)[:, None]
        return ((b[:, :3] - more <= high) & (b[:, 3:] + more >= low)).all(1).nonzero()[0]

    def _meets(self, i, low, high, room):
        b = self.boxes[i]
        return bool(((b[:3] - room <= high) & (b[3:] + room >= low)).all())

    def need(self, faces):
        """The room these faces' triangles need: what a drawn body needs, or more where it was drawn rougher."""
        return max([self.room] + [2.0 * self._off(int(i)) + CLEAR for i in faces])

    def well_off(self, point):
        """Is this point surely farther from every face than the triangles can be wrong?"""
        for i in self._about(point, point, self.room):
            need = self.need([i])
            if self._meets(i, point, point, need) and not _farther(self._face(int(i)), point, need):
                return False
        return True

    def holds(self, point):
        """Is this point, well off every face, inside? By how often straight ways out of it cross the
        triangles, two of them agreeing; None: not clear."""
        import numpy as np

        told = []
        for u, v, w in _SKIES:
            t = self.above(point, point, u, v)
            x, y, z = t[:, :, u] - point[u], t[:, :, v] - point[v], t[:, :, w] - point[w]
            twice = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
            parts = np.stack(
                [
                    x[:, (k + 1) % 3] * y[:, (k + 2) % 3] - x[:, (k + 2) % 3] * y[:, (k + 1) % 3]
                    for k in range(3)
                ],
                1,
            )
            sign = np.sign(twice)[:, None]
            size = np.abs(twice)
            stands = size > 1e-12  # (one that stands upright is met only at the sides of its neighbours)
            on = (parts * sign > 1e-7 * size[:, None]).all(1) & stands
            by = (parts * sign >= -1e-7 * size[:, None]).all(1) & stands & ~on
            if by.any():
                continue  # (through the side of a triangle: another way)
            height = (parts[on] * z[on]).sum(1) / twice[on]
            told.append(int((height > 0).sum()) % 2 == 1)
            if len(told) == 2:
                return told[0] if told[0] == told[1] else None
        return None

    def above(self, low, high, u, v):
        """The triangles of the faces that rays through the room low..high (along the third axis) can meet."""
        import numpy as np

        b = self.boxes
        near = (b[:, u] <= high[u]) & (b[:, u + 3] >= low[u]) & (b[:, v] <= high[v]) & (b[:, v + 3] >= low[v])
        near = near.nonzero()[0]
        if self.whole is None and sum(int(i) not in self.kept for i in near) > MANY + len(self.faces) // 3:
            self.whole = self._read_whole()
        if self.whole is not None:
            return self.whole
        found = [self._face(int(i)) for i in near]
        return np.concatenate(found) if found else np.zeros((0, 3, 3))

    def _read_whole(self):
        """All its triangles at once: half the time of asking most faces for theirs."""
        import numpy as np

        for i, (face, _box) in enumerate(self.faces):
            try:
                there = face.getUVNodes()
            except Exception:
                there = None
            if not there:
                self._face(i)  # (makes them)
        points, triangles = self.solid.tessellate(1e9)  # (any tolerance: what is there)
        COUNTS["nets"] += 1
        points = np.array([(p.x, p.y, p.z) for p in points], dtype=float).reshape(-1, 3)
        return points[np.array(triangles, dtype=int).reshape(-1, 3)]


MANY = 12  # faces: more than this and a third of them asked for are read with all the others
LOOKS = 60  # places of a face looked at for how far off its triangles are ...
FEW = 12  # ... and of a free-form one, where each costs some ms


def _off_its_surface(face, triangles):
    """The most that the middles of a curved face's largest triangles, and of their longest sides, lie off it."""
    import numpy as np

    surface = face.Surface
    count = LOOKS if type(surface).__name__ in ("Cylinder", "Cone", "Sphere", "Toroid") else FEW
    sides = np.sqrt(((triangles - np.roll(triangles, -1, 1)) ** 2).sum(2))
    some = sides.max(1).argsort()[-(count // 2) :]
    first = sides[some].argmax(1)
    ends = triangles[some, first] + triangles[some, (first + 1) % 3]
    most = 0.0
    for x, y, z in np.concatenate([ends / 2.0, triangles[some].mean(1)]).tolist():
        middle = App.Vector(x, y, z)
        most = max(most, (surface.value(*surface.parameter(middle)) - middle).Length)
    return most


def _off_its_edges(face, triangles, fine):
    """The most that the outline of a flat face's triangles lies off its edges."""
    import numpy as np

    edges = face.Edges
    curves = [e.Curve for e in edges]
    if all(type(c).__name__ in ("Line", "LineSegment") for c in curves):
        return 0.0
    if len(edges) > LOOKS // 2:
        return fine
    corners = np.unique(np.round(triangles.reshape(-1, 3), 7), axis=0, return_inverse=True)
    places, number = corners[0], corners[1].reshape(-1, 3)
    sides = np.sort(np.concatenate([number[:, [0, 1]], number[:, [1, 2]], number[:, [2, 0]]]), axis=1)
    sides, often = np.unique(sides, axis=0, return_counts=True)
    sides = sides[often == 1]
    some = sides[np.unique(np.linspace(0, len(sides) - 1, LOOKS).astype(int))]
    most = 0.0
    for middle in places[some].mean(1):
        middle = App.Vector(*(float(k) for k in middle))
        most = max(most, min((c.value(c.parameter(middle)) - middle).Length for c in curves))
    return most


def _farther(triangles, point, least):
    """Is every triangle farther than `least` from the point?"""
    import numpy as np

    out = np.maximum(triangles.min(1) - point, point - triangles.max(1)).max(1)
    p = triangles[out <= least] - point  # (seen from the point)
    if not len(p):
        return True
    normal = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    size = (normal * normal).sum(1)
    within = np.ones(len(p), dtype=bool)
    nearest = np.full(len(p), np.inf)
    for k in range(3):
        a, b = p[:, k], p[:, (k + 1) % 3]
        way = b - a
        t = np.clip(-(a * way).sum(1) / np.maximum((way * way).sum(1), 1e-30), 0.0, 1.0)
        nearest = np.minimum(nearest, np.sqrt(((a + way * t[:, None]) ** 2).sum(1)))
        within &= (np.cross(way, -a) * normal).sum(1) >= 0.0
    flat = np.abs((p[:, 0] * normal).sum(1)) / np.sqrt(np.maximum(size, 1e-30))
    nearest = np.where(within & (size > 1e-20), flat, nearest)
    return bool((nearest > least).all())


def _net(shape, own=False):
    key = shape.hashCode(), own
    net = _NETS.get(key)
    if net is not None and net.shape.isSame(shape):
        return net
    _NETS.pop(key, None)
    while len(_NETS) >= KEEP:
        _NETS.pop(next(iter(_NETS)))
    net = _NETS[key] = _Net(shape, own)
    return net


def _crossings(triangles, start, cell, number, sky):
    """(ray numbers, heights, +1 where the ray enters the solid and -1 where it leaves it)."""
    import numpy as np

    u, v, w = sky
    x = (triangles[:, :, u] - start[0]) / cell[0]
    y = (triangles[:, :, v] - start[1]) / cell[1]
    z = triangles[:, :, w]
    i0 = np.clip(np.ceil(x.min(1)), 0, number).astype(int)
    i1 = np.clip(np.floor(x.max(1)), -1, number - 1).astype(int)
    j0 = np.clip(np.ceil(y.min(1)), 0, number).astype(int)
    j1 = np.clip(np.floor(y.max(1)), -1, number - 1).astype(int)
    wide = np.maximum(i1 - i0 + 1, 0)
    count = wide * np.maximum(j1 - j0 + 1, 0)
    used = count.nonzero()[0]
    which = np.repeat(used, count[used])  # every triangle with every ray of its box
    offset = np.arange(len(which)) - np.repeat(np.cumsum(count[used]) - count[used], count[used])
    i = i0[which] + offset % np.maximum(wide[which], 1)
    j = j0[which] + offset // np.maximum(wide[which], 1)
    x, y, z = x[which], y[which], z[which]
    twice = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    ok = np.abs(twice) > 1e-12  # (a triangle that stands upright)
    x, y, z, i, j, twice = x[ok], y[ok], z[ok], i[ok], j[ok], twice[ok]
    b = ((i - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (j - y[:, 0])) / twice
    c = ((x[:, 1] - x[:, 0]) * (j - y[:, 0]) - (i - x[:, 0]) * (y[:, 1] - y[:, 0])) / twice
    a = 1.0 - b - c
    hit = (a >= 0) & (b >= 0) & (c >= 0)
    height = a * z[:, 0] + b * z[:, 1] + c * z[:, 2]
    return (j * number + i)[hit], height[hit], np.where(twice[hit] > 0, -1, 1)


def _both(nets, low, high, sky):
    """(volume both share by the rays, the longest stretch in both of each ray: from and to, as
    grids with nothing where there is none, start, cell). A ray whose count does not close (a gap
    between two faces' triangles) counts as nothing."""
    import numpy as np

    u, v, _w = sky
    cell = ((high[u] - low[u]) / RAYS, (high[v] - low[v]) / RAYS)
    # (off the round numbers, where edges of drawn parts lie)
    start = (low[u] + 0.4819 * cell[0], low[v] + 0.5264 * cell[1])
    ray, height, side = [], [], []
    for net in nets:
        r, z, s = _crossings(net.above(low, high, u, v), start, cell, RAYS, sky)
        ray.append(r)
        height.append(z)
        side.append(s)
    first = np.concatenate([side[0], 0 * side[1]])
    second = np.concatenate([0 * side[0], side[1]])
    ray, height = np.concatenate(ray), np.concatenate(height)
    bottom, top = np.full(RAYS * RAYS, np.inf), np.full(RAYS * RAYS, -np.inf)
    if not len(ray):
        return 0.0, bottom, top, start, cell
    left = [np.bincount(ray, weights=k, minlength=RAYS * RAYS) for k in (first, second)]
    fine = (left[0] == 0) & (left[1] == 0)
    keep = fine[ray]
    ray, height, first, second = ray[keep], height[keep], first[keep], second[keep]
    if len(ray) < 2:
        return 0.0, bottom, top, start, cell
    order = np.lexsort((height, ray))
    ray, height = ray[order], height[order]
    # (every ray left closes, so the counts go on from one ray to the next at nothing)
    inside = (np.cumsum(first[order])[:-1] == 1) & (np.cumsum(second[order])[:-1] == 1) & (ray[1:] == ray[:-1])
    ray, a, b = ray[:-1][inside], height[:-1][inside], height[1:][inside]
    volume = float((b - a).sum()) * cell[0] * cell[1]
    longest = np.argsort(b - a)  # (the longest of a ray is written last)
    bottom[ray[longest]], top[ray[longest]] = a[longest], b[longest]
    return volume, bottom, top, start, cell


def _deep(bottom, top, cell, room):
    """(the volume of what the rays found in both, made smaller by `room` on every side, the middle of its
    thickest place as (i, j, height)): material both surely share, wherever the skins lie within that room."""
    import numpy as np

    around = [int(math.ceil(room / size)) for size in cell]
    if max(around) > RAYS // 3:
        return 0.0, None
    grids = []
    for grid, nothing, narrower in ((bottom, np.inf, np.max), (top, -np.inf, np.min)):
        grid = grid.reshape(RAYS, RAYS)
        for axis, count in ((1, around[0]), (0, around[1])):  # (the rays up to `count` off, on both sides)
            wide = np.pad(grid, [(count, count) if k == axis else (0, 0) for k in (0, 1)], constant_values=nothing)
            grid = narrower(np.lib.stride_tricks.sliding_window_view(wide, 2 * count + 1, axis=axis), axis=-1)
        grids.append(grid)
    under, over = grids
    with np.errstate(invalid="ignore"):
        long = over - under - 2.0 * room
    long[~(long > 0)] = 0.0
    volume = float(long.sum()) * cell[0] * cell[1]
    if volume <= 0.0:
        return 0.0, None
    j, i = np.unravel_index(int(long.argmax()), long.shape)
    return volume, (int(i), int(j), float(under[j, i] + over[j, i]) / 2.0)


def _spot(bottom, top):
    """(i, j) of the ray round which three by three share the longest stretch, else of the longest one."""
    import numpy as np

    volume, spot = _deep(bottom, top, (1.0, 1.0), 1e-9)
    if spot is not None:
        return spot[:2]
    best = int(np.argmax(top - bottom))
    return best % RAYS, best // RAYS


def shared(shape, tool, least, steady=False):
    """A volume (mm3) the new solid `tool` surely shares with the body `shape` at the least, where that is more than
    `least`; None: not sure (they may only touch, or be apart). steady: near all they share instead, where that is
    right to within HELD."""
    try:
        found = _shared(shape, tool, least, steady)
    except Exception:
        found = None
    COUNTS["unsure" if found is None else "met"] += 1
    return found


EASY = ("Part::GeomPlane", "Part::GeomCylinder", "Part::GeomCone", "Part::GeomSphere", "Part::GeomToroid")


def _easy(tool):
    """Are fine triangles of the new solid quickly made? Those of a free-form side take longer than
    the boolean, again for every value typed."""
    return all(face.Surface.TypeId in EASY for face, _box in shape_checks.face_boxes(tool))


def _shared(shape, tool, least, steady):
    import numpy as np

    room = [shape_checks.box(shape), shape_checks.box(tool)]
    low = np.array([max(getattr(b, k) for b in room) for k in ("XMin", "YMin", "ZMin")])
    high = np.array([min(getattr(b, k) for b in room) for k in ("XMax", "YMax", "ZMax")])
    if (high - low).min() < THIN or not _easy(tool):
        return None
    nets = _net(shape), _net(tool, True)
    need = max(net.room for net in nets)
    if (high - low).min() <= 2.0 * need:
        return None  # (not deep enough to be sure of anything)
    need = max(net.near(low, high)[1] for net in nets)
    sky = min(_SKIES, key=lambda one: high[one[2]] - low[one[2]])  # (along the shortest side: the most is seen)
    u, v, w = sky
    for _turn in range(TURNS):
        volume, bottom, top, start, cell = _both(nets, low, high, sky)
        hit = np.isfinite(bottom).nonzero()[0]
        if not len(hit):
            return None
        surely, spot = _deep(bottom, top, cell, need)
        if surely > least and (not steady or surely >= HELD * volume):
            point = np.zeros(3)
            point[u], point[v], point[w] = start[0] + spot[0] * cell[0], start[1] + spot[1] * cell[1], spot[2]
            # (and the triangles of both say so of that place looked at from other sides)
            if not all(net.well_off(point) and net.holds(point) for net in nets):
                return None
            return volume if steady else surely
        a, b = low.copy(), high.copy()
        if steady:  # (closer to all that the rays met)
            i, j = hit % RAYS, hit // RAYS
            around = (i.min() - 1, i.max() + 1), (j.min() - 1, j.max() + 1)
        else:  # (closer to where it is thickest: what a part of the room shows is shared as surely)
            half = 3.0 * need + 1.5 * least ** (1.0 / 3.0)
            around = [
                (k - max(1.5, half / size), k + max(1.5, half / size)) for k, size in zip(_spot(bottom, top), cell)
            ]
        for axis, at, size, (first, last) in zip((u, v), start, cell, around):
            a[axis], b[axis] = max(a[axis], at + first * size), min(b[axis], at + last * size)
        if (b - a).min() <= 2.0 * need or ((b - a) > 0.9 * (high - low)).all():
            return None  # (nothing more to see)
        low, high = a, b
    return None


def holds(shape, points, inside):
    """How many of `points` lie in the solid `shape`; inside(solid, point) is asked where that is not clear."""
    import numpy as np

    net = _net(shape)
    box = shape_checks.box(shape)
    count = 0
    for point in points:
        if not box.isInside(point):
            continue
        try:
            where = np.array(tuple(point))
            held = net.holds(where) if net.well_off(where) else None
        except Exception:
            held = None
        count += bool(inside(shape, point) if held is None else held)
    return count


def apart(shape, tool, inside):
    """True when `tool` surely neither shares anything with the body `shape` nor touches it: their triangles stay
    farther from each other than they can be wrong, and neither lies inside the other."""
    try:
        found = _apart(shape, tool, inside)
    except Exception:
        found = False
    COUNTS["apart"] += found
    return found


def _apart(shape, tool, inside):
    import numpy as np

    from . import overlap_look

    if not _easy(tool):
        return False
    room = [shape_checks.box(shape), shape_checks.box(tool)]
    low = np.array([max(getattr(b, k) for b in room) for k in ("XMin", "YMin", "ZMin")])
    high = np.array([min(getattr(b, k) for b in room) for k in ("XMax", "YMax", "ZMax")])
    nets = _net(shape), _net(tool, True)
    more = sum(net.near(low - net.room, high + net.room)[1] for net in nets)
    (a, need_a), (b, need_b) = (net.near(low - 2.0 * more, high + 2.0 * more) for net in nets)
    if len(a) and len(b) and not overlap_look._part_clear(a, b, need_a + need_b, [PAIRS]):
        return False
    # (their skins do not meet: apart, or one of them, or a piece of it, inside the other)
    for one, other, box, net in ((tool, shape, room[0], nets[0]), (shape, tool, room[1], nets[1])):
        for solid in one.Solids:
            point = solid.Vertexes[0].Point
            if not box.isInside(point):
                continue
            held = net.holds(np.array(tuple(point)))
            if held or (held is None and inside(other, point)):
                return False
    return True
