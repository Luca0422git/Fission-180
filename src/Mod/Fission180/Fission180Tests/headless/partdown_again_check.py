# SPDX-License-Identifier: LGPL-2.1-or-later
"""An update of a design that came from Partdown files, in FreeCAD without a window: what is not the straight way. Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown again done <n>".

- cancelled or failed at any of its steps: the design is as it was; one Undo takes an update, and a whole import, back
- the same design twice in one design: each is updated by itself; a part with another title has one larger copy, not two
- both sides changed a line: each choice, now or afterwards; a line that could not be built, and can be later
- parts that come and go, the first of several copies among them; only some of the files, a file with another name"""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.headless.partdown_build_check import V, _checks, say
from Fission180Tests.headless.partdown_keeps_check import BENCH, bench, close, used_, what
from Fission180Tests.headless.partdown_update_check import changed, looked, step, told, update

BOX = """partdown 2
assembly "Box with a plug" {
  use box = part("box.part")
  use plug = part("plug.part")
  joint fit = fixed(box.mouth, plug.mouth, same_way: true)
}
"""
CASE = """partdown 2
part "Box" {
  param wide: length = 30 in 10..90 "Across"
  sketch flat on xy { edge = rect(wide, 20) }
  block = extrude(flat, 12)
  seat = cut(import: "plug.part", gap: 0.3)
  frame mouth = place(z: [0, 0, 1], origin: [0, 0, 12])
}
"""
PLUG = """partdown 2
part "Plug" {
  param d: length = 8 "Across"
  sketch round on xy(4) { edge = circle(d: d) }
  body = extrude(round, 10)
  frame mouth = place(z: [0, 0, 1], origin: [0, 0, 12])
}
"""
PLUGGED = {"both.asm": BOX, "box.part": CASE, "plug.part": PLUG}


class Trouble(Exception):
    pass


def bring(doc, texts):
    from fission180 import transactions
    from fission180.partdown import intake

    source, result = intake.look(texts)
    with transactions.undo_step(doc, "Insert Partdown design"):
        report, made = intake.build(doc, source, result, insert=True)
    say(report["ok"], "it comes in %s" % [f["reason"] for f in report["findings"] if f["level"] != "note"])
    return doc.getObject(made[0])


def new_doc(name="Again"):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    return doc


def bring_up(doc, texts, at=None, choices=None, tell=None, main=None):
    from fission180 import transactions
    from fission180.partdown import intake

    found = intake.compare(doc, {"files": dict(texts), "main": main, "left_out": []}, at)
    with transactions.undo_step(doc, "Update from Partdown"):
        return found, intake.bring_up(doc, found, choices, tell)


def undo(doc, back=None):
    """Undo (or Redo) as the window and the AI do it."""
    from fission180 import undo_links

    (back or doc.undo)()
    undo_links.relink(doc)
    doc.recompute()


def looks(doc):
    """All that has to be as it was."""
    from fission180 import joints, parameters

    objects = sorted((o.Name, o.Label, str(getattr(o, "Placement", "")), getattr(o, "Fission180Partdown", ""),
                      sorted(p.Name for p in o.InList)) for o in doc.Objects)  # fmt: skip
    shapes = sorted((o.Name, round(o.Shape.Volume, 9)) for o in doc.Objects if o.TypeId == "PartDesign::Body")
    sketches = sorted((o.Name, [(c.Type, round(c.Value, 9)) for c in o.Constraints]) for o in doc.Objects
                      if o.isDerivedFrom("Sketcher::SketchObject"))  # fmt: skip
    rows = [(r["name"], round(r["value"], 9)) for r in parameters.user_parameters(doc)]
    held = [(j.Name, str(joints.limits(j)), [round(v or 0, 6) for v in joints.value(j)]) for j in joints.joints(doc)]
    return {"objects": objects, "shapes": shapes, "sketches": sketches, "parameters": rows, "joints": held,
            "undo": list(doc.UndoNames), "open": App.getActiveTransaction()}  # fmt: skip


