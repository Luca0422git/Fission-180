# SPDX-License-Identifier: LGPL-2.1-or-later
"""Update from Partdown... through the window (fission180/partdown_ui.py), with real input; the system's file dialogs are
the only stand-ins.

A  A design comes in with Ctrl+O. Ctrl+Z takes all of it out, Ctrl+Y brings it back. A parameter is changed by hand.
B  A right-click on the design > Update from Partdown..., a click on Folder...: a window lists what the changed files do,
   and asks about the parameter that both sides changed, with both values; it starts at "Mine". Nothing is changed yet; a
   click on Cancel leaves it so.
C  Again, and OK: the changes come in, the parameter stays as the person made it, one undo step.
D  Again: the file's value is chosen in the list, OK: it comes in. Ctrl+Z takes this update back, a second one the first.
E  Cancel in the window that says how far it is: the design is exactly as it was, and it says so.
F  Twice in one design: a right-click on the second component updates that one alone. A component of one's own has no such
   entry, and a design without an import has none either.
G  Files of another design, chosen with File or .zip..., are refused with the reason; the same files again are nothing new."""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import exchange_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import versions_input as vi
from Fission180Tests.gui import widget_input as w
from Fission180Tests.headless.partdown_calls import CAP, FILES, PIN_MM3, TRAY_MM3

ENTRY = "Update from Partdown..."
WIDER = 4 * 4 * 20  # mm3 that a tray of 44 x 20 has more than one of 40 x 20
s = {"told": []}


def at(name):
    return os.path.join(s["folder"], name)


def put(folder, files):
    os.makedirs(at(folder), exist_ok=True)
    for name, text in files.items():
        with open(os.path.join(at(folder), name), "w", encoding="utf-8") as out:
            out.write(text)


def changed(name, old, new):
    assert FILES[name].count(old) == 1, (name, old)
    return FILES[name].replace(old, new)


def volumes(doc=None):
    from fission180 import bodies

    return sorted(round(b.Shape.Volume, 2) for b in bodies.solid_bodies(doc or App.ActiveDocument))


def wanted(*mm3):
    return sorted(round(v, 2) for v in mm3)


def pin(tall):
    return PIN_MM3 / 24 * tall


def tall():
    from fission180 import parameters

    return next((r["value"] for r in parameters.user_parameters(App.ActiveDocument) if r["name"] == "tall"), None)


def working():
    from fission180 import progress_window

    return progress_window.working()


def looks(doc):
    return sorted((o.Name, o.Label, str(getattr(o, "Placement", ""))) for o in doc.Objects), volumes(doc), list(doc.UndoNames)


def source():
    return vi.dialog("Fission180PartdownSource")


def changes():
    return vi.dialog("Fission180PartdownChanges")


def press(dialog, which):
    w.click(dialog.findChild(QtWidgets.QDialogButtonBox).button(which))


def choice():
    return vi.child(changes(), "Fission180PartdownChoice")


def ask(row, then, picks="Folder", path=None):
    """The menu entry of a row, the files chosen, and then() once the window with the changes is there."""
    from fission180 import partdown_ui

    partdown_ui.FOLDER_PICKER = partdown_ui.FILE_PICKER = lambda: path or at("tray")

    def chosen():
        w.click(vi.child(source(), "Fission180PartdownPick" + picks))

    h.when(lambda: source() is not None, chosen, "the window that asks for the files")
    if then is not None:
        h.when(lambda: changes() is not None, then, "the window with the changes")
    s["told"].clear()
    t.row_menu(row, ENTRY)


def closed():
    return source() is None and changes() is None and not working()


def setup():
    from fission180 import commands, home_ui

    Gui.activateWorkbench("Fission180Workbench")
    tell = commands.tell
    commands.tell = lambda text: (s["told"].append(text), tell(text))[1]
    s["folder"] = tempfile.mkdtemp(prefix="fission180-partdown-")
    put("tray", FILES)
    put("cap", {"cap.part.txt": CAP})
    home_ui.new_design().Label = "Desk"


# -- A
def a_open():
    x.use_open_file(at("tray/both.asm.txt"))
    h.press(QtCore.Qt.Key_O, QtCore.Qt.ControlModifier)


a_open.done = lambda: App.ActiveDocument.Label == "Tray with a pin" and len(volumes()) == 2 and not working()
a_open.done_what = "the design to be built"


def a_undo():
    s["doc"] = App.ActiveDocument.Name
    t.ctrl("z")


