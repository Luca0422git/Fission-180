# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR (beta): the design in a VR headset, at true size, and (step by step) designing in it
(made on the experimental-vr branch, on the main line as a beta since 0.1.0-beta.4.5.0: vr_beta;
the VR port's contracts C1 and C4, docs/superpowers/plans/2026-12-11-vr-port.md).

Luca (2026-12-10): "a button in the view workspace that launches Fission in openxr and allows
me to view the bodies ive created in VR" ... (2026-12-11, the full port) "the left controller is
a paint palette", "the right trigger should be the LEFT click of the mouse", "grips move the
whole workspace". He uses a Meta Quest 3 through Virtual Desktop (its OpenXR runtime VDXR).

VR is a mode of its own: it starts with the VR command (UTILITIES > UTILITY > VR (beta)) or the View
workspace's VR button, and runs whatever workspace is shown (leaving View does not end it). It
shows the design in front: another design brought to the front (the ≡ menu's document tabs, New,
Open, or the desktop) is shown instead, at true size in front of you; with no design in front
(Home, the design closed) the world is empty until one is. While a flat page is the tab in front
(Home, a drawing, a schematic, a board; also with designs open behind it, as on the desktop) VR
shows it as a big screen in front of you instead, which the grips then move and resize in the
world's place (ctx.screen: vr_home, Luca 2026-12-14: "There's no home screen"; 2026-12-31: "allow
the user to move and resize the screen"); VR can start on Home too. It ends with the command or the button again, Esc in the View workspace, Close VR in its ≡ menu, or
the headset leaving the app.
The design shown closed (Luca, 2026-12-14: "Closing out of design freezes the whole program"): VR
lets go of its 3D view and scene as FreeCAD starts deleting it (a GUI document observer: before
its view providers go, not after), and shows what is in front now. Fission 180 closing (its
window's x, any quit) stops VR first (_hook_quit).
Bare hands (hand tracking) only move and zoom the world: the laser, the panels and the clicks
are the controllers' (Luca, 2026-12-11: "the full control of Fission will need controllers").

How it works, once per frame of the headset (a Qt timer, _tick):

1. Fission180XR.wait() (the compiled module, src/Mod/Fission180XR) waits for the headset's
   next frame and says where the head, the controllers and the hands are (a dict, contract C1);
   vr_input.read turns it into a Frame (which buttons went down this frame, how long held...);
2. the room (vr_room.Room: the floor grid, the design, the drawn controllers, the laser, the
   scale label) follows: the head light, the controllers, the grips moving the world;
3. the left hand's panel buttons: X, Y and a SHORT press of ≡ open or close their panel
   (ctx.open_panel), the left trigger backs out: the panel's owner steps back inside it first
   (OpenPanel.on_back: a fanned-out group of the Y palette folds back), else it closes; pulled
   with no panel open and held, it is Shift (ctx.shift, vr_app_core.shift_held; the VR round 4:
   pointer.set_vr_shift passes it on to the pointer's and the panels' events);
4. each LAYER (the other VR modules, in this order: vr_menus, vr_panels, vr_ai, vr_keypad,
   vr_keyboard, vr_pointer, vr_messages: the message line on the right controller, vr_feedback:
   the working note and the selection box, vr_buttons: B) does its part with ctx (the Context
   below). A module that is not there is skipped; one that raises is switched off for the rest
   of the session (one line in the report view) and VR keeps running;
5. the laser and the scale label are drawn, and Fission180XR.render() shows both eyes. A frame
   wait() began is ALWAYS ended with render(), whatever Python raised in between.

The grips (a controller's grip, or a tracked hand's pinch) move the whole world: one hand
carries it, both hands pulled apart or together zoom it (near true size it snaps to exactly 1:1,
with a short buzz). The world starts at true size in front of you; ctx.reset_world() puts it
back. While a flat page is in front they move its screen instead, and reset_world() that. Display only: nothing in the design changes from the grips, no undo step.

Smoothing (the VR setting, Strong by default) is WEIGHT (Luca, 2026-12-13: "the workspace should
lag behind the movement of the controller. Same thing with the pointer"): the drawn controllers
are exactly where the hands are, the world follows the grips with weight (vr_room: the grab's
weight) and the laser's direction follows the aim with weight (Laser). The laser as drawn is the
laser every layer uses: what it lights and what a trigger press picks is what you see.

Never lets an exception out of a command, timer or event handler.
"""

import time

import FreeCADGui as Gui

from . import busy, log, warn
from . import vr_app_core, vr_home_core, vr_input, vr_look, vr_scene, vr_settings, vr_settings_core, vr_speed
from . import vr_math as m
from .compat import QtCore, QtWidgets
from .i18n import tr

# Tests: the module that drives the headset (None: the real one, Fission180XR). A pretend
# headset (Fission180Tests/gui/fake_xr.py) runs the whole VR app without one.
XR_MODULE = None
# The VR modules that do their part each frame, in this order (each has layer(ctx) -> an
# object with name, update(ctx) and close()). vr_keyboard after the number pad (its fields come
# first). vr_feedback (the working note, the selection box) after the pointer: the box is drawn
# under the laser's end, known once the others have claimed it. vr_buttons last: B's tap is Esc
# for whatever the frame left open (a field typed into, a menu, the 3D view).
LAYER_MODULES = ["vr_menus", "vr_panels", "vr_ai", "vr_keypad", "vr_keyboard", "vr_pointer", "vr_messages",
                 "vr_feedback", "vr_buttons"]
# Tests: more layers, as functions(ctx) -> layer, after the modules' ones.
EXTRA_LAYERS = []
# QUEST HOOK (fission180/quest_mode.py sets it; False on a PC): VR is the only screen on the
# Quest, so start() works with no design in front too (an empty world until one is). Quest mode
# also makes sure vr_keyboard is in LAYER_MODULES (it is, on a PC too, since the VR round 4 merge)
# and guards toggle, Context.close_vr and _tell there.
EMPTY_START = False

# While the headset shows no frames (no picture wanted: the session is not running yet, or the
# headset sleeps): look again in 100 ms. 10 wake-ups a second instead of 50 (it was 20 ms); the
# first frame after the headset wakes up comes at most this much later.
IDLE_MS = 100
FOLLOW_EVERY_S = vr_home_core.FOLLOW_EVERY_S  # how often VR looks which design is in front
# How often VR asks the headset whether it can (still) show the real room (info()["passthrough"]:
# the Quest may refuse its cameras or lose them): every this many frames, half a second at 72 Hz.
PASSTHROUGH_CHECK_FRAMES = 36
STATUS_EVERY_S = 10.0  # how often the report view gets a status line (frames per second...)

PAGE_WORDS = {"home": "the Home page", "page": "the drawing, circuit or other flat page in front"}  # (the log's)  # no-tr

STATE = {
    "timer": None,
    "xr": None,
    "view": None,  # the 3D view shown in the headset
    "doc": None,  # the name of its design (VR ends when it closes)
    "gl": None,  # VR's own OpenGL context (_Context), made current around every call
    "ctx": None,  # the Context of the running session
    "watch": None,  # the document observer
    "gui_watch": None,  # the GUI document observer (a design's GUI about to be deleted)
    "watched": None,  # when the freeze watch was armed last (crashlog.watch; None: not armed)
    "in_frame": 0,  # frames between wait() and render() (a modal dialog's event loop inside a
    # frame runs frames in it); while one is, stop() waits for the frame's end
    "followed": 0.0,  # when VR last looked which design is in front
    "page": None,  # which flat page was in front then (page_in_front)
    "before_home": None,  # the design shown when Home came, with its world (vr_home_core.BeforeHome)
    "frames": 0,  # frames shown in this session
    "renders": 0,
    "last_status": 0.0,
    "status": "",
    "on_change": None,  # a function() View's button calls to follow (ticked / not)
    "showing": False,  # show_now() is drawing a frame
    "shown_now": 0,  # frames show_now() showed (tests)
    "begun": None,  # the frame the module has begun and not ended yet (_Begun), or None
    "speed": None,  # how fast the Quest runs (vr_speed.Speed)
    "keep": False,  # the picture is to be kept moving while Fission computes (as the module was told)
    "hold": False,  # the module's second thread uses this same OpenGL context (a PC): _call takes turns
}


# -- the module ---------------------------------------------------------------------------------
def _module():
    if XR_MODULE is not None:
        return XR_MODULE
    try:
        import Fission180XR  # noqa: F401  (src/Mod/Fission180XR, compiled)

        return Fission180XR
    except Exception as exc:
        warn("VR: the VR module is not in this build (%s)" % exc)
        return None


_AVAILABLE = {}


def available():
    """True when this build has the VR module (a headset is not needed to say so)."""
    if XR_MODULE is not None:
        return True
    if "found" not in _AVAILABLE:
        try:
            import importlib.util

            _AVAILABLE["found"] = importlib.util.find_spec("Fission180XR") is not None
        except Exception:
            _AVAILABLE["found"] = False
    return _AVAILABLE["found"]


def running():
    return STATE["timer"] is not None


def context():
    """The running session's Context (None when VR is off)."""
    return STATE["ctx"]


class _Context:
    """VR's own OpenGL context, in the 3D views' share group (FreeCAD shares its GL contexts:
    Qt::AA_ShareOpenGLContexts), on an offscreen surface. Not the 3D view's own context: VR
    never disturbs how the 3D view draws, and needs nothing of its widget (PySide may hold that
    one as a plain QWidget). OpenXR takes this context (Windows: its HDC / HGLRC; Linux: GLX).

    While STATE["hold"] (a PC with the picture kept moving) the module's second thread uses this
    context too: makeCurrent() takes the turn first, doneCurrent() gives it back (always call it)."""

    def __init__(self):
        from PySide6 import QtGui

        share = QtGui.QOpenGLContext.globalShareContext()
        self.context = QtGui.QOpenGLContext()
        fmt = share.format() if share is not None else QtGui.QSurfaceFormat.defaultFormat()
        self.context.setFormat(fmt)
        if share is not None:
            self.context.setShareContext(share)
        if not self.context.create():
            raise RuntimeError("could not make an OpenGL context")  # no-tr
        self.surface = QtGui.QOffscreenSurface()
        self.surface.setFormat(self.context.format())
        self.surface.create()
        self.shared = share is not None and self.context.shareContext() is not None
        self._current = QtGui.QOpenGLContext.currentContext
        self.held = None  # the VR module whose turn makeCurrent() took

    def makeCurrent(self):
        if self.held is None and STATE["hold"] and STATE["xr"] is not None:
            STATE["xr"].hold()  # (the second thread has left the context then)
            self.held = STATE["xr"]
        if self._current() is self.context:  # (still current: from wait() to render(), _call)
            return
        if not self.context.makeCurrent(self.surface):
            self._let_go()
            raise RuntimeError("could not make VR's OpenGL context current")  # no-tr

    def doneCurrent(self):
        try:
            self.context.doneCurrent()
        finally:
            self._let_go()

    def _let_go(self):
        xr, self.held = self.held, None
        if xr is not None:
            xr.let_go()

    def destroy(self):
        try:
            self.surface.destroy()
        except Exception:
            pass
        self.context = None
        self.surface = None


def _cache_context():
    """A Coin cache context of VR's own: Coin keeps its own display lists for VR's context
    (FreeCAD's 3D views each have their own too)."""
    try:
        from pivy import coin

        return int(coin.SoGLCacheContextElement.getUniqueCacheContext())
    except Exception as exc:
        warn("VR: a Coin cache context: %s" % exc)
        return 0


def _call(name, *args):
    """A call into the VR module with VR's OpenGL context current (as every call needs). After a
    wait() that began a frame it stays current until that frame's render() (one switch a frame
    instead of two: the app's part of the frame draws no OpenGL of its own); whatever makes
    another context current meanwhile (a desktop 3D view drawing) just costs one switch back
    then, as every call did before.

    STATE["hold"] (a PC with the picture kept moving while Fission computes): the module's second
    thread uses this same context whenever no call comes for a while. So a call that draws takes the
    turn with the context (_Context.makeCurrent) and never leaves it current between two calls; the
    others use no OpenGL and leave it alone. On the Quest the module has a context of its own and
    takes the turns by itself."""
    xr, gl = STATE["xr"], STATE["gl"]
    if xr is None:
        return None
    hold = STATE["hold"] and gl is not None
    if hold and name not in DRAWING_CALLS:
        return getattr(xr, name)(*args)
    keep = False
    if gl is not None:
        gl.makeCurrent()
    try:
        result = getattr(xr, name)(*args)
        keep = not hold and name == "wait" and _frame_begun(result)
        return result
    finally:
        if gl is not None and not keep:
            gl.doneCurrent()


DRAWING_CALLS = ("start", "wait", "render", "stop", "snapshot")  # the module's calls that use OpenGL


def _keep_moving(xr, on, marker):
    """Tells the module whether its second thread keeps the picture moving while Fission computes
    (before start(), or while VR runs). An older module, or a pretend one, cannot."""
    tell = getattr(xr, "keep_moving", None)
    STATE["keep"] = bool(on) and callable(tell)
    if callable(tell):
        tell(bool(on), str(marker))
    _follow_keeping(xr)


def _follow_keeping(xr):
    """Whether _call takes turns with the module's second thread. Before VR runs: yes, when it is to
    keep the picture moving (keeping() says nothing yet)."""
    said = getattr(xr, "keeping", dict)() if STATE["keep"] else {}
    STATE["hold"] = bool(STATE["keep"] and callable(getattr(xr, "hold", None))
                         and said.get("on", True) and said.get("hold", True))


def _module_said(message):
    """What the module says with a frame while VR goes on (the picture is not kept moving, why)."""
    if message:
        log("VR: %s" % message)


def _frame_begun(waited):
    """wait()'s answer (alive, message, frame or None) began a frame: its render() follows
    (vr_app_core.frame_step)."""
    try:
        return waited[2] is not None
    except Exception:
        return False


# -- what the layers get: the Context -------------------------------------------------------------
class Laser:
    """The right controller's laser this frame (room space), as drawn: every layer uses it, so
    what the laser lights and what a trigger press picks is what you see. origin: the right aim
    pose's position (on the drawn controller); direction: where the aim points, followed with
    the smoothing's weight (vr_math.SteadyDirection: heavy while the hand is nearly still, so its
    tremor does not shake the laser, light when it turns fast, so a big move does not lag);
    both None when the right hand is not seen. distance: where the drawn laser ends (metres;
    DEFAULT_DISTANCE unless a layer claimed it). claimed: None, or the name of the layer that
    owns the laser this frame (a panel it hits); the pointer acts only when nothing claimed it."""

    DEFAULT_DISTANCE = 3.0

    def __init__(self):
        self.origin = None
        self.direction = None
        self.distance = self.DEFAULT_DISTANCE
        self.claimed = None
        self._swing = m.SteadyDirection()
        self._place = m.SteadyPoint()
        self._pull = m.PullHold()

    def aim(self, pose, dt=0.0, weight=0.0, trigger=0.0):
        """A new frame: the laser from this aim pose (or none), nobody owns it. dt: seconds since
        the frame before; weight: the laser's at rest (seconds; 0: exactly where the aim points).
        trigger: how far the trigger is pulled (0..1): while the finger closes it the laser stays
        where it was, so the click lands where the person saw it (vr_math.PullHold)."""
        self.claimed = None
        self.distance = self.DEFAULT_DISTANCE
        if pose is None:
            self._swing.update(None, dt, weight)  # (the next aim starts afresh, no sweep from before)
            self._place.update(None, dt, weight)
            self._pull.update(None, None, None, 0.0, dt)
            self.origin = self.direction = None
        else:
            hand = m.forward(pose[1])
            origin = self._place.update(pose[0], dt, weight)
            direction = self._swing.update(hand, dt, weight)
            self.origin, self.direction = self._pull.update(
                origin, direction, hand, trigger if weight > 0.0 else 0.0, dt)

    def claim(self, name, distance):
        """A layer takes the laser (it hits something of its own `distance` metres away).
        The first layer to claim it this frame keeps it (the layers' order is their priority:
        menus, panels, keypad, pointer); the same layer may claim again (a nearer spot).
        True when the laser is (now) this layer's."""
        if self.claimed is not None and self.claimed != name:
            return False
        self.claimed = name
        try:
            self.distance = max(float(distance), 0.0)
        except (TypeError, ValueError):
            pass
        return True


class OpenPanel:
    """The one left-hand panel that is open: name is None, "x" (browser + timeline), "y"
    (toolbar palette) or "menu" (≡). open(name) / close() / toggle(name). It compares equal
    to its name (ctx.open_panel == "x", ctx.open_panel == None), and is false when nothing is
    open; read .name for the plain value.

    The left trigger backs out (Luca's drafts): the layer that draws a panel can say
    on_back(name, fn); with that panel open, the left trigger first asks fn(), which steps back
    inside the panel and answers True (the Y palette folds a fanned-out group back: the panel
    stays open), or False (nothing to step back from: the panel closes, as before)."""

    def __init__(self):
        self.name = None
        self._backs = {}

    def on_back(self, name, fn):
        self._backs[name] = fn

    def back(self, name=None):
        """The left trigger with panel `name` (the open one) open: True when its owner stepped
        back inside it. Never raises (a failing owner: one warning, the panel closes)."""
        name = self.name if name is None else name
        fn = self._backs.get(name)
        if fn is None:
            return False
        try:
            return bool(fn())
        except Exception as exc:
            warn("VR: the left trigger in the %s panel: %s" % (name, exc))
            return False

    def open(self, name):
        self.name = name

    def close(self):
        self.name = None

    def toggle(self, name):
        self.name = None if self.name == name else name

    def __eq__(self, other):
        if isinstance(other, OpenPanel):
            return self.name == other.name
        return self.name == other

    def __ne__(self, other):
        return not self.__eq__(other)

    __hash__ = None

    def __bool__(self):
        return self.name is not None

    def __repr__(self):
        return "OpenPanel(%r)" % (self.name,)


class Context:
    """What every layer gets each frame (contract C4):

    frame        the vr_input.Frame of this frame (head, hands, buttons)
    view         the FreeCAD 3D view shown in VR
    room         the vr_room.Room (root, overlay, left, right, world_node, ...)
    world        the vr_math.World (where the design is in the room, its scale; 1.0 true size)
    laser        Laser: origin, direction, distance, claimed, claim(name, distance)
    open_panel   OpenPanel: the one left-hand panel open (None, "x", "y", "menu");
                 on_back(name, fn): the left trigger steps back inside that panel first
    shift        True while the left trigger, pulled with no panel open, is held: Shift for the
                 right trigger's clicks (vr_app_core.shift_held; passed on: pointer.set_vr_shift)
    settings     the vr_settings module (background_rgb(), keying(), skybox(), smoothing(),
                 SKYBOXES, SMOOTHING_LEVELS, BACKGROUNDS (colour presets), resolution_scale() ...)
    info         Fission180XR.info() (runtime, eye size, blend, passthrough, hand tracking, floor;
                 its passthrough followed while VR runs: follow_headset)
    keying       True while the void shows the green-screen colour (for Virtual Desktop to key out)
    passthrough  True while the real room shows behind the design (the headset's cameras: the
                 void is see-through, the skybox and the floor grid are not drawn)
    passthrough_available   the headset can show the real room (the ≡ menu offers Passthrough
                 only then)
    background   what the void shows now: (r, g, b) 0..255 (the green-screen colour while
                 keying, else vr_settings_core.VOID_RGB, a plain dark void; see-through while
                 passthrough)
    skybox       the skybox chosen (vr_settings.SKYBOXES' key; not drawn while keying or
                 passthrough)
    smoothing    the smoothing: "off", "normal" or "strong": the weight of the world and of the
                 laser (vr_settings_core.smoothing_weights); the controllers are never smoothed
    haptic(hand, seconds, amplitude)   a buzz (0 left, 1 right); True when it went out
    close_vr()   ends VR once this frame is shown
    screen       the big screen while a flat page is in front (vr_home.Screen: Home, a drawing, a schematic),
                 else None: the grips hold it instead of the design's world (vr_room)
    reset_world()   true size, in front of you again (with a screen in front: the screen, at its normal size)
    set_background(rgb)   a green-screen colour, (r, g, b) 0..255 (or a preset's key, "#rrggbb";
                 three floats all 0..1 are read as 0..1): remembered, keying on, shown at once.
                 None (or "off"): keying off, the plain dark void (the colour is kept)
    set_passthrough(on)   passthrough on (keying off) or off: remembered, shown at once
    apply_settings()   re-reads every VR setting (vr_settings) and applies it now: the void, VR's
                 own colours kept clear of the key colour (vr_look), the skybox, the smoothing.
                 Call it after changing a setting with vr_settings' set_... functions
    """

    def __init__(self, view, room, xr=None):
        self.frame = None
        self.view = view
        self.room = room
        self.world = room.world
        self.laser = Laser()
        self.screen = None  # (vr_home.Screen)
        self.open_panel = OpenPanel()
        self.shift = False  # the left trigger held as Shift (vr_app_core.shift_held)
        self.settings = vr_settings
        self.info = {}
        self.keying = False
        self.passthrough = False
        self.background = vr_settings_core.VOID_RGB
        self.skybox = vr_settings_core.DEFAULT_SKYBOX
        self.smoothing = vr_settings_core.DEFAULT_SMOOTHING
        self.closing = False
        self.slots = []  # the layers (vr_app_core.Slot), in order
        self.buzzes = []  # the last buzzes asked for: (hand, seconds, amplitude) (tests)
        self._xr = xr
        self._told = set()
        self._headset_check = PASSTHROUGH_CHECK_FRAMES

    @property
    def passthrough_available(self):
        return vr_settings_core.passthrough_available(self.info)

    @property
    def can_keep_moving(self):
        """The VR module can keep the picture moving while Fission computes (the VR page offers it)."""
        return callable(getattr(STATE["xr"], "keep_moving", None))

    @property
    def layers(self):
        """The layers still on, in order."""
        return [slot.layer for slot in self.slots if slot.on]

    def once(self, key, text):
        """A warning the report view gets once per session (a frame that fails every time)."""
        if key in self._told:
            return
        self._told.add(key)
        warn(text)

    def haptic(self, hand, seconds=0.05, amplitude=0.5):
        try:
            self.buzzes.append((int(hand), float(seconds), float(amplitude)))
            del self.buzzes[:-50]
            return bool(_call("haptic", int(hand), float(seconds), float(amplitude)))
        except Exception as exc:
            self.once("haptic", "VR: a buzz: %s" % exc)  # no-tr
            return False

    def close_vr(self):
        self.closing = True

    def reset_world(self):
        """The ≡ menu's Reset to true size: the big screen while one is in front (vr_home: its normal size,
        straight ahead of you again), else the design's world."""
        if self.screen is not None:
            try:
                self.screen.reset(self.frame.head if self.frame is not None else None)
            except Exception as exc:
                self.once("reset", "VR: the screen in front of you again: %s" % exc)  # no-tr
            return
        self.place_world()

    def place_world(self):
        """The design at true size in front of you."""
        try:
            head = self.frame.head if self.frame is not None else None
            if head is None:
                self.room.placed = False  # (placed at the next head pose)
                return
            self.room.place(head)
        except Exception as exc:
            self.once("reset", "VR: back to true size: %s" % exc)  # no-tr

    def fit_world(self, box):
        """Fit in VR: this box of the design ((x, y, z) least, most; mm) in front of you, at a size
        that suits looking at it. True when it was done."""
        head = self.frame.head if self.frame is not None else None
        if head is None or box is None:
            return False
        self.room.fit(head, box)
        return True

    def set_background(self, colour):
        try:
            off = colour is None or colour is False
            if isinstance(colour, str) and colour.strip().lower() in ("", "off", "none"):
                off = True
            if off:
                vr_settings.set_keying(False)
            else:
                vr_settings.set_background_rgb(colour)
                vr_settings.set_keying(True)
        except Exception as exc:
            self.once("background", "VR: the green-screen colour: %s" % exc)  # no-tr
        self.apply_settings()

    def set_passthrough(self, on):
        try:
            vr_settings.set_passthrough(bool(on))
        except Exception as exc:
            self.once("passthrough", "VR: the passthrough setting: %s" % exc)  # no-tr
        self.apply_settings()

    def follow_headset(self):
        """Every PASSTHROUGH_CHECK_FRAMES frames (after a frame was shown): whether the headset can
        (still) show the real room (info()["passthrough"]: the Quest's runtime may refuse its
        cameras, or lose them). A change is applied at once; passthrough lost while it showed is
        said on VR's message line (warning colour) and logged in the report view. Never raises."""
        try:
            self._headset_check -= 1
            if self._headset_check > 0:
                return
            self._headset_check = PASSTHROUGH_CHECK_FRAMES
            info = dict(_call("info") or {})
            if not info:
                return
            before = vr_settings_core.passthrough_available(self.info)
            self.info = dict(self.info or {}, **info)
            now = vr_settings_core.passthrough_available(self.info)
            if now == before:
                return
            shown = self.passthrough
            self.apply_settings()
            if shown and not now:
                # (a log line, not a warning: vr_messages also shows the report's warnings on its
                #  line, and says it once here, in the warning colour)
                log("VR: %s" % vr_settings_core.PASSTHROUGH_LOST)
                from . import vr_messages, vr_messages_core

                vr_messages.say(vr_settings_core.PASSTHROUGH_LOST, vr_messages_core.WARNING)
            else:
                log("VR: the headset %s show the real room now" % ("can" if now else "cannot"))
        except Exception as exc:
            self.once("follow headset", "VR: what the headset offers: %s" % exc)  # no-tr

    def follow_keep_moving(self):
        """The VR page's "Keep the picture moving while Fission computes" changed: off at once; on at
        once when VR was started with it, else from the next start of VR (said on the message line)."""
        xr, on = STATE["xr"], bool(vr_settings.keep_moving())
        if xr is None or not self.can_keep_moving or on == STATE["keep"]:
            return
        _keep_moving(xr, on, vr_settings.keep_moving_marker() if on else "")
        if on and not (xr.keeping() or {}).get("on"):
            log("VR: %s" % vr_settings_core.KEEP_MOVING_NEXT)
            from . import vr_messages

            vr_messages.say(vr_settings_core.KEEP_MOVING_NEXT)
        else:
            log("VR: the picture is %s while Fission computes" % ("kept moving" if on else "not kept moving"))

    def apply_settings(self):
        try:
            self.follow_keep_moving()
        except Exception as exc:
            self.once("keep moving", "VR: keeping the picture moving: %s" % exc)  # no-tr
        try:
            self.keying = bool(vr_settings.keying())
            key = vr_settings.background_rgb()
            self.passthrough = vr_settings_core.passthrough_shown(self.passthrough_available, vr_settings.passthrough(),
                                                                  self.keying)
            rgb, alpha = vr_settings_core.void(self.keying, key, (self.info or {}).get("blend"), self.passthrough)
            self.background = tuple(rgb)
            vr_look.set_key(key if self.keying else None)  # (VR's own colours keep clear of it)
            r, g, b = vr_settings_core.rgb01(rgb)
            _call("set_background", float(r), float(g), float(b), float(alpha))
        except Exception as exc:
            self.once("background", "VR: the green-screen colour: %s" % exc)  # no-tr
        try:
            self.skybox = vr_settings.skybox()
            self.smoothing = vr_settings.smoothing()
            self.room.apply_settings(self.keying, self.skybox, self.passthrough)
        except Exception as exc:
            self.once("settings", "VR: the skybox and smoothing settings: %s" % exc)  # no-tr
        try:  # where the drawn controllers sit (the runtime's own fix + the VR page's nudges)
            vr_input.FIT = vr_settings_core.controller_fit_m((self.info or {}).get("runtime"),
                                                             vr_settings.controller_fit())
        except Exception as exc:
            self.once("controller fit", "VR: the controller position setting: %s" % exc)  # no-tr


def _add_slot(ctx, name, layer):
    slot = vr_app_core.Slot(str(getattr(layer, "name", None) or name), layer)
    ctx.slots.append(slot)
    return slot


def _load_layers(ctx):
    """The VR modules' layers, in LAYER_MODULES' order, then EXTRA_LAYERS. A module that is
    not in this build is skipped with an information line, one that fails to load or start with
    a warning; VR runs on without it."""
    import importlib.util

    for name in LAYER_MODULES:
        full = "%s.%s" % (__package__, name)
        try:
            if importlib.util.find_spec(full) is None:
                log("VR: %s is not in this build: VR runs without it" % name)
                continue
            module = importlib.import_module(full)
        except Exception as exc:
            warn("VR: %s could not be loaded (%s): VR runs without it" % (name, exc))
            continue
        try:
            _add_slot(ctx, name, module.layer(ctx))
        except Exception as exc:
            warn("VR: %s could not start (%s): VR runs without it" % (name, exc))
    for make in list(EXTRA_LAYERS):
        try:
            _add_slot(ctx, getattr(make, "__name__", "layer"), make(ctx))
        except Exception as exc:
            warn("VR: a layer could not start (%s): VR runs without it" % exc)


def add_layer(layer):
    """Tests: a layer added to the running session (after the others). False when VR is off."""
    ctx = STATE["ctx"]
    if ctx is None:
        return False
    _add_slot(ctx, "layer", layer)
    return True


def _switched_off(slot, exc):
    warn("VR: %s stopped working and is switched off until VR starts again: %s" % (slot.name, exc))


# -- the frame ----------------------------------------------------------------------------------
def _frame(ctx, frame_dict):
    """Everything between wait() and render() (each part on its own: one that raises is
    reported once and the frame goes on)."""
    ctx.frame = vr_input.read(frame_dict, ctx.frame)
    try:
        _follow_view(ctx)
    except Exception as exc:
        ctx.once("follow", "VR: the design in front: %s" % exc)  # no-tr
    try:
        laser_weight = vr_settings_core.smoothing_weights(ctx.smoothing)[1]
        trigger = getattr(ctx.frame.hands[1], "trigger", 0.0)
        ctx.laser.aim(vr_app_core.laser_pose(ctx.frame), ctx.frame.dt, laser_weight, trigger)  # (the right one only)
    except Exception as exc:
        ctx.laser.aim(None)
        ctx.once("laser", "VR: the laser: %s" % exc)  # no-tr
    try:
        ctx.room.update(ctx)
    except Exception as exc:
        ctx.once("room", "VR: the room: %s" % exc)  # no-tr
    try:  # (before the panel buttons: a pull that backs out of an open panel is never Shift)
        ctx.shift = vr_app_core.shift_held(ctx.shift, bool(ctx.open_panel), ctx.frame.hands[0])
    except Exception as exc:
        ctx.shift = False
        ctx.once("shift", "VR: the left trigger as Shift: %s" % exc)  # no-tr
    try:  # (the pointer's and the panels' events carry it from this frame on: pointer.modifiers())
        from . import pointer

        pointer.set_vr_shift(ctx.shift)
    except Exception as exc:
        ctx.once("shift on", "VR: the left trigger as Shift: %s" % exc)  # no-tr
    try:
        ctx.open_panel.name = vr_app_core.next_panel(ctx.open_panel.name, ctx.frame.hands[0],
                                                     back=ctx.open_panel.back)
    except Exception as exc:
        ctx.once("panels", "VR: the left hand's buttons: %s" % exc)  # no-tr
    try:  # (before the pointer: the laser snaps to the sketch grid's lines as they are drawn)
        from . import vr_grid

        vr_grid.update(ctx)
    except Exception as exc:
        ctx.once("grid", "VR: the sketch's grid: %s" % exc)  # no-tr
    vr_app_core.update_layers(ctx.slots, ctx, _switched_off, alive=lambda: STATE["ctx"] is ctx)
    if STATE["ctx"] is not ctx:  # (VR was closed meanwhile: nothing more to draw)
        return
    try:
        ctx.room.after(ctx)
    except Exception as exc:
        ctx.once("room after", "VR: the room: %s" % exc)  # no-tr


def _status(ctx):
    now = time.monotonic()
    rate = STATE.get("rate")
    if rate is not None:
        rate.tick(now)
    if now - STATE["last_status"] < STATUS_EVERY_S:
        return
    STATE["last_status"] = now
    try:
        status = _call("status") or ""
    except Exception:
        status = ""
    from . import vr_room_core

    line = "VR: %.0f frames per second, world %s; %s" % (  # no-tr
        rate.per_second() if rate is not None else 0.0,
        vr_room_core.scale_text(ctx.world.scale),
        status,
    )
    STATE["status"] = line
    log(line)


def _watch_for_freeze():
    """While VR runs: a frame stuck for vr_app_core.HANG_S writes every thread's place into the
    crash log (crashlog.watch, armed again about once a second). Never raises."""
    try:
        now = time.monotonic()
        if vr_app_core.watch_due(now, STATE.get("watched")):
            from . import crashlog

            crashlog.watch(vr_app_core.HANG_S)
            STATE["watched"] = now
    except Exception:
        pass


class _Begun:
    """A frame wait() began, until render() ends it. The module has one at a time: a wait()
    while one is begun ends it WITHOUT pictures (a black frame in the headset: xr_view.cpp
    Session::wait), so show_now() inside a frame renders this one instead (done: "shown", and
    the frame's own render() is then skipped: result is what that render() said)."""

    __slots__ = ("frame", "done", "result")

    def __init__(self, frame):
        self.frame = frame  # wait()'s dict
        self.done = None  # None: begun; "shown": show_now() ended it; "ended": render(), or a later wait()
        self.result = (True, "")


def _tick():
    """One frame of the headset (the timer): wait() -> the app -> render(), never raising. A
    frame wait() began is always ended with render() (vr_app_core.frame_step), exactly once:
    when show_now() already showed it (a working note asked for inside it), its render() here
    is not called again. A tool's modal dialog opened inside a frame runs Qt's event loop, and
    with it more frames, inside this one (good: its panel can be clicked in VR):
    STATE["in_frame"] counts how deep, and a stop() asked for meanwhile waits until the
    outermost frame is shown."""
    ctx, timer = STATE["ctx"], STATE["timer"]
    if STATE["xr"] is None or ctx is None or timer is None:
        stop()
        return
    _watch_for_freeze()

    def work(frame):
        STATE["in_frame"] += 1  # (a stop() asked for now waits for render())
        try:
            if timer.interval() != 0:
                timer.setInterval(0)  # (each wait() waits for the headset's own timing)
            _frame(ctx, frame)
        finally:
            STATE["in_frame"] = max(STATE["in_frame"] - 1, 0)

    def failed(exc):
        ctx.once("frame", "VR: a frame: %s" % exc)  # no-tr

    mine = [None]  # the frame this tick began (_Begun)

    def call(name):
        if STATE["ctx"] is not ctx:  # VR ended meanwhile: this frame's render is a quiet no-op
            return (False, "") if name == "render" else (False, "", None)
        if name == "render" and mine[0] is not None and mine[0].done == "shown":
            return mine[0].result  # (show_now() rendered it with its note: not twice)
        result = _counted_call(name)
        if name == "wait":
            mine[0] = STATE["begun"]
        return result

    try:
        alive, begun, message = vr_app_core.frame_step(call, work, failed)
    except Exception as exc:  # (the module never raises: something is badly wrong)
        warn("VR: the headset: %s" % exc)
        stop()
        return
    if STATE["ctx"] is not ctx:  # (ended meanwhile, cleanly)
        return
    try:
        if begun:
            STATE["frames"] += 1
            STATE["speed"].frame()
            _status(ctx)
            ctx.follow_headset()
            _module_said(message if alive else "")
        elif alive and timer.interval() != IDLE_MS:  # no frame yet (the headset wakes up)
            timer.setInterval(IDLE_MS)
    except Exception as exc:
        ctx.once("status", "VR: the status line: %s" % exc)  # no-tr
    if not alive:
        log("VR ended: %s" % (message or "the headset left"))
    if not alive or ctx.closing:
        stop()


def show_now(prepare=None):
    """One frame of the headset shown NOW, outside the timer: Fission is about to block this
    thread (a save, a long recompute: vr_feedback.busy) and the headset keeps showing the last
    picture until it is done, so that picture should say why (the VR gap audit's item 9).
    prepare(frame_dict) gets the frame first (wait()'s dict: where the head is then) to put a
    note in front of the eyes. Only wait() and render(): no input is read and no layer runs, so
    nothing the user does is taken here; it costs one headset frame's wait. Called inside a
    frame the module has begun (a click in VR started the save; a slow preview while a handle
    is dragged: vr_pointer's events run in the frame), it renders THAT frame with the note and
    waits for nothing: a wait() would make the module end the begun frame without pictures (a
    black flash in the headset), and the frame's own render() is then skipped (_tick). True
    when a frame was shown. Never raises."""
    ctx = STATE["ctx"]
    if ctx is None or STATE["xr"] is None or STATE["timer"] is None or ctx.closing or STATE["showing"]:
        return False
    begun = STATE["begun"]
    if begun is not None and begun.done is None and STATE["in_frame"] > 0:
        return _show_begun(ctx, begun, prepare)
    STATE["showing"] = True

    def work(frame):
        STATE["in_frame"] += 1  # (a stop() asked for meanwhile waits for render())
        try:
            if prepare is not None:
                prepare(frame)
        finally:
            STATE["in_frame"] = max(STATE["in_frame"] - 1, 0)

    def failed(exc):
        ctx.once("show now", "VR: a frame shown at once: %s" % exc)  # no-tr

    try:
        alive, begun, message = vr_app_core.frame_step(_counted_call, work, failed)
        if begun:
            STATE["frames"] += 1
            STATE["shown_now"] += 1
        if alive:
            _module_said(message)
        if not alive:
            log("VR ended: %s" % (message or "the headset left"))
            ctx.closing = True  # (the timer's next frame ends VR)
        return bool(begun and alive)
    except Exception as exc:
        ctx.once("show now", "VR: a frame shown at once: %s" % exc)  # no-tr
        return False
    finally:
        STATE["showing"] = False


def _show_begun(ctx, begun, prepare):
    """show_now() inside a frame: prepare(the begun frame's dict), then render() it (once: _tick
    skips its own render() of it and returns what this one said). True when it was shown."""
    STATE["showing"] = True
    try:
        if prepare is not None:
            try:
                prepare(begun.frame)
            except Exception as exc:
                ctx.once("show now", "VR: a frame shown at once: %s" % exc)  # no-tr
        begun.done = "shown"  # (from here on _tick never ends it again, whatever render() does)
        try:
            begun.result = _counted_call("render")
        except Exception as exc:  # (the module never raises: _tick ends VR, as for its own render)
            begun.result = (False, "render: %s" % exc)  # no-tr
        STATE["shown_now"] += 1
        return bool(begun.result[0])
    except Exception as exc:
        ctx.once("show now", "VR: a frame shown at once: %s" % exc)  # no-tr
        return False
    finally:
        STATE["showing"] = False


def _counted_call(name):
    """A call into the module, keeping STATE["begun"] (the frame it has begun) up to date."""
    if name == "wait":
        ended, STATE["begun"] = STATE["begun"], None
        if ended is not None and ended.done is None:
            ended.done = "ended"  # (the module ends it now, without pictures: a modal dialog's frames)
        result = _call(name)
        try:
            frame = result[2]
        except Exception:
            frame = None
        if frame is not None:
            STATE["begun"] = _Begun(frame)
        return result
    if name != "render":
        return _call(name)
    ended, STATE["begun"] = STATE["begun"], None
    if ended is not None and ended.done is None:
        ended.done = "ended"
    # the design as the 3D view shows it: its on-top layer and pixel-sized handles (vr_scene)
    with vr_scene.drawing(STATE["ctx"]):
        result = _call(name)
    STATE["renders"] += 1
    return result


# -- starting and stopping -------------------------------------------------------------------------
def _changed():
    callback = STATE.get("on_change")
    if callback is not None:
        try:
            callback()
        except Exception as exc:
            warn("VR: %s" % exc)


def _tell(text):
    """A message the user should see: the report view, and a small box when it is a problem."""
    warn("VR: %s" % text)
    try:
        box = QtWidgets.QMessageBox(Gui.getMainWindow())
        box.setWindowTitle(tr("VR"))
        box.setIcon(QtWidgets.QMessageBox.Information)
        box.setText(text)
        box.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        box.open()  # (not exec: never blocks the 3D view or a running timer)
    except Exception:
        pass


def page_in_front():
    """Which flat page is the tab in front (vr_home shows it as a screen: Home, a drawing, a schematic...): a key
    that is another for another page, or None (a design's 3D view, or nothing). FreeCAD's active document is
    still the design behind Home: Home is no view of FreeCAD's."""
    try:
        from . import vr_home

        found = vr_home.page_in_front()
        return (found[0], id(found[1])) if found is not None else None
    except Exception:
        return None


def active_view():
    """The 3D view of the design in front (None when there is none: a flat page is in front, or no
    design is open)."""
    if page_in_front() is not None:
        return None
    try:
        gdoc = Gui.ActiveDocument
        if gdoc is None:
            return None
        view = gdoc.ActiveView
        if view is not None and hasattr(view, "getSceneGraph"):
            return view
        for view in gdoc.mdiViewsOfType("Gui::View3DInventor"):
            if hasattr(view, "getSceneGraph"):
                return view
    except Exception:
        pass
    return None


def _scene_key(view):
    """Which design a 3D view shows (its scene graph's address; None for no view): FreeCAD may
    hand out a new Python wrapper of the same view each time it is asked."""
    if view is None:
        return None
    try:
        return int(view.getSceneGraph().this)
    except Exception:
        return None


def show_view(ctx, view, page=None):
    """VR shows another 3D view (None: no design in front, nothing in the world): its scene
    under the world node, true size in front of you again, ctx.view the new one. page: a flat page came
    to the front (page_in_front; view None): the design shown is kept with where its world is
    (vr_home_core.BeforeHome); when the same design comes back after it, its world is put back
    as it was instead (the review of round 4: visiting Home lost the zoom and the grips' place)."""
    before = STATE.get("before_home")
    if before is not None and view is None and page is not None and ctx.view is not None:
        before.leave(STATE.get("doc"), _scene_key(ctx.view), ctx.room.keep())
    ctx.room.set_scene(view)
    ctx.view = view if ctx.room.scene is not None else None
    STATE["view"] = ctx.view
    STATE["doc"] = _doc_of(ctx.view) if ctx.view is not None else None
    again = False
    if ctx.view is not None:
        kept = before.back(STATE["doc"], _scene_key(ctx.view)) if before is not None else None
        again = kept is not None and _put_back(ctx, kept)
        if not again:
            ctx.place_world()
    shown = STATE["doc"] or PAGE_WORDS.get(page[0] if page is not None else None, "nothing (no design in front)")  # no-tr
    log("VR: now showing %s%s" % (shown, " (where it was before)" if again else ""))


def _put_back(ctx, kept):
    """The design's world as it was before the flat page (vr_room.Room.put_back); False when that failed
    (then it is put in front of you afresh)."""
    try:
        ctx.room.put_back(kept)
        return True
    except Exception as exc:
        ctx.once("put back", "VR: the design where it was before the page: %s" % exc)  # no-tr
        return False


def _follow_view(ctx, force=False):
    """Every FOLLOW_EVERY_S, and at once when a flat page (Home, a drawing, a schematic) came to the front or
    went: the design in front changed (the ≡ menu's document tabs, New, Open, Home; or on the desktop)? Then
    VR shows that one (a flat page: none)."""
    now = time.monotonic()
    page, before = page_in_front(), STATE.get("page")
    if not force and not vr_home_core.follow_due(now, STATE.get("followed"), FOLLOW_EVERY_S, page, before):
        return
    STATE["followed"] = now
    STATE["page"] = page
    view = active_view()
    gone = ctx.view is not None and _scene_key(ctx.view) is None  # (its window was deleted)
    if gone or _scene_key(view) != _scene_key(ctx.view):
        show_view(ctx, view, page=page)


def _let_go(name):
    """The design `name` is being closed: if VR shows it, VR lets go of its view and scene now
    and shows nothing until the next frame looks which design is in front (VR keeps running: the
    ≡ menu can open or switch to one)."""
    before = STATE.get("before_home")
    if before is not None and name is not None:
        before.forget(name)  # (a design opened again later is put in front afresh)
    ctx = STATE.get("ctx")
    if running() and ctx is not None and name is not None and name == STATE.get("doc"):
        log("VR: the design shown was closed")
        show_view(ctx, None)
        STATE["followed"] = 0.0  # (look for the next design in front at the next frame)


class _GuiWatch:
    """A design's GUI is about to be deleted (FreeCAD's GUI document observer): called BEFORE
    FreeCAD deletes its view providers and 3D views. VR lets go of it here, so it never draws or
    picks through what is being taken apart (the App observer below comes after all that)."""

    def slotDeletedDocument(self, gdoc):
        try:
            _let_go(gdoc.Document.Name)
        except Exception as exc:
            warn("VR: %s" % exc)


class _Watch:
    """The design VR shows is closed (the App document; a backstop of _GuiWatch)."""

    def slotDeletedDocument(self, doc):
        try:
            _let_go(doc.Name)
        except Exception as exc:
            warn("VR: %s" % exc)


def _doc_of(view):
    if view is None:
        return None
    try:
        return Gui.ActiveDocument.Document.Name
    except Exception:
        return None


def start(view=None):
    """Shows view (a FreeCAD 3D view; None: the design in front; with Home or another flat page in front:
    that page, vr_home) in the headset. True when VR started."""
    try:
        if running():
            return True
        if _QUIT["closing"]:  # (Fission 180 is closing: VR stopped for good, _quitting; the Quest's
            log("VR: not started: Fission 180 is closing")  # watch must not start it again)
            return False
        xr = _module()
        if xr is None:
            _tell(tr("This build of Fission 180 has no VR support."))
            return False
        if view is None:
            view = active_view()
        page = page_in_front()
        if view is None and not EMPTY_START and page is None:  # (QUEST HOOK: see EMPTY_START)
            _tell(tr("Open a design first: VR shows the design in front."))
            return False
        try:
            gl = _Context()
        except Exception as exc:
            _tell(tr("VR could not get OpenGL: {error}", error=exc))
            return False
        from . import vr_room

        room = vr_room.Room(view)
        ctx = Context(view, room, xr)
        STATE["xr"], STATE["gl"] = xr, gl
        keep, marker, crashed = vr_settings.keep_moving_start()
        _keep_moving(xr, keep, marker)
        cache = _cache_context()
        try:
            ok, message = _call("start", int(room.root.this), cache, float(vr_settings.resolution_scale()))
        except Exception as exc:
            ok, message = False, str(exc)
        if not ok:
            STATE.update(xr=None, gl=None, keep=False, hold=False)
            room.close()
            gl.destroy()
            # (EMPTY_START: the Quest itself, which reads the module's own words: quest_android_core)
            reason = message if EMPTY_START else vr_app_core.start_problem(message)
            _tell(tr("VR did not start: {reason}", reason=reason))
            return False
        log("VR: %s" % message)
        _follow_keeping(xr)
        try:
            ctx.info = dict(_call("info") or {})
        except Exception as exc:
            warn("VR: what the headset offers: %s" % exc)
        room.floor = ctx.info.get("floor", "headset")
        ctx.apply_settings()
        STATE.update(view=view, doc=_doc_of(view), ctx=ctx, frames=0, renders=0, status="", in_frame=0,
                     followed=time.monotonic(), page=page, last_status=time.monotonic(),
                     rate=vr_app_core.FrameRate(), before_home=vr_home_core.BeforeHome())
        _load_layers(ctx)
        try:
            import FreeCAD as App

            STATE["watch"] = _Watch()
            App.addDocumentObserver(STATE["watch"])
            STATE["gui_watch"] = _GuiWatch()
            Gui.addDocumentObserver(STATE["gui_watch"])
        except Exception as exc:
            warn("VR: %s" % exc)
        _hook_quit()
        STATE["speed"] = vr_speed.Speed(xr)
        STATE["speed"].start()
        busy.TELL.append(STATE["speed"].working)
        if busy.jobs():
            STATE["speed"].working(True)
        timer = QtCore.QTimer()
        timer.setInterval(0)  # every frame waits in wait() for the headset's timing
        timer.timeout.connect(_tick)
        STATE["timer"] = timer
        timer.start()
        if crashed:
            log("VR: %s" % vr_settings_core.KEEP_MOVING_CRASHED)
            from . import vr_messages, vr_messages_core

            vr_messages.say(vr_settings_core.KEEP_MOVING_CRASHED, vr_messages_core.WARNING)
        _changed()
        return True
    except Exception as exc:
        warn("VR: start: %s" % exc)
        stop()
        return False


_QUIT = {"hooked": False, "closing": False}  # closing: Fission 180's window closed / it quits


def _hook_quit():
    """VR stops when Fission 180 closes (once per run: FreeCAD's mainWindowClosed, the window's
    close accepted after every design is closed; Qt's aboutToQuit, any other quit). Left running,
    VR's objects (its GL context, the room, the panels) were destroyed with Python's at exit,
    after Qt's: FreeCAD crashed as it closed (2026-12-14, 6 exits in 10 with the Y palette open:
    Python's heap corrupted), and its crash report then waited forever on the broken heap."""
    if _QUIT["hooked"]:
        return
    try:
        app = QtWidgets.QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(_quitting)
        main = Gui.getMainWindow()
        if main is not None:
            QtCore.QObject.connect(main, QtCore.SIGNAL("mainWindowClosed()"), _quitting)
        _QUIT["hooked"] = True
    except Exception as exc:
        warn("VR: cannot follow Fission 180 closing (VR may stay on as it closes): %s" % exc)


def closing():
    """True once Fission 180's window closed for good or it quits (_quitting ran): VR stopped for
    that and does not start again. Quest mode reads it (its quit plan: VR stopped by the person's
    own Quit, whose questions were answered, is not "nobody can answer")."""
    return bool(_QUIT["closing"])


def _quitting():
    """Fission 180 closes while VR runs: VR stops now, while Qt, Coin and Python are all there,
    and is not started again (start() refuses from here on: on the Quest its watch would start a
    VR that ended)."""
    try:
        _QUIT["closing"] = True
        if running():
            log("VR: Fission 180 is closing: VR stops")
            stop(now=True)
    except Exception as exc:
        warn("VR: stopping as Fission 180 closes: %s" % exc)


def stop(now=False):
    """Ends VR (nothing happens when it is not running). Asked during a frame (a layer's own
    code), it ends right after that frame is shown; now: at once all the same (Fission 180 is
    closing: there is no next frame; the frame's own render() is then a quiet no-op)."""
    ctx = STATE.get("ctx")
    if STATE.get("in_frame") and ctx is not None and not now:
        ctx.closing = True
        return
    timer, STATE["timer"] = STATE.get("timer"), None
    if timer is not None:
        try:
            timer.stop()
            timer.deleteLater()
        except Exception:
            pass
    watch, STATE["watch"] = STATE.get("watch"), None
    if watch is not None:
        try:
            import FreeCAD as App

            App.removeDocumentObserver(watch)
        except Exception:
            pass
    gui_watch, STATE["gui_watch"] = STATE.get("gui_watch"), None
    if gui_watch is not None:
        try:
            Gui.removeDocumentObserver(gui_watch)
        except Exception:
            pass
    if ctx is not None:
        for slot in ctx.slots:
            if not slot.on:  # (closed already when it was switched off)
                continue
            try:
                slot.layer.close()
            except Exception as exc:
                warn("VR: closing %s: %s" % (slot.name, exc))
    try:
        from . import pointer

        pointer.set_vr_shift(False)  # (the left trigger's Shift: none stays held on the desktop)
        from . import vr_grid

        vr_grid.leave()  # (an open sketch's grid and axis lines are the desktop's again)
    except Exception:
        pass
    speed, STATE["speed"] = STATE.get("speed"), None
    if speed is not None:
        busy.TELL.remove(speed.working)
    xr = STATE.get("xr")
    if xr is not None:
        try:
            _call("stop")
            log("VR stopped (%d frames shown)" % STATE.get("frames", 0))
        except Exception as exc:
            warn("VR: stop: %s" % exc)
    gl = STATE.get("gl")
    STATE.update(xr=None, gl=None, ctx=None, view=None, doc=None, status="", in_frame=0, before_home=None,
                 begun=None, keep=False, hold=False)
    vr_scene.close()  # (before the room it hangs its nodes in; it never raises)
    vr_input.FIT = (0.0, 0.0, 0.0)  # (where the controllers sit: set again from the runtime at the next start)
    if STATE.get("watched") is not None:  # (no freeze watch without VR)
        STATE["watched"] = None
        try:
            from . import crashlog

            crashlog.watch(None)
        except Exception:
            pass
    if ctx is not None:
        try:
            ctx.room.close()
        except Exception:
            pass
    if gl is not None:
        gl.destroy()
    vr_look.set_key(None)  # (VR's colours as the look has them: no key colour without VR)
    if timer is not None:
        _changed()


def toggle(view=None):
    """The VR command and View's VR button: on when off, off when on. Returns True when VR runs
    afterwards."""
    try:
        if running():
            stop()
            return False
        return start(view)
    except Exception as exc:
        warn("VR: %s" % exc)
        return False


def snapshot(path):
    """Tests: the left eye's latest picture as a PPM file. (ok, message)."""
    try:
        if STATE["xr"] is None:
            xr = _module()
            if xr is None:
                return False, "no VR module"  # no-tr
            return xr.snapshot(path)
        return _call("snapshot", path)
    except Exception as exc:
        return False, str(exc)


def status():
    """The last status line (frames per second, the module's own status)."""
    return STATE.get("status", "")
