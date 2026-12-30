# SPDX-License-Identifier: LGPL-2.1-or-later
"""The picture kept moving in VR while Fission computes (Luca, 2026-12-29: "when Fission is computing
something in the quest version, the whole program freezes, including the head tracking"), in a real
FreeCAD window with the real VR module and a pretend headset whose head moves.

Run by tools/fission180/xr_check.sh (stage 3c), as vr_gui.py is (3b). The module's second thread on
its own, with every frame it submits looked at: src/Mod/Fission180XR/tests/keeper_check.cpp. Here:
the whole VR app with it, Python and Qt included.

A  off by default on a PC; switched on (the VR page's setting), VR starts with it.
B  Fission away for 3 s between two frames: the second thread shows frames all the time, and the head
   in them moves; then VR goes on.
C  the same inside a frame (a layer that takes long), and a real computing (Part's booleans) that
   never gives Python free.
D  the working note (vr_feedback.busy: "Working on ...") and then a long work, outside a frame.
E  the ≡ menu's VR page shows the switch; off: at once, no second thread; on again: at once.
F  the last start ended while it was tried (the marker is still there): off, said once, VR runs as
   before; switched on by hand: on from the next start.
"""

import json
import os
import sys
import time

if os.environ.get("FISSION180_XR_PATH"):
    sys.path.insert(0, os.environ["FISSION180_XR_PATH"])

from Fission180Tests.gui import harness as h  # noqa: E402
from Fission180Tests.gui import vr_app_steps as va  # noqa: E402

RESULT = os.path.join(h.OUT_DIR, "vr_keep.json")
_harness_write = h._write
S = {}


def _write(partial):
    """The harness's result, and vr_keep.json for xr_check.sh once the run is finished."""
    _harness_write(partial)
    if partial:
        return
    with open(RESULT, "w", encoding="utf-8") as handle:
        json.dump({"passed": bool(h.checks) and all(c["ok"] for c in h.checks), "checks": h.checks}, handle, indent=2)


h._write = _write


def vv():
    return va.vv()


def kept():
    """What the module's second thread did so far (Fission180XR.keeping())."""
    return dict(vv().STATE["xr"].keeping())


def _away(seconds, work=None):
    """Fission busy for that long on this thread; what the second thread did meanwhile."""
    before, start = kept(), time.monotonic()
    heads = [before["head"]]
    if work is None:
        time.sleep(seconds)  # Fission computes, on purpose (the app under test)
    else:
        while time.monotonic() - start < seconds:
            work()
    after = kept()
    heads.append(after["head"])
    return {"s": time.monotonic() - start, "frames": after["frames"] - before["frames"],
            "times": after["take_overs"] - before["take_overs"], "on": after["on"], "why": after["why"],
            "moved": max(abs(a - b) for a, b in zip(heads[0][:3], heads[1][:3]))}


def _went_on(name, seen):
    # (Monado's pretend headset: 20 pictures a second; a busy test machine shows fewer)
    h.check("%s: the picture went on meanwhile" % name, seen["on"] and seen["times"] >= 1
            and seen["frames"] >= 8 * seen["s"], seen)
    h.check("%s: seen from where the head is then" % name, seen["moved"] > 0.0005, seen)


# -- A --------------------------------------------------------------------------------------------
def a_setting():
    import FreeCADGui as Gui

    from fission180 import vr_settings

    try:
        Gui.activateWorkbench("Fission180Workbench")
    except Exception:
        pass
    h.check("A this build has the VR module", vv().available() and vv().XR_MODULE is None, sys.path[0])
    h.check("A off by default on a PC", vr_settings.keep_moving() is False)
    vr_settings.set_keep_moving(True)
    h.new_errors()


def a_started():
    from fission180 import vr_settings

    state = vv().STATE
    h.check("A VR runs with the second thread", kept().get("on") is True and state["keep"], kept())
    h.check("A ... which uses the same OpenGL context on a PC: each call takes its turn", state["hold"] is True)
    h.check("A ... no marker left of the start", not os.path.exists(vr_settings.keep_moving_marker()))


def frames_more():
    va.mark()


frames_more.done = va.frames_since(5)
frames_more.done_what = "5 frames shown as always"


# -- B --------------------------------------------------------------------------------------------
def b_between():
    _went_on("B 3 s between two frames", _away(3.0))
    from fission180 import quest_gl, vr_settings

    # (Fission's own look at OpenGL through VR's context, while the second thread has it)
    strings = quest_gl.vr_gl_strings(quest_gl._strings)
    h.check("B ... OpenGL's strings are read through VR's context at once then", bool(strings), strings)

    h.check("B ... VR runs on", vv().running())
    S["marker"] = vr_settings.keep_moving_marker()


def b_after():
    h.check("B the marker of the first time is gone", not os.path.exists(S["marker"]))
    said = h.new_errors()
    h.check("B no warning", not said, said)


# -- C --------------------------------------------------------------------------------------------
class _Long:
    """A layer that takes long in one frame: asleep, then with Part's booleans."""

    name = "test_long"

    def __init__(self, work):
        self.work, self.seen = work, None

    def update(self, _ctx):
        if self.seen is None:
            self.seen = {}
            self.seen = _away(2.0, self.work)

    def close(self):
        pass


def _booleans():
    import Part

    ball = Part.makeSphere(20.0)
    for i in range(6):
        ball = ball.cut(Part.makeCylinder(2.0, 60.0, Part.Vertex(3.0 * i - 8.0, 0, -30).Point))
    return ball.Volume


