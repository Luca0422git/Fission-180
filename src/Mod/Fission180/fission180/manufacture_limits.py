# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE: Machining Boundary and Rest Machining of the 3D strategies (and of 2D Adaptive
Clearing), as Fusion's Geometry tab has them. No FreeCAD, no Qt (numpy; unit tested).

FreeCAD's 3D engines cut everything inside the stock. kept() takes their finished toolpath down
to the pieces where the tool is wanted: inside a boundary (Boundary), and where something is
left of what an earlier tool or the operations before could not take (Rest). Between the pieces
the tool goes over the part's surface when the next one lies right beside, else up, across and
down again, never at rapid speed lower than the material it knows of.

The part is seen from above as a height for every cell of a grid (Field), which is all that a
tool from above can reach."""

import math

try:
    import numpy as np
except Exception:  # pragma: no cover (FreeCAD ships numpy)
    np = None

from .manufacture_leads import EPS, Move, _len, _sub, read, write
from .manufacture_side import is_closed, turned_back
from .manufacture_sim import Stock, _grow, tool_profile
from .manufacture_vcarve import distances

MAX_CELLS = 250000
NONE = -1.0e9  # a height where there is nothing
GAP = 0.5  # mm over the material a quick move comes down to
SLIVER = 0.05  # mm: less than this is no rest worth a visit
ROWS = 128


def inside(points, starts, ends):
    """Which of `points` lie inside the outline given as straight pieces (a loop in a loop is an
    island)."""
    points = np.asarray(points, dtype=float).reshape(-1, 2)
    out = np.zeros(len(points), dtype=bool)
    rise = ends[:, 1] - starts[:, 1]
    lean = np.where(np.abs(rise) > 1e-12, rise, 1.0)
    for at in range(0, len(points), 2048):
        x, y = points[at : at + 2048, 0][:, None], points[at : at + 2048, 1][:, None]
        across = (starts[None, :, 1] > y) != (ends[None, :, 1] > y)
        where = starts[None, :, 0] + (y - starts[None, :, 1]) * (ends - starts)[None, :, 0] / lean
        out[at : at + 2048] = ((where > x) & across).sum(axis=1) % 2 == 1
    return out


def pieces_of(loops):
    """Closed loops of points as (starts, ends) of straight pieces."""
    starts, ends = [], []
    for loop in loops:
        points = [tuple(p[:2]) for p in loop]
        if points[0] != points[-1]:
            points.append(points[0])
        starts += points[:-1]
        ends += points[1:]
    return np.array(starts, dtype=float), np.array(ends, dtype=float)


class Boundary:
    """The tool's middle stays inside `loops` by `off` (less than 0: it may be that far out),
    and its tip no higher than `under`. Either may be None: no such limit."""

    def __init__(self, loops, off=0.0, under=None):
        self.starts, self.ends = pieces_of(loops) if loops else (None, None)
        self.off = float(off)
        self.under = under

    def keeps(self, points, slack=0.0):
        low = np.ones(len(points), dtype=bool)
        if self.under is not None:
            low = np.array([p[2] for p in points]) <= float(self.under) + slack + 1e-3
        if self.starts is None:
            return low
        away = distances([p[:2] for p in points], self.starts, self.ends)
        signed = np.where(inside([p[:2] for p in points], self.starts, self.ends), away, -away)
        return (signed >= self.off - slack) & low


def round_tool(diameter, corner=0.0):
    """The end mill Rest Machining is told of: its diameter and corner radius."""
    kind = "flat"
    if corner > 1e-6:
        kind = "ball" if corner >= diameter / 2.0 - 1e-6 else "bull"
    return {"type": kind, "diameter": float(diameter), "corner_radius": float(corner)}


def _kernel(tool, cell, margin=0.0):
    """[(cells up, cells right, how far above its tip the tool is there)]. `margin`: cells it
    only reaches in part count too, that many cells further."""
    margin *= cell
    reach = int(math.ceil((float(tool["diameter"]) / 2.0 + margin) / cell))
    out = []
    for iy in range(-reach, reach + 1):
        for ix in range(-reach, reach + 1):
            offset = tool_profile(tool, max(0.0, math.hypot(ix, iy) * cell - margin))
            if offset is not None:
                out.append((iy, ix, offset))
    return reach, out


def _disc(radius):
    """A flat round of `radius` cells, for _spread."""
    reach = int(radius)
    cells = range(-reach, reach + 1)
    return reach, [(y, x, 0.0) for y in cells for x in cells if math.hypot(x, y) <= radius + EPS]


def _spread(grid, kernel, highest, beyond):
    """The highest (or lowest) of a grid's cells under a tool, for its middle on each cell."""
    reach, cells = kernel
    ny, nx = grid.shape
    padded = np.pad(grid.astype(np.float32), reach, mode="constant", constant_values=beyond)
    out = np.full(grid.shape, -np.inf if highest else np.inf, dtype=np.float32)
    buffer = np.empty((ROWS, nx), dtype=np.float32)
    better = np.maximum if highest else np.minimum
    for row in range(0, ny, ROWS):  # (a strip at a time: four times as quick as the whole grid)
        best = out[row : row + ROWS]
        moved = buffer[: best.shape[0]]
        for iy, ix, offset in cells:
            top, left = reach + iy + row, reach + ix
            view = padded[top : top + best.shape[0], left : left + nx]
            np.subtract(view, np.float32(offset if highest else -offset), out=moved)
            better(best, moved, out=best)
    return out.astype(float)


