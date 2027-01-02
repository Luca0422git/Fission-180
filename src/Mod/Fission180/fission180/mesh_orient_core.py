# SPDX-License-Identifier: LGPL-2.1-or-later
"""Standing a scan square on the planes (Move/Copy of a mesh body: mesh_move_ui.py, the AI's
mesh_modify kind move): the flat area under a click, however rough the scan is there, and the
turns that lay it on the ground or turn it square. Numpy only: no FreeCAD, no Qt."""

import math

import numpy as np
from .i18n import tr


class OrientError(ValueError):
    pass


def flat_at(points, facets, index):
    """The flat area round the facet `index`: (a point of it, its unit normal facing out, its
    area). One triangle of a noisy scan faces anywhere, so a plane is fitted to the triangles
    round it, then to twice as wide a circle of them as long as they stay in one plane."""
    P = np.asarray(points, dtype=float)
    F = np.asarray(facets, dtype=np.int64)
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    cross = np.cross(b - a, c - a)
    double = np.linalg.norm(cross, axis=1)
    normals = cross / np.maximum(double, 1e-300)[:, None]
    middles = (a + b + c) / 3.0
    here = middles[index]
    far = np.linalg.norm(middles - here, axis=1)
    whole = float(np.linalg.norm(P.max(axis=0) - P.min(axis=0)))
    edge = max(float(np.linalg.norm(b[index] - a[index])), float(np.linalg.norm(c[index] - a[index])))
    near = far <= max(3.0 * edge, 0.01 * whole)
    n = (cross[near & (normals @ normals[index] > 0.5)]).sum(axis=0)
    n = n / max(float(np.linalg.norm(n)), 1e-300) if n.any() else normals[index]
    reach = max(3.0 * edge, 0.01 * whole)
    best = None
    off = None
    for _round in range(24):
        inside = (far <= reach) & (normals @ n > 0.8)
        if off is not None:
            inside &= np.abs((middles - best[0]) @ best[1]) <= 3.0 * off
        if not inside.any():
            break
        corners = P[np.unique(F[inside])]
        weights = double[inside]
        mid = (middles[inside] * weights[:, None]).sum(axis=0) / max(float(weights.sum()), 1e-300)
        if len(corners) >= 3:
            _w, axes = np.linalg.eigh(np.cov((corners - corners.mean(axis=0)).T))
            fitted = axes[:, 0] if axes[:, 0] @ n > 0 else -axes[:, 0]
            if len(corners) < 6 or fitted @ n < 0.8:
                fitted = n
            mid = corners.mean(axis=0) if len(corners) >= 6 else mid
        else:
            fitted = n
        rough = float(np.sqrt(np.mean(((corners - mid) @ fitted) ** 2)))
        if best is not None and rough > max(2.0 * off, 1e-4 * whole):
            break  # (it bends from here on: the smaller circle was the flat part)
        best = (mid, fitted, float(double[inside].sum() / 2.0))
        off = max(rough, 1e-5 * whole)
        n = fitted
        if reach > whole:
            break
        reach *= 1.6
    if best is None:
        return here, normals[index], float(double[index] / 2.0)
    return best


def turn_matrix(axis, degrees):
    axis = np.asarray(axis, dtype=float)
    axis = axis / np.linalg.norm(axis)
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    x, y, z = axis
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) * c + s * k + (1 - c) * np.outer(axis, axis)


def lay_down(normal):
    """The smallest turn that makes `normal` point straight down (3 x 3)."""
    n = np.asarray(normal, dtype=float)
    n = n / np.linalg.norm(n)
    down = np.array([0.0, 0.0, -1.0])
    axis = np.cross(n, down)
    if np.linalg.norm(axis) < 1e-12:
        return np.eye(3) if n[2] < 0 else turn_matrix((1, 0, 0), 180.0)
    return turn_matrix(axis, math.degrees(math.atan2(np.linalg.norm(axis), float(n @ down))))


def square_up(normal):
    """The smallest turn about Z that makes a side facing `normal` face X or Y (3 x 3)."""
    n = np.asarray(normal, dtype=float)
    if math.hypot(n[0], n[1]) < 0.2 * float(np.linalg.norm(n)):
        raise OrientError(tr("That face lies flat: click a side of the body, one that stands up."))
    angle = math.degrees(math.atan2(n[1], n[0]))
    return turn_matrix((0, 0, 1), round(angle / 90.0) * 90.0 - angle)
