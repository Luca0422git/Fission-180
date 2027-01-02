# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: does a form's smooth surface cross or touch itself (no Qt, no FreeCAD: numpy only).

crossings(cage) -> the cage's faces whose surface runs through another part of the same body, folds back
through the face beside it or through itself. Two bodies may overlap: that is not a crossing.
touches(cage) -> the faces that only lie against another part of a closed body (a wall of no thickness).
note(cage) says it in a sentence ('' when all is well).

First a quick look over the whole surface finds pairs of faces that may cross: those apart whose small
triangles come near each other, and neighbours (and faces alone) round which the surface turns by more than
a right angle, since only there it can come back to itself. Then those faces alone are looked at
closely. So a thin wall is not taken for a crossing because of coarse triangles, and a small fold is
found."""

import numpy as np

from . import form_cage as fc
from . import form_subdiv as fs
from .i18n import trn

QUICK, CLOSE = 2, 4  # how fine: every face as 16 small ones, a suspected one as 256
MANY = 600  # faces to look at closely: with more of them a step coarser
TURNED = 0.1  # the cosine of the angle from the middle direction above which a face has turned away
CLOSER = 1e-7  # of the body's size: nearer than this two faces touch


def crossings(cage, together=False):
    """A sorted list of face numbers ([]: the surface does not cross itself). together: bodies that run
    through each other count too."""
    return _found(cage, together)[0]


def touches(cage):
    """The same for faces that lie against another part of the same closed body without going through."""
    return _found(cage, False)[1]


def _found(cage, together=False):
    if not cage.faces:
        return [], []
    pairs, source = _suspects(cage, together)
    if not len(pairs):
        return [], []
    return _looked_at(cage, pairs, source, not together and cage.is_closed())


def _pieces(cage, together):
    piece = np.zeros(len(cage.faces), dtype=np.int64)
    if not together:
        for number, faces in enumerate(cage.bodies()):
            piece[faces] = number
    return piece


def _suspects(cage, together):
    """(m, 2) small faces (of the surface QUICK steps finer) that may cross, and the cage's face under
    each small face."""
    count, touching, piece = len(cage.faces), _touching(cage), _pieces(cage, together)
    made = fs.Refined(cage, QUICK)
    corner, source = made.points[made.quads], made.source
    order = np.argsort(source, kind="stable")  # (a face's small ones may lie apart, with T points)
    first = np.searchsorted(source[order], np.arange(count + 1))
    low, high = corner.min(axis=1), corner.max(axis=1)
    size = float(np.ptp(made.points, axis=0).max()) or 1.0
    # neighbours, and each face with itself: only where the surface turns far round
    a, b = np.arange(count), np.arange(count)
    if len(touching):
        a, b = np.concatenate([a, touching // count]), np.concatenate([b, touching % count])
    turned = _turned(corner, source, order, first, a, b, size)
    near = np.stack([a[turned], b[turned]], axis=1)
    # all others: where small faces come nearer than the coarseness of both
    room = np.minimum(0.08 * (high - low).max(axis=1), 0.01 * size)[:, None] + CLOSER * size
    low, high = (low - room)[order], (high + room)[order]
    far = _boxes_meet(np.minimum.reduceat(low, first[:-1]), np.maximum.reduceat(high, first[:-1]), piece, touching)
    rows = np.concatenate([near, far])
    out = [np.zeros((0, 2), dtype=np.int64)]
    for start in range(0, len(rows), 4000):
        t, u = _blocks_meet(rows[start : start + 4000], first, low, high)
        out.append(np.stack([order[t], order[u]], axis=1))
    return np.concatenate(out), source


def _turned(corner, source, order, first, a, b, size):
    """For each pair of faces: does the surface over both turn away from their middle direction."""
    way = np.cross(corner[:, 2] - corner[:, 0], corner[:, 3] - corner[:, 1])[order]
    whole = np.add.reduceat(way, first[:-1])
    long = np.linalg.norm(way, axis=1)
    flat = long > 1e-12 * size**2  # (one of no size has no direction)
    way = way / np.where(flat, long, 1.0)[:, None]
    out = np.zeros(len(a), dtype=bool)
    for start in range(0, len(a), 20000):
        one, two = a[start : start + 20000], b[start : start + 20000]
        middle = whole[one] + np.where((one != two)[:, None], whole[two], 0.0)
        middle = middle / np.maximum(np.linalg.norm(middle, axis=1), 1e-300)[:, None]
        for face in (one, two):
            n = np.diff(first)[face]
            row = np.repeat(np.arange(len(face)), n)
            at = np.repeat(first[face] - np.cumsum(n) + n, n) + np.arange(n.sum())
            off = flat[at] & (np.einsum("ij,ij->i", way[at], middle[row]) < TURNED)
            out[start + row[off]] = True
    return out


def _looked_at(cage, pairs, source, touch):
    """(faces that cross, faces that only touch) of these pairs of small faces, looked at closely."""
    count, blocks = len(cage.faces), np.unique(pairs)
    keep, part, number = _round_about(cage, np.unique(source[blocks]), source)
    deep = CLOSE if len(keep) <= MANY else CLOSE - 1
    made = fs.Refined(part, deep)
    many = 4 ** (deep - QUICK)
    # the small faces of `pairs` are, in `part`, the ones of these numbers: `many` finer ones under each
    q = made.quads[(number[blocks][:, None] * many + np.arange(many)).ravel()]
    tri = np.stack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]], axis=1).reshape(-1, 3)
    corner = made.points[tri]
    size = float(np.ptp(cage.points, axis=0).max()) or 1.0
    low, high = corner.min(axis=1) - CLOSER * size, corner.max(axis=1) + CLOSER * size
    first = 2 * many * np.arange(len(blocks) + 1)
    pairs = np.searchsorted(blocks, pairs)
    under = source[blocks]
    ok = ((np.minimum.reduceat(low, first[:-1])[pairs[:, 0]] < np.maximum.reduceat(high, first[:-1])[pairs[:, 1]])
          & (np.minimum.reduceat(low, first[:-1])[pairs[:, 1]] < np.maximum.reduceat(high, first[:-1])[pairs[:, 0]])
          ).all(axis=1)  # fmt: skip
    pairs = pairs[ok]
    crossed, against = np.zeros(count, dtype=bool), np.zeros(count, dtype=bool)
    for start in range(0, len(pairs), 1000):
        a, b = _triangle_pairs(pairs[start : start + 1000], first, low, high)
        # (triangles that share a point always touch there)
        apart = ~(tri[a][:, :, None] == tri[b][:, None, :]).any(axis=(1, 2))
        a, b = a[apart], b[apart]
        if not len(a):
            continue
        hit = _cross(corner, a, b, size)
        crossed[under[np.concatenate([a[hit], b[hit]]) // (2 * many)]] = True
        if touch:
            lies = _against(corner, a, b, CLOSER * size)
            against[under[np.concatenate([a[lies], b[lies]]) // (2 * many)]] = True
    return np.nonzero(crossed)[0].tolist(), np.nonzero(against & ~crossed)[0].tolist()


def _round_about(cage, faces, source):
    """(the cage's faces that say how the surface runs over `faces`, a cage of them alone, the number each
    small face of the whole has there)."""
    from . import form_tools

    count = len(cage.faces)
    everything = np.arange(count), cage, np.arange(len(source))
    if cage.tees or cage.knots:  # (a line of one face may run on over the others)
        return everything
    around, keep = cage.around(), set(faces.tolist())
    for _ in range(2):
        keep = {g for f in keep for p in cage.faces[f] for g in around[p]}
    if 2 * len(keep) > count:
        return everything
    keep, bare = np.array(sorted(keep)), cage.copy()
    bare.symmetry = []
    own = np.isin(source, keep)
    number = np.cumsum(own) - 1  # (small faces come in the order of the cage's faces)
    return keep, form_tools.part(bare, keep.tolist())[0], number


def note(cage):
    """What the timeline says about a form that crosses or touches itself ('': it does not)."""
    found, against = _found(cage)
    if not found and not against:
        return ""
    if found:
        return trn(
            "The form crosses itself at {n} of its faces, so it is no solid but a surface body. Edit the "
            "form and pull those faces apart: then it is a solid again.",
            "The form crosses itself at {n} of its faces, so it is no solid but a surface body. Edit the "
            "form and pull those faces apart: then it is a solid again.",
            len(found),
        )
    return trn(
        "The form touches itself at {n} of its faces, so it is no solid but a surface body. Edit the "
        "form and pull those faces apart: then it is a solid again.",
        "The form touches itself at {n} of its faces, so it is no solid but a surface body. Edit the "
        "form and pull those faces apart: then it is a solid again.",
        len(against),
    )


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


def _boxes_meet(low, high, piece, touching):
    """(m, 2) faces a < b of one body whose boxes meet and that have no point in common."""
    count = len(low)
    # sorted along the longest way, a face can only meet those that begin before it ends
    way = int(np.argmax(high.max(axis=0) - low.min(axis=0))) if count else 0
    order = np.argsort(low[:, way], kind="stable")
    low, high, piece = low[order], high[order], piece[order]
    out = [np.zeros((0, 2), dtype=np.int64)]
    for start in range(0, count, 100):
        stop = min(start + 100, count)
        end = int(np.searchsorted(low[:, way], high[start:stop, way].max()))
        meet = piece[start:stop, None] == piece[None, start:end]
        for k in range(3):
            meet &= low[start:stop, None, k] < high[None, start:end, k]
            meet &= low[None, start:end, k] < high[start:stop, None, k]
        a, b = np.nonzero(meet)
        keep = a < b
        out.append(np.sort(np.stack([order[a[keep] + start], order[b[keep] + start]], axis=1), axis=1))
    pairs = np.concatenate(out)
    pairs = pairs[np.lexsort((pairs[:, 1], pairs[:, 0]))]
    return pairs[~np.isin(pairs[:, 0] * count + pairs[:, 1], touching)]


def _blocks_meet(pairs, first, low, high):
    """The small faces of the paired faces whose own boxes meet, each two once."""
    a, b = _triangle_pairs(pairs, first, low, high)
    once = a <= b
    return np.concatenate([a[once], b[~once]]), np.concatenate([b[once], a[~once]])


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


def _against(corner, a, b, near):
    """Which pairs of triangles lie against each other: a corner of one on the other."""
    hit = np.zeros(len(a), dtype=bool)
    for one, two in ((a, b), (b, a)):
        t = corner[two]
        u, v = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        normal = np.cross(u, v)
        whole = np.maximum(np.einsum("ij,ij->i", normal, normal), 1e-300)
        for i in range(3):
            at = corner[one][:, i] - t[:, 0]
            off = np.abs(np.einsum("ij,ij->i", at, normal)) / np.sqrt(whole)
            x = np.einsum("ij,ij->i", np.cross(at, v), normal) / whole
            y = np.einsum("ij,ij->i", np.cross(u, at), normal) / whole
            hit |= (off < near) & (x > -1e-9) & (y > -1e-9) & (x + y < 1 + 1e-9)
    return hit
