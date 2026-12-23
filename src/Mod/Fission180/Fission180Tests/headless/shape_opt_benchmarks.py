# SPDX-License-Identifier: LGPL-2.1-or-later
"""The engine of Shape Optimization against published numbers and formulas (fission180/shape_opt_core.py,
voxel_fem_core.py). No FreeCAD needed: any Python with NumPy and SciPy, so also FreeCAD's own:

    AppRun python Fission180Tests/headless/shape_opt_benchmarks.py [--fine] [--write]

--fine   the published sizes and numbers of rounds (about half an hour); without it a minute's worth
--write  puts the table into docs/fission180/parity/shape-optimization.md ("The engine's benchmarks")

Each case prints one line; the last one is "shape opt benchmarks done N, bad M".

What is compared, and what must match so that a comparison means something:

- The stiffness of an ordinary 8-node brick ("plain"), because the published codes use it; people's parts use the better
  one ("bending").
- Compliance is force times movement, E = 1, with stiffness = 1e-9 + density^3.
- "Ferrari and Sigmund 2020": "A new generation 99 line Matlab code for compliance Topology Optimization and its extension to
  3D", Struct. Multidisc. Optim. 62, 2211; read in the original (arXiv:2005.05436).
- "Michell 1904": "The limits of economy of material in frame-structures", Phil. Mag. 8, 589. A frame of bars all at the same
  stress; a load F in the middle between two fixed points 2 a apart, frame on one side only: V = F a (1 + pi / 2) / stress
  (rim: 45 degree ends and a quarter circle of radius a / sqrt 2 about the load; spokes: the fan in between). With the volume V
  given, its compliance is (1 + pi / 2)^2 F^2 a^2 / (E V): nothing made of thin bars is stiffer.
"""

import argparse
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
if MODULE not in sys.path:
    sys.path.insert(0, MODULE)

import numpy as np  # noqa: E402
import scipy.ndimage  # noqa: E402
import scipy.sparse  # noqa: E402
import scipy.sparse.linalg  # noqa: E402

from fission180 import shape_opt_core as opt  # noqa: E402
from fission180 import voxel_fem_core as fem  # noqa: E402
from fission180.voxel_core import Case, Grid, Options, Problem  # noqa: E402

PAGE = os.path.join(MODULE, "..", "..", "..", "docs", "fission180", "parity", "shape-optimization.md")
rows = []


def row(what, source, wanted, got, near, unit="", note=""):
    """near: how far off it may be, as a part of `wanted` (+-), or a (low, high) pair of got / wanted."""
    low, high = near if isinstance(near, tuple) else (1 - near, 1 + near)
    good = low <= got / wanted <= high
    rows.append((what, source, wanted, got, unit, note, good))
    print(
        f"shape opt {'OK ' if good else 'BAD'} {what}: {got:.5g} {unit} against {wanted:.5g} "
        f"({(got / wanted - 1) * 100:+.2f} %) [{source}] {note}",
        flush=True,
    )


def plain(radius, rounds, **more):
    """What the published codes do: density filter only, no thin-rib rule, no steps, power 3 all the time."""
    settings = dict(
        brick="plain", radius=radius, erode=0, sharp=(0,), stage=rounds, settled=0, join=False, big=10**9,
        tolerance=1e-5,
    )
    settings.update(more)
    return opt.Tuning(**settings)


# ------------------------------------------------------------------ the solver
def beams(fine):
    """A beam 10 times as long as high, 1, 2, 4 (8) cubes high, the wall holding it lengthwise only."""
    for cells in (2, 4, 8) if fine else (2, 4):
        for kind in ("bending", "plain"):
            grid = Grid((0, 0, 0), 1.0 / cells, (10 * cells, cells, cells))
            i, j, k = np.indices(grid.node_shape).reshape(3, -1)
            end, wall = np.flatnonzero(i == 10 * cells), i == 0
            share = np.where((j[end] % cells) == 0, 0.5, 1) * np.where((k[end] % cells) == 0, 0.5, 1)
            case = Case().push(end, (0, 0, -1.0), share).hold(np.flatnonzero(wall), (True, False, False))
            case.hold(np.flatnonzero(wall & (2 * k == cells)), (False, False, True))
            case.hold(np.flatnonzero(wall & (2 * j == cells)), (False, True, False))
            problem = Problem(grid, np.ones(grid.shape, bool), e=1000.0, nu=0.3, cases=[case])
            loads = opt.Loads(problem, fem.Brick(0.3, kind))
            u = loads.solve(np.ones(grid.shape), opt.Tuning(), 1e-9)[3][0]
            got = -float((u[2].reshape(-1)[end] * share).sum() / share.sum())
            wanted = 10**3 * 12 / 3000 + 6 * 10 * 2.6 / 5000
            row(
                f"Beam, {cells} cubes high, {kind} brick: movement of the end", "beam formula with shear", wanted, got,
                0.02 if kind == "bending" else (0.6, 1.0), "mm",
                "" if kind == "bending" else "the ordinary brick is too stiff; not used for parts",
            )


