# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a round cutter leaves, for the smooth body of a milled outcome, and one outline all through, for a cut one (NumPy and
SciPy only, but for Outline.exact).

The optimizer keeps the tool's ways free on its cubes. Smoothing the surface and moving it for the volume then close
corners and narrow slots again, and an avoided body with square corners cannot be cut round by a round tool at all. So the
rule is kept once more on the depth field (voxel_body_core: how deep each cube's middle lies in the material, in cubes),
each time before the surface is taken from it:

- the avoided bodies are carved out as a cutter can: 0.3 of its radius wider, with round corners (a corner of the body is
  then just touched by the tool: r (1 - 1 / sqrt 2)); what is narrower than the tool gets one tool's width;
- what no tool reaches from any way is filled: seen from the tool, all behind material (its shadow), and in each layer
  the closing of that with the cutter's disc.

Distances in a layer are measured on a grid some times finer, from the depth itself, so a corner is right to a fraction
of a cube."""

import math

import numpy as np

SIDES = {"+x": (0, 1), "-x": (0, -1), "+y": (1, 1), "-y": (1, -1), "+z": (2, 1), "-z": (2, -1)}
ROUND = 1.0 - 1.0 / math.sqrt(2.0)  # of the radius: so much wider, a square corner is cut clear
CELLS = 12.0  # of the finer grid in the cutter's radius
FAR = 1e3
COLLAR, FULL, REACH = 0.6, 1.5, 2.5  # cubes: how thick what lies round a kept body is where something grew on it, how far that goes on, and in what length it then runs out
ROUNDED = 3.0  # cubes: the radius (it comes out nearer 2.5) in the corner between a kept body and what grew on it
SPARE = 0.2  # cubes: the rule is kept for a cutter with so much more radius; making facets of the surface takes about that


def _way(way):
    """(axis, sign): where the tool stands."""
    if isinstance(way, str):
        return SIDES[way]
    axis = int(np.argmax(np.abs(way)))
    return axis, 1 if way[axis] > 0 else -1


def _reach(depth):
    """How far each cell of a layer is from the material (depth > 0), measured to its surface: negative inside."""
    from scipy import ndimage

    inside = depth > 0
    if not inside.any():
        return np.full(depth.shape, FAR)
    far, at = ndimage.distance_transform_edt(~inside, return_indices=True)
    return np.where(inside, -np.abs(depth), np.maximum(far - np.minimum(depth[tuple(at)], 1.0), 0.0))


def _grow(depth, by):
    """The layer's material (depth > 0) wider by `by` cells."""
    return by - _reach(depth)


def _shrink(depth, by):
    return _reach(-depth) - by


def _mean(layer, k):
    """The layer on cells k times as big."""
    return layer.reshape(layer.shape[0] // k, k, layer.shape[1] // k, k).mean(axis=(1, 3))


def blended(depth, held):
    """joined's field alone."""
    return joined(depth, held)[0]


def joined(depth, held):
    """The depth field with the corner between a kept body and what grew on it rounded out, by ROUNDED cubes: a sharp inner
    corner is where a part breaks first, and where the check finds a stress that has no end. Returns (field, the cubes round the seam where the surface runs out on the kept body's faces, or None)."""
    if held is None or not (np.asarray(held) > 0.5).any():
        return depth, None
    from scipy import ndimage

    k = 2 if depth.size < 400000 else 1

    def closed(solid):
        """(rounded out, as it was): both as distances to the surface."""
        fine = ndimage.zoom(solid, k, order=1, mode="nearest", grid_mode=True) * k if k > 1 else solid
        both = _shrink(_grow(fine, ROUNDED * k), ROUNDED * k), _grow(fine, 0.0)
        if k == 1:
            return both
        size = [n for one in solid.shape for n in (one, k)]
        return [f.reshape(size).mean(axis=(1, 3, 5)) / k for f in both]

    inside, own = np.asarray(held) > 0.5, _held_depth(held)
    collar, zone = _collar(depth, inside, own)
    depth = np.where(zone, np.where(inside, collar, np.maximum(depth, collar)), depth)
    out, before = closed(np.where(inside, own, np.maximum(depth, own)))
    alone, bodies = closed(own)
    near = ndimage.distance_transform_edt(~inside) <= ROUNDED + 1.0
    # (a corner or a gap that the kept bodies have themselves stays)
    some = near & ~inside & (out > before + 0.1) & (alone <= bodies + 0.1)
    return _carried_in(np.where(some, np.maximum(depth, out), depth), inside), zone


def _collar(depth, inside, own):
    """The kept body a little thicker where something grew on it, COLLAR cubes, running out to nothing a few cubes further along its
    faces. Without it a rib as wide as the body ended a hair beside the body's own edge and left a groove along that edge: the highest
    stress of the whole part lay there, up to four times what the rib had (2026-12-24). Returns (the body with it as a field, the cubes where that
    counts: until its surface lies a little inside the body)."""
    from scipy import ndimage

    grew = (depth > 0.0) & ~inside & (ndimage.distance_transform_edt(~inside) <= 1.5)
    if not grew.any():
        return depth, np.zeros(depth.shape, bool)
    more = COLLAR * (1.0 - np.maximum(ndimage.distance_transform_edt(~grew) - FULL, 0.0) / REACH)
    return _grow(own, 0.0) + more, more > np.where(inside, -0.3, -0.7)


def _carried_in(depth, inside):
    """What grew on a kept body goes on into it, two cubes deep, the way it runs outside: where its surface stepped back at the body's
    own face it left an undercut along the whole seam, and the highest stress of the part there (2026-12-24)."""
    out = depth.copy()
    for axis in range(depth.ndim):
        for way in (1, -1):  # (the cube beside, on the outside, and the one after it)
            one, two = np.roll(depth, way, axis=axis), np.roll(depth, 2 * way, axis=axis)
            free, free2 = ~np.roll(inside, way, axis=axis), ~np.roll(inside, 2 * way, axis=axis)
            wider = one + np.where(free2, np.clip(one - two, 0.0, 1.0), 0.0)
            first = inside & free
            out = np.where(first, np.maximum(out, wider), out)
            second = inside & np.roll(first, way, axis=axis)
            out = np.where(second, np.maximum(out, np.roll(wider, way, axis=axis)), out)
    return out


def _held_depth(held):
    """The kept bodies as a depth field: right at their faces, 1 farther in."""
    deep = np.asarray(held) >= 0.98
    for axis in range(deep.ndim):
        for way in (1, -1):
            deep = deep & (np.roll(held, way, axis=axis) >= 0.98)
    return np.where(deep, 1.0, np.where(held > 0.02, held - 0.5, -FAR))


def bare(depth, held, zone=None):
    """The depth field with the surface a little inside a kept body wherever nothing grows on it. Smoothing and moving the
    surface for the volume else lay a skin on the body's own faces, half a cube thick at most, with shadows of its own; the
    body itself is put in exactly in the end. zone: the cubes that stay as they are."""
    if held is None:
        return depth
    inside = np.asarray(held) > 0.5
    least = np.full(depth.shape, FAR)
    for axis in range(depth.ndim):
        for way in (1, -1):
            beside = np.roll(np.where(inside, FAR, np.abs(np.minimum(depth, 0.0)) + np.where(depth > 0, FAR, 0.0)), way, axis=axis)
            least = np.minimum(least, beside)
    some = inside & (least < 0.5 * FAR)
    return np.where(some if zone is None else some & ~zone, np.minimum(depth, 0.25 * least), depth)


class Outline:
    """Cutting: every layer across `along` ("x", "y", "z") has the same outline. The mean of the layers' depth is taken for all of
    them, without the places inside kept bodies, where the depth is only guessed.
    avoid: [(points, triangles)] closed bodies that stay free: what one takes anywhere in the sheet stays free all through."""

    def __init__(self, along, avoid=()):
        self.axis = "xyz".index(along)
        self.avoid = [(np.asarray(p, float), np.asarray(t, np.int64)) for p, t in avoid]
        self._free = None

    def __getstate__(self):
        return dict(self.__dict__, _free=None)

    def free(self, grid, pad):
        """How deep each column lies in what stays free (cubes), or None."""
        from . import voxelize_core

        if not self.avoid:
            return None
        key = (tuple(grid.shape), float(grid.step), pad)
        if self._free is None or self._free[0] != key:
            share = np.zeros(grid.shape)
            for points, triangles in self.avoid:
                share = np.maximum(share, voxelize_core.fill(grid, points, triangles))
            self._free = (key, np.pad(share, pad))
        return self._free[1]

    def apply(self, depth, grid, pad, held=None):
        layers = np.moveaxis(np.clip(blended(np.asarray(depth, float), held), -3.0, 3.0), self.axis, 0)
        count = np.ones(layers.shape)
        if held is not None:
            count = np.where(np.moveaxis(np.asarray(held), self.axis, 0) > 0.5, 1e-6, 1.0)  # (kept all through: any will do)
        inner = slice(pad, layers.shape[0] - pad)
        one = (layers[inner] * count[inner]).sum(axis=0) / count[inner].sum(axis=0)
        free = self.free(grid, pad)
        if free is not None:
            free = np.where(np.asarray(held) > 0.5, 0.0, free) if held is not None else free
            flat = np.moveaxis(free, self.axis, 0).max(axis=0)
            if (flat > 0.02).any():
                one = np.minimum(one, -_grow(np.where(flat > 0.02, flat - 0.5, -FAR), 0.2))
        return np.moveaxis(np.broadcast_to(one, layers.shape), 0, self.axis).copy()

    def exact(self, made):
        """What voxel_solid.solid made, as a plate cut along one smooth line all through, in place of flat facets that lean a
        little; None where that gives no sound solid. FreeCAD only."""
        import FreeCAD as App
        import Part

        from . import voxel_solid

        work, want = made.work, made.facts["volume"]
        points, triangles = work.free
        middle = 0.5 * made.work.grid.shape[self.axis] + 0.137  # (beside every cube's middle and side)
        lines = [work.in_mm(line) for line in sliced(points, triangles, self.axis, middle)]
        if not lines:
            return None
        box = made.original.BoundBox
        low, high = ((box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax))[self.axis]
        way = [0.0] * 3
        way[self.axis] = high - low + 4.0 * work.step
        flat = [a for a in range(3) if a != self.axis]

        def corner(q):
            at = [low - 2.0 * work.step] * 3
            at[flat[0]], at[flat[1]] = float(q[0]), float(q[1])
            return App.Vector(*at)

        def plate(rings):
            wires = []
            for ring in rings:
                edges = []
                for a, middle, b in arcs(ring, 0.08 * work.step):  # (so close they stay to the line)
                    a, b = corner(a), corner(b)
                    edges.append((Part.LineSegment(a, b) if middle is None else Part.Arc(a, corner(middle), b)).toShape())
                if edges:
                    wires.append(Part.Wire(edges))
            face = Part.makeFace(wires, "Part::FaceMakerBullseye")
            return voxel_solid._common(face.extrude(App.Vector(*way)), made.original, made.volumes, made.facts["pieces"])

        rings, best = [evenly(line[:, flat], 0.5 * work.step) for line in lines], None
        for turn in range(12):
            try:
                out = plate(rings)
                words, places = voxel_solid._looked_at(out, work.step)
            except Exception:  # (a line that crosses itself, or a cut OpenCASCADE gives up on)
                out, words, places = None, "", []
            sound = out is not None and (places or not words) and abs(out.Volume / want - 1.0) < 0.02
            if sound and (best is None or (words != "", len(places)) < (best[1] != "", len(best[2]))):
                best = out, words, places, rings
            if best is None:  # (all of it a little to one side)
                rings = [shifted(ring, ring, 0.04 * work.step * (1 if turn % 2 else -1) * (turn + 1), FAR) for ring in rings]
                continue
            if not best[1]:
                break
            # where the line nearly runs along a face or past an edge, the cut leaves a strip: there it goes a little aside
            spots = np.array(best[2], float)[:, flat]
            by = 0.05 * work.step * (turn // 2 + 1) * (1 if turn % 2 else -1)
            rings = [shifted(ring, spots, by, 2.0 * work.step) for ring in best[3]]
        return best[0] if best else None


def shifted(ring, spots, by, around):
    """A closed line in a plane moved aside by `by` near the spots, less and less up to `around` from them."""
    if not len(ring):
        return ring
    far = np.min(np.linalg.norm(ring[:, None] - np.asarray(spots)[None], axis=2), axis=1)
    along = np.roll(ring, -2, axis=0) - np.roll(ring, 2, axis=0)
    aside = np.stack([along[:, 1], -along[:, 0]], axis=1) / np.maximum(np.linalg.norm(along, axis=1), 1e-12)[:, None]
    return ring + (by * np.clip(1.5 - 1.5 * far / around, 0.0, 1.0))[:, None] * aside


def sliced(points, triangles, axis, at):
    """The closed lines [(n, 3) points] in which a closed mesh meets the plane x[axis] = at."""
    points, triangles = np.asarray(points, float), np.asarray(triangles, np.int64)
    side = points[:, axis] > at
    onward = {}
    for t in triangles[side[triangles].any(axis=1) & ~side[triangles].all(axis=1)]:
        cut = [(a, b) for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])) if side[a] != side[b]]
        cut.sort(key=lambda ab: side[ab[0]])  # (in by the edge that goes up, out by the one that comes down)
        onward[tuple(sorted(cut[0]))] = tuple(sorted(cut[1]))
    out = []
    while onward:
        first, now = next(iter(onward.items()))
        del onward[first]
        line = [first]
        while now != first and now in onward:
            line.append(now)
            now = onward.pop(now)
        a, b = points[[e[0] for e in line]], points[[e[1] for e in line]]
        share = (at - a[:, axis]) / (b[:, axis] - a[:, axis])
        out.append(a + share[:, None] * (b - a))
    return out


