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
from ...i18n import tr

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
        raise ValueError(tr("{kind} has no 3D shape", kind=kind.title))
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


@shape("socket")
def socket(v):
    each = v["pins"] // v["rows"]
    out = [box(0, 0, 0, v["wide"], each * v["pitch"], v["thick"], BLACK)]
    for number, x, y in p.post_places(v["rows"], v["pins"], v["pitch"]):
        out.append(box(x, -y, v["thick"], v["square"] * 1.5, v["square"] * 1.5, 0.01, "#050505", "hole", "Plastic"))
        out.append(post(number, x, -y, -v["tail"], 0.3, v["square"], color=GOLD))
    return out


# -- leads
def wing(number, tip, half, turn, place, wide, thick, foot, exit_at, color=TIN):
    """A gull-wing lead: its foot ends at `tip` from the middle, it leaves the body (`half` wide) at the height `exit_at`.
    turn: 0 to the right, 90 up; place: how far along the side."""
    foot = max(0.05, min(foot, tip - half - 0.12))
    heel = tip - foot
    knee = half + (heel - half) * 0.4
    c = thick
    points = [(half - 0.05, exit_at), (knee, exit_at), (heel, 0), (tip, 0), (tip, c), (heel + c * 0.45, c), (knee + c * 0.45, exit_at + c), (half - 0.05, exit_at + c)]
    a, b, w = heel, tip, wide / 2
    if turn in (0, 180):
        at, box_ = (0.0, place, 0.0), ((a, place - w, b, place + w) if turn == 0 else (-b, place - w, -a, place + w))
    else:
        at, box_ = (place, 0.0, 0.0), ((place - w, a, place + w, b) if turn == 90 else (place - w, -b, place + w, -a))
    return Solid("extrude", "lead", color, "Metal", at, turn=turn, axis="y", height=wide, points=points, pad=str(number), foot=box_)


def tucked(number, side, outer, wide, thick, foot, exit_at):
    """A lead that comes out of the body's end, goes down and under it (SMA, tantalum)."""
    c = thick
    points = [(outer - c - 0.1, exit_at), (outer - c, exit_at), (outer - c, c), (outer - foot, c), (outer - foot, 0), (outer, 0), (outer, exit_at + c), (outer - c - 0.1, exit_at + c)]
    x1, x2 = (outer - foot, outer) if side > 0 else (-outer, foot - outer)
    return Solid("extrude", "lead", TIN, "Metal", (0.0, 0.0, 0.0), turn=0 if side > 0 else 180, axis="y", height=wide, points=points, pad=str(number), foot=(x1, -wide / 2, x2, wide / 2))


def molded(width, length, low, high, color=BLACK, along=True, slope=0.12):
    """A molded body: its long sides (or all, with along=None) lean in above and below the leads' height."""
    middle = (low + high) / 2
    lean = min(slope * (high - low), width / 8, length / 8)
    if along:
        half = width / 2
        points = [(-half + lean, low), (half - lean, low), (half, middle), (half - lean, high), (-half + lean, high), (-half, middle)]
        return Solid("extrude", "body", color, "Plastic", axis="y", height=length, points=points)
    half = length / 2
    points = [(-half + lean, low), (half - lean, low), (half, middle), (half - lean, high), (-half + lean, high), (-half, middle)]
    return Solid("extrude", "body", color, "Plastic", axis="x", height=width, points=points)


@shape("tantalum")
def tantalum(v):
    long, wide, high = v["length"], v["width"], v["height"]
    thick = 0.12
    out = [box(0, 0, 0.05, long - 2 * thick, wide, high - 0.05, "#d9a73a", "body")]
    for number, side in ((1, -1), (2, 1)):
        out.append(tucked(number, side, v["span"] / 2, v["lead"], thick, v["foot"], high * 0.45))
    out.append(box(-long / 2 + thick + long * 0.1, 0, high - 0.01, long * 0.1, wide, 0.02, "#5b3a12", "mark", "Ink"))
    return out


@shape("smx")
def smx(v):
    high, thick = v["height"], 0.22
    out = [molded(v["length"], v["width"], 0.1, high)]
    for number, side in ((1, -1), (2, 1)):
        lead = tucked(number, side, v["span"] / 2, v["lead"], thick, v["foot"], high * 0.45)
        lead.points[0] = (v["length"] / 2 - 0.1, lead.points[0][1])
        lead.points[-1] = (v["length"] / 2 - 0.1, lead.points[-1][1])
        out.append(lead)
    out.append(box(-v["length"] / 2 + 0.85, 0, high - 0.01, 0.5, v["width"], 0.02, "#d8d8d8", "mark", "Ink"))
    return out


