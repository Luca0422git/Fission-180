# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE: toolpaths beside a drawn curve, open or closed: 2D Contour along an open sketch
line, Trace with Sideways Compensation, 2D Chamfer on sketch curves. FreeCAD's CAM follows such
curves with the tool's middle only. No FreeCAD, no Qt (numpy; unit tested).

A curve is a list of manufacture_leads.Move (straight pieces and arcs) at height 0. beside() puts
the tool next to it: every piece moved sideways, round an outside corner on an arc, and where the
curve comes closer than the tool's radius (an inside corner, a narrow bend) the path is cut short
to where the tool still fits, so nothing over the curve is ever cut."""

import math

try:
    import numpy as np
except Exception:  # pragma: no cover (FreeCAD ships numpy)
    np = None

from .manufacture_leads import EPS, Move, _len, _sub, read, write
from .manufacture_vcarve import distances

FINE = 1e-4  # mm the path may come closer to the curve than asked
JOINED = 1e-3  # mm between the ends of two pieces that count as one


def turned_back(moves):
    """The same curve the other way."""
    other = {"G2": "G3", "G3": "G2"}
    return [
        Move(other.get(m.cmd, m.cmd), m.end, m.start, m.centre, m.feed) for m in reversed(moves)
    ]


def is_closed(moves):
    return _len(_sub(moves[0].start, moves[-1].end)) < JOINED


def area(moves):
    """What a closed curve goes round (more than 0: anticlockwise)."""
    points = [p for m in moves for p in m.points(0.2)]
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))


def _moved(m, off):
    """A piece moved `off` to its left (less than 0: right); None when nothing is left of it."""
    a, b = m.tangent(), m.tangent(at_end=True)
    if m.centre is None or m.cmd == "G1":
        start = (m.start[0] - a[1] * off, m.start[1] + a[0] * off, 0.0)
        end = (m.end[0] - a[1] * off, m.end[1] + a[0] * off, 0.0)
        return Move("G1", start, end)
    radius = m.radius()
    new = radius - off if m.cmd == "G3" else radius + off  # (left of an anticlockwise arc: inwards)
    if new <= 1e-4:
        return None
    start = (m.start[0] - a[1] * off, m.start[1] + a[0] * off, 0.0)
    end = (m.end[0] - b[1] * off, m.end[1] + b[0] * off, 0.0)
    return Move(m.cmd, start, end, m.centre)


def beside(moves, off, left=True):
    """The runs of the tool's middle `off` mm to the left (or right) of a curve, in its direction:
    [[Move]]. Several where the tool does not fit in between; [] when it fits nowhere."""
    moves = [m for m in moves if m.length() > EPS]
    if not moves:
        return []
    if abs(off) <= EPS:
        return [moves]
    by = off if left else -off
    closed = is_closed(moves)
    pieces = []
    for k, m in enumerate(moves):
        made = _moved(m, by)
        after = moves[(k + 1) % len(moves)] if closed or k + 1 < len(moves) else None
        if made is not None:
            pieces.append(made)
        if after is None:
            continue
        a, b = m.tangent(at_end=True), after.tangent()
        bend = a[0] * b[1] - a[1] * b[0]
        if bend * by < -1e-9 or (abs(bend) <= 1e-9 and a[0] * b[0] + a[1] * b[1] < 0):
            # (an outside corner: round it, as far from it as from the curve)
            c = m.end
            start = (c[0] - a[1] * by, c[1] + a[0] * by, 0.0)
            end = (c[0] - b[1] * by, c[1] + b[0] * by, 0.0)
            if _len(_sub(start, end)) > EPS:
                pieces.append(Move("G2" if by > 0 else "G3", start, end, c[:2]))
    kept = _trimmed(pieces, moves, abs(off))
    runs = []
    for m in kept:
        if runs and _len(_sub(runs[-1][-1].end, m.start)) < JOINED:
            m.start = runs[-1][-1].end
            runs[-1].append(m)
        else:
            runs.append([m])
    if closed and len(runs) > 1 and _len(_sub(runs[-1][-1].end, runs[0][0].start)) < JOINED:
        runs[0] = runs.pop() + runs[0]
    return [run for run in runs if sum(m.length() for m in run) > 0.02 * abs(off)]


def _trimmed(pieces, curve, off):
    """The parts of the pieces that are as far from the whole curve as they should be."""
    starts, ends = [], []
    for m in curve:
        way = _fine(m)
        starts += [p[:2] for p in way[:-1]]
        ends += [p[:2] for p in way[1:]]
    starts, ends = np.array(starts, dtype=float), np.array(ends, dtype=float)

    def clear(spots):
        return distances([p[:2] for p in spots], starts, ends) >= off - 5.0 * FINE

    out = []
    for m in pieces:
        n = max(2, int(math.ceil(m.length() / max(0.05, off / 40.0))))
        ok = clear([m.point_at(k / float(n)) for k in range(n + 1)])
        begin = 0.0 if ok[0] else None
        for k in range(1, n + 1):
            if ok[k] == ok[k - 1]:
                continue
            low, high = (k - 1) / float(n), k / float(n)
            for _try in range(20):
                mid = (low + high) / 2.0
                if bool(clear([m.point_at(mid)])[0]) == bool(ok[k - 1]):
                    low = mid
                else:
                    high = mid
            if ok[k]:
                begin = high
            else:
                out.append(_part(m, begin, low))
                begin = None
        if begin is not None:
            out.append(_part(m, begin, 1.0))
    return [m for m in out if m is not None]


def _fine(m):
    """Points of a piece, an arc's within FINE of it."""
    if m.centre is None or m.cmd == "G1":
        return [m.start, m.end]
    radius = max(m.radius(), 1e-6)
    turn = 2.0 * math.acos(max(-1.0, 1.0 - min(FINE / radius, 1.0)))
    n = max(2, int(math.ceil(abs(m.sweep()) / max(turn, 1e-3))))
    return [m.point_at(k / float(n)) for k in range(n + 1)]


