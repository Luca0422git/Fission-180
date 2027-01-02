# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the parts of the library stand, for the verdict after a simulation (spice_verdict.py).

Every number is from a data sheet or a maker's table and names it (`source`; the same list stands in docs/fission180/dev/tracks/
electronics-parts.md, and a test compares the two). "(read)" in a source: the data sheet itself was read, on the page it names; without
it a web search quoted the number. A number that was not found is not here: the verdict then says that it does not know. What a part's own
fields or value say (a capacitor "10u/16V", a field "Power": "0.5 W") goes before this list.

In SI units:
    amps    the current that may last: forward (diode), collector, drain, output of a regulator, each output of a chip, a contact
    peak    the current for a moment
    volts   the most voltage: reverse (diode), collector-emitter, drain-source, input to ground (regulator), between the supply pins (chip)
    across  the most voltage between input and output (regulator)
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


# no-tr: begin (the sources stand in the documentation's table, the window does not show them)
_DOUBT = " (makers differ: the lower number counts)"
_LED = "Lite-On's data sheet LTST-C170KRKT; Kingbright's WP7113 and WP813 (5 and 10 mm) say the same 30 mA"
_AOS = "Alpha & Omega's data sheet %s"
_READ = "TI's data sheet %s, page %d (read)"
_FR5 = ": on a plain board (FR-5); 0.3 W and more only on better ones"

