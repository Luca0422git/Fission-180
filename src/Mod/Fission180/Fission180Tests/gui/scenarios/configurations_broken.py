# SPDX-License-Identifier: LGPL-2.1-or-later
"""A configuration that cannot be built (track D, docs/fission180/dev/tracks/d.md), with real input.

The part: a 40 x 20 x 10 block, width a parameter, a 2 mm round on one upright edge, which takes
(2 x 2 - pi x 2 x 2 / 4) x 10 = 8.584 mm3 away. Configurations Short (active, 7991.416), Long (60
wide, 11991.416) and Bad (a 30 mm round, which the 20 mm side has no room for).

A  CONFIGURE > Configuration Table, click in front of Bad: the table says which step fails and why.
   Click in front of Long: the words go, 11991.416. Short: 7991.416.
B  CONFIGURE > Export Configurations, all three ticked, OK: Short and Long are written, the dialog
   stays open and names Bad with the step. Cancel.
C  A drawing whose view shows Long: double-click the view, Configuration: Bad: refused in the dialog,
   the list says Long again and the view is still 60 long. OK.
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import configurations_steps as cs
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

OFF = (4 - math.pi) * 10
s = {"out": tempfile.mkdtemp()}


def length():
    """What the drawing's view shows, from end to end, in mm (it is drawn 1:1)."""
    boxes = [e.BoundBox for view in d.bases()[:1] for e in view.getVisibleEdges()]
    return round(max(b.XMax for b in boxes) - min(b.XMin for b in boxes), 3) if boxes else None


def setup():
    from fission180 import configurations as conf

    Gui.activateWorkbench("Fission180Workbench")
    doc, ids = cs.bracket()
    pad = doc.Pad
    upright = [
        "Edge%d" % (i + 1)
        for i, e in enumerate(pad.Shape.Edges)
        if abs(e.BoundBox.ZLength - 10) < 1e-6 and e.BoundBox.XMax < 1e-6 and e.BoundBox.YMax < 1e-6
    ]
    h.check("setup: the edge at the corner", len(upright) == 1, upright)
    fillet = doc.Body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base, fillet.Radius = (pad, upright), 2
    doc.recompute()
    radius = [
        a["aspect"]
        for a in conf.aspects(doc)
        if a["aspect"]["kind"] == "model" and a["aspect"].get("object") == "Fillet"
    ]
    (column,) = conf.add_columns(doc, radius[:1])
    (ids["bad"],) = conf.add_rows(doc)
    conf.rename_row(doc, ids["bad"], "Bad")
    conf.set_cell(doc, ids["bad"], column, "30 mm")
    doc.clearUndos()
    s.update(doc=doc.Name, ids=ids)
    h.fit()


def a_open():
    si.menu_item("CONFIGURE", "Configuration Table")


a_open.done = lambda: cs.table() is not None
a_open.done_what = "the Configuration Table is open"


def show_row(which):
    grid = cs.table().top
    cs.front(cs.table())
    rect = grid.visualItemRect(grid.item(grid.cell_of(s["ids"][which], "").row(), 0))
    w.click(grid.viewport(), rect.center())


def said():
    """The warning in the log is the point of this step, not an error of the program."""
    fresh = h.new_errors()
    h.check("only what fails is logged", all("Bad has a step that fails" in line for line in fresh), fresh)


def a_bad():
    show_row("bad")
    said()


a_bad.done = lambda: active() == s["ids"]["bad"]
a_bad.done_what = "Bad is active"


def a_words():
    words = cs.table().message.text()
    h.check("A: the table says what fails", "Bad" in words and "Fillet" in words, words)
    h.shot("A-bad")
    show_row("long")


a_words.done = lambda: active() == s["ids"]["long"]
a_words.done_what = "Long is active"


def a_long():
    h.check("A: the words are gone", cs.table().message.text() == "", cs.table().message.text())
    h.check("A: Long", abs(h.solid_volume() - (12000 - OFF)) < 1e-3, h.solid_volume())
    show_row("short")


a_long.done = lambda: active() == s["ids"]["short"]
a_long.done_what = "Short is active"


def a_short():
    h.check("A: Short", abs(h.solid_volume() - (8000 - OFF)) < 1e-3, h.solid_volume())
    cs.table().close()


def active():
    from fission180 import configurations

    return configurations.load(App.getDocument(s["doc"]))["active"]


def b_open():
    si.menu_item("CONFIGURE", "Export Configurations")


b_open.done = lambda: cs.select() is not None
b_open.done_what = "Export Configurations is open"


def b_export():
    dialog = cs.select()
    h.check("B: all three are ticked", len(dialog.picked()) == 3, dialog.picked())
    d.type_into(dialog.folder, s["out"])
    cs.ok(dialog)
    said()


b_export.done = lambda: cs.select() is not None and "Bad" in cs.select().message.text()
b_export.done_what = "the dialog names the one that was not written"
b_export.timeout_s = 120


def b_check():
    import Part

    words = cs.select().message.text()
    h.check("B: with its step", "Fillet" in words, words)
    names = sorted(os.listdir(s["out"]))
    h.check("B: the two others", names == ["Bracket-Long.step", "Bracket-Short.step"], names)
    got = [Part.read(os.path.join(s["out"], n)).Volume + OFF for n in names]
    h.check("B: 60 and 40 long", [round(v, 3) for v in got] == [12000, 8000], got)
    h.shot("B-export")
    cs.select().reject()


def c_draw():
    from fission180 import drawing, drawing_configuration

    doc = App.getDocument(s["doc"])
    page = drawing.create_drawing(doc, drawing.design_bodies(doc), contents="Full Assembly", sheet="A3")
    view = drawing.add_base_view(page, drawing.design_bodies(doc), 200, 150, "Top", scale=1.0)
    drawing_configuration.set_configuration(view, s["ids"]["long"])
    doc.recompute()
    doc.clearUndos()
    from fission180 import drawing_ui

    drawing_ui.open_drawing(page)


c_draw.done = lambda: length() == 60
c_draw.done_what = "the view shows Long"
c_draw.timeout_s = 120


def c_edit():
    d.wait_geometry()
    x, y = d.position(d.bases()[0])
    d.double_click_at(x, y)


c_edit.done = lambda: d.panel_of("BaseViewPanel") is not None
c_edit.done_what = "Edit View is open"


def c_bad():
    combo = d.panel_of("BaseViewPanel").configuration
    combo.setCurrentIndex(combo.findText("Bad"))  # (d.choose wants the list to say Bad after it)
    said()


c_bad.done = lambda: "Fillet" in d.panel_of("BaseViewPanel").message.text()
c_bad.done_what = "the dialog says what fails"
c_bad.timeout_s = 120


def c_check():
    panel = d.panel_of("BaseViewPanel")
    h.check("C: the list says Long", panel.configuration.currentText() == "Long")
    h.check("C: the view is Long", length() == 60, length())
    h.shot("C-drawing")
    d.ok()


c_check.done = lambda: d.panel() is None
c_check.done_what = "the dialog closed"


h.run(
    "configurations_broken",
    [
        setup,
        a_open,
        a_bad,
        a_words,
        a_long,
        a_short,
        b_open,
        b_export,
        b_check,
        c_draw,
        c_edit,
        c_bad,
        c_check,
    ],
    paced_by="state",
)
