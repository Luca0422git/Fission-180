# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Library editor's document side in real FreeCAD without a window: a part of one's own through the AI tools (they use the
editor's own steps), its 3D model from a STEP file and from a body, on the 3D board, undone, redone, saved and opened again without
the file, changed and updated where it is placed, written as a KiCad library and read back. Run by
unit/test_electronics_freecad.py. Prints "[Fission 180] electronics library ok|BAD <what>" and "... done <n>"."""

import os
import shutil
import sys
import tempfile
import traceback

import FreeCAD as App
import Part

from Fission180Tests.headless import elec_ai_check
from Fission180Tests.headless.elec_ai_check import same

elec_ai_check.WORDS = WORDS = "[Fission 180] electronics library"
PINS = [
    {"number": "1", "name": "VCC", "kind": "power_in", "side": "top"}, {"number": "2", "name": "OUT", "kind": "output", "side": "right"},
    {"number": "3", "name": "GND", "kind": "power_in", "side": "bottom"},
]


def near(a, b, off=1e-4):
    return abs(a - b) < off


def height(obj, reference):
    """The highest point of a part of the 3D board, above the board, in mm."""
    from fission180 import bodies, electronics
    from fission180 import electronics_board3d as b3d

    design = electronics.read(obj)
    part = b3d.part_of(obj, next(fp.uid for fp in design.board.footprints if fp.reference == reference))
    body = part if part.TypeId == "PartDesign::Body" else part.Group[0]
    return bodies.global_shape(body).optimalBoundingBox(False, False).ZMax - b3d.top_of(design)


def kept(obj):
    return sorted(name for name in obj.PropertiesList if name.startswith("ElecModel_"))


def check(c, folder):
    from fission180 import electronics
    from fission180 import electronics_board3d as b3d
    from fission180.ecad import lib_ops

    c.call("electronics_design", action="new", name="Lamp")
    doc = App.ActiveDocument
    obj = electronics.designs(doc)[0]
    files = "electronics_library_files"
    tool = "electronics_part"

    c.call("electronics_library", action="make", name="REG1", pins=PINS, prefix="U", footprint="SOT-23", source="made up for the check")
    before, steps = same(doc), doc.UndoCount
    step = os.path.join(folder, "block.step")
    Part.makeBox(3, 2, 4, App.Vector(20, 20, 20)).exportStep(step)
    _text, data = c.call(tool, ops=[
        {"do": "set", "part": "REG1", "value": "3V3", "license": "my own", "source": "drawn by hand", "fields": {"MPN": "R-1"}},
        {"do": "model", "part": "REG1", "file": step}, {"do": "model", "part": "REG1", "turn": [0, 0, 90]},
    ])
    one = data["parts"][0]
    c.ok(one["license"] == "my own" and one["can_be_placed"] and one["model"], "the part: %s" % one)
    c.ok(doc.UndoCount == steps + 1 and len(kept(obj)) == 1, "one undo step, one shape in the design: %s" % kept(obj))
    after = same(doc)
    doc.undo()
    c.ok(same(doc) == before and not kept(obj), "undone: %s" % kept(obj))
    doc.redo()
    c.ok(same(doc) == after and len(kept(obj)) == 1 and near(getattr(obj, kept(obj)[0]).Volume, 24), "done again: %s" % kept(obj))
    os.remove(step)

    c.call("electronics_schematic", ops=[{"do": "place", "part": "REG1", "ref": "U1"}, {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330"}])
    c.call("electronics_board", ops=[{"do": "outline", "size": [30, 20]}, {"do": "place", "refs": ["U1"], "at": [10, 10]}, {"do": "place", "refs": ["R1"], "at": [20, 10]}])
    b3d.update(obj)
    c.ok(near(height(obj, "U1"), 4), "the file's shape stands on the 3D board: %s" % height(obj, "U1"))

    # saved and opened without the file
    held, path = same(doc), os.path.join(folder, "lamp.FCStd")
    c.call("save_as", path=path)
    App.closeDocument(doc.Name)
    c.call("open_design", path=path)
    doc = App.ActiveDocument
    obj = electronics.designs(doc)[0]
    c.ok(same(doc) == held and len(kept(obj)) == 1, "opened again: the same")
    footprint = lib_ops.footprint_of(electronics.read(obj), lib_ops.find(electronics.read(obj), "REG1"))
    shape, _colours, words = b3d.package_shape(footprint, {footprint.models[0].path: b3d.resolve(footprint.models[0].path, doc)})
    c.ok(not words and near(shape.Volume, 24) and near(shape.BoundBox.ZMin, 0) and near(shape.BoundBox.XLength, 2), "its shape is in the file: %s" % (words,))

    # a body in the place of the file's shape; the placed one stays until it is updated
    body = doc.addObject("PartDesign::Body", "Cover")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = 4, 3, 6
    doc.recompute()
    c.call(tool, ops=[{"do": "model", "part": "REG1", "body": "Cover"}, {"do": "set", "part": "REG1", "value": "5V"}])
    b3d.update(obj)
    c.ok(near(height(obj, "U1"), 4) and len(kept(obj)) == 2, "the placed one stays as it was: %s, %s" % (height(obj, "U1"), kept(obj)))
    before = same(doc)
    _text, data = c.call(tool, ops=[{"do": "update", "parts": ["REG1"]}])
    b3d.update(obj)
    c.ok(data["placed_changed"] >= 1 and near(height(obj, "U1"), 6), "updated: %s, %s" % (data, height(obj, "U1")))
    c.ok(len(kept(obj)) == 1, "the shape nothing uses is gone: %s" % kept(obj))
    after = same(doc)
    doc.undo()
    c.ok(same(doc) == before and near(height(obj, "U1"), 4), "undone: the old shape is on the board again: %s" % height(obj, "U1"))
    doc.redo()
    c.ok(same(doc) == after and near(height(obj, "U1"), 6), "done again: %s" % height(obj, "U1"))

    # KiCad's files and back
    text, _ = c.call(files, action="export", path=os.path.join(folder, "out"), name="mine")
    names = sorted(os.path.relpath(os.path.join(root, one), os.path.join(folder, "out")) for root, _dirs, many in os.walk(os.path.join(folder, "out")) for one in many)
    c.ok(any(one.endswith(".kicad_sym") for one in names) and any(one.endswith(".kicad_mod") for one in names) and any(one.endswith(".step") for one in names), "the files: %s, %s" % (names, text))
    c.refused("already|overwrite", files, action="export", path=os.path.join(folder, "out"), name="mine")
    library = os.path.join(folder, "out", "mine.kicad_sym")
    _text, data = c.call(files, action="look", path=library)
    c.ok(data["symbols"] == ["REG1"] and data["of"]["footprints"] == 1, "looked at: %s" % data)
    c.ok(data["licenses"].get("my own") == 1 and sum(data["licenses"].values()) == 2, "who states what: %s" % data)
    c.call("electronics_design", action="new", name="Radio")
    _text, data = c.call(files, action="import", path=library, design="Radio")
    radio = next(one for one in electronics.designs(doc) if one.Label == "Radio")
    part = lib_ops.find(electronics.read(radio), "REG1")
    c.ok(lib_ops.origin_of(electronics.read(radio), part) == ("my own", "drawn by hand") and part.fields.get("MPN") == "R-1", "taken in: %s" % data)
    footprint = lib_ops.footprint_of(electronics.read(radio), part)
    c.ok(footprint is not None and len(footprint.pads) == 3 and footprint.models[0].path.startswith("design:") and len(kept(radio)) == 1, "with its footprint, and its STEP file's shape kept in the design: %s" % footprint)

    # what is refused leaves nothing
    before, steps, there = same(doc), doc.UndoCount, kept(obj)
    c.refused("copy", tool, design="Lamp", ops=[{"do": "set", "part": "LED 0805", "value": "x"}])
    c.refused("ops[1]|is not there|nothing was changed", tool, design="Lamp", ops=[{"do": "set", "part": "REG1", "value": "x"}, {"do": "model", "part": "REG1", "file": step}])
    c.refused("no body|Cover", tool, design="Lamp", ops=[{"do": "model", "part": "REG1", "body": "Lid"}])
    c.refused("no part|REG1", tool, design="Lamp", ops=[{"do": "delete", "part": "REG9"}])
    c.refused("does not take", tool, design="Lamp", ops=[{"do": "copy", "part": "REG1", "name": "x", "value": "y"}])
    c.refused("goes with action", files, design="Lamp", action="look", path=library, license="mine")
    c.ok(same(doc) == before and doc.UndoCount == steps and kept(obj) == there, "a refusal leaves no trace")


def main():
    c = elec_ai_check.Checks()
    folder = tempfile.mkdtemp(prefix="fission180-elec-library-")
    try:
        check(c, folder)
    except Exception:
        sys.stdout.write("%s BAD %s\n" % (WORDS, traceback.format_exc().replace("\n", " | ")))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    sys.stdout.write("%s done %d\n" % (WORDS, c.count))
    sys.stdout.flush()
    os._exit(0)
