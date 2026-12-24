# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts from outside in real FreeCAD without a window: a part website's zip (made here) through the AI tool, a library on this
computer that parts are placed from; their 3D models are kept in the design, in the one undo step, and saved with it. Run by
unit/test_electronics_freecad.py. Prints "[Fission 180] electronics my_library ok|BAD <what>" and "... done <n>"."""

import os
import shutil
import sys
import tempfile
import traceback
import zipfile

import FreeCAD as App
import Part

from Fission180Tests.headless import elec_ai_check
from Fission180Tests.headless.elec_ai_check import same
from Fission180Tests.headless.elec_library_check import height, kept, near

elec_ai_check.WORDS = WORDS = "[Fission 180] electronics my_library"
FILES = "electronics_library_files"


def made(folder, name, high, model="", offset=(0, 0, 0)):
    """A three-legged part as a KiCad library `name` in `folder`: (.kicad_sym, .kicad_mod, .step), the block `high` mm high."""
    from fission180.ecad import lib_ops
    from fission180.ecad import model as m
    from fission180.ecad.kicad import mod, sym

    design = m.new_design()
    lib_ops.new_part(design, name, "U", "A regulator")
    lib_ops.set_pins(design, name, lib_ops.read_pins("1\tVIN\tpower_in\tleft\n2\tGND\tpower_in\n3\tVOUT\tpower_out"))
    lib_ops.use_family(design, name, "sot23", {})
    library = lib_ops.to_write(design, [name], name)
    footprint = library.footprints[0]
    footprint.models = [m.Model3D(path=model, offset=list(offset))] if model else []
    prints = os.path.join(folder, name + ".pretty")
    os.makedirs(prints, exist_ok=True)
    out = os.path.join(folder, name + ".kicad_sym"), os.path.join(prints, footprint.name + ".kicad_mod"), os.path.join(folder, name + ".step")
    for path, text in ((out[0], sym.write(library)), (out[1], mod.save(footprint)[0])):
        with open(path, "w", encoding="utf-8") as file:
            file.write(text)
    Part.makeBox(3, 2, high, App.Vector(20, 20, 20)).exportStep(out[2])
    return out


def from_a_zip(c, folder):
    from fission180 import electronics
    from fission180 import electronics_board3d as b3d

    parts = os.path.join(folder, "parts")
    path = os.path.join(folder, "REG7.zip")
    with zipfile.ZipFile(path, "w") as box:
        for one, inside in zip(made(parts, "REG7", 4), ("KiCad/REG7.kicad_sym", "KiCad/REG7.kicad_mod", "3D/REG7.stp")):
            box.write(one, inside)
    shutil.rmtree(parts)
    c.call("electronics_design", action="new", name="Lamp")
    doc = App.ActiveDocument
    obj = electronics.designs(doc)[0]
    _text, data = c.call(FILES, action="look", path=path)
    c.ok(data["symbols"] == ["REG7"] and data["of"]["footprints"] == 1, "looked into the zip: %s" % data)
    before, steps = same(doc), doc.UndoCount
    _text, data = c.call(FILES, action="import", path=path, source="a website")
    c.ok(data["parts"] == ["REG7"] and doc.UndoCount == steps + 1 and len(kept(obj)) == 1, "in, in one step: %s, %s" % (data, kept(obj)))
    c.ok(any("over the middle" in note for note in data["notes"]) and any("license" in note for note in data["notes"]), "what is to be known is said: %s" % data["notes"])
    after = same(doc)
    doc.undo()
    c.ok(same(doc) == before and not kept(obj), "undone")
    doc.redo()
    c.ok(same(doc) == after and len(kept(obj)) == 1, "done again")
    c.call("electronics_schematic", ops=[{"do": "place", "part": "REG7", "ref": "U1"}])
    c.call("electronics_board", ops=[{"do": "outline", "size": [30, 20]}, {"do": "place", "refs": ["U1"], "at": [10, 10]}])
    b3d.update(obj)
    c.ok(near(height(obj, "U1"), 4), "it stands on the 3D board: %s" % height(obj, "U1"))
    bad = os.path.join(folder, "bad.zip")
    with zipfile.ZipFile(bad, "w") as box:
        box.writestr("readme.txt", "x")
    before = same(doc)
    c.refused("bad.zip", FILES, action="import", path=bad)
    c.ok(same(doc) == before, "a refusal leaves no trace")
    return doc, obj


def from_a_shelf(c, folder, doc, obj):
    """A part of a library on this computer: placed by its name, with its 3D model, there without the library afterwards."""
    from fission180 import electronics, electronics_library
    from fission180 import electronics_board3d as b3d
    from fission180.ecad import shelf

    libs = os.path.join(folder, "Libs")
    step = made(libs, "REG8", 5, "REG8.step", (0, 0, -20))[2]
    place = shelf.Place("Mine", libs)
    place.refresh()
    shelf.use(shelf.Shelves([place]))
    electronics_library.lend_file(step, "from Mine")
    before, steps = same(doc), doc.UndoCount
    c.call("electronics_schematic", ops=[{"do": "place", "part": "REG8:REG8", "ref": "U2"}])
    c.ok(doc.UndoCount == steps + 1 and len(kept(obj)) == 2, "placed from the library, in one step: %s" % kept(obj))
    doc.undo()
    c.ok(same(doc) == before and len(kept(obj)) == 1, "undone")
    doc.redo()
    shelf.use(None)
    os.remove(step)
    c.call("electronics_board", ops=[{"do": "place", "refs": ["U2"], "at": [20, 10]}])
    path = os.path.join(folder, "lamp.FCStd")
    held = same(doc)
    c.call("save_as", path=path)
    App.closeDocument(doc.Name)
    shutil.rmtree(libs)
    c.call("open_design", path=path)
    doc = App.ActiveDocument
    obj = electronics.designs(doc)[0]
    c.ok(same(doc) == held and len(kept(obj)) == 2, "opened again without the library: the same")
    b3d.update(obj)
    c.ok(near(height(obj, "U2"), 5), "its own shape on the 3D board: %s" % height(obj, "U2"))


def into_my_library(c, folder):
    """The folder every design places from: a design's part and a zip go in, another design has them, one is renewed, one is taken out."""
    from fission180 import electronics, my_library, transactions
    from fission180 import electronics_board3d as b3d
    from fission180 import electronics_my_library as elec
    from fission180 import my_library_core as core
    from fission180.ecad import shelf

    shelf.use(elec.SHELVES)
    doc = App.ActiveDocument
    obj = electronics.designs(doc)[0]
    before = same(doc)
    _text, data = c.call(FILES, action="keep", names=["REG7"], category="Regulators", supplier="Shop", number="R-7", license="CC0-1.0")
    top = my_library.electronics_folder()
    there = sorted(one for _r, _d, files in os.walk(top) for one in files)
    c.ok(data["parts"] == ["REG7"] and same(doc) == before and "REG7.kicad_sym" in there and any(one.lower().endswith((".step", ".stp")) for one in there), "kept, with its 3D model; the design is as it was: %s" % there)
    entry = next(one for one in elec.PROVIDER.search("reg7") if one.origin == core.MINE)
    c.ok((entry.category, entry.supplier, entry.number, entry.license, entry.kind) == ("Regulators", "Shop", "R-7", "CC0-1.0", "electronic"), "what is known about it: %s" % entry)
    zipped = os.path.join(folder, "REG9.zip")
    with zipfile.ZipFile(zipped, "w") as box:
        for one, inside in zip(made(os.path.join(folder, "nine"), "REG9", 6), ("REG9.kicad_sym", "REG9.kicad_mod", "REG9.step")):
            box.write(one, inside)
    _text, data = c.call(FILES, action="import", path=zipped, into="my_library")
    c.ok(data["parts"] == ["REG9"] and same(doc) == before, "a website's zip straight into it: %s" % data)
    c.refused("already", FILES, action="keep", names=["REG7"], category="Other")
    c.call("electronics_design", action="new", name="Radio")
    other = next(one for one in electronics.designs(doc) if one.Name != obj.Name)
    _text, data = c.call("electronics_library", action="search", words="reg9")
    c.ok(any(one.get("from") == "My Library" for one in data if isinstance(one, dict)), "found from another design: %s" % data)
    before, steps = same(doc), doc.UndoCount
    c.call("electronics_schematic", design=other.Label, ops=[{"do": "place", "part": "REG9", "ref": "U1"}])
    c.ok(doc.UndoCount == steps + 1 and len(kept(other)) == 1, "placed there in one step, with its 3D model")
    doc.undo()
    c.ok(same(doc) == before, "undone")
    doc.redo()
    c.call("electronics_board", design=other.Label, ops=[{"do": "outline", "size": [30, 20]}, {"do": "place", "refs": ["U1"], "at": [10, 10]}])
    b3d.update(other)
    c.ok(near(height(other, "U1"), 6), "its shape on the 3D board: %s" % height(other, "U1"))
    # in a design without electronics: a component with the 3D model, one step
    plain = App.newDocument("Plain")
    plain.UndoMode = 1
    nine = next(one for one in elec.PROVIDER.search("reg9") if one.origin == core.MINE)
    comp = elec.PROVIDER.insert(nine, plain)
    transactions.close(plain)
    box = comp.Group[-1].Shape.BoundBox
    c.ok(near(box.ZMax, 6) and plain.UndoCount == 1, "a component of a mechanical design: %s high, %d step" % (box.ZMax, plain.UndoCount))
    plain.undo()
    c.ok(not [one for one in plain.Objects if one.TypeId == "App::Part"], "undone")
    App.closeDocument(plain.Name)
    # a library that is not there says so and stops nothing
    c.call(FILES, action="libraries", path=os.path.join(folder, "nine"))
    shutil.rmtree(os.path.join(folder, "nine"))
    _text, data = c.call(FILES, action="libraries")
    c.ok(any("not there" in " ".join(one.get("problems", ())) for one in data) and any(one["library"] == "My Library" and one["parts"] == 2 for one in data), "a missing folder: %s" % data)
    c.call(FILES, action="libraries", path=os.path.join(folder, "nine"), forget=True)
    elec.PROVIDER.remove(nine)
    c.ok(sorted(one.name for one in elec.PROVIDER.search("reg") if one.origin == core.MINE) == ["REG7"], "taken out")
    trash = [one for _r, _d, files in os.walk(os.path.join(my_library.root(), ".fission180-trash")) for one in files]
    c.ok("REG9 1.kicad_sym" in trash, "and still in the trash folder: %s" % trash)
    b3d.update(other)
    c.ok(near(height(other, "U1"), 6), "the design keeps its own")


