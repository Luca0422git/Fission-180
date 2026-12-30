# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR module's own API (Fission180XR, docs/superpowers/plans/2026-12-11-vr-port.md, C1) in a
real FreeCAD window, with a pretend headset.

Run by tools/fission180/xr_check.sh (stage 3a): FreeCAD on a virtual screen (GLX), Monado as
the OpenXR runtime (its simulated headset and its null compositor: no screen, no GPU), and the
module Fission180XR built for this machine (FISSION180_XR_PATH):

    FISSION180_SMOKE_OUT=/dir FISSION180_XR_PATH=/build/dir FreeCAD xr_api_gui.py

It drives the module directly, the way fission180/vr_view.py does (VR's own OpenGL context,
made current around every call), without any of Fission's VR app: a room built here with pivy
(a light and a 20 cm orange cube 60 cm in front of the head, at head height above the floor
info() gives; placed from the first head pose, then kept in front of the head, because Monado's
pretend head sways about 15 cm), and a Qt timer calling wait() and render() (render() in a
`finally` whenever wait() gave a frame).

It checks: start works; info() says what the session is like; frames arrive with every
documented key; the hands: with Monado's simulated controllers (xr_check.sh asks for them and
says so in FISSION180_XR_CONTROLLERS=simple) both are active with grip and aim poses, without
them both are inactive; status() counts the frames shown; the left eye sees the cube in its
middle; set_background() changes the colour behind it; haptic() answers; render() without a
frame does nothing; a frame whose render() was forgotten does not stall VR; stop() and a second
start (at half the picture size) work. The result: xr_api.json in FISSION180_SMOKE_OUT,
pictures beside it.
"""

import json
import math
import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h

OUT_DIR = os.environ.get("FISSION180_SMOKE_OUT") or App.getUserAppDataDir()
RESULT = os.path.join(OUT_DIR, "xr_api.json")
if os.environ.get("FISSION180_XR_PATH"):
    sys.path.insert(0, os.environ["FISSION180_XR_PATH"])
# Monado's simulated controllers in both hands ("simple": Khronos' simple controller), when
# xr_check.sh asked Monado for them; else the pretend headset has none.
CONTROLLERS = os.environ.get("FISSION180_XR_CONTROLLERS", "")
checks = []

HAND_KEYS = {"active", "grip", "aim", "trigger", "squeeze", "stick", "stick_click", "primary", "secondary",
             "menu", "touch", "joints"}
TOUCH_KEYS = {"trigger", "stick", "primary", "secondary", "thumbrest"}  # (capacitive touch: contract C1)
FRAME_KEYS = {"render", "time", "head", "hands"}
CUBE_M = 0.2  # the cube's side (metres)
CUBE_AHEAD_M = 0.6  # how far in front of the head it stands

# The loop's state: what the timer saw.
STATE = {
    "xr": None,
    "gl": None,
    "timer": None,
    "room": None,  # (root, light, place): the pivy room
    "frames": 0,  # wait() calls that gave a frame
    "renders": 0,  # of those, the ones that wanted pictures
    "waits": 0,
    "heads": 0,  # frames with a head pose
    "hands_seen": 0,  # frames with both controllers active, with grip and aim poses
    "problems": [],  # what was wrong with a frame dict (first few)
    "times": [],  # frame["time"], in order
    "first_frame": None,
    "first_head": None,
    "placed": "",
    "placed_first": "",
    "ended": "",  # why wait() / render() said VR is over
    "errors": [],  # exceptions in the loop
    "messages": [],  # non-empty messages wait() / render() gave
}


def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})
    print("[Fission 180] xr api %s: %s %s" % ("PASS" if ok else "FAIL", name, detail))


def finish():
    try:
        stop_vr()
    except Exception:
        pass
    with open(RESULT, "w") as handle:
        json.dump({"passed": bool(checks) and all(c["ok"] for c in checks), "checks": checks}, handle, indent=2)
    QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


def when(condition, fn, what, timeout_s=60.0):
    """Run the step fn once condition() is true: wait for the module's state (frames shown),
    never for a time (docs/fission180/dev/gui-tests.md, tools/fission180/check_waits.py). Only a
    hang reaches timeout_s: the check "waited for <what>" fails and fn runs anyway, so its own
    checks say what was seen."""
    end = time.monotonic() + timeout_s

    def step():
        try:
            fn()
        except Exception as exc:
            traceback.print_exc()
            check("no exception in %s" % fn.__name__, False, exc)
            finish()

    def look():
        try:
            ok = bool(condition())
        except Exception:
            ok = False
        if ok or time.monotonic() > end:
            if not ok:
                check("waited for %s" % what, False, "not within %d s" % timeout_s)
            step()
        else:
            h._later(h.POLL_MS, look)

    h._later(0, look)


def frames_since(n):
    """A condition: n more frames shown from now (or VR ended / the loop failed: no use waiting)."""
    mark = STATE["frames"]
    return lambda: STATE["frames"] >= mark + n or bool(STATE["ended"]) or bool(STATE["errors"])


class _Context:
    """VR's own OpenGL context, in the 3D views' share group (FreeCAD shares its GL contexts:
    Qt::AA_ShareOpenGLContexts), on an offscreen surface. (A copy of fission180/vr_view.py's
    _Context: this test drives the module without Fission's VR app.)"""

    def __init__(self):
        from PySide6 import QtGui

        share = QtGui.QOpenGLContext.globalShareContext()
        self.context = QtGui.QOpenGLContext()
        fmt = share.format() if share is not None else QtGui.QSurfaceFormat.defaultFormat()
        self.context.setFormat(fmt)
        if share is not None:
            self.context.setShareContext(share)
        if not self.context.create():
            raise RuntimeError("could not make an OpenGL context")
        self.surface = QtGui.QOffscreenSurface()
        self.surface.setFormat(self.context.format())
        self.surface.create()
        self.shared = share is not None and self.context.shareContext() is not None

    def makeCurrent(self):
        if not self.context.makeCurrent(self.surface):
            raise RuntimeError("could not make VR's OpenGL context current")

    def doneCurrent(self):
        self.context.doneCurrent()

    def destroy(self):
        try:
            self.surface.destroy()
        except Exception:
            pass
        self.context = None
        self.surface = None


# -- the room ------------------------------------------------------------------------------
def build_room():
    """Python's room, in room metres: a light, then an orange cube (placed once the first head
    pose is known)."""
    from pivy import coin

    root = coin.SoSeparator()
    light = coin.SoDirectionalLight()
    light.direction.setValue(0.2, -0.3, -1.0)
    root.addChild(light)
    place = coin.SoTransform()
    place.translation.setValue(0.0, -100.0, 0.0)  # (out of sight until placed)
    root.addChild(place)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(1.0, 0.5, 0.1)
    root.addChild(material)
    cube = coin.SoCube()
    cube.width = CUBE_M
    cube.height = CUBE_M
    cube.depth = CUBE_M
    root.addChild(cube)
    return root, light, place


def rotate(q, v):
    """v turned by the unit quaternion q = (x, y, z, w)."""
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx))


