# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Quest journey: a whole modeling session in Quest mode, driven only the way a person in
the headset can (finish audit, plan.blockers "Prove a whole modeling session works in Quest
mode"). Steps for quest_mode_gui.py (they run at its end, in a design of their own, so its
earlier checks are unaffected); quest_mode_check.sh and xr_check.sh step 4 run them.

How the person's hands are played (nothing calls a FreeCAD command directly):
- the left controller's buttons (≡, Y) through vr_input.TEST (Fission180Tests/gui/vr_drive.py),
  as vr_view reads them every frame (vr_app_core.next_panel);
- the laser on a VR panel (the ≡ menu, the Y palette, a mirrored dialog, the number pad, the
  keyboard): the panel's own on_hover / on_press / on_release at the pixel the laser is on (what
  the panels layer calls: vr_panels.Layer._dispatch);
- the laser in the 3D view: a vr_pointer.Pointer on the design's 3D view, moved with a laser
  ray in the design's millimetres and its button pressed and let go (vr_pointer's own event
  path: the pointer camera swapped in, the Qt event sent to the view's drawing widget), as the
  pointer layer does each frame (Fission180Tests/gui/scenarios/vr_pointer.py does the same);
- typing: the number pad's and the keyboard's keys pressed at their pixels.

The session (QJ = Quest journey):
QJ1  ≡ New: a new design in front, VR shows it.
QJ2  Y > Create Sketch, the laser on the XY square: a sketch open on XY.
QJ3  Y > 2-Point Rectangle, two laser clicks: four lines. QJ3s before them: a still hand shaking a
     little at the edge of the origin point's snap reach (Strong smoothing) stays snapped.
QJ4  Y > Sketch Dimension, the laser on the bottom line and beside it: the dimension box
     (Fission180DimensionValue) has the keyboard; 6 0 typed on the number pad, Enter: 60 mm (a
     value box is the pad's since the merge with the VR round 4, merge/vr-round4: words are the
     VR keyboard's, values the pad's).
QJ5  Y > Finish Sketch: the sketch closed.
QJ6  Y > Extrude, the laser on the rectangle's area, 1 0 Enter on the number pad, OK on the
     mirrored task panel: a 60 x 30 x 10 solid.
QJ6b Y > Create Sketch after the extrude, the laser on the solid's top face: a sketch on it;
     Finish Sketch. QJ6c the same on the XZ square (Luca on the Quest, 2026-12-21: no sketch
     could be put down after an extrude).
QJ7  Y > Fillet, the laser on a vertical edge, 2 Enter on the number pad, OK: the edge rounded.
QJ8  Y > MODIFY (fanned out by the laser) > Change Parameters: the Extrude distance's cell
     double-clicked with the laser, 15 typed, Enter, OK: the solid is 15 tall.
QJ9  ≡ Save: Fission's Save dialog, its name typed on the keyboard, Enter: the design saved. The
     journey lays dialog buttons out as the Quest's Qt does (Android's order: Cancel before Save,
     versions_input.use_button_layout; this PC's is Windows'): there Enter in the Save dialog was its
     Cancel, it closed without saving (Luca, 2026-12-15; versions_ui._enter_button).
QJ10 ≡ > File > Export: Export's dialog, STEP, its name typed on the keyboard, Export: the STEP
     file written.
QJ11 ≡ x closes the design; ≡ Open: Qt's file dialog, a double-click into the folder, the file
     name typed on the keyboard, Enter: the design open again, the same as saved.

QJ4b B (Esc) ends Sketch Dimension; a laser double-click on the 60 mm value opens its box, the
     number pad on it, 6 0 Enter.
