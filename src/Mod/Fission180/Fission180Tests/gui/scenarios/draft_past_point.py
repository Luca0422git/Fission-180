# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draft angles past what the faces can take, with real input (2026-12-17):

  past the point  a round boss (r 5, 10 tall), MODIFY > Draft, the XY square, the boss's side;
                  the angle handle dragged with the mouse to 60 deg, far past the angle where
                  the side closes to a point at the top (atan 0.5 = 26.565 deg). Before, the
                  limit search took OpenCASCADE's hourglass (two cones meeting at a point,
                  "valid") for a draft that fits: the angle went on to 60 and OK made the
                  hourglass. Now: the live picture never drew past the point; let go, the
                  angle is held just short of it, the note says so, no red text, the preview
                  and the step OK makes are valid solids with no face through a point, the
                  volume the frustum's (by hand, at the held angle)
  past the rim    a 10 x 10 prism standing 1 mm from its base's rim; its wall toward the rim
                  dragged out to -20 deg about XY: its foot overhangs the rim (FreeCAD's Draft
                  refuses from -11.3 deg; Fission 180's own builds it, as Fusion does). Before,
                  the angle was held at -11.3. Now: not held, no red text, OK builds it, the
                  volume by hand (at height z the prism is 10 + z tan(a) wide)
  turned far      Luca's triangular prism on its D-shaped base, the YZ square as the fixed plane
                  (the pull along X, 63 deg off the prism's slanted sides), its front and right
                  sides. Angle Mode Relative (the default): 1 deg from how they stand, built. Absolute
                  (OpenCASCADE builds a wedge many times the part there): refused with why (it says how far the sides would have to turn and to
                  pick a plane they cross), not "try a smaller angle", the angle not held
  mended          a prism in a 3 mm base drafted out 12 deg about XY by FreeCAD's Draft; the
                  base's Extrude edited from the timeline to 5 mm (the prism's foot now past
                  the rim: FreeCAD's Draft gives a broken solid there): after OK the Draft step
                  is Fission 180's own draft, with its name and label, a valid solid of the
                  volume by hand; Undo: the base 3 mm, FreeCAD's Draft again, valid
  mended alone    the base made 5 mm again in an undo step closed before the recompute (as the
                  property editor or a script does): the mend is an undo step of its own after
                  it; Ctrl+Z gives the broken step back and it stays so after a recompute (it was
                  mended again at once: the edit could not be undone); Ctrl+Z again: the base 3
                  mm; Ctrl+Y twice: the edit and the mend
  shown           a boss drafted 25 deg by FreeCAD's Draft, made 14 tall from the timeline: its
                  side now closes to a point (10.7) before its top; FreeCAD's Draft made the
                  hourglass and said nothing. Now the step is red in the timeline with the
                  reason, the boss passed on undrafted; Ctrl+Z: FreeCAD's Draft again, fine

Run alone: tools/fission180/run_tests.sh --scenario draft_past_point
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import arrow_input as a
from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import draft_perf_parts as parts
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import limit_race_steps as r
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
S = {}
APEX = math.degrees(math.atan(0.5))  # the boss's side closes to a point at its top
OVER = 0.15  # deg: how far past the point the picture may stop (live_stop's step, the box's)
BOSS = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"circle": [0, 0, 5]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 10},
]
RIM = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 40]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 5},
    {
        "op": "sketch",
        "id": "s2",
        "plane": "XY",
        "offset": 5,
        "geometry": [{"rect": [29, 15, 39, 25]}],
    },
    {"op": "extrude", "id": "e2", "profile": "s2", "distance": 10},
]
R, T, H = 20.0, 3.0, 60.0
TRIANGLE = [
    {
        "op": "sketch",
        "id": "s1",
        "plane": "XY",
        "geometry": [{"segments": [{"arc": [0, 0, R, 0, 180]}, {"line": [-R, 0, R, 0]}]}],
    },
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": T},
    {
        "op": "sketch",
        "id": "s2",
        "plane": "XY",
        "offset": T,
        "geometry": [{"polyline": [[-3, 14], [3, 14], [0, 20]]}],
    },
    {"op": "extrude", "id": "e2", "profile": "s2", "distance": H},
]
MEND = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 40]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 3},
    {"op": "sketch", "id": "s2", "plane": "XY", "geometry": [{"rect": [29, 15, 39, 25]}]},
    {"op": "extrude", "id": "e2", "profile": "s2", "distance": 15},
    {
        "op": "sf_draft",
        "id": "d1",
        "plane": "XY",
        "faces": {
            "type": "plane",
            "along": [0, 0, 1],
            "at": {"axis": "z", "value": "max"},
            "count": 4,
        },
        "angle": -12,
    },
]


