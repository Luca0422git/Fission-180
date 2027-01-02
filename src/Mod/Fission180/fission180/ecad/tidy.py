# SPDX-License-Identifier: LGPL-2.1-or-later
"""Small work on what is routed: corners cut or rounded, needless joints taken out, traces cut through, a via beside every pad.

    miter(design, x, y, size, rounded=False)  the corner of two traces nearest to (x, y) -> the uids of the traces there
    optimize(design, uids=None)              pieces that go straight on become one -> how many pieces are gone
    cut(design, a, b, gap=0, layers=None)    every trace that the line a - b crosses in two, `gap` apart -> the uids concerned
    fanout(design, pads)                     a short trace and a via for each pad -> Fanned
    spare_fanouts(design, nets)              vias of a fanout that lead nowhere go away again -> Spare

Each gives a BoardError with a sentence where it cannot. Lengths in nm, y down."""

import math
from collections import Counter
from dataclasses import dataclass, field

from . import board_ops, connect, geom, place
from . import model as m
from .board_ops import BoardError
from .geom import Shape
from .route import World
from ..i18n import tjoin, tr, trn

ALL_ROUND = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def _ends(track):
    return (track.x1, track.y1), (track.x2, track.y2)


def _joints(design):
    """{(x, y, layer): [Track]} of the ends of all traces, and the places where a via or a pad sits on one."""
    board, there, held = design.board, {}, set()
    for one in board.tracks:
        for p in _ends(one):
            there.setdefault((*p, one.layer), []).append(one)
    for via in board.vias:
        held |= {(via.x, via.y, layer) for layer in place.via_layers(via, board.copper)}
    for fp in board.footprints:
        for pad in fp.pads:
            x, y = map(round, place.pad_position(fp, pad))
            held |= {(x, y, layer) for layer in board_ops.pad_layers(pad, board.copper)}
    return there, held


def corners(design, x, y, reach):
    """[(how far, (x, y, layer), [the two traces])] of the corners that can be cut, the nearest first."""
    there, held = _joints(design)
    out = []
    for spot, tracks in there.items():
        far = math.dist(spot[:2], (x, y))
        if far <= reach and len(tracks) == 2 and spot not in held and tracks[0] is not tracks[1]:
            one, two = tracks
            if not (one.mid or two.mid) and one.net == two.net and one.width == two.width and _bend(spot, one, two):
                out.append((far, spot, tracks))
    return sorted(out, key=lambda c: c[0])


def _away(spot, track):
    """The other end of the trace, and the way there: (ux, uy, length)."""
    a, b = _ends(track)
    end = b if a == tuple(spot[:2]) else a
    length = math.dist(end, spot[:2])
    return end, (end[0] - spot[0]) / (length or 1), (end[1] - spot[1]) / (length or 1), length


def _bend(spot, one, two):
    """Do they meet at an angle (not straight on, and not back over each other)?"""
    _e, ax, ay, la = _away(spot, one)
    _e, bx, by, lb = _away(spot, two)
    return la > 0 and lb > 0 and abs(ax * by - ay * bx) > 1e-3


