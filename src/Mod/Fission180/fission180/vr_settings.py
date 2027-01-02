# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's own settings, kept in FreeCAD's parameters (so they are there next time):

- VRKeyColour ("r,g,b", 0..255) and VRKeying (on / off): the green-screen colour Virtual Desktop
  keys out, and whether the void shows it (Luca, 2026-12-12: "sliders to select the different
  amounts of red, green, and blue ... if we're able to match the values, then we would have a
  perfect green screen"). Keying off (the default): a plain dark void, no colour to key. Green
  (0, 255, 0) until one is chosen;
- VRPassthrough (on / off): the headset's cameras show the real room behind the design, where the
  headset can do it (the Quest running Fission itself: vr_settings_core.passthrough_available);
  on by default. Keying and passthrough exclude each other: set_keying(True) switches
  passthrough off, set_passthrough(True) switches keying off;
- VRSkybox: something to look at in the void (SKYBOXES; off by default), hidden while keying or
  passthrough is on;
- VRSmoothingLevel: the weight of the workspace and of the laser (SMOOTHING_LEVELS: off, normal,
  strong; Strong by default: vr_settings_core.smoothing_weights). In 0.1.0-beta.4.3.2.vr.2.2,
  VRSmoothing held a level of the old smoothing of the controllers' poses (a One Euro filter),
  stored only when someone chose one: it is not carried over (Luca asked for Strong as the
  default, and the levels mean something else now): VRSmoothing is removed the first time
  smoothing() is read, with a line in the report view;
- VRResolutionScale: how much of the headset's own picture size VR draws (0.5 to 1.0; 1.0 by
  default). Read when VR starts;
- VRKeepMoving (on / off): a second thread of the VR module keeps the picture moving with the head
  while Fission computes. On by default on the Quest, off on a PC (Virtual Desktop and SteamVR do
  that themselves). VRKeepMovingOffFor: the version it was switched off for because Fission crashed
  while it was tried for the first time after a start (keep_moving_start); switching it on by hand
  clears that.

Before round 2, VRBackground held a preset's name ("black", "green" ...): the first time the new
settings are read it is migrated (vr_settings_core.migrate) and removed.

