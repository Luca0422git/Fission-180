# SPDX-License-Identifier: LGPL-2.1-or-later
"""EAGLE's schematics (.sch) as our Schematic.

In EAGLE a net is a list of its pins, and its name counts on every sheet; with us a net is what touches, and names join.
So every piece of a net that EAGLE names gets a global label (or its supply symbol), places where a line meets the middle
of another one get a junction, and at the end the netlist of what was made is compared with the pins EAGLE lists: a
difference is told, never kept quiet."""

import math
import re
from collections import Counter, defaultdict

from . import eagle_draw as draw
from . import model, netlist, place
from .eagle_lib import Shelf, clean, say_counts, variants_said
from .eagle_xml import EagleFileError, Node, barred, plain, some, turn_of
from .units import MM, angle as tidy
from ..i18n import tr, trn

GRID = 2_540_000
EDGE = 10 * MM  # of paper round the drawing
_AUTO = re.compile(r"^[NB]\$\d+$")  # a name EAGLE made up
_PAPERS = (("A4", 297, 210), ("A3", 420, 297), ("A2", 594, 420), ("A1", 841, 594), ("A0", 1189, 841))
_VECTOR = re.compile(r"^(.*)\[(\d+)\.\.(\d+)\]$")


def read_schematic(root, stem, report, signals=None):
    """(Schematic, Source): the source knows EAGLE's names, for the board. `signals`: {(part, pad): net} of the board, where
    there is one: it tells which supply pins EAGLE joined by their names alone."""
    node = next(iter(root.inside("drawing", "schematic")), None)
    if node is None:
        raise EagleFileError(tr("This EAGLE file holds no schematic."))
    return Source(node, root, stem, report, signals).read()


def _pins(ends):
    return some(tr("{part} pin {pin}", part=part, pin=pin) for part, pin in ends)


def bus_name(name):
    """EAGLE's bus name in our notation: "ADDR:A[0..7],!RD" -> "{A[0..7] ~{RD}}", "D[0..7]" stays."""
    _synonym, colon, listed = name.rpartition(":")
    words = [one.strip() for one in listed.split(",") if one.strip()]
    if len(words) == 1 and _VECTOR.match(words[0]) and "!" not in words[0]:
        return words[0]
    if not colon and len(words) < 2:
        return ""  # (just a name: it has no nets)
    return "{%s}" % " ".join(barred(one).replace(" ", "_") for one in words)


class Piece:
    """A segment of a net on a sheet: what hangs together."""

    def __init__(self, node, net, name):
        self.node, self.net, self.name = node, net, name  # EAGLE's name; ours
        self.wires, self.pins, self.labels, self.ports, self.spots = [], [], [], [], []
        self.supplied = False


