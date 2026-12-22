# SPDX-License-Identifier: LGPL-2.1-or-later
"""An independent check of a posted NC program: would it break a tool, the part or the machine?

It shares nothing with the module it checks (fission180/manufacture*.py): the program's TEXT is
read by a parser of its own, the stock is a block of small cubes (3D voxels, not a height map),
the part is a formula written by hand, the tools are cut out of cubes from their sizes. No
FreeCAD in here (numpy only).

check(program, tools, part, stock, ...) -> [Fault(kind, depth mm, line, words)], the worst of
each kind for each tool. The kinds:

rapid       a G0 (or a cycle's rapid) with the tool in material
part        a cut into the part, deeper than one cube under its surface
shank       the shoulder, shaft or holder in material
plunge      a face mill fed straight down into material, or an end mill deeper than twice its
            diameter
tapsolid    a tap in material that no drill took away
tapfeed     a tap whose feed is not one pitch a turn
spindle     cutting with the spindle off, at 0 rpm, or turning the wrong way
feed        cutting without a feed
units       no G20 / G21 before the first move
start       moving sideways before the height is known
table       deeper under the stock than `under` mm
dogleg      a rapid sideways and down at once, near the material
hand        the program stops for a person (M0) while the spindle turns or the coolant runs
dry         cutting without the coolant the operation asks for
setups      not every setup of the program is cut
tool        a tool number the operations do not have
deep        one pass deeper than 1.5 times the tool's diameter with its whole width in material, or
            than 2.2 times with more than half of it
chips       a drill fed deeper than five times its diameter without a peck
"""

import math
import re
from collections import namedtuple

import numpy as np

Fault = namedtuple("Fault", "kind depth line words tool")
WORD = re.compile(r"([A-Z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")


class Block:
    """The stock and the part as cubes of `cell` mm, in the setup's coordinates. `part(x, y, z)`
    and `stock(x, y, z)`: arrays -> bool."""

    def __init__(self, box, part, stock=None, cell=0.4, margin=1.2):
        self.cell = float(cell)
        self.low = np.array([box[0] - margin, box[1] - margin, box[2] - margin])
        size = [box[i + 3] - box[i] + 2 * margin for i in range(3)]
        self.n = [int(math.ceil(s / cell)) for s in size]
        axes = [self.low[i] + (np.arange(self.n[i]) + 0.5) * cell for i in range(3)]
        x, y, z = np.meshgrid(*axes, indexing="ij")
        inside = np.ones(x.shape, dtype=bool)
        for c, i in ((x, 0), (y, 1), (z, 2)):
            inside &= (c > box[i]) & (c < box[i + 3])
        self.part = part(x, y, z)
        self.metal = inside if stock is None else stock(x, y, z)
        core = self.part.copy()  # (one cube under the surface: a wall the tool runs along is none)
        for axis in range(3):
            core &= np.roll(self.part, 1, axis) & np.roll(self.part, -1, axis)
        self.core = core
        self.box = box

    def window(self, at, reach, z0, z1):
        """(slices, dx, dy, dz) of the cubes round `at`; None outside."""
        lo = [at[0] - reach, at[1] - reach, at[2] + z0]
        hi = [at[0] + reach, at[1] + reach, at[2] + z1]
        cut, d = [], []
        for i in range(3):
            a = max(0, int(math.floor((lo[i] - self.low[i]) / self.cell)))
            b = min(self.n[i], int(math.ceil((hi[i] - self.low[i]) / self.cell)))
            if a >= b:
                return None
            cut.append(slice(a, b))
            d.append(self.low[i] + (np.arange(a, b) + 0.5) * self.cell - at[i])
        return tuple(cut), d


