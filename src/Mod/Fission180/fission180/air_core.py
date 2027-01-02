# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics Cooling, how the air moves: steady incompressible flow with buoyancy, fans, vents and
a simple turbulence model on a grid of boxes. NumPy and SciPy only; see air_grid_core.py for the
data and air_heat_core.py for the heat and the entry point solve().

The method, from published papers and textbooks (nothing is taken from another program):

* finite volumes on a staggered grid (F. H. Harlow, J. E. Welch, Phys. Fluids 8 (1965) 2182): the
  pressure in the cells, each velocity on the cell faces it goes through;
* convection by quadratic upwind interpolation (B. P. Leonard, Comput. Methods Appl. Mech. Eng. 19
  (1979) 59) for unequal cells, added as a correction to the first-order upwind matrix;
* pressure and velocity by SIMPLEC (J. P. van Doormaal, G. D. Raithby, Numer. Heat Transfer 7
  (1984) 147) with the pressure correction solved by conjugate gradients behind a geometric
  multigrid cycle with line relaxation (A. Brandt, Math. Comput. 31 (1977) 333);
* buoyancy by Boussinesq's approximation;
* turbulence by the LVEL model, made for electronics boxes (D. Agonafer, L. Gan-Li, D. B. Spalding,
  ASME EEP-Vol. 6 (1996)): the turbulent viscosity follows from the distance to the walls and the
  local speed through Spalding's law of the wall (D. B. Spalding, J. Appl. Mech. 28 (1961) 455).

