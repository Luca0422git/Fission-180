# SPDX-License-Identifier: LGPL-2.1-or-later
"""Combine (Modify > Combine), only real input.

Two bodies made like Luca makes them: Body1 = rectangle 0..40 x 0..30, extruded 10 (12000);
Body2 = rectangle 30..70 x 0..30, extruded 10 as a New Body (12000). They overlap in
30..40 x 0..30 x 0..10 = 3000.

  A  nothing selected: the Combine button opens the dialog waiting for the target body;
     click Body1 (target), click Body2 (tool): the preview joins them (21000, a single
     70 x 30 x 10 block, 6 faces); OK. Body2 is used up (hidden). Ctrl+Z / Ctrl+Y.
  B  double-click the Combine in the timeline: Cut: 12000 - 3000 = 9000. OK.
  C  edit again: Keep Tools on: Body2 comes back. Cancel path: Intersect previews 3000,
     Cancel leaves 9000.
  D  Body2 selected first, then Combine: it is the target; click Body1 as the tool, Join:
     Body2 = 70 x 30 x 10 = 21000; Body1 used up.
  E  New Body: undo D, Combine with New Body: Body3 = 21000, Body1 and Body2 hidden; undo.
  G  Both bodies selected first, Combine, and OK before the preview has come (the dialog shows
     first): Body2 = 21000 all the same, one step; Ctrl+Z. The same with Intersect (they only
     touch): the dialog stays and says why; Esc.
  H  The preview is worked out in turns with the window alive between them (2026-12-30), here with a stop after each
     piece. Esc half way: nothing is made, no undo step. OK half way: joined as ever, the bodies combined once. Left
     alone: the preview comes by itself.
  I  The same with a stop later: the step is computed, the body it is in and all behind it are not (rest_in_turns.py).
     The 3D view goes on showing the body as it was. OK there: joined, one undo step. Esc: as it was. Another
     operation: its own preview; and back to the first.
  F  Intersect of bodies that only touch: the reason is shown in the dialog and OK keeps it
     open; Esc cancels.
"""
import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h

V = App.Vector
state = {}


def body1():
    return s.body_named("Body1") or s.bodies()[0]


def body2():
    return s.bodies()[1]


def combines():
    return s.steps_of_kind("Combine")


# -- A ----------------------------------------------------------------------------------------
def a_open_nothing_selected():
    h.click_empty()
    h.fit()
    h.ribbon("Combine")


def a_dialog_waits():
    p = s.panel()
    h.check("Combine dialog open", p is not None and p.title == "Combine", p)
    s.no_popups("Combine")
    if p is not None:
        h.check("target box takes the first click", p.active == "target", p.active)
        h.check("hint says what to click", "target" in p.info.text().lower(), p.info.text())


def a_click_target():
    h.click(V(10, 15, 10))


def a_click_tool():
    p = s.panel()
    if p is not None:
        h.check("Body1 is the target", p.options["target"] is body1(), p.options["target"])
        h.check("tool box active now", p.active == "tools", p.active)
    h.click(V(60, 15, 10))


def a_preview():
    p = s.panel()
    h.check("Body2 is a tool", p is not None and p.options["tools"] == [body2()], p and p.options)
    h.check("preview joins: 21000", s.close(s.volume(body1()), 21000), s.volume(body1()))
    h.check("tool still shown while the dialog is open", s.shown(body2()))
    h.shot("A-preview")


def a_ok():
    h.task_button("OK")


def a_joined():
    h.check("dialog closed", s.panel() is None)
    h.check("Body1 = 21000", s.close(s.volume(body1()), 21000), s.volume(body1()))
    h.check("one block: 6 faces", len(body1().Shape.Faces) == 6, len(body1().Shape.Faces))
    h.check("Body2 used up (hidden)", not s.shown(body2()))
    tree = s.browser()
    h.check(
        "Body2 is out of the browser, like Fusion",
        tree.row(body2().Label) is None,
        tree.labels(),
    )
    h.check("one Combine step", len(combines()) == 1, combines())
    h.check("timeline shows the Combine", s.timeline_title_of(combines()[0]) is not None)
    h.shot("A-joined")


def a_undo():
    s.undo()


def a_undone():
    h.check("undo: Body1 = 12000", s.close(s.volume(body1()), 12000), s.volume(body1()))
    h.check("undo: no Combine", not combines(), combines())


def a_undone_view():
    h.check("undo: Body2 shown again", s.shown(body2()))
    tree = s.browser()
    h.check("undo: Body2 back in the browser", tree.row(body2().Label) is not None, tree.labels())


def a_redo():
    s.redo()


def a_redone():
    h.check("redo: Body1 = 21000", s.close(s.volume(body1()), 21000), s.volume(body1()))


def a_redone_view():
    h.check("redo: Body2 hidden again", not s.shown(body2()))


