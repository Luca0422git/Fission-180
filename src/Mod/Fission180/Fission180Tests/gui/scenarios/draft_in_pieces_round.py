# SPDX-License-Identifier: LGPL-2.1-or-later
"""A round post with a bar out of its side, the post drafted: FreeCAD's own Draft is tried first, and where it
refuses the part around the wall is put together anew (draft_cells), which takes seconds. None of it may hold up the
window: not the preview, not the search for the steepest angle, and Cancel stops it between two pieces.

Every piece is a turn of its own here (as in draft_in_pieces). Counted is how often such a draft is begun and how
often one is made in one go, never the time. The volumes are those of a cone and a bar put together."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import draft_perf_parts as parts
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
POST = [
    {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"circle": [0, 0, 8]}]},
    {"op": "extrude", "id": "e1", "profile": "s1", "distance": 20},
    {"op": "sketch", "id": "s2", "plane": "YZ", "geometry": [{"circle": [0, 15, 3]}]},
    {"op": "extrude", "id": "e2", "profile": "s2", "distance": 20},
]
s = {"turns": 0, "during": None, "at once": 0}
count = {"anew": 0, "at once": 0}


def exact(angle):
    """The post opened by -`angle` degrees from the floor up, and the bar."""
    import Part

    wide = 8.0 + 20.0 * math.tan(math.radians(-angle))
    return Part.makeCone(8, wide, 20).fuse(Part.makeCylinder(3, 20, V(0, 0, 15), V(1, 0, 0))).Volume


def listen():
    """Each piece a turn of its own; s["during"]() once between two pieces; what is made in one go is counted."""
    from fission180 import draft_cells, draft_ui, piecewise

    draft_ui.AT_ONCE = 0.0
    finish, made = piecewise.finish, draft_cells.draft.pieces

    def told(pieces):
        s["at once"] += 1
        try:
            return finish(pieces)
        finally:
            s["at once"] -= 1

    def counted(*args):
        count["anew"] += 1
        if s["at once"]:
            count["at once"] += 1
        return (yield from made(*args))

    def one_by_one(pieces, **_turn):
        for _piece in pieces:
            s["turns"] += 1
            during = s["during"]
            if during is not None and s["turns"] >= 3:
                s["during"] = None
                _soon(during)
            yield

    piecewise.finish = told
    draft_cells.draft.pieces = counted
    piecewise.in_turns = one_by_one


def _soon(fn):
    from PySide import QtCore

    QtCore.QTimer.singleShot(0, fn)


def start(during=None):
    s.update(turns=0, during=during, seen=None, before=count["anew"])


def volume():
    return h.body().Shape.Volume


def near(value, want):
    return abs(value - want) <= 1e-5 * want


def look():
    """Between two pieces: what the person sees."""
    p = sd.draft_panel()
    s["seen"] = (p.limit_label.text(), p._work is not None and not p._work.done, p.message.text())


def build():
    doc = App.newDocument("DraftInPiecesRound")
    Gui.activateWorkbench("Fission180Workbench")
    parts.build(doc, POST)
    h.fit()


def ribbon_draft():
    listen()
    Gui.Selection.clearSelection()
    sd.modify_menu("Draft")


def click_xy():
    h.fit()
    pl.click_square("XY_Plane")


def click_post():
    h.fit()
    h.click(V(8 * math.cos(math.radians(-45)), 8 * math.sin(math.radians(-45)), 5))


def picked():
    p = sd.draft_panel()
    h.check("the post's side is taken", p is not None and len(p.names()) == 1, p and p.names())
    h.check("1 degree is FreeCAD's own Draft: nothing put together", count["anew"] == 0, count)
    start(look)
    sd.type_into(p.angle.widget, "-33")


def out_33():
    from fission180 import drafting

    p = sd.draft_panel()
    text, at_work, message = s["seen"] or ("", False, "")
    h.check("the window lives between the pieces", s["turns"] >= 5 and at_work, s["turns"])
    h.check("the dialog says what it does", text == "Working out the drafted walls…", text)
    h.check("and nothing of a refusal", message == "", message)
    h.check("put together once", count["anew"] - s["before"] == 1, count)
    h.check("not in one go", count["at once"] == 0, count)
    h.check("the words are gone", p.limit_label.text() == "", p.limit_label.text())
    h.check("no error", p.message.text() == "", p.message.text())
    h.check("the step is Fission 180's own", drafting.is_own(p.target), p.target and p.target.TypeId)
    h.check("the post and the bar, exactly", near(volume(), exact(-33)), (volume(), exact(-33)))
    start()
    sd.type_into(p.angle.widget, "-35")  # (near, so that few angles have to be tried)


def held():
    p = sd.draft_panel()
    angle = s["held"] = p.options.get("angle", 0.0)
    h.check("-35 is held at the steepest that fits", -35.0 < angle < -33.0, angle)
    h.check("several angles were tried", count["anew"] - s["before"] >= 3, count)
    h.check("none in one go", count["at once"] == 0, count)
    h.check("no error", p.message.text() == "", p.message.text())
    h.check("the preview is that angle", near(volume(), exact(angle)), (volume(), exact(angle)))
    h.shot("1-held")
    h.task_button("OK")


def after_ok():
    h.check("the dialog is closed", not Gui.Control.activeDialog())
    h.check("one Draft step", len(sd.features(None, "Draft")) == 1, sd.features(None, "Draft"))
    h.check("OK keeps the angle held", near(volume(), exact(s["held"])), volume())
    h.check("OK made nothing in one go", count["at once"] == 0, count)
    s["kept"] = volume()


def edit():
    sd.timeline_double_click("Draft 1")


def search_and_cancel():
    p = sd.draft_panel()
    h.check("the dialog is open on the step", p is not None and p.editing)
    start(lambda: h.task_button("Cancel"))
    sd.type_into(p.angle.widget, "-50")


def cancelled():
    from fission180 import value_limits

    h.check("it was at work when Cancel was pressed", s["turns"] >= 3 and s["during"] is None, s["turns"])
    h.check("Cancel closes the dialog", not Gui.Control.activeDialog())
    h.check("no further angle was begun", count["anew"] - s["before"] <= 1, count)
    h.check("nothing goes on", not value_limits.working())
    h.check("the step is as it was", near(volume(), s["kept"]), (volume(), s["kept"]))
    h.check("nothing was made in one go", count["at once"] == 0, count)
    h.check("no errors in the Report view", not sd.report_errors(), sd.report_errors())


h.run(
    "draft_in_pieces_round",
    [
        build,
        ribbon_draft,
        click_xy,
        click_post,
        picked,
        out_33,
        held,
        after_ok,
        edit,
        search_and_cancel,
        cancelled,
    ],
    paced_by="state",
)
