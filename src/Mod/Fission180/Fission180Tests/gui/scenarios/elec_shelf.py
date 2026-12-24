# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts from outside the design, in the real window: libraries on this computer and My Library's electronic half
(electronics_my_library.py, electronics_my_library_ui.py). Every file is made here.

  A  Place Component finds a part of a KiCad library on this computer, shows it, and it is placed
  B  Libraries on This Computer: switched off, a folder added, Close
  C  a part website's zip goes straight into My Library
  D  Copy to My Library, with what is known about the part
  E  another design places both; saved, closed and opened without the libraries: the same
  F  INSERT > My Library in a design without electronics: a zip dropped on it, the search, the part's 3D model as a component, on Move;
     and over a design with electronics: the part on the schematic's pointer
  G  Dark, Light, Neon Lights
"""

import os
import shutil
import tempfile
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

G = 2_540_000
state = {}


def mine():
    from fission180 import electronics_my_library

    return electronics_my_library


def sch():
    from fission180 import electronics_sch_ui

    return electronics_sch_ui.current()


def library():
    from fission180 import electronics_library_ui

    return electronics_library_ui.current()


def press(button):
    QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
    h.settle()


def ok(window):
    press(window.buttons.button(QtWidgets.QDialogButtonBox.Ok))


def look_for(words):
    panel = sch().place_panel
    sch().show_panel(panel)
    panel.search.setFocus()
    panel.search.clear()
    QtTest.QTest.keyClicks(panel.search, words)
    panel.fill()
    h.settle()
    return [panel.tree.topLevelItem(n).text(0) for n in range(panel.tree.topLevelItemCount())]


def put(x, y):
    press(sch().place_panel.button)
    sheet = sch().canvas
    px, py = sheet.view.to_px(x * G, y * G)
    spot = QtCore.QPoint(round(px), round(py))
    h.pointer_to(sheet, spot)
    QtTest.QTest.mouseClick(sheet, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)
    QtTest.QTest.keyClick(sheet, QtCore.Qt.Key_Escape)
    h.settle()


def names():
    return sorted(one.name for one in mine().PROVIDER.search("") if one.origin == "mine")


def a_new():
    from Fission180Tests.headless.elec_my_library_check import made

    folder = state["folder"] = tempfile.mkdtemp(prefix="fission180-shelf-")
    state["env"] = {key: os.environ.get(key) for key in ("FISSION180_MY_LIBRARY", "FISSION180_KICAD")}
    os.environ["FISSION180_MY_LIBRARY"] = os.path.join(folder, "My Library")
    os.environ["FISSION180_KICAD"] = os.path.join(folder, "kicad")
    make = os.path.join(folder, "make")
    made(make, "REG8", 5, "REG8.step", (0, 0, -20))
    for one, where in (("REG8.kicad_sym", "symbols"), ("REG8.pretty", "footprints"), ("REG8.step", "")):
        os.makedirs(os.path.join(folder, "kicad", where), exist_ok=True)
        shutil.move(os.path.join(make, one), os.path.join(folder, "kicad", where, one))
    made(os.path.join(folder, "Team parts"), "REG6", 3)
    state["zip"] = os.path.join(folder, "REG7.zip")
    with zipfile.ZipFile(state["zip"], "w") as box:
        for one, inside in zip(made(make, "REG7", 4), ("REG7.kicad_sym", "REG7.kicad_mod", "REG7.step")):
            box.write(one, inside)
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("Shelf")
    Gui.runCommand("Fission180_NewElectronicsDesign")


a_new.done = lambda: sch() is not None and mine().ready()
a_new.done_what = "the schematic is in front and the libraries are read"


def a_find():
    panel = sch().place_panel
    panel.search.clear()
    panel.fill()
    rows = [panel.tree.topLevelItem(n).text(0) for n in range(panel.tree.topLevelItemCount())]
    h.check("A1 it says that KiCad's library is searched too", any("Type to search" in one for one in rows), rows)
    heads = look_for("reg8")
    h.check("A2 found in the library on this computer", heads == ["KiCad 9.0: REG8 (1)"], heads)
    h.check("A3 with its pictures", panel.symbol.scene is not None and panel.footprint.scene is not None and panel.button.isEnabled(), panel.words.text())
    h.shot("found")
    put(30, 20)
    h.check("A4 placed", sorted(sch().nets.parts) == ["U1"], sorted(sch().nets.parts))
    h.check("A5 and a part of the design", [one.name for one in sch().design.library.parts] == ["REG8"])
    h.shot("placed")


def b_open():
    press(sch().place_panel.where)
    state["window"] = next(one for one in QtWidgets.QApplication.topLevelWidgets() if one.objectName() == "Fission180ElecLibraries" and one.isVisible())


b_open.done = lambda: mine().progress() is None
b_open.done_what = "the libraries are read"


def b_switch():
    window, tree = state["window"], state["window"].tree
    rows = [(tree.topLevelItem(n).text(0), tree.topLevelItem(n).text(1)) for n in range(tree.topLevelItemCount())]
    h.check("B1 both are listed", rows == [("My Library", "empty"), ("KiCad 9.0", "1")], rows)
    window.add_folder(os.path.join(state["folder"], "Team parts"))
    tree.topLevelItem(1).setExpanded(True)
    h.settle()


b_switch.done = lambda: mine().ready()
b_switch.done_what = "the new folder is read"


def b_tick():
    window, tree = state["window"], state["window"].tree
    h.check("B2 the folder is there with its part", tree.topLevelItem(2).text(0) == "Team parts" and tree.topLevelItem(2).text(1) == "1", tree.topLevelItem(2).text(1))
    h.shot("libraries")
    item = tree.topLevelItem(1)
    tree.setCurrentItem(item)
    tree.setFocus()
    QtTest.QTest.keyClick(tree, QtCore.Qt.Key_Space)
    h.settle()


b_tick.done = lambda: not mine().places()[1].on
b_tick.done_what = "KiCad's is switched off"


def b_close():
    ok(state["window"])
    state["window"] = None
    h.check("B3 not found any more", look_for("reg8") == ["In this design (1)"], look_for("reg8"))
    heads = look_for("reg6")
    h.check("B4 the added one is", heads == ["Team parts: REG6 (1)"], heads)
    mine().switch(mine().places()[1].key, True)
    Gui.runCommand("Fission180_ElecLibrary")


b_close.done = lambda: library() is not None
b_close.done_what = "the Library tab is in front"


def c_zip():
    window = library().import_library(path=state["zip"])
    window.license.setText("CC0")
    window.source.setText("a website")
    window.into.setCurrentIndex(1)
    h.settle()
    h.shot("zip")
    before = App.ActiveDocument.UndoCount
    ok(window)
    h.check("C1 it is in My Library", names() == ["REG7"], names())
    h.check("C2 and not in this design", App.ActiveDocument.UndoCount == before and len(library().design.library.parts) == 1)
    top = os.path.join(state["folder"], "My Library", "Electronics")
    files = sorted(one for _r, _d, many in os.walk(top) for one in many)
    h.check("C3 as ordinary KiCad files", "REG7.kicad_sym" in files and len(files) == 3, files)
    for one in list(QtWidgets.QApplication.topLevelWidgets()):
        if one.isVisible() and one.objectName() == "Fission180ElecLibNotes":
            one.close()


def d_copy():
    library().show_part("REG8")
    library().dialog = None
    library().to_my_library()


d_copy.done = lambda: library().dialog is not None
d_copy.done_what = "it asks what is known about the part"


def d_checks():
    window = library().dialog
    for label, text in (("Category", "Regulators"), ("Supplier", "Shop"), ("Part number", "R-8")):
        box = window.box.box(label)
        box.setFocus()
        box.selectAll()
        QtTest.QTest.keyClicks(box, text)
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Tab)
        h.settle()
    h.shot("keep")
    ok(window)
    one = next((one for one in mine().PROVIDER.search("reg8") if one.origin == "mine"), None)
    import Part

    from fission180 import electronics_library

    path = os.path.join(state["folder"], "red.step")
    electronics_library._write_step(Part.makeBox(1, 1, 1), [("#ff0000", 1.0)] * 6, path)
    _shape, colours = electronics_library.read_step(path)
    h.check("D2 a STEP file it writes has the colours", len(colours) == 6 and colours[0][0] == "#ff0000", colours[:2])
    h.check("D1 it is in My Library", one is not None and (one.category, one.supplier, one.number) == ("Regulators", "Shop", "R-8"), one)


def e_other():
    App.newDocument("Other")
    Gui.runCommand("Fission180_NewElectronicsDesign")


e_other.done = lambda: sch() is not None and sch().obj.Document.Name == "Other" and mine().ready()
e_other.done_what = "another design's schematic is in front"


def e_place():
    heads = look_for("")
    h.check("E1 My Library is listed at once", heads[0] == "My Library (2)", heads[:3])
    h.shot("mine")
    for x, name in ((20, "reg7"), (40, "reg8")):
        heads = look_for(name)
        h.check("E2 %s comes from My Library first" % name, heads[0] == "My Library (1)", heads)
        put(x, 20)
    h.check("E3 both are placed", sorted(sch().nets.parts) == ["U1", "U2"], sorted(sch().nets.parts))
    from fission180 import electronics

    doc = App.ActiveDocument
    state["file"] = os.path.join(state["folder"], "other.FCStd")
    state["before"] = electronics.read(electronics.designs(doc)[0]).library.to_dict()
    doc.saveAs(state["file"])
    App.closeDocument(doc.Name)
    h.settle()
    shutil.move(os.path.join(state["folder"], "My Library"), os.path.join(state["folder"], "away"))
    App.openDocument(state["file"])
    h.settle()
    found = electronics.designs(App.ActiveDocument)
    h.check("E4 opened without My Library: the same", electronics.read(found[0]).library.to_dict() == state["before"])
    shutil.move(os.path.join(state["folder"], "away"), os.path.join(state["folder"], "My Library"))
    mine().refresh()


def common():
    from fission180 import my_library_ui

    return my_library_ui.MyLibraryWindow.last


def f_open():
    App.newDocument("Case")
    h.settle()
    Gui.runCommand("Fission180_MyLibrary")


def _shown():
    window = common()
    return window is not None and window.isVisible() and not window.busy()


f_open.done = _shown
f_open.done_what = "INSERT > My Library is open"


def f_drop():
    from Fission180Tests.headless.elec_my_library_check import made

    path = os.path.join(state["folder"], "REG5.zip")
    with zipfile.ZipFile(path, "w") as box:
        for one, inside in zip(made(os.path.join(state["folder"], "make"), "REG5", 2), ("REG5.kicad_sym", "REG5.kicad_mod", "REG5.step")):
            box.write(one, inside)
    window = common()
    mime = QtCore.QMimeData()
    mime.setUrls([QtCore.QUrl.fromLocalFile(path)])
    where = QtCore.QPointF(window.rect().center())
    QtWidgets.QApplication.sendEvent(window, QtGui.QDragEnterEvent(where.toPoint(), QtCore.Qt.CopyAction, mime, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier))
    QtWidgets.QApplication.sendEvent(window, QtGui.QDropEvent(where, QtCore.Qt.CopyAction, mime, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier))


f_drop.done = lambda: _shown() and "REG5" in names()
f_drop.done_what = "the dropped zip is in My Library"


def f_search():
    common().search.setText("reg")


f_search.done = lambda: _shown() and "REG7" in _cards()
f_search.done_what = "the search has the electronic parts"


def _cards():
    return [common().cards.item(n).text() for n in range(common().cards.count())]


def f_plain():
    window = common()
    h.check("F1 the window finds them, My Library's first", set(_cards()[:3]) == {"REG5", "REG7", "REG8"}, _cards()[:6])
    window.cards.setCurrentRow(_cards().index("REG7"))
    h.settle()
    h.shot("window")
    press(window.insert)


f_plain.done = lambda: Gui.Control.activeDialog()
f_plain.done_what = "Move is open on the new component"


def f_checks():
    from fission180 import commands

    doc = App.getDocument("Case")
    parts = [one for one in doc.Objects if one.TypeId == "App::Part"]
    h.check("F2 one component with the part's 3D model", len(parts) == 1 and parts[0].Label == "REG7", [one.Label for one in parts])
    commands.finish_open_dialog()
    h.settle()
    Gui.ActiveDocument.ActiveView.viewIsometric()
    Gui.SendMsgToActiveView("ViewFit")
    h.shot("component")
    doc.undo()
    h.check("F3 Undo takes it out", not [one for one in doc.Objects if one.TypeId == "App::Part"], doc.UndoNames)


def f_back():
    from fission180 import electronics

    doc = next(one for one in App.listDocuments().values() if electronics.designs(one) and one.FileName)
    App.setActiveDocument(doc.Name)
    state["other"] = doc.Name
    h.settle()
    Gui.runCommand("Fission180_MyLibrary")


f_back.done = lambda: _shown() and "REG5" in _cards()
f_back.done_what = "My Library is open again, over a design with electronics"


def f_sheet():
    common().cards.setCurrentRow(_cards().index("REG5"))
    h.settle()
    press(common().insert)


f_sheet.done = lambda: sch() is not None and sch().obj.Document.Name == state["other"] and sch().canvas.tool.name == "Place Component"
f_sheet.done_what = "the part hangs on the pointer in the schematic"


def f_put():
    sheet = sch().canvas
    px, py = sheet.view.to_px(30 * G, 35 * G)
    spot = QtCore.QPoint(round(px), round(py))
    h.pointer_to(sheet, spot)
    QtTest.QTest.mouseClick(sheet, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)
    QtTest.QTest.keyClick(sheet, QtCore.Qt.Key_Escape)
    h.settle()
    h.check("F4 placed on the sheet", sorted(sch().nets.parts) == ["U1", "U2", "U3"], sorted(sch().nets.parts))
    h.shot("from_window")


def g_looks():
    from fission180 import electronics, electronics_my_library_ui, electronics_ui, theme

    doc = next(one for one in App.listDocuments().values() if electronics.designs(one) and one.FileName)
    App.setActiveDocument(doc.Name)
    electronics_ui.show_design(electronics.designs(doc)[0])
    h.settle()
    for look in ("light", "neon", "dark"):
        theme.set_theme(look)
        look_for("reg")
        h.shot("%s_place" % look)
        window = electronics_my_library_ui.show_libraries(sch())
        h.settle()
        h.shot("%s_libraries" % look)
        ok(window)
        library_picture = mine().PROVIDER.picture(next(one for one in mine().PROVIDER.search("reg7")), 256)
        library_picture.save(os.path.join(os.environ.get("FISSION180_SMOKE_OUT", state["folder"]), "elec_shelf-%s_picture.png" % look))
    for key, value in state["env"].items():
        os.environ.pop(key, None) if value is None else os.environ.__setitem__(key, value)
    shutil.rmtree(state["folder"], ignore_errors=True)


h.run(
    "elec_shelf",
    [a_new, a_find, b_open, b_switch, b_tick, b_close, c_zip, d_copy, d_checks, e_other, e_place, f_open, f_drop, f_search, f_plain, f_checks, f_back, f_sheet, f_put, g_looks],
    paced_by="state",
)
