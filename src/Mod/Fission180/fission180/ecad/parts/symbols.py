# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's own schematic symbols, drawn by code: make("R") -> model.Symbol, names() -> all of them.

Library frame: y UP. Pins end on a 1.27 mm (50 mil) grid. Everything is Fission 180's own drawing, after the signs of
IEC 60617 (and the zigzag of ANSI Y32 for "R_US")."""

import math

from .. import model as m
from ..units import nm

LIBRARY = "Fission180"
GRID = 1.27
LINE = 0.254  # a body's outline
THIN = 0.0  # the sheet's default

# no-tr: begin (a symbol's own description and search words go into files; what a person reads of a part is in parts.py)
MAKERS = {}  # {symbol name: function without arguments}


def names():
    return list(MAKERS)


def make(name):
    """A new Symbol."""
    return MAKERS[name]()


class Sketch:
    """A symbol being drawn; mm, y up."""

    def __init__(self, name, letter, description="", keywords="", value=None, power=""):
        self.made = m.Symbol(name=name, library=LIBRARY, power=power)
        self.words = (letter, name if value is None else value, description, keywords)
        self.unit = 0
        self.places = {}

    # -- lines
    def line(self, *points, width=LINE, fill="", closed=False):
        points = [(nm(x), nm(y)) for x, y in points]
        if closed:
            points.append(points[0])
        self.made.graphics.append(m.Graphic(kind="polyline", points=points, width=nm(width), fill=fill, unit=self.unit))

    def rect(self, x1, y1, x2, y2, fill="background", width=LINE):
        self.made.graphics.append(m.Graphic(kind="rect", points=[(nm(x1), nm(y1)), (nm(x2), nm(y2))], width=nm(width), fill=fill, unit=self.unit))

    def circle(self, x, y, radius, fill="", width=LINE):
        self.made.graphics.append(m.Graphic(kind="circle", points=[(nm(x), nm(y)), (nm(x + radius), nm(y))], width=nm(width), fill=fill, unit=self.unit))

    def arc(self, x, y, radius, start, end, width=LINE, fill=""):
        """Degrees counter-clockwise from the right."""
        turns = (start, (start + end) / 2, end)
        points = [(nm(x + radius * math.cos(math.radians(a))), nm(y + radius * math.sin(math.radians(a)))) for a in turns]
        self.made.graphics.append(m.Graphic(kind="arc", points=points, width=nm(width), fill=fill, unit=self.unit))

    def text(self, x, y, text, size=1.27):
        self.made.graphics.append(m.Graphic(kind="text", points=[(nm(x), nm(y))], text=text, unit=self.unit, style=m.TextStyle(height=nm(size), width=nm(size))))

    def arrow(self, x1, y1, x2, y2, head=0.9, width=LINE):
        """A line with a filled head at its second end."""
        turn = math.atan2(y2 - y1, x2 - x1)
        c, s = math.cos(turn), math.sin(turn)
        base = (x2 - head * c, y2 - head * s)
        self.line((x1, y1), base, width=width)
        side = head * 0.4
        self.line((x2, y2), (base[0] - side * s, base[1] + side * c), (base[0] + side * s, base[1] - side * c), width=THIN, fill="solid", closed=True)

    # -- pins and texts
    def pin(self, number, name, x, y, angle, length=2.54, kind="passive", shape="line", hidden=False):
        """(x, y): where the wire joins; angle: the way from there to the body."""
        self.made.pins.append(
            m.Pin(number=str(number), name=name, x=nm(x), y=nm(y), angle=angle, length=nm(length), kind=kind, shape=shape, hidden=hidden, unit=self.unit)
        )

    def at(self, name, x, y, justify="", angle=0, hidden=None):
        """The place of the "Reference" or "Value"."""
        self.places[name] = (x, y, justify, angle, hidden)

    def finish(self, names=True, numbers=True, offset=None, **more):
        """`names`, `numbers`: pin names and numbers are shown."""
        made = self.made
        made.pin_names_hidden, made.pin_numbers_hidden = not names, not numbers
        if offset is not None:
            made.pin_name_offset = nm(offset)
        letter, value, description, keywords = self.words
        for name, text in (("Reference", letter), ("Value", value)):
            x, y, justify, angle, hidden = self.places.get(name, (0, 0, "", 0, None))
            made.fields.append(m.Field(name, text, nm(x), nm(y), angle, hidden=bool(hidden), style=m.TextStyle(justify=justify)))
        for name, text in (("Footprint", ""), ("Datasheet", ""), ("Description", description), ("ki_keywords", keywords)):
            made.fields.append(m.Field(name, text, hidden=True))
        for key, value in more.items():
            setattr(made, key, value)
        return made


def symbol(name):
    """Puts a function that returns a Symbol on the list."""

    def put(function):
        MAKERS[name] = function
        return function

    return put


# ------------------------------------------------------------------------------------------------ passives
def _upright(name, letter, title, keywords, draw, reach=2.54, side=2.032, polar=False):
    """A part with two pins, 1 above and 2 below; draw(sketch) draws between y = -reach and reach."""

    def build():
        s = Sketch(name, letter, title, keywords)
        draw(s)
        s.pin(1, "+" if polar else "", 0, 3.81, 270, 3.81 - reach)
        s.pin(2, "-" if polar else "", 0, -3.81, 90, 3.81 - reach)
        s.at("Reference", side, 1.27, "left")
        s.at("Value", side, -1.27, "left")
        return s.finish(names=False, numbers=False, offset=0)

    MAKERS[name] = build


def _zigzag(s):
    points = [(0, 2.54)]
    for k in range(6):
        points.append((1.016 if k % 2 == 0 else -1.016, 2.1167 - k * 0.84667))
    s.line(*points, (0, -2.54))


_upright("R", "R", "Resistor", "R res resistor", lambda s: s.rect(-1.016, -2.54, 1.016, 2.54, fill=""))
_upright("R_US", "R", "Resistor, US drawing", "R res resistor", _zigzag)


# ------------------------------------------------------------------------------------------------ diodes
def _diode(s, solid=False):
    """Cathode left at x = -1.27, anode right."""
    s.line((-1.27, 1.27), (-1.27, -1.27))
    s.line((1.27, 1.27), (1.27, -1.27), (-1.27, 0), closed=True, fill="solid" if solid else "")
    s.line((-1.27, 0), (1.27, 0), width=THIN)


def _light(s, away=True):
    """Two small arrows, up and to the left."""
    for x in (-0.3, 0.9):
        if away:
            s.arrow(x, 1.6, x - 1.2, 2.8, 0.7, 0.15)
        else:
            s.arrow(x - 1.2, 2.8, x, 1.6, 0.7, 0.15)


def _two_pole(name, letter, title, keywords, draw, first="K", second="A", up=2.54):
    """A part with two pins, 1 left and 2 right."""

    def build():
        s = Sketch(name, letter, title, keywords)
        draw(s)
        s.pin(1, first, -3.81, 0, 0, 2.54)
        s.pin(2, second, 3.81, 0, 180, 2.54)
        s.at("Reference", 0, up)
        s.at("Value", 0, -2.54)
        return s.finish(names=False, numbers=False, offset=1.016)

    MAKERS[name] = build


def _led(s):
    _diode(s)
    _light(s)


_two_pole("LED", "D", "Light emitting diode: pin 1 cathode, pin 2 anode", "LED diode light", _led, up=4.064)


def _plates(s, curved=False):
    s.line((-2.032, 0.508), (2.032, 0.508), width=0.508)
    if curved:
        s.arc(0, -4.1, 3.6, 57, 123, width=0.508)
    else:
        s.line((-2.032, -0.508), (2.032, -0.508), width=0.508)


def _plates_polar(s):
    s.rect(-2.032, 0.254, 2.032, 0.762, fill="")
    s.rect(-2.032, -0.762, 2.032, -0.254, fill="solid")
    s.line((-1.778, 2.286), (-0.762, 2.286), width=THIN)
    s.line((-1.27, 1.778), (-1.27, 2.794), width=THIN)


def _coil(s, x=0.0, start=2.54, turns=4, right=True):
    for k in range(turns):
        y = start - 0.635 - k * 1.27
        if right:
            s.arc(x, y, 0.635, -90, 90)
        else:
            s.arc(x, y, 0.635, 90, 270)


def _bead(s):
    s.line((-1.8, 0.4), (-0.6, 2.4), (1.8, 1.0), (0.6, -1.0 - 1.4), (-1.8, 0.4 - 1.4), (-1.8, 0.4))
    s.line((0, 2.54), (0, 1.3), width=THIN)
    s.line((0, -2.54), (0, -1.3), width=THIN)


def _fuse(s):
    s.rect(-0.762, -2.54, 0.762, 2.54, fill="")
    s.line((0, 2.54), (0, -2.54), width=THIN)


def _quartz(s):
    s.rect(-2.54, -1.143, 2.54, 1.143, fill="")
    for y in (1.905, -1.905):
        s.line((-1.905, y), (1.905, y), width=0.508)
        s.line((0, y), (0, math.copysign(2.54, y)), width=THIN)


def _cell(s):
    s.line((-2.032, 0.508), (2.032, 0.508), width=0.254)
    s.line((-1.016, -0.508), (1.016, -0.508), width=0.762)
    s.line((0, 0.508), (0, 2.54), width=THIN)
    s.line((0, -0.508), (0, -2.54), width=THIN)
    s.line((0.762, 1.778), (1.778, 1.778), width=THIN)
    s.line((1.27, 1.27), (1.27, 2.286), width=THIN)


def _hot(s):
    s.rect(-1.016, -2.54, 1.016, 2.54, fill="")
    s.line((-2.54, -2.54), (-1.778, -2.54), (2.032, 2.54), width=THIN)
    s.text(-2.54, 1.524, "T", 1.0)


_upright("C", "C", "Capacitor, not polarised", "C cap capacitor", _plates, reach=0.508, side=2.54)
_upright("CP", "C", "Capacitor, polarised: pin 1 is +", "C cap capacitor polarised electrolytic tantalum", _plates_polar, reach=0.762, side=2.54, polar=True)
_upright("L", "L", "Inductor", "L inductor coil choke", _coil, side=1.27)
_upright("FerriteBead", "FB", "Ferrite bead", "FB ferrite bead filter emi", _bead, side=2.54)
_upright("Fuse", "F", "Fuse", "F fuse", _fuse, side=1.778)
_upright("Crystal", "Y", "Crystal, two pins", "Y quartz crystal", _quartz, side=3.302)
_upright("Battery_Cell", "BT", "Battery cell: pin 1 is +", "BT battery cell", _cell, side=2.794, polar=True)
_upright("Thermistor_NTC", "TH", "Thermistor, NTC", "TH thermistor ntc temperature", _hot, side=2.54)


@symbol("Crystal_GND24")
def _quartz4():
    s = Sketch("Crystal_GND24", "Y", "Crystal, four pins: 1 and 3 the crystal, 2 and 4 the lid (GND)", "Y quartz crystal smd")
    s.rect(-1.143, -2.54, 1.143, 2.54, fill="")
    for x in (1.905, -1.905):
        s.line((x, -1.27), (x, 1.27), width=0.508)
        s.line((x, 0), (math.copysign(2.54, x), 0), width=THIN)
    s.line((-2.54, 2.286), (-2.54, 3.556), (2.54, 3.556), (2.54, 2.286), width=THIN)
    s.line((-2.54, -2.286), (-2.54, -3.556), (2.54, -3.556), (2.54, -2.286), width=THIN)
    s.pin(1, "1", -5.08, 0, 0, 2.54)
    s.pin(2, "2", 0, 5.08, 270, 1.524)
    s.pin(3, "3", 5.08, 0, 180, 2.54)
    s.pin(4, "4", 0, -5.08, 90, 1.524)
    s.at("Reference", 3.175, 5.08, "left")
    s.at("Value", 3.175, -5.08, "left")
    return s.finish(names=False, offset=1.016)


@symbol("R_Potentiometer")
def _pot():
    s = Sketch("R_Potentiometer", "RV", "Potentiometer or trimmer: 1 and 3 the ends, 2 the wiper", "RV potentiometer trimmer variable resistor")
    s.rect(-1.016, -2.54, 1.016, 2.54, fill="")
    s.arrow(2.54, 0, 1.143, 0)
    s.pin(1, "1", 0, 3.81, 270, 1.27)
    s.pin(2, "2", 3.81, 0, 180, 1.27)
    s.pin(3, "3", 0, -3.81, 90, 1.27)
    s.at("Reference", -2.032, 1.27, "right")
    s.at("Value", -2.032, -1.27, "right")
    return s.finish(names=False, offset=1.016)


@symbol("Transformer_1P_1S")
def _transformer():
    s = Sketch("Transformer_1P_1S", "T", "Transformer, one primary (1, 2), one secondary (3, 4); 1 and 4 start in phase", "T transformer")
    _coil(s, -1.905, 2.54, 4, True)
    _coil(s, 1.905, 2.54, 4, False)
    for x in (-0.508, 0.508):
        s.line((x, 2.54), (x, -2.54))
    for x, up in ((-3.0, 3.2), (3.0, 3.2)):
        s.circle(x, up - 0.7, 0.254, fill="solid", width=THIN)
    for x, y in ((-1.905, 2.54), (-1.905, -2.54), (1.905, 2.54), (1.905, -2.54)):
        s.line((x, y), (math.copysign(5.08, x), y), width=THIN)
    s.pin(1, "AA", -7.62, 2.54, 0)
    s.pin(2, "AB", -7.62, -2.54, 0)
    s.pin(3, "SA", 7.62, -2.54, 180)
    s.pin(4, "SB", 7.62, 2.54, 180)
    s.at("Reference", 0, 5.08)
    s.at("Value", 0, -5.08)
    return s.finish(names=False, offset=1.016)


# -- further diodes
def _bent(s, kind):
    _diode(s)
    if kind == "schottky":
        s.line((-1.27, 1.27), (-0.635, 1.27), (-0.635, 0.762))
        s.line((-1.27, -1.27), (-1.905, -1.27), (-1.905, -0.762))
    else:
        s.line((-1.27, 1.27), (-1.905, 1.6))
        s.line((-1.27, -1.27), (-0.635, -1.6))


def _tvs(s):
    s.line((-1.27, 0), (1.27, 0), width=THIN)
    s.line((0, 1.27), (0, -1.27))
    s.line((-2.54, 1.27), (-2.54, -1.27), (0, 0), closed=True)
    s.line((2.54, 1.27), (2.54, -1.27), (0, 0), closed=True)
    s.line((0, 1.27), (-0.508, 1.6))
    s.line((0, -1.27), (0.508, -1.6))


def _photo(s):
    _diode(s)
    _light(s, away=False)


_two_pole("D", "D", "Diode: pin 1 cathode, pin 2 anode", "D diode rectifier", _diode)
_two_pole("D_Schottky", "D", "Schottky diode: pin 1 cathode, pin 2 anode", "D diode schottky", lambda s: _bent(s, "schottky"))
_two_pole("D_Zener", "D", "Zener diode: pin 1 cathode, pin 2 anode", "D diode zener", lambda s: _bent(s, "zener"))
_two_pole("D_TVS", "D", "Suppressor diode for both directions", "D diode tvs transil suppressor esd", _tvs, "A1", "A2")
_two_pole("D_Photo", "D", "Photodiode: pin 1 cathode, pin 2 anode", "D diode photo light sensor", _photo, up=4.064)


# ------------------------------------------------------------------------------------------------ transistors
def _three(name, letter, title, keywords, draw, order, places, kinds):
    """Pins numbered in the order of the letters in `order`; places: {letter: (x, y, angle, length)}."""

    def build():
        s = Sketch(name, letter, title + ": " + ", ".join("%d %s" % (k + 1, one) for k, one in enumerate(order)), keywords)
        draw(s)
        for k, one in enumerate(order):
            x, y, angle, length = places[one]
            s.pin(k + 1, one, x, y, angle, length, kinds[one])
        s.at("Reference", 5.08, 1.27, "left")
        s.at("Value", 5.08, -1.27, "left")
        return s.finish(names=False, offset=0)

    MAKERS[name] = build


def _bipolar(s, npn):
    s.circle(1.27, 0, 2.8194)
    s.line((0.635, 1.905), (0.635, -1.905), width=0.508)
    s.line((-2.54, 0), (0.635, 0), width=THIN)
    s.line((0.635, 0.635), (2.54, 2.54), width=THIN)
    if npn:
        s.arrow(0.635, -0.635, 2.159, -2.159, 1.1, THIN)
        s.line((2.159, -2.159), (2.54, -2.54), width=THIN)
    else:
        s.line((2.54, -2.54), (1.8, -1.8), width=THIN)
        s.arrow(1.9, -1.9, 0.9, -0.9, 1.1, THIN)
        s.line((0.9, -0.9), (0.635, -0.635), width=THIN)


def _field_effect(s, n):
    s.line((-2.54, 0), (0.254, 0), width=THIN)
    s.line((0.254, 1.905), (0.254, -1.905))
    for y in (1.778, 0, -1.778):
        s.line((0.762, y + 0.508), (0.762, y - 0.508))
    s.line((0.762, 1.778), (2.54, 1.778), (2.54, 2.54), width=THIN)
    s.line((0.762, -1.778), (2.54, -1.778), (2.54, -2.54), width=THIN)
    s.line((2.54, 0), (2.54, -1.778), width=THIN)
    if n:
        s.line((2.54, 0), (1.6, 0), width=THIN)
        s.arrow(1.9, 0, 0.9, 0, 0.95, THIN)
    else:
        s.line((0.762, 0), (1.3, 0), width=THIN)
        s.arrow(1.2, 0, 2.3, 0, 0.95, THIN)
    # the diode between source and drain
    s.line((2.54, 1.778), (3.302, 1.778), (3.302, -1.778), (2.54, -1.778), width=THIN)
    up = 0.381 if n else -0.381
    s.line((2.794, up), (3.81, up), width=THIN)
    s.line((2.921, -up), (3.683, -up), (3.302, up), width=THIN, fill="solid", closed=True)
    s.circle(1.651, 0, 2.8194)


for _order in ("BEC", "EBC", "CBE", "BCE"):
    for _type in ("NPN", "PNP"):
        _three("Q_%s_%s" % (_type, _order), "Q", "%s transistor" % _type, "Q transistor bjt %s" % _type.lower(), lambda s, npn=_type == "NPN": _bipolar(s, npn), _order,
               {"B": (-5.08, 0, 0, 2.54), "C": (2.54, 5.08, 270, 2.54), "E": (2.54, -5.08, 90, 2.54)}, {"B": "input", "C": "passive", "E": "passive"})
for _order in ("GSD", "GDS", "SGD", "DGS"):
    for _type in ("NMOS", "PMOS"):
        _three("Q_%s_%s" % (_type, _order), "Q", "%s-channel MOSFET, enhancement" % _type[0], "Q transistor mosfet %s fet" % _type.lower(), lambda s, n=_type == "NMOS": _field_effect(s, n), _order,
               {"G": (-5.08, 0, 0, 2.54), "D": (2.54, 5.08, 270, 2.54), "S": (2.54, -5.08, 90, 2.54)}, {"G": "input", "D": "passive", "S": "passive"})


# ------------------------------------------------------------------------------------------------ switches, relay
def _throw(name, title, keywords, draw):
    def build():
        s = Sketch(name, "SW", title, keywords)
        draw(s)
        s.circle(-2.032, 0, 0.508)
        s.circle(2.032, 0, 0.508)
        s.pin(1, "1", -5.08, 0, 0, 2.54)
        s.pin(2, "2", 5.08, 0, 180, 2.54)
        s.at("Reference", 0, 4.445)
        s.at("Value", 0, -2.54)
        return s.finish(names=False, numbers=False, offset=1.016)

    MAKERS[name] = build


def _push(s):
    s.line((-2.54, 1.27), (2.54, 1.27))
    s.line((0, 1.27), (0, 3.048), width=THIN)


_throw("SW_Push", "Push button, closes while it is pressed", "SW switch push button tactile", _push)
_throw("SW_SPST", "Switch, one contact", "SW switch spst", lambda s: s.line((-1.524, 0.254), (1.905, 2.0)))


@symbol("SW_SPDT")
def _change():
    s = Sketch("SW_SPDT", "SW", "Switch, change-over: 2 is the common contact", "SW switch spdt slide change-over")
    s.circle(-2.032, 0, 0.508)
    for y in (2.54, -2.54):
        s.circle(2.032, y, 0.508)
    s.line((-1.524, 0.254), (1.651, 2.286))
    s.pin(1, "A", 5.08, 2.54, 180, 2.54)
    s.pin(2, "B", -5.08, 0, 0, 2.54)
    s.pin(3, "C", 5.08, -2.54, 180, 2.54)
    s.at("Reference", 0, 5.08)
    s.at("Value", 0, -5.08)
    return s.finish(names=False, offset=1.016)


@symbol("Relay_SPDT")
def _relay():
    s = Sketch("Relay_SPDT", "K", "Relay, change-over, SRD size: 1 common, 2 and 5 coil, 3 closes, 4 opens", "K relay spdt coil")
    s.rect(-10.16, -5.08, 10.16, 5.08)
    s.rect(-7.62, -1.524, -2.54, 1.524, fill="")
    s.line((-6.35, -1.524), (-3.81, 1.524), width=THIN)
    s.line((-5.08, 1.524), (-5.08, 5.08), width=THIN)
    s.line((-5.08, -1.524), (-5.08, -5.08), width=THIN)
    s.line((-2.54, 0), (4.2, 0), width=THIN)
    s.line((5.08, -5.08), (5.08, -2.0), (3.2, 2.54))
    s.line((2.54, 5.08), (2.54, 2.54), (3.05, 2.9), width=THIN)
    s.line((7.62, 5.08), (7.62, 2.54), (7.0, 2.9), width=THIN)
    s.pin(1, "COM", 5.08, -7.62, 90, 2.54)
    s.pin(2, "A1", -5.08, 7.62, 270, 2.54)
    s.pin(3, "NO", 7.62, 7.62, 270, 2.54)
    s.pin(4, "NC", 2.54, 7.62, 270, 2.54)
    s.pin(5, "A2", -5.08, -7.62, 90, 2.54)
    s.at("Reference", 11.43, 1.27, "left")
    s.at("Value", 11.43, -1.27, "left")
    return s.finish(names=False, offset=1.016)


# ------------------------------------------------------------------------------------------------ marks
def _single(name, letter, title, keywords, draw, pin=True, **more):
    def build():
        s = Sketch(name, letter, title, keywords)
        draw(s)
        if pin:
            s.pin(1, "1", 0, 0 if name == "TestPoint" else -2.54, 90, 2.54 if name == "TestPoint" else 1.27, "passive")
        s.at("Reference", 0, 6.6)
        s.at("Value", 0, 4.7)
        return s.finish(names=False, numbers=False, offset=1.016, **more)

    MAKERS[name] = build


_single("TestPoint", "TP", "Test point", "TP test point probe", lambda s: s.circle(0, 3.048, 0.508), in_bom=False)
_single("MountingHole", "H", "Mounting hole without a pad", "H mounting hole screw", lambda s: s.circle(0, 0, 1.27, width=1.27), pin=False, in_bom=False)
_single("MountingHole_Pad", "H", "Mounting hole with a pad", "H mounting hole screw pad", lambda s: s.circle(0, 0, 1.27, width=1.27), in_bom=False)


def _aim(s):
    s.circle(0, 0, 1.27, fill="solid")
    s.circle(0, 0, 2.286, width=THIN)


_single("Fiducial", "FID", "Fiducial mark", "FID fiducial mark", _aim, pin=False, in_bom=False)


# ------------------------------------------------------------------------------------------------ connectors
def _row(pins, rows):
    """A connector: one column (pins on the left), or two (odd numbers left, even ones right)."""
    each = pins // rows
    name = "Conn_%02dx%02d" % (rows, each)

    def build():
        s = Sketch(name, "J", "Connector, %d x %d" % (rows, each), "connector header socket %dx%02d" % (rows, each))
        top = (each - 1) // 2 * 2.54  # (every pin on the 2.54 mm grid)
        low = top - (each - 1) * 2.54
        right = 1.27 if rows == 1 else 3.81
        s.rect(-1.27, top + 1.27, right, low - 1.27)
        for k in range(each):
            y = top - k * 2.54
            s.rect(-1.27, y + 0.127, 0, y - 0.127, fill="", width=0.1524)
            s.pin(k * rows + 1, "Pin_%d" % (k * rows + 1), -5.08, y, 0, 3.81)
            if rows == 2:
                s.rect(right, y + 0.127, right - 1.27, y - 0.127, fill="", width=0.1524)
                s.pin(k * 2 + 2, "Pin_%d" % (k * 2 + 2), 7.62, y, 180, 3.81)
        middle = (right - 1.27) / 2
        s.at("Reference", middle, top + 2.54)
        s.at("Value", middle, low - 2.54)
        return s.finish(names=False, offset=1.016)

    MAKERS[name] = build


for _pins in range(1, 41):
    _row(_pins, 1)
for _pins in range(1, 41):
    _row(_pins * 2, 2)


# ------------------------------------------------------------------------------------------------ power
def _power(net, up=True, draw=None, title=""):
    def build():
        s = Sketch(net, "#PWR", title or "Power symbol: makes a net called %s" % net, "global power %s" % net, power="global")
        if draw:
            draw(s)
        else:
            s.line((0, 0), (0, 2.54), width=THIN)
            s.line((-0.762, 1.27), (0, 2.54), (0.762, 1.27), width=THIN)
        s.pin(1, "", 0, 0, 90 if up else 270, 0, "power_in")
        s.at("Reference", 0, -3.81 if up else -6.35, hidden=True)
        s.at("Value", 0, 3.81 if up else -3.81)
        return s.finish(names=False, numbers=False, offset=0, in_bom=False)

    MAKERS[net] = build


def _ground(s):
    s.line((0, 0), (0, -1.27), width=THIN)
    for y, half in ((-1.27, 1.27), (-1.778, 0.762), (-2.286, 0.254)):
        s.line((-half, y), (half, y))


def _ground_solid(s):
    s.line((0, 0), (0, -1.27), width=THIN)
    s.line((-1.27, -1.27), (1.27, -1.27), (0, -2.54), closed=True)


_power("GND", False, _ground)
_power("GNDA", False, _ground_solid, "Power symbol: makes a net called GNDA, the analog ground")
_power("VSS", False, _ground_solid)
for _net in ("+5V", "+3V3", "VCC", "VDD", "+1V8", "+2V5", "+9V", "+12V", "+24V", "VBUS", "+BATT", "-12V"):
    _power(_net)


@symbol("PWR_FLAG")
def _flag():
    s = Sketch("PWR_FLAG", "#FLG", "Tells the rule check that this net is fed from outside", "flag power", power="global")
    s.line((0, 0), (0, 1.27), (-1.016, 1.905), (0, 2.54), (1.016, 1.905), (0, 1.27), width=THIN)
    s.pin(1, "", 0, 0, 90, 0, "power_out")
    s.at("Reference", 0, 1.905, hidden=True)
    s.at("Value", 0, 3.81)
    return s.finish(names=False, numbers=False, offset=0, in_bom=False)


# ------------------------------------------------------------------------------------------------ connectors that are not just rows
def _screws(pins):
    name = "Screw_Terminal_01x%02d" % pins

    def build():
        s = Sketch(name, "J", "Screw terminal, %d poles" % pins, "screw terminal block connector")
        top = (pins - 1) // 2 * 2.54
        low = top - (pins - 1) * 2.54
        s.rect(-1.27, top + 1.27, 1.27, low - 1.27)
        for k in range(pins):
            y = top - k * 2.54
            s.circle(0, y, 0.635, width=0.1524)
            s.line((-0.4, y + 0.3), (0.4, y - 0.3), width=0.1524)
            s.pin(k + 1, "Pin_%d" % (k + 1), -5.08, y, 0, 3.81)
        s.at("Reference", 0, top + 2.54)
        s.at("Value", 0, low - 2.54)
        return s.finish(names=False, offset=1.016)

    MAKERS[name] = build


for _pins in range(1, 13):
    _screws(_pins)


@symbol("Barrel_Jack_Switch")
def _jack():
    s = Sketch("Barrel_Jack_Switch", "J", "DC barrel jack: 1 the tip, 2 the sleeve, 3 the switch: joined with 2 while no plug is in", "J dc power barrel jack connector")
    s.rect(-5.08, -3.81, 5.08, 3.81)
    s.rect(-3.302, 1.905, 3.683, 3.175, fill="solid", width=THIN)
    s.arc(-3.302, 2.54, 0.635, 90, 270)
    s.line((5.08, 2.54), (3.81, 2.54))
    s.line((-3.81, -2.54), (-2.54, -2.54), (-1.27, -1.27), (0, -2.54), (5.08, -2.54))
    s.arrow(1.27, 0, 1.27, -2.2)
    s.line((5.08, 0), (1.27, 0))
    s.pin(1, "TIP", 7.62, 2.54, 180)
    s.pin(2, "SLEEVE", 7.62, -2.54, 180)
    s.pin(3, "SWITCH", 7.62, 0, 180)
    s.at("Reference", 0, 5.08)
    s.at("Value", 0, -5.08)
    return s.finish(names=False, offset=1.016)


# ------------------------------------------------------------------------------------------------ integrated circuits
KINDS = {
    "i": "input", "o": "output", "b": "bidirectional", "t": "tri_state", "p": "passive", "P": "power_in", "W": "power_out",
    "c": "open_collector", "e": "open_emitter", "n": "no_connect", ".": "unspecified",
}
SHAPES = {"~": "inverted", ">": "clock", ">~": "inverted_clock"}


def read_pins(text):
    """"1 VCC P; ; 7 ~{RESET} i~": number, name, kind (KINDS) and shape (SHAPES); an empty entry: a gap."""
    out = []
    for entry in text.split(";") if text.strip() else ():
        words = entry.split()
        if not words:
            out.append(None)
            continue
        number, name, kind = words
        out.append((number, name, KINDS[kind[0]], SHAPES.get(kind[1:], "line")))
    return out


def _long(pins):
    return max([len(pin[1].replace("~{", "").replace("}", "")) for pin in pins if pin] or [0]) * 1.1


def _box(s, left="", right="", top="", bottom="", wide=0.0):
    """A box with its pins at the four sides; gives (half its width, its top, its bottom)."""
    left, right, top, bottom = (read_pins(one) for one in (left, right, top, bottom))
    rows = max(len(left), len(right), 1)
    head = 2.54 * max(1, math.ceil((_long(top) + 0.8) / 2.54)) if top and (left or right) else 0.0
    foot = 2.54 * max(1, math.ceil((_long(bottom) + 0.8) / 2.54)) if bottom and (left or right) else 0.0
    need = max(wide, _long(left) + _long(right) + 3.0, 2.54 * (max(len(top), len(bottom)) + 1), 10.16)
    half = 2.54 * math.ceil(need / 5.08)
    first = 2.54 * ((rows - 1) // 2)
    high, low = first + 2.54 + head, first - (rows - 1) * 2.54 - 2.54 - foot
    s.rect(-half, high, half, low)
    for side, pins in ((-1, left), (1, right)):
        for k, pin in enumerate(pins):
            if pin:
                s.pin(pin[0], pin[1], side * (half + 2.54), first - k * 2.54, 0 if side < 0 else 180, 2.54, pin[2], pin[3])
    for side, pins in ((1, top), (-1, bottom)):
        start = -2.54 * ((len(pins) - 1) // 2)
        for k, pin in enumerate(pins):
            if pin:
                s.pin(pin[0], pin[1], start + k * 2.54, high + 2.54 if side > 0 else low - 2.54, 270 if side > 0 else 90, 2.54, pin[2], pin[3])
    return half, high, low


def ic(name, title, keywords, left="", right="", top="", bottom="", letter="U", wide=0.0):
    def build():
        s = Sketch(name, letter, title, keywords)
        half, high, low = _box(s, left, right, top, bottom, wide)
        s.at("Reference", -half, high + (1.27 if not top else 3.81), "left")
        s.at("Value", -half, low - (1.27 if not bottom else 3.81), "left")
        return s.finish(offset=0.762)

    MAKERS[name] = build


def _amp(s, plus, minus, out, kind="output"):
    s.line((-5.08, 5.08), (5.08, 0), (-5.08, -5.08), closed=True, fill="background")
    s.pin(plus, "+", -7.62, 2.54, 0, 2.54, "input")
    s.pin(minus, "-", -7.62, -2.54, 0, 2.54, "input")
    s.pin(out, "~", 7.62, 0, 180, 2.54, kind)


def amps(name, title, keywords, units, plus, minus, kind="output", more=()):
    """An IC of amplifiers: units [(+, -, out)], the supply pins in a unit of their own (or with the only one).
    more: (number, name, x, y, angle, length, kind) of further pins."""

    def build():
        s = Sketch(name, "U", title, keywords)
        s.made.units = len(units) + (len(units) > 1)
        for k, pins in enumerate(units):
            s.unit = k + 1
            _amp(s, *pins, kind)
        if len(units) > 1:
            s.unit = len(units) + 1
        s.pin(plus, "V+", -2.54, 7.62, 270, 3.81, "power_in")
        s.pin(minus, "V-", -2.54, -7.62, 90, 3.81, "power_in")
        for one in more:
            s.pin(*one)
        s.at("Reference", 0 if not more else 5.08, 5.08, "left")
        s.at("Value", 0 if not more else 5.08, -5.08, "left")
        return s.finish(offset=0.127, units_locked=len(units) > 1)

    MAKERS[name] = build


amps("OpAmp_Single_741", "Operational amplifier, one, pins of the 741 (1, 5: offset, 8: free)", "opamp amplifier", [(3, 2, 6)], 7, 4,
     more=((1, "NULL", 0, -7.62, 90, 5.08, "passive"), (5, "NULL", 2.54, -7.62, 90, 6.35, "passive"), (8, "NC", 2.54, 7.62, 270, 6.35, "no_connect")))
amps("OpAmp_Single_SOT-23-5", "Operational amplifier, one, SOT-23-5 (1 out, 2 V-, 3 +, 4 -, 5 V+)", "opamp amplifier", [(3, 4, 1)], 5, 2)
amps("OpAmp_Dual", "Operational amplifiers, two, the usual pins of 8", "opamp amplifier dual", [(3, 2, 1), (5, 6, 7)], 8, 4)
amps("OpAmp_Quad", "Operational amplifiers, four, the usual pins of 14", "opamp amplifier quad", [(3, 2, 1), (5, 6, 7), (10, 9, 8), (12, 13, 14)], 4, 11)
amps("Comparator_Dual_OC", "Comparators, two, open collector, pins of the LM393", "comparator dual", [(3, 2, 1), (5, 6, 7)], 8, 4, "open_collector")
amps("Comparator_Quad_OC", "Comparators, four, open collector, pins of the LM339", "comparator quad", [(5, 4, 2), (7, 6, 1), (9, 8, 14), (11, 10, 13)], 3, 12, "open_collector")


# -- gates, in the shapes of ANSI Y32.14
def _gate_and(s):
    s.line((0, 3.81), (-3.81, 3.81), (-3.81, -3.81), (0, -3.81))
    s.arc(0, 0, 3.81, -90, 90)


def _gate_or(s, double=False):
    radius = math.hypot(3.25, 3.81)
    turn = math.degrees(math.atan2(3.81, 3.25))
    for shift in (0.0, -0.762) if double else (0.0,):
        s.arc(-7.06 + shift, 0, radius, -turn, turn)
    for up in (1, -1):
        s.line((-3.81, 3.81 * up), (-0.6, 3.81 * up))
        start = math.degrees(math.atan2(0.647, 4.41))
        s.arc(-0.6, -0.647 * up, 4.457, *((start, 90) if up > 0 else (-90, -start)))
        reach = -7.06 + math.sqrt(radius ** 2 - 2.54 ** 2)
        s.line((-3.81, 2.54 * up), (reach, 2.54 * up), width=THIN)


def _gate_not(s):
    s.line((-3.81, 3.81), (3.81, 0), (-3.81, -3.81), closed=True)


def _schmitt(s):
    _gate_not(s)
    s.line((-2.6, -0.8), (-1.2, -0.8), (-1.2, 0.8), (-0.6, 0.8), width=THIN)
    s.line((-2.0, -0.8), (-2.0, 0.8), (-1.2, 0.8), width=THIN)


def gates(name, title, keywords, draw, units, inverted=False, plus=14, minus=7, enable=()):
    """units: [(inputs..., output)]; enable: the low-active enable pin of each unit."""

    def build():
        s = Sketch(name, "U", title, keywords)
        s.made.units = len(units) + 1
        for k, pins in enumerate(units):
            s.unit = k + 1
            draw(s)
            places = (0,) if len(pins) == 2 else (2.54, -2.54)
            for y, pin in zip(places, pins[:-1]):
                s.pin(pin, "~", -7.62, y, 0, 3.81, "input")
            s.pin(pins[-1], "~", 7.62, 0, 180, 3.81, "tri_state" if enable else "output", "inverted" if inverted else "line")
            if enable:
                s.pin(enable[k], "~", 0, -5.08, 90, 3.175, "input", "inverted")
        s.unit = len(units) + 1
        s.rect(-3.81, 5.08, 3.81, -5.08)
        s.pin(plus, "VCC", 0, 7.62, 270, 2.54, "power_in")
        s.pin(minus, "GND", 0, -7.62, 90, 2.54, "power_in")
        s.at("Reference", 1.27, 5.08 + 1.27, "left")
        s.at("Value", 5.08, -5.08, "left")
        return s.finish(offset=0.762)

    MAKERS[name] = build


_FOUR = [(1, 2, 3), (4, 5, 6), (9, 10, 8), (12, 13, 11)]
_SIX = [(1, 2), (3, 4), (5, 6), (9, 8), (11, 10), (13, 12)]
gates("74x00", "Four NAND gates, 2 inputs", "logic gate nand 7400 74hc00 74ls00", _gate_and, _FOUR, True)
gates("74x02", "Four NOR gates, 2 inputs", "logic gate nor 7402 74hc02", _gate_or, [(2, 3, 1), (5, 6, 4), (8, 9, 10), (11, 12, 13)], True)
gates("74x04", "Six inverters", "logic gate not inverter 7404 74hc04", _gate_not, _SIX, True)
gates("74x08", "Four AND gates, 2 inputs", "logic gate and 7408 74hc08", _gate_and, _FOUR)
gates("74x14", "Six inverters with Schmitt trigger inputs", "logic gate not inverter schmitt 7414 74hc14", _schmitt, _SIX, True)
gates("74x32", "Four OR gates, 2 inputs", "logic gate or 7432 74hc32", _gate_or, _FOUR)
gates("74x86", "Four XOR gates, 2 inputs", "logic gate xor 7486 74hc86", lambda s: _gate_or(s, True), _FOUR)
gates("74x125", "Four buffers with a low-active enable", "logic buffer tri-state 74125 74hc125", _gate_not, [(2, 3), (5, 6), (9, 8), (12, 11)], enable=(1, 4, 10, 13))

ic("74x74", "Two D flip-flops with preset and clear", "logic flip-flop 7474 74hc74",
   "2 1D i; 3 1CLK i>; 4 ~{1PRE} i; 1 ~{1CLR} i; ; 12 2D i; 11 2CLK i>; 10 ~{2PRE} i; 13 ~{2CLR} i", "5 1Q o; 6 ~{1Q} o; ; ; ; 9 2Q o; 8 ~{2Q} o", "14 VCC P", "7 GND P")
ic("74x138", "Decoder 3 to 8, low-active outputs", "logic decoder demultiplexer 74138 74hc138",
   "1 A0 i; 2 A1 i; 3 A2 i; ; 6 E3 i; 4 ~{E1} i; 5 ~{E2} i", "15 ~{Y0} o; 14 ~{Y1} o; 13 ~{Y2} o; 12 ~{Y3} o; 11 ~{Y4} o; 10 ~{Y5} o; 9 ~{Y6} o; 7 ~{Y7} o", "16 VCC P", "8 GND P")
ic("74x165", "Shift register, 8 bits, parallel in, serial out", "logic shift register 74165 74hc165",
   "11 D0 i; 12 D1 i; 13 D2 i; 14 D3 i; 3 D4 i; 4 D5 i; 5 D6 i; 6 D7 i; ; 10 DS i; 2 CP i>; 15 ~{CE} i; 1 ~{PL} i", "9 Q7 o; 7 ~{Q7} o", "16 VCC P", "8 GND P")
ic("74x245", "Transceiver, 8 bits, 3-state", "logic bus transceiver buffer 74245 74hc245",
   "2 A0 t; 3 A1 t; 4 A2 t; 5 A3 t; 6 A4 t; 7 A5 t; 8 A6 t; 9 A7 t; ; 1 DIR i; 19 ~{OE} i", "18 B0 t; 17 B1 t; 16 B2 t; 15 B3 t; 14 B4 t; 13 B5 t; 12 B6 t; 11 B7 t", "20 VCC P", "10 GND P")
ic("74x595", "Shift register, 8 bits, serial in, parallel out, with latch", "logic shift register 74595 74hc595",
   "14 SER i; ; 11 SRCLK i>; 10 ~{SRCLR} i; ; 12 RCLK i>; 13 ~{OE} i", "15 QA t; 1 QB t; 2 QC t; 3 QD t; 4 QE t; 5 QF t; 6 QG t; 7 QH t; ; 9 QH' o", "16 VCC P", "8 GND P")
ic("ULN2003", "Seven Darlington drivers with diodes", "driver darlington array relay",
   "1 1B i; 2 2B i; 3 3B i; 4 4B i; 5 5B i; 6 6B i; 7 7B i", "16 1C c; 15 2C c; 14 3C c; 13 4C c; 12 5C c; 11 6C c; 10 7C c; ; 9 COM p", "", "8 GND P")

ic("NE555", "Timer 555", "timer oscillator 555 ne555 lm555 tlc555", "4 ~{RESET} i; 6 THRES i; 5 CONT i; 2 TRIG i", "3 OUT o; ; 7 DISCH c", "8 VCC P", "1 GND P")

# -- supplies: (1, 2, 3) in the name's order
ic("Regulator_IN_GND_OUT", "Voltage regulator, fixed: 1 input, 2 ground, 3 output (78xx)", "regulator linear 7805 7812 78xx", "1 IN P", "3 OUT W", "", "2 GND P")
ic("Regulator_GND_IN_OUT", "Voltage regulator, fixed, negative: 1 ground, 2 input, 3 output (79xx)", "regulator linear negative 7905 7912 79xx", "2 IN P", "3 OUT W", "", "1 GND P")
ic("Regulator_GND_OUT_IN", "Voltage regulator, fixed: 1 ground, 2 output (and tab), 3 input (1117)", "regulator linear ldo 1117 ams1117", "3 IN P", "2 OUT W", "", "1 GND P")
ic("Regulator_ADJ_OUT_IN", "Voltage regulator, adjustable: 1 adjust, 2 output (and tab), 3 input (LM317, 1117-ADJ)", "regulator linear adjustable lm317", "3 IN P", "2 OUT W", "", "1 ADJ i")
ic("Regulator_AP2112K", "Voltage regulator with enable, SOT-23-5: 1 in, 2 ground, 3 enable, 5 out", "regulator linear ldo ap2112k", "1 IN P; 3 EN i", "5 OUT W; 4 NC n", "", "2 GND P")
ic("LM2596-Fixed", "Step-down converter, 3 A, fixed output", "regulator buck switching lm2596", "1 VIN P; 5 ~{ON}/OFF i", "4 FB i; 2 OUT o", "", "3 GND P")
ic("MCP73831", "Charger for one Li-ion cell, SOT-23-5", "battery charger lipo li-ion mcp73831", "4 VDD P; ; 5 PROG i", "3 VBAT W; ; 1 STAT o", "", "2 VSS P")
ic("TP4056", "Charger for one Li-ion cell, 1 A, SOP-8 with thermal pad", "battery charger lipo li-ion tp4056", "4 VCC P; 8 CE i; 1 TEMP i; 2 PROG p", "5 BAT W; ; 7 ~{CHRG} c; 6 ~{STDBY} c", "", "3 GND P; 9 EP p")


@symbol("TL431")
def _shunt():
    s = Sketch("TL431", "U", "Adjustable shunt reference, TO-92: 1 REF, 2 anode, 3 cathode", "reference shunt regulator tl431")
    _bent(s, "zener")
    s.line((0, -2.54), (0, -1.0), (-0.4, -0.4), width=THIN)
    s.pin(1, "REF", 0, -5.08, 90, 2.54)
    s.pin(2, "A", 3.81, 0, 180, 2.54)
    s.pin(3, "K", -3.81, 0, 0, 2.54)
    s.at("Reference", 0, 2.54)
    s.at("Value", 1.27, -3.81, "left")
    return s.finish(names=False, offset=1.016)


# -- sensors, memories, interfaces
ic("Sensor_VS_OUT_GND", "Temperature sensor with a voltage output: 1 supply, 2 output, 3 ground (LM35, TMP36)", "sensor temperature lm35 tmp36", "", "2 VOUT o", "1 +VS P", "3 GND P")
ic("DS18B20", "Temperature sensor, 1-Wire, TO-92", "sensor temperature 1-wire ds18b20", "", "2 DQ b", "3 VDD P", "1 GND P")
ic("24LC256", "EEPROM, 256 kbit, I2C", "memory eeprom i2c 24lc256 24c256", "1 A0 i; 2 A1 i; 3 A2 i", "5 SDA b; 6 SCL i; 7 WP i", "8 VCC P", "4 VSS P")
ic("W25Q", "Flash memory, SPI / dual / quad", "memory flash spi qspi w25q128 w25q64 w25q32 winbond", "1 ~{CS} i; 6 CLK i>", "5 DI/IO0 b; 2 DO/IO1 b; 3 ~{WP}/IO2 b; 7 ~{HOLD}/IO3 b", "8 VCC P", "4 GND P")
ic("DS1307", "Clock with 56 bytes of memory, I2C", "rtc clock i2c ds1307", "6 SCL i; 5 SDA b; 7 SQW/OUT c", "1 X1 p; 2 X2 p; 3 VBAT P", "8 VCC P", "4 GND P")
ic("PCF8574", "8 inputs / outputs on I2C", "io expander i2c pcf8574", "14 SCL i; 15 SDA b; 13 ~{INT} c; ; 1 A0 i; 2 A1 i; 3 A2 i", "4 P0 b; 5 P1 b; 6 P2 b; 7 P3 b; 9 P4 b; 10 P5 b; 11 P6 b; 12 P7 b", "16 VDD P", "8 VSS P")
ic("MCP3008", "Analog to digital converter, 10 bits, 8 channels, SPI", "adc converter spi mcp3008", "1 CH0 i; 2 CH1 i; 3 CH2 i; 4 CH3 i; 5 CH4 i; 6 CH5 i; 7 CH6 i; 8 CH7 i", "13 CLK i>; 12 DOUT t; 11 DIN i; 10 ~{CS}/SHDN i", "16 VDD P; ; 15 VREF P", "9 DGND P; ; 14 AGND P")
ic("CH340G", "USB to serial converter, with a crystal, SOP-16", "usb serial uart ch340 ch340g", "16 VCC P; 4 V3 p; ; 5 UD+ b; 6 UD- b; ; 7 XI i; 8 XO o", "2 TXD o; 3 RXD i; ; 9 ~{CTS} i; 10 ~{DSR} i; 11 ~{RI} i; 12 ~{DCD} i; 13 ~{DTR} o; 14 ~{RTS} o; 15 R232 i", "", "1 GND P")
ic("CH340C", "USB to serial converter, no crystal needed, SOP-16", "usb serial uart ch340 ch340c", "16 VCC P; 4 V3 p; ; 5 UD+ b; 6 UD- b; ; 7 NC n; 8 NC n", "2 TXD o; 3 RXD i; ; 9 ~{CTS} i; 10 ~{DSR} i; 11 ~{RI} i; 12 ~{DCD} i; 13 ~{DTR} o; 14 ~{RTS} o; 15 R232 i", "", "1 GND P")
ic("FT232RL", "USB to serial converter, SSOP-28", "usb serial uart ftdi ft232 ft232rl", "20 VCC P; 4 VCCIO P; 17 3V3OUT W; ; 15 USBDP b; 16 USBDM b; ; 19 ~{RESET} i; 27 OSCI i; 28 OSCO o; ; 26 TEST i; 8 NC n; 24 NC n",
   "1 TXD o; 5 RXD i; 3 ~{RTS} o; 11 ~{CTS} i; 2 ~{DTR} o; 9 ~{DSR} i; 10 ~{DCD} i; 6 ~{RI} i; ; 23 CBUS0 b; 22 CBUS1 b; 13 CBUS2 b; 14 CBUS3 b; 12 CBUS4 b", "", "25 AGND P; 7 GND P; 18 GND P; 21 GND P")
ic("MAX232", "RS-232 driver and receiver, two each, 5 V", "rs232 serial transceiver max232", "1 C1+ p; 3 C1- p; ; 4 C2+ p; 5 C2- p; ; 11 T1IN i; 10 T2IN i; 12 R1OUT o; 9 R2OUT o", "2 VS+ W; 6 VS- W; ; ; ; ; 14 T1OUT o; 7 T2OUT o; 13 R1IN i; 8 R2IN i", "16 VCC P", "15 GND P")
ic("L293D", "Four half H-bridges with diodes, 600 mA", "motor driver h-bridge l293d", "2 1A i; 7 2A i; 1 1,2EN i; ; 10 3A i; 15 4A i; 9 3,4EN i", "3 1Y o; 6 2Y o; ; ; 11 3Y o; 14 4Y o", "16 VCC1 P; ; 8 VCC2 P", "4 GND P; 5 GND P; 12 GND P; 13 GND P")
ic("USBLC6-2", "ESD protection for two data lines, SOT-23-6", "esd protection usb usblc6", "1 I/O1 p; 3 I/O2 p", "6 I/O1 p; 4 I/O2 p", "5 VBUS p", "2 GND p")


@symbol("Optocoupler_PC817")
def _opto():
    s = Sketch("Optocoupler_PC817", "U", "Optocoupler with a transistor output: 1 anode, 2 cathode, 3 emitter, 4 collector", "optocoupler isolator pc817")
    s.rect(-5.08, 3.81, 5.08, -3.81)
    s.line((-5.08, 2.54), (-3.175, 2.54), (-3.175, -2.54), (-5.08, -2.54), width=THIN)
    s.line((-3.81, 0.635), (-2.54, 0.635), (-3.175, -0.635), closed=True, fill="solid", width=THIN)
    s.line((-3.81, -0.635), (-2.54, -0.635))
    s.arrow(-1.905, 0.5, -0.508, 0.5, 0.6, THIN)
    s.arrow(-1.905, -0.5, -0.508, -0.5, 0.6, THIN)
    s.line((2.54, 1.905), (2.54, -1.905), width=0.508)
    s.line((2.54, 0.635), (4.445, 2.54), (5.08, 2.54), width=THIN)
    s.arrow(2.54, -0.635, 4.2, -2.295, 1.0, THIN)
    s.line((4.2, -2.295), (4.445, -2.54), (5.08, -2.54), width=THIN)
    s.pin(1, "A", -7.62, 2.54, 0)
    s.pin(2, "K", -7.62, -2.54, 0)
    s.pin(3, "E", 7.62, -2.54, 180)
    s.pin(4, "C", 7.62, 2.54, 180)
    s.at("Reference", -5.08, 5.08, "left")
    s.at("Value", -5.08, -5.08, "left")
    return s.finish(names=False, offset=1.016)


# -- microcontrollers
ic("ATtiny85", "Microcontroller, 8 bits, 8 kB, 8 pins", "mcu avr microchip atmel attiny85 attiny45 attiny25", "", "5 PB0 b; 6 PB1 b; 7 PB2 b; 2 PB3 b; 3 PB4 b; 1 ~{RESET}/PB5 b", "8 VCC P", "4 GND P", wide=17.78)
ic("ATmega328P-DIP", "Microcontroller, 8 bits, 32 kB, DIP-28", "mcu avr microchip atmel atmega328p arduino uno", "21 AREF p; ; 9 XTAL1/PB6 b; 10 XTAL2/PB7 b; ; 1 ~{RESET}/PC6 b",
   "14 PB0 b; 15 PB1 b; 16 PB2/~{SS} b; 17 PB3/MOSI b; 18 PB4/MISO b; 19 PB5/SCK b; ; 23 PC0/ADC0 b; 24 PC1/ADC1 b; 25 PC2/ADC2 b; 26 PC3/ADC3 b; 27 PC4/SDA b; 28 PC5/SCL b; ; 2 PD0/RXD b; 3 PD1/TXD b; 4 PD2/INT0 b; 5 PD3/INT1 b; 6 PD4 b; 11 PD5 b; 12 PD6 b; 13 PD7 b",
   "7 VCC P; ; 20 AVCC P", "8 GND P; ; 22 GND P")
ic("ATmega328P-TQFP", "Microcontroller, 8 bits, 32 kB, TQFP-32", "mcu avr microchip atmel atmega328p arduino nano", "20 AREF p; ; 7 XTAL1/PB6 b; 8 XTAL2/PB7 b; ; 29 ~{RESET}/PC6 b; ; 19 ADC6 i; 22 ADC7 i",
   "12 PB0 b; 13 PB1 b; 14 PB2/~{SS} b; 15 PB3/MOSI b; 16 PB4/MISO b; 17 PB5/SCK b; ; 23 PC0/ADC0 b; 24 PC1/ADC1 b; 25 PC2/ADC2 b; 26 PC3/ADC3 b; 27 PC4/SDA b; 28 PC5/SCL b; ; 30 PD0/RXD b; 31 PD1/TXD b; 32 PD2/INT0 b; 1 PD3/INT1 b; 2 PD4 b; 9 PD5 b; 10 PD6 b; 11 PD7 b",
   "4 VCC P; 6 VCC P; 18 AVCC P", "3 GND P; 5 GND P; 21 GND P")
ic("STM32F103C8T", "Microcontroller, Cortex-M3, 64 kB, LQFP-48", "mcu arm stm32 stm32f103 bluepill",
   "7 NRST i; 44 BOOT0 i; ; 5 PD0/OSC_IN b; 6 PD1/OSC_OUT b; ; 2 PC13 b; 3 PC14/OSC32_IN b; 4 PC15/OSC32_OUT b; ; 18 PB0 b; 19 PB1 b; 20 PB2/BOOT1 b; 39 PB3 b; 40 PB4 b; 41 PB5 b; 42 PB6 b; 43 PB7 b; 45 PB8 b; 46 PB9 b; 21 PB10 b; 22 PB11 b; 25 PB12 b; 26 PB13 b; 27 PB14 b; 28 PB15 b",
   "10 PA0 b; 11 PA1 b; 12 PA2 b; 13 PA3 b; 14 PA4 b; 15 PA5 b; 16 PA6 b; 17 PA7 b; 29 PA8 b; 30 PA9 b; 31 PA10 b; 32 PA11/USBDM b; 33 PA12/USBDP b; 34 PA13/SWDIO b; 37 PA14/SWCLK b; 38 PA15 b",
   "1 VBAT P; 24 VDD P; 36 VDD P; 48 VDD P; 9 VDDA P", "23 VSS P; 35 VSS P; 47 VSS P; 8 VSSA P")
ic("RP2040", "Microcontroller, two Cortex-M0+, QFN-56", "mcu arm raspberry pi rp2040 pico",
   "26 RUN i; ; 46 USB_DM b; 47 USB_DP b; ; 56 ~{QSPI_SS} b; 53 QSPI_SD0 b; 55 QSPI_SD1 b; 54 QSPI_SD2 b; 51 QSPI_SD3 b; 52 QSPI_SCLK o; ; 20 XIN i; 21 XOUT o; ; 24 SWCLK i; 25 SWD b; ; 19 TESTEN p; ; 44 VREG_VIN P; 45 VREG_VOUT W",
   "2 GPIO0 b; 3 GPIO1 b; 4 GPIO2 b; 5 GPIO3 b; 6 GPIO4 b; 7 GPIO5 b; 8 GPIO6 b; 9 GPIO7 b; 11 GPIO8 b; 12 GPIO9 b; 13 GPIO10 b; 14 GPIO11 b; 15 GPIO12 b; 16 GPIO13 b; 17 GPIO14 b; 18 GPIO15 b; 27 GPIO16 b; 28 GPIO17 b; 29 GPIO18 b; 30 GPIO19 b; 31 GPIO20 b; 32 GPIO21 b; 34 GPIO22 b; 35 GPIO23 b; 36 GPIO24 b; 37 GPIO25 b; 38 GPIO26/ADC0 b; 39 GPIO27/ADC1 b; 40 GPIO28/ADC2 b; 41 GPIO29/ADC3 b",
   "1 IOVDD P; 10 IOVDD P; 22 IOVDD P; 33 IOVDD P; 42 IOVDD P; 49 IOVDD P; 48 USB_VDD P; 43 ADC_AVDD P; 23 DVDD P; 50 DVDD P", "57 GND P")
ic("ESP32-WROOM-32E", "Wi-Fi and Bluetooth module with an ESP32", "mcu wifi bluetooth module espressif esp32 wroom",
   "3 EN i; ; 4 SENSOR_VP/IO36 i; 5 SENSOR_VN/IO39 i; 6 IO34 i; 7 IO35 i; ; 17 NC n; 18 NC n; 19 NC n; 20 NC n; 21 NC n; 22 NC n; 32 NC n",
   "25 IO0/BOOT b; 35 TXD0/IO1 b; 24 IO2 b; 34 RXD0/IO3 b; 26 IO4 b; 29 IO5 b; 14 IO12 b; 16 IO13 b; 13 IO14 b; 23 IO15 b; 27 IO16 b; 28 IO17 b; 30 IO18 b; 31 IO19 b; 33 IO21 b; 36 IO22 b; 37 IO23 b; 10 IO25 b; 11 IO26 b; 12 IO27 b; 8 IO32 b; 9 IO33 b",
   "2 3V3 P", "1 GND P; 15 GND P; 38 GND P; 39 GND P")


@symbol("USB_C_Receptacle_16P")
def _usb_c():
    s = Sketch("USB_C_Receptacle_16P", "J", "USB-C receptacle for USB 2.0, 16 contacts", "usb usb-c type-c connector")
    s.rect(-7.62, 12.7, 7.62, -20.32)
    order = ("VBUS", "", "CC1", "CC2", "", "D-", "D-", "D+", "D+", "", "SBU1", "SBU2")
    numbers = {"VBUS": ["A4"], "CC1": ["A5"], "CC2": ["B5"], "D-": ["A7", "B7"], "D+": ["A6", "B6"], "SBU1": ["A8"], "SBU2": ["B8"]}
    for k, name in enumerate(order):
        if name:
            s.pin(numbers[name].pop(0), name, 10.16, 10.16 - k * 2.54, 180, 2.54, "passive" if name == "VBUS" else "bidirectional")
    for number in ("A9", "B4", "B9"):  # (the same net as A4: at its place, not shown)
        s.pin(number, "VBUS", 10.16, 10.16, 180, 2.54, hidden=True)
    s.pin("A1", "GND", 0, -22.86, 90)
    for number in ("A12", "B1", "B12"):
        s.pin(number, "GND", 0, -22.86, 90, hidden=True)
    s.pin("SH", "SHIELD", -5.08, -22.86, 90)
    # the plug's mouth
    s.arc(-4.445, 5.08, 1.27, 0, 180, width=0.508)
    s.arc(-4.445, -5.08, 1.27, 180, 360, width=0.508)
    s.line((-5.715, 5.08), (-5.715, -5.08), width=0.508)
    s.line((-3.175, 5.08), (-3.175, -5.08), width=0.508)
    s.line((-4.445, 3.81), (-4.445, -3.81), width=0.508)
    s.at("Reference", -7.62, 13.97, "left")
    s.at("Value", 0, 13.97, "left")
    return s.finish(offset=1.016)
# no-tr: end
