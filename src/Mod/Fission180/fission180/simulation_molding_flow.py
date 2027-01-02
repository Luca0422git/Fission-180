# SPDX-License-Identifier: LGPL-2.1-or-later
"""How melt fills a mold, estimated: the numbers (numpy and scipy, no FreeCAD, no Qt). What they
mean in words, the plastics and the rules are in simulation_molding_core.py. Spec:
docs/fission180/dev/briefs/track-h4-molding.md.

The part is a mesh of tetrahedra (only their corners are used). Three steps:

1. Channel: ∇²φ = -1 in the part, φ = 0 on its walls, with quadratic elements. φ is the profile of a
   slow melt pushed by a slope of 1 with a viscosity of 1, so its mean is how easily melt gets through:
   h²/12 between two plates, R²/8 in a round bar. Quadratic elements have both profiles exactly, even one
   element across the wall.
2. Fill: ∇·(φ̄/η ∇p) = 0 in what is filled, p = 0 at the front. Every corner owns a quarter of each
   element around it; the melt that arrives fills these pieces of volume, and none is lost.
3. What the times say: weld lines, last places to fill, cooling time, clamp force.

Units: mm, s, MPa (viscosity MPa s), °C; heat spreads in mm2/s."""

import math
from .i18n import tr

EDGES = ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))
FACES = ((1, 2, 3), (0, 3, 2), (0, 1, 3), (0, 2, 1))  # (opposite corner 0, 1, 2, 3)

# The machine goes from a set speed to a set pressure when this share is filled (a usual setting)
SWITCH_OVER = 0.99
FULL = 0.9995  # share of the volume that counts as everything
STALLED = 0.002  # less than this share of the set flow: the melt has stopped
LONGEST = 12.0  # times the injection time a slowed-down melt is followed
STEP_SHARE = 0.02  # at most so much of the part's volume in one step
FRONT_SHARE = 0.5  # about so many of the pieces at the front fill in one step
ROUNDS = 6  # at most so many solves for the thickness of the melt in one step
SETTLED = 0.02  # the pressures change by less than this share of the highest: enough
SLOWED = 3.0  # a place so many times slower than without cold layers counts as slower (_layer)
AROUND = 2  # so many elements around count for how fast the melt goes by (_layer)
SLOWEST = 1e-3  # of the usual speed: slower melt is as thick as at this speed
CLOSED = 1e-7  # a channel that has set lets so much through (the numbers need some)


class Cancelled(Exception):
    """The person stopped it."""


class FlowError(ValueError):
    """The estimate cannot be made; the message is for the person."""

    whole = True  # (it says all there is to say)


def _go_on(cancelled):
    if cancelled is not None and cancelled():
        raise Cancelled()


# -- the melt ----------------------------------------------------------------------------------------
class Melt:
    """What melt does in a channel between cold walls: a table made once.

    In a channel whose wall stress is τ the mean speed is that of a plain liquid with the
    viscosity τ / γ, where γ ("apparent rate") = (d+2) ∫ r^d γ(τ r, T) dr over r = 0 (middle) to 1
    (wall), d = 1 between plates and 2 in a round bar. This is exact for any melt that thins with the shear
    rate (Rabinowitsch), and for one that is colder near the wall.

    viscosity(rate 1/s): MPa s at the melt temperature. Colder melt (cold: Cold) is thicker by
    cold.thicker(temperature), as a longer time does the same as a higher temperature (its curve moves
    along lines of the same stress, which the Cross-WLF law does exactly), and stands still below the
    no-flow temperature. Without `cold` it is as hot at the wall as in the middle.

    softens (MPa, or None): shearing heats the melt by the pressure it has lost since the gate, over its
    density x specific heat, and that makes it thinner: the slope of the pressure falls to
    exp(-pressure lost / softens) of what it would be (Fill._soft_now)."""

    ACROSS = 160
    STRESSES = 700
    LAYERS = 64

    def __init__(self, viscosity, cold=None, softens=None, slowest=1e-6, fastest=1e8):
        import numpy as np

        self.softens = softens

        rate = np.geomspace(slowest, fastest, 4000)
        eta = np.asarray(viscosity(rate), dtype=float)
        if not (np.isfinite(eta).all() and (eta > 0).all()):
            raise FlowError(tr("This plastic's viscosity is not a number at this temperature."))
        log_stress, log_rate = np.log(eta * rate), np.log(rate)
        if not (np.diff(log_stress) > 0).all():
            raise FlowError(tr("This plastic's viscosity numbers do not fit together."))
        x = np.log(viscosity(np.array([1e2, 1e4])))
        self.thins = float(np.clip(1.0 + (x[1] - x[0]) / math.log(1e2), 0.05, 1.0))
        self.cold = cold
        # (close together near the wall, where the melt shears and cools)
        edge = np.linspace(0.0, 1.0, self.ACROSS + 1) ** 2
        y, width = 0.5 * (edge[1:] + edge[:-1]), np.diff(edge)
        r = 1.0 - y
        self.layers = np.zeros(1) if cold is None else np.linspace(0.0, cold.closed, self.LAYERS)
        flows = np.ones((len(y), len(self.layers)))  # what flows at 1 / the viscosity when hot
        self.skins = np.zeros(len(self.layers))
        for k, b in enumerate(self.layers):
            if cold is None or b <= 0.0:
                continue
            warm = cold.warmth(y, b)
            solid = warm <= cold.share
            self.skins[k] = width[solid].sum()
            hot = cold.mold + warm * (cold.melt - cold.mold)
            flows[:, k] = np.where(solid, 0.0, 1.0 / np.maximum(cold.thicker(hot), 1.0))
        self.start = log_stress[0]
        self.step = (log_stress[-1] - log_stress[0]) / (self.STRESSES - 1)
        rows = self.start + self.step * np.arange(self.STRESSES)
        at = rows[:, None] + np.log(r)[None, :]
        slope = (log_rate[1] - log_rate[0]) / (log_stress[1] - log_stress[0])
        rates = np.interp(at, log_stress, log_rate)
        rates = np.exp(
            np.where(at < log_stress[0], log_rate[0] + slope * (at - log_stress[0]), rates)
        )
        self.tables, self.backs = [], []
        for d in (1, 2):
            table = (d + 2.0) * (rates * (r**d * width)[None, :]) @ flows
            still = table[:, :1] * CLOSED
            table = np.log(np.maximum(table, still)).T  # (a row per layer)
            self.tables.append(table)
        low = min(float(t.min()) for t in self.tables)
        high = max(float(t.max()) for t in self.tables)
        self.first, self.pace = low, (high - low) / (2 * self.STRESSES - 1)
        wanted = low + self.pace * np.arange(2 * self.STRESSES)
        for table in self.tables:
            back = []
            for row in table:
                line = np.interp(wanted, row, rows)
                end = (rows[-1] - rows[-2]) / (row[-1] - row[-2])
                begin = (rows[1] - rows[0]) / (row[1] - row[0])
                line = np.where(wanted > row[-1], rows[-1] + end * (wanted - row[-1]), line)
                back.append(np.where(wanted < row[0], rows[0] + begin * (wanted - row[0]), line))
            self.backs.append(np.array(back))
        self.log_stress, self.log_rate = log_stress, log_rate

    def _read(self, tables, first, step, value, d, layer):
        """exp of the tables at log(value), between plates and bar as d says, at a cold layer."""
        import numpy as np

        x = (np.log(np.maximum(value, 1e-300)) - first) / step
        k = np.clip(x.astype(np.int64), 0, tables[0].shape[1] - 2)
        x = x - k
        share = np.clip(np.asarray(d) - 1.0, 0.0, 1.0)
        if len(self.layers) > 1:
            z = np.clip(np.asarray(layer) / self.layers[-1], 0.0, 1.0) * (len(self.layers) - 1)
            j = np.clip(z.astype(np.int64), 0, len(self.layers) - 2)
            z = z - j
            rows = ((j, 1.0 - z), (j + 1, z))
        else:
            rows = ((np.zeros(len(k), dtype=np.int64), 1.0),)
        out = 0.0
        for table, part in zip(tables, (1.0 - share, share)):
            for row, weight in rows:
                out = out + part * weight * (table[row, k] * (1.0 - x) + table[row, k + 1] * x)
        return np.exp(out)

    def apparent(self, stress, d, layer=0.0):
        """The apparent rate (1/s) at a wall stress (MPa); d: 1 (plates) to 2 (bar); layer: Cold's."""
        import numpy as np

        stress = np.atleast_1d(np.asarray(stress, dtype=float))
        return self._read(self.tables, self.start, self.step, stress, d, layer)

    def stress(self, apparent, d, layer=0.0):
        """The wall stress (MPa) at an apparent rate (1/s)."""
        import numpy as np

        apparent = np.atleast_1d(np.asarray(apparent, dtype=float))
        return self._read(self.backs, self.first, self.pace, apparent, d, layer)

    def softened(self, needs):
        """The MPa a way needs that would need `needs` without that heat (added up along it)."""
        if self.softens is None:
            return needs
        return self.softens * math.log(1.0 + needs / self.softens)

    def skin(self, layer):
        """The share of the way from the wall to the middle that has set at a cold layer."""
        import numpy as np

        return np.interp(layer, self.layers, self.skins)


