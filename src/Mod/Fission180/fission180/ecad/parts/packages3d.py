# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D shapes of Fission 180's packages, as plain records: solids("fission:chip?length=1.6...") -> [Solid].

Millimetres. x to the right, **y UP** (a footprint's y turned over), z off the board: z = 0 is the top of the board's
copper, where the feet stand. Leads that go through the board reach below 0. Every shape is built at its own origin, turned
by `turn` about z (counter-clockwise as seen from above) and then moved to `at`:

    box       size (x, y, z), its bottom's middle at the origin; `round`: the radius of its upright edges
    cylinder  radius, height, along `axis`; "z": stands on the origin; "x", "y": its middle at the origin
    cone      as a cylinder "z", `radius` below, `radius2` above
    ball      radius, its middle at the origin
    extrude   `points`, a closed outline. axis "z": (x, y), pulled up by `height`; "y": (x, z), pulled `height` / 2 to both sides
              along y (a bent lead); "x": (y, z), the same along x
    revolve   `points` (r, z), a closed outline, turned once around z

`pad`: the number of the pad a lead belongs to; `foot`: (x1, y1, x2, y2) on the board where it stands or goes through.
Shapes may touch or overlap: they are shown, not joined."""

import math
from dataclasses import dataclass, field

from . import packages as p

BLACK, GREY, WHITE, TIN, GOLD, COPPER = "#262626", "#8a8a8a", "#f2f2f0", "#c9ccd0", "#d8b04a", "#c98a5a"
LED_COLORS = {"red": "#e0202a", "green": "#25c04a", "blue": "#2a62e8", "yellow": "#f2c31b", "white": "#f4f4ee"}


@dataclass
class Solid:
    shape: str
    name: str = "body"
    color: str = BLACK
    material: str = "Plastic"  # "Plastic", "Ceramic", "Metal", "Glass"
    at: tuple = (0.0, 0.0, 0.0)
    turn: float = 0.0
    size: tuple = ()
    round: float = 0.0
    radius: float = 0.0
    radius2: float = 0.0
    height: float = 0.0
    axis: str = "z"
    points: list = field(default_factory=list)
    opacity: float = 1.0
    pad: str = ""
    foot: tuple = ()


SHAPES = {}


def shape(name):
    def put(function):
        SHAPES[name] = function
        return function

    return put


def solids(recipe):
    """The shapes of a recipe ("fission:..."); ValueError with a sentence when there is no such one."""
    kind, values = p.read_recipe(recipe)
    if kind.name not in SHAPES:
        raise ValueError("%s has no 3D shape" % kind.title)
    return SHAPES[kind.name](values)


# --------------------------------------------------------------------------------------------- pieces
def box(x, y, z, w, d, h, color=BLACK, name="body", material="Plastic", **more):
    return Solid("box", name, color, material, (x, y, z), size=(w, d, h), **more)


def rod(x, y, z, radius, height, color=BLACK, name="body", material="Plastic", **more):
    return Solid("cylinder", name, color, material, (x, y, z), radius=radius, height=height, **more)


def dot(x, y, top, radius=0.25, color="#d8d8d8"):
    """The printed mark for pin 1 on a body whose top is at `top`."""
    return rod(x, y, top - 0.02, radius, 0.03, color, "mark", "Ink")


def post(number, x, y, low, high, wide, thick=None, color=TIN, tip=0.0):
    """A straight lead through the board; `tip`: pointed at both ends by so much."""
    thick = thick or wide
    foot = (x - wide / 2, y - thick / 2, x + wide / 2, y + thick / 2)
    if not tip:
        return box(x, y, low, wide, thick, high - low, color, "lead", "Metal", pad=str(number), foot=foot)
    a, b = wide / 2, wide / 4
    outline = [(-b, low), (b, low), (a, low + tip), (a, high - tip), (b, high), (-b, high), (-a, high - tip), (-a, low + tip)]
    return Solid("extrude", "lead", color, "Metal", (x, y, 0.0), axis="y", height=thick, points=outline, pad=str(number), foot=foot)


# --------------------------------------------------------------------------------------------- families
@shape("chip")
def chip(v):
    long, wide, high, foot = v["length"], v["width"], v["height"], v["foot"]
    film = min(0.03, high / 10)
    out = []
    for number, side in (("1", -1), ("2", 1)):
        x = side * (long - foot) / 2
        out.append(box(x, 0, 0, foot, wide, high, TIN, "terminal", "Metal", pad=number, foot=(x - foot / 2, -wide / 2, x + foot / 2, wide / 2)))
    inner = long - 2 * foot
    kind = v["type"]
    if kind == "resistor":
        out.append(box(0, 0, film, inner, wide - 2 * film, high - 2 * film, WHITE, "body", "Ceramic"))
        out.append(box(0, 0, high - film, inner, wide - 2 * film, film, BLACK, "coat", "Plastic"))
    elif kind == "led":
        base = high * 0.4
        out[0].size = out[1].size = (foot, wide, base)
        out.append(box(0, 0, film, inner, wide - 2 * film, base - film, WHITE, "body", "Plastic"))
        out.append(box(0, 0, base, long * 0.62, wide * 0.96, high - base, "#f3ecc8", "lens", "Glass", opacity=0.75))
        out.append(box(-long / 2 + foot / 2, 0, base, foot * 0.4, wide * 0.6, 0.02, "#2c9a48", "mark", "Ink"))
    else:
        color, material = {"capacitor": ("#b89a78", "Ceramic"), "inductor": ("#5a5550", "Ceramic"), "diode": (BLACK, "Plastic"), "fuse": ("#e4e6e0", "Ceramic")}[kind]
        out.append(box(0, 0, film, inner, wide - 2 * film, high - 2 * film, color, "body", material))
        if kind == "diode":
            out.append(box(-inner / 2 + inner * 0.12, 0, high - film, inner * 0.16, wide * 0.9, film * 1.2, "#d8d8d8", "mark", "Ink"))
    return out


@shape("led_round")
def led_round(v):
    radius, rim, high = v["diameter"] / 2, v["rim"] / 2, v["height"]
    color = LED_COLORS[v["color"]]
    thick = min(1.0, high / 6)
    turn = math.acos(min(1.0, radius / rim))
    edge = [(rim * math.cos(a), rim * math.sin(a)) for a in (-math.pi + turn + (2 * math.pi - 2 * turn) * k / 40 for k in range(41))]
    straight = high - radius
    dome = [(0.0, thick), (radius, thick), (radius, straight)]
    dome += [(radius * math.cos(math.radians(a)), straight + radius * math.sin(math.radians(a))) for a in range(10, 90, 10)] + [(0.0, high)]
    half, lead = v["pitch"] / 2, v["lead"]
    return [
        Solid("extrude", "rim", color, "Glass", points=edge, height=thick, opacity=0.8),
        Solid("revolve", "lens", color, "Glass", points=dome, opacity=0.8),
        post(1, -half, 0, -3.0, thick / 2, lead), post(2, half, 0, -3.5, thick / 2, lead),
    ]


@shape("header")
def header(v):
    each = v["pins"] // v["rows"]
    out = []
    for number, x, y in p.post_places(v["rows"], v["pins"], v["pitch"]):
        out.append(post(number, x, -y, -v["tail"], v["thick"] + v["up"], v["square"], color=GOLD, tip=v["square"] * 0.6))
    cut = v["pitch"] * 0.12  # (the notches between the pins)
    wide, long = v["wide"] / 2, each * v["pitch"] / 2
    right = []
    for k in range(each):
        top = long - k * v["pitch"]
        low = top - v["pitch"]
        right += [(wide - cut, top), (wide, top - cut), (wide, low + cut), (wide - cut, low)]
    outline = [q for k, q in enumerate(right) if not k or q != right[k - 1]]
    outline += [(-x, y) for x, y in reversed(outline)]
    return [Solid("extrude", "body", BLACK, "Plastic", points=outline, height=v["thick"])] + out


# --------------------------------------------------------------------------------------------- checks
def bounds(shapes):
    """(x1, y1, z1, x2, y2, z2) of the shapes together (balls, revolved shapes and turned ones: their box)."""
    low, high = [1e9] * 3, [-1e9] * 3
    for one in shapes:
        for point in _corners(one):
            c, s = math.cos(math.radians(one.turn)), math.sin(math.radians(one.turn))
            x, y, z = point
            place = (one.at[0] + x * c - y * s, one.at[1] + x * s + y * c, one.at[2] + z)
            low = [min(a, b) for a, b in zip(low, place)]
            high = [max(a, b) for a, b in zip(high, place)]
    return tuple(low + high)


def _corners(one):
    if one.shape == "box":
        w, d, h = one.size
        return [(x, y, z) for x in (-w / 2, w / 2) for y in (-d / 2, d / 2) for z in (0, h)]
    if one.shape == "ball":
        r = one.radius
        return [(x, y, z) for x in (-r, r) for y in (-r, r) for z in (-r, r)]
    if one.shape == "revolve":
        r = max(q[0] for q in one.points)
        return [(x, y, q[1]) for q in one.points for x in (-r, r) for y in (-r, r)]
    if one.shape == "extrude":
        h = one.height
        if one.axis == "z":
            return [(x, y, z) for x, y in one.points for z in (0, h)]
        if one.axis == "y":
            return [(x, y, z) for x, z in one.points for y in (-h / 2, h / 2)]
        return [(x, y, z) for y, z in one.points for x in (-h / 2, h / 2)]
    r, h = max(one.radius, one.radius2), one.height
    if one.axis == "z":
        return [(x, y, z) for x in (-r, r) for y in (-r, r) for z in (0, h)]
    if one.axis == "x":
        return [(x, y, z) for x in (-h / 2, h / 2) for y in (-r, r) for z in (-r, r)]
    return [(x, y, z) for x in (-r, r) for y in (-h / 2, h / 2) for z in (-r, r)]


def loose_feet(footprint, shapes=None):
    """Sentences: which leads do not stand on (or go through) the pad of their number, and which pads have no lead."""
    from .draft import _own

    shapes = solids(footprint.models[0].path) if shapes is None else shapes
    pads = {}
    for pad in footprint.pads:
        pads.setdefault(pad.number, []).append(pad)
    wrong, seen = [], set()
    for one in shapes:
        if not one.pad:
            continue
        seen.add(one.pad)
        x1, y1, x2, y2 = one.foot
        good = False
        for pad in pads.get(one.pad, ()):
            inside = True
            for x, y in ((x1, y1), (x1, y2), (x2, y1), (x2, y2)):
                x, y, w, h = _own(pad, x, -y)
                if pad.drill:
                    w, h = pad.drill / 2e6, (pad.drill_height or pad.drill) / 2e6
                    a, b = max(0.0, abs(x) - max(0.0, w - h)), max(0.0, abs(y) - max(0.0, h - w))
                    inside &= math.hypot(a, b) <= min(w, h) + 1e-6
                else:
                    inside &= abs(x) <= w + 1e-6 and abs(y) <= h + 1e-6
            good |= inside
        if not good:
            wrong.append("%s: the lead of pin %s is not on its pad" % (footprint.name, one.pad))
    wrong += ["%s: pad %s has no lead" % (footprint.name, number) for number in pads if number and number not in seen]
    return wrong
