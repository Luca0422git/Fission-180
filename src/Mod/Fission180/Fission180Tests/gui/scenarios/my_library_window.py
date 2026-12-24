# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSERT > My Library... as a person uses it (docs/fission180/my-library.md), with parts made here: no supplier's file, no
internet. The library is a folder of its own (FISSION180_MY_LIBRARY).

A  The window opens empty and says what to do.
B  A STEP file dropped on it, another by Add File: cards with their own pictures, the facts beside them.
C  Search: by part number, by words; the standard hardware is found by the same search.
D  Double-click: the window goes, the part is in the design and Move is on it. OK; Undo twice, Redo twice.
E  The same part again is another occurrence of the first.
F  Edit...: another name, category and supplier. A refused web page is said in the form.
G  Right-click a component in the browser: Add to My Library; the design does not change.
H  A standard part opens the Hardware dialog with it chosen.
I  Remove: to the trash folder.
J  My Library is a place in the Data Panel.
K  Pictures in dark, light and neon."""

import os
import tempfile

import FreeCAD as App
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import book_hardware_steps as bh
from Fission180Tests.gui import component2_steps as c2
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import widget_input as wi

S = {}


def ui():
    from fission180 import my_library_ui

    return my_library_ui


def window():
    return ui().MyLibraryWindow.last


def ready():
    """The window is there and has nothing left to look at or draw."""
    w = window()
    return w is not None and w.isVisible() and not w.busy()


def form():
    f = ui().FactsDialog.last
    try:
        return f if f is not None and f.isVisible() else None
    except RuntimeError:
        return None


def names():
    w = window()
    return [w.cards.item(i).text() for i in range(w.cards.count())]


def mine():
    from fission180 import my_library

    return sorted((e.category, e.name) for e in my_library.PROVIDER.index().entries())


def search(text):
    w = window()
    wi.click(w.search)
    w.search.selectAll()
    wi.type_text(w.search, text) if text else wi.key(w.search, QtCore.Qt.Key_Delete)


def card(name):
    """The middle of a card's picture, in the list's view."""
    w = window()
    row = names().index(name)
    item = w.cards.item(row)
    w.cards.scrollToItem(item)
    rect = w.cards.visualItemRect(item)
    return QtCore.QPoint(rect.center().x(), rect.top() + 40)


def click_card(name, double=False):
    (wi.double_click if double else wi.click)(window().cards.viewport(), card(name))


def write_step(folder, name, shape):
    path = os.path.join(folder, name)
    shape.exportStep(path)
    return path


def setup():
    import Part

    folder = tempfile.mkdtemp(prefix="MyLibrary-")
    os.environ["FISSION180_MY_LIBRARY"] = S["root"] = os.path.join(folder, "My Library")
    downloads = os.path.join(folder, "Downloads")
    os.makedirs(downloads)
    head, shank = Part.makeCylinder(4.25, 5), Part.makeCylinder(2.5, 16, App.Vector(0, 0, -16))
    socket = Part.makeCylinder(2.2, 2.5, App.Vector(0, 0, 2.5))
    S["screw"] = write_step(downloads, "X91290A228_Test Screw M5 x 16.STEP", head.fuse(shank).cut(socket).removeSplitter())
    plate = Part.makeBox(40, 24, 3)
    for x in (6, 34):
        plate = plate.cut(Part.makeCylinder(2.6, 3, App.Vector(x, 12, 0)))
    S["plate"] = write_step(downloads, "Mounting plate.step", plate.makeFillet(4, [e for e in plate.Edges if abs(e.BoundBox.ZLength - 3) < 1e-6 and e.Curve.TypeId == "Part::GeomLine" and e.BoundBox.XLength < 1e-6 and e.BoundBox.YLength < 1e-6 and e.CenterOfMass.x in (0, 40)]))
    S["text"] = os.path.join(downloads, "notes.txt")
    with open(S["text"], "w") as handle:
        handle.write("not a part")
    bh.new_design("MyLibraryWindow")
    bh.block("Block", (40, 30, 10), at=(0, 40, 0))
    bh.done()
    s.menu("INSERT", "My Library...")


setup.done = ready
setup.done_what = "My Library opens"


# -- A, B ------------------------------------------------------------------------------------------
def a_empty():
    w = window()
    h.check("A1 it says what to do while it is empty", w.empty.isVisible() and "Drop a STEP file" in w.empty.text(), w.empty.text())
    h.check("A2 and where it is kept", S["root"] in w.status.text(), w.status.text())
    h.check("A3 nothing to insert yet", not w.insert.isEnabled())
    h.shot("A-empty")
    drop([S["screw"], S["text"]])


def drop(paths):
    """The files let go over the middle of the window."""
    w = window()
    mime = QtCore.QMimeData()
    mime.setUrls([QtCore.QUrl.fromLocalFile(p) for p in paths])
    where = QtCore.QPointF(w.rect().center())
    app = QtWidgets.QApplication
    enter = QtGui.QDragEnterEvent(where.toPoint(), QtCore.Qt.CopyAction, mime, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    app.sendEvent(w, enter)
    h.check("the window takes dropped files", enter.isAccepted())
    app.sendEvent(w, QtGui.QDropEvent(where, QtCore.Qt.CopyAction, mime, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier))


a_empty.done = lambda: ready() and window().cards.count() == 1
a_empty.done_what = "the dropped file is a card"
SCREW, PLATE = "X91290A228_Test Screw M5 x 16", "Mounting plate"


def b_dropped():
    w = window()
    h.check("B1 its card is there and chosen", names() == [SCREW] and w.chosen() is not None and w.title.text() == SCREW, names())
    h.check("B2 what was not a part is said", "notes.txt" in w.status.text(), w.status.text())
    h.check("B3 nothing is guessed", "Supplier: not stated" in w.facts.text() and "License: not stated" in w.facts.text(), w.facts.text())
    h.check("B4 the design did not change", bh.labels() == S.setdefault("labels", bh.labels()) and not any(SCREW in t for t in bh.labels()))
    ui().FILE_PICKER = lambda: [S["plate"]]
    wi.click(w.add)


b_dropped.done = lambda: ready() and window().cards.count() == 2
b_dropped.done_what = "the file picked is a card"


def b_pictures():
    w = window()
    ui().FILE_PICKER = None
    got = [p for p in w.pictures.values() if p is not None]
    h.check("B5 both have their own picture", len(got) == 2 and all(p.width() >= 200 for p in got), w.pictures)
    click_card(SCREW)
    h.check("B6 a click shows its facts", w.title.text() == SCREW, w.title.text())
    h.shot("B-cards")
    search("91290a228")


b_pictures.done = lambda: ready() and names() == [SCREW]
b_pictures.done_what = "the part number finds it"


# -- C ----------------------------------------------------------------------------------------------
def c_words():
    search("plate mount")


c_words.done = lambda: ready() and names()[:1] == [PLATE]
c_words.done_what = "words in any order find it"


def c_nothing():
    search("zzz")


c_nothing.done = lambda: ready() and window().cards.count() == 0
c_nothing.done_what = "nothing is found"


def c_said():
    h.check("C1 it says that nothing was found", "Nothing found" in window().empty.text() and window().empty.isVisible(), window().empty.text())
    search("m5 screw")


c_said.done = lambda: ready() and len(names()) > 1
c_said.done_what = "one's own screw and the standard ones"


def c_both():
    w = window()
    h.check("C2 one's own part comes first", names()[0] == SCREW, names()[:4])
    h.check("C3 the standard hardware is found too", any(e.origin == "fission" for e in w.entries.values()), names()[:6])
    h.shot("C-search")
    S["volume"] = len(bh.doc().Objects)
    click_card(SCREW, double=True)


c_both.done = lambda: c2.component_panel() is not None
c_both.done_what = "it is inserted and Move is on it"


# -- D, E ----------------------------------------------------------------------------------------------
def d_move():
    h.check("D1 the window is out of the way", not window().isVisible())
    h.check("D2 the component is named after the part", SCREW in bh.labels(), bh.labels())
    c2.type_value(c2.component_panel(), "dx", "30")


def d_ok():
    h.task_button("OK")


def d_placed():
    bh.no_dialog("Move OK")
    box = c2.box_of(c2.part(SCREW))
    h.check("D3 moved 30 along X", bh.near(box, [30 - 4.25, -4.25, -16, 30 + 4.25, 4.25, 5], 1e-3), box)
    s.undo()
    s.undo()
    h.check("D4 two undos: it was never there", SCREW not in bh.labels() and len(bh.doc().Objects) == S["volume"], bh.labels())
    s.redo()
    s.redo()
    box = c2.box_of(c2.part(SCREW))
    h.check("D5 two redos: it is back where it was", bh.near(box, [30 - 4.25, -4.25, -16, 30 + 4.25, 4.25, 5], 1e-3), box)
    s.menu("INSERT", "My Library...")


d_placed.done = ready
d_placed.done_what = "My Library opens again"


def e_again():
    w = window()
    h.check("E1 it still shows what was searched for", w.search.text() == "m5 screw", w.search.text())
    wi.key(w.search, QtCore.Qt.Key_Return)
    h.check("E2 Enter goes to the first card", w.chosen() is not None and w.chosen().name == SCREW, names()[:2])
    wi.key(w.cards, QtCore.Qt.Key_Return)


e_again.done = lambda: c2.component_panel() is not None
e_again.done_what = "Enter puts a second one in"


def e_ok():
    h.task_button("OK")


def e_checked():
    from fission180 import components, instances

    bh.no_dialog("Move OK")
    both = [c for c in components.list_components(bh.doc()) if c.Label.startswith(SCREW)]
    h.check("E3 another occurrence of the same part", len(both) == 2 and sum(instances.is_instance(c) for c in both) == 1, [c.Label for c in both])
    s.menu("INSERT", "My Library...")


e_checked.done = ready
e_checked.done_what = "My Library opens again"


# -- F --------------------------------------------------------------------------------------------------
def f_edit():
    click_card(SCREW)
    wi.click(window().edit)


f_edit.done = lambda: form() is not None
f_edit.done_what = "the form opens"


def f_type():
    f = form()
    f.fields["supplier"].setText("Test Supplier")
    f.fields["number"].setText("X91290A228")
    f.fields["link"].setText("not a page")
    f.name.setText("M5 x 16 cap screw")
    f.category.setCurrentText("Fasteners/Metric")
    wi.click(f.ok)
    h.check("F1 a page that is none is said, the form stays", form() is not None and "https://" in f.message.text(), f.message.text())
    h.shot("F-form")
    f.fields["link"].setText("https://example.com/X91290A228")
    wi.click(f.ok)


f_type.done = lambda: form() is None and ready()
f_type.done_what = "the form is taken"


def f_changed():
    w = window()
    h.check("F2 its new name and category", ("Fasteners/Metric", "M5 x 16 cap screw") in mine(), mine())
    h.check("F3 the facts show", "Supplier: Test Supplier" in w.facts.text() and "Part number: X91290A228" in w.facts.text(), w.facts.text())
    h.check("F4 the page can be opened", w.page.isVisible())
    from fission180 import hardware_catalog_ui

    before = len(hardware_catalog_ui.OPENED)
    wi.click(w.page)
    h.check("F5 it goes to the web browser", hardware_catalog_ui.OPENED[before:] == ["https://example.com/X91290A228"], hardware_catalog_ui.OPENED[before:])
    h.shot("F-changed")
    w.close()
    S["count"] = len(bh.doc().Objects)
    S["block"] = j.browser_menu("Block", "Add to My Library")


f_changed.done = lambda: form() is not None
f_changed.done_what = "Add to My Library asks for the name and the category"


# -- G ----------------------------------------------------------------------------------------------------
def g_add():
    f = form()
    h.check("G1 the name is filled in", f.name.text() == "Block", f.name.text())
    f.category.setCurrentText("Brackets")
    wi.click(f.ok)


g_add.done = lambda: form() is None
g_add.done_what = "it is added"


def g_added():
    h.check("G2 it is in the library", ("Brackets", "Block") in mine(), mine())
    h.check("G3 the design did not change", len(bh.doc().Objects) == S["count"] and App.ActiveDocument is bh.doc())
    s.menu("INSERT", "My Library...")


g_added.done = ready
g_added.done_what = "My Library opens"


# -- H ----------------------------------------------------------------------------------------------------
def h_search():
    search("m4 hex nut")


h_search.done = lambda: ready() and any(e.origin == "fission" for e in window().entries.values())
h_search.done_what = "the standard nut is found"


def h_insert():
    S["nut"] = names()[0]
    click_card(S["nut"], double=True)


h_insert.done = bh.is_open
h_insert.done_what = "the Hardware dialog opens"


def h_dialog():
    shown = bh.panel()._note.text() if hasattr(bh.panel(), "_note") else ""
    h.check("H1 with the part chosen", "M4" in str(bh.shown()) or "M4" in shown, (bh.shown(), S["nut"]))
    h.shot("H-hardware")
    h.task_button("Cancel")


def h_again():
    bh.no_dialog("Cancel")
    s.menu("INSERT", "My Library...")


h_again.done = ready
h_again.done_what = "My Library opens"


# -- I ----------------------------------------------------------------------------------------------------
def i_clear():
    search("")


i_clear.done = lambda: ready() and "Block" in names()
i_clear.done_what = "everything shows again"


def i_remove():
    w = window()
    h.check("I1 all of one's own parts", sorted(names()) == ["Block", "M5 x 16 cap screw", PLATE], names())
    asked = []
    ui().ASK = lambda text: asked.append(text) or True
    click_card("Block")
    wi.click(w.remove)
    ui().ASK = None
    h.check("I2 it asked, and said where it goes", asked and "trash folder" in asked[0], asked)


i_remove.done = lambda: ready() and "Block" not in names()
i_remove.done_what = "its card is gone"


def i_removed():
    found = [os.path.join(where, f) for where, _d, files in os.walk(S["root"]) for f in files if f.startswith("Block")]
    h.check("I3 the file is in the library's trash folder", len(found) == 1 and "trash" in found[0].lower(), found)
    kinds = [window().categories.topLevelItem(i).text(0) for i in range(window().categories.topLevelItemCount())]
    h.check("I4 the categories on the left", kinds[:2] == ["All parts", "Mechanical"], kinds)


# -- J, K ---------------------------------------------------------------------------------------------------
def j_panel():
    from fission180 import data_panel_ui

    from fission180 import versions_ui

    window().close()
    versions_ui._ensure_dock().show()
    S["panel"] = panel = versions_ui._state["panel"]
    h.settle()
    panel._fill_places()
    places = [panel.places.itemText(i) for i in range(panel.places.count())]
    h.check("J1 My Library is a place", places[-1] == "My Library", places)
    panel._place_chosen(panel.places.count() - 1)
    shown = [panel.list.item(i).data(data_panel_ui.ROLE_NAME) for i in range(panel.list.count())]
    h.check("J2 with its folders", "Mechanical" in shown, shown)
    panel._place_chosen(0)


def looks():
    from fission180 import theme

    s.menu("INSERT", "My Library...")
    for look in ("light", "neon", "dark"):
        theme.set_theme(look)
        h.settle()
        window().choose(next(k for k, e in window().entries.items() if e.name.startswith("M5")))
        h.settle()
        h.shot("K-%s" % look)
    window().resize(600, 380)
    h.settle()
    w = window()
    h.check("K1 in a low window Insert still shows, under what is known", w.insert.isVisible() and w.scroll.geometry().bottom() < w.insert.geometry().top())
    h.shot("K-small")


def the_end():
    window().close()
    os.environ.pop("FISSION180_MY_LIBRARY", None)
    h.check("K2 closed", not window().isVisible())


h.run(
    "my_library_window",
    [
        setup, a_empty, b_dropped, b_pictures, c_words, c_nothing, c_said, c_both, d_move, d_ok, d_placed, e_again, e_ok, e_checked,
        f_edit, f_type, f_changed, g_add, g_added, h_search, h_insert, h_dialog, h_again, i_clear, i_remove, i_removed, j_panel, looks, the_end,
    ],
    paced_by="state",
)
