# SPDX-License-Identifier: LGPL-2.1-or-later
"""From a drawn circuit to a simulation: deck(design) gives the SPICE text of a design and says what is not in it.

What a part does comes from, in this order: its own fields (Sim.Device, Sim.Pins, Sim.Params, ... as KiCad writes them, or
SPICE: a line of its own), the entry of the parts library it was placed from, and for R, C and L its value.

Supplies: a design has connectors, not batteries. A net called +5V, 3V3 or VBAT=... gets a source of that voltage by itself
(`supplies` says otherwise: {"VIN": 12, "CLK": "PULSE(0 5 0 1n 1n 1u 2u)", "+5V": None for none})."""

import re
from dataclasses import dataclass, field

from . import netlist as nets
from . import spice
from .finding import Finding
from ..i18n import tr

_VOLTS = re.compile(r"([+-]?)(\d+)(?:[.V](\d+))?V?$", re.I)
_GROUNDS = ("GND", "0", "GNDA", "AGND", "GNDD", "DGND", "PGND", "GNDPWR", "VSS", "EARTH")
_KINDS = {"R": "R", "C": "C", "L": "L", "D": "D", "NPN": "Q", "PNP": "Q", "NMOS": "M", "PMOS": "M", "NJFET": "J", "PJFET": "J", "V": "V", "I": "I", "SUBCKT": "X"}


@dataclass
class Placed:
    """A part as it stands in the deck: `name` there, its `letter`, the drawn pins in the order of its nodes, its nets there, the
    PartInfo, the library's Part it was taken for (None: none) and the name of its model."""

    name: str
    letter: str
    pins: list
    nets: list
    info: object
    part: object = None
    model: str = ""


@dataclass
class Deck:
    """`text`: the deck. `node`: {net name: node}. `left_out`: [(reference, why)]. `supplies`: {net: its source's words}. `placed`: {reference:
    Placed}. `switches`: {reference: how it stands}."""

    text: str = ""
    models: str = ""
    node: dict = field(default_factory=dict)
    left_out: list = field(default_factory=list)
    supplies: dict = field(default_factory=dict)
    ground: str = ""
    notes: list = field(default_factory=list)
    placed: dict = field(default_factory=dict)
    switches: dict = field(default_factory=dict)

    def circuit(self):
        circuit = spice.parse(self.text, models=self.models)
        circuit.notes += self.notes
        return circuit

    def findings(self):
        return [Finding("simulation_part_left_out", "warning", tr("{part} takes no part in the simulation: {reason}", part=part, reason=reason)) for part, reason in self.left_out]


def volts(net):
    """The voltage a net's name tells: "+5V" 5, "3V3" 3.3, "-12V" -12; None when it tells none."""
    found = _VOLTS.match(net.strip("/ "))
    if not found or "v" not in net.lower():
        return None
    sign, whole, part = found.groups()
    value = float(whole + "." + (part or "0"))
    return -value if sign == "-" else value


def _safe(net, used):
    text = re.sub(r"[^A-Za-z0-9_+-]", "_", net.strip("/")) or "n"
    text = re.sub(r"[+]", "p", text)
    if text.lower() in ("0", "gnd"):
        text = "n_" + text
    name, count = text, 2
    while name.lower() in used:
        name, count = "%s_%d" % (text, count), count + 1
    used.add(name.lower())
    return name


def _own_words(info):
    """What the part's own fields say: (device, [pin numbers in the order of the nodes], words, card), or None."""
    get = {name.lower(): value for name, value in info.fields.items()}
    device = get.get("sim.device", "").upper()
    if not device:
        return None
    if device == "SPICE":
        raise spice.Problem(tr("its own line of SPICE text is not used yet"))
    letter = _KINDS.get(device)
    if letter is None:
        raise spice.Problem(tr("the kind “{kind}” is not known", kind=device))
    order = {"D": ["A", "K"], "Q": ["C", "B", "E"], "M": ["D", "G", "S", "B"], "J": ["D", "G", "S"], "X": None}.get(letter, ["+", "-"])
    pins = dict(pair.split("=", 1)[::-1] for pair in get.get("sim.pins", "").split() if "=" in pair)
    if order is None:
        order = sorted(pins, key=nets.natural)
    if pins:
        pins = {name.upper(): number for name, number in pins.items()}
        numbers = [pins[name.upper()] for name in order if name.upper() in pins]
    else:
        numbers = [number for number, _name, _kind in info.pins][: len(order)]
    params = get.get("sim.params", "")
    kind = get.get("sim.type", "").upper()
    given = dict(re.findall(r'(\w+)\s*=\s*"?([^\s"]+)"?', params))
    model, card = "SIM_" + re.sub(r"\W", "_", info.reference), ""
    if letter in "RCL":
        return letter, numbers, given.get(letter.lower()) or info.value, ""
    if letter in "VI":
        return letter, numbers, _source_words(kind, given, info.value), ""
    if letter == "X":
        return letter, numbers, get.get("sim.name", ""), get.get("sim.text", "")
    card = ".model %s %s(%s)" % (model, {"NJFET": "NJF", "PJFET": "PJF"}.get(device, device), " ".join("%s=%s" % pair for pair in given.items()))  # no-tr
    return letter, numbers, model, card


