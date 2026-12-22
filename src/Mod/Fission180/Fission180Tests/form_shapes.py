# SPDX-License-Identifier: LGPL-2.1-or-later
"""Cages the form tests share (numpy only)."""

import numpy as np

from fission180 import form_cage as fc, form_knots


def ring(large=20.0, small=6.0, around=8, across=6):
    """A torus-like ring: closed both ways, no star points."""
    points = []
    for i in range(around):
        a = 2 * np.pi * i / around
        for j in range(across):
            b = 2 * np.pi * j / across
            r = large + small * np.cos(b)
            points.append((r * np.cos(a), r * np.sin(a), small * np.sin(b)))
    at = lambda i, j: (i % around) * across + j % across  # noqa: E731
    return fc.Cage(points, [(at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1))
                            for i in range(around) for j in range(across)])  # fmt: skip


def star(n, radius=10.0, height=8.0, dome=3.0):
    """A closed cushion with a point of n edges in the middle of its top and of its bottom."""
    points, rows = [], []
    for z in (height / 2, -height / 2):
        row = []
        for i in range(2 * n):
            a, r = np.pi * i / n, radius * (1.0 if i % 2 else 0.8)
            row.append(len(points))
            points.append((r * np.cos(a), r * np.sin(a), z))
        rows.append(row)
        row.append(len(points))
        points.append((0.0, 0.0, z + (dome if z > 0 else -dome)))
    faces, (top, low) = [], rows
    for i in range(n):
        a, b, c = 2 * i, 2 * i + 1, (2 * i + 2) % (2 * n)
        faces += [(top[-1], top[a], top[b], top[c]), (low[-1], low[c], low[b], low[a])]
        faces += [(low[a], low[b], top[b], top[a]), (low[b], low[c], top[c], top[b])]
    return fc.Cage(points, faces)


def pulled(n=4, size=20.0, pull=15.0):
    """A box with one face of its top drawn out as new faces (Edit Form with Alt held)."""
    cage = fc.box(size, size, size, (n, n, n))
    face = max(range(len(cage.faces)), key=lambda f: (
        round(cage.points[list(cage.faces[f])][:, 2].min(), 6),
        -abs(cage.points[list(cage.faces[f])][:, :2].mean(axis=0) - (size / n / 2,) * 2).sum()))  # fmt: skip
    old = cage.faces[face]
    count = len(cage.points)
    points = np.vstack([cage.points, cage.points[list(old)] + (0, 0, pull)])
    new = [count + i for i in range(4)]
    faces = [f for i, f in enumerate(cage.faces) if i != face] + [tuple(new)]
    faces += [(old[i], old[(i + 1) % 4], new[(i + 1) % 4], new[i]) for i in range(4)]
    return fc.Cage(points, faces)


def level_edges(cage, z):
    """The edges that lie at height z."""
    p = cage.points
    return [e for e in cage.edges() if abs(p[e[0], 2] - z) < 1e-9 and abs(p[e[1], 2] - z) < 1e-9]


def creased_ring(n=4, size=20.0):
    """A box with a crease all round its middle."""
    cage = fc.box(size, size, size, (n, n, n))
    return fc.Cage(cage.points, cage.faces, level_edges(cage, 0.0))


def creased_top(n=4, size=20.0):
    """A box whose top is held sharp all round: its rim passes the box's corners (3 edges each)."""
    cage = fc.box(size, size, size, (n, n, n))
    p, h = cage.points, size / 2 - 1e-9
    ring_ = [e for e in level_edges(cage, size / 2)
             if any((abs(p[list(e), d]) > h).all() for d in (0, 1))]  # fmt: skip
    return fc.Cage(cage.points, cage.faces, ring_)


def mouse():
    """A computer mouse: a box of 4 x 6 x 2, domed, narrowed, its bottom flat and its edge sharp."""
    cage = fc.box(60, 110, 30, (4, 6, 2))
    p = cage.points.copy()
    y = p[:, 1] / 55.0
    up = p[:, 2] > -14.9
    p[:, 0] *= 1.0 - 0.18 * y**2 - 0.08 * (p[:, 2] / 15.0 + 1) * (1 - y**2)
    p[up, 2] += (8.0 * (1 - y**2) - 6.0 * y - 0.004 * p[:, 0] ** 2)[up]
    out = fc.Cage(p, cage.faces)
    x_end, bottom = [], level_edges(fc.Cage(cage.points, cage.faces), -15.0)
    for e in bottom:
        q = cage.points[list(e)]
        if (abs(q[:, 0]) > 29.9).all() or (abs(q[:, 1]) > 54.9).all():
            x_end.append(e)
    return fc.Cage(out.points, out.faces, x_end)


