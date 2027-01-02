# SPDX-License-Identifier: LGPL-2.1-or-later
"""Lattices as numbers: a gyroid or a lattice of struts inside a closed triangle mesh, as one
closed triangle mesh (SOLID > MODIFY > Volumetric Lattice). No FreeCAD, no Qt: numpy alone, so it
also runs where SciPy and VTK are not (Quest). Spec: docs/fission180/dev/briefs/track-c.md.

How it works:

1. The body's own triangles are the outer skin and stay as they are, so sharp edges stay sharp.
2. The empty space inside is a formula, more than 0 where it is empty: the smaller of "how much
   deeper inside than the skin is thick" (Depth) and "how far outside the lattice" (Pattern). Both are
   lengths in mm. A lattice of walls (a gyroid) has two empty spaces, one on each side of the wall,
   and each is worked out by itself: so a wall thinner than the grid is still there, and still has
   its thickness.
3. The surface of each empty space is taken on a regular grid of points, layer by layer (Marcher:
   marching cubes with a table of our own, see TABLE). It closes, never crosses itself, and lies
   wholly inside the skin; turned inside out and put into the skin, both are one closed mesh and no
   mesh boolean is needed.
4. How thick a wall or strut must be for a solidity in percent is measured on one cell, at the
   grid used (Levels), so the triangles that come out have that solidity, not only the formula.
"""

import functools
import math

import numpy as np

from .lattice_blend_core import Blend
from .i18n import tr

WALLS = ("Gyroid", "Schwarz P", "Schwarz D", "2.5D X-Cell")
STRUTS = ("Cross", "X-Cell", "Octet")
SHAPES = (tr("Gyroid"), "Schwarz P", "Schwarz D", tr("Cross"), tr("X-Cell"), tr("2.5D X-Cell"), tr("Octet"))
SPACES = {"Gyroid": 2, "Schwarz P": 2, "Schwarz D": 2, "2.5D X-Cell": 4}  # (Pattern)
BEND = {"Gyroid": 0.35, "Schwarz P": 0.1, "Schwarz D": 0.46}
# how far the triangles may be from the true surface, in mm: what MESH > Tessellate means by the
# same words (export.REFINEMENT). A draft is what the dialog shows while its values change.
DEVIATION = {"Draft": 0.25, "Low": 0.127, "Medium": 0.0508, "High": 0.0254}
FEWEST = {"Draft": 7, "Low": 7, "Medium": 8, "High": 10}  # grid steps along a cell's side, at least
CURLY = {"Schwarz D": 1.3}  # these need so many times more of them
ACROSS = {"Draft": 1.0, "Low": 1.2, "Medium": 1.5, "High": 2.0}  # and across half a strut
# a wall is at least this part of a step thick: on a coarser grid the triangles of its two sides begin
# to cross (tried on 400,000 cubes of each shape: at 0.4 of a step for Schwarz D with 7 steps along the
# cell, 0.3 for the gyroid, 0.1 for Schwarz P); a draft is only looked at
THIN = {"Draft": 0.3, "Low": 0.6, "Medium": 0.6, "High": 0.6}
ROUND = 0.16  # the tightest bend of a gyroid's wall has about this part of the cell as its radius


class LatticeError(ValueError):
    """The lattice cannot be made; the text says why and what to try."""


def is_walls(shape):
    return shape in WALLS


# ------------------------------------------------------------------ the surface of a formula
# A cube's corner c is at (c & 1, c >> 1 & 1, c >> 2); its twelve edges, each from the lower corner.
EDGES = ((0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7))
# The triangles of a cube for each of the 256 ways its corners can be inside (bit c: corner c is),
# three edges each, counter-clockwise seen from outside. Our own (2026-12-23): on every side of the
# cube the inside corners that meet only across the diagonal stay apart, which both cubes at that
# side see the same way, so the surface closes; and of all ways to cut the outlines into triangles
# the one where, whatever the numbers at the corners, no two triangles cross and no cut lies in a side
# of the cube. test_lattice_core.py checks both for all 256.
# no-tr: begin
TABLE = (
    "- 048 095 589485 1a4 81a018 0951a4 9a85a91a5 15b 04815b 19b091 948b4914b a5b45a a5b85a058 a9b49a094 "
    "a9b89a 286 246042 095286 495694296 1a4286 61a216012 0951a4286 2a69a25a91a5 15b286 24604215b "
    "19b091286 246942b4914b 286a5b45a a5b65a256052 a9b49a094286 a9b69a296 279 048279 527025 475874278 "
    "1a4279 81a018279 5270251a4 2a87a25a71a5 15b279 04815b279 b2712b021 248742b4714b 279a5b45a "
    "a5b85a058279 b27a2b42a024 a7b87a278 879678 746947049 786587085 567465 1a4879678 61a716917019 "
    "7865870851a4 7a65a71a5 15b879678 74694704915b 786b8718b081 746b4714b a5b45a879678 967069a5b65a056 "
    "4ba0b4786b8708b a7b67a 36a 04836a 09536a 36a589485 436134 613816018 095436134 836938539135 15b36a "
    "04815b36a 19b09136a 948b4914b36a 564b6536b 35b653856058 39b693496094 968b6936b 38a283 34a243042 "
    "09538a283 495a9439a293 832438134 213012 095832438134 932539135 15b38a283 34a24304215b 19b09138a283 "
    "34a243942b4914b 584b8538b283 35b253052 83243839b493094 39b293 27936a 04827936a 52702536a "
    "47587427836a 436134279 613816018279 527025436134 782587836538135 15b27936a 04815b27936a b2712b02136a "
    "248742b4714b36a 279564b6536b 35b653856058279 6b34b6b2742b024 6b38b687b278 879a7837a 34a743947049 "
    "38a783587085 475a7437a 937839438134 713917019 184381783587085 537135 15b879a7837a 34a74394704915b "
    "38a783b8718b081 34a743b4714b b4534b879478374 93703935b053 08437b 37b 3b7 0483b7 0953b7 3b7589485 "
    "1a43b7 81a0183b7 0951a43b7 9a85a91a53b7 357153 048357153 397193091 948749347143 5a47a53a7 "
    "357a5385a058 397a9349a094 9a87a93a7 2863b7 2460423b7 0952863b7 4956942963b7 1a42863b7 61a2160123b7 "
    "0951a42863b7 2a69a25a91a53b7 357153286 246042357153 397193091286 246942749347143 2865a47a53a7 "
    "357a5365a256052 397a9349a094286 397a9369a296 93b239 04893b239 b2352b025 53b435834238 1a493b239 "
    "81a01893b239 b2352b0251a4 b2352b2a85a21a5 259352153 048259352153 123021 248342143 43a534935239 "
    "259352a5385a058 a2342a024 83a238 8b96b83b6 346b4394b049 386b8358b085 4b56b43b6 1a48b96b83b6 "
    "b6396b61a916019 386b8358b0851a4 b6356b5a61a5 859658356153 531935346943049 386183081 346143 "
    "6983965a49a53a9 0593a6 43a034386083 3a6 7ab6a7 0487ab6a7 0957ab6a7 5894857ab6a7 6b74b61b4 "
    "71b617816018 0956b74b61b4 5891856b78b61b8 657a5615a 048657a5615a 697a9619a091 a7617a948749147 657456 "
    "657856058 697496094 789687 b8a78b287 b4a74b247042 095b8a78b287 7ab2a7495a9429a 2b78b24b81b4 "
    "71b217012 0952b78b24b81b4 5291252b71b2 257852a5815a 7157a174a247042 a28a72a9719a091 14a297 584785287 "
    "257052 872478497094 297 b6a96b269 048b6a96b269 a26b2a52b025 854258b6a56b265 2b96b24b61b4 "
    "91b219612816018 426124b2152b025 1b5268 259652a5615a 048259652a5615a a2612a021 a2612a248142 564965269 "
    "259652856058 426024 268 9ab8a9 b4a94b049 b8a58b085 5ab4a5 8b94b81b4 91b019 184b8158b085 1b5 "
    "859a5815a 5a19a594a049 18a081 14a 859458 059 084 - "
)
# no-tr: end


