# SPDX-License-Identifier: LGPL-2.1-or-later
"""Mirror with Fusion's dialog: Pattern Type (Faces / Bodies / Features), Objects and the
Mirror Plane. The plane is an origin plane (the three big squares drawn while the Mirror
Plane box waits, as in Create Sketch), a flat face of the part or a construction plane
(click it in the view or the browser). Live preview; OK / Cancel / Esc; one undo step;
double-click the Mirror in the timeline to change it. The document side is pattern.py.
"""
import FreeCAD as App

from . import pattern, ui_icon_path, warn
from .pattern_ui import PatternPanel, edit, start
from .i18n import tr


class MirrorPanel(PatternPanel):
    kind = "mirror"

    def __init__(self, doc, kind="mirror", feature=None, preselection=None):
        super().__init__(doc, kind="mirror", feature=feature, preselection=preselection)


class MirrorCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Mirror"),
            "ToolTip": tr("Mirror features, faces or a body across a plane or a flat face, "
            "with a live preview"),
            "Pixmap": ui_icon_path("mirror"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            start("mirror", MirrorPanel)
        except Exception as exc:
            warn("Mirror could not start: %s" % exc)


def edit_mirror(feature):
    edit(feature)


def about_mirrored_part(feature):
    """Double-click on the Mirror step of a mirrored component pasted into this design: it has no
    values of its own."""
    from . import commands

    commands.tell(
        tr("{step} turns this part into its other hand. Edit the steps before it to change the part, or "
        "delete it for the part as it was drawn.", step=feature.Label)
    )


class ViewProviderMirroredPart:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ui_icon_path("mirror")

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        about_mirrored_part(vobj.Object)
        return False

    def doubleClicked(self, vobj):
        about_mirrored_part(vobj.Object)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def attach_mirrored_part(obj):
    ViewProviderMirroredPart(obj.ViewObject)


COMMANDS = {"Fission180_Mirror": MirrorCommand}
EDITORS = {
    "PartDesign::Mirrored": edit_mirror,
    "Fission180::Mirror": edit_mirror,
    "Fission180::MirroredPart": about_mirrored_part,
}
__all__ = ["MirrorPanel", "MirrorCommand", "pattern"]
