# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a person asks of a simulation, as it is kept in the design (Design.simulation), and the words the solver wants for it.

    setup = of(design)                      the kept settings, complete; what swings by itself (a 555 that blinks) starts over time
    design.simulation = kept(design, setup) what differs from the usual ones: the rest goes on following the drawing
    ready = prepare(design, setup)          Prepared: the deck and the analysis (looks at the design: quick)
    result = ready.work_out(stopped)        the solver (does not look at the design: can run in a thread of its own)

A setup: {"kind": "op" / "tran" / "ac" / "dc", "tran": {"stop": "5m", "step": ""}, "ac": {"from", "to", "points", "net"},
"dc": {"net", "from", "to", "step"}, "ground": "", "supplies": {net: source or None}, "probes": ["V(OUT)", "I(R1)", "P(V(OUT))"],
"switches": {"SW1": "closed", "SW2": "3"}} (spice_design.switch_ways: how a switch can stand).
Numbers are texts as people write them ("4.7k", "10u", "5 ms"). A source: {"kind": "dc", "v": "5"}, {"kind": "sine", "middle", "height",
"rate"}, {"kind": "square", "low", "high", "rate", "share"} (share: percent of the time it is high), {"kind": "words", "words": "PWL(0 0 1m 5)"}.
A net whose name tells a voltage has its supply without being asked; None in `supplies` takes it away."""

import cmath
import copy
import math
import re
from dataclasses import dataclass, field

from . import netlist, spice, spice_design, spice_swing
from ..i18n import tfmt, tr

KINDS = {"op": tr("At rest"), "tran": tr("Over time"), "ac": tr("Over frequency"), "dc": tr("Sweep of a supply")}
SOURCES = {"dc": tr("Steady", about="a source of voltage"), "sine": tr("Sine", about="a source of voltage"), "square": tr("Square", about="a source of voltage"),
           "words": tr("SPICE text")}
START = {
    "kind": "op",
    "tran": {"stop": "5 ms", "step": ""},
    "ac": {"from": "10 Hz", "to": "1 MHz", "points": "20", "net": ""},
    "dc": {"net": "", "from": "0", "to": "5", "step": "0.1"},
    "ground": "",
    "supplies": {},
    "probes": [],
    "switches": {},
}
FIRST = {
    "dc": {"kind": "dc", "v": "5"},
    "sine": {"kind": "sine", "middle": "0", "height": "1", "rate": "1k"},
    "square": {"kind": "square", "low": "0", "high": "5", "rate": "1k", "share": "50"},
    "words": {"kind": "words", "words": "PWL(0 0 1m 5)"},
}
WORDS = {  # what the fields are called in front of a person
    "v": (tr("Voltage"), "V"), "middle": (tr("Middle", about="of a wave: its mean voltage"), "V"), "height": (tr("Height above it", about="of a wave, above its middle"), "V"),
    "rate": (tr("Frequency"), "Hz"), "low": (tr("Low", about="the lower voltage of a square wave"), "V"),
    "high": (tr("High", about="the upper voltage of a square wave"), "V"), "share": (tr("Time high", about="the part of the time a square wave is high"), "%"), "words": ("SPICE", ""),
}
MOST_PROBES = 8


def usual(design):
    """The settings of a design nobody has set anything for: at rest; over time, some periods long, where a part swings by itself."""
    made = copy.deepcopy(START)
    said = design.simulation or {}
    try:
        deck = spice_design.deck(design, ground=said.get("ground") or None)
        found = spice_swing.swings(deck, [net for net in deck.node if net.strip("/") in {one.strip("/") for one in said.get("supplies") or ()}])
    except spice.Problem:  # (no 0 V yet: Simulate says so)
        found = []
    if found:
        made["kind"] = "tran"
        made["tran"]["stop"] = words(spice_swing.length(found), "s")
    return made


def kept(design, setup):
    """What of a setup is worth keeping: where it is not the usual one."""
    plain, out = usual(design), {}
    for key, value in setup.items():
        if isinstance(value, dict) and isinstance(plain.get(key), dict) and key not in ("supplies", "switches"):
            value = {name: one for name, one in value.items() if one != plain[key].get(name)}
        if value != plain.get(key) and value != {}:
            out[key] = copy.deepcopy(value)
    return out


def of(design):
    """The design's settings, with the usual ones where it says nothing."""
    made = usual(design)
    for key, value in (design.simulation or {}).items():
        if isinstance(value, dict) and isinstance(made.get(key), dict) and key != "supplies":
            made[key].update(value)
        else:
            made[key] = copy.deepcopy(value)
    return made


_UNIT = re.compile(r"(?<=[\dtgkmunpfµμ])\s*(s|sec|v|a|hz|ohm|Ω|%)$", re.I)


