# SPDX-License-Identifier: LGPL-2.1-or-later
"""The parts a person places: a symbol with a package, a value, what it is for and where its pins are from.

Pin and pad numbers are the same in every part (Part.pads is empty): the symbols are made for the packages' numbering.

`Part.spice`: {"device": "R" | "C" | "L" | "D" | "Q" | "M" | "X", "pins": [symbol pin numbers in the order of SPICE's nodes],
"value": the text for R, C, L ("{value}": the part's own), "model": a name, "card": its ".model" or ".subckt" text}. The cards are
Fission 180's own, fitted by hand to a few numbers of the data sheet (forward voltage, gain, threshold, capacitance): good
for bias points and switching, not for the last percent; regulators, comparators, the 555: behaviour.py. No maker's model file is in here.

`Part.source` names the two public sources a real part's pins were compared with (`SECOND`; the first is always KiCad's own library,
read as numbers by tools/fission180/ecad/compare_parts.py, never copied). A part without two agreeing sources does not get in."""

from .. import model as m
from . import behaviour

LIBRARY = "Fission180"
PARTS = []

_SF = "SparkFun's EAGLE libraries (%s)"
_AF = "Adafruit's EAGLE library (%s)"
_SHEET = "%s, as quoted by a web search"
# Those read in the maker's own data sheet (the page of the pins): {name, or its beginning: text}.
READ = {
    "2N3904": "onsemi's data sheet 2N3904/D, Rev. 3, page 1", "2N3906": "onsemi's data sheet 2N3906/D, Rev. 4, page 1",
    "PN2222A": "onsemi's data sheet PN2222A, Rev. 1.1.0, page 2", "BC547B": "onsemi's data sheet BC546/D, Rev. 8, page 1",
    "BC557B": "onsemi's data sheet BC556B/D, Rev. 3, page 1", "MMBT3904": "onsemi's data sheet MMBT3904LT1/D, Rev. 15, page 1",
    "MMBT3906": "onsemi's data sheet MMBT3906LT1/D, Rev. 15, page 1", "MMBT2222A": "onsemi's data sheet MMBT2222LT1/D, Rev. 13, page 1",
    "BC847B": "onsemi's data sheet BC846ALT1/D, Rev. 21, page 1", "BC857B": "onsemi's data sheet BC856ALT1/D, Rev. 18, page 1",
    "TIP31C": "onsemi's data sheet TIP31C/D, Rev. 2, page 2", "TIP32C": "onsemi's data sheet TIP32C/D, Rev. 2, page 2",
    "2N7002": "onsemi's data sheet NDS7002A/D, Rev. 11, page 1", "BSS138": "onsemi's data sheet BSS138/D, Rev. 7, page 1",
    "2N7000": "onsemi's data sheet NDS7002A/D, Rev. 11, page 1", "BS170": "onsemi's data sheet MMBF170/D, Rev. 9, page 1", "LM358": "TI's data sheet SLOS068AB, page 3",
    "LM324": "TI's data sheet SLOS066AE, page 3", "TL072": "TI's data sheet SLOS080W, page 5", "TL074": "TI's data sheet SLOS080W, page 8",
    "NE5532": "TI's data sheet SLOS075K, page 2", "LM741": "TI's data sheet SNOSC25D, page 3", "LM339": "TI's data sheet SLCS006Z, page 4",
    "LM393": "TI's data sheet SLCS005AH, page 3", "LM78": "TI's data sheet SNOSBT0L, page 3, and onsemi's MC7800/D, Rev. 29, page 1",
    "LM79": "TI's data sheet SNOSBQ7C, page 1, and onsemi's MC7900/D, Rev. 21, page 1", "LM317": "TI's data sheet SLVS044Z, page 5",
    "LM2596S": "TI's data sheet SNVS124G, page 4, and onsemi's LM2596/D, Rev. 2, page 1",
    "TL431": "onsemi's data sheet TL431/D, Rev. 45, page 1; TI's SLVS543S, page 4, has the same leads and counts them from the other end",
    "74HC00": "TI's data sheet SCLS181H, page 3", "74HC02": "TI's data sheet SCLS076G, page 3", "74HC04": "TI's data sheet SCLS078H, page 3",
    "74HC08": "TI's data sheet SCLS081J, page 3", "74HC14": "TI's data sheet SCLS085L, page 3", "74HC32": "TI's data sheet SCLS200F, page 3",
    "74HC74": "TI's data sheet SCLS094F, page 3", "74HC86": "TI's data sheet SCLS100F, page 3", "74HC125": "TI's data sheet SCLS104F, page 3",
    "74HC138": "TI's data sheet SCLS107G, page 3", "74HC165": "TI's data sheet SCLS116H, page 3", "74HC595": "TI's data sheet SCLS041J, page 3",
    "74HC245": "TI's data sheet SCLS131F, page 3", "NE555": "TI's data sheet SLFS022K, page 3", "ULN2003A": "TI's data sheet SLRS027T, page 3",
    "L293D": "TI's data sheet SLRS008D, page 3", "MAX232": "TI's data sheet SLLS047N, page 3", "PCF8574": "TI's data sheet SCPS068K, page 3",
    "LM35": "TI's data sheet SNIS159H, page 3",
}
# The second source of each real part's pins: {name, or its beginning: text}. The longest name that fits counts.
SECOND = {
    **{name: "%s (read)" % sheet for name, sheet in READ.items()},
    "1N": "the cathode band is pin 1 (IEC 60617, IPC-7351)", "M7": "the cathode band is pin 1", "SS": "the cathode band is pin 1", "BZT52": "the cathode band is pin 1", "SMAJ": "a part that is the same both ways", "SMBJ": "a part that is the same both ways",
    "USBLC6-2SC6": _SHEET % "ST's data sheet of the USBLC6-2SC6Y",
    "AO3400A": _SF % "DiscreteSemi, AO3404A; components101", "AO3401A": _SF % "DiscreteSemi, the P-channel types in SOT23-3; components101",
    "IRF540N": _SHEET % "Fairchild's data sheet", "IRLZ44N": _SF % "DiscreteSemi, TO220V: G D S", "IRF9540N": _SF % "DiscreteSemi, NDP6020P, TO220V: G D S",
    "MCP6001": _SHEET % "Microchip's data sheet (MCP6001R and MCP6001U have other pins)", "MCP6002": _SF % "IC-Amplifiers, OPAMP-DUAL",
    "AMS1117": _SF % "IC-Power, LD1117 / LM1117 in SOT223",
    "AP2112K": _SF % "IC-Power", "MCP73831": _SF % "IC-Power", "TP4056": _SHEET % "UMW's data sheet",
    "DS1307": _SF % "Clocks", "PC817": "KTP's data sheet of its PC817C, as quoted by a web search",
    "ATmega328P": _SF % "IC-Microcontroller", "ATtiny85": _SF % "IC-Microcontroller", "STM32F103C8T6": "ST's own pin data (STM32_open_pin_data, STM32F103C(8-B)Tx.xml)", "RP2040": _SF % "IC-Microcontroller", "ESP32-WROOM-32E": "Espressif's own library (ESP32-WROOM-E)",
    "24LC256": _SF % "IC-Memory", "W25Q128JVS": _SF % "IC-Memory", "CH340": _SF % "IC-Comms", "FT232RL": _SF % "IC-Comms", "MCP3008": _AF % "MCP3008",
    "TMP36": _SHEET % "Analog Devices' data sheet TMP35_36_37", "DS18B20": _SF % "Sensors", "USB-C receptacle": _SF % "Connectors, USB_C",
}


