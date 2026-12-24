# SPDX-License-Identifier: LGPL-2.1-or-later
"""STEP files that a Partdown assembly uses part by part, in FreeCAD without a window. Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown step parts done <n>".

The file is an assembly that is written here: a plate, two rollers (each a component of a wheel and a pin, the second a
copy of the first), a damper of two solids, twice, and a surface. Every part that comes out is compared with its solid."""

import os
import tempfile

import FreeCAD as App
import Part

from Fission180Tests.headless.partdown_build_check import V, say
from Fission180Tests.headless.partdown_features_check import apart, close, ran
from Fission180Tests.headless.partdown_step_check import comes_in, up_to_date

PLATE = Part.makeBox(80, 30, 4, V(-40, -15, -4)).cut(Part.makeCylinder(3, 20, V(-30, 5, -10)))
WHEEL = Part.makeCylinder(8, 5).cut(Part.makeCylinder(2, 5))
PIN = Part.makeCylinder(2, 12, V(0, 0, -3))
DAMPER = [Part.makeBox(4, 4, 6), Part.makeCylinder(1.5, 9, V(2, 2, 6))]
SHEET = Part.makePlane(10, 10, V(0, 0, 40))
TURN = App.Rotation(V(1, 0, 0), 90)
IN_ROLLER = {"wheel": App.Placement(V(0, 0, 1), App.Rotation()), "pin": App.Placement(V(0, 0, 2), App.Rotation(V(0, 0, 1), 30))}
ROLLERS = [App.Placement(V(20, 0, 10), TURN), App.Placement(V(-20, 6, 10), App.Rotation(V(0, 0, 1), 45))]
DAMPERS = [App.Placement(V(-4, -10, 0), App.Rotation()), App.Placement(V(12, 9, 0), App.Rotation(V(0, 0, 1), 180))]
BRACKET = 'partdown 2\npart "Bracket" {\n  param w: length = 12\n  sketch s on xy { base = rect(w, 6) }\n  foot = extrude(s, 9)\n' \
          "  frame seat = place(z: [0, 0, 1], origin: [0, 0, 9], x: [1, 0, 0])\n}\n"  # fmt: skip


def write(path, plate=PLATE, rollers=ROLLERS, wheel=WHEEL, sheet=False):
    """The assembly as a STEP file."""
    import Import

    doc = App.newDocument("Out", "Out", True, True)
    top = doc.addObject("App::Part", "Top")
    top.Label = "Trolley"

    def part(name, shape, home, place):
        obj = doc.addObject("Part::Feature", "One")
        obj.Label, obj.Shape, obj.Placement = name, shape, place
        home.addObject(obj)
        return obj

    part("Base Plate", plate, top, App.Placement())
    roller = doc.addObject("App::Part", "Roller")
    roller.Label = "Roller"
    part("Wheel", wheel, roller, IN_ROLLER["wheel"])
    part("Pin, 4 mm", PIN, roller, IN_ROLLER["pin"])
    roller.Placement = rollers[0]
    top.addObject(roller)
    damper = part("Damper", Part.makeCompound(DAMPER), top, DAMPERS[0])
    for thing, place in [(roller, place) for place in rollers[1:]] + [(damper, DAMPERS[1])]:
        copy = doc.addObject("App::Link", "Again")
        copy.LinkedObject, copy.Label, copy.LinkTransform = thing, thing.Label, False
        copy.Placement = place
        top.addObject(copy)
    if sheet:
        part("Skin", SHEET, top, App.Placement())
    doc.recompute()
    Import.export([top], path)
    App.closeDocument(doc.Name)
    return path


def wanted(plate=PLATE, rollers=ROLLERS, wheel=WHEEL):
    """{the name of a part in a design: its solid}"""
    out = {"base_plate": plate}
    for k, place in enumerate(rollers):
        name = "[%d]" % k if k else ""
        out["wheel" + name] = put(wheel, place.multiply(IN_ROLLER["wheel"]))
        out["pin_4_mm" + name] = put(PIN, place.multiply(IN_ROLLER["pin"]))
    for k, place in enumerate(DAMPERS):
        for n, shape in enumerate(DAMPER):
            i = 2 * k + n
            out["damper" + ("[%d]" % i if i else "")] = put(shape, place)
    return out


def put(shape, place):
    return shape.transformed(place.toMatrix(), True)


