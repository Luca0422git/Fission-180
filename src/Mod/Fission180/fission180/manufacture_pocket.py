# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE > 2D > 2D Pocket: how the tool goes down and from one round to the next.

FreeCAD's engine works out the rounds, and lifts the tool after each of them; its ramp goes down
along the whole round, every time (a tray of 50 x 40 mm: 12 times down, and each round cut twice,
once sloped and once level). Fusion's tool goes down once a depth, on a small helix that fits the
pocket, and moves sideways from a round to the next one out while it stays down.

link() rebuilds the ways between the rounds of a finished toolpath (FreeCAD's G-code, the tool's
centre). Every way sideways and every helix is checked against the pocket's outline and its
islands; one that does not fit is not used. The rounds themselves are left as they are."""

import math

from .manufacture_leads import (
    CLOSE,
    EPS,
    RAPID_GAP,
    Move,
    _is_plunge,
    _len,
    _nearest,
    _start_at,
    _sub,
    passes,
    ramp_moves,
    read,
    write,
)
from .manufacture_vcarve import distances

SLACK = 0.012  # mm: the outline is given as straight pieces (0.005 mm) and the paths in microns
PLACES = 24  # where along a round a helix is tried


class Floor:
    """One flat area the pocket clears: its outline and islands as straight pieces, and how far
    the tool's centre keeps from them."""

    def __init__(self, loops, off):
        import numpy

        starts, ends = [], []
        for loop in loops:
            points = [tuple(p[:2]) for p in loop]
            if points[0] != points[-1]:
                points.append(points[0])
            starts += points[:-1]
            ends += points[1:]
        self.starts, self.ends = numpy.array(starts, dtype=float), numpy.array(ends, dtype=float)
        self.off = float(off)
        self.cleared = None  # how deep every round of it has been cut so far

    def inside(self, point):
        x, y = point[0], point[1]
        a, b = self.starts, self.ends
        across = (a[:, 1] > y) != (b[:, 1] > y)
        a, b = a[across], b[across]
        at = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
        return int((at > x).sum()) % 2 == 1

    def fits(self, points):
        """May the tool's centre be at all of these points? (They hang together: one of them
        inside the outline and none near it means all are.)"""
        if not self.inside(points[0]) or not self.inside(points[-1]):
            return False
        return float(distances(points, self.starts, self.ends).min()) >= self.off - SLACK


class Round:
    """One closed (or open) run of cutting moves at one height."""

    def __init__(self, moves, z, plunge_feed, floor):
        self.moves, self.z, self.plunge_feed, self.floor = moves, z, plunge_feed, floor
        self.closed = _len(_sub(moves[0].start, moves[-1].end)) < CLOSE

    def length(self):
        return sum(m.length() for m in self.moves)

    def nearest(self, point):
        """(distance, move, fraction) of the place on the round nearest `point` (an open one:
        its start)."""
        if not self.closed:
            return _len(_sub(self.moves[0].start, point)), 0, 0.0
        found = [_nearest(m, point) + (i,) for i, m in enumerate(self.moves)]
        d, f, i = min(found)
        return d, i, f

    def started(self, index, f):
        return _start_at(self.moves, index, f) if self.closed else list(self.moves)

    def places(self):
        """[(move, fraction)] spread along the round, the middle of its longest move first."""
        if not self.closed:
            return [(0, 0.0)]
        longest = max(range(len(self.moves)), key=lambda i: self.moves[i].length())
        out = [(longest, 0.5)]
        whole = self.length()
        for k in range(PLACES):
            want = whole * k / PLACES
            for i, m in enumerate(self.moves):
                length = m.length()
                if want <= length and length > EPS:
                    out.append((i, want / length))
                    break
                want -= length
        return out


def along(moves, z_from, z_to, angle, reach, feed):
    """Down from z_from to z_to at `angle` degrees along the round itself, there and back over
    `reach` mm of it; ends where the round starts, at z_to."""
    drop = float(z_from) - float(z_to)
    slope = math.tan(math.radians(max(0.5, min(89.0, float(angle)))))
    # (no longer than one time there and back takes at the angle)
    way, left = [], min(float(reach), max(drop / (2.0 * slope), 0.05))
    for m in moves:
        length = m.length()
        if length <= EPS:
            continue
        part = m if length <= left else m.split(left / length)[0]
        way.append(part)
        left -= length
        if left <= EPS:
            break
    size = sum(m.length() for m in way)
    if drop <= EPS or size <= EPS:
        return []
    turns = min(400, max(1, int(math.ceil(drop / (2.0 * size * slope)))))
    back = [
        Move({"G2": "G3", "G3": "G2"}.get(m.cmd, m.cmd), m.end, m.start, m.centre)
        for m in reversed(way)
    ]
    out, z = [], float(z_from)
    for _turn in range(turns):
        for m in way + back:
            z1 = z - drop * m.length() / (2.0 * size * turns)
            out.append(Move(m.cmd, m.start[:2] + (z,), m.end[:2] + (z1,), m.centre, feed))
            z = z1
    out[-1].end = out[-1].end[:2] + (float(z_to),)
    return out


