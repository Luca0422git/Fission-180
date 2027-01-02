# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window from right to left: Fission 180 started again in the made-up language "xr", with a profile of its own
(right_to_left_child.py has the checks). In English nothing is turned round: checked here."""

import os
import shutil
import tempfile

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import another_start
from Fission180Tests.gui import harness as h

s = {}


def english():
    from fission180 import mirror

    Gui.activateWorkbench("Fission180Workbench")
    box = QtCore.QRect(3, 4, 10, 6)
    h.check("English: nothing is turned round", not mirror.on() and mirror.rect(None, box) is box)
    taught = [n for n in ("setContentsMargins", "setStyleSheet") if hasattr(getattr(QtWidgets.QWidget, n), "fission180_old")]
    h.check("... and Qt is as it was", not taught, taught)


def other():
    s["folder"] = tempfile.mkdtemp(prefix="right-to-left-")
    shutil.copytree(another_start.profile(), s["folder"], dirs_exist_ok=True)
    s["start"] = another_start.Start("right_to_left_child", "right_to_left_child.py", s["folder"], {"FISSION180_LANGUAGE": "xr"})


other.done = lambda: "start" in s and s["start"].finished()
other.done_what = "the other Fission 180 to finish its checks"
other.timeout_s = 300


def report():
    s["start"].report("right to left")
    shutil.rmtree(s["folder"], ignore_errors=True)


if os.environ.get("FISSION180_LANGUAGE", "en") in ("xr", "ar"):  # (the whole run is in such a language)
    h.run("right_to_left", [other, report], paced_by="state")
else:
    h.run("right_to_left", [english, other, report], paced_by="state")