a_undo.done = lambda: not App.ActiveDocument.Objects
a_undo.done_what = "Undo of the whole import"


def a_redo():
    h.check("A one Ctrl+Z takes all of it out", not App.ActiveDocument.Objects, [o.Label for o in App.ActiveDocument.Objects])
    t.ctrl("y")


a_redo.done = lambda: len(volumes()) == 2
a_redo.done_what = "Redo"


def a_hand():
    from fission180 import parameters, transactions

    doc = App.ActiveDocument
    h.check("A Ctrl+Y brings it back", volumes() == wanted(PIN_MM3, TRAY_MM3), volumes())
    with transactions.undo_step(doc, "Change Parameters"):
        parameters.set_user(doc, "tall", "20 mm")
        doc.recompute()
    h.check("A changed by hand", volumes() == wanted(pin(20), TRAY_MM3), volumes())
    put("tray", {"tray.part.txt": changed("tray.part.txt", "40, 20", "44, 20"),
                 "pin.part.txt": changed("pin.part.txt", "= 24", "= 30")})  # fmt: skip


# -- B
def b_ask():
    s["before"] = looks(App.ActiveDocument)

    def look():
        table = vi.child(changes(), "Fission180PartdownAskedTable")
        text = vi.child(changes(), "Fission180PartdownChangesText").toPlainText()
        box = choice()
        rows = [table.item(k, 0).text() for k in range(table.rowCount())]
        h.check("B the parameter is asked about", len(rows) == 1 and "tall" in rows[0], rows)
        h.check("B with both values, at mine", [box.itemText(k) for k in range(box.count())] == ["Mine: 20 mm", "The file's: 30 mm"]
                and box.currentData() == "mine", [box.itemText(k) for k in range(box.count())])  # fmt: skip
        h.check("B what will change is listed", "becomes 44 mm instead of 40 mm" in text and "tray.part, line 4" in text, text)
        h.check("B nothing is changed yet", looks(App.ActiveDocument) == s["before"])
        h.shot("B-changes")
        press(changes(), QtWidgets.QDialogButtonBox.Cancel)

    ask("Tray with a pin", look)


b_ask.done = closed
b_ask.done_what = "the windows to close"


def b_check():
    h.check("B Cancel: as it was", looks(App.ActiveDocument) == s["before"], volumes())


# -- C
def c_ok():
    ask("Tray with a pin", lambda: press(changes(), QtWidgets.QDialogButtonBox.Ok))


c_ok.done = lambda: closed() and volumes() == wanted(pin(20), TRAY_MM3 + WIDER)
c_ok.done_what = "the tray to be wider"


def c_check():
    doc = App.ActiveDocument
    h.check("C the parameter stays", abs(tall() - 20) < 1e-9, tall())
    h.check("C one undo step", list(doc.UndoNames)[:1] == ["Update from Partdown"]
            and len(doc.UndoNames) == len(s["before"][2]) + 1, doc.UndoNames)  # fmt: skip
    h.check("C it says so", any("1 change brought in" in text for text in s["told"]), s["told"])
    h.check("C nothing is broken", not [o.Label for o in doc.Objects if "Invalid" in o.State])


# -- D
def d_file():
    def choose():
        box = choice()
        h.check("D it can be chosen afterwards", box is not None, changes())
        box.setFocus()
        w.key(box, QtCore.Qt.Key_Down)
        h.check("D the file's is chosen", box.currentData() == "file", box.currentText())
        h.shot("D-chosen")
        press(changes(), QtWidgets.QDialogButtonBox.Ok)

    ask("Tray with a pin", choose)


d_file.done = lambda: closed() and volumes() == wanted(pin(30), TRAY_MM3 + WIDER)
d_file.done_what = "the pin to be longer"


def d_undo():
    h.check("D the parameter is the file's", abs(tall() - 30) < 1e-9, tall())
    t.ctrl("z")


d_undo.done = lambda: volumes() == wanted(pin(20), TRAY_MM3 + WIDER)
d_undo.done_what = "Undo of the second update"


def d_undo_again():
    t.ctrl("z")


d_undo_again.done = lambda: volumes() == wanted(pin(20), TRAY_MM3)
d_undo_again.done_what = "Undo of the first update"


def d_check():
    h.check("D both updates are taken back", looks(App.ActiveDocument) == s["before"], App.ActiveDocument.UndoNames)


# -- E
def progress():
    return vi.dialog("Fission180PartdownProgress")