def _entry(run, spec):
    """How the tool goes down to this round: (the round from where it goes down, ramp(z_from,
    z_to) -> moves or None for straight down)."""
    ramp = spec.get("ramp") or {}
    kind, angle, feed = ramp.get("kind") or "plunge", ramp.get("angle") or 2.0, ramp.get("feed")
    places = run.places()
    for index, f in places:  # (where a bigger tool was before, there is nothing to ramp into)
        spot = run.moves[index].point_at(f)[:2]
        if any(area.fits([spot]) for area in spec["free"]):
            return run.started(index, f), None
    if kind == "plunge":
        return run.started(*places[0]), None
    if kind == "helix":
        size = float(ramp.get("size") or 0.0)
        for part in (1.0, 0.75, 0.5, 0.35):
            radius = size * part
            if radius <= 0.02:
                break
            for index, f in places:
                move = run.moves[index]
                x, y = move.point_at(f)[:2]
                tangent = move.tangent() if not move.is_arc() else move.split(f or 0.5)[1].tangent()
                for u in ((-tangent[1], tangent[0]), (tangent[1], -tangent[0])):
                    ring = [
                        (
                            x + radius * (u[0] + math.cos(math.pi * k / 12.0)),
                            y + radius * (u[1] + math.sin(math.pi * k / 12.0)),
                        )
                        for k in range(24)
                    ]
                    if run.floor.fits(ring):

                        def made(z_from, z_to, x=x, y=y, u=u, radius=radius):
                            return ramp_moves(
                                (x, y), u, z_from, z_to, "helix", angle, radius, feed, spec["turn"]
                            )

                        return run.started(index, f), made
    # (zig-zag, or no room for a helix: along the round, which has its room already)
    moves = run.started(*places[0])
    whole = run.length()
    reach = whole if kind == "profile" else 2.0 * float(spec["diameter"])
    reach = min(reach, whole / 2.0) if run.closed else min(reach, whole)
    return moves, lambda z_from, z_to: along(moves, z_from, z_to, angle, reach, feed)


def _next(todo, here, reach):
    """The place in `todo` of the round to go on with while the tool stays down, or None."""
    best = None
    for k, run in enumerate(todo):
        d, _i, _f = run.nearest(here)
        if d <= reach and (best is None or d < best[0]):
            best = (d, k)
    return best[1] if best else None


def _beside(todo, done, here, reach):
    """A round of `todo` that lies beside one already cut at this depth, and how to get to it
    without going down in material: (its place in `todo`, the point on the cut round to go down
    at, the move and the fraction where the tool comes onto the new round), or None."""
    import numpy

    starts, ends = [], []
    for run in done:
        for m in run.moves:
            points = m.points(0.25)
            starts += points[:-1]
            ends += points[1:]
    starts, ends = numpy.array(starts), numpy.array(ends)
    best = None
    for k, run in enumerate(todo):
        spots = []
        for i, m in enumerate(run.moves):
            count = max(2, int(m.length() / 0.5) + 1) if run.closed else 1
            spots += [(m.point_at(j / count)[:2], i, j / count) for j in range(count)]
            if not run.closed:
                break
        away = distances([p for p, _i, _f in spots], starts, ends)
        for (point, i, f), d in zip(spots, away):
            if d <= reach:
                travel = _len(_sub(point, here))
                if best is None or travel < best[0]:
                    best = (travel, k, point, i, f)
    if best is None:
        return None
    _travel, k, point, i, f = best
    _d, spot = min(
        (
            (d, m.point_at(g)[:2])
            for run in done
            for m in run.moves
            for d, g in [_nearest(m, point)]
        ),
        key=lambda row: row[0],
    )
    return k, spot, i, f


