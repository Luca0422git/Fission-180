# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad files in the window, as a person brings them in and takes them out.

A  A project's three files dragged onto the window: one design, its schematic in front, and a card with what is worth knowing.
B  File > Open of the board's file: the board in front.
C  Import Electronics in a design with a body: both are there; Undo takes the electronics away.
D  Export KiCad Project over an older copy: the files that would be replaced are asked; Cancel writes nothing, Replace writes.
E  A long opening shows a window with Cancel: Cancel stops it and nothing opens."""

import os
import tempfile
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests import ecad_lamp
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st

s = {"told": []}
OLD = "an older copy"


def ui():
    from fission180 import electronics_ui

    return electronics_ui


def titles():
    return sorted(doc.Label for doc in App.listDocuments().values() if not doc.Temporary)


def designs():
    from fission180 import electronics

    return electronics.designs(App.ActiveDocument)


def path(*names):
    return os.path.join(s["folder"], *names)


def dialogs():
    return [one for one in QtWidgets.QApplication.topLevelWidgets() if isinstance(one, QtWidgets.QDialog) and one.isVisible()]


def press(window, text):
    """The dialog's button, clicked with the mouse; what the dialog says is kept."""
    s["asked"] = window.text() if isinstance(window, QtWidgets.QMessageBox) else ""
    button = next(one for one in window.findChildren(QtWidgets.QPushButton) if one.text().replace("&", "") == text)
    QtWidgets.QApplication.sendEvent(button, QtGui.QMouseEvent(QtCore.QEvent.MouseButtonPress, QtCore.QPointF(button.rect().center()),
        QtCore.Qt.LeftButton, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier))  # fmt: skip
    QtWidgets.QApplication.sendEvent(button, QtGui.QMouseEvent(QtCore.QEvent.MouseButtonRelease, QtCore.QPointF(button.rect().center()),
        QtCore.Qt.LeftButton, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier))  # fmt: skip


def setup():
    from fission180 import commands, home_ui
    from fission180.ecad.kicad import project

    tell = commands.tell
    commands.tell = lambda text: (s["told"].append(text), tell(text))[1]
    s["folder"] = tempfile.mkdtemp()
    lamp = ecad_lamp.lamp()
    lamp.schematic.extra = list(lamp.schematic.extra or []) + ['(made_by_a_newer_kicad "yes")']
    project.save_project(lamp, path("Lamp"), "Lamp")
    home_ui.new_design().Label = "Desk"


def a_drop():
    widget = h.gl_widget()
    mime = QtCore.QMimeData()
    names = ("Lamp.kicad_pcb", "Lamp.kicad_pro", "Lamp.kicad_sch")
    mime.setUrls([QtCore.QUrl.fromLocalFile(path("Lamp", name)) for name in names])
    pos = QtCore.QPointF(widget.rect().center())
    copy, left, none = QtCore.Qt.CopyAction, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier
    enter = QtGui.QDragEnterEvent(pos.toPoint(), copy, mime, left, none)
    QtWidgets.QApplication.sendEvent(widget, enter)
    h.check("A the window takes the files", enter.isAccepted())
    QtWidgets.QApplication.sendEvent(widget, QtGui.QDropEvent(pos, copy, mime, left, none))


a_drop.done = lambda: ui().editor_in_front() == "elec_schematic"
a_drop.done_what = "the schematic in front"


def a_opened():
    h.expect_no_errors("the dropped project")
    h.check("A one design for the three files", titles() == ["Desk", "Lamp"], titles())
    h.check("A it says what came in", any("Opened Lamp.kicad_pro: 3 parts" in one for one in s["told"]), s["told"])
    h.shot("kicad project dropped")


def b_open():
    from fission180 import exchange_ui

    exchange_ui.OPEN_PICKER = lambda: path("Lamp", "Lamp.kicad_pcb")
    Gui.runCommand("Fission180_Open")


b_open.done = lambda: ui().editor_in_front() == "elec_pcb"
b_open.done_what = "the board in front"