NAMED = {  # {the library's name of a part, or its model's: Limits}
    "FISSION_LED_RED": Limits(_LED, amps=0.03, peak=0.08, volts=5),
    "FISSION_LED_YELLOW": Limits("Lite-On's data sheets LTST-C170KSKT and LTST-C191KSKT", amps=0.03, peak=0.08, volts=5),
    "FISSION_LED_GREEN": Limits("Arrow's and Avnet's data of Lite-On's LTST-C170GKT", amps=0.03),
    "FISSION_LED_BLUE": Limits("Lite-On's LTST-C170TBKT: 76 mW, run at 20 mA (RS, datasheets.com)", amps=0.02, volts=5),
    "FISSION_LED_WHITE": Limits("Lite-On's data sheet LTW-170TK", amps=0.02, volts=5),
    "1N4148": Limits("onsemi's data sheet 1N914/D, Rev. 6, page 2, and Vishay's 81857 of 7 Nov 2024, page 1 (read); Nexperia's 1N4148; 1N4448" + _DOUBT, amps=0.15, peak=0.4, volts=100),
    "1N4148W": Limits("onsemi's data sheet MMSD4148T1/D, Rev. 14, page 1 (read: 200 mA); those of Diodes Inc., Vishay and Diotec for SOD-123" + _DOUBT, amps=0.15, volts=100),
    "1N4148WS": Limits("onsemi's data sheet 1N4148WS/D, Rev. 4, page 1 (read)", amps=0.15, peak=0.3, volts=75),
    "1N4001": Limits("onsemi's data sheet 1N4001/D, Rev. 18, page 2, and Vishay's 88503 of 29 Apr 2020, page 1 (read)", amps=1, peak=30, volts=50),
    "1N4007": Limits("onsemi's data sheet 1N4001/D, Rev. 18, page 2, and Vishay's 88503 of 29 Apr 2020, page 1 (read)", amps=1, peak=30, volts=1000),
    "M7": Limits("onsemi's data sheet S1M/D, Rev. 3, page 2, and Vishay's 88711 of 7 May 2024, page 1 (read): the S1M, its like in the same package", amps=1, peak=30, volts=1000),
    "1N5408": Limits("onsemi's data sheet 1N5400/D, Rev. 12, page 2, and Vishay's 88516 of 19 Dec 2025, page 1 (read)", amps=3, peak=200, volts=1000),
    "1N5819": Limits("onsemi's data sheet 1N5817/D, Rev. 11, page 2, and Vishay's 88525 of 1 Jul 2020, page 1 (read)", amps=1, peak=25, volts=40),
    "SS14": Limits("Vishay's data sheet 88746 of 23 Apr 2020, page 1 (read)", amps=1, peak=40, volts=40),
    "SS34": Limits("onsemi's data sheet SS39/D, Rev. 5, page 2, and Vishay's 88751 of 23 Apr 2020, page 1 (read)", amps=3, peak=100, volts=40),
    "BZT52": Limits("Vishay's data sheet BZT52 (0.5 W; 0.3 W on the least copper)" + _DOUBT, watts=0.3),
    "1N47": Limits("Vishay's data sheet 85816 of 7 Nov 2024, page 1 (read: 1.3 W with its leads kept cool); other makers' 1N4728A to 1N4758A" + _DOUBT, watts=1),
    "2N3904": Limits("onsemi's data sheet 2N3904/D, Rev. 3, page 1 (read)", amps=0.2, volts=40, watts=0.625),
    "2N3906": Limits("onsemi's data sheet 2N3906/D, Rev. 4, page 1 (read)", amps=0.2, volts=40, watts=0.625),
    "MMBT3904": Limits("onsemi's data sheet MMBT3904LT1/D, Rev. 15, page 1 (read)" + _FR5, amps=0.2, volts=40, watts=0.225),
    "MMBT3906": Limits("onsemi's data sheet MMBT3906LT1/D, Rev. 15, page 1 (read)" + _FR5, amps=0.2, volts=40, watts=0.225),
    "PN2222A": Limits("onsemi's (Fairchild's) data sheet PN2222A, Rev. 1.1.0, pages 2 and 3 (read: 1 A); ST's for the current" + _DOUBT, amps=0.6, volts=40, watts=0.625),
    "MMBT2222A": Limits("onsemi's data sheet MMBT2222LT1/D, Rev. 13, page 1 (read)" + _FR5, amps=0.6, volts=40, watts=0.225),
    "BC547B": Limits("onsemi's data sheet BC546/D, Rev. 8, page 1 (read: 0.625 W); Diotec's BC547 for the heat" + _DOUBT, amps=0.1, volts=45, watts=0.5),
    "BC557B": Limits("onsemi's data sheet BC556B/D, Rev. 3, page 1 (read: 0.625 W); Philips' BC556; BC557 for the heat" + _DOUBT, amps=0.1, peak=0.2, volts=45, watts=0.5),
    "BC847B": Limits("onsemi's data sheet BC846ALT1/D, Rev. 21, page 1 (read)" + _FR5, amps=0.1, volts=45, watts=0.225),
    "BC857B": Limits("onsemi's data sheet BC856ALT1/D, Rev. 18, page 1 (read)" + _FR5, amps=0.1, peak=0.2, volts=45, watts=0.225),
    "TIP31C": Limits("onsemi's data sheets TIP31C/D, Rev. 2, page 2, and TIP31A/D, Rev. 17, page 1 (read)", amps=3, peak=5, volts=100, watts=2),
    "TIP32C": Limits("onsemi's data sheets TIP32C/D, Rev. 2, page 2, and TIP31A/D, Rev. 17, page 1 (read)", amps=3, peak=5, volts=100, watts=2),
    "2N7002": Limits("onsemi's data sheet NDS7002A/D, Rev. 11, page 2, and Vishay's 70226, Rev. F, page 2 (read)", amps=0.115, peak=0.8, volts=60, gate=20, watts=0.2),
    "2N7000": Limits("onsemi's data sheet NDS7002A/D, Rev. 11, page 2, and Vishay's 70226, Rev. F, page 2 (read)", amps=0.2, peak=0.5, volts=60, gate=20, watts=0.4),
    "BSS138": Limits("onsemi's data sheet BSS138/D, Rev. 7, page 2 (read; the BSS138L is another type: 200 mA)", amps=0.22, peak=0.88, volts=50, gate=20, watts=0.36),
    "BS170": Limits("onsemi's data sheet MMBF170/D, Rev. 9, page 2, and Vishay's 70226, Rev. F, page 2 (read: both 0.83 W); an older one, BS170/D, for the heat" + _DOUBT, amps=0.5, peak=1.2, volts=60, gate=20, watts=0.35),
    "AO3400A": Limits(_AOS % "AO3400A", amps=5.7, peak=30, volts=30, gate=12, watts=1.4),
    "AO3401A": Limits(_AOS % "AO3401A", amps=4, volts=30, gate=12, watts=1.4),
    "IRF540N": Limits("International Rectifier's data sheet IRF540N (62 degrees/W)", amps=33, peak=110, volts=100, watts=_air(62)),
    "IRLZ44N": Limits("Infineon's data sheet IRLZ44NPbF (62 degrees/W)", amps=47, volts=55, gate=16, watts=_air(62)),
    "IRF9540N": Limits("International Rectifier's data sheet IRF9540N; the heat as IRF540N's, the same package", amps=23, volts=100, watts=_air(62)),
    "LM358": Limits(_READ % ("SLOS068AB", 4) + "; the LM358B stands 40 V", volts=32, least=3),
    "LM324": Limits(_READ % ("SLOS066AE", 5) + "; the LM324B stands 40 V", volts=32, least=3),
    "TL072": Limits(_READ % ("SLOS080W", 10) + "; 36 V for some packages, 42 V for the others: the lower number counts", volts=36),
    "TL074": Limits(_READ % ("SLOS080W", 10) + "; 36 V for some packages, 42 V for the others: the lower number counts", volts=36),
    "NE5532": Limits(_READ % ("SLOS075K", 3) + "; onsemi's NE5532/D, Rev. 2, page 3 (read: 44 V)" + _DOUBT, volts=36, least=10),
    "MCP6001": Limits("Microchip's data sheet DS20001733", volts=7, least=1.8),
    "MCP6002": Limits("Microchip's data sheet DS20001733", volts=7, least=1.8),
    "LM741": Limits(_READ % ("SNOSC25D", 4) + "; the LM741C", volts=36),
    "LM393": Limits(_READ % ("SLCS005AH", 4), volts=36, least=2, amps=0.02),
    "LM339": Limits(_READ % ("SLCS006Z", 5), volts=36, least=2, amps=0.02),
    "AMS1117": Limits("Advanced Monolithic Systems' data sheet AMS1117 (90 degrees/W)", amps=1, volts=15, watts=_air(90)),
    "LM78": Limits(_READ % ("SNOSBT0L (LM7805, LM7812)", 4) + "; onsemi's MC7800/D, Rev. 29, page 1 (read: 65 degrees/W)", amps=1.5, volts=35, watts=_air(65)),
    "LM79": Limits(_READ % ("SNOSBQ7C", 2) + "; onsemi's MC7900/D, Rev. 21, page 2 (read: 65 degrees/W)", amps=1.5, volts=35, across=30, watts=_air(65)),
    "LM7905": Limits(_READ % ("SNOSBQ7C", 2) + ": 25 V, less than its relatives; onsemi's MC7900/D, Rev. 21, page 2 (read: 35 V)" + _DOUBT, amps=1.5, volts=25, watts=_air(65)),
    "LM317": Limits(_READ % ("SLVS044Z", 6) + " and 7 (SOT-223: 66.8 degrees/W); onsemi's LM317/D, Rev. 18, page 2 (read: 65 degrees/W)", amps=1.5, across=40, watts={"TO-220": _air(65), "SOT-223": _air(66.8)}),
    "AP2112K": Limits("Diodes Inc.'s data sheet AP2112 (184 degrees/W)", amps=0.6, volts=6.5, least=2.5, watts=_air(184)),
    "TL431": Limits(_READ % ("SLVS543S", 5) + ", what it is made for; at most 150 mA and 37 V", amps=0.1, volts=36),
    "NE555": Limits(_READ % ("SLFS022K", 4) + ", what it is made for; at most 225 mA and 18 V", amps=0.2, volts=16, least=4.5),
    "74HC": Limits("TI's data sheets of the SN74HC00 (SCLS181H), 02, 04, 08, 14, 32, 74, 86, 138, 165, page 4 of each (read): made for 6 V, at most 7 V", amps=0.025, volts=6, least=2),
    "SW_Push": Limits("C&K's data sheet PTS645, a button of this size", amps=0.05, volts=12),
    "SW_Slide": Limits("C&K's data sheet OS series (OS102011MS2Q)", amps=0.1, volts=12),
}
GIVES = {"AMS1117-3.3": 3.3, "AMS1117-5.0": 5.0, "AMS1117-1.8": 1.8, "LM7805": 5, "LM7809": 9, "LM7812": 12, "LM7905": -5, "LM7912": -12, "AP2112K-3.3": 3.3}

SIZES_SOURCE = "Vishay's data sheet 20035 (D/CRCW e3) of 14 Apr 2026, page 1 (read: 0402 to 2512); Yageo's RC_L and JLCPCB's table; 1210 and 2010 (Vishay: 0.5 W and 0.75 W): makers differ, the lower number counts"
SIZES = {"0201": 0.05, "0402": 0.0625, "0603": 0.1, "0805": 0.125, "1206": 0.25, "1210": 0.33, "2010": 0.66, "2512": 1.0}  # W at 70 degrees
MELF_SOURCE = "Vishay's data sheet MMU 0102, MMA 0204, MMB 0207"
MELF = {"0102": 0.2, "0204": 0.25, "0207": 0.4}
LEADS_SOURCE = "the part's own name in the library"
LEADS = {"0204": 0.125, "0207": 0.25, "0309": 0.5, "0414": 1.0}

# no-tr: end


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


# no-tr: begin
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
# no-tr: end
