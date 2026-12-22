# SPDX-License-Identifier: LGPL-2.1-or-later
"""Export Configurations and a drawing of a configuration (gap G-66) with real input.

The part: a 40 x 20 x 10 block, configurations Short (40 mm, active) and Long (60 mm).

A  CONFIGURE > Export Configurations: both ticked; type STEP; OK writes Bracket-Short.step
   (8000 mm3) and Bracket-Long.step (12000 mm3); the design is still Short, one tab.
B  Again with Short unticked and STL: the note says nothing is replaced; one file.
C  New Drawing > Configuration: Long; the Base View is 60 long though the design is Short;
   click to place it, OK.
D  Double-click the view, Configuration: Active: 40 long; back to Long, OK.
E  Change Long's width to 70 in the table's data: the drawing follows by itself: 70 long.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import configurations_steps as cs
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

s = {"out": tempfile.mkdtemp()}


def length(view):
    boxes = [e.BoundBox for e in view.getVisibleEdges()]
    if not boxes:
        return None
    return round((max(b.XMax for b in boxes) - min(b.XMin for b in boxes)) / float(view.Scale), 3)


def shows(wanted):
    return lambda: bool(d.bases()) and length(d.bases()[0]) == wanted


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc, s["ids"] = cs.bracket()
    s["doc"] = doc.Name
    h.fit()


def a_open():
    si.menu_item("CONFIGURE", "Export Configurations")


a_open.done = lambda: cs.select() is not None
a_open.done_what = "Export Configurations is open"


def a_export():
    dialog = cs.select()
    h.check("A: both are ticked", len(dialog.picked()) == 2, dialog.picked())
    d.type_into(dialog.folder, s["out"])
    h.shot("A-export")
    cs.ok(dialog)


a_export.done = lambda: cs.select() is None
a_export.done_what = "the files are written"
a_export.timeout_s = 120


def a_check():
    import Part

    names = sorted(os.listdir(s["out"]))
    h.check("A: a file each", names == ["Bracket-Long.step", "Bracket-Short.step"], names)
    got = [round(Part.read(os.path.join(s["out"], n)).Volume, 3) for n in names]
    h.check("A: 60 and 40 long", got == [12000, 8000], got)
    h.check("A: the design is still Short", abs(h.solid_volume() - 8000) < 1e-3)
    h.check("A: and the only one open", list(App.listDocuments()) == [s["doc"]])
    h.check("A: active", App.ActiveDocument.Name == s["doc"])


def b_open():
    si.menu_item("CONFIGURE", "Export Configurations")


b_open.done = lambda: cs.select() is not None
b_open.done_what = "Export Configurations is open"


def b_export():
    dialog = cs.select()
    d.type_into(dialog.folder, s["out"])
    h.check("B: says two are replaced", dialog.note.text().startswith("2 files"), dialog.note.text())
    short = dialog.rows()[0]
    rect = dialog.list.visualItemRect(short)
    w.click(dialog.list.viewport(), QtCore.QPoint(rect.left() + 9, rect.center().y()))
    h.check("B: Short unticked", len(dialog.picked()) == 1, dialog.picked())
    d.choose(dialog.type, "STL (Binary)")
    h.check("B: nothing replaced", dialog.note.text() == "", dialog.note.text())
    cs.ok(dialog)


b_export.done = lambda: cs.select() is None
b_export.done_what = "the file is written"
b_export.timeout_s = 120


def c_new():
    h.check("B: one STL", os.path.isfile(os.path.join(s["out"], "Bracket-Long.stl")))
    d.file_menu("New Drawing")


c_new.done = lambda: d.panel_of("CreateDrawingPanel") is not None
c_new.done_what = "Create Drawing is open"


def c_choose():
    p = d.panel_of("CreateDrawingPanel")
    h.check("C: follows the design at first", p.configuration.currentData() == "")
    d.choose(p.configuration, "Long")
    d.ok()


c_choose.done = shows(60)
c_choose.done_what = "the base view shows Long"
c_choose.timeout_s = 120


def c_place():
    h.check("C: the design is Short", conf_active() == s["ids"]["short"])
    p = d.panel_of("BaseViewPanel")
    h.check("C: the dialog says Long", p.configuration.currentText() == "Long")
    d.click_at(150, 150)
    h.shot("C-drawing")


def conf_active():
    from fission180 import configurations

    return configurations.load(App.getDocument(s["doc"]))["active"]


def c_ok():
    d.ok()


c_ok.done = lambda: d.panel() is None
c_ok.done_what = "the dialog closed"


def d_edit():
    d.wait_geometry()
    x, y = d.position(d.bases()[0])
    d.double_click_at(x, y)


d_edit.done = lambda: d.panel_of("BaseViewPanel") is not None
d_edit.done_what = "Edit View is open"


def d_active():
    d.choose(d.panel_of("BaseViewPanel").configuration, "Active (follows the design)")


d_active.done = shows(40)
d_active.done_what = "the view shows the design"


def d_long():
    d.choose(d.panel_of("BaseViewPanel").configuration, "Long")


d_long.done = shows(60)
d_long.done_what = "the view shows Long again"


def d_ok():
    d.ok()


d_ok.done = lambda: d.panel() is None
d_ok.done_what = "the dialog closed"


def e_change():
    from fission180 import configurations

    doc = App.getDocument(s["doc"])
    configurations.set_cell(doc, s["ids"]["long"], s["ids"]["width"], "70 mm")
    doc.recompute()


e_change.done = shows(70)
e_change.done_what = "the drawing follows the table"
e_change.timeout_s = 120


def e_check():
    h.check("E: the design is still Short", conf_active() == s["ids"]["short"])
    h.check("E: no copy left open", list(App.listDocuments()) == [s["doc"]])


h.run(
    "configurations_out",
    [
        setup,
        a_open,
        a_export,
        a_check,
        b_open,
        b_export,
        c_new,
        c_choose,
        c_place,
        c_ok,
        d_edit,
        d_active,
        d_long,
        d_ok,
        e_change,
        e_check,
    ],
    paced_by="state",
)