class Cutter:
    """A tool's cutting shape and what is above it, from its sizes (mm)."""

    def __init__(self, tool):
        self.tool = tool
        self.kind = tool["type"]
        self.r = float(tool["diameter"]) / 2.0
        self.flutes = float(tool.get("flute_length") or 3 * self.r * 2)
        if self.kind == "tap":  # (its core: the thread is cut into the wall)
            self.core = self.r - 0.5413 * float(tool.get("pitch") or 0.0)
        if self.kind == "thread":
            # one row of teeth on a neck: the teeth cut the thread into the wall (that much
            # slimmer here: `groove`), the neck above them must run free in the hole
            groove = float(tool.get("groove") or 0.0)
            neck = float(tool.get("neck_diameter") or 0.0) / 2.0 or self.r
            shaft = float(tool.get("shaft_diameter") or 0.0) / 2.0 or self.r
            self.r -= groove
            tall = max(1.0, 2.0 * groove)
            self.flutes = tall
            body = max(float(tool.get("body_length") or 0.0), tall + 5.0)
            free = max(tall, float(tool.get("shoulder_length") or 0.0))
            self.above = [(tall, free, neck), (free, max(body, free + 5.0), shaft)]
            return
        shoulder = max(self.flutes, float(tool.get("shoulder_length") or 0.0))
        body = max(shoulder, float(tool.get("body_length") or 0.0))
        shaft = float(tool.get("shaft_diameter") or 0.0) / 2.0 or self.r
        self.above = [(self.flutes, shoulder, self.r), (shoulder, max(body, shoulder + 5), shaft)]
        holder = float((tool.get("holder") or {}).get("diameter") or 0.0) / 2.0
        if holder:
            self.above.append((body, body + 45.0, holder))

    def bottom(self, d):
        """How far over the tip the tool begins at the distance d from its axis (inf: beyond)."""
        out = np.full(d.shape, np.inf)
        r = self.core if self.kind == "tap" else self.r
        on = d <= r
        if self.kind == "ball":
            out[on] = r - np.sqrt(r * r - d[on] ** 2)
        elif self.kind == "bull":
            c = float(self.tool.get("corner_radius") or 0.0)
            over = np.clip(d[on] - (r - c), 0.0, c)
            out[on] = c - np.sqrt(np.maximum(c * c - over**2, 0.0))
        elif self.kind in ("drill", "spot"):
            half = math.radians(float(self.tool.get("tip_angle") or 118.0) / 2.0)
            out[on] = d[on] / math.tan(half)
        elif self.kind == "chamfer":
            tip = float(self.tool.get("tip_diameter") or 0.0) / 2.0
            side = math.radians(float(self.tool.get("taper_angle") or 45.0))
            out[on] = np.maximum(d[on] - tip, 0.0) / math.tan(side)
        else:
            out[on] = 0.0
        return out

    def cubes(self, block, at):
        """(slices, mask) of the cubes the flutes sweep with the tip at `at`."""
        found = block.window(at, self.r, 0.0, self.flutes)
        if found is None:
            return None
        cut, (dx, dy, dz) = found
        d = np.hypot(dx[:, None], dy[None, :])
        low = self.bottom(d)
        return cut, (dz[None, None, :] >= low[:, :, None]) & (dz[None, None, :] <= self.flutes)

    def upper(self, block, at):
        """[(slices, mask)] of what is above the flutes (half a cube slimmer: it may rub along
        a wall the cutter made)."""
        out = []
        for z0, z1, r in self.above:
            if z1 <= z0 + 1e-6:
                continue
            found = block.window(at, r, z0, z1)
            if found is None:
                continue
            cut, (dx, dy, dz) = found
            d = np.hypot(dx[:, None], dy[None, :]) <= r - 0.75 * block.cell
            out.append((cut, d[:, :, None] & (dz[None, None, :] > z0 + 0.5 * block.cell)))
        return out


def read(program):
    """The program as [(line number, text, {letter: value}, [G codes], [M codes])]."""
    rows = []
    for number, raw in enumerate(program.splitlines(), 1):
        text = re.sub(r"\([^)]*\)", " ", raw).split(";")[0].upper()
        words = [(a, float(b)) for a, b in WORD.findall(text)]
        g = [w[1] for w in words if w[0] == "G"]
        m = [int(w[1]) for w in words if w[0] == "M"]
        rest = {a: v for a, v in words if a not in "GMN"}
        if words:
            rows.append((number, raw.strip(), rest, g, m))
    return rows


def _arc(a, b, ij, clockwise, step):
    cx, cy = a[0] + ij[0], a[1] + ij[1]
    r = math.hypot(ij[0], ij[1])
    a0 = math.atan2(a[1] - cy, a[0] - cx)
    a1 = math.atan2(b[1] - cy, b[0] - cx)
    turn = a1 - a0
    if clockwise:
        while turn >= -1e-9:
            turn -= 2 * math.pi
    else:
        while turn <= 1e-9:
            turn += 2 * math.pi
    n = max(2, int(math.ceil(abs(turn) * r / step)))
    out = []
    for k in range(1, n + 1):
        t = a0 + turn * k / n
        out.append(
            (cx + r * math.cos(t), cy + r * math.sin(t), a[2] + (b[2] - a[2]) * k / float(n))
        )
    out[-1] = tuple(b)
    return out


