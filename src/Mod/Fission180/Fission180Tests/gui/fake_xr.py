# SPDX-License-Identifier: LGPL-2.1-or-later
"""A pretend VR headset for tests: the compiled module Fission180XR's calls (the VR port's
contract C1, docs/superpowers/plans/2026-12-11-vr-port.md) in plain Python, so the whole VR app
(fission180/vr_view.py and its layers) runs in the normal GUI test harness without OpenXR, a
runtime or a headset:

    from Fission180Tests.gui import fake_xr
    from fission180 import vr_view
    xr = fake_xr.FakeXR()
    vr_view.XR_MODULE = xr          # vr_view takes this instead of Fission180XR

wait() gives frames (vr_input.frame_dict) with a head at HEAD, 72 a second of pretend time (the
first `waking` waits give no frame: the headset wakes up); the controllers are driven with
vr_input.TEST (Fission180Tests/gui/vr_drive.py). It draws nothing: snapshot() says so, so
picture checks are skipped when it is used (xr_check.sh's vr_gui.py looks at real pictures).

What it records, for the checks: every call (calls), frames begun / rendered, a render() without
a begun frame (stray_renders), frames begun inside a frame (nested: a modal dialog's event loop
inside a frame; each still gets its own render() here), a stop() while a frame was begun
(problems), the clear colour, the buzzes. blank_ends: the frames the real module would have ended
WITHOUT pictures (a black frame in the headset: its wait() ends a frame still begun that way,
xr_view.cpp Session::wait), i.e. every wait() while a frame is begun. end / end_exiting: the next
wait() ends the session, as the headset leaving (or, with end_exiting, as the runtime asking the
app to quit: exit_asked() then says so).

passthrough: the pretend headset can show the real room (as the Quest's XR_FB_passthrough layer):
info() then says "passthrough": True (blend "alpha"); False (the default) is a headset without it
(Monado, Virtual Desktop). A test may change it while VR runs (False: the headset lost its
cameras). keep_moving() / hold() / let_go(): as the real module's on a PC with the picture kept moving while
Fission computes: once that is on, a call that uses OpenGL (DRAWING) outside hold() ... let_go(), or
one of the two left over, is a problem. keeps=False: a headset where it does not work.
room_shown: what the real module would do at each render(): the room shows (the cameras
run) while passthrough and the background's alpha is under 1; room_frames counts those frames.
"""

import time

from fission180 import vr_input

HEAD = (0.0, 1.6, 0.0, 0.0, 0.0, 0.0, 1.0)  # standing, looking straight ahead (-Z)
HZ = 72.0
DRAWING = ("start", "wait", "render", "stop")  # the calls that use VR's OpenGL context
PACE_S = 0.004  # a real wait() blocks until the headset's next frame


