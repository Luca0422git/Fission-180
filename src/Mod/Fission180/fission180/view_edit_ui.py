# SPDX-License-Identifier: LGPL-2.1-or-later
"""A double-click in the 3D view edits what is under the mouse, as a double-click in the timeline
does: on a face or an edge the step that made it, on a sketch's curve the sketch, on a
construction plane, axis or point that step. The design is rolled back to the step while its dialog
is open, and back afterwards (taskui.edit_object).

Fusion has Edit Feature (and Edit Sketch) for what is under the mouse in the canvas' right-click
menu (Autodesk forum, "Edit hole features": "if you right click a feature on the model there's the
option to edit the feature"): the same entry is in the ring menu's list here (menu_items).

Only with nothing open: in a command or a sketch a double-click stays what it was there.
orbit_ui.py's event filter calls pressed() and released().
"""

import FreeCADGui as Gui

from . import blend, ui_icon_path, warn
from .compat import QtCore, QtWidgets
from .i18n import tr

NEAR = 1e-5
SKETCH = "Sketcher::SketchObject"
EDITED_ITSELF = (SKETCH, "PartDesign::Plane", "PartDesign::Line", "PartDesign::Point")


def _has(shape, element, point):
    """Whether `shape` has the face or edge `element` (or more of it) at `point`."""
    import Part

    vertex = Part.Vertex(point)
    edge = element.ShapeType == "Edge"
    for one in shape.Edges if edge else shape.Faces:
        box = one.BoundBox
        box.enlarge(NEAR)
        if not box.isInside(point):
            continue
        try:
            same = (
                blend._same_curve(element, one, NEAR)
                if edge
                else blend._same_surface(element.Surface, one.Surface, NEAR)
            )
            if same and one.distToShape(vertex)[0] < NEAR:
                return True
        except Exception:
            continue
    return False


def _point_on(element):
    if element.ShapeType == "Edge":
        return element.valueAt((element.FirstParameter + element.LastParameter) / 2.0)
    u0, u1, v0, v1 = element.ParameterRange
    for i, j in ((4, 4), (2, 2), (6, 2), (2, 6), (6, 6), (1, 4), (7, 4), (4, 1), (4, 7)):
        u, v = u0 + (u1 - u0) * i / 8.0, v0 + (v1 - v0) * j / 8.0
        if element.isPartOfDomain(u, v):
            return element.valueAt(u, v)
    return element.Vertexes[0].Point


def maker_of(step, short):
    """The step that made element `short` ("Face3", "Edge7") of `step`'s shape: the first one of
    the body from which on it is there."""
    from . import bodies, pattern

    body = bodies.body_of(step)
    element = step.Shape.getElement(short)
    point = _point_on(element)
    steps = pattern.body_history(body)
    names = [s.Name for s in steps]
    if step.Name not in names:
        return step
    maker = step
    for earlier in reversed(steps[: names.index(step.Name)]):
        if getattr(earlier, "Suppressed", False):
            continue
        if earlier.Shape.isNull() or not _has(earlier.Shape, element, point):
            break
        maker = earlier
    return maker


def _lead(obj):
    """The timeline's step for `obj` (a step an extrude made in another body: that extrude)."""
    from . import extrude_bodies, modify_bodies

    for module in (extrude_bodies, modify_bodies):
        try:
            lead = module.lead_of(obj)
            if lead is not None and module.lead_of(lead) is None and _is_follower(obj):
                return lead
        except Exception:
            continue
    return obj


def _is_follower(obj):
    from . import timeline_ops

    timeline = timeline_ops.timeline(obj.Document, deps=False)
    return timeline.find(obj.Name) is None


def target(widget, pos):
    """The step to edit for what is under pixel `pos` of a view's drawing area, or None."""
    from . import hole_common, timeline_ops

    ratio = widget.devicePixelRatioF()
    info = Gui.ActiveDocument.ActiveView.getObjectInfo(
        (int(pos.x() * ratio), int((widget.height() - pos.y()) * ratio))
    )
    if not info or not info.get("Object"):
        return None
    obj = Gui.ActiveDocument.Document.getObject(info["Object"])
    if obj is not None:
        obj, short = hole_common.resolve(obj, info.get("Component", "") or "")
    if obj is None:
        return None
    if obj.TypeId not in EDITED_ITSELF:
        if not (short or "").startswith(("Face", "Edge")):
            return None
        if obj.TypeId == "PartDesign::Body":
            obj = obj.Tip
        if obj is None:
            return None
        obj = _lead(maker_of(obj, short))
    found = timeline_ops.timeline(obj.Document, deps=False).find(obj.Name)
    return obj if found is not None else None


def _free():
    """Nothing is open, and this is the Design workspace (not VIEW over it, where the design is
    only looked at: a click there twice opened a step's dialog)."""
    from . import search_ui, timeline_ui, view_ui

    if view_ui.active():
        return False
    if Gui.ActiveDocument is None or timeline_ui._command_open():
        return False
    return search_ui.current_workspace() == "design"


def pressed(widget, event):
    """The second press of a left double-click on a view's drawing area: True when it edits
    something (its release is for released())."""
    if event.modifiers() != QtCore.Qt.NoModifier or not _free():
        return False
    _state["step"] = target(widget, event.position())
    return _state["step"] is not None


def released():
    """The double-click's button is up: the step's dialog opens (from a timer, never inside the
    event). False when it was not one of ours."""
    step, _state["step"] = _state["step"], None
    if step is None:
        return False
    QtCore.QTimer.singleShot(0, lambda: edit(step))
    return True


_state = {"step": None, "menu": None}  # double-clicked; under the mouse when the ring opened


def edit(step):
    try:
        from . import taskui

        taskui.edit_object(step)
    except ReferenceError:
        pass  # (the design was closed meanwhile)
    except Exception as exc:
        warn("edit from the 3D view: %s" % exc)


# -- the ring menu's list -------------------------------------------------------------------------
def menu_items(global_pos):
    """Edit Feature / Edit Sketch for what is under the mouse."""
    from . import ribbon_config as cfg

    _state["menu"] = None
    widget = QtWidgets.QApplication.widgetAt(global_pos)
    if widget is None or widget.metaObject().className() != "QOpenGLWidget" or not _free():
        return []
    step = target(widget, widget.mapFromGlobal(global_pos))
    if step is None:
        return []
    _state["menu"] = step
    label = tr("Edit Sketch") if step.TypeId == SKETCH else tr("Edit Feature")
    return [cfg.SEP, cfg.item(label, "Fission180_EditUnderMouse", "parameters")]


class EditUnderMouseCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Edit Feature"),
            "ToolTip": tr("Edit the step that made the face or edge under the mouse, or the sketch: "
            "the design is rolled back to it while its dialog is open (a double-click on it "
            "does the same)"),
            "Pixmap": ui_icon_path("parameters"),
        }

    def IsActive(self):
        return _state["menu"] is not None

    def Activated(self):
        step, _state["menu"] = _state["menu"], None
        if step is not None:
            edit(step)


COMMANDS = {"Fission180_EditUnderMouse": EditUnderMouseCommand}


def _install_menu():
    try:
        from . import marking_menu

        if menu_items not in marking_menu.CONTEXT_ITEMS:
            marking_menu.CONTEXT_ITEMS.insert(0, menu_items)
    except Exception as exc:
        warn("no Edit Feature in the 3D view's right-click list (%s)" % exc)


_install_menu()
