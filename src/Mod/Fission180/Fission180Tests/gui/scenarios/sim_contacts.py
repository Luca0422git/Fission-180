# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's contact types, with real clicks (known issue "bodies that touch are glued
together", fixed in 0.1.0-beta.4.5.1).

A  A base block with a smaller block standing on it. Workspace > Simulation, Create Study.
B  CONTACTS > Contact Manager: one pair, Automatic (Bonded), its friction greyed. Separation
   chosen: the friction field wakes; 0.2 typed; OK: the pair is Separation with friction 0.2,
   one undo step (Undo: Automatic again; Redo: Separation).
C  Contact Manager again: Sliding chosen, then Esc: nothing changed.
D  CONTACTS > Automatic Contacts: Contact Type Rough; Generate: the pair keeps its own type
   (Separation) in the list; OK: the study's automatic type is Rough.
E  Contact Manager: "Automatic (Rough)" chosen for the pair; OK: the pair is Rough.
F  A Fixed on a side of the base, 500 N down on the top block's top; Solve: done (the solver is
   told it works in steps), a result for each body, the reactions take the 500 N.
G  The results' drop-down offers Contact Pressure (CalculiX's contact output, which FreeCAD's
   reader skips); chosen, it is drawn: at least 500 N / 400 mm2 = 1.25 MPa somewhere under the
   top block, nothing far from it.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as rs
from Fission180Tests.gui import simsetup_steps as s

state = {}
SEPARATION = {"type": "separation", "friction": 0.2, "penetration": "symmetric"}


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("SimContacts")
    s.block(doc, "Base", (40, 20, 10), (0, 0, 0))
    s.block(doc, "Top", (20, 20, 10), (10, 0, 10))
    h.fit()
    state["doc"] = doc.Name


def a_enter():
    s.workspace("Simulation")


def a_create():
    dialog = s.new_study_dialog()
    if h.check("New Study opened", dialog is not None):
        s.click_widget(dialog.create_button)


def _pair():
    sim = s.sim()
    return sim.contact_options(s.active_study(), s.body("Base"), s.body("Top"))


def _manager():
    return s.popup_named("Fission180SimContactManager")


# -- B ------------------------------------------------------------------------------------------
def b_open():
    h.check("study made", len(s.studies()) == 1)
    s.menu_item("CONTACTS", "Contact Manager")


def b_separation():
    dialog = _manager()
    if not h.check("Contact Manager opened", dialog is not None):
        return
    table = dialog.findChild(QtWidgets.QTableWidget)
    h.check("one pair", table.rowCount() == 1, table.rowCount())
    kind = dialog.kinds[0]
    friction = dialog.frictions[0]
    h.check("Automatic (Bonded)", kind.currentText() == "Automatic (Bonded)", kind.currentText())
    h.check("friction greyed for bonded", not friction.isEnabled())
    h.check("penetration greyed for bonded", not dialog.penetrations[0].isEnabled())
    titles = [kind.itemText(i) for i in range(kind.count())]
    h.check(
        "Fusion's types",
        titles[1:] == ["Bonded", "Offset Bonded", "Separation", "Sliding", "Rough", "No Contact"],
        titles,
    )
    offset = kind.model().item(titles.index("Offset Bonded"))
    h.check("Offset Bonded offered (glued: these bodies touch)", offset.isEnabled(), None)
    ui.choose(kind, "Separation")
    h.check("friction for separation", friction.isEnabled())
    h.check(
        "penetration for separation, Symmetric by default",
        dialog.penetrations[0].isEnabled() and dialog.penetrations[0].currentText() == "Symmetric",
    )
    ui.type_into(friction, "0.2")


def b_ok():
    dialog = _manager()
    if h.check("still open", dialog is not None):
        box = dialog.findChild(QtWidgets.QDialogButtonBox)
        s.click_widget(box.button(QtWidgets.QDialogButtonBox.Ok))


def b_check():
    h.check("closed", _manager() is None)
    h.check("separation, friction 0.2", _pair() == SEPARATION, _pair())
    s.undo()


def b_undone():
    h.check("Undo: automatic (bonded) again", _pair()["type"] == "bonded", _pair())
    s.redo()


def b_redone():
    h.check("Redo: separation", _pair()["type"] == "separation", _pair())


# -- C ------------------------------------------------------------------------------------------
def c_open():
    s.menu_item("CONTACTS", "Contact Manager")


def c_sliding_esc():
    dialog = _manager()
    if not h.check("Contact Manager again", dialog is not None):
        return
    h.check("it shows Separation", dialog.kinds[0].currentText() == "Separation")
    h.check("and its friction", abs(dialog.frictions[0].value() - 0.2) < 1e-9)
    ui.choose(dialog.kinds[0], "Sliding")
    h.check("friction greyed for sliding", not dialog.frictions[0].isEnabled())
    s.close_popup("Fission180SimContactManager")


