# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does my circuit work? What a simulation says of each part against its limits, in plain sentences.

    said = verdict(design, deck, result)        a Verdict
    said.head                                   "1 part gets more than it stands." / "Nothing exceeds a limit that is known."
    said.lines                                  [Line], what matters most first

The limits: the part's own value and fields first ("10u/16V", a field "Power": "0.5 W"), then parts/limits.py, where every number names
its data sheet. A part without a known limit is named, and so is each that took no part in the simulation, with what the rule check (ERC)
finds about it in the drawing as it is now. The verdict never says that a circuit works.

What lasts: over time a current or a power counts as the highest mean over 20 ms (all of a shorter run): that long a small part needs to get
warm, and 50 Hz has one whole wave in it. Where a limit "for a moment" is known, the peak is held against that. A voltage counts by its peak."""

import functools
import math
import re
from dataclasses import dataclass, field

from . import spice_swing, spice_told
from .parts import limits
from ..i18n import tfmt, tjoin, tr, trn

LASTS = 0.02  # s
MARGIN = 1.01  # (the last digits of a calculation are no reason to complain)
_GIVEN = {*limits.SIZES.values(), *limits.MELF.values(), *limits.LEADS.values()}  # (0.125 W is said as it stands, not 0.12)
_POLAR = re.compile(r"(C_?Polari[sz]ed|CP)(_|$)", re.I)
DARK = 1e-4  # A: below, an LED counts as dark
STEADY = 30  # Hz: what is switched faster looks steady to the eye
E12 = (1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2)
_CHIP_OUT = ("output", "tri_state", "open_collector", "open_emitter", "bidirectional")
_VOLTS = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(k?)V(?:DC)?(?![\w.])", re.I)
_WATTS = re.compile(r"(?<![\w.])(?:(\d+)/(\d+)|(\d+(?:\.\d+)?))\s*(m?)W(?!\w)", re.I)
_AMPS = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*([mu]?)A(?!\w)", re.I)


@dataclass
class Line:
    """`level`: "over" (more than it stands), "look" (it will not do what it is for, or this run cannot show it), "seen" (what it does: it
    blinks), "left" (took no part), "unknown" (no limit is known). `references`: the parts it is about. `findings`: what the rule check found
    about it. `brief`: the text for a list in a window (without the findings' own words, which stand below it there). `offer`: the settings of
    the run that shows it, {"kind": "tran", "stop": "3 s"}, for a click. `idle`: nothing to simulate and nothing to do about it."""

    level: str
    text: str
    references: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    brief: str = ""
    offer: dict = field(default_factory=dict)
    idle: bool = False


@dataclass
class Verdict:
    head: str = ""
    lines: list = field(default_factory=list)

    def of(self, level):
        return [line for line in self.lines if line.level == level]

    def told(self):
        """For the AI tools: {"verdict": head, "over": [...], ...}."""
        out = {"verdict": self.head}
        for level, name in (("over", "over_limit"), ("look", "look_at"), ("seen", "seen"), ("left", "not_simulated"), ("unknown", "no_limit_known")):
            texts = [line.text for line in self.of(level)]
            if texts:
                out[name] = texts
        return out


# ------------------------------------------------------------------------------------------------- words
def amps(value):
    return _short(value, "A")


def volts(value):
    return _short(value, "V")


def watts(value):
    return "%.*g W" % (3 if value in _GIVEN else 2, value) if value >= 0.01 else _short(value, "W")


def _short(value, unit):
    from .sim_setup import words

    value = float("%.2g" % value) if abs(value) < 1e3 else value
    if unit == "A" and abs(value) < 1e-6:  # (what leaks through an open contact is no current to a person)
        return "0 mA"
    return words(value, unit) if abs(value) >= 1e-9 else "0 " + unit


def how_often(period):
    """ "1.4 times a second", "once every 3.2 s"."""
    rate = 1 / period
    if rate < 0.95:
        return tr("once every {time} s", time="%.2g" % period if period < 99.5 else "%.0f" % period)
    if rate < 1.05:
        return tr("once a second")
    return tr("{number} times a second", number=("%.2g" % rate if rate < 9.95 else "{:,.0f}".format(float("%.2g" % rate)).replace(",", " ")))


def _and(names):
    return tr("{names} and {last}", names=", ".join(names[:-1]), last=names[-1]) if len(names) > 1 else names[0]


def _sentences(*texts):
    """Those of the sentences that there are, one after the other."""
    return tjoin(" ", [text for text in texts if text])


def _ohms(value):
    return "%.3g %s" % ((value / 1e6, "Mohm") if value >= 1e6 else (value / 1e3, "kohm") if value >= 1e3 else (value, "ohm"))


def e12(ohms):
    """The next resistor that can be bought, upwards."""
    if ohms <= 0:
        return 1.0
    ten = 10 ** math.floor(math.log10(ohms) + 1e-9)
    return next((one * ten for one in E12 if one * ten >= ohms * 0.99), 10 * ten)


# ------------------------------------------------------------------------------------------------- what was measured
class _Curves:
    """What the ends of one part did."""

    def __init__(self, result, placed):
        rows = result.ends.get(placed.name) or []
        self.x = result.x if result.axis == "time" else None
        self.pins = {}
        for number, row in zip(placed.pins, rows):
            self.pins.setdefault(number, row)
        self.rows, self.placed = rows, placed

    def volt(self, a, b):
        """Volts of pin a over pin b."""
        return [one - two for one, two in zip(self.pins[a][0], self.pins[b][0])]

    def amp(self, pin):
        return self.pins[pin][1]

    def heat(self):
        """What the part as a whole turns into heat (what a capacitor in it takes and gives back is in it too)."""
        out = [0.0] * len(self.rows[0][0])
        for volt, amp in self.rows:
            for n, (v, i) in enumerate(zip(volt, amp)):
                out[n] += v * i
        return out

    def lasting(self, curve):
        """The highest mean over LASTS of a curve over time, else its highest value."""
        if not curve:
            return 0.0
        if self.x is None or len(curve) < 2:
            return max(curve)
        x, whole = self.x, [0.0]
        for n in range(1, len(x)):
            whole.append(whole[-1] + (curve[n] + curve[n - 1]) / 2 * (x[n] - x[n - 1]))
        if x[-1] - x[0] <= LASTS:
            return whole[-1] / (x[-1] - x[0])
        best, early = -math.inf, 0
        for late in range(1, len(x)):
            if x[late] - x[0] < LASTS:
                continue
            while early + 1 < late and x[late] - x[early + 1] >= LASTS:
                early += 1
            best = max(best, (whole[late] - whole[early]) / (x[late] - x[early]))
        return best


def _named(info, words, *names, value=True):
    """A limit from the part's own fields, else its value ("10u/16V"): the first of `names` that is a field with such a number in it."""
    for name in names:
        for own, text in info.fields.items():
            if own.lower().replace("_", " ") == name:
                found = words.search(text) or re.fullmatch(r"\s*(\d+(?:\.\d+)?)()\s*", text)
                if found:
                    return found
    if not value:
        return None
    return words.search(re.sub(r"^\s*\S+", lambda first: first.group(0) if "/" in first.group(0) else "", info.value, count=1))


def own_volts(info, *names):
    """`names`: the only fields that count, for a part whose value or field "Voltage" speaks of something else (a diode)."""
    found = _named(info, _VOLTS, *names, value=False) if names else _named(info, _VOLTS, "voltage", "voltage rating", "rated voltage", "max voltage")  # no-tr: names of fields
    return float(found.group(1)) * (1e3 if found.group(2) else 1) if found else None


def own_amps(info):
    found = _named(info, _AMPS, "current", "current rating", "rated current", "max current")  # no-tr: names of fields
    return float(found.group(1)) * {"m": 1e-3, "u": 1e-6, "": 1}[found.group(2).lower()] if found else None


def own_watts(info):
    found = _named(info, _WATTS, "power", "power rating", "wattage", "rated power")  # no-tr: names of fields
    if not found:
        return None
    if found.re is not _WATTS:
        return float(found.group(1))
    value = float(found.group(1)) / float(found.group(2)) if found.group(1) else float(found.group(3))
    return value * (1e-3 if found.group(4) else 1)


# ------------------------------------------------------------------------------------------------- the judge
class _Judge:
    def __init__(self, design, deck, result):
        self.design, self.deck, self.result = design, deck, result
        self.lines, self.blank = [], {}
        self.checked = 0
        self.swings = spice_swing.swings(deck)
        self.over_time = result.axis == "time"
        self.hidden, self.blinks = [], []  # LEDs of which this run cannot tell what they do; LEDs that blink
        self.at_net = {}  # {net: [(reference, pin)]} of what is in the deck
        for reference, one in deck.placed.items():
            for number, net in zip(one.pins, one.nets):
                if net and (reference, number) not in self.at_net.setdefault(net, []):
                    self.at_net[net].append((reference, number))

    def say(self, level, text, *references):
        self.lines.append(Line(level, text, list(references)))

    def unknown(self, reference, what):
        """`what`: "limits", "heat", ... (_no_limit says it)."""
        self.blank.setdefault(what, []).append(reference)

    def run(self):
        for reference, placed in self.deck.placed.items():
            curves = _Curves(self.result, placed)
            if not curves.rows or not curves.rows[0][0]:
                continue
            known = self.limits(placed)
            kind = self.kind(placed)
            try:
                getattr(self, kind)(reference, placed, curves, known)
            except (KeyError, IndexError):  # (a model of the person's own with other ends)
                self.unknown(reference, "limits")
        self.sounds()
        self.swinging()
        return self

    @staticmethod
    def limits(placed):
        info, part = placed.info, placed.part
        names = [placed.model, info.fields.get("MPN"), part.fields.get("MPN") if part else None, part.name if part else None, info.value]
        return limits.of(*[name for name in names if name]) if part or placed.letter in "DQMJ" else None

    @staticmethod
    def kind(placed):
        if placed.model.startswith("FISSION_CONTACT"):
            return "switch"
        if placed.letter != "X":
            return {"R": "resistor", "C": "capacitor", "L": "coil", "D": "diode", "Q": "bipolar", "M": "mosfet", "J": "mosfet"}.get(placed.letter, "source")
        kinds = {kind for _number, _name, kind in placed.info.pins}
        if "power_out" in kinds and "power_in" in kinds:
            return "regulator"
        return "shunt" if placed.model == "FISSION_TL431" else "chip"

    # -- each kind
    def source(self, reference, placed, curves, known):
        pass

    def resistor(self, reference, placed, curves, _known):
        heat = curves.lasting(curves.heat())
        limit = own_watts(placed.info) or limits.resistor_watts(placed.info.footprint)
        if limit is None:
            self.unknown(reference, "heat")
            return
        self.checked += 1
        if heat > limit * MARGIN:
            size = placed.info.footprint.rpartition(":")[2]
            chip = re.match(r"R_(\d{4})", size)
            if chip and not own_watts(placed.info):
                said = tr("{part}: {measured}, a {size} takes {limit}.", part=reference, measured=watts(heat), size=chip.group(1), limit=watts(limit))
            else:
                said = tr("{part}: {measured}, it takes {limit}.", part=reference, measured=watts(heat), limit=watts(limit))
            bigger = next((name for name, one in sorted(limits.SIZES.items(), key=lambda pair: pair[1]) if one >= heat * 1.3), None)
            help = tr("A larger one ({size}: {limit}) or a larger resistance helps.", size=bigger, limit=watts(limits.SIZES[bigger])) if bigger else tr("A larger resistance or one for more power helps.")
            self.say("over", _sentences(said, help), reference)

    def capacitor(self, reference, placed, curves, _known):
        a, b = placed.pins[:2]
        across = curves.volt(a, b)
        names = {number: name for number, name, _kind in placed.info.pins}
        plus = next((number for number in (a, b) if names.get(number) == "+"), None)
        if plus is None and "1" in (a, b) and _POLAR.match(placed.info.symbol.rpartition(":")[2]):
            plus = "1"  # (KiCad's own: its pins have no names)
        if plus:
            wrong = max(-one if plus == a else one for one in across)
            if wrong > 0.5:
                self.say("over", tr("{part}: its + side is {voltage} below its other side. Turn it round: it stands no voltage the wrong way.", part=reference, voltage=volts(wrong)), reference)
        limit = own_volts(placed.info)
        if limit is None:
            self.unknown(reference, "voltage")
            return
        self.checked += 1
        most = max(map(abs, across))
        if most > limit * MARGIN:
            self.say("over", tr("{part}: {measured} on a {limit} capacitor.", part=reference, measured=volts(most), limit=volts(limit)), reference)

    def coil(self, reference, placed, curves, _known):
        limit = own_amps(placed.info)
        if limit is None:
            self.unknown(reference, "coil")

    def diode(self, reference, placed, curves, known):
        anode, cathode = placed.pins[:2]
        current = [max(one, 0.0) for one in curves.amp(anode)]
        back = max(-one for one in curves.volt(anode, cathode))
        lasting, peak = curves.lasting(current), max(current)
        info = placed.info
        led = "LED" in (placed.model + info.symbol).upper()
        zener = bool(known and known.amps is None and known.watts)
        limit = own_amps(info) or (known.amps if known else None)
        if led:
            self.lamp(reference, current, peak, back)
        if zener:
            heat = curves.lasting(curves.heat())
            self.checked += 1
            if heat > known.watts * MARGIN:
                self.say("over", tr("{part}: {measured}, it takes {limit}. A larger resistor before it helps.", part=reference, measured=watts(heat), limit=watts(known.watts)), reference)
            return
        if limit is None:
            self.unknown(reference, "current")
            return
        self.checked += 1
        if lasting > limit * MARGIN:
            helps = self.led_resistor(reference, placed, lasting, limit) if led else ""
            self.say("over", _sentences(tr("{part}: {measured}, it is made for {limit}.", part=reference, measured=amps(lasting), limit=amps(limit)), helps), reference)
        elif known and known.peak and peak > known.peak * MARGIN:
            self.say("over", tr("{part}: {measured} for a moment, it takes {limit} at most.", part=reference, measured=amps(peak), limit=amps(known.peak)), reference)
        back_limit = own_volts(info, "reverse voltage", "vr", "vrrm") or (known.volts if known else None)  # no-tr: names of fields
        if back_limit and back > back_limit * MARGIN:
            self.say("over", tr("{part}: {measured} the wrong way (from cathode to anode), it stands {limit}.", part=reference, measured=volts(back), limit=volts(back_limit)), reference)

    def lamp(self, reference, current, peak, back):
        """What an LED does for the eye."""
        x = self.result.x
        if self.swings and not self.over_time:
            self.hidden.append(reference)  # (lit or dark here: by chance)
            return
        turns = spice_told.repeats(x, current) if self.over_time and peak >= DARK else {}
        late = [n for n, at in enumerate(x) if at >= x[0] + (x[-1] - x[0]) * 0.3] if self.over_time else []
        top, least = (max(current[n] for n in late), min(current[n] for n in late)) if late else (peak, peak)
        if turns and least < 0.25 * top:
            lit = sum((x[n] - x[n - 1]) * (current[n] + current[n - 1]) / 2 for n in late[1:] if min(current[n], current[n - 1]) > top / 2)
            lasts = sum(x[n] - x[n - 1] for n in late[1:] if min(current[n], current[n - 1]) > top / 2)
            bright = amps(lit / lasts) if lasts else amps(top)
            if turns["frequency"] > STEADY:
                self.say("seen", tr("{part} is switched {often}: the eye sees it lit all the time. {current} while it is on.", part=reference, often=how_often(turns["period"]), current=bright), reference)
            else:
                self.say("seen", tr("{part} blinks: {often}, {current} while it is on.", part=reference, often=how_often(turns["period"]), current=bright), reference)
                self.blinks.append(reference)
        elif self.swings and (x[-1] - x[0] < 2 * self.swings[0].period or (peak >= DARK and least < 0.25 * peak)):
            self.hidden.append(reference)  # (it does something, or would: the run is too short to say what)
        elif peak < DARK:
            why = tr("It is the wrong way round: its cathode is {voltage} above its anode.", voltage=volts(back)) if back > 0.5 else self.why_dark()
            self.say("look", _sentences(tr("{part} stays dark: {current}.", part=reference, current=amps(peak)), why), reference)
        elif self.swings:
            self.say("seen", tr("{part} is lit all the time: {current}.", part=reference, current=amps(top)), reference)

    def swinging(self):
        """What this run cannot show of the parts that swing, and which run does."""
        told = self.hidden or any(line.level == "seen" for line in self.lines)
        short = self.over_time and not told and self.result.x[-1] - self.result.x[0] < 2 * self.swings[0].period if self.swings else False
        if not self.swings or (self.over_time and not self.hidden and not short):
            return
        from .sim_setup import words

        seconds = spice_swing.length(self.swings)
        if self.over_time:
            seconds = max(seconds, spice_swing.length([spice_swing.Swing(period=(self.result.x[-1] - self.result.x[0]) / 2)]))
        parts = list(dict.fromkeys(one for swing in self.swings for one in swing.references))
        if self.hidden:
            does = trn("{parts} switches on and off by itself", "{parts} switch on and off by themselves", len(parts), parts=_and(parts))
        else:
            does = tr("they switch on and off by themselves") if len(parts) > 1 else tr("it switches on and off by itself")
        if len(self.swings) == 1:
            does = tr("{does}, about {often}", does=does, often=how_often(self.swings[0].period))
        # (what cannot be seen, a part of the sentence: "At rest cannot show whether D1 blinks: U1 switches on and off by itself.")
        shows = trn("whether {parts} blinks", "whether {parts} blink", len(self.hidden), parts=_and(self.hidden)) if self.hidden else trn("what {parts} does", "what {parts} do", len(parts), parts=_and(parts))
        if self.over_time:
            text = tr("This run is too short to show {what}: {reason}.", what=shows, reason=does)
        elif not self.result.axis:
            text = tr("At rest cannot show {what}: {reason}.", what=shows, reason=does)
        elif self.result.axis == "frequency":
            text = tr("Over frequency cannot show {what}: {reason}.", what=shows, reason=does)
        else:
            text = tr("A sweep of a supply cannot show {what}: {reason}.", what=shows, reason=does)
        look = tr("Look at it over time: tran {step} {stop}.", step="%g" % (seconds / 200), stop="%g" % seconds)
        self.lines.append(Line("look", _sentences(text, look), self.hidden or parts, brief=_sentences(text, tr("Click here to see it over time ({time}).", time=words(seconds, "s"))),
                               offer={"kind": "tran", "stop": words(seconds, "s")}))  # fmt: skip

    def sounds(self):
        """What swings without an LED to show it: how often, and between which voltages."""
        if not self.over_time or self.blinks or self.hidden or any(line.level == "seen" for line in self.lines):
            return
        for swing in self.swings:
            curve = self.result.values.get("V(%s)" % swing.net.strip("/"))
            turns = spice_told.repeats(self.result.x, curve) if curve else {}
            if turns:
                self.say("seen", trn("{parts} switches on and off {often}, between {low} and {high} at {net}.", "{parts} switch on and off {often}, between {low} and {high} at {net}.",
                         len(swing.references), parts=_and(swing.references), often=how_often(turns["period"]), low=volts(min(curve)), high=volts(max(curve)),
                         net=swing.net.strip("/")), *swing.references)  # fmt: skip

    def why_dark(self):
        open_ = [one for one, how in self.deck.switches.items() if how == "open" and one in self.deck.placed]
        if not open_:
            return ""
        if len(open_) > 3:
            return trn("{n} switch is open in this run.", "{n} switches are open in this run.", len(open_))
        named = functools.reduce(lambda one, two: tr("{one} and {two}", one=one, two=two), open_)
        return trn("{switches} is open in this run.", "{switches} are open in this run.", len(open_), switches=named)

    def led_resistor(self, reference, placed, current, limit):
        """"A larger resistor helps: ..." for the resistor that carries the LED's current."""
        for net in placed.nets[:2]:
            for other, _pin in self.at_net.get(net, ()):
                one = self.deck.placed[other]
                if one.letter != "R" or other == reference:
                    continue
                curves = _Curves(self.result, one)
                there = curves.lasting([abs(i) for i in curves.amp(one.pins[0])])
                if abs(there - current) > 0.05 * current:
                    continue
                drop = curves.lasting([abs(v) for v in curves.volt(*one.pins[:2])])
                better = e12(drop / (limit * 2 / 3))
                return tr("A larger resistor helps: about {better} in place of {resistance} ({part}).", better=_ohms(better), resistance=one.info.value, part=other)
        return tr("It has no resistor of its own: put one in series.")

    def bipolar(self, reference, placed, curves, known):
        if known is None:
            self.unknown(reference, "limits")
            return
        collector, _base, emitter = placed.pins[:3]
        self.transistor(reference, curves, known, [abs(one) for one in curves.amp(collector)], [abs(one) for one in curves.volt(collector, emitter)], "collector")

    def mosfet(self, reference, placed, curves, known):
        if known is None:
            self.unknown(reference, "limits")
            return
        drain, gate, source = placed.pins[:3]
        self.transistor(reference, curves, known, [abs(one) for one in curves.amp(drain)], [abs(one) for one in curves.volt(drain, source)], "drain")
        steer = max(abs(one) for one in curves.volt(gate, source))
        if known.gate and steer > known.gate * MARGIN:
            self.say("over", tr("{part}: {measured} at the gate, it stands {limit}.", part=reference, measured=volts(steer), limit=volts(known.gate)), reference)

    def transistor(self, reference, curves, known, current, across, first):
        """`first`: "collector" or "drain", the pin that the current goes in at."""
        self.checked += 1
        lasting, peak, most, heat = curves.lasting(current), max(current), max(across), curves.lasting(curves.heat())
        if known.amps and lasting > known.amps * MARGIN:
            self.say("over", tr("{part}: {measured}, it takes {limit}.", part=reference, measured=amps(lasting), limit=amps(known.amps)), reference)
        elif known.peak and peak > known.peak * MARGIN:
            self.say("over", tr("{part}: {measured} for a moment, it takes {limit} at most.", part=reference, measured=amps(peak), limit=amps(known.peak)), reference)
        if known.volts and most > known.volts * MARGIN:
            self.say("over", tr("{part}: {measured} from drain to source, it stands {limit}.", part=reference, measured=volts(most), limit=volts(known.volts)) if first == "drain"
                     else tr("{part}: {measured} from collector to emitter, it stands {limit}.", part=reference, measured=volts(most), limit=volts(known.volts)), reference)  # fmt: skip
        self.warm(reference, curves, known, heat)

    def warm(self, reference, curves, known, heat):
        limit = known.heat(self.deck.placed[reference].info.footprint)
        if limit and heat > limit * MARGIN:
            more = tr("A heat sink helps.") if "TO-220" in self.deck.placed[reference].info.footprint else ""
            self.say("over", _sentences(tr("{part} turns {measured} into heat, it takes {limit} without a heat sink.", part=reference, measured=watts(heat), limit=watts(limit)), more), reference)

    def switch(self, reference, placed, curves, _known):
        known = limits.of(placed.info.footprint.rpartition(":")[2])
        limit = own_amps(placed.info) or (known.amps if known else None)
        if limit is None:
            self.unknown(reference, "current")
            return
        self.checked += 1
        most = max(curves.lasting([abs(one) for one in curves.amp(pin)]) for pin in placed.pins)
        if most > limit * MARGIN:
            self.say("over", tr("{part}: {measured} through its contact, it is made for {limit}.", part=reference, measured=amps(most), limit=amps(limit)), reference)

    def _supply_pins(self, placed):
        """(the pin of the supply, the pin that counts as its 0 V)."""
        power = [(number, name) for number, name, kind in placed.info.pins if kind == "power_in"]
        low = next((number for number, name in power if re.search(r"GND|VSS|VEE|V-|^-", name, re.I)), None)
        high = next((number for number, name in power if number != low), None)
        return high, low

    def regulator(self, reference, placed, curves, known):
        if known is None:
            self.unknown(reference, "limits")
            return
        names = {name.upper(): number for number, name, _kind in placed.info.pins}
        into, out, common = names["IN"], names["OUT"], names.get("GND") or names["ADJ"]
        self.checked += 1
        current, given = curves.lasting([abs(one) for one in curves.amp(out)]), curves.volt(out, common)
        across = [abs(one) for one in curves.volt(into, common)]
        if known.amps and current > known.amps * MARGIN:
            self.say("over", tr("{part} gives {measured}, it is made for {limit}.", part=reference, measured=amps(current), limit=amps(known.amps)), reference)
        if known.volts and max(across) > known.volts * MARGIN:
            self.say("over", tr("{part}: {measured} at its input, it stands {limit}.", part=reference, measured=volts(max(across)), limit=volts(known.volts)), reference)
        between = max(abs(one) for one in curves.volt(into, out))
        if known.across and between > known.across * MARGIN:
            self.say("over", tr("{part}: {measured} between input and output, it stands {limit}.", part=reference, measured=volts(between), limit=volts(known.across)), reference)
        self.warm(reference, curves, known, curves.lasting(curves.heat()))
        wanted = next((limits.GIVES[name] for name in (placed.info.value, placed.part.fields.get("MPN") if placed.part else "") if name in limits.GIVES), None)
        if wanted and self.result.axis in ("", "time", "frequency") and abs(given[-1]) < 0.95 * abs(wanted):
            enable = names.get("EN")
            low = curves.volt(into, common)[-1]
            off = enable in curves.pins and curves.volt(enable, common)[-1] < 1
            why = tr("Its enable pin is low.") if off else tr("Its input has {voltage}: it needs more, or less may be drawn from it.", voltage=volts(low))
            self.say("look", _sentences(tr("{part} gives {voltage}, not {wanted}.", part=reference, voltage=volts(given[-1]), wanted=volts(wanted)), why), reference)

    def shunt(self, reference, placed, curves, known):
        names = {name.upper(): number for number, name, _kind in placed.info.pins}
        self.checked += 1
        current, across = curves.lasting([abs(one) for one in curves.amp(names["K"])]), max(curves.volt(names["K"], names["A"]))
        if current > known.amps * MARGIN:
            self.say("over", tr("{part}: {measured}, it takes {limit}. A larger resistor before it helps.", part=reference, measured=amps(current), limit=amps(known.amps)), reference)
        if across > known.volts * MARGIN:
            self.say("over", tr("{part}: {measured}, it stands {limit}.", part=reference, measured=volts(across), limit=volts(known.volts)), reference)

    def chip(self, reference, placed, curves, known):
        high, low = self._supply_pins(placed)
        if known is None or high is None or low is None:
            self.unknown(reference, "limits")
            return
        self.checked += 1
        supply = curves.volt(high, low)
        if known.volts and max(supply) > known.volts * MARGIN:
            self.say("over", tr("{part} gets {measured}, it stands {limit}.", part=reference, measured=volts(max(supply)), limit=volts(known.volts)), reference)
        if supply[-1] < -0.5:
            self.say("over", tr("{part} has its supply the wrong way round: {voltage}.", part=reference, voltage=volts(supply[-1])), reference)
        elif known.least and abs(supply[-1]) < 0.1 and self.result.axis in ("", "time", "frequency"):
            self.say("look", tr("{part} has no supply: {voltage} between its pins {plus} and {ground}. Draw and wire them (a chip with several gates has a unit of its own for them).", part=reference, voltage=volts(supply[-1]), plus=high, ground=low), reference)
        elif known.least and self.result.axis in ("", "time", "frequency") and supply[-1] < known.least / MARGIN:
            self.say("look", tr("{part} gets {measured}, it needs {least} at least.", part=reference, measured=volts(supply[-1]), least=volts(known.least)), reference)
        if not known.amps:
            return
        for number, name, kind in placed.info.pins:
            if kind in _CHIP_OUT and number in curves.pins:
                current = curves.lasting([abs(one) for one in curves.amp(number)])
                if current > known.amps * MARGIN:
                    called = "" if name in ("", "~") else " (%s)" % name
                    self.say("over", tr("{part}: {measured} at its pin {pin}, it takes {limit} there.", part=reference, measured=amps(current), pin="%s%s" % (number, called), limit=amps(known.amps)), reference)


# ------------------------------------------------------------------------------------------------- the whole
def about(design, reference, found):
    """The findings of the rule check that speak of a part; the accepted ones are not in `found`."""
    from . import netlist

    info = netlist.build(design.schematic).parts.get(reference) if isinstance(reference, str) else reference
    uids = {one.uid for _use, one, _unit in info.placed} if info is not None else set()
    return [one for one in found if uids.intersection(one.items) and one.severity in ("error", "warning")]


def _wiring(findings):
    """ "Its wiring: 1 finding, a supply pin that nothing feeds"."""
    from .finding import LEVELS

    if not findings:
        return tr("The rule check (Validate) finds nothing wrong with its wiring")
    first = min(findings, key=lambda one: LEVELS.index(one.severity)).text.rstrip(".")
    more = len(findings) - 1
    if more:
        first = tr("{finding} (and {count} more)", finding=first, count=more)
    return tfmt("{count}. {finding}", count=_count(findings), finding=first)


def _idle(references):
    """ "J1, J2: connectors, nothing to simulate."."""
    kinds = {}
    for one in references:
        letters = re.match(r"[A-Za-z]*", one).group(0).upper()
        kinds.setdefault({"TP": "TP", "H": "H", "MH": "H", "FID": "FID"}.get(letters, "J"), []).append(one)
    said = []
    for kind, names in kinds.items():
        count, listed = len(names), ", ".join(names)
        if kind == "TP":
            said.append(trn("{names}: a test point", "{names}: test points", count, names=listed))
        elif kind == "H":
            said.append(trn("{names}: a mounting hole", "{names}: mounting holes", count, names=listed))
        elif kind == "FID":
            said.append(trn("{names}: a fiducial", "{names}: fiducials", count, names=listed))
        else:
            said.append(trn("{names}: a connector", "{names}: connectors", count, names=listed))
    return tr("{parts}, nothing to simulate.", parts=tjoin("; ", said))


def _no_limit(what, references):
    """ "Not known of R1, R2: how much heat they take."."""
    count, parts = len(references), ", ".join(references)
    if what == "heat":
        return trn("Not known of {parts}: how much heat it takes (the size, or a field Power, tells it).",
                   "Not known of {parts}: how much heat they take (the size, or a field Power, tells it).", count, parts=parts)  # fmt: skip
    if what == "voltage":
        return trn("Not known of {parts}: what voltage it takes (write it behind the value, such as 10u/16V).",
                   "Not known of {parts}: what voltage they take (write it behind the value, such as 10u/16V).", count, parts=parts)  # fmt: skip
    if what == "coil":
        return trn("Not known of {parts}: what current it takes (a field Current tells it).",
                   "Not known of {parts}: what current they take (a field Current tells it).", count, parts=parts)  # fmt: skip
    if what == "current":
        return trn("Not known of {parts}: what current it takes.", "Not known of {parts}: what current they take.", count, parts=parts)
    return trn("Not known of {parts}: what it takes.", "Not known of {parts}: what they take.", count, parts=parts)


def _count(findings):
    return trn("Its wiring: {n} finding", "Its wiring: {n} findings", len(findings))


def verdict(design, deck, result, found=None):
    """The Verdict of a simulation. `found`: the rule check's Found of this very design, when it is at hand."""
    from . import erc, netlist, spice_design

    judge = _Judge(design, deck, result).run()
    lines = sorted(judge.lines, key=lambda line: ("over", "look", "seen").index(line.level))
    over = list(dict.fromkeys(one for line in lines if line.level == "over" for one in line.references))
    look = [line for line in lines if line.level == "look" and not (line.offer and result.axis != "time")]
    left = 0  # (parts that nobody calculated though they do something)
    if deck.left_out:
        found = erc.check(design) if found is None else found
        parts, idle = netlist.build(design.schematic).parts, []
        for reference, why in deck.left_out:
            theirs = about(design, parts.get(reference), found)
            if why == spice_design.IDLE and not theirs:
                idle.append(reference)
                continue
            left += 1
            begin = tr("{part} was not simulated: {reason}.", part=reference, reason=why) + " "
            lines.append(Line("left", begin + _wiring(theirs) + ".", [reference], theirs, begin + (_count(theirs) if theirs else _wiring(())) + "."))
        if idle:
            lines.append(Line("left", _idle(idle), idle, idle=True))
    for what, references in judge.blank.items():
        lines.append(Line("unknown", _no_limit(what, references), references))
    if not judge.deck.placed:
        head = tr("No part of this drawing could be simulated.")
    elif over:
        head = tr("{part} gets more than it stands.", part=over[0]) if len(over) == 1 else trn("{n} part gets more than it stands.", "{n} parts get more than they stand.", len(over))
    else:
        head = tr("Nothing exceeds a limit that is known.") if judge.checked else tr("No limit is known for the parts of this drawing.")
    if judge.blinks:
        head = _sentences(head, trn("{parts} blinks.", "{parts} blink.", len(judge.blinks), parts=_and(judge.blinks)))
    if look:
        head = _sentences(head, tr("One thing to look at.") if len(look) == 1 else trn("{n} thing to look at.", "{n} things to look at.", len(look)))
    if left:
        head = _sentences(head, trn("{n} part was not simulated.", "{n} parts were not simulated.", left))
    if result.axis == "frequency":
        head = tr("At rest: {verdict}", verdict=head)
    if judge.swings and result.axis != "time":
        head = _sentences(head, tr("The circuit switches on and off by itself: look at it over time."))
    return Verdict(head, lines)
