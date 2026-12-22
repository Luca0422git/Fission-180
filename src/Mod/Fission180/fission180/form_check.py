# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: does a form's smooth surface cross itself (no Qt, no FreeCAD: numpy only).

crossings(cage) -> the cage's faces whose surface runs through another part of the same body, or
folds back through the face beside it. Two bodies may overlap: that is not a crossing.
note(cage) says it in a sentence ('' when all is well)."""

import numpy as np

from . import form_cage as fc
from . import form_subdiv as fs



def crossings(cage):
    """A sorted list of face numbers ([]: the surface does not cross itself)."""
    if not cage.faces:
        return []
    count = len(cage.faces)
    piece = np.zeros(count, dtype=np.int64)
    for number, faces in enumerate(cage.bodies()):
        piece[faces] = number
    touching = _touching(cage)
    bad = set()
    # faces that touch are compared more coarsely: there are many such pairs, and a fold is large
    for levels, near in ((2, False), (1, True)):
        made = fs.Refined(cage, levels)
        p, q = made.points, made.quads
        tri = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
        source = np.concatenate([made.source, made.source])
        order = np.argsort(source, kind="stable")
        tri, source = tri[order], source[order]
        first = np.searchsorted(source, np.arange(count + 1))
        size = float(np.ptp(p, axis=0).max()) or 1.0
        eps = 1e-9 * size
        corner = p[tri]
        low, high = corner.min(axis=1) + eps, corner.max(axis=1) - eps
        face_low = np.minimum.reduceat(low, first[:-1])
        face_high = np.maximum.reduceat(high, first[:-1])
        pairs = _boxes_meet(face_low, face_high, piece, touching, near)
        for start in range(0, len(pairs), 4000):
            a, b = _triangle_pairs(pairs[start : start + 4000], first, low, high)
            if near and len(a):  # (triangles that share a point always touch there)
                shared = (tri[a][:, :, None] == tri[b][:, None, :]).any(axis=(1, 2))
                a, b = a[~shared], b[~shared]
            if len(a):
                hit = _cross(corner, a, b, size)
                bad.update(source[a[hit]].tolist())
                bad.update(source[b[hit]].tolist())
    return sorted(bad)


def note(cage):
    """What the timeline says about a form that crosses itself ('': it does not)."""
    found = crossings(cage)
    if not found:
        return ""
    return ("The form crosses itself at %d of its faces. It is kept as it is, but steps after it may "
            "fail: edit the form and pull those faces apart." % len(found))  # fmt: skip


def _touching(cage):
    """Pairs of faces with a point in common, as a sorted array of a * count + b, a < b."""
    count, found = len(cage.faces), set()
    around = cage.around()
    for point, (a, b) in cage.tees.items():
        around[point] = around[point] + [f for f in cage.edges().get(fc.edge(a, b), ())]
    for faces in around:
        for i, a in enumerate(faces):
            for b in faces[i + 1 :]:
                if a != b:
                    found.add(min(a, b) * count + max(a, b))
    return np.array(sorted(found), dtype=np.int64)


def _boxes_meet(low, high, piece, touching, near):
    """(m, 2) faces a < b of one body whose boxes meet; near: only those that touch, else only the
    others."""
    count = len(low)
    if near:
        a, b = touching // count, touching % count
        ok = ((low[a] < high[b]) & (low[b] < high[a])).all(axis=1)
        return np.stack([a[ok], b[ok]], axis=1)
    out = []
    for start in range(0, count, 500):
        stop = min(start + 500, count)
        meet = ((low[start:stop, None] < high[None]) & (low[None] < high[start:stop, None])).all(axis=2)
        meet &= piece[start:stop, None] == piece[None]
        a, b = np.nonzero(meet)
        a = a + start
        keep = a < b
        out.append(np.stack([a[keep], b[keep]], axis=1))
    pairs = np.concatenate(out)
    return pairs[~np.isin(pairs[:, 0] * count + pairs[:, 1], touching)]


def _triangle_pairs(pairs, first, low, high):
    """The triangles of the paired faces whose own boxes meet."""
    if not len(pairs):
        return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64)
    na, nb = np.diff(first)[pairs[:, 0]], np.diff(first)[pairs[:, 1]]
    whole = na * nb
    row = np.repeat(np.arange(len(pairs)), whole)
    at = np.arange(len(row)) - np.repeat(np.cumsum(whole) - whole, whole)
    a = first[pairs[row, 0]] + at // nb[row]
    b = first[pairs[row, 1]] + at % nb[row]
    ok = ((low[a] < high[b]) & (low[b] < high[a])).all(axis=1)
    return a[ok], b[ok]


def _cross(corner, a, b, size):
    """Which pairs of triangles run through each other: a side of one through the other."""
    hit = np.zeros(len(a), dtype=bool)
    for one, two in ((a, b), (b, a)):
        t = corner[two]
        u, v = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        normal = np.cross(u, v)
        long = np.linalg.norm(normal, axis=1)
        flat = long > 1e-18 * size * size
        for i in range(3):
            s, e = corner[one][:, i], corner[one][:, (i + 1) % 3]
            ds = np.einsum("ij,ij->i", s - t[:, 0], normal)
            de = np.einsum("ij,ij->i", e - t[:, 0], normal)
            limit = 1e-9 * size * long
            through = flat & (ds * de < 0) & (np.abs(ds) > limit) & (np.abs(de) > limit)
            k = np.nonzero(through)[0]
            if not len(k):
                continue
            at = s[k] + (ds[k] / (ds[k] - de[k]))[:, None] * (e[k] - s[k]) - t[k, 0]
            whole = long[k] ** 2
            x = np.einsum("ij,ij->i", np.cross(at, v[k]), normal[k]) / whole
            y = np.einsum("ij,ij->i", np.cross(u[k], at), normal[k]) / whole
            # (its border counts: a form pushed straight down meets lines exactly over its own)
            hit[k[(x > -1e-9) & (y > -1e-9) & (x + y < 1 + 1e-9)]] = True
    return hit
