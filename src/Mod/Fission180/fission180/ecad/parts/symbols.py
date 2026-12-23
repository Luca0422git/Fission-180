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