def number(text, what=tr("The number"), rate=False):
    """The value of "5 ms", "4.7k", "1MHz"; a Problem that names the field when it is none. `rate`: a frequency, where M is mega (in SPICE
    it is milli, as in 5m)."""
    words = str(text).strip()
    if re.search(r"\d\s*M(Hz)?$" if rate else r"\d\s*MHz$", words):
        words = re.sub(r"\s*M(Hz)?$", "MEG", words)
    words = re.sub(r"\s+", "", _UNIT.sub("", words))
    value = spice.number(words)
    if value is None:
        if spice.doubtful(words):
            raise spice.Problem(tfmt("{what}: {error}", what=what, error=spice.doubtful(words)))
        raise spice.Problem(tr("{what} is no number: “{typed}”. Write it like 5, 10u, 4.7k.", what=what, typed=text))
    return value


def source_words(source):
    """The solver's words for a source; None for none."""
    if source is None:
        return None
    if isinstance(source, (int, float)):
        return "DC %.12g" % source
    if isinstance(source, str):
        return source
    kind = source.get("kind", "dc")
    get = {**FIRST.get(kind, {}), **source}
    if kind == "dc":
        return "DC %.12g" % number(get["v"], tr("The voltage"))
    if kind == "words":
        if not get["words"].strip():
            raise spice.Problem(tr("The source has no SPICE text yet."))
        return get["words"].strip()
    rate = number(get["rate"], tr("The frequency"), True)
    if rate <= 0:
        raise spice.Problem(tr("A frequency must be above 0."))
    if kind == "sine":
        middle, height = number(get["middle"], tr("The middle")), number(get["height"], tr("The height"))
        return "DC %.12g SIN(%.12g %.12g %.12g)" % (middle, middle, height, rate)
    if kind == "square":
        low, high, share = number(get["low"], tr("Low", about="the lower voltage of a square wave")), number(get["high"], tr("High", about="the upper voltage of a square wave")), number(get["share"], tr("The time high"))
        if not 0 < share < 100:
            raise spice.Problem(tr("The time high lies between 0 and 100 %."))
        period = 1 / rate
        edge = period / 1000
        return "PULSE(%.12g %.12g 0 %.6g %.6g %.12g %.12g)" % (low, high, edge, edge, max(period * share / 100 - edge, edge), period)
    raise spice.Problem(tr("A source of the kind “{kind}” is not known.", kind=kind))


def source_text(source):
    """The source in a few words for a list: "5 V", "sine 1 kHz", ..."""
    if source is None:
        return "none"
    kind = source.get("kind", "dc")
    get = {**FIRST.get(kind, {}), **source}
    if kind == "dc":
        return "%s V" % str(get["v"]).rstrip(" Vv")
    if kind in ("sine", "square"):
        try:
            rate = words(number(get["rate"], "", True), "Hz")
        except spice.Problem:
            rate = str(get["rate"])
        return tfmt("{kind}, {rate}", kind=SOURCES[kind].lower(), rate=rate)
    return get["words"]


def supplies(design, setup=None, nets=None):
    """{net: source} as they count: by the nets' names, and as the person said (None: taken away)."""
    setup = setup or of(design)
    names = list((nets or netlist.build(design.schematic)).nets)
    found = {}
    for name in names:
        value = spice_design.volts(name)
        if value is not None:
            found[name] = {"kind": "dc", "v": "%g" % value}
    for name, source in setup["supplies"].items():
        there = next((one for one in names if one.strip("/").lower() == name.strip("/").lower()), None)
        if there is not None:
            found[there] = source
    return found


@dataclass
class Prepared:
    """`deck`: spice_design.Deck; `analysis`: the solver's words; `setup`: what was asked; `lost`: supplies whose net is gone."""

    deck: object
    analysis: str
    setup: dict
    lost: list = field(default_factory=list)

    def work_out(self, stopped=None):
        return spice_design.work_out(self.deck, self.analysis, stopped)


def _net_of(nets, name, what):
    found = next((one for one in nets if one.strip("/").lower() == (name or "").strip("/").lower()), None)
    if found is None:
        raise spice.Problem(what if not name else tr("There is no net called “{name}”.", name=name))
    return found