def c_import():
    from fission180 import electronics_files_ui, exchange_ui

    exchange_ui.OPEN_PICKER = None
    h.expect_no_errors("the board opened")
    h.shot("kicad board opened")
    doc = App.newDocument("Holder")
    doc.UndoMode = 1
    st.block(doc, "Foot", (60, 60, 5), (0, 0, 0))
    doc.recompute()
    electronics_files_ui.IMPORT_PICKER = lambda: path("Lamp", "Lamp.kicad_sch")
    Gui.runCommand("Fission180_ElecImport")


c_import.done = lambda: App.ActiveDocument.Name == "Holder" and len(designs()) == 1 and ui().editor_in_front() == "elec_schematic"
c_import.done_what = "the electronics design in the open design"


def c_undo():
    doc = App.ActiveDocument
    h.check("C the body is still there", any(one.Label.startswith("Foot") for one in doc.Objects), [one.Label for one in doc.Objects])
    doc.undo()
    h.check("C one Undo takes it away", designs() == [])
    doc.redo()
    h.check("C Redo brings it back", len(designs()) == 1)


def d_export():
    from fission180 import electronics_files_ui

    os.makedirs(path("Out", "Lamp"))
    for name in ("Lamp.kicad_sch", "Lamp.kicad_pcb"):
        with open(path("Out", "Lamp", name), "w") as out:
            out.write(OLD)
    electronics_files_ui.FOLDER_PICKER = lambda _start: path("Out", "Lamp")
    h.when(lambda: any(isinstance(one, QtWidgets.QMessageBox) for one in dialogs()), d_cancel, "the question")
    Gui.runCommand("Fission180_ElecExportKiCad")


def d_cancel():
    h.shot("kicad export asks")
    press(next(one for one in dialogs() if isinstance(one, QtWidgets.QMessageBox)), "Cancel")


def written():
    with open(path("Out", "Lamp", "Lamp.kicad_sch"), encoding="utf-8") as file:
        return file.read()


def d_cancelled():
    h.check("D the files are named", "Lamp.kicad_sch" in s["asked"] and "Lamp.kicad_pcb" in s["asked"], s["asked"])
    h.check("D Cancel wrote nothing", written() == OLD and os.listdir(path("Out", "Lamp")).__len__() == 2)
    h.when(lambda: any(isinstance(one, QtWidgets.QMessageBox) for one in dialogs()),
           lambda: press(next(one for one in dialogs() if isinstance(one, QtWidgets.QMessageBox)), "Replace"), "the question again")  # fmt: skip
    Gui.runCommand("Fission180_ElecExportKiCad")


d_cancelled.done = lambda: written() != OLD
d_cancelled.done_what = "the project written"


def d_written():
    h.expect_no_errors("the export")
    h.check("D what KiCad wrote and we do not know is kept", "made_by_a_newer_kicad" in written())
    h.check("D it says where", "Lamp.kicad_pro is in" in s["told"][-1], s["told"][-1])
    h.shot("kicad export done")


def progress():
    from fission180.electronics_files import PROGRESS

    return next((one for one in QtWidgets.QApplication.topLevelWidgets() if one.objectName() == PROGRESS and one.isVisible()), None)


def e_slow():
    from fission180 import exchange_ui
    from fission180.ecad import files

    s["read"], s["before"] = files.read, titles()

    def endless(_path, tell):
        while True:  # (until it is stopped: the thread's own breaks, no waiting by the test)
            tell(0.4, "The board")
            time.sleep(0.001)

    files.read = endless
    exchange_ui.OPEN_PICKER = lambda: path("Lamp", "Lamp.kicad_pro")
    h.when(lambda: progress() is not None, e_cancel, "the window with Cancel")
    Gui.runCommand("Fission180_Open")


def e_cancel():
    h.shot("kicad opening")
    press(progress(), "Cancel")


e_slow.done = lambda: "Stopped: Lamp.kicad_pro was not opened." in s["told"][-1] and progress() is None
e_slow.done_what = "it stopped"


def e_stopped():
    from fission180 import exchange_ui
    from fission180.ecad import files

    files.read, exchange_ui.OPEN_PICKER = s["read"], None
    h.check("E nothing opened", titles() == s["before"], titles())
    h.expect_no_errors("the stopped opening")


STEPS = [setup, a_drop, a_opened, b_open, c_import, c_undo, d_export, d_cancelled, d_written, e_slow, e_stopped]
h.run("elec_files", STEPS, paced_by="state")
