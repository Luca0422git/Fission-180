# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's own settings, the pure part (vr_settings.py keeps them in FreeCAD's parameters).

- The green-screen colour and keying (Luca, 2026-12-12, after his first modelling test: black
  keyed out made every black thing in Fission's tools see-through, so "a color selection wheel or
  sliders to select the different amounts of red, green, and blue. That's technically how virtual
  desktop does it. So if we're able to match the values, then we would have a perfect green
  screen"): any (r, g, b) 0..255. Keying on: the void (where there is no design, no panel) shows
  that colour for Virtual Desktop to key out. Keying off (the default): a plain dark void, no
  colour meant to be keyed out. BACKGROUNDS are presets of the colour (the five of round 1).
- Before round 2 the setting VRBackground held a preset's name; migrate() says what it becomes.
- The skybox: something to look at in the void (off / gradient / vaporwave / matrix / geometric
  city); hidden whenever keying is on.
- The smoothing of the controllers' poses: off / normal / strong.
- The resolution scale: how many of the pixels the headset asks for VR draws (0.5 to 1.0;
  less is smoother on a slow graphics card, more is sharper).

No Qt, no FreeCAD: unit tested in Fission180Tests/unit/test_vr_settings_core.py.
"""

import math

# Presets of the green-screen colour: (key, label people see, colour 0..255), in menu order
BACKGROUNDS = (
    ("black", "Black", (0, 0, 0)),
    ("green", "Green", (0, 255, 0)),
    ("blue", "Blue", (0, 0, 255)),
    ("magenta", "Magenta", (255, 0, 255)),
    ("white", "White", (255, 255, 255)),
)
_BY_KEY = {key: colour for key, _label, colour in BACKGROUNDS}

DEFAULT_KEY_RGB = (0, 255, 0)  # the green-screen colour offered first
DEFAULT_KEYING = False
# Keying off: a plain dark void. Not black: black is what Virtual Desktop keys out unless told
# otherwise, and nothing in it is meant to be keyed out.
VOID_RGB = (10, 12, 16)

# (key, label people see), in menu order
SKYBOXES = (
    ("off", "Off"),
    ("gradient", "Gradient"),
    ("vaporwave", "Vaporwave"),
    ("matrix", "Matrix"),
    ("city", "Geometric city"),
)
DEFAULT_SKYBOX = "off"
SMOOTHING_LEVELS = (
    ("off", "Off"),
    ("normal", "Normal"),
    ("strong", "Strong"),
)
DEFAULT_SMOOTHING = "normal"

DEFAULT_RESOLUTION_SCALE = 1.0
RESOLUTION_LIMITS = (0.5, 1.0)


def _key(value):
    try:
        return str(value or "").strip().lower()
    except Exception:
        return ""


def rgb(key):
    """A preset's colour, 0..255 (black for an unknown key)."""
    return _BY_KEY.get(_key(key), (0, 0, 0))


def preset_of(colour):
    """The preset key of a colour (r, g, b) 0..255, or None when it is none of them."""
    try:
        colour = tuple(int(c) for c in colour)
    except Exception:
        return None
    for key, _label, known in BACKGROUNDS:
        if colour == known:
            return key
    return None


def rgb01(colour):
    """(r, g, b) 0..255 as 0..1 (what OpenGL takes)."""
    return tuple(c / 255.0 for c in colour)


def parse_rgb_text(text):
    """(r, g, b) from "r,g,b" (each a whole number 0..255), else None."""
    try:
        parts = [p.strip() for p in str(text).split(",")]
        if len(parts) != 3:
            return None
        values = tuple(int(p) for p in parts)
    except Exception:
        return None
    if any(v < 0 or v > 255 for v in values):
        return None
    return values


def rgb_text(colour):
    """How a colour is kept in FreeCAD's parameters: "r,g,b"."""
    return ",".join(str(int(c)) for c in colour)


def clean_rgb(value, fallback=DEFAULT_KEY_RGB):
    """(r, g, b), whole numbers 0..255, from what someone gave: three numbers 0..255 (clamped,
    rounded), a preset's key ("green"), "#rrggbb" or "r,g,b". Three floats that are all 0..1 are
    read as 0..1 (the ≡ menu before round 2 gave those). Anything else: fallback."""
    if isinstance(value, str):
        text = value.strip().lower()
        if text in _BY_KEY:
            return _BY_KEY[text]
        if text.startswith("#") and len(text) == 7:
            try:
                return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))
            except ValueError:
                return tuple(fallback)
        parsed = parse_rgb_text(text)
        return parsed if parsed is not None else tuple(fallback)
    try:
        items = tuple(value)
        numbers = [float(v) for v in items]
    except Exception:
        return tuple(fallback)
    if len(numbers) != 3 or any(math.isnan(n) or math.isinf(n) for n in numbers):
        return tuple(fallback)
    if all(isinstance(v, float) for v in items) and all(n <= 1.0 for n in numbers):
        numbers = [n * 255.0 for n in numbers]
    return tuple(int(min(max(math.floor(n + 0.5), 0), 255)) for n in numbers)


