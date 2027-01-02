# SPDX-License-Identifier: LGPL-2.1-or-later
"""SPICE models of our own for chips: what a regulator, a comparator or the timer 555 does at its pins.

Each is drawn from the chip's public block diagram with ideal amplifiers (G, E), diodes that limit them and transistors at the
output; the numbers are the typical values that data sheets print. No maker's model was read or copied. What a model leaves out
stands in its text's first lines (comments): the library shows them, and a simulation tells them (spice_design.says).

The amplifier in all of them: a small current G into a node "x" with a high resistance (the gain) and a capacitor with a resistor in
series (so slow that the loop stays calm with any capacitor at the output; and a capacitor right at a diode that conducts makes a calculation in time steps
swing from step to step), held between two limits by diodes, copied by E."""

import textwrap

from ...i18n import tr

UNITS = {}  # {model: [(+, -, out)]} of the comparators and op amps
IDEAL = ".model FISSION_LIMIT D(IS=1e-14 N=1)"  # (0.5 to 0.7 V at the currents used here: the limits count with 0.6)


def told(says):
    return ["* " + line for line in textwrap.wrap(says, 100)]


def _made(name, pins, lines, says):
    model = "FISSION_" + name
    ports = sorted({str(one) for one in pins}, key=int)
    card = "\n".join([*told(says), ".subckt %s %s" % (model, " ".join("p" + one for one in ports)), *lines, ".ends"])  # no-tr
    return {"device": "X", "pins": ports, "model": model, "card": card}


def regulator(name, pins, volts, drop, limit, rest, line, load, adjust=0.0, enable=None):
    """A linear regulator. pins: (in, common, out), common is ground or ADJ; volts: between out and common, negative for a 79xx;
    drop: least difference between in and out at 1 A (with `limit` below 1 A: at that current); limit: the short circuit's current (A);
    rest: its own current (A); line: V at the output for each V at the input; load: ohms at the output;
    adjust: the current out of the ADJ pin (0: it has a ground pin); enable: the pin that switches it on (above 1 V)."""
    pin_in, common, pin_out = ("p%d" % one for one in pins)
    up, sign = volts > 0, 1 if volts > 0 else -1
    full = min(1.0, limit)
    # the output transistor: 0.85 V at 1 A, its resistance as large as the drop's rise with the current
    sense = 0.05 / full
    top = drop - 0.85 - 0.05  # how far under the input its base may come
    ends = "x h" if up else "h x"
    # no-tr: begin (SPICE's own words)
    lines = [
        "Vr r r0 %.6g" % volts,
        "El r0 %s %s %s %.3g" % (common, pin_in, common if not adjust else pin_out, line),
        "Ga 0 x r s 10u", "Rx x 0 1G", "Rz x z 1meg", "Cz z 0 100p", "Cx x 0 0.1p",
        "Dh %s FISSION_LIMIT" % ends, "Vh %s h %.4g" % (pin_in, sign * (top + 0.55)),
        "Ey y 0 x 0 1", "Rb y b 1", "Q1 %s b e FISSION_PASS" % pin_in, "Rs e s %.4g" % sense, "Ro s %s %.4g" % (pin_out, load),
        "Ek k s e s %.4g" % (0.62 / (sense * limit)), "Q2 c k s FISSION_WATCH", "Dq %s FISSION_LIMIT" % ("x c" if up else "c x"),
        ".model FISSION_PASS %s(IS=5e-15 BF=2000 BR=0.1)" % ("NPN" if up else "PNP"), ".model FISSION_WATCH %s(IS=1e-14 BF=1000 BR=0.01)" % ("NPN" if up else "PNP"),
        IDEAL,
    ]  # fmt: skip
    # no-tr: end
    if enable:
        # no-tr: begin (SPICE's own words)
        lines += [
            "Vt v1 0 1", "Vi i 0 4.94", "Vj j 0 0.07", "Gw 0 w v1 p%d 1m" % enable, "Rw w 0 1meg", "Dw1 w i FISSION_SHARP", "Dw2 j w FISSION_SHARP",
            "Gd x 0 w 0 10u", "Dd %s x FISSION_LIMIT" % common, "Rd p%d %s 3meg" % (enable, common), ".model FISSION_SHARP D(IS=1e-14 N=0.1)",
        ]  # fmt: skip
        # no-tr: end
    end = pin_out if adjust else common  # (an adjustable one's own current leaves at the output)
    over, under = (pin_in, end) if up else (end, pin_in)
    lines += ["J1 %s %s %s FISSION_REST" % (over, under, under), ".model FISSION_REST NJF(VTO=-1 BETA=%.4g)" % rest]
    if adjust:
        lines.append("Ia %s %s %.4g" % (pin_in, common, adjust))  # no-tr
    amps = "%.3g" % limit
    if enable:
        says = tr("Shows the voltage with the drop between input and output, the current limit ({amps} A) and the regulation. Does not show: heat (it never switches off because of it), noise, how exactly it follows fast changes, its own current when it is switched off.", amps=amps)
    else:
        says = tr("Shows the voltage with the drop between input and output, the current limit ({amps} A) and the regulation. Does not show: heat (it never switches off because of it), noise, how exactly it follows fast changes.", amps=amps)
    return _made(name, [*pins, *([enable] if enable else [])], lines, says)


