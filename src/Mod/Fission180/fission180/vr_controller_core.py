# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's drawn controllers, the pure part (vr_controller.py draws them with Coin).

Luca (2026-12-12): "The whole point of having a Quest 3 style controller is that you are able to
look at it and know where the buttons are" and "if you can just use a pre-existing model, that
would be great. Something low poly count is fine." The model is the Meta Quest Touch Plus
controller from the WebXR Input Profiles project (MIT: vr_assets/controller-model-LICENSE.md;
tools/fission180/vr_controller_model/SOURCE.md), 4,470 triangles a controller, turned into
vr_assets/controller_left.json / controller_right.json and their textures controller_left.png /
controller_right.png by tools/fission180/import_vr_controller.py (the Meta logo on the right
one's system button replaced by the Fission 180 logo). Each holds the parts in the OpenXR grip
space of its hand (metres; +X right, +Y back, -Z up the handle): the body, the trigger, the grip
button, the thumbstick, the two face buttons (X / Y on the left, A / B on the right) and the
menu button (left only), each with its texture coordinates, its tone (the texture's
light plastic, dark face, or both) and how it moves (read from the model's own animation).

Here: reading that data (load), what each part does this frame for a hand (vr_input.Hand), and
the colours of each look:
- the trigger and the grip button turn about their pivots with hand.trigger / hand.squeeze
  (0..1), the stick tilts with hand.stick and goes in when clicked, the buttons go in while down
  (motion);
- a pressed control lights up in the look's accent colour, a touched one (capacitive touch:
  hand.touched(name)) glows softly; the trigger and the grip light up as far as they are pulled
  (glow, colours);
- the texture is recoloured for the look (texture_table): Light shows the real white Quest 3,
  Dark dark plastic, Neon Lights near-black with neon edges and letters; every colour kept clear
  of the green-screen key colour.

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
FORMAT = 2
BUDGET = 5000  # triangles per controller (Luca: "Something low poly count is fine"; the model: 4,470)
PART_NAMES = {
    "left": ("body", "trigger", "grip", "stick", "primary", "secondary", "menu"),
    "right": ("body", "trigger", "grip", "stick", "primary", "secondary"),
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
    uvs (u, v: the texture's, v down from its top as in glTF), triangles (a flat list, three
    vertex numbers each, counter-clockwise from outside), tone ("light", "dark" or "two": the
    body), and how it moves: motion "fixed", "turn" (pivot, axis, angle: radians at a full pull
    of its input, the trigger or the grip), "slide" (direction, travel: metres) or "tilt" (pivot,
    x, y, z: the stick's own axes, angle: the most it tilts, travel: how far a click pushes it
    in). input / touch: the vr_input names that move it and that it reports touched (None for
    none). label: "A", "B", "X", "Y" or None (printed on the texture)."""

    def __init__(self, record):
        self.name = record["name"]
        self.motion = record.get("motion", "fixed")
        self.input = record.get("input")
        self.touch = record.get("touch")
        self.label = record.get("label")
        self.vertices = _triples(_unpack(record["vertices"], "f"))
        self.normals = [_unit(n) for n in _triples(_unpack(record["normals"], "h"))]
        flat = _unpack(record["uvs"], "f") if record.get("uvs") else []
        self.uvs = list(zip(flat[0::2], flat[1::2]))
        self.tone = record.get("tone", "dark")
        self.triangles = list(_unpack(record["triangles"], "I" if record.get("index_type") == "uint32" else "H"))
        self.pivot = tuple(record.get("pivot") or (0.0, 0.0, 0.0))
        self.axis = _unit(record.get("axis") or (1.0, 0.0, 0.0))
        self.angle = float(record.get("angle") or 0.0)
        self.direction = _unit(record.get("direction") or (0.0, 0.0, 1.0))
        self.travel = float(record.get("travel") or 0.0)
        self.x = _unit(record.get("x") or (1.0, 0.0, 0.0))
        self.y = _unit(record.get("y") or (0.0, 1.0, 0.0))
        self.z = _unit(record.get("z") or (0.0, 0.0, 1.0))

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
    """A whole controller: side ("left" / "right"), parts (in drawing order), lines (Neon
    Lights' outlines: name -> list of polylines, each a list of (x, y, z)), texture_path (its
    PNG) and tones (the texture's colours: light, dark, label: (r, g, b) 0..255)."""

    def __init__(self, data, folder=ASSETS):
        self.side = data.get("side")
        self.texture_path = os.path.join(folder, data.get("texture") or "")
        self.tones = {name: tuple(int(c) for c in data.get("tones", {}).get(name, fallback))
                      for name, fallback in (("light", (226, 226, 226)), ("dark", (35, 35, 35)),
                                             ("label", (163, 170, 177)))}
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
        raise ValueError("no such controller: %r" % (side,))  # no-tr
    key = path or side
    if key not in _CACHE:
        with open(path or asset_path(side), "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if data.get("format") != FORMAT:
            raise ValueError("controller data format %r, expected %r" % (data.get("format"), FORMAT))  # no-tr
        _CACHE[key] = Model(data, os.path.dirname(os.path.abspath(path or asset_path(side))))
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
        value = state.trigger if part.input == "trigger" else state.squeeze if part.input == "squeeze" else 0.0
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
_KEYED = ("light", "dark", "label", "accent", "line")
# The texture as Meta made it (the Light look shows it so): white plastic, dark face, letters.
REAL = {"light": (226, 226, 226), "dark": (35, 35, 35), "label": (163, 170, 177)}


def colours(look_name, roles, key=None):
    """The controller's colours (0..1) in a look: light (the texture's white plastic: the body's
    shell, the trigger, the grip), dark (its face, the buttons, the stick), label (the printed
    letters and logo), accent (what a pressed control lights up in), line (Neon Lights'
    outlines), lines_on (drawn at all) and specular. Light: the real white Quest 3; Dark: dark
    plastic; Neon Lights: near-black with neon outlines and letters. roles: vr_look.roles(...).
    key: the green-screen colour in use ((r, g, b) 0..255) or None; every colour is kept clear of
    it, as all of VR's own colours are (a black key would otherwise make the dark face
    see-through, a white one the Light look's plastic)."""
    palette = _plain_colours(look_name, roles)
    if key is None:
        return palette
    from . import vr_look

    for name in _KEYED:
        palette[name] = _rgb(vr_look.away_from_key(hex_colour(palette[name]), key))
    return palette


def _plain_colours(look_name, roles):
    roles = roles or {}
    accent = _rgb(roles.get("accent", "#3fa9f5"))
    if look_name == "neon":
        edge = _rgb(roles.get("controller") or roles.get("accent", "#3fa9f5"))
        return {"light": (0.075, 0.075, 0.095), "dark": (0.11, 0.11, 0.14), "label": edge, "accent": accent,
                "line": edge, "lines_on": True, "specular": (0.35, 0.35, 0.42)}
    if look_name == "light":
        light, dark, label = (tuple(c / 255.0 for c in REAL[n]) for n in ("light", "dark", "label"))
        return {"light": light, "dark": dark, "label": label, "accent": accent, "line": dark,
                "lines_on": False, "specular": (0.30, 0.30, 0.32)}
    return {"light": (0.17, 0.175, 0.185), "dark": (0.085, 0.087, 0.095), "label": (0.706, 0.729, 0.761),
            "accent": accent, "line": (0.30, 0.31, 0.33), "lines_on": False, "specular": (0.32, 0.32, 0.34)}


def part_colour(part, palette):
    """The resting colour of a part: its tone's (the body: the light plastic's)."""
    return palette["dark"] if part.tone == "dark" else palette["light"]


def hex_colour(rgb):
    """"#rrggbb" of a colour (0..1)."""
    return "#%02x%02x%02x" % tuple(int(round(min(max(c, 0.0), 1.0) * 255)) for c in rgb)


def texture_table(table, tones, palette):
    """The texture's colour table [(r, g, b) 0..255] recoloured for a look: its light plastic,
    dark face and printed letters (tones: (r, g, b) 0..255 each, as the model has them) become
    palette's light, dark and label; the smooth edges between them in between."""
    light = tuple(float(c) for c in tones["light"])
    dark = tuple(float(c) for c in tones["dark"])
    label = tuple(float(c) for c in tones["label"])
    to_light = tuple(c * 255.0 for c in palette["light"])
    to_dark = tuple(c * 255.0 for c in palette["dark"])
    to_label = tuple(c * 255.0 for c in palette["label"])
    towards_label = tuple(b - a for a, b in zip(dark, label))
    label_size = sum(c * c for c in towards_label)
    span = sum(light) / 3.0 - sum(dark) / 3.0
    out = []
    for entry in table:
        c = tuple(float(v) for v in entry[:3])
        if max(c) - min(c) > 3.0 and label_size > 0.0:  # (the letters' blue-grey, and their edges)
            t = sum((a - b) * d for a, b, d in zip(c, dark, towards_label)) / label_size
            ends = (to_dark, to_label)
        else:
            t = (sum(c) / 3.0 - sum(dark) / 3.0) / span if span else 0.0
            ends = (to_dark, to_light)
        t = min(max(t, 0.0), 1.0)
        out.append(tuple(int(round(a + (b - a) * t)) for a, b in zip(*ends)))
    return out


def printed(part):
    """True when the part has a print on its texture: a letter (A, B, X, Y) or the left menu
    button's lines. Lit, it keeps the print readable (lit_palette)."""
    return bool(part.label) or part.name == "menu"


def _luminance(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


INK_DARK = (0.04, 0.04, 0.05)
INK_LIGHT = (0.96, 0.96, 0.97)


def lit_palette(palette, level, key=None):
    """The texture's colours for a printed button lit `level` (TOUCHED: a soft glow, PRESSED: the
    accent colour): its face glows towards the accent colour, its print turns black or white,
    whichever stands out more against it (Luca, 2026-12-14: lit buttons were "opaque ... very
    hard to see what buttons it is": the glow had covered the letters). key: the green-screen
    colour in use ((r, g, b) 0..255) or None; the glow and the print are kept clear of it."""
    level = min(max(float(level), 0.0), 1.0)
    face = _mix(palette["dark"], palette["accent"], level)
    ink = INK_DARK if _luminance(face) > 0.4 else INK_LIGHT
    out = dict(palette)
    out["dark"], out["label"] = face, ink
    if key is not None:
        from . import vr_look

        for name in ("dark", "label"):
            out[name] = _rgb(vr_look.away_from_key(hex_colour(out[name]), key))
    return out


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
