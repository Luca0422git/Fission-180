# SPDX-License-Identifier: LGPL-2.1-or-later
"""MODIFY > Document Settings, alternate units and a logo with real input (drawings in depth,
2026-12-22). The plate of the drawing2_* scenarios (80 wide) on an ISO A3 sheet, one dimension.

A  A new drawing's dimension is 3.5 mm high. MODIFY > Document Settings: Medium (3.5 mm), first
   angle by the standard; Large, two decimals, trailing zeros and alternate units show on the
   sheet at once. Cancel: all as before, on the sheet too.
B  The sheet tab's right-click > Document Settings...: Large and alternate units, OK; Ctrl+Z is
   one step back.
C  Double-click the dimension: its own Alternate units: Show, OK: the other unit in brackets.
D  Double-click the title block: Logo; a picture of a file goes into the title block; OK, and
   Remove in a new dialog takes it out again. The PDF has the picture.
"""

import os
import tempfile

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as wi
from PySide import QtCore

state = {}


def panel():
    return d.panel_of("DocumentSettingsPanel")


def tick(box):
    """A click on the little box itself (its row is wider than its text)."""
    wi.click(box, QtCore.QPoint(8, box.height() // 2))


def dim():
    return d.active_doc().getObject(state["dim"])


def look():
    """(what the dimension says, how high)"""
    from fission180 import drawing

    return drawing.dimension_text(dim()), float(dim().ViewObject.Fontsize)


def add_dimension():
    from fission180 import drawing, drawing_annot, drawing_ui

    view = w.base()
    flat = [
        (n, i)
        for n, i in drawing_annot.elements(view)
        if i["kind"] == "line" and abs(i["p1"][1] - i["p2"][1]) < 1e-6
    ]
    name = max(flat, key=lambda e: abs(e[1]["p1"][0] - e[1]["p2"][0]))[0]
    x, y = drawing.view_position(view)
    _w, high = drawing.view_extent(view)
    state["at"] = (x, y + high + 15.0)
    made = drawing.add_dimension(view, [name], "DistanceX", state["at"])
    state["dim"] = made.Name
    d.active_doc().recompute()
    drawing_ui.refresh_drawings(d.active_doc().Name)


def dimension_there():
    h.wait_for(lambda: look()[1] == 3.5, "the dimension 3.5 mm high")
    state["plain"] = look()[0]
    h.check("a plain value", state["plain"] == "80", state["plain"])
    w.menu("MODIFY", "Document Settings")


# -- A ------------------------------------------------------------------------------------------
def a_dialog():
    p = panel()
    if not h.check("the Document Settings dialog", p is not None, d.panel()):
        return
    h.check("Medium", p.size.currentText() == "Medium (3.5 mm)", p.size.currentText())
    h.check("first angle by the standard", "first angle" in p.projection.currentText())
    h.check("no height to type", not p.height.isVisibleTo(p.form))
    d.choose(p.size, "Large (5 mm)")
    d.choose(p.linear, "0.12")


def a_trailing():
    tick(panel().trailing)


def a_alternate():
    h.check("trailing zeros ticked", panel().trailing.isChecked())
    tick(panel().alternate)


def a_shown():
    h.wait_for(lambda: look() == ("80.00 [3.150]", 5.0), "shown at once: 80.00 [3.150], 5 mm")
    h.check("the other unit's decimals", panel().alt_precision.isVisibleTo(panel().form))
    h.shot("document-settings")
    d.cancel()


def a_cancelled():
    h.check("dialog closed", d.panel() is None)
    h.wait_for(lambda: look() == (state["plain"], 3.5), "Cancel: 80, 3.5 mm again")


# -- B ------------------------------------------------------------------------------------------
def b_open():
    from fission180 import drawing_sheets_ui

    tabs = drawing_sheets_ui.bar_of(d.page()).tabs
    spot = tabs.tabRect(0).center()
    h.check("the tab's menu", wi.right_click(tabs, spot, "Document Settings..."))


def b_set():
    h.wait_for(lambda: panel() is not None, "the Document Settings dialog")
    d.choose(panel().size, "Large (5 mm)")


def b_alternate():
    tick(panel().alternate)
    d.ok()


def b_done():
    h.wait_for(lambda: look() == ("80 [3.15]", 5.0), "OK: 80 [3.15], 5 mm")
    d.undo()


def b_undone():
    h.wait_for(lambda: look() == ("80", 3.5), "Ctrl+Z: 80, 3.5 mm")


# -- C ------------------------------------------------------------------------------------------
def c_open():
    d.double_click_at(*state["at"])


def c_dialog():
    h.wait_for(lambda: d.panel_of("DimensionEditPanel") is not None, "the Dimension dialog")
    p = d.panel_of("DimensionEditPanel")
    box = p.shares["alternate"]
    h.check("as the drawing: hidden", box.currentText() == "As the drawing (hidden)")
    d.choose(box, "Show")


def c_shown():
    h.wait_for(lambda: look()[0] == "80 [3.15]", "its own alternate units")
    d.ok()


# -- D ------------------------------------------------------------------------------------------
def pictures():
    from fission180 import drawing

    layout = drawing.layout_of(d.page()) or {}
    return bool(layout.get("logo"))


def d_open():
    from fission180 import drawing
    from fission180 import drawing_core as core

    page = d.page()
    x0, y0, x1, y1 = core.title_block_rect("ISO", drawing.sheet_of(page), drawing.layout_of(page))
    d.double_click_at(x1 - 20.0, y0 + 13.0)


def d_logo():
    from PySide import QtGui

    h.wait_for(lambda: d.panel_of("TitleBlockPanel") is not None, "the Title Block dialog")
    picture = QtGui.QImage(3000, 1500, QtGui.QImage.Format_RGB32)
    picture.fill(QtGui.QColor("#c03020"))
    path = os.path.join(tempfile.mkdtemp(), "logo.bmp")
    picture.save(path)
    d.panel_of("TitleBlockPanel").set_logo(path)


def d_shown():
    from fission180 import drawing

    p = d.panel_of("TitleBlockPanel")
    h.check("no complaint", p.message.text() == "", p.message.text())
    logo = (drawing.layout_of(d.page()) or {}).get("logo") or {}
    h.check("made smaller: 1200 x 600", (logo.get("w"), logo.get("h")) == (1200, 600), logo and 1)
    h.shot("logo")
    d.ok()


def d_pdf():
    from fission180 import drawing_sheets

    path = os.path.join(tempfile.mkdtemp(), "logo.pdf")
    drawing_sheets.export_pdf(d.page(), path)
    with open(path, "rb") as handle:
        raw = handle.read()
    h.check("the PDF has the picture", b"/Subtype /Image" in raw or b"/Subtype/Image" in raw)
    d_open()


def d_remove():
    h.wait_for(lambda: d.panel_of("TitleBlockPanel") is not None, "the Title Block dialog again")
    wi.click(d.panel_of("TitleBlockPanel").no_logo_button)
    d.ok()


def d_gone():
    h.check("Remove: no logo", not pictures())


h.run(
    "drawing_document_settings",
    [w.new_design("Settings")]
    + w.sheet_steps()
    + [d.wait_geometry(1500), add_dimension, dimension_there]
    + [a_dialog, a_trailing, a_alternate, a_shown, a_cancelled, b_open, b_set, b_alternate, b_done, b_undone]
    + [c_open, c_dialog, c_shown, d_open, d_logo, d_shown, d_pdf, d_remove, d_gone],
    paced_by="state",
)
