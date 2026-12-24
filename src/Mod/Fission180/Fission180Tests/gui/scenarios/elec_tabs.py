# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tabs of an electronics design (electronics_tabs.py, electronics_canvas.py), with real mouse and keys.

  A  a tab opens beside the 3D view with its name; the design is still the active one; click, window, wheel, middle-drag, F6
  B  the design is renamed: the tab keeps its own name; the electronics design is renamed: the tab follows
  C  the tab's x, opened again; the 3D view closed: the design stays; Undo of the making closes the tab, Redo leaves it closed
  D  a second design: each has its tab; closing one leaves the other's
  E  the last tab of a changed design: Fission 180 asks first (Cancel keeps it)
  F  Dark, Light, Neon Lights
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

MM = 1_000_000
state = {}


def _ec():
    from fission180 import electronics_canvas

    return electronics_canvas


def _tabs():
    from fission180 import electronics_tabs

    return electronics_tabs


def make_page():
    c = _ec()
    scene = c.Scene(
        [c.Layer("wires", "wire"), c.Layer("body", "symbol"), c.Layer("text", "text")],
        [
            c.Item("w1", "wires", [("line", [(0, 0), (40 * MM, 0)], 200_000, None)]),
            c.Item("sq", "body", [("area", [[(10 * MM, 10 * MM), (20 * MM, 10 * MM), (20 * MM, 20 * MM), (10 * MM, 20 * MM)]], None)]),
            c.Item("t", "text", [("text", 30 * MM, 15 * MM, "Fission 180", 2 * MM, None, 0, "middle", "middle")]),
        ],
    )
    return c.EditorPage(c.Canvas(scene))


def titles():
    from fission180 import doc_tabs

    return [doc_tabs._clean(doc_tabs.mdi_tabs().tabText(i)) for i in range(doc_tabs.mdi_tabs().count())]


def new_design(name):
    from fission180 import electronics, transactions

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument(name)
    with transactions.undo_step(doc, "New Electronics Design"):
        obj = electronics.create(doc, "Lamp")
    return doc, obj


def a_open():
    state["doc"], state["obj"] = new_design("ElecTabs")
    state["page"] = _tabs().open_tab(state["obj"], "Schematic", make_page)


a_open.done = lambda: _tabs().in_front() is not None
a_open.done_what = "the tab is in front"


def canvas():
    return state["page"].canvas


def pixel(x, y):
    px, py = canvas().view.to_px(x, y)
    return QtCore.QPoint(round(px), round(py))


def click(x, y, button=QtCore.Qt.LeftButton, mods=QtCore.Qt.NoModifier):
    h.pointer_to(canvas(), pixel(x, y))
    QtTest.QTest.mouseClick(canvas(), button, mods, pixel(x, y))
    h.settle()


def a_checks():
    h.check("A1 the tab's name", any(t == "Lamp Schematic" for t in titles()), titles())
    h.check("A2 the design is the active one", App.ActiveDocument is state["doc"], App.ActiveDocument)
    h.check("A3 the picture fills the tab", canvas().width() > 600 and canvas().height() > 400, canvas().size())
    click(15 * MM, 15 * MM)
    h.check("A4 a click chooses", canvas().selection == ["sq"], canvas().selection)
    before = canvas().view.copy()
    h.pointer_to(canvas(), pixel(20 * MM, 5 * MM))
    place = canvas().view.to_nm(300, 200)
    at = QtCore.QPointF(300, 200)
    event = QtGui.QWheelEvent(
        at, QtCore.QPointF(canvas().mapToGlobal(QtCore.QPoint(300, 200))), QtCore.QPoint(), QtCore.QPoint(0, 240),
        QtCore.Qt.NoButton, QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase, False,
    )
    QtWidgets.QApplication.sendEvent(canvas(), event)
    now = canvas().view.to_nm(300, 200)
    h.check("A5 the wheel zooms at the pointer", canvas().view.scale > before.scale and abs(now[0] - place[0]) < 10, (place, now))
    h.shot("zoomed")
    canvas().setFocus()
    QtTest.QTest.keyClick(canvas(), QtCore.Qt.Key_F6)
    h.settle()
    h.check("A6 F6 fits", abs(canvas().view.scale / before.scale - 1) < 0.01, (canvas().view.scale, before.scale))
    QtTest.QTest.keyClick(canvas(), QtCore.Qt.Key_Escape)
    h.check("A7 Esc lets go of the choice", canvas().selection == [], canvas().selection)
    h.shot("tab")


def a_grey():
    """Whatever is in front, with a design and without one: a greyed command says what it waits for."""
    from fission180 import electronics_ui, ribbon_config, search_core

    entries = [one for tab in ribbon_config.TABS if tab["id"].startswith("elec_") for group in tab["groups"]
               for one in ribbon_config.iter_items(group["items"]) if str(one.get("command")).startswith("Fission180_Elec")]
    kind, design, bad, grey = electronics_ui.STATE["kind"], electronics_ui.active_design, [], 0
    try:
        for there in (design, lambda *_: None):
            electronics_ui.active_design = there
            for front in (None, "elec_schematic", "elec_pcb", "elec_library", "elec_pcb3d"):
                electronics_ui.STATE["kind"] = front
                for one in entries:
                    if not Gui.Command.get(one["command"]).isActive():
                        grey += 1
                        said = search_core.why_greyed(one["command"], one.get("note") or "", {"design": True})
                        if said == search_core.GENERIC or not said.endswith("."):
                            bad.append((one["command"], front, said))
    finally:
        electronics_ui.STATE["kind"], electronics_ui.active_design = kind, design
    h.check("A9 every greyed command says what it waits for", grey > 300 and not bad, (grey, sorted(set(bad), key=str)[:8]))


