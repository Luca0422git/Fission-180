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

What is not in it: air that takes more room as it warms up on its way (only its lift is counted), water
or other liquids, sound, dust, changes over time, solder joints and wires. air_heat_core says when a
result is not to be trusted.
"""

import dataclasses
import json
import math
from dataclasses import dataclass, field
from typing import Any, List, Optional, Sequence, Tuple, Union
from .i18n import tr

try:
    import numpy as np
except ImportError:  # Quest, Android: the commands are grey there
    np = None

SIDES = ("x-", "x+", "y-", "y+", "z-", "z+")
GRAVITY = 9.80665
ZERO_C = 273.15
GAP_SHARE = 0.15  # of the largest cell: how fine the cells in a gap may become to reach SURE_GAP
SURE_GAP = 6  # cells across a gap between two warm faces for a sure result: see gap_error()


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
    hole: Optional[float] = None  # mm, width of one hole of a grille: small ones brake slow air more; None: not counted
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
    gap_cells: int = SURE_GAP  # this many cells across an air gap between two solids, if `cells` allows
    growth: float = 1.3  # how much larger a cell may be than the one before it
    wall: float = 1.0  # mm: the first cell on the outside of a body standing in open air
    spots: bool = True  # small cells where a chip sits on a badly conducting board (see _hot_plates)
    turbulence: str = "auto"  # "auto" | "laminar" | "lvel" (always)
    radiation: bool = True  # to the surroundings and between parts, by Solid.emissivity
    check: bool = True  # solve a coarser grid too: gives the start and the error estimate
    rounds: int = 600  # at most this many rounds on the fine grid
    tolerance: float = 1e-3  # when a result counts as settled (see air_heat_core)
    flow: bool = True  # False: heat only, the air stands still
    threads: int = 0  # 0: as many as there are cores, at most 4


# -- what comes out --------------------------------------------------------------------------------
@dataclass
class SolidResult:
    name: str
    highest: float  # degrees C, its hottest place (while the air swings: the average of that over the last stretch)
    mean: float
    lowest: float
    power: float  # W made in it
    to_air: float  # W given to the air
    radiated: float  # W sent to the surroundings
    unsure: Optional[float] = None  # K: how far `highest` may be off because of the grid; None: not known
    cells: int = 0
    # Its hottest place over the last stretch of rounds, when the air never comes to rest (see `steadiness`):
    peak: float = math.nan  # degrees C: the highest it got; equal to `highest` when nothing swings
    valley: float = math.nan  # degrees C: the lowest it got
    swing: float = 0.0  # K: peak - valley, the full width
    drift: float = 0.0  # K: the average over the stretch's second half minus that over its first
    steady: str = "settled"  # "settled", "swings" (judge the peak) or "moving" (judge nothing)
    vague: bool = False  # `unsure` is more than a quarter of its rise: do not judge it, use a finer grid


STEADY = ("settled", "swings", "moving")  # from good to bad
STILL = 0.5  # K: smaller moves mean nothing to a person ...
STILL_PART = 0.01  # ... nor do moves smaller than this part of the rise above the room
SWING_PART = 0.05  # of the rise: wider swings count only when their highest value comes back
VAGUE_PART = 0.25  # of the rise: a part whose doubt is larger is not judged ...
VAGUE = 1.0  # K: ... unless the doubt is smaller than this


def steadiness(rise, swing, drift, peaks=math.nan):
    """The one rule for one part. rise: its hottest place above the room, on average; swing: highest minus lowest
    over the last stretch; drift: how far the averages of the stretch's two halves are apart; peaks: how far the highest
    values of the two halves are apart (all K). A wide swing is believed when both its average and its highest value
    were the same in both halves."""
    least = max(STILL, STILL_PART * abs(rise))
    if not abs(drift) < least:  # also when it is nan
        return "moving"
    if swing <= least:
        return "settled"
    return "swings" if swing <= SWING_PART * abs(rise) or abs(peaks) < least else "moving"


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
    converged: bool  # `steady` is not "moving" and the heat adds up; False: never show the numbers without `words`
    words: str  # one or two sentences for a person: settled or not, how sure
    notes: List[str]  # what was simplified or looks doubtful, one sentence each
    history: List[dict]  # per round: {"round", "grid", "mass", "motion", "heat", "highest"}
    seconds: float = 0.0
    coarse: Any = None  # the Result on the coarser grid, without its own `coarse`
    steady: str = "moving"  # the worst `steady` of its solids
    touching: list = field(default_factory=list)  # [(body, body, mm)]: a hair of air between them was drawn and is closed here
    wall_cells: float = 0.0  # part of the rise that is missing because the first cells at the walls are thick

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
            touching=[tuple(t) for t in head.get("touching", ())],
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
        "touching": [list(t) for t in r.touching],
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


def grille_loss(free, hole=None, speed=None, viscosity=1.5e-5):
    """Loss number of a thin plate with sharp-edged holes, from its open part `free` (0..1), for the
    speed in front of the plate: I. E. Idelchik, Handbook of Hydraulic Resistance, diagram 8-1.

    With `hole` (mm) and `speed` (m/s in front of the plate, a number or an array; viscosity in m2/s) slow air is
    braked more: M. Ishizuka's fit to his measurements on perforated plates in rising warm air,
    40 (Re free^2 / (1 - free))^-0.63, Re from the hole and the speed in front, measured for Re 2.5 to 82, 10 to 63 %
    open, plates half as thick as a hole. The larger of the two counts, so the grille is never better than either says."""
    s = min(max(float(free), 0.01), 1.0)
    fast = ((0.707 * (1.0 - s) ** 0.375 + 1.0 - s) / s) ** 2
    if not hole or speed is None or s >= 1.0:
        return fast
    import numpy as np

    re = np.maximum(np.abs(speed) * float(hole) * 1e-3 / viscosity, 2.5)
    return np.maximum(fast, 40.0 * (re * s * s / (1.0 - s)) ** -0.63)


def gap_error(cells):
    """By which part too much slow air goes through a gap with this many equal cells across: 2 / n^2, which
    follows from the way the walls' friction is worked out (air_benchmarks.gap_narrow measures the same).
    Always too much air, so the parts look cooler than they are."""
    return 2.0 / max(int(cells), 1) ** 2


def narrow_gaps(grid, label, shut=((False, False),) * 3, least=0.5):
    """[(cells across, mm, axis)] of the air gaps between two bodies (or a body and a closed side of the
    space, shut[axis]) with fewer than SURE_GAP cells, the worst first. Gaps under `least` mm are left out:
    hardly any air moves in them, with few cells or many."""
    found = {}
    for n in range(3):
        lab = np.moveaxis(label, n, 0)
        m, e = lab.shape[0], grid.edges[n]
        for cells in range(1, min(SURE_GAP, m + 1)):
            for i in range(m - cells + 1):
                low = lab[i - 1] >= 0 if i else np.full(lab[0].shape, shut[n][0])
                high = lab[i + cells] >= 0 if i + cells < m else np.full(lab[0].shape, shut[n][1])
                both = low & high
                if e[i + cells] - e[i] >= least and both.any() and (both & (lab[i : i + cells] < 0).all(axis=0)).any():
                    key = (cells, round(float(e[i + cells] - e[i]), 3), n)
                    found[key] = True
    return sorted(found)


def fan_pressure(curve, flow):
    """(pressure in Pa, slope in Pa/(m3/s)) of a fan curve at a flow. Outside its points the end pieces
    go on in a straight line, so a fan that air is forced through brakes it."""
    pts = sorted((float(q), float(p)) for q, p in curve)
    if len(pts) < 2:
        raise BadCase("A fan curve needs at least two points.")  # no-tr (cooling_core.problems asks first)
    q = np.array([a for a, _ in pts])
    p = np.array([b for _, b in pts])
    n = int(np.clip(np.searchsorted(q, flow) - 1, 0, len(q) - 2))
    if q[n + 1] <= q[n]:
        raise BadCase("Two points of the fan curve have the same flow.")  # no-tr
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
        """The value of the nearest cell in `mask` for each point (nan when the mask is empty)."""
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
        todo = np.flatnonzero(~np.isfinite(best))
        some = np.argwhere(mask)
        if len(todo) and len(some):
            at = np.column_stack([cs[n][some[:, n]] for n in range(3)])
            for part in np.array_split(todo, max(1, len(todo) * len(some) // 4_000_000)):
                near = ((p[part, None, :] - at[None, :, :]) ** 2).sum(-1).argmin(axis=1)
                out[part] = values[tuple(some[near].T)]
        return out


PLATE_CELLS = 3  # through a badly conducting plate that carries a heat source ...
SOURCE_CELLS = 6  # along the plate across the heat source, and the same size next to it
PLATE_RESISTS = 1e-3, 1.0  # m2 K/W: ... of this resistance (thickness / conductivity); a circuit board has 5e-3, metal
# far less, and through an insulator hardly any heat goes at all
WALL = 0.45  # of its thickness: so near may another plane come to a wall's face
TOUCH = 0.1  # mm: parts closer than this touch ...
TOUCHING = 1e-3  # mm: ... and from here on that is told: so little air still resists the heat like two dry faces that touch


def _solid_planes(solid):
    """[per axis: [(position mm, area mm2, least distance mm, way), ...]]: where flat faces of a body lie along x, y or
    z. way: +1 the face looks up, -1 down, 0 it is too small to matter.
    The two faces of a wall, a fin or a sheet (material between them) must stay apart however thin it is, or it would
    vanish from the grid: they are given a bit less than half its thickness as the least distance to other planes."""
    out = [[], [], []]
    for lo, hi in solid.boxes or ():
        lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
        size = hi - lo
        for n in range(3):
            area = float(size[(n + 1) % 3] * size[(n + 2) % 3])
            own = WALL * float(size[n])
            out[n] += [(float(lo[n]), area, own, -1), (float(hi[n]), area, own, 1)]
    if solid.mesh is not None and len(solid.mesh[1]):
        pts, tris = np.asarray(solid.mesh[0], float), np.asarray(solid.mesh[1], int)
        a, b, c = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
        cross = np.cross(b - a, c - a)
        if np.einsum("ij,ij->", a - pts.mean(axis=0), cross) < 0:  # the triangles look inwards
            cross = -cross
        twice = np.linalg.norm(cross, axis=1)
        mid = (a + b + c) / 3.0
        for n in range(3):
            size = max(float(np.ptp(pts[:, n])), 1e-9)
            found = []  # (position, area, looks up?)
            for up in (False, True):
                flat = (cross[:, n] if up else -cross[:, n]) > 0.99999 * np.maximum(twice, 1e-30)
                if flat.any():
                    key = np.round(mid[flat, n] / (1e-5 * size)).astype(np.int64)
                    _u, inv = np.unique(key, return_inverse=True)
                    area = np.bincount(inv, 0.5 * twice[flat])
                    pos = np.bincount(inv, 0.5 * twice[flat] * mid[flat, n]) / np.maximum(area, 1e-30)
                    found += [(float(p), float(w), up) for p, w in zip(pos, area)]
            found += [(float(pts[:, n].min()), 0.0, False), (float(pts[:, n].max()), 0.0, True)]
            least = 0.01 * max(w for _p, w, _up in found)  # small steps and letters are not walls
            big = [(p, up) for p, w, up in found if w >= least or w == 0.0]
            low, high = np.array([p for p, up in big if not up]), np.array([p for p, up in big if up])
            for p, w, up in found:
                own, way = math.inf, 0
                if w >= least or w == 0.0:  # the material lies below a face that looks up, above one that looks down
                    other = low[low < p - 1e-9 * size] if up else high[high > p + 1e-9 * size]
                    way = 1 if up else -1
                    if len(other):
                        own = WALL * float(np.abs(other - p).min())
                out[n].append((p, w, own, way))
    return out


def _keep_gaps(found):
    """[per axis: [(position, area, least distance), ...]] of all bodies, from _solid_planes of each: the two sides of
    a thin gap of air (a board just above the floor) stay apart like the two faces of a wall. Bodies closer than
    TOUCH count as touching."""
    ends = [[(min(p[0] for p in f), max(p[0] for p in f)) if f else (0.0, 0.0) for f in planes] for planes in found]
    out = [[], [], []]
    for n in range(3):
        rest = [m for m in range(3) if m != n]
        sides = [[np.array([p[0] for p in planes[n] if p[3] == way]) for way in (-1, 1)] for planes in found]
        for a, planes in enumerate(found):
            near = [b for b in range(len(found)) if all(ends[a][m][0] < ends[b][m][1] and ends[b][m][0] < ends[a][m][1] for m in rest)]
            low = np.sort(np.concatenate([sides[b][0] for b in near] or [np.zeros(0)]))
            high = np.sort(np.concatenate([sides[b][1] for b in near] or [np.zeros(0)]))
            for p, w, own, way in planes[n]:
                if way > 0:
                    k = np.searchsorted(low, p + TOUCH)
                    own = min(own, WALL * (low[k] - p)) if k < len(low) else own
                elif way < 0:
                    k = np.searchsorted(high, p - TOUCH, side="right")
                    own = min(own, WALL * (p - high[k - 1])) if k else own
                out[n].append((p, w, own))
    return out


def closed_gaps(case, grid, label):
    """[(body, body, mm), ...]: bodies drawn with a hair of air between two flat faces that touch on this grid. The air
    would keep much of the heat back (0.1 mm as much as 0.8 mm of plastic), so what they show may be far too cool."""
    planes = [_solid_planes(solid) for solid in case.solids]
    found = {}
    for n in range(3):
        lab, e = np.moveaxis(label, n, 0), grid.edges[n]
        for a, below in enumerate(planes):
            for b, above in enumerate(planes):
                if a == b:
                    continue
                for p in (f[0] for f in below[n] if f[3] > 0 and f[1] > 0):
                    for q in (f[0] for f in above[n] if f[3] < 0 and f[1] > 0):
                        if TOUCHING < q - p <= TOUCH + 1e-9:
                            i = int(np.argmin(np.abs(e - 0.5 * (p + q))))
                            if 0 < i < len(e) - 1 and bool(((lab[i - 1] == a) & (lab[i] == b)).any()):
                                pair = (min(a, b), max(a, b))
                                found[pair] = max(found.get(pair, 0.0), q - p)
    return [(case.solids[a].name, case.solids[b].name, float(wide)) for (a, b), wide in sorted(found.items())]


def _opening_axis(o):
    if o.axis is not None:
        return int(o.axis)
    return int(np.argmin(np.abs(np.asarray(o.hi, float) - np.asarray(o.lo, float))))


def same_hole(one, other):
    """True when two openings lie on each other, at the same depth."""
    n = _opening_axis(one)
    if _opening_axis(other) != n:
        return False
    (a, b), (c, d) = (np.sort(np.array([o.lo, o.hi], float), axis=0) for o in (one, other))
    over = np.minimum(b, d) - np.maximum(a, c)
    across = [m for m in range(3) if m != n]
    if min(over[m] for m in across) <= TOUCH:
        return False
    if over[n] <= TOUCH and abs(a[n] + b[n] - c[n] - d[n]) > 2 * TOUCH:  # one behind the other
        return False
    if one.round and other.round:  # their boxes may meet at the corners
        apart = 0.5 * (a + b - c - d)[across]
        return float(np.hypot(*(2 * apart / (b - a + d - c)[across]))) < 1.0
    return True


def one_hole(one, other):
    return tr("{one} and {other} blow through the same hole. Keep one of them there, with the flow or the curve of both together.", one=one, other=other)


def _merge(planes, lo, hi, near, most=90):
    """Planes (position, weight, near) closer than their `near` (or the common one, if that is less) to a
    heavier one are left out; lo and hi always stay."""
    kept = [lo, hi]
    for pos, _w, own in sorted(planes, key=lambda p: -p[1]):
        if lo < pos < hi and min(abs(pos - k) for k in kept) >= min(near, own):
            kept.append(pos)
            if len(kept) >= most:
                break
    return np.array(sorted(kept))


def _spread(planes, sizes, limits, largest, growth):
    """Grid planes between `planes`: a cell next to plane p is about sizes[p] wide, grows by `growth`
    from there, and is never wider than limits[interval] or `largest`."""
    edges = [planes[:1]]
    slope = growth - 1.0
    at = np.minimum(sizes, largest)
    # a narrow interval makes its neighbours start narrow; the thin layer of rising air beside a case's wall needs it
    wide = np.diff(planes)
    room = np.minimum(np.minimum(limits, wide), largest)
    at[:-1] = np.minimum(at[:-1], room * 1.5)
    at[1:] = np.minimum(at[1:], room * 1.5)
    for n in range(len(planes) - 1):
        a, b = planes[n], planes[n + 1]
        x = np.linspace(a, b, 65)
        h = np.min(at[:, None] + slope * np.abs(x[None, :] - planes[:, None]), axis=0)
        h = np.minimum(h, room[n])
        d = np.concatenate([[0.0], np.cumsum(0.5 * (1 / h[1:] + 1 / h[:-1]) * np.diff(x))])
        count = max(1, int(math.ceil(d[-1] - 0.05)))
        inner = np.interp(np.arange(1, count) * d[-1] / count, d, x)
        edges.append(np.append(inner, b))
    return np.concatenate(edges)


def _extent(solid):
    """(low corner, high corner) of a body in mm, or None."""
    pts = [np.asarray(b, float) for b in solid.boxes or ()]
    if solid.mesh is not None and len(solid.mesh[0]):
        pts.append(np.asarray(solid.mesh[0], float))
    return (np.vstack(pts).min(axis=0), np.vstack(pts).max(axis=0)) if pts else None


def _hot_plates(case):
    """[per axis: [(from, to, cell), ...]]: where plates that conduct heat badly (circuit boards) touch a body that
    makes heat: the plate's thickness, and along the plate the ends of that body, with the cell size wanted there. The
    heat of a chip spreads inside the board on its way through and out from under its edges; with one cell from face
    to face it seems to spread only behind half the board, and the chip comes out too hot."""
    out = [[], [], []]
    ends = [_extent(solid) for solid in case.solids]
    makers = [e for e, solid in zip(ends, case.solids) if e is not None and solid.power]
    for e, solid in zip(ends, case.solids):
        if e is None or solid.held is not None:
            continue
        size = e[1] - e[0]
        n = int(np.argmin(size))
        k = float(np.broadcast_to(np.asarray(solid.conductivity, float), 3)[n])
        if size[n] > 0.25 * np.delete(size, n).min() or not PLATE_RESISTS[0] <= size[n] * 1e-3 / max(k, 1e-9) <= PLATE_RESISTS[1]:
            continue
        near = TOUCH + 1e-6 * float(size.max())
        on = [m for m in makers if m is not e and np.all(m[0] <= e[1] + near) and np.all(m[1] >= e[0] - near)]
        if on:
            out[n].append((float(e[0][n]), float(e[1][n]), float(size[n]) / PLATE_CELLS))
        for m in on:
            for a in range(3):
                if a != n:
                    out[a].append((float(m[0][a]), float(m[1][a]), float(m[1][a] - m[0][a]) / SOURCE_CELLS))
    return out


def make_grid(case, options):
    """The grid for a case: planes on every flat face, fine near them and in narrow gaps."""
    lo, hi = np.asarray(case.lo, float), np.asarray(case.hi, float)
    if not np.all(np.isfinite(lo)) or not np.all(np.isfinite(hi)) or np.any(hi - lo <= 0):
        raise BadCase("The space for the air has no size.")  # no-tr
    if options.edges is not None:
        return Grid(*options.edges)
    if options.cells < 64:
        raise BadCase("At least 64 cells are needed.")  # no-tr
    base = float(np.prod(hi - lo) / options.cells) ** (1 / 3)
    hard = _keep_gaps([_solid_planes(solid) for solid in case.solids])
    soft = [[], [], []]
    for o in list(case.fans) + list(case.vents):
        axis = _opening_axis(o)
        for n in range(3):
            a, b = sorted((float(o.lo[n]), float(o.hi[n])))
            weight = float(np.prod(np.delete(np.abs(np.subtract(o.hi, o.lo)), axis)))
            soft[n] += [((a + b) / 2, weight, math.inf)] if n == axis and b - a < base else [(a, weight, math.inf), (b, weight, math.inf)]
    for r in case.refine:
        for n in range(3):
            soft[n] += [(float(r.lo[n]), 0.0, math.inf), (float(r.hi[n]), 0.0, math.inf)]
    size = hi - lo
    planes = [_merge(hard[n] + soft[n], lo[n], hi[n], max(0.12 * base, 2e-4 * size[n])) for n in range(3)]
    rough = rasterize(case, Grid(*planes), openings=False, thin=False)[0]
    air = rough < 0
    notes = []
    limits, sizes_at = [], []
    for n in range(3):
        a = np.moveaxis(air, n, 0)
        wide = np.diff(planes[n])
        gap = np.zeros(len(wide), bool)  # air here with a body on both sides
        shut = [case.side(SIDES[2 * n + e]).kind == "wall" for e in (0, 1)]
        for m in range(len(wide)):
            left = ~a[m - 1] if m else np.full(a[0].shape, shut[0])
            right = ~a[m + 1] if m + 1 < len(wide) else np.full(a[0].shape, shut[1])
            gap[m] = bool((a[m] & left & right).any())
        face = np.zeros(len(planes[n]), bool)  # a body's surface lies in this plane
        face[1:-1] = (a[1:] != a[:-1]).reshape(len(wide) - 1, -1).any(axis=1) if len(wide) > 1 else False
        face[0], face[-1] = shut
        limits.append(gap)
        sizes_at.append(face)

    # a fan in the edge of the space blows through it like a duct: no still air around the outermost walls
    duct = any(
        min(o.lo[a], o.hi[a]) <= lo[a] + 1e-3 * size[a] or max(o.lo[a], o.hi[a]) >= hi[a] - 1e-3 * size[a]
        for o in case.fans for a in [_opening_axis(o)]
    )
    plates = _hot_plates(case) if options.spots else [[], [], []]
    hot = [[], [], []]
    for solid in case.solids:
        if solid.power:
            boxes = np.array([np.sort(np.array(b, float), axis=0) for b in solid.boxes or ()]).reshape(-1, 2, 3)
            low, high = boxes[:, 0], boxes[:, 1]
            if solid.mesh is not None and len(solid.mesh[0]):
                p = np.asarray(solid.mesh[0], float)
                low, high = np.vstack([low, p.min(axis=0)]), np.vstack([high, p.max(axis=0)])
            if len(low):
                for n in range(3):
                    hot[n].append((float(low[:, n].min()), float(high[:, n].max())))

    def build(largest, gap_cells, growth):
        out = []
        for n in range(3):
            wide = np.diff(planes[n])
            # the narrowest gaps get fewer: four cells across a hair would cost the cells everything else needs
            # but before empty air: what a part gives off is decided in the gaps beside it
            across = np.clip(np.ceil(wide / (GAP_SHARE * largest)), 1, gap_cells)
            limit = np.where(limits[n], wide / across, np.inf)
            mid = 0.5 * (planes[n][1:] + planes[n][:-1])
            for a, b in hot[n]:  # whatever makes heat: three cells or more
                inside = (mid > a) & (mid < b)
                limit[inside] = np.minimum(limit[inside], max((b - a) / 3, 0.2 * largest))
            for a, b, cell in plates[n]:
                inside = (mid > a) & (mid < b)
                limit[inside] = np.minimum(limit[inside], cell)
            for o in list(case.fans) + list(case.vents):
                if n != _opening_axis(o):
                    a, b = sorted((o.lo[n], o.hi[n]))
                    mid = 0.5 * (planes[n][1:] + planes[n][:-1])
                    inside = (mid > a) & (mid < b)
                    limit[inside] = np.minimum(limit[inside], (b - a) / (2 * gap_cells if o.round else gap_cells))
            for r in case.refine:
                mid = 0.5 * (planes[n][1:] + planes[n][:-1])
                inside = (mid > r.lo[n]) & (mid < r.hi[n])
                limit[inside] = np.minimum(limit[inside], r.size)
            sizes = np.where(sizes_at[n], 0.4 * largest, np.inf)
            # The outermost walls: still air rises along them in a layer of some 5 mm, whatever the size of the space,
            # and cells thicker than a fifth of it take up too much heat (air_benchmarks.cube_warm: 20 % at 0.4).
            faces = np.flatnonzero(sizes_at[n][1:-1]) + 1
            if len(faces) and not duct:
                for end, at in ((0, faces[0]), (1, faces[-1])):
                    if case.side(SIDES[2 * n + end]).kind == "open" and not sizes_at[n][-end]:
                        sizes[at] = min(sizes[at], options.wall)
            for a, b, cell in plates[n]:
                ends = np.minimum(np.abs(planes[n] - a), np.abs(planes[n] - b)) < 1e-6 * size[n] + TOUCH
                sizes[ends] = np.minimum(sizes[ends], cell)
            out.append(_spread(planes[n], sizes, limit, largest, growth))
        return out

    def count(edges):
        return int(np.prod([len(e) - 1 for e in edges]))

    # As fine as the number of cells allows. When thin walls and small parts use up the cells, let the cells
    # grow faster and put fewer into the gaps, before the rest of the space becomes too coarse.
    tries = [(options.gap_cells, options.growth), (options.gap_cells, 1.45), (4, 1.45), (3, 1.45), (3, 1.7), (2, 1.7), (2, 2.0), (1, 2.2)]
    for gap_cells, growth in tries:
        gap_cells = min(gap_cells, max(1, options.gap_cells))
        growth = max(growth, options.growth)
        small, large = 0.05 * base, 2.5 * base
        if count(build(large, gap_cells, growth)) > options.cells and (gap_cells, growth) != tries[-1]:
            continue
        for _ in range(30):
            mid = math.sqrt(small * large)
            if count(build(mid, gap_cells, growth)) <= options.cells:
                large = mid
            else:
                small = mid
        break
    edges = build(large, gap_cells, growth)
    fewest = options.gap_cells
    for n in range(3):
        for a, b, gap in zip(planes[n][:-1], planes[n][1:], limits[n]):
            if gap and b - a > 0.3 * base:
                fewest = min(fewest, int(((edges[n] > a) & (edges[n] < b)).sum()) + 1)
    if fewest < options.gap_cells:
        # no-tr: begin (cooling_core.grid_words reads these notes and says it in its own words)
        notes.append(
            f"With about {options.cells} cells there is room for only {fewest} across some gaps between parts "
            f"({options.gap_cells} are wanted): use more cells for a surer result."
        )
    grid = Grid(*edges, notes=notes)
    if grid.cells > 1.3 * options.cells:
        grid.notes.append(f"The many small faces need {grid.cells} cells, more than the {options.cells} asked for.")
    # no-tr: end
    return grid


def coarser(grid, factor=2):
    """The same space with `factor` cells made one where the planes allow it (for the start and the
    error estimate): every second plane goes."""
    out = []
    for e in grid.edges:
        n = len(e) - 1
        keep = np.arange(0, n + 1, factor)
        if keep[-1] != n:
            keep = np.append(keep, n)
        out.append(e[keep])
    return Grid(*out)


def _inside_mesh(points, triangles, centers, axis, edges=None):
    """(inside (nx, ny, nz) bool, rays that crossed the surface an odd number of times, thin). Rays along
    `axis` through the cell centres count the triangles they cross. thin (only with the grid's `edges`): cells
    where the body lies between two neighbouring centres and reaches neither, so that air would pass through it."""
    order = [(axis + 1) % 3, (axis + 2) % 3, axis]
    p = np.asarray(points, float)[:, order]
    u, v, w = (centers[n] for n in order)
    nu, nv, nw = len(u), len(v), len(w)
    # a hair beside the centre, so that no ray runs along an edge of the mesh
    du = np.gradient(u) if nu > 1 else np.array([1.0])
    dv = np.gradient(v) if nv > 1 else np.array([1.0])
    u = u + 1.2345e-5 * du
    v = v + 0.7391e-5 * dv
    t = p[np.asarray(triangles, int)]
    lo, hi = t.min(axis=1), t.max(axis=1)
    i0, i1 = np.searchsorted(u, lo[:, 0]), np.searchsorted(u, hi[:, 0])
    j0, j1 = np.searchsorted(v, lo[:, 1]), np.searchsorted(v, hi[:, 1])
    many = (i1 - i0) * (j1 - j0)
    use = np.flatnonzero(many > 0)
    crossings = np.zeros((nu, nv, nw + 1), np.int32)
    places = np.zeros((nu, nv, nw + 1)) if edges is not None else None
    start = 0
    total = np.cumsum(many[use])
    while start < len(use):
        done = total[start - 1] if start else 0
        stop = max(start + 1, int(np.searchsorted(total, done + 2_000_000)))
        part = use[start:stop]
        start = stop
        rep = np.repeat(np.arange(len(part)), many[part])
        first = np.cumsum(many[part]) - many[part]
        local = np.arange(len(rep)) - first[rep]
        rows = (j1 - j0)[part][rep]
        i = i0[part][rep] + local // rows
        j = j0[part][rep] + local % rows
        a, b, c = t[part, 0][rep], t[part, 1][rep], t[part, 2][rep]
        x, y = u[i], v[j]
        area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        ok = np.abs(area) > 1e-14
        with np.errstate(divide="ignore", invalid="ignore"):
            wb = ((x - a[:, 0]) * (c[:, 1] - a[:, 1]) - (y - a[:, 1]) * (c[:, 0] - a[:, 0])) / area
            wc = ((b[:, 0] - a[:, 0]) * (y - a[:, 1]) - (b[:, 1] - a[:, 1]) * (x - a[:, 0])) / area
            hit = ok & (wb >= 0) & (wc >= 0) & (wb + wc <= 1)
        z = a[hit, 2] + wb[hit] * (b[hit, 2] - a[hit, 2]) + wc[hit] * (c[hit, 2] - a[hit, 2])
        at = (i[hit], j[hit], np.searchsorted(w, z))
        np.add.at(crossings, at, 1)
        if places is not None:
            np.add.at(places, at, z)
    odd = crossings.sum(axis=2) % 2 == 1
    inside = np.cumsum(crossings, axis=2)[:, :, :nw] % 2 == 1
    inside[odd] = False
    back = np.argsort(order)
    thin = None
    if places is not None:
        thin = np.zeros_like(inside)
        none = np.zeros((nu, nv, 1), bool)
        before, after = np.concatenate([none, inside], axis=2), np.concatenate([inside, none], axis=2)
        i, j, k = np.nonzero((crossings >= 2) & ~before & ~after & ~odd[:, :, None])
        middle = places[i, j, k] / crossings[i, j, k]
        cell = np.searchsorted(edges[axis], middle, side="right") - 1
        cell = np.clip(cell, np.maximum(k - 1, 0), np.minimum(k, nw - 1))
        # what lies outside the space is no wall in it
        here = (middle >= edges[axis][0]) & (middle <= edges[axis][-1])
        thin[i[here], j[here], cell[here]] = True
        thin = thin.transpose(back)
    return inside.transpose(back), int(odd.sum()), thin


@dataclass
class Opening:
    """A Fan or Vent on the grid: the faces of plane `plane` (0..n) across `axis`."""

    what: Any  # the Fan or Vent
    axis: int
    plane: int
    faces: Any  # bool over the two other directions, in their order (y z | x z | x y)
    outside: int  # -1: leads out at the low side, +1: at the high side, 0: inside the space
    area: float  # mm2, the real one (a circle is not the sum of its squares)
    fan: bool


def _span(edges, centers, lo, hi):
    """(the cells along one direction that a box fills, thinner than the cells?): those whose centre lies in it, or
    the one it lies in when it reaches no centre."""
    m = (centers > lo) & (centers < hi)
    middle = 0.5 * (lo + hi)
    if m.any() or not edges[0] <= middle <= edges[-1]:
        return m, False
    m[min(max(int(np.searchsorted(edges, middle, side="right")) - 1, 0), len(m) - 1)] = True
    return m, True


def _hollows(solid):
    """The closed hollows inside a mesh body, each as its own mesh: the pieces of its surface that look inwards."""
    if solid.mesh is None or not len(solid.mesh[1]):
        return []
    from scipy import sparse
    from scipy.sparse.csgraph import connected_components

    pts, tris = np.asarray(solid.mesh[0], float), np.asarray(solid.mesh[1], int)
    size = max(float(np.ptp(pts, axis=0).max()), 1e-9)
    _u, same = np.unique(np.round(pts / (1e-6 * size)).astype(np.int64), axis=0, return_inverse=True)
    t = same.reshape(-1)[tris]
    n = int(t.max()) + 1
    links = sparse.coo_matrix((np.ones(2 * len(t)), (np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]])), shape=(n, n))
    piece = connected_components(links, directed=False)[1][t[:, 0]]
    a, b, c = (pts[tris[:, m]] - pts.mean(axis=0) for m in range(3))
    volume = np.bincount(piece, np.einsum("ij,ij->i", a, np.cross(b, c)) / 6.0)
    way = np.sign(volume.sum())
    return [(pts, tris[piece == m]) for m in np.flatnonzero(volume * way < -1e-6 * abs(volume.sum()))]


def _box_hollow(solid, grid):
    """The cells whose centre lies in a closed hollow between the boxes of a body, and those beyond all its boxes."""
    from scipy import ndimage

    boxes = np.sort(np.array(solid.boxes, float), axis=1)
    planes = [np.unique(boxes[:, :, n]) for n in range(3)]
    planes = [np.concatenate([[e[0] - 1], e, [e[-1] + 1]]) for e in planes]  # air all around
    middle = [0.5 * (e[1:] + e[:-1]) for e in planes]
    full = np.zeros([len(m) for m in middle], bool)
    for lo, hi in boxes:
        full[np.ix_(*((m > lo[n]) & (m < hi[n]) for n, m in enumerate(middle)))] = True
    places = ndimage.label(~full)[0]
    closed = (places > 0) & (places != places[0, 0, 0])
    at, beyond = [], np.zeros(grid.shape, bool)
    for n, c in enumerate(grid.centers()):
        at.append(np.clip(np.searchsorted(planes[n], c) - 1, 0, len(middle[n]) - 1))
        shape = [1, 1, 1]
        shape[n] = -1
        beyond |= ((c < planes[n][1]) | (c > planes[n][-2])).reshape(shape)
    return closed[np.ix_(*at)], beyond


def _lost_walls(case, grid, label):
    """The names of the bodies whose closed hollow is not closed on the grid (before fans and vents are cut)."""
    from scipy import ndimage

    lost = []
    cs = grid.centers()
    places = None
    for solid in case.solids:
        checks = [(_inside_mesh(*mesh, cs, 2)[0], None) for mesh in _hollows(solid)]
        if len(solid.boxes or ()) > 1:
            checks.append(_box_hollow(solid, grid))
        for inside, beyond in checks:
            inside = inside & (label < 0)
            if not inside.any():
                continue
            if places is None:
                places = ndimage.label(label < 0)[0]
            beyond = _outside(grid, solid) if beyond is None else beyond
            if np.any(np.isin(places, np.unique(places[inside])) & beyond):
                lost.append(solid.name)
                break
    return lost


def _outside(grid, solid):
    """The cells beyond the box around a mesh body."""
    p = np.asarray(solid.mesh[0], float)[np.unique(np.asarray(solid.mesh[1], int))]
    out = np.zeros(grid.shape, bool)
    for n, c in enumerate(grid.centers()):
        shape = [1, 1, 1]
        shape[n] = -1
        out |= ((c < p[:, n].min()) | (c > p[:, n].max())).reshape(shape)
    return out


def _join(label, n):
    """A slanted sheet's cells may meet only at their edges, and no heat would run along it: one more cell per step
    joins them. Takes only air."""
    for _again in range(2):
        mine = label == n
        add = np.zeros(label.shape, bool)
        for a in range(3):
            b = (a + 1) % 3
            m, out = np.moveaxis(mine, (a, b), (0, 1)), np.moveaxis(add, (a, b), (0, 1))
            low, up = m[:-1, :-1], m[1:, 1:]
            right, left = m[1:, :-1], m[:-1, 1:]
            out[1:, :-1] |= low & up & ~right & ~left
            out[:-1, :-1] |= right & left & ~low & ~up
        add &= label < 0
        if not add.any():
            break
        label[add] = n


def rasterize(case, grid, openings=True, thin=True):
    """(which body each cell belongs to (-1 air), the Openings, notes).

    A cell belongs to the body its centre lies in. Walls between two neighbouring centres that reach neither (a
    slanted sheet, or a rough grid) become one cell thick (thin), so that no air passes through them; make_grid puts
    planes on the flat ones, so that those keep their thickness. BadCase when a closed hollow is not closed here."""
    label = np.full(grid.shape, -1, np.int32)
    cs = grid.centers()
    edges = grid.edges if thin else None
    notes, patches = [], []
    for n, solid in enumerate(case.solids):
        filled, patch = np.zeros(grid.shape, bool), np.zeros(grid.shape, bool)
        for lo, hi in solid.boxes or ():
            lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
            m, flat = zip(*(_span(grid.edges[a], cs[a], lo[a], hi[a]) for a in range(3)))
            if thin or not any(flat):
                (patch if any(flat) else filled)[np.ix_(*m)] = True
        if solid.mesh is not None and len(solid.mesh[1]):
            inside, odd, between = _inside_mesh(*solid.mesh, cs, 2, edges)
            more = [_inside_mesh(*solid.mesh, cs, a, edges) for a in (0, 1)] if odd or thin else []
            if odd:  # the mesh has a hole or a double face: two of three directions decide
                inside = (inside.astype(int) + more[0][0] + more[1][0]) >= 2
                if openings and max(odd, more[0][1], more[1][1]) > 2:
                    notes.append(tr("The surface of {body} is not closed; its shape may be off by some cells.", body=solid.name))
            filled |= inside
            if thin:
                patch |= between | more[0][2] | more[1][2]
        patch &= ~filled
        if not filled.any() and patch.any():
            filled, patch = patch, filled
            if openings:
                notes.append(f"{solid.name} is thinner than the cells; it was made one cell thick.")  # no-tr (grid_words)
        elif patch.any():
            patches.append((n, patch))
            if openings and patch.sum() > 0.05 * filled.sum():
                notes.append(f"Parts of {solid.name} are thinner than the cells; there they were made one cell thick.")  # no-tr (grid_words)
        if not filled.any():
            pts = [np.mean(b, axis=0) for b in (solid.boxes or ())]
            if solid.mesh is not None and len(solid.mesh[0]):
                p, t = np.asarray(solid.mesh[0], float), np.asarray(solid.mesh[1], int)
                pts += list(p[t].mean(axis=1)) if len(t) else list(p)
            pts = np.array([p for p in pts if np.all(p >= case.lo) and np.all(p <= case.hi)])
            if len(pts):
                filled[grid.find(pts)] = True
                if openings:
                    notes.append(f"{solid.name} is thinner than the cells; it was made one cell thick.")  # no-tr (grid_words)
            elif openings:
                notes.append(tr("{name} lies outside the space and was left out.", name=solid.name))
        label[filled] = n
    for n, patch in patches:  # last, and only where there is air: they close walls, they take no other part's place
        label[patch & (label < 0)] = n
    if thin:
        for n, solid in enumerate(case.solids):
            if solid.mesh is not None:
                _join(label, n)
    if openings:
        lost = _lost_walls(case, grid, label)
        if lost:
            raise BadCase(
                f"The walls of {lost[0]} are lost on this grid: air would pass where the drawing is closed. Use more cells."  # no-tr (grid_words)
            )
    found = []
    if openings:
        for o in case.fans:
            found.append(_place(o, True, grid, label, case, notes))
        for o in case.vents:
            found.append(_place(o, False, grid, label, case, notes))
        for n, solid in enumerate(case.solids):
            if solid.power and not (label == n).any():
                raise BadCase(tr("{body} makes heat but no cell of the space belongs to it.", body=solid.name))
    return label, [o for o in found if o is not None], notes


def thickened(case, grid, label):
    """Per body the part of its cells' volume that is really drawn, 1.0 where nothing is far off. Below 1 for a sheet
    that lies slanted between the cells and was made one cell thick: it must not carry more heat than the real one."""
    volume = grid.volumes()
    out = []
    for n, solid in enumerate(case.solids):
        share = 1.0
        if solid.mesh is not None and len(solid.mesh[1]) and not solid.boxes:
            p, t = np.asarray(solid.mesh[0], float), np.asarray(solid.mesh[1], int)
            p = p - p.mean(axis=0)
            drawn = abs(np.einsum("ij,ij->", p[t[:, 0]], np.cross(p[t[:, 1]], p[t[:, 2]]))) / 6.0
            cells = float(volume[label == n].sum())
            if 0 < drawn < 0.9 * cells:
                share = drawn / cells
        out.append(share)
    return out


def _place(o, fan, grid, label, case, notes):
    axis = _opening_axis(o)
    others = [n for n in range(3) if n != axis]
    lo = np.minimum(np.asarray(o.lo, float), np.asarray(o.hi, float))
    hi = np.maximum(np.asarray(o.lo, float), np.asarray(o.hi, float))
    e = grid.edges[axis]
    cs = grid.centers()
    near = 1e-3 * (e[-1] - e[0])
    if hi[axis] < e[0] - near or lo[axis] > e[-1] + near:
        notes.append(tr("{name} lies outside the space and was left out.", name=o.name))
        return None
    outside = -1 if lo[axis] <= e[0] + near else 1 if hi[axis] >= e[-1] - near else 0
    if outside:
        plane = 0 if outside < 0 else len(e) - 1
    else:
        plane = int(np.argmin(np.abs(e - 0.5 * (lo[axis] + hi[axis]))))
        plane = min(max(plane, 1), len(e) - 2)
    a, b = np.meshgrid(cs[others[0]], cs[others[1]], indexing="ij")
    mid, half = 0.5 * (lo + hi)[others], 0.5 * (hi - lo)[others]
    if np.any(half <= 0):
        raise BadCase(tr("{name} has no area.", name=o.name))
    ra, rb = (a - mid[0]) / half[0], (b - mid[1]) / half[1]
    area = 4 * half[0] * half[1]
    if o.round:
        r2 = ra**2 + rb**2
        faces = r2 < 1.0
        area *= math.pi / 4
        hub = float(getattr(o, "hub", 0.0) or 0.0)
        if hub > 0:
            core = r2 < hub**2
            if (faces & ~core).any():
                faces &= ~core
                area *= 1 - hub**2
    else:
        faces = (np.abs(ra) < 1.0) & (np.abs(rb) < 1.0)
    if not faces.any():
        i = np.argmin(np.abs(cs[others[0]] - mid[0]))
        j = np.argmin(np.abs(cs[others[1]] - mid[1]))
        faces[i, j] = True
    lab = np.moveaxis(label, axis, 0)  # a view: writing to it cuts the bodies
    c = cs[axis]
    lab[np.ix_((c > lo[axis]) & (c < hi[axis]))] = np.where(faces, -1, lab[(c > lo[axis]) & (c < hi[axis])])
    # Drawn flat on a wall: go on through that one body, on each side, until there is air. The wall is as thick as
    # its thinnest columns of cells; where the body goes on much further, a rib or a post stands behind the wall, and
    # it stays from the wall's back on.
    width = np.diff(e)
    ribs = np.zeros_like(faces)
    ways = [(first, step) for first, step in ((plane - 1, -1), (plane, 1)) if 0 <= first < lab.shape[0]]
    covered = {first: (faces & (lab[first] >= 0)).sum() / faces.sum() for first, _step in ways}
    for first, step in ways:
        body = lab[first].copy()
        through = faces & (body >= 0)
        if covered[first] < 0.5 <= max(covered.values()):  # the wall is on the other side; here only a rib touches it
            ribs |= through
        else:
            todo, deep, m = through.copy(), np.zeros(faces.shape), first
            while todo.any() and 0 <= m < lab.shape[0]:
                deep[todo] += width[m]
                m += step
                if 0 <= m < lab.shape[0]:
                    todo &= lab[m] == body
            if not through.any():
                continue
            wall = float(np.quantile(deep[through], 0.1, method="lower"))
            ribs |= through & (deep > 1.5 * wall)
            done, m = 0.0, first
            while 0 <= m < lab.shape[0] and done < deep.max() - 1e-9:
                cut = through & (done < np.where(ribs, wall, deep) - 1e-9)
                lab[m][cut] = -1
                done += width[m]
                m += step
    if ribs.any():
        notes.append(tr("Behind {share} % of {opening} something solid stands, such as a rib or a post: it stays, and the air goes around it.",
                        share=f"{100 * ribs.sum() / faces.sum():.0f}", opening=o.name))
    open_ = faces.copy()
    if plane > 0:
        open_ &= lab[plane - 1] < 0
    if plane < lab.shape[0]:
        open_ &= lab[plane] < 0
    if not open_.any():
        notes.append(tr("{opening} is closed off by a body right behind it.", opening=o.name))
    across = [int(open_.any(axis=1 - n).sum()) for n in (0, 1)]
    if open_.any() and min(across) < 4:
        notes.append(f"{o.name} is only {min(across)} cells wide: the air through it is a rough guess. Use more cells.")  # no-tr (grid_words)
    faces_area = np.outer(np.diff(grid.edges[others[0]]), np.diff(grid.edges[others[1]]))
    shut = 1.0 - faces_area[open_].sum() / faces_area[faces].sum()
    if 0.02 < shut < 1.0:
        notes.append(tr("{share} % of {opening} is covered by a body right behind it.", share=f"{100 * shut:.0f}", opening=o.name))
    return Opening(o, axis, plane, open_, outside, area * (1 - shut), fan)