def comparator(name, units, plus, minus, rest):
    """Comparators with open collector outputs. units: [(+, -, out)]; rest: the chip's own current (A)."""
    UNITS["FISSION_" + name] = [tuple(unit) for unit in units]
    lines, vp, vm = [], "p%d" % plus, "p%d" % minus
    for n, (a, b, out) in zip("abcd", units):
        # no-tr: begin (SPICE's own words)
        lines += [
            "I%sa 0 p%d 25n" % (n, a), "I%sb 0 p%d 25n" % (n, b), "Ri%s p%d p%d 100meg" % (n, a, b),
            "G%s %s x%s p%d p%d 100u" % (n, vm, n, b, a), "Rx%s x%s %s 1G" % (n, n, vm), "Cx%s x%s %s 0.5p" % (n, n, vm),
            "Dh%s x%s h%s FISSION_LIMIT" % (n, n, n), "Vh%s h%s %s 2" % (n, n, vm), "Ds%s x%s %s FISSION_LIMIT" % (n, n, vp), "Dl%s %s x%s FISSION_LIMIT" % (n, vm, n),
            "Ey%s y%s %s x%s %s 1" % (n, n, vm, n, vm), "Rb%s y%s b%s 11k" % (n, n, n), "Q%s p%d b%s %s FISSION_OUT" % (n, out, n, vm),
        ]  # fmt: skip
        # no-tr: end
    lines += ["J1 %s %s %s FISSION_REST" % (vp, vm, vm), ".model FISSION_REST NJF(VTO=-1 BETA=%.4g)" % rest,
              ".model FISSION_OUT NPN(IS=1e-15 BF=100 BR=4 RC=30)", IDEAL]  # fmt: skip
    pins = [one for unit in units for one in unit] + [plus, minus]
    return _made(name, pins, lines, tr("Shows the open output (it needs a resistor to a supply), what it can sink (about 16 mA) and the delay (about 1 us). Does not show: the input range (it ends 1.5 V under the supply), offset."))


