# SPDX-License-Identifier: LGPL-2.1-or-later
"""How far apart faces surely are, without the kernel (contact.py asks before it measures).

The kernel takes 5 to 100 ms to say how far a sculpted face is from another one, and two parts of some
hundred faces have thousands of pairs whose upright boxes meet: a drag with contact on stood still for
minutes in a big design (2026-12-28). Here each face lies in a few boxes turned the way it
lies (a big curved one in patches), made from the control points of its surface or edges, which always hold
it, or from places on a round one and how far it can bulge between them: so the answer is never too
much, only too little."""

import math

PATCH = 6.0  # mm: a curved face is cut into patches of about this size ...
MOST = 6  # ... at most this many each way
HAIR = 1e-3  # mm: added all round (surfaces without control points of their own are fitted)


class Boxes:
    """The boxes of a part's faces, in the frame the faces are given in."""

    def __init__(self, faces):
        import numpy as np

        made, self.start = [], [0]
        for face in faces:
            made += [_box(points, bulge) for points, bulge in _patches(face)]
            self.start.append(len(made))
        self.start = np.array(self.start)
        self.middle = np.array([m[0] for m in made]).reshape(-1, 3)
        self.axes = np.array([m[1] for m in made]).reshape(-1, 3, 3)  # (rows: the box's axes)
        self.half = np.array([m[2] for m in made]).reshape(-1, 3)


def _box(points, bulge):
    """(middle, axes as rows, half sizes) of a box round the points and `bulge` mm more, lying the way
    they do."""
    import numpy as np

    middle = points.mean(axis=0)
    _u, _s, axes = np.linalg.svd(points - middle, full_matrices=len(points) < 3)
    along = (points - middle) @ axes.T
    low, high = along.min(axis=0), along.max(axis=0)
    return middle + (0.5 * (low + high)) @ axes, axes, 0.5 * (high - low) + HAIR + bulge


def _corners(face):
    import numpy as np

    box = face.BoundBox
    return np.array([tuple(box.getPoint(k)) for k in range(8)])


def _patches(face):
    """[(points, bulge)]: what lies between the points of each, and `bulge` mm round that, holds a piece
    of the face; the pieces hold all of it."""
    import numpy as np

    try:
        kind = face.Surface.TypeId
        if kind == "Part::GeomPlane":
            found = [(_flat(face), 0.0)]
        else:
            found = _round(face, kind) or [(points, 0.0) for points in _curved(face)]
        # (whatever the kernel handed out: the corners of the face must lie in it)
        low = np.min([points.min(axis=0) - bulge for points, bulge in found], axis=0)
        high = np.max([points.max(axis=0) + bulge for points, bulge in found], axis=0)
        spots = np.array([tuple(v.Point) for v in face.Vertexes]).reshape(-1, 3)
        if (spots < low - 1e-3).any() or (spots > high + 1e-3).any():
            return [(_corners(face), 0.0)]
        return found
    except Exception:
        return [(_corners(face), 0.0)]


def _round(face, kind):
    """_patches of a cylinder, a cone, a ball or a ring; None for another face."""
    import numpy as np

    surface = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    across = 0.0  # (the radius the other way: straight)
    if kind == "Part::GeomCylinder":
        around = surface.Radius
    elif kind == "Part::GeomCone":
        around = max(abs(surface.Radius + v * math.sin(surface.SemiAngle)) for v in (v0, v1))
    elif kind == "Part::GeomSphere":
        around = across = surface.Radius
    elif kind == "Part::GeomToroid":
        around, across = surface.MajorRadius + surface.MinorRadius, surface.MinorRadius
    else:
        return None

    def cut(turn, radius):
        """How many pieces that way: none over an eighth of a turn, small ones when it is big."""
        if not radius:
            return 1
        return max(1, int(turn / 0.7854 + 0.999), min(2 * MOST, int(turn * radius / PATCH)))

    nu, nv = cut(u1 - u0, around), cut(v1 - v0, across)
    mu, mv = 3 * nu, 3 * nv if across else 1  # (three steps in each piece)
    spots = np.array(
        [
            [tuple(surface.value(u0 + (u1 - u0) * i / mu, v0 + (v1 - v0) * k / mv)) for k in range(mv + 1)]
            for i in range(mu + 1)
        ]
    )
    bulge = around * (1.0 - math.cos(0.5 * (u1 - u0) / mu))
    bulge += across * (1.0 - math.cos(0.5 * (v1 - v0) / mv))
    step = 3 if across else 1
    return [
        (spots[3 * i : 3 * i + 4, step * k : step * k + step + 1].reshape(-1, 3), bulge)
        for i in range(nu)
        for k in range(nv)
    ]


def _flat(face):
    import numpy as np

    points = []
    for edge in face.OuterWire.Edges:
        if edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment"):
            points += [tuple(v.Point) for v in edge.Vertexes]
        else:
            curve = edge.Curve.toBSpline(*edge.ParameterRange)
            points += [tuple(p) for p in curve.getPoles()]
    return np.array(points, dtype=float).reshape(-1, 3)


