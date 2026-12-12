# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's drawn controllers, the pure part (vr_controller.py draws them with Coin).

Luca (2026-12-12): "they aren't Quest controllers at all ... not the shitty stick in a ring" and
"it needs to be a good quality model, but also not so geometrically complex that it burns a hole
into my cpu". The model is our own Quest 3 "Touch Plus" look-alike, made as real CAD in FreeCAD by
tools/fission180/make_vr_controller.py and shipped as data: vr_assets/controller_left.json and
controller_right.json. Each holds the parts in the OpenXR grip space of its hand (metres; +X
right, +Y back, -Z up the handle): the body, the trigger, the grip button, the thumbstick, the
two face buttons (X / Y on the left, A / B on the right), the small button (≡ menu on the left,
the system button on the right) and the thumb rest, with how each one moves.

Here: reading that data (load), and what each part does this frame for a hand (vr_input.Hand):
- the trigger turns about its pivot with hand.trigger (0..1), the grip button slides in with
  hand.squeeze, the stick tilts with hand.stick and goes in when clicked, the buttons go in while
  down (motion);
- a pressed control lights up in the look's accent colour, a touched one (capacitive touch:
  hand.touched(name)) glows softly; the trigger and the grip light up as far as they are pulled
  (glow, colours).

No Qt, no FreeCAD, no Coin: unit tested in Fission180Tests/unit/test_vr_controller.py.
"""

import base64
import json
import math
import os
import sys
import zlib
from array import array

from . import vr_math as m

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vr_assets")
SIDES = ("left", "right")
FORMAT = 1
BUDGET = 12000  # triangles per controller (Luca: "not so geometrically complex ...")
PART_NAMES = {
    "left": ("body", "trigger", "grip", "stick", "primary", "secondary", "menu", "thumbrest"),
    "right": ("body", "trigger", "grip", "stick", "primary", "secondary", "system", "thumbrest"),
}
TOUCH_NAMES = ("trigger", "stick", "primary", "secondary", "thumbrest")

# glow levels
NONE, TOUCHED, PRESSED = 0.0, 0.4, 1.0
ANALOGUE_START = 0.03  # the trigger / grip lights up from here on (as far as it is pulled)

_CACHE = {}


def asset_path(side):
    return os.path.join(ASSETS, "controller_%s.json" % side)


def _unpack(text, code):
    values = array(code)
    values.frombytes(zlib.decompress(base64.b64decode(text)))
    if sys.byteorder != "little":
        values.byteswap()
    return values


def _triples(values, scale=1.0):
    it = iter(values)
    if scale == 1.0:
        return list(zip(it, it, it))
    return [(x * scale, y * scale, z * scale) for x, y, z in zip(it, it, it)]


def _unit(v):
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / n, v[1] / n, v[2] / n) if n > 1e-9 else (0.0, 0.0, 1.0)


class Part:
    """One part of a controller: vertices (x, y, z) in metres, normals (unit, one per vertex),
    triangles (a flat list, three vertex numbers each, counter-clockwise from outside), and how
    it moves: motion "fixed", "turn" (pivot, axis, angle: radians at a full pull), "slide"
    (direction, travel: metres) or "tilt" (pivot, x, y, z: the stick's own axes, angle: the most
    it tilts, travel: how far a click pushes it in). input / touch: the vr_input names that move
    it and that it reports touched (None for none). label: "A", "B", "X", "Y" or None."""

    def __init__(self, record):
        self.name = record["name"]
        self.motion = record.get("motion", "fixed")
        self.input = record.get("input")
        self.touch = record.get("touch")
        self.label = record.get("label")
        self.vertices = _triples(_unpack(record["vertices"], "f"))
        self.normals = [_unit(n) for n in _triples(_unpack(record["normals"], "h"))]
        self.triangles = list(_unpack(record["triangles"], "I" if record.get("index_type") == "uint32" else "H"))
        self.pivot = tuple(record.get("pivot") or (0.0, 0.0, 0.0))
        self.axis = _unit(record.get("axis") or (1.0, 0.0, 0.0))
        self.angle = float(record.get("angle") or 0.0)
        self.direction = _unit(record.get("direction") or (0.0, 0.0, 1.0))
        self.travel = float(record.get("travel") or 0.0)
        self.x = _unit(record.get("x") or (1.0, 0.0, 0.0))
        self.y = _unit(record.get("y") or (0.0, 1.0, 0.0))
        self.z = _unit(record.get("z") or (0.0, 0.0, 1.0))
        self.top = tuple(record["top"]) if record.get("top") else None
        self.up = _unit(record.get("up") or (0.0, 0.0, -1.0))

    @property
    def triangle_count(self):
        return len(self.triangles) // 3

    def coord_index(self):
        """Coin's coordIndex: each triangle's three vertex numbers and -1."""
        out = []
        t = self.triangles
        for i in range(0, len(t) - 2, 3):
            out.extend((t[i], t[i + 1], t[i + 2], -1))
        return out


class Model:
    """A whole controller: side ("left" / "right"), parts (in drawing order), lines (accent
    lines: name -> list of polylines, each a list of (x, y, z))."""

    def __init__(self, data):
        self.side = data.get("side")
        self.parts = [Part(record) for record in data.get("parts") or []]
        self.lines = {}
        for line in data.get("lines") or []:
            self.lines[line["name"]] = [_triples(_unpack(p, "f")) for p in line.get("polylines") or []]

    def part(self, name):
        for part in self.parts:
            if part.name == name:
                return part
        return None

    @property
    def triangle_count(self):
        return sum(part.triangle_count for part in self.parts)


def load(side, path=None):
    """The Model of one controller ("left" or "right"), read once (raises when the data is
    missing or broken: the caller falls back to no drawn controller)."""
    if side not in SIDES:
        raise ValueError("no such controller: %r" % (side,))
    key = path or side
    if key not in _CACHE:
        with open(path or asset_path(side), "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if data.get("format") != FORMAT:
            raise ValueError("controller data format %r, expected %r" % (data.get("format"), FORMAT))
        _CACHE[key] = Model(data)
    return _CACHE[key]


# -- this frame --------------------------------------------------------------------------------
class State:
    """What the drawn controller shows: trigger and squeeze 0..1, stick (x, y), and the names
    that are down and touched."""

    def __init__(self, trigger=0.0, squeeze=0.0, stick=(0.0, 0.0), down=(), touched=()):
        self.trigger = _clamp01(trigger)
        self.squeeze = _clamp01(squeeze)
        sx, sy = stick
        self.stick = (_clamp(sx, -1.0, 1.0), _clamp(sy, -1.0, 1.0))
        self.down = frozenset(down)
        self.touched = frozenset(touched)

    def key(self):
        """Something equal for two equal states (nothing to redraw when it did not change)."""
        return (round(self.trigger, 3), round(self.squeeze, 3), round(self.stick[0], 3), round(self.stick[1], 3),
                self.down, self.touched)


def _clamp(x, lo, hi):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(x):
        return 0.0
    return min(max(x, lo), hi)


def _clamp01(x):
    return _clamp(x, 0.0, 1.0)


def state_of(hand):
    """The State of a vr_input.Hand (a hand without touch reports nothing touched)."""
    if hand is None:
        return State()
    down = [name for name in ("trigger", "squeeze", "primary", "secondary", "menu", "stick") if hand.down(name)]
    touched = []
    touch = getattr(hand, "touched", None)
    if touch is not None:
        for name in TOUCH_NAMES:
            try:
                if touch(name):
                    touched.append(name)
            except Exception:
                pass
    return State(hand.trigger, hand.squeeze, hand.stick, down, touched)


IDENTITY = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0))


def motion(part, state):
    """Where the part is this frame: (translation, rotation (x, y, z, w), centre of the
    rotation), as Coin's SoTransform takes them."""
    if part.motion == "turn":
        value = state.trigger if part.input == "trigger" else 0.0
        return (0.0, 0.0, 0.0), m.axis_angle(part.axis, part.angle * value), part.pivot
    if part.motion == "slide":
        if part.input == "squeeze":
            amount = state.squeeze
        elif part.input is not None and part.input in state.down:
            amount = 1.0
        else:
            amount = 0.0
        return m.mul(part.direction, part.travel * amount), (0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0)
    if part.motion == "tilt":
        sx, sy = state.stick
        size = math.hypot(sx, sy)
        rotation = (0.0, 0.0, 0.0, 1.0)
        if size > 1e-4:
            towards = m.add(m.mul(part.x, sx / size), m.mul(part.y, sy / size))
            axis = m.cross(part.z, towards)
            rotation = m.axis_angle(axis, part.angle * min(size, 1.0))
        pushed = part.travel if "stick" in state.down else 0.0
        # (pushed in along the stick's own axis, tilted with it)
        shift = m.mul(m.qrot(rotation, part.z), -pushed)
        return shift, rotation, part.pivot
    return IDENTITY


