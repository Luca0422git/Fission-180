# SPDX-License-Identifier: LGPL-2.1-or-later
"""The board's edge as closed loops with their true curves: what is drawn on Edge.Cuts, on the board and in its
footprints, put end to end; and the holes drilled through the board.

    found = loops(board)            [Loop]: the outer edges and the cut-outs, each knows its depth
    holes(board)                    [Drill]: pads' and vias' holes
    problem(board)                  "" or a sentence: no outline, a gap at ...

A Loop's `pieces` follow each other exactly (an end is the next one's start, gaps up to `tolerance` closed):
("line", a, b), ("arc", a, on it, b), ("curve", 4 points), or one ("circle", centre, a point on it). Points are nm, y down."""

import math
from dataclasses import dataclass, field

from . import board_ops, geom, place
from ..i18n import tr

EDGE = "Edge.Cuts"
TOLERANCE = 10_000  # nm: ends this near are one corner (KiCad's own drawings are off by a few nm)


@dataclass
class Loop:
    pieces: list = field(default_factory=list)
    uids: list = field(default_factory=list)
    closed: bool = True
    depth: int = 0  # 0: an outer edge, 1: a cut-out, 2: a board inside a cut-out...
    ring: list = field(default_factory=list)  # as straight pieces, for measuring


@dataclass
class Drill:
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0
    angle: float = 0.0
    plated: bool = True
    via: bool = False