QM   (after QJ11, the extruded design open again; A and the trigger through VR's own pointer and
     panels layers, the right hand aimed) A on the design opens Fission's marking menu, A again
     closes it: five presses leave one open, never a stack (Luca's Quest, 0.1.0-beta.4.5.2: a fan
     of a dozen; Qt 6.8 does not list an off-screen pop-up as open); its panel is see-through
     round the ring, buttons and list (QWidget.grab ignores the window's mask); A on the menu's
     own panel closes it, so does the trigger on that see-through part, and A twice on the
     design; a closed menu leaves no pop-up and no panel behind; then Y > Create Sketch and the
     trigger on the XY square open a sketch, Y > Finish Sketch.

QT, QU (Luca's Quest, 2026-12-21) a big cylinder: a sketch and a circle on its top face with VR's own
     trigger; the see-through part of a panel lets the laser through, the part that is seen takes
     it; a plane square under the laser lights, the laser ends on it and the trigger takes it also
     where the solid's curved side is in the way; one bad number in the pointer does not leave the
     laser going through everything.

Steps that wait for a fix being made elsewhere are listed in WAITING_FOR (each says which fix and
what the journey does meanwhile); delete the entry once that fix has landed (or name the step in
FISSION180_QJ_ENABLE to try it first), so the test then does it the VR way. A waiting step never
skips silently: it records a note "<step> waits for: ...".
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi
from Fission180Tests.gui import vr_drive

V = App.Vector
J = {"t": 0.0, "pointer": None, "view": None, "opened_folder": []}
LEFT = (-0.25, -0.3, -0.35)  # the left hand, metres from the head (its panel buttons)
EYE = V(30.0, -160.0, 220.0)  # where the laser starts (design mm): above, in front of the work
PICK = 1.0  # mm round the laser a pick reaches where it hits
NAME = "questjourney"  # what is typed for the design's name
STEP_NAME = "questpart"  # ... and for the STEP file's

# Gaps another group is closing: the step works round them meanwhile (and says so in a note).
# The keys are the steps' names; an empty dict: every step does it the VR way. Landed 2026-12-14
# (merge of fix/fin-input): qj4_esc (B tapped is Esc: vr_buttons); (fix/fin-dim-edit): qj4_edit
# (in Quest mode the laser on a dimension's value lights nothing: sketch_mode.labels_unlit, the
# dimension found by where its text is).
WAITING_FOR = {}
# A new waiting step: add its entry above; once its fix has landed, delete the entry, or try it
# first without editing this file:
#   FISSION180_QJ_ENABLE=<step>[,<step>] tools/fission180/android/quest_mode_check.sh
for _step in os.environ.get("FISSION180_QJ_ENABLE", "").split(","):
    WAITING_FOR.pop(_step.strip(), None)


# -- the app -----------------------------------------------------------------------------------------
def vv():
    from fission180 import vr_view

    return vr_view


def ctx():
    return vv().context()


def slot(name):
    c = ctx()
    for s in (c.slots if c is not None else []):
        if s.name == name:
            return s.layer
    return None


def menus():
    return slot("menus")


def keyboard():
    return slot("keyboard")


def keypad():
    return slot("keypad")


def frames():
    return vv().STATE["frames"]


def mark():
    J["mark"] = frames()


def frames_since(n):
    return lambda: vv().running() and frames() >= J.get("mark", 0) + n


def doc():
    return App.getDocument(J["doc"]) if J.get("doc") in App.listDocuments() else None


def waiting(step):
    """The fix this step waits for, or None (recorded as a note: never a silent skip)."""
    why = WAITING_FOR.get(step)
    if why:
        h.note("journey", "%s waits for: %s" % (step, why))
    return why


# -- the left controller -----------------------------------------------------------------------------
def hands():
    if J.get("hands") is None:
        from fission180 import vr_input

        J["hands"] = vr_drive.Hands()
        J["hands"].then(2, left=dict(at=LEFT))
        vr_input.TEST = J["hands"]
    return J["hands"]


def left_tap(button):
    """A short press of a left controller button ("menu" is ≡, "secondary" is Y)."""
    hands().then(2, left={button: True}).then(2, left={button: False})


def open_panel():
    c = ctx()
    return c.open_panel.name if c is not None else None


# -- the laser on a VR panel ---------------------------------------------------------------------------
def panel_click(panel, x, y, double=False):
    """The laser onto panel pixel (x, y), the trigger pressed and let go (twice: a double-click),
    as the panels layer calls a panel's handlers."""
    panel.on_hover(x, y)
    for _ in range(2 if double else 1):
        panel.on_press("left", x, y)
        panel.on_release("left", x, y)


def menu_click(action):
    menu = menus().menu
    panel, x, y = menu.spot(action)
    panel_click(panel, x, y)


def palette_state():
    return menus().state()


def palette_click(target):
    panel, x, y = menus().palette.spot(target)
    panel_click(panel, x, y)


def tool_target(label):
    st = palette_state()
    tools = st.get("tools") or []
    if label in tools:
        return ("tool", tools.index(label))
    fan = st.get("fan") or []
    if label in fan:
        palette = menus().palette
        group = palette.palette.fanned
        return ("item", group, [c.label for c in palette.items[group]].index(label))
    return None


def mirrored(widget):
    """The VR panel showing widget's window (or the task panel it is in), or None."""
    from fission180 import vr_panels

    node = widget
    while node is not None:
        for panel in vr_panels.live():
            if getattr(panel, "widget", None) is node and panel.visible:
                return panel
        node = node.parentWidget()
    return None


def widget_click(widget, point=None, double=False):
    """The laser on the widget (its middle, or `point` in it) where its window's panel shows it."""
    panel = mirrored(widget)
    if panel is None:
        h.check("QJ the laser finds %s on a VR panel" % h.describe(widget), False)
        return False
    point = point if point is not None else widget.rect().center()
    x, y = panel.panel_pixel(widget.mapTo(panel.widget, point))
    panel_click(panel, x, y, double)
    return True


def _shown_text(layer):
    """What the pad's or the keyboard's display line shows of its field now (None: no field)."""
    try:
        from fission180 import vr_keypad

        return vr_keypad.field_text(layer.field) if layer.field is not None else None
    except Exception:
        return None


def press_keys(layer, labels):
    """Each key pressed with the laser at its pixel; before the next one, as a person does: the
    key's events delivered, two VR frames on (the pad and the keyboard look again each frame at
    which field has the keyboard), and a character key's text on the display line (Extrude's
    box takes the first digit a moment after it was typed: a slow frame, Monado's, must not
    let the next digit start the value afresh)."""
    from fission180 import vr_panels

    for label in labels:
        before = _shown_text(layer)
        x, y = layer.key_pixel(label)
        layer.panel.on_hover(x, y)
        layer.panel.on_press("left", x, y)
        layer.panel.on_release("left", x, y)
        start = frames()
        char = len(label) == 1 and (label.isalnum() or label in ".,-_()")

        def seen(before=before, start=start, char=char):
            if frames() < start + 2 or vr_panels.pending_events():
                return False
            return not char or _shown_text(layer) != before

        h.wait_for(seen, "the key %s delivered and shown, two VR frames on" % label)


def type_word(text):
    """Letters (Shift before a capital), digits and . _ - typed on the VR keyboard (the letters
    page)."""
    from fission180 import vr_keyboard_core as core

    keys = []
    for c in text:
        if c == " ":
            keys.append(core.SPACE)
        elif c.isupper():
            keys += [core.SHIFT, c.lower()]
        else:
            keys.append(c)
    press_keys(keyboard(), keys)


# -- the laser in the 3D view ----------------------------------------------------------------------------
def pointer():
    from fission180 import vr_pointer

    view = Gui.ActiveDocument.ActiveView
    if J["pointer"] is None or J["view"] is not view:
        J["pointer"] = vr_pointer.Pointer(view)
        J["pointer"].clock = lambda: J["t"]  # (VR gives it the frame's time; here the steps move it)
        J["view"] = view
    return J["pointer"]


def aim(target, origin=None):
    origin = EYE if origin is None else origin
    d = V(target) - V(origin)
    d.normalize()
    return pointer().move((origin.x, origin.y, origin.z), (d.x, d.y, d.z), PICK)


def laser_click(target, towards=V(1.0, 0.6, 0.0)):
    """The laser comes onto the 3D point in a few steps and the trigger clicks there."""
    for f in (3.0, 2.0, 1.0, 0.0):
        aim(V(target) + towards * f)
    h.press_pace()
    pointer().button("left", True)
    pointer().button("left", False)
    J["t"] += 0.5


# -- steps ------------------------------------------------------------------------------------------------
def qj_setup():
    """Where the journey's files go (a fresh folder; the project folder Save starts in, and the
    folder the Open dialog starts in: the one above, so Open goes into a folder)."""
    from fission180 import export_ui, versions_ui

    J["root"] = tempfile.mkdtemp(prefix="fission180-quest-journey-")
    J["folder"] = os.path.join(J["root"], "designs")
    os.makedirs(J["folder"])
    versions_ui.set_project_folder(J["folder"])
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180").SetString("LastOpenFolder", J["root"])
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180").SetString("LastExportFolder", "")
    # 'Open the folder afterwards' (Export) would start the system's file browser: recorded
    J["open_folder_was"] = export_ui.OPEN_FOLDER
    export_ui.OPEN_FOLDER = J["opened_folder"].append
    # Dialog buttons in the Quest's order (Android's: Cancel before Save), as its Qt lays them out
    vi.use_button_layout(vi.ANDROID)
    hands()
    mark()


qj_setup.done = lambda: hands().done() and frames_since(3)()
qj_setup.done_what = "the pretend left controller in the room"


def qj1_menu():
    J["docs_before"] = set(App.listDocuments())
    left_tap("menu")


qj1_menu.done = lambda: hands().done() and open_panel() == "menu" and menus().menu.shown
qj1_menu.done_what = "≡ opened the menu"


def qj1_new():
    menu_click(("quick", "New"))


def _new_in_front():
    new = set(App.listDocuments()) - J["docs_before"]
    return (len(new) == 1 and App.ActiveDocument is not None and App.ActiveDocument.Name in new
            and vv().STATE.get("doc") == App.ActiveDocument.Name and ctx().view is not None)


qj1_new.done = _new_in_front
qj1_new.done_what = "≡ New: a new design in front, shown in VR"


def qj1_check():
    J["doc"] = App.ActiveDocument.Name
    h.check("QJ1 ≡ New made a new design, VR shows it", doc() is not None, J["doc"])


def _palette_open(tab=None):
    def ready():
        st = palette_state()
        return (hands().done() and open_panel() == "y" and st.get("palette_shown")
                and (tab is None or st.get("tab") == tab))

    return ready


def _slug(text):
    return text.lower().replace(" ", "_").replace("-", "")


def open_y(tab, why):
    """A step: Y opens the palette (it follows the desktop ribbon's tab: `tab`)."""

    def step():
        if open_panel() != "y":
            left_tap("secondary")

    step.__name__ = "qj_y_for_%s" % _slug(why)
    step.done = _palette_open(tab)
    step.done_what = "Y opened the palette on %s" % tab.upper()
    return step


def choose(label, ready=None, done=None, done_what=None):
    """A step: the laser + trigger on `label` (on the palette's inner arc, or in the group the
    laser fanned out)."""

    def step():
        target = tool_target(label)
        if h.check("QJ %s is on the palette" % label, target is not None,
                   (palette_state().get("tools"), palette_state().get("fan"))):
            palette_click(target)

    step.__name__ = "qj_choose_%s" % _slug(label)
    if done is not None:
        step.done, step.done_what = done, done_what
    return step


def palette_tool(label, tab, done=None, done_what=None):
    """Steps: Y, then the laser + trigger on `label`."""
    return [open_y(tab, label), choose(label, done=done, done_what=done_what)]


def picker():
    from fission180 import sketch_ui

    return sketch_ui.PlanePicker.LIVE[-1] if sketch_ui.PlanePicker.LIVE else None


def qj2_plane():
    p = picker()
    J["t"] += 1.0
    laser_click(p.spot("XY_Plane", 0.6, 0.6))


qj2_plane.ready = lambda: picker() is not None
qj2_plane.ready_what = "Create Sketch's plane squares"
qj2_plane.done = lambda: h.in_sketch() is not None
qj2_plane.done_what = "a sketch open after the laser clicked the XY square"


def sk():
    return h.in_sketch()


def g(x, y):
    return sk().getGlobalPlacement().multVec(V(x, y, 0))


def lines():
    return [geo for geo in sk().Geometry if geo.TypeId == "Part::GeomLineSegment"] if sk() is not None else []


RECT = ((10.0, 10.0), (50.0, 40.0))
STEADY_HZ = 72.0  # the Quest's frame rate (the shaky laser's frames)
SHAKE_DEG = 0.3  # a hand held still shakes this much each frame (+-, about two axes)


def _shaky_hold(target_xy, frames, seed, catch_frames=15):
    """The hand held still near the sketch point (0, 0) for `frames` VR frames, aiming at
    `target_xy` (sketch mm) with SHAKE_DEG of random shake each frame, the laser drawn with
    Strong smoothing (vr_math.SteadyDirection, as vr_view.Laser does); before that it comes from
    afar and rests on the point itself for `catch_frames`. For each held frame: True when the
    rectangle tool's point (what the preview shows) is snapped exactly on (0, 0)."""
    import random

    from fission180 import sketch_mode, vr_math, vr_settings_core

    rng = random.Random(seed)
    weight = vr_settings_core.smoothing_weights("strong")[1]
    laser = vr_math.SteadyDirection()
    infer = sketch_mode.current().infer
    shown = []
    plan = [(40.0, 30.0)] * 3 + [(0.0, 0.0)] * catch_frames + [target_xy] * frames
    for i, (x, y) in enumerate(plan):
        d = V(g(x, y)) - EYE
        d.normalize()
        aim = (d.x, d.y, d.z)
        side = vr_math.normalized(vr_math.cross(aim, (0.0, 0.0, 1.0)))
        up = vr_math.cross(side, aim)
        turn = vr_math.qmul(vr_math.axis_angle(side, math.radians(rng.uniform(-SHAKE_DEG, SHAKE_DEG))),
                            vr_math.axis_angle(up, math.radians(rng.uniform(-SHAKE_DEG, SHAKE_DEG))))
        J["t"] += 1.0 / STEADY_HZ
        drawn = laser.update(vr_math.qrot(turn, aim), 1.0 / STEADY_HZ if i else 0.0, weight)
        pointer().move((EYE.x, EYE.y, EYE.z), drawn, PICK)
        if i >= len(plan) - frames:
            last = infer.last
            shown.append(last is not None and last.snap is not None
                         and math.hypot(last.point[0], last.point[1]) < 1e-6)
    return shown


def qj3_steady():
    """Luca on the Quest (2026-12-21: "The shapes snap, but any slight movement of the pointer
    makes it twitch around"): the hand held still near the sketch's origin point with the
    rectangle tool running, the laser shaking a little each frame (Strong smoothing), aimed right
    at the edge of the point's snap reach: the point the tool shows stays snapped on it every
    frame (the steady laser and the snap's hold: sketch_infer_core.sticky_snap). The same hand
    without the hold (RELEASE 1: a snap lets go at its reach) flips on and off: the check bites.
    The grid snap is off meanwhile (a grid crossing on the origin would hold it anyway)."""
    from fission180 import sketch_infer, sketch_infer_core, sketch_mode

    was = sketch_mode.option("snap")
    sketch_mode.set_option("snap", False)
    try:
        infer = sketch_mode.current().infer
        _shaky_hold((0.0, 0.0), 5, seed=1)  # (the pointer camera's mm a pixel: infer.last_px)
        ratio = h.gl_widget().devicePixelRatioF() or 1.0
        reach = sketch_infer.snap_pixels(ratio) * infer.last_px
        edge = (0.8 * reach, 0.6 * reach)  # right at the edge of the snap's reach
        held = _shaky_hold(edge, int(2 * STEADY_HZ), seed=2)
        release = sketch_infer_core.RELEASE
        sketch_infer_core.RELEASE = 1.0
        try:
            loose = _shaky_hold(edge, int(2 * STEADY_HZ), seed=2)
        finally:
            sketch_infer_core.RELEASE = release
        flips = sum(1 for a, b in zip(loose, loose[1:]) if a != b)
        J["steady"] = (held, flips, reach)
        _shaky_hold((40.0, 30.0), 3, seed=3, catch_frames=0)  # (away again)
    finally:
        sketch_mode.set_option("snap", was)


qj3_steady.ready = lambda: sk() is not None and _tool_running()
qj3_steady.ready_what = "the rectangle tool running"


def qj3_steady_check():
    held, flips, reach = J.get("steady") or ([], 0, 0.0)
    h.check("QJ3s a still, shaky hand at the edge of a sketch point's snap stays snapped every frame",
            bool(held) and all(held), "%d of %d frames snapped (reach %.3f mm)" % (sum(held), len(held), reach))
    h.check("QJ3s without the snap's hold the same hand flips on and off (the check bites)",
            flips >= 2, "%d flips" % flips)


def qj3_rectangle():
    J["sketch"] = sk().Name
    for corner in RECT:
        laser_click(g(*corner))
        h.settle()


qj3_rectangle.ready = lambda: sk() is not None and sk().Name and _tool_running()
qj3_rectangle.ready_what = "the rectangle tool running"
qj3_rectangle.done = lambda: len(lines()) == 4
qj3_rectangle.done_what = "four lines after two laser clicks"


def _tool_running():
    try:
        return h.gl_widget().cursor().shape() != QtCore.Qt.ArrowCursor
    except Exception:
        return False


def _dimension_box():
    main = Gui.getMainWindow()
    for edit in main.findChildren(QtWidgets.QLineEdit, "Fission180DimensionValue"):
        if edit.isVisible():
            return edit
    return None


def qj3_check():
    xs = sorted({round(p, 6) for geo in lines() for p in (geo.StartPoint.x, geo.EndPoint.x)})
    ys = sorted({round(p, 6) for geo in lines() for p in (geo.StartPoint.y, geo.EndPoint.y)})
    h.check("QJ3 the rectangle runs between the two spots the laser clicked",
            xs == [10.0, 50.0] and ys == [10.0, 40.0], (xs, ys))


def bottom_line():
    """(index, line) of the rectangle's lowest horizontal line."""
    found = [(i, geo) for i, geo in enumerate(sk().Geometry) if geo.TypeId == "Part::GeomLineSegment"
             and abs(geo.StartPoint.y - geo.EndPoint.y) < 1e-6]
    return min(found, key=lambda f: f[1].StartPoint.y)


def qj4_pick():
    _i, line = bottom_line()
    mid = (line.StartPoint + line.EndPoint) * 0.5
    laser_click(g(mid.x + 5.0, mid.y))
    h.settle()
    laser_click(g(mid.x, mid.y - 8.0))


qj4_pick.ready = _tool_running
qj4_pick.ready_what = "Sketch Dimension running"
qj4_pick.done = lambda: _dimension_box() is not None and _typing_layer_on(_dimension_box()) is keypad()
qj4_pick.done_what = "the dimension box shown, the number pad on it"


def qj4_type():
    from fission180 import vr_keypad_core as core

    J["box"] = _dimension_box()
    h.check("QJ4 the dimension box is the number pad's, not the VR keyboard's (one way to type a value)",
            not (keyboard().visible() and keyboard().field is J["box"]), keyboard().field)
    press_keys(keypad(), ["6", "0", core.ENTER])


def _distance(value):
    s = doc().getObject(J["sketch"])
    return any(c.Type in ("Distance", "DistanceX", "DistanceY") and abs(c.Value - value) < 1e-6
               for c in s.Constraints)


qj4_type.done = lambda: _dimension_box() is None and _distance(60.0)
qj4_type.done_what = "6 0 Enter on the number pad: a 60 mm dimension"


def qj4_check():
    _i, line = bottom_line()
    h.check("QJ4 the bottom line is 60 mm (the dimension typed on the number pad)",
            abs(line.length() - 60.0) < 1e-6, line.length())


def body_solid():
    from Fission180Tests.gui import bodies_steps as s

    bodies = s.bodies()
    return bodies[0] if bodies else None


def volume():
    body = body_solid()
    try:
        return body.Shape.Volume if body is not None and not body.Shape.isNull() else 0.0
    except Exception:
        return 0.0


def task_panel():
    from fission180 import taskui

    return taskui.current()


def task_name():
    panel = task_panel()
    return type(panel).__name__ if panel is not None else None


def qj6_profile():
    """Extrude takes the single area of the sketch just finished by itself (Fusion's way, seen in
    VR as the area lit): only when it did not does the laser click the area."""
    panel = task_panel()
    J["auto_profile"] = bool(panel.profiles)
    h.note("journey", "QJ6 Extrude took the finished sketch's area by itself: %s" % J["auto_profile"])
    if not J["auto_profile"]:
        s = doc().getObject(J["sketch"])
        J["t"] += 1.0
        laser_click(s.getGlobalPlacement().multVec(V(30.0, 25.0, 0.0)), towards=V(0.0, 0.0, 0.0))


qj6_profile.ready = lambda: task_name() == "ExtrudePanel"
qj6_profile.ready_what = "Extrude's dialog open"


def _pad_on_view_box():
    from fission180 import vr_keypad

    pad = keypad()
    return pad is not None and pad.visible() and pad.mode == "view" and pad.field is not None \
        and pad.field.objectName() == "Fission180ArrowValue" and vr_keypad.value_field(pad.field) is not None


qj6_profile.done = lambda: _pad_on_view_box() and bool(task_panel().profiles)
qj6_profile.done_what = "the profile picked: Extrude's value box and the number pad"


def qj6_distance():
    from fission180 import vr_keypad_core as core

    pad = keypad()
    J["pad_before"] = (pad.mode, pad.field.objectName(), pad.field.text())
    press_keys(pad, ["1", "0"])
    J["pad_typed"] = pad.field.text() if pad.field is not None else None
    press_keys(pad, [core.ENTER])


def _extrude_distance():
    panel = task_panel()
    try:
        return float(panel.distance.value())
    except Exception:
        return None


qj6_distance.done = lambda: ((_extrude_distance() is not None and abs(_extrude_distance() - 10.0) < 1e-9)
                             or (task_panel() is None and abs(volume() - 18000.0) < 1e-3))
qj6_distance.done_what = "1 0 Enter on the number pad: Extrude's distance 10 mm"


def qj6_typed():
    h.note("journey", "QJ6 the pad on %s, then typed: %r" % (J.get("pad_before"), J.get("pad_typed")))
    J["enter_finished"] = task_panel() is None
    h.note("journey", "QJ6 Enter on the pad finished Extrude by itself: %s" % J["enter_finished"])
    h.check("QJ6 Extrude's distance typed on the number pad: 10 mm", J["enter_finished"]
            or abs(_extrude_distance() - 10.0) < 1e-9, (_extrude_distance(), J.get("pad_before"), J.get("pad_typed")))


def ok_button():
    """The OK button of the open task panel (FreeCAD's TaskView, mirrored on the left hand)."""
    for widget in Gui.getMainWindow().findChildren(QtWidgets.QAbstractButton):
        if widget.isVisible() and widget.text().replace("&", "") == "OK":
            node = widget
            while node is not None and node.metaObject().className() != "Gui::TaskView::TaskView":
                node = node.parentWidget()
            if node is not None:
                return widget
    return None


def qj_ok():
    if task_panel() is None:
        return  # (Enter on the pad finished it already)
    widget_click(ok_button())


qj_ok.ready = lambda: task_panel() is None or (ok_button() is not None and mirrored(ok_button()) is not None)
qj_ok.ready_what = "the task panel's OK on a VR panel"
qj_ok.done = lambda: task_panel() is None
qj_ok.done_what = "OK closed the dialog"


def qj6_check():
    h.check("QJ6 Extrude 10 mm: a 60 x 30 x 10 solid", abs(volume() - 18000.0) < 1e-3, volume())
    J["volume_box"] = volume()


# -- QJ6b / QJ6c: sketches after the extrude (Luca on the Quest, 2026-12-21: "Sometime after
# extruding ... I could not select sketch planes. I could select faces on the body I extruded,
# but I could not put down any sketches on that body") ------------------------------------------
def top_face_middle():
    shape = body_solid().Shape
    return max(shape.Faces, key=lambda f: f.CenterOfMass.z).CenterOfMass


def qj6b_face():
    J["t"] += 1.0
    J["top_at"] = top_face_middle()
    laser_click(J["top_at"], towards=V(0.3, 0.2, 1.0))


qj6b_face.ready = lambda: picker() is not None
qj6b_face.ready_what = "Create Sketch's plane squares (after the extrude)"
qj6b_face.done = lambda: h.in_sketch() is not None
qj6b_face.done_what = "a sketch open after the laser clicked the solid's top face"


def _sketch_plane():
    sketch = h.in_sketch()
    if sketch is None:
        return None
    placement = sketch.getGlobalPlacement() if hasattr(sketch, "getGlobalPlacement") else sketch.Placement
    return placement.Base, placement.Rotation.multVec(V(0, 0, 1))


def qj6b_check():
    plane = _sketch_plane()
    h.check(
        "QJ6b after the extrude, Create Sketch on its top face (the laser): a sketch on the face",
        plane is not None and abs(plane[0].z - J["top_at"].z) < 1e-6 and abs(abs(plane[1].z) - 1.0) < 1e-6,
        (plane, J.get("top_at"), task_name()),
    )


def clear_spot(role):
    """The point of a plane's square where the laser passes farthest from the solid, before the square and behind it: a
    face seen through a square takes the click (PlanePicker.square_for_click). The squares' size goes by where the
    headset is (Monado's moves): at some sizes a fixed spot had the solid's top face behind it (2026-12-31)."""
    import Part

    solid = body_solid().Shape
    spots = [picker().spot(role, a / 10.0, b / 10.0) for a in range(-8, 9, 4) for b in range(-8, 9, 4)]
    return max(spots, key=lambda spot: solid.distToShape(Part.makeLine(EYE, EYE + (spot - EYE) * 3.0))[0])


def qj6c_plane():
    J["t"] += 1.0
    laser_click(clear_spot("XZ_Plane"), towards=V(0.0, -1.0, 0.3))


qj6c_plane.ready = lambda: picker() is not None
qj6c_plane.ready_what = "Create Sketch's plane squares (after the extrude, again)"
qj6c_plane.done = lambda: h.in_sketch() is not None
qj6c_plane.done_what = "a sketch open after the laser clicked the XZ square"


def qj6c_check():
    plane = _sketch_plane()
    h.check(
        "QJ6c after the extrude, Create Sketch on the XZ plane (the laser): a sketch on XZ",
        plane is not None and abs(abs(plane[1].y) - 1.0) < 1e-6,
        (plane, task_name()),
    )


def _sketch_closed():
    return h.in_sketch() is None

def vertical_edge():
    """The front-left vertical edge of the solid (seen from EYE): its middle."""
    shape = body_solid().Shape
    edges = [e for e in shape.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > 1.0
             and abs(e.Vertexes[0].Point.x - e.Vertexes[-1].Point.x) < 1e-6]
    edge = min(edges, key=lambda e: (round(e.Vertexes[0].Point.y, 6), e.Vertexes[0].Point.x))
    return (edge.Vertexes[0].Point + edge.Vertexes[-1].Point) * 0.5, edge.Length


def qj7_edge():
    J["t"] += 1.0
    J["edge_at"], J["edge_length"] = vertical_edge()
    laser_click(J["edge_at"], towards=V(0.0, 0.0, 0.0))


qj7_edge.ready = lambda: task_name() == "FilletPanel"
qj7_edge.ready_what = "Fillet's dialog open"


def _pad_on_field():
    pad = keypad()
    return pad is not None and pad.visible() and pad.field is not None


qj7_edge.done = lambda: _pad_on_field() and len(Gui.Selection.getSelectionEx("", 0)) >= 1
qj7_edge.done_what = "the edge picked and the number pad on Fillet's radius"


def qj7_radius():
    from fission180 import vr_keypad_core as core

    pad = keypad()
    J["fillet_pad"] = (pad.mode, pad.field.objectName(), pad.field.metaObject().className(), field_text_of(pad))
    J["fillet_sel"] = [(o.ObjectName, list(o.SubElementNames)) for o in Gui.Selection.getSelectionEx("", 0)]
    press_keys(pad, ["2"])
    J["fillet_typed"] = field_text_of(pad)
    press_keys(pad, [core.ENTER])


def field_text_of(pad):
    from fission180 import vr_keypad

    try:
        return vr_keypad.field_text(pad.field)
    except Exception as exc:
        return repr(exc)


def rounded(length):
    """What a 2 mm round takes off an edge `length` long."""
    return (1.0 - math.pi / 4.0) * 2.0 * 2.0 * length


qj7_radius.done = lambda: abs(volume() - (18000.0 - rounded(J["edge_length"]))) < 0.05 or task_panel() is None
qj7_radius.done_what = "2 Enter on the number pad: the edge rounded (the preview), or Fillet finished"


def qj7_check():
    fillets = [(o.Name, o.TypeId, str(getattr(o, "Radius", "")), getattr(o, "Base", None) and o.Base[1])
               for o in doc().Objects if "illet" in o.TypeId or "illet" in o.Name]
    expected = 18000.0 - rounded(J["edge_length"])
    h.check("QJ7 Fillet 2 mm on the edge the laser picked", abs(volume() - expected) < 0.05,
            (volume(), fillets, J.get("edge_at"), J.get("fillet_sel"), J.get("fillet_pad"), J.get("fillet_typed")))


def qj8_fan():
    st = palette_state()
    groups = st.get("groups") or []
    if h.check("QJ8 MODIFY is on the palette", "MODIFY" in groups, groups):
        palette_click(("group", groups.index("MODIFY")))


qj8_fan.done = lambda: palette_state().get("fanned") == "MODIFY"
qj8_fan.done_what = "the laser fanned MODIFY out"


def params_dialog():
    from fission180 import parameters_ui

    dialog = parameters_ui.ParametersDialog.last
    try:
        return dialog if dialog is not None and dialog.isVisible() else None
    except RuntimeError:
        return None


def qj8_choose():
    palette_click(tool_target("Change Parameters"))


qj8_choose.done = lambda: params_dialog() is not None and mirrored(params_dialog()) is not None
qj8_choose.done_what = "Change Parameters open, shown in VR"


def distance_item(value="10"):
    """The model parameters' row of the Extrude's distance (its value starting with `value`)."""
    tree = params_dialog().model
    found = []

    def walk(item):
        for k in range(item.childCount()):
            child = item.child(k)
            text = " ".join(child.text(c) for c in range(tree.columnCount()))
            if child.text(3).startswith(value) and ("istance" in text or "ength" in text):
                found.append(child)
            walk(child)

    walk(tree.invisibleRootItem())
    return found[0] if found else None


def qj8_edit():
    tree = params_dialog().model
    item = distance_item()
    if not h.check("QJ8 the Extrude's 10 mm is a model parameter", item is not None):
        return
    tree.scrollToItem(item)
    rect = tree.visualItemRect(item)
    column = 2  # Expression
    x = tree.header().sectionViewportPosition(column) + 10
    widget_click(tree.viewport(), QtCore.QPoint(x, rect.center().y()), double=True)


def _cell_editor():
    dialog = params_dialog()
    if dialog is None:
        return None
    focus = QtWidgets.QApplication.focusWidget() or dialog.focusWidget()
    return focus if isinstance(focus, QtWidgets.QLineEdit) and dialog.model.isAncestorOf(focus) else None


def _typing_layer_on(field):
    for layer in (keyboard(), keypad()):
        if layer is not None and layer.visible() and layer.field is field:
            return layer
    return None


qj8_edit.done = lambda: _cell_editor() is not None and _typing_layer_on(_cell_editor()) is not None
qj8_edit.done_what = "the cell's editor open with the keyboard (or the number pad) on it"


def qj8_type():
    from fission180 import vr_keyboard_core as kcore
    from fission180 import vr_keypad_core as pcore

    editor = _cell_editor()
    layer = _typing_layer_on(editor)
    J["cell_layer"] = layer.name
    if layer.name == "keypad":
        press_keys(layer, ["1", "5", pcore.ENTER])
    else:
        clear = [kcore.BACKSPACE] * len(editor.text()) if editor.selectedText() != editor.text() else []
        press_keys(layer, clear + ["1", "5", kcore.ENTER])


qj8_type.done = lambda: _cell_editor() is None and distance_item("15") is not None
qj8_type.done_what = "15 typed in the cell, Enter: the row says 15"


def qj8_ok():
    buttons = params_dialog().findChild(QtWidgets.QDialogButtonBox)
    widget_click(buttons.button(QtWidgets.QDialogButtonBox.Ok))


qj8_ok.done = lambda: params_dialog() is None
qj8_ok.done_what = "Change Parameters closed with OK"


def qj8_check():
    expected = 60.0 * 30.0 * 15.0 - rounded(J["edge_length"])
    h.check("QJ8 Change Parameters made the solid 15 tall", abs(volume() - expected) < 0.05,
            (volume(), expected, J.get("cell_layer")))
    J["volume"] = volume()
    J["features"] = sorted(o.TypeId for o in doc().Objects)
    J["model"] = model_facts(doc())
    # (3 sketches: the profile and QJ6b's and QJ6c's, made after the extrude and left empty)
    h.check("QJ8 the design: one body, three sketches, one extrude, one fillet",
            J["model"]["count"] == {"PartDesign::Body": 1, "Sketcher::SketchObject": 3, "PartDesign::Pad": 1,
                                    "PartDesign::Fillet": 1}, J["model"]["count"])
    h.check("QJ8 ... the extrude 15 mm, the sketch's dimension 60 mm, the fillet 2 mm",
            J["model"]["pad"] == 15.0 and 60.0 in J["model"]["dims"] and J["model"]["fillet"] == 2.0, J["model"])


def model_facts(d):
    """The design's features counted, the extrude's length, the sketch's dimensions, the fillet's
    radius and the body's volume."""
    count = {}
    for o in d.Objects:
        if o.TypeId in ("PartDesign::Body", "Sketcher::SketchObject", "PartDesign::Pad", "PartDesign::Fillet"):
            count[o.TypeId] = count.get(o.TypeId, 0) + 1
    pads = [o for o in d.Objects if o.TypeId == "PartDesign::Pad"]
    sketches = [o for o in d.Objects if o.TypeId == "Sketcher::SketchObject"]
    fillets = [o for o in d.Objects if o.TypeId == "PartDesign::Fillet"]
    bodies = [o for o in d.Objects if o.TypeId == "PartDesign::Body"]
    return {
        "count": count,
        "pad": round(float(pads[0].Length.Value), 9) if pads else None,
        "dims": sorted(round(c.Value, 9) for c in sketches[0].Constraints
                       if c.Type in ("Distance", "DistanceX", "DistanceY")) if sketches else [],
        "fillet": round(float(fillets[0].Radius.Value), 9) if fillets else None,
        "volume": round(bodies[0].Shape.Volume, 6) if bodies else None,
    }


def save_dialog():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if widget.objectName() == "Fission180SaveDialog" and widget.isVisible():
            return widget
    return None


def qj9_menu():
    if open_panel() != "menu":
        left_tap("menu")


qj9_menu.done = lambda: hands().done() and open_panel() == "menu" and menus().menu.shown
qj9_menu.done_what = "≡ opened the menu"


def qj9_save():
    menu_click(("quick", "Save"))


qj9_save.done = lambda: (save_dialog() is not None and mirrored(save_dialog()) is not None
                         and keyboard().visible() and keyboard().field is save_dialog().name)
qj9_save.done_what = "Fission's Save dialog in VR, the keyboard on its name"


def qj9_type():
    from fission180 import vr_keyboard_core as core

    dialog = save_dialog()
    J["save_buttons"] = (vi.button_order(dialog), vi.enter_buttons(dialog))
    h.check("QJ9 the Save dialog's buttons are in the Quest's order (Android's: Cancel, Save)",
            J["save_buttons"][0] == ["Cancel", "Save"], J["save_buttons"])
    h.check("QJ9 Save is the Save dialog's Enter button (it was Cancel on the Quest)",
            J["save_buttons"][1] == ["Save"], J["save_buttons"])
    box = dialog.name
    clear = [core.BACKSPACE] * len(box.text()) if box.selectedText() != box.text() else []
    press_keys(keyboard(), clear)
    type_word(NAME)
    J["save_typed"] = (box.text(), save_dialog().location.text())
    press_keys(keyboard(), [core.ENTER])
    h.note("journey", "QJ9 typed %r; then the keyboard sent %r; keyboard on %s" % (
        J["save_typed"], keyboard().sent[-4:], keyboard().field))


qj9_type.done = lambda: save_dialog() is None or bool(save_dialog().message.text())
qj9_type.done_what = "the Save dialog closed (saved, or not), or saying why not"


def qj9_check():
    dialog = save_dialog()
    saved = dialog is None and doc() is not None and bool(doc().FileName) and os.path.isfile(doc().FileName)
    if not h.check("QJ9 Enter on the VR keyboard saved (the Save dialog took the name; on the Quest it closed "
                   "without saving)", saved,
                   (J.get("save_typed"), J.get("save_buttons"), dialog.message.text() if dialog is not None else None,
                    doc().FileName if doc() is not None else None)):
        return
    path = doc().FileName
    h.check("QJ9 ≡ Save saved the design under the name typed in VR",
            os.path.basename(path) == NAME + ".FCStd" and os.path.isfile(path), path)
    J["saved"] = path


def export_dialog():
    from fission180 import export_ui

    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, export_ui.ExportDialog) and widget.isVisible():
            return widget
    return None


def qj10_file():
    if open_panel() != "menu":
        left_tap("menu")


qj10_file.done = lambda: hands().done() and open_panel() == "menu" and menus().menu.shown
qj10_file.done_what = "≡ opened the menu"


def qj10_page():
    menu_click(("file_menu",))


qj10_page.done = lambda: palette_state().get("menu_page") == "file"
qj10_page.done_what = "the File page"


def qj10_export():
    labels = [label for a, label, _c in palette_state()["menu"] if a[0] == "file"]
    if h.check("QJ10 the File page has Export", "Export" in labels, labels):
        menu_click(("file", labels.index("Export")))


qj10_export.done = lambda: export_dialog() is not None and mirrored(export_dialog()) is not None
qj10_export.done_what = "Export's dialog in VR"


def qj10_name():
    dialog = export_dialog()
    h.check("QJ10 Export's type is STEP", dialog.type.currentText() == "STEP", dialog.type.currentText())
    modal = QtWidgets.QApplication.activeModalWidget()
    if modal is not None:
        h.note("journey", "QJ10 a modal window before the click: %s %r %r visible %s modality %s blocked %s" % (
            modal.metaObject().className(), modal.windowTitle(), getattr(modal, "text", lambda: "")(),
            modal.isVisible(), str(modal.windowModality()), mirrored(dialog.name)._blocked()))
    widget_click(dialog.name)


qj10_name.done = lambda: keyboard().visible() and keyboard().field is export_dialog().name
qj10_name.done_what = "the keyboard on Export's name field"


def qj10_type():
    from fission180 import vr_keyboard_core as core

    box = export_dialog().name
    press_keys(keyboard(), [core.RIGHT] * len(box.text()) + [core.BACKSPACE] * len(box.text()))
    type_word(STEP_NAME)


qj10_type.done = lambda: export_dialog().name.text() == STEP_NAME
qj10_type.done_what = "the STEP file's name typed"


def step_path():
    return os.path.join(export_dialog().folder.text() if export_dialog() else J["folder"], STEP_NAME + ".step")


def qj10_go():
    J["step"] = step_path()
    widget_click(export_dialog().export_button)


qj10_go.done = lambda: export_dialog() is None and os.path.isfile(J["step"])
qj10_go.done_what = "Export wrote the STEP file"


def qj10_check():
    import Part

    shape = Part.read(J["step"])
    h.check("QJ10 the STEP file holds the solid", abs(shape.Volume - J["volume"]) < 0.5,
            (shape.Volume, J["volume"]))
    h.check("QJ10 'Open the folder afterwards' did not try to open a file browser on the Quest",
            not J["opened_folder"], J["opened_folder"])


def qj11_menu():
    if open_panel() != "menu":
        left_tap("menu")


qj11_menu.done = lambda: hands().done() and open_panel() == "menu" and menus().menu.shown
qj11_menu.done_what = "≡ opened the menu"


def qj11_close():
    label = doc().Label
    docs = [(a, text) for a, text, _c in palette_state()["menu"] if a[0] == "doc"]
    mine = [a for a, text in docs if text.startswith(label)]
    if h.check("QJ11 the design's tab in ≡", mine, docs):
        menu_click(("doc_close", mine[0][1]))


qj11_close.done = lambda: J["doc"] not in App.listDocuments()
qj11_close.done_what = "the saved design closed from ≡"


def file_dialog():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(widget, QtWidgets.QFileDialog) and widget.isVisible():
            return widget
    return None


def qj11_open():
    if open_panel() != "menu":
        left_tap("menu")
        return
    menu_click(("quick", "Open"))


qj11_open.done = lambda: file_dialog() is not None and mirrored(file_dialog()) is not None
qj11_open.done_what = "≡ Open: Qt's file dialog in VR"


def _list_view():
    dialog = file_dialog()
    for name in ("listView", "treeView"):
        view = dialog.findChild(QtWidgets.QAbstractItemView, name)
        if view is not None and view.isVisible():
            return view
    return None


def _index_of(view, text):
    model = view.model()
    root = view.rootIndex()
    for row in range(model.rowCount(root)):
        index = model.index(row, 0, root)
        if index.data() == text:
            return index
    return None


def qj11_folder():
    dialog = file_dialog()
    J["dialog_start"] = dialog.directory().absolutePath()
    view = _list_view()
    index = _index_of(view, "designs")
    if h.check("QJ11 the dialog lists the folder 'designs'", index is not None, J["dialog_start"]):
        widget_click(view.viewport(), view.visualRect(index).center(), double=True)


qj11_folder.ready = lambda: _list_view() is not None and _index_of(_list_view(), "designs") is not None
qj11_folder.ready_what = "the file dialog listing 'designs'"
qj11_folder.done = lambda: os.path.normcase(file_dialog().directory().absolutePath()) == os.path.normcase(J["folder"])
qj11_folder.done_what = "a double-click went into the folder"


def _file_name_edit():
    return file_dialog().findChild(QtWidgets.QLineEdit, "fileNameEdit")


def qj11_name():
    widget_click(_file_name_edit())


qj11_name.done = lambda: keyboard().visible() and keyboard().field is _file_name_edit()
qj11_name.done_what = "the keyboard on the file dialog's name field"


def qj11_type():
    from fission180 import vr_keyboard_core as core

    type_word(NAME + ".FCStd")
    press_keys(keyboard(), [core.ENTER])


def _reopened():
    for name in App.listDocuments():
        d = App.getDocument(name)
        if d.FileName and os.path.normcase(d.FileName) == os.path.normcase(J["saved"]):
            return d
    return None


qj11_type.done = lambda: file_dialog() is None and _reopened() is not None
qj11_type.done_what = "the design open again"


def qj11_check():
    d = _reopened()
    d.recompute()
    from Fission180Tests.gui import bodies_steps as s

    bodies = [o for o in d.Objects if o.TypeId == "PartDesign::Body"]
    vol = bodies[0].Shape.Volume if bodies else 0.0
    h.check("QJ11 re-opened: the same solid", abs(vol - J["volume"]) < 1e-6, (vol, J["volume"]))
    h.check("QJ11 ... the same features", sorted(o.TypeId for o in d.Objects) == J["features"],
            (sorted(o.TypeId for o in d.Objects), J["features"]))
    h.check("QJ11 ... the same sizes (extrude, dimension, fillet) and features", model_facts(d) == J["model"],
            (model_facts(d), J["model"]))
    h.check("QJ11 ... VR shows it", vv().STATE.get("doc") == d.Name, vv().STATE.get("doc"))
    del s


def qj_end():
    from fission180 import export_ui, vr_input

    export_ui.OPEN_FOLDER = J.get("open_folder_was")
    vi.use_button_layout(None)
    if J.get("hands") is not None:
        J["hands"].clear()
        vr_input.TEST = None
    h.check("QJ the journey ran to the end, VR still on", vv().running())


# -- QM: the marking menu with A, the real pointer and panels layers (after the Extrude) ----------------
# A (the right controller's primary) and the trigger go through VR's own layers here (vr_input.TEST's
# right hand, aimed): the pointer layer on the design (vr_pointer.Layer), the panels layer on a panel.
def _marking_menus():
    """The marking menus open now (newest last)."""
    found = []
    for widget in QtWidgets.QApplication.topLevelWidgets():
        try:
            if widget.objectName() == "Fission180MarkingMenu" and widget.isVisible():
                found.append(widget)
        except RuntimeError:
            continue
    return found


def _menu_panels():
    """VR's panels of marking menus (open or not: a closed menu must leave none)."""
    from fission180 import vr_panels

    found = []
    for panel in vr_panels.live():
        try:
            if getattr(panel, "widget", None) is not None and panel.widget.objectName() == "Fission180MarkingMenu":
                found.append(panel)
        except RuntimeError:
            found.append(panel)  # (its menu deleted, the panel still there)
    return found


def _describe(widget):
    if widget is None:
        return None
    try:
        parent = widget.parentWidget()
        return (widget.metaObject().className(), widget.objectName(), widget.isVisible(),
                widget.geometry().getRect(), int(widget.windowFlags()),
                parent.metaObject().className() if parent is not None else None,
                parent.objectName() if parent is not None else None)
    except RuntimeError:
        return "deleted"


def _right_ray(origin, target):
    """The right hand's state, its laser from room point `origin` through room point `target`."""
    from fission180 import vr_math

    d = vr_math.normalized(vr_math.sub(target, origin))
    anchor = hands().anchor
    return {"at": tuple(o - a for o, a in zip(origin, anchor)), "turn": vr_math.between((0.0, 0.0, -1.0), d),
            "active": True}


def _right_on_design(p_mm):
    """The right hand's state, its laser onto the design's point p_mm (from EYE, as laser_click)."""
    world = ctx().world
    return _right_ray(world.to_room(tuple(EYE)), world.to_room(tuple(p_mm)))


def _right_on_panel(panel, u, v):
    """The right hand's state, its laser straight onto a panel at u, v (0..1 of its width,
    height), from 0.3 m in front of it."""
    from fission180 import vr_panels, vr_panels_core

    pose = vr_panels.room_pose(panel, ctx())
    origin, direction = vr_panels_core.aim_ray(pose, panel.width_m, panel.height_m, u, v, back=0.3)
    from fission180 import vr_math

    return _right_ray(origin, vr_math.add(origin, direction))


def right_press(aimed, button="primary"):
    """The right laser aimed, then A ("primary") or the trigger pressed and let go there."""
    down, up = (1.0, 0.0) if button == "trigger" else (True, False)
    hands().then(4, right=aimed).then(3, right={button: down}).then(3, right={button: up})


def _menu_shown():
    """One marking menu open, VR shows its picture."""
    menus = _marking_menus()
    panel = mirrored(menus[-1]) if menus else None
    return panel is not None and panel.digest is not None


def _design_spot():
    """The top of the journey's solid (60 x 30, 15 tall): where A is pressed on the design."""
    return V(30.0, 15.0, 15.0)


def _laser_note(what):
    """Where the laser is (tests' notes): the panel the panels layer has under it, or the design."""
    panels = slot("panels")
    hit = getattr(panels, "hit", None) if panels is not None else None
    h.note("journey", "%s: %d marking menu(s) open; the laser on %s" % (
        what, len(_marking_menus()), hit[0].name if hit else "the design"))


def qm_setup():
    from fission180 import vr_pointer, vr_settings

    J["smoothing_was"] = vr_settings.smoothing()
    vr_settings.set_smoothing("off")  # (the laser where the hand points, at once; read by VR's settings)
    ctx().apply_settings()
    h.check("QM no marking menu open to start with", not _marking_menus(), _marking_menus())
    # (QJ11 left the ≡ menu open on the left hand: put away, as a person does. Monado's head sways, and with
    # it where the design stands: some runs had the menu between the right hand and the design)
    ctx().open_panel.close()
    stray = vr_pointer.open_popup()
    h.check("QM ... nor any pop-up", stray is None, _describe(stray))
    hands().then(4, right=_right_on_design(_design_spot()))


qm_setup.done = lambda: hands().done() and open_panel() is None and not menus().menu.shown
qm_setup.done_what = "the ≡ menu put away, the right controller's laser on the design"


def _a_press(k):
    """A step: the k-th A press with the laser on the design (Luca's Quest: A again and again);
    before it, the menus the presses so far left open are checked: A opens the marking menu, A
    again closes it (one open after an odd number of presses, none after an even one)."""

    def step():
        _laser_note("before A press %d" % k)
        if k > 1:
            want = (k - 1) % 2
            h.check("QM %d A press(es) on the design: %d marking menu open (A opens it, A again closes it, "
                    "never a stack)" % (k - 1, want), len(_marking_menus()) == want, len(_marking_menus()))
        right_press(_right_on_design(_design_spot()))
        mark()

    step.__name__ = "qm_a%d" % k
    step.done = lambda: hands().done() and frames_since(4)()
    step.done_what = "A press %d with the laser on the design" % k
    return step


def qm_after_five():
    _laser_note("after 5 A presses")


qm_after_five.done = _menu_shown
qm_after_five.done_what = "one marking menu open after five A presses, shown in VR"


def qm_one_menu():
    from fission180 import vr_pointer

    menus = _marking_menus()
    h.check("QM A opens the marking menu and A again closes it: five presses leave one menu open, "
            "never a stack", len(menus) == 1, len(menus))
    h.check("QM ... VR finds the open menu (off the screen, Qt 6.8 does not list it as its pop-up)",
            vr_pointer.open_popup() is menus[-1], vr_pointer.open_popup())
    menu = menus[-1]
    panel = mirrored(menu)
    picture = panel.picture()
    dpr = picture.devicePixelRatio()

    def alpha(x, y):  # (menu pixels)
        return QtGui.QColor.fromRgba(picture.pixel(int(x * dpr), int(y * dpr))).alpha()

    slot = menu.slots[0].geometry().center()
    h.check("QM the menu's panel is see-through outside its ring, buttons and list (no rectangle behind)",
            alpha(3, 3) == 0 and alpha(menu.width() - 3, menu.height() - 3) == 0,
            (alpha(3, 3), alpha(menu.width() - 3, menu.height() - 3)))
    h.check("QM ... and solid on its buttons", alpha(slot.x(), slot.y()) == 255, alpha(slot.x(), slot.y()))
    h.check("QM ... that is the picture VR shows", panel.digest == panel.desktop_digest(),
            (panel.digest, panel.desktop_digest()))
    # A with the laser on the menu's own panel: the middle of its ring (a square window's middle,
    # the list below it: marking_menu.MarkingMenu)
    right_press(_right_on_panel(panel, 0.5, menu.width() / 2.0 / menu.height()))
    mark()


qm_one_menu.done = lambda: hands().done() and frames_since(4)()
qm_one_menu.done_what = "A with the laser on the marking menu's own panel"


def _all_gone(what):
    from fission180 import vr_pointer

    h.check("QM %s: no marking menu open" % what, not _marking_menus(), _marking_menus())
    h.check("QM ... no pop-up left behind (Qt's, or off the screen)",
            QtWidgets.QApplication.activePopupWidget() is None and vr_pointer.open_popup() is None,
            (QtWidgets.QApplication.activePopupWidget(), vr_pointer.open_popup()))
    h.check("QM ... and no panel of it in VR", not _menu_panels(), _menu_panels())


def qm_closed_on_panel():
    _all_gone("A on the menu's own panel closes it")
    right_press(_right_on_design(_design_spot()))  # A on the design: the menu again


qm_closed_on_panel.done = lambda: hands().done() and _menu_shown()
qm_closed_on_panel.done_what = "A on the design opened the marking menu again"


def qm_corner():
    panel = mirrored(_marking_menus()[-1])
    right_press(_right_on_panel(panel, 0.02, 0.02), "trigger")  # the see-through corner
    mark()


qm_corner.done = lambda: hands().done() and frames_since(4)()
qm_corner.done_what = "the trigger on the see-through corner of the menu's panel"


def qm_corner_closed():
    _all_gone("the trigger on the see-through part round the ring is outside the menu: it closes it")
    right_press(_right_on_design(_design_spot()))  # A on the design: open ...
    right_press(_right_on_design(_design_spot()))  # ... and A on the design again: closed
    mark()


qm_corner_closed.done = lambda: hands().done() and frames_since(4)()
qm_corner_closed.done_what = "A twice on the design"


def qm_toggled():
    _all_gone("A on the design opens the menu, A again closes it")
    hands().then(2, right=dict(active=False))


qm_toggled.done = lambda: hands().done()
qm_toggled.done_what = "the right controller put away"


def qm_plane():
    h.note("journey", "QM marking menus open when the trigger clicks the XY square: %d" % len(_marking_menus()))
    p = picker()
    right_press(_right_on_design(tuple(p.spot("XY_Plane", 0.6, 0.6))), "trigger")


qm_plane.ready = lambda: picker() is not None
qm_plane.ready_what = "Create Sketch's plane squares"
qm_plane.done = lambda: hands().done() and h.in_sketch() is not None
qm_plane.done_what = "a sketch open after the trigger on the XY square (VR's pointer layer), right after the menu"


# -- QS: Luca's Quest case (2026-12-21): a big circle on XY round the origin, extruded, then
# Create Sketch: "I could not select sketch planes. I could select faces on the body I
# extruded, but I could not put down any sketches on that body". The cylinder hides the origin
# squares; the trigger goes through VR's own pointer layer, as in the headset -----------------
BIG_R = 100.0
BIG_H = 30.0


def qs_menu():
    qj1_menu()


qs_menu.done, qs_menu.done_what = qj1_menu.done, qj1_menu.done_what


def qs_new():
    qj1_new()


qs_new.done = _new_in_front
qs_new.done_what = "≡ New: a design of its own for Luca's case, shown in VR"


def qs_plane():
    p = picker()
    right_press(_right_on_design(tuple(p.spot("XY_Plane", 0.6, 0.6))), "trigger")


qs_plane.ready = lambda: picker() is not None
qs_plane.ready_what = "Create Sketch's plane squares"
qs_plane.done = lambda: hands().done() and h.in_sketch() is not None
qs_plane.done_what = "a sketch open after VR's trigger on the XY square"


def _plane_name(plane):
    if plane is None:
        return None
    n = plane[1]
    for name, axis in (("XY", (0, 0, 1)), ("XZ", (0, 1, 0)), ("YZ", (1, 0, 0))):
        if abs(abs(n.x * axis[0] + n.y * axis[1] + n.z * axis[2]) - 1.0) < 1e-6:
            return name
    return "slanted"


def qs_plane_check():
    J["qs_vr_plane"] = _plane_name(_sketch_plane())
    h.note("journey", "QS VR's trigger on the XY square opened a sketch on %s" % J["qs_vr_plane"])


def qs_plane2():
    """The same spot of the XY square with the laser_click path QJ2 uses (the Pointer driven
    directly): which plane it gives, to compare with VR's trigger."""
    p = picker()
    J["t"] += 1.0
    laser_click(p.spot("XY_Plane", 0.6, 0.6))


qs_plane2.ready = lambda: picker() is not None
qs_plane2.ready_what = "Create Sketch's plane squares (again)"
qs_plane2.done = lambda: h.in_sketch() is not None
qs_plane2.done_what = "a sketch open after the laser clicked the XY square (QJ2's way)"


def qs_plane2_check():
    J["qs_direct_plane"] = _plane_name(_sketch_plane())
    h.note("journey", "QS the direct laser click on the XY square opened a sketch on %s" % J["qs_direct_plane"])
    # (from EYE, in front and above, the XZ square can stand in front of that spot of the XY
    # square: the square in front takes the click, as Fusion's do; what matters here is that
    # VR's own trigger picks what the direct click picks)
    h.check("QS VR's trigger on a plane square picks the same plane as the direct laser click",
            J.get("qs_vr_plane") is not None and J.get("qs_vr_plane") == J["qs_direct_plane"],
            (J.get("qs_vr_plane"), J["qs_direct_plane"]))


def _circles():
    return [geo for geo in sk().Geometry if geo.TypeId == "Part::GeomCircle"] if sk() is not None else []


def qs_circle():
    J["t"] += 1.0
    for x, y in ((0.0, 0.0), (BIG_R, 0.0)):
        laser_click(g(x, y))
        h.settle()


qs_circle.ready = lambda: sk() is not None and _tool_running()
qs_circle.ready_what = "the circle tool running"
qs_circle.done = lambda: len(_circles()) == 1
qs_circle.done_what = "a circle after two laser clicks"


def qs_circle_check():
    c = _circles()
    plane = _sketch_plane()
    h.check("QS a circle of 200 mm round the origin", len(c) == 1 and abs(c[0].Radius - BIG_R) < 1.0,
            ([(geo.Center, geo.Radius) for geo in c], plane))


def qs_distance():
    from fission180 import vr_keypad_core as core

    pad = keypad()
    press_keys(pad, ["3", "0"])
    press_keys(pad, [core.ENTER])


qs_distance.ready = lambda: _pad_on_view_box() and bool(task_panel().profiles)
qs_distance.ready_what = "the circle's area taken, Extrude's value box and the number pad"
qs_distance.done = lambda: task_panel() is None or (
    _extrude_distance() is not None and abs(_extrude_distance() - BIG_H) < 1e-9)
qs_distance.done_what = "30 typed on the number pad, Enter"


def qs_ok():
    qj_ok()


qs_ok.ready, qs_ok.ready_what = qj_ok.ready, qj_ok.ready_what
qs_ok.done, qs_ok.done_what = qj_ok.done, qj_ok.done_what


def _big_solid():
    tops = []
    for o in App.ActiveDocument.Objects:  # (the journey's design was closed and opened again: QJ11)
        shape = getattr(o, "Shape", None)
        if o.TypeId == "PartDesign::Body" and shape is not None and not shape.isNull() and shape.Solids:
            tops.append(o)
    return max(tops, key=lambda o: o.Shape.Volume) if tops else None


def _cap_facing_eye(body):
    """The cylinder's flat end the laser from EYE sees: (its middle, its normal)."""
    caps = [f for f in body.Shape.Faces if f.Surface.__class__.__name__ == "Plane"]
    best = None
    for f in caps:
        mid = f.CenterOfMass
        n = f.normalAt(*f.Surface.parameter(mid))
        facing = n.dot(EYE - mid)
        if facing > 0 and (best is None or facing > best[0]):
            best = (facing, mid, n)
    return (best[1], best[2]) if best else (None, None)


def qs_extruded():
    body = _big_solid()
    box = body.Shape.BoundBox if body is not None else None
    h.check("QS the big circle extruded: a cylinder round the origin, 200 mm across",
            box is not None and sorted((box.XLength, box.YLength, box.ZLength))[-1] > 199.0, box)
    J["cap_mid"], J["cap_normal"] = _cap_facing_eye(body) if body is not None else (None, None)
    h.note("journey", "QS the cylinder's end the laser sees: %s, normal %s" % (J["cap_mid"], J["cap_normal"]))


def qs_square_again():
    """Create Sketch again: the trigger where the XY square is on the screen (inside the
    cylinder now): the frontmost face, the cylinder's top, takes it (Fusion: a square a part
    hides is picked in the browser)."""
    p = picker()
    J["qs_spot"] = tuple(p.spot("XY_Plane", 0.6, 0.6))
    h.note("journey", "QS before the click: %s, task %s" % (_laser_state(), task_name()))
    right_press(_right_on_design(J["qs_spot"]), "trigger")


qs_square_again.ready = lambda: picker() is not None
qs_square_again.ready_what = "Create Sketch's plane squares (the big cylinder made)"
qs_square_again.done = lambda: hands().done() and (h.in_sketch() is not None or frames_since(30)())
qs_square_again.done_what = "the trigger on the XY square's spot: a sketch, or 30 frames"


def _laser_state():
    sel = [(o.ObjectName, list(o.SubElementNames)) for o in Gui.Selection.getSelectionEx("", 0)]
    return "selection %s, in a sketch: %s" % (sel, h.in_sketch() is not None)


def qs_square_check():
    plane = _sketch_plane()
    h.note("journey", "QS after the click on the XY square's spot: %s, task %s, sketch plane %s" % (
        _laser_state(), task_name(), plane))
    h.check("QS after a big extrude round the origin, the trigger on the XY square's spot gives a sketch",
            plane is not None, (plane, _laser_state(), task_name()))


def qs_top():
    J["t"] += 1.0
    mark()
    mid, n = J["cap_mid"], J["cap_normal"]
    # (off the middle: the origin squares sit round the middle of a cylinder made on them)
    side = n.cross(V(0, 0, 1)) if abs(n.z) < 0.9 else V(1, 0, 0)
    side.normalize()
    J["cap_spot"] = mid - side * 60.0
    right_press(_right_on_design(tuple(J["cap_spot"])), "trigger")


qs_top.ready = lambda: picker() is not None
qs_top.ready_what = "Create Sketch's plane squares (again)"
qs_top.done = lambda: hands().done() and (h.in_sketch() is not None or frames_since(30)())
qs_top.done_what = "the trigger on the cylinder's top face: a sketch, or 30 frames"


def qs_top_check():
    plane = _sketch_plane()
    h.note("journey", "QS after the click on the top face: %s, task %s, sketch plane %s" % (
        _laser_state(), task_name(), plane))
    on_cap = plane is not None and J.get("cap_mid") is not None and abs(abs(plane[1].dot(J["cap_normal"])) - 1.0) < 1e-6 \
        and abs((plane[0] - J["cap_mid"]).dot(J["cap_normal"])) < 1e-6
    h.check("QS the trigger on the big cylinder's flat end (the side the laser sees) gives a sketch on it",
            on_cap, (plane, J.get("cap_spot"), _laser_state(), task_name()))

# -- QT: Luca's steps on the Quest (2026-12-21): "I extruded the big circle. Then i tried
# sketching on its top face. It went into sketch mode, my cursor was visible with the snap
# points, but when i went to go click to sketch a circle, the snap cursor disapeared and no
# circle was being sketched. and from that point i couldnt click on the sketch plane anymore.
# i tried to make another sketch and select the xy plane but the pointer was going straight
# thorugh the 3 plane selectors" ------------------------------------------------------------
QT_R = 150.0
QT_H = 30.0


def qt_design():
    import Part

    doc = App.newDocument("QuestBigCircle")
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    xy = [f for f in body.Origin.OriginFeatures if getattr(f, "Role", "") == "XY_Plane"][0]
    sketch.AttachmentSupport = [(xy, "")]
    sketch.MapMode = "FlatFace"
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), QT_R))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = QT_H
    doc.recompute()
    J["qt_doc"] = doc.Name


