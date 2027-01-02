# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling, how the heat moves (through the bodies, through the air and with the air),
and solve(), the one entry point of the air and heat solver. The data is described in
air_grid_core.py, the airflow in air_core.py. NumPy and SciPy only."""

import math
import time
from .i18n import tr

try:
    import numpy as np
except ImportError:
    np = None

from . import air_contact_core
from . import air_core as ac
from . import air_grid_core as ag

STEFAN = 5.670374e-8  # W/(m2 K4)
NOTHING = 1e30  # m2 K/W: no heat goes through
THROUGH = 0.01  # m2 K/W: a tenth of what the still air on a wall holds back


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
        inside = tuple(slice(p, p + m) for p, m in zip(space.pad, space.n))
        shares = ag.thickened(case, space.grid, space.label.reshape(space.S)[inside])
        for a in range(3):
            # a body that is held has its temperature right up to its surface
            table = np.array([_direction(s.conductivity, a) if s.held is None else 1e6 for s in case.solids] + [0.0])
            k = table[np.where(body, lab, len(case.solids))]
            k[space.air] = air.conductivity
            for i, share in enumerate(shares):
                if share < 1:  # a sheet thicker than drawn: less along it, but as good as nothing in the way through it
                    m = np.flatnonzero(lab == i)
                    k[m] = np.maximum(share * k[m], np.minimum(k[m], space.full(a, space.w1).ravel()[m] / THROUGH))
            self.k.append(k)
        self.known = ~(space.air | body)
        for i, s in enumerate(case.solids):
            if s.held is not None:
                self.known |= lab == i
                self.t[lab == i] = float(s.held)
        self.free = ~self.known
        self.between = None  # m2 K/W on the upper faces: what is drawn between two bodies that meet on this grid
        extra = air_contact_core.contacts(case, space.grid, space.label.reshape(space.S)[inside], air)
        if extra is not None:
            self.between = [np.zeros(n) for _ in range(3)]
            for a in range(3):
                self.between[a].reshape(space.S)[inside] = extra[a]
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
        self.shine = np.zeros(n)  # W/K, by radiation
        self.shone_on = 0.0  # W per cell: see Rays.update
        self.rays = None
        self.matrix = ac.seven_points(n, space.s)
        self.q = [np.zeros(n) for _ in range(3)]
        self.order = 1.0
        self.calm = 1.0
        self.time_step = None  # s: with buoyancy the air's temperature and its speed go forward together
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
            if self.between is not None:
                r = r + self.between[a]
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
                    ac.carry(up[e], down[e], self.q[e], cap * flow[e][a:b], d, self.t, self.g[e], a, b, s[e], self.order, self.calm)
        main[:] = self.shine
        rhs = self.source + self.shine * self.ambient + self.shone_on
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

    def inertia(self):
        """W/K that hold a cell's temperature back in one round, or None. It counts for the way to the answer only,
        never for the answer: it acts on what changes, and in the end nothing changes any more."""
        if self.time_step is None:
            return None
        return self.capacity * self.space.volume * self.space.air * self.free_f / self.time_step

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
            rest = self.inertia()
            self.mg = ac.Multigrid(sp_.S, np.where(self.free, main if rest is None else main + rest, 0.0), ups, downs, sp_.w1)
            self.mg_age = 0
        self.mg_age += 1

    def round(self, flow, tol=0.05, rounds=5):
        """One round: new matrix for this airflow, then a few steps of the linear solver."""
        self.assemble(flow)
        self.prepare_solver()
        main = self.matrix[3]
        r = self.residual(self.t)
        size = max(float(np.abs(self.source).sum()), float(np.abs(main * (self.t - self.ambient) * self.free_f).sum()) * 1e-3, 1e-30)
        lack = float(np.abs(r).sum()) / size
        rest = self.inertia()

        def times(x):
            y = self.matrix[0] @ x
            y -= 2.0 * main * x
            if rest is not None:
                y -= rest * x
            y *= -self.free_f
            return y

        x, left, done = shrink(times, r, self.mg, tol, rounds)
        self.t += x
        self.rounds = done
        return {"heat": lack, "step": float(np.abs(x).max()), "left": left}


FAN_OPEN = 0.5  # the part of a fan's area that light passes, between its blades: an assumption, no data sheet has it


class Rays:
    """Radiation between the surfaces and to the surroundings: rays are sent out from every surface that
    radiates, more of them straight ahead than sideways (Lambert's law), and what each one meets gets
    its share: J. R. Howell, M. P. Menguc, R. Siegel, Thermal Radiation Heat Transfer, 6th ed., chapter 7
    and 9. What a surface does not take up it sends on, evenly in all directions (their net radiation method for grey
    enclosures): without that, the gap between two bare metal fins would hardly radiate at all. Every face of a cell is
    a surface of its own. All fourth powers of temperatures are counted from the surroundings' one."""

    MOST = 400000

    def __init__(self, heat):
        sp_, case = heat.space, heat.space.case
        self.heat = heat
        n = sp_.size
        table = np.array([s.emissivity for s in case.solids] + [0.0])
        glow = table[np.where(heat.body, sp_.label.ravel(), len(case.solids))]
        self.any = bool((glow > 0).any())
        if not self.any:
            return
        open_air = any(case.side(k).kind == "open" for k in ag.SIDES)
        bars, start, axis, way, area, owner = self._bars(sp_, heat)
        for a in range(3):
            s = sp_.s[a]
            for w, there in ((1, ac.shifted(sp_.kind, s, ac.SOLID)), (-1, ac.shifted(sp_.kind, -s, ac.SOLID))):
                at = np.flatnonzero(heat.body & ((there == ac.AIR) | (there == ac.OUT)))
                start.append(at)
                axis.append(np.full(len(at), a))
                way.append(np.full(len(at), w))
                area.append(sp_.area[a][at])
                owner.append(at)
        start, axis, way, area, owner = (np.concatenate(v) for v in (start, axis, way, area, owner))
        if not len(start):
            self.any = False
            return
        faces = 6 * start + 2 * axis + (way > 0)  # a name for every face of a cell
        owners = dict(zip(faces.tolist(), owner.tolist())) if bars else {}
        each = int(np.clip(self.MOST // len(start), 1, 100))
        start, axis, way, area = (np.repeat(v, each) for v in (start, axis, way, area))
        count = len(start)
        i = np.arange(count) + 0.5
        # evenly spread numbers (R. L. Cook 1986; the additive sequence of the generalised golden ratio)
        r = [(i * f) % 1.0 for f in (0.8566748838545029, 0.733891856627126, 0.6287067210378087, 0.5385972572236101)]
        lift, turn = np.sqrt(1 - r[0]), 2 * np.pi * r[1]
        flat = np.sqrt(r[0])
        cell = np.array(np.unravel_index(start, sp_.S))
        go = np.empty((3, count))
        pos = np.empty((3, count))
        rows = np.arange(count)
        go[axis, rows] = lift * way
        go[(axis + 1) % 3, rows] = flat * np.cos(turn)
        go[(axis + 2) % 3, rows] = flat * np.sin(turn)
        lows = [np.concatenate([[f[0]], f[:-1]]) for f in sp_.f1]
        for d in range(3):
            lo, hi = lows[d][cell[d]], sp_.f1[d][cell[d]]
            across = np.where((axis + 1) % 3 == d, r[2], r[3])
            pos[d] = np.where(axis == d, np.where(way > 0, hi, lo), lo + across * (hi - lo))
        cell[axis, rows] += way
        go[np.abs(go) < 1e-12] = 1e-12
        kind = sp_.kind3
        hit = np.full(count, -1)
        room = np.zeros(count, bool)
        chance = (i * 0.7548776662466927) % 1.0  # against the open share of a grille
        live, last = rows, None
        for _ in range(4 * sum(sp_.n)):
            c = cell[:, live]
            k = kind[c[0], c[1], c[2]]
            stop = k != ac.AIR
            if stop.any():
                mirror = k == ac.SLIP
                out = k == ac.OUT
                flatc = np.ravel_multi_index(c, sp_.S)
                body = (k == ac.SOLID) & heat.body[flatc]
                side = (k == ac.SOLID) & ~heat.body[flatc]
                if last is not None:  # met from the side it came from
                    met = 6 * flatc + 2 * last + (go[last, live] < 0)
                    hit[live[body]] = met[body]
                warm = side & (np.min([heat.outer[d][flatc] for d in range(3)], axis=0) == 0.0)
                if last is not None:
                    hit[live[warm]] = met[warm]
                room[live[out | (side & ~warm & open_air)]] = True
                if mirror.any():
                    m = live[mirror]
                    d = last[mirror]
                    cell[d, m] -= np.sign(go[d, m]).astype(int)
                    go[d, m] = -go[d, m]
                live = live[~stop | mirror]
                if not len(live):
                    break
            c, g, x = cell[:, live], go[:, live], pos[:, live]
            reach = np.empty((3, len(live)))
            for d in range(3):
                wall = np.where(g[d] > 0, sp_.f1[d][c[d]], lows[d][c[d]])
                reach[d] = (wall - x[d]) / g[d]
            np.maximum(reach, 0.0, out=reach)
            last_all = np.argmin(reach, axis=0)
            far = reach[last_all, np.arange(len(live))]
            pos[:, live] = x + far * g
            step = np.sign(g[last_all, np.arange(len(live))]).astype(int)
            cell[last_all, live] += step
            last = last_all
            if bars:
                there = np.ravel_multi_index(cell[:, live], sp_.S)
                shut, body = np.zeros(len(live)), np.zeros(len(live), int)
                for a, (closed, whose) in bars.items():
                    m = last == a
                    face = there[m] - np.where(step[m] > 0, sp_.s[a], 0)  # it carries the number of the cell below
                    shut[m], body[m] = closed[face], whose[face]
                met = chance[live] < shut
                crossed = live[shut > 0]
                chance[crossed] = (chance[crossed] + 0.6180339887498949) % 1.0  # a new number for the next grille
                if met.any():
                    mine = met & (body >= 0)
                    hit[live[mine]] = (6 * there + 2 * last + (step < 0))[mine]
                    live, last = live[~met], last[~met]
                    if not len(live):
                        break
        import scipy.sparse as sparse

        share = area / each
        met = np.flatnonzero(hit >= 0)
        names = np.unique(np.concatenate([faces, hit[met]]))
        m = len(names)
        self.cell = names // 6
        if owners:  # the bars of a grille have the temperature of the body it lies in, and give it what they take up
            self.cell = np.array([owners.get(k, k // 6) for k in names.tolist()])
        side = ~heat.body[self.cell]  # a wall of the space with a temperature of its own: it sends no rays
        self.glow = np.where(side, 0.9, glow[self.cell])
        one, other = np.searchsorted(names, faces[rows // each]), np.searchsorted(names, hit[met])
        self.room = np.bincount(one, np.where(room, share, 0.0), m)  # m2 of each face that see the surroundings
        g = share[met] * np.where(side[other], 1.0, 0.5)  # two bodies send each other rays: half each
        one = one[met]
        self.sees = sparse.coo_matrix(
            (np.concatenate([g, g]), (np.concatenate([one, other]), np.concatenate([other, one]))), shape=(m, m)
        ).tocsr()  # m2 with which each face sees each other one
        self.area = self.room + np.asarray(self.sees.sum(axis=1)).ravel()
        self.taken = self.area * self.glow  # m2
        self.sent = np.zeros(m)  # W/m2 that leave each face, its own and what it sends on
        self.comes = np.zeros(m)  # W/m2 that arrive there
        self.n = n
        self._follow(500, 1e-6)

    @staticmethod
    def _bars(sp_, heat):
        """The bars of grilles, and the blades and hub of fans: ({axis: (closed share of each face, the cell of the body
        it lies in or -1)}, and as lists the start, axis, way, area and body cell of the bars' own faces, both sides)."""
        found, lists = {}, ([], [], [], [], [])
        label = sp_.label.ravel()
        for o in sp_.openings:
            at = sp_.opening_faces(o)
            if not len(at):
                continue
            total = float(sp_.area[o.axis][at].sum()) * 1e6
            shut = 1.0 - min(1.0, (FAN_OPEN if o.fan else float(o.what.free)) * min(1.0, o.area / total))
            if shut < 1e-6:
                continue
            # the body with the most cells around the edge
            face = np.zeros(sp_.size, bool)
            face[at] = True
            edge = np.zeros(sp_.size, bool)
            for a in range(3):
                if a != o.axis:
                    edge |= np.roll(face, sp_.s[a]) | np.roll(face, -sp_.s[a])
            edge &= ~face
            edge |= np.roll(edge, sp_.s[o.axis])  # the cells on both sides of its plane
            edge = np.flatnonzero(edge & heat.body)
            if len(edge):
                body = np.bincount(label[edge]).argmax()
                edge = edge[label[edge] == body]
                here = np.array(np.unravel_index(at, sp_.S), float)
                there = np.array(np.unravel_index(edge, sp_.S), float)
                from scipy.spatial import cKDTree

                whose = edge[cKDTree(there.T).query(here.T)[1]]
            elif o.outside and sp_.case.side(ag.SIDES[2 * o.axis + (o.outside > 0)]).kind != "open":
                whose = np.full(len(at), -1)  # in a wall of the space, which takes nothing up
            else:
                continue  # in the open: the bars are as warm as the surroundings, so it is as if they were not there
            closed, bodies = found.setdefault(o.axis, (np.zeros(sp_.size), np.full(sp_.size, -1)))
            whose = np.where(closed[at] > 0, bodies[at], whose)
            shut = (1.0 - closed[at]) * shut  # behind the bars of another vent or fan it only stops what those let through
            closed[at] += shut
            bodies[at] = whose
            own = whose >= 0
            at, whose, area = at[own], whose[own], (shut * sp_.area[o.axis][at])[own]
            if len(at):
                for way in (1, -1):
                    for one, v in zip(lists, (at if way > 0 else at + sp_.s[o.axis], np.full(len(at), o.axis),
                                              np.full(len(at), way), area, whose)):
                        one.append(v)
        return (found, *lists)

    def _own(self, t):
        """W/m2 that a black face at its temperature would send, less what the surroundings send."""
        t, ta = np.maximum(t[self.cell] + ag.ZERO_C, 1.0), self.heat.ambient + ag.ZERO_C
        return STEFAN * (t * t + ta * ta) * (t + ta) * (t - ta)

    def _follow(self, rounds, tol):
        """Sends the light on from face to face until nothing changes, or for some rounds."""
        own = self.glow * self._own(self.heat.t)
        for _ in range(rounds):
            before = self.comes
            self.comes = (self.sees @ self.sent) / np.maximum(self.area, 1e-30)
            self.sent = own + (1.0 - self.glow) * self.comes
            if float(np.abs(self.comes - before).max()) <= tol * max(float(np.abs(self.sent).max()), 1e-30):
                break

    def update(self):
        """For this round: how much more each cell sends out per degree (W/K), and the W that this straight line leaves
        out. The line touches the curve of the fourth power (Newton's method); one drawn from the surroundings'
        temperature to it would throw very hot bodies up and down."""
        self._follow(4, 1e-4)
        t = np.maximum(self.heat.t[self.cell] + ag.ZERO_C, 1.0)
        slope = self.taken * 4.0 * STEFAN * t**3
        self.heat.shine = np.bincount(self.cell, slope, self.n)
        rest = slope * (self.heat.t[self.cell] - self.heat.ambient) - self.taken * (self._own(self.heat.t) - self.comes)
        self.heat.shone_on = np.bincount(self.cell, rest, self.n)

    def leaves(self):
        """(W that every cell loses by radiation, W that reach the surroundings)."""
        self._follow(200, 1e-6)
        lost = np.bincount(self.cell, self.taken * (self._own(self.heat.t) - self.comes), self.n)
        return lost, float((self.room * self.sent).sum())


def _direction(k, axis):
    k = k[axis] if np.ndim(k) else k
    if not k > 0:
        raise ag.BadCase("A body needs a heat conductivity above zero.")  # no-tr
    return float(k)


def shrink(times, b, mg, tol, rounds):
    """Solves times(x) = b by generalised conjugate residuals (S. C. Eisenstat, H. C. Elman, M. H. Schultz,
    SIAM J. Numer. Anal. 20 (1983) 345) behind one multigrid cycle: what is left over never grows, however
    odd the airflow of an early round is. Returns (x, relative residual, rounds)."""
    x = np.zeros_like(b)
    r = b.copy()
    start = math.sqrt(ac.dot(b, b))
    if start == 0.0:
        return x, 0.0, 0
    ways = []
    left = 1.0
    for done in range(1, rounds + 1):
        p = mg.cycle(r.astype(np.float32)).astype(float)
        q = times(p)
        for p0, q0 in ways:
            f = ac.dot(q, q0)
            q -= f * q0
            p -= f * p0
        size = math.sqrt(ac.dot(q, q))
        if not size > 0.0 or not math.isfinite(size):
            break
        q /= size
        p /= size
        step = ac.dot(r, q)
        x += step * p
        r -= step * q
        ways.append((p, q))
        left = math.sqrt(ac.dot(r, r)) / start
        if left <= tol:
            break
    return x, left, done


def lift(t, ambient, given, air, room):
    """How much lighter the air is than the room's, for the air's own weight: 0.1 = pulled up with a tenth of g.

    From the weights themselves: (room.density - density at t) / air.density for an ideal gas. The usual short
    form, expansion * (t - ambient) with all properties at a warm temperature, counts the thinning of the air
    twice (10 % too little air in a narrow gap that is 40 degrees warmer). It is used only for an Air whose
    density or expansion the caller gave."""
    if given.density is not None or given.expansion is not None:
        return air.expansion * (t - ambient)
    return room.density / air.density * (t - ambient) / np.maximum(t + ag.ZERO_C, 1.0)


def buoyancy(space, heat, gravity, rise):
    """What pushes the air through each face (m2/s2), from the temperatures; rise: lift() of every cell."""
    out = []
    warm = np.where(space.air, rise, 0.0)
    for d in range(3):
        if not gravity[d]:
            out.append(None)
            continue
        w = 0.5 * space.full(d, space.w1) * warm
        w += ac.shifted(w, space.s[d])
        out.append(-gravity[d] * w)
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
        self.room = ag.air_at(case.ambient, case.pressure, case.air)
        threads = options.threads or (min(3, _cores()) if grid.cells > 60000 else 1)
        self.flow = ac.Flow(self.space, air, threads=threads) if options.flow else None
        self.heat = Heat(self.space, air)
        self.history = []
        self.number = 0  # which of the grids: 0 the first, rough one
        self.exact = False  # this round works the pressure out exactly
        self.warm = any(s.power or s.held is not None for s in case.solids) or any(
            case.side(k).held is not None or case.side(k).flux for k in ag.SIDES
        )
        if options.radiation and any(s.emissivity > 0 for s in case.solids):
            rays = Rays(self.heat)
            if rays.any:
                self.heat.rays = rays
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
            rise = lift(self.heat.t, self.heat.ambient, case.air, self.air, self.room)
            self.flow.force = buoyancy(self.space, self.heat, case.gravity, rise)
            self.flow.time_step = self.heat.time_step = self.fall_time()
            out.update(self.flow.round(EXACT if self.exact else 0.05))
            self.flow.fluxes()
        if self.heat.rays is not None:
            self.heat.rays.update()
        if self.warm:
            out.update(self.heat.round(self.flow.flux if self.moving else None))
        out["highest"] = self.highest()
        self.history.append(out)
        self.seen.append(self.watch())
        return out

    def fall_time(self):
        """Seconds the warm air needs to rise through the space: no round should do more than that, or still
        air is thrown about in the first rounds."""
        warm = float(np.abs(self.heat.t[self.space.air] - self.heat.ambient).max())
        pull = self.air.expansion * warm * max(abs(g) for g in self.case.gravity)
        if pull <= 0:
            return None
        height = max(abs(g) * (h - l) for g, l, h in zip(self.case.gravity, self.case.lo, self.case.hi)) * 1e-3
        return STEP * math.sqrt(height / max(abs(g) for g in self.case.gravity) / pull)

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

    def swinging(self, window=30):
        """True when the numbers go up and down about as much now as some time ago. Numbers that creep one way
        are not swinging, only slow: their mean would be wrong, so they need more rounds."""
        for which in (0, 1):
            a = np.array([s[which] for s in self.seen[-2 * window :]])
            if len(a) < 2 * window or not a.shape[1]:
                continue
            late, early = np.ptp(a[window:], axis=0), np.ptp(a[:window], axis=0)
            lasting = late > 0.4 * np.maximum(early, 1e-12 * np.abs(a[-1]).max())
            way = np.abs(np.diff(a, axis=0)).sum(axis=0)
            if (lasting & (way > 1.5 * np.abs(a[-1] - a[0]))).any():
                return True
        return False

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
            raise ag.BadCase(f"{s.name} has no shape.")  # no-tr
        _ = [_direction(s.conductivity, a) for a in range(3)]
        if not 0 <= s.emissivity <= 1:
            raise ag.BadCase(f"The emissivity of {s.name} must lie between 0 and 1.")  # no-tr
    for f in case.fans:
        if (f.flow is None) == (f.curve is None):
            raise ag.BadCase(f"{f.name} needs either a flow or a curve.")  # no-tr
        if f.curve is not None:
            ag.fan_pressure(f.curve, 0.0)
        elif f.flow < 0:
            raise ag.BadCase(f"The flow of {f.name} must not be below zero; turn the fan round instead.")  # no-tr
    for n, one in enumerate(case.fans):
        for other in case.fans[n + 1 :]:
            if ag.same_hole(one, other):
                raise ag.BadCase(ag.one_hole(one.name, other.name))
    if not (
        case.fans
        or any(s.power or s.held is not None for s in case.solids)
        or any(s.flux or any(s.velocity) or s.held not in (None, case.ambient) for s in case.sides.values())
        or any(v.temperature not in (None, case.ambient) for v in case.vents)
    ):
        raise ag.BadCase(tr("Nothing here makes heat, moves the air or has a temperature of its own, so there is nothing to work out."))
    for v in case.vents:
        if v.hole is not None and not v.hole > 0:
            raise ag.BadCase(f"The holes of {v.name} must be wider than 0.")  # no-tr
        if not 0 < v.free <= 1:
            raise ag.BadCase(f"The open part of {v.name} must lie between 0 and 1.")  # no-tr
    for k in case.sides:
        if k not in ag.SIDES:
            raise ag.BadCase(f"There is no side {k!r}.")  # no-tr
    if options.turbulence not in ("auto", "laminar", "lvel"):
        raise ag.BadCase(f"Unknown turbulence model {options.turbulence!r}.")  # no-tr


# The least doubt about a part, as a share of its rise above the room. These are floors taken from measurements, not
# derived from anything: two grids can agree with each other and both be wrong. Four cases (a chip on a board in a closed
# case, one with two grilles, one with vents, one with a fan) on 23,000 to 500,000 cells
# (docs/fission180/dev/bench/cooling-doubt.md): below 100,000 cells the chip with the fan came out 12 % of its rise too hot
# on two grids that agreed to 0.2 degrees, the one behind the grilles 4 %; from 198,000 cells on every case was within the
# doubt worked out here. With a fan 10 % always stay: the measured heat sink (air_benchmarks.heat_sink_blown) comes out
# between 14 % too warm and 7 % too cool.
FEW_CELLS = 100000
LEAST_DOUBT = {(True, True): 0.15, (True, False): 0.06, (False, True): 0.10, (False, False): 0.0}  # (few cells?, a fan?)
# A part that swings is judged by its highest value, and a short stretch of rounds can miss that by up to 2 % of the rise:
# measured on one case only, the cabinet of air_benchmarks.closed_cabinet, bare and black, over 2,000 rounds each.
PEAK_DOUBT = 0.02
LAYER_CELLS = 12  # that many cells in front of a wall are looked at for the air's own temperature
ROUGH = 0.65  # of the cells at most for the first, rough grid


def solve(case, options=None, progress=None):
    """The steady state of a Case as a Result (air_grid_core.py describes both).

    progress(fraction 0..1, words, live) is called about once a second; live = {"round", "grid", "cells",
    "highest" (degrees C), "motion", "mass", "heat" (what is still out of balance), "history"}. When it
    returns False, ag.Stopped is raised. ag.BadCase: the case cannot be solved, with the reason."""
    options = options or ag.Options()
    began = time.time()
    check_case(case, options)
    tell = _Teller(progress)
    tell(0.0, tr("Cutting the space into cells"), {})
    grid = ag.make_grid(case, options)
    names = [s.name for s in case.solids]
    grids = [grid]
    if options.check and grid.cells >= 2000:
        if options.edges is not None:
            small = ag.coarser(grid)
        else:
            import dataclasses

            fewer = dict(cells=max(grid.cells // 8, min(grid.cells // 3, 5000)), gap_cells=max(options.gap_cells // 2, 1))
            small = ag.make_grid(case, dataclasses.replace(options, **fewer))
            for less in (dict(wall=math.inf), dict(wall=math.inf, spots=False)):
                if small.cells >= ROUGH * grid.cells:
                    small = ag.make_grid(case, dataclasses.replace(options, **fewer, **less))
            if small.cells >= ROUGH * grid.cells:  # already as few as the parts allow: take every second plane away
                small = ag.coarser(grid)
        if small.cells < ROUGH * grid.cells:
            grids.insert(0, small)
    air = _air_for(case, None)
    before, results = None, []
    work = [g.cells ** 1.05 for g in grids]
    for n, g in enumerate(grids):
        run = _Run(case, g, options, air, names)
        run.number = n
        if before is not None:
            run.start_from(before)
        part = (sum(work[:n]) / sum(work), work[n] / sum(work))
        settled = _iterate(run, options, tell, part, n, len(grids))
        new_air = _air_for(case, run)
        if _differ(new_air, air) and options.rounds > 1:
            air = new_air
            again = _Run(case, g, options, air, names)
            again.start_from(run)
            again.history, again.number, run = run.history, n, again
            settled = _iterate(run, options, tell, part, n, len(grids))
        before = run
        one = _mean(run) if len(run.samples) >= STRETCH else _result(run, settled)
        _state(run, one, settled)
        run.samples = []
        results.append(one)
    out = results[-1]
    out.wall_cells = _thick_walls(run)
    if len(results) > 1:
        out.coarse = results[0]
    # (between bodies with a surface that air is counted: Heat.between)
    out.touching = [] if air_contact_core.drawn(case) else ag.closed_gaps(case, run.grid, run.label)
    for one, other, wide in out.touching[:3]:
        # no-tr: begin (cooling.py says it in its own words)
        out.notes.append(
            f"{one} and {other} are drawn {wide:.2g} mm apart. Gaps up to {ag.TOUCH:g} mm are closed here, so heat goes from one to "
            "the other too easily: move them together, or further apart than that."
        )
        # no-tr: end
    _judge(out, options, float(case.ambient), bool(case.fans), {s.name for s in case.solids if s.held is not None})
    out.seconds = time.time() - began
    tell(1.0, tr("Done"), {}, force=True)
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
    """Rounds until the numbers stand still. Air often keeps swinging (behind a chip, in a plume): then the
    mean over many rounds is taken, as soon as that stands still."""
    most = max(options.rounds, 1)
    settled = False
    left = 1.0
    run.samples = []
    trend = []
    for n in range(most):
        # air that keeps moving is only as well balanced as its pressure is worked out: exactly where it is noted down
        run.exact = bool(run.samples) and n % 4 == 0
        live = run.round()
        if not math.isfinite(live["highest"]) or not math.isfinite(live["mass"]):
            raise ag.BadCase(tr("The calculation ran away; try more cells or the laminar setting."))
        left = run.left_to_go()
        trend.append(left)
        if left < options.tolerance:
            settled = True
            run.samples = []
        elif not run.samples and n >= SWING_FROM and run.swinging():
            run.samples, run.taken = [_sample(run)], 1
        elif run.samples and n % 4 == 0:
            run.samples.append(_sample(run))
            run.taken += 1
            if len(run.samples) > max(STRETCH, run.taken // 2):
                run.samples.pop(0)  # the last stretch is the later half of the swinging: how it began is forgotten
            settled = _air_drift(run) < 1.0 and _parts_rest(run)
            if settled and not run.swinging():  # it has calmed down, or creeps: no mean, more rounds
                settled = False
                run.samples = []
        done = 0.0 if n < 5 else max(n / most, min(1.0, math.log(max(left, 1e-9)) / math.log(options.tolerance)))
        words = tr("Working out the airflow and the heat (first, rough grid)") if number < many - 1 else tr("Working out the airflow and the heat")
        live = dict(live, round=n + 1, grid=number, cells=run.grid.cells, left=left, history=run.history)
        tell(part[0] + part[1] * min(done, 1.0), words, live)
        if settled:
            break
    return settled


EXACT = 0.003  # of a round's unbalanced air may be left when the pressure is worked out exactly
STRETCH = 24  # samples, one every 4 rounds: the shortest stretch over which an average is taken
STEP = 3.0  # of these times per round at most
SWING_FROM = 100  # rounds before a flow may be called swinging


def _sample(run):
    """The state right now, small enough to keep many of them."""
    out = _result(run, False)
    for name in ("temperature", "velocity", "pressure", "turbulence"):
        setattr(out, name, getattr(out, name).astype(np.float32))
    out.round = len(run.seen)
    return out


def _last_stretch(run):
    """Every body's hottest place, round by round, over the rounds that the samples span."""
    return np.array([seen[0] for seen in run.seen[run.samples[0].round - 1 :]])


def _per_part(run):
    """(average, lowest, highest, drift, steady) of every body's hottest place over the last stretch."""
    a = _last_stretch(run)
    k = len(a) // 2
    mean, low, high = a.mean(axis=0), a.min(axis=0), a.max(axis=0)
    drift = a[k:].mean(axis=0) - a[:k].mean(axis=0) if len(run.samples) >= STRETCH else np.full(a.shape[1], math.nan)
    peaks = a[k:].max(axis=0) - a[:k].max(axis=0)
    rise = mean - run.heat.ambient
    return [
        (float(m), float(l), float(h), float(d), ag.steadiness(r, h - l, d, p))
        for m, l, h, d, p, r in zip(mean, low, high, drift, peaks, rise)
    ]


SURE = 0.02  # this part of the heat, or of the air, may be missing at most


def _state(run, one, settled):
    """`steady` of every part and of the whole, and `converged`: the only place where they are decided."""
    b = one.balance
    if len(run.samples) < STRETCH:  # the numbers stand still, or the rounds ran out before anything could be said
        one.steady = "settled" if settled else "moving"
        for s in one.solids:
            s.peak = s.valley = s.highest
            s.steady = one.steady
    elif any(s.cells for s in one.solids):
        one.steady = max((s.steady for s in one.solids), key=ag.STEADY.index)
        if not settled and one.steady != "moving":
            one.notes.append("The airflow itself was still changing a little when the calculation ended.")  # no-tr (grid_words)
    else:
        one.steady = _no_parts(run)
    if not (b.missing <= SURE and b.air_missing <= SURE):  # also when one is nan
        one.steady = "moving"
        for s in one.solids:
            s.steady = "moving"
    one.converged = one.steady != "moving"


def _no_parts(run):
    """The rule for a case without bodies: the heat through every side, the flow through every opening and the mean
    speed may drift by 1 % of the largest of their kind; swinging by 1 % is settled, by 5 % is a little."""
    k = len(run.samples)
    if k < STRETCH:
        return "moving"
    kinds = [
        [[v["heat"] for v in r.sides.values()] for r in run.samples],
        [[f.flow for f in r.fans] + [v.flow_in - v.flow_out for v in r.vents] for r in run.samples],
        [[float(np.sqrt((r.velocity.astype(float) ** 2).sum(-1).mean()))] for r in run.samples],
    ]
    state = "settled"
    for values in kinds:
        a = np.array(values)
        size = float(np.abs(a).max()) if a.size else 0.0
        if size <= 0.0:
            continue
        drift = float(np.abs(a[k // 2 :].mean(axis=0) - a[: k // 2].mean(axis=0)).max()) / size
        swing = float(np.ptp(a, axis=0).max()) / size
        if not drift < ag.STILL_PART or not swing <= ag.SWING_PART:
            return "moving"
        if swing > ag.STILL_PART:
            state = "swings"
    return state


def _parts_rest(run):
    """True when more rounds would tell nothing new: no body's average drifts any more, and the highest value of one
    that swings widely comes back. That one gets a second stretch first, without the rounds in which it began."""
    if len(run.samples) < STRETCH:
        return False
    if not any(len(b) for b in run.bodies):
        return _no_parts(run) != "moving"
    parts = _per_part(run)
    if any(steady == "moving" for *_x, steady in parts):
        return False
    wide = any(h - l > ag.SWING_PART * abs(m - run.heat.ambient) for m, l, h, _d, steady in parts if steady == "swings")
    return run.taken >= 2 * STRETCH or not wide


def _air_drift(run):
    """How much the flow through the openings (allowed: 1 %) and the mean speed (2 %) differ between the two halves
    of the last stretch, as a part of what is allowed."""
    k = len(run.samples)
    if k < STRETCH:
        return math.inf

    def compare(values, scale):
        v = np.array(values)
        a, b = v[: k // 2].mean(axis=0), v[k // 2 :].mean(axis=0)
        return float((np.abs(a - b) / scale).max()) if v.size else 0.0

    worst = 0.0
    flows = np.array([[f.flow for f in r.fans] + [v.flow_in + v.flow_out for v in r.vents] for r in run.samples])
    if flows.size and flows.max() > 0:
        worst = compare(flows, max(np.abs(flows).max(), 1e-30)) / 0.01
    speeds = [[float(np.sqrt((r.velocity.astype(float) ** 2).sum(-1).mean()))] for r in run.samples]
    if max(speeds)[0] > 0:
        worst = max(worst, compare(speeds, max(speeds)[0]) / 0.02)
    return worst


def _mean(run):
    """One Result that is the mean of many; its solids know how far they swing."""
    import dataclasses

    samples = run.samples
    out = samples[-1]
    for name in ("temperature", "velocity", "pressure", "turbulence"):
        setattr(out, name, np.mean([getattr(r, name) for r in samples], axis=0))

    def mean(items):
        first = items[0]
        for f in dataclasses.fields(first):
            values = [getattr(i, f.name) for i in items]
            if isinstance(values[0], float):
                good = [v for v in values if math.isfinite(v)]
                setattr(first, f.name, float(np.mean(good)) if good else math.nan)
        return first

    out.solids = [mean([r.solids[i] for r in samples]) for i in range(len(out.solids))]
    for s, (middle, low, high, drift, steady) in zip(out.solids, _per_part(run)):
        if s.cells:
            s.highest, s.valley, s.peak, s.swing, s.drift, s.steady = middle, low, high, high - low, drift, steady
    out.fans = [mean([r.fans[i] for r in samples]) for i in range(len(out.fans))]
    out.vents = [mean([r.vents[i] for r in samples]) for i in range(len(out.vents))]
    out.balance = mean([r.balance for r in samples])
    for side in out.sides:
        for key in out.sides[side]:
            out.sides[side][key] = float(np.mean([r.sides[side][key] for r in samples]))
    b = out.balance
    gross = max(_turnover(b, out.solids), 0.5 * sum(abs(v["heat"]) for v in out.sides.values()))
    b.missing = abs(b.made - b.by_air - b.by_sides - b.by_radiation) / gross
    return out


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


def _turnover(balance, solids):
    """W that go through the space, to compare what is missing with."""
    return max(balance.made, sum(max(s.power, 0.0) for s in solids if math.isfinite(s.power)), abs(balance.by_air), 1e-12)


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
    shone, away = heat.rays.leaves() if heat.rays is not None else (np.zeros(n), 0.0)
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
    balance.by_radiation = away  # to the surroundings
    balance.by_sides -= float(shone[heat.known & ~heat.body].sum())  # to walls of the space with their own temperature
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
                    behind = way * flow.vent_drop(o.axis, at)  # a guard or filter on the same hole
                    dp = rho * float(((after - before - (u2 if sucks else 0.0) + behind) * size).sum() / size.sum())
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
                number = o.what.loss if o.what.loss is not None else ag.grille_loss(o.what.free, o.what.hole, mean, flow.nu)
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
        balance.by_sides -= float(r.sum())
        for i, body in enumerate(case.solids):
            if body.held is not None:
                solids[i].power = float(r[run.bodies[i]].sum())
    gross = max(_turnover(balance, solids), 0.5 * sum(abs(v["heat"]) for v in sides.values()))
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
        notes=list(run.grid.notes) + list(run.notes) + (_gap_notes(run.case, run.grid, run.label) if run.moving else []),
        history=[
            {"round": i + 1, "grid": run.number, **{k: float(h.get(k, 0.0)) for k in ("mass", "motion", "heat", "highest")}}
            for i, h in enumerate(run.history)
        ],
    )


def _thick_walls(run):
    """By which part the rises above the room are too small because the first cells at the walls are thick.

    In still air such a cell takes up too much heat. How much was measured with the published cavities
    (air_benchmarks.cavity_warm and cube_warm with thicker and thicker first cells): as a share of the warm layer the
    first cell may be 0.08 (1 % too much), 0.15 (3 to 4 %), 0.25 (9 to 13 %), 0.4 (20 to 22 %). The layer: how far the
    heat would need to go through still air for the whole difference between the wall and the air in front of it.
    Every place counts by the heat that goes through times the degrees it loses there: for a small change of a
    resistance that is what the rise of the heat sources changes by."""
    sp_, heat = run.space, run.heat
    t = heat.t
    whole = float((heat.source * (t - heat.ambient)).sum())
    if not run.moving or run.case.fans or whole <= 0:
        return 0.0
    lost = 0.0
    for a in range(3):
        s, wide = sp_.s[a], sp_.full(a, sp_.w1)
        for way in (1, -1):
            step = way * s
            at = np.flatnonzero(heat.body & ac.shifted(sp_.air, step, False))
            if not len(at):
                continue
            air = at + step
            q = heat.spread[a][at if way > 0 else air] * (t[at] - t[air])
            sign = np.where(q >= 0, 1.0, -1.0)
            first = 0.5 * wide[air] * np.abs(q) / (run.air.conductivity * sp_.area[a][at])
            wall = t[air] + sign * first
            far, x, more = first.copy(), air.copy(), np.ones(len(at), bool)
            for _ in range(LAYER_CELLS):
                x = np.where(more, x + step, x)
                more &= sp_.air[x]
                far = np.where(more, np.maximum(far, sign * (wall - t[x])), far)
            share = 2.0 * first / np.maximum(far, 1e-12)
            lost += float((np.minimum(1.5 * share**2, 0.2) * np.abs(q) * far).sum())
    return lost / whole


def _gap_notes(case, grid, label):
    """One sentence on the air gaps that are too narrow for the grid."""
    shut = [[case.side(ag.SIDES[2 * n + e]).kind == "wall" for e in (0, 1)] for n in range(3)]
    thin = ag.narrow_gaps(grid, label, shut)
    if not thin:
        return []
    cells, wide, _axis = thin[0]
    # no-tr: begin (cooling_core.grid_words reads it)
    return [
        f"A gap of {wide:.2g} mm has only {cells} cell{'s' if cells > 1 else ''} across it ({ag.SURE_GAP} are wanted): up to "
        f"{100 * ag.gap_error(cells):.0f} % too much air can go through it, so the parts beside it may really be warmer."
    ]
    # no-tr: end


def _judge(out, options, room, blown=False, held=()):
    """Says in words whether the numbers can be trusted, and by how much the grid may still move them.
    room: its temperature; blown: a fan moves the air; held: the names of bodies kept at a temperature."""
    rough = out.coarse
    unsure = 0.0
    closed = {name for one, other, _wide in out.touching for name in (one, other)}
    for i, s in enumerate(out.solids):
        if rough is not None and s.cells:
            rise = abs(s.highest - room)
            s.unsure = 0.7 * abs(s.highest - rough.solids[i].highest)
            if s.name not in held:
                s.unsure = max(s.unsure + out.wall_cells * rise, LEAST_DOUBT[out.grid.cells < FEW_CELLS, bool(blown)] * rise)
                if s.steady == "swings":
                    s.unsure += PEAK_DOUBT * rise
            s.vague = s.unsure > max(ag.VAGUE, ag.VAGUE_PART * rise)
            unsure = max(unsure, s.unsure)
    for s in out.solids:
        s.vague = s.vague or (s.name in closed and s.name not in held)  # no finer grid helps: the drawing must change
    b = out.balance
    wide = max((s for s in out.solids if s.steady == out.steady), key=lambda s: s.swing, default=None)
    if not (b.missing <= SURE and b.air_missing <= SURE):
        lost, what = max((b.missing, "heat"), (b.air_missing, "air"))
        share = f"{100 * lost:.0f}"
        words = (tr("Not settled: {share} % of the heat is unaccounted for. Do not rely on the numbers.", share=share) if what == "heat"
                 else tr("Not settled: {share} % of the air is unaccounted for. Do not rely on the numbers.", share=share))
    elif out.steady == "settled":
        words = tr("Settled: the temperatures no longer change from round to round.")
        if wide is not None and wide.swing > 0.05:
            words = f"Settled: the air still moves a little, but the highest temperatures with it by {wide.swing:.1f} degrees at most."  # no-tr (cooling_core.solver_words says it, and leaves out what has degrees)
    elif out.steady == "swings":
        words = tr("Swings a little: the air never comes to rest, but its average does.")
        if any(s.swing > max(ag.STILL, ag.SWING_PART * abs(s.highest - room)) for s in out.solids):
            words = tr("Swings widely: the air never comes to rest, but its average and its highest values stay the same.")
        if wide is not None:
            words += f" {wide.name} is at {wide.highest:.1f} degrees on average and goes up to {wide.peak:.1f}."  # no-tr
    else:
        words = tr("Not settled: the numbers were still moving when the calculation ended. Do not rely on them.")
        if wide is not None and wide.swing > 0:
            words += f" {wide.name} went up and down between {wide.valley:.1f} and {wide.peak:.1f} degrees."  # no-tr
    if out.turbulence is not None and float(np.max(out.turbulence)) > 1.0:
        words += " Part of the air is turbulent; how it takes up heat there is known to about 20 %, up or down."  # no-tr (FAST_AIR)
    if blown and out.solids:
        # air_benchmarks.block_in_channel, slow air and fast; the cause is not known, so it is said
        words += " " + (
            tr("Parts that stand alone in a stream of air, slow or fast, may really be cooler than shown: a measured "
            "heated bar warmed up to about 47 % less.")
        )
    if rough is not None and out.solids:
        words += f" Finer cells could still change the highest temperatures by about {unsure:.1f} degrees."  # no-tr
        vague = [s.name for s in out.solids if s.vague and s.name not in closed]
        if vague:
            words += f" That is too much to judge {', '.join(vague[:3])}{' and others' if len(vague) > 3 else ''}: use a finer grid."  # no-tr
    out.words = words
