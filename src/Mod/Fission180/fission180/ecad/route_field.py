# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a new trace has to keep away from, and the shortest way round it: the geometry under route.py.

Traces run level, upright and at 45 degrees. So everything on the board is seen here as eight-sided areas whose sides
run in just these directions, grown by the gap that counts and by half of the trace's width: a trace's middle line that
stays outside of all of them keeps the rules, and a side of such an area is itself a way a trace can go. An Area is a
tuple (x1, x2, y1, y2, s1, s2, d1, d2, item), with s = x + y and d = x - y, whole nanometres.

A Field holds the areas for one layer, net and width, found by place. field.hit(points) says where a way first runs into
one; field.way(start, goal) finds a way round (a search over: straight to the goal, or along the side of what is hit,
to the left or to the right). Something an area says no to only because its corners stick out over a round or tilted
thing is looked at exactly (geom.closer) where the trace starts or ends."""

import heapq
import math

from . import geom
from .geom import Shape

ROOT2 = math.sqrt(2.0)
SPARE = 2  # nm: the areas are that much bigger, so that rounding never makes a gap too small
CELL = 1_000_000
BEND = 60_000  # a corner counts as so much length
EAGER = 1.4  # the search goes for the goal first and does not look at every way that could be a little shorter
SHARP = 2_000_000  # a corner of less than 90 degrees as so much


class Block:
    """Something in the way: the Item (items.py) or a line of the board's edge, and the gap it asks for."""

    __slots__ = ("item", "gap", "why")

    def __init__(self, item, gap, why="clearance"):
        self.item, self.gap, self.why = item, gap, why


def octagons(shape):
    """The eight-sided areas (without the item, the radius left aside) that hold a shape: one for most, several for a
    chain and for what is long and tilted."""
    points = shape.points
    if len(points) == 1:
        return [_around(points)]
    if shape.filled:
        if len(points) == 4 and not shape.holes:
            tilted = _tilted(points)
            if tilted:
                return tilted
        one = _around(points)
        if len(points) <= 4 or _size(one) < 1.35 * abs(geom._twice_area(points)) / 2:
            return [one]
    out = []
    for ax, ay, bx, by in shape.edges:
        dx, dy = abs(bx - ax), abs(by - ay)
        # how far the area of a slanted piece reaches beyond it, in the worst place: cut in pieces that reach 40 um
        over = min(dx, dy, abs(dx - dy)) * 0.3
        parts = max(1, min(40, math.ceil(over / 40_000)))
        last = (ax, ay)
        for n in range(1, parts + 1):
            here = (bx, by) if n == parts else (round(ax + (bx - ax) * n / parts), round(ay + (by - ay) * n / parts))
            out.append(_around((last, here)))
            last = here
    return out


def _tilted(points):
    """A rectangle that lies at an odd angle, as squares."""
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = points
    ux, uy, vx, vy = bx - ax, by - ay, dx - ax, dy - ay
    if min(abs(ux), abs(uy), abs(abs(ux) - abs(uy))) < 1000 or abs(cx - bx - vx) > 2 or abs(cy - by - vy) > 2:
        return None
    long, short = math.hypot(ux, uy), math.hypot(vx, vy)
    if long < short:
        ux, uy, vx, vy, long, short = vx, vy, ux, uy, short, long
    parts = max(1, min(40, round(long / max(short, 1))))
    out = []
    for n in range(parts):
        p = ax + ux * n / parts, ay + uy * n / parts
        q = ax + ux * (n + 1) / parts, ay + uy * (n + 1) / parts
        out.append(_around([(round(x), round(y)) for x, y in (p, q, (q[0] + vx, q[1] + vy), (p[0] + vx, p[1] + vy))]))
    return out


