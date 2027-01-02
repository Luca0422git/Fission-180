# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several traces drawn as one: the two of a differential pair, or a bundle of signals beside each other.

    bundle = pair(design, x, y, layer, reach)        the pad there and its partner's (CLK_P and CLK_N, USB_D+ and USB_D-)
    bundle = Bundle(design, pads, layer)             [(footprint, pad)] of different nets, more or less in a row
    bundle.move(x, y, reach)                         -> Proposal: the traces to there, or into the pads there
    bundle.fix()                                     a click: this far it stays; True when it has arrived
    bundle.change_layer(layer, cross)                a via for each trace, side by side, and on they go on the other layer;
                                                     cross: one via behind the other, so that the two of a pair change places
    bundle.cross_over(x, y, reach)                   into pads that are the other way round: with such vias on the way
    bundle.commit(design)                            the uids of the new traces and vias
    bundle.lengths()                                 {net: nm}; bundle.skew: the longest less the shortest

The bundle is searched as one wide trace along its middle line (route_field.Field: level, upright and 45 degrees, round
what is in the way); its traces are that line moved sideways. From the pads they come together, and they part again, in
short pieces of their own. All that is proposed is looked at exactly before it is called legal."""

import math
import time
from dataclasses import dataclass, field

from . import board_ops, geom, model, place
from .geom import Shape
from .netrules import pair_partner
from .route import RouteError, World, big
from .route_field import Field, legs, tidy
from ..i18n import tr

SWAPPED = tr("The traces would arrive in the other order there: turn that part, or swap the two signals.")
LEADS = (250_000, 500_000, 800_000, 1_200_000, 1_800_000, 2_600_000)  # how far from the pads the traces run together
WAYS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


@dataclass
class Proposal:
    lines: list = field(default_factory=list)  # for each net its points from where it is fixed
    tracks: list = field(default_factory=list)
    middle: list = field(default_factory=list)  # the points of the middle line
    reached: bool = False  # it ends in the pads
    legal: bool = True
    why: str = ""


@dataclass
class _Lead:
    """How the traces come together before some pads."""

    middle: tuple  # where they run side by side
    way: tuple  # the direction out, away from the pads: a unit vector
    order: tuple  # the numbers of the nets, from left to right as seen along `way`
    lines: list  # for each net [pad, ..., its place at `middle`]
    long: float = 0


@dataclass
class _Part:
    """What is done up to the vias of a change of layer, and how it was before (for a step back)."""

    made: Proposal
    vias: list  # one of each net
    layer: str
    fixed: list
    lead: object
    leads: list
    laid: int


def pair(design, x, y, layer=None, reach=0, state=None):
    """The Bundle of the differential pair whose pad is at (x, y)."""
    world = World(design, state)
    layer = layer or world.copper[0]
    fp, pad = _pad_there(world, x, y, layer, reach)
    if pad is None:
        raise RouteError(tr("Start on a pad of a differential pair."))
    partner = pair_partner(pad.net) if pad.net else ""
    if not partner:
        if not pad.net:
            raise RouteError(tr("A pad without a net is not one of a pair: the two signals are named alike but for P and N, or + and -, at the end."))
        raise RouteError(tr("{net} is not one of a pair: the two signals are named alike but for P and N, or + and -, at the end.", net=pad.net))
    other = _nearest(world, partner, place.pad_position(fp, pad), layer, ())
    if other is None:
        raise RouteError(tr("There is no pad of {net} on this layer.", net=partner))
    width, gap, _via = world.rules.pair(pad.net)
    return Bundle(design, [(fp, pad), other], layer, width, gap, world=world)


def _pad_there(world, x, y, layer, reach):
    best, x, y, reach = None, round(x), round(y), round(reach)
    for item in world.items.at(layer, x, y, reach):
        if item.kind == "pad":
            far = geom.distance(item.shape, Shape(((x, y),), 0))
            if best is None or far < best[0]:
                best = far, (item.owner, item.thing)
    return best[1] if best else (None, None)


def _nearest(world, net, spot, layer, but):
    """(footprint, pad): the net's pad on the layer nearest to the spot."""
    best = None
    for fp in world.board.footprints:
        for one in fp.pads:
            if one.net == net and id(one) not in but and layer in board_ops.pad_layers(one, world.copper):
                far = math.dist(place.pad_position(fp, one), spot)
                if best is None or far < best[0]:
                    best = far, (fp, one)
    return best[1] if best else None