def place_cube(head):
    """The cube 60 cm in front of the head, at head height, turned to face it; the light from
    the head. The floor (info()["floor"]): the room's y = 0 when the headset knows it, else a
    guess 1.6 m under the head."""
    from pivy import coin

    _root, light, place = STATE["room"]
    position, orientation = head[:3], head[3:]
    fx, _fy, fz = rotate(orientation, (0.0, 0.0, -1.0))
    flat = math.hypot(fx, fz)
    if flat < 1e-3:
        fx, fz, flat = 0.0, -1.0, 1.0
    fx, fz = fx / flat, fz / flat
    at = (position[0] + fx * CUBE_AHEAD_M, position[1], position[2] + fz * CUBE_AHEAD_M)
    place.translation.setValue(*at)
    place.rotation.setValue(coin.SbVec3f(0, 1, 0), math.atan2(-fx, -fz))
    light.direction.setValue(fx, -0.3, fz)
    floor = STATE.get("floor") or "?"
    floor_y = 0.0 if floor == "headset" else position[1] - 1.6
    STATE["placed"] = "head at %s, floor (%s) at y=%.2f, cube at %s" % (
        tuple(round(c, 3) for c in position), floor, floor_y, tuple(round(c, 3) for c in at))


# -- what a frame must look like -----------------------------------------------------------
def is_pose(p, size=7):
    return isinstance(p, tuple) and len(p) == size and all(isinstance(c, float) for c in p)


