#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""How hard it is to press and to push aside a small block with a real lattice in it, every wall of it
there: the numbers REAL of Fission180Tests/headless/sim_lattice_check.py, which the softer solid of a
study (fission180/simulation_lattice.py) is held against. No FreeCAD and no CalculiX in it.

    python3 tools/fission180/measure_real_lattice.py "Gyroid:0.30004:1.6:2" ["shape:share:skin mm:cells" ...]

The block is cells x 8 mm and two skins wide, of a solid of 2000 MPa and Poisson's ratio 0.3, between two
plates that do not give; one of them moves 0.01 mm. It is cut into small cubes of two sizes, and the
answer is where the two lead to. A line takes 1 to 5 minutes: the force (N) pressed and pushed aside,
of the real lattice and of the softer solid."""

import math
import os
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # (many threads are slower here, not faster)

import numpy as np  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "src", "Mod", "Fission180"))

from fission180 import lattice_core, lattice_stiffness as stiffness  # noqa: E402

CELL, YOUNG, POISSON, MOVED = 8.0, 2000.0, 0.3, 0.01
CUBES = (8 / 15, 0.32)  # mm
AIR = 2  # layers of nothing round the block
FINER = 4


def held(materials, h, close=1e-4, most=2500):
    """The forces (N) that press the block by MOVED along z and push it aside along x. materials:
    [(filled[k, j, i], 6 x 6 stiffness)]: the block with AIR round it."""
    f = np.float32
    shape = materials[0][0].shape
    cubes = [(part.reshape(-1).astype(f), stiffness._cube(d, h)[0].astype(f)) for part, d in materials]

    def forces(u):
        moves = np.concatenate([stiffness._rolled(u, c, -1).reshape(3, -1) for c in stiffness.CORNER])
        each = sum((k @ moves) * part for part, k in cubes)
        out = np.zeros((3,) + shape, dtype=f)
        for n, corner in enumerate(stiffness.CORNER):
            out += stiffness._rolled(each[3 * n : 3 * n + 3].reshape((3,) + shape), corner, 1)
        return out

    # a first guess of how a solid without end would move (it only makes the search short)
    kz, ky, kx = (2 * np.pi * np.fft.fftfreq(n) for n in shape)
    kx = kx[: shape[2] // 2 + 1]
    phase = np.stack([np.exp(1j * (c[0] * kx[None, None, :] + c[1] * ky[None, :, None]
                                   + c[2] * kz[:, None, None])) for c in stiffness.CORNER])
    k = stiffness._cube(stiffness.solid(1.0, 0.3), h)[0].reshape(8, 3, 8, 3)
    whole = np.einsum("azyx,arbs,bzyx->zyxrs", phase.conj(), k, phase, optimize=True)
    whole[0, 0, 0] = np.eye(3)
    guess = np.linalg.inv(whole)
    guess[0, 0, 0] = np.eye(3) * abs(guess[0, 0, 1]).max()
    guess = np.moveaxis(guess, (3, 4), (0, 1)).astype(np.complex64)

    free = np.ones((shape[0], 1, 1), dtype=f)  # (the corners on the two plates are not)
    free[: AIR + 1] = free[-AIR:] = 0

    def first(r):
        moved = np.einsum("rszyx,szyx->rzyx", guess, np.fft.rfftn(r, axes=(1, 2, 3)), optimize=True)
        return free * np.fft.irfftn(moved.astype(np.complex64), s=shape, axes=(1, 2, 3)).astype(f)

    up = np.clip((np.arange(shape[0]) - AIR) / (shape[0] - 2 * AIR), 0, 1).astype(f)[:, None, None]
    out = []
    for axis in (2, 0):
        u = np.zeros((3,) + shape, dtype=f)
        u[axis] += up
        r = -free * forces(u)
        z = first(r)
        p, size = z.copy(), (r * z).sum(dtype=float)
        end = close * close * size
        for _again in range(most):
            if size <= end:
                break
            q = free * forces(p)
            step = f(size / (p * q).sum(dtype=float))
            u += step * p
            r -= step * q
            z = first(r)
            size, last = (r * z).sum(dtype=float), size
            p = z + f(size / last) * p
        out.append(float(forces(u)[axis][-AIR:].sum(dtype=float)) * MOVED)
    return np.array(out)


def block(shape, share, skin, cells, cube):
    """(forces of the real lattice, forces of the softer solid)."""
    side = cells * CELL + 2 * skin
    n = int(round(side / cube))
    h, many = side / n, n * FINER
    at = (np.arange(many) + 0.5) * h / FINER
    wall = np.minimum(at, side - at)
    deep = np.minimum(np.minimum(wall[None, None, :], wall[None, :, None]), wall[:, None, None]) > skin
    spaces = lattice_core.Pattern(shape, (CELL,) * 3).at(at[None, None, :], at[None, :, None], at[:, None, None])
    far = np.broadcast_to(np.max(np.broadcast_arrays(*spaces), axis=0), (many,) * 3)
    level = np.quantile(far[deep], share)
    there = (far < level - 1e-9).astype(float)
    edge = np.abs(far - level) <= 1e-9
    there[edge] = (share * deep.sum() - there[deep].sum()) / max((edge & deep).sum(), 1)

    def cubes(part):
        out = np.zeros((n + 2 * AIR,) * 3)
        out[AIR:-AIR, AIR:-AIR, AIR:-AIR] = part.reshape(n, FINER, n, FINER, n, FINER).mean(axis=(1, 3, 5))
        return out

    solid = stiffness.solid(YOUNG, POISSON)
    soft = stiffness.stiffness(stiffness.moduli(shape, share, POISSON), YOUNG)
    return (held([(cubes(np.where(deep, there, 1.0)), solid)], h),
            held([(cubes(1.0 - deep), solid), (cubes(deep.astype(float)), soft)], h))


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for asked in sys.argv[1:]:
        shape, *numbers = asked.split(":")
        share, skin, cells = (float(v) for v in numbers)
        coarse, fine = (block(shape, share, skin, cells, cube) for cube in CUBES)
        much = CUBES[1] ** 2 / (CUBES[0] ** 2 - CUBES[1] ** 2)
        real, soft = (b + (b - a) * much for a, b in zip(coarse, fine))
        if not all(math.isfinite(v) for v in (*real, *soft)):
            sys.exit("%s: no answer" % asked)
        print("%s: real %.2f %.2f, softer solid %.2f %.2f (%+.1f %%, %+.1f %%)"
              % (asked, *real, *soft, *(100 * (soft / real - 1))), flush=True)


if __name__ == "__main__":
    main()
