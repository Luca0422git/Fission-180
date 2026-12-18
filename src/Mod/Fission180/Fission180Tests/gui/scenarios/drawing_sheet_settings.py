# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing sheet's standard and size changed with real input (known issue fixed 2026-12-18:
they were fixed at Create Drawing). The plate of the drawing2_* scenarios on an ISO A3 sheet.

A  Right-click the sheet tab > Sheet Settings...: a dialog with Standard ISO and Size A3.
B  Size A2, OK: the sheet is A2 (its template), the title block says A2; one undo step:
   Ctrl+Z gives A3 back, Ctrl+Y A2 again.
C  Sheet Settings again, Standard ASME: the size list is ASME's, with C (where A2 stands)
   chosen; OK: ASME C, third angle.
"""

from PySide import QtWidgets

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as wi


def bar():
    from fission180 import drawing_sheets_ui

    page = d.page()
    return drawing_sheets_ui.bar_of(page) if page is not None else None


def dialog():
    from fission180 import drawing_sheets_ui

    found = drawing_sheets_ui._SETTINGS.get("dialog")
    try:
        return found if found is not None and found.isVisible() else None
    except RuntimeError:
        return None


def ok_button(dlg):
    box = dlg.findChild(QtWidgets.QDialogButtonBox)
    return box.button(QtWidgets.QDialogButtonBox.Ok) if box is not None else None


def open_settings():
    b = bar()
    if h.check("the sheet bar", b is not None and b.tabs.count() == 1):
        pos = b.tabs.tabRect(0).center()
        h.check("Sheet 1 > Sheet Settings...", wi.right_click(b.tabs, pos, "Sheet Settings..."))


def sheet_now():
    from fission180 import drawing

    page = d.page()
    return drawing.standard_of(page), drawing.sheet_of(page)


# -- A ------------------------------------------------------------------------------------------
def a_shown():
    h.wait_for(lambda: dialog() is not None, "the Sheet Settings dialog")
    dlg = dialog()
    h.check("Standard ISO", dlg.standard.currentText() == "ISO", dlg.standard.currentText())
    h.check("Size A3", dlg.size.currentData() == "A3", dlg.size.currentData())


# -- B ------------------------------------------------------------------------------------------
def b_choose():
    dlg = dialog()
    index = dlg.size.findData("A2")
    if h.check("A2 in the list", index >= 0):
        dlg.size.setCurrentIndex(index)
    wi.click(ok_button(dlg))


def b_applied():
    from fission180 import drawing

    h.check("the dialog closed", dialog() is None)
    h.check("ISO A2", sheet_now() == ("ISO", "A2"), sheet_now())
    page = d.page()
    h.check("its template is A2", "_ISO_A2" in page.Template.Template, page.Template.Template)
    h.check("the title block says A2", drawing.title(page).get("Size") == "A2")
    d.undo()


def b_undone():
    h.check("Ctrl+Z: A3 again", sheet_now() == ("ISO", "A3"), sheet_now())
    d.redo()


def b_redone():
    h.check("Ctrl+Y: A2 again", sheet_now() == ("ISO", "A2"), sheet_now())
    open_settings()


# -- C ------------------------------------------------------------------------------------------
def c_standard():
    h.wait_for(lambda: dialog() is not None, "the Sheet Settings dialog")
    dialog().standard.setCurrentText("ASME")


def c_sizes():
    dlg = dialog()
    sizes = [dlg.size.itemData(i) for i in range(dlg.size.count())]
    h.check("ASME's sizes", sizes == ["A", "B", "C", "D", "E"], sizes)
    h.check("C chosen (where A2 stands)", dlg.size.currentData() == "C", dlg.size.currentData())
    wi.click(ok_button(dlg))


def c_applied():
    h.check("ASME C", sheet_now() == ("ASME", "C"), sheet_now())
    h.check("third angle", d.page().ProjectionType == "Third angle", d.page().ProjectionType)


h.run(
    "drawing_sheet_settings",
    [w.new_design("Sheets")]
    + w.sheet_steps()
    + [d.wait_geometry(1500), open_settings, a_shown, b_choose, b_applied, b_undone, b_redone]
    + [c_standard, c_sizes, c_applied],
    paced_by="state",
)
