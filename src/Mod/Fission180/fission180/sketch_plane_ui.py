# SPDX-License-Identifier: LGPL-2.1-or-later
"""Redefine Sketch Plane: waits for a click on the new plane or flat face (as Create Sketch
does, with the origin planes shown), then puts the sketch there (sketch_plane.py). In the
browser's and the timeline's right-click menu of a sketch, and in Command Search."""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, sketch_plane, sketch_ui, timeline_ops, ui_icon_path, warn
from .i18n import tjoin, tr, trn


class PlaneRedefiner(sketch_ui.SketchPicker):
    """The waiting state: Create Sketch's own, for a sketch that is there already."""

    def __init__(self, sketch, body):
        self.sketch = sketch
        super().__init__(body, title=sketch_plane.TITLE)
        self.label.setText(
            tr("Click the new plane or flat face for {sketch}.", sketch=timeline_ops.shown_label(sketch))
        )
        if self.view_widget is not None:
            self.view_widget.setFocus()  # (started from the browser or timeline: Esc cancels)

    def _create(self, target):
        run(self.sketch, target)

    def reject(self):
        if self._closed:
            return True
        self._cleanup()
        Gui.Control.closeDialog()
        log("%s cancelled" % sketch_plane.TITLE)
        return True


def run(sketch, target):
    """Put the sketch on the target; says what could not follow, or why not at all."""
    try:
        failed = sketch_plane.redefine(sketch, target)
    except sketch_plane.PlaneRefused as exc:
        commands.tell(str(exc))
        return False
    except Exception as exc:
        warn("%s: %s" % (sketch_plane.TITLE, exc))
        commands.tell(tr("The sketch could not go there: {error}. Try another face or plane.", error=str(exc)))
        return False
    if failed:
        commands.tell(
            trn(
                "{sketch} moved, but {steps} cannot be made there. Edit it, or press Ctrl+Z to go back.",
                "{sketch} moved, but {steps} cannot be made there. Edit them, or press Ctrl+Z to go back.",
                len(failed),
                sketch=timeline_ops.shown_label(sketch),
                steps=tjoin(", ", failed),
            )
        )
    return True


def start(sketch):
    """Wait for the new plane or face of `sketch`. None when its plane cannot change."""
    if not commands.finish_open_dialog():
        return None
    why = sketch_plane.why_not(sketch)
    if why:
        commands.tell(why)
        return None
    body = timeline_ops.body_of(sketch)
    if body is None:
        commands.tell(tr("This sketch is in no body, so its plane cannot be changed."))
        return None
    picker = PlaneRedefiner(sketch, body)
    Gui.Control.showDialog(picker)
    return picker


def selected_sketch():
    """The sketch selected in the browser, the timeline or the 3D view, or None."""
    for sel in Gui.Selection.getSelectionEx("", 0):
        names = list(sel.SubElementNames) or [""]
        for name in names:
            obj = sel.Object
            if "." in name:
                obj = obj.getSubObject(name.rsplit(".", 1)[0] + ".", retType=1) or obj
            if obj is not None and obj.TypeId == "Sketcher::SketchObject":
                return obj
    return None


class RedefineSketchPlaneCommand:
    def GetResources(self):
        return {
            "MenuText": sketch_plane.TITLE,
            "ToolTip": tr("Move the selected sketch to another plane or flat face; what was made "
            "from it follows"),
            "Pixmap": ui_icon_path("sketch_create"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            sketch = selected_sketch()
            if sketch is None:
                commands.tell(sketch_plane.why_not(None))
                return
            start(sketch)
        except Exception as exc:
            warn("%s: %s" % (sketch_plane.TITLE, exc))


COMMANDS = {"Fission180_RedefineSketchPlane": RedefineSketchPlaneCommand}
MENU_EXTRAS = {
    "Sketcher::SketchObject": [
        (
            tr("Redefine Sketch Plane"),
            start,
            lambda sketch: not sketch_plane.why_not(sketch),
        )
    ]
}
