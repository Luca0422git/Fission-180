# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing opens with its whole sheet in the window, wherever the pointer is (2026-12-24).

TechDraw holds the point under the pointer when its view changes its size: with the pointer over
the view, a sheet just opened ended up with a corner at the pointer and the rest outside.

A  Opened with the pointer in the middle, near two corners: the whole sheet, in the middle.
B  Zoomed by the user, over to the 3D view and back: the user's zoom, the same place.
C  Fit; the window smaller and bigger again, the pointer near a corner: the sheet's middle stays the middle.
D  Saved with the sheet in front and opened again: the whole sheet.
E  A second drawing: the whole sheet too.
"""

import os
import tempfile

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

state = {}


def make():
    from fission180 import drawing

    doc = App.newDocument("Bar")
    body = doc.addObject("PartDesign::Body", "Body")
    bar = body.newObject("PartDesign::AdditiveCylinder", "Bar")
    bar.Radius, bar.Height = 10.0, 40.0
    body.Tip = bar
    doc.recompute()
    state.update(body=body.Name, page=new_page("Bar"))


def new_page(label):
    from fission180 import drawing

    doc = App.ActiveDocument
    body = doc.getObject(state.get("body", "Body"))
    page = drawing.create_drawing(doc, [body], label=label)
    drawing.add_base_view(page, [body], 150, 150, orientation="Front", scale=1.0)
    doc.recompute()
    return page.Name


def pointer(across, down):
    """The real pointer over the 3D view (or the sheet), as parts of its size."""

    def step():
        from fission180 import drawing_ui

        view = drawing_ui._area().viewport()
        h.pointer_to(view, QtCore.QPoint(int(view.width() * across), int(view.height() * down)))

    step.__name__ = "pointer_%d_%d" % (across * 100, down * 100)
    return step


def open_it():
    from fission180 import drawing_ui

    drawing_ui.open_drawing(App.ActiveDocument.getObject(state["page"]))


def place():
    """(whole sheet in the window, how far its middle is from the window's, its width in pixels)"""
    view, page = d.gv(), d.page()
    if view is None or page is None or page.Name != state["page"]:
        return False, None, 0
    width, height = float(page.PageWidth), float(page.PageHeight)
    r = view.viewport().rect()
    a, b, m = (d.widget_point(width * k, height * k) for k in (0, 1, 0.5))
    off = max(abs(m.x() - r.center().x()), abs(m.y() - r.center().y()))
    return r.contains(a) and r.contains(b), off, b.x() - a.x()


def whole(what):
    def step():
        from fission180 import drawing_ui

        h.wait_for(lambda: drawing_ui.is_on() and place()[0], "%s: the whole sheet in the window" % what)
        inside, off, width = place()
        h.check("%s: in its middle" % what, off is not None and off <= 5, off)
        view = d.gv()
        if view is not None:
            h.check("%s: not small in it" % what, width > 0.5 * view.viewport().width(), width)

    step.__name__ = "whole_%s" % what.replace(" ", "_")
    return step


def close_it():
    from fission180 import drawing_ui

    App.ActiveDocument.getObject(state["page"]).ViewObject.hide()
    drawing_ui.show_design()


def left():
    from fission180 import drawing_ui

    h.wait_for(lambda: not drawing_ui.is_on(), "the design's ribbon is back")


def zoom():
    view = d.gv()
    view.scale(1.5, 1.5)
    state["zoomed"] = view.transform().m11()


def away():
    from fission180 import drawing_ui

    drawing_ui.show_design()


def as_left():
    from fission180 import drawing_ui

    h.wait_for(lambda: drawing_ui.is_on() and d.gv() is not None, "the sheet's tab again")
    now = d.gv().transform().m11()
    h.check("B the user's zoom is kept", abs(now - state["zoomed"]) < 1e-9, (now, state["zoomed"]))


def fit():
    import FreeCADGui as Gui

    Gui.runCommand("Std_ViewFitAll")  # (F6: zooming at the pointer has moved the sheet)


def smaller():
    window = d.main_window()
    state["size"] = window.size()
    state["seen"] = d.gv().viewport().width()
    window.resize(window.width() - 300, window.height() - 100)


def still_middle():
    h.wait_for(lambda: d.gv().viewport().width() < state["seen"], "the view got smaller")
    h.check("C smaller: the sheet's middle stays the middle", place()[1] <= 5, place())
    d.main_window().resize(state["size"])


def middle_again():
    h.wait_for(lambda: d.gv().viewport().width() == state["seen"], "the view has its size again")
    h.check("C bigger again: the same", place()[1] <= 5, place())


def save_and_close():
    state["file"] = os.path.join(tempfile.mkdtemp(), "bar.FCStd")
    App.ActiveDocument.saveAs(state["file"])
    App.closeDocument(App.ActiveDocument.Name)


def reopen():
    App.openDocument(state["file"])


def second():
    state["page"] = new_page("Two")


h.run(
    "drawing_in_sight",
    [make, pointer(0.5, 0.5), open_it, whole("A pointer in the middle"), close_it, left]
    + [pointer(0.05, 0.05), open_it, whole("A pointer at the top left"), close_it, left]
    + [pointer(0.95, 0.9), open_it, whole("A pointer at the bottom right")]
    + [zoom, away, left, open_it, as_left]
    + [fit, whole("C after Fit"), pointer(0.1, 0.1), smaller, still_middle, middle_again]
    + [save_and_close, pointer(0.5, 0.5), reopen, open_it, whole("D opened again")]
    + [second, pointer(0.5, 0.5), open_it, whole("E a second drawing")],
    paced_by="state",
)
