# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Configuration Table's bigger tools (track D2, docs/fission180/dev/tracks/d2-configurations.md), real clicks.

The part: a 40 x 20 x 10 block, width a parameter; configurations Short (active, 8000 mm3) and Long
(60 wide, 12000 mm3).

A  Spreadsheet > Export, the file changed (Short 50 wide, a third line Huge 100 wide, a cell nobody can
   read), Spreadsheet > Import: the list names all three; Import: the block is 10000 mm3, one undo step.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import configurations_steps as cs
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

FILE = os.path.join(tempfile.mkdtemp(), "sizes.xlsx")
s = {}


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc, s["ids"] = cs.bracket()
    s["doc"] = doc.Name
    s["save"], s["open"] = QtWidgets.QFileDialog.getSaveFileName, QtWidgets.QFileDialog.getOpenFileName
    # (the system's own file window cannot be driven here)
    QtWidgets.QFileDialog.getSaveFileName = staticmethod(lambda *_a, **_k: (FILE, "Spreadsheet (*.xlsx)"))
    QtWidgets.QFileDialog.getOpenFileName = staticmethod(lambda *_a, **_k: (FILE, ""))
    h.fit()


def doc():
    return App.getDocument(s["doc"])


def table():
    from fission180 import configurations

    return configurations.load(doc())


def names():
    return [r["name"] for r in table()["rows"]]


def a_open():
    si.menu_item("CONFIGURE", "Configuration Table")


a_open.done = lambda: cs.table() is not None
a_open.done_what = "the Configuration Table is open"


def sheet_entry(text):
    """Spreadsheet > `text`, picked in its menu."""
    window = cs.table()
    cs.front(window)
    entry = [a for a in window.sheet_button.menu().actions() if a.text() == text][0]
    entry.trigger()


def a_export():
    sheet_entry("Export to a Spreadsheet...")


a_export.done = lambda: os.path.isfile(FILE)
a_export.done_what = "the file is there"


def a_change():
    from fission180 import sheet_files

    h.check("A: the window says where", FILE in cs.table().note.text(), cs.table().note.text())
    h.shot("A-exported")
    lines = [[c.text if c.number is None else c.number for c in line] for line in sheet_files.read_file(FILE).lines]
    h.check("A: the file", lines[0] == ["Configuration", "width (mm)", "ID"], lines)
    h.check("A: the sizes", [line[:2] for line in lines[1:]] == [["Short", 40.0], ["Long", 60.0]], lines)
    lines[1][1], lines[2][1] = 50, "sixty"
    lines.append(["Huge", 100])
    sheet_files.write_file(FILE, lines)
    sheet_entry("Import from a Spreadsheet...")


def importer():
    window = getattr(cs.table(), "importer", None)
    return window if window is not None and window.isVisible() else None


a_change.done = lambda: importer() is not None
a_change.done_what = "the list of what changes is open"


def a_list():
    dialog = importer()
    texts = [
        dialog.list.topLevelItem(i).text(0) for i in range(dialog.list.topLevelItemCount())
    ]
    h.check("A: what the list has", texts == ["⚠ Cannot be read, stays as it is (1)", "Changes (1)",
                                              "New configurations (1)"], texts)  # fmt: skip
    bad = dialog.list.topLevelItem(0).child(0)
    h.check("A: the place", [bad.text(c) for c in (0, 1, 3, 4)] == ["Long", "width", "sixty", "3"],
            [bad.text(c) for c in range(5)])  # fmt: skip
    h.check("A: nothing done yet", abs(h.solid_volume() - 8000) < 1e-6 and names() == ["Short", "Long"])
    h.shot("A-import")
    cs.ok(dialog)


a_list.done = lambda: importer() is None and names() == ["Short", "Long", "Huge"]
a_list.done_what = "the file is in the table"


def a_done():
    h.check("A: the design follows", abs(h.solid_volume() - 10000) < 1e-6, h.solid_volume())
    h.check("A: one undo step", doc().UndoNames == ["Import Configuration Table"], doc().UndoNames)
    h.check("A: the table shows it", cs.table().top.rowCount() == 3, cs.table().top.rowCount())
    grid = cs.table().top
    wide = sum(grid.columnWidth(c) for c in range(grid.columnCount()))
    h.check("A: the columns still fill the table", wide >= grid.viewport().width() - 1, wide)
    h.shot("A-done")


def b_open():
    w.click(cs.table().series_button)


def series():
    window = getattr(cs.table(), "series", None)
    try:
        return window if window is not None and window.isVisible() else None
    except RuntimeError:
        return None


b_open.done = lambda: series() is not None
b_open.done_what = "Add Series is open"


def b_type():
    slot = series().slots[0]
    h.check("B: nothing to add yet", "first value" in series().message.text(), series().message.text())
    for box, text in ((slot.first, "50"), (slot.last, "200"), (slot.step, "25"), (series().pattern, "Arm {width}")):
        d.type_into(box, text)


b_type.done = lambda: series().plan is not None and len(series().plan.rows) == 5
b_type.done_what = "the count is there"


def b_add():
    said = series().summary.text()
    h.check("B: the count, and what is there already", said.startswith("5 new configurations. 2 are there"), said)
    h.shot("B-series")
    cs.ok(series())


b_add.done = lambda: series() is None and len(names()) == 8
b_add.done_what = "they are in the table"


