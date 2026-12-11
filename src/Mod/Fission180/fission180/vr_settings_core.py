# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's own settings, the pure part (vr_settings.py keeps them in FreeCAD's parameters).

- The void colour: what VR shows where there is no design, no floor grid, no panel. Black by
  default. Luca (2026-12-11, R1): Virtual Desktop can key out a colour (its "green screen"), so
  he can choose the one it removes: black, green, blue, magenta or white.
- The resolution scale: how many of the pixels the headset asks for VR draws (0.5 to 1.0;
  less is smoother on a slow graphics card, more is sharper).

No Qt, no FreeCAD: unit tested in Fission180Tests/unit/test_vr_settings_core.py.
"""

import math

# (key, label people see, colour 0..255), in the order a menu lists them
BACKGROUNDS = (
    ("black", "Black", (0, 0, 0)),
    ("green", "Green", (0, 255, 0)),
    ("blue", "Blue", (0, 0, 255)),
    ("magenta", "Magenta", (255, 0, 255)),
    ("white", "White", (255, 255, 255)),
)
DEFAULT_BACKGROUND = "black"
_BY_KEY = {key: colour for key, _label, colour in BACKGROUNDS}

DEFAULT_RESOLUTION_SCALE = 1.0
RESOLUTION_LIMITS = (0.5, 1.0)


def clean_background(value):
    """A known colour's key; anything else (nothing, a typo, an old value) is black."""
    try:
        key = str(value or "").strip().lower()
    except Exception:
        key = ""
    return key if key in _BY_KEY else DEFAULT_BACKGROUND


def rgb(key):
    """The colour of a key, 0..255 (black for an unknown key)."""
    return _BY_KEY[clean_background(key)]


def rgb01(key):
    """The colour of a key, 0..1 (what OpenGL takes)."""
    return tuple(c / 255.0 for c in rgb(key))


def _clamp01(x):
    x = float(x)
    if math.isnan(x):
        return 0.0
    return min(max(x, 0.0), 1.0)


def colour_of(value):
    """(key or None, (r, g, b) 0..1) for what someone asked for: a key ("green"), a web colour
    (# and six hex digits), or numbers (0..1, or 0..255 when one of them is over 1). A colour
    that is one of the five gets its key (so it is remembered by name); another colour is used
    as it is, with key None."""
    if value is None:
        return DEFAULT_BACKGROUND, rgb01(DEFAULT_BACKGROUND)
    if isinstance(value, str):
        text = value.strip().lower()
        if text.startswith("#") and len(text) == 7:
            try:
                value = tuple(int(text[i : i + 2], 16) for i in (1, 3, 5))
            except ValueError:
                return DEFAULT_BACKGROUND, rgb01(DEFAULT_BACKGROUND)
        else:
            key = clean_background(text)
            return key, rgb01(key)
    try:
        numbers = [float(v) for v in tuple(value)[:3]]
    except Exception:
        return DEFAULT_BACKGROUND, rgb01(DEFAULT_BACKGROUND)
    if len(numbers) != 3:
        return DEFAULT_BACKGROUND, rgb01(DEFAULT_BACKGROUND)
    if any(n > 1.0 for n in numbers):
        numbers = [n / 255.0 for n in numbers]
    colour = tuple(_clamp01(n) for n in numbers)
    for key, _label, known in BACKGROUNDS:
        if all(abs(c - k / 255.0) < 1e-6 for c, k in zip(colour, known)):
            return key, colour
    return None, colour


def alpha(key, blend):
    """The void's alpha: 0 (see-through) only for black on a runtime that blends with the real
    room ("alpha" blend); everywhere else the colour itself (1). Opaque runtimes such as Virtual
    Desktop ignore it."""
    return 0.0 if key == "black" and blend == "alpha" else 1.0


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