@shape("sod")
def sod(v):
    high, half = v["height"], v["length"] / 2
    thick = min(0.15, high / 6)
    out = [molded(v["length"], v["width"], 0.05, high)]
    for number, turn in ((1, 180), (2, 0)):
        if v["span"] > 2:
            out.append(wing(number, v["span"] / 2, half, turn, 0, v["lead"], thick, v["foot"], high * 0.45))
        else:
            side = 1 if turn == 0 else -1
            a, b = v["span"] / 2 - v["foot"], v["span"] / 2
            x = side * (half - 0.1 + b) / 2
            foot = (a, -v["lead"] / 2, b, v["lead"] / 2) if side > 0 else (-b, -v["lead"] / 2, -a, v["lead"] / 2)
            out.append(box(x, 0, 0, b - half + 0.1, v["lead"], thick, TIN, "lead", "Metal", pad=str(number), foot=foot))
    out.append(box(-half * 0.68, 0, high - 0.01, v["length"] * 0.1, v["width"] * 0.97, 0.02, "#d8d8d8", "mark", "Ink"))
    return out


@shape("melf")
def melf(v):
    radius, long, foot = v["diameter"] / 2, v["length"], v["foot"]
    out = []
    color, material = ("#6fa8c8", "Ceramic") if v["type"] == "resistor" else ("#b5502c", "Glass")
    out.append(rod(0, 0, radius, radius * 0.94, long - 2 * foot, color, "body", material, axis="x"))
    for number, side in ((1, -1), (2, 1)):
        x = side * (long - foot) / 2
        out.append(rod(x, 0, radius, radius, foot, TIN, "terminal", "Metal", axis="x", pad=str(number), foot=(x - foot / 2, -0.05, x + foot / 2, 0.05)))
    if v["type"] == "diode":
        out.append(rod(-(long / 2 - foot) + long * 0.06, 0, radius, radius * 0.95, long * 0.07, "#1c1c1c", "mark", "Ink", axis="x"))
    return out


@shape("soic")
def soic(v):
    high, width, length = v["height"], v["width"], v["length"]
    low = 0.1
    thick = 0.2 if v["pitch"] > 0.7 else 0.15
    out = [molded(width, length, low, high)]
    for number, side, y in p.dual_places(v["pins"], v["pitch"]):
        out.append(wing(number, v["span"] / 2, width / 2, 0 if side > 0 else 180, -y, v["lead"], thick, v["foot"], (low + high) / 2 - thick / 2))
    if v["thermal_width"] and v["thermal_length"]:
        out.append(thermal(v["pins"] + 1, min(v["thermal_width"], width - 0.2), v["thermal_length"], low))
    radius = min(0.4, width / 12)
    out.append(dot(-width / 2 + radius * 2.4, length / 2 - radius * 2.2, high, radius))
    return out


def thermal(number, wide, long, low):
    wide, long = wide * 0.98, long * 0.98
    return box(0, 0, 0, wide, long, low + 0.02, TIN, "thermal", "Metal", pad=str(number), foot=(-wide / 2, -long / 2, wide / 2, long / 2))


@shape("sot23")
def sot23(v):
    high, width, length = v["height"], v["width"], v["length"]
    thick = 0.13
    out = [molded(width, length, 0.05, high)]
    for number, side, row in p.SOT23_ROWS[v["pins"]]:
        out.append(wing(number, v["span"] / 2, width / 2, 0 if side > 0 else 180, -row * v["pitch"], v["lead"], thick, v["foot"], high * 0.45))
    if v["pins"] > 3:
        out.append(dot(-width / 2 + 0.35, length / 2 - 0.4, high, 0.13))
    return out


@shape("sot223")
def sot223(v):
    high, width, length = v["height"], v["width"], v["length"]
    out = [molded(width, length, 0.05, high)]
    for number, row in ((1, 1), (2, 0), (3, -1)):
        out.append(wing(number, v["span"] / 2, width / 2, 180, row * v["pitch"], v["lead"], 0.28, v["foot"], 0.8))
    out.append(wing(v["tab_pin"], v["span"] / 2, width / 2, 0, 0, v["tab"], 0.28, v["foot"], 0.8))
    return out


@shape("sot89")
def sot89(v):
    high, half = v["height"], v["span"] / 2
    middle = half - v["width"] / 2
    out = [molded(v["width"], v["length"], 0.02, high)]
    out[0].at = (middle, 0.0, 0.0)
    for number, row in ((1, 1), (3, -1)):
        y = row * v["pitch"]
        out.append(box((-half + middle) / 2, y, 0, half + middle, v["lead"], 0.4, TIN, "lead", "Metal", pad=str(number), foot=(-half, y - v["lead"] / 2, -half + v["foot"], y + v["lead"] / 2)))
    out.append(box(0.05, 0, 0, 2 * half + 0.1, v["lead"], 0.4, TIN, "lead", "Metal", pad="2", foot=(-half, -v["lead"] / 2, -half + v["foot"], v["lead"] / 2)))
    long = v["width"] * 0.55
    out.append(box(half + 0.1 - long / 2, 0, 0, long, v["tab"], 0.4, TIN, "tab", "Metal", pad="2", foot=(half + 0.1 - long, -v["tab"] / 2, half + 0.1, v["tab"] / 2)))
    return out


