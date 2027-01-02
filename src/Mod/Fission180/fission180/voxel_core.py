# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part as a regular grid of cubes, and what is asked of it: the words that Shape Optimization, Generative
Design and their solvers share. No FreeCAD, no Qt, no SciPy: NumPy alone.
The plan: docs/fission180/dev/briefs/next-common.md.

Units everywhere: mm, N, MPa (N/mm2), tonne (so density is tonne/mm3: steel 7.85e-9, aluminium 2.7e-9), work and
compliance in N mm.

Who does what: `voxelize_core` fills a Problem from a mesh, `shape_opt_core.optimize(problem, options)` gives a Result,
`voxel_body_core` makes a body of `result.density`.
"""

import numpy as np
from .i18n import tr

STIFF = "stiff"  # the stiffest part of a given share or mass
LIGHT = "light"  # the lightest part that keeps the safety factor (and the movement) asked for


class VoxelError(ValueError):
    """What was asked cannot be worked out; the text says why and what to try, for the person to read."""


class Stopped(Exception):
    """The person pressed Cancel: `progress` gave back False."""


class Grid:
    """nx * ny * nz cubes with side h, their sides along x, y and z.

    origin   (3,) float: the corner of cell (0, 0, 0) with the smallest x, y, z, in mm
    step     float: h, the side of a cube, in mm
    shape    (nx, ny, nz)

    Cell arrays have the shape (nx, ny, nz) and are read [i, j, k] = [x, y, z]; cell (i, j, k) spans
    origin + step * (i .. i+1, j .. j+1, k .. k+1). Node arrays have the shape (nx+1, ny+1, nz+1); node (i, j, k) stands
    at origin + step * (i, j, k). A node's flat index is its place in C order (k runs fastest):
    i * (ny+1) * (nz+1) + j * (nz+1) + k, the same as np.ravel_multi_index((i, j, k), node_shape).
    """

    def __init__(self, origin, step, shape):
        self.origin = np.asarray(origin, float).reshape(3)
        self.step = float(step)
        self.shape = tuple(int(n) for n in shape)
        if len(self.shape) != 3 or min(self.shape) < 1:
            raise VoxelError(tr("The grid needs at least one cube in each direction."))
        if not (np.isfinite(self.step) and self.step > 0 and np.isfinite(self.origin).all()):
            raise VoxelError(tr("The grid's cubes need a size of more than 0."))

    h = property(lambda self: self.step)
    node_shape = property(lambda self: tuple(n + 1 for n in self.shape))
    cell_count = property(lambda self: int(np.prod(self.shape)))
    node_count = property(lambda self: int(np.prod(self.node_shape)))
    cell_volume = property(lambda self: self.step**3)

    def centers(self):
        """The middle of every cell: (nx, ny, nz, 3), so centers()[i, j, k] is a point in mm."""
        lines = [o + self.step * (np.arange(n) + 0.5) for o, n in zip(self.origin, self.shape)]
        return np.stack(np.meshgrid(*lines, indexing="ij"), axis=-1)

    def nodes(self):
        """Every node: (node_count, 3), row n is the point in mm of the node with flat index n."""
        lines = [o + self.step * np.arange(n + 1) for o, n in zip(self.origin, self.shape)]
        return np.stack(np.meshgrid(*lines, indexing="ij"), axis=-1).reshape(-1, 3)

    def node_index(self, ijk):
        """Flat indices of nodes given as whole numbers (..., 3): (...,). VoxelError if one is outside."""
        ijk = np.asarray(ijk, np.int64)
        if ijk.size and ((ijk < 0).any() or (ijk >= self.node_shape).any()):
            raise VoxelError(tr("A node outside the grid was asked for."))
        return np.ravel_multi_index(tuple(np.moveaxis(ijk, -1, 0)), self.node_shape)

    def cell_of(self, points):
        """The cell (..., 3) that holds each point (..., 3) in mm; not clipped: it may lie outside the grid."""
        return np.floor((np.asarray(points, float) - self.origin) / self.step).astype(np.int64)

    def touched(self, cells):
        """The nodes that are a corner of at least one of these cells (bool): bool (nx+1, ny+1, nz+1)."""
        grown = np.zeros(self.node_shape, bool)
        cells = np.asarray(cells, bool)
        nx, ny, nz = self.shape
        for a in (0, 1):
            for b in (0, 1):
                for c in (0, 1):
                    grown[a : a + nx, b : b + ny, c : c + nz] |= cells
        return grown

    def __repr__(self):
        return f"Grid({self.origin.tolist()}, {self.step}, {self.shape})"


class Case:
    """One load case: what pushes and what holds at the same time.

    name     text
    weight   how much this case counts among the others (more than 0; only the ratio matters)
    nodes    (m,) flat node indices where forces act; the same node may come more than once (they add up)
    forces   (m, 3) N, the force on each of them
    held     (n,) flat node indices that are held or moved
    axes     (n, 3) bool: which directions are held; None = all three
    moved    (n, 3) mm: how far a held direction is pushed away from its place; None = 0 (it stays). Only read
             where axes is True
    guided   (g,) flat node indices that may not move along one slanted direction only (a pin in a round hole, a
             frictionless slanted face); the same node may come more than once
    along    (g, 3) that direction for each of them, any length but 0
    pull     (3,) mm/s2: every bit of material weighs its mass times this, so (0, 0, -9810) is gravity downwards
    """

    _KINDS = {  # what each list is, however it is set
        "nodes": (np.int64, (-1,)), "forces": (float, (-1, 3)), "held": (np.int64, (-1,)), "axes": (bool, (-1, 3)),
        "moved": (float, (-1, 3)), "guided": (np.int64, (-1,)), "along": (float, (-1, 3)), "pull": (float, (3,)),
    }

    def __setattr__(self, name, value):
        kind = self._KINDS.get(name)
        object.__setattr__(self, name, np.asarray(value, kind[0]).reshape(kind[1]) if kind else value)

    def __init__(self, name="", weight=1.0, nodes=(), forces=(), held=(), axes=None, moved=None, pull=(0, 0, 0)):
        self.name = str(name)
        self.weight = float(weight)
        self.nodes = nodes
        self.forces = forces
        self.held = held
        n = len(self.held)
        self.axes = np.ones((n, 3), bool) if axes is None else np.broadcast_to(np.asarray(axes, bool), (n, 3)).copy()
        self.moved = np.zeros((n, 3)) if moved is None else np.broadcast_to(np.asarray(moved, float), (n, 3)).copy()
        self.guided = ()
        self.along = ()
        self.pull = pull
        if len(self.nodes) != len(self.forces):
            raise VoxelError(tr("Every pushed node needs one force."))
        if not self.weight > 0:
            raise VoxelError(tr("Load case {name} needs a weight of more than 0.", name=self.name or "1"))

    def push(self, nodes, total, shares=None):
        """Adds one force `total` (3,) N, shared over the nodes by `shares` (areas; None = evenly)."""
        nodes = np.asarray(nodes, np.int64).reshape(-1)
        shares = np.ones(len(nodes)) if shares is None else np.asarray(shares, float).reshape(-1)
        if not len(nodes) or not shares.sum() > 0:
            raise VoxelError(tr("A force has nothing to act on."))
        self.nodes = np.concatenate([self.nodes, nodes])
        self.forces = np.vstack([self.forces, np.outer(shares / shares.sum(), np.asarray(total, float))])
        return self

    def hold(self, nodes, axes=(True, True, True), moved=(0.0, 0.0, 0.0)):
        """Holds these nodes in the directions `axes`, or moves them there by `moved` mm."""
        nodes = np.asarray(nodes, np.int64).reshape(-1)
        n = len(nodes)
        self.held = np.concatenate([self.held, nodes])
        self.axes = np.vstack([self.axes, np.broadcast_to(np.asarray(axes, bool), (n, 3))])
        self.moved = np.vstack([self.moved, np.broadcast_to(np.asarray(moved, float), (n, 3))])
        return self

    def guide(self, nodes, directions):
        """These nodes may not move along `directions` ((3,) for all or one each), and are free across it."""
        nodes = np.asarray(nodes, np.int64).reshape(-1)
        along = np.broadcast_to(np.asarray(directions, float), (len(nodes), 3))
        size = np.linalg.norm(along, axis=1)
        if not (np.isfinite(size) & (size > 0)).all():
            raise VoxelError(tr("A guided node needs a direction."))
        self.guided = np.concatenate([self.guided, nodes])
        self.along = np.vstack([self.along, along / size[:, None]])
        return self


class Problem:
    """The part to work on.

    grid      a Grid. Cells outside `design` and `keep` never get material; one empty cell around the part is not needed.
    design    bool cells: material may stay or go here
    keep      bool cells: always material (wins over `design`); None = none
    e, nu     Young's modulus in MPa, Poisson's ratio
    density   tonne/mm3
    yield_    MPa, the stress the material stands (None or 0 = unknown: then no safety factor, no goal "light")
    cases     [Case, ...], at least one
    """

    def __init__(self, grid, design, keep=None, e=210000.0, nu=0.3, density=7.85e-9, yield_=None, cases=()):
        self.grid = grid
        self.keep = np.zeros(grid.shape, bool) if keep is None else np.asarray(keep, bool).copy()
        self.design = np.asarray(design, bool) & ~self.keep
        if self.design.shape != grid.shape or self.keep.shape != grid.shape:
            raise VoxelError(tr("The cells do not fit the grid."))
        self.e = float(e)
        self.nu = float(nu)
        self.density = float(density)
        self.yield_ = float(yield_) if yield_ else None
        self.cases = list(cases)
        self.clear = None  # bool cells that stay free and that a cutter has to reach (shape_make_core.broken); None = not asked

    solid = property(lambda self: self.design | self.keep, doc="bool cells: where material may be at all")
    volume = property(lambda self: float(self.solid.sum()) * self.grid.cell_volume, doc="mm3 of design + keep")
    mass = property(lambda self: self.volume * self.density, doc="tonne, with every such cell full")


class Print:
    """3D printing. up: the build direction (3,), along x, y or z, either way (turn the part before the grid is made if
    it is another one). angle: the flattest underside that stands without support, in degrees from the plate (45: what
    most printers do; 0 = anything goes)."""

    def __init__(self, up=(0, 0, 1), angle=45.0):
        self.up = tuple(float(v) for v in up)
        self.angle = float(angle)


class Mill:
    """Milling. ways: the directions the tool goes INTO the part, [(3,), ...], each along x, y or z, either way
    ((0, 0, -1): from above). A cell can be cut away if the tool reaches it from at least one of them.
    tool: the cutter's diameter in mm (0 = ever so thin). depth: how deep it reaches in mm (None = all the way)."""

    def __init__(self, ways=((0, 0, -1),), tool=0.0, depth=None):
        ways = np.asarray(ways, float).reshape(-1, 3)
        self.ways = [tuple(w) for w in ways.tolist()]
        self.tool = float(tool)
        self.depth = float(depth) if depth else None


