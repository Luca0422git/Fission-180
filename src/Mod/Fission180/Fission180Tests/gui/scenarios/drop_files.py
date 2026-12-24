# SPDX-License-Identifier: LGPL-2.1-or-later
"""Files dragged from the file manager onto the window open as File > Open opens them.

A  A design and a STEP file dropped together on a design's 3D view: a tab each, the design in
   front as it was; no window of FreeCAD's ("STEP Import Settings", "Select Module").
B  A text file, a picture and a damaged STEP file: nothing opens, one message says why for each.
C  The same mesh file dropped on Home: a new design with a mesh body.
D  File > Open on a design that is gone: "... is not there any more.", no word of damage.
E  A design and a STEP file dropped on the cards of a Data Panel that has only just opened: they are
   copied into the project (Upload), not opened. (Qt turned drops off when the cards were laid out.)
"""

import os
import tempfile

import FreeCAD as App
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import versions_input as vi

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"

s = {"told": []}


def titles():
    return sorted(d.Label for d in App.listDocuments().values() if not d.Temporary)


def windows():
    return [w.windowTitle() for w in QtWidgets.QApplication.topLevelWidgets()
            if w.isVisible() and isinstance(w, QtWidgets.QDialog)]


def drop(widget, names):
    """As the window system does it: the drag comes in over the widget, then the drop."""
    mime = QtCore.QMimeData()
    mime.setUrls([QtCore.QUrl.fromLocalFile(os.path.join(s["folder"], n)) for n in names])
    pos = QtCore.QPointF(widget.rect().center())
    copy, left, none = QtCore.Qt.CopyAction, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier
    enter = QtGui.QDragEnterEvent(pos.toPoint(), copy, mime, left, none)
    QtWidgets.QApplication.sendEvent(widget, enter)
    h.check("the window takes the files", enter.isAccepted())
    QtWidgets.QApplication.sendEvent(widget, QtGui.QDropEvent(pos, copy, mime, left, none))


def setup():
    from fission180 import commands, home_ui

    tell = commands.tell
    commands.tell = lambda text: (s["told"].append(text), tell(text))[1]
    s["folder"] = tempfile.mkdtemp()
    doc = home_ui.new_design()
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    doc.saveAs(os.path.join(s["folder"], "Lid.FCStd"))
    box.Shape.exportStep(os.path.join(s["folder"], "Wheel.step"))
    box.Shape.exportStl(os.path.join(s["folder"], "Scan.stl"))
    App.closeDocument(doc.Name)
    for name, text in (("notes.txt", "hello"), ("photo.png", "x"), ("Broken.step", "ISO-10303-21; no")):
        with open(os.path.join(s["folder"], name), "w") as out:
            out.write(text)
    home_ui.new_design().Label = "Desk"


def a_drop():
    drop(h.gl_widget(), ["Lid.FCStd", "Wheel.step"])


a_drop.done = lambda: {"Lid", "Wheel"} <= set(titles())
a_drop.done_what = "both files open"


def a_opened():
    h.check("A a tab each", titles() == ["Desk", "Lid", "Wheel"], titles())
    h.check("A no window asked anything", windows() == [], windows())
    desk = next(d for d in App.listDocuments().values() if d.Label == "Desk")
    h.check("A nothing was put into the design in front", not any(
        o.isDerivedFrom("Part::Feature") and not o.Shape.isNull() for o in desk.Objects))
    s["told"].clear()


def b_drop():
    drop(h.gl_widget(), ["notes.txt", "photo.png", "Broken.step"])


b_drop.done = lambda: bool(s["told"])
b_drop.done_what = "a message"


def b_said():
    text = s["told"][-1]
    h.check("B one message", len(s["told"]) == 1, s["told"])
    h.check("B the text file", "notes.txt: Fission 180 opens designs" in text, text)
    h.check("B the picture: where it goes", "photo.png goes into a design: open one, then INSERT > Canvas" in text, text)
    h.check("B the damaged file", "Broken.step: The file could not be read: it is damaged" in text, text)
    h.check("B nothing opened", titles() == ["Desk", "Lid", "Wheel"], titles())
    h.check("B no window", windows() == [], windows())


def c_home():
    from fission180 import home_ui

    home_ui.show()


def c_drop():
    from fission180 import home_ui

    drop(home_ui.subwindow().widget(), ["Scan.stl"])


c_drop.done = lambda: "Scan" in titles()
c_drop.done_what = "the mesh file open"


def c_opened():
    doc = next(d for d in App.listDocuments().values() if d.Label == "Scan")
    h.check("C a mesh body", any(o.isDerivedFrom("Mesh::Feature") for o in doc.Objects))
    s["told"].clear()


def d_gone():
    from fission180 import exchange_ui

    exchange_ui.OPEN_PICKER = lambda: os.path.join(s["folder"], "Gone.FCStd")
    exchange_ui.OpenCommand().Activated()


def d_said():
    from fission180 import exchange_ui

    exchange_ui.OPEN_PICKER = None
    h.check("D it says that the file is gone", s["told"] == ["Gone.FCStd is not there any more."], s["told"])
    h.check("D no window", windows() == [], windows())
    s["told"].clear()


def e_panel():
    from fission180 import versions_ui

    s["project"] = tempfile.mkdtemp()
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    versions_ui.show_panel()


e_panel.done = lambda: vi.data_panel() is not None and vi.data_panel().folder == s["project"]
e_panel.done_what = "the Data Panel"


def e_drop():
    s["open"] = titles()
    drop(vi.panel_list().viewport(), ["Lid.FCStd", "Wheel.step"])


e_drop.done = lambda: vi.panel_list().count() == 2 or titles() != s["open"] or bool(s["told"])
e_drop.done_what = "the cards"


def e_there():
    from fission180 import versions_ui

    files = sorted(n for n in os.listdir(s["project"]) if not n.startswith("."))
    h.check("E both are in the project", files == ["Lid.FCStd", "Wheel.step"], files)
    h.check("E nothing opened", titles() == s["open"], titles())
    h.check("E no window", windows() == [], windows())
    versions_ui.hide_panel()
    App.ParamGet(PREFS).RemString("ProjectFolder")


h.run("drop_files", [setup, a_drop, a_opened, b_drop, b_said, c_home, c_drop, c_opened, d_gone, d_said,
                     e_panel, e_drop, e_there],
      paced_by="state")
