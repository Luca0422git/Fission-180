# SPDX-License-Identifier: LGPL-2.1-or-later
"""Routing by hand: the state of one trace being drawn, without a window.

    router = Router(design)                       # looks at the board as it is now
    router.start(x, y, "F.Cu")                    # on a pad, trace, via (its net); RouteError with why
    proposal = router.move(x, y)                  # what the next click would fix: .points, .tracks, .reached, .blocked
    router.fix()                                  # the click: True when the trace has arrived at copper of its net
    router.change_layer("B.Cu")                   # a via where the trace is, and on on the other layer
    router.back()                                 # the last corner again
    uids = router.commit(design)                  # into the design (inside electronics.edit); loops it made go

`mode`: "ignore" (goes through; `.blocked` names what it is too near to), "stop" (ends in front of it), "walk" (goes round
it: the result always keeps the rules). `corner`: "45" (first straight, then at 45 degrees; `swap()`: the other way
round), "90", "free", "arc". "push": traces and vias in the way move aside (shove.py), it goes round the rest; the
Proposal's `moves` tell what else changes ({uid: Track or Via as it would be, None: gone}); commit() does them. What is in the way, and how near a trace may come to it, is World's."""

import math
import time
from dataclasses import dataclass, field

from . import board_ops, geom, items, model, place, shove
from .geom import Shape
from .netrules import NetRules, own_clearance
from .route_field import Block, Field, legs, length, tidy
from ..i18n import Text, tr


class RouteError(board_ops.BoardError):
    """Why it does not go, in words for the person."""


def big(text):
    """The words at the start of a sentence: with a capital letter, their translation too."""
    if isinstance(text, Text):
        return Text(big(text.english), lambda: big(text.shown))
    return text[:1].upper() + text[1:]


@dataclass
class Proposal:
    """`points`: from the last fixed corner on. `blocked`: the Blocks that are in the way (their .item, .gap)."""

    points: list = field(default_factory=list)
    tracks: list = field(default_factory=list)
    blocked: list = field(default_factory=list)
    reached: bool = False  # the end is on copper of the net
    legal: bool = True
    target: object = None  # that copper's Item
    moves: dict = field(default_factory=dict)

    @property
    def end(self):
        return self.points[-1] if self.points else None

    @property
    def length(self):
        return sum(board_ops.track_length(t) for t in self.tracks)