def same(a, b):
    return [key for key in a if a[key] != b[key]]


FRESH = changed(BENCH, ("rail.part", "= 80 in", "= 90 in"), ("cart.part", "cut(drill, depth: 4)", "cut(drill, depth: 5)"),
                ("cart.part", "  soft = fillet(edges(block.sides), 1)\n",
                 "  soft = fillet(edges(block.sides), 1)\n  sketch mark on xy(tall) { dot = circle(d: 2, center: [6, 6]) }\n"
                 "  dimple = cut(mark, depth: 1)\n"),
                ("cart.part", "origin: [9, 0, 5]", "origin: [9, 1, 5]"),
                ("bench.asm", "limit: 0..40 mm", "limit: 0..45 mm"),
                ("bench.asm", "  joint spin", '  use peg = part("peg.part")\n'
                 "  joint peg_place = fixed(rail.top, peg.foot, same_way: true)\n  joint spin"))  # fmt: skip
FRESH["peg.part"] = """partdown 2
part "Peg" {
  sketch round on xy { edge = circle(d: 3) }
  body = extrude(round, 9)
  frame foot = place(x: [0, 1, 0], z: [1, 0, 0], origin: [0, 0, 0])
}
"""


def quick():
    """Undo and Redo of an update put the shapes back: nothing is built again (undo_fast)."""
    from fission180 import undo_fast, undo_links

    undo_fast.install()
    doc = bench()
    left = [name for name, _shape, _broken in undo_fast.touched(doc)]
    say(not left, "after an import nothing is left to compute %s" % left)
    before = looks(doc)
    bring_up(doc, FRESH)
    after = looks(doc)
    for back, want, what in ((doc.undo, before, "Undo"), (doc.redo, after, "Redo")):
        back()
        undo_links.relink(doc)
        touched = undo_fast.touched(doc)
        say(not touched or undo_fast.settle_without_rebuild(doc), "%s of an update builds nothing again %s" % (what, touched))
        say(same(looks(doc), want) == [], "...and all is as it was %s" % same(looks(doc), want))
    for obj in doc.Objects:
        obj.touch()
    doc.recompute()
    say(same(looks(doc), after) == [], "...also when it is all built again %s" % same(looks(doc), after))
    App.closeDocument(doc.Name)


def given_up():
    """Cancelled, or failed, at each of its steps."""
    from fission180.partdown import design

    doc = bench()
    doc.recompute()
    before, steps = looks(doc), []
    bring_up(doc, FRESH, tell=lambda text, done, of: steps.append((text, done, of)) or True)
    after = looks(doc)
    say(len(steps) > 6 and all(done <= of for _t, done, of in steps) and steps[-1][1] == steps[-1][2],
        "an update of %d steps, counted to the end %s" % (len(steps), steps[-1:]))  # fmt: skip
    undo(doc)
    say(same(looks(doc), before) == [], "one Undo takes the update back %s" % same(looks(doc), before))
    undo(doc, doc.redo)
    say(same(looks(doc), after) == [], "Redo brings it again %s" % same(looks(doc), after))
    undo(doc)
    wrong = []
    for k in range(len(steps)):
        for how in ("cancelled", "failed"):
            seen = {"n": 0}

            def tell(text, done, of):
                seen["n"] += 1
                if seen["n"] <= k:
                    return True
                if how == "failed":
                    raise Trouble()
                return False

            try:
                bring_up(doc, FRESH, tell=tell)
                wrong.append((k, how, "went on"))
            except (design.Cancelled, Trouble):
                pass
            doc.recompute()
            left = same(looks(doc), before)
            if left:
                wrong.append((k, how, left))
    say(not wrong, "given up at each of its steps: the design is as it was %s" % wrong[:6])
    from fission180 import parameters, transactions

    with transactions.undo_step(doc, "Edit"):
        parameters.set_user(doc, "tall", "14 mm")
    doc.recompute()
    say(abs(_shape(doc, "cart.part#block").Volume - 18 * 18 * 14) < 1e-6, "... and its steps still follow their parameters")
    undo(doc)
    _found, report = bring_up(doc, FRESH)
    say(report["ok"] and not looked(doc, FRESH)["changes"], "and then it still comes in %s" % told(report))
    close(doc)