class Field:
    """Heights over a grid: a part seen from above, or a flat floor with its walls."""

    def __init__(self, box, cell):
        self.x0, self.y0 = float(box[0]), float(box[1])
        self.cell = float(cell)
        self.nx = max(2, int(math.ceil((box[2] - box[0]) / self.cell)))
        self.ny = max(2, int(math.ceil((box[3] - box[1]) / self.cell)))
        self.heights = np.full((self.ny, self.nx), NONE)

    @staticmethod
    def cell_for(box, tools):
        """A cell that shows the smallest tool's round, and no more cells than a second takes."""
        small = min(float(t["diameter"]) for t in tools)
        big = max(float(t["diameter"]) for t in tools)
        area = max((box[2] - box[0]) * (box[3] - box[1]), 1e-6)
        return max(small / 24.0, big / 60.0, math.sqrt(area / MAX_CELLS), 0.02)

    @classmethod
    def of_part(cls, points, triangles, tools, margin):
        """The part given as triangles, `margin` of nothing round it."""
        xs, ys, zs = zip(*points)
        box = (min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin)
        out = cls(box, cls.cell_for(box, tools))
        low, high = min(zs) - 1.0, max(zs)
        stock = Stock([box[0], box[1], low, box[2], box[3], high], out.cell)
        stock.fill(points, triangles)
        out.heights = np.where(stock.heights > low + 1e-6, stock.heights, NONE)
        out.ny, out.nx = out.heights.shape
        out._crests(np.asarray(points, dtype=float), np.asarray(triangles, dtype=int))
        return out

    def _crests(self, points, triangles):
        """The triangles' own edges, in every cell they cross: a crest between the middles of
        two cells is as high as it is."""
        edges = np.concatenate([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
        edges = np.unique(np.sort(edges, axis=1), axis=0)
        a, b = points[edges[:, 0]], points[edges[:, 1]]
        steps = np.ceil(np.hypot(*(b - a)[:, :2].T) / self.cell).astype(int) + 1
        for count in np.unique(steps):
            some = steps == count
            for f in np.linspace(0.0, 1.0, count + 1):
                p = a[some] + (b[some] - a[some]) * f
                ix = np.clip(((p[:, 0] - self.x0) / self.cell).astype(int), 0, self.nx - 1)
                iy = np.clip(((p[:, 1] - self.y0) / self.cell).astype(int), 0, self.ny - 1)
                np.maximum.at(self.heights, (iy, ix), p[:, 2])

    @classmethod
    def of_floor(cls, loops, bottom, top, tools, margin):
        """A flat floor inside `loops`, walls up to `top` all round it (and on its islands)."""
        xs = [p[0] for loop in loops for p in loop]
        ys = [p[1] for loop in loops for p in loop]
        box = (min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin)
        out = cls(box, cls.cell_for(box, tools))
        x, y = np.meshgrid(*out.middles())
        floor = inside(np.column_stack([x.ravel(), y.ravel()]), *pieces_of(loops))
        out.heights = np.where(floor.reshape(x.shape), float(bottom), float(top))
        return out

    def within(self, heights, box):
        """Heights over a box (the stock) only: beside it there is nothing."""
        xs, ys = self.middles()
        ok = (
            (ys > box[1] - EPS)[:, None]
            & (ys < box[4] + EPS)[:, None]
            & (xs > box[0] - EPS)[None, :]
            & (xs < box[3] + EPS)[None, :]
        )
        return np.where(ok, np.minimum(heights, box[5]), NONE)

    def middles(self):
        return (
            self.x0 + (np.arange(self.nx) + 0.5) * self.cell,
            self.y0 + (np.arange(self.ny) + 0.5) * self.cell,
        )

    def tips(self, tool, margin=0.0):
        """How low the tool's tip may go over each cell without touching (NONE: any). `margin`:
        cells it reaches only in part count too (1: never too low)."""
        return _spread(self.heights, _kernel(tool, self.cell, margin), True, NONE)

    def left_by(self, tool):
        """What stands after the tool has been everywhere it can."""
        return _spread(self.tips(tool), _kernel(tool, self.cell), False, np.inf)

    def taken_from(self, stock, grown=False):
        """A simulation's stock (manufacture_sim.Stock) on this grid. `grown`: each of its
        cells as high as its neighbours (it counts a cell cut when its middle is)."""
        xs, ys = self.middles()
        ix = np.floor((xs - stock.box[0]) / stock.cell).astype(int)
        iy = np.floor((ys - stock.box[1]) / stock.cell).astype(int)
        ok_x, ok_y = (ix >= 0) & (ix < stock.nx), (iy >= 0) & (iy < stock.ny)
        out = np.full(self.heights.shape, NONE)
        heights = _grow(stock.heights) if grown else stock.heights
        heights = np.where(heights > stock.bottom + 1e-6, heights, NONE)
        found = heights[np.clip(iy, 0, stock.ny - 1)][:, np.clip(ix, 0, stock.nx - 1)]
        return np.where(ok_y[:, None] & ok_x[None, :], found, out)

    def at(self, grid, points):
        """A grid's values at (x, y) places; NONE beside it."""
        p = np.asarray([q[:2] for q in points], dtype=float).reshape(-1, 2)
        ix = np.floor((p[:, 0] - self.x0) / self.cell).astype(int)
        iy = np.floor((p[:, 1] - self.y0) / self.cell).astype(int)
        ok = (ix >= 0) & (ix < self.nx) & (iy >= 0) & (iy < self.ny)
        return np.where(
            ok, grid[np.clip(iy, 0, self.ny - 1), np.clip(ix, 0, self.nx - 1)], NONE
        )


class Rest:
    """Where `tool` would cut something of `left` (the heights that stand, on `field`'s grid) that
    it can take: what it cannot reach itself is no rest. known: is `left` what really stands (a
    simulation), or only what a tool that was everywhere would leave: then the tool comes down at
    the plunge feed all the way from the material's top."""

    def __init__(self, field, left, tool, ignore=SLIVER, stands=None):
        """`stands`: the same with a margin, for the quick ways down. `ignore`:
        material no thicker than this is no rest (the ridges between the passes of a ball end
        mill), except round about some that is."""
        self.field = field
        self.known = stands is not None
        more = left - field.left_by(tool)
        some = more > max(float(ignore), SLIVER)
        self.any = bool(some.any())
        if ignore > SLIVER + EPS and self.any:
            # (and as wide: a skin on an upright wall is high, and as thin as a ridge)
            thin = max(1.0, 0.5 * float(ignore) / field.cell)
            some = _spread(some.astype(float), _disc(thin), False, 0.0)
            self.any = bool(some.any())
            near = _spread(some, _disc(0.5 * float(tool["diameter"]) / field.cell), True, 0.0)
            some = (near > 0.5) & (more > SLIVER)
        waits = np.where(some, left, NONE)
        kernel = _kernel(tool, field.cell)
        self._cuts = _spread(waits, kernel, True, NONE)
        self._free = None
        if self.known:
            self._free = _spread(stands, _kernel(tool, field.cell, 1.0), True, NONE)

    def keeps(self, points, slack=0.0):
        z = np.array([p[2] for p in points])
        return z < self.field.at(self._cuts, points) - 0.5 * SLIVER

    def free(self, point):
        """The height down to which the tool touches nothing at a place."""
        return float(self.field.at(self._free, [point])[0])


class _Run:
    """Cutting moves kept in one go. `before`: the engine's own lines that lead to it, or None
    when something was left out before it."""

    def __init__(self, before):
        self.before, self.moves = before, []


def _runs(items, boundary, rest, step, join, reach):
    """The toolpath as runs of what stays, and what comes after the last one (None: something
    was left out there)."""
    cuts = [i for i, m in enumerate(items) if isinstance(m, Move) and m.cmd != "G0" and m.xy_moves()]
    counts, points = [], []
    for i in cuts:
        m = items[i]
        n = max(1, int(math.ceil(m.length() / step)))
        counts.append(n)
        points += [m.point_at(k / float(n)) for k in range(n + 1)]
    if not cuts:
        return [], list(items)
    within = boundary.keeps(points) if boundary is not None else np.ones(len(points), dtype=bool)
    wanted = rest.keeps(points) if rest is not None else np.ones(len(points), dtype=bool)
    # [move, from, to, length, stays inside the boundary, is wanted]: the toolpath in short pieces
    bits, at = [], 0
    for i, n in zip(cuts, counts):
        m = items[i]
        size = m.length() / n
        for k in range(n):
            f0, f1 = k / float(n), (k + 1) / float(n)
            a, b = bool(within[at + k]), bool(within[at + k + 1])
            want = bool(wanted[at + k] or wanted[at + k + 1])
            if a == b:
                bits.append([i, f0, f1, size, a, want])
                continue
            low, high = f0, f1  # (just where it crosses the boundary)
            for _try in range(14):
                mid = (low + high) / 2.0
                same = bool(boundary.keeps([m.point_at(mid)])[0]) == a
                low, high = (mid, high) if same else (low, mid)
            cross = low if a else high
            for g0, g1, stays in ((f0, cross, a), (cross, f1, b)):
                if g1 - g0 > 1e-9:
                    bits.append([i, g0, g1, m.length() * (g1 - g0), stays, want])
        at += n + 1
    if rest is not None:
        _widen(items, bits, reach, join)
    runs, before, last = [], [], -1
    whole = True  # nothing left out since the last run
    joined = False  # the piece before this one stays
    for i, f0, f1, _size, stays, want in bits:
        for other in items[last + 1 : i] if i > last else ():
            before.append(other)
            joined = False
        if stays and want:
            if not joined:
                runs.append(_Run(before if whole else None))
                if not whole and runs[-1].before is None:
                    runs[-1].words = [b for b in before if not isinstance(b, Move)]
                before, whole = [], True
            run = runs[-1].moves
            if run and joined and run[-1][0] == i and abs(run[-1][2] - f0) < 1e-9:
                run[-1][2] = f1
            else:
                run.append([i, f0, f1])
            joined = True
        else:
            whole = joined = False
        last = i
    for run in runs:
        run.moves = [_part(items[i], f0, f1) for i, f0, f1 in run.moves]
    return runs, (before + list(items[last + 1 :])) if whole else None


def _widen(items, bits, reach, join):
    """Rest: a little more at both ends of a run (the tool comes in beside the material), and
    short ways through the air stay as they are (quicker than up and down again)."""
    n = len(bits)
    ends = [
        k + 1 >= n
        or not bits[k + 1][4]
        or (
            bits[k + 1][0] != bits[k][0]
            and any(True for _m in items[bits[k][0] + 1 : bits[k + 1][0]])
        )
        for k in range(n)
    ]
    want = [b[5] for b in bits]
    out = list(want)
    for way in (1, -1):
        left = 0.0
        order = range(n) if way == 1 else range(n - 1, -1, -1)
        for k in order:
            broken = ends[k - 1] if way == 1 and k else ends[k] if way == -1 else False
            if broken or not bits[k][4]:
                left = 0.0
            if want[k]:
                left = reach
            elif left > 0.0:
                out[k] = True
                left -= bits[k][3]
    start, gap = None, 0.0
    for k in range(n):
        if out[k] and bits[k][4]:
            if start is not None and gap <= join:
                for j in range(start, k):
                    out[j] = True
            start, gap = (None if ends[k] else k + 1), 0.0
            continue
        gap += bits[k][3]
        if not bits[k][4] or ends[k]:
            start = None
    for b, w in zip(bits, out):
        b[5] = w


def _part(m, f0, f1):
    if f0 > 1e-12:
        m = m.split(f0)[1]
    if f1 < 1.0 - 1e-12:
        m = m.split((f1 - f0) / (1.0 - f0))[0]
    return m


def _slope(run, over, angle, feed):
    """Down onto the run's start from `over` mm above it, there and back over its first piece:
    always above the run, so never into the part."""
    slope = math.tan(math.radians(max(0.5, min(45.0, angle))))
    way, left = [], max(over / (2.0 * slope), 0.2)
    left = min(left, 25.0)
    for m in run:
        size = m.length()
        if size <= EPS:
            continue
        way.append(m if size <= left else m.split(left / size)[0])
        left -= size
        if left <= EPS:
            break
    size = sum(m.length() for m in way)
    if size <= EPS:
        return None
    turns = max(1, int(math.ceil(over / (2.0 * size * slope))))
    if turns > 60:
        return None
    back = [
        Move({"G2": "G3", "G3": "G2"}.get(m.cmd, m.cmd), m.end, m.start, m.centre)
        for m in reversed(way)
    ]
    out, gone, whole = [], 0.0, 2.0 * size * turns
    for m in (way + back) * turns:
        a = over * (1.0 - gone / whole)
        gone += m.length()
        b = over * max(0.0, 1.0 - gone / whole)
        out.append(
            Move(m.cmd, m.start[:2] + (m.start[2] + a,), m.end[:2] + (m.end[2] + b,), m.centre, feed)
        )
    out[-1].end = run[0].start
    return out


def kept(gcode, spec, boundary=None, rest=None, surface=None):
    """The toolpath with only what the boundary and the rest want: (G-code, how many mm of
    cutting it was, how many are left). spec: {"lift": how high it goes between two pieces,
    "top": the material's top, "hop": how far apart two pieces may be to go over the surface,
    "deep": how deep one step goes when the step before took what is above (else None), "ramp":
    degrees or None (straight down), "ramp_over": how much of the way down is a ramp (None: all),
    "link": over the surface to the next row where the engine goes up and down again, "plunge",
    "ramp_feed": mm/s, "step": mm, "diameter"}. surface: (field, how low the tip may go), for the
    ways over the part."""
    items = read(gcode)
    d = float(spec["diameter"])
    step = float(spec.get("step") or min(0.5, d / 12.0))
    was = sum(m.length() for m in items if isinstance(m, Move) and m.cmd != "G0" and m.xy_moves())
    runs, tail = _runs(items, boundary, rest, step, 1.5 * d, max(2.0 * step, 0.1 * d))
    if not runs:
        return "", was, 0.0
    lift, top = float(spec["lift"]), float(spec["top"])
    out, here = [], None
    for run in runs:
        moves = run.moves
        start = moves[0].start
        if run.before is not None and (
            here is None or (_near(run.before, here, start) and _still_free(run.before, rest, top))
        ):
            over = None
            if spec.get("link") and any(isinstance(m, Move) and m.cmd == "G0" for m in run.before):
                over = _over(here, start, spec, boundary, surface, moves[0].feed)
            if over is None:
                out += run.before
            else:
                out += [m for m in run.before if not isinstance(m, Move)] + over
        else:
            out += getattr(run, "words", [])
            over = _over(here, start, spec, boundary, surface, moves[0].feed)
            out += over if over is not None else _down(here, run, spec, rest, lift, top)
        out += moves
        here = moves[-1].end
    if tail is not None:
        out += tail
    elif here[2] < lift - EPS:
        out.append(Move("G0", here, here[:2] + (lift,)))
    _plunges(out, spec.get("plunge"))
    return write(out), was, sum(m.length() for run in runs for m in run.moves)


def _plunges(items, feed):
    """The way straight down after a quick move is at the Plunge Feedrate (FreeCAD's 3D
    operations go down into the stock at the cutting feed)."""
    quick = False
    for m in items:
        if not isinstance(m, Move):
            quick = m.split()[:1] in (["G0"], ["G00"]) or quick and m.startswith("(")
            continue
        if feed and quick and m.cmd == "G1" and not m.xy_moves() and m.end[2] < m.start[2] - EPS:
            m.feed = feed
        quick = m.cmd == "G0"


def sided(gcode, field, tool, climb):
    """A toolpath of level rounds, each run the way Climb or Conventional says: with Climb the
    material is on the right of the way (the spindle turns clockwise). FreeCAD's rounds all turn
    alike, whichever side the material is on."""
    tips = field.tips(tool)
    beside = max(2.0 * field.cell, 0.1 * float(tool["diameter"]))
    out, round_ = [], []

    def close():
        if len(round_) > 2 and is_closed(round_):
            points, sizes = [], []
            for m in round_:
                (x, y, _z), (tx, ty) = m.point_at(0.5), m.tangent()
                points += [(x + ty * beside, y - tx * beside), (x - ty * beside, y + tx * beside)]
                sizes.append(m.length())
            found = field.at(tips, points).reshape(-1, 2)
            on_right = float((np.sign(found[:, 0] - found[:, 1]) * np.array(sizes)).sum())
            if on_right and (on_right > 0) != bool(climb):
                round_[:] = turned_back(round_)
        out.extend(round_)
        del round_[:]

    for m in read(gcode):
        level = isinstance(m, Move) and m.cmd != "G0" and abs(m.end[2] - m.start[2]) < EPS
        if not (level and m.xy_moves()):
            close()
            out.append(m)
            continue
        if round_ and abs(round_[-1].end[2] - m.start[2]) > EPS:
            close()
        round_.append(m)
    close()
    return write(out)


def _near(before, here, start):
    """Do the engine's own lines lead from `here` to `start`?"""
    moves = [m for m in before if isinstance(m, Move)]
    if not moves:
        return _len(_sub(here, start)) < 1e-3 and abs(here[2] - start[2]) < 1e-3
    a, b = moves[0].start, moves[-1].end
    return (
        max(abs(p - q) for p, q in zip(a, here)) < 1e-3
        and max(abs(p - q) for p, q in zip(b, start)) < 1e-3
    )


def _still_free(before, rest, top):
    """The engine's quick ways at depth lead over what it cut before: with Rest Machining some of
    that was left out, so they are taken only where nothing is known to stand."""
    if rest is None:
        return True
    for m in before:
        if not isinstance(m, Move) or not m.xy_moves() or min(m.start[2], m.end[2]) > top - EPS:
            continue
        if not rest.known:
            return False
        n = max(1, int(math.ceil(m.length() / rest.field.cell)))
        way = [m.point_at(k / float(n)) for k in range(n + 1)]
        if (rest.field.at(rest._free, way) > np.array([p[2] for p in way]) + 1e-3).any():
            return False
    return True


def _over(here, start, spec, boundary, surface, feed):
    """Straight over the part's surface to a piece right beside, or None."""
    if here is None or surface is None:
        return None
    far = _len(_sub(start, here))
    if far > float(spec.get("hop") or 0.0):
        return None
    if spec.get("deep") and start[2] < here[2] - 0.5 * float(spec["deep"]):
        return None  # (a step deeper: it goes down as every step does)
    field, tips = surface
    n = max(1, int(math.ceil(far / field.cell)))
    way = [
        tuple(here[i] + (start[i] - here[i]) * k / float(n) for i in range(3)) for k in range(n + 1)
    ]
    if boundary is not None and not boundary.keeps(way, 0.02).all():
        return None
    # (as high as the part is on either side of each place: the way between two is straight)
    low = field.at(tips, way)
    out, at = [], tuple(here)
    for k in range(1, n):
        z = max(way[k][2], *(float(low[j]) for j in (k - 1, k, k + 1)))
        q = way[k][:2] + (z,)
        if z > at[2] + EPS and k == 1:
            out.append(Move("G1", at, at[:2] + (z,), None, feed))
            at = at[:2] + (z,)
        out.append(Move("G1", at, q, None, feed))
        at = q
    if at[2] > start[2] + EPS and at[:2] != tuple(start[:2]):
        out.append(Move("G1", at, tuple(start[:2]) + (at[2],), None, feed))
        at = tuple(start[:2]) + (at[2],)
    if max(abs(p - q) for p, q in zip(at, start)) > EPS:
        down = at[:2] == tuple(start[:2]) and at[2] > start[2] + SLIVER
        out.append(Move("G1", at, tuple(start), None, (spec.get("plunge") or feed) if down else feed))
    return out


def _down(here, run, spec, rest, lift, top):
    """Up, across and down to a run's start: quickly as far as nothing can be there."""
    start = run.moves[0].start
    out = []
    if here is None:
        out += ["G0 Z%.6f" % lift, "G0 X%.6f Y%.6f" % start[:2]]
    else:
        if here[2] < lift - EPS:
            out.append(Move("G0", here, here[:2] + (lift,)))
        out.append(Move("G0", here[:2] + (max(lift, here[2]),), start[:2] + (lift,)))
    clear, height = top, lift  # (at the plunge feed from the Feed Height, as the engine)
    if rest is not None and rest.known:
        clear = min(clear, rest.free(start))
        height = clear + GAP
    if spec.get("deep") and rest is None:
        clear = min(clear, start[2] + float(spec["deep"]))
        height = clear + GAP
    clear = max(clear, start[2])
    height = min(lift, max(height, clear + GAP))
    if height < lift - EPS:
        out.append(Move("G0", start[:2] + (lift,), start[:2] + (height,)))
    down = None
    if spec.get("ramp") and clear > start[2] + SLIVER:
        # (straight down to one step over it: the step before took what was above)
        over = height - start[2]
        if spec.get("ramp_over") and over > float(spec["ramp_over"]) + GAP + EPS:
            over = float(spec["ramp_over"]) + GAP
            low = start[:2] + (start[2] + over,)
            out.append(Move("G1", start[:2] + (height,), low, None, spec.get("plunge")))
        down = _slope(run.moves, over, float(spec["ramp"]), spec.get("ramp_feed"))
        if down is None:
            height = start[2] + over
    if down is None:
        down = [Move("G1", start[:2] + (height,), start, None, spec.get("plunge"))]
    return out + down
