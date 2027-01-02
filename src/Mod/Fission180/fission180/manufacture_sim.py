# SPDX-License-Identifier: LGPL-2.1-or-later
"""Simulate for the MANUFACTURE workspace: the stock cut away by the tool as it follows the
toolpaths. No FreeCAD, no Qt (numpy only; unit tested).

Fission 180's own model, not FreeCAD's simulator: the stock is a height field (a grid over the
stock's footprint holding the height of the material left in each cell), which is exact for
three-axis milling from above (nothing is ever cut under an overhang there). Each move of the
tool lowers the cells under it to the tool's own shape (flat, ball, bull nose, chamfer, drill
point). That gives what FreeCAD's two simulators do not: the volume removed as a number, and
"the tool moved at rapid speed into material" found for every rapid move (a crash on a real
machine), and every move during which a part of the tool that does not cut (the shoulder
above the flutes, the shaft, the holder: tool_parts) is in material (Stock.touches). Clamps
and the machine are not known.
"""

import math
from .i18n import tr

try:
    import numpy as np
except Exception:  # pragma: no cover (FreeCAD ships numpy)
    np = None

from . import manufacture_sim_thread

MAX_CELLS = 60000
RAPID_RATE = 5000.0  # mm/min
COLLISION_TOL = 0.02  # mm of material a rapid move may touch before it counts


def tool_parts(tool):
    """[(name, how far above the tip it starts, radius)] of the tool's parts that do not cut,
    from the tool's sizes: the shoulder (the cutter's own diameter, from the flutes' end to
    the Shoulder Length), the shaft (Shaft Diameter, up to the Length Below Holder) and the
    holder (its diameter, above that). A part of no size is left out (a holder without a
    diameter is not known)."""
    r = float(tool.get("diameter") or 0.0) / 2.0
    flutes = float(tool.get("flute_length") or 0.0)
    shoulder = max(float(tool.get("shoulder_length") or 0.0), flutes)
    below = max(float(tool.get("body_length") or 0.0), shoulder)
    shaft = float(tool.get("shaft_diameter") or 0.0) / 2.0 or r
    holder = float((tool.get("holder") or {}).get("diameter") or 0.0) / 2.0
    out = []
    if flutes <= 0.0:
        return out
    if shoulder > flutes + 1e-9:
        neck = float(tool.get("neck_diameter") or 0.0) / 2.0  # (a thread mill's)
        out.append(("shoulder", flutes, neck if tool.get("type") == "thread" and neck else r))
    if below > shoulder + 1e-9 or not out:
        out.append(("shaft", shoulder, shaft))
    if holder > 0.0:
        out.append(("holder", below, holder))
    return out


def tool_profile(tool, distance):
    """How far above its tip the tool's cutting surface is at `distance` from its axis (mm);
    None outside the tool."""
    radius = float(tool["diameter"]) / 2.0
    if tool.get("type") == "tap":
        # what a tap clears is its thread's core (ISO 68-1: the diameter - 1.0825 pitch): the
        # thread itself is cut into the wall round the hole, which is no cut into the part
        radius = max(radius - 0.541266 * float(tool.get("pitch") or 0.0), 0.0)
    d = float(distance)
    if d > radius + 1e-9:
        return None
    kind = tool.get("type", "flat")
    if kind == "ball":
        return radius - math.sqrt(max(radius * radius - d * d, 0.0))
    if kind == "bull":
        r = min(float(tool.get("corner_radius") or 0.0), radius)
        flat = radius - r
        if d <= flat or r <= 0:
            return 0.0
        return r - math.sqrt(max(r * r - (d - flat) ** 2, 0.0))
    if kind in ("drill", "spot"):
        half = math.radians(max(1.0, min(179.0, float(tool.get("tip_angle") or 118.0))) / 2.0)
        return d / math.tan(half)
    if kind == "chamfer":
        tip = float(tool.get("tip_diameter") or 0.0) / 2.0
        if d <= tip:
            return 0.0
        side = math.radians(max(1.0, min(89.0, float(tool.get("taper_angle") or 45.0))))
        return (d - tip) / math.tan(side)
    return 0.0


