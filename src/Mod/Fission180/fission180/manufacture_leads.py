# SPDX-License-Identifier: LGPL-2.1-or-later
"""2D Contour's lead-in / lead-out and cutter compensation in the control (G41 / G42), for the
MANUFACTURE workspace. No FreeCAD, no Qt (unit tested).

FreeCAD's engine makes the contour (Path.Op.Profile, with its Tags dress-up for holding
tabs) as the tool's centre path. Its own lead-in dress-up cannot be combined with tabs (the
tabs find no contour in a path with leads; leads put on a path with tabs retract at every
tab) and knows nothing of G41 / G42. So Fission 180 adds the leads itself, here, on the
finished path, the way Fusion's Linking tab describes them:

- every depth pass (a plunge, one closed loop round the contour, its tabs lifted over) gets
  its lead-in at the start and its lead-out at the end: an arc of the Lead Radius over the
  Lead Sweep, tangent to the contour, on the side away from the material, with a straight
  Linear Lead-In / Lead-Out before / after it. Between passes the tool lifts to the Feed
  Height and comes down again at the lead's start (the cut that was there is the way in);
- a pass starts in the middle of its longest straight move (or arc), not on a corner;
- a lead that does not fit (a hole too small for it) is made smaller, and left out when even
  a small one does not fit; with compensation in the control that is an error.

Compensation types (Fusion's Passes tab): "computer" (the path is the tool's centre: no
G41 / G42), "control" (the program follows the part's own contour, the machine moves the
tool out by the radius in its D register: G41 / G42 on the linear lead-in, G40 on the
linear lead-out), "wear" (the program is the centre path, and G41 / G42 let the machine take
off only the wear in its D register), "inverse_wear" (as wear, with G41 and G42 swapped),
"off" (the centre follows the contour). Whatever the type, the toolpath kept for the
picture, Simulate and the statistics is where the tool's centre goes; the program for the
machine (with the G41 / G42 words) is kept beside it.

G-code in and out is FreeCAD's own (one command a line, I and J relative to the move's
start, feeds in mm/s).
"""

import math

EPS = 1e-6
CLOSE = 1e-3  # mm: a loop ends where it began
COMP_TYPES = ("control", "wear", "inverse_wear")  # the types that write G41 / G42


class LeadError(Exception):
    """A lead or the compensation cannot be made safely: the sentence says what to do."""


# -- small geometry ---------------------------------------------------------------------------
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _add(a, b, k=1.0):
    return (a[0] + k * b[0], a[1] + k * b[1])


def _len(v):
    return math.hypot(v[0], v[1])


def _unit(v):
    n = _len(v)
    return (v[0] / n, v[1] / n) if n > EPS else (0.0, 0.0)


def _left(v):
    return (-v[1], v[0])


def _right(v):
    return (v[1], -v[0])


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def fmt(v):
    text = "%.6f" % float(v)
    return "0.000000" if text == "-0.000000" else text


# -- moves --------------------------------------------------------------------------------------
class Move:
    """One G0 - G3 move with where it starts and ends (x, y, z) and its feed (mm/s)."""

    __slots__ = ("cmd", "start", "end", "centre", "feed", "extra")

    def __init__(self, cmd, start, end, centre=None, feed=None, extra=None):
        self.cmd = cmd
        self.start = tuple(start)
        self.end = tuple(end)
        self.centre = None if centre is None else tuple(centre)
        self.feed = feed
        self.extra = extra  # words written before the move's own ("G41 D2")

    def xy_moves(self):
        return math.hypot(self.end[0] - self.start[0], self.end[1] - self.start[1]) > EPS or (
            self.cmd in ("G2", "G3")
        )

    def is_arc(self):
        return self.cmd in ("G2", "G3")

    def radius(self):
        return _len(_sub(self.start, self.centre))

    def sweep(self):
        """The arc's signed angle (counterclockwise positive)."""
        a0 = math.atan2(self.start[1] - self.centre[1], self.start[0] - self.centre[0])
        a1 = math.atan2(self.end[1] - self.centre[1], self.end[0] - self.centre[0])
        s = a1 - a0
        if self.cmd == "G2":
            while s >= -1e-12:
                s -= 2.0 * math.pi
        else:
            while s <= 1e-12:
                s += 2.0 * math.pi
        return s

    def length(self):
        if self.is_arc():
            return abs(self.sweep()) * self.radius()
        return _len(_sub(self.end, self.start))

    def tangent(self, at_end=False):
        """The direction of travel (unit, XY) at the move's start or end."""
        if self.is_arc():
            p = self.end if at_end else self.start
            rv = _sub(p, self.centre)
            t = _right(rv) if self.cmd == "G2" else _left(rv)
            return _unit(t)
        return _unit(_sub(self.end, self.start))

    def point_at(self, f):
        """(x, y, z) a fraction `f` along the move."""
        z = self.start[2] + (self.end[2] - self.start[2]) * f
        if self.is_arc():
            r = self.radius()
            a0 = math.atan2(self.start[1] - self.centre[1], self.start[0] - self.centre[0])
            a = a0 + self.sweep() * f
            return (self.centre[0] + r * math.cos(a), self.centre[1] + r * math.sin(a), z)
        return tuple(self.start[i] + (self.end[i] - self.start[i]) * f for i in range(2)) + (z,)

    def split(self, f=0.5):
        mid = self.point_at(f)
        return (
            Move(self.cmd, self.start, mid, self.centre, self.feed),
            Move(self.cmd, mid, self.end, self.centre, self.feed),
        )

    def points(self, step=0.25):
        """XY points along the move (with its start), at most `step` apart."""
        n = max(1, int(math.ceil(self.length() / step))) if self.xy_moves() else 1
        return [self.point_at(i / float(n))[:2] for i in range(n + 1)]

    def text(self):
        words = [self.cmd]
        if self.extra:
            words = [self.extra] if self.cmd == "G1" else [self.extra, self.cmd]
        if self.feed is not None and self.cmd != "G0":
            words.append("F" + fmt(self.feed))
        if self.is_arc():
            words += [
                "I" + fmt(self.centre[0] - self.start[0]),
                "J" + fmt(self.centre[1] - self.start[1]),
                "K0.000000",
            ]
        words += ["X" + fmt(self.end[0]), "Y" + fmt(self.end[1]), "Z" + fmt(self.end[2])]
        return " ".join(words)


