# SPDX-License-Identifier: LGPL-2.1-or-later
"""How stiff a lattice is as a whole: the solid that bends like it when one looks at many cells at
once. No FreeCAD, no Qt: numpy alone. Spec: docs/fission180/dev/briefs/track-together.md, part 4.

One cell that repeats without end is pulled and sheared, and the force that takes is the stiffness of
the lattice (worked_out: small cubes, each filled as much as the lattice fills it, conjugate gradients
with the solid's own answer in Fourier space as the first guess). Two grids give the answer of an
endless fine one: the error falls with the square of the cube's size. That takes a minute a cell, so
the numbers of every shape are kept in TABLE, made by tools/fission180/make_lattice_stiffness.py, and
`moduli` reads between them.

A lattice's stiffness here is six numbers, each a part of the solid's Young's modulus, in the cell's
own directions x, y, z (all shapes are the same along x and y; all but the 2.5D X-Cell also along z):
    a = (C11 + C12) / 2, b = (C11 - C12) / 2, c = C33, d = C44 = C55 (shear yz and zx), e = C66 (xy),
    r = C13 / sqrt(a c)
All but r are more than 0 and r is less than 1 for any stiffness a real thing can have; `moduli` reads
between them in a way that keeps that so (_gives)."""

import math

import numpy as np

from . import lattice_core
from .i18n import tr

NUMBERS = ("a", "b", "c", "d", "e", "r")
LEAST = 0.1  # (thinner walls and struts than that were not worked out: they buckle before they bend)
GRIDS = (24, 32)


# ------------------------------------------------------------------ working one cell out
CORNER = np.array([(i & 1, i >> 1 & 1, i >> 2) for i in range(8)])


def solid(young, poisson):
    """The 6 x 6 stiffness (xx yy zz yz zx xy, whole shear angles) of a solid the same every way."""
    lam = young * poisson / (1 + poisson) / (1 - 2 * poisson)
    mu = young / 2 / (1 + poisson)
    out = np.zeros((6, 6))
    out[:3, :3] = lam
    out[range(6), range(6)] += [2 * mu] * 3 + [mu] * 3
    return out


def _strains(at, h):
    """6 x 24: the strains at a place (0..1 each way) of a cube of side h from its corners' moves."""
    out = np.zeros((6, 24))
    for c, corner in enumerate(CORNER):
        way = [at[k] if corner[k] else 1.0 - at[k] for k in range(3)]
        g = [(1.0 if corner[k] else -1.0) / h * way[(k + 1) % 3] * way[(k + 2) % 3] for k in range(3)]
        for row, column, value in ((0, 0, g[0]), (1, 1, g[1]), (2, 2, g[2]), (3, 1, g[2]), (3, 2, g[1]),
                                   (4, 0, g[2]), (4, 2, g[0]), (5, 0, g[1]), (5, 1, g[0])):
            out[row, 3 * c + column] = value
    return out


def _cube(stiff, h):
    """(24 x 24, 24 x 6): the forces at a cube's corners from their moves, and from an even strain."""
    k, f = np.zeros((24, 24)), np.zeros((24, 6))
    near = 0.5 - 0.5 / math.sqrt(3.0)
    for i in range(8):
        b = _strains([near if c else 1.0 - near for c in CORNER[i]], h)
        k += b.T @ stiff @ b * h**3 / 8.0
        f += b.T @ stiff * h**3 / 8.0
    return k, f


def _rolled(u, corner, way):
    return np.roll(u, tuple(way * corner[::-1]), (1, 2, 3)) if corner.any() else u


