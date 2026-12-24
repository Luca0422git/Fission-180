# SPDX-License-Identifier: LGPL-2.1-or-later
"""How thick a body mostly is. Numpy alone, no FreeCAD.

At a point of a body its thickness is the diameter of the biggest ball in the body that the point lies in: 8 mm
everywhere in a plate of 8 mm, also in an L or a tube made of one, whatever the box round them says. The
points are spread evenly over the body, and each looks for its ball by walking away from the nearest face."""

import numpy as np

from . import lattice_core

POINTS = 1000
STEPS = 14
EDGE = 1.02  # (a point this little outside a ball still counts: the balls are found to about 1 %)


def thicknesses(points, faces, many=POINTS):
    """The thickness (mm) at about `many` points spread evenly over the inside of a closed mesh."""
    p, f = np.asarray(points, dtype=float), np.asarray(faces, dtype=np.int64)
    lo, hi = p.min(axis=0), p.max(axis=0)
    step = (abs(lattice_core._volume(p, f)) / many) ** (1.0 / 3.0)
    x = np.empty((0, 3))
    while len(x) < 0.5 * many:  # (a thin part may lie between two layers of points)
        grid = lattice_core.Grid(lo - step * np.array(lattice_core.PHASE), step,
                                 np.ceil((hi - lo) / step).astype(int) + 2)
        k, j, i = np.nonzero(lattice_core.winding(p, f, grid) > 0)
        x = grid.start + step * np.stack([i, j, k], axis=1)
        step *= 0.8
    x = x[np.unique(np.linspace(0, len(x) - 1, min(len(x), 2 * many)).astype(int))]
    at, _on = lattice_core.samples(p, f, float(np.sqrt(_area(p, f) / 10000.0)))
    at = at[np.unique(np.linspace(0, len(at) - 1, min(len(at), 20000)).astype(int))]
    middle, radius = _balls(x, at.astype(np.float32))
    out = 2.0 * _far(x, at.astype(np.float32))[0]
    for first in range(0, len(x), 256):
        away = np.linalg.norm(x[first : first + 256, None] - middle[None], axis=2)
        out[first : first + 256] = np.maximum(
            out[first : first + 256], np.where(away <= EDGE * radius, 2.0 * radius, 0.0).max(axis=1))
    return out


def mostly(points, faces):
    """What at least half of the body has (mm)."""
    return float(np.median(thicknesses(points, faces)))


def _area(p, f):
    t = p[f]
    return float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2.0)


def _far(x, at):
    """(how far each point is from the nearest of `at`, that one)."""
    best = np.empty(len(x), dtype=np.int64)
    square = (at * at).sum(axis=1)
    for first in range(0, len(x), 128):
        q = x[first : first + 128].astype(np.float32)
        d = square - 2.0 * (q[:, :1] * at[:, 0] + q[:, 1:2] * at[:, 1] + q[:, 2:] * at[:, 2])
        best[first : first + 128] = d.argmin(axis=1)
    near = at[best].astype(float)
    return np.linalg.norm(x - near, axis=1), near


def _balls(x, at):
    """(middles, radii): from each point the way uphill, to where it is no deeper farther on."""
    here = x.copy()
    deep, near = _far(here, at)
    stride = np.full(len(x), float(deep.max()))
    for _again in range(STEPS):
        way = (here - near) / np.maximum(deep, 1e-12)[:, None]
        there = here + stride[:, None] * way
        deeper, other = _far(there, at)
        up = deeper > deep + 0.2 * stride
        # (a step through a face, into the hole of a tube, may come out deeper too: only where the two
        # balls overlap is there nothing between them)
        up &= stride < 0.9 * (deep + deeper)
        here[up], deep[up], near[up] = there[up], deeper[up], other[up]
        stride[~up] *= 0.5
    return here, deep
