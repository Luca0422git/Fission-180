# SPDX-License-Identifier: LGPL-2.1-or-later
"""One drawing made from start to end with real clicks, as a small workshop makes it (hunt report
drawing-workflows, 2026-12-22; gui/workflow_steps.py): the plate of the drawing2_* scenarios, 80 x
50 with two holes 10 across, on an A3.

New Drawing, a Top view 1:1, a section through hole 1, the length and the height, a hole table
clicked so near the sheet's right edge that it would hang off it, a hole note on each hole in one
go, the title block. Then the plate is made 100 long. Looked at before and after: the table inside
the frame, the numbers of the length and the height off the view and as far from it as before, two
notes, and a PDF that has the new length in it.
"""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui.workflow_steps import Job

state = {}
job = Job("plate")


def design():
    doc = App.newDocument("Workflow")
    doc.UndoMode = 1
    fx.plate(doc)


def _numbers():
    """{what the dimension says: how far its number is from its view's box}"""
    from fission180 import drawing

    x0, y0, x1, y1 = drawing.view_rect(job.view("base"))
    x, y = drawing.view_position(job.view("base"))
    found = {}
    for dim in drawing.annotations(d.page()):
        if dim.TypeId == drawing.DIMENSION and dim.References2D[0][0] is job.view("base"):
            u, v = x + dim.X.Value, y + dim.Y.Value
            away = max(x0 - u, u - x1, y0 - v, v - y1)
            found[drawing.dimension_text(dim)] = round(away, 2)
    return found


def look(when, length):
    from fission180 import drawing, drawing_annot, drawing_core, drawing_holetable, drawing_tools

    page = d.page()
    rect = drawing_tools.table_rect(drawing_holetable.tables_of(page)[0])
    frame = drawing_core.frame_rect(drawing.standard_of(page), drawing.sheet_of(page))
    inside = all(rect[i] >= frame[i] - 1e-6 and rect[i + 2] <= frame[i + 2] + 1e-6 for i in (0, 1))
    h.check("%s: the hole table inside the frame" % when, inside, (rect, frame))
    notes = [
        o
        for o in drawing.annotations(page)
        if drawing_annot.is_annotation(o)
        and drawing_annot.annotation_kind(o) == "holenote"
        and o.Visibility
    ]
    h.check("%s: two hole notes" % when, len(notes) == 2, notes)
    numbers = _numbers()
    h.check("%s: %s and 50" % (when, length), set(numbers) == {length, "50"}, numbers)
    return numbers


def before():
    state["numbers"] = look("made", "80")
    h.check("the numbers stand off the view", min(state["numbers"].values()) > 3.0, state)


def longer(doc):
    doc.getObject("Box").Length = 100.0


def after():
    was = state["numbers"]
    h.wait_for(lambda: _numbers() == {"100": was["80"], "50": was["50"]}, "the numbers to follow")
    now = look("100 long", "100")
    h.check("as far from the view as before", now == {"100": was["80"], "50": was["50"]}, now)


def written():
    path = os.path.join(state["folder"], "plate.pdf")
    h.check("a PDF", os.path.isfile(path) and os.path.getsize(path) > 5000, path)


state["folder"] = tempfile.mkdtemp(prefix="fission180_workflow_")
job.step("design", design)
job.new()
job.base("Top", (120, 200), "1:1")
job.section("base", [(-55, -10), (55, -10)], (120, 110))
job.dims("base", [([(-40, 0), (40, 0)], (120, 238)), ([(-10, -25), (-10, 25)], (66, 200))])
job.hole_table("base", (-40, -25), (390, 260))
job.hole_note("base", (-20, -5), (175, 262))
job.hole_note("base", (20, 15), (185, 250))
job.title(Description="Plate", Revision="A")
job.step("before", before)
job.change("longer", longer)
job.step("after", after)
job.save_pdf(state["folder"])
job.step("written", written)
job.total()
h.run("drawing_workflow", job.steps, paced_by="state")
