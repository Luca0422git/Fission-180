# SPDX-License-Identifier: LGPL-2.1-or-later
"""STEP files inside the parts of a Partdown design, in FreeCAD without a window. Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown step done <n>".

The files are written here. What comes out is compared with the solids that went into them."""

import contextlib
import os
import tempfile

import FreeCAD as App
import Part

from Fission180Tests.headless import partdown_build_check
from Fission180Tests.headless.partdown_build_check import V, built, part, say, solid
from Fission180Tests.headless.partdown_features_check import apart, close, follows, ran, refused, shown

BOX = Part.makeBox(60, 40, 10, V(-30, -20, 5))
BLOCK = BOX.fuse(Part.makeCylinder(6, 8, V(12, 4, 15))).cut(Part.makeCylinder(3, 40, V(-18, 0, 0))).removeSplitter()
WHEEL = Part.makeCylinder(9, 4, V(0, 50, 0), V(1, 0, 0))
PIN = Part.makeCylinder(2, 14, V(40, 0, 0))


def write(path, rows):
    """A STEP file of [(name, solid)], each a part of its own."""
    import Import

    doc = App.newDocument("Out", "Out", True, True)
    for name, shape in rows:
        obj = doc.addObject("Part::Feature", "Out")
        obj.Label, obj.Shape = name, shape
    doc.recompute()
    Import.export(list(doc.Objects), path)
    App.closeDocument(doc.Name)
    return path


@contextlib.contextmanager
def beside(**files):
    """These STEP files come along: {name without its ending: [(name, solid)]}. Gives their folder."""
    with tempfile.TemporaryDirectory(prefix="fission180-") as folder:
        rows = [{"name": name + ".step", "path": write(os.path.join(folder, name + ".step"), made)} for name, made in files.items()]
        partdown_build_check.STEPS[:] = rows
        try:
            yield folder
        finally:
            partdown_build_check.STEPS[:] = []
            close()


def step_types(made, name=None):
    """What the timeline of a part begins with, step after step."""
    return [getattr(o, "Fission180Type", "") or o.TypeId.split("::")[-1] for o in made.bodies[name or list(made.bodies)[-1]].Group]


def taken():
    with beside(block=[("Block", BLOCK)], kit=[("Wheel", WHEEL), ("Pin", PIN), ("Block", BLOCK)]):
        shown("a file as a part", 'b = import("block.step")', BLOCK)
        _doc, made = built({"a.part": part('b = import("block.step")')})
        first = made.bodies["a.part"].Group[0]
        say((first.Fission180Type, first.Label, first.SourceFile) == ("InsertSTEP", "B", "block.step"), "its first step is Insert STEP")
        shown("the first of three solids", 'b = import("kit.step", solid: 0)', WHEEL)
        shown("the last by its number", 'b = import("kit.step", solid: 2)', BLOCK)
        shown("one by its name", 'b = import("kit.step", named: "Pin")', PIN)
        _doc, made = built({"a.part": part('b = import("kit.step")')})
        whole = Part.makeCompound([WHEEL, PIN, BLOCK])
        if say(not made.findings, "three solids as one body %s" % [f["reason"] for f in made.findings]):
            got = solid(made)
            say(len(got.Solids) == 3 and apart(got, whole) < 1e-3, "each where the file has it")
        refused("a solid that is not there", 'b = import("kit.step", solid: 3)', "3 solids")
        refused("a name that is not there", 'b = import("kit.step", named: "Lid")', "Block, Pin, Wheel")
        refused("surfaces to be joined", 'b = import("kit.step", stitch: 0.01)', "stitch")
        refused("a file that did not come", 'b = import("other.step")', "other.step did not come along")


