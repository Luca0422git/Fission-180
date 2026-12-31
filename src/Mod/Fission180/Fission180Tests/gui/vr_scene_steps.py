# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the design shows in the headset (VR round 2, workstream W1 "Scene"; Luca's notes of
2026-12-12, docs/fission180/vr-feedback/2026-12-12-first-modelling-test.md): steps vr_app_steps
runs while VR shows the 400 x 200 x 100 mm design, in the GUI scenario vr_app (a pretend headset:
the checks that need no picture) and in xr_check.sh's stage 3b (the real module and Monado's
simulated headset: the left eye's pictures are looked at too).

The world is put so that the spot a step looks at is straight ahead of the head, 20-35 cm away,
and the right hand's laser (pretend controllers point straight ahead) goes through it from
behind the head (LASER_M): the eye sees it in the middle of its picture, the laser hits it.

S1 Extrude's arrow (Luca: "no arrows (Move, Extrude)"): a rectangle sketch beside the box, E.
   (pictures) the arrow, painted magenta for the count, is seen in the middle of the eye, at the
   headset's handle size (vr_scene_core.DEG_PER_PX a handle pixel), not 1000 times too small;
   the laser a little past the drawn tip does not light it (it is grabbed as drawn, not at the
   pointer camera's size, ~3 times bigger), on its head it does; trigger down, the hand 1 cm up,
   trigger up: the distance is 10 mm more. Esc.
S2 Create Sketch's plane squares (Luca: "there is no way of selecting the X, Y, or Z plane. They
   exist, I just can't see them"): (pictures) the red and green squares are seen. Esc.
S3 The face under the laser lights up (Luca: "the face under the pointer does not highlight (its
   edges do)"): the laser on the box's top face preselects it; (pictures) the face's pixels round
   the laser's spot are in FreeCAD's preselection colour, and not once the laser has left.
S4 A sketch's lines show (Luca: "Sketches don't show their lines", his picture, in Neon Lights: a
   sketch on the box's top face as scattered dots over Extrude's blue profile): in Neon Lights, a
   sketch of lines on the top face, opened and finished (its areas made), E (its area picked: blue
   over the face); (pictures) seen
   at a slant, the lines stand out from the blue as on the desktop, not as a few dots. Esc, the
   look as it was.
S5 A sketch dimension shows its value (Luca, 2026-12-13, picture vr22-13: "the measurement lines
   that show up does not have a value attached to them. So they just appear like white
   rectangles next to my sketch"): a 200 mm wide rectangle sketch with its width dimension, open,
   the dimension painted magenta, its text bigger than usual (Monado's eyes are 256 pixels; the
   setting is put back); (pictures) seen face on, the value's text is in the gap of the
   dimension line, at the headset's size (a text pixel is a handle pixel,
   vr_scene_core.DEG_PER_PX); seen from behind (the design turned round), it reads the same way
   (not mirrored: FreeCAD decides which way round to draw it from the design's and the camera's
   directions, and VR's camera is in the room); the laser on the value lights the dimension up
   (it can be clicked); two quick trigger clicks there (a double-click; the audit of 2026-12-14:
   VR sent no double-click) open its value box; B (Esc) closes it, the value as it was; with
   Sketch > Equal waiting for its curves and the ≡ menu open, B closes the menu only (the review
   of round 4), B again ends the tool; the desktop's scene is as it was between pictures. The
   sketch closed and deleted.
S6 A is the right mouse button (Luca, 2026-12-13: "I propose the A button to be the right click"):
   the laser on the box's top face, A pressed and let go opens the right-click (marking) menu; B
   opens nothing: its tap is the Esc key (Luca, 2026-12-14; vr_buttons), one Esc.
S7 The left trigger held (no left-hand panel open) is Shift (the audit, item 7): the status display
   says "+ 1:1"; a right trigger click on the box's top face, then one on its front face: both
   selected (a plain click replaces the selection); let go: "1:1" again.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import vr_app_steps as a

LASER_M = 0.4  # the laser's spot is this far from the (pretend) hand
W = {}


def _m():
    from fission180 import vr_math

    return vr_math


def place(p_mm, dist=0.25, tilt=10.0, turn=20.0, laser=False):
    """The design point p_mm (mm) `dist` metres straight ahead of the head, the design turned
    `turn` degrees about the room's up, tilted `tilt` degrees towards the eye; the right hand's
    laser through it (laser=True) or no right hand."""
    import math

    m = _m()
    c = a.ctx()
    head = c.frame.head
    target = m.add(head[0], m.mul(m.forward(head[1]), dist))
    w = c.world
    w.orientation = m.qnormalized(
        m.qmul(m.axis_angle((1.0, 0.0, 0.0), math.radians(tilt)), m.axis_angle((0.0, 1.0, 0.0), math.radians(turn)))
    )
    w.scale = 1.0
    w.position = m.add(w.position, m.sub(target, w.to_room(tuple(p_mm))))
    c.room.grab = m.WorldGrab(w)
    hands = a.hands()
    if laser:
        anchor = hands.anchor
        hands.state[1].update(at=(target[0] - anchor[0], target[1] - anchor[1], target[2] + LASER_M - anchor[2]),
                              active=True, trigger=0.0)
    else:
        hands.state[1]["active"] = False
    return target


def _vec(p):
    return (float(p.x), float(p.y), float(p.z))


# -- pictures ----------------------------------------------------------------------------------------
def picture_steps(name, setup):
    """Steps: setup() (places the world), 15 frames, setup() again (the pretend head sways) and a
    picture asked for, 3 frames, the picture kept as W["pictures"][name] = (w, h, pixels)."""

    def prep():
        setup()
        a.mark()

    prep.__name__ = "%s_prep" % name
    prep.done = a.frames_since(15)
    prep.done_what = "15 frames for %s" % name

    def shoot():
        setup()
        if a.S["pictures"]:
            a.vv().snapshot(os.path.join(h.OUT_DIR, "junk.ppm"))  # (asks for the next picture)
        a.mark()

    shoot.__name__ = "%s_shoot" % name
    shoot.done = a.frames_since(3)
    shoot.done_what = "a picture of %s" % name

    def keep():
        W.setdefault("pictures", {})[name] = None
        if not a.S["pictures"]:
            return
        path = os.path.join(h.OUT_DIR, name + ".ppm")
        ok, message = a.vv().snapshot(path)
        h.check("the left eye's picture is kept (%s)" % name, ok, message)
        if not ok:
            return
        try:
            from PySide import QtGui

            QtGui.QImage(path).save(os.path.join(h.OUT_DIR, name + ".png"))
        except Exception:
            pass
        W["pictures"][name] = a.read_ppm(path)

    keep.__name__ = "%s_keep" % name
    return [prep, shoot, keep]


def pixels_where(picture, test):
    """[(x, y)] of the picture's pixels for which test(r, g, b) is true."""
    w, hgt, px = picture
    found = []
    for y in range(hgt):
        for x in range(w):
            i = (y * w + x) * 3
            if test(px[i], px[i + 1], px[i + 2]):
                found.append((x, y))
    return found


def magenta(r, g, b):
    return r > 110 and b > 110 and g < 0.6 * min(r, b)


def _vr_scene():
    try:
        from fission180 import vr_scene

        return vr_scene
    except ImportError:  # (a build before VR round 2: the checks say what is missing)
        return None


def eye_degrees_per_px():
    """One eye pixel in degrees, as VR measured it (None before it did)."""
    import math

    vr_scene = _vr_scene()
    scene = vr_scene._STATE["scene"] if vr_scene is not None else None
    if scene is None or not scene.measured:
        return None
    return math.degrees(math.atan(scene.tan_per_px))


# -- S1: Extrude's arrow --------------------------------------------------------------------------
def extrude_panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed and p.dragger is not None else None


def s1_extrude():
    from fission180 import commands, sketch_ui

    body = commands.find_body()
    planes = sketch_ui.origin_planes(body)
    sketch = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sketch, 450, 0, 550, 100)
    App.ActiveDocument.recompute()
    W["profile"] = sketch.Name
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(sketch)
    h.press("e")