def _source_words(kind, given, value):
    given = {name.lower(): text for name, text in given.items()}
    get = given.get
    if kind in ("", "DC"):
        words = "DC %s" % get("dc", value)
    elif kind == "SIN":
        words = "DC %s SIN(%s)" % (get("dc", "0"), " ".join(get(name, "0") for name in ("dc", "ampl", "f", "td", "theta", "phase")))
    elif kind == "PULSE":
        words = "PULSE(%s)" % " ".join(get(name, usual) for name, usual in (("y1", "0"), ("y2", "1"), ("td", "0"), ("tr", "1n"), ("tf", "1n"), ("tw", "1"), ("per", "2")))
    elif kind == "EXP":
        words = "EXP(%s)" % " ".join(get(name, "0") for name in ("y1", "y2", "td1", "tau1", "td2", "tau2"))
    elif kind == "PWL":
        words = "PWL(%s)" % get("pwl", "0 0")
    else:
        raise spice.Problem(tr("a source of the kind “{kind}” is not worked out here", kind=kind))
    return words + (" AC %s" % get("ac") if get("ac") else "")


def _amount(text):
    """The number in a part's value as a deck wants it: "10k 1%", "100nF/50V", "4k7", "1M" (which is mega on a drawing)."""
    first = re.split(r"[\s/;]", text.strip())[0]
    if re.fullmatch(r"\d+(\.\d+)?M(Ω|ohm)?", first):
        first = re.sub(r"M(Ω|ohm)?$", "MEG", first)
    elif re.fullmatch(r"\d+M\d+", first):
        first = first.replace("M", "MEG")
    value = spice.number(first)
    if value is None or value <= 0 and not re.match(r"0R?$", first):
        raise spice.Problem(tr("its value “{part_value}” is no number", part_value=text))
    return "%.12g" % value


def _library_parts(design):
    """{(symbol, value): Part} and {(symbol, footprint, value)}, {name}: of the design's own library and Fission 180's."""
    from . import parts

    found = {}
    for shelf in (parts.library(), design.library):
        for part in shelf.parts:
            if part.spice:
                for key in ((part.symbol, part.footprint, part.value), (part.symbol, part.value), part.name, part.fields.get("MPN") or part.name):
                    found[key] = part
    return found


def _part_of(info, shelf):
    """The library's Part that a drawn one is, or None."""
    return next((shelf[key] for key in (info.fields.get("MPN"), (info.symbol, info.footprint, info.value), (info.symbol, info.value), info.value) if key and key in shelf), None)


def _looked_up(info, part):
    """The library's words for a part: (device, pins, words, card), or None."""
    if part is None:
        return None
    say = part.spice
    if say["device"] in "RCL":
        return say["device"], say["pins"], info.value, ""
    return say["device"], say["pins"], say["model"], say.get("card", "")


def says(card):
    """What a model text says of itself in its first lines, "" when nothing."""
    out = []
    for line in (card or "").splitlines():
        if not line.startswith("*"):
            break
        out.append(line.strip("* "))
    return " ".join(out)


# ------------------------------------------------------------------------------------------------- switches
CLOSED, OPEN = 0.1, 1e8  # (ohms: C&K's PTS645 has 100 mohm at most, and at least 100 Mohm when it is open)
_OPENER = re.compile(r"_Open|_NC\b|Opener", re.I)