def _straight(a, b):
    """Points along the way from a to b, at most 0.2 mm apart."""
    steps = max(2, int(_len(_sub(b, a)) / 0.2) + 1)
    return [
        (a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps)
        for k in range(steps + 1)
    ]


def _plain(gcode, spec):
    """A toolpath link() does not understand: never straight down into material all the same."""
    ramp = spec.get("ramp") or {}
    if (ramp.get("kind") or "plunge") == "plunge":
        return gcode
    return ramped(gcode, dict(ramp, diameter=spec["diameter"], top=spec["top"]))


def link(gcode, spec):
    """A pocket's toolpath with Fission 180's own ways down and across. `spec`: {"floors": [[loop,
    ...], ...] (each loop its points: the outline, then the islands), "off": how far the tool's
    centre keeps from them, "step": the Stepover, "keep": Keep Tool Down, "lift": the Feed Height,
    "top": the Top Height, "ramp": {"kind", "angle", "size" (a helix's radius), "feed"},
    "turn": the way round a helix ("G3": climb), "diameter": the tool's, "cleared": areas, as
    "floors", that a tool before this one cleared (Rest Machining)}. Lengths in mm, feeds in mm/s.
    A toolpath it does not understand keeps its rounds as they were, each with a ramp."""
    floors = [Floor(loops, spec["off"]) for loops in spec.get("floors") or [] if loops]
    radius = float(spec["diameter"]) / 2.0
    spec = dict(spec, free=[Floor(loops, radius) for loops in spec.get("cleared") or [] if loops])
    items = read(gcode)
    found = passes(items)
    if not floors or not found:
        return _plain(gcode, spec)
    runs = []
    for first, end in found:
        moves = items[first : end + 1]
        plunge = items[first - 1]
        z = plunge.end[2]
        if any(
            not isinstance(m, Move) or abs(m.start[2] - z) > 1e-4 or abs(m.end[2] - z) > 1e-4
            for m in moves
        ):
            return _plain(gcode, spec)
        moves = [m for m in moves if m.length() > EPS]
        if not moves:
            return _plain(gcode, spec)
        middle = moves[0].point_at(0.5)
        floor = next((f for f in floors if f.inside(middle)), None)
        if floor is None:
            return _plain(gcode, spec)
        runs.append(Round(moves, z, plunge.feed, floor))
    lift, top = float(spec["lift"]), float(spec["top"])
    out = list(items[: found[0][0] - 1])
    here = items[found[0][0] - 1].start  # (above the first round, at the Feed Height)
    reach = 1.05 * float(spec["step"]) + SLACK
    while runs:
        # one floor at one depth at a time, in the engine's order
        z, floor = runs[0].z, runs[0].floor
        level = [r for r in runs if r.floor is floor and abs(r.z - z) < 1e-4]
        runs = [r for r in runs if not (r.floor is floor and abs(r.z - z) < 1e-4)]
        done = []
        while level:
            at = _next(level, here, reach) if done and spec.get("keep") else None
            if at is not None:
                _d, index, f = level[at].nearest(here)
                moves = level[at].started(index, f)
                if floor.fits(_straight(here, moves[0].start)):
                    if _len(_sub(moves[0].start, here)) > EPS:
                        out.append(Move("G1", here, moves[0].start, None, moves[0].feed))
                    out += moves
                    here = moves[-1].end
                    done.append(level.pop(at))
                    continue
            if here[2] < lift - EPS:
                out.append(Move("G0", here, here[:2] + (lift,)))
                here = here[:2] + (lift,)
            beside = _beside(level, done, here, reach) if done else None
            if beside is not None:
                # down where this depth is cut already, and sideways onto the round
                k, spot, index, f = beside
                moves = level[k].started(index, f)
                if floor.fits(_straight(spot, moves[0].start)):
                    run = level.pop(k)
                    if _len(_sub(spot, here)) > EPS:
                        out.append(Move("G0", here, spot + (here[2],)))
                    height = min(here[2], z + RAPID_GAP)
                    out.append(Move("G0", spot + (here[2],), spot + (height,)))
                    out.append(Move("G1", spot + (height,), spot + (z,), None, run.plunge_feed))
                    if _len(_sub(moves[0].start, spot)) > EPS:
                        out.append(Move("G1", spot + (z,), moves[0].start, None, moves[0].feed))
                    out += moves
                    here = moves[-1].end
                    done.append(run)
                    continue
            run = level.pop(0)
            moves, ramp = _entry(run, spec)
            start = moves[0].start
            if _len(_sub(start, here)) > EPS:
                out.append(Move("G0", here, start[:2] + (here[2],)))
            height = here[2]
            above = top + RAPID_GAP  # (down to half a millimetre over the stock, then the ramp)
            if floor.cleared is not None and floor.cleared + RAPID_GAP > z + EPS:
                above = floor.cleared + RAPID_GAP
                if above < height - EPS:
                    out.append(Move("G0", start[:2] + (height,), start[:2] + (above,)))
                    height = above
            begin = min(height, max(above, z))
            if ramp is not None and z < begin - EPS:
                if begin < height - EPS:
                    down = start[:2] + (begin,)
                    out.append(Move("G1", start[:2] + (height,), down, None, run.plunge_feed))
                out += ramp(begin, z)
            else:
                down = start[:2] + (z,)
                out.append(Move("G1", start[:2] + (height,), down, None, run.plunge_feed))
            out += moves
            here = moves[-1].end
            done.append(run)
        floor.cleared = z if floor.cleared is None else min(floor.cleared, z)
    if here[2] < lift - EPS:
        out.append(Move("G0", here, here[:2] + (lift,)))
    out += [m for m in items[found[-1][1] + 1 :] if not isinstance(m, Move) or m.cmd == "G0"]
    return write(out)