@shape("dpak")
def dpak(v):
    high, half = v["height"], v["span"] / 2
    lip = p.dpak_lip(v)
    right = half - lip
    left = right - v["length"]
    thick = 0.5 if v["span"] < 12 else 1.27
    out = [molded(v["length"], v["width"], 0.02, high)]
    out[0].at = ((left + right) / 2, 0.0, 0.0)
    bent = 0.5
    for number, y in p.dpak_places(v):
        out.append(wing(number, half, -left, 180, -y, v["lead"], bent, v["foot"], high * 0.4))
    if v["pins"] == 2:
        out.append(box(left - 0.4, 0, high * 0.4, 1.0, v["lead"], bent, TIN, "stub", "Metal"))
    long, wide = v["tab_length"] - 0.1, v["tab_width"]
    x = half - long / 2
    out.append(box(x, 0, 0, long, wide, thick, TIN, "tab", "Metal", pad=str(p.dpak_tab(v)), foot=(x - long / 2, -wide / 2, half, wide / 2)))
    return out


@shape("qfp")
def qfp(v):
    high, width, length = v["height"], v["width"], v["length"]
    low, thick = 0.1, 0.14
    cut = min(0.5, width / 14)
    a, b = width / 2, length / 2
    outline = [(-a + cut, -b), (a - cut, -b), (a, -b + cut), (a, b - cut), (a - cut, b), (-a + cut, b), (-a, b - cut), (-a, -b + cut)]
    out = [Solid("extrude", "body", BLACK, "Plastic", (0.0, 0.0, low), points=outline, height=high - low)]
    along = v["span"] / 2 + (length - width) / 2
    for number, side, place in p.quad_places(v["pins"], v["pitch"]):
        turn = (180, 270, 0, 90)[side]
        flat = side in (0, 2)
        out.append(wing(number, v["span"] / 2 if flat else along, a if flat else b, turn, -place if flat else place, v["lead"], thick, v["foot"], (low + high) / 2 - thick / 2))
    if v["thermal_width"] and v["thermal_length"]:
        out.append(thermal(v["pins"] + 1, min(v["thermal_width"], width - 1), min(v["thermal_length"], length - 1), low))
    radius = min(0.5, width / 16)
    out.append(dot(-a + radius * 2.4, b - radius * 2.4, high, radius))
    return out


def _flat_leads(v, places, out):
    """The terminals of a leadless package: 0.2 mm high, their ends flush with the body."""
    a, b, foot, lead = v["width"] / 2, v["length"] / 2, v["foot"], v["lead"]
    for number, side, place in places:  # side: 0 left, 1 bottom, 2 right, 3 top (y up)
        if side in (0, 2):
            sign = -1 if side == 0 else 1
            x, y, w, d = sign * (a - foot / 2 + 0.005), -place, foot + 0.01, lead
        else:
            sign = -1 if side == 1 else 1
            x, y, w, d = place, sign * (b - foot / 2 + 0.005), lead, foot + 0.01
        out.append(box(x, y, 0, w, d, 0.2, TIN, "terminal", "Metal", pad=str(number), foot=(x - w / 2, y - d / 2, x + w / 2, y + d / 2)))


@shape("qfn")
def qfn(v):
    out = [box(0, 0, 0.02, v["width"], v["length"], v["height"] - 0.02)]
    _flat_leads(v, p.quad_places(v["pins"], v["pitch"]), out)
    if v["thermal_width"] and v["thermal_length"]:
        out.append(thermal(v["pins"] + 1, v["thermal_width"] * 0.9, v["thermal_length"] * 0.9, 0.02))
    out.append(dot(-v["width"] / 2 + 0.6, v["length"] / 2 - 0.6, v["height"], min(0.25, v["width"] / 14)))
    return out


@shape("dfn")
def dfn(v):
    out = [box(0, 0, 0.02, v["width"], v["length"], v["height"] - 0.02)]
    _flat_leads(v, [(n, 0 if side < 0 else 2, y) for n, side, y in p.dual_places(v["pins"], v["pitch"])], out)
    if v["thermal_width"] and v["thermal_length"]:
        out.append(thermal(v["pins"] + 1, v["thermal_width"] * 0.8, v["thermal_length"] * 0.9, 0.02))
    out.append(dot(-v["width"] / 2 + 0.45, v["length"] / 2 - 0.45, v["height"], min(0.2, v["width"] / 12)))
    return out


@shape("bga")
def bga(v):
    ball = v["ball"]
    gap = ball * 0.75
    out = [box(0, 0, gap, v["width"], v["length"], (v["height"] - gap) * 0.35, "#2f5a3c", "substrate"),
           box(0, 0, gap + (v["height"] - gap) * 0.35, v["width"] * 0.94, v["length"] * 0.94, (v["height"] - gap) * 0.65, BLACK)]
    pad = p.ball_land(ball) / 2 * 0.7
    for number, x, y in p.ball_places(v):
        out.append(Solid("ball", "ball", TIN, "Metal", (x, -y, ball * 0.42), radius=ball / 2 * 0.92, pad=number, foot=(x - pad, -y - pad, x + pad, -y + pad)))
    out.append(dot(-v["width"] / 2 * 0.94 + 0.7, v["length"] / 2 * 0.94 - 0.7, v["height"], 0.25))
    return out