def a_new_shape(c, folder):
    """A part of My Library gets another 3D model and nothing else; three circuits in two designs have the part. Update Design brings
    it to the circuit that asks; one that has a 3D model of its own keeps it."""
    from fission180 import electronics, electronics_library, electronics_library_ui
    from fission180 import electronics_board3d as b3d
    from fission180 import electronics_my_library as elec
    from fission180.ecad import lib_ops, script_board, script_sch

    def into(high, words="A regulator"):
        place = os.path.join(folder, "shape %d %s" % (high, words))
        files, zipped = made(place, "REG5", high, "REG5.step"), os.path.join(place, "REG5.zip")
        with open(files[0], encoding="utf-8") as file:
            text = file.read().replace("A regulator", words)
        with open(files[0], "w", encoding="utf-8") as file:
            file.write(text)
        with zipfile.ZipFile(zipped, "w") as box:
            for one, inside in zip(files, ("REG5.kicad_sym", os.path.basename(files[1]), "REG5.step")):
                box.write(one, inside)
        return elec.add_file(zipped, replace=True)[1]

    def uses(doc, name):
        obj = electronics.create(doc, name)
        elec.prepare(electronics.read(obj), ["REG5"])
        with electronics.edit(obj, "Draw") as design:
            script_sch.run(design, [{"do": "place", "part": "REG5", "ref": "U1"}])
            script_board.run(design, [{"do": "arrange"}])
        b3d.update(obj)
        return obj

    def update(obj):
        work = electronics_library_ui._all_new(electronics.read(obj))
        with electronics.edit(obj, "Update") as design:
            return " ".join(str(one) for one in work(design).notes)

    into(5)  # (its STEP file lies 20 above the origin)
    docs = [App.newDocument("One"), App.newDocument("Two")]
    for doc in docs:
        doc.UndoMode = 1
    first, second, third = uses(docs[0], "Lamp"), uses(docs[0], "Radio"), uses(docs[1], "Lamp")
    c.ok(not [one for one in into(9) if "already" in one], "the same part with another 3D model is taken")
    c.ok([one for one in into(9) if "already" in one], "the very same one is there already")
    said, steps = update(first), docs[0].UndoCount
    c.ok(near(height(first, "U1"), 29) and "REG5" in said, "Update Design brings the new 3D model: %s, %s" % (height(first, "U1"), said))
    c.ok(near(height(second, "U1"), 25) and near(height(third, "U1"), 25), "the other two circuits are as they were")
    docs[0].undo()
    c.ok(near(height(first, "U1"), 25) and docs[0].UndoCount == steps - 1, "one Undo")
    with electronics.edit(third, "A 3D model of its own") as design:
        kept = []
        for away in (3, 4):  # (two holes moved apart: the same box, area and number of faces)
            plate = Part.makeBox(20, 10, 1)
            for x in (10 - away, 10 + away):
                plate = plate.cut(Part.makeCylinder(1, 1, App.Vector(x, 5, 0)))
            kept.append(electronics_library.keep_shape(third, plate, [], "plate", "file"))
        path = electronics_library.keep_shape(third, Part.makeBox(2, 2, 3), [], "mine", "file")
        design.library.footprints[0].models[0].path = path
    c.ok(kept[0] != kept[1], "a 3D model whose two holes moved apart is another one")
    said, design = update(third), electronics.read(third)
    c.ok("Changed in this design" in said and lib_ops.models_of(design, design.library.parts[0]) == [path], "a 3D model of its own stays: %s" % said)
    into(9, "Better")
    update(second)
    c.ok(near(height(second, "U1"), 29) and electronics.read(second).library.parts[0].description == "Better", "with new words too: %s" % height(second, "U1"))
    for doc in docs:
        App.closeDocument(doc.Name)


