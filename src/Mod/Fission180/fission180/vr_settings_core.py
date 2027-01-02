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
- Passthrough (Luca, 2026-12-15, on Fission running on the Quest itself: "being able to see your
  surroundings while also modeling, yeah, that's kind of important"): the headset's cameras show
  the real room where nothing of Fission is drawn. Offered only where the headset can do it
  (passthrough_available: the module's info()); on by default there. While it shows, the void is
  see-through (alpha 0) and Fission's own room (the skybox, the floor grid) is not drawn; the
  design, panels, controllers, laser and keyboard are drawn as always. Keying and passthrough
  exclude each other: turning one on turns the other off (vr_settings); a green-screen colour
  keyed out wins over a passthrough left on (passthrough_shown).
- The skybox: something to look at in the void (off / gradient / vaporwave / matrix / geometric
  city); hidden whenever keying or passthrough is on.
- Smoothing: off / normal / strong, the WEIGHT of the workspace and of the laser (Luca,
  2026-12-13: "Instead of the controllers being smoothed, the workspace should lag behind the
  movement of the controller. Same thing with the pointer. The pointer should have weight to it
  ... the strong setting of the smoothing should probably be the default"): the drawn
  controllers stay exactly where the hands are; the world and the laser follow them with a
  weight (smoothing_weights, vr_math.follow_part); the laser's weight falls as the hand turns
  faster (vr_math.SteadyDirection: steady when still, no lag in a big move). Strong is the
  default.
- The resolution scale: how many of the pixels the headset asks for VR draws (0.5 to 1.0;
  less is smoother on a slow graphics card, more is sharper).

No Qt, no FreeCAD: unit tested in Fission180Tests/unit/test_vr_settings_core.py.
"""

import math
from .i18n import tr

# Presets of the green-screen colour: (key, label people see, colour 0..255), in menu order
BACKGROUNDS = (
    ("black", tr("Black"), (0, 0, 0)),
    ("green", tr("Green"), (0, 255, 0)),
    ("blue", tr("Blue"), (0, 0, 255)),
    ("magenta", tr("Magenta"), (255, 0, 255)),
    ("white", tr("White"), (255, 255, 255)),
)
_BY_KEY = {key: colour for key, _label, colour in BACKGROUNDS}

DEFAULT_KEY_RGB = (0, 255, 0)  # the green-screen colour offered first
DEFAULT_KEYING = False
# Passthrough on where the headset offers it, until someone switches it off (seeing the room is
# why Fission runs on the Quest itself).
DEFAULT_PASSTHROUGH = True
# VR's message line when the headset stops showing the room while passthrough was on
PASSTHROUGH_LOST = tr("Passthrough stopped: the headset cannot show your room right now")
# Keying off: a plain dark void. Not black: black is what Virtual Desktop keys out unless told
# otherwise, and nothing in it is meant to be keyed out.
VOID_RGB = (10, 12, 16)

# (key, label people see), in menu order
SKYBOXES = (
    ("off", tr("Off")),
    ("gradient", tr("Gradient")),
    ("vaporwave", "Vaporwave"),
    ("matrix", "Matrix"),
    ("city", tr("Geometric city")),
)
DEFAULT_SKYBOX = "off"
SMOOTHING_LEVELS = (
    ("off", tr("Off")),
    ("normal", tr("Normal", about="strength")),
    ("strong", tr("Strong", about="strength")),
)
DEFAULT_SMOOTHING = "strong"
# A level's weights in seconds, (the world, the laser): the time a weighted thing takes to close
# all but 1/e (37 %) of what is left of its way (vr_math.follow_part); 95 % takes three times as
# long, and behind a hand moving steadily it trails by the hand's speed times the weight.
# Strong: the world 0.14 s (a quick 20 cm move is 95 % made up in 0.42 s, a slow 10 cm/s drag
# trails 1.4 cm: clearly heavy, still easy to place; the hand's tremor, 8 to 12 shakes a second,
# is cut 7 to 10 times). The laser's is its weight AT REST (vr_math.SteadyDirection, since
# 2026-12-21: Luca, "sketching is a bit twitchy ... any slight movement of the pointer makes it
# twitch around"): 0.3 s while the hand is nearly still (a still hand's tremor, 8 to 12 shakes a
# second, is cut 15 to 20 times; a random jitter of +-0.3 degrees each frame 5 to 7 times),
# falling as the hand turns faster (a 90 degree flick in a quarter of a second ends a degree or
# so behind and is on the aim 2 or 3 frames later; behind a steady turn of any speed it trails
# under 2 degrees). The fixed 0.09 s before cut the tremor 5 to 7 times and trailed that flick
# by almost 30 degrees.
# Normal: half of Strong. Off: none (exactly the hands).
SMOOTHING_WEIGHTS = {
    "off": (0.0, 0.0),
    "normal": (0.07, 0.15),
    "strong": (0.14, 0.3),
}

DEFAULT_RESOLUTION_SCALE = 1.0
# Keeping the picture moving while Fission computes (Fission180XR's second thread; vr_settings.
# keep_moving). What VR says once when the last VR ended while that was tried for the first time.
KEEP_MOVING_CRASHED = (tr("Fission closed last time while it kept the picture moving. That is off now, until the next "
                       "version or until you switch it on again on the VR page"))
KEEP_MOVING_NEXT = tr("The picture is kept moving from the next start of VR")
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


def void(keying, key_rgb, blend=None, passthrough=False):
    """What the void shows: ((r, g, b) 0..255, alpha). passthrough (passthrough_shown: the real
    room shows now): the plain dark void's colour with alpha 0, see-through (the module shows the
    room there, and draws the colour only if the headset loses its cameras). Else keying on: the
    green-screen colour; off: the plain dark void; both opaque. (blend: the runtime's, kept for
    older callers; before passthrough had its own switch, a black key was see-through on an
    "alpha" runtime: passthrough is now the one way to see the room.)"""
    if passthrough:
        return VOID_RGB, 0.0
    if not keying:
        return VOID_RGB, 1.0
    return clean_rgb(key_rgb), 1.0


def passthrough_available(info):
    """The headset can show the real room now: Fission180XR.info()["passthrough"]; a module from
    before that key: its "alpha" blend (a runtime that blends with the real world). None or {}
    (VR not running): False."""
    try:
        if not info:
            return False
        if "passthrough" in info:
            return bool(info["passthrough"])
        return info.get("blend") == "alpha"
    except Exception:
        return False


def passthrough_shown(available, chosen, keying):
    """The real room shows behind the design: the headset can (available), passthrough is chosen,
    and no green-screen colour is keyed out (keying wins: it was chosen after, or on purpose)."""
    return bool(available) and bool(chosen) and not bool(keying)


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


def skybox_shown(skybox, keying, passthrough=False):
    """The skybox drawn now, or None: none while a green-screen colour is keyed out or the real
    room shows (passthrough): it would hide the real room."""
    key = clean_skybox(skybox)
    if keying or passthrough or key == "off":
        return None
    return key


def clean_smoothing(value):
    key = _key(value)
    return key if key in dict(SMOOTHING_LEVELS) else DEFAULT_SMOOTHING


def smoothing_weights(level):
    """(the world's, the laser's at rest) weight in seconds for a smoothing level (an unknown one:
    the default's)."""
    return SMOOTHING_WEIGHTS[clean_smoothing(level)]


def keep_moving_start(wanted, off_for, version, crashed):
    """VR starts: (on, off_for, tell) of keeping the picture moving. wanted: the setting; off_for: the
    version it was switched off for after a crash ("": none); crashed: the marker of the last start is
    still there (Fission180XR writes it before it tries, and takes it away once that worked). tell: say
    KEEP_MOVING_CRASHED (once: the caller takes the marker away)."""
    off_for, version = str(off_for or ""), str(version or "")
    if crashed and wanted:
        return False, version or "?", True
    return bool(wanted) and not (off_for and off_for in (version, "?")), off_for, False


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


# -- where the drawn controllers sit ----------------------------------------------------------------
# Luca (2026-12-13, pictures of his real controllers behind the drawn ones, in passthrough): "the
# size is perfect, but their location in real space is definitely off". Through Virtual Desktop the
# drawn ones sat about 2 cm down the handle from the real ones, in every picture whichever way he
# held them: its runtime (VDXR) gives every Quest's controllers the grip it calibrated on the older
# Touch controllers (VirtualDesktop-OpenXR action.cpp, rebindControllerActions), not the Quest 3's
# Touch Plus. vr_input.FIT moves them (and the laser and what sits on them) by RUNTIME_FIT, plus
# what the VR page's CONTROLLER POSITION nudges: (up the handle, forward) in cm.
# A shift in the RIGHT hand's grip space, metres: +X right, +Y back, -Z up the handle.
RUNTIME_FIT = (("VirtualDesktopXR", (0.0, 0.0, -0.02)),)
FIT_STEP_CM = 0.5
FIT_LIMIT_CM = 5.0
FIT_AXES = ("up", "forward")


def clean_controller_fit(value):
    """(up cm, forward cm) on FIT_STEP_CM steps within +-FIT_LIMIT_CM; also as stored ("1.5,-0.5");
    nothing or junk: (0, 0)."""
    if isinstance(value, str):
        value = value.split(",")
    try:
        parts = [float(v) for v in value][:2]
    except (TypeError, ValueError):
        return (0.0, 0.0)
    parts += [0.0] * (2 - len(parts))
    out = []
    for v in parts:
        if math.isnan(v) or math.isinf(v):
            v = 0.0
        v = min(max(round(v / FIT_STEP_CM) * FIT_STEP_CM, -FIT_LIMIT_CM), FIT_LIMIT_CM)
        out.append(v + 0.0)  # (no -0.0)
    return tuple(out)


def fit_text(fit):
    """How vr_settings stores it."""
    up, forward = clean_controller_fit(fit)
    return "%g,%g" % (up, forward)


def nudge_fit(fit, axis, step):
    """The VR page's buttons: `axis` ("up", "forward") one FIT_STEP_CM step (step +1 / -1) further,
    or back to 0 (step 0)."""
    up, forward = clean_controller_fit(fit)
    if axis not in FIT_AXES:
        return (up, forward)
    value = up if axis == "up" else forward
    value = 0.0 if not step else value + (FIT_STEP_CM if step > 0 else -FIT_STEP_CM)
    return clean_controller_fit((value, forward) if axis == "up" else (up, value))


def controller_fit_m(runtime, fit):
    """vr_input.FIT for the runtime (Fission180XR.info()["runtime"], "VirtualDesktopXR 1.0.10")
    and the VR page's (up cm, forward cm)."""
    base = (0.0, 0.0, 0.0)
    name = str(runtime or "")
    for prefix, shift in RUNTIME_FIT:
        if name.startswith(prefix):
            base = shift
    up, forward = clean_controller_fit(fit)
    return (base[0] + 0.0, base[1] - forward / 100.0, base[2] - up / 100.0)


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