def c_check():
    h.check("Esc: nothing changed", _pair() == SEPARATION, _pair())


# -- D ------------------------------------------------------------------------------------------
def d_open():
    h.ribbon("Automatic Contacts")


def d_rough():
    from fission180 import simulation_dialogs

    p = simulation_dialogs.ContactsPanel.last
    if not h.check("Automatic Contacts opened", p is not None and not p._closed):
        return
    h.check("Bonded by default", p.kind.currentText() == "Bonded", p.kind.currentText())
    ui.choose(p.kind, "Rough")
    s.click_widget(p.generate)
    rows = [
        [p.table.item(r, c).text() for c in range(p.table.columnCount())]
        for r in range(p.table.rowCount())
    ]
    h.check("the pair keeps its own type", rows and rows[0][3] == "Separation", rows)
    s.ok()


def d_check():
    study = s.active_study()
    h.check("the study's automatic type: Rough", s.sim().settings(study)["contacts"] == "rough")
    h.check("the pair still Separation", _pair()["type"] == "separation", _pair())
    s.menu_item("CONTACTS", "Contact Manager")


# -- E ------------------------------------------------------------------------------------------
def e_automatic():
    dialog = _manager()
    if not h.check("Contact Manager", dialog is not None):
        return
    kind = dialog.kinds[0]
    h.check("Automatic (Rough) offered", kind.itemText(0) == "Automatic (Rough)", kind.itemText(0))
    ui.choose(kind, "Automatic (Rough)")
    box = dialog.findChild(QtWidgets.QDialogButtonBox)
    s.click_widget(box.button(QtWidgets.QDialogButtonBox.Ok))


def e_check():
    h.check("the pair is Rough (automatic)", _pair()["type"] == "rough", _pair())
    h.ribbon("Structural Constraints")


# -- F ------------------------------------------------------------------------------------------
def f_fix():
    base = s.body("Base")
    face = s.visible_face(base, s.side_faces(base))
    if h.check("a face of the base can be clicked", face is not None):
        s.click_face(base, face)
    s.ok()


def f_load():
    h.check("Fixed 1 made", [i.Label for i in s.items("constraint")] == ["Fixed 1"])
    h.ribbon("Structural Loads")


def f_pick():
    top = s.body("Top")
    s.click_face(top, s.top_face(top))
    s.type_in("Fission180Sim_magnitude", "500 N")
    s.ok()


def f_solve():
    h.check("Force 1 made", [i.Label for i in s.items("load")] == ["Force 1"])
    h.ribbon("Solve")


def f_go():
    dialog = s.solve_dialog()
    if h.check("Solve dialog", dialog is not None):
        s.click_widget(dialog.go)


def f_check():
    summary = s.sim().summary(s.active_study())
    h.check("solved", bool(summary), summary)
    if not summary:
        return
    h.check(
        "a result for each body",
        sorted(summary.get("bodies", {})) == ["Base", "Top"],
        summary.get("bodies"),
    )
    total = sum(r["z"] for r in summary.get("reactions", {}).values())
    h.check("the reactions take the 500 N (%.1f N)" % total, abs(total - 500.0) < 5.0, total)
    s.close_popup("Fission180SimJobStatus")


# -- G ------------------------------------------------------------------------------------------
def g_pressure():
    box = rs.legend_widget("Fission180SimResultGroup", QtWidgets.QComboBox)
    if not h.check("G the results' drop-down", box is not None):
        return
    items = [box.itemText(i) for i in range(box.count())]
    h.check("G it offers Contact Pressure", "Contact Pressure" in items, items)
    if "Contact Pressure" in items:
        ui.choose(box, "Contact Pressure")


def g_check():
    session = rs.session()
    h.check("G Contact Pressure drawn", session is not None and session.result == "contact_pressure", session and session.result)
    st = rs.stats("contact_pressure")
    top = st.get("max_at") or (0, 0, 0)
    h.check("G at least 1.25 MPa, under the top block (%s at %s)" % (st.get("max"), top), (st.get("max") or 0) >= 1.25 and 10 - 1e-6 <= top[0] <= 30 + 1e-6 and abs(top[2] - 10) < 1e-6, st)
    res = s.sim().Results(s.sim().result_object(s.active_study()))
    far = [v for v, p in zip(res.values("contact_pressure"), res.points) if p is not None and p.z < 5]
    h.check("G nothing far from the contact", max(far or [0.0]) == 0.0, max(far or [0.0]))


h.run(
    "sim_contacts",
    [
        setup,
        a_enter,
        a_create,
        b_open,
        b_separation,
        b_ok,
        b_check,
        b_undone,
        b_redone,
        c_open,
        c_sliding_esc,
        c_check,
        d_open,
        d_rough,
        d_check,
        e_automatic,
        e_check,
        f_fix,
        f_load,
        f_pick,
        f_solve,
        f_go,
        s.wait_solved(),
        f_check,
        g_pressure,
        g_check,
    ],
    paced_by="state",
)
