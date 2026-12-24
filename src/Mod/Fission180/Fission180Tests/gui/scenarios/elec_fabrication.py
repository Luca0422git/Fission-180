# SPDX-License-Identifier: LGPL-2.1-or-later
"""The files for the board maker, in the window (electronics_fab_ui.py), with the lamp of ecad_lamp.py.

  A  2D PCB, Export Gerber...: the window; nothing wrong; the board as it comes back, from above
  B  One layer, two over each other, the board from below, the lists as tables
  C  Another maker: other columns; a kind of file unticked is not in the list
  D  Saved into a folder: the count said, Open Folder; saved again: what is replaced is said before
  E  One zip with everything
  F  A connection taken away: said in red before anything is written, and it still writes
  G  Bill of Materials and Pick-and-Place List: the table, the choices, saved
  H  The same command from the 3D PCB; the design has not changed"""

import os
import shutil
import tempfile
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests import ecad_lamp
from Fission180Tests.gui import harness as h

keep = {"folder": tempfile.mkdtemp(prefix="fission180-elec-fab-")}


def window(name="Fission180ElecFabrication"):
    return next((one for one in h.top_widgets() if one.objectName() == name and one.isVisible()), None)


def part(name, of=None):
    return (of or window()).findChild(QtWidgets.QWidget, name)


def press(name, of=None):
    QtTest.QTest.mouseClick(part(name, of), QtCore.Qt.LeftButton)
    h.settle()