def files(folder, lines, step=True, **options):
    """A design in a folder: an assembly of these lines, a part and the STEP file."""
    os.makedirs(folder, exist_ok=True)
    text = 'partdown 2\nassembly "Rig" {\n%s\n}\n' % "\n".join("  " + line for line in lines)
    for name, content in (("rig.asm", text), ("bracket.part", BRACKET)):
        with open(os.path.join(folder, name + ".txt"), "w", encoding="utf-8") as out:
            out.write(content)
    if step:
        write(os.path.join(folder, "trolley.step"), **options)
    return folder


def shapes(doc):
    """{the mark of each part in the design: its solid, where it stands}"""
    from fission180 import bodies, components
    from fission180.partdown import store

    out = {}
    for key, obj in store.marked(doc):
        if components.is_component(obj) and "#" in key:
            here = [b for b in components.bodies_in(doc, obj) if b.Shape.Solids]
            if len(here) == 1:
                out[key + ("" if key not in out else ", a second time")] = bodies.global_shape(here[0])
    return out


def stand(what, doc, line, names, place=None, only=None):
    """The parts of the line `line` are those of `names` {name: solid}, where the file has them (moved by `place`)."""
    got = {key.split("#", 1)[1]: shape for key, shape in shapes(doc).items() if key.startswith("trolley.step@%s#" % line)}
    names = {k: v for k, v in names.items() if only is None or k in only}
    if not say(sorted(got) == sorted(names), "%s: its parts %s" % (what, sorted(got))):
        return
    off = {k: apart(got[k], shape if place is None else put(shape, place)) for k, shape in names.items()}
    say(max(off.values()) < 1e-3, "%s: each is its solid, in its place %s" % (what, {k: round(v, 4) for k, v in off.items() if v > 1e-3}))


def whole():
    from fission180 import bodies, components, instances

    with tempfile.TemporaryDirectory(prefix="fission180-") as top:
        doc, report = comes_in(files(os.path.join(top, "rig"), ['use all = assembly("trolley.step")']))
        say(report["ok"], "the whole file %s" % [f["reason"] for f in report["findings"]])
        stand("the whole file", doc, "all", wanted())
        labels = sorted(c.Label for c in components.list_components(doc) if not instances.is_instance(c))
        say(labels == sorted(["All", "Base Plate", "Wheel", "Pin, 4 mm", "Damper", "Damper 2"]), "named as in the file %s" % labels)
        copies = [c for c in components.list_components(doc) if instances.is_instance(c)]
        say(len(copies) == 4, "copies are linked copies %s" % [c.Label for c in copies])
        say(doc.UndoNames == ["Open Partdown design"], "one step to undo %s" % doc.UndoNames)
        file = os.path.join(top, "saved.FCStd")
        doc.saveAs(file)
        doc.undo()
        say(not doc.Objects, "one Undo takes all of it back")
        close()
        doc = App.openDocument(file)
        doc.recompute()
        stand("saved and opened", doc, "all", wanted())
        say(all(bodies.alive(o) and "Invalid" not in o.State for o in doc.Objects), "nothing in it has failed")
        close()


def painted(path, one, two):
    """A STEP file of a cube in one color, and another one with a color of its own on its last face."""
    import Import

    doc, rows = App.newDocument("Out", "Out", True, True), []
    for name, colors in (("Cube", [one] * 6), ("Die", [one] * 5 + [two])):
        obj = doc.addObject("Part::Feature", "One")
        obj.Label, obj.Shape = name, Part.makeBox(5, 5, 5)
        rows.append((obj, [color + (0.0,) for color in colors]))
    doc.recompute()
    Import.export(rows, path)
    App.closeDocument(doc.Name)


def colors():
    from fission180 import appearance

    def looks(doc):
        out = {}
        for body in [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]:
            found = appearance.get(body)
            out[body.getParentGeoFeatureGroup().Label] = [appearance.hex_color(found["body"] or (0, 0, 0)).lower()] + [
                appearance.hex_color(face["look"]).lower() for face in found["faces"]]
        return out

    red, blue, green = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0)
    with tempfile.TemporaryDirectory(prefix="fission180-") as top:
        folder = files(os.path.join(top, "rig"), ['use box = assembly("dice.step")'], step=False)
        painted(os.path.join(folder, "dice.step"), red, blue)
        doc, _report = comes_in(folder)
        say(looks(doc) == {"Cube": ["#ff0000"], "Die": ["#ff0000", "#0000ff"]}, "the colors of the file, on a face too %s" % looks(doc))
        painted(os.path.join(folder, "dice.step"), red, green)
        report = up_to_date(doc, folder)
        say(report["ok"] and looks(doc) == {"Cube": ["#ff0000"], "Die": ["#ff0000", "#00ff00"]}, "other colors in the file %s" % looks(doc))
        close()


