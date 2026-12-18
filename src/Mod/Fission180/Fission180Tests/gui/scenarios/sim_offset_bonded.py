# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Offset Bonded, with real clicks: bodies glued across a gap (0.1.0-beta.4.5.1's
round 4; before, the type was greyed and the bodies flew apart).

A  A base block and a top block 0.5 mm above it (farther apart than the 0.1 mm contact
   tolerance, within the 1 mm search distance). Workspace > Simulation, Create Study.
B  CONTACTS > Contact Manager: the pair is listed with its 0.5 mm gap, type "None (a gap)";
   only Offset Bonded can be chosen for it (the others greyed, with why). Offset Bonded
   chosen; OK: the pair is Offset Bonded, one undo step.
C  Study Settings > Contacts: the Offset Bonded Search Distance field shows 1 mm; 0.4 mm typed,
   OK: the pair is out of reach (no longer glued); Undo: 1 mm again, glued.
D  A Fixed on a side of the base, 500 N down on the top block's top; Solve: done, the reactions
   take the 500 N through the gap.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as s

state = {}


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("SimOffsetBonded")
    s.block(doc, "Base", (40, 20, 10), (0, 0, 0))
    s.block(doc, "Top", (20, 20, 10), (10, 0, 10.5))
    h.fit()
    state["doc"] = doc.Name


def a_enter():
    s.workspace("Simulation")


def a_create():
    dialog = s.new_study_dialog()
    if h.check("A New Study opened", dialog is not None):
        s.click_widget(dialog.create_button)


def _kinds():
    return sorted((a.Label, b.Label, k) for a, b, k in s.sim().contacts(s.active_study()))


def _manager():
    return s.popup_named("Fission180SimContactManager")


# -- B ------------------------------------------------------------------------------------------
def b_open():
    h.check("A study made, nothing glued yet", len(s.studies()) == 1 and _kinds() == [], _kinds())
    s.menu_item("CONTACTS", "Contact Manager")


def b_choose():
    dialog = _manager()
    if not h.check("B Contact Manager opened", dialog is not None):
        return
    table = dialog.findChild(QtWidgets.QTableWidget)
    h.check("B one pair", table.rowCount() == 1, table.rowCount())
    if table.rowCount() != 1:
        return
    h.check("B its gap: 0.5 mm", table.item(0, 5).text().startswith("0.5"), table.item(0, 5).text())
    h.check("B type: None (a gap)", table.item(0, 2).text() == "None (a gap)", table.item(0, 2).text())
    kind = dialog.kinds[0]
    h.check("B Automatic (none: a gap)", kind.currentText() == "Automatic (none: a gap)", kind.currentText())
    model = kind.model()
    usable = [kind.itemText(i) for i in range(1, kind.count()) if model.item(i).isEnabled()]
    h.check("B only Offset Bonded for a gap", usable == ["Offset Bonded"], usable)
    bonded = model.item(kind.findText("Bonded"))
    h.check("B the others greyed, with why", not bonded.isEnabled() and "gap" in bonded.toolTip(), bonded.toolTip())
    ui.choose(kind, "Offset Bonded")
    h.check("B type: Offset Bonded", table.item(0, 2).text() == "Offset Bonded", table.item(0, 2).text())


def b_ok():
    dialog = _manager()
    if h.check("B still open", dialog is not None):
        box = dialog.findChild(QtWidgets.QDialogButtonBox)
        s.click_widget(box.button(QtWidgets.QDialogButtonBox.Ok))


def b_check():
    h.check("B glued across the gap", _kinds() == [("Base", "Top", "offset_bonded")], _kinds())
    s.undo()


def b_undone():
    h.check("B Undo: not glued", _kinds() == [], _kinds())
    s.redo()


def b_redone():
    h.check("B Redo: glued again", _kinds() == [("Base", "Top", "offset_bonded")], _kinds())


# -- C ------------------------------------------------------------------------------------------
def c_open():
    s.menu_item("MANAGE", "Settings")


def c_search():
    from fission180 import simulation_dialogs

    p = simulation_dialogs.SettingsPanel.last
    if not h.check("C Study Settings opened", p is not None and not p._closed):
        return
    tabs = p.tabs
    names = [tabs.tabText(i) for i in range(tabs.count())]
    if "Contacts" in names:
        tabs.setCurrentIndex(names.index("Contacts"))
    field = getattr(tabs, "search", None)
    if not h.check("C the Offset Bonded Search Distance field", field is not None and field.isVisible()):
        return
    h.check("C it shows 1 mm", abs(field.mm() - 1.0) < 1e-9, field.mm())
    ui.type_into(field, "0.4 mm")
    s.ok()


def c_check():
    search = s.sim().settings(s.active_study())["offset_search"]
    h.check("C 0.4 mm: the pair is out of reach (%s)" % search, abs(search - 0.4) < 1e-9 and _kinds() == [], (search, _kinds()))
    s.undo()


def c_undone():
    search = s.sim().settings(s.active_study())["offset_search"]
    h.check("C Undo: 1 mm, glued", abs(search - 1.0) < 1e-9 and _kinds() == [("Base", "Top", "offset_bonded")], (search, _kinds()))
    h.ribbon("Structural Constraints")


# -- D ------------------------------------------------------------------------------------------
def d_fix():
    base = s.body("Base")
    face = s.visible_face(base, s.side_faces(base))
    if h.check("D a face of the base can be clicked", face is not None):
        s.click_face(base, face)
    s.ok()


def d_load():
    h.check("D Fixed 1 made", [i.Label for i in s.items("constraint")] == ["Fixed 1"])
    h.ribbon("Structural Loads")


def d_pick():
    top = s.body("Top")
    s.click_face(top, s.top_face(top))
    s.type_in("Fission180Sim_magnitude", "500 N")
    s.ok()


def d_solve():
    h.check("D Force 1 made", [i.Label for i in s.items("load")] == ["Force 1"])
    h.ribbon("Solve")


def d_go():
    dialog = s.solve_dialog()
    if h.check("D Solve dialog", dialog is not None):
        s.click_widget(dialog.go)


def d_check():
    summary = s.sim().summary(s.active_study())
    h.check("D solved", bool(summary), summary)
    if not summary:
        return
    total = sum(r["z"] for r in summary.get("reactions", {}).values())
    h.check("D the reactions take the 500 N through the gap (%.1f N)" % total, abs(total - 500.0) < 5.0, total)
    s.close_popup("Fission180SimJobStatus")


h.run(
    "sim_offset_bonded",
    [
        setup,
        a_enter,
        a_create,
        b_open,
        b_choose,
        b_ok,
        b_check,
        b_undone,
        b_redone,
        c_open,
        c_search,
        c_check,
        c_undone,
        d_fix,
        d_load,
        d_pick,
        d_solve,
        d_go,
        s.wait_solved(),
        d_check,
    ],
    paced_by="state",
)
