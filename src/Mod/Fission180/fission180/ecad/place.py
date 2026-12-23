# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where things are: from a symbol's or a footprint's own frame to the sheet or board. The one place that does it.

A matrix is (a, b, c, d, e, f): x' = a x + c y + e, y' = b x + d y + f."""

import math

from .units import angle as tidy

_QUARTER = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}


def cos_sin(degrees):
    """Exact for the quarter turns."""
    degrees = tidy(degrees)
    if degrees in _QUARTER:
        return _QUARTER[degrees]
    radians = math.radians(degrees)
    return math.cos(radians), math.sin(radians)


def turn(degrees, x=0, y=0):
    """A turn counter-clockwise as seen on the screen (y down), then a move by (x, y)."""
    c, s = cos_sin(degrees)
    return (c, -s, s, c, x, y)


def then(first, second):
    """The matrix that does `first`, then `second`."""
    a, b, c, d, e, f = first
    g, h, i, j, k, m = second
    return (
        g * a + i * b, h * a + j * b,
        g * c + i * d, h * c + j * d,
        g * e + i * f + k, h * e + j * f + m,
    )


def _whole(value):
    return value if isinstance(value, int) else int(math.floor(value + 0.5))


def apply(matrix, x, y):
    a, b, c, d, e, f = matrix
    return _whole(a * x + c * y + e), _whole(b * x + d * y + f)


def symbol_matrix(placed):
    """From the library symbol's frame (y up) to the sheet (y down) for a SheetSymbol: turned first, then turned over as
    seen on the sheet (asked of kicad-cli for all twelve)."""
    a, b, c, d, _e, _f = then((1, 0, 0, -1, 0, 0), turn(placed.angle))
    if placed.mirror == "x":
        b, d = -b, -d
    elif placed.mirror == "y":
        a, c = -a, -c
    return a, b, c, d, placed.x, placed.y


def pins_of(placed, symbol):
    """[(Pin, x, y)] of the pins of a placed symbol's unit and body style, on the sheet."""
    matrix = symbol_matrix(placed)
    return [
        (pin,) + apply(matrix, pin.x, pin.y)
        for pin in symbol.pins
        if pin.unit in (0, placed.unit) and pin.body in (0, placed.body)
    ]


def footprint_matrix(placed):
    """From a board footprint's frame to the board."""
    return turn(placed.angle, placed.x, placed.y)


def pad_position(placed, pad):
    return apply(footprint_matrix(placed), pad.x, pad.y)


def pad_matrix(placed, pad):
    """From the pad's own frame (its copper's middle at `offset`) to the board."""
    return then(turn(pad.angle, pad.x, pad.y), footprint_matrix(placed))


def expand_layers(names, copper):
    """A pad's or via's layer names with the groups written out: "*.Cu" -> every copper layer in `copper`."""
    out = []
    for name in names:
        if name == "*.Cu":
            found = copper
        elif name == "F&B.Cu":
            found = ("F.Cu", "B.Cu")
        elif name.startswith("*."):
            found = ("F" + name[1:], "B" + name[1:])
        else:
            found = (name,)
        out += [one for one in found if one not in out]
    return out


def via_layers(via, copper):
    """The copper layers a via has copper on."""
    if via.kind == "through":
        return list(copper)
    start, end = (copper.index(name) for name in via.layers)
    return list(copper[min(start, end) : max(start, end) + 1])


def other_side(layer):
    """The layer's name on the other side: "F.Mask" <-> "B.Mask"; "Edge.Cuts" stays (inner copper: see flip)."""
    if layer.startswith("F."):
        return "B." + layer[2:]
    if layer.startswith("B."):
        return "F." + layer[2:]
    return layer
