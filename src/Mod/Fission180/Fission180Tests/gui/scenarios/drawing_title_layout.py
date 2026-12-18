# SPDX-License-Identifier: LGPL-2.1-or-later
"""MODIFY > Title Block Layout with real input (known issue fixed 2026-12-18: templates could
not be edited). The plate of the drawing2_* scenarios on an ISO A3 sheet.

A  MODIFY > Title Block Layout: the dialog lists Fission 180's fields (Title first) and the
   block's size (180 x 36); Height 45, Add Field (Field1) put on top (Y 36, width 180): the
   sheet's title block follows; a field moved outside the block is said in the dialog.
B  Name "Shop", Save as Template; OK: the sheet keeps the layout (one undo step: Ctrl+Z gives
   Fission 180's title block back, Ctrl+Y the new one).
C  File > New Drawing: its Template list offers Shop; Cancel.
"""

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as wi


def panel():
    return d.panel_of("TitleBlockLayoutPanel")


def own():
    from fission180 import drawing

    return drawing.layout_of(d.page())


def a_command():
    w.menu("MODIFY", "Title Block Layout")


def a_dialog():
    p = panel()
    if not h.check("the Title Block Layout dialog", p is not None, d.panel()):
        return
    h.check("Fission 180's fields, Title first", p.grid.item(0, 0).text() == "Title")
    h.check("180 x 36", (p.width.value(), p.height.value()) == (180.0, 36.0))
    p.height.setValue(45.0)
    wi.click(p.add_button)


def a_added():
    p = panel()
    row = p.grid.rowCount() - 1
    h.check("Field1 added", p.grid.item(row, 0).text() == "Field1", p.grid.item(row, 0).text())
    p.grid.item(row, 3).setText("36")
    p.grid.item(row, 4).setText("180")


def a_followed():
    layout = own()
    cells = {c[0]: c for c in layout["cells"]} if layout else {}
    h.check(
        "the sheet's title block follows: 45 high, Field1 on top",
        layout and layout["height"] == 45.0 and cells.get("Field1", [0] * 7)[3] == 36.0,
        layout and layout["cells"][-1],
    )
    p = panel()
    p.grid.item(p.grid.rowCount() - 1, 2).setText("100")  # (100 + 180 > 180)


def a_refused():
    p = panel()
    said = p.message.text()
    h.check("outside the block: said in the dialog", "outside the title block" in said, said)
    p.grid.item(p.grid.rowCount() - 1, 2).setText("0")


def b_save():
    p = panel()
    wi.type_text(p.name, "Shop")
    wi.click(p.save_button)


def b_saved():
    from fission180 import drawing_templates

    h.check("saved as Shop", "Shop" in drawing_templates.names(), drawing_templates.names())
    w.ok()


def b_ok():
    h.check("OK closes the dialog", d.panel() is None, d.panel())
    h.check("the sheet keeps the layout", own() is not None)
    d.undo()


def b_undone():
    h.check("Ctrl+Z: Fission 180's title block", own() is None, own())
    d.redo()


def b_redone():
    h.check("Ctrl+Y: the own layout", own() is not None)
    d.file_menu("New Drawing")


def c_dialog():
    p = d.panel_of("CreateDrawingPanel")
    if h.check("Create Drawing", p is not None, d.panel()):
        items = [p.template.itemText(i) for i in range(p.template.count())]
        h.check("its Template list offers Shop", "Shop" in items, items)
        w.cancel()


h.run(
    "drawing_title_layout",
    [w.new_design("Layout")]
    + w.sheet_steps()
    + [d.wait_geometry(1500), a_command, a_dialog, a_added, a_followed, a_refused]
    + [b_save, b_saved, b_ok, b_undone, b_redone, c_dialog],
    paced_by="state",
)