Every cell array here is flat, with one extra layer of cells around the space (two along x), so that
"the cell to the right" is always the same step further on. Units: SI.
"""

import math
from concurrent.futures import ThreadPoolExecutor
from .i18n import tr

try:
    import numpy as np
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    from scipy.sparse.linalg import splu
except ImportError:
    np = sp = None

from . import air_grid_core as ag

AIR, SOLID, OUT, SLIP = 0, 1, 2, 3  # what a cell is; OUT: the room behind an opening
CHUNK = 16384  # cells worked on at a time, so that they stay in the processor's cache


def available():
    """None, or why the solver cannot run here."""
    if np is None:
        return tr("Electronics Cooling needs NumPy and SciPy, which this version of Fission 180 does not have.")
    return None


# -- the space, ready for the solver ---------------------------------------------------------------
class Space:
    """The case on its grid with the extra layer around it."""

    def __init__(self, case, grid, label, openings):
        self.case, self.grid, self.openings = case, grid, openings
        n = grid.shape
        self.n = n
        self.S = (n[0] + 4, n[1] + 2, n[2] + 2)
        self.pad = (2, 1, 1)
        self.s = (self.S[1] * self.S[2], self.S[2], 1)
        self.size = int(np.prod(self.S))
        self.inner = tuple(slice(p, p + m) for p, m in zip(self.pad, n))
        self.w1, self.c1, self.f1 = [], [], []  # widths, centres, upper faces along each axis (m)
        for a in range(3):
            e = grid.edges[a] * 1e-3
            p = self.pad[a]
            w = np.zeros(self.S[a])
            w[p : p + n[a]] = np.diff(e)
            f = np.full(self.S[a], e[-1])
            f[:p] = e[0]
            f[p : p + n[a]] = e[1:]
            c = np.full(self.S[a], e[-1])
            c[:p] = e[0]
            c[p : p + n[a]] = 0.5 * (e[1:] + e[:-1])
            self.w1.append(w)
            self.c1.append(c)
            self.f1.append(f)
        kind = np.full(self.S, SOLID, np.int8)
        kind[self.inner] = np.where(label < 0, AIR, SOLID)
        self.label = np.full(self.S, -2, np.int32)
        self.label[self.inner] = label
        for a in range(3):
            for end in (0, 1):
                side = case.side(ag.SIDES[2 * a + end])
                if side.kind not in ("wall", "open", "slip"):
                    raise ag.BadCase(f"Unknown kind of side: {side.kind!r}.")  # no-tr
                at = list(self.inner)
                at[a] = self.layer(a, end)
                if side.kind == "open":
                    kind[tuple(at)] = OUT
                elif side.kind == "slip":
                    kind[tuple(at)] = SLIP
        for o in openings:
            if o.outside:
                at = list(self.inner)
                at[o.axis] = self.layer(o.axis, 0 if o.outside < 0 else 1)
                part = kind[tuple(at)]
                part[o.faces] = OUT
                kind[tuple(at)] = part
        self.kind3 = kind
        self.kind = kind.ravel()
        self.air = self.kind == AIR
        self.area = [
            np.broadcast_to(self.along((a + 1) % 3, self.w1) * self.along((a + 2) % 3, self.w1), self.S).ravel()
            for a in range(3)
        ]
        self.volume = (self.along(0, self.w1) * self.along(1, self.w1) * self.along(2, self.w1)).ravel()

    def layer(self, axis, end):
        """Index of the extra layer at the low (0) or high (1) end."""
        return self.pad[axis] - 1 if end == 0 else self.pad[axis] + self.n[axis]

    def along(self, axis, lists):
        shape = [1, 1, 1]
        shape[axis] = -1
        return lists[axis].reshape(shape)

    def full(self, axis, lists):
        return np.broadcast_to(self.along(axis, lists), self.S).ravel()

    def zeros(self):
        return np.zeros(self.size)

    def cells(self, flat):
        """The inner cells of a flat array as [i, j, k]."""
        return flat.reshape(self.S)[self.inner]

    def spread(self, inner, fill=0.0):
        out = np.full(self.S, fill, float)
        out[self.inner] = inner
        return out.ravel()

    def opening_faces(self, o):
        """Flat indices of the faces of an opening (a face carries the number of the cell below it)."""
        i = [None, None, None]
        others = [a for a in range(3) if a != o.axis]
        f = np.nonzero(o.faces)
        i[others[0]] = f[0] + self.pad[others[0]]
        i[others[1]] = f[1] + self.pad[others[1]]
        i[o.axis] = np.full(len(f[0]), o.plane - 1 + self.pad[o.axis])
        return np.ravel_multi_index(i, self.S)


def dot(a, b):
    """Sum of a * b. Not a @ b: that starts the BLAS library's own threads, which on a busy computer wait for
    each other longer than the sum takes."""
    return float(np.einsum("i,i->", a, b))


def shifted(a, s, fill=0):
    """a[P + s] for every P (s may be negative)."""
    out = np.full_like(a, fill)
    if s > 0:
        out[:-s] = a[s:]
    else:
        out[-s:] = a[:s]
    return out


# -- a fast solver for the pressure (and the symmetric part of the heat equation) -------------------
class Level:
    """One grid of the multigrid cycle: diag * x - sum(link * neighbour) = b, in single precision.

    up[a][P] ties cell P to its next cell along a, down[a][P] that next cell back to P (the same array
    for a symmetric matrix)."""

    def __init__(self, shape, diag, up, down, widths, kind=np.float32 if np else None):
        self.shape = shape
        self.s = (shape[1] * shape[2], shape[2], 1)
        self.size = len(diag)
        self.dead = diag <= 0
        self.diag = np.where(self.dead, 1.0, diag).astype(kind)
        self.up, self.down = up, down  # double precision, for the next grid
        self.widths = widths
        data = np.zeros((7, self.size), kind)
        data[0] = self.diag
        offsets = [0]
        for a, s in enumerate(self.s):
            data[1 + 2 * a, s:] = -up[a][:-s]
            data[2 + 2 * a, :-s] = -down[a][:-s]
            offsets += [s, -s]
        self.matrix = sp.dia_matrix((data, offsets), shape=(self.size, self.size))
        self.lines = []
        for a in range(3):
            if shape[a] == 1:
                continue
            order = [a] + [b for b in range(3) if b != a]
            back = np.argsort(order)
            # a row of cells with no neighbours beside it (a slot in a closed box) would divide by zero
            d = self.diag.reshape(shape).transpose(order) * np.float32(1.0001)
            c = up[a].reshape(shape).transpose(order).astype(kind)
            low = np.zeros_like(d)  # first down[i-1], then down[i-1] * inv[i-1]
            low[1:] = down[a].reshape(shape).transpose(order)[:-1]
            inv = np.empty_like(d)
            high = c  # up[i] * inv[i]
            inv[0] = 1.0 / d[0]
            for i in range(1, shape[a]):
                low[i] *= inv[i - 1]
                inv[i] = 1.0 / (d[i] - c[i - 1] * low[i])
            high *= inv
            self.lines.append((order, back, low, high, inv))

    def line_solve(self, n, r):
        """The three-point systems along one direction, all lines at once."""
        order, back, low, high, inv = self.lines[n]
        y = r.reshape(self.shape)
        y = y.copy() if order == [0, 1, 2] else np.ascontiguousarray(y.transpose(order))
        t = np.empty(y.shape[1:], y.dtype)
        for i in range(1, len(y)):
            np.multiply(low[i], y[i - 1], out=t)
            y[i] += t
        y[-1] *= inv[-1]
        for i in range(len(y) - 2, -1, -1):
            y[i] *= inv[i]
            np.multiply(high[i], y[i + 1], out=t)
            y[i] += t
        return y.ravel() if order == [0, 1, 2] else y.transpose(back).ravel()


WEAK = 0.1  # links weaker than this part of the strongest direction's wait


class Multigrid:
    """One cycle approximates the inverse of a seven-point matrix whose rows sum to zero or more."""

    def __init__(self, shape, diag, up, down, widths, damping=1.0):
        self.damping = np.float32(damping)
        self.levels = [Level(shape, diag, up, down, widths)]
        self.up = []
        while self.levels[-1].size > 300 and len(self.levels) < 12:
            nxt = self.coarsen(self.levels[-1])
            if nxt is None:
                break
            self.levels.append(nxt)
        last = self.levels[-1]
        full = last.matrix.astype(float).tocsc()
        # a closed space: the level of the pressure is free, so hold it by a hair
        self.bottom = splu(full + sp.diags(1e-6 * full.diagonal(), format="csc"))

    def coarsen(self, lv):
        groups, widths, ratios = [], [], []
        # Long thin cells hang together much more across than along: first only the strong directions are made
        # coarser, until the cells are about as long as wide (U. Trottenberg and others, Multigrid, 2001, 5.1).
        strong = [float(np.minimum(lv.up[a], lv.down[a]).sum()) if lv.shape[a] > 3 else 0.0 for a in range(3)]
        for a in range(3):
            n, w = lv.shape[a], lv.widths[a]
            g = np.arange(n) // 2 if n > 3 and strong[a] >= WEAK * max(strong) else np.arange(n)
            groups.append(g)
            big = np.bincount(g, w)
            widths.append(big)
            # a link between two big cells is longer than the one it is made from
            r = np.zeros(n)
            fine = 0.5 * (w[:-1] + w[1:])
            wide = 0.5 * (big[g[:-1]] + big[g[1:]])
            cross = g[:-1] != g[1:]
            r[:-1][cross] = fine[cross] / np.maximum(wide[cross], 1e-300)
            ratios.append(np.minimum(r, 1.0))
        shape = tuple(int(g[-1]) + 1 for g in groups)
        if shape == lv.shape:
            return None
        gi = (
            groups[0][:, None, None] * (shape[1] * shape[2])
            + groups[1][None, :, None] * shape[2]
            + groups[2][None, None, :]
        ).ravel()
        size = int(np.prod(shape))
        gather = sp.csr_matrix(
            (np.ones(lv.size, np.float32), gi.astype(np.int32), np.arange(lv.size + 1)), shape=(lv.size, size)
        ).T.tocsr()
        ups, downs = [], []
        total = np.where(lv.dead, 0.0, lv.diag.astype(float))
        for a in range(3):
            up, down = lv.up[a], lv.down[a]
            total -= up + shifted(down, -lv.s[a])
            f = [1, 1, 1]
            f[a] = -1
            ratio = np.broadcast_to(ratios[a].reshape(f), lv.shape).ravel()
            if up is down:
                ups.append(np.bincount(gi, up * ratio, size))
                downs.append(ups[-1])
            else:  # what spreads becomes weaker over a longer way, what is carried along does not
                both = np.minimum(up, down)
                keep = both * ratio
                cross = ratio > 0
                ups.append(np.bincount(gi, keep + (up - both) * cross, size))
                downs.append(np.bincount(gi, keep + (down - both) * cross, size))
        diag = np.bincount(gi, np.maximum(total, 0.0), size)
        s = (shape[1] * shape[2], shape[2], 1)
        for a in range(3):
            diag += ups[a] + shifted(downs[a], -s[a])
        self.up.append((gather, gi))
        return Level(shape, diag, ups, downs, widths)

    def cycle(self, b, at=0):
        if at == len(self.levels) - 1:
            return self.bottom.solve(b.astype(float)).astype(np.float32)
        lv = self.levels[at]
        x = self.damping * lv.line_solve(len(lv.lines) - 1, b)
        x = self.smooth(lv, x, b, range(len(lv.lines) - 2, -1, -1))
        gather, gi = self.up[at]
        r = b - lv.matrix @ x
        x += self.cycle(gather @ r, at + 1)[gi]
        return self.smooth(lv, x, b, range(len(lv.lines)))

    def smooth(self, lv, x, b, ways):
        for n in ways:
            r = b - lv.matrix @ x
            x = x + self.damping * lv.line_solve(n, r)
        return x


def solve_symmetric(matvec, b, mg, tol=1e-2, rounds=30, x=None, dead=None):
    """Conjugate gradients behind one multigrid cycle. Returns (x, relative residual, rounds)."""
    x = np.zeros_like(b) if x is None else x
    r = b - matvec(x) if x.any() else b.copy()
    start = math.sqrt(dot(b, b))
    if start == 0.0:
        return np.zeros_like(b), 0.0, 0
    p, rz_old, r_old = None, 1.0, None
    left = math.sqrt(dot(r, r)) / start
    done = 0
    while left > tol and done < rounds:
        z = mg.cycle(r.astype(np.float32)).astype(float)
        if dead is not None:
            z[dead] = 0.0
        rz = dot(r, z)
        p = z if p is None else z + max((rz - dot(z, r_old)) / rz_old, 0.0) * p
        q = matvec(p)
        step = rz / max(dot(p, q), 1e-300)
        x = x + step * p
        r_old, rz_old = r, rz
        r = r - step * q
        left = math.sqrt(dot(r, r)) / start
        done += 1
    return x, left, done


def seven_points(size, s, diag=True):
    """(matrix, up, down, main): an empty seven-point matrix and views to fill it: up[a][P] = entry of row
    P for its next cell along a, down[a][P] = entry of that next cell's row for P."""
    data = np.zeros((7 if diag else 6, size))
    offsets, up, down = [], [], []
    for a in range(3):
        offsets += [s[a], -s[a]]
        up.append(data[2 * a, s[a] :])
        down.append(data[2 * a + 1, : size - s[a]])
    if diag:
        offsets.append(0)
    return sp.dia_matrix((data, offsets), shape=(size, size)), up, down, data[6] if diag else None


