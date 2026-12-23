# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling, the air and heat solver: what goes in, what comes out, and the grid.

Without FreeCAD and without Qt. Three files work together:

* air_grid_core.py (this one): the plain data a caller fills in (Case, Solid, Fan, Vent, Side,
  Options), the plain data it gets back (Result), and the grid of boxes the space is cut into;
* air_core.py: how the air moves (velocity, pressure, turbulence, fans, vents);
* air_heat_core.py: how the heat moves, and the one entry point solve().

How to use it
-------------
    from fission180 import air_grid_core as ag, air_heat_core as ah

    case = ag.Case(lo=(0, 0, 0), hi=(100, 60, 30), ambient=25.0)          # mm, degrees C
    case.solids.append(ag.Solid("Board", boxes=[((10, 5, 2), (90, 55, 3.6))],
                                conductivity=(20, 20, 0.3)))              # W/(m K), x y z
    case.solids.append(ag.Solid("Chip", boxes=[((40, 25, 3.6), (55, 40, 5.6))],
                                conductivity=20, power=3.0))              # W
    case.solids.append(ag.Solid("Sink", mesh=(points, triangles), conductivity=200))
    case.fans.append(ag.Fan("Fan", (0, 10, 5), (0, 50, 25), way=+1, flow=0.002))     # m3/s
    case.vents.append(ag.Vent("Grille", (100, 10, 5), (100, 50, 25), free=0.5))
    result = ah.solve(case, ag.Options(cells=200000), progress)
    result.converged, result.words, result.solid_result("Chip").highest