def miter(design, x, y, size, rounded=False, reach=500_000):
    if size <= 0:
        raise BoardError(tr("The size of the corner is more than 0."))
    found = corners(design, x, y, reach)
    if not found:
        raise BoardError(tr("There is no corner of a trace there. Click where two straight pieces of the same width meet."))
    _far, spot, (one, two) = found[0]
    board_ops._unlocked([("track", one), ("track", two)])
    _ea, ax, ay, la = _away(spot, one)
    _eb, bx, by, lb = _away(spot, two)
    if size >= min(la, lb):
        raise BoardError(tr("The corner is too large: the shorter piece there is only {length} mm long.", length="%.3g" % (min(la, lb) / 1e6)))
    p = round(spot[0] + ax * size), round(spot[1] + ay * size)
    q = round(spot[0] + bx * size), round(spot[1] + by * size)
    new = one.copy(fresh=True)
    new.x1, new.y1, new.x2, new.y2 = *p, *q
    if rounded:
        # A circle that touches both: its middle is on the line that halves the corner.
        half = math.acos(max(-1.0, min(1.0, ax * bx + ay * by))) / 2
        radius, far = size * math.tan(half), size / math.cos(half)
        mx, my = ax + bx, ay + by
        n = math.hypot(mx, my)
        new.mid = [round(spot[0] + mx / n * (far - radius)), round(spot[1] + my / n * (far - radius))]
        if board_ops.arc_circle(p, new.mid, q) is None:
            new.mid = None
    shape = Shape(board_ops.track_points(new, 1000), new.width // 2)
    near = World(design).near_shape(shape, new.layer, new.net, (one.uid, two.uid))
    if near:
        raise BoardError(tr("The new corner would be too near to something else. Take a smaller one."))
    for track, to in ((one, p), (two, q)):
        if (track.x1, track.y1) == spot[:2]:
            track.x1, track.y1 = to
        else:
            track.x2, track.y2 = to
    those = design.board.tracks
    those.insert(next(i for i, t in enumerate(those) if t is one) + 1, new)
    board_ops.stale(design)
    return [one.uid, new.uid, two.uid]


def optimize(design, uids=None):
    """Two pieces of a trace that go straight on, with nothing else at the joint, become one; pieces without length and
    pieces that lie wholly on another go. Nothing of the copper changes its shape."""
    board, before = design.board, len(design.board.tracks)
    chosen = None if uids is None else {t.uid for k, t in board_ops.named(design, uids) if k == "track"}
    if chosen is not None and not chosen:
        raise BoardError(tr("Choose traces first, or nothing for all of them."))

    def may(track):
        return not track.locked and not track.mid and (chosen is None or track.uid in chosen)

    there, held = _joints(design)
    gone, alike = set(), {}
    for one in board.tracks:
        if not may(one):
            continue
        a, b = _ends(one)
        key = (*sorted((a, b)), one.layer, one.width, one.net)
        if a == b and (len(there[(*a, one.layer)]) > 2 or (*a, one.layer) in held) or a != b and key in alike:
            gone.add(id(one))
        alike.setdefault(key, one)
    for tracks in there.values():
        tracks[:] = [t for t in tracks if id(t) not in gone]
    for spot in list(there):
        tracks = there[spot]
        if spot in held or len(tracks) != 2 or tracks[0] is tracks[1]:
            continue
        one, two = tracks
        if not (may(one) and may(two)) or (one.width, one.net, one.mask) != (two.width, two.net, two.mask):
            continue
        a, b = _away(spot, one)[0], _away(spot, two)[0]
        # Exactly straight: the copper stays where it was to the nanometre.
        if (a[0] - spot[0]) * (b[1] - spot[1]) != (a[1] - spot[1]) * (b[0] - spot[0]):
            continue
        if (a[0] - spot[0]) * (b[0] - spot[0]) + (a[1] - spot[1]) * (b[1] - spot[1]) >= 0:
            continue
        one.x1, one.y1, one.x2, one.y2 = *a, *b
        gone.add(id(two))
        there[spot] = []
        far = there[(*b, one.layer)]
        far[:] = [one if t is two else t for t in far]
    if gone:
        board.tracks[:] = [t for t in board.tracks if id(t) not in gone]
        board_ops.stale(design)
    return before - len(board.tracks)


@dataclass
class Fanned:
    uids: list = field(default_factory=list)  # the new traces and vias
    done: list = field(default_factory=list)  # "U1.3"
    left: list = field(default_factory=list)  # pads with no room for a via
    joined: list = field(default_factory=list)  # pads that have a via already
    alone: list = field(default_factory=list)  # pads whose net has no other pad: a via would lead nowhere

    def words(self):
        out = [trn("{n} pad got a via.", "{n} pads got a via.", len(self.done)) if self.done else tr("No pad got a via.")]
        if self.joined:
            out.append(trn("{n} pad had one already.", "{n} pads had one already.", len(self.joined)))
        if self.alone:
            out.append(trn("{n} pad is joined to nothing else on the schematic: no via.", "{n} pads are joined to nothing else on the schematic: no via.", len(self.alone)))
        if self.left:
            out.append(trn("No room for {n} pad: {names}.", "No room for {n} pads: {names}.", len(self.left), names=board_ops._and(self.left)))
        words = tjoin(" ", out)
        return m.Fact(words) if self.done and not self.left else words


def _crossings(track, a, b):
    """How far along the trace the line a - b crosses its middle, in nm from its start."""
    (x1, y1), (x2, y2) = _ends(track)
    dx, dy = b[0] - a[0], b[1] - a[1]
    turned = board_ops.arc_sweep((x1, y1), track.mid, (x2, y2)) if track.mid else None
    if turned is None:
        ex, ey = x2 - x1, y2 - y1
        across = ex * dy - ey * dx
        if not across:
            return []
        t = ((a[0] - x1) * dy - (a[1] - y1) * dx) / across
        u = ((a[0] - x1) * ey - (a[1] - y1) * ex) / across
        return [t * math.hypot(ex, ey)] if 0 <= t <= 1 and 0 <= u <= 1 else []
    cx, cy, r, start, sweep = turned
    fx, fy, long = a[0] - cx, a[1] - cy, dx * dx + dy * dy
    half, rest = (fx * dx + fy * dy) / long, (fx * fx + fy * fy - r * r) / long
    root = half * half - rest
    if root < 0:
        return []
    out = set()
    for u in (-half - math.sqrt(root), -half + math.sqrt(root)):
        if 0 <= u <= 1:
            part = (math.atan2(fy + u * dy, fx + u * dx) - start) % math.tau
            part = part if sweep > 0 else math.tau - part
            if part <= abs(sweep):
                out.add(part * r)
    return sorted(out)


def _along(track, far):
    """The place on the trace's middle `far` nm from its start."""
    a, b = _ends(track)
    turned = board_ops.arc_sweep(a, track.mid, b) if track.mid else None
    if turned is None:
        t = far / (math.dist(a, b) or 1)
        return round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t)
    cx, cy, r, start, sweep = turned
    angle = start + math.copysign(far / r, sweep)
    return round(cx + r * math.cos(angle)), round(cy + r * math.sin(angle))


