#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""How hard it is to press and to push aside a small block with a real lattice in it, every wall of it
there: the numbers REAL of Fission180Tests/headless/sim_lattice_check.py, which the softer solid of a
study (fission180/simulation_lattice.py) is held against. No FreeCAD and no CalculiX in it.

    python3 tools/fission180/measure_real_lattice.py "Gyroid:0.30004:1.6:2" ["shape:share:skin mm:cells" ...]
    python3 tools/fission180/measure_real_lattice.py "Gyroid:0.3:1.6:2:blend=1:drain=3:side"

The second way takes the triangles the Volumetric Lattice step itself makes (share: its Solidity), with a Blend
Distance and Drain Holes of that many mm: from below, into the face that is held, or through a side
("made": with neither). Anywhere: ":move=0,0,4": a corner of a cell is there, from the block's own corner;
":turn=0,45,0": the cells turned about x, then y, then z.

The block is cells x 8 mm and two skins wide (cells: 2, or 3x3x1 along X, Y and Z), of a solid of 2000 MPa
and Poisson's ratio 0.3, between two plates that do not give; one of them moves 0.01 mm. It is cut into small cubes of two sizes, and the
answer is where the two lead to. A line takes 1 to 5 minutes: the force (N) pressed and pushed aside,
of the real lattice and of the softer solid."""

import math
import os
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # (many threads are slower here, not faster)

import numpy as np  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "src", "Mod", "Fission180"))

from fission180 import lattice_core, lattice_drain_core, lattice_stiffness as stiffness  # noqa: E402

CELL, YOUNG, POISSON, MOVED = 8.0, 2000.0, 0.3, 0.01
CUBES = tuple(float(v) for v in os.environ.get("CUBES", "0.5333333333 0.32").split())  # mm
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


BOX = np.array([(0, 3, 1), (0, 2, 3), (4, 7, 6), (4, 5, 7), (0, 5, 4), (0, 1, 5),
                (2, 7, 3), (2, 6, 7), (0, 6, 2), (0, 4, 6), (1, 7, 5), (1, 3, 7)])


def made(shape, share, skin, cells, move, turn, blend, drain, aside):
    """The step's own triangles of such a block: (points, faces, the share of the inside they fill)."""
    a, b, c = cells * CELL + 2 * skin
    points = np.array([(x, y, z) for z in (0.0, c) for y in (0.0, b) for x in (0.0, a)])
    box = BOX if lattice_core._volume(points, BOX) > 0 else BOX[:, ::-1]
    holes = None
    if drain:
        wall = box[(points[box][:, :, 0] == 0.0).all(axis=1)]
        holes = lattice_drain_core.Drain(drain, (points, wall) if aside else None)
    points, faces, facts = lattice_core.make(
        points, box, lattice_core.Pattern(shape, (CELL,) * 3, move, turning(turn)), lattice_core.Even(share), skin, "High",
        blend=blend, drain=holes)
    deep = np.prod(cells * CELL)
    filled = (abs(lattice_core._volume(points, faces)) - (a * b * c - deep)) / deep
    print("%s %s: solidity %.4f, the walls' own part %.3f, %d empty spaces, %d drain holes, %d stay closed"
          % (shape, share, filled, facts["part"], facts["spaces"], facts["holes"], facts["left"]), flush=True)
    return points, faces, filled


def turning(degrees):
    """Turned about x, then y, then z, as the lattice step does it: the columns are the cell's own directions."""
    turn = np.eye(3)
    for axis, angle in enumerate(degrees):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        i, j = (axis + 1) % 3, (axis + 2) % 3
        one = np.eye(3)
        one[i, i] = one[j, j] = c
        one[j, i], one[i, j] = s, -s
        turn = one @ turn
    return turn


def turned(stiff, turn):
    """A 6 x 6 stiffness (xx yy zz yz zx xy) of cells turned like that, along the block's x, y and z."""
    where = [(0, 0), (1, 1), (2, 2), (1, 2), (2, 0), (0, 1)]
    whole = np.zeros((3, 3, 3, 3))
    for m, (i, j) in enumerate(where):
        for n, (k, l) in enumerate(where):
            for a, b in {(i, j), (j, i)}:
                for c, d in {(k, l), (l, k)}:
                    whole[a, b, c, d] = stiff[m, n]
    whole = np.einsum("ai,bj,ck,dl,ijkl->abcd", turn, turn, turn, turn, whole, optimize=True)
    return np.array([[whole[i, j, k, l] for k, l in where] for i, j in where])


