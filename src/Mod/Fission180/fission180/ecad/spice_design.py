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

_VOLTS = re.compile(r"([+-]?)(\d+)(?:[.V](\d+))?V?$", re.I)
_GROUNDS = ("GND", "0", "GNDA", "AGND", "GNDD", "DGND", "PGND", "GNDPWR", "VSS", "EARTH")
_KINDS = {"R": "R", "C": "C", "L": "L", "D": "D", "NPN": "Q", "PNP": "Q", "NMOS": "M", "PMOS": "M", "NJFET": "J", "PJFET": "J", "V": "V", "I": "I", "SUBCKT": "X"}


@dataclass
class Deck:
    """`text`: the deck. `node`: {net name: node}. `left_out`: [(reference, why)]. `supplies`: {net: its source's words}."""

    text: str = ""
    models: str = ""
    node: dict = field(default_factory=dict)
    left_out: list = field(default_factory=list)
    supplies: dict = field(default_factory=dict)
    ground: str = ""
    notes: list = field(default_factory=list)

    def circuit(self):
        circuit = spice.parse(self.text, models=self.models)
        circuit.notes += self.notes
        return circuit

    def findings(self):
        return [Finding("simulation_part_left_out", "warning", "%s takes no part in the simulation: %s" % one) for one in self.left_out]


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
        raise spice.Problem("its own line of SPICE text is not used yet")
    letter = _KINDS.get(device)
    if letter is None:
        raise spice.Problem("the kind “%s” is not known" % device)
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
    card = ".model %s %s(%s)" % (model, {"NJFET": "NJF", "PJFET": "PJF"}.get(device, device), " ".join("%s=%s" % pair for pair in given.items()))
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
        raise spice.Problem("a source of the kind “%s” is not worked out here" % kind)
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
        raise spice.Problem("its value “%s” is no number" % text)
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


def _looked_up(info, shelf):
    """The library's words for a part: (device, pins, words, card), or None."""
    part = None
    for key in (info.fields.get("MPN"), (info.symbol, info.footprint, info.value), (info.symbol, info.value), info.value):
        if key and key in shelf:
            part = shelf[key]
            break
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


def _by_letter(info):
    """R7 with the value 4k7 is a resistor, whoever drew its symbol."""
    letter = re.match(r"[A-Za-z]*", info.reference).group(0).upper()
    pins = [number for number, _name, _kind in info.pins]
    if letter in ("R", "C", "L") and len(pins) == 2:
        return letter, pins, info.value, ""
    if letter == "D" and len(pins) == 2:
        names = {name.upper(): number for number, name, _kind in info.pins}
        if "A" in names and "K" in names:
            raise spice.Problem("no model is known for “%s”" % info.value)
    return None