def switch_ways(info):
    """How a drawn switch can stand: {what it is called: the pins that are joined}, the usual one first; None when it is none
    that can be worked out. A button and an on-off switch: "open", "closed"; a change-over switch: "1", "3" (the pin its middle one is joined to)."""
    name = info.symbol.rpartition(":")[2]
    pins = sorted({number for number, _name, _kind in info.pins}, key=nets.natural)
    if re.match(r"SW_(Push|SPST|Reed|Slide_SPST)", name) and len(pins) == 2:
        ways = {"open": (), "closed": tuple(pins)}
        return dict(reversed(ways.items())) if _OPENER.search(name) else ways
    if re.match(r"SW_(SPDT|Push_SPDT|Slide_SPDT)", name) and len(pins) == 3:
        names = {word.upper(): number for number, word, _kind in info.pins}
        middle = names.get("B") or names.get("COM") or pins[1]
        return {one: (one, middle) for one in pins if one != middle}
    return None


def switches(design, found=None):
    """{reference: (how it stands, [how it can stand])} of the switches in the drawing. `design.simulation["switches"]` keeps
    what the person chose."""
    kept, out = (design.simulation or {}).get("switches") or {}, {}
    for reference, info in sorted((found or nets.build(design.schematic)).parts.items(), key=lambda one: nets.natural(one[0])):
        ways = switch_ways(info)
        if ways:
            out[reference] = (kept[reference] if kept.get(reference) in ways else next(iter(ways)), list(ways))
    return out


def _switch(info, stands):
    """The words of a switch as it stands: a resistor between each two pins."""
    ways = switch_ways(info)
    pins = sorted({number for number, _name, _kind in info.pins}, key=nets.natural)
    name = "FISSION_CONTACT_%s_%s" % (len(pins), "_".join(ways[stands]) or "open")
    lines = [".subckt %s %s" % (name, " ".join("p" + one for one in pins))]  # no-tr
    for n, one in enumerate(pins):
        lines += ["R%s_%s p%s p%s %g" % (one, two, one, two, CLOSED if {one, two} == set(ways[stands]) else OPEN) for two in pins[n + 1 :]]
    return "X", pins, name, "\n".join([*lines, ".ends"])


def stands(info, how):
    """ "closed", or for a change-over switch "at pin 3"."""
    if how in ("open", "closed"):
        return tr("open", about="state: not closed") if how == "open" else tr("closed")
    return tr("at pin {pin}", pin=how)


# ------------------------------------------------------------------------------------------------- why a part is left out
IDLE = tr("a connector or test point does nothing by itself; supply its nets")
def _why(info, design_part):
    """Why a part takes no part, for the person."""
    from . import parts

    kind = next((one.category for one in parts.library().parts if one.symbol == info.symbol), "") if design_part is None else design_part.category
    letters, symbol, value = re.match(r"[A-Za-z]*", info.reference).group(0).upper(), info.symbol.lower(), info.value or info.symbol
    if kind == "Crystals" or "crystal" in symbol or "resonator" in symbol:
        return tr("a crystal swings only with the chip it belongs to; give the net a square wave of its frequency (Source Setup) if you need the clock")
    if kind == "Microcontrollers" or symbol.startswith("mcu_"):
        return tr("its program is not run here; give a net a source (Source Setup) to stand in for a pin that switches")
    if kind == "Logic" and symbol.rpartition(":")[2].startswith("74"):
        return tr("chips that remember or switch their outputs off (flip-flops, registers, decoders) have no model; simple gates and the 74HC14 have one")
    if kind in ("Connectors", "Marks") or letters in ("J", "P", "X", "TP", "H", "MH", "FID", "CN", "CON"):
        return IDLE
    return tr("nothing is known of how “{part_value}” behaves", part_value=value)


def _by_letter(info):
    """R7 with the value 4k7 is a resistor, whoever drew its symbol."""
    letter = re.match(r"[A-Za-z]*", info.reference).group(0).upper()
    pins = [number for number, _name, _kind in info.pins]
    if letter in ("R", "C", "L") and len(pins) == 2:
        return letter, pins, info.value, ""
    if letter == "D" and len(pins) == 2:
        names = {name.upper(): number for number, name, _kind in info.pins}
        if "A" in names and "K" in names:
            raise spice.Problem(tr("no model is known for “{part_value}”", part_value=info.value))
    return None


