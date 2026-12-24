# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a person made in a design that came from Partdown files is still there after an update, in FreeCAD without a
window. Run by Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown
keeps done <n>".

- the whole way: import, numbers changed in the text and by hand, a sketch and a step of one's own, update, save, close,
  open, update again: nothing to do
- a line that is gone while something of the person's stands on it: kept, told, and told again the next time
- joints: a range, a place, a name and a joint origin that were changed by hand
- title, color and material; steps that were taken out or drawn on by hand; both sides changed: each choice"""

import os
import tempfile

import FreeCAD as App
import Part

from Fission180Tests.headless.partdown_build_check import V, _checks, fixture, own_bodies, say
from Fission180Tests.headless.partdown_update_check import brought, changed, like_fresh, looked, step, told, update, used

BENCH = {
    "bench.asm": """partdown 2
assembly "Bench" {
  use rail = part("rail.part")
  use cart = part("cart.part")
  joint run = prismatic(rail.top, cart.under, at: 5 mm, limit: 0..40 mm, same_way: true)
  use knob = part("knob.part")
  joint spin = revolute(cart.side, knob.back, limit: -90..90 deg, same_way: true)
}
""",
    "rail.part": """partdown 2
part "Rail" {
  color "#336699"
  material "PLA"
  param long: length = 80 in 40..200 "How long it is"
  sketch flat on yz { edge = rect(20, 6) }
  bar = extrude(flat, long)
  frame top = place(x: [0, 1, 0], z: [1, 0, 0], origin: [20, 0, 3])
}
""",
    "cart.part": """partdown 2
part "Cart" {
  param tall: length = 10 in 4..30 "Over the rail"
  sketch flat on xy { edge = rect(18, 18) }
  block = extrude(flat, tall)
  sketch drill on xy(tall) { hole = circle(d: 5) }
  bore = cut(drill, depth: 4)
  soft = fillet(edges(block.sides), 1)
  frame under = place(x: [0, 1, 0], z: [1, 0, 0], origin: [0, 0, 0])
  frame side = place(x: [0, 1, 0], z: [1, 0, 0], origin: [9, 0, 5])
}
""",
    "knob.part": """partdown 2