s1_extrude.done = lambda: extrude_panel() is not None
s1_extrude.done_what = "Extrude's dialog and arrow on the rectangle beside the box"


def vr_pixel_mm(point):
    """The design's mm one handle pixel covers at `point` as VR draws handles (None: unknown)."""
    vr_scene = _vr_scene()
    return vr_scene.pixel_mm(a.ctx().view, point) if vr_scene is not None else None


def drawn_length():
    """How long Extrude's arrow is drawn in VR (mm): its pixels at VR's handle size (the
    desktop's when VR does not say)."""
    from fission180 import handle_look, handle_look_core

    d = extrude_panel().dragger
    per_px = vr_pixel_mm(d.anchor())
    if per_px is None:
        per_px = handle_look.mm_per_px(a.ctx().view, d.anchor())
    return handle_look_core.ARROW_PX * per_px


def look_at_arrow(laser_at=None):
    """The arrow's foot ahead of the eye (no laser), or the laser on the arrow `laser_at` of its
    drawn length from its foot."""
    d = extrude_panel().dragger
    foot = d.anchor()
    if laser_at is None:
        return place(_vec(foot + d.pointing() * (0.5 * drawn_length())), dist=0.25)
    return place(_vec(foot + d.pointing() * (laser_at * drawn_length())), dist=0.25, laser=True)


def s1_magenta():
    """Paint the arrow magenta (a colour nothing else in the room has) to count its pixels."""
    d = extrude_panel().dragger
    material = d.paints[0].material
    W["arrow_colours"] = (tuple(material.diffuseColor[0].getValue()), tuple(material.emissiveColor[0].getValue()))
    material.diffuseColor.setValue(1.0, 0.0, 1.0)
    material.emissiveColor.setValue(0.6, 0.0, 0.6)
    h.check("S1 VR knows how big it draws a handle pixel", vr_pixel_mm(d.anchor()) is not None)


def s1_seen():
    picture = W["pictures"].get("vr-extrude-arrow")
    d = extrude_panel().dragger
    diffuse, emissive = W.pop("arrow_colours")
    d.paints[0].material.diffuseColor.setValue(*diffuse)
    d.paints[0].material.emissiveColor.setValue(*emissive)
    if picture is None:
        return
    w, hgt, _px = picture
    found = pixels_where(picture, magenta)
    h.check("S1 Extrude's arrow is seen in the headset", len(found) >= 3, len(found))
    if not found:
        return
    xs, ys = [p[0] for p in found], [p[1] for p in found]
    middle = (sum(xs) / len(xs), sum(ys) / len(ys))
    h.check("S1 ... where it stands (ahead of the eye, on the rectangle)",
            abs(middle[0] - w / 2.0) < 0.2 * w and abs(middle[1] - hgt / 2.0) < 0.2 * hgt, (middle, w, hgt))
    per_px = eye_degrees_per_px()
    if per_px is not None:
        from fission180 import handle_look_core, vr_scene_core

        want = handle_look_core.ARROW_PX * vr_scene_core.DEG_PER_PX / per_px
        seen = max(max(xs) - min(xs), max(ys) - min(ys)) + 1
        h.check("S1 ... at the headset's handle size (%.1f eye pixels long)" % want,
                0.5 * want - 2.0 <= seen <= 1.6 * want + 3.0, (seen, want))


def s1_past_tip():
    W["d0"] = extrude_panel().dragger.distance()
    look_at_arrow(1.6)
    a.mark()


s1_past_tip.done = a.frames_since(25)
s1_past_tip.done_what = "25 frames with the laser a little past the arrow's drawn tip"


def s1_on_head():
    from fission180 import handle_look_core

    h.check("S1 the laser past the drawn tip does not light the arrow (it is grabbed as drawn)",
            not extrude_panel().dragger._hover)
    look_at_arrow(handle_look_core.HEAD_AIM)


s1_on_head.done = lambda: extrude_panel() is not None and extrude_panel().dragger._hover
s1_on_head.done_what = "Extrude's arrow lit with the laser on its drawn head"


def s1_untouched():
    """Between VR's pictures the desktop's scene is exactly the desktop's (the review of round 2:
    the property vr_scene is built on): no VR group left in a handle, FreeCAD's on-top flag off,
    every handle active and telling Coin of its changes; around a VR pointer event the separators
    above a handle drawn bigger than the desktop's do not cull the pick by their old boxes, and
    are put back afterwards."""
    from pivy import coin

    vr_scene = _vr_scene()
    scene = vr_scene._STATE["scene"]
    view = h.view()
    search = coin.SoSearchAction()
    search.setName(coin.SbName(vr_scene.PIXELS))
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(view.getSceneGraph())
    h.check("S1 desktop untouched: no VR group left in a handle", search.getPaths().getLength() == 0,
            search.getPaths().getLength())
    flag = vr_scene._on_top_flag().value
    h.check("S1 ... FreeCAD's on-top flag off between VR's pictures", flag is None or not flag.value,
            flag and flag.value)
    kits = list(scene.kits) if scene is not None else []
    h.check("S1 ... VR knows the arrow's handles", bool(kits), len(kits))
    h.check("S1 ... every handle active and telling Coin of its changes",
            all(k.active.getValue() and k.kit.isNotifyEnabled() and k.top.isNotifyEnabled()
                and k.inner.isNotifyEnabled() for k in kits),
            [(k.active.getValue(), k.kit.isNotifyEnabled(), k.top.isNotifyEnabled(), k.inner.isNotifyEnabled())
             for k in kits])

    def culling():
        out = []
        for k in kits:
            if k.drawn is None:
                continue
            nodes = [k.full.getNode(i) for i in range(k.full.getLength())] + [k.top]
            out += [n.pickCulling.getValue() for n in nodes if n.isOfType(coin.SoSeparator.getClassTypeId())]
        return out

    before = culling()
    with vr_scene.picking(view):
        during = culling()
    after = culling()
    h.check("S1 ... a VR pointer event: no pick culled by the handles' desktop-sized boxes",
            bool(during) and all(v == coin.SoSeparator.OFF for v in during), during)
    h.check("S1 ... and the desktop's culling put back afterwards", after == before, (before, after))


