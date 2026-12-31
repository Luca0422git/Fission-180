# SPDX-License-Identifier: LGPL-2.1-or-later
"""The MANUFACTURE workspace in the headset (Luca, 2026-12-31: "Im afraid of the same thing with manufacture. if those can
be done, id like that"): steps run in quest_mode_gui.py, everything with the pretend controllers' laser and buttons; on
their own, in about a minute:

    FISSION180_QUEST_ONLY=manufacture tools/fission180/android/quest_mode_check.sh

QC1 ≡ > Manufacture: the workspace is on, Y's palette has the MILLING tab's tools.
QC2 Y > New Setup, OK: a setup; its see-through stock stands round the part, in the room.
QC3 Y > Face, its tool picked in the Tool Library with the laser, OK: the toolpath is made outside the headset's pictures (they go on while it is) and drawn over the part.
    2D Pocket the same, the pocket's floor taken with the laser.
QC4 Y > Simulate: the player is on a panel; To End: the stock is cut, the tool where the program ends; Close: the
    see-through stock again.
QC5 Y > Post Process: its dialog in VR, without "Open NC file in editor" (there is none); Post: the machine's file.
QC6 ≡ > Design: nothing of it is drawn any more; the setup is kept.
"""

import os
import re

import FreeCAD as App
from PySide import QtWidgets

from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import quest_hunt_steps as qh
from Fission180Tests.gui import quest_journey_steps as qj
from Fission180Tests.gui import quest_pages_steps as qp

C = {}


def in_the_room():
    """MANUFACTURE's drawing is part of the scene VR shows."""
    from pivy import coin

    from fission180 import manufacture_view

    root = manufacture_view.STATE["root"]
    if root is None:
        return False
    search = coin.SoSearchAction()
    search.setNode(root)
    search.apply(qj.ctx().room.root)
    return search.getPath() is not None


def counts():
    return cam.view_counts()


def shot(name, on=None):
    """(FISSION180_VR_SHOTS=folder: a picture with the plate close up, or of a panel straight ahead.)"""
    from fission180 import vr_math as m

    if on is not None:
        from fission180 import vr_panels

        place, turned = vr_panels.room_pose(qj.mirrored(on), qj.ctx())
        eye = m.add(place, m.qrot(turned, (0.0, 0.0, 0.5)))
        qp.shot(name, at=(eye, turned), fov=70.0)
        return
    look = m.normalized((0.0, -0.75, -0.66))
    plate = qj.ctx().world.to_room((50.0, 30.0, 5.0))
    qp.shot(name, at=(m.sub(plate, m.mul(look, 0.17)), m.axis_angle((1.0, 0.0, 0.0), -0.85)), fov=48.0)


def in_vr(widget):
    return widget is not None and qj.mirrored(widget) is not None


def ok():
    h.wait_for(lambda: qj.ok_button() is not None and in_vr(qj.ok_button()), "the dialog in VR")
    qh.on_widget(qj.ok_button())


# -- QC1 -------------------------------------------------------------------------------------------------
def qc1_design():
    doc = App.newDocument("QuestPlate")
    C["name"] = doc.Name
    cam.plate(doc)


qc1_design.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.Name == C["name"] \
    and qj.vv().STATE.get("doc") == C["name"] and qj.ctx().view is not None
qc1_design.done_what = "the plate shown in VR"


def qc1_enter():
    qh.rest()
    qp.menu(("workspace", "manufacture"))


def _workspace():
    from fission180 import workspace_switch

    return workspace_switch.current()


qc1_enter.done = lambda: qj.hands().done() and _workspace() == "manufacture"
qc1_enter.done_what = "the MANUFACTURE workspace"


# -- QC2 -------------------------------------------------------------------------------------------------
def qc2_setup():
    if qj.open_panel() == "menu":
        qp.menu_closed()
    qh.tool("New Setup")


qc2_setup.done = lambda: cam.panel() is not None and in_vr(qj.ok_button())
qc2_setup.done_what = "New Setup's dialog in VR"


def qc2_ok():
    ok()


qc2_ok.done = lambda: cam.panel() is None and len(cam.setups()) == 1
qc2_ok.done_what = "the setup made"


def qc2_check():
    h.check("QC2 the setup's stock and axes are drawn in the room", counts().get("stock") and in_the_room(), counts())
    shot("manufacture_setup")


# -- QC3 -------------------------------------------------------------------------------------------------
def qc3_face():
    qh.tool("Face")


qc3_face.done = lambda: cam.panel() is not None and in_vr(qj.ok_button())
qc3_face.done_what = "Face's dialog in VR"


def qc3_library():
    qh.on_widget(cam.field("tool_select"))


qc3_library.done = lambda: cam.library() is not None and in_vr(cam.library().table)
qc3_library.done_what = "the Tool Library in VR"


def qc3_tool():
    """A flat end mill of 6 mm from the list, then Select."""
    dialog = cam.library()
    row = next((i for i, one in enumerate(dialog.shown) if one["type"] == "flat" and one["diameter"] == 6), None)
    if not h.check("QC3 the Tool Library lists a 6 mm flat end mill", row is not None, dialog.tool_names()[:20]):
        return
    table = dialog.table
    table.scrollToItem(table.item(row, 1))
    shot("manufacture_tools", on=table)
    qh.on_widget(table.viewport(), table.visualItemRect(table.item(row, 1)).center())
    h.check("QC3 the laser takes the tool's row", table.currentRow() == row, (table.currentRow(), row))
    qh.on_widget(dialog.findChild(QtWidgets.QPushButton, "Fission180CamLibrary_select"))