class Cold:
    """How the walls cool the melt. The cold layer at a wall is the thinner of two from the textbook:
    a melt that stands still cools like a thick body put against a cold wall (√(π a t), growing with
    the time); in one that flows past, the heat it brings stops that (Lévêque: it grows with the third
    root of the way from the gate). "Layer" is in shares of half the wall (or a bar's radius).

    noflow: °C below which it stands still; spread: thermal diffusivity (mm2/s); thicker(°C): how
    many times as viscous as at the melt temperature."""

    def __init__(self, melt, mold, noflow, spread, thicker):
        self.melt, self.mold, self.noflow = float(melt), float(mold), float(noflow)
        self.spread, self.thicker = float(spread), thicker
        self.share = (self.noflow - self.mold) / (self.melt - self.mold)
        if not 0.0 < self.share < 1.0:
            raise FlowError(
                tr("The melt has to be hotter than the temperature at which this plastic stops flowing "
                "({temperature} °C), and the mold colder.", temperature="%.0f" % self.noflow)
            )
        low, high = 0.0, 100.0  # the layer at which the middle stands still too
        for _k in range(60):
            closed = 0.5 * (low + high)
            if self.warmth(1.0, closed) > self.share:
                low = closed
            else:
                high = closed
        self.closed = closed

    def warmth(self, y, layer):
        """0 (as cold as the mold) to 1 (as hot as the melt) at y from the wall (0) to the middle
        (1), cooled from both sides."""
        import numpy as np
        from scipy.special import erf

        a = 0.5 * math.sqrt(math.pi) / max(layer, 1e-9)
        return erf(a * np.asarray(y)) * erf(a * (2.0 - np.asarray(y)))

    def layer(self, seconds, way, rate, half):
        """The cold layer where the melt has been for so long, so far (mm) from the gate, sheared at
        the wall at this rate (1/s), in a wall 2 x half (mm) thick."""
        import numpy as np

        still = np.sqrt(math.pi * self.spread * np.maximum(seconds, 0.0))
        past = 0.8930 * np.cbrt(9.0 * self.spread * way / np.maximum(rate, 1e-12))
        return np.minimum(np.minimum(still, past) / half, self.closed)