def evenly(line, apart):
    """A closed line (n, 2 or 3) with about so much between its points; none for a crumb of less than twelve of them."""
    line = np.asarray(line, float)
    around = np.vstack([line, line[:1]])
    way = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(around, axis=0), axis=1))])
    many = int(round(way[-1] / apart))
    if many < 12:
        return line[:0]
    at = np.arange(many) * way[-1] / many
    return np.stack([np.interp(at, way, around[:, i]) for i in range(line.shape[1])], axis=1)


def arcs(ring, near):
    """A closed line in a plane (n, 2) as arcs and straight pieces that run into one another without a corner, within `near`
    of its points: [(from, a point on the arc or None when it is straight, to)]. Each piece goes as far as it may."""
    n = len(ring)
    if n < 12:
        return []
    ring = 0.25 * np.roll(ring, 1, axis=0) + 0.5 * ring + 0.25 * np.roll(ring, -1, axis=0)
    along = np.roll(ring, -2, axis=0) - np.roll(ring, 2, axis=0)
    along = along / np.maximum(np.linalg.norm(along, axis=1), 1e-12)[:, None]
    out, i = [], 0
    while i < n:
        best, far, step = None, i, 2
        while step:
            j = min(far + step, n) if best else min(i + step, n)
            pair = _two_arcs(ring[i], along[i], ring[j % n], along[j % n])
            if pair and _off(pair, ring[np.arange(i + 1, j) % n]) <= near and j - i <= n // 3:
                best, far, step = pair, j, 0 if j == n else 2 * step
            elif best or step > 1:
                step //= 2
            else:  # (two neighbours: as they are)
                best, far, step = [(ring[i], None, ring[j % n])], j, 0
        out += best
        i = far
    return out


