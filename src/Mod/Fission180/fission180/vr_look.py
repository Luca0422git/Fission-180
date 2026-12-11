# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's own colours, in the look Fission uses: Dark, Light or Neon Lights.

Luca (2026-12-11): "we have three themes. Light, Dark, and Neon Lights. The vr port need to
support all 3". The windows VR shows as they are (the browser, the timeline, dialogs) follow
the look by themselves; this is for what VR paints itself: the number pad, notes, the scale
label, the laser, the floor grid, the drawn controllers. (The Y palette and the ≡ menu read
theme.palette() directly.) The void (the background) is not part of the look: it is VR's own
setting, so it can match Virtual Desktop's green screen.

roles(name, palette) is pure (unit tested in Fission180Tests/unit/test_vr_look.py); current()
reads the look in use; key() changes when the look does, so painted things can repaint.
"""

AMBER = "#ffb000"  # not true size (Dark and Light)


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
    return r


def current():
    """The roles of the look in use now (Dark when the look cannot be read)."""
    try:
        from . import theme

        return roles(theme.name(), theme.palette())
    except Exception:
        from . import theme

        return roles("dark", theme.DARK)


def key():
    """Something that changes when the look does (its name and its colours)."""
    try:
        from . import theme

        p = theme.palette()
        return (theme.name(), tuple(sorted((k, v) for k, v in p.items() if isinstance(v, str))))
    except Exception:
        return ("dark",)


def colour(role, alpha=255):
    """A QColor of the current look's role."""
    from .compat import QtGui

    c = QtGui.QColor(current()[role])
    c.setAlpha(int(alpha))
    return c