class Source:
    def __init__(self, node, root, stem, report, signals=None):
        self.signals = signals
        self.node, self.stem, self.report = node, stem, report
        self.version = root.get("version")
        attributes = node.inside("attributes", "attribute")
        self.attributes = {one.get("name").upper(): one.get("value") for one in attributes}
        known = set(self.attributes) | {
            one.get("name") for part in self._all_parts(node) for one in part.all("attribute") if one.get("value")
        }
        self.shelf = Shelf(node.inside("libraries", "library"), known=known, stem=stem)
        self.classes = {one.get("number"): one.get("name") for one in node.inside("classes", "class")}
        self.out = model.Schematic(root=stem + ".kicad_sch", project=stem)
        self.expected = {}  # {(reference, pad): EAGLE's net}
        self.same = []  # [(a net, the module's net on the inner side of a port)]
        self.net_classes = {}  # {EAGLE's net: number of its class}
        self.names = {}  # {EAGLE's net: our net}
        self.parts = {}  # {reference as on the board: (part node, Device)}
        self.shown = Counter()
        self.unplaced, self.gates = [], []

    @staticmethod
    def _all_parts(node):
        return node.inside("parts", "part") + node.inside("modules", "module", "parts", "part")

    def read(self):
        node, out = self.node, self.out
        sheets = node.inside("sheets", "sheet")
        self.variant = next((one.get("name") for one in node.inside("variantdefs", "variantdef") if one.yes("current")), "")
        root = model.Sheet()
        out.sheets[out.root] = root
        root.title = self._title()
        self.modules = {}
        top = Scope(self, node, "/" + root.uid)
        page = None
        if len(sheets) <= 1:
            for one in sheets:
                page = Page(self, top, root, "/" + root.uid)
                page.read(one)
        else:
            for at, one in enumerate(sheets):
                name, sheet, box = self._box(root, one, at)
                page = Page(self, top, sheet, "/%s/%s" % (root.uid, box.uid))
                page.read(one)
        if page is not None:
            page.missing_gates()
        for scope in [top] + [one for many in self.modules.values() for one in many["scopes"]]:
            self.unplaced += scope.unplaced()
        self._check()
        self._tell(sheets)
        return out, self

    def _title(self):
        def word(*names):
            return next((self.attributes[one] for one in names if self.attributes.get(one)), "")

        return model.TitleBlock(title=word("TITLE") or self.stem, revision=word("REV", "REVISION", "VERSION"), company=word("COMPANY"), date=word("DATE"))  # no-tr

    def _box(self, root, node, at):
        """The sheet for EAGLE's page number `at`, as a box on our first sheet."""
        about = node.child("description")
        words = plain(about.text).split("\n")[0][:40] if about is not None else ""
        name = clean(words) if words else "Sheet %d" % (at + 1)  # no-tr
        if any(one.name.lower() == name.lower() for one in root.sheets):
            name = "%s %d" % (name, at + 1)
        file = "%s_%d.kicad_sch" % (self.stem, at + 1)
        sheet = self.out.sheets[file] = model.Sheet()
        box = model.SheetBox(name, file, (10 + at % 4 * 24) * GRID // 2, (10 + at // 4 * 16) * GRID // 2, 20 * GRID // 2, 10 * GRID // 2)
        box.pages = {"/" + root.uid: str(at + 2)}
        root.sheets.append(box)
        return name, sheet, box

    # ------------------------------------------------------------------------------------------------ checking
    def _check(self):
        """What our netlist says against what EAGLE's file lists."""
        self.netlist = made = netlist.build(self.out)
        ours = {key: net for key, net in made.pads.items() if key in self.expected}
        one_of = {}  # {EAGLE's net: the first name of all that ports join with it}

        def first(name):
            while name in one_of:
                name = one_of[name]
            return name

        for outer, inner in self.same:
            if first(outer) != first(inner):
                one_of[first(inner)] = first(outer)
        votes = {}
        for key, name in self.expected.items():
            net = ours.get(key)
            if net:
                votes.setdefault(first(name), Counter())[net] += 1
        taken = {}
        for name, count in votes.items():
            self.names[name] = best = count.most_common(1)[0][0]
            taken.setdefault(best, []).append(name)
        wrong = [key for key, name in self.expected.items() if ours.get(key) != self.names.get(first(name))]
        wrong += [key for name in taken for more in taken[name][1:] for key, net in self.expected.items() if first(net) == more]
        self.names.update({name: self.names[first(name)] for name in one_of if first(name) in self.names})
        extra = [key for key, net in made.pads.items() if key not in self.expected and net in taken and key[1]]
        self.wrong, self.extra = sorted(set(wrong)), sorted(set(extra))
        if self.wrong:
            self.report.say(
                trn("{n} pin is joined to another net than in EAGLE: {pins}. Look at them before you go on.",
                    "{n} pins are joined to another net than in EAGLE: {pins}. Look at them before you go on.", len(self.wrong), pins=_pins(self.wrong))
            )
        if self.extra:
            self.report.say(
                trn("{n} pin touches a line or another pin although EAGLE has no connection there: {pins}.",
                    "{n} pins touch a line or another pin although EAGLE has no connection there: {pins}.", len(self.extra), pins=_pins(self.extra))
            )

    def _tell(self, sheets):
        report, node = self.report, self.node
        report.counts.update(sheets=len(sheets), parts=len(self.netlist.parts), nets=len(self.names))
        say_counts(self.shelf.counts, report)
        if self.shown["labels"]:
            report.say(trn("{n} net has a label now, where EAGLE only knew the name: with us a name joins what is drawn apart.",
                           "{n} places on nets have a label now, where EAGLE only knew the name: with us a name joins what is drawn apart.", self.shown["labels"]))
        if self.shown["renamed supplies"]:
            report.say(tr("Supply symbols are named after the net they are on, which is another name than was written: {symbols}.", symbols=some(self.renamed)))
        if self.shown["implied"]:
            report.say(trn("{n} supply pin has a label now: EAGLE joins a supply pin that nobody wired to the net of its name.",
                           "{n} supply pins have a label now: EAGLE joins a supply pin that nobody wired to the net of its name.", self.shown["implied"]))
        if self.gates:
            report.say(tr("Supply gates that were on no sheet in EAGLE are drawn below the last one: {gates}.", gates=some(self.gates)))
        if self.shown["bus"]:
            report.say(trn("{n} bus without a list of nets in its name is drawn as a bus but joins nothing.",
                           "{n} buses without a list of nets in their names are drawn as buses but join nothing.", self.shown["bus"]))
        if self.unplaced:
            report.say(tr("Parts that are on no sheet: {parts}.", parts=some(self.unplaced)))
        variants = [one.get("name") for one in node.inside("variantdefs", "variantdef") if one.get("name")]
        if variants:
            report.say(variants_said(variants, self.variant))
        if len(sheets) > 1:
            report.say(trn("EAGLE's {n} sheet is a box on a first sheet of its own: open it to see its page.", "EAGLE's {n} sheets are boxes on a first sheet of their own: open one to see its page.", len(sheets)))
        approved = len(node.inside("errors", "approved"))
        if approved:
            report.say(trn("{n} finding that had been approved in EAGLE will show again if our check finds the same.",
                           "{n} findings that had been approved in EAGLE will show again if our check finds the same.", approved))
        if node.inside("groups", "schematic_group"):
            report.say(tr("Groups of the schematic are not kept."))

    renamed = ()

    # ------------------------------------------------------------------------------------------------- modules
    def module(self, name):
        """{"file", "sheet", "node", "scopes"} of a module, made at its first use."""
        found = self.modules.get(name)
        if found is None:
            node = next((one for one in self.node.inside("modules", "module") if one.get("name") == name), None)
            if node is None:
                raise EagleFileError(tr('The module "{name}" is not in the file.', name=name))
            file = "%s.kicad_sch" % clean("%s_%s" % (self.stem, name))
            found = self.modules[name] = {"file": file, "sheet": self.out.sheets.setdefault(file, model.Sheet()), "node": node, "scopes": []}
        return found


class Scope:
    """The parts and nets of the whole schematic, or of one use of a module. `mark`: the instance's name ("" outside)."""

    def __init__(self, source, node, path, mark="", offset=0):
        self.source, self.node, self.path, self.mark, self.offset = source, node, path, mark, offset
        self.parts = {one.get("name"): one for one in node.inside("parts", "part")}
        self.placed, self.gates = set(), set()  # the names of parts; (part, gate)
        self.pieces = Counter()  # {net: how many pieces it has on all sheets}
        self.ports = {one.get("name"): one for one in node.inside("ports", "port")}
        for sheet in node.inside("sheets", "sheet"):
            for net in sheet.inside("nets", "net"):
                self.pieces[net.get("name")] += len(net.all("segment"))
                source.net_classes.setdefault(self.net(net.get("name")), net.get("class", "0"))

    def net(self, name):
        return "%s:%s" % (self.mark, name) if self.mark else name

    def reference(self, name):
        """A part's name on the board: in a module its number is moved on, or the instance's name stands before it."""
        if not self.mark:
            return name
        if self.offset:
            found = re.match(r"^(.*?)(\d+)$", name)
            if found:
                return "%s%d" % (found.group(1), int(found.group(2)) + self.offset)
        return "%s:%s" % (self.mark, name)

    def unplaced(self):
        return [self.reference(name) for name in self.parts if name not in self.placed]


class Page:
    """One EAGLE sheet that goes onto one of ours."""

    def __init__(self, source, scope, sheet, path, repeat=False, base=0):
        self.source, self.scope, self.sheet, self.path = source, scope, sheet, path
        self.repeat = repeat  # (a module's sheet that is there already: only the references of this use are added)
        self.base = base  # (a module's second page lies to the right of the first)
        self.symbols = {}  # {(part, gate): (SheetSymbol, Device)}
        self.cut = []  # second halves of lines that were cut
        self.joined = set()  # {(part, gate, pin)} that a net lists
        self.foreign = []

    def read(self, node):
        self._paper(node)
        for one in node.inside("instances", "instance"):
            self._instance(one)
        for one in node.inside("moduleinsts", "moduleinst"):
            self._module(one)
        if not self.repeat:
            for one in (inner for part in node.all("plain") for inner in part):
                self._plain(one)
        pieces = []
        for net in node.inside("nets", "net"):
            for one in net.all("segment"):
                pieces.append(self._piece(net, one))
        if self.repeat:
            return
        buses = [(bus, one) for bus in node.inside("busses", "bus") for one in bus.all("segment")]
        for bus, one in buses:
            self._bus(bus, one)
        self.lines = [(n, wire) for n, wire in enumerate(self.sheet.wires)]
        self.touching = netlist.Lines(self.lines)
        self.pin_spots = {}
        for piece in pieces:
            for spot in piece.pins:
                self.pin_spots.setdefault(spot, []).append(piece)
        self._implied(self.symbols.items())
        for piece in pieces:
            self._joints(piece)
        for piece in pieces:
            self._labels(piece)
        self._off_buses()

    # ------------------------------------------------------------------------------------------------- the paper
    def _paper(self, node):
        """Finds the paper that holds the drawing and moves the drawing onto it, by whole steps of the grid."""
        xs, ys = [], []

        def add(points):
            for x, y in points:
                xs.append(x)
                ys.append(y)

        def go(one):
            for inner in one:
                if inner.tag in ("wire", "rectangle", "frame"):
                    add(inner.ends())
                elif "x" in inner.attributes:
                    add([inner.point()])
                go(inner)

        for name in ("plain", "nets", "busses", "moduleinsts"):
            for one in node.all(name):
                go(one)
        for one in node.inside("instances", "instance"):
            device = self._device(self.scope.parts.get(one.get("part")))
            if device is None:
                continue
            unit = device.gates.get(one.get("gate"), 1)
            placed = self._placed(one, device, unit, draw.Frame())
            matrix = place.symbol_matrix(placed)
            points = [p for graphic in device.symbol.graphics if graphic.unit == unit for p in graphic.points]
            points += [(pin.x, pin.y) for pin in device.symbol.pins if pin.unit == unit] or [(0, 0)]
            add((x, -y) for x, y in (place.apply(matrix, *p) for p in points))
        if not xs:
            xs, ys = [0], [0]
        left, top = min(xs) - EDGE, max(ys) + EDGE
        dx, dy = -(left // GRID) * GRID, -(-top // GRID) * GRID
        if not self.base:
            wide, high = max(xs) + dx + EDGE, dy - min(ys) + EDGE
            name = next((one for one, w, h in _PAPERS if wide <= w * MM and high <= h * MM), "")
            self.sheet.paper = name or "User %d %d" % (-(-wide // MM), -(-high // MM))  # no-tr
        self.frame = draw.Frame(dx + self.base, dy)
        self.wide = max(xs) + dx + EDGE

    # ------------------------------------------------------------------------------------------------- the parts
    def _device(self, part):
        if part is None:
            return None
        return self.source.shelf.device(part.get("library"), part.get("library_urn"), part.get("deviceset"), part.get("device"))

    def _placed(self, node, device, unit, frame):
        turn = turn_of(node)
        x, y = frame(node.point())
        return model.SheetSymbol(device.id, x=x, y=y, angle=turn.angle, mirror="y" if turn.mirror else "", unit=unit)

    def _instance(self, node):
        source, name = self.source, node.get("part")
        part = self.scope.parts.get(name)
        if part is None:
            raise EagleFileError(tr('Line {line}: the part "{part}" is on a sheet but not in the list of parts.', line="%d" % (node.line,), part=name))
        self.scope.placed.add(name)
        self.scope.gates.add((name, node.get("gate")))
        device = self._device(part)
        reference = self.scope.reference(name)
        source.parts[reference] = (part, device)
        unit = device.gates.get(node.get("gate"))
        if unit is None:
            raise EagleFileError(tr('Line {line}: the part "{part}" has no gate "{gate}".', line="%d" % (node.line,), part=name, gate=node.get("gate")))
        shown = reference if device.real else "#" + reference
        if self.repeat:
            old = self.sheet_symbols[name, node.get("gate")]
            old.instances[self.path] = [shown, unit]
            self.symbols[name, node.get("gate")] = (old, device)
            return
        placed = self._placed(node, device, unit, self.frame)
        if self.scope.mark and device.supply:  # (in a module a supply counts for that module only)
            key = device.id + " (local)"
            if key not in source.out.symbols:
                source.out.symbols[key] = twin = device.symbol.copy()
                twin.name, twin.power = twin.name + " (local)", "local"
            placed.symbol = key
        else:
            source.out.symbols.setdefault(device.id, device.symbol)
        placed.instances[self.path] = [shown, unit]
        placed.in_bom, placed.on_board = device.symbol.in_bom, device.symbol.on_board
        placed.in_positions = device.symbol.on_board
        self._fields(node, part, placed, device, shown)
        self.sheet.symbols.append(placed)
        self.symbols[name, node.get("gate")] = (placed, device)

    def _fields(self, node, part, placed, device, reference):
        technology, given, fitted = part.get("technology"), part.get("value", None), True
        for one in part.all("variant"):
            if one.get("name") == self.source.variant:
                fitted = one.yes("populate", True)
                technology, given = one.get("technology", technology), one.get("value", given)
        placed.fitted = fitted
        values = dict(device.technologies.get(technology) or {})
        values.update({one.get("name"): one.get("value") for one in part.all("attribute")})
        value = device.value(given, technology)
        values.pop("NAME", None)
        values.pop("VALUE", None)
        datasheet = next((v for k, v in values.items() if k.upper() == "DATASHEET"), "")
        about = next((v for k, v in values.items() if k.upper() == "DESCRIPTION"), device.description.split("\n")[0])
        fields = placed.fields
        fields.append(model.Field("Reference", reference))
        fields.append(model.Field("Value", value))
        fields.append(model.Field("Footprint", model.field_value(device.symbol, "Footprint"), hidden=True))
        fields.append(model.Field("Datasheet", datasheet, hidden=True))
        fields.append(model.Field("Description", about, hidden=True))
        for key, text in values.items():
            if model.find_field(placed, key) is None:
                fields.append(model.Field(key, text or "", hidden=True))
        drawn = device.texts.get(placed.unit, {})
        matrix = place.symbol_matrix(placed)
        for field in fields:
            field.x, field.y, field.hidden = placed.x, placed.y, True
        smashed = {one.get("name").upper(): one for one in node.all("attribute")}
        for name, field in (("NAME", fields[0]), ("VALUE", fields[1])):
            if name in drawn and not node.yes("smashed"):
                made = draw.sheet_text(drawn[name], draw.Frame(up=True))
                field.x, field.y = place.apply(matrix, *made.points[0])
                field.angle, field.style, field.hidden = made.angle, made.style, False
        for name, one in smashed.items():
            field = fields[0] if name in ("NAME", "PART") else model.find_field(placed, name)
            if field is None or not one.get("x") or one.get("display") == "off":
                continue
            self._loose(field, one, placed)
        if device.supply:
            fields[0].hidden = True

    def _loose(self, field, node, placed):
        """A text that was moved away from its symbol: its place is the sheet's, but with us its turn counts from the symbol."""
        turn, style = turn_of(node), draw.style_of(node)
        angle = turn.after
        if turn.mirror:
            style.justify = draw._SWAP[style.justify]
        plain_one = model.SheetSymbol()  # (one that is not turned: how the text stands on the sheet)
        angle, justify, vertical = place.symbol_text(plain_one, angle, style.justify, style.vertical)
        field.angle, style.justify, style.vertical = place.symbol_text_for(placed, angle, justify, vertical)
        field.x, field.y = self.frame(node.point())
        field.style, field.hidden = style, False
        field.show_name = node.get("display") in ("name", "both")

    # -------------------------------------------------------------------------------------------------- modules
    def _module(self, node):
        source, name = self.source, node.get("name")
        found = source.module(node.get("module"))
        turn = turn_of(node)
        x, y = self.frame(node.point())
        inner = found["node"]
        wide, high = inner.nm("dx", 20 * MM), inner.nm("dy", 20 * MM)
        if turn.angle % 180:
            wide, high = high, wide
        if not self.repeat:
            box = model.SheetBox(name, found["file"], x - wide // 2, y - high // 2, wide, high)
            for port in inner.inside("ports", "port"):
                spot = self._port(node, port, inner)
                side = port.get("side", "left")
                angle = {"right": 0, "top": 90, "left": 180, "bottom": 270}.get(side, 180)
                angle = tidy(180 - angle - turn.angle if turn.mirror else angle + turn.angle)
                kind = {"in": "input", "out": "output", "io": "bidirectional", "hiz": "tri_state"}.get(port.get("direction"), "passive")
                box.pins.append(model.SheetPin(barred(port.get("name")), kind, *spot, angle))
            box.pages = {self.path: str(len(source.modules) + sum(len(one["scopes"]) for one in source.modules.values()) + 1)}
            self.sheet.sheets.append(box)
        else:
            box = next(one for one in self.sheet.sheets if one.name == name)
            box.pages[self.path] = str(sum(len(one["scopes"]) for one in source.modules.values()) + 2)
        mark = self.scope.net(name)
        path = self.path + "/" + box.uid
        if path.count("/") > 20:
            raise EagleFileError(tr("The modules of this schematic hold each other."))
        scope = Scope(source, inner, path, mark, int(node.number("offset")))
        again = bool(found["scopes"])
        found["scopes"].append(scope)
        base = 0
        for at, sheet in enumerate(inner.inside("sheets", "sheet")):
            page = Page(source, scope, found["sheet"], path, again, base)
            if again:
                page.sheet_symbols = found["symbols"]
            page.read(sheet)
            if not again:
                found.setdefault("symbols", {}).update({key: one[0] for key, one in page.symbols.items()})
                base += page.wide
        if base and len(inner.inside("sheets", "sheet")) > 1 and not again:
            found["sheet"].paper = "User %d 594" % -(-base // MM)  # no-tr

    def _port(self, node, port, inner):
        """Where a module's port is on the sheet: on the box's side, so far from its middle."""
        wide, high = inner.nm("dx", 20 * MM), inner.nm("dy", 20 * MM)
        along = port.nm("coord", 0)
        x, y = {"left": (-wide // 2, along), "right": (wide // 2, along), "top": (along, high // 2), "bottom": (along, -high // 2)}.get(
            port.get("side", "left"), (0, 0)
        )
        x, y = turn_of(node).apply(x, y)
        cx, cy = node.point()
        return self.frame((cx + x, cy + y))

    # ----------------------------------------------------------------------------------------- nets and buses
    def _piece(self, net, node):
        source, scope = self.source, self.scope
        name = net.get("name")
        piece = Piece(node, name, barred(name))
        full = scope.net(name)
        for one in node:
            if one.tag == "pinref":
                self._pin(piece, one, full)
                continue
            if one.tag == "portref":
                source.same.append((full, scope.net("%s:%s" % (one.get("moduleinst"), one.get("port")))))
            if self.repeat:
                continue
            elif one.tag == "wire":
                points = [self.frame(p) for p in draw.wire_points(one)]
                ends = (points[0], points[-1])
                if ends[0] != ends[1]:
                    made = model.Wire(list(ends), line=draw._STYLES.get(one.get("style"), ""))
                    piece.wires.append(made)
                    self.sheet.wires.append(made)
            elif one.tag == "junction":
                x, y = self.frame(one.point())
                piece.spots.append((x, y))
                self.sheet.junctions.append(model.Junction(x, y))
            elif one.tag == "label":
                piece.labels.append(one)
            elif one.tag == "portref":
                box = next((b for b in self.sheet.sheets if b.name == one.get("moduleinst")), None)
                pin = next((p for p in box.pins if p.text == barred(one.get("port"))), None) if box else None
                if pin is not None:
                    piece.pins.append((pin.x, pin.y))
                    piece.ports.append(pin)
            elif one.tag not in ("probe",):
                source.shelf.counts[tr("<{element}> on a net", element=one.tag)] += 1
        return piece

    def _pin(self, piece, node, full):
        found = self.symbols.get((node.get("part"), node.get("gate")))
        if found is None:
            return  # (its part is said to be on no sheet)
        placed, device = found
        pin = device.pins.get((node.get("gate"), node.get("pin")))
        if pin is None:
            self.source.report.say(tr('{part} has no pin "{pin}" in this file.', part=node.get("part"), pin=node.get("pin")))
            return
        self.joined.add((node.get("part"), node.get("gate"), node.get("pin")))
        if pin.kind == "no_connect":  # (KiCad joins a pin of this kind to nothing, whatever is drawn at it)
            pin.kind = "passive"
            self.source.shelf.counts["nc pins"] += 1
        spot = place.apply(place.symbol_matrix(placed), pin.x, pin.y)
        if spot not in piece.pins:
            piece.pins.append(spot)
        if device.supply:
            piece.supplied = True
            if not self.repeat:
                self._supply(piece, placed, device)
            return
        reference = self.scope.reference(node.get("part"))
        for pad in device.pads.get((node.get("gate"), node.get("pin")), ()) if device.package else (pin.number,):
            self.source.expected[reference, pad] = full

    def _implied(self, symbols):
        """Supply pins that no net lists: EAGLE joins them to the net that has the pin's name."""
        source, scope = self.source, self.scope
        for (part, gate), (placed, device) in list(symbols):
            for owner, name in sorted(device.powered):
                if owner != gate or (part, gate, name) in self.joined:
                    continue
                base, reference = name.split("@")[0], scope.reference(part)
                pads = device.pads.get((gate, name), ())
                if source.signals is not None:
                    found = {source.signals.get((reference, pad)) for pad in pads} & {barred(scope.net(name)), barred(scope.net(base))}
                    if not found:
                        continue
                    net = name if barred(scope.net(name)) in found else base
                elif scope.pieces[base]:
                    net = base
                else:
                    continue
                pin = device.pins[gate, name]
                spot = place.apply(place.symbol_matrix(placed), pin.x, pin.y)
                self._label(barred(net), spot, None, "local" if scope.mark else "global")
                source.shown["implied"] += 1
                for pad in pads:
                    source.expected[reference, pad] = scope.net(net)

    def missing_gates(self):
        """The supply gates that EAGLE has on no sheet (it fetches them only when asked): with us every pin is drawn."""
        at, bottom = 0, max([y for wire in self.sheet.wires for _x, y in wire.points] + [one.y for one in self.sheet.symbols] + [0])
        added = {}
        for name in sorted(self.scope.placed):
            device = self._device(self.scope.parts[name])
            if not device.package:
                continue
            for gate in device.gates:
                if (name, gate) in self.scope.gates or not any(owner == gate for owner, _pin in device.powered):
                    continue
                x, y = (EDGE + (at % 8 + 1) * 10 * GRID) // GRID * GRID, bottom // GRID * GRID + (at // 8 + 1) * 10 * GRID
                corner = {"x": "%.6f" % ((x - self.frame.dx) / MM), "y": "%.6f" % ((self.frame.dy - y) / MM)}
                self._instance(Node("instance", dict(corner, part=name, gate=gate)))
                added[name, gate] = self.symbols[name, gate]
                self.source.gates.append("%s %s" % (self.scope.reference(name), gate))
                at += 1
        self._implied(added.items())
        if at:
            high = bottom + (at // 8 + 2) * 10 * GRID
            wide = max(self.wide, 100 * GRID)
            self.sheet.paper = "User %d %d" % (-(-wide // MM), -(-high // MM))  # no-tr

    def _supply(self, piece, placed, device):
        """A supply symbol names its net; with us the name is its value."""
        value = model.find_field(placed, "Value")
        wrote = value.value or barred(device.supply)
        if wrote != piece.name:
            if value.hidden or barred(device.supply) == piece.name:
                pass
            else:
                source = self.source
                source.shown["renamed supplies"] += 1
                said = tr("{written} is {net}", written=wrote, net=piece.name)
                source.renamed = list(source.renamed) + [said] * (said not in source.renamed)
        value.value = piece.name

    def _bus(self, node, segment):
        name = node.get("name")
        shown = bus_name(name)
        made = []
        for one in segment.all("wire"):
            a, b = (self.frame(p) for p in one.ends())
            if a != b:
                made.append(model.Wire([a, b], bus=True))
        self.sheet.wires += made
        if not shown:
            self.source.shown["bus"] += 1
            for one in segment.all("label"):
                text = draw.sheet_text(one, self.frame, words=barred(name))
                self.sheet.graphics.append(text)
            return
        labels = segment.all("label")
        for one in labels:
            self._label(shown, self._on(made, self.frame(one.point())), one, "global")
        if not labels and made:
            self._label(shown, made[0].points[0], None, "global")

    @staticmethod
    def _on(wires, spot):
        """The place on the wires that is nearest to `spot`."""
        best, found = None, spot
        for wire in wires:
            (x1, y1), (x2, y2) = wire.points
            dx, dy = x2 - x1, y2 - y1
            share = max(0.0, min(1.0, ((spot[0] - x1) * dx + (spot[1] - y1) * dy) / (dx * dx + dy * dy)))
            at = round(x1 + share * dx), round(y1 + share * dy)
            far = math.dist(at, spot)
            if best is None or far < best:
                best, found = far, at
        return found

    def _joints(self, piece):
        """A junction where a line's end or a pin lies on the middle of another line of the same piece."""
        spots = {p for wire in piece.wires for p in wire.points} | set(piece.pins)
        mine = {id(wire) for wire in piece.wires}
        for x, y in spots:
            if (x, y) in piece.spots:
                continue
            under = [self.sheet.wires[n] for n in self.touching.at(x, y)]
            inner = [wire for wire in under if (x, y) not in (tuple(wire.points[0]), tuple(wire.points[-1]))]
            if any(id(wire) in mine for wire in inner) and all(id(wire) in mine or wire.bus for wire in under):
                self.sheet.junctions.append(model.Junction(x, y))
                piece.spots.append((x, y))

    def _off_buses(self):
        """A junction on a net's line and a bus joins the two here and in KiCad, in EAGLE it never does: the lines are cut at
        such a place instead, so that their ends meet there without a junction. And KiCad joins a pin to the end of a bus
        (not to its middle): a bus that ends on a pin goes on a little."""
        sheet, kept, cuts = self.sheet, [], defaultdict(set)
        for junction in sheet.junctions:
            spot = (junction.x, junction.y)
            under = {n: sheet.wires[n] for n in self.touching.at(*spot)}
            if not any(wire.bus for wire in under.values()) or (all(wire.bus for wire in under.values()) and spot not in self.pin_spots):
                kept.append(junction)
                continue
            for n, wire in under.items():
                if not wire.bus and spot not in (tuple(wire.points[0]), tuple(wire.points[-1])):
                    cuts[n].add(spot)
        for n, spots in cuts.items():
            wire = sheet.wires[n]
            a, b = tuple(wire.points[0]), tuple(wire.points[-1])
            row = [a] + sorted(spots, key=lambda spot: abs(spot[0] - a[0]) + abs(spot[1] - a[1])) + [b]
            wire.points = row[:2]
            for piece in zip(row[1:], row[2:]):
                other = wire.copy(fresh=True)
                other.points = list(piece)
                self.cut.append(other)
        ends = Counter(tuple(spot) for wire in sheet.wires if wire.bus for spot in (wire.points[0], wire.points[-1]))
        for wire in sheet.wires:
            for end, far in ((0, -1), (-1, 0)) if wire.bus else ():
                (x, y), (fx, fy) = wire.points[end], wire.points[far]
                long = math.hypot(x - fx, y - fy)
                if (x, y) in self.pin_spots and ends[x, y] == 1 and long:
                    wire.points[end] = (round(x + (x - fx) / long * 635_000), round(y + (y - fy) / long * 635_000))
        sheet.junctions = kept
        sheet.wires += self.cut

    def _free(self, piece, wanted):
        """The place on the piece nearest to `wanted` where nothing of another net lies."""
        mine = {id(wire) for wire in piece.wires}
        spots = [self._on(piece.wires, wanted)] if piece.wires else []
        ends = [p for wire in piece.wires for p in wire.points] + piece.pins
        middles = [((a[0] + b[0]) // 2, (a[1] + b[1]) // 2) for a, b in (wire.points for wire in piece.wires) if a[0] == b[0] or a[1] == b[1]]
        spots += sorted(set(ends), key=lambda p: (math.dist(p, wanted), p)) + sorted(set(middles), key=lambda p: (math.dist(p, wanted), p))
        for x, y in spots:
            if all(id(self.sheet.wires[n]) in mine for n in self.touching.at(x, y)) and all(one is piece for one in self.pin_spots.get((x, y), ())):
                return x, y
        return spots[0] if spots else wanted

    def _labels(self, piece):
        """The names of a piece of a net (see the module's text)."""
        scope, source = self.scope, self.source
        kind = "local" if scope.mark else "global"
        port = scope.ports.get(piece.net) if scope.mark else None
        shown = False
        for one in piece.labels:
            self._label(piece.name, self._free(piece, self.frame(one.point())), one, kind)
            shown = True
        if port is not None:
            self._label(piece.name, self._best(piece), None, "sheet")
        if shown or piece.supplied or not (piece.wires or piece.pins):
            return
        alone = scope.pieces[piece.net] == 1
        if alone and (_AUTO.match(piece.net) or port is not None or not piece.pins):
            return
        self._label(piece.name, self._best(piece), None, kind)
        source.shown["labels"] += 1

    def _best(self, piece):
        """Where a label that EAGLE did not draw is least in the way: on a loose end, else on the longest line."""
        ends = Counter(tuple(p) for wire in piece.wires for p in wire.points)
        loose = [p for p, count in ends.items() if count == 1 and p not in piece.pins]
        if loose:
            return self._free(piece, min(loose))
        if piece.wires:
            long = max(piece.wires, key=lambda wire: math.dist(*wire.points))
            return self._free(piece, min(long.points))
        return self._free(piece, piece.pins[0])

    def _label(self, text, spot, node, kind):
        angle, size = 0, 1_270_000
        if node is not None:
            turn = turn_of(node)
            angle = tidy(180 - turn.angle if turn.mirror else turn.angle)
            angle = int(round(angle / 90.0)) % 4 * 90
            size = max(1, node.nm("size", size))
        made = model.Label(kind, text, spot[0], spot[1], angle)
        made.style = model.TextStyle(height=size, justify="right" if angle in (180, 270) else "left")
        if kind == "local":
            made.style.vertical = "bottom"
        if not any((one.kind, one.text, one.x, one.y) == (kind, text, *spot) for one in self.sheet.labels[-20:]):
            self.sheet.labels.append(made)

    # --------------------------------------------------------------------------------------- free drawings
    def _plain(self, node):
        sheet = self.sheet
        if node.tag == "text":
            words, _variable = self.source.shelf.words(node.text)
            if words.strip():
                sheet.graphics.append(draw.sheet_text(node, self.frame, words=words))
        elif node.tag == "dimension":
            sheet.graphics += draw.dimension(node, self.frame)
        else:
            made = draw.drawn(node, self.frame)
            sheet.graphics += made
            if not made and node.tag not in ("circle", "polygon"):
                self.source.shelf.counts[tr("<{element}> on a sheet", element=node.tag)] += 1


def rename_classes(source):
    """{our net name: name of its net class} where that is not the default one."""
    out = {}
    for name, number in source.net_classes.items():
        if number != "0" and name in source.names and source.classes.get(number):
            out[source.names[name]] = source.classes[number]
    return out