def b_done():
    h.check("B: their names", names()[3:] == ["Arm 75", "Arm 125", "Arm 150", "Arm 175", "Arm 200"], names())
    h.check("B: the design stays", abs(h.solid_volume() - 10000) < 1e-6, h.solid_volume())
    h.check("B: one more undo step", len(doc().UndoNames) == 2, doc().UndoNames)


def c_open():
    from fission180 import configurations as conf

    s["steps"] = len(doc().UndoNames)
    long_ = [r["id"] for r in table()["rows"] if r["name"] == "Long"][0]
    conf.set_cell(doc(), long_, s["ids"]["width"], "3 mm - 3 mm")
    w.click(cs.table().check_button)


def checker():
    return cs.table().checker


c_open.done = lambda: checker() is not None and not checker().check.running
c_open.done_what = "every configuration is checked"
c_open.timeout_s = 120


def c_seen():
    window = checker()
    rows = {i.text(0): [i.text(c) for c in range(1, 5)] for i in
            (window.list.topLevelItem(k) for k in range(window.list.topLevelItemCount()))}  # fmt: skip
    h.check("C: in words", window.summary.text() == "7 of 8 configurations can be built.", window.summary.text())
    h.check("C: Arm 75", rows["Arm 75"][0].startswith("15000 mm") and "75 x 20 x 10 mm" in rows["Arm 75"][2], rows)
    h.check("C: Long says why", rows["Long"][0] == "" and "Long" in rows["Long"][3], rows["Long"])
    h.check("C: the design is untouched", abs(h.solid_volume() - 10000) < 1e-6, h.solid_volume())
    h.check("C: no undo step but the cell's", len(doc().UndoNames) == s["steps"] + 1, doc().UndoNames)
    h.shot("C-checked")


c_seen.done = lambda: not cs.table().top.cell_of(s["ids"]["long"]).icon().isNull()
c_seen.done_what = "Long is marked in the table"


def c_switch():
    grid = cs.table().top
    huge = [r["id"] for r in table()["rows"] if r["name"] == "Huge"][0]
    cs.front(cs.table())
    w.click(grid.viewport(), grid.visualItemRect(grid.item(grid.cell_of(huge).row(), 0)).center())


c_switch.done = lambda: abs(h.solid_volume() - 20000) < 1e-6
c_switch.done_what = "Huge is active"


def c_after():
    h.check("C: a switch outdates nothing", checker().check.outdated() == set(), checker().check.outdated())
    checker().close()


c_after.done = lambda: checker() is None
c_after.done_what = "the list is closed"


def d_damage():
    from fission180 import configurations as conf

    cs.table().close()
    store = conf.store(doc())
    store.Table = store.Table.replace('"3 mm - 3 mm"', '"3 mm')
    s["steps"] = len(doc().UndoNames)
    si.menu_item("CONFIGURE", "Configuration Table")


def repairer():
    from fission180 import configurations_repair_ui

    return configurations_repair_ui.current()


d_damage.done = lambda: repairer() is not None
d_damage.done_what = "Repair is open"


def d_repair():
    window = repairer()
    said = [window.list.item(i).text() for i in range(window.list.count())]
    h.check("D: the lost cell is named", any(t.startswith("Long, width") for t in said), said)
    h.shot("D-repair")
    cs.ok(window)


d_repair.done = lambda: cs.table() is not None and cs.table().top.rowCount() == 8
d_repair.done_what = "the table is there again"


def d_done():
    h.check("D: one undo step", len(doc().UndoNames) == s["steps"] + 1, doc().UndoNames)
    h.check("D: the design stays", abs(h.solid_volume() - 20000) < 1e-6, h.solid_volume())


def e_turned():
    import Part

    from fission180 import components, export

    turned = App.newDocument("Turned")
    part = components.new_component(turned, "Arm")
    bar = components.new_body_in(turned, part, label="Bar").newObject("PartDesign::AdditiveBox", "Box")
    bar.Length, bar.Width, bar.Height = 40, 10, 5
    part.Placement = App.Placement(App.Vector(100, 0, 0), App.Rotation(App.Vector(0, 0, 1), 90))
    turned.recompute()
    path = export.export_step(export.exportable_bodies(turned), os.path.join(os.path.dirname(FILE), "bar.step"))
    box = Part.read(path).BoundBox
    got = [round(v, 3) + 0.0 for v in (box.XMin, box.XMax, box.YMin, box.YMax, box.ZLength)]
    h.check("E: the bar stands where the component stands", got == [90, 100, 0, 40, 5], got)
    App.closeDocument(turned.Name)
    App.setActiveDocument(s["doc"])


def end():
    QtWidgets.QFileDialog.getSaveFileName, QtWidgets.QFileDialog.getOpenFileName = s["save"], s["open"]
    cs.table().close()


a_done.done = lambda: cs.table().top.rowCount() == 3
a_done.done_what = "the table shows the new one"

h.run(
    "configurations_tables",
    [
        setup,
        a_open,
        a_export,
        a_change,
        a_list,
        a_done,
        b_open,
        b_type,
        b_add,
        b_done,
        c_open,
        c_seen,
        c_switch,
        c_after,
        d_damage,
        d_repair,
        d_done,
        e_turned,
        end,
    ],
    paced_by="state",
)
