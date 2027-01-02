# SPDX-License-Identifier: LGPL-2.1-or-later
"""Copper pours: what a zone's area is filled with once everything else has its room.

    report = pour.fill(design)                     # every zone of the board: zone.filled, zone.fresh
    report = pour.fill(design, [zone])             # this one, and those that make room for it
    pour.fill(design, progress=lambda done, all, text: ..., cancel=lambda: stop)    # stopped: nothing is changed

The rules are KiCad's, found out by letting kicad-cli fill small boards (the numbers are in the tests):

- The zone with the higher priority comes first; with the same priority, the one with the bigger uid.
- Room for other nets: netrules.clearance() with the zone's own as a lower bound; for bare holes and the holes of other
  nets the board's hole clearance; for the board's edge its edge clearance, measured from the middle of the line. A higher
  zone of another net keeps its clearance too, one of the same net is joined.
- What is thinner than the zone's minimum width is left out, and corners come out as round as that width.
- Pads of the zone's net: spokes over a gap ("thermal"), whole ("solid"), or apart ("none"); the pad's own word comes
  first, then its footprint's, then the zone's. Vias and tracks are always joined. A spoke is only made where it
  reaches copper.
- Islands are pieces that hang on no pad, not even by a via and another layer. Where a zone has no piece at all on a layer
  that hangs on a pad, all of them stay.

How: the copper is shrunk by half the minimum width while everything is cut out of it (each thing that keeps its distance
grown by that much more), then grown back. So a pour is never nearer to anything than it may be: every point of it is
within half the width of a point that is farther from there by just that."""

import dataclasses
import math
from dataclasses import dataclass, field

from . import geom, items, netrules, place, poly
from .geom import Shape
from .model import some as some_of
from ..i18n import tr

LAP = 2_000  # nm: so far two pours of one net lie over each other
SAFE = 500  # nm: so much more than asked for is kept (KiCad's own fills do the same)
OVER = 5_000  # nm: so far a spoke reaches into the copper, twice
_MANY = poly._MANY