def frame_problems(frame):
    """What is wrong with one frame dict (empty: nothing)."""
    bad = []
    if not isinstance(frame, dict):
        return ["not a dict: %r" % type(frame)]
    if set(frame) != FRAME_KEYS:
        bad.append("keys %s" % sorted(frame))
    if not isinstance(frame.get("render"), bool):
        bad.append("render %r" % frame.get("render"))
    if not isinstance(frame.get("time"), float):
        bad.append("time %r" % frame.get("time"))
    if frame.get("head") is not None and not is_pose(frame.get("head")):
        bad.append("head %r" % (frame.get("head"),))
    hands = frame.get("hands")
    if not isinstance(hands, list) or len(hands) != 2:
        return bad + ["hands %r" % (hands,)]
    for i, hand in enumerate(hands):
        if not isinstance(hand, dict) or set(hand) != HAND_KEYS:
            bad.append("hand %d keys %s" % (i, sorted(hand) if isinstance(hand, dict) else type(hand)))
            continue
        for key in ("active", "stick_click", "primary", "secondary", "menu"):
            if not isinstance(hand[key], bool):
                bad.append("hand %d %s %r" % (i, key, hand[key]))
        for key in ("trigger", "squeeze"):
            if not isinstance(hand[key], float) or not 0.0 <= hand[key] <= 1.0:
                bad.append("hand %d %s %r" % (i, key, hand[key]))
        stick = hand["stick"]
        if not (isinstance(stick, tuple) and len(stick) == 2 and all(isinstance(c, float) and -1.0 <= c <= 1.0 for c in stick)):
            bad.append("hand %d stick %r" % (i, stick))
        for key in ("grip", "aim"):
            if hand[key] is not None and not is_pose(hand[key]):
                bad.append("hand %d %s %r" % (i, key, hand[key]))
        touch = hand["touch"]
        if touch is not None and not (isinstance(touch, dict) and set(touch) == TOUCH_KEYS
                                      and all(isinstance(v, bool) for v in touch.values())):
            bad.append("hand %d touch %r" % (i, touch))
        joints = hand["joints"]
        if joints is not None and not (isinstance(joints, list) and len(joints) == 26
                                       and all(is_pose(j, 8) for j in joints)):
            bad.append("hand %d joints %r" % (i, joints))
    if isinstance(hands[1], dict) and hands[1].get("menu") is not False:
        bad.append("the right hand's menu is not False")
    return bad


# -- the frame loop ------------------------------------------------------------------------
def tick():
    """One timer step, as vr_view.py does it: wait(), look at the frame, render() in a finally
    whenever wait() gave a frame."""
    xr, gl = STATE["xr"], STATE["gl"]
    if xr is None or gl is None or STATE["ended"]:
        return
    try:
        gl.makeCurrent()
    except Exception as exc:
        STATE["errors"].append("makeCurrent: %s" % exc)
        return
    frame = None
    try:
        running, message, frame = xr.wait()
        STATE["waits"] += 1
        if message:
            STATE["messages"].append(message)
        if not running:
            STATE["ended"] = "wait(): %s" % message
        elif frame is None:
            STATE["timer"].setInterval(10)  # (waiting for the headset: no busy loop)
        else:
            STATE["timer"].setInterval(0)
            look_at(frame)
    except Exception as exc:
        STATE["errors"].append("%s: %s" % (type(exc).__name__, exc))
    finally:
        try:
            if frame is not None:
                running, message = xr.render()
                if message:
                    STATE["messages"].append(message)
                if not running:
                    STATE["ended"] = "render(): %s" % message
        except Exception as exc:
            STATE["errors"].append("render: %s: %s" % (type(exc).__name__, exc))
        finally:
            gl.doneCurrent()


def look_at(frame):
    STATE["frames"] += 1
    if STATE["first_frame"] is None:
        STATE["first_frame"] = frame
    if len(STATE["problems"]) < 5:
        for problem in frame_problems(frame):
            STATE["problems"].append(problem)
    if isinstance(frame, dict):
        if frame.get("render"):
            STATE["renders"] += 1
        if isinstance(frame.get("time"), float):
            STATE["times"].append(frame["time"])
        hands = frame.get("hands") or []
        if len(hands) == 2 and all(isinstance(hand, dict) and hand.get("active") and is_pose(hand.get("grip"))
                                   and is_pose(hand.get("aim")) for hand in hands):
            STATE["hands_seen"] += 1
        head = frame.get("head")
        if head is not None:
            STATE["heads"] += 1
            if STATE["first_head"] is None:
                STATE["first_head"] = head
                place_cube(head)
                STATE["placed_first"] = STATE["placed"]
            else:
                place_cube(head)  # (Monado's pretend head sways: the cube stays in front of it)


