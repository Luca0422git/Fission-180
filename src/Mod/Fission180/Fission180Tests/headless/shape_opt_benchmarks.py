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
- "He, Wei and Tian 2025 (SOPTX)": "SOPTX: A High-Performance Multi-Backend Framework for Topology Optimization", read in the original
  (arXiv:2505.02438); its MBB beam is that of Andreassen et al. 2011 ("88 lines").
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
from fission180.voxel_core import Case, Grid, Mill, Options, Print, Problem  # noqa: E402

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
        powers=(), edge=0, weak=0, empty=1e-9, tolerance=1e-5,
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
                0.002 if kind == "bending" else {2: (0.87, 0.89), 4: (0.96, 0.975), 8: (0.985, 1.0)}[cells], "mm",
                "" if kind == "bending" else "the ordinary brick is too stiff; not used for parts",
            )


# ------------------------------------------------------------------ Ferrari and Sigmund 2020
class Dirichlet(opt.Blur):
    """Their "Dirichlect" filter: 0 beyond the edge, and each cell gives its whole number away to its neighbours,
    in shares that add up to 1 (at an edge the fewer neighbours get more each), where in ours each cell takes the mean of its
    neighbours."""

    def __init__(self, cells, radius, _edge=0, _touched=()):
        super().__init__(cells, radius)

    def forward(self, v):
        return self._spread(v / self.weight)

    def back(self, g):
        return self._spread(g) / self.weight


class Symmetric(opt.Blur):
    """Their "Neumann" filter: beyond the edge the numbers go on as in a mirror."""

    def __init__(self, cells, radius, _edge=0, _touched=()):
        n = math.ceil(radius) - 1
        line = np.arange(-n, n + 1)
        far = np.sqrt(line[:, None, None] ** 2 + line[None, :, None] ** 2 + line[None, None, :] ** 2)
        self.kernel = np.maximum(radius - far, 0)
        self.kernel /= self.kernel.sum()
        self.back = self.forward
        self.weight = np.ones(cells.shape)

    def forward(self, v):
        return scipy.ndimage.correlate(v, self.kernel, mode="reflect")