def void(keying, key_rgb, blend):
    """What the void shows: ((r, g, b) 0..255, alpha). Keying on: the green-screen colour;
    off: the plain dark void. Alpha 0 (see-through) only for a black key on a runtime that
    blends with the real room ("alpha" blend); opaque runtimes such as Virtual Desktop ignore
    it."""
    if not keying:
        return VOID_RGB, 1.0
    colour = clean_rgb(key_rgb)
    return colour, (0.0 if colour == (0, 0, 0) and blend == "alpha" else 1.0)


def migrate(old):
    """What the old setting VRBackground (a preset's name, before round 2) becomes: (colour,
    keying), or None when there is nothing to migrate. VR stored "black" at every start, so
    black was never really chosen: keying off. Another preset was chosen: its colour, keying on."""
    key = _key(old)
    if key == "black":
        return DEFAULT_KEY_RGB, False
    if key in _BY_KEY:
        return _BY_KEY[key], True
    return None


def clean_skybox(value):
    key = _key(value)
    return key if key in dict(SKYBOXES) else DEFAULT_SKYBOX


def skybox_shown(skybox, keying):
    """The skybox drawn now, or None: none while a green-screen colour is keyed out (it would
    hide the real room)."""
    key = clean_skybox(skybox)
    if keying or key == "off":
        return None
    return key


def clean_smoothing(value):
    key = _key(value)
    return key if key in dict(SMOOTHING_LEVELS) else DEFAULT_SMOOTHING


def clean_scale(value):
    """The resolution scale kept between 0.5 and 1.0; nothing or junk: 1.0."""
    try:
        scale = float(value)
    except (TypeError, ValueError):
        return DEFAULT_RESOLUTION_SCALE
    if math.isnan(scale) or math.isinf(scale):
        return DEFAULT_RESOLUTION_SCALE
    low, high = RESOLUTION_LIMITS
    return min(max(scale, low), high)


# -- the drawn controllers' size ------------------------------------------------------------------
# Luca (2026-12-13): "they're just a tad bit small". Measured on his picture (the real controllers
# behind the drawn ones in passthrough): about 15 %. The model is the real controller's size; the
# reason is where Virtual Desktop's runtime reports the grip (its offset was calibrated on the older
# Touch controllers: VirtualDesktop-OpenXR action.cpp), so the drawn one sits a little further off
# and looks smaller. Scaled about the grip, the drawn one covers the real one again.
CONTROLLER_SIZES = ((1.0, "100 %"), (1.05, "105 %"), (1.1, "110 %"), (1.15, "115 %"), (1.2, "120 %"),
                    (1.25, "125 %"), (1.3, "130 %"))
DEFAULT_CONTROLLER_SIZE = 1.15


def clean_controller_size(value):
    """One of CONTROLLER_SIZES (the nearest; past the ends: the end); nothing or junk: the default."""
    try:
        size = float(value)
    except (TypeError, ValueError):
        return DEFAULT_CONTROLLER_SIZE
    if math.isnan(size) or math.isinf(size):
        return DEFAULT_CONTROLLER_SIZE
    return min((abs(choice - size), choice) for choice, _label in CONTROLLER_SIZES)[1]