class World:
    """The board as a trace sees it. One for a routing session; update() when something on the board changed."""

    def __init__(self, design, state=None):
        self.design, self.board = design, design.board
        self.items = state or items.Items(design.board)
        self.rules = NetRules(design.rules)
        self.copper = design.board.copper
        limits = design.rules
        own = [own_clearance(pad, fp) or 0 for fp in self.board.footprints for pad in fp.pads]
        self.reach = max([self.rules.biggest(), limits.hole_clearance, limits.edge_clearance, limits.hole_to_hole] + own)
        self._mask_rules()
        self.fences = []  # keep-out areas: (keepout, layers, [Items of their lines], polygon)
        for zone in self.board.zones:
            self._fence(zone)
        for fp in self.board.footprints:
            for zone in fp.zones:
                self._fence(zone)

    def _mask_rules(self):
        """Openings of the solder mask bare what lies in them (drc.on_mask): how near other nets' copper may come, and on
        which layers that can ask for more than the clearance does."""
        board, rules = self.board, self.design.rules
        project = rules.project.get("board", {}).get("design_settings", {}).get("rules", {})
        self.mask_reach = int((project.get("solder_mask_to_copper_clearance") or 0) * 1_000_000)
        self.mask_web = max(0, board.mask_min_width)
        least = min([one.clearance for one in rules.classes if one.clearance > 0] or [rules.clearance])
        least = max(least, rules.clearance)
        self.bared = {}
        for layer, mask in ((self.copper[0], "F.Mask"), (self.copper[-1], "B.Mask")):
            for item in self.items.on(mask):
                copper = self._copper_of(item, layer)
                box = copper and [min(o.bounds[0] for o in copper), min(o.bounds[1] for o in copper), max(o.bounds[2] for o in copper), max(o.bounds[3] for o in copper)]
                over = max(box[0] - item.bounds[0], box[1] - item.bounds[1], item.bounds[2] - box[2], item.bounds[3] - box[3]) if copper else least
                if over + self.mask_reach >= least or own_clearance(item.thing, item.owner) is not None and item.kind == "pad":
                    self.bared[layer] = mask
                    break

    def _copper_of(self, opening, layer):
        return [one for one in self.items.of((opening.owner or opening.thing).uid) if one.layer == layer and one.thing is opening.thing]

    def openings(self, layer, net, bounds, own=()):
        """The Blocks of the mask's openings for copper of `net`: it may not be bared beside another net's."""
        mask, out = self.bared.get(layer), []
        if mask is None:
            return out
        for item in self.items.near(mask, bounds, self.mask_reach):
            if self.mine(item, net, own) or _bare_hole(item):
                continue
            if not item.net and (item.kind == "graphic" or not self._copper_of(item, layer)):
                # An opening alone: it is wrong when it bares two nets, so it counts when another net lies in it already.
                if item.owner is not None and any("allow_soldermask_bridges" in one for one in item.owner.extra):
                    continue
                there = {one.net for one in self.items.near(layer, item.bounds, self.mask_reach)
                         if one.net and one.thing is not item.thing and geom.closer(one.shape, item.shape, self.mask_reach or 1) is not None}
                if net in there or not there:
                    continue
            out.append(Block(item, self.mask_reach, "solder_mask_bridge"))
        return out

    def _via_openings(self, x, y, size, net, layers, own):
        """A via that is not covered has openings of its own: against other openings and other nets' copper."""
        out = []
        for side, layer, mask in (("front", self.copper[0], "F.Mask"), ("back", self.copper[-1], "B.Mask")):
            if layer not in (layers or self.copper) or side in self.board.tented:
                continue
            ring = geom.disc(x, y, size + 2 * self.board.mask_margin)
            for name, reach in ((mask, self.mask_web), (layer, self.mask_reach)):
                for item in self.items.near(name, ring.bounds, reach):
                    if item.kind != "zone" and not self.mine(item, net, own) and not _bare_hole(item) and (item.net or item.kind == "pad"):
                        if geom.closer(ring, item.shape, reach or 1) is not None:
                            out.append(Block(item, reach, "solder_mask_bridge"))
        return out

    def _fence(self, zone):
        if zone.keepout is None:
            return
        for polygon in zone.outline:
            if not polygon or len(polygon[0]) < 3:
                continue
            lines = [items.Item(zone.uid, "", "keepout", Shape((p, q)), None, zone, "")
                     for ring in polygon for p, q in zip(ring, list(ring[1:]) + list(ring[:1])) if p != q]
            self.fences.append((zone.keepout, place.expand_layers(zone.layers, self.copper), lines, geom.area(polygon)))

    def gap(self, item, net):
        """How far copper of `net` has to be from a copper Item."""
        own = own_clearance(item.thing, item.owner) if item.kind == "pad" else None
        return self.rules.clearance(net, item.net, own)

    def mine(self, item, net, own):
        """Copper that the trace may touch: of its net, or (without a net) the thing it began on."""
        return (net and item.net == net) or item.uid in own

    def blocks(self, layer, net, bounds, own=()):
        """The Blocks for a trace of `net` on `layer` near the bounds (their boxes within reach of it)."""
        out, limits, reach = [], self.design.rules, self.reach
        for item in self.items.near(layer, bounds, reach):
            if item.kind != "zone" and not self.mine(item, net, own):
                out.append(Block(item, self.gap(item, net)))
        out += self.openings(layer, net, bounds, own)
        for item in self.items.near("holes", bounds, reach):
            if item.kind == "npth" or not self.mine(item, net, own):
                out.append(Block(item, limits.hole_clearance, "hole_clearance"))
        for item in self.items.near("Edge.Cuts", bounds, reach):
            out.append(Block(item, limits.edge_clearance, "copper_edge_clearance"))
        x1, y1, x2, y2 = bounds
        for keepout, layers, lines, _area in self.fences:
            if keepout.get("tracks") and layer in layers:
                for item in lines:
                    a, b, c, d = item.shape.bounds
                    if a <= x2 and c >= x1 and b <= y2 and d >= y1:
                        out.append(Block(item, 0, "keepout"))
        return out

    def near_shape(self, shape, layer, net, own=()):
        """The Blocks that a shape of copper on the layer is truly too near to."""
        return [b for b in self.blocks(layer, net, shape.bounds, own) if geom.closer(shape, b.item.shape, b.gap) is not None]

    def via_blocks(self, x, y, size, drill, net, layers=None, own=()):
        """What a via there would be too near to."""
        ring, hole, limits, out = geom.disc(x, y, size), geom.disc(x, y, drill), self.design.rules, []
        for layer in layers or self.copper:
            for block in self.near_shape(ring, layer, net, own):
                if block.why != "keepout" and all(block.item is not one.item for one in out):
                    out.append(block)
        out += [b for b in self._via_openings(x, y, size, net, layers, own) if all(b.item is not one.item for one in out)]
        for item in self.items.near("holes", hole.bounds, limits.hole_to_hole):
            if geom.closer(hole, item.shape, limits.hole_to_hole) is not None and all(item is not o.item for o in out):
                out.append(Block(item, limits.hole_to_hole, "hole_to_hole"))
        for item in {id(i): i for layer in layers or self.copper for i in self.items.near(layer, hole.bounds, limits.hole_clearance)
                     }.values():
            if item.kind != "zone" and not self.mine(item, net, own) and all(item is not o.item for o in out):
                if geom.closer(hole, item.shape, limits.hole_clearance) is not None:
                    out.append(Block(item, limits.hole_clearance, "hole_clearance"))
        for keepout, there, lines, area in self.fences:
            if keepout.get("vias") and set(there) & set(layers or self.copper) and geom.touches(ring, area):
                out.append(Block(lines[0], 0, "keepout"))
        return out

    def via_place(self, x, y, size, drill, net, layers=None, own=(), far=2_000_000, also=None):
        """(x, y) or the nearest place within `far` where a via keeps the rules (and `also(x, y)` agrees); None."""
        def good(px, py):
            return not self.via_blocks(px, py, size, drill, net, layers, own) and (also is None or also(px, py))

        if good(x, y):
            return x, y
        step = 100_000
        for ring in range(1, far // step + 1):
            r = ring * step
            count = min(32, 8 * ring)
            for n in range(count):
                a = math.tau * n / count
                spot = round(x + r * math.cos(a)), round(y + r * math.sin(a))
                if good(*spot):
                    return spot
        return None

    def copper_at(self, x, y, layer=None, reach=0):
        """The Item of copper that a click there means: a pad before a via before a trace, the active layer first."""
        order = {"pad": 0, "via": 1, "track": 2, "arc": 2}
        x, y, reach = int(x), int(y), int(reach)
        best = None
        for one in ([layer] if layer else []) + [n for n in self.copper if n != layer]:
            for item in self.items.at(one, x, y, reach):
                if item.kind in order:
                    far = max(0.0, geom.distance(item.shape, Shape(((x, y),), 0)))
                    key = far > 0, one != layer, order[item.kind], far
                    if best is None or key < best[0]:
                        best = key, item
            if best and not best[0][0]:
                break
        return best[1] if best else None

    def layers_of(self, item):
        thing = item.thing
        if isinstance(thing, model.Via):
            return place.via_layers(thing, self.copper)
        if isinstance(thing, model.Pad):
            return board_ops.pad_layers(thing, self.copper)
        return [item.layer]


def _bare_hole(item):
    """A hole without copper round it: solder does not stick to it."""
    if item.kind not in ("pad", "npth"):
        return False
    pad = item.thing
    return pad.kind == "npth" and pad.width <= pad.drill and pad.height <= (pad.drill_height or pad.drill)


def spot_of(item, x, y):
    """Where a trace joins an Item: a pad's or via's middle, a trace's nearest end or place."""
    thing = item.thing
    if isinstance(thing, model.Via):
        return thing.x, thing.y
    if isinstance(thing, model.Pad):
        matrix = place.pad_matrix(item.owner, thing)
        middle = place.apply(matrix, 0, 0)
        if (thing.offset_x or thing.offset_y) and not thing.drill:
            middle = place.apply(matrix, thing.offset_x, thing.offset_y)
        return middle
    if isinstance(thing, model.Track):
        for end in ((thing.x1, thing.y1), (thing.x2, thing.y2)):
            if math.dist(end, (x, y)) <= max(thing.width / 2, 50_000):
                return end
        return tuple(board_ops.nearest_on_track(thing, x, y))
    return x, y


class Router:
    MODES = {"ignore": "_ignore", "stop": "_stop", "walk": "_walk", "push": "_push"}
    CORNERS = ("45", "90", "free", "arc")

    def __init__(self, design, mode="walk", corner="45", state=None, loops=True):
        self.design = design
        self.world = World(design, state)
        self._there = self.world.items  # (world.items: with what was pushed aside where it is now)
        self._known = {}  # shove.Shover's
        self.moved = {}  # what fixed pieces have pushed aside
        self.mode, self.corner, self.loops = mode, corner, loops
        self.turned = False  # first at 45 degrees (or upright), then straight
        self.typed_width = self.typed_via = self.typed_drill = 0  # what the person typed; 0: the net class's
        self.clear()

    def clear(self):
        """Nothing is being routed."""
        self.net, self.layer, self.first, self.at, self.width = "", "", None, None, 0
        self.pieces = []  # Tracks and Vias that are fixed
        self._steps = []  # how many pieces, where and on which layer before each click
        self.begun_on = None
        self.proposal = Proposal()
        self.goal = None
        self.moved = {}
        self._see()
        self._field, self.quick, self._reach = None, False, 0

    def _see(self):
        self.world.items = shove.View(self._there, self.moved) if self.moved else self._there
        self._field = None

    @property
    def active(self):
        return self.at is not None

    # ------------------------------------------------------------------------------------------------ what it is like
    def _sizes(self):
        self.width = self.typed_width or self.world.rules.width(self.net)
        size, drill = self.world.rules.via(self.net)
        self.via_size, self.via_drill = self.typed_via or size, self.typed_drill or drill
        if self.via_drill >= self.via_size:
            self.via_drill = self.via_size // 2
        self._field = None

    def set_width(self, width):
        """0: the net class's again."""
        if width < 0:
            raise RouteError(tr("A trace's width is more than 0."))
        least = self.design.rules.track
        if width and width < least:
            raise RouteError(tr("The rules ask for traces of {width} mm or more.", width="%.4g" % (least / 1e6)))
        self.typed_width = int(width)
        if self.active:
            self._sizes()
            self._again()

    def set_via(self, size=0, drill=0):
        if size and drill and drill >= size:
            raise RouteError(tr("A via's hole is smaller than the via."))
        self.typed_via, self.typed_drill = int(size), int(drill)
        if self.active:
            self._sizes()

    def set_mode(self, mode):
        if mode not in self.MODES:
            raise RouteError(tr("There is no obstacle mode {mode}.", mode=mode))
        self.mode = mode
        self._again()

    def set_corner(self, corner):
        if corner not in self.CORNERS:
            raise RouteError(tr("There is no corner style {corner}.", corner=corner))
        self.corner = corner
        self._again()

    def swap(self):
        """The corner on the other side."""
        self.turned = not self.turned
        self._again()

    def _again(self):
        if self.active and self.goal:
            self.move(*self.goal, self._reach)

    def settle(self):
        """The full look, where the last move was a quick one. -> the proposal"""
        if self.quick and self.active and self.goal:
            self.move(*self.goal, self._reach)
        return self.proposal

    def field_now(self):
        if self._field is None:
            world, layer, net, own = self.world, self.layer, self.net, self._own()
            half = (self.width + 1) // 2
            self._field = Field(lambda bounds: world.blocks(layer, net, bounds, own), half, half + 2)
        return self._field

    def _own(self):
        return (self.begun_on.uid,) if self.begun_on is not None else ()

    # ------------------------------------------------------------------------------------------------- the steps
    def start(self, x, y, layer=None, reach=0, net=None):
        """Begins on the copper there; without any only when `net` is given (a loose trace of it)."""
        layer = layer or self.world.copper[0]
        board_ops.need_layer(self.design.board, layer, copper=True)
        self.clear()
        item = self.world.copper_at(x, y, layer, reach)
        if item is None and net is None:
            raise RouteError(tr("Start on a pad, a trace, a via or an airwire."))
        if item is not None:
            on = self.world.layers_of(item)
            if not on:
                raise RouteError(tr("This pad has no copper."))
            self.layer = layer if layer in on else on[0]
            self.net, self.begun_on = item.net, item
            self.at = spot_of(item, x, y)
        else:
            self.layer, self.net, self.at = layer, net, (int(x), int(y))
        self.first = self.at
        self._sizes()
        self.goal = self.at
        self.proposal = Proposal([self.at])
        return self.at

    def snapped(self, x, y, reach=0):
        """(the place a trace to (x, y) goes to, the Item of its net there or None)."""
        x, y, reach = int(x), int(y), int(reach)
        best = None
        for item in self.world.items.at(self.layer, x, y, reach):
            if item.kind not in ("pad", "via", "track", "arc") or not self.world.mine(item, self.net, ()):
                continue
            if not self.net or (self.begun_on is not None and item.uid == self.begun_on.uid and item.kind == "pad"):
                continue
            key = {"pad": 0, "via": 1}.get(item.kind, 2), geom.distance(item.shape, Shape(((x, y),), 0))
            if best is None or key < best[0]:
                best = key, item
        if best is None:
            return (int(x), int(y)), None
        spot = spot_of(best[1], x, y)
        if spot == self.at:
            return (int(x), int(y)), None
        return spot, best[1]

    def move(self, x, y, reach=0, quick=False):
        """The trace to (x, y), or to the copper of its net within `reach` of there. `quick`: while the pointer moves, a
        short look for the way round; the exact one when it stands still (and before fix())."""
        if not self.active:
            return self.proposal
        self.quick = quick
        self.goal, self._reach = (int(x), int(y)), reach
        goal, target = self.snapped(x, y, reach)
        made = getattr(self, self.MODES[self.mode])(goal)
        if not made.tracks:
            made.tracks = self._as_tracks(made)
        made.target = target if target is not None and made.points and made.end == goal else None
        made.reached = made.target is not None and made.legal
        self.proposal = made
        return made

    def _as_tracks(self, made):
        arc = getattr(made, "arc", None)
        out = []
        for n, (p, q) in enumerate(zip(made.points, made.points[1:])):
            if p != q:
                mid = list(arc[1]) if arc and arc[0] == n else None
                out.append(model.Track(*p, *q, self.width, self.layer, self.net, mid))
        return out

    def _before(self):
        """The direction the trace comes from at the last fixed corner."""
        for one in reversed(self.pieces):
            if isinstance(one, model.Track):
                return (one.x2 - one.x1, one.y2 - one.y1) if one.layer == self.layer and not one.mid else None
            return None
        return None

    def _line(self, goal):
        """(points, None or (which piece, a point on its arc)) in the corner style, whatever is in the way."""
        (x1, y1), (x2, y2) = self.at, goal
        if self.corner == "free" or self.at == goal:
            return tidy([self.at, goal]), None
        if self.corner == "90":
            corner = (x1, y2) if self.turned else (x2, y1)
            return tidy([self.at, corner, goal]), None
        if self.corner == "arc":
            r = min(abs(x2 - x1), abs(y2 - y1))
            if not r:
                return [self.at, goal], None
            wide = abs(x2 - x1) > abs(y2 - y1)
            sx, sy = (1 if x2 > x1 else -1), (1 if y2 > y1 else -1)
            k = r - round(r * math.sqrt(0.5))
            if self.turned:  # the arc first, then straight
                end = (x1 + sx * r, y1 + sy * r)
                mid = (x1 + sx * k, y1 + sy * (r - k)) if wide else (x1 + sx * (r - k), y1 + sy * k)
                points = [self.at, end, goal]
                return (points if end != goal else points[:2]), (0, mid)
            begin = (x2 - sx * r, y2 - sy * r)
            mid = (x2 - sx * k, y2 - sy * (r - k)) if wide else (x2 - sx * (r - k), y2 - sy * k)
            return ([self.at, begin, goal], (1, mid)) if begin != self.at else ([self.at, goal], (0, mid))
        return tidy(legs(self.at, goal, self.turned)), None

    def _chain(self, points, arc):
        if arc is None:
            return points
        n, mid = arc
        return points[: n + 1] + geom.arc_points(points[n], mid, points[n + 1], self.design.rules.max_error)[1:-1] + points[n + 1 :]

    def _ignore(self, goal):
        points, arc = self._line(goal)
        made = Proposal(points, blocked=self.field_now().exact(self._chain(points, arc)))
        made.arc, made.legal = arc, not made.blocked
        return made

    def _stop(self, goal):
        points, arc = self._line(goal)
        f = self.field_now()
        chain = self._chain(points, arc)
        bad = f.soften(self.at, goal)
        if bad and f.exact([self.at]):
            return self._stuck(f)
        found = f.hit(chain)
        blocked = [found[2][8]] if found else []
        if found is None and f.soft_ok(chain):
            made = Proposal(points)
            made.arc = arc
            return made
        if arc is not None:
            points = chain
        if found is not None:
            points = tidy(points[: found[0] + 1] + [found[1]])
        if not f.soft_ok(points):  # it runs into what is right beside its start or its end: as far as it goes
            blocked = [b for b in f.exact(points)] or blocked
            points = self._shorter(f, points)
        return Proposal(points, blocked=blocked)

    @staticmethod
    def _shorter(f, points):
        """The first part of the way that keeps the rules (looked at exactly)."""
        low, high, total = 0.0, 1.0, length(points)

        def part(share):
            left, out = share * total, [points[0]]
            for p, q in zip(points, points[1:]):
                long = math.dist(p, q)
                if long >= left:
                    t = left / long if long else 0
                    return tidy(out + [(round(p[0] + t * (q[0] - p[0])), round(p[1] + t * (q[1] - p[1])))])
                out.append(q)
                left -= long
            return tidy(out)

        for _n in range(12):
            middle = (low + high) / 2
            if f.exact(part(middle)):
                high = middle
            else:
                low = middle
        return part(low)

    def _stuck(self, f):
        """Even the start is too near to something: nothing keeps the rules."""
        return Proposal([self.at], blocked=f.exact([self.at]), legal=False)

    def why_not(self):
        """A sentence for a proposal that does not go on, "" when all is well."""
        made = self.proposal
        if made.legal and not made.blocked:
            return ""
        if len(made.points) < 2 and made.blocked:
            block = made.blocked[0]
            return tr("A trace of {width} mm does not fit here: it would be nearer than {gap} mm to {item}. Type a smaller width.",
                      width="%.4g" % (self.width / 1e6), gap="%.4g" % (block.gap / 1e6), item=self.name_of(block.item))
        if not made.blocked:
            return ""
        return tr("{item} is in the way.", item=big(self.name_of(made.blocked[0].item)))

    @staticmethod
    def name_of(item):
        thing = item.thing
        if item.kind == "edge":
            return tr("the board's edge")
        if item.kind == "keepout":
            return tr("a keep-out area")
        if isinstance(thing, model.Pad):
            name = getattr(item.owner, "reference", "")
            if thing.number and name:
                return tr("pad {number} of {part}", number=thing.number, part=name)
            return tr("a hole") if item.kind == "npth" else tr("a pad")
        if item.kind in ("via", "hole"):
            return tr("a via of {net}", net=item.net) if item.net else tr("a via")
        if item.kind in ("track", "arc"):
            return tr("a trace of {net}", net=item.net) if item.net else tr("a trace")
        return tr("copper of {net}", net=item.net) if item.net else tr("copper")

    def _walk(self, goal):
        if self.corner in ("free", "arc"):
            return self._stop(goal)  # (a way round has only level, upright and 45 degree pieces)
        f = self.field_now()
        f.soften(self.at, goal)
        if f.exact([self.at]):
            return self._stuck(f)
        before = self._before()
        plain, _arc = self._line(goal)
        if f.free(plain) and f.soft_ok(plain):
            return Proposal(plain)
        points, blocked = self._round(f, self.at, goal, before)
        if points is None or (points[-1] != goal and f.soft and not self.quick):
            other = self._squeeze(f, goal, before)
            if other is not None:
                points, blocked = other, []
        if points is None:
            return self._stop(goal)
        return Proposal(points, blocked=blocked)

    def _round(self, f, start, goal, before):
        for turned in (self.turned, not self.turned):
            points, reached = f.way(start, goal, turned, before, 60 if self.quick else 260)
            points = f.pull(points, before, turned, 25 if self.quick else 90)
            if f.soft_ok(points) and not (reached is False and len(points) < 2):
                return points, [] if reached else [o[8] for o in f.at(*goal)][:1]
        return None, []

    def _squeeze(self, f, goal, before):
        """The start or the goal lies close beside something: out of there first in one of the eight directions, or
        along the pad where that lies at an odd angle. None when that does not help."""
        eight = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

        def exits(spot):
            out, ways = [], list(eight)
            for item in self.world.items.at(self.layer, *spot):
                if item.kind == "pad" and self.world.mine(item, self.net, self._own()):
                    c, s = place.cos_sin(item.owner.angle + item.thing.angle)
                    if min(abs(c), abs(s), abs(abs(c) - abs(s))) > 1e-6:
                        ways = [(c, -s), (s, c), (-c, s), (-s, -c)] + ways
            if not any(id(o) in f.soft for o in f.at(*spot)):
                return [spot]
            for dx, dy in ways:
                for far in (250_000, 500_000, 1_000_000, 1_500_000, 2_500_000):
                    p = round(spot[0] + dx * far), round(spot[1] + dy * far)
                    if f.exact([spot, p]):
                        break
                    if not f.at(*p):
                        out.append(p)
                        break
            return out

        best = None
        starts, goals = exits(self.at), exits(goal)
        pairs = sorted(((math.dist(self.at, a) + math.dist(a, b) + math.dist(b, goal), a, b) for a in starts for b in goals))
        for _far, a, b in pairs[:6]:
            points, reached = f.way(a, b, self.turned, before)
            if not reached:
                continue
            points = tidy([self.at] + points + [goal])
            if f.exact(points):
                continue
            now = length(points)
            if best is None or now < best[0]:
                best = now, points
        if best is None:
            return None
        return f.pull(best[1], before, self.turned)

    # ---- push and shove
    def _soft_field(self, held=()):
        """What a trace has to go round when the rest gives way."""
        world, layer, net, own, half = self.world, self.layer, self.net, self._own(), (self.width + 1) // 2
        return Field(lambda bounds: [b for b in world.blocks(layer, net, bounds, own) if not shove.can_move(b.item, held)], half, half + 2)

    def _shover(self, seconds=0.6):
        return shove.Shover(self.world, self.pieces, self.quick, seconds, self._known)

    def _push(self, goal):
        """Straight on through traces and vias, which move aside; what cannot move is gone round, and where nothing can
        be moved it is walking round."""
        held, until = set(), time.monotonic() + (0.12 if self.quick else 0.8)
        if self.corner not in ("free", "arc"):
            for _n in range(6 if self.quick else 20):  # (each time one more that cannot give way; the time is the limit)
                usual, self._field = self._field, self._soft_field(held)
                try:
                    made = self._walk(goal)
                finally:
                    self._field = usual
                if len(made.points) < 2 or not made.legal:
                    break
                pusher = self._shover(until - time.monotonic())
                moves = pusher.push(self._as_tracks(made))
                if moves is not None:
                    made.moves = moves
                    return made
                if pusher.failed <= held or time.monotonic() > until:
                    break
                held |= pusher.failed
        return self._walk(goal)

    # ---- clicks
    def _keep(self):
        self._steps.append((len(self.pieces), self.at, self.layer, self.begun_on, dict(self.moved)))

    def fix(self):
        """The proposal becomes part of the trace. -> True: it has arrived (commit() is next)."""
        made = self.settle()
        if not self.active or len(made.points) < 2:
            return False
        self._keep()
        self.pieces += made.tracks
        self.pending_moves(made)
        self.at = made.end
        done = made.reached
        self.proposal = Proposal([self.at])
        return done

    def pending_moves(self, made):
        """(for push and shove) What the proposal moves aside is fixed with it."""
        if made.moves:
            self.moved = dict(self.moved, **made.moves)
            self._see()

    def back(self):
        """Takes the last click back; False when there is none."""
        if not self._steps:
            return False
        count, self.at, layer, self.begun_on, self.moved = self._steps.pop()
        del self.pieces[count:]
        self._see()
        if layer != self.layer:
            self.layer, self._field = layer, None
        self._again()
        return True

    def change_layer(self, layer=None):
        """What is proposed is fixed, a via goes in at its end, and it goes on on `layer` (None: the next one that is
        not this; 2 layers: the other side)."""
        copper = self.world.copper
        if layer is None:
            layer = copper[(copper.index(self.layer) + 1) % len(copper)] if len(copper) > 2 else (
                copper[-1] if self.layer == copper[0] else copper[0])
        board_ops.need_layer(self.design.board, layer, copper=True)
        if layer == self.layer:
            return layer
        if not self.active:
            self.layer, self._field = layer, None
            return layer
        if not self.pieces and len(self.proposal.points) < 2 and self.begun_on is not None \
                and layer in self.world.layers_of(self.begun_on):
            self.layer, self._field = layer, None  # (nothing drawn yet, and the pad has copper there)
            self._again()
            return layer
        self._drop_via()
        self.layer, self._field = layer, None
        self._again()
        return layer

    def _drop_via(self):
        made, steps = self.settle(), len(self._steps)
        end = made.end or self.at
        if made.target is not None and isinstance(made.target.thing, (model.Via, model.Pad)) and made.target.thing.drill \
                and made.reached:
            self.fix()  # there is a hole there already
            return
        if self.mode == "push" and self._push_via(end):
            del self._steps[steps + 1:]
            return
        spot = end
        if self.mode != "ignore":
            f = self.field_now()

            def reached(x, y):
                if (x, y) == end:
                    return True
                f.soften(self.at, (x, y))
                line = legs(self.at, (x, y), self.turned)
                return f.free(line) and f.soft_ok(line) if len(made.points) <= 3 else f.free([made.points[-2], (x, y)])

            spot = self.world.via_place(*end, self.via_size, self.via_drill, self.net, None, self._own(), also=reached)
            if spot is None:
                blocks = self.world.via_blocks(*end, self.via_size, self.via_drill, self.net, None, self._own())
                raise RouteError(tr("There is no room for a via here: {item} is too near.", item=self.name_of(blocks[0].item)))
        if spot != end:
            made = self.move(*spot)
            self.goal = end
            if made.end != spot:
                raise RouteError(tr("There is no room for a via here."))
        self._keep_via(spot)
        del self._steps[steps + 1:]

    def _push_via(self, end):
        """The via goes in at `end` (or near it, where something does not move) and pushes too. False: no room that way."""
        world, copper, own = self.world, self.world.copper, self._own()

        def fits(x, y):
            return not any(not shove.can_move(b.item) for b in world.via_blocks(x, y, self.via_size, self.via_drill, self.net, None, own))

        ring = [(0, 0)] + [(round(r * math.cos(n * math.tau / 16)), round(r * math.sin(n * math.tau / 16)))
                           for r in range(100_000, 1_500_000, 100_000) for n in range(16)]
        spot = next(((end[0] + dx, end[1] + dy) for dx, dy in ring if fits(end[0] + dx, end[1] + dy)), None)
        if spot is None:
            return False
        goal = self.goal
        made = self.move(*spot) if spot != end else self.proposal
        self.goal = goal
        if made.end is None or made.end != spot:
            return False
        via = model.Via(*spot, self.via_size, self.via_drill, [copper[0], copper[-1]], "through", self.net)
        moves = self._shover().push([via] + made.tracks)
        if moves is None:
            return False
        made.moves = moves
        self.proposal = made
        self._keep_via(spot)
        return True

    def _keep_via(self, spot):
        self._keep()
        self.pieces += self.proposal.tracks
        self.pending_moves(self.proposal)
        copper = self.world.copper
        self.pieces.append(model.Via(*spot, self.via_size, self.via_drill, [copper[0], copper[-1]], "through", self.net))
        self.at = spot
        self.proposal = Proposal([spot])

    def end_with_via(self):
        """The trace ends here in a via (to a plane): commit() is next."""
        if self.active:
            self._drop_via()

    # -------------------------------------------------------------------------------------------------- numbers
    @property
    def length(self):
        """Of what is fixed and what is proposed."""
        return sum(board_ops.track_length(t) for t in self.pieces if isinstance(t, model.Track)) + self.proposal.length

    # --------------------------------------------------------------------------------------------- into the design
    def commit(self, design=None, last=False):
        """Puts what is fixed (`last`: the proposal too) into the design; the older way of the net that it makes
        needless goes. -> (uids of what is new, uids of what went)"""
        if last:
            self.fix()
        design = design or self.design
        board, new = design.board, _joined([one.copy() for one in self.pieces])
        moved = list(self.moved)
        if moved:
            _apply_moves(board, dict(self.moved))
        gone = remove_loops(design, new, self.world.copper) if self.loops and new else []
        board.tracks += [one for one in new if isinstance(one, model.Track)]
        board.vias += [one for one in new if isinstance(one, model.Via)]
        if new:
            board_ops.add_net(design, self.net)
            board_ops.stale(design)
        self.clear()
        return [one.uid for one in new] + moved, gone


def _apply_moves(board, moves):
    for those in (board.tracks, board.vias):
        kept = []
        for one in those:
            if one.uid in moves:
                if moves[one.uid] is not None:
                    kept.append(moves.pop(one.uid))
            else:
                kept.append(one)
        those[:] = kept
    for one in moves.values():
        if one is not None:
            (board.tracks if isinstance(one, model.Track) else board.vias).append(one)


def _joined(pieces):
    """Straight pieces that go on in the same direction as one."""
    out = []
    for one in pieces:
        last = out[-1] if out else None
        if isinstance(one, model.Track) and isinstance(last, model.Track) and not one.mid and not last.mid \
                and (last.x2, last.y2, last.layer, last.width) == (one.x1, one.y1, one.layer, one.width) \
                and len(tidy([(last.x1, last.y1), (last.x2, last.y2), (one.x2, one.y2)])) == 2:
            last.x2, last.y2 = one.x2, one.y2
        else:
            out.append(one)
    return out


def remove_loops(design, new, copper):
    """The older traces of the net between the two ends of the new way, when nothing else hangs on them. They are taken
    out of the board (a trace the new way joins in the middle is cut there). -> their uids"""
    board = design.board
    tracks = [one for one in new if isinstance(one, model.Track)]
    if not tracks:
        return []
    net = tracks[0].net
    if not net:
        return []
    ends = [(tracks[0].x1, tracks[0].y1, tracks[0].layer), (tracks[-1].x2, tracks[-1].y2, tracks[-1].layer)]
    if ends[0][:2] == ends[1][:2]:
        return []
    # the net's own graph: places (x, y) of ends, joined over layers by vias and by pads
    old = [one for one in board.tracks if one.net == net]
    vias = [one for one in board.vias if one.net == net]
    pads = [(fp, pad, set(board_ops.pad_layers(pad, copper))) for fp in board.footprints for pad in fp.pads if pad.net == net]
    names = {}

    def node(x, y, layer):
        key = (x, y, layer)
        found = names.get(key)
        if found is None:
            found = None
            for fp, pad, on in pads:
                if layer in on and board_ops.in_pad(fp, pad, x, y):
                    found = ("pad", id(pad))
                    break
            if found is None:
                for via in vias:
                    if math.hypot(via.x - x, via.y - y) <= via.size / 2 and layer in place.via_layers(via, copper):
                        found = ("via", via.uid)
                        break
            names[key] = found = found or key
        return found

    # each trace as edges, cut where another end or an end of the new way lies on it
    spots = {}
    for one in old:
        for x, y in ((one.x1, one.y1), (one.x2, one.y2)):
            spots.setdefault(one.layer, set()).add((x, y))
    for x, y, layer in ends:
        spots.setdefault(layer, set()).add((x, y))
    for via in vias:
        for layer in place.via_layers(via, copper):
            spots.setdefault(layer, set()).add((via.x, via.y))
    for fp, pad, on in pads:  # a trace that runs over a pad is joined to it there
        x, y = place.pad_position(fp, pad)
        for one in old:
            if one.layer in on:
                spot = tuple(board_ops.nearest_on_track(one, x, y))
                if board_ops.in_pad(fp, pad, *spot):
                    spots[one.layer].add(spot)
    graph, pieces = {}, {}
    for one in old:
        cuts = []
        for x, y in spots.get(one.layer, ()):
            if board_ops.to_track(one, x, y) <= max(2, one.width / 2 - 1) and (x, y) not in (
                    (one.x1, one.y1), (one.x2, one.y2)):
                px, py = board_ops.nearest_on_track(one, x, y)
                if (px, py) not in ((one.x1, one.y1), (one.x2, one.y2)):
                    cuts.append((math.hypot(px - one.x1, py - one.y1), (x, y)))
        way = [(one.x1, one.y1)] + [p for _far, p in sorted(cuts)] + [(one.x2, one.y2)]
        for n, (p, q) in enumerate(zip(way, way[1:])):
            a, b = node(*p, one.layer), node(*q, one.layer)
            if a != b:
                key = (one.uid, n)
                pieces[key] = (one, p, q, len(way) - 1)
                graph.setdefault(a, []).append((b, key))
                graph.setdefault(b, []).append((a, key))
    a, b = node(*ends[0]), node(*ends[1])
    if a == b or a not in graph or b not in graph:
        return []
    # the old way between the two, only over places where nothing else hangs
    came, work = {a: None}, [a]
    while work and b not in came:
        here = work.pop(0)
        if here != a and (here[0] == "pad" or len(graph[here]) != 2):
            continue
        for other, key in graph.get(here, ()):
            if other not in came:
                came[other] = (here, key)
                work.append(other)
    if b not in came:
        return []
    gone, spot = [], b
    drop = {}
    dead_vias = set()
    while came[spot] is not None:
        if spot != b and spot[0] == "via":
            dead_vias.add(spot[1])
        spot, key = came[spot]
        if pieces[key][0].locked:
            return []
        drop.setdefault(key[0], set()).add(key[1])
    if any(via.uid in dead_vias and via.locked for via in vias):
        return []
    by_uid = {one.uid: one for one in old}
    for uid, parts in drop.items():
        one = by_uid[uid]
        mine = sorted((key[1], found) for key, found in pieces.items() if key[0] == uid)
        kept = [found for n, found in mine if n not in parts]
        place_in = next(i for i, t in enumerate(board.tracks) if t is one)
        fresh = []
        if one.mid and kept:
            return []  # (an arc is not cut)
        for _one, p, q, _count in kept:
            part = one.copy(fresh=bool(fresh))
            part.x1, part.y1 = board_ops.nearest_on_track(one, *p)
            part.x2, part.y2 = board_ops.nearest_on_track(one, *q)
            fresh.append(part)
        if not fresh:
            gone.append(uid)
        board.tracks[place_in:place_in + 1] = fresh
    if dead_vias:
        board.vias[:] = [via for via in board.vias if via.uid not in dead_vias]
        gone += list(dead_vias)
    return gone


def track_blocks(design, tracks, state=None):
    """[(Track, Block)]: where finished traces are nearer to something than the rules say: a quick look, not the DRC."""
    world, out = World(design, state), []
    for one in tracks:
        shape = Shape(board_ops.track_points(one, 1000), one.width // 2)
        out += [(one, block) for block in world.near_shape(shape, one.layer, one.net, (one.uid,))]
    return out
