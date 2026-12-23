# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling, how the heat moves (through the bodies, through the air and with the air),
and solve(), the one entry point of the air and heat solver. The data is described in
air_grid_core.py, the airflow in air_core.py. NumPy and SciPy only."""

import math
import time

try:
    import numpy as np
except ImportError:
    np = None

from . import air_core as ac
from . import air_grid_core as ag

STEFAN = 5.670374e-8  # W/(m2 K4)
NOTHING = 1e30  # m2 K/W: no heat goes through


class Heat:
    """Temperatures (degrees C) of every cell, air and bodies together."""

    def __init__(self, space, air):
        self.space, self.air = space, air
        case, n = space.case, space.size
        self.ambient = float(case.ambient)
        self.capacity = air.density * air.heat  # J/(m3 K)
        self.t = np.full(n, self.ambient)
        lab = space.label.ravel()
        body = lab >= 0
        self.body = body
        self.k = []
        for a in range(3):
            table = np.array([_direction(s.conductivity, a) for s in case.solids] + [0.0])
            k = table[np.where(body, lab, len(case.solids))]
            k[space.air] = air.conductivity
            self.k.append(k)
        self.known = ~(space.air | body)
        for i, s in enumerate(case.solids):
            if s.held is not None:
                self.known |= lab == i
                self.t[lab == i] = float(s.held)
        self.free = ~self.known
        self.source = np.zeros(n)  # W per cell
        for i, s in enumerate(case.solids):
            if s.power:
                m = lab == i
                v = space.volume[m]
                self.source[m] += float(s.power) * v / v.sum()
        self.outer = [np.full(n, NOTHING) for _ in range(3)]  # m2 K/W between the space and the room
        for a in range(3):
            for end in (0, 1):
                side = case.side(ag.SIDES[2 * a + end])
                if side.kind != "wall":
                    continue
                at = list(space.inner)
                at[a] = space.layer(a, end)
                at = tuple(at)
                res = self.outer[a].reshape(space.S)
                wall = space.kind3[at] == ac.SOLID
                if side.held is not None:
                    res[at] = np.where(wall, 0.0, NOTHING)
                    self.t.reshape(space.S)[at] = np.where(wall, float(side.held), self.ambient)
                elif side.film:
                    res[at] = np.where(wall, 1.0 / float(side.film), NOTHING)
                if side.flux:
                    inside = list(at)
                    inside[a] = at[a] + (1 if end == 0 else -1)
                    area = space.area[a].reshape(space.S)[at]
                    self.source.reshape(space.S)[tuple(inside)] += np.where(wall, side.flux * area, 0.0)
        for o in space.openings:  # air of its own temperature
            if o.outside and o.what.temperature is not None:
                f = space.opening_faces(o)
                self.t[f if o.outside < 0 else f + space.s[o.axis]] = float(o.what.temperature)
        self.shine = np.zeros(n)  # W/K to the surroundings, by radiation
        self.matrix = ac.seven_points(n, space.s)
        self.q = [np.zeros(n) for _ in range(3)]
        self.order = 1.0
        self.alpha = 1.0
        self.first, self.last = space.s[0], n - 2 * space.s[0]
        self.mg = None
        self.mg_age = 0
        self.mg_keep = 5
        self._weights()
        self.conductances()

    def _weights(self):
        sp_, s = self.space, self.space.s
        kind = sp_.kind
        self.g = []
        for e in range(3):
            c, f = sp_.full(e, sp_.c1), sp_.full(e, sp_.f1)
            both = sp_.air & (ac.shifted(kind, s[e], ac.SOLID) == ac.AIR)
            self.g.append(ac.face_weights(c, f, s[e], sp_.air, both))

    def conductances(self, turbulence=None):
        """W/K through every upper face, with what the turbulence adds in the air and at the walls."""
        sp_, s = self.space, self.space.s
        self.spread = []
        inside = sp_.air | self.body
        for a in range(3):
            w = sp_.full(a, sp_.w1)
            half = np.where(inside, 0.5 * w / np.maximum(self.k[a], 1e-30), self.outer[a])
            next_ = ac.shifted(sp_.air, s[a], False)
            if turbulence is None:
                r = half + ac.shifted(half, s[a], NOTHING)
            else:
                more = 1.0 + turbulence.nut * self.capacity / ac.PRANDTL_T / self.air.conductivity
                core = np.where(sp_.air, half / more, half)
                wall = np.where(sp_.air, half / np.maximum(turbulence.heat[a], 1e-30), half)
                r = np.where(
                    sp_.air & next_,
                    core + ac.shifted(core, s[a], NOTHING),
                    wall + ac.shifted(wall, s[a], NOTHING),
                )
            c = np.where(r < 0.5 * NOTHING, sp_.area[a] / np.maximum(r, 1e-30), 0.0)
            c[~(inside | ac.shifted(inside, s[a], False))] = 0.0
            self.spread.append(c)

    def assemble(self, flow):
        m, up, down, main = self.matrix
        s, cap = self.space.s, self.capacity
        for a in range(self.first, self.last, ac.CHUNK):
            b = min(a + ac.CHUNK, self.last)
            for e in range(3):
                d = self.spread[e][a:b]
                if flow is None:
                    up[e][a:b] = d
                    down[e][a:b] = d
                else:
                    ac.carry(up[e], down[e], self.q[e], cap * flow[e][a:b], d, self.t, self.g[e], a, b, s[e], self.order)
        main[:] = self.shine
        rhs = self.source + self.shine * self.ambient
        for e in range(3):
            main[: -s[e]] += up[e]
            main[s[e] :] += down[e]
            if flow is not None:
                rhs -= self.q[e]
                rhs[s[e] :] += self.q[e][: -s[e]]
        main[self.known] = 1.0
        rhs[self.known] = 0.0
        self.rhs = rhs

    def residual(self, t):
        """rhs - A t, 0 in the cells whose temperature is given."""
        m, _u, _d, main = self.matrix
        r = m @ t  # neighbours counted positive, the cell itself too
        r += self.rhs
        r -= 2.0 * main * t
        r *= self.free_f
        return r

    def prepare_solver(self):
        sp_, s = self.space, self.space.s
        self.free_f = self.free.astype(float)
        if self.mg is None or self.mg_age >= self.mg_keep:
            _m, up, down, main = self.matrix
            ups, downs = [], []
            for e in range(3):
                both = (self.free & ac.shifted(self.free, s[e], False)).astype(float)
                u, d = np.zeros(sp_.size), np.zeros(sp_.size)
                u[: -s[e]] = up[e]
                d[: -s[e]] = down[e]
                ups.append(u * both)
                downs.append(d * both)
            self.mg = ac.Multigrid(sp_.S, np.where(self.free, main / self.alpha, 0.0), ups, downs, sp_.w1)
            self.mg_age = 0
        self.mg_age += 1

    def round(self, flow, tol=0.05, rounds=3):
        """One round: new matrix for this airflow, then a few steps of the linear solver."""
        self.assemble(flow)
        self.prepare_solver()
        main = self.matrix[3]
        r = self.residual(self.t)
        size = max(float(np.abs(self.source).sum()), float(np.abs(main * (self.t - self.ambient) * self.free_f).sum()) * 1e-3, 1e-30)
        lack = float(np.abs(r).sum()) / size
        if self.alpha < 1.0:
            rest = (1.0 / self.alpha - 1.0) * main * self.free_f
        else:
            rest = None

        def times(x):
            y = self.matrix[0] @ x
            y -= 2.0 * main * x
            if rest is not None:
                y -= rest * x
            y *= -self.free_f
            return y

        x, left, done = bicgstab(times, r, self.mg, tol, rounds)
        self.t += x
        self.rounds = done
        return {"heat": lack, "step": float(np.abs(x).max()), "left": left}


def _direction(k, axis):
    k = k[axis] if np.ndim(k) else k
    if not k > 0:
        raise ag.BadCase("A body needs a heat conductivity above zero.")
    return float(k)


def bicgstab(times, b, mg, tol, rounds):
    """H. A. van der Vorst, SIAM J. Sci. Stat. Comput. 13 (1992) 631, behind one multigrid cycle."""
    x = np.zeros_like(b)
    r = b.copy()
    start = math.sqrt(ac.dot(b, b))
    if start == 0.0:
        return x, 0.0, 0
    keep = r.copy()
    rho = alpha = omega = 1.0
    v = p = None
    left, done = 1.0, 0

    def pre(y):
        return mg.cycle(y.astype(np.float32)).astype(float)

    while done < rounds and left > tol:
        rho_new = ac.dot(keep, r)
        if rho_new == 0.0:
            break
        p = r.copy() if p is None else r + (rho_new / rho) * (alpha / omega) * (p - omega * v)
        y = pre(p)
        v = times(y)
        bottom = ac.dot(keep, v)
        if bottom == 0.0:
            break
        alpha = rho_new / bottom
        x += alpha * y
        r -= alpha * v
        done += 1
        left = math.sqrt(ac.dot(r, r)) / start
        if left <= tol:
            break
        z = pre(r)
        t = times(z)
        tt = ac.dot(t, t)
        if tt == 0.0:
            break
        omega = ac.dot(t, r) / tt
        x += omega * z
        r -= omega * t
        rho = rho_new
        left = math.sqrt(ac.dot(r, r)) / start
        if omega == 0.0:
            break
    return x, left, done


def buoyancy(space, heat, gravity, expansion):
    """What pushes the air through each face (m2/s2), from the temperatures: Boussinesq."""
    out = []
    warm = np.where(space.air, heat.t - heat.ambient, 0.0)
    for d in range(3):
        if not gravity[d]:
            out.append(None)
            continue
        w = 0.5 * space.full(d, space.w1) * warm
        w += ac.shifted(w, space.s[d])
        out.append(-gravity[d] * expansion * w)
    return out


# -- the whole calculation -------------------------------------------------------------------------
class _Run:
    """One grid: the airflow and the heat on it, round after round."""

    def __init__(self, case, grid, options, air, names):
        self.case, self.grid, self.options = case, grid, options
        self.label, self.openings, self.notes = ag.rasterize(case, grid)
        self.space = ac.Space(case, grid, self.label, self.openings)
        self.names = names
        self.air = air
        threads = options.threads or (min(3, _cores()) if grid.cells > 60000 else 1)
        self.flow = ac.Flow(self.space, air, threads=threads) if options.flow else None
        self.heat = Heat(self.space, air)
        self.history = []
        self.warm = any(s.power or s.held is not None for s in case.solids) or any(
            case.side(k).held is not None or case.side(k).flux for k in ag.SIDES
        )
        self.bodies = [np.flatnonzero(self.space.label.ravel() == i) for i in range(len(case.solids))]
        self.moving = self.flow is not None and self.space.air.any()
        self.seen = []  # the numbers that must settle
        self.turbulence = None
        if self.moving and options.turbulence != "laminar":
            prandtl = air.viscosity * air.heat / air.conductivity
            self.turbulence = ac.Turbulence(self.flow, prandtl, options.turbulence == "auto")
            self.flow.turbulence = self.turbulence

    def start_from(self, other):
        """Takes over the state of a run on another grid of the same space."""
        f, t = other.space, self.space
        self.heat.t = np.where(self.heat.free, _carry_over(f, t, other.heat.t, None), self.heat.t)
        if self.moving and other.moving:
            for d in range(3):
                u = _carry_over(f, t, other.flow.u[d], d)
                self.flow.u[d] = np.where(self.flow.unknown[d], u, self.flow.u[d])
            self.flow.p = np.where(t.air, _carry_over(f, t, other.flow.p, None), 0.0)

    def round(self):
        out = {"motion": 0.0, "mass": 0.0, "heat": 0.0}
        case = self.case
        if self.turbulence is not None and len(self.history) % 3 == 0:
            before = self.turbulence.part.max()
            self.turbulence.update()
            if self.warm and max(before, self.turbulence.part.max()) > 0:
                self.heat.conductances(self.turbulence)
        if self.moving:
            self.flow.force = buoyancy(self.space, self.heat, case.gravity, self.air.expansion)
            out.update(self.flow.round())
            self.flow.fluxes()
        if self.warm:
            out.update(self.heat.round(self.flow.flux if self.moving else None))
        out["highest"] = self.highest()
        self.history.append(out)
        self.seen.append(self.watch())
        return out

    def highest(self):
        some = np.concatenate(self.bodies) if self.bodies and sum(map(len, self.bodies)) else np.flatnonzero(self.space.air)
        return float(self.heat.t[some].max())

    def watch(self):
        """What a person will read: every body's highest temperature, every opening's flow."""
        t = [float(self.heat.t[b].max()) if len(b) else 0.0 for b in self.bodies] or [self.highest()]
        q = []
        if self.moving:
            for o, at, size in self.flow.places:
                q.append(ac.dot(self.flow.u[o.axis][at], size))
            q.append(math.sqrt(sum(ac.dot(u, u) for u in self.flow.u)))
        return np.array(t), np.array(q)

    def left_to_go(self, window=12):
        """How far the numbers may still move, as a part of their size: from how much they moved over the last
        rounds and how quickly that becomes less."""
        if len(self.seen) < 2 * window + 1:
            return 1.0
        worst = 0.0
        for which in (0, 1):
            a = np.array([s[which] for s in self.seen[-2 * window - 1 :]])
            if not a.shape[1]:
                continue
            if which == 0:
                scale = np.full(a.shape[1], max(float(np.abs(a[-1] - self.heat.ambient).max()), 1e-6))
            else:
                scale = np.maximum(np.abs(a[-1]), 1e-12)
                scale[:-1] = np.maximum(scale[:-1], 0.05 * scale[:-1].max() if len(scale) > 1 else 0)
            late = np.ptp(a[window:], axis=0)
            early = np.maximum(np.ptp(a[: window + 1], axis=0), 1e-300)
            q = np.minimum(late / early, 0.95)
            worst = max(worst, float((late * (q / (1 - q) if window else 1) / scale).max()), float((late / scale).max()))
        return worst


def _cores():
    import os

    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:
        return os.cpu_count() or 1


def _carry_over(old, new, values, along):
    """Values of one grid on another (straight lines between them); along: the direction whose faces they sit on."""
    v = values.reshape(old.S)
    for a in range(3):
        if along == a:
            x, y = old.f1[a][old.pad[a] - 1 : old.pad[a] + old.n[a]], new.f1[a]
            part = slice(old.pad[a] - 1, old.pad[a] + old.n[a])
        else:
            x, y = old.c1[a][old.pad[a] : old.pad[a] + old.n[a]], new.c1[a]
            part = slice(old.pad[a], old.pad[a] + old.n[a])
        v = np.moveaxis(v, a, 0)[part]
        if len(x) == 1:
            v = np.repeat(v, len(y), axis=0)
        else:
            i = np.clip(np.searchsorted(x, y) - 1, 0, len(x) - 2)
            w = np.clip((y - x[i]) / (x[i + 1] - x[i]), 0, 1).reshape(-1, 1, 1)
            v = v[i] * (1 - w) + v[i + 1] * w
        v = np.moveaxis(v, 0, a)
    return np.ascontiguousarray(v).ravel()


def check_case(case, options):
    if np is None:
        raise ag.BadCase(ac.available())
    for s in case.solids:
        if s.mesh is None and not s.boxes:
            raise ag.BadCase(f"{s.name} has no shape.")
        _ = [_direction(s.conductivity, a) for a in range(3)]
        if not 0 <= s.emissivity <= 1:
            raise ag.BadCase(f"The emissivity of {s.name} must lie between 0 and 1.")
    for f in case.fans:
        if (f.flow is None) == (f.curve is None):
            raise ag.BadCase(f"{f.name} needs either a flow or a curve.")
        if f.curve is not None:
            ag.fan_pressure(f.curve, 0.0)
        elif f.flow < 0:
            raise ag.BadCase(f"The flow of {f.name} must not be below zero; turn the fan round instead.")
    for v in case.vents:
        if not 0 < v.free <= 1:
            raise ag.BadCase(f"The open part of {v.name} must lie between 0 and 1.")
    for k in case.sides:
        if k not in ag.SIDES:
            raise ag.BadCase(f"There is no side {k!r}.")
    if options.turbulence not in ("auto", "laminar", "lvel"):
        raise ag.BadCase(f"Unknown turbulence model {options.turbulence!r}.")


def solve(case, options=None, progress=None):
    """The steady state of a Case as a Result (air_grid_core.py describes both).

    progress(fraction 0..1, words, live) is called about once a second; live = {"round", "grid", "cells",
    "highest" (degrees C), "motion", "mass", "heat" (what is still out of balance), "history"}. When it
    returns False, ag.Stopped is raised. ag.BadCase: the case cannot be solved, with the reason."""
    options = options or ag.Options()
    began = time.time()
    check_case(case, options)
    tell = _Teller(progress)
    tell(0.0, "Cutting the space into cells", {})
    grid = ag.make_grid(case, options)
    names = [s.name for s in case.solids]
    grids = [grid]
    if options.check and grid.cells >= 2000:
        if options.edges is not None:
            small = ag.coarser(grid)
        else:
            import dataclasses

            small = ag.make_grid(case, dataclasses.replace(options, cells=max(grid.cells // 8, 500), gap_cells=max(options.gap_cells // 2, 1)))
        if small.cells < 0.5 * grid.cells:
            grids.insert(0, small)
    air = _air_for(case, None)
    before, results = None, []
    work = [g.cells ** 1.05 for g in grids]
    for n, g in enumerate(grids):
        run = _Run(case, g, options, air, names)
        if before is not None:
            run.start_from(before)
        part = (sum(work[:n]) / sum(work), work[n] / sum(work))
        settled = _iterate(run, options, tell, part, n, len(grids))
        new_air = _air_for(case, run)
        if _differ(new_air, air) and options.rounds > 1:
            air = new_air
            again = _Run(case, g, options, air, names)
            again.start_from(run)
            again.history, run = run.history, again
            settled = _iterate(run, options, tell, part, n, len(grids))
        before = run
        results.append(_result(run, settled))
    out = results[-1]
    if len(results) > 1:
        out.coarse = results[0]
    _judge(out, options)
    out.seconds = time.time() - began
    tell(1.0, "Done", {}, force=True)
    return out


class _Teller:
    def __init__(self, progress):
        self.progress, self.last = progress, 0.0

    def __call__(self, fraction, words, live, force=False):
        if self.progress is None:
            return
        now = time.time()
        if force or now - self.last > 0.5:
            self.last = now
            if self.progress(min(max(fraction, 0.0), 1.0), words, live) is False:
                raise ag.Stopped()


def _iterate(run, options, tell, part, number, many):
    most = options.rounds if number == many - 1 else 2 * options.rounds
    settled = False
    most = max(most, 1)
    left = 1.0
    if not run.moving and run.warm:
        run.heat.assemble(None)
        run.heat.mg_keep = 1000
    for n in range(most):
        live = run.round()
        if not math.isfinite(live["highest"]) or not math.isfinite(live["mass"]):
            raise ag.BadCase("The calculation ran away; try more cells or the laminar setting.")
        left = run.left_to_go()
        if left < options.tolerance:
            settled = True
        done = max(n / most, min(1.0, math.log(max(left, 1e-9)) / math.log(options.tolerance)))
        words = "Working out the airflow and the heat" + (" (first, rough grid)" if number < many - 1 else "")
        live = dict(live, round=n + 1, grid=number, cells=run.grid.cells, left=left, history=run.history)
        tell(part[0] + part[1] * min(done, 1.0), words, live)
        if settled:
            break
    run.left = left
    return settled


def _air_for(case, run):
    """The air's properties: at the room's temperature first, then at the film between the surfaces and the
    air next to them, weighted by the heat that crosses there."""
    at = float(case.ambient)
    if run is not None and run.warm:
        flows, temps = 0.0, 0.0
        sp_ = run.space
        t = run.heat.t
        for a in range(3):
            c, s = run.heat.spread[a], sp_.s[a]
            n = sp_.size
            edge = sp_.air[: n - s] != sp_.air[s:]
            q = np.abs(c[: n - s] * (t[: n - s] - t[s:])) * edge
            flows += float(q.sum())
            temps += float((q * 0.5 * (t[: n - s] + t[s:])).sum())
        if flows > 0:
            at = temps / flows
    air = ag.air_at(at, case.pressure, case.air)
    if case.fans:  # the heat a fan carries off goes with the air as it comes in
        air.viscosity *= ag.air_at(case.ambient, case.pressure, case.air).density / air.density
        air.density = ag.air_at(case.ambient, case.pressure, case.air).density
    return air


def _differ(a, b):
    return abs(a.viscosity / b.viscosity - 1) > 0.01 or abs(a.conductivity / b.conductivity - 1) > 0.01


def _result(run, settled):
    sp_, heat, flow, case = run.space, run.heat, run.flow, run.case
    n = sp_.size
    t = heat.t
    to_air = np.zeros(n)
    net = np.zeros(n)
    for a in range(3):
        c, s = heat.spread[a], sp_.s[a]
        q = c[: n - s] * (t[: n - s] - t[s:])
        lo_air, hi_air = sp_.air[: n - s], sp_.air[s:]
        to_air[: n - s] += np.where(hi_air & ~lo_air, q, 0.0)
        to_air[s:] -= np.where(lo_air & ~hi_air, q, 0.0)
    shone = heat.shine * (t - heat.ambient)
    rho = run.air.density
    solids = []
    for i, body in enumerate(case.solids):
        cells = run.bodies[i]
        if not len(cells):
            solids.append(ag.SolidResult(body.name, math.nan, math.nan, math.nan, float(body.power), 0.0, 0.0, None, 0))
            continue
        v = sp_.volume[cells]
        solids.append(
            ag.SolidResult(
                body.name,
                float(t[cells].max()),
                float((t[cells] * v).sum() / v.sum()),
                float(t[cells].min()),
                float(body.power),
                float(to_air[cells].sum()),
                float(shone[cells].sum()),
                None,
                int(len(cells)),
            )
        )
    balance = ag.Balance()
    balance.made = float(heat.source.sum())
    balance.by_radiation = float(shone[heat.free].sum())
    speed = np.zeros(run.grid.shape + (3,))
    pressure = np.zeros(run.grid.shape)
    fans, vents = [], []
    sides = {k: {"flow_in": 0.0, "flow_out": 0.0, "heat": 0.0} for k in ag.SIDES}
    through = 0.0
    if run.moving:
        flow.fluxes()
        for d in range(3):
            u = flow.u[d]
            speed[..., d] = sp_.cells(np.where(sp_.air, 0.5 * (u + ac.shifted(u, -sp_.s[d])), 0.0))
        pressure = sp_.cells(np.where(sp_.air, flow.p * rho, 0.0))
        cap = heat.capacity
        for o, at, size in flow.places:
            s = sp_.s[o.axis]
            q = flow.u[o.axis][at] * size
            carried = np.where(q >= 0, t[at], t[at + s])  # degrees C of the air on its way through
            total = float(np.abs(q).sum())
            if o.fan:
                f = o.what
                way = 1.0 if f.way >= 0 else -1.0
                amount = way * float(q.sum())
                if f.curve is not None:
                    dp = ag.fan_pressure(f.curve, amount)[0]
                elif len(at):
                    u2 = 0.5 * flow.u[o.axis][at] ** 2
                    p1 = np.where(sp_.air[at], flow.p[at], 0.0)
                    p2 = np.where(sp_.air[at + s], flow.p[at + s], 0.0)
                    before = p1 if way > 0 else p2
                    after = p2 if way > 0 else p1
                    sucks = not (o.outside and way == -o.outside)
                    dp = rho * float(((after - before - (u2 if sucks else 0.0)) * size).sum() / size.sum())
                else:
                    dp = 0.0
                area = o.area * 1e-6
                fans.append(
                    ag.FanResult(f.name, amount, dp, amount / area if area > 0 else 0.0,
                                 float((carried * np.abs(q)).sum() / total) if total else math.nan)
                )
            else:
                sign = -o.outside if o.outside else 1
                go_in = np.where(q * sign > 0, np.abs(q), 0.0)
                go_out = np.abs(q) - go_in
                mean = total / max(o.area * 1e-6, 1e-30)
                number = o.what.loss if o.what.loss is not None else ag.grille_loss(o.what.free)
                hot = float((carried * go_out).sum() / go_out.sum()) if go_out.sum() > 0 else math.nan
                vents.append(
                    ag.VentResult(o.what.name, float(go_in.sum()), float(go_out.sum()), hot,
                                  0.5 * rho * number * mean**2 + o.what.resistance * mean,
                                  cap * float(((carried - heat.ambient) * (go_out - go_in)).sum()) if o.outside else 0.0)
                )
    for a in range(3):
        s = sp_.s[a]
        for end in (0, 1):
            key = ag.SIDES[2 * a + end]
            mask = np.zeros(sp_.S, bool)
            spot = list(sp_.inner)
            spot[a] = sp_.layer(a, 0) if end == 0 else sp_.layer(a, 1) - 1
            mask[tuple(spot)] = True
            at = np.flatnonzero(mask.ravel())
            c = heat.spread[a][at]
            out = 1.0 if end else -1.0
            gone = float((c * (t[at] - t[at + s])).sum()) * out
            sides[key]["heat"] = gone
            balance.by_sides += gone
            if run.moving:
                q = flow.flux[a][at] * out
                sides[key]["flow_out"] = float(np.maximum(q, 0).sum())
                sides[key]["flow_in"] = float(np.maximum(-q, 0).sum())
                through += sides[key]["flow_out"]
                carried = np.where(flow.flux[a][at] >= 0, t[at], t[at + s])
                gone = heat.capacity * float(((carried - heat.ambient) * q).sum())
                sides[key]["heat"] += gone
                balance.by_air += gone
    # bodies kept at a temperature give or take what is needed
    if heat.known[sp_.label.ravel() >= 0].any():
        held = heat.known & heat.body
        r = np.zeros(n)
        for a in range(3):
            s = sp_.s[a]
            q = heat.spread[a][: n - s] * (t[: n - s] - t[s:])
            r[: n - s] += np.where(held[: n - s], q, 0.0)
            r[s:] -= np.where(held[s:], q, 0.0)
        r += np.where(held, shone, 0.0)
        balance.by_radiation += float(shone[held].sum())
        balance.by_sides -= float(r.sum())
        for i, body in enumerate(case.solids):
            if body.held is not None:
                solids[i].power = float(r[run.bodies[i]].sum())
    gross = max(balance.made, sum(max(s.power, 0.0) for s in solids), abs(balance.by_air), 1e-12)
    balance.missing = abs(balance.made - balance.by_air - balance.by_sides - balance.by_radiation) / gross
    if run.moving:
        div = np.zeros(n)
        for d in range(3):
            s = sp_.s[d]
            div += flow.flux[d]
            div[s:] -= flow.flux[d][: n - s]
        inside = sum(float(np.abs(flow.flux[d]).max()) for d in range(3))
        balance.air_missing = float(np.abs(div[sp_.air]).sum()) / max(through, inside, 1e-30)
    return ag.Result(
        grid=run.grid,
        solid=run.label.copy(),
        temperature=sp_.cells(t).copy(),
        velocity=speed,
        pressure=pressure.copy(),
        turbulence=sp_.cells(run.turbulence.nut / flow.nu).copy() if run.turbulence is not None else np.zeros(run.grid.shape),
        solids=solids,
        fans=fans,
        vents=vents,
        sides=sides,
        balance=balance,
        converged=bool(settled),
        words="",
        notes=list(run.grid.notes) + list(run.notes),
        history=[
            {"round": i + 1, "grid": 0, **{k: float(h.get(k, 0.0)) for k in ("mass", "motion", "heat", "highest")}}
            for i, h in enumerate(run.history)
        ],
    )


def _judge(out, options):
    """Says in words whether the numbers can be trusted, and by how much the grid may still move them."""
    rough = out.coarse
    unsure = 0.0
    for i, s in enumerate(out.solids):
        if rough is not None and s.cells:
            s.unsure = 0.7 * abs(s.highest - rough.solids[i].highest)
            unsure = max(unsure, s.unsure)
    b = out.balance
    if b.missing > 0.02:
        out.converged = False
    if out.converged:
        words = "Settled: the temperatures no longer change from round to round."
    else:
        words = "Not settled: the numbers were still moving when the calculation ended. Do not rely on them."
    if rough is not None and out.solids:
        words += f" Finer cells could still change the highest temperatures by about {unsure:.1f} degrees."
    out.words = words