def chosen():
    """only, without, replace, and two lines that move the same file."""
    lines = ['use most = assembly("trolley.step", without: [damper, wheel[1]], replace: [base_plate: part("bracket.part", w: 20)])',
             'use rest = assembly("trolley.step", only: [damper[2], wheel])',
             "frame up = place(z: [0, 0, 1], origin: [0, 0, 50], x: [0, 1, 0])",
             "joint lift = fixed(up, rest.world, same_way: true)",
             'use one = part("bracket.part")',
             "joint axle = revolute(most.base_plate.seat, one.seat)",
             'use far = assembly("trolley.step", only: [pin_4_mm[1]], replace: [pin_4_mm[1]: part("bracket.part")])',
             "joint away = fixed(most.up, far.up, offset_a: place(z: [0, 0, 1], origin: [100, 0, 0], x: [1, 0, 0]))"]  # fmt: skip
    foot = lambda w: Part.makeBox(w, 6, 9, V(-w / 2, -3, 0))  # noqa: E731
    with tempfile.TemporaryDirectory(prefix="fission180-") as top:
        doc, report = comes_in(files(os.path.join(top, "rig"), lines))
        say(report["ok"], "some of the parts %s" % [f["reason"] for f in report["findings"]])
        all_ = wanted()
        stand("without and replace", doc, "most", dict({k: all_[k] for k in ("wheel", "pin_4_mm", "pin_4_mm[1]")}, base_plate=foot(20)))
        raised = App.Placement(V(0, 0, 50), App.Rotation(V(0, 0, 1), 90))
        stand("only, raised by a joint", doc, "rest", all_, raised, ("damper[2]", "wheel", "wheel[1]"))
        got = shapes(doc)
        say(apart(got["rig.asm#one"], put(foot(12), App.Placement(V(0, 0, 18), App.Rotation(V(1, 0, 0), 180)))) < 1e-3,
            "a joint on a part that stands instead of another one")
        away = App.Placement(V(0, 100, 100), App.Rotation(V(0, 1, 0), 180))  # (100 along the x of `up`, and face to face)
        stands = away.multiply(ROLLERS[1]).multiply(IN_ROLLER["pin"])
        say(apart(got["trolley.step@far#pin_4_mm[1]"], put(foot(12), stands)) < 1e-3, "two STEP files on one frame that both have")
        say(report["joints"] == 3, "the joints are there")
        close()


def refusals():
    cases = [('use a = assembly("trolley.step", only: [axle])', "Its parts: base_plate, wheel, pin_4_mm, damper, skin."),
             ('use a = assembly("trolley.step", without: [wheel[2]])', "has 2 of wheel"),
             ('use a = assembly("other.step")', "other.step did not come along"),
             ('use a = assembly("cat.stl")', "only .part, .asm and STEP files"),
             ('use a = part("trolley.step")', 'use it with assembly("trolley.step")'),
             ('use a = assembly("trolley.step")', "skin in trolley.step is a surface")]  # fmt: skip
    from fission180.partdown import intake

    with tempfile.TemporaryDirectory(prefix="fission180-") as top:
        folder = files(os.path.join(top, "rig"), [], sheet=True)
        for line, why in cases:
            files(folder, ['use one = part("bracket.part")', line], step=False)
            _read, result = intake.look(folder)
            said = [f["reason"] for f in result["findings"] if f["level"] != "note"]
            say(len(said) == 1 and why in said[0], "refused: %s %s" % (line, said))
        files(folder, ['use one = part("bracket.part")', 'use a = assembly("trolley.step", only: [wheel], mirror: yz)'], step=False)
        doc, report = comes_in(folder)
        say(report["ok"], "only its mirror image %s" % [f["reason"] for f in report["findings"]])
        from fission180 import bodies, components
        from fission180.partdown import store

        there = next(o for key, o in store.marked(doc) if key == "rig.asm#a")
        got = [bodies.global_shape(b) for b in components.bodies_in(doc, there, recursive=True)]
        want = [wanted()[k].mirror(V(), V(1, 0, 0)) for k in ("wheel", "wheel[1]")]
        off = [min(apart(a, b) for b in want) for a in got]
        say(len(got) == 2 and max(off) < 1e-3, "... each wheel where the mirror shows it %s" % off)
        files(folder, ['use one = part("bracket.part")', 'use a = assembly("trolley.step")'], step=False)
        doc, report = comes_in(folder)
        say(len(shapes(doc)) == 10 and not report["failed"], "and the rest comes in %d" % len(shapes(doc)))
        close()


