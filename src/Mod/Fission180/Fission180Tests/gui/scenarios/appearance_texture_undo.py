# SPDX-License-Identifier: LGPL-2.1-or-later
"""Texture Map Controls' handles with undo, redo and looks taken away under them, and
undo / redo of taking a look away. Real input, except where only the AI or a script can act
while the dialog is open (P4, P5: noted).

Body = box 0..40 x 0..30 x 10, Oak on the body, "Leather, brown" on the top face.

  P1 Texture Map Controls, handles, U arrow dragged, Ctrl+Z: the dialog is cancelled, the map
     as before (none), every handle and value box gone, nothing left in the 3D view.
  P2 Texture Map Controls, U arrow dragged, OK. Texture Map Controls again, the toolbar's
     Undo: the step being made (this dialog's, nothing in it yet) is what is undone, as for
     every dialog (preview.UndoCancels): the dialog closes, the map dragged before stays, no
     handle left. Undo again: that map is undone; Redo: it is back.
  P3 Texture Map Controls, Ctrl+Y: ignored, the dialog and its handles stay. Cancel.
  P4 Texture Map Controls open; the body's look taken away (as the AI's appearance tool does
     while a dialog is open): the handles follow the face's leather (still a pattern); the
     face's look taken away too: no pattern, so no handle, and the dialog says so. Cancel:
     the looks are back (what happened while the dialog was open is part of its step).
  P5 Texture Map Controls open; the body deleted under it (a script): the handles go, the
     dialog asks for a body, no error. Cancel.
  P6 Appearance, Remove, a click on the body: its look is gone (its face keeps leather), OK.
     Ctrl+Z: Oak and its grain are back, drawn exactly where they were; Ctrl+Y: gone again.
"""

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import arrow_input as ai
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import looks_steps as k
from Fission180Tests.gui import widget_input as w

V = App.Vector
TOP = V(20, 15, 10)
FRONT = V(20, 0, 5)
state = {}


def body():
    found = s.bodies()
    return found[0] if found else None


def stored_map():
    from fission180 import appearance

    return appearance.get_map(body())


def panel():
    p = s.panel()
    return p if p is not None and p.title == "Texture Map Controls" else None


def live():
    """Drag handles still polling (shown) and value boxes still visible."""
    from fission180 import taskui

    handles = taskui.live_handles()
    p = state.get("panel")
    boxes = []
    if p is not None and getattr(p, "value_boxes", None) is not None:
        for box in p.value_boxes.boxes.values():
            try:
                if box.isVisible():
                    boxes.append(box)
            except RuntimeError:
                pass
    return len(handles), len(boxes)


def open_map():
    h.click_empty()
    s.menu("MODIFY", "Texture Map Controls")


def take_body():
    h.click(FRONT)


def has_handles():
    p = panel()
    state["panel"] = p
    ok = h.check("four handles", p is not None and len(p.handles) == 4, p and len(p.handles))
    return ok


def drag_u():
    p = panel()
    if p is None or len(p.handles) != 4:
        return
    arrow = p.handle_by["u"]
    start = ai.arrow_point(arrow, 0.6)
    h.drag(h.screen_point(start), h.screen_point(start + arrow.direction * 6.0), steps=10)


def wait_gone():
    """The handles stop polling half a second after they are removed (taskui.LIVE_S)."""
    return live() == (0, 0)


# -- setup -----------------------------------------------------------------------------------------
def s_open():
    h.fit()
    h.click_empty()
    k.open_appearance()


def s_oak():
    k.drop_look("Oak", FRONT)


def s_ok():
    h.task_button("OK")


def s_faces_open():
    k.open_appearance()


def s_faces():
    from Fission180Tests.gui import blend_steps as b

    b.choose(k.panel().apply_to, "Faces")


def s_leather():
    k.drop_look("Leather, brown", TOP)


def s_ok2():
    h.task_button("OK")


def s_two():
    groups, _tri = k.pattern_drawn(body().Tip)
    h.check("oak and leather drawn", groups == 2, groups)


# -- P1 --------------------------------------------------------------------------------------------
def p1_open():
    open_map()


def p1_take():
    take_body()


def p1_drag():
    if has_handles():
        drag_u()


def p1_dragged():
    h.check("the drag set a map", stored_map().get("offset_u", 0.0) > 2.0, stored_map())
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def p1_cancelled():
    h.check("Ctrl+Z cancelled the dialog", panel() is None)
    h.check("the map as before", stored_map() == {}, stored_map())
    h.wait_for(wait_gone, "the handles to go")
    h.check("no handle or value box left", live() == (0, 0), live())


# -- P2 --------------------------------------------------------------------------------------------
def p2_open():
    open_map()


def p2_take():
    take_body()


def p2_drag():
    if has_handles():
        drag_u()


def p2_ok():
    state["p2"] = dict(stored_map())
    h.check("dragged", state["p2"].get("offset_u", 0.0) > 2.0, state["p2"])
    h.task_button("OK")


def p2_again():
    open_map()


def p2_take2():
    take_body()


def p2_undo():
    has_handles()
    s.undo()


def p2_undone():
    h.check("the toolbar's Undo closed the dialog", panel() is None)
    h.check("the map made before stays", stored_map() == state["p2"], stored_map())
    h.wait_for(wait_gone, "the handles to go")
    h.check("no handle left", live() == (0, 0), live())
    s.undo()


def p2_undo_more():
    h.check("Undo again: the dragged map is undone", stored_map() == {}, stored_map())
    s.redo()