def deck(design, supplies=None, ground=None, extra="", switched=None):
    """The Deck of a design. `ground`: the net that counts as 0 V (GND where there is one). `extra`: further lines of SPICE
    text; nets are called there as in Deck.node. `switched`: {switch: how it stands}, before what the design keeps."""
    found = nets.build(design.schematic)
    out = Deck()
    names = list(found.nets)
    ground = ground or next((name for wanted in _GROUNDS for name in names if name.strip("/").upper() == wanted), "")
    if ground not in names:
        raise spice.Problem(tr("The simulation needs a net that counts as 0 V: add a GND symbol, or say which net it is."))
    out.ground = ground
    used = set()
    for name in names:
        same = name == ground or (ground.strip("/").upper() in _GROUNDS and name.strip("/").upper() in ("0", "GND"))
        out.node[name] = "0" if same else _safe(name, used)
    shelf = _library_parts(design)
    lines, cards, sourced, told = [], {}, set(), {}
    out.switches = {reference: how for reference, (how, _ways) in switches(design, found).items()}
    for name, how in (switched or {}).items():
        reference = next((one for one in out.switches if one.lower() == name.lower()), None)
        ways = switch_ways(found.parts[reference]) if reference else None
        if ways is None:
            raise spice.Problem(tr("“{name}” is no switch of this drawing; it has: {names}.", name=name, names=", ".join(out.switches)) if out.switches
                                else tr("“{name}” is no switch of this drawing.", name=name))
        if str(how).lower() not in ways:
            raise spice.Problem(tr("{switch} can stand: {ways}; not “{how}”.", switch=reference, ways=", ".join(ways), how=how))
        out.switches[reference] = str(how).lower()
    for reference, info in sorted(found.parts.items(), key=lambda one: nets.natural(one[0])):
        if reference.startswith("#"):
            continue
        if not info.fitted:
            out.left_out.append((reference, tr("it is marked as not fitted")))
            continue
        placed = info.placed[0][1] if info.placed else None
        if placed is not None and not info.placed[0][0].says(placed, "in_simulation") or info.fields.get("Sim.Enable") == "0":
            out.left_out.append((reference, tr("it is marked as not for the simulation")))
            continue
        part = _part_of(info, shelf)
        try:
            words = _own_words(info)
            if words is not None:
                part = None  # (its own words count, not what the library says of a part of this name)
            else:
                words = _switch(info, out.switches[reference]) if reference in out.switches else _looked_up(info, part) or _by_letter(info)
            if words is None:
                raise spice.Problem(_why(info, part))
            letter, pins, text, card = words
            if text.startswith("FISSION_74HC"):  # (only the gates that something hangs on)
                from .parts import behaviour

                ends = {number: found.pads.get((reference, number)) for number in pins}
                used = {int(number) for number, net in ends.items() if net and len(found.nets.get(net, ())) > 1}
                pruned = behaviour.gates(text[len("FISSION_74HC"):], used)
                text, card = pruned["model"], pruned["card"]
            if letter in "RCL":
                text = _amount(text)
        except spice.Problem as problem:
            out.left_out.append((reference, str(problem)))
            continue
        ends = []
        for number in pins:
            net = found.pads.get((reference, number))
            if net is None or net not in out.node:
                net = "open %s %s" % (reference, number)  # no-tr
                out.node[net] = _safe("open_%s_%s" % (reference, number), used)
            ends.append(out.node[net])
        name = re.sub(r"\s", "_", reference if reference[0].upper() == letter else letter + "_" + reference)
        out.placed[reference] = Placed(name, letter, list(pins), [found.pads.get((reference, number)) or "" for number in pins], info, part, text if letter not in "RCLVI" else "")
        if letter == "M" and len(ends) == 3:
            ends.append(ends[2])
        if letter == "V":
            sourced.update(end for end in ends)
        if card:
            cards[card] = True
            if says(card):
                told.setdefault(says(card), []).append(reference)
        lines.append(" ".join([name, *ends, text]))
    wanted = dict(supplies or {})
    for name in names:
        if name in wanted or name.strip("/") in wanted or out.node[name] == "0" or out.node[name] in sourced:
            continue
        value = volts(name)
        if value is not None:
            wanted[name] = value
            out.notes.append(tr("{net} is supplied with {voltage} V, as its name says.", net=name.strip("/"), voltage="%g" % value))
    count = 0
    for name, words in wanted.items():
        net = name if name in out.node else next((one for one in names if one.strip("/").lower() == name.strip("/").lower()), None)
        if net is None:
            raise spice.Problem(tr("There is no net called “{name}” to supply.", name=name))
        if words is None:
            continue
        count += 1
        words = "DC %.12g" % words if isinstance(words, (int, float)) else str(words)
        out.supplies[net] = words
        lines.append("Vsupply%d %s 0 %s" % (count, out.node[net], words))
    out.text = "\n".join(lines + ([extra] if extra else [])) + "\n"
    out.models = "\n".join(cards)
    out.notes += [tr("The model of {parts}: {remark}", parts=", ".join(who), remark=words) for words, who in told.items()]
    out.notes += [tr("{switch} is {state}.", switch=one, state=stands(found.parts[one], how)) for one, how in out.switches.items() if one in out.placed]
    out.notes += [tr("{part} takes no part: {reason}.", part=part, reason=reason) for part, reason in out.left_out]
    return out


