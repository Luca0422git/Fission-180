# SPDX-License-Identifier: LGPL-2.1-or-later
"""The contact pressure of parts that move and slide on each other: pure numbers, no FreeCAD.

CalculiX looks at a contact from one side or from both, and gives each side's nodes only what that
side carries: half of the pressure each when both are looked at, all of it on one body and nothing on
the other when only one is. On curved (10-node) elements only the numbers at the middles of the edges mean
something: the corners have no area of their own there, and theirs come out far too small. Shown is what a gauge between the two would read: at a node its own share
and the share of the other side's face right across from it, where the parts are at that moment."""

import numpy as np

REACH = 0.2  # x the size of an element face: a face farther away than that is not across from a node
SHARP = 0.7  # the cosine of the angle from which on two faces meet at an edge, not on a round
CHUNK = 4_000_000  # numbers in one table at most


def triangles(faces):
    """[(a, b, c)] of element faces given by their corners and, for curved ones, their middles
    (a, b, c, ab, bc, ca)."""
    out = []
    for f in faces:
        if len(f) == 6:
            a, b, c, ab, bc, ca = f
            out += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
        else:
            out.append(tuple(f[:3]))
    return out


def rims(points, own, faces):
    """`own` at the rim of a pressed face, where the body turns a sharp edge. CalculiX's number is the
    force at the node over the area of all faces round it, the free side face's too: the pressure is that
    force over the area that is pressed."""
    every = np.asarray([f for f in faces if len(f) == 6], dtype=int)
    if not len(every):
        return own
    a, b, c = (points[every[:, k]] for k in range(3))
    cross = np.cross(b - a, c - a)
    area = np.linalg.norm(cross, axis=1)
    normal = cross / np.maximum(area, 1e-300)[:, None]
    pressed = (own[every[:, 3:]] > 0).sum(axis=1) >= 2
    on, facing = np.zeros(len(own)), np.zeros((len(own), 3))
    for k in (3, 4, 5):
        rows = every[pressed, k]
        np.add.at(on, rows, area[pressed])
        facing[rows] = normal[pressed]
    out = np.array(own, dtype=float)
    for k in (3, 4, 5):
        rows = every[:, k]
        side = ~pressed & (on[rows] > 0) & ((normal * facing[rows]).sum(axis=1) < SHARP)
        out[rows[side]] = own[rows[side]] * (1.0 + area[side] / on[rows[side]])
    return out


def corners(values, faces):
    """`values` with the corners of curved element faces taken from the middles next to them: of the
    faces that are pressed (two middles at least), not of one round the edge that shares one. A corner
    with no pressed middle beside it keeps its own number: a round part on a coarse mesh can rest on
    corners alone, and 0 would say that nothing touches."""
    curved = [f for f in faces if len(f) == 6]
    if not curved:
        return values
    every = np.asarray(curved, dtype=int)
    f = every[(values[every[:, 3:]] > 0).sum(axis=1) >= 2]
    total, count = np.zeros(len(values)), np.zeros(len(values))
    for corner, mids in ((0, (3, 5)), (1, (3, 4)), (2, (4, 5))):
        for mid in mids:
            np.add.at(total, f[:, corner], values[f[:, mid]])
            np.add.at(count, f[:, corner], 1.0)
    out = np.array(values, dtype=float)
    beside = every[(values[every[:, 3:]] > 0).any(axis=1)]
    out[beside[:, :3]] = 0.0  # (a pin that rests on corners only: theirs is all there is)
    out[count > 0] = total[count > 0] / count[count > 0]
    return out


