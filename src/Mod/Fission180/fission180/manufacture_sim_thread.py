# SPDX-License-Identifier: LGPL-2.1-or-later
"""The thread Simulate shows (no FreeCAD; unit tested in test_manufacture_sim_thread.py).

Simulate's stock is heights seen from above: a thread's groove lies under material there, so a
milled thread looked like a plain drilled hole. A Wall is the hole's (or boss's) wall unrolled:
how deep the thread mill's tooth went into it, for every angle and height, taken from the moves
themselves. So the picture has the thread as it is cut: its pitch, hand, depth and how many
threads there are, and only as far as the simulation has come."""

import math

try:
    import numpy as np
except Exception:  # pragma: no cover (manufacture_sim says so)
    np = None

SQRT3 = math.sqrt(3.0)
MAX_ROWS = 420  # heights along the thread (a long fine thread: a little coarser)
STEPS = 12  # heights per pitch


class Wall:
    """`center` (x, y), `radius` of the plain hole or boss, `internal`, `bottom` and `top` of
    the thread, `depth` of its groove, `pitch` from one groove to the next, the tool's
    `diameter` and `tip_width` (the flat of its teeth). `detail` < 1: fewer points (many
    threads in one simulation)."""

    def __init__(
        self,
        center,
        radius,
        internal,
        bottom,
        top,
        depth,
        pitch,
        diameter,
        tip_width=0.0,
        detail=1.0,
    ):
        self.center = (float(center[0]), float(center[1]))
        self.radius = float(radius)
        self.internal = bool(internal)
        self.bottom, self.top = float(bottom), float(top)
        self.depth, self.pitch = float(depth), float(pitch)
        self.tool_radius = float(diameter) / 2.0
        self.flat = float(tip_width) / 2.0
        self.tooth = self.depth / SQRT3 + self.flat  # half as high as the tooth where it cuts
        rows = int(math.ceil((self.top - self.bottom) / self.pitch * STEPS * detail)) + 1
        rows = max(8, min(rows, MAX_ROWS))
        around = 2.0 * math.pi * self.radius / self.pitch * 6.0 * detail
        around = int(max(40, min(180, round(around))))
        self.heights = np.linspace(self.bottom, self.top, rows)
        self.angles = np.arange(around) * (2.0 * math.pi / around)
        self.reset()

    def key(self):
        return tuple(round(v, 4) for v in self.center + (self.radius, self.bottom, self.top))

    def reset(self):
        self.cut_ = np.zeros((len(self.heights), len(self.angles)))
        self.version = getattr(self, "version", 0) + 1

    def reach(self):
        """How far from the axis the tool's middle can be while it cuts here."""
        return self.radius + (0.0 if self.internal else self.tool_radius)

    def started(self):
        return bool(self.cut_.any())

    def stamp(self, x, y, z):
        """The tooth with the tool's tip at (x, y, z)."""
        middle = z + self.tooth
        rows = np.abs(self.heights - middle) <= self.tooth
        if not rows.any():
            return
        dx, dy = x - self.center[0], y - self.center[1]
        out = math.hypot(dx, dy)
        r0 = self.tool_radius
        if self.internal and out + r0 <= self.radius:
            return
        if not self.internal and out - r0 >= self.radius:
            return
        off = np.maximum(np.abs(self.heights[rows] - middle) - self.flat, 0.0)
        r = (r0 - off * SQRT3)[:, None]  # the tooth is a 60 degree V
        turn = self.angles - math.atan2(dy, dx)
        side = (out * np.sin(turn))[None, :]
        root = np.sqrt(np.maximum(r * r - side * side, 0.0))
        ahead = (out * np.cos(turn))[None, :]
        meets = (np.abs(side) < r) & (r > 0)
        if self.internal:
            deep = np.where(meets, ahead + root - self.radius, 0.0)
        else:
            deep = np.where(meets & (ahead > 0), self.radius - (ahead - root), 0.0)
        self.cut_[rows] = np.maximum(self.cut_[rows], deep)
        self.version += 1

    def cut(self, p0, p1):
        """The tool moved in a straight line from p0 to p1."""
        length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        step = self.radius * (self.angles[1] - self.angles[0])
        n = max(1, int(math.ceil(length / step)), int(abs(p1[2] - p0[2]) / self.pitch * STEPS))
        for i in range(n + 1):
            t = i / float(n)
            self.stamp(*(p0[k] + (p1[k] - p0[k]) * t for k in range(3)))

    def deepest(self):
        return float(self.cut_.max())

    def volume(self):
        """What the thread took away (mm3)."""
        step = self.angles[1] - self.angles[0]
        sign = 1.0 if self.internal else -1.0
        rings = sign * ((self.radius + sign * self.cut_) ** 2 - self.radius**2) / 2.0
        high = (self.top - self.bottom) / (len(self.heights) - 1)
        return float((rings[:-1] + rings[1:]).sum() / 2.0 * step * high)

    # -- drawing ---------------------------------------------------------------------------
    def hide(self, stock, grid, sx, sy):
        """Take the material the groove lies in off the drawn heights (`grid`: every sy-th row
        and sx-th column of the stock's), down to the floor beside the wall: Wall.surface is
        drawn there instead."""
        cell = max(sx, sy) * stock.cell
        rows, cols = grid.shape
        xs = stock.box[0] + (np.arange(cols) * sx + 0.5) * stock.cell - self.center[0]
        ys = stock.box[1] + (np.arange(rows) * sy + 0.5) * stock.cell - self.center[1]
        away = np.hypot(xs[None, :], ys[:, None])
        floor = self._floor(stock)
        if self.internal:
            mask = away < self.radius + self.depth + 0.5 * cell
        else:
            mask = (away > self._core(cell)) & (away < self.radius + 0.75 * cell)
        mask &= grid > floor
        grid[mask] = floor

    def seen(self, stock):
        """What the drawn wall depends on: made again when this changes."""
        return self.version, self._floor(stock), round(float(self._tops(stock).sum()), 3)

    def _tops(self, stock):
        """How high the material round the wall is, for each angle."""
        if self.internal:
            near = self.radius + self.depth
            tops = np.maximum(
                self._heights(stock, near + 0.5 * stock.cell),
                self._heights(stock, near + 1.5 * stock.cell),
            )
        else:
            tops = np.full(len(self.angles), float(self._heights(stock, 0.0).max()))
        return np.maximum(tops, self.bottom)

    def _core(self, cell):
        return max(self.radius - self.depth - 0.5 * cell, 0.0)

    def _heights(self, stock, away):
        """The stock's height at `away` (one number, or one for each angle) from the axis, for
        each angle."""
        x = self.center[0] + away * np.cos(self.angles) - stock.box[0]
        y = self.center[1] + away * np.sin(self.angles) - stock.box[1]
        ix = np.floor(x / stock.cell).astype(int)
        iy = np.floor(y / stock.cell).astype(int)
        inside = (ix >= 0) & (iy >= 0) & (ix < stock.nx) & (iy < stock.ny)
        out = np.full(len(self.angles), float(stock.bottom))
        out[inside] = stock.heights[iy[inside], ix[inside]]
        return out

    def _floor(self, stock):
        """How low the material beside the wall goes: the hole's own floor, or the ground
        round the boss."""
        if self.internal:
            return min(float(self._heights(stock, 0.0).min()), self.bottom)
        return min(float(self._heights(stock, self.radius + 2.0 * stock.cell).max()), self.bottom)

    def surface(self, stock, cell):
        """(rows, columns, points) of the wall with its thread: from the floor beside it, up
        the thread, to the material's top and over that to where the heights are drawn again
        (`cell`: how far apart the drawn heights are)."""
        sign = 1.0 if self.internal else -1.0
        reach = 1.6 * cell
        if self.internal:
            edge = self.radius + self.depth + 0.5 * cell + reach
        else:
            edge = max(self._core(cell) - reach, 0.0)
        tops = self._tops(stock)
        rim = np.full(len(self.angles), edge)
        if self.internal:  # (not over the part's edge, or a lower place beside the hole)
            for share in (0.75, 0.5, 0.25, 0.0):
                low = self._heights(stock, rim) < tops - 0.05
                near = self.radius + self.depth
                rim = np.where(low, np.minimum(rim, near + share * (edge - near)), rim)
        low = np.full(len(self.angles), self._floor(stock))
        rings = [(low, np.full(len(self.angles), self.radius))]
        for z, cut in zip(self.heights, self.cut_):
            rings.append((np.minimum(z, tops), self.radius + sign * cut))
        if float(tops.max()) > self.top + 1e-6:  # (the plain wall over the thread)
            plain = np.full(len(self.angles), self.radius)
            rings.append((np.minimum(self.top, tops), plain))
            rings.append((np.maximum(tops, self.top), plain))
        rings.append((tops + 0.01, rim))
        grid = np.empty((len(rings), len(self.angles) + 1, 3))
        cos = np.append(np.cos(self.angles), 1.0)
        sin = np.append(np.sin(self.angles), 0.0)
        for i, (z, r) in enumerate(rings):
            r, z = np.append(r, r[0]), np.append(z, z[0])
            grid[i, :, 0] = self.center[0] + r * cos
            grid[i, :, 1] = self.center[1] + r * sin
            grid[i, :, 2] = z
        if not self.internal:
            grid = grid[::-1]  # (the outside is the other side of the wall)
        return grid.shape[0], grid.shape[1], grid.reshape(-1, 3).tolist()
