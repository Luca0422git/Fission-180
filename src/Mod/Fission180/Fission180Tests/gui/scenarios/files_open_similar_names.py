# SPDX-License-Identifier: LGPL-2.1-or-later
"""Open brings the design asked for to the front, not another whose name begins the same.

Three designs saved and open: "Wheel 2", "Wheel" and "Cart" (their tabs in that order), then
one more called "Wheel" as well, from another folder. Opening one that is open already (the
Data Panel, Home, a linked component's Open) brings its own tab to the front. Until 2026-12-21
the tab was looked for by the beginning of its title: opening "Wheel" showed "Wheel 2".
"""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h

s = {"files": {}}


def front():
    """(the active design's file, the file of the design whose tab is in front)."""
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    sub, shown = area.activeSubWindow(), None
    for name, doc in App.listDocuments().items():
        for view in Gui.getDocument(name).mdiViewsOfType("Gui::View3DInventor"):
            if sub is not None and sub.isAncestorOf(view.graphicsView()):
                shown = doc.FileName
    return App.ActiveDocument.FileName, shown


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    s["folder"] = folder = tempfile.mkdtemp(prefix="fission180_names_")
    for key, sub, name in (
        ("Wheel 2", "", "Wheel 2"),
        ("Wheel", "", "Wheel"),
        ("Cart", "", "Cart"),
        ("the other Wheel", "other", "Wheel"),
    ):
        doc = App.newDocument(name.replace(" ", "_"))
        os.makedirs(os.path.join(folder, sub), exist_ok=True)
        path = os.path.join(folder, sub, name + ".FCStd")
        doc.saveAs(path)
        doc.Label = name
        doc.save()
        s["files"][key] = path


def opens(key):
    def ask():
        from fission180 import versions_ui

        versions_ui.open_design(s["files"][key])

    def check():
        want = s["files"][key]
        h.check("Open of %s: it is the active design, its tab in front" % key, front() == (want, want), front())

    ask.__name__ = "open_" + key.replace(" ", "_").lower()
    check.__name__ = "check_" + key.replace(" ", "_").lower()
    return [ask, check]


def cleanup():
    for name in list(App.listDocuments()):
        Gui.getDocument(name).Modified = False
        App.closeDocument(name)
    shutil.rmtree(s["folder"], ignore_errors=True)


steps = [setup]
for one in ("Cart", "Wheel", "Wheel 2", "the other Wheel", "Wheel", "Cart"):
    steps += opens(one)
h.run("files_open_similar_names", steps + [cleanup], paced_by="state")