def _two_arcs(p, u, q, v):
    """Two arcs from p (going along u) to q (going along v) that meet without a corner, or None."""
    way, both, bend = q - p, u + v, 2.0 * (1.0 - float(u @ v))
    if bend < 1e-9:
        if float(way @ v) <= 0:
            return None
        d = float(way @ way) / (4.0 * float(way @ v))
    else:
        d = (-float(way @ both) + math.sqrt(float(way @ both) ** 2 + bend * float(way @ way))) / bend
    if not 0.0 < d < 2.0 * float(np.linalg.norm(way)) + 1e-12:
        return None
    joint = 0.5 * (p + q + d * (u - v))
    return [(p, _between(p, u, joint), joint), (joint, _between(q, -v, joint), q)]


def _between(p, u, q):
    """The middle of the arc that leaves p along u and ends in q; None when it is straight."""
    chord = q - p
    length = max(float(np.linalg.norm(chord)), 1e-12)
    aside = u - float(u @ chord) / length**2 * chord
    height = 0.5 * length * math.tan(0.5 * math.atan2(float(np.linalg.norm(aside)), float(u @ chord) / length))
    if height < 1e-4 * length:
        return None
    return p + 0.5 * chord + aside / np.linalg.norm(aside) * height


def _off(pieces, points):
    """The farthest of the points from the pieces (they lie beside them, not past their ends)."""
    if not len(points):
        return 0.0
    least = np.full(len(points), np.inf)
    for a, middle, b in pieces:
        if middle is None:
            way = b - a
            share = np.clip((points - a) @ way / max(float(way @ way), 1e-300), 0.0, 1.0)
            off = np.linalg.norm(points - a - share[:, None] * way, axis=1)
        else:
            chord = 0.5 * (a + b)
            high = middle - chord
            height = float(np.linalg.norm(high))
            radius = (0.25 * float((b - a) @ (b - a)) + height**2) / (2.0 * height)
            off = abs(np.linalg.norm(points - (middle - high / height * radius), axis=1) - radius)
        least = np.minimum(least, off)
    return float(least.max())


