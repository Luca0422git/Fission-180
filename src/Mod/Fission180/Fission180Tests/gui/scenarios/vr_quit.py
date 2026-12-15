# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180 closed while VR runs (2026-12-14). Luca: "Closing out of design freezes the whole
program". Two helpers saw FreeCAD crash as it closed with VR still on (a vr_app run that stopped
early); on purpose (a design, VR on, the Y palette open, then quit) it crashed in 6 of 10 exits:
SIGSEGV while Python ended (its heap corrupted), nothing had stopped VR. On Windows a corrupted
heap at exit can hang as well as crash.

Pretend headset (fake_xr). A saved design (a change left: Fission saves it as its automatic
version while it closes, asking nothing), VR on, the Y palette open, then the window's x (as a
person closes Fission): when FreeCAD says the window's close was accepted (its mainWindowClosed,
after every design is closed), VR has stopped (VR hooks that signal and Qt's aboutToQuit when it
starts, so it hears them before this test does); when Qt quits VR is still off. The result is
written when Qt quits (the harness's own end never comes: the window closed). A crash at exit
leaves Fission 180's crash marker: run_tests.sh fails the scenario then.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import fake_xr, vr_drive
from Fission180Tests.gui import harness as h

S = {"seen": {}}


def vv():
    from fission180 import vr_view

    return vr_view


def frames():
    return vv().STATE["frames"]


def a_design():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("VrQuit")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    S["folder"] = tempfile.mkdtemp(prefix="fission180-vr-quit-")
    doc.saveAs(os.path.join(S["folder"], "VrQuit.FCStd"))  # (saved once: closing asks nothing)


a_design.done = lambda: App.listDocuments().get("VrQuit") is not None and bool(App.getDocument("VrQuit").FileName)
a_design.done_what = "a saved design"


def b_vr():
    from fission180 import vr_input, vr_settings

    vv().XR_MODULE = fake_xr.FakeXR()
    vr_input.TEST = vr_drive.Hands()
    vr_settings.set_smoothing("off")
    Gui.runCommand("Fission180_VR")


b_vr.done = lambda: vv().running() and frames() >= 20
b_vr.done_what = "VR running, 20 frames"


def c_palette():
    h.check("VR runs", vv().running())
    vv().context().open_panel.open("y")  # (the Y palette open: what crashed most at exit)
    S["mark"] = frames()


c_palette.done = lambda: frames() >= S["mark"] + 20
c_palette.done_what = "20 frames with the Y palette open"


def _window_closed():
    S["seen"]["window closed: VR running"] = vv().running()


def _quitting():
    seen = S["seen"]
    seen["quit: VR running"] = vv().running()
    h.check("VR stopped when the window's close was accepted (before FreeCAD saves its layout and quits)",
            seen.get("window closed: VR running") is False, seen)
    h.check("... and is off as Qt quits", seen["quit: VR running"] is False, seen)
    h.check("... the pretend headset was stopped (the module's stop)", S["xr"].stops == 1 and not S["xr"].running,
            (S["xr"].stops, S["xr"].running))
    h.check("the window closed and Fission 180 quit", "window closed: VR running" in seen, seen)
    h._write(partial=False)
    for c in h.checks:
        print("[Fission 180] vr_quit %s: %s %s" % ("PASS" if c["ok"] else "FAIL", c["name"], "" if c["ok"] else c["detail"]),
              flush=True)


def d_close_window():
    """The window's x with VR on (as a person closes Fission 180 in the headset's desktop view)."""
    h.check("VR runs with the Y palette open", vv().running() and vv().context().open_panel == "y")
    S["xr"] = vv().XR_MODULE
    main = Gui.getMainWindow()
    QtCore.QObject.connect(main, QtCore.SIGNAL("mainWindowClosed()"), _window_closed)
    QtWidgets.QApplication.instance().aboutToQuit.connect(_quitting)
    QtCore.QTimer.singleShot(0, main.close)


d_close_window.done = lambda: False  # (Fission 180 quits: the result is written as Qt quits)
d_close_window.done_what = "Fission 180 to quit"


h.run("vr_quit", [a_design, b_vr, c_palette, d_close_window], paced_by="state")