def whole_import():
    """Undo of a whole import: nothing of it stays, not even what is kept for an update."""
    from fission180.partdown import intake

    doc = new_doc()
    before = looks(doc)
    bring(doc, PLUGGED)
    say(len(intake.imports(doc)) == 1, "one import is known")
    undo(doc)
    say(same(looks(doc), before) == [] and not doc.Objects and not intake.imports(doc), "Undo: the design is empty again")
    undo(doc, doc.redo)
    say(len(intake.imports(doc)) == 1 and not looked(doc, PLUGGED)["changes"], "Redo: it is there, and known")
    close(doc)


def twice():
    """The same design two times: each of them by itself."""
    from fission180 import bodies
    from fission180.partdown import intake, store

    doc = new_doc()
    one, two = bring(doc, PLUGGED), bring(doc, PLUGGED)
    known = intake.imports(doc)
    say([k["in"][1] for k in known] == [one.Name, two.Name], "two imports are known %s" % [k["in"] for k in known])

    def volumes(top):
        ids = next(k["ids"] for k in intake.imports(doc) if k["in"][1] == top.Name)
        made = store.by_key(doc, ids)
        return [round(made[key].Shape.Volume, 6) for key in ("box.part", "plug.part")] + [
            sum(1 for key, o in store.marked(doc, ids) if key.endswith("#larger") and o.TypeId == "PartDesign::Body")]  # fmt: skip

    first = volumes(one)
    say(first == volumes(two) and first[2] == 1, "both are the same, with one larger copy each %s" % first)
    wider = changed(PLUGGED, ("box.part", "= 30 in", "= 40 in"), ("plug.part", 'part "Plug"', 'part "Stopper"'),
                    ("plug.part", "= 8 ", "= 9 "))  # fmt: skip
    try:
        bring_up(doc, wider)
        say(False, "which of the two was not asked")
    except intake.Refused as exc:
        say(one.Name in str(exc) and two.Name in str(exc), "which of the two is asked: %s" % exc)
    _found, report = bring_up(doc, wider, at=two)
    now_ = volumes(two)
    say(report["ok"] and volumes(one) == first, "the second changes, the first does not %s" % told(report))
    import math

    wanted = [40 * 20 * 12 - math.pi * 4.8**2 * 8.3, math.pi * 4.5**2 * 10, 1]
    say(all(abs(a - b) < 1e-3 for a, b in zip(now_, wanted)), "... to what the file says, with one larger copy %s %s" % (now_, wanted))
    _found, report = bring_up(doc, wider, at=one)
    say(volumes(one) == now_ and volumes(two) == now_, "then the first one too %s" % told(report))
    inner = next(o for o in doc.Objects if o.Label.startswith("Box") and o.TypeId == "App::Part" and o in two.OutListRecursive)
    say(intake.at_component(doc, inner)["in"][1] == two.Name, "a component inside it says which one it is")
    say(not [o.Label for o in doc.Objects if "Invalid" in o.State], "nothing is broken")
    say(len(bodies.solid_bodies(doc)) == 6, "no body is left over (%d)" % len(bodies.solid_bodies(doc)))
    close(doc)