def updated():
    with tempfile.TemporaryDirectory(prefix="fission180-") as top:
        lines = ['use some = assembly("trolley.step", without: [damper])']
        folder = files(os.path.join(top, "rig"), lines)
        doc, _report = comes_in(folder)
        nine = ("base_plate", "wheel", "pin_4_mm", "wheel[1]", "pin_4_mm[1]")
        names = lambda: sorted(o.Name for o in doc.Objects)  # noqa: E731
        before = names()
        say(not up_to_date(doc, folder)["changes"] and names() == before, "the same files: nothing to do")
        os.remove(os.path.join(folder, "trolley.step"))
        report = up_to_date(doc, folder)
        say(not report["changes"] and names() == before, "without the STEP file: nothing to do %s" % [c["say"] for c in report["changes"]])
        files(folder, ['use some = assembly("trolley.step", without: [damper], replace: [wheel[1]: part("bracket.part")])'], step=False)
        report = up_to_date(doc, folder)
        say(report["ok"], "another part instead, still without the STEP file %s" % [(c["say"], c["why"]) for c in report["changes"] if not c["done"]])
        foot = Part.makeBox(12, 6, 9, V(-6, -3, 0))
        stand("another part instead", doc, "some", dict(wanted(), **{"wheel[1]": put(foot, ROLLERS[1].multiply(IN_ROLLER["wheel"]))}), only=nine)
        files(folder, ['use some = assembly("trolley.step")'], step=False)
        report = up_to_date(doc, folder)
        left = [c["why"] for c in report["changes"] if not c["done"]]
        say(not report["ok"] and any("trolley.step is needed again and did not come along" in (why or "") for why in left),
            "a part that needs the file: that is said %s" % left)
        moved = [ROLLERS[0], App.Placement(V(-25, 0, 12), TURN)]
        wide = Part.makeCylinder(9, 5).cut(Part.makeCylinder(2, 5))
        files(folder, ['use some = assembly("trolley.step")'], rollers=moved, wheel=wide)
        report = up_to_date(doc, folder)
        say(report["ok"], "a changed STEP file %s" % [(c["say"], c["why"]) for c in report["changes"] if not c["done"]])
        stand("a changed STEP file", doc, "some", wanted(rollers=moved, wheel=wide))
        say(not up_to_date(doc, folder)["changes"], "and then nothing to do")
        close()


def by_hand():
    """A part that a person moved stays there when the STEP file has it elsewhere; the text and the path as an AI gives them."""
    from fission180 import transactions
    from fission180.partdown import intake, store

    with tempfile.TemporaryDirectory(prefix="fission180-") as top:
        path = write(os.path.join(top, "trolley.step"))
        texts = {"rig.asm": 'partdown 2\nassembly "Rig" {\n  use some = assembly("trolley.step", only: [wheel, pin_4_mm])\n}\n'}
        read, result = intake.look(texts, None, path)
        doc = App.newDocument("Texts")
        with transactions.undo_step(doc, "Open Partdown design"):
            report, _made = intake.build(doc, read, result)
        four = ("wheel", "wheel[1]", "pin_4_mm", "pin_4_mm[1]")
        say(report["ok"], "texts and the path of the STEP file %s" % [f["reason"] for f in report["findings"]])
        stand("texts and a path", doc, "some", wanted(), only=four)
        mine = next(o for key, o in store.marked(doc) if key == "trolley.step@some#wheel[1]")
        mine.Placement = App.Placement(V(0, 0, 90), App.Rotation())
        doc.recompute()
        moved = [App.Placement(V(22, 0, 10), TURN), App.Placement(V(-25, 0, 12), TURN)]
        found = intake.compare(doc, intake.with_step({"files": texts}, write(path, rollers=moved)))
        with transactions.undo_step(doc, "Update from Partdown"):
            report = intake.bring_up(doc, found)
        said = [f["reason"] for f in report["findings"]]
        say(len(said) == 1 and "you put it elsewhere, and it stays there" in said[0], "what a person moved is said %s" % said)
        there = dict(wanted(rollers=moved), **{"wheel[1]": put(WHEEL, mine.Placement)})
        stand("the others go where the file has them", doc, "some", there, only=four)
        doc.undo()
        close()


def main():
    ran("step parts", whole, colors, chosen, refusals, updated, by_hand)