def _id(name):
    return "%s:%s" % (LIBRARY, name) if name else ""


def add(name, category, symbol, footprint="", value="", description="", spice=None, **more):
    PARTS.append(
        m.Part(name=name, category=category, symbol=_id(symbol), footprint=_id(footprint), value=value or name, description=description, spice=dict(spice or {}), **more)
    )


def real(name, category, symbol, footprint, description, value="", maker="", spice=None, sheet=""):
    """A real part whose pins count: one entry for each package {suffix: footprint} or one footprint."""
    packages = footprint if isinstance(footprint, dict) else {"": footprint}
    first = "Adafruit's EAGLE library (TIP30)" if name.startswith("TIP") else "KiCad 10's library"  # (KiCad has no TIP31C, TIP32C)
    source = "Pins compared with %s and with %s." % (first, SECOND[max((one for one in SECOND if name.startswith(one)), key=len)])
    for suffix, package in packages.items():
        fields = {"MPN": name}
        if maker:
            fields["Manufacturer"] = maker
        add(name + (" " + suffix if suffix else ""), category, symbol, package, value or name, description, spice, fields=fields, source=source, datasheet=sheet)


# ================================================================================================ SPICE
def _simple(device):
    return {"device": device, "pins": ["1", "2"], "value": "{value}"}


def _diode(name, numbers):
    """Pin 1 is the cathode; SPICE wants the anode first."""
    model = "FISSION_" + name
    return {"device": "D", "pins": ["2", "1"], "model": model, "card": ".model %s D(%s)" % (model, numbers)}


def _bipolar(name, order, numbers, kind="NPN"):
    model = "FISSION_" + name
    return {"device": "Q", "pins": [str(order.index(one) + 1) for one in "CBE"], "model": model, "card": ".model %s %s(%s)" % (model, kind, numbers)}


def _mosfet(name, order, numbers, kind="NMOS"):
    """The bulk is joined with the source."""
    model = "FISSION_" + name
    return {"device": "M", "pins": [str(order.index(one) + 1) for one in "DGSS"], "model": model, "card": ".model %s %s(LEVEL=1 %s)" % (model, kind, numbers)}


def _amplifier(name, count, gain_db, bandwidth, high, low, current, pins, offset_current=0.0):
    """An op amp as one pole with a limited output: gain, gain-bandwidth product (Hz), how near the output comes to the
    supplies (V), supply current per amplifier (A), bias current (A, positive: out of the inputs). No slew rate limit, no input offset. pins: (+, -, out) of each, V+, V-."""
    model = "FISSION_" + name
    units, plus, minus = pins
    behaviour.UNITS[model] = [tuple(unit) for unit in units]
    ports = sorted([str(one) for unit in units for one in unit] + [str(plus), str(minus)], key=int)
    pole = 1e-3 / (2 * 3.141592653589793 * bandwidth)
    lines = behaviour.told("Shows the gain over the frequency and how near the output comes to the supplies. Does not show: the slew rate, "
                           "offset, the current limit, the range of the inputs.")
    lines.append(".subckt %s %s" % (model, " ".join("p" + one for one in ports)))
    for k, (a, b, out) in enumerate(units):
        n = "abcd"[k]
        lines += [
            "Ri%s p%d p%d 10Meg" % (n, a, b), "G%s 0 x%s p%d p%d 1m" % (n, n, a, b), "R%s x%s 0 %.4g" % (n, n, 1000 * 10 ** (gain_db / 20)), "C%s x%s 0 %.4g" % (n, n, pole),
            "Dh%s x%s h%s FISSION_CLAMP" % (n, n, n), "Vh%s p%d h%s %.3g" % (n, plus, n, high + 0.6), "Dl%s l%s x%s FISSION_CLAMP" % (n, n, n), "Vl%s l%s p%d %.3g" % (n, n, minus, low + 0.6),
            "E%s y%s 0 x%s 0 1" % (n, n, n), "Ro%s y%s p%d 50" % (n, n, out), "I%s p%d p%d %.4g" % (n, plus, minus, current),
        ]
        if offset_current:
            lines += ["Ib%sa 0 p%d %.4g" % (n, a, offset_current), "Ib%sb 0 p%d %.4g" % (n, b, offset_current)]
    lines += [".model FISSION_CLAMP D(IS=1e-14 N=1)", ".ends"]
    return {"device": "X", "pins": ports, "model": model, "card": "\n".join(lines)}


