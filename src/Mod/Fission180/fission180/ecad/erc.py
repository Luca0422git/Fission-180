# SPDX-License-Identifier: LGPL-2.1-or-later
"""The electrical rule check of a schematic (Fusion's ERC), with KiCad's rules under KiCad's names.

    found = erc.check(design)        -> Found: a list of Findings, errors first
    found.accepted   the findings the person has accepted before (Rules.exclusions)
    found.notes      sentences about what could not be checked

A Finding's `sheet` is the sheet's path (netlist.Use.path; `sheet_name(design, path)` for people), `items` are the uids of the
things on the sheet (a pin: its symbol's; `about` names the pin). How bad each rule is: SEVERITIES, changed by
Rules.erc_severities; which kinds of pins may meet: PIN_MAP, changed by Rules.pin_map. What we do not check: NOT_CHECKED.

Where the rules come from: kicad-cli 10 was asked about small sheets, one for each case, and the answers are written down in
docs/fission180/dev/tracks/electronics-vs-kicad.md ("ERC")."""

import re
from fnmatch import fnmatchcase

from . import netlist, textvars
from . import model as m
from .finding import Finding, sort

ERROR, WARNING, IGNORE = "error", "warning", "ignore"

SEVERITIES = {
    "bus_definition_conflict": ERROR,
    "bus_entry_needed": ERROR,
    "bus_label_syntax": ERROR,
    "bus_to_bus_conflict": ERROR,
    "bus_to_net_conflict": ERROR,
    "conflicting_netclasses": ERROR,
    "different_unit_footprint": ERROR,
    "different_unit_net": ERROR,
    "duplicate_reference": ERROR,
    "duplicate_sheet_names": ERROR,
    "endpoint_off_grid": WARNING,
    "extra_units": ERROR,
    "field_name_whitespace": WARNING,
    "footprint_filter": IGNORE,
    "footprint_link_issues": WARNING,
    "four_way_junction": IGNORE,
    "ground_pin_not_ground": WARNING,
    "hier_label_mismatch": ERROR,
    "isolated_pin_label": WARNING,
    "label_dangling": ERROR,
    "label_multiple_wires": WARNING,
    "lib_symbol_issues": WARNING,
    "missing_bidi_pin": WARNING,
    "missing_input_pin": WARNING,
    "missing_power_pin": ERROR,
    "missing_unit": WARNING,
    "multiple_net_names": WARNING,
    "net_not_bus_member": WARNING,
    "no_connect_connected": WARNING,
    "no_connect_dangling": WARNING,
    "pin_not_connected": ERROR,
    "pin_not_driven": ERROR,
    "pin_to_pin": WARNING,
    "power_pin_not_driven": ERROR,
    "same_local_global_label": WARNING,
    "similar_label_and_power": WARNING,
    "similar_labels": WARNING,
    "similar_power": WARNING,
    "single_global_label": IGNORE,
    "stacked_pin_name": WARNING,
    "unannotated": ERROR,
    "unconnected_wire_endpoint": WARNING,
    "undefined_netclass": ERROR,
    "unit_value_mismatch": ERROR,
    "unresolved_variable": ERROR,
    "wire_dangling": ERROR,
    # Fission 180's own: KiCad has no word for them
    "line_on_pin": WARNING,
    "pin_on_wire": WARNING,
}
OURS = ("line_on_pin", "pin_on_wire")

# KiCad's rules that we do not check, and why
NOT_CHECKED = {
    "lib_symbol_mismatch": "a design here keeps its own copy of every symbol: there is no library it could have drifted away from",
    "overlapping_rule_areas": "there are no rule areas on our schematics; one from a KiCad file is kept, not used",
    "simulation_model_issue": "the simulator says it when it reads the models",
}

KINDS = ("input", "output", "bidirectional", "tri_state", "passive", "free", "unspecified", "power_in", "power_out",
         "open_collector", "open_emitter", "no_connect")  # fmt: skip
KIND_NAMES = ("input", "output", "bidirectional", "tri-state", "passive", "free", "unspecified", "power input", "power output",
              "open collector", "open emitter", "not connected")  # fmt: skip