Units: lengths in **mm** (the design's unit); everything else SI: W, W/(m K), W/(m2 K), m/s, m3/s,
Pa, kg/m3; temperatures in **degrees C**. Everything is steady: the state after a long time.

The space
---------
Case.lo .. Case.hi is a block of space along x, y and z. All that no solid fills is air. Two usual
ways to choose it:

* **a box standing in open air**: a block clearly larger than the box (open_air() proposes one),
  every side `Side("open")`, the floor below it perhaps `Side("wall")`. Gravity then makes the air
  outside rise by itself, and nothing has to be known about the outside heat transfer;
* **the box alone**: the block is the box's outside, the sides are `Side("wall", film=10)`, the heat
  transfer from the outside of the wall to the room in W/(m2 K) (about 5 to 10 in still air,
  radiation included). Quicker, and only as good as that number.

Solids may overlap: the later one in the list wins. A solid is given as boxes, or as a closed mesh
(points in mm, triangles). Faces that lie along x, y or z are met exactly by the grid; slanted and
round ones become little steps. Contact between touching solids is perfect (no gap, no paste).

A Fan or a Vent is a flat rectangle or a box around one: it **cuts through every solid inside it**
(a grille drawn as forty small slots is one Vent over the whole field with free=0.4). If it touches a
side of the space, it leads outside; otherwise it stands inside the space.

What is not in it: air that changes its density other than by the buoyancy term (Boussinesq), water
or other liquids, sound, dust, changes over time, radiation between two parts (only from a surface
to the surroundings, see Options.radiation), solder joints and wires. air_heat_core says when a
result is not to be trusted.
"""

import dataclasses
import json
import math
from dataclasses import dataclass, field
from typing import Any, List, Optional, Sequence, Tuple, Union

try:
    import numpy as np
except ImportError:  # Quest, Android: the commands are grey there
    np = None

SIDES = ("x-", "x+", "y-", "y+", "z-", "z+")
GRAVITY = 9.80665
ZERO_C = 273.15


class Stopped(Exception):
    """progress() returned False: the person pressed Cancel."""


class BadCase(ValueError):
    """The case cannot be solved as it is; the text says why, for a person to read."""


# -- what goes in ----------------------------------------------------------------------------------
@dataclass
class Solid:
    """One body: its shape, what it is made of, and the heat it makes."""

    name: str
    boxes: Sequence = ()  # [((x0, y0, z0), (x1, y1, z1)), ...] in mm
    mesh: Any = None  # or (points (n, 3) mm, triangles (m, 3)): a closed mesh
    conductivity: Union[float, Tuple[float, float, float]] = 1.0  # W/(m K), or one per direction
    power: float = 0.0  # W, spread evenly over the body
    emissivity: float = 0.0  # 0 (bare metal about 0.05) .. 1 (paint, plastic, circuit board 0.9)
    held: Optional[float] = None  # degrees C: the body is kept at this temperature


@dataclass
class Fan:
    """Air pushed through a rectangle (or, round=True, the ellipse in it).

    Either `flow` (m3/s, always this much) or `curve`: [(flow m3/s, pressure Pa), ...] from the fan's
    data sheet; two points, free flow and stall pressure, are enough. The working point is found."""

    name: str
    lo: Tuple[float, float, float]
    hi: Tuple[float, float, float]
    way: int = 1  # +1: blows towards +axis, -1: towards -axis
    axis: Optional[int] = None  # 0 x, 1 y, 2 z; None: the thinnest direction of the box
    flow: Optional[float] = None
    curve: Optional[Sequence[Tuple[float, float]]] = None
    round: bool = False
    hub: float = 0.0  # part of the diameter that the motor covers (0 .. 0.8), round fans only
    temperature: Optional[float] = None  # of the air it takes in from outside; None: ambient


@dataclass
class Vent:
    """An opening, grille or filter. Air goes in or out by itself, whichever way the pressure drives."""

    name: str
    lo: Tuple[float, float, float]
    hi: Tuple[float, float, float]
    axis: Optional[int] = None
    free: float = 1.0  # the open part of the area (0.4 = 40 % holes)
    loss: Optional[float] = None  # pressure drop / (rho v^2 / 2), v = flow / whole area; None: from free
    resistance: float = 0.0  # Pa per m/s on top (a filter mat, from its data sheet)
    round: bool = False
    temperature: Optional[float] = None  # of the air that comes in from outside; None: ambient


@dataclass
class Side:
    """One of the six sides of the space."""

    kind: str = "wall"  # "wall" | "open" (air goes in and out freely) | "slip" (a mirror)
    held: Optional[float] = None  # wall: kept at this temperature (degrees C)
    film: Optional[float] = None  # wall: W/(m2 K) from its outside to `ambient`
    flux: float = 0.0  # wall: W/m2 going in
    velocity: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # wall: it slides (m/s), e.g. a belt


@dataclass
class Refine:
    """Cells no larger than `size` (mm) inside this box."""

    lo: Tuple[float, float, float]
    hi: Tuple[float, float, float]
    size: float


@dataclass
class Air:
    """The gas. None: worked out from its temperature and `Case.pressure` (dry air, ideal gas,
    Sutherland's formulas)."""

    density: Optional[float] = None  # kg/m3
    viscosity: Optional[float] = None  # Pa s
    conductivity: Optional[float] = None  # W/(m K)
    heat: Optional[float] = None  # J/(kg K)
    expansion: Optional[float] = None  # 1/K


@dataclass
class Case:
    lo: Tuple[float, float, float]
    hi: Tuple[float, float, float]
    solids: List[Solid] = field(default_factory=list)
    fans: List[Fan] = field(default_factory=list)
    vents: List[Vent] = field(default_factory=list)
    sides: dict = field(default_factory=dict)  # {"x-": Side(...), ...}; missing: insulated wall
    ambient: float = 25.0  # degrees C: the room, the air that comes in, what radiation goes to
    gravity: Tuple[float, float, float] = (0.0, 0.0, -GRAVITY)  # m/s2; (0, 0, 0): no natural airflow
    pressure: float = 101325.0  # Pa, of the room (1500 m up: about 84500)
    refine: List[Refine] = field(default_factory=list)
    air: Air = field(default_factory=Air)

    def side(self, key):
        return self.sides.get(key) or Side()


@dataclass
class Options:
    cells: int = 200000  # about this many cells
    edges: Any = None  # (x, y, z) arrays of grid planes in mm: used as they are, instead of `cells`
    gap_cells: int = 4  # at least this many cells across an air gap between two solids
    growth: float = 1.3  # how much larger a cell may be than the one before it
    turbulence: str = "auto"  # "auto" | "laminar" | "lvel" (always)
    radiation: bool = True  # outside surfaces to the surroundings, by Solid.emissivity
    check: bool = True  # solve a coarser grid too: gives the start and the error estimate
    rounds: int = 600  # at most this many rounds on the fine grid
    tolerance: float = 1e-3  # when a result counts as settled (see air_heat_core)
    flow: bool = True  # False: heat only, the air stands still
    threads: int = 0  # 0: as many as there are cores, at most 4


# -- what comes out --------------------------------------------------------------------------------
@dataclass
class SolidResult:
    name: str
    highest: float  # degrees C
    mean: float
    lowest: float
    power: float  # W made in it
    to_air: float  # W given to the air
    radiated: float  # W sent to the surroundings
    unsure: Optional[float] = None  # K: how far `highest` may be off because of the grid
    cells: int = 0


@dataclass
class FanResult:
    name: str
    flow: float  # m3/s through it, in its direction
    pressure: float  # Pa it adds (its curve at that flow; for a fixed flow: what it had to add)
    speed: float  # m/s, mean over its area
    temperature: float  # degrees C of the air going through


@dataclass
class VentResult:
    name: str
    flow_in: float  # m3/s (into the space; for one inside the space: towards +axis)
    flow_out: float  # m3/s
    temperature_out: float  # degrees C of the air that leaves (nan: none does)
    pressure: float  # Pa lost in it at the mean speed
    heat: float  # W the air carries out here


@dataclass
class Balance:
    """Where the heat goes (W) and what is missing. `missing` is a part of the heat made (0.01 = 1 %)."""

    made: float = 0.0
    by_air: float = 0.0  # through fans, vents and open sides
    by_sides: float = 0.0  # through the walls of the space and bodies that are held
    by_radiation: float = 0.0
    missing: float = 0.0
    air_missing: float = 0.0  # part of the airflow that is unaccounted for


@dataclass
class Result:
    """Every array is indexed [i, j, k] like the grid's cells. Air and solids share the arrays."""

    grid: "Grid"
    solid: Any  # int: which Case.solids a cell belongs to; -1: air
    temperature: Any  # degrees C
    velocity: Any  # (nx, ny, nz, 3) m/s, 0 in solids
    pressure: Any  # Pa above the room's, at the same height; 0 in solids
    turbulence: Any  # turbulent viscosity / air's own viscosity; 0: laminar
    solids: List[SolidResult]
    fans: List[FanResult]
    vents: List[VentResult]
    sides: dict  # {"x-": {"flow_in", "flow_out", "heat"}}: heat = W that leaves there
    balance: Balance
    converged: bool  # False: never show the numbers without `words`
    words: str  # one or two sentences for a person: settled or not, how sure
    notes: List[str]  # what was simplified or looks doubtful, one sentence each
    history: List[dict]  # per round: {"round", "grid", "mass", "motion", "heat", "highest"}
    seconds: float = 0.0
    coarse: Any = None  # the Result on the coarser grid, without its own `coarse`

    def named(self, items, name):
        for item in items:
            if item.name == name:
                return item
        raise KeyError(name)

    def solid_result(self, name):
        return self.named(self.solids, name)

    def fan(self, name):
        return self.named(self.fans, name)

    def vent(self, name):
        return self.named(self.vents, name)

    # -- looking up values anywhere (for colours on the model, slices and airflow lines) ---------------
    def temperature_at(self, points, solid=None):
        """Degrees C at points (n, 3) in mm. With `solid` (index in Case.solids) only that body's cells
        count, so a point on its surface gets the surface's temperature and not the air's."""
        g = self.grid
        i, j, k = g.find(points)
        if solid is None:
            return g.interpolate(self.temperature, points)
        mask = self.solid == solid
        return g.nearest(self.temperature, mask, points, start=(i, j, k))

    def velocity_at(self, points):
        """m/s (n, 3) at points (n, 3) in mm; 0 outside the space."""
        return self.grid.interpolate(self.velocity, points)

    def pressure_at(self, points):
        return self.grid.interpolate(self.pressure, points)

    def airflow_lines(self, starts, longest=None, steps=400, both=True):
        """The way the air takes through each start point: [(points (m, 3) mm, speed (m,) m/s), ...]."""
        return airflow_lines(self, starts, longest, steps, both)

    # -- saving ---------------------------------------------------------------------------------------
    def save(self, path):
        """Everything into one .npz file (compressed, single precision)."""
        save_result(self, path)


def load_result(path):
    """The Result that Result.save() wrote."""
    with np.load(path, allow_pickle=False) as data:
        head = json.loads(str(data["head"]))
        g = Grid(data["x"], data["y"], data["z"], head["grid_notes"])
        r = Result(
            grid=g,
            solid=data["solid"].astype(np.int32),
            temperature=data["temperature"].astype(float),
            velocity=data["velocity"].astype(float),
            pressure=data["pressure"].astype(float),
            turbulence=data["turbulence"].astype(float),
            solids=[SolidResult(**d) for d in head["solids"]],
            fans=[FanResult(**d) for d in head["fans"]],
            vents=[VentResult(**d) for d in head["vents"]],
            sides=head["sides"],
            balance=Balance(**head["balance"]),
            converged=head["converged"],
            words=head["words"],
            notes=head["notes"],
            history=head["history"],
            seconds=head["seconds"],
        )
    return r


def save_result(r, path):
    head = {
        "version": 1,
        "grid_notes": list(r.grid.notes),
        "solids": [dataclasses.asdict(s) for s in r.solids],
        "fans": [dataclasses.asdict(s) for s in r.fans],
        "vents": [dataclasses.asdict(s) for s in r.vents],
        "sides": r.sides,
        "balance": dataclasses.asdict(r.balance),
        "converged": bool(r.converged),
        "words": r.words,
        "notes": list(r.notes),
        "history": r.history,
        "seconds": r.seconds,
    }
    with open(path, "wb") as f:
        np.savez_compressed(
            f,
            head=np.array(json.dumps(head)),
            x=r.grid.x,
            y=r.grid.y,
            z=r.grid.z,
            solid=r.solid.astype(np.int16),
            temperature=r.temperature.astype(np.float32),
            velocity=r.velocity.astype(np.float32),
            pressure=r.pressure.astype(np.float32),
            turbulence=r.turbulence.astype(np.float32),
        )


def airflow_lines(r, starts, longest=None, steps=400, both=True):
    g = r.grid
    starts = np.atleast_2d(np.asarray(starts, float))
    lo = np.array([g.x[0], g.y[0], g.z[0]])
    hi = np.array([g.x[-1], g.y[-1], g.z[-1]])
    longest = longest or 4.0 * float(np.linalg.norm(hi - lo))
    ds = longest / steps
    fastest = float(np.sqrt((r.velocity**2).sum(-1)).max())
    out = []
    ways = (-1.0, 1.0) if both else (1.0,)
    tracks = []
    for way in ways:
        p = starts.copy()
        alive = np.ones(len(p), bool)
        pts, speeds, lives = [p.copy()], [np.linalg.norm(g.interpolate(r.velocity, p), axis=1)], [alive.copy()]

        def heading(q):
            v = g.interpolate(r.velocity, q)
            s = np.linalg.norm(v, axis=1)
            return v / np.maximum(s, 1e-12)[:, None], s

        for _ in range(steps):
            a, sa = heading(p)
            b, _s = heading(p + 0.5 * way * ds * a)
            q = p + way * ds * b
            alive &= (sa > 1e-4 * fastest) & np.all((q >= lo) & (q <= hi), axis=1)
            if not alive.any():
                break
            p = np.where(alive[:, None], q, p)
            pts.append(p.copy())
            speeds.append(heading(p)[1])
            lives.append(alive.copy())
        tracks.append((np.array(pts), np.array(speeds), np.array(lives)))
    for n in range(len(starts)):
        parts = []
        for way, (pts, speeds, lives) in zip(ways, tracks):
            m = lives[:, n]
            m[0] = True
            a, s = pts[m, n], speeds[m, n]
            parts.append((a[::-1], s[::-1]) if way < 0 else (a, s))
        if len(parts) == 2:
            out.append((np.vstack([parts[0][0], parts[1][0][1:]]), np.concatenate([parts[0][1], parts[1][1][1:]])))
        else:
            out.append(parts[0])
    return out


# -- the air ---------------------------------------------------------------------------------------
def air_at(temperature, pressure=101325.0, given=None):
    """Dry air at a temperature (degrees C) and pressure (Pa) as a complete Air: ideal gas; viscosity
    and conductivity by Sutherland's formulas (F. M. White, Viscous Fluid Flow, table 1-2 and 1-3)."""
    t = float(temperature) + ZERO_C
    given = given or Air()
    mu = 1.716e-5 * (t / 273.0) ** 1.5 * (273.0 + 111.0) / (t + 111.0)
    k = 0.0241 * (t / 273.0) ** 1.5 * (273.0 + 194.0) / (t + 194.0)

    def pick(value, default):
        return float(default if value is None else value)

    return Air(
        density=pick(given.density, pressure / (287.05 * t)),
        viscosity=pick(given.viscosity, mu),
        conductivity=pick(given.conductivity, k),
        heat=pick(given.heat, 1006.0 + 0.03 * (t - 300.0)),
        expansion=pick(given.expansion, 1.0 / t),
    )


def grille_loss(free):
    """Loss number of a thin plate with sharp-edged holes, from its open part `free` (0..1), for the
    speed in front of the plate: I. E. Idelchik, Handbook of Hydraulic Resistance, diagram 8-1."""
    s = min(max(float(free), 0.01), 1.0)
    return ((0.707 * (1.0 - s) ** 0.375 + 1.0 - s) / s) ** 2


def fan_pressure(curve, flow):
    """(pressure in Pa, slope in Pa/(m3/s)) of a fan curve at a flow. Outside its points the end pieces
    go on in a straight line, so a fan that air is forced through brakes it."""
    pts = sorted((float(q), float(p)) for q, p in curve)
    if len(pts) < 2:
        raise BadCase("A fan curve needs at least two points.")
    q = np.array([a for a, _ in pts])
    p = np.array([b for _, b in pts])
    n = int(np.clip(np.searchsorted(q, flow) - 1, 0, len(q) - 2))
    if q[n + 1] <= q[n]:
        raise BadCase("Two points of the fan curve have the same flow.")
    slope = (p[n + 1] - p[n]) / (q[n + 1] - q[n])
    return p[n] + slope * (flow - q[n]), slope


def open_air(lo, hi, gravity=(0, 0, -GRAVITY), above=2.0, around=1.0, below=0.75):
    """(lo, hi) of a space around a box standing in open air: `above`, `around` and `below` in box
    sizes (the largest of its edges along that direction's cross-section)."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    size = float((hi - lo).max())
    a, b = lo - around * size, hi + around * size
    g = np.asarray(gravity, float)
    if np.abs(g).max() > 0:
        n = int(np.argmax(np.abs(g)))
        up, down = (b, a) if g[n] < 0 else (a, b)
        s = 1.0 if g[n] < 0 else -1.0
        up[n] = (hi if s > 0 else lo)[n] + s * above * size
        down[n] = (lo if s > 0 else hi)[n] - s * below * size
    return tuple(a), tuple(b)


# -- the grid --------------------------------------------------------------------------------------
class Grid:
    """x, y, z: the grid planes in mm. Cell [i, j, k] lies between x[i] and x[i+1], and so on."""

    def __init__(self, x, y, z, notes=()):
        self.x, self.y, self.z = (np.asarray(a, float) for a in (x, y, z))
        self.notes = list(notes)

    @property
    def edges(self):
        return (self.x, self.y, self.z)

    @property
    def shape(self):
        return (len(self.x) - 1, len(self.y) - 1, len(self.z) - 1)

    @property
    def cells(self):
        return int(np.prod(self.shape))

    def centers(self):
        return tuple(0.5 * (e[1:] + e[:-1]) for e in self.edges)

    def widths(self):
        return tuple(np.diff(e) for e in self.edges)

    def volumes(self):
        """mm3 per cell."""
        a, b, c = self.widths()
        return a[:, None, None] * b[None, :, None] * c[None, None, :]

    def find(self, points):
        """The cell (i, j, k) each point lies in, clipped to the grid."""
        p = np.atleast_2d(np.asarray(points, float))
        return tuple(
            np.clip(np.searchsorted(e, p[:, n], side="right") - 1, 0, len(e) - 2) for n, e in enumerate(self.edges)
        )

    def interpolate(self, values, points):
        """Values between the cell centres (straight lines in each direction); outside the space 0."""
        p = np.atleast_2d(np.asarray(points, float))
        idx, w = [], []
        inside = np.ones(len(p), bool)
        for n, c in enumerate(self.centers()):
            e = self.edges[n]
            inside &= (p[:, n] >= e[0] - 1e-9) & (p[:, n] <= e[-1] + 1e-9)
            if len(c) == 1:
                idx.append((np.zeros(len(p), int), np.zeros(len(p), int)))
                w.append(np.zeros(len(p)))
                continue
            i = np.clip(np.searchsorted(c, p[:, n]) - 1, 0, len(c) - 2)
            idx.append((i, i + 1))
            w.append(np.clip((p[:, n] - c[i]) / (c[i + 1] - c[i]), 0.0, 1.0))
        out = 0.0
        tail = (1,) * (values.ndim - 3)
        for a in (0, 1):
            for b in (0, 1):
                for c in (0, 1):
                    f = (w[0] if a else 1 - w[0]) * (w[1] if b else 1 - w[1]) * (w[2] if c else 1 - w[2])
                    out = out + f.reshape((-1,) + tail) * values[idx[0][a], idx[1][b], idx[2][c]]
        return out * inside.reshape((-1,) + tail)

    def nearest(self, values, mask, points, start=None):
        """The value of the nearest cell in `mask` for each point (nan where there is none near)."""
        p = np.atleast_2d(np.asarray(points, float))
        i, j, k = start or self.find(p)
        out = np.where(mask[i, j, k], values[i, j, k], np.nan)
        cs = self.centers()
        best = np.where(mask[i, j, k], 0.0, np.inf)
        for reach in (1, 2, 4):
            todo = np.flatnonzero(~np.isfinite(best))
            if not len(todo):
                break
            r = range(-reach, reach + 1)
            for a in r:
                for b in r:
                    for c in r:
                        ii = np.clip(i[todo] + a, 0, values.shape[0] - 1)
                        jj = np.clip(j[todo] + b, 0, values.shape[1] - 1)
                        kk = np.clip(k[todo] + c, 0, values.shape[2] - 1)
                        d = (cs[0][ii] - p[todo, 0]) ** 2 + (cs[1][jj] - p[todo, 1]) ** 2 + (cs[2][kk] - p[todo, 2]) ** 2
                        ok = mask[ii, jj, kk] & (d < best[todo])
                        best[todo[ok]] = d[ok]
                        out[todo[ok]] = values[ii, jj, kk][ok]
        return out
