# SPDX-License-Identifier: LGPL-2.1-or-later
"""The air and heat solver (Electronics Cooling) against published numbers.

    AppRun python .../Fission180Tests/headless/air_benchmarks.py [--fine] [--only name,name] [--markdown]

Needs NumPy and SciPy, not FreeCAD (it also runs in `freecadcmd -c "from Fission180Tests.headless import
air_benchmarks; air_benchmarks.main([])"`). Without --fine: grids that together take a minute or two.
Every row says where the published number comes from and how it was read:
  original   read in the paper itself
  copied     read in another paper or table that quotes it
  formula    a formula of a textbook, worked out here
Exit status 0: every number lies within the tolerance written next to it. A tolerance is what the solver
reaches on that grid with some room, not a claim of the paper. docs/fission180/parity/electronics-cooling.md
holds the table of the fine run.
"""

import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from fission180 import air_grid_core as ag  # noqa: E402
from fission180 import air_heat_core as ah  # noqa: E402

ALL = []  # (name, function)


def bench(f):
    ALL.append((f.__name__, f))
    return f


class Rows(list):
    def add(self, what, ours, published, tolerance, source, read, settled="settled"):
        self.append(dict(what=what, ours=float(ours), published=float(published), tolerance=tolerance,
                         source=source, read=read, settled=settled))


def stretched(n, length, ratio):
    """n cells over `length`, each `ratio` times the one before it from both ends to the middle."""
    h = ratio ** np.minimum(np.arange(n), np.arange(n)[::-1]).astype(float)
    x = np.concatenate([[0.0], np.cumsum(h)])
    return x * length / x[-1]


def options(edges, **more):
    more.setdefault("check", False)
    more.setdefault("tolerance", 1e-5)
    more.setdefault("rounds", 1500)
    more.setdefault("turbulence", "laminar")
    return ag.Options(edges=edges, **more)


GHIA_Y = [0.9766, 0.9688, 0.9609, 0.9531, 0.8516, 0.7344, 0.6172, 0.5, 0.4531, 0.2813, 0.1719, 0.1016, 0.0703, 0.0625, 0.0547]
GHIA_U = {
    100: [0.84123, 0.78871, 0.73722, 0.68717, 0.23151, 0.00332, -0.13641, -0.20581, -0.21090, -0.15662, -0.10150,
          -0.06434, -0.04775, -0.04192, -0.03717],
    400: [0.75837, 0.68439, 0.61756, 0.55892, 0.29093, 0.16256, 0.02135, -0.11477, -0.17119, -0.32726, -0.24299,
          -0.14612, -0.10338, -0.09266, -0.08186],
    1000: [0.65928, 0.57492, 0.51117, 0.46604, 0.33304, 0.18719, 0.05702, -0.06080, -0.10648, -0.27805, -0.38289,
           -0.29730, -0.22220, -0.20196, -0.18109],
}


