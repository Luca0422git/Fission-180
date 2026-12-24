# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown designs through the window (fission180/partdown_ui.py), with real input; the system's file dialogs are the
only stand-ins.

A  A folder dropped on the 3D view: a new design with its components, parameters and one undo step; a small window
   says how far it is; no question, as there is nothing to say.
B  A file with a line that cannot be converted: a window lists file, line and reason before anything is built. A click
   on Cancel: nothing was opened.
C  The same with Ctrl+O while a sketch is open, and OK: the sketch is finished, the design comes in, its part marked as
   unfinished, a card says so.
D  Cancel in the window that says how far it is: no design is left, the one before is in front, and it says so.
E  INSERT > Insert STEP of a .zip: into the open design as one component, the Move dialog on it; Esc, then one Ctrl+Z
   takes all of it out.
F  A folder dropped on the Data Panel: one card; a double-click opens it.
G  Another text file and another .zip are refused as before."""

import os
import shutil
import tempfile
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import exchange_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import versions_input as vi
from Fission180Tests.gui import widget_input as w
from Fission180Tests.headless.partdown_calls import CAP, FILES, PIN_MM3, TRAY_MM3

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
s = {"told": [], "seen": set()}


def titles():
    return sorted(d.Label for d in App.listDocuments().values() if not d.Temporary)


def working():
    from fission180 import progress_window

    return progress_window.working()


def volumes(doc):
    from fission180 import bodies

    return sorted(round(b.Shape.Volume, 3) for b in bodies.solid_bodies(doc))


def findings():
    return vi.dialog("Fission180PartdownFindings")


def findings_shown():
    """The text of the findings window on the screen."""
    text = vi.child(findings(), "Fission180PartdownFindingsText")
    return text.toPlainText() if text is not None else ""


def press(which):
    box = findings().findChild(QtWidgets.QDialogButtonBox)
    w.click(box.button(which))


def setup():
    from fission180 import commands, home_ui

    Gui.activateWorkbench("Fission180Workbench")
    tell = commands.tell
    commands.tell = lambda text: (s["told"].append(text), tell(text))[1]
    top = s["folder"] = tempfile.mkdtemp(prefix="fission180-partdown-")
    os.makedirs(os.path.join(top, "tray"))
    for name, text in FILES.items():
        with open(os.path.join(top, "tray", name), "w", encoding="utf-8") as out:
            out.write(text)
    with zipfile.ZipFile(os.path.join(top, "tray.zip"), "w") as out:
        for name, text in FILES.items():
            out.writestr("project/" + name, text)
    with zipfile.ZipFile(os.path.join(top, "photos.zip"), "w") as out:
        out.writestr("a.png", "x")
    for name, text in (("cap.part.txt", CAP), ("notes.txt", "Buy screws.\n")):
        with open(os.path.join(top, name), "w", encoding="utf-8") as out:
            out.write(text)
    home_ui.new_design().Label = "Desk"


def at(name):
    return os.path.join(s["folder"], name)


def drop(widget, paths):
    """As the window system does it: the drag comes in over the widget, moves, then the drop."""
    mime = QtCore.QMimeData()
    mime.setUrls([QtCore.QUrl.fromLocalFile(p) for p in paths])
    pos, copy, left, none = widget.rect().center(), QtCore.Qt.CopyAction, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier
    taken = []
    for event in (QtGui.QDragEnterEvent(pos, copy, mime, left, none), QtGui.QDragMoveEvent(pos, copy, mime, left, none),
                  QtGui.QDropEvent(QtCore.QPointF(pos), copy, mime, left, none)):  # fmt: skip
        event.ignore()
        QtWidgets.QApplication.sendEvent(widget, event)
        taken.append(event.isAccepted())
    names = [os.path.basename(p) for p in paths]
    h.check("%s taken" % names, taken == [True] * 3, taken)


# -- A
def a_drop():
    from fission180 import progress_window

    real = progress_window.ProgressWindow.tell

    def tell(window, text):
        s["seen"].add(text)
        real(window, text)

    progress_window.ProgressWindow.tell = tell
    drop(h.gl_widget(), [at("tray")])


a_drop.done = lambda: "Tray with a pin" in titles() and not working()
a_drop.done_what = "the design to be built"


def a_check():
    doc = App.ActiveDocument
    h.check("A it is in front, not saved yet", doc.Label == "Tray with a pin" and not doc.FileName, doc.Label)
    h.check("A a component for each part", x.labels(doc) == ["Pin", "Tray"], x.labels(doc))
    h.check("A their volumes", volumes(doc) == [round(PIN_MM3, 3), round(TRAY_MM3, 3)], volumes(doc))
    from fission180 import parameters

    names = [p["name"] for p in parameters.user_parameters(doc)]
    h.check("A its parameters", sorted(names) == ["hole_d", "tall"], names)
    h.check("A one undo step", list(doc.UndoNames) == ["Open Partdown design"], doc.UndoNames)
    h.check("A the browser lists them", all(any(r.startswith(n) for r in i.browser_labels()) for n in ("Tray", "Pin")))
    h.check("A it said how far it is", any("Tray: " in t for t in s["seen"]), sorted(s["seen"])[:5])
    h.check("A and what came in", "2 parts" in s["told"][-1] and "1 joint" in s["told"][-1], s["told"][-1:])
    h.check("A nothing was asked", findings() is None)
    from fission180 import joints

    origins = [(o.Label, o.ViewObject.Visibility) for o in joints.joint_origins(doc)]
    h.check("A its joint origins are there, not shown", len(origins) == 2 and not any(v for _n, v in origins), origins)
    from fission180 import viewcube_ui

    turn = App.Rotation(*Gui.ActiveDocument.ActiveView.getCameraOrientation().Q)
    home = App.Rotation(*viewcube_ui.home_of(doc)["rotation"])
    h.check("A seen in the Home view", turn.isSame(home, 1e-4), (turn.Q, home.Q))
    h.shot("A-opened")


# -- B
def b_drop():
    s["docs"] = titles()
    s["told"].clear()
    drop(h.gl_widget(), [at("cap.part.txt")])


b_drop.done = lambda: findings() is not None
b_drop.done_what = "the findings window"


def b_check():
    text = findings_shown()
    h.check("B the line, the file and the reason", "cap.part, line 5: " in text and "soft = frobnicate(body, 2)" in text, text)
    h.check("B what it means", "unfinished" in text, text)
    h.check("B nothing is built yet", titles() == s["docs"], titles())
    h.shot("B-findings")
    press(QtWidgets.QDialogButtonBox.Cancel)


b_check.done = lambda: findings() is None
b_check.done_what = "the window to close"


def b_nothing():
    h.check("B nothing was opened", titles() == s["docs"] and not working(), titles())


# -- C
def c_sketch():
    doc = App.ActiveDocument
    sketch = next(o for o in doc.Objects if o.isDerivedFrom("Sketcher::SketchObject"))
    Gui.getDocument(doc.Name).setEdit(sketch.Name)


c_sketch.done = h.in_sketch
c_sketch.done_what = "the sketch to open"


def c_open():
    x.use_open_file(at("cap.part.txt"))
    h.when(lambda: findings() is not None, lambda: press(QtWidgets.QDialogButtonBox.Ok), "the findings window")
    h.press(QtCore.Qt.Key_O, QtCore.Qt.ControlModifier)


c_open.done = lambda: "Cap" in titles() and not working()
c_open.done_what = "the cap to be built"


def c_check():
    from fission180 import export_report_ui

    doc = App.ActiveDocument
    h.check("C the sketch was finished", not h.in_sketch())
    h.check("C the part up to that line", doc.Label == "Cap" and len(volumes(doc)) == 1, (doc.Label, volumes(doc)))
    body = x.bodies_in(x.comp("Cap"))[0]
    h.check("C it is marked as unfinished", "unfinished" in body.Label2, body.Label2)
    card = export_report_ui.recent()[-1:]
    h.check("C a card says so", card and card[0]["title"] == "Opened Cap" and any("Cap" in t for t in card[0]["lines"]), card)
    h.shot("C-unfinished")


# -- D
def progress():
    return vi.dialog("Fission180PartdownProgress")


def d_cancel():
    s["docs"], s["front"] = titles(), App.ActiveDocument.Name
    s["told"].clear()
    folder = os.path.join(os.path.dirname(os.path.dirname(x.__file__)), "fixtures", "partdown", "pen_stand")
    h.when(lambda: progress() is not None, lambda: w.click(progress().findChild(QtWidgets.QPushButton)),
           "the window that says how far it is")  # fmt: skip
    drop(h.gl_widget(), [folder])


d_cancel.done = lambda: bool(s["told"]) and not working()
d_cancel.done_what = "the import to stop"


def d_check():
    h.check("D it says that it was cancelled", s["told"] == ["Cancelled: Pen stand was not opened."], s["told"])
    h.check("D no design is left", titles() == s["docs"], titles())
    h.check("D the one before is in front", App.ActiveDocument.Name == s["front"], App.ActiveDocument.Label)
    h.check("D no window is left", progress() is None)
    h.check("D nothing half open", not App.getActiveTransaction(), App.getActiveTransaction())


# -- E
def e_insert():
    from fission180 import versions_ui

    desk = next(d for d in App.listDocuments().values() if d.Label == "Desk")
    versions_ui._to_front(desk.Name)
    h.settle()
    s["objects"], s["undo"] = len(desk.Objects), list(desk.UndoNames)
    i.use_file(at("tray.zip"))
    i.menu("INSERT", "Insert STEP")


e_insert.done = lambda: i.panel() is not None and not working()
e_insert.done_what = "the Move dialog"


def e_check():
    i.no_file()
    doc = App.ActiveDocument
    h.check("E into the open design", doc.Label == "Desk", doc.Label)
    top = x.comp("Tray with a pin")
    h.check("E as one component", top is not None and x.parent_label(x.comp("Tray")) == "Tray with a pin", x.labels())
    h.check("E both parts", volumes(doc) == [round(PIN_MM3, 3), round(TRAY_MM3, 3)], volumes(doc))
    h.shot("E-inserted")
    h.press(QtCore.Qt.Key_Escape)


e_check.done = lambda: i.panel() is None
e_check.done_what = "the Move dialog to close"


def e_undo():
    doc = App.ActiveDocument
    h.check("E one undo step", list(doc.UndoNames) == ["Insert Partdown design"] + s["undo"], doc.UndoNames)
    i.undo()


e_undo.done = lambda: not x.comps()
e_undo.done_what = "Undo"


def e_undone():
    doc = App.ActiveDocument
    h.check("E all of it is out again", len(doc.Objects) == s["objects"], [o.Label for o in doc.Objects])


# -- F
def f_panel():
    from fission180 import versions_ui

    s["project"] = tempfile.mkdtemp(prefix="fission180-partdown-project-")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    versions_ui.show_panel()


f_panel.done = lambda: vi.data_panel() is not None and vi.data_panel().folder == s["project"]
f_panel.done_what = "the Data Panel"


def f_drop():
    drop(vi.panel_list().viewport(), [at("tray")])  # (the panel as it opens: nothing in it was clicked)


f_drop.done = lambda: vi.panel_list().count() > 0
f_drop.done_what = "the card"


def f_open():
    cards = [vi.panel_list().item(k).text() for k in range(vi.panel_list().count())]
    h.check("F one card for the folder", len(cards) == 1 and cards[0].startswith("tray.partdown.zip"), cards)
    h.check("F one file in the project", os.listdir(s["project"]) == ["tray.partdown.zip"], os.listdir(s["project"]))
    s["docs"] = set(App.listDocuments())
    vi.panel_double_click("tray.partdown.zip")


f_open.done = lambda: len(set(App.listDocuments()) - s["docs"]) == 1 and not working()
f_open.done_what = "the card's design"


def f_check():
    from fission180 import versions_ui

    doc = App.ActiveDocument
    h.check("F the same design", doc.Label.startswith("Tray with a pin") and len(volumes(doc)) == 2, doc.Label)
    versions_ui.hide_panel()
    App.ParamGet(PREFS).RemString("ProjectFolder")
    s["told"].clear()


# -- G
def g_drop():
    s["docs"] = titles()
    drop(h.gl_widget(), [at("notes.txt"), at("photos.zip")])


g_drop.done = lambda: bool(s["told"])
g_drop.done_what = "a message"


def g_check():
    text = s["told"][-1]
    h.check("G both are refused as before", all("%s: Fission 180 opens designs" % n in text for n in ("notes.txt", "photos.zip")), text)
    h.check("G nothing was opened", titles() == s["docs"], titles())
    x.use_open_file(None)
    for folder in (s["folder"], s["project"]):
        shutil.rmtree(folder, ignore_errors=True)


h.run("partdown_open", [setup, a_drop, a_check, b_drop, b_check, b_nothing, c_sketch, c_open, c_check, d_cancel, d_check,
                        e_insert, e_check, e_undo, e_undone, f_panel, f_drop, f_open, f_check, g_drop, g_check],
      paced_by="state")  # fmt: skip