def read(text):
    """[Move or str] of a FreeCAD toolpath: its moves, and every other line as it is."""
    from . import manufacture_core as core

    out = []
    pos = [None, None, None]
    feed = None
    mode = None
    for raw in str(text).splitlines():
        if not raw.strip():
            continue
        found = list(core.iter_gcode(raw))
        command = None
        params = {}
        for cmd, prm, _n in found:
            params = prm
            if cmd in core.MOTION:
                command = cmd
            elif cmd == "" and mode is not None:
                command = mode
        if "F" in params and params["F"] > 0:
            feed = params["F"]
        if command is None:
            out.append(raw)
            continue
        mode = command
        start = tuple(pos)
        for i, letter in enumerate("XYZ"):
            if letter in params:
                pos[i] = params[letter]
        if None in start or None in pos:
            out.append(raw)
            continue
        centre = None
        if command in ("G2", "G3"):
            centre = (start[0] + params.get("I", 0.0), start[1] + params.get("J", 0.0))
        out.append(Move(command, start, tuple(pos), centre, None if command == "G0" else feed))
    return out


def write(items):
    lines = []
    for item in items:
        lines.append(item if isinstance(item, str) else item.text())
    return "\n".join(lines)


# -- passes -------------------------------------------------------------------------------------
def _is_plunge(m):
    return (
        isinstance(m, Move) and m.cmd == "G1" and not m.xy_moves() and m.end[2] < m.start[2] - EPS
    )


def passes(items):
    """The depth passes of a contour toolpath: [(first index, last index)] of the cutting
    moves after each plunge (straight down, at the cutting depth) up to the next plunge where
    the loop began, or the next rapid move. The plunge itself is at first index - 1."""
    out = []
    i = 0
    n = len(items)
    while i < n:
        m = items[i]
        if not _is_plunge(m):
            i += 1
            continue
        start = m.end
        j = i + 1
        travelled = 0.0
        while j < n:
            k = items[j]
            if not isinstance(k, Move) or k.cmd == "G0":
                break
            if (
                _is_plunge(k)
                and travelled > CLOSE
                and _len(_sub(k.start, start)) < CLOSE
                and abs(k.start[2] - start[2]) < 1e-4
            ):
                break
            travelled += k.length() if k.xy_moves() else 0.0
            j += 1
        if j > i + 1:
            out.append((i + 1, j - 1))
        i = j
    return out


def from_outside(text, box, reach):
    """A Face toolpath that goes down beside the stock and feeds in from there, as Fusion's
    does (FreeCAD's goes straight down with the cutter's middle on the stock's edge: half of a
    face mill, which cannot cut downwards, into the material). `box`: the stock in the
    setup's coordinates; `reach`: how far outside it the tool's middle must be."""
    items = read(text)
    out = []
    for index, m in enumerate(items):
        if not _is_plunge(m) or m.end[2] >= box[5] - EPS:
            out.append(m)
            continue
        x, y, low = m.end
        after = next((k for k in items[index + 1 :] if isinstance(k, Move) and k.xy_moves()), None)
        ahead = after.tangent() if after is not None else (0.0, 0.0)
        sides = (
            (box[3] + reach - x, (1.0, 0.0)),
            (x - box[0] + reach, (-1.0, 0.0)),
            (box[4] + reach - y, (0.0, 1.0)),
            (y - box[1] + reach, (0.0, -1.0)),
        )
        if min(s[0] for s in sides) <= EPS:
            out.append(m)  # (outside already)
            continue
        # (the nearest side; at a corner the one the first cut comes from)
        far, way = min(sides, key=lambda s: (round(s[0], 3), _dot(s[1], ahead)))
        beside = _add((x, y), way, far)
        high = m.start[2]
        feed = after.feed if after is not None and after.feed else m.feed
        clear = high >= box[5] - EPS
        out.append(
            Move("G0" if clear else "G1", m.start, beside + (high,), feed=None if clear else feed)
        )
        out.append(Move("G1", beside + (high,), beside + (low,), feed=m.feed))
        out.append(Move("G1", beside + (low,), m.end, feed=feed))
    return write(out)


OVER = 0.5  # mm over the material where a ramp begins


def _cut_at(moves, length):
    """The first `length` mm of moves (the last one split there)."""
    out, left = [], float(length)
    for m in moves:
        size = m.length()
        if size >= left - 1e-9:
            out.append(m if size - left < 1e-9 else m.split(left / size)[0])
            break
        out.append(m)
        left -= size
    return out


def _back(m):
    """A level move the other way round."""
    cmd = {"G2": "G3", "G3": "G2"}.get(m.cmd, m.cmd)
    return Move(cmd, m.end, m.start, m.centre, m.feed)