def choices():
    """What both sides changed, one choice after the other."""
    from fission180 import bodies
    from fission180.partdown import telling

    doc = bench()
    bodies.remove_step(step(doc, "cart.part#soft"))
    drill = step(doc, "cart.part#drill")
    named = [c.Name for c in drill.Constraints]
    drill.setDatum(named.index("hole_d"), App.Units.Quantity("6 mm"))
    doc.recompute()
    say(what(looked(doc, BENCH)) == [("keep", "cart.part#drill", "shapes.hole.d"), ("keep", "cart.part#soft", None)]
        or sorted(map(str, what(looked(doc, BENCH)))) == sorted(map(str, [
            ("keep", "cart.part#drill", "shapes.hole.d"), ("keep", "cart.part#soft", None)])),
        "a step taken out and a hole made wider stay so %s" % what(looked(doc, BENCH)))  # fmt: skip
    fresh = changed(BENCH, ("cart.part", "edges(block.sides), 1)", "edges(block.sides), 2)"),
                    ("cart.part", "circle(d: 5)", "circle(d: 7)"))  # fmt: skip
    report = update(doc, fresh)
    asked = {telling.ident(c): (c["held"], c["says"]) for c in report["changes"] if c["do"] == "conflict"}
    say(asked == {"cart.part#soft": ("stays removed", "is made again"), "cart.part#drill shapes.hole.d": ("6 mm", "7 mm")},
        "both are asked %s" % asked)  # fmt: skip
    say("cart.part#soft" not in _marks(doc) and abs(_datum(doc) - 6) < 1e-9, "... and stay as the person made them")
    report = update(doc, fresh, {"cart.part#drill shapes.hole.d": "file"})
    say(abs(_datum(doc) - 7) < 1e-9 and "cart.part#soft" not in _marks(doc), "the file's hole %s" % told(report))
    report = update(doc, fresh, {"cart.part#soft": "file"})
    say("cart.part#soft" in _marks(doc) and not looked(doc, fresh)["changes"], "the file's fillet, afterwards %s" % told(report))
    from fission180.partdown import intake

    try:
        update(doc, fresh, {"cart.part#nothing": "file"})
        say(False, "a choice for nothing was taken")
    except intake.Refused as exc:
        say("cart.part#nothing" in str(exc), "a choice for nothing is said: %s" % str(exc)[:90])
    close(doc)

    # a line that goes, though its number was changed by hand
    less = changed(BENCH, ("cart.part", "  sketch drill on xy(tall) { hole = circle(d: 5) }\n", ""),
                   ("cart.part", "  bore = cut(drill, depth: 4)\n", ""))  # fmt: skip
    doc = new_doc()
    bring(doc, less)
    without = _shape(doc, "cart.part").Volume
    close(doc)
    for whose in (None, "mine", "file"):
        doc = bench()
        step(doc, "cart.part#bore").Length = 6
        doc.recompute()
        clash = [c for c in looked(doc, less)["changes"] if c["do"] == "conflict"]
        say([c["key"] for c in clash] == ["cart.part#bore"], "a line that goes, but was changed by hand, is asked %s"
            % what(looked(doc, less)))  # fmt: skip
        report = update(doc, less, {telling.ident(clash[0]): whose} if whose else None)
        there = {key for key in ("cart.part#bore", "cart.part#drill") if key in _marks(doc)}
        cart = _shape(doc, "cart.part")
        full = abs(cart.Volume - without) < 1e-6
        if whose == "file":
            say(not there and full and not looked(doc, less)["changes"], "... the file's: it goes %s %s %.4f %s"
                % (told(report), there, cart.Volume, what(looked(doc, less))))  # fmt: skip
        elif whose is None:
            say(there == {"cart.part#bore", "cart.part#drill"} and not full, "... until then it stays %s" % told(report))
            again = [c for c in looked(doc, less)["changes"] if c["do"] == "conflict"]
            say([c["key"] for c in again] == ["cart.part#bore"], "... and is asked again %s" % what(looked(doc, less)))
        else:
            say(not full and "cart.part#bore" not in there, "... mine: it is one's own now %s %s" % (told(report), there))
            left = looked(doc, less)["changes"]
            say(not [c for c in left if c["do"] == "conflict"], "... and is not asked again %s" % what(looked(doc, less)))
            say(not [o.Label for o in doc.Objects if "Invalid" in o.State], "... and nothing is broken")
        close(doc)


