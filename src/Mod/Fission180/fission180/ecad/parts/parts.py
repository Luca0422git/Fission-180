# SPDX-License-Identifier: LGPL-2.1-or-later
"""The parts a person places: a symbol with a package, a value, what it is for and where its pins are from.

`Part.spice`: {"device": "R" | "C" | "L" | "D" | "Q" | "M" | "X", "pins": [symbol pin numbers in the order of SPICE's nodes],
"value": the text for R, C, L ("{value}": the part's own), "model": a name, "card": its ".model" or ".subckt" text}."""

from .. import model as m

LIBRARY = "Fission180"
PARTS = []


def _id(name):
    return "%s:%s" % (LIBRARY, name) if name else ""


def add(name, category, symbol, footprint="", value="", description="", **more):
    PARTS.append(
        m.Part(name=name, category=category, symbol=_id(symbol), footprint=_id(footprint), value=value or name, description=description, **more)
    )


R_SPICE = {"device": "R", "pins": ["1", "2"], "value": "{value}"}
LED_SPICE = {
    "device": "D", "pins": ["2", "1"], "model": "FISSION_LED_RED",
    "card": ".model FISSION_LED_RED D(IS=1e-18 N=1.93 RS=4 BV=5 IBV=10u CJO=15p EG=1.9)",
}

for _code in ("0201", "0402", "0603", "0805", "1206", "1210", "1812", "2010", "2512"):
    add("Resistor %s" % _code, "Resistors", "R", "R_%s" % _code, "10k", "Chip resistor, size %s" % _code, spice=dict(R_SPICE))
    add("Resistor %s (US symbol)" % _code, "Resistors", "R_US", "R_%s" % _code, "10k", "Chip resistor, size %s, drawn as a zigzag" % _code, spice=dict(R_SPICE))

for _code in ("0402", "0603", "0805", "1206"):
    add("LED %s" % _code, "Optoelectronics", "LED", "LED_%s" % _code, "Red", "Chip LED, size %s, pad 1 is the cathode" % _code, spice=dict(LED_SPICE))
for _size in ("3mm", "5mm", "10mm"):
    add("LED %s" % _size.replace("mm", " mm"), "Optoelectronics", "LED", "LED_THT_%s" % _size, "Red", "Round LED with leads, %s" % _size.replace("mm", " mm"), spice=dict(LED_SPICE))

for _rows in (1, 2):
    for _each in range(1 if _rows == 1 else 2, 21):
        _name = "%dx%02d" % (_rows, _each)
        add("Pin header %s" % _name, "Connectors", "Conn_%02dx%02d" % (_rows, _each), "PinHeader_%s_2.54mm" % _name, "Header %s" % _name, "Pin header, %d x %d, 2.54 mm pitch" % (_rows, _each))

for _net in ("GND", "GNDA", "VSS", "+5V", "+3V3", "VCC", "VDD", "+1V8", "+2V5", "+9V", "+12V", "+24V", "VBUS", "+BATT", "-12V", "PWR_FLAG"):
    add(_net, "Power symbols", _net, "", _net, "Power symbol" if _net != "PWR_FLAG" else "Tells the rule check that this net is fed from outside")