def beside(points, by):
    """The line moved sideways (to the right of its way for by > 0, y being down), its corners where the moved pieces
    meet; None where a piece is too short for it."""
    ways = []
    for p, q in zip(points, points[1:]):
        long = math.dist(p, q)
        if not long:
            return None
        ways.append(((q[0] - p[0]) / long, (q[1] - p[1]) / long))
    out = []
    for n, (x, y) in enumerate(points):
        a, b = ways[max(0, n - 1)], ways[min(n, len(ways) - 1)]
        cos = a[0] * b[0] + a[1] * b[1]
        if cos < -0.01:
            return None  # (a corner of more than 90 degrees)
        k = by / (1 + cos)
        out.append((round(x - (a[1] + b[1]) * k), round(y + (a[0] + b[0]) * k)))
    for (p, q), (r, s) in zip(zip(points, points[1:]), zip(out, out[1:])):
        if (q[0] - p[0]) * (s[0] - r[0]) + (q[1] - p[1]) * (s[1] - r[1]) <= 0:
            return None
    return out


class Bundle:
    """See the module's text."""

    def __init__(self, design, pads, layer, width=0, gap=0, state=None, world=None):
        self.design = design
        self.world = world or World(design, state)
        self.layer = layer
        self.pads = list(pads)
        self.nets = [pad.net for _fp, pad in self.pads]
        self.first_layer = layer
        if len(self.pads) < 2:
            raise RouteError(tr("A bundle has two traces or more."))
        if "" in self.nets or len(set(self.nets)) < len(self.nets):
            raise RouteError(tr("Each trace of a bundle is of a net of its own."))
        for fp, pad in self.pads:
            if layer not in board_ops.pad_layers(pad, self.world.copper):
                raise RouteError(tr("Pad {number} of {part} is not on this layer.", number=pad.number, part=fp.reference))
        self.set_sizes(width, gap)

    def set_sizes(self, width=0, gap=0):
        """0: the net classes' own."""
        rules, least = self.world.rules, self.design.rules.track
        if width and width < least:
            raise RouteError(tr("The rules ask for traces of {width} mm or more.", width="%.4g" % (least / 1e6)))
        needed = max(rules.clearance(a, b) for n, a in enumerate(self.nets) for b in self.nets[:n])
        if gap and gap < needed:
            raise RouteError(tr("The rules ask for {gap} mm or more between these.", gap="%.4g" % (needed / 1e6)))
        self.typed = width, gap
        self.width = int(width or max(rules.width(net) for net in self.nets))
        self.gap = int(gap or needed)
        self.step = self.width + self.gap + 2  # from middle to middle (2 nm: what rounding may take away)
        self.via = max(rules.via(net)[0] for net in self.nets), max(rules.via(net)[1] for net in self.nets)
        self.half = (self.step * (len(self.nets) - 1) + self.width) // 2 + 1  # of the whole
        self.clear()

    def clear(self):
        self.fixed = []  # the corners of the middle line that stay
        self.lead = None  # chosen with the first fixed corner
        self.arrived = None  # the lead it ended in
        self.proposal = Proposal()
        self.goal = None
        self.swapped = False  # the pads there are the other way round
        self.layer = self.first_layer
        self.done = []  # _Parts: on the layers before this one
        self.laid = []  # [(layer or None: all, number of its net, Shape, how far others stay from it)] of these
        self._fields, self._leads = {}, None
        self._ends = {}
        self._stops = {}  # {net: [Block]}: what vias were too near to
        self._until, self._stopped = math.inf, None  # (time.monotonic; asked whether to end)

    # ------------------------------------------------------------------------------------------------ what is there
    def _wide_field(self):
        here = self.layer
        if here not in self._fields:
            world, nets = self.world, set(self.nets)

            def blocks(bounds):
                out = {}
                for net in self.nets:
                    for block in world.blocks(here, net, bounds):
                        if block.item.net in nets and block.why == "clearance":
                            continue  # (its own pads and traces: _wrong looks at them exactly)
                        old = out.get(id(block.item))
                        if old is None or old.gap < block.gap:
                            out[id(block.item)] = block
                return list(out.values())

            self._fields[here] = Field(blocks, self.half, self.half + 2)
        return self._fields[here]

    def _wrong(self, lines):
        """What keeps these lines (one for each net) from being right, "" for nothing."""
        shapes = [Shape(line, (self.width + 1) // 2) for line in lines]
        for net, shape in zip(self.nets, shapes):
            for block in self.world.near_shape(shape, self.layer, net):
                return tr("{item} is in the way.", item=big(self._name(block.item)))
        for n, one in enumerate(shapes):
            for m, other in enumerate(shapes[:n]):
                if geom.closer(one, other, self.world.rules.clearance(self.nets[n], self.nets[m])) is not None:
                    return tr("The traces would come too near to each other.")
            if any(m != n and there in (None, self.layer) and geom.closer(one, shape, gap) is not None for there, m, shape, gap in self.laid):
                return tr("The traces would come too near to each other.")
        return ""

    def _name(self, item):
        from .route import Router

        return Router.name_of(item)

    # ------------------------------------------------------------------------------------------------ at the pads
    def leads(self, pads):
        """[_Lead] before a group of pads, one of each net in the nets' order."""
        return self._leads_at([tuple(map(round, place.pad_position(fp, pad))) for fp, pad in pads])

    def _leads_at(self, spots, ways=WAYS):
        """[_Lead] before places, one of each net in the nets' order, the shortest first: the ways in which the traces can
        leave them side by side."""
        far = max(((math.dist(p, q), p, q) for n, p in enumerate(spots) for q in spots[:n]), key=lambda one: one[0])
        out = []
        for way in ways:
            n = math.hypot(*way)
            u = way[0] / n, way[1] / n
            v = -u[1], u[0]  # to the right of it
            if abs((far[1][0] - far[2][0]) * u[0] + (far[1][1] - far[2][1]) * u[1]) > 0.72 * far[0]:
                continue  # (one pad behind the other)
            across = [p[0] * v[0] + p[1] * v[1] for p in spots]
            along = [p[0] * u[0] + p[1] * u[1] for p in spots]
            order = tuple(sorted(range(len(spots)), key=lambda i: across[i]))
            middle = (min(across) + max(across)) / 2
            for lead in LEADS:
                made = self._lead(u, v, spots, across, along, order, middle, lead)
                if made is not None:
                    out.append(made)
                    break
        return sorted(out, key=lambda one: one.long)

    def _lead(self, u, v, spots, across, along, order, middle, lead):
        count, begin = len(order), max(along)
        places = {i: middle + (n - (count - 1) / 2) * self.step for n, i in enumerate(order)}
        most = max(abs(places[i] - across[i]) for i in order)
        end = begin + most + lead
        here = u[0] * end + v[0] * middle, u[1] * end + v[1] * middle
        spot = round(here[0]), round(here[1])

        def at(along_, across_):
            return round(u[0] * along_ + v[0] * across_), round(u[1] * along_ + v[1] * across_)

        for together in (True, False):  # all turn at the same place, or all are there at the same place
            for straight in (0, 200_000, 400_000, 700_000):
                if straight > lead:
                    break
                lines = []
                for i, pad in enumerate(spots):
                    shift = abs(places[i] - across[i])
                    turn = begin + straight if together else end - shift
                    line = [pad, at(turn, across[i]), at(turn + shift, places[i]), at(end, places[i])]
                    lines.append(_plain(line))
                field_ = self._wide_field()
                if not field_.exact([spot]) and not self._wrong(lines):
                    return _Lead(spot, u, order, lines, most + lead)
                if not together:
                    break
        return None

    # ------------------------------------------------------------------------------------------------ the way
    def move(self, x, y, reach=0, quick=False):
        self.goal = (int(x), int(y), int(reach))
        if self._leads is None:
            self._leads = self.leads(self.pads)
        ends, there = [], self._pads_there(x, y, reach)
        if there is not None:
            key = self.layer, *(id(pad) for _fp, pad in there)
            if key not in self._ends:
                self._ends[key] = self.leads(there)
            ends = self._ends[key]
        starts = [self.lead] if self.lead is not None else self._leads
        if not starts:
            self.proposal = Proposal(legal=False, why=tr("There is no room to bring the traces together before these pads: a smaller width or gap may help."))
            return self.proposal
        best, why, swapped = None, "", False
        if there is not None and not ends:
            why = tr("There is no room to bring the traces together before those pads: a smaller width or gap may help.")
        for start in starts:
            if ends:
                for end in ends:
                    if tuple(reversed(end.order)) != start.order:
                        swapped = True
                        continue
                    made = self._between(start, end.middle, end, quick)
                    if made.legal and (best is None or _cost(made) < _cost(best)):
                        best = made
                    why = why or made.why
            else:
                made = self._between(start, (int(x), int(y)), None, quick)
                if made.legal and (best is None or self._worth(made, x, y) < self._worth(best, x, y)):
                    best = made
                why = why or made.why
        if best is None and swapped:
            why = SWAPPED
        self.swapped = best is None and swapped and len(self.nets) == 2
        self.proposal = best or Proposal(legal=False, why=why or tr("There is no way there."))
        return self.proposal

    @staticmethod
    def _worth(made, x, y):
        return _cost(made) + 3 * math.dist(made.middle[-1], (x, y))

    def _pads_there(self, x, y, reach):
        """The pads that the bundle would end in: the one there and, of the other nets, the nearest to it."""
        fp, pad = _pad_there(self.world, x, y, self.layer, reach)
        if pad is None or pad.net not in self.nets or any(pad is one for _f, one in self.pads):
            return None
        spot, taken = place.pad_position(fp, pad), {id(one) for _f, one in self.pads}
        out = []
        for net in self.nets:
            out.append((fp, pad) if net == pad.net else _nearest(self.world, net, spot, self.layer, taken))
        return None if None in out else out

    def _between(self, start, goal, end, quick):
        """From a lead (or the last fixed corner) to a place, or into another lead."""
        field_, stub = self._wide_field(), round(self.step * (len(self.nets) - 1) / 2) + 1000
        middle = list(self.fixed) or [start.middle, _on(start.middle, start.way, stub)]
        at = middle[-1]
        before = at[0] - middle[-2][0], at[1] - middle[-2][1]
        to = _on(end.middle, end.way, stub) if end is not None else goal
        points, reached = [at], True
        if at != to:
            plain = legs(at, to)
            bad = field_.soften(at, to)
            if bad and (end is not None or any(b in bad for b in field_.exact([at]))):
                return Proposal(legal=False, why=tr("{item} is in the way.", item=big(self._name(bad[0].item))))
            points, reached = None, False
            for turned in (False, True):
                plain = legs(at, to, turned)
                if field_.free(plain) and field_.soft_ok(plain) and self._turns(middle, plain, end):
                    points, reached = plain, True
                    break
            if points is None:
                for turned in (False, True):
                    found, arrived = field_.way(at, to, turned, before, 60 if quick else 260)
                    found = field_.pull(found, before, turned, 25 if quick else 90)
                    if field_.soft_ok(found) and (points is None or arrived and not reached) and self._turns(middle, found, end if arrived else None):
                        points, reached = found, arrived
                        if arrived:
                            break
            if points is None or end is not None and not reached:
                return Proposal(legal=False, why=tr("There is no way there for the whole bundle."))
        whole = middle + list(points[1:])
        if end is not None:
            whole = whole + [end.middle]
        return self._made(start, _plain(whole), end if reached else None, reached)

    @staticmethod
    def _turns(middle, points, end):
        """No corner of more than 90 degrees, also where it begins and where it goes into the pads."""
        chain = _plain(list(middle[-2:]) + list(points[1:]) + ([end.middle] if end is not None else []))
        for a, b, c in zip(chain, chain[1:], chain[2:]):
            if (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < -1000 * math.dist(a, b):
                return False
        return True

    def _made(self, start, middle, end, reached):
        count = len(self.nets)
        lines = []
        for i in range(count):
            by = (start.order.index(i) - (count - 1) / 2) * self.step
            line = beside(middle, by)
            if line is None:
                return Proposal(legal=False, why=tr("A piece of the way is too short for the whole bundle."))
            line = start.lines[i][:-1] + line
            if end is not None:
                line = line[:-1] + end.lines[i][::-1]
            lines.append(_plain(line))
        why = self._wrong(lines)
        if why:
            return Proposal(legal=False, why=why)
        tracks = [model.Track(*p, *q, self.width, self.layer, net) for net, line in zip(self.nets, lines) for p, q in zip(line, line[1:])]
        made = Proposal(lines, tracks, middle, end is not None, True)
        made.start, made.end = start, end
        return made

    # ------------------------------------------------------------------------------------------------ another layer
    def _pitch(self):
        """From middle to middle of vias beside each other."""
        size, drill = self.via
        rules, limits, board = self.world.rules, self.design.rules, self.world.board
        gap = max(self.gap if len(self.nets) == 2 else 0, *(rules.clearance(a, b) for n, a in enumerate(self.nets) for b in self.nets[:n]))
        if len(self.nets) == 2:
            gap = max(gap, rules.pair(self.nets[0])[2])
        if not {"front", "back"} <= set(board.tented):  # (their openings in the solder mask do not run into each other)
            gap = max(gap, 2 * board.mask_margin + max(self.world.mask_web, self.world.mask_reach) + 1)
        return max(size + gap, drill + limits.hole_to_hole, self.step) + 2

    def _round(self):
        """How far from the middle of a via the other trace goes by."""
        size, drill = self.via
        gap = max(self.gap, *(self.world.rules.clearance(a, b) for n, a in enumerate(self.nets) for b in self.nets[:n]))
        return max((size + self.width) // 2 + gap, (drill + self.width) // 2 + self.design.rules.hole_clearance, self.step // 2) + 2

    def _crossing(self, w, near, far, side):
        """The _Lead away (along the unit vector w) from two vias of which one, `far`, is behind the other, `near`: (its place,
        number of its net) each. The near one's trace runs on the `side` (1: the right of w), the other's goes round it."""
        (o, i), (behind, j), c, half = near, far, self._round(), self.step / 2
        p = -w[1], w[0]
        apart = math.dist(o, behind)

        def at(a, b):
            return round(o[0] + w[0] * a + p[0] * b * side), round(o[1] + w[1] * a + p[1] * b * side)

        for lead in LEADS:
            end = 1.5 * c - half + lead
            lines = [None, None]
            lines[i] = _plain([o, at(half, half), at(end, half)])
            lines[j] = _plain([behind, at(c - apart, -c), at(0.5 * c, -c), at(1.5 * c - half, -half), at(end, -half)])
            if not self._wide_field().exact([at(end, 0)]) and not self._wrong(lines):
                return _Lead(at(end, 0), w, (j, i) if side > 0 else (i, j), lines, end)
        return None

    def _via_shapes(self, spots):
        """What `laid` has of vias at these places, one of each net."""
        (size, drill), limits = self.via, self.design.rules
        gap = max(self.world.rules.clearance(a, b) for n, a in enumerate(self.nets) for b in self.nets[:n])
        return [(None, n, geom.disc(*spot, size), gap) for n, spot in enumerate(spots)] + [
            (None, n, geom.disc(*spot, drill), limits.hole_clearance) for n, spot in enumerate(spots)]

    def _fits(self, spots):
        """Vias there keep the rules."""
        size, drill = self.via
        holes = [(via.x, via.y) for part in self.done for via in part.vias]
        if any(math.dist(spot, hole) < drill + self.design.rules.hole_to_hole for spot in spots for hole in holes):
            return False
        if not all(self._free(spot, net) for spot, net in zip(spots, self.nets)):
            return False
        return not any(m != n and geom.closer(ring, shape, gap) is not None for _l, n, ring, _g in self._via_shapes(spots) for _there, m, shape, gap in self.laid)

    def _late(self):
        return time.monotonic() > self._until or self._stopped is not None and self._stopped()

    def _free(self, spot, net):
        """World.via_blocks, but what was in the way of the places before this one is asked first: it mostly is again."""
        size, drill = self.via
        ring, known = geom.disc(*spot, size), self._stops.setdefault(net, [])
        for n, block in enumerate(known):
            if geom.closer(ring, block.item.shape, block.gap) is not None:
                known.insert(0, known.pop(n))
                return False
        found = self.world.via_blocks(*spot, size, drill, net)
        known[:0] = [block for block in found if block.why == "clearance"][:1]
        del known[60:]
        return not found

    def _vias(self, x, y, layer, cross, far=3_000_000, tries=90):
        """(the Proposal to the vias, their places, the _Leads on from them) at or near (x, y); None: no room."""
        here, starts = self.layer, [self.lead]
        if self.lead is None:
            starts = sorted(self._leads, key=lambda one: (one is not getattr(self.proposal, "start", None), math.dist(one.middle, (x, y))))[:3]
        if cross:
            wide = max(self._pitch(), math.ceil(1.4143 * self._round()) + 2)
        else:
            wide = self._pitch()
        ring = [(0, 0)] + [(round(k * 250_000 * math.cos(n * math.tau / 16)), round(k * 250_000 * math.sin(n * math.tau / 16))) for k in range(1, far // 250_000 + 1) for n in range(16)]
        for dx, dy in ring:
            found = []
            for start in starts:
                last = self.fixed[-1] if self.fixed else start.middle
                for way in WAYS:
                    n = math.hypot(*way)
                    u = way[0] / n, way[1] / n
                    if u[0] * (x + dx - last[0]) + u[1] * (y + dy - last[1]) < 0.3 * math.dist((x + dx, y + dy), last):
                        continue  # (not turning back into them)
                    for side in (1, -1) if cross else (0,):
                        got = self._vias_at(x + dx, y + dy, way, start, side, wide, layer)
                        if got is None:
                            continue
                        tries -= 1
                        if got[0].legal:
                            found.append(got)
                        if tries <= 0:
                            break
            if found:
                return min(found, key=lambda one: _cost(one[0]))
            if tries <= 0 or self._late():
                break
        self.layer = here
        return None

    def _vias_at(self, x, y, way, start, side, wide, layer):
        """The same for vias just there, reached along `way`. None: they do not fit; a Proposal that is not legal: no way there."""
        u = way[0] / math.hypot(*way), way[1] / math.hypot(*way)
        count, here, laid = len(self.nets), self.layer, len(self.laid)
        spots = [None] * count
        if side:  # one behind the other: the trace on this side takes the first
            i = start.order[1 if side > 0 else 0]
            j = 1 - i
            spots[i], spots[j] = _on((x, y), u, -wide / 2), _on((x, y), u, wide / 2)
        else:
            for n, i in enumerate(start.order):
                spots[i] = _on((x, y), (-u[1], u[0]), (n - (count - 1) / 2) * wide)
        if not self._fits(spots):
            return None
        back = -u[0], -u[1]
        try:
            self.laid += self._via_shapes(spots)
            if side:
                end = self._crossing(back, (spots[i], i), (spots[j], j), -side)
            else:
                end = next(iter(self._leads_at(spots, [(-way[0], -way[1])])), None)
            if end is None:
                return None
            self.layer = layer
            exits = self._leads_at(spots)
            if side:
                exits = [one for one in [self._crossing(u, (spots[j], j), (spots[i], i), side)] if one is not None] + exits
            self.layer = here
            if not exits:
                return None
            made = self._between(start, end.middle, end, True)
            return made, spots, exits
        finally:
            self.layer = here
            del self.laid[laid:]

    def change_layer(self, layer=None, cross=False, at=None):
        """What is proposed stays; each trace gets a via at its end (or near it), and all go on on `layer` (None: the next one)."""
        copper = self.world.copper
        if len(copper) < 2:
            raise RouteError(tr("The board has one copper layer."))
        if cross and len(self.nets) != 2:
            raise RouteError(tr("Only the two traces of a pair can cross at their vias."))
        if layer is None:
            layer = copper[(copper.index(self.layer) + 1) % len(copper)]
        board_ops.need_layer(self.design.board, layer, copper=True)
        if layer == self.layer:
            return layer
        if at is None and not cross and not self.fixed and not self.done and not self.proposal.legal and all(layer in board_ops.pad_layers(pad, copper) for _fp, pad in self.pads):
            goal, self.first_layer = self.goal, layer  # (nothing drawn yet, and the pads have copper there)
            self.clear()
            if goal:
                self.move(*goal)
            return layer
        if self._leads is None:
            self._leads = self.leads(self.pads)
        if at is None:
            made = self.proposal
            at = made.middle[-1] if made.legal and made.middle and not made.reached else self.goal[:2] if self.goal else self.fixed[-1] if self.fixed else None
        found = self._vias(*map(int, at), layer, cross) if at is not None and (self.lead or self._leads) else None
        if found is None:
            raise RouteError(tr("There is no room for the vias here."))
        made, spots, exits = found
        (size, drill), laid = self.via, len(self.laid)
        vias = [model.Via(*spot, size, drill, [copper[0], copper[-1]], "through", net) for spot, net in zip(spots, self.nets)]
        self.done.append(_Part(made, vias, self.layer, self.fixed, self.lead, self._leads, laid))
        gap = max(self.world.rules.clearance(a, b) for n, a in enumerate(self.nets) for b in self.nets[:n])
        self.laid += [(self.layer, n, Shape(line, (self.width + 1) // 2), gap) for n, line in enumerate(made.lines)] + self._via_shapes(spots)
        self.layer, self.fixed, self.lead, self.arrived, self._leads = layer, [], None, None, exits
        self.proposal = Proposal()
        if self.goal:
            self.move(*self.goal, quick=True)
        return layer

    def cross_over(self, x, y, reach=0, seconds=6, stopped=None):
        """Into the pads at (x, y) that are the other way round: a via each, one behind the other, on the way there, and where
        the pads are not on that layer another two. The Proposal; RouteError where there is no room. stopped(): asked often."""
        there = self._pads_there(x, y, reach)
        if there is None or len(self.nets) != 2:
            raise RouteError(SWAPPED)
        spots = [place.pad_position(fp, pad) for fp, pad in there]
        to = sum(p[0] for p in spots) / 2, sum(p[1] for p in spots) / 2
        if self._leads is None:
            self._leads = self.leads(self.pads)
        if self.lead is None and not self._leads:
            raise RouteError(self.move(x, y, reach).why)
        begin = self.fixed[-1] if self.fixed else (self.lead or self._leads[0]).middle
        home, copper, parts = self.layer, self.world.copper, len(self.done)
        others = sorted((one for one in copper if one != home), key=lambda one: one not in (copper[0], copper[-1]))

        def on(part):
            return round(begin[0] + (to[0] - begin[0]) * part), round(begin[1] + (to[1] - begin[1]) * part)

        self.goal, self._until, self._stopped = None, time.monotonic() + seconds, stopped
        for layer in others:
            ends_there = all(layer in board_ops.pad_layers(pad, copper) for _fp, pad in there)
            for first, second in ((0.5, None), (0.3, None), (0.7, None)) if ends_there else ((0.33, 0.67), (0.25, 0.5), (0.5, 0.75), (0.15, 0.85)):
                if self._late():
                    break
                try:
                    self.change_layer(layer, True, on(first))
                    if second is not None:
                        self.change_layer(home, False, on(second))
                    if self.move(x, y, reach).reached:
                        self._until, self._stopped = math.inf, None
                        return self.proposal
                except RouteError:
                    pass
                self.goal = None
                while len(self.done) > parts:
                    self._undo_part()
        self._until, self._stopped = math.inf, None
        self.move(x, y, reach)
        raise RouteError(tr("The traces would arrive in the other order there, and there is no room for vias to cross them: turn that part, or swap the two signals."))

    def _undo_part(self):
        part = self.done.pop()
        del self.laid[part.laid:]
        self.layer, self.fixed, self.lead, self._leads = part.layer, part.fixed, part.lead, part.leads
        self.arrived, self.proposal = None, Proposal()

    # ------------------------------------------------------------------------------------------------ clicks
    def fix(self):
        """The proposal's corners stay. True: the bundle has arrived in the pads."""
        made = self.proposal
        if not made.legal or len(made.middle) < 2:
            return False
        self.lead, self.fixed = made.start, list(made.middle)
        self.arrived = made.end
        return made.reached

    def back(self):
        """A corner back, or the vias. False: there is nothing."""
        if not self.fixed and not self.done:
            return False
        if self.fixed:
            self.fixed = self.fixed[:-1]
            if len(self.fixed) < 2:
                self.fixed, self.lead = [], None
        else:
            self._undo_part()
        self.arrived = None
        if self.goal:
            self.move(*self.goal)
        return True

    def kept(self):
        """The Proposal of what is fixed on this layer; None for nothing."""
        return self._made(self.lead, _plain(self.fixed), self.arrived, True) if self.lead is not None else None

    def lengths(self):
        """{net: nm} of the traces over all layers."""
        whole = [part.made.lines for part in self.done] + ([self.proposal.lines] if self.proposal.lines else [])
        return {net: sum(math.dist(p, q) for lines in whole for p, q in zip(lines[n], lines[n][1:])) for n, net in enumerate(self.nets)}

    def pieces(self):
        """The traces and vias on the layers before this one."""
        return [one for part in self.done for one in part.made.tracks + part.vias]

    @property
    def skew(self):
        long = list(self.lengths().values())
        return max(long) - min(long)

    def commit(self, design=None):
        """What is fixed goes on the board."""
        made, design = self.kept(), design or self.design
        things = self.pieces() + (made.tracks if made is not None and made.legal else [])
        if not things:
            return []
        design.board.tracks += [one for one in things if isinstance(one, model.Track)]
        design.board.vias += [one for one in things if isinstance(one, model.Via)]
        for net in self.nets:
            board_ops.add_net(design, net)
        board_ops.stale(design)
        self.clear()
        return [one.uid for one in things]


def _on(spot, way, far):
    return round(spot[0] + way[0] * far), round(spot[1] + way[1] * far)


def _plain(points):
    return [tuple(p) for p in tidy([tuple(p) for p in points])]


def _cost(made):
    """The longest of its traces, and the skew on top."""
    long = [sum(math.dist(p, q) for p, q in zip(line, line[1:])) for line in made.lines]
    return 2 * max(long) - min(long)
