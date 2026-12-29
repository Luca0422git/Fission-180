# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the scenarios of the RENDER workspace share: the renderers that run, and what the 3D view
draws, as FreeCAD itself draws it."""

import os

import FreeCAD as App
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import harness as h


def render():
    from fission180 import render as module

    return module


def renderers():
    """The renderers this program started and that still run (Linux's list of processes)."""
    found, mine = [], str(os.getpid())
    for pid in os.listdir("/proc") if os.path.isdir("/proc") else []:
        try:
            with open("/proc/%d/stat" % int(pid)) as handle:
                stat = handle.read()
        except (OSError, ValueError):
            continue
        name, rest = stat[stat.index("(") + 1 : stat.rindex(")")], stat[stat.rindex(")") + 2 :].split()
        if name == "cycles" and rest[1] == mine and rest[0] != "Z":
            found.append(int(pid))
    return found


def view_mask(path, size):
    """How much of each pixel the bodies cover in FreeCAD's own picture of the view (0..1)."""
    import numpy as np
    from PySide import QtGui

    modes = {}
    for obj in App.ActiveDocument.Objects:  # (no edge lines: they are drawn a pixel outside)
        view = getattr(obj, "ViewObject", None)
        if view is not None and "Shaded" in getattr(view, "listDisplayModes", list)():
            try:
                modes[obj.Name], view.DisplayMode = view.DisplayMode, "Shaded"
            except ValueError:  # (a component's list names a way it does not take)
                modes.pop(obj.Name, None)
    try:
        h.view().saveImage(path, size[0], size[1], "Transparent")
    finally:
        for name, mode in modes.items():
            App.ActiveDocument.getObject(name).ViewObject.DisplayMode = mode
    image = QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGBA8888)
    data = np.frombuffer(image.constBits(), dtype=np.uint8)
    data = data.reshape(image.height(), image.bytesPerLine())[:, : 4 * image.width()]
    return data.reshape(image.height(), image.width(), 4)[..., 3].astype(float) / 255.0


def panel():
    """Scene Settings or Lamps, when it is open."""
    from fission180 import render_panels

    return render_panels.current_panel(render_panels.ScenePanel)


def no_picture():
    """The dialog is open and made no small picture by itself."""
    p = panel()
    return p is not None and p.shown is None and p.job is None and p.generate.text() == "Generate Preview"


def out_of_date():
    """The small picture shows, and says that something was changed since; none is being made."""
    p = panel()
    return p is not None and p.job is None and p.old and "Out of date" in p.preview_words.text()


def generate():
    """A step: the person clicks Generate Preview in the open Scene Settings or Lamps dialog."""

    def generate_preview():
        p = panel()
        h.check("no small picture was made by itself", no_picture() or out_of_date(), (p.shown, p.preview_words.text()))
        QtTest.QTest.mouseClick(p.generate, QtCore.Qt.LeftButton)
        h.check("one is being made, the button stops it", p.job is not None and p.generate.text() == "Stop", p.generate.text())

    return generate_preview