def _on_a_cut(spot, moves, near):
    """The place nearest `spot` on `moves` when it is within `near`, or None."""
    found = [(d, m.point_at(f)[:2]) for m in moves for d, f in [_nearest(m, spot)]] if near else []
    best = min(found, default=None, key=lambda row: row[0])
    return best[1] if best is not None and best[0] <= near else None


def ramped(gcode, spec):
    """A toolpath whose ways straight down go along the path instead: "profile" and "helix" over
    all of it, "zigzag" over its first two tool diameters, there and back at the Ramping Angle.
    The ramp begins half a millimetre over the stock (or over what an earlier pass left there).
    `spec`: {"kind", "angle", "feed" (mm/s), "diameter", "top": the Top Height, "near": a round
    this close to one cut at the same depth is entered from there, sideways (less than the tool's
    diameter: no wall fits between the two)}."""
    near = float(spec.get("near") or 0.0)
    items = read(gcode)
    out, cut = [], []
    for i, item in enumerate(items):
        if not _is_plunge(item):
            out.append(item)
            continue
        z = item.end[2]
        path = []
        for m in items[i + 1 :]:
            if not isinstance(m, Move) or m.cmd == "G0" or not m.xy_moves():
                break
            if abs(m.start[2] - z) > 1e-4 or abs(m.end[2] - z) > 1e-4:
                break
            path.append(m)
        whole = sum(m.length() for m in path)
        if whole <= CLOSE:
            out.append(item)
            continue
        spot, height = item.start[:2], item.start[2]
        beside = _on_a_cut(
            spot, [m for level, ms in cut if abs(level - z) < 1e-4 for m in ms], near
        )
        if beside is not None:
            low = min(height, z + RAPID_GAP)
            if _len(_sub(beside, spot)) > EPS:
                out.append(Move("G0", item.start, beside + (height,)))
            if low < height - EPS:
                out.append(Move("G0", beside + (height,), beside + (low,)))
            out.append(Move("G1", beside + (low,), beside + (z,), None, item.feed))
            if _len(_sub(beside, spot)) > EPS:
                out.append(Move("G1", beside + (z,), item.end, None, path[0].feed))
            cut.append((z, path))
            continue
        # (what an earlier pass took away at this very place)
        before = [
            level
            for level, moves in cut
            if level > z + EPS and any(_nearest(m, spot)[0] < CLOSE for m in moves)
        ]
        begin = min(height, max(float(spec["top"]) + RAPID_GAP, z))
        if before and min(before) + RAPID_GAP < height - EPS:
            begin = max(min(before) + RAPID_GAP, z)
            out.append(Move("G0", item.start, spot + (begin,)))
        elif begin < height - EPS:
            out.append(Move("G1", item.start, spot + (begin,), None, item.feed))
        reach = whole if spec["kind"] != "zigzag" else 2.0 * float(spec["diameter"])
        closed = _len(_sub(path[0].start, path[-1].end)) < CLOSE
        reach = min(reach, whole / 2.0 if closed else whole)
        out += along(path, begin, z, spec.get("angle") or 2.0, reach, spec.get("feed"))
        cut.append((z, path))
    return write(out)