@bench
def cavity_lid(rows, fine):
    """Air stirred by a sliding lid in a closed square: speed along the upright middle line."""
    n = 97 if fine else 49
    e = stretched(n, 1000.0, 1.03 if fine else 1.06)
    for re in (100, 400, 1000):
        case = ag.Case((0, 0, 0), (1000, 1000, 100), gravity=(0, 0, 0), air=ag.Air(1.0, 1.0 / re, 1.0, 1.0, 1.0))
        case.sides = {"y+": ag.Side(velocity=(1, 0, 0)), "z-": ag.Side("slip"), "z+": ag.Side("slip")}
        r = ah.solve(case, options((e, e, [0, 100]), tolerance=1e-4))
        y = np.array(GHIA_Y)
        u = r.velocity[:, :, 0, 0]
        c = r.grid.centers()[1] / 1000
        middle = u[n // 2]
        from scipy.interpolate import CubicSpline

        ours = CubicSpline(np.concatenate([[0], c, [1]]), np.concatenate([[0], middle, [1]]))(y)
        worst = float(np.abs(ours - np.array(GHIA_U[re])).max())
        rows.add(f"Sliding lid, Re {re}: largest speed difference on the middle line (part of the lid's speed)",
                 worst, 0.0, 0.012 if fine else 0.025, "Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I", "copied",
                 r.steady)


def warm_cavity(ra, e, z, fine):
    pr = 0.71
    nu = 1.5e-5
    air = ag.Air(1.2, 1.2 * nu, 1.2 * 1005 * nu / pr, 1005.0, None)
    air.expansion = ra * nu * (nu / pr) / (9.81 * 10.0 * (e[-1] * 1e-3) ** 3)
    case = ag.Case((0, 0, 0), (e[-1], e[-1], z[-1]), gravity=(0, -9.81, 0), ambient=20.0, air=air)
    case.sides = {"x-": ag.Side(held=25.0), "x+": ag.Side(held=15.0)}
    if len(z) == 2:
        case.sides.update({"z-": ag.Side("slip"), "z+": ag.Side("slip")})
    r = ah.solve(case, options((e, e, z)))
    still = air.conductivity * 10.0 * z[-1] * 1e-3
    return r, abs(r.sides["x+"]["heat"]) / still


@bench
def cavity_warm(rows, fine):
    """Air in a closed square, one side warm and one cold: heat through it over heat through still air."""
    n = 96 if fine else 40
    for ra, nu in ((1e3, 1.118), (1e4, 2.243), (1e5, 4.519), (1e6, 8.800)):
        e = stretched(n, 100.0, 1.04 if fine else 1.1)
        r, ours = warm_cavity(ra, e, np.array([0.0, 100.0]), fine)
        rows.add(f"Warm and cold side, square, Ra {ra:.0e}: Nusselt number", ours, nu, 0.01 if fine else 0.025,
                 "de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249", "copied", r.steady)


@bench
def cube_warm(rows, fine):
    """The same in a cube."""
    n = 64 if fine else 28
    for ra, nu in ((1e5, 4.3370), (1e6, 8.6407)):
        e = stretched(n, 100.0, 1.06 if fine else 1.14)
        r, ours = warm_cavity(ra, e, e, fine)
        rows.add(f"Warm and cold side, cube, Ra {ra:.0e}: Nusselt number", ours, nu, 0.015 if fine else 0.035,
                 "Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2)",
                 "copied", r.steady)


def channel(re, n, square, turbulence, ratio=1.0, flux=False, long=60.0, nx=60):
    """(f, Nusselt number, settled) far down a channel of 10 mm."""
    high = 10.0
    air = ag.air_at(25.0)
    nu = air.viscosity / air.density
    wet = (high if square else 2 * high) * 1e-3
    speed = re * nu / wet
    y = stretched(n, high, ratio)
    lx = long * wet * 1e3
    x = np.concatenate([[0.0], np.cumsum(1.04 ** np.arange(nx))])
    x *= lx / x[-1]
    z = y if square else np.array([0.0, high])
    case = ag.Case((0, 0, 0), (lx, high, high), gravity=(0, 0, 0), air=air)
    wall = ag.Side(flux=10.0) if flux else ag.Side(held=26.0)
    case.sides = {"x+": ag.Side("open"), "y-": wall, "y+": wall}
    case.sides.update({"z-": wall, "z+": wall} if square else {"z-": ag.Side("slip"), "z+": ag.Side("slip")})
    case.fans = [ag.Fan("in", (0, 0, 0), (0, high, high), flow=speed * high * high * 1e-6)]
    r = ah.solve(case, options((x, y, z), turbulence=turbulence))
    c = 0.5 * (x[1:] + x[:-1]) * 1e-3
    a = np.diff(y)[:, None] * np.diff(z)[None, :]
    a = a / a.sum()
    u = r.velocity[..., 0]
    p = (r.pressure * a).sum((1, 2))
    bulk = (r.temperature * u * a).sum((1, 2)) / (u * a).sum((1, 2))
    i, j = int(nx * 0.8), nx - 5
    f = -(p[j] - p[i]) / (c[j] - c[i]) * wet / (0.5 * air.density * speed**2)
    if flux:
        t = r.temperature[j]
        h1 = 10.0 / (t[0] - bulk[j] + 10.0 * 0.5 * (y[1] - y[0]) * 1e-3 / air.conductivity)
        hs = h1  # plane channel: both walls alike
        nusselt = float(hs.mean()) * wet / air.conductivity
    else:
        carried = air.density * speed * air.heat * wet / 4
        nusselt = carried * math.log((26 - bulk[i]) / (26 - bulk[j])) / (c[j] - c[i]) * wet / air.conductivity
    return f, nusselt, r.steady


@bench
def channel_slow(rows, fine):
    """Slow air far down a channel: friction and heat."""
    book = "Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1"
    n = 40 if fine else 16
    f, nu, ok = channel(500, n, False, "auto")
    rows.add("Two plates, Re 500: friction times Re", f * 500, 96.0, 0.01 if fine else 0.015, book, "formula", ok)
    rows.add("Two plates, walls at one temperature: Nusselt number", nu, 7.541, 0.01 if fine else 0.015, book, "formula", ok)
    f, nu, ok = channel(500, n, False, "auto", flux=True)
    rows.add("Two plates, even heating: Nusselt number", nu, 8.235, 0.01 if fine else 0.02, book, "formula", ok)
    f, nu, ok = channel(500, n, True, "auto")
    rows.add("Square duct, Re 500: friction times Re", f * 500, 56.91, 0.01 if fine else 0.015, book, "formula", ok)
    rows.add("Square duct, walls at one temperature: Nusselt number", nu, 2.976, 0.015 if fine else 0.02, book, "formula", ok)


@bench
def channel_fast(rows, fine):
    """Turbulent air far down a channel, with the LVEL model and few cells."""
    for re, n in ((1e4, 12), (3e4, 12), (1e5, 16)) if not fine else ((1e4, 20), (3e4, 20), (1e5, 24)):
        f, nu, ok = channel(re, n, False, "auto")
        rows.add(f"Two plates, Re {re:.0f}: friction factor", f, 4 * 0.073 * re**-0.25, 0.28,
                 "Dean, J. Fluids Eng. 100 (1978) 215", "formula", ok)
        g = (0.790 * math.log(re) - 1.64) ** -2
        pr = 0.71
        gn = g / 8 * (re - 1000) * pr / (1 + 12.7 * math.sqrt(g / 8) * (pr ** (2 / 3) - 1))
        rows.add(f"Two plates, Re {re:.0f}: Nusselt number", nu, gn, 0.2,
                 "Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction", "formula", ok)
    f, nu, ok = channel(1e4, 12 if not fine else 20, True, "auto")
    g = (0.790 * math.log(1e4) - 1.64) ** -2
    rows.add("Square duct, Re 10000: friction factor", f, g, 0.2, "Petukhov (1970) on the hydraulic diameter", "formula", ok)
    gn = g / 8 * 9000 * 0.71 / (1 + 12.7 * math.sqrt(g / 8) * (0.71 ** (2 / 3) - 1))
    rows.add("Square duct, Re 10000: Nusselt number", nu, gn, 0.25, "Gnielinski (1976)", "formula", ok)


@bench
def wall_only(rows, fine):
    """Heat through a layered wall with air films on both sides, no airflow: exact by formula."""
    case = ag.Case((0, 0, 0), (50, 40, 30), ambient=20.0)
    case.sides = {"x-": ag.Side(held=80.0), "x+": ag.Side(film=12.0)}
    case.solids = [ag.Solid("Steel", boxes=[((0, 0, 0), (10, 40, 30))], conductivity=16.0),
                   ag.Solid("Foam", boxes=[((10, 0, 0), (30, 40, 30))], conductivity=0.035),
                   ag.Solid("Board", boxes=[((30, 0, 0), (50, 40, 30))], conductivity=(0.3, 20.0, 20.0))]
    r = ah.solve(case, ag.Options(cells=4000, flow=False, check=False))
    area = 0.04 * 0.03
    heat = 60.0 / ((0.01 / 16 + 0.02 / 0.035 + 0.02 / 0.3 + 1 / 12.0) / area)
    rows.add("Layered wall with an air film: W through it", r.sides["x+"]["heat"], heat, 1e-3, "resistances in a row", "formula", r.steady)


def squares_see(side, gap):
    """The part of what one square sends out that reaches an equal one opposite (view factor)."""
    x = side / gap
    a = math.sqrt(1 + x * x)
    return 2 / (math.pi * x * x) * (math.log((1 + x * x) / math.sqrt(1 + 2 * x * x)) + 2 * x * a * math.atan(x / a) - 2 * x * math.atan(x))


@bench
def radiation(rows, fine):
    """Radiation alone: the air conducts next to nothing and stands still."""
    book = "Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: "
    sigma, room = 5.670374e-8, 293.15
    still = ag.Air(density=1.0, viscosity=1e-5, heat=1000.0, conductivity=1e-9, expansion=0.003)
    o = dict(flow=False, check=False, turbulence="laminar", tolerance=1e-6)

    def space(*size):
        case = ag.Case((-100, -100, -100), [100 + s for s in size], ambient=20.0, air=still)
        case.sides = {k: ag.Side("open") for k in ag.SIDES}
        return case

    case = space(40, 40, 40)
    case.solids = [ag.Solid("Cube", boxes=[((0, 0, 0), (40, 40, 40))], conductivity=1e4, power=5.0, emissivity=0.6)]
    r = ah.solve(case, ag.Options(cells=40000 if fine else 8000, **o))
    warm = (5.0 / (0.6 * sigma * 6 * 0.04**2) + room**4) ** 0.25 - room
    rows.add("Cube in a room, radiation alone: degrees above it", r.solid_result("Cube").mean - 20, warm, 0.01,
             book + "e s A (T^4 - T0^4)", "formula", r.steady)

    side, gap, thick = 0.1, 0.05, 0.001
    case = space(100, 100, 52)
    case.solids = [ag.Solid("Warm", boxes=[((0, 0, 0), (100, 100, 1))], conductivity=1e5, power=10.0, emissivity=1.0),
                   ag.Solid("Other", boxes=[((0, 0, 51), (100, 100, 52))], conductivity=1e5, emissivity=1.0)]
    r = ah.solve(case, ag.Options(cells=60000 if fine else 15000, **o))
    seen = side * side * squares_see(side, gap)
    whole = 2 * side * side + 4 * side * thick
    # whole * T1^4 - seen * T2^4 = 10 W / sigma, whole * T2^4 = seen * T1^4 (all fourth powers minus the room's)
    first = 10.0 / sigma / (whole - seen * seen / whole)
    for name, fourth in (("the heated one", first), ("the other", first * seen / whole)):
        got = r.solid_result("Warm" if name == "the heated one" else "Other").mean - 20
        rows.add(f"Two black squares face to face, {name}: degrees above the room", got, (fourth + room**4) ** 0.25 - room, 0.02,
                 book + "view factor of two equal squares", "formula", r.steady)

    # light that is mirrored on: a warm cube in a closed shell that is kept at the room's temperature
    for e1, e2 in ((0.9, 0.09), (0.2, 0.2)):
        shell = [((0, 0, 0), (100, 100, 2)), ((0, 0, 98), (100, 100, 100)), ((0, 0, 0), (2, 100, 100)),
                 ((98, 0, 0), (100, 100, 100)), ((0, 0, 0), (100, 2, 100)), ((0, 98, 0), (100, 100, 100))]
        case = ag.Case((-10, -10, -10), (110, 110, 110), ambient=20.0, air=still)
        case.sides = {k: ag.Side("open") for k in ag.SIDES}
        case.solids = [ag.Solid("Shell", boxes=shell, emissivity=e2, held=20.0),
                       ag.Solid("Cube", boxes=[((30, 30, 30), (70, 70, 70))], conductivity=1e4, power=2.0, emissivity=e1)]
        r = ah.solve(case, ag.Options(cells=30000 if fine else 8000, **o))
        a1, a2 = 6 * 0.04**2, 6 * 0.096**2
        warm = (2.0 / (sigma * a1) * (1 / e1 + a1 / a2 * (1 / e2 - 1)) + room**4) ** 0.25 - room
        rows.add(f"Cube of emissivity {e1} in a closed shell of {e2}: degrees above it", r.solid_result("Cube").mean - 20, warm, 0.02,
                 book + "enclosure of two grey surfaces", "formula", r.steady)

    # a deep groove between two fins sends out more than a flat plate of the same metal. The formula takes the light as
    # even over the groove's inside, which is a few per cent too much
    x, z = np.linspace(0, 100, 11), np.concatenate([np.linspace(0, 30, 13), [35, 40, 50, 60]])
    y = np.array([0, 1, 2.5, 4.25, 6, 7.75, 9.5, 11, 12.0])
    for e in (0.2, 1.0):
        case = ag.Case((0, 0, 0), (100, 12, 60), ambient=20.0, air=still)
        case.sides = {k: ag.Side("open" if k == "z+" else "slip") for k in ag.SIDES}
        case.solids = [ag.Solid("Fins", boxes=[((0, 0, 0), (100, 12, 5)), ((0, 0, 0), (100, 1, 30)), ((0, 11, 0), (100, 12, 30))],
                                emissivity=e, held=60.0)]
        r = ah.solve(case, ag.Options(edges=(x, y, z), **o))
        mouth, tips, inside = 0.1 * 0.010, 0.1 * 0.002, 0.1 * (0.010 + 0.05)
        got = (r.balance.by_radiation / (sigma * (333.15**4 - room**4)) - tips * e) / mouth
        rows.add(f"Groove 10 mm wide and 25 mm deep in metal of emissivity {e}: emissivity of its mouth", got,
                 1 / (1 + mouth / inside * (1 / e - 1)), 0.08, book + "enclosure of two grey surfaces", "formula", r.steady)


@bench
def plate_upright(rows, fine):
    """One warm upright plate in open air."""
    high = 100.0
    for rise in (40.0,) if not fine else (10.0, 40.0, 80.0):
        case = ag.Case((0, 0, 0), (150, 10, 260), ambient=20.0)
        case.sides = {"x-": ag.Side("slip"), "x+": ag.Side("open"), "y-": ag.Side("slip"), "y+": ag.Side("slip"),
                      "z-": ag.Side("open"), "z+": ag.Side("open")}
        case.solids = [ag.Solid("Plate", boxes=[((0, 0, 60), (2, 10, 60 + high))], held=20.0 + rise)]
        case.refine = [ag.Refine((2, 0, 55), (12, 10, 60 + high), 0.5 if fine else 1.0)]
        nz = 20 if fine else 10
        x = np.concatenate([[0, 2], 2 + np.cumsum((0.35 if fine else 0.8) * 1.12 ** np.arange(80))])
        x = np.append(x[x < 145], 150.0)
        low = 60 - np.cumsum(0.8 * 1.25 ** np.arange(12))[::-1]
        z = np.concatenate([[0], low[low > 3], 60 + np.linspace(0, high, 5 * nz + 1), 60 + high + np.cumsum(1.0 * 1.2 ** np.arange(16))])
        z = np.append(z[z < 252], 260.0)
        r = ah.solve(case, options((x, [0, 10], z), tolerance=1e-4))
        air = ag.air_at(20 + rise / 2)
        nu = air.viscosity / air.density
        alpha = air.conductivity / air.density / air.heat
        ra = 9.80665 / (20 + rise / 2 + 273.15) * rise * (high * 1e-3) ** 3 / nu / alpha
        pr = nu / alpha
        book = 0.68 + 0.670 * ra**0.25 / (1 + (0.492 / pr) ** (9 / 16)) ** (4 / 9)
        # only the side of the plate, not its ends
        s = r.solid_result("Plate")
        ends = _ends_heat(r, 0)
        ours = (s.to_air - ends) / (high * 1e-3 * 0.01 * rise) * high * 1e-3 / air.conductivity
        rows.add(f"Upright plate 100 mm, {rise:.0f} K warmer, Ra {ra:.1e}: Nusselt number", ours, book, 0.1,
                 "Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323", "formula", r.steady)


def _ends_heat(r, solid):
    """W that leaves a body through its faces across z."""
    k = ag.air_at(0.5 * (r.solids[solid].highest + 20.0)).conductivity
    m = r.solid == solid
    w = r.grid.widths()
    t = r.temperature
    total = 0.0
    for s in (1, -1):
        out = np.zeros_like(m)
        there = np.roll(m, s, axis=2)
        out = there & ~m
        i, j, kk = np.nonzero(out)
        area = w[0][i] * w[1][j] * 1e-6
        total += float((k * area * (r.solids[solid].highest - t[i, j, kk]) / (0.5 * w[2][kk] * 1e-3)).sum())
    return total


@bench
def gap_narrow(rows, fine):
    """Slow air rising by itself through a long narrow gap between two warm plates: exact by formula. With few
    cells too much air goes through, by 2 / cells^2 (air_grid_core.gap_error)."""
    air = ag.air_at(40.0)
    nu = air.viscosity / air.density
    for n in (4, 6, 8, 12) if not fine else (4, 6, 8, 12, 24):
        case = ag.Case((0, 0, 0), (1, 10, 100), ambient=20.0, air=air)
        case.sides = {"x-": ag.Side(held=60.0), "x+": ag.Side(held=60.0), "y-": ag.Side("slip"), "y+": ag.Side("slip"),
                      "z-": ag.Side("open"), "z+": ag.Side("open")}
        r = ah.solve(case, options((np.linspace(0, 1, n + 1), [0, 10], np.linspace(0, 100, 41))))
        speed = 9.80665 / 313.15 * 40.0 * 1e-6 / 12 / nu
        rows.add(f"Gap of 1 mm between warm plates, {n} cells across: speed of the air (mm/s)",
                 float(r.velocity[:, 0, 20, 2].mean()) * 1e3, speed * 1e3, ag.gap_error(n) + 0.005,
                 "flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24)", "formula", r.steady)


@bench
def plates_channel(rows, fine):
    """Warm upright plates side by side with open ends: air rises between them by itself."""
    high = 100.0
    for gap in (4.0, 8.0, 16.0) if not fine else (3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0):
        half = gap / 2
        n = 16 if fine else 8
        thin = 0.1  # half the plate: so thin that its ends hardly give heat
        x = np.concatenate([[0.0], thin + stretched(2 * n, gap, 1.12)[: n + 1]])
        # the formula knows one set of air properties, at the mean of plate and room; so does this case
        air = ag.air_at(40.0)
        # the space ends right above the plates: a column of warm air above them would draw like a chimney
        case = ag.Case((0, 0, 0), (thin + half, 10, 151), ambient=20.0, air=air)
        case.sides = {"x-": ag.Side("slip"), "x+": ag.Side("slip"), "y-": ag.Side("slip"), "y+": ag.Side("slip"),
                      "z-": ag.Side("open"), "z+": ag.Side("open")}
        case.solids = [ag.Solid("Plate", boxes=[((0, 0, 50), (thin, 10, 150))], held=60.0)]
        low = 50 - np.cumsum(0.8 * 1.3 ** np.arange(12))[::-1]
        z = np.concatenate([[0], low[low > 3], 50 + np.linspace(0, high, 41 if not fine else 81), [151.0]])
        r = ah.solve(case, options((x, [0, 10], z), tolerance=1e-4))
        nu = air.viscosity / air.density
        alpha = air.conductivity / air.density / air.heat
        s = gap * 1e-3
        ra = 9.80665 / 313.15 * 40.0 * s**3 / nu / alpha * s / (high * 1e-3)
        book = (576 / ra**2 + 2.873 / math.sqrt(ra)) ** -0.5
        ours = r.solid_result("Plate").to_air / (0.1 * 0.01 * 40.0) * s / air.conductivity
        rows.add(f"Upright plates {gap:.0f} mm apart, Ra' {ra:.1f}: Nusselt number", ours, book, 0.15,
                 "Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116", "formula", r.steady)


def grown(start, first, ratio, end):
    """Planes from `start` to `end`, the first cell `first` wide, each `ratio` times the one before."""
    way = 1 if end > start else -1
    x, h = [start], first
    while abs(end - x[-1]) > 1.5 * h:
        x.append(x[-1] + way * h)
        h *= ratio
    return np.sort(np.append(x, end))


@bench
def plate_blown(rows, fine):
    """Air along a thin flat plate."""
    air = ag.air_at(25.0)
    for re in (3000, 30000):
        speed = re * air.viscosity / air.density / 0.05
        layer = 250.0 / math.sqrt(re)
        n = 14 if not fine else 28
        y = grown(0.0, layer / n, 1.12, max(12 * layer, 60.0))
        x = np.concatenate([grown(40.0, 0.5, 1.25, 0.0), 40 + np.cumsum(0.5 * 1.07 ** np.arange(40))])
        x = np.concatenate([x[x < 89.5], [90.0, 100.0]])
        case = ag.Case((0, 0, 0), (100, y[-1], 10), ambient=25.0, gravity=(0, 0, 0), air=air)
        case.sides = {"x+": ag.Side("open"), "y+": ag.Side("open"), "y-": ag.Side("slip"), "z-": ag.Side("slip"), "z+": ag.Side("slip")}
        case.solids = [ag.Solid("Plate", boxes=[((40, 0, 0), (90, y[1], 10))], held=35.0)]
        case.fans = [ag.Fan("Fan", (0, 0, 0), (0, y[-1], 10), flow=speed * y[-1] * 10e-6)]
        r = ah.solve(case, options((x, y, [0, 10]), tolerance=1e-4))
        ours = r.solid_result("Plate").to_air / (10 * 0.05 * 0.01) * 0.05 / air.conductivity
        pr = air.viscosity * air.heat / air.conductivity
        rows.add(f"Air along a plate, Re {re}: Nusselt number", ours, 0.664 * math.sqrt(re) * pr ** (1 / 3), 0.03,
                 "Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3", "formula", r.steady)


@bench
def step_back(rows, fine):
    """Air over a step down, twice the height behind it: where the eddies begin and end (in channel heights)."""
    high, n = 100.0, 40 if fine else 20
    y = np.linspace(0, high, n + 1)
    x = np.concatenate([np.linspace(0, 1500, 5 * n + 1), grown(1500, 30.0, 1.2, 3000)[1:]])
    case = ag.Case((0, 0, 0), (x[-1], high, 10), gravity=(0, 0, 0), air=ag.Air(1.0, 0.1 / 800, 1.0, 1.0, 1.0))
    case.sides = {"x+": ag.Side("open"), "z-": ag.Side("slip"), "z+": ag.Side("slip")}
    # As published, there is no channel in front of the step: the air comes in over it with its finished profile,
    # 24 y (1/2 - y), mean speed 1. One fan for every row of cells.
    s = (y[n // 2:] - high / 2) / high
    flow = np.diff(6 * s**2 - 8 * s**3)
    case.fans = [ag.Fan(f"Row {i}", (0, y[n // 2 + i], 0), (0, y[n // 2 + i + 1], 10), flow=float(q) * 1e-3)
                 for i, q in enumerate(flow)]
    r = ah.solve(case, options((x, y, [0, 10]), tolerance=1e-6, rounds=4000))
    middle = 0.5 * (x[1:] + x[:-1])

    def turns(u):
        k = [i for i in range(len(u) - 1) if middle[i] > 5 and u[i] * u[i + 1] < 0]
        return [(middle[i] + (middle[i + 1] - middle[i]) * u[i] / (u[i] - u[i + 1])) / high for i in k] + [math.nan] * 3

    low, top = turns(r.velocity[:, 0, 0, 0]), turns(r.velocity[:, -1, 0, 0])
    source = "Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3)"
    for what, ours, theirs in (("eddy behind the step ends", max(low[:3], key=lambda v: -1 if math.isnan(v) else v), 6.10),
                               ("eddy at the top begins", top[0], 4.85), ("eddy at the top ends", top[1], 10.48)):
        rows.add(f"Step, Re 800: {what}", ours, theirs, 0.05 if fine else 0.15, source, "copied", r.steady)


@bench
def block_in_channel(rows, fine):
    """A heated aluminium bar across the floor of a channel with a fan's air over it, as measured."""
    long, bar, high, wide = 28.6, 25.4, 1.57 * 28.6, 305.0
    air = ag.air_at(25.0)
    n = 24 if fine else 12
    before, after = 1700.0, 500.0
    x = np.concatenate([grown(before, long / n / 2, 1.2, 0.0), before + stretched(n, long, 1.15)[1:],
                        grown(before + long, long / n / 2, 1.15, before + long + after)[1:]])
    y = np.concatenate([stretched(n, bar, 1.1), bar + stretched(n, high - bar, 1.1)[1:]])
    for re in (800, 3000, 10000) if not fine else (800, 1500, 3000, 6000, 13000):
        speed = re * air.viscosity / air.density / (2 * wide * high / (wide + high) * 1e-3)
        case = ag.Case((0, 0, 0), (x[-1], high, 10), ambient=25.0, gravity=(0, -9.80665, 0))
        case.sides = {"x+": ag.Side("open"), "z-": ag.Side("slip"), "z+": ag.Side("slip")}
        case.solids = [ag.Solid("Bar", boxes=[((before, 0, 0), (before + long, bar, 10))], conductivity=165.0,
                                power=0.93 * 54.6 * 10 / wide, emissivity=0.0)]
        case.fans = [ag.Fan("Fan", (0, 0, 0), (0, high, 10), flow=speed * high * 10e-6)]
        r = ah.solve(case, options((x, y, [0, 10]), turbulence="auto", tolerance=1e-4))
        s = r.solid_result("Bar")
        h = s.to_air / ((2 * bar + long) * 10e-6 * (s.mean - 25.0))
        rows.add(f"Heated bar in a channel, Re {re}: Nusselt number", h * high * 1e-3 / air.conductivity, 0.4472 * re**0.5618, 0.25,
                 "measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %)", "original", r.steady)


@bench
def heat_sink_blown(rows, fine):
    """Cast aluminium heat sinks with plate fins in a small wind tunnel (RF-4 and RF-7 of the paper), on the grid
    that make_grid() chooses by itself."""
    air = ag.Air(1.204, 1.8e-5, 0.0255, 1005.0, 1 / 294.65)
    paper = "arXiv 2612.24937, table 4: a finer calculation (k-omega SST)"
    for fins, warm, drop in ((4, 1.48, 9.3), (7, 1.04, 11.2)):
        thick = 19200.0 / (fins * 38 * 36)
        pitch = (40 - 4 - thick) / (fins - 1)
        first = 5 + 2.0  # the 40 mm footprint is in the middle of the 50 mm plate, with a 2 mm margin
        plate = ((85, 0, 0), (135, 50, 3))
        boxes = [plate] + [((92, first + i * pitch, 3), (128, first + i * pitch + thick, 41)) for i in range(fins)]
        case = ag.Case((0, 0, 0), (300, 50, 43), ambient=21.5, gravity=(0, 0, 0), air=air)
        case.sides = {"x+": ag.Side("open")}
        case.solids = [ag.Solid("Floor", boxes=[((0, 0, 0), (300, 50, 3))], conductivity=1e-4),
                       ag.Solid("Sink", boxes=boxes, conductivity=130.0, emissivity=0.0)]
        # 25 W into the underside of the plate: a thin layer of the same metal makes them
        case.solids.append(ag.Solid("Heater", boxes=[((85, 0, 0), (135, 50, 0.5))], conductivity=130.0, power=25.0))
        case.fans = [ag.Fan("Fan", (0, 0, 3), (0, 50, 43), flow=3.7 * 0.05 * 0.04)]
        r = ah.solve(case, ag.Options(cells=250000 if fine else 40000, check=False, radiation=False, rounds=800))
        base = r.solid_result("Heater").mean
        rows.add(f"Heat sink with {fins} fins, air at 3.7 m/s: K/W", (base - 21.5) / 25.0, warm, 0.25, paper, "original", r.steady)
        rows.add(f"Heat sink with {fins} fins: pressure drop in Pa", r.fan("Fan").pressure, drop, 0.4, paper, "original", r.steady)
        if fins == 7:
            rows.add("The same with 7 fins: K/W against the measurement", (base - 21.5) / 25.0, 1.04 * 1.08, 0.25,
                     "measured: 8 % above the finer calculation, arXiv 2612.24937 (with 2 mm of plate and paste more; +-5 to 7 %)", "original", r.steady)


@bench
def heat_sink_upright(rows, fine):
    """An aluminium heat sink with 13 upright fins on a heater plate and a block of aerated concrete, cooled by the
    air that rises by itself. The paper's calculation has 2.8 million cells, and its concrete block was chosen so that
    the temperatures match those measured by Yazicioglu; so this is a comparison with a calibrated calculation."""
    source = "Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures {}, read off the chart"
    cases = [(25, 25.0, 40.6, 18.35, "8")]
    if fine:
        cases += [(25, 125.0, 91.0, 97.5, "18"), (5, 25.0, 54.5, 15.55, "8"), (5, 125.0, 152.0, 81.5, "18")]
    pitch = (180.0 - 3) / 12
    for high, watt, warm, by_air, figure in cases:
        # x along the wall, y away from it, z up; the back of the heater plate is y = 0
        case = ag.Case((-330, -300, -350), (510, 400, 700), ambient=20.0)
        case.sides = {k: ag.Side("open") for k in ag.SIDES}
        fins = [((i * pitch, 10, 0), (i * pitch + 3, 10 + high, 250)) for i in range(13)]
        case.solids = [
            ag.Solid("Concrete", boxes=[((-80, -100, -100), (260, 0, 350))], conductivity=0.15, emissivity=0.9),
            ag.Solid("Heater", boxes=[((0, 0, 0), (180, 5, 250))], conductivity=130.0, power=watt, emissivity=0.2),
            ag.Solid("Sink", boxes=[((0, 5, 0), (180, 10, 250))] + fins, conductivity=130.0, emissivity=0.2),
        ]
        r = ah.solve(case, ag.Options(cells=400000 if fine else 40000, check=False))
        s = r.solid_result("Sink")
        name = f"Upright heat sink, fins {high} mm, {watt:.0f} W"
        rows.add(f"{name}: degrees above the room", s.mean - 20.0, warm - 20.0, 0.1 if fine else 0.15, source.format(figure), "original", r.steady)
        rows.add(f"{name}: W given to the air", s.to_air + r.solid_result("Heater").to_air, by_air, 0.1 if fine else 0.15, source.format(figure), "original", r.steady)


CABINET = None  # cells, to try another grid


@bench
def closed_cabinet(rows, fine):
    """A closed cabinet of 1 mm sheet aluminium with eight warm boards in a room, as measured. The black coating is on
    the outer surface only, as the paper says, so the sheet is two layers here: the inner one stays bare. Assumed, as
    the paper does not say it: the boards radiate with 0.9 and stand 180 mm high."""
    source = "measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K)"
    got, states = {}, []

    def shell(first, last):
        """The sheet from `first` to `last` mm behind the outer face."""
        x, y, z = 304 - first, 300 - first, 400 - first
        a, b = first, last
        c = last - first
        return [((a, a, a), (x, y, b)), ((a, a, z - c), (x, y, z)), ((a, a, a), (b, y, z)), ((x - c, a, a), (x, y, z)),
                ((a, a, a), (x, b, z)), ((a, y - c, a), (x, y, z))]

    for name, outside, rise in (("bare", 0.09, 81.0), ("black", 0.88, 59.0)):
        lo, hi = ag.open_air((0, 0, 0), (304, 300, 400))
        case = ag.Case(lo, hi, ambient=25.0)
        case.sides = {k: ag.Side("open") for k in ag.SIDES}
        case.solids = [ag.Solid("Cabinet", boxes=shell(0, 0.5), conductivity=200.0, emissivity=outside),
                       ag.Solid("Inside of the sheet", boxes=shell(0.5, 1), conductivity=200.0, emissivity=0.09)]
        for i in range(8):
            at = 35.0 + i * 33.0
            case.solids.append(ag.Solid(f"Board {i + 1}", boxes=[((at, 30, 110), (at + 3, 270, 290))], conductivity=(0.3, 20, 20),
                                        power=12.5, emissivity=0.9))
        r = ah.solve(case, ag.Options(cells=CABINET or (300000 if fine else 30000)))
        got[name] = r.solid_result("Board 4").mean - 25.0
        states.append(r.steady)
        rows.add(f"Closed cabinet, 100 W, {name}: warmest middle board above the room (K)",
                 got[name], rise, 0.25, source, "original", r.steady)
    rows.add("Closed cabinet: a bare one is warmer than a black one by (K)", got["bare"] - got["black"], 22.0, 0.3, source, "original",
             max(states, key=ag.STEADY.index))


@bench
def fan_and_grille(rows, fine):
    """The working point of a fan that blows through a box and out of a grille."""
    free = 0.4
    case = ag.Case((0, 0, 0), (120, 40, 40), gravity=(0, 0, 0), ambient=20.0)
    curve = [(0.0, 30.0), (0.004, 0.0)]
    case.fans = [ag.Fan("Fan", (0, 0, 0), (0, 40, 40), curve=curve)]
    case.vents = [ag.Vent("Grille", (120, 0, 0), (120, 40, 40), free=free)]
    case.sides = {k: ag.Side("slip") for k in ("y-", "y+", "z-", "z+")}
    r = ah.solve(case, ag.Options(cells=4000 if not fine else 30000, turbulence="laminar", check=False))
    rho = ag.air_at(20.0).density
    k = 0.5 * rho * ag.grille_loss(free) / 0.0016**2
    # 30 - 7500 q = (k - pressure that turns into speed and back) q^2; the box has no friction
    q = (-7500 + math.sqrt(7500**2 + 4 * k * 30)) / (2 * k)
    rows.add("Fan against a grille: m3/h", r.fan("Fan").flow * 3600, q * 3600, 0.01,
             "hand calculation: fan line = grille loss (Idelchik)", "formula", r.steady)
    rows.add("Fan against a grille: Pa", r.fan("Fan").pressure, k * q * q, 0.01, "the same", "formula", r.steady)
    # slow air, 0.1 m/s, through holes of 2 mm
    air = ag.air_at(20.0)
    case.fans = [ag.Fan("Fan", (0, 0, 0), (0, 40, 40), flow=0.1 * 0.0016)]
    case.vents = [ag.Vent("Grille", (120, 0, 0), (120, 40, 40), free=free, hole=2.0)]
    r = ah.solve(case, ag.Options(cells=4000 if not fine else 30000, turbulence="laminar", check=False))
    number = 40 * (0.1 * 0.002 * air.density / air.viscosity * free**2 / (1 - free)) ** -0.63
    rows.add("Slow air through a grille with 2 mm holes: Pa", r.fan("Fan").pressure, 0.5 * air.density * 0.1**2 * number, 0.01,
             "Ishizuka's fit to his measurements, 40 (Re b^2 / (1 - b))^-0.63", "original", r.steady)


def run(fine=False, only=None, out=print):
    rows = Rows()
    began = time.time()
    for name, f in ALL:
        if only and name not in only:
            continue
        t = time.time()
        before = len(rows)
        f(rows, fine)
        for row in rows[before:]:
            p = row["published"]
            row["off"] = abs(row["ours"] - p) if p == 0 else row["ours"] / p - 1
            row["good"] = row["settled"] != "moving" and abs(row["off"]) <= row["tolerance"]
            row["bench"] = name
            off = f"{row['off']:.4f}" if p == 0 else f"{100 * row['off']:+.1f} %"
            out(f"{'ok  ' if row['good'] else 'MISS'} {row['what']}: {row['ours']:.4g} (published {p:.4g}, {off})"
                + {"settled": "", "swings": " (swings a little)", "moving": " NOT SETTLED"}[row["settled"]])
        out(f"     {name}: {time.time() - t:.1f} s")
    out(f"{sum(r['good'] for r in rows)} of {len(rows)} within their tolerance, {time.time() - began:.0f} s")
    return rows


def markdown(rows):
    lines = ["| What | Ours | Published | Off | Source | Read |", "|---|---|---|---|---|---|"]
    for r in rows:
        off = f"{r['off']:.4f}" if r["published"] == 0 else f"{100 * r['off']:+.1f} %"
        note = {"settled": "", "swings": " (swings a little)", "moving": " (not settled)"}[r["settled"]]
        lines.append(f"| {r['what']} | {r['ours']:.4g}{note} | {r['published']:.4g} | {off} | {r['source']} | {r['read']} |")
    return "\n".join(lines)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    only = argv[argv.index("--only") + 1].split(",") if "--only" in argv else None
    rows = run("--fine" in argv, only)
    if "--markdown" in argv:
        print(markdown(rows))
    return 0 if all(r["good"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
