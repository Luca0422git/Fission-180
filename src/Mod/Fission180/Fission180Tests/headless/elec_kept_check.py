# SPDX-License-Identifier: LGPL-2.1-or-later
"""Nobody loses work in the Electronics workspace: what a review found that took it away or hid it (real FreeCAD, no window);
run by Fission180Tests/unit/test_electronics_freecad.py:

    freecadcmd -c "from Fission180Tests.headless import elec_kept_check as c; c.main()"

a file whose texts are damaged, a design deleted and brought back, names of deleted things that FreeCAD gives to the person's own.
Prints "[Fission 180] electronics kept ok|BAD <what>" and "[Fission 180] electronics kept done <n>"."""

import json
import os
import re
import tempfile
import traceback

import FreeCAD as App

from fission180 import bodies, components, electronics, electronics_browser, versions
from fission180 import electronics_board3d as board3d
from fission180 import electronics_enclosure as enclosure
from fission180 import electronics_files, electronics_library, electronics_sketch
from fission180.ecad import lib_ops, outline, sch_ops, script_board, script_sch, sync
from fission180.ecad.units import MM

LAMP = [
    {"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}},
    {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}},
    {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}},
]
_count = [0]


def say(ok, what, detail=""):
    _count[0] += 1
    print(
        "[Fission 180] electronics kept %s %s%s" % ("ok" if ok else "BAD", what, " (%s)" % (detail,) if str(detail) and not ok else ""),
        flush=True,
    )