def _going_down(moves, z, slope, feed):
    """Level moves followed while going down from z by `slope`; (moves, the z reached)."""
    out = []
    for m in moves:
        low = z - m.length() * slope
        out.append(Move(m.cmd, m.start[:2] + (z,), m.end[:2] + (low,), m.centre, feed))
        z = low
    return out, z


def ramp_rings(text, spec):
    """A pocket's (or a plain contour's) finished path with a ramp at `angle` degrees from the
    horizontal in place of every plunge into material, as Fusion's Ramping Angle. (FreeCAD's ramp
    dress-up takes the angle from the vertical: 2 degrees were a plunge; its helix goes down
    in one lap whatever the angle and leaves out the level lap of every depth but the last.)

    "profile" and "helix" go down along the ring, round and round if it takes that; "zigzag",
    and any path that is no ring, back and forth along its first `size` mm. Every ring is then
    cut whole at its depth. A ring next to one cut before at the same depth (within `near`) is
    entered from there, sideways. spec: {"kind", "angle", "feed" mm/s, "top": where the
    material begins, "size", "near"}."""
    items = read(text)
    slope = math.tan(math.radians(max(0.5, min(89.0, float(spec["angle"])))))
    out = []
    depths = {}  # {(x, y): the depth a ring was cut to there}
    done = []  # [the level moves cut at the depth `level`]
    level = None
    i = 0
    while i < len(items):
        m = items[i]
        if not _is_plunge(m):
            out.append(m)
            i += 1
            continue
        z = m.end[2]
        run = []
        for k in items[i + 1 :]:
            if not isinstance(k, Move) or k.cmd == "G0" or not k.xy_moves():
                break
            if abs(k.start[2] - z) > 1e-6 or abs(k.end[2] - z) > 1e-6:
                break
            run.append(k)
        size = sum(k.length() for k in run)
        at = (round(m.end[0], 3), round(m.end[1], 3))
        top = min(m.start[2], depths.get(at, float(spec["top"])) + OVER)
        drop = top - z
        if not run or size < 0.5 or drop <= EPS:
            out.append(m)
            i += 1
            continue
        if level is None or abs(level - z) > 1e-6:
            done, level = [], z
        beside = _nearest_cut(m.end, done, float(spec["near"]))
        i += 1
        depths[at] = z
        if beside is not None:
            high = m.start[2]
            here = m.start[:2]
            if _len(_sub(here, beside)) > 1e-6:
                out.append(Move("G0", m.start, beside + (high,)))
            out.append(Move("G1", beside + (high,), beside + (z,), feed=m.feed))
            out.append(Move("G1", beside + (z,), m.end, feed=run[0].feed))
            done += run
            continue
        if top < m.start[2] - EPS:
            out.append(Move("G1", m.start, m.end[:2] + (top,), feed=m.feed))
        ring = _len(_sub(run[-1].end, m.end)) < CLOSE
        need = drop / slope
        if ring and spec["kind"] != "zigzag":
            here = top
            while need > size + 1e-9:
                more, here = _going_down(run, here, slope, spec["feed"])
                out += more
                need -= size
            part = _cut_at(run, need)
            more, _z = _going_down(part, here, need and (here - z) / need, spec["feed"])
            out += more
            # the rest of the lap at the depth, then the engine's own whole lap
            out += _rest(run, part)
        else:
            legs = _cut_at(run, min(size, max(float(spec["size"]), 1.0)))
            there = sum(k.length() for k in legs)
            n = max(2, int(math.ceil(need / there)))
            n += n % 2
            here = top
            for lap in range(n):
                way = legs if lap % 2 == 0 else [_back(k) for k in reversed(legs)]
                more, here = _going_down(way, here, drop / (n * there), spec["feed"])
                out += more
        if out and isinstance(out[-1], Move):  # (rounding: exactly the depth)
            last = out[-1]
            out[-1] = Move(last.cmd, last.start, last.end[:2] + (z,), last.centre, last.feed)
        done += run
    return write(out)


def _rest(run, part):
    """What is left of a lap after its first moves `part`."""
    n = len(part)
    whole = run[n - 1]
    out = []
    f = part[-1].length() / whole.length() if whole.length() > EPS else 1.0
    if f < 1.0 - 1e-9:
        out.append(whole.split(f)[1])
    return out + list(run[n:])


def _nearest_cut(at, done, near):
    """The place (x, y) nearest to `at` on the level moves `done`, within `near`; None."""
    best = None
    for m in done:
        for q in m.points(0.5):
            d = _len(_sub(q, at))
            if d <= near and (best is None or d < best[0]):
                best = (d, tuple(q))
    return None if best is None else best[1]


def _signed_area(loop):
    pts = []
    for m in loop:
        if m.xy_moves():
            pts += m.points(1.0)[:-1]
    area = 0.0
    for a, b in zip(pts, pts[1:] + pts[:1]):
        area += a[0] * b[1] - b[0] * a[1]
    return area / 2.0


def _polygon(loop, step=0.2):
    pts = []
    for m in loop:
        if m.xy_moves():
            pts += m.points(step)[:-1]
    return pts


def _inside(pt, poly):
    """Is the point inside the closed polygon (even-odd)?"""
    x, y = pt
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xc = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xc > x:
                inside = not inside
    return inside