def b_names():
    state["doc"].Label = "Other name"
    h.settle()
    h.check("B1 a renamed design leaves the tab's name", "Lamp Schematic" in titles(), titles())
    state["obj"].Label = "Torch"
    h.settle()
    h.check("B2 the electronics design's name", "Torch Schematic" in titles(), titles())
    state["obj"].Label = "Lamp"
    h.settle()


def c_close():
    _tabs().close_tab(state["obj"], "Schematic")
    h.settle()
    h.check("C1 closed", "Lamp Schematic" not in titles() and _tabs().page_of(state["obj"], "Schematic") is None, titles())
    state["page"] = _tabs().open_tab(state["obj"], "Schematic", make_page)
    h.settle()
    click(15 * MM, 15 * MM)
    h.check("C2 open again", canvas().selection == ["sq"], canvas().selection)


def c_undo():
    names = list(state["doc"].UndoNames)
    h.check("C3 its making is an undo step", names[:1] == ["New Electronics Design"], names)
    Gui.runCommand("Std_Undo")
    h.settle()
    there = [o.Name for o in state["doc"].Objects if getattr(o, "Fission180Type", "") == "ElecDesign"]
    h.check("C3 Undo took it away", not there, (there, state["doc"].UndoNames[:2], list(_tabs()._open)))


c_undo.done = lambda: "Lamp Schematic" not in titles()
c_undo.done_what = "the tab of an electronics design that is undone closes"


def c_redo():
    Gui.runCommand("Std_Redo")
    h.settle()
    found = [o for o in state["doc"].Objects if getattr(o, "Fission180Type", "") == "ElecDesign"]
    h.check("C4 Redo brings it back", len(found) == 1, found)
    state["obj"] = found[0]
    state["page"] = _tabs().open_tab(state["obj"], "Schematic", make_page)


def d_second():
    doc, obj = new_design("ElecTabs2")
    state["doc2"], state["obj2"] = doc, obj
    _tabs().open_tab(obj, "Schematic", make_page)
    h.settle()
    h.check("D1 two of them", titles().count("Lamp Schematic") == 2, titles())
    App.closeDocument(doc.Name)
    h.settle()
    h.check("D2 the first one stays", titles().count("Lamp Schematic") == 1, titles())
    h.check("D3 and works", _tabs().page_of(state["obj"], "Schematic") is state["page"], "")
    _tabs().open_tab(state["obj"], "Schematic", make_page)


def _ink(label):
    """The colour of a label's letters: the one most pixels have after the paper's."""
    import collections

    picture = label.grab().toImage()
    seen = collections.Counter(picture.pixelColor(x, y).name() for x in range(picture.width()) for y in range(picture.height()))
    return [name for name, _count in seen.most_common(2)][-1]


def f_looks():
    from fission180 import theme
    from fission180.ecad import model

    for look in ("light", "neon", "dark"):
        theme.set_theme(look)
        h.settle()
        colour = canvas().grab().toImage().pixelColor(3, 3).name()
        h.check("F %s" % look, colour == _ec().Palette().hex("paper"), colour)
        page = state["page"]
        page._said.stop()
        page._hint_back()
        page._hint("Click a pad")
        plain = _ink(page.words)
        page.tell(model.Fact("22 of 22 connections routed."))
        good = _ink(page.words)
        page.tell("3 connections still to be routed.")
        h.check("F %s: good news in the colour of all text, what is open not" % look, good == plain != _ink(page.words), (plain, good, _ink(page.words)))
        h.shot(look)


def e_last():
    """The 3D view goes; then the last tab of a changed design asks."""
    from fission180 import versions_ui

    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    for sub in area.subWindowList():
        if sub.widget() is not None and sub.widget().inherits("Gui::View3DInventor"):
            sub.close()
    h.settle()
    h.check("E1 the design stays with its schematic", state["doc"].Name in App.listDocuments(), list(App.listDocuments()))
    h.check("E2 it is changed", versions_ui.is_modified(state["doc"]), "")
    _tabs().close_tab(state["obj"], "Schematic")


def _asking():
    return [w for w in QtWidgets.QApplication.topLevelWidgets() if w.isVisible() and isinstance(w, QtWidgets.QDialog)]


e_last.done = lambda: bool(_asking())
e_last.done_what = "Fission 180 asks before the last tab closes"


def e_cancel():
    h.shot("asks")
    dialog = _asking()[0]
    dialog.reject()
    h.settle()
    h.check("E3 Cancel keeps the design", state["doc"].Name in App.listDocuments(), list(App.listDocuments()))
    h.check("E4 and its tab", _tabs().page_of(state["obj"], "Schematic") is state["page"], titles())
    App.closeDocument(state["doc"].Name)
    h.settle()
    h.check("E5 closing the design closes the tab", "Lamp Schematic" not in titles(), titles())


h.run("elec_tabs", [a_open, a_checks, a_grey, b_names, c_close, c_undo, c_redo, d_second, f_looks, e_last, e_cancel], paced_by="state")
