# SPDX-License-Identifier: LGPL-2.1-or-later
"""Redefine Sketch Plane (right-click a sketch in the browser or the timeline): click another flat
face or plane, and the sketch lies on it, its curves as they are (Fusion's command of that name).
The design is rolled back to the sketch while the dialog is open, so only faces that were there
before it can be picked; what is built on the sketch follows it. OK / Enter keeps it (one undo
step), Cancel / Esc leaves everything as it was. Document side: sketch_plane.py.
"""

from . import bodies, modify_common as mc, sketch_plane, ui_icon_path, warn
from .bodies_panel import BodyPanel, edit as _edit


class RedefinePlanePanel(BodyPanel):
    title = "Redefine Sketch Plane"
    icon = "sketch_create"
    needs_pick = ()

    def __init__(self, doc, feature=None):
        self.sketch = feature
        self.plane = None
        self.squares = None
        super().__init__(doc, "Redefine Sketch Plane", True)
        self.squares = mc.PlaneSquares(self, self._take)
        self.waiting = "Click a flat face or a plane for %s." % feature.Label
        self.info.setText(self.waiting)
        self.activate("plane")

    def build_form(self):
        self.selection_box("plane", "Sketch Plane")

    def activated(self, _name):
        if self.squares is not None and self.plane is None:
            self.squares.show(bodies.body_of(self.sketch))

    def cleared(self, _name):
        self.plane = None
        self.fields["plane"].set_text("")

    def picked(self, obj, short, _point):
        if self.squares is not None and self.squares.took_click():
            return
        if obj.TypeId in sketch_plane.PLANES and not short:
            self._take((obj, ""))
        elif short.startswith("Face"):
            self._take((obj, short))
        else:
            self.message.setText("Click a flat face or a plane.")

    def _take(self, target):
        if self._closed:
            return
        try:
            sketch_plane.check(self.sketch, target)
        except sketch_plane.PlaneError as exc:
            self.message.setText("⚠ %s" % exc)
            return
        self.plane = target
        self.fields["plane"].set_text(mc.ref_text(target))
        self.message.setText("")
        self.squares.hide()
        self.changed()

    def apply(self):
        if self.plane is None:
            self.waiting = "Click a flat face or a plane for %s." % self.sketch.Label
            return
        from . import components, sketch_ui

        target, body = self.plane, bodies.body_of(self.sketch)
        if target[0].TypeId == "App::Plane":
            target = (components.same_role_plane(body, target[0]), "")
        elif bodies.body_of(target[0]) is not body:  # (a hidden reference inside the body)
            target, _shown, _point = sketch_ui._across(body, target, target)
        elif target[1]:
            target = sketch_ui._earliest(target)
        sketch_plane.redefine(self.sketch, target, sketch_ui._set_upright)

    def can_finish(self):
        return "" if self.plane is not None else "Click a flat face or a plane."

    def remove_handles(self):
        if self.squares is not None:
            self.squares.close()


def redefine(sketch):
    """Open the dialog on `sketch`, the design rolled back to it."""
    from . import commands, edit_rollback

    try:
        if sketch is None or not commands.finish_open_dialog():
            return None
        doc = sketch.Document
        before = edit_rollback.roll_forward(sketch)
        edit_rollback.request(sketch)
        panel = _edit(RedefinePlanePanel, sketch)
        edit_rollback.unclaimed(doc)
        if before is not None:
            edit_rollback.back_later(doc.Name, *before)
        return panel
    except Exception as exc:
        warn("Redefine Sketch Plane: %s" % exc)
        return None


class RedefineSketchPlaneCommand:
    def GetResources(self):
        return {
            "MenuText": "Redefine Sketch Plane",
            "ToolTip": "Put the selected sketch on another flat face or plane; what is built on it "
            "follows",
            "Pixmap": ui_icon_path("sketch_create"),
        }

    def IsActive(self):
        return _selected() is not None

    def Activated(self):
        sketch = _selected()
        if sketch is not None:
            redefine(sketch)


def _selected():
    import FreeCADGui as Gui

    try:
        found = [s.Object for s in Gui.Selection.getSelectionEx("", 1)]
        return found[0] if len(found) == 1 and sketch_plane._own_sketch(found[0]) else None
    except Exception:
        return None


COMMANDS = {"Fission180_RedefineSketchPlane": RedefineSketchPlaneCommand}
MENU_EXTRAS = {
    "Sketcher::SketchObject": [
        ("Redefine Sketch Plane", redefine, lambda obj: sketch_plane._own_sketch(obj)),
    ]
}
