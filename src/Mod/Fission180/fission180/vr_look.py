# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's own colours, in the look Fission uses: Dark, Light or Neon Lights.

Luca (2026-12-11): "we have three themes. Light, Dark, and Neon Lights. The vr port need to
support all 3". The windows VR shows as they are (the browser, the timeline, dialogs) follow
the look by themselves; this is for what VR paints itself: the number pad, notes, the message line
and the selection box (vr_feedback), the scale
label, the laser, the floor grid, the drawn controllers; the Y palette and the ≡ menu paint with
the look's palette itself (theme.palette()'s names, kept clear of the key by palette_for_key).
The void (the background) is not part of the look: it is VR's own setting, so it can match
Virtual Desktop's green screen.

The green screen (Luca, 2026-12-12): Virtual Desktop keys out every pixel of the colour it is
told, wherever it is. While keying is on (vr_settings.keying(); the VR app calls set_key), VR's
own colours are moved away from the key colour: away_from_key nudges a colour closer than
KEY_DISTANCE to the key straight away from it (or lighter, or darker) until it is clearly
different. key_conflicts(key) lists the colours of the look in use near a key colour: the
windows VR shows as they are (the browser, dialogs) keep them, so the ≡ menu can warn.

roles(name, palette), away_from_key, roles_for_key, palette_for_key and conflicts are pure (unit
tested in Fission180Tests/unit/test_vr_look.py); current() reads the look in use (and the key);
key() changes when the look or the key does, so painted things can repaint.
"""

import math

AMBER = "#ffb000"  # not true size (Dark and Light)
# VR's message line (vr_feedback): a refusal in the sketch tool's own orange (sketch_draw.HINT_STYLE),
# a darker one where that would not read (a light backing); the selection box in the desktop box's
# colours (selection_core.WINDOW_LINE, CROSSING_LINE).
REFUSAL = "#ffb86b"
REFUSAL_DARK = "#a84c00"
BOX_WINDOW = "#4099f2"
BOX_CROSSING = "#6bcc6b"
# How far (0..255 red, green, blue: straight-line distance) VR's colours keep from the key colour
# while keying is on: clearly different, even for a chroma key with some tolerance.
KEY_DISTANCE = 100.0
# Text on a ground (role pairs): kept readable when the key moves either of them.
TEXT_ON = (("panel_text", "panel"), ("field_text", "field"), ("warn_text", "warn"), ("refusal", "panel"))

_KEY = {"rgb": None}  # the green-screen colour while keying is on (set_key), else None
_CACHE = {"key": None, "roles": None}


def _hex(value, fallback):
    value = (value or "").strip().lower()
    if len(value) == 7 and value.startswith("#"):
        try:
            int(value[1:], 16)
            return value
        except ValueError:
            pass
    return fallback


def rgb01(value):
    """"#rrggbb" as (r, g, b) from 0 to 1."""
    value = _hex(value, "#000000")
    return tuple(int(value[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def luminance(value):
    def channel(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb01(value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _on(ground, *candidates):
    """The first candidate readable on ground (contrast 4.5), else black or white."""
    for c in candidates:
        if c and contrast(c, ground) >= 4.5:
            return c
    return "#000000" if luminance(ground) > 0.4 else "#ffffff"


def roles(name, palette):
    """VR's colour roles for the look `name` ("dark", "light", "neon") and its palette
    (theme.palette()). Every value is "#rrggbb"."""
    from . import theme

    if name not in ("dark", "light", "neon"):
        name, palette = "dark", theme.DARK
    base = theme.LIGHT if name == "light" else theme.DARK
    p = dict(base)
    p.update({k: v for k, v in (palette or {}).items() if isinstance(v, str)})

    def get(key, fallback=None):
        return _hex(p.get(key), _hex(fallback, "#808080") if fallback else _hex(base.get(key), "#808080"))

    r = {
        "panel": get("chrome"),
        "text_dim": get("text_dim"),
        "accent": get("accent"),
        "key": get("button"),
        "key_other": get("header"),
        "key_op": get("active"),
        "field": get("field"),
        "hover": get("hover"),
    }
    r["panel_text"] = _on(r["panel"], get("text"))
    r["field_text"] = _on(r["field"], get("text"))
    r["label_backing"] = r["panel"]
    if name == "neon":
        primary = get("primary", get("accent"))
        r["warn"] = get("secondary", AMBER)
        r["laser"] = primary
        r["grid"] = primary
        r["controller"] = primary
    else:
        r["warn"] = AMBER
        r["laser"] = r["accent"]
        r["grid"] = r["accent"]
        r["controller"] = get("button") if name == "light" else get("text_dim")
    r["warn_text"] = _on(r["warn"], "#1e1e1e", get("background", "#000000"))
    r["refusal"] = _on(r["label_backing"], REFUSAL, REFUSAL_DARK)
    r["box_window"] = BOX_WINDOW
    r["box_crossing"] = BOX_CROSSING
    return r


# -- the green screen's colour ----------------------------------------------------------------------
def _rgb255(value):
    """(r, g, b) 0..255 of "#rrggbb" or of three numbers 0..255."""
    if isinstance(value, str):
        return tuple(int(round(c * 255.0)) for c in rgb01(value))
    return tuple(int(round(float(c))) for c in tuple(value)[:3])


def _hex255(colour):
    return "#%02x%02x%02x" % tuple(int(min(max(c, 0), 255)) for c in colour)


def distance(a, b):
    """How different two colours are ("#rrggbb" or (r, g, b) 0..255): the straight-line
    distance between them in red, green and blue 0..255 (0 the same, 441.7 black to white)."""
    a, b = _rgb255(a), _rgb255(b)
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


# The ways a colour can move, after straight away from the key: lighter, darker (both keep its
# hue), then along one of red, green or blue (a change of hue: only when nothing else works).
_LIGHTER_DARKER = ((1.0, 1.0, 1.0), (-1.0, -1.0, -1.0))
_CHANNELS = ((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), (0.0, 0.0, -1.0))
_HUE_COST = 1.15  # a change of hue counts as moving 15 % further


def _unit(v):
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v) if n > 1e-9 else None


def _walk(start, direction, key, far):
    """The first colour along direction (whole numbers, kept within 0..255) at least `far`
    from key, or None when that way runs out first."""
    last = None
    for t in range(1, 443):
        p = tuple(int(min(max(math.floor(s + d * t + 0.5), 0), 255)) for s, d in zip(start, direction))
        if math.sqrt(sum((x - y) ** 2 for x, y in zip(p, key))) >= far:
            return p
        if p == last and t > 1:
            stuck = all(c in (0, 255) or abs(d) < 1e-9 for c, d in zip(p, direction))
            if stuck:
                return None
        last = p
    return None


def away_from_key(colour, key, far=KEY_DISTANCE):
    """colour ("#rrggbb") kept clearly different from the key colour ((r, g, b) 0..255): a
    colour at least `far` from it is returned as it is; a nearer one is nudged the shortest way
    that gets it there: straight away from the key, lighter or darker (its hue kept), else along
    one of red, green or blue. Returns "#rrggbb"."""
    c = _rgb255(colour)
    k = _rgb255(key)
    if distance(c, k) >= far:
        return _hex255(c)
    ways = []
    away = _unit(tuple(a - b for a, b in zip(c, k)))
    if away is not None:
        ways.append((away, 1.0))
    ways += [(_unit(v), 1.0) for v in _LIGHTER_DARKER]
    ways += [(v, _HUE_COST) for v in _CHANNELS]
    best, cost = None, None
    for direction, weight in ways:
        p = _walk(c, direction, k, far)
        if p is None:
            continue
        here = distance(p, c) * weight
        if cost is None or here < cost - 1e-9:
            best, cost = p, here
    if best is None:  # (cannot happen: black or white is always far enough from any key)
        best = (255, 255, 255) if sum(k) < 383 else (0, 0, 0)
    return _hex255(best)


def roles_for_key(r, key):
    """VR's colour roles `r` (roles()) with every colour kept clear of the key colour ((r, g, b)
    0..255; None: no keying, r as it is). Text stays readable on its ground."""
    if key is None:
        return dict(r)
    out = {role: away_from_key(value, key) for role, value in r.items()}
    for text, ground in TEXT_ON:
        if text in out and ground in out and contrast(out[text], out[ground]) < 4.5:
            out[text] = away_from_key(_on(out[ground], r[text]), key)
            if contrast(out[text], out[ground]) < 4.5:  # (black or white was the key)
                for other in ("#000000", "#ffffff"):
                    moved = away_from_key(other, key)
                    if contrast(moved, out[ground]) > contrast(out[text], out[ground]):
                        out[text] = moved
    return out


# The Y palette and the ≡ menu (vr_menus) paint with the look's own palette (theme.palette()'s
# names): its text on the grounds it is written on, kept as readable when the key moves either.
PALETTE_TEXT_ON = (("text", ("chrome", "menu", "button", "header")), ("text_dim", ("chrome", "menu")))
_PALETTE_CACHE = {"in": None, "out": None}


def palette_for_key(palette, key):
    """A look's palette (theme.palette(): name -> "#rrggbb"), what the Y palette and the ≡ menu
    paint with, with every colour kept clear of the key colour ((r, g, b) 0..255), as VR's other
    own colours are (roles_for_key). When that makes the text harder to read on the grounds it is
    written on (PALETTE_TEXT_ON) than the look made it (or than contrast 4.5), the most readable
    of it, black and white (each kept clear of the key) is taken. Only the palette's "#..."
    colours are kept; key None (keying off): those exactly as they are."""
    colours = {k: v for k, v in (palette or {}).items() if isinstance(v, str) and v.startswith("#")}
    if key is None:
        return colours
    key = _rgb255(key)
    marker = (tuple(sorted(colours.items())), key)
    if _PALETTE_CACHE["in"] == marker:
        return dict(_PALETTE_CACHE["out"])
    out = {}
    for name, value in colours.items():
        clean = _hex(value, None)
        out[name] = away_from_key(clean, key) if clean else value
    for text, grounds in PALETTE_TEXT_ON:
        grounds = [g for g in grounds if g in out and _hex(colours[g], None)]
        if text not in out or not _hex(colours[text], None) or not grounds:
            continue

        def worst(colour, table):
            return min(contrast(colour, table[g]) for g in grounds)

        wanted = min(4.5, worst(colours[text], colours))
        if worst(out[text], out) >= wanted - 1e-9:
            continue
        choices = [out[text]] + [away_from_key(c, key) for c in ("#000000", "#ffffff")]
        out[text] = max(choices, key=lambda c: worst(c, out))
    _PALETTE_CACHE["in"], _PALETTE_CACHE["out"] = marker, dict(out)
    return out


def conflicts(palette, key, far=KEY_DISTANCE):
    """The colours of a look's palette (name -> "#rrggbb") nearer than `far` to the key colour
    ((r, g, b) 0..255): [(name, "#rrggbb")], the nearest first."""
    k = _rgb255(key)
    near = []
    for name, value in (palette or {}).items():
        if not isinstance(value, str):
            continue
        clean = _hex(value, None) if value else None
        if clean is None:
            continue
        d = distance(clean, k)
        if d < far:
            near.append((d, str(name), clean))
    near.sort()
    return [(name, value) for _d, name, value in near]


def set_key(rgb):
    """The green-screen colour in use ((r, g, b) 0..255) while keying is on; None: keying off.
    VR's colours (current(), colour(), safe()) stay clear of it."""
    _KEY["rgb"] = None if rgb is None else _rgb255(rgb)