def their_way(problem, blur, part, rounds, sharp=2.0, move=0.2):
    """The rounds of their listing, with our solver, blur and step: the mean of the numbers themselves is held at `part`, and
    the step is cut where it leaves that share as it is. The compliance in the last round."""
    loads = opt.Loads(problem, fem.Brick(problem.nu, "plain"))
    tuning = plain(1.0, rounds)
    x = np.full(problem.grid.shape, part)

    def where(good):
        """The number at which `good` turns from yes to no, by halving."""
        low, high = 0.0, 1.0
        while good(high) and high < 1e12:
            low, high = high, 10 * high
        for _ in range(50):
            middle = (low + high) / 2
            low, high = (middle, high) if good(middle) else (low, middle)
        return low

    for _round in range(rounds):
        blurred = blur.forward(x)
        at = min(where(lambda at, b=blurred: opt.step(b, min(at, 1.0), sharp).mean() > part and at < 1), 1.0)
        value, slope, _each, _moves = loads.solve(opt.step(blurred, at, sharp), tuning, 1e-5)
        steep = opt.step_slope(blurred, at, sharp)
        best = x * np.sqrt(np.maximum(-blur.back(slope * steep) / blur.back(steep), 0))
        size = float(best.max())

        def new(price, best=best / size, x=x):
            return np.clip(np.clip(best / max(price, 1e-12), x - move, x + move), 0, 1)

        x = new(where(lambda price: new(price).mean() > part))
    return value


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
    kinds = [("D", "zero beyond the edge", 4074.3, Dirichlet), ("N", "mirrored beyond the edge", 3993.7, Symmetric)]
    for _letter, words, wanted, blur in kinds if fine else kinds[:1]:
        usual, opt.Blur = opt.Blur, blur
        try:
            # their ft = 3: a step that leaves the share of material as it is. The paper does not say how steep; 2 is what
            # it uses in its other example
            tuning = plain(math.sqrt(3), 100 if fine else 30, sharp=(2.0,), slack=0.45)
            result = opt.optimize(problem, Options(part=0.12), None, tuning)
        finally:
            opt.Blur = usual
        row(
            f"3D cantilever 48 x 24 x 24, 12 %, filter {words}: compliance after {len(result.history)} rounds",
            "Ferrari and Sigmund 2020, Fig. 8, read", wanted, result.compliance, 0.02 if fine else 0.03, "",
            "the steepness of the step, 2, is our assumption: the paper does not give it for this part",
        )
        if fine:
            row(
                f"The same, filter {words}, with the paper's own rounds and our solver: compliance after 100 rounds",
                "Ferrari and Sigmund 2020, Fig. 8, read", wanted,
                their_way(problem, blur(problem.solid, math.sqrt(3)), 0.12, 100), 0.02, "", "steepness 2 again",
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


def half_mbb(nx, ny, tuning, part=0.5):
    """The half MBB beam, a load of 1 at the upper corner on the plane of symmetry, a roller at the far lower corner; one
    layer of our cubes stands for the flat squares of the 2D codes. (result, its compliance with their flat squares)."""
    grid = Grid((0, 0, 0), 1.0, (nx, ny, 1))
    i, j, k = np.indices(grid.node_shape).reshape(3, -1)
    case = Case().push(np.flatnonzero((i == 0) & (j == ny)), (0, -1.0, 0))
    case.hold(np.flatnonzero(i == 0), (True, False, False)).hold(np.flatnonzero((i == nx) & (j == 0)), (False, True, False))
    case.hold(np.flatnonzero(k == 0), (False, False, True))
    problem = Problem(grid, np.ones(grid.shape, bool), e=1.0, nu=0.3, cases=[case])
    result = opt.optimize(problem, Options(part=part), None, tuning)
    held = [2 * j for j in range(ny + 1)] + [2 * nx * (ny + 1) + 1]
    return result, flat_compliance(result.density[:, :, 0].astype(float), [(2 * ny + 1, -1.0)], held)


def mbb(fine):
    """The published flat beams: with the density filter alone, and with a step that makes them black and white."""
    result, got = half_mbb(150, 50, plain(6.0, 300 if fine else 60, tolerance=1e-4))
    row(
        f"MBB beam 150 x 50, half full, filter 6: compliance after {len(result.history)} rounds",
        "He, Wei and Tian 2025 (SOPTX), Fig. 10, read", 235.7337, got, 0.005 if fine else 0.015, "",
        f"with their flat squares; {result.compliance:.1f} with our own cubes",
    )
    steps = plain(
        4.5, 40 if fine else 12, sharp=(1, 2, 4, 8, 16, 32, 64) if fine else (1, 4, 16, 64), slack=0.0, tolerance=1e-4
    )
    result, got = half_mbb(150, 50, steps)
    row(
        f"The same, filter 4.5, black and white by a step: compliance after {len(result.history)} rounds",
        "He, Wei and Tian 2025 (SOPTX), Fig. 10, read", 191.4873, got, 0.025, "",
        f"with their flat squares; {result.compliance:.1f} with our own cubes",
    )
    if fine:
        result, got = half_mbb(300, 100, plain(8.75, 600, tolerance=1e-4))
        row(
            f"MBB beam 300 x 100, half full, filter 8.75: compliance after {len(result.history)} rounds",
            "Ferrari and Sigmund 2020, Table 2 (T1, 2500 rounds), read", 252.7, got, 0.02, "",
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
    tuning = opt.Tuning(big=10**9, edge=0, weak=0, stage=40 if fine else 15, erode=0.1, radius=2.5)
    result = opt.optimize(problem, Options(part=part), None, tuning)
    volume = 2 * result.density.sum()  # both halves
    bound = (1 + math.pi / 2) ** 2 * a**2 / volume
    got = 2 * result.compliance  # half the load moves as far
    row(
        f"Load between two fixed points, {part * 100:.0f} % of {a} x {shape[1]} cells: compliance",
        "Michell 1904, formula", bound, got, (1.0, 1.18 if fine else 1.22), "", "his frame is the limit for ever thinner bars",
    )
    return result


# ------------------------------------------------------------------ the engine's own steps
def steps(_fine):
    """The two things a wrong result would not show (the optimum hardly moves with a slightly wrong slope or blur): the slope
    against differences, and the blur against its definition."""
    shape = (12, 8, 9)
    grid = Grid((0, 0, 0), 1.0, shape)
    i, j, k = np.indices(grid.node_shape).reshape(3, -1)
    wall, tip = np.flatnonzero(i == 0), np.flatnonzero((i == 12) & (j == 4))
    cases = [
        Case("push").push(tip, (0, 0, -100.0)).hold(wall),
        Case("weight", 2.0, pull=(0, 0, -9.81e8)).push(tip[:3], (30.0, 20.0, 0)).hold(wall),
        Case("moved").hold(wall).hold(tip, (False, False, True), (0, 0, 0.01)),
    ]
    problem = Problem(grid, np.ones(shape, bool), e=1000.0, cases=cases)
    loads = opt.Loads(problem, fem.Brick(0.3))
    random = np.random.default_rng(1)
    x = random.random(shape) * 0.6 + 0.2
    for words, make in (("no way of making", None), ("3D print", Print()), ("milling two ways", Mill([(0, 0, -1), (1, 0, 0)]))):
        tuning = opt.Tuning(tolerance=1e-12)
        mirrors = opt.Mirrors(grid, problem.design, (False, True, False), opt._middle(grid, problem.solid))
        blur = opt.Blur(problem.solid, 2.2, tuning.edge, np.concatenate([wall, tip]))
        chain = opt.Chain(problem.design, problem.keep, mirrors, blur, opt._made(Options(make=make), problem))

        def goal(x, chain=chain, tuning=tuning):
            part = chain.part(chain.blurred(x), 0.5 + tuning.erode, 4.0)
            value, slope, _each, _moves = loads.solve(part.density, tuning)
            return value, chain.back(part.back(slope))

        slope = goal(x)[1]
        # along the slope itself, where every cell's share of an error adds up
        way = np.abs(slope) / np.abs(slope).max()
        difference = (goal(x + 1e-5 * way)[0] - goal(x - 1e-5 * way)[0]) / 2e-5
        row(
            f"Slope of the goal along the steepest way, 3 load cases, {words}", "differences of the goal", difference,
            float((slope * way).sum()), 1e-3,
        )
    for radius in (2.2, 3.4):
        one = np.zeros((15, 15, 15))
        one[7, 7, 7] = 1.0
        far = np.sqrt(((np.indices(one.shape) - 7) ** 2).sum(axis=0))
        wanted = (radius - 2) / np.maximum(radius - far, 0).sum()
        got = opt.Blur(np.ones(one.shape, bool), radius).forward(one)[9, 7, 7]
        row(
            f"Blur of radius {radius}: what a full cell gives to the one 2 further on", "its definition (a cone; Bruns and "
            "Tortorelli 2001)", wanted, float(got), 1e-6,
        )


# ------------------------------------------------------------------ what people get
def everyday(fine):
    """The settings nobody changes (ribs of three cubes, the judged part, emptiness beyond the edge, a start on bigger
    cubes), against what no part can beat: of a volume V carrying a load F, by Michell's rule."""
    n = 2 if fine else 1
    # a straight pull over a length L: a tie is best, F^2 L^2 / (E V)
    shape = (40 * n, 20 * n, 20 * n)
    grid = Grid((0, 0, 0), 1.0 / n, shape)
    i, j, k = np.indices(grid.node_shape).reshape(3, -1)
    near = (abs(j - 10 * n) <= 3 * n) & (abs(k - 10 * n) <= 3 * n)
    case = Case().push(np.flatnonzero((i == 40 * n) & near), (1.0, 0, 0)).hold(np.flatnonzero((i == 0) & near))
    problem = Problem(grid, np.ones(shape, bool), e=1.0, nu=0.3, cases=[case])
    result = opt.optimize(problem, Options(part=0.12))
    row(
        f"Usual settings: a pull along {shape[0]} x {shape[1]} x {shape[2]} cubes, 12 %: compliance", "a straight tie, formula",
        40.0**2 / (result.density.sum() / n**3), result.compliance, (1.0, 1.12), "", "",
    )
    # Michell's load between two points, as a plate 6 thick
    shape = (80 * n, 70 * n, 6 * n)
    grid = Grid((0, 0, 0), 1.0 / n, shape)
    i, j, k = np.indices(grid.node_shape).reshape(3, -1)
    load = np.flatnonzero((i <= n) & (j == 0))
    case = Case().push(load, (0, -0.5, 0)).hold(np.flatnonzero(i == 0), (True, False, False))
    case.hold(np.flatnonzero((i >= 79 * n) & (j == 0))).hold(np.flatnonzero((i == 0) & (k == 3 * n)), (False, False, True))
    problem = Problem(grid, np.ones(shape, bool), e=1.0, nu=0.3, cases=[case])
    result = opt.optimize(problem, Options(part=0.25, mirror=(False, False, True)))
    row(
        f"Usual settings: load between two fixed points, {shape[0]} x {shape[1]} x {shape[2]} cubes, 25 %: compliance",
        "Michell 1904, formula", (1 + math.pi / 2) ** 2 * 80.0**2 / (2 * result.density.sum() / n**3), 2 * result.compliance,
        (1.0, 1.4), "", "his frame is the limit for ever thinner bars",
    )


CASES = {"steps": steps, "everyday": everyday, "beams": beams, "cantilever": cantilever_3d, "mbb": mbb, "michell": michell}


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
            "the original paper.\n\n" + table() + "\n\n"
            "The movement of a part is what these cases prove. Its **strength is not**: the highest stress on the cubes is an "
            "estimate before the check. A Static Stress study of the finished body found 0.98 to 1.45 times as much in five "
            "comparisons on three parts (2026-12-23; the widest: a filleted bracket, 79 MPa on 2.5 mm cubes against 103 and, on a "
            "finer mesh, 115 MPa), because cubes know no notch smaller than themselves."
        )
    return bad


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1:]) else 0)
