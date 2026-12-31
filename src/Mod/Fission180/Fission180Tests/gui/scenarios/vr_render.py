# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RENDER workspace in a PC's VR with a pretend headset: Render stays on the PC (it was taken off
the Quest on 2026-12-31, there is no renderer for Android), and works in its headset too. A made-up
block; the right laser on the real panels.

R1 ≡ > Render (the laser): the workspace is on; Y shows RENDER's tools.
R2 Scene Settings: its dialog on a VR panel; a brightness, OK (the laser): kept by the design.
R3 Render: its dialog on a VR panel, OK (the laser): the picture is made, and its window is a VR panel.
R3b Lamps: its dialog; Add Soft Box (the laser), the laser on the block aims the lamp there, OK: kept.
   Turntable: its dialog on a VR panel, Cancel.
R4 In-canvas Render: its picture is in the window's 3D view, which the headset does not show: said so.
R5 ≡ > Design; VR off.

R2 to R4 need the renderer (tools/fission180/render); without it the tools are greyed and say why."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import fake_xr
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import quest_journey_steps as qj
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import vr_animation_steps as va
from Fission180Tests.gui import vr_app_steps as a
from Fission180Tests.gui import vr_home_steps as home

TAB = "rnd_render"
R = {"told": [], "path": os.path.join(tempfile.mkdtemp(prefix="fission180-vr-render-"), "block.png")}
va.N["xr"] = fake_xr.FakeXR()


def render():
    from fission180 import render as module

    return module


def panels():
    from fission180 import render_panels

    return render_panels


def field(name):
    p = panels().current_panel()
    return p.form.findChild(QtWidgets.QWidget, panels().PREFIX + name) if p is not None else None


def workspace():
    from fission180 import workspace_switch

    return workspace_switch.current()


def r_design():
    doc = App.newDocument("VrRender")
    st.block(doc, "Block", (30, 20, 10), (0, 0, 0))
    doc.recompute()
    h.fit()


def r_ready():
    from fission180 import commands

    qj.J["hands"] = a.S["hands"]
    R["tell"] = commands.tell

    def tell(text):
        R["told"].append(text)
        return R["tell"](text)

    commands.tell = tell
    a.hands().then(2, left=dict(at=a.LEFT))


r_ready.done = lambda: a.hands().done() and a.vv().STATE.get("doc") == App.ActiveDocument.Name
r_ready.done_what = "the design in front in VR"


def r1_enter():
    home.laser_click(home.menu().spot(("workspace", "render")))


r1_enter.done = lambda: a.hands().done() and workspace() == "render"
r1_enter.done_what = "≡ > Render: the workspace on"


def r1_tools():
    tools = qj.palette_state().get("tools") or []
    h.check("R1 Y shows RENDER's tools", {"Scene Settings", "In-canvas Render", "Render"} <= set(tools), tools)


def r2_change():
    bl.type_into(field("brightness"), "150\t")


r2_change.ready = va.dialog_ready("ScenePanel")
r2_change.ready_what = "Scene Settings' dialog on a VR panel"


def ok(name, done, what):
    return va.ok_step(name, done, what)


r2_ok = ok("r2_ok", lambda: render().scene_settings(App.ActiveDocument)["brightness"] == 150.0,
           "OK: the design has the new brightness")


def r3_fill():
    bl.choose(field("size"), "Custom")
    if field("lock").isChecked():
        field("lock").click()
    bl.type_into(field("width"), "320\t")
    bl.type_into(field("height"), "240\t")
    bl.choose(field("quality"), "Draft")
    bl.type_into(field("path"), R["path"])


r3_fill.ready = va.dialog_ready("RenderPanel")
r3_fill.ready_what = "Render's dialog on a VR panel"


def r3_ok():
    va.click_dialog(qj.ok_button())


def picture():
    for widget in h.top_widgets():
        if widget.objectName() == "Fission180RenderPicture" and widget.isVisible():
            return widget
    return None


r3_ok.done = lambda: a.hands().done() and picture() is not None and va.panel_of(picture()) is not None \
    and va.panel_of(picture()).digest is not None
