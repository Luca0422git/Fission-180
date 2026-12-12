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
            if sum(abs(px[i + k] - middle[k]) for k in range(3)) > 90:
                lines += 1
    h.check("S4 the sketch's lines stand out over Extrude's picked profiles (not a few dots)", lines >= 150,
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
    + [s_done]
)