def _part(m, f0, f1):
    if f1 - f0 < 1e-9:
        return None
    if f0 > 1e-12:
        m = m.split(f0)[1]
    if f1 < 1.0 - 1e-12:
        m = m.split((f1 - f0) / (1.0 - f0))[0]
    return m


def levels(top, bottom, down):
    """The depths of the passes, each at most `down` under the one before."""
    out, z = [], float(top)
    while z - bottom > EPS and len(out) < 10000:
        z = max(float(bottom), z - max(float(down), 0.01))
        if z - bottom < 1e-6:
            z = float(bottom)
        out.append(z)
    return out or [float(bottom)]


def path(spec):
    """The toolpath (G-code, mm/s) along a curve. spec: {"curve": its G-code at height 0, "left":
    the side, "offs": how far from it each round is, "back": the other way along it, "levels":
    the depths, "lift": the height between two passes, "feed", "plunge": mm/s}. "" when the tool
    fits nowhere beside it."""
    curve = [m for m in read(spec["curve"]) if isinstance(m, Move) and m.cmd != "G0"]
    lift = float(spec["lift"])
    out = []
    for z in spec["levels"]:
        for off in spec["offs"]:
            runs = beside(curve, float(off), bool(spec["left"]))
            if spec.get("back"):
                runs = [turned_back(run) for run in reversed(runs)]
            for run in runs:
                start = run[0].start[:2]
                out.append("G0 Z%.6f" % lift)
                out.append("G0 X%.6f Y%.6f" % start)
                out.append(Move("G1", start + (lift,), start + (float(z),), None, spec["plunge"]))
                for m in run:
                    out.append(
                        Move(
                            m.cmd,
                            m.start[:2] + (float(z),),
                            m.end[:2] + (float(z),),
                            m.centre,
                            spec["feed"],
                        )
                    )
                out.append("G0 Z%.6f" % lift)
    return write(out) if out else ""
