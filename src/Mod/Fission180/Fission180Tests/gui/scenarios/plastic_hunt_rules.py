# SPDX-License-Identifier: LGPL-2.1-or-later
"""The plastic rule dialogs and the keys every Fission 180 dialog answers (bug hunt,
2026-12-18), real input only. A plain 60 x 40 x 10 part.

  K1 Assign Plastic Rule, pick PC 2 mm, Ctrl+Z over the 3D view: the dialog is cancelled
     (nothing assigned), the part is still there (the Ctrl+Z did not undo the part).
  K2 Assign again, pick PC 2 mm, Enter over the 3D view: OK (PC assigned).
  K3 Manage Plastic Rules, PC 2 mm (In This Design) > Edit, Thickness 2.5, Save Rule,
     Ctrl+Z over the 3D view: the dialog is cancelled, the rule is 2 mm again, still
     assigned, the part still there.
  K4 Manage again, Edit, Thickness 2.5, Save Rule, Enter over the 3D view: OK (2.5 kept).
  K5 Manage: Library > Default (mm) > New, Save Rule ("New rule" in the library), Set As
     Default, Edit, Name "My Rule", Save Rule: the library holds My Rule (not New rule beside
     it) and My Rule is still the default (renaming the default rule left both).
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plastic_steps as ps

V = App.Vector
s = {}


def setup():
    ps.clear_library_prefs()
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("PlasticKeys")
    doc.openTransaction("Part")
    body = ps.box_body(doc, "Case", 0, 10, "top", shell=False)
    doc.commitTransaction()
    doc.recompute()
    from fission180 import bodies

    bodies.set_active_body(body)
    s["body"] = body.Name
    h.check("part made", ps.near(ps.volume(body), 24000.0, 1e-6), ps.volume(body))
    h.fit()
    ps.plastic_tab()


def body():
    return App.ActiveDocument.getObject(s["body"])


def rule_name():
    from fission180 import plastic

    return plastic.assigned_rule_name(App.ActiveDocument, None)


def pc_thickness():
    from fission180 import plastic

    rule = plastic.find_rule(App.ActiveDocument, "PC 2 mm")
    return float(rule["thickness"]) if rule else None


# -- K1 ---------------------------------------------------------------------------------------
def k1_open():
    Gui.Selection.clearSelection()
    h.ribbon("Assign Plastic Rule")


def k1_pick():
    p = ps.assign_panel()
    if h.check("K1: Assign open", p is not None):
        ps.click_tree_row(p.rules.tree, "PC 2 mm", "Library")


def k1_ctrl_z():
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def k1_cancelled():
    h.check("K1: Ctrl+Z cancels the Assign dialog", ps.assign_panel() is None)
    h.check("K1: nothing assigned", rule_name() == "", rule_name())
    h.check("K1: the part is still there", body() is not None and ps.near(ps.volume(body()), 24000.0, 1e-6))


# -- K2 ---------------------------------------------------------------------------------------
def k2_open():
    Gui.Selection.clearSelection()
    h.ribbon("Assign Plastic Rule")


def k2_pick():
    p = ps.assign_panel()
    if h.check("K2: Assign open", p is not None):
        ps.click_tree_row(p.rules.tree, "PC 2 mm", "Library")


def k2_enter():
    h.press(QtCore.Qt.Key_Return)


def k2_done():
    h.check("K2: Enter finishes the Assign dialog", ps.assign_panel() is None)
    h.check("K2: PC assigned", rule_name() == "PC 2 mm", rule_name())


# -- K3 ---------------------------------------------------------------------------------------
def k3_open():
    ps.menu("SETUP", "Manage Plastic Rules")


def k3_edit():
    p = ps.manage_panel()
    if h.check("K3: Manage open", p is not None):
        ps.click_tree_row(p.rules.tree, "PC 2 mm", "In This Design")
        ps.click(p.buttons["edit"])


def k3_thicker():
    p = ps.manage_panel()
    if h.check("K3: the editor shows", p is not None and p.editor.isVisible()):
        ps.type_into(p.fields["thickness"], "2.5")
        ps.click(p.save_button)


def k3_saved():
    h.check("K3: saved in the dialog: 2.5", pc_thickness() == 2.5, pc_thickness())


def k3_ctrl_z():
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def k3_cancelled():
    h.check("K3: Ctrl+Z cancels the Manage dialog", ps.manage_panel() is None)
    h.check("K3: the rule is 2 mm again", pc_thickness() == 2.0, pc_thickness())
    h.check("K3: still assigned", rule_name() == "PC 2 mm", rule_name())
    h.check("K3: the part is still there", body() is not None and ps.near(ps.volume(body()), 24000.0, 1e-6))


# -- K4 ---------------------------------------------------------------------------------------
def k4_open():
    ps.menu("SETUP", "Manage Plastic Rules")


def k4_edit():
    p = ps.manage_panel()
    if h.check("K4: Manage open", p is not None):
        ps.click_tree_row(p.rules.tree, "PC 2 mm", "In This Design")
        ps.click(p.buttons["edit"])


def k4_thicker():
    p = ps.manage_panel()
    if h.check("K4: the editor shows", p is not None and p.editor.isVisible()):
        ps.type_into(p.fields["thickness"], "2.5")
        ps.click(p.save_button)


def k4_enter():
    h.press(QtCore.Qt.Key_Return)


def k4_done():
    h.check("K4: Enter finishes the Manage dialog", ps.manage_panel() is None)
    h.check("K4: 2.5 kept", pc_thickness() == 2.5, pc_thickness())


# -- K5 ---------------------------------------------------------------------------------------
def k5_open():
    ps.menu("SETUP", "Manage Plastic Rules")


def k5_new():
    p = ps.manage_panel()
    if h.check("K5: Manage open", p is not None):
        ps.click_tree_row(p.rules.tree, "Default (mm)", "Library")
        ps.click(p.buttons["new"])


def k5_save_new():
    p = ps.manage_panel()
    if h.check("K5: a new library rule in the editor", p is not None and p.editor.isVisible()):
        h.check("K5: called New rule", p.fields["name"].text() == "New rule", p.fields["name"].text())
        ps.click(p.save_button)


def k5_default():
    from fission180 import plastic

    p = ps.manage_panel()
    h.check("K5: New rule in the library", plastic.library_rule("New rule") is not None)
    ps.click_tree_row(p.rules.tree, "New rule", "Library")
    ps.click(p.buttons["default"])


def k5_edit():
    from fission180 import plastic

    p = ps.manage_panel()
    h.check("K5: New rule is the default", plastic.default_rule_name() == "New rule", plastic.default_rule_name())
    ps.click_tree_row(p.rules.tree, "New rule", "Library")
    ps.click(p.buttons["edit"])


def k5_rename():
    p = ps.manage_panel()
    if h.check("K5: the editor shows New rule", p is not None and p.editor.isVisible()):
        ps.type_into(p.fields["name"], "My Rule")
        ps.click(p.save_button)


def k5_renamed():
    from fission180 import plastic

    names = [r["name"] for r in plastic.library_rules()]
    h.check("K5: My Rule in the library", "My Rule" in names, names)
    h.check("K5: New rule is gone (renamed, not copied)", "New rule" not in names, names)
    h.check("K5: My Rule is the default", plastic.default_rule_name() == "My Rule", plastic.default_rule_name())
    ps.ok()


h.run(
    "plastic_hunt_rules",
    [
        setup,
        k1_open,
        k1_pick,
        k1_ctrl_z,
        k1_cancelled,
        k2_open,
        k2_pick,
        k2_enter,
        k2_done,
        k3_open,
        k3_edit,
        k3_thicker,
        k3_saved,
        k3_ctrl_z,
        k3_cancelled,
        k4_open,
        k4_edit,
        k4_thicker,
        k4_enter,
        k4_done,
        k5_open,
        k5_new,
        k5_save_new,
        k5_default,
        k5_edit,
        k5_rename,
        k5_renamed,
    ],
    paced_by="state",
)
