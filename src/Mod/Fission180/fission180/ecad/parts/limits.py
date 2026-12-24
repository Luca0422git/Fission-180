# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the parts of the library stand, for the verdict after a simulation (spice_verdict.py).

Every number is from a data sheet or a maker's table and names it (`source`; the same list stands in docs/fission180/dev/tracks/
electronics-parts.md, and a test compares the two). A number that was not found is not here: the verdict then says that it does not
know. What a part's own fields or value say (a capacitor "10u/16V", a field "Power": "0.5 W") goes before this list.

In SI units:
    amps    the current that may last: forward (diode), collector, drain, output of a regulator, each output of a chip, a contact
    peak    the current for a moment
    volts   the most voltage: reverse (diode), collector-emitter, drain-source, input to ground (regulator), between the supply pins (chip)
    across  the most voltage between input and output (an adjustable regulator)
    gate    the most voltage between gate and source, either way
    least   the least supply voltage that a chip works with
    watts   the heat it gets rid of without a heat sink; {part of the footprint's name: watts} where the package counts
    gives   the voltage a fixed regulator makes
A chip that takes 100 degrees more than the air has `watts` = 100 / (its thermal resistance to the air): `_air`, our own rule."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    source: str = ""
    amps: float = None
    peak: float = None
    volts: float = None
    across: float = None
    gate: float = None
    least: float = None
    watts: object = None
    gives: float = None

    def heat(self, footprint=""):
        if isinstance(self.watts, dict):
            return next((watts for name, watts in self.watts.items() if name in footprint), None)
        return self.watts


def _air(ohms):
    """The heat (W) that makes a part 100 degrees warmer than the air around it; `ohms`: degrees for each watt."""
    return round(100 / ohms, 2)


_DOUBT = " (makers differ: the lower number counts)"
_LED = "Lite-On's data sheet LTST-C170KRKT; Kingbright's WP7113 and WP813 (5 and 10 mm) say the same 30 mA"
_AOS = "Alpha & Omega's data sheet %s"
_TI = "TI's data sheet %s"

NAMED = {  # {the library's name of a part, or its model's: Limits}
    "FISSION_LED_RED": Limits(_LED, amps=0.03, peak=0.08, volts=5),
    "FISSION_LED_YELLOW": Limits("Lite-On's data sheets LTST-C170KSKT and LTST-C191KSKT", amps=0.03, peak=0.08, volts=5),
    "FISSION_LED_GREEN": Limits("Arrow's and Avnet's data of Lite-On's LTST-C170GKT", amps=0.03),
    "FISSION_LED_BLUE": Limits("Lite-On's LTST-C170TBKT: 76 mW, run at 20 mA (RS, datasheets.com)", amps=0.02, volts=5),
    "FISSION_LED_WHITE": Limits("Lite-On's data sheet LTW-170TK", amps=0.02, volts=5),
    "1N4148": Limits("Nexperia's data sheet 1N4148; 1N4448", amps=0.2, peak=0.45, volts=100),
    "1N4148W": Limits("data sheets of Diodes Inc., Vishay and Diotec for SOD-123 and SOD-323", amps=0.15, volts=100),
    "1N4148WS": Limits("Vishay's data sheet 1N4148WS (75 V) and Diotec's (150 mA)", amps=0.15, volts=75),
    "1N4001": Limits("onsemi's data sheet 1N4001/D", amps=1, peak=30, volts=50),
    "1N4007": Limits("onsemi's data sheet 1N4001/D", amps=1, peak=30, volts=1000),
    "M7": Limits("Nexperia's GS1M, its like in the same package", amps=1, volts=1000),
    "1N5408": Limits("Vishay's data sheet 1N5400 to 1N5408", amps=3, volts=1000),
    "1N5819": Limits("Vishay's data sheet 1N5817 to 1N5819", amps=1, peak=25, volts=40),
    "SS14": Limits("onsemi's SS14 at DigiKey", amps=1, volts=40),
    "SS34": Limits("onsemi's SS34 at Arrow", amps=3, peak=100, volts=40),
    "BZT52": Limits("Vishay's data sheet BZT52 (0.5 W; 0.3 W on the least copper)" + _DOUBT, watts=0.3),
    "1N47": Limits("the makers' data sheets 1N4728A to 1N4758A", watts=1),
    "2N3904": Limits("onsemi's data sheet 2N3903/D", amps=0.2, volts=40, watts=0.625),
    "2N3906": Limits("onsemi's data sheet 2N3906/D", amps=0.2, volts=40, watts=0.625),
    "MMBT3904": Limits("Fairchild's data sheet 2N3904, MMBT3904", amps=0.2, volts=40, watts=0.35),
    "MMBT3906": Limits("Fairchild's data sheet 2N3906, MMBT3906", amps=0.2, volts=40, watts=0.35),
    "PN2222A": Limits("Fairchild's data sheet PN2222A; ST's for the current" + _DOUBT, amps=0.6, volts=40, watts=0.625),
    "MMBT2222A": Limits("ST's data sheet MMBT2222A; Fairchild's for the heat", amps=0.6, volts=40, watts=0.35),
    "BC547B": Limits("Diotec's data sheet BC547", amps=0.1, volts=45, watts=0.5),
    "BC557B": Limits("Philips' data sheet BC556; BC557", amps=0.1, peak=0.2, volts=45, watts=0.5),
    "BC847B": Limits("Nexperia's data sheet BC847 series", amps=0.1, volts=45, watts=0.25),
    "BC857B": Limits("Nexperia's data sheet BC856; BC857; BC858", amps=0.1, volts=45, watts=0.25),
    "TIP31C": Limits("ST's data sheet TIP31C", amps=3, peak=5, volts=100, watts=2),
    "TIP32C": Limits("the data sheet of its other half TIP31C, and onsemi's TIP32C/D", amps=3, peak=5, volts=100, watts=2),
    "2N7002": Limits("onsemi's data sheet NDS7002A/D", amps=0.115, peak=0.8, volts=60, gate=20, watts=0.2),
    "2N7000": Limits("onsemi's data sheet NDS7002A/D", amps=0.2, peak=0.5, volts=60, gate=20, watts=0.4),
    "BSS138": Limits("onsemi's data sheet BSS138/D", amps=0.22, peak=0.88, volts=50, gate=20, watts=0.36),
    "BS170": Limits("onsemi's data sheet BS170/D" + _DOUBT, amps=0.5, volts=60, gate=20, watts=0.35),
    "AO3400A": Limits(_AOS % "AO3400A", amps=5.7, peak=30, volts=30, gate=12, watts=1.4),
    "AO3401A": Limits(_AOS % "AO3401A", amps=4, volts=30, gate=12, watts=1.4),
    "IRF540N": Limits("International Rectifier's data sheet IRF540N (62 degrees/W)", amps=33, peak=110, volts=100, watts=_air(62)),
    "IRLZ44N": Limits("Infineon's data sheet IRLZ44NPbF (62 degrees/W)", amps=47, volts=55, gate=16, watts=_air(62)),
    "IRF9540N": Limits("International Rectifier's data sheet IRF9540N; the heat as IRF540N's, the same package", amps=23, volts=100, watts=_air(62)),
    "LM358": Limits(_TI % "SLOS068", volts=32, least=3),
    "LM324": Limits(_TI % "SLOS068 (LM358), the same family", volts=32, least=3),
    "TL072": Limits(_TI % "TL07x", volts=36),
    "TL074": Limits(_TI % "TL07x", volts=36),
    "NE5532": Limits(_TI % "SLOS075K", volts=44, least=10),
    "MCP6001": Limits("Microchip's data sheet DS20001733", volts=7, least=1.8),
    "MCP6002": Limits("Microchip's data sheet DS20001733", volts=7, least=1.8),
    "LM741": Limits(_TI % "SNOSC25D (LM741C)", volts=36),
    "LM393": Limits(_TI % "SLCS005", volts=36, amps=0.02),
    "LM339": Limits(_TI % "SLCS006", volts=36, amps=0.02),
    "AMS1117": Limits("Advanced Monolithic Systems' data sheet AMS1117 (90 degrees/W)", amps=1, volts=15, watts=_air(90)),
    "LM78": Limits(_TI % "LM340 (35 V, 1.5 A) and Fairchild's (65 degrees/W)", amps=1.5, volts=35, watts=_air(65)),
    "LM79": Limits("Fairchild's data sheet LM79XX", amps=1.5, volts=35, watts=_air(65)),
    "LM317": Limits("onsemi's data sheet LM317/D (65 degrees/W) and TI's LM317-N (SOT-223: 60 degrees/W)", amps=1.5, across=40, watts={"TO-220": _air(65), "SOT-223": _air(60)}),
    "AP2112K": Limits("Diodes Inc.'s data sheet AP2112 (184 degrees/W)", amps=0.6, volts=6.5, least=2.5, watts=_air(184)),
    "TL431": Limits(_TI % "SLVS543S", amps=0.1, volts=36),
    "NE555": Limits(_TI % "SLFS022", amps=0.2, volts=16, least=4.5),
    "74HC": Limits(_TI % "SN74HC00, SCLS181H, and Nexperia's 74HC595", amps=0.025, volts=6, least=2),
    "SW_Push": Limits("C&K's data sheet PTS645, a button of this size", amps=0.05, volts=12),
    "SW_Slide": Limits("C&K's data sheet OS series (OS102011MS2Q)", amps=0.1, volts=12),
}
GIVES = {"AMS1117-3.3": 3.3, "AMS1117-5.0": 5.0, "AMS1117-1.8": 1.8, "LM7805": 5, "LM7809": 9, "LM7812": 12, "LM7905": -5, "LM7912": -12, "AP2112K-3.3": 3.3}

SIZES_SOURCE = "Vishay's CRCW and Yageo's RC_L data sheets, JLCPCB's table; 1210 and 2010: makers differ, the lower number counts"
SIZES = {"0201": 0.05, "0402": 0.0625, "0603": 0.1, "0805": 0.125, "1206": 0.25, "1210": 0.33, "2010": 0.66, "2512": 1.0}  # W at 70 degrees
MELF_SOURCE = "Vishay's data sheet MMU 0102, MMA 0204, MMB 0207"
MELF = {"0102": 0.2, "0204": 0.25, "0207": 0.4}
LEADS_SOURCE = "the part's own name in the library"
LEADS = {"0204": 0.125, "0207": 0.25, "0309": 0.5, "0414": 1.0}


def of(*names):
    """The Limits of the first name that is known, whole or by its beginning; None."""
    for name in names:
        if name in NAMED:
            return NAMED[name]
        begins = max((one for one in NAMED if name and name.startswith(one)), key=len, default=None)
        if begins:
            return NAMED[begins]
    return None


def resistor_watts(footprint):
    """The heat a resistor of this footprint takes, or None: chips by their size, MELF, and those with leads."""
    import re

    name = footprint.rpartition(":")[2]
    found = re.match(r"R_(Axial|MicroMELF|MiniMELF|MELF)?_?(?:DIN)?(\d{4})", name)
    if not found:
        return None
    kind, size = found.groups()
    return (LEADS if kind == "Axial" else MELF if kind else SIZES).get(size)


def table():
    """The list as the lines of a table for the documentation."""
    from ..sim_setup import words

    def heat(watts):
        return ", ".join("%s: %.3g W" % one for one in watts.items()) if isinstance(watts, dict) else "%.3g W" % watts

    rows = ["| Part | Limits | From |", "|---|---|---|"]
    for name, one in NAMED.items():
        say = [("%s %s" % (what, words(value, unit))).strip() for what, value, unit in (
            ("", one.amps, "A"), ("for a moment", one.peak, "A"), ("at most", one.volts, "V"), ("input to output", one.across, "V"), ("gate", one.gate, "V"), ("at least", one.least, "V")) if value is not None]  # fmt: skip
        say += ["heat " + heat(one.watts)] if one.watts is not None else []
        rows.append("| %s | %s | %s |" % (name, "; ".join(say), one.source))
    for what, sizes, source in (("Chip resistors", SIZES, SIZES_SOURCE), ("MELF resistors", MELF, MELF_SOURCE), ("Resistors with leads", LEADS, LEADS_SOURCE)):
        rows.append("| %s | %s | %s |" % (what, "; ".join("%s: %.3g W" % (size, watts) for size, watts in sizes.items()), source))
    return "\n".join(rows)