def later():
    with beside(block=[("Block", BLOCK)]):
        text = 'param d: length = 4\nb = import("block.step")\n'
        drill = BLOCK.cut(Part.makeCylinder(2, 40, V(20, -12, 0)))
        shown("a hole beside the boss", text + "h = hole(b.near([20, -12, 15]), at: [20, -12], d: d)", drill)
        wide = BLOCK.cut(Part.makeCylinder(4, 40, V(-18, 0, 0)))
        shown("a hole made wider", text + "h = hole(b.near([20, -12, 15]), at: [-18, 0], d: 8)", wide)
        shown("the boss gone", text + "g = delete(b.near([18, 4, 18]) + b.near([12, 4, 23]))",
              BOX.cut(Part.makeCylinder(3, 40, V(-18, 0, 0))))  # fmt: skip
        up = BLOCK.fuse(Part.makeBox(60, 40, 2, V(-30, -20, 3)).cut(Part.makeCylinder(3, 40, V(-18, 0, 0))))
        shown("its underside moved out", text + "o = offset(b.bottom, by: 2)", up)
        follows("a hole and a fillet", text + "h = hole(b.near([20, -12, 15]), at: [20, -12], d: d)\n"
                "f = fillet(edges(b.near([18, 4, 18]), b.near([20, -12, 15])), d / 4)", {"d": ("4", "5")})  # fmt: skip
        _doc, made = built({"a.part": part(text + "h = hole(b.near([20, -12, 15]), at: [20, -12], d: d)\nframe f = axis(h, at: b.bottom)")})
        place = made.builders["a.part"].frame(made.plan["parts"][0]["steps"][-1])
        say((place.Base - V(20, -12, 5)).Length < 1e-6 and place.Rotation.multVec(V(0, 0, 1)).z < -0.999, "a frame on the axis of a hole in it")


def moved():
    with beside(block=[("Block", BLOCK)]):
        text = 'param a: length = 5\nb = import("block.step", origin: [a, 2 * a, 5])'
        shown("a point of the file as origin", text, BLOCK.translated(V(-5, -10, -5)))
        follows("the point", text, {"a": ("5", "8")})
        turned = BLOCK.translated(V(-12, -4, -23)).transformed(App.Matrix(0, 0, 1, 0, -1, 0, 0, 0, 0, -1, 0, 0, 0, 0, 0, 1), True)
        text = 'param a: length = 23\nb = import("block.step", origin: place(origin: [12, 4, a], z: [0, -1, 0], x: [0, 0, 1]))'
        shown("turned as well", text, turned)
        follows("the point of a turned one", text, {"a": ("23", "9")})
        text = 'param s: ratio = 1.5\nb = import("block.step", origin: [0, 0, 5], scale: s)'
        low = BLOCK.translated(V(0, 0, -5))
        shown("made larger about its new origin", text, low.scaled(1.5, V()))
        follows("its scale", text, {"s": ("1.5", "0.8")})
        long = App.Matrix()
        long.scale(1.2, 1, 1)
        text = 'param s: ratio = 1.2\nb = import("block.step", origin: [0, 0, 5], scale: [s, 1, 1])\nh = hole(b.near([-30, -15, 10]), at: [-30, -15], d: 3)'
        shown("longer in one direction, and drilled", text, low.transformGeometry(long).cut(Part.makeCylinder(1.5, 40, V(-30, -15, -5))), 0.5)  # (OpenCASCADE's volume of splines)
        follows("its length", text, {"s": ("1.2", "1.1")}, 1e-2)


STOCK = "sketch s on xy { r = rect(90, 70) }\nstock = extrude(s, 30, down: true)\n"


def cut_out():
    stock = Part.makeBox(90, 70, 30, V(-45, -35, -30))
    with beside(block=[("Block", BLOCK)]):
        shown("cut out where it stands", 'sketch s on xy { r = rect(90, 70) }\nstock = extrude(s, 12)\nc = cut(import: "block.step")',
              Part.makeBox(90, 70, 12, V(-45, -35, 0)).cut(BLOCK))  # fmt: skip
        text = "param h: length = 14\nparam big: ratio = 1.02\n" + STOCK + 'c = cut(import: "block.step", origin: [0, 0, h], scale: big)'
        tool = BLOCK.translated(V(0, 0, -14)).scaled(1.02, V())
        shown("moved, larger and cut out", text, stock.cut(tool))
        follows("place and scale of the cavity", text, {"h": ("14", "12"), "big": ("1.02", "1.05")})
        shown("its floor", text + "\nf = fillet(edges(c.top, c.front), 1)", _rounded(stock.cut(tool)))
        pin = Part.makeBox(60, 40, 10, V(-30, -20, 5))
        with beside(pin=[("Pin", pin)]):
            text = "param g: length = 0.5\n" + STOCK + 'c = cut(import: "pin.step", origin: [0, 0, 14], gap: g)'
            shown("with a gap", text, stock.cut(Part.makeBox(61, 41, 11, V(-30.5, -20.5, -9.5))))
            follows("the gap", text, {"g": ("0.5", "0.8")})