def timer(name="NE555"):
    """The bipolar 555 from its block diagram: three resistors of 5 kohm, two comparators, a flip-flop, the output and the
    discharge transistor. Pins as on the chip: 1 GND, 2 TRIG, 3 OUT, 4 RESET, 5 CONT, 6 THRES, 7 DISCH, 8 VCC."""
    # no-tr: begin (SPICE's own words)
    lines = [
        "R1 p8 p5 5k", "R2 p5 lo 5k", "R3 lo p1 5k", "R4 p8 p4 47k", "R5 p8 p1 2.4k",
        # inside, levels are 0 and 5 V against node 0
        "Vi i 0 4.94", "Vj j 0 0.06", "Vm m 0 2.5",
        "Gt 0 t lo p2 1m", "Rt t 0 1meg", "Dt1 t i FISSION_SHARP", "Dt2 j t FISSION_SHARP",
        "Gu 0 u p6 p5 1m", "Ru u 0 1meg", "Du1 u i FISSION_SHARP", "Du2 j u FISSION_SHARP",
        "Vw w1 p1 0.7", "Gw 0 w w1 p4 1m", "Rw w 0 1meg", "Dw1 w i FISSION_SHARP", "Dw2 j w FISSION_SHARP",
        # the flip-flop: it holds itself with 0.12 mA; the trigger wins over the threshold, the reset over both
        "Gh 0 q q m 50u", "Gs 0 q t 0 500u", "Gr q 0 u 0 200u", "Gc q 0 w 0 1m", "Rc q qc 2k", "Cq qc 0 2p", "Dq1 q i FISSION_SHARP", "Dq2 j q FISSION_SHARP", ".ic v(q)=0",
# (what follows hears of a change only when it is past turning back: a second one that needs 1.6 V beyond the middle)
        "Gk 0 k q m 75u", "Gl 0 k k m 50u", "Rl k kc 2k", "Cl kc 0 2p", "Dk1 k i FISSION_SHARP", "Dk2 j k FISSION_SHARP", ".ic v(k)=0",
        "En n 0 m k 2",
        # output: up through two transistors, down through one
        "Go 0 o k m 200u", "Rco o oc 10k", "Co oc 0 2p", "Do1 o h FISSION_LIMIT", "Vh p8 h 1.1", "Do2 l o FISSION_LIMIT", "Vl l p1 0.6",
        "Eo ob 0 o 0 1", "Rob ob o1 100", "Q1 p8 o1 p3 FISSION_UP", "Eb nb p1 n 0 1", "Rb nb b2 2k", "Q2 p3 b2 p1 FISSION_SINK", "Rd nb b3 2k", "Q3 p7 b3 p1 FISSION_DOWN",
        ".model FISSION_UP NPN(IS=1e-11 NF=2 BF=2000 BR=0.1 RE=3)", ".model FISSION_DOWN NPN(IS=1e-14 BF=80 BR=4 RC=5)", ".model FISSION_SINK NPN(IS=1e-14 BF=150 BR=4 RC=8)", ".model FISSION_SHARP D(IS=1e-14 N=0.1)", IDEAL,
    ]  # fmt: skip
    # no-tr: end
    return _made(name, range(1, 9), lines, tr("Shows timing, the levels of the output with load, reset, control voltage and the discharge transistor. Does not show: input currents (they count above about 1 Mohm), the current peak at each change, heat."))


def reference(name="TL431"):
    """The shunt reference: 1 REF, 2 anode, 3 cathode. It takes as much current as keeps REF at 2.495 V over the anode."""
    # no-tr: begin (SPICE's own words)
    lines = [
        "Ey y p2 p1 r 12", "Vr r p2 2.435", "Rb y b 700", "Q1 c b p2 FISSION_SHUNT", "D1 p3 c FISSION_CASCADE", "Ir p1 p2 2u",
        "J1 p3 p2 p2 FISSION_REST", ".model FISSION_REST NJF(VTO=-1 BETA=0.25m)",
        ".model FISSION_SHUNT NPN(IS=8e-15 BF=200)", ".model FISSION_CASCADE D(IS=1e-11 N=3.6)",
    ]  # fmt: skip
    # no-tr: end
    return _made(name, (1, 2, 3), lines, tr("Shows the reference (2.495 V), the current it takes and the least voltage at the cathode (about 2 V). Does not show: which capacitors make it swing, heat."))


# ------------------------------------------------------------------------------------------------- logic of the family 74HC
_FOUR = [(1, 2, 3), (4, 5, 6), (9, 10, 8), (12, 13, 11)]  # (the pins of four gates with two inputs: in, in, out)
_FOUR_OUT_FIRST = [(2, 3, 1), (5, 6, 4), (8, 9, 10), (11, 12, 13)]
_SIX = [(1, 2), (3, 4), (5, 6), (9, 8), (11, 10), (13, 12)]
GATES = {"00": ("nand", _FOUR), "02": ("nor", _FOUR_OUT_FIRST), "04": ("not", _SIX), "08": ("and", _FOUR), "14": ("schmitt", _SIX), "32": ("or", _FOUR), "86": ("xor", _FOUR)}

# the Schmitt stage's third transistors beside those of the row: tried until the thresholds at 4.5 V were 2.5 and 1.6 V
_LIFT, _LOWER = 0.5, 1.27