def endless(filled, stiff, cases=range(6), close=1e-3, most=2000):
    """The 6 x 6 stiffness of a cell (1 x 1 x 1) that repeats without end. filled[k, j, i]: what part
    of each small cube is solid; stiff: the solid's stiffness; cases: the columns to work out."""
    n = filled.shape[0]
    h, flat = 1.0 / n, filled.reshape(-1).astype(float)
    k, f = _cube(stiff, h)

    def gather(u):
        return np.concatenate([_rolled(u, c, -1).reshape(3, -1) for c in CORNER])

    def scatter(forces):
        out = np.zeros((3, n, n, n))
        for c, corner in enumerate(CORNER):
            out += _rolled(forces[3 * c : 3 * c + 3].reshape(3, n, n, n), corner, 1)
        return out

    turn = 2.0 * np.pi * np.fft.fftfreq(n)
    half = turn[: n // 2 + 1]
    phase = np.stack([np.exp(1j * (c[0] * half[None, None, :] + c[1] * turn[None, :, None]
                                   + c[2] * turn[:, None, None])) for c in CORNER])
    whole = np.einsum("azyx,arbs,bzyx->zyxrs", phase.conj(), k.reshape(8, 3, 8, 3), phase, optimize=True)
    whole[0, 0, 0] = np.eye(3)
    guess = np.linalg.inv(whole)
    guess[0, 0, 0] = 0.0
    guess = np.moveaxis(guess, (3, 4), (0, 1))

    def first(r):
        moved = np.einsum("rszyx,szyx->rzyx", guess, np.fft.rfftn(r, axes=(1, 2, 3)), optimize=True)
        return np.fft.irfftn(moved, s=(n, n, n), axes=(1, 2, 3))

    out = np.zeros((6, 6))
    for case in cases:
        r = -scatter(np.outer(f[:, case], flat))
        u, z = np.zeros_like(r), first(r)
        p, size = z.copy(), float((r * z).sum())
        end = close * close * size
        for _again in range(most):
            if size <= end:
                break
            q = scatter((k @ gather(p)) * flat)
            step = size / float((p * q).sum())
            u += step * p
            r -= step * q
            z = first(r)
            size, last = float((r * z).sum()), size
            p = z + size / last * p
        out[:, case] = f.T @ (gather(u) * flat).sum(axis=1) + stiff[:, case] * flat.sum() * h**3
    return out


def cell(shape, share, n, finer=4):
    """filled[k, j, i] of `endless`: one cell of a shape with `share` of it solid."""
    many = n * finer
    at = (np.arange(many) + 0.5) / many
    spaces = lattice_core.Pattern(shape, (1.0, 1.0, 1.0)).own(at[None, None, :], at[None, :, None],
                                                              at[:, None, None])
    far = np.broadcast_to(np.max(np.broadcast_arrays(*spaces), axis=0), (many,) * 3)
    level = np.sort(far, axis=None)[min(int(share * far.size), far.size - 1)]
    inside = (far < level - 1e-9).astype(float)
    # (struts have many places at the very same distance: so much of each that the share is exact)
    edge = np.abs(far - level) <= 1e-9
    inside[edge] = (share * inside.size - inside.sum()) / edge.sum()
    return inside.reshape(n, finer, n, finer, n, finer).mean(axis=(1, 3, 5))


def is_cubic(shape):
    return shape != "2.5D X-Cell"


def worked_out(shape, share, poisson, grids=GRIDS):
    """The six NUMBERS of a shape, worked out on two grids and carried on to an endless fine one."""
    cases = (0, 3) if is_cubic(shape) else (0, 2, 3, 5)
    found = [endless(cell(shape, share, n), solid(1.0, poisson), cases) for n in grids]
    much = grids[1] ** -2.0 / (grids[0] ** -2.0 - grids[1] ** -2.0)
    return _numbers(found[1] + (found[1] - found[0]) * much, is_cubic(shape))


def _numbers(c, cubic):
    a, b = (c[0, 0] + c[1, 0]) / 2.0, (c[0, 0] - c[1, 0]) / 2.0
    third, side = (c[0, 0], c[1, 0]) if cubic else (c[2, 2], (c[2, 0] + c[0, 2]) / 2.0)
    return (a, b, third, c[3, 3], c[3, 3] if cubic else c[5, 5], side / math.sqrt(a * third))


# ------------------------------------------------------------------ the numbers that are kept
SHARES = (0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.65, 0.8)
POISSONS = (0.25, 0.35, 0.45)


def _gives(numbers):
    """The six numbers told as how much the thing gives, which is what is read between: with s the
    inverse of the stiffness, the logarithms of s11 + s12, s11 - s12, s33, s44 and s66, and
    s13 / sqrt((s11 + s12) s33 / 2). (The stiffness itself runs away as a solid's Poisson's ratio comes
    near 0.5, and a light lattice's does not: read between, that was 4 to 8 % wrong.)"""
    s = np.linalg.inv(stiffness(numbers))
    plane = s[0, 0] + s[0, 1]
    logs = [math.log(v) for v in (plane, s[0, 0] - s[0, 1], s[2, 2], s[3, 3], s[5, 5])]
    return np.array(logs + [s[0, 2] / math.sqrt(plane * s[2, 2] / 2.0)])


def _from_gives(gives, cubic):
    """The six NUMBERS back again (cubic: the same along x, y and z, to the last digit)."""
    plane, across, third, shear, flat = (math.exp(v) for v in gives[:5])
    side = min(max(float(gives[5]), -0.999), 0.999) * math.sqrt(plane * third / 2.0)
    if cubic:
        third, side, flat = (plane + across) / 2.0, (plane - across) / 2.0, shear
    s = np.zeros((6, 6))
    s[0, 0] = s[1, 1] = (plane + across) / 2.0
    s[0, 1] = s[1, 0] = (plane - across) / 2.0
    s[0, 2] = s[1, 2] = s[2, 0] = s[2, 1] = side
    s[2, 2], s[3, 3], s[4, 4], s[5, 5] = third, shear, shear, flat
    return _numbers(np.linalg.inv(s), cubic)


def _read(x, xs, ys):
    """Between the values ys at xs: the cubic through the four nearest (all of them when fewer)."""
    first = min(max(int(np.searchsorted(xs, x)) - 2, 0), max(len(xs) - 4, 0))
    xs, ys = xs[first : first + 4], ys[first : first + 4]
    total = 0.0
    for i, y in enumerate(ys):
        total = total + y * math.prod((x - xs[j]) / (xs[i] - xs[j]) for j in range(len(xs)) if j != i)
    return total


def moduli(shape, share, poisson):
    """The six NUMBERS of a shape with `share` of its inside solid, for a solid of this Poisson's ratio
    and a Young's modulus of 1. Raises LatticeError where they were not worked out."""
    from .lattice_stiffness_data import TABLE

    if shape not in TABLE:
        raise lattice_core.LatticeError(tr("The stiffness of a {shape} lattice is not known.", shape=shape))
    if not LEAST - 1e-9 <= share <= 1.0:
        raise lattice_core.LatticeError(
            tr("Its inside is {solid} % solid: below {least} % the walls or struts are so thin that they buckle, "
            "which is not worked out.", solid="%.1f" % (100.0 * share), least="%.0f" % (100.0 * LEAST)))
    poisson = min(max(float(poisson), 0.0), 0.49)
    at = np.log(np.array(SHARES + (1.0,)))
    found = []
    for nu, rows in zip(POISSONS, TABLE[shape]):
        own = _gives(_numbers(solid(1.0, nu), True))
        ys = np.array([_gives(row) for row in rows] + [own])
        found.append(_read(math.log(share), at, ys) - own)  # (against the solid, known for any ratio)
    out = _read(poisson, np.array(POISSONS), found) + _gives(_numbers(solid(1.0, poisson), True))
    return _from_gives(out, is_cubic(shape))


def stiffness(numbers, young=1.0):
    """The 6 x 6 stiffness (xx yy zz yz zx xy, whole shear angles) of six NUMBERS."""
    a, b, c, d, e, r = numbers
    side = r * math.sqrt(a * c)
    out = np.zeros((6, 6))
    out[0, 0] = out[1, 1] = a + b
    out[0, 1] = out[1, 0] = a - b
    out[0, 2] = out[1, 2] = out[2, 0] = out[2, 1] = side
    out[2, 2], out[3, 3], out[4, 4], out[5, 5] = c, d, d, e
    return out * float(young)


def constants(numbers, young=1.0):
    """{"E": (x, y, z), "G": (yz, zx, xy), "nu": (xy, xz, yz)} of six NUMBERS: what a data sheet gives."""
    s = np.linalg.inv(stiffness(numbers, young))
    return {
        "E": tuple(1.0 / s[k, k] for k in range(3)),
        "G": tuple(1.0 / s[k, k] for k in range(3, 6)),
        "nu": (-s[0, 1] / s[0, 0], -s[0, 2] / s[0, 0], -s[1, 2] / s[1, 1]),
    }