def _rounded(shape):
    """With the edge between the floor of the cavity and its wall that looks to the front rounded."""
    edge = [e for e in shape.Edges if len(e.Vertexes) == 2 and abs(e.CenterOfMass.z + 9.18) < 1e-6 and abs(e.CenterOfMass.y - 20.4) < 1e-6]
    return shape.makeFillet(1, edge)


def joined():
    with beside(block=[("Block", BLOCK)], kit=[("Wheel", WHEEL), ("Pin", PIN)]):
        base = "sketch s on xy { r = rect(90, 70) }\nplate = extrude(s, 6)\n"
        plate = Part.makeBox(90, 70, 6, V(-45, -35, 0))
        shown("joined later", base + 'b = import("block.step")', plate.fuse(BLOCK))
        text = "param x: length = 3\n" + base + 'b = import("block.step", origin: [x, 0, 1])\nc = cut(import: "kit.step", named: "Pin")'
        shown("moved and joined, and another one cut", text, plate.fuse(BLOCK.translated(V(-3, 0, -1))).cut(PIN))
        follows("the joined one", text, {"x": ("3", "-4")})
        same = base + 'a = cut(import: "kit.step", named: "Pin")\nb = import("kit.step", named: "Pin", origin: [0, 9, 0])\nc = import("kit.step", named: "Pin", origin: [0, -9, 0])'
        _doc, made = built({"a.part": part(same)})
        held = [o.Label for o in made.doc.Objects if o.TypeId == "Part::Feature" and "(imported)" in o.Label]
        why = [f["reason"] for f in made.findings]
        say(not why and len(held) == 1, "one hidden body for the three lines that take the same solid %s %s" % (held, why))
        say(all(not _shown(o) for o in made.tools.Group if o.TypeId == "PartDesign::Body"), "the hidden bodies are hidden")


def _shown(body):
    from fission180 import bodies

    return bodies.is_shown(body)


def drawn():
    """The same options for a part that is drawn."""
    pin = 'partdown 2\npart "Pin" {\nparam d: length = 8\nsketch r on xy { e = circle(d: d) }\np = extrude(r, 20)\n}\n'

    def pair(what, text, wanted):
        _doc, made = built({"pin.part": pin, "a.part": part(text)})
        if say(not made.findings, "%s %s" % (what, [f["reason"] for f in made.findings])):
            left = apart(solid(made), wanted)
            say(left < 1e-3, "%s: the same solid (%.2e mm3 off)" % (what, left))
        close()

    long = Part.makeCylinder(4, 20)
    pair("a drawn part, moved", 'p = import("pin.part", origin: [0, 0, 5])', long.translated(V(0, 0, -5)))
    lies = "origin: place(origin: [0, 0, 0], z: [0, 1, 0], x: [1, 0, 0])"
    base = "sketch s on xy { r = rect(30, 60) }\nblock = extrude(s, 10)\n"
    pair("laid down and cut", base + 'c = cut(import: "pin.part", %s)' % lies,
         Part.makeBox(30, 60, 10, V(-15, -30, 0)).cut(Part.makeCylinder(4, 20, V(0, 0, 0), V(0, 1, 0)).mirror(V(), V(0, 1, 0))))  # fmt: skip
    pair("twice as large, with a gap", base + 'c = cut(import: "pin.part", scale: 2, gap: 0.5)',
         Part.makeBox(30, 60, 10, V(-15, -30, 0)).cut(Part.makeCylinder(8.5, 41, V(0, 0, -0.5))))  # fmt: skip


TWO = """partdown 2
assembly "Two" {
  use good = part("good.part")
  use lost = part("lost.part")
}
"""


