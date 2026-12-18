# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rib and Web with a plastic rule (bug hunt, 2026-12-18), real input only for what is tested.

An L bracket (legs 40 long, 5 thick, 20 deep, on XZ) with the rule PC 2 mm assigned, and a
sketch line across the inside corner (5, 25) - (25, 5) on XZ.

  R1 click the line, CREATE > Rib: the thickness starts at 0.6 x the rule's 2 mm = 1.2 and
     the Draft Angle at the rule's 1 deg; OK: the gusset triangle (200 mm2) x 1.2, less what
     the draft takes (gusset() below).
  R2 Manage Plastic Rules: PC 2 mm > Edit, Thickness 2.5, Save Rule, OK: the rib follows
     (1.5); Ctrl+Z: 1.2 again; Ctrl+Y: 1.5.
  R3 double-click Rib 1 in the timeline: the dialog shows 1.5; Esc.
  R4 save, close, open again: 1.5; Manage: Thickness 3, Save Rule, OK: the rib follows
     (1.8) after reopening too.
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plastic_steps as ps
from Fission180Tests.gui import sweep_loft_steps as st

V = App.Vector
L = 7500.0
TRI = 200.0
DRAFT = 1.0  # the rule PC 2 mm's draft angle, the rib's default (linked to the rule)


def gusset(t):
    """The bracket plus the drafted rib, by hand. The rib fills the triangle between the line
    and the inside corner (legs 20: area 200). Its pull runs from the part to the line, along
    the triangle's height H = 20 / sqrt(2) (corner to line), and the thickness t is at the
    bottom (the corner): at a height h it is t - 2 tan(draft) h. The triangle is 2h wide at
    h, so the draft takes 2 tan(draft) x (integral of h x 2h dh from 0 to H) = 2 tan(draft)
    x 2 H^3 / 3 (65.83 mm3 for 1 deg), whatever the thickness."""
    height = 20.0 / math.sqrt(2.0)
    taken = 2.0 * math.tan(math.radians(DRAFT)) * 2.0 * height**3 / 3.0
    return L + TRI * t - taken
s = {}
XZ = App.Rotation(V(1, 0, 0), 90)


def panel():
    from fission180 import rib_ui

    p = rib_ui.RibPanel.last
    return p if p is not None and not p._closed else None


def rib():
    found = [o for o in App.ActiveDocument.Objects if getattr(o, "Fission180Type", "") == "Rib"]
    return found[0] if found else None


def volume():
    return h.solid_volume()


def _sketch(body, name, points, closed):
    import Sketcher

    sk = body.newObject("Sketcher::SketchObject", name)
    sk.MapMode = "Deactivated"
    sk.Placement = App.Placement(V(0, 0, 0), XZ)
    count = len(points) if closed else len(points) - 1
    for i in range(count):
        a, b = points[i], points[(i + 1) % len(points)]
        sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    for i in range(count - 1 + (1 if closed else 0)):
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % count, 1))
    return sk


def setup():
    from fission180 import bodies, extrude, plastic

    ps.clear_library_prefs()
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("PlasticRib")
    doc.openTransaction("Bracket")
    body = bodies.new_body(doc, "Body1")
    outline = _sketch(body, "Outline", [(0, 0), (40, 0), (40, 5), (5, 5), (5, 40), (0, 40)], True)
    doc.recompute()
    extrude.make(body, outline, {"distance": 20})
    doc.recompute()
    plastic.assign_rule(doc, "PC 2 mm")
    line = _sketch(body, "RibLine", [(5, 25), (25, 5)], False)
    doc.recompute()
    doc.commitTransaction()
    bodies.set_active_body(body)
    line.ViewObject.Visibility = True
    outline.ViewObject.Visibility = False
    h.check("bracket made", st.near(volume(), L), volume())
    h.fit()
    ps.plastic_tab()


# -- R1 ---------------------------------------------------------------------------------------
def r1_select():
    h.fit()
    h.click_empty()
    h.check("R1: clicked the line", h.click_edge(V(15, 0, 15)))


def r1_rib():
    st.menu("Rib")


def r1_dialog():
    p = panel()
    if h.check("R1: Rib dialog open", p is not None and p.kind == "rib"):
        h.check("R1: thickness from the rule: 0.6 x 2 = 1.2", st.near(p.thickness.value(), 1.2), p.thickness.value())
        h.check("R1: draft from the rule: 1 deg", st.near(float(p.draft.value()), DRAFT), p.draft.value())


def r1_ok():
    h.task_button("OK")


