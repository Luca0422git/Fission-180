# SPDX-License-Identifier: LGPL-2.1-or-later
"""DRAWING > CREATE > Create Sketch in real FreeCAD without a window; run by
Fission180Tests/unit/test_drawing_sketch_freecad.py. Prints "drawing sketch check BAD <what>"
for every failed check and "drawing sketch check done <n>" at the end.

The plate (drawing_fixtures.plate, 80 x 50 x 10) in a Top view at 1:1 at (150, 170). On the view
a line from (-40, 0) to (40, 0), its own millimetres: on the sheet from (110, 170) to (190, 170);
at 2:1 from (70, 170) to (230, 170); the view 10 mm to the right: 10 more; dragged 6 mm up the
sheet at 2:1: 3 mm in the view, so 3 mm up at 1:1. On the sheet the same numbers stay."""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import drawing_fixtures as fx
from fission180 import drawing, drawing_annot

_count = [0]
SHAPES = [
    {"line": [-40.0, 0.0, 40.0, 0.0]},
    {"circle": [0.0, 10.0, 5.0]},
    {"text": "KEEP CLEAR", "at": [0.0, -10.0], "size": 5.0},
]
SHEET = [{"rect": [20.0, 30.0, 60.0, 50.0]}]


def _print(ok, what, detail=""):
    _count[0] += 1
    line = "drawing sketch check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail)
    print(line.encode("ascii", "backslashreplace").decode(), flush=True)


def near(a, b, tol=1e-6):
    return len(a) == len(b) and all(abs(p - q) <= tol for p, q in zip(a, b))


def line(obj):
    """The sketch's first line on the sheet: [x1, y1, x2, y2]."""
    return [p for p in drawing_annot.prims_of(obj) if p[0] == "line"][0][1:5]


def middle(obj):
    return (float(obj.X), float(obj.Y))


def make(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    body = fx.plate(doc)
    page = drawing.create_drawing(doc, [body], label=name)
    view = drawing.add_base_view(page, [body], 150.0, 170.0, orientation="Top", scale=1.0)
    doc.recompute()
    return doc, page, view


def check_engine():
    doc, page, view = make("DrawingSketch")
    doc.openTransaction("Create Sketch")
    data = {"kind": "sketch", "off": [0.0, 0.0], "shapes": SHAPES}
    on_view = drawing_annot.add_annotation(page, dict(data), view)
    doc.commitTransaction()
    on_sheet = drawing_annot.add_annotation(page, dict(data, shapes=SHEET), None)
    doc.recompute()
    _print(near(line(on_view), [110, 170, 190, 170]), "on the view", line(on_view))
    circle = [p for p in drawing_annot.prims_of(on_view) if p[0] == "circle"][0]
    _print(near(circle[1:4], [150, 180, 5]), "the circle", circle)
    rect = drawing_annot.prims_of(on_sheet)[0][1]
    _print(rect == [(20, 30), (60, 30), (60, 50), (20, 50)], "on the sheet", rect)
    _print("KEEP CLEAR" in on_view.Symbol and "<circle" in on_view.Symbol, "it is drawn")
    said = drawing_annot.describe(on_view)
    _print(said == "Sketch: a line, a circle, a text", "in words", said)

    # -- it goes with its view -----------------------------------------------------------------
    paper = middle(on_sheet)
    drawing.set_scale(view, 2.0)
    doc.recompute()
    drawing_annot.follow(page, geometry=True)
    _print(near(line(on_view), [70, 170, 230, 170]), "the view at 2:1", line(on_view))
    text = [p for p in drawing_annot.prims_of(on_view) if p[0] == "text"][0]
    _print(text[3] == 5.0, "the text keeps its height", text)
    on_view.Y = float(on_view.Y) + 6.0  # (a drag on the sheet)
    drawing_annot.follow(page)
    _print(near(line(on_view), [70, 176, 230, 176]), "dragged 6 mm up", line(on_view))
    drawing.set_scale(view, 1.0)
    view.X = float(view.X) + 10.0
    doc.recompute()
    drawing_annot.follow(page, geometry=True)
    _print(near(line(on_view), [120, 173, 200, 173]), "at 1:1, the view moved", line(on_view))
    _print(near(middle(on_sheet), paper), "the sheet's sketch stayed", (middle(on_sheet), paper))
    view.Rotation = 90.0
    doc.recompute()
    drawing_annot.follow(page, geometry=True)
    _print(near(line(on_view), [157, 130, 157, 210], 1e-4), "the view turned", line(on_view))
    view.Rotation = 0.0
    doc.recompute()
    drawing_annot.follow(page, geometry=True)

    # -- changed, one undo step, opened again ------------------------------------------------
    doc.openTransaction("Edit Sketch")
    now = drawing_annot.annotation_data(on_view)
    now["shapes"] = now["shapes"][:1]
    drawing_annot.update_annotation(on_view, now)
    doc.commitTransaction()
    _print("KEEP CLEAR" not in on_view.Symbol, "shapes taken away")
    doc.undo()
    _print("KEEP CLEAR" in on_view.Symbol, "one Undo brings them back")
    folder = tempfile.mkdtemp(prefix="fission180_sketch_")
    path = os.path.join(folder, "sketch.dxf")
    drawing.export_dxf(page, path)
    with open(path, encoding="utf-8", errors="replace") as handle:
        dxf = handle.read()
    _print("KEEP CLEAR" in dxf and "CIRCLE" in dxf, "in the DXF")
    before = line(on_view)
    path = os.path.join(folder, "sketch.FCStd")
    doc.saveAs(path)
    names = (page.Name, on_view.Name, on_sheet.Name, view.Name)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    page, on_view, on_sheet, view = (doc.getObject(n) for n in names)
    drawing_annot.follow(page, geometry=True)
    _print(near(line(on_view), before), "opened again: on the view", (line(on_view), before))
    _print(near(middle(on_sheet), paper), "opened again: on the sheet", middle(on_sheet))
    App.closeDocument(doc.Name)


def check_ai():
    from fission180.ai import headless

    doc, page, view = make("DrawingSketchAI")
    host = headless.HeadlessHost()

    def call(tool, **args):
        return headless.call(tool, args, host)["text"]

    answer = call("add_drawing_annotation", kind="sketch", view=view.Name, shapes=SHAPES)
    made = drawing_annot.annotations_of(page)
    _print("a line, a circle, a text" in answer and len(made) == 1, "the AI tool", answer)
    _print(near(line(made[0]), [110, 170, 190, 170]), "on the view", line(made[0]))
    answer = call("add_drawing_annotation", kind="sketch", shapes=[{"circle": [50, 50, 0]}])
    _print("more than 0" in answer, "it says what is wrong", answer)
    _print(len(drawing_annot.annotations_of(page)) == 1, "and adds nothing")
    answer = call("modify_drawing", kind="move", items=[made[0].Name], by=[0, 5])
    _print(near(line(made[0]), [110, 175, 190, 175]), "the AI tool moves it", answer)
    answer = call("modify_drawing", kind="delete", items=[view.Name])
    _print(not drawing_annot.annotations_of(page), "it goes with its deleted view", answer)
    App.closeDocument(doc.Name)


def main():
    for work in (check_engine, check_ai):
        try:
            work()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, work.__name__, repr(exc))
    print("drawing sketch check done %d" % _count[0], flush=True)
