# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pretend controllers for the VR tests: vr_input.TEST replaces what the headset says about the
hands, frame by frame, from a little script.

    hands = vr_drive.Hands()
    vr_input.TEST = hands
    hands.then(3, right=dict(at=(0.25, -0.3, -0.35)))             # 3 frames: the right hand there
    hands.then(3, right=dict(squeeze=1.0))                        # then squeezing (it holds on)
    hands.then(5, right=dict(at=(0.35, -0.25, -0.35)))            # then moved, still squeezing
    ... h.wait_for(hands.done, "the pretend hands' script")

Each step changes some of a hand's state (at: the grip and aim position, metres from the head;
turn: the grip and aim turn, a quaternion (x, y, z, w), straight ahead when left out;
trigger / squeeze 0..1; primary / secondary / menu / stick_click; active; tracked: a bare hand
seen by hand tracking instead of a controller, with pinch True / False) and holds it for its
number of frames; what a step does not change stays as it was, also after the script ends. A
hand with no `at` yet is not there (inactive). Grip and aim point straight ahead (-Z), level.
shake = True: the right hand trembles, and closing its trigger turns it (vr_shake.py).
Frames are counted as the VR app reads them, so a step of 60 frames is 60 / 72 s of the pretend
headset's time, whatever the machine's speed: the frames the script drives carry that time
(HZ a second), also from a real OpenXR runtime (Monado in tools/fission180/xr_check.sh), whose
frames otherwise carry the real clock's. There, at 7 pictures a second, s5_double's two trigger
presses 4 frames apart were 0.57 s apart: slower than Qt's double-click time, two clicks.
"""

import math

from fission180 import vr_input, vr_math

HZ = 72.0  # the pretend headset's frames a second (fake_xr's)

KEYS = ("at", "turn", "trigger", "squeeze", "primary", "secondary", "menu", "stick", "stick_click", "active",
        "tracked", "pinch")


def joints_at(pose, pinch):
    """A tracked bare hand (XR_EXT_hand_tracking's 26 joints) at pose: the palm there, the
    wrist behind it, the index knuckle ahead, the thumb and index tips together (pinch) or 5 cm
    apart."""
    x, y, z = pose[:3]

    def at(dx, dy, dz):
        return (x + dx, y + dy, z + dz, 0.0, 0.0, 0.0, 1.0, 0.01)

    joints = [at(0.0, 0.0, 0.0)] * 26
    joints[vr_input.WRIST] = at(0.0, 0.0, 0.08)
    joints[vr_input.INDEX_PROXIMAL] = at(0.0, 0.0, -0.03)
    joints[vr_input.THUMB_TIP] = at(-0.02, 0.0, -0.05)
    joints[vr_input.INDEX_TIP] = at(-0.015 if pinch else 0.03, 0.0, -0.05)
    return joints


class Hands:
    def __init__(self):
        self.state = [{}, {}]
        self.script = []  # [frames left, left changes, right changes]
        self.frames = 0  # frames seen
        self.head = None  # the head's position in the last frame
        # where the hands are measured from: the head's first position, then kept (Monado's
        # simulated head sways by several cm; hands that followed it would move on their own)
        self.anchor = None
        self.time = None  # the pretend headset's time of the last frame (s)
        self.shake = False  # the right hand shakes and its trigger jumps (vr_shake.py)
        self._pulled = None  # (shaking) when the finger began to close the trigger

    def then(self, frames, left=None, right=None):
        for changes in (left, right):
            for key in changes or {}:
                if key not in KEYS:
                    raise KeyError(key)
        self.script.append([max(int(frames), 1), dict(left or {}), dict(right or {}), False])
        return self

    def done(self):
        """The script has run (every step held its frames)."""
        return not self.script

    def clear(self):
        self.script = []
        self.state = [{}, {}]

    def _hand(self, state, head):
        if "at" not in state or not state.get("active", True):
            return vr_input.hand_dict()
        dx, dy, dz = state["at"]
        turn = tuple(state.get("turn") or (0.0, 0.0, 0.0, 1.0))
        pose = (head[0] + dx, head[1] + dy, head[2] + dz) + turn
        if state.get("tracked"):  # a bare hand (hand tracking), no controller
            return vr_input.hand_dict(active=False, joints=joints_at(pose, state.get("pinch", False)))
        return vr_input.hand_dict(
            active=True, grip=pose, aim=pose, trigger=state.get("trigger", 0.0),
            squeeze=state.get("squeeze", 0.0), stick=state.get("stick", (0.0, 0.0)),
            stick_click=state.get("stick_click", False), primary=state.get("primary", False),
            secondary=state.get("secondary", False), menu=state.get("menu", False))

    def _shaken(self, state):
        """The right hand's state with a real hand's shake, at this frame's time."""
        from Fission180Tests.gui import vr_shake

        out = dict(state)
        if "at" not in state:
            return out
        if state.get("trigger", 0.0) <= 0.0:
            self._pulled = None if self._pulled is None or self.time - self._pulled > 0.3 else self._pulled
        elif not self._was_pulled:
            self._pulled = self.time
        self._was_pulled = state.get("trigger", 0.0) > 0.0
        since = self.time - self._pulled if self._pulled is not None else -1.0
        yaw, pitch = vr_shake.aim(self.time, since)
        turn = tuple(state.get("turn") or (0.0, 0.0, 0.0, 1.0))
        for axis, degrees in ((1, yaw), (0, pitch)):
            half = math.radians(degrees) / 2.0
            small = [0.0, 0.0, 0.0, math.cos(half)]
            small[axis] = math.sin(half)
            turn = vr_math.qmul(turn, tuple(small))
        out["turn"] = turn
        out["at"] = tuple(a + b for a, b in zip(state["at"], vr_shake.place(self.time)))
        if self._was_pulled:
            out["trigger"] = state["trigger"] * vr_shake.pull(since)
        return out

    _was_pulled = False

    def __call__(self, frame_dict):
        self.frames += 1
        head = frame_dict.get("head") or (0.0, 1.6, 0.0, 0.0, 0.0, 0.0, 1.0)
        self.head = tuple(head[:3])
        if self.anchor is None:
            self.anchor = tuple(head[:3])
        if self.script:
            step = self.script[0]
            if not step[3]:  # its first frame: the changes take effect
                self.state[0].update(step[1])
                self.state[1].update(step[2])
                step[3] = True
            step[0] -= 1
            if step[0] <= 0:
                self.script.pop(0)
        out = dict(frame_dict)
        # (the first frame keeps the runtime's time; then 1 / HZ a frame)
        self.time = float(frame_dict.get("time") or 0.0) if self.time is None else self.time + 1.0 / HZ
        out["time"] = self.time
        right = self._shaken(self.state[1]) if self.shake else self.state[1]
        out["hands"] = [self._hand(self.state[0], self.anchor), self._hand(right, self.anchor)]
        return out
