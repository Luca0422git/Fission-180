# SPDX-License-Identifier: LGPL-2.1-or-later
"""An update of a design that came from Partdown files, in FreeCAD without a window: parts, lines that cannot be built,
and which files belong to it. Run by Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per
check and "partdown parts done <n>".

- parts that come and go, the first of several copies among them; a part that somebody built on, and one taken out by hand
- a line that could not be built: the same files again are nothing new; a file that puts it right finishes the part
- a design of one part; only some of the files, a file with another name, files of another design"""

import math

import FreeCAD as App

from Fission180Tests.headless.partdown_again_check import PLUGGED, bring, bring_up, new_doc
from Fission180Tests.headless.partdown_build_check import V, _checks, say
from Fission180Tests.headless.partdown_keeps_check import close, what
from Fission180Tests.headless.partdown_update_check import changed, looked, step, told

PLATE = """partdown 2
part "Plate" {
  sketch flat on xy { edge = rect(60, 20) }
  slab = extrude(flat, 5)
  frame left = place(z: [0, 0, 1], origin: [-20, 0, 5])
  frame mid = place(z: [0, 0, 1], origin: [0, 0, 5])
  frame right = place(z: [0, 0, 1], origin: [20, 0, 5])
}
"""
STUD = """partdown 2
part "Stud" {
  param tall: length = 9 "Over the plate"
  sketch round on xy { edge = circle(d: 6) }
  body = extrude(round, tall)
  frame foot = place(z: [0, 0, 1], origin: [0, 0, 0])
}
"""
NUT = """partdown 2
part "Nut" {
  sketch round on xy { edge = rect(9, 9) - circle(d: 6) }
  body = extrude(round, 3)
  frame foot = place(z: [0, 0, 1], origin: [0, 0, 0])
}
"""
ROW = """partdown 2
assembly "Row" {
  use plate = part("plate.part")
  use a = part("stud.part")
  joint a_place = fixed(plate.left, a.foot, same_way: true)
  use b = part("stud.part")
  joint b_place = fixed(plate.mid, b.foot, same_way: true)
  use c = part("stud.part")
  joint c_place = fixed(plate.right, c.foot, same_way: true)
  use nut = part("nut.part")
  joint nut_place = fixed(plate.left, nut.foot, same_way: true)
}
"""
ROWS = {"row.asm": ROW, "plate.part": PLATE, "stud.part": STUD, "nut.part": NUT}


def without(texts, *uses):
    out = dict(texts)
    out["row.asm"] = "".join(
        line for line in texts["row.asm"].splitlines(True)
        if not any(line.startswith(("  use %s " % u, "  joint %s_place " % u)) for u in uses)
    )  # fmt: skip
    return out


def stands(doc):
    """{use: where it stands along the plate}."""
    out = {}
    for use in ("a", "b", "c", "nut", "plate"):
        obj = _marks(doc).get("row.asm#%s" % use)
        if obj is not None:
            out[use] = round(obj.getGlobalPlacement().Base.x, 3)
    return out


def _marks(doc):
    from fission180.partdown import store

    return store.by_key(doc)


def broken(doc):
    return [o.Label for o in doc.Objects if "Invalid" in o.State]


def parts_in_and_out():
    doc = new_doc()
    bring(doc, ROWS)
    say(stands(doc) == {"a": -20, "b": 0, "c": 20, "nut": -20, "plate": 0}, "a row of three studs %s" % stands(doc))
    less = without(ROWS, "a")
    _found, report = bring_up(doc, less)
    say(stands(doc) == {"b": 0, "c": 20, "nut": -20, "plate": 0} and not broken(doc),
        "the first of the copies goes: the others stay %s %s" % (stands(doc), told(report)))  # fmt: skip
    say(report["ok"] and not looked(doc, less)["changes"], "... and nothing is left to do %s" % what(looked(doc, less)))
    taller = changed(less, ("stud.part", "= 9 ", "= 12 "))
    _found, report = bring_up(doc, taller)
    body = _marks(doc)["stud.part"]
    say(report["ok"] and abs(body.Shape.Volume - math.pi * 9 * 12) < 1e-6, "the steps are still there, and follow the file")
    _found, report = bring_up(doc, changed(ROWS, ("stud.part", "= 9 ", "= 12 ")))
    say(report["ok"] and stands(doc) == {"a": -20, "b": 0, "c": 20, "nut": -20, "plate": 0} and not broken(doc),
        "it comes back %s %s" % (stands(doc), told(report)))  # fmt: skip
    _found, report = bring_up(doc, without(ROWS, "a", "b", "c"))
    say(report["ok"] and "stud.part" not in _marks(doc) and set(stands(doc)) == {"nut", "plate"} and not broken(doc),
        "all three go, and the part with them %s" % told(report))  # fmt: skip
    from fission180 import parameters

    say("tall" not in [r["name"] for r in parameters.user_parameters(doc)], "... and its parameter")
    close(doc)