def glow(part, state):
    """How much the part lights up: NONE, TOUCHED (a soft glow) or PRESSED (the accent colour);
    the trigger and the grip in between, as far as they are pulled."""
    name = part.input
    if part.motion == "turn" and name == "trigger" or name == "squeeze":
        value = state.trigger if name == "trigger" else state.squeeze
        level = NONE
        if part.touch is not None and part.touch in state.touched:
            level = TOUCHED
        if value > ANALOGUE_START:
            level = max(level, TOUCHED + (PRESSED - TOUCHED) * value)
        if name in state.down:
            level = PRESSED
        return level
    if name is not None and name in state.down:
        return PRESSED
    if part.touch is not None and part.touch in state.touched:
        return TOUCHED
    return NONE


# -- colours -----------------------------------------------------------------------------------
def _mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _rgb(value):
    value = (value or "").strip()
    if len(value) == 7 and value.startswith("#"):
        try:
            return tuple(int(value[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
        except ValueError:
            pass
    return (0.25, 0.66, 0.96)


# What is kept clear of a green-screen key colour (vr_look.away_from_key).
_KEYED = ("body", "button", "rest", "accent", "line")


def colours(look_name, roles, key=None):
    """The controller's colours (0..1) in a look: body, button (the face buttons, the stick's
    cap, the trigger, the grip: a little lighter), rest (the thumb rest), accent (what a pressed
    control lights up in), line (the accent lines), lines_on (drawn at all: Neon Lights' neon
    edges) and letters (the face buttons' letters, "#rrggbb"). Like the real one: dark plastic in
    Dark and Light; Neon Lights: darker still, with neon edges. roles: vr_look.roles(...).
    key: the green-screen colour in use ((r, g, b) 0..255) or None; every colour is kept clear
    of it, as all of VR's own colours are (a black key would otherwise make the dark plastic
    see-through)."""
    palette = _plain_colours(look_name, roles)
    palette["letters"] = _plain_letters(palette)
    if key is None:
        return palette
    from . import vr_look

    for name in _KEYED:
        palette[name] = _rgb(vr_look.away_from_key(_hex(palette[name]), key))
    palette["letters"] = vr_look.away_from_key(palette["letters"], key)
    return palette


def _plain_colours(look_name, roles):
    roles = roles or {}
    accent = _rgb(roles.get("accent", "#3fa9f5"))
    if look_name == "neon":
        edge = _rgb(roles.get("controller") or roles.get("accent", "#3fa9f5"))
        return {
            "body": (0.075, 0.075, 0.095),
            "button": (0.12, 0.12, 0.15),
            "rest": (0.10, 0.10, 0.13),
            "accent": accent,
            "line": edge,
            "lines_on": True,
            "specular": (0.35, 0.35, 0.42),
        }
    body = (0.135, 0.14, 0.15) if look_name != "light" else (0.17, 0.175, 0.185)
    return {
        "body": body,
        "button": _mix(body, (1.0, 1.0, 1.0), 0.09),
        "rest": _mix(body, (1.0, 1.0, 1.0), 0.05),
        "accent": accent,
        "line": _mix(body, (1.0, 1.0, 1.0), 0.16),
        "lines_on": False,
        "specular": (0.32, 0.32, 0.34),
    }


def part_colour(part, palette):
    """The resting colour of a part."""
    if part.name == "body":
        return palette["body"]
    if part.name == "thumbrest":
        return palette["rest"]
    return palette["button"]


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(min(max(c, 0.0), 1.0) * 255)) for c in rgb)


def letter_colour(palette):
    """The letters on the face buttons: light grey, neon in Neon Lights ("#rrggbb"), kept clear
    of the key colour (colours())."""
    return palette.get("letters") or _plain_letters(palette)


def _plain_letters(palette):
    if palette.get("lines_on") and palette.get("line") and palette.get("body", (0, 0, 0))[0] < 0.1:
        return _hex(palette["line"])
    return "#b4bac2"


def face_turn(part):
    """The turn of a button's letter: facing out of the button (-direction), upright along
    part.up (the face's forward direction)."""
    z = m.mul(part.direction, -1.0)
    y = m.normalized(m.sub(part.up, m.mul(z, m.dot(part.up, z))))
    x = m.cross(y, z)
    return m.from_axes(x, y, z)


def lit(base, accent, level):
    """(diffuse, emissive) of a part that lights up `level` (NONE .. PRESSED): it glows in the
    accent colour (kept its own hue: nothing is added past full brightness)."""
    if level <= 0.0:
        return base, (0.0, 0.0, 0.0)
    level = min(level, 1.0)
    # fully lit: 40 % of the accent from the light, 60 % glowing; the two add up to the accent
    diffuse = _mix(base, tuple(c * 0.4 for c in accent), level)
    emissive = tuple(c * 0.6 * level for c in accent)
    return diffuse, emissive
