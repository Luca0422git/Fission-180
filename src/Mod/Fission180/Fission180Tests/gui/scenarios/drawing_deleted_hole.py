# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing keeps up when what it measures goes, or its view changes (drawings bug hunt 3,
2026-12-21). Real input on the sheet; the hole is deleted by script (as the timeline's Delete
does it: the same function, one undo step).

The plate (drawing2_steps), a diameter on hole 2, the length of the bottom edge, a centre mark
on hole 2.
  A  hole 2 deleted: its dimension and centre mark are off the sheet, said in one sentence, with
     no error (TechDraw reported "2d reference is a Line" at every update, and the mark went
     onto hole 1); the PDF has no 10 mm; Ctrl+Z, Ctrl+Y, Ctrl+Z: back, gone, back
  B  the view double-clicked, 2:1 typed: the dimensions stay as far from the part as they were
     (they stood on it); Ctrl+Z
  C  Break View over the middle: the dimensions are still on the sheet, on the broken view, and in
     the PDF (they vanished with the hidden view); the break deleted with the Delete key: they
     are on the view again, where they were
  D  Centerline: the same edge clicked twice is refused with the reason
  E  Dimension: a double click on an edge measures the edge (not the 0 from it to itself)"""

import os
import shutil
import subprocess
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h

EDGE = (0.0, -25.0)
state = {}


def text(name):
    from fission180 import drawing

    return drawing.dimension_text(w.STORE[name])


def on_sheet(name):
    """The dimension is drawn on the sheet (its item in the page's scene is visible)."""
    dim = w.STORE[name]
    return bool(dim.Visibility and dim.ViewObject.Visibility and dim.References2D)


def marks():
    from fission180 import drawing

    return [[round(c, 2) for c in m["c"]] for m in drawing.center_marks(w.base())]


def pdf_text(what):
    """The words of the sheet's PDF without spaces (pdftotext cuts a slanted ⌀10 in two), or
    None without pdftotext."""
    from fission180 import drawing_sheets

    path = os.path.join(tempfile.mkdtemp(prefix="fission180_del_"), what + ".pdf")
    drawing_sheets.export_pdf(d.page(), path)
    if not h.check("%s: a PDF" % what, os.path.getsize(path) > 1000):
        return ""
    if shutil.which("pdftotext") is None:
        return None
    out = subprocess.run(["pdftotext", path, "-"], capture_output=True, text=True).stdout
    return "".join(out.split())


def place(name):
    dim = w.STORE[name]
    return round(dim.X.Value, 1), round(dim.Y.Value, 1)


def escape():
    d.key(QtCore.Qt.Key_Escape)


# -- A -------------------------------------------------------------------------------------------
def a_command():
    w.menu("GEOMETRY", "Center Mark")


def a_mark():
    w.click(*w.hole_top(w.HOLE2))


def a_ready():
    h.check("the centre mark on hole 2", marks() == [[20.0, 10.0]], marks())
    h.check("the diameter", text("dia") == "⌀10", text("dia"))
    state["at"] = place("len"), place("dia")


def a_delete():
    from fission180 import delete

    doc = App.ActiveDocument
    doc.openTransaction("Delete")
    delete.delete_steps(doc, [doc.Hole2])
    doc.recompute()
    doc.commitTransaction()


def said_hidden():
    from fission180 import RECENT

    return [t for t in RECENT if "A dimension on" in t and "is hidden" in t]


# The dimension is hidden as the hole goes; the sentence comes with the sheet's later look, once
# TechDraw has drawn the views again (drawing_ui.refresh_drawings, up to 1.5 s): on a busy machine
# the check came first and found no sentence (GitHub, run 51024792666).
a_delete.done = lambda: bool(said_hidden())
a_delete.done_what = "the sentence about the hidden dimension"


def gone(when):
    h.check("%s: its dimension is hidden" % when, not on_sheet("dia"), w.STORE["dia"].State)
    h.check("%s: its centre mark is gone, on no other hole" % when, marks() == [], marks())
    h.check("%s: the length is still there" % when, on_sheet("len") and text("len") == "80")


def back(when):
    h.check("%s: the dimension is back" % when, on_sheet("dia") and text("dia") == "⌀10")
    h.check("%s: the centre mark is back" % when, marks() == [[20.0, 10.0]], marks())


def a_gone():
    gone("deleted")
    said = said_hidden()
    h.check("said in one plain sentence", len(said) == 1, said)
    found = pdf_text("deleted")
    h.check("the PDF has the length, no diameter",
            found is None or ("80" in found and "⌀10" not in found), found)


def a_undo():
    d.undo()


def a_back():
    back("Ctrl+Z")
    d.redo()


def a_again():
    gone("Ctrl+Y")
    d.undo()


def a_last():
    back("Ctrl+Z again")
    found = pdf_text("undone")
    h.check("the PDF has the diameter again", found is None or "⌀10" in found, found)


# -- B -------------------------------------------------------------------------------------------
def b_open():
    d.double_click_at(*w.at(0, 0))


def b_scale():
    p = d.panel_of("BaseViewPanel")
    if h.check("the view's dialog", p is not None, d.panel()):
        d.set_combo_text(p.scale, "2:1")


def b_ok():
    d.ok()


def b_scaled():
    (lx, ly), (dx, dy) = state["at"]
    now = place("len"), place("dia")
    want = (lx, ly - 25.0), (dx + 40.0, dy + 25.0)
    near = all(abs(a - b) < 0.2 for p, q in zip(now, want) for a, b in zip(p, q))
    h.check("2:1: as far from the part as before", near, (now, want))
    h.check("they say the same", (text("len"), text("dia")) == ("80", "⌀10"))
    h.shot("b-scaled")
    d.undo()


def b_undone():
    h.check("Ctrl+Z: where they were", (place("len"), place("dia")) == state["at"], place("len"))


# -- C -------------------------------------------------------------------------------------------
def c_command():
    w.menu("CREATE", "Break View")


def c_view():
    w.click(0, 0)


def c_from():
    w.click(-12, 0)


def c_to():
    w.click(8, 0)


def c_ok():
    d.ok()


def broken():
    from fission180 import drawing

    return next((v for v in d.views() if v.TypeId == drawing.BROKEN), None)


def c_broken():
    view = broken()
    if not h.check("a broken view", view is not None):
        return
    for name, want in (("len", "80"), ("dia", "⌀10")):
        refs = w.STORE[name].References2D
        h.check(
            "%s is on it and says %s" % (name, want),
            on_sheet(name) and refs[0][0].Name == view.Name and text(name) == want,
            (refs, text(name)),
        )
    found = pdf_text("broken")
    h.check("both are in the PDF", found is None or ("80" in found and "⌀10" in found), found)
    h.shot("c-broken")
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(view)


def c_delete():
    d.key(QtCore.Qt.Key_Delete)


def c_deleted():
    h.check("the break is gone", broken() is None and w.base().Visibility, d.views())
    names = {w.STORE[n].References2D[0][0].Name for n in ("len", "dia")}
    h.check("they are on the view again", names == {w.base().Name}, names)
    h.check("where they were", (place("len"), place("dia")) == state["at"], place("len"))
    back("no break")


# -- D -------------------------------------------------------------------------------------------
def e_command():
    w.menu("GEOMETRY", "Centerline")


def e_first():
    w.click(*EDGE)


def e_second():
    w.click(*EDGE)


def e_refused():
    p = d.panel_of("CenterlinePanel")
    h.check("the same edge twice is refused", p is not None and "same edge" in p.message.text(),
            p and p.message.text())
    h.check("no centreline was made", len(w.base().CenterLines) == 0, w.base().CenterLines)


def e_ended():
    h.check("ended", d.panel() is None)


# -- E -------------------------------------------------------------------------------------------
def f_start():
    state["dims"] = len(w.dims())
    d.click_at(380, 250)
    d.key("d")


def f_first():
    w.click(*EDGE)


def f_again():
    w.click(*EDGE)


def f_kept():
    p = d.panel_of("DimensionPanel")
    h.check("a double click on an edge keeps it picked, with a word",
            p is not None and len(p.picks) == 1 and "Move away" in p.message.text(),
            p and (p.picks, p.message.text()))
    w.click(0.0, -50.0)


def f_placed():
    h.check("one dimension more, 80", len(w.dims()) == state["dims"] + 1, w.dims())
    from fission180 import drawing

    h.check("80", drawing.dimension_text(w.dims()[-1]) == "80", w.dims()[-1])


def g_start():
    state["undo"] = list(App.ActiveDocument.UndoNames)
    d.click_at(380, 250)
    d.key("d")


def g_pick():
    w.click(*EDGE)
    w.move(0.0, -60.0)


def g_left():
    names = list(App.ActiveDocument.UndoNames)
    h.check("a dimension picked and not placed leaves no undo step", names == state["undo"], names[:3])


h.run(
    "drawing_deleted_hole",
    [w.new_design("Gone")]
    + w.sheet_steps()
    + [d.wait_geometry(1500)]
    + w.dimension_steps("dia", [w.hole_top(w.HOLE2)], (45.0, 45.0), "Diameter")
    + w.dimension_steps("len", [EDGE], (0.0, -40.0), "DistanceX")
    + [a_command, a_mark, escape, a_ready, a_delete, a_gone, a_undo, a_back, a_again, a_last]
    + [b_open, b_scale, b_ok, b_scaled, b_undone]
    + [c_command, c_view, c_from, c_to, c_ok, c_broken, c_delete, c_deleted]
    + [e_command, e_first, e_second, e_refused, escape, e_ended]
    + [f_start, f_first, f_again, f_kept, f_placed, escape]
    + [g_start, g_pick, escape, escape, g_left],
    paced_by="state",
)