def frustum(r_bottom, r_top, height):
    return math.pi * height / 3.0 * (r_bottom**2 + r_bottom * r_top + r_top**2)


def prism_out(angle, foot, base):
    """The base and the prism (10 x 10, up to z = 15) with its 4 walls drafted out by
    -`angle` about z = 0: at height z its square is 10 + 2 z tan(angle) wide."""
    t = math.tan(math.radians(abs(angle)))

    def f(z):
        return 100.0 * z + 20.0 * t * z * z + 4.0 * t * t * z**3 / 3.0

    return base + f(15.0) - f(foot)


def panel():
    return sd.draft_panel()


def previewed():
    p = panel()
    return p is not None and p.target is not None and not p._timer.isActive()


def found():
    from fission180 import value_limits

    return previewed() and not value_limits.working()


def fresh(name, steps):
    try:
        if Gui.Control.activeDialog():
            h.task_button("Cancel")
    except Exception:
        pass
    for doc in list(App.listDocuments()):
        try:
            App.closeDocument(doc)
        except Exception:
            pass
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument(name)
    S["b"] = parts.build(doc, steps)
    S["doc"] = doc
    h.fit()


def open_draft():
    Gui.Selection.clearSelection()
    h.click_empty()
    h.fit()
    sd.modify_menu("Draft")


open_draft.done = lambda: panel() is not None
open_draft.done_what = "the Draft dialog is open"


def drag_to(angle):
    """Drag the angle handle to `angle` with the mouse; after every move keep the angle the
    live picture draws (None when it shows none)."""
    p = panel()
    if not h.check("the angle handle", p is not None and p.handle is not None):
        return
    h.fit()
    here, there = p.handle.screen_points(angle)
    S["drawn"] = drawn = []

    def sample(_index):
        try:
            live = getattr(panel(), "_live", None)
            if live is not None and live.shown and live.angles is not None:
                drawn.append(float(live.angles[0]))
        except Exception as exc:  # (a sample never stops the drag)
            drawn.append(("error", str(exc)))

    S["drag"] = a.HeldDrag(
        h.screen_point(here), h.screen_point(there), moves=30, every_ms=25, sample=sample
    )
    S["drag"].run()


# -- past the point -----------------------------------------------------------------------------
def boss_build():
    fresh("DraftPastPoint", BOSS)


def boss_open():
    open_draft()


boss_open.done = open_draft.done
boss_open.done_what = open_draft.done_what


def boss_xy():
    pl.click_square("XY_Plane")


def boss_side():
    h.fit()
    h.click(V(5 * math.cos(math.radians(-45)), 5 * math.sin(math.radians(-45)), 5))


boss_side.done = previewed
boss_side.done_what = "the Draft preview is built"


def boss_drag():
    p = panel()
    h.check("the boss's side picked", p is not None and len(p.names()) == 1, p and p.names())
    drag_to(60.0)


boss_drag.done = lambda: S.get("drag") is not None and S["drag"].done and found()
boss_drag.done_what = "the drag is over and the steepest angle that fits is previewed"