class Cut:
    """Cut through from one side to the other (laser, water jet, 2-axis milling): the same outline all along `way`."""

    def __init__(self, way=(0, 0, 1)):
        self.way = tuple(float(v) for v in way)


class Options:
    """What the person asks for.

    goal       "stiff": the stiffest part with this `part` or `mass`; "light": the lightest one with at least this
               `safety` and, if given, at most this `movement` (an estimate on the grid, to be checked)
    part       0..1: how much of design + keep stays, keep cells counted
    mass       tonne; wins over `part` when given
    thinnest   mm, 2 cells at least: every rib and wall is at least about as thick as a ball this wide (a round rib as wide
               as the ball is thick enough, though no block of that size fits in it; Result.thin measures what is thinner).
               None: 3 cells, or 2 with a note where the share is too small for 3 or 2 make a much stiffer part
    mirror     (x, y, z) bool: the same on both sides of the plane x = planes[0], y = planes[1], z = planes[2]
    planes     (3,) mm; None = the middle of design + keep. A plane that does not lie on a cell's side or middle is
               moved to the nearest one; one outside the part is refused. Where a kept area or the way of making has no
               twin on the other side, a note says so
    make       None | Print | Mill | Cut
    rounds     at most so many rounds (None: as many as it takes, about 60 to 120)
    seed       a whole number: another one gives another starting point, and so perhaps another shape; 0 = even start
    safety     for "light": yield / highest stress, at least
    movement   for "light": mm, no loaded node moves further, with own weight no bit of the part (None = no limit)
    """

    def __init__(
        self, goal=STIFF, part=0.3, mass=None, thinnest=None, mirror=(False, False, False), planes=None, make=None,
        rounds=None, seed=0, safety=2.0, movement=None,
    ):
        self.goal = goal
        self.part = float(part) if part is not None else None
        self.mass = float(mass) if mass is not None else None
        self.thinnest = float(thinnest) if thinnest else None
        self.typed = bool(self.thinnest)  # False: `thinnest` is the search's own second go with finer ribs, nobody's wish (shape_opt_core)
        self.mirror = tuple(bool(m) for m in mirror)
        self.planes = None if planes is None else tuple(float(p) for p in planes)
        self.make = make
        self.rounds = int(rounds) if rounds else None
        self.seed = int(seed)
        self.safety = float(safety)
        self.movement = float(movement) if movement else None


