# SPDX-License-Identifier: LGPL-2.1-or-later
"""EAGLE's libraries: packages as our Footprints, symbols with their devices as our Symbols and Parts.

EAGLE keeps apart what a symbol looks like and which package's pad each of its pins is (a "device"). Here a pin has its
pad's number, so there is one Symbol for each device that is used, its gates being the units."""

import re
from collections import Counter

from . import geom, items, model, poly
from . import eagle_draw as draw
from .eagle_xml import EagleFileError, barred, plain, some, turn_of
from .units import MM, angle as tidy
from ..i18n import tr, trn

PIN_LENGTHS = {"point": 0, "short": 2_540_000, "middle": 5_080_000, "long": 7_620_000}
PIN_KINDS = {
    "nc": "no_connect", "in": "input", "out": "output", "io": "bidirectional", "oc": "open_collector", "pwr": "power_in",
    "pas": "passive", "hiz": "tri_state", "sup": "power_in",
}  # fmt: skip
PIN_SHAPES = {"none": "line", "dot": "inverted", "clk": "clock", "dotclk": "inverted_clock"}
OCTAGON = 0.29289322  # what is cut off a square's side for a regular octagon
_VARIABLES = {
    "NAME": "${REFERENCE}", "PART": "${REFERENCE}", "VALUE": "${VALUE}", "LAST_DATE_TIME": "${ISSUE_DATE}",
    "PLOT_DATE_TIME": "${ISSUE_DATE}", "SHEET": "${#}/${##}", "SHEETNR": "${#}", "SHEETS": "${##}",
}  # fmt: skip


def clean(name):
    """A name for a library entry: ":" and "/" have a meaning in our ids, and KiCad opens no schematic with one of \\<>" in them."""
    return re.sub(r"\s+", " ", re.sub(r"[:/\\<>]", "_", name.replace('"', ""))).strip() or "_"