@shape("dip")
def dip(v):
    high, width, length = v["height"], v["width"], v["length"]
    low = 0.5
    out = [molded(width, length, low, high - 0.1)]
    c, half, row = 0.25, width / 2, v["row"] / 2
    z = (low + high) / 2 - c / 2
    broad = min(1.5, v["pitch"] * 0.6)
    for number, side, y in p.dual_places(v["pins"], v["pitch"]):
        turn = 0 if side > 0 else 180
        x = side * row
        shoulder = [(half - 0.1, z), (row - c / 2, z), (row - c / 2, 0.4), (row + c / 2, 0.4), (row + c / 2, z + c), (half - 0.1, z + c)]
        out.append(Solid("extrude", "shoulder", TIN, "Metal", (0.0, -y, 0.0), turn=turn, axis="y", height=broad, points=shoulder))
        foot = (x - c / 2, -y - v["lead"] / 2, x + c / 2, -y + v["lead"] / 2)
        out.append(box(x, -y, -3.2, c, v["lead"], 3.7, TIN, "lead", "Metal", pad=str(number), foot=foot))
    out.append(rod(0, length / 2 - 0.6, high - 0.12, min(1.0, width / 6), 0.03, "#4a4a4a", "mark", "Ink"))
    return out


@shape("to92")
def to92(v):
    radius, flat = v["diameter"] / 2, v["depth"] - v["diameter"] / 2
    turn = math.degrees(math.asin(flat / radius))
    outline = [(radius * math.cos(math.radians(a)), radius * math.sin(math.radians(a))) for a in _between(-turn, 180 + turn, 32)]
    out = [Solid("extrude", "body", BLACK, "Plastic", (0.0, 0.0, v["lift"]), points=outline, height=v["height"])]
    for number in (1, 2, 3):
        x, top = (number - 2) * v["pitch"], v["lift"] + 0.2
        inner = (number - 2) * 1.27
        lead = post(number, x, 0, -2.5, top if abs(x - inner) < 0.01 else v["lift"] / 2, v["lead"])
        out.append(lead)
        if abs(x - inner) > 0.01:  # (spread leads: bent from 1.27 mm apart)
            h, w = v["lift"] / 2, v["lead"] / 2
            out.append(Solid("extrude", "bend", TIN, "Metal", (0.0, 0.0, 0.0), axis="y", height=v["lead"], points=[(x - w, h), (x + w, h), (inner + w, top), (inner - w, top)]))
    return out


def _between(start, end, steps):
    return [start + (end - start) * k / steps for k in range(steps + 1)]


@shape("to220")
def to220(v):
    lift, wide, back = v["lift"], v["width"], v["back"]
    molding = v["height"] * 0.6
    out = [box(0, back - 1.27 / 2, lift, wide, 1.27, v["height"], TIN, "tab", "Metal")]
    front = v["depth"] - back
    out.append(box(0, (back - 1.0 - front) / 2, lift - 0.02, wide - 0.1, back - 1.0 + front, molding))
    out.append(rod(0, back - 1.27 / 2, lift + v["height"] - 2.8, 1.8, 1.29, "#303236", "hole", "Metal", axis="y"))
    first = (v["pins"] - 1) / 2 * v["pitch"]
    for k in range(v["pins"]):
        out.append(post(k + 1, k * v["pitch"] - first, 0, -3.0, lift + 0.5, v["lead"], 0.5))
    return out


# -- cans, axial parts, discs
def can(radius, low, high, color, name="body"):
    """An aluminium can with a groove near its foot and rounded edges."""
    r, bead = radius, min(1.2, (high - low) / 5)
    e = min(0.4, radius / 6)
    points = [(0, low), (r - e, low), (r, low + e), (r, low + bead), (r - e * 0.8, low + bead * 1.35), (r, low + bead * 1.7), (r, high - e), (r - e, high), (0, high)]
    return Solid("revolve", name, color, "Plastic" if name == "body" else "Metal", points=points)


@shape("can_radial")
def can_radial(v):
    radius, high = v["diameter"] / 2, v["height"]
    out = [can(radius, 0.0, high, "#23273a"), rod(0, 0, high - 0.02, radius * 0.86, 0.04, "#c4c8cc", "top", "Metal")]
    stripe = [(radius * 1.005 * math.cos(math.radians(a)), radius * 1.005 * math.sin(math.radians(a))) for a in _between(-22, 22, 8)]
    stripe += [(x * 0.97, y * 0.97) for x, y in reversed(stripe)]
    out.append(Solid("extrude", "mark", "#c9cdd6", "Ink", (0.0, 0.0, high * 0.28), points=stripe, height=high * 0.66))
    for number, x in ((1, -v["pitch"] / 2), (2, v["pitch"] / 2)):
        out.append(wire(number, x, 0, -3.0, 0.1, v["lead"]))
    return out