def start_vr(scale):
    """VR's GL context, the module's start() (resolution_scale as a keyword), the timer.
    (ok, message)."""
    from pivy import coin

    xr = STATE["xr"]
    gl = _Context()
    cache = int(coin.SoGLCacheContextElement.getUniqueCacheContext())
    root = STATE["room"][0]
    gl.makeCurrent()
    try:
        ok, message = xr.start(int(root.this), cache, resolution_scale=scale)
    finally:
        gl.doneCurrent()
    if not ok:
        gl.destroy()
        return ok, message
    STATE["gl"] = gl
    for key in ("frames", "renders", "waits", "heads", "hands_seen"):
        STATE[key] = 0
    STATE.update(problems=[], times=[], first_frame=None, first_head=None, placed_first="", ended="", errors=[],
                 messages=[])
    timer = QtCore.QTimer()
    timer.setInterval(0)
    timer.timeout.connect(tick)
    STATE["timer"] = timer
    timer.start()
    return ok, message


def pause_loop():
    timer = STATE.get("timer")
    if timer is not None:
        timer.stop()


def stop_vr():
    timer, STATE["timer"] = STATE.get("timer"), None
    if timer is not None:
        timer.stop()
        timer.deleteLater()
    gl, STATE["gl"] = STATE.get("gl"), None
    xr = STATE.get("xr")
    if xr is not None and gl is not None:
        gl.makeCurrent()  # (the eye textures belong to this context)
        try:
            xr.stop()
        finally:
            gl.doneCurrent()
        gl.destroy()


def with_gl(fn):
    """fn() with VR's GL context current (as Python must for every call but probe())."""
    gl = STATE["gl"]
    gl.makeCurrent()
    try:
        return fn()
    finally:
        gl.doneCurrent()


# -- pictures ------------------------------------------------------------------------------
def read_ppm(path):
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n", 3)
    w, hgt = (int(x) for x in parts[1].split())
    return w, hgt, parts[3]


def picture_facts(path):
    """Pixels of the cube (anything not the background) in the middle half of the picture, and
    green background pixels in all of it."""
    w, hgt, px = read_ppm(path)
    facts = {"pixels": w * hgt, "middle_cube": 0, "green": 0, "size": (w, hgt)}
    background = STATE.get("background", (5, 5, 8))
    for y in range(hgt):
        for x in range(w):
            i = (y * w + x) * 3
            r, g, b = px[i], px[i + 1], px[i + 2]
            if g > 200 and r < 60 and b < 60:
                facts["green"] += 1
            elif max(abs(r - background[0]), abs(g - background[1]), abs(b - background[2])) > 20:
                if w / 4 < x < 3 * w / 4 and hgt / 4 < y < 3 * hgt / 4:
                    facts["middle_cube"] += 1
    return facts


def save_png(ppm, name):
    try:
        from PySide import QtGui

        QtGui.QImage(ppm).save(os.path.join(OUT_DIR, name))
    except Exception:
        pass


# -- the steps -----------------------------------------------------------------------------
def run():
    try:
        import Fission180XR as xr
    except Exception as exc:
        check("this build has the VR module", False, exc)
        return finish()
    check("this build has the VR module", True, sys.path[0])
    STATE["xr"] = xr
    App.newDocument("XrApi")  # (a 3D view exists, as when Fission starts VR)

    probe = xr.probe()
    check("probe() finds the pretend headset", isinstance(probe, tuple) and len(probe) == 2 and probe[0] is True
          and isinstance(probe[1], str), probe)
    check("info() is {} before start", xr.info() == {}, xr.info())
    check("render() before start does nothing", xr.render() == (True, ""), xr.render())
    w = xr.wait()
    check("wait() before start: not running, no frame", isinstance(w, tuple) and len(w) == 3 and w[0] is False
          and w[2] is None, w)

    STATE["room"] = build_room()
    ok, message = start_vr(1.0)
    check("start(root, cache, resolution_scale=1.0) works", ok, message)
    if not ok:
        return finish()
    info = with_gl(xr.info)
    STATE["info"] = info
    STATE["floor"] = info.get("floor")
    good = (isinstance(info, dict) and set(info) == {"runtime", "eye", "blend", "passthrough", "hand_tracking", "floor"}
            and isinstance(info["runtime"], str) and info["runtime"]
            and isinstance(info["eye"], tuple) and len(info["eye"]) == 2
            and all(isinstance(c, int) and c > 0 for c in info["eye"])
            and info["blend"] in ("opaque", "alpha", "additive")
            and isinstance(info["passthrough"], bool)
            and isinstance(info["hand_tracking"], bool) and info["floor"] in ("headset", "guess"))
    check("info() says runtime, eye size, blend, passthrough, hand tracking, floor", good, info)
    # Monado has no XR_FB_passthrough and blends nothing with a real room: not offered
    check("info()['passthrough'] says whether the real room can show (%s: %s)"
          % (info.get("runtime"), info.get("passthrough")),
          info.get("passthrough") == (info.get("blend") == "alpha"), info)
    r = with_gl(xr.render)
    check("render() before any wait() does nothing", r == (True, ""), r)
    when(lambda: (STATE["frames"] > 10 and bool(STATE.get("placed_first"))) or bool(STATE["ended"])
         or bool(STATE["errors"]), frames_arrive, "frames and the cube placed")