def s1_shown():
    """A handle switched on (handles3d's dots, a sketch's move arrows) is found at once, not at
    the next search a few seconds later (it would be drawn 1000 times too small until then)."""
    from fission180 import handle_look

    scene = _vr_scene()._STATE["scene"]
    W["found"] = scene.found
    handle_look.shown_changed()
    a.mark()


s1_shown.done = a.frames_since(2)
s1_shown.done_what = "2 frames after a handle was switched on"


def s1_shown_checked():
    scene = _vr_scene()._STATE["scene"]
    h.check("S1 a handle switched on is looked for again at once", scene.found is not W["found"]
            and scene.found[2] > W["found"][2], (W["found"], scene.found))


def s1_drag():
    hands = a.hands()
    at = hands.state[1]["at"]
    hands.then(3, right=dict(trigger=1.0))
    for k in range(1, 6):
        hands.then(2, right=dict(at=(at[0], at[1] + 0.002 * k, at[2])))
    hands.then(4, right=dict(trigger=0.0))


s1_drag.done = lambda: a.hands().done()
s1_drag.done_what = "the trigger held, the hand 1 cm up, let go"


def s1_dragged():
    d = extrude_panel().dragger
    moved = d.distance() - W["d0"]
    h.check("S1 the laser drags the arrow it sees: 1 cm up is 10 mm more", abs(moved - 10.0) < 3.0, moved)
    a.hands().state[1]["active"] = False
    h.press(QtCore.Qt.Key_Escape)


s1_dragged.done = lambda: extrude_panel() is None
s1_dragged.done_what = "Extrude closed"


def s1_clean():
    doc = App.ActiveDocument
    if doc.getObject(W.get("profile", "")) is not None:
        doc.openTransaction("Delete the test's rectangle")
        doc.removeObject(W.pop("profile"))
        doc.recompute()
        doc.commitTransaction()


# -- S2: Create Sketch's plane squares ---------------------------------------------------------------
def picker():
    from fission180 import sketch_ui

    return sketch_ui.PlanePicker.LIVE[-1] if sketch_ui.PlanePicker.LIVE else None


def s2_create_sketch():
    Gui.Selection.clearSelection()
    h.ribbon("Create Sketch")


s2_create_sketch.done = lambda: picker() is not None
s2_create_sketch.done_what = "Create Sketch's plane squares"


def look_at_squares():
    p = picker()
    half = p.size / 2.0
    return place((half, half, half), dist=0.35, tilt=30.0, turn=35.0)


def s2_seen():
    picture = W["pictures"].get("vr-plane-squares")
    h.press(QtCore.Qt.Key_Escape)
    if picture is None:
        return
    red = pixels_where(picture, lambda r, g, b: r > 70 and r > g + 35 and r > b + 35)
    green = pixels_where(picture, lambda r, g, b: g > 70 and g > r + 25 and g > b + 25)
    h.check("S2 Create Sketch's red and green plane squares are seen in the headset",
            len(red) >= 6 and len(green) >= 6, (len(red), len(green)))


s2_seen.done = lambda: picker() is None
s2_seen.done_what = "Create Sketch cancelled"


# -- S3: the face under the laser lights up ---------------------------------------------------------
TOP = (200.0, 100.0, 100.0)  # the middle of the box's top face


def top_lit():
    sel = Gui.Selection.getPreselection()
    if sel is None or not sel.ObjectName:
        return False
    try:
        face = sel.Object.getSubObject(sel.SubElementNames[0])
        box = face.BoundBox
        return face.ShapeType == "Face" and abs(box.ZMin - 100.0) < 1e-6 and abs(box.ZMax - 100.0) < 1e-6
    except Exception:
        return False


def look_at_top(laser=True):
    return place(TOP, dist=0.3, tilt=40.0, turn=0.0, laser=laser)


def s3_aim():
    look_at_top()


s3_aim.done = top_lit
s3_aim.done_what = "the box's top face preselected under the laser"


def highlight_rgb():
    packed = App.ParamGet("User parameter:BaseApp/Preferences/View").GetUnsigned("HighlightColor", 0xE1E114FF)
    return ((packed >> 24) & 255, (packed >> 16) & 255, (packed >> 8) & 255)