class Shelf:
    """The <libraries> of a file (or the one <library> of a .lbr): finds packages and devices, and makes ours of them once.
    `rules`: draw.DesignRules; `layers`: draw.Layers; `known`: names of attributes that texts may stand for."""

    def __init__(self, libraries, rules=None, layers=None, known=(), stem=""):
        self.rules, self.layers = rules or draw.DesignRules(), layers or draw.Layers()
        self.known = {one.upper() for one in known}
        self.stem = stem
        self.libraries, self.names, self.first = {}, {}, {}
        for node in libraries:
            key = node.get("name"), node.get("urn")
            self.libraries[key] = node
            self.first.setdefault(key[0], key)
            name, count = clean(key[0]), 1
            while name in self.names.values():
                count += 1
                name = "%s_%d" % (clean(key[0]), count)
            self.names[key] = name
        self._index, self.footprints, self.symbols, self._taken = {}, {}, {}, {}
        self.texts = {}  # {footprint key: [(node, "Reference" / "Value" / number in graphics)]}
        self.counts = Counter()  # what could not be shown as it is
        self.shapes = {}  # {symbol id: Device}

    def key(self, library, urn=""):
        if (library, urn) in self.libraries:
            return library, urn
        found = self.first.get(library)
        if found is None:
            raise EagleFileError(tr('The library "{library}" that a part is from is not in the file.', library=library))
        return found

    def find(self, key, group, tag, name):
        """The element `tag` called `name` in <group> of a library, or None."""
        index = self._index.get((key, group))
        if index is None:
            index = self._index[key, group] = {}
            for one in self.libraries[key].inside(group, tag):
                index.setdefault(one.get("name"), one)
        return index.get(name)

    def words(self, text):
        """(what we write for a text with ">...", is it a variable)."""
        name = text.strip()
        if not name.startswith(">") or len(name) < 2:
            return text, False
        low = name[1:].strip().upper()
        if low == "DRAWING_NAME":
            return self.stem or "${PROJECTNAME}", True
        if low in _VARIABLES:
            return _VARIABLES[low], True
        return ("${%s}" % low, True) if low in self.known else (text, False)

    # -------------------------------------------------------------------------------------------- packages
    def footprint(self, library, urn, package):
        """(our Footprint, its key) of a package, None when the file does not have it. Not to be changed: copy it."""
        key = self.key(library, urn) + (package,)
        if key not in self.footprints:
            node = self.find(key[:2], "packages", "package", package)
            self.footprints[key] = None if node is None else self._footprint(key, node)
        return self.footprints[key], key

    def _footprint(self, key, node):
        frame = draw.Frame()
        out = model.Footprint(name=clean(node.get("name")), library=self.names[key[:2]])
        about = node.child("description")
        out.description = plain(about.text) if about is not None else ""
        texts = self.texts[key] = []
        keepouts = {}
        for one in node:
            if one.tag in ("pad", "smd"):
                out.pads.append(self.pad(one) if one.tag == "pad" else self.smd(one))
            elif one.tag == "hole":
                out.pads.append(hole(one, frame))
            elif one.tag == "text":
                self._text(one, out, texts, frame)
            elif one.tag == "dimension":
                self.counts["dimensions"] += 1
                out.graphics += draw.dimension(one, frame, self.layers.name(int(one.number("layer"))))
            elif one.tag in ("wire", "circle", "rectangle", "polygon"):
                number = int(one.number("layer"))
                if number in draw.KEEPOUT:
                    keepouts.setdefault(number, []).append(one)
                elif number in draw.RESTRICT:
                    out.zones += self.keepout(one, frame, number)
                elif number not in draw.HIDDEN:
                    if number == draw.MILLING:
                        self.counts["milling"] += 1
                    out.graphics += draw.drawn(one, frame, self.layers.name(number))
            elif one.tag != "description":
                self.counts[tr("<{element}> in a package", element=one.tag)] += 1
        for number, nodes in keepouts.items():
            out.graphics += self.courtyard(nodes, frame, number)
        drilled = any(pad.kind == "thru" for pad in out.pads)
        out.kind = "through_hole" if drilled else "smd" if any(pad.kind == "smd" for pad in out.pads) else ""
        for name, layer in (("Reference", "F.SilkS"), ("Value", "F.Fab")):
            if model.find_field(out, name) is None:
                out.fields.append(model.Field(name, "", layer=layer, hidden=True))
        out.fields.sort(key=lambda one: ("Reference", "Value").index(one.name))
        return out

    def _text(self, node, out, texts, frame):
        layer = self.layers.name(int(node.number("layer")))
        name = {">NAME": "Reference", ">VALUE": "Value"}.get(node.text.strip().upper())
        if name and model.find_field(out, name) is None:
            made = draw.text(node, frame, layer)
            out.fields.append(model.Field(name, "", *made.points[0], made.angle, layer, upright=made.upright, style=made.style))
            texts.append((node, name))
            return
        words, _variable = self.words(node.text)
        if words.strip():
            texts.append((node, len(out.graphics)))
            out.graphics.append(draw.text(node, frame, layer, words=words))

    def _pad(self, node, kind, **values):
        x, y = node.point()
        turn = turn_of(node)
        made = model.Pad(node.get("name"), kind, x=x, y=-y, angle=tidy(turn.after + 180 if turn.mirror else turn.angle), **values)
        if not node.yes("thermals", True):
            made.zone_connect = 2
        return made

    def pad(self, node):
        """A pad with a hole. Its ring comes from the design rules, unless it was drawn larger."""
        rules, drill, given = self.rules, node.nm("drill"), node.nm("diameter", 0)
        size = rules.size(drill, given, "PadTop")
        shape = node.get("shape", "round")
        first, every = int(rules.number("psFirst", -1)), int(rules.number("psTop", -1))
        fixed = {0: "square", 1: "round", 2: "octagon"}
        if every in fixed and shape not in ("long", "offset"):
            shape = fixed[every]
        if node.yes("first") and first in fixed:
            shape = fixed[first]
        made = self._pad(node, "thru", width=size, height=size, drill=drill, layers=["*.Cu", "*.Mask"])
        made.shape = "circle"
        if shape == "square":
            made.shape = "rect"
        elif shape == "octagon":
            made.shape, made.corner, made.chamfer = "roundrect", 0.0, OCTAGON
            made.chamfers = ["top_left", "top_right", "bottom_left", "bottom_right"]
        elif shape in ("long", "offset"):
            more = int(size * max(0.0, rules.number("psElongation" + shape.capitalize(), 100)) / 100)
            made.shape, made.width = "oval", size + more
            if shape == "offset":
                made.offset_x = more // 2
        if len(self.layers.copper) > 2:
            inner = rules.size(drill, given, "PadInner")
            if inner != size or made.shape != "circle":
                made.stack_mode = "front_inner_back"
                same = {"shape": made.shape, "corner": made.corner, "chamfer": made.chamfer, "chamfers": list(made.chamfers)}
                back = model.PadLayer("B.Cu", width=made.width, height=made.height, offset_x=made.offset_x, **same)
                made.stack = [model.PadLayer("Inner", "circle", inner, inner), back]
        if node.yes("stop", True):
            self._mask(made, rules.stop(size))
        else:
            made.layers = ["*.Cu"]
        return made

    def smd(self, node):
        width, height = abs(node.nm("dx")), abs(node.nm("dy"))
        number = int(node.number("layer", 1))
        side = "B" if number == 16 else "F"
        made = self._pad(node, "smd", width=width, height=height, layers=[self.layers.name(number)])
        short = min(width, height)
        share = self.rules.roundness(short, max(0, min(100, node.number("roundness"))))
        if share >= 0.5:
            made.shape = "circle" if width == height else "oval"
        elif share > 0:
            made.shape, made.corner = "roundrect", share
        if node.yes("cream", True):
            made.layers.append(side + ".Paste")
            less = self.rules.cream(short)
            if less:
                made.margins["paste"] = -less
        if node.yes("stop", True):
            made.layers.append(side + ".Mask")
            self._mask(made, self.rules.stop(short))
        return made

    def _mask(self, pad, margin):
        if margin != self.rules.length("mlMaxStopFrame"):  # (what Board.mask_margin has)
            pad.mask_margin = margin

    # ------------------------------------------------------------------------------------ keep-outs in packages
    def areas(self, node):
        """[polygon] in EAGLE's coordinates that a drawing covers."""
        width = node.nm("width", 0)
        if node.tag == "wire":
            points = draw.wire_points(node)
            if len(points) == 3:
                points = geom.arc_points(points[0], tuple(int(round(v)) for v in points[1]), points[2], draw.ERROR)
            return [poly.grown_chain(geom.Shape(points, max(width, 1000) // 2))]
        if node.tag == "circle":
            (x, y), radius = node.point(), abs(node.nm("radius"))
            if not radius:
                return []
            rings = [geom.circle_points(x, y, radius + width // 2, draw.ERROR)]
            if 0 < width < 2 * radius:
                rings.append(geom.circle_points(x, y, radius - width // 2, draw.ERROR)[::-1])
            return [rings]
        ring = draw.rectangle_of(node) if node.tag == "rectangle" else draw.outline_of(node)
        if len(ring) < 3 or not poly.ring_area(ring):
            return []
        if node.tag == "polygon" and width > 1:
            return poly.offset(poly.clean([ring], "nonzero"), width // 2, draw.ERROR)
        return poly.clean([ring], "nonzero")

    def keepout(self, node, frame, number):
        """The Zones of a drawing on EAGLE's restrict layers."""
        layer = draw.RESTRICT[number]
        layers = [layer] if number != 43 else list(self.layers.copper.values())
        no = dict.fromkeys(("tracks", "vias", "pads", "pour", "footprints"), False)
        no.update({"vias": True} if number == 43 else {"tracks": True, "pour": True})
        out = []
        for polygon in self.areas(node):
            rings = [[frame(p) for p in ring] for ring in polygon]
            out.append(model.Zone(layers=layers, outline=[rings], keepout=dict(no), clearance=0, name=draw.TITLES[number]))
        self.counts["keep-out areas"] += len(out)
        return out

    def courtyard(self, nodes, frame, number):
        """The room a part asks for (layers tKeepout, bKeepout): its courtyard, where the lines close; else just lines."""
        chains, full = [], []
        for node in nodes:
            made = draw.drawn(node, frame, draw.KEEPOUT[number])
            for one in made:
                one.fill = ""
                shapes = items.graphic_shapes(one, None, draw.ERROR, 0)
                chains += [(shape.points, len(full)) for shape in shapes]
                full.append(one)
        _rings, problems = items.join(chains)
        if problems or any(len(chain) < 2 for chain, _n in chains):
            name = self.layers.other(number)
            for one in full:
                one.layer = name
            self.counts["open keepout"] += 1
        return full

    # --------------------------------------------------------------------------------------------- devices
    def device(self, library, urn, deviceset, device):
        """The Device of a part, made once."""
        key = self.key(library, urn) + (deviceset, device)
        if key not in self.symbols:
            parent = self.find(key[:2], "devicesets", "deviceset", deviceset)
            node = next((one for one in parent.inside("devices", "device") if one.get("name") == device), None) if parent is not None else None
            if node is None:
                raise EagleFileError(tr('The device "{deviceset}{device}" of the library "{library}" is not in the file.', deviceset=deviceset, device=device, library=library))
            self.symbols[key] = Device(self, key, parent, node)
        return self.symbols[key]

    def symbol_id(self, key, name):
        """A name in the library that nobody has yet."""
        base = made = clean(name)
        count = 1
        while self._taken.get((key[:2], made.lower()), key) != key:
            count += 1
            made = "%s_%d" % (base, count)
        self._taken[key[:2], made.lower()] = key
        return made


def hole(node, frame, layers=("*.Cu", "*.Mask")):
    x, y = frame(node.point())
    drill = node.nm("drill")
    return model.Pad("", "npth", "circle", x, y, width=drill, height=drill, drill=drill, layers=list(layers))


def full_name(deviceset, device, technology=""):
    """How EAGLE calls a device: "74*00" with the technology LS and the device D is 74LS00D; a "?" stands for the device.
    Without these signs both are put behind the name."""
    name = deviceset.replace("?", device) if "?" in deviceset else deviceset + device
    return name.replace("*", technology) if "*" in name else name + technology


class Device:
    """A device of a library as a Symbol. `gates`: {name: number of the unit}; `pads`: {(gate, pin): [pads]};
    `texts`: {unit: {"NAME": <text>, "VALUE": <text>}}; `supply`: the pin's name of a supply symbol, else ""."""

    def __init__(self, shelf, key, parent, node):
        self.key, self.parent, self.node = key, parent, node
        self.package, self.uservalue, self.prefix = node.get("package"), parent.yes("uservalue"), parent.get("prefix")
        self.package_urn = ""
        self.gates, self.pads, self.texts, self.pins = {}, {}, {}, {}
        self.powered = set()  # {(gate, pin)} of its supply pins
        for one in node.inside("connects", "connect"):
            self.pads.setdefault((one.get("gate"), one.get("pin")), []).extend(one.get("pad").split())
        self.technologies = {
            one.get("name"): {a.get("name"): a.get("value") for a in one.all("attribute")} for one in node.inside("technologies", "technology")
        }
        shelf.known |= {name.upper() for values in self.technologies.values() for name in values}
        library = shelf.names[key[:2]]
        gates = parent.inside("gates", "gate")
        drawings = [shelf.find(key[:2], "symbols", "symbol", one.get("symbol")) for one in gates]
        pins = [pin for one in drawings if one is not None for pin in one.all("pin")]
        self.supply = ""
        if not self.package and len(pins) == 1 and pins[0].get("direction") == "sup":
            self.supply = pins[0].get("name")
        name = shelf.symbol_id(key, full_name(key[2], key[3]))
        self.symbol = out = model.Symbol(name=name, library=library, units=max(1, len(gates)), power="global" if self.supply else "")
        self.real = bool(self.package) or bool(pins) and not self.supply  # (else a frame, a logo, a supply)
        out.on_board, out.in_bom = bool(self.package) or bool(self.supply), bool(self.package)
        seen = set()
        for unit, (gate, drawing) in enumerate(zip(gates, drawings), 1):
            self.gates[gate.get("name")] = unit
            if len(gates) > 1:
                out.unit_names[str(unit)] = gate.get("name")
            seen.add((gate.get("symbol"), gate.get("swaplevel", "0")))
            if drawing is not None:
                self._draw(shelf, drawing, unit, gate.get("name"))
        out.units_locked = len(gates) > 1 and (len(seen) > 1 or next(iter(seen))[1] == "0")
        self._visible()
        about = parent.child("description")
        self.description = plain(about.text) if about is not None else ""
        out.fields = [
            model.Field("Reference", "#PWR" if self.supply else self.prefix or "U", hidden=not self._has("NAME") or bool(self.supply)),
            model.Field("Value", self.supply and barred(self.supply) or full_name(key[2], key[3]), hidden=not self._has("VALUE")),
            model.Field("Footprint", "%s:%s" % (library, clean(self.package)) if self.package else "", hidden=True),
            model.Field("Datasheet", "", hidden=True),
            model.Field("Description", self.description.split("\n")[0], hidden=True),
        ]
        for field, name in ((out.fields[0], "NAME"), (out.fields[1], "VALUE")):
            if self._has(name):
                made = draw.sheet_text(self.texts[min(u for u in self.texts if name in self.texts[u])][name], draw.Frame(up=True))
                (field.x, field.y), field.angle, field.style = made.points[0], made.angle, made.style

    def _has(self, name):
        return any(name in found for found in self.texts.values())

    def _draw(self, shelf, drawing, unit, gate):
        frame = draw.Frame(up=True)
        texts = self.texts[unit] = {}
        for one in drawing:
            if one.tag == "pin":
                self._pin(one, unit, gate)
            elif one.tag == "text":
                name = one.text.strip().upper()
                if name in (">NAME", ">VALUE", ">PART") and name[1:].replace("PART", "NAME") not in texts:
                    texts[name[1:].replace("PART", "NAME")] = one
                    continue
                words = barred(gate) if name == ">GATE" else shelf.words(one.text)[0]
                if words.strip():
                    self.symbol.graphics.append(draw.sheet_text(one, frame, unit, words))
            elif one.tag == "dimension":
                self.symbol.graphics += draw.dimension(one, frame, unit=unit)
            elif one.tag != "description":
                self.symbol.graphics += draw.drawn(one, frame, unit=unit)

    def _pin(self, node, unit, gate):
        name, turn = node.get("name"), turn_of(node)
        x, y = node.point()
        shown = node.get("visible", "both")
        made = model.Pin(
            "", barred(name.split("@")[0]), x, y, tidy(turn.after + 180 if turn.mirror else turn.angle),
            PIN_LENGTHS.get(node.get("length", "long"), 7_620_000), PIN_KINDS.get(node.get("direction", "io"), "bidirectional"),
            PIN_SHAPES.get(node.get("function", "none"), "line"), unit=unit,
        )  # fmt: skip
        self.pins[gate, name] = made
        if node.get("direction") == "pwr":
            self.powered.add((gate, name))
        made.name_size = 1_270_000 if shown in ("pin", "both") else 0
        made.number_size = 1_270_000 if shown in ("pad", "both") else 0
        pads = self.pads.get((gate, name), ())
        made.number = pads[0] if pads else ("1" if self.supply else "" if self.package else name)
        self.symbol.pins.append(made)
        for other in pads[1:]:  # (a pin of several pads: the others lie hidden on the same spot, as KiCad has it)
            twin = made.copy()
            twin.number, twin.hidden, twin.kind = other, True, "passive"
            self.symbol.pins.append(twin)

    def _visible(self):
        pins, out = self.symbol.pins, self.symbol
        for size, hidden in (("name_size", "pin_names_hidden"), ("number_size", "pin_numbers_hidden")):
            if pins and not any(getattr(one, size) for one in pins):
                setattr(out, hidden, True)
                for one in pins:
                    setattr(one, size, 1_270_000)

    def value(self, given, technology):
        """What stands for the part's value: its own, else the device's name (EAGLE leaves it empty where a person should give it)."""
        if given is not None:
            return given.strip()  # (blanks at the ends say nothing)
        return "" if self.uservalue else full_name(self.key[2], self.key[3], technology).strip()

    @property
    def id(self):
        return self.symbol.id


# ----------------------------------------------------------------------------------------------- a whole library
def read_library(root, stem, report):
    """The Library of a .lbr file's root."""
    node = next(iter(root.inside("drawing", "library")), None)
    if node is None:
        raise EagleFileError(tr("This EAGLE file holds no library."))
    if not node.get("name"):
        node.attributes["name"] = stem
    layers = draw.Layers(range(1, 17), root.inside("drawing", "layers", "layer"))
    shelf = Shelf([node], None, layers, stem=stem)
    key = next(iter(shelf.libraries))
    about = node.child("description")
    out = model.Library(name=shelf.names[key], description=plain(about.text) if about is not None else "", source="%s.lbr (EAGLE)" % stem)
    out.license = next((line for line in out.description.split("\n") if re.search(r"licen[sc]e|creative commons|copyright|\bCC[- ]BY", line, re.I)), "")
    broken = []
    for one in node.inside("packages", "package"):
        found, _key = shelf.footprint(*key, one.get("name"))
        out.footprints.append(found)
    for parent in node.inside("devicesets", "deviceset"):
        for one in parent.inside("devices", "device"):
            try:
                device = shelf.device(*key, parent.get("name"), one.get("name"))
            except EagleFileError as problem:
                broken.append(str(problem))
                continue
            out.symbols.append(device.symbol)
            if not device.package:
                continue
            for technology, values in (device.technologies or {"": {}}).items():
                name = full_name(parent.get("name"), one.get("name"), technology)
                fields = {k: v for k, v in values.items() if v}
                out.parts.append(model.Part(
                    name, device.description, "", device.id, model.field_value(device.symbol, "Footprint"), device.value(None, technology),
                    fields=fields, datasheet=fields.get("DATASHEET", ""), source=out.source,
                ))  # fmt: skip
    report.counts.update(symbols=len(out.symbols), footprints=len(out.footprints), parts=len(out.parts))
    report.notes += broken
    if any(not pad.nm("diameter", 0) for one in node.inside("packages", "package") for pad in one.all("pad")):
        report.say(tr("Pads without a size of their own got the ring of copper that EAGLE's usual design rules give them."))
    say_counts(shelf.counts, report)
    if not out.license:
        report.say(tr("The library says nothing of its license."))
    return out


_COUNTED = {  # what is counted: what n of it are told with
    "dimensions": lambda n: trn(
        "{n} dimension became lines and texts: they no longer measure.",
        "{n} dimensions became lines and texts: they no longer measure.", n),
    "milling": lambda n: trn(
        "{n} line on EAGLE's layer Milling: a layer of its own here. If that is a cut-out or a slot, draw it again as part of the outline.",
        "{n} lines on EAGLE's layer Milling: a layer of its own here. If that is a cut-out or a slot, draw it again as part of the outline.", n),
    "keep-out areas": None,
    "open keepout": lambda n: trn(
        "In {n} package the keepout lines do not close: they are drawn on a layer of their own instead of being the courtyard.",
        "In {n} packages the keepout lines do not close: they are drawn on a layer of their own instead of being the courtyard.", n),
    "nc pins": lambda n: trn(
        "{n} pin is of the kind \"not connected\" though a net joins them: passive now.",
        "{n} pins are of the kind \"not connected\" though a net joins them: passive now.", n),
    "pours on no copper layer": lambda n: trn(
        "{n} pour on no copper layer could not be shown.",
        "{n} pours on no copper layer could not be shown.", n),
    "pours without an area": lambda n: trn(
        "{n} pour without an area could not be shown.",
        "{n} pours without an area could not be shown.", n),
    "signal lines on no copper layer": lambda n: trn(
        "{n} signal line on no copper layer could not be shown.",
        "{n} signal lines on no copper layer could not be shown.", n),
    "edges twice": lambda n: trn(
        "{n} line of the board's edge is drawn twice in the same place: kept once.",
        "{n} lines of the board's edge are drawn twice in the same place: kept once.", n),
    "thin pads": lambda n: trn(
        "{n} pad is thinner than the line of the pour round it: joined to it whole, without spokes.",
        "{n} pads are thinner than the line of the pour round it: joined to it whole, without spokes.", n),
    "tracks without a width": lambda n: trn(
        "{n} track without a width could not be shown.",
        "{n} tracks without a width could not be shown.", n),
}  # fmt: skip


def say_counts(counts, report):
    for what, count in counts.items():
        words = _COUNTED.get(what, lambda n, what=what: trn("{n} thing ({element}) could not be shown.", "{n} things ({element}) could not be shown.", n, element=what))
        if words and count:
            report.say(words(count))


def variants_said(names, current):
    if current:
        return tr('The assembly variants ({names}) are not kept apart: the parts are fitted as in "{variant}".', names=some(names), variant=current)
    return tr("The assembly variants ({names}) are not kept apart: the parts are fitted as in the default one.", names=some(names))


def missing_footprints(names, report):
    if names:
        report.say(tr("Packages that the file does not have: {packages}.", packages=some(sorted(names))))