def cut(design, a, b, gap=0, layers=None):
    """A trace cut without a gap stays joined: it is two pieces that can go their own ways. With a gap an airwire shows what is
    open. Pieces under a micrometre are not made. `layers`: only traces on these."""
    if gap < 0:
        raise BoardError(tr("The gap is 0 or more."))
    if tuple(a) == tuple(b):
        raise BoardError(tr("Draw the line across a trace."))
    small, found = 1_000, []
    for one in design.board.tracks:
        if layers is None or one.layer in layers:
            long = board_ops.track_length(one)
            places = [far for far in _crossings(one, a, b) if gap or small < far < long - small]
            if places:
                found.append((one, long, places))
    if not found:
        raise BoardError(tr("The line crosses no trace."))
    board_ops._unlocked([("track", one) for one, _long, _places in found], "cut")
    uids, instead = [], {}
    for one, long, places in found:
        ends = [0] + [end for far in places for end in (max(0, far - gap / 2), min(long, far + gap / 2))] + [long]
        kept = []
        for begin, end in zip(ends[::2], ends[1::2]):
            if end - begin <= small:
                continue
            piece = one.copy(fresh=bool(kept))
            p = _ends(one)[0] if begin == 0 else _along(one, begin)
            q = _ends(one)[1] if end == long else _along(one, end)
            piece.x1, piece.y1, piece.x2, piece.y2 = *p, *q
            piece.mid = list(_along(one, (begin + end) / 2)) if one.mid else None
            kept.append(piece)
        instead[id(one)] = kept
        uids += [one.uid] + [piece.uid for piece in kept[1:]]
    design.board.tracks[:] = [piece for one in design.board.tracks for piece in instead.get(id(one), [one])]
    board_ops.stale(design)
    return uids