LED_SPICE = {  # (forward voltage at 10 mA: 1.9, 2.1, 2.0, 3.0, 3.0 V)
    "Red": _diode("LED_RED", "IS=1e-18 N=1.93 RS=4 BV=5 IBV=10u CJO=15p EG=1.9"),
    "Green": _diode("LED_GREEN", "IS=1e-19 N=2.03 RS=4 BV=5 IBV=10u CJO=15p EG=2.2"),
    "Yellow": _diode("LED_YELLOW", "IS=3e-19 N=1.98 RS=4 BV=5 IBV=10u CJO=15p EG=2.1"),
    "Blue": _diode("LED_BLUE", "IS=1e-25 N=2.13 RS=5 BV=5 IBV=10u CJO=50p EG=2.7"),
    "White": _diode("LED_WHITE", "IS=1e-25 N=2.13 RS=5 BV=5 IBV=10u CJO=50p EG=2.7"),
}

# ================================================================================================ resistors, capacitors, coils
_CHIPS = ("0201", "0402", "0603", "0805", "1206", "1210", "1812", "2010", "2512")

for _code in _CHIPS:
    add("Resistor %s" % _code, "Resistors", "R", "R_%s" % _code, "10k", "Chip resistor, size %s" % _code, _simple("R"))
for _code in _CHIPS:
    add("Resistor %s (US symbol)" % _code, "Resistors", "R_US", "R_%s" % _code, "10k", "Chip resistor, size %s, drawn as a zigzag" % _code, _simple("R"))
for _name, _print, _text in (
    ("Resistor 1/8 W axial", "R_Axial_0204_P7.62mm", "Resistor with leads, 0204, holes 7.62 mm apart"), ("Resistor 1/4 W axial", "R_Axial_0207_P10.16mm", "Resistor with leads, 0207, holes 10.16 mm apart"),
    ("Resistor 1/2 W axial", "R_Axial_0309_P12.70mm", "Resistor with leads, 0309, holes 12.7 mm apart"), ("Resistor 1 W axial", "R_Axial_0414_P15.24mm", "Resistor with leads, 0414, holes 15.24 mm apart"),
    ("Resistor MELF 0207", "R_MELF_0207", "Resistor, MELF, 0207"), ("Resistor MiniMELF 0204", "R_MiniMELF_0204", "Resistor, MELF, 0204"), ("Resistor MicroMELF 0102", "R_MicroMELF_0102", "Resistor, MELF, 0102"),
):
    add(_name, "Resistors", "R", _print, "10k", _text, _simple("R"))
add("Trimmer 3296W", "Resistors", "R_Potentiometer", "Potentiometer_Trimmer_3296W", "10k", "Trimmer, 25 turns, screw on top (Bourns 3296W): 2 is the wiper")
add("Thermistor NTC 0603", "Resistors", "Thermistor_NTC", "R_0603", "10k", "NTC thermistor, chip 0603, 10 kOhm at 25 C")

for _code in _CHIPS[:7]:
    add("Capacitor %s" % _code, "Capacitors", "C", "C_%s" % _code, "100n", "Ceramic chip capacitor, size %s" % _code, _simple("C"))
for _name, _print, _value in (("Capacitor disc 2.5 mm", "C_Disc_D5.0mm_P2.50mm", "100n"), ("Capacitor disc 5 mm", "C_Disc_D5.0mm_P5.00mm", "100n"), ("Capacitor film 5 mm", "C_Box_7.2x2.5mm_P5.00mm", "100n"),
                              ("Capacitor film 10 mm", "C_Box_13x5mm_P10.00mm", "470n"), ("Capacitor film 15 mm", "C_Box_18x6mm_P15.00mm", "1u")):
    add(_name, "Capacitors", "C", _print, _value, "Capacitor with leads, %s apart" % _name.rpartition(" ")[0].rpartition(" ")[2] + " mm", _simple("C"))
for _size, _value in (("4mm_P1.50", "10u"), ("5mm_P2.00", "10u"), ("6.3mm_P2.50", "47u"), ("8mm_P3.50", "220u"), ("10mm_P5.00", "470u"), ("12.5mm_P5.00", "1000u"), ("16mm_P7.50", "2200u"), ("18mm_P7.50", "4700u")):
    add("Electrolytic capacitor %s" % _size.partition("_")[0].replace("mm", " mm"), "Capacitors", "CP", "CP_Radial_D%smm" % _size, _value, "Electrolytic capacitor with leads, diameter %s; pin 1 is +" % _size.partition("_")[0].replace("mm", " mm"), _simple("C"))
for _size, _value in (("4x5.4mm", "10u"), ("5x5.4mm", "22u"), ("6.3x5.4mm", "47u"), ("6.3x7.7mm", "100u"), ("8x10.2mm", "220u"), ("10x10.2mm", "470u")):
    add("Electrolytic capacitor SMD %s" % _size, "Capacitors", "CP", "CP_Elec_%s" % _size, _value, "Electrolytic capacitor, SMD can %s; pin 1 is +" % _size, _simple("C"))
for _size, _value in (("A_3216-18", "10u"), ("B_3528-21", "22u"), ("C_6032-28", "47u"), ("D_7343-31", "100u"), ("E_7343-43", "220u")):
    add("Tantalum capacitor %s" % _size[0], "Capacitors", "CP", "CP_Tantalum_%s" % _size, _value, "Tantalum capacitor, case %s; pin 1 is +" % _size.replace("_", ", EIA "), _simple("C"))

for _code in _CHIPS[1:7]:
    add("Inductor %s" % _code, "Inductors", "L", "L_%s" % _code, "10u", "Chip inductor, size %s" % _code, _simple("L"))
add("Inductor axial", "Inductors", "L", "L_Axial_7.0x3.0mm_P10.16mm", "100u", "Inductor with leads, 7 x 3 mm, holes 10.16 mm apart", _simple("L"))
for _code in _CHIPS[1:5]:
    add("Ferrite bead %s" % _code, "Inductors", "FerriteBead", "L_%s" % _code, "600R", "Ferrite bead, size %s, 600 Ohm at 100 MHz" % _code)
add("Transformer", "Inductors", "Transformer_1P_1S", "", "Transformer", "Transformer, one primary, one secondary: choose or make its package")
for _code in ("0402", "0603", "0805", "1206", "1812"):
    add("Fuse %s" % _code, "Protection", "Fuse", "Fuse_%s" % _code, "1A", "Chip fuse, size %s" % _code)

