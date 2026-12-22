# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Objects to Cut in the Section View dialog, with real clicks (parity round 2026-12-22):
two plates screwed together by an inserted M6 screw, a section through the screw.

A  Double-click the section: Objects to Cut lists Lower, Upper and the screw; the screw is not
   ticked (Fusion's fasteners start so) and the section draws it whole: no hatching on it.
B  Tick it: hatched. Cancel: whole again.
C  Untick Upper, OK: no hatching on Upper; Ctrl+Z: back in one step.
"""

import FreeCAD as App

from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as wi
from PySide import QtCore, QtWidgets

V = App.Vector
state = {}


def _view():
    return App.ActiveDocument.getObject(state["section"])


def _rows():
    import json

    from fission180 import drawing, drawing_cut

    rows = json.loads(drawing._get(_view(), drawing_cut.KEY, "") or "[]")
    return [r for r in rows if abs(r[4] - drawing_cut.core_weight()) < 1e-6]


def _on_screw():
    return [r for r in _rows() if abs((r[0] + r[2]) / 2.0) < 2.9]


def _off():
    """(how many lines of its own the section has, how many are switched off)"""
    from fission180 import drawing_depth

    return len(drawing_depth.section_lines(_view())), len(drawing_depth.stored(_view()))


def make():
    from fission180 import components, drawing, drawing_ui, hardware

    doc = App.newDocument("Screwed")
    made = {}
    for label, z, high in (("Lower", 0, 20), ("Upper", 20, 8)):
        part = components.new_component(doc, label)
        body = components.new_body_in(doc, part, "Body1")
        box = body.newObject("PartDesign::AdditiveBox", label + "Box")
        box.Length, box.Width, box.Height = 40.0, 30.0, high
        box.Placement.Base = V(0, 0, z)
        body.Tip = box
        made[label] = body
    doc.recompute()
    screw = components.new_component(doc, "M6 screw")
    body = components.new_body_in(doc, screw, "Body1")
    shank = body.newObject("PartDesign::AdditiveCylinder", "Shank")
    shank.Radius, shank.Height = 3.0, 34.0
    shank.Placement.Base = V(20, 15, 0)
    shank.addProperty("App::PropertyString", "Fission180Type").Fission180Type = hardware.KIND
    shank.addProperty("App::PropertyString", hardware.META)
    setattr(shank, hardware.META, '{"standard": "iso4762"}')
    body.Tip = shank
    doc.recompute()
    bodies = [made["Lower"], made["Upper"], body]
    page = drawing.create_drawing(doc, bodies, label="Screwed")
    drawing_ui.open_drawing(page)
    view = drawing.add_base_view(page, bodies, 120, 220, orientation="Top", scale=1.0)
    doc.recompute()
    state["base"], state["page"] = view.Name, page.Name


def section():
    from fission180 import drawing

    base = App.ActiveDocument.getObject(state["base"])
    h.wait_for(lambda: drawing.has_geometry(base), "the base view is drawn")
    made = drawing.add_section(base, (-30.0, 0.0), (30.0, 0.0), (0.0, -80.0), (120.0, 120.0))
    state["section"] = made.Name
    App.ActiveDocument.recompute()


def drawn():
    h.wait_for(lambda: len(_rows()) > 4, "the section is hatched part by part")
    h.check("no hatching on the screw", not _on_screw(), _on_screw())


def open_dialog():
    from fission180 import drawing

    x, y = drawing.view_position(_view())
    _w, half = drawing.view_extent(_view())
    d.double_click_at(x + 10.0, y - half + 4.0)


def _list():
    p = d.panel_of("SectionPanel")
    return p.cut_list if p is not None else None


def listed():
    rows = _list()
    if not h.check("the section's dialog", rows is not None, d.panel()):
        return
    found = [
        (rows.item(i).text(), rows.item(i).checkState() == QtCore.Qt.Checked)
        for i in range(rows.count())
    ]
    want = [("Lower", True), ("Upper", True), ("M6 screw", False)]
    h.check("Objects to Cut: the screw is not ticked", found == want, found)


def tick(name):
    def step():
        rows = _list()
        item = next(rows.item(i) for i in range(rows.count()) if rows.item(i).text() == name)
        rows.scrollToItem(item)
        option = QtWidgets.QStyleOptionViewItem()
        option.rect = rows.visualItemRect(item)
        option.features = QtWidgets.QStyleOptionViewItem.HasCheckIndicator
        box = rows.style().subElementRect(
            QtWidgets.QStyle.SE_ItemViewItemCheckIndicator, option, rows
        )
        wi.click(rows.viewport(), box.center())

    step.__name__ = "tick_" + name.replace(" ", "_")
    return step


def screw_hatched():
    h.wait_for(lambda: bool(_on_screw()), "ticked: the screw is hatched")


def cancel():
    d.cancel()


def whole_again():
    h.wait_for(lambda: _rows() and not _on_screw(), "Cancel: the screw is whole again")
    state["count"] = len(_rows())
    state["off"] = _off()


def fewer():
    h.wait_for(lambda: 0 < len(_rows()) < state["count"], "Upper unticked: fewer hatch lines")
    d.ok()


def undo():
    h.check("dialog closed", d.panel() is None)
    d.undo()


def back():
    h.wait_for(lambda: len(_rows()) == state["count"], "Ctrl+Z: Upper is cut again")
    h.wait_for(lambda: _off() == state["off"], "Ctrl+Z: the same lines are switched off again")


h.run(
    "drawing_objects_to_cut",
    [make, section, drawn]
    + [open_dialog, listed, tick("M6 screw"), screw_hatched, cancel, whole_again]
    + [open_dialog, tick("Upper"), fewer, undo, back],
    paced_by="state",
)
