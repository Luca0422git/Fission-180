# SPDX-License-Identifier: LGPL-2.1-or-later
"""A symbol from a list of pins: a box with inputs left, outputs right, supplies at the top, grounds at the bottom, as a
data sheet's block drawing has it; pins 2.54 mm apart, on the grid."""

from . import auto_layout
from . import model as m
from ..i18n import tr

STEP = 2_540_000
SIDES = ("left", "right", "top", "bottom")


def side_of(pin):
    """Where a pin goes when nobody says."""
    name, kind = pin.get("name") or "", pin.get("kind", "passive")
    if auto_layout.is_ground(name):
        return "bottom"
    if kind == "power_in":
        return "top"
    if kind in ("output", "power_out", "open_collector", "open_emitter"):
        return "right"
    if kind == "input":
        return "left"
    return ""


def box(name, pins, prefix="U", library=""):
    """`pins`: [{"number", "name", "kind", "side"}]. ValueError for a number that is there twice."""
    if not pins:
        raise ValueError(tr("A symbol needs pins."))
    seen = set()
    sides = {side: [] for side in SIDES}
    rest = []
    for pin in pins:
        number = str(pin["number"]).strip()
        if number in seen:
            raise ValueError(tr("Pin {number} is there twice.", number=number))
        seen.add(number)
        side = pin.get("side") or side_of(pin)
        (sides[side] if side else rest).append(pin)
    for pin in rest:  # (what is neither: to the side that has fewer)
        sides["left" if len(sides["left"]) <= len(sides["right"]) else "right"].append(pin)
    if len(sides["top"]) + len(sides["bottom"]) and not sides["left"] and not sides["right"] and len(pins) > 2:
        sides["left"], sides["top"] = sides["top"], []

    def longest(side):
        return max((len(p.get("name") or "") for p in sides[side]), default=0)

    high = max(len(sides["left"]), len(sides["right"]), 1)
    letters = longest("left") + longest("right") + 3
    wide = max(len(sides["top"]), len(sides["bottom"]), -(-letters * 1_100_000 // STEP), 3)
    half_w = (wide // 2 + 1) * STEP
    room = -(-max(longest("top"), longest("bottom")) * 1_100_000 // STEP) if (sides["top"] or sides["bottom"]) else 0
    top = (high // 2 + 1 + (room if sides["top"] else 0)) * STEP
    bottom = top - (high + 1 + (room if sides["top"] else 0) + (room if sides["bottom"] else 0)) * STEP
    first = top - (1 + (room if sides["top"] else 0)) * STEP
    made = []

    def add(pin, x, y, angle):
        made.append(m.Pin(str(pin["number"]).strip(), pin.get("name") or "~", x, y, angle, STEP, pin.get("kind", "passive")))

    for n, pin in enumerate(sides["left"]):
        add(pin, -half_w - STEP, first - n * STEP, 0)
    for n, pin in enumerate(sides["right"]):
        add(pin, half_w + STEP, first - n * STEP, 180)
    for side, y, angle in (("top", top + STEP, 270), ("bottom", bottom - STEP, 90)):
        many = sides[side]
        start = -((len(many) - 1) // 2) * STEP
        for n, pin in enumerate(many):
            add(pin, start + n * STEP, y, angle)
    symbol = m.Symbol(name=name, library=library, pins=made, pin_name_offset=508_000)
    symbol.graphics.append(m.Graphic("rect", [(-half_w, top), (half_w, bottom)], width=254_000, fill="background", body=1))
    m.set_field(symbol, "Reference", prefix, x=-half_w, y=top + 1_270_000)
    m.set_field(symbol, "Value", name, x=-half_w, y=bottom - 1_270_000)
    for field in ("Footprint", "Datasheet", "Description"):
        m.set_field(symbol, field, "").hidden = True
    return symbol