# which kinds may meet on a net: 0 fine, 1 warning, 2 error (rows and columns as KINDS; what kicad-cli 10 said of each pair)
PIN_MAP = [
    [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2],
    [0, 2, 0, 1, 0, 0, 1, 0, 2, 2, 2, 2],
    [0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 2],
    [0, 1, 0, 0, 0, 0, 1, 1, 2, 1, 1, 2],
    [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2],
    [1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 2],
    [0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 2],
    [0, 2, 1, 2, 0, 0, 1, 0, 2, 2, 2, 2],
    [0, 2, 0, 1, 0, 0, 1, 0, 2, 0, 0, 2],
    [0, 2, 1, 1, 0, 0, 1, 0, 2, 0, 0, 2],
    [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2],
]
_DRIVES_AN_INPUT = {"output", "bidirectional", "tri_state", "passive", "power_in", "power_out"}
# the kind that a finding about two pins speaks of first
_FIRST = {kind: n for n, kind in enumerate(
    ("unspecified", "open_emitter", "open_collector", "tri_state", "bidirectional", "output", "power_out", "power_in", "input",
     "passive", "free", "no_connect"))}  # fmt: skip
_VARIABLE = re.compile(r"\$\{([^${}]+)\}")


class Found(list):
    def __init__(self, found=()):
        super().__init__(found)
        self.notes, self.accepted = [], []


def severity(rules, rule):
    return rules.erc_severities.get(rule, SEVERITIES.get(rule, ERROR))


def sheet_name(design, path):
    """ "/Power/Input/" for a Finding's `sheet`."""
    return next((use.name for use in netlist.uses(design.schematic) if use.path == path), "/")


def check(design, nets=None):
    """The Found of the whole schematic. `nets`: its Netlist when it is at hand."""
    return _Check(design, nets).run()


