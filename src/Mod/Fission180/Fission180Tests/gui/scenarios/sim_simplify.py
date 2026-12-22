# SPDX-License-Identifier: LGPL-2.1-or-later
"""SIMULATION > SETUP > SIMPLIFY > Simplify with real clicks, on the bracket (two holes made
by their own steps) with a block beside it.

A  The dialog lists both bodies and the bracket's steps; a tick on the first hole's step: its
   wall turns red, one face is taken off; Cancel leaves nothing.
B  Find with 8 mm picks both holes' walls; the block is unticked; OK: the study's bracket has
   no holes, the design's has, the block is out, a Simplify row stands under the study.
C  One Undo takes it all back, Redo brings it again.
D  Double-click on the row: the dialog with the same picks; a face that cannot go is refused in
   words; clicked away again; Clear, OK: the row goes.
E  Replace with Primitives: a click on the bracket; a Box as big as it; Cylinder shows its
   axis, Box again; 200 typed as its length: the message says how much more it weighs; OK. The
   study's bracket is a box, the row says so. The command again on the bracket: the same sizes.
F  Simplify lists it; unticked, OK: the bracket is itself again.
"""

from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as s

state = {}


def start():
    s.block(s.doc(), "Block", (20, 20, 20), (120, 0, 0))
    s.sim().create_study(s.doc())
    h.fit()
    s.workspace("Simulation")


def panel():
    from fission180 import simulation_simplify_ui

    p = simulation_simplify_ui.SimplifyPanel.last
    return p if p is not None and not p._closed else None


def simp():
    from fission180 import simulation_simplify

    return simulation_simplify


def taken_off():
    from fission180 import simulation_glyphs

    return simulation_glyphs.preview_count()


def tick(name, text):
    """Click the box of a list's row, as a person does."""
    from Fission180Tests.gui import dialog_input as w

    widget = s.panel_field(name, QtWidgets.QListWidget)
    if not h.check("%s in the dialog" % name, widget is not None):
        return
    found = [widget.item(i) for i in range(widget.count()) if widget.item(i).text().startswith(text)]
    if not h.check("%s in the list" % text, bool(found), [widget.item(i).text() for i in range(widget.count())]):
        return
    widget.scrollToItem(found[0])
    style = QtWidgets.QStyleOptionViewItem()
    style.initFrom(widget)
    style.rect = widget.visualItemRect(found[0])
    style.features |= QtWidgets.QStyleOptionViewItem.HasCheckIndicator
    box = widget.style().subElementRect(
        QtWidgets.QStyle.SE_ItemViewItemCheckIndicator, style, widget
    )
    before = found[0].checkState()
    from PySide6 import QtTest

    QtTest.QTest.mouseClick(
        widget.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, box.center()
    )
    h.check("%s: the click ticked it" % text, found[0].checkState() != before)


def shape():
    return simp().shape_of(s.active_study(), s.body("Bracket"))


# -- A ------------------------------------------------------------------------------------------
def a_open():
    state["faces"] = len(s.body("Bracket").Shape.Faces)
    h.ribbon("Simplify")


def a_tick():
    if not h.check("Simplify opened", panel() is not None):
        return
    steps = panel().step_list
    state["step"] = next(
        steps.item(i).text() for i in range(steps.count()) if "Hole" in steps.item(i).text()
    )
    tick("Fission180Sim_steps_list", state["step"])


def a_red():
    h.check("one face, red", taken_off() == 1 and s.message() == "1 face taken off.", (taken_off(), s.message()))
    s.cancel()


# -- B ------------------------------------------------------------------------------------------
def b_open():
    h.check("Cancel leaves nothing", simp().item_of(s.active_study()) is None)
    h.ribbon("Simplify")


def b_find():
    s.type_in("Fission180Sim_small", "8 mm")
    s.click_widget(s.panel_field("Fission180Sim_find_small"))


def b_untick():
    h.check("both holes found", len(panel().faces) == 2 and taken_off() == 2, panel().faces)
    tick("Fission180Sim_bodies_list", "Block")


def b_ok():
    h.shot("dialog")
    s.ok()


def b_made():
    study = s.active_study()
    h.check("no holes in the study", len(shape().Faces) == state["faces"] - 2, len(shape().Faces))
    h.check("the design keeps them", len(s.body("Bracket").Shape.Faces) == state["faces"])
    names = [b.Label for b in s.sim().study_bodies(study)]
    h.check("the block is out", names == ["Bracket"], names)
    h.check("a row in the browser", "Simplify" in s.browser_labels(), s.browser_labels())
    h.check("still drawn red", s.glyph_counts().get("simplify") == 2, s.glyph_counts())
    s.undo()