def _around(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    ss, ds = [p[0] + p[1] for p in points], [p[0] - p[1] for p in points]
    return min(xs), max(xs), min(ys), max(ys), min(ss), max(ss), min(ds), max(ds)


def _size(o):
    ring = corners(o + (None,))
    return abs(geom._twice_area(ring)) / 2


def grown(o, by, block=None):
    by = int(math.ceil(by)) + SPARE
    slant = int(math.ceil(by * ROOT2))
    return (o[0] - by, o[1] + by, o[2] - by, o[3] + by, o[4] - slant, o[5] + slant, o[6] - slant, o[7] + slant, block)


def corners(o):
    """Its (up to) eight corners, clockwise on the screen from the upper left; two can be the same."""
    x1, x2, y1, y2, s1, s2, d1, d2 = o[:8]
    return [
        (max(x1, s1 - y1), y1), (min(x2, d2 + y1), y1), (x2, max(y1, x2 - d2)), (x2, min(y2, s2 - x2)),
        (min(x2, s2 - y2), y2), (max(x1, y2 + d1), y2), (x1, min(y2, x1 - d1)), (x1, max(y1, s1 - x1)),
    ]


def within(o, x, y):
    """Inside, not on the edge."""
    return o[0] < x < o[1] and o[2] < y < o[3] and o[4] < x + y < o[5] and o[6] < x - y < o[7]


def cut(o, px, py, qx, qy):
    """(t0, t1): the part of the way p - q that is inside the area; None when it stays outside or only touches."""
    t0, t1 = 0.0, 1.0
    a, b, lo, hi = px, qx, o[0], o[1]
    if a == b:
        if a <= lo or a >= hi:
            return None
    else:
        ta, tb = (lo - a) / (b - a), (hi - a) / (b - a)
        if ta > tb:
            ta, tb = tb, ta
        if ta > t0:
            t0 = ta
        if tb < t1:
            t1 = tb
        if t0 >= t1:
            return None
    a, b, lo, hi = py, qy, o[2], o[3]
    if a == b:
        if a <= lo or a >= hi:
            return None
    else:
        ta, tb = (lo - a) / (b - a), (hi - a) / (b - a)
        if ta > tb:
            ta, tb = tb, ta
        if ta > t0:
            t0 = ta
        if tb < t1:
            t1 = tb
        if t0 >= t1:
            return None
    a, b, lo, hi = px + py, qx + qy, o[4], o[5]
    if a == b:
        if a <= lo or a >= hi:
            return None
    else:
        ta, tb = (lo - a) / (b - a), (hi - a) / (b - a)
        if ta > tb:
            ta, tb = tb, ta
        if ta > t0:
            t0 = ta
        if tb < t1:
            t1 = tb
        if t0 >= t1:
            return None
    a, b, lo, hi = px - py, qx - qy, o[6], o[7]
    if a == b:
        if a <= lo or a >= hi:
            return None
    else:
        ta, tb = (lo - a) / (b - a), (hi - a) / (b - a)
        if ta > tb:
            ta, tb = tb, ta
        if ta > t0:
            t0 = ta
        if tb < t1:
            t1 = tb
        if t0 >= t1:
            return None
    if (t1 - t0) * (abs(qx - px) + abs(qy - py)) <= 2.5:  # (rounding: it runs along the side)
        return None
    return t0, t1


def legs(p, q, diagonal_first=False):
    """The way from p to q in at most two pieces: [p, corner, q], level or upright and 45 degrees."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    ax, ay = abs(dx), abs(dy)
    if not dx or not dy or ax == ay:
        return [p, q] if p != q else [p]
    small = min(ax, ay)
    sx, sy = small if dx > 0 else -small, small if dy > 0 else -small
    corner = (p[0] + sx, p[1] + sy) if diagonal_first else (q[0] - sx, q[1] - sy)
    return [p, corner, q]


def octile(p, q):
    """The length of that way: nothing at 45 degrees is shorter."""
    ax, ay = abs(q[0] - p[0]), abs(q[1] - p[1])
    return ax + ay - (2 - ROOT2) * min(ax, ay)


def length(points):
    return sum(math.dist(p, q) for p, q in zip(points, points[1:]))


def tidy(points):
    """Without points that are twice there or in the middle of a straight piece."""
    out = []
    for p in points:
        if out and out[-1] == p:
            continue
        while len(out) > 1 and _straight(out[-2], out[-1], p):
            out.pop()
        out.append(p)
    return out


def _straight(a, b, c):
    ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]
    if ux * vx + uy * vy <= 0:
        return False
    return abs(ux * vy - uy * vx) <= 1.5 * (abs(ux) + abs(uy) + abs(vx) + abs(vy)) / 2  # (a nanometre aside)


def bends(points, before=None):
    """What the corners count: `before` is the direction the trace comes from."""
    cost, last = 0, before
    for p, q in zip(points, points[1:]):
        way = q[0] - p[0], q[1] - p[1]
        if last is not None:
            dot = last[0] * way[0] + last[1] * way[1]
            cross = last[0] * way[1] - last[1] * way[0]
            if dot < -1e-9 * (abs(cross) + 1) and abs(dot) > 1e-6 * abs(cross):
                cost += SHARP
            elif abs(cross) > 1e-6 * abs(dot):
                cost += BEND
        last = way
    return cost


class Field:
    """`blocks(bounds)` gives the Blocks near a box (made by the router: what counts and how far away); `half`: half of
    the trace's width."""

    def __init__(self, blocks, half, reach):
        self.blocks, self.half, self.reach = blocks, half, reach
        self._cells = {}
        self._made = {}
        self.soft = {}  # id(area) -> area: looked at exactly instead
        self.steps = 0

    # ---- what is where
    def cell(self, c, r):
        key = (c, r)
        found = self._cells.get(key)
        if found is None:
            x, y = c * CELL, r * CELL
            found, made = [], self._made
            for block in self.blocks((x - self.reach, y - self.reach, x + CELL + self.reach, y + CELL + self.reach)):
                item = block.item
                areas = made.get(id(item))
                if areas is None:
                    by = item.shape.radius + block.gap + self.half
                    areas = made[id(item)] = (block, [grown(o, by, block) for o in octagons(item.shape)])
                for o in areas[1]:
                    if o[0] < x + CELL and o[1] > x and o[2] < y + CELL and o[3] > y:
                        found.append(o)
            self._cells[key] = found
        return found

    def at(self, x, y):
        return [o for o in self.cell(x // CELL, y // CELL) if within(o, x, y)]

    def first(self, p, q, but=None):
        """(t, area): where the straight way p - q first runs into something, None when it is free."""
        px, py = p
        qx, qy = q
        far = max(abs(qx - px), abs(qy - py))
        parts = far // CELL + 1
        best, found, seen, soft, cells = 2.0, None, set(), self.soft, self._cells
        left, right = (px, qx) if px < qx else (qx, px)
        high, low = (py, qy) if py < qy else (qy, py)
        ax, ay = px, py
        for n in range(1, parts + 1):
            bx, by = (qx, qy) if n == parts else (px + (qx - px) * n // parts, py + (qy - py) * n // parts)
            lx, hx = (ax, bx) if ax < bx else (bx, ax)
            ly, hy = (ay, by) if ay < by else (by, ay)
            for c in range(lx // CELL, hx // CELL + 1):
                for r in range(ly // CELL, hy // CELL + 1):
                    key = (c, r)
                    if key in seen:
                        continue
                    seen.add(key)
                    there = cells.get(key)
                    if there is None:
                        there = self.cell(c, r)
                    for o in there:
                        if o[0] >= right or o[1] <= left or o[2] >= low or o[3] <= high:
                            continue
                        t = cut(o, px, py, qx, qy)
                        if t is not None and t[0] < best and o is not but and id(o) not in soft:
                            best, found = t[0], o
            if found is not None and best <= n / parts:
                break
            ax, ay = bx, by
        return None if found is None else (best, found)

    def hit(self, points):
        """(which piece, the place, area): where a way first runs into something."""
        for n, (p, q) in enumerate(zip(points, points[1:])):
            found = self.first(p, q)
            if found is not None:
                t = found[0]
                return n, (round(p[0] + t * (q[0] - p[0])), round(p[1] + t * (q[1] - p[1]))), found[1]
        return None

    def free(self, points):
        return all(self.first(p, q) is None for p, q in zip(points, points[1:]))

    def soften(self, *spots):
        """What a start or an end lies in only by the corners of its area is looked at exactly from here on. -> the Blocks
        that truly are too near to one of the spots."""
        self.soft, bad = {}, []
        for x, y in spots:
            for o in self.at(x, y):
                self.soft[id(o)] = o
                block = o[8]
                if geom.closer(Shape(((x, y),), self.half), block.item.shape, block.gap) is not None and block not in bad:
                    bad.append(block)
        return bad

    def exact(self, points):
        """The Blocks a way comes truly too near to (exact shapes)."""
        bad = []
        for p, q in zip(points, points[1:]) if len(points) > 1 else ((points[0], points[0]),):
            piece = Shape((p, q) if p != q else (p,), self.half)
            for c in range((min(p[0], q[0]) - 1) // CELL, (max(p[0], q[0]) + 1) // CELL + 1):
                for r in range((min(p[1], q[1]) - 1) // CELL, (max(p[1], q[1]) + 1) // CELL + 1):
                    for o in self.cell(c, r):
                        block = o[8]
                        if block not in bad and geom.closer(piece, block.item.shape, block.gap) is not None:
                            bad.append(block)
        return bad

    def soft_ok(self, points):
        if not self.soft:
            return True
        for block in {id(o[8]): o[8] for o in self.soft.values()}.values():
            chain = Shape(points, self.half)
            if geom.closer(chain, block.item.shape, block.gap) is not None:
                return False
        return True

    # ---- the way round
    def way(self, start, goal, diagonal_first=False, before=None, most=260):
        """(points, reached): a short way from start to goal, or to the place nearest to it that can be reached."""
        if start == goal:
            return [start], True
        count = 0
        heap, done = [], set()
        near = [math.dist(start, goal), None, start]  # the best place if the goal is out of reach
        blocked_goal = any(id(o) not in self.soft for o in self.at(*goal))
        if blocked_goal:
            most = most // 2

        def push(cost, point, state, parent, via=None):
            nonlocal count
            count += 1
            heapq.heappush(heap, (cost + EAGER * octile(point, goal), count, cost, point, state, parent, via))

        def leave(node, cost, point):
            """Straight for the goal from here, until something is in the way."""
            for turned in (diagonal_first, not diagonal_first) if node is None else (False, True):
                points = legs(point, goal, turned)
                extra = 1000 if node is None and turned != diagonal_first else 0
                found = self.hit(points)
                if found is None:
                    push(cost + octile(point, goal) + extra + BEND * (len(points) - 1), goal, "goal", node, points[1:-1])
                else:
                    piece, spot, area = found
                    passed = points[1:piece + 1]
                    gone = length(points[:piece + 1] + [spot])
                    look(node, points[: piece + 1] + [spot], passed)
                    for side in (1, -1):
                        push(cost + gone + extra + BEND, spot, (area, side), node, passed)
                if len(points) == 2:
                    break

        def look(node, points, passed):
            """Is this straight piece the nearest that can be got to the goal?"""
            p, q = points[-2], points[-1]
            _far, x, y = geom._place_on(goal[0], goal[1], p + q)
            spot = (round(x), round(y)) if (x, y) != q else q
            far = math.dist(spot, goal)
            if far < near[0]:
                near[:] = [far, (node, passed), spot]

        leave(None, 0, start)
        while heap and most > 0:
            node = heapq.heappop(heap)
            _f, _n, cost, point, state, parent, via = node
            if state == "goal":
                return self._back(start, node), True
            area, side = state
            key = (id(area), side, point)
            if key in done:
                continue
            done.add(key)
            most -= 1
            self.steps += 1
            ring = corners(area)
            onward = self._next(ring, point, side)
            if onward is None:
                continue
            found = self.first(point, onward, but=area)
            if found is None:
                look(node, [point, onward], ())
                on = cost + math.dist(point, onward) + BEND
                push(on, onward, (area, side), node)
                spot = ("free", onward)
                if spot not in done:
                    done.add(spot)
                    leave((None, None, on, onward, None, node, None), on, onward)
            else:
                t, other = found
                spot = (round(point[0] + t * (onward[0] - point[0])), round(point[1] + t * (onward[1] - point[1])))
                look(node, [point, spot], ())
                push(cost + math.dist(point, spot), spot, (other, side), node)
        if near[1] is None:
            return [start], False
        node, passed = near[1]
        return self._back(start, node) + list(passed) + [near[2]], False

    @staticmethod
    def _next(ring, point, side):
        """The next corner of the ring from a point on it, clockwise (1) or the other way round."""
        x, y = point
        count, best = len(ring), None
        for n in range(count):
            a, b = ring[n], ring[(n + 1) % count]
            if a == b:
                continue
            far, _x, _y = geom._place_on(x, y, a + b)
            to = b if side > 0 else a
            if far <= 9 and (abs(to[0] - x) > 2 or abs(to[1] - y) > 2):
                if best is None or far < best[0]:
                    best = far, to
        return best[1] if best else None

    @staticmethod
    def _back(start, node):
        points = []
        while node is not None:
            points.append(node[3])
            if node[6]:
                points += list(node[6])[::-1]
            node = node[5]
        points.append(start)
        return points[::-1]

    def pull(self, points, before=None, diagonal_first=False, tries=90):
        """The way drawn tight: pieces of it replaced by straighter ones where these are free (looked up `tries` times)."""
        points = tidy(points)
        cost = length(points) + bends(points, before)
        for reach in (3, 7, 7, 30):
            i = 0
            while i < len(points) - 2:
                j = min(len(points) - 1, i + reach)
                while j > i + 1:
                    for turned in (diagonal_first, not diagonal_first):
                        middle = legs(points[i], points[j], turned)
                        if middle == points[i : j + 1]:
                            continue
                        made = tidy(points[:i] + middle + points[j + 1 :])
                        now = length(made) + bends(made, before)
                        if now >= cost - 10:
                            continue
                        if tries <= 0:
                            return points
                        tries -= 1
                        if self.free(middle) and self.soft_ok(made):
                            points, cost, j = made, now, min(j, len(made))
                            break
                    j -= 1
                i += 1
        return points