_SOFT = {}


def block(shape, share, skin, cells, cube, move=(0, 0, 0), turn=(0, 0, 0), mesh=None):
    """(forces of the real lattice, forces of the softer solid). move: where a corner of a cell is, from the
    block's own; turn: of the cells, about x, y and z (degrees); mesh: made()."""
    sides = cells * CELL + 2 * skin
    n = np.round(sides / cube).astype(int)
    h, many = sides[0] / n[0], n * FINER
    if np.abs(n * h - sides).max() > 1e-6:
        sys.exit("Cubes of %.3f mm do not fill %s mm" % (h, sides))
    x, y, z = ((np.arange(k) + 0.5) * h / FINER for k in many)
    wall = [np.minimum(at, side - at) for at, side in zip((x, y, z), sides)]
    deep = np.minimum(np.minimum(wall[0][None, None, :], wall[1][None, :, None]), wall[2][:, None, None]) > skin
    pattern = lattice_core.Pattern(shape, (CELL,) * 3, move, turning(turn))
    spaces = pattern.at(x[None, None, :], y[None, :, None], z[:, None, None])
    far = np.broadcast_to(np.max(np.broadcast_arrays(*spaces), axis=0), many[::-1])
    level = np.quantile(far[deep], share)
    there = (far < level - 1e-9).astype(float)
    edge = np.abs(far - level) <= 1e-9
    there[edge] = (share * deep.sum() - there[deep].sum()) / max((edge & deep).sum(), 1)
    real = np.where(deep, there, 1.0)
    if mesh is not None:
        points, faces, share = mesh
        grid = lattice_core.Grid(np.full(3, x[0]), h / FINER, many)
        real = (lattice_core.winding(points, faces, grid) > 0).astype(float)

    def cubes(part):
        out = np.zeros(n[::-1] + 2 * AIR)
        out[AIR:-AIR, AIR:-AIR, AIR:-AIR] = part.reshape(n[2], FINER, n[1], FINER, n[0], FINER).mean(axis=(1, 3, 5))
        return out

    solid = stiffness.solid(YOUNG, POISSON)
    key = shape, round(share, 5), tuple(sides), cube, tuple(turn)
    if key not in _SOFT:
        soft = turned(stiffness.stiffness(stiffness.moduli(shape, share, POISSON), YOUNG), turning(turn))
        _SOFT[key] = held([(cubes(1.0 - deep), solid), (cubes(deep.astype(float)), soft)], h)
    return held([(cubes(real), solid)], h), _SOFT[key]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for asked in sys.argv[1:]:
        shape, share, skin, cells, *more = asked.split(":")
        share, skin = float(share), float(skin)
        cells = np.array([float(v) for v in (cells.split("x") if "x" in cells else [cells] * 3)])
        mesh, also = None, dict(m.split("=") for m in more if "=" in m)
        move, turn = ([float(v) for v in also.get(k, "0,0,0").split(",")] for k in ("move", "turn"))
        if "blend" in also or "drain" in also or "made" in more:
            try:
                mesh = made(shape, share, skin, cells, move, turn, float(also.get("blend", 0)),
                            float(also.get("drain", 0)), "side" in more)
            except lattice_core.LatticeError as exc:
                print("%s: not made: %s" % (asked, exc), flush=True)
                continue
        coarse, fine = (block(shape, share, skin, cells, cube, move, turn, mesh) for cube in CUBES)
        much = CUBES[1] ** 2 / (CUBES[0] ** 2 - CUBES[1] ** 2)
        real, soft = (b + (b - a) * much for a, b in zip(coarse, fine))
        if not all(math.isfinite(v) for v in (*real, *soft)):
            sys.exit("%s: no answer" % asked)
        print("%s: real %.2f %.2f, softer solid %.2f %.2f (%+.1f %%, %+.1f %%)"
              % (asked, *real, *soft, *(100 * (soft / real - 1))), flush=True)


if __name__ == "__main__":
    main()
