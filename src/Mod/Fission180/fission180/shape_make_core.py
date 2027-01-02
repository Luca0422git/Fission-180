# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts that can really be made: 3D printed without support, milled, or cut through. NumPy and SciPy only.

`rule(make, problem)` gives an object for shape_opt_core.Chain: forward(numbers) -> (numbers that can be made, trace),
back(slopes, trace) -> slopes, the exact derivative the other way; so the optimizer only ever sees parts that can be made.
`broken(make, problem, density)` measures afterwards, on its own way (yes or no for each cell, no smooth formulas), how much
of a part breaks the rule.

Sources (the formulas; the code is ours):
- Print: M. Langelaar, "An additive manufacturing filter for topology optimization of print-ready designs", Struct. Multidisc.
  Optim. 55 (2017) 871, and "Topology optimization of 3D self-supporting structures for additive manufacturing", Additive
  Manufacturing 12 (2016) 60: from the plate up, a cell gets no more material than the fullest of the cells under it.
- Mill: M. Langelaar, "Topology optimization for multi-axis machining", Comput. Methods Appl. Mech. Eng. 351 (2019) 226: summed up
  along the tool's way, what lies behind material counts as material; with several ways a cell is free as soon as one
  way is. The tool's width: whatever is left between the paths of a round tool (a morphological closing) is material.