def built_on():
    """A part with a step of somebody's own does not go; one that was taken out by hand does not come back."""
    from fission180 import components, transactions

    doc = new_doc()
    bring(doc, ROWS)
    nut = _marks(doc)["nut.part"]
    box = doc.addObject("PartDesign::AdditiveBox", "Mine")
    nut.addObject(box)
    box.Length = box.Width = box.Height = 4
    doc.recompute()
    for time in ("told", "told again"):
        _found, report = bring_up(doc, without(ROWS, "nut"))
        gone = [c for c in report["changes"] if c["do"] == "blocked"]
        say(gone and not [c for c in report["changes"] if c["do"] != "blocked"] and doc.getObject("Mine") is not None
            and stands(doc)["nut"] == -20 and "row.asm#nut_place" in _marks(doc),
            "a part that somebody built on stays, with its joint, %s: %s" % (time, [c["say"] for c in gone]))  # fmt: skip
    with transactions.undo_step(doc, "Delete"):
        components.remove(doc, _marks(doc)["row.asm#b"])
    doc.recompute()
    _found, report = bring_up(doc, changed(ROWS, ("stud.part", "= 9 ", "= 11 "), ("plate.part", "extrude(flat, 5)", "extrude(flat, 6)")))
    say("b" not in stands(doc) and [c["key"] for c in report["changes"] if c["do"] == "keep"] == ["row.asm#b"] and report["ok"],
        "a copy that was taken out by hand stays out, and is told once %s" % told(report))  # fmt: skip
    say(abs(_marks(doc)["plate.part"].Shape.Volume - 60 * 20 * 6) < 1e-6, "... the rest comes in")
    close(doc)


def not_built():
    """A line that Fission or the reader cannot do."""
    bad = dict(ROWS)
    bad["nut.part"] = NUT.replace("  frame foot", "  soft = fillet(edges(body.sides), 40)\n  last = offset(body.top, by: 1)\n  frame foot")
    doc = new_doc()
    from fission180 import transactions
    from fission180.partdown import intake

    source, result = intake.look(bad)
    with transactions.undo_step(doc, "Insert"):
        report, _made = intake.build(doc, source, result, insert=True)
    say([p["id"] for p in report["parts"] if not p["finished"]] == ["nut.part"], "a rounding that is too large stops the nut")
    say(not looked(doc, bad)["changes"], "the same files again: nothing new %s" % what(looked(doc, bad)))
    _found, report = bring_up(doc, changed(bad, ("stud.part", "= 9 ", "= 10 ")))
    say([c["key"] for c in report["changes"]] == ["stud.part#tall"], "another part changes: only that is told %s" % told(report))
    say(not looked(doc, changed(bad, ("stud.part", "= 9 ", "= 10 ")))["changes"], "... and then again nothing")
    good = changed(bad, ("nut.part", "edges(body.sides), 40)", "edges(body.sides), 0.5)"), ("stud.part", "= 9 ", "= 10 "))
    _found, report = bring_up(doc, good)
    steps = {key for key in _marks(doc) if key.startswith("nut.part#")}
    say(report["ok"] and {"nut.part#soft", "nut.part#last"} <= steps, "put right in the file: the nut is finished %s" % told(report))
    say(not looked(doc, good)["changes"], "... and then nothing is left %s" % what(looked(doc, good)))

    # a line that cannot be read stops only what it would change
    worse = changed(good, ("nut.part", "fillet(edges(body.sides), 0.5)", "frobnicate(body, 2)"), ("stud.part", "= 10 ", "= 8 "))
    _found, report = bring_up(doc, worse)
    say("nut.part#soft" in _marks(doc) and [c["do"] for c in report["changes"] if c["key"] == "nut.part#soft"] == ["blocked"],
        "a line that cannot be converted any more: the old one stays %s" % told(report))  # fmt: skip
    say(abs(_marks(doc)["stud.part"].Shape.Volume - math.pi * 9 * 8) < 1e-6 and not broken(doc), "... the rest comes in")
    say("nut.part#soft" in [c["key"] for c in looked(doc, worse)["changes"]], "... and it is told again")
    _found, report = bring_up(doc, changed(good, ("stud.part", "= 10 ", "= 8 ")))
    say(report["ok"] and not looked(doc, changed(good, ("stud.part", "= 10 ", "= 8 ")))["changes"], "... until the file is right")
    close(doc)