def deck(design, supplies=None, ground=None, extra=""):
    """The Deck of a design. `ground`: the net that counts as 0 V (GND where there is one). `extra`: further lines of SPICE
    text; nets are called there as in Deck.node."""
    found = nets.build(design.schematic)
    out = Deck()
    names = list(found.nets)
    ground = ground or next((name for wanted in _GROUNDS for name in names if name.strip("/").upper() == wanted), "")
    if ground not in names:
        raise spice.Problem("The simulation needs a net that counts as 0 V: add a GND symbol, or say which net it is.")
    out.ground = ground
    used = set()
    for name in names:
        same = name == ground or (ground.strip("/").upper() in _GROUNDS and name.strip("/").upper() in ("0", "GND"))
        out.node[name] = "0" if same else _safe(name, used)
    shelf = _library_parts(design)
    lines, cards, sourced, told = [], {}, set(), {}
    for reference, info in sorted(found.parts.items(), key=lambda one: nets.natural(one[0])):
        if reference.startswith("#"):
            continue
        if not info.fitted:
            out.left_out.append((reference, "it is marked as not fitted"))
            continue
        placed = info.placed[0][1] if info.placed else None
        if placed is not None and not placed.in_simulation or info.fields.get("Sim.Enable") == "0":
            out.left_out.append((reference, "it is marked as not for the simulation"))
            continue
        try:
            words = _own_words(info) or _looked_up(info, shelf) or _by_letter(info)
            if words is None and re.match(r"(J|P|X|TP|H|MH|FID|CN|CON)\d", reference) and "crystal" not in info.symbol.lower():
                raise spice.Problem("a connector or test point does nothing by itself; supply its nets")
            if words is None:
                raise spice.Problem("nothing is known of how “%s” behaves" % (info.value or info.symbol))
            letter, pins, text, card = words
            if letter in "RCL":
                text = _amount(text)
        except spice.Problem as problem:
            out.left_out.append((reference, str(problem)))
            continue
        ends = []
        for number in pins:
            net = found.pads.get((reference, number))
            if net is None or net not in out.node:
                net = "open %s %s" % (reference, number)
                out.node[net] = _safe("open_%s_%s" % (reference, number), used)
            ends.append(out.node[net])
        name = reference if reference[0].upper() == letter else letter + "_" + reference
        if letter == "M" and len(ends) == 3:
            ends.append(ends[2])
        if letter == "V":
            sourced.update(end for end in ends)
        if card:
            cards[card] = True
            if says(card):
                told.setdefault(card, []).append(reference)
        lines.append(" ".join([re.sub(r"\s", "_", name), *ends, text]))
    wanted = dict(supplies or {})
    for name in names:
        if name in wanted or name.strip("/") in wanted or out.node[name] == "0" or out.node[name] in sourced:
            continue
        value = volts(name)
        if value is not None:
            wanted[name] = value
            out.notes.append("%s is supplied with %g V, as its name says." % (name.strip("/"), value))
    count = 0
    for name, words in wanted.items():
        net = name if name in out.node else next((one for one in names if one.strip("/").lower() == name.strip("/").lower()), None)
        if net is None:
            raise spice.Problem("There is no net called “%s” to supply." % name)
        if words is None:
            continue
        count += 1
        words = "DC %.12g" % words if isinstance(words, (int, float)) else str(words)
        out.supplies[net] = words
        lines.append("Vsupply%d %s 0 %s" % (count, out.node[net], words))
    out.text = "\n".join(lines + ([extra] if extra else [])) + "\n"
    out.models = "\n".join(cards)
    out.notes += ["The model of %s: %s" % (", ".join(who), says(card)) for card, who in told.items()]
    out.notes += ["%s takes no part: %s." % one for one in out.left_out]
    return out


def simulate(design, analysis="op", supplies=None, ground=None, extra="", stopped=None):
    """(Deck, Result) with the result's curves under the nets' own names: "V(GND)" is 0, "V(+5V)", "I(R1)" at rest.
    `analysis`: as in SPICE: "op", "tran 10u 5m", "ac dec 20 10 1meg", "dc Vsupply1 0 5 0.1". `stopped()`: asked now and then;
    True ends it with what there is so far."""
    made = deck(design, supplies, ground, extra)
    return made, work_out(made, analysis, stopped)


def work_out(made, analysis="op", stopped=None):
    """The Result of a Deck. It no longer looks at the design: it can run in a thread of its own."""
    circuit = made.circuit()
    kind, *words = spice.words_of(analysis.strip().lstrip("."))
    if kind.lower() not in spice.KNOWN_DIRECTIVES:
        raise spice.Problem("“%s” is no analysis: op, tran, ac or dc." % kind)
    if kind.lower() == "ac" and not any(getattr(getattr(part, "signal", None), "ac", 0) for part in circuit.parts):
        raise spice.Problem("For an AC sweep one supply needs a small-signal part, such as {“IN”: “DC 0 AC 1”}.")
    result = spice.run(circuit, kind.lower(), words, stopped)
    if result.axis:  # (the currents through the resistors, which the solver itself does not need)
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
