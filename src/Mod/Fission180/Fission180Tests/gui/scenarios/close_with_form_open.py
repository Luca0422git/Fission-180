# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design closed in the middle of sculpting (the checks of 2026-12-23's joined version).

For each of Edit Form, Sculpt in the middle of a stroke (the button still down), Insert Edge, Bridge,
Thicken and Clay Analysis: a design with a box of clay, the tool open, 7 typed where it has a number,
the design closed from code (Don't Save; Quest mode leaving). No crash, no dialog and no form left, and
the form can be started in the next design.
Then a saved design with a form open and Edit Form's number typed, its tab's x: the version it makes by
itself holds the open form with that number."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

CTRL = QtCore.Qt.ControlModifier
S = {}


def number_box():
    main = Gui.getMainWindow()
    boxes = [w for w in main.findChildren(QtWidgets.QLineEdit) if w.isVisible() and w.isEnabled() and not w.isReadOnly()]
    beside = [w for w in boxes if w.objectName() == "Fission180ArrowValue"]
    own = [w for w in boxes if f.panel() is not None and f.panel().form.isAncestorOf(w)]
    return (beside + own or [None])[0]


def type_7():
    numbers = f.edit_box("numbers") if f.panel().title == "Edit Form" else None
    if numbers is not None:  # (its boxes show with Numerical Inputs ticked)
        numbers.setChecked(True)
        box = f.panel().boxes["move", 2].widget.findChild(QtWidgets.QLineEdit) or f.panel().boxes["move", 2].widget
    else:
        box = number_box()
    if box is not None:
        box.setFocus(QtCore.Qt.MouseFocusReason)
        box.selectAll()
        QtTest.QTest.keyClicks(box, "7")
    S["typed"] = box is not None


def stroke():
    """The left button down on the clay and moved, not let go."""
    at = h.screen_point(f.place("faces", f.nearest("faces", 0, 0, 20)))
    h.move(at)
    QtTest.QTest.mousePress(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    for k in range(1, 6):
        h.move(at + QtCore.QPoint(4 * k, 0))


def nothing():
    pass


def faces(*spots):
    def pick():
        for k, spot in enumerate(spots):
            f.click("faces", f.nearest("faces", *spot), CTRL if k else QtCore.Qt.NoModifier)
    return pick


def edge():
    f.click("edges", f.nearest("edges", 0, -20, 20))


TOOLS = (("Edit Form", faces((0, 0, 20)), type_7), ("Sculpt", nothing, stroke), ("Insert Edge", edge, type_7),
         ("Bridge", faces((-10, -10, 20)), type_7), ("Thicken", faces((0, 0, 20)), type_7),
         ("Clay Analysis", nothing, type_7))


def close_with(name, pick, then):
    def tool():
        S["name"] = App.ActiveDocument.Name
        f.session().clear()
        h.fit()
        pick()
        Gui.runCommand("Fission180_Form" + {"Clay Analysis": "Analysis"}.get(name, name.replace(" ", "")))

    tool.done = lambda: f.panel() is not None
    tool.done_what = "%s open" % name

    def close():
        then()
        if name != "Clay Analysis" and then is type_7:
            h.check("%s: 7 typed" % name, S["typed"])
        App.closeDocument(S["name"])
        if name == "Sculpt":  # (the finger comes up when the design is gone)
            QtWidgets.QApplication.processEvents()

    def closed():
        h.check("%s: the design closed, no dialog, no form left" % name, S["name"] not in App.listDocuments()
                and not Gui.Control.activeDialog() and f.session() is None,
                (list(App.listDocuments()), bool(Gui.Control.activeDialog()), f.session()))

    tag = name.lower().replace(" ", "_")
    tool.__name__, close.__name__, closed.__name__ = "open_" + tag, "close_" + tag, "closed_" + tag
    return [i.new_design("Clay" + name.replace(" ", "")), lambda: h.ribbon("Create Form"), *f.make("Box", f.CUBE),
            tool, close, closed]


def saved_tool():
    doc = App.ActiveDocument
    S["path"] = os.path.join(os.environ.get("FISSION180_SMOKE_OUT") or App.getTempPath(), "close_with_form_open.FCStd")
    f.session().clear()
    h.fit()
    S["name"] = doc.Name
    faces((0, 0, 20))()
    Gui.runCommand("Fission180_FormEditForm")


saved_tool.done = lambda: f.panel() is not None
saved_tool.done_what = "Edit Form open"


def saved_close():
    from fission180 import versions_ui

    from fission180 import form_draft

    doc = App.getDocument(S["name"])
    S["before"] = form_draft.visit_of(form_draft.of(doc)).to_text()
    doc.saveAs(S["path"])
    versions_ui.set_modified(doc, True)
    h.settle()
    type_7()
    Gui.getMainWindow().findChild(QtWidgets.QMdiArea).closeActiveSubWindow()  # (the tab's x: a version by itself)


saved_close.done = lambda: S["name"] not in App.listDocuments()
saved_close.done_what = "the saved design closed"


def saved_again():
    from fission180 import form_draft

    doc = App.openDocument(S["path"], True)
    draft = form_draft.of(doc)
    text = form_draft.visit_of(draft).to_text() if draft is not None else ""
    App.closeDocument(doc.Name)
    h.check("the clay is in the file, with the 7 typed", draft is not None and text != S["before"], (text[:200], S["before"][:200]))
    h.check("no dialog left", not Gui.Control.activeDialog() and f.session() is None)


steps = []
for one in TOOLS:
    steps += close_with(*one)
h.run("close_with_form_open", steps + [i.new_design("ClaySaved"), lambda: h.ribbon("Create Form"),
                                       *f.make("Box", f.CUBE), saved_tool, saved_close, saved_again], paced_by="state")