def pads_of(design, uids=None, net=None):
    """[(footprint, pad)] on one outer layer with a net: of the chosen parts, or of the net."""
    out = []
    parts = design.board.footprints if uids is None else [t for k, t in board_ops.named(design, uids) if k == "footprint"]
    for fp in parts:
        for pad in fp.pads:
            layers = board_ops.pad_layers(pad, design.board.copper)
            if pad.net and len(layers) == 1 and (net is None or pad.net == net):
                out.append((fp, pad))
    return out


def fanout(design, pads, far=2_500_000, progress=None):
    """`pads`: pads_of(...). A via goes to the nearest free place, away from the part's middle where there is a choice.
    Pads whose copper reaches a via or a hole already are left as they are. progress(0..1) True: stop there."""
    if len(design.board.copper) < 2:
        raise BoardError(tr("The board has one copper layer: a via would lead nowhere."))
    if not pads:
        raise BoardError(tr("There is no surface pad with a net there."))
    world, out = World(design), Fanned()
    wires = connect.Connections(design.board, world.items)
    count = Counter(pad.net for fp in design.board.footprints for pad in fp.pads)
    joined = set()
    for net in {pad.net for _fp, pad in pads}:
        for keys in wires.groups(net):
            pieces = [wires.pieces[key] for key in keys]
            if any(p.kind == "via" or p.kind == "pad" and len(board_ops.pad_layers(p.thing, world.copper)) > 1 for p in pieces):
                joined |= {id(p.thing) for p in pieces}
    for n, (fp, pad) in enumerate(pads):
        if progress is not None and progress(n / len(pads)):
            break
        name = "%s.%s" % (fp.reference or fp.name, pad.number)
        if id(pad) in joined:
            out.joined.append(name)
            continue
        if count[pad.net] < 2:
            out.alone.append(name)
            continue
        made = _one(world, fp, pad, far)
        if made is None:
            out.left.append(name)
            continue
        out.done.append(name)
        out.uids += made
    if out.uids:
        board_ops.stale(design)
    return out


