# SPDX-License-Identifier: LGPL-2.1-or-later
"""A scan's noise taken out of its triangles while its edges stay sharp, for Convert Mesh to
see the surfaces (mesh_fit). Numpy only.

Fine triangles make noise look worse than it is: 0.05 mm on triangles of 0.3 mm tilts each by
15 to 20 degrees, so a fillet broke into flat pieces. This is the well known bilateral normal
filter (Zheng, Fu, Au, Tai: "Bilateral normal filtering for mesh denoising", 2011): each
triangle's direction becomes the mean of its neighbours' directions, those facing far elsewhere
(over an edge) hardly counting; then the points are moved until the triangles face that way."""

import numpy as np

ROUNDS = 12
POINT_ROUNDS = 12


def _normals(P, F):
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    cross = np.cross(b - a, c - a)
    size = np.linalg.norm(cross, axis=1)
    return cross / np.maximum(size, 1e-300)[:, None], size / 2.0


def point_normals(P, F):
    """Each point's direction: the mean of its triangles'."""
    N, A = _normals(P, F)
    flat = np.asarray(F).reshape(-1)
    way = np.repeat(N * A[:, None], 3, axis=0)
    out = np.stack([np.bincount(flat, way[:, k], len(P)) for k in range(3)], axis=1)
    return out / np.maximum(np.linalg.norm(out, axis=1), 1e-300)[:, None]


def _beside(F, count):
    """(i, j): every two triangles that share a point, both ways round."""
    owner = np.repeat(np.arange(len(F)), 3)
    order = np.argsort(F.reshape(-1), kind="stable")
    point = F.reshape(-1)[order]
    facet = owner[order]
    start = np.searchsorted(point, np.arange(count))
    many = np.bincount(point, minlength=count)
    pairs = []
    for step in range(1, int(min(many.max(), 24))):  # the k-th next at the same point
        at = np.arange(len(point))
        inside = at + step < (start + many)[point]
        pairs.append(np.stack([facet[at[inside]], facet[at[inside] + step]]))
    i, j = np.concatenate(pairs, axis=1)
    key = np.unique(np.minimum(i, j) * len(F) + np.maximum(i, j))
    i, j = key // len(F), key % len(F)
    keep = i != j
    i, j = i[keep], j[keep]
    return np.concatenate([i, j]), np.concatenate([j, i])


def denoised(points, facets, tick=None):
    """The points moved (n, 3); the triangles are the same. tick(0..1) is called on the way."""
    P = np.asarray(points, dtype=float).copy()
    F = np.asarray(facets, dtype=np.int64)
    if len(F) < 4:
        return P
    N, A = _normals(P, F)
    C = P[F].mean(axis=1)
    i, j = _beside(F, len(P))
    gap = np.linalg.norm(C[i] - C[j], axis=1)
    near = np.exp(-(gap**2) / (2.0 * max(float(gap.mean()), 1e-12) ** 2)) * A[j]
    # how far neighbours' directions differ on the smooth parts: noise; more is an edge
    apart = np.linalg.norm(N[i] - N[j], axis=1)
    width = min(max(1.5 * float(np.median(apart)), 0.1), 0.6)
    for k in range(ROUNDS):
        apart = ((N[i] - N[j]) ** 2).sum(axis=1)
        w = near * np.exp(-apart / (2.0 * width * width))
        total = np.stack(
            [np.bincount(i, w * N[j, axis], len(F)) for axis in range(3)], axis=1
        )
        total += N * A[:, None]
        N = total / np.maximum(np.linalg.norm(total, axis=1), 1e-300)[:, None]
        width = max(width * 0.9, 0.2)
        if tick is not None:
            tick(0.6 * (k + 1) / ROUNDS)
    flat = F.reshape(-1)
    share = np.maximum(np.bincount(flat, minlength=len(P)), 1)[:, None]
    for k in range(POINT_ROUNDS):
        C = P[F].mean(axis=1)
        back = (N[:, None, :] * (C[:, None, :] - P[F])).sum(axis=2)  # along the direction
        move = (back[:, :, None] * N[:, None, :]).reshape(-1, 3)
        P += np.stack([np.bincount(flat, move[:, axis], len(P)) for axis in range(3)], 1) / share
        if tick is not None:
            tick(0.6 + 0.4 * (k + 1) / POINT_ROUNDS)
    return P
