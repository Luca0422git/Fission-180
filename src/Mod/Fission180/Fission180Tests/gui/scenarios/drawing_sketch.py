# SPDX-License-Identifier: LGPL-2.1-or-later
"""DRAWING > CREATE > Create Sketch with its dialog and the mouse.

The plate's Top view (drawing2_steps).
A  Click the view, then a line from its corner (the click snaps) nearly straight up: straight;
   Enter ends it. A rectangle, a circle round hole 1's centre (snapped), a text.
B  Move takes the rectangle 10 mm down, Delete the circle. OK: one sketch, one undo step.
C  Double-click on the line: the dialog again; Esc does not throw the sketch away; Cancel. A
   double-click inside the view, off the lines, does not open it.
D  A sketch on the empty sheet, then Cancel: nothing is left."""

import os
import shutil
import subprocess
import tempfile

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as wi
from PySide import QtCore

state = {}


def pdf_text():
    """The words of the sheet's PDF without spaces, or None without pdftotext."""
    from fission180 import drawing_sheets

    path = os.path.join(tempfile.mkdtemp(prefix="fission180_sketch_"), "sheet.pdf")
    drawing_sheets.export_pdf(d.page(), path)
    if shutil.which("pdftotext") is None:
        return None
    out = subprocess.run(["pdftotext", path, "-"], capture_output=True, text=True).stdout
    return "".join(out.split())


def panel():
    return d.panel_of("SketchPanel")


def tool(name):
    wi.click(panel().buttons[name])


def shapes():
    return panel().shapes


def near(a, b, tol=0.02):
    return len(a) == len(b) and all(abs(p - q) <= tol for p, q in zip(a, b))


# -- A ------------------------------------------------------------------------------------------
def a_command():
    w.menu("CREATE", "Create Sketch")


def a_view():
    if h.check("the Sketch dialog", panel() is not None, d.panel()):
        h.check("asks for the view first", "Click the view" in panel().hint.text())
        w.click(5.0, 3.0)


def a_line():
    h.check("drawn on the view", panel().view is not None and not shapes(), shapes())
    state["tol"] = panel().tolerance() / panel()._scale()
    w.click(-40.0 + 0.4 * state["tol"], -25.0 + 0.4 * state["tol"])
    w.move(-40.0, 10.0)
    w.click(-40.0 + 0.4 * state["tol"], 45.0)


def a_line_made():
    if h.check("one line", len(shapes()) == 1, shapes()):
        x1, y1, x2, y2 = shapes()[0]["line"]
        h.check("from the view's corner", near((x1, y1), (-40.0, -25.0), 1e-6), (x1, y1))
        h.check("straight up", abs(x2 + 40.0) < 1e-6 and abs(y2 - 45.0) < 0.5, (x2, y2))
    d.key(QtCore.Qt.Key_Return)


def a_rect():
    h.check("Enter ends the line, not the dialog", panel() is not None and panel().start is None)
    tool("rect")
    w.click(50.0, -20.0)
    w.move(60.0, 0.0)
    w.click(70.0, 5.0)


def a_circle():
    h.check("a rectangle", len(shapes()) == 2 and "rect" in shapes()[1], shapes())
    tool("circle")
    x, y = w.HOLE1
    w.click(x + 0.3 * state["tol"], y)
    w.click(x + 14.0, y)


def a_text():
    if h.check("a circle", len(shapes()) == 3 and "circle" in shapes()[2], shapes()):
        x, y, r = shapes()[2]["circle"]
        h.check("round the hole's centre", near((x, y), w.HOLE1, 1e-6), (x, y))
        h.check("14 mm", abs(r - 14.0) < 0.5, r)
    tool("text")
    w.click(-20.0, 35.0)


def a_no_text():
    h.check("a text needs its words", "Type the text" in panel().message.text())
    h.check("nothing was added", len(shapes()) == 3, shapes())
    w.type_into(panel().text, "KEEP CLEAR")
    w.click(-20.0, 35.0)


