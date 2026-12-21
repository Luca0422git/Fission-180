# SPDX-License-Identifier: LGPL-2.1-or-later
"""CONSTRUCT > User Coordinate System where no body is the active one.

FreeCAD's command then said "Active Body Required" or "There is no active body" in windows of
its own. Fission 180 makes sure of a body first, as for every other tool:
  A  a new, empty design: the coordinate system's dialog opens; Cancel leaves the design as empty
     as it was; again, OK: the coordinate system is there.
  B  a design with a block, no body active (as a base feature leaves it): the dialog opens, OK."""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h

s = {}


def run_ucs():
    from fission180 import ribbon_ui

    seen = []

    def answer():
        seen.extend(h.popups())
        h.close_modals()

    watch = h.when(lambda: bool(h.popups()), answer, "the command")
    try:
        ribbon_ui.run(("PartDesign_CoordinateSystem", None), "User Coordinate System")
        h.settle("the command")
    finally:
        watch["cancelled"] = True
    h.check("no window of FreeCAD's own", not seen, seen)
    h.check("the coordinate system's dialog is open", bool(Gui.Control.activeDialog()))


def systems():
    return [o.Label for o in App.ActiveDocument.Objects if o.TypeId.endswith("::CoordinateSystem")]


def empty_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("UcsEmpty")


def a_open():
    s["before"] = sorted(o.Name for o in App.ActiveDocument.Objects)
    run_ucs()


def a_cancel():
    h.task_button("Cancel")


a_cancel.done = lambda: not Gui.Control.activeDialog()


def a_after():
    now = sorted(o.Name for o in App.ActiveDocument.Objects)
    h.check("Cancel leaves nothing behind", now == s["before"], now)
    h.check("no undo step stays open", not App.ActiveDocument.HasPendingTransaction)


def ok():
    """OK with nothing picked: FreeCAD asks whether it may stay where it is; Yes."""
    from PySide import QtWidgets

    def yes():
        box = QtWidgets.QApplication.activeModalWidget()
        box.button(QtWidgets.QMessageBox.Yes).click()

    watch = h.when(lambda: QtWidgets.QApplication.activeModalWidget() is not None, yes, "the question")
    try:
        h.task_button("OK")
    finally:
        watch["cancelled"] = True


ok.done = lambda: not Gui.Control.activeDialog()


def there():
    h.check("the coordinate system is there", len(systems()) == 1, systems())


def b_design():
    App.newDocument("UcsBlock")
    k.add_box(None, (0, 0, 40, 30), 10)
    k.settle_design()
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", None)
    h.check("no body is active", Gui.ActiveDocument.ActiveView.getActiveObject("pdbody") is None)


def again(fn, name):
    def step():
        fn()

    step.__name__ = name
    step.done = getattr(fn, "done", lambda: True)
    return step


h.run(
    "ucs_no_body",
    [empty_design, a_open, a_cancel, a_after, again(run_ucs, "a_open_again"), ok, there, b_design]
    + [again(run_ucs, "b_open"), again(ok, "b_ok"), again(there, "b_there")],
    paced_by="state",
)