class _Check:
    def __init__(self, design, nets=None):
        self.design, self.rules = design, design.rules
        self.schematic = design.schematic
        settings = self.rules.project.get("schematic") if isinstance(self.rules.project, dict) else None
        self.settings = settings if isinstance(settings, dict) else {}
        self.aliases = netlist.bus_aliases(self.schematic, self.settings.get("bus_aliases") or {})
        self.nets = nets or netlist.build(self.schematic, self.aliases)
        self.found = Found()
        kept = list(self.rules.exclusions)
        erc = self.rules.project.get("erc") if isinstance(self.rules.project, dict) else None
        for one in (erc.get("erc_exclusions") or []) if isinstance(erc, dict) else []:
            kept.append(str(one[0]) if isinstance(one, list) and one else str(one))
        self.keys = set(kept)
        self.theirs = {}  # {rule: [the uids of a finding that was accepted in KiCad]}
        for one in kept:
            parts = one.split("|")
            if len(parts) > 3 and parts[1].lstrip("-").isdigit():
                uids = {p for p in parts[3:] if len(p) == 36 and p.strip("0-")}
                self.theirs.setdefault(parts[0], []).append(uids)
        self.by_net = {}
        self.of_symbol = {}  # {(path, symbol uid): [(PinAt, Group)]}
        for group in self.nets.groups:
            if not group.bus:
                self.by_net.setdefault(group.net, []).append(group)
            for pin in group.pins:
                self.of_symbol.setdefault((group.use.path, pin.symbol.uid), []).append((pin, group))
        rows = self.rules.pin_map
        fits = len(rows) == len(KINDS) and all(isinstance(r, list) and len(r) == len(KINDS) for r in rows)
        self.table = rows if fits else PIN_MAP

    def run(self):
        steps = (self.pins, self.nets_, self.flags, self.labels, self.wires, self.names, self.buses, self.sheets, self.parts, self.fields)
        for step in steps:
            step()
        self.found[:] = sort(self.found)
        return self.found

    # ---------------------------------------------------------------------------------------------- saying it
    def add(self, rule, text, use, items, place, about="", level=None):
        """`items`: things with a uid, or PinAt."""
        level = level or severity(self.rules, rule)
        if level not in (ERROR, WARNING):
            return
        uids, theirs, names = [], set(), []
        for one in items:
            if isinstance(one, netlist.PinAt):
                uids.append(one.symbol.uid)
                theirs.add(one.symbol.pin_uids.get(one.pin.number, one.symbol.uid))
                names.append(_called(one))
            else:
                uids.append(one.uid)
                theirs.add(one.uid)
        finding = Finding(rule, level, text, list(dict.fromkeys(uids)), place, sheet=use.path, about=about or " ".join(names))
        accepted = finding.key() in self.keys or any(theirs == uids for uids in self.theirs.get(rule, ()))
        (self.found.accepted if accepted else self.found).append(finding)

    # -------------------------------------------------------------------------------------------------- pins
    def pins(self):
        """Pins that nothing is joined to, and pins that must stay open."""
        for group in self.nets.groups:
            if group.bus or not group.pins:
                continue
            closed = [pin for pin in group.pins if pin.kind == "no_connect"]
            others = [pin for pin in group.pins if pin.kind != "no_connect"]
            if closed and (group.wires or len(group.pins) > 1):
                for pin in closed:
                    self.add("no_connect_connected", "%s must stay open (its kind is not connected), but something is joined to it."
                             % _pin(pin), group.use, [pin] + _touching(group, pin), _at(pin))  # fmt: skip
            if len(others) != 1 or group.no_connects or group.sheet_pins or any(one.kind != "class" for one in group.labels):
                continue
            pin = others[0]
            if pin.kind == "free" or (pin.power_name and self._pin_count(group.net) > 1):
                continue
            if group.buses and group.entries and not group.net.startswith(("Net-(", "unconnected-(")):
                continue
            self.add("pin_not_connected", "%s is not connected." % _pin(pin), group.use, [pin], _at(pin))

    def _pin_count(self, net):
        return len({(pin.symbol.uid, pin.pin.number, g.use.path) for g in self.by_net.get(net, ()) for pin in g.pins})

    def nets_(self):
        """What the pins of a net do to one another."""
        for net, groups in self.by_net.items():
            pins, seen = [], set()
            for group in groups:
                for pin in group.pins:
                    key = (group.use.path, pin.symbol.uid, pin.pin.number, pin.x, pin.y)
                    if key not in seen:
                        seen.add(key)
                        pins.append(pin)
            if not pins:
                continue
            kinds = {pin.kind for pin in pins}
            if len(pins) > 1 and len(kinds) + len(pins) > 2:
                self._meet(net, [pin for pin in pins if pin.kind != "no_connect"], kinds)
            if any(group.no_connects for group in groups):
                continue
            order = sorted(pins, key=lambda pin: (not pin.drawn.power, netlist.natural(pin.reference), netlist.natural(pin.pin.number)))
            if "power_in" in kinds:
                if "power_out" not in kinds:
                    pin = next(pin for pin in order if pin.kind == "power_in")
                    self.add("power_pin_not_driven", "Nothing feeds the net %s: %s wants power. Join it to a power output, or put a "
                             "power flag on the net where the power comes in." % (net, _pin(pin)), pin.use, [pin], _at(pin))  # fmt: skip
            elif "input" in kinds and not kinds & _DRIVES_AN_INPUT:
                pin = next(pin for pin in order if pin.kind == "input")
                self.add("pin_not_driven", "%s is an input, and no output drives it." % _pin(pin), pin.use, [pin], _at(pin))

    def _meet(self, net, pins, kinds):
        """The pairs of kinds that must not meet: each pin once, with the nearest one it must not meet."""
        numbers = {kind: n for n, kind in enumerate(KINDS)}
        known = [kind for kind in kinds if kind in numbers]
        if not any(self.table[numbers[a]][numbers[b]] for a in known for b in known) or severity(self.rules, "pin_to_pin") == IGNORE:
            return
        order = sorted((pin for pin in pins if pin.kind in numbers),
                       key=lambda pin: (_FIRST[pin.kind], netlist.natural(pin.reference), netlist.natural(pin.pin.number)))  # fmt: skip
        for index, one in enumerate(order):
            row, best = self.table[numbers[one.kind]], None
            for other in order[index + 1 :]:
                bad = row[numbers[other.kind]]
                if bad:
                    far = abs(one.x - other.x) + abs(one.y - other.y) if one.use is other.use else 1 << 60
                    if best is None or far < best[0]:
                        best = (far, other, bad)
            if best:
                _far, other, bad = best
                names = [KIND_NAMES[numbers[pin.kind]] for pin in (one, other)]
                self.add("pin_to_pin", "%s (%s) and %s (%s) should not be on one net (%s)."
                         % (_pin(one), names[0], _pin(other), names[1], net), one.use, [one, other], _at(one),
                         level=ERROR if bad == 2 else WARNING)  # fmt: skip

    def flags(self):
        """The crosses that say "stays open"."""
        for group in self.nets.groups:
            for flag in group.no_connects:
                spot = (flag.x, flag.y)
                if group.bus or not (group.pins or group.sheet_pins):
                    self.add("no_connect_dangling", "This no-connect cross is on no pin.", group.use, [flag], spot)
                elif len(group.pins) > 1:
                    pin = min(reversed(group.pins), key=lambda pin: abs(pin.x - flag.x) + abs(pin.y - flag.y))
                    self.add("no_connect_connected", "A no-connect cross says that %s stays open, but something is joined to it."
                             % _pin(pin).replace("Pin", "pin", 1), group.use, [pin, flag], spot)  # fmt: skip

    # ------------------------------------------------------------------------------------------- labels, wires
    def labels(self):
        for net, groups in self.by_net.items():
            count = self._pin_count(net)
            bare = False
            for group in groups:
                texts = [one for one in group.labels if one.kind != "class"]
                alone = not (group.pins or group.wires or group.sheet_pins or group.entries)
                bare = bare or (alone and bool(texts))
                lost = alone or group.bus or (count == 0 and not any(g.sheet_pins or g.buses for g in groups))
                for one in texts if lost else ():
                    self.add("label_dangling", 'The net name "%s" is on nothing.' % one.text, group.use, [one], (one.x, one.y))
            if count == 1 and not bare and not any(g.no_connects for g in groups):
                for group in groups:
                    for one in group.labels:
                        if one.kind != "class":
                            self.add("isolated_pin_label", 'The net "%s" goes to one pin only.' % one.text, group.use, [one],
                                     (one.x, one.y))  # fmt: skip
        by_name = {}
        for group in self.nets.groups:
            if group.use.parent is None:
                for one in group.labels:
                    if one.kind == "sheet":
                        self.add("pin_not_connected", 'The sheet label "%s" is on the top sheet: there is no sheet above it that it '
                                 "could go to." % one.text, group.use, [one], (one.x, one.y))  # fmt: skip
            for one in group.labels:
                if one.kind == "global":
                    by_name.setdefault(one.text, []).append((group.use, one))
            for one in group.labels:
                if (one.kind == "class" and not (group.wires or group.pins or group.sheet_pins)) or (
                    group.bus and one.kind != "class" and not netlist.is_bus(one.text, self.aliases)
                ):
                    text = m.field_value(one, "Netclass") if one.kind == "class" else one.text
                    self.add("label_dangling", 'The label "%s" is on nothing.' % text, group.use, [one], _spot(one))
        for text, many in by_name.items():
            if len(many) == 1:
                use, one = many[0]
                self.add("single_global_label", 'The global net name "%s" is there only once.' % text, use, [one], (one.x, one.y))
        for use in self.nets.uses:
            lines = None
            for one in use.sheet.labels:
                if one.kind == "class":
                    continue
                lines = lines or netlist.Lines(list(enumerate(use.sheet.wires)))
                through = [use.sheet.wires[n] for n in lines.at(one.x, one.y)]
                if len(through) > 1:
                    middle = [w for w in through if (one.x, one.y) not in (tuple(w.points[0]), tuple(w.points[-1]))]
                    if middle and not any((j.x, j.y) == (one.x, one.y) for j in use.sheet.junctions):
                        self.add("label_multiple_wires", 'The net name "%s" sits where two wires cross: it joins them.' % one.text, use,
                                 [one, middle[0]], (one.x, one.y))  # fmt: skip

    def wires(self):
        grid = self.settings.get("connection_grid_size")
        grid = round(grid * 25_400) if isinstance(grid, (int, float)) and grid > 0 else 1_270_000
        for group in self.nets.groups:
            if group.bus or not (group.wires or group.entries) or group.sheet_pins or group.buses:
                continue
            if not any(pin.kind != "no_connect" for pin in group.pins) and not any(one.kind != "class" for one in group.labels):
                things = group.wires + group.entries
                spot = tuple(things[0].points[0]) if group.wires else _spot(things[0])
                self.add("wire_dangling", "This wire is joined to nothing.", group.use, things, spot)
        for use in self.nets.uses:
            pins = [(pin, group) for key, many in self.of_symbol.items() if key[0] == use.path for pin, group in many]
            self._ends(use, pins)
            self._off_grid(use, pins, grid)
            self._lines(use, pins)

    def _ends(self, use, pins):
        """Wires that end in the open, and where four ways meet."""
        sheet, ends = use.sheet, {}
        for wire in sheet.wires:
            for spot in () if wire.bus else (tuple(wire.points[0]), tuple(wire.points[-1])):
                ends[spot] = ends.get(spot, 0) + 1
        there = {(pin.x, pin.y) for pin, _group in pins}
        for many in (sheet.labels, sheet.junctions, sheet.no_connects, sheet.entries, [p for box in sheet.sheets for p in box.pins]):
            there |= {(one.x, one.y) for one in many}
        there |= {(one.x + one.dx, one.y + one.dy) for one in sheet.entries}
        there_pins = {(pin.x, pin.y) for pin, _group in pins}
        for one in list(sheet.labels) + [p for box in sheet.sheets for p in box.pins]:
            there_pins.add((one.x, one.y))
        entry_ends = {}
        for one in sheet.entries:
            for spot in ((one.x, one.y), (one.x + one.dx, one.y + one.dy)):
                entry_ends[spot] = entry_ends.get(spot, 0) + 1
        lines = netlist.Lines(list(enumerate(sheet.wires)))
        for wire in sheet.wires:
            if wire.bus:
                continue
            for which, spot in (("start", tuple(wire.points[0])), ("end", tuple(wire.points[-1]))):
                if ends[spot] == 1 and spot not in there:
                    text = "This wire's end is joined to nothing."
                    if any(sheet.wires[n].bus for n in lines.at(*spot)):
                        text = "This wire ends on a bus and is not joined to it: a bus entry goes between them."
                    self.add("unconnected_wire_endpoint", text, use, [wire], spot, about=which)
        for entry in sheet.entries:
            on_bus, open_ends = False, []
            for which, spot in (("start", _spot(entry)), ("end", (entry.x + entry.dx, entry.y + entry.dy))):
                touched = [sheet.wires[n] for n in lines.at(*spot)]
                on_bus = on_bus or any(wire.bus for wire in touched)
                if not touched and spot not in there_pins and entry_ends[spot] < 2:
                    open_ends.append((which, spot))
            if not open_ends and not on_bus:
                open_ends = [("start", _spot(entry))]
            for which, spot in open_ends:
                self.add("unconnected_wire_endpoint", "This bus entry is not joined to a bus and a wire.", use, [entry], spot, about=which)
        for dot in sheet.junctions:
            if len(lines.at(dot.x, dot.y)) >= 4:
                self.add("four_way_junction", "Four wires meet here: easy to take for a crossing.", use, [dot], (dot.x, dot.y))

    def _off_grid(self, use, pins, grid):
        def off(x, y):
            return x % grid or y % grid

        for wire in use.sheet.wires:
            spot = next((tuple(p) for p in (wire.points[0], wire.points[-1]) if off(*p)), None)
            if spot:
                self.add("endpoint_off_grid", "This wire's end is off the grid: others will not meet it.", use, [wire], spot)
        for pin, _group in pins:
            if off(pin.x, pin.y):
                self.add("endpoint_off_grid", "%s is off the grid: wires will not meet it." % _pin(pin), use, [pin], _at(pin))

    def _lines(self, use, pins):
        """Two beginner's mistakes: a drawn line taken for a wire, a pin lying on a wire without being joined."""
        drawn = {}
        for one in use.sheet.graphics:
            if one.kind in ("line", "poly") and len(one.points) > 1:
                for spot in (tuple(one.points[0]), tuple(one.points[-1])):
                    drawn.setdefault(spot, one)
        lines = None
        for pin, group in pins:
            if _at(pin) in drawn:
                self.add("line_on_pin", "The line at %s is only a drawing: it joins nothing. Use Net for a connection." % _pin(pin), use,
                         [drawn[_at(pin)], pin], _at(pin))  # fmt: skip
            lines = lines or netlist.Lines([(n, w) for n, w in enumerate(use.sheet.wires) if not w.bus])
            for n in lines.at(pin.x, pin.y):
                wire = use.sheet.wires[n]
                if not any(wire is one for one in group.wires):
                    self.add("pin_on_wire", "%s lies on a wire but is not joined to it: a junction there would join them." % _pin(pin), use,
                             [pin, wire], _at(pin))  # fmt: skip
                    break

    # ------------------------------------------------------------------------------------------------- names
    def names(self):
        everywhere, by_text = {}, {}
        for group in self.nets.groups:
            givers = _givers(group)
            if group.bus:
                self._two_names(group, [one for one in givers if one[1] and netlist.is_bus(one[1], self.aliases)])
                continue
            for giver in givers:
                (everywhere if giver[2] else by_text.setdefault(group.use.path, {})).setdefault(giver[1], []).append((group, giver))
            self._two_names(group, givers)
        for _path, names in by_text.items():
            for text, many in names.items():
                if text in everywhere:
                    group, giver = many[0]
                    other_group, other = everywhere[text][0]
                    self.add("same_local_global_label", '"%s" is there as a name for this sheet only and as one for the whole design.'
                             % text, other_group.use, [other[3], giver[3]], _spot(other[3]))  # fmt: skip
        self._similar(everywhere, by_text)

    def _two_names(self, group, givers):
        texts = {}
        for giver in sorted(givers, key=lambda one: (one[0], one[1])):
            texts.setdefault(giver[1], giver)
        if len(texts) > 1:
            one, two = list(texts.values())[:2]
            self.add("multiple_net_names", '"%s" and "%s" are names of one %s; it is called %s.' % (one[1], two[1], "bus" if group.bus
                     else "net", one[1] if group.bus else group.net), group.use, [one[3], two[3]], _spot(one[3]))  # fmt: skip

    def _similar(self, everywhere, by_text):
        """Names that differ by upper and lower case only."""
        low = {}
        for names in [everywhere] + list(by_text.values()):
            for text, many in names.items():
                low.setdefault(text.lower(), {}).setdefault(text, many[0])
        for texts in low.values():
            many = list(texts.items())
            for index, (text, (group, giver)) in enumerate(many[1:], 1):
                for other, (_group, first) in many[:index]:
                    power = [isinstance(one[3], netlist.PinAt) for one in (giver, first)]
                    rule = "similar_power" if all(power) else "similar_label_and_power" if any(power) else "similar_labels"
                    self.add(rule, '"%s" and "%s" differ in upper and lower case only: they are two nets.' % (text, other), group.use,
                             [giver[3], first[3]], _spot(giver[3]))  # fmt: skip

    # ------------------------------------------------------------------------------------------ buses, sheets
    def buses(self):
        for group in self.nets.groups:
            if group.bus:
                continue
            texts = [one.text for one in group.labels if one.kind != "class"] + [pin.power_name for pin in group.pins if pin.power_name]
            for bus in group.buses:
                if any(text in bus.nets for text in texts):
                    continue
                lines = netlist.Lines(list(enumerate(bus.wires)))
                for entry in group.entries:
                    spots = (_spot(entry), (entry.x + entry.dx, entry.y + entry.dy))
                    under = [(n, spot) for spot in spots for n in lines.at(*spot)]
                    if under:
                        number, spot = under[0]
                        text = 'The net "%s" leaves a bus that has no net of that name.' % (texts[0] if texts else group.net)
                        self.add("net_not_bus_member", text, group.use, [entry, bus.wires[number]], spot)
        for use in self.nets.uses:
            lines = netlist.Lines(list(enumerate(use.sheet.wires)))
            marks = [(one, one.text) for one in use.sheet.labels if one.kind != "class"]
            marks += [(pin, pin.text) for box in use.sheet.sheets for pin in box.pins]
            for one, text in marks:
                kinds = {use.sheet.wires[n].bus: use.sheet.wires[n] for n in lines.at(one.x, one.y)}
                bus = netlist.is_bus(text, self.aliases)
                if len(kinds) == 1 and bus not in kinds:
                    words = '"%s" is the name of a bus, but it is on a wire.' if bus else '"%s" is the name of one net, but it is on a bus.'
                    self.add("bus_to_net_conflict", words % text, use, [one, next(iter(kinds.values()))], _spot(one))
        made = {}
        for file, sheet in self.schematic.sheets.items():
            for name, nets in sheet.bus_aliases.items():
                if name in made and made[name][1] != list(nets):
                    use = next((one for one in self.nets.uses if one.file == file), None)
                    if use:
                        self.add("bus_definition_conflict", 'The bus "%s" has other nets on this sheet than on %s.' % (name, made[name][0]),
                                 use, [], None, about=name)  # fmt: skip
                made.setdefault(name, (file, list(nets)))

    def sheets(self):
        for use in self.nets.uses:
            names = {}
            for box in use.sheet.sheets:
                spot = (box.x, box.y)
                other = names.setdefault(box.name.lower(), box)
                if other is not box:
                    self.add("duplicate_sheet_names", 'Two sheets are called "%s".' % box.name, use, [other, box], spot)
                inner = self.schematic.sheets.get(box.file)
                if inner is None:
                    continue
                labels = {one.text for one in inner.labels if one.kind == "sheet"}
                for pin in box.pins:
                    if pin.text not in labels:
                        self.add("hier_label_mismatch", 'The pin "%s" of the sheet "%s" has no sheet label of that name inside.'
                                 % (pin.text, box.name), use, [pin], (pin.x, pin.y))  # fmt: skip
                have = {pin.text for pin in box.pins}
                below = next((one for one in self.nets.uses if one.path == use.path + "/" + box.uid), None)
                for one in inner.labels if below else ():
                    if one.kind == "sheet" and one.text not in have:
                        have.add(one.text)
                        self.add("hier_label_mismatch", 'The sheet label "%s" has no pin on the box of the sheet "%s".'
                                 % (one.text, box.name), below, [one], (one.x, one.y))  # fmt: skip
        for group in self.nets.groups:
            if group.sheet_pins and not (group.wires or group.pins or group.no_connects or group.labels or len(group.sheet_pins) > 1):
                box, pin = group.sheet_pins[0]
                self.add("pin_not_connected", 'The pin "%s" of the sheet "%s" is not connected.' % (pin.text, box.name), group.use, [pin],
                         (pin.x, pin.y))  # fmt: skip

    # ------------------------------------------------------------------------------------------------- parts
    def parts(self):
        placed = {}  # {reference: [(Use, SheetSymbol, unit, Symbol)]}
        for use in self.nets.uses:
            for symbol in use.sheet.symbols:
                drawn = netlist.drawing(self.schematic, symbol)
                if drawn is None:
                    self.add("lib_symbol_issues", "The symbol %s of %s is not in this design: its pins are unknown."
                             % (symbol.symbol, netlist.reference_of(symbol, use.path)), use, [symbol], (symbol.x, symbol.y))  # fmt: skip
                    continue
                reference = netlist.reference_of(symbol, use.path)
                if drawn.power or reference.startswith("#"):
                    continue
                if reference.endswith("?") or not reference:
                    self.add("unannotated", "%s has no number yet." % (reference or "A part"), use, [symbol], (symbol.x, symbol.y))
                    continue
                placed.setdefault(reference, []).append((use, symbol, netlist.unit_of(symbol, use.path), drawn))
        for reference, many in placed.items():
            self._units(reference, sorted(many, key=lambda one: one[2]))

    def _units(self, reference, many):
        use, symbol, _unit, drawn = many[0]
        spot = (symbol.x, symbol.y)
        seen = {}
        for one in many:
            if one[2] in seen:
                other = seen[one[2]]
                self.add("duplicate_reference", "Two parts are called %s%s." % (reference, netlist.unit_letters(one[2]) if drawn.units > 1 else ""),
                         one[0], [other[1], one[1]], (one[1].x, one[1].y))  # fmt: skip
            else:
                seen[one[2]] = one
            if one[2] > drawn.units:
                self.add("extra_units", "%s has %d unit%s, but there is a unit %s of it." % (reference, drawn.units, "" if drawn.units == 1
                         else "s", netlist.unit_letters(one[2])), one[0], [one[1]], (one[1].x, one[1].y))  # fmt: skip
        first = {}
        for one in many:
            for rule, name in (("unit_value_mismatch", "Value"), ("different_unit_footprint", "Footprint")):
                text = m.field_value(one[1], name)
                if text and first.setdefault(name, (text, one))[0] != text:
                    other = first[name][1]
                    self.add(rule, "The units of %s have two %ss: %s and %s." % (reference, name.lower(), first[name][0], text), one[0],
                             [other[1], one[1]], (other[1].x, other[1].y))  # fmt: skip
        if drawn.units > 1:
            self._shared(reference, many)
            missing = [unit for unit in range(1, drawn.units + 1) if unit not in seen]
            for rule, kind, words in (
                ("missing_unit", None, "is not on a sheet"),
                ("missing_power_pin", "power_in", "has power pins and is not on a sheet"),
                ("missing_input_pin", "input", "has inputs and is not on a sheet"),
                ("missing_bidi_pin", "bidirectional", "has two-way pins and is not on a sheet"),
            ):
                those = [u for u in missing if kind is None or any(p.unit == u and p.kind == kind and p.body in (0, symbol.body) for p in drawn.pins)]
                if those:
                    letters = ", ".join(netlist.unit_letters(u) for u in those)
                    self.add(rule, "Unit %s of %s %s." % (letters, reference, words), use, [symbol], spot)

    def _shared(self, reference, many):
        """A pin that all units share must be on one net."""
        nets = {}
        for use, symbol, _unit, _drawn in many:
            for pin, group in self.of_symbol.get((use.path, symbol.uid), ()):
                if pin.pin.unit:
                    continue
                net, other = nets.setdefault(pin.pin.number, (group.net, pin))
                if net != group.net and not all(n.startswith("unconnected-(") for n in (net, group.net)):
                    self.add("different_unit_net", "Pin %s belongs to all units of %s but is on two nets: %s and %s."
                             % (pin.pin.number, reference, net, group.net), use, [other, pin], _at(pin))  # fmt: skip

    def fields(self):
        """Texts of the parts, footprints, net classes."""
        classes = {one.name for one in self.rules.classes} | {"Default"}
        given = {}
        for use in self.nets.uses:
            for symbol in use.sheet.symbols:
                drawn = netlist.drawing(self.schematic, symbol)
                if drawn is None:
                    continue
                spot = (symbol.x, symbol.y)
                self._texts(use, symbol, spot)
                if not drawn.power:
                    self._footprint(use, symbol, drawn, spot)
                    self._ground(use, symbol)
                for pin, _group in self.of_symbol.get((use.path, symbol.uid), ()):
                    number = pin.pin.number
                    if ("[" in number or "]" in number) and not (number.startswith("[") and number.endswith("]")):
                        self.add("stacked_pin_name", "The number of %s looks like one for several pins, but a bracket is missing." % _pin(pin),
                                 use, [pin], _at(pin))  # fmt: skip
        for group in self.nets.groups:
            for one in group.labels:
                if one.kind != "class":
                    continue
                for each in one.fields:
                    if each.name.lower().replace(" ", "") == "netclass" and each.value:
                        if each.value not in classes:
                            self.add("undefined_netclass", 'There is no net class "%s".' % each.value, group.use, [one], (one.x, one.y))
                        given.setdefault(group.net, {}).setdefault(each.value, (group, one))

    def _texts(self, use, symbol, spot):
        for one in symbol.fields:
            if one.name != one.name.strip():
                self.add("field_name_whitespace", 'The field "%s" has a space before or after its name.' % one.name, use, [symbol], spot,
                         about=one.name)  # fmt: skip
        for one in symbol.fields:
            if "${" in one.value and _VARIABLE.search(textvars.expand(one.value, self.design, symbol)):
                known = {"SHEETNAME", "SHEETPATH", "FILENAME", "#", "##", "REFERENCE", "VALUE", "FOOTPRINT", "DATASHEET", "DESCRIPTION", "DNP",
                         "EXCLUDE_FROM_BOM", "EXCLUDE_FROM_BOARD", "EXCLUDE_FROM_SIM", "SYMBOL_NAME", "SYMBOL_LIBRARY", "UNIT",
                         "SYMBOL_DESCRIPTION", "SYMBOL_KEYWORDS", "SHORT_REFERENCE"}  # fmt: skip
                left = [word for word in _VARIABLE.findall(textvars.expand(one.value, self.design, symbol))
                        if word.upper() not in known and ":" not in word]  # fmt: skip
                if left:
                    self.add("unresolved_variable", 'Nothing is known under the name "%s" (in the field %s of %s).'
                             % (left[0], one.name, netlist.reference_of(symbol, use.path)), use, [symbol], spot)  # fmt: skip
                    break

    def _footprint(self, use, symbol, drawn, spot):
        name = m.field_value(symbol, "Footprint")
        if not name:
            return
        filters = m.field_value(drawn, "ki_fp_filters").split()
        bare = name.split(":", 1)[-1]
        if filters and not any(fnmatchcase((name if ":" in one else bare).lower(), one.lower()) for one in filters):
            self.add("footprint_filter", "The footprint %s of %s is none of those its symbol names (%s)."
                     % (name, netlist.reference_of(symbol, use.path), " ".join(filters)), use, [symbol], spot)  # fmt: skip

    def _ground(self, use, symbol):
        """A supply pin called GND on another net, while the part has a ground net."""
        pins = self.of_symbol.get((use.path, symbol.uid), ())
        if not any("GND" in group.net.upper() for _pin_, group in pins):
            return
        for pin, group in pins:
            if pin.kind == "power_in" and pin.name.upper() == "GND" and "GND" not in group.net.upper():
                self.add("ground_pin_not_ground", "%s is a ground pin, but its net is %s." % (_pin(pin), group.net), use, [pin], _at(pin))


def _givers(group):
    """[(strength, name, for the whole design?, Label or PinAt)] of a group."""
    out = []
    for one in group.labels:
        if one.kind != "class":
            strength = {"global": netlist.GLOBAL, "local": netlist.LOCAL, "sheet": netlist.SHEET_LABEL}[one.kind]
            out.append((strength, one.text, one.kind == "global", one))
    for pin in group.pins:
        if pin.power_name:
            local = pin.drawn.power == "local"
            out.append((netlist.LOCAL_POWER if local else netlist.GLOBAL_POWER, pin.power_name, not local, pin))
    return out


def _touching(group, pin):
    """[the wire at a pin]."""
    return [one for one in group.wires if _at(pin) in (tuple(one.points[0]), tuple(one.points[-1]))][:1]


def _called(pin):
    return "%s.%s" % (pin.reference, pin.pin.number)


def _pin(pin):
    """ "Pin 3 (OUT) of U1"."""
    if pin.drawn.power:
        return "The %s symbol" % m.field_value(pin.symbol, "Value")
    return "Pin %s%s of %s" % (pin.pin.number, " (%s)" % pin.name if pin.named else "", pin.reference)


def _at(pin):
    return (pin.x, pin.y)


def _spot(one):
    return (one.x, one.y)
