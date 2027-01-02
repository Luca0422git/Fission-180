# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SKETCH > MODIFY > Move/Copy command (M in a sketch): Fusion's sketch Move/Copy with its
MOVE/COPY panel and manipulator (sketch_move_tool.py). Registered by commands.py like every
*_ui.py module.

It starts every time it is clicked in a sketch: whatever tool runs ends first (Fission 180's
or FreeCAD's), the curves selected then are its Objects. Clicked again while it runs, it
keeps running (nothing is lost)."""

import FreeCAD as App

from . import commands, sketch_mode, ui_icon_path, warn
from .i18n import tr


class SketchMoveCommand:
    title = tr("Move/Copy")
    tip = (
        tr("Move or copy sketch curves: pick them (click, or drag a box), then drag the arrows "
        "or the turn handle, or type X / Y Distance and Angle; OK (M)")
    )
    icon = "sk_move"

    def GetResources(self):
        return {"MenuText": self.title, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return App.ActiveDocument is not None

    def tool_class(self):
        from . import sketch_move_tool

        return sketch_move_tool.SketchMove

    def Activated(self):
        try:
            from . import sketch_draw

            sketch = sketch_mode.editing_sketch()
            if sketch is None:
                commands.tell(
                    tr("{command} works inside a sketch: click Create Sketch (or edit a sketch) first.", command=self.title)
                )
                return
            cls = self.tool_class()
            running = sketch_draw.current_tool()
            if isinstance(running, cls):
                running.say(tr("{tool} is running: {next}", tool=self.title, next=running.prompt()))
                return
            sketch_draw.run(cls)
        except Exception as exc:
            warn("%s failed: %s" % (self.title, exc))


class SketchRotateCommand(SketchMoveCommand):
    """Rotate sketch curves. Fusion's sketch has no Rotate of its own: its Move/Copy turns
    them (Move Type Rotate: the turn handle, or the Angle typed). This is that Move/Copy,
    started on Rotate, for the command search (S): typing "rotate" there found FreeCAD's
    Rotate / Polar Transform, whose angle snapped only while Ctrl was held (known issue
    "Sketch Rotate still snaps with Ctrl"); the turn handle here snaps to 45-degree steps
    by itself and Ctrl lets it turn freely, like every turn handle of Fission 180
    (protractor.snap_angle). Not on the ribbon: Fusion's MODIFY menu has no Rotate."""

    title = tr("Rotate (Move/Copy)")
    tip = (
        tr("Turn sketch curves about their middle: Move/Copy on its Rotate type. Drag the turn "
        "handle (it snaps to 45-degree steps; hold Ctrl to turn freely) or type the Angle; OK")
    )

    def Activated(self):
        try:
            from . import sketch_draw, sketch_move_tool

            if sketch_mode.editing_sketch() is not None:
                running = sketch_draw.current_tool()
                if isinstance(running, sketch_move_tool.SketchMove):
                    running.set_mode(sketch_move_tool.ROTATE)  # (keeps what it picked)
                    return
                sketch_move_tool.SketchMove.last_mode = sketch_move_tool.ROTATE
        except Exception as exc:
            warn("%s failed: %s" % (self.title, exc))
            return
        super().Activated()


COMMANDS = {
    "Fission180_SketchMove": SketchMoveCommand,
    "Fission180_SketchRotate": SketchRotateCommand,
}