# ================================================================================================ diodes
for _code in _CHIPS[:6]:
    add("LED %s" % _code, "Optoelectronics", "LED", "LED_%s" % _code, "Red", "Chip LED, size %s, pad 1 is the cathode" % _code, LED_SPICE["Red"])
for _color in ("Green", "Blue", "Yellow", "White"):
    add("LED 0805 %s" % _color.lower(), "Optoelectronics", "LED", "LED_0805", _color, "Chip LED, size 0805, %s, pad 1 is the cathode" % _color.lower(), LED_SPICE[_color])
for _size in ("3mm", "5mm", "10mm"):
    add("LED %s" % _size.replace("mm", " mm"), "Optoelectronics", "LED", "LED_THT_%s" % _size, "Red", "Round LED with leads, %s; the short lead (pad 1) is the cathode" % _size.replace("mm", " mm"), LED_SPICE["Red"])
add("Photodiode 5 mm", "Optoelectronics", "D_Photo", "LED_THT_5mm", "Photodiode", "Photodiode in a 5 mm LED's case; pad 1 is the cathode")

_4148 = _diode("1N4148", "IS=4.35e-9 N=1.906 RS=0.65 BV=100 IBV=5u CJO=2p VJ=0.6 M=0.33 TT=5.8n")
real("1N4148", "Diodes", "D", "D_DO-35_P7.62mm", "Small signal diode, 100 V, 150 mA (some makers: 200 mA)", spice=_4148)
real("1N4148W", "Diodes", "D", "D_SOD-123", "Small signal diode, 100 V, 150 mA, SOD-123", spice=_4148)
real("1N4148WS", "Diodes", "D", "D_SOD-323", "Small signal diode, 75 V, 150 mA, SOD-323", spice=_4148)
_4007 = _diode("1N4007", "IS=7e-9 N=1.8 RS=0.034 BV=1000 IBV=5u CJO=15p VJ=0.7 M=0.4 TT=5u")
real("1N4001", "Diodes", "D", "D_DO-41_P10.16mm", "Rectifier, 50 V, 1 A", spice=_diode("1N4001", "IS=7e-9 N=1.8 RS=0.034 BV=50 IBV=5u CJO=25p VJ=0.7 M=0.4 TT=5u"))
real("1N4007", "Diodes", "D", "D_DO-41_P10.16mm", "Rectifier, 1000 V, 1 A", spice=_4007)
real("M7", "Diodes", "D", "D_SMA", "Rectifier, 1000 V, 1 A, SMA (1N4007 as SMD)", spice=_4007)
real("1N5408", "Diodes", "D", "D_DO-201AD_P15.24mm", "Rectifier, 1000 V, 3 A", spice=_diode("1N5408", "IS=2e-8 N=1.8 RS=0.012 BV=1000 IBV=5u CJO=50p VJ=0.7 M=0.4 TT=8u"))
_5819 = _diode("1N5819", "IS=4e-7 N=1.05 RS=0.05 BV=40 IBV=1m CJO=200p VJ=0.4 M=0.45 EG=0.69 XTI=2")
real("1N5819", "Diodes", "D_Schottky", "D_DO-41_P10.16mm", "Schottky diode, 40 V, 1 A", spice=_5819)
real("SS14", "Diodes", "D_Schottky", "D_SMA", "Schottky diode, 40 V, 1 A, SMA", spice=_5819)
real("SS34", "Diodes", "D_Schottky", "D_SMC", "Schottky diode, 40 V, 3 A, SMC", spice=_diode("SS34", "IS=2e-6 N=1.05 RS=0.02 BV=40 IBV=1m CJO=500p VJ=0.4 M=0.45 EG=0.69 XTI=2"))
for _name, _volt in (("BZT52C3V3", 3.3), ("BZT52C5V1", 5.1), ("BZT52C12", 12.0)):
    real(_name, "Diodes", "D_Zener", "D_SOD-123", "Zener diode, %g V, 0.5 W, SOD-123" % _volt, spice=_diode(_name, "IS=1e-14 N=1.05 RS=1 BV=%g IBV=5m NBV=%g CJO=200p" % (_volt, 15 if _volt < 5 else 4)))
for _name, _volt in (("1N4728A", 3.3), ("1N4733A", 5.1), ("1N4742A", 12.0)):
    real(_name, "Diodes", "D_Zener", "D_DO-41_P10.16mm", "Zener diode, %g V, 1 W" % _volt, spice=_diode(_name, "IS=1e-14 N=1.05 RS=0.5 BV=%g IBV=%s NBV=%g CJO=300p" % (_volt, {3.3: "76m", 5.1: "49m", 12.0: "21m"}[_volt], 13 if _volt < 5 else 4)))
real("SMAJ5.0CA", "Protection", "D_TVS", "D_SMA", "Suppressor diode for both directions, 5 V, 400 W, SMA")
real("SMBJ12CA", "Protection", "D_TVS", "D_SMB", "Suppressor diode for both directions, 12 V, 600 W, SMB")
real("USBLC6-2SC6", "Protection", "USBLC6-2", "SOT-23-6", "ESD protection for a USB pair and its supply", maker="STMicroelectronics")