class Stock:
    """The material left: `heights[iy, ix]` over the stock's box (setup coordinates)."""

    def __init__(self, box, cell=None, max_cells=MAX_CELLS):
        if np is None:
            raise RuntimeError(tr("Simulate needs numpy, which this FreeCAD does not have."))
        self.box = [float(v) for v in box]
        dx, dy = self.box[3] - self.box[0], self.box[4] - self.box[1]
        if cell is None:
            cell = max(math.sqrt(max(dx * dy, 1e-6) / float(max_cells)), 0.05)
        self.cell = float(cell)
        self.nx = max(2, int(math.ceil(dx / self.cell)))
        self.ny = max(2, int(math.ceil(dy / self.cell)))
        self.top = self.box[5]
        self.bottom = self.box[2]
        self.heights = np.full((self.ny, self.nx), self.top, dtype=float)
        self.start = None  # the material at the start when it is not the whole box
        self.top_bound = self.top  # nothing is higher (heights only go down)
        self._parts = []
        self._kernel = None
        self._tool = None
        self._reach = 0

    def reset(self):
        if self.start is not None:
            self.heights[:, :] = self.start
        else:
            self.heights[:, :] = self.top

    def fill(self, points, triangles):
        """The material at the start: the top of a solid given as triangles ([(x, y, z)],
        [(i, j, k)], the setup's coordinates), seen from above (Stock From preceding setup:
        what the setup before left). Each cell takes the highest the solid reaches over it or
        a neighbour (never less material than there is: the tool's moves are checked
        against at least what is there); a cell the solid misses is empty."""
        heights = np.full((self.ny, self.nx), self.bottom, dtype=float)
        xs = self.box[0] + (np.arange(self.nx) + 0.5) * self.cell
        ys = self.box[1] + (np.arange(self.ny) + 0.5) * self.cell
        pts = [tuple(float(c) for c in p) for p in points]
        for tri in triangles:
            a, b, c = (pts[int(i)] for i in tri)
            den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(den) < 1e-12:
                continue  # (a wall seen edge on)
            x0, x1 = min(a[0], b[0], c[0]), max(a[0], b[0], c[0])
            y0, y1 = min(a[1], b[1], c[1]), max(a[1], b[1], c[1])
            i0 = max(int(math.floor((x0 - self.box[0]) / self.cell - 0.5)), 0)
            i1 = min(int(math.ceil((x1 - self.box[0]) / self.cell - 0.5)), self.nx - 1)
            j0 = max(int(math.floor((y0 - self.box[1]) / self.cell - 0.5)), 0)
            j1 = min(int(math.ceil((y1 - self.box[1]) / self.cell - 0.5)), self.ny - 1)
            if i0 > i1 or j0 > j1:
                continue
            gx, gy = np.meshgrid(xs[i0 : i1 + 1], ys[j0 : j1 + 1])
            w1 = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / den
            w2 = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / den
            w3 = 1.0 - w1 - w2
            inside = (w1 >= -1e-9) & (w2 >= -1e-9) & (w3 >= -1e-9)
            z = w1 * a[2] + w2 * b[2] + w3 * c[2]
            window = heights[j0 : j1 + 1, i0 : i1 + 1]
            np.maximum(window, np.where(inside, z, self.bottom), out=window)
        self.start = np.minimum(_grow(heights), self.top)
        self.top_bound = float(self.start.max())
        self.reset()

    def volume(self):
        """The volume of the material left (mm3)."""
        return float(np.sum(self.heights - self.bottom) * self.cell * self.cell)

    def start_volume(self):
        if self.start is not None:
            return float(np.sum(self.start - self.bottom) * self.cell * self.cell)
        return float(self.nx * self.ny * self.cell * self.cell * (self.top - self.bottom))

    def set_tool(self, tool):
        if tool is self._tool:
            return
        self._tool = tool
        radius = float(tool["diameter"]) / 2.0
        reach = int(math.ceil(radius / self.cell))
        size = 2 * reach + 1
        kernel = np.full((size, size), np.inf)
        for iy in range(size):
            for ix in range(size):
                d = math.hypot(ix - reach, iy - reach) * self.cell
                # (a cell counts when its middle is under the tool; a tool thinner than a
                # cell still cuts the cell it is in)
                offset = tool_profile(tool, 0.0 if d < 1e-9 else d)
                if offset is not None:
                    kernel[iy, ix] = offset
        self._kernel = kernel
        self._reach = reach
        self._parts = []
        for name, bottom, r in tool_parts(tool):
            n = int(math.ceil(r / self.cell))
            ys, xs = np.mgrid[-n : n + 1, -n : n + 1]
            # (a part that only touches a wall beside it, as the shoulder of a contour's
            # tool does the part's side, is not in it: half a cell is left for that)
            mask = np.hypot(xs, ys) * self.cell <= max(r - 0.5 * self.cell, 0.0) + 1e-9
            self._parts.append((name, bottom, n, mask))

    def _window(self, x, y):
        cx = int(round((x - self.box[0]) / self.cell - 0.5))  # (the cell whose middle is nearest)
        cy = int(round((y - self.box[1]) / self.cell - 0.5))
        r = self._reach
        x0, x1 = max(cx - r, 0), min(cx + r + 1, self.nx)
        y0, y1 = max(cy - r, 0), min(cy + r + 1, self.ny)
        if x0 >= x1 or y0 >= y1:
            return None
        kernel = self._kernel[y0 - (cy - r) : y1 - (cy - r), x0 - (cx - r) : x1 - (cx - r)]
        return (slice(y0, y1), slice(x0, x1)), kernel

    def stamp(self, x, y, z, check=False, took=None):
        """The tool with its tip at (x, y, z): the material under it is cut away. With
        `check`, returns how deep it was in material before (mm; 0 when it touched none).
        `took`: a list [deepest mm, mm3] of what was cut away, added to."""
        found = self._window(x, y)
        if found is None:
            return 0.0
        window, kernel = found
        surface = z + kernel
        cells = self.heights[window]
        depth = 0.0
        if check:
            # (a column cut right through is empty: a drill comes back up out of its own hole)
            over = np.where(cells > self.bottom + 1e-9, cells - surface, -np.inf)
            over = over[np.isfinite(over)]
            if over.size:
                depth = max(float(over.max()), 0.0)
        if took is not None:
            gone = cells - np.maximum(surface, self.bottom)
            gone = gone[gone > 1e-6]
            if gone.size:
                took[0] = max(took[0], float(gone.max()))
                took[1] += float(gone.sum()) * self.cell * self.cell
        np.minimum(cells, np.maximum(surface, self.bottom), out=cells)
        return depth

    def touches(self, x, y, z):
        """[(part, how deep, (x, y, z))] of the tool's parts that do not cut (the shoulder
        above the flutes, the shaft, the holder: tool_parts) and are in material with the
        tool's tip at (x, y, z)."""
        out = []
        top = self.top_bound
        for name, bottom, n, mask in self._parts:
            if z + bottom >= top - COLLISION_TOL:
                continue  # (nothing is that high: heights only go down)
            cx = int(round((x - self.box[0]) / self.cell - 0.5))
            cy = int(round((y - self.box[1]) / self.cell - 0.5))
            x0, x1 = max(cx - n, 0), min(cx + n + 1, self.nx)
            y0, y1 = max(cy - n, 0), min(cy + n + 1, self.ny)
            if x0 >= x1 or y0 >= y1:
                continue
            m = mask[y0 - (cy - n) : y1 - (cy - n), x0 - (cx - n) : x1 - (cx - n)]
            cells = self.heights[y0:y1, x0:x1][m]
            if cells.size and float(cells.max()) > self.bottom + 1e-9:
                depth = float(cells.max()) - (z + bottom)
                if depth > COLLISION_TOL:
                    out.append((name, depth, (x, y, z)))
        return out

    def cut(self, p0, p1, check=False, contacts=None, took=None):
        """The tool moved in a straight line from p0 to p1; returns the deepest it was in
        material (with `check`). `contacts`: a list that gets touches() of every place along
        the move, before the cutter takes the material there away."""
        length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        steps = max(1, int(math.ceil(length / (0.6 * self.cell))))
        deepest = 0.0
        look = contacts is not None and self._parts
        for i in range(0 if check else 1, steps + 1):
            t = i / float(steps)
            x = p0[0] + (p1[0] - p0[0]) * t
            y = p0[1] + (p1[1] - p0[1]) * t
            z = p0[2] + (p1[2] - p0[2]) * t
            if look:
                contacts.extend(self.touches(x, y, z))
            depth = self.stamp(x, y, z, check, took)
            deepest = max(deepest, depth)
        return deepest


