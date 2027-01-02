# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is done is written into the Python console only while that panel is open.

FreeCAD writes every step it takes as a line of Python into its Python console ("Show Text Commands" in
File > View), laid out and coloured, also while the panel is closed, as it is unless somebody opens it: 1 to 2 ms a
line, for a design of 2,500 objects 2.6 s of Select All and Clear Selection, and the text only ever grows. FreeCAD's own setting for it
("Show script commands in Python console") is taken off while the panel is closed and given back when it opens; who
has it off keeps it off."""

import FreeCAD as App
import FreeCADGui as Gui

from . import warn
from .compat import QtWidgets
from .layout_ui import CONSOLE

FREECAD = "User parameter:BaseApp/Preferences/Macro"  # no-tr
ECHO = "ScriptToPyConsole"
OURS = "User parameter:BaseApp/Preferences/Mod/Fission180/Preferences"  # no-tr
PAUSED = "ConsoleEchoPaused"  # taken off here, not by the person


def sync(shown):
    """The setting as it should be with the panel open (`shown`) or closed."""
    theirs, ours = App.ParamGet(FREECAD), App.ParamGet(OURS)
    if shown:
        if ours.GetBool(PAUSED, False):
            theirs.SetBool(ECHO, True)
            ours.RemBool(PAUSED)
    elif theirs.GetBool(ECHO, True):
        ours.SetBool(PAUSED, True)
        theirs.SetBool(ECHO, False)


def install():
    dock = Gui.getMainWindow().findChild(QtWidgets.QDockWidget, CONSOLE)
    if dock is None:
        return False

    def changed(_visible=None):
        try:
            sync(
                not dock.isHidden()
            )  # (behind another tab or in a minimized window it is still open)
        except Exception as exc:
            warn("the Python console's text: %s" % exc)

    dock.visibilityChanged.connect(changed)
    dock.toggleViewAction().toggled.connect(changed)
    changed()
    return True
