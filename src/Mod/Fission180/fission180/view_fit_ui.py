# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fit (F6, the navigation bar's Fit): view_fit.fit as a command. FreeCAD's own
Std_ViewFitAll framed the grids too and zoomed in on a point in an empty design."""

import FreeCADGui as Gui

from . import commands, log, ui_icon_path, view_fit, warn
from .i18n import tr


class FitCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Fit"),
            "ToolTip": tr("Fit the design (or the sketch being edited) to the view"),
        }

    def IsActive(self):
        return Gui.ActiveDocument is not None

    def Activated(self):
        try:
            if view_fit._view() is None:
                # not a 3D view (a drawing's sheet): FreeCAD's own fit of that view
                Gui.SendMsgToActiveView("ViewFit")
                return
            if view_fit.fit():
                if view_fit.IN_VR is not None:
                    view_fit.show_in_vr(view_fit.shown_box())
                log("fit")
            else:
                commands.tell(tr("There is no 3D view to fit."))
        except Exception as exc:
            warn("Fit failed: %s" % exc)


def _zoom(text, tip, closer):
    """Zoom In / Zoom Out: one notch of the wheel at the middle of the view. (FreeCAD's own two
    send the message to the view with the keyboard focus: after a dialog closed, or a click on
    the ribbon, none has it and the keys did nothing.)"""

    class Command:
        def GetResources(self):
            return {"MenuText": text, "ToolTip": tip, "Pixmap": ui_icon_path("nav_zoom")}

        def IsActive(self):
            return Gui.ActiveDocument is not None

        def Activated(self):
            try:
                view = Gui.ActiveDocument.ActiveView
                if hasattr(view, "zoomIn"):  # (a drawing's sheet has its own zoom)
                    view.zoomIn() if closer else view.zoomOut()
                else:
                    Gui.runCommand("Std_ViewZoomIn" if closer else "Std_ViewZoomOut")
            except Exception as exc:
                warn("%s: %s" % (text, exc))

    return Command


COMMANDS = {
    "Fission180_Fit": FitCommand,
    "Fission180_ZoomIn": _zoom(tr("Zoom In"), tr("Come closer to the middle of the view (Ctrl++)"), True),
    "Fission180_ZoomOut": _zoom(tr("Zoom Out"), tr("Go back from the middle of the view (Ctrl+-)"), False),
}