def _marks(doc):
    from fission180.partdown import store

    return set(store.by_key(doc))


def _shape(doc, key):
    return step(doc, key).Shape


def _datum(doc):
    drill = step(doc, "cart.part#drill")
    return drill.Constraints[[c.Name for c in drill.Constraints].index("hole_d")].Value


def elsewhere():
    """Opened on another computer: a material that Fission's list does not have is not there, and is made anew with
    another id. That is nothing that the person changed."""
    from fission180 import material
    from fission180.partdown import intake

    texts = {"strap.part": 'partdown 2\npart "Strap" {\n  material "TPU"\n  sketch flat on xy { edge = rect(30, 8) }\n'
             "  band = extrude(flat, 2)\n}\n"}  # fmt: skip
    doc = App.newDocument("Strap")
    source, result = intake.look(texts)
    intake.build(doc, source, result)
    body = _shape_owner(doc)
    key = material.key_of(body)
    name = material.entry(key)["label"]
    say(key.startswith("user:") and not looked(doc, texts)["changes"], "a material of its own %s" % key)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-"), "strap.FCStd")
    doc.saveAs(path)
    close(doc)
    material.delete_user_material(key)
    doc = App.openDocument(path)
    body = _shape_owner(doc)
    # (what FreeCAD gives a body whose material it does not find)
    body.ShapeMaterial = material._manager().getMaterial(material.FREECAD_DEFAULT_UUID)
    say(not material.key_of(body), "it is not on this computer %s" % material.key_of(body))
    say(not looked(doc, texts)["changes"], "nobody changed it %s" % [c["say"] for c in looked(doc, texts)["changes"]])
    material.restore_user_materials(doc)
    say(material.key_of(body) not in ("", key) and bodies_material(body) == name, "it is made anew %s" % material.key_of(body))
    say(not looked(doc, texts)["changes"], "... and nobody changed it %s" % [c["say"] for c in looked(doc, texts)["changes"]])
    material.assign(body, "steel")
    found = looked(doc, texts)["changes"]
    say([(c["do"], c["path"], c["held"]) for c in found] == [("keep", "material", "Steel")], "another one is a change %s" % found)
    close(doc)
    os.remove(path)
    os.rmdir(os.path.dirname(path))


def _shape_owner(doc):
    return next(o for o in doc.Objects if o.TypeId == "PartDesign::Body")


def bodies_material(body):
    from fission180 import bodies

    return bodies.material_name(body)


PIN = """partdown 2
part "Pin" {
  param d: length = 8
  sketch round on xy { edge = circle(d: d) }
  stem = extrude(round, 20)
}
"""
DRILLED = """partdown 2
part "Drilled pin" {
  pin = import("pin.part")
  bore = hole(pin.top, at: [0, 0], d: 3)
}
"""


def taken_in():
    """A part that takes in another one, whose steps are other ones after the update."""
    import math

    texts = {"pin.part": PIN, "drilled.part": DRILLED}
    doc = new_doc()
    bring(doc, texts)
    size = lambda: next(o for o in doc.Objects if o.Name == name).Shape.Volume  # noqa: E731
    name = step(doc, "drilled.part").Name
    say(abs(size() - math.pi * (16 - 2.25) * 20) < 1e-3, "a copy of another part, drilled")
    longer = PIN.replace("  stem = extrude(round, 20)\n", "  stem = extrude(round, 20)\n  sketch more on xy(20) { edge = circle(d: 6) }\n"
                         "  tip = extrude(more, 5)\n")  # fmt: skip
    _found, report = bring_up(doc, dict(texts, **{"pin.part": longer}))
    say(report["ok"] and report["again"] == ["Pin", "Drilled pin"], "both are made again %s" % report["again"])
    say(abs(size() - math.pi * ((16 - 2.25) * 20 + (9 - 2.25) * 5)) < 1e-3, "the copy has the other steps, and its hole goes through them")
    close(doc)