def pieces_of(graphic, matrix=None):
    """A drawn thing as pieces, brought onto the board by `matrix` (place.footprint_matrix)."""
    pts = [tuple(p) for p in graphic.points]
    kind = graphic.kind
    out = []
    if kind == "line" and len(pts) == 2:
        out = [("line", pts[0], pts[1])]
    elif kind == "polyline":
        out = [("line", a, b) for a, b in zip(pts, pts[1:])]
    elif kind == "poly" and len(pts) > 2:
        out = [("line", a, b) for a, b in zip(pts, pts[1:] + pts[:1])]
    elif kind == "arc" and len(pts) == 3:
        out = [("arc",) + tuple(pts)]
    elif kind == "circle" and len(pts) == 2:
        out = [("circle",) + tuple(pts)]
    elif kind == "curve" and len(pts) == 4:
        out = [("curve",) + tuple(pts)]
    elif kind == "rect" and len(pts) == 2 and pts[0][0] != pts[1][0] and pts[0][1] != pts[1][1]:
        short = min(abs(pts[0][0] - pts[1][0]), abs(pts[0][1] - pts[1][1]))
        out = board_ops.rectangle(*pts[0], *pts[1], min(graphic.radius, short // 2))
    if matrix is not None:
        out = [(one[0],) + tuple(place.apply(matrix, *p) for p in one[1:]) for one in out]
    return [one for one in out if one[0] == "circle" or one[1] != one[-1] or one[0] == "curve"]


def _drawn(board):
    """[(uid, piece)] of everything on Edge.Cuts."""
    found = []
    for one in board.graphics:
        if one.layer == EDGE:
            found += [(one.uid, piece) for piece in pieces_of(one)]
    for fp in board.footprints:
        inside = [one for one in fp.graphics if one.layer == EDGE]
        if inside:
            matrix = place.footprint_matrix(fp)
            for one in inside:
                found += [(one.uid, piece) for piece in pieces_of(one, matrix)]
    return found


def _near(a, b, tolerance):
    return abs(a[0] - b[0]) <= tolerance and abs(a[1] - b[1]) <= tolerance


def points(piece, error=5_000):
    """A piece as a chain of points."""
    kind, pts = piece[0], list(piece[1:])
    if kind == "arc":
        return board_ops.arc_points(*pts, error)
    if kind == "curve":
        return [board_ops.bezier(pts, k / 32) for k in range(33)]
    if kind == "circle":
        (cx, cy), (px, py) = pts
        radius = math.hypot(px - cx, py - cy)
        count = max(24, min(360, math.ceil(math.pi / math.acos(max(0.0, 1 - error / radius)))) if radius > error else 24)
        first = math.atan2(py - cy, px - cx)
        return [(round(cx + radius * math.cos(first + 2 * math.pi * k / count)), round(cy + radius * math.sin(first + 2 * math.pi * k / count)))
                for k in range(count)] + [(px, py)]  # fmt: skip
    return pts


def _turned(piece):
    return (piece[0],) + tuple(reversed(piece[1:]))


def loops(board, tolerance=TOLERANCE):
    """Every loop on Edge.Cuts, the closed ones first (outer edges, then what is in them), then open chains."""
    waiting, found = [], []
    for uid, piece in _drawn(board):
        if piece[0] == "circle":
            found.append(Loop([piece], [uid], True, 0, points(piece)))
        else:
            waiting.append((uid, piece))
    ends = {}  # a grid of the free ends: (cell) -> the pieces that have one there
    size = max(1, tolerance) * 4

    def cells(p):
        x, y = p[0] // size, p[1] // size
        return [(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]

    for n, (_uid, piece) in enumerate(waiting):
        for p in {piece[1], piece[-1]}:
            ends.setdefault((p[0] // size, p[1] // size), []).append(n)
    used = set()

    def after(p):
        """The nearest free piece with an end at p, turned to start there."""
        best = None
        for cell in cells(p):
            for n in ends.get(cell, ()):
                if n in used:
                    continue
                piece = waiting[n][1]
                for one in (piece, _turned(piece)):
                    if _near(one[1], p, tolerance):
                        off = math.hypot(one[1][0] - p[0], one[1][1] - p[1])
                        if best is None or off < best[0]:
                            best = (off, n, one)
        return best

    for n, (uid, piece) in enumerate(waiting):
        if n in used:
            continue
        used.add(n)
        chain, uids = [piece], [uid]
        for _side in (0, 1):
            while not (_near(chain[-1][-1], chain[0][1], tolerance) and (len(chain) > 1 or piece[0] == "curve")):
                more = after(chain[-1][-1])
                if more is None:
                    break
                used.add(more[1])
                chain.append((more[2][0], chain[-1][-1]) + tuple(more[2][2:]))  # (starts exactly where the last one ends)
                uids.append(waiting[more[1]][0])
            else:
                break
            chain, uids = [_turned(one) for one in reversed(chain)], uids[::-1]  # (open there: on at the other end)
        closed = _near(chain[-1][-1], chain[0][1], tolerance) and (len(chain) > 1 or piece[0] == "curve")
        if closed:
            chain[-1] = chain[-1][:-1] + (chain[0][1],)
        ring = [p for one in chain for p in points(one)[:-1]] + [chain[-1][-1]]
        found.append(Loop(chain, uids, closed, 0, ring))
    whole = [one for one in found if one.closed]
    whole.sort(key=lambda one: -abs(board_ops.area(one.ring)))
    for n, one in enumerate(whole):
        one.depth = sum(1 for other in whole[:n] if board_ops.inside(other.ring, *_inner(one)))
    return whole + [one for one in found if not one.closed]


def box(loop):
    """(x1, y1, x2, y2) of a loop, the outermost points of its curves included."""
    xs, ys = [p[0] for p in loop.ring], [p[1] for p in loop.ring]
    for piece in loop.pieces:
        if piece[0] == "circle":
            (cx, cy), p = piece[1:]
            r = round(math.dist((cx, cy), p))
            xs += [cx - r, cx + r]
            ys += [cy - r, cy + r]
        elif piece[0] == "arc":
            found = geom.arc_center(*piece[1:])
            if found is None:
                continue
            cx, cy, r = found
            first, sweep = geom.arc_sweep(*piece[1:])
            for n in range(4):
                at = (n * math.pi / 2 - first) % (2 * math.pi) if sweep > 0 else -((first - n * math.pi / 2) % (2 * math.pi))
                if abs(at) <= abs(sweep):
                    xs.append(round(cx + r * math.cos(n * math.pi / 2)))
                    ys.append(round(cy + r * math.sin(n * math.pi / 2)))
    return min(xs), min(ys), max(xs), max(ys)


def _inner(loop):
    """A point just inside a closed loop (a corner may lie on another loop's edge)."""
    ring = loop.ring
    a, b = max(zip(ring, ring[1:]), key=lambda e: math.dist(*e))
    mx, my, long = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, math.dist(a, b) or 1
    nx, ny = -(b[1] - a[1]) / long, (b[0] - a[0]) / long
    step = min(1000.0, long / 10)
    for side in (1, -1):
        p = (mx + side * nx * step, my + side * ny * step)
        if board_ops.inside(ring, *p):
            return p
    return a


def problem(board):
    """Why there is no board to cut out, as a sentence; "" when there is one."""
    found = loops(board)
    gaps = [one for one in found if not one.closed]
    if gaps:
        a, b = gaps[0].pieces[0][1], gaps[0].pieces[-1][-1]
        return tr("The board's outline is open between {start} and {end}.", start=_spot(a), end=_spot(b))
    if not found:
        return tr("The board has no outline yet: draw it on the layer Edge.Cuts (Board Shape).")
    return ""


def _spot(p):
    return "(%.4g, %.4g) mm" % (p[0] / 1e6, p[1] / 1e6)


def holes(board, vias=True):
    """The holes through the board, of pads and of vias from side to side."""
    found = []
    for fp in board.footprints:
        for pad in fp.pads:
            if pad.drill > 0:
                x, y = place.pad_position(fp, pad)
                found.append(Drill(x, y, pad.drill, pad.drill_height or pad.drill, (fp.angle + pad.angle) % 360, pad.kind != "npth"))
    if vias:
        for one in board.vias:
            if one.kind == "through" and one.drill > 0:
                found.append(Drill(one.x, one.y, one.drill, one.drill, 0.0, True, True))
    return found
