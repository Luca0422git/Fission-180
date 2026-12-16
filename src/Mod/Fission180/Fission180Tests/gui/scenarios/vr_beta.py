# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR (beta): VR joined the main line in 0.1.0-beta.4.5.0 (Luca, 2026-12-16: "Label VR 'beta' in
the menu and in its first-run message"). Pretend headset (fake_xr); fission180/vr_beta.py.

A  The VR command is "VR (beta)": its menu text, its tooltip (which setup has been tested) and its
   entry in UTILITIES > UTILITY.
B  The first start (the VR command): the box "VR (beta)" comes first. It says VR is a beta, which
   setup has been tested (a Meta Quest 3 through Virtual Desktop on Windows), which have not
   (SteamVR, Quest Link, Windows Mixed Reality) and that Linux needs X11, not Wayland. VR has not
   started.
C  Cancel: nothing starts, and the box comes again next time.
D  View's VR button (tooltip "VR (beta)"), the first time: the same box; the button is not ticked.
E  Start VR: VR starts, the button is ticked, the box is remembered.
F  The command ends VR; the next start has no box.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import fake_xr, vr_drive
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

S = {}


def vv():
    from fission180 import vr_view

    return vr_view


def vb():
    from fission180 import vr_beta

    return vr_beta


def frames():
    return vv().STATE["frames"]


def box_button(label):
    box = vb().box()
    for button in box.buttons() if box is not None else []:
        if button.text().replace("&", "") == label:
            return button
    return None


def panel():
    from fission180 import view_ui

    return view_ui.STATE.get("panel")


def a_design_and_labels():
    from fission180 import commands, ribbon_config, vr_input, vr_settings

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("VrBeta")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    vv().XR_MODULE = fake_xr.FakeXR()
    vr_input.TEST = vr_drive.Hands()
    vr_settings.set_smoothing("off")
    vb().reset_for_tests(False)  # (the harness marks the box seen for every other scenario)
    res = commands.FORGE_COMMANDS["Fission180_VR"]().GetResources()
    h.check("A the VR command is called VR (beta)", res["MenuText"] == "VR (beta)", res["MenuText"])
    tip = res["ToolTip"]
    h.check("A its tooltip says beta and what has been tested",
            "beta" in tip and "Quest 3" in tip and "Virtual Desktop" in tip and "Windows" in tip, tip)
    entries = [i for i in ribbon_config.UTIL_UTILITY["items"] if i and i.get("command") == "Fission180_VR"]
    h.check("A UTILITIES > UTILITY offers VR (beta)", [e["label"] for e in entries] == ["VR (beta)"], entries)
    h.check("A ... as a big button", "VR (beta)" in ribbon_config.UTIL_UTILITY["big"], ribbon_config.UTIL_UTILITY["big"])
    h.check("A the pretend headset is there", vv().available())
    h.check("A the box has not been seen", not vb().seen())


a_design_and_labels.done = lambda: App.listDocuments().get("VrBeta") is not None
a_design_and_labels.done_what = "a design"


def b_first_start():
    Gui.runCommand("Fission180_VR")


b_first_start.done = lambda: vb().box() is not None
b_first_start.done_what = "the VR (beta) box"


def b_the_box():
    box = vb().box()
    text = box.text() if box is not None else ""
    h.check("B the box is called VR (beta)", box is not None and box.windowTitle() == "VR (beta)")
    h.check("B it says VR is a beta", "It is a beta" in text, text)
    h.check("B ... the tested setup: a Meta Quest 3 through Virtual Desktop on Windows",
            "Tested: a Meta Quest 3 through Virtual Desktop on Windows" in text, text)
    h.check("B ... what is not tested yet", all(name in text for name in ("SteamVR", "Quest Link", "Windows Mixed Reality")), text)
    h.check("B ... Linux: X11, not Wayland", "Linux: only an X11 desktop works, not Wayland." in text, text)
    h.check("B it offers Start VR and Cancel", box_button("Start VR") is not None and box_button("Cancel") is not None)
    h.check("B VR has not started yet", not vv().running())
    h.shot("vr_beta_box")


def c_cancel():
    w.click(box_button("Cancel"))


c_cancel.done = lambda: vb().box() is None
c_cancel.done_what = "the box to close"


def c_nothing_started():
    h.check("C Cancel starts nothing", not vv().running())
    h.check("C ... and the box comes again next time", not vb().seen())


def d_view_button():
    from fission180 import view_ui

    view_ui.enter_workspace()


d_view_button.done = lambda: panel() is not None and panel().vr is not None and panel().vr.isVisible()
d_view_button.done_what = "View's VR button"


def d_click_it():
    button = panel().vr
    h.check("D View's VR button: its tooltip says VR (beta)", button.toolTip().startswith("VR (beta)\n"), button.toolTip())
    w.click(button)


d_click_it.done = lambda: vb().box() is not None
d_click_it.done_what = "the VR (beta) box after View's VR button"


def d_the_same_box():
    h.check("D the same box comes first", vb().box().windowTitle() == "VR (beta)")
    h.check("D VR has not started and the button is not ticked", not vv().running() and not panel().vr.isChecked())


def e_start_vr():
    S["mark"] = frames()
    w.click(box_button("Start VR"))


e_start_vr.done = lambda: vv().running() and frames() >= 10
e_start_vr.done_what = "VR running, 10 frames"


def e_running():
    h.check("E Start VR starts VR", vv().running())
    h.check("E the box is gone", vb().box() is None)
    h.check("E ... and remembered", vb().seen())
    h.check("E View's VR button is ticked", panel() is not None and panel().vr.isChecked())


def f_end():
    Gui.runCommand("Fission180_VR")


f_end.done = lambda: not vv().running()
f_end.done_what = "VR to end"


def f_again():
    Gui.runCommand("Fission180_VR")


f_again.done = lambda: vv().running() and frames() >= 5
f_again.done_what = "VR running again"


def f_no_box():
    h.check("F the next start has no box", vb().box() is None)
    Gui.runCommand("Fission180_VR")


f_no_box.done = lambda: not vv().running()
f_no_box.done_what = "VR to end"


def teardown():
    from fission180 import view_ui, vr_input

    view_ui.leave_workspace()
    vv().XR_MODULE = None
    vr_input.TEST = None
    App.closeDocument("VrBeta")
    h.expect_no_errors("VR (beta)")


h.run(
    "vr_beta",
    [
        a_design_and_labels,
        b_first_start,
        b_the_box,
        c_cancel,
        c_nothing_started,
        d_view_button,
        d_click_it,
        d_the_same_box,
        e_start_vr,
        e_running,
        f_end,
        f_again,
        f_no_box,
        teardown,
    ],
    paced_by="state",
)