class Result:
    """What came out.

    density     float32 cells 0..1, nearly only 0 and 1: the surface is where it is 0.5. Keep cells are exactly 1, cells
                outside design + keep exactly 0, all of it one piece
    history     [(round, compliance, part, change), ...], one for each round; change: the most any cell changed
    compliance  N mm: the weighted mean over the load cases of force times movement (less = stiffer)
    full        N mm: the same for the whole design + keep, to compare
    part        0..1 of design + keep that stays (the sum of density)
    mass        tonne
    stress      float32 cells, MPa: von Mises, the highest of all load cases; 0 where there is no material. An
                estimate on cubes, for colours and for the goal "light": never the strength shown to a person
    highest     MPa: the highest stress on the cubes. NOT the part's strength: a Static Stress study of the finished body
                found 0.98 to 1.45 times as much in five comparisons (three parts, 2026-12-23). Cubes know no notch smaller
                than themselves, and at a sharp inside corner there is no true highest value at all
    safety      yield / highest, or None without a yield strength: an estimate before the check, mostly on the
                kind side for the same reason. Never show it as the safety factor of the part
    movement    mm: the furthest any loaded node moves; when the part's own weight pulls, the furthest any bit of it moves
    thin        0..1: how much of the shape (without the kept areas) is thinner than the thinnest rib asked for: what no
                ball of that size, wholly inside the part, reaches (a third of a cube is let through for slanted ribs)
    efficiency  how stiff the part is for its weight: (full / compliance) / part. 1 = as stiff for its weight as the whole
                part; a bent part at a small share comes to 0.4..1.3, far less means a poor shape. Under its own weight a
                lighter part has less to carry, and the number reads up to 1 / part^2 too high: it says nothing there
    met         bool: everything asked for was reached (share, and for "light" safety and movement)
    notes       [sentence, ...]: what the person should know (plain words). What was missed comes first: without `met` there is
                always such a sentence
    """

    def __init__(self, density, history=(), compliance=0.0, part=0.0, stress=None, **more):
        self.density = density
        self.history = list(history)
        self.compliance = compliance
        self.part = part
        self.stress = stress
        self.full = more.pop("full", None)
        self.mass = more.pop("mass", None)
        self.highest = more.pop("highest", None)
        self.safety = more.pop("safety", None)
        self.movement = more.pop("movement", None)
        self.thin = more.pop("thin", None)
        soft = compliance * part
        self.efficiency = self.full / soft if self.full and soft > 0 else None
        self.met = more.pop("met", True)
        self.only_thin = more.pop("only_thin", False)  # not `met` for nothing but ribs thinner than usual (no thickness has to be typed for that)
        self.notes = list(more.pop("notes", ()))
        if more:
            raise TypeError(f"Result does not know {sorted(more)}")  # no-tr


# what a direction is for -> what is said when there is none, and when it leans
_DIRECTIONS = {
    "direction": (tr("The direction is missing."), tr("The direction has to be along X, Y or Z of the grid.")),
    "build direction": (
        tr("The build direction is missing."), tr("The build direction has to be along X, Y or Z of the grid.")),
    "tool direction": (
        tr("The tool direction is missing."), tr("The tool direction has to be along X, Y or Z of the grid.")),
    "cutting direction": (
        tr("The cutting direction is missing."), tr("The cutting direction has to be along X, Y or Z of the grid.")),
}


def axis_of(direction, what="direction"):
    """(axis 0..2, sign +1 or -1) of a direction along x, y or z (within 1 degree); VoxelError otherwise."""
    d = np.asarray(direction, float).reshape(3)
    size = np.linalg.norm(d)
    if not (np.isfinite(size) and size > 0):
        raise VoxelError(_DIRECTIONS[what][0])
    d = d / size
    axis = int(np.argmax(np.abs(d)))
    if abs(d[axis]) < 0.99985:
        raise VoxelError(_DIRECTIONS[what][1])
    return axis, 1 if d[axis] > 0 else -1
