# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window title says "Fission 180", not "Fission 180 1.1.4" (fission180/window_title.py;
Luca, 2026-11-04: "the top title of Fission 180 shows 1.1.4. Which is not correct").

The tests run on the official FreeCAD, whose window is FreeCAD's: there window_title leaves
the title alone. So the scenario first checks that, then makes this FreeCAD look like the
Fission 180 program (its application name and Config "Application", as src/Main sets them)
with the title FreeCAD wrote at start ("Fission 180 1.1.4"), and checks:

A  On FreeCAD's own window nothing changes (FreeCAD 1.1.4 keeps its version). When the
   scenarios run on the compiled Fission 180 (the full build), A checks its own title instead.
B  In the Fission 180 program the title becomes "Fission 180" at once, and the setting
   General/ShowVersionInTitle is off.
C  A new design: FreeCAD writes the title itself (C++), now "<design> - Fission 180", with no
   1.1.4 in it.
D  The window's icon (app_icon.py): FreeCAD's window keeps its own; the Fission 180 program's has the mark, and a
   simpler picture of it where it is small.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h

s = {}
GENERAL = "User parameter:BaseApp/Preferences/General"


def main():
    return Gui.getMainWindow()


def a_freecad_keeps_its_title():
    from fission180 import window_title

    s["app_name"] = QtWidgets.QApplication.applicationName()
    s["config"] = App.ConfigGet("Application")
    before = main().windowTitle()
    if window_title.is_own_program(s["config"], App.ConfigGet("ExeName")):
        # The full build's scenarios run on the compiled Fission 180, not FreeCAD: A is FreeCAD's case.
        h.check("A: the compiled Fission 180 keeps its own title", window_title.apply() is True, before)
        return
    done = window_title.apply()
    h.check("A: nothing done on FreeCAD's own window", done is False, (s["config"], before))
    h.check("A: FreeCAD's title unchanged", main().windowTitle() == before, main().windowTitle())
    h.check(
        "A: FreeCAD's setting unchanged",
        App.ParamGet(GENERAL).GetBool("ShowVersionInTitle", True),
    )


def _picture(size):
    return main().windowIcon().pixmap(size, size).toImage()


def _colours(picture):
    """How many different colours the picture has, by eye (16 steps of each)."""
    seen = set()
    for x in range(picture.width()):
        for y in range(picture.height()):
            c = picture.pixelColor(x, y)
            seen.add((c.red() // 16, c.green() // 16, c.blue() // 16, c.alpha() // 128))
    return len(seen)


def a_freecad_keeps_its_icon():
    from fission180 import app_icon, window_title

    s["icon"] = main().windowIcon()
    if window_title.is_own_program(s["config"], App.ConfigGet("ExeName")):
        return
    before = main().windowIcon().cacheKey()
    h.check("D: FreeCAD's window keeps its icon", app_icon.apply() is False and main().windowIcon().cacheKey() == before)


def d_icon():
    from fission180 import app_icon

    h.check("D: the Fission 180 program's window has the mark", app_icon.apply() is True)
    sizes = sorted(q.width() for q in main().windowIcon().availableSizes())
    h.check("D: a picture for each size", sizes == sorted(app_icon.SIZES), sizes)
    small, large = _colours(_picture(32)), _colours(_picture(48))
    h.check("D: the simpler one where it is small", 10 < small < 0.7 * large, (small, large))


def b_as_fission180():
    from fission180 import window_title

    QtWidgets.QApplication.setApplicationName("Fission 180")
    App.ConfigSet("Application", "Fission 180")
    version = ".".join(App.ConfigGet(k) for k in ("BuildVersionMajor", "BuildVersionMinor", "BuildVersionPoint"))
    main().setWindowTitle("Fission 180 %s%s" % (version, App.ConfigGet("BuildVersionSuffix") or ""))
    s["version"] = version
    h.check("B: Fission 180's title written once", window_title.apply() is True)


def b_title():
    title = main().windowTitle()
    h.check("B: the title says just Fission 180", title == "Fission 180", title)
    h.check(
        "B: FreeCAD's version is off in the title setting",
        not App.ParamGet(GENERAL).GetBool("ShowVersionInTitle", True),
    )


def c_new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("TitleCheck")
    h.fit()


def c_title():
    h.wait_for(lambda: "TitleCheck" in main().windowTitle(), "FreeCAD to write the design's title")
    title = main().windowTitle()
    h.check("C: the design's title ends in Fission 180", title.endswith("- Fission 180"), title)
    h.check("C: no FreeCAD version in it", s["version"] not in title, title)


def d_restore():
    QtWidgets.QApplication.setWindowIcon(s["icon"])
    main().setWindowIcon(s["icon"])
    QtWidgets.QApplication.setApplicationName(s["app_name"])
    App.ConfigSet("Application", s["config"] or "FreeCAD")
    App.ParamGet(GENERAL).SetBool("ShowVersionInTitle", True)
    h.expect_no_errors("the window title")


STEPS = [a_freecad_keeps_its_title, a_freecad_keeps_its_icon, b_as_fission180, b_title, d_icon, c_new_design, c_title, d_restore]

h.run("window_title", STEPS, paced_by="state")