def new_doc(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    return doc


def lamp(doc, name="Lamp"):
    obj = electronics.create(doc, name)
    with electronics.edit(obj, "Draw") as design:
        script_sch.run(design, LAMP)
    with electronics.edit(obj, "Arrange") as design:
        script_board.run(design, [{"do": "arrange"}])
    board3d.update(obj)
    return obj


def step(doc, name, change):
    doc.openTransaction(name)
    made = change()
    doc.commitTransaction()
    return made


def shift(obj, by=MM):
    with electronics.edit(obj, "Move") as design:
        design.board.footprints[0].x += by


def box(obj):
    return [round(v / MM, 3) for v in outline.box(outline.loops(electronics.read(obj).board)[0])]


def damaged():
    doc = new_doc("Damaged")
    lamp(doc, "First")
    lamp(doc, "Second")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-elec-"), "Damaged.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    whole = versions.read_design_xml(path)
    found = re.search(r'(<Property name="Elec_board_footprints".*?value=")([^"]*)(")', whole, re.S)
    for cut, how in ((re.sub(r"&[^;]*$", "", found.group(2)[:4000]), "cut off"), ("null", "null"), ("[null]", "[null]"), ("{}", "of another kind")):
        versions.write_design_xml(path, whole[: found.start(2)] + cut + whole[found.end(2) :])
        doc = App.openDocument(path)
        doc.UndoMode = 1
        first, second = electronics.designs(doc)
        text, said = first.Elec_board_footprints, ""
        try:
            shift(first)
        except electronics.Unreadable as exc:
            said = str(exc)
        say("First is damaged" in said and "the board's parts" in said, "text %s: said in words" % how, said)
        say(first.Elec_board_footprints == text and first.Elec_schematic_symbols, "text %s: nothing is written over" % how)
        rows = electronics_browser.with_electronics(doc, {"children": []})["children"]
        say([(r["label"], bool(r["children"])) for r in rows] == [("First", False), ("Second", True)], "text %s: both have their row" % how, rows)
        shift(second)
        say(len(electronics.readable(doc)) == 1, "text %s: the other one works" % how)
        board = first.Document.getObject("Component").Name
        electronics.remove(first)
        say(electronics.designs(doc) == [second] and doc.getObject(board) is None, "text %s: it can be deleted, with its board" % how)
        App.closeDocument(doc.Name)


def deleted():
    doc = new_doc("Deleted")
    obj = lamp(doc)
    before, count = sorted(one.Name for one in doc.Objects), doc.UndoCount
    electronics.remove(obj)
    say(doc.UndoCount == count + 1, "deleting a design with its board is one undo step", doc.UndoNames[:3])
    doc.undo()
    say(sorted(one.Name for one in doc.Objects) == before, "and one Undo brings both back")
    obj = electronics.designs(doc)[0]
    say(board3d.component(obj) is not None, "joined to each other")

    # -- the name of a deleted board goes to the person's own component
    name = board3d.component(obj).Name
    components.remove(doc, board3d.component(obj))
    mine = step(doc, "New", lambda: components.new_component(doc, "Mine"))
    say(mine.Name == name, "FreeCAD gives the name of the board to the next component", mine.Name)
    shift(obj)
    say(not mine.Group and board3d.component(obj) is None, "which is not filled with the board", [one.Label for one in mine.Group])
    board3d.update(obj)
    say(not mine.Group and len(board3d.parts_in(board3d.component(obj))) == 3, "a new board is made beside it")
    components.remove(doc, board3d.component(obj))
    electronics.remove(obj)
    say(doc.getObject(name) is not None, "and deleting the electronics design leaves it alone")
    App.closeDocument(doc.Name)


def _drawn(doc, wide, high):
    import Part

    sketch = bodies.new_body(doc, "Plate").newObject("Sketcher::SketchObject", "Sketch")
    spots = [App.Vector(*p) for p in ((0, 0), (wide, 0), (wide, high), (0, high))]
    for a, b in zip(spots, spots[1:] + spots[:1]):
        sketch.addGeometry(Part.LineSegment(a, b), False)
    doc.recompute()
    return sketch


def names():
    import Part

    # -- the outline's sketch is deleted, another one is drawn
    doc = new_doc("Names")
    obj = lamp(doc)
    sketch = step(doc, "Sketch", lambda: _drawn(doc, 60, 40))
    electronics_sketch.link(obj, sketch)
    was = box(obj)
    step(doc, "Delete", lambda: doc.removeObject(sketch.Name))
    other = step(doc, "Sketch", lambda: _drawn(doc, 20, 20))
    say(other.Name == "Sketch" and electronics_sketch.linked(obj) is None, "a new sketch with the deleted one's name is not the outline")
    shift(obj)
    with electronics.edit(obj, "Line") as design:
        next(one for one in design.board.graphics if one.layer == "Edge.Cuts").width += 1000
    say(box(obj) == was and len(other.Geometry) == 4, "the board keeps its outline", (was, box(obj)))
    for _n in range(4):
        doc.undo()
    say(electronics_sketch.linked(obj) is not None, "Undo brings the sketch and the link back")

    # -- the same with a sketch of the enclosure
    part = enclosure.make(obj)
    lip = json.loads(part.ElecCase)["steps"]["lip"]
    step(doc, "Delete", lambda: [doc.removeObject(one) for one in reversed(lip)])
    mine = bodies.new_body(doc, "Mine").newObject("Sketcher::SketchObject", lip[0])
    mine.addGeometry(Part.Circle(App.Vector(), App.Vector(0, 0, 1), 7), False)
    doc.recompute()
    electronics_sketch.unlink(obj)
    with electronics.edit(obj, "Bigger") as design:
        edge = [one for one in design.board.graphics if one.layer == "Edge.Cuts"]
        far = max(p[0] for one in edge for p in one.points)
        for one in edge:
            one.points = [(p[0] + 5 * MM if p[0] == far else p[0], p[1]) for p in one.points]
    say(mine.Name == lip[0] and [one.TypeId for one in mine.Geometry] == ["Part::GeomCircle"], "a sketch with the name of a deleted one of the enclosure is not drawn over")
    electronics.remove(obj)
    again = lamp(doc, "Next")
    said = enclosure.update(part)
    say(again.Name == "Electronics" and said == [enclosure.NO_BOARD], "an enclosure does not go over to the next electronics design", said)
    App.closeDocument(doc.Name)


def called():
    """The components of the parts are called as the parts, with two circuits in one design too."""
    doc = new_doc("Called")
    obj, other = lamp(doc), lamp(doc, "Radio")

    def names(one):
        return sorted(part.Label for part in board3d.parts_in(board3d.component(one)).values())

    say(names(obj) == ["D1", "J1", "R1"] and names(other) == ["D1 (Radio)", "J1 (Radio)", "R1 (Radio)"], "a second circuit's parts say whose they are", names(other))
    with electronics.edit(other, "Move") as design:
        for one in design.board.footprints:
            one.x += MM
    say(names(other) == ["D1 (Radio)", "J1 (Radio)", "R1 (Radio)"], "and keep their names", names(other))

    def swap(design):
        found = {one.reference: one for one in design.board.footprints}
        for one, name in ((found["R1"], "D1"), (found["D1"], "R1")):
            next(f for f in one.fields if f.name == "Reference").value = name

    with electronics.edit(obj, "Swap") as design:
        swap(design)
    right = all(board3d.part_of(obj, one.uid).Label == one.reference for one in electronics.read(obj).board.footprints)
    say(right and names(obj) == ["D1", "J1", "R1"], "two parts change names", names(obj))
    App.closeDocument(doc.Name)


def in_my_library():
    """My Library when its drive is away, with a damaged index, and when a change of a part breaks off."""
    from fission180 import electronics_my_library, my_library
    from fission180 import my_library_core as core

    def refused(work, words):
        try:
            work()
        except core.LibraryError as exc:
            return words in str(exc)
        return False

    def forget():
        electronics_my_library._state["places"].clear()
        my_library.PROVIDER._index = None

    drive, before = tempfile.mkdtemp(), os.environ.get("FISSION180_MY_LIBRARY")
    os.environ["FISSION180_MY_LIBRARY"] = os.path.join(drive, "My Library")
    forget()
    doc = new_doc("Shelf")
    obj = lamp(doc)
    try:
        with electronics.edit(obj, "Copies") as design:
            lib_ops.copy_part(design, "LED 0805", "One")
            lib_ops.copy_part(design, "LED 0805", "Two")
        electronics_my_library.keep(obj, ["One"])
        file = os.path.join(tempfile.mkdtemp(), "Cube.FCStd")
        cube = new_doc("Cube")
        body = cube.addObject("PartDesign::Body", "Body")
        body.addObject(cube.addObject("PartDesign::AdditiveBox", "Box"))
        cube.recompute()
        cube.saveAs(file)
        App.closeDocument(cube.Name)
        entry, _notes = my_library.add_design(file)

        real = core.write_facts
        core.write_facts = lambda *_args: (_ for _ in ()).throw(core.LibraryError("the disk is full"))
        try:
            say(refused(lambda: my_library.change(entry, "Dice", "Games", supplier="x"), "full") and os.path.isfile(entry.path), "a change of a part that breaks off leaves its name",
                os.listdir(core.mechanical_folder(my_library.root())))
        finally:
            core.write_facts = real

        os.rename(my_library.root(), drive + "-away")
        for what, work in (("a design", lambda: my_library.add_design(file)), ("a part", lambda: electronics_my_library.keep(obj, ["Two"]))):
            forget()
            say(refused(work, "cannot be reached") and not os.listdir(drive), "%s is not put where the drive will be" % what, os.listdir(drive))
        os.rename(drive + "-away", my_library.root())

        place = electronics_my_library._place(electronics_my_library.MINE)
        place.refresh()
        good = json.load(open(place.cache, encoding="utf-8"))
        name = next(iter(good["files"]))
        for files in ([], {name: {}}, {name: dict(good["files"][name], rows=[{"name": 5}])}):
            with open(place.cache, "w", encoding="utf-8") as out:
                json.dump(dict(good, files=files), out)
            forget()
            electronics_my_library.refresh()
            say([row.title for row in electronics_my_library._place(electronics_my_library.MINE).rows] == ["One"], "a damaged index is made again", files)
    finally:
        forget()
        os.environ.pop("FISSION180_MY_LIBRARY")
        if before is not None:
            os.environ["FISSION180_MY_LIBRARY"] = before
        App.closeDocument(doc.Name)


def asked():
    """What an AI asks wrongly or too much of: refused with a sentence, all or nothing, one undo step."""
    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, **args):
        answer = headless.call(tool, args, host)
        return answer["is_error"], answer["text"]

    doc = new_doc("Asked")
    obj = lamp(doc)

    def same(tool, words, what, **args):
        was, steps = electronics.texts_of(obj), doc.UndoCount
        wrong, text = call(tool, **args)
        say(wrong and words in text and electronics.texts_of(obj) == was and doc.UndoCount == steps, what, (text, doc.UndoCount - steps))

    # (FreeCAD worked at the 3D board until the computer had no memory left)
    same("electronics_board", "too far", "a board of a million kilometres is refused", ops=[{"do": "outline", "size": [1e12, 20]}])
    same("electronics_schematic", "too far", "a part far off the sheet is refused", ops=[{"do": "move", "refs": ["R1"], "at": [1e30, 0]}])

    # (half a character in a label: FreeCAD crashed)
    wrong, text = call("electronics_schematic", ops=[{"do": "set", "refs": ["R1"], "value": "3\ud83d"}])
    say(not wrong and doc.UndoCount, "half a character is no crash", ascii(text))
    electronics.rename(obj, "La\udcffmp")
    say(obj.Label == "La\ufffdmp" and electronics.create(doc, "\ud83d").Label == "\ufffd", "half a character in a design's name", ascii(obj.Label))
    with electronics.edit(obj, "Value") as design:
        next(f for f in design.board.footprints[0].fields if f.name == "Reference").value = "X\udcff"
    say("X\ufffd" in [one.Label for one in doc.Objects], "half a character in a part's name", ascii([one.Label for one in doc.Objects]))
    doc.undo()

    folder = tempfile.mkdtemp()
    path = os.fsdecode(os.path.join(os.fsencode(folder), b"odd\xff.kicad_pcb"))
    with open(path, "w", encoding="utf-8") as file:
        file.write('(kicad_pcb (version 20240108) (generator "x") (general (thickness 1.6)) (paper "A4") (layers (0 "F.Cu" signal) (31 "B.Cu" signal)) (net 0 ""))')
    opened = electronics_files.open_file(path)
    say(len(electronics.designs(opened)) == 1, "a file whose name has odd bytes opens", ascii(opened.Label))
    App.closeDocument(opened.Name)
    App.setActiveDocument(doc.Name)

    # -- an outline and a box in one call
    sketch = step(doc, "Sketch", lambda: _drawn(doc, 60, 40))
    same("electronics_to_design", "at the board's edge", "no box: the outline is not taken either", design=obj.Name, outline=sketch.Name,
         enclosure={"openings": {"R99": True}})
    same("electronics_to_design", "more than an enclosure can have", "a box whose steps would have no shape is refused", design=obj.Name, enclosure={"wall": 1e9})
    same("electronics_design", "needs a name", "a name of nothing is refused", action="rename", design=obj.Name, name=" ")
    kept = electronics.read(obj)
    value = {name: default for name, _words, default in enclosure.VALUES if default is not None}
    value.update(enclosure._started(obj, kept), Radius=1000.0)
    plan = enclosure._plan(obj, kept, value, {fp.uid: True for fp in kept.board.footprints if fp.reference == "J1"})
    middle = plan.outer.BoundBox.Center
    say(plan.openings and all(max(y for _x, y in one.corners) < middle.y for one in plan.openings), "a cut-out stays in its own wall when the corners cannot be that round",
        [one.corners for one in plan.openings])
    steps, was = doc.UndoCount, electronics.texts_of(obj)
    wrong, text = call("electronics_to_design", design=obj.Name, outline=sketch.Name, enclosure={})
    say(not wrong and doc.UndoCount == steps + 1 and electronics_sketch.linked(obj) is not None, "outline, 3D board and box: one undo step", (text, doc.UndoCount - steps))
    doc.undo()
    say(electronics.texts_of(obj) == was and electronics_sketch.linked(obj) is None and not list(enclosure.enclosures(obj)), "Undo takes all of it back")
    App.closeDocument(doc.Name)


