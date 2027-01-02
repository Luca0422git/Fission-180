# SPDX-License-Identifier: LGPL-2.1-or-later
"""Show All in the 3D view's right-click menu (and Simulation's), as Fusion's: every body and
component shows again; the steps inside the bodies, the sketches, construction geometry and
the origin keep their own eyes. The document side is show_all.py."""

import FreeCAD as App

from . import log, ui_icon_path, warn
from .i18n import tr


def run(doc=None):
    """Show All on `doc` (default: the active design). Returns the names shown."""
    from . import show_all

    doc = doc if doc is not None else App.ActiveDocument
    if doc is None:
        return []
    shown = show_all.show_all(doc)
    try:
        from . import components_ui

        components_ui.ISOLATED.pop(doc.Name, None)  # (Isolate is over, as Show All Bodies)
    except Exception:
        pass
    try:
        from . import browser_ui

        tree = browser_ui.widget()
        if tree is not None:
            tree.refresh(force=True)
    except Exception:
        pass
    log("show all: %d shown" % len(shown))
    return shown


class ShowAllCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Show All"),
            "ToolTip": tr("Show every body and component of the design again (sketches, "
            "construction geometry and the origin keep their own eyes)"),
            "Pixmap": ui_icon_path("nav_display"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            run()
        except Exception as exc:
            warn("Show All: %s" % exc)


COMMANDS = {"Fission180_ShowAll": ShowAllCommand}
