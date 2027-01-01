# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which commands work beside the tool that runs in a sketch; every other one replaces it, as in
Fusion (no Qt).

Until 2027-01-01 it was the other way round: only the sketch's own commands ended the running
tool. Measure, Change Parameters, Window Selection and a dozen more left it running under them,
both taking the clicks, and no tool at all ended Measure in a sketch (Luca: "clicking on measure
doesnt override the tool thats currently selected. that needs to happen with ALL tools"). So a
command that is not named here ends it, a new one too."""

from . import recent

# What only looks at the design (turns it, hides and shows, its colours), and FreeCAD's own of that
# kind; selection filters are a setting, no tool.
VIEW = (
    "Std_",
    "Fission180_Show",
    "Fission180_Style",
    "Fission180_Camera",
    "Fission180_Ground",
    "Fission180_Viewport",
    "Fission180_Toggle",
    "Fission180_Orbit",
    "Fission180_Zoom",
    "Fission180_SelectFilter",
    "Fission180_SelectPriority",
    "Fission180_FormDisplay",
    "Fission180_Save",
)
ALSO = {
    "Fission180_EnvCoolLight",
    "Fission180_EnvRimHighlights",
    "Fission180_EnvSharpHighlights",
    "Fission180_EnvSoftLight",
    "Fission180_EnvWarmLight",
    "Fission180_Pan",
    "Fission180_LookAt",
    "Fission180_SetOrbitCenter",
    "Fission180_ResetOrbitCenter",
    "Fission180_GridSettings",
    "Fission180_LayoutGrid",
    "Fission180_LayoutGridLock",
    "Fission180_SnapToGrid",
    "Fission180_ComponentColors",
    "Fission180_ComponentColorSwatch",
    "Fission180_CycleComponentColor",
    "Fission180_MeshShowFaceGroups",
    "Fission180_ComponentDrag",
    "Fission180_SelectThrough",
    "Fission180_SelectOther",  # (what lies under the pointer, for the tool that picks)
    "Fission180_AIPanel",
    "Fission180_FinishSketch",  # (OK for the tool that runs: sketch_mode.finish_sketch ends it, a spline is made)
}
# (they begin like the ones above)
NOT = {"Std_SelectAll", "Std_Measure", "Std_TransformManip", "Std_Part", "Std_DlgMacroExecute", "Std_Expressions"}

# They open no panel of their own, so nothing made them end the one that is open
ENDS_PANEL = {
    "Fission180_Properties",
    "Fission180_ManageMaterials",
    "Fission180_ConfigurationTable",
    "Fission180_DuplicateWithJoints",
    "Fission180_MyLibrary",
    "Fission180_CamGenerate",
    "Fission180_AnimTransform",
    "Fission180_AnimRestoreHome",
    "Fission180_AnimExplodeOne",
    "Fission180_AnimExplodeAll",
    "Fission180_AnimManualExplode",
    "Fission180_AnimShowHide",
    "Fission180_AnimPublishVideo",
}


def stays(name):
    """Does the running tool go on when the command `name` starts?"""
    if name in NOT:
        return False
    return name in ALSO or name in recent.NOT_REPEATABLE or name.startswith(VIEW)