def which_files():
    from fission180.partdown import intake

    doc = new_doc()
    bring(doc, ROWS)
    found, report = bring_up(doc, {"stud.part": STUD.replace("= 9 ", "= 7 ")})
    say(report["ok"] and [c["key"] for c in report["changes"]] == ["stud.part#tall"] and "row.asm" in found["notes"][0],
        "one file of four: the others stay as they were %s" % found["notes"])  # fmt: skip
    found, report = bring_up(doc, {"new/stud.part": STUD.replace("= 9 ", "= 8 ")})
    say(report["ok"] and len(report["changes"]) == 1, "... also out of another folder %s" % told(report))
    other = {("line.asm" if name == "row.asm" else name): text for name, text in ROWS.items()}
    found, report = bring_up(doc, other)
    say(report["ok"] and "another name" in found["notes"][0] and [c["key"] for c in report["changes"]] == ["stud.part#tall"],
        "the assembly's file has another name %s %s" % (found["notes"], told(report)))  # fmt: skip
    for texts, words in ((PLUGGED, "files of another design"), ({"cup.part": PLATE.replace("Plate", "Cup")}, "another part")):
        try:
            bring_up(doc, texts)
            say(False, "%s were taken" % words)
        except intake.Refused as exc:
            say("row.asm" in str(exc), "%s: %s" % (words, exc))
    empty = new_doc("Empty")
    try:
        bring_up(empty, ROWS)
        say(False, "an update of nothing")
    except intake.Refused as exc:
        say("Nothing in this design came from" in str(exc), "a design without an import: %s" % exc)
    close(empty)
    App.setActiveDocument(doc.Name)
    close(doc)

    # one part by itself
    doc = App.newDocument("One")
    doc.UndoMode = 1
    source, result = intake.look({"stud.part": STUD})
    from fission180 import transactions

    with transactions.undo_step(doc, "Import"):
        intake.build(doc, source, result)
    say(not looked_one(doc, STUD), "one part: the same file is nothing new")
    from fission180 import parameters

    parameters.rename_user(doc, "tall", "height")
    say(not looked_one(doc, STUD), "... also when its parameter has another name now")
    _found, report = bring_up(doc, {"stud.part": STUD.replace("= 9 ", "= 6 ").replace('"Stud"', '"Bolt"')})
    from fission180 import components

    names = [c.Label for c in components.list_components(doc)]
    say(report["ok"] and names == ["Bolt"] and abs(step(doc, "stud.part").Shape.Volume - math.pi * 9 * 6) < 1e-6,
        "one part: its number and its title %s %s" % (names, told(report)))  # fmt: skip
    close(doc)


CRATE = """partdown 2
assembly "Crate" {
  use nut = part("nut.part")
  use stud = part("stud.part")
  joint turn = revolute(nut.foot, stud.foot, same_way: true, at: 15 deg)
}
"""
BOX = """partdown 2
assembly "Box" {
  use inside = part("stud.part")
}
"""
TRUCK = BOX.replace("Box", "Truck").replace('part("stud.part")', 'assembly("crate.asm")')