def _dists(points, poly):
    """How far each point is from the closed polygon (numpy when it is there)."""
    try:
        import numpy as np
    except Exception:  # pragma: no cover
        return [_dist_to_poly(q, poly) for q in points]
    if not points:
        return []
    a = np.asarray(poly, dtype=float)
    b = np.roll(a, -1, axis=0)
    ab = b - a
    ll = np.maximum((ab * ab).sum(axis=1), 1e-18)
    out = []
    pts = np.asarray(points, dtype=float)
    for start in range(0, len(pts), 256):
        q = pts[start : start + 256][:, None, :]
        t = np.clip(((q - a) * ab).sum(axis=2) / ll, 0.0, 1.0)
        near = a + t[:, :, None] * ab
        out += list(np.sqrt(((q - near) ** 2).sum(axis=2)).min(axis=1))
    return [float(v) for v in out]


def _dist_to_poly(pt, poly):
    best = float("inf")
    n = len(poly)
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        ab = _sub(b, a)
        ll = _dot(ab, ab)
        t = 0.0 if ll < 1e-18 else max(0.0, min(1.0, _dot(_sub(pt, a), ab) / ll))
        q = _add(a, ab, t)
        best = min(best, _len(_sub(pt, q)))
    return best


def _nearest(m, q):
    """(distance, fraction) of the place on move `m` (XY) nearest the point q."""
    if m.is_arc():
        a0 = math.atan2(m.start[1] - m.centre[1], m.start[0] - m.centre[0])
        a = math.atan2(q[1] - m.centre[1], q[0] - m.centre[0])
        sweep = m.sweep()
        d = a - a0
        if sweep > 0:
            d = d % (2.0 * math.pi)
        else:
            d = -((-d) % (2.0 * math.pi))
        f = d / sweep if abs(sweep) > 1e-12 else 0.0
        if not 0.0 <= f <= 1.0:  # (beyond the arc's ends: the nearer end)
            ends = [(_len(_sub(m.start, q)), 0.0), (_len(_sub(m.end, q)), 1.0)]
            return min(ends)
        p = m.point_at(f)
        return _len(_sub(p, q)), f
    ab = _sub(m.end, m.start)
    ll = _dot(ab, ab)
    f = 0.0 if ll < 1e-18 else max(0.0, min(1.0, _dot(_sub(q, m.start), ab) / ll))
    return _len(_sub(_add(m.start, ab, f), q)), f


def _start_at(loop, index, f):
    """The loop started a fraction `f` along its move `index`."""
    if f <= 1e-6:
        return loop[index:] + loop[:index]
    if f >= 1.0 - 1e-6:
        return loop[index + 1 :] + loop[: index + 1]
    first, second = loop[index].split(f)
    return [second] + loop[index + 1 :] + loop[:index] + [first]


def _rotate(loop, z, entries=None, reach=None):
    """The loop started where the person asked (Fusion's Entry positions: the place on the
    loop, at the pass's depth, nearest an entry point within `reach` of it), else in the
    middle of its longest straight move at that depth (an arc when it has no straight move):
    a lead there meets a flat side, never a corner."""
    if entries:
        found = None
        for index, m in enumerate(loop):
            if not m.xy_moves() or abs(m.start[2] - z) > 1e-4 or abs(m.end[2] - z) > 1e-4:
                continue
            for q in entries:
                d, f = _nearest(m, q)
                if found is None or d < found[0]:
                    found = (d, index, f)
        if found is not None and (reach is None or found[0] <= reach):
            return _start_at(loop, found[1], found[2])
    best = None
    for index, m in enumerate(loop):
        if not m.xy_moves() or abs(m.start[2] - z) > 1e-4 or abs(m.end[2] - z) > 1e-4:
            continue
        score = (0 if m.is_arc() else 1, m.length())
        if best is None or score > best[0]:
            best = (score, index)
    if best is None:
        return list(loop)
    return _start_at(loop, best[1], 0.5)


# -- leads --------------------------------------------------------------------------------------
def lead_moves(p0, t, n, z, radius, sweep_deg, linear, arc_cmd, feed_in, feed_out):
    """(lead-in moves, lead-out moves) at p0 (the loop's start and end, XY) where the path
    runs along `t`, with the free side (away from the material) along `n`. Lead-in: from
    its start (straight `linear`, then an arc of `radius` over `sweep_deg` tangent to the
    path at p0); lead-out: the same mirrored. Both arcs share one centre p0 + radius * n."""
    th = math.radians(max(1.0, min(180.0, float(sweep_deg))))
    r = float(radius)
    c = _add(p0, n, r)

    def local(u, v):
        return (p0[0] + u * t[0] + v * n[0], p0[1] + u * t[1] + v * n[1])

    s = local(-r * math.sin(th), r * (1.0 - math.cos(th)))
    e = local(r * math.sin(th), r * (1.0 - math.cos(th)))
    l0 = _add(
        s,
        (math.cos(th) * t[0] - math.sin(th) * n[0], math.cos(th) * t[1] - math.sin(th) * n[1]),
        -linear,
    )
    l1 = _add(
        e,
        (math.cos(th) * t[0] + math.sin(th) * n[0], math.cos(th) * t[1] + math.sin(th) * n[1]),
        linear,
    )
    p = tuple(p0)
    lead_in, lead_out = [], []
    if linear > EPS:
        lead_in.append(Move("G1", l0 + (z,), s + (z,), None, feed_in))
    lead_in.append(Move(arc_cmd, s + (z,), p + (z,), c, feed_in))
    lead_out.append(Move(arc_cmd, p + (z,), e + (z,), c, feed_out))
    if linear > EPS:
        lead_out.append(Move("G1", e + (z,), l1 + (z,), None, feed_out))
    return lead_in, lead_out