def _grow(heights):
    """Each cell as high as the highest of it and its eight neighbours."""
    padded = np.pad(heights, 1, mode="edge")
    out = heights.copy()
    ny, nx = heights.shape
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            np.maximum(out, padded[dy : dy + ny, dx : dx + nx], out=out)
    return out


REST_CELLS = 160  # the material left: at most this many cells along each side (neighbouring
# cells of one height are one box, so flat places stay a few big boxes and only the edges
# of what was cut are fine)
REST_STEP = 0.01  # mm: its heights are rounded up to this


def rest_boxes(stock, cells=REST_CELLS):
    """The material a simulation left (Fusion's rest material, for the next setup's "From
    preceding setup") as boxes [(x0, y0, z0, x1, y1, z1)] in the setup's coordinates, never
    less than there is: each cell first takes the highest of its neighbours (the simulation
    counts a cell cut when its middle is under the tool), then groups of cells take their
    highest (at most `cells` groups along a side), heights rounded up; neighbouring groups of
    one height are one box (a flat place stays one big box, the edges of what was cut are
    fine). Empty where every cell was cut to the bottom."""
    grown = _grow(stock.heights)
    ny, nx = grown.shape
    k = max(1, int(math.ceil(max(nx, ny) / float(cells))))
    gy, gx = int(math.ceil(ny / float(k))), int(math.ceil(nx / float(k)))
    padded = np.full((gy * k, gx * k), stock.bottom, dtype=float)
    padded[:ny, :nx] = grown
    coarse = padded.reshape(gy, k, gx, k).max(axis=(1, 3))
    q = np.minimum(
        np.ceil((coarse - stock.bottom) / REST_STEP - 1e-6) * REST_STEP, stock.top - stock.bottom
    )
    size = k * stock.cell
    x_at = lambda i: min(stock.box[0] + i * size, stock.box[3])  # noqa: E731
    y_at = lambda j: min(stock.box[1] + j * size, stock.box[4])  # noqa: E731
    boxes = []
    open_ = {}  # (i0, i1, height) -> index in boxes of the box that reaches the row before
    for j in range(gy):
        runs = []
        i = 0
        while i < gx:
            h = q[j, i]
            i1 = i
            while i1 + 1 < gx and abs(q[j, i1 + 1] - h) < 1e-9:
                i1 += 1
            if h > 1e-9:
                runs.append((i, i1 + 1, round(float(h), 6)))
            i = i1 + 1
        now = {}
        for run in runs:
            if run in open_:
                b = boxes[open_[run]]
                boxes[open_[run]] = (b[0], b[1], b[2], b[3], y_at(j + 1), b[5])
                now[run] = open_[run]
            else:
                boxes.append(
                    (
                        x_at(run[0]),
                        y_at(j),
                        stock.bottom,
                        x_at(run[1]),
                        y_at(j + 1),
                        stock.bottom + run[2],
                    )
                )
                now[run] = len(boxes) - 1
        open_ = now
    return [b for b in boxes if b[3] - b[0] > 1e-9 and b[4] - b[1] > 1e-9]