def new_houses():
    """What stood in an assembly stands elsewhere now, or the other way round: it goes there with its joints and hands' work."""
    from fission180 import bodies

    stud, crate = '  use one = part("stud.part")', '  use right = assembly("crate.asm")'
    two = crate + '\n  use third = assembly("crate.asm")'
    more = CRATE.replace("}\n", '  use more = part("nut.part")\n}\n')
    box, truck = '  use box = assembly("box.asm")', '  use truck = assembly("truck.asm")'

    def texts(lines, inner=CRATE):
        every = {"stud.part": STUD, "nut.part": NUT, "crate.asm": inner, "box.asm": BOX, "truck.asm": TRUCK}
        out, waiting = {}, ['partdown 2\nassembly "Yard" {\n%s\n}\n' % lines]
        while waiting:
            text = waiting.pop()
            for name in every:
                if '"%s"' % name in text and name not in out:
                    out[name] = every[name]
                    waiting.append(every[name])
        return dict(out, **{"yard.asm": 'partdown 2\nassembly "Yard" {\n%s\n}\n' % lines})

    s, n = 81 * math.pi, 3 * (81 - 9 * math.pi)
    for words, old, new, wanted in (
        ("a part whose assembly goes", texts(crate), texts(stud), [s]),
        ("a part that goes, and its copy in an assembly takes over", texts(stud + "\n" + crate), texts(crate), [s, n]),
        ("the same with two of the assembly", texts(stud + "\n" + two), texts(two), [s, s, n, n]),
        ("a part more in an assembly that stands twice", texts(two), texts(two, more), [s, s, n, n, n, n]),
        ("a part less in it", texts(two, more), texts(two), [s, s, n, n]),
        ("a part that goes into a new assembly", texts(stud), texts(box), [s]),
        ("a part from one assembly into a new one", texts(crate), texts(box), [s]),
        ("an assembly that goes into a new one", texts(crate), texts(truck), [s, n]),
    ):
        doc = new_doc("Yard")
        bring(doc, old)
        body = step(doc, "stud.part")
        body.Label2 = "By hand"
        _found, report = bring_up(doc, new)
        doc.recompute()
        got = sorted((b.Volume for o in doc.Objects if o.TypeId == "PartDesign::Body" for b in bodies.global_shape(o).Solids), reverse=True)
        fits = len(got) == len(wanted) and all(abs(a - b) < 1e-6 for a, b in zip(got, sorted(wanted, reverse=True)))
        say(report["ok"] and fits, "%s: %s %s" % (words, [round(v, 1) for v in got], told(report) if not fits else ""))
        body = step(doc, "stud.part")
        say(body is not None and body.Label2 == "By hand", "... with what a person wrote on it")
        if "crate.asm" in new:
            turn = step(doc, "crate.asm#turn")
            say(turn is not None and "Invalid" not in turn.State, "... with its joint")
        found, _report = bring_up(doc, new)
        say(not found["changes"], "... the same files again are nothing new %s" % [(c["key"], c["do"]) for c in found["changes"]])
        close(doc)


def looked_one(doc, text):
    from fission180.partdown import intake

    return intake.compare(doc, {"files": {"stud.part": text}, "main": None, "left_out": []})["changes"]


CORE = """partdown 2
part "Core" {
  sketch round on xy { edge = circle(d: 12) }
  body = extrude(round, 10)
}
"""
CAP = """partdown 2
part "Cap" {
  body = import("core.part")
  sketch bore on xy { edge = circle(d: 6) }
  through = cut(bore, depth: 10)
}
"""
POT = """partdown 2
part "Pot" {
  sketch flat on xy { edge = rect(30, 20) }
  block = extrude(flat, 8)
  sketch patch on xy(8) { edge = rect(4, 10, center: [12, 0]) }
  sunk = offset(block.top, by: -1, within: patch, down: true)
  seat = cut(import: "core.part", gap: 0.3)
  sketch free on xy(8) { edge = circle(d: 3) }
}
"""
POTTED = """partdown 2
assembly "Pot and cap" {
  use pot = part("pot.part")
  use cap = part("cap.part")
  use other = part("cap.part", mirror: yz)
}
"""


def out_of_sight():
    """What a design holds only to be made of is hidden, without a window too: it lay over the parts when a design that
    an AI app had made was opened (the numbers were right all the time)."""
    import os
    import tempfile

    from fission180 import opened_look

    doc = new_doc()
    bring(doc, {"main.asm": POTTED, "pot.part": POT, "cap.part": CAP, "core.part": CORE})
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-"), "pot.FCStd")
    doc.saveAs(path)
    hidden = opened_look.hidden_in(path)
    seen = lambda objs: sorted(o.Label for o in objs if o.Name not in hidden)  # noqa: E731
    bodies_ = doc.findObjects("PartDesign::Body")
    bases = [b.BaseFeature for b in bodies_ if b.BaseFeature is not None]
    cuts = [b for b in bodies_ if b.getParentGeoFeatureGroup().Label == "Construction shapes"]
    say(len(cuts) == 2 and not seen(cuts), "the shapes that only cut are hidden: %s of %d are not" % (seen(cuts), len(cuts)))
    say(len(bases) >= 2 and not seen(bases), "what a body begins with is hidden: %s of %d is not" % (seen(bases), len(bases)))
    drawn = doc.findObjects("Sketcher::SketchObject")
    say(len(drawn) >= 5 and seen(drawn) == ["Free"], "of %d sketches only the one that no step uses is shown: %s" % (len(drawn), seen(drawn)))
    parts = [b for b in bodies_ if b not in cuts]
    say(len(parts) == 3 and len(seen(parts)) == 3, "the three parts are shown: %s" % seen(parts))
    close(doc)
    os.remove(path)
    os.rmdir(os.path.dirname(path))


def main():
    import traceback

    for check in (parts_in_and_out, built_on, not_built, which_files, new_houses, out_of_sight):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc().replace("\n", " | ")[-1200:]))
    print("partdown parts done %d" % _checks["n"], flush=True)


_ = V