qt_design.done = lambda: vv().STATE.get("doc") == J.get("qt_doc") and ctx().view is not None
qt_design.done_what = "VR shows the big cylinder (a 300 mm circle extruded 30 mm)"


def _qt_top(x, y):
    return V(x, y, QT_H)


def _laser_m():
    laser = getattr(ctx(), "laser", None)
    return getattr(laser, "distance", None) if laser is not None else None


def qt_top_face():
    mark()
    right_press(_right_on_design(tuple(_qt_top(-60.0, -60.0))), "trigger")


qt_top_face.ready = lambda: picker() is not None
qt_top_face.ready_what = "Create Sketch's plane squares"
qt_top_face.done = lambda: hands().done() and (h.in_sketch() is not None or frames_since(30)())
qt_top_face.done_what = "VR's trigger on the top face: a sketch, or 30 frames"


def qt_top_check():
    plane = _sketch_plane()
    h.check("QT VR's trigger on the big cylinder's top face opens a sketch on it",
            plane is not None and abs(plane[0].z - QT_H) < 1e-6 and abs(abs(plane[1].z) - 1.0) < 1e-6,
            (plane, _laser_state(), task_name()))


def _qt_circles():
    s = h.in_sketch()
    return [geo for geo in s.Geometry if geo.TypeId == "Part::GeomCircle"] if s is not None else []


