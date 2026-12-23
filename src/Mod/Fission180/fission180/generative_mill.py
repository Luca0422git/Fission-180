# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a round cutter leaves, for the smooth body of a milled outcome, and one outline all through, for a cut one (NumPy and
SciPy only).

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


class Outline:
    """Cutting: every layer across `along` ("x", "y", "z") has the same outline. The mean of the layers' depth is taken for all of
    them, without the places inside kept bodies, where the depth is only guessed."""

    def __init__(self, along):
        self.axis = "xyz".index(along)

    def apply(self, depth, grid, pad, held=None):
        layers = np.moveaxis(np.clip(np.asarray(depth, float), -3.0, 3.0), self.axis, 0)
        count = np.ones(layers.shape)
        if held is not None:
            count = np.where(np.moveaxis(np.asarray(held), self.axis, 0) > 0.5, 1e-6, 1.0)  # (kept all through: any will do)
        inner = slice(pad, layers.shape[0] - pad)
        one = (layers[inner] * count[inner]).sum(axis=0) / count[inner].sum(axis=0)
        return np.moveaxis(np.broadcast_to(one, layers.shape), 0, self.axis).copy()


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

    def _finer(self, grid):
        radius = 0.5 * self.tool / grid.step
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
        radius = 0.5 * self.tool / fine.step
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
        free = self.free(grid, pad)
        if free is not None:
            depth = np.minimum(depth, -free)
        solid = depth
        if held is not None:
            held = np.asarray(held, float)
            solid = np.where(held >= 0.98, 1.0, np.where(held > 0.02, np.maximum(depth, held - 0.5), depth))
        blocked = None
        for axis, sign in self.ways:
            one = np.moveaxis(solid, axis, 0)
            one = self._shadow(one if sign < 0 else one[::-1], self._finer(grid), grid.step)
            one = np.moveaxis(one if sign < 0 else one[::-1], 0, axis)
            blocked = one if blocked is None else np.minimum(blocked, one)
        depth = np.maximum(depth, blocked) if blocked is not None else depth
        return np.minimum(depth, -free) if free is not None else depth

    def _shadow(self, solid, k, step):
        """What a tool that comes from layer 0 on cannot reach (> 0)."""
        from scipy import ndimage

        behind = np.maximum.accumulate(solid, axis=0)
        radius = 0.5 * self.tool / step * k  # (cells of the finer grid)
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