# ================================================================================================ transistors
_N3904 = "IS=6.7e-15 BF=200 NF=1 VAF=75 IKF=0.07 ISE=6.7e-15 NE=1.5 BR=1 RB=10 RC=1 CJE=8p CJC=4p TF=0.4n TR=200n"
_P3906 = "IS=1.4e-15 BF=180 NF=1 VAF=20 IKF=0.08 BR=5 RB=10 RC=2.5 CJE=8p CJC=6p TF=0.5n TR=180n"
_N2222 = "IS=1.4e-14 BF=220 NF=1 VAF=75 IKF=0.3 ISE=1.4e-14 NE=1.5 BR=4 RB=10 RC=0.8 CJE=22p CJC=7p TF=0.45n TR=150n"
_BC847 = "IS=1.8e-14 BF=290 NF=1 VAF=60 IKF=0.1 BR=5 RB=20 RC=0.7 CJE=9p CJC=4p TF=0.5n TR=50n"
_BC857 = "IS=2e-14 BF=250 NF=1 VAF=35 IKF=0.08 BR=5 RB=20 RC=0.8 CJE=10p CJC=5p TF=0.8n TR=50n"
for _name, _order, _type, _print, _numbers, _text in (
    ("2N3904", "EBC", "NPN", "TO-92_Inline", _N3904, "40 V, 200 mA"), ("2N3906", "EBC", "PNP", "TO-92_Inline", _P3906, "40 V, 200 mA"),
    ("PN2222A", "EBC", "NPN", "TO-92_Inline", _N2222, "40 V, 600 mA"),
    ("BC547B", "CBE", "NPN", "TO-92_Inline", _BC847, "45 V, 100 mA"), ("BC557B", "CBE", "PNP", "TO-92_Inline", _BC857, "45 V, 100 mA"),
    ("MMBT3904", "BEC", "NPN", "SOT-23", _N3904, "40 V, 200 mA, SOT-23"), ("MMBT3906", "BEC", "PNP", "SOT-23", _P3906, "40 V, 200 mA, SOT-23"),
    ("MMBT2222A", "BEC", "NPN", "SOT-23", _N2222, "40 V, 600 mA, SOT-23"),
    ("BC847B", "BEC", "NPN", "SOT-23", _BC847, "45 V, 100 mA, SOT-23"), ("BC857B", "BEC", "PNP", "SOT-23", _BC857, "45 V, 100 mA, SOT-23"),
    ("TIP31C", "BCE", "NPN", "TO-220-3_Vertical", "IS=5e-12 BF=60 NF=1 VAF=80 IKF=3 BR=5 RB=1 RC=0.1 CJE=400p CJC=120p TF=50n TR=1u", "100 V, 3 A, TO-220"),
    ("TIP32C", "BCE", "PNP", "TO-220-3_Vertical", "IS=5e-12 BF=60 NF=1 VAF=60 IKF=3 BR=5 RB=1 RC=0.1 CJE=400p CJC=180p TF=50n TR=1u", "100 V, 3 A, TO-220"),
):
    real(_name, "Transistors", "Q_%s_%s" % (_type, _order), _print, "%s transistor, %s" % (_type, _text), spice=_bipolar(_name, _order, _numbers, _type))
for _name, _order, _type, _print, _numbers, _text in (
    ("2N7002", "GSD", "NMOS", "SOT-23", "VTO=2.1 KP=0.06 LAMBDA=0.01 RD=0.5 RS=0.3 CBD=25p CGSO=3e-7 CGDO=5e-8 IS=1e-14", "60 V, 115 mA"),
    ("BSS138", "GSD", "NMOS", "SOT-23", "VTO=1.3 KP=0.15 LAMBDA=0.01 RD=0.4 RS=0.2 CBD=20p CGSO=2.5e-7 CGDO=6e-8 IS=1e-14", "50 V, 220 mA, for 3 V levels"),
    ("AO3400A", "GSD", "NMOS", "SOT-23", "VTO=1.05 KP=15 LAMBDA=0.01 RD=0.012 RS=0.005 CBD=100p CGSO=5.5e-6 CGDO=5e-7 IS=1e-12", "30 V, 5.7 A, for 3 V levels"),
    ("AO3401A", "GSD", "PMOS", "SOT-23", "VTO=-0.9 KP=8 LAMBDA=0.01 RD=0.025 RS=0.01 CBD=80p CGSO=6e-6 CGDO=5.5e-7 IS=1e-12", "-30 V, -4 A, for 3 V levels"),
    ("2N7000", "SGD", "NMOS", "TO-92_Inline", "VTO=2.1 KP=0.1 LAMBDA=0.01 RD=0.5 RS=0.3 CBD=25p CGSO=4e-7 CGDO=5e-8 IS=1e-14", "60 V, 200 mA"),
    ("BS170", "DGS", "NMOS", "TO-92_Inline", "VTO=2.1 KP=0.2 LAMBDA=0.01 RD=0.3 RS=0.2 CBD=30p CGSO=4e-7 CGDO=7e-8 IS=1e-14", "60 V, 500 mA"),
    ("IRF540N", "GDS", "NMOS", "TO-220-3_Vertical", "VTO=3.3 KP=25 LAMBDA=0.005 RD=0.03 RS=0.005 CBD=1n CGSO=1.9e-5 CGDO=4e-7 IS=1e-12", "100 V, 33 A"),
    ("IRLZ44N", "GDS", "NMOS", "TO-220-3_Vertical", "VTO=1.7 KP=40 LAMBDA=0.005 RD=0.013 RS=0.004 CBD=1.5n CGSO=1.6e-5 CGDO=1.5e-6 IS=1e-12", "55 V, 47 A, for 5 V levels"),
    ("IRF9540N", "GDS", "PMOS", "TO-220-3_Vertical", "VTO=-3.3 KP=12 LAMBDA=0.005 RD=0.08 RS=0.01 CBD=1n CGSO=1.2e-5 CGDO=2.4e-6 IS=1e-12", "-100 V, -23 A"),
):
    real(_name, "Transistors", "Q_%s_%s" % (_type, _order), _print, "%s-channel MOSFET, %s" % (_type[0], _text), spice=_mosfet(_name, _order, _numbers, _type))