def _one(world, fp, pad, far):
    design = world.design
    layer = board_ops.pad_layers(pad, world.copper)[0]
    x, y = map(round, place.pad_position(fp, pad))
    cls = board_ops.class_of(design, pad.net)
    x1, y1, x2, y2 = board_ops.pad_box(fp, pad)
    width = min(cls.track, int(min(x2 - x1, y2 - y1)))
    size, drill = cls.via, cls.via_drill
    boxes = [board_ops.pad_box(fp, one) for one in fp.pads]
    mx = (min(b[0] for b in boxes) + max(b[2] for b in boxes)) / 2
    my = (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2
    outward = x - mx, y - my
    tries = []
    for dx, dy in ALL_ROUND:
        n = math.hypot(dx, dy)
        toward = (dx * outward[0] + dy * outward[1]) / (n * (math.hypot(*outward) or 1))
        reach = min((x2 - x1) / 2 / abs(dx) if dx else math.inf, (y2 - y1) / 2 / abs(dy) if dy else math.inf)
        first = int(reach + (size / 2 + 50_000) / n)
        for k in range(first, first + int(far / n), 100_000):
            tries.append((k * n - 300_000 * toward, k * n, x + dx * k, y + dy * k))
    for _rank, _long, vx, vy in sorted(tries):
        ring = geom.disc(vx, vy, size)
        if any(item.kind == "pad" and geom.touches(item.shape, ring) for one in world.copper for item in world.items.near(one, ring.bounds)):
            continue  # (no via in a pad, not in one of its own net either)
        if world.via_blocks(vx, vy, size, drill, pad.net):
            continue
        if world.near_shape(Shape([(x, y), (vx, vy)], width // 2), layer, pad.net):
            continue
        made = board_ops.add_track(design, [(x, y), (vx, vy)], layer, width, pad.net)
        made += board_ops.add_via(design, vx, vy, pad.net, size, drill)
        world.items.update(design.board.tracks[-1])
        world.items.update(design.board.vias[-1])
        return made
    return None


@dataclass
class Spare:
    """What of a fanout nothing uses: `vias`: their uids; `tracks`: {uid: None: the trace goes too, or (x1, y1, x2, y2): so far
    it stays}."""

    vias: list = field(default_factory=list)
    tracks: dict = field(default_factory=dict)

    def apply(self, design):
        """Takes it away. What is not there any more is passed over."""
        board, vias = design.board, set(self.vias)
        board.vias[:] = [via for via in board.vias if via.uid not in vias]
        for track in board.tracks:
            if self.tracks.get(track.uid):
                track.x1, track.y1, track.x2, track.y2 = self.tracks[track.uid]
        board.tracks[:] = [track for track in board.tracks if self.tracks.get(track.uid, True)]
        board_ops.stale(design)


def spare_fanouts(design, nets):
    """After other traces have joined the pads of a fanout: its vias of these nets with copper on one layer only, and as much
    of their traces as nothing else uses, go away. What looks otherwise than a fanout's own (one straight trace from the
    middle of a surface pad to the via), or holds something together, stays; so does the via of a pad that is still alone."""
    board, out = design.board, Spare()
    nets = {net for net in nets if net}
    wires = connect.Connections(board)
    pieces = {id(piece.thing): piece for piece in wires.pieces.values()}
    clusters = {id(wires.pieces[key].thing): keys for net in nets for keys in wires.groups(net) for key in keys}
    pads, ends = {}, {}
    for fp in board.footprints:
        for pad in fp.pads:
            layers = board_ops.pad_layers(pad, board.copper)
            if pad.net in nets and len(layers) == 1:
                pads[(*map(round, place.pad_position(fp, pad)), layers[0], pad.net)] = pad
    for track in board.tracks:
        for p in _ends(track):
            ends.setdefault((*p, track.layer, track.net), []).append(track)
    found = {}
    for via in board.vias:
        if via.net in nets and not via.locked and id(via) in pieces and id(via) in clusters:
            tracks = _spare(wires, pieces[id(via)], pads, ends, clusters[id(via)])
            if tracks is not None:
                part = found.setdefault(via.net, Spare())
                part.vias.append(via.uid)
                part.tracks.update(tracks)
    for net, part in found.items():
        trial = design.copy()
        part.apply(trial)
        if len(connect.Connections(trial.board).airwires(net)) <= len(wires.airwires(net)):  # (else one of them does hold something: they stay)
            out.vias += part.vias
            out.tracks.update(part.tracks)
    if out.vias:
        out.apply(design)
    return out


def _spare(wires, piece, pads, ends, cluster):
    """What becomes of the fanout's trace ({}: it stays) when its via goes; None: the via stays."""
    via = piece.thing
    layers = {item.layer for key in wires.touching[piece.key] for item in wires.pieces[key].items for mine in piece.items
              if mine.layer == item.layer and connect.meets(mine.shape, item.shape)}  # fmt: skip
    if len(layers) != 1:
        return None
    layer, at = layers.pop(), (via.x, via.y)
    here = ends.get((*at, layer, via.net), ())
    stubs = [(track, begin) for track in here for begin in _ends(track) if not track.mid and not track.locked and begin != at and (*begin, layer, via.net) in pads]
    if len(stubs) != 1:
        return None
    stub, begin = stubs[0]
    own = {id(pads[(*begin, layer, via.net)]), id(stub), id(via)}
    if all(id(wires.pieces[key].thing) in own for key in cluster):
        return None  # (the pad is still open: its via is a place to go on from)
    if len(here) > 1:
        return {}  # (another trace goes on from there)
    best, long = None, math.dist(begin, at)
    for spot in ends:
        if spot[2:] == (layer, via.net) and spot[:2] != at and spot[:2] != begin:
            far = math.dist(begin, spot[:2])
            if abs(far + math.dist(spot[:2], at) - long) <= 2 and (best is None or far > best[0]):
                best = far, spot[:2]
    return {stub.uid: (*begin, *best[1]) if best else None}