# -- B ----------------------------------------------------------------------------------------
def b_edit():
    s.timeline_double_click(combines()[0])


def b_choose_cut():
    p = s.panel()
    h.check("edit dialog open", p is not None and p.editing, p)
    if p is not None:
        h.check("edit shows the target", p.options["target"] is body1())
        h.check("edit shows the tool", p.options["tools"] == [body2()])
        b.choose(p.operation, "Cut")


def b_preview():
    h.check("cut preview: 9000", s.close(s.volume(body1()), 9000), s.volume(body1()))
    h.shot("B-cut")


def b_ok():
    h.task_button("OK")


def b_done():
    h.check("cut: 9000", s.close(s.volume(body1()), 9000), s.volume(body1()))
    h.check("still one Combine step", len(combines()) == 1, combines())


def b_done_view():
    h.check("Body2 still used up", not s.shown(body2()))


# -- C ----------------------------------------------------------------------------------------
def c_edit():
    s.timeline_double_click(combines()[0])


def c_keep_tools():
    p = s.panel()
    if h.check("edit dialog open", p is not None):
        s.toggle(p.keep_tools)
        h.check("Keep Tools ticked", p.keep_tools.isChecked())


def c_ok():
    h.task_button("OK")


def c_kept():
    h.check("kept tools: Body1 = 9000", s.close(s.volume(body1()), 9000), s.volume(body1()))


def c_kept_view():
    h.check("kept tools: Body2 shown", s.shown(body2()))
    h.check("Body2 intact (12000)", s.close(s.volume(body2()), 12000), s.volume(body2()))


def c_edit_again():
    s.timeline_double_click(combines()[0])


def c_intersect():
    p = s.panel()
    if h.check("edit dialog open", p is not None):
        b.choose(p.operation, "Intersect")


def c_intersect_preview():
    h.check("intersect preview: 3000", s.close(s.volume(body1()), 3000), s.volume(body1()))


def c_cancel():
    h.task_button("Cancel")


def c_cancelled():
    h.check("Cancel: dialog closed", s.panel() is None)
    h.check("Cancel: Body1 back to 9000", s.close(s.volume(body1()), 9000), s.volume(body1()))
    h.check("Cancel: still Cut", combines()[0].Operation == "Cut", combines()[0].Operation)


def c_cancelled_view():
    h.check("Cancel: Body2 still shown (kept)", s.shown(body2()))


# -- D ----------------------------------------------------------------------------------------
def d_select_body2():
    h.fit()
    h.click(V(60, 15, 10))


def d_open():
    h.ribbon("Combine")


def d_target_taken():
    p = s.panel()
    h.check("dialog open", p is not None)
    if p is not None:
        h.check("preselected Body2 is the target", p.options["target"] is body2(), p.options)
        h.check("tool box waits", p.active == "tools", p.active)


def d_click_body1():
    h.click(V(10, 15, 10))


def d_ok():
    p = s.panel()
    if p is not None:
        h.check("Body1 is the tool", p.options["tools"] == [body1()], p.options)
    h.task_button("OK")


def d_done():
    h.check("second Combine: Body2 = 21000", s.close(s.volume(body2()), 21000), s.volume(body2()))
    h.check("two Combine steps", len(combines()) == 2, combines())
    h.check("one block: 6 faces", len(body2().Shape.Faces) == 6, len(body2().Shape.Faces))


def d_done_view():
    h.check("Body1 used up", not s.shown(body1()))
    h.shot("D-second-combine")


# -- E ----------------------------------------------------------------------------------------
def e_undo():
    s.undo()


def e_open():
    h.check("undo D: Body2 = 12000", s.close(s.volume(body2()), 12000), s.volume(body2()))
    h.click_empty()
    h.fit()
    h.ribbon("Combine")


def e_target():
    h.click(V(60, 15, 10))  # Body2


def e_tool():
    h.click(V(10, 15, 10))  # Body1


def e_new_body():
    p = s.panel()
    if h.check("dialog open", p is not None):
        s.toggle(p.new_body)


def e_ok():
    h.task_button("OK")


def e_done():
    found = s.bodies()
    h.check("a third body", len(found) == 3, [x.Label for x in found])
    if len(found) == 3:
        h.check("new body = 21000", s.close(s.volume(found[2]), 21000), s.volume(found[2]))
    h.check("Body2 untouched", s.close(s.volume(body2()), 12000), s.volume(body2()))


def e_done_view():
    found = s.bodies()
    h.check("Body1 and Body2 used up", not s.shown(body1()) and not s.shown(body2()))
    if len(found) == 3:
        h.check("new body shown", s.shown(found[2]))
    h.shot("E-new-body")


def e_undo_new_body():
    s.undo()


def e_undone():
    h.check("undo: two bodies", len(s.bodies()) == 2, [x.Label for x in s.bodies()])