def _half(zone):
    """Half the minimum width, a little less, so that what is just as wide as it may be stays."""
    return max(2_000, zone.min_width // 2 - 1_000)


class Stopped(Exception):
    """The person has pressed Cancel."""


@dataclass
class Report:
    """What fill() has done. `notes`: sentences for the person. `zones`: the uids that were filled. `stopped`: it was
    cancelled and nothing is changed."""

    notes: list = field(default_factory=list)
    zones: list = field(default_factory=list)
    stopped: bool = False


# ------------------------------------------------------------------------------------------------ the outline
def _teardrop(zone):
    """A teardrop at a pad that KiCad drew (it is a small zone): two of them may lie over each other."""
    return any("(teardrop" in text for text in zone.extra)


def rank(zone):
    """Zones are filled from the biggest rank down."""
    return zone.priority, zone.uid


def _corner(ring, kind, radius, error):
    """The ring with its outer corners cut or rounded."""
    if poly.ring_area(ring) < 0:
        ring = ring[::-1]
    points = [tuple(p) for n, p in enumerate(ring) if tuple(p) != tuple(ring[n - 1])]
    out, count = [], len(points)
    for n in range(count):
        (ax, ay), (x, y), (bx, by) = points[n - 1], points[n], points[(n + 1) % count]
        ux, uy, vx, vy = ax - x, ay - y, bx - x, by - y
        long1, long2 = math.hypot(ux, uy), math.hypot(vx, vy)
        if vx * uy - vy * ux <= 0:  # a hollow corner stays
            out.append((x, y))
            continue
        cosine = max(-1.0, min(1.0, (ux * vx + uy * vy) / long1 / long2))
        half = math.acos(cosine) / 2
        if half > math.pi / 2 - 1e-3:
            out.append((x, y))
            continue
        if kind == "chamfer":
            cut = min(radius, long1 / 2, long2 / 2)
        else:
            cut = min(radius / math.tan(half), long1 / 2, long2 / 2)
        first = (x + ux / long1 * cut, y + uy / long1 * cut)
        last = (x + vx / long2 * cut, y + vy / long2 * cut)
        if kind == "chamfer":
            out += [(round(first[0]), round(first[1])), (round(last[0]), round(last[1]))]
            continue
        r = cut * math.tan(half)
        far = r / math.sin(half)
        wx, wy = ux / long1 + vx / long2, uy / long1 + vy / long2
        w = math.hypot(wx, wy)
        cx, cy = x + wx / w * far, y + wy / w * far
        start = math.atan2(first[1] - cy, first[0] - cx)
        sweep = (math.atan2(last[1] - cy, last[0] - cx) - start) % (2 * math.pi)
        steps = geom.arc_steps(r, sweep, error)
        out += [(round(cx + r * math.cos(start + sweep * k / steps)), round(cy + r * math.sin(start + sweep * k / steps)))
                for k in range(steps + 1)]
    return out


def area_of(zone, error=5_000, beside=()):
    """The zone's outline as proper polygons, with its corners chamfered or rounded where it says so. `beside`: the net's
    zones that touch it: a corner that lies in one of them is no corner of the copper and stays."""
    found = []
    for rings in zone.outline:
        found += poly.clean([ring for ring in rings if len(ring) > 2], "odd")
    if len(found) > 1:
        found = poly.union(found)
    if zone.corners and zone.corner_radius > 0:
        whole = poly.union(found, *[area_of(dataclasses.replace(one, corners="")) for one in beside]) if beside else found
        whole = [[_corner(ring, zone.corners, zone.corner_radius, error) if not n else ring
                  for n, ring in enumerate(polygon)] for polygon in whole]
        found = poly.intersection(whole, found) if beside else whole
    return found


def _safe(one):
    """How much farther than asked for a pour keeps from an Item: what is round is drawn with straight pieces, which lie
    up to ARC_ERROR inside the true line."""
    thing = one.thing
    if one.kind == "arc" or getattr(thing, "kind", "") in ("arc", "circle", "curve") or getattr(thing, "radius", 0):
        return SAFE + geom.ARC_ERROR
    return SAFE


# ----------------------------------------------------------------------------------------- what is in the way
class _Job:
    """One call of fill(): the board's things by place, the rules, what is filled so far."""

    def __init__(self, design, progress=None, cancel=None):
        self.design, self.board, self.rules = design, design.board, design.rules
        self.net_rules = netrules.NetRules(design.rules)
        self.error = max(1_000, min(self.rules.max_error, 50_000))
        self.progress, self.cancel = progress, cancel
        self.items = items.Items(self.board, zones=False)
        self.notes = []
        self.filled, self.spoked = {}, {}  # (zone uid, layer) -> polygons
        self.areas = {}  # zone uid -> its outline as polygons
        self.zones = [one for one in self.board.zones if not one.keepout]
        self.part_of = {}  # zone uid -> its footprint: such a zone's points are in the footprint's frame
        for part in self.board.footprints:
            for one in part.zones:
                self.part_of[one.uid] = part
                if not one.keepout:
                    self.zones.append(one)
        self.edge = items.edges(self.board)
        self.inside, self.edge_problems = items.outline(self.board)
        self.keepouts = self._keepouts()
        self.boxes = {}
        self.custom, self._fake = None, {}
        if design.rules.custom.strip():
            from . import drc  # (its reading of the custom rules)

            self.custom = drc.Checker(design, state=self.items, texts=False)
        self.reach = self._reach()

    def check(self):
        if self.cancel is not None and self.cancel():
            raise Stopped()

    def _keepouts(self):
        """[(layers, polygons)] where nothing may be poured."""
        out = []
        for one in self.board.zones + [zone for part in self.board.footprints for zone in part.zones]:
            if one.keepout and one.keepout.get("pour"):
                out.append((set(place.expand_layers(one.layers, self.board.copper)), self.outline(one)))
        return out

    @staticmethod
    def around(one):
        """The shape a pour keeps away from: a pad's own, or the hull round it where the pad says so."""
        pad = one.thing
        if one.kind == "pad" and pad.shape == "custom" and pad.zone_shape == "convexhull":
            parts = items.pad_shapes(pad, place.pad_matrix(one.owner, pad), layer=one.layer)
            points = [p for part in parts for p in geom.polygon(part, 1_000)[0]]
            return Shape(poly.hull(points), 0, True)
        return one.shape

    def text_box(self, one, by, half=0):
        """The rectangle round the whole text that this Item is a stroke of, wider by `by`: pours leave texts free as
        a block, so that they can be read. (`half`: how much a text box's own frame is widened.)"""
        key = (id(one.thing), one.layer)
        found = self.boxes.get(key)
        if found is None:
            angle = one.thing.angle + (one.owner.angle if one.owner is not None else 0)
            c, s = place.cos_sin(angle)
            us, vs = [], []
            for item in self.items.of(one.owner.uid if one.owner is not None else one.uid):
                if item.thing is one.thing and item.layer == one.layer:
                    r = item.shape.radius
                    for x, y in item.shape.points:
                        u, v = x * c - y * s, x * s + y * c
                        us += [u - r, u + r]
                        vs += [v - r, v + r]
            ink = min(us), min(vs), max(us), max(vs)
            box = ink
            if getattr(one.thing, "kind", "") == "textbox":  # (nothing in the box either, however little is written)
                points = one.thing.points
                if len(points) == 2:
                    (x1, y1), (x2, y2) = points
                    points = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
                if one.owner is not None:
                    matrix = place.footprint_matrix(one.owner)
                    points = [place.apply(matrix, *p) for p in points]
                us, vs = [x * c - y * s for x, y in points], [x * s + y * c for x, y in points]
                box = min(us), min(vs), max(us), max(vs)
            found = self.boxes[key] = c, s, ink, box
        c, s, ink, box = found
        u1, v1 = min(ink[0] - by, box[0] - half), min(ink[1] - by, box[1] - half)
        u2, v2 = max(ink[2] + by, box[2] + half), max(ink[3] + by, box[3] + half)
        corners = ((u1, v1), (u2, v1), (u2, v2), (u1, v2))
        return [(round(u * c + v * s), round(v * c - u * s)) for u, v in corners]

    def _reach(self):
        """No thing keeps a zone farther away than this."""
        found = [self.net_rules.biggest(), self.rules.hole_clearance, self.rules.edge_clearance]
        found += [one.clearance for one in self.zones] + [one.thermal_gap for one in self.zones]
        for part in self.board.footprints:
            found.append(part.clearance)
            for pad in part.pads:
                found += [pad.clearance, pad.thermal_gap]
        if self.custom is not None:
            for kind in ("clearance", "hole_clearance", "edge_clearance", "thermal_relief_gap"):
                found += [max(one.min or 0, one.opt or 0) for _rule, one in self.custom.custom.of(kind)]
        return max(found) + SAFE + geom.ARC_ERROR

    def outline(self, zone):
        if zone.uid not in self.areas:
            beside = []
            if zone.corners and zone.corner_radius > 0 and zone.net and zone.uid not in self.part_of:
                beside = [one for one in self.zones if one is not zone and one.net == zone.net
                          and set(one.layers) & set(zone.layers) and one.uid not in self.part_of]
            self.areas[zone.uid] = self.placed(zone, area_of(zone, self.error, beside))
        return self.areas[zone.uid]

    def placed(self, zone, polygons, back=False):
        """Polygons of a footprint's zone brought on the board (`back`: into the footprint's frame again)."""
        part = self.part_of.get(zone.uid)
        if part is None:
            return polygons
        matrix = place.footprint_matrix(part)
        if back:
            matrix = place.then(place.turn(0, -part.x, -part.y), place.turn(-part.angle))
        return [[[place.apply(matrix, x, y) for x, y in ring] for ring in polygon] for polygon in polygons]

    # ---- one zone on one layer
    def pour(self, zone, layer):
        """The polygons of the zone on the layer, islands included."""
        self.check()
        area = self.outline(zone)
        if not area:
            return []
        half = _half(zone)
        x1, y1, x2, y2 = poly.bounds(area)
        edges = {}

        def cut(polygon):
            poly._add_polygon(edges, polygon, 1)

        def grown(polygons, by):
            """Rings that go round `polygons` at the distance `by`, as they are: they only have to count."""
            for polygon in polygons:
                for number, ring in enumerate(polygon):
                    if len(ring) > 2:
                        if (poly.ring_area(ring) > 0) != (number == 0):
                            ring = ring[::-1]
                        poly._add(edges, poly._offset_ring(ring, by, self.error, True, "round"), 1)

        for polygon in area:
            for ring in polygon:
                made = poly._offset_ring(ring, -half, self.error, True, "round") if len(ring) > 2 else None
                if made:
                    poly._add(edges, made, _MANY)
        # the board's edge
        if self.inside:
            wide = max(x2 - x1, y2 - y1) + 10 * (half + self.reach)
            b = poly.bounds(self.inside)
            frame = [(min(x1, b[0]) - wide, min(y1, b[1]) - wide), (max(x2, b[2]) + wide, max(y2, b[3]) + wide)]
            (fx1, fy1), (fx2, fy2) = frame
            poly._add(edges, [(fx1, fy1), (fx2, fy1), (fx2, fy2), (fx1, fy2)], 1)
            off = self.rules.edge_clearance + max(map(_safe, self.edge), default=SAFE)
            for polygon in self.inside:
                for ring in polygon:
                    made = poly._offset_ring(ring, -(off + half), self.error, True, "round")
                    if made:
                        poly._add(edges, made, -1)
        bounds, margin = (x1, y1, x2, y2), self.reach
        for one in self.edge:
            by = self.beside_edge(zone, one, layer)
            if self.inside and one.owner is None and by <= self.rules.edge_clearance:
                continue  # (it is in the board's outline)
            by += _safe(one) + half
            if not geom._boxes_apart(one.shape.bounds, bounds, by):
                cut(geom.polygon(one.shape.grown(by), self.error))
        # copper and holes
        own_pads, texts, discs = [], set(), {}
        shapes = [geom.area(polygon) for polygon in area]
        for one in self.items.near(layer, bounds, margin):
            same = one.net == zone.net and bool(zone.net)
            if one.kind == "zone" or (same and one.kind != "pad") or self.ties(one, zone.net):
                continue
            if same:
                how = self.connection(zone, one, layer)
                if how == "solid" or not any(geom.touches(one.shape, shape) for shape in shapes):
                    continue
                if how == "thermal":
                    own_pads.append(one)
                    continue
            by = self.clearance(zone, one, layer) + _safe(one) + half
            if one.kind == "text":
                if id(one.thing) not in texts:
                    texts.add(id(one.thing))
                    cut([self.text_box(one, by, half)])
                continue
            around = self.around(one)
            if len(around.points) == 1:
                discs[around.points[0]] = max(discs.get(around.points[0], 0), around.radius + by)
            cut(geom.polygon(around.grown(by), self.error))
        for one in self.items.near("holes", bounds, margin):
            if one.net == zone.net and zone.net and one.kind != "npth" or not self.reaches(one, layer):
                continue
            by = self.beside_hole(zone, one, layer) + SAFE + half
            if len(one.shape.points) == 1 and one.shape.radius + by <= discs.get(one.shape.points[0], 0):
                continue  # (its ring needs more)
            cut(geom.polygon(one.shape.grown(by), self.error))
        for layers, polygons in self.keepouts:
            if layer in layers:
                grown(polygons, half)
        # the zones that come first
        mine, joined = rank(zone), []
        for other in self.zones:
            if other is zone or layer not in other.layers or rank(other) < mine:
                continue
            there = self.filled.get((other.uid, layer), ())
            if other.net == zone.net and zone.net:
                if there and not _teardrop(other):
                    joined.append(there)
            else:
                by = max(self.net_rules.clearance(zone.net, other.net), zone.clearance, other.clearance)
                b = poly.bounds(there)
                if b and not geom._boxes_apart(b, bounds, by + half):
                    grown(there, by + SAFE + half)
        # pads with spokes
        self.spoked[zone.uid, layer] = own_pads
        gaps = {}
        for one in own_pads:
            gap = self.gap_of(zone, one, layer)
            cut(geom.polygon(self.around(one).grown(gap + half), self.error))
            gaps.setdefault(one.uid, []).append(one)
        self.check()
        deep = _MANY >> 1

        def wanted(winding):
            second = (winding + deep) % _MANY - deep
            return second <= 0 and (winding - second) // _MANY > 0

        thin = poly._made(edges, wanted)
        self.check()
        if not thin:
            return []
        # grown back, together with the spokes that reach it
        edges = {}
        for polygon in thin:
            for ring in polygon:
                # (a hair more than was taken off, so that two pours of a net whose outlines share a line touch)
                made = poly._offset_ring(ring, half + 2, self.error, False, "round")
                if made:
                    poly._add(edges, made, 1)
        if gaps:
            shapes = [geom.area(polygon) for polygon in thin]
            loose, held = [], []
            for parts in gaps.values():
                for polygon in self.spokes(zone, layer, parts, shapes, half, loose, held):
                    poly._add_polygon(edges, polygon, 1)
            for polygon in self.bridges(zone, layer, loose, held):
                poly._add_polygon(edges, polygon, 1)
        made = poly._made(edges, lambda winding: winding > 0)
        if zone.fill == "hatch" and made:
            self.check()
            made = self.hatched(zone, layer, made)
        for there in joined:  # of the same net: only what the other one leaves, and a hair more, so that they are one copper
            if made and not geom._boxes_apart(poly.bounds(made), poly.bounds(there), 0):
                made = poly.difference(made, poly.offset(there, -LAP, self.error))
        return made

    # ---- how much room
    def custom_rule(self, kind, zone, one, layer):
        """The Constraint of the custom rule (Rules.custom) for the zone and an Item on the layer, or None."""
        if self.custom is None:
            return None
        fake = self._fake.get((zone.uid, layer))
        if fake is None:
            shape = geom.area(self.outline(zone)[0])
            fake = self._fake[zone.uid, layer] = items.Item(zone.uid, zone.net, "zone", shape, self.part_of.get(zone.uid), zone, layer)
        found = self.custom.custom_limit(kind, fake, one, layer)
        return found and found[1]

    def clearance(self, zone, one, layer=""):
        """What the zone keeps from an Item of another net on the layer."""
        own = netrules.own_clearance(one.thing, one.owner) if one.kind in ("pad", "hole") and one.owner is not None else None
        if own is None:
            custom = self.custom_rule("clearance", zone, one, layer)
            if custom is not None and custom.min is not None:
                return int(custom.min)
        return self.net_rules.clearance(zone.net, one.net, None, own, zone.clearance)

    @staticmethod
    def ties(one, net):
        """Whether this is the copper of a net tie that joins the net with another one (both nets' pours may touch it)."""
        if one.kind != "graphic" or one.owner is None or not one.owner.net_ties or not net:
            return False
        numbers = {pad.number for pad in one.owner.pads if pad.net == net}
        return any(numbers & {n.strip() for n in group.split(",")} for group in one.owner.net_ties)

    def reaches(self, one, layer):
        """Whether this hole goes through the layer (a blind or buried via's does not go through all)."""
        return one.owner is not None or not hasattr(one.thing, "size") or layer in place.via_layers(one.thing, self.board.copper)

    def beside_hole(self, zone, one, layer):
        custom = self.custom_rule("hole_clearance", zone, one, layer)
        by = int(custom.min) if custom is not None and custom.min is not None else self.rules.hole_clearance
        # a plated hole is copper too, also where it has no ring round it
        if one.kind != "npth":
            return max(by, self.clearance(zone, one, layer))
        own = netrules.own_clearance(one.thing, one.owner) if one.owner is not None else None
        return max(by, own or 0)

    def beside_edge(self, zone, one, layer):
        custom = self.custom_rule("edge_clearance", zone, one, layer)
        return int(custom.min) if custom is not None and custom.min is not None else self.rules.edge_clearance

    def connection(self, zone, one, layer):
        custom = self.custom_rule("zone_connection", zone, one, layer)
        if custom is not None and custom.words:
            return {"none": "none", "thermal_reliefs": "thermal"}.get(custom.words[0], "solid")
        return connection(zone, one)

    def gap_of(self, zone, one, layer):
        """The gap round a pad with spokes."""
        custom = self.custom_rule("thermal_relief_gap", zone, one, layer)
        if custom is not None and custom.min is not None:
            return int(custom.min)
        return one.thing.thermal_gap or zone.thermal_gap

    def spoke_of(self, zone, one, layer):
        custom = self.custom_rule("thermal_spoke_width", zone, one, layer)
        if custom is not None and (custom.opt or custom.min):
            return int(custom.opt or custom.min)
        return one.thing.thermal_width or zone.thermal_width

    # ---- the hatch
    def hatched(self, zone, layer, made):
        """The filled polygons with the pattern's holes in them: a grid of lines, a border as wide as a line along every
        edge, and copper round the net's own pads and vias."""
        line, gap, turn, level, amount, least = hatch_of(zone)
        if gap <= 0:
            return made
        c, s = place.cos_sin(turn)
        corners = [p for polygon in self.outline(zone) for p in polygon[0]]
        us = [x * c - y * s for x, y in corners]  # (counter-clockwise on the screen, y down)
        vs = [x * s + y * c for x, y in corners]
        step, half = line + gap, _half(zone)
        # the pattern begins at the board's (0, 0), whatever the zone: those of two zones or layers fit together
        shift = zone.min_width // 2
        first_u, first_v = ((min(one) - shift) // step * step + shift for one in (us, vs))
        inner = [geom.area(polygon) for polygon in poly.offset(made, -line, self.error, outside=False)]
        if not inner:
            return made
        room = poly.bounds([[one.points] for one in inner])
        cut = min(max(amount, 0.0), 0.5) * gap if level else 0
        ring = [(0, 0), (gap, 0), (gap, gap), (0, gap)]
        if cut >= 1:
            ring = _corner(ring, "chamfer" if level == 1 else "fillet", cut, self.error)
        own = [one for one in self.items.near(layer, room, line)
               if one.net == zone.net and zone.net and (one.kind == "via" or (
                   one.kind == "pad" and self.connection(zone, one, layer) != "none"))]
        around = [geom.polygon(one.shape.grown(line), self.error) for one in own]
        partly = []
        for a in range(int((max(us) - first_u) // step) + 1):
            for b in range(int((max(vs) - first_v) // step) + 1):
                u, v = first_u + a * step, first_v + b * step
                hole = [(round((u + p) * c + (v + q) * s), round((v + q) * c - (u + p) * s)) for p, q in ring]
                shape = Shape(hole, 0, True)
                if geom._boxes_apart(shape.bounds, room, 0):
                    continue
                partly.append([hole])
        self.check()
        holes = poly.intersection(partly, [[list(one.points)] + [list(h) for h in one.holes] for one in inner])
        if around:
            holes = poly.difference(holes, around)
        limit = max(least * gap * gap, (2 * half) ** 2 / 4)
        whole = [one for one in holes if poly.area([one]) >= limit]
        return poly.difference(made, whole) if whole else made

    # ---- spokes
    def spokes(self, zone, layer, parts, thin, half, loose, held):
        """The spokes of one pad (its `parts`: the Items of its copper on the layer) as polygons. `loose` gets those that end
        in nothing: (pad, Shape, end, ring); `held` the others: (pad, Shape)."""
        pad, part = parts[0].thing, parts[0].owner
        gap, width = self.gap_of(zone, parts[0], layer), self.spoke_of(zone, parts[0], layer)
        drawn = items.on_layer(pad, layer)
        width = min(width, drawn.width, drawn.height) if drawn.shape != "custom" else width
        if width < zone.min_width:
            return []
        matrix = place.pad_matrix(part, pad)
        turn = pad.thermal_angle
        if turn < 0:
            turn = 45 if drawn.shape == "circle" or (drawn.shape == "custom" and drawn.anchor != "rect") else 90
        voids = [geom.polygon(self.around(one).grown(gap), self.error)[0] for one in parts]
        x0, y0 = place.apply(matrix, drawn.offset_x, drawn.offset_y)
        a, b, c, d, _, _ = matrix
        drill = items.hole_shape(pad, matrix)
        hole = drill and geom.polygon(drill, self.error)[0]
        out = []
        for quarter in range(4):
            angle = math.radians(turn + 90 * quarter)
            ux, uy = math.cos(angle), -math.sin(angle)
            ux, uy = a * ux + c * uy, b * ux + d * uy
            far = max((_leaves(ring, x0, y0, ux, uy, width / 2) for ring in voids), default=0)
            if far <= 0:
                continue
            nx, ny = -uy * width / 2, ux * width / 2
            # from a little behind the middle, so that the spokes of a pad are one copper; none across a hole, unless it
            # is so small that they go round it
            near = -width / 8
            if hole and (len(drill.points) > 1 or drill.radius * math.sqrt(2) > width):
                near = _leaves(hole, x0, y0, ux, uy, width / 2)
            sx, sy = x0 + ux * near, y0 + uy * near
            ex, ey = round(x0 + ux * (far + 2 * OVER)), round(y0 + uy * (far + 2 * OVER))
            end = Shape(((ex, ey),), half - 1)
            ring = [(round(sx + nx), round(sy + ny)), (round(sx - nx), round(sy - ny)),
                    (round(ex - nx), round(ey - ny)), (round(ex + nx), round(ey + ny))]
            if any(geom.touches(end, shape) for shape in thin):
                made = self._free(zone, layer, [ring], pad, (ex, ey))
                if made:
                    out += made
                    held.append((pad, Shape(ring, 0, True)))
                    # (where something stands close by, spoke and copper together may be wide enough where neither is alone)
                    if self._blocks(zone, layer, Shape((ring[2], ring[3]), 2 * half), pad):
                        out += self._squeezed(zone, layer, parts, voids, ring, (ex, ey), thin, half) or []
                    continue
            # (KiCad takes it when it ends in the copper grown back with square corners; measured on real boards)
            # (measured from the edge of the gap: there KiCad's limit is within 0.003 mm of this)
            wide = Shape(((round(x0 + ux * far), round(y0 + uy * far)),), int(math.sqrt(2) * (half + 1_000)))
            made = self._squeezed(zone, layer, parts, voids, ring, (ex, ey), thin, half) if any(
                geom.touches(wide, shape) for shape in thin) else None
            if made is not None:
                out += made
                if made:
                    held.append((pad, Shape(ring, 0, True)))
            else:
                loose.append((pad, Shape(ring, 0, True), (ex, ey), ring))
        return out

    def bridges(self, zone, layer, loose, held):
        """The spokes of two neighbouring pads that run into each other, though there is no other copper between them; and
        those that end in a spoke of another pad."""
        from .index import Grid

        by = zone.min_width // 2

        def longer(ring):
            """The spoke, longer at its end (KiCad joins two whose ends are not farther apart than the smallest width)."""
            (ax, ay), (bx, by_) = ring[1], ring[2]
            long = math.hypot(bx - ax, by_ - ay) or 1
            dx, dy = round((bx - ax) / long * by), round((by_ - ay) / long * by)
            return ring[:2] + [(x + dx, y + dy) for x, y in ring[2:]], (dx, dy)

        grid, others, out, taken = Grid(2_000_000), Grid(2_000_000), [], set()
        for number, (_, shape) in enumerate(held):
            others.add(number, shape.bounds)
        for number, (pad, _, (x, y), ring) in enumerate(loose):
            if any(held[n][0] is not pad and held[n][1].contains(x, y) for n in others.near((x, y, x, y))):
                taken.add(number)
            ring, (dx, dy) = longer(ring)
            loose[number] = pad, Shape(ring, 0, True), (x + dx, y + dy), ring
            grid.add(number, loose[number][1].bounds)
        for a, b in grid.pairs():
            (pad_a, shape_a, end_a, _), (pad_b, shape_b, end_b, _) = loose[a], loose[b]
            if pad_a is not pad_b and shape_a.contains(*end_b) and shape_b.contains(*end_a):
                taken |= {a, b}
        for number in sorted(taken):
            pad, _, end, ring = loose[number]
            out += self._free(zone, layer, [ring], pad, end)
        return out

    def _squeezed(self, zone, layer, parts, voids, ring, end, thin, half):
        """A spoke that ends beside something, where the copper is only wide enough together with the spoke: the copper
        round its end is worked out once more, spoke and all. [] when it cannot get through, None when it does not even end
        on a free place."""
        pad, (ex, ey) = parts[0].thing, end
        reach = max(abs(x - ex) + abs(y - ey) for x, y in ring[2:]) + 6 * half
        window = [(ex - reach, ey - reach), (ex + reach, ey - reach), (ex + reach, ey + reach), (ex - reach, ey + reach)]
        room = Shape(window, 0, True)
        blocks = self._blocks(zone, layer, room, pad)
        gaps = [[one] for one in voids]
        for one in self.items.near(layer, room.bounds, self.reach):
            if one.kind == "pad" and one.net == zone.net and one.thing is not pad and self.connection(zone, one, layer) == "thermal":
                gaps.append(geom.polygon(self.around(one).grown(self.gap_of(zone, one, layer)), self.error))
        area = poly.intersection([[window]], self.outline(zone))
        free = poly.difference(area, blocks + gaps)
        if not any(geom.contains(geom.area(polygon), ex, ey) for polygon in free):
            return None
        free = poly.union(free, poly.difference(poly.intersection([[ring]], area), blocks))
        made = poly.opened(free, half, self.error)
        inner = reach - 2 * half  # (what the window's own edge did to it is cut off)
        made = poly.intersection(made, [[[(ex - inner, ey - inner), (ex + inner, ey - inner), (ex + inner, ey + inner),
                                          (ex - inner, ey + inner)]]])
        spoke = poly.intersection([[ring]], self.outline(zone))
        out = []
        for polygon in made:
            shape = geom.area(polygon)
            if any(geom.touches(shape, one) for one in thin) and any(geom.touches(shape, one.shape) for one in parts):
                out.append(polygon)
        if out:  # (the part of the spoke inside the window's reach is in it; the rest goes with it)
            out += [one for one in poly.opened(poly.difference(spoke, blocks), half, self.error)
                    if any(geom.touches(geom.area(one), geom.area(other)) for other in out)]
        return out

    def _free(self, zone, layer, spoke, pad, end):
        """The spoke, or what is left of it where something of another net needs room."""
        shape = Shape(spoke[0], 0, True)
        blocks = self._blocks(zone, layer, shape, pad)
        outline = [geom.area(polygon) for polygon in self.outline(zone)]
        if not blocks and any(all(one.contains(*p) for p in spoke[0]) for one in outline):
            return [spoke]
        left = poly.intersection([spoke], self.outline(zone))
        left = poly.opened(poly.difference(left, blocks), _half(zone), self.error)
        return [one for one in left if geom.touches(geom.area(one), Shape((end,), 2 * OVER))]

    def _blocks(self, zone, layer, shape, pad):
        """What is not free in `shape` for the spokes of the pad: the things of other nets with their clearance."""
        blocks = []
        for one in self.items.near(layer, shape.bounds, self.reach):
            if one.thing is pad or one.kind == "zone" or self.ties(one, zone.net) or (
                one.net == zone.net and zone.net and (one.kind != "pad" or self.connection(zone, one, layer) != "none")
            ):
                continue
            by = self.clearance(zone, one, layer) + _safe(one)
            if one.kind == "text":
                blocks.append([self.text_box(one, by)])
            elif geom.closer(shape, one.shape, by) is not None:
                blocks.append(geom.polygon(self.around(one).grown(by), self.error))
        for one in self.items.near("holes", shape.bounds, self.reach):
            if one.thing is pad or (one.net == zone.net and zone.net and one.kind != "npth") or not self.reaches(one, layer):
                continue
            by = self.beside_hole(zone, one, layer) + SAFE
            if geom.closer(shape, one.shape, by) is not None:
                blocks.append(geom.polygon(one.shape.grown(by), self.error))
        for one in self.edge:
            by = self.beside_edge(zone, one, layer) + _safe(one)
            if geom.closer(shape, one.shape, by) is not None:
                blocks.append(geom.polygon(one.shape.grown(by), self.error))
        for layers, polygons in self.keepouts:
            if layer in layers and any(geom.touches(shape, geom.area(polygon)) for polygon in polygons):
                blocks += polygons
        mine = rank(zone)
        for other in self.zones:
            if other is zone or layer not in other.layers or rank(other) < mine or (other.net == zone.net and zone.net):
                continue
            by = max(self.net_rules.clearance(zone.net, other.net), zone.clearance, other.clearance) + SAFE
            for polygon in self.filled.get((other.uid, layer), ()):
                if geom.closer(shape, geom.area(polygon), by) is not None:
                    blocks += poly.offset([polygon], by, self.error)
        return blocks

    # ---- islands
    def islands(self, zone, layer, known):
        """Takes the pieces away that hang on nothing; True when there were some. `known`: {net: held(net)} of this round,
        from before any piece went."""
        pieces = self.filled.get((zone.uid, layer), [])
        if not zone.net or zone.islands == "keep" or not pieces:
            return False
        if zone.net not in known:
            known[zone.net] = self.held(zone.net)
        held = known[zone.net]
        keep = [n for n in range(len(pieces)) if (zone.uid, layer, n) in held]
        if not keep:
            return False
        if zone.islands == "below":
            keep = [n for n, piece in enumerate(pieces)
                    if n in keep or poly.area([piece]) >= zone.island_area * 1e12]
        if len(keep) == len(pieces):
            return False
        self.filled[zone.uid, layer] = [pieces[n] for n in keep]
        return True

    def held(self, net):
        """What hangs on a pad of the net: uids of pads, tracks and vias, and (zone uid, layer, number) of pieces."""
        groups, pads = self.groups(net)
        good = {groups[uid] for uid in pads}
        return {key for key, group in groups.items() if group in good}

    def groups(self, net):
        """({uid, or (zone uid, layer, number) of a piece: the name of the group it hangs together with}, uids of pads)."""
        joined, things, pads = {}, {}, set()

        def root(key):
            while joined.setdefault(key, key) != key:
                joined[key] = joined[joined[key]]
                key = joined[key]
            return key

        for layer in self.board.copper:
            for one in self.items.on(layer):
                if one.net == net and one.kind in ("pad", "track", "arc", "via", "graphic"):
                    things.setdefault(layer, []).append((one.uid, one.shape))
                    root(one.uid)
                    if one.kind == "pad":
                        pads.add(one.uid)
        for other in self.zones:
            if other.net == net:
                for layer in other.layers:
                    for number, piece in enumerate(self.filled.get((other.uid, layer), ())):
                        key = (other.uid, layer, number)
                        things.setdefault(layer, []).append((key, geom.area(piece)))
                        root(key)
        from .index import Grid

        for there in things.values():
            grid = Grid(1_000_000)
            for number, (_, shape) in enumerate(there):
                grid.add(number, shape.bounds)
            for one, two in grid.pairs():
                (key1, shape1), (key2, shape2) = there[one], there[two]
                if root(key1) != root(key2) and geom.touches(shape1, shape2):
                    joined[root(key1)] = root(key2)
        return {key: root(key) for key in list(joined)}, pads

    def left_open(self, net):
        """(pads that their pour does not reach: no room for a spoke, pads on a piece of it that is cut off from the
        biggest one), both as [Item]; what is joined in another way, by a track or through another layer, is in neither."""
        groups, bare, apart = None, {}, {}
        for (uid, layer), pads in self.spoked.items():
            if not pads or pads[0].net != net:
                continue
            pieces = self.filled.get((uid, layer), ())
            if not pieces:
                continue
            groups = groups or self.groups(net)[0]
            most = max(range(len(pieces)), key=lambda n: poly.area([pieces[n]]))
            reached = {groups[uid, layer, n] for n in range(len(pieces))}
            for one in pads:
                group = groups.get(one.uid)
                if group != groups[uid, layer, most]:
                    (apart if group in reached else bare).setdefault(one.uid, one)
        return list(bare.values()), [one for key, one in apart.items() if key not in bare]


def hatch_of(zone):
    """(line width, gap, turn in degrees, smoothing level 0 to 3, smoothing as a part of the gap, smallest hole as a part
    of a whole one) of a hatched zone."""
    from .units import MM

    def number(name, otherwise):
        value = zone.hatch.get(name, zone.hatch.get("hatch_" + name, otherwise))
        try:
            return float(value)
        except (TypeError, ValueError):
            return otherwise

    def size(name, otherwise):  # whole nanometres, or a file's millimetres
        value = number(name, otherwise)
        return int(round(value * MM if 0 < value < 1000 else value))

    line = max(size("thickness", 1 * MM), zone.min_width)
    return (line, size("gap", 1_500_000), number("orientation", 0.0), int(number("smoothing_level", 0)),
            number("smoothing_value", 0.1), number("min_hole_area", 0.3))


def connection(zone, item):
    """How the zone joins a pad of its net: "thermal", "solid" or "none"."""
    pad, part = item.thing, item.owner
    how = pad.zone_connect if pad.zone_connect >= 0 else part.zone_connect if part is not None else -1
    if how >= 0:
        how = {0: "none", 1: "thermal", 2: "solid", 3: "thru_thermal"}.get(how, "thermal")
    else:
        how = zone.connect
    if how == "thru_thermal":
        how = "thermal" if pad.drill > 0 else "solid"
    return how


def _pads(pads):
    """Their names for a sentence, the first eight."""
    return some_of([tr("{reference} pad {number}", reference=one.owner.reference, number=one.thing.number).strip() for one in pads], 8)


def _leaves(ring, x, y, ux, uy, half):
    """How far from (x, y) a strip in the direction (ux, uy), `half` wide to each side, is out of the ring."""
    far = 0.0
    p = ring[-1]
    along1, across1 = (p[0] - x) * ux + (p[1] - y) * uy, (p[1] - y) * ux - (p[0] - x) * uy
    for q in ring:
        along2, across2 = (q[0] - x) * ux + (q[1] - y) * uy, (q[1] - y) * ux - (q[0] - x) * uy
        if -half <= across2 <= half and along2 > far:
            far = along2
        for side in (-half, half):
            if (across1 < side) != (across2 < side):
                t = (side - across1) / (across2 - across1)
                there = along1 + t * (along2 - along1)
                if there > far:
                    far = there
        along1, across1 = along2, across2
    return far


# ------------------------------------------------------------------------------------------- what others call
def compute(design, zones=None, progress=None, cancel=None):
    """({(zone uid, layer): polygons}, notes) for the zones (None: all) and those that must make room for them; the design
    is not changed. The points of a footprint's zone are in the footprint's frame, as in the model. Raises Stopped when
    cancel() says so."""
    job, steps = _run(design, zones, progress, cancel)
    return {(one.uid, layer): job.placed(one, job.filled.get((one.uid, layer), []), True) for one, layer in steps}, job.notes


def _run(design, zones, progress, cancel):
    """The _Job with everything poured, and the [(zone, layer)] that were."""
    job = _Job(design, progress, cancel)
    copper = job.board.copper
    order = sorted(job.zones, key=rank, reverse=True)
    for one in order:
        for layer, polygons in one.filled.items():
            job.filled[one.uid, layer] = job.placed(one, polygons)
    if zones is None:
        todo = list(order)
    else:
        chosen = {one if isinstance(one, str) else one.uid for one in zones}
        todo = []
        for one in order:
            if one.uid in chosen or any(_meet(job, one, first) for first in todo):
                todo.append(one)
    if job.edge_problems and todo:
        job.notes.append(tr("The pours reach over the board's edge where it is not closed: {problem}", problem=job.edge_problems[0].text))
    steps = [(one, layer) for one in todo for layer in place.expand_layers(one.layers, copper) if layer in copper]
    for one, layer in steps:
        job.filled.pop((one.uid, layer), None)

    def run(some, done, total):
        for number, (one, layer) in enumerate(some):
            if progress is not None:
                progress(done + number, total, tr("{zone} on {layer}", zone=one.name or one.net or tr("Zone"), layer=layer))
            job.filled[one.uid, layer] = job.pour(one, layer)

    run(steps, 0, len(steps))
    # islands go, and what comes after them may flow in there
    for _ in range(4):
        job.check()
        known = {}
        lost = [step for step in steps if job.islands(*step, known)]
        again = []
        for one, layer in steps:
            if any(layer == other_layer and rank(first) > rank(one) and first.net != one.net and _meet(job, one, first)
                   for first, other_layer in lost + again):
                again.append((one, layer))
        if not again:
            break
        run(again, len(steps), len(steps) + len(again))
    if progress is not None:
        progress(len(steps), len(steps), "")
    for one, layer in steps:
        if not job.filled.get((one.uid, layer)):
            job.notes.append(_no_room(one, layer))
    return job, steps


def _no_room(zone, layer):
    if zone.name:
        return tr("The zone {zone} has no room for copper on {layer}.", zone=zone.name, layer=layer)
    if zone.net:
        return tr("The zone of the net {net} has no room for copper on {layer}.", net=zone.net, layer=layer)
    return tr("A zone has no room for copper on {layer}.", layer=layer)


def _meet(job, one, other):
    """The two zones share a layer and are near enough to matter to each other."""
    if not set(one.layers) & set(other.layers):
        return False
    a, b = poly.bounds(job.outline(one)), poly.bounds(job.outline(other))
    return bool(a and b) and not geom._boxes_apart(a, b, job.reach)


def fill(design, zones=None, progress=None, cancel=None):
    """Fills the zones (None: every one of the board; a zone or a list of zones, or their uids) and those of a lower
    priority beside them. Returns a Report; when cancel() became true nothing is changed."""
    if zones is not None and not isinstance(zones, (list, tuple, set)):
        zones = [zones]
    try:
        job, steps = _run(design, zones, progress, cancel)
    except Stopped:
        return Report(stopped=True)
    done = {}
    for zone, layer in steps:
        done.setdefault(zone.uid, (zone, {}))[1][layer] = job.filled.get((zone.uid, layer), [])
    for net in sorted({zone.net for zone, _ in done.values() if zone.net}):
        bare, apart = job.left_open(net)
        if bare:
            job.notes.append(tr("The pour of {net} does not reach {pads}: there is no room for a spoke. Draw a track to it, or let "
                             "the pad join the pour solidly.", net=net, pads=_pads(bare)))
        if apart:
            job.notes.append(tr("The pour of {net} is cut into pieces. Not joined to the biggest one: {pads}. Draw a track or set "
                             "a via there.", net=net, pads=_pads(apart)))
    held = {net: job.held(net) for net in {zone.net for zone, _ in done.values() if zone.net and zone.islands != "remove"}}
    for zone, layers in done.values():
        zone.filled = {layer: job.placed(zone, polygons, True) for layer, polygons in layers.items()}
        # the pieces that were left though they hang on no pad
        marks = {layer: [n for n in range(len(polygons)) if (zone.uid, layer, n) not in held.get(zone.net, ())]
                 for layer, polygons in layers.items()} if zone.net in held else {}
        zone.island_marks = {layer: numbers for layer, numbers in marks.items() if numbers}
        zone.fresh = True
    return Report(job.notes, list(done))