def tick(name, of=None):
    box = part(name, of)
    QtTest.QTest.mouseClick(box, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(9, box.height() // 2))
    h.settle()


def titles():
    listed = part("Fission180ElecFabFiles")
    return [listed.item(n).text() for n in range(listed.count())]


def choose(title, mods=QtCore.Qt.NoModifier):
    listed = part("Fission180ElecFabFiles")
    item = listed.item(titles().index(title))
    listed.scrollToItem(item)
    QtTest.QTest.mouseClick(listed.viewport(), QtCore.Qt.LeftButton, mods, listed.visualItemRect(item).center())
    h.settle()


def said():
    return part("Fission180ElecFabSaid").text()


def run(name):
    h.check("%s can run" % name, Gui.Command.get(name).isActive())
    Gui.runCommand(name)


def text_now():
    from fission180 import electronics
    from fission180.ecad import store

    return store.dump(electronics.read(keep["obj"]))


# ------------------------------------------------------------------------------------------------- A
def a_open():
    from fission180 import electronics, electronics_ui

    for name in ("ElecFabMaker", "ElecFabKinds", "ElecFabTogether"):
        App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180").RemString(name)
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("ElecFab")
    doc.UndoMode = 1
    keep["obj"] = electronics.create(doc, "Lamp", design=ecad_lamp.lamp())
    keep["text"] = text_now()
    electronics_ui.open_editor("elec_pcb", keep["obj"])


def in_pcb():
    from fission180 import electronics_ui

    return electronics_ui.editor_in_front() == "elec_pcb"


a_open.done = in_pcb
a_open.done_what = "the 2D PCB in front"


def a_window():
    run("Fission180_ElecFabrication")


a_window.done = lambda: window() is not None
a_window.done_what = "the window with the files"


def a_look():
    words = part("Fission180ElecFabWords").toPlainText()
    h.check("A1 nothing wrong is found", "found nothing wrong" in words, words[:200])
    h.check("A2 what the form asks", "30 mm x 20 mm" in words, words[:400])
    h.check("A3 the board first, then its layers", titles()[:3] == ["The board from above", "The board from below", "Copper, top"], titles())
    h.check("A4 the picture is the board", len(part("Fission180ElecFabCanvas").scene.items) == 5, len(part("Fission180ElecFabCanvas").scene.items))
    h.shot("from above")


# ------------------------------------------------------------------------------------------------- B
def b_layers():
    canvas = part("Fission180ElecFabCanvas")
    choose("Copper, top")
    h.check("B1 one layer, its file named", "Lamp-F_Cu.gtl" in part("Fission180ElecFabCaption").text(), part("Fission180ElecFabCaption").text())
    choose("Holes with copper", QtCore.Qt.ControlModifier)
    h.check("B2 two over each other", len(canvas.scene.layers) == 2 and not canvas.view.flip, len(canvas.scene.layers))
    h.shot("copper and holes")
    choose("The board from below")
    h.check("B3 from below it is turned over", canvas.view.flip)
    h.shot("from below")
    choose("Bill of materials")
    table = part("Fission180ElecFabTable")
    h.check("B4 the list as a table", table.isVisible() and table.rowCount() == 3, table.rowCount())
    h.shot("parts table")


# ------------------------------------------------------------------------------------------------- C
def heads():
    table = part("Fission180ElecFabTable")
    return [table.horizontalHeaderItem(n).text() for n in range(table.columnCount())]


def c_maker():
    keep["heads"] = heads()
    maker = part("Fission180ElecFabMaker")
    maker.setCurrentIndex(maker.findData("jlcpcb"))
    h.settle()
    h.check("C1 the maker's own columns", heads() != keep["heads"] and part("Fission180ElecFabTable").isVisible(), heads())
    tick("Fission180ElecFab_bom")
    h.check("C2 a kind that is not wanted is gone", "Bill of materials" not in titles() and "Copper, top" in titles(), titles())
    tick("Fission180ElecFab_bom")
    h.check("C3 and comes back", "Bill of materials" in titles(), titles())
    kinds = ["Fission180ElecFab_" + kind for kind in ("gerber", "bom", "positions", "drawing")]
    for name in kinds:
        tick(name)
    h.check("C4 nothing wanted: nothing shown, nothing to save", not part("Fission180ElecFabCanvas").scene.items and not titles()
            and not part("Fission180ElecFabSave").isEnabled(), titles())
    for name in kinds:
        tick(name)
    h.check("C5 all again", part("Fission180ElecFabCanvas").scene.items and part("Fission180ElecFabSave").isEnabled(), titles())


# ------------------------------------------------------------------------------------------------- D
def d_save():
    from fission180 import export_ui

    keep["opened"] = []
    export_ui.OPEN_FOLDER = keep["opened"].append
    where = os.path.join(keep["folder"], "all files")
    part("Fission180ElecFabFolder").setText(where)
    press("Fission180ElecFabSave")
    there = sorted(os.listdir(where))
    h.check("D1 the end is said", said().startswith("%d files in %s" % (len(there), where)), said())
    h.check("D2 with a zip to upload", "Upload Lamp-gerbers.zip" in said() and "Lamp-gerbers.zip" in there, there)
    h.check("D3 the drawing is a PDF", open(os.path.join(where, "Lamp-drawing.pdf"), "rb").read(5) == b"%PDF-")
    h.shot("saved")
    press("Fission180ElecFabOpen")
    h.check("D4 Open Folder opens it", keep["opened"] == [where], keep["opened"])
    shutil.copy(os.path.join(where, "Lamp-drawing.pdf"), os.path.join(h.OUT_DIR, "elec_fabrication-drawing.pdf"))
    part("Fission180ElecFabFolder").setText(where + "/x")
    part("Fission180ElecFabFolder").setText(where)
    h.check("D5 what will be replaced is said before", said().startswith("%d files" % len(there)) and "replaced" in said(), said())
    part("Fission180ElecFabFolder").setText("somewhere")
    press("Fission180ElecFabSave")
    h.check("D6 half a path is not guessed", "whole path" in said(), said())


# ------------------------------------------------------------------------------------------------- E
def e_zip():
    where = os.path.join(keep["folder"], "zip")
    part("Fission180ElecFabFolder").setText(where)
    part("Fission180ElecFabTogether").setCurrentIndex(1)
    press("Fission180ElecFabSave")
    h.check("E1 one file", os.listdir(where) == ["Lamp-fabrication.zip"] and said().startswith("1 file in"), said())
    with zipfile.ZipFile(os.path.join(where, "Lamp-fabrication.zip")) as pack:
        h.check("E2 with everything in it", {"Lamp-F_Cu.gtl", "Lamp-PTH.drl", "Lamp-drawing.pdf"} < set(pack.namelist()), pack.namelist())
    press("Fission180ElecFabClose")
    h.expect_no_errors("the window with the files")


e_zip.done = lambda: window() is None
e_zip.done_what = "the window closed"


# ------------------------------------------------------------------------------------------------- F
def f_break():
    from fission180 import electronics

    h.check("F1 the design is as it was", text_now() == keep["text"])
    with electronics.edit(keep["obj"], "Take a trace away") as design:
        design.board.tracks = design.board.tracks[1:]
    run("Fission180_ElecCamPreview")


f_break.done = lambda: window() is not None
f_break.done_what = "the window again"


def f_told():
    words = part("Fission180ElecFabWords").toPlainText()
    h.check("F2 it says what is not ready", "Not ready to be made" in words and "still open" in words, words[:300])
    h.check("F3 the maker of last time", part("Fission180ElecFabMaker").currentData() == "jlcpcb")
    h.check("F3b and how it was saved", part("Fission180ElecFabTogether").currentData() is True)
    part("Fission180ElecFabTogether").setCurrentIndex(0)
    h.shot("not ready")
    from fission180 import theme

    before = theme.name()
    for look in ("light", "neon"):
        theme.set_theme(look)
        h.settle()
        h.shot("not ready " + look)
    theme.set_theme(before)
    h.settle()
    part("Fission180ElecFabFolder").setText(os.path.join(keep["folder"], "open"))
    press("Fission180ElecFabSave")
    h.check("F4 it writes all the same, and says so", "files in" in said() and "Not ready" in said(), said())
    press("Fission180ElecFabClose")
    App.ActiveDocument.undo()


f_told.done = lambda: window() is None
f_told.done_what = "the window closed"


# ------------------------------------------------------------------------------------------------- G
def g_bom():
    run("Fission180_ElecBom")


g_bom.done = lambda: window("Fission180ElecList_bom") is not None
g_bom.done_what = "the Bill of Materials"


def g_bom_look():
    from fission180 import export_ui

    box = window("Fission180ElecList_bom")
    table = part("Fission180ElecListTable", box)
    h.check("G1 its lines", table.rowCount() == 3 and "3 parts to buy" in part("Fission180ElecListNote", box).text(), part("Fission180ElecListNote", box).text())
    h.shot("bill of materials")
    press("Fission180ElecListCopy", box)
    copied = QtWidgets.QApplication.clipboard().text().splitlines()
    h.check("G2 Copy: a line for each and the headings", len(copied) == 4 and "\t" in copied[0], copied[:2])
    path = os.path.join(keep["folder"], "parts.csv")
    export_ui.SAVE_DIALOG = lambda *_a: path
    press("Fission180ElecListSave", box)
    h.check("G3 saved", os.path.exists(path) and path in part("Fission180ElecListSaid", box).text(), part("Fission180ElecListSaid", box).text())
    press("Fission180ElecListClose", box)
    run("Fission180_ElecPositions")


g_bom_look.done = lambda: window("Fission180ElecList_positions") is not None
g_bom_look.done_what = "the Pick-and-Place List"


def g_places():
    box = window("Fission180ElecList_positions")
    table = part("Fission180ElecListTable", box)
    before = [table.item(0, n).text() for n in range(table.columnCount())]
    tick("Fission180ElecList_positions_inch", box)
    after = [table.item(0, n).text() for n in range(table.columnCount())]
    h.check("G4 inches are other numbers", before != after, (before, after))
    h.shot("pick and place")
    press("Fission180ElecListClose", box)


g_places.done = lambda: window("Fission180ElecList_positions") is None
g_places.done_what = "the list closed"


# ------------------------------------------------------------------------------------------------- H
def h_3d():
    from fission180 import electronics_ui

    electronics_ui.show_board3d(keep["obj"])


def in_3d():
    from fission180 import electronics_board3d, electronics_ui

    return electronics_ui.editor_in_front() is None and electronics_board3d.component(keep["obj"]) is not None


h_3d.done = in_3d
h_3d.done_what = "the 3D board"


def h_window():
    keep["text3d"] = text_now()
    run("Fission180_ElecFabrication")


h_window.done = lambda: window() is not None
h_window.done_what = "the window over the 3D board"


def h_end():
    from fission180 import export_ui

    h.shot("from the 3D PCB")
    press("Fission180ElecFabClose")
    h.check("H1 the design is as it was", text_now() == keep["text3d"])
    export_ui.OPEN_FOLDER = export_ui.SAVE_DIALOG = None
    shutil.rmtree(keep["folder"], ignore_errors=True)
    h.expect_no_errors("the lists and the 3D PCB")


h.run(
    "elec_fabrication",
    [a_open, a_window, a_look, b_layers, c_maker, d_save, e_zip, f_break, f_told, g_bom, g_bom_look, g_places, h_3d, h_window, h_end],
    paced_by="state",
)