def boss_held():
    from fission180 import drafting

    p = panel()
    if not h.check("the Draft dialog is still open", p is not None):
        return
    errors = [x for x in S.get("drawn", []) if isinstance(x, tuple)]
    h.check("every move looked at", not errors, errors[:3])
    shown = [x for x in S.get("drawn", []) if not isinstance(x, tuple)]
    h.check(
        "the live picture never drew past the point (%.3f deg)" % APEX,
        shown and max(shown) <= APEX + OVER,
        (max(shown) if shown else None),
    )
    angle = float(p.options["angle"])
    S["boss_angle"] = angle
    h.check(
        "let go: the angle is held short of the point (%.3f deg)" % APEX,
        20.0 < angle < APEX,
        angle,
    )
    h.check("the note says so", p.limits.note.startswith("Largest"), p.limits.note)
    h.check("no red text", not p.error and r.red(p) == "", (p.error, r.red(p)))
    shape = p.target.Shape if p.target is not None else None
    h.check(
        "the preview is a valid solid, no face through a point",
        shape is not None and shape.isValid() and drafting.past_point(shape) is None,
    )
    h.shot("1-boss-held")


def boss_ok():
    h.task_button("OK")


boss_ok.done = lambda: not Gui.Control.activeDialog()
boss_ok.done_what = "the Draft dialog is closed"


def boss_made():
    from fission180 import drafting

    tip = h.body().Tip
    h.check("the draft is the last step", drafting.is_draft(tip), tip and tip.TypeId)
    shape = tip.Shape
    h.check(
        "OK built a valid solid, not an hourglass",
        shape.isValid() and drafting.past_point(shape) is None and "Invalid" not in tip.State,
    )
    angle = S.get("boss_angle", 0.0)
    want = frustum(5.0, 5.0 - 10.0 * math.tan(math.radians(angle)), 10.0)
    h.check("the frustum at %.2f deg (by hand)" % angle, sd.close(shape.Volume, want, 1e-6))


# -- past the rim -------------------------------------------------------------------------------
def rim_build():
    fresh("DraftPastRim", RIM)


def rim_open():
    open_draft()


rim_open.done = open_draft.done
rim_open.done_what = open_draft.done_what


def rim_xy():
    pl.click_square("XY_Plane")


def rim_wall():
    h.fit()
    h.click(V(39, 20, 10))  # the prism's wall toward the rim at x = 40


rim_wall.done = previewed
rim_wall.done_what = "the Draft preview is built"


def rim_drag():
    p = panel()
    h.check("the wall picked", p is not None and len(p.names()) == 1, p and p.names())
    drag_to(-20.0)


rim_drag.done = lambda: S.get("drag") is not None and S["drag"].done and found()
rim_drag.done_what = "the drag is over and the draft is previewed"


def rim_out():
    from fission180 import drafting

    p = panel()
    if not h.check("the Draft dialog is still open", p is not None):
        return
    angle = float(p.options["angle"])
    S["rim_angle"] = angle
    h.check("the angle went past the rim (-11.3 deg): not held there", angle < -15.0, angle)
    h.check("no note of a limit", not p.limits.note.startswith("Largest"), p.limits.note)
    h.check("no red text", not p.error and r.red(p) == "", (p.error, r.red(p)))
    h.check(
        "Fission 180's own draft builds it (FreeCAD's refuses)",
        drafting.is_own(p.target),
        p.target and p.target.TypeId,
    )
    h.check("OK is not greyed", r.ok_enabled())
    h.shot("2-rim-overhang")


def rim_ok():
    h.task_button("OK")


rim_ok.done = boss_ok.done
rim_ok.done_what = boss_ok.done_what


def rim_made():
    tip = h.body().Tip
    angle = S.get("rim_angle", 0.0)
    want = 9000.0 + 1000.0 * math.tan(math.radians(abs(angle)))
    h.check("a valid solid", tip.Shape.isValid() and "Invalid" not in tip.State)
    h.check(
        "the foot overhangs the rim",
        tip.Shape.BoundBox.XMax > 40.0 + 1e-6,
        tip.Shape.BoundBox,
    )
    v = h.solid_volume()
    h.check("its volume at %.2f deg (by hand)" % angle, sd.close(v, want, 1e-6), (v, want))