PAIR = """partdown 2
assembly "Pair" {
  use low = part("low.part")
%s}
"""
LOW = """partdown 2
part "Low" {
  sketch s on xy { b = rect(10, 10) }
  e = extrude(s, 5)
  frame seat = place(e.top, at: [0, 0])
}
"""
HIGH = """partdown 2
part "High" {
  param w: length = 4
  sketch s on xy { b = rect(w, 10) }
  e = extrude(s, 5)
  f = fillet(edges(e.top), %s)
  frame seat = place(e.top, at: [0, 0])
}
"""


def unfinished():
    """A part that an update brings and that cannot be built to its end: the next update goes on with it."""
    more = '  use high = part("high.part")\n  joint on = fixed(low.seat, high.seat)\n' \
           '  use next = part("high.part")\n  joint behind = fixed(low.seat, next.seat, same_way: true)\n'  # fmt: skip
    doc = new_doc()
    bring(doc, {"pair.asm": PAIR % "", "low.part": LOW})
    texts = {"pair.asm": PAIR % more, "low.part": LOW}
    _found, report = bring_up(doc, dict(texts, **{"high.part": HIGH % "9"}))
    say(not report["ok"] and [c["key"] for c in report["changes"] if not c["done"]] == ["high.part"], "a new part that stops at a line")
    _found, report = bring_up(doc, dict(texts, **{"high.part": HIGH % "1"}))
    left = [(c["say"], c["why"]) for c in report["changes"] if not c["done"]]
    say(report["ok"] and not report["findings"], "it is finished by the next update %s %s" % (left, [f["reason"] for f in report["findings"]]))
    fresh = new_doc("Fresh")
    bring(fresh, dict(texts, **{"high.part": HIGH % "1"}))
    sizes = [sorted(round(o.Shape.Volume, 4) for o in d.Objects if o.TypeId == "PartDesign::Body") for d in (doc, fresh)]
    say(sizes[0] == sizes[1] and len(sizes[0]) == 3 and sizes[0][0] < 199, "each part once, and its copy, as in a fresh import %s" % sizes)
    close(fresh)
    close(doc)


def inner_copies():
    """A part that an assembly inside another one uses twice: its copy is known, and changes and goes with its line."""
    inner = 'partdown 2\nassembly "Inner" {\n  use one = part("low.part")\n%s}\n'
    copy_ = '%s  use other = part("low.part")\n  joint both = fixed(one.seat, other.seat)\n'
    texts = {"all.asm": 'partdown 2\nassembly "All" {\n  use both = assembly("inner.asm")\n}\n', "low.part": LOW}
    doc = new_doc()
    bring(doc, dict(texts, **{"inner.asm": inner % copy_ % ""}))
    count = lambda: len([o for o in doc.Objects if o.TypeId == "PartDesign::Body"])  # noqa: E731
    before = count()
    _found, report = bring_up(doc, dict(texts, **{"inner.asm": inner % copy_ % "  // The upper one.\n"}))
    say(report["ok"] and (before, count()) == (2, 2), "another note on a copy: it is not made again (%d bodies)" % count())
    _found, report = bring_up(doc, dict(texts, **{"inner.asm": inner % ""}))
    say(report["ok"] and count() == 1, "the line of a copy is gone, and the copy (%d bodies)" % count())
    close(doc)


def main():
    import traceback

    for check in (whole_import, twice, taken_in, unfinished, inner_copies, choices, elsewhere, given_up, quick):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc().replace("\n", " | ")[-1200:]))
    print("partdown again done %d" % _checks["n"], flush=True)


_ = (V, used_)