def dome(n=4, size=30.0):
    cage = fc.sheet(size, size, (n, n))
    p = cage.points.copy()
    p[:, 2] = 8.0 * (1 - (p[:, 0] / size * 2) ** 2) * (1 - (p[:, 1] / size * 2) ** 2)
    return fc.Cage(p, cage.faces)


def _wavy(cage, by=0.6):
    """The same cage with its points a little out of line, so that nothing is right by symmetry."""
    p = cage.points
    move = np.stack([np.sin(p[:, 1] * 0.7 + p[:, 2]), np.cos(p[:, 0] * 0.9 - p[:, 2] * 0.4),
                     np.sin(p[:, 0] * 0.5 + p[:, 1] * 1.1)], axis=1)  # fmt: skip
    return cage.copy(p + by * move)


def crease_ends(size=20.0):
    """A crease along half of the middle of a box's top: it ends in the middle of the surface."""
    cage = fc.box(size, size, size, (4, 4, 4))
    row = [e for e in level_edges(cage, size / 2)
           if (abs(cage.points[list(e), 1]) < 1e-9).all() and cage.points[list(e), 0].max() < 1e-9]  # fmt: skip
    return _wavy(fc.Cage(cage.points, cage.faces, row))


def crease_meets(size=20.0):
    """Two creases on a box's top that meet as a T."""
    cage = fc.box(size, size, size, (4, 4, 4))
    p = cage.points
    row = [e for e in level_edges(cage, size / 2)
           if (abs(p[list(e), 1]) < 1e-9).all()
           or ((abs(p[list(e), 0]) < 1e-9).all() and p[list(e), 1].min() > -1e-9)]  # fmt: skip
    return _wavy(fc.Cage(cage.points, cage.faces, row))


def held_point(size=20.0):
    """A point in the middle of a box's top held sharp."""
    cage = fc.box(size, size, size, (4, 4, 4))
    p = cage.points
    cage.corners.add(int(np.argmin(np.linalg.norm(p - (0, 0, size / 2), axis=1))))
    return _wavy(cage)


def line_part_way(at=0.5, n=4):
    """A box with a short line on its top that ends in a T point at both ends, put in Exact."""
    cage = _wavy(fc.box(20, 20, 20, (n, n, n)))
    p = fc.box(20, 20, 20, (n, n, n)).points
    row = [e for e in level_edges(cage.copy(p), 10.0)
           if (abs(p[list(e), 0]) < 1e-9).all() and (abs(p[list(e), 1]) < 5.1).all()]  # fmt: skip
    return form_knots.insert(cage, row, at)[0]


def simple_line(size=20.0):
    """The same put in by hand without moving a point (Insert Edge, Simple): a T point at each end on
    straight sides, no knots given."""
    cage = fc.box(size, size, size, (4, 4, 4))
    face = next(f for f in cage.faces if (cage.points[list(f), 2] > 9.9).all())
    p = np.vstack([cage.points, cage.points[list(face)][[0, 3]].mean(axis=0),
                   cage.points[list(face)][[1, 2]].mean(axis=0)])  # fmt: skip
    a, b, c, d = face
    q, r = len(p) - 2, len(p) - 1
    faces = [f for f in cage.faces if f != face] + [(a, b, r, q), (q, r, c, d)]
    return _wavy(fc.Cage(p, faces, tees={q: (a, d), r: (b, c)}))


def all_shapes():
    return {
        "box 2 x 2 x 2": fc.box(20, 20, 20, (2, 2, 2)),
        "box 1 x 1 x 1": fc.box(20, 20, 20, (1, 1, 1)),
        "box 10 x 10 x 10": fc.box(20, 20, 20, (10, 10, 10)),
        "one face pulled out": pulled(),
        "creased ring": creased_ring(),
        "creased top": creased_top(),
        "mouse": mouse(),
        "sheet": dome(),
        "ring": ring(),
        "crease that ends": crease_ends(),
        "creases as a T": crease_meets(),
        "point held": held_point(),
        "box out of line": _wavy(fc.box(20, 20, 20, (3, 3, 3))),
        "pulled out of line": _wavy(pulled()),
        "star of 8 out of line": _wavy(star(8)),
        "line part way": line_part_way(),
        "line at 0.3": line_part_way(0.3),
        "simple line": simple_line(),
        "line beside star points": form_knots.insert(_wavy(star(5)), [(1, 2), (2, 13)], -0.5)[0],
        "star of 3": star(3),
        "star of 5": star(5),
        "star of 6": star(6),
        "star of 8": star(8),
    }