def _fits(moves, poly, free_inside, gap=0.0):
    """Every point of `moves` on the loop's free side (or on the loop), and at least `gap`
    from it where it leaves the loop's start."""
    points = [q for m in moves for q in m.points(0.2)]
    for q, d in zip(points, _dists(points, poly)):
        if d < 1e-3:
            continue
        if _inside(q, poly) != free_inside:
            return False
    return True


# -- compensation in the control: the part's own contour from the tool's centre path ----------
def offset_back(loop, rt, free_left):
    """The contour the tool's centre `loop` was made from (moved back by the tool's radius
    `rt` towards the material): what a program with G41 / G42 "in control" follows. Corners
    the centre path rounds (arcs of the tool's radius) become sharp again; sharp inside
    corners are met again by lengthening their straight moves. Raises LeadError where it
    cannot be written that way."""
    out = []
    for m in loop:
        if not m.xy_moves():
            out.append(["z", m])
            continue
        if m.is_arc():
            turns_left = m.cmd == "G3"
            centre_free = turns_left == free_left
            rho = m.radius() + (rt if centre_free else -rt)
            if rho < -1e-4:
                raise LeadError(
                    "a curve of the contour is tighter than the tool: In control cannot be "
                    "written for it"
                )
            if rho < 1e-4:
                out.append(["corner", m])  # (a corner the centre path rounded)
                continue
            k = rho / m.radius()
            s = _add(m.centre, _sub(m.start, m.centre), k)
            e = _add(m.centre, _sub(m.end, m.centre), k)
            out.append(["arc", Move(m.cmd, s + (m.start[2],), e + (m.end[2],), m.centre, m.feed)])
            continue
        u = m.tangent()
        free = _left(u) if free_left else _right(u)
        s = _add(m.start, free, -rt)
        e = _add(m.end, free, -rt)
        out.append(["line", Move("G1", s + (m.start[2],), e + (m.end[2],), None, m.feed)])
    # join the pieces: a rounded corner's two neighbours meet at its centre; a sharp inside
    # corner's two straight moves are lengthened to meet
    pieces = [p for p in out if p[0] in ("line", "arc")]
    for a_index in range(len(pieces)):
        a = pieces[a_index][1]
        b = pieces[(a_index + 1) % len(pieces)][1]
        gap = _len(_sub(b.start, a.end))
        if gap < 1e-4:
            continue
        if pieces[a_index][0] == "line" and pieces[(a_index + 1) % len(pieces)][0] == "line":
            ua, ub = a.tangent(), b.tangent()
            den = _cross(ua, ub)
            if abs(den) < 1e-9:
                raise LeadError("two straight moves of the contour do not meet")
            w = _sub(b.start, a.start)
            ta = _cross(w, ub) / den
            meet = _add(a.start, ua, ta)
            if _len(_sub(meet, a.end)) > 4.0 * rt + 1.0:
                raise LeadError("a corner of the contour could not be found again")
            a.end = meet + (a.end[2],)
            b.start = meet + (b.start[2],)
            continue
        raise LeadError(
            "the contour has a sharp corner beside a curve, which In control cannot be "
            "written for yet"
        )
    result = []
    here = None
    for kind, m in out:
        if kind in ("line", "arc"):
            result.append(m)
            here = m.end
        elif kind == "z":
            if here is None:
                nxt = [p for k, p in out if k in ("line", "arc")]
                here = nxt[0].start if nxt else m.start
            result.append(
                Move(
                    "G1", (here[0], here[1], m.start[2]), (here[0], here[1], m.end[2]), None, m.feed
                )
            )
            here = (here[0], here[1], m.end[2])
    for prev, cur in zip(result, result[1:]):
        cur.start = (prev.end[0], prev.end[1], cur.start[2])
    return result


def check_offset(centre_loop, program_loop, rt, tol=0.01):
    """What the machine does with a G41 / G42 program, checked: every point of the tool's
    centre path is the tool's radius from the program's contour, and no point of the
    contour is nearer the centre path than that."""
    a = _polygon(centre_loop, 0.25)
    b = _polygon(program_loop, 0.25)
    if len(a) < 3 or len(b) < 3:
        return False
    if any(abs(d - rt) > tol for d in _dists(a, b)):
        return False
    if any(d < rt - tol for d in _dists(b, a)):
        return False
    return True