# ------------------------------------------------------------------ Ferrari and Sigmund 2020
class Symmetric(opt.Blur):
    """Their "Neumann" filter: beyond the edge the numbers go on as in a mirror."""

    def __init__(self, cells, radius):
        n = math.ceil(radius) - 1
        line = np.arange(-n, n + 1)
        far = np.sqrt(line[:, None, None] ** 2 + line[None, :, None] ** 2 + line[None, None, :] ** 2)
        self.kernel = np.maximum(radius - far, 0)
        self.kernel /= self.kernel.sum()
        self.back = self.forward

    def forward(self, v):
        return scipy.ndimage.correlate(v, self.kernel, mode="reflect")


def cantilever_3d(fine):
    """top3D125(48, 24, 24, 0.12, 3, sqrt(3), 1, 'N' or 'D', ..., 0.2, 100): held on the wall x = 0, pushed down along
    the lower edge at x = L with sin(pi y / W) for each node."""
    shape = (48, 24, 24)
    grid = Grid((0, 0, 0), 1.0, shape)
    i, j, k = np.indices(grid.node_shape).reshape(3, -1)
    edge = np.flatnonzero((i == 48) & (k == 0))
    force = np.zeros((len(edge), 3))
    force[:, 2] = -np.sin(np.pi * j[edge] / 24)
    case = Case(nodes=edge, forces=force).hold(np.flatnonzero(i == 0))
    problem = Problem(grid, np.ones(shape, bool), e=1.0, nu=0.3, cases=[case])
    kinds = [("D", "zero beyond the edge", 4074.3, opt.Blur), ("N", "mirrored beyond the edge", 3993.7, Symmetric)]
    for _letter, words, wanted, blur in kinds if fine else kinds[:1]:
        usual, opt.Blur = opt.Blur, blur
        try:
            result = opt.optimize(problem, Options(part=0.12), None, plain(math.sqrt(3), 100 if fine else 40))
        finally:
            opt.Blur = usual
        row(
            f"3D cantilever 48 x 24 x 24, 12 %, filter {words}: compliance after {len(result.history)} rounds",
            "Ferrari and Sigmund 2020, Fig. 8, read", wanted, result.compliance, 0.02 if fine else 0.06,
        )


def flat_compliance(density, forces, held, power=3.0):
    """Force times movement of a flat sheet (plane stress, thickness 1, E = 1, nu = 0.3) with ordinary 4-node squares: the
    elements of the published 2D codes, put together here by itself, to look at our result with their eyes."""
    nx, ny = density.shape
    c = np.array([[1, 0.3, 0], [0.3, 1, 0], [0, 0, 0.35]]) / (1 - 0.09)
    signs = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
    ke = np.zeros((8, 8))
    for x in (-1, 1):
        for y in (-1, 1):
            at = np.array([x, y]) / math.sqrt(3)
            dx = signs[:, 0] * (1 + signs[:, 1] * at[1]) / 2
            dy = signs[:, 1] * (1 + signs[:, 0] * at[0]) / 2
            b = np.zeros((3, 8))
            b[0, ::2], b[1, 1::2], b[2, ::2], b[2, 1::2] = dx, dy, dy, dx
            ke += b.T @ c @ b / 4
    i, j = np.indices((nx, ny)).reshape(2, -1)
    first = i * (ny + 1) + j
    corner = np.stack([first, first + ny + 1, first + ny + 2, first + 1], axis=1)
    dof = np.stack([2 * corner, 2 * corner + 1], axis=2).reshape(-1, 8)
    size = 2 * (nx + 1) * (ny + 1)
    values = (1e-9 + density.reshape(-1, 1, 1) ** power * (1 - 1e-9)) * ke
    rows_, columns = np.repeat(dof, 8, axis=1), np.tile(dof, (1, 8))
    k = scipy.sparse.csc_matrix((values.reshape(-1), (rows_.reshape(-1), columns.reshape(-1))), shape=(size, size))
    free = np.setdiff1d(np.arange(size), held)
    f = np.zeros(size)
    for n, value in forces:
        f[n] = value
    u = np.zeros(size)
    u[free] = scipy.sparse.linalg.spsolve(k[free][:, free], f[free])
    return float(f @ u)


