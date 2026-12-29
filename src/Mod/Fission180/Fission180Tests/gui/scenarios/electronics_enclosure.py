# SPDX-License-Identifier: LGPL-2.1-or-later
"""Dialogs of the 3D PCB tab in the window: Create Associative PCB from a sketch, Break Link, a board from a flat face, PCB
Hole, and Create Enclosure from Board, whose box follows a connector."""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as sm
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import workspaces_steps as ws
from Fission180Tests.headless import elec_board3d_check as bc
from Fission180Tests.headless import elec_enclosure_check as ec

MM = 1_000_000
keep = {}


def dialog():
    from fission180 import taskui

    return taskui.current()


def accept():
    from fission180 import taskui

    taskui.press_dialog_button("accept")


def closed():
    return dialog() is None


def lib(name):
    return __import__("fission180.%s" % name, fromlist=["COMMANDS"])


def design():
    return lib("electronics").designs(App.ActiveDocument)


def sketched():
    import Part

    doc = App.newDocument("FromSketch")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    spots = [App.Vector(x, y, 0) for x, y in ((0, 0), (40, 0), (40, 25), (0, 25))]
    sketch.addGeometry([Part.LineSegment(a, b) for a, b in zip(spots, spots[1:] + spots[:1])], False)
    solid = doc.addObject("Part::Box", "Block")
    solid.Length, solid.Width, solid.Height = 60, 35, 5
    solid.Placement.Base = App.Vector(100, 0, 0)
    doc.recompute()
    keep["sketch"] = sketch
    ws.run_command("Create Associative PCB")


sketched.done = lambda: dialog() is not None and dialog().outline.count() == 1
sketched.done_what = "Create PCB offers the sketch"


def make():
    h.shot("create_pcb")
    accept()


make.done = lambda: closed() and design() and lib("electronics_board3d").component(design()[0]) is not None
make.done_what = "a board from the sketch"


def size(obj):
    box = bc.box(bc.board_body(obj).Shape)
    return (round(box.XLength, 3), round(box.YLength, 3), round(box.ZLength, 3))


def linked():
    h.check("the board is the sketch's", size(design()[0]) == (40, 25, 1.6), size(design()[0]))
    doc = App.ActiveDocument
    h.check("it follows the sketch", lib("electronics_sketch").linked(design()[0]) is keep["sketch"])
    h.expect_no_errors("Create Associative PCB")
    doc.undo()
    h.check("one undo step takes the board away", not design(), doc.UndoNames)
    doc.redo()
    ws.run_command("Link to 2D PCB")


linked.done = lambda: dialog() is not None and hasattr(dialog(), "unlink")
linked.done_what = "Link to 2D PCB offers to break the link"


def broken():
    dialog().unlink.click()


broken.done = lambda: closed() and lib("electronics_sketch").linked(design()[0]) is None
broken.done_what = "Break Link"


def face():
    import FreeCADGui as Gui

    h.expect_no_errors("Break Link")
    App.setActiveDocument(App.ActiveDocument.Name)
    keep["had"] = len(design())
    block = App.ActiveDocument.getObject("Block")
    top = next("Face%d" % (n + 1) for n, one in enumerate(block.Shape.Faces) if one.CenterOfMass.z == 5)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, "Block", top)
    ws.run_command("Create Independent PCB")


face.done = lambda: dialog() is not None and "Block" in dialog().outline.currentText()
face.done_what = "Create PCB has the picked face"


def face_ok():
    accept()


face_ok.done = lambda: closed() and len(design()) == keep["had"] + 1
face_ok.done_what = "a second board, from the face"


def face_seen():
    h.check("as big as the face", size(design()[-1])[:2] == (60, 35), size(design()[-1]))
    h.expect_no_errors("a board from a face")
    h.shot("from_face")
    keep["obj"] = ec.scene("Boxed")[1]
    ws.run_command("3D PCB")


face_seen.done = lambda: ws.state()["tabs"] and "elec_pcb3d" in ws.state()["tabs"] and App.ActiveDocument.Name == keep["obj"].Document.Name
face_seen.done_what = "the 3D PCB tab of another design"


def hole():
    keep["steps"] = len(App.ActiveDocument.UndoNames)
    ws.run_command("PCB Hole")


hole.done = lambda: dialog() is not None and bool(getattr(dialog(), "uid", ""))
hole.done_what = "PCB Hole shows a hole in the middle"


def hole_at():
    sm.type_value(dialog().x.widget, "33")


def hole_there():
    p = App.Vector(33, 15, 0.8)
    return not bc.board_body(keep["obj"]).Shape.isInside(p, 1e-6, True)


hole_at.done = hole_there
hole_at.done_what = "the hole at the typed place"