def qt_circle():
    h.note("journey", "QT before the circle's clicks: laser %s m, %s" % (_laser_m(), _laser_state()))
    right_press(_right_on_design(tuple(_qt_top(20.0, 20.0))), "trigger")
    hands().then(3, right=_right_on_design(tuple(_qt_top(50.0, 20.0))))
    right_press(_right_on_design(tuple(_qt_top(60.0, 20.0))), "trigger")
    mark()


qt_circle.ready = lambda: h.in_sketch() is not None and _tool_running()
qt_circle.ready_what = "the circle tool running in the sketch on the top face"
qt_circle.done = lambda: hands().done() and (len(_qt_circles()) == 1 or frames_since(30)())
qt_circle.done_what = "two trigger clicks on the top face: a circle, or 30 frames"


def qt_circle_check():
    circles = _qt_circles()
    h.note("journey", "QT after the circle's clicks: laser %s m, %s, circles %s" % (
        _laser_m(), _laser_state(), [(c.Center, c.Radius) for c in circles]))
    h.check("QT two clicks of VR's trigger in the sketch on the top face draw a circle (40 mm across)",
            len(circles) == 1 and abs(circles[0].Radius - 40.0) < 1.0, [(c.Center, c.Radius) for c in circles])


def qt_again():
    mark()
    h.note("journey", "QT before Create Sketch's click again: laser %s m" % _laser_m())
    right_press(_right_on_design(tuple(_qt_top(-70.0, 30.0))), "trigger")


