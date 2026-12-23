# SPDX-License-Identifier: LGPL-2.1-or-later
"""Simple parts made of tetrahedra for the tests of the mold filling estimate, without Gmsh: a grid of
boxes, each cut into six tetrahedra, some boxes left out, the points moved to a round shape."""

import numpy as np

_CUT = ((0, 1, 3, 7), (0, 1, 7, 5), (0, 5, 7, 4), (0, 3, 2, 7), (0, 6, 4, 7), (0, 2, 6, 7))


def grid(xs, ys, zs, keep=None, move=None):
    """(points, tets) of the boxes between the numbers; keep(x, y, z) of their middles says which
    stay; move(points) puts the points elsewhere."""
    xs, ys, zs = (np.asarray(v, dtype=float) for v in (xs, ys, zs))
    nx, ny, nz = len(xs), len(ys), len(zs)
    x, y, z = np.meshgrid(xs, ys, zs, indexing="ij")
    points = np.stack([x.ravel(), y.ravel(), z.ravel()], axis=1)
    i, j, k = (
        v.ravel() for v in np.meshgrid(*(np.arange(n - 1) for n in (nx, ny, nz)), indexing="ij")
    )
    corner = [
        (i + a) * ny * nz + (j + b) * nz + (k + c) for c in (0, 1) for b in (0, 1) for a in (0, 1)
    ]
    corner = np.stack(corner, axis=1)
    if keep is not None:
        middle = points[corner].mean(axis=1)
        corner = corner[np.asarray(keep(*middle.T), dtype=bool)]
    tets = corner[:, np.array(_CUT)].reshape(-1, 4)
    used, tets = np.unique(tets, return_inverse=True)
    points = points[used]
    if move is not None:
        points = move(points)
    return points, tets.reshape(-1, 4)


def plate(length, width, height, size, layers=1, keep=None):
    def cut(total):
        return np.linspace(0.0, total, max(int(round(total / size)), 1) + 1)

    return grid(cut(length), cut(width), np.linspace(0.0, height, layers + 1), keep)


def _to_round(a, b):
    """A square of half side 1 onto a round of radius 1, rings onto rings (Shirley and Chiu)."""
    r = np.where(np.abs(a) > np.abs(b), a, b)
    with np.errstate(divide="ignore", invalid="ignore"):
        turn = np.where(
            np.abs(a) > np.abs(b),
            np.pi / 4.0 * np.where(a != 0, b / a, 0.0),
            np.pi / 2.0 - np.pi / 4.0 * np.where(b != 0, a / b, 0.0),
        )
    return r * np.cos(turn), r * np.sin(turn)


def disc(radius, height, rings, layers=1):
    """A round plate (or, long, a bar along Z) about the Z axis from z = 0 up."""
    side = np.linspace(-1.0, 1.0, 2 * rings + 1)

    def move(p):
        x, y = _to_round(p[:, 0], p[:, 1])
        return np.stack([x * radius, y * radius, p[:, 2]], axis=1)

    return grid(side, side, np.linspace(0.0, height, layers + 1), None, move)