def missing():
    good = "sketch s on xy { r = rect(30, 20) }\nplate = extrude(s, 6)"
    lost = part('b = import("far.step")\nh = hole(b.top, at: [0, 0], d: 3)', "Lost")
    doc, made = built({"good.part": part(good, "Good"), "lost.part": lost, "two.asm": TWO})
    why = [(f["file"], f["line"], f["reason"]) for f in made.plan["parts"][1]["findings"]]
    say(why[0][:2] == ("lost.part", 3) and "far.step did not come along" in why[0][2], "the line and the file are named %s" % why)
    say(apart(solid(made, "good.part"), Part.makeBox(30, 20, 6, V(-15, -10, 0))) < 1e-6, "the other part comes in")
    say(made.unfinished == ["lost.part"], "the part stops there")
    close()


def as_texts():
    """The files as texts and the path of the STEP file, as an AI app gives them."""
    from fission180 import transactions
    from fission180.partdown import intake

    text = {"a.part": part('b = import("block.step", origin: [0, 0, 5])')}
    with tempfile.TemporaryDirectory(prefix="fission180-") as folder:
        path = write(os.path.join(folder, "block.step"), [("Block", BLOCK)])
        read, result = intake.look(text, None, path)
        say(intake.is_part_of(read, path), "the file is one that a line names, not the finished design")
        doc = App.newDocument("Texts")
        with transactions.undo_step(doc, "Open Partdown design"):
            report, _made = intake.build(doc, read, result)
        say(report["ok"], "texts and a path %s" % [f["reason"] for f in report["findings"]])
        stands("texts and a path", doc, BLOCK.translated(V(0, 0, -5)))
        write(path, [("Block", BOX)])
        found = intake.compare(doc, intake.with_step({"files": text}, path))
        with transactions.undo_step(doc, "Update from Partdown"):
            report = intake.bring_up(doc, found)
        say(report["ok"], "and with another STEP file")
        stands("texts and another STEP file", doc, BOX.translated(V(0, 0, -5)))
        close()


def half_done():
    """A line of several steps, of which one fails: nothing of it stays."""
    with beside(kit=[("Wheel", WHEEL), ("Pin", PIN)]):
        lies = "origin: place(origin: [1, 2, 3], z: [0, sin(w), 1], x: [1, 0, 0])"
        for what, text in (("the first line", 'param w: angle = 20\nb = import("kit.step", solid: 1, %s)' % lies),
                           ("a cut", 'param w: angle = 20\nsketch s on xy { r = rect(9, 9) }\np = extrude(s, 5)\n'
                                     'b = cut(import: "kit.step", solid: 1, %s)' % lies)):  # fmt: skip
            doc, made = built({"a.part": part(text)})
            left = [o.Label for o in doc.Objects if o.isDerivedFrom("Part::Feature") and o.TypeId != "PartDesign::Body"]
            say("turned by a param" in made.findings[0]["reason"] and left == ([] if what == "the first line" else ["S", "P"]),
                "%s that is refused half way leaves nothing %s %s" % (what, [f["reason"] for f in made.findings], left))  # fmt: skip


SPUN = """partdown 2
assembly "Spun" {
  use foot = part("foot.part")
  use held = part("held.part")
  joint a = fixed(foot.side, held.seat, same_way: true)
}
"""


def in_place():
    """A part that begins with a file, moved and resized, and stands turned in the design: its own axes count."""
    foot = "frame side = place(z: [1, 0, 0], origin: [30, 0, 5], x: [0, 1, 0])\nsketch s on xy { r = rect(60, 20) }\np = extrude(s, 10)"
    held = 'b = import("block.step", origin: [0, 0, 5], scale: [1, 1, 0.5])\nframe seat = place(x: [1, 0, 0], z: [0, 0, 1], origin: [0, 0, 0])'
    with beside(block=[("Block", BLOCK)]):
        _doc, made = built({"foot.part": part(foot, "Foot"), "held.part": part(held, "Held"), "spun.asm": SPUN})
        flat = App.Matrix()
        flat.scale(1, 1, 0.5)
        there = App.Placement(V(30, 0, 5), App.Rotation(V(0, 1, 0), V(0, 0, 1), V(1, 0, 0), "ZXY"))
        shape = BLOCK.translated(V(0, 0, -5)).transformGeometry(flat).transformed(there.toMatrix(), True)
        why = [f["reason"] for f in made.findings]
        say(not why and apart(solid(made, "held.part"), shape) < 0.5, "it stands turned in the design %s" % why)