def _table():
    rows = "".join(TABLE).split()
    most = max(len(r) for r in rows) // 3
    count = np.array([0 if r == "-" else len(r) // 3 for r in rows], dtype=np.int64)
    edges = np.zeros((256, most, 3), dtype=np.int64)
    for code, row in enumerate(rows):
        for k in range(count[code]):
            edges[code, k] = [int(x, 16) for x in row[3 * k : 3 * k + 3]]
    return count, edges


COUNT, TRIANGLES = _table()
NEAR_CORNER = 0.02  # a point of the surface stays this part of a step off the grid's points: no triangle
# is so small that it vanishes in the single precision numbers of FreeCAD's meshes and of STL files


class Marcher:
    """The surface where a formula is 0, from its values on layers of grid points, bottom to top.
    What is more than 0 is inside; the first and the last layer, and the rim of each, must not be."""

    def __init__(self, nx, ny):
        self.nx, self.ny = nx, ny
        self.points, self.faces = [], []
        self.count = 0
        self.k = 0
        self.below = None
        self.wanted = None  # which of the cubes under the next layer to do (all), [j, i]
        flat = nx * ny
        # the numbers of the points on the grid's edges: x edges of the layer below and of this one,
        # y edges of both, and the edges between the two
        self.ids = np.zeros(5 * flat, dtype=np.int64)
        table = []
        for a, b in EDGES:
            axis, dx, dy, dz = {1: 0, 2: 1, 4: 2}[b - a], a & 1, a >> 1 & 1, a >> 2
            which = 4 if axis == 2 else 2 * axis + dz
            table.append(which * flat + dy * nx + dx)
        self.at = np.array(table)[TRIANGLES]

    def _new(self, which, at, fraction, axis, k):
        """The points on some edges: at grid point `at`, `fraction` of a step along the axis."""
        if not len(at):
            return
        fraction = np.clip(fraction, NEAR_CORNER, 1.0 - NEAR_CORNER)
        p = np.empty((len(at), 3), dtype=np.float32)
        p[:, 0], p[:, 1], p[:, 2] = at % self.nx, at // self.nx, k
        p[:, axis] += fraction
        self.ids[which * self.nx * self.ny + at] = np.arange(self.count, self.count + len(at))
        self.points.append(p)
        self.count += len(at)

    def layer(self, f):
        """The next layer: f[j, i] at x = i, y = j (in steps)."""
        nx, ny, flat = self.nx, self.ny, self.nx * self.ny
        f = np.asarray(f, dtype=np.float32).reshape(ny, nx)
        inside = f > 0
        quiet = not inside.any()
        if self.below is not None and self.below[2] and quiet:  # (nothing here, nothing below)
            self.below = (f, inside, quiet)
            self.k += 1
            return
        ids, v = self.ids, f.reshape(-1)
        ids[0:flat] = ids[flat : 2 * flat]
        ids[2 * flat : 3 * flat] = ids[3 * flat : 4 * flat]
        if not quiet:
            at = np.flatnonzero(inside[:, :-1] != inside[:, 1:])
            at += at // (nx - 1)
            self._new(1, at, v[at] / (v[at] - v[at + 1]), 0, self.k)
            at = np.flatnonzero(inside[:-1] != inside[1:])
            self._new(3, at, v[at] / (v[at] - v[at + nx]), 1, self.k)
        if self.below is not None:
            self._between(v, inside)
        self.below = (f, inside, quiet)
        self.k += 1

    def _between(self, v, inside):
        under, was = self.below[0].reshape(-1), self.below[1]
        at = np.flatnonzero(was != inside)
        self._new(4, at, under[at] / (under[at] - v[at]), 2, self.k - 1)
        low = was.view(np.uint8)
        up = inside.view(np.uint8)
        code = low[:-1, :-1] | low[:-1, 1:] << 1 | low[1:, :-1] << 2 | low[1:, 1:] << 3
        code = code | up[:-1, :-1] << 4 | up[:-1, 1:] << 5 | up[1:, :-1] << 6 | up[1:, 1:] << 7
        code = code.reshape(-1)
        if self.wanted is not None:
            code = np.where(self.wanted.reshape(-1), code, 0)
        at = np.flatnonzero((code != 0) & (code != 255))
        if not len(at):
            return
        code = code[at]
        at += at // (self.nx - 1)
        many = COUNT[code]
        for k in range(TRIANGLES.shape[1]):
            some = many > k
            if not some.any():
                break
            self.faces.append(self.ids[self.at[code[some], k] + at[some][:, None]].astype(np.int32))

    def result(self):
        """(points in steps, faces) of the whole surface, seen from outside counter-clockwise."""
        if not self.faces:
            return np.zeros((0, 3), dtype=np.float32), np.zeros((0, 3), dtype=np.int32)
        return np.concatenate(self.points), np.concatenate(self.faces)


# ------------------------------------------------------------------ the cells
class Pattern:
    """The lattice as lengths in mm at any point: one for each kind of empty space it has. In an empty
    space its length says how far the point is from the middle of the walls round it, or from the axis
    of the nearest strut; elsewhere it is smaller (less than 0 across a wall). So what is empty is
    where one of them is more than half a wall's thickness, or a strut's radius. Struts leave one empty
    space, a gyroid two (one on each side of its wall), crossing walls four, honeycombs three (no
    two of one kind meet at a wall).

    `size`: the cell's (x, y, z); `origin`: where a corner of a cell is; `turn`: a 3 x 3 rotation
    whose columns are the cell's own directions."""

    def __init__(self, shape, size, origin=(0.0, 0.0, 0.0), turn=None):
        if shape not in SHAPES:
            raise LatticeError("There is no cell shape %s." % shape)  # no-tr
        self.shape = shape
        self.walls = is_walls(shape)
        self.spaces = SPACES.get(shape, 1)
        self.size = tuple(float(s) for s in size)
        if not min(self.size) > 0:
            raise LatticeError(tr("The cell size must be more than 0."))
        self.origin = np.asarray(origin, dtype=float)
        self.turn = np.eye(3) if turn is None else np.asarray(turn, dtype=float)

    def at(self, x, y, z):
        """At the points (x, y, z): arrays, or numbers, that go together."""
        x, y, z = x - self.origin[0], y - self.origin[1], z - self.origin[2]
        t = self.turn
        if not np.array_equal(t, np.eye(3)):
            x, y, z = (t[0, i] * x + t[1, i] * y + t[2, i] * z for i in range(3))
        return self.own(x, y, z)

    def own(self, x, y, z):
        """`at` in the cell's own directions."""
        if self.shape in ("Gyroid", "Schwarz P", "Schwarz D"):
            s = self._wave(x, y, z)
            return [s, -s]
        if self.shape == "2.5D X-Cell":
            return self._crossing(x, y)
        return [self._strut(x, y, z)]

    def _wave(self, x, y, z):
        # From the formula's value and how fast it changes to the distance from the wall's middle (so a
        # wall has the same thickness everywhere, which the formula alone does not give): straight
        # away from such a surface its formula runs about like a sine, `bend` says how quickly. (The
        # three numbers were set so that walls of up to a fifth of the cell fill what the tube formula
        # for minimal surfaces says, within 1 %: test_lattice_core.py.)
        wave = [2.0 * math.pi / s for s in self.size]
        su, sv, sw = np.sin(wave[0] * x), np.sin(wave[1] * y), np.sin(wave[2] * z)
        cu, cv, cw = np.cos(wave[0] * x), np.cos(wave[1] * y), np.cos(wave[2] * z)
        if self.shape == "Gyroid":
            g = su * cv + sv * cw + sw * cu
            gu, gv, gw = cu * cv - sw * su, cv * cw - su * sv, cw * cu - sv * sw
        elif self.shape == "Schwarz P":
            g = cu + cv + cw
            gu, gv, gw = su, sv, sw
        else:
            g = su * sv * sw + su * cv * cw + cu * sv * cw + cu * cv * sw
            gu = cu * sv * sw + cu * cv * cw - su * sv * cw - su * cv * sw
            gv = su * cv * sw - su * sv * cw + cu * cv * cw - cu * sv * sw
            gw = su * sv * cw - su * cv * sw - cu * sv * sw + cu * cv * cw
        bend = math.sqrt(BEND[self.shape] * sum(w * w for w in wave))
        steep = np.sqrt((wave[0] * gu) ** 2 + (wave[1] * gv) ** 2 + (wave[2] * gw) ** 2)
        return np.arctan2(bend * g, steep) / bend

    def _crossing(self, x, y):
        # walls along both diagonals of the cell, standing up: how far from the walls of each
        # direction, more than 0 and less than 0 by turns from one wall to the next
        a, b = self.size[0], self.size[1]
        high = 0.5 * a * b / math.hypot(a, b)
        one = _zigzag(x / a + y / b) * high
        other = _zigzag(x / a - y / b) * high
        return [np.minimum(i * one, j * other) for i in (1, -1) for j in (1, -1)]

    def _strut(self, x, y, z):
        # every cell here is its own mirror image about its middle and its sides: one eighth is enough
        a, b, c = self.size
        x, y, z = x / a, y / b, z / c
        if self.shape == "Cross":  # (the struts meet in the middle of the cell)
            x, y, z = x - 0.5, y - 0.5, z - 0.5
        x, y = np.abs(x - np.round(x)) * a, np.abs(y - np.round(y)) * b
        z = np.abs(z - np.round(z)) * c
        if self.shape == "Cross":
            xx, yy, zz = x * x, y * y, z * z
            return np.sqrt(np.minimum(np.minimum(yy + zz, xx + zz), xx + yy))
        half = np.array([a, b, c]) / 2.0
        if self.shape == "X-Cell":
            return np.sqrt(_from_segment(x, y, z, (0, 0, 0), half))
        ends = np.array([(0, 0, 0), (1, 1, 0), (1, 0, 1), (0, 1, 1)]) * half
        best = None
        for i in range(4):
            for j in range(i):
                far = _from_segment(x, y, z, ends[j], ends[i])
                best = far if best is None else np.minimum(best, far)
        return np.sqrt(best)


def _zigzag(t):
    """0 at every whole number, up to 1 and down to -1 by turns in between."""
    t = t - 2.0 * np.floor(0.5 * t)
    return np.where(t < 1.0, 1.0 - np.abs(2.0 * t - 1.0), np.abs(2.0 * t - 3.0) - 1.0)


def _from_segment(x, y, z, start, end):
    """The squared distance of points from a line between two."""
    d = [float(e) - float(s) for s, e in zip(start, end)]
    x, y, z = x - float(start[0]), y - float(start[1]), z - float(start[2])
    t = np.clip((x * d[0] + y * d[1] + z * d[2]) / sum(v * v for v in d), 0.0, 1.0)
    x, y, z = x - t * d[0], y - t * d[1], z - t * d[2]
    return x * x + y * y + z * z


# ------------------------------------------------------------------ how solid
def _filled(f):
    """What part of a cell is more than 0 in the surface Marcher makes of it: f[k, j, i] on the
    grid points of one cell, which goes on the same way on all sides."""
    nz, ny, nx = f.shape
    m = Marcher(nx + 1, ny + 1)
    for k in range(nz + 1):
        m.layer(np.pad(f[k % nz], ((0, 1), (0, 1)), mode="wrap"))
    p, faces = m.result()
    if not len(faces):
        return float(np.mean(f > 0))
    # (the volume of a piece in one cube of the grid: its surface against the x direction, counted
    # from the cube's own side; and its share of the cube's far side)
    a, b, c = (p[faces[:, k]].astype(float) for k in range(3))
    push = 0.5 * np.cross(b - a, c - a)[:, 0]
    x = (a + b + c)[:, 0] / 3.0
    total = float(((x - np.floor(x)) * push).sum())
    for i in range(nx):
        total += _side(f[:, :, i])
    return total / f.size


def _side(f):
    """The area of what is more than 0 on one side of a cell, as the surface cuts it there."""
    v = [f, np.roll(f, -1, 1), np.roll(np.roll(f, -1, 1), -1, 0), np.roll(f, -1, 0)]
    into = [q > 0 for q in v]
    many = sum(q.astype(np.int8) for q in into)

    def way(i, j):
        i, j = i % 4, j % 4
        gap = v[i] - v[j]
        return np.clip(v[i] / np.where(gap != 0, gap, 1.0), NEAR_CORNER, 1.0 - NEAR_CORNER)

    area = np.where(many == 4, 1.0, 0.0)
    for i in range(4):
        before, after, across = into[i - 1], into[(i + 1) % 4], into[(i + 2) % 4]
        corner = 0.5 * way(i, i - 1) * way(i, i + 1)
        area += np.where(into[i] & ~before & ~after, corner, 0.0)
        area += np.where(~into[i] & before & after & across, 1.0 - corner, 0.0)
        half = 0.5 * (way(i, i - 1) + way(i + 1, i + 2))
        area += np.where(into[i] & after & ~before & ~across, half, 0.0)
    return float(area.sum())


@functools.lru_cache(maxsize=64)  # (a dialog asks for the same one again and again)
def _levels(shape, size, n, first, rows=20):
    """The table Levels reads: one cell with n points each way, the first of them at `first` in it."""
    x, y, z = ((np.arange(n[i]) / n[i]) * size[i] + first[i] for i in range(3))
    spaces = [
        np.broadcast_to(s, (n[2], n[1], n[0])).astype(float)
        for s in Pattern(shape, size).own(x[None, None, :], y[None, :, None], z[:, None, None])
    ]
    level = np.linspace(0.0, max(float(s.max()) for s in spaces), rows + 1)
    share = [0.0] + [1.0 - sum(_filled(s - c) for s in spaces) for c in level[1:]]
    share[-1] = 1.0
    # (never falling, or it could not be read the other way round)
    return level, np.maximum.accumulate(np.clip(share, 0.0, 1.0))


class Levels:
    """Solidity (0..1) and half the wall's thickness, or the strut's radius, in mm: one from the
    other, as the grid of this step (mm) with its first point at `start` makes them."""

    def __init__(self, pattern, step, start=(0.0, 0.0, 0.0)):
        n = tuple(max(4, min(44, int(round(s / step)))) for s in pattern.size)
        first = tuple(round(float(a - o), 9) for a, o in zip(start, pattern.origin))
        self.level, self.share = _levels(pattern.shape, tuple(map(float, pattern.size)), n, first)

    def level_of(self, share):
        grow = np.arange(len(self.share)) * 1e-9
        return np.interp(share, self.share + grow, self.level)

    def share_of(self, level):
        return np.interp(level, self.level, self.share)


# ------------------------------------------------------------------ inside the body
class Grid:
    """Points at `start` + step * (i, j, k), n of them each way."""

    def __init__(self, start, step, n):
        self.start, self.step = np.asarray(start, dtype=float), float(step)
        self.n = tuple(int(v) for v in n)

    def axis(self, i):
        return self.start[i] + self.step * np.arange(self.n[i])

    def count(self):
        return self.n[0] * self.n[1] * self.n[2]


PAIRS = 1 << 21  # worked on in one go


def _spread(count):
    """(which one, how many of its own before) for each of count[0] + count[1] + ... things."""
    who = np.repeat(np.arange(len(count)), count)
    return who, np.arange(len(who)) - np.repeat(np.cumsum(count) - count, count)


def winding(points, faces, grid):
    """How often the closed mesh goes round each grid point: [k, j, i], 0 outside. Counted along the
    lines of grid points that run up: a point has as many of the mesh's faces under it that let it in
    as that let it out, but for those round it. An edge two faces share counts for one of them."""
    p = (np.asarray(points, dtype=float) - grid.start) / grid.step
    f = np.asarray(faces, dtype=np.int64)
    nx, ny, nz = grid.n
    steps = np.zeros((nz + 1) * ny * nx, dtype=np.int8)
    lo, hi = p[f].min(axis=1), p[f].max(axis=1)
    i0 = np.clip(np.ceil(lo[:, :2]), 0, None).astype(np.int64)
    i1 = np.minimum(np.floor(hi[:, :2]), [nx - 1, ny - 1]).astype(np.int64)
    wide = np.clip(i1 - i0 + 1, 0, None)
    count = wide[:, 0] * wide[:, 1]
    first = 0
    ends = np.cumsum(count)
    while first < len(f):
        base = ends[first - 1] if first else 0
        last = max(first + 1, int(np.searchsorted(ends, base + PAIRS, side="right")))
        who, own = _spread(count[first:last])
        who += first
        first = last
        if not len(who):
            continue
        x = i0[who, 0] + own % wide[who, 0]
        y = i0[who, 1] + own // wide[who, 0]
        corners, sides = f[who], []
        for k in range(3):
            a, b = corners[:, k], corners[:, (k + 1) % 3]
            low, high = np.minimum(a, b), np.maximum(a, b)
            s = (p[high, 0] - p[low, 0]) * (y - p[low, 1]) - (p[high, 1] - p[low, 1]) * (x - p[low, 0])
            sides.append((np.where(a < b, s, -s), np.where(s == 0, a < b, (s > 0) == (a < b))))
        turn = sides[0][1]
        hit = (sides[1][1] == turn) & (sides[2][1] == turn)
        weight = [s[0][hit] for s in sides]
        whole = weight[0] + weight[1] + weight[2]
        z = p[corners[hit], 2]
        some = whole != 0
        high = np.where(
            some,
            (weight[1] * z[:, 0] + weight[2] * z[:, 1] + weight[0] * z[:, 2])
            / np.where(some, whole, 1.0),
            z.mean(axis=1),
        )
        k = np.clip(np.ceil(high), 0, nz).astype(np.int64)
        np.add.at(steps, k * (nx * ny) + y[hit] * nx + x[hit], np.where(turn[hit], -1, 1).astype(np.int8))
    return np.cumsum(steps.reshape(nz + 1, ny, nx)[:nz], axis=0, dtype=np.int8)


def samples(points, faces, apart):
    """Points on the faces, none of a face's points farther than about `apart` from one of them:
    (points, which face each is on)."""
    p, f = np.asarray(points, dtype=float), np.asarray(faces, dtype=np.int64)
    t = p[f]
    long = np.stack([np.linalg.norm(t[:, (k + 1) % 3] - t[:, k], axis=1) for k in range(3)], axis=1)
    k = long.argmax(axis=1)
    all_ = np.arange(len(f))
    a, b, c = t[all_, k], t[all_, (k + 1) % 3], t[all_, (k + 2) % 3]  # a-b is the longest side
    base = np.maximum(long[all_, k], 1e-300)
    height = np.linalg.norm(np.cross(b - a, c - a), axis=1) / base
    # (columns that stand on the longest side, each as high as the triangle is there: rows along it left the
    # sharp ends of a long thin triangle without a point, and the lattice came out through the skin there)
    foot = np.clip(np.einsum("ij,ij->i", b - a, c - a) / base**2, 0.0, 1.0)
    who, own = _spread(np.maximum(1, np.ceil(base / apart)).astype(np.int64))
    along = (own + 0.5) / np.maximum(1, np.ceil(base / apart))[who]
    left = along < foot[who]
    high = np.where(left, along / np.where(left, foot[who], 1.0), (1.0 - along) / np.where(left, 1.0, 1.0 - foot[who]))
    many = np.maximum(1, np.ceil(height[who] * high / apart)).astype(np.int64)
    column, place = _spread(many)
    who, along = who[column], along[column]
    up = high[column] * (place + 0.5) / many[column]
    # (up the column: towards c, and back along the longest side by as much as c's foot is off the column)
    at = a[who] + (b[who] - a[who]) * (along - up * foot[who])[:, None] + (c[who] - a[who]) * up[:, None]
    return at, who


BLOCK = 8  # grid points along a side of a block (Depth)
FAR = 1e6


class Depth:
    """How deep the grid's points are inside the closed mesh, less `skin`, in mm: right to a small
    part of a step where that is less than about a step (where the skin's inner side is), elsewhere
    only on the right side of it (`reach` more makes it right up to that much deeper).

    `skinned`: which faces have a skin (all). Beyond the others the skin goes on as it is: outside the
    body, what is behind the plane of the nearest face with a skin counts as inside it."""

    def __init__(self, points, faces, grid, skin, reach=0.0, skinned=None):
        self.grid, self.skin = grid, float(skin)
        self.points, self.faces = np.asarray(points, dtype=float), np.asarray(faces, dtype=np.int64)
        self.inside = winding(points, faces, grid) > 0
        self.band = 1.05 * grid.step
        self.reach = self.skin + self.band + max(0.0, float(reach))
        self.open = skinned is not None and not np.all(skinned)
        if self.open:
            self.faces = self.faces[np.asarray(skinned, dtype=bool)]
        apart = min(grid.step, max(0.75 * self.skin, 0.5 * grid.step))
        at, self.on = samples(points, self.faces, apart)
        self.at = (at - grid.start) / grid.step
        self._pairs()

    def _pairs(self):
        """Which samples are near enough to which blocks."""
        reach = self.reach / self.grid.step + 0.6
        n = [(v + BLOCK - 1) // BLOCK for v in self.grid.n]
        self.blocks = n
        lo = np.clip(np.floor((self.at - reach) / BLOCK), 0, None).astype(np.int64)
        hi = np.minimum(np.floor((self.at + reach) / BLOCK), np.array(n) - 1).astype(np.int64)
        wide = np.clip(hi - lo + 1, 0, None)
        count = wide.prod(axis=1)
        keys, owners = [], []
        ends, first = np.cumsum(count), 0
        while first < len(count):
            base = ends[first - 1] if first else 0
            last = max(first + 1, int(np.searchsorted(ends, base + PAIRS, side="right")))
            who, own = _spread(count[first:last])
            who += first
            first = last
            x = lo[who, 0] + own % wide[who, 0]
            y = lo[who, 1] + own // wide[who, 0] % wide[who, 1]
            z = lo[who, 2] + own // (wide[who, 0] * wide[who, 1])
            cell = np.stack([x, y, z], axis=1) * BLOCK
            q = self.at[who]
            off = q - np.clip(q, cell, cell + BLOCK - 1)
            near = np.einsum("ij,ij->i", off, off) <= reach * reach
            keys.append((x + n[0] * (y + n[1] * z))[near])
            owners.append(who[near])
        keys, owners = np.concatenate(keys), np.concatenate(owners)
        order = np.argsort(keys, kind="stable")
        self.keys, self.owners = keys[order], owners[order]

    def _places(self, at, first):
        """The points with these numbers in a slab whose first layer is `first`."""
        nx, ny, _nz = self.grid.n
        q = np.stack([at % nx, at // nx % ny, first + at // (nx * ny)], axis=1)
        return self.grid.start + self.grid.step * q

    def slab(self, number):
        """The layers of the blocks' row `number`: [k, j, i]."""
        nx, ny, nz = self.grid.n
        bx, by, _bz = self.blocks
        first, last = number * BLOCK, min(nz, (number + 1) * BLOCK)
        inside = self.inside[first:last]
        out = np.where(inside | self.open, np.float32(FAR), np.float32(-FAR))
        base = number * bx * by
        a, b = np.searchsorted(self.keys, [base, base + bx * by])
        if a == b:
            return out
        keys, starts = np.unique(self.keys[a:b], return_index=True)
        ends = np.append(starts[1:], b - a)

        def one(job):
            key, start, end = job
            j0, i0 = (key - base) // bx * BLOCK, (key - base) % bx * BLOCK
            j1, i1 = min(ny, j0 + BLOCK), min(nx, i0 + BLOCK)
            s = self.at[self.owners[a + start : a + end]]
            # (the squares along x, y and z by themselves: three small tables and two sums)
            square = [
                ((np.arange(n0, n1)[:, None] - s[None, :, axis]) ** 2).astype(np.float32)
                for axis, (n0, n1) in enumerate(((i0, i1), (j0, j1), (first, last)))
            ]
            flat = (square[2][:, None] + square[1][None]).reshape(-1, 1, len(s))
            d2 = (flat + square[0][None]).reshape(-1, len(s))
            best = d2.argmin(axis=1)
            near = np.sqrt(d2[np.arange(len(best)), best])
            at = (np.arange(last - first)[:, None] * ny + np.arange(j0, j1)).reshape(-1, 1) * nx
            at = (at + np.arange(i0, i1)).reshape(-1)
            return at, self.on[self.owners[a + start + best]], near

        found = [one(job) for job in zip(keys.tolist(), starts.tolist(), ends.tolist())]
        at = np.concatenate([x[0] for x in found])
        on = np.concatenate([x[1] for x in found])
        near = np.concatenate([x[2] for x in found]) * self.grid.step
        within = inside.reshape(-1)[at]
        depth = np.where(within, near, -near)
        # (only near the skin's inner side does it have to be exact)
        near_it = (depth > self.skin - 1.5 * self.band) & (depth < self.reach + 0.5 * self.band)
        some = np.flatnonzero(near_it & (within | (not self.open)))
        exact = _to_triangles(self._places(at[some], first), self.points[self.faces[on[some]]])
        depth[some] = np.where(within[some], exact, -exact)
        if self.open:
            some = np.flatnonzero(~within)
            depth[some] = _behind(
                self._places(at[some], first), self.points[self.faces[on[some]]])
        out.reshape(-1)[at] = (depth - self.skin).astype(np.float32)
        return out


def _behind(p, t):
    """How far each point is behind the plane of its triangle, or, in front of it, less than 0: how far
    it is from the triangle."""
    from . import mesh_distance_core

    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-300)[:, None]
    gap = p - mesh_distance_core._closest(p, t)
    front = np.einsum("ij,ij->i", gap, n)
    return np.where(front < 0, -front, -np.linalg.norm(gap, axis=1))


def _to_triangles(p, t, chunk=200000):
    """How far each point is from its triangle (n, 3, 3)."""
    from . import mesh_distance_core

    out = np.empty(len(p))
    for k in range(0, len(p), chunk):
        part = slice(k, k + chunk)
        out[part] = np.sqrt(mesh_distance_core._distance2(p[part], t[part]))
    return out


# ------------------------------------------------------------------ denser here than there
class Even:
    """The same everywhere."""

    def __init__(self, value):
        self.low = self.high = self.value = float(value)

    def layer(self, _grid, _k):
        return self.value


class Along:
    """From one value to another along a direction: `first` where a point is `begin` far along it (and
    before that), `last` from `end` on."""

    def __init__(self, first, last, direction, begin, end):
        self.first, self.last = float(first), float(last)
        self.low, self.high = sorted((self.first, self.last))
        d = np.asarray(direction, dtype=float)
        length = float(np.linalg.norm(d))
        if length < 1e-12:
            raise LatticeError(tr("The direction of the change has no length."))
        if not end > begin:
            raise LatticeError(tr("The change of density needs some length to happen in."))
        self.direction, self.begin, self.end = d / length, float(begin), float(end)

    def layer(self, grid, k):
        d = self.direction
        far = d[0] * grid.axis(0)[None, :] + d[1] * grid.axis(1)[:, None]
        far = far + d[2] * (grid.start[2] + grid.step * k)
        part = np.clip((far - self.begin) / (self.end - self.begin), 0.0, 1.0)
        return self.first + (self.last - self.first) * part


NODES = 40  # points along the longest side where a slowly changing value is worked out


class Between:
    """A value worked out on a coarse grid of points and read in between: `value(points)` for an
    (n, 3) array."""

    def __init__(self, lo, hi, value):
        lo, hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)
        step = max(float((hi - lo).max()) / NODES, 1e-9)
        n = np.maximum(2, np.ceil((hi - lo) / step).astype(int) + 1)
        self.grid = Grid(lo, step, n)
        x, y = np.meshgrid(self.grid.axis(0), self.grid.axis(1))
        self.nodes = np.empty((n[2], n[1], n[0]), dtype=np.float32)
        for k in range(n[2]):
            z = np.full(x.size, lo[2] + step * k)
            self.nodes[k] = value(np.stack([x.ravel(), y.ravel(), z], axis=1)).reshape(x.shape)
        self.low, self.high = float(self.nodes.min()), float(self.nodes.max())

    def _where(self, axis, at):
        n = self.grid.n[axis]
        t = np.clip((np.asarray(at) - self.grid.start[axis]) / self.grid.step, 0.0, n - 1.0)
        i = np.minimum(t.astype(int), n - 2)
        return i, t - i

    def layer(self, grid, k):
        i, t = self._where(2, grid.start[2] + grid.step * k)
        flat = self.nodes[i] * (1.0 - t) + self.nodes[i + 1] * t
        i, t = self._where(1, grid.axis(1))
        flat = flat[i] * (1.0 - t)[:, None] + flat[i + 1] * t[:, None]
        i, t = self._where(0, grid.axis(0))
        return flat[:, i] * (1.0 - t) + flat[:, i + 1] * t


ENOUGH = 20000  # samples of a surface that `distances` looks at


def distances(points, faces, step):
    """A function: how far any (n, 3) points are from some faces, right to a small part of `step`."""
    at, on = samples(points, faces, step)
    side = 0.25 * step
    while len(at) > ENOUGH:  # (a round body has very many small faces: one in each little cube will do)
        cube = np.floor((at - at.min(axis=0)) / side).astype(np.int64)
        many = cube.max(axis=0) + 1
        first = np.unique(cube[:, 0] + many[0] * (cube[:, 1] + many[1] * cube[:, 2]), return_index=True)[1]
        at, on, side = at[first], on[first], 1.3 * side
    corners = np.asarray(points, dtype=float)[np.asarray(faces, dtype=np.int64)]

    middle = at.mean(axis=0)
    near = (at - middle).astype(np.float32)
    square = np.einsum("ij,ij->i", near, near)
    # (used again and again: new memory is slow; and no matrix product: its threads get in each other's
    # way on a busy computer)
    room = np.empty((64, len(at)), dtype=np.float32)
    part = np.empty_like(room)

    def far(p):
        best = np.empty(len(p), dtype=np.int64)
        for k in range(0, len(p), len(room)):
            q = -2.0 * (p[k : k + len(room)] - middle).astype(np.float32)
            d2 = np.multiply.outer(q[:, 0], near[:, 0], out=room[: len(q)])
            d2 += np.multiply.outer(q[:, 1], near[:, 1], out=part[: len(q)])
            d2 += np.multiply.outer(q[:, 2], near[:, 2], out=part[: len(q)])
            d2 += square
            best[k : k + len(q)] = d2.argmin(axis=1)
        return _to_triangles(p, corners[on[best]])

    return far


def by_depth(points, faces, first, last, length, skin):
    """From `first` at the skin's inner side to `last` from `length` deeper on."""
    if not length > 0:
        raise LatticeError(tr("The distance over which the density changes must be more than 0."))
    p = np.asarray(points, dtype=float)
    lo, hi = p.min(axis=0), p.max(axis=0)
    far = distances(p, faces, max(float((hi - lo).max()) / NODES, 1e-9))

    def value(q):
        return first + (last - first) * np.clip((far(q) - skin) / length, 0.0, 1.0)

    return Between(lo, hi, value)


def between_faces(one, other, first, last, lo, hi):
    """From `first` on some faces to `last` on some others, by how far a point is from both; `one` and
    `other`: (points, faces)."""
    step = max(float((np.asarray(hi) - np.asarray(lo)).max()) / NODES, 1e-9)
    near, away = distances(*one, step), distances(*other, step)

    def value(q):
        a, b = near(q), away(q)
        return first + (last - first) * a / np.maximum(a + b, 1e-12)

    return Between(lo, hi, value)


# ------------------------------------------------------------------ all of it
MOST = 12e6  # triangles: more of them hardly a slicer reads, and they take about 5 GB while they are made
MOST_MEMORY = 6.0  # GB: what the biggest lattices of 12 million triangles take, and a little more
PHASE = (0.137, 0.291, 0.413)  # (the grid's points lie on none of the round numbers a part has)


def grid_step(pattern, refinement, thinnest, skin, blend=0.0):
    """The distance of the grid's points: a whole part of the cell, so small that the triangles stay
    within the refinement's deviation (a chord of length h is h^2 / 8 r off an arc of radius r), and
    fine enough for the cell, for its thinnest strut (radius `thinnest`) or wall (twice that), for
    the skin and for the blend into it."""
    if refinement not in DEVIATION:
        raise LatticeError("There is no refinement %s." % refinement)  # no-tr
    small = min(pattern.size)
    off = DEVIATION[refinement]
    step = small / (FEWEST[refinement] * CURLY.get(pattern.shape, 1.0))
    if not pattern.walls:
        step = min(step, thinnest / ACROSS[refinement], math.sqrt(8.0 * off * thinnest))
    else:
        step = min(step, 2.0 * thinnest / THIN[refinement])
        if pattern.shape in BEND:
            step = min(step, math.sqrt(8.0 * off * ROUND * small))
    if skin > 0:
        step = min(step, 1.5 * skin)
    if blend > 0 and refinement != "Draft" and (1.0 - math.sqrt(0.5)) * blend > off:
        # (a smaller one is within the deviation as it is; and never more than 8 times the points)
        step = max(min(step, math.sqrt(8.0 * off * blend), blend / 1.5), 0.5 * step)
    return small / math.ceil(small / step - 1e-9)


def _thinnest(pattern, value, thickness):
    """Half the thinnest wall, or the radius of the thinnest strut."""
    if thickness:
        return 0.5 * value
    return float(Levels(pattern, min(pattern.size) / 24.0).level_of(value))


def thick(pattern, density, thickness, step, part=1.0):
    """(thinnest, thickest) of the lattice's walls or struts, in mm, on a grid of this step. `part`: how much
    of the solidity is theirs (the blend at the skin has the rest: _part_of)."""
    if thickness:
        return density.low, density.high
    levels = Levels(pattern, step)
    return 2.0 * float(levels.level_of(part * density.low)), 2.0 * float(levels.level_of(part * density.high))


def estimate(pattern, refinement, low, high, thickness, skin, volume, sides, open_=0.0, hollow=False,
             area=None, outside=None, blend=0.0, part=1.0):
    """About how many (grid points, triangles) a lattice in a body of this volume and these sides
    comes to, before it is made; `low`, `high`: its density; `open_`: the part of the body's surface
    that has no skin. `hollow`: it goes into a closed hollow (fill_hollows). `area`: the body's surface
    (None: as if it were about a box); `outside`: the density at the faces (the middle one). `part`: how much of
    its solidity the `blend` leaves the lattice (part_left)."""
    if not thickness:
        low, high, outside = part * low, part * high, None if outside is None else part * outside
    step = grid_step(pattern, refinement, _thinnest(pattern, low, thickness), skin, blend)
    levels = Levels(pattern, step)
    at = 0.25 * (low + high) if thickness else float(levels.level_of(0.5 * (low + high)))
    # the walls' surface in a piece of the lattice: how fast its filled part grows with half their
    # thickness; and where the skin cuts the empty spaces off, its inner side
    under, over = max(at - 0.02 * min(pattern.size), 0.0), at + 0.02 * min(pattern.size)
    grown = float(levels.share_of(over) - levels.share_of(under)) / (over - under)
    a, b, c = sides = np.asarray(sides, dtype=float)
    inner = np.maximum(sides - 2.0 * skin, 0.0)
    if area and volume > 0:  # (right for a box and a ball; a frame has far more surface than its box)
        part = max(0.0, 1.0 - area * skin / (3.0 * volume))
        region, round_ = volume * part**3, area * part**2
    else:
        region = volume * float(np.prod(inner / sides))
        round_ = 2.0 * (a * b + b * c + c * a) * (region / float(np.prod(sides))) ** (2.0 / 3.0)
    share = float(levels.share_of(at if outside is None else 0.5 * outside if thickness else levels.level_of(outside)))
    inside = (IN_A_STEP[0] + (IN_A_STEP[1] - IN_A_STEP[0]) * open_) * grown * region
    behind = SKIN_A_STEP[1 if open_ else 0] * (1.0 - open_) * round_ * (1.0 - share)
    cut = open_ * round_ * (CUT_A_STEP[0] * (1.0 - share if hollow else share) + CUT_A_STEP[1] * grown * step)
    return float(np.prod(sides / step)), (inside + behind + cut) / step**2


# Triangles for a piece of surface of one step by one step, measured on 119 lattices in 20 bodies, flat, round
# and slanted (2026-12-23): right within a factor of 1.5 for all of more than 15,000 triangles.
IN_A_STEP = (3.0, 2.65)  # the walls and struts themselves, with a skin and without
SKIN_A_STEP = (1.3, 4.5)  # the skin's inner side: all round, and where some faces are open
CUT_A_STEP = (9.0, 12.5)  # the body's faces where they cut the lattice off, and along the walls' edges there


def make(points, faces, pattern, density, skin, refinement="Medium", thickness=False,
         progress=None, skinned=None, look=False, blend=0.0, drain=None):
    """The body with the lattice in it: (points, faces, facts).

    `points`, `faces`: the body's closed mesh, facing out. `density`: Even, Along or Between, of the
    solidity (0..1), or with `thickness` of the walls' or struts' thickness in mm. `skin`: how thick
    the solid wall round the lattice is, in mm; 0: no wall, the lattice is cut off by the body's faces.
    `skinned`: which of the faces have the wall (all of them); the others are left open. `look`: only the
    lattice's own surface, without the wall round it: to be shown in a body one can see through. `blend`: the
    radius in mm with which the lattice runs into the wall (lattice_blend_core); 0: a sharp corner. `drain`: a
    lattice_drain_core.Drain: holes that let out what is in the closed empty spaces."""
    p, f = np.asarray(points, dtype=float), np.asarray(faces, dtype=np.int64)
    if not skin > 0:
        skin, skinned = 0.0, np.zeros(len(f), dtype=bool)
    elif skinned is not None and np.all(skinned):
        skinned = None
    through = skinned is not None  # the lattice reaches some of the faces
    if skin > 0 and not through and np.any(np.ptp(p, axis=0) <= 2.0 * skin):
        raise LatticeError(NO_ROOM)
    _check_density(density, thickness)
    blend = _check_blend(blend if skin > 0 else 0.0)
    volume = abs(_volume(p, f))
    grid, many = estimate(pattern, refinement, density.low, density.high, thickness, skin, volume,
                          np.ptp(p, axis=0), _part_open(p, f, skinned), area=_areas(p, f).sum(), blend=blend)
    _check_size(grid, many, pattern, through)
    own = Own(p, f, pattern, density, skin, thickness, blend, skinned if skin > 0 else None)
    step, many = _step_of(own, grid, many, pattern, density, refinement, thickness, through)
    if look and many > LOOK:
        found = slice_of(p, f, pattern, density, skin, thickness, skinned if skin > 0 else None, many, progress,
                         blend, own.part)
        if found is not None:
            return found
    if through:
        return _reaching(p, f, pattern, density, skin, refinement, thickness, progress, skinned, step, look,
                         blend, own, drain)
    lo, hi = p.min(axis=0) + skin, p.max(axis=0) - skin
    first = np.floor((lo - pattern.origin) / step).astype(np.int64) - 2
    start = pattern.origin + (first + np.array(PHASE)) * step
    grid = Grid(start, step, np.ceil((hi - start) / step).astype(np.int64) + 2)
    levels = None if thickness else Levels(pattern, step, start)
    depth = Depth(p, f, grid, skin, Blend.reach_of(blend, step) if blend else 0.0)
    for again in range(own.tries):
        empties, facts = _empty_spaces(pattern, density, levels, depth, own, progress)
        if not facts["region"] > 0:
            raise LatticeError(NO_ROOM)
        # (a part of few cells has more or less of the lattice than whole cells have)
        off = facts["asked"] - facts["share"]
        if thickness or refinement == "Draft" or abs(off) <= 0.01 * facts["asked"]:
            break
        own.more(off, again)
    all_points, all_faces, count = [p], [f], len(p)
    for q, g in empties:
        if len(g):
            all_points.append(grid.start + grid.step * q.astype(float))
            all_faces.append(g[:, ::-1].astype(np.int64) + count)
            count += len(q)
    if len(all_faces) == 1:
        raise LatticeError(NO_HOLES)
    facts.update(step=step, passes=again + 1, pieces=1, loose=0, part=own.part)
    points, faces = np.concatenate(all_points), np.concatenate(all_faces)
    return _ended(points, faces, facts, drain, pattern, refinement, depth if look else None, look, progress,
                  skin, thick(pattern, density, thickness, step)[0])


def _ended(points, faces, facts, drain, pattern, refinement, depth, look, progress, skin, wall):
    """(points, faces, facts) with the drain holes, if any are wanted; for a quick `look` the lattice's own faces
    alone (`depth`) and where the holes will be. facts["spaces"]: how many empty spaces are closed all round,
    facts["left"]: how many stay so, facts["why"]: why, facts["bored"]: what the holes took away, in mm3. `skin` (0: the
    body's own wall round a hollow), `wall`: how thick they are, and are to stay beside a hole."""
    facts.update(left=facts["spaces"], holes=0, why={}, bored=0.0)
    shown = None
    if drain is not None and facts["spaces"]:
        from . import lattice_drain_core as draining

        def tell(part):
            if progress is not None:
                progress(0.95 + 0.05 * part)

        before = _volume(points, faces)
        drain.skin, drain.wall, drain.strict = skin or None, wall, pattern.shape == "2.5D X-Cell"
        points, faces, holes, found = draining.drained(
            points, faces, drain, min(pattern.size), facts["step"], DEVIATION[refinement], look, tell)
        facts.update(found)
        if look:
            shown = draining.tubes(holes)
        elif holes:
            facts["bored"] = before - _volume(points, faces)
    if look and depth is not None:
        faces = _own_walls(points, faces, depth)
    if shown is not None:
        faces = np.concatenate([faces, shown[1] + len(points)])
        points = np.concatenate([points, shown[0]])
    return points, faces, facts


def _check_density(density, thickness):
    if not thickness and not 0.0 < density.low <= density.high < 1.0:
        raise LatticeError(tr("The solidity must be more than 0 % and less than 100 %."))
    if thickness and not density.low > 0:
        raise LatticeError(tr("The thickness must be more than 0."))


def _check_blend(blend):
    blend = float(blend)
    if not 0.0 <= blend < math.inf:
        raise LatticeError(tr("The Blend Distance must be 0 or more."))
    return blend


def memory(points, triangles, pattern, cut):
    """About how many GB a lattice on so many grid points takes while it is made; `cut`: the body's faces cut
    some of it off. (Measured 2026-12-23 on tilted rods, 12 to 110 million points: 17 bytes a point for
    struts, 21 for a gyroid, 4 with a skin all round; and 330 for each triangle.)"""
    each = 13.0 + 4.5 * pattern.spaces if cut else 4.0
    return 1e-9 * (each * points + 330.0 * triangles)


def too_big(points, triangles, pattern, cut):
    """Why a lattice of this size (estimate) is not begun; "" when it can be made."""
    if triangles > MOST:
        return tr(
            "This lattice would have about {count} million triangles, more than the {most} million a body may "
            "have here. Make the cells bigger, choose a coarser Refinement, or fill a smaller body.",
            count="%.0f" % (triangles * 1e-6), most="%.0f" % (MOST * 1e-6),
        )  # fmt: skip
    need = memory(points, triangles, pattern, cut)
    if need <= MOST_MEMORY:
        return ""
    return tr(
        "Working out this lattice would take about {memory} GB of memory, more than the {most} GB it may take: the grid it "
        "is worked out on goes through the whole box round the body, also where the body is not. Make the cells "
        "bigger, choose a coarser Refinement, or turn the body so that it lies along X, Y or Z.",
        memory="%.0f" % need, most="%.0f" % MOST_MEMORY,
    )  # fmt: skip


def _check_size(points, triangles, pattern, cut):
    said = too_big(points, triangles, pattern, cut)
    if said:
        raise LatticeError(said)


def _step_of(own, points, triangles, pattern, density, refinement, thickness, cut):
    """The grid's step for walls or struts as thin as the blend leaves them, and the triangles that makes. `points`,
    `triangles`: the estimate for what they would be without; a finer grid has more, and that may be too many."""
    plain, step = (grid_step(pattern, refinement, _thinnest(pattern, part * density.low, thickness), own.skin, own.blend)
                   for part in (1.0, own.part))
    if step < plain:
        triangles *= (plain / step) ** 2
        _check_size(points * (plain / step) ** 3, triangles, pattern, cut)
    return step, triangles


def hollows(points, faces):
    """The closed hollows of a closed mesh as bodies of their own: ((points, faces) of them, facing out,
    (points, faces) of the body without them); None: it has none."""
    from . import mesh_fast_core

    p, f = np.asarray(points, dtype=float), np.asarray(faces, dtype=np.int64)
    of, _many = mesh_fast_core.parts(len(p), f)
    held = np.bincount(of, weights=mesh_fast_core.six_volumes(p, f, p.mean(axis=0)))
    within = (held < 0)[of]
    if not within.any():
        return None
    return _used(p, f[within][:, ::-1]), _used(p, f[~within])


def lumps(points, faces):
    """How many separate bodies a closed mesh is (a hollow in one is none)."""
    from . import mesh_fast_core

    p, f = np.asarray(points), np.asarray(faces, dtype=np.int64)
    of, _many = mesh_fast_core.parts(len(p), f)
    return int(np.sum(np.bincount(of, weights=mesh_fast_core.six_volumes(p, f, p.mean(axis=0))) > 0))


def _used(points, faces):
    """The faces with only the points they have."""
    keep = np.zeros(len(points), dtype=bool)
    keep[faces] = True
    return points[keep], (np.cumsum(keep) - 1)[faces]


def fill_hollows(points, faces, pattern, density, refinement="Medium", thickness=False, progress=None,
                 look=False, blend=0.0, drain=None):
    """`make` for a body with closed hollows: the lattice fills these and is joined to the body's own
    wall, which stays exactly as it is, inside and outside. The empty spaces in the hollow are cut out
    by its own faces, and take the hollow's place in the body."""
    from . import lattice_cut_core as cutting

    _check_density(density, thickness)
    found = hollows(points, faces)
    if found is None:
        raise LatticeError(NO_HOLLOW)
    (p, f), (outer, outer_faces) = found
    blend = _check_blend(blend)
    volume = _volume(p, f)
    grid, many = estimate(pattern, refinement, density.low, density.high, thickness, 0.0, volume,
                          np.ptp(p, axis=0), 1.0, True, _areas(p, f).sum(), blend=blend)
    _check_size(grid, many, pattern, True)
    own = Own(p, f, pattern, density, 0.0, thickness, blend, None, True)
    step, many = _step_of(own, grid, many, pattern, density, refinement, thickness, True)
    if look and many > LOOK:
        shown = slice_of(p, f, pattern, density, 0.0, thickness, None, many, progress, blend, own.part)
        if shown is not None:
            return shown
    cell = float(np.prod(pattern.size))
    lo, hi = p.min(axis=0), p.max(axis=0)
    base = np.floor((lo - pattern.origin) / step).astype(np.int64) - 2
    for luck in range(6):
        start = pattern.origin + (base + cutting.place(p, pattern.origin, step, luck)) * step
        grid = Grid(start, step, np.ceil((hi - start) / step).astype(np.int64) + 3)
        levels = None if thickness else Levels(pattern, step, start)
        depth = Depth(p, f, grid, 0.0, Blend.reach_of(blend, step)) if blend else None
        inside = depth.inside if blend else winding(p, f, grid) > 0
        try:
            for again in range(own.tries):
                def tell(part, again=again):
                    if progress is not None:
                        progress((again + part) / own.tries)

                fields, facts = _fields(pattern, density, levels, depth, grid, inside, own, tell)
                results, empty = [], 0.0
                for field in fields:
                    if np.any(field[inside] > 0):
                        results.append(cutting.cut(p, f, grid, [-field], inside, tell))
                        empty += _volume(*results[-1].mesh())
                if not results:
                    raise LatticeError(NO_HOLES)
                share = 1.0 - empty / volume
                off = facts["asked"] - share
                if thickness or refinement == "Draft" or abs(off) <= 0.01 * facts["asked"]:
                    break
                if again < own.tries - 1:
                    own.more(off, again)
            if refinement != "Draft":
                for result in results:
                    result.tidy(tell)
        except cutting.Unlucky:
            continue
        all_points, all_faces, count = [outer], [outer_faces], len(outer)
        empty = loose = spaces = 0
        for result in results:
            q, g, parts, _pockets, crumbs = without_loose(
                *result.mesh(), pocket(pattern, own.blend), LOOSE * share * cell)
            if not len(g):
                continue
            empty += _volume(q, g)
            loose += crumbs
            spaces += parts
            all_points.append(q)
            all_faces.append(g[:, ::-1] + count)
            count += len(q)
        q, g = np.concatenate(all_points), np.concatenate(all_faces)
        facts.update(region=volume, empty=empty, share=1.0 - empty / volume, step=step, passes=again + 1,
                     pieces=1, loose=loose, tries=luck + 1, part=own.part, spaces=spaces)
        depth = Depth(p, f, grid, 0.0) if look else None
        return _ended(q, g, facts, drain, pattern, refinement, depth, look, progress, 0.0,
                      thick(pattern, density, thickness, step)[0])
    raise LatticeError(cutting.NOT_CLEAN)


NO_HOLLOW = (tr("This body has no closed hollow to fill. Shell with no face picked makes one; or let the lattice "
             "make its own skin: Fill: Whole Body."))


LOOK = 400000  # triangles: of a lattice that has more, the quick look shows only a slice


def slice_of(p, f, pattern, density, skin, thickness, skinned, many, progress=None, blend=0.0, part=1.0):
    """The quick look at a big lattice: its own surface in a slice through the middle of the body, one
    cell thick (points, faces, facts); None where nothing of the lattice is in it. `many`: the triangles
    the whole of it would have."""
    step = grid_step(pattern, "Draft", _thinnest(pattern, part * density.low, thickness), skin)
    a, b = _slab(p.min(axis=0), p.max(axis=0), max(pattern.size), many, density)
    start = pattern.origin + (np.floor((a - pattern.origin) / step) + np.array(PHASE)) * step
    grid = Grid(start, step, np.ceil((b - start) / step).astype(np.int64) + 1)
    levels = None if thickness else Levels(pattern, step, start)
    reach = 0.0 if skinned is None else 0.8 * step
    depth = Depth(p, f, grid, skin, reach + (Blend.reach_of(blend, step) if blend else 0.0), skinned)
    points, faces, count = [], [], 0
    for q, g in _between_skins(pattern, density, levels, depth, progress, blend, part):
        points.append(grid.start + step * q.astype(float))
        faces.append(g[:, ::-1].astype(np.int64) + count)
        count += len(q)
    if not sum(map(len, faces)):
        return None
    points, faces = _used(np.concatenate(points), np.concatenate(faces))
    region, share = abs(_volume(p, f)), 0.5 * (density.low + density.high)
    return points, faces, {"region": region, "asked": share, "share": share, "empty": region * (1.0 - share),
                           "step": step, "passes": 1, "pieces": 1, "loose": 0, "slice": True, "part": part}


def _slab(lo, hi, cell, many, density):
    """The (low, high) corners of the slice: the one in which the density changes most, then the biggest
    that is not too big; too big ones are cut down to their middle."""
    sides, middle = hi - lo, 0.5 * (lo + hi)
    slabs = []
    for axis in range(3):
        a, b = lo.copy(), hi.copy()
        if sides[axis] > 1.5 * cell:
            a[axis], b[axis] = middle[axis] - 0.5 * cell, middle[axis] + 0.5 * cell
        size = many * float(np.prod((b - a) / sides))
        coarse = Grid(a, max(sides) / 20.0, np.floor(20.0 * (b - a) / max(sides)) + 1)
        values = [density.layer(coarse, k) for k in range(coarse.n[2])]
        change = max(map(np.max, values)) - min(map(np.min, values))
        slabs.append((-round(change / max(density.high - density.low, 1e-9), 1), size > LOOK, -size, axis, a, b))
    _change, _big, size, axis, a, b = min(slabs, key=lambda slab: slab[:4])
    if -size > LOOK:
        part = 0.5 * (b - a) * math.sqrt(LOOK / -size)
        long = np.arange(3) != axis
        a, b = np.where(long, middle - part, a), np.where(long, middle + part, b)
    return a, b


def _between_skins(pattern, density, levels, depth, progress, blend=0.0, part=1.0):
    """The lattice's surface in the cubes of the grid that are wholly deeper than the skin: open where it
    leaves them. One (points in grid steps, faces) for each of the pattern's empty spaces."""
    grid = depth.grid
    nx, ny, _nz = grid.n
    spaces = [Marcher(nx, ny) for _ in range(pattern.spaces)]
    x, y = grid.axis(0)[None, :], grid.axis(1)[:, None]
    rooms = []

    def layers():
        for number in range(depth.blocks[2]):
            if progress is not None:
                progress(number / float(depth.blocks[2]))
            for row, deep in enumerate(depth.slab(number)):
                k = number * BLOCK + row
                room = (deep > 0) & depth.inside[k]
                rooms.append(room[:-1, :-1] & room[:-1, 1:] & room[1:, :-1] & room[1:, 1:])
                value = density.layer(grid, k)
                level = 0.5 * value if levels is None else levels.level_of(part * value)
                yield deep, [s - level for s in pattern.at(x, y, grid.start[2] + grid.step * k)]

    # (with a blend: as in a hollow, where the formula does not come near 0 at the skin itself)
    all_ = Blend(blend, grid.step, True).layers(layers()) if blend else (fields for _deep, fields in layers())
    for k, fields in enumerate(all_):
        for space, field in zip(spaces, fields):
            space.wanted = rooms[k] & rooms[k - 1] if k else None
            space.layer(field)
    return [space.result() for space in spaces]


def _own_walls(points, faces, depth):
    """Those of the lattice's faces that are inside the wall round it, not in it or on its inner side."""
    grid = depth.grid
    middle = (points[faces].astype(float).mean(axis=1) - grid.start) / grid.step
    deep = np.concatenate([depth.slab(number) for number in range(depth.blocks[2])])
    return faces[_read(deep, middle) > 0.4 * grid.step]


def _read(field, at):
    """A field of [k, j, i] at points in grid steps (x, y, z), read in between its own points."""
    at = np.clip(at, 0.0, np.array(field.shape[::-1]) - 1.001)
    i = at.astype(np.int64)
    t = at - i
    out = np.zeros(len(at))
    for dz, dy, dx in np.ndindex(2, 2, 2):
        part = np.where(dx, t[:, 0], 1 - t[:, 0]) * np.where(dy, t[:, 1], 1 - t[:, 1])
        part = part * np.where(dz, t[:, 2], 1 - t[:, 2])
        out += part * field[i[:, 2] + dz, i[:, 1] + dy, i[:, 0] + dx]
    return out


def _part_open(p, f, skinned):
    """What part of the body's surface has no skin."""
    if skinned is None:
        return 0.0
    area = _areas(p, f)
    return float(area[~skinned].sum() / max(area.sum(), 1e-300))


def _areas(p, f):
    t = p[f]
    return 0.5 * np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)


def _reaching(p, f, pattern, density, skin, refinement, thickness, progress, skinned, step, look, blend, own,
              drain):
    """`make` where the lattice reaches some of the body's faces, or all."""
    from . import lattice_cut_core as cutting

    levels = depth = rim = inside = None
    lo, hi = p.min(axis=0), p.max(axis=0)
    base = np.floor((lo - pattern.origin) / step).astype(np.int64) - 2
    volume = _volume(p, f)
    for luck in range(6):
        start = pattern.origin + (base + cutting.place(p, pattern.origin, step, luck)) * step
        grid = Grid(start, step, np.ceil((hi - start) / step).astype(np.int64) + 3)
        levels = None if thickness else Levels(pattern, step, start)
        if skin > 0:
            depth = Depth(p, f, grid, skin, 0.8 * step + (Blend.reach_of(blend, step) if blend else 0.0), skinned)
            inside = depth.inside
            rim = Depth(p, f, grid, 0.0, 0.0, ~skinned)  # (how far from the open faces)
        else:
            inside = winding(p, f, grid) > 0
        try:
            for again in range(own.tries):
                def tell(part, again=again):
                    if progress is not None:
                        progress((again + part) / own.tries)

                fields, facts = _fields(pattern, density, levels, depth, grid, inside, own, tell, rim)
                if skin <= 0:
                    facts["region"] = volume
                if not facts["region"] > 0:
                    raise LatticeError(NO_ROOM)
                if not any(np.any(x[inside] > 0) for x in fields):
                    raise LatticeError(NO_HOLES)
                result = cutting.cut(p, f, grid, fields, inside, tell)
                points, faces = result.mesh()
                empty = volume - _volume(points, faces)
                facts.update(empty=empty, share=1.0 - empty / facts["region"])
                off = facts["asked"] - facts["share"]
                if thickness or refinement == "Draft" or abs(off) <= 0.01 * facts["asked"]:
                    break
                if again < own.tries - 1:
                    own.more(off, again)
            if refinement != "Draft":
                result.tidy(tell)
                points, faces = result.mesh()
        except cutting.Unlucky:
            continue
        cell = float(np.prod(pattern.size))
        points, faces, pieces, loose, _closed, spaces = without_loose(
            points, faces, LOOSE * facts["share"] * cell, pocket(pattern, own.blend), True)
        if not pieces:
            raise LatticeError(NOTHING_LEFT)
        empty = volume - _volume(points, faces)
        facts.update(empty=empty, share=1.0 - empty / facts["region"], step=step, passes=again + 1,
                     pieces=pieces, loose=loose, tries=luck + 1, part=own.part, spaces=spaces)
        return _ended(points, faces, facts, drain, pattern, refinement, depth if look else None, look, progress,
                      skin, thick(pattern, density, thickness, step)[0])
    raise LatticeError(cutting.NOT_CLEAN)


def _fields(pattern, density, levels, depth, grid, inside, own, progress, rim=None):
    """The empty spaces' formulas on all the grid's points, in grid steps, and what they come to.
    `rim`: the depth under the faces without a skin (to say how big the room is, right to a part of a
    step). Without a skin (own.skin 0) `depth` is there for the blend alone."""
    from .lattice_cut_core import STILL

    nx, ny, nz = grid.n
    fields = [np.empty((nz, ny, nx), dtype=np.float32) for _ in range(pattern.spaces)]
    x, y = grid.axis(0)[None, :], grid.axis(1)[:, None]
    region = asked = left = 0.0
    weights = []

    def layers():
        nonlocal region, asked
        slab, border, number = None, None, -1
        for k in range(nz):
            if progress is not None and k % BLOCK == 0:
                progress(0.2 * k / nz)
            here = inside[k].astype(float)
            deep = None
            if depth is not None:
                if k // BLOCK != number:
                    number = k // BLOCK
                    slab = depth.slab(number)
                    border = rim.slab(number) if rim is not None else None
                deep = slab[k % BLOCK] / np.float32(grid.step)
            if own.skin > 0:
                here = np.clip(deep + 0.5, 0.0, 1.0)
                if border is not None:
                    edge = border[k % BLOCK] / grid.step
                    here = here * np.clip(edge + 0.5, 0.0, 1.0) * (inside[k] | (edge < 0))
            value = density.layer(grid, k)
            region += float(here.sum())
            asked += float((here * value).sum())
            level = 0.5 * value if levels is None else levels.level_of(own.of(value))
            weights.append(here if own.guess else None)
            yield deep, [(s - level) / grid.step for s in pattern.at(x, y, grid.start[2] + grid.step * k)]

    if own.blend:
        all_ = Blend(own.blend / grid.step, 1.0, not own.skin > 0).layers(layers())
    elif own.skin > 0:
        all_ = ([np.minimum(f, deep) for f in some] for deep, some in layers())
    else:
        all_ = (some for _deep, some in layers())
    for k, some in enumerate(all_):
        for field, f in zip(fields, some):
            if own.guess:
                left += float((weights[k] * np.clip(f + 0.5, 0.0, 1.0)).sum())
                continue
            # (none so near 0 that a triangle would be too small to matter)
            field[k] = np.where(np.abs(f) < STILL, np.where(f > 0, STILL, -STILL), f)
    return fields, {"region": region * grid.step**3, "asked": asked / region if region else 0.0,
                    "guess": 1.0 - left / region if region else 0.0}


class Own:
    """What part of the solidity the walls or struts have themselves. A body of few cells has more or less of
    the lattice than whole cells have, which `shift` makes good; a blend into the skin (radius `blend`)
    takes its share, so the walls get the `part` that is left. Worked out on a coarse grid first (so that
    the fine one suits the thinner walls), then from what comes out (`more`)."""

    LEAST = 0.35  # less than this part of the solidity asked is too little to make walls of

    def __init__(self, p, f, pattern, density, skin, thickness, blend, skinned=None, hollow=False, more=None):
        """`more`: this block stands for a body with so many times its skin for its room (part_left)."""
        self.skin, self.blend = skin, blend
        self.part, self.shift, self.guess = 1.0, 0.0, False
        self.tries = 3
        if thickness or not blend:
            return
        self.tries = 5
        self.slope = 0.5 * (density.low + density.high)
        lo, hi = p.min(axis=0), p.max(axis=0)
        step = first_step(pattern, blend, hi - lo)
        start = pattern.origin + (np.floor((lo - pattern.origin) / step) - 2 + np.array(PHASE)) * step
        grid = Grid(start, step, np.ceil((hi - start) / step).astype(np.int64) + 3)
        depth = Depth(p, f, grid, skin, Blend.reach_of(blend, step) + 0.8 * step, skinned)
        rim = None if skinned is None else Depth(p, f, grid, 0.0, 0.0, ~skinned)
        levels = Levels(pattern, step, start)
        self.guess = True

        def share(part, radius):
            self.part, self.blend = part, radius
            return _fields(pattern, density, levels, depth, grid, depth.inside, self, None, rim)[1]["guess"]

        want = share(1.0, 0.0)
        if more is not None:
            filled = share

            def share(part, radius):
                bare = filled(part, 0.0)
                return bare + more * (filled(part, radius) - bare)

        got = share(1.0, blend)
        parts, shares = [1.0], [got]
        for _ in range(3):
            part = max(parts[-1] + (want - shares[-1]) / self.slope, 0.05)
            if abs(part - parts[-1]) < 0.003:
                break
            parts.append(part)
            shares.append(share(part, blend))
            slope = (shares[-1] - shares[-2]) / (parts[-1] - parts[-2])
            self.slope = min(max(slope, 0.3 * self.slope), 3.0 * self.slope)
        self.part = parts[-1] + (want - shares[-1]) / self.slope
        self.guess, self.blend = False, blend
        if self.part < self.LEAST and more is None:
            alone = max(0.0, shares[-1] - self.slope * parts[-1])
            raise LatticeError(tr(
                "The blend at the skin alone fills about {filled} % of the inside, so too little of the {asked} % asked for "
                "is left for the lattice. Make the Blend Distance smaller or the Solidity higher, or say the "
                "thickness instead.",
                filled="%.0f" % (100.0 * alone), asked="%.0f" % (100.0 * self.slope_asked(density)),
            ))  # fmt: skip

    @staticmethod
    def slope_asked(density):
        return 0.5 * (density.low + density.high)

    def of(self, value):
        """The solidity the walls or struts get where `value` is asked."""
        return np.clip(self.part * value + self.shift, 0.002, 0.998)

    def more(self, off, again):
        """`off`: how much more of the room should have been filled."""
        if not self.blend:
            self.shift += off
            return
        if again:
            slope = (self.last[1] - off) / max(abs(self.part - self.last[0]), 1e-9) * (
                1 if self.part > self.last[0] else -1)
            if 0.3 * self.slope < slope < 3.0 * self.slope:
                self.slope = slope
        self.last = self.part, off
        self.part = max(self.part + off / self.slope, 0.5 * self.LEAST)


def first_step(pattern, blend, sides):
    """The distance of the points of the first, coarse look at a blend (Own)."""
    step = min(min(pattern.size) / 7.0, max(0.75 * blend, min(pattern.size) / 12.0))
    return max(step, float((np.prod(sides) / MOST_GUESSED) ** (1.0 / 3.0)))


def part_left(pattern, low, high, skin, blend, volume, area, at, sides, hollow=False):
    """About what part of its solidity a blend leaves the lattice (Own.part), from a small block instead of the
    body: a block that cuts the cells where the body's box (a corner `at`, `sides`) does, two or three cells
    long; how much more or less skin the body has for its room counts. `hollow`: as in estimate."""
    sides, size = np.asarray(sides, dtype=float), np.asarray(pattern.size)
    if not (blend > 0 and volume > 0 and np.all(sides > 2.0 * skin)):
        return 1.0
    small = sides - size * np.maximum(np.floor(sides / size) - 2.0, 0.0)
    if np.any(small <= 2.0 * skin):
        small = np.maximum(small, 2.0 * skin + 0.5 * size)

    def skin_a_room(volume, area):
        part = max(1.0 - area * skin / (3.0 * volume), 0.05)
        return area / (part * volume)

    a, b, c = small
    more = skin_a_room(volume, area) / skin_a_room(a * b * c, 2.0 * (a * b + b * c + c * a))
    corners = np.array([(x, y, z) for x in (0.0, 1.0) for y in (0.0, 1.0) for z in (0.0, 1.0)]) * small + np.asarray(at)
    faces = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
                      (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
    left = Own(corners, faces, pattern, Even(0.5 * (low + high)), skin, False, blend, None, hollow, more).part
    return float(np.clip(left, Own.LEAST, 1.0))


MOST_GUESSED = 1.5e6  # grid points of the first look (Own)


LOOSE = 0.5  # a piece that hangs on nothing is left out if it is smaller than this part of one cell's
# walls or struts: the corners of a body cut such crumbs off


def without_loose(points, faces, small, pocket, count=False):
    """Without the separate pieces that hold less than `small`, and the closed hollows of less than
    `pocket`: (points, faces, how many pieces there are, how many were left out, and hollows). `count`: and how many
    closed hollows are left."""
    found, left = _without_loose(points, faces, small, pocket)
    return found + (left,) if count else found


def _without_loose(points, faces, small, pocket):
    from . import mesh_fast_core

    if not len(faces):
        return (points, faces, 0, 0, 0), 0
    f = faces.astype(np.int64)
    of, _many = mesh_fast_core.parts(len(points), f)
    held = np.bincount(of, weights=mesh_fast_core.six_volumes(points, f, points.mean(axis=0))) / 6.0
    keep = np.where(held > 0, held >= small, -held >= pocket)
    if not np.any(keep & (held > 0)):
        return (points, faces[:0], 0, len(held), 0), 0
    pieces, loose, closed = (int(np.sum(some)) for some in (
        keep & (held > 0), ~keep & (held > 0), ~keep & (held <= 0)))
    left = int(np.sum(keep & (held <= 0)))
    if keep.all():
        return (points, faces, pieces, loose, closed), left
    f = f[keep[of]]
    used = np.zeros(len(points), dtype=bool)
    used[f] = True
    number = np.cumsum(used) - 1
    return (points[used], number[f], pieces, loose, closed), left


NOTHING_LEFT = (tr("Nothing of the lattice hangs together in this body: the cells are too big for it, or the "
                "walls or struts too thin."))
NO_HOLES = (tr("Nothing inside would be left empty: the walls or struts are too thick for these cells, or the "
            "cells too big for this body. Make the walls thinner or the cells smaller."))
NO_ROOM = (tr("The skin leaves no room for a lattice inside: make it thinner, or use it on a bigger body."))


def _empty_spaces(pattern, density, levels, depth, own, progress):
    """The surfaces of the empty spaces, in grid steps, and what they come to."""
    grid = depth.grid
    nx, ny, nz = grid.n
    spaces = [Marcher(nx, ny) for _ in range(pattern.spaces)]
    x, y = grid.axis(0)[None, :], grid.axis(1)[:, None]
    nothing = np.full((ny, nx), -1.0, dtype=np.float32)
    region = asked = 0.0

    def layers():
        nonlocal region, asked
        for number in range(depth.blocks[2]):
            if progress is not None:
                progress(number / float(depth.blocks[2]))
            slab = depth.slab(number)
            for row in range(len(slab)):
                k = number * BLOCK + row
                deep = slab[row]
                share = np.clip(deep / grid.step + 0.5, 0.0, 1.0)
                here = float(share.sum())
                if not here:
                    yield deep, None
                    continue
                value = density.layer(grid, k)
                region += here
                asked += float((share * value).sum())
                level = 0.5 * value if levels is None else levels.level_of(own.of(value))
                yield deep, [s - level for s in pattern.at(x, y, grid.start[2] + grid.step * k)]

    if own.blend:
        all_ = Blend(own.blend, grid.step).layers(layers())
    else:
        all_ = (some and [np.minimum(deep, s) for s in some] for deep, some in layers())
    for some in all_:
        if some is None:
            # (this puts the skin's inner side at the top and the bottom up to a quarter of a step further in than
            # asked. It stays so without a blend, for the lattices there are; with one the depth itself is taken)
            some = [nothing] * len(spaces)
        elif isinstance(some, np.ndarray):
            some = [some] * len(spaces)
        for space, f in zip(spaces, some):
            space.layer(f)
    small = pocket(pattern, own.blend) / grid.step**3
    results = [without_pockets(*space.result(), small) for space in spaces]
    count = sum(many for _q, _g, many, _empty in results)
    empty = sum(result[3] for result in results)
    results = [(q, g) for q, g, _many, _empty in results]
    cube = grid.step**3
    facts = {
        "region": region * cube,
        "asked": asked / region if region else 0.0,
        "share": 1.0 - empty / region if region else 0.0,
        "empty": empty * cube,
        "spaces": count,
    }
    return results, facts


POCKET = 0.02  # an empty space of less than this part of a cell is filled in: closed on all sides, no
# use to anybody (tips of the cells that the skin cuts off)
POCKET_BLENDED = 0.1  # with a blend: it closes the narrow ways into the corners that the skin cuts off the cells


def pocket(pattern, blend=0.0):
    """The size (mm3) from which an empty space counts."""
    # (the 2.5D X-Cell's spaces are pipes of their own, slim ones at the skin too: no way in is closed by the blend)
    part = POCKET_BLENDED if blend and pattern.shape != "2.5D X-Cell" else POCKET
    return part * float(np.prod(pattern.size))


def without_pockets(points, faces, small):
    """The surface without its separate parts that enclose less than `small`, how many are left, and what they
    enclose together."""
    from . import mesh_fast_core

    if not len(faces):
        return points, faces, 0, 0.0
    of, _many = mesh_fast_core.parts(len(points), faces)
    six = mesh_fast_core.six_volumes(points, faces, points.mean(axis=0))
    held = np.bincount(of, weights=six) / 6.0
    many = int(np.sum(held >= small))
    if many == len(held):
        return points, faces, many, _sum(six)
    f = faces[held[of] >= small].astype(np.int64)
    used = np.zeros(len(points), dtype=bool)
    used[f] = True
    number = np.cumsum(used) - 1
    points, faces = points[used], number[f].astype(np.int32)
    return points, faces, many, _volume(points, faces)


def _volume(points, faces):
    from . import mesh_fast_core

    if not len(faces):
        return 0.0
    return _sum(mesh_fast_core.six_volumes(points, faces, points.mean(axis=0)))


def _sum(six):
    return sum((float(six[k : k + PAIRS].sum()) for k in range(0, len(six), PAIRS)), 0.0) / 6.0