def hole_ok():
    accept()


hole_ok.done = closed
hole_ok.done_what = "OK"


def box():
    h.check("one undo step for the hole", len(App.ActiveDocument.UndoNames) == keep["steps"] + 1, App.ActiveDocument.UndoNames)
    h.expect_no_errors("PCB Hole")
    App.ActiveDocument.undo()
    ws.run_command("Create Enclosure from Board")


box.done = lambda: dialog() is not None and getattr(dialog(), "part", None) is not None
box.done_what = "the enclosure is there with its dialog"


def box_wall():
    panel = dialog()
    h.fit()
    h.shot("enclosure_dialog")
    h.check("the connector at the edge is checked", [panel.holes.item(n).text() for n in range(panel.holes.count())] == ["J1"] and all(panel.chosen().values()), panel.chosen())
    sm.type_value(panel.fields["Wall"].widget, "3")


def reach():
    return ec.box(ec.halves(dialog().part)[0])[0] if dialog() else None


box_wall.done = lambda: reach() == -4
box_wall.done_what = "thicker walls while the dialog is open"


def box_ok():
    accept()


box_ok.done = closed
box_ok.done_what = "OK"


def box_seen():
    import FreeCADGui as Gui

    part = lib("electronics_enclosure").enclosures(keep["obj"])[0]
    keep["case"] = part
    h.check("one undo step", App.ActiveDocument.UndoNames[0] == "Create Enclosure", App.ActiveDocument.UndoNames)
    # (the lip goes into the recess, the middle of the wall: of the new wall. It was that of the old one, 2026-12-29)
    lip = next(one for one in App.ActiveDocument.Objects if one.Label == "Lip" and "AddSubShape" in one.PropertiesList)
    h.check("the lid's lip fits the thicker wall", abs(lip.AddSubShape.BoundBox.XMin + 2.35) < 1e-6, lip.AddSubShape.BoundBox)
    h.expect_no_errors("Create Enclosure")
    Gui.Selection.clearSelection()
    h.fit()
    h.shot("enclosure")
    lid = App.ActiveDocument.getObject(lib("electronics_enclosure")._load(part)["lid"])
    lid.ViewObject.Visibility = False
    electronics, board_ops = lib("electronics"), lib("ecad.board_ops")
    with electronics.edit(keep["obj"], "Move J1") as d:
        fp = board_ops.footprint(d, "J1")
        board_ops.move_to(d, fp.uid, fp.x, 12 * MM)


def followed():
    base = ec.halves(keep["case"])[0]
    return not ec.inside(base, -2, 23, 3) and ec.inside(base, -2, 10, 3)


box_seen.done = followed
box_seen.done_what = "the cut-out follows the connector"


def cancel():
    h.expect_no_errors("the connector moved")
    h.shot("followed")
    ws.run_command("Create Enclosure from Board")


cancel.done = lambda: dialog() is not None and len(lib("electronics_enclosure").enclosures(keep["obj"])) == 2
cancel.done_what = "a second enclosure"


def cancelled():
    from fission180 import taskui

    taskui.press_dialog_button("reject")


cancelled.done = lambda: closed() and len(lib("electronics_enclosure").enclosures(keep["obj"])) == 1
cancelled.done_what = "Cancel takes the second one away"


def progress():
    from PySide import QtWidgets

    return next((one for one in QtWidgets.QApplication.topLevelWidgets() if one.objectName() == "Fission180Progress" and one.isVisible()), None)


def endless(module, name, calls):
    """The work never ends in the `calls`-th call of module.name: only Cancel in its window ends it."""
    from PySide import QtWidgets

    b3d = lib("electronics_board3d")
    keep["real"], keep["left"], b3d.AFTER_MS = (module, name, getattr(module, name)), calls, 0
    keep["was"] = [one.Volume for one in ec.halves(keep["case"])], list(App.ActiveDocument.UndoNames), len(App.ActiveDocument.Objects)

    def slow(*args, **options):
        keep["left"] -= 1
        while keep["left"] <= 0:
            b3d._tick(0.5, 1)
        return keep["real"][2](*args, **options)

    def stop():
        h.shot("progress_%s" % name.strip("_"))
        next(one for one in progress().findChildren(QtWidgets.QPushButton) if one.text() == "Cancel").click()

    setattr(module, name, slow)
    h.when(lambda: keep["left"] <= 0 and progress() is not None, stop, "the window with Cancel")


