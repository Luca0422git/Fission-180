# SPDX-License-Identifier: LGPL-2.1-or-later
"""A schematic from a list of operations with names: parts "R1", pins "R1.1" or "U1.VCC", nets "GND", millimetres.

    done = run(design, [{"do": "place", "part": "Resistor 0805", "ref": "R1", "nets": {"1": "+5V", "2": "LED_A"}}, ...])
    done.report()                   what changed, as a dict for an answer

The catalogue (ai/catalog/electronics_tools.py) says what each takes. Parts without a place are laid out, connections are
drawn by auto_draw.py; what is on the same net afterwards is compared with what was asked for, and a drawing that
joins anything else is refused. The board follows (sync.py). Places: x to the right, y up from the sheet's lower left corner."""

from . import annotate, netlist, parts, sch_ops, script, sync, units
from . import auto_draw, auto_layout
from . import model as m
from . import shelf as lending
from .script import Refused, mm, near, nm
from ..i18n import tr, trn

G = sch_ops.GRID
PARK = 3_000_000_000  # where new symbols wait for their places
MADE_UP = ("Net-(", "unconnected-(")
PAPERS = {name: (wide * units.MM, high * units.MM) for name, wide, high in auto_layout.PAPERS}


def made_up(net):
    return net.rsplit("/", 1)[-1].startswith(MADE_UP) or net.startswith(MADE_UP)


def shown(net):
    """A net's name for people: without the / of the first sheet."""
    return net[1:] if net.startswith("/") and net.count("/") == 1 else net


def paper_size(sheet):
    """(wide, high) of a sheet in nm."""
    words = sheet.paper.split()
    if words and words[0] == "User" and len(words) >= 3:
        wide, high = nm(words[1]), nm(words[2])
    else:
        wide, high = PAPERS.get(words[0] if words else "A4", {"A5": (210 * units.MM, 148 * units.MM)}.get(words[0] if words else "", PAPERS["A4"]))
    return (high, wide) if words[-1:] == ["portrait"] else (wide, high)


def find_net(nets, name):
    """The full name of a net a person calls `name`, or None. Refused where several sheets have one of that name."""
    if name in nets.nets:
        return name
    if "/" + name in nets.nets:
        return "/" + name
    found = [one for one in nets.nets if one.rsplit("/", 1)[-1] == name or one.lower() == name.lower()]
    if len(found) > 1:
        raise Refused(tr("there are several nets called {name}: {names}", name=name, names=", ".join(found)))
    return found[0] if found else None


def need_net(nets, name):
    found = find_net(nets, name)
    if found is None:
        raise Refused(tr("there is no net {name}{known}", name=name, known=near(name, [shown(n) for n in nets.nets if not made_up(n)])))
    return found


class _Circuit:
    """Which pins belong together, as asked for: {pin: number of its set}. A pin is (symbol uid, pin number)."""

    def __init__(self, design):
        self.nets = nets = netlist.build(design.schematic)
        self.of, self.name = {}, {}
        seen, ids = set(), {}
        for use in nets.uses:
            if use.file in seen:
                continue
            seen.add(use.file)
            for group in nets.groups:
                if group.use.path != use.path or group.bus:
                    continue
                pins = [p for p in group.pins if not auto_draw.names_nets(p.drawn)]
                if not pins and made_up(group.net):
                    continue
                number = ids.setdefault(group.net, len(ids))
                self.name[number] = "" if made_up(group.net) else group.net
                for pin in pins:
                    for each in netlist.pin_numbers(pin.pin.number):
                        self.of[(pin.symbol.uid, each)] = number

    def pins(self, number):
        return [pin for pin, n in self.of.items() if n == number]

    def called(self, full):
        return next((n for n, name in self.name.items() if name == full), None)

    def add(self, pin):
        if pin not in self.of:
            self.of[pin] = max(self.name, default=-1) + 1
            self.name[self.of[pin]] = ""

    def join(self, one, two):
        if one != two:
            self.name[one] = self.name[one] or self.name[two]
            for pin in self.pins(two):
                self.of[pin] = one
            del self.name[two]

    def sets(self):
        out = {}
        for pin, number in self.of.items():
            out.setdefault(number, set()).add(pin)
        return {frozenset(one) for one in out.values()}