# -- the whole toolpath --------------------------------------------------------------------------
def add_leads(gcode, spec):
    """A 2D Contour toolpath (FreeCAD's G-code: the tool's centre, tabs lifted over) with
    its leads. `spec`: {"inside": the tool works inside the contour, "lead_in", "lead_out",
    "radius", "sweep" (degrees), "linear" (mm), "lift": the Feed Height (where the tool goes
    between passes), "comp": computer | control | wear | inverse_wear | off,
    "tool_radius", "lead_feed": the Lead-In Feedrate (mm/s; None: the cutting feed),
    "register": the D register}. Returns (toolpath, program or None, warnings): the program
    (with G41 / G42 / G40) for the compensation types that need one."""
    comp = spec.get("comp") or "computer"
    rt = float(spec.get("tool_radius") or 0.0)
    want_in = bool(spec.get("lead_in"))
    want_out = bool(spec.get("lead_out"))
    radius = float(spec.get("radius") or 0.0)
    sweep = float(spec.get("sweep") or 90.0)
    linear = float(spec.get("linear") or 0.0)
    lift = float(spec["lift"])
    register = int(spec.get("register") or 1)
    in_control = comp == "control"
    writes_comp = comp in COMP_TYPES
    if writes_comp and not (want_in and want_out):
        raise LeadError(
            "compensation %s needs both the Lead-In and the Lead-Out (Linking tab): the "
            "machine turns it on along the lead-in and off along the lead-out" % _comp_title(comp)
        )
    if writes_comp and linear <= EPS:
        raise LeadError(
            "compensation %s needs a Linear Lead-In Distance (Linking tab): the machine turns "
            "it on along a straight move" % _comp_title(comp)
        )
    items = read(gcode)
    found = passes(items)
    if not found or not (want_in or want_out):
        if writes_comp:
            raise LeadError("no contour pass was found to put the compensation on")
        return gcode, None, []
    warnings = []
    ramp_spec = spec.get("ramp")  # {"kind", "angle", "size", "feed"}: down by a ramp
    top = spec.get("top")  # where the material starts (the Top Height)
    cleared = {}  # (x, y) of a lead's start -> the deepest a pass went down there
    path_out = []  # the tool's centre
    prog_out = [] if writes_comp else None  # what the machine is sent
    last = 0
    for number, (first, end) in enumerate(found):
        plunge = items[first - 1]
        loop = items[first : end + 1]
        head = items[last : first - 1]
        last = end + 1
        z = plunge.end[2]
        closed = _len(_sub(loop[-1].end, plunge.end)) < CLOSE and all(
            isinstance(m, Move) for m in loop
        )
        if not closed:
            if writes_comp:
                raise LeadError("the contour does not close, so it has no place for the leads")
            warnings.append("A pass that does not close has no lead-in or lead-out.")
            for seq in (path_out,) + ((prog_out,) if prog_out is not None else ()):
                seq.extend(head + [plunge] + loop)
            continue
        loop = _rotate(loop, z, spec.get("entries"), spec.get("entry_reach"))
        p0 = loop[0].start[:2]
        t = loop[0].tangent()
        if _len(t) < 0.5:
            t = loop[-1].tangent(at_end=True)
        ccw = _signed_area(loop) > 0
        inside = bool(spec.get("inside"))
        free_left = ccw == inside
        n = _left(t) if free_left else _right(t)
        arc_cmd = "G3" if free_left else "G2"
        cut_feed = loop[0].feed
        out_feed = loop[-1].feed
        lead_feed = spec.get("lead_feed")
        lead_feed = float(lead_feed) if lead_feed is not None else cut_feed
        poly = _polygon(loop)
        free_inside = inside
        # the leads the tool's centre makes (in control: around the same centres, the
        # tool's radius nearer them than the program's)
        r_try, l_try = radius, linear
        made = None
        for _attempt in range(6):
            r_centre = r_try - rt if in_control else r_try
            if r_centre > 0.05:
                lin, lout = lead_moves(
                    p0, t, n, z, r_centre, sweep, l_try, arc_cmd, lead_feed, out_feed
                )
                if in_control:
                    lin, lout = _control_ends(
                        lin, lout, _add(p0, n, -rt), t, n, z, r_try, sweep, l_try, arc_cmd
                    )
                use = (lin if want_in else []) + (lout if want_out else [])
                if _fits(use, poly, free_inside):
                    made = (r_try, l_try, lin, lout)
                    break
            if writes_comp:
                break
            r_try *= 0.5
            l_try *= 0.5
        if made is None:
            if writes_comp:
                raise LeadError(
                    "the lead-in or lead-out does not fit beside this contour (Lead Radius %s "
                    "mm, Linear %s mm): make them smaller, or use compensation In computer"
                    % (_short(radius), _short(linear))
                )
            warnings.append(
                "The lead-in and lead-out do not fit beside this contour: they were left out."
            )
            lin, lout = [], []
            r_used = l_used = 0.0
        else:
            r_used, l_used, lin, lout = made
            if r_used < radius - EPS and number == 0:
                warnings.append(
                    "The leads were made smaller (radius %s mm) to fit beside this contour."
                    % _short(r_used)
                )
        if not want_in:
            lin = []
        if not want_out:
            lout = []
        start = lin[0].start if lin else loop[0].start
        ramp = None
        if ramp_spec:
            ramp, said = _ramp_for(ramp_spec, lin, n, start, poly, free_inside, arc_cmd)
            for sentence in said:
                if sentence not in warnings:
                    warnings.append(sentence)
        key = (round(start[0], 3), round(start[1], 3))
        done_z = cleared.get(key)
        here = _here(head, plunge, number, lift, path_out)
        # the tool's centre
        path_out.extend(
            _pass(head, here, start, z, plunge.feed, lin + loop + lout, lift, done_z, ramp, top)
        )
        cleared[key] = min(z, done_z) if done_z is not None else z
        if prog_out is None:
            continue
        # the program
        if in_control:
            body = offset_back(loop, rt, free_left)
            if not check_offset(loop, body, rt):
                raise LeadError(
                    "the contour for the machine's compensation could not be checked "
                    "against the toolpath; use compensation In computer"
                )
            pin, pout = lead_moves(
                body[0].start[:2], t, n, z, r_used, sweep, l_used, arc_cmd, lead_feed, out_feed
            )
        else:
            body = loop
            pin = [Move(m.cmd, m.start, m.end, m.centre, m.feed) for m in lin]
            pout = [Move(m.cmd, m.start, m.end, m.centre, m.feed) for m in lout]
        word = "G41" if free_left else "G42"
        if comp == "inverse_wear":
            word = "G42" if word == "G41" else "G41"
        pin[0].extra = "%s D%d" % (word, register)
        pout[-1].extra = "G40"
        here = _here(head, plunge, number, lift, prog_out)
        prog_out.extend(
            _pass(
                head, here, pin[0].start, z, plunge.feed, pin + body + pout, lift, done_z, ramp, top
            )
        )
    tail = items[last:]
    path_out.extend(tail)
    if prog_out is not None:
        prog_out.extend(tail)
    return write(path_out), (write(prog_out) if prog_out is not None else None), warnings