def as_before(what):
    module, name, real = keep["real"]
    setattr(module, name, real)
    lib("electronics_board3d").AFTER_MS = 2000
    now = [one.Volume for one in ec.halves(keep["case"])], list(App.ActiveDocument.UndoNames), len(App.ActiveDocument.Objects)
    same = all(abs(a - b) < 1e-3 for a, b in zip(now[0], keep["was"][0]))
    h.check("%s stopped: nothing left behind" % what, same and now[1:] == keep["was"][1:], (now, keep["was"]))
    h.expect_no_errors("%s stopped" % what)


def stop_new():
    h.expect_no_errors("Cancel")
    endless(lib("extrude"), "make", 5)
    ws.run_command("Create Enclosure from Board")


def stopped():
    return keep["left"] <= 0 and progress() is None and closed() and not lib("electronics_board3d")._PROGRESS


stop_new.done = stopped
stop_new.done_what = "Create Enclosure stopped half way"


def stop_follow():
    as_before("a new enclosure")
    electronics, board_ops = lib("electronics"), lib("ecad.board_ops")
    endless(lib("electronics_enclosure"), "_save", 1)
    try:
        with electronics.edit(keep["obj"], "Move J1") as d:
            fp = board_ops.footprint(d, "J1")
            keep["y"] = fp.y
            board_ops.move_to(d, fp.uid, fp.x, 16 * MM)
        h.check("a stopped follow stops the board's change", False)
    except electronics.ElectronicsError as exc:
        h.check("a stopped follow stops the board's change", "Nothing was changed" in str(exc), exc)


stop_follow.done = stopped
stop_follow.done_what = "the box that follows a moved connector stopped"


def edit_box():
    import FreeCADGui as Gui

    as_before("a moved connector")
    y = lib("ecad.board_ops").footprint(lib("electronics").read(keep["obj"]), "J1").y
    h.check("the connector is where it was", y == keep["y"], (y, keep["y"]))
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(keep["case"])
    ws.run_command("Create Enclosure from Board")


edit_box.done = lambda: dialog() is not None and getattr(dialog(), "part", None) is keep["case"]
edit_box.done_what = "the dialog of the box that is there"


def stop_edit():
    endless(lib("electronics_enclosure"), "_save", 1)
    keep["was"] = keep["was"][0], list(App.ActiveDocument.UndoNames), len(App.ActiveDocument.Objects)
    # (not typed: the typing helper goes on with the field while the dialog that Cancel closes takes it away)
    dialog().fields["Wall"].widget.setProperty("rawValue", 5.0)


stop_edit.done = stopped
stop_edit.done_what = "a thicker wall stopped: the dialog closes"


def paste_both():
    """The board and its box picked, Ctrl+C, Paste New: the pasted box follows the pasted board."""
    as_before("a thicker wall")
    h.check("the wall is what it was", ec.value(keep["case"], "Wall") == 3, ec.value(keep["case"], "Wall"))
    clipboard = lib("clipboard_ui")
    clipboard.copy([keep["case"], lib("electronics_board3d").component(keep["obj"])])
    clipboard.paste(new=True)


paste_both.done = lambda: getattr(dialog(), "pasted", None) is not None
paste_both.done_what = "Move opens on what was pasted"


def pasted():
    h.shot("pasted")
    accept()


pasted.done = closed
pasted.done_what = "the pasted board and box stay"


def end():
    electronics, board_ops, case = lib("electronics"), lib("ecad.board_ops"), lib("electronics_enclosure")
    old, new = keep["obj"], design()[-1]
    boxes = case.enclosures(new)
    if not h.check("the pasted board has a circuit and a box of its own", new is not old and len(boxes) == 1 and boxes != [keep["case"]], [b.Label for b in boxes]):
        return
    h.check("with its wall", ec.value(boxes[0], "Wall") == 3, ec.value(boxes[0], "Wall"))
    was, first = ec.halves(boxes[0])[0].Volume, ec.halves(keep["case"])[0].Volume
    with electronics.edit(new, "Move J1") as d:
        fp = board_ops.footprint(d, "J1")
        board_ops.move_to(d, fp.uid, fp.x, fp.y - 8 * MM)
        d.board.thickness += 400_000
    h.check("it follows its own board", ec.value(boxes[0], "Board") == 2.0 and abs(ec.halves(boxes[0])[0].Volume - was) > 1, ec.value(boxes[0], "Board"))
    h.check("the first box does not", abs(ec.halves(keep["case"])[0].Volume - first) < 1e-3)
    h.shot("pasted_follows")
    h.expect_no_errors("the pasted box")


end.done = lambda: True
end.done_what = "the end"

steps = [sketched, make, linked, broken, face, face_ok, face_seen, hole, hole_at, hole_ok, box, box_wall, box_ok, box_seen, cancel, cancelled, stop_new, stop_follow, edit_box, stop_edit, paste_both, pasted, end]

h.run("electronics_enclosure", steps, paced_by="state")