def mbb(fine):
    """The half MBB beam 300 x 100, half full, filter radius 8.75, density filter alone (their T1: 252.7 after 2500
    rounds); one layer of our cubes stands for their flat squares."""
    nx, ny = 300, 100
    rounds = 1000 if fine else 40
    grid = Grid((0, 0, 0), 1.0, (nx, ny, 1))
    i, j, k = np.indices(grid.node_shape).reshape(3, -1)
    case = Case().push(np.flatnonzero((i == 0) & (j == ny)), (0, -1.0, 0))
    case.hold(np.flatnonzero(i == 0), (True, False, False)).hold(np.flatnonzero((i == nx) & (j == 0)), (False, True, False))
    case.hold(np.flatnonzero(k == 0), (False, False, True))
    problem = Problem(grid, np.ones(grid.shape, bool), e=1.0, nu=0.3, cases=[case])
    result = opt.optimize(problem, Options(part=0.5), None, plain(8.75, rounds))
    n = lambda a, b: a * (ny + 1) + b  # noqa: E731
    held = [2 * n(0, b) for b in range(ny + 1)] + [2 * n(nx, 0) + 1]
    got = flat_compliance(result.density[:, :, 0].astype(float), [(2 * n(0, ny) + 1, -1.0)], held)
    row(
        f"MBB beam 300 x 100, half full, filter 8.75: compliance after {rounds} rounds",
        "Ferrari and Sigmund 2020, Table 2 (T1), read", 252.7, got, 0.02 if fine else 0.08, "",
        f"with their flat squares; {result.compliance:.1f} with our own cubes",
    )


# ------------------------------------------------------------------ Michell 1904
def michell(fine):
    """A load in the middle between two fixed points, one half of it: the frame of least volume is known."""
    a = 160 if fine else 80
    shape = (a, a * 7 // 8, 1)
    part = 0.12 if fine else 0.2
    grid = Grid((0, 0, 0), 1.0, shape)
    i, j, k = np.indices(grid.node_shape).reshape(3, -1)
    pad = max(a // 80, 1)
    keep = np.zeros(shape, bool)
    keep[: 2 * pad, : 2 * pad] = keep[-2 * pad :, : 2 * pad] = True
    load = np.flatnonzero((i <= pad) & (j == 0))
    share = np.where(i[load] % pad == 0, 0.5, 1.0)
    case = Case().push(load, (0, -0.5, 0), share).hold(np.flatnonzero(i == 0), (True, False, False))
    case.hold(np.flatnonzero((i >= a - pad) & (j == 0))).hold(np.flatnonzero(k == 0), (False, False, True))
    problem = Problem(grid, np.ones(shape, bool), keep, e=1.0, nu=0.3, cases=[case])
    tuning = opt.Tuning(big=10**9, stage=40 if fine else 15, erode=0.1, radius=2.5)
    result = opt.optimize(problem, Options(part=part), None, tuning)
    volume = 2 * result.density.sum()  # both halves
    bound = (1 + math.pi / 2) ** 2 * a**2 / volume
    got = 2 * result.compliance  # half the load moves as far
    row(
        f"Load between two fixed points, {part * 100:.0f} % of {a} x {shape[1]} cells: compliance",
        "Michell 1904, formula", bound, got, (0.97, 1.25), "", "his frame is the limit for ever thinner bars",
    )
    return result


CASES = {"beams": beams, "cantilever": cantilever_3d, "mbb": mbb, "michell": michell}


def table():
    lines = ["| Case | Source | Published | Ours | Off by | |", "|---|---|---|---|---|---|"]
    for what, source, wanted, got, unit, note, good in rows:
        off = f"{(got / wanted - 1) * 100:+.2f} %"
        lines.append(
            f"| {what} | {source} | {wanted:.5g} {unit} | {got:.5g} {unit} | {off}{'' if good else ' **missed**'} | {note} |"
        )
    return "\n".join(lines)


def write(text):
    """The section "The engine's benchmarks" of the page, everything else on it left as it is."""
    title = "## The engine's benchmarks"
    path = os.path.normpath(PAGE)
    page = "# Shape Optimization: what is proven\n"
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            page = f.read()
    before, _found, after = page.partition(title)
    rest = after.partition("\n## ")
    after = "\n## " + rest[2] if rest[1] else ""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(before.rstrip("\n") + f"\n\n{title}\n\n{text}\n" + after)


def main(argv=()):
    ask = argparse.ArgumentParser()
    ask.add_argument("--fine", action="store_true")
    ask.add_argument("--write", action="store_true")
    ask.add_argument("--only", default="")
    asked = ask.parse_args(list(argv))
    for name, work in CASES.items():
        if asked.only and name not in asked.only.split(","):
            continue
        start = time.time()
        work(asked.fine)
        print(f"  ({name}: {time.time() - start:.0f} s)", flush=True)
    bad = sum(not r[-1] for r in rows)
    print(f"shape opt benchmarks done {len(rows)}, bad {bad}", flush=True)
    if asked.write:
        write(
            "Made by `Fission180Tests/headless/shape_opt_benchmarks.py --fine --write`. \"read\": the number was read in "
            "the original paper.\n\n" + table()
        )
    return bad


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1:]) else 0)
