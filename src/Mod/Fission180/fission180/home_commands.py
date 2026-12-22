# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which commands need a design in front, for the Home tab (commands.make_way_for): Home has no
ribbon tabs, but the keys and the command search still reached the design open behind it. No Qt,
no FreeCAD (unit tested)."""

from . import ribbon_config as cfg

# What the keys run that no ribbon tab lists
ALSO = (
    "Std_Undo",
    "Std_Redo",
    "Std_Delete",
    "Fission180_Delete",
    "Fission180_Copy",
    "Fission180_Cut",
    "Fission180_Paste",
    "Fission180_ToggleVisibility",
    "Fission180_ViewportsToggle",
    "Fission180_MeshShowFaceGroups",
    "Fission180_ZoomIn",
    "Fission180_ZoomOut",
)
_known = {"names": None}


def _names():
    """The commands of every tab (UTILITIES apart) and of the marking menu; what the File menu
    and UTILITIES offer works without a design, or finds one itself."""
    free = [cfg.UTIL_ADDINS, cfg.UTIL_AI, cfg.UTIL_FREECAD, cfg.UTIL_UTILITY]
    names = set(ALSO)
    for tab in cfg.TABS:
        for grp in tab["groups"]:
            if not any(grp is one for one in free):
                for entry in cfg.iter_items(grp["items"]):
                    names.update(cfg.command_names(entry["command"]))
    for entries in (cfg.MARKING_MENU, cfg.MARKING_LIST):
        for entry in cfg.iter_items(entries):
            names.update(cfg.command_names(entry["command"]))
    kept = [entry for grp in free for entry in cfg.iter_items(grp["items"])]
    for entry in kept + list(cfg.iter_items(cfg.FILE_MENU)):
        names.difference_update(cfg.command_names(entry["command"]))
    return names


def needs_design(name):
    if _known["names"] is None:
        _known["names"] = _names()
    return name in _known["names"]