def frames_arrive():
    xr = STATE["xr"]
    check("no exception in the frame loop", not STATE["errors"], STATE["errors"][:3])
    check("VR keeps running", not STATE["ended"], STATE["ended"])
    check("frames arrive", STATE["frames"] > 10, "%d frames from %d waits, %d wanted pictures"
          % (STATE["frames"], STATE["waits"], STATE["renders"]))
    check("every frame has the documented keys and types", STATE["frames"] > 0 and not STATE["problems"],
          STATE["problems"] or STATE["first_frame"])
    times = STATE["times"]
    check("frame['time'] counts up, in seconds", len(times) > 2 and all(b > a for a, b in zip(times, times[1:]))
          and 0.0 < times[-1] - times[0] < 60.0, times[:2] + times[-1:])
    check("the head pose is there", STATE["heads"] > 0 and STATE["first_head"] is not None, STATE["first_head"])
    first = STATE["first_frame"] or {}
    hands = first.get("hands") or [{}, {}]
    seen = [(hand.get("active"), hand.get("grip"), hand.get("aim"), hand.get("joints")) for hand in hands]
    if CONTROLLERS:
        # (simple controllers: select is the trigger, no squeeze or stick, the menu on the left only)
        check("both simulated controllers are active, with grip and aim poses",
              STATE["hands_seen"] > 0 and STATE["hands_seen"] >= STATE["frames"] // 2,
              "%d of %d frames; first: %s" % (STATE["hands_seen"], STATE["frames"], seen))
        grips = [hand.get("grip") for hand in hands]
        check("the controllers are where Monado holds them (left of right, at hand height)",
              all(is_pose(g) for g in grips) and grips[0][0] < grips[1][0] and all(0.5 < g[1] < 2.5 for g in grips),
              grips)
    else:
        check("two hands (the pretend headset has no controllers: inactive)", len(hands) == 2
              and not any(hand.get("active") for hand in hands), seen)
    check("the cube is placed from the first head pose", bool(STATE.get("placed_first")), STATE.get("placed_first"))
    status = xr.status()
    shown = 0
    try:
        shown = int(status.split(" frames shown")[0].split()[-1])
    except Exception:
        pass
    check("status() counts the frames shown", "frames shown" in status and " late" in status and shown > 0, status)
    xr.snapshot(os.path.join(OUT_DIR, "xr-api-left.ppm"))  # (asks for the next picture)
    when(frames_since(5), cube_seen, "5 more frames (the picture asked for is kept)")


def cube_seen():
    xr = STATE["xr"]
    path = os.path.join(OUT_DIR, "xr-api-left.ppm")
    ok, message = xr.snapshot(path)
    check("the left eye's picture is kept", ok, message)
    if ok:
        facts = picture_facts(path)
        check("the eye sees the cube in its middle", facts["middle_cube"] > 150, facts)
        save_png(path, "xr-api-left.png")
    # (alpha 0: where the headset cannot show the real room it is ignored, the colour stays)
    STATE["green_alpha"] = 0.0 if not STATE["info"].get("passthrough") else 1.0
    xr.set_background(0.0, 1.0, 0.0, STATE["green_alpha"])
    xr.snapshot(os.path.join(OUT_DIR, "xr-api-discard.ppm"))  # (writes the picture kept before; keeps the next)
    when(frames_since(5), green_seen, "5 frames on green")