def _nearest(p, a, b, c):
    """(distance, weights of the three corners) from points (n, 3) to triangles (m, 3): (n, m), (n, m, 3)."""
    ab, ac = b - a, c - a
    ap = p[:, None, :] - a[None, :, :]
    d1, d2 = np.einsum("nmk,mk->nm", ap, ab), np.einsum("nmk,mk->nm", ap, ac)
    aa, cc, ac_ab = (ab * ab).sum(1), (ac * ac).sum(1), (ab * ac).sum(1)
    area = np.maximum(aa * cc - ac_ab**2, 1e-300)
    v = (cc * d1 - ac_ab * d2) / area
    w = (aa * d2 - ac_ab * d1) / area
    inside = (v >= 0) & (w >= 0) & (v + w <= 1)
    # (outside of a triangle: the nearest place on one of its three edges)
    along_ab = np.clip(d1 / np.maximum(aa, 1e-300), 0, 1)
    along_ac = np.clip(d2 / np.maximum(cc, 1e-300), 0, 1)
    bc = c - b
    along_bc = np.einsum("nmk,mk->nm", p[:, None, :] - b[None, :, :], bc)
    along_bc = np.clip(along_bc / np.maximum((bc * bc).sum(1), 1e-300), 0, 1)
    zero = np.zeros_like(v)
    tries = [(along_ab, zero), (zero, along_ac), (1 - along_bc, along_bc)]
    best = np.full(v.shape, np.inf)
    bv, bw = zero, zero
    for tv, tw in [(np.where(inside, v, 0), np.where(inside, w, 0))] + tries:
        gap = ap - tv[..., None] * ab[None] - tw[..., None] * ac[None]
        far = np.sqrt((gap * gap).sum(-1))
        nearer = far < best
        best, bv, bw = np.where(nearer, far, best), np.where(nearer, tv, bv), np.where(nearer, tw, bw)
    return best, np.stack([1 - bv - bw, bv, bw], axis=-1)


def across(points, own, mine, faces):
    """What the element faces `faces` (rows of node numbers) carry right across from the nodes `mine`:
    points (n, 3) of all nodes where they are now, own (n,) each node's own share."""
    tri = np.array(triangles(faces), dtype=int).reshape(-1, 3)
    mine = np.asarray(mine, dtype=int)
    out = np.zeros(len(mine))
    tri = tri[(own[tri] > 0).any(axis=1)] if len(tri) else tri
    if not len(tri) or not len(mine):
        return out
    a, b, c = (points[tri[:, k]] for k in range(3))
    size = np.sqrt(np.linalg.norm(np.cross(b - a, c - a), axis=1))
    reach = REACH * size * (2.0 if len(faces[0]) == 6 else 1.0)  # (of the whole face)
    far = reach.max()
    at = points[mine]
    low = np.minimum(np.minimum(a, b), c).min(axis=0) - far
    high = np.maximum(np.maximum(a, b), c).max(axis=0) + far
    close = np.nonzero(((at >= low) & (at <= high)).all(axis=1))[0]
    step = max(1, CHUNK // (len(tri) * 3))
    for start in range(0, len(close), step):
        rows = close[start : start + step]
        gap, weights = _nearest(at[rows], a, b, c)
        gap = np.where(gap <= reach, gap, np.inf)
        best = gap.argmin(axis=1)
        pick = np.arange(len(rows))
        found = np.isfinite(gap[pick, best])
        value = (own[tri[best]] * weights[pick, best]).sum(axis=1)
        out[rows] = np.where(found, value, 0.0)
    return out


def pressure(points, own, pairs):
    """The contact pressure at every node. points: where the nodes are now, own: CalculiX's number at
    each (0 where it gives none), pairs: [(element faces of one side, of the other)] by node rows."""
    own = np.maximum(np.asarray(own, dtype=float), 0.0)
    points = np.asarray(points, dtype=float)
    added = np.zeros(len(own))
    if not own.any():
        return own
    touching = [f for sides in pairs for side in sides for f in side]
    for sides in pairs:
        for side in sides:
            own = rims(points, own, side)
    own = corners(own, touching)
    for sides in pairs:
        for k in (0, 1):
            faces, others = sides[k], sides[1 - k]
            if len(faces) and len(others):
                mine = np.unique(np.concatenate([np.asarray(f, dtype=int) for f in faces]))
                # (a node in two pairs: across from one of them)
                added[mine] = np.maximum(added[mine], across(points, own, mine, others))
    return corners(own + added, touching)
