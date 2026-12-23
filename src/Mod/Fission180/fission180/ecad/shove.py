# SPDX-License-Identifier: LGPL-2.1-or-later
"""Push and shove: what is in the way of a trace being drawn moves aside (route.Router, mode "push").

    pusher = Shover(world, pieces)                # the board as the router sees it, and what of the new trace is fixed
    moves = pusher.push(tracks_and_vias)          # {uid: Track or Via as it would be, None: gone}; None: it does not go
    pusher.failed                                 # then: the uids of what could not be moved (the router goes round it)

How: the new trace is there and does not give way. Every trace that is too near to it is taken from where it is still free
in front of the place to where it is free again behind it, and finds the shortest way between the two (route_field); the
rest of it stays as it was. A via moves to the nearest place with room, and its traces follow. What has moved stays where
it is now and pushes the next one in its turn. Pads, holes, the board's edge, keep-outs, arcs and all that is locked never
move. At the end every piece that changed is measured exactly: all of it keeps the rules, or nothing moves."""

import copy
import math
import time
from collections import deque

from . import board_ops, geom, items, model, place
from .geom import Shape
from .route_field import SHARP, Field, length, tidy

HEAD = "\0new"  # the uids of the new trace's own pieces while we look
MOST = 40  # traces and vias moved for one step of the pointer
DETOUR = 20_000_000  # a trace does not become longer than by this
BACK = (300_000, 700_000, 1_500_000, 3_000_000, 7_000_000, 10**12)  # how far in front of the place a trace may leave its old way
WORTH = 250_000  # a longer changed stretch has to save so much


class View:
    """The board's Items with some traces and vias elsewhere, new or gone: `moves` {uid: Track, Via or None}."""

    def __init__(self, base, moves=()):
        if isinstance(base, View):
            self.base, self.moves, self._made = base.base, dict(base.moves), dict(base._made)
        else:
            self.base, self.moves, self._made = base, {}, {}
        if moves:
            self.change(moves)

    def __getattr__(self, name):
        return getattr(self.base, name)

    def change(self, moves):
        for uid, thing in moves.items():
            self.moves[uid] = thing
            if thing is None:
                self._made[uid] = ()
            elif isinstance(thing, model.Via):
                self._made[uid] = [items.Item(uid, i.net, i.kind, i.shape, i.owner, i.thing, i.layer)
                                   for i in items.of_via(thing, self.base.copper)]
            else:
                self._made[uid] = [items.Item(uid, i.net, i.kind, i.shape, i.owner, i.thing, i.layer) for i in items.of_track(thing)]

    def of(self, uid):
        return list(self._made[uid]) if uid in self.moves else self.base.of(uid)

    def near(self, layer, bounds, margin=0):
        out = [one for one in self.base.near(layer, bounds, margin) if one.uid not in self.moves]
        x1, y1, x2, y2 = bounds[0] - margin, bounds[1] - margin, bounds[2] + margin, bounds[3] + margin
        for made in self._made.values():
            for one in made:
                if one.layer == layer:
                    a, b, c, d = one.shape.bounds
                    if a <= x2 and c >= x1 and b <= y2 and d >= y1:
                        out.append(one)
        return out

    def at(self, layer, x, y, reach=0):
        spot = Shape(((x, y),), reach)
        return [one for one in self.near(layer, spot.bounds) if geom.touches(one.shape, spot)]


def can_move(item, held=()):
    """Whether a thing may be pushed at all."""
    thing = item.thing
    if not isinstance(thing, (model.Track, model.Via)) or thing.locked or item.uid in held:
        return False
    return isinstance(thing, model.Via) or not thing.mid


