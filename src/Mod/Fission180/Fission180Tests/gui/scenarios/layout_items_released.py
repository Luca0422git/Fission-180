# SPDX-License-Identifier: LGPL-2.1-or-later
"""No Python object of a layout item outlives what made it (fission180/layout_items.py).

PySide keeps the Python object of a layout item (QWidgetItem, QSpacerItem) as long as its
layout's whenever Python asks a layout for an item (itemAt) or adds a filled layout to one
that already belongs to a widget (addLayout). Qt deletes such an item on its own when its
widget goes, the object stays registered at the item's address, and the next widget Qt makes
there is handed to Python as that QWidgetItem: CI 2026-12-16, neon_panels' leave_sketch
("'QWidgetItem' object has no attribute 'objectName'" for 30 s, and Neon Lights' pop-up filter
logging "no attribute 'isWidgetType'"); sketch_qa and sketch_move_dialog before it.
The holders found (2026-12-16): sketch_panel_buttons asked FreeCAD's Tasks panel for its items
(Measure's OK / Cancel inside a sketch: the dialog's button box item went stale when the sketch
closed), Fillet's Variable radius points (each rebuild left its rows' items stale) and every
filled layout added to a placed one (Home, the ribbon, the Data Panel, the sketch palette...).

After start-up, then after each of: a sketch drawn, Measure open in it (its buttons float in
the Tasks panel), a sketch Fillet on a corner, the sketch closed; Extrude; the Fillet dialog
with Variable radius points added and removed, then cancelled; the Data Panel shown and closed;
Neon Lights and back to Dark: no layout item object is registered any more (Shiboken's
wrappers, items made in Python left out: they tell PySide when they go).
"""

import gc

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = {}
FRONT_TOP = V(20, 0, 10)


def none_left(when):
    """The check: no layout item object registered, with what holds any that is (the layout
    and the widget it is in) in the report."""
    from PySide import QtWidgets

    from fission180 import layout_items

    gc.collect()
    items = layout_items.live_items()
    held = []
    for item in items[:12]:
        for ref in gc.get_referrers(item):
            if isinstance(ref, QtWidgets.QLayout):
                owner = ref.parentWidget()
                held.append(
                    "%s held by %s in %s %r"
                    % (
                        type(item).__name__,
                        ref.metaObject().className(),
                        owner.metaObject().className() if owner is not None else None,
                        owner.objectName() if owner is not None else "",
                    )
                )
    h.check("%s: no layout item objects left" % when, not items, "%d left: %s" % (len(items), held))
    del items


def started():
    none_left("after start-up (Home, the ribbon, the browser)")


# -- a sketch: drawn, Measure in it, a sketch Fillet, closed ---------------------------------
def to_sketch():
    from fission180 import commands, sketch_ui

    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    s["sketch"] = sk
    sketch_ui.edit_sketch(sk)


to_sketch.done = lambda: h.in_sketch() is not None
to_sketch.done_what = "the sketch to open"


def draw():
    sk = st.s["sk"] = h.in_sketch()
    h.draw_rectangle(sk, 0, 0, 40, 30)
    h.fit(iso=False)


def measure():
    Gui.runCommand("Fission180_Measure")


def _measure_floated():
    from fission180 import measure_ui, sketch_panel_buttons

    panel = measure_ui.MeasurePanel.last
    frame = getattr(panel, "frame", None) if panel is not None and not panel._closed else None
    return frame is not None and sketch_panel_buttons.row_of(frame) is not None


measure.done = _measure_floated
measure.done_what = "Measure's box in the sketch, its buttons above the Tasks panel's scroll area"


def measure_closed():
    from fission180 import measure_ui

    none_left("with Measure open in the sketch")
    measure_ui.MeasurePanel.last.close()


measure_closed.done = lambda: not _measure_floated()
measure_closed.done_what = "Measure to close"


def fillet_tool():
    si.menu_item("MODIFY", "Fillet")


fillet_tool.done = lambda: st.tool_title() == "Fillet"
fillet_tool.done_what = "the sketch Fillet to run"


def fillet_corner():
    st.click(V(40, 0, 0), towards=V(1.0, -0.6, 0))


fillet_corner.done = lambda: st.tool() is not None and len(getattr(st.tool(), "corners", [])) == 1
fillet_corner.done_what = "the corner (40, 0) to be picked"


def fillet_radius():
    st.keys("5\n")


def _arcs():
    sk = st.sketch()
    return [g for g in sk.Geometry if g.TypeId == "Part::GeomArcOfCircle"] if sk else []


fillet_radius.done = lambda: len(_arcs()) == 1 and st.tool_title() != "Fillet"
fillet_radius.done_what = "the corner's arc and the Fillet to end"


