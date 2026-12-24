# SPDX-License-Identifier: LGPL-2.1-or-later
"""My Library in real FreeCAD without a window: a STEP file, a component and a body go in, come out into another design, undone,
redone, saved, and opened again on a "computer" that has no library. Every file is made here. Run by
unit/test_my_library_freecad.py. Prints "my library check ok|BAD <what>" and "my library check done <n>"."""

import math
import os
import shutil
import tempfile
import traceback
import zipfile

import FreeCAD as App
import Part

_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    print("my library check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else "(%s)" % (detail,)), flush=True)
    return ok


def volume(component):
    from fission180 import components

    return sum(b.Shape.Volume for b in components.present_bodies_in(component.Document, component, recursive=True))


def refused(work, *words):
    """The sentence `work` was refused with, when it has the words."""
    from fission180.my_library_core import LibraryError

    try:
        work()
    except LibraryError as exc:
        return all(w in str(exc) for w in words) or print("my library check said", exc)
    return False


def make_pin(folder):
    """A pin (d 5, length 20) with a bore (d 2) as STEP, in two pieces' worth of faces: volume 5 pi (6.25 - 1) ... by hand."""
    path = os.path.join(folder, "91290A115_Test Pin.STEP")
    pin = Part.makeCylinder(2.5, 20).cut(Part.makeCylinder(1.0, 20))
    pin.exportStep(path)
    return path, math.pi * 20 * (2.5**2 - 1.0**2)


def run(folder):
    from fission180 import components, instances, my_library, step_import, versions
    from fission180 import my_library_core as core
    from fission180.ai import render_core

    os.environ["FISSION180_MY_LIBRARY"] = root = os.path.join(folder, "My Library")
    heard = []
    my_library.on_changed(lambda: heard.append(1))
    provider = my_library.PROVIDER
    check(core.search("") == [] or all(e.kind != "mechanical" or e.origin != core.MINE for e in core.search("")), "an empty library is empty")

    # -- a STEP file goes in
    downloads = os.path.join(folder, "Downloads")
    os.makedirs(downloads)
    step, wanted = make_pin(downloads)
    design = App.newDocument("Robot")
    entry, notes = my_library.add_step(step, category="Fasteners", supplier="Test Supplier", number="91290A115", link="https://example.com/91290A115")
    check(entry.name == "91290A115_Test Pin" and entry.category == "Fasteners", "the part is named after its file", entry)
    check((entry.supplier, entry.number, entry.source) == ("Test Supplier", "91290A115", os.path.basename(step)), "its facts", entry)
    check(entry.license == "" and entry.added == core.today(), "nothing is filled in by guessing", entry)
    check(App.ActiveDocument is design and list(App.listDocuments()) == [design.Name], "the design in front stays, nothing else is left open", list(App.listDocuments()))
    check(len(design.Objects) == 0, "adding to the library changes nothing in the design")
    check(bool(heard), "who listens hears of it")
    check(os.listdir(os.path.join(root, "Mechanical", "Fasteners")) == [entry.name + ".FCStd"], "one ordinary file, nothing beside it", os.listdir(os.path.join(root, "Mechanical", "Fasteners")))
    with zipfile.ZipFile(entry.path) as archive:
        everything = b"".join(archive.read(n) for n in archive.namelist() if n.endswith(".xml"))
    check(downloads.encode() not in everything, "the part does not tell the person's folders")
    picture = provider.picture(entry)
    check(render_core.png_info(picture or b"") == (256, 256), "it has a picture", len(picture or b""))
    check(len({p for row in render_core.png_pixels(picture) for p in row}) > 40, "the picture shows something")
    again, notes = my_library.add_step(step, category="Other")
    check(again.path == entry.path and "already" in " ".join(notes), "the same download is not kept twice", notes)
    check([e.key for e in core.search("91290a115")] == [entry.key], "found by its part number", core.search("91290a115"))
    check([e.name for e in core.search("pin", "Fasteners", "mechanical")][:1] == [entry.name], "found in its category")

    # -- and out into the design
    design.UndoMode = 1
    before = len(design.Objects)
    design.openTransaction("Insert from My Library")
    comp = my_library.bring(entry, design)
    design.commitTransaction()
    check(components.is_component(comp) and comp.Label == entry.name, "it comes in as a component of its name", comp.Label)
    check(not components.components_in(design, comp), "without a component in a component", [c.Label for c in components.components_in(design, comp)])
    check(abs(volume(comp) - wanted) < 1e-3, "its volume is pi 20 (2.5^2 - 1^2)", (volume(comp), wanted))
    check(instances.part_number(comp) == "91290A115" and getattr(comp, my_library.SUPPLIER, "") == "Test Supplier", "the design knows its part number and supplier", instances.part_number(comp))
    check([d.Name for d in App.listDocuments().values()] == [design.Name], "the library's file is closed again", list(App.listDocuments()))
    design.undo()
    design.recompute()
    check(len(design.Objects) == before, "one undo takes all of it out", [o.Label for o in design.Objects])
    design.redo()
    design.recompute()
    comp = next((c for c in components.list_components(design) if c.Label == entry.name), None)
    check(comp is not None and abs(volume(comp) - wanted) < 1e-3, "redo brings it back")
    second = my_library.bring(entry, design)
    check(instances.is_instance(second) and instances.source_of(second) is comp, "the same part again is another occurrence of it", second.Label)
    check(abs(volume(second) - wanted) < 1e-3, "with its solid", volume(second))
    my_library.change(entry, license="for own use")
    third = my_library.bring(core.search("91290a115")[0], design)
    check(instances.is_instance(third), "also after its facts were changed in the library", third.Label)

    # -- a component and a body of a design go in
    maker = App.newDocument("Maker")
    holder = components.new_component(maker, "Bracket")
    inner = components.new_component(maker, "Pad", holder)
    for where, size in ((holder, (30, 20, 5)), (inner, (4, 4, 10))):
        body = components.new_body_in(maker, where)
        box = maker.addObject("PartDesign::AdditiveBox", "Box")
        body.addObject(box)
        box.Length, box.Width, box.Height = size
    maker.recompute()
    count = len(maker.Objects)
    bracket, _notes = my_library.add_component(holder, category="Profiles and Brackets")
    check(len(maker.Objects) == count and App.ActiveDocument is maker, "a component is copied, its design unchanged")
    check(bracket.name == "Bracket" and bracket.source == "Maker" and bracket.supplier == "", "named after the component", bracket)
    alone, _notes = my_library.add_component(components.bodies_in(maker, inner)[0], name="Pad 1/4", category="Pads/Small")
    check(alone.name == "Pad 1-4" and alone.category == "Pads/Small", "one body alone, a category of the person's own", alone)
    comp = my_library.bring(bracket, design)
    check(abs(volume(comp) - 3160) < 1e-6 and [c.Label for c in components.components_in(design, comp)] == ["Pad"], "it comes out with the component in it", (volume(comp), [c.Label for c in components.components_in(design, comp)]))
    inside = my_library.bring(alone, design, comp)
    check(components.container_of(inside) is comp and abs(volume(inside) - 160) < 1e-6, "a part goes into the active component")
    empty = components.new_component(maker, "Empty")
    check(refused(lambda: my_library.add_component(empty), "nothing to save"), "an empty component is refused in words")

    # -- a design file, and one that needs another file
    single = os.path.join(downloads, "Single.FCStd")
    shutil.copyfile(alone.path, single)
    report = core.add_files([single, os.path.join(downloads, "photo.jpg")], category="Pads")
    check([e.name for e in report.added] == ["Single"] and len(report.refused) == 1, "files of any kind: taken or refused in words", report)

    # -- a zip as a part website hands it out: only its STEP files, nothing outside the folder
    block = os.path.join(downloads, "Hinge block.stp")
    Part.makeBox(12, 8, 6).exportStep(block)
    parcel = os.path.join(downloads, "HB-12.zip")
    with zipfile.ZipFile(parcel, "w") as archive:
        archive.write(block, "HB-12/Hinge block.stp")
        archive.writestr("HB-12/read me.txt", "terms")
        archive.writestr("../outside.step", "ISO-10303-21;")
    report = core.add_files([parcel], category="Hinges", number="HB-12")
    check([(e.name, e.category, e.number, e.source) for e in report.added] == [("Hinge block", "Hinges", "HB-12", "HB-12.zip")], "a zip with a STEP file", report)
    check(not os.path.exists(os.path.join(my_library.cache_folder(), "outside.step")) and not [n for n in os.listdir(my_library.cache_folder()) if n.startswith("zip-")], "nothing leaves its folder, nothing is left over", os.listdir(my_library.cache_folder()))
    with zipfile.ZipFile(parcel, "w") as archive:
        archive.write(block, "HB-12/Hinge block.stp")
        archive.writestr("HB-12/part.kicad_sym", "(kicad_symbol_lib)")
    check(not provider.can_take(parcel), "a zip with a KiCad part is the electronic half's")

    # -- the AI tool, on the same steps
    from fission180.ai import executor, headless

    host = headless.HeadlessHost()
    robot = App.newDocument("Robot arm")

    def ask(**args):
        answer = executor.run("my_library", args, host)
        return answer["is_error"], answer["text"]

    said = ask(action="search", search="hinge")
    check(not said[0] and '"Hinge block"' in said[1] and '"Hinges"' in said[1], "AI: found", said)
    robot.UndoMode = 1
    said = ask(action="insert", part="HB-12", at=[10, 20, 30])
    comp = next((c for c in components.list_components(robot) if c.Label == "Hinge block"), None)
    check(not said[0] and comp is not None and "[10, 20, 30] to [22, 28, 36]" in said[1], "AI: inserted by its part number, where it was told", said)
    check(robot.UndoCount == 1, "AI: one undo step", robot.UndoNames)
    said = ask(action="add", component="Hinge block", name="Hinge copy")
    check(not said[0] and "Supplier" not in said[1] and [e.name for e in core.search("hinge copy")] == ["Hinge copy"], "AI: a component of the design is kept", said)
    said = ask(action="edit", part="Hinge copy", name="Hinge again", category="Copied", number="HC-1")
    now = core.search("hinge again")
    check(not said[0] and [(e.name, e.category, e.number) for e in now] == [("Hinge again", "Copied", "HC-1")] and core.search("hinge copy") == [], "AI: another name, category and number", said)
    said = ask(action="insert", part="Hinge blok")
    check(said[0] and "Hinge block" in said[1] and robot.UndoCount == 1, "AI: a name that is not there is refused, naming what is", said)
    said = ask(action="search", search="m5 cap screw")
    check("insert_hardware" in said[1], "AI: the standard hardware is found, with its own tool", said[1][:300])
    App.closeDocument(robot.Name)
    App.setActiveDocument(maker.Name)
    from fission180 import design_insert

    design.saveAs(os.path.join(folder, "Robot.FCStd"))
    linker = App.newDocument("Linker")
    linker.saveAs(os.path.join(folder, "Linker.FCStd"))
    other = App.openDocument(bracket.path, True)
    linked = design_insert.insert_linked(linker, other, None)
    linker.recompute()
    linker.save()
    check(refused(lambda: my_library.add_design(linker.FileName), "Break Link"), "a design that needs another file is refused")
    box = components.new_component(linker, "Around")
    components.place(linked, box)
    linker.recompute()
    check(refused(lambda: my_library.add_component(box), "Break Link"), "so is a component that holds one")
    whole, _notes = my_library.add_component(linked, category="Copies")
    check(whole.category == "Copies" and "Bracket" in whole.name, "a linked component itself goes in from its file", whole)
    App.closeDocument(linker.Name)
    App.closeDocument(other.Name)

    # -- bad files
    bad = os.path.join(downloads, "bad.step")
    for data in (b"", b"Dear Luca, this is something else\n", b"ISO-10303-21;\nHEADER;\n"):
        with open(bad, "wb") as handle:
            handle.write(data)
        check(refused(lambda: my_library.add_step(bad)), "a bad file is refused in words: %r" % data[:12])
    names = sorted(os.path.relpath(p, root) for p in versions.designs_in(root))
    check(not any("bad" in n for n in names) and len(App.listDocuments()) == 2, "and leaves nothing", (names, list(App.listDocuments())))

    # -- changed and removed
    moved = my_library.change(bracket, name="Big bracket", category="Brackets", number="B-1")
    check((moved.name, moved.category, moved.number) == ("Big bracket", "Brackets", "B-1") and not os.path.exists(bracket.path), "another name, category and number", moved)
    opened = App.openDocument(moved.path, True)
    check(opened.Meta.get(core.META + "number") == "B-1", "FreeCAD itself reads the facts", dict(opened.Meta))
    check(refused(lambda: my_library.change(moved, name="X"), "Close it first"), "an open part is not changed under the person's hands")
    check(sum(b.Shape.Volume for b in components.bodies_in(opened, components.list_components(opened)[0])) > 0, "the part opens as an ordinary design")
    App.closeDocument(opened.Name)
    trashed = my_library.remove(moved)
    check(os.path.isfile(trashed) and versions.TRASH_FOLDER in trashed and core.search("big bracket") == [], "removed is in the trash folder")
    check(refused(lambda: my_library.bring(moved, design), "not in My Library"), "a part that is gone is said, not faked")

    # -- saved, and opened where there is no library
    total = sum(volume(c) for c in components.list_components(design) if components.container_of(c) is None)
    design.save()
    path = design.FileName
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    shutil.rmtree(root)
    shutil.rmtree(downloads)
    design = App.openDocument(path)
    design.recompute()
    now = sum(volume(c) for c in components.list_components(design) if components.container_of(c) is None)
    check(abs(now - total) < 1e-6 and total > 4000, "the design opens without the library, every solid there", (now, total))
    first = next(c for c in components.list_components(design) if c.Label == entry.name)
    check(step_import.STAMP_PROP not in first.PropertiesList or not getattr(first, step_import.STAMP_PROP), "nothing in it asks for the downloaded file")
    provider.refresh()
    check(provider.search("") == [], "the empty folder is an empty library", provider.search(""))
    App.closeDocument(design.Name)


def main():
    folder = tempfile.mkdtemp(prefix="my-library-")
    try:
        run(folder)
    except Exception:
        check(False, "the check itself", traceback.format_exc())
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print("my library check done %d" % _count[0], flush=True)
