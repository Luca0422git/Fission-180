# SPDX-License-Identifier: LGPL-2.1-or-later
"""EAGLE's boards (.brd) as our Board and Rules.

EAGLE's coordinates have y up and their zero at the board's corner; here the board is moved to the middle of the page, and
Board.origin is where EAGLE's zero is now."""

import math
from collections import Counter

from . import board_ops, geom, items, model, place, poly
from . import eagle_draw as draw
from .eagle_lib import Shelf, clean, hole, say_counts, variants_said
from .eagle_xml import EagleFileError, Turn, barred, plain, some, turn_of
from .units import MM, angle as tidy
from ..i18n import tr, trn

DEFAULT_RANK = 1
NOT_POURED = tr("An EAGLE file holds only the outlines of its pours: pour them (Ratsnest) before you check or make the board.")


def read_board(root, stem, report):
    """(Board, Rules, Source) of a .brd file's root."""
    node = next(iter(root.inside("drawing", "board")), None)
    if node is None:
        raise EagleFileError(tr("This EAGLE file holds no board."))
    return Source(node, root, stem, report).read()


def signals_of(root):
    """{(element, pad): net} as the board lists them."""
    signals = root.inside("drawing", "board", "signals", "signal")
    return {(one.get("element"), one.get("pad")): barred(signal.get("name")) for signal in signals for one in signal.all("contactref")}


