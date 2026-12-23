# SPDX-License-Identifier: LGPL-2.1-or-later
"""The electronics thin path in the window: the lamp of ecad_lamp.py (connector, resistor, LED) in the real editors.

S  Its schematic opens; the drawing, its nets and the ribbon are there.
P  Ctrl+2: the routed board.
D  The 3D PCB beside the design's bodies; a part moved in 2D has moved in 3D; Undo takes both back.
F  The pictures of all three are kept for a person to look at."""

import FreeCAD as App
from PySide import QtCore

from Fission180Tests import ecad_lamp
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws

keep = {}


def ui():
    from fission180 import electronics_ui

    return electronics_ui


def front(kind):
    return lambda: ui().editor_in_front() == kind


def start():
    from fission180 import electronics

    doc = App.newDocument("LampHolder")
    doc.UndoMode = 1
    st.block(doc, "Foot", (60, 60, 5), (0, 0, 0))
    doc.recompute()
    keep["obj"] = electronics.create(doc, "Lamp", design=ecad_lamp.lamp())
    ui().open_editor("elec_schematic", keep["obj"])


start.done = front("elec_schematic")
start.done_what = "the Schematic in front"


def schematic():
    h.expect_no_errors("the schematic")
    h.shot("lamp schematic")
    h.keyboard("2", QtCore.Qt.ControlModifier)


schematic.done = front("elec_pcb")
schematic.done_what = "Ctrl+2: the 2D PCB"


def pcb():
    h.expect_no_errors("the board")
    h.shot("lamp pcb")
    ui().show_board3d(keep["obj"])


def in_3d():
    from fission180 import electronics_board3d as b3d

    return ws.state()["button"] == "ELECTRONICS" and ui().editor_in_front() is None and b3d.component(keep["obj"]) is not None


pcb.done = in_3d
pcb.done_what = "the 3D board"


def board3d():
    from fission180 import electronics
    from fission180 import electronics_board3d as b3d
    from fission180.ecad import board_ops

    obj = keep["obj"]
    b3d.component(obj).Placement.Base = App.Vector(15, 20, 15)
    h.fit()
    uid = next(fp.uid for fp in electronics.read(obj).board.footprints if fp.reference == "J1")
    before = b3d.part_of(obj, uid).Placement.Base
    with electronics.edit(obj, "Move J1") as design:
        fp = next(fp for fp in design.board.footprints if fp.uid == uid)
        board_ops.move_to(design, uid, fp.x, fp.y - 3_000_000, fp.angle)
    moved = b3d.part_of(obj, uid).Placement.Base - before
    h.check("moved in 2D, moved in 3D", abs(moved.y - 3) < 1e-6 and abs(moved.x) < 1e-6, moved)
    App.ActiveDocument.undo()
    h.check("Undo takes both back", (b3d.part_of(obj, uid).Placement.Base - before).Length < 1e-6)


def picture():
    h.expect_no_errors("the 3D board")
    h.shot("lamp 3d")


h.run("electronics_lamp", [start, schematic, pcb, board3d, picture], paced_by="state")