class Rule:
    """ways: "+z" ... where the tool stands; tool: its diameter in mm; depth: how far it reaches into the part (mm) or None;
    avoid: [(points, triangles)] closed bodies that stay free and are cut round. It can be pickled."""

    def __init__(self, ways, tool, depth=None, avoid=()):
        self.ways = [_way(w) for w in ways]
        self.tool, self.reach = float(tool or 0.0), depth
        self.avoid = [(np.asarray(p, float), np.asarray(t, np.int64)) for p, t in avoid]
        self._free = None

    def __getstate__(self):
        return dict(self.__dict__, _free=None)

    def _radius(self, step):
        """The cutter's, in cubes, with something to spare."""
        return 0.5 * self.tool / step + SPARE if self.tool else 0.0

    def _finer(self, grid):
        radius = self._radius(grid.step)
        return min(max(int(math.ceil(CELLS / max(radius, 1e-9))), 1), 6) if radius > 0.05 else 1

    def free(self, grid, pad=0):
        """What the avoided bodies need as air, as a depth field (cubes) on the padded grid, or None."""
        if not self.avoid:
            return None
        key = (tuple(grid.shape), float(grid.step), pad)
        if self._free is None or self._free[0] != key:
            self._free = (key, self._carved(grid, pad))
        return self._free[1]

    def _carved(self, grid, pad):
        from . import voxel_core, voxelize_core

        k = self._finer(grid)
        shape = [n + 2 * pad for n in grid.shape]
        fine = voxel_core.Grid([o - pad * grid.step for o in grid.origin], grid.step / k, [n * k for n in shape])
        radius = k * self._radius(grid.step)
        out = np.full(shape, -FAR)
        for points, triangles in self.avoid:
            body = voxelize_core.fill(fine, points, triangles)
            for axis in sorted({a for a, _s in self.ways}):
                layers = np.moveaxis(body, axis, 0)
                layers = layers.reshape((-1, k) + layers.shape[1:]).mean(axis=1) - 0.5
                done = np.stack([_mean(self._round(layer, radius), k) / k for layer in layers])
                out = np.maximum(out, np.moveaxis(done, 0, axis))
        return out

    @staticmethod
    def _round(layer, radius):
        """One layer of an avoided body as the cutter leaves it."""
        if not (layer > 0).any():
            return np.full(layer.shape, -FAR)
        if radius < 0.5:
            return np.where(layer > 0, 1.0, -1.0) * np.abs(_grow(layer, 0.0))

        def lacks(opened):  # (a cell's edge is no corner that was left)
            return np.where(opened > -1.0, -1.0, layer)

        opened = _grow(_shrink(layer, radius), radius)
        if (lacks(opened) > 0).any():  # (else it is round enough as it is, such as a wide pipe)
            opened = _grow(_shrink(layer, (1.0 - ROUND) * radius), radius)
            missing = lacks(opened)
            if (missing > 0).any():  # (narrower than the tool)
                opened = np.maximum(opened, _grow(missing, radius))
        return np.maximum(_grow(layer, 0.0), opened)

    def apply(self, depth, grid, pad, held=None):
        """The depth field with the rule kept. held: 0..1, the kept bodies' part of each cube (same shape): material too, but
        there already and not to be changed."""
        depth = np.asarray(depth, float)
        if held is not None:
            depth, zone = joined(depth, held)
            depth = bare(depth, held, zone)
        free = self.free(grid, pad)
        if free is not None:
            depth = np.minimum(depth, -free)
        solid = depth
        if held is not None:
            held = np.asarray(held, float)
            solid = np.maximum(depth, _held_depth(held))
        blocked = None
        for axis, sign in self.ways:
            one = np.moveaxis(solid, axis, 0)
            one = self._shadow(one if sign < 0 else one[::-1], self._finer(grid), grid.step)
            one = np.moveaxis(one if sign < 0 else one[::-1], 0, axis)
            blocked = one if blocked is None else np.minimum(blocked, one)
        if blocked is not None:  # (only what is really in a shadow: a kept body's own wall is there already)
            some = blocked > solid + 0.1
            depth = np.where(some if held is None else some & (held <= 0.5), np.maximum(depth, blocked), depth)
        return np.minimum(depth, -free) if free is not None else depth

    def _shadow(self, solid, k, step):
        """What a tool that comes from layer 0 on cannot reach (> 0)."""
        from scipy import ndimage

        behind = np.maximum.accumulate(solid, axis=0)
        radius = k * self._radius(step)  # (cells of the finer grid)
        if radius >= 0.5:
            rim, out = int(math.ceil(radius / k)) + 2, []
            for layer in behind:
                if (layer > 0).any():
                    wide = np.pad(layer, rim, mode="edge")
                    wide[:rim], wide[-rim:], wide[:, :rim], wide[:, -rim:] = (np.minimum(w, -1.0) for w in (wide[:rim], wide[-rim:], wide[:, :rim], wide[:, -rim:]))
                    fine = ndimage.zoom(wide, k, order=1, mode="nearest", grid_mode=True) * k
                    closed = _mean(_shrink(_grow(fine, radius), radius), k) / k
                    layer = np.maximum(layer, closed[rim:-rim, rim:-rim])
                out.append(layer)
            behind = np.stack(out)
        if self.reach:
            filled = np.flatnonzero((solid > 0).any(axis=(1, 2)))
            if len(filled):
                behind[filled[0] + int(math.floor(self.reach / step + 1e-6)) :] = FAR
        return behind
