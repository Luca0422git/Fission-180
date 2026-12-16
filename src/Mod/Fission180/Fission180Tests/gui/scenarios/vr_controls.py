# SPDX-License-Identifier: LGPL-2.1-or-later
"""The right controller's B and the trigger's double click in VR (Luca, 2026-12-14; the finish
audit's "Esc and double-click in VR" and "Multi-select outside a command"), with a pretend
headset (fake_xr) and pretend controllers (vr_drive): the whole VR app runs, the laser goes
through the real panels and pointer layers to the real 3D view. Nothing waits in real time: each
step waits for the app's state, the controllers' script counts VR frames.

A  a 400 x 200 x 100 mm box, VR started (vr_app_steps' A and B).
B  Shift-click (B held while the trigger clicks): the laser on the top face, a plain trigger
   click selects it; on the front face, a plain click selects only it (a plain click replaces);
   back on the top face, B held while the trigger clicks: the top face is ADDED (both selected),
   as Shift-click does on the PC (selection_core.click_plan); B let go after that click sends no
   Esc.
C  a double click edits a placed dimension: a sketch with a 300 mm width dimension, opened; the
   laser on the dimension's value lights it; two quick trigger clicks: the second goes to the 3D
   view as a double click (vr_pointer counted one) and Fission's dimension box opens on it.
D  a B tap is Esc: it closes the dimension box (the value stays 300 mm).
E  a B tap ends a constraint tool: Horizontal/Vertical started from the command, B tapped: the
   tool ends, the sketch stays open (as Esc on the PC).
G  in the View workspace on a PC a B tap sends no Esc (Esc there ends VR; a tap of B never
   throws you out of VR): VR stays on.
F  the sketch closed and deleted, VR stopped. (While VR runs, lists that drag things only click:
   pointer.drags_work; on again after.)
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import fake_xr
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import vr_app_steps as a
from Fission180Tests.gui import vr_scene_steps as sc

TOP = (200.0, 100.0, 100.0)  # the middle of the box's top face
FRONT = (200.0, 0.0, 50.0)  # the middle of its front face (y = 0)
QUIET = 36  # frames (half a second of the headset's time) between two clicks: never a double click
S = {}


def _layer(name):
    c = a.ctx()
    for slot in (c.slots if c is not None else []):
        if slot.name == name:
            return slot.layer
    return None


def _faces_selected():
    """The flat faces selected, by where they are: "top" (z = 100), "front" (y = 0), "other"."""
    out = set()
    for sel in Gui.Selection.getSelectionEx("", 0):
        for name in sel.SubElementNames:
            try:
                face = sel.Object.getSubObject(name)
                box = face.BoundBox
            except Exception:
                out.add("other")
                continue
            if face.ShapeType != "Face":
                out.add("other")
            elif abs(box.ZMin - 100.0) < 1e-6 and abs(box.ZMax - 100.0) < 1e-6:
                out.add("top")
            elif abs(box.YMin) < 1e-6 and abs(box.YMax) < 1e-6:
                out.add("front")
            else:
                out.add("other")
    return out


def _preselected_face():
    sel = Gui.Selection.getPreselection()
    if sel is None or not sel.ObjectName or not sel.SubElementNames:
        return None
    try:
        face = sel.Object.getSubObject(sel.SubElementNames[0])
        box = face.BoundBox
    except Exception:
        return None
    if face.ShapeType != "Face":
        return None
    if abs(box.ZMin - 100.0) < 1e-6 and abs(box.ZMax - 100.0) < 1e-6:
        return "top"
    if abs(box.YMin) < 1e-6 and abs(box.YMax) < 1e-6:
        return "front"
    return None


def _click(right_extra=None, quiet=QUIET):
    """The right trigger pressed and let go (3 frames each), `quiet` frames first (no double
    click with the click before); right_extra held through the click (B: {"secondary": True})."""
    extra = dict(right_extra or {})
    hands = a.hands()
    hands.then(quiet, right={"trigger": 0.0})
    if extra:
        hands.then(3, right=extra)
    hands.then(3, right=dict(extra, trigger=1.0)).then(3, right=dict(extra, trigger=0.0))
    if extra:
        hands.then(6, right={key: False for key in extra})


UP = (0.7071068, 0.0, 0.0, 0.7071068)  # the right controller turned to point up: its laser on nothing


def _tap_b(away=False):
    """B pressed for 3 frames and let go: a tap. away: the right hand pointing up (its laser on
    nothing), else where it is."""
    first = {"secondary": False}
    if away:
        first.update({"at": a.R0, "turn": UP, "active": True, "trigger": 0.0})
    a.hands().then(QUIET, right=first).then(3, right={"secondary": True})
    a.hands().then(6, right={"secondary": False})


# -- A --------------------------------------------------------------------------------------------
def a_headset():
    a.S["xr"] = fake_xr.FakeXR()


# -- B: Shift-click --------------------------------------------------------------------------------
def b_aim_top():
    Gui.Selection.clearSelection()
    sc.place(TOP, dist=0.3, tilt=40.0, turn=0.0, laser=True)


b_aim_top.done = lambda: _preselected_face() == "top"
b_aim_top.done_what = "the laser on the top face (lit)"
b_aim_top.while_busy = True


def b_click_top():
    _click()


b_click_top.done = lambda: a.hands().done() and _faces_selected() == {"top"}
b_click_top.done_what = "a plain trigger click: the top face selected"
b_click_top.while_busy = True


def b_aim_front():
    h.check("B a plain trigger click selects the top face", _faces_selected() == {"top"}, _faces_selected())
    sc.place(FRONT, dist=0.3, tilt=0.0, turn=0.0, laser=True)


b_aim_front.done = lambda: _preselected_face() == "front"
b_aim_front.done_what = "the laser on the front face (lit)"
b_aim_front.while_busy = True


def b_click_front():
    _click()


b_click_front.done = lambda: a.hands().done() and _faces_selected() == {"front"}
b_click_front.done_what = "a plain trigger click on the front face: only it selected"
b_click_front.while_busy = True


def b_aim_top_again():
    h.check("B a plain click replaces the selection (only the front face)", _faces_selected() == {"front"},
            _faces_selected())
    sc.place(TOP, dist=0.3, tilt=40.0, turn=0.0, laser=True)


b_aim_top_again.done = lambda: _preselected_face() == "top"
b_aim_top_again.done_what = "the laser back on the top face"
b_aim_top_again.while_busy = True


def b_shift_click():
    S["taps"] = _layer("buttons").taps
    S["sent"] = len(_layer("buttons").sent)
    _click({"secondary": True})


b_shift_click.done = lambda: a.hands().done() and _faces_selected() == {"top", "front"}
b_shift_click.done_what = "B held while the trigger clicks the top face: both faces selected"
b_shift_click.while_busy = True


def b_done():
    h.check("B B held while the trigger clicks is Shift: the top face is added (both selected)",
            _faces_selected() == {"top", "front"}, _faces_selected())
    buttons = _layer("buttons")
    h.check("B ... and letting B go after that click sends no Esc", buttons.taps == S["taps"]
            and len(buttons.sent) == S["sent"], (buttons.taps, buttons.sent))
    from fission180 import pointer

    h.check("B while VR runs, lists that drag things (Appearance, Material) only click (pointer.drags_work)",
            not pointer.drags_work())
    a.hands().state[1]["active"] = False
    Gui.Selection.clearSelection()


b_done.while_busy = True


# -- C: a double click edits a dimension -----------------------------------------------------------
def _session():
    from fission180 import sketch_mode

    return sketch_mode.current()


def _editor():
    session = _session()
    return getattr(session, "editor", None) if session is not None else None


def c_sketch():
    sc.s5_sketch()


c_sketch.done = sc.s5_sketch.done
c_sketch.done_what = sc.s5_sketch.done_what


def c_aim():
    node, path = sc.dimension_label()
    sc.W["dim_at"] = sc.text_centre(node, path)
    a.hands().state[1]["active"] = False
    sc.place(sc.W["dim_at"], dist=0.25, tilt=90.0, turn=0.0, laser=True)


c_aim.done = sc.dimension_lit
c_aim.done_what = "the dimension lit with the laser on its value"
c_aim.while_busy = True


def c_double_click():
    S["doubles"] = _layer("pointer").pointer.doubles
    a.hands().then(QUIET, right={"trigger": 0.0})
    a.hands().then(2, right={"trigger": 1.0}).then(2, right={"trigger": 0.0})
    a.hands().then(2, right={"trigger": 1.0}).then(4, right={"trigger": 0.0})


c_double_click.done = lambda: a.hands().done() and _editor() is not None
c_double_click.done_what = "two quick trigger clicks on the dimension: its value box open"
c_double_click.while_busy = True


def c_checked():
    from fission180 import sketch_mode

    pointer = _layer("pointer").pointer
    h.check("C the second quick trigger press went to the 3D view as a double click",
            pointer.doubles == S["doubles"] + 1, (pointer.doubles, S["doubles"]))
    editor = _editor()
    h.check("C ... and the double click opened Fission's box on the dimension",
            editor is not None and editor.edit.objectName() == "Fission180DimensionValue",
            editor)
    sketch = App.ActiveDocument.getObject(sc.W["dim_sketch"])
    S["dim_index"] = next(i for i, c in enumerate(sketch.Constraints) if c.Type == "DistanceX")
    h.check("C ... for the width dimension", editor is not None and editor.index == S["dim_index"],
            (getattr(editor, "index", None), S["dim_index"]))
    h.check("C (Fission's own box, not FreeCAD's pop-up)", sketch_mode.current() is not None)


c_checked.while_busy = True


# -- D: a B tap is Esc -----------------------------------------------------------------------------
def d_tap():
    S["taps"] = _layer("buttons").taps
    _tap_b()


d_tap.done = lambda: a.hands().done() and _editor() is None
d_tap.done_what = "B tapped: the dimension box closed"
d_tap.while_busy = True


def d_checked():
    buttons = _layer("buttons")
    h.check("D a B tap is one Esc", buttons.taps == S["taps"] + 1, (buttons.taps, S["taps"]))
    h.check("D ... it closed the dimension box", _editor() is None)
    sketch = App.ActiveDocument.getObject(sc.W["dim_sketch"])
    value = sketch.Constraints[S["dim_index"]].Value
    h.check("D ... keeping the value (Esc keeps it: 300 mm)", abs(value - sc.DIM_WIDTH) < 1e-9, value)
    h.check("D ... the sketch still open", h.in_sketch() is not None)
    a.hands().state[1]["active"] = False


d_checked.while_busy = True


# -- E: a B tap ends a constraint tool -------------------------------------------------------------
def _tool():
    from fission180 import sketch_draw

    return sketch_draw.current_tool()


def e_tool():
    Gui.runCommand("Fission180_SketchHorizontalVertical")


e_tool.done = lambda: _tool() is not None
e_tool.done_what = "the Horizontal/Vertical constraint tool running"


def e_tap():
    S["tool"] = getattr(_tool(), "title", None)
    S["taps"] = _layer("buttons").taps
    _tap_b(away=True)


e_tap.done = lambda: a.hands().done() and _tool() is None
e_tap.done_what = "B tapped: the constraint tool ended"
e_tap.while_busy = True


def e_checked():
    buttons = _layer("buttons")
    h.check("E a constraint tool ran (%s)" % S["tool"], S["tool"] is not None)
    h.check("E a B tap is Esc: the constraint tool ended", _tool() is None and buttons.taps == S["taps"] + 1,
            (_tool(), buttons.taps, S["taps"]))
    h.check("E ... and the sketch stays open (Esc ends the tool only)", h.in_sketch() is not None)
    h.check("E ... the Esc went to the 3D view", buttons.sent and buttons.sent[-1][0] is not None,
            buttons.sent[-3:])
    h.check("E no layer switched off", all(slot.on for slot in a.ctx().slots),
            [(slot.name, slot.on) for slot in a.ctx().slots])
    a.hands().state[1]["active"] = False
    Gui.ActiveDocument.resetEdit()


e_checked.done = lambda: h.in_sketch() is None
e_checked.done_what = "the sketch closed"


# -- G: no Esc in the View workspace on a PC (Esc there ends VR) -----------------------------------
def g_view():
    a.vu().enter_workspace()


g_view.done = lambda: a.vu().active()
g_view.done_what = "the VIEW workspace"


def g_tap():
    S["taps"] = _layer("buttons").taps
    S["sent"] = len(_layer("buttons").sent)
    _tap_b(away=True)


g_tap.done = lambda: a.hands().done() and _layer("buttons").taps == S["taps"] + 1
g_tap.done_what = "B tapped in the View workspace"
g_tap.while_busy = True


def g_checked():
    sent = _layer("buttons").sent[S["sent"]:]
    h.check("G in the View workspace on a PC a B tap sends no Esc (Esc there ends VR)",
            sent == [(None, "nothing")], sent)
    h.check("G ... VR still on, View still shown", a.vv().running() and a.vu().active())
    a.hands().state[1]["active"] = False
    a.vu().leave_workspace()


g_checked.done = lambda: not a.vu().active()
g_checked.done_what = "the DESIGN workspace again"


# -- F ---------------------------------------------------------------------------------------------
def f_clean():
    sc.s5_clean()
    Gui.runCommand("Fission180_VR")


f_clean.done = lambda: not a.vv().running()
f_clean.done_what = "VR stopped"


def f_end():
    from fission180 import vr_input, vr_settings

    from fission180 import pointer

    h.check("F VR stopped", not a.vv().running())
    h.check("F ... the desktop's drags on again (pointer.drags_work)", pointer.drags_work())
    vr_input.TEST = None
    a._params().RemString(vr_settings.SMOOTHING_KEY)
    a.vv().XR_MODULE = None


STEPS = [a_headset, a.a_design, a.a_ready, a.b_start,
         b_aim_top, b_click_top, b_aim_front, b_click_front, b_aim_top_again, b_shift_click, b_done,
         c_sketch, c_aim, c_double_click, c_checked, d_tap, d_checked, e_tool, e_tap, e_checked,
         g_view, g_tap, g_checked, f_clean, f_end]

h.run("vr_controls", STEPS, paced_by="state")