# -- turned far ---------------------------------------------------------------------------------
def turn_build():
    fresh("DraftTurnedFar", TRIANGLE)


def turn_open():
    open_draft()


turn_open.done = open_draft.done
turn_open.done_what = open_draft.done_what


def turn_yz():
    pl.click_square("YZ_Plane")


def turn_front():
    h.fit()
    h.click(V(0, 14, 33))  # the prism's front side (y = 14): it runs along X


def turn_right():
    h.fit()
    h.click(V(1.5, 17, 33))  # its right side: 63 deg off X


turn_right.done = previewed
turn_right.done_what = "the Draft preview is built"


def turn_absolute():
    """In Relative the sides turn 1 deg from how they stand; then Absolute is picked."""
    p = panel()
    h.check("the front and right sides picked", len(p.names()) == 2, p.names())
    h.check("Relative: no red text", not p.error and r.red(p) == "", (p.error, r.red(p)))
    part, got = p.base.Shape.Volume, h.solid_volume()
    h.check("Relative: a small change", 0 < abs(got - part) < 0.1 * part, (got, part))
    h.check("Absolute picked", sd.choose(p.angle_mode, "Absolute"))


turn_absolute.done = previewed
turn_absolute.done_what = "the preview in Absolute"


def turn_refused():
    """The front and right sides: OpenCASCADE builds this one, the right side turned 62 deg
    about where its plane meets YZ and its neighbours stretched to meet it, a wedge many times
    the part (before: shown as the preview, and OK kept it). No draft: refused with why."""
    p = panel()
    if not h.check("the Draft dialog", p is not None):
        return
    h.check("the front and right sides picked", len(p.names()) == 2, p.names())
    text = r.red(p) or p.error or ""
    h.check("refused with why", "would have to turn about" in text, text)
    h.check("how far the side lies off the pull", "63 degrees off the pull" in text, text)
    h.check("not 'try a smaller angle'", "smaller angle" not in text, text)
    h.check("the angle is not held", abs(float(p.options["angle"]) - 1.0) < 1e-9, p.options)
    h.check("no note of a limit", not p.limits.note.startswith("Largest"), p.limits.note)
    h.shot("3-turned-far")
    h.task_button("OK")


def turn_ok_waits():
    p = panel()
    h.check("OK keeps nothing: the dialog stays open", p is not None and Gui.Control.activeDialog())
    h.check(
        "with the reason still in sight",
        p is not None and "would have to turn about" in (r.red(p) or p.error or ""),
        p and (r.red(p), p.error),
    )
    h.task_button("Cancel")


turn_ok_waits.done = lambda: not Gui.Control.activeDialog()
turn_ok_waits.done_what = "the Draft dialog is closed"


# -- mended -------------------------------------------------------------------------------------
def mend_build():
    fresh("DraftMended", MEND)
    S["draft"] = draft = S["doc"].getObject("d1")
    if draft is not None:
        draft.Label = "Mould draft"


def mend_built():
    from fission180 import drafting

    draft = S.get("draft")
    if not h.check("the Draft step", draft is not None):
        return
    h.check("FreeCAD's Draft made it", draft.TypeId == drafting.NATIVE, draft.TypeId)
    v = h.solid_volume()
    want = prism_out(-12.0, 3.0, 40 * 40 * 3.0)
    h.check("its volume (by hand)", sd.close(v, want, 1e-6), (v, want))


def mend_edit():
    bs.timeline_double_click(S["doc"].getObject("e1"))


def extrude_panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


mend_edit.done = lambda: extrude_panel() is not None
mend_edit.done_what = "the Extrude dialog is open on the base"


def mend_thicker():
    bs.type_value(extrude_panel().distance.widget, "5")  # (typed, then Tab)


mend_thicker.done = lambda: extrude_panel() is not None and not extrude_panel()._timer.isActive()
mend_thicker.done_what = "the Extrude preview is built"


def mend_ok():
    h.task_button("OK")


mend_ok.done = lambda: not Gui.Control.activeDialog()
mend_ok.done_what = "the Extrude dialog is closed"