qt_again.ready = lambda: picker() is not None
qt_again.ready_what = "Create Sketch's plane squares (again)"
qt_again.done = lambda: hands().done() and (h.in_sketch() is not None or frames_since(30)())
qt_again.done_what = "VR's trigger on the top face again: a sketch, or 30 frames"


def qt_again_check():
    plane = _sketch_plane()
    h.check("QT ... and afterwards VR's trigger still reaches the design: another sketch on the top face",
            plane is not None and abs(plane[0].z - QT_H) < 1e-6, (plane, _laser_state(), task_name(), _laser_m()))



# -- QU: what a person cannot see never takes the laser, and what takes a click shows it (Luca's
# Quest, 2026-12-21, with a solid as big as furniture: the laser "going straight thorugh the 3
# plane selectors"; his hands beside or in the solid). Real layers, both hands -----------------
def qu_clear():
    """A panel whose picture is see-through but for a strip at its top, on the left controller,
    between the right hand and the solid's top face (as the task panel was for some frames after
    Create Sketch's click: 19 x 30 cm, empty)."""
    from fission180 import vr_math, vr_panels

    world = ctx().world
    eye, spot = world.to_room(tuple(EYE)), world.to_room(tuple(_qt_top(-70.0, 30.0)))
    d = vr_math.normalized(vr_math.sub(spot, eye))
    middle = vr_math.add(eye, vr_math.mul(d, 0.6 * vr_math.length(vr_math.sub(spot, eye))))
    J["qu_panel"] = panel = vr_panels.Panel("see-through test", 0.12, 0.12, ctx().room.overlay)
    panel.set_pose((middle, vr_math.between((0.0, 0.0, 1.0), vr_math.mul(d, -1.0))))
    white = QtGui.QColor(255, 255, 255)
    panel.paint(lambda painter, w, _h: painter.fillRect(0, 0, w, 20, white))
    hands().then(6, right=_right_on_design(tuple(_qt_top(-70.0, 30.0))))


