# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VR app (fission180/vr_view.py, vr_room.py, vr_settings.py; the VR port's Task 2) used
like a person in a headset would: the steps shared by

- the GUI scenario vr_app (scenarios/vr_app.py): a pretend headset (fake_xr: the module's calls
  in Python, no pictures), in the normal GUI test harness;
- xr_check.sh's stage 3b (vr_gui.py): the real module Fission180XR with Monado's simulated
  headset (pictures too: the left eye's picture is looked at).

Pretend controllers (vr_drive, through vr_input.TEST) do the handling. What is checked:

A  a 400 x 200 x 100 mm design; the VR command is registered and in UTILITIES > UTILITY.
B  The VR command starts VR: frames run, each frame begun is shown (render() after every
   wait() that began one, none while the headset wakes up), the design starts at true size
   in front of you, centred on its middle, the label says 1:1 on the right controller (a
   status display, nothing floating), the floor grid is hidden outside View, the laser's dot is
   2.4 mm, keying is off (a plain dark void), no skybox; (pictures) the left eye sees the
   design in the middle, and a panel behind the design over it.
B2 VR's message line (vr_messages) on the PC too: Fission's "why nothing happened" (commands.tell)
   shows on the right controller, under the scale label, in the warning colour, with a short buzz,
   and commands.tell itself still runs (the desktop's tip as before); a tooltip shown on the
   desktop (the desk's own mouse) is not put in the line on the PC (only on the Quest).
C  A green-screen colour (Luca, 2026-12-12: "sliders ... red, green, and blue ... to match the
   values"): remembered, keying on, sent to the module; VR's own colours (laser, grid,
   controllers, label) keep clear of a key colour near them; Off: the dark void again;
   (pictures) the eye's picture turns green.
S  The settings round trip (vr_settings: colour, keying, skybox, smoothing; ctx.apply_settings),
   the old VRBackground names migrated; every skybox switches on and off, none while keying;
   the matrix falls; the skybox follows the head; (pictures) the vaporwave sky is seen.
PT Passthrough (vr_passthrough_steps.py): offered only where the headset can show the real room;
   there on by default, the void see-through, no skybox or floor grid; the ≡ row switches it;
   keying and passthrough exclude each other; the cameras lost: said, opaque again.
D  The right grip held and moved: the world moves with the hand, exactly; let go: it stays.
S  Smoothing is weight (Luca, 2026-12-13: "the workspace should lag behind the movement of the
   controller. Same thing with the pointer"), Strong by default (a level chosen for the old
   smoothing is not carried over): the right grip held, the hand moved and turned and held
   still: the drawn controller is exactly at the hand every frame; the world follows with weight
   (part of the way in each of the first two frames) and settles exactly where the hand put it;
   the laser lags behind where the aim points, less each frame, and settles exactly on it; the
   drawn controller (the Quest Touch Plus model) turns its grip button in and lights it, pulls
   its trigger. (The other steps run with smoothing Off: they check exact positions frame by
   frame.) (pictures) The right controller held up in front of the eyes: the eye sees it
   (vr-controller.png).
E  Both grips pulled apart: the world zooms (2x, amber label); back near true size: exactly 1:1
   again, the label 1:1, a buzz in both hands.
F  Reset: true size in front of you again.
G  ≡: a short press opens the menu panel, a long hold (Virtual Desktop's) does not.
H  X / Y open and replace each other; again closes; the left trigger closes what is open; the left
   stick tilted all the way opens no group of the Y palette (only the laser does); with a group
   fanned out (as the laser + trigger fan it out), the left trigger first folds the group back
   and only a second pull closes the palette.
H3 Pin to Toolbar (Luca, 2026-12-13: "The toolbar needs a way to unpin and pin stuff in VR. I
   propose the A button to be the right click"), through the real panels layer (its laser routing):
   Y, the right laser + trigger on CREATE fan it out, A on Coil opens the pin menu (Pin to
   Toolbar), the laser + trigger on it pin Coil (ribbon_pins, the desktop ribbon's CREATE) and the
   palette's inner arc shows it at once; A on it there: Unpin from Toolbar, chosen: gone again.
I  A layer that raises is switched off (once, one warning); VR and the other layers go on.
J  VR survives entering and leaving the View workspace; View's VR button is ticked; the floor
   grid shows only in View.
S  What the design shows in the headset (vr_scene_steps.py): Extrude's arrow and Create Sketch's
   plane squares are seen, the laser grabs the arrow as it is drawn...
AI The AI panel in VR (vr_ai_steps.py): ≡ > AI panel shows the desktop's AI panel live on the left
   controller, clicked and scrolled with the laser, the typing note, its X; UTILITIES > AI too.
Q  The Home page in VR (vr_home_steps.py, Luca 2026-12-14: "There's no home screen"): the last
   design closed from ≡, Home is a screen in front of you, live; a double-click on a tile opens
   the design; ≡ > Home; a tile's menu; New design, then Y > Create Sketch and the XY plane picked
   with the laser; a sketch edited from the X panel's browser; (before M) VR started on Home.
R  The design shown closed from the ≡ menu while VR runs (Luca, 2026-12-14, his turntable: "Closing
   out of design freezes the whole program"): a saved design with a change, so Fission saves its
   automatic version first. While it saves (the frames stop for seconds on a big design), the
   headset shows W's working note "Saving a version of <design>..." (drawn before the file is
   written, taken down after; (pictures) the eye sees its words, not there just before); VR lets
   go of the design before FreeCAD deletes its view providers and 3D view; VR runs on and shows
   what is in front.
K  The VR command stops VR; the 3D view still draws.
L  View's VR button starts it; Esc in View ends VR (and View).
M  Close VR (from inside VR) ends it after the frame.
W  What the desktop says next to the mouse, said in VR (the VR gap audit's items 3, 9 and 10; the
   round 4's vr_feedback line merged into VR's one message line, vr_messages): a tool refused
   (Save As DXF with nothing selected) -> its reason on the message line on the right controller,
   in orange, listed on the Messages page; it fades after its time (the frame's); a desk hover
   tooltip is not said on a PC; a sketch tool's prompt is the line's text while it runs, its
   refusal in orange, the prompt gone with the tool; a save (the automatic version
   on close's) shows a frame with "Saving a version of ..." in front of your eyes BEFORE the file
   is written (outside a frame: one wait() and one render() of its own), the note gone after; a
   box dragged on empty space with the laser is drawn in VR (blue for a window: the hand turned
   right) with a corner where the press pointed and one on the laser's dot, gone once the
   trigger is let go; a slow preview recompute INSIDE a frame (a handle dragged on a slow
   design) shows its "Working on ..." note in the frame already begun: no wait() for it, no
   frame ended without pictures (a black flash), that frame rendered once.
"""

import math
import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import vr_drive

S = {"pictures": False, "xr": None, "hands": None, "mark": 0, "before": None}

R0 = (0.25, -0.3, -0.35)  # the right hand, metres from the head
R1 = (0.35, -0.25, -0.35)
LEFT = (-0.25, -0.3, -0.35)  # the left hand (its panel buttons)


def vv():
    from fission180 import vr_view

    return vr_view


def vu():
    from fission180 import view_ui

    return view_ui


def ctx():
    return vv().context()


def frames():
    return vv().STATE["frames"]


def hands():
    return S["hands"]


def mark():
    S["mark"] = frames()


def frames_since(n):
    """A done: n frames shown since the step marked."""
    return lambda: vv().running() and frames() >= S["mark"] + n


def close(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def head_xyz():
    return ctx().frame.head[0]


# -- pictures (the real module only) --------------------------------------------------------------
def read_ppm(path):
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n", 3)
    w, hgt = (int(x) for x in parts[1].split())
    return w, hgt, parts[3]


def picture_facts(path):
    """Pixels of the dark room, of the blue floor grid, of green, and of anything else (the
    design), in the middle half of the picture and in all of it."""
    w, hgt, px = read_ppm(path)
    counts = {"room": 0, "grid": 0, "green": 0, "other": 0, "middle_other": 0, "pixels": 0}
    for y in range(0, hgt, 2):
        for x in range(0, w, 2):
            i = (y * w + x) * 3
            r, g, b = px[i], px[i + 1], px[i + 2]
            counts["pixels"] += 1
            if r < 16 and g < 16 and b < 20:
                kind = "room"
            elif g > 200 and r < 60 and b < 60:
                kind = "green"
            elif b > 150 and b > r + 60 and g > r:
                kind = "grid"
            else:
                kind = "other"
            counts[kind] += 1
            if kind == "other" and w / 4 < x < 3 * w / 4 and hgt / 4 < y < 3 * hgt / 4:
                counts["middle_other"] += 1
    return counts


def eye_picture(name):
    path = os.path.join(h.OUT_DIR, name + ".ppm")
    ok, message = vv().snapshot(path)
    h.check("the left eye's picture is kept (%s)" % name, ok, message)
    if not ok:
        return None
    try:
        from PySide import QtGui

        QtGui.QImage(path).save(os.path.join(h.OUT_DIR, name + ".png"))
    except Exception:
        pass
    return picture_facts(path)


# -- A --------------------------------------------------------------------------------------------
def a_design():
    import Part

    from fission180 import commands

    Gui.runCommand("Fission180_NewDesign")
    body = commands.active_body()
    doc = App.ActiveDocument
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = (body.Origin.OriginFeatures[3], [""])
    sketch.MapMode = "FlatFace"
    v = App.Vector
    corners = [v(0, 0, 0), v(400, 0, 0), v(400, 200, 0), v(0, 200, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 100
    doc.recompute()
    sketch.ViewObject.Visibility = False
    h.fit()


a_design.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.getObject("Pad") is not None
a_design.done_what = "the 400 x 200 x 100 mm design"


def a_ready():
    from fission180 import ribbon_config, vr_input, vr_settings

    if S["xr"] is not None:
        vv().XR_MODULE = S["xr"]
    S["hands"] = vr_drive.Hands()
    vr_input.TEST = S["hands"]
    vr_settings.set_smoothing("off")  # (the steps check exact positions; S gives the world and laser weight)
    h.check("A the VR command is registered", "Fission180_VR" in Gui.listCommands())
    h.check("A this build has VR (or the pretend headset)", vv().available())
    utility = [i.get("command") for i in ribbon_config.UTIL_UTILITY["items"] if i]
    h.check("A VR is in UTILITIES > UTILITY", "Fission180_VR" in utility, utility)
    tab = [t for t in ribbon_config.TABS if t["title"] == "UTILITIES"]
    h.check("A ... in the UTILITIES tab", bool(tab) and ribbon_config.UTIL_UTILITY in tab[0]["groups"])


# -- B --------------------------------------------------------------------------------------------
def b_start():
    from fission180 import crashlog

    # the freeze watch (vr_app_core.HANG_S): what VR asks of crashlog.watch, recorded (and done)
    original = crashlog.watch
    S["watch_calls"], S["watch_original"] = [], original

    def recorded(seconds):
        S["watch_calls"].append(seconds)
        return original(seconds)

    crashlog.watch = recorded
    Gui.runCommand("Fission180_VR")


b_start.done = lambda: vv().running() and frames() >= 30 and ctx() is not None and ctx().room.placed
b_start.done_what = "VR running, 30 frames shown"


def b_running():
    from fission180 import vr_math as m

    c = ctx()
    h.check("B VR runs after the command", vv().running())
    h.check("B frames are shown", frames() >= 30, frames())
    from fission180 import vr_app_core

    calls = S.get("watch_calls") or []
    h.check("B while VR runs, a freeze writes every thread's place (the watch armed for HANG_S, "
            "not every frame)", calls and all(c == vr_app_core.HANG_S for c in calls) and len(calls) < frames(),
            (calls[:5], len(calls), frames()))
    h.check("B every frame begun is shown (render after wait)", vv().STATE["renders"] == frames(),
            (vv().STATE["renders"], frames()))
    xr = S["xr"]
    if xr is not None:
        h.check("B no frame while the headset wakes up, and then no render", xr.idle >= 3 and xr.stray_renders == 0,
                (xr.idle, xr.stray_renders))
        h.check("B the module's contract is kept", not xr.problems and xr.renders == xr.frames,
                (xr.problems, xr.renders, xr.frames))
        h.check("B the module draws the room", xr.root == int(c.room.root.this))
        h.check("B the resolution scale is the setting's (1.0)", xr.resolution_scale == 1.0, xr.resolution_scale)
    w = c.world
    h.check("B it starts at true size", w.scale == 1.0, w.scale)
    h.check("B the label says 1:1", c.room.label_text() == "1:1", c.room.label_text())
    placed = c.room.placed_head  # (the head when VR put the design in front: Monado's sways)
    head = placed[0]
    ahead = m.sub(w.position, head)
    heading = m.forward(placed[1])  # (where the head looked then: Monado's turns a little too)
    heading = m.normalized((heading[0], 0.0, heading[2]))
    flat = (ahead[0], 0.0, ahead[2])
    h.check("B the design is in front of you", m.length(flat) > 0.3 and m.dot(m.normalized(flat), heading) > 0.9999,
            (ahead, heading))
    h.check("B the world is centred on the design's middle", close(w.centre_mm, (200.0, 100.0, 50.0), 1.0),
            w.centre_mm)
    from fission180 import vr_room_core, vr_settings_core

    room = c.room
    h.check("B the scale label is on the right controller (a status display)",
            room.right.findChild(room.label_switch) >= 0 and room.label_switch.whichChild.getValue() == -3)
    h.check("B ... nothing floats in the room any more", room.root.findChild(room.label_switch) < 0)
    at, turn = vr_room_core.status_pose()
    h.check("B ... where the status display sits, static to the controller",
            close(room.label_transform.translation.getValue().getValue(), at)
            and close(room.label_transform.rotation.getValue().getValue(), turn, 1e-5))
    h.check("B the floor grid is hidden outside the View workspace", room.floor_switch.whichChild.getValue() == -1)
    h.check("B the laser's dot is 60 % smaller (2.4 mm)", abs(room.laser_dot_shape.radius.getValue() - 0.0024) < 1e-9,
            room.laser_dot_shape.radius.getValue())
    h.check("B no skybox by default", room.skybox.kind is None and not room.skybox.shown(), room.skybox.kind)
    floor = (head[0], m.floor_height(c.room.floor, placed), head[2])
    h.check("B the floor grid is on the floor, under you", close(c.room.floor_at.translation.getValue().getValue(),
                                                                 floor, 1e-5))
    names = [slot.name for slot in c.slots]
    h.check("B the nine VR modules run, in order (the keyboard after the number pad; the message line, the "
            "working note and the selection box after the pointer; B's buttons last)",
            names == ["menus", "panels", "ai", "keypad", "keyboard", "pointer", "messages", "feedback", "buttons"],
            names)
    h.check("B ... none switched off", all(slot.on for slot in c.slots), names)
    h.check("B keying is off by default: a plain dark void", c.keying is False and c.background == vr_settings_core.VOID_RGB,
            (c.keying, c.background))
    if xr is not None:
        void = vr_settings_core.rgb01(vr_settings_core.VOID_RGB) + (1.0,)
        h.check("B ... and the module was told", close(xr.background, void), xr.background)
    mark()
    if S["pictures"]:
        c.reset_world()  # (in front of where the swaying pretend head is now, for the picture)
        vv().snapshot(os.path.join(h.OUT_DIR, "vr-left.ppm"))  # (asks for the next picture)


b_running.done = frames_since(10)
b_running.done_what = "10 more frames"


def b_speed():
    from fission180 import busy

    xr = S["xr"]
    if xr is None:
        return  # (only the Quest has such settings: xr_api_gui asks the real module)
    h.check("B the headset is told which thread draws, and to run fast", xr.kinds == ["main", "renderer"]
            and xr.speeds and xr.speeds[0] == ("cpu", "high"), (xr.kinds, xr.speeds))
    with busy.doing("Trying it"):
        h.check("B while Fission computes, faster still", xr.speeds[-1] == ("cpu", "boost"), xr.speeds)


b_speed.done = lambda: S["xr"] is None or S["xr"].speeds[-1] == ("cpu", "high")
b_speed.done_what = "the headset told that the computing is over"


def b_picture():
    if not S["pictures"]:
        return
    facts = eye_picture("vr-left")
    if facts is not None:
        h.check("B the eye sees the design in the middle", facts["middle_other"] > 150, facts)


def b_panel_over():
    """(pictures) Review I1: a panel behind the design is drawn over it (VR's own things are in
    front of the design: vr_room_core.UI_DEPTH), as the laser takes it. A 2 m magenta panel
    60 cm behind the design's middle, facing you."""
    if not S["pictures"]:
        return
    from PySide import QtGui

    from fission180 import vr_math as m
    from fission180 import vr_panels

    c = ctx()
    head = c.frame.head
    # where the head looks, made level (the panels themselves sit on the left controller now)
    fwd = m.forward(head[1])
    fwd = (fwd[0], 0.0, fwd[2])
    fwd = m.normalized(fwd) if m.length(fwd) > 1e-3 else (0.0, 0.0, -1.0)
    at = m.add(c.world.position, m.mul(fwd, 0.6))
    panel = S["panel"] = vr_panels.Panel("test panel behind the design", 2.0, 2.0, c.room.overlay, px_per_m=30)
    panel.set_pose((at, m.billboard(at, head[0])))
    panel.paint(lambda p, w, hgt: p.fillRect(0, 0, w, hgt, QtGui.QColor(255, 0, 255)))
    mark()
    vv().snapshot(os.path.join(h.OUT_DIR, "vr-panel.ppm"))  # (asks for the next picture)


b_panel_over.done = lambda: not S["pictures"] or frames_since(10)()
b_panel_over.done_what = "10 frames with the panel behind the design"


def b_panel_seen():
    if not S["pictures"]:
        return
    path = os.path.join(h.OUT_DIR, "vr-panel.ppm")
    ok, message = vv().snapshot(path)
    h.check("B the left eye's picture is kept (vr-panel)", ok, message)
    if ok:
        w, hgt, px = read_ppm(path)
        counts = {"magenta": 0, "void": 0, "design": 0}
        for y in range(hgt // 4, 3 * hgt // 4, 2):
            for x in range(w // 4, 3 * w // 4, 2):
                i = (y * w + x) * 3
                r, g, b = px[i], px[i + 1], px[i + 2]
                if r > 200 and b > 200 and g < 80:
                    counts["magenta"] += 1
                elif max(r, g, b) < 30:
                    counts["void"] += 1  # (past the panel's edge: the pretend head sways)
                else:
                    counts["design"] += 1  # (or the laser's dot: a few)
        try:
            from PySide import QtGui

            QtGui.QImage(path).save(os.path.join(h.OUT_DIR, "vr-panel.png"))
        except Exception:
            pass
        # (the design alone covers more than 150 of these: B the eye sees the design)
        h.check("B a panel behind the design is drawn over it", counts["design"] < 30 and counts["magenta"] > 500,
                counts)
    S.pop("panel").destroy()


# -- B2 -------------------------------------------------------------------------------------------
TOLD = "Shell needs a solid: make one first (Create Sketch, then Extrude)."
TIP = "A tip of the desktop's own mouse"


def vm():
    from fission180 import vr_messages

    return vr_messages


def _drawn(text):
    return next((kind for t, kind in reversed(vm().drawn()) if t == text), None)


def b2_told():
    from fission180 import commands

    S["buzzes_before"] = len(ctx().buzzes)
    commands.tell(TOLD)


b2_told.done = lambda: _drawn(TOLD) is not None
b2_told.done_what = "the told message drawn in VR's message line"


def b2_told_seen():
    from PySide import QtWidgets

    from fission180 import vr_room_core

    h.check("B2 commands.tell's message shows in VR's message line (in VR on the PC too), as a refusal",
            _drawn(TOLD) == "refusal", vm().drawn()[-3:])
    layer = next(slot.layer for slot in ctx().slots if slot.name == "messages")
    drawn = layer.drawn
    h.check("B2 ... on the right controller, under the scale label",
            drawn is not None and drawn.parent is ctx().room.right and drawn.pose is not None
            and drawn.pose[0][2] > vr_room_core.STATUS_AT[2], drawn.pose if drawn is not None else None)
    buzzes = ctx().buzzes[S["buzzes_before"]:]
    h.check("B2 ... with a short buzz on the right controller", any(b[0] == 1 for b in buzzes), buzzes)
    # (the desktop's own tip: commands.tell still runs as before, its report line says so; whether
    # the tip is still up depends on events VR's laser sends, a tip hides on any Leave)
    h.check("B2 ... and commands.tell itself still ran (its report line: the desktop's tip as before)",
            TOLD in h.report_text())
    QtWidgets.QToolTip.hideText()
    QtWidgets.QToolTip.showText(Gui.getMainWindow().mapToGlobal(QtCore.QPoint(80, 80)), TIP, Gui.getMainWindow())
    mark()


b2_told_seen.done = frames_since(40)
b2_told_seen.done_what = "40 more frames with a desktop tooltip shown"


def b2_tip():
    from PySide import QtWidgets

    h.check("B2 a desktop tooltip is not put in VR's message line on the PC (the desk's own mouse)",
            _drawn(TIP) is None and all(text != TIP for _s, _k, text in vm().history()), vm().drawn()[-3:])
    QtWidgets.QToolTip.hideText()


# -- C --------------------------------------------------------------------------------------------
def c_green():
    from fission180 import vr_settings

    c = ctx()
    c.set_background((0, 255, 0))
    h.check("C the void shows the green-screen colour", c.background == (0, 255, 0) and c.keying, (c.background, c.keying))
    h.check("C ... remembered for next time, keying on", vr_settings.background_rgb() == (0, 255, 0)
            and vr_settings.keying(), (vr_settings.background_rgb(), vr_settings.keying()))
    if S["xr"] is not None:
        h.check("C ... and the module was told", S["xr"].background == (0.0, 1.0, 0.0, 1.0), S["xr"].background)
    mark()
    if S["pictures"]:
        vv().snapshot(os.path.join(h.OUT_DIR, "vr-green.ppm"))


c_green.done = frames_since(10)
c_green.done_what = "10 frames on green"


def c_near_key():
    """A key colour right on VR's own colours (Fission blue: the laser, the grid in Dark)."""
    from fission180 import vr_settings

    if S["pictures"]:
        facts = eye_picture("vr-green")
        if facts is not None:
            h.check("C the eye's picture turned green", facts["green"] > facts["pixels"] * 0.4, facts)
    c = ctx()
    c.set_background((63, 169, 245))
    h.check("C any red, green and blue: (63, 169, 245)", vr_settings.background_rgb() == (63, 169, 245)
            and c.background == (63, 169, 245), (vr_settings.background_rgb(), c.background))
    if S["xr"] is not None:
        h.check("C ... sent to the module", close(S["xr"].background, (63 / 255.0, 169 / 255.0, 245 / 255.0, 1.0)),
                S["xr"].background)
    mark()


c_near_key.done = frames_since(5)
c_near_key.done_what = "5 frames with a key colour near VR's own"


def c_clear_of_key():
    from fission180 import vr_look

    room = ctx().room
    key = (63, 169, 245)

    def far(field):
        rgb = tuple(int(round(v * 255)) for v in field[0].getValue())
        return vr_look.distance(rgb, key) >= vr_look.KEY_DISTANCE - 1.0, rgb

    for name, field in (("laser", room.laser_colour.rgb), ("floor grid", room.floor_colour.rgb)):
        ok, rgb = far(field)
        h.check("C clear of the key colour: the %s" % name, ok, rgb)
    # the drawn controllers (vr_controller): every resting colour, and the letters
    for side, controller in zip(("left", "right"), room.controllers):
        if controller is None:  # (the simple shape: its material)
            ok, rgb = far(room.controller_material.diffuseColor)
            h.check("C clear of the key colour: the %s controller (simple)" % side, ok, rgb)
            continue
        palette = controller.palette or {}
        near = [(n, palette.get(n)) for n in ("light", "dark", "label", "accent", "line")
                if palette.get(n) is None
                or vr_look.distance(tuple(int(round(v * 255)) for v in palette[n]), key) < vr_look.KEY_DISTANCE - 1.0]
        h.check("C clear of the key colour: the %s controller's plastic, face, letters and lights" % side, not near, near)
        shown = controller.texture_colours or []
        nearest = min((vr_look.distance(c, key) for c in shown), default=None)
        h.check("C ... its texture as drawn", nearest is not None and nearest >= 0.9 * vr_look.KEY_DISTANCE,
                (nearest, len(shown)))
    h.check("C ... the scale label too", vr_look.distance(room.label.colour, key) >= vr_look.KEY_DISTANCE
            and vr_look.distance(room.label.backing, key) >= vr_look.KEY_DISTANCE, (room.label.colour, room.label.backing))
    h.check("C the look's colours near the key are listed (the ≡ menu's warning)",
            "accent" in [n for n, _c in vr_look.key_conflicts(key)], vr_look.key_conflicts(key))


def c_black():
    """The black preset: the drawn controllers' dark plastic must not be keyed out with it."""
    ctx().set_background((0, 0, 0))
    mark()


c_black.done = frames_since(5)
c_black.done_what = "5 frames with a black key"


def c_black_clear():
    from fission180 import vr_look

    room = ctx().room
    key = (0, 0, 0)
    for side, controller in zip(("left", "right"), room.controllers):
        if controller is None or not controller.texture_colours:
            h.check("C black key: the %s controller is the drawn, textured one" % side, False, controller)
            continue
        dark = tuple(int(round(v * 255)) for v in controller.palette["dark"])
        h.check("C black key: the %s controller's dark face is not keyed out" % side,
                vr_look.distance(dark, key) >= vr_look.KEY_DISTANCE - 1.0, dark)
        nearest = min(vr_look.distance(c, key) for c in controller.texture_colours)
        h.check("C ... nor anything on its texture", nearest >= 0.9 * vr_look.KEY_DISTANCE, nearest)
    ctx().set_background((63, 169, 245))  # (back to the colour c_off expects to be kept)
    mark()


c_black_clear.done = frames_since(5)
c_black_clear.done_what = "5 frames back on (63, 169, 245)"


def c_off():
    from fission180 import vr_settings, vr_settings_core

    c = ctx()
    c.set_background(None)  # Off
    h.check("C Off: the plain dark void again", not c.keying and c.background == vr_settings_core.VOID_RGB,
            (c.keying, c.background))
    h.check("C ... remembered, the colour kept", not vr_settings.keying() and vr_settings.background_rgb() == (63, 169, 245))
    mark()


c_off.done = frames_since(5)
c_off.done_what = "5 frames with keying off"


def c_back():
    from fission180 import vr_look

    look = vr_look.current()
    h.check("C keying off: VR's colours are the look's own again",
            close(ctx().room.laser_colour.rgb[0].getValue(), vr_look.rgb01(look["laser"]), 1e-3) and look["laser"] == "#3fa9f5",
            look["laser"])


# -- S: the settings and the skyboxes --------------------------------------------------------------
def _params():
    from fission180 import vr_settings

    return App.ParamGet(vr_settings.PARAMS)


def s_settings():
    from fission180 import vr_look, vr_settings, vr_settings_core

    c = ctx()
    # the old names migrate: a chosen preset becomes the colour, keying on; black (stored at every
    # start before round 2) becomes keying off
    p = _params()
    for old, colour, keying in (("magenta", (255, 0, 255), True), ("black", vr_settings_core.DEFAULT_KEY_RGB, False)):
        p.RemString(vr_settings.KEY_COLOUR_KEY)
        p.SetString(vr_settings.OLD_BACKGROUND_KEY, old)
        h.check("S the old VRBackground %r migrates" % old,
                vr_settings.keying() is keying and vr_settings.background_rgb() == colour, (vr_settings.keying(),
                                                                                            vr_settings.background_rgb()))
        h.check("S ... and is removed", p.GetString(vr_settings.OLD_BACKGROUND_KEY, "") == "")
    vr_settings.set_background_rgb((12, 200, 3))
    vr_settings.set_keying(True)
    vr_settings.set_skybox("matrix")
    vr_settings.set_smoothing("strong")
    c.apply_settings()
    h.check("S the settings round trip", (vr_settings.background_rgb(), vr_settings.keying(), vr_settings.skybox(),
                                          vr_settings.smoothing()) == ((12, 200, 3), True, "matrix", "strong"))
    h.check("S ... ctx.apply_settings() applies them", c.keying and c.background == (12, 200, 3)
            and c.smoothing == "strong" and c.skybox == "matrix" and vr_look.key_rgb() == (12, 200, 3),
            (c.keying, c.background, c.smoothing, c.skybox, vr_look.key_rgb()))
    if S["xr"] is not None:
        h.check("S ... the module was told", close(S["xr"].background, (12 / 255.0, 200 / 255.0, 3 / 255.0, 1.0)),
                S["xr"].background)
    h.check("S no skybox while keying (a green-screen colour in use)", not c.room.skybox.shown(), c.room.skybox.kind)
    drawn = [d for d in c.room.controllers if d is not None]
    h.check("S the drawn controllers at the size chosen (115 % unless changed: Luca, 2026-12-13)",
            len(drawn) == 2 and all(close(d.size.scaleFactor.getValue().getValue(), (1.15, 1.15, 1.15)) for d in drawn)
            and vr_settings.controller_size() == 1.15,
            [d.size.scaleFactor.getValue().getValue() for d in drawn])
    vr_settings.set_controller_size(1.25)
    c.apply_settings()
    h.check("S ... another size chosen on the VR page: drawn at once",
            all(close(d.size.scaleFactor.getValue().getValue(), (1.25, 1.25, 1.25)) for d in drawn),
            [d.size.scaleFactor.getValue().getValue() for d in drawn])
    _params().RemFloat(vr_settings.CONTROLLER_SIZE_KEY)  # (as it was: the default)
    c.apply_settings()
    # where the drawn controllers sit (Luca, 2026-12-13: "their location in real space is
    # definitely off"): the runtime's own fix (Virtual Desktop: 2 cm up the handle) + the VR page's
    from fission180 import vr_input

    runtime = (c.info or {}).get("runtime")
    h.check("S the controllers' fit follows the runtime (%s)" % runtime,
            close(vr_input.FIT, vr_settings_core.controller_fit_m(runtime, (0.0, 0.0)))
            and vr_settings.controller_fit() == (0.0, 0.0), vr_input.FIT)
    vr_settings.set_controller_fit((1.0, -0.5))
    c.apply_settings()
    want = vr_settings_core.controller_fit_m(runtime, (0.0, 0.0))
    want = (want[0], want[1] + 0.005, want[2] - 0.01)
    h.check("S ... nudged on the VR page: 1 cm up the handle, half a cm back",
            close(vr_input.FIT, want) and vr_settings.controller_fit() == (1.0, -0.5), (vr_input.FIT, want))
    _params().RemString(vr_settings.CONTROLLER_FIT_KEY)  # (as it was)
    c.apply_settings()
    vr_settings.set_keying(False)
    c.apply_settings()
    h.check("S keying off: the matrix skybox shows", c.room.skybox.kind == "matrix" and c.room.skybox.shown(),
            c.room.skybox.kind)
    h.check("S ... over the plain dark void", c.background == vr_settings_core.VOID_RGB and vr_look.key_rgb() is None)
    S["offset"] = c.room.skybox.offset()
    mark()


s_settings.done = frames_since(20)
s_settings.done_what = "20 frames of the matrix skybox"


def s_falls():
    from fission180 import vr_settings

    c = ctx()
    now = c.room.skybox.offset()
    h.check("S the matrix's characters fall (its texture slides)", now is not None and now != S["offset"]
            and now[0] == 0.0, (S["offset"], now))
    at = tuple(c.room.skybox.place.translation.getValue().getValue())
    h.check("S the skybox follows the head's position", close(at, c.frame.head[0], 1e-4), (at, c.frame.head[0]))
    h.new_errors()
    seen = {}
    for kind, _label in vr_settings.SKYBOXES:
        vr_settings.set_skybox(kind)
        c.apply_settings()
        seen[kind] = (c.room.skybox.kind, c.room.skybox.shown())
    h.check("S every skybox switches on, Off switches it off",
            seen == {"off": (None, False), "gradient": ("gradient", True), "vaporwave": ("vaporwave", True),
                     "matrix": ("matrix", True), "city": ("city", True)}, seen)
    vr_settings.set_skybox("vaporwave")
    c.apply_settings()
    mark()
    if S["pictures"]:
        vv().snapshot(os.path.join(h.OUT_DIR, "vr-vaporwave.ppm"))


s_falls.done = frames_since(10)
s_falls.done_what = "10 frames of the vaporwave skybox"


def s_done():
    from fission180 import vr_settings

    said = h.new_errors()
    h.check("S the skyboxes drew without a warning", not said, said)
    if S["pictures"]:
        path = os.path.join(h.OUT_DIR, "vr-vaporwave.ppm")
        ok, message = vv().snapshot(path)
        h.check("S the left eye's picture is kept (vr-vaporwave)", ok, message)
        if ok:
            w, hgt, px = read_ppm(path)
            pink = total = 0
            for y in range(0, hgt, 2):
                for x in range(0, w, 2):
                    i = (y * w + x) * 3
                    r, g, b = px[i], px[i + 1], px[i + 2]
                    total += 1
                    pink += r > 40 and b > 30 and r > g + 25  # (the purple sky, the pink glow and grid)
            try:
                from PySide import QtGui

                QtGui.QImage(path).save(os.path.join(h.OUT_DIR, "vr-vaporwave.png"))
            except Exception:
                pass
            h.check("S (picture) the vaporwave sky is seen around the design", pink > total * 0.25, (pink, total))
    vr_settings.set_skybox("off")
    vr_settings.set_smoothing("off")  # (the next steps check exact positions)
    ctx().apply_settings()
    h.check("S back to no skybox", not ctx().room.skybox.shown())


# -- D --------------------------------------------------------------------------------------------
def d_grab():
    S["before"] = ctx().world.position
    hands().then(3, right=dict(at=R0)).then(3, right=dict(squeeze=1.0))


d_grab.done = lambda: hands().done()
d_grab.done_what = "the right grip held"


def d_move():
    h.check("D holding alone does not move the world", close(ctx().world.position, S["before"]),
            (ctx().world.position, S["before"]))
    hands().then(5, right=dict(at=R1))


d_move.done = lambda: hands().done()
d_move.done_what = "the right hand moved"


def d_let_go():
    from fission180 import vr_math as m

    c = ctx()
    moved = m.sub(c.world.position, S["before"])
    h.check("D the world moved with the hand, exactly", close(moved, m.sub(R1, R0)), moved)
    h.check("D still true size", c.world.scale == 1.0, c.world.scale)
    h.check("D the laser dims while a grip holds the world", c.room._dim is True)
    S["before"] = c.world.position
    hands().then(3, right=dict(squeeze=0.0))


d_let_go.done = lambda: hands().done()
d_let_go.done_what = "the right grip let go"


def d_checked():
    c = ctx()
    h.check("D let go: the world stays", close(c.world.position, S["before"]), c.world.position)
    h.check("D ... and nothing holds it", c.room.grab.holding() == 0)


# -- S --------------------------------------------------------------------------------------------
TURN = (0.0, 0.17364817766693033, 0.0, 0.984807753012208)  # 20 degrees about the room's up (to the left)
NO_TURN = (0.0, 0.0, 0.0, 1.0)


class _Recorder:
    """A layer that writes down, every frame: the world as seen, the right hand's pose as the
    pretend headset gave it (vr_drive's script: not what VR made of it), where the right
    controller is drawn, and the laser as drawn (the steps then look at exactly which frame did
    what)."""

    name = "test_recorder"

    def __init__(self):
        self.rows = []
        self.on = True

    def update(self, ctx):
        from fission180 import vr_math as m

        if self.on:
            state = hands().state[1]
            hand = (m.add(head_anchor(), state["at"]), tuple(state.get("turn") or NO_TURN))
            drawn = ctx.room._follow[1].transform
            self.rows.append({
                "world": (ctx.world.position, ctx.world.orientation),
                "hand": hand,
                "drawn": (tuple(drawn.translation.getValue().getValue()), tuple(drawn.rotation.getValue().getValue())),
                "laser": ctx.laser.direction,
                "aim": m.forward(hand[1]),  # (the pretend controller's grip and aim are the same pose)
            })

    def close(self):
        self.on = False


def same_turn(a, b, tol=1e-6):
    """The same turn (a quaternion and its negative are the same turn)."""
    return close(a, b, tol) or close(a, tuple(-x for x in b), tol)


def degrees_between(a, b):
    from fission180 import vr_math as m

    return math.degrees(math.acos(max(-1.0, min(1.0, m.dot(m.normalized(a), m.normalized(b))))))


def where_the_hand_put_it():
    """The world (position, orientation) carried from S["before"] by the right hand going from
    R1 straight ahead to R0 turned TURN, as if glued to it."""
    from fission180 import vr_math as m

    position, orientation = S["before"]
    h0, h1 = m.add(head_anchor(), R1), m.add(head_anchor(), R0)
    return m.add(h1, m.qrot(TURN, m.sub(position, h0))), m.qnormalized(m.qmul(TURN, orientation))


def s_smooth():
    from fission180 import vr_settings

    p = _params()
    p.RemString(vr_settings.SMOOTHING_KEY)
    p.SetString(vr_settings.OLD_SMOOTHING_KEY, "normal")  # (a level chosen for the old smoothing, vr.2.2)
    level = vr_settings.smoothing()
    h.check("S Smoothing is Strong by default", level == "strong", level)
    old = p.GetString(vr_settings.OLD_SMOOTHING_KEY, "")
    h.check("S ... a level chosen for the old smoothing (vr.2.2) is not carried over, and is removed", old == "", old)
    c = ctx()
    c.apply_settings()
    h.check("S ... and in use", c.smoothing == "strong", c.smoothing)
    S["before"] = (c.world.position, c.world.orientation)
    S["recorder"] = _Recorder()
    vv().add_layer(S["recorder"])
    hands().then(3, right=dict(at=R1, turn=NO_TURN, squeeze=1.0)).then(2, right=dict(at=R0, turn=TURN))


s_smooth.done = lambda: hands().done()
s_smooth.done_what = "Smoothing Strong: the right grip held, the hand moved and turned"


def s_following():
    from fission180 import vr_math as m

    rows = S["recorder"].rows
    moved_to = m.add(head_anchor(), R0)
    moved = [r for r in rows if close(r["hand"][0], moved_to, 1e-12)]
    want = where_the_hand_put_it()
    start = S["before"][0]
    parts = [1.0 - m.length(m.sub(want[0], r["world"][0])) / m.length(m.sub(want[0], start)) for r in moved[:2]]
    h.check("S the world follows the hand with weight: in the frames the hand moved, part of the way",
            len(parts) == 2 and 0.02 < parts[0] < parts[1] < 0.9, parts)
    wrong = [(r["drawn"], r["hand"]) for r in rows
             if not (close(r["drawn"][0], r["hand"][0], 1e-6) and same_turn(r["drawn"][1], r["hand"][1]))]
    h.check("S the drawn controller is exactly at the hand, every frame (never smoothed)",
            bool(moved) and not wrong, wrong[:2])
    lag = [degrees_between(r["laser"], r["aim"]) for r in moved[:2]]
    h.check("S the laser has weight: it lags behind where the aim points (turned 20 degrees), less each frame",
            len(lag) == 2 and 20.0 > lag[0] > lag[1] > 1.0, lag)
    c = ctx()
    drawn = c.room.controllers[1]
    grip = drawn.parts["grip"] if drawn is not None else None
    turned = None
    if grip is not None and grip.moved is not None:
        turned = 2.0 * math.acos(min(abs(grip.moved[1][3]), 1.0))
    h.check("S the drawn controller turns its grip button in (as the real one's)",
            turned is not None and turned > 0.1, (turned, grip.moved if grip is not None else None))
    h.check("S ... and lights it in the look's accent colour", grip is not None and grip.level == 1.0,
            grip.level if grip is not None else None)
    hands().then(200)  # (2.8 s at 72 frames a second; settled after about 1.4 s, 10 weights)


s_following.done = lambda: hands().done()
s_following.done_what = "the hand held still for 200 frames"


def s_settled():
    from fission180 import vr_math as m

    c = ctx()
    want = where_the_hand_put_it()
    h.check("S held still: the world settles exactly where the hand put it (moved and turned with it)",
            close(c.world.position, want[0], 1e-9) and same_turn(c.world.orientation, want[1], 1e-9)
            and c.room.grab.settled(), (c.world.position, c.world.orientation, want))
    aim = m.normalized(m.forward(TURN))  # (where the pretend controller points)
    h.check("S ... and the laser settles exactly where the aim points", close(c.laser.direction, aim, 1e-12),
            (c.laser.direction, aim))
    S["recorder"].close()
    S.pop("trigger_seen", None)
    hands().then(3, right=dict(trigger=1.0))


def _pulled_then_let_go():
    """The trigger pulled for 3 frames: the drawn trigger looked at and the trigger let go at once,
    in the same look (not a step later: the harness settling between two steps took 1.4 s of real
    time, over Select Other's 1 s long press, which opened over whatever the laser was on and
    swallowed the next steps' input: xr_check, 2026-12-14)."""
    if not hands().done():
        return False
    if "trigger_seen" not in S:
        c = ctx()
        trigger = c.room.controllers[1].parts["trigger"] if c.room.controllers[1] is not None else None
        S["trigger_seen"] = (trigger is not None and trigger.moved is not None and abs(trigger.moved[1][3]) < 0.999,
                             trigger.moved if trigger is not None else None)
        hands().then(3, right=dict(squeeze=0.0, trigger=0.0, turn=NO_TURN))
        return False
    return True


s_settled.done = _pulled_then_let_go
s_settled.done_what = "the right trigger pulled, looked at, and let go"


def s_trigger():
    from fission180 import vr_settings

    c = ctx()
    turned, moved = S.get("trigger_seen") or (False, None)
    h.check("S the drawn trigger is pulled", turned, moved)
    vr_settings.set_smoothing("off")  # (the next steps check exact positions)
    c.apply_settings()


s_trigger.done = lambda: hands().done()
s_trigger.done_what = "smoothing off again"


SHOW_AT = (0.07, -0.07, -0.22)  # the right hand held up in front of the eyes
SHOW_TURN = (0.7660444, 0.0, 0.0, 0.6427876)  # (a turn of 100 degrees about X: its face towards you)


def _shot_path(name):
    return os.path.join(h.OUT_DIR, name + ".ppm")


def s_hide():
    if S["pictures"]:
        hands().then(10, right=dict(active=False))


s_hide.done = lambda: not S["pictures"] or hands().done()
s_hide.done_what = "(pictures) the right controller away"


def s_hidden():
    if S["pictures"]:
        vv().snapshot(_shot_path("vr-no-controller"))  # (asks for the next picture)
        mark()


s_hidden.done = lambda: not S["pictures"] or frames_since(5)()
s_hidden.done_what = "(pictures) 5 frames without the right controller"


def s_show():
    if not S["pictures"]:
        return
    S["no_controller"] = eye_picture("vr-no-controller")
    hands().then(12, right=dict(active=True, at=SHOW_AT, turn=SHOW_TURN))


s_show.done = lambda: not S["pictures"] or hands().done()
s_show.done_what = "(pictures) the right controller held up in front of the eyes"


def s_shown():
    if S["pictures"]:
        vv().snapshot(_shot_path("vr-controller"))  # (asks for the next picture)
        mark()


s_shown.done = lambda: not S["pictures"] or frames_since(5)()
s_shown.done_what = "(pictures) 5 frames with the right controller in view"


def s_seen():
    if not S["pictures"]:
        return
    eye_picture("vr-controller")
    try:
        w, hgt, without = read_ppm(_shot_path("vr-no-controller"))
        w2, hgt2, with_it = read_ppm(_shot_path("vr-controller"))
        changed = 0
        if (w, hgt) == (w2, hgt2):
            for i in range(0, len(with_it) - 2, 3):
                if sum(abs(with_it[i + k] - without[i + k]) for k in range(3)) > 30:
                    changed += 1
        h.check("S the eye sees the drawn controller in front of it", changed > w * hgt * 0.02, (changed, w, hgt))
    except Exception as exc:
        h.check("S the eye sees the drawn controller in front of it", False, exc)
    hands().then(3, right=dict(at=R0, turn=(0.0, 0.0, 0.0, 1.0)))


s_seen.done = lambda: not S["pictures"] or hands().done()
s_seen.done_what = "(pictures) the right hand back"


def head_anchor():
    """Where the pretend hands are measured from (vr_drive.Hands.anchor: the head's first
    position)."""
    anchor = getattr(hands(), "anchor", None)
    return tuple(anchor) if anchor is not None else head_xyz()


# -- E --------------------------------------------------------------------------------------------
def e_apart():
    hands().then(3, left=dict(at=(-0.15, -0.3, -0.4), squeeze=1.0), right=dict(at=(0.15, -0.3, -0.4), squeeze=1.0))
    hands().then(3, left=dict(at=(-0.3, -0.3, -0.4)), right=dict(at=(0.3, -0.3, -0.4)))


e_apart.done = lambda: hands().done()
e_apart.done_what = "both grips pulled apart"


def e_back():
    from fission180 import vr_room_core

    c = ctx()
    h.check("E pulled apart: twice the size", abs(c.world.scale - 2.0) < 1e-9, c.world.scale)
    h.check("E the label says 2x", c.room.label_text() == "2x", c.room.label_text())
    h.check("E ... in amber, not Fission blue", c.room.label.colour == vr_room_core.SCALED_COLOUR, c.room.label.colour)
    S["buzzes"] = len(c.buzzes)
    hands().then(3, left=dict(at=(-0.155, -0.3, -0.4)), right=dict(at=(0.155, -0.3, -0.4)))


e_back.done = lambda: hands().done()
e_back.done_what = "both grips back near true size"


def e_let_go():
    from fission180 import vr_room_core

    c = ctx()
    h.check("E near true size it snaps to exactly 1:1", c.world.scale == 1.0, repr(c.world.scale))
    h.check("E the label says 1:1", c.room.label_text() == "1:1", c.room.label_text())
    h.check("E ... in Fission blue", c.room.label.colour == vr_room_core.TRUE_COLOUR, c.room.label.colour)
    buzzed = sorted({b[0] for b in c.buzzes[S["buzzes"]:]})
    h.check("E a buzz in both hands when it snapped", buzzed == [0, 1], c.buzzes[S["buzzes"]:])
    if S["xr"] is not None:
        h.check("E ... sent to the module", len({x[0] for x in S["xr"].haptics}) == 2, S["xr"].haptics)
    hands().then(3, left=dict(squeeze=0.0), right=dict(squeeze=0.0))


e_let_go.done = lambda: hands().done()
e_let_go.done_what = "both grips let go"


# -- P: bare hands (hand tracking) only move and zoom the world (Luca, 2026-12-11: "the full control
# of Fission will need controllers ... hand tracking would only be used to resize and move the
# workspace") -----------------------------------------------------------------------------------
def p_hands():
    hands().then(3, left=dict(tracked=True, pinch=False, at=(-0.15, -0.3, -0.4)),
                 right=dict(tracked=True, pinch=False, at=(0.15, -0.3, -0.4), trigger=1.0))


p_hands.done = lambda: hands().done()
p_hands.done_what = "two tracked bare hands"


def p_pinch():
    c = ctx()
    h.check("P a tracked right hand is a hand, not a controller", c.frame.hands[1].source == "hand",
            c.frame.hands[1].source)
    h.check("P ... and gives no laser", c.laser.origin is None and c.laser.direction is None, c.laser.origin)
    h.check("P ... none drawn", c.room.laser_switch.whichChild.getValue() == -1,
            c.room.laser_switch.whichChild.getValue())
    S["scale"] = c.world.scale
    hands().then(3, left=dict(pinch=True), right=dict(pinch=True))
    hands().then(3, left=dict(at=(-0.3, -0.3, -0.4)), right=dict(at=(0.3, -0.3, -0.4)))


p_pinch.done = lambda: hands().done()
p_pinch.done_what = "both hands pinching, pulled apart"


def p_controllers():
    c = ctx()
    h.check("P pinching both hands still zooms the world", abs(c.world.scale - 2.0 * S["scale"]) < 1e-9,
            (c.world.scale, S["scale"]))
    hands().then(3, left=dict(at=(-0.155, -0.3, -0.4)), right=dict(at=(0.155, -0.3, -0.4)))
    hands().then(3, left=dict(pinch=False), right=dict(pinch=False))
    hands().then(3, left=dict(tracked=False, trigger=0.0), right=dict(tracked=False, trigger=0.0))


p_controllers.done = lambda: hands().done()
p_controllers.done_what = "the controllers back"


def p_checked():
    c = ctx()
    h.check("P ... and snaps back to exactly 1:1", c.world.scale == 1.0, repr(c.world.scale))
    h.check("P the controllers back: the laser again", c.laser.origin is not None
            and c.room.laser_switch.whichChild.getValue() != -1)


# -- F --------------------------------------------------------------------------------------------
def f_reset():
    from fission180 import vr_math as m

    c = ctx()
    c.world.scale = 3.0
    c.world.position = m.add(c.world.position, (0.4, 0.3, 0.2))
    expected = c.world.copy()
    m.place_in_front(expected, c.frame.head, c.room.size_mm)
    c.reset_world()
    h.check("F reset: true size", c.world.scale == 1.0, c.world.scale)
    h.check("F ... in front of you again", close(c.world.position, expected.position)
            and close(c.world.orientation, expected.orientation), (c.world.position, expected.position))
    mark()


f_reset.done = frames_since(3)
f_reset.done_what = "3 frames after the reset"


def f_checked():
    h.check("F the label says 1:1 after the reset", ctx().room.label_text() == "1:1", ctx().room.label_text())


# -- G, H -----------------------------------------------------------------------------------------
def press(name, frames_down=3, value=True):
    """The left hand's button `name` down for frames_down frames, then up."""
    up = 0.0 if name == "trigger" else False
    hands().then(frames_down, left={"at": LEFT, name: value}).then(3, left={name: up})


def g_menu_tap():
    hands().then(2, left=dict(at=LEFT))
    press("menu", 4)  # a tap: under MENU_TAP_S also at xr_check's ~15 pictures a second


g_menu_tap.done = lambda: hands().done()
g_menu_tap.done_what = "a short press of ≡"


def g_menu_hold():
    h.check("G a short press of ≡ opens the menu", ctx().open_panel == "menu", ctx().open_panel)
    press("menu", 60)  # 60 / 72 s: held (Virtual Desktop's menu)


g_menu_hold.done = lambda: hands().done()
g_menu_hold.done_what = "≡ held"


def g_menu_again():
    h.check("G holding ≡ does nothing (Virtual Desktop's own menu)", ctx().open_panel == "menu", ctx().open_panel)
    press("menu", 4)


g_menu_again.done = lambda: hands().done()
g_menu_again.done_what = "a short press of ≡"


def h_x():
    h.check("G ≡ again closes the menu", ctx().open_panel.name is None, ctx().open_panel)
    press("primary")


h_x.done = lambda: hands().done()
h_x.done_what = "X pressed"


def h_y():
    h.check("H X opens the browser panel", ctx().open_panel == "x", ctx().open_panel)
    press("secondary")


h_y.done = lambda: hands().done()
h_y.done_what = "Y pressed"


def h_y_again():
    h.check("H Y replaces it with the palette", ctx().open_panel == "y", ctx().open_panel)
    press("secondary")


h_y_again.done = lambda: hands().done()
h_y_again.done_what = "Y pressed again"


def h_x_again():
    h.check("H Y again closes it", not ctx().open_panel, ctx().open_panel)
    press("primary")


h_x_again.done = lambda: hands().done()
h_x_again.done_what = "X pressed"


def h_trigger():
    h.check("H X opens it again", ctx().open_panel == "x", ctx().open_panel)
    press("trigger", value=1.0)


h_trigger.done = lambda: hands().done()
h_trigger.done_what = "the left trigger pulled"


def h_checked():
    h.check("H the left trigger closes what is open", ctx().open_panel.name is None, ctx().open_panel)
    press("secondary")


h_checked.done = lambda: hands().done()
h_checked.done_what = "Y pressed"


def _menus():
    """The menus layer (vr_menus), or None."""
    menus = [slot.layer for slot in ctx().slots if slot.name == "menus" and slot.on]
    return menus[0] if menus else None


def _palette():
    """What the Y palette shows (the menus layer's state), or {}."""
    menus = _menus()
    return menus.state() if menus is not None else {}


def h_fan():
    h.check("H2 Y opens the palette", ctx().open_panel == "y", ctx().open_panel)
    # the left stick tilted all the way up (Luca's stick drifts: it never opens a group)
    hands().then(4, left={"stick": (0.0, 1.0)}).then(3, left={"stick": (0.0, 0.0)})


h_fan.done = lambda: hands().done()
h_fan.done_what = "the left stick tilted all the way"


def h_fold():
    h.check("H2 the stick all the way opens no group", _palette().get("fanned") is None, _palette().get("fanned"))
    h.check("H2 ...it highlights a tool", _palette().get("highlight") in (_palette().get("tools") or []),
            _palette().get("highlight"))
    # the top group opened as the laser + trigger open it (vr_menus' own scenario aims the laser)
    menus = _menus()
    if menus is not None:
        menus.palette.choose(("group", 0))
    h.check("H2 a group fanned out", _palette().get("fanned") is not None, _palette().get("fanned"))
    press("trigger", value=1.0)


h_fold.done = lambda: hands().done()
h_fold.done_what = "the left trigger pulled"


def h_fold_checked():
    """Luca's drafts: the left trigger backs out, one step at a time."""
    h.check("H2 the left trigger first folds the group back", _palette().get("fanned") is None,
            _palette().get("fanned"))
    h.check("H2 ...and the palette stays open", ctx().open_panel == "y" and _palette().get("palette_shown"),
            (ctx().open_panel, _palette().get("palette_shown")))
    press("trigger", value=1.0)


h_fold_checked.done = lambda: hands().done()
h_fold_checked.done_what = "the left trigger pulled again"


def h_back_closed():
    h.check("H2 a second pull closes the palette", ctx().open_panel.name is None, ctx().open_panel)


# -- H3: Pin to Toolbar with A (Luca, 2026-12-13: "The toolbar needs a way to unpin and pin stuff in
# VR. I propose the A button to be the right click") ----------------------------------------------
PIN_TOOL = "Coil"  # a tool of SOLID > CREATE's drop-down with no big icon of its own


def _pins():
    from fission180 import ribbon_pins

    return ribbon_pins.load()


def _aimed_at(spot):
    """The right hand's state with its laser straight onto a panel's pixel (spot: (panel, x_px,
    y_px), as the menus' spot / pin_spot give it), from 0.3 m in front of the panel."""
    from fission180 import vr_math, vr_panels, vr_panels_core

    panel, x, y = spot
    pose = vr_panels.room_pose(panel, ctx()) if panel is not None else None
    if pose is None:
        return None
    origin, direction = vr_panels_core.aim_ray(pose, panel.width_m, panel.height_m, x / float(panel.w_px),
                                               y / float(panel.h_px), back=0.3)
    anchor = hands().anchor
    return {"at": tuple(o - a for o, a in zip(origin, anchor)), "turn": vr_math.between((0.0, 0.0, -1.0), direction),
            "active": True}


def right_click_at(spot, button):
    """The right laser on spot, then `button` of the right controller pressed and let go there:
    "trigger" (the left mouse button) or "primary" (A: the right mouse button)."""
    aimed = _aimed_at(spot)
    if not h.check("H3 the laser can be aimed at %s" % (spot[0].name if spot[0] is not None else "a panel"),
                   aimed is not None, spot):
        return
    down, up = (1.0, 0.0) if button == "trigger" else (True, False)
    hands().then(3, right=aimed).then(3, right={button: down}).then(3, right={button: up})


def _create():
    return _palette().get("groups", []).index("CREATE") if "CREATE" in _palette().get("groups", []) else 0


def h3_palette():
    S["right_before"] = dict(hands().state[1])
    h.check("H3 nothing pinned to start with", _pins() == {}, _pins())
    press("secondary")  # Y


h3_palette.done = lambda: hands().done()
h3_palette.done_what = "Y pressed"


def h3_fan():
    h.check("H3 Y opens the palette", ctx().open_panel == "y" and _palette().get("palette_shown"), ctx().open_panel)
    right_click_at(_menus().palette.spot(("group", _create())), "trigger")


h3_fan.done = lambda: hands().done()
h3_fan.done_what = "the laser + trigger on CREATE"


def h3_a_on_tool():
    st = _palette()
    h.check("H3 the laser + trigger fan CREATE out", st.get("fanned") == "CREATE", st.get("fanned"))
    i = (st.get("fan") or []).index(PIN_TOOL) if PIN_TOOL in (st.get("fan") or []) else 0
    right_click_at(_menus().palette.spot(("item", _create(), i)), "primary")


h3_a_on_tool.done = lambda: hands().done()
h3_a_on_tool.done_what = "A on Coil in CREATE's drop-down"


def h3_pin():
    st = _palette()
    h.check("H3 A on Coil opens the pin menu: Pin to Toolbar",
            st.get("pin_menu") == "Pin to Toolbar" and st.get("pin_for") == PIN_TOOL, (st.get("pin_menu"), st.get("pin_for")))
    h.check("H3 ... nothing else: CREATE still fanned out, the palette open",
            st.get("fanned") == "CREATE" and ctx().open_panel == "y", (st.get("fanned"), ctx().open_panel))
    right_click_at(_menus().palette.pin_spot(), "trigger")


h3_pin.done = lambda: hands().done() and PIN_TOOL in _pins().get("solid/create", []) \
    and PIN_TOOL in (_palette().get("tools") or [])
h3_pin.done_what = "Coil pinned to CREATE and on the palette's inner arc"


def _ribbon_bigs(tab_id, group_id):
    from fission180 import shell

    for widget in getattr(shell.ribbon(), "group_widgets", []):
        if widget.tab_id == tab_id and widget.group["id"] == group_id:
            return [b.objectName() for b in widget.buttons]
    return None


def h3_pinned():
    st = _palette()
    h.check("H3 the trigger on Pin to Toolbar pinned it (the desktop's own pins)",
            _pins() == {"solid/create": [PIN_TOOL]}, _pins())
    h.check("H3 the palette's inner arc shows it", PIN_TOOL in (st.get("tools") or []), st.get("tools"))
    bigs = _ribbon_bigs("solid", "create")
    h.check("H3 the desktop ribbon's CREATE shows it too", bigs is not None and "Fission180Big_" + PIN_TOOL in bigs, bigs)
    h.check("H3 the pin menu closed, CREATE still fanned out", st.get("pin_menu") is None and st.get("fanned") == "CREATE",
            (st.get("pin_menu"), st.get("fanned")))
    right_click_at(_menus().palette.spot(("tool", st["tools"].index(PIN_TOOL))), "primary")


h3_pinned.done = lambda: hands().done()
h3_pinned.done_what = "A on Coil on the inner arc"


def h3_unpin():
    st = _palette()
    h.check("H3 A on it on the inner arc: Unpin from Toolbar",
            st.get("pin_menu") == "Unpin from Toolbar" and st.get("pin_for") == PIN_TOOL, (st.get("pin_menu"), st.get("pin_for")))
    right_click_at(_menus().palette.pin_spot(), "trigger")


h3_unpin.done = lambda: hands().done() and _pins() == {} and PIN_TOOL not in (_palette().get("tools") or [PIN_TOOL])
h3_unpin.done_what = "Coil unpinned and off the inner arc"


def h3_unpinned():
    bigs = _ribbon_bigs("solid", "create")
    h.check("H3 Unpin from Toolbar took it off the desktop ribbon too",
            bigs is not None and "Fission180Big_" + PIN_TOOL not in bigs, bigs)
    hands().state[1] = dict(S.pop("right_before", {}))  # (the right hand as it was: no turn)
    press("secondary")  # Y again closes the palette


h3_unpinned.done = lambda: hands().done()
h3_unpinned.done_what = "Y pressed again"


def h3_closed():
    h.check("H3 Y again closes the palette (and the pin menu with it)", ctx().open_panel.name is None
            and _palette().get("pin_menu") is None, (ctx().open_panel, _palette().get("pin_menu")))


# -- I --------------------------------------------------------------------------------------------
class _Counting:
    def __init__(self, name, fail_at=None):
        self.name = name
        self.fail_at = fail_at
        self.updates = 0
        self.closed = 0

    def update(self, _ctx):
        self.updates += 1
        if self.fail_at is not None and self.updates >= self.fail_at:
            raise RuntimeError("a pretend bug in a VR layer")

    def close(self):
        self.closed += 1


def i_layer():
    broken, good = _Counting("test_broken", fail_at=5), _Counting("test_good")
    S["layers"] = broken, good
    h.new_errors()
    vv().add_layer(broken)
    vv().add_layer(good)
    h.wait_for(lambda: good.updates >= 30, "30 frames after a layer broke")
    slots = {s.name: s for s in ctx().slots}
    h.check("I VR keeps running when a layer raises", vv().running())
    h.check("I the broken layer is switched off", not slots["test_broken"].on)
    h.check("I ... asked to clean up, once", broken.closed == 1, broken.closed)
    h.check("I ... and not asked again", broken.updates == 5, broken.updates)
    h.check("I the other layers go on", slots["test_good"].on and good.updates >= 30, good.updates)
    said = [line for line in h.new_errors() if "switched off" in line]
    h.check("I one line in the report view says so", len(said) == 1, said)


# -- J --------------------------------------------------------------------------------------------
def j_view():
    vu().enter_workspace()
    mark()


j_view.done = lambda: vu().active() and frames_since(3)()
j_view.done_what = "the VIEW workspace, 3 frames"


def j_in_view():
    panel = vu().STATE.get("panel")
    h.check("J VR keeps running in View", vv().running())
    h.check("J View shows its VR button, ticked", panel is not None and panel.vr is not None and panel.vr.isChecked())
    h.check("J the floor grid shows in the View workspace", ctx().room.floor_switch.whichChild.getValue() == -3)
    h.check("J ... and no ruler: in View only the bodies (Luca, 2026-12-13)",
            ctx().room.ruler_switch.whichChild.getValue() == -1)
    vu().leave_workspace()


j_in_view.done = lambda: not vu().active()
j_in_view.done_what = "the DESIGN workspace again"


def j_left():
    h.check("J VR survives leaving the View workspace", vv().running())
    mark()


j_left.done = frames_since(10)
j_left.done_what = "10 frames after leaving View"


def j_grid_gone():
    # Luca (2026-12-12): the grid fights the sketch planes while building
    h.check("J ... and hides again outside it", ctx().room.floor_switch.whichChild.getValue() == -1)
    h.check("J ... the ruler back outside View", ctx().room.ruler_switch.whichChild.getValue() == -3)


# -- O: another design in front (the ≡ menu's document tabs, New, Open, Home) ----------------------
def _scene_of(view):
    return int(view.getSceneGraph().this)


def _under_world(view):
    """The view's scene graph is what VR shows: a child of the world node."""
    room = ctx().room
    scene = view.getSceneGraph()
    return any(int(room.world_node.getChild(i).this) == int(scene.this) for i in range(room.world_node.getNumChildren()))


def o_second():
    import Part

    S["first_doc"] = App.ActiveDocument.Name
    S["first_view"] = Gui.ActiveDocument.ActiveView
    doc = App.newDocument("VrSecond")
    box = doc.addObject("Part::Box", "Small")
    box.Length, box.Width, box.Height = 100.0, 50.0, 30.0
    doc.recompute()
    _unused = Part
    S["second_view"] = Gui.getDocument("VrSecond").ActiveView


o_second.done = lambda: ctx() is not None and _scene_of(ctx().view) == _scene_of(S["second_view"])
o_second.done_what = "VR showing the second design"


def o_back():
    c = ctx()
    h.check("O another design in front: VR shows it", _under_world(S["second_view"]))
    h.check("O ... and no longer the first", not _under_world(S["first_view"]))
    h.check("O ... ctx.view is its 3D view", _scene_of(c.view) == _scene_of(S["second_view"]))
    h.check("O ... centred on its middle", close(c.world.centre_mm, (50.0, 25.0, 15.0), 1.0), c.world.centre_mm)
    h.check("O ... at true size, in front of you", c.world.scale == 1.0, c.world.scale)
    from PySide import QtWidgets

    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    for sub in area.subWindowList():
        if S["first_doc"] in sub.windowTitle() or sub.widget() is not None and App.getDocument(S["first_doc"]).Label in sub.windowTitle():
            area.setActiveSubWindow(sub)
            break


o_back.done = lambda: _scene_of(ctx().view) == _scene_of(S["first_view"])
o_back.done_what = "VR showing the first design again"


def o_home():
    h.check("O back to the first design: VR shows it again", _under_world(S["first_view"]))
    h.check("O ... and no longer the second", not _under_world(S["second_view"]))
    h.check("O ... centred on its middle", close(ctx().world.centre_mm, (200.0, 100.0, 50.0), 1.0),
            ctx().world.centre_mm)
    App.closeDocument("VrSecond")


o_home.done = lambda: vv().running() and _scene_of(ctx().view) == _scene_of(S["first_view"])
o_home.done_what = "the second design closed, VR on the first"


def o_checked():
    h.check("O closing the other design keeps VR running", vv().running())
    mark()


o_checked.done = frames_since(5)
o_checked.done_what = "5 more frames"


# -- W: what the desktop says next to the mouse, said in VR (the VR gap audit, items 3, 9, 10) ------
DXF_REFUSAL = "Select a sketch (or a flat face) first, then Save As DXF."


def fb():
    from fission180 import vr_feedback

    return vr_feedback


def fb_layer():
    return fb().STATE["layer"]


def _away():
    """The design moved far behind you (the laser hits nothing), the right hand at R0 aiming
    straight ahead, the trigger let go."""
    from fission180 import vr_math as m

    c = ctx()
    c.reset_world()
    c.world.position = m.add(c.world.position, (0.0, 0.0, 40.0))
    c.room.grab = m.WorldGrab(c.world)
    hands().state[1].update(at=R0, turn=(0.0, 0.0, 0.0, 1.0), active=True, trigger=0.0)


def _degrees(a, b):
    from fission180 import vr_math as m

    return math.degrees(math.acos(max(-1.0, min(1.0, m.dot(m.normalized(a), m.normalized(b))))))


def ms():
    from fission180 import vr_messages

    return vr_messages


def ms_layer():
    return ms().STATE["layer"]


def w_aim():
    slots = {slot.name: slot for slot in ctx().slots}
    h.check("W the messages layer runs (VR's one message line: vr_messages)", "messages" in slots
            and slots["messages"].on and ms_layer() is not None, list(slots))
    h.check("W the feedback layer runs (the working note, the selection box)", "feedback" in slots
            and slots["feedback"].on and fb_layer() is not None, list(slots))
    Gui.Selection.clearSelection()
    _away()
    mark()


w_aim.done = frames_since(5)
w_aim.done_what = "5 frames with the laser in empty space"


def _line_text():
    return (ms().showing() or ("", ""))[0]


def w_refuse():
    h.check("W nothing about DXF on the message line before", _line_text() != DXF_REFUSAL, ms().showing())
    S.pop("said_at", None)
    Gui.runCommand("Fission180_SaveAsDXF")  # nothing selected: refused, the reason next to the mouse


def _refusal_shown():
    """The refusal on the line; the frame's time it was first seen there kept (its time starts
    when it is first shown: vr_messages_core.Line)."""
    if _line_text() != DXF_REFUSAL:
        return False
    S.setdefault("said_at", ctx().frame.time)
    return True


w_refuse.done = _refusal_shown
w_refuse.done_what = "the refusal on VR's message line"


def w_refused():
    from fission180 import vr_look

    lay = ms_layer()
    h.check("W1 a tool refused: VR's message line says why (one line: vr_messages; the round 4's own "
            "line under the laser's dot was merged into it)", ms().showing() == (DXF_REFUSAL, "refusal"),
            ms().showing())
    h.check("W1 ... drawn on the right controller (Luca, 2026-12-12: anchored to it)",
            lay.drawn is not None and lay.drawn.shown and lay.drawn.parent is ctx().room.right,
            lay.drawn.shown if lay.drawn is not None else None)
    painted = lay.drawn.painted if lay.drawn is not None else None
    h.check("W1 ... in orange (the look's refusal colour, the round 4's: readable in every look)",
            painted is not None and painted[1] == vr_look.current()["refusal"], painted)
    h.check("W1 ... and listed on the ≡ menu's Messages page",
            any(text == DXF_REFUSAL and kind == "refusal" for _t, kind, text in ms().history(5)), ms().history(5))
    h.check("W1 the desktop still says it next to the mouse",
            QtWidgets.QToolTip.isVisible() and QtWidgets.QToolTip.text() == DXF_REFUSAL, QtWidgets.QToolTip.text())
    S["alphas"] = []


def _faded():
    lay = ms_layer()
    S.setdefault("alphas", []).append(lay.drawn.alpha if lay.drawn is not None and lay.drawn.shown else 0.0)
    return _line_text() != DXF_REFUSAL


w_refused.done = _faded
w_refused.done_what = "the message faded out"


def w_faded():
    from fission180 import vr_messages_core as core

    waited = ctx().frame.time - S["said_at"]
    want = core.show_seconds(DXF_REFUSAL, core.REFUSAL)  # (its whole time, the fade included)
    h.check("W1 it stays %.1f s (the frame's time: at least until its fade), then goes" % want,
            waited >= want - core.FADE_S, (waited, want))
    alphas = S.get("alphas") or []
    h.check("W1 ... fading out, not cut off", any(0.0 < a < 1.0 for a in alphas), alphas[-12:])
    QtWidgets.QToolTip.hideText()
    QtWidgets.QToolTip.showText(QtCore.QPoint(200, 200), "A <b>tooltip</b> from the desktop", Gui.getMainWindow())
    mark()


w_faded.done = frames_since(10)
w_faded.done_what = "10 frames with a desktop tooltip up"


def w_tooltip():
    h.check("W2 a desktop tooltip is not said in VR on a PC (the desk's mouse raises hover tips that have "
            "nothing to do with VR; what Fission says on purpose goes through commands.tell: vr_messages."
            "SCAN_TOOLTIPS is the Quest's)", "tooltip" not in _line_text(), ms().showing())
    QtWidgets.QToolTip.hideText()
    hands().state[1]["active"] = False  # (a laser on an open sketch never lets the harness settle)
    from fission180 import commands, sketch_ui

    body = commands.find_body()
    planes = sketch_ui.origin_planes(body)
    sketch = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    App.ActiveDocument.recompute()
    S["w_sketch"] = sketch.Name
    Gui.Selection.clearSelection()
    sketch_ui.open_sketch(sketch)


w_tooltip.done = lambda: h.in_sketch() is not None
w_tooltip.done_what = "a sketch open"


def _tool():
    from fission180 import sketch_draw

    return sketch_draw.current_tool()


def _prompt():
    tool = _tool()
    hint = getattr(tool, "hint", None) if tool is not None else None
    return getattr(hint, "prompt", "") if hint is not None else ""


def w_line():
    Gui.runCommand("Fission180_SketchCircle2Point")  # (one of Fission's own tools: sketch_draw.DrawTool)


w_line.done = lambda: _tool() is not None and bool(_prompt()) and ms().showing() == (_prompt(), "prompt")
w_line.done_what = "the 2-Point Circle tool's prompt on VR's message line"


def w_prompt():
    tool = _tool()
    h.check("W3 a sketch tool started: its prompt is VR's message line's text (the desktop's words)",
            ms().showing() == (_prompt(), "prompt") and _prompt().startswith(tool.title),
            (ms().showing(), _prompt()))
    lay = ms_layer()
    h.check("W3 ... drawn, not fading (it lasts as long as the tool runs)",
            lay.drawn is not None and lay.drawn.shown and lay.drawn.alpha == 1.0,
            (lay.drawn.shown, lay.drawn.alpha) if lay.drawn is not None else None)
    S["w_tool"] = tool.title
    tool.say("too short")  # what the tool says when it refuses a click


w_prompt.done = lambda: ms().showing() == ("%s: too short" % S["w_tool"], "refusal")
w_prompt.done_what = "the tool's refusal on VR's message line"


def w_tool_refused():
    from fission180 import commands, vr_look

    lay = ms_layer()
    painted = lay.drawn.painted if lay.drawn is not None else None
    h.check("W3 the tool's refusal shows, in orange", ms().showing() == ("%s: too short" % S["w_tool"], "refusal")
            and painted is not None and painted[1] == vr_look.current()["refusal"], (ms().showing(), painted))
    commands.leave_edit()


w_tool_refused.done = lambda: h.in_sketch() is None and (ms().showing() or ("", ""))[1] != "prompt"
w_tool_refused.done_what = "the sketch closed, its prompt gone from VR"


def w_tool_gone():
    h.check("W3 the tool ended: its prompt is gone from VR", (ms().showing() or ("", ""))[1] != "prompt",
            ms().showing())
    doc = App.ActiveDocument
    if doc.getObject(S.get("w_sketch", "")) is not None:
        doc.openTransaction("Delete the test's sketch")
        doc.removeObject(S.pop("w_sketch"))
        doc.recompute()
        doc.commitTransaction()
    # W4: a design saved once, then changed (the automatic version on close saves it at once)
    import Part

    _unused = Part
    S["first_view"] = Gui.ActiveDocument.ActiveView
    doc = App.newDocument("VrMessages")
    box = doc.addObject("Part::Box", "Small")
    doc.recompute()
    path = os.path.join(h.OUT_DIR, "vr-messages.FCStd")
    if os.path.exists(path):
        os.remove(path)
    doc.saveAs(path)
    box.Length = 20.0
    doc.recompute()
    S["w_path"] = path
    mark()


w_tool_gone.done = frames_since(3)
w_tool_gone.done_what = "a saved design, changed"


def _stamp(path):
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return None


def _module_shown():
    """Frames the VR module ended WITH pictures, as it says itself (status(): "... N frames
    shown ..."; the real module's endFrame counts only those), or None."""
    import re

    try:
        found = re.search(r"(\d+) frames shown", vv()._call("status") or "")
    except Exception:
        found = None
    return int(found.group(1)) if found else None


def _counts():
    """What the frames so far add up to: vr_view's counts, the module's own (the pretend one's:
    every call it saw; the real one's: frames shown with pictures)."""
    xr = S["xr"]
    counts = {"frames": vv().STATE["frames"], "py_renders": vv().STATE["renders"],
              "shown_now": vv().STATE["shown_now"], "in_frame": vv().STATE["in_frame"]}
    if xr is not None:
        counts.update(waits=xr.waits, renders=xr.renders, begun=xr.frames, blank_ends=xr.blank_ends,
                      stray_renders=xr.stray_renders, problems=list(xr.problems))
    else:
        counts.update(module_shown=_module_shown())
    return counts


def _less(after, before, key):
    a, b = after.get(key), before.get(key)
    return None if a is None or b is None else a - b


def w_save():
    from fission180 import versions_ui

    path = S["w_path"]
    doc = App.getDocument("VrMessages")
    before = {"stamp": _stamp(path), "shown_now": vv().STATE["shown_now"],
              "renders": S["xr"].renders if S["xr"] is not None else None, "counts": _counts()}
    seen = []

    def told(text, shown):
        lay = fb_layer()
        seen.append({"text": text, "shown": shown, "stamp": _stamp(path), "shown_now": vv().STATE["shown_now"],
                     "renders": S["xr"].renders if S["xr"] is not None else None, "counts": _counts(),
                     "note": lay.note.shown(), "note_text": lay.note_text, "note_place": lay.note.place})

    label = doc.Label  # (the saved file's name since saveAs)
    fb().ON_WORKING.append(told)
    try:
        saved = versions_ui.save_version_now(doc, "")
    finally:
        fb().ON_WORKING.remove(told)
    h.check("W4 the design was saved (a version)", saved and _stamp(path) != before["stamp"], (saved, before))
    first = seen[0] if seen else {}
    h.check("W4 a working note for the save: 'Saving a version of <the design>...'",
            len(seen) == 1 and first.get("text") == "Saving a version of %s…" % label and first.get("shown"),
            (label, seen))
    h.check("W4 ... a VR frame showing it was shown BEFORE the file was written",
            first.get("stamp") == before["stamp"] and first.get("shown_now") == before["shown_now"] + 1,
            (first, before))
    if S["xr"] is not None:
        h.check("W4 ... the headset got that frame (render) before the save", first.get("renders") == before["renders"] + 1,
                (first.get("renders"), before["renders"]))
    was, now = before["counts"], first.get("counts") or {}
    h.check("W4 (asked outside a frame: no frame was begun)", was["in_frame"] == 0, was)
    if S["xr"] is not None:
        h.check("W4 ... outside a frame: a frame of its own, one wait() and one render(), none ended without pictures",
                _less(now, was, "waits") == 1 and _less(now, was, "renders") == 1 and _less(now, was, "blank_ends") == 0,
                (was, now))
    else:
        h.check("W4 ... outside a frame: the module showed one frame for it, with pictures",
                _less(now, was, "module_shown") == 1 and _less(now, was, "frames") == 1, (was, now))
    h.check("W4 ... with the note in it", first.get("note") is True and first.get("note_text") == first.get("text"),
            first)
    from fission180 import vr_feedback_core as core
    from fission180 import vr_math as m

    head = ctx().frame.head
    centre = (first.get("note_place") or ((0.0, 0.0, 0.0),))[0]
    away = m.length(m.sub(centre, head[0]))
    ahead = _degrees(m.forward(head[1]), m.sub(centre, head[0]))
    h.check("W4 ... in front of your eyes (%.1f m, a little down)" % core.NOTE_M,
            abs(away - core.NOTE_M) < 0.05 and ahead < core.NOTE_DOWN_DEG + 3.0 and centre[1] < head[0][1],
            (away, ahead, centre, head))
    h.check("W4 the note is gone once the save is done", not fb_layer().note.shown() and fb_layer().note_text is None)
    App.closeDocument("VrMessages")


w_save.done = lambda: vv().running() and _scene_of(ctx().view) == _scene_of(S["first_view"])
w_save.done_what = "the saved design closed, VR on the first design"


# W5: the box (Luca's turntable: "hold the trigger on empty space and sweep")
BOX_TURN_DEG = (-4.0, 3.0)  # the hand turned right 4 degrees and up 3 degrees while holding the trigger


def _box_turn():
    from fission180 import vr_math as m

    yaw, pitch = (math.radians(a) for a in BOX_TURN_DEG)
    return m.qnormalized(m.qmul(m.axis_angle((0.0, 1.0, 0.0), yaw), m.axis_angle((1.0, 0.0, 0.0), pitch)))


def w_box_aim():
    h.check("W4 VR runs on after the save", vv().running())
    view = Gui.ActiveDocument.ActiveView
    S["camera_type"] = view.getCameraType()
    view.setCameraType("Perspective")
    Gui.Selection.clearSelection()
    _away()
    mark()


w_box_aim.done = frames_since(5)
w_box_aim.done_what = "5 frames with the laser in empty space"


def w_box_drag():
    h.check("W5 no box before", not fb_layer().box.shown())
    hands().then(3, right={"trigger": 1.0}).then(6, right={"turn": _box_turn()})


w_box_drag.done = lambda: hands().done() and fb_layer().box.shown()
w_box_drag.done_what = "the trigger held on empty space, the hand turned: the box in VR"


def w_box():
    from fission180 import vr_look
    from fission180 import vr_math as m

    box = fb_layer().box
    corners = box.corners or []
    origin = tuple(a + o for a, o in zip(hands().anchor, R0))
    pressed = (0.0, 0.0, -1.0)
    now = m.forward(_box_turn())
    h.check("W5 (the laser hits nothing: its dot 3 m along it)", ctx().laser.distance == 3.0, ctx().laser.distance)
    dot = m.add(origin, m.mul(now, 3.0))
    start = m.add(origin, m.mul(pressed, 3.0 / m.dot(pressed, now)))  # the press's aim, on the box's plane
    h.check("W5 a box dragged with the laser is drawn in VR: a closed outline of 4 corners", len(corners) == 4, corners)
    on_plane = all(abs(m.dot(m.sub(c, dot), now)) < 1e-6 for c in corners)
    h.check("W5 ... on the plane through the laser's dot, square to the laser", on_plane, corners)
    near_dot = min((_degrees(m.sub(c, origin), m.sub(dot, origin)) for c in corners), default=99.0)
    near_start = min((_degrees(m.sub(c, origin), m.sub(start, origin)) for c in corners), default=99.0)
    h.check("W5 ... a corner on the laser's dot", near_dot < 0.05, near_dot)
    h.check("W5 ... the opposite corner where the press pointed (from the hand: under 0.5 degrees)", near_start < 0.5,
            near_start)
    h.check("W5 ... the hand turned right: a window box, blue as on the desktop",
            not box.crossing and close(box.colour.rgb[0].getValue(), vr_look.rgb01(vr_look.current()["box_window"]), 1e-6),
            (box.crossing, box.colour.rgb[0].getValue()))
    hands().then(3, right={"trigger": 0.0})


w_box.done = lambda: hands().done() and not fb_layer().box.shown()
w_box.done_what = "the trigger let go: the box gone"


def w_box_gone():
    h.check("W5 the box is gone once the trigger is let go", not fb_layer().box.shown() and fb_layer().box.corners is None)
    Gui.ActiveDocument.ActiveView.setCameraType(S.pop("camera_type", "Orthographic"))
    hands().state[1].update(active=False, turn=(0.0, 0.0, 0.0, 1.0))
    ctx().reset_world()


# W6: a working note asked for INSIDE a frame (2026-12-14 review: a handle dragged in VR on a slow
# design: vr_pointer's events run in the frame, preview.recompute's busy() note came by a wait()
# that made the module end the frame already begun with no pictures: a black flash each step)
class _BusyInFrame:
    """A layer that does what a handle dragged in VR does on a slow design: preview.recompute in
    the frame (its last recompute took SLOW_S or more: the working note comes)."""

    name = "test_busy_in_frame"

    def __init__(self):
        self.seen = None
        self.closed = 0

    def update(self, _ctx):
        if self.seen is not None:
            return
        from fission180 import preview
        from fission180 import vr_feedback_core as core

        doc = App.ActiveDocument
        self.seen = {"label": doc.Label, "notes": []}
        fb().STATE["slow"].took(doc.Name, core.SLOW_S + 1.0)  # (its last preview was slow)
        self.seen["before"] = _counts()

        def told(text, shown):
            lay = fb_layer()
            self.seen["notes"].append({"text": text, "shown": shown, "counts": _counts(), "note": lay.note.shown(),
                                       "note_text": lay.note_text, "note_place": lay.note.place})

        fb().ON_WORKING.append(told)
        try:
            preview.recompute(doc)
        finally:
            fb().ON_WORKING.remove(told)
        self.seen["after"] = _counts()
        self.seen["note_after"] = fb_layer().note.shown()

    def close(self):
        self.closed += 1


def w_busy():
    h.new_errors()
    S["busy_layer"] = _BusyInFrame()
    vv().add_layer(S["busy_layer"])


w_busy.done = lambda: (S["busy_layer"].seen or {}).get("after") is not None \
    and vv().STATE["frames"] >= S["busy_layer"].seen["after"]["frames"] + 3
w_busy.done_what = "a slow preview recompute inside a VR frame, then 3 frames"


def w_busy_checked():
    seen = S["busy_layer"].seen
    was, after, now = seen["before"], seen["after"], _counts()
    notes = seen["notes"]
    first = notes[0] if notes else {}
    at = first.get("counts") or {}
    h.check("W6 (the recompute ran inside a frame)", was["in_frame"] > 0, was)
    h.check("W6 a slow preview inside a frame: its working note was shown",
            len(notes) == 1 and first.get("text") == "Working on %s…" % seen["label"] and first.get("shown") is True
            and first.get("note") is True and first.get("note_text") == first.get("text"), notes)
    head = ctx().frame.head
    centre = (first.get("note_place") or ((0.0, 0.0, 0.0),))[0]
    from fission180 import vr_feedback_core as core
    from fission180 import vr_math as m

    h.check("W6 ... in front of your eyes", abs(m.length(m.sub(centre, head[0])) - core.NOTE_M) < 0.05, (centre, head))
    h.check("W6 ... in the frame already begun: no new frame for it", _less(at, was, "frames") == 0
            and _less(at, was, "shown_now") == 1, (was, at))
    if S["xr"] is not None:
        h.check("W6 ... no wait() for it (that would end the begun frame without pictures: a black frame)",
                _less(at, was, "waits") == 0 and _less(at, was, "blank_ends") == 0, (was, at))
        h.check("W6 ... the begun frame rendered with the note", _less(at, was, "renders") == 1, (was, at))
        h.check("W6 ... and not rendered again by the frame's own end (no double render), contract kept",
                _less(now, was, "blank_ends") == 0 and now["stray_renders"] == was["stray_renders"]
                and not now["problems"] and now["renders"] == now["begun"], (was, now))
    else:
        h.check("W6 ... the module showed the begun frame with the note", _less(at, was, "module_shown") == 1, (was, at))
        h.check("W6 ... and every frame begun since was shown with pictures (none ended black)",
                _less(now, was, "module_shown") == _less(now, was, "frames"), (was, now))
    h.check("W6 ... each frame rendered once (vr_view)", _less(now, was, "py_renders") == _less(now, was, "frames"),
            (was, now))
    h.check("W6 the note is gone once the recompute is done", seen["note_after"] is False and not fb_layer().note.shown())
    h.check("W6 VR runs on", vv().running())
    said = h.new_errors()
    h.check("W6 no warning", not said, said)


# -- R: the design shown closed while VR runs (Luca, 2026-12-14: "Closing out of design freezes the
# whole program": his turntable, 684 objects; closing it saves its automatic version first) -------
def _key(node_or_view):
    """A scene graph's address (of a 3D view: its scene graph's)."""
    node = node_or_view.getSceneGraph() if hasattr(node_or_view, "getSceneGraph") else node_or_view
    return int(node.this)


class _DeleteWatch:
    """A GUI document observer added after VR's (VR's is added when it starts): what VR still held
    of the design when FreeCAD began deleting it (its view providers and 3D views go next)."""

    def __init__(self, name, scene):
        self.name, self.scene, self.seen = name, scene, None

    def slotDeletedDocument(self, gdoc):
        try:
            if gdoc.Document.Name != self.name:
                return
            c = ctx()
            world = c.room.world_node
            view = None
            try:
                view = _key(c.view) if c.view is not None else None
            except Exception as exc:
                view = "dead view: %s" % exc
            self.seen = {
                "held": any(_key(world.getChild(i)) == self.scene for i in range(world.getNumChildren())),
                "view": view,
                "doc": vv().STATE.get("doc"),
            }
        except Exception as exc:
            self.seen = {"error": str(exc)}


def _hue_count(path, rgb, degrees=20.0, chroma=25):
    """Pixels of an eye picture (PPM) of the colour rgb's hue (0..255), however dark: a note's
    words a few eye pixels high are its colour blended with its backing, never the colour itself."""
    import colorsys

    want = colorsys.rgb_to_hsv(*(c / 255.0 for c in rgb))[0]
    w, hgt, px = read_ppm(path)
    count = 0
    for i in range(0, w * hgt * 3, 3):
        r, g, b = px[i], px[i + 1], px[i + 2]
        if max(r, g, b) - min(r, g, b) < chroma:
            continue
        hue = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)[0]
        if min(abs(hue - want), 1.0 - abs(hue - want)) * 360.0 <= degrees:
            count += 1
    return count


def _tab_index(label):
    """The document tab of `label` in the ≡ menu's list (the top bar's tabs, as vr_menus has them)."""
    from fission180 import doc_tabs, vr_menus

    ribbon = vr_menus._ribbon()
    tabs = getattr(ribbon, "doc_tabs", None) if ribbon is not None else None
    if tabs is not None:
        tabs.sync()
    else:
        tabs = doc_tabs.mdi_tabs()
    texts = [tabs.tabText(i) for i in range(tabs.count())]
    found = [i for i, t in enumerate(texts) if t.replace("*", "").strip().startswith(label)]
    return (found[0] if len(found) == 1 else None), texts


def r_open():
    """A saved design with a change not saved yet, brought to the front."""
    import tempfile

    S["r_folder"] = tempfile.mkdtemp(prefix="fission180-vr-close-")
    doc = App.newDocument("VrClose")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 60.0, 40.0, 20.0
    doc.recompute()
    S["r_path"] = os.path.join(S["r_folder"], "VrClose.FCStd")
    doc.saveAs(S["r_path"])
    box.Length = 80.0
    doc.recompute()
    S["r_doc"], S["r_label"] = doc.Name, doc.Label
    S["r_view"] = Gui.getDocument(doc.Name).ActiveView
    S["r_scene"] = _key(S["r_view"])


r_open.done = lambda: ctx() is not None and ctx().view is not None and _key(ctx().view) == S["r_scene"]
r_open.done_what = "VR showing the changed design"


def r_shown():
    h.check("R a saved design with a change in front: VR shows it", _under_world(S["r_view"]))
    h.check("R ... it has a change (closing it saves an automatic version first)",
            Gui.getDocument(S["r_doc"]).Modified)
    if S["pictures"]:
        vv().snapshot(os.path.join(h.OUT_DIR, "vr-r-junk.ppm"))  # (keeps the next picture)
    mark()


r_shown.done = frames_since(5)
r_shown.done_what = "5 frames showing it"


def r_close():
    """Its x in the ≡ menu, as Luca closed his turntable: FreeCAD's own close; Fission saves the
    automatic version first (in the window's thread: no VR frame until it is saved; the working
    note, vr_feedback.busy, says so), then FreeCAD deletes the design."""
    from fission180 import vr_feedback

    h.new_errors()
    seen = S["r_seen"] = []
    before = {"stamp": _stamp(S["r_path"]), "shown_now": vv().STATE.get("shown_now", 0)}
    S["r_stamp"] = before["stamp"]

    def told(text, shown):  # (right after the working note's frame was shown, before the save)
        lay = vr_feedback.STATE["layer"]
        seen.append({"text": text, "shown": shown, "written": _stamp(S["r_path"]) != before["stamp"],
                     "frames": vv().STATE.get("shown_now", 0) - before["shown_now"],
                     "every frame shown": vv().STATE["renders"] == frames(),
                     "note": lay is not None and lay.note.shown()})

    vr_feedback.ON_WORKING.append(told)
    S["r_told"] = told
    S["r_watch"] = _DeleteWatch(S["r_doc"], S["r_scene"])
    Gui.addDocumentObserver(S["r_watch"])
    if S["pictures"]:
        S["r_before"] = eye_picture("vr-r-before")  # (the scene just before, no note; keeps the next)
    index, texts = _tab_index(S["r_label"])
    h.check("R its tab is in the ≡ menu's document list", index is not None, texts)
    if index is not None:
        from fission180 import vr_menus

        vr_menus._close_document(index)
    mark()


r_close.done = lambda: S["r_doc"] not in App.listDocuments() and frames_since(10)()
r_close.done_what = "the design closed, 10 more VR frames"
r_close.timeout_s = 120


def r_closed():
    from fission180 import vr_feedback, vr_look

    vr_feedback.ON_WORKING.remove(S.pop("r_told"))
    Gui.removeDocumentObserver(S["r_watch"])
    seen, label = S["r_seen"], S["r_label"]
    first = seen[0] if seen else {}
    h.check("R the design closed", S["r_doc"] not in App.listDocuments(), list(App.listDocuments()))
    h.check("R ... its change saved first (the automatic version)", _stamp(S["r_path"]) != S["r_stamp"],
            (_stamp(S["r_path"]), S["r_stamp"]))
    h.check("R while it saved, the headset showed 'Saving a version of %s...' (vr_feedback's working note)" % label,
            len(seen) == 1 and first.get("text") == "Saving a version of %s…" % label and first.get("shown")
            and first.get("note"), seen)
    h.check("R ... drawn before the file was written (every frame begun shown)",
            first.get("written") is False and first.get("frames") == 1 and first.get("every frame shown") is True,
            first)
    lay = vr_feedback.STATE["layer"]
    h.check("R ... and taken down after", lay is not None and not lay.note.shown() and lay.note_text is None)
    watch = S["r_watch"].seen
    h.check("R VR let go of the design before FreeCAD deleted it (its view providers, its 3D view)",
            watch is not None and watch.get("held") is False and watch.get("view") != S["r_scene"]
            and watch.get("doc") != S["r_doc"], watch)
    if S["pictures"] and S.get("r_before") is not None:
        accent = vr_look.rgb01(vr_look.current()["accent"])
        accent = tuple(int(round(c * 255)) for c in accent)
        before = _hue_count(os.path.join(h.OUT_DIR, "vr-r-before.ppm"), accent)
        facts = eye_picture("vr-r-note")  # (the first picture drawn after the close began)
        if facts is not None:
            note = _hue_count(os.path.join(h.OUT_DIR, "vr-r-note.ppm"), accent)
            h.check("R (picture) the eye sees the note (the look's accent) while the version is saved, "
                    "not just before", note > before + 30, (note, before, accent))
    said = h.new_errors()
    h.check("R no warning", not said, said)
    mark()


def _shown_and_front():
    """(VR's view, the view of the design in front): their scene graphs' addresses (None: none,
    or the Home tab in front)."""
    shown, front = ctx().view, vv().active_view()
    return (_key(shown) if shown is not None else None), (_key(front) if front is not None else None)


r_closed.done = lambda: frames_since(10)() and len(set(_shown_and_front())) == 1
r_closed.done_what = "VR showing what is in front now"


def r_after():
    import shutil

    h.check("R VR runs on after the design shown closed", vv().running())
    shown, front = _shown_and_front()
    h.check("R ... and shows what is in front now (a design, or the Home page)",
            shown == front and (front is None or _under_world(vv().active_view())), (shown, front))
    shutil.rmtree(S.pop("r_folder"), ignore_errors=True)


# -- K --------------------------------------------------------------------------------------------
def k_stop():
    Gui.runCommand("Fission180_VR")


k_stop.done = lambda: not vv().running()
k_stop.done_what = "VR stopped by the command"


def k_checked():
    h.check("K the command stops VR", not vv().running() and vv().context() is None)
    xr = S["xr"]
    if xr is not None:
        h.check("K the module was stopped", xr.stops == 1 and not xr.running, xr.stops)
        h.check("K every frame begun was shown, none twice", xr.renders == xr.frames and xr.stray_renders == 0
                and not xr.problems, (xr.renders, xr.frames, xr.stray_renders, xr.problems))
    h.check("K the layers were closed", S["layers"][1].closed == 1, S["layers"][1].closed)
    calls = S.get("watch_calls") or []
    h.check("K the freeze watch cancelled with VR", bool(calls) and calls[-1] is None, calls[-3:])
    if S.get("watch_original") is not None:
        from fission180 import crashlog

        crashlog.watch = S.pop("watch_original")
    try:
        from fission180 import vr_scene

        h.check("K VR's scene was closed (it keeps nothing of the stopped VR)", vr_scene._STATE["scene"] is None,
                vr_scene._STATE["scene"])
    except ImportError:
        pass
    shot = os.path.join(h.OUT_DIR, "vr-desktop-after.png")
    Gui.ActiveDocument.ActiveView.saveImage(shot, 400, 300, "Black")
    h.check("K the 3D view still draws after VR", os.path.exists(shot) and os.path.getsize(shot) > 1000)


# -- L --------------------------------------------------------------------------------------------
def l_view():
    vu().enter_workspace()


l_view.done = lambda: vu().active() and vu().STATE.get("panel") is not None
l_view.done_what = "the VIEW workspace"


def l_button():
    vu().STATE["panel"].vr.click()


l_button.done = lambda: vv().running() and frames() >= 5
l_button.done_what = "VR started from View's button"


def l_escape():
    h.check("L View's VR button starts VR, ticked", vv().running() and vu().STATE["panel"].vr.isChecked())
    QtTest.QTest.keyClick(h.gl_widget(), QtCore.Qt.Key_Escape)


l_escape.done = lambda: not vv().running() and not vu().active()
l_escape.done_what = "Esc to end VR and View"


def l_checked():
    h.check("L Esc in View ends VR", not vv().running())
    h.check("L ... and View", not vu().active())


# -- N: frames inside a frame (a tool's modal dialog runs its own event loop) -----------------------
class _Nesting:
    """A layer that does what a modal dialog opened by a pointer click does: Qt's event loop
    runs inside this frame (two VR frames run in it), then Close VR is asked for."""

    name = "test_nesting"

    def __init__(self):
        self.seen = None
        self.closed = 0

    def update(self, ctx_now):
        if self.seen is not None:
            return
        self.seen = {}
        before = frames()
        vv()._tick()  # (what the dialog's event loop runs: the VR timer)
        vv()._tick()
        self.seen["nested"] = frames() - before
        vv().stop()  # Close VR, inside the frame
        self.seen["still"] = vv().running() and vv().context() is ctx_now

    def close(self):
        self.closed += 1


def n_again():
    Gui.runCommand("Fission180_VR")


n_again.done = lambda: vv().running() and frames() >= 5
n_again.done_what = "VR running again"


def n_nested():
    h.new_errors()
    S["nesting"] = _Nesting()
    vv().add_layer(S["nesting"])


n_nested.done = lambda: not vv().running()
n_nested.done_what = "VR ended after the frame that asked"


def n_checked():
    seen = S["nesting"].seen or {}
    h.check("N frames run inside a frame (a modal dialog's event loop)", seen.get("nested") == 2, seen)
    h.check("N a stop asked inside the frame waits for its render", seen.get("still") is True, seen)
    h.check("N VR ended cleanly after it", not vv().running() and S["nesting"].closed == 1, S["nesting"].closed)
    h.check("N every frame begun was shown", vv().STATE["renders"] == frames(), (vv().STATE["renders"], frames()))
    if S["xr"] is not None:
        xr = S["xr"]
        h.check("N ... the module saw frames inside a frame, each rendered, none stopped half-way",
                xr.nested >= 2 and xr.stray_renders == 0 and not xr.problems and xr.renders == xr.frames,
                (xr.nested, xr.stray_renders, xr.problems, xr.renders, xr.frames))
    said = h.new_errors()
    h.check("N no warning", not said, said)


# -- M --------------------------------------------------------------------------------------------
def m_again():
    Gui.runCommand("Fission180_VR")


m_again.done = lambda: vv().running() and frames() >= 5
m_again.done_what = "VR running again"


def m_close():
    ctx().close_vr()


m_close.done = lambda: not vv().running()
m_close.done_what = "Close VR to end VR"


def m_end():
    from fission180 import vr_input, vr_settings

    h.check("M Close VR (from inside VR) ends it", not vv().running())
    if S["xr"] is not None:
        h.check("M ... the module's contract kept to the end", S["xr"].stray_renders == 0 and not S["xr"].problems,
                (S["xr"].stray_renders, S["xr"].problems))
    vr_input.TEST = None
    _params().RemString(vr_settings.SMOOTHING_KEY)  # (the default again)
    vv().XR_MODULE = None


# -- T: the three looks (Luca, 2026-12-11: "we have three themes. Light, Dark, and Neon Lights. The
# vr port need to support all 3") ----------------------------------------------------------------
def _look_check(name):
    from fission180 import theme, vr_look

    c = ctx()
    look = vr_look.current()
    room = c.room

    def rgb(field):
        return tuple(field[0].getValue())

    h.check("T %s: the floor grid in the look's colour" % name,
            close(rgb(room.floor_colour.rgb), vr_look.rgb01(look["grid"]), 1e-3), (rgb(room.floor_colour.rgb), look["grid"]))
    from fission180 import vr_controller_core

    palette = vr_controller_core.colours(name, look)
    drawn = [c for c in room.controllers if c is not None]
    h.check("T %s: both drawn controllers are the Quest model" % name, len(drawn) == 2, room.controllers)
    as255 = lambda c: tuple(int(round(v * 255)) for v in c)  # noqa: E731
    for c in drawn:
        shown = set(c.texture_colours or [])
        h.check("T %s: the %s controller's texture in the look's colours" % (name, c.side),
                c.look == name and as255(palette["light"]) in shown and as255(palette["dark"]) in shown
                and as255(palette["label"]) in shown,
                (c.look, as255(palette["light"]), as255(palette["dark"]), as255(palette["label"]), len(shown)))
        on = c.lines is not None and c.lines.whichChild.getValue() != -1
        h.check("T %s: ... its neon edges only in Neon Lights" % name, on == (name == "neon"), on)
    # a lit button keeps its letter readable (Luca, 2026-12-14: lit buttons were "opaque ... very
    # hard to see what buttons it is"): A pressed, B touched, on the right controller
    from fission180 import vr_input as vi

    def read(**kw):  # (a hand of its own: the pretend headset's hands, vr_input.TEST, set aside)
        test, vi.TEST = vi.TEST, None
        try:
            return vi.read(vi.frame_dict(1.0, right=vi.hand_dict(**kw)), None).hands[1]
        finally:
            vi.TEST = test

    right = room.controllers[1]
    if right is not None:
        grip = (0.2, 1.0, -0.3, 0.0, 0.0, 0.0, 1.0)
        hand = read(grip=grip, aim=grip, primary=True, touch=["secondary"])
        right.update(hand)
        a, b = right.parts["primary"], right.parts["secondary"]
        lit = getattr(right, "lit_colours", {}) or {}
        pressed = lit.get(vr_controller_core.PRESSED) or []
        touched = lit.get(vr_controller_core.TOUCHED) or []
        lum = lambda rgb: 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]  # noqa: E731
        spread = lambda colours: (max(map(lum, colours)) - min(map(lum, colours))) / 255.0 if colours else 0.0  # noqa: E731
        h.check("T %s: A pressed shows its letter on the glow (the pressed texture)" % name,
                a.textured.whichChild.getValue() == 2 and spread(pressed) > 0.35,
                (a.textured.whichChild.getValue(), spread(pressed)))
        h.check("T %s: B touched shows its letter on the soft glow" % name,
                b.textured.whichChild.getValue() == 1 and spread(touched) > 0.35,
                (b.textured.whichChild.getValue(), spread(touched)))
        right.update(read(grip=grip, aim=grip))
        h.check("T %s: ... let go: both at rest again" % name,
                a.textured.whichChild.getValue() == 0 and b.textured.whichChild.getValue() == 0,
                (a.textured.whichChild.getValue(), b.textured.whichChild.getValue()))
    h.check("T %s: the scale label on the look's panel colour" % name, room.label.backing == look["label_backing"],
            (room.label.backing, look["label_backing"]))
    h.check("T %s: VR's colours are this look's" % name, theme.name() == name, theme.name())


def t_light():
    from fission180 import theme

    S["look_before"] = theme.name()
    theme.set_theme("light")
    mark()


t_light.done = frames_since(40)
t_light.done_what = "40 frames in the Light look"


def t_neon():
    _look_check("light")
    from fission180 import theme

    theme.set_theme("neon")
    mark()


t_neon.done = frames_since(40)
t_neon.done_what = "40 frames in Neon Lights"


def t_dark():
    _look_check("neon")
    from fission180 import theme

    theme.set_theme("dark")
    mark()


t_dark.done = frames_since(40)
t_dark.done_what = "40 frames in the Dark look"


def t_checked():
    _look_check("dark")
    from fission180 import theme

    before = S.get("look_before") or "dark"
    if theme.name() != before:
        theme.set_theme(before)


STEPS = [
    a_design, a_ready, b_start, b_running, b_speed, b_picture, b_panel_over, b_panel_seen, b2_told, b2_told_seen, b2_tip, c_green, c_near_key, c_clear_of_key, c_black, c_black_clear,
    c_off, c_back, s_settings, s_falls, s_done, t_light, t_neon, t_dark, t_checked, d_grab, d_move, d_let_go, d_checked,
    s_smooth, s_following, s_settled, s_trigger, s_hide, s_hidden, s_show, s_shown, s_seen,
    e_apart, e_back, e_let_go, p_hands, p_pinch, p_controllers, p_checked, f_reset, f_checked, g_menu_tap, g_menu_hold, g_menu_again, h_x, h_y, h_y_again,
    h_x_again, h_trigger, h_checked, h_fan, h_fold, h_fold_checked, h_back_closed, h3_palette, h3_fan, h3_a_on_tool,
    h3_pin, h3_pinned, h3_unpin, h3_unpinned, h3_closed, i_layer, j_view, j_in_view, j_left, j_grid_gone, o_second, o_back, o_home, o_checked,
    w_aim, w_refuse, w_refused, w_faded, w_tooltip, w_line, w_prompt, w_tool_refused, w_tool_gone, w_save, w_box_aim,
    w_box_drag, w_box, w_box_gone, w_busy, w_busy_checked,
    r_open, r_shown, r_close, r_closed, r_after,
    k_stop, k_checked, l_view, l_button, l_escape, l_checked, n_again, n_nested, n_checked, m_again, m_close,
    m_end,
]  # fmt: skip


def steps(xr=None, pictures=False):
    """The steps; xr: a pretend module (fake_xr.FakeXR) or None for the real one; pictures:
    look at the left eye's pictures (the real module only). Passthrough (vr_passthrough_steps.py)
    runs after T (the looks). What the design shows in the headset (handles, highlights,
    sketches: vr_scene_steps.py) runs after O, then the AI panel in VR (vr_ai_steps.py), then the
    Home page in VR (vr_home_steps.py), then R."""
    from Fission180Tests.gui import vr_ai_steps, vr_home_steps, vr_passthrough_steps, vr_scene_steps

    S["xr"] = xr
    S["pictures"] = bool(pictures) and xr is None
    at = STEPS.index(o_checked) + 1
    steps = STEPS[:at] + list(vr_scene_steps.STEPS) + list(vr_ai_steps.STEPS) + list(vr_home_steps.STEPS) + STEPS[at:]
    at = steps.index(t_checked) + 1  # (passthrough after the settings and the looks: vr_passthrough_steps)
    steps[at:at] = list(vr_passthrough_steps.STEPS)
    at = steps.index(m_again)  # (M starts VR with the Home tab in front: vr_home_steps Q7)
    steps[at:at + 1] = [vr_home_steps.q_start_home, m_again, vr_home_steps.q_started_home,
                        vr_home_steps.q_started_checked]
    return steps