def _line(a, b, step):
    n = max(1, int(math.ceil(math.dist(a, b) / step)))
    return [tuple(a[i] + (b[i] - a[i]) * k / n for i in range(3)) for k in range(1, n + 1)]


class Run:
    """One program played on a Block."""

    def __init__(self, block, tools, under=0.5, safe=1.0):
        self.block, self.under, self.safe = block, under, safe
        self.tools = {int(t["number"]): Cutter(t) for t in tools}
        self.first = tools[0] if tools else None
        self.faults = {}
        self.pos = [None, None, None]
        self.cutter = None
        self.scale = None
        self.spindle, self.speed, self.feed = None, 0.0, 0.0
        self.margin = 1.0
        self.coolant = None  # "mist" (M7) | "flood" (M8)
        self.wanted = {}  # {tool number: the coolant its operations ask for}
        self.next_block = None  # called at (M0 | "G55"): the cubes the tool is over from now on
        self.moves = 0
        self.was, self.sum, self.load = None, [0.0, 0.0, 0], 0
        self.fed = [0.0, 1e9, 0.0, 0.0]  # how far straight down in material, from where
        self.side = 0.0  # G41 / G42: how far left (+) or right (-) of the program the tool runs
        self.last = None  # the direction it went last (the machine rounds outside corners)
        self.offset = {}  # {D number: the radius the machine has for it}

    def fault(self, kind, depth, line, words):
        key = (kind, self.cutter.tool["number"] if self.cutter else None)
        old = self.faults.get(key)
        if old is None or depth > old.depth:
            self.faults[key] = Fault(kind, round(float(depth), 2), line, words, key[1])

    def place(self, at, line, rapid, down=False):
        """The tool at one place: what it is in, then what it cuts away is gone."""
        block, tool = self.block, self.cutter
        found = tool.cubes(block, at)
        if found is not None:
            cut, mask = found
            hit = mask & block.metal[cut]
            count = int(hit.sum())
            if count:
                if rapid:
                    # (how deep: the highest cube hit over the tip)
                    top = np.nonzero(hit.any(axis=(0, 1)))[0]
                    deep = (top[-1] - top[0] + 1) * block.cell
                    if deep > 1.01 * block.cell:
                        self.fault("rapid", deep, line, "at (%.1f, %.1f, %.1f)" % tuple(at))
                elif not down and tool.kind in ("flat", "ball", "bull", "face"):
                    high = np.nonzero(hit.any(axis=(0, 1)))[0]
                    deep = (high[-1] - high[0] + 1) * block.cell
                    self.engaged(deep, count, at, line)
                if not rapid and down and tool.kind == "face":
                    self.fault("plunge", count * block.cell**3, line, "face mill straight down")
                if down and not rapid and tool.kind in ("flat", "ball", "bull"):
                    if (
                        at[2] < self.fed[1]
                        and abs(at[0] - self.fed[2]) + abs(at[1] - self.fed[3]) < 1e-6
                    ):
                        self.fed[0] += self.fed[1] - at[2]
                    else:
                        self.fed[0] = 0.0
                    self.fed[1:] = [at[2], at[0], at[1]]
                    # (flutes shorter than that leave metal round the shaft: "shank" says it)
                    long_ = tool.flutes > 4.0 * tool.r
                    if (
                        long_
                        and self.fed[0] > 4.0 * tool.r + block.cell
                        and count > 0.5 * mask[:, :, 0].sum()
                    ):
                        self.fault("plunge", self.fed[0], line, "an end mill straight down")
                if tool.kind == "tap" and count * block.cell**3 > 6.0:
                    self.fault("tapsolid", count * block.cell**3, line, "tap in solid material")
                bad = hit & block.core[cut]
                if bad.any():
                    ix = np.argwhere(bad)
                    z = block.low[2] + (cut[2].start + ix[:, 2].max() + 1) * block.cell
                    self.fault(
                        "part",
                        max(z - at[2], block.cell),
                        line,
                        "%d cubes at (%.1f, %.1f, %.1f)" % ((len(ix),) + tuple(at)),
                    )
                metal = block.metal[cut]
                metal &= ~mask
                block.metal[cut] = metal
        for cut, mask in tool.upper(block, at):
            hit = mask & block.metal[cut]
            if hit.any():
                deep = np.nonzero(hit.any(axis=(0, 1)))[0]
                deep = (deep[-1] - deep[0] + 1) * block.cell
                if deep > 1.01 * block.cell:
                    self.fault("shank", deep, line, "at (%.1f, %.1f, %.1f)" % tuple(at))

    def engaged(self, deep, cubes, at, line):
        """One pass that takes too much: over each 1.5 mm of the way, how deep and how wide
        the material was that went."""
        way = math.dist(self.was[:2], at[:2]) if self.was is not None else 0.0
        self.was = at
        self.sum = [self.sum[0] + way, max(self.sum[1], deep), self.sum[2] + cubes]
        if self.sum[0] < 1.5:
            return
        length, deep, cubes = self.sum
        self.sum = [0.0, 0.0, 0]
        d = 2 * self.cutter.r
        share = cubes * self.block.cell**3 / max(deep, 1e-6) / length / d
        m = self.margin  # (1: surely too much; less: looked at more strictly)
        limit = 1.5 * d if share > 0.85 * m else 2.2 * d if share > 0.55 * m else 1e9
        if deep > limit * m + 1.01 * self.block.cell:
            self.load += 1
            if self.load >= 2:
                self.fault("deep", deep, line, "%.0f %% of its %.1f mm wide" % (100 * share, d))
        else:
            self.load = 0

    def go(self, points, line, rapid, down=False):
        if not down or rapid:
            self.fed = [0.0, 1e9, 0.0, 0.0]
        else:
            self.was, self.sum = None, [0.0, 0.0, 0]
        for at in points:
            if self.near(at):
                self.place(at, line, rapid, down)
            if at[2] < self.block.box[2] - self.under - 1e-6 and self.over(at):
                self.fault("table", self.block.box[2] - at[2], line, "below the stock")

    def near(self, at):
        b, r = self.block.box, 30.0
        return (
            b[0] - r < at[0] < b[3] + r
            and b[1] - r < at[1] < b[4] + r
            and at[2] < b[5] + 0.01
            or any(at[2] + z0 < b[5] for z0, _z1, _r in self.cutter.above)
        )

    def over(self, at):
        b, r = self.block.box, self.cutter.r
        return b[0] - r < at[0] < b[3] + r and b[1] - r < at[1] < b[4] + r

    def cutting(self, line):
        if self.spindle is None or self.speed <= 0:
            self.fault("spindle", 1, line, "cutting with the spindle off")
        elif self.spindle == 4 and str(self.cutter.tool.get("hand") or "right") != "left":
            self.fault("spindle", 1, line, "the spindle turns backwards")
        want = self.wanted.get(int(self.cutter.tool["number"]))
        if want is not None and self.coolant != want:
            self.fault("dry", 1, line, "%s wanted, %s is on" % (want, self.coolant))
        if self.feed <= 0:
            self.fault("feed", 1, line, "cutting without a feed")

    def play(self, program):
        step = 0.75 * self.block.cell
        mode, plain, cycle, back = None, None, {}, 98
        initial = None
        tool_word = None
        absolute = True
        for line, _text, w, gs, ms in read(program):
            if "T" in w:
                tool_word = int(w["T"])
            if "S" in w:
                self.speed = w["S"]
            if 20.0 in gs or 21.0 in gs:
                self.scale = 25.4 if 20.0 in gs else 1.0
            k = self.scale or 1.0
            for g in gs:
                if g in (54.0, 55.0, 56.0, 57.0, 58.0, 59.0) and self.next_block is not None:
                    self.next_block(self, "G%d" % g)
            for m in ms:
                if m == 0:
                    if self.spindle is not None:
                        self.fault("hand", self.speed, line, "M0 with the spindle turning")
                    if self.coolant is not None:
                        self.fault("hand", 1, line, "M0 with the coolant on")
                    if self.next_block is not None:
                        self.next_block(self, "M0")
                if m in (7, 8, 9):
                    self.coolant = {7: "mist", 8: "flood"}.get(m)
                if m in (3, 4):
                    self.spindle = m
                elif m == 29:  # (rigid tapping: the cycle turns the spindle itself)
                    self.spindle = 3
                elif m in (5, 2, 30):
                    self.spindle = None
                elif m == 6:
                    self.change(tool_word, line)
            if "F" in w:
                self.feed = w["F"] * k
            if 90.0 in gs:
                absolute = True
            if 91.0 in gs:
                absolute = False
            if 40.0 in gs:
                self.side = 0.0
            if 41.0 in gs or 42.0 in gs:
                number = int(w.get("D", self.cutter.tool["number"] if self.cutter else 1))
                r = self.offset.get(number, self.cutter.r if self.cutter else 0.0)
                self.side = r if 41.0 in gs else -r
            if 53.0 in gs or 28.0 in gs or 30.0 in gs or 4.0 in gs or 92.0 in gs:
                if 28.0 in gs or 53.0 in gs:
                    self.pos[2] = None  # (home: somewhere above)
                    self.home = True
                continue
            for g in gs:
                if g in (0.0, 1.0, 2.0, 3.0):
                    mode = plain = int(g)
                elif g in (73.0, 74.0, 81.0, 82.0, 83.0, 84.0, 85.0, 33.1):
                    mode = g
                    cycle = {}
                    initial = self.pos[2]
                elif g == 80.0:
                    mode = plain  # (the G0 or G1 before the cycle is still on)
                elif g in (98.0, 99.0):
                    back = int(g)
            if not any(c in w for c in "XYZ") or mode is None:
                continue
            if self.cutter is None:  # (posts without a tool change: the first tool is in)
                self.change(tool_word if tool_word in self.tools else None, line)
            if self.scale is None:
                self.fault("units", 1, line, "no G20 or G21 before it")
            now = list(self.pos)
            for i, c in enumerate("XYZ"):
                if c in w and not (mode not in (0, 1, 2, 3) and c == "Z" and mode != 33.1):
                    now[i] = w[c] * k if absolute else (now[i] or 0.0) + w[c] * k
            self.moves += 1
            if mode in (0, 1, 2, 3):
                self.move(mode, now, w, k, line, step)
            elif mode == 33.1:
                self.tapping(now[2], w.get("K", 0.0) * k, line, step)
            else:
                cycle.update({c: w[c] for c in "ZRQFP" if c in w})
                self.drilling(mode, now, cycle, k, initial, back, line, step)
        return self

    def solid(self, at, z):
        """How much material a drill going down to z at a place has to go through."""
        block = self.block
        i = [int((at[k] - block.low[k]) / block.cell) for k in range(2)]
        if not all(0 <= i[k] < block.n[k] for k in range(2)):
            return 0.0
        first = max(0, int((z - block.low[2]) / block.cell))
        return float(block.metal[i[0], i[1], first:].sum()) * block.cell

    def change(self, number, line):
        if number is None and len(self.tools) == 1:
            number = next(iter(self.tools))
        if number not in self.tools:
            if self.first is None:
                return
            self.cutter = Cutter(self.first)
            self.fault("tool", 1, line, "T%s is no tool of these operations" % number)
            return
        self.cutter = self.tools[number]
        self.spindle = None if len(self.tools) > 1 else self.spindle

    def move(self, mode, now, w, k, line, step):
        old = list(self.pos)
        self.pos = now
        if None in old and None not in now and now[2] < self.block.box[5] - 1e-6 and mode == 0:
            self.fault(
                "rapid", self.block.box[5] - now[2], line, "comes in under the top of the stock"
            )
        if None in old or None in now:
            if (now[0] != old[0] or now[1] != old[1]) and now[2] is None:
                self.fault("start", 1, line, "sideways before the height is known")
            if old[2] is None and now[2] is not None and None not in now and mode == 0:
                self.go([tuple(now)], line, True)
            return
        if mode == 0:
            side = math.hypot(now[0] - old[0], now[1] - old[1]) > 1e-6
            top = self.block.box[5]
            if side and now[2] < old[2] - 1e-6 and now[2] < top + self.safe - 1e-6:
                self.fault("dogleg", top + self.safe - now[2], line, "sideways and down at once")
            self.go(_line(old, now, step), line, True)
            return
        self.cutting(line)
        if self.side:
            self.beside(mode, old, now, w, k, line, step)
            return
        if mode == 1:
            down = now[2] < old[2] and math.hypot(now[0] - old[0], now[1] - old[1]) < 1e-6
            self.go(_line(old, now, step), line, False, down)
        else:
            ij = (w.get("I", 0.0) * k, w.get("J", 0.0) * k)
            if "R" in w and "I" not in w and "J" not in w:
                raise ValueError("line %d: an arc given by R is not read here" % line)
            self.go(_arc(old, now, ij, mode == 2, step), line, False)

    def beside(self, mode, old, now, w, k, line, step):
        """A move with G41 / G42: the tool's middle runs `side` to the left of the program; an
        outside corner is gone round in an arc."""
        if mode == 1:
            path = [tuple(old)] + _line(old, now, step)
        else:
            ij = (w.get("I", 0.0) * k, w.get("J", 0.0) * k)
            path = [tuple(old)] + _arc(old, now, ij, mode == 2, step)
        points = []
        for a, b in zip(path, path[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = math.hypot(dx, dy)
            if n < 1e-9:
                points.append((b[0], b[1], b[2]) if self.last is None else self._off(b, self.last))
                continue
            way = (dx / n, dy / n)
            if self.last is not None:
                turn = math.atan2(
                    self.last[0] * way[1] - self.last[1] * way[0],
                    self.last[0] * way[0] + self.last[1] * way[1],
                )
                steps = int(abs(turn) / 0.2)
                for i in range(1, steps + 1):
                    t = math.atan2(self.last[1], self.last[0]) + turn * i / (steps + 1.0)
                    points.append(self._off(a, (math.cos(t), math.sin(t))))
            self.last = way
            points.append(self._off(b, way))
        self.go(points, line, False)

    def _off(self, at, way):
        return (at[0] - way[1] * self.side, at[1] + way[0] * self.side, at[2])

    def tapping(self, z, pitch, line, step):
        old = list(self.pos)
        self.cutting(line) if self.feed > 0 else None
        want = float(self.cutter.tool.get("pitch") or 0.0)
        if self.cutter.kind != "tap" or abs(pitch - want) > 0.005:
            self.fault(
                "tapfeed", abs(pitch - want), line, "pitch %s, the tap's is %s" % (pitch, want)
            )
        self.go(_line(old, (old[0], old[1], z), step), line, False)

    def drilling(self, mode, now, cycle, k, initial, back, line, step):
        old = list(self.pos)
        z, r = cycle["Z"] * k, cycle["R"] * k
        high = initial if initial is not None else r
        start = (old[0], old[1], max(old[2] if old[2] is not None else high, r))
        over = (now[0], now[1], start[2])
        if old[0] is None or old[1] is None:
            start = over
        self.go(_line(start, over, step) + _line(over, (now[0], now[1], r), step), line, True)
        self.cutting(line)
        if mode in (74.0, 84.0):
            want = float(self.cutter.tool.get("pitch") or 0.0) * self.speed
            if self.cutter.kind != "tap" or abs(self.feed - want) > 0.02 * max(want, 1.0):
                self.fault(
                    "tapfeed", abs(self.feed - want), line, "F%s, by hand %s" % (self.feed, want)
                )
        elif self.cutter.kind == "tap":
            self.fault("tapfeed", 1, line, "a tap in a drilling cycle")
        if self.cutter.kind == "drill" and mode in (81.0, 82.0, 85.0):
            solid = self.solid(now, z)
            if solid > 5.0 * 2 * self.cutter.r + 0.5:
                self.fault("chips", solid, line, "%.1f mm deep in one go" % solid)
        self.go(_line((now[0], now[1], r), (now[0], now[1], z), step), line, False)
        end = high if back == 98 else r
        self.go(_line((now[0], now[1], z), (now[0], now[1], end), step), line, True)
        self.pos = [now[0], now[1], end]


def check(program, tools, block, under=0.5, offset=None, margin=1.0):
    """The faults of a program on a Block ([] when it is safe), the worst first. `offset`: what
    the machine has in its D registers (wear: 0); without, each tool's radius."""
    run = Run(block, tools, under)
    run.offset = dict(offset or {})
    run.margin = margin
    run.play(program)
    if not run.moves:
        run.fault("tool", 1, 0, "the program has no moves")
    return sorted(run.faults.values(), key=lambda f: -f.depth)
