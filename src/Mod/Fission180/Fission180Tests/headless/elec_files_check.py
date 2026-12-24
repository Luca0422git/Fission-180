# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad files and the document in real FreeCAD without a window: a project opened as a new design, changed, saved as .FCStd,
opened again and exported is the same circuit; Import into this design and a library are one undo step each; nothing in a folder
is replaced without being asked. Run by unit/test_electronics_freecad.py; by hand, also over real projects, where KiCad's own
netlists of the original and of our export are compared (tools/fission180/ecad/kicad_run.py says where KiCad is found):

    FISSION180_ELEC_FILES=/a/One.kicad_pro:/b/Two.kicad_pro FreeCADCmd -c "import sys; sys.path.insert(0, '<module folder>'); \\
        from Fission180Tests.headless import elec_files_check as c; c.main()"
"""

import os
import shutil
import sys
import tempfile
import time
import traceback

import FreeCAD as App

WORDS = "electronics files"
_count = [0]


def ok(good, words, more=""):
    _count[0] += 1
    if not good:
        sys.stdout.write("%s BAD %s %s\n" % (WORDS, words, more))


def _change(obj):
    """A part of the board moves by 1 mm and the design gets a title: nothing of it touches the circuit."""
    from fission180 import electronics

    with electronics.edit(obj, "Change") as design:
        design.schematic.sheets[design.schematic.root].title.title = "Changed here"
        for one in design.board.footprints[:1]:
            one.x += 1_000_000


def round_trip(path, folder):
    """Open, change, save, close, open again, export: (the exported schematic, the design opened, exported)"""
    from fission180 import electronics, electronics_files, exchange_ui

    started = time.perf_counter()
    doc = exchange_ui.open_file(path)
    opened = time.perf_counter()
    obj = electronics.designs(doc)[0]
    name = electronics.read(obj).name
    ok(doc.Label == name and doc.UndoCount == 0, "a new design called like the project", (doc.Label, doc.UndoCount))
    _change(obj)
    target = os.path.join(folder, name + ".FCStd")
    doc.saveAs(target)
    App.closeDocument(doc.Name)
    doc = App.openDocument(target)
    obj = electronics.designs(doc)[0]
    out = os.path.join(folder, "out")
    exporting = time.perf_counter()
    electronics_files.export_kicad(obj, out, lambda names, _folder: ok(False, "asked although nothing is there", names))
    sys.stdout.write("[Fission 180] %s: opened in %.1f s, exported in %.1f s\n" % (name, opened - started, time.perf_counter() - exporting))
    return obj, out, name


def small(folder):
    from Fission180Tests import ecad_lamp
    from fission180 import electronics, electronics_files, exchange_core, exchange_ui
    from fission180.ecad import netlist
    from fission180.ecad.kicad import project

    def nets(design):
        return {name: sorted(pin[:2] for pin in pins) for name, pins in netlist.build(design.schematic).nets.items()}

    lamp = ecad_lamp.lamp()
    source = os.path.join(folder, "source")
    project.save_project(lamp, source, "Lamp")
    obj, out, _name = round_trip(os.path.join(source, "Lamp.kicad_pro"), folder)
    again, _report = project.open_project(out)
    ok(nets(again) == nets(lamp) and len(nets(lamp)) >= 3, "the circuit is the same", nets(again))
    ok(again.schematic.sheets[again.schematic.root].title.title == "Changed here", "the change is in the files")

    asked = []
    _change(obj)
    with electronics.edit(obj, "Title") as design:
        design.schematic.sheets[design.schematic.root].title.title = "Second"
    before = open(os.path.join(out, "Lamp.kicad_sch"), encoding="utf-8").read()
    ok(electronics_files.export_kicad(obj, out, lambda names, _f: asked.extend(names)) is None, "No writes nothing")
    ok("Lamp.kicad_sch" in asked and "Lamp.kicad_pcb" in asked, "what would be replaced is asked", asked)
    ok(open(os.path.join(out, "Lamp.kicad_sch"), encoding="utf-8").read() == before, "the file is as it was")
    ok(electronics_files.export_kicad(obj, out, lambda _names, _f: True).files, "Replace writes")
    ok("Second" in open(os.path.join(out, "Lamp.kicad_sch"), encoding="utf-8").read(), "the file is the new one")

    doc = obj.Document
    doc.UndoMode = 1  # (the window's setting)
    undos = doc.UndoCount
    two = electronics_files.import_into(doc, os.path.join(source, "Lamp.kicad_pcb"))
    ok(two.Label == "Lamp 2" and doc.UndoCount == undos + 1, "imported beside the first in one step", (two.Label, doc.UndoCount))
    ok(electronics.read(two).name == "Lamp 2" and nets(electronics.read(two)) == nets(lamp), "with its circuit")
    doc.undo()
    ok(len(electronics.designs(doc)) == 1, "Undo takes it away")

    kinds = os.path.join(folder, "More.kicad_sym")
    with open(kinds, "w", encoding="utf-8") as file:
        file.write('(kicad_symbol_lib (version 20241209) (generator "x") (symbol "Thing" (property "Reference" "U" (at 0 0 0))))')
    had, undos = len(electronics.read(obj).library.symbols), doc.UndoCount
    ok(electronics_files.add_library_file(obj, kinds) == (1, 0), "a library's symbol comes in")
    ok(doc.UndoCount == undos + 1 and len(electronics.read(obj).library.symbols) == had + 1, "in one step")
    doc.undo()
    ok(len(electronics.read(obj).library.symbols) == had, "Undo takes it out")

    bad = os.path.join(folder, "Bad.kicad_sch")
    with open(bad, "w", encoding="utf-8") as file:
        file.write("(kicad_sch (version")
    open_now = set(App.listDocuments())
    try:
        exchange_ui.open_file(bad)
        ok(False, "a damaged file is refused")
    except exchange_core.ExchangeError as exc:
        ok("Bad.kicad_sch" in str(exc), "the refusal names the file", exc)
    ok(set(App.listDocuments()) == open_now, "and leaves no empty design")
    App.closeDocument(doc.Name)


def real(path, folder):
    """A real project; KiCad reads the original and our export."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5, "tools", "fission180", "ecad"))
    import kicad_run

    obj, out, name = round_trip(path, folder)
    App.closeDocument(obj.Document.Name)
    theirs, ours = (kicad_run.netlist(one) for one in (os.path.splitext(path)[0] + ".kicad_sch", os.path.join(out, name + ".kicad_sch")))
    ok(theirs["nets"] == ours["nets"], "KiCad's netlist of %s is the same" % name)
    sys.stdout.write("[Fission 180] %s: %d nets in KiCad, %d of our export\n" % (name, len(theirs["nets"]), len(ours["nets"])))


def main():
    folder = tempfile.mkdtemp(prefix="fission180-elec-files-")
    try:
        paths = [one for one in os.environ.get("FISSION180_ELEC_FILES", "").split(os.pathsep) if one]
        for n, path in enumerate(paths):
            os.makedirs(os.path.join(folder, str(n)))
            real(path, os.path.join(folder, str(n)))
        if not paths:
            small(folder)
    except BaseException:
        sys.stdout.write("%s BAD %s\n" % (WORDS, traceback.format_exc().replace("\n", " | ")))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    sys.stdout.write("%s done %d\n" % (WORDS, _count[0]))
    sys.stdout.flush()
    os._exit(0)
