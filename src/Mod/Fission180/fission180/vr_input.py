# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reading the headset's controllers and hands once per frame (the VR port's contract C3,
docs/superpowers/plans/2026-12-11-vr-port.md).

Fission180XR.wait() hands Python a plain dict each frame (where the head and the controllers
are, every button). read() turns it into a Frame that the rest of VR asks simple questions:
"is the right trigger down?", "did B go down THIS frame?", "how long has ≡ been held?".

Buttons (Hand.down / pressed / released / held / held_before take these names):
  "trigger", "squeeze"   the index trigger and the grip (middle finger); they are analogue
                         (0..1), so they count as down above 0.55 and up again only under 0.35
                         (a dead band: a finger resting at the threshold never flickers);
  "primary"              X on the left controller, A on the right;
  "secondary"            Y on the left, B on the right;
  "menu"                 ≡ on the left controller;
  "stick"                pressing the thumbstick in;
  "pinch"                a tracked hand (no controller): thumb tip to index tip, closed under
                         2 cm and open again over 3.5 cm.

Touch (Hand.touched, the Quest controllers' capacitive sensors: a thumb or finger resting on a
control without pressing it): "trigger", "stick", "primary", "secondary", "thumbrest", from the
frame dict's hand["touch"] (a name missing, or no "touch" at all: not touched).