qu_clear.done = lambda: hands().done()
qu_clear.done_what = "the laser through a see-through panel onto the top face"


def qu_clear_check():
    laser, hit = ctx().laser, slot("pointer").pointer.hit
    h.check("QU the laser goes through a panel's see-through part to the design behind it",
            laser.claimed is None and hit is not None and abs(hit[2] - QT_H) < 1.0, (laser.claimed, hit))
    hands().then(6, right=_right_on_panel(J["qu_panel"], 0.5, 0.05))


qu_clear_check.done = lambda: hands().done()
qu_clear_check.done_what = "the laser on the panel's painted strip"


def qu_seen_check():
    panels = slot("panels")
    h.check("QU ... and a part of it that is seen takes the laser", ctx().laser.claimed == "panels"
            and panels.hit is not None and panels.hit[0] is J["qu_panel"], (ctx().laser.claimed, panels.hit))
    J.pop("qu_panel").destroy()


def qu_zoomed_in():
    """The desktop's camera, which nobody in the headset sees, zoomed far in: Create Sketch's
    squares took their size from it (0.65 mm in a design never zoomed to fit)."""
    camera = ctx().view.getCameraNode()
    for name in ("height", "heightAngle"):
        field = getattr(camera, name, None)
        if field is not None:
            J["qu_camera"] = (name, float(field.getValue()))
            field.setValue(field.getValue() * 0.001)