"""

import math

import numpy as np

from .voxel_core import Cut, Mill, Print, VoxelError, axis_of
from .i18n import tr

try:
    import scipy.ndimage
except ImportError:
    scipy = None

POWER = 8  # how sharply "the fullest of" is followed when many cells are asked


def rule(make, problem):
    if isinstance(make, Print):
        return Printed(make, problem)
    if isinstance(make, Mill):
        return Milled(make, problem)
    if isinstance(make, Cut):
        return Through(make, problem)
    raise VoxelError("This way of making is not known: 3D print, milling or cutting through.")  # no-tr


def _turned(v, axis, sign):
    """A view with the way `sign` along `axis` as the first index."""
    v = np.moveaxis(v, axis, 0)
    return v if sign > 0 else v[::-1]


def _back(v, axis, sign):
    v = v if sign > 0 else v[::-1]
    return np.moveaxis(v, 0, axis)


# ------------------------------------------------------------------ 3D print
def _disc(radius):
    n = int(math.floor(radius + 1e-6))
    return [(i, j) for i in range(-n, n + 1) for j in range(-n, n + 1) if i * i + j * j <= (radius + 1e-6) ** 2]


def _supports(angle):
    """[(how many layers down, [(i, j), ...]), ...]: in each of these layers one of these cells has to be there."""
    if not 0 <= angle <= 80:
        raise VoxelError(tr("The overhang angle has to be between 0 and 80 degrees."))
    if angle < 5:
        return []
    out = 1 / math.tan(math.radians(angle))  # cells to the side for each layer up
    if out > 12:
        out = 12
    groups = [(1, _disc(max(out, 1.0)))]
    if out < 0.99:  # steeper than 45 degrees: one cell to the side only every few layers
        down = min((2, 3, 4), key=lambda n: (abs(n * out - round(n * out)) + (n * out < 0.99) * 9, n))
        groups.append((down, _disc(max(down * out, 1.0))))
    return groups


def _shifted(v, i, j):
    """v moved so that out[a, b] = v[a + i, b + j], 0 beyond the edge."""
    out = np.zeros_like(v)
    n, m = v.shape
    if abs(i) < n and abs(j) < m:
        out[max(-i, 0) : n - max(i, 0), max(-j, 0) : m - max(j, 0)] = v[
            max(i, 0) : n - max(-i, 0), max(j, 0) : m - max(-j, 0)
        ]
    return out


class Printed:
    P = 40.0
    HALF = 0.5  # a cell this full on all supports gives back itself
    SOFT = 1e-4

    def __init__(self, make, problem):
        self.axis, self.sign = axis_of(make.up, "build direction")  # no-tr
        self.groups = _supports(make.angle)
        self.keep = _turned(problem.keep, self.axis, self.sign)
        layers = np.flatnonzero(_turned(problem.solid, self.axis, self.sign).any(axis=(1, 2)))
        self.plate = int(layers[0]) if len(layers) else 0

    def _under(self, printed, layer, group):
        """The fullest cell that carries each cell of a layer: (value, the sum inside)."""
        down, cells = group
        below = printed[layer - down]
        n = len(cells)
        power = below**self.P
        total = sum(_shifted(power, i, j) for i, j in cells)
        q = self.P + math.log(n) / math.log(self.HALF)
        return np.maximum(total, 1e-300) ** (1 / q), total

    def forward(self, v):
        x = _turned(v, self.axis, self.sign)
        out = x.copy()
        trace = []
        for layer in range(self.plate + 1, len(x)):
            now = x[layer]
            row = []
            for group in self.groups:
                if layer - group[0] < self.plate:
                    row.append(None)
                    continue
                most, total = self._under(out, layer, group)
                gap = np.sqrt((now - most) ** 2 + self.SOFT)
                new = (now + most - gap + math.sqrt(self.SOFT)) / 2
                row.append((most, total, (1 - (now - most) / gap) / 2, new))
                now = new
            trace.append(row)
            out[layer] = np.where(self.keep[layer], 1.0, now)
        return _back(np.clip(out, 0, 1), self.axis, self.sign), (out, trace)

    def back(self, g, trace):
        printed, rows = trace
        g = _turned(g, self.axis, self.sign).copy()
        for layer in range(len(g) - 1, self.plate, -1):
            slope = np.where(self.keep[layer], 0.0, g[layer])
            for group, row in zip(reversed(self.groups), reversed(rows[layer - self.plate - 1])):
                if row is None:
                    continue
                most, total, own, _new = row
                down, cells = group
                q = self.P + math.log(len(cells)) / math.log(self.HALF)
                part = slope * (1 - own) * np.where(total > 1e-300, most / np.maximum(total, 1e-300) / q, 0.0)
                part = sum(_shifted(part, -i, -j) for i, j in cells)
                g[layer - down] += part * self.P * printed[layer - down] ** (self.P - 1)
                slope = slope * own
            g[layer] = slope
        return _back(g, self.axis, self.sign)


# ------------------------------------------------------------------ milling
class Milled:
    def __init__(self, make, problem):
        if not make.ways:
            raise VoxelError("Milling needs at least one direction for the tool.")  # no-tr
        self.ways = [axis_of(w, "tool direction") for w in make.ways]  # no-tr
        self.solid = problem.solid
        step = problem.grid.step
        self.radius = max(make.tool, 0.0) / 2 / step
        self.beyond = []  # cells no tool reaches: deeper than it is long
        for axis, sign in self.ways:
            far = np.zeros(problem.grid.shape, bool)
            if make.depth:
                turned = _turned(problem.solid, axis, sign)
                first = int(np.flatnonzero(turned.any(axis=(1, 2)))[0]) if turned.any() else 0
                _turned(far, axis, sign)[first + int(math.floor(make.depth / step + 1e-6)) :] = True
            self.beyond.append(far)
        self.disc = None
        if self.radius > 0.75:
            n = int(math.floor(self.radius))
            line = np.arange(-n, n + 1)
            self.disc = (line[:, None] ** 2 + line[None, :] ** 2 <= self.radius**2).astype(float)[None]
            self.reach = n

    # each step gives (value, what its derivative needs)
    @staticmethod
    def _behind(v):
        """What lies behind material counts as material."""
        total = np.cumsum(v**POWER, axis=0)
        most = np.maximum(total, 1e-300) ** (1 / POWER)
        return np.minimum(most, 1), (v, total, most)

    @staticmethod
    def _behind_back(g, trace):
        v, total, most = trace
        part = np.where((most < 1) & (total > 1e-300), g * most / np.maximum(total, 1e-300), 0.0)
        return np.cumsum(part[::-1], axis=0)[::-1] * v ** (POWER - 1)

    def _widest(self, v):
        """The fullest cell within the tool's radius, layer by layer."""
        total = scipy.ndimage.correlate(v**POWER, self.disc, mode="constant")
        most = np.maximum(total, 1e-300) ** (1 / POWER)
        return np.minimum(most, 1), (v, total, most)

    def _widest_back(self, g, trace):
        v, total, most = trace
        part = np.where((most < 1) & (total > 1e-300), g * most / np.maximum(total, 1e-300), 0.0)
        return scipy.ndimage.correlate(part, self.disc, mode="constant") * v ** (POWER - 1)

    def _closed(self, v):
        n = 2 * self.reach
        v = np.pad(v, ((0, 0), (n, n), (n, n)))
        wide, one = self._widest(v)
        air, two = self._widest(1 - wide)
        return (1 - air)[:, n:-n, n:-n], (one, two)

    def _closed_back(self, g, trace):
        n = 2 * self.reach
        g = np.pad(g, ((0, 0), (n, n), (n, n)))
        g = self._widest_back(self._widest_back(g, trace[1]), trace[0])
        return g[:, n:-n, n:-n]

    def forward(self, v):
        free = np.zeros_like(v)
        traces, each = [], []
        for (axis, sign), far in zip(self.ways, self.beyond):
            s, one = self._behind(_turned(v, axis, sign))
            two = None
            if self.disc is not None:
                s, two = self._closed(s)
            s = np.where(far, 1.0, _back(s, axis, sign))
            traces.append((one, two))
            each.append(s)
            free += (1 - s) ** POWER
        if len(each) == 1:
            return each[0], (traces, each, None)
        most = np.maximum(free, 1e-300) ** (1 / POWER)
        return 1 - np.minimum(most, 1), (traces, each, (free, most))

    def back(self, g, trace):
        traces, each, mix = trace
        out = np.zeros_like(g)
        for (axis, sign), far, (one, two), s in zip(self.ways, self.beyond, traces, each):
            part = g
            if mix is not None:
                free, most = mix
                part = np.where((most < 1) & (free > 1e-300), g * most / np.maximum(free, 1e-300), 0.0)
                part = part * (1 - s) ** (POWER - 1)
            part = _turned(np.where(far, 0.0, part), axis, sign)
            if two is not None:
                part = self._closed_back(part, two)
            out += _back(self._behind_back(part, one), axis, sign)
        return out


