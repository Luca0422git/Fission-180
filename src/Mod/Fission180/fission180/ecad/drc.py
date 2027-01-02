# SPDX-License-Identifier: LGPL-2.1-or-later
"""The design rule check of a board: does it keep the limits of its maker, and is every net connected?

    found = drc.check(design)                          -> Found: a list of Finding, errors first
    drc.check(design, only={"clearance"}, area=(x1, y1, x2, y2), progress=f(done, what), cancel=f() -> bool)
    found.notes      sentences: custom rules that were not understood, that it was stopped...: show them to the person
    found.accepted   the findings the person has accepted before (Rules.exclusions); one that is worse now is found again

    now = drc.Live(design)                             # while something is being dragged
    now.moved(["uid"]) -> [Finding]                    # these footprints, tracks, vias were moved: what is wrong with them
    now.wires                                          # the connect.Connections it keeps, for the airwires

The rules' names are KiCad's where it is the same rule (SEVERITIES), so that the two can be compared
(tools/fission180/ecad/compare_drc.py; every difference is explained in docs/fission180/dev/tracks/electronics-vs-kicad.md).
What KiCad checks and this does not is in NOT_CHECKED, with the reason.

All lengths in whole nanometres; a gap counts as too small when it is more than EPSILON below its limit (rounding in
files and arcs drawn as straight pieces are no findings).
"""

import math
import re

from . import connect, geom, items, netlist, place, poly
from .dru import read as read_custom
from .finding import Finding, big, sort, worse
from .geom import Shape
from .model import field_value
from .netrules import NetRules, own_clearance, pair_base, pair_partner
from ..i18n import tfmt, tjoin, tr, trn

EPSILON = 500  # nm
COURTYARD_SLACK = 10_000  # nm: courtyards that share less than this are taken as touching (KiCad 10 does the same)
ARC_ERROR = 200  # nm: how far the straight pieces that stand for an arc may be off (two arcs side by side: twice)

# how bad each finding is where the person has not said otherwise: as in a new KiCad 10 project
SEVERITIES = {
    "annular_width": "error",
    "clearance": "error",
    "connection_width": "warning",
    "copper_edge_clearance": "error",
    "courtyards_overlap": "error",
    "diff_pair_gap_out_of_range": "error",
    "diff_pair_uncoupled_length_too_long": "error",
    "drill_out_of_range": "error",
    "duplicate_footprints": "warning",
    "extra_footprint": "warning",
    "footprint_symbol_field_mismatch": "warning",
    "footprint_symbol_mismatch": "warning",
    "footprint_type_mismatch": "ignore",
    "hole_clearance": "error",
    "hole_to_hole": "warning",
    "holes_co_located": "warning",
    "invalid_outline": "error",
    "isolated_copper": "warning",
    "item_on_disabled_layer": "error",
    "items_not_allowed": "error",
    "length_out_of_range": "error",
    "malformed_courtyard": "error",
    "microvia_drill_out_of_range": "error",
    "mirrored_text_on_front_layer": "warning",
    "missing_courtyard": "ignore",
    "missing_footprint": "warning",
    "net_conflict": "warning",
    "nonmirrored_text_on_back_layer": "warning",
    "npth_inside_courtyard": "ignore",
    "padstack": "warning",
    "padstack_invalid": "error",
    "pth_inside_courtyard": "ignore",
    "shorting_items": "error",
    "silk_edge_clearance": "warning",
    "silk_over_copper": "warning",
    "silk_overlap": "warning",
    "skew_out_of_range": "error",
    "solder_mask_bridge": "error",
    "starved_thermal": "error",
    "text_height": "warning",
    "text_on_edge_cuts": "error",
    "text_thickness": "warning",
    "too_many_vias": "error",
    "track_dangling": "warning",
    "track_segment_length": "error",
    "track_width": "error",
    "tracks_crossing": "error",
    "unconnected_items": "error",
    "unresolved_variable": "error",
    "via_dangling": "warning",
    "via_diameter": "error",
    "zones_intersect": "error",
}

# what KiCad checks and we do not, and why (for who works on the program)
# no-tr: begin
NOT_CHECKED = {
    "assertion_failure": "free assertions of custom rules are not evaluated",
    "copper_sliver": "thin slivers of a pour are not looked for (the pour itself leaves none below the zone's smallest width)",
    "creepage": "the way along the board's surface between high voltages is not measured",
    "footprint_filters_mismatch": "a symbol's list of fitting footprints is not kept",
    "lib_footprint_issues": "a board keeps its own copy of each package and needs no library",
    "lib_footprint_mismatch": "a board keeps its own copy of each package and needs no library",
    "missing_tuning_profile": "there are no tuning profiles",
    "overlapping_pads": "pads of one number that overlap are one pad to us",
    "track_angle": "the angle between tracks, which only a custom rule asks about, is not measured",
    "track_not_centered_on_via": "a track that touches the via is connected",
    "track_on_post_machined_layer": "there is no back drilling or milling of via ends",
    "tuning_profile_track_geometries": "there are no tuning profiles",
}
# no-tr: end

LENGTH_KINDS = ("length", "skew", "via_count", "track_segment_length", "diff_pair_gap", "diff_pair_uncoupled")
PARITY_RULES = ("missing_footprint", "extra_footprint", "duplicate_footprints", "net_conflict", "footprint_symbol_mismatch",
                "footprint_symbol_field_mismatch")
COPPER_RULES = ("clearance", "shorting_items", "tracks_crossing")
LIVE_RULES = COPPER_RULES + ("hole_clearance", "hole_to_hole", "copper_edge_clearance", "courtyards_overlap",
                             "items_not_allowed", "track_width", "via_diameter", "annular_width", "drill_out_of_range")


class Found(list):
    """The findings, and beside them `notes`, `accepted`, `stopped` (True: the person ended the check early)."""

    def __init__(self, found=()):
        super().__init__(found)
        self.notes, self.accepted, self.stopped = [], [], False


class Stopped(Exception):
    pass


def severity(rules, rule):
    return rules.severities.get(rule, SEVERITIES.get(rule, "error"))


def accepted(rules, finding):
    """Has the person accepted this finding (Rules.exclusions: Finding.key(), or an entry of KiCad's)?"""
    return _Accepted(rules).has(finding)


def accept(rules, finding, on=True):
    """The person accepts a finding as it is now, or does not any more."""
    key, uids = finding.key(), set(finding.items)
    text = lambda one: one[0] if isinstance(one, (list, tuple)) and one else one  # noqa: E731
    if on:
        if not accepted(rules, finding):
            rules.exclusions.append(key)
        rules.measured.pop(key, None)
        if finding.value is not None:
            rules.measured[key] = finding.value
    else:
        rules.exclusions[:] = [one for one in rules.exclusions if text(one) != key and not (uids and uids <= set(str(text(one)).split("|")))]
        rules.measured.pop(key, None)


def remember(rules, found):
    """What was accepted without a measure beside it (in KiCad, or before there were any) counts as accepted at what is measured now."""
    worst = {}
    for one in found.accepted:
        key = one.key()
        if one.value is not None and key not in rules.measured and (key not in worst or worse(one, worst[key])):
            worst[key] = one.value
    rules.measured.update(worst)
    return worst


class _Accepted:
    def __init__(self, rules):
        self.keys, self.theirs, self.measured = set(), set(), rules.measured
        for one in rules.exclusions:
            text = one[0] if isinstance(one, (list, tuple)) and one else one
            if not isinstance(text, str):
                continue
            self.keys.add(text)
            parts = text.split("|")
            uids = frozenset(p for p in parts[1:] if len(p) == 36 and p.count("-") == 4 and p.strip("0-"))
            if uids:
                self.theirs.add((parts[0], uids))

    def has(self, finding):
        return finding.key() in self.keys or (finding.rule, frozenset(finding.items)) in self.theirs


class _Node:
    """An Item as dru.py's conditions see it."""

    __slots__ = ("type", "net", "layers", "obj", "owner", "item", "memo")

    def __init__(self, item, copper):
        self.item, self.net, self.owner, self.obj, self.memo = item, item.net, item.owner, item.thing, {}
        kind = item.kind
        self.type = {"track": "Track", "arc": "Track", "via": "Via", "zone": "Zone", "text": "Text"}.get(kind, "Graphic")
        thing = item.thing
        if hasattr(thing, "drill_height"):
            self.type = "Pad"
            self.layers = place.expand_layers(thing.layers, copper)
        elif hasattr(thing, "drill"):
            self.type = "Via"
            self.layers = place.via_layers(thing, copper)
        elif self.type == "Zone":
            self.layers = place.expand_layers(thing.layers, copper)
        elif kind == "courtyard":
            self.type, self.obj, self.owner = "Footprint", item.owner, None
            self.layers = ["F.Cu" if item.owner.side == "front" else "B.Cu"]
        else:
            self.layers = [item.layer]


class _Env:
    """What a condition may ask of the board (see dru.py)."""

    def __init__(self, checker):
        self.checker = checker
        self._areas, self._groups, self._yards = {}, None, {}

    def classes(self, net):
        return self.checker.nets.classes(net)

    def pair_name(self, net):
        partner = pair_partner(net)
        return pair_base(net) if partner and partner in self.checker.net_names else ""

    def groups(self, node):
        if self._groups is None:
            self._groups = {}
            for group in self.checker.board.groups:
                for uid in group.members:
                    self._groups.setdefault(uid, []).append(group.name)
        uids = [node.item.uid] + ([node.owner.uid] if node.owner is not None else [])
        return [name for uid in uids for name in self._groups.get(uid, ())]

    def _named(self, name):
        found = self._areas.get(name)
        if found is None:
            from fnmatch import fnmatchcase

            found = self._areas[name] = [
                (zone, [geom.area(polygon) for polygon in zone.outline if polygon and len(polygon[0]) > 2])
                for zone in self.checker.all_zones() if zone.uid == name or fnmatchcase(zone.name.lower(), name.lower())
            ]
        return found

    def in_area(self, node, layer, name, whole):
        """(Asked for every pair it is part of: the answer stays with the node.)"""
        key = "area", name, whole
        if key not in node.memo:
            node.memo[key] = self._in_area(node, name, whole)
        return node.memo[key]

    def in_courtyard(self, node, name, side, whole):
        key = "courtyard", name, side
        if key not in node.memo:
            node.memo[key] = self._in_courtyard(node, name, side)
        return node.memo[key]

    def _in_area(self, node, name, whole):
        shapes = self.checker.shapes_of(node)
        for zone, areas in self._named(name):
            if zone is node.obj:
                continue
            layers = place.expand_layers(zone.layers, self.checker.copper)
            if not any(one in layers for one in node.layers):
                continue
            for area in areas:
                if whole and all(_inside(one, area) for one in shapes):
                    return True
                if not whole and any(geom.touches(one, area) for one in shapes):
                    return True
        return False

    def _rooms(self, name, side):
        """The courtyards of the footprints that `name` means."""
        found = self._yards.get((name, side))
        if found is None:
            from fnmatch import fnmatchcase

            want, found = name.lower(), []
            for item in self.checker.courtyards()[0]:
                footprint = item.owner
                words = (footprint.id, footprint.reference) if ":" in name else (footprint.id, footprint.name, footprint.reference)
                if (not side or item.layer[0] == side) and any(fnmatchcase(word.lower(), want) for word in words):
                    found.append(item.shape)
            self._yards[name, side] = found
        return found

    def _in_courtyard(self, node, name, side):
        rooms = self._rooms(name, side)
        return bool(rooms) and any(geom.touches(one, room) for one in self.checker.shapes_of(node) for room in rooms)


def _place_in(kept):
    """The first point of a drawing that is kept as the file's text (a dimension)."""
    if kept.points:
        return kept.points[0]
    found = re.search(r"\(xy (-?[\d.]+) (-?[\d.]+)\)", " ".join(one for one in kept.extra if isinstance(one, str)))
    return tuple(round(float(one) * 1_000_000) for one in found.groups()) if found else None


def _inside(shape, area):
    """The shape is in the area with all it has (asked at its corners and sides)."""
    if not all(geom.contains(area, *point) for point in shape.points):
        return False
    hollow = Shape(area.points + area.points[:1])
    return geom.closer(shape, hollow, 0) is None


