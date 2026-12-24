# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several traces drawn as one: the two of a differential pair, or a bundle of signals beside each other.

    bundle = pair(design, x, y, layer, reach)        the pad there and its partner's (CLK_P and CLK_N, USB_D+ and USB_D-)
    bundle = Bundle(design, pads, layer)             [(footprint, pad)] of different nets, more or less in a row
    bundle.move(x, y, reach)                         -> Proposal: the traces to there, or into the pads there
    bundle.fix()                                     a click: this far it stays; True when it has arrived
    bundle.commit(design)                            the uids of the new traces
    bundle.lengths()                                 {net: nm}; bundle.skew: the longest less the shortest

The bundle is searched as one wide trace along its middle line (route_field.Field: level, upright and 45 degrees, round
what is in the way); its traces are that line moved sideways. From the pads they come together, and they part again, in
short pieces of their own. All that is proposed is looked at exactly before it is called legal. One layer, no vias."""

import math
from dataclasses import dataclass, field

from . import board_ops, geom, model, place
from .geom import Shape
from .netrules import pair_partner
from .route import RouteError, World
from .route_field import Field, legs, tidy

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


def pair(design, x, y, layer=None, reach=0, state=None):
    """The Bundle of the differential pair whose pad is at (x, y)."""
    world = World(design, state)
    layer = layer or world.copper[0]
    fp, pad = _pad_there(world, x, y, layer, reach)
    if pad is None:
        raise RouteError("Start on a pad of a differential pair.")
    partner = pair_partner(pad.net) if pad.net else ""
    if not partner:
        raise RouteError("%s is not one of a pair: the two signals are named alike but for P and N, or + and -, at the end." % (pad.net or "A pad without a net"))
    other = _nearest(world, partner, place.pad_position(fp, pad), layer, ())
    if other is None:
        raise RouteError("There is no pad of %s on this layer." % partner)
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
        if len(self.pads) < 2:
            raise RouteError("A bundle has two traces or more.")
        if "" in self.nets or len(set(self.nets)) < len(self.nets):
            raise RouteError("Each trace of a bundle is of a net of its own.")
        for fp, pad in self.pads:
            if layer not in board_ops.pad_layers(pad, self.world.copper):
                raise RouteError("Pad %s of %s is not on this layer." % (pad.number, fp.reference))
        self.set_sizes(width, gap)

    def set_sizes(self, width=0, gap=0):
        """0: the net classes' own."""
        rules, least = self.world.rules, self.design.rules.track
        if width and width < least:
            raise RouteError("The rules ask for traces of %.4g mm or more." % (least / 1e6))
        needed = max(rules.clearance(a, b) for n, a in enumerate(self.nets) for b in self.nets[:n])
        if gap and gap < needed:
            raise RouteError("The rules ask for %.4g mm or more between these." % (needed / 1e6))
        self.typed = width, gap
        self.width = int(width or max(rules.width(net) for net in self.nets))
        self.gap = int(gap or needed)
        self.step = self.width + self.gap + 2  # from middle to middle (2 nm: what rounding may take away)
        self.half = (self.step * (len(self.nets) - 1) + self.width) // 2 + 1  # of the whole
        self.clear()

    def clear(self):
        self.fixed = []  # the corners of the middle line that stay
        self.lead = None  # chosen with the first fixed corner
        self.arrived = None  # the lead it ended in
        self.proposal = Proposal()
        self.goal = None
        self._field = self._leads = None
        self._ends = {}

    # ------------------------------------------------------------------------------------------------ what is there
    def _wide_field(self):
        if self._field is None:
            world, nets = self.world, set(self.nets)

            def blocks(bounds):
                out = {}
                for net in self.nets:
                    for block in world.blocks(self.layer, net, bounds):
                        if block.item.net in nets and block.why == "clearance":
                            continue  # (its own pads and traces: _wrong looks at them exactly)
                        old = out.get(id(block.item))
                        if old is None or old.gap < block.gap:
                            out[id(block.item)] = block
                return list(out.values())

            self._field = Field(blocks, self.half, self.half + 2)
        return self._field

    def _wrong(self, lines):
        """What keeps these lines (one for each net) from being right, "" for nothing."""
        shapes = [Shape(line, (self.width + 1) // 2) for line in lines]
        for net, shape in zip(self.nets, shapes):
            for block in self.world.near_shape(shape, self.layer, net):
                return "%s is in the way." % _big(self._name(block.item))
        for n, one in enumerate(shapes):
            for m, other in enumerate(shapes[:n]):
                if geom.closer(one, other, self.world.rules.clearance(self.nets[n], self.nets[m])) is not None:
                    return "The traces would come too near to each other."
        return ""

    def _name(self, item):
        from .route import Router

        return Router.name_of(item)

    # ------------------------------------------------------------------------------------------------ at the pads
    def leads(self, pads):
        """[_Lead] before a group of pads, one of each net in the nets' order, the shortest first: the ways in which the
        traces can leave them side by side."""
        spots = [tuple(map(round, place.pad_position(fp, pad))) for fp, pad in pads]
        far = max(((math.dist(p, q), p, q) for n, p in enumerate(spots) for q in spots[:n]), key=lambda one: one[0])
        out = []
        for way in WAYS:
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
            key = tuple(id(pad) for _fp, pad in there)
            if key not in self._ends:
                self._ends[key] = self.leads(there)
            ends = self._ends[key]
        starts = [self.lead] if self.lead is not None else self._leads
        if not starts:
            self.proposal = Proposal(legal=False, why="There is no room to bring the traces together before these pads: a smaller width or gap may help.")
            return self.proposal
        best, why, swapped = None, "", False
        if there is not None and not ends:
            why = "There is no room to bring the traces together before those pads: a smaller width or gap may help."
        for start in starts:
            if ends:
                for end in ends:
                    if tuple(reversed(end.order)) != start.order:
                        swapped = True
                        continue
                    made = self._between(start, end.middle, end, quick)
                    if made.legal and (best is None or _long(made) < _long(best)):
                        best = made
                    why = why or made.why
            else:
                made = self._between(start, (int(x), int(y)), None, quick)
                if made.legal and (best is None or self._worth(made, x, y) < self._worth(best, x, y)):
                    best = made
                why = why or made.why
        if best is None and swapped:
            why = "The traces would arrive in the other order there: turn that part, or swap the two signals."
        self.proposal = best or Proposal(legal=False, why=why or "There is no way there.")
        return self.proposal

    @staticmethod
    def _worth(made, x, y):
        return _long(made) + 3 * math.dist(made.middle[-1], (x, y))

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
                return Proposal(legal=False, why="%s is in the way." % _big(self._name(bad[0].item)))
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
                return Proposal(legal=False, why="There is no way there for the whole bundle.")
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
                return Proposal(legal=False, why="A piece of the way is too short for the whole bundle.")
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
        """A corner back. False: there is none."""
        if not self.fixed:
            return False
        self.fixed = self.fixed[:-1]
        if len(self.fixed) < 2:
            self.fixed, self.lead = [], None
        self.arrived = None
        if self.goal:
            self.move(*self.goal)
        return True

    def kept(self):
        """The Proposal of what is fixed; None for nothing."""
        return self._made(self.lead, _plain(self.fixed), self.arrived, True) if self.lead is not None else None

    def lengths(self):
        lines = self.proposal.lines or [[] for _net in self.nets]
        return {net: sum(math.dist(p, q) for p, q in zip(line, line[1:])) for net, line in zip(self.nets, lines)}

    @property
    def skew(self):
        long = list(self.lengths().values())
        return max(long) - min(long)

    def commit(self, design=None):
        """What is fixed goes on the board."""
        made, design = self.kept(), design or self.design
        if made is None or not made.legal:
            return []
        design.board.tracks += made.tracks
        for net in self.nets:
            board_ops.add_net(design, net)
        board_ops.stale(design)
        self.clear()
        return [one.uid for one in made.tracks]


def _on(spot, way, far):
    return round(spot[0] + way[0] * far), round(spot[1] + way[1] * far)


def _plain(points):
    return [tuple(p) for p in tidy([tuple(p) for p in points])]


def _long(made):
    return sum(math.dist(p, q) for p, q in zip(made.middle, made.middle[1:]))


def _big(text):
    return text[:1].upper() + text[1:]