def quadratic(xu, xc, xd, xf):
    """Weights (toward the cell downstream, from the cell upstream) of Leonard's quadratic upwind value
    at xf: value = c + g1 * (d - c) + g2 * (c - u)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        g1 = (xf - xu) * (xf - xc) / ((xd - xu) * (xd - xc))
        g2 = (xf - xc) * (xd - xf) / ((xc - xu) * (xd - xu))
    return np.nan_to_num(g1, posinf=0, neginf=0), np.nan_to_num(g2, posinf=0, neginf=0)


def straight(xc, xd, xf):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.nan_to_num((xf - xc) / (xd - xc), posinf=0, neginf=0)


def face_weights(x, xf, s, good, both):
    """The four weights for a direction: x: where each value sits, xf: where the face is (flat arrays),
    good: which values can be used, both: at which faces something may cross."""
    x1, x2, x0 = shifted(x, s), shifted(x, 2 * s), shifted(x, -s)
    g1p, g2p = quadratic(x0, x, x1, xf)
    line = straight(x, x1, xf)
    ok = shifted(good, -s, False)
    g1p, g2p = np.where(ok, g1p, line), np.where(ok, g2p, 0.0)
    g1m, g2m = quadratic(x2, x1, x, xf)
    line = straight(x1, x, xf)
    ok = shifted(good, 2 * s, False)
    g1m, g2m = np.where(ok, g1m, line), np.where(ok, g2m, 0.0)
    return [np.where(both, g, 0.0) for g in (g1p, g2p, g1m, g2m)]


def carry(up, down, q, c, spread, phi, g, a, b, s, order=1.0, calm=0.0):
    """Cells a..b: the matrix entries (first-order upwind + spreading) and the correction q to the
    quadratic value, for the flow c (m3/s) through the upper face along the direction with step s."""
    neg = np.minimum(c, 0.0)
    pos = c - neg
    np.subtract(spread, neg, out=up[a:b])
    np.add(spread, pos, out=down[a:b])
    here, there = phi[a:b], phi[a + s : b + s]
    d0 = there - here
    dm = here - phi[a - s : b - s]
    dp = phi[a + 2 * s : b + 2 * s] - there
    g1p, g2p, g1m, g2m = g
    if calm:
        # where the slopes before and behind differ, less of the correction (the form of G. D. van Albada,
        # B. van Leer, W. W. Roberts, Astron. Astrophys. 108 (1982) 76)
        sq = d0 * d0
        lp = 2.0 * d0 * dm / (sq + dm * dm + 1e-30)
        lm = 2.0 * d0 * dp / (sq + dp * dp + 1e-30)
        lp = np.where(g2p[a:b] > 0, 1.0 - calm + calm * np.maximum(lp, 0.0), 1.0)
        lm = np.where(g2m[a:b] > 0, 1.0 - calm + calm * np.maximum(lm, 0.0), 1.0)
        pos = pos * lp
        neg = neg * lm
    dm *= g2p[a:b]
    dm += g1p[a:b] * d0
    dm *= pos
    dp *= g2m[a:b]
    dp += g1m[a:b] * d0
    dp *= neg
    np.subtract(dm, dp, out=q[a:b])
    if order != 1.0:
        q[a:b] *= order


LEFT = 0.05  # of a round's change in the velocities may be missing when the sweeps end


class Flow:
    """The velocities (m/s, on the upper faces of the cells), the pressure (Pa over density) and one
    round of the iteration."""

    def __init__(self, space, air, laminar=True, threads=1):
        self.space, self.air = space, air
        self.nu = air.viscosity / air.density
        self.density = air.density
        sp_, s, n = space, space.s, space.size
        self.first, self.last = s[0], n - 2 * s[0]
        self.pool = ThreadPoolExecutor(threads) if threads > 1 else None
        self.u = [np.zeros(n) for _ in range(3)]
        self.p = np.zeros(n)
        self.flux = [np.zeros(n) for _ in range(3)]
        self.alpha = 0.8
        self.order = 1.0
        self.calm = 1.0
        self.sweeps = 24  # at most, per round; fewer when LEFT is reached
        self.time_step = None  # s: with buoyancy, a round is no longer than this
        air_, kind = space.air, space.kind
        self.unknown, self.wet = [], []
        for a in range(3):
            next_ = shifted(kind, s[a], SOLID)
            open_ = (air_ & (next_ == AIR)) | (air_ & (next_ == OUT)) | ((kind == OUT) & (next_ == AIR))
            self.unknown.append(open_.copy())
            self.wet.append(open_)
        self.loss = [[] for _ in range(3)]  # per direction: Loss
        self.fans = []
        self.push = [np.zeros(n) for _ in range(3)]  # m2/s2: what a fan adds (pressure over density)
        self._sliding_walls()
        self._openings()
        self.solid_like = np.isin(kind, (SOLID, SLIP))
        self._geometry()
        self.matrix = [seven_points(n, s, diag=False) for _ in range(3)]
        self.inv = [np.zeros(n) for _ in range(3)]
        self.rhs = [np.zeros(n) for _ in range(3)]
        self.speedup = [np.zeros(n) for _ in range(3)]  # face speed per pressure step
        self.q = [[np.zeros(n) for _ in range(3)] for _ in range(3)]
        self.turbulence = None
        self.force = [None] * 3
        self.mg, self.mg_age = None, 0

    def _openings(self):
        """Fans, vents and open sides: on which faces, and what they do to the pressure. A vent may lie on the faces of
        a fan or of another vent (a guard, a filter mat): the same air goes through both, so its loss comes on top."""
        sp_ = self.space
        taken = [np.zeros(sp_.size, bool) for _ in range(3)]
        open_ = [m.copy() for m in self.unknown]  # before a fan with a given flow takes its faces out
        self.places = []  # (opening, faces, sizes m2, way) in the order of Case.fans + Case.vents
        for o in sp_.openings:
            at = sp_.opening_faces(o)
            at = at[open_[o.axis][at]]
            again = taken[o.axis][at]
            if o.fan and len(at) and again.all():
                first = next(p[0].what.name for p in self.places if p[0].axis == o.axis and np.isin(at, p[1]).any())
                raise ag.BadCase(ag.one_hole(first, o.what.name))
            if o.fan:
                at, again = at[~again], again[~again]
            taken[o.axis][at] = True
            size = sp_.area[o.axis][at]
            self.places.append((o, at, size))
            total = float(size.sum())
            if not len(at):
                continue
            stretch = total / (o.area * 1e-6) if o.area > 0 else 1.0  # a circle made of squares
            if o.fan:
                way = 1.0 if o.what.way >= 0 else -1.0
                if o.what.curve is None:
                    self.unknown[o.axis][at] = False
                    self.u[o.axis][at] = way * float(o.what.flow) / total
                else:
                    top = max(float(q) for q, _p in o.what.curve)
                    fan = {"o": o, "at": at, "size": size, "total": total, "way": way, "top": top}
                    fan["draws"] = not (o.outside and way == -o.outside)  # it sucks from inside the space
                    self.fans.append(fan)
                    self.u[o.axis][at] = way * 0.5 * top / total
            else:
                v = o.what
                number = float(v.loss if v.loss is not None else ag.grille_loss(v.free)) * stretch**2
                drag = float(v.resistance) * stretch / self.density
                fine = (v.free, v.hole, stretch) if v.loss is None and v.hole else None
                # air from outside is sped up once, by whatever lies there first
                for some, outside in ((~again, o.outside), (again, 0)):
                    if some.any():
                        self.loss[o.axis].append((at[some], size[some], number, drag, outside, fine))
        for a in range(3):
            for end in (0, 1):
                if sp_.case.side(ag.SIDES[2 * a + end]).kind != "open":
                    continue
                at = np.full(sp_.S, False)
                spot = [slice(None)] * 3
                spot[a] = sp_.layer(a, 0) if end == 0 else sp_.layer(a, 1) - 1
                at[tuple(spot)] = True
                at = np.flatnonzero(at.ravel() & self.unknown[a] & ~taken[a])
                if len(at):
                    self.loss[a].append((at, sp_.area[a][at], 0.0, 0.0, -1 if end == 0 else 1, None))

    def vent_drop(self, axis, at):
        """m2/s2: what the vents on these faces take from the pressure (over density), against the +axis direction."""
        out = np.zeros(self.space.size)
        for where, _size, number, drag, _outside, fine in self.loss[axis]:
            v = self.u[axis][where]
            if fine:
                number = ag.grille_loss(fine[0], fine[1], v * fine[2], self.nu) * fine[2] ** 2
            out[where] += (0.5 * number * np.abs(v) + drag) * v
        return out[at]

    def fan_flow(self, fan):
        """m3/s through a fan, in its direction."""
        return fan["way"] * dot(self.u[fan["o"].axis][fan["at"]], fan["size"])

    def _sliding_walls(self):
        sp_ = self.space
        for a in range(3):
            for end in (0, 1):
                side = sp_.case.side(ag.SIDES[2 * a + end])
                if side.kind == "wall" and any(side.velocity):
                    at = [slice(None)] * 3
                    at[a] = sp_.layer(a, end)
                    for b in range(3):
                        if b != a:
                            self.u[b].reshape(sp_.S)[tuple(at)] = side.velocity[b]
                            m = self.wet[b].reshape(sp_.S)[tuple(at)]
                            self.u[b].reshape(sp_.S)[tuple(at)][m] = 0.0

    def _geometry(self):
        sp_, s = self.space, self.space.s
        w = [sp_.full(a, sp_.w1) for a in range(3)]
        c = [sp_.full(a, sp_.c1) for a in range(3)]
        f = [sp_.full(a, sp_.f1) for a in range(3)]
        self.w = w
        kind = sp_.kind
        hard = kind == SOLID
        slip = kind == SLIP
        out = kind == OUT
        self.gf, self.gw, self.g = ([[None] * 3 for _ in range(3)] for _ in range(3))
        for d in range(3):
            wd1 = shifted(w[d], s[d])
            valid = self.wet[d] | ~(out | shifted(out, s[d], True))  # a value that means something: open or a wall
            for e in range(3):
                t = 3 - d - e if d != e else None
                if d == e:
                    # the face of the control volume is the middle of the next cell
                    good = shifted(kind, s[d], SOLID) == AIR
                    with np.errstate(divide="ignore", invalid="ignore"):
                        self.gf[d][e] = np.where(good, sp_.area[d] / np.where(wd1 > 0, wd1, 1.0), 0.0)
                    self.gw[d][e] = None
                    self.g[d][e] = face_weights(f[d], shifted(c[d], s[d]), s[d], self.wet[d], good)
                    continue
                fluid, wall = np.zeros(sp_.size), np.zeros(sp_.size)
                for h in (0, s[d]):  # the halves in this cell and in the next one along d
                    width = 0.5 * (shifted(w[d], h) if h else w[d]) * w[t]
                    here = shifted(kind, h, SOLID) if h else kind
                    there = shifted(kind, h + s[e], SOLID)
                    mid = 0.5 * (w[e] + shifted(w[e], s[e]))
                    both = (here == AIR) & (there == AIR)
                    fluid += np.where(both, width / np.where(mid > 0, mid, 1.0), 0.0)
                    a = (here == AIR) & (there == SOLID)
                    b = (here == SOLID) & (there == AIR)
                    wall += np.where(a, width / np.where(w[e] > 0, 0.5 * w[e], 1.0), 0.0)
                    we = shifted(w[e], s[e])
                    wall += np.where(b, width / np.where(we > 0, 0.5 * we, 1.0), 0.0)
                self.gf[d][e], self.gw[d][e] = fluid, wall
                cross = self.wet[d] | shifted(self.wet[d], s[e], False)
                cross &= valid & shifted(valid, s[e], False)
                self.g[d][e] = face_weights(c[e], f[e], s[e], self.wet[d], cross)
        self.half = [(0.5 * w[d], 0.5 * shifted(w[d], s[d])) for d in range(3)]

    # -- one round ----------------------------------------------------------------------------------
    def fluxes(self):
        for a in range(3):
            np.multiply(self.space.area[a], self.u[a], out=self.flux[a])

    def _momentum(self, d):
        """The matrix for the velocity along d, a few sweeps on it. Returns (change, size) for the report."""
        s = self.space.s
        sd = s[d]
        _m, up, down, _ = self.matrix[d]
        phi, q = self.u[d], self.q[d]
        for a in range(self.first, self.last, CHUNK):
            b = min(a + CHUNK, self.last)
            for e in range(3):
                fe = self.flux[e]
                c = fe[a:b] + fe[a + sd : b + sd]
                c *= 0.5
                if e == d:
                    # in the room behind an opening nothing more happens to the air
                    c *= self.inside[d][a:b]
                carry(up[e], down[e], q[e], c, self.visc[d][e][a:b], phi, self.g[d][e], a, b, s[e], self.order, self.calm)
        inv, rhs = self.inv[d], self.rhs[d]
        area, p, force, push = self.space.area[d], self.p, self.force[d], self.push[d]
        alpha = self.alpha
        for a in range(self.first, self.last, CHUNK):
            b = min(a + CHUNK, self.last)
            dia = np.zeros(b - a)
            r = np.zeros(b - a)
            for e in range(3):
                se = s[e]
                dia += up[e][a:b]
                dia += down[e][a - se : b - se]
                r += q[e][a - se : b - se]
                r -= q[e][a:b]
            g = p[a:b] - p[a + sd : b + sd]
            g += push[a:b]
            if force is not None:
                g += force[a:b]
            g *= area[a:b]
            r += g
            if self.time_step:
                slow = area[a:b] * (self.half[d][0][a:b] + self.half[d][1][a:b])
                slow /= self.time_step
                dia += slow
                r += slow * phi[a:b]
            inv[a:b] = dia
            rhs[a:b] = r
        for at, size, number, drag, outside, fine in self.loss[d]:
            v = phi[at]
            if fine:
                number = ag.grille_loss(fine[0], fine[1], v * fine[2], self.nu) * fine[2] ** 2
            # air at rest outside is sped up on its way in: its pressure drops by rho v^2 / 2
            whole = number + (v * outside < 0) if outside else number
            fast = np.abs(v) * size
            inv[at] += whole * fast + drag * size
            rhs[at] += 0.5 * whole * fast * v
        for fan in self.fans:
            if fan["o"].axis == d:
                at, size, way = fan["at"], fan["size"], fan["way"]
                flow = self.fan_flow(fan)
                pressure, slope = ag.fan_pressure(fan["o"].what.curve, flow)
                pressure /= self.density
                stiff = max(-slope, 0.0) * fan["total"] / self.density * size
                # the blades push the air through evenly: a face that runs ahead of the mean is held back
                mean = way * flow / fan["total"]
                even = 5.0 * max(abs(mean), 0.05) * size
                inv[at] += stiff + even
                rhs[at] += stiff * phi[at] + even * mean + way * pressure * size
                if fan["draws"]:
                    rhs[at] += way * 0.5 * mean**2 * size
        un = self.unknown[d]
        m = self.matrix[d][0]
        near = m @ self.unknown_f[d]
        with np.errstate(divide="ignore", invalid="ignore"):
            # how far this round is from satisfied
            lack = (rhs + m @ phi - inv * phi)[un]
            size = float(np.abs(inv[un] * phi[un]).sum())
            self.lack[d] = (float(np.abs(lack).sum()), size)
            dia = inv / alpha
            rhs += (dia - inv) * phi
            inv[:] = np.where(un, 1.0 / dia, 0.0)
            self.speedup[d][:] = np.where(un, area / (dia - near), 0.0)
            keep = np.where(un, 0.0, phi)
        # Every sweep leaves up to `alpha` of the error. With too few of them (4 were tried) eddies behind a step
        # or a block never come to rest, though the air there stands still.
        x = phi
        for n in range(1, self.sweeps + 1):
            before = x
            x = m @ x
            x += rhs
            x *= inv
            x += keep
            if n % 4 == 0:
                step, way = x - before, x - phi
                if dot(step, step) <= (LEFT * (1 - alpha)) ** 2 * dot(way, way):
                    break
        self.u[d] = x

    def spread(self):
        """Viscosity times area over distance (m3/s) for every pair of neighbouring velocities."""
        s = self.space.s
        self.visc = [[None] * 3 for _ in range(3)]
        t = self.turbulence
        for d in range(3):
            for e in range(3):
                g, w = self.gf[d][e], self.gw[d][e]
                if t is None:
                    self.visc[d][e] = self.nu * (g + w) if w is not None else self.nu * g
                elif d == e:
                    self.visc[d][e] = (self.nu + shifted(t.nut, s[d])) * g
                else:
                    corner = t.nut + shifted(t.nut, s[d])
                    corner += shifted(corner, s[e])
                    corner *= 0.25
                    corner += self.nu
                    corner *= g
                    part = t.wall[e] + shifted(t.wall[e], s[d])
                    part += shifted(part, s[e])
                    part /= self.air_cells[d][e]
                    part *= self.nu * w
                    corner += part
                    self.visc[d][e] = corner

    def prepare(self):
        s = self.space.s
        out = self.space.kind == OUT
        self.inside = [(~(out | shifted(out, s[d], False))).astype(float) for d in range(3)]
        for d in range(3):
            # the middle of the next cell lies in the room when that cell is OUT
            self.inside[d] = (shifted(self.space.kind, s[d], SOLID) == AIR).astype(float)
        self.unknown_f = [u.astype(float) for u in self.unknown]
        self.lack = [(0.0, 1.0)] * 3
        n = self.space.size
        rows, cols = [], []
        for d in range(3):
            at = np.flatnonzero(self.unknown[d] & self.space.air & shifted(self.space.air, s[d], False))
            rows.append(at)
            cols.append(at + s[d])
        rows, cols = np.concatenate(rows), np.concatenate(cols)
        graph = sp.coo_matrix((np.ones(len(rows), np.int8), (rows, cols)), shape=(n, n)).tocsr()
        _count, lab = connected_components(graph, directed=False)
        lab = np.where(self.space.air, lab + 1, 0)
        _u, self.region = np.unique(np.append(lab, 0), return_inverse=True)
        self.region = self.region[:-1]
        count = int(self.region.max())
        self.regions = count
        vents = np.zeros(count + 1, bool)
        for d in range(3):
            u = self.unknown[d]
            nxt = shifted(self.space.kind, s[d], SOLID)
            vents[self.region[u & (nxt == OUT)]] = True
            vents[shifted(self.region, s[d])[u & (self.space.kind == OUT)]] = True
        self.closed = ~vents  # regions whose pressure is only known up to a number
        self.closed[0] = False
        self.region_size = np.bincount(self.region, minlength=count + 1).astype(float)
        # a fan that always moves the same air needs a way for it to come from and go to
        net = np.zeros(n)
        for o, at, size in self.places:
            if o.fan and o.what.curve is None and len(at):
                f = self.u[o.axis][at] * size
                net[at] -= f
                net[at + s[o.axis]] += f
        sums = np.abs(np.bincount(self.region, net, minlength=count + 1)) * self.closed
        gross = np.bincount(self.region, np.abs(net), minlength=count + 1)
        if (sums > 1e-6 * np.maximum(gross, 1e-30)).any():
            names = ", ".join(o.what.name for o, at, _ in self.places if o.fan and o.what.curve is None and len(at))
            raise ag.BadCase(
                tr("The air moved by {fans} has nowhere to come from or to go to: "
                   "a fan needs a second opening (a vent or an open side).", fans=names)
            )

    def level_out(self, b):
        """Takes the mean of b out of every closed region (what a closed space cannot take in)."""
        if self.closed.any():
            mean = np.bincount(self.region, b, minlength=len(self.closed)) / np.maximum(self.region_size, 1)
            mean[~self.closed] = 0.0
            b -= mean[self.region]
        return b

    def _pressure(self, tol):
        sp_, s, n = self.space, self.space.s, self.space.size
        self.fluxes()
        div = np.zeros(n)
        for d in range(3):
            div -= self.flux[d]
            div[s[d] :] += self.flux[d][: -s[d]]
        div *= sp_.air
        self.level_out(div)
        m, up, down, main = self.pmatrix
        main[:] = 0.0
        link = []
        for d in range(3):
            c = sp_.area[d] * self.speedup[d]
            main += c
            main[s[d] :] += c[: -s[d]]
            ends = c * (sp_.air & shifted(sp_.air, s[d], False))
            up[d][:] = -ends[: n - s[d]]
            down[d][:] = up[d]
            link.append(ends)
        main[~sp_.air] = 0.0
        diagonal = main.copy()  # 0 where nothing is to be solved, as the Multigrid wants it
        main[main <= 0] = 1.0
        x, left, rounds = None, 2.0, 0
        # The helper grids serve several rounds. When the flow has changed too much since (the first rounds), the
        # answer they give can be worse than none: then with fresh ones.
        if self.mg is not None and self.mg_age < self.mg_keep:
            x, left, rounds = solve_symmetric(lambda v: m @ v, div, self.mg, tol, 6, dead=~sp_.air)
            self.mg_age += 1
        if left > tol:
            self.mg = Multigrid(sp_.S, diagonal, link, link, sp_.w1)
            self.mg_age = 1
            # Conjugate gradients come nearer to the answer with every step, also while the residual still grows:
            # what has been found so far is always kept.
            x, left, more = solve_symmetric(lambda v: m @ v, div, self.mg, tol, 30, x=x, dead=~sp_.air)
            rounds += more
        self.p_rounds = rounds
        self.level_out(x)
        for d in range(3):
            step = x[: n - s[d]] - x[s[d] :]
            step *= self.speedup[d][: n - s[d]]
            self.u[d][: n - s[d]] += step
        self.p += x
        return float(np.abs(div).sum())

    def round(self, tol=0.05):
        if not hasattr(self, "inside"):
            self.prepare()
            self.spread()
            self.pmatrix = seven_points(self.space.size, self.space.s)
            self.mg_keep = 5
        self.fluxes()
        if self.pool:
            list(self.pool.map(self._momentum, range(3)))
        else:
            for d in range(3):
                self._momentum(d)
        mass = self._pressure(tol)
        lack = sum(a for a, _ in self.lack) / max(sum(b for _, b in self.lack), 1e-300)
        through = sum(float((self.space.area[d] * np.abs(self.u[d])).sum()) for d in range(3)) / 3
        return {"motion": lack, "mass": mass / max(through, 1e-300)}

    # -- turbulence -----------------------------------------------------------------------------------
    def wall_distance(self):
        """(distance to the nearest wall, width of the gap) per cell in m, from one Poisson equation with 0
        on the walls (D. B. Spalding 1994, as LVEL uses it): exact between two plates."""
        sp_, s, n = self.space, self.space.s, self.space.size
        m, up, down, main = seven_points(n, s)
        link, ends = [], []
        for d in range(3):
            w = self.w[d]
            next_ = shifted(sp_.kind, s[d], SOLID)
            half0, half1 = 0.5 * w, 0.5 * shifted(w, s[d])
            both = sp_.air & (next_ == AIR)
            wall0 = sp_.air & (next_ == SOLID)
            wall1 = (sp_.kind == SOLID) & (next_ == AIR)
            way = np.where(both, half0 + half1, np.where(wall0, half0, half1))
            c = np.where(both | wall0 | wall1, sp_.area[d] / np.where(way > 0, way, 1.0), 0.0)
            main += np.where(both | wall0, c, 0.0)
            main[s[d] :] += np.where(both | wall1, c, 0.0)[: -s[d]]
            link.append(np.where(both, c, 0.0))
            ends.append(c)
            up[d][:] = -link[-1][: n - s[d]]
            down[d][:] = up[d]
        main[~sp_.air] = 0.0
        mg = Multigrid(sp_.S, main, link, link, sp_.w1)
        main[main <= 0] = 1.0
        b = np.where(sp_.air, sp_.volume, 0.0)
        x, _left, _n = solve_symmetric(lambda v: m @ v, b, mg, 1e-4, 60, dead=~sp_.air)
        x = np.maximum(x, 0.0)
        steep = np.zeros(n)
        for d in range(3):
            q = np.where(sp_.area[d] > 0, ends[d] / np.maximum(sp_.area[d], 1e-300), 0.0) * (x - shifted(x, s[d]))
            steep += (0.5 * (q + shifted(q, -s[d]))) ** 2
        whole = np.sqrt(steep + 2 * x)
        return np.where(sp_.air, whole - np.sqrt(steep), 0.0), np.where(sp_.air, 2 * whole, 0.0)


# -- turbulence: LVEL ------------------------------------------------------------------------------
KAPPA, E_WALL, PRANDTL_T = 0.417, 8.6, 0.9


class WallLaw:
    """Spalding's law of the wall as tables over Re = u+ y+ = speed * distance / viscosity."""

    def __init__(self, prandtl):
        up = np.concatenate([np.linspace(0, 1, 50)[1:], np.linspace(1, 40, 1500)[1:]])
        k = KAPPA * up
        # the series keeps its digits where the difference of large numbers would lose them
        tail = np.exp(k) - 1 - k - k**2 / 2 - k**3 / 6
        small = k < 0.3
        tail[small] = k[small] ** 4 / 24 + k[small] ** 5 / 120 + k[small] ** 6 / 720
        yp = up + (np.where(small, k**5 / 120 + k**6 / 720, tail - k**4 / 24)) / E_WALL
        more = KAPPA / E_WALL * tail  # turbulent over plain viscosity
        self.re = up * yp
        self.more = more
        self.wall = yp / up
        slope = (1.0 + more) / (1.0 / prandtl + more / PRANDTL_T)
        tp = np.concatenate([[prandtl * up[0]], prandtl * up[0] + np.cumsum(0.5 * (slope[1:] + slope[:-1]) * np.diff(up))])
        self.heat = prandtl * yp / tp
        self.x = np.log(self.re)

    def __call__(self, re, table):
        return np.interp(np.log(np.maximum(re, 1e-12)), self.x, table)