class _Line:
    """A trace from joint to joint: `tracks` in their order, `points` along them, `fixed`: how far along something of its
    net hangs on it (its two ends always)."""

    def __init__(self, tracks, points):
        self.tracks, self.points = tracks, points
        self.along = [0.0]
        for p, q in zip(points, points[1:]):
            self.along.append(self.along[-1] + math.dist(p, q))
        self.fixed = {0.0, self.total}

    @property
    def total(self):
        return self.along[-1]

    def place(self, s):
        """(the point so far along, how many of `points` come before it)."""
        s = max(0.0, min(self.total, s))
        for n, (p, q) in enumerate(zip(self.points, self.points[1:])):
            far = self.along[n + 1] - self.along[n]
            if s <= self.along[n + 1] or n == len(self.points) - 2:
                dx, dy = q[0] - p[0], q[1] - p[1]
                t = min(1.0, (s - self.along[n]) / far) if far else 0.0
                if t >= 1.0:
                    return q, n + 1
                if abs(dx) == abs(dy):  # (a 45 degree piece stays one)
                    k = round(t * abs(dx))
                    return (p[0] + int(math.copysign(k, dx)), p[1] + int(math.copysign(k, dy))), n + 1
                return (round(p[0] + t * dx), round(p[1] + t * dy)), n + 1
        return self.points[0], 1

    def how_far(self, n, spot):
        """Along to a spot on the n-th piece."""
        return self.along[n] + math.dist(self.points[n], spot)

    def nearest(self, x, y):
        """(how far away the line's middle is, how far along that is)."""
        best = None
        for n, (p, q) in enumerate(zip(self.points, self.points[1:])):
            _far, px, py = geom._place_on(x, y, p + q)
            far = math.hypot(px - x, py - y)
            if best is None or far < best[0]:
                best = far, self.along[n] + math.hypot(px - p[0], py - p[1])
        return best


