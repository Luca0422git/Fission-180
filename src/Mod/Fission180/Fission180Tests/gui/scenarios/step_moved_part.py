# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step that uses a part which was moved after it (stood.py, stood_ui.py; 2026-12-30), with real clicks.

Holder's Block and Lid's Plate have a step together: a cut, a Hole, a Combine, a Draft by a plane. For each:
  A  a double click on the step: its dialog says nothing of moved parts. Cancel.
  B  Lid's row, M, X Distance 1.5, OK. Compute All: the step is as it was. Its dialog says at its top that Lid was
     moved, with a button. OK alone: as it was.
  C  The dialog again, the button: the step is as if made where Lid stands now. Cancel: as it was, and it says so again.
  D  The button and OK: as if made there; its dialog says nothing more. Ctrl+Z: as it was.
  E  The Draft (its dialog works the walls out itself, before the step does): another angle typed gives what it gives
     where Lid stood. Cancel: as it was.
"""

import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import bodies_steps
from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

DRAFT = "a Draft by a plane"
KINDS = ("a cut", "a Hole", "a Combine", DRAFT)
state = {}


def row():
    """The row of the open dialog that says a part was moved."""
    from fission180 import taskui

    found = getattr(taskui.current(), "stood_row", None)
    return found if found is not None and found.isVisible() else None


def steps_for(kind):
    def said(what, wanted):
        now = state["w"].look()
        h.check("%s, %s" % (kind, what), now == wanted, (wanted, now))

    def setup():
        from fission180 import components, taskui

        from Fission180Tests.headless import stood_check

        Gui.activateWorkbench("Fission180Workbench")
        if "w" in state:
            state["w"].close()
        there = stood_check.World(kind, before=lambda w: setattr(w.lid, "Placement", stood_check.placed(1.5)))
        state["there"] = there.look()
        there.close()
        if kind == DRAFT:
            other = stood_check.World(kind)
            other.plate.Tip.Angle = 8
            other.compute()
            state["eight"] = other.look()
            other.close()
        w = state["w"] = stood_check.World(kind)
        components.set_active(None, w.doc)
        w.doc.clearUndos()
        state["first"] = w.look()
        state["step"] = stood_check.lead_of(w).Name
        h.check("%s: where Lid stands makes a difference" % kind, state["first"] != state["there"])
        h.check("%s: no dialog is open" % kind, taskui.current() is None)
        h.fit()

    def edit():
        t.double_click([title for title in t.titles() if t.obj(title).Name == state["step"]][0])

    edit.done = lambda: t.dialog_open()
    edit.done_what = "the step's dialog"

    def nothing_said():
        h.check("%s: its dialog says nothing of a moved part" % kind, row() is None)

    def cancel():
        h.task_button("Cancel")

    def ok():
        h.task_button("OK")

    def select():
        h.click_empty()
        t.click_row("Lid")

    def press_m():
        h.press("m")

    def value():
        panel = c.component_panel()
        if h.check("Move is open on Lid", panel is not None and panel.options.get("components") == [state["w"].lid]):
            c.type_value(panel, "dx", "1.5")

    def compute_all():
        h.press(QtCore.Qt.Key_B, QtCore.Qt.ControlModifier)

    def as_it_was():
        h.check("Lid was moved", abs(state["w"].lid.Placement.Base.x - 1.5) < 1e-6, state["w"].lid.Placement)
        said("moved and computed: as it was", state["first"])

    def says_it():
        found = row()
        if h.check("%s: its dialog says that Lid was moved" % kind, found is not None):
            text = found.text.text()
            h.check("... and names it", text.startswith("Lid was moved after this step."), text)
            h.check("... with the button", found.button.isVisible() and found.button.isEnabled())
            top = found.mapTo(found.window(), QtCore.QPoint(0, 0)).y()
            labels = found.panel.form.findChildren(type(found.text))
            others = [f.mapTo(f.window(), QtCore.QPoint(0, 0)).y() for f in labels
                      if f.isVisible() and f is not found.text]  # fmt: skip
            h.check("... at the top of the dialog", all(top <= y for y in others), (top, sorted(others)[:3]))
        h.shot("%s-says" % kind.replace(" ", "-"))

    def press_button():
        found = row()
        if h.check("the button is there", found is not None):
            h.QtTest.QTest.mouseClick(found.button, QtCore.Qt.LeftButton)

    def shows_there():
        said("the button: the dialog shows it where Lid stands", state["there"])
        h.check("... and says so", row() is not None and row().text.text() == "The step uses Lid where it stands now.")

    def back():
        said("Cancel, or OK alone: as it was", state["first"])

    def stays_there():
        said("the button and OK: as if made there", state["there"])
        h.check("%s: nothing is red" % kind, not state["w"].broken(), state["w"].broken())

    def undo():
        t.undo()

    def eight():
        from fission180 import taskui

        if h.check("the Draft's dialog is open", type(taskui.current()).__name__ == "DraftPanel"):
            bodies_steps.type_value(taskui.current().angle.widget, "8")

    eight.done = lambda: state["w"].look() != state["first"]
    eight.done_what = "the preview of the typed angle"

    def shows_eight():
        said("another angle: from where Lid stood", state["eight"])

    more = [edit, says_it, eight, shows_eight, cancel, back] if kind == DRAFT else []
    return [
        setup, edit, nothing_said, cancel,
        select, press_m, value, ok, compute_all, as_it_was, edit, says_it, ok, back,
        edit, press_button, shows_there, cancel, back,
        edit, says_it, press_button, shows_there, ok, stays_there, edit, nothing_said, cancel, stays_there, undo, back,
        *more,
    ]  # fmt: skip


STEPS = [step for kind in KINDS for step in steps_for(kind)]
h.run("step_moved_part", t.watched(STEPS), paced_by="state")