class Checker:
    """One look at a board. check() and Live put it to work; the rules are its methods named after them."""

    def __init__(self, design, unit="mm", state=None, wires=None, texts=True):
        self.design, self.board, self.rules, self.unit = design, design.board, design.rules, unit
        self.copper = self.board.copper
        self.nets = NetRules(self.rules)
        self.custom = read_custom(self.rules.custom)
        self.state = state if state is not None else items.Items(self.board, ARC_ERROR, texts=texts)
        self.texts = texts
        self._wires = wires
        self.netlist = None  # of the schematic as it is now, where it is there already
        self.env = _Env(self)
        self.found = {}
        self._courtyards = self._names = self._edges = None
        self._nodes, self._shapes, self._pads, self.let = {}, {}, None, set()
        self._custom_of = {}
        self.area = None
        self.progress = self.cancel = None
        self.done, self.share = 0.0, 0.0
        self.only = set(SEVERITIES)

    # ------------------------------------------------------------------------------------------ what is there
    @property
    def wires(self):
        if self._wires is None:
            self._wires = connect.Connections(self.board, self.state)
        return self._wires

    @property
    def net_names(self):
        if self._names is None:
            board = self.board
            self._names = set(board.nets) | {pad.net for one in board.footprints for pad in one.pads}
            self._names |= {one.net for group in (board.tracks, board.vias, board.zones) for one in group}
            self._names.discard("")
        return self._names

    def courtyards(self):
        if self._courtyards is None:
            self._courtyards = items.courtyards(self.board)
        return self._courtyards

    def edges(self):
        """A Grid of the board's edge lines, and the lines. What is drawn on the layer Margin is an edge as well, but one
        that begins at the side of its line, not in the middle."""
        if self._edges is None:
            from .index import Grid

            grid, lines = Grid(5_000_000), []
            for item in items.edges(self.board, layers=("Edge.Cuts", "Margin")):
                chain = item.shape.points
                for a, b in zip(chain, chain[1:]) if len(chain) > 1 else [(chain[0], chain[0])]:
                    piece = Shape((a, b) if a != b else (a,), item.shape.radius if item.layer == "Margin" else 0)
                    grid.add(len(lines), piece.bounds)
                    lines.append((item, piece))
            self._edges = grid, lines
        return self._edges

    def all_zones(self):
        yield from self.board.zones
        for one in self.board.footprints:
            yield from one.zones

    def node(self, item):
        key = id(item)
        found = self._nodes.get(key)
        if found is None:
            found = self._nodes[key] = _Node(item, self.copper)
        return found

    def shapes_of(self, node):
        """All shapes on copper of the thing an Item belongs to."""
        item = node.item
        if item.kind == "zone" or item.kind == "courtyard":
            return [item.shape]
        key = id(item.thing)
        found = self._shapes.get(key)
        if found is None:
            owner = item.owner.uid if item.owner is not None else item.uid
            found = {}
            for one in self.state.of(owner):
                if one.thing is item.thing and one.layer.endswith(".Cu"):
                    found[one.shape] = True
            found = self._shapes[key] = list(found) or [item.shape]
        return found

    # -------------------------------------------------------------------------------------------- saying it
    def size(self, value):
        if self.unit in ("in", "mil"):
            return "%s mil" % _short(value / 25_400, 2)  # no-tr
        return "%s mm" % _short(value / 1_000_000, 4)

    def called(self, item, its_hole=False):
        """What the thing is, for the person: "track (GND)", "pad 3 of U1 (GND)". `its_hole`: for a sentence about the hole of
        it: "U1 (GND)" is enough then for a bare one."""
        kind, thing, owner = item.kind, item.thing, item.owner
        part = (owner.reference or owner.name) if owner is not None else ""
        if kind == "courtyard":
            return part
        if kind == "text":
            word = (getattr(thing, "value", None) or getattr(thing, "text", ""))[:30]
            return tr('text "{text}"', text=word) if owner is None else tr('text "{text}" of {part}', text=word, part=part)
        if kind == "edge" and not hasattr(thing, "drill"):
            return tr("the board's edge")
        if hasattr(thing, "drill_height"):
            if thing.number:
                name = tr("pad {number}", number=thing.number) if owner is None else tr("pad {number} of {part}", number=thing.number, part=part)
            elif thing.kind == "npth":
                name = tr("hole") if owner is None else part if its_hole else tr("hole of {part}", part=part)
            else:
                name = tr("pad", about="copper on a circuit board") if owner is None else tr("pad of {part}", part=part)
        elif hasattr(thing, "drill"):
            name = tr("via", about="copper on a circuit board")
        elif kind in ("track", "arc"):
            name = tr("track", about="copper on a circuit board")
        elif kind == "zone":
            name = tr("zone {zone}", zone=thing.name) if thing.name else tr("zone", about="copper on a circuit board")
        else:
            name = tr("drawing", about="something drawn") if owner is None else tr("drawing of {part}", part=part)
        return tfmt("{name} ({net})", name=name, net=item.net) if item.net else name

    def add(self, rule, text, uids, spot=None, layer="", value=None, limit=None, level=None):
        """Keeps the finding; of the same things and rule, the worst one."""
        let = level == "accepted"  # a custom rule's "exclusion"
        level = severity(self.rules, rule) if let or not level else level
        if level == "ignore":
            return
        if spot is not None:
            spot = (round(spot[0]), round(spot[1]))
            if self.area is not None:
                x1, y1, x2, y2 = self.area
                if not (x1 <= spot[0] <= x2 and y1 <= spot[1] <= y2):
                    return
        key = (rule,) + tuple(sorted(uids))
        if not uids or rule in ("isolated_copper", "connection_width", "unconnected_items", "invalid_outline", "net_conflict"):
            key += (spot, layer, text if rule == "net_conflict" else "")
        old = self.found.get(key)
        if old is not None and (value is None or old.value is None or old.value <= value):
            return
        self.found[key] = Finding(rule, level, text, list(uids), spot, layer, "", value, limit)
        (self.let.add if let else self.let.discard)(key)

    def wants(self, *rules):
        """Is one of these to be looked for? (Not when all are set to "ignore" or left out by `only`.)"""
        return any(rule in self.only for rule in rules)

    def step(self, part, what):
        """`part`: how much of the rule at work is done (0..1, None: not known)."""
        if self.cancel is not None and self.cancel():
            raise Stopped
        if self.progress is not None:
            self.progress(self.done + self.share * (part or 0), what)

    def custom_limit(self, kind, a, b=None, layer=""):
        """(rule, constraint) of the custom rule that counts here, or None."""
        rules = self._custom_of.get(kind)
        if rules is None:
            rules = self._custom_of[kind] = self.custom.of(kind)
        if not rules:
            return None
        one, two = self.node(a), self.node(b) if b is not None else None
        for rule, constraint in rules:
            if rule.fits(one, two, layer, self.env):
                return rule, constraint
        return None

    def custom_most(self, kind):
        """The largest `min` a custom rule of that kind asks for."""
        return max([c.min or 0 for _rule, c in self.custom.of(kind)] or [0])

    # --------------------------------------------------------------------------------------- copper on copper
    def clearance_of(self, a, b, layer):
        """(limit, severity or None) between two Items on copper."""
        own_a = self._own(a)
        own_b = self._own(b)
        if own_a is None and own_b is None:
            found = self.custom_limit("clearance", a, b, layer)
            if found is not None and found[1].min is not None:
                return found[1].min, found[0].severity or None
        zone = max(a.thing.clearance if a.kind == "zone" else 0, b.thing.clearance if b.kind == "zone" else 0)
        return self.nets.clearance(a.net, b.net, own_a, own_b, zone), None

    @staticmethod
    def _own(item):
        return own_clearance(item.thing, item.owner) if item.kind == "pad" else None

    def most_clearance(self):
        """No gap wider than this is ever too small (pours: their own clearance comes on top)."""
        own = [0]
        for one in self.board.footprints:
            own.append(one.clearance)
            own += [pad.clearance for pad in one.pads if pad.clearance > 0]
        return max(self.nets.biggest(), self.custom_most("clearance"), *own)

    @staticmethod
    def tied(a, b):
        """Is this what a net tie is for: a package that joins nets on purpose? Its own pads and the copper drawn between
        them; and that copper with whatever is on the net of one of the pads. Or are both one free pin made of several
        pads? (Each of those has a net of its own: "unconnected-(U1-NC-Pad5)", "unconnected-(U1-NC-Pad5)_1" ...)"""
        if a.owner is not None and a.owner is b.owner and a.net.startswith("unconnected-") and b.net.startswith("unconnected-"):
            number = getattr(a.thing, "number", "")
            if number and number == getattr(b.thing, "number", None):
                return True
        for one, other in ((a, b), (b, a)):
            owner = one.owner
            if owner is None or not owner.net_ties:
                continue
            groups = [{n.strip() for n in group.split(",")} for group in owner.net_ties]
            drawn = not hasattr(one.thing, "number")
            if other.owner is owner:
                numbers = {getattr(item.thing, "number", None) for item in (a, b)} - {None}
                if drawn or any(numbers <= group for group in groups):
                    return True
            elif drawn and other.net and any(
                    pad.net == other.net and any(pad.number in group for group in groups) for pad in owner.pads):
                return True
        return False

    def copper_pair(self, a, b, layer, most):
        """Looks at two Items on one copper layer."""
        if a.net == b.net and (a.net or a.thing is b.thing):
            return
        gap = geom.closer(a.shape, b.shape, most)
        if gap is None and (most > 0 or not geom.touches(a.shape, b.shape)):
            return
        if not a.net and not b.net:
            if a.kind in ("graphic", "text") and b.kind in ("graphic", "text"):
                return  # a drawing on copper made of several lines
            if a.owner is not None and a.owner is b.owner and (
                    getattr(a.thing, "number", 1) == getattr(b.thing, "number", 2)
                    or not hasattr(a.thing, "number") and not hasattr(b.thing, "number")):
                return
        if self.tied(a, b):
            return
        limit, level = self.clearance_of(a, b, layer)
        if gap is not None and gap > 0 and gap >= limit - EPSILON:
            return
        spot = geom.nearest(a.shape, b.shape, gap or 0)
        uids = [a.uid, b.uid]
        one, two = self.called(a), self.called(b)
        if gap is None or gap <= 0:
            if a.kind == b.kind == "track" and a.net and b.net and _cross(a.thing, b.thing):
                self.add("tracks_crossing", tr("Two tracks cross: {one} and {two}.", one=one, two=two), uids, spot, layer, 0, limit, level)
            elif a.net and b.net:
                self.add("shorting_items", tr("A short: {one} touches {two}.", one=one, two=two), uids, spot, layer, 0, limit, level)
            else:
                self.add("clearance", tr("{one} touches {two}.", one=big(one), two=two), uids, spot, layer, 0, limit, level)
            return
        self.add(
            "clearance", tr("{one} and {two} are {gap} apart; {limit} is needed.", one=big(one), two=two, gap=self.size(gap), limit=self.size(limit)),
            uids, spot, layer, gap, limit, level)

    def on_copper(self):
        """clearance, shorting_items, tracks_crossing: all pairs of the board."""
        most, near = self.most_clearance(), self.state.near
        layers = self.copper
        for turn, layer in enumerate(layers):
            there = self.state.on(layer)
            order = {id(one): number for number, one in enumerate(there)}
            zones = [one for one in there if one.kind == "zone"]
            every = max(200, len(there) // 5)
            for number, a in enumerate(there):
                if not number % every:
                    self.step((turn + number / len(there)) / len(layers), "clearance on " + layer)  # no-tr
                if a.kind == "zone":
                    continue
                net = a.net
                for b in near(layer, a.shape.bounds, most):
                    if (net and b.net == net) or order[id(b)] <= number or b.kind == "zone":
                        continue
                    self.copper_pair(a, b, layer, most)
            for number, a in enumerate(zones):
                far = max(most, a.thing.clearance)
                for b in near(layer, a.shape.bounds, far):
                    if a.net == b.net and (a.net or b.thing is a.thing):
                        continue
                    if b.kind == "zone" and order[id(b)] <= order[id(a)]:
                        continue
                    self.copper_pair(a, b, layer, far)

    # --------------------------------------------------------------------------------------------------- holes
    def hole_layers(self, hole):
        return place.via_layers(hole.thing, self.copper) if hasattr(hole.thing, "size") else self.copper

    def hole_and_copper(self, hole, most=None, pours=True):
        """hole_clearance: this hole and the copper of other nets round it."""
        most = max(self.rules.hole_clearance, self.custom_most("hole_clearance")) if most is None else most
        most = max(most, self._own_hole(hole) or 0)
        if most <= 0:
            return
        bare = hole.kind == "npth"
        for layer in self.hole_layers(hole):
            for one in self.state.near(layer, hole.shape.bounds, most):
                if one.thing is hole.thing or (not bare and hole.net and one.net == hole.net) or (one.kind == "zone" and not pours):
                    continue
                self.hole_and_copper_pair(hole, one, most)

    @staticmethod
    def _own_hole(hole):
        """The clearance given at a bare hole or its package counts for its edge too, in place of a custom rule's."""
        return own_clearance(hole.thing, hole.owner) if hole.kind == "npth" else None

    def hole_and_copper_pair(self, hole, one, most=None):
        limit, layer, own = self.rules.hole_clearance, one.layer, self._own_hole(hole)
        if most is None:
            most = max(limit, self.custom_most("hole_clearance"), own or 0)
            if one.thing is hole.thing or (hole.kind != "npth" and hole.net and one.net == hole.net) or layer not in self.hole_layers(hole):
                return
        gap = geom.closer(hole.shape, one.shape, most - EPSILON)
        if gap is None or self.tied(hole, one):
            return
        want, level = max(limit, own or 0), None
        found = self.custom_limit("hole_clearance", hole, one, layer) if own is None else None
        if found is not None and found[1].min is not None:
            want, level = found[1].min, found[0].severity or None
        if gap >= want - EPSILON:
            return
        gap = max(gap, 0)
        self.add(
            "hole_clearance",
            tr("The hole of {thing} is {gap} from {other}; {limit} is needed.", thing=self.called(hole, its_hole=True), gap=self.size(gap), other=self.called(one), limit=self.size(want)),
            [hole.uid, one.uid], geom.nearest(hole.shape, one.shape), layer, gap, want, level)

    def hole_and_hole(self, a, b, most):
        """hole_to_hole, holes_co_located."""
        if a.thing is b.thing or not set(self.hole_layers(a)) & set(self.hole_layers(b)):
            return
        if getattr(a.thing, "kind", "") == getattr(b.thing, "kind", "") == "micro":
            return  # made by a laser: no drill that could break through
        if a.shape.points == b.shape.points:
            self.add("holes_co_located", tr("Two holes in one place: {one} and {two}.", one=self.called(a), two=self.called(b)),
                     [a.uid, b.uid], a.shape.points[0], "", 0)
            return
        gap = geom.closer(a.shape, b.shape, most - EPSILON)
        if gap is None:
            return
        want, level = self.rules.hole_to_hole, None
        found = self.custom_limit("hole_to_hole", a, b)
        if found is not None and found[1].min is not None:
            want, level = found[1].min, found[0].severity or None
        if gap >= want - EPSILON:
            return
        gap = max(gap, 0)
        self.add("hole_to_hole", tr("The holes of {one} and {two} are {gap} apart; {limit} is needed.",
            one=self.called(a), two=self.called(b), gap=self.size(gap), limit=self.size(want)),
            [a.uid, b.uid], geom.nearest(a.shape, b.shape), "", gap, want, level)

    def on_holes(self):
        there = self.state.on("holes")
        order = {id(one): number for number, one in enumerate(there)}
        most = max(self.rules.hole_to_hole, self.custom_most("hole_to_hole"))
        for number, hole in enumerate(there):
            if not number % 500:
                self.step(None, "holes")
            if self.wants("hole_clearance"):
                self.hole_and_copper(hole)
            if self.wants("hole_to_hole", "holes_co_located"):
                for other in self.state.near("holes", hole.shape.bounds, most):
                    if order[id(other)] > number:
                        self.hole_and_hole(hole, other, most)

    # ---------------------------------------------------------------------------------------- the board's edge
    def near_edge(self, item, limit, rule, kind, say):
        grid, lines = self.edges()
        most = max(limit, self.custom_most(kind))
        best = None
        for number in grid.near(item.shape.bounds, most):
            edge, piece = lines[number]
            if edge.thing is item.thing:
                continue
            gap = geom.closer(item.shape, piece, most - EPSILON if most else 0)
            if gap is None:
                if most or not geom.touches(item.shape, piece):
                    continue
                gap = 0
            if best is None or gap < best[0]:
                best = gap, edge, piece
        if best is None:
            return
        gap, edge, piece = best
        want, level = limit, None
        found = self.custom_limit(kind, item, edge, item.layer)
        if found is not None and found[1].min is not None:
            want, level = found[1].min, found[0].severity or None
        if want and gap >= want - EPSILON:
            return
        gap = max(gap, 0)
        self.add(rule, say(gap, want), [edge.uid, item.uid], geom.nearest(item.shape, piece), item.layer, gap, want, level)

    def edge_of(self, item):
        """copper_edge_clearance of one Item on copper."""
        if item.kind == "pad" and (item.thing.kind == "edge" or item.thing.purpose == "castellated"):
            return
        self.near_edge(
            item, self.rules.edge_clearance, "copper_edge_clearance", "edge_clearance",
            lambda gap, want: tr("{item} is {gap} from the board's edge; {limit} is needed.", item=big(self.called(item)), gap=self.size(gap), limit=self.size(want))
            if gap > 0 else tr("{item} runs over the board's edge.", item=big(self.called(item))))

    def on_edges(self):
        for layer in self.copper:
            self.step(None, "the board's edge")  # no-tr
            for item in self.state.on(layer):
                self.edge_of(item)

    # ----------------------------------------------------------------------------------------- one by one
    def sizes(self, uid_items):
        """track_width, via_diameter, annular_width, drills, padstack: the Items of one thing."""
        done = set()
        for item in uid_items:
            thing = item.thing
            if id(thing) in done:
                continue
            if item.kind in ("track", "arc"):
                done.add(id(thing))
                self._width(item)
            elif item.kind == "via" or (item.kind == "hole" and hasattr(thing, "size")):
                done.add(id(thing))
                self._via(item)
            elif hasattr(thing, "drill_height"):
                done.add(id(thing))
                self._pad(item)

    def _between(self, item, kind, low, value, rule, name, layer="", spot=None):
        """Is a size below its limit, or outside a custom rule's? `name(item)`: whose size it is, for the sentence."""
        high, level = None, None
        found = self.custom_limit(kind, item, None, layer)
        if found is not None and (found[1].min is not None or found[1].max is not None):
            low, high, level = found[1].min or 0, found[1].max, found[0].severity or None
        shape = item.shape.points[len(item.shape.points) // 2] if spot is None else spot
        if value < low:
            self.add(rule, tr("{what}: {size}; at least {limit} is needed.", what=name(self.called(item)), size=self.size(value), limit=self.size(low)),
                     [item.uid], shape, layer, value, low, level)
        elif high is not None and value > high:
            self.add(rule, tr("{what}: {size}; at most {limit} is allowed.", what=name(self.called(item)), size=self.size(value), limit=self.size(high)),
                     [item.uid], shape, layer, value, high, level)

    def _width(self, item):
        one = item.thing
        spot = ((one.x1 + one.x2) // 2, (one.y1 + one.y2) // 2) if item.kind == "track" else None
        self._between(item, "track_width", self.rules.track, one.width, "track_width",
                      lambda item: tr("The width of {item}", item=item), one.layer, spot)

    def _via(self, item):
        via, rules = item.thing, self.rules
        micro, spot = via.kind == "micro", (via.x, via.y)
        self._between(item, "via_diameter", rules.micro_via if micro else rules.via, via.size, "via_diameter",
                      lambda item: tr("The diameter of {item}", item=item), "", spot)
        self._between(item, "hole_size", rules.micro_drill if micro else rules.drill, via.drill,
                      "microvia_drill_out_of_range" if micro else "drill_out_of_range",
                      lambda item: tr("The drill of {item}", item=item), "", spot)
        self._between(item, "annular_width", rules.annular, max(0, (via.size - via.drill) // 2), "annular_width", _ring_of, "", spot)

    def _pad(self, item):
        pad, footprint = item.thing, item.owner
        spot = place.pad_position(footprint, pad)
        name = self.called(item)
        uid = [item.uid]
        if pad.drill > 0:
            small = min(pad.drill, pad.drill_height or pad.drill)
            self._between(item, "hole_size", self.rules.drill, small, "drill_out_of_range",
                          lambda item: tr("The hole of {item}", item=item), "", spot)
        if pad.kind != "thru":
            return
        if pad.drill <= 0:
            self.add("padstack_invalid", tr("{pad} is a plated hole without a drill size.", pad=big(name)), uid, spot)
            return
        ring = annular_ring(pad)
        if ring is None:
            return
        self._between(item, "annular_width", self.rules.annular, max(0, ring), "annular_width", _ring_of, "", spot)

    def on_sizes(self):
        for one in self.board.tracks:
            self.sizes(self.state.of(one.uid))
        for one in self.board.vias:
            self.sizes(self.state.of(one.uid))
        for one in self.board.footprints:
            self.sizes([item for item in self.state.of(one.uid) if item.layer.endswith((".Cu", "holes", ".Mask"))])

    def on_pads(self):
        """padstack: what makes a pad questionable, item_on_disabled_layer."""
        copper = set(self.copper)
        for one in self.board.footprints:
            for number, pad in enumerate(one.pads):
                uid, spot = items.pad_uid(one, pad, number), place.pad_position(one, pad)
                name = tr("Pad {number} of {part}", number=pad.number, part=one.reference) if pad.number else tr("A pad of {part}", part=one.reference)
                layers = place.expand_layers(pad.layers, self.copper)
                on = [layer for layer in layers if layer.endswith(".Cu")]
                if pad.kind == "smd" and "F.Cu" in on and "B.Cu" in on:
                    self.add("padstack", tr("{pad} is a surface pad, but has copper on both sides.", pad=name), [uid], spot)
                if pad.shape == "custom" and on and pieces_of_pad(self.state, one, pad, on[0]) > 1:
                    self.add("padstack_invalid", tr("{pad} is drawn in pieces that do not touch: only one of them is soldered.", pad=name), [uid], spot)
                if pad.purpose == "castellated" and pad.kind != "thru":
                    self.add("padstack", tr("{pad} is a castellated pad, but has no plated hole.", pad=name), [uid], spot)
                if pad.shape != "custom" and any(layer.endswith(".Paste") for layer in layers):
                    ratio = items.paste_ratio_of(self.board, one, pad)
                    less = -items.margin_of(self.board, one, pad, "paste")
                    small = min(pad.width, pad.height)
                    if small > 0 and less - small * ratio >= small / 2:
                        self.add("padstack", tr("{pad} gets no solder paste: the opening for it is made smaller than nothing.", pad=name), [uid], spot)
                if pad.kind == "thru" and pad.drill > 0:
                    if not on:
                        self.add("padstack", tr("{pad} is a plated hole without copper on any layer.", pad=name), [uid], spot)
                    elif drilled_away(pad):
                        self.add("padstack", tr("{pad}: the drill leaves no copper of it.", pad=name), [uid], spot)
        for one in self.board.tracks:
            if one.layer not in copper:
                self.add("item_on_disabled_layer", tr("A track is on {layer}, a layer this board does not have.", layer=one.layer),
                         [one.uid], (one.x1, one.y1), one.layer)
        for one in self.board.vias:
            for layer in one.layers:
                if one.kind != "through" and layer not in copper:
                    self.add("item_on_disabled_layer", tr("A via goes to {layer}, a layer this board does not have.", layer=layer),
                             [one.uid], (one.x, one.y), layer)

    # ------------------------------------------------------------------------------------------- courtyards
    def yard_pair(self, a, b):
        if a.owner is b.owner:
            return
        want, level = 0, None
        found = self.custom_limit("courtyard_clearance", a, b, "F.Cu" if a.layer[0] == "F" else "B.Cu")
        if found is not None:
            want, level = found[1].min or 0, found[0].severity or None
        if want > 0:
            gap = geom.closer(a.shape, b.shape, want - EPSILON)
            if gap is None:
                return
        elif not geom.touches(a.shape, b.shape):
            return
        else:
            # each drawn in by half of what they may share
            half = max(COURTYARD_SLACK, -want) // 2 - 5  # (the corners are rounded to whole nanometres)
            inner = [poly.offset([_polygon(one.shape)], -half) for one in (a, b)]
            if not any(geom.touches(geom.area(one), geom.area(two)) for one in inner[0] for two in inner[1]):
                return
            gap = 0
        self.add("courtyards_overlap", tr("{one} and {two} are in each other's way: their courtyards overlap.", one=self.called(a), two=self.called(b)),
                 [a.uid, b.uid], geom.nearest(a.shape, b.shape), a.layer, gap, want, level)

    def on_courtyards(self):
        found, problems = self.courtyards()
        by_uid = {}
        for one in self.board.footprints:
            by_uid.setdefault(one.uid, one)
        owners = {}
        for footprint in self.board.footprints:
            for number, one in enumerate(footprint.graphics):
                if one.layer.endswith(".CrtYd"):
                    owners[one.uid or "%s/g%d" % (footprint.uid, number)] = footprint
        for one in problems:
            footprint = next((owners[uid] for uid in one.uids if uid in owners), None)
            if footprint is not None:
                self.add("malformed_courtyard", one.text, [footprint.uid], one.place)
        from .index import Grid

        for layer in ("F.CrtYd", "B.CrtYd"):
            there = [one for one in found if one.layer == layer]
            if self.wants("courtyards_overlap"):
                grid, most = Grid(4_000_000), max(0, self.custom_most("courtyard_clearance"))
                for number, one in enumerate(there):
                    grid.add(number, one.shape.bounds)
                for a, b in grid.pairs(most):
                    self.yard_pair(there[a], there[b])
        if self.wants("missing_courtyard"):
            have = {one.owner.uid for one in found} | {one.uid for one in owners.values()}
            for one in self.board.footprints:
                if one.uid not in have and not one.allow_missing_courtyard:
                    self.add("missing_courtyard", tr("{part} has no courtyard.", part=one.reference or one.name), [one.uid], (one.x, one.y))
        if self.wants("pth_inside_courtyard", "npth_inside_courtyard"):
            for yard in found:
                for hole in self.state.near("holes", yard.shape.bounds):
                    if hole.owner is not None and hole.owner is not yard.owner and geom.touches(hole.shape, yard.shape):
                        self.add(
                            "npth_inside_courtyard" if hole.kind == "npth" else "pth_inside_courtyard",
                            tr("{hole} is in the courtyard of {part}.", hole=big(self.called(hole)), part=self.called(yard)),
                            [hole.uid, yard.uid], hole.shape.points[0], yard.layer)

    # -------------------------------------------------------------------------------------------- keep-outs
    def on_keepouts(self, only_uids=None):
        """items_not_allowed: rule areas and the custom rules' "disallow"."""
        for zone in self.all_zones():
            if not zone.keepout:
                continue
            layers = place.expand_layers(zone.layers, self.copper)
            areas = [geom.area(polygon) for polygon in zone.outline if polygon and len(polygon[0]) > 2]
            for area in areas:
                self._keepout(zone, layers, area, only_uids)
        rules = self.custom.of("disallow")
        if rules:
            for item in self._everything():
                if only_uids is not None and item.uid not in only_uids and (item.owner is None or item.owner.uid not in only_uids):
                    continue
                self._disallowed(item, rules)

    def _everything(self):
        seen = set()
        for layer in self.copper + ["holes", "F.SilkS", "B.SilkS"]:
            for item in self.state.on(layer):
                if (id(item.thing), item.layer == "holes") not in seen:
                    seen.add((id(item.thing), item.layer == "holes"))
                    yield item

    def _disallowed(self, item, rules):
        node, layer = self.node(item), "" if item.layer == "holes" else item.layer
        words = {"track": ["track"], "arc": ["track"], "pad": ["pad"], "zone": ["zone"], "text": ["text"], "graphic": ["graphic"]}
        kinds = words.get(item.kind, [])
        if item.kind in ("hole", "npth"):
            kinds = ["hole"]
        elif item.kind == "via":
            kind = {"through": "through_via", "blind": "blind_via", "buried": "buried_via", "micro": "micro_via"}
            kinds = ["via", kind.get(item.thing.kind, "via")]
        for rule, constraint in rules:
            if rule.fits(node, None, layer, self.env):
                if any(word in constraint.words for word in kinds):
                    self.add("items_not_allowed", tr('{item} is not allowed here (custom rule "{rule}").', item=big(self.called(item)), rule=rule.name),
                             [item.uid], item.shape.points[0], layer, level=rule.severity or None)
                return

    def _keepout(self, zone, layers, area, only_uids):
        no = zone.keepout

        def words(item):
            if zone.name:
                return tr('{item} is not allowed in the keep-out area "{zone}".', item=item, zone=zone.name)
            return tr("{item} is not allowed in a keep-out area.", item=item)

        copper = [layer for layer in self.copper if layer in layers]

        def report(item, spot):
            self.add("items_not_allowed", words(big(self.called(item))), [item.uid], spot, item.layer)

        for layer in copper:
            for item in self.state.near(layer, area.bounds):
                kind = item.kind
                if not (no.get("tracks") and kind in ("track", "arc") or no.get("vias") and kind == "via"
                        or no.get("pads") and kind == "pad" or no.get("pour") and kind == "zone"):
                    continue
                if only_uids is not None and item.uid not in only_uids and (item.owner is None or item.owner.uid not in only_uids):
                    continue
                if item.owner is not None and zone in item.owner.zones and kind == "pad":
                    continue
                if _overlap(item.shape, area):
                    report(item, geom.nearest(item.shape, area))
        if no.get("pads") and copper:
            for item in self.state.near("holes", area.bounds):
                if item.kind == "npth" and _overlap(item.shape, area) and (only_uids is None or item.owner.uid in only_uids):
                    report(item, geom.nearest(item.shape, area))
        if no.get("footprints"):
            for yard in self.courtyards()[0]:
                side = "F.Cu" if yard.layer == "F.CrtYd" else "B.Cu"
                if side not in layers or zone in yard.owner.zones or (only_uids is not None and yard.owner.uid not in only_uids):
                    continue
                if _overlap(yard.shape, area):
                    self.add("items_not_allowed", words(self.called(yard)), [yard.owner.uid],
                             geom.nearest(yard.shape, area), side)

    # ------------------------------------------------------------------------------------------- connections
    def on_connections(self):
        wires, pieces = self.wires, self.wires.pieces
        if self.wants("unconnected_items"):
            for net, a, b, one, two in wires.airwires():
                self.add("unconnected_items", tr("{net} is not connected yet: {one} to {two}.",
                    net=net, one=self._by_key(one), two=self._by_key(two)), [one, two], a, "", math.dist(a, b))
        if self.wants("isolated_copper"):
            for net in wires.nets():
                for piece in wires.lone_islands(net):
                    layer = piece.items[0].layer
                    self.add("isolated_copper", tr("A piece of {zone} on {layer} reaches no pad.", zone=self.called(piece.items[0]), layer=layer),
                             [piece.uid], piece.items[0].shape.points[0], layer)
        if self.wants("track_dangling", "via_dangling"):
            self.step(None, "loose ends")  # no-tr
            for key, piece in pieces.items():
                if piece.kind in ("track", "arc"):
                    self._loose_track(piece, wires)
                elif piece.kind == "via":
                    self._loose_via(piece, wires)
            for one in self.board.tracks + self.board.vias:  # what has no net joins nothing
                if not one.net and one.uid not in pieces:
                    rule = "via_dangling" if hasattr(one, "drill") else "track_dangling"
                    items_ = self.state.of(one.uid)
                    if items_ and self._loose_alone(one, items_):
                        spot = (one.x, one.y) if rule == "via_dangling" else (one.x1, one.y1)
                        text = tr("A via without a net leads nowhere.") if rule == "via_dangling" else tr("A track without a net leads nowhere.")
                        self.add(rule, text, [one.uid], spot, items_[0].layer)

    def _loose_alone(self, one, there):
        for item in there:
            if not item.layer.endswith(".Cu"):
                continue
            for other in self.state.near(item.layer, item.shape.bounds):
                if other.thing is not one and connect.meets(item.shape, other.shape):
                    return False
        return True

    def _by_key(self, uid):
        for key in self.wires._keys(uid):
            return self.called(self.wires.pieces[key].items[0])
        return "?"

    def _loose_track(self, piece, wires):
        """An end that nothing goes on from. A neighbour that covers both ends (of a very short track, or one that runs
        back over it) goes on from the end that it comes nearer to with an end of its own."""
        one, layer = piece.thing, piece.items[0].layer
        half = one.width // 2
        ends = [((x, y), Shape(((x, y),), half)) for x, y in ((one.x1, one.y1), (one.x2, one.y2))]
        held = [False, False]
        for key in wires.touching[piece.key]:
            other = wires.pieces[key]
            shapes = [item.shape for item in other.items if item.layer == layer]
            meets = [any(connect.meets(end, shape) for shape in shapes) for _spot, end in ends]
            if all(meets) and other.kind in ("track", "arc"):
                away = [min(math.dist(spot, (other.thing.x1, other.thing.y1)), math.dist(spot, (other.thing.x2, other.thing.y2)))
                        for spot, _end in ends]
                meets = [away[0] <= away[1], away[1] <= away[0]]
            held = [a or b for a, b in zip(held, meets)]
        for (spot, _end), good in zip(ends, held):
            if not good:
                self.add("track_dangling", tr("{track} has an end that leads nowhere.", track=big(self.called(piece.items[0]))),
                         [piece.uid], spot, layer)
                return

    def _loose_via(self, piece, wires):
        layers = set()
        for key in wires.touching[piece.key]:
            other = wires.pieces[key]
            for item in other.items:
                if item.layer not in layers and connect.meets(piece.items[0].shape, item.shape):
                    layers.add(item.layer)
        layers &= {item.layer for item in piece.items}
        if len(layers) < 2:
            found = self.custom_limit("via_dangling", piece.items[0])
            via = big(self.called(piece.items[0]))
            text = tr("{via} is connected on one layer only.", via=via) if layers else tr("{via} is not connected to anything.", via=via)
            self.add("via_dangling", text, [piece.uid],
                     (piece.thing.x, piece.thing.y), "", len(layers), 2, found and found[0].severity or None)

    # -------------------------------------------------------------------------------------------------- pours
    def on_zones(self):
        zones = [one for one in self.board.zones if not one.keepout]
        if self.wants("zones_intersect"):
            areas = [(one, set(place.expand_layers(one.layers, self.copper)),
                      [polygon for polygon in one.outline if polygon and len(polygon[0]) > 2]) for one in zones]
            for number, (a, layers_a, outline_a) in enumerate(areas):
                for b, layers_b, outline_b in areas[:number]:
                    # (of two nets: what they poured is looked at by the clearance rule)
                    if a.priority != b.priority or a.net != b.net or not layers_a & layers_b:
                        continue
                    if any(geom.touches(geom.area(p), geom.area(q)) for p in outline_a for q in outline_b):
                        spot = geom.nearest(geom.area(outline_a[0]), geom.area(outline_b[0]))
                        text = (tr("Two pours of {net} overlap and have the same rank: which one is poured first is not said.", net=a.net) if a.net
                                else tr("Two pours of no net overlap and have the same rank: which one is poured first is not said."))
                        self.add("zones_intersect", text,
                                 [a.uid, b.uid], spot, sorted(layers_a & layers_b)[0])
        if self.wants("starved_thermal"):
            self._thermals(zones)
        if self.wants("connection_width"):
            for zone in zones:
                self._necks(zone)

    def _thermals(self, zones):
        for zone in zones:
            if not zone.net:
                continue
            held = {}  # (pad, layer) -> [its Item, the zone's, spokes, of them to a scrap]: over all pieces of the pour
            for item in self.state.of(zone.uid):
                self.step(None, "thermal pads")  # no-tr
                fill = item.shape
                for pad in self.state.near(item.layer, fill.bounds):
                    if pad.kind != "pad" or pad.net != zone.net or not self.thermal(zone, pad):
                        continue
                    if not geom.touches(pad.shape, fill):
                        continue
                    there = spokes(pad.shape, fill, pad.thing.thermal_gap or zone.thermal_gap)
                    old = held.setdefault((id(pad.thing), item.layer), [pad, item, 0, 0])
                    old[2] += 99 if there is None else there + self._leading_in(pad, item)
                    old[3] += there if there and self._holds_only(item, pad) else 0
            for pad, item, count, scrap in held.values():
                want, level = self.rules.spokes, None
                found = self.custom_limit("min_resolved_spokes", pad, item, item.layer)
                if found is not None and found[1].min is not None:
                    want, level = found[1].min, found[0].severity or None
                place_of = place.pad_position(pad.owner, pad.thing)
                if 0 < count < want:
                    self.add("starved_thermal", trn("{pad} is held by {n} thermal spoke on {layer}; {limit} are needed.", "{pad} is held by {n} thermal spokes on {layer}; {limit} are needed.",
                        count, pad=big(self.called(pad)), layer=item.layer, limit="%d" % want),
                        [zone.uid, pad.uid], place_of, item.layer, count, want, level)
                elif 0 < count - scrap < want:
                    self.add("starved_thermal", trn("{pad}: {n} of its thermal spokes on {layer} leads to a scrap of the pour that touches nothing else.", "{pad}: {n} of its thermal spokes on {layer} lead to a scrap of the pour that touches nothing else.",
                        scrap, pad=big(self.called(pad)), layer=item.layer),
                        [zone.uid, pad.uid], place_of, item.layer, count - scrap, want, level)

    def _leading_in(self, pad, item):
        """How many tracks lead from the pad into this piece of the pour, and vias stand in both: each holds the pad like
        a spoke."""
        count = 0
        for other in self.state.near(item.layer, pad.shape.bounds):
            if other.kind in ("track", "arc") and other.net == pad.net:
                track, half = other.thing, other.shape.radius
                ends = (track.x1, track.y1), (track.x2, track.y2)
                for near, far in (ends, ends[::-1]):
                    if geom.touches(Shape([near], half), pad.shape) and geom.touches(Shape([far]), item.shape):
                        count += 1
                        break
            elif other.kind == "via" and other.net == pad.net:
                spot = Shape(other.shape.points[:1])
                count += geom.touches(spot, pad.shape) and geom.touches(spot, item.shape)
        return count

    def _holds_only(self, item, pad):
        """Does this piece of a pour touch nothing of its net but the pad?"""
        return not any(
            other.kind in ("pad", "via", "track", "arc") and other.net == item.net and other.thing is not pad.thing
            and geom.touches(other.shape, item.shape)
            for other in self.state.near(item.layer, item.shape.bounds)
        )  # fmt: skip

    @staticmethod
    def thermal(zone, pad):
        """Does this pad join the zone with spokes?"""
        way = pad.thing.zone_connect
        if way == -1:
            way = pad.owner.zone_connect if pad.owner is not None else -1
        if way == -1:
            return zone.connect == "thermal" or (zone.connect == "thru_thermal" and pad.thing.drill > 0)
        return way == 1 or (way == 3 and pad.thing.drill > 0)

    def _necks(self, zone):
        for item in self.state.of(zone.uid):
            limit = self.rules.connection
            level = None
            found = self.custom_limit("connection_width", item, None, item.layer)
            if found is not None and found[1].min is not None:
                limit, level = found[1].min, found[0].severity or None
            if limit <= 0:
                continue
            self.step(None, "narrow places of the pours")  # no-tr
            for spot, wide in necks(item.shape, limit):
                self.add("connection_width", tr("{item} is only {width} wide here; {limit} is needed.",
                    item=big(self.called(item)), width=self.size(wide), limit=self.size(limit)), [zone.uid], spot, item.layer, wide, limit, level)

    # ---------------------------------------------------------------------------------- mask, silk and texts
    def on_silk(self):
        rules = self.rules
        for side in ("F", "B"):
            silk, bare = self.state.on(side + ".SilkS"), {}
            self.step(None, "the silkscreen")  # no-tr
            if self.wants("silk_over_copper") and self.board.mask_min_width > 0:
                self._silk_and_real_mask(side, silk)
            elif self.wants("silk_over_copper"):
                most = self.custom_most("silk_clearance")
                for one in silk:
                    seen = set()
                    for mask in self.state.near(side + ".Mask", one.shape.bounds, most + max(0, -self.board.mask_margin)):
                        if mask.thing is one.thing:
                            continue
                        if mask.kind != "pad":
                            self._silk_on_mask(one, mask)
                        elif id(mask.thing) not in seen:
                            seen.add(id(mask.thing))
                            if id(mask.thing) not in bare:
                                bare[id(mask.thing)] = self._bare_pad(mask, side)
                            any(self._silk_on_mask(one, shape) for shape in bare[id(mask.thing)])  # (once is enough)
            if self.wants("silk_overlap"):
                order = {id(one): number for number, one in enumerate(silk)}
                for number, one in enumerate(silk):
                    for other in self.state.near(side + ".SilkS", one.shape.bounds, rules.silk_clearance):
                        if order[id(other)] > number:
                            self._silk_pair(one, other)
            if self.wants("silk_edge_clearance"):
                for one in silk:
                    self.near_edge(one, rules.silk_clearance, "silk_edge_clearance", "silk_clearance",
                                   lambda gap, want, one=one: tr("{item} runs over the board's edge.", item=big(self.called(one))))

    def _silk_and_real_mask(self, side, silk):
        """With a smallest width given for the mask it is taken as it is made: openings with their margin, and what is too
        narrow between two of them is gone too."""
        web = self.board.mask_min_width
        for one in silk:
            near = [mask for mask in self.state.near(side + ".Mask", one.shape.bounds, web) if mask.thing is not one.thing]
            if not near:
                continue
            hit = next((mask for mask in near if _overlap(one.shape, mask.shape)), None)
            if hit is None:
                close = [mask for mask in near if any(
                    mask is not other and geom.closer(mask.shape, other.shape, web - EPSILON) is not None for other in near)]
                if close:
                    grown = poly.union(*(poly.offset([_polygon(mask.shape)], web // 2) for mask in close))
                    if any(_overlap(one.shape, geom.area(piece)) for piece in poly.offset(grown, -(web // 2))):
                        hit = min(close, key=lambda mask: geom.distance(one.shape, mask.shape))
            found = self.custom_limit("silk_clearance", one, hit, one.layer) if hit is not None else None
            if hit is not None:
                self.add("silk_over_copper", tr("{print} runs over the opening of the solder mask at {pad}, where nothing is printed.",
                    print=big(self.called(one)), pad=self.called(hit)), [one.uid, hit.uid], geom.nearest(one.shape, hit.shape), one.layer, 0,
                    0, found and found[0].severity or None)

    @staticmethod
    def _bare_pad(mask, side):
        """The pad itself counts, not the margin that the mask leaves around it (KiCad 10 measures so too)."""
        pad, owner = mask.thing, mask.owner
        shapes = items.pad_shapes(pad, place.pad_matrix(owner, pad), 0, layer=side + ".Cu")
        return [items.Item(mask.uid, mask.net, "pad", shape, owner, pad, mask.layer) for shape in shapes]

    def _silk_on_mask(self, silk, mask):
        want, level = 0, None  # (the smallest distance of the board's rules is between two prints)
        found = self.custom_limit("silk_clearance", silk, mask, silk.layer)
        if found is not None and found[1].min is not None:
            want, level = found[1].min, found[0].severity or None
        gap = geom.closer(silk.shape, mask.shape, want - EPSILON) if want > EPSILON else (
            0 if _overlap(silk.shape, mask.shape) else None)
        if gap is not None:
            self.add("silk_over_copper", tr("{print} runs over {pad}, where nothing is printed.", print=big(self.called(silk)), pad=self.called(mask)),
                     [silk.uid, mask.uid], geom.nearest(silk.shape, mask.shape), silk.layer, max(gap, 0), want, level)
        return gap is not None

    def _silk_pair(self, a, b):
        if a.thing is b.thing:
            return
        if a.owner is b.owner and (a.kind == b.kind != "text" or not {a.kind, b.kind} & {"text", "pad"}):
            return  # the lines of one drawing
        want, level = self.rules.silk_clearance, None
        found = self.custom_limit("silk_clearance", a, b, a.layer)
        if found is not None and found[1].min is not None:
            want, level = found[1].min, found[0].severity or None
        gap = geom.closer(a.shape, b.shape, want - EPSILON) if want > EPSILON else (0 if _overlap(a.shape, b.shape) else None)
        if gap is not None:
            self.add("silk_overlap", tr("{one} and {two} are printed over each other.", one=big(self.called(a)), two=self.called(b)),
                     [a.uid, b.uid], geom.nearest(a.shape, b.shape), a.layer, max(gap, 0), want, level)

    def on_mask(self):
        """solder_mask_bridge: one opening of the mask that shows copper of two nets."""
        web = self.board.mask_min_width
        reach = int(self._project_mm("solder_mask_to_copper_clearance"))
        free = any("allow_soldermask_bridges_in_footprints yes" in one for one in self.board.setup_extra)
        for side in ("F", "B"):
            self.step(None, "the solder mask")  # no-tr
            openings = self.state.on(side + ".Mask")
            order = {id(one): number for number, one in enumerate(openings)}
            alone = {id(one) for one in openings if self._only_an_opening(one, side)}
            for number, one in enumerate(openings):
                for other in self.state.near(side + ".Mask", one.shape.bounds, web):
                    if order[id(other)] > number and not {id(one), id(other)} & alone:
                        self._mask_pair(one, other, side, web, free, _thin_mask)
                under = self.state.near(side + ".Cu", one.shape.bounds, reach)
                if id(one) in alone:
                    beside = [other for other in self.state.near(side + ".Mask", one.shape.bounds, web) if id(other) not in alone]
                    self._mask_over(one, [(other, reach) for other in under] + [(other, web) for other in beside], side, free)
                    continue
                for other in under:
                    if other.kind != "pad" or side + ".Mask" not in self.node(other).layers:
                        self._mask_pair(one, other, side, reach, free, _open_mask)

    def _only_an_opening(self, item, side):
        """Is it an opening with no copper of its own (drawn on the mask, or a pad that is on the mask alone)?"""
        return not item.net and (item.kind == "graphic" and item.thing.layer.endswith(".Mask")
                                 or item.kind == "pad" and side + ".Cu" not in self.node(item).layers)

    def _mask_over(self, opening, under, side, free):
        """An opening alone joins nothing: it has to bare copper of two nets, or run into another net's opening."""
        first = None
        if opening.owner is not None and any("allow_soldermask_bridges" in one for one in opening.owner.extra):
            return  # a jumper for solder: that is what it is for
        if opening.owner is not None and free:
            under = [pair for pair in under if pair[0].owner is not opening.owner]
        seen = set()
        for one, reach in under:
            if one.thing is opening.thing or not one.net or one.net in seen or _bare_hole(one):
                continue
            if (geom.closer(opening.shape, one.shape, reach - EPSILON) if reach > EPSILON else 0 if _overlap(opening.shape, one.shape) else None) is None:
                continue
            seen.add(one.net)
            if first is None:
                first = one
            elif not self.tied(first, one):
                self.add("solder_mask_bridge", tr("The opening of the solder mask of {opening} bares both {one} and {two}: solder may join them.",
                    opening=self.called(opening), one=self.called(first), two=self.called(one)), [opening.uid, first.uid, one.uid],
                    geom.nearest(opening.shape, one.shape), side + ".Mask", 0, reach)

    def _project_mm(self, key):
        found = self.rules.project.get("board", {}).get("design_settings", {}).get("rules", {}).get(key, 0)
        return (found or 0) * 1_000_000

    def _mask_pair(self, a, b, side, reach, free, words):
        if a.thing is b.thing or (a.net == b.net and a.net):
            return
        if _bare_hole(a) or _bare_hole(b):
            return  # nothing there that solder could stick to
        if not a.net or not b.net:
            if a.kind != "pad" and b.kind != "pad":
                return
            if a.owner is b.owner and a.owner is not None and a.net == b.net and (
                    a.kind != b.kind or a.thing.number and a.thing.number == b.thing.number):
                return  # one pad made of pieces (two free pins beside each other are two things)
            if a.kind == "graphic" and not a.net and b.kind != "zone" or b.kind == "graphic" and b.layer.endswith(".Mask"):
                return
        if a.owner is not None and a.owner is b.owner and (
                free or any("allow_soldermask_bridges" in one for one in a.owner.extra)):
            return
        if self.tied(a, b):
            return
        gap = geom.closer(a.shape, b.shape, reach - EPSILON) if reach > EPSILON else (0 if _overlap(a.shape, b.shape) else None)
        if gap is not None:
            self.add("solder_mask_bridge", words(self.called(a), self.called(b)), [a.uid, b.uid],
                     geom.nearest(a.shape, b.shape), side + ".Mask", max(gap, 0), reach)

    # --------------------------------------------------------------------- lengths and pairs (custom rules only)
    def on_lengths(self):
        """length_out_of_range, skew_out_of_range, too_many_vias, track_segment_length and the two rules of pairs: only
        a custom rule asks for them."""
        if not any(self.custom.of(kind) for kind in LENGTH_KINDS):
            if not self.rules.clearance or not self.wants("diff_pair_gap_out_of_range"):
                return  # (the board's least clearance is a pair's least gap)
        self.step(None, "lengths")
        tracks, vias = {}, {}
        for layer in self.copper:
            for item in self.state.on(layer):
                if item.net and item.kind in ("track", "arc"):
                    tracks.setdefault(item.net, []).append((item, _track_length(item.thing)))
                elif item.net and item.kind == "via":
                    vias.setdefault(item.net, {})[item.uid] = item
        for pieces in tracks.values():
            for item, long in pieces:
                spot = ((item.thing.x1 + item.thing.x2) // 2, (item.thing.y1 + item.thing.y2) // 2)
                self._between(item, "track_segment_length", 0, long, "track_segment_length",
                              lambda item: tr("The length of {item}", item=item), item.layer, spot)
        totals = {}
        for net, pieces in tracks.items():
            total = sum(long for _item, long in pieces) + sum(self._via_height(via) for via in vias.get(net, {}).values())
            totals[net] = pieces[0][0], total
        for net, (item, total) in totals.items():
            ends = [pad.uid for one in self.board.footprints for pad in one.pads if pad.net == net]
            self._long(net, item, total, ends or [item.uid])
            found = self.custom_limit("via_count", item)
            count = len(vias.get(net, ()))
            if found is not None and found[1].max is not None and count > found[1].max:
                self.add("too_many_vias", trn("The net {net} has {n} vias; at most {limit} are allowed.", "The net {net} has {n} vias; at most {limit} are allowed.", count, net=net, limit="%d" % found[1].max),
                         [item.uid], item.shape.points[0], item.layer, count, found[1].max, found[0].severity or None)
        self._skews(totals)
        for net in sorted(tracks):
            other = pair_partner(net)
            if other in tracks and net < other:
                self._pair(net, other, tracks[net], tracks[other])

    def _via_height(self, item):
        """How far the signal goes through a via: from the first to the last layer that something of the net joins it on."""
        rules = self.rules.project.get("board", {}).get("design_settings", {}).get("rules", {})
        if not rules.get("use_height_for_length_calcs", True):
            return 0
        used = []
        for layer in self.copper:
            for other in self.state.near(layer, item.shape.bounds):
                if other.net == item.net and other.kind != "via" and geom.touches(other.shape, item.shape):
                    used.append(layer)
                    break
        if len(used) < 2:
            return 0
        names = [one.name for one in self.board.stack]
        if used[0] not in names or used[-1] not in names:
            return self.board.thickness * (self.copper.index(used[-1]) - self.copper.index(used[0])) // max(1, len(self.copper) - 1)
        return sum(one.thickness for one in self.board.stack[names.index(used[0]) : names.index(used[-1]) + 1])

    def _long(self, net, item, value, uids):
        """length_out_of_range of one net."""
        found = self.custom_limit("length", item)
        if found is None:
            return
        low, high, level = found[1].min, found[1].max, found[0].severity or None
        if low is not None and value < low - EPSILON:
            limit = low
            text = tr("The net {net} is {length} long; at least {limit} is needed.", net=net, length=self.size(value), limit=self.size(low))
        elif high is not None and value > high + EPSILON:
            limit = high
            text = tr("The net {net} is {length} long; at most {limit} is allowed.", net=net, length=self.size(value), limit=self.size(high))
        else:
            return
        self.add("length_out_of_range", text, uids, item.shape.points[0], item.layer, value, limit, level)

    def _skews(self, totals):
        """How much shorter each net of a rule is than the longest of them."""
        groups = {}
        for net, (item, total) in totals.items():
            found = self.custom_limit("skew", item)
            if found is not None and found[1].max is not None:
                pair = pair_base(net) if "within_diff_pairs" in found[1].words else ""
                if pair or "within_diff_pairs" not in found[1].words:
                    groups.setdefault((id(found[0]), pair), []).append((total, net, item, found))
        for group in groups.values():
            longest, name = max((total, net) for total, net, _item, _found in group)
            for total, net, item, (rule, limit) in group:
                if longest - total > limit.max + EPSILON:
                    self.add("skew_out_of_range", tr("The net {net} is {length} shorter than {longest}; at most {limit} is allowed.",
                        net=net, length=self.size(longest - total), longest=name, limit=self.size(limit.max)), [item.uid], item.shape.points[0], item.layer,
                        longest - total, limit.max, rule.severity or None)

    def _pair(self, net, other, mine, theirs):
        """The gap between the two tracks of a pair where they run beside each other, and how much of them does not (for
        each rule by itself: one for the outer layers does not see the inner ones)."""
        coupled, first, lengths = {}, {}, {}
        asks = bool(self.custom.of("diff_pair_uncoupled"))
        for group, partner in ((mine, theirs[0][0]), (theirs, mine[0][0])):
            for item, long in group:
                found = self.custom_limit("diff_pair_uncoupled", item, partner, item.layer) if asks else None
                if found is not None and found[1].max is not None and item.kind == "track":
                    lengths.setdefault(id(found[0]), (found, {}))[1].setdefault(item.net, []).append((long, item))
        for item, _long in mine:
            best = None
            for two, _length in theirs:
                if two.layer == item.layer and item.kind == two.kind == "track":
                    found = _beside(item.thing, two.thing)
                    if found is not None and (best is None or found[0] < best[0]) and self._see_each_other(item, two, found[2]):
                        best = found + (two,)
            if best is None:
                continue
            gap, along, _way, two = best
            rule = self.custom_limit("diff_pair_uncoupled", item, two, item.layer) if asks else None
            if rule is not None:
                coupled[id(rule[0])] = coupled.get(id(rule[0]), 0) + along
                first.setdefault(id(rule[0]), (item, two))
            found = self.custom_limit("diff_pair_gap", item, two, item.layer)
            low, high = (found[1].min, found[1].max) if found is not None else (self.rules.clearance, None)
            level = found[0].severity or None if found is not None else None
            if low is not None and gap < low - EPSILON or high is not None and gap > high + EPSILON:
                near = low is not None and gap < low
                if near:
                    text = tr("The tracks of the pair {net} / {other} are {gap} apart; at least {limit} is needed.",
                              net=net, other=other, gap=self.size(gap), limit=self.size(low))
                else:
                    text = tr("The tracks of the pair {net} / {other} are {gap} apart; at most {limit} is allowed.",
                              net=net, other=other, gap=self.size(gap), limit=self.size(high))
                self.add("diff_pair_gap_out_of_range", text,
                    [item.uid, two.uid], geom.nearest(item.shape, two.shape), item.layer, gap, low if near else high, level)
        for key, ((rule, limit), nets) in lengths.items():
            apart = max(sum(long for long, _item in there) for there in nets.values()) - coupled.get(key, 0)
            if apart > limit.max + EPSILON:
                one, two = first.get(key) or (nets.get(net, mine)[0][-1 if net in nets else 0], nets.get(other, theirs)[0][-1 if other in nets else 0])
                self.add("diff_pair_uncoupled_length_too_long", tr("The pair {net} / {other} runs apart for {length}; at most {limit} is allowed.",
                    net=net, other=other, length=self.size(apart), limit=self.size(limit.max)), [one.uid, two.uid], one.shape.points[0], one.layer,
                    apart, limit.max, rule.severity or None)

    def _see_each_other(self, one, two, way):
        """Is there no other track, no via and nothing of another net between the two (at the middle of where they are
        beside each other)?"""
        ray = Shape(way, 0)
        for other in self.state.near(one.layer, ray.bounds, 0):
            if other.thing is one.thing or other.thing is two.thing or other.kind == "zone":
                continue
            if (other.kind in ("track", "via") or other.net not in (one.net, two.net)) and geom.touches(ray, other.shape):
                return False
        return True

    def on_physical(self):
        """The two "physical" clearances of custom rules, which count between things of one net too (KiCad names what it
        finds clearance and hole_clearance)."""
        most = self.custom_most("physical_clearance")
        for layer in self.copper if most and self.wants("clearance") else ():
            self.step(None, "physical clearance")  # no-tr
            there = self.state.on(layer)
            order = {id(one): number for number, one in enumerate(there)}
            for number, one in enumerate(there):
                for other in self.state.near(layer, one.shape.bounds, most):
                    if order[id(other)] > number and other.thing is not one.thing:
                        self._physical(one, other, layer, "physical_clearance", "clearance", most)
        most = self.custom_most("physical_hole_clearance")
        if most and self.wants("hole_clearance"):
            for hole in self.state.on("holes"):
                for layer in self.copper:
                    for other in self.state.near(layer, hole.shape.bounds, most):
                        if other.thing is not hole.thing:
                            self._physical(hole, other, layer, "physical_hole_clearance", "hole_clearance", most)

    def _physical(self, a, b, layer, kind, rule, most):
        gap = geom.closer(a.shape, b.shape, most - EPSILON)
        if gap is None or gap <= 0 and a.net == b.net:
            return
        found = self.custom_limit(kind, a, b, layer)
        if found is not None and found[1].min is not None and gap < found[1].min - EPSILON:
            self.add(rule, tr("{one} and {two} are {gap} apart; {limit} is needed.",
                one=big(self.called(a)), two=self.called(b), gap=self.size(max(gap, 0)), limit=self.size(found[1].min)),
                [a.uid, b.uid], geom.nearest(a.shape, b.shape), layer, max(gap, 0), found[1].min, found[0].severity or None)

    # ----------------------------------------------------------------------------------------- against the schematic
    def on_schematic(self):
        """missing_footprint, extra_footprint, duplicate_footprints, net_conflict, footprint_symbol_mismatch and
        footprint_symbol_field_mismatch, and footprint_type_mismatch, which needs the board alone."""
        for one in self.board.footprints:
            real = _packages_kind(one)
            if one.kind and real and real != one.kind:
                name = one.reference or one.name
                text = (tr("{part} is marked as a surface-mount part, but its pads are through-hole.", part=name) if real == "through_hole"
                        else tr("{part} is marked as a through-hole part, but its pads are surface-mount.", part=name))
                self.add("footprint_type_mismatch", text, [one.uid], (one.x, one.y))
        schematic = self.design.schematic
        if not self.wants(*PARITY_RULES) or schematic is None or not any(sheet.symbols for sheet in schematic.sheets.values()):
            return
        self.step(None, "board and schematic")  # no-tr
        nets = self.netlist if self.netlist is not None else netlist.build(schematic)
        from .sync import matches  # (what an Update PCB would take for the same part)

        first = {}
        for one in self.board.footprints:
            name = one.reference
            if not name or one.board_only:
                continue
            if name in first:
                self.add("duplicate_footprints", tr("There are two parts called {part} on the board.", part=name),
                         [first[name].uid, one.uid], (one.x, one.y))
            first.setdefault(name, one)
        matched = matches(nets, self.board)
        known = {id(one) for one in matched.values()}
        for one in self.board.footprints:
            if id(one) not in known and not one.board_only and first.get(one.reference, one) is one:
                self.add("extra_footprint", tr("{part} is on the board, but not in the schematic.", part=one.reference or one.name),
                         [one.uid], (one.x, one.y))
        for name, part in nets.parts.items():
            one = matched.get(name)
            if one is not None and not part.on_board:
                self.add("extra_footprint", tr("{part} is on the board; the schematic says it does not belong there.", part=name), [one.uid], (one.x, one.y))
            elif one is not None:
                self._against(name, part, one, nets)
            elif part.on_board:
                self.add("missing_footprint", tr("{part} ({part_value}) is in the schematic, but not on the board.", part=name, part_value=part.value or tr("no value")),
                         [part.path.rsplit("/", 1)[-1]])

    def _against(self, name, part, one, nets):
        spot = (one.x, one.y)
        wrong = []
        if part.footprint and part.footprint not in (one.id, one.name):
            wrong.append(tr("the package is {package} and the schematic asks for {wanted}", package=one.id, wanted=part.footprint))
        if one.value != part.value:
            if one.value and part.value:
                wrong.append(tr("the value is {board_value} and the schematic says {wanted}", board_value=one.value, wanted=part.value))
            elif part.value:
                wrong.append(tr("the value is empty and the schematic says {wanted}", wanted=part.value))
            else:
                wrong.append(tr("the value is {board_value} and the schematic says nothing", board_value=one.value or "empty"))
        if one.fitted != part.fitted:
            wrong.append(tr("fitted or not is not the same"))
        if one.in_bom != part.in_bom:
            wrong.append(tr("in the parts list or not is not the same"))
        if wrong:
            self.add("footprint_symbol_mismatch", tfmt("{part}: {differences}.", part=name, differences=tjoin("; ", wrong)), [one.uid], spot)
        differ = []
        for field, value in dict(part.fields, Datasheet=part.datasheet, Description=part.description).items():
            if (field_value(one, field) or "~").strip() != (value or "~").strip():  # ("~": KiCad's way to write "nothing")
                differ.append(field)
        if differ:
            self.add("footprint_symbol_field_mismatch", trn("{part}: {fields} is not as in the schematic.", "{part}: {fields} are not as in the schematic.", len(differ),
                part=name, fields=", ".join(differ)), [one.uid], spot)
        there = {pad.number for pad in one.pads}
        for pad in one.pads:
            if not pad.number:
                continue
            want = nets.pads.get((name, pad.number), "")
            if want.startswith("unconnected-") and re.fullmatch(re.escape(want) + r"_\d+", pad.net):
                continue  # one more pad of the same number: each is a net of its own
            if pad.net != want:
                if pad.net and want:
                    text = tr("Pad {number} of {part} is on {net}; the schematic says {wanted}.", number=pad.number, part=name, net=pad.net, wanted=want)
                elif want:
                    text = tr("Pad {number} of {part} is on no net; the schematic says {wanted}.", number=pad.number, part=name, wanted=want)
                else:
                    text = tr("Pad {number} of {part} is on {net}; the schematic says no net.", number=pad.number, part=name, net=pad.net)
                self.add("net_conflict", text, [pad.uid], place.pad_position(one, pad))
        for (reference, number), net in nets.pads.items():
            if reference == name and number not in there:
                text = (tr("{part} has no pad {number}, which the schematic puts on {net}.", part=name, number=number, net=net) if net
                        else tr("{part} has no pad {number}, which the schematic puts on no net.", part=name, number=number))
                self.add("net_conflict", text,
                         [one.uid], spot)

    def texts_of(self):
        """[(uid, the Graphic or Field, its text, its layer, (x, y), the footprint or None)] of everything written."""
        for one in self.board.graphics:
            if one.kind in ("text", "textbox") and not one.hidden:
                yield one.uid, one, one.text, one.layer, one.points[0] if one.points else (0, 0), None
        for footprint in self.board.footprints:
            matrix = place.footprint_matrix(footprint)
            for number, one in enumerate(footprint.graphics):
                if one.kind in ("text", "textbox") and not one.hidden:
                    spot = place.apply(matrix, *one.points[0]) if one.points else (footprint.x, footprint.y)
                    yield one.uid or "%s/g%d" % (footprint.uid, number), one, one.text, one.layer, spot, footprint
            for one in footprint.fields:
                if not one.hidden and one.value:
                    yield one.uid or "%s/%s" % (footprint.uid, one.name), one, one.value, one.layer, place.apply(matrix, one.x, one.y), footprint

    def on_texts(self):
        from . import stroke_font
        from .model import TextStyle

        for one in self.board.graphics:
            if one.kind == "other" and one.text == "dimension" and one.layer == "Edge.Cuts":
                self.add("text_on_edge_cuts", tr("A dimension is on the layer of the board's edge."), [one.uid],
                         _place_in(one), one.layer)
        for uid, one, text, layer, spot, footprint in self.texts_of():
            style = one.style or TextStyle()
            shown = items.shown_text(text, self.board, footprint)
            called = (tr('The text "{text}"', text=shown[:30]) if footprint is None
                      else tr('The text "{text}" of {part}', text=shown[:30], part=footprint.reference))
            if "${" in shown:
                self.add("unresolved_variable", tr("{text} has a variable that nothing fills in.", text=called), [uid], spot, layer)
            if layer == "Edge.Cuts":
                self.add("text_on_edge_cuts", tr("{text} is on the layer of the board's edge.", text=called), [uid], spot, layer)
            if layer.endswith(".SilkS"):
                high, thick = style.height, stroke_font.thickness(style)
                fake = items.Item(uid, "", "text", Shape((spot,)), footprint, one, layer)
                self._between(fake, "text_height", self.rules.text_height, high, "text_height",
                              lambda item: tr("The height of {item}", item=item), layer, spot)
                if not style.face:
                    self._between(fake, "text_thickness", self.rules.text_thickness, thick, "text_thickness",
                                  lambda item: tr("The line of {item}", item=item), layer, spot)
            if layer in ("F.Cu", "F.SilkS", "F.Mask", "F.Fab") and style.mirror:
                self.add("mirrored_text_on_front_layer", tr("{text} is mirrored, but on the front.", text=called), [uid], spot, layer)
            if layer in ("B.Cu", "B.SilkS", "B.Mask", "B.Fab") and not style.mirror:
                self.add("nonmirrored_text_on_back_layer", tr("{text} is on the back, but not mirrored.", text=called), [uid], spot, layer)

    def on_outline(self):
        _polygons, problems = items.outline(self.board)
        for one in problems:
            self.add("invalid_outline", one.text, list(one.uids), one.place, "Edge.Cuts", one.gap or None)


# ------------------------------------------------------------------------------------------------ small helpers
def _short(value, digits):
    return ("%.*f" % (digits, value)).rstrip("0").rstrip(".") or "0"


def _ring_of(item):
    return tr("The ring round the hole of {item}", item=item)


def _thin_mask(one, two):
    return tr("The solder mask between {one} and {two} is missing or too thin: solder may join them.", one=one, two=two)


def _open_mask(one, two):
    return tr("The opening of the solder mask of {opening} lies over {other}: solder may join them.", opening=one, other=two)


def _cross(a, b):
    """The middle lines of two straight tracks meet."""
    num, _den = geom._edge_edge((a.x1, a.y1, a.x2, a.y2), (b.x1, b.y1, b.x2, b.y2))
    return num == 0


def _overlap(a, b):
    """They share more than a border: at least half a micrometre deep."""
    if not geom.touches(a, b):
        return False
    if a.radius > EPSILON:
        return geom.touches(a.grown(-EPSILON), b)
    if b.radius > EPSILON:
        return geom.touches(a, b.grown(-EPSILON))
    if not a.filled or not b.filled:
        return True
    if len(a.points) + len(b.points) > 300:  # a pour: ask with the other one, drawn in by that much
        small, big = sorted((a, b), key=lambda one: len(one.points) + sum(map(len, one.holes)))
        return any(geom.touches(geom.area(part), big) for part in poly.offset([_polygon(small)], -EPSILON))
    shared = poly.intersection([_polygon(a)], [_polygon(b)])
    return poly.area(shared) > 1e6


def _polygon(shape):
    return geom.polygon(shape, 5_000, False)



def _deep(shape, x, y):
    """How far a point is inside a shape (below zero: outside)."""
    far = math.sqrt(min(geom._place_on(x, y, edge)[0] for edge in shape.edges))
    if shape.filled:
        return far + shape.radius if geom._in_area(shape, x, y) else shape.radius - far
    return shape.radius - far


def annular_ring(pad):
    """The narrowest copper round a pad's hole; below zero: the hole is not all in the copper; None: no copper."""
    hole = items.hole_shape(pad)
    if hole is None:
        return None
    shapes = items.pad_shapes(pad)
    if not shapes:
        return None
    return round(min(max(_deep(one, x, y) for one in shapes) for x, y in hole.points) - hole.radius)


def drilled_away(pad):
    """Nothing is left of the pad's copper."""
    hole = items.hole_shape(pad)
    shapes = items.pad_shapes(pad)
    if hole is None or not shapes:
        return False
    return all(_deep(hole, x, y) >= shape.radius for shape in shapes for x, y in shape.points)


def spokes(pad, fill, gap):
    """In how many places the pour comes to the pad across its thermal gap; None: it lies all round it (no gap)."""
    ring = geom.polygon(pad.grown(max(gap // 2, 1)), 20_000, True)[0]
    crossings = 0
    for a, b in zip(ring, ring[1:] + ring[:1]):
        box = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        for ax, ay, bx, by in fill.edges_near(box):
            # each end counts on one side only, so that a corner on the line is one crossing or none
            one = (b[0] - a[0]) * (ay - a[1]) - (b[1] - a[1]) * (ax - a[0]) > 0
            two = (b[0] - a[0]) * (by - a[1]) - (b[1] - a[1]) * (bx - a[0]) > 0
            if one == two:
                continue
            three = (bx - ax) * (a[1] - ay) - (by - ay) * (a[0] - ax) > 0
            four = (bx - ax) * (b[1] - ay) - (by - ay) * (b[0] - ax) > 0
            crossings += three != four
    if not crossings:
        return None
    return (crossings + 1) // 2


def _track_length(track):
    if not track.mid:
        return math.hypot(track.x2 - track.x1, track.y2 - track.y1)
    chain = geom.arc_points((track.x1, track.y1), track.mid, (track.x2, track.y2), 10)
    return sum(math.dist(a, b) for a, b in zip(chain, chain[1:]))


def _beside(one, two):
    """(gap, length, the way across in the middle) where two straight tracks run beside each other, or None."""
    ux, uy, vx, vy = one.x2 - one.x1, one.y2 - one.y1, two.x2 - two.x1, two.y2 - two.y1
    long, other = math.hypot(ux, uy), math.hypot(vx, vy)
    if not long or not other or abs(ux * vy - uy * vx) > 0.001 * long * other:
        return None
    ends = sorted(((two.x1 + k * vx - one.x1) * ux + (two.y1 + k * vy - one.y1) * uy) / long for k in (0, 1))
    along = min(long, ends[1]) - max(0, ends[0])
    if along <= 0:
        return None
    across = (ux * (two.y1 - one.y1) - uy * (two.x1 - one.x1)) / long
    middle = (min(long, ends[1]) + max(0, ends[0])) / 2 / long
    x, y = one.x1 + ux * middle, one.y1 + uy * middle
    way = ((round(x), round(y)), (round(x - uy / long * across), round(y + ux / long * across)))
    return abs(across) - (one.width + two.width) / 2, along, way


def _packages_kind(footprint):
    """What the pads of a package say of it: "through_hole", "smd" or ""."""
    kinds = {pad.kind for pad in footprint.pads}
    return "through_hole" if "thru" in kinds else "smd" if "smd" in kinds else ""


def pieces_of_pad(state, footprint, pad, layer):
    """How many separate areas a pad's copper is made of."""
    shapes = [item.shape for item in state.of(footprint.uid) if item.thing is pad and item.layer == layer]
    groups = []
    for shape in shapes:
        joined = [group for group in groups if any(geom.touches(shape, other) for other in group)]
        groups = [group for group in groups if group not in joined] + [[shape] + [one for group in joined for one in group]]
    return len(groups)


def _bare_hole(item):
    """A hole without copper round it."""
    if item.kind not in ("pad", "npth"):
        return False
    pad = item.thing
    return pad.kind == "npth" and pad.width <= pad.drill and pad.height <= (pad.drill_height or pad.drill)


def _right_way(polygon):
    """The polygon as a Shape whose rings all have the copper on the same hand."""
    rings = [ring if (poly.ring_area(ring) > 0) == (not number) else ring[::-1] for number, ring in enumerate(polygon)]
    return Shape(rings[0], 0, True, rings[1:])


def _cells_of(edge, size, more):
    """The squares of a grid that an edge comes within `more` of (and a few beside them)."""
    ax, ay, bx, by = edge
    if abs(by - ay) > abs(bx - ax):
        return [(x, y) for y, x in _cells_of((ay, ax, by, bx), size, more)]
    if ax > bx:
        ax, ay, bx, by = bx, by, ax, ay
    slope = (by - ay) / (bx - ax) if bx != ax else 0
    out = []
    for column in range((ax - more) // size, (bx + more) // size + 1):
        y1 = ay + slope * (max(column * size - more, ax) - ax)
        y2 = ay + slope * (min((column + 1) * size + more, bx) - ax)
        if y1 > y2:
            y1, y2 = y2, y1
        out += [(column, row) for row in range(int((y1 - more) // size), int((y2 + more) // size) + 1)]
    return out


def facing(shape, limit):
    """[(width, p, q)]: where two places p and q of the edge of a _right_way() shape have less than `limit` of copper
    between them. Not the tip of a corner: the way along the edge from one to the other is long enough that wide copper may lie
    beyond."""
    out, edges, cells = [], shape.edges, {}
    size = 2 * limit
    rings, starts, far = [], [], []  # each edge's ring; how far along it the edge starts; each ring's length
    known = set(edges)
    seam = [edge[2:] + edge[:2] in known for edge in edges]  # (a hole hangs on the outline by a cut there and back)
    for number, edge in enumerate(edges):
        for key in () if seam[number] else _cells_of(edge, size, 0):
            cells.setdefault(key, []).append(number)
        if not number or edge[:2] != edges[number - 1][2:]:
            far.append(0)
        rings.append(len(far) - 1)
        starts.append(far[-1])
        far[-1] += math.dist(edge[:2], edge[2:])
    for number, one in enumerate(edges):
        if seam[number]:
            continue
        ax, ay, bx, by = one
        ux, uy = bx - ax, by - ay
        seen = set()
        for key in _cells_of(one, size, limit):
            seen.update(cells.get(key, ()))
        for other in seen:
            if other <= number:
                continue
            two = edges[other]
            cx, cy, dx, dy = two
            # one lies on the copper's side of the other
            if ux * (cy - ay) <= uy * (cx - ax) and ux * (dy - ay) <= uy * (dx - ax):
                continue
            num, den = geom._edge_edge(one, two)
            if not num or num >= limit * limit * den:
                continue
            (px, py), (qx, qy) = geom.nearest_pair(Shape((one[:2], one[2:])), Shape((two[:2], two[2:])))
            if ux * (qy - py) <= uy * (qx - px) or (dx - cx) * (py - qy) <= (dy - cy) * (px - qx):
                continue
            if rings[number] == rings[other]:
                way = abs(starts[other] + math.dist(two[:2], (qx, qy)) - starts[number] - math.dist(one[:2], (px, py)))
                if min(way, far[rings[number]] - way) < 2 * limit:
                    continue
            out.append((math.dist((px, py), (qx, qy)), (px, py), (qx, qy)))
    return out


def _cut_to(ring, bounds):
    """What of a ring lies in an upright box (where it leaves the box it goes on along its sides)."""
    for axis, limit, sign in ((0, bounds[0], 1), (0, bounds[2], -1), (1, bounds[1], 1), (1, bounds[3], -1)):
        out = []
        if ring:
            a, inside = ring[-1], (ring[-1][axis] - limit) * sign >= 0
        for b in ring:
            now = (b[axis] - limit) * sign >= 0
            if now != inside:
                t = (limit - a[axis]) / (b[axis] - a[axis])
                over = round(a[1 - axis] + t * (b[1 - axis] - a[1 - axis]))
                out.append((over, limit) if axis else (limit, over))
            if now:
                out.append(b)
            a, inside = b, now
        ring = out
    return ring


def necks(shape, limit):
    """[((x, y), width)]: where a poured piece goes on through less than `limit` of copper: with the copper cut across
    there, a disc as wide as the limit has room on both sides. (What a dead end has of narrow copper leads nowhere. That
    the two sides also meet another way round does not help the current that goes through here.) Looked at in small
    windows round the places where the edge comes near itself: a plane may have 100,000 corners."""
    limit -= EPSILON
    if limit <= 0:
        return []
    whole = _right_way(_polygon(shape))
    out, taken = [], {}
    for wide, p, q in sorted(facing(whole, limit)):
        spot = (p[0] + q[0]) // 2, (p[1] + q[1]) // 2
        x, y = spot[0] // limit, spot[1] // limit
        if any(math.dist(spot, other) < limit for dx in (-1, 0, 1) for dy in (-1, 0, 1) for other in taken.get((x + dx, y + dy), ())):
            continue  # one more pair of corners at a place that is known
        reach = 4 * limit
        while True:
            leads = _leads_on(whole, p, q, reach, limit)
            if leads is not None or reach > 100 * limit:
                break
            reach *= 3  # (it goes on outside the window)
        if leads:
            taken.setdefault((x, y), []).append(spot)
            out.append((spot, wide))
    return out


def _leads_on(whole, p, q, reach, limit):
    """Is there wide copper on both sides of the line from p to q? None: not to be said, a narrow stretch goes on outside
    the window."""
    x, y = (p[0] + q[0]) // 2, (p[1] + q[1]) // 2
    window = (x - reach, y - reach, x + reach, y + reach)
    rings = [ring for ring in (_cut_to(list(ring), window) for ring in (whole.points, *whole.holes)) if len(ring) > 2]
    wide = math.dist(p, q)
    ux, uy = (q[0] - p[0]) / wide, (q[1] - p[1]) / wide
    more, thick = 2 * EPSILON, EPSILON  # the cut is a little longer than the place is wide, and 1 um thick
    corners = [(round(at[0] + ux * a - uy * b), round(at[1] + uy * a + ux * b))
               for at, a, b in ((p, -more, -thick), (q, more, -thick), (q, more, thick), (p, -more, thick))]
    parts = poly.difference(poly.clean(rings, "positive"), [[corners]])
    for side in (1, -1):
        near = Shape([(round(x - uy * side * 2 * thick), round(y + ux * side * 2 * thick))])
        part = next((one for one in parts if geom.closer(geom.area(one), near, thick) is not None), None)
        if part is None:
            return False
        if not any(poly.area([one]) > 0 for one in poly.offset([part], -(limit // 2), EPSILON)):
            x1, y1, x2, y2 = geom.area(part).bounds
            return None if x1 <= window[0] or y1 <= window[1] or x2 >= window[2] or y2 >= window[3] else False
    return True


# ------------------------------------------------------------------------------------------------- the check
_PARTS = (
    # (method, rules it finds, how long it takes against the others)
    ("on_outline", ("invalid_outline",), 1),
    ("on_copper", COPPER_RULES, 40),
    ("on_holes", ("hole_clearance", "hole_to_hole", "holes_co_located"), 8),
    ("on_edges", ("copper_edge_clearance",), 4),
    ("on_sizes", ("track_width", "via_diameter", "annular_width", "drill_out_of_range", "microvia_drill_out_of_range", "padstack_invalid"), 4),
    ("on_pads", ("padstack", "padstack_invalid", "item_on_disabled_layer"), 1),
    ("on_courtyards", ("courtyards_overlap", "malformed_courtyard", "missing_courtyard", "pth_inside_courtyard", "npth_inside_courtyard"), 3),
    ("on_keepouts", ("items_not_allowed",), 2),
    ("on_connections", ("unconnected_items", "track_dangling", "via_dangling", "isolated_copper"), 15),
    ("on_zones", ("zones_intersect", "starved_thermal", "connection_width"), 10),
    ("on_silk", ("silk_over_copper", "silk_overlap", "silk_edge_clearance"), 8),
    ("on_mask", ("solder_mask_bridge",), 4),
    ("on_texts", ("text_height", "text_thickness", "mirrored_text_on_front_layer", "nonmirrored_text_on_back_layer",
                  "text_on_edge_cuts", "unresolved_variable"), 1),
    ("on_lengths", ("length_out_of_range", "skew_out_of_range", "too_many_vias", "track_segment_length",
                    "diff_pair_gap_out_of_range", "diff_pair_uncoupled_length_too_long"), 1),
    ("on_physical", ("clearance", "hole_clearance"), 1),
    ("on_schematic", PARITY_RULES + ("footprint_type_mismatch",), 2),
)


def check(design, only=None, area=None, progress=None, cancel=None, unit="mm", state=None, wires=None, nets=None):
    """See the module's text. `only`: names of rules; `unit`: "mm" or "in" (the sentences then say mil). `state`, `wires`: an
    items.Items (with its texts) and a connect.Connections of the board as it is now, `nets`: the schematic's netlist, where they are there already."""
    checker = Checker(design, unit, state, wires)
    checker.area, checker.progress, checker.cancel, checker.netlist = area, progress, cancel, nets
    wanted = set(only) if only is not None else set(SEVERITIES)
    levels = {rule.severity for rule in checker.custom.rules if rule.severity}
    checker.only = {rule for rule in wanted if severity(design.rules, rule) != "ignore" or levels}
    out = Found()
    out.notes += checker.custom.problems
    out.notes += [tr('The net class "{class_name}" that {net} is given to does not exist.', class_name=name, net=net) for net, name in checker.nets.missing()]
    if any(not one.fresh and not one.keepout for one in design.board.zones):
        out.notes.append(tr("The pours are not of the board as it is now: pour them again (Ratsnest) before you trust this check."))
    parts = [(name, rules, load) for name, rules, load in _PARTS if checker.wants(*rules)]
    total, done = sum(load for _n, _r, load in parts) or 1, 0
    try:
        for name, _rules, load in parts:
            checker.done = done / total
            checker.share = load / total
            checker.step(0, name[3:])
            getattr(checker, name)()
            done += load
        checker.done, checker.share = 1.0, 0.0
        checker.step(0, "done")
    except Stopped:
        out.stopped = True
        out.notes.append(tr("The check was stopped before its end."))
    taken = _Accepted(design.rules)
    size = lambda one, value: "%d" % value if one.rule == "too_many_vias" else checker.size(value)  # noqa: E731
    let = {id(checker.found[key]) for key in checker.let}
    for one in sort(finding for finding in checker.found.values() if finding.rule in wanted):
        if id(one) in let or not taken.has(one):
            (out.accepted if id(one) in let else out).append(one)
            continue
        before = taken.measured.get(one.key())
        if worse(one, before):
            one.text = tjoin(" ", [one.text, tr("Accepted at {before}, now {now}.", before=size(one, before), now=size(one, one.value))])
            out.append(one)
        else:
            out.accepted.append(one)
    return out


# ------------------------------------------------------------------------------------------------------- live
class Live:
    """The check while things are being moved: it keeps the board's shapes and connections, and looks only at what was
    moved. Copper pours are left out (they are poured again when the thing is put down).

    A change of the rules, the layers, or of everything at once (undo) needs a new one."""

    def __init__(self, design, unit="mm"):
        self.design, self.unit = design, unit
        self.state = items.Items(design.board, ARC_ERROR)
        self.wires = connect.Connections(design.board, self.state)
        self._base = Checker(design, unit, self.state, self.wires, texts=False)
        self._most = self._base.most_clearance()
        self._base.edges()
        self._yards = None

    def _courtyards(self, moved):
        """All courtyards, those of the moved footprints made anew."""
        board = self.design.board
        if self._yards is None:
            self._yards = {}
            for one in items.courtyards(board)[0]:
                self._yards.setdefault(one.owner.uid, []).append(one)
        for one in board.footprints:
            if one.uid in moved:
                self._yards[one.uid] = [
                    items.Item(one.uid, "", "courtyard", geom.area(polygon), one, one, name)
                    for side, name in (("front", "F.CrtYd"), ("back", "B.CrtYd")) for polygon in items.courtyard(one, side)[0]]
        there = {one.uid for one in board.footprints}
        return [one for uid, yards in self._yards.items() if uid in there for one in yards]

    def update(self, uids):
        """These are new, were changed or are gone; nothing is checked."""
        self.wires.update(uids)

    def moved(self, uids, update=True):
        """[Finding] of what these footprints, tracks and vias (their uids) are doing wrong where they are now."""
        moved = set(uids)
        if update:
            self.wires.update(moved)
        look = self._base
        look.found, look._nodes, look._shapes, look.let = {}, {}, {}, set()
        look._courtyards, look.env = (self._courtyards(moved), []), _Env(look)
        state, most = self.state, self._most
        order = {}
        for uid in moved:
            for item in state.of(uid):
                order[id(item)] = len(order)
        for uid in moved:
            there = state.of(uid)
            look.sizes([one for one in there if one.layer.endswith((".Cu", "holes"))])
            for item in there:
                mine = order[id(item)]
                if item.layer == "holes":
                    look.hole_and_copper(item, pours=False)
                    for other in state.near("holes", item.shape.bounds, self.design.rules.hole_to_hole):
                        if order.get(id(other), -1) < mine:
                            look.hole_and_hole(item, other, self.design.rules.hole_to_hole)
                elif item.layer.endswith(".Cu") and item.kind != "zone":
                    look.edge_of(item)
                    for other in state.near(item.layer, item.shape.bounds, most):
                        if other.kind == "zone" or (item.net and other.net == item.net) or order.get(id(other), -1) >= mine:
                            continue
                        look.copper_pair(item, other, item.layer, most)
                    for other in state.near("holes", item.shape.bounds, self.design.rules.hole_clearance):
                        if order.get(id(other), -1) < 0:
                            look.hole_and_copper_pair(other, item)
        yards = look._courtyards[0]
        for a in yards:
            if a.owner.uid not in moved:
                continue
            for b in yards:
                if a.layer == b.layer and (b.owner.uid not in moved or b.owner.uid < a.owner.uid):
                    look.yard_pair(a, b)
        look.on_keepouts(moved)
        return sort(look.found.values())


def live(design, moved_items):
    """One look at the things with these uids (or the things themselves). For more than one look keep a Live."""
    return Live(design).moved([getattr(one, "uid", one) for one in moved_items], update=False)


__all__ = ["check", "live", "Live", "Checker", "Found", "SEVERITIES", "NOT_CHECKED", "EPSILON", "accept", "accepted", "remember", "severity", "LIVE_RULES"]