class Script:
    def __init__(self, design, libraries=None):
        self.design, self.libraries = design, libraries
        self.notes, self.placed, self.moved_names, self.touched = [], [], {}, set()
        self.before = netlist.build(design.schematic)
        self.circuit = _Circuit(design)
        self.parked = {}  # {file: [uids]}
        self.joins = {}  # {file: [(pins, name, how, kind)]}
        self.open = []  # pins that get the cross
        self.board = None
        self.steps = {name: getattr(self, "do_" + name) for name in (
            "place", "connect", "disconnect", "no_connect", "wire", "label", "name_net", "move", "set", "delete", "sheet", "arrange",
            "number", "text", "swap", "replace", "bus", "breakout", "draw", "miter", "split", "optimize")}

    # -- names
    def file_of(self, name):
        """The sheet's file for the name on its box, None and "/" for the first."""
        schematic = self.design.schematic
        if name in (None, "", "/", schematic.root):
            return schematic.root
        if name in schematic.sheets:
            return name
        uses = netlist.uses(schematic)
        found = {use.file for use in uses if use.box is not None and name.lower() in (use.box.name.lower(), use.name.strip("/").lower())}
        if len(found) == 1:
            return found.pop()
        names = [use.box.name for use in uses if use.box is not None]
        raise Refused(tr("there is no sheet {name}{known}; do: sheet makes one", name=name, known=near(name, names)))

    def symbols(self, reference):
        """[(file, SheetSymbol)] of a part, one for each unit that stands."""
        out, seen = [], set()
        for file, _path, symbol in sch_ops.symbol_called(self.design, reference):
            if symbol.uid not in seen:
                seen.add(symbol.uid)
                out.append((file, symbol))
        if not out:
            raise Refused(tr("there is no part {name}{known}", name=reference, known=near(reference, self.references())))
        return out

    def references(self):
        found = {netlist.reference_of(s, use.path) for use in netlist.uses(self.design.schematic) for s in use.sheet.symbols}
        return sorted((one for one in found if not one.startswith("#PWR")), key=netlist.natural)

    def pin(self, text, symbols=None, many=True):
        """[(file, (uid, number))] of "R1.1" or "U1.VCC" (a supply's name can be on several pins: all of them)."""
        reference, _dot, wanted = text.partition(".")
        symbols = symbols or self.symbols(reference)
        by_number, by_name, every, elsewhere = [], [], [], False
        for file, symbol in symbols:
            drawn = netlist.drawing(self.design.schematic, symbol)
            for pin in drawn.pins if drawn else ():
                here = pin.unit in (0, symbol.unit) and pin.body in (0, symbol.body)
                numbers = netlist.pin_numbers(pin.number)
                hit = wanted in numbers or pin.name.lower().replace("~", "") == wanted.lower() and wanted
                if hit and not here:
                    elsewhere = pin.unit
                if not here:
                    continue
                every.append(numbers[0] if pin.name in ("", "~", numbers[0]) else "%s %s" % (numbers[0], pin.name))
                if wanted in numbers:
                    by_number.append((file, (symbol.uid, wanted)))
                elif hit:
                    by_name.append((file, (symbol.uid, numbers[0]), pin.kind))
        if by_number:
            return by_number[:1]
        if len(by_name) > 1:
            supply = all(kind.startswith("power") for _f, _p, kind in by_name) or auto_draw.looks_power(wanted)
            if not (many and supply):
                raise Refused(trn("{reference} has {n} pin called {wanted}: give the pin's number ({numbers})", "{reference} has {n} pins called {wanted}: give the pin's number ({numbers})", len(by_name),
                    reference=reference, wanted=wanted, numbers=", ".join(p[1] for _f, p, _k in by_name)))
        if by_name:
            return [(file, pin) for file, pin, _kind in by_name]
        if elsewhere:
            raise Refused(tr("{reference}'s pin {wanted} is on its unit {unit}, which is not on the sheet: place it first (ref {reference}, unit {unit})",
                reference=reference, wanted=wanted, unit="%d" % (elsewhere,)))
        raise Refused(tr("{reference} has no pin {wanted}: its pins are {pins}", reference=reference, wanted=wanted, pins=", ".join(every[:40])))

    def pins(self, texts):
        out = []
        for text in texts:
            out += [one for one in self.pin(text) if one not in out]
        return out

    def spot(self, at, file):
        """A place given in mm, on the grid of the pins."""
        high = paper_size(self.design.schematic.sheets[file])[1]
        x, y = nm(at[0]), high - nm(at[1])
        return int(round(x / G)) * G, int(round(y / G)) * G

    def text_of(self, pin):
        """"R1.2" of a pin."""
        _file, symbol, _many = sch_ops.find(self.design, pin[0])
        path = sch_ops.paths_of(self.design, _file)[0]
        return "%s.%s" % (netlist.reference_of(symbol, path), pin[1])

    # -- parts
    def do_place(self, op):
        file = self.file_of(op.get("sheet"))
        what = self._part(op["part"])
        at = op.get("at")
        n = sum(len(many) for many in self.parked.values())
        x, y = self.spot(at, file) if at else (PARK + n * 400 * units.MM // G * G, 0)
        reference = op.get("ref")
        if reference:
            reference = str(reference).strip()
            if not annotate.is_numbered(reference):
                raise Refused(tr("a part's name is letters and a number, like R1, not {reference}", reference=reference))
        if op.get("footprint"):
            self._footprint(op["footprint"])
        did = sch_ops.place_part(
            self.design, what, x, y, file, op.get("angle", 0), op.get("mirror", ""), op.get("unit", 1), reference,
            op.get("value"), op.get("fields"), op.get("footprint"), self.libraries)
        symbol = did.thing
        drawn = netlist.drawing(self.design.schematic, symbol)
        for pin in drawn.pins:
            if pin.unit in (0, symbol.unit) and pin.body in (0, symbol.body):
                for each in netlist.pin_numbers(pin.number):
                    self.circuit.add((symbol.uid, each))
        if auto_draw.names_nets(drawn):
            if not at:
                raise Refused(tr("{name} is a net's name, no part: put it on pins with connect, net {name}", name=op["part"]))
            self.circuit = _Circuit(self.design)
        path = sch_ops.paths_of(self.design, file)[0]
        name = netlist.reference_of(symbol, path)
        self.placed.append(symbol.uid)
        self.touched.add(symbol.uid)
        if not at:
            self.parked.setdefault(file, []).append(symbol.uid)
        for wanted, net in (op.get("nets") or {}).items():
            found = self.pin("%s.%s" % (name, wanted), [(file, symbol)])
            self._join(found, str(net).strip(), "auto", None)

    def _part(self, name):
        """A part of the design's own library or of the program's, by its name, whatever its capitals."""
        shelves = sch_ops._shelves(self.design, self.libraries)
        for same in (lambda a: a == name, lambda a: a.lower() == name.lower()):
            for shelf in shelves:
                for part in shelf.parts:
                    if same(part.name):
                        return part
        symbol, _library = sch_ops.find_symbol(shelves, name)
        if symbol is not None:
            return symbol
        if name in self.design.schematic.symbols:
            return self.design.schematic.symbols[name]
        lent = lending.lend(name)
        if lent is not None:
            return lent
        found = [part.name for part in parts.find(name)][:6]
        if len(found) == 1:
            return self._part(found[0])
        if found:
            raise Refused(tr("there is no part {name}: did you mean {names}?", name=name, names=", ".join(found)))
        raise Refused(tr("there is no part {name}; electronics_library finds or makes one", name=name))

    def _footprint(self, name):
        shelves = sch_ops._shelves(self.design, self.libraries)
        found = sch_ops.find_footprint(shelves, name) or lending.lend_footprint(name)
        if found is None:
            names = [one.name for shelf in shelves for one in shelf.footprints]
            raise Refused(tr("there is no footprint {name}{known}", name=name, known=near(name, names)))
        return found

    # -- nets
    def _join(self, pins, name, how, kind):
        """Notes that these pins [(file, (uid, number))] are one net from now on; drawn by flush()."""
        circuit = self.circuit
        numbers = list(dict.fromkeys(circuit.of[pin] for _file, pin in pins))
        names = {n: circuit.name[n] for n in numbers if circuit.name[n]}
        target = None
        if name:
            files = {file for file, _pin in pins}
            full = self._full(name, files)
            target = circuit.called(full) if full else None
            wrong = [n for n in names if n != target]
        else:
            wrong = list(names)[1:]
        if wrong:
            pin = next(p for _f, p in pins if circuit.of[p] == wrong[0])
            other = shown(circuit.name[target]) if target is not None else name or shown(names[next(iter(names))])
            raise Refused(tr("{pin} is on the net {net} already, and this would join it with {other}: disconnect the pin first, or give the net "
                          "another name with name_net", pin=self.text_of(pin), net=shown(circuit.name[wrong[0]]), other=other))
        if target is None and name:
            target = numbers[0]
            circuit.name[target] = name
        target = numbers[0] if target is None else target
        for number in numbers:
            circuit.join(target, number)
        self._draw_later(pins, shown(circuit.name[target]) or None, how, kind)

    def _draw_later(self, pins, name, how, kind):
        files = list(dict.fromkeys(file for file, _pin in pins))
        if name and "/" in name:
            name = name.rsplit("/", 1)[-1]
        if len(files) > 1 and not name:
            name = "N_" + self.text_of(pins[0][1]).replace(".", "_")
            self.circuit.name[self.circuit.of[pins[0][1]]] = name
        for file in files:
            mine = [pin for f, pin in pins if f == file]
            self.joins.setdefault(file, []).append((mine, name, how, kind or ("global" if len(files) > 1 else None)))

    def _full(self, name, files):
        """The full name of the net called `name` for pins on `files`: that of the same sheet first."""
        known = [n for n in self.circuit.name.values() if n]
        if name in known:
            return name
        for use in self.circuit.nets.uses:
            if use.file in files and use.prefix + name in known:
                return use.prefix + name
        found = [n for n in known if n.rsplit("/", 1)[-1] == name]
        if len(found) > 1:
            raise Refused(tr("several sheets have a net {name} of their own: give this one another name, or join them with label, kind global", name=name))
        return found[0] if found else None

    def do_connect(self, op):
        self._join(self.pins(op["pins"]), op.get("net"), op.get("how", "auto"), None)

    def do_no_connect(self, op):
        spots = self.pins(op["pins"]) if "pins" in op else []
        if "refs" in op:  # (every pin of these parts that is on no net)
            wanted = {symbol.uid for one in op["refs"] for _file, symbol in self.symbols(one)}
            for number, name in self.circuit.name.items():
                pins = self.circuit.pins(number)
                if len(pins) == 1 and not name and pins[0][0] in wanted and pins[0] not in self.open:
                    spots.append((None, pins[0]))
        for _file, pin in spots:
            if len(self.circuit.pins(self.circuit.of[pin])) > 1 or self.circuit.name[self.circuit.of[pin]]:
                raise Refused(tr("{pin} is connected: disconnect it first, or leave the cross away", pin=self.text_of(pin)))
            self.open.append(pin)

    # -- drawing what was asked for
    def flush(self):
        """Lays out what waits and draws what was joined; then the circuit must be the one asked for."""
        if not self.parked and not self.joins and not self.open:
            return
        for file in list(dict.fromkeys(list(self.parked) + list(self.joins))):
            self._draw(file, self.parked.get(file, []), self.joins.get(file, []))
        for uid, number in self.open:
            file, symbol, _many = sch_ops.find(self.design, uid)
            x, y = self._pin_at(symbol, number)
            if not any((one.x, one.y) == (x, y) for one in self.design.schematic.sheets[file].no_connects):
                sch_ops.no_connect(self.design, x, y, file)
        self.parked, self.joins, self.open = {}, {}, []
        self._same(tr("Drawing this", about="begins the sentence: ... would join R1.1 with R2.1"))

    def _pin_at(self, symbol, number):
        for pin, x, y in sch_ops.pin_places(self.design, symbol):
            if number in netlist.pin_numbers(pin.number):
                return x, y
        raise Refused(tr("the pin {number} is not there", number=number))

    def _draw(self, file, parked, joins):
        sheet = self.design.schematic.sheets[file]
        pen = auto_draw.Pen(self.design, file)
        fresh = len(parked) == sum(1 for one in sheet.symbols if not auto_draw.names_nets(pen.drawn[one.uid]))
        if parked:
            here, nets, labels = {one.uid for one in sheet.symbols}, {}, []
            how_of = {self.circuit.of[pins[0]]: how for pins, _name, how, _kind in joins}
            for number, name in self.circuit.name.items():
                pins = [pin for pin in self.circuit.pins(number) if pin[0] in here]
                if len(pins) > 1 or (pins and name):
                    key = shown(name).rsplit("/", 1)[-1] or "net %d" % number  # no-tr: a key
                    while key in nets:
                        key += " "
                    nets[key] = pins
                    if how_of.get(number) == "label" or (len(pins) > auto_draw.MANY and not auto_draw.looks_power(name)):
                        labels.append(key)
            pen.lay_out(parked, nets, labels)
        self._widen(names={name for _pins, name, _how, _kind in joins if name}, file=file)
        merged = {}
        for pins, name, how, kind in joins:  # (all pins of one net in one go: the shortest wires)
            number = self.circuit.of[pins[0]]
            old = merged.setdefault(number, [[], None, how, kind])
            old[0] += pins
            old[1] = shown(self.circuit.name[number]).rsplit("/", 1)[-1] or name or old[1]
            old[2] = how if old[2] == "auto" else old[2]
            old[3] = old[3] or kind or ("global" if self._elsewhere(old[1], file) else None)
        here = {one.uid for one in sheet.symbols}
        order = sorted(merged, key=lambda n: (not auto_draw.looks_power(merged[n][1]), len(merged[n][0])))
        for number in order:
            pins, name, how, kind = merged[number]
            if not auto_draw.looks_power(name) and how != "power":  # (with those that hang on it already)
                pins = pins + [p for p in self.circuit.pins(number) if p[0] in here and p not in pins]
            pen.join(pins, name, how, kind)
        self.notes += pen.notes
        if parked and fresh:
            self._paper(file)

    def _elsewhere(self, name, file):
        """Whether the net's name stands on another sheet too."""
        if not name:
            return False
        for other, sheet in self.design.schematic.sheets.items():
            if other != file and any(one.kind in ("local", "global") and one.text == name for one in sheet.labels):
                return True
        return False

    def _widen(self, names, file):
        """A name that is on another sheet as a local one becomes a global one: the same net on both."""
        for other, sheet in self.design.schematic.sheets.items():
            for one in sheet.labels:
                if other != file and one.kind == "local" and one.text in names:
                    one.kind, one.style.vertical = "global", ""
                    number = next((n for n, full in self.circuit.name.items() if full.rsplit("/", 1)[-1] == one.text), None)
                    if number is not None:
                        self.circuit.name[number] = one.text

    def _paper(self, file):
        """A sheet that was empty gets the paper that holds it all."""
        sheet = self.design.schematic.sheets[file]
        boxes = list(sch_ops.bounds(self.design, file).values())
        if not boxes:
            return
        x1, y1 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x2, y2 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        name = auto_layout.paper_for(x2 - x1, y2 - y1)[0]
        if PAPERS[name][0] > paper_size(sheet)[0]:
            sheet.paper = name
            self.notes.append("The sheet is %s now." % name)  # no-tr (the notes are for report(), for the AI)
        wide, high = paper_size(sheet)
        step = 2 * G
        dx = int(round((wide - x1 - x2) / 2 / step)) * step
        dy = int(round(((high - y1 - y2) / 2 - 5 * G) / step)) * step
        if dx or dy:
            sch_ops.move(self.design, [one.uid for one in sch_ops.everything(self.design, file)], dx, dy, file, drag=False)

    def _same(self, what):
        """The drawing joins what was asked for and nothing else."""
        wanted, now = self.circuit, _Circuit(self.design)
        self.circuit = now
        if wanted.sets() == now.sets():
            for number, name in wanted.name.items():
                pins = wanted.pins(number)
                called = shown(now.name[now.of[pins[0]]]) if name and pins else ""
                if name and pins and shown(name).rsplit("/", 1)[-1] != called.rsplit("/", 1)[-1]:
                    if not called:
                        raise Refused(tr("{what} would call the net {name} nothing", what=what, name=shown(name)))
                    raise Refused(tr("{what} would call the net {name} {other}", what=what, name=shown(name), other=called))
            return
        for mine in now.sets() - wanted.sets():
            one = next(iter(mine))
            asked = set(wanted.pins(wanted.of[one])) if one in wanted.of else {one}
            extra = mine - asked
            if extra:
                raise Refused(tr("{what} would join {one} with {extra}, which are different nets: something lies on something there. Give other places, "
                              "or leave at away", what=what, one=self.text_of(one), extra=self.text_of(next(iter(extra)))))
        for asked in wanted.sets() - now.sets():
            pins = sorted(self.text_of(pin) for pin in asked)
            raise Refused(tr("{what} would part the net of {pins}", what=what, pins=", ".join(pins[:8])))

    # -- taking away
    def _unhang(self, pins):
        """The pins lose their wires; what else was on their nets stays joined."""
        self.flush()
        circuit = self.circuit
        rest = {}
        for _file, pin in pins:
            number = circuit.of[pin]
            rest.setdefault(number, [p for p in circuit.pins(number) if p not in [q for _f, q in pins]])
        for file, pin in pins:
            self._unhang_one(file, pin)
        now = _Circuit(self.design)
        for number, others in rest.items():
            name = circuit.name[number]
            together = len({now.of[p] for p in others}) <= 1 and (not others or not name or now.name[now.of[others[0]]] == name)
            alone = all(now.of[p] not in {now.of[q] for q in others} for _f, p in pins if circuit.of[p] == number)
            if together and alone:
                continue
            files = {p: sch_ops.find(self.design, p[0])[0] for p in others}
            self._strip(name or circuit.nets.pads.get(self._pad(pins[0][1]), ""), [p for _f, p in pins if circuit.of[p] == number] + others)
            if len(others) > 1 or (others and name):
                self.circuit = _Circuit(self.design)
                self._join([(files[p], p) for p in others], shown(name) if name else None, "auto", None)
                self.flush()
            now = _Circuit(self.design)
        self.circuit = now

    def _pad(self, pin):
        return tuple(self.text_of(pin).split(".", 1))

    def _unhang_one(self, file, pin):
        """Takes away the wire from a pin up to the next thing that hangs on it."""
        _file, symbol, _many = sch_ops.find(self.design, pin[0])
        spot = self._pin_at(symbol, pin[1])
        gone, came = [], None
        there = sch_ops.attached(self.design, file)
        first = True
        while True:
            things = [(k, one) for k, one in there.get(spot, ()) if one is not came and k != "junction"]
            own = [one for k, one in things if k == "pin" and one[0].uid == pin[0]] if first else []
            power = [one[0].uid for k, one in things if k == "pin" and auto_draw.names_nets(self._drawn(one[0]))]
            others = [one for k, one in things if k in ("pin", "sheet_pin") and one not in own and not (k == "pin" and one[0].uid in power)]
            wires = [one for k, one in things if k == "wire"]
            names = [one.uid for k, one in things if k in ("label", "no_connect")]
            if others and first:
                raise Refused(tr("{pin} stands right on another pin: move one of the two parts", pin=self.text_of(pin)))
            if len(wires) > 1 or others:
                break
            gone += power + names
            if not wires:
                break
            came = wires[0]
            gone.append(came.uid)
            spot = tuple(came.points[1]) if tuple(came.points[0]) == spot else tuple(came.points[0])
            first = False
        if gone:
            sch_ops.delete(self.design, gone, file, board=False)

    def _drawn(self, symbol):
        return netlist.drawing(self.design.schematic, symbol)

    def _strip(self, full, pins=(), only=None):
        """Takes away everything that draws a net: wires, dots, labels, power symbols, on every sheet."""
        nets = netlist.build(self.design.schematic)
        gone, wanted = {}, set(pins)
        for group in nets.groups:
            if group.bus or (only and group.use.file != only):
                continue
            mine = any((p.symbol.uid, each) in wanted for p in group.pins for each in netlist.pin_numbers(p.pin.number))
            if not mine and not (full and group.net == full):
                continue
            uids = [one.uid for one in group.wires + group.junctions]
            uids += [one.uid for one in group.labels if one.kind != "class"]
            uids += [p.symbol.uid for p in group.pins if auto_draw.names_nets(p.drawn)]
            gone.setdefault(group.use.file, set()).update(uids)
        for file, uids in gone.items():
            if uids:
                sch_ops.delete(self.design, uids, file, board=False)

    def do_disconnect(self, op):
        self.flush()
        if "net" in op:
            self._strip(need_net(self.circuit.nets, op["net"]))
            self.circuit = _Circuit(self.design)
        if "pins" in op:
            self._unhang(self.pins(op["pins"]))

    def do_delete(self, op):
        self.flush()
        if "net" in op:
            self.do_disconnect({"net": op["net"]})
        for reference in op.get("refs", ()):
            many = self.symbols(reference)
            pins = [(file, pin) for file, symbol in many for pin in self.circuit.of if pin[0] == symbol.uid]
            self._unhang([(f, p) for f, p in pins if self._hangs(f, p)])
            for file, symbol in many:
                sch_ops.delete(self.design, [symbol.uid], file, board=False)
            self.circuit = _Circuit(self.design)
        if "at" in op:
            file = self.file_of(op.get("sheet"))
            found = [one for one in self._things_at(op["at"], file) if not isinstance(one, m.SheetSymbol)]
            if not found:
                raise Refused(tr("there is no wire, name, line or text at {x}, {y} (parts are deleted by refs)", x=op["at"][0], y=op["at"][1]))
            sch_ops.delete(self.design, [found[0].uid], file, board=False)
            self.circuit = _Circuit(self.design)
        elif "sheet" in op:
            file, box = self._box(op["sheet"])
            sch_ops.delete(self.design, [box.uid], file, board=False)
            self.circuit = _Circuit(self.design)

    def _box(self, name):
        """(file, SheetBox) of a sheet's box on the sheet above."""
        file = self.file_of(name)
        for above, sheet in self.design.schematic.sheets.items():
            for box in sheet.sheets:
                if box.file == file:
                    return above, box
        raise Refused(tr("the first sheet has no box: it stays"))

    def _things_at(self, at, file, kinds=None):
        high = paper_size(self.design.schematic.sheets[file])[1]
        return sch_ops.pick(self.design, nm(at[0]), high - nm(at[1]), file, kinds=kinds)

    def _wire_at(self, at, file, bus=None):
        wires = [one for one in self._things_at(at, file, ("Wire",)) if bus is None or one.bus == bus]
        if not wires:
            raise Refused(tr("there is no bus at {x}, {y}", x=at[0], y=at[1]) if bus else tr("there is no wire at {x}, {y}", x=at[0], y=at[1]))
        return wires[0]

    def _hangs(self, file, pin):
        symbol = sch_ops.find(self.design, pin[0])[1]
        there = sch_ops.attached(self.design, file).get(self._pin_at(symbol, pin[1]), ())
        return len(there) > 1

    # -- lines and names by place
    def do_wire(self, op):
        self.flush()
        file = self.file_of(op.get("sheet"))
        sch_ops.wire(self.design, [self.spot(p, file) for p in op["points"]], file)
        self.circuit = _Circuit(self.design)

    def do_label(self, op):
        self.flush()
        kind = op.get("kind", "local")
        name = op["net"].strip()
        if "pins" in op:
            found = self.pins(op["pins"])
            self._join(found, name, "label", kind)
            self.flush()
            files = {file for file, _pin in found}
        else:
            file = self.file_of(op.get("sheet"))
            x, y = self.spot(op["at"], file)
            if (x, y) not in sch_ops.attached(self.design, file) and not self._on_wire(file, x, y):
                raise Refused(tr("there is no wire and no pin at {x}, {y}: a name there would name nothing", x=op["at"][0], y=op["at"][1]))
            sch_ops.label(self.design, name, x, y, file, kind)
            files = {file}
        if kind == "sheet":
            for file in files:
                boxes = [box for sheet in self.design.schematic.sheets.values() for box in sheet.sheets if box.file == file]
                if not boxes:
                    raise Refused(tr("kind sheet joins a sheet with the one above: there is none above this sheet"))
                for box in boxes:
                    if not any(pin.text == name for pin in box.pins):
                        sch_ops.add_sheet_pin(self.design, box.uid, name)
        self.circuit = _Circuit(self.design)

    def _on_wire(self, file, x, y):
        return any(netlist.on_line(x, y, *w.points[0], *w.points[-1]) for w in self.design.schematic.sheets[file].wires)

    def do_name_net(self, op):
        self.flush()
        nets = self.circuit.nets
        full, name = need_net(nets, op["net"]), op["name"].strip()
        if find_net(nets, name) not in (None, full):
            raise Refused(tr("there is a net {name} already: connect a pin of one with a pin of the other to join them", name=name))
        for group in [g for g in nets.groups if g.net == full and not g.bus]:
            for pin in group.pins:
                if auto_draw.names_nets(pin.drawn):
                    file, x, y = group.use.file, pin.symbol.x, pin.symbol.y
                    sch_ops.delete(self.design, [pin.symbol.uid], file, board=False)
                    sch_ops.power(self.design, name, x, y, file, libraries=self.libraries)
            for label in group.labels:
                if label.kind != "class":
                    label.text = name
            for _box, pin in group.sheet_pins:
                pin.text = name
        now = _Circuit(self.design)
        number = self.circuit.called(full)
        pins = self.circuit.pins(number) if number is not None else []
        if not pins:  # (its name was made up from its pins)
            pads = nets.nets[full]
            pins = [self.pin("%s.%s" % pad[:2])[0][1] for pad in pads]
        if pins and now.name[now.of[pins[0]]].rsplit("/", 1)[-1] != name:
            self.circuit = now
            self._join([(sch_ops.find(self.design, p[0])[0], p) for p in pins], name, "wire", None)
            self.flush()
        self.circuit = _Circuit(self.design)

    # -- changing what stands
    def do_move(self, op):
        self.flush()
        many = [one for reference in op["refs"] for one in self.symbols(reference)]
        by_file = {}
        for file, symbol in many:
            by_file.setdefault(file, []).append(symbol)
        schematic = self.design.schematic
        kept = {file: schematic.sheets[file].to_dict() for file in by_file}
        wanted = self.circuit
        self._move(op, by_file, True)
        try:
            self._same(tr("Moving {parts} there", about="begins the sentence: ... would join R1.1 with R2.1", parts=", ".join(op["refs"])))
            return
        except Refused:
            pass
        # (the wires cannot just follow: they are drawn anew at the new place)
        joins, moved = {}, {symbol.uid for _file, symbol in many}
        for file in by_file:
            schematic.sheets[file] = m.Sheet.from_dict(kept[file])
            symbols = schematic.sheets[file].symbols
            by_file[file] = [one for one in symbols if one.uid in moved]
            here = {one.uid for one in symbols}
            for number in {number for pin, number in wanted.of.items() if pin[0] in moved}:
                mine = [pin for pin in wanted.pins(number) if pin[0] in here]
                if mine and (len(mine) > 1 or wanted.name[number]):
                    self._strip("", mine, file)
                    short = shown(wanted.name[number]).rsplit("/", 1)[-1] or None
                    joins.setdefault(file, []).append((mine, short, "auto", None))
        self._move(op, by_file, False)
        self.joins, self.circuit = joins, wanted
        self.flush()

    def _move(self, op, by_file, drag):
        for file, symbols in by_file.items():
            uids = [one.uid for one in symbols]
            if "at" in op:
                x, y = self.spot(op["at"], file)
                sch_ops.move(self.design, uids, x - symbols[0].x, y - symbols[0].y, file, drag)
            if "by" in op:
                dx, dy = (int(round(nm(v) / G)) * G for v in op["by"])
                sch_ops.move(self.design, uids, dx, -dy, file, drag)
            for symbol in symbols:
                if op.get("mirror"):
                    sch_ops.mirror(self.design, [symbol.uid], op["mirror"], file, drag)
                turn = (op["angle"] - symbol.angle) % 360 if "angle" in op else 0
                if turn:
                    sch_ops.turn(self.design, [symbol.uid], turn, file, drag)

    def do_set(self, op):
        for reference in op["refs"]:
            many = self.symbols(reference)
            uid = many[0][1].uid
            self.touched.update(symbol.uid for _file, symbol in many)
            if "value" in op:
                sch_ops.set_value(self.design, uid, op["value"])
            if "footprint" in op:
                found = self._footprint(op["footprint"])
                sch_ops.change_footprint(self.design, uid, found.id, self.libraries)
            for name, value in (op.get("fields") or {}).items():
                if name == "Sim.Device":  # ("-": left out of the simulation, as the window's Add Model says it)
                    for _file, symbol in many:
                        symbol.in_simulation = value != "-"
                    value = "" if value == "-" else value
                if name.lower() == "reference":
                    raise Refused(tr("a part's name is changed with name"))
                sch_ops.set_field(self.design, uid, name, value, hidden=None)
            if "fitted" in op:
                for _file, symbol in many:
                    symbol.fitted = op["fitted"]
            if "name" in op:
                new = op["name"].strip()
                if not annotate.is_numbered(new):
                    raise Refused(tr("a part's name is letters and a number, like R1, not {new}", new=new))
                sch_ops.set_reference(self.design, uid, new)
                self.moved_names[reference] = new

    def do_number(self, op):
        self.flush()
        for one in annotate.annotate(self.design, again=True):
            if not one.old.startswith("#"):
                self.moved_names[one.old] = one.new

    def do_sheet(self, op):
        self.flush()
        if "sheet" in op:
            sch_ops.rename_sheet(self.design, self._box(op["sheet"])[1].uid, op["name"])
            self.circuit = _Circuit(self.design)
            return
        root = self.design.schematic.root
        boxes = list(sch_ops.bounds(self.design, root).values())
        x = (max(b[2] for b in boxes) // G + 10) * G if boxes else 40 * G
        y = (min(b[1] for b in boxes) // G + 2) * G if boxes else 30 * G
        mine = self.design.schematic.sheets[root].sheets
        if mine:  # (under the last one)
            x, y = mine[-1].x, mine[-1].y + mine[-1].height + 8 * G
        sch_ops.add_sheet(self.design, op["name"], x, y, 24 * G, 16 * G)
        self.circuit = _Circuit(self.design)

    def do_text(self, op):
        file = self.file_of(op.get("sheet"))
        x, y = self.spot(op["at"], file)
        style = m.TextStyle(justify="left", vertical="bottom")
        self.design.schematic.sheets[file].graphics.append(m.Graphic("text", [(x, y)], text=op["text"], style=style))

    def do_draw(self, op):
        kind, points = script.shape(op)
        file = self.file_of(op.get("sheet"))
        points = [self.spot(p, file) for p in points]
        script.shape({"shape": kind, "points": points})  # (on the grid they can fall together)
        self.design.schematic.sheets[file].graphics.append(m.Graphic("polyline" if kind == "line" else kind, points, uid=m.new_uid()))

    # -- a part's pins, units and drawing
    def do_swap(self, op):
        self.flush()
        references, ends = {text.partition(".")[0] for text in op["pins"]}, []
        if len(op["pins"]) != 2 or len(references) != 1:
            raise Refused(tr("swap takes two pins of one part"))
        reference = references.pop()
        many = self.symbols(reference)
        drawn = netlist.drawing(self.design.schematic, many[0][1])
        for text in op["pins"]:
            wanted = text.partition(".")[2]
            pins = drawn.pins if drawn else ()
            pin = next((p for p in pins if wanted in netlist.pin_numbers(p.number)), None) or next((p for p in pins if p.name.lower() == wanted.lower()), None)
            if pin is None:
                raise Refused(tr("{reference} has no pin {wanted}", reference=reference, wanted=wanted))
            ends.append(pin)
        one, two = ends
        file, symbol = next(((f, s) for f, s in many if one.unit in (0, s.unit)), many[0])
        path = sch_ops.paths_of(self.design, file)[0]
        if one.unit and two.unit and one.unit != two.unit:
            if len({tuple(sorted(p.kind for p in drawn.pins if p.unit == unit)) for unit in (one.unit, two.unit)}) > 1:
                raise Refused(tr("units {unit} and {unit2} of {reference} are of different kinds: only units that do the same can change places", unit="%d" % (one.unit,), unit2="%d" % (two.unit,), reference=reference))
            sch_ops.swap_unit(self.design, symbol.uid, two.unit, path)
            self.notes.append("%s: units %d and %d changed places." % (reference, one.unit, two.unit))  # no-tr
        else:
            self.notes += sch_ops.swap_pins(self.design, symbol.uid, one.number, two.number, path).notes
        self.touched.update(symbol.uid for _file, symbol in many)
        self.circuit = _Circuit(self.design)

    def do_replace(self, op):
        self.flush()
        what = self._part(op["part"])
        for reference in op["refs"]:
            _file, symbol = self.symbols(reference)[0]
            did = sch_ops.replace_part(self.design, symbol.uid, what, self.libraries)
            self.notes += did.notes
            self.touched.update(one.uid for one in did.changed)
            now = netlist.reference_of(did.changed[0], sch_ops.paths_of(self.design, did.sheet)[0])
            if now != reference:
                self.moved_names[reference] = now
        self.circuit = _Circuit(self.design)

    # -- buses and wires that are there
    def do_bus(self, op):
        self.flush()
        file = self.file_of(op.get("sheet"))
        points = [self.spot(p, file) for p in op["points"]]
        sch_ops.wire(self.design, points, file, bus=True)
        sch_ops.label(self.design, op["net"].strip(), *points[0], file, "local")
        self.circuit = _Circuit(self.design)

    def do_breakout(self, op):
        self.flush()
        for reference in op.get("refs", ()):
            for file, symbol in self.symbols(reference):
                sch_ops.net_breakout(self.design, symbol.uid, file)
        if "at" in op:
            file = self.file_of(op.get("sheet"))
            sch_ops.bus_breakout(self.design, self._wire_at(op["at"], file, True).uid, *self.spot(op["at"], file), sch_ops.paths_of(self.design, file)[0])
        self.circuit = _Circuit(self.design)

    def do_miter(self, op):
        self.flush()
        file = self.file_of(op.get("sheet"))
        slanted = [one for one in self._things_at(op["at"], file, ("Wire",)) if not sch_ops._flat(one)]
        if slanted:
            sch_ops.sharpen(self.design, slanted[0].uid)
        else:
            sch_ops.miter(self.design, *self.spot(op["at"], file), sheet=file)
        self._same(tr("This", about="begins the sentence: ... would join R1.1 with R2.1"))

    def do_split(self, op):
        self.flush()
        file = self.file_of(op.get("sheet"))
        if len(op["points"]) != 2:
            raise Refused(tr("split takes a point on the wire and the point it is led over"))
        sch_ops.split(self.design, self._wire_at(op["points"][0], file).uid, *self.spot(op["points"][1], file), file)
        self._same(tr("This", about="begins the sentence: ... would join R1.1 with R2.1"))

    def do_optimize(self, op):
        self.flush()
        sch_ops.tidy(self.design, self.file_of(op.get("sheet")))
        self._same(tr("Tidying the wires", about="begins the sentence: ... would join R1.1 with R2.1"))

    def do_arrange(self, op):
        self.flush()
        file = self.file_of(op.get("sheet"))
        sheet = self.design.schematic.sheets[file]
        if sheet.entries or any(one.bus for one in sheet.wires) or any(box.pins for box in sheet.sheets):
            raise Refused(tr("arrange cannot draw a sheet with buses or with pins on its sheet boxes anew yet: use move"))
        pen = auto_draw.Pen(self.design, file)
        there = [one.uid for one in sheet.symbols if not auto_draw.names_nets(pen.drawn[one.uid])]
        if not there:
            raise Refused(tr("there are no parts on this sheet"))
        if any(one.locked for one in sheet.symbols):
            raise Refused(tr("some parts of this sheet are locked: use move for the others"))
        kinds = {}
        for label in sheet.labels:
            if label.kind != "class":
                kinds[label.text] = label.kind if kinds.get(label.text) != "sheet" else "sheet"
        crosses = [pin for pin in self.circuit.of if pin[0] in there and any(
            (one.x, one.y) == self._pin_at(pen.symbols[pin[0]], pin[1]) for one in sheet.no_connects)]
        circuit = self.circuit
        gone = [one.uid for one in sheet.wires + sheet.junctions + sheet.no_connects]
        gone += [one.uid for one in sheet.labels if one.kind != "class"]
        gone += [one.uid for one in sheet.symbols if auto_draw.names_nets(pen.drawn[one.uid])]
        if gone:
            sch_ops.delete(self.design, gone, file, board=False)
        for n, uid in enumerate(there):
            symbol = pen.symbols[uid]
            sch_ops._shift(symbol, PARK + n * 400 * units.MM // G * G - symbol.x, -symbol.y)
        self.circuit = circuit
        self.parked[file] = there
        self.open = crosses
        for number, name in circuit.name.items():
            pins = [pin for pin in circuit.pins(number) if pin[0] in there]
            if len(pins) > 1 or (pins and name):
                short = shown(name).rsplit("/", 1)[-1] or None
                kind = None if auto_draw.looks_power(short) and kinds.get(short) != "sheet" else kinds.get(short)
                self.joins.setdefault(file, []).append((pins, short, "auto", kind))
        self.flush()

    # -- the end
    def finish(self):
        self.flush()
        self.after = netlist.build(self.design.schematic)
        self.board = sync.follow(self.design, None if self.libraries is None else self.libraries, self.after)
        new = {r for r, part in self.after.parts.items() if any(s.uid in self.touched for _u, s, _n in part.placed)}
        self.notes += self.board.notes + [one.text for one in self.board.of("problem") if one.reference in new]
        return self

    def report(self):
        """What changed, for an answer: parts, nets, open pins, the board."""
        before, after = self.before, self.after
        out = {}
        uids = set(self.placed)
        for reference, part in after.parts.items():
            if any(symbol.uid in uids for _use, symbol, _unit in part.placed):
                out.setdefault("placed", {})[reference] = " ".join(
                    t for t in (part.value, "[%s]" % part.footprint.split(":")[-1] if part.footprint else "[no footprint]") if t)  # no-tr: an answer for a program
        was = {frozenset(p[:2] for p in pins): shown(name) for name, pins in before.nets.items()}
        nets = {}
        for name, pins in after.nets.items():
            if was.get(frozenset(p[:2] for p in pins)) != shown(name) and not (len(pins) == 1 and made_up(name)):
                nets[shown(name)] = ["%s.%s" % p[:2] for p in pins]
        if nets:
            out["nets"] = nets
        now = {shown(n) for n in after.nets}
        gone = [shown(n) for n in before.nets if shown(n) not in now and not made_up(n)]
        if gone:
            out["nets_gone"] = gone
        parts_gone = [r for r in before.parts if r not in after.parts and r not in self.moved_names]
        if parts_gone:
            out["parts_gone"] = parts_gone
        if self.moved_names:
            out["renamed"] = self.moved_names
        out["open_pins"] = open_pins(after)
        waiting = [one.reference for one in self.board.added if isinstance(one, m.BoardFootprint)] if self.board else []
        if waiting:
            out["new_on_board"] = waiting
        if self.notes:
            out["notes"] = list(dict.fromkeys(self.notes))
        return out


def open_pins(nets):
    """The pins on no net that have no cross either."""
    out = []
    for name, pins in nets.nets.items():
        if len(pins) == 1 and name.rsplit("/", 1)[-1].startswith("unconnected-("):
            reference, number, kind, _name = pins[0]
            if (reference, number) not in nets.no_connects and kind != "no_connect":
                out.append("%s.%s" % (reference, number))
    return out


def run(design, ops, libraries=None):
    """Does all of them on `design` (Refused: some are done; the caller takes them back)."""
    one = Script(design, libraries)
    script.run(one.steps, ops)
    try:
        return one.finish()
    except Refused:
        raise
    except ValueError as exc:
        raise Refused(str(exc)) from exc