def gates(number, only=None):
    """`only`: the outputs that count; the other gates are left away (a simulation with fewer transistors is quicker).
    A 74HC chip with simple gates, made as the real one is: complementary MOS transistors between VCC (14) and GND (7). So its
    levels, its threshold at half the supply and the resistance of its outputs follow the supply by themselves.
    The outputs: 4 mA at 4.5 V take 0.17 V from GND and 0.2 V from VCC (typical); 0.7 V is the threshold that makes both this and the
    0.15 V at 5.2 mA and 6 V come out. The delay (typically 8 ns) is a resistor and the input's 3 pF."""
    kind, units = GATES[number]
    lines, count = [], [0]

    def mos(which, drain, gate, source, size=1.0):
        count[0] += 1
        lines.append("M%d %s %s %s %s FISSION_%s W=%.4gu L=100u" % (count[0], drain, gate, source, "p7" if which == "N" else "p14", which, 100 * size))

    def pair(kind, ins, out, size=1.0):
        """ "nand" / "nor" / "not": one kind of transistor in a row, the other side by side."""
        row, side = ("N", "P") if kind != "nor" else ("P", "N")
        ends = {"N": "p7", "P": "p14"}
        at = ends[row]
        for n, one in enumerate(ins):
            to = out if n == len(ins) - 1 else "%s%d" % (out.replace("p", "s"), n)
            mos(row, to, one, at, size * len(ins))
            at = to
            mos(side, out, one, ends[side], size)

    ports = [*{p for unit in units for p in unit}, 7, 14]
    if only is not None:
        units = [unit for unit in units if unit[-1] in only]
    for *ins, out in units:
        inner = []
        for k, one in enumerate(ins):
            node = "i%d" % one
            lines.append("R%d p%d %s 3.6k" % (one, one, node))
            lines.append("C%d %s p7 3p" % (one, node))
            inner.append(node)
        end = "p%d" % out
        if kind in ("nand", "nor", "not"):
            pair(kind, inner, end)
        elif kind in ("and", "or"):
            pair("n" + kind, inner, "m%d" % out, 0.2)
            pair("not", ["m%d" % out], end)
        elif kind == "xor":  # out is pulled down where both are the same, up where they differ
            a, b = inner
            na, nb = "n%da" % out, "n%db" % out
            pair("not", [a], na, 0.2)
            pair("not", [b], nb, 0.2)
            for which, rail, ways in (("N", "p7", ((a, b), (na, nb))), ("P", "p14", ((na, b), (a, nb)))):
                for k, (one, two) in enumerate(ways):
                    between = "x%d%s%d" % (out, which.lower(), k)
                    mos(which, between, one, rail, 2)
                    mos(which, end, two, between, 2)
        else:  # the stage with the two thresholds: a third transistor lifts the middle of the row until the output has turned
            (a,) = inner
            for which, rail, other, share in (("N", "p7", "p14", _LIFT), ("P", "p14", "p7", _LOWER)):
                between = "h%d%s" % (out, which.lower())
                mos(which, between, a, rail, 2)
                mos(which, end, a, between, 2)
                mos(which, other, end, between, 2 * share)
                lines.append("Ch%d%s %s p7 2p" % (out, which.lower(), between))
            lines.append("Co%d %s p7 10p" % (out, end))
    lines += [".model FISSION_N NMOS(VTO=0.7 KP=6.3m LAMBDA=0.01)", ".model FISSION_P PMOS(VTO=-0.7 KP=5.2m LAMBDA=0.01)"]
    if kind == "schmitt":
        says = tr("Shows levels, its two thresholds (2.5 and 1.6 V at 4.5 V), the resistance of the outputs and a delay of about 10 ns. Does not show: the spread of the thresholds, the diodes at the inputs (keep them between GND and VCC), heat. An input left open counts as low: a real one may be anything.")
    else:
        says = tr("Shows levels, the threshold at half the supply, the resistance of the outputs and a delay of about 10 ns. Does not show: the spread of the thresholds, the diodes at the inputs (keep them between GND and VCC), heat. An input left open counts as low: a real one may be anything.")
    name = "74HC" + number + "".join("_%d" % unit[-1] for unit in units if only is not None)
    return _made(name, ports, lines, says)