def wire(number, x, y, low, high, thick):
    """A round lead through the board."""
    r = thick / 2 * 0.7071
    return rod(x, y, low, thick / 2, high - low, TIN, "lead", "Metal", pad=str(number), foot=(x - r, y - r, x + r, y + r))


@shape("can_smd")
def can_smd(v):
    half, cut, high = v["base"] / 2, p.can_cut(v), v["height"]
    base = min(1.4, high * 0.22)
    outline = [(-half + cut, -half), (half, -half), (half, half), (-half + cut, half), (-half, half - cut), (-half, -half + cut)]
    out = [Solid("extrude", "base", BLACK, "Plastic", (0.0, 0.0, 0.1), points=outline, height=base)]
    out.append(can(v["diameter"] / 2, base + 0.05, high, "#c4c8cc", "body"))
    radius = v["diameter"] / 2 * 0.93
    side = [(radius * math.cos(math.radians(a)), radius * math.sin(math.radians(a))) for a in _between(-55, 55, 14)]  # (the black half moon at the - side)
    out.append(Solid("extrude", "mark", "#1d1d1d", "Ink", (0.0, 0.0, high - 0.01), points=side, height=0.03))
    foot = v["pad_length"] - (v["gap"] / 2 + v["pad_length"] - half) + 0.35
    for number, sign in ((1, -1), (2, 1)):
        x = sign * (half + 0.35 - foot / 2)
        out.append(box(x, 0, 0, foot, v["lead"], 0.12, TIN, "lead", "Metal", pad=str(number), foot=(x - foot / 2, -v["lead"] / 2, x + foot / 2, v["lead"] / 2)))
    return out


@shape("axial")
def axial(v):
    radius, half, reach, r = v["diameter"] / 2, v["length"] / 2, v["pitch"] / 2, v["lead"] / 2
    z = max(radius, r) + 0.05
    kind = v["type"]
    if kind == "diode":
        color, material = ("#c0562e", "Glass") if v["diameter"] < 2.4 else (BLACK, "Plastic")
        out = [rod(0, 0, z, radius, 2 * half, color, "body", material, axis="x"), rod(-half + v["length"] * 0.16, 0, z, radius * 1.01, v["length"] * 0.12, "#1c1c1c" if material == "Glass" else "#d0d3d6", "mark", "Ink", axis="x")]
    else:
        color = "#d9c19a" if kind == "resistor" else "#4d7a52"
        out = [rod(0, 0, z, radius * 0.88, 2 * half * 0.9, color, "body", "Ceramic", axis="x")]
        for side in (-1, 1):
            out.append(rod(side * half * 0.76, 0, z, radius, 2 * half * 0.24, color, "body", "Ceramic", axis="x"))
        for place, band in ((-0.76, "#7a4a22"), (-0.36, "#151515"), (-0.08, "#e07b1f"), (0.76, "#c9a227")):  # (10 kOhm, 5 %)
            out.append(rod(place * half, 0, z, radius * (1.01 if abs(place) > 0.6 else 0.89), 2 * half * 0.09, band, "mark", "Ink", axis="x"))
    for number, side in ((1, -1), (2, 1)):
        x = side * reach
        middle, long = side * (half + reach) / 2, reach - half
        out.append(rod(middle, 0, z, r, long + 2 * r, TIN, "lead", "Metal", axis="x"))
        out.append(wire(number, x, 0, -3.0, z + r, v["lead"]))
    return out


@shape("disc")
def disc(v):
    long, wide, high = v["length"], v["width"], v["height"]
    if v["style"] == "box":
        out = [box(0, 0, 0.1, long, wide, high, "#c23a2b", round=0.3)]
    else:
        radius = long / 2
        z = high - radius if high > long else high - radius + 0.3
        out = [rod(0, 0, max(z, radius + 0.1), radius, wide * 0.8, "#c8792c", "body", "Ceramic", axis="y")]
    top = 1.0 if v["style"] == "box" else max(0.8, long * 0.35)
    return out + [wire(number, side * v["pitch"] / 2, 0, -3.0, top, v["lead"]) for number, side in ((1, -1), (2, 1))]