def _square_seen():
    """(degrees, room metres) a plane square is across, from the head."""
    p, c = picker(), ctx()
    metres = p.size * c.world.scale * 0.001
    away = math.dist(c.world.to_room(tuple(p.placement.Base)), c.frame.head[0])
    return math.degrees(math.atan2(metres, away)), metres


def _square_fits():
    degrees, metres = _square_seen()
    return 5.0 <= degrees <= 16.0 and 0.03 <= metres <= 0.26


def qu_size_check():
    from fission180 import taskui

    h.check("QU a plane square is a comfortable size in the headset, whatever the desktop's camera shows",
            _square_fits(), _square_seen())
    size = taskui.handle_size_at(ctx().view, V(0, 0, QT_H), lo=0.0)
    h.check("QU ... and so is a drag arrow sized in millimetres", 5.0 <= size <= 200.0, size)
    ctx().world.scale = 0.2
    mark()


qu_size_check.ready = lambda: picker() is not None
qu_size_check.ready_what = "Create Sketch's plane squares (the desktop's camera zoomed far in)"
qu_size_check.done = lambda: _square_fits() or frames_since(120)()
qu_size_check.done_what = "the squares sized again for the world zoomed out to a fifth"


def qu_scaled_check():
    h.check("QU ... also with the world zoomed out to a fifth", _square_fits(), _square_seen())
    ctx().world.scale = 1.0
    name, value = J.pop("qu_camera")
    getattr(ctx().view.getCameraNode(), name).setValue(value)
    mark()


qu_scaled_check.done = lambda: _square_fits() or frames_since(120)()
qu_scaled_check.done_what = "the squares sized again at true size"


def qu_front():
    """A square standing in the air in front of the flat top face: the laser meets it first."""
    p = picker()
    J["qu_target"] = target = p.spot("XZ_Plane", 0.0, 0.0)
    world = ctx().world
    hands().then(6, right=_right_ray(world.to_room(tuple(target + V(60.0, -300.0, 150.0))),
                                     world.to_room(tuple(target))))


qu_front.ready = lambda: picker() is not None
qu_front.ready_what = "Create Sketch's plane squares (one standing over the big cylinder)"
qu_front.done = lambda: hands().done()
qu_front.done_what = "the laser on the XZ square, the top face behind it"


def qu_front_check():
    world, laser = ctx().world, ctx().laser
    end = world.to_design(tuple(o + d * laser.distance for o, d in zip(laser.origin, laser.direction)))
    h.check("QU a square in front of a flat face lights and the laser ends on it, not on the face behind",
            picker().plane_lit() == "XZ_Plane" and (V(*end) - J["qu_target"]).Length < 2.0,
            (picker().plane_lit(), end, J["qu_target"]))
    hands().then(6, right=_right_on_design(tuple(_qt_top(-70.0, 30.0))))


qu_front_check.done = lambda: hands().done()
qu_front_check.done_what = "the laser on the top face beside the squares"


def qu_beside_check():
    hit = slot("pointer").pointer.hit
    h.check("QU ... and beside the squares the flat face has the laser", picker().plane_lit() is None
            and hit is not None and abs(hit[2] - QT_H) < 1.0, (picker().plane_lit(), hit))


def _lean(metres):
    """The head `metres` ahead of where it was; the hands stay (they are held from the anchor)."""
    from fission180 import vr_input

    played = hands()

    def seen(frame):
        head = list(frame.get("head") or (0.0, 1.6, 0.0, 0.0, 0.0, 0.0, 1.0))
        if played.anchor is not None:
            head[:3] = played.anchor
        head[2] -= metres
        return played(dict(frame, head=tuple(head)))

    vr_input.TEST = seen if metres else played


def qu_rest():
    """The laser rests near the outer corner of the XZ square."""
    p = picker()
    J["qu_target"] = p.spot("XZ_Plane", 0.8, 0.8)
    world = ctx().world
    J["qu_hand"] = _right_ray(world.to_room(tuple(J["qu_target"] + V(60.0, -300.0, 150.0))),
                              world.to_room(tuple(J["qu_target"])))
    hands().then(6, right=J["qu_hand"])


qu_rest.ready = lambda: picker() is not None
qu_rest.ready_what = "Create Sketch's plane squares (once more)"
qu_rest.done = lambda: hands().done()
qu_rest.done_what = "the laser at rest on the XZ square"


def qu_lean():
    """The head comes 35 cm nearer (the squares would be sized again), then the trigger."""
    h.check("QU the XZ square is lit under the resting laser", picker().plane_lit() == "XZ_Plane", picker().plane_lit())
    _lean(0.35)
    hands().then(60)
    right_press(J["qu_hand"], "trigger")
    mark()


qu_lean.done = lambda: hands().done() and (h.in_sketch() is not None or frames_since(30)())
qu_lean.done_what = "the trigger on the lit square after the head came nearer: a sketch, or 30 frames"


def qu_lean_check():
    _lean(0.0)
    plane = _plane_name(_sketch_plane())
    h.check("QU a lit square holds still under the laser while the head moves: the click takes it", plane == "XZ",
            (plane, task_name()))


def qu_rim():
    """The laser clicks the flat top face half a millimetre from its rim: FreeCAD selects the edge."""
    far = V(-0.15, 1.0, 0.0)
    far.normalize()
    far = far * (QT_R - 0.45)
    J["t"] += 1.0
    laser_click(_qt_top(far.x, far.y))
    mark()


qu_rim.ready = lambda: picker() is not None
qu_rim.ready_what = "Create Sketch's plane squares (for the rim)"
qu_rim.done = lambda: h.in_sketch() is not None or frames_since(40)()
qu_rim.done_what = "the click beside the rim: a sketch, or 40 frames"


def qu_rim_check():
    plane = _sketch_plane()
    h.check("QU a click on a flat face right beside its rim gives a sketch on the face",
            plane is not None and abs(plane[0].z - QT_H) < 1e-6, (plane, task_name()))


def _qu_ray():
    """The right hand's state: low beside the solid, the laser through its curved side to the
    middle of the XY square (the square is drawn over the solid)."""
    world = ctx().world
    target = picker().spot("XY_Plane", 0.0, 0.0)
    J["qu_target"] = target
    return _right_ray(world.to_room(tuple(target + V(260.0, -260.0, 12.0))), world.to_room(tuple(target)))


def qu_square():
    hands().then(6, right=_qu_ray())


qu_square.ready = lambda: picker() is not None
qu_square.ready_what = "Create Sketch's plane squares (inside the big cylinder)"
qu_square.done = lambda: hands().done()
qu_square.done_what = "the laser from beside the solid on the XY square"


def qu_square_check():
    world, laser = ctx().world, ctx().laser
    end = world.to_design(tuple(o + d * laser.distance for o, d in zip(laser.origin, laser.direction)))
    h.check("QU a plane square under the laser lights up, also where the solid's curved side is in the way",
            picker().plane_lit() == "XY_Plane", picker().plane_lit())
    h.check("QU ... and the drawn laser ends on it", (V(*end) - J["qu_target"]).Length < 2.0, (end, J["qu_target"]))
    mark()
    right_press(_qu_ray(), "trigger")


qu_square_check.done = lambda: hands().done() and (h.in_sketch() is not None or frames_since(30)())
qu_square_check.done_what = "the trigger on the square: a sketch, or 30 frames"


def qu_sketch_check():
    h.check("QU the trigger on it opens a sketch on XY", _plane_name(_sketch_plane()) == "XY"
            and abs(_sketch_plane()[0].z) < 1e-6, (_sketch_plane(), task_name()))
    # a square corner (100 mm sides) with the desktop's camera zoomed far in: its 90 degree mark
    import Part
    import Sketcher

    camera = ctx().view.getCameraNode()
    name = "height" if hasattr(camera, "height") else "heightAngle"
    J["qu_camera"] = (name, float(getattr(camera, name).getValue()))
    getattr(camera, name).setValue(J["qu_camera"][1] * 0.001)
    sketch = h.in_sketch()
    first = sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(100, 0, 0)), False)
    second = sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(0, 100, 0)), False)
    for what in (("Coincident", first, 1, second, 1), ("Horizontal", first), ("Vertical", second)):
        sketch.addConstraint(Sketcher.Constraint(*what))
    App.ActiveDocument.recompute()


def _mark_mm():
    """How far the sketch's right-angle mark reaches (mm), 0 with none drawn."""
    from fission180 import sketch_mode

    marks = sketch_mode.current().right_angles
    points = [p.getValue() for p in marks.coords.point.getValues()] if marks.found else []
    return max([max(abs(c) for c in p) for p in points] or [0.0])


def qu_mark_check():
    h.check("QU a sketch's right-angle mark can be seen in the headset, whatever the desktop's camera shows",
            2.0 <= _mark_mm() <= 40.0, _mark_mm())
    name, value = J.pop("qu_camera")
    getattr(ctx().view.getCameraNode(), name).setValue(value)


def _corner_found():
    from fission180 import sketch_mode

    session = sketch_mode.current()
    return session is not None and bool(session.right_angles.found)


qu_mark_check.ready = _corner_found
qu_mark_check.ready_what = "the square corner's mark"


def qu_broken():
    """One bad number in the pointer (an endless distance): before, every frame after it failed on
    it, so the snap cursor went and the laser went through everything until VR started again."""
    J["qu_said"] = []
    slot("pointer").pointer.depth = float("inf")
    hands().then(8, right=_right_on_design(tuple(_qt_top(-50.0, 40.0))))


def _qu_broken_done():
    J["qu_said"] += h.new_errors()  # (its one line is expected: read in the check)
    return hands().done()


qu_broken.done = _qu_broken_done
qu_broken.done_what = "the laser on the top face after a bad number in the pointer"


def qu_broken_check():
    said = J.pop("qu_said")
    pointer_now = slot("pointer").pointer
    h.check("QU the pointer gets over a bad number by itself: the laser is on the design again",
            pointer_now is not None and pointer_now.hit is not None and len(said) <= 1
            and (V(*pointer_now.hit) - _qt_top(-50.0, 40.0)).Length < 2.0  # (not the hit from before)
            and all("VR pointer" in line for line in said),
            (pointer_now and pointer_now.depth, pointer_now and pointer_now.hit, said))
    if pointer_now is not None and not math.isfinite(pointer_now.depth or 0.0):
        pointer_now.depth = None  # (the later steps run also when this one failed)


# -- QV: CONSTRUCT's arrow and Animation's Manual Explode arrows and callouts, tried with VR's own laser, the
# desktop's camera (which nobody in the headset sees) zoomed far in ---------------------------
def _hand_pixel(point):
    from fission180 import pointer as shared

    return shared.drawn_pixel_mm(ctx().view, point)


def qv_offset():
    from fission180 import construct_ui

    qu_zoomed_in()
    body = App.ActiveDocument.getObject("Body")
    top = [i for i, f in enumerate(body.Tip.Shape.Faces, 1) if abs(f.CenterOfMass.z - QT_H) < 1e-6][0]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, body.Tip.Name, "Face%d" % top)
    J["qv"] = construct_ui.start("OffsetPlane")
    mark()