part "Knob" {
  param d: length = 8 "Across"
  sketch round on yz { edge = circle(d: d) }
  body = extrude(round, 6)
  frame back = place(x: [0, 1, 0], z: [1, 0, 0], origin: [0, 0, 0])
}
""",
}


def bench():
    from fission180 import transactions
    from fission180.partdown import intake

    doc = App.newDocument("Bench")
    doc.UndoMode = 1
    source, result = intake.look(BENCH)
    with transactions.undo_step(doc, "Import Partdown"):
        report, _made = intake.build(doc, source, result)
    say(report["ok"], "the bench: %s %s" % (report["failed"], [f["reason"] for f in report["findings"]]))
    return doc


def close(doc):
    App.closeDocument(doc.Name)


def what(found):
    return [(c["do"], c["key"], c["path"]) for c in found["changes"]]


def whole_way():
    """The acceptance test of the update."""
    from fission180 import bodies, parameters

    texts = fixture()
    doc = brought(texts)
    base = own_bodies(used(doc)["base"])[0]
    front = step(doc, "sign.part#front")
    front.setDatum([c.Name for c in front.Constraints].index("plate_width"), App.Units.Quantity("34 mm"))
    mine = base.newObject("Sketcher::SketchObject", "MySketch")
    mine.Label = "My sketch"
    mine.AttachmentSupport = [(base.Origin.OriginFeatures[3], "")]
    mine.MapMode = "FlatFace"
    mine.addGeometry(Part.Circle(V(-18, 6, 0), V(0, 0, 1), 2))
    pad = base.newObject("PartDesign::Pad", "MyStep")
    pad.Label = "My peg"
    pad.Profile = mine
    pad.Length = 20
    doc.recompute()
    before = (mine.Geometry[0].Center, mine.Geometry[0].Radius, pad.Length.Value, base.Tip.Name)
    say(before[3] == "MyStep" and pad.isValid(), "a sketch and a step of one's own stand on the plate")
    fresh = changed(texts, ("base.part", "= 60 in", "= 66 in"), ("sign.part", "[9, tall - 1]", "[9, tall - 2.2]"))
    report = update(doc, fresh)
    kinds = sorted((c["do"], c["key"], c["done"]) for c in report["changes"])
    say(kinds == [("keep", "sign.part#front", True), ("set", "base.part#wide", True), ("set", "sign.part#front", True)]
        and report["ok"] and not report["again"], "the parameter and the point come in, the width stays %s" % told(report))  # fmt: skip
    rows = {row["name"]: row["value"] for row in parameters.user_parameters(doc)}
    say(66 in [round(v, 6) for v in rows.values()], "the parameter is 66 %s" % rows)
    mine, pad = doc.getObject("MySketch"), doc.getObject("MyStep")
    after = (mine.Geometry[0].Center, mine.Geometry[0].Radius, pad.Length.Value, base.Tip.Name)
    say(after == before and mine.Label == "My sketch" and pad.Label == "My peg", "one's own sketch and step are as they were")
    fresh_words = changed(fresh, ("sign.part", "rect(30,", "rect(34,"))
    like_fresh(doc, fresh_words, "the whole way", but=("base",))
    other = brought(fresh_words)
    peg = Part.makeCylinder(2, 20, V(-18, 6, 0))
    wanted = bodies.global_shape(own_bodies(used(other)["base"])[0]).fuse(peg)
    close(other)
    App.setActiveDocument(doc.Name)
    gap = abs(bodies.global_shape(base).Volume - wanted.Volume)
    say(gap < 2e-3, "the plate has its new width and the peg (%.5f mm3 off)" % gap)

    path = os.path.join(tempfile.mkdtemp(prefix="fission180-"), "stand.FCStd")
    doc.saveAs(path)
    close(doc)
    doc = App.openDocument(path)
    found = looked(doc, fresh)
    say(what(found) == [("keep", "sign.part#front", "shapes.plate.width")], "saved, opened, the same files: nothing to do %s"
        % [c["say"] for c in found["changes"]])  # fmt: skip
    report = update(doc, changed(fresh, ("base.part", "= 66 in", "= 62 in")))
    say(report["ok"] and [c["do"] for c in report["changes"]].count("set") == 1, "... and another number comes in %s" % told(report))
    close(doc)
    os.remove(path)
    os.rmdir(os.path.dirname(path))


def standing():
    """A line that is gone, with something of the person's on it."""
    doc = bench()
    body = next(o for o in doc.Objects if getattr(o, "Fission180Partdown", "") == "cart.part")
    mine = body.newObject("PartDesign::Chamfer", "Mine")
    fillet = step(doc, "cart.part#soft")
    top = max(range(len(fillet.Shape.Faces)), key=lambda i: fillet.Shape.Faces[i].CenterOfMass.z)
    mine.Base = (fillet, ["Face%d" % (top + 1)])
    mine.Size = 0.4
    doc.recompute()
    say(mine.isValid() and body.Tip.Name == "Mine", "a chamfer of one's own on the last step")
    less = changed(BENCH, ("cart.part", "  soft = fillet(edges(block.sides), 1)\n", ""),
                   ("knob.part", "= 8 ", "= 9 "))  # fmt: skip
    for time in ("told", "told again the next time"):
        report = update(doc, less)
        gone = [c for c in report["changes"] if c["key"] == "cart.part#soft"]
        say(len(gone) == 1 and gone[0]["do"] == "blocked" and gone[0]["done"] is False and "Mine" in str(gone[0]["say"]),
            "%s: %s" % (time, told(report)))  # fmt: skip
        say(step(doc, "cart.part#soft").isValid() and doc.getObject("Mine").isValid(), "... it stays, and what stands on it")
        say(all(c["done"] for c in report["changes"] if c not in gone), "... the rest comes in")
    from fission180 import bodies

    bodies.remove_step(doc.getObject("Mine"))
    doc.recompute()
    report = update(doc, less)
    say(report["ok"] and [c["do"] for c in report["changes"]] == ["remove"] and "cart.part#soft" not in _marks(doc),
        "without it the line goes %s" % told(report))  # fmt: skip
    say(not looked(doc, less)["changes"], "... and then nothing is left to do")
    close(doc)


def _marks(doc):
    from fission180.partdown import store

    return set(store.by_key(doc))