# -- the channel -------------------------------------------------------------------------------------
class Cavity:
    """The part as a channel for melt. points: (n, 3) mm; tets: (m, 4) rows of points.

    Per element: volumes, ease (φ̄, mm2: mean speed = ease / viscosity x slope of the pressure),
    length (mm: wall stress = length x slope), d (1 between plates, 2 in a bar, up to 3).
    Per point: own (mm3 it owns), thickness (mm: the wall, or a bar's diameter)."""

    def __init__(self, points, tets, cancelled=None):
        import numpy as np

        self.points = np.asarray(points, dtype=float)
        self.tets = np.asarray(tets, dtype=np.int64)
        if not len(self.tets):
            raise FlowError(tr("The part has no volume to fill."))
        self.cancelled = cancelled
        p = self.points[self.tets]
        sides = p[:, 1:] - p[:, :1]
        self.volumes = np.abs(np.linalg.det(sides)) / 6.0
        good = self.volumes > 1e-9 * self.volumes.mean()
        if not good.all():  # (flat elements own nothing and lead nowhere)
            self.tets, self.volumes, sides = self.tets[good], self.volumes[good], sides[good]
        inverse = np.linalg.inv(sides)
        self.slopes = np.zeros((len(self.tets), 4, 3))  # of the four corners' shape functions
        self.slopes[:, 1:] = inverse.transpose(0, 2, 1)
        self.slopes[:, 0] = -self.slopes[:, 1:].sum(axis=1)
        count = len(self.points)
        self.own = np.bincount(self.tets.ravel(), np.repeat(self.volumes / 4.0, 4), minlength=count)
        self.volume = float(self.volumes.sum())
        self._outside()
        self._channel()

    def _outside(self):
        """The triangles of the surface (in the order that looks outwards) and their areas."""
        import numpy as np

        faces = self.tets[:, np.array(FACES)].reshape(-1, 3)
        key = np.sort(faces, axis=1)
        _u, index, counts = np.unique(key, axis=0, return_index=True, return_counts=True)
        rows = index[counts == 1]
        skin = faces[rows]
        p = self.points[skin]
        normal = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) / 2.0
        inner = self.points[self.tets[rows // 4]].mean(axis=1) - p.mean(axis=1)
        turned = (normal * inner).sum(axis=1) > 0
        normal[turned] *= -1.0
        self.skin, self.skin_areas = skin, normal

    def _channel(self):
        import numpy as np
        from scipy import sparse

        tets, g, vol = self.tets, self.slopes, self.volumes
        n = len(self.points)
        pairs = np.sort(tets[:, np.array(EDGES)].reshape(-1, 2), axis=1)
        self.edges, inverse = np.unique(pairs, axis=0, return_inverse=True)
        nodes = np.hstack([tets, n + inverse.reshape(-1, 6)])
        a, b = 0.5854101966249685, 0.1381966011250105
        places = np.full((4, 4), b) + np.eye(4) * (a - b)  # (exact for squares)
        size = n + len(self.edges)
        stiff = np.zeros((len(tets), 10, 10))
        slopes_at = []
        for lam in places:
            d = np.empty((len(tets), 10, 3))
            for k in range(4):
                d[:, k] = (4.0 * lam[k] - 1.0) * g[:, k]
            for k, (i, j) in enumerate(EDGES):
                d[:, 4 + k] = 4.0 * (lam[i] * g[:, j] + lam[j] * g[:, i])
            slopes_at.append(d)
            stiff += np.einsum("eik,ejk->eij", d, d) * (vol / 4.0)[:, None, None]
            _go_on(self.cancelled)
        load = np.bincount(
            nodes.ravel(),
            (np.array([-0.05] * 4 + [0.2] * 6) * vol[:, None]).ravel(),
            minlength=size,
        )
        matrix = sparse.coo_matrix(
            (
                stiff.ravel(),
                (np.repeat(nodes, 10, axis=1).ravel(), np.tile(nodes, (1, 10)).ravel()),
            ),
            shape=(size, size),
        ).tocsr()
        del stiff
        wall = np.zeros(size, dtype=bool)
        wall[self.skin.ravel()] = True
        rim = np.sort(self.skin[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
        many = n + 1
        wall[
            n
            + np.searchsorted(
                self.edges[:, 0] * many + self.edges[:, 1], rim[:, 0] * many + rim[:, 1]
            )
        ] = True
        self.on_wall = wall[:n]
        free = np.flatnonzero(~wall)
        phi = np.zeros(size)
        if len(free):
            phi[free] = _solve_big(matrix[free][:, free], load[free], self.cancelled)
        at = phi[nodes]
        mean = at @ np.array([-0.05] * 4 + [0.2] * 6)
        steep = sum((np.einsum("ei,eik->ek", at, d) ** 2).sum(axis=1) for d in slopes_at) / 4.0
        # how φ curves says what the channel is: in one direction (plates), two (a bar), three
        curve = np.zeros((len(tets), 3, 3))
        for k in range(4):
            curve += 4.0 * at[:, k, None, None] * g[:, k, :, None] * g[:, k, None, :]
        for k, (i, j) in enumerate(EDGES):
            cross = g[:, i, :, None] * g[:, j, None, :]
            curve += 4.0 * at[:, 4 + k, None, None] * (cross + cross.transpose(0, 2, 1))
        curve = self.smooth(curve.reshape(-1, 9))
        total = curve[:, 0] + curve[:, 4] + curve[:, 8]
        with np.errstate(divide="ignore", invalid="ignore"):
            flat = (curve**2).sum(axis=1) / total**2
        flat = np.where(np.isfinite(flat), np.clip(flat, 1.0 / 3.0, 1.0), 1.0)
        length = np.sqrt(self.smooth((2.0 * flat * mean + steep)[:, None])[:, 0])
        self.d = 1.0 / flat
        self.length = np.maximum(length, 1e-9)
        # The pressure is the same through the wall, so the ease has to be too (with φ̄ of each element
        # the corners along an edge filled late and drew melt): that of the channel that length and d
        # describe, times what makes it add up to φ̄ around there
        same = self.smooth(self.length**2 * self.d / (self.d + 2.0))
        share = self.smooth(self.smooth(mean)) / self.smooth(self.smooth(same))
        self.ease = same * np.clip(share, 0.5, 1.5)
        self.half = self.length * self.d  # half the wall, or a bar's radius
        self.thickness = 2.0 * self.to_points(self.half)

    def to_points(self, values):
        """Per point the mean of the elements around it, by volume (one value or a row each)."""
        import numpy as np

        values = np.asarray(values, dtype=float)
        rows = values.reshape(len(values), -1)
        n = len(self.points)
        weight = np.bincount(self.tets.ravel(), np.repeat(self.volumes, 4), minlength=n)
        weight[weight == 0] = 1.0
        out = np.stack(
            [
                np.bincount(self.tets.ravel(), np.repeat(rows[:, k] * self.volumes, 4), minlength=n)
                / weight
                for k in range(rows.shape[1])
            ],
            axis=1,
        )
        return out if values.ndim > 1 else out[:, 0]

    def smooth(self, values):
        """Per element the mean of what is around it."""
        return self.to_points(values)[self.tets].mean(axis=1)

    def outside(self, places, least):
        """Whether each place is outside the part and at least `least` mm from its points."""
        import numpy as np
        from scipy.spatial import cKDTree

        if not len(places):
            return np.zeros(0, dtype=bool)
        used = np.flatnonzero(self.own > 0)
        far, near = cKDTree(self.points[used]).query(places, k=min(8, len(used)))
        out = far[:, 0] >= least
        order = np.argsort(self.tets.ravel(), kind="stable")
        first = np.searchsorted(self.tets.ravel()[order], np.arange(len(self.points) + 1))
        for k in np.flatnonzero(out).tolist():
            around = np.unique(
                np.concatenate([order[first[p] : first[p + 1]] for p in used[near[k]].tolist()])
                // 4
            )
            offset = places[k] - self.points[self.tets[around, 0]]
            shares = np.einsum("eik,ek->ei", self.slopes[around, 1:], offset)
            inside = (shares > -1e-6).all(axis=1) & (shares.sum(axis=1) < 1.0 + 1e-6)
            out[k] = not inside.any()
        return out

    def gate(self, place, size=0.0):
        """The points of the part where melt comes in at `place`: the nearest one and those within
        half the gate's size (mm) or the wall, whichever is more: it comes in through the wall."""
        import numpy as np

        far = np.linalg.norm(self.points - np.asarray(place, dtype=float), axis=1)
        far[self.own <= 0] = np.inf
        near = int(np.argmin(far))
        reach = max(float(size) / 2.0, float(self.thickness[near]) * 1.001)
        return sorted({near, *np.flatnonzero(far <= reach).tolist()})

    def reach(self, starts):
        """The way (mm) from the starts (points) to every point through the part, and the number of
        the start it is nearest to. Points of another piece: inf."""
        import numpy as np
        from scipy import sparse
        from scipy.sparse import csgraph

        n = len(self.points)
        long = np.linalg.norm(self.points[self.edges[:, 0]] - self.points[self.edges[:, 1]], axis=1)
        graph = sparse.csr_matrix((np.maximum(long, 1e-9), self.edges.T), shape=(n, n))
        far, _before, source = csgraph.dijkstra(
            graph,
            directed=False,
            indices=np.asarray(starts),
            min_only=True,
            return_predecessors=True,
        )
        return far, source


def _solve_big(matrix, rhs, cancelled=None, start=None, tight=1e-8, rounds=4000, easier=None):
    """A symmetric system with a positive diagonal: step by step (conjugate gradients), directly when
    that gets stuck; None when it took more than `rounds` and an `easier` (rest -> about the answer)
    was given. Written out, with sums that stay on this thread: SciPy's own took twenty times as long on
    a busy computer, waiting for the threads of its dot products."""
    import numpy as np
    from scipy.sparse.linalg import spsolve

    diagonal = matrix.diagonal()
    if len(rhs) < 60 or not (diagonal > 0).all():
        return np.atleast_1d(spsolve(matrix.tocsc(), rhs))
    if easier is None:
        easier, last = (lambda rest: rest / diagonal), False
    else:
        last = True

    def dot(a, b):
        return float(np.einsum("i,i->", a, b))

    x = np.zeros(len(rhs)) if start is None else start.copy()
    rest = rhs - matrix @ x if start is not None else rhs.copy()
    done = tight**2 * dot(rhs, rhs)
    if done == 0.0:
        return np.zeros(len(rhs))
    scaled = easier(rest)
    way, size = scaled.copy(), dot(rest, scaled)
    for k in range(rounds):
        if dot(rest, rest) <= done:
            return x
        if k % 20 == 0:
            _go_on(cancelled)
        pushed = matrix @ way
        turn = dot(way, pushed)
        if not turn > 0.0:
            break
        step = size / turn
        x += step * way
        rest -= step * pushed
        scaled = easier(rest)
        before, size = size, dot(rest, scaled)
        way = scaled + (size / before) * way
    return None if last else np.atleast_1d(spsolve(matrix.tocsc(), rhs))


class _Again:
    """Solves systems that change a little from one to the next: one is taken apart whole, and that
    is a near answer for those after it, until they are too different."""

    ROUNDS = 25

    def __init__(self, count, cancelled):
        import numpy as np

        self.place = np.full(count, -1, dtype=np.int64)
        self.known, self.parts, self.cancelled = None, None, cancelled

    def solve(self, matrix, rows, rhs, start, tight):
        import numpy as np
        from scipy.sparse.linalg import splu

        if len(rows) < 60:
            return _solve_big(matrix, rhs, self.cancelled, start, tight)
        for _try in range(2):
            if self.parts is not None:
                self.place[rows] = np.arange(len(rows))
                where = self.place[self.known]
                self.place[rows] = -1
                if (where >= 0).all():
                    found = _solve_big(
                        matrix,
                        rhs,
                        self.cancelled,
                        start,
                        tight,
                        self.ROUNDS,
                        self._near(matrix.diagonal(), where),
                    )
                    if found is not None:
                        return found
            _go_on(self.cancelled)
            self.parts = splu(
                matrix.tocsc(),
                permc_spec="MMD_AT_PLUS_A",
                diag_pivot_thresh=0.0,
                options={"SymmetricMode": True},
            )
            self.known = rows.copy()
        return self.parts.solve(rhs)

    def _near(self, diagonal, where):
        def easier(rest):
            out = rest / diagonal
            out[where] = self.parts.solve(rest[where])
            return out

        return easier


# -- the fill ------------------------------------------------------------------------------------------
class Fill:
    """The melt goes in at the gates (a list of [points] each) at a constant rate, volume / seconds,
    until SWITCH_OVER of the part is full; then, or when it needs more than `highest` MPa, the pressure
    is held. After run():

    times (s, per point; inf where no melt gets), pressure (MPa per point, at the switch-over or
    where the melt stopped), top (MPa: the highest at the gate), filled (share), seconds (until the
    end), switched (s, or None), limited (s when the pressure reached the limit, or None), history
    [(s, share, MPa at the gate, mm3/s)], frozen (share of the wall that has set, per point, at
    the end)."""

    def __init__(self, cavity, melt, gates, seconds, highest, cancelled=None, told=None):
        self.cavity, self.melt = cavity, melt
        self.gates = [list(g) for g in gates]
        self.seconds, self.highest = float(seconds), float(highest)
        self.cancelled, self.told = cancelled, told

    def _prepare(self):
        import numpy as np
        from scipy import sparse

        c = self.cavity
        n = len(c.points)
        gate = sorted({p for row in self.gates for p in row})
        if not gate:
            raise FlowError(tr("The melt has no way in: choose an injection location."))
        self.way, self.source = c.reach(gate)
        reached = np.isfinite(self.way)
        # all gates are one unknown: they hang on one machine, so they have one pressure
        self.row = np.full(n, -1, dtype=np.int64)
        others = np.setdiff1d(np.flatnonzero(reached & (c.own > 0)), gate)
        self.row[gate] = 0
        self.row[others] = np.arange(1, len(others) + 1)
        self.count = len(others) + 1
        self.others, self.gate = others, np.array(gate)
        self.own = np.concatenate([[c.own[gate].sum()], c.own[others]])
        use = reached[c.tets].all(axis=1)
        self.use = use
        tets = self.row[c.tets[use]]
        self.tets = tets
        self.slopes = c.slopes[use]
        self.volumes = c.volumes[use]
        self.length, self.ease = c.length[use], c.ease[use]
        self.d, self.half = np.minimum(c.d[use], 2.0), c.half[use]
        self.far = self.way[c.tets[use]].mean(axis=1)
        # the matrix of any set of eases is this table times them
        shape = np.einsum("eik,ejk->eij", self.slopes, self.slopes) * self.volumes[:, None, None]
        rows, cols = np.repeat(tets, 4, axis=1).ravel(), np.tile(tets, (1, 4)).ravel()
        key = rows * self.count + cols
        places, where = np.unique(key, return_inverse=True)
        element = np.repeat(np.arange(len(tets)), 16)
        self.table = sparse.csr_matrix(
            (shape.ravel(), (where, element)), shape=(len(places), len(tets))
        )
        first = np.searchsorted(places // self.count, np.arange(self.count + 1))
        self.pattern = (places % self.count, first)

    def _matrix(self, ease):
        from scipy import sparse

        columns, first = self.pattern
        return sparse.csr_matrix(
            (self.table @ ease, columns, first), shape=(self.count, self.count)
        )

    def _slope(self, pressure):
        """The size of the pressure's slope in every element (MPa/mm)."""
        import numpy as np

        return np.sqrt((np.einsum("ei,eik->ek", pressure[self.tets], self.slopes) ** 2).sum(axis=1))

    def _soft_now(self, lost, empty):
        """How thick the melt still is in every element, exp(-lost / softens), 1 at the gate. lost: MPa
        since the gate in the last solve, with the melt as thin as it was taken to be then.

        That of the last solve's `lost` swings ever wider once more than `softens` is lost: too thin a melt
        needs too little pressure, then it comes out too thick. So go by the MPa it would have lost without
        that heat (cold_push): lost / cold_push is ln(1 + x) / x at x = cold_push / softens (softened), which
        gives cold_push from this solve at once, and with it the melt."""
        import numpy as np

        softens = self.melt.softens
        if softens is None:
            return np.ones(len(lost))
        x = self.cold_push / softens
        share = np.where(x > 1e-6, np.log1p(x) / np.maximum(x, 1e-6), 1.0)
        self.cold_push = np.where(empty, 0.0, np.maximum(lost, 0.0) / share)
        return 1.0 / (1.0 + self.cold_push / softens)

    def _ease_now(self, ease, pressure, wet, layer):
        """The eases that go with the flow of the last solve: between what its slope and what its speed
        say. (Each alone settles only where melt flows one after the other, or side by side.) Where
        no melt is yet they are those of the speed the front has: at no speed at all a melt that thins
        with the shear rate would be a wall in front of it."""
        import numpy as np

        melt, d = self.melt, self.d
        slope = self._slope(pressure)
        there = wet[self.tets].sum(axis=1)
        front = (there > 0) & (there < 4)
        usual = float(np.median(ease[front] * slope[front])) if front.any() else self.usual
        usual = usual if usual > 1e-3 * self.usual else self.usual
        slope = np.where(there == 0, usual / ease, slope)
        slope = np.maximum(slope, SLOWEST * self.usual / ease)
        # (speed = ease x slope / viscosity, viscosity = stress / rate, stress = length x slope)
        soft = self._soft_now(pressure[0] - pressure[self.tets].mean(axis=1), there == 0)
        stress = self.length * slope
        by_slope = self.ease * melt.apparent(stress / soft, d, layer) / stress
        speed = ease * slope
        self.rate = speed * self.length / self.ease
        by_speed = speed * self.length / (melt.stress(self.rate, d, layer) * soft)
        n = melt.thins
        share = (1.0 - n) / ((1.0 - n) + (1.0 / n - 1.0) + 1e-12)
        return np.exp(share * np.log(by_slope) + (1.0 - share) * np.log(by_speed))

    def run(self):
        import numpy as np

        self._prepare()
        c, own = self.cavity, self.own
        volume = float(own.sum())
        rate = volume / self.seconds
        count = self.count
        full = np.zeros(count)
        full[0] = 1.0
        now = own[0] / rate
        begin = now
        at = np.full(count, np.inf)
        at[0] = 0.0
        self.usual = rate * max(float(self.far.max()), 1e-9) / volume  # a usual speed (mm/s)
        guess = np.maximum(self.usual * self.length / self.ease, 1e-6)
        ease = self.ease * guess / self.melt.stress(guess, self.d)
        wet = np.zeros(count, dtype=bool)
        wet[0] = True
        pressure = np.zeros(count)
        gate_pressure = 0.0
        held = None  # the pressure held at the gate, once the rate is not
        self.switched = self.limited = None
        self.history = [(0.0, 0.0, 0.0, rate)]
        fields = [(0.0, np.zeros(count))]  # [(s, the pressures)]
        kept = calm = None
        layer, self.passed = np.zeros(len(self.tets)), np.zeros(len(self.tets))
        self.steps = 0
        nothing, recent = np.zeros(count), []
        self.solver = _Again(count, self.cancelled)
        self.cold_push = np.zeros(len(self.tets))  # (_soft_now)
        warm = [_Again(count, self.cancelled), ease, pressure, self.cold_push]  # (_warm_rate)
        while True:
            _go_on(self.cancelled)
            self.steps += 1
            matrix = self._matrix(ease)
            # the pieces at the front that fill next, by the flow of the melt as it is
            for again in range(ROUNDS):
                before = pressure
                pressure, flow, gate_pressure = self._solve(
                    matrix, wet, nothing, 1.0, rate, held, pressure, 1e-4
                )
                ease = self._ease_now(ease, pressure, wet, layer)
                matrix = self._matrix(ease)
                change = np.abs(pressure - before).max()
                if again and change < SETTLED * max(pressure[0], 1e-12):
                    break
            recent = recent[-6:] + [(float(full @ own) / volume, gate_pressure, pressure)]
            steady, calm = _steady(recent)
            if held is None and steady > self.highest:
                held = self.highest
                self.limited = self.limited if self.limited is not None else now
                pressure, flow, gate_pressure = self._solve(
                    matrix, wet, nothing, 1.0, rate, held, pressure, 1e-5
                )
            if self.melt.cold is not None:
                self.warm_rate = self._warm_rate(warm, wet, nothing, rate)
            coming = np.where(wet, 0.0, np.maximum(flow, 0.0))
            total = coming.sum()
            if held is not None and self.switched is None and total > rate:
                held = None  # (it became easier: the machine keeps its speed again)
                pressure, flow, gate_pressure = self._solve(
                    matrix, wet, nothing, 1.0, rate, held, pressure, 1e-5
                )
                coming = np.where(wet, 0.0, np.maximum(flow, 0.0))
                total = coming.sum()
            if held is not None and total < STALLED * rate:
                break
            front = np.flatnonzero(coming > 1e-9 * max(total, 1e-300))
            if not len(front):
                break
            need = np.maximum(1.0 - full[front], 1e-6) * own[front] / coming[front]
            order = np.argsort(need)
            step = need[order[int(FRONT_SHARE * (len(front) - 1))]]
            step = min(step, STEP_SHARE * volume / total)
            if held is None and full @ own < SWITCH_OVER * volume:
                step = min(step, max(SWITCH_OVER * volume - full @ own, 1e-6 * volume) / total)
            step = max(step, need[order[0]])
            # the step itself: what fills in it is full at its end, and nothing is lost
            grown = wet.copy()
            grown[front[need <= step]] = True
            for _try in range(6):
                pressure, flow, gate_pressure = self._solve(
                    matrix, grown, own * (1.0 - full), step, rate, held, pressure
                )
                back = grown & ~wet & (pressure < 0.0)
                if not back.any():
                    break
                grown &= ~back
            after = np.where(grown, 1.0, full + step * flow / own)
            crossed = (full < 0.5) & (after >= 0.5) & ~np.isfinite(at)
            with np.errstate(divide="ignore", invalid="ignore"):
                part = (0.5 - full) / (after - full)
            at[crossed] = now + step * part[crossed]
            wet = grown | (after >= 1.0)
            full = after
            now += step
            share = float(full @ own / volume)
            through = total if held is not None else rate
            said = min(steady, self.highest) if held is None else held
            self.history.append((now, min(share, 1.0), said, through))
            fields.append((now, np.maximum(calm if held is None else pressure, 0.0)))
            if self.told is not None:
                self.told(min(share, 1.0))
            if share >= SWITCH_OVER and self.switched is None:
                self.switched = now
                kept = calm
                if held is None:
                    held = min(steady, self.highest)
            if share >= FULL:
                at[~np.isfinite(at)] = now  # (the last corners)
                full = np.maximum(full, 1.0)
                break
            if now > LONGEST * self.seconds:
                break
            layer = self._layer(now, at, step)
        if kept is None:
            kept = calm
        self.top = max(p for _s, _f, p, _q in self.history)
        self.seconds_taken = now
        self.filled = min(float(full @ own / volume), 1.0)
        self.begin = begin
        n = len(c.points)
        self.times = np.full(n, np.inf)
        self.pressure = np.zeros(n)
        inside = self.row >= 0
        at[(full < 0.5)] = np.inf
        self.times[inside] = at[self.row[inside]]
        self.pressure[inside] = np.maximum(kept[self.row[inside]], 0.0)
        self.fields = []
        for moment, field in fields:
            whole = np.zeros(n)
            whole[inside] = field[self.row[inside]]
            self.fields.append((moment, whole))
        self.full = np.zeros(n)
        self.full[inside] = full[self.row[inside]]
        closed = np.zeros(len(c.tets))
        closed[self.use] = self.melt.skin(layer)
        self.frozen = c.to_points(closed)
        return self

    def _counts(self):
        import numpy as np

        return np.minimum(self.rate * SLOWED, self.warm_rate)

    def _warm_rate(self, warm, wet, nothing, rate):
        """The shear rates (1/s) of the same front without cold layers. warm: what is kept from step to
        step (its solver, eases, pressures and cold_push)."""
        own, self.solver = self.solver, warm[0]
        kept, push = self.rate, self.cold_push
        self.cold_push = warm[3]
        try:
            pressure = self._solve(
                self._matrix(warm[1]), wet, nothing, 1.0, rate, None, warm[2], 1e-3
            )[0]
            warm[1] = self._ease_now(warm[1], pressure, wet, 0.0)
            warm[2], warm[3] = pressure, self.cold_push
            return self.rate
        finally:
            self.solver, self.rate, self.cold_push = own, kept, push

    def _layer(self, now, at, step):
        """The cold layer (Cold.layer) in every element. What counts is how fast the melt has gone by on
        average since it got there, there and just around: a layer does not melt at once when more comes
        by. Nor does it count that a place gets more, or a little less, than it would without cold layers:
        else a place a little ahead would draw the flow into a few hot lanes, others on every mesh, and
        the pressure would come out too low. Where the melt all but stops, the layer grows with it.
        """
        import numpy as np

        cold = self.melt.cold
        if cold is None:
            return np.zeros(len(self.tets))
        since = now - at[self.tets]
        since = np.where(np.isfinite(since), np.maximum(since, 0.0), 0.0).mean(axis=1)
        self.passed = np.where(since > 0.0, self.passed + step * self._counts(), 0.0)
        went = np.zeros(len(self.use))
        went[self.use] = np.where(
            since > 0.0, self.passed / np.maximum(since, step), self._counts()
        )
        for _k in range(AROUND):
            went = self.cavity.smooth(went)
        return cold.layer(since, self.far, went[self.use], self.half)

    def _solve(self, matrix, wet, empty, step, rate, held, last, tight=1e-5):
        """The pressures of the wet pieces, 0 elsewhere: (pressure, what flows into each piece mm3/s,
        the pressure at the gate). empty: what each wet piece still takes up (mm3) in the step."""
        import numpy as np

        count = self.count
        rows = np.flatnonzero(wet)
        pressure = np.zeros(count)
        takes = -empty / step
        if held is None:
            rhs = takes[rows]
            rhs[0] += rate  # (rows[0] is the gate)
            pressure[rows] = self.solver.solve(matrix[rows][:, rows], rows, rhs, last[rows], tight)
        else:
            pressure[0] = held
            rows = rows[1:]
            if len(rows):
                block = matrix[rows]
                rhs = takes[rows] - block[:, [0]].toarray()[:, 0] * held
                pressure[rows] = self.solver.solve(block[:, rows], rows, rhs, last[rows], tight)
        flow = -(matrix @ pressure)
        return pressure, flow, float(pressure[0])


def _steady(recent):
    """(the pressure at the gate now, the pressures) from the last steps, [(share filled, at the gate,
    all)]: a front that is a row of corners makes the pressure jump from step to step, so it is the
    middle one of the steps, each carried on to now along the middle slope between them."""
    import numpy as np

    share, gate = np.array([r[0] for r in recent]), np.array([r[1] for r in recent])
    if len(recent) < 3:
        return recent[-1][1:]
    a, b = np.triu_indices(len(recent), 1)
    apart = share[b] - share[a] > 1e-9
    if not apart.any():
        return recent[-1][1:]
    slope = max(float(np.median((gate[b] - gate[a])[apart] / (share[b] - share[a])[apart])), 0.0)
    ahead = gate + slope * (share[-1] - share)
    now = float(np.median(ahead))
    # (the pressures of the last step, which has the front where it is)
    return now, recent[-1][2] * (now / gate[-1] if gate[-1] > 0 else 1.0)


# -- what the times say --------------------------------------------------------------------------------
MEET_ANGLE = 60.0  # degrees between two flows from where they count as two fronts that met
LATER = 0.03  # of the fill time: a place that fills so much later than all ways out of it is a last place


def upstream(cavity, times, back):
    """Per point: the place the melt came from, about `back` mm before it got there."""
    import numpy as np

    c = cavity
    n = len(c.points)
    a, b = np.concatenate([c.edges, c.edges[:, ::-1]]).T
    with np.errstate(invalid="ignore"):
        fall = (times[a] - times[b]) / np.linalg.norm(c.points[a] - c.points[b], axis=1)
    fall = np.where(np.isfinite(fall), fall, -1.0)
    order = np.lexsort((-fall, a))
    first = np.unique(a[order], return_index=True)
    before = np.arange(n)
    best = order[first[1]]
    down = fall[best] > 0
    before[first[0][down]] = b[best][down]
    at, gone = np.arange(n), np.zeros(n)
    for _k in range(200):
        on = before[at]
        go = (gone < back) & (on != at)
        if not go.any():
            break
        gone[go] += np.linalg.norm(c.points[at[go]] - c.points[on[go]], axis=1)
        at[go] = on[go]
    return at


def welds(cavity, times, back, gates=(), angle=MEET_ANGLE):
    """Where two fronts met: per point the angle (degrees) between them, 0 where none did. Only melt that
    went round a hole on its two sides, or came from two gates (gates: rows of points), can meet itself: in a
    part without either the answer is 0 everywhere, however ragged the front is on the mesh."""
    import numpy as np

    c = cavity
    out = np.zeros(len(c.points))
    a, b = c.edges[_other_way(c, times, gates)].T
    ok = np.isfinite(times[a]) & np.isfinite(times[b])
    a, b = a[ok], b[ok]
    for far in (back / 2.0, back):  # (behind a small hole the two are soon side by side)
        came = c.points - c.points[upstream(c, times, far)]
        size = np.linalg.norm(came, axis=1)
        came /= np.maximum(size, 1e-12)[:, None]
        between = np.degrees(np.arccos(np.clip((came[a] * came[b]).sum(axis=1), -1.0, 1.0)))
        # (not beside the gate, where all ways are short)
        met = (between >= angle) & (size[a] > 0.3 * far) & (size[b] > 0.3 * far)
        np.maximum.at(out, a[met], between[met])
        np.maximum.at(out, b[met], between[met])
    return _without_specks(c, out, back / 2.0)


def _tree(cavity, times, gates):
    """(per point the one its melt came from (itself at the start), per point the number of its gate)."""
    import numpy as np
    from scipy import sparse
    from scipy.sparse.csgraph import breadth_first_order

    c = cavity
    n = len(c.points)
    a, b = np.concatenate([c.edges, c.edges[:, ::-1]]).T
    gap = np.linalg.norm(c.points[a] - c.points[b], axis=1)
    with np.errstate(invalid="ignore"):
        fall = (times[a] - times[b]) / gap
    fall = np.where(np.isfinite(times[a]) & np.isfinite(times[b]), fall, -np.inf)
    order = np.lexsort((-fall, a))
    points, first = np.unique(a[order], return_index=True)
    best = order[first]
    before = np.arange(n)
    down = fall[best] > 0
    before[points[down]] = b[best][down]
    own = np.zeros(n, dtype=int)
    starts = {}
    for k, rows in enumerate(gates or [[int(np.argmin(times))]]):
        for row in rows:
            starts.setdefault(int(row), k)
            before[int(row)] = int(row)
    # points without an earlier neighbour that are no gate (two filled in one step), and those that never
    # filled, hang on to what is beside them
    root = _root(before)
    fixed = np.zeros(n, dtype=bool)
    fixed[list(starts)] = True
    if not fixed[root].all():
        near = sparse.csr_matrix((np.ones(len(a)), (a, b)), shape=(n, n))
        known = fixed[root]
        while not known.all():
            edge = np.flatnonzero(known[a] & ~known[b])
            if not len(edge):
                break
            late = np.where(np.isfinite(times), times, np.nanmax(times[np.isfinite(times)]) + 1.0)
            edge = edge[np.argsort(np.maximum(late[a[edge]], late[b[edge]]), kind="stable")]
            groups, at = np.unique(root[b[edge]], return_index=True)
            for g, k in zip(groups, edge[at]):  # (its own tree is turned round to hang from b)
                rows = np.flatnonzero(root == g)
                inside = near[rows][:, rows]
                start = int(np.searchsorted(rows, b[k]))
                turn, up = breadth_first_order(inside, start, directed=False)
                before[rows[turn[1:]]] = rows[up[turn[1:]]]
                before[b[k]] = a[k]
            root = _root(before)
            known = fixed[root]
    for row, k in starts.items():
        own[root == row] = k
    return before, own


def _root(before):
    at = before
    while True:
        on = at[at]
        if (on == at).all():
            return at
        at = on


def _other_way(cavity, times, gates):
    """Per edge of the mesh: whether the melt at its two ends came from two gates, or by ways that have a
    hole of the part between them (the loop of the two ways cannot be drawn together inside the part).

    An edge along which melt went counts 0, and round every triangle the sum is 0: so an edge with 0 closes
    a loop that can be drawn together. What is left gets a letter; two answers for one edge are an
    equation between the letters."""
    import numpy as np

    c = cavity
    n, count = len(c.points), len(c.edges)
    before, own = _tree(c, times, gates)
    codes = c.edges[:, 0].astype(np.int64) * n + c.edges[:, 1]  # (the smaller number first)
    order = np.argsort(codes)
    codes = codes[order]

    def number(a, b):
        return order[np.searchsorted(codes, np.minimum(a, b) * np.int64(n) + np.maximum(a, b))]

    zero = np.zeros(count, dtype=bool)
    rows = np.flatnonzero(before != np.arange(n))
    zero[number(rows, before[rows])] = True
    differs = own[c.edges[:, 0]] != own[c.edges[:, 1]]
    # the gates' points, and the gates among each other, are one start
    starts = np.unique(np.concatenate([np.asarray(g, dtype=int) for g in gates])) if gates else []
    corners = np.sort(c.tets, axis=1)
    faces = np.unique(
        np.concatenate([corners[:, list(f)] for f in ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3))]),
        axis=0,
    )
    # edge numbers of every triangle p < q < r: value(pq) + value(qr) = value(pr)
    sides = np.stack(
        [
            number(faces[:, 0], faces[:, 1]),
            number(faces[:, 1], faces[:, 2]),
            number(faces[:, 0], faces[:, 2]),
        ],
        axis=1,
    )
    if len(starts):
        _join(c, zero, starts)
    while True:
        done = zero[sides]
        third = done.sum(axis=1) == 2
        if not third.any():
            break
        zero[sides[third][~done[third]]] = True
    left = sides[~zero[sides].all(axis=1)]
    return differs | _loops(left, zero)


def _join(cavity, zero, starts):
    """The starts as one tree: edges between them (a gate is a patch of points) count 0 where they do not
    close a loop; gates that do not touch stay apart (their melt differs anyway)."""
    import numpy as np

    first = np.full(len(cavity.points), -1)
    first[starts] = starts

    def top(k):
        while first[k] != k:
            k = first[k]
        return k

    for k in np.flatnonzero((first[cavity.edges] >= 0).all(axis=1)):
        a, b = (top(p) for p in cavity.edges[k])
        if a != b:
            first[a] = b
            zero[k] = True


def _loops(sides, zero):
    """The edges that are not 0 for certain, from what is left of the triangles (value 0 + value 1 = value 2):
    every one is written in letters, and the letters' equations are solved."""
    import numpy as np

    out = np.zeros(len(zero), dtype=bool)
    if not len(sides):
        out[~zero] = True  # (none, or edges in no triangle: a mesh of tetrahedra has none)
        return out & False
    value, uses = {}, {}
    for t, row in enumerate(sides.tolist()):
        for e in row:
            uses.setdefault(e, []).append(t)
            if zero[e]:
                value[e] = {}
    rows = sides.tolist()
    equations, letters = [], 0

    def plus(x, y, sign):
        z = dict(x)
        for k, v in y.items():
            z[k] = z.get(k, 0) + sign * v
            if not z[k]:
                del z[k]
        return z

    waiting = list(range(len(rows)))
    seen = [False] * len(rows)
    unknown = [e for e in uses if e not in value]
    while True:
        while waiting:
            t = waiting.pop()
            if seen[t]:
                continue
            p, q, r = rows[t]
            missing = [e for e in (p, q, r) if e not in value]
            if len(missing) > 1:
                continue
            seen[t] = True
            if not missing:
                left = plus(plus(value[p], value[q], 1), value[r], -1)
                if left:
                    equations.append(left)
                continue
            e = missing[0]
            if e == r:
                value[e] = plus(value[p], value[q], 1)
            else:
                value[e] = plus(value[r], value[q if e == p else p], -1)
            waiting += uses[e]
        while unknown and unknown[-1] in value:
            unknown.pop()
        if not unknown:
            break
        e = unknown.pop()
        value[e] = {letters: 1}
        letters += 1
        waiting += uses[e]
    # numbers for the letters that keep every equation, by chance otherwise: 0 is then 0 for certain
    prime = 2147483629
    solved = {}
    for left in equations:
        left = _put_in(left, solved, prime)
        if not left:
            continue
        k, v = next(iter(left.items()))
        back = pow(v, prime - 2, prime)
        rule = {j: (-w * back) % prime for j, w in left.items() if j != k}
        solved = {i: _put_in(old, {k: rule}, prime) for i, old in solved.items()}
        solved[k] = rule
    chance = np.random.default_rng(1).integers(1, prime, size=max(letters, 1)).tolist()
    number = [
        sum(w * chance[j] for j, w in solved[k].items()) % prime if k in solved else chance[k]
        for k in range(letters)
    ]
    for e, letters_of in value.items():
        out[e] = sum(v * number[k] for k, v in letters_of.items()) % prime != 0
    return out


def _put_in(row, solved, prime):
    """An equation with the solved letters written in the others."""
    out = {}
    for k, v in row.items():
        for j, w in (solved[k].items() if k in solved else ((k, 1),)):
            out[j] = (out.get(j, 0) + v * w) % prime
    return {k: v for k, v in out.items() if v}


def _without_specks(cavity, values, least):
    """The marked points without groups smaller than `least` mm."""
    import numpy as np
    from scipy import sparse
    from scipy.sparse.csgraph import connected_components

    c = cavity
    on = values > 0
    if not on.any():
        return values
    a, b = c.edges.T
    both = on[a] & on[b]
    graph = sparse.csr_matrix(
        (np.ones(int(both.sum())), (a[both], b[both])), shape=(len(values), len(values))
    )
    _count, group = connected_components(graph, directed=False)
    out = values.copy()
    for g in np.unique(group[on]):
        rows = np.flatnonzero((group == g) & on)
        if np.linalg.norm(np.ptp(c.points[rows], axis=0)) < least:
            out[rows] = 0.0
    return out


def groups(cavity, marked):
    """[rows of points] of every connected group of marked points, the largest first."""
    import numpy as np
    from scipy import sparse
    from scipy.sparse.csgraph import connected_components

    n = len(marked)
    a, b = cavity.edges.T
    both = marked[a] & marked[b]
    graph = sparse.csr_matrix((np.ones(int(both.sum())), (a[both], b[both])), shape=(n, n))
    _count, group = connected_components(graph, directed=False)
    out = [np.flatnonzero((group == g) & marked) for g in np.unique(group[marked])]
    return sorted(out, key=len, reverse=True)


def last_places(cavity, times, later=LATER):
    """[(point, how much later than its surroundings (s))], the last first: where a front closes in
    and the air has to go. A place counts when every way from it to a place that fills even later
    goes over one that fills at least `later` x the fill time earlier."""
    import numpy as np

    c = cavity
    known = np.isfinite(times)
    if not known.any():
        return []
    end = float(times[known].max())
    order = np.flatnonzero(known)[np.argsort(-times[known], kind="stable")]
    first, near = _neighbours(c)
    root = np.full(len(times), -1, dtype=np.int64)
    top, found = {}, []

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i

    for i in order.tolist():
        root[i] = i
        mine = i
        top[i] = i
        for j in near[first[i] : first[i + 1]].tolist():
            if root[j] < 0:
                continue
            other = find(j)
            if other == mine:
                continue
            old, young = (other, mine) if times[top[other]] >= times[top[mine]] else (mine, other)
            wait = times[top[young]] - times[i]
            if wait > later * end:
                found.append((int(top[young]), float(wait)))
            root[young] = old
            mine = old
    for i in {find(i) for i in order.tolist()}:
        found.append((int(top[i]), float(times[top[i]])))
    return sorted(found, key=lambda r: -times[r[0]])


def _neighbours(cavity):
    import numpy as np

    a, b = np.concatenate([cavity.edges, cavity.edges[:, ::-1]]).T
    order = np.argsort(a, kind="stable")
    first = np.searchsorted(a[order], np.arange(len(cavity.points) + 1))
    return first, b[order]


def cooling(half, d, spread, melt, mold, eject):
    """Seconds until the middle of a wall is at the ejection temperature, the wall put against the cold
    mold all at once: the first term of the series for a plate (d = 1, half its thickness) and for a
    round bar (d = 2, its radius)."""
    import numpy as np

    hot = (melt - mold) / (eject - mold)
    flat = 4.0 / (math.pi**2) * max(math.log(4.0 / math.pi * hot), 0.0)
    bar = 1.0 / 5.7832 * max(math.log(1.6020 * hot), 0.0)
    share = np.clip(np.asarray(d) - 1.0, 0.0, 1.0)
    return np.asarray(half) ** 2 / spread * (flat * (1.0 - share) + bar * share)


def opening_force(cavity, pressure, direction):
    """N that press the mold apart along a direction: the pressure over what faces that way."""
    import numpy as np

    d = np.asarray(direction, dtype=float)
    d = d / np.linalg.norm(d)
    seen = np.maximum(cavity.skin_areas @ d, 0.0)
    return float((pressure[cavity.skin].mean(axis=1) * seen).sum())


CALM, SURE = (0.75, 0.95), 0.95  # (most_force: shares of the part that are filled)


def most_force(cavity, fill, direction):
    """The largest opening_force while the machine fills the part (what it presses after the switch-over,
    to pack it, is left out).

    In the last few per cent the front is only some corners of the mesh, and each that fills throws the
    pressure of the whole part up: on a coarse mesh that doubled the force. The share of the pressure at the
    gate that the part feels on average grows evenly before, so there it is carried on along that line."""
    import numpy as np

    end = fill.switched if fill.switched is not None else fill.seconds_taken
    rows = [
        (row[1], float(pressure.max()), opening_force(cavity, pressure, direction))
        for row, (seconds, pressure) in zip(fill.history, fill.fields)
        if seconds <= end or not seconds
    ]
    share, gate, force = np.array(rows).T
    late = share > SURE
    before = (share >= CALM[0]) & (share <= CALM[1]) & (gate > 0)
    if late.any() and before.sum() >= 4:
        x, felt = share[before], force[before] / gate[before]
        a, b = np.triu_indices(len(x), 1)
        slope = float(np.median((felt[b] - felt[a]) / np.maximum(x[b] - x[a], 1e-9)))
        start = float(np.median(felt - slope * x))
        force = np.where(late, np.minimum(force, gate * (start + slope * share)), force)
    return float(force.max())


def seen_area(cavity, direction):
    """mm2 of the part that face along a direction."""
    import numpy as np

    d = np.asarray(direction, dtype=float)
    return float(np.maximum(cavity.skin_areas @ (d / np.linalg.norm(d)), 0.0).sum())


def closed_hollow(cavity):
    """Whether the part has a hollow without a way out: a piece of its skin that is turned inwards."""
    import numpy as np
    from scipy import sparse
    from scipy.sparse.csgraph import connected_components

    c, n = cavity, len(cavity.points)
    a, b = c.skin[:, [0, 1]].T.ravel(), c.skin[:, [1, 2]].T.ravel()
    graph = sparse.csr_matrix((np.ones(len(a)), (a, b)), shape=(n, n))
    _count, piece = connected_components(graph, directed=False)
    inside = (c.points[c.skin].mean(axis=1) * c.skin_areas).sum(axis=1) / 3.0
    volumes = np.bincount(piece[c.skin[:, 0]], inside)
    return bool(volumes.min() < -1e-6 * c.volume)


def largest_side(cavity):
    """The direction (length 1) square to the largest flat side of the part, its two faces counted together."""
    import numpy as np

    size = np.linalg.norm(cavity.skin_areas, axis=1)
    way = cavity.skin_areas / np.maximum(size, 1e-300)[:, None]
    first = np.argmax(np.abs(way) > 1e-3, axis=1)
    way *= np.sign(way[np.arange(len(way)), first])[:, None]  # (one sign for both faces)
    _ways, group = np.unique(np.round(way, 2) + 0.0, axis=0, return_inverse=True)
    group = group.ravel()
    best = group == int(np.argmax(np.bincount(group, size)))
    out = (way[best] * size[best, None]).sum(axis=0)
    return out / np.linalg.norm(out)


def at_edge(cavity, direction, cells=300):
    """Per point whether it is at the outline of the part as seen along a direction: where the halves of
    a mold that opens that way meet."""
    import numpy as np
    from scipy import ndimage

    c = cavity
    d = np.asarray(direction, dtype=float)
    d = d / np.linalg.norm(d)
    a = np.cross(d, (1.0, 0, 0) if abs(d[0]) < 0.9 else (0, 1.0, 0))
    a /= np.linalg.norm(a)
    flat = c.points @ np.stack([a, np.cross(d, a)], axis=1)
    low = flat.min(axis=0)
    size = float((flat.max(axis=0) - low).max()) / cells
    # the shadow of the part, drawn triangle by triangle with dots closer than its squares
    corners = flat[c.skin]
    long = np.linalg.norm(corners - np.roll(corners, 1, axis=1), axis=2).max(axis=1)
    many = np.ceil(long / size * 1.5).astype(int) + 1
    spot = lambda p: np.floor((p - low) / size).astype(int) + 2  # noqa: E731
    dark = np.zeros(tuple(spot(flat.max(axis=0)) + 3), dtype=bool)
    for n in np.unique(many):
        u, v = np.meshgrid(np.linspace(0, 1, n + 1), np.linspace(0, 1, n + 1))
        keep = u + v <= 1.0 + 1e-9
        u, v = u[keep], v[keep]
        weights = np.stack([1.0 - u - v, u, v])
        dots = spot(np.einsum("tik,ip->tpk", corners[many == n], weights).reshape(-1, 2))
        dark[dots[:, 0], dots[:, 1]] = True
    parts, _count = ndimage.label(~dark)
    away = ndimage.distance_transform_edt(parts != parts[0, 0]) * size
    here = spot(flat)
    return away[here[:, 0], here[:, 1]] <= np.maximum(0.6 * c.thickness, 2.0 * size) + size


def easiest_seconds(cavity, melt, far, fastest_rate, shortest=0.05, longest=10.0):
    """The injection time with the least pressure for a channel as long as the way to the last place
    and, at every part of the way, with the section and the wall the part has there. Slower, the melt
    gets cold; faster, it has to be pushed harder. Not so fast that the shear rate at the wall is above
    fastest_rate (1/s), nor slower than machines are run (`longest`: in thick parts hardly anything sets). Returns (seconds, MPa, [(seconds, MPa)] of all that were tried).
    """
    import numpy as np

    c = cavity
    where = far[c.tets].mean(axis=1)
    known = np.isfinite(where)
    end = float(where[known].max())
    count = 24
    slot = np.minimum((where[known] / end * count).astype(int), count - 1)
    weight = np.bincount(slot, c.volumes[known], minlength=count)
    use = weight > 0

    def mean(values):
        return (
            np.bincount(slot, values[known] * c.volumes[known], minlength=count)[use] / weight[use]
        )

    long = end / count
    section = weight[use] / long
    half, length, d = mean(c.half), mean(c.length), np.minimum(mean(c.d), 2.0)
    ease, way = mean(c.ease), (np.flatnonzero(use) + 0.5) * long
    volume = float(weight.sum())
    after = volume - np.cumsum(weight)[use] + weight[use] / 2.0  # (what still has to pass)
    best, tried = None, []
    for seconds in np.geomspace(shortest, longest, 72):
        rate = volume / seconds / section * length / ease
        layer = 0.0
        if melt.cold is not None:
            layer = melt.cold.layer(seconds * after / volume, way, rate, half)
        needs = melt.softened(float((melt.stress(rate, d, layer) / length).sum() * long))
        tried.append((float(seconds), needs))
        if float(np.percentile(rate, 90)) > fastest_rate and seconds < longest * 0.99:
            continue
        if best is None or needs < best[1]:
            best = (float(seconds), needs)
    return best + (tried,)