def e_undone_view():
    h.check("undo: both shown", s.shown(body1()) and s.shown(body2()))


# -- G ----------------------------------------------------------------------------------------
def g_both():
    h.click_empty()
    h.fit()
    h.click(V(60, 15, 10))  # Body2
    h.click(V(10, 15, 10), QtCore.Qt.ShiftModifier)  # Body1


def ok_before_the_preview(operation=None):
    from fission180 import combine_ui

    panel = combine_ui.CombinePanel
    panel.PREVIEW_MS, soon = 3600000, panel.PREVIEW_MS  # (it never comes by itself here)
    try:
        h.ribbon("Combine")
        p = s.panel()
        if h.check("dialog open", p is not None):
            ok = p.options["target"] is body2() and p.options["tools"] == [body1()]
            h.check("both bodies are taken", ok, p.options)
            if operation:
                b.choose(p.operation, operation)
            h.check("no preview yet", p.target is None and p._timer.isActive(), p.target)
        h.task_button("OK")
    finally:
        panel.PREVIEW_MS = soon


def g_ok():
    ok_before_the_preview()


def g_made():
    h.check("OK before the preview: closed", s.panel() is None)
    h.check("and joined: 21000", s.close(s.volume(body2()), 21000), s.volume(body2()))
    h.check("one more Combine", len(combines()) == 2, combines())
    s.undo()


def g_undone():
    h.check("one undo step: Body2 = 12000", s.close(s.volume(body2()), 12000), s.volume(body2()))
    h.check("one Combine left", len(combines()) == 1, combines())


def g_cannot():
    ok_before_the_preview("Intersect")


def g_said():
    p = s.panel()
    if h.check("OK before a preview that fails: the dialog stays", p is not None):
        h.check("and says why", "overlap" in p.message.text().lower(), p.message.text())
    h.press(QtCore.Qt.Key_Escape)


# -- H ----------------------------------------------------------------------------------------
def half_way(then, there=None):
    """Combine with both bodies picked, `then(the dialog)` when four pieces of the preview are done, or once there(the
    dialog) is true: it waits there."""
    from fission180 import boolean_guard, piecewise

    turns, run = piecewise.in_turns, boolean_guard.run.pieces
    state["runs"], done, gate = [], [], {"open": False}

    def each(pieces, **_options):
        for piece in pieces:
            done.append(piece)
            yield
            while (len(done) == 4 if there is None else there(s.panel())) and not gate["open"]:
                yield

    def counted(*args, **options):
        state["runs"].append(args[2])
        return run(*args, **options)

    piecewise.in_turns, boolean_guard.run.pieces = each, counted
    try:
        state["undos"] = App.ActiveDocument.UndoCount
        h.ribbon("Combine")
        p = s.panel()
        if h.check("dialog open", p is not None):
            if there is None:
                h.wait_for(lambda: len(done) == 4, "four pieces of the preview")
                h.check("half way: no step yet", p._work is not None and p.target is None, p.target)
            else:
                h.wait_for(lambda: there(p), "the step alone to be computed")
                h.check("half way: more to do", p._work is not None, p._work)
            gate["open"] = True
            then(p)
    finally:
        piecewise.in_turns, boolean_guard.run.pieces = turns, run


def h_escape():
    half_way(lambda p: h.press(QtCore.Qt.Key_Escape))


def h_escaped():
    h.check("Esc half way: closed", s.panel() is None)
    h.check("no Combine made", len(combines()) == 1, combines())
    h.check("no undo step", App.ActiveDocument.UndoCount == state["undos"], App.ActiveDocument.UndoCount)
    h.check("both bodies as they were", s.close(s.volume(body2()), 12000) and s.shown(body1()), s.volume(body2()))


def h_ok():
    half_way(lambda p: h.task_button("OK"))


def h_made():
    h.check("OK half way: closed", s.panel() is None)
    h.check("joined: 21000", s.close(s.volume(body2()), 21000), s.volume(body2()))
    h.check("the bodies combined once", state["runs"] == ["join"], state["runs"])
    s.undo()


def h_undone():
    h.check("one undo step: Body2 = 12000", s.close(s.volume(body2()), 12000), s.volume(body2()))


def h_alone():
    half_way(lambda p: None)


def h_came():
    p = s.panel()
    if h.check("left alone: the dialog is open", p is not None):
        h.check("the preview has come: 21000", s.close(s.volume(body2()), 21000), s.volume(body2()))
        b.choose(p.operation, "Intersect")


def h_other():
    p = s.panel()
    h.check("another operation: its own answer", "overlap" in p.message.text().lower(), p.message.text())
    h.press(QtCore.Qt.Key_Escape)