def copied():
    """A part of a design's own with its 3D model, copied into a design of another file."""
    import Part

    doc = new_doc("Copied")
    obj = lamp(doc)
    with electronics.edit(obj, "Part") as design:
        lib_ops.new_part(design, "Mine", "U", "mine")
        lib_ops.set_pins(design, "Mine", lib_ops.read_pins("1\tA\tpassive\n2\tB\tpassive\n3\tC\tpassive"))
        lib_ops.use_family(design, "Mine", "sot23", {})
    electronics_library.set_shape(obj, "Mine", Part.makeBox(3, 2, 7), [], "box", "here")
    with electronics.edit(obj, "Place") as design:
        script_sch.run(design, [{"do": "place", "part": "Mine", "ref": "U1", "nets": {"1": "GND"}}])
    design = electronics.read(obj)
    clip = sch_ops.copy(design, [one.uid for one in design.schematic.top.symbols if one.part == "Mine"])
    other = new_doc("Other")
    there = electronics.create(other, "Other")
    with electronics.edit(there, "Paste") as design:
        sch_ops.paste(design, clip)
        sync.follow(design)
        script_board.run(design, [{"do": "arrange"}])
    App.closeDocument(doc.Name)
    board3d.update(there)
    parts = [Part.getShape(one).BoundBox.ZLength for one in board3d.parts_in(board3d.component(there)).values()]
    electronics.remove(there)
    try:  # (an autorouter that was through then: FreeCAD crashed)
        with electronics.edit(there, "Late") as design:
            design.name = "Late"
        say(False, "a design that was deleted takes no change")
    except electronics.Gone:
        say(True, "a design that was deleted takes no change")
    say([round(high, 3) for high in parts] == [7], "a copied part has its package and 3D model in the other file", parts)
    App.closeDocument(other.Name)


def main():
    try:
        damaged()
        deleted()
        names()
        asked()
        copied()
        called()
        in_my_library()
    except Exception:
        say(False, "stopped", traceback.format_exc())
    print("[Fission 180] electronics kept done %d" % _count[0], flush=True)