def p2_redone():
    h.check("Redo: the map back", stored_map() == state["p2"], stored_map())


# -- P3 --------------------------------------------------------------------------------------------
def p3_open():
    open_map()


def p3_take():
    take_body()


def p3_redo():
    has_handles()
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


def p3_kept():
    p = panel()
    h.check("Ctrl+Y left the dialog open", p is not None)
    h.check("with its handles", p is not None and len(p.handles) == 4, p and len(p.handles))
    h.check("and the map", stored_map() == state["p2"], stored_map())


# -- P4 --------------------------------------------------------------------------------------------
def p4_body_look_gone():
    # (the AI's appearance tool can act while a dialog is open; a person cannot reach the
    # Appearance dialog then)
    from fission180 import appearance

    state["before"] = appearance.get(body())
    p = panel()
    state["anchor"] = V(p.handle_by["u"].origin) if p is not None and p.handles else None
    appearance.set_body(body(), None, keep_faces=True)
    appearance.apply(body())


def p4_follow_leather():
    p = panel()
    h.check("still four handles (the face's leather)", p is not None and len(p.handles) == 4)
    h.check("no complaint", p is not None and "no pattern" not in p.info.text(), p and p.info.text())
    from fission180 import appearance

    appearance.remove_faces(body())
    appearance.apply(body())


def p4_no_pattern():
    p = panel()
    h.check("no pattern: the dialog says so", p is not None and "no pattern" in p.info.text(), p and p.info.text())
    h.wait_for(wait_gone, "the handles to go")
    h.check("and shows no handle", p is not None and not p.handles and live() == (0, 0), live())
    h.task_button("Cancel")


def p4_back():
    from fission180 import appearance

    now = appearance.get(body())
    before = state["before"]
    # (what was done while the dialog was open belongs to its step: Cancel takes it back)
    h.check("the dialog closed", panel() is None)
    h.check(
        "Cancel: the body's look and the face's are back",
        (now["body"] or {}).get("key") == (before["body"] or {}).get("key")
        and [f["look"]["key"] for f in now["faces"]] == [f["look"]["key"] for f in before["faces"]],
        (now["body"], now["faces"]),
    )
    groups, _t = k.pattern_drawn(body().Tip)
    h.check("both patterns drawn again", groups == 2, groups)


# -- P5 --------------------------------------------------------------------------------------------
def p5_open():
    open_map()


def p5_take():
    take_body()


def p5_delete():
    has_handles()
    state["name"] = body().Name
    doc = App.ActiveDocument
    doc.openTransaction("Delete body")
    for obj in list(body().Group):
        doc.removeObject(obj.Name)
    doc.removeObject(state["name"])
    doc.commitTransaction()


def p5_gone():
    p = panel()
    h.check("the dialog stays", p is not None)
    h.check("and asks for a body", p is not None and p.body is None and "Click the body" in p.info.text(), p and p.info.text())
    h.wait_for(wait_gone, "the handles to go")
    h.check("no handle left", live() == (0, 0), live())
    h.task_button("Cancel")


def p5_undo_delete():
    s.undo()


def p5_back():
    h.check("the body is back", body() is not None)


# -- P6 --------------------------------------------------------------------------------------------
def p6_open():
    state["uvs"] = sorted(k.pattern_uvs(body().Tip))
    k.open_appearance()


def p6_remove_on():
    p = k.panel()
    if h.check("a Remove button", p is not None and p.remove.isVisible()):
        w.click(p.remove)


def p6_click():
    h.click(FRONT)


def p6_ok():
    h.task_button("OK")


def p6_removed():
    from fission180 import appearance

    data = appearance.get(body())
    h.check("the body's look is gone", data["body"] is None, data["body"])
    groups, _t = k.pattern_drawn(body().Tip)
    h.check("only the leather is drawn", groups == 1, groups)
    s.undo()


def p6_undone():
    from fission180 import appearance

    data = appearance.get(body())
    h.check("Ctrl+Z: Oak is back", (data["body"] or {}).get("key") == "wood_oak", data["body"])
    groups, _t = k.pattern_drawn(body().Tip)
    h.check("both patterns drawn", groups == 2, groups)
    now = sorted(k.pattern_uvs(body().Tip))
    h.check("exactly where they were", now == state["uvs"], (now[:2], state["uvs"][:2]))
    s.redo()


def p6_redone():
    groups, _t = k.pattern_drawn(body().Tip)
    h.check("Ctrl+Y: the oak is gone again", groups == 1, groups)


h.run(
    "appearance_texture_undo",
    [s.new_design("TextureUndo")]
    + s.box_steps("box", (0, 0, 40, 30), 10, V(6, -6, 0))
    + [
        s_open,
        s_oak,
        s_ok,
        s_faces_open,
        s_faces,
        s_leather,
        s_ok2,
        s_two,
        p1_open,
        p1_take,
        p1_drag,
        p1_dragged,
        p1_cancelled,
        p2_open,
        p2_take,
        p2_drag,
        p2_ok,
        p2_again,
        p2_take2,
        p2_undo,
        p2_undone,
        p2_undo_more,
        p2_redone,
        p3_open,
        p3_take,
        p3_redo,
        p3_kept,
        p4_body_look_gone,
        p4_follow_leather,
        p4_no_pattern,
        p4_back,
        p5_open,
        p5_take,
        p5_delete,
        p5_gone,
        p5_undo_delete,
        p5_back,
        p6_open,
        p6_remove_on,
        p6_click,
        p6_ok,
        p6_removed,
        p6_undone,
        p6_redone,
    ],
    paced_by="state",
)