# -- B ------------------------------------------------------------------------------------------
def b_move():
    h.check("the text", shapes()[-1].get("text") == "KEEP CLEAR", shapes())
    h.shot("drawing_sketch_dialog")
    state["rect"] = shapes()[1]["rect"]
    tool("move")
    on = [k for k, b in panel().buttons.items() if b.isChecked()]
    h.check("only Move is pressed", on == ["move"], on)
    w.click(60.0, state["rect"][1])
    w.click(60.0, state["rect"][1] - 10.0)


def b_delete():
    x1, y1, x2, y2 = state["rect"]
    now = shapes()[1]["rect"]
    h.check("10 mm down", near(now, (x1, y1 - 10.0, x2, y2 - 10.0), 0.5), (state["rect"], now))
    tool("delete")
    x, y, r = shapes()[2]["circle"]
    w.click(x, y - r)


def b_ok():
    kinds = [next(iter(s)) for s in shapes()]
    h.check("the circle is gone", kinds == ["line", "rect", "text"], kinds)
    state["shapes"] = shapes()
    w.ok()


b_ok.done = lambda: d.panel() is None
b_ok.done_what = "the dialog is closed"


def b_made():
    found = w.annotations("sketch")
    h.check("one sketch on the sheet", len(found) == 1, found)
    d.undo()


b_made.done = lambda: not w.annotations("sketch")
b_made.done_what = "one Ctrl+Z takes the sketch away"


def b_undone():
    d.redo()


b_undone.done = lambda: len(w.annotations("sketch")) == 1
b_undone.done_what = "Ctrl+Y brings it back"


# -- C ------------------------------------------------------------------------------------------
def c_inside():
    d.double_click_at(*w.at(10.0, -5.0))


def c_line():
    h.check("off its lines: not the sketch's dialog", panel() is None, d.panel())
    if d.panel() is not None:
        w.cancel()
    d.double_click_at(*w.at(-40.0, 35.0))


c_line.done = lambda: panel() is not None
c_line.done_what = "a double-click on the line opens the sketch"


def c_esc():
    h.check("with its shapes", shapes() == state["shapes"], shapes())
    d.key(QtCore.Qt.Key_Escape)


def c_kept():
    if h.check("Esc keeps the dialog", panel() is not None):
        h.check("and says what to press", "OK keeps" in panel().message.text())
        w.cancel()


c_kept.done = lambda: d.panel() is None
c_kept.done_what = "the dialog is closed"


# -- D ------------------------------------------------------------------------------------------
def d_command():
    w.menu("CREATE", "Create Sketch")


def d_sheet():
    d.click_at(25.0, 25.0)
    tool("rect")
    d.click_at(25.0, 25.0)
    d.click_at(45.0, 40.0)


def d_cancel():
    h.check("on the sheet", panel().view is None, panel().view)
    got = shapes()[0]["rect"] if shapes() else []
    h.check("in the sheet's millimetres", near(got, (25.0, 25.0, 45.0, 40.0), 0.5), got)
    w.cancel()


d_cancel.done = lambda: d.panel() is None
d_cancel.done_what = "the dialog is closed"


def d_nothing():
    found = w.annotations("sketch")
    h.check("Cancel leaves nothing behind", len(found) == 1, found)
    text = pdf_text()
    h.check("the sketch's text is in the PDF", text is None or "KEEPCLEAR" in text, text)


h.run(
    "drawing_sketch",
    [w.new_design("DrawingSketch")]
    + w.sheet_steps()
    + [d.wait_geometry(1500), a_command, a_view, a_line, a_line_made, a_rect, a_circle, a_text]
    + [a_no_text, b_move, b_delete, b_ok, b_made, b_undone, c_inside, c_line, c_esc, c_kept]
    + [d_command, d_sheet, d_cancel, d_nothing],
    paced_by="state",
)
