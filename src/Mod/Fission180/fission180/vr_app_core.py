# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR app's pure rules (vr_view.py runs them every frame).

- The left controller is a paint palette (Luca, 2026-12-11): X opens the browser + timeline
  panel ("x"), Y the toolbar palette ("y"), a SHORT press of ≡ the top-bar menu ("menu").
  Only one is open at a time: opening one closes the other; pressing its button again closes
  it; the left trigger backs out (Luca's drafts): the open panel's owner steps back inside it
  first (a fanned-out group of the Y palette folds back), else the panel closes. ≡ acts when it
  is let go, and only after a press
  shorter than MENU_TAP_S: holding ≡ is Virtual Desktop's own menu (Luca: it only acts when
  held).
- The left trigger held while no left-hand panel is open is Shift (the audit of 2026-12-14,
  item 7): the right trigger's clicks on the design add to the selection (shift_held). The pull
  that backs out of an open panel is never Shift, also once the panel has closed under it.
- B tapped is Esc (vr_buttons; held while clicking, Shift: vr_input.shift): escape_route says
  where the desktop's keyboard would send it. With a left-hand panel open a tap of B steps back
  out of it instead, as the left trigger does, and sends no Esc (b_press).
- The grips hold the world: a controller's grip (squeeze), or a tracked hand's pinch. Bare
  hands do nothing else: no laser, no panel buttons (only controllers drive Fission).
- The frame-rate meter for the report view's status line.

No Qt, no FreeCAD: unit tested in Fission180Tests/unit/test_vr_app_core.py.
"""

from collections import deque

from .vr_input import SHIFT
from .i18n import tr

MENU_TAP_S = 0.6  # ≡ held shorter than this is a tap (ours); longer is Virtual Desktop's
PANELS = ("x", "y", "menu")


def _toggle(current, name):
    return None if current == name else name


def _stepped_back(back, current):
    try:
        return bool(back(current))
    except Exception:
        return False


def step_back(current, back=None):
    """The open left-hand panel after one step back out of `current` (the left trigger, or B):
    its owner steps back inside it first (back(current) answers True: it stays open), else it
    closes (None)."""
    if current is not None and back is not None and _stepped_back(back, current):
        return current
    return None


def next_panel(current, left, back=None):
    """The open left-hand panel after this frame of the left hand (a vr_input.Hand, or None
    when the left hand is not there). back(name), when given: the left trigger was pulled with
    panel `name` open; its owner steps back inside it and answers True (the Y palette folds a
    fanned-out group back: the panel stays open), or False (nothing to step back: it closes)."""
    if left is None or left.source != "controller":  # (bare hands only move the world)
        return current
    if left.pressed("trigger"):
        return step_back(current, back)
    if left.pressed("primary"):
        current = _toggle(current, "x")
    if left.pressed("secondary"):
        current = _toggle(current, "y")
    if left.released("menu") and left.held_before("menu") < MENU_TAP_S:
        current = _toggle(current, "menu")
    return current


def shift_held(was, panel_open, left):
    """Shift held this frame: the LEFT trigger (vr_input.SHIFT) held, pulled while no left-hand
    panel was open. was: Shift was held the frame before; panel_open: a left-hand panel (X, Y, ≡)
    was open before this frame's buttons (vr_view asks before next_panel: a pull with a panel open
    backs out of it, never Shift); left: the left vr_input.Hand, or None."""
    if left is None or left.source != "controller" or not left.down(SHIFT):
        return False
    if left.pressed(SHIFT):
        return not panel_open
    return bool(was)


def b_press(panel, back=None, popup=False):
    """B (Esc in VR) pressed while left-hand panel `panel` is open (None: none): (the open panel
    after it, True when Esc goes to the app). A panel open (X, Y and its pin menu, ≡): B steps back
    out of it as the left trigger does (step_back) and no Esc goes out: on the desktop Esc with a
    menu open only closes the menu (a tool running and the selection stay). The review of round
    4: B sent Esc to the 3D view through VR's own menus. popup: a Qt pop-up is open (a menu opened
    from a panel, shown on the left controller): it is on top, Esc goes to it, the panel stays."""
    if panel is None or popup:
        return panel, True
    return step_back(panel, back), False


def escape_route(popup, field, dialog, view_workspace, quest=False):
    """Where a tap of B (Esc in VR, vr_buttons) goes, as a real keyboard's Esc would: "popup" (an
    open menu, the marking menu, Select Other, a drop-down list: Esc closes it), "field" (the
    field VR types into, the keyboard's or the number pad's: it leaves, or its dialog's Esc does
    what it does), "dialog" (a modal dialog: Esc cancels it), "view" (the 3D view: the tool
    running, the sketch, the selection), or None: in the View workspace on a PC (its Esc leaves
    View and ends VR; B never ends VR). On the Quest (quest) VR stays on and Esc only leaves
    View, so it goes there."""
    if popup:
        return "popup"
    if field:
        return "field"
    if dialog:
        return "dialog"
    if view_workspace and not quest:
        return None
    return "view"


def laser_pose(frame):
    """The aim pose the laser starts from: the RIGHT controller's, or None. A bare hand (hand
    tracking) gives no laser: Luca (2026-12-11) "the full control of Fission will need
    controllers ... hand tracking would only be used to resize and move the workspace"."""
    if frame is None:
        return None
    right = frame.hands[1]
    if right is None or right.source != "controller":
        return None
    return right.aim