def mend_mended():
    from fission180 import drafting

    doc = S["doc"]
    draft = doc.getObject("d1")
    h.check("the base is 5 thick", doc.getObject("e1").Length.Value == 5.0)
    if not h.check("the Draft step is there, with its name", draft is not None):
        return
    h.check("now Fission 180's own draft", drafting.is_own(draft), draft.TypeId)
    h.check("with its label", draft.Label == "Mould draft", draft.Label)
    h.check("a valid solid", draft.Shape.isValid() and "Invalid" not in draft.State, draft.State)
    v = h.solid_volume()
    want = prism_out(-12.0, 5.0, 40 * 40 * 5.0)
    h.check("the foot overhangs the rim: the volume by hand", sd.close(v, want, 1e-6), (v, want))
    h.check(
        "the step is in the timeline", "Mould draft" in sd.timeline_titles(), sd.timeline_titles()
    )


def mend_undo():
    bs.undo()


def mend_undone():
    from fission180 import drafting

    doc = S["doc"]
    draft = doc.getObject("d1")
    h.check("Undo: the base 3 thick again", doc.getObject("e1").Length.Value == 3.0)
    h.check(
        "FreeCAD's Draft again, with its name and label",
        draft is not None and draft.TypeId == drafting.NATIVE and draft.Label == "Mould draft",
        draft and (draft.TypeId, draft.Label),
    )
    h.check("a valid solid", draft is not None and draft.Shape.isValid())
    v = h.solid_volume()
    want = prism_out(-12.0, 3.0, 40 * 40 * 3.0)
    h.check("the part as before", sd.close(v, want, 1e-6), (v, want))


# -- mended outside an undo step: Ctrl+Z ---------------------------------------------------------
def alone_edit():
    """The base made thicker in an undo step closed before the recompute (the property editor,
    a script): the recompute breaks the step, the mend is an undo step of its own after it."""
    doc = S["doc"]
    doc.openTransaction("Edit Length")
    doc.getObject("e1").Length = 5.0
    doc.commitTransaction()
    doc.recompute()


def _own_now():
    from fission180 import drafting

    draft = S["doc"].getObject("d1")
    return draft is not None and drafting.is_own(draft)


alone_edit.done = _own_now
alone_edit.done_what = "the Draft step is mended after the recompute"


def alone_mended():
    names = list(S["doc"].UndoNames)
    h.check(
        "the mend is an undo step of its own after the edit",
        names[:2] == ["Draft", "Edit Length"],
        names[:3],
    )
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def _native_now():
    from fission180 import drafting

    draft = S["doc"].getObject("d1")
    return draft is not None and draft.TypeId == drafting.NATIVE


alone_mended.done = _native_now
alone_mended.done_what = "Ctrl+Z gave FreeCAD's Draft back"


def alone_undone():
    doc = S["doc"]
    h.check(
        "Ctrl+Z: the base still 5 thick (only the mend undone)",
        doc.getObject("e1").Length.Value == 5.0,
    )
    doc.recompute()  # (a recompute while Ctrl+Z has stepped back: nothing is mended)


def alone_stays():
    h.check(
        "it stays FreeCAD's Draft after a recompute (nothing mended while undone)", _native_now()
    )
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


alone_stays.done = lambda: S["doc"].getObject("e1").Length.Value == 3.0
alone_stays.done_what = "the second Ctrl+Z took the edit back"


def alone_back():
    draft = S["doc"].getObject("d1")
    h.check(
        "Ctrl+Z again: the base 3 thick, FreeCAD's Draft builds it",
        _native_now() and draft.Shape.isValid(),
    )
    v = h.solid_volume()
    want = prism_out(-12.0, 3.0, 40 * 40 * 3.0)
    h.check("the part as before the edit", sd.close(v, want, 1e-6), (v, want))
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


alone_back.done = lambda: S["doc"].getObject("e1").Length.Value == 5.0
alone_back.done_what = "Ctrl+Y gave the edit back"


def alone_redo():
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


