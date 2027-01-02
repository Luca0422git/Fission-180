# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SKETCH > CREATE > Fit Curves to Mesh Section command (sketch_fit_section_tool.py),
registered by commands.py like every *_ui.py module."""

from . import commands, sketch_mode, sketch_move_ui, warn
from .i18n import tr


class FitSectionCommand(sketch_move_ui.SketchMoveCommand):
    title = tr("Fit Curves to Mesh Section")
    tip = (
        tr("Real lines, arcs, circles and splines on the line where a plane cuts a mesh: click the "
        "section line; OK")
    )
    icon = "mesh_section"

    def tool_class(self):
        from . import sketch_fit_section_tool

        return sketch_fit_section_tool.SketchFitSection

    def Activated(self):
        try:
            from . import mesh_section_fit

            sketch = sketch_mode.editing_sketch()
            if sketch is not None and not mesh_section_fit.sections_of(sketch):
                commands.tell(
                    tr("Fit Curves to Mesh Section: this sketch holds no mesh section. Make one "
                    "with MESH > CREATE > Create Mesh Section Sketch and edit that sketch.")
                )
                return
        except Exception as exc:
            warn("%s failed: %s" % (self.title, exc))
            return
        super().Activated()


COMMANDS = {"Fission180_SketchFitSection": FitSectionCommand}
