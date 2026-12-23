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

    def conductances(self, k_air=None):
        """W/K through every upper face. k_air: the air's conductivity per cell with turbulence."""
        sp_, s = self.space, self.space.s
        self.spread = []
        for a in range(3):
            k = self.k[a] if k_air is None else np.where(sp_.air, k_air, self.k[a])
            w = sp_.full(a, sp_.w1)
            inside = sp_.air | self.body
            with np.errstate(divide="ignore"):
                half = np.where(inside, 0.5 * w / np.maximum(k, 1e-30), self.outer[a])
            r = half + ac.shifted(half, s[a], NOTHING)
            c = np.where(r < 0.5 * NOTHING, sp_.area[a] / np.maximum(r, 1e-30), 0.0)
            c[~(inside | ac.shifted(inside, s[a], False))] = 0.0
            self.spread.append(c)
        self.mg = None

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
    start = math.sqrt(float(b @ b))
    if start == 0.0:
        return x, 0.0, 0
    keep = r.copy()
    rho = alpha = omega = 1.0
    v = p = None
    left, done = 1.0, 0

    def pre(y):
        return mg.cycle(y.astype(np.float32)).astype(float)

    while done < rounds and left > tol:
        rho_new = float(keep @ r)
        if rho_new == 0.0:
            break
        p = r.copy() if p is None else r + (rho_new / rho) * (alpha / omega) * (p - omega * v)
        y = pre(p)
        v = times(y)
        bottom = float(keep @ v)
        if bottom == 0.0:
            break
        alpha = rho_new / bottom
        x += alpha * y
        r -= alpha * v
        done += 1
        left = math.sqrt(float(r @ r)) / start
        if left <= tol:
            break
        z = pre(r)
        t = times(z)
        tt = float(t @ t)
        if tt == 0.0:
            break
        omega = float(t @ r) / tt
        x += omega * z
        r -= omega * t
        rho = rho_new
        left = math.sqrt(float(r @ r)) / start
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
