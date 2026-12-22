# SPDX-License-Identifier: LGPL-2.1-or-later
"""Remembers the last command run through Fission 180 (ribbon, keys, marking menu),
for Fusion's "Repeat <command>"."""

import sys

_last = {"name": None, "index": None, "label": None}
_history = []  # the names of the last few commands run, newest last (also unrepeatable ones)
HISTORY = 4
# Commands that end the running tool themselves and keep what it drew (Finish Sketch is
# OK for a spline being drawn): the tool running is still the one before them.
PASSING = {"Fission180_FinishSketch"}

# Commands that make no sense to repeat.
NOT_REPEATABLE = {
    "Std_Undo",
    "Std_Redo",
    "Std_Delete",
    "Fission180_CommandSearch",
    "__menu__",
    "Std_ViewFitAll",
    "Fission180_Fit",  # (wave 7: Fission 180's own Fit and New Design)
    "Fission180_NewDesign",
    "Fission180_Preferences",
    "Std_Save",
    "Std_Open",
    "Std_New",
    "Fission180_Save",
    "Fission180_SaveAs",
    "Fission180_RecoverySaveNow",
    "Fission180_VersionHistory",
    "Fission180_RecoverDocuments",
    "Fission180_FindDesign",
    "Fission180_DataPanel",
    "Fission180_FilesSettings",
    "Fission180_Home",
    "Fission180_ConnectPlace",
    "Fission180_AddAI",
    "Fission180_AIActivity",
    "Fission180_AIChat",
    # what only changes the window or the view
    "Fission180_NextTab",
    "Fission180_PreviousTab",
    "Fission180_NextWorkspace",
    "Fission180_PreviousWorkspace",
    "Fission180_ToggleVisibility",
    "Fission180_ToggleViewCube",
    "Fission180_ToggleBrowser",
    "Fission180_ToggleTimeline",
    "Fission180_ToggleNavigationBar",
    "Fission180_TextCommands",
    "Fission180_ResetLayout",
    "Fission180_FullScreen",
    "Fission180_ZoomIn",
    "Fission180_ZoomOut",
}


def record(name, label, index=None):
    _end_look_at(name)
    if name:
        _history.append(name)
        del _history[:-HISTORY]
    if name and name not in NOT_REPEATABLE:
        _last.update(name=name, index=index, label=label)


def _end_look_at(name):
    """Look At waiting for its click gives up when another command starts: it took the click
    meant for that one (Look At, then Create Sketch, then a face: the view turned and no
    sketch came)."""
    look_at = sys.modules.get("%s.look_at_ui" % __package__)
    if look_at is None or name in look_at.COMMANDS:
        return
    try:
        look_at.stop()
    except Exception:
        pass


def running_tool(past=()):
    """The name of the command whose tool may still be running: the last one run (as
    last()), past the PASSING ones (Finish Sketch, clicked while a spline is drawn, is
    recorded before it runs) and past those of `past` (commands that leave the tool
    running: X, construction), or None."""
    for name in reversed(_history):
        if name not in PASSING and name not in NOT_REPEATABLE and name not in past:
            return name
    return None


def last():
    """(name, index, label) of the last repeatable command, or None."""
    return (_last["name"], _last["index"], _last["label"]) if _last["name"] else None