BASE = """partdown 2
part "Holder" {
  param a: length = 5
  param d: length = 4
  bought = import("block.step", origin: [a, 0, 5], scale: 1.25)
  drilled = hole(bought.near([15, -12, 12.5]), at: [15, -12], d: d)
  pocket = cut(import: "kit.step", named: "Pin", origin: [0, a, 4], scale: 1.5)
}
"""


def folder_of(folder, text=BASE, block=BLOCK, pin=PIN):
    """A design folder with its two STEP files."""
    os.makedirs(folder, exist_ok=True)
    if block is not None:
        write(os.path.join(folder, "block.step"), [("Block", block)])
        write(os.path.join(folder, "kit.step"), [("Wheel", WHEEL), ("Pin", pin)])
    with open(os.path.join(folder, "holder.part.txt"), "w", encoding="utf-8") as out:
        out.write(text)
    return folder


def wanted(a=5, d=4, scale=1.25, block=BLOCK, pin=PIN, y=0, z=5):
    out = block.translated(V(-a, -y, -z)).scaled(scale, V())
    out = out.cut(Part.makeCylinder(d / 2.0, 80, V(15, -12, -30)))
    return out.cut(pin.translated(V(0, -a, -4)).scaled(1.5, V()))


def body_of(doc):
    from fission180 import bodies

    return next(o for o in doc.Objects if o.TypeId == "PartDesign::Body" and bodies.is_shown(o) and o.Shape.Solids)


def stands(what, doc, shape):
    left = apart(body_of(doc).Shape, shape)
    bad = [o.Label for o in doc.Objects if "Invalid" in o.State]
    return say(left < 1e-3 and not bad, "%s (%.2e mm3 off) %s" % (what, left, bad or ""))


def comes_in(path, doc=None):
    from fission180 import transactions
    from fission180.partdown import intake

    read, result = intake.look(path)
    doc = doc or App.newDocument("Holder")
    doc.UndoMode = 1
    with transactions.undo_step(doc, "Open Partdown design"):
        report, _made = intake.build(doc, read, result)
    return doc, report


def up_to_date(doc, source, choices=None):
    from fission180 import transactions
    from fission180.partdown import files, intake

    found = intake.compare(doc, files.read(source))
    with transactions.undo_step(doc, "Update from Partdown"):
        return intake.bring_up(doc, found, choices)


def kept():
    """Saved and opened, one Undo; from a folder and a zip."""
    import shutil

    from fission180 import parameters

    with tempfile.TemporaryDirectory(prefix="fission180-") as top:
        folder = folder_of(os.path.join(top, "holder"))
        packed = shutil.make_archive(os.path.join(top, "packed"), "zip", top, "holder")
        for name, path in (("a folder", folder), ("one file", os.path.join(folder, "holder.part.txt")), ("a zip", packed)):
            doc, report = comes_in(path)
            say(report["ok"], "%s comes in %s" % (name, [f["reason"] for f in report["findings"]]))
            stands(name, doc, wanted())
            say(doc.UndoNames == ["Open Partdown design"] and App.getActiveTransaction() is None, "it is one step to undo %s" % doc.UndoNames)
            if name != "a zip":
                doc.undo()
                say(not doc.Objects, "one Undo takes all of it back %s" % [o.Label for o in doc.Objects][:5])
                close()
        doc = App.ActiveDocument
        file = os.path.join(top, "saved.FCStd")
        doc.saveAs(file)
        close()
        shutil.rmtree(folder)
        doc = App.openDocument(file)
        doc.recompute()
        stands("saved and opened", doc, wanted())
        parameters.set_user(doc, "a", "8 mm")
        doc.recompute()
        stands("a parameter changed in the opened one", doc, wanted(a=8))
        close()