def drawn_or_not(c):
    """The same 3D model is kept once and stands at the same place, whether it has been on the screen or not (shape_box.py)."""
    import MeshPart

    from fission180 import electronics, electronics_library
    from fission180.ecad import lib_ops

    c.call("electronics_design", action="new", name="Drawn")
    doc = App.ActiveDocument
    obj = electronics.designs(doc)[0]
    ball = Part.makeSphere(1.5, App.Vector(4, 0, 2))
    ball.rotate(App.Vector(4, 0, 2), App.Vector(1, 1, 0), 33)
    drawn = ball.copy(True, False)
    MeshPart.meshFromShape(Shape=drawn, LinearDeflection=0.2, AngularDeflection=0.5, Relative=False)
    c.ok(abs(drawn.BoundBox.XMin - ball.BoundBox.XMin) > 1e-3, "(drawn, FreeCAD's box of it is another one)")
    with electronics.edit(obj, "3D Model") as design:
        paths = [electronics_library.keep_shape(obj, one, [], "ball", "file") for one in (ball, drawn)]
        c.ok(paths[0] == paths[1], "a 3D model that has been on the screen is the same one: %s" % paths)
        lib_ops.new_part(design, "BALL", "U", "A ball")
        lib_ops.set_pins(design, "BALL", lib_ops.read_pins("1\tA\tpassive\tleft\n2\tB\tpassive\n3\tC\tpassive"))
        lib_ops.use_family(design, "BALL", "sot23", {})
        places = []
        for one in (ball, drawn):
            electronics_library.put_shape(obj, design, "BALL", one, [], "ball", "file")
            places.append(tuple(lib_ops.own_footprint(design, "BALL").models[0].offset))
        c.ok(places[0] == places[1], "and stands at the same place: %s" % places)
    App.closeDocument(doc.Name)


def check(c, folder):
    drawn_or_not(c)
    doc, obj = from_a_zip(c, folder)
    from_a_shelf(c, folder, doc, obj)
    into_my_library(c, folder)
    a_new_shape(c, folder)


def main():
    c = elec_ai_check.Checks()
    folder = tempfile.mkdtemp(prefix="fission180-elec-my-library-")
    os.environ["FISSION180_MY_LIBRARY"] = os.path.join(folder, "My Library")
    os.environ["FISSION180_KICAD"] = ""  # (this computer's own is not looked at)
    try:
        check(c, folder)
    except Exception:
        sys.stdout.write("%s BAD %s\n" % (WORDS, traceback.format_exc().replace("\n", " | ")))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    sys.stdout.write("%s done %d\n" % (WORDS, c.count))
    sys.stdout.flush()
    os._exit(0)