qv_offset.done = lambda: J["qv"] is not None and J["qv"].handle is not None and frames_since(5)()
qv_offset.done_what = "Offset Plane on the top face, its arrow drawn"


def qv_drag():
    """The trigger on the arrow's middle, pulled 40 mm up, let go."""
    from fission180 import handle_look_core

    panel = J["qv"]
    J["qv_from"] = float(panel.values["distance"])
    foot = panel.handle.base_point()
    spot = foot + panel.handle.direction * (0.5 * handle_look_core.ARROW_PX * _hand_pixel(foot))
    up = panel.handle.direction * 40.0
    hands().then(5, right=_right_on_design(tuple(spot))).then(3, right={"trigger": 1.0})
    for part in (0.25, 0.5, 0.75, 1.0):
        hands().then(4, right=_right_on_design(tuple(spot + up * part)))
    hands().then(4, right={"trigger": 0.0})


qv_drag.done = lambda: hands().done()
qv_drag.done_what = "Offset Plane's arrow dragged with the trigger"


def qv_drag_check():
    moved = float(J["qv"].values["distance"]) - J["qv_from"]
    h.check("QV the laser takes Offset Plane's arrow where the headset draws it: 40 mm up", 30.0 < moved < 50.0, moved)
    J.pop("qv").reject()


def qv_explode():
    from fission180 import animation_panels, components

    doc = App.ActiveDocument
    part = components.new_component(doc, "Lid")
    body = doc.addObject("PartDesign::Body", "LidBody")
    part.addObject(body)
    box = body.newObject("PartDesign::AdditiveBox", "LidBox")
    box.Length = box.Width = box.Height = 40.0
    part.Placement = App.Placement(V(-20, -20, QT_H), App.Rotation())
    doc.recompute()
    J["qv"] = animation_panels.open_manual_explode(doc)
    J["qv"].component_clicked(part)
    mark()


qv_explode.done = lambda: J["qv"] is not None and J["qv"].arrows is not None and frames_since(5)()
qv_explode.done_what = "Manual Explode's arrows on the component"


def qv_explode_check():
    points, centre = J["qv"].arrow_points()
    room = (points["Z+"] - centre).Length * ctx().world.scale * 0.001
    away = math.dist(ctx().world.to_room(tuple(centre)), ctx().frame.head[0])
    degrees = math.degrees(math.atan2(room, away))
    h.check("QV Manual Explode's arrows are a size a hand can hit in the headset", 3.0 <= degrees <= 12.0,
            (degrees, room))
    right_press(_right_on_design(tuple(J["qv"].arrows.dots[[d[0] for d in J["qv"].arrows.dots].index("X+")][1])),
                "trigger")
    mark()


qv_explode_check.done = lambda: hands().done() and (bool(J["qv"].axes) or frames_since(30)())
qv_explode_check.done_what = "the trigger on the +X arrow: its axis taken, or 30 frames"


def qv_axis_check():
    axes = list(J["qv"].axes.values())
    h.check("QV ... and the trigger on one takes its axis", axes == ["X+"], axes)
    J.pop("qv").reject()


def qv_callout():
    """A callout on the component, the desktop's camera still zoomed far in."""
    from fission180 import animation_core, animation_ui, components

    animation_ui.enter_workspace()
    lid = [c for c in components.list_components(App.ActiveDocument) if c.Label == "Lid"][0]
    animation_ui.edit("Create Callout", lambda b: animation_core.record_callout(b, lid.Name, (20, 20, 40), "Lid", 0.0))
    mark()


def _leader():
    """(degrees the first callout's leader is long from the head, its lean from the right (degrees))."""
    from fission180 import animation_view

    c = ctx()
    _id, pin, end = animation_view.drawn_leaders(App.ActiveDocument)[0]
    a, b = (V(*c.world.to_room(tuple(p))) for p in (pin, end))
    away = a - V(*c.frame.head[0])
    right = away.cross(V(0, 1, 0)).normalize()
    along = b - a
    return math.degrees(math.atan2(along.Length, away.Length)), math.degrees(math.atan2(along.y, along.dot(right)))


def _leader_drawn():
    from fission180 import animation_view

    return bool(animation_view.drawn_leaders(App.ActiveDocument)) and frames_since(5)()


qv_callout.done = _leader_drawn
qv_callout.done_what = "the callout and its leader drawn"


def qv_callout_check():
    degrees, lean = _leader()
    h.check("QV a callout's leader is as long in the headset as on the screen: a few degrees", 1.5 <= degrees <= 8.0, degrees)
    h.check("QV ... and points up and to the right as the headset sees it", 15.0 <= lean <= 75.0, lean)
    J["qv_scale"] = ctx().world.scale
    ctx().world.scale = J["qv_scale"] * 0.25  # (the design made four times smaller, as with both grips)
    mark()


def _leader_kept():
    return 1.5 <= _leader()[0] <= 8.0 or frames_since(300)()


qv_callout_check.done = _leader_kept
qv_callout_check.done_what = "the leader drawn again at its size, or 300 frames"


def qv_callout_scaled():
    h.check("QV ... also after the design was made four times smaller", 1.5 <= _leader()[0] <= 8.0, _leader())
    from fission180 import animation_ui

    ctx().world.scale = J.pop("qv_scale")
    App.ActiveDocument.undo()
    animation_ui.leave_workspace()
    name, value = J.pop("qu_camera")
    getattr(ctx().view.getCameraNode(), name).setValue(value)


def qm_end():
    from fission180 import vr_settings

    vr_settings.set_smoothing(J.get("smoothing_was") or "strong")
    ctx().apply_settings()
    hands().then(2, right=dict(active=False))


qm_end.done = lambda: hands().done()
qm_end.done_what = "the right controller put away"


# -- QJ4b: B ends Sketch Dimension; a laser double-click edits the dimension
RIGHT_DOWN = (-math.sin(math.radians(45.0)), 0.0, 0.0, math.cos(math.radians(45.0)))  # laser to the floor


def qj4_esc():
    if waiting("qj4_esc"):
        return
    hands().then(2, right=dict(at=(0.25, -0.3, -0.35), turn=RIGHT_DOWN, active=True, secondary=True))
    hands().then(2, right=dict(secondary=False)).then(1, right=dict(active=False))


qj4_esc.done = lambda: bool(WAITING_FOR.get("qj4_esc")) or (hands().done() and not _tool_running())
qj4_esc.done_what = "B (Esc) ended Sketch Dimension"


def _dimension_text_point():
    """Where the open sketch's 60 mm dimension's value is drawn (the design's mm), or None."""
    from pivy import coin

    from Fission180Tests.gui import vr_scene_steps

    kind = coin.SoType.fromName("SoDatumLabel")
    search = coin.SoSearchAction()
    search.setType(kind)
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(Gui.ActiveDocument.ActiveView.getSceneGraph())
    paths = search.getPaths()
    for i in range(paths.getLength()):
        path = paths[i]
        text = path.getTail().getField("string")
        if text is not None and text.getNum() and "60" in str(text.getValues()[0]):
            return V(*vr_scene_steps.text_centre(path.getTail(), path.copy()))
    return None


def qj4_edit():
    if waiting("qj4_edit") or WAITING_FOR.get("qj4_esc"):
        return
    spot = _dimension_text_point()
    if not h.check("QJ4b the dimension's value is drawn in the 3D view", spot is not None):
        return
    for f in (3.0, 2.0, 1.0, 0.0):
        aim(spot + V(1.0, 0.6, 0.0) * f)
    for _ in range(2):  # two trigger clicks on the same spot, within a double-click's time
        h.press_pace()
        pointer().button("left", True)
        pointer().button("left", False)


qj4_edit.done = lambda: bool(WAITING_FOR.get("qj4_edit") or WAITING_FOR.get("qj4_esc")) or (
    _dimension_box() is not None and _typing_layer_on(_dimension_box()) is keypad())
qj4_edit.done_what = "a laser double-click on the dimension: its box, the number pad on it"


def qj4_edit_type():
    from fission180 import vr_keypad_core as core

    if WAITING_FOR.get("qj4_edit") or WAITING_FOR.get("qj4_esc"):
        return
    press_keys(keypad(), ["6", "0", core.ENTER])


qj4_edit_type.done = lambda: _dimension_box() is None
qj4_edit_type.done_what = "the edited dimension taken (Enter)"


def qj5_closed():
    h.check("QJ5 Finish Sketch closed the sketch", h.in_sketch() is None)


def _task(name):
    return lambda: task_name() == name


def qj_ok_again():
    qj_ok()


qj_ok_again.ready, qj_ok_again.ready_what = qj_ok.ready, qj_ok.ready_what
qj_ok_again.done, qj_ok_again.done_what = qj_ok.done, qj_ok.done_what


STEPS = (
    [qj_setup, qj1_menu, qj1_new, qj1_check]
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qj2_plane]
    + palette_tool("2-Point Rectangle", "sketch", _tool_running, "the rectangle tool running")
    + [qj3_steady, qj3_steady_check, qj3_rectangle, qj3_check]
    + palette_tool("Sketch Dimension", "sketch", _tool_running, "Sketch Dimension running")
    + [qj4_pick, qj4_type, qj4_check, qj4_esc, qj4_edit, qj4_edit_type, qj4_check]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + [qj5_closed]
    + palette_tool("Extrude", "solid", _task("ExtrudePanel"), "Extrude's dialog open")
    + [qj6_profile, qj6_distance, qj6_typed, qj_ok, qj6_check]
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qj6b_face, qj6b_check]
    + palette_tool("Finish Sketch", "sketch", _sketch_closed, "the sketch closed")
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qj6c_plane, qj6c_check]
    + palette_tool("Finish Sketch", "sketch", _sketch_closed, "the sketch closed")
    + palette_tool("Fillet", "solid", _task("FilletPanel"), "Fillet's dialog open")
    + [qj7_edge, qj7_radius, qj_ok_again, qj7_check]
    + [open_y("solid", "change parameters"), qj8_fan, qj8_choose, qj8_edit, qj8_type, qj8_ok, qj8_check]
    + [qj9_menu, qj9_save, qj9_type, qj9_check]
    + [qj10_file, qj10_page, qj10_export, qj10_name, qj10_type, qj10_go, qj10_check]
    + [qj11_menu, qj11_close, qj11_open, qj11_folder, qj11_name, qj11_type, qj11_check]
    + [qm_setup] + [_a_press(k) for k in range(1, 6)] + [qm_after_five, qm_one_menu, qm_closed_on_panel, qm_corner, qm_corner_closed, qm_toggled]
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qm_plane]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + [qs_menu, qs_new]
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qs_plane, qs_plane_check]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qs_plane2, qs_plane2_check]
    + palette_tool("Center Diameter Circle", "sketch", _tool_running, "the circle tool running")
    + [qs_circle, qs_circle_check]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + palette_tool("Extrude", "solid", _task("ExtrudePanel"), "Extrude's dialog open")
    + [qs_distance, qs_ok, qs_extruded]
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qs_square_again, qs_square_check]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qs_top, qs_top_check]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + [qt_design]
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qt_top_face, qt_top_check]
    + palette_tool("Center Diameter Circle", "sketch", _tool_running, "the circle tool running")
    + [qt_circle, qt_circle_check]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qt_again, qt_again_check]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + [qu_clear, qu_clear_check, qu_seen_check, qu_zoomed_in]
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qu_size_check, qu_scaled_check, qu_front, qu_front_check, qu_beside_check, qu_square, qu_square_check, qu_sketch_check, qu_mark_check]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qu_rim, qu_rim_check]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + palette_tool("Create Sketch", "solid", lambda: picker() is not None, "Create Sketch's plane squares")
    + [qu_rest, qu_lean, qu_lean_check]
    + palette_tool("Finish Sketch", "sketch", lambda: h.in_sketch() is None, "the sketch closed")
    + [qu_broken, qu_broken_check]
    + [qv_offset, qv_drag, qv_drag_check, qv_explode, qv_explode_check, qv_axis_check]
    + [qv_callout, qv_callout_check, qv_callout_scaled]
    + [qm_end, qj_end]
)