def leave_sketch():
    from fission180 import sketch_mode

    sketch_mode.finish_sketch()


leave_sketch.done = lambda: h.in_sketch() is None and not Gui.Control.activeDialog()
leave_sketch.done_what = "the sketch to close"


def sketch_closed():
    none_left("after the sketch (Measure in it, a sketch Fillet) closed")


# -- Extrude ---------------------------------------------------------------------------------
def extrude():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, s["sketch"].Name)
    h.fit()
    h.press("e")


extrude.done = lambda: b.active_panel() is not None
extrude.done_what = "the Extrude dialog to open"


def extrude_distance():
    panel = b.active_panel()
    field = getattr(getattr(panel, "distance", None), "widget", None)
    h.check("Extrude's Distance field", field is not None)
    if field is not None:
        b.type_into(field, "10")


def extrude_ok():
    h.task_button("OK")


extrude_ok.done = lambda: not Gui.Control.activeDialog() and h.solid_volume() > 1.0
extrude_ok.done_what = "the box to be made"


def extruded():
    none_left("after Extrude")


# -- the Fillet dialog: Variable radius points added and removed, cancelled ------------------
def fillet_open():
    Gui.Selection.clearSelection()
    h.fit()
    h.press("f")


fillet_open.done = lambda: b.blend_panel() is not None
fillet_open.done_what = "the Fillet dialog to open"


def fillet_pick():
    h.click_edge(FRONT_TOP)


fillet_pick.done = lambda: b.blend_panel() is not None and len(b.blend_panel().refs) == 1
fillet_pick.done_what = "the edge to be picked"


def fillet_variable():
    b.choose(b.blend_panel().radius_type, "Variable")


fillet_variable.done = lambda: b.blend_panel().add_point_button.isVisible()
fillet_variable.done_what = "Variable's rows"


def point_add():
    b.click_widget(b.blend_panel().add_point_button)


point_add.done = lambda: len(b.blend_panel().point_rows) == 1
point_add.done_what = "a radius point's row"


def point_add_again():
    b.click_widget(b.blend_panel().add_point_button)


point_add_again.done = lambda: len(b.blend_panel().point_rows) == 2
point_add_again.done_what = "a second radius point's row"


def point_remove():
    b.click_widget(b.blend_panel().point_rows[0][2])


point_remove.done = lambda: len(b.blend_panel().point_rows) == 1
point_remove.done_what = "the first point's row to go"


def fillet_points_checked():
    none_left("in the Fillet dialog after its rows were rebuilt")


def fillet_cancel():
    h.task_button("Cancel")


fillet_cancel.done = lambda: not Gui.Control.activeDialog()
fillet_cancel.done_what = "the Fillet dialog to close"


def fillet_closed():
    none_left("after the Fillet dialog")


# -- the Data Panel, Neon Lights ---------------------------------------------------------------
def data_panel():
    from fission180 import versions_ui

    versions_ui.show_panel()


data_panel.done = lambda: __import__("fission180.versions_ui", fromlist=["x"]).panel() is not None
data_panel.done_what = "the Data Panel to show"


def data_panel_close():
    from fission180 import versions_ui

    none_left("with the Data Panel shown")
    versions_ui.hide_panel()


data_panel_close.done = lambda: not __import__("fission180.versions_ui", fromlist=["x"]).panel().isVisible()
data_panel_close.done_what = "the Data Panel to close"


def to_neon():
    from fission180 import preferences_ui

    preferences_ui.save({"theme": "neon"})


to_neon.done = lambda: __import__("fission180.theme", fromlist=["x"]).is_neon()
to_neon.done_what = "the look to be Neon Lights"


def to_dark():
    from fission180 import preferences_ui

    none_left("in Neon Lights")
    preferences_ui.save({"theme": "dark"})


to_dark.done = lambda: __import__("fission180.theme", fromlist=["x"]).name() == "dark"
to_dark.done_what = "the look to be Dark"


def done():
    none_left("at the end")


h.run(
    "layout_items_released",
    [
        st.new_design("LayoutItems"),
        started,
        to_sketch,
        draw,
        measure,
        measure_closed,
        fillet_tool,
        fillet_corner,
        fillet_radius,
        leave_sketch,
        sketch_closed,
        extrude,
        extrude_distance,
        extrude_ok,
        extruded,
        fillet_open,
        fillet_pick,
        fillet_variable,
        point_add,
        point_add_again,
        point_remove,
        fillet_points_checked,
        fillet_cancel,
        fillet_closed,
        data_panel,
        data_panel_close,
        to_neon,
        to_dark,
        done,
    ],
    paced_by="state",
)