def c_inside():
    S["long"] = _Long(None)
    vv().add_layer(S["long"])
    va.mark()


c_inside.done = lambda: bool(S["long"].seen) and vv().STATE["frames"] >= S["mark_c"] if S.get("mark_c") else _mark_c()
c_inside.done_what = "a frame that takes 2 s, then 5 more"


def _mark_c():
    if S["long"].seen:
        S["mark_c"] = vv().STATE["frames"] + 5
    return False


def c_compute():
    _went_on("C 2 s inside a frame", S["long"].seen)
    S["mark_c"] = None
    S["long"] = _Long(_booleans)
    vv().add_layer(S["long"])


c_compute.done = lambda: bool(S["long"].seen) and vv().STATE["frames"] >= S["mark_c"] if S.get("mark_c") else _mark_c()
c_compute.done_what = "a frame with 2 s of booleans, then 5 more"


def c_checked():
    _went_on("C 2 s of booleans inside a frame", S["long"].seen)
    said = h.new_errors()
    h.check("C no warning, VR runs", not said and vv().running(), said)


# -- D --------------------------------------------------------------------------------------------
def d_note():
    from fission180 import vr_feedback

    shown = vv().STATE["shown_now"]
    with vr_feedback.busy("Working on a long thing…"):
        said = vv().STATE["shown_now"] - shown
        seen = _away(1.5)
    h.check("D the working note was shown first", said == 1, said)
    _went_on("D 1.5 s after the working note", seen)


# -- E --------------------------------------------------------------------------------------------
def _menus():
    """The menus layer (vr_menus.MenusLayer) of the running VR."""
    return next(slot.layer for slot in vv().context().slots if slot.name == "menus")


def _page():
    """The ≡ menu's VR page as it is shown."""
    return _menus().state().get("vr") or {}


def _press():
    """The switch on the VR page, as the laser's click presses it."""
    _menus().menu.do(("keep_moving",))


def e_open():
    vv().context().open_panel.name = "menu"


e_open.done = lambda: _menus().menu.model is not None and _menus().menu.panel is not None
e_open.done_what = "the ≡ menu"


def e_page():
    _menus().menu.do(("vr_page",))
    va.mark()


e_page.done = lambda: _page().get("keep_moving") is not None and va.frames_since(5)()
e_page.done_what = "its VR page"


def e_off():
    image = _menus().menu.panel.image
    image.save(os.path.join(h.OUT_DIR, "vr_keep-page.png"))
    h.check("E the VR page has the switch, on", _page().get("keep_moving") is True, _page())
    _press()
    h.check("E off: at once", kept()["on"] is False and not vv().STATE["hold"], kept())
    va.mark()


e_off.done = va.frames_since(5)
e_off.done_what = "5 frames without the second thread"


def e_on():
    seen = _away(0.5)
    h.check("E ... no second thread then", seen["times"] == 0 and seen["frames"] == 0, seen)
    _press()
    h.check("E on again: at once", kept()["on"] is True and vv().STATE["hold"], kept())
    va.mark()


e_on.done = va.frames_since(5)
e_on.done_what = "5 frames with it"


def e_checked():
    _went_on("E on again: 1 s", _away(1.0))
    said = h.new_errors()
    h.check("E no warning", not said, said)


# -- F --------------------------------------------------------------------------------------------
def f_stop():
    vv().stop()
    h.check("F VR stopped, the turns too", not vv().running() and not vv().STATE["hold"])
    with open(S["marker"], "w", encoding="utf-8") as handle:  # (as after a crash)
        handle.write("x")
    vv().start()


f_stop.done = lambda: vv().running() and va.frames() >= 5
f_stop.done_what = "VR started again after a crash"


def f_said():
    from fission180 import vr_messages, vr_settings, vr_settings_core

    texts = [entry[2] for entry in vr_messages.history()]
    h.check("F after a crash it is off", kept()["on"] is False and not vv().STATE["hold"]
            and not vr_settings.keep_moving(), kept())
    h.check("F ... said once, in plain words", texts.count(vr_settings_core.KEEP_MOVING_CRASHED) == 1, texts[:3])
    h.check("F ... the marker is taken away", not os.path.exists(S["marker"]))
    seen = _away(0.5)
    h.check("F ... VR as before", seen["frames"] == 0 and vv().running(), seen)
    _press()
    texts = [entry[2] for entry in vr_messages.history()]
    h.check("F switched on by hand: from the next start, said", vr_settings.keep_moving()
            and vr_settings_core.KEEP_MOVING_NEXT in texts, texts[:3])
    h.new_errors()
    vv().stop()
    vv().start()


f_said.done = lambda: vv().running() and va.frames() >= 5
f_said.done_what = "VR started once more"


def f_checked():
    _went_on("F on again: 1 s", _away(1.0))
    vv().stop()
    h.check("F VR stopped", not vv().running())
    said = h.new_errors()
    h.check("F no warning", not said, said)


STEPS = [a_setting, va.a_design, va.a_ready, va.b_start, a_started, frames_more, b_between, frames_more, b_after,
         c_inside, c_compute, c_checked, frames_more, d_note, frames_more, e_open, e_page, e_off, e_on, e_checked, frames_more,
         f_stop, f_said, f_checked]

for step in STEPS:
    # (upper bounds only: beside other work the pretend headset shows a picture every few seconds)
    step.timeout_s = max(120, getattr(step, "timeout_s", 0))

h.run("vr_keep", STEPS, paced_by="state")
