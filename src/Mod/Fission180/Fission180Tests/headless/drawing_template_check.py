# SPDX-License-Identifier: LGPL-2.1-or-later
"""Title block layouts and drawing templates (known issue fixed 2026-12-18: templates could
not be edited): real FreeCAD, no window; run by Fission180Tests/unit/test_drawing_template_
freecad.py. Prints "template check BAD <what>" for every failed check and "template check done
<n>" at the end.

A block on an ISO A3 sheet with its Title typed. The title block laid out again: 45 mm high
with a field of its own (Project) on top: the sheet's template has the field, the Title typed
before is kept, Project can be typed, the views' area starts above the taller block, the DXF
and the PDF's text have it; a field outside the block is refused with the reason; Undo puts
Fission 180's title block back. Saved as the template "Shop": listed, and a new drawing made
from it has the layout; a second sheet and Sheet Settings (A2) keep it; saved and opened.
"""

import os
import tempfile

import FreeCAD as App

from fission180 import drawing, drawing_core, drawing_sheets, drawing_templates

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "template check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _svg(page):
    with open(page.Template.PageResult, encoding="utf-8") as handle:
        return handle.read()


def _shop_layout():
    layout = drawing_core.default_layout()
    layout["height"] = 45.0
    layout["cells"].append(["Project", "PROJECT", 0.0, 36.0, 180.0, 9.0, 3.5])
    return layout


def main():
    doc = App.newDocument("Templates")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Block")
    doc.recompute()
    page = drawing.create_drawing(doc, [box], standard="ISO", sheet="A3", label="Block")
    drawing.add_base_view(page, [box], 150.0, 150.0, scale=1.0)
    doc.recompute()
    drawing.set_title(page, {"Title": "BRACKET"}, by_hand=True)
    _print(drawing.layout_of(page) is None, "a new drawing has Fission 180's title block")

    doc.openTransaction("Title Block Layout")
    drawing.set_layout(page, _shop_layout())
    doc.commitTransaction()
    doc.recompute()
    svg = _svg(page)
    _print('freecad:editable="Project"' in svg, "the sheet's template has the Project field")
    _print(
        drawing.title(page).get("Title") == "BRACKET",
        "the typed Title is kept",
        drawing.title(page),
    )
    drawing.set_title(page, {"Project": "P-42"}, by_hand=True)
    _print(
        drawing.title(page).get("Project") == "P-42", "Project can be typed", drawing.title(page)
    )
    _print(drawing.refresh_title(page) is False, "nothing left to bring up to date (no loop)")
    area = drawing_core.drawing_area("ISO", "A3", layout=drawing.layout_of(page))
    _print(
        abs(area[1] - (10.0 + 45.0 + 8.0)) < 1e-6, "the views' area starts above the block", area
    )
    folder = tempfile.mkdtemp(prefix="fission180_templates_")
    dxf = os.path.join(folder, "block.dxf")
    drawing.export_dxf(page, dxf)
    with open(dxf, encoding="utf-8", errors="replace") as handle:
        ents = drawing_core.read_dxf_entities(handle.read())
    words = [e[1].get(1, [""])[0] for e in ents if e[0] == "TEXT"]
    _print(
        "PROJECT" in words and "P-42" in words,
        "the DXF has the field",
        [w for w in words if w][:12],
    )
    from fission180 import drawing_pdf_export

    def no_font():  # (the text widths need Qt's fonts: not without a window)
        raise RuntimeError("no window")

    drawing_pdf_export._metrics = no_font
    texts = [t["text"] for t in drawing_pdf_export.outline_texts(page)]
    _print("P-42" in texts, "the PDF's searchable text has it", texts[:12])
    bad = _shop_layout()
    bad["cells"].append(["Wide", "WIDE", 170.0, 0.0, 30.0, 9.0, 3.5])
    try:
        drawing.set_layout(page, bad)
        refused = ""
    except drawing.DrawingError as exc:
        refused = str(exc)
    _print("outside the title block" in refused, "a field outside the block is refused", refused)
    doc.undo()
    doc.recompute()
    _print(
        drawing.layout_of(page) is None and 'freecad:editable="Project"' not in _svg(page),
        "Undo: Fission 180's title block again",
        drawing.layout_of(page),
    )
    doc.redo()
    doc.recompute()
    _print(drawing.layout_of(page) is not None, "Redo: the own layout again")

    drawing_templates.save("Shop", _shop_layout())
    _print(
        "Shop" in drawing_templates.names(), "saved as the template Shop", drawing_templates.names()
    )
    _print("Shop" in drawing_templates.choices(), "Create Drawing's Template list offers it")
    title_block, layout = drawing_templates.chosen("Shop")
    other = drawing.create_drawing(doc, [box], label="From Shop", layout=layout)
    doc.recompute()
    _print(
        title_block and 'freecad:editable="Project"' in _svg(other),
        "a new drawing from the template has the layout",
    )
    try:
        drawing_templates.save("a/b", _shop_layout())
        refused = ""
    except drawing.DrawingError as exc:
        refused = str(exc)
    _print("cannot have" in refused, "a name with / is refused", refused)
    second = drawing_sheets.add_sheet(page)
    doc.recompute()
    _print('freecad:editable="Project"' in _svg(second), "a second sheet keeps the layout")
    drawing_sheets.set_sheet_settings(page, sheet="A2")
    doc.recompute()
    _print(
        'freecad:editable="Project"' in _svg(page) and drawing.title(page).get("Project") == "P-42",
        "A2: the layout and the typed Project kept",
        drawing.title(page),
    )
    path = os.path.join(folder, "templates.FCStd")
    name = page.Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    page = doc.getObject(name)
    _print(
        drawing.layout_of(page) is not None and drawing.title(page).get("Project") == "P-42",
        "reopened: the layout and its field",
    )
    App.closeDocument(doc.Name)
    print("template check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