# ================================================================================================ amplifiers
_DUAL = ([(3, 2, 1), (5, 6, 7)], 8, 4)
_QUAD = ([(3, 2, 1), (5, 6, 7), (10, 9, 8), (12, 13, 14)], 4, 11)
_EIGHT = {"SOIC-8": "SOIC-8", "DIP-8": "DIP-8"}
_FOURTEEN = {"SOIC-14": "SOIC-14", "DIP-14": "DIP-14"}
real("LM358", "Amplifiers", "OpAmp_Dual", _EIGHT, "Two operational amplifiers, 3 to 32 V, input down to V-", spice=_amplifier("LM358", 2, 100, 0.7e6, 1.5, 0.02, 0.35e-3, _DUAL, 45e-9))
real("LM324", "Amplifiers", "OpAmp_Quad", _FOURTEEN, "Four operational amplifiers, 3 to 32 V, input down to V-", spice=_amplifier("LM324", 4, 100, 1.2e6, 1.5, 0.02, 0.18e-3, _QUAD, 45e-9))
real("TL072", "Amplifiers", "OpAmp_Dual", _EIGHT, "Two operational amplifiers, JFET inputs, low noise, 3 MHz", spice=_amplifier("TL072", 2, 106, 3e6, 1.5, 1.5, 1.4e-3, _DUAL))
real("TL074", "Amplifiers", "OpAmp_Quad", _FOURTEEN, "Four operational amplifiers, JFET inputs, low noise, 3 MHz", spice=_amplifier("TL074", 4, 106, 3e6, 1.5, 1.5, 1.4e-3, _QUAD))
real("NE5532", "Amplifiers", "OpAmp_Dual", _EIGHT, "Two operational amplifiers for audio, low noise, 10 MHz", spice=_amplifier("NE5532", 2, 100, 10e6, 2.0, 2.0, 4e-3, _DUAL, -200e-9))
real("MCP6002", "Amplifiers", "OpAmp_Dual", _EIGHT, "Two operational amplifiers, 1.8 to 6 V, rail to rail, 1 MHz", maker="Microchip", spice=_amplifier("MCP6002", 2, 112, 1e6, 0.02, 0.02, 0.1e-3, _DUAL))
real("MCP6001", "Amplifiers", "OpAmp_Single_SOT-23-5", "SOT-23-5", "Operational amplifier, 1.8 to 6 V, rail to rail, 1 MHz, SOT-23-5", maker="Microchip", spice=_amplifier("MCP6001", 1, 112, 1e6, 0.02, 0.02, 0.1e-3, ([(3, 4, 1)], 5, 2)))
real("LM741", "Amplifiers", "OpAmp_Single_741", {"DIP-8": "DIP-8"}, "Operational amplifier, the classic, +-5 to +-18 V, 1.5 MHz", spice=_amplifier("LM741", 1, 106, 1.5e6, 1.5, 1.5, 1.7e-3, ([(3, 2, 6)], 7, 4), -80e-9))
# (LM393: the pins of every dual op amp of 8 pins)
real("LM393", "Amplifiers", "Comparator_Dual_OC", _EIGHT, "Two comparators with open collector outputs", spice=behaviour.comparator("LM393", *_DUAL, 0.4e-3))
real("LM339", "Amplifiers", "Comparator_Quad_OC", _FOURTEEN, "Four comparators with open collector outputs", spice=behaviour.comparator("LM339", [(5, 4, 2), (7, 6, 1), (9, 8, 14), (11, 10, 13)], 3, 12, 0.8e-3))

# ================================================================================================ supplies
# (each: volts, least drop in to out at 1 A, limit A, own current A, line V/V, load ohm)
for _volt in ("3.3", "5.0", "1.8"):
    real("AMS1117-%s" % _volt, "Regulators", "Regulator_GND_OUT_IN", "SOT-223", "Voltage regulator, %s V, 1 A, low drop, SOT-223" % _volt, spice=behaviour.regulator("AMS1117_%s" % _volt.replace(".", "V"), (3, 1, 2), float(_volt), 1.15, 1.5, 5e-3, 1.5e-4, 0.005))
real("AMS1117-ADJ", "Regulators", "Regulator_ADJ_OUT_IN", "SOT-223", "Voltage regulator, adjustable, 1 A, low drop, SOT-223", spice=behaviour.regulator("AMS1117_ADJ", (3, 1, 2), 1.25, 1.15, 1.5, 5e-3, 1.2e-4, 0.002, adjust=60e-6))
for _name, _text in (("LM7805", "5 V"), ("LM7809", "9 V"), ("LM7812", "12 V")):
    _volts = float(_text[:-2])
    real(_name, "Regulators", "Regulator_IN_GND_OUT", "TO-220-3_Vertical", "Voltage regulator, %s, 1.5 A, TO-220" % _text, spice=behaviour.regulator(_name, (1, 2, 3), _volts, 2.0, 2.2, 5e-3, 3.4e-5 * _volts, 0.002 * _volts))
for _name, _text in (("LM7905", "-5 V"), ("LM7912", "-12 V")):
    _volts = float(_text[:-2])
    real(_name, "Regulators", "Regulator_GND_IN_OUT", "TO-220-3_Vertical", "Voltage regulator, negative, %s, 1.5 A, TO-220" % _text, spice=behaviour.regulator(_name, (2, 1, 3), _volts, 1.1, 2.1, 2e-3, -6e-5 * _volts, -0.002 * _volts))
real("LM317", "Regulators", "Regulator_ADJ_OUT_IN", {"TO-220": "TO-220-3_Vertical", "SOT-223": "SOT-223"}, "Voltage regulator, adjustable from 1.25 to 37 V, 1.5 A", spice=behaviour.regulator("LM317", (3, 1, 2), 1.25, 2.0, 2.2, 3.5e-3, 1.25e-4, 0.001, adjust=50e-6))
real("AP2112K-3.3", "Regulators", "Regulator_AP2112K", "SOT-23-5", "Voltage regulator, 3.3 V, 600 mA, low drop, with enable", maker="Diodes Incorporated",
     spice=behaviour.regulator("AP2112K_3V3", (1, 2, 5), 3.3, 0.25, 1.0, 55e-6, 3e-4, 0.01, enable=3))
for _volt in ("3.3", "5.0"):
    real("LM2596S-%s" % _volt, "Regulators", "LM2596-Fixed", "TO-263-5_D2PAK", "Step-down converter, %s V, 3 A, 150 kHz" % _volt)
real("TL431", "Regulators", "TL431", "TO-92_Inline", "Adjustable shunt reference, 2.5 V", spice=behaviour.reference())
real("MCP73831-2", "Regulators", "MCP73831", "SOT-23-5", "Charger for one Li-ion cell, 4.2 V, up to 500 mA", maker="Microchip")
real("TP4056", "Regulators", "TP4056", "HSOP-8", "Charger for one Li-ion cell, 4.2 V, up to 1 A")