# -- I ----------------------------------------------------------------------------------------
def step_alone(p):
    """The Combine is computed, and its body has not taken the result yet."""
    step = p.target
    return step is not None and "Touched" not in step.State and not step.Shape.isNull() and is_as_it_was()


def is_as_it_was():
    return s.close(s.volume(body2()), 12000)


def held():
    from fission180 import held_picture

    return [name for one in held_picture._holding for name in one._still]


def look_there(p):
    h.check("the step alone: joined", s.close(p.target.Shape.Volume, 21000), p.target.Shape.Volume)
    h.check("... its body waits", is_as_it_was() and "Touched" in body2().State, body2().State)
    h.check("... and keeps its picture", held() == [body2().Name], held())


def i_ok():
    half_way(lambda p: (look_there(p), h.task_button("OK")), step_alone)


def i_made():
    h_made()
    h.check("the view shows what there is", not held(), held())


def i_escape():
    half_way(lambda p: (look_there(p), h.press(QtCore.Qt.Key_Escape)), step_alone)


def i_escaped():
    h_escaped()
    h.check("the view shows what there is", not held(), held())


def i_other():
    half_way(lambda p: (look_there(p), b.choose(p.operation, "Intersect")), step_alone)


def i_and_back():
    p = s.panel()
    if h.check("another operation there: the dialog is open", p is not None):
        h.check("its own answer", "overlap" in p.message.text().lower(), p.message.text())
        b.choose(p.operation, "Join")


def i_came():
    p = s.panel()
    if h.check("and back: the dialog is open", p is not None):
        h.check("the preview: 21000", s.close(s.volume(body2()), 21000), s.volume(body2()))
        h.check("without a complaint", not p.message.text(), p.message.text())
        h.check("the view shows it", not held(), held())
    h.press(QtCore.Qt.Key_Escape)


# -- F ----------------------------------------------------------------------------------------
def f_open():
    h.click_empty()
    h.fit()
    h.ribbon("Combine")


def f_target():
    h.click(V(10, 15, 10))


def f_tool():
    h.click(V(60, 15, 10))


def f_intersect():
    p = s.panel()
    if h.check("dialog open", p is not None):
        b.choose(p.operation, "Intersect")


def f_reason_shown():
    p = s.panel()
    if h.check("dialog open", p is not None):
        text = p.message.text()
        h.check("the reason is in the dialog", "overlap" in text.lower(), text)
    h.shot("F-intersect-error")


def f_ok_refused():
    h.task_button("OK")


def f_still_open():
    h.check("OK refused: dialog still open", s.panel() is not None)
    s.no_popups("OK on a failing Combine")


def f_escape():
    h.press(QtCore.Qt.Key_Escape)


def f_cancelled():
    h.check("Esc closed the dialog", s.panel() is None)
    h.check("Esc: Body1 = 9000", s.close(s.volume(body1()), 9000), s.volume(body1()))
    h.check("Esc: one Combine", len(combines()) == 1, combines())


h.run(
    "bodies_combine",
    [s.new_design("Combine")]
    + s.box_steps("body1", (0, 0, 40, 30), 10, V(6, -6, 0))
    + s.box_steps("body2", (30, 0, 70, 30), 10, V(6, -6, 0), new_body=True)
    + [
        a_open_nothing_selected,
        a_dialog_waits,
        a_click_target,
        a_click_tool,
        a_preview,
        a_ok,
        a_joined,
        a_undo,
        a_undone,
        a_undone_view,
        a_redo,
        a_redone,
        a_redone_view,
        b_edit,
        b_choose_cut,
        b_preview,
        b_ok,
        b_done,
        b_done_view,
        c_edit,
        c_keep_tools,
        c_ok,
        c_kept,
        c_kept_view,
        c_edit_again,
        c_intersect,
        c_intersect_preview,
        c_cancel,
        c_cancelled,
        c_cancelled_view,
        d_select_body2,
        d_open,
        d_target_taken,
        d_click_body1,
        d_ok,
        d_done,
        d_done_view,
        e_undo,
        e_open,
        e_target,
        e_tool,
        e_new_body,
        e_ok,
        e_done,
        e_done_view,
        e_undo_new_body,
        e_undone,
        e_undone_view,
        g_both,
        g_ok,
        g_made,
        g_undone,
        g_both,
        g_cannot,
        g_said,
        g_both,
        h_escape,
        h_escaped,
        g_both,
        h_ok,
        h_made,
        h_undone,
        g_both,
        h_alone,
        h_came,
        h_other,
        g_both,
        i_ok,
        i_made,
        h_undone,
        g_both,
        i_escape,
        i_escaped,
        g_both,
        i_other,
        i_and_back,
        i_came,
        f_open,
        f_target,
        f_tool,
        f_intersect,
        f_reason_shown,
        f_ok_refused,
        f_still_open,
        f_escape,
        f_cancelled,
    ],
    paced_by="state",
)
