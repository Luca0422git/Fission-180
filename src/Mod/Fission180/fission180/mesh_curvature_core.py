# SPDX-License-Identifier: LGPL-2.1-or-later
"""How strongly a mesh bends at each of its points (Curvature Map Analysis on a mesh body).

No FreeCAD, no Qt: numpy only (unit tested, test_mesh_curvature_core.py). Rusinkiewicz's way
("Estimating Curvatures and Their Derivatives on Triangle Meshes", 2004): over each triangle the
points' normals change along its three sides; the bending that explains those changes best is the
triangle's, and a point's is the mean of its triangles' (each by its share of the area round the
point)."""

import numpy as np


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=1), 1e-300)[:, None]


def _sum(index, values, n):
    out = np.zeros((n, values.shape[1]))
    for k in range(values.shape[1]):
        out[:, k] = np.bincount(index, values[:, k], n)
    return out


def point_normals(p, f):
    """Unit normals per point, each face counted by its area and how near its middle is
    (Max 1999: exact on a ball)."""
    total = np.zeros_like(p)
    for k in range(3):
        a, b, c = p[f[:, k]], p[f[:, (k + 1) % 3]], p[f[:, (k + 2) % 3]]
        x, y = b - a, c - a
        weight = np.einsum("ij,ij->i", x, x) * np.einsum("ij,ij->i", y, y)
        total += _sum(f[:, k], np.cross(x, y) / np.maximum(weight, 1e-300)[:, None], len(p))
    return _unit(total)


def area_normals(p, f):
    """Unit normals per point, the sum of its faces' by their area (as the body is shaded); up
    where they cancel out."""
    faces = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    total = np.zeros_like(p)
    for k in range(3):
        total += _sum(f[:, k], faces, len(p))
    size = np.linalg.norm(total, axis=1)
    out = _unit(total)
    out[size < 1e-12] = (0.0, 0.0, 1.0)
    return out


def principal(points, facets, normals=None):
    """(k1, k2) per point, (n, 2), k1 the stronger: + where the surface is hollow seen from
    outside, - where it bulges (as surface_analysis.Mesh has them)."""
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    f = np.asarray(facets, dtype=np.int64).reshape(-1, 3)
    n = len(p)
    if not len(f):
        return np.zeros((n, 2))
    normals = point_normals(p, f) if normals is None else np.asarray(normals, dtype=float)
    # a frame in each triangle
    sides = [p[f[:, (k + 2) % 3]] - p[f[:, (k + 1) % 3]] for k in range(3)]
    t = _unit(sides[0])
    face = _unit(np.cross(sides[0], sides[1]))
    b = np.cross(face, t)
    # least squares for the triangle's bending (e, f, g): [e f; f g] side = change of normal
    lhs, rhs = np.zeros((len(f), 3, 3)), np.zeros((len(f), 3))
    for k in range(3):
        turn = normals[f[:, (k + 2) % 3]] - normals[f[:, (k + 1) % 3]]
        u, v = np.einsum("ij,ij->i", sides[k], t), np.einsum("ij,ij->i", sides[k], b)
        du, dv = np.einsum("ij,ij->i", turn, t), np.einsum("ij,ij->i", turn, b)
        lhs[:, 0, 0] += u * u
        lhs[:, 0, 1] += u * v
        lhs[:, 1, 1] += u * u + v * v
        lhs[:, 2, 2] += v * v
        rhs[:, 0] += du * u
        rhs[:, 1] += du * v + dv * u
        rhs[:, 2] += dv * v
    lhs[:, 1, 0] = lhs[:, 0, 1]
    lhs[:, 1, 2] = lhs[:, 2, 1] = lhs[:, 0, 1]
    scale = np.maximum(np.trace(lhs, axis1=1, axis2=2), 1e-300)
    good = np.abs(np.linalg.det(lhs)) > 1e-12 * scale**3
    bend = np.zeros((len(f), 3))
    bend[good] = np.linalg.solve(lhs[good], rhs[good][:, :, None])[:, :, 0]
    # onto each point's own tangent plane
    pu = _unit(np.cross(normals, np.where(np.abs(normals[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]])))
    pv = np.cross(normals, pu)
    # (each face's share of the area round a corner)
    area = 0.5 * np.linalg.norm(np.cross(sides[0], sides[1]), axis=1)
    total, share = np.zeros((n, 3)), np.zeros(n)
    for k in range(3):
        at = f[:, k]
        weight = np.where(good, area / 3.0, 0.0)
        # the triangle's frame turned into the point's plane
        axis = np.cross(face, normals[at])
        c = np.einsum("ij,ij->i", face, normals[at])[:, None]

        def turned(x, axis=axis, c=c):
            return x * c + np.cross(axis, x) + axis * (
                np.einsum("ij,ij->i", axis, x)[:, None] / np.maximum(1.0 + c, 1e-9))

        tt, bb = turned(t), turned(b)
        u1, v1 = np.einsum("ij,ij->i", pu[at], tt), np.einsum("ij,ij->i", pu[at], bb)
        u2, v2 = np.einsum("ij,ij->i", pv[at], tt), np.einsum("ij,ij->i", pv[at], bb)
        e, m, g = bend[:, 0], bend[:, 1], bend[:, 2]
        here = np.column_stack([
            u1 * u1 * e + 2 * u1 * v1 * m + v1 * v1 * g,
            u1 * u2 * e + (u1 * v2 + u2 * v1) * m + v1 * v2 * g,
            u2 * u2 * e + 2 * u2 * v2 * m + v2 * v2 * g,
        ])
        total += _sum(at, here * weight[:, None], n)
        share += np.bincount(at, weight, n)
    e, m, g = (total / np.maximum(share, 1e-300)[:, None]).T
    middle, half = 0.5 * (e + g), np.sqrt((0.5 * (e - g)) ** 2 + m * m)
    k1, k2 = middle + half, middle - half
    swap = np.abs(k1) < np.abs(k2)
    k1, k2 = np.where(swap, k2, k1), np.where(swap, k1, k2)
    # (a normal turning the way one walks: the surface bulges)
    return -np.column_stack([k1, k2])