Smoothing (Luca, 2026-12-12: "any little jitter of your controller causes your entire workspace
to jitter", and the pointer "to select points accurately"): Hand.grip and Hand.aim are SMOOTHED
with a One Euro filter (Casiez, Roussel & Vogel, CHI 2012: a low-pass filter whose cut-off rises
with the speed, so a hand held still is steady and a fast move barely lags), the position and
the turn each on their own; the headset's own poses are in Hand.raw_grip / Hand.raw_aim. So the
world grab, the laser and the drawn controllers all use smoothed poses. How strongly: the VR
setting vr_settings.smoothing() ("off", "normal", "strong"; "normal" when there is none),
looked at once a second; SMOOTHING forces a level (tests).

Pure Python (no Qt, no FreeCAD): unit tested in Fission180Tests/unit/test_vr_input.py. Tests
of the whole VR app drive pretend controllers with TEST and the helpers frame_dict / hand_dict.
"""

import math
import time

from . import vr_math as m

BUTTONS = ("trigger", "squeeze", "primary", "secondary", "menu", "stick", "pinch")
PRESS, LET_GO = 0.55, 0.35  # trigger / grip dead band
PINCH_CLOSE, PINCH_OPEN = 0.020, 0.035  # metres between thumb tip and index tip
MAX_DT = 0.1  # seconds: a long pause (the headset off) never makes one huge step

# XR_EXT_hand_tracking's joints (XrHandJointEXT order) used here
PALM, WRIST, THUMB_TIP, INDEX_PROXIMAL, INDEX_TIP = 0, 1, 5, 7, 10

# Tests: a function f(frame_dict) -> frame_dict applied before reading (pretend controllers).
TEST = None
LAST_ERROR = None  # what the TEST function raised last (it is then ignored)

TOUCH_NAMES = ("trigger", "stick", "primary", "secondary", "thumbrest")

# -- smoothing ----------------------------------------------------------------------------------
SMOOTHING_LEVELS = ("off", "normal", "strong")
DEFAULT_SMOOTHING = "normal"
# The One Euro filter's settings per level, for the position and for the turn: (cut-off when
# still: Hz, how fast the cut-off rises with the speed: Hz per m/s or per rad/s, the speed's own
# cut-off: Hz, speeds under this count as still: m/s or rad/s). Tuned on a hand with 0.3 mm and
# about 0.2 degrees of jitter at 90 frames a second: "normal" takes away about 80 % of the
# jitter and lags 6 mm behind a hand moving at 1 m/s, 0.65 degrees behind one turning at 2 rad/s;
# "strong" takes away more and lags about half as much again (test_vr_input.py checks it).
SMOOTHING_SETTINGS = {
    "normal": ((0.8, 20.0, 2.0, 0.02), (0.7, 10.0, 1.5, 0.2)),
    "strong": ((0.4, 10.0, 1.5, 0.02), (0.35, 6.0, 1.2, 0.2)),
}
SNAP_DISTANCE = 0.25  # metres in one frame: the tracking jumped, the filter starts again there
SNAP_ANGLE = 1.0  # radians in one frame (the same)
SMOOTHING = None  # tests: a level to use instead of the setting
LEVEL_EVERY_S = 1.0  # how often the setting is looked at
_LEVEL = {"value": DEFAULT_SMOOTHING, "checked": None}


def clean_level(level):
    """A known smoothing level; anything else is "normal"."""
    level = str(level or "").strip().lower()
    return level if level in SMOOTHING_LEVELS else DEFAULT_SMOOTHING


def smoothing_level():
    """The smoothing level to use now: SMOOTHING when a test set it, else the VR setting
    (vr_settings.smoothing(), looked at once a second; "normal" when there is no such setting
    or it cannot be read)."""
    if SMOOTHING is not None:
        return clean_level(SMOOTHING)
    now = time.monotonic()
    checked = _LEVEL["checked"]
    if checked is not None and 0.0 <= now - checked < LEVEL_EVERY_S:
        return _LEVEL["value"]
    _LEVEL["checked"] = now
    try:
        from . import vr_settings

        read_level = getattr(vr_settings, "smoothing", None)
        _LEVEL["value"] = clean_level(read_level() if read_level is not None else DEFAULT_SMOOTHING)
    except Exception:
        _LEVEL["value"] = DEFAULT_SMOOTHING
    return _LEVEL["value"]


def _alpha(cutoff, dt):
    """How far a low-pass filter with this cut-off (Hz) moves towards a new value in dt s."""
    return 1.0 / (1.0 + 1.0 / (2.0 * math.pi * max(cutoff, 1e-6) * dt))


def _slerp(a, b, t):
    """The turn t of the way from a to b (unit quaternions, shortest way)."""
    d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]
    if d < 0.0:
        b, d = (-b[0], -b[1], -b[2], -b[3]), -d
    if d > 0.9995:  # (nearly the same: a straight blend is exact enough)
        return m.qnormalized(tuple(x + (y - x) * t for x, y in zip(a, b)))
    theta = math.acos(min(d, 1.0))
    s = math.sin(theta)
    wa, wb = math.sin((1.0 - t) * theta) / s, math.sin(t * theta) / s
    return m.qnormalized(tuple(wa * x + wb * y for x, y in zip(a, b)))


def _angle_between(a, b):
    d = abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3])
    return 2.0 * math.acos(min(d, 1.0))


class OneEuro:
    """A One Euro filter for a position (x, y, z): settings (min cut-off Hz, beta per m/s,
    speed cut-off Hz, still below m/s)."""

    def __init__(self, settings):
        self.min_cutoff, self.beta, self.d_cutoff, self.still = settings
        self.value = None
        self.velocity = (0.0, 0.0, 0.0)

    def reset(self):
        self.value = None
        self.velocity = (0.0, 0.0, 0.0)

    def __call__(self, x, dt):
        if self.value is None or dt <= 0.0 or m.length(m.sub(x, self.value)) > SNAP_DISTANCE:
            self.value = tuple(x)
            self.velocity = (0.0, 0.0, 0.0)
            return self.value
        moved = m.mul(m.sub(x, self.value), 1.0 / dt)
        self.velocity = m.lerp(self.velocity, moved, _alpha(self.d_cutoff, dt))
        speed = max(m.length(self.velocity) - self.still, 0.0)
        self.value = m.lerp(self.value, x, _alpha(self.min_cutoff + self.beta * speed, dt))
        return self.value


class TurnFilter:
    """The One Euro filter for a turn (a unit quaternion): the same, with the angular speed
    (rad/s) and slerp."""

    def __init__(self, settings):
        self.min_cutoff, self.beta, self.d_cutoff, self.still = settings
        self.value = None
        self.speed = 0.0

    def reset(self):
        self.value = None
        self.speed = 0.0

    def __call__(self, q, dt):
        q = m.qnormalized(q)
        if self.value is None or dt <= 0.0:
            self.value, self.speed = q, 0.0
            return q
        angle = _angle_between(self.value, q)
        if angle > SNAP_ANGLE:
            self.value, self.speed = q, 0.0
            return q
        self.speed += _alpha(self.d_cutoff, dt) * (angle / dt - self.speed)
        speed = max(self.speed - self.still, 0.0)
        self.value = _slerp(self.value, q, _alpha(self.min_cutoff + self.beta * speed, dt))
        return self.value


class PoseFilter:
    """A pose's (position, turn) One Euro filters, for one smoothing level."""

    def __init__(self, level):
        self.level = level
        place, turn = SMOOTHING_SETTINGS[level]
        self.place = OneEuro(place)
        self.turn = TurnFilter(turn)

    def __call__(self, pose, dt):
        if pose is None:
            self.place.reset()
            self.turn.reset()
            return None
        return (self.place(pose[0], dt), self.turn(pose[1], dt))


def _smoothed(hand, prev, level, dt):
    """hand.grip / hand.aim smoothed (the raw ones kept in raw_grip / raw_aim); the filters go
    on from the hand of the frame before while it was the same kind of hand."""
    hand.raw_grip, hand.raw_aim = hand.grip, hand.aim
    if level == "off" or hand.source is None:
        return
    filters = getattr(prev, "_filters", None) if prev is not None and prev.source == hand.source else None
    if not filters or filters["grip"].level != level:
        filters = {"grip": PoseFilter(level), "aim": PoseFilter(level)}
    hand._filters = filters
    hand.grip = filters["grip"](hand.grip, dt)
    hand.aim = filters["aim"](hand.aim, dt)


class Hand:
    """One hand this frame. index: 0 left, 1 right. source: "controller", "hand" (tracked hand,
    no controller) or None (not seen). grip / aim: poses in the room or None; the laser starts at
    aim and goes along vr_math.forward(aim[1])."""

    def __init__(self, index):
        self.index = index
        self.source = None
        self.grip = None  # smoothed (see the module's text)
        self.aim = None
        self.raw_grip = None  # as the headset gave them
        self.raw_aim = None
        self._filters = None
        self._touch = {}
        self.trigger = 0.0
        self.squeeze = 0.0
        self.stick = (0.0, 0.0)
        self.tip_thumb = None
        self.tip_index = None
        self.joints = None
        self._down = {}  # name -> bool
        self._since = {}  # name -> time it went down
        self._was = {}  # name -> it was down in the frame before
        self._held_before = {}  # name -> how long it was held, at the frame it was let go
        self._time = 0.0

    def down(self, name):
        return bool(self._down.get(name))

    def pressed(self, name):
        """It went down this frame."""
        return self.down(name) and not self._was.get(name)

    def released(self, name):
        """It was let go this frame."""
        return not self.down(name) and bool(self._was.get(name))

    def held(self, name):
        """Seconds it has been down (0 while it is up)."""
        if not self.down(name):
            return 0.0
        return self._time - self._since.get(name, self._time)

    def held_before(self, name):
        """In the frame it was let go: how long it had been held."""
        return self._held_before.get(name, 0.0)

    def touched(self, name):
        """A thumb or finger rests on it (capacitive touch: "trigger", "stick", "primary",
        "secondary", "thumbrest"); False when the controller does not say."""
        return bool(self._touch.get(name))


class Frame:
    def __init__(self):
        self.time = 0.0
        self.dt = 0.0
        self.render = True
        self.head = None
        self.hands = [Hand(0), Hand(1)]


def _hand_poses(hand, joints):
    """A tracked hand: grip = the palm, aim = from the wrist through the index knuckle."""
    palm = m.pose_from7(joints[PALM][:7])
    wrist = joints[WRIST][:3]
    knuckle = tuple(float(x) for x in joints[INDEX_PROXIMAL][:3])
    direction = m.sub(knuckle, wrist)
    hand.grip = palm
    hand.aim = (knuckle, m.between((0.0, 0.0, -1.0), direction)) if m.length(direction) > 1e-6 else palm
    hand.tip_thumb = tuple(joints[THUMB_TIP][:3])
    hand.tip_index = tuple(joints[INDEX_TIP][:3])


def _read_hand(index, d, previous, time, dt=0.0, level="off"):
    hand = Hand(index)
    hand._time = time
    prev = previous.hands[index] if previous is not None else None
    was = dict(prev._down) if prev is not None else {}
    since = dict(prev._since) if prev is not None else {}
    d = d or {}
    joints = d.get("joints")
    active = bool(d.get("active"))
    states = dict.fromkeys(BUTTONS, False)
    # Controllers first (Luca: full control needs controllers; hands only move and resize the
    # workspace): a runtime that also reports hand joints while a controller is held never makes
    # its buttons dead. A tracked hand counts only when no controller is seen there.
    if active and d.get("grip") is not None:
        joints = None
    if joints:
        hand.source = "hand"
        hand.joints = joints
        _hand_poses(hand, joints)
        gap = m.length(m.sub(hand.tip_index, hand.tip_thumb))
        states["pinch"] = gap < (PINCH_OPEN if was.get("pinch") else PINCH_CLOSE)
    elif active:
        hand.source = "controller"
        hand.grip = m.pose_from7(d.get("grip"))
        hand.aim = m.pose_from7(d.get("aim"))
        hand.trigger = float(d.get("trigger") or 0.0)
        hand.squeeze = float(d.get("squeeze") or 0.0)
        stick = d.get("stick") or (0.0, 0.0)
        hand.stick = (float(stick[0]), float(stick[1]))
        states["trigger"] = hand.trigger > (LET_GO if was.get("trigger") else PRESS)
        states["squeeze"] = hand.squeeze > (LET_GO if was.get("squeeze") else PRESS)
        states["primary"] = bool(d.get("primary"))
        states["secondary"] = bool(d.get("secondary"))
        states["menu"] = bool(d.get("menu"))
        states["stick"] = bool(d.get("stick_click"))
        touch = d.get("touch")
        if isinstance(touch, dict):
            hand._touch = {name: bool(touch.get(name)) for name in TOUCH_NAMES}
    for name, down in states.items():
        if down and not was.get(name):
            since[name] = time
        if not down and was.get(name):
            hand._held_before[name] = time - since.get(name, time)
    hand._down = states
    hand._was = was
    hand._since = since
    _smoothed(hand, prev, level, dt)
    return hand


def read(frame_dict, previous=None, smoothing=None):
    """The Frame for Fission180XR.wait()'s dict; previous is the Frame before (None at the
    start), for "went down this frame", dt and the smoothing; smoothing: a level ("off",
    "normal", "strong") instead of smoothing_level()."""
    global LAST_ERROR
    d = frame_dict or {}
    if TEST is not None:
        try:
            d = TEST(d)
        except Exception as exc:  # a broken test hook never breaks VR
            LAST_ERROR = exc
    f = Frame()
    f.time = float(d.get("time") or 0.0)
    f.dt = min(max(f.time - previous.time, 0.0), MAX_DT) if previous is not None else 0.0
    f.render = bool(d.get("render", True))
    f.head = m.pose_from7(d.get("head"))
    hands = list(d.get("hands") or [None, None]) + [None, None]
    try:
        level = clean_level(smoothing) if smoothing is not None else smoothing_level()
    except Exception:
        level = DEFAULT_SMOOTHING
    f.hands = [_read_hand(i, hands[i], previous, f.time, f.dt, level) for i in range(2)]
    return f


# -- helpers that build wait()'s dict (tests, and pretend controllers) --------------------------


def hand_dict(active=None, grip=None, aim=None, trigger=0.0, squeeze=0.0, stick=(0.0, 0.0), stick_click=False,
              primary=False, secondary=False, menu=False, joints=None, touch=None):
    """touch: the names touched (a list) or a dict name -> bool; None: no touch reported."""
    if active is None:
        active = grip is not None or aim is not None
    if touch is not None and not isinstance(touch, dict):
        touch = {name: name in touch for name in TOUCH_NAMES}
    return {
        "active": bool(active),
        "grip": grip,
        "aim": aim,
        "trigger": float(trigger),
        "squeeze": float(squeeze),
        "stick": tuple(stick),
        "stick_click": bool(stick_click),
        "primary": bool(primary),
        "secondary": bool(secondary),
        "menu": bool(menu),
        "joints": joints,
        "touch": dict(touch) if touch is not None else None,
    }


def frame_dict(time, head=None, left=None, right=None, render=True):
    return {
        "render": render,
        "time": float(time),
        "head": head,
        "hands": [left if left is not None else hand_dict(), right if right is not None else hand_dict()],
    }