def r1_done():
    h.check("R1: dialog closed", panel() is None)
    r = rib()
    h.check("R1: Rib 1 is 1.2 thick", r is not None and st.near(r.Thickness.Value, 1.2), r and r.Thickness)
    h.check("R1: drafted 1 deg", r is not None and st.near(float(r.DraftAngle), DRAFT), r and r.DraftAngle)
    h.check("R1: gusset 200 x 1.2, drafted", st.near(volume(), gusset(1.2)), volume())


# -- R2 ---------------------------------------------------------------------------------------
def r2_manage():
    ps.menu("SETUP", "Manage Plastic Rules")


def r2_edit():
    p = ps.manage_panel()
    if h.check("R2: Manage open", p is not None):
        ps.click_tree_row(p.rules.tree, "PC 2 mm", "In This Design")
        ps.click(p.buttons["edit"])


def r2_thicker():
    p = ps.manage_panel()
    if h.check("R2: the editor shows", p is not None and p.editor.isVisible()):
        ps.type_into(p.fields["thickness"], "2.5")
        ps.click(p.save_button)


def r2_ok():
    ps.ok()


def r2_followed():
    h.check("R2: dialog closed", ps.manage_panel() is None)
    r = rib()
    h.check("R2: the rib follows the rule: 1.5", r is not None and st.near(r.Thickness.Value, 1.5), r and r.Thickness)
    h.check("R2: gusset 200 x 1.5", st.near(volume(), gusset(1.5)), volume())


def r2_undo():
    ps.undo()


def r2_undone():
    r = rib()
    h.check("R2: Ctrl+Z: 1.2 again", r is not None and st.near(r.Thickness.Value, 1.2), r and r.Thickness)
    h.check("R2: Ctrl+Z: gusset 200 x 1.2", st.near(volume(), gusset(1.2)), volume())


def r2_redo():
    ps.redo()


def r2_redone():
    r = rib()
    h.check("R2: Ctrl+Y: 1.5", r is not None and st.near(r.Thickness.Value, 1.5), r and r.Thickness)
    h.check("R2: Ctrl+Y: gusset 200 x 1.5", st.near(volume(), gusset(1.5)), volume())


# -- R3 ---------------------------------------------------------------------------------------
def r3_edit():
    h.check("R3: double-click Rib 1", st.edit_in_timeline("Rib 1"))


def r3_shows():
    p = panel()
    if h.check("R3: editing the rib", p is not None and p.editing):
        h.check("R3: the edit shows 1.5", st.near(p.thickness.value(), 1.5), p.thickness.value())


def r3_esc():
    ps.esc()


def r3_closed():
    h.check("R3: Esc closed it", panel() is None)
    h.check("R3: still 1.5", st.near(volume(), gusset(1.5)), volume())


# -- R4 ---------------------------------------------------------------------------------------
def r4_save_close():
    doc = App.ActiveDocument
    s["path"] = os.path.join(tempfile.mkdtemp(), "plastic_hunt_rib.FCStd")
    doc.saveAs(s["path"])
    App.closeDocument(doc.Name)


def r4_open():
    App.openDocument(s["path"])
    h.fit()


def r4_reopened():
    r = rib()
    h.check("R4: reopened: 1.5", r is not None and st.near(r.Thickness.Value, 1.5), r and r.Thickness)
    h.check("R4: reopened: the part shows", st.near(volume(), gusset(1.5)), volume())


def r4_manage():
    ps.menu("SETUP", "Manage Plastic Rules")


def r4_edit():
    p = ps.manage_panel()
    if h.check("R4: Manage open", p is not None):
        ps.click_tree_row(p.rules.tree, "PC 2 mm", "In This Design")
        ps.click(p.buttons["edit"])


def r4_thicker():
    p = ps.manage_panel()
    if h.check("R4: the editor shows", p is not None and p.editor.isVisible()):
        ps.type_into(p.fields["thickness"], "3")
        ps.click(p.save_button)


def r4_ok():
    ps.ok()


def r4_followed():
    r = rib()
    h.check("R4: the rib follows after reopening: 1.8", r is not None and st.near(r.Thickness.Value, 1.8), r and r.Thickness)
    h.check("R4: gusset 200 x 1.8", st.near(volume(), gusset(1.8)), volume())


h.run(
    "plastic_hunt_rib",
    [
        setup,
        r1_select,
        r1_rib,
        r1_dialog,
        r1_ok,
        r1_done,
        r2_manage,
        r2_edit,
        r2_thicker,
        r2_ok,
        r2_followed,
        r2_undo,
        r2_undone,
        r2_redo,
        r2_redone,
        r3_edit,
        r3_shows,
        r3_esc,
        r3_closed,
        r4_save_close,
        r4_open,
        r4_reopened,
        r4_manage,
        r4_edit,
        r4_thicker,
        r4_ok,
        r4_followed,
    ],
    paced_by="state",
)