def updated():
    from fission180.partdown import store

    with tempfile.TemporaryDirectory(prefix="fission180-") as top:
        folder = folder_of(os.path.join(top, "holder"))
        doc, _report = comes_in(folder)
        count = lambda: sorted(o.Name for o in doc.Objects)  # noqa: E731
        before = count()
        report = up_to_date(doc, folder)
        say(not report["changes"] and count() == before, "the same files: nothing to do %s" % [c["say"] for c in report["changes"]])
        alone = {"holder.part": BASE}
        report = up_to_date(doc, alone)
        say(not report["changes"], "the text without the STEP files: nothing to do %s" % [c["say"] for c in report["changes"]])
        report = up_to_date(doc, {"holder.part": BASE.replace("= 5", "= 6").replace("0, 5], scale: 1.25)", "1, 10], scale: 2.5)")})
        say(report["ok"] and not report["again"], "numbers go into the steps that are there %s" % report["again"])
        stands("other numbers", doc, wanted(a=6, y=1, z=10, scale=2.5))
        text = BASE.replace("[a, 0, 5], scale: 1.25)", "[a, 0, 5])\n  soft = fillet(edges(bought.near([13, 4, 13])), 1)").replace("= 5", "= 6").replace("12.5]", "10]")
        report = up_to_date(doc, {"holder.part": text})
        say(report["ok"], "a line more, and still no STEP file %s" % [(c["say"], c["why"]) for c in report["changes"] if not c["done"]])
        soft = [e for e in BLOCK.Edges if (e.CenterOfMass - V(12, 4, 23)).Length < 0.1 or (e.CenterOfMass - V(12, 4, 15)).Length < 0.1]
        rounded = BLOCK.makeFillet(1, [e for e in soft if len(e.Vertexes) == 1])
        stands("a line more", doc, wanted(a=6, scale=1.0, block=rounded))
        other, thick = BLOCK.cut(Part.makeBox(4, 60, 60, V(-32, -30, -5))), Part.makeCylinder(2.5, 14, V(40, 0, 0))
        folder_of(folder, BASE, other, thick)
        report = up_to_date(doc, folder)
        say(report["ok"], "both STEP files changed %s" % [(c["say"], c["why"]) for c in report["changes"] if not c["done"]])
        say(any("what is in block.step" in c["say"] for c in report["changes"]), "and the files are named %s" % [c["say"] for c in report["changes"]])
        stands("what is in the files now", doc, wanted(block=other, pin=thick))
        say(len([o for o in doc.Objects if o.TypeId == "Part::Feature"]) == 2, "no old shapes are left %s" % [
            o.Label for o in doc.Objects if o.TypeId == "Part::Feature"])
        say(not up_to_date(doc, folder)["changes"], "and then nothing to do")
        say(len(store.stores(doc)) == 1, "one design is kept")
        doc.undo()
        close()


def by_hand():
    """What a person built on it stays, and that the new file was not taken is said."""
    from fission180 import bodies, scale

    with tempfile.TemporaryDirectory(prefix="fission180-") as top:
        folder = folder_of(os.path.join(top, "holder"))
        doc, _report = comes_in(folder)
        body = body_of(doc)
        own = scale.make(body, body.Tip, None, {"uniform": True, "factor": 2.0}, "Mine")
        doc.recompute()
        folder_of(folder, BASE, BLOCK.cut(Part.makeBox(4, 60, 60, V(-32, -30, -5))))
        report = up_to_date(doc, folder)
        left = [(c["key"], c["done"], c["why"]) for c in report["changes"]]
        say(not report["ok"] and left[0][1] is False and "by hand" in left[0][2], "a step by hand: the new file is not taken, and that is said %s" % left)
        say(bodies.alive(own) and body.Tip is own, "the step by hand is there")
        stands("the part as it was", doc, wanted().scaled(2, V()))
        again = up_to_date(doc, folder)["changes"]
        say(len(again) == len(left) and not again[0]["done"], "the next update says it again")
        close()


def main():
    ran("step", taken, later, moved, cut_out, joined, drawn, missing, as_texts, half_done, in_place, kept, updated, by_hand)
