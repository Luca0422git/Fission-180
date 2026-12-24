# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part of a Partdown design with a line that Fission cannot build, and a STEP file of the design beside the files, in
FreeCAD without a window. Run by Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per
check and "partdown finished done <n>".

- the part has its finished shape from the STEP file, where the design has it, on its linked copies too; the rest is
  built as always; one Undo takes all of it back
- from a folder, a zip and one part file by itself; not when the STEP file does not fit the design, and then said
- a later file whose line can be built: the part gets its timeline, and the finished shape goes"""

import os
import shutil
import tempfile
import traceback
import zipfile

import FreeCAD as App

from Fission180Tests.headless.partdown_again_check import bring_up
from Fission180Tests.headless.partdown_build_check import _checks, say

SHELF = """partdown 2
assembly "Shelf" {
  use board = part("board.part")
  use left = part("knob.part")
  use right = part("knob.part")
  joint a = fixed(board.left, left.foot, same_way: true)
  joint b = fixed(board.right, right.foot, same_way: true)
}
"""
BOARD = """partdown 2
part "Board" {
  sketch flat on xy { edge = rect(80, 20) }
  plate = extrude(flat, 6)
  frame left = place(z: [0, 0, 1], origin: [-30, 0, 6])
  frame right = place(z: [0, 0, 1], origin: [30, 0, 6])
}
"""
KNOB = """partdown 2
part "Knob" {
  material "aluminum"
  color "#c04020"
  frame foot = place(z: [0, 0, 1], origin: [0, 0, 0])
  sketch round on xy { edge = circle(d: 8) }
  stem = extrude(round, 10)
  sketch wide on xy(10) { edge = circle(d: 14, center: [1, 0]) }
  head = extrude(wide, 3)
}
"""
HEAD = "  head = extrude(wide, 3)\n"
GOOD = {"shelf.asm": SHELF, "board.part": BOARD, "knob.part": KNOB}
BAD = dict(GOOD, **{"knob.part": KNOB.replace(HEAD, "  odd = wobble(stem, 2)\n" + HEAD)})


def brought(source):
    """(document, what the import says) of a path or texts, in a new design."""
    from fission180 import transactions
    from fission180.partdown import intake

    read, result = intake.look(source)
    doc = App.newDocument("Shelf")
    doc.UndoMode = 1
    with transactions.undo_step(doc, "Open Partdown design"):
        report, _made = intake.build(doc, read, result)
    return doc, report


def standing(doc):
    """The boxes of all solids that are shown, in the design."""
    from fission180 import bodies, components

    def hidden(obj):
        while obj is not None:
            if not bodies.is_shown(obj):
                return True
            obj = components.container_of(obj)
        return False

    out = []
    for body in bodies.list_bodies(doc):
        if hidden(body) or body.Shape.isNull():
            continue
        for one in bodies.global_shape(body).Solids:
            b = one.BoundBox
            out.append(tuple(round(v, 4) + 0.0 for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax, one.Volume)))
    return sorted(out)


def notes(report):
    return [f["reason"] for f in report["findings"] if f["level"] == "note"]


def folder(where, texts, *steps):
    path = tempfile.mkdtemp(dir=where)
    for name, text in texts.items():
        with open(os.path.join(path, name + ".txt"), "w", encoding="utf-8") as out:
            out.write(text)
    for name, source in steps:
        shutil.copy(source, os.path.join(path, name))
    return path


def exported(doc, path, bodies_alone=False):
    """The design as a STEP file: with its components, or each part as one solid with the part's name."""
    import Import

    from fission180 import bodies, components

    parts = components.list_components(doc)
    if not bodies_alone:
        Import.export(parts, path)
        return path
    plain = App.newDocument("Plain", hidden=True, temp=True)
    top = plain.addObject("App::Part", "Top")
    for part in parts:
        for body in (o for o in part.Group if o.isDerivedFrom("PartDesign::Body")):
            made = plain.addObject("Part::Feature", "Solid")
            made.Label, made.Shape = part.Label.split(":")[0], bodies.global_shape(body)
            top.addObject(made)
    Import.export([top], path)
    App.closeDocument(plain.Name)
    return path


def close(doc):
    App.closeDocument(doc.Name)


def main():
    where = tempfile.mkdtemp(prefix="fission180-")
    try:
        for check in (in_place, later, alone, unlike):
            try:
                check(where)
            except Exception:
                say(False, "%s: %s" % (check.__name__, traceback.format_exc()[-900:]))
    finally:
        shutil.rmtree(where, ignore_errors=True)
    print("partdown finished done %d" % _checks["n"], flush=True)