def key_rgb():
    return _KEY["rgb"]


def safe(colour):
    """A colour of VR's own ("#rrggbb") kept clear of the key colour in use (as it is when
    keying is off)."""
    k = _KEY["rgb"]
    return _hex(colour, "#808080") if k is None else away_from_key(colour, k)


def key_conflicts(key):
    """The colours of the look in use (theme.palette()) near the key colour ((r, g, b) 0..255):
    [(name, "#rrggbb")], the nearest first; [] for no key. For the ≡ menu's warning: the windows
    VR shows as they are (the browser, the timeline, dialogs) use these colours, and Virtual
    Desktop would key them out too."""
    if key is None:
        return []
    try:
        from . import theme

        return conflicts(theme.palette(), key)
    except Exception:
        return []


# -- the look in use --------------------------------------------------------------------------------
def current():
    """The roles of the look in use now (Dark when the look cannot be read), kept clear of the
    key colour while keying is on."""
    k = key()
    if _CACHE["key"] == k and _CACHE["roles"] is not None:
        return dict(_CACHE["roles"])
    from . import theme

    try:
        plain = roles(theme.name(), theme.palette())
    except Exception:
        plain = roles("dark", theme.DARK)
    r = roles_for_key(plain, _KEY["rgb"])
    _CACHE["key"], _CACHE["roles"] = k, r
    return dict(r)


def key():
    """Something that changes when the look does (its name and its colours) or the key colour."""
    try:
        from . import theme

        p = theme.palette()
        return (theme.name(), tuple(sorted((k, v) for k, v in p.items() if isinstance(v, str))), _KEY["rgb"])
    except Exception:
        return ("dark", _KEY["rgb"])


def colour(role, alpha=255):
    """A QColor of the current look's role."""
    from .compat import QtGui

    c = QtGui.QColor(current()[role])
    c.setAlpha(int(alpha))
    return c
