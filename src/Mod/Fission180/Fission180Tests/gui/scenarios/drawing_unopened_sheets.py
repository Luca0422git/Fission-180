# SPDX-License-Identifier: LGPL-2.1-or-later
"""Export PDF of a design just opened, and the Thread Edges box (parity round, 2026-12-22).

A  A design made without the window (by the AI connector), its drawing with a second, empty sheet:
   opened, sheet 1 shown, Export PDF of sheet 2 and of all sheets: sheet 2 has its frame and
   title block. No tab is left over, sheet 1 stays in front, the design is not marked as changed.
B  A bar with an M20 thread, saved and opened again. Double-click the view: its dialog has Thread Edges ticked and the view two thread lines.
   Untick it: none; Cancel: the lines are back. Untick, OK: none; Ctrl+Z: back in one step.
"""

import os
import re
import shutil
import tempfile
import zlib

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

FRAME = 2000  # strokes: a frame with its title block's letters has some 11,000
state = {"folder": tempfile.mkdtemp()}


def _page(name):
    return App.ActiveDocument.getObject(state[name])


def _view():
    return App.ActiveDocument.getObject(state["view"])


def make():
    from fission180 import drawing, thread

    doc = App.newDocument("Bar")
    body = doc.addObject("PartDesign::Body", "Body")
    bar = body.newObject("PartDesign::AdditiveCylinder", "Bar")
    bar.Radius, bar.Height = 10.0, 40.0
    body.Tip = bar
    doc.recompute()
    faces = [i for i, f in enumerate(bar.Shape.Faces, 1) if thread.is_cylinder(f)]
    options = {"designation": "M20x2.5", "size": "20"}
    thread.make(body, bar, ["Face%d" % faces[0]], options)
    doc.recompute()
    page = drawing.create_drawing(doc, [body], label="Bar")
    view = drawing.add_base_view(page, [body], 150, 150, orientation="Front", scale=1.0)
    doc.recompute()
    state.update(first=page.Name, view=view.Name)
    state["file"] = os.path.join(state["folder"], "bar.FCStd")
    doc.saveAs(state["file"])
    App.closeDocument(doc.Name)


def export_at_once():
    """fixtures/drawing_two_sheets_no_window.FCStd: a box and a drawing with an empty second
    sheet, made by the AI connector without the window."""
    from fission180 import drawing_ui

    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = os.path.join(state["folder"], "two.FCStd")
    shutil.copy(os.path.join(here, "fixtures", "drawing_two_sheets_no_window.FCStd"), path)
    doc = App.openDocument(path)
    state.update(first="Drawing", second="Drawing001")
    drawing_ui.open_drawing(_page("first"))
    export()
    App.closeDocument(doc.Name)


def open_it():
    from fission180 import drawing_ui

    App.openDocument(state["file"])
    drawing_ui.open_drawing(_page("first"))
    h.wait_for(lambda: drawing_ui.active_page() is not None, "sheet 1 in its tab")
    h.wait_for(lambda: drawing_drawn(), "TechDraw drew the view")


def drawing_drawn():
    from fission180 import drawing

    return drawing.has_geometry(_view())


def _strokes(path):
    """How many line-drawing operators each page of a PDF has (its frame and title block are
    thousands: the letters are outlines)."""
    with open(path, "rb") as handle:
        data = handle.read()
    found = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            text = zlib.decompress(match.group(1))
        except zlib.error:
            text = match.group(1)
        lines = len(re.findall(rb"\sl\s", text))
        if lines > 5:
            found.append(lines)
    return found


def export():
    from fission180 import drawing_sheets, drawing_ui

    area = drawing_ui._area()
    before = len(area.subWindowList())
    changed = Gui.ActiveDocument.Modified
    one, all_ = (os.path.join(state["folder"], n) for n in ("one.pdf", "all.pdf"))
    drawing_sheets.export_pdf(_page("second"), one, _page("second"))
    drawing_sheets.export_pdf(_page("first"), all_, "all")
    strokes = _strokes(one)
    h.check("sheet 2 alone has its frame and title block", max(strokes or [0]) > FRAME, strokes)
    strokes = _strokes(all_)
    h.check(
        "both sheets have theirs in one PDF", len([s for s in strokes if s > FRAME]) >= 2, strokes
    )
    h.check("no tab left over", len(area.subWindowList()) == before, area.subWindowList())
    front = drawing_ui.active_page()
    h.check("sheet 1 still in front", front is not None and front.Name == state["first"], front)
    h.check("the design is not changed by it", Gui.ActiveDocument.Modified == changed)


def lines():
    return len(_view().CosmeticEdges)


def look_again():
    """(made without its tab: its thread lines come with the first change after that)"""
    App.ActiveDocument.getObject("Bar").Height = 41.0
    App.ActiveDocument.recompute()


def open_dialog():
    from fission180 import drawing

    h.wait_for(lambda: lines() == 2, "two thread lines on the view")
    x, y = drawing.view_position(_view())
    d.double_click_at(x, y)


def untick():
    p = d.panel_of("BaseViewPanel")
    if h.check("the view's dialog", p is not None, d.panel()):
        h.check("Thread Edges is ticked", p.thread_edges.isChecked())
        p.thread_edges.click()


def none_left():
    h.wait_for(lambda: lines() == 0, "unticked: no thread lines")


def cancel():
    d.cancel()


def back():
    h.wait_for(lambda: lines() == 2, "the lines are back")


def ok():
    none_left()
    d.ok()


def kept():
    h.check("OK: no thread lines", lines() == 0, lines())
    d.undo()


h.run(
    "drawing_unopened_sheets",
    [export_at_once, make, open_it, look_again]
    + [open_dialog, untick, none_left, cancel, back]
    + [open_dialog, untick, ok, kept, back],
    paced_by="state",
)
