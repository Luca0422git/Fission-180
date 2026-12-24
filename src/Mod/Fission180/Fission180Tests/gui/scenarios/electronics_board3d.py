# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D board in the window (electronics_board3d.py): 3D PCB makes the component, its colours are on, the 2D board and it
follow each other, Undo takes both back."""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as sm
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws
from Fission180Tests.headless import elec_board3d_check as bc

MM = 1_000_000
keep = {}


def tab(name):
    """The ribbon's electronics tab shown is `name` ("" for the Design workspace)."""
    return lambda: [t for t in ws.state()["tabs"] if t.startswith("elec_")] == ([name] if name else [])


def dialog():
    from fission180 import taskui

    return taskui.current()


def b3d():
    from fission180 import electronics_board3d

    return electronics_board3d


def design():
    doc = App.newDocument("Lamp")
    keep["obj"] = bc.thin(doc)
    from fission180 import electronics
    from fission180.ecad import board_ops, model, pour

    with electronics.edit(keep["obj"], "Route") as d:
        d.board.tracks.append(model.Track(120 * MM, 109 * MM, 130 * MM, 105 * MM, 400_000, "F.Cu", net="A", uid="t1"))
        d.board.tracks.append(model.Track(130 * MM, 105 * MM, 140 * MM, 105 * MM, 400_000, "F.Cu", net="A", uid="t2"))
        board_ops.add_zone(d, [(112 * MM, 114 * MM), (142 * MM, 114 * MM), (142 * MM, 128 * MM), (112 * MM, 128 * MM)], ["F.Cu"], "")
        pour.fill(d)
    doc.clearUndos()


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


def pick(name):
    import FreeCADGui as Gui

    Gui.Selection.clearSelection()
    part = bc.part(keep["obj"], name)
    Gui.Selection.addSelection(App.ActiveDocument.Name, b3d().component(keep["obj"]).Name, "%s.%s." % (part.Name, part.Group[0].Name))


def flip():
    h.expect_no_errors("Undo")
    pick("D1")
    ws.run_command("Flip Component")


flip.done = lambda: bc.part(keep["obj"], "D1").Placement.Base.z == 0
flip.done_what = "Flip: the LED is on the back"


def move():
    h.check("one step", App.ActiveDocument.UndoNames[0] == "Flip 3D PCB Component", App.ActiveDocument.UndoNames)
    App.ActiveDocument.undo()
    pick("D1")
    ws.run_command("Move Component")


move.done = lambda: dialog() is not None
move.done_what = "Move opens with the LED picked"


def moved():
    panel = dialog()
    h.check("Move has the part", [p.Label for p in panel._moving()] == ["D1"], [p.Label for p in panel._moving()])
    sm.type_value(panel.distance_fields[0].widget, "7")


moved.done = lambda: bc.close(bc.part(keep["obj"], "D1").Placement.Base.x, 37)
moved.done_what = "the preview moves it 7 mm"


def ok():
    from fission180 import taskui

    taskui.press_dialog_button("accept")


ok.done = lambda: dialog() is None
ok.done_what = "OK"


def moved_seen():
    fp = lambda: __import__("fission180.electronics", fromlist=["read"]).read(keep["obj"])  # noqa: E731
    from fission180.ecad import board_ops

    h.check("its footprint went along", board_ops.footprint(fp(), "D1").x == 137 * MM, board_ops.footprint(fp(), "D1").x)
    h.expect_no_errors("Move")
    look = __import__("fission180.electronics_board3d_look", fromlist=["refresh"])
    h.check("the print on the board is up to date", look.hung(keep["obj"]) and not look.refresh(keep["obj"]))
    h.shot("moved")
    ws.run_command("Push to 3D PCB with Options")


moved_seen.done = lambda: dialog() is not None
moved_seen.done_what = "Push to 3D PCB with Options shows the board and opens its settings"


def settings():
    from fission180 import taskui

    h.shot("settings")
    taskui.current().copper.setChecked(True)
    taskui.press_dialog_button("accept")


settings.done = lambda: dialog() is None and any(one.Label == "Copper" for one in b3d().component(keep["obj"]).Group)
settings.done_what = "the copper as a body"


def spot():
    """The middle of the header's plastic, seen from above."""
    box = bc.box(bc.shape_of(bc.part(keep["obj"], "J1")))
    return App.Vector(box.Center.x, box.Center.y, box.ZMax)


def drag():
    from PySide import QtWidgets

    h.expect_no_errors("the settings")
    h.shot("copper")
    h.view().viewTop()
    h.view().fitAll()
    QtWidgets.QApplication.processEvents()
    keep["steps"], keep["at"] = App.ActiveDocument.UndoCount, spot()
    h.drag(h.screen_point(spot()), h.screen_point(spot() + App.Vector(10, 0, 0)), steps=12)


drag.done = lambda: abs(spot().x - keep["at"].x - 10) < 0.5 and App.ActiveDocument.UndoCount == keep["steps"] + 1
drag.done_what = "the header dragged 10 mm in the 3D view, one undo step"


def end():
    from fission180 import electronics
    from fission180.ecad import board_ops

    fp = board_ops.footprint(electronics.read(keep["obj"]), "J1")
    h.check("its footprint went along", abs(fp.x / MM - 116) < 0.5 and abs(fp.y / MM - 115) < 0.5, (fp.x, fp.y))
    h.expect_no_errors("the drag")
    h.shot("dragged")


end.done = lambda: True
end.done_what = "the end"

steps = [design, make, seen, undo, flip, move, moved, ok, moved_seen, settings, drag, end]

h.run("electronics_board3d", steps, paced_by="state")
