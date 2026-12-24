# SPDX-License-Identifier: LGPL-2.1-or-later
"""The electronics thin_path in real FreeCAD without a window: the lamp of ecad_lamp.py from its schematic to a routed board,
to the 3D board among the design's other components, both ways, undone, saved, opened again, and its fabrication files.
Run by Fission180Tests/unit/test_electronics_freecad.py. Prints "[Fission 180] electronics thin_path ok|BAD <what>" and "... done <n>"."""

import os
import pathlib
import sys
import tempfile
import zipfile

import FreeCAD as App

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import ecad_lamp  # noqa: E402

from fission180 import bodies, components, electronics  # noqa: E402
from fission180 import electronics_board3d as b3d  # noqa: E402
from fission180.ecad import board_ops, drc, fab  # noqa: E402
from fission180.ecad.units import MM  # noqa: E402

_count = [0]


def say(ok, what, detail=""):
    _count[0] += 1
    print("[Fission 180] electronics thin_path %s %s%s" % ("ok" if ok else "BAD", what, " (%s)" % (detail,) if not ok else ""), flush=True)


def box_of(part):
    body = part if part.TypeId == "PartDesign::Body" else part.Group[0]
    return bodies.global_shape(body).optimalBoundingBox(False, False)


def part(obj, reference):
    design = electronics.read(obj)
    return b3d.part_of(obj, next(fp.uid for fp in design.board.footprints if fp.reference == reference))


def near(vector, x, y, z):
    return (vector - App.Vector(x, y, z)).Length < 1e-6


def check():
    doc = App.newDocument("Lamp")
    doc.UndoMode = 1
    obj = electronics.create(doc, "Lamp")
    with electronics.edit(obj, "Draw") as design:
        drawn = ecad_lamp.schematic()
        design.schematic, design.library = drawn.schematic, drawn.library
    with electronics.edit(obj, "Place and Route") as design:
        ecad_lamp.board(design)
    say(not [one for one in drc.check(electronics.read(obj)) if one.severity == "error"], "the board keeps the rules")

    report = b3d.update(obj)
    board = b3d.component(obj)
    size = box_of(next(one for one in board.Group if one.TypeId == "PartDesign::Body"))
    say(report.made == 3 and abs(size.XLength - 30) < 1e-6 and abs(size.YLength - 20) < 1e-6 and abs(size.ZLength - 1.6) < 1e-6, "a 30 x 20 x 1.6 mm board with three parts", (report.made, size))

    # among other components: it stands on a base, and stays where it is put
    base = components.new_component(doc, "Base")
    board.Placement = App.Placement(App.Vector(10, 0, 25), App.Rotation(App.Vector(0, 0, 1), 90))
    doc.recompute()
    say(base in doc.Objects and near(board.Placement.Base, 10, 0, 25), "the board as a component beside another")
    before = part(obj, "J1").Placement.Base

    with electronics.edit(obj, "Move J1") as design:
        fp = next(fp for fp in design.board.footprints if fp.reference == "J1")
        board_ops.move_to(design, fp.uid, 5 * MM, 7 * MM, fp.angle)
    after = part(obj, "J1").Placement.Base
    say(near(after - before, 0, 3, 0) and near(board.Placement.Base, 10, 0, 25), "the connector moved in 2D has moved in 3D, the board has not", (before, after))
    with electronics.edit(obj, "Outline") as design:
        board_ops.set_outline(design, board_ops.rectangle(0, 0, 40 * MM, 20 * MM, 2 * MM))
    size = box_of(next(one for one in board.Group if one.TypeId == "PartDesign::Body"))
    say(abs(size.YLength - 40) < 1e-6 and abs(size.XLength - 20) < 1e-6, "a longer outline is a longer board in 3D", size)
    doc.undo()
    doc.undo()
    say(near(part(obj, "J1").Placement.Base, *before) and electronics.read(obj).board.footprints, "undone in 2D and 3D together", part(obj, "J1").Placement.Base)

    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "lamp.FCStd")
    kept = electronics.read(obj).to_dict()
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    obj = electronics.designs(doc)[0]
    say(electronics.read(obj).to_dict() == kept, "the same design after saving and opening")
    say(b3d.component(obj) is not None and near(part(obj, "J1").Placement.Base, *before) and near(b3d.component(obj).Placement.Base, 10, 0, 25), "the 3D board is back where it was")
    with electronics.edit(obj, "Move R1") as design:
        fp = next(fp for fp in design.board.footprints if fp.reference == "R1")
        board_ops.move_to(design, fp.uid, 15 * MM, 6 * MM, 0)
    say(part(obj, "R1") is not None and abs(part(obj, "R1").Placement.Base.x - 15) < 1e-6, "still linked after opening", part(obj, "R1").Placement.Base)
    doc.undo()

    made = fab.write_all(electronics.read(obj), os.path.join(folder, "fabrication"))
    names = zipfile.ZipFile(os.path.join(folder, "fabrication", os.path.basename(str(made.zip)))).namelist() if made.zip else []
    say(any(name.endswith(".gtl") for name in names) and any(name.endswith(".drl") for name in names), "Gerber and drill files in one archive", (made, names))
    App.closeDocument(doc.Name)


def main():
    try:
        check()
    except Exception as problem:
        import traceback

        traceback.print_exc()
        say(False, "ran to its end", repr(problem))
    print("[Fission 180] electronics thin_path done %d" % _count[0], flush=True)