class FakeXR:
    def __init__(self, waking=3, head=HEAD, passthrough=False, keeps=True):
        self.keeps = bool(keeps)  # the picture can be kept moving while Fission computes
        self.keep = False  # ... and is to be (keep_moving())
        self.marker = None  # ... with this file as its guard
        self.held = 0  # hold()s not let go of yet
        self.running = False
        self.passthrough = bool(passthrough)  # the headset can show the real room (XR_FB_passthrough)
        self.room_shown = False  # the real room shows now (the cameras run): passthrough, alpha under 1
        self.room_frames = 0
        self.waking = int(waking)
        self.head = tuple(head)
        self.root = None
        self.cache_context = None
        self.resolution_scale = None
        self.background = (0.02, 0.02, 0.03, 1.0)
        self.haptics = []  # (hand, seconds, amplitude)
        self.speeds = []  # ("cpu" or "gpu", level) asked of the headset, in order
        self.kinds = []  # what declare_thread() was told
        self.calls = []  # (name, time.monotonic()) of every call (the last 200)
        self.starts = self.stops = 0
        self.waits = 0  # every wait()
        self.idle = 0  # wait()s that gave no frame
        self.frames = 0  # frames begun (wait() gave one)
        self.renders = 0  # frames ended by render()
        self.stray_renders = 0  # render() without a begun frame
        self.problems = []  # contract broken by the caller
        self.begun = 0  # frames begun and not rendered yet (more than one: frames inside a frame)
        self.nested = 0  # wait()s that began a frame inside another (a modal dialog's event loop)
        self.blank_ends = 0  # wait()s while a frame was begun: the real module ends it with no pictures
        self.end = None  # a message: the next wait() says the session ended (the headset left)
        self.end_exiting = False  # ... and that end is the runtime asking the app to quit (EXITING)
        self.exiting = False  # exit_asked(): the last session ended with EXITING (until start())
        self.time = 0.0

    def _note(self, name):
        self.calls.append((name, time.monotonic()))
        del self.calls[:-200]
        if self.keep and name in DRAWING and self.held != 1:
            self.problems.append("%s() with the turn held %d times" % (name, self.held))

    # -- contract C1 ------------------------------------------------------------------------------
    def probe(self):
        self._note("probe")
        return True, "a pretend headset"

    def start(self, root_address, cache_context, resolution_scale=1.0):
        self._note("start")
        if not isinstance(root_address, int) or not isinstance(cache_context, int):
            raise TypeError("start(root_address: int, cache_context: int, resolution_scale: float)")
        if self.running:
            return False, "already running"
        self.running = True
        self.starts += 1
        self.root = root_address
        self.cache_context = cache_context
        self.resolution_scale = float(resolution_scale)
        self.end = None
        self.exiting = False
        self.room_shown = False
        return True, "VR session started on a pretend headset: 128x128 per eye, %s" % (
            "see-through (passthrough) possible" if self.passthrough else "no see-through")

    def wait(self):
        self._note("wait")
        if not self.running:
            return False, "not running", None
        self.waits += 1
        if self.begun:
            self.blank_ends += 1  # (the real module: endFrame without layers, then the new frame)
        if self.end is not None:
            message, self.end = self.end, None
            self.exiting, self.end_exiting = self.end_exiting, False
            self.running = False
            return False, message, None
        if self.waking > 0:
            self.waking -= 1
            self.idle += 1
            return True, "", None
        time.sleep(PACE_S)  # input pace: a headset's frame timing (wait() blocks until it is due)
        self.time += 1.0 / HZ
        if self.begun:
            self.nested += 1
        self.begun += 1
        self.frames += 1
        return True, "", vr_input.frame_dict(self.time, head=self.head)

    def render(self):
        self._note("render")
        if not self.begun:
            self.stray_renders += 1
            return True, ""
        self.begun -= 1
        self.renders += 1
        self.room_shown = self.passthrough and self.background[3] < 1.0  # (xr_view.cpp: endFrame, showRoom)
        self.room_frames += self.room_shown
        return True, ""

    def set_background(self, r, g, b, a=1.0):
        self._note("set_background")
        self.background = (float(r), float(g), float(b), float(a))

    def haptic(self, hand, seconds, amplitude):
        self._note("haptic")
        self.haptics.append((int(hand), float(seconds), float(amplitude)))
        return True

    def performance(self, domain, level):
        self._note("performance")
        self.speeds.append((str(domain), str(level)))
        return True

    def declare_thread(self, kind):
        self._note("declare_thread")
        self.kinds.append(str(kind))
        return True

    def keep_moving(self, on, marker=""):
        self._note("keep_moving")
        self.keep, self.marker = bool(on), str(marker)

    def keeping(self):
        if not self.running:
            return {}
        on = self.keep and self.keeps
        return {"on": on, "why": "" if on or not self.keep else "a pretend reason", "take_overs": 0, "frames": 0,
                "hold": True, "head": self.head}

    def hold(self):
        self.held += 1

    def let_go(self):
        self.held -= 1
        if self.held < 0:
            self.problems.append("let_go() without hold()")

    def info(self):
        self._note("info")
        if not self.running:
            return {}
        return {"runtime": "a pretend headset", "eye": (128, 128), "blend": "alpha" if self.passthrough else "opaque",
                "passthrough": self.passthrough, "hand_tracking": False, "floor": "headset"}

    def stop(self):
        self._note("stop")
        if self.running:
            self.stops += 1
        if self.begun:
            self.problems.append("stop() while a frame was begun (render() was not called)")
        self.running = False
        self.begun = 0
        self.room_shown = False  # (the real module frees the passthrough layer: the cameras stop)

    def status(self):
        self._note("status")
        return "a pretend headset: %d frames shown" % self.renders

    def exit_asked(self):
        self._note("exit_asked")
        return self.exiting

    def snapshot(self, path):
        self._note("snapshot")
        return False, "a pretend headset draws no pictures"