def grab_hands(frame):
    """vr_math.WorldGrab's hands: [(holding, grip pose) for the left, the same for the right]."""
    out = []
    for hand in frame.hands:
        if hand is None or hand.source is None:
            out.append((False, None))
            continue
        out.append((bool(hand.down("squeeze") or hand.down("pinch")), hand.grip))
    return out


class FrameRate:
    """Frames per second over the last `window` seconds."""

    def __init__(self, window=2.0):
        self.window = float(window)
        self.times = deque()

    def tick(self, now):
        self.times.append(float(now))
        while self.times and self.times[0] < now - self.window:
            self.times.popleft()

    def per_second(self):
        if len(self.times) < 2:
            return 0.0
        span = self.times[-1] - self.times[0]
        return (len(self.times) - 1) / span if span > 1e-9 else 0.0


# -- one frame of the headset ---------------------------------------------------------------------
def frame_step(call, work, failed):
    """wait() -> work(frame) -> render() for one frame. Returns (alive, begun, message).

    call(name) calls the VR module ("wait" -> (alive, message, frame or None); "render" ->
    (alive, message)); work(frame_dict) is the app's part of the frame; failed(exc) is told
    what work raised. A frame wait() began is ALWAYS ended with render(), whatever work (or
    failed) raised; when wait() gave no frame (the headset is not showing yet) there is no
    render. A session that ends gets no work, only the render of a frame it began."""
    alive, message, frame = call("wait")
    begun = frame is not None
    try:
        if begun and alive:
            work(frame)
    except Exception as exc:
        try:
            failed(exc)
        except Exception:
            pass
    finally:
        if begun:
            shown, said = call("render")
            if not shown:
                alive, message = False, said or message
    return bool(alive), begun, message


class Slot:
    """A layer of the VR app (vr_view.LAYER_MODULES): on until it raises."""

    def __init__(self, name, layer):
        self.name = name
        self.layer = layer
        self.on = True


def update_layers(slots, ctx, switched_off, alive=None):
    """Each layer that is on, in order, gets update(ctx). One that raises is switched off for
    the rest of the session: switched_off(slot, exc) is told once, its close() is called (to
    clean up), and the others go on. alive(): False once VR was closed meanwhile (a modal
    dialog's own event loop inside a layer can end it): the later layers are then left alone."""
    for slot in list(slots):
        if alive is not None and not alive():
            return
        if not slot.on:
            continue
        try:
            slot.layer.update(ctx)
        except Exception as exc:
            slot.on = False
            try:
                switched_off(slot, exc)
            except Exception:
                pass
            try:
                slot.layer.close()
            except Exception:
                pass


# -- a freeze while VR runs ----------------------------------------------------------------------
# Luca's report of 2026-12-13: a VR session ended badly and its crash log was empty (a freeze
# closed by force writes nothing). While VR runs, vr_view arms crashlog.watch(HANG_S) again about
# once a second (WATCH_EVERY_S): a frame stuck for HANG_S writes every thread's place into the
# crash log. Long enough for a slow recompute of a big design not to look like a freeze.
HANG_S = 30.0
WATCH_EVERY_S = 1.0


def watch_due(now, last, every=WATCH_EVERY_S):
    """Arm the freeze watch again now (`last`: when it was armed last, None: never)."""
    return last is None or now < last or now - last >= every


# -- why VR did not start, on a PC -----------------------------------------------------------------
def start_problem(message):
    """Fission180XR's reason in words a person can act on. A VR program is installed but does not
    run: OpenXR only says "starting OpenXR (xrCreateInstance) failed: XrResult -2"."""
    text = str(message or "").strip()
    if "xrCreateInstance" in text and "failed" in text:
        code = text.rsplit("failed:", 1)[-1].strip().rstrip(".")
        if code:
            return tr("your headset's program did not answer ({code}). Start Virtual Desktop's streamer, SteamVR or "
                      "Meta's PC app, put the headset on, and try again.", code=code)
        return tr("your headset's program did not answer. Start Virtual Desktop's streamer, SteamVR or Meta's PC app, "
                  "put the headset on, and try again.")
    return text