@shape("crystal_can")
def crystal_can(v):
    half, radius, high = v["length"] / 2 - v["width"] / 2, v["width"] / 2, v["height"]

    def oval(grow):
        r = radius + grow
        right = [(half + r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in _between(-90, 90, 16)]
        return right + [(-x, -y) for x, y in right]

    out = [Solid("extrude", "base", TIN, "Metal", (0.0, 0.0, 0.1), points=oval(0.0), height=0.5), Solid("extrude", "body", "#b9bdc2", "Metal", (0.0, 0.0, 0.6), points=oval(-0.35), height=high - 0.6)]
    return out + [wire(1, -v["pitch"] / 2, 0, -3.0, 0.2, v["lead"]), wire(2, v["pitch"] / 2, 0, -3.0, 0.2, v["lead"])]


@shape("crystal_smd")
def crystal_smd(v):
    long, wide, high = v["length"], v["width"], v["height"]
    out = [box(0, 0, 0.05, long, wide, high * 0.6, "#6b6257", "body", "Ceramic", round=0.1), box(0, 0, 0.05 + high * 0.6, long * 0.9, wide * 0.88, high * 0.4 - 0.05, "#c8ccd0", "lid", "Metal", round=0.2)]
    for number, x, y in p.crystal_places(v):
        w, d = min(v["pad_length"] * 0.8, long / 2 - 0.2), min(v["pad_width"] * 0.8, wide if v["pins"] == 2 else wide / 2 - 0.2)
        cx = math.copysign(min(long / 2, abs(x) + v["pad_length"] / 2 - 0.05) - w / 2, x)
        cy = 0.0 if v["pins"] == 2 else math.copysign(wide / 2 - d / 2, -y)
        out.append(box(cx, cy, 0, w, d, 0.1, GOLD, "terminal", "Metal", pad=str(number), foot=(cx - w / 2, cy - d / 2, cx + w / 2, cy + d / 2)))
    return out


# -- connectors, switches
@shape("terminal_block")
def terminal_block(v):
    pitch, front, high = v["pitch"], v["front"], v["height"]
    back = v["depth"] - front  # (y up: the wires come from -y)
    green = "#2c8a47"
    profile = [(-front, 0), (back, 0), (back, high * 0.72), (back * 0.62, high), (-front * 0.62, high), (-front, high * 0.72)]
    out = [Solid("extrude", "body", green, "Plastic", axis="x", height=pitch * v["pins"], points=profile)]
    for number, x in p.line_places(v["pins"], pitch):
        out.append(rod(x, 0, high - 0.02, pitch * 0.36, 0.04, "#1d5a30", "well", "Plastic"))
        out.append(rod(x, 0, high, pitch * 0.3, 0.12, TIN, "screw", "Metal"))
        out.append(box(x, 0, high + 0.1, pitch * 0.52, 0.6, 0.04, "#565a5e", "slot", "Metal"))
        out.append(box(x, -front - 0.01, high * 0.12, pitch * 0.6, 0.06, high * 0.42, "#101510", "mouth", "Plastic"))
        out.append(post(number, x, 0, -3.5, 0.5, v["lead"]))
    return out


@shape("jst")
def jst(v):
    places = p.line_places(v["pins"], v["pitch"])
    half = places[-1][1] + v["ends"]
    back, front, high = v["back"], v["depth"] - v["back"], v["height"]
    wall = 0.6
    ivory = "#ece6d2"
    out = [box(0, (back - front) / 2, 0, 2 * half, v["depth"], 1.6, ivory)]
    out.append(box(0, back - wall / 2, 1.6, 2 * half, wall, high - 1.6, ivory, "wall"))
    side = (2 * half - v["pitch"]) / 2 if v["pins"] > 1 else half * 0.6
    for sign in (-1, 1):
        out.append(box(sign * (half - wall / 2), (back - front) / 2, 1.6, wall, v["depth"], high - 1.6, ivory, "wall"))
        out.append(box(sign * (half - side * 0.36), -front + wall / 2, 1.6, side * 0.72, wall, high - 1.6, ivory, "wall"))
    for number, x in places:
        out.append(post(number, x, 0, -v["tail"], high - 0.8, v["lead"], tip=0.3))
    return out


@shape("usb_c")
def usb_c(v):
    depth, high = v["depth"], v["height"]
    mouth, thick = (8.34, 2.56), 0.3

    def pill(wide, tall):
        r = tall / 2
        right = [(wide / 2 - r + r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in _between(-90, 90, 12)]
        return right + [(-x, -z) for x, z in right]

    def ring(outer, inner):  # (a shell open at the front, as two halves)
        cut = [q for q in outer if q[1] >= -1e-9], [q for q in inner if q[1] >= -1e-9]
        upper = sorted(cut[0], key=lambda q: -q[0]) + sorted(cut[1], key=lambda q: q[0])
        return upper, [(x, -z) for x, z in upper]

    middle = high / 2
    big, small = pill(v["length"], high), pill(*mouth)
    out = []
    for half in ring(big, small):
        out.append(Solid("extrude", "shell", TIN, "Metal", (0.0, 0.0, middle), axis="y", height=depth, points=half))
    out.append(Solid("extrude", "back", "#1b1b1b", "Plastic", (0.0, depth / 2 - 0.6, middle), axis="y", height=1.0, points=small))
    out.append(box(0, -0.6, middle - 0.35, 6.7, depth - 2.4, 0.7, "#1b1b1b", "body"))
    back = depth / 2
    y1, y2 = back, back + 0.75
    for number, x, wide in p.USB_C_PADS:
        w = min(wide, 0.5) * 0.8
        for one in (number, p.USB_C_SAME.get(number)):
            if one:
                out.append(box(x, (y1 + y2) / 2, 0, w, y2 - y1, 0.15, GOLD, "lead", "Metal", pad=one, foot=(x - w / 2, y1, x + w / 2, y2)))
    for x, y, long in p.USB_C_LEGS:
        d = long - 0.7
        out.append(box(x, -y, -0.9, 0.3, d, 0.9 + middle, TIN, "leg", "Metal", pad="SH", foot=(x - 0.15, -y - d / 2, x + 0.15, -y + d / 2)))
    return out


@shape("barrel_jack")
def barrel_jack(v):
    long, wide, high = v["length"], v["width"], v["height"]
    left = -long / 2
    radius = v["bore"] / 2 + 0.35
    z = high - wide / 2
    front = 3.5
    # the front frame with its round mouth: two halves around the hole
    r = [(radius * math.cos(math.radians(a)), radius * math.sin(math.radians(a))) for a in _between(-90, 90, 20)]
    a = wide / 2
    half = [(0.0, -z), (a, -z), (a, high - z), (0.0, high - z)] + list(reversed(r))
    out = []
    for points in (half, [(-y, q) for y, q in half]):
        out.append(Solid("extrude", "body", BLACK, "Plastic", (left + front / 2, 0.0, z), axis="x", height=front, points=points))
    barrel = [(y, q) for y, q in ((a * 0.94 * math.cos(math.radians(t)), a * 0.94 * math.sin(math.radians(t))) for t in _between(0, 180, 20))]
    outer = barrel + [(-a * 0.94, -z), (a * 0.94, -z)]
    deep = long - front - 9.0 + front  # (the plug goes in 9 mm)
    hollow = 9.0 - front
    inner_half = [(0.0, -z), (a * 0.94, -z)] + [q for q in barrel if q[0] >= -1e-9] + list(reversed(r))
    for points in (inner_half, [(-y, q) for y, q in inner_half]):
        out.append(Solid("extrude", "body", BLACK, "Plastic", (left + front + hollow / 2, 0.0, z), axis="x", height=hollow, points=points))
    out.append(Solid("extrude", "body", BLACK, "Plastic", (long / 2 - deep / 2, 0.0, z), axis="x", height=deep, points=outer))
    out.append(rod(left + front + hollow / 2 + 1.0 - 0.5, 0, z, 1.0, 9.0 - 2.0, TIN, "pin", "Metal", axis="x"))
    for number, x, y, w, d in p.jack_places(v):
        out.append(box(x, -y, -3.0, w if w > d else 0.4, d if d > w else 0.4, 3.5 if number != 3 else 4.5, TIN, "lead", "Metal", pad=str(number), foot=(x - w / 2, -y - d / 2, x + w / 2, -y + d / 2)))
    return out


def _button(v, base):
    size, high = v["size"], v["height"]
    return [
        box(0, 0, 0.0, size, size, base, BLACK), box(0, 0, base, size * 0.96, size * 0.96, 0.2, TIN, "plate", "Metal"),
        rod(0, 0, base + 0.2, v["button"] / 2, high - base - 0.2, BLACK, "button"),
    ]


@shape("tact")
def tact(v):
    out = _button(v, 3.3 if v["height"] > 4 else v["height"] * 0.7)
    for number, x, y in p.tact_places(v):
        side = 1 if x > 0 else -1
        inner = v["size"] / 2 - 0.1
        out.append(box(side * (inner + abs(x)) / 2, -y, 0.6, abs(x) - inner, 0.7, 0.3, TIN, "lead", "Metal"))
        out.append(box(x, -y, -3.0, 0.3, 0.7, 3.9, TIN, "lead", "Metal", pad=str(number), foot=(x - 0.15, -y - 0.35, x + 0.15, -y + 0.35)))
    return out


@shape("tact_smd")
def tact_smd(v):
    out = _button(v, 3.3 if v["height"] > 4 else v["height"] * 0.7)
    y = v["along"] / 2
    for number, turn, place in ((1, 180, y), (1, 0, y), (2, 180, -y), (2, 0, -y)):
        out.append(wing(number, v["span"] / 2, v["size"] / 2, turn, place, v["lead"], 0.25, v["foot"], 0.6))
    return out


@shape("slide_switch")
def slide_switch(v):
    long, wide, high = v["length"], v["width"], v["height"]
    out = [box(0, 0, 0.6, long, wide, high - 0.6, TIN, "body", "Metal"), box(0, 0, 0, long * 0.96, wide * 0.94, 0.6, BLACK, "base")]
    out += [box(0, 0, high, 4.0, 1.7, 0.02, "#151515", "slot"), box(-1.0, 0, high, 1.6, 1.5, v["knob"], BLACK, "knob")]
    for number, x in p.line_places(3, v["pitch"]):
        out.append(post(number, x, 0, -3.0, 0.3, 0.6, 0.3))
    if v["legs"]:
        for side in (-1, 1):
            x = side * v["legs"] / 2
            out.append(box(x, 0, -2.5, 0.4, 1.2, 3.5, TIN, "leg", "Metal", pad="MP", foot=(x - 0.2, -0.6, x + 0.2, 0.6)))
    return out


@shape("trimmer")
def trimmer(v):
    y = v["back"] - v["width"] / 2
    out = [box(0, y, 0.4, v["length"], v["width"], v["height"] - 0.4, "#2a5fae")]
    x = v["length"] / 2 - 1.3
    out += [rod(x, y, v["height"], 1.1, 0.7, "#c9a24a", "screw", "Metal"), box(x, y, v["height"] + 0.69, 1.9, 0.4, 0.03, "#5e4a1e", "slot", "Metal")]
    for number, px in p.line_places(3, v["pitch"]):
        out.append(wire(number, px, 0, -3.0, 0.5, 0.51))
    return out


@shape("relay_srd")
def relay_srd(v):
    right = 11.1
    out = [box(right - v["length"] / 2, 0, 0.3, v["length"], v["width"], v["height"] - 0.3, "#2b62b4", round=0.4)]
    for number, x, y, drill in p.RELAY_PLACES:
        wide = 0.5 if drill < 1.1 else 0.9
        out.append(post(number, x, -y, -3.6, 0.4, wide, 0.4))
    return out


@shape("coin_cell")
def coin_cell(v):
    radius, half = v["cell"] / 2, v["length"] / 2
    high, thick = v["height"], 0.3
    cell = 3.2 if v["cell"] >= 16 else 2.0
    pad = v["contact"] / 2 * 0.7
    out = [rod(0, 0, 0.05, radius, cell, "#c9ccd0", "cell", "Metal", pad="2", foot=(-pad, -pad, pad, pad))]
    arm = 0.6
    points = [(-half, 0), (-half + arm, 0), (-half + arm, thick), (-half + thick, thick), (-half + thick, high - thick), (half - thick, high - thick), (half - thick, thick), (half - arm, thick), (half - arm, 0), (half, 0), (half, high), (-half, high)]
    out.append(Solid("extrude", "body", TIN, "Metal", axis="y", height=v["tab"], points=points, pad="1", foot=(half - arm, -v["tab"] / 2, half, v["tab"] / 2)))
    return out


@shape("module_esp32")
def module_esp32(v):
    out = [box(0, 0, 0, 18.0, 25.5, 0.8, "#1c1f24", "body"), box(0, -2.1, 0.8, 15.8, 17.6, v["height"] - 0.8, TIN, "shield", "Metal", round=0.3)]
    # the antenna: a meander on the free end
    points = [(-8.0, 7.2), (-8.0, 11.9), (-5.4, 11.9), (-5.4, 8.4), (-3.4, 8.4), (-3.4, 11.9), (-1.0, 11.9), (-1.0, 8.4), (1.0, 8.4), (1.0, 11.9), (3.4, 11.9), (3.4, 8.4), (5.4, 8.4), (5.4, 11.9), (7.8, 11.9)]
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        out.append(box((x1 + x2) / 2, (y1 + y2) / 2, 0.79, abs(x2 - x1) + 0.5, abs(y2 - y1) + 0.5, 0.03, COPPER, "antenna", "Metal"))
    for number, x, y, turned in p.esp32_places():
        w, d = (0.8, 0.9) if turned else (0.9, 0.8)
        px = x if turned else math.copysign(9.0 - w / 2 + 0.01, x)
        py = -12.75 + d / 2 - 0.01 if turned else -y
        out.append(box(px, py, -0.0, w, d, 0.82, GOLD, "terminal", "Metal", pad=str(number), foot=(px - w / 2, py - d / 2, px + w / 2, py + d / 2)))
    out.append(box(-1.5, -2.46, 0, 3.6, 3.6, 0.02, GOLD, "thermal", "Metal", pad="39", foot=(-3.3, -4.26, 0.3, -0.66)))
    return out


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
    from .draft import in_pad, pad_place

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
                place = pad_place(pad)
                (x, y), w, h = in_pad(place, x, -y), place[2], place[3]
                if pad.drill:
                    w, h = pad.drill / 2e6, (pad.drill_height or pad.drill) / 2e6
                    a, b = max(0.0, abs(x) - max(0.0, w - h)), max(0.0, abs(y) - max(0.0, h - w))
                    inside &= math.hypot(a, b) <= min(w, h) + 1e-6
                else:
                    inside &= abs(x) <= w + 1e-6 and abs(y) <= h + 1e-6
            good |= inside
        if not good:
            wrong.append(tr("{footprint}: the lead of pin {pad} is not on its pad", footprint=footprint.name, pad=one.pad))
    wrong += [tr("{footprint}: pad {number} has no lead", footprint=footprint.name, number=number) for number in pads if number and number not in seen]
    return wrong