The VR app applies them with ctx.apply_settings() (after any change made here),
ctx.set_background(rgb) (a green-screen colour: remembered, keying on) or ctx.set_passthrough(on).
The rules (names, colours, limits) are in vr_settings_core.py, unit tested. Never raises: a broken
parameter file gives the defaults.
"""

from . import log, warn
from . import vr_settings_core as core

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
KEY_COLOUR_KEY = "VRKeyColour"
KEYING_KEY = "VRKeying"
PASSTHROUGH_KEY = "VRPassthrough"
SKYBOX_KEY = "VRSkybox"
SMOOTHING_KEY = "VRSmoothingLevel"
OLD_SMOOTHING_KEY = "VRSmoothing"  # (vr.2.2: a level of the old smoothing of the poses; removed)
RESOLUTION_KEY = "VRResolutionScale"
KEEP_MOVING_KEY = "VRKeepMoving"
KEEP_MOVING_OFF_KEY = "VRKeepMovingOffFor"
KEEP_MOVING_MARKER = "vr-keep-moving-tried"  # (a file in Fission's own settings folder)
OLD_BACKGROUND_KEY = "VRBackground"  # (before round 2: a preset's name; migrated, then removed)

BACKGROUNDS = core.BACKGROUNDS  # presets of the green-screen colour: (key, label, (r, g, b) 0..255)
SKYBOXES = core.SKYBOXES  # (key, label), in menu order; "off" first
SMOOTHING_LEVELS = core.SMOOTHING_LEVELS  # (key, label): "off", "normal", "strong"
DEFAULT_KEY_RGB = core.DEFAULT_KEY_RGB
DEFAULT_SKYBOX = core.DEFAULT_SKYBOX
DEFAULT_SMOOTHING = core.DEFAULT_SMOOTHING


def _params():
    import FreeCAD as App

    return App.ParamGet(PARAMS)


def _migrated(params):
    """The green-screen settings exist (made from the old VRBackground the first time)."""
    if params.GetString(KEY_COLOUR_KEY, ""):
        return
    old = params.GetString(OLD_BACKGROUND_KEY, "")
    found = core.migrate(old)
    colour, keying = found if found is not None else (core.DEFAULT_KEY_RGB, core.DEFAULT_KEYING)
    params.SetString(KEY_COLOUR_KEY, core.rgb_text(colour))
    params.SetBool(KEYING_KEY, bool(keying))
    if old:
        params.RemString(OLD_BACKGROUND_KEY)
        log("VR: the old background setting %r is now the green-screen colour %s, keying %s"
            % (old, core.rgb_text(colour), "on" if keying else "off"))


# -- the green screen ----------------------------------------------------------------------------------
def background_rgb():
    """The green-screen colour, (r, g, b) 0..255 (kept while keying is off too)."""
    try:
        params = _params()
        _migrated(params)
        colour = core.parse_rgb_text(params.GetString(KEY_COLOUR_KEY, ""))
        return colour if colour is not None else core.DEFAULT_KEY_RGB
    except Exception as exc:
        warn("VR: the green-screen colour setting: %s" % exc)
        return core.DEFAULT_KEY_RGB


def set_background_rgb(rgb):
    """Remembers the green-screen colour ((r, g, b) 0..255; see vr_settings_core.clean_rgb for
    what else it takes). Keying is left as it is. Returns the colour kept."""
    colour = core.clean_rgb(rgb, fallback=background_rgb())
    try:
        params = _params()
        _migrated(params)
        params.SetString(KEY_COLOUR_KEY, core.rgb_text(colour))
    except Exception as exc:
        warn("VR: the green-screen colour setting: %s" % exc)
    return colour


def keying():
    """True: the void shows the green-screen colour (for Virtual Desktop to key out); False: a
    plain dark void."""
    try:
        params = _params()
        _migrated(params)
        return bool(params.GetBool(KEYING_KEY, core.DEFAULT_KEYING))
    except Exception as exc:
        warn("VR: the keying setting: %s" % exc)
        return core.DEFAULT_KEYING


def set_keying(on):
    """Keying on or off; on switches passthrough off (the two exclude each other)."""
    on = bool(on)
    try:
        params = _params()
        _migrated(params)
        params.SetBool(KEYING_KEY, on)
        if on:
            params.SetBool(PASSTHROUGH_KEY, False)
    except Exception as exc:
        warn("VR: the keying setting: %s" % exc)
    return on


# -- passthrough -----------------------------------------------------------------------------------------
def passthrough():
    """True: the real room shows behind the design where the headset can show it (on by
    default; vr_settings_core.passthrough_shown says whether it shows now)."""
    try:
        return bool(_params().GetBool(PASSTHROUGH_KEY, core.DEFAULT_PASSTHROUGH))
    except Exception as exc:
        warn("VR: the passthrough setting: %s" % exc)
        return core.DEFAULT_PASSTHROUGH


def set_passthrough(on):
    """Passthrough on or off; on switches keying off (the two exclude each other)."""
    on = bool(on)
    try:
        params = _params()
        params.SetBool(PASSTHROUGH_KEY, on)
        if on:
            _migrated(params)
            params.SetBool(KEYING_KEY, False)
    except Exception as exc:
        warn("VR: the passthrough setting: %s" % exc)
    return on


def void_rgb():
    """What the void shows now, (r, g, b) 0..255: the green-screen colour while keying, else the
    plain dark void."""
    return core.void(keying(), background_rgb(), None)[0]


# -- the skybox and the smoothing ----------------------------------------------------------------------
def skybox():
    """The skybox chosen (a key of SKYBOXES; "off" by default). Not drawn while keying or
    passthrough is on."""
    try:
        return core.clean_skybox(_params().GetString(SKYBOX_KEY, core.DEFAULT_SKYBOX))
    except Exception as exc:
        warn("VR: the skybox setting: %s" % exc)
        return core.DEFAULT_SKYBOX


def set_skybox(name):
    name = core.clean_skybox(name)
    try:
        _params().SetString(SKYBOX_KEY, name)
    except Exception as exc:
        warn("VR: the skybox setting: %s" % exc)
    return name


def smoothing():
    """The weight of the workspace and of the laser: "off", "normal" or "strong" (default)."""
    try:
        params = _params()
        old = params.GetString(OLD_SMOOTHING_KEY, "")
        level = core.clean_smoothing(params.GetString(SMOOTHING_KEY, core.DEFAULT_SMOOTHING))
        if old:
            params.RemString(OLD_SMOOTHING_KEY)
            log("VR: smoothing now gives the workspace and the laser weight; the level %r chosen for the "
                "old smoothing is not carried over: smoothing is %s" % (old, level))
        return level
    except Exception as exc:
        warn("VR: the smoothing setting: %s" % exc)
        return core.DEFAULT_SMOOTHING


def set_smoothing(level):
    level = core.clean_smoothing(level)
    try:
        _params().SetString(SMOOTHING_KEY, level)
    except Exception as exc:
        warn("VR: the smoothing setting: %s" % exc)
    return level


def label(key, table=BACKGROUNDS):
    """What people see for a key of BACKGROUNDS (or of SKYBOXES / SMOOTHING_LEVELS as table)."""
    for row in table:
        if row[0] == key:
            return row[1]
    return key


# -- the names before round 2 (the ≡ menu of round 1 calls them) ---------------------------------------
def background():
    """The preset key ("green") of the green-screen colour while keying is on; None otherwise
    (no preset, or keying off)."""
    return core.preset_of(background_rgb()) if keying() else None


def set_background(key):
    """A preset ("green") as the green-screen colour, keying on. Returns its key."""
    colour = set_background_rgb(core.rgb(key))
    set_keying(True)
    return core.preset_of(colour)


# -- the resolution --------------------------------------------------------------------------------------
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


# -- keeping the picture moving while Fission computes ----------------------------------------------------
def _keep_moving_wanted(params):
    from . import quest_mode_core

    return bool(params.GetBool(KEEP_MOVING_KEY, quest_mode_core.mode() is not None))


def _version():
    from . import __version__

    return str(__version__)


def keep_moving():
    """The picture is to be kept moving while Fission computes (not while a crash switched it off
    for this version)."""
    try:
        params = _params()
        return core.keep_moving_start(_keep_moving_wanted(params), params.GetString(KEEP_MOVING_OFF_KEY, ""),
                                      _version(), False)[0]
    except Exception as exc:
        warn("VR: the setting for keeping the picture moving: %s" % exc)
        return False


def set_keep_moving(on):
    on = bool(on)
    try:
        params = _params()
        params.SetBool(KEEP_MOVING_KEY, on)
        params.RemString(KEEP_MOVING_OFF_KEY)  # (chosen by hand: tried again after a crash)
    except Exception as exc:
        warn("VR: the setting for keeping the picture moving: %s" % exc)
    return on


def keep_moving_marker():
    """The file that is there while the module tries it for the first time after a start."""
    import os

    import FreeCAD as App

    folder = os.path.join(App.getUserAppDataDir(), "Fission180")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, KEEP_MOVING_MARKER)


def keep_moving_start():
    """VR starts: (on, the marker's path, crashed: say core.KEEP_MOVING_CRASHED). The marker found
    from the last start: that ended while it was tried, so it stays off for this version. Without a
    place for the marker it stays off too."""
    import os

    try:
        marker = keep_moving_marker()
        params = _params()
        before = params.GetString(KEEP_MOVING_OFF_KEY, "")
        found = os.path.exists(marker)
        on, off_for, tell = core.keep_moving_start(_keep_moving_wanted(params), before, _version(), found)
        if off_for != before:
            params.SetString(KEEP_MOVING_OFF_KEY, off_for)
        if tell:
            import FreeCAD as App

            App.saveParameter()  # (kept also when Fission crashes again)
        if found:
            os.remove(marker)
        return on, marker, tell
    except Exception as exc:
        warn("VR: the picture is not kept moving while Fission computes: %s" % exc)
        return False, "", False


CONTROLLER_SIZE_KEY = "VRControllerSize"
SCREEN_SIZE_KEY = "VRScreenSize"  # (how big and how far away the big screen was last: vr_home_core.ScreenPlace)
CONTROLLER_FIT_KEY = "VRControllerFit"


def controller_fit():
    """The VR page's CONTROLLER POSITION: (up the handle cm, forward cm) on top of the runtime's
    own fix (vr_settings_core.controller_fit_m)."""
    try:
        return core.clean_controller_fit(_params().GetString(CONTROLLER_FIT_KEY, "0,0"))
    except Exception as exc:
        warn("VR: the controller position setting: %s" % exc)
        return (0.0, 0.0)


def set_controller_fit(fit):
    fit = core.clean_controller_fit(fit)
    try:
        _params().SetString(CONTROLLER_FIT_KEY, core.fit_text(fit))
    except Exception as exc:
        warn("VR: the controller position setting: %s" % exc)
    return fit


def controller_size():
    """How big the drawn controllers are drawn (1.0: the model's true size; see
    vr_settings_core.CONTROLLER_SIZES)."""
    try:
        return core.clean_controller_size(_params().GetFloat(CONTROLLER_SIZE_KEY, core.DEFAULT_CONTROLLER_SIZE))
    except Exception as exc:
        warn("VR: the controller size setting: %s" % exc)
        return core.DEFAULT_CONTROLLER_SIZE


def set_controller_size(size):
    size = core.clean_controller_size(size)
    try:
        _params().SetFloat(CONTROLLER_SIZE_KEY, size)
    except Exception as exc:
        warn("VR: the controller size setting: %s" % exc)
    return size


# -- the big screen (Home, a drawing, a schematic) ----------------------------------------------------------
def screen_size():
    """The size and distance the grips last gave it, as vr_home_core.read_size reads it ("": the normal one)."""
    try:
        return _params().GetString(SCREEN_SIZE_KEY, "")
    except Exception as exc:
        warn("VR: the size of the screen: %s" % exc)
        return ""


def set_screen_size(text):
    try:
        _params().SetString(SCREEN_SIZE_KEY, str(text))
    except Exception as exc:
        warn("VR: the size of the screen: %s" % exc)