def _curved(face):
    import numpy as np

    surface = face.Surface
    u0, u1, v0, v1 = face.ParameterRange
    if surface.TypeId != "Part::GeomBSplineSurface":
        # (all of the surface between those bounds: with the holes in the face it takes seconds)
        made = surface.toShape(u0, u1, v0, v1).toNurbs().Faces[0]
        surface = made.Surface
        u0, u1, v0, v1 = made.ParameterRange
    a0, a1, b0, b1 = surface.bounds()
    u0, u1, v0, v1 = max(u0, a0), min(u1, a1), max(v0, b0), min(v1, b1)

    def parts(along):
        way = sum((q - p).Length for p, q in zip(along, along[1:]))
        return max(1, min(MOST, int(way / PATCH + 0.999)))

    steps = [k / 6.0 for k in range(7)]
    um, vm = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
    nu = parts([surface.value(u0 + t * (u1 - u0), vm) for t in steps])
    nv = parts([surface.value(um, v0 + t * (v1 - v0)) for t in steps])
    out = []
    for i in range(nu):
        for k in range(nv):
            piece = surface.copy()
            piece.segment(
                u0 + (u1 - u0) * i / nu, u0 + (u1 - u0) * (i + 1) / nu,
                v0 + (v1 - v0) * k / nv, v0 + (v1 - v0) * (k + 1) / nv,
            )  # fmt: skip
            out.append(np.array([tuple(p) for row in piece.getPoles() for p in row], dtype=float))
    return out


def apart(one, other, seen, pairs, chunk=40000):
    """How far apart (mm, at least; 0: they may meet) the faces of each pair are. `pairs`: (n, 2)
    numbers of a face of `one` and one of `other`; `seen`: 4 x 4, where other's frame is in one's."""
    import numpy as np

    pairs = np.asarray(pairs, dtype=int).reshape(-1, 2)
    out = np.zeros(len(pairs))
    if not len(pairs):
        return out
    first, second = pairs[:, 0], pairs[:, 1]
    na = one.start[first + 1] - one.start[first]
    nb = other.start[second + 1] - other.start[second]
    middle = other.middle @ seen[:3, :3].T + seen[:3, 3]
    axes = other.axes @ seen[:3, :3].T
    # every patch of the one against every patch of the other
    count = na * nb
    begin = 0
    while begin < len(pairs):
        end = begin + max(1, int(np.searchsorted(np.cumsum(count[begin:]), chunk, side="right")))
        n = count[begin:end]
        which = np.repeat(np.arange(begin, end), n)
        nth = np.arange(int(n.sum())) - np.repeat(np.cumsum(n) - n, n)
        a = one.start[first[which]] + nth // nb[which]
        b = other.start[second[which]] + nth % nb[which]
        gap = _gap(
            one.axes[a], one.half[a], axes[b], other.half[b], middle[b] - one.middle[a]
        )
        found = np.full(end - begin, np.inf)
        np.minimum.at(found, which - begin, gap)
        out[begin:end] = np.maximum(found, 0.0)
        begin = end
    return out


def _gap(a, ha, b, hb, way):
    """The widest gap between two boxes along any of the 15 directions that can tell them apart."""
    import numpy as np

    r = np.einsum("nij,nkj->nik", a, b)  # (axis i of a along axis k of b)
    size = np.abs(r)
    ta, tb = np.einsum("nij,nj->ni", a, way), np.einsum("nij,nj->ni", b, way)
    best = np.maximum(
        (np.abs(ta) - ha - np.einsum("nik,nk->ni", size, hb)).max(axis=1),
        (np.abs(tb) - hb - np.einsum("nik,ni->nk", size, ha)).max(axis=1),
    )
    for i in range(3):
        i1, i2 = (i + 1) % 3, (i + 2) % 3
        for k in range(3):
            k1, k2 = (k + 1) % 3, (k + 2) % 3
            long = np.sqrt(np.maximum(1.0 - r[:, i, k] ** 2, 0.0))
            good = long > 1e-3
            gap = (
                np.abs(ta[:, i2] * r[:, i1, k] - ta[:, i1] * r[:, i2, k])
                - ha[:, i1] * size[:, i2, k]
                - ha[:, i2] * size[:, i1, k]
                - hb[:, k1] * size[:, i, k2]
                - hb[:, k2] * size[:, i, k1]
            )
            best = np.maximum(best, np.where(good, gap / np.where(good, long, 1.0), -np.inf))
    return best


def moved(corners, now, was):
    """The most (mm) each face went from one place of its part (4 x 4) to another: `corners` of the
    boxes round the faces, (n, 8, 3)."""
    import numpy as np

    change = now - was
    way = corners @ change[:3, :3].T + change[:3, 3]
    return np.sqrt((way * way).sum(axis=2)).max(axis=1)