class Turbulence:
    """LVEL (Agonafer, Gan-Li, Spalding 1996). With `auto` the turbulent part is faded out where the air
    is too slow for it: LVEL alone makes every flow turbulent, also the slow air between fins. The measure
    is the largest speed * wall distance / viscosity within half the gap around a cell; between two plates
    the fading ends at about Re = 2700 (on the hydraulic diameter) and turbulence is complete at 6700, in a
    square duct at 1250 and 3100. This fading is Fission 180's own addition to the model."""

    LOW, HIGH = 1000.0, 2500.0

    def __init__(self, flow, prandtl, auto=True):
        self.flow, self.auto = flow, auto
        sp_ = flow.space
        self.law = WallLaw(prandtl)
        self.far, self.gap = flow.wall_distance()
        # Towards the middle of a channel the eddies stop growing: LVEL's viscosity there times the factor of
        # H. Reichardt, Z. angew. Math. Mech. 31 (1951) 208, 1 at the wall and 1/6 in the middle. Without
        # it the friction in a channel comes out 40 % too high.
        eta = 1.0 - np.minimum(2.0 * self.far / np.maximum(self.gap, 1e-30), 1.0)
        self.middle = (1.0 + eta) * (1.0 + 2.0 * eta**2) / 6.0
        n = sp_.size
        self.nut = np.zeros(n)
        self.wall = [np.zeros(n) for _ in range(3)]
        self.heat = [np.zeros(n) for _ in range(3)]
        for w in self.wall + self.heat:
            w[sp_.air] = 1.0
        self.part = np.zeros(n)
        small = np.minimum(np.minimum(flow.w[0], flow.w[1]), flow.w[2])
        cells = np.where(sp_.air, 0.5 * self.gap / np.where(small > 0, small, 1.0), 0.0)
        self.reach = [3, 7, 15, 31]
        self.which = np.clip(np.ceil(np.log2(np.maximum(cells, 1.0))).astype(int), 0, 3)
        air = sp_.air.astype(float)
        flow.air_cells = [[None] * 3 for _ in range(3)]
        for d in range(3):
            for e in range(3):
                if d != e:
                    c = air + shifted(air, sp_.s[d])
                    flow.air_cells[d][e] = np.maximum(c + shifted(c, sp_.s[e]), 1.0)

    def update(self, relax=0.5):
        from scipy import ndimage

        flow, sp_ = self.flow, self.flow.space
        u2 = [(0.5 * (flow.u[d] + shifted(flow.u[d], -sp_.s[d]))) ** 2 for d in range(3)]
        speed = np.sqrt(u2[0] + u2[1] + u2[2]) * sp_.air
        re = speed * self.far / flow.nu
        part = 1.0
        if self.auto:
            most = np.zeros(sp_.size)
            r3 = re.reshape(sp_.S)
            for i, size in enumerate(self.reach):
                here = self.which == i
                if here.any():
                    most[here] = ndimage.maximum_filter(r3, size=size, mode="constant").ravel()[here]
            x = np.clip((most - self.LOW) / (self.HIGH - self.LOW), 0.0, 1.0)
            part = x * x * (3 - 2 * x)
        new = np.where(sp_.air, flow.nu * self.law(re, self.law.more) * self.middle * part, 0.0)
        self.nut += relax * (new - self.nut)
        self.part = np.where(sp_.air, part, 0.0)
        for e in range(3):
            along = np.sqrt(sum(u2[d] for d in range(3) if d != e))
            r = along * 0.5 * flow.w[e] / flow.nu
            for store, table in ((self.wall, self.law.wall), (self.heat, self.law.heat)):
                f = np.where(sp_.air, 1.0 + part * (self.law(r, table) - 1.0), 0.0)
                store[e] += relax * (f - store[e])
        flow.spread()