def green_seen():
    xr = STATE["xr"]
    path = os.path.join(OUT_DIR, "xr-api-green.ppm")
    ok, message = xr.snapshot(path)
    check("a picture after set_background(0, 1, 0)", ok, message)
    if ok:
        facts = picture_facts(path)
        check("set_background(0, 1, 0, alpha %g) makes the background green%s" % (
            STATE["green_alpha"], " (no passthrough here: the alpha is ignored)" if not STATE["green_alpha"] else ""),
            facts["green"] > facts["pixels"] / 2, facts)
        check("the cube is still in front of the green", facts["middle_cube"] > 150, facts)
        save_png(path, "xr-api-green.png")
    xr.set_background(0.02, 0.02, 0.03)
    for hand in (0, 1):
        buzz = with_gl(lambda: xr.haptic(hand, 0.1, 0.5))
        check("haptic(%d, 0.1, 0.5) answers with a bool" % hand, isinstance(buzz, bool), buzz)
    buzz = with_gl(lambda: xr.haptic(7, 0.1, 0.5))
    check("haptic() for a hand that does not exist says False", buzz is False, buzz)

    # (the Quest's own settings: the PC's headsets have none)
    told = with_gl(lambda: (xr.performance("cpu", "boost"), xr.performance("cpu", "nonsense"),
                            xr.declare_thread("renderer")))
    check("performance() and declare_thread() say False on a PC", told == (False, False, False), told)

    # A frame whose render() Python forgot: the next wait() ends it, VR goes on.
    pause_loop()
    gl = STATE["gl"]
    gl.makeCurrent()
    try:
        first = xr.wait()
        second = xr.wait()
        rendered = xr.render() if second[2] is not None else (True, "")
        again = xr.render()
    finally:
        gl.doneCurrent()
    check("a forgotten render() does not stall VR", first[0] and second[0] and rendered[0],
          (first[:2], second[:2], rendered))
    check("render() twice after one wait(): the second does nothing", again == (True, ""), again)
    STATE["timer"].start()
    STATE["frames_before"] = STATE["frames"]
    when(frames_since(5), still_running, "5 more frames after the forgotten render()")


def still_running():
    check("frames go on after that", STATE["frames"] > STATE["frames_before"] and not STATE["ended"],
          "%d -> %d %s" % (STATE["frames_before"], STATE["frames"], STATE["ended"]))
    xr = STATE["xr"]
    stop_vr()
    check("info() is {} after stop()", xr.info() == {}, xr.info())
    check("status() after stop() says so", "not running" in xr.status(), xr.status())
    w = xr.wait()
    check("wait() after stop(): not running, no frame", w[0] is False and w[2] is None, w)
    check("render() after stop() does nothing", xr.render() == (True, ""), xr.render())
    # (EXITING: the runtime asking the app to quit; Monado's session here was stopped by us)
    check("exit_asked() after our own stop(): False (the runtime did not ask to quit)",
          xr.exit_asked() is False, xr.exit_asked())
    when(lambda: True, second_start, "VR stopped")  # (stop() is done when it returns)


def second_start():
    xr = STATE["xr"]
    first_eye = STATE["info"]["eye"]
    STATE["first_head"] = None
    ok, message = start_vr(0.5)
    check("a second start() works (resolution_scale=0.5)", ok, message)
    if not ok:
        return finish()
    eye = with_gl(xr.info).get("eye", (0, 0))
    check("resolution_scale=0.5 halves the eye pictures", all(abs(e - round(f * 0.5)) <= 1 for e, f in zip(eye, first_eye)),
          "%s -> %s" % (first_eye, eye))
    when(lambda: STATE["frames"] > 10 or bool(STATE["ended"]) or bool(STATE["errors"]), second_frames,
         "frames the second time")


def second_frames():
    xr = STATE["xr"]
    check("frames arrive the second time", STATE["frames"] > 10 and not STATE["ended"] and not STATE["errors"],
          "%d frames %s %s" % (STATE["frames"], STATE["ended"], STATE["errors"][:3]))
    status = xr.status()
    check("status() the second time", "frames shown" in status and " 0 frames shown" not in status, status)
    if STATE["messages"]:
        print("[Fission 180] xr api: messages from wait() / render(): %s" % sorted(set(STATE["messages"]))[:5])
    stop_vr()
    finish()


def start():
    calm = h._calm()
    end = time.monotonic() + 120

    def look():
        main = Gui.getMainWindow()
        if main is not None and main.isVisible() and calm():
            when(lambda: True, run, "FreeCAD is up")
        elif time.monotonic() > end:
            check("FreeCAD started", False, h.busy())
            finish()
        else:
            h._later(h.POLL_MS, look)

    h._later(0, look)


start()