alone_redo.done = _own_now
alone_redo.done_what = "Ctrl+Y gave the mend back"


def alone_redone():
    draft = S["doc"].getObject("d1")
    h.check("Ctrl+Y twice: mended on the thicker base", _own_now() and draft.Shape.isValid())
    v = h.solid_volume()
    want = prism_out(-12.0, 5.0, 40 * 40 * 5.0)
    h.check("the part with the foot past the rim", sd.close(v, want, 1e-6), (v, want))


# -- shown: broken without a word, and Fission 180's own draft cannot build it either -----------
SHOWN = BOSS + [
    {
        "op": "sf_draft",
        "id": "d1",
        "plane": "XY",
        "faces": {"type": "cylinder", "count": 1},
        "angle": 25,
    }
]


def shown_build():
    fresh("DraftShown", SHOWN)


def shown_edit():
    from fission180 import drafting

    draft = S["doc"].getObject("d1")
    h.check("the boss's draft is FreeCAD's", draft is not None and draft.TypeId == drafting.NATIVE)
    bs.timeline_double_click(S["doc"].getObject("e1"))


shown_edit.done = mend_edit.done
shown_edit.done_what = mend_edit.done_what


def shown_taller():
    bs.type_value(extrude_panel().distance.widget, "14")  # its side now closes at 10.7


shown_taller.done = mend_thicker.done
shown_taller.done_what = mend_thicker.done_what


def shown_ok():
    h.task_button("OK")


shown_ok.done = mend_ok.done
shown_ok.done_what = mend_ok.done_what


def shown_red():
    """Before: FreeCAD's Draft made the hourglass and said "Up-to-date"; the timeline showed
    the step as fine."""
    from fission180 import drafting, timeline_ops

    doc = S["doc"]
    draft = doc.getObject("d1")
    h.check("the boss is 14 tall", doc.getObject("e1").Length.Value == 14.0)
    if not h.check("the Draft step is there, with its name", draft is not None):
        return
    kind, reason = timeline_ops.problem(draft)
    h.check("it shows its error in the timeline", kind == "error", (kind, reason))
    h.check("with the reason", "narrow to a point" in reason, reason)
    h.check("no hourglass in the part", drafting.past_point(h.body().Shape) is None)
    v = h.solid_volume()
    want = math.pi * 25.0 * 14.0
    h.check(
        "the boss passed on undrafted, as a failed step does", sd.close(v, want, 1e-6), (v, want)
    )
    h.shot("4-shown-red")
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


shown_red.done = lambda: S["doc"].getObject("e1").Length.Value == 10.0
shown_red.done_what = "Ctrl+Z took the edit back"


def shown_undone():
    from fission180 import drafting, timeline_ops

    draft = S["doc"].getObject("d1")
    h.check(
        "Ctrl+Z: FreeCAD's Draft again, fine",
        draft is not None
        and draft.TypeId == drafting.NATIVE
        and timeline_ops.problem(draft)[0] == ""
        and draft.Shape.isValid(),
    )


def closed():
    h.check("nothing left open", not Gui.Control.activeDialog())


h.run(
    "draft_past_point",
    [
        boss_build,
        boss_open,
        boss_xy,
        boss_side,
        boss_drag,
        boss_held,
        boss_ok,
        boss_made,
        rim_build,
        rim_open,
        rim_xy,
        rim_wall,
        rim_drag,
        rim_out,
        rim_ok,
        rim_made,
        turn_build,
        turn_open,
        turn_yz,
        turn_front,
        turn_right,
        turn_absolute,
        turn_refused,
        turn_ok_waits,
        mend_build,
        mend_built,
        mend_edit,
        mend_thicker,
        mend_ok,
        mend_mended,
        mend_undo,
        mend_undone,
        alone_edit,
        alone_mended,
        alone_undone,
        alone_stays,
        alone_back,
        alone_redo,
        alone_redone,
        shown_build,
        shown_edit,
        shown_taller,
        shown_ok,
        shown_red,
        shown_undone,
        closed,
    ],
    paced_by="state",
)