def _ramp_for(spec, lin, n, start, poly, free_inside, arc_cmd):
    """(ramp(z_from, z_to) -> moves, warnings): the pass's ramp down at the lead's start,
    beside the lead and away from the contour (with compensation in the control before the
    machine turns it on), made smaller to fit, or None (straight down) when none fits."""
    if lin and lin[0].cmd == "G1" and lin[0].xy_moves():
        u = _unit(_sub(lin[0].start, lin[0].end))
    elif lin:
        t0 = lin[0].tangent()
        u = (-t0[0], -t0[1])
    else:
        u = tuple(n)
    kind = spec.get("kind") or "zigzag"
    size = float(spec.get("size") or 1.0)
    anchor = tuple(start[:2])
    for _attempt in range(4):
        trial = ramp_moves(anchor, u, 1.0, 0.0, kind, 45.0, size, None, arc_cmd)
        if trial and _fits(trial, poly, free_inside):
            chosen = size

            def made(z_from, z_to, chosen=chosen):
                return ramp_moves(
                    anchor,
                    u,
                    z_from,
                    z_to,
                    kind,
                    spec.get("angle") or 2.0,
                    chosen,
                    spec.get("feed"),
                    arc_cmd,
                )

            return made, []
        size *= 0.5
    return None, ["The ramp does not fit beside this contour: the tool goes straight down there."]


def _here(head, plunge, number, lift, done):
    """Where the tool is when a pass begins: above the contour's start where the engine
    brought it (the first pass, or after the engine's own moves between passes), else at
    the Feed Height the last pass lifted to."""
    if number == 0 or head or not done or not isinstance(done[-1], Move):
        return plunge.start
    end = done[-1].end
    return (end[0], end[1], max(lift, end[2]))


RAPID_GAP = 0.5  # mm: a pass comes down at rapid speed to this far above the cut before it


def ramp_moves(anchor, u, z_from, z_to, kind, angle, size, feed, arc_cmd):
    """The tool going down from z_from to z_to at `anchor` (XY) by a ramp at `angle`
    degrees, beside the lead (along `u`, away from the contour): "helix" circles of radius
    `size` round anchor + size * u; "zigzag" / "profile" back and forth over `size` along u.
    Ends at the anchor, at z_to."""
    drop = float(z_from) - float(z_to)
    if drop <= EPS or size <= EPS:
        return []
    slope = math.tan(math.radians(max(0.5, min(89.0, float(angle)))))
    out = []
    if kind == "helix":
        c = _add(anchor, u, size)
        far = _add(anchor, u, 2.0 * size)
        per_half = math.pi * size * slope
        n = max(2, int(math.ceil(drop / per_half)))
        n += n % 2
        z = float(z_from)
        here = tuple(anchor)
        for i in range(n):
            nxt = far if i % 2 == 0 else tuple(anchor)
            z1 = float(z_from) - drop * (i + 1) / n
            out.append(Move(arc_cmd, here + (z,), tuple(nxt) + (z1,), c, feed))
            here, z = tuple(nxt), z1
        return out
    far = _add(anchor, u, size)
    n = max(2, int(math.ceil(drop / (size * slope))))
    n += n % 2
    z = float(z_from)
    here = tuple(anchor)
    for i in range(n):
        nxt = far if i % 2 == 0 else tuple(anchor)
        z1 = float(z_from) - drop * (i + 1) / n
        out.append(Move("G1", here + (z,), tuple(nxt) + (z1,), None, feed))
        here, z = tuple(nxt), z1
    return out


def _pass(head, here, start, z, plunge_feed, cut, lift, cleared=None, ramp=None, top=None):
    """One pass: the engine's own moves before it, sideways at the height the tool is at to
    above the lead's start, down there, the lead-in, the loop, the lead-out, and up to the
    Feed Height. Going down: at rapid speed to just above `cleared` (the depth a pass
    before already cut at this very place), then at the Plunge Feedrate, or by the `ramp`
    (ramp(z_from, z_to) -> moves) from the material's `top` (or just above `cleared`)."""
    seq = list(head)
    above = (start[0], start[1], here[2])
    if _len(_sub(here, start)) > EPS:
        seq.append(Move("G0", here, above))
    at = here[2]
    if cleared is not None and cleared + RAPID_GAP < at - EPS and cleared > z + EPS:
        seq.append(Move("G0", (start[0], start[1], at), (start[0], start[1], cleared + RAPID_GAP)))
        at = cleared + RAPID_GAP
    if ramp is not None and z < at - EPS:
        material = cleared + RAPID_GAP if cleared is not None else top
        begin = min(at, max(float(material), z)) if material is not None else at
        if begin < at - EPS:
            seq.append(
                Move("G1", (start[0], start[1], at), (start[0], start[1], begin), None, plunge_feed)
            )
            at = begin
        seq += ramp(at, z)
        at = z
    if z < at - EPS:
        seq.append(Move("G1", (start[0], start[1], at), (start[0], start[1], z), None, plunge_feed))
    seq += cut
    end = cut[-1].end
    if lift > end[2] + EPS:
        seq.append(Move("G0", end, (end[0], end[1], lift)))
    return seq