# ------------------------------------------------------------------ cut through
class Through:
    """The same all along one way: each column of design cells gets its mean; a column with a kept cell is full."""

    def __init__(self, make, problem):
        self.axis, _sign = axis_of(make.way, "cutting direction")  # no-tr
        self.design = problem.design
        self.count = np.maximum(problem.design.sum(axis=self.axis, keepdims=True), 1)
        self.full = problem.keep.any(axis=self.axis, keepdims=True)

    def even(self, v):
        mean = (v * self.design).sum(axis=self.axis, keepdims=True) / self.count
        return np.where(self.design, mean, v)

    def forward(self, v):
        return np.where(self.design & self.full, 1.0, self.even(v)), None

    def back(self, g, _trace):
        return self.even(np.where(self.full, 0.0, g * self.design))


# ------------------------------------------------------------------ the check afterwards
def broken(make, problem, density):
    """How much of a part breaks the rule: {"cells": bool cells, "share": 0..1 of the part's cells, "kept": how many of
    them are kept areas or cells next to one (the person asked for those)}.

    Print: material with nothing under it (in the layer below, within the overhang angle). Mill: places without material that
    no tool reaches: from every way there is something above them; with `problem.clear` (bool cells that stay free) those too, where
    it is not the kept areas alone that shut them in. Cut: cells that differ from others in their column."""
    full = np.asarray(density) >= 0.5
    solid = problem.solid
    if isinstance(make, Print):
        axis, sign = axis_of(make.up, "build direction")  # no-tr
        v = _turned(full, axis, sign)
        bad = np.zeros_like(v)
        layers = np.flatnonzero(v.any(axis=(1, 2)))
        for layer in range(layers[0] + 1 if len(layers) else 0, len(v)):
            for down, cells in _supports(make.angle):
                if layer - down < layers[0]:
                    continue
                carried = np.zeros(v.shape[1:], bool)
                for i, j in cells:
                    carried |= _shifted(v[layer - down], i, j)
                bad[layer] |= v[layer] & ~carried
        bad = _back(bad, axis, sign)
    elif isinstance(make, Mill):
        behind = _behind_all(make, problem, full)
        bad = solid & ~full & behind
    elif isinstance(make, Cut):
        axis, _sign = axis_of(make.way, "cutting direction")  # no-tr
        some = (full & solid).any(axis=axis, keepdims=True)
        bad = solid & ~full & some
    else:
        raise VoxelError("This way of making is not known: 3D print, milling or cutting through.")  # no-tr
    near = problem.keep
    if near.any() and scipy is not None:
        near = scipy.ndimage.binary_dilation(near)
    kept, clear = int((bad & near).sum()), getattr(problem, "clear", None)
    if clear is not None and isinstance(make, Mill):  # (a place that stays free, shut in by new material: a bolt's head under a rib)
        bad = bad | clear & ~full & behind & ~_behind_all(make, problem, problem.keep)
    return {"cells": bad, "share": float(bad.sum()) / max(int(full.sum()), 1), "kept": kept}


def _behind_all(make, problem, full):
    """bool cells no tool reaches: behind a cell of `full`, or too tight beside one, from every way."""
    out = np.ones(full.shape, bool)
    for axis, sign in (axis_of(w, "tool direction") for w in make.ways):  # no-tr
        covered = np.logical_or.accumulate(_turned(full, axis, sign), axis=0)
        if make.tool > 1.5 * problem.grid.step:
            radius = make.tool / 2 / problem.grid.step
            n = int(math.floor(radius))
            line = np.arange(-n, n + 1)
            disc = (line[:, None] ** 2 + line[None, :] ** 2 <= radius**2)[None]
            big = np.pad(covered, ((0, 0), (2 * n, 2 * n), (2 * n, 2 * n)))
            centre = ~scipy.ndimage.binary_dilation(big, disc)
            covered = ~scipy.ndimage.binary_dilation(centre, disc)[:, 2 * n : -2 * n, 2 * n : -2 * n]
        covered = _back(covered, axis, sign).copy()
        if make.depth:
            turned = _turned(problem.solid, axis, sign)
            first = int(np.flatnonzero(turned.any(axis=(1, 2)))[0])
            _turned(covered, axis, sign)[first + int(math.floor(make.depth / problem.grid.step + 1e-6)) :] = True
        out &= covered
    return out