# ================================================================================================ logic, timer, drivers
for _number, _text in (("00", "Four NAND gates, 2 inputs"), ("02", "Four NOR gates, 2 inputs"), ("04", "Six inverters"), ("08", "Four AND gates, 2 inputs"), ("14", "Six inverters, Schmitt trigger"),
                       ("32", "Four OR gates, 2 inputs"), ("74", "Two D flip-flops"), ("86", "Four XOR gates, 2 inputs"), ("125", "Four 3-state buffers")):
    real("74HC%s" % _number, "Logic", "74x%s" % _number, _FOURTEEN, _text, spice=behaviour.gates(_number) if _number in behaviour.GATES else None)
for _number, _text in (("138", "Decoder 3 to 8"), ("165", "Shift register, parallel in, serial out"), ("595", "Shift register, serial in, parallel out, with latch")):
    real("74HC%s" % _number, "Logic", "74x%s" % _number, {"SOIC-16": "SOIC-16", "DIP-16": "DIP-16"}, _text)
real("74HC245", "Logic", "74x245", {"SOIC-20": "SOIC-20W", "TSSOP-20": "TSSOP-20", "DIP-20": "DIP-20"}, "Transceiver, 8 bits, 3-state")
real("NE555", "Timers", "NE555", _EIGHT, "Timer 555, 4.5 to 16 V", spice=behaviour.timer())
real("DS1307", "Timers", "DS1307", _EIGHT, "Clock with calendar, I2C", maker="Analog Devices")
real("ULN2003A", "Drivers", "ULN2003", {"SOIC-16": "SOIC-16", "DIP-16": "DIP-16"}, "Seven Darlington drivers, 50 V, 500 mA, with diodes for relays")
real("L293D", "Drivers", "L293D", {"DIP-16": "DIP-16"}, "Four half H-bridges, 600 mA, with diodes")
real("PC817", "Optoelectronics", "Optocoupler_PC817", "DIP-4", "Optocoupler, transistor output", maker="Sharp")

# ================================================================================================ microcontrollers, memories, interfaces
real("ATmega328P-PU", "Microcontrollers", "ATmega328P-DIP", "DIP-28", "Microcontroller, 8 bits, 32 kB, 20 MHz, DIP-28 (Arduino Uno)", value="ATmega328P", maker="Microchip")
real("ATmega328P-AU", "Microcontrollers", "ATmega328P-TQFP", "TQFP-32_7x7mm_P0.8mm", "Microcontroller, 8 bits, 32 kB, 20 MHz, TQFP-32", value="ATmega328P", maker="Microchip")
real("ATtiny85-20PU", "Microcontrollers", "ATtiny85", "DIP-8", "Microcontroller, 8 bits, 8 kB, DIP-8", value="ATtiny85", maker="Microchip")
real("ATtiny85-20SU", "Microcontrollers", "ATtiny85", "SOIC-8_5.3x5.3mm", "Microcontroller, 8 bits, 8 kB, SOIC-8, 5.3 mm wide", value="ATtiny85", maker="Microchip")
real("STM32F103C8T6", "Microcontrollers", "STM32F103C8T", "LQFP-48_7x7mm_P0.5mm", "Microcontroller, Cortex-M3, 72 MHz, 64 kB, LQFP-48", maker="STMicroelectronics")
real("RP2040", "Microcontrollers", "RP2040", "QFN-56_7x7mm_P0.4mm", "Microcontroller, two Cortex-M0+, 133 MHz, 264 kB RAM, QFN-56", maker="Raspberry Pi")
real("ESP32-WROOM-32E", "Microcontrollers", "ESP32-WROOM-32E", "ESP32-WROOM-32E", "Wi-Fi and Bluetooth module, two cores, 240 MHz", maker="Espressif")
real("24LC256", "Memories", "24LC256", _EIGHT, "EEPROM, 256 kbit, I2C", maker="Microchip")
real("W25Q128JVS", "Memories", "W25Q", "SOIC-8_5.3x5.3mm", "Flash memory, 128 Mbit, quad SPI, SOIC-8, 5.3 mm wide", maker="Winbond")
real("CH340G", "Interfaces", "CH340G", "SOIC-16", "USB to serial converter, needs a 12 MHz crystal", maker="WCH")
real("CH340C", "Interfaces", "CH340C", "SOIC-16", "USB to serial converter, no crystal needed", maker="WCH")
real("FT232RL", "Interfaces", "FT232RL", "SSOP-28", "USB to serial converter, SSOP-28", maker="FTDI")
real("MAX232", "Interfaces", "MAX232", {"SOIC-16": "SOIC-16", "DIP-16": "DIP-16"}, "RS-232 driver and receiver, two each, 5 V")
real("PCF8574", "Interfaces", "PCF8574", {"DIP-16": "DIP-16", "SOIC-16W": "SOIC-16W"}, "8 inputs / outputs on I2C")
real("MCP3008", "Interfaces", "MCP3008", {"DIP-16": "DIP-16", "SOIC-16": "SOIC-16"}, "Analog to digital converter, 10 bits, 8 channels, SPI", maker="Microchip")
real("LM35", "Sensors", "Sensor_VS_OUT_GND", "TO-92_Inline", "Temperature sensor, 10 mV per degree C")
real("TMP36", "Sensors", "Sensor_VS_OUT_GND", "TO-92_Inline", "Temperature sensor, 10 mV per degree C, 750 mV at 25 C", maker="Analog Devices")
real("DS18B20", "Sensors", "DS18B20", "TO-92_Inline", "Temperature sensor, 1-Wire, 12 bits", maker="Analog Devices")

# ================================================================================================ crystals, switches, relay, battery
for _name, _symbol, _print, _value in (
    ("Crystal HC-49/U", "Crystal", "Crystal_HC-49U_Vertical", "16MHz"), ("Crystal HC-49/US", "Crystal", "Crystal_HC-49US_Vertical", "16MHz"), ("Crystal 3225", "Crystal_GND24", "Crystal_SMD_3225-4Pin", "12MHz"),
    ("Crystal 2520", "Crystal_GND24", "Crystal_SMD_2520-4Pin", "24MHz"), ("Crystal 2016", "Crystal_GND24", "Crystal_SMD_2016-4Pin", "40MHz"), ("Crystal 5032", "Crystal", "Crystal_SMD_5032-2Pin", "8MHz"), ("Crystal 32.768 kHz 3215", "Crystal", "Crystal_SMD_3215-2Pin", "32.768kHz"),
):
    add(_name, "Crystals", _symbol, _print, _value, "Quartz crystal" + (", 4 pads: 1 and 3 the crystal, 2 and 4 to ground" if _symbol != "Crystal" else ""))
