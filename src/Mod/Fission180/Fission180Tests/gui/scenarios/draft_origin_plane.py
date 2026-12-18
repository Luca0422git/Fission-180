# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft about an origin plane (Luca, 2026-12-17, with two screenshots: "If I select the XY
plane instead of a face that is perpendicular to what I'm drafting, it refuses to draft"). In
Fusion any plane is the fixed plane; the faces turn about the line where they meet it,
extended when the plane does not reach them.

The part of the screenshots: a D-shaped base (half a disc, radius 20, 3 thick, built by the
golden builder) and a 60 tall prism standing on it, its tip on the base's rim. Then only real
input:

  MODIFY > Draft, click the XY square (under the base), click the prism's 3 sides (the front
  and right ones in the iso view, the left one from the rear): no red text, OK not greyed, the
  preview is the part with the sides turned 1 deg about where they meet z = 0 (the tip leaves
  the rim: OpenCASCADE's draft of the whole part cannot add the edge that needs, Fission 180's
  own draft does: before the fix "The faces cannot be tilted this far", OK greyed); the angle
  handle turns about that line, at z = 0. 1.5 typed: the live picture at once, on the exact
  solid; 1.8 typed (past the steepest angle, 1.686: the prism's top closes up): held at 1.6,
  said in the note, no red text, OK not greyed; 1 again. OK: the step in the timeline, the
  volume worked out by hand. Edited from the timeline: it opens on the XY plane and the 3 sides; Cancel.
  Ctrl+Z: the part as it was.
  Draft again with the base's top face as the pull direction (the screenshot that worked):
  about the prism's bottom edges, FreeCAD's own Draft, the volume by hand. Esc.

By hand (the triangle: area 18, inradius r = 36 / (6 + 2 sqrt 45)): at height z each side lies
(z - hinge) tan 1 inside, the triangle shrinks about its incentre:
  V = 600 pi + 18 * integral from 3 to 63 of (1 - (z - hinge) tan1 / r)^2 dz
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import draft_perf_parts as parts
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import limit_race_steps as r
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
S = {}
R, T, H = 20.0, 3.0, 60.0
TRIANGLE = [[-3, 14], [3, 14], [0, 20]]
STEPS = [
    {
        "op": "sketch",
        "id": "s1",
        "plane": "XY",
        "geometry": [{"segments": [{"arc": [0, 0, R, 0, 180]}, {"line": [-R, 0, R, 0]}]}],
    },
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": T},
    {"op": "sketch", "id": "s2", "plane": "XY", "offset": T, "geometry": [{"polyline": TRIANGLE}]},
    {"op": "extrude", "id": "e2", "profile": "s2", "distance": H},
]
FRONT = V(0, 14, 33)  # on the prism's front side (y = 14)
RIGHT = V(1.5, 17, 33)  # on its right side
LEFT = V(-1.5, 17, 33)  # on its left side (seen from the rear)
BASE_TOP = V(12, 6, 3)  # on the base's top, away from the prism
BASE = math.pi * R * R / 2 * T
INRADIUS = 36.0 / (6 + 2 * math.sqrt(45))


def drafted(hinge, angle=1.0):
    """The part with the prism's sides turned by `angle` about the height `hinge`."""
    a = math.tan(math.radians(angle)) / INRADIUS

    def f(z):
        return -((1 - a * (z - hinge)) ** 3) / (3 * a)

    return BASE + 18.0 * (f(T + H) - f(T))


PART = BASE + 18.0 * H
ABOUT_XY = drafted(0.0)  # 2426.8587
ABOUT_TOP = drafted(T)  # 2469.7724


def panel():
    return sd.draft_panel()


def body_plane(role):
    body = h.body()
    for o in body.Origin.OriginFeatures if body is not None else []:
        if o.Role == role:
            return o
    return None


def previewed():
    p = panel()
    return p is not None and p.target is not None and not p._timer.isActive()


# -- the part ------------------------------------------------------------------------------------
def build():
    Gui.activateWorkbench("Fission180Workbench")
    for name in list(App.listDocuments()):
        try:
            App.closeDocument(name)
        except Exception:
            pass
    doc = App.newDocument("DraftOriginPlane")
    S["b"] = parts.build(doc, STEPS)
    h.fit()


def built():
    h.check("the part: base and prism", sd.close(h.solid_volume(), PART), h.solid_volume())


# -- Draft about the XY plane ----------------------------------------------------------------------
def draft_start():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    sd.modify_menu("Draft")


draft_start.done = lambda: panel() is not None
draft_start.done_what = "the Draft dialog is open"


def pick_xy():
    p = panel()
    h.check("the dialog waits for the pull direction", p is not None and p.active == "plane")
    pl.click_square("XY_Plane")


def front():
    p = panel()
    h.check(
        "the XY plane (the body's own) is the pull direction",
        p is not None and p.plane_ref is not None and p.plane_ref[0] is body_plane("XY_Plane"),
        p and p.plane_ref,
    )
    h.check(
        "the box names it",
        p is not None and "XY" in p.plane_box.button.text(),
        p and p.plane_box.button.text(),
    )
    h.check("the Faces box takes the clicks now", p is not None and p.active == "faces")
    h.fit()
    h.click(FRONT)


def right():
    h.fit()
    h.click(RIGHT)


def left():
    h.view().viewRear()
    h.fit(iso=False)
    h.click(LEFT)


left.done = previewed
left.done_what = "the Draft preview is built"


def xy_preview():
    from fission180 import drafting

    p = panel()
    if not h.check("the Draft dialog", p is not None):
        return
    h.check("the prism's 3 sides picked", len(p.names()) == 3, p.names())
    h.check("no red text", not p.error and r.red(p) == "", (p.error, r.red(p)))
    h.check("OK is not greyed", r.ok_enabled())
    h.check(
        "Fission 180's own draft makes it (OpenCASCADE's draft of the whole part cannot)",
        drafting.is_own(p.target),
        p.target and p.target.TypeId,
    )
    v = h.solid_volume()
    h.check("the sides turned 1 deg about z = 0", sd.close(v, ABOUT_XY), (v, ABOUT_XY))
    h.check("a valid solid", p.target.Shape.isValid())
    frame = drafting.handle_frame(p.base.Shape, p.plane_ref, p.names(), p.options)
    h.check("the angle handle is there", p.handle is not None)
    h.check(
        "it turns about the side's line at z = 0",
        frame is not None and abs(frame[0].z) < 1e-9 and abs(frame[1].z) < 1e-9,
        frame,
    )
    h.shot("1-xy-plane")


def watch_live(p):
    """Keep what the live picture shows each time it shows an angle (draft_ui calls
    live_shown() right after drawing it). The step looks at what was shown, not at what is on
    the screen when it looks: under load the 0.2 s rest after the last key can pass while the
    typed keys are still being handled, and the exact solid then replaces the picture before
    the step looks (--stress, 2026-12-18: 2 runs of 2 failed "the live picture shows"; the
    picture had shown 1.0 and 1.5 while the keys were typed, and the exact preview at 1.5 had
    run inside the same event handling and taken it away, as it must)."""
    seen = []
    original = p.live_shown

    def shown(angle):
        try:
            pic = p._live.pictures[0]
            faces, lines = pic.points_at(angle, None)
            seen.append((float(angle), faces + lines, pic.placement))
        except Exception as exc:  # (a test's recorder never stops the dialog)
            seen.append((None, str(exc), None))
        return original(angle)

    p.live_shown = shown
    return seen, lambda: setattr(p, "live_shown", original)


def picture_on_solid(label, seen, want):
    """The live picture showed `want` at once, and every point of it lies on the exact drafted
    solid at that angle (as draft_live checks it): the picture turns the sides about the same
    line, at z = 0."""
    import Part

    from fission180 import drafting

    p = panel()
    shown = [x for x in seen if x[0] is not None and abs(x[0] - want) < 1e-9]
    errors = [x[1] for x in seen if x[0] is None]
    h.check(
        "%s: the live picture showed it at once" % label,
        shown and not errors,
        (seen and [x[0] for x in seen], errors),
    )
    if not shown or p is None:
        return
    angle, points, placement = shown[-1]
    options = dict(p._spec_options())
    options["angle"] = angle
    exact = drafting.draft_shape(
        p.base.Shape, list(p.names()), drafting.build_spec(p.plane_ref, options, p.base)
    )
    back = placement.inverse() if placement is not None else None
    worst = 0.0
    for q in points:
        v = V(*q)
        if back is not None:
            v = back.multVec(v)
        worst = max(worst, exact.distToShape(Part.Vertex(v))[0])
    h.check(
        "%s: the picture lies on the drafted solid at %.2f deg" % (label, angle),
        worst < 2e-3,
        "worst %.5f mm, angle %s" % (worst, angle),
    )


def typed():
    """A new angle typed: the live picture at once, the exact solid after it."""
    p = panel()
    if p is None:
        return
    seen, stop = watch_live(p)
    try:
        sd.type_into(p.angle.widget, "1.5")
    finally:
        stop()
    picture_on_solid("typed 1.5", seen, 1.5)


typed.done = previewed
typed.done_what = "the Draft preview is built"


def typed_exact():
    from fission180 import drafting

    p = panel()
    v = h.solid_volume()
    want = drafted(0.0, 1.5)
    h.check("typed 1.5: the exact solid", sd.close(v, want), (v, want))
    h.check("typed 1.5: no red text", p is not None and not p.error, p and p.error)
    h.check("typed 1.5: Fission 180's own draft", p is not None and drafting.is_own(p.target))


def steep():
    """Past the steepest angle that fits (the prism's top closes up at 63 tan(a) = r: 1.686
    deg): held at the steepest one, said in the note, not refused in red."""
    p = panel()
    if p is not None:
        sd.type_into(p.angle.widget, "1.8")


def found():
    from fission180 import value_limits

    return previewed() and not value_limits.working()


steep.done = found
steep.done_what = "the steepest angle is found and previewed"


def held():
    p = panel()
    if not h.check("the Draft dialog", p is not None):
        return
    angle = float(p.options.get("angle", 0.0))
    h.check("held at the steepest angle that fits (1.6)", abs(angle - 1.6) < 1e-9, angle)
    note = r.typed_note(1.8, angle, "deg")
    h.check("said so (%s)" % note, p.limits.note == note, p.limits.note)
    h.check("no red text", not p.error and r.red(p) == "", (p.error, r.red(p)))
    h.check("OK is not greyed", r.ok_enabled())
    v = h.solid_volume()
    want = drafted(0.0, angle)
    h.check("the solid at the held angle", sd.close(v, want), (v, want))
    sd.type_into(p.angle.widget, "1")


held.done = previewed
held.done_what = "the Draft preview is built"


def back_to_one():
    v = h.solid_volume()
    h.check("back at 1 deg", sd.close(v, ABOUT_XY), (v, ABOUT_XY))


def ok():
    h.fit()
    h.task_button("OK")


ok.done = lambda: not Gui.Control.activeDialog()
ok.done_what = "the Draft dialog is closed"


def made():
    from fission180 import drafting

    tip = h.body().Tip
    h.check("the draft is the last step", drafting.is_draft(tip), tip and tip.TypeId)
    v = h.solid_volume()
    h.check("its volume", sd.close(v, ABOUT_XY), (v, ABOUT_XY))
    h.check("a valid solid", tip.Shape.isValid() and "Invalid" not in tip.State)
    h.check("the timeline shows Draft 1", "Draft 1" in sd.timeline_titles(), sd.timeline_titles())


def edit():
    sd.timeline_double_click("Draft 1")


edit.done = previewed
edit.done_what = "the Draft dialog is open on the step"


def edit_open():
    p = panel()
    h.check("the dialog opens on the step", p is not None and p.editing)
    if p is None:
        return
    h.check(
        "on the XY plane",
        p.plane_ref is not None and p.plane_ref[0] is body_plane("XY_Plane"),
        p.plane_ref,
    )
    h.check("and the 3 sides", len(p.names()) == 3, p.names())
    h.check("no red text", not p.error, p.error)
    h.task_button("Cancel")


edit_open.done = lambda: not Gui.Control.activeDialog()
edit_open.done_what = "the Draft dialog is closed"


def cancelled():
    v = h.solid_volume()
    h.check("Cancel keeps the draft as it was", sd.close(v, ABOUT_XY), (v, ABOUT_XY))


def undo():
    h.fit()
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def undone():
    v = h.solid_volume()
    h.check("Ctrl+Z: the part as it was", sd.close(v, PART), (v, PART))


# -- Draft about the base's top face (the screenshot that worked) ------------------------------------
def top_start():
    draft_start()


top_start.done = lambda: panel() is not None
top_start.done_what = "the Draft dialog is open"


def pick_top():
    h.fit()
    h.click(BASE_TOP)


def top_front():
    p = panel()
    h.check(
        "the base's top face is the pull direction",
        p is not None and p.plane_ref is not None and p.plane_ref[1].startswith("Face"),
        p and p.plane_ref,
    )
    front_click = FRONT
    h.fit()
    h.click(front_click)


def top_right():
    right()


def top_left():
    left()


top_left.done = previewed
top_left.done_what = "the Draft preview is built"


def top_preview():
    from fission180 import drafting

    p = panel()
    if not h.check("the Draft dialog", p is not None):
        return
    h.check("the prism's 3 sides picked", len(p.names()) == 3, p.names())
    h.check("no red text", not p.error and r.red(p) == "", (p.error, r.red(p)))
    h.check("OK is not greyed", r.ok_enabled())
    h.check("FreeCAD's own Draft makes it", not drafting.is_own(p.target), p.target.TypeId)
    v = h.solid_volume()
    h.check("the sides turned 1 deg about z = 3", sd.close(v, ABOUT_TOP), (v, ABOUT_TOP))
    h.shot("2-top-face")
    h.press(QtCore.Qt.Key_Escape)


top_preview.done = lambda: not Gui.Control.activeDialog()
top_preview.done_what = "the Draft dialog is closed"


def end():
    v = h.solid_volume()
    h.check("Esc: the part as it was", sd.close(v, PART), (v, PART))
    h.check("no errors in the Report view", not sd.report_errors(), sd.report_errors())


h.run(
    "draft_origin_plane",
    [
        build,
        built,
        draft_start,
        pick_xy,
        front,
        right,
        left,
        xy_preview,
        typed,
        typed_exact,
        steep,
        held,
        back_to_one,
        ok,
        made,
        edit,
        edit_open,
        cancelled,
        undo,
        undone,
        top_start,
        pick_top,
        top_front,
        top_right,
        top_left,
        top_preview,
        end,
    ],
    paced_by="state",
)