def prepare(design, setup=None):
    """The Prepared of a design; a spice.Problem says what is missing."""
    setup = setup or of(design)
    found = netlist.build(design.schematic)
    given = supplies(design, setup, found)
    said = {net: source_words(source) for net, source in given.items()}
    kind = setup["kind"]
    swept = None
    if kind == "op":
        analysis = "op"
    elif kind == "tran":
        stop = number(setup["tran"]["stop"], tr("The length"))
        if stop <= 0:
            raise spice.Problem(tr("The length of time must be above 0."))
        step = number(setup["tran"]["step"], tr("The step")) if str(setup["tran"]["step"]).strip() else stop / 200
        analysis = "tran %.12g %.12g" % (step, stop)  # no-tr
    elif kind == "ac":
        net = _net_of(found.nets, setup["ac"]["net"] or next((one for one, words in said.items() if words is not None), ""), tr("Say at which net the signal goes in."))
        said[net] = re.sub(r"\s+AC\s+\S+", "", said.get(net) or "DC 0") + " AC 1"
        low, high = number(setup["ac"]["from"], tr("The lowest frequency"), True), number(setup["ac"]["to"], tr("The highest frequency"), True)
        points = int(number(setup["ac"]["points"], tr("The number of points")))
        analysis = "ac dec %d %.12g %.12g" % (points, low, high)  # no-tr
    elif kind == "dc":
        swept = _net_of(found.nets, setup["dc"]["net"] or next((one for one, words in said.items() if words is not None), ""), tr("Say which net's supply is swept."))
        said[swept] = said.get(swept) or "DC 0"
        low, high = number(setup["dc"]["from"], tr("The start")), number(setup["dc"]["to"], tr("The end"))
        step = number(setup["dc"]["step"], tr("The step")) if str(setup["dc"]["step"]).strip() else (high - low) / 100
    else:
        raise spice.Problem(tr("“{kind}” is no kind of analysis.", kind=kind))
    deck = spice_design.deck(design, said, setup["ground"] or None)
    zero = next((net for net in deck.supplies if deck.node.get(net) == "0"), None)
    if zero is not None:
        raise spice.Problem(tr("{net} counts as 0 V: it takes no supply.", net=zero.strip("/")))
    if swept is not None:
        analysis = "dc Vsupply%d %.12g %.12g %.12g" % (list(deck.supplies).index(swept) + 1, low, high, step)  # no-tr
    lost = [net for net in setup["supplies"] if all(one.strip("/").lower() != net.strip("/").lower() for one in found.nets)]
    return Prepared(deck, analysis, setup, lost)


def _plain(net):
    """A net a person named (not Net-(R1-Pad1))."""
    return not re.match(r"/?(Net-\(|unconnected-|N\$)", net) and not net.startswith("open ")


def probes(setup, result, deck):
    """The curves to show: the chosen ones that there are, else the nets with a name, else the first ones."""
    have = [name for name in setup["probes"] if name in result.values or _inner(name) in result.values]
    if have:
        return have
    volts = [name for name in result.values if name.startswith("V(") and name != "V(%s)" % deck.ground.strip("/")]
    named = [name for name in volts if _plain(name[2:-1])]
    return (named or volts)[:MOST_PROBES]


def _inner(name):
    """ "V(OUT)" of "P(V(OUT))" (its phase)."""
    found = re.fullmatch(r"P\((.*)\)", name)
    return found.group(1) if found else name


def curve(result, name):
    """(unit, [numbers]) of a curve as it is drawn: over the frequency a net's in decibels ("dB") and P(...) its phase in degrees."""
    values = result.values.get(name)
    if values is None and _inner(name) != name:
        values = result.values[_inner(name)]
        turned, last = [], None
        for value in values:
            angle = math.degrees(cmath.phase(value))
            while last is not None and angle - last > 180:
                angle -= 360
            while last is not None and angle - last < -180:
                angle += 360
            turned.append(angle)
            last = angle
        return "°", turned
    if result.axis == "frequency":
        return "dB", [20 * math.log10(max(abs(value), 1e-12)) for value in values]
    return ("V" if name.startswith("V(") else "A"), list(values)


def words(value, unit=""):
    """1234.5 V as "1.23 kV": three figures and a letter."""
    if unit in ("dB", "°"):
        return "%.4g %s" % (value, unit)
    if value == 0 or not math.isfinite(value) or abs(value) < 1e-16:
        return ("0 %s" % unit).strip()
    power = max(-15, min(12, 3 * math.floor(math.log10(abs(value)) / 3 + 1e-12)))
    shown = "%.3g" % (value / 10.0**power)
    if shown.lstrip("-") == "1e+03":
        power, shown = power + 3, "-1" if value < 0 else "1"
    letter = {-15: "f", -12: "p", -9: "n", -6: "µ", -3: "m", 0: "", 3: "k", 6: "M", 9: "G", 12: "T"}[power]
    return ("%s %s%s" % (shown, letter, unit)).strip()


def table(result, names=None):
    """The result as text with tabs between (for a file or the clipboard)."""
    names = list(names or result.values)
    first = {"time": "Time (s)", "frequency": "Frequency (Hz)", "": "Name"}.get(result.axis, "Voltage (V)")  # no-tr: numbers for other programs
    if not result.axis:
        return "\n".join(["Name\tValue"] + ["%s\t%.9g" % (name, result.values[name][0]) for name in names]) + "\n"
    curves = [curve(result, name) for name in names]
    lines = ["\t".join([first] + ["%s (%s)" % (name, unit) for name, (unit, _values) in zip(names, curves)])]
    for index, x in enumerate(result.x):
        lines.append("\t".join(["%.9g" % x] + ["%.9g" % values[index] for _unit, values in curves]))
    return "\n".join(lines) + "\n"