def joints_by_hand():
    """Ranges, places and origins of joints that a person changed."""
    from fission180 import joints
    from fission180.partdown import telling

    doc = bench()
    run, spin = step(doc, "bench.asm#run"), step(doc, "bench.asm#spin")
    say(joints.limits(run)["slide"]["max"] == 40 and abs(joints.value(run)[1] - 5) < 1e-6, "the cart stands at 5 of 40")
    cart, knob = (used_(doc, name).getGlobalPlacement() for name in ("cart", "knob"))
    say((cart.Base - V(25, 0, 3)).Length < 1e-6 and cart.Rotation.Angle < 1e-6 and (knob.Base - V(34, 0, 8)).Length < 1e-6,
        "... with its bore up, and the knob on its side %s %s" % (cart, knob.Base))  # fmt: skip
    joints.set_limits(run, slide={"min": 0, "max": 30, "rest": None})
    joints.drive(run, slide=12)
    joints.set_limits(spin, angle={"min": None, "max": None, "rest": None})
    spin.Label = "Turning knob"
    doc.recompute()
    found = looked(doc, BENCH)
    say(what(found) == [("keep", "bench.asm#run", "limits.z"), ("keep", "bench.asm#run", "at.z"),
                        ("keep", "bench.asm#spin", "limits.turn")]
        or sorted(what(found)) == sorted([("keep", "bench.asm#run", "limits.z"), ("keep", "bench.asm#run", "at.z"),
                                          ("keep", "bench.asm#spin", "limits.turn")]),
        "what was changed by hand is read back %s" % [c["say"] for c in found["changes"]])  # fmt: skip

    # the file changes the frame of one joint and the range of the other: only that
    fresh = changed(BENCH, ("cart.part", "origin: [9, 0, 5]", "origin: [9, 2, 6]"), ("bench.asm", "limit: 0..40", "limit: 0..50"))
    report = update(doc, fresh)
    run, spin = step(doc, "bench.asm#run"), step(doc, "bench.asm#spin")
    clash = [c for c in report["changes"] if c["do"] == "conflict"]
    say([(c["key"], c["path"], c["held"], c["says"]) for c in clash]
        == [("bench.asm#run", "limits.z", "0 mm to 30 mm", "0 mm to 50 mm")], "a range changed on both sides is asked %s"
        % [(c["key"], c["path"], c["held"], c["says"]) for c in clash])  # fmt: skip
    say(joints.limits(run)["slide"]["max"] == 30 and abs(joints.value(run)[1] - 12) < 1e-6, "... and stays, the cart too")
    say(joints.limits(spin)["angle"]["max"] is None and spin.Label == "Turning knob", "the moved joint keeps its range and name %s"
        % spin.Label)  # fmt: skip
    knob = used_(doc, "knob")
    at = knob.getGlobalPlacement().Base
    say((at - V(32 + 9, 2, 3 + 6)).Length < 1e-6, "the knob is on its new place, on the cart where that was put %s" % at)
    doc.recompute()
    say(not [o.Label for o in doc.Objects if "Invalid" in o.State], "nothing is broken")
    report = update(doc, fresh)
    say([c["do"] for c in report["changes"]] == ["keep"] * 3, "the same again: nothing %s" % told(report))
    report = update(doc, fresh, {telling.ident(clash[0]): "file"})
    say(joints.limits(step(doc, "bench.asm#run"))["slide"]["max"] == 50, "chosen afterwards: the file's range %s" % told(report))

    # a joint origin that a person moved: a change of the frame it came from does not put it back
    side = step(doc, "bench.asm#spin.standing")
    joints._set_json(side, joints.PROPS["offset"], dict(joints.offsets(side), y=4.0))
    joints.place_joint_origin(side)
    doc.recompute()
    before = side.getGlobalPlacement().Base
    report = update(doc, changed(fresh, ("cart.part", "origin: [9, 2, 6]", "origin: [9, 1, 6]")))
    side = step(doc, "bench.asm#spin.standing")
    say((side.getGlobalPlacement().Base - before).Length < 1e-6 and "you put it elsewhere" in str(report["findings"]),
        "a joint origin that was moved by hand stays, and that is said %s" % [f["reason"] for f in report["findings"]])  # fmt: skip
    close(doc)


def used_(doc, name):
    return step(doc, "bench.asm#%s" % name)


def words():
    """Title, color and material."""
    from fission180 import appearance, material
    from fission180.partdown import telling

    doc = bench()
    rail = step(doc, "rail.part")
    home = used_(doc, "rail")
    home.Label = "My rail"
    appearance.set_body(rail, appearance.custom((1.0, 0.0, 0.0)), keep_faces=True)
    doc.recompute()
    found = looked(doc, BENCH)
    say(sorted(what(found)) == [("keep", "rail.part", "color"), ("keep", "rail.part", "title")], "told as kept %s"
        % [c["say"] for c in found["changes"]])  # fmt: skip
    fresh = changed(BENCH, ("rail.part", "#336699", "#00aa00"), ("rail.part", 'material "PLA"', 'material "PETG"'),
                    ("cart.part", 'part "Cart"', 'part "Slider"'))  # fmt: skip
    report = update(doc, fresh)
    color = [c for c in report["changes"] if c["path"] == "color"]
    say(color[0]["do"] == "conflict" and color[0]["held"] == "#ff0000" and color[0]["says"] == "#00aa00", "the color is asked")
    say(appearance.hex_color(appearance.get(rail)["body"]).lower() == "#ff0000" and home.Label == "My rail", "... and stays")
    say(material.key_of(rail) == "pet" and used_(doc, "cart").Label == "Slider", "the others come in %s %s"
        % (material.key_of(rail), used_(doc, "cart").Label))  # fmt: skip
    say([c["do"] for c in looked(doc, fresh)["changes"]] == ["keep", "keep"], "then only what is one's own differs")
    update(doc, fresh, {telling.ident(color[0]): "file"})
    say(appearance.hex_color(appearance.get(rail)["body"]).lower() == "#00aa00", "the file's color, when it is chosen")
    close(doc)


def main():
    import traceback

    for check in (whole_way, standing, joints_by_hand, words):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc().replace("\n", " | ")[-1200:]))
    print("partdown keeps done %d" % _checks["n"], flush=True)