def in_place(where):
    doc, report = brought(GOOD)
    whole = standing(doc)
    say(report["ok"] and len(whole) == 3, "the design without a fault: %s" % whole)
    step = exported(doc, os.path.join(where, "shelf.step"), bodies_alone=True)
    exported(doc, os.path.join(where, "whole.step"))
    close(doc)
    texts = folder(where, BAD, ("any name.stp", step))
    packed = os.path.join(where, "shelf.zip")
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as out:
        for name in sorted(os.listdir(texts)):
            out.write(os.path.join(texts, name), "shelf/" + name)
    for what, source in (("a folder", texts), ("a zip", packed)):
        doc, report = brought(source)
        there = standing(doc)
        say(there == whole, "%s: every part stands where it should, copies too: %s" % (what, there))
        say(not report["ok"] and [p["title"] for p in report["parts"] if not p["finished"]] == ["Knob"],
            "... the part is still told as unfinished")  # fmt: skip
        say(any("no timeline" in text for text in notes(report)), "... and that its shape has no timeline: %s" % notes(report))
        body = next((o for o in doc.Objects if o.Label == "Knob (no timeline)"), None)
        say(body is not None, "... which its name says too")
        say(body is not None and "Aluminum" in body.ShapeMaterial.Name, "... and it is of the part's material: %s" % (
            body and body.ShapeMaterial.Name))  # fmt: skip
        many = len(doc.Objects)
        doc.undo()
        say(not standing(doc) and len(doc.Objects) < many, "... one Undo takes it all back")
        close(doc)


def later(where):
    doc, _report = brought(folder(where, BAD, ("shelf.step", os.path.join(where, "whole.step"))))
    whole = standing(doc)
    say(any("no timeline" in o.Label for o in doc.Objects), "a STEP file with components, as Fission writes it")
    _found, done = bring_up(doc, GOOD)
    say([c["called"] for c in done["changes"] if c["done"]] == ['"Head"'], "the line that can be built now is told: %s" % (
        [c["say"] for c in done["changes"]]))  # fmt: skip
    say(standing(doc) == whole, "a file that can be built: all stands as before: %s" % standing(doc))
    say(not any("no timeline" in o.Label for o in doc.Objects), "... from its own steps, without the finished shape")
    say(not any("Invalid" in o.State for o in doc.Objects), "... and nothing fails")
    close(doc)


def alone(where):
    doc, _report = brought({"knob.part": KNOB})
    whole = standing(doc)
    step = exported(doc, os.path.join(where, "one.step"))
    close(doc)
    path = folder(where, {"knob.part": BAD["knob.part"]}, ("knob.step", step), ("other.step", os.path.join(where, "whole.step")))
    doc, _report = brought(os.path.join(path, "knob.part.txt"))
    say(standing(doc) == whole, "one part by itself takes the STEP file with its name: %s" % standing(doc))
    close(doc)
    os.remove(os.path.join(path, "knob.step"))
    doc, report = brought(os.path.join(path, "knob.part.txt"))
    say(not any("no timeline" in o.Label for o in doc.Objects), "... and no other one: %s" % notes(report))
    close(doc)


def unlike(where):
    doc, _report = brought(dict(GOOD, **{"shelf.asm": SHELF.replace("  use right", "  //off use right").replace("  joint b", "  //off joint b")}))
    exported(doc, os.path.join(where, "less.step"))
    say(len(standing(doc)) == 2, "a shelf with one knob: %s" % standing(doc))
    close(doc)
    for what, steps, said in (
        ("no STEP file", (), None),
        ("one knob for two", (("shelf.step", os.path.join(where, "less.step")),), "1 of"),
        ("two files", (("a.step", os.path.join(where, "one.step")), ("b.step", os.path.join(where, "whole.step"))), "2 STEP"),
        ("the one with the design's name", (("a.step", os.path.join(where, "one.step")), ("shelf.step", os.path.join(where, "whole.step"))), True),
    ):  # fmt: skip
        doc, report = brought(folder(where, BAD, *steps))
        found = any("no timeline" in o.Label for o in doc.Objects)
        told = [text for text in notes(report) if "STEP" in text]
        ok = found if said is True else not found and (not told if said is None else said in "".join(told))
        say(ok, "%s: %s" % (what, told))
        if not found:
            stem = [b for b in standing(doc) if abs(b[5] - 16) < 1e-6]
            say(len(stem) == 2, "... what could be built is shown: %s" % standing(doc))
        close(doc)


if __name__ == "__main__":
    main()
