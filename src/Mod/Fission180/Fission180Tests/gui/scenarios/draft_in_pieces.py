# SPDX-License-Identifier: LGPL-2.1-or-later
"""A long draft leaves the window alive: it is made piece by piece, a little in each turn of the event loop, and the
design is touched once it is there (draft_ui._worked_out, piecewise).

A half ellipse 30 x 8 extruded 10, its curved wall drafted: no long draft, but here every piece is a turn of its own,
so what a person does in between is done between two pieces: another angle typed, OK, Cancel. Counted is how often a
draft is begun and how often one is finished, never the time."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
WALL = V(0, -8, 5)  # on the curved wall, toward the person
NEVER = 8.0  # refused in this scenario, and no smaller angle is looked for
REFUSED = "This draft is refused, for the test."
s = {"turns": 0, "during": None}
count = {"begun": 0, "ended": 0, "at once": 0}


def profile(sketch):
    import Part

    ellipse = Part.Ellipse(V(0, 0, 0), 15, 8)
    sketch.addGeometry(Part.ArcOfEllipse(ellipse, math.pi, 2.0 * math.pi))
    sketch.addGeometry(Part.LineSegment(V(-15, 0, 0), V(15, 0, 0)))
    App.ActiveDocument.recompute()


def listen():
    """Each piece a turn of its own; the drafts counted; s["during"]() once between two pieces."""
    from fission180 import draft_ui, drafting, piecewise

    draft_ui.AT_ONCE = 0.0
    made = drafting._draft_shape.pieces

    def counted(shape, names, spec):
        count["begun"] += 1
        if s.pop("breaks", False):
            raise RuntimeError("not a refusal, for the test")
        found = yield from made(shape, names, spec)
        if spec["angle"] == NEVER:
            raise drafting.DraftError(REFUSED)
        count["ended"] += 1
        return found

    drafting._draft_shape.pieces = counted
    pieces_of = drafting.draft_shape.pieces

    def piece_by_piece(*args):
        s["in pieces"] = True
        try:
            return (yield from pieces_of(*args))
        finally:
            s["in pieces"] = False

    drafting.draft_shape.pieces = piece_by_piece

    def one_by_one(pieces, **_turn):
        for _piece in pieces:
            s["turns"] += 1
            during = s["during"]
            if during is not None and s["turns"] >= 3:
                s["during"] = None
                _soon(during)
            yield

    piecewise.in_turns = one_by_one


def _soon(fn):
    from PySide import QtCore

    QtCore.QTimer.singleShot(0, fn)


def volume():
    return h.body().Shape.Volume


def wanted(angle):
    """The same draft of the same part in one go."""
    from fission180 import drafting

    p = sd.draft_panel()
    base = p.base if p is not None else sd.features(None, "Draft")[0].BaseFeature
    spec = {
        "type": "fixed",
        "pull": V(0, 0, 1),
        "sides": "one",
        "angle": float(angle),
        "angle2": float(angle),
        "relative": False,
        "plane": (V(), V(0, 0, 1)),
        "curves": None,
        "sweeps": [],
    }
    return drafting._draft_shape(base.Shape, s["names"], spec).Volume


def near(value, want):
    return abs(value - want) <= 1e-6 * abs(want)


def start(what, during=None):
    s.update(turns=0, during=during, seen=None)
    s["before"] = dict(count)
    s["what"] = what


def since():
    return count["begun"] - s["before"]["begun"], count["ended"] - s["before"]["ended"]


def look():
    """Between two pieces: what the person sees, and that the design is as it was."""
    p = sd.draft_panel()
    s["seen"] = (p.limit_label.text(), volume(), p._work is not None and not p._work.done)


def rest_while_held(p):
    """Seconds without a move after which a handle that is held starts the next preview."""
    from fission180 import taskui

    held, taskui.button_held = taskui.button_held, lambda: True
    try:
        return round(p._rest_needed(), 6)
    finally:
        taskui.button_held = held


def ribbon_draft():
    s["base"] = volume()
    listen()
    Gui.Selection.clearSelection()
    sd.modify_menu("Draft")


def click_xy():
    h.fit()
    pl.click_square("XY_Plane")


def click_wall():
    p = sd.draft_panel()
    h.check("XY picked", p is not None and p.plane_ref is not None and p.active == "faces")
    start("the first preview", look)
    h.fit()
    h.click(WALL)


def first_preview():
    p = sd.draft_panel()
    s["names"] = list(p.names())
    h.check("the curved wall is taken", len(s["names"]) >= 1, s["names"])
    text, was, at_work = s["seen"] or ("", 0.0, False)
    h.check("the window lives between the pieces", s["turns"] >= 5 and at_work, s["turns"])
    h.check("the dialog says what it does", text == "Working out the drafted walls…", text)
    h.check("the design is as it was meanwhile", near(was, s["base"]), (was, s["base"]))
    h.check("the draft was made once", since() == (1, 1), since())
    h.check("the words are gone", p.limit_label.text() == "", p.limit_label.text())
    h.check("the preview is that draft", near(volume(), wanted(1)), (volume(), wanted(1)))
    start("another angle in between", lambda: sd.type_into(p.angle.widget, "4"))
    sd.type_into(p.angle.widget, "6")


def another_angle():
    p = sd.draft_panel()
    h.check("the angle typed last", abs(p.angle.value() - 4.0) < 1e-9, p.angle.value())
    h.check("the one before was dropped, not finished", since() == (2, 1), since())
    h.check("the preview has the last one", near(volume(), wanted(4)), (volume(), wanted(4)))
    rest = rest_while_held(p)
    h.check("a short stop of the hand starts no such draft: it rests as after a slow one", rest == 0.45, rest)
    start("back to an angle that is known")
    sd.type_into(p.angle.widget, "1")


def known_angle():
    h.check("an angle asked for again is not made again", since() == (0, 0), since())
    h.check("and is shown", near(volume(), wanted(1)), volume())
    from fission180 import draft_ui

    s.update(breaks=True, said=[], warn=draft_ui.warn)
    draft_ui.warn = s["said"].append  # (expected here: read in the next step)
    sd.type_into(sd.draft_panel().angle.widget, "6")


def gone_wrong():
    from fission180 import draft_ui

    draft_ui.warn = s["warn"]
    p = sd.draft_panel()
    h.check("pieces that go wrong are written down once", len(s["said"]) == 1, s["said"])
    h.check("pieces that go wrong leave the draft to the step", near(volume(), wanted(6)), volume())
    start("a refusal", lambda: s.update(seen=p.message.text()))
    sd.type_into(p.angle.widget, "8")


def refused():
    p = sd.draft_panel()
    h.check("nothing is said of a refusal while it is worked on", s["seen"] == "", s["seen"])
    h.check("then it is", REFUSED in p.message.text(), p.message.text())

    def then_ok():
        h.task_button("OK")
        s["seen"] = (p.limit_label.text(), bool(Gui.Control.activeDialog()))

    start("OK in between", then_ok)
    sd.type_into(p.angle.widget, "5")


def after_ok():
    text, was_open = s["seen"] or ("", False)
    h.check("OK waits for it with the dialog open", was_open)
    h.check("and says so", text.endswith("The dialog closes when they are done."), text)
    h.check("then it is closed", not Gui.Control.activeDialog())
    h.check("nothing was begun again", since() == (1, 1), since())
    steps = sd.features(None, "Draft")
    h.check("one Draft step", len(steps) == 1, steps)
    h.check("drafted 5 deg", near(volume(), wanted(5)), (volume(), wanted(5)))
    s["five"] = volume()
    h.shot("1-ok")


def edit_from_timeline():
    start("the dialog opens on it")
    sd.timeline_double_click("Draft 1")


def edit_open():
    p = sd.draft_panel()
    h.check("the dialog is open on the step", p is not None and p.editing)
    h.check("opening it makes no draft", since() == (0, 0), since())
    h.check("and leaves the step", near(volume(), s["five"]), volume())
    start("Cancel in between", lambda: h.task_button("Cancel"))
    sd.type_into(p.angle.widget, "7")


def after_cancel():
    h.check("Cancel closes at once", not Gui.Control.activeDialog())
    h.check("what was begun is dropped", since() == (1, 0), since())
    h.check("the step is as it was", near(volume(), s["five"]), volume())
    from fission180 import value_limits

    h.check("nothing goes on", not value_limits.working())


def edit_again():
    sd.timeline_double_click("Draft 1")


def ok_taken_back():
    p = sd.draft_panel()

    def ok_then_another():
        h.task_button("OK")
        sd.type_into(p.angle.widget, "2")

    start("OK, then another angle", ok_then_another)
    sd.type_into(p.angle.widget, "3")


def still_open():
    p = sd.draft_panel()
    h.check(
        "a value typed after OK keeps the dialog open", p is not None and Gui.Control.activeDialog()
    )
    h.check("with that value", near(volume(), wanted(2)), (volume(), wanted(2)))

    def another_command():
        from fission180 import commands

        s["seen"] = commands.finish_open_dialog()

    start("another command starts", another_command)
    sd.type_into(p.angle.widget, "4.5")


def finished_for_another():
    h.check("another command that starts finishes it at once", s["seen"] is True, s["seen"])
    h.check("and keeps the draft", near(volume(), wanted(4.5)), (volume(), wanted(4.5)))
    h.check("without beginning again", since() == (1, 1), since())
    s["five"] = volume()


def edit_once_more():
    sd.timeline_double_click("Draft 1")


def too_steep():
    from fission180 import drafting

    p = sd.draft_panel()
    made = drafting._draft_shape.pieces

    def told(*args):
        if not s.get("in pieces"):
            count["at once"] += 1
        return (yield from made(*args))

    drafting._draft_shape.pieces = told
    start("the search for the steepest angle")
    sd.type_into(p.angle.widget, "60")


def held():
    p = sd.draft_panel()
    angle = s["held"] = p.options.get("angle", 0.0)
    h.check("60 is held at the steepest angle that fits", 5.0 < angle < 60.0, angle)
    h.check(
        "every angle tried went in pieces",
        count["at once"] == 0 and since()[0] > 3,
        (count, since()),
    )
    h.check("no error", p.message.text() == "", p.message.text())
    h.task_button("Cancel")


def cancelled():
    h.check("the step is as it was", near(volume(), s["five"]), volume())
    sd.timeline_double_click("Draft 1")


def too_steep_and_ok():
    p = sd.draft_panel()
    start("OK while it is searched", lambda: h.task_button("OK"))
    sd.type_into(p.angle.widget, "60")


def end():
    h.check("OK takes the angle held and closes", not Gui.Control.activeDialog())
    h.check("which is the same", near(volume(), wanted(s["held"])), (volume(), wanted(s["held"])))
    h.check("all of it in pieces", count["at once"] == 0, count)
    h.check("one Draft step", len(sd.features(None, "Draft")) == 1)
    h.check("no errors in the Report view", not sd.report_errors(), sd.report_errors())


h.run(
    "draft_in_pieces",
    b.box_steps("DraftInPieces", profile=profile)
    + [
        ribbon_draft,
        click_xy,
        click_wall,
        first_preview,
        another_angle,
        known_angle,
        gone_wrong,
        refused,
        after_ok,
        edit_from_timeline,
        edit_open,
        after_cancel,
        edit_again,
        ok_taken_back,
        still_open,
        finished_for_another,
        edit_once_more,
        too_steep,
        held,
        cancelled,
        too_steep_and_ok,
        end,
    ],
    paced_by="state",
)