def c_undone():
    study = s.active_study()
    h.check("one Undo: the holes are back", len(shape().Faces) == state["faces"])
    h.check("and the block", len(s.sim().study_bodies(study)) == 2)
    h.check("the row went", "Simplify" not in s.browser_labels())
    s.redo()


# -- D ------------------------------------------------------------------------------------------
def d_open():
    h.check("Redo: gone again", len(shape().Faces) == state["faces"] - 2)
    s.double_click_row("Simplify")


def d_more():
    if not h.check("the dialog again", panel() is not None and len(panel().faces) == 2):
        return
    bracket = s.body("Bracket")
    state["top"] = s.arm_top(bracket)
    s.click_face(bracket, state["top"])


def d_refused():
    h.check("refused in words", "cannot take" in s.message(), s.message())
    s.ok()


def d_clear():
    h.check("OK keeps the dialog open", panel() is not None)
    s.click_widget(panel().field.clear)


def d_ok():
    h.check("nothing left", panel().faces == [] and s.message() == "", s.message())
    s.ok()


def d_gone():
    h.check("the row went", simp().item_of(s.active_study()) is None)
    h.check("the block stays out", len(s.sim().study_bodies(s.active_study())) == 1)
    s.menu_item("SIMPLIFY", "Replace with Primitives")


# -- E ------------------------------------------------------------------------------------------
def replace():
    from fission180 import simulation_primitives_ui

    p = simulation_primitives_ui.ReplacePanel.last
    return p if p is not None and not p._closed else None


def lengths():
    return [f.text() for f in replace().sizes if f.isVisible()]


def e_pick():
    if not h.check("Replace with Primitives opened", replace() is not None):
        return
    h.check("it asks for a body", "Click a body" in s.message(), s.message())
    bracket = s.body("Bracket")
    s.click_face(bracket, s.arm_top(bracket))


def e_shape():
    h.check("the bracket", [b.Label for b in replace().picks] == ["Bracket"], replace().picks)
    box = s.body("Bracket").Shape.BoundBox
    state["box"] = (box.XLength, box.YLength, box.ZLength)
    s.choose("Fission180Sim_shape", "Box")
    got = [float(t.split()[0]) for t in lengths()]
    h.check(
        "as big as the bracket",
        len(got) == 3 and all(abs(a - b) < 0.01 for a, b in zip(got, state["box"])),
        (got, state["box"]),
    )
    h.check("a box needs no axis", replace().axis.isHidden())
    s.choose("Fission180Sim_shape", "Cylinder")
    h.check("a cylinder does", not replace().axis.isHidden() and len(lengths()) == 2, lengths())
    s.choose("Fission180Sim_shape", "Box")
    s.type_in("Fission180Sim_size1", "200 mm")


def e_ok():
    times = 200.0 * state["box"][1] * state["box"][2] / s.body("Bracket").Shape.Volume
    h.check("says how much bigger", ("has %.3g times" % times) in s.message(), (times, s.message()))
    h.check("drawn", taken_off() == 1)
    h.shot("replace")
    s.ok()


def e_made():
    h.check("a box in the study", len(shape().Faces) == 6)
    want = 200.0 * state["box"][1] * state["box"][2]
    h.check("200 long", abs(shape().Volume - want) < 1.0, (shape().Volume, want))
    h.check("the design keeps the bracket", len(s.body("Bracket").Shape.Faces) == state["faces"])
    h.check("a row in the browser", "Simplify" in s.browser_labels(), s.browser_labels())
    h.check("drawn over the model", s.glyph_counts().get("primitives") == 1, s.glyph_counts())
    s.menu_item("SIMPLIFY", "Replace with Primitives")


def e_again():
    bracket = s.body("Bracket")
    s.click_face(bracket, s.arm_top(bracket))


def e_same():
    h.check("the same shape and sizes", lengths()[0].startswith("200") and replace()._kind() == "box")
    s.cancel()


# -- F ------------------------------------------------------------------------------------------
def f_open():
    h.ribbon("Simplify")


def f_untick():
    tick("Fission180Sim_replaced_list", "Bracket as a box")
    s.ok()


def f_back():
    h.check("the bracket itself again", len(shape().Faces) == state["faces"], len(shape().Faces))
    h.check("no row left", simp().item_of(s.active_study()) is None)


h.run(
    "sim_simplify",
    [
        s.new_bracket("SimSimplify"),
        start,
        a_open,
        a_tick,
        a_red,
        b_open,
        b_find,
        b_untick,
        b_ok,
        b_made,
        c_undone,
        d_open,
        d_more,
        d_refused,
        d_clear,
        d_ok,
        d_gone,
        e_pick,
        e_shape,
        e_ok,
        e_made,
        e_again,
        e_same,
        f_open,
        f_untick,
        f_back,
    ],
    paced_by="state",
)