class Load:
    """How much one operation's cuts take at once. `pass_`: the worst pass, (mm deep, mm
    wide, place), that took more than an end mill stands: deeper than 1.25 times its diameter with its
    whole width in material, or than twice its diameter with near half of it; over at least
    a third of a diameter of the way. `down`: the deepest it was fed straight down into solid material,
    (mm, place). Drills and taps have rules of their own (manufacture._check_drill_fits)."""

    STEP = 2.0  # mm of the way looked at together

    def __init__(self, tool):
        self.d = float(tool["diameter"])
        self.mill = tool.get("type") in ("flat", "bull", "ball", "face")
        self.pass_ = None
        self.down = None
        self._way = self._deep = self._took = self._over = self._fed = 0.0

    def add(self, kind, a, b, took):
        if not self.mill:
            return
        side = math.hypot(b[0] - a[0], b[1] - a[1])
        if side < 1e-6:
            if b[2] < a[2]:
                area = math.pi * self.d * self.d / 4.0
                if took[1] > 0.5 * area * min(took[0], a[2] - b[2]):
                    self._fed += min(took[0], a[2] - b[2])
                    if self.down is None or self._fed > self.down[0]:
                        self.down = (self._fed, tuple(b))
            return
        self._fed = 0.0
        self._way += side
        self._deep = max(self._deep, took[0])
        self._took += took[1]
        if self._way < self.STEP:
            return
        wide = self._took / (self._deep * self._way) if self._deep > 1e-6 else 0.0
        limit = (
            1.25 * self.d if wide > 0.8 * self.d else 2.0 * self.d if wide > 0.45 * self.d else None
        )
        if limit is not None and self._deep > limit + 0.05:
            self._over += self._way
            if self._over >= 0.3 * self.d and (self.pass_ is None or self._deep > self.pass_[0]):
                self.pass_ = (self._deep, min(wide, self.d), tuple(b))
        else:
            self._over = 0.0
        self._way = self._deep = self._took = 0.0