add("Push button 6 x 6 mm", "Switches", "SW_Push", "SW_Push_6x6mm", "Push", "Push button with 4 leads, 6 x 6 mm")
add("Push button 6 x 6 mm SMD", "Switches", "SW_Push", "SW_Push_SMD_6x6mm", "Push", "Push button, SMD, 6 x 6 mm")
add("Slide switch", "Switches", "SW_SPDT", "SW_Slide_SPDT_P2.00mm", "SPDT", "Slide switch, change-over, pins 2.0 mm apart (C&K OS102011MS2Q); pin 2 is common")
add("Slide switch 2.5 mm", "Switches", "SW_SPDT", "SW_Slide_SPDT_P2.50mm", "SPDT", "Slide switch, change-over, pins 2.5 mm apart; pin 2 is common")
add("Relay SRD size", "Switches", "Relay_SPDT", "Relay_SPDT_SRD", "SRD-05VDC", "Relay, change-over, 10 A, SRD size: which of the two contacts 3 and 4 closes, please compare with the data sheet of your relay",
    source="Places compared with KiCad 10's library only (Sanyou SRD, form C): one source, so no maker's name is given.")
add("Coin cell CR2032 holder", "Power", "Battery_Cell", "BatteryHolder_CR2032_SMD", "CR2032", "Retainer for a CR2032, SMD (Keystone 3034 kind); pin 1 is +")

# ================================================================================================ connectors
for _rows in (1, 2):
    for _each in range(1 if _rows == 1 else 2, 21):
        _name = "%dx%02d" % (_rows, _each)
        add("Pin header %s" % _name, "Connectors", "Conn_%02dx%02d" % (_rows, _each), "PinHeader_%s_2.54mm" % _name, "Header %s" % _name, "Pin header, %d x %d, 2.54 mm pitch" % (_rows, _each))
        add("Pin socket %s" % _name, "Connectors", "Conn_%02dx%02d" % (_rows, _each), "PinSocket_%s_2.54mm" % _name, "Socket %s" % _name, "Pin socket (female header), %d x %d, 2.54 mm pitch" % (_rows, _each))
for _pitch in ("2.00", "1.27"):
    for _rows in (1, 2):
        for _each in range(2, 11):
            _name = "%dx%02d" % (_rows, _each)
            add("Pin header %s %s mm" % (_name, _pitch), "Connectors", "Conn_%02dx%02d" % (_rows, _each), "PinHeader_%s_%smm" % (_name, _pitch), "Header %s" % _name, "Pin header, %d x %d, %s mm pitch" % (_rows, _each, _pitch))
for _pins in range(2, 13):
    add("Screw terminal %d" % _pins, "Connectors", "Screw_Terminal_01x%02d" % _pins, "TerminalBlock_1x%02d_P5.08mm" % _pins, "Terminal 1x%02d" % _pins, "Screw terminal, %d poles, 5.08 mm" % _pins)
    add("JST PH %d pins" % _pins, "Connectors", "Conn_01x%02d" % _pins, "JST_PH_B%dB-PH-K_1x%02d_P2.00mm_Vertical" % (_pins, _pins), "JST PH %d" % _pins, "JST PH header, %d pins, 2.0 mm pitch, standing" % _pins, fields={"MPN": "B%dB-PH-K-S" % _pins, "Manufacturer": "JST"})
    add("JST XH %d pins" % _pins, "Connectors", "Conn_01x%02d" % _pins, "JST_XH_B%dB-XH-A_1x%02d_P2.50mm_Vertical" % (_pins, _pins), "JST XH %d" % _pins, "JST XH header, %d pins, 2.5 mm pitch, standing" % _pins, fields={"MPN": "B%dB-XH-A" % _pins, "Manufacturer": "JST"})
real("USB-C receptacle", "Connectors", "USB_C_Receptacle_16P", "USB_C_Receptacle_16Pin", "USB-C receptacle for USB 2.0 and power, 16 contacts (HRO TYPE-C-31-M-12 kind)", value="USB-C")
add("DC barrel jack", "Connectors", "Barrel_Jack_Switch", "BarrelJack_2.1x5.5mm_Horizontal", "DC jack", "DC barrel jack, 2.1 x 5.5 mm: 1 the tip, 2 the sleeve, 3 the switch")

# ================================================================================================ marks, power symbols
for _name, _print in (("Test point 1 mm", "TestPoint_D1.0mm"), ("Test point 1.5 mm", "TestPoint_D1.5mm"), ("Test point 2 mm", "TestPoint_D2.0mm"), ("Test point hole", "TestPoint_THT_D2.0mm_Drill1.0mm")):
    add(_name, "Marks", "TestPoint", _print, "TestPoint", "Test point")
for _screw, _drill in (("M2", "2.2"), ("M2.5", "2.7"), ("M3", "3.2"), ("M4", "4.3")):
    add("Mounting hole %s" % _screw, "Marks", "MountingHole", "MountingHole_%s_%smm" % (_screw, _drill), _screw, "Hole for an %s screw, not plated" % _screw)
    add("Mounting hole %s with pad" % _screw, "Marks", "MountingHole_Pad", "MountingHole_%s_%smm_Pad" % (_screw, _drill), _screw, "Hole for an %s screw, plated, with a pad" % _screw)
add("Fiducial 1 mm", "Marks", "Fiducial", "Fiducial_1.0mm_Mask2.0mm", "Fiducial", "Mark for the placing machine")

for _net in ("GND", "GNDA", "VSS", "+5V", "+3V3", "VCC", "VDD", "+1V8", "+2V5", "+9V", "+12V", "+24V", "VBUS", "+BATT", "-12V", "PWR_FLAG"):
    add(_net, "Power symbols", _net, "", _net, "Power symbol" if _net != "PWR_FLAG" else "Tells the rule check that this net is fed from outside")
