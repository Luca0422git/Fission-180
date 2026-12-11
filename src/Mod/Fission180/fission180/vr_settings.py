# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's own settings, kept in FreeCAD's parameters (so they are there next time):

- VRBackground: the void colour ("black" by default; "green", "blue", "magenta", "white"),
  the colour VR shows where there is nothing. Virtual Desktop can key a colour out (Luca keys
  black out);
- VRResolutionScale: how much of the headset's own picture size VR draws (0.5 to 1.0; 1.0 by
  default). Read when VR starts.

The rules (names, colours, limits) are in vr_settings_core.py, unit tested. The VR menu (≡)
lists BACKGROUNDS and calls the VR app's ctx.set_background(key), which uses set_background
here. Never raises: a broken parameter file gives the defaults.
"""

from . import warn
from . import vr_settings_core as core

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"
BACKGROUND_KEY = "VRBackground"
RESOLUTION_KEY = "VRResolutionScale"

BACKGROUNDS = core.BACKGROUNDS  # (key, label, (r, g, b) 0..255), in menu order
DEFAULT_BACKGROUND = core.DEFAULT_BACKGROUND


def _params():
    import FreeCAD as App

    return App.ParamGet(PARAMS)


def background():
    """The chosen void colour's key."""
    try:
        return core.clean_background(_params().GetString(BACKGROUND_KEY, DEFAULT_BACKGROUND))
    except Exception as exc:
        warn("VR: the background setting: %s" % exc)
        return DEFAULT_BACKGROUND


def set_background(key):
    """Remembers the void colour (a key of BACKGROUNDS; anything else is black)."""
    key = core.clean_background(key)
    try:
        _params().SetString(BACKGROUND_KEY, key)
    except Exception as exc:
        warn("VR: the background setting: %s" % exc)
    return key


def background_rgb(key=None):
    """The void colour, 0..1 (the chosen one when key is None)."""
    return core.rgb01(background() if key is None else key)


def label(key):
    for k, text, _colour in BACKGROUNDS:
        if k == key:
            return text
    return key


def resolution_scale():
    try:
        return core.clean_scale(_params().GetFloat(RESOLUTION_KEY, core.DEFAULT_RESOLUTION_SCALE))
    except Exception as exc:
        warn("VR: the resolution setting: %s" % exc)
        return core.DEFAULT_RESOLUTION_SCALE


def set_resolution_scale(value):
    value = core.clean_scale(value)
    try:
        _params().SetFloat(RESOLUTION_KEY, value)
    except Exception as exc:
        warn("VR: the resolution setting: %s" % exc)
    return value