class Playback:
    """The moves of some operations played against a Stock. `operations`: [{"label", "tool":
    a tool dictionary, "segments": manufacture_core.moves(), "way_in": way_in()}]. advance(seconds) cuts what
    the tool does in that machining time and returns where it is; seek(seconds) jumps (back
    too: the stock starts fresh). `hits`: [{"operation", "label", "line", "part" (shoulder |
    shaft | holder), "point", "depth"}] for every move during which a part of the tool that
    does not cut was in material. `collisions`: [{"operation", "line", "point", "depth"}] for
    rapid moves that went into material. An operation's "threads" (the arguments of a
    manufacture_sim_thread.Wall each): the holes and bosses it threads; `walls` has them, cut
    as far as the simulation has come. `surface`: ([points], [triangles]) of the material
    at the start when it is not the whole box (Stock.fill)."""

    def __init__(
        self, box, operations, rapid_rate=RAPID_RATE, cell=None, max_cells=MAX_CELLS, surface=None
    ):
        self.stock = Stock(box, cell, max_cells)
        if surface is not None:  # (the material at the start: Stock.fill's triangles)
            self.stock.fill(*surface)
        self.rapid_rate = float(rapid_rate)
        self.operations = operations
        self.walls = []
        self._walls_of = {}  # operation index -> its walls
        count = sum(len(op.get("threads") or []) for op in operations)
        for index, op in enumerate(operations):
            for spec in op.get("threads") or []:
                detail = max(0.4, min(1.0, math.sqrt(6.0 / count)))
                wall = manufacture_sim_thread.Wall(detail=detail, **spec)
                # (a hole threaded twice, roughed and finished: one wall)
                known = [w for w in self.walls if w.key() == wall.key()]
                if not known:
                    self.walls.append(wall)
                self._walls_of.setdefault(index, []).append(known[0] if known else wall)
        self.steps = []  # (operation index, kind, p0, p1, seconds, line)
        self.ways = {}  # {step: the way in before it}: checked with it, no moves of their own
        self.cut_length = 0.0
        self.rapid_length = 0.0
        for index, op in enumerate(operations):
            for seg in op.get("way_in") or []:
                # (from the operation before, or from over the stock: checked, not timed)
                a, b = seg["points"][0], seg["points"][-1]
                self.ways.setdefault(len(self.steps), []).append((index, a, b, seg.get("line")))
            for seg in op["segments"]:
                rate = self.rapid_rate if seg["kind"] == "rapid" else float(seg.get("feed") or 0.0)
                points = seg["points"]
                polygon = sum(
                    math.sqrt(sum((b[i] - a[i]) ** 2 for i in range(3)))
                    for a, b in zip(points, points[1:])
                )
                # (an arc's points are a polygon, a little shorter than the arc itself)
                stretch = float(seg.get("length") or polygon) / polygon if polygon > 1e-9 else 1.0
                for a, b in zip(points, points[1:]):
                    length = stretch * math.sqrt(sum((b[i] - a[i]) ** 2 for i in range(3)))
                    if length < 1e-9:
                        continue
                    seconds = 60.0 * length / rate if rate > 0 else 0.0
                    self.steps.append((index, seg["kind"], a, b, seconds, seg.get("line")))
                    if seg["kind"] == "rapid":
                        self.rapid_length += length
                    else:
                        self.cut_length += length
                dwell = float(seg.get("dwell") or 0.0)
                if dwell > 0 and points:
                    self.steps.append(
                        (index, "dwell", points[-1], points[-1], dwell, seg.get("line"))
                    )
        self.total = sum(s[4] for s in self.steps)
        self.reset()

    def reset(self):
        self.stock.reset()
        for wall in self.walls:
            wall.reset()
        self.at = 0  # the step being played
        self.into = 0.0  # seconds into it
        self.time = 0.0
        self.collisions = []
        self.hits = []  # the shoulder, shaft or holder in material (Stock.touches)
        self._came = set()  # the steps whose way in was played
        self.loads = {}  # {operation: Load}: how much material its cuts take at once
        self.position = tuple(self.steps[0][2]) if self.steps else (0.0, 0.0, self.stock.top)
        self.operation = self.steps[0][0] if self.steps else 0

    def done(self):
        return self.at >= len(self.steps)

    def progress(self):
        return 1.0 if self.total <= 0 else min(1.0, self.time / self.total)

    def tool(self):
        if not self.operations:
            return None
        return self.operations[min(self.operation, len(self.operations) - 1)]["tool"]

    def advance(self, seconds):
        """Play `seconds` of machining time; returns the tool's position."""
        left = float(seconds)
        while self.at < len(self.steps) and left >= 0:
            index, kind, p0, p1, duration, line = self.steps[self.at]
            self.operation = index
            self.stock.set_tool(self.operations[index]["tool"])
            if self.into <= 0.0 and self.at not in self._came:
                self._came.add(self.at)
                for way, a, b, at_line in self.ways.get(self.at) or ():
                    self._cut(way, "rapid", a, b, at_line)
            remaining = duration - self.into
            if left < remaining and duration > 0:
                f0 = self.into / duration
                self.into += left
                f1 = self.into / duration
                a = tuple(p0[i] + (p1[i] - p0[i]) * f0 for i in range(3))
                b = tuple(p0[i] + (p1[i] - p0[i]) * f1 for i in range(3))
                self._cut(index, kind, a, b, line)
                self.position = b
                self.time += left
                return self.position
            f0 = self.into / duration if duration > 0 else 0.0
            a = tuple(p0[i] + (p1[i] - p0[i]) * f0 for i in range(3))
            self._cut(index, kind, a, tuple(p1), line)
            self.position = tuple(p1)
            self.time += max(remaining, 0.0)
            left -= max(remaining, 0.0)
            self.at += 1
            self.into = 0.0
        return self.position

    def step_moves(self, count=1):
        """Play the next `count` moves whole."""
        for _i in range(int(count)):
            if self.at >= len(self.steps):
                break
            remaining = self.steps[self.at][4] - self.into
            self.advance(max(remaining, 0.0))
            if self.at < len(self.steps) and self.steps[self.at][4] - self.into <= 0:
                self.advance(0.0)
        return self.position

    def seek(self, seconds):
        seconds = max(0.0, min(float(seconds), self.total))
        if seconds < self.time:
            self.reset()
        return self.advance(seconds - self.time)

    def finish(self):
        return self.advance(self.total - self.time + 1.0)

    def _cut(self, index, kind, a, b, line):
        if kind == "dwell":
            return
        rapid = kind == "rapid"
        for wall in self._walls_of.get(index, []) if not rapid else []:
            if math.hypot(b[0] - wall.center[0], b[1] - wall.center[1]) < 2.0 * wall.reach():
                wall.cut(a, b)
        touched = []
        took = None if rapid else [0.0, 0.0]
        depth = self.stock.cut(a, b, check=rapid, contacts=touched, took=took)
        if took is not None:
            load = self.loads.setdefault(index, Load(self.operations[index]["tool"]))
            load.add(kind, a, b, took)
        for part, how_deep, at in touched:
            last = self.hits[-1] if self.hits else None
            if (
                last is not None
                and last["line"] == line
                and last["operation"] == index
                and last["part"] == part
            ):
                last["depth"] = max(last["depth"], round(how_deep, 3))
                continue
            self.hits.append(
                {
                    "operation": index,
                    "label": self.operations[index].get("label", ""),
                    "line": line,
                    "part": part,
                    "point": [round(c, 3) for c in at],
                    "depth": round(how_deep, 3),
                }
            )
        if rapid and depth > COLLISION_TOL:
            last = self.collisions[-1] if self.collisions else None
            if last is not None and last["line"] == line and last["operation"] == index:
                last["depth"] = max(last["depth"], round(depth, 3))
                return
            self.collisions.append(
                {
                    "operation": index,
                    "label": self.operations[index].get("label", ""),
                    "line": line,
                    "point": [round(c, 3) for c in b],
                    "depth": round(depth, 3),
                }
            )

    def statistics(self):
        stock = self.stock
        threads = sum(w.volume() for w in self.walls)
        return {
            "time_s": round(self.total, 2),
            "played_s": round(self.time, 2),
            "cut_length": round(self.cut_length, 2),
            "rapid_length": round(self.rapid_length, 2),
            "start_volume": round(stock.start_volume(), 2),
            "volume": round(stock.volume() - threads, 2),
            "removed": round(stock.start_volume() - stock.volume() + threads, 2),
            "threads": sum(1 for w in self.walls if w.started()),
            "collisions": len(self.collisions),
            "holder_collisions": len(self.hits),
            "cell": round(stock.cell, 4),
        }