def _control_ends(lin, lout, p0, t, n, z, radius, sweep, linear, arc_cmd):
    """In control the machine starts and ends the compensation on the straight leads: the
    tool's centre goes from the program's lead start (no compensation yet) to the start of
    its arc, and from the end of its arc to the program's lead end. `p0`: where the
    program's contour starts (the tool's radius from the centre path's start)."""
    prog_in, prog_out = lead_moves(p0, t, n, z, radius, sweep, linear, arc_cmd, None, None)
    a_in = lin[-1]
    a_out = lout[0]
    start = prog_in[0].start
    finish = prog_out[-1].end
    lin = [Move("G1", start, a_in.start, None, a_in.feed), a_in]
    lout = [a_out, Move("G1", a_out.end, finish, None, a_out.feed)]
    return lin, lout


def _comp_title(comp):
    return {"control": "In control", "wear": "Wear", "inverse_wear": "Inverse wear"}.get(comp, comp)


def _short(v):
    text = ("%.3f" % float(v)).rstrip("0").rstrip(".")
    return text or "0"


# -- the posted program --------------------------------------------------------------------------
# FreeCAD's posts that write cutter compensation as the machine needs it (each was run on a
# program with G41 / G42 / G40, 2026-12-17): the D register is kept. The others either drop
# it (Centroid, Masso G3) or are for controllers that have no cutter compensation (Grbl,
# Marlin, Smoothieware, RepRapFirmware).
COMP_POSTS = ("linuxcnc", "mach3_mach4", "fanuc")
NO_COMP = {
    "grbl": "Grbl has no cutter compensation (G41 / G42)",
    "marlin": "Marlin has no cutter compensation (G41 / G42)",
    "smoothie": "Smoothieware has no cutter compensation (G41 / G42)",
    "rrf": "RepRapFirmware has no cutter compensation (G41 / G42)",
    "centroid": "FreeCAD's Centroid post processor leaves out the D register of G41 / G42",
    "refactored_masso_g3": "FreeCAD's Masso G3 post processor leaves out the D register of G41 / G42",
}


def post_refusal(post):
    """Why the post processor `post` cannot write a program with compensation in the
    control (None when it can)."""
    if post in COMP_POSTS:
        return None
    return NO_COMP.get(post, "this post processor was not checked with cutter compensation")


def _code_words(line):
    from . import manufacture_core as core

    body = core.strip_comment(line)
    return [(m.group(1).upper(), m.group(2)) for m in core._WORD.finditer(body)]


def fix_posted(text):
    """A posted program's G41 / G42 / G40 lines as a controller needs them: FreeCAD's posts
    write the compensation word as the line's command, so the G1 is added (otherwise the
    move would take the motion before it, an arc after a lead arc), and G41 / G42 get the
    D register of the tool in the spindle when the post left it out."""
    out = []
    tool = None
    for line in str(text).splitlines():
        words = _code_words(line)
        for letter, value in words:
            if letter == "T":
                try:
                    tool = int(float(value))
                except ValueError:
                    pass
        codes = ["%s%s" % (l, _num(v)) for l, v in words if l in ("G", "M")]
        comp = [c for c in codes if c in ("G40", "G41", "G42")]
        moves_xy = any(l in ("X", "Y") for l, _v in words)
        if comp and moves_xy:
            if not any(c in ("G1", "G0", "G2", "G3") for c in codes):
                line = _insert_before(line, comp[0], "G1 ")
            if comp[0] in ("G41", "G42") and not any(l == "D" for l, _v in words):
                if tool is not None:
                    line = line.rstrip() + " D%d" % tool
        out.append(line)
    return "\n".join(out) + ("\n" if str(text).endswith("\n") else "")


def _num(value):
    f = float(value)
    return str(int(f)) if f == int(f) else ("%g" % f)


def _insert_before(line, code, what):
    import re

    pattern = re.compile(r"G0*%s(?![0-9.])" % code[1:], re.IGNORECASE)
    found = pattern.search(line)
    if found is None:
        return line
    return line[: found.start()] + what + line[found.start() :]


def check_comp(lines):
    """Cutter compensation in a posted program, read as a controller would: [problems].
    `lines`: [(line number, [codes], {letter: value})] (manufacture_core.check_gcode's)."""
    problems = []
    on = None
    for line, codes, params in lines:
        motion = [c for c in codes if c in ("G0", "G1", "G2", "G3")]
        xy = "X" in params or "Y" in params
        turn_on = [c for c in codes if c in ("G41", "G42")]
        if turn_on:
            if "D" not in params:
                problems.append(
                    "Line %d turns cutter compensation on (%s) without a D register."
                    % (line, turn_on[0])
                )
            if motion != ["G1"] or not xy:
                problems.append(
                    "Line %d turns cutter compensation on without a straight move (G1) in X or Y."
                    % line
                )
            if on is not None:
                problems.append(
                    "Line %d turns cutter compensation on again before it was turned off (G40)."
                    % line
                )
            on = line
            continue
        if "G40" in codes:
            if on is not None and (motion != ["G1"] or not xy):
                problems.append(
                    "Line %d turns cutter compensation off without a straight move (G1) in X or Y."
                    % line
                )
            on = None
            continue
        if on is None:
            continue
        if "G0" in motion and (xy or "Z" in params):
            problems.append("Line %d moves at rapid speed with cutter compensation on." % line)
        if any(c in ("G73", "G81", "G82", "G83", "G85") for c in codes):
            problems.append("Line %d drills with cutter compensation on." % line)
        if any(c in ("M6", "M2", "M30") for c in codes):
            problems.append(
                "Line %d changes the tool or ends the program with cutter compensation on." % line
            )
            on = None
    if on is not None:
        problems.append("Cutter compensation turned on at line %d is never turned off (G40)." % on)
    return problems
