# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D board in the window (electronics_board3d.py): 3D PCB makes the component, its colours are on, the 2D board and it
follow each other, Undo takes both back."""

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws
from Fission180Tests.headless import elec_board3d_check as bc

MM = 1_000_000
keep = {}


def tab(name):
    """The ribbon's electronics tab shown is `name` ("" for the Design workspace)."""
    return lambda: [t for t in ws.state()["tabs"] if t.startswith("elec_")] == ([name] if name else [])


def b3d():
    from fission180 import electronics_board3d

    return electronics_board3d


def design():
    doc = App.newDocument("Lamp")
    keep["obj"] = bc.thin(doc)


design.done = tab("")
design.done_what = "a design with a finished board"


def make():
    ws.run_command("3D PCB")


make.done = lambda: tab("elec_pcb3d")() and b3d().component(keep["obj"]) is not None
make.done_what = "the 3D board and the 3D PCB tab"


def colors(body):
    return {tuple(round(c, 2) for c in m.DiffuseColor[:3]) for m in body.Tip.ViewObject.ShapeAppearance}


def seen():
    board = b3d().component(keep["obj"])
    body = bc.board_body(keep["obj"])
    h.check("one undo step", App.ActiveDocument.UndoNames == ["3D PCB"], App.ActiveDocument.UndoNames)
    h.check("the board is green, its plated holes gold", len(colors(body)) == 3 and any(g > 2 * r for r, g, b in colors(body)), colors(body))
    h.check("the header has its own colours", len(colors(bc.part(keep["obj"], "J1").Group[0])) >= 2)
    h.check("in the browser", "Lamp PCB" in st.browser_labels(), st.browser_labels())
    h.check("the parts are rows below it", board is not None and len(b3d().parts_in(board)) == 3)
    h.expect_no_errors("3D PCB")
    h.fit()
    h.shot("board3d")
    from fission180 import electronics

    with electronics.edit(keep["obj"], "Move R1") as d:
        from fission180.ecad import board_ops

        board_ops.move(d, [bc.uid(keep["obj"], "R1")], 5 * MM, 0)


seen.done = lambda: bc.close(bc.part(keep["obj"], "R1").Placement.Base.x, 25)
seen.done_what = "the resistor follows the 2D board"


def undo():
    h.expect_no_errors("the edit")
    App.ActiveDocument.undo()


undo.done = lambda: bc.close(bc.part(keep["obj"], "R1").Placement.Base.x, 20)
undo.done_what = "Undo brings it back"


def end():
    h.expect_no_errors("Undo")


end.done = lambda: True
end.done_what = "the end"

steps = [design, make, seen, undo, end]

h.run("electronics_board3d", steps, paced_by="state")