qc3_tool.done = lambda: cam.library() is None and in_vr(qj.ok_button())
qc3_tool.done_what = "the tool taken, Face's dialog again"


def qc3_face_ok():
    C["frames"] = qj.frames()
    ok()


qc3_face_ok.done = lambda: cam.panel() is None and cam.generated() and cam.state("Face1") == "valid"
qc3_face_ok.done_what = "the toolpath made"


def qc3_face_check():
    from fission180 import manufacture_ui

    h.wait_for(lambda: counts().get("paths"), "the toolpath drawn")
    h.check("QC3 Face's toolpath is drawn in the room", in_the_room() and not manufacture_ui.STATE["last_errors"],
            (counts(), manufacture_ui.STATE["last_errors"]))
    h.check("QC3 the headset's pictures went on while it was made", qj.frames() - C["frames"] > 20,
            qj.frames() - C["frames"])


def qc3_pocket():
    qh.tool("2D Pocket")


qc3_pocket.done = lambda: cam.panel() is not None and in_vr(qj.ok_button())
qc3_pocket.done_what = "2D Pocket's dialog in VR"


def qc3_pocket_pick():
    qh.on_design((30.0, 30.0, 5.0))
    h.wait_for(lambda: "Nothing is selected" not in cam.message(), "the pocket's floor taken")
    shot("manufacture_pocket", on=qj.ok_button())
    ok()


qc3_pocket_pick.done = lambda: cam.panel() is None and cam.generated() and cam.state("2D Pocket1") == "valid"
qc3_pocket_pick.done_what = "the pocket's toolpath made"


def qc3_pocket_check():
    from fission180 import manufacture

    text = manufacture.program(cam.op("2D Pocket1"))
    low = min(float(z) for z in re.findall(r"Z(-?[\d.]+)", text))
    h.check("QC3 the pocket taken with the laser is cut to its floor", low < -4.9, low)
    shot("manufacture_path")


# -- QC4 -------------------------------------------------------------------------------------------------
def qc4_simulate():
    qh.tool("Simulate")


def _player_button(key):
    found = cam.player()
    return found.findChild(QtWidgets.QPushButton, "Fission180CamSim_" + key) if found is not None else None


qc4_simulate.done = lambda: in_vr(_player_button("end")) and counts().get("simulation")
qc4_simulate.done_what = "Simulate's player in VR, its stock in the room"


def qc4_end():
    qh.on_widget(_player_button("end"))


qc4_end.done = lambda: cam.player() is not None and cam.player().playback.done()
qc4_end.done_what = "the whole program cut"


def qc4_check():
    h.check("QC4 the cut stock stands in the room", in_the_room() and counts().get("simulation"), counts())
    text = cam.player().stats.text()
    h.check("QC4 the player says what was cut", "mm" in text, text)
    shot("manufacture_simulate")
    shot("manufacture_player", on=_player_button("end"))
    qh.on_widget(_player_button("close"))


qc4_check.done = lambda: cam.player() is None and counts().get("stock") and not counts().get("simulation")
qc4_check.done_what = "the player closed, the see-through stock again"


# -- QC5 -------------------------------------------------------------------------------------------------
def qc5_post():
    qh.tool("Post Process")


qc5_post.done = lambda: in_vr(cam.post_widget("go"))
qc5_post.done_what = "Post Process in VR"


def qc5_go():
    dialog = cam.post_dialog()
    h.check("QC5 no box to open the file in an editor", not dialog.open_after.isVisible()
            and not dialog.open_after.isChecked(), (dialog.open_after.isVisible(), dialog.open_after.isChecked()))
    dialog.folder.setText(h.OUT_DIR)  # (typing on VR's keyboard has its own steps)
    C["file"] = os.path.join(h.OUT_DIR, dialog.file_name())
    qh.on_widget(cam.post_widget("go"))


qc5_go.done = lambda: os.path.isfile(C["file"]) and "Wrote" in cam.post_dialog().result.text()
qc5_go.done_what = "the machine's file written"


def qc5_check():
    with open(C["file"], encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    h.check("QC5 it is a program with both operations' moves", len([x for x in lines if re.search(r"G0?1\b", x)]) > 20,
            len(lines))
    shot("manufacture_post", on=cam.post_widget("go"))
    qh.on_widget(cam.post_widget("close"))


qc5_check.done = lambda: cam.post_dialog() is None or not cam.post_dialog().isVisible()
qc5_check.done_what = "the dialog closed"


# -- QC6 -------------------------------------------------------------------------------------------------
def qc6_leave():
    qp.menu(("workspace", "design"))


qc6_leave.done = lambda: qj.hands().done() and _workspace() == "design"
qc6_leave.done_what = "back in DESIGN"


def qc6_check():
    if qj.open_panel() == "menu":
        qp.menu_closed()
    h.check("QC6 nothing of MANUFACTURE is drawn in DESIGN", not in_the_room(), counts())
    h.check("QC6 the setup and its operations are kept", len(cam.setups()) == 1 and len(cam.operations()) == 2,
            cam.setups())
    App.closeDocument(C["name"])


qc6_check.done = lambda: C["name"] not in App.listDocuments()
qc6_check.done_what = "the design closed"

STEPS = [qc1_design, qc1_enter, qc2_setup, qc2_ok, qc2_check, qc3_face, qc3_library, qc3_tool, qc3_face_ok, qc3_face_check, qc3_pocket,
         qc3_pocket_pick, qc3_pocket_check, qc4_simulate, qc4_end, qc4_check, qc5_post, qc5_go, qc5_check, qc6_leave,
         qc6_check]