r3_ok.done_what = "the finished picture's window on a VR panel"
r3_ok.timeout_s = 400


def r3_seen():
    h.check("R3 the picture is made", os.path.isfile(R["path"]) and os.path.getsize(R["path"]) > 1000)
    va.panel_of(picture()).picture().save(os.path.join(h.OUT_DIR, "vr-render-picture.png"))
    picture().close()


r3_seen.done = lambda: picture() is None
r3_seen.done_what = "the picture's window closed"


AIM = (20.0, 12.0, 10.0)  # a point on the block's top


def lamps():
    return render().scene_settings(App.ActiveDocument)["lamps"]


def r3_add():
    va.click_dialog(field("add_box"))


r3_add.ready = va.dialog_ready("LampsPanel")
r3_add.ready_what = "Lamps' dialog on a VR panel"
r3_add.done = lambda: a.hands().done() and len(panels().current_panel().lamps) == 1
r3_add.done_what = "a soft box in the dialog"


def _aimed():
    made = panels().current_panel().current()
    return made is not None and max(abs(x - y) for x, y in zip(made["at"], AIM)) < 1.0


def r3_aim():
    h.check("R3b the lamp is not aimed at that point yet", not _aimed(), panels().current_panel().current())
    world = a.ctx().world
    aimed = qj._right_ray(world.to_room((AIM[0] - 10.0, AIM[1] - 60.0, AIM[2] + 160.0)), world.to_room(AIM))
    a.hands().then(4, right=aimed).then(3, right={"trigger": 1.0}).then(3, right={"trigger": 0.0})


r3_aim.done = lambda: a.hands().done() and _aimed()
r3_aim.done_what = "the laser on the block aims the lamp"
r3_lamp_ok = ok("r3_lamp_ok", lambda: [lamp["name"] for lamp in lamps()] == ["Soft Box"], "OK: the design has its lamp")


def cancel_button():
    box = qj.ok_button().parentWidget()
    return [b for b in box.findChildren(QtWidgets.QAbstractButton) if b.text().replace("&", "") == "Cancel"][0]


def r3_turntable():
    va.click_dialog(cancel_button())


r3_turntable.ready = va.dialog_ready("TurntablePanel")
r3_turntable.ready_what = "Turntable's dialog on a VR panel"
r3_turntable.done = lambda: a.hands().done() and qj.task_panel() is None
r3_turntable.done_what = "Cancel closes it"


def _canvas():
    from fission180 import render_canvas

    return render_canvas.canvas(App.ActiveDocument)


def r4_said():
    from fission180 import render_ui

    h.check("R4 In-canvas Render says that its picture is in the window", render_ui.HEADSET_CANVAS in R["told"], R["told"][-3:])


def r5_leave():
    home.laser_click(home.menu().spot(("workspace", "design")))


r5_leave.done = lambda: a.hands().done() and workspace() == "design" and _canvas() is None
r5_leave.done_what = "≡ > Design"


def r5_stop():
    from fission180 import commands

    commands.tell = R["tell"]
    Gui.runCommand("Fission180_VR")


r5_stop.done = lambda: not a.vv().running()
r5_stop.done_what = "VR ended"

NEEDS = [r2_change, r2_ok] + qj.palette_tool("Render", TAB) + [r3_fill, r3_ok, r3_seen] \
    + va.in_list(TAB, "SETUP", "Lamps") + [r3_add, r3_aim, r3_lamp_ok] \
    + va.in_list(TAB, "RENDER", "Turntable") + [r3_turntable] \
    + qj.palette_tool("In-canvas Render", TAB, lambda: _canvas() is not None, "the picture in the window's 3D view") + [r4_said]


def r_without():
    h.note("vrrender", "no renderer here: R2 to R4 skipped (%s)" % render().problem())


STEPS = [r_design, va.w_vr, r_ready, va.w1_menu, r1_enter, qj.open_y(TAB, "render"), r1_tools]
if render().problem() is None:
    STEPS += [qj.choose("Scene Settings")] + NEEDS
else:
    STEPS += [r_without]
h.run("vr_render", STEPS + [va.w11_menu, r5_leave, r5_stop], paced_by="state")