def e_open():
    folder = os.path.join(os.path.dirname(os.path.dirname(x.__file__)), "fixtures", "partdown", "pen_stand")
    shutil.copytree(folder, at("stand"))
    x.use_open_file(at("stand/main.asm.txt"))
    h.press(QtCore.Qt.Key_O, QtCore.Qt.ControlModifier)


e_open.done = lambda: App.ActiveDocument.Label == "Pen stand" and not working()
e_open.done_what = "the stand to be built"


def e_cancel():
    path = at("stand/base.part.txt")
    with open(path, encoding="utf-8") as file:
        text = file.read()
    with open(path, "w", encoding="utf-8") as out:
        out.write(text.replace("  soft_foot = chamfer(edges(plate.bottom, plate.sides), 0.6)\n", "")
                  .replace("= 60 in 40..100", "= 70 in 40..100"))  # fmt: skip
    s["before"] = looks(App.ActiveDocument)

    def go():
        h.when(lambda: progress() is not None and "Updating" in progress().labelText(),
               lambda: w.click(progress().findChild(QtWidgets.QPushButton)), "the window that says how far it is")  # fmt: skip
        press(changes(), QtWidgets.QDialogButtonBox.Ok)

    ask("Pen stand", go, path=at("stand"))


e_cancel.done = lambda: closed() and bool(s["told"])
e_cancel.done_what = "the update to stop"


def e_check():
    h.check("E it says that it was cancelled", s["told"] == ["Cancelled: Pen stand was not changed."], s["told"])
    now = looks(App.ActiveDocument)
    h.check("E the design is as it was", now == s["before"], [(a, b) for a, b in zip(now[0], s["before"][0]) if a != b][:2])
    h.check("E nothing half open", not App.getActiveTransaction() and progress() is None, App.getActiveTransaction())


# -- F
def f_twice():
    from fission180 import components, partdown_ui, versions_ui

    desk = next(d for d in App.listDocuments().values() if d.Label == "Desk")
    versions_ui._to_front(desk.Name)
    h.settle()
    components.new_component(desk, "Mine")
    h.settle()
    h.check("F no such entry in a design without an import", ENTRY not in t.row_menu_entries("Desk"), t.row_menu_entries("Desk"))
    put("tray", FILES)
    s["one"], s["two"] = (App.ActiveDocument.getObject(partdown_ui.insert(at("tray"))[0]) for _ in range(2))
    s["two"].Label = "Second tray"  # (both have the design's title)
    h.settle()
    h.check("F both are in", volumes() == wanted(PIN_MM3, PIN_MM3, TRAY_MM3, TRAY_MM3), volumes())
    t.tree().expandAll()
    entries = t.row_menu_entries("Mine")
    h.check("F a component of one's own does not have it", entries and ENTRY not in entries, entries)
    put("tray", {"tray.part.txt": changed("tray.part.txt", "40, 20", "44, 20")})
    ask(s["two"].Label, lambda: press(changes(), QtWidgets.QDialogButtonBox.Ok))


f_twice.done = lambda: closed() and volumes() == wanted(PIN_MM3, PIN_MM3, TRAY_MM3, TRAY_MM3 + WIDER)
f_twice.done_what = "one of the two trays to be wider"


def f_check():
    from fission180 import bodies

    inside = sorted(round(b.Shape.Volume, 2) for b in bodies.solid_bodies(App.ActiveDocument) if b in s["two"].OutListRecursive)
    h.check("F the one that was clicked", inside == wanted(PIN_MM3, TRAY_MM3 + WIDER), inside)


# -- G
def g_other():
    ask(s["one"].Label, None, picks="File", path=at("cap/cap.part.txt"))


g_other.done = lambda: closed() and bool(s["told"])
g_other.done_what = "a message"


def g_same():
    h.check("G files of another design are refused", s["told"][-1].startswith("Not updated: None of these files belongs to"),
            s["told"])  # fmt: skip
    ask(s["two"].Label, None)


g_same.done = lambda: closed() and bool(s["told"])
g_same.done_what = "a message"


def g_check():
    h.check("G the same files again", s["told"][-1] == "Nothing to update: this design is what the files say.", s["told"])
    x.use_open_file(None)
    shutil.rmtree(s["folder"], ignore_errors=True)


h.run("partdown_update", [setup, a_open, a_undo, a_redo, a_hand, b_ask, b_check, c_ok, c_check, d_file, d_undo, d_undo_again,
                          d_check, e_open, e_cancel, e_check, f_twice, f_check, g_other, g_same, g_check],
      paced_by="state")  # fmt: skip