def simulate(design, analysis="op", supplies=None, ground=None, extra="", stopped=None, switched=None):
    """(Deck, Result) with the result's curves under the nets' own names: "V(GND)" is 0, "V(+5V)", "I(R1)" at rest.
    `analysis`: as in SPICE: "op", "tran 10u 5m", "ac dec 20 10 1meg", "dc Vsupply1 0 5 0.1". `stopped()`: asked now and then;
    True ends it with what there is so far."""
    made = deck(design, supplies, ground, extra, switched)
    return made, work_out(made, analysis, stopped)


def work_out(made, analysis="op", stopped=None):
    """The Result of a Deck. It no longer looks at the design: it can run in a thread of its own."""
    circuit = made.circuit()
    kind, *words = spice.words_of(analysis.strip().lstrip("."))
    if kind.lower() not in spice.KNOWN_DIRECTIVES:
        raise spice.Problem(tr("“{kind}” is no analysis: op, tran, ac or dc.", kind=kind))
    if kind.lower() == "ac" and not any(getattr(getattr(part, "signal", None), "ac", 0) for part in circuit.parts):
        raise spice.Problem(tr("For an AC sweep one supply needs a small-signal part, such as {“IN”: “DC 0 AC 1”}."))
    if kind.lower() == "tran":  # (what swings by itself starts as the real one does when the supply comes on)
        from . import spice_swing

        for one in spice_swing.swings(made):
            if one.begin:
                circuit.starts.setdefault(circuit.node(made.node[one.begin]), 0.0)
    result = spice.run(circuit, kind.lower(), words, stopped)
    if result.axis and result.axis != "frequency":  # (the currents that at rest stand beside the voltages)
        for part in circuit.parts:
            ends = result.ends.get(part.name)
            if ends and isinstance(part, (spice.Resistor, spice.Diode)):
                result.values["%s#i" % part.name.lower()] = list(ends[0][1])
            elif ends and isinstance(part, spice.Transistor):
                result.values.update({"%s#ic" % part.name.lower(): list(ends[0][1]), "%s#ib" % part.name.lower(): list(ends[1][1])})
            elif ends and isinstance(part, spice.Mosfet):
                result.values["%s#id" % part.name.lower()] = list(ends[0][1])
    elif result.axis:
        for part in circuit.parts:
            if isinstance(part, spice.Resistor) and "." not in part.name:
                ends = [_curve(circuit, result, node) for node in part.nodes]
                result.values["%s#i" % part.name.lower()] = [(a - b) / part.ohms for a, b in zip(*ends)]
    called = {node.lower(): net for net, node in made.node.items() if not net.startswith("open ")}
    count = len(result.x) if result.axis else 1
    curves = {"V(%s)" % net.strip("/"): [0.0] * count for net, node in made.node.items() if node == "0" and not net.startswith("open ")}
    for name, curve in result.values.items():
        found = re.match(r"v\((.*)\)$", name)
        if found:
            if found.group(1) in called:
                curves["V(%s)" % called[found.group(1)].strip("/")] = curve
        elif "." not in name:
            part = circuit.part(re.split(r"[#(]", name)[1].rstrip(")") if name.startswith("i(") else name.split("#")[0])
            what = name.split("#")[1] if "#" in name else "i"
            shown = part.name.partition("_")[2] if re.match(r"[A-Z]_[A-Z]+\d", part.name) else part.name
            curves["%s(%s)" % (what.capitalize(), shown)] = curve
    result.values = curves
    return result


def _curve(circuit, result, node):
    name = next((name for name, index in circuit.names.items() if index == node), None)
    return result.values["v(%s)" % name] if name is not None else [0.0] * len(result.x)