class Source:
    def __init__(self, node, root, stem, report):
        self.node, self.report, self.stem = node, report, stem
        self.version = root.get("version")
        self.rules = draw.DesignRules(node.child("designrules"))
        self.layers = draw.Layers(self.rules.copper, root.inside("drawing", "layers", "layer"))
        attributes = {one.get("name").upper(): one.get("value") for one in node.inside("attributes", "attribute")}
        self.attributes = attributes
        known = set(attributes) | {a.get("name") for one in node.inside("elements", "element") for a in one.all("attribute")}
        self.shelf = Shelf(node.inside("libraries", "library"), self.rules, self.layers, known, stem)
        defined = node.inside("variantdefs", "variantdef")
        self.variants = [one.get("name") for one in defined if one.get("name")]
        self.variant = next((one.get("name") for one in defined if one.yes("current")), "")
        self.counts = Counter()
        self.pads = {}  # {(element, pad): net}
        self.out = model.Board()
        self.lost = []

    def read(self):
        node, out = self.node, self.out
        self._origin()
        out.origin = [self.frame.dx, self.frame.dy]
        out.grid_origin = list(out.origin)
        out.title = model.TitleBlock(title=self.attributes.get("TITLE") or self.stem)  # no-tr
        out.fields = dict(self.attributes)
        out.mask_margin = self.rules.length("mlMaxStopFrame")
        for signal in node.inside("signals", "signal"):
            self._signal(signal)
        for one in node.inside("elements", "element"):
            self._element(one)
        for plain_part in node.all("plain"):
            for one in plain_part:
                self._plain(one)
        self._edge_once()
        self._thin_pads()
        out.layers = self.layers.made()
        self._stack()
        rules = self._rules()
        self._tell()
        return out, rules, self

    def _origin(self):
        xs, ys = [], []
        for one in self.node.inside("plain", "wire"):
            if int(one.number("layer")) == 20:
                for x, y in one.ends():
                    xs.append(x)
                    ys.append(y)
        if not xs:
            for one in self.node.inside("elements", "element"):
                x, y = one.point()
                xs.append(x)
                ys.append(y)
        if not xs:
            xs, ys = [0], [0]
        wide, high = max(xs) - min(xs), max(ys) - min(ys)
        papers = (("A4", 297, 210), ("A3", 420, 297), ("A2", 594, 420), ("A1", 841, 594), ("A0", 1189, 841))
        paper = next((one for one in papers if wide < (one[1] - 40) * MM and high < (one[2] - 40) * MM), papers[-1])
        self.out.paper = paper[0]

        def step(value):
            return int(value // MM) * MM

        self.frame = draw.Frame(step(paper[1] * MM / 2 - (max(xs) + min(xs)) / 2), step(paper[2] * MM / 2 + (max(ys) + min(ys)) / 2))

    # ------------------------------------------------------------------------------------------------ signals
    def _signal(self, node):
        name = barred(node.get("name"))
        out = self.out
        out.nets.append(name)
        for one in node:
            if one.tag == "contactref":
                self.pads[one.get("element"), one.get("pad")] = name
            elif one.tag == "wire":
                number = int(one.number("layer"))
                if number == draw.UNROUTED:
                    self.counts["airwires"] += 1
                elif number not in self.layers.copper:
                    self.counts["signal lines on no copper layer"] += 1
                else:
                    self._track(one, name, self.layers.name(number))
            elif one.tag == "via":
                self._via(one, name)
            elif one.tag == "polygon":
                self._pour(one, name)
            else:
                self.counts[tr("<{element}> in a signal", element=one.tag)] += 1

    def _track(self, node, net, layer):
        points = [self.frame(p) for p in draw.wire_points(node)]
        width = node.nm("width", 0)
        if not width:
            self.counts["tracks without a width"] += 1
            return
        (x1, y1), (x2, y2) = points[0], points[-1]
        middle = list(points[1]) if len(points) == 3 else None
        self.out.tracks.append(model.Track(x1, y1, x2, y2, width, layer, net, middle))

    def _via(self, node, net):
        x, y = self.frame(node.point())
        drill = node.nm("drill")
        size = self.rules.size(drill, node.nm("diameter", 0), "ViaOuter")
        first, _dash, last = node.get("extent", "1-16").partition("-")
        numbers = list(self.layers.copper)
        first, last = sorted((int(first), int(last or first)))
        inside = [one for one in numbers if first <= one <= last] or numbers
        names = [self.layers.copper[inside[0]], self.layers.copper[inside[-1]]]
        ends = {"F.Cu", "B.Cu"} & set(names)
        made = model.Via(x, y, size, drill, names, "through" if len(ends) == 2 else "blind" if ends else "buried", net)
        if node.get("shape", "round") != "round":
            self.counts["vias"] += 1
        if len(numbers) > 2:
            inner = self.rules.size(drill, node.nm("diameter", 0), "ViaInner")
            if inner != size:
                made.stack_mode = "front_inner_back"
                made.stack = [model.PadLayer("Inner", "circle", inner, inner), model.PadLayer("B.Cu", "circle", size, size)]
        if node.yes("alwaysstop") or drill > self.rules.length("mlViaStopLimit"):
            made.tented = {"front": False, "back": False}
        self.out.vias.append(made)

    def _pour(self, node, net):
        """A polygon of a signal: a pour. EAGLE draws its edge with a pen of its width, on the outline; ours stays inside."""
        number = int(node.number("layer"))
        if number not in self.layers.copper:
            self.counts["pours on no copper layer"] += 1
            return
        width = max(node.nm("width", 0), 1_000)
        layer = self.layers.copper[number]
        ring = [self.frame(p) for p in draw.outline_of(node)]
        if node.get("pour") == "cutout":
            self._cutout(ring, width, layer)
            return
        polygons = poly.clean([ring], "nonzero") if len(ring) > 2 else []
        polygons = poly.offset(polygons, width // 2, draw.ERROR, join="miter") if polygons else []
        if not polygons:
            self.counts["pours without an area"] += 1
            return
        rank = int(node.number("rank", DEFAULT_RANK))
        made = model.Zone(
            net=net, layers=[layer], priority=max(0, board_ops.priority_of(rank)), clearance=node.nm("isolate", 0), min_width=width,
            connect="thermal" if node.yes("thermals", True) else "solid", thermal_gap=self.rules.length("slThermalIsolate"), thermal_width=width,
            islands="keep" if node.yes("orphans") else "remove",
        )  # fmt: skip
        if node.get("pour") == "hatch":
            space = max(node.nm("spacing", int(1.27 * MM)), width + 1_000)
            made.fill, made.hatch = "hatch", {"thickness": width, "gap": space - width, "orientation": 0}
        for polygon in polygons:  # (a crossed outline may be several)
            one = made.copy(fresh=True)
            one.outline = [polygon]
            self.out.zones.append(one)

    def _edge_once(self):
        """Lines of the board's edge that are drawn twice in one place (often once in a part's package too) are kept once: an
        edge whose ends meet more than one other is no closed one."""
        def key(one, matrix=(1, 0, 0, 1, 0, 0)):
            spots = [place.apply(matrix, *spot) for spot in one.points]
            return one.kind, tuple(sorted((round(x / 2000), round(y / 2000)) for x, y in spots))

        seen, kept = set(), []
        for part in self.out.footprints:
            matrix = place.footprint_matrix(part)
            seen |= {key(one, matrix) for one in part.graphics if one.layer == "Edge.Cuts" and one.kind in ("line", "arc")}
        for one in self.out.graphics:
            if one.layer == "Edge.Cuts" and one.kind in ("line", "arc"):
                this = key(one)
                if this in seen:
                    self.counts["edges twice"] += 1
                    continue
                seen.add(this)
            kept.append(one)
        self.out.graphics = kept

    def _thin_pads(self):
        """Pads that are thinner than the line of their net's pour: EAGLE joins them with spokes of the pour's line, wider
        than the pad. Ours are never wider than the pad and never thinner than the line: such a pad is joined whole."""
        lines = {}
        for zone in self.out.zones:
            if zone.net and zone.connect == "thermal":
                for layer in zone.layers:
                    lines[zone.net, layer] = max(zone.min_width, lines.get((zone.net, layer), 0))
        for part in self.out.footprints:
            for pad in part.pads:
                if pad.zone_connect < 0 and pad.kind == "smd" and any(min(pad.width, pad.height) < lines.get((pad.net, one), 0) for one in pad.layers):
                    pad.zone_connect = 2
                    self.counts["thin pads"] += 1

    def _cutout(self, ring, width, layer):
        polygons = poly.clean([ring], "nonzero") if len(ring) > 2 else []
        for polygon in poly.offset(polygons, width // 2, draw.ERROR) if polygons else []:
            no = dict.fromkeys(board_ops.KEEPOUT, False)
            self.out.zones.append(model.Zone(layers=[layer], outline=[polygon], keepout=dict(no, pour=True), clearance=0, name="cutout"))

    # ------------------------------------------------------------------------------------------------- parts
    def _element(self, node):
        name = node.get("name")
        found, key = self.shelf.footprint(node.get("library"), node.get("library_urn"), node.get("package"))
        if found is None:
            self.lost.append("%s (%s)" % (name, node.get("package")))
            return
        turn = turn_of(node)
        x, y = self.frame(node.point())
        one = model.BoardFootprint.from_dict(found.to_dict())
        one.x, one.y, one.locked = x, y, node.yes("locked")
        one.fitted = node.yes("populate", True)
        value = node.get("value")
        for variant in node.all("variant"):
            if variant.get("name") == self.variant:
                one.fitted, value = variant.yes("populate", True), variant.get("value", value)
        if turn.mirror:
            board_ops.turn_over(one, self.out.copper if self.out.layers else self._copper())
            one.angle = tidy(180 - turn.angle)  # (EAGLE turns a part over left <-> right, we up <-> down)
        else:
            one.angle = turn.angle
        for thing in one.pads + one.graphics + one.fields + one.zones:
            thing.uid = model.new_uid()
        for pad in one.pads:
            pad.net = self.pads.get((name, pad.number), "") if pad.number else ""
        self._copper_drawings(one)
        self._texts(node, one, key, turn)
        model.set_field(one, "Reference", name)
        model.set_field(one, "Value", value.strip())
        self.out.footprints.append(one)

    def _copper(self):
        return sorted(self.layers.copper.values(), key=model.copper_order)

    def _copper_drawings(self, one):
        """What a package draws on copper belongs to the pad it touches: with that pad's net it is no short."""
        drawings = [g for g in one.graphics if g.layer.endswith(".Cu") and g.kind != "text"]
        if not drawings:
            return
        spots = []
        for pad in one.pads:
            if not items.has_copper(pad):
                continue
            matrix = place.turn(pad.angle, pad.x, pad.y)
            layers = place.expand_layers(pad.layers, self._copper())
            spots += [(pad, layers, shape) for shape in items.pad_shapes(pad, matrix)]
        todo = [(g, items.graphic_shapes(g)) for g in drawings]
        groups = []  # what hangs together, piece by piece: [{(net, number of the pad)}, [(graphic, shapes)]]
        for graphic, shapes in todo:
            pads = [pad for pad, layers, spot in spots if graphic.layer in layers and any(geom.touches(spot, s) for s in shapes)]
            mine, rest = [{(pad.net, pad.number) for pad in pads}, [(graphic, shapes)]], []
            for other in groups:
                if any(g.layer == graphic.layer and any(geom.touches(a, b) for a in ss for b in shapes) for g, ss in other[1]):
                    mine = [mine[0] | other[0], other[1] + mine[1]]
                else:
                    rest.append(other)
            groups = rest + [mine]
        for pads, many in groups:
            nets = {net for net, _number in pads if net}
            if len(nets) == 1:
                for graphic, _shapes in many:
                    graphic.net = next(iter(nets))
            elif len(nets) > 1:
                self.counts["packages whose copper joins two nets"] += 1
                one.net_ties.append(", ".join(sorted(number for _net, number in pads if number)))

    def _texts(self, node, one, key, turn):
        """Every text gets the place and the turn it has in EAGLE; a moved one is an <attribute> of the element."""
        matrix = place.footprint_matrix(one)
        a, b, c, d, e, f = matrix
        back = (a, c, b, d, -(a * e + b * f), -(c * e + d * f))  # (a turn's other way round)
        side = "F" if one.side == "front" else "B"
        smashed = node.yes("smashed")
        ox, oy = node.point()

        def put(target, angle, style, spot, spin):
            x, y = place.apply(back, *spot)
            if isinstance(target, model.Field):
                target.x, target.y = x, y
            else:
                target.points = [(x, y)]
            target.angle, target.style, target.upright = tidy(angle - one.angle), style, not spin and not 90 < angle <= 270

        for text, where in self.shelf.texts.get(key, ()):
            target = one.graphics[where] if isinstance(where, int) else model.find_field(one, where)
            px, py = turn.apply(*text.point())
            spot = self.frame((ox + px, oy + py))
            own = turn_of(text)
            angle, style = draw.stand(draw.style_of(text), own, turn)
            put(target, angle, style, spot, own.spin or turn.spin)
            if isinstance(where, str):
                target.hidden = smashed
        taken = set()
        for text in node.all("attribute"):
            name = text.get("name")
            field = model.find_field(one, {"NAME": "Reference", "VALUE": "Value"}.get(name.upper(), name))
            if field is None:
                field = model.Field(name, layer=side + ".Fab", hidden=True, uid=model.new_uid())
                one.fields.append(field)
            if name.upper() not in ("NAME", "VALUE"):
                field.value = text.get("value")
            if not text.get("x") or text.get("display") == "off":
                if name.upper() in ("NAME", "VALUE"):
                    field.hidden = True
                continue
            own = turn_of(text)
            angle, style = draw.stand(draw.style_of(text), own)
            if name.upper() in taken:  # (shown a second time: a text of the part's that says the same)
                words = "${%s}" % {"NAME": "REFERENCE"}.get(name.upper(), name.upper() if name.upper() == "VALUE" else name)
                more = model.Graphic("text", layer=self.layers.name(int(text.number("layer"))), text=words)
                put(more, angle, style, self.frame(text.point()), own.spin)
                one.graphics.append(more)
                continue
            taken.add(name.upper())
            put(field, angle, style, self.frame(text.point()), own.spin)
            field.layer, field.hidden = self.layers.name(int(text.number("layer"))), False
            field.show_name = text.get("display") in ("name", "both")

    # ------------------------------------------------------------------------------------------ free drawings
    def _plain(self, node):
        out, tag = self.out, node.tag
        if tag == "hole":
            self._hole(node)
            return
        number = int(node.number("layer"))
        if tag == "text":
            words, _variable = self.shelf.words(node.text)
            if words.strip():
                out.graphics.append(self._new(draw.text(node, self.frame, self.layers.name(number), words=words)))
        elif tag == "dimension":
            self.shelf.counts["dimensions"] += 1
            out.graphics += [self._new(one) for one in draw.dimension(node, self.frame, self.layers.name(number))]
        elif tag in ("wire", "circle", "rectangle", "polygon"):
            if number in draw.RESTRICT:
                out.zones += self.shelf.keepout(node, self.frame, number)
            elif number in draw.KEEPOUT and tag != "wire":
                self._keepout(node, number)
            elif node.get("pour") == "cutout" and number in self.layers.copper:
                self._cutout([self.frame(p) for p in draw.outline_of(node)], max(1_000, node.nm("width", 0)), self.layers.copper[number])
            else:
                if number == draw.MILLING:
                    self.shelf.counts["milling"] += 1
                out.graphics += [self._new(one) for one in draw.drawn(node, self.frame, self.layers.name(number))]
        else:
            self.counts[tr("<{element}> on the board", element=tag)] += 1

    @staticmethod
    def _new(one):
        one.uid = model.new_uid()
        return one

    def _keepout(self, node, number):
        no = dict.fromkeys(board_ops.KEEPOUT, False)
        for polygon in self.shelf.areas(node):
            rings = [[self.frame(p) for p in ring] for ring in polygon]
            layer = "F.Cu" if number == 39 else "B.Cu"
            self.out.zones.append(model.Zone(layers=[layer], outline=[rings], keepout=dict(no, footprints=True), clearance=0, name=draw.TITLES[number]))

    def _hole(self, node):
        """A hole of the board itself: with us it needs a footprint to be in."""
        made = hole(node, draw.Frame())
        x, y = self.frame(node.point())
        made.x = made.y = 0
        made.uid = model.new_uid()
        self._mask(made)
        self.holes = getattr(self, "holes", 0) + 1
        name = "Hole_%smm" % ("%.2f" % (made.drill / MM)).rstrip("0").rstrip(".")
        fields = [
            model.Field(key, text, layer=layer, hidden=True, uid=model.new_uid())
            for key, text, layer in (("Reference", "HOLE%d" % self.holes, "F.SilkS"), ("Value", name, "F.Fab"))
        ]
        self.out.footprints.append(model.BoardFootprint(
            name=name, library="EAGLE", kind="", board_only=True, in_bom=False, in_positions=False, pads=[made], fields=fields, x=x, y=y,
            locked=node.yes("locked"),
        ))  # fmt: skip

    def _mask(self, pad):
        margin = self.rules.stop(pad.width)
        if margin != self.out.mask_margin:
            pad.mask_margin = margin

    # ---------------------------------------------------------------------------------------- build-up and rules
    def _stack(self):
        rules, out = self.rules, self.out
        numbers = rules.copper
        copper, between = rules.lengths("mtCopper"), rules.lengths("mtIsolate")
        out.stack = stack = model.default_stack(len(numbers))
        layers = [one for one in stack if one.kind == "copper"]
        gaps = [one for one in stack if one.name.startswith("dielectric")]
        for layer, number in zip(layers, numbers):
            if number <= len(copper) and copper[number - 1] > 0:
                layer.thickness = copper[number - 1]
        for gap, number in zip(gaps, numbers):
            if number <= len(between) and between[number - 1] > 0:
                gap.thickness = between[number - 1]
            gap.kind = "prepreg" if rules.bonded(number) else "core"
        out.thickness = sum(one.thickness for one in stack)

    def _rules(self):
        rules, given = model.Rules(), self.rules
        pairs = {name: given.length("md" + name) for name in ("WireWire", "WirePad", "WireVia", "PadPad", "PadVia", "ViaVia")}
        least = min(pairs.values())
        ring = min(given.length(one) for one in ("rlMinPadTop", "rlMinPadBottom", "rlMinViaOuter"))
        rules.clearance, rules.track, rules.drill = least, given.length("msWidth"), given.length("msDrill")
        rules.annular = ring
        rules.via = rules.drill + 2 * given.length("rlMinViaOuter")
        rules.micro_drill = min(rules.drill, given.length("msMicroVia"))
        rules.micro_via = rules.micro_drill + 2 * given.length("rlMinMicroViaOuter")
        rules.hole_to_hole, rules.edge_clearance = given.length("mdDrill"), given.length("mdCopperDimension")
        rules.hole_clearance = min(rules.edge_clearance, ring + least)
        rules.text_height = rules.text_thickness = rules.silk_clearance = 0  # (EAGLE has no such limits)
        custom = []
        self._classes(rules, least, custom)
        self._pairs(pairs, least, custom)
        if custom:
            rules.custom = "(version 1)\n" + "\n".join(custom) + "\n"
        return rules

    def _classes(self, rules, least, custom):
        nodes = self.node.inside("classes", "class")
        table = {}
        for node in nodes:
            for one in node.all("clearance"):
                key = tuple(sorted((int(node.number("number")), int(one.number("class")))))
                table[key] = max(table.get(key, 0), one.nm("value", 0))
        ring = self.rules
        self.class_names = names = {}
        first = rules.classes[0]
        first.clearance = max(least, table.get((0, 0), 0))
        found = []
        for node in nodes or ():
            number = int(node.number("number"))
            name = "Default" if number == 0 else node.get("name") or "class %d" % number  # no-tr
            while number and (name in names.values() or name == "Default"):
                name += "_%d" % number
            names[number] = name
            one = first if number == 0 else model.NetClass(name=name, priority=number)
            one.track = max(rules.track, node.nm("width", 0)) or one.track
            one.via_drill = max(rules.drill, node.nm("drill", 0)) or one.via_drill
            one.via = one.via_drill + 2 * ring.ring(one.via_drill, "ViaOuter")
            one.clearance = max(least, table.get((number, number), 0))
            one.pair_width, one.pair_gap = one.track, one.clearance
            if number:
                rules.classes.append(one)
            found.append((number, one))
        ours = dict(found)
        for (a, b), value in sorted(table.items()):
            if a != b and value and a in ours and b in ours:
                value = max(value, least)
                if value != max(ours[a].clearance, ours[b].clearance):
                    custom.append(_rule("EAGLE: %s to %s" % (ours[a].name, ours[b].name), "A.NetClass == '%s' && B.NetClass == '%s'" % (  # no-tr
                        _quoted(ours[a].name), _quoted(ours[b].name)), value))
        for node in self.node.inside("signals", "signal"):
            number = int(node.number("class"))
            if number and names.get(number):
                rules.assignments[barred(node.get("name"))] = [names[number]]

    def _pairs(self, pairs, least, custom):
        """Distances that EAGLE has for each pair of kinds: rules of their own where they are more than the smallest."""
        kinds = {"Wire": "Track", "Pad": "Pad", "Via": "Via"}
        for name, value in pairs.items():
            if value > least:
                one, two = (kinds[name[:4]], kinds[name[4:]]) if name.startswith("Wire") else (kinds[name[:3]], kinds[name[3:]])
                condition = "A.Type == '%s' && B.Type == '%s' && A.NetClass == 'Default' && B.NetClass == 'Default'" % (one, two)  # no-tr
                custom.append(_rule("EAGLE: %s to %s" % (one.lower(), two.lower()), condition, value))  # no-tr: a name in the board's file

    # ---------------------------------------------------------------------------------------- what to say
    def _tell(self):
        report, out, counts = self.report, self.out, self.counts
        report.counts.update({
            "footprints": len([one for one in out.footprints if not one.board_only]), "tracks": len(out.tracks), "vias": len(out.vias),
            "pours": len([one for one in out.zones if not one.keepout]), "copper layers": len(self.layers.copper), "not routed": counts.pop("airwires", 0),
        })  # fmt: skip
        if self.lost:
            report.say(tr("Parts are missing on the board, because the file does not have their packages: {parts}.", parts=some(self.lost)))
        if self.holes:
            report.say(trn("{n} hole of the board itself became small parts without a name on the parts list.",
                           "{n} holes of the board itself became small parts without a name on the parts list.", self.holes))
        if counts["vias"]:
            report.say(trn("{n} via is drawn square or octagonal in EAGLE: ours are round, of the same width.",
                           "{n} vias are drawn square or octagonal in EAGLE: ours are round, of the same width.", counts.pop("vias")))
        if counts["packages whose copper joins two nets"]:
            report.say(trn("{n} part has copper that touches pads of two nets (a jumper that is closed on the board, an antenna): they are kept as net ties.",
                           "{n} parts have copper that touches pads of two nets (a jumper that is closed on the board, an antenna): they are kept as net ties.",
                           counts.pop("packages whose copper joins two nets")))
        if self.variants:  # (the same words as for the schematic: said once)
            report.say(variants_said(self.variants, self.variant))
        say_counts(self.shelf.counts, report)
        say_counts(+counts, report)
        for number, count in sorted(self.layers.missing.items()):
            report.say(trn("{n} thing on EAGLE's copper layer {layer}, which this board does not have: on a layer of their own now.",
                           "{n} things on EAGLE's copper layer {layer}, which this board does not have: on a layer of their own now.", count, layer="%d" % number))
        extra = [self.layers.titles.get(n) or str(n) for n in self.layers.user]
        if extra:
            report.say(tr("EAGLE's layers without a counterpart here keep their names as user layers: {layers}.", layers=some(extra, 10)))
        if any(one for one in out.zones if not one.keepout):
            report.say(NOT_POURED)
        same = [name for name in ("mdSmdPad", "mdSmdSmd", "mdSmdVia") if self.rules.length(name)]
        if same and self.rules.given:
            report.say(tr("EAGLE's distances inside one net (SMD to SMD, pad and via) are not checked here."))
        if self.node.inside("autorouter", "pass"):
            report.say(tr("The settings of EAGLE's autorouter are kept in the design, but ours does not use them."))
        approved = len(self.node.inside("errors", "approved"))
        if approved:
            report.say(trn("{n} finding on the board that had been approved in EAGLE will show again if our check finds the same.",
                           "{n} findings on the board that had been approved in EAGLE will show again if our check finds the same.", approved))
        if self.node.inside("fusionsync") or self.node.inside("fusionteam"):
            report.say(tr("The link to a Fusion design in the cloud is not kept."))

    holes = 0


def _rule(name, condition, value):
    return '(rule "%s" (condition "%s") (constraint clearance (min %smm)))' % (  # no-tr
        name.replace('"', "'"), condition, ("%.6f" % (value / MM)).rstrip("0").rstrip("."))


def _quoted(name):
    return name.replace("'", "").replace('"', "")


def kept(node):
    """What of the board has no place in our design, for design.extra: the design rules and the autorouter's passes."""
    rules = node.child("designrules")
    out = {"designrules": {one.get("name"): one.get("value") for one in rules.all("param")} if rules is not None else {}}
    passes = {}
    for one in node.inside("autorouter", "pass"):
        passes[one.get("name")] = {p.get("name"): p.get("value") for p in one.all("param")}
    if passes:
        out["autorouter"] = passes
    approved = [one.get("hash") for one in node.inside("errors", "approved")]
    if approved:
        out["approved"] = approved
    return out


__all__ = ["read_board", "kept", "Source", "Turn", "clean", "math", "plain"]