class Shover:
    def __init__(self, world, pieces=(), quick=False, seconds=0.5, known=None):
        self.world = copy.copy(world)
        self.view = self.world.items = View(world.items)
        self.quick, self.until = quick, time.monotonic() + seconds
        self.moves = {}  # what has changed, as push() gives it
        self.settled = set()  # uids that do not move any more
        self.failed = set()
        self.root = {}  # uid of a pusher -> uids of the first thing that was moved for it
        self.queue = deque()
        self.count = 0
        self.known = known if known is not None else {}  # (layer, net) -> the board's tracks there, kept by the router
        for one in pieces:
            self._new(one)

    def _new(self, thing):
        thing = copy.copy(thing)
        thing.uid = "%s%d" % (HEAD, sum(1 for uid in self.view.moves if uid.startswith(HEAD)))
        self.view.change({thing.uid: thing})
        self.settled.add(thing.uid)
        return thing

    # ------------------------------------------------------------------------------------------------ what hangs together
    def tracks(self, layer, net):
        """The traces of a net on a layer as they are now."""
        there = self.known.get((layer, net))
        if there is None:
            there = self.known[layer, net] = [t for t in self.world.board.tracks if t.layer == layer and t.net == net]
        moved = self.view.moves
        return [t for t in there if t.uid not in moved] + [
            t for t in moved.values() if isinstance(t, model.Track) and t.layer == layer and t.net == net]

    def line(self, track, joint=None):
        """The trace this one is a piece of, up to the next pad, via, fork, change of width, or what may not move
        (`joint`: a place where a via was)."""
        ends = {}
        for one in self.tracks(track.layer, track.net):
            for p in {(one.x1, one.y1), (one.x2, one.y2)}:
                ends.setdefault(p, []).append(one)
        chain, points, seen = [track], [(track.x1, track.y1), (track.x2, track.y2)], {track.uid}

        def onward(p, last):
            there = [one for one in ends.get(p, ()) if one is not last]
            if len(there) != 1 or p == joint:
                return None
            one = there[0]
            if one.uid in seen or one.width != track.width or one.mid or one.locked or one.uid in self.settled:
                return None
            for item in self.view.at(track.layer, *p):
                if item.kind in ("pad", "via", "track", "arc") and item.net == track.net and item.uid not in (last.uid, one.uid):
                    return None
            seen.add(one.uid)
            return one

        while True:
            one = onward(points[-1], chain[-1])
            if one is None:
                break
            chain.append(one)
            points.append((one.x2, one.y2) if (one.x1, one.y1) == points[-1] else (one.x1, one.y1))
        while True:
            one = onward(points[0], chain[0])
            if one is None:
                break
            chain.insert(0, one)
            points.insert(0, (one.x2, one.y2) if (one.x1, one.y1) == points[0] else (one.x1, one.y1))
        line = _Line(chain, points)
        self._hangs(line, track, seen)
        return line

    def _hangs(self, line, track, own):
        """Where other copper of its net joins the line on its way."""
        half = track.width / 2
        for p, q in zip(line.points, line.points[1:]):
            shape = Shape((p, q) if p != q else (p,), track.width // 2)
            for item in self.view.near(track.layer, shape.bounds):
                if item.uid in own or item.net != track.net or item.kind not in ("pad", "via", "track", "arc"):
                    continue
                if not geom.touches(item.shape, shape):
                    continue
                thing = item.thing
                if isinstance(thing, model.Track):
                    spots = [(thing.x1, thing.y1), (thing.x2, thing.y2)]
                    spots = [s for s in spots if line.nearest(*s)[0] <= half + thing.width / 2]
                    if not spots:  # it crosses
                        spots = [_crossing(p, q, (thing.x1, thing.y1), (thing.x2, thing.y2))]
                else:
                    x1, y1, x2, y2 = item.shape.bounds
                    spots = [(thing.x, thing.y) if isinstance(thing, model.Via) else ((x1 + x2) / 2, (y1 + y2) / 2)]
                line.fixed |= {line.nearest(*s)[1] for s in spots}

    # --------------------------------------------------------------------------------------------------------- the pushing
    def push(self, things):
        """What has to move so that these pieces of the new trace keep their distance. None: it does not go."""
        for one in things:
            self.queue.append(self._new(one))
        while self.queue:
            pusher = self.queue.popleft()
            while True:
                near = [b.item for b in self.against(pusher) if self.moves_aside(b.item)]
                if not near:
                    break
                self.count += 1
                item = next((one for one in near if isinstance(one.thing, model.Via)), near[0])
                root = self.root.get(pusher.uid)
                if self.count > MOST or time.monotonic() > self.until:
                    return self._no(root or {item.uid})
                if isinstance(item.thing, model.Via):
                    done = self.move_via(item.thing, pusher, root)
                else:
                    done = self.move_line(item.thing, root)
                if not done:
                    return self._no(root or self._whole(item))
        return self.moves if self.keeps_the_rules() else self._no({uid for uids in self.root.values() for uid in uids})

    def _no(self, uids):
        self.failed = set(uids)
        return None

    def _whole(self, item):
        return {t.uid for t in self.line(item.thing).tracks} if isinstance(item.thing, model.Track) else {item.uid}

    def moves_aside(self, item):
        return can_move(item, self.settled)

    def against(self, thing):
        """The Blocks that a trace or via, as it is now, is too near to."""
        world = self.world
        if isinstance(thing, model.Via):
            return [b for b in world.via_blocks(thing.x, thing.y, thing.size, thing.drill, thing.net,
                                                place.via_layers(thing, world.copper), (thing.uid,)) if b.item.uid != thing.uid]
        shape = Shape(tuple(dict.fromkeys(((thing.x1, thing.y1), (thing.x2, thing.y2)))), (thing.width + 1) // 2)
        return world.near_shape(shape, thing.layer, thing.net, (thing.uid,))

    def keeps_the_rules(self):
        return not any(thing is not None and self.against(thing) for thing in self.moves.values())

    def _field(self, track, own):
        """What the line has to go round: everything but itself and what will give way to it."""
        world, half = self.world, (track.width + 1) // 2
        return Field(lambda bounds: [b for b in world.blocks(track.layer, track.net, bounds, own)
                                     if b.item.uid not in own and not self.moves_aside(b.item)], half, half + 2)

    def move_line(self, track, root=None, was=None, to=None):
        """The trace this one is a piece of finds a way round what has settled. `was`, `to`: its end there is elsewhere now."""
        line = self.line(track, was)
        if to is not None and line.points[0] != was:
            line = _turned(line)
        if to is not None and line.points[0] != was:
            return False
        own = {t.uid for t in line.tracks}
        f = self._field(track, own)
        points = line.points
        f.soften(points[0] if to is None else to, points[-1])
        first, last = f.hit(points), f.hit(points[::-1])
        if first is not None and last is not None:
            begin = line.how_far(first[0], first[1])
            end = line.how_far(len(points) - 2 - last[0], last[1])
        elif to is None:
            begin, end = 0.0, line.total  # (it is right beside one of its ends)
        else:
            begin = end = 0.0
        if to is not None:
            begin = 0.0
        begin, end = min(begin, end), max(begin, end)
        if any(begin < s < end for s in line.fixed if 0 < s < line.total):
            return False
        low = max((s for s in line.fixed if s <= begin + 1), default=0.0)
        high = min((s for s in line.fixed if s >= end - 1 and (s > 0 or to is None)), default=line.total)
        best = None
        tried = set()
        for back in BACK:
            a, b = max(low, begin - back), min(high, end + back)
            if (a, b) in tried:
                continue
            tried.add((a, b))
            (p, before), (q, after) = line.place(a), line.place(b)
            start = points[:before] if to is None else []
            p = p if to is None else to
            if p == q:
                continue
            f.soften(p, q)
            if f.exact([p]) or f.exact([q]):
                continue
            came = next(((p[0] - x, p[1] - y) for x, y in reversed(start) if (x, y) != p), None)
            way, reached = f.way(p, q, False, came, 60 if self.quick else 160)
            if not reached:
                continue
            way = f.pull(way, came, False, 15 if self.quick else 50)
            if f.exact(way):
                continue
            made = tidy(start + way + points[after:])
            sharp = sum(SHARP for u, v, w in zip(made, made[1:], made[2:])
                        if (v[0] - u[0]) * (w[0] - v[0]) + (v[1] - u[1]) * (w[1] - v[1]) < 0 or _square(u, v, w))
            cost = length(made) + sharp
            if best is None or cost < best[0] - WORTH:
                best = cost, made
        if best is None or length(best[1]) > line.total + DETOUR:
            return False
        self._lay(line, best[1], root)
        return True

    def _lay(self, line, points, root):
        """The line's traces along these points: a piece that stays as it was stays the same thing."""
        first = line.tracks[0]
        there = {frozenset(((t.x1, t.y1), (t.x2, t.y2))): t for t in line.tracks}
        parts = [(p, q) for p, q in zip(points, points[1:]) if p != q]
        kept = {id(there[frozenset(part)]) for part in parts if frozenset(part) in there}
        free = [t for t in line.tracks if id(t) not in kept]
        root = root or {t.uid for t in line.tracks}
        moves = {}
        for p, q in parts:
            if frozenset((p, q)) in there:
                continue
            one = copy.copy(free.pop(0)) if free else None
            if one is None:
                one = copy.copy(first)
                one.uid = model.new_uid()
            (one.x1, one.y1), (one.x2, one.y2) = p, q
            moves[one.uid] = one
        for one in free:
            moves[one.uid] = None
        self.settled |= {t.uid for t in line.tracks}
        self._change(moves, root)

    def _change(self, moves, root):
        self.moves.update(moves)
        self.view.change(moves)
        self.settled |= set(moves)
        for uid, one in moves.items():
            self.root[uid] = root
            if one is not None:
                self.queue.append(one)

    # ---- vias
    def move_via(self, via, pusher, root=None):
        layers = place.via_layers(via, self.world.copper)
        x, y = via.x, via.y
        hanging, planes, cuts, seen = [], [], {}, set()
        ring = geom.disc(x, y, via.size)
        for layer in layers:
            for item in self.view.near(layer, ring.bounds):
                if item.uid == via.uid or item.net != via.net or not geom.touches(item.shape, ring):
                    continue
                thing = item.thing
                if item.kind == "zone":
                    if geom.touches(item.shape, geom.disc(x, y, 0)):
                        planes.append(thing)
                    continue
                if item.kind != "track" or thing.locked or not via.net or thing.uid in self.settled:
                    return False  # (a pad has it, or an arc, or it was moved already)
                if thing.uid in seen:
                    continue
                seen.add(thing.uid)
                ends = [p for p in ((thing.x1, thing.y1), (thing.x2, thing.y2)) if math.dist(p, (x, y)) <= via.size / 2]
                if len(ends) == 2:
                    return False  # (a stub inside the ring)
                if ends:
                    hanging.append((thing, ends[0]))
                    continue
                _far, px, py = geom._place_on(x, y, (thing.x1, thing.y1, thing.x2, thing.y2))
                if math.hypot(px - x, py - y) > 2:
                    return False  # (it only runs past)
                one, two = copy.copy(thing), copy.copy(thing)  # it runs through: two traces that end here
                one.x2, one.y2, two.x1, two.y1, two.uid = x, y, x, y, model.new_uid()
                cuts[one.uid], cuts[two.uid] = one, two
                hanging += [(one, (x, y)), (two, (x, y))]
        root = root or {via.uid}
        held = View(self.view), dict(self.moves), set(self.settled), deque(self.queue), dict(self.root)

        def restore():
            self.view = self.world.items = View(held[0])
            self.moves, self.settled, self.queue, self.root = dict(held[1]), set(held[2]), deque(held[3]), dict(held[4])

        for tries, to in enumerate(self._places(via, layers, pusher, planes), 1):
            one = copy.copy(via)
            one.x, one.y = to
            self.moves.update(cuts)
            self.view.change(cuts)
            self._change({via.uid: one}, root)
            if all(self.move_line(track, root, was, to) for track, was in hanging):
                return True
            restore()
            self.view.change({via.uid: None})  # (as _places looks at it)
            if tries >= (2 if self.quick else 5) or time.monotonic() > self.until:
                break
        restore()
        return False

    def _places(self, via, layers, pusher, planes):
        """Where the via could go, the nearest first."""
        world, x, y = self.world, via.x, via.y
        self.view.change({via.uid: None})

        def good(px, py):
            if any(self._over(zone, x, y) and not self._over(zone, px, py) for zone in planes):
                return False
            return not any(not self.moves_aside(b.item) for b in world.via_blocks(
                px, py, via.size, via.drill, via.net, layers, (via.uid,)))

        if isinstance(pusher, model.Track):
            _far, nx, ny = geom._place_on(x, y, (pusher.x1, pusher.y1, pusher.x2, pusher.y2))
            wide = pusher.width / 2
        else:
            nx, ny, wide = pusher.x, pusher.y, pusher.size / 2
        far = math.hypot(x - nx, y - ny)
        if far > 1:
            need = wide + via.size / 2 + world.rules.clearance(pusher.net, via.net) + 2_000
            for more in (0, 50_000, 150_000):
                spot = round(nx + (x - nx) / far * (need + more)), round(ny + (y - ny) / far * (need + more))
                if good(*spot):
                    yield spot
                    break
        step = 200_000 if self.quick else 100_000
        for ring in range(1, 2_000_000 // step + 1):
            count = min(16, 8 * ring)
            for n in range(count):
                a = math.tau * n / count
                spot = round(x + ring * step * math.cos(a)), round(y + ring * step * math.sin(a))
                if good(*spot):
                    yield spot
            if time.monotonic() > self.until:
                return

    @staticmethod
    def _over(zone, x, y):
        return any(polygon and board_ops.inside(polygon[0], x, y) for polygon in zone.outline)


def _turned(line):
    out = _Line(line.tracks[::-1], line.points[::-1])
    out.fixed = {out.total - s for s in line.fixed} | {0.0, out.total}
    return out


def _square(a, b, c):
    """A corner of 90 degrees."""
    return abs((b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1])) < 1e-6 * math.dist(a, b) * math.dist(b, c)


def _crossing(a, b, c, d):
    """Where two straight pieces cross (the middle of the first when they run along each other)."""
    ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    down = ux * vy - uy * vx
    if not down:
        return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    t = max(0.0, min(1.0, ((c[0] - a[0]) * vy - (c[1] - a[1]) * vx) / down))
    return a[0] + t * ux, a[1] + t * uy
