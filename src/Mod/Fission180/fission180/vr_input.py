# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reading the headset's controllers and hands once per frame (the VR port's contract C3,
docs/superpowers/plans/2026-12-11-vr-port.md).

Fission180XR.wait() hands Python a plain dict each frame (where the head and the controllers
are, every button). read() turns it into a Frame that the rest of VR asks simple questions:
"is the right trigger down?", "did A go down THIS frame?", "how long has ≡ been held?".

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

The right controller's A ("primary", RIGHT_CLICK) is the right mouse button, in the 3D view and on
the panels (Luca, 2026-12-13: "I propose the A button to be the right click"). B ("secondary",
ESC_SHIFT) has two jobs (Luca, 2026-12-14): a TAP (pressed and let go quickly, with no click in
between) is the Esc key; HELD while the trigger or A clicks, the click carries Shift (it adds to
the selection, as Shift-click does on the PC). Tap tells a tap from a hold, shift() says when a
click carries Shift; vr_buttons sends the Esc, vr_pointer and vr_panels add the Shift. The LEFT
controller's trigger (SHIFT) held while no left-hand panel is open is Shift too (vr_app_core.
shift_held, the VR round 4); with a panel open it backs out of it (vr_app_core.next_panel), as a
tap of B does then (vr_buttons: no Esc while one of VR's own panels is open).

Touch (Hand.touched, the Quest controllers' capacitive sensors: a thumb or finger resting on a
control without pressing it): "trigger", "stick", "primary", "secondary", "thumbrest", from the
frame dict's hand["touch"] (a name missing, or no "touch" at all: not touched).

Hand.grip and Hand.aim are the headset's own poses, unsmoothed: the drawn controllers are exactly
where the hands are (moved by FIT, the same for grip and aim: where the runtime reports the
controllers against where they are, vr_settings_core.controller_fit_m). Smoothing is WEIGHT on what follows the hands (Luca, 2026-12-13: "Instead of
the controllers being smoothed, the workspace should lag behind the movement of the controller.
Same thing with the pointer"): the world (vr_math.WorldGrab) and the laser's direction
(vr_math.SteadyDirection: its weight falls as the hand turns faster), by the VR setting
vr_settings.smoothing().

Pure Python (no Qt, no FreeCAD): unit tested in Fission180Tests/unit/test_vr_input.py. Tests
of the whole VR app drive pretend controllers with TEST and the helpers frame_dict / hand_dict.
"""

from . import vr_math as m

BUTTONS = ("trigger", "squeeze", "primary", "secondary", "menu", "stick", "pinch")
RIGHT_CLICK = "primary"  # the right controller's A: the right mouse button (vr_pointer, vr_panels)
ESC_SHIFT = "secondary"  # the right controller's B: tapped, Esc; held while clicking, Shift
TAP_S = 0.4  # a tap of B is shorter than this (Qt's double-click time when it says one: tap_s())
SHIFT = "trigger"  # the LEFT controller's trigger held, no left-hand panel open: Shift (vr_app_core)
PRESS, LET_GO = 0.55, 0.35  # trigger / grip dead band
PINCH_CLOSE, PINCH_OPEN = 0.020, 0.035  # metres between thumb tip and index tip
MAX_DT = 0.1  # seconds: a long pause (the headset off) never makes one huge step

# XR_EXT_hand_tracking's joints (XrHandJointEXT order) used here
PALM, WRIST, THUMB_TIP, INDEX_PROXIMAL, INDEX_TIP = 0, 1, 5, 7, 10

# Tests: a function f(frame_dict) -> frame_dict applied before reading (pretend controllers).
TEST = None
LAST_ERROR = None  # what the TEST function raised last (it is then ignored)

TOUCH_NAMES = ("trigger", "stick", "primary", "secondary", "thumbrest")

# A controller's grip and aim moved by this shift (metres, in the RIGHT hand's grip space: +X right,
# +Y back, -Z up the handle; the left hand's mirrored), the same room shift for both: Virtual
# Desktop reports the Quest 3's controllers about 2 cm down the handle (Luca, 2026-12-13). vr_view
# sets it (vr_settings_core.controller_fit_m); tracked hands are not moved.
FIT = (0.0, 0.0, 0.0)


def _fit(hand):
    fit = FIT
    if hand.grip is None or not any(fit):
        return
    shift = m.qrot(hand.grip[1], (-fit[0] if hand.index == 0 else fit[0], fit[1], fit[2]))
    hand.grip = (m.add(hand.grip[0], shift), hand.grip[1])
    if hand.aim is not None:
        hand.aim = (m.add(hand.aim[0], shift), hand.aim[1])


class Hand:
    """One hand this frame. index: 0 left, 1 right. source: "controller", "hand" (tracked hand,
    no controller) or None (not seen). grip / aim: poses in the room or None; the laser starts at
    aim and goes along vr_math.forward(aim[1])."""

    def __init__(self, index):
        self.index = index
        self.source = None
        self.grip = None
        self.aim = None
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


def _read_hand(index, d, previous, time):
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
        _fit(hand)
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
    return hand


class Tap:
    """Tells a TAP of a button from a HOLD, frame by frame (B on the right controller:
    ESC_SHIFT). A tap is the button let go less than tap_s seconds after it went down, with no
    click (the trigger or A, RIGHT_CLICK, going down) while it was down: a hold used as Shift
    for a click is never also an Esc. update(hand, tap_s) answers True in the frame a tap ends."""

    CLICKS = ("trigger", RIGHT_CLICK)

    def __init__(self, button=ESC_SHIFT):
        self.button = button
        self.clicked = False  # a click came while the button was down

    def update(self, hand, tap_s=TAP_S):
        if hand is None:
            self.clicked = False
            return False
        if hand.pressed(self.button):
            self.clicked = False
        if hand.down(self.button) and any(hand.pressed(name) for name in self.CLICKS):
            self.clicked = True
        if hand.released(self.button):
            tapped = not self.clicked and hand.held_before(self.button) < float(tap_s)
            self.clicked = False
            return tapped
        return False


def shift(hand, before=False, holding=False):
    """True when the clicks of this frame carry Shift: B (ESC_SHIFT) is held, or it was in the
    frame before (before) and a button pressed with it is still down (holding): a click that
    began with Shift ends with it, also when B is let go a moment before the trigger."""
    if hand is not None and hand.down(ESC_SHIFT):
        return True
    return bool(before and holding)


def tap_s():
    """How short a tap of B is: Qt's double-click time (the system's), else TAP_S. Never raises."""
    try:
        from .compat import QtWidgets

        if QtWidgets.QApplication.instance() is None:
            return TAP_S
        ms = QtWidgets.QApplication.doubleClickInterval()
        return ms / 1000.0 if ms and ms > 0 else TAP_S
    except Exception:
        return TAP_S


def read(frame_dict, previous=None):
    """The Frame for Fission180XR.wait()'s dict; previous is the Frame before (None at the
    start), for "went down this frame" and dt."""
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
    f.hands = [_read_hand(i, hands[i], previous, f.time) for i in range(2)]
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