def round_the_middle(picture, inner=6, outer=40):
    """The pixels between `inner` and `outer` pixels from the middle that are not the laser's
    (the laser comes from behind the head to the middle) nor the void."""
    from fission180 import vr_look

    w, hgt, px = picture
    try:
        laser = tuple(int(c * 255) for c in vr_look.rgb01(vr_look.current()["laser"]))
    except Exception:
        laser = (64, 168, 245)
    found = []
    for y in range(hgt // 2 - outer, hgt // 2 + outer):
        for x in range(w // 2 - outer, w // 2 + outer):
            if (x - w // 2) ** 2 + (y - hgt // 2) ** 2 < inner * inner:
                continue
            i = (y * w + x) * 3
            rgb = (px[i], px[i + 1], px[i + 2])
            if max(rgb) < 30 or sum(abs(a_ - b_) for a_, b_ in zip(rgb, laser)) < 90:
                continue
            found.append(rgb)
    return found


def s3_seen():
    lit = W["pictures"].get("vr-face-lit")
    h.check("S3 the top face is still preselected under the laser", top_lit())
    look_at_top(laser=False)
    if lit is None:
        return
    W["lit"] = round_the_middle(lit)


s3_seen.done = lambda: not top_lit()
s3_seen.done_what = "the laser gone: nothing preselected"


def s3_compared():
    plain = W["pictures"].get("vr-face-plain")
    lit = W.pop("lit", None)
    if plain is None or lit is None:
        return
    plain = round_the_middle(plain)
    want = highlight_rgb()

    def tint(rgb):
        mean = sum(rgb) / 3.0
        return tuple(c - mean for c in rgb)

    hue = tint(want)
    size = max(sum(c * c for c in hue) ** 0.5, 1e-9)

    def tinted(rgb):
        """The colour leans the way the preselection colour does (lit, it comes out lighter)."""
        t = tint(rgb)
        length = sum(c * c for c in t) ** 0.5
        return length > 25 and sum(a_ * b_ for a_, b_ in zip(t, hue)) / (length * size) > 0.8

    def near(pixels):
        return sum(1 for p in pixels if tinted(p)) / float(max(len(pixels), 1))

    h.check("S3 the face under the laser lights up in the headset (in the preselection colour)",
            len(lit) > 200 and near(lit) > 0.5, (len(lit), round(near(lit), 2), want))
    h.check("S3 ... and not once the laser has left it", near(plain) < 0.1, round(near(plain), 2))


# -- S4: a sketch's lines show over Extrude's picked profiles ---------------------------------------
def top_face_name():
    from fission180 import commands

    tip = commands.find_body().Tip
    for i, face in enumerate(tip.Shape.Faces):
        box = face.BoundBox
        if abs(box.ZMin - 100.0) < 1e-6 and abs(box.ZMax - 100.0) < 1e-6:
            return tip, "Face%d" % (i + 1)
    return None


def s4_sketch():
    import Part

    from fission180 import commands, sketch_ui, theme

    W["look"] = theme.name()
    theme.set_theme("neon")  # (its lines glow: drawn see-through, sorted with the blue)
    sketch = sketch_ui.create_sketch(commands.find_body(), top_face_name())
    for i in range(8):
        y = 15.0 + 24.0 * i
        sketch.addGeometry(Part.LineSegment(App.Vector(20, y, 0), App.Vector(380, y, 0)))
    App.ActiveDocument.recompute()
    W["sketch"] = sketch.Name
    sketch_ui.open_sketch(sketch)


s4_sketch.done = lambda: h.in_sketch() is not None
s4_sketch.done_what = "the sketch on the top face open"


def s4_finish():
    Gui.ActiveDocument.resetEdit()
    App.ActiveDocument.recompute()


s4_finish.done = lambda: h.in_sketch() is None
s4_finish.done_what = "the sketch finished"


def s4_extrude():
    Gui.Selection.clearSelection()
    h.press("e")


s4_extrude.done = lambda: extrude_panel() is not None and bool(extrude_panel().profiles)
s4_extrude.done_what = "Extrude open with the sketch's area picked"


def look_at_sketch():
    return place(TOP, dist=0.35, tilt=45.0, turn=0.0)


def s4_seen():
    picture = W["pictures"].get("vr-sketch-lines")
    a.hands().state[1]["active"] = False
    h.press(QtCore.Qt.Key_Escape)
    if picture is None:
        return
    w, hgt, px = picture
    fill = pixels_where(picture, lambda r, g, b: b > 150 and b > r + 40)
    if len(fill) < 500:
        h.check("S4 Extrude's picked profiles are seen over the face", False, len(fill))
        return
    xs, ys = sorted(p[0] for p in fill), sorted(p[1] for p in fill)
    x0, x1 = xs[len(xs) // 10], xs[-len(xs) // 10]
    y0, y1 = ys[len(ys) // 10], ys[-len(ys) // 10]
    colours = sorted(tuple(px[(y * w + x) * 3:(y * w + x) * 3 + 3]) for x, y in fill)
    middle = colours[len(colours) // 2]
    lines = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            i = (y * w + x) * 3
            # (77 in Neon Lights, whose finished sketches are paler than a part's outlines)
            if sum(abs(px[i + k] - middle[k]) for k in range(3)) > 60:
                lines += 1
    h.check("S4 the sketch's lines stand out over Extrude's picked profiles (not a few dots)", lines >= 600,
            (lines, (x0, x1, y0, y1), middle))


s4_seen.done = lambda: extrude_panel() is None
s4_seen.done_what = "Extrude closed"


def s4_clean():
    from fission180 import theme

    if theme.name() != W.get("look", "dark"):
        theme.set_theme(W.pop("look", "dark"))
    doc = App.ActiveDocument
    if doc.getObject(W.get("sketch", "")) is not None:
        doc.openTransaction("Delete the test's sketch")
        doc.removeObject(W.pop("sketch"))
        doc.recompute()
        doc.commitTransaction()


# -- S5: a sketch dimension's value ---------------------------------------------------------------
DIM_FONT_PX = 96  # the dimension's text in the test (desktop pixels; usually the app's font size):
# its strokes two eye pixels wide in Monado's 256-pixel eyes, so which way round it reads is seen
FONT_PARAM = ("User parameter:BaseApp/Preferences/View", "EditSketcherFontSize")
DIM_WIDTH = 300.0  # the rectangle's width (mm): the dimension's text fits between its ends


def dimension_label():
    """The open sketch's width dimension as FreeCAD draws it (a Gui::SoDatumLabel in the 3D
    view's scene, one per dimension) and its full path from the scene's root, or None."""
    from pivy import coin

    kind = coin.SoType.fromName("SoDatumLabel")
    view = h.view()
    if kind.isBad() or view is None:
        return None
    search = coin.SoSearchAction()
    search.setType(kind)
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(view.getSceneGraph())
    paths = search.getPaths()
    for i in range(paths.getLength()):
        path = paths[i]
        text = path.getTail().getField("string")
        if text is not None and text.getNum() and str(int(DIM_WIDTH)) in str(text.getValues()[0]):
            return path.getTail(), path.copy()
    return None


def text_centre(node, path):
    """Where the label's text is drawn (the design's mm): SoDatumLabel's own sums for a distance
    (getLabelTextCenterDistance), through the path's transforms."""
    from pivy import coin

    points = [tuple(float(c) for c in p.getValue()) for p in node.getField("pnts").getValues()]
    p1, p2 = points[0], points[1]
    kind = node.getField("datumtype").getValue()  # (ANGLE, DISTANCE, DISTANCEX, DISTANCEY, ...)
    if kind == 2:
        d = (1.0 if p2[0] - p1[0] >= 1e-7 else -1.0, 0.0, 0.0)
    elif kind == 3:
        d = (0.0, 1.0 if p2[1] - p1[1] >= 1e-7 else -1.0, 0.0)
    else:
        d = tuple(b - a_ for a_, b in zip(p1, p2))
        size = sum(c * c for c in d) ** 0.5
        d = tuple(c / size for c in d)
    n = (-d[1], d[0], 0.0)
    across = sum((b - a_) * c for a_, b, c in zip(p1, p2, n))
    q1 = tuple(p + across * c for p, c in zip(p1, n))
    middle = tuple((a_ + b) / 2.0 for a_, b in zip(q1, p2))
    length, length2 = node.getField("param1").getValue(), node.getField("param2").getValue()
    local = tuple(m_ + c * length + e * length2 for m_, c, e in zip(middle, n, d))
    action = coin.SoGetMatrixAction(coin.SbViewportRegion(100, 100))
    action.apply(path)
    return tuple(action.getMatrix().multVecMatrix(coin.SbVec3f(*local)).getValue())


def text_picture(node):
    """The label's text as SoDatumLabel draws it (Qt, its font and size: SoDatumLabel::drawImage):
    (width, height in desktop pixels, the QImage)."""
    from PySide import QtCore, QtGui

    font = QtGui.QFont(str(node.getField("name").getValue().getString()), int(node.getField("size").getValue()))
    metrics = QtGui.QFontMetrics(font)
    text = str(node.getField("string").getValues()[0])
    w, hgt = metrics.horizontalAdvance(text), metrics.height()
    image = QtGui.QImage(w, hgt, QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = QtGui.QPainter(image)
    painter.setPen(QtGui.QColor(255, 0, 255))
    painter.setFont(font)
    box = metrics.boundingRect(text)
    painter.drawText(0, metrics.ascent() + box.y(), w, box.height(), QtCore.Qt.AlignLeft, text)
    painter.end()
    return w, hgt, image


def text_pattern(image, width, height):
    """The text's ink (0..255 a pixel, rows from the top) at width x height eye pixels."""
    from PySide import QtCore, QtGui

    small = image.scaled(max(1, int(round(width))), max(1, int(round(height))), QtCore.Qt.IgnoreAspectRatio,
                         QtCore.Qt.SmoothTransformation)
    return [[QtGui.qAlpha(small.pixel(x, y)) for x in range(small.width())] for y in range(small.height())]


def s5_sketch():
    import Sketcher

    from fission180 import commands, sketch_ui

    group = App.ParamGet(FONT_PARAM[0])
    W["font"] = group.GetInt(FONT_PARAM[1], -1) if FONT_PARAM[1] in group.GetInts() else None
    group.SetInt(FONT_PARAM[1], DIM_FONT_PX)
    body = commands.find_body()
    planes = sketch_ui.origin_planes(body)
    sketch = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sketch, 450, -300, 450 + DIM_WIDTH, -200)
    first = sketch.GeometryCount - 4
    index = sketch.addConstraint(Sketcher.Constraint("DistanceX", first, 1, first, 2, DIM_WIDTH))
    sketch.setLabelDistance(index, -40.0)  # (below the rectangle, clear of its lines)
    App.ActiveDocument.recompute()
    W["dim_sketch"] = sketch.Name
    Gui.Selection.clearSelection()
    sketch_ui.open_sketch(sketch)


s5_sketch.done = lambda: h.in_sketch() is not None and dimension_label() is not None
s5_sketch.done_what = "the sketch with its width dimension open"


def s5_paint():
    """The dimension painted magenta (its lines and its text: one colour), where its text is."""
    node, path = dimension_label()
    W["dim_colour"] = tuple(node.getField("textColor").getValue().getValue())
    node.getField("textColor").setValue(1.0, 0.0, 1.0)
    W["dim_at"] = text_centre(node, path)
    w, hgt, W["dim_image"] = text_picture(node)
    W["dim_px"] = (w, hgt)
    W["dim_norm"] = tuple(node.getField("norm").getValue().getValue())
    W["icons"] = icon_places()


def icon_places():
    """[(abPos, translation, telling Coin of its changes)] of the sketch's constraint icons'
    places (Sketcher's SoZoomTranslation nodes), as the desktop has them."""
    from pivy import coin

    kind = coin.SoType.fromName("SoZoomTranslation")
    if kind.isBad():
        return []
    search = coin.SoSearchAction()
    search.setType(kind)
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(h.view().getSceneGraph())
    paths = search.getPaths()
    out = []
    for i in range(paths.getLength()):
        node = paths[i].getTail()
        out.append((tuple(round(v, 6) for v in node.getField("abPos").getValue().getValue()),
                    tuple(round(v, 6) for v in node.getField("translation").getValue().getValue()),
                    node.isNotifyEnabled()))
    return out


def look_at_dimension(back=False):
    """The dimension's text straight ahead, the sketch face on: from its front (the sketch's +Y up)
    or from behind (turned round: +Y up, +X to the left)."""
    if back:
        return place(W["dim_at"], dist=0.25, tilt=-90.0, turn=180.0)
    return place(W["dim_at"], dist=0.25, tilt=90.0, turn=0.0)


def look_at_origin():
    """The open sketch's origin straight ahead, half a metre away, the sketch face on."""
    return place((0.0, 0.0, 0.0), dist=0.5, tilt=90.0, turn=0.0)


def s5_axes_seen():
    """The sketch's two axis lines: until 2026-12-23 they had no ends in VR (nothing was drawn, or
    a line to anywhere)."""
    from fission180 import sketch_mode, vr_grid

    grid, session = vr_grid._STATE["root"], vr_grid._STATE["session"]
    near = vr_grid._grid_in(sketch_mode.edit_root(session.view, {})) if session is not None else None
    h.check("S5 the grid drawn for VR is found among what is edited, without a walk through all of the design",
            grid is not None and near is not None and int(grid.this) == int(near.this), (grid, near))
    picture = W["pictures"].get("vr-sketch-axes")
    if picture is None:
        return
    red = pixels_where(picture, lambda r, g, b: r > 90 and g < 0.6 * r and b < 0.6 * r)
    green = pixels_where(picture, lambda r, g, b: g > 80 and r < 0.75 * g and b < 0.75 * g)
    # along the line, not in one row of pixels: Monado's pretend head sways, and a line that is a
    # degree off level goes over several rows (39 to 63 pixels in the fullest one, 217 in all)
    level, upright = along(red), along([(y, x) for x, y in green])
    h.check("S5 the sketch's axis lines are seen through its origin: X red and level, Y green and upright",
            min(level, upright) >= 100, ((level, upright), len(red), len(green)))


def along(spots, band=8):
    """How many columns a level line of these pixels covers, all of it within `band` rows."""
    rows = {}
    for x, y in spots:
        rows.setdefault(y, set()).add(x)
    return max((len(set().union(*(rows.get(y + k, set()) for k in range(band)))) for y in rows), default=0)


def dimension_text(picture):
    """What the eye's picture shows of the magenta dimension: where its line runs, the pixels
    of its text (in the gap of its line, off the line's own rows) and the patch of the picture
    round the text (magenta-ness, for comparing two pictures)."""
    w, hgt, px = picture
    found = pixels_where(picture, magenta)
    facts = {"magenta": len(found)}
    per_px = eye_degrees_per_px()
    if len(found) < 10 or per_px is None:
        return facts
    from fission180 import vr_scene_core

    want_w, want_h = (s * vr_scene_core.DEG_PER_PX / per_px for s in W["dim_px"])
    xs = [p[0] for p in found]
    x_mid = (min(xs) + max(xs)) / 2.0
    half = (max(xs) - min(xs)) / 2.0
    beside = sorted(y for x, y in found if want_w / 2.0 + 3.0 <= abs(x - x_mid) <= half - 4.0)
    rows = beside or sorted(p[1] for p in found)
    y_line = rows[len(rows) // 2]
    text = [(x, y) for x, y in found
            if abs(x - x_mid) <= want_w / 2.0 and 2 <= abs(y - y_line) <= want_h / 2.0 + 2.0]
    inside = [y for x, y in found if abs(x - x_mid) <= want_w / 2.0]
    facts.update(x_mid=x_mid, y_line=y_line, text=len(text), want=(round(want_w, 1), round(want_h, 1)),
                 rows=(max(inside) - min(inside) + 1) if inside else 0)
    rx, ry = int(want_w * 0.55) + 3, int(want_h * 0.6) + 3  # (the text a little bigger fits too)
    patch = []
    for y in range(int(y_line) - ry, int(y_line) + ry + 1):
        row = []
        for x in range(int(x_mid) - rx, int(x_mid) + rx + 1):
            if 0 <= x < w and 0 <= y < hgt:
                i = (y * w + x) * 3
                row.append(max(0, min(px[i], px[i + 2]) - px[i + 1]))
            else:
                row.append(0)
        patch.append(row)
    facts["patch"] = patch
    return facts


def match(patch, pattern):
    """How well the pattern matches the patch at its best place in it (1: the same shape)."""
    ph, pw = len(pattern), len(pattern[0])
    flat = [v for row in pattern for v in row]
    mean = sum(flat) / float(len(flat))
    pat = [[v - mean for v in row] for row in pattern]
    pat_norm = sum(v * v for row in pat for v in row) ** 0.5
    best = 0.0
    for top in range(0, len(patch) - ph + 1):
        for left in range(0, len(patch[0]) - pw + 1):
            window = [patch[top + y][left:left + pw] for y in range(ph)]
            wmean = sum(v for row in window for v in row) / float(ph * pw)
            num = norm = 0.0
            for y in range(ph):
                for x in range(pw):
                    d = window[y][x] - wmean
                    num += d * pat[y][x]
                    norm += d * d
            if norm > 0 and pat_norm > 0:
                best = max(best, num / (norm ** 0.5 * pat_norm))
    return best


def reads(facts):
    """(how well the picture's text matches the value as it reads, ... as its mirror image), the
    best over a few sizes round the one wanted (the size is checked on its own)."""
    want_w, want_h = facts["want"]
    ok = mirrored = 0.0
    for size in (0.85, 1.0, 1.1):
        pattern = text_pattern(W["dim_image"], want_w * size, want_h * size)
        ok = max(ok, match(facts["patch"], pattern))
        mirrored = max(mirrored, match(facts["patch"], [row[::-1] for row in pattern]))
    return ok, mirrored


def edge_icon(picture, x_mid, y_line):
    """The rectangle's bottom edge (blue) above the dimension and its horizontal-constraint icon
    (light green) near the edge's middle: (the edge's row, how far above it the icon's pixels
    are on average, how many), in eye pixels; None when the edge is not seen."""
    w, hgt, px = picture

    def rgb(x, y):
        i = (y * w + x) * 3
        return px[i], px[i + 1], px[i + 2]

    def blue(c):
        return c[2] > 120 and c[2] > c[0] + 40

    def green(c):
        return c[1] > 120 and c[1] > c[0] + 30 and c[1] > c[2] + 10

    xs = range(max(0, int(x_mid) - 30), min(w, int(x_mid) + 31))
    rows = [(sum(1 for x in xs if blue(rgb(x, y))), y) for y in range(max(0, y_line - 30), y_line - 2)]
    count, y_edge = max(rows) if rows else (0, None)
    if count < 10:
        return None
    icon = [y for y in range(max(0, y_edge - 14), min(hgt, y_edge + 4))
            for x in range(max(0, int(x_mid) - 20), min(w, int(x_mid) + 21)) if green(rgb(x, y))]
    if not icon:
        return y_edge, None, 0
    return y_edge, y_edge - sum(icon) / float(len(icon)), len(icon)


def s5_seen():
    from fission180 import vr_scene_core

    front = W["pictures"].get("vr-dimension-front")
    back = W["pictures"].get("vr-dimension-back")
    if front is None:
        return
    f = dimension_text(front)
    detail = {k: v for k, v in f.items() if k != "patch"}
    h.check("S5 the sketch's dimension is seen in the headset", f["magenta"] >= 10, detail)
    if "text" not in f:
        return
    h.check("S5 ... with its value: the text's pixels in the gap of its line", f["text"] >= 12, detail)
    want_h = f["want"][1]
    h.check("S5 ... at the headset's text size (a text pixel is %.2f degrees: %.1f eye pixels high)"
            % (vr_scene_core.DEG_PER_PX, want_h), 0.4 * want_h <= f["rows"] <= 1.3 * want_h + 2.0, detail)
    icon = edge_icon(front, f["x_mid"], f["y_line"])
    h.check("S5 the bottom edge's constraint icon is drawn beside its line, inside the rectangle (as on the "
            "desktop), not on it", icon is not None and icon[1] is not None and icon[1] >= 2.0, icon)
    ok, mirrored = reads(f)
    h.check("S5 ... the right way round (as the value reads, not its mirror image)", ok > mirrored + 0.05,
            (round(ok, 2), round(mirrored, 2)))
    if back is None:
        return
    b = dimension_text(back)
    detail_b = {k: v for k, v in b.items() if k != "patch"}
    if "patch" not in b or b["text"] < 12:
        h.check("S5 seen from behind, the dimension's value is seen too", False, detail_b)
        return
    ok, mirrored = reads(b)
    h.check("S5 seen from behind (turned round), the value reads the right way round, not mirrored",
            ok > mirrored + 0.05, (round(ok, 2), round(mirrored, 2), detail_b))


def dimension_lit():
    """The open sketch's dimension preselected (under the laser, as under the mouse)."""
    sel = Gui.Selection.getPreselection()
    try:
        return sel is not None and sel.ObjectName == W.get("dim_sketch") and any(
            name.startswith("Constraint") for name in sel.SubElementNames)
    except Exception:
        return False


def s5_aim():
    """The laser on the value's text (in the gap of the dimension line: only the text is there):
    it lights the dimension up, so it can be clicked (double-clicked to change it)."""
    a.hands().state[1]["active"] = False
    place(W["dim_at"], dist=0.25, tilt=90.0, turn=0.0, laser=True)


s5_aim.done = dimension_lit
s5_aim.done_what = "the dimension lit with the laser on its value"
# (a laser held on an open sketch never lets the app settle: VR sends its move again every
# vr_pointer.REFRESH_S and the sketch answers each with a short timer)
s5_aim.while_busy = True


def s5_aimed():
    h.check("S5 the laser on the value lights the dimension (it can be clicked)", dimension_lit(),
            Gui.Selection.getPreselection().SubElementNames if Gui.Selection.getPreselection() else None)
    a.hands().state[1]["active"] = False


s5_aimed.while_busy = True  # (the laser is still on the sketch until this step takes it away)


def dimension_box():
    """The open sketch's in-place dimension value box (sketch_mode.DimensionEditor), or None."""
    from fission180 import sketch_mode

    session = sketch_mode.current()
    return session.editor if session is not None else None


def s5_double_aim():
    W["dim_value"] = App.ActiveDocument.getObject(W["dim_sketch"]).Constraints[-1].Value
    place(W["dim_at"], dist=0.25, tilt=90.0, turn=0.0, laser=True)


s5_double_aim.done = dimension_lit
s5_double_aim.done_what = "the dimension lit with the laser on its value"
s5_double_aim.while_busy = True


def s5_double():
    """Two quick trigger clicks on the value: a double-click (2 frames each: 4 / 72 s of the
    pretend headset's time between the presses, well within Qt's double-click time at any
    frame rate: vr_drive gives its frames that time, also from Monado)."""
    a.hands().then(2, right={"trigger": 1.0}).then(2, right={"trigger": 0.0}) \
        .then(2, right={"trigger": 1.0}).then(3, right={"trigger": 0.0})


s5_double.done = lambda: a.hands().done() and dimension_box() is not None
s5_double.done_what = "the dimension's value box open after a double trigger click on its value"
s5_double.while_busy = True


def press_b():
    a.hands().then(2, right={"secondary": True}).then(3, right={"secondary": False})


def s5_b_box():
    h.check("S5 a double trigger click on the value opens its value box", dimension_box() is not None)
    press_b()


s5_b_box.done = lambda: a.hands().done() and dimension_box() is None
s5_b_box.done_what = "B (Esc) closed the dimension's value box"
s5_b_box.while_busy = True


def equal_waiting():
    from fission180 import sketch_constrain_tools, sketch_mode

    session = sketch_mode.current()
    tool = session.tool if session is not None else None
    return isinstance(tool, sketch_constrain_tools.Equal) and bool(tool.active)


def s5_equal():
    value = App.ActiveDocument.getObject(W["dim_sketch"]).Constraints[-1].Value
    h.check("S5 ... the dimension keeps its value (Esc keeps the measured one)",
            abs(value - W["dim_value"]) < 1e-9, (value, W["dim_value"]))
    Gui.Selection.clearSelection()
    Gui.runCommand("Fission180_SketchEqual")


s5_equal.done = equal_waiting
s5_equal.done_what = "Sketch > Equal waiting for its curves"
s5_equal.while_busy = True


def s5_menu():
    """The review of round 4: B with one of VR's own menus open only closes the menu, as Esc on
    the desktop (it sent Esc to the 3D view: the tool running was cancelled)."""
    a.press("menu", 4)  # (a tap of ≡)


s5_menu.done = lambda: a.hands().done() and a.ctx().open_panel == "menu"
s5_menu.done_what = "the ≡ menu open"
s5_menu.while_busy = True


def s5_b_menu():
    h.check("S5 the ≡ menu open with Sketch > Equal waiting", a.ctx().open_panel == "menu" and equal_waiting(),
            (a.ctx().open_panel, equal_waiting()))
    press_b()


s5_b_menu.done = lambda: a.hands().done()
s5_b_menu.done_what = "B pressed and let go with the ≡ menu open"
s5_b_menu.while_busy = True


def s5_b_tool():
    h.check("S5 B with the ≡ menu open closes the menu", a.ctx().open_panel.name is None, a.ctx().open_panel)
    h.check("S5 ... and only the menu: Sketch > Equal still waits for its curves", equal_waiting())
    press_b()


s5_b_tool.done = lambda: a.hands().done() and not equal_waiting()
s5_b_tool.done_what = "B (Esc) ended Sketch > Equal"
s5_b_tool.while_busy = True


def s5_b_checked():
    h.check("S5 B ends a constraint tool waiting for its curves", not equal_waiting())
    h.check("S5 ... and the sketch stays open", h.in_sketch() is not None)
    a.hands().state[1]["active"] = False


s5_b_checked.while_busy = True  # (the laser is still on the sketch until this step takes it away)


def desktop_picture(path):
    """The desktop's 3D view of the sketch from above, kept beside the eye's pictures (what VR
    should show)."""
    from pivy import coin

    try:
        view = h.view()
        view.getCameraNode().orientation.setValue(coin.SbRotation())  # (looking down at the sketch)
        view.fitAll()
        view.saveImage(path, 800, 600, "Current")
    except Exception as exc:
        h.note("picture", "the desktop's picture of the dimension: %s" % exc)


def s5_untouched():
    """Between VR's pictures the desktop's dimension and constraint icons are as FreeCAD left them
    (the sketch normal, the icons' places, telling Coin of their changes); VR's own node is not
    in the desktop's scene."""
    found = dimension_label()
    h.check("S5 desktop untouched: the dimension is still there", found is not None)
    if found is None:
        return
    node = found[0]
    norm = tuple(node.getField("norm").getValue().getValue())
    h.check("S5 ... its sketch normal as FreeCAD set it, telling Coin of its changes",
            all(abs(p - q) < 1e-6 for p, q in zip(norm, W["dim_norm"])) and node.isNotifyEnabled(),
            (norm, W["dim_norm"], node.isNotifyEnabled()))
    icons = icon_places()
    h.check("S5 ... the constraint icons' places as FreeCAD set them, telling Coin of their changes",
            bool(icons) and icons == W["icons"] and all(i[2] for i in icons), (icons, W["icons"]))
    vr_scene = _vr_scene()
    name = getattr(vr_scene, "LABELS", None)
    if name:
        from pivy import coin

        search = coin.SoSearchAction()
        search.setName(coin.SbName(name))
        search.setInterest(coin.SoSearchAction.ALL)
        search.setSearchingAll(True)
        search.apply(h.view().getSceneGraph())
        h.check("S5 ... no VR node in the desktop's scene", search.getPaths().getLength() == 0)
    desktop_picture(os.path.join(h.OUT_DIR, "desktop-dimension.png"))
    node.getField("textColor").setValue(*W.pop("dim_colour"))
    Gui.ActiveDocument.resetEdit()


s5_untouched.done = lambda: h.in_sketch() is None
s5_untouched.done_what = "the sketch closed"


def s5_clean():
    group = App.ParamGet(FONT_PARAM[0])
    font = W.pop("font", None)
    if font is None:
        group.RemInt(FONT_PARAM[1])
    else:
        group.SetInt(FONT_PARAM[1], font)
    doc = App.ActiveDocument
    if doc.getObject(W.get("dim_sketch", "")) is not None:
        doc.openTransaction("Delete the test's sketch")
        doc.removeObject(W.pop("dim_sketch"))
        doc.recompute()
        doc.commitTransaction()


def popup():
    from PySide import QtWidgets

    return QtWidgets.QApplication.activePopupWidget()


def s6_aim():
    """Luca, 2026-12-13: "I propose the A button to be the right click"."""
    h.check("S6 no menu open", popup() is None, popup())
    look_at_top()


s6_aim.done = top_lit
s6_aim.done_what = "the box's top face preselected under the laser"


def s6_a():
    a.hands().then(3, right={"primary": True}).then(3, right={"primary": False})


s6_a.done = lambda: a.hands().done() and popup() is not None
s6_a.done_what = "A pressed and let go on the design: a menu open"


def s6_menu():
    menu = popup()
    h.check("S6 A on the design is the right mouse button: the right-click (marking) menu opens",
            menu is not None and menu.objectName() == "Fission180MarkingMenu", menu and menu.objectName())
    if menu is not None:
        menu.close()


s6_menu.done = lambda: popup() is None
s6_menu.done_what = "the menu closed"


def s6_b():
    W["taps"] = _buttons().taps if _buttons() is not None else None
    a.hands().then(3, right={"secondary": True}).then(6, right={"secondary": False})


s6_b.done = lambda: a.hands().done()
s6_b.done_what = "B pressed and let go on the design"


def _buttons():
    for slot in a.ctx().slots:
        if slot.name == "buttons":
            return slot.layer
    return None


def s6_b_checked():
    h.check("S6 B on the design opens nothing (A is the right click now)", popup() is None, popup())
    buttons = _buttons()
    h.check("S6 ... its tap is one Esc", buttons is not None and W.get("taps") is not None
            and buttons.taps == W["taps"] + 1, (W.get("taps"), buttons and buttons.taps))
    look_at_top(laser=False)


FRONT = (200.0, 0.0, 50.0)  # the middle of the box's front face


def face_lit(axis, at):
    """A flat face at `at` along axis (0 x, 1 y, 2 z) preselected under the laser."""
    sel = Gui.Selection.getPreselection()
    if sel is None or not sel.ObjectName:
        return False
    return flat_face((sel.Object, sel.SubElementNames[0]), axis, at)


def flat_face(obj_sub, axis, at):
    try:
        face = obj_sub[0].getSubObject(obj_sub[1])
        box = face.BoundBox
        span = ((box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax))[axis]
        return face.ShapeType == "Face" and abs(span[0] - at) < 1e-6 and abs(span[1] - at) < 1e-6
    except Exception:
        return False


def selected_faces():
    return [(o.Object, sub) for o in Gui.Selection.getSelectionEx("", 0) for sub in o.SubElementNames]


def top_and_front_selected():
    faces = selected_faces()
    return len(faces) == 2 and any(flat_face(f, 2, 100.0) for f in faces) and any(flat_face(f, 1, 0.0) for f in faces)


def s7_aim():
    """The audit of 2026-12-14, item 7: no Shift in VR, so no multi-select outside a tool."""
    Gui.Selection.clearSelection()
    look_at_top()


s7_aim.done = top_lit
s7_aim.done_what = "the box's top face preselected under the laser"


def s7_top():
    """The left trigger pulled with no panel open and held; the right trigger clicks the top."""
    h.check("S7 no left-hand panel open", a.ctx().open_panel.name is None, a.ctx().open_panel)
    a.hands().then(3, left={"at": a.LEFT, "trigger": 1.0}) \
        .then(2, right={"trigger": 1.0}).then(3, right={"trigger": 0.0})


s7_top.done = lambda: a.hands().done() and any(flat_face(f, 2, 100.0) for f in selected_faces())
s7_top.done_what = "the top face selected with the left trigger held"


def s7_front():
    h.check("S7 the left trigger held is Shift", a.ctx().shift)
    h.check("S7 ... the status display says so", a.ctx().room.label_text() == "+ 1:1", a.ctx().room.label_text())
    place(FRONT, dist=0.3, tilt=0.0, turn=0.0, laser=True)


s7_front.done = lambda: face_lit(1, 0.0)
s7_front.done_what = "the box's front face preselected under the laser"


def s7_click_front():
    a.hands().then(2, right={"trigger": 1.0}).then(3, right={"trigger": 0.0})


s7_click_front.done = lambda: a.hands().done() and any(flat_face(f, 1, 0.0) for f in selected_faces())
s7_click_front.done_what = "the front face selected with the left trigger held"


def s7_let_go():
    h.check("S7 the left trigger held + two right trigger clicks select both faces", top_and_front_selected(),
            [(o.Name, sub) for o, sub in selected_faces()])
    a.hands().then(3, left={"trigger": 0.0})


s7_let_go.done = lambda: a.hands().done()
s7_let_go.done_what = "the left trigger let go"


def s7_checked():
    h.check("S7 let go: no Shift", not a.ctx().shift)
    h.check("S7 ... the status display says 1:1 again", a.ctx().room.label_text() == "1:1", a.ctx().room.label_text())
    Gui.Selection.clearSelection()


def s_done():
    a.hands().state[1]["active"] = False
    a.ctx().reset_world()


STEPS = (
    [s1_extrude, s1_magenta] + picture_steps("vr-extrude-arrow", look_at_arrow)
    + [s1_seen, s1_past_tip, s1_on_head, s1_untouched, s1_shown, s1_shown_checked, s1_drag, s1_dragged, s1_clean]
    + [s2_create_sketch] + picture_steps("vr-plane-squares", look_at_squares) + [s2_seen]
    + [s3_aim] + picture_steps("vr-face-lit", look_at_top) + [s3_seen]
    + picture_steps("vr-face-plain", lambda: look_at_top(laser=False)) + [s3_compared]
    + [s4_sketch, s4_finish, s4_extrude] + picture_steps("vr-sketch-lines", look_at_sketch) + [s4_seen, s4_clean]
    + [s5_sketch, s5_paint] + picture_steps("vr-sketch-axes", look_at_origin) + [s5_axes_seen]
    + picture_steps("vr-dimension-front", look_at_dimension)
    + picture_steps("vr-dimension-back", lambda: look_at_dimension(back=True))
    + [s5_seen, s5_aim, s5_aimed, s5_double_aim, s5_double, s5_b_box, s5_equal, s5_menu, s5_b_menu, s5_b_tool, s5_b_checked]
    + [s5_untouched, s5_clean]
    + [s6_aim, s6_a, s6_menu, s6_b, s6_b_checked]
    + [s7_aim, s7_top, s7_front, s7_click_front, s7_let_go, s7_checked]
    + [s_done]
)
