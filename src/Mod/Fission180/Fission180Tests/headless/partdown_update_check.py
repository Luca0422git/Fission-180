# SPDX-License-Identifier: LGPL-2.1-or-later
"""Runs INSIDE real FreeCAD (freecadcmd): a changed Partdown file is brought into the design that was made from it and
worked on by hand since. What must come out is what a fresh import of the text with both changes gives.

Prints "partdown OK|BAD <what>" lines and "partdown update done <how many>"."""

import traceback

import FreeCAD as App
import Part

from Fission180Tests.headless.partdown_build_check import V, fixture, off, own_bodies

SEEN = []


def say(ok, what):
    SEEN.append(ok)
    print("partdown %s %s" % ("OK" if ok else "BAD", what), flush=True)
    return ok


def brought(texts):
    from fission180.partdown import design, plan

    doc = App.newDocument("Update")
    doc.UndoMode = 1
    source = {"files": dict(texts), "main": "main.asm", "left_out": []}
    report = design.bring_in(doc, source, plan.make(source))
    say(report["ok"], "the import: %s %s" % (report["failed"], [f["reason"] for f in report["findings"]]))
    return doc


def changed(texts, *changes):
    out = dict(texts)
    for file, old, new in changes:
        assert out[file].count(old) == 1, (file, old)
        out[file] = out[file].replace(old, new)
    return out


def step(doc, key):
    from fission180.partdown import now

    return now.objects(doc)[key]


def used(doc):
    """{use: component} of the design."""
    from fission180.partdown import now, plan, store

    kept = store.read(store.stores(doc)[-1])
    whole = plan.make({"files": kept["files"], "main": "main.asm", "left_out": []})
    made = now.objects(doc)
    return {use["id"]: made.get(use["key"]) for use in whole["assemblies"][-1]["uses"]}


def like_fresh(doc, texts, words, but=()):
    """Every part has the shape and the place that a fresh import of these files gives it."""
    from fission180 import bodies

    here, other = used(doc), brought(texts)
    there = used(other)
    say(sorted(here) == sorted(there), "%s: the same parts %s" % (words, sorted(here)))
    for name in there:
        if name in but or here.get(name) is None:
            continue
        a, b = (bodies.global_shape(own_bodies(x)[0]) for x in (here[name], there[name]))
        gap = off(a, b)
        say(gap < 2e-3, "%s: %s is what a fresh import gives (%.5f mm3 off of %.2f)" % (words, name, gap, b.Volume))
    App.closeDocument(other.Name)
    App.setActiveDocument(doc.Name)


def looked(doc, texts):
    from fission180.partdown import intake

    return intake.compare(doc, {"files": dict(texts), "main": "main.asm", "left_out": []})


def update(doc, texts, choices=None):
    """choices: {telling.ident(change): "file" or "mine"}."""
    from fission180 import transactions
    from fission180.partdown import intake

    found = looked(doc, texts)
    with transactions.undo_step(doc, "Update from Partdown"):
        return intake.bring_up(doc, found, choices)


def told(report):
    return [(c["do"], c["key"], c["path"], c["done"], c["why"]) for c in report["changes"]]


def numbers():
    """PROMPT: a parameter and a point of a spline changed in the text, another dimension by hand, a sketch of one's own."""
    texts = fixture()
    doc = brought(texts)
    found = looked(doc, texts)["changes"]
    say(not found, "the same files again change nothing %s" % [c["say"] for c in found][:5])

    front = step(doc, "sign.part#front")
    at = [c.Name for c in front.Constraints].index("plate_width")
    front.setDatum(at, App.Units.Quantity("33 mm"))
    body = own_bodies(used(doc)["base"])[0]
    mine = body.newObject("Sketcher::SketchObject", "Mine")
    mine.addGeometry(Part.LineSegment(V(1, 2), V(7, 3)))
    doc.recompute()
    fresh = changed(texts, ("base.part", "= 60 in", "= 66 in"), ("sign.part", "[9, tall - 1]", "[9, tall - 1.7]"),
                    ("base.part", "width: 5)", "width: 4)"), ("base.part", "thick - 1.5", "thick - 2.5"))  # fmt: skip
    report = update(doc, fresh)
    for c in report["changes"]:
        print("partdown note", c["do"], c["done"], c["say"], c["why"])
    kinds = sorted(c["do"] for c in report["changes"])
    say(kinds == ["keep", "set", "set", "set", "set"] and report["ok"], "four numbers from the file, one stays %s" % told(report))
    say(not report["again"], "no part was made again %s" % report["again"])
    say(doc.getObject("Mine") is not None and len(mine.Geometry) == 1 and mine in body.Group, "a sketch of one's own stays")
    like_fresh(doc, changed(fresh, ("sign.part", "rect(30,", "rect(33,")), "numbers")

    from fission180.partdown import telling

    # both changed the same number: nobody's is lost, and the person decides
    both = changed(fresh, ("sign.part", "rect(30,", "rect(28,"))
    report = update(doc, both)
    clash = [c for c in report["changes"] if c["do"] == "conflict"]
    say(len(clash) == 1 and clash[0]["done"] is None, "changed on both sides: asked %s" % told(report))
    say(abs(front.Constraints[at].Value - 33) < 1e-6, "... and until then it stays as the person made it")
    doc.undo()
    report = update(doc, both, {telling.ident(clash[0]): "file"})
    say(report["ok"], "... decided for the file %s" % told(report))
    like_fresh(doc, both, "the file's number")
    App.closeDocument(doc.Name)


def lines():
    """Lines that come, go and change their form; the joints and the copies stay on the part."""
    texts = fixture()
    doc = brought(texts)
    count = len(doc.Objects)
    fresh = changed(texts,
                    ("base.part", "  soft_foot = chamfer(edges(plate.bottom, plate.sides), 0.6)\n", ""),
                    ("base.part", "  frame hinge", "  sketch mark on xy(thick) { dot = circle(d: 3, center: [22, 6]) }\n"
                     "  mark_hole = cut(mark, depth: 1)\n\n  frame hinge"),
                    ("foot.part", "circle(d: d) - circle(d: 3)", "rect(d, d, corner: 2) - circle(d: 3)"),
                    ("sign.part", "extrude(front, 2,", "extrude(front, 2.4,"))  # fmt: skip
    report = update(doc, fresh)
    say(report["ok"], "lines that came, went and changed %s" % [t for t in told(report) if not t[3]])
    say(set(report["again"]) == {"Pen stand base", "Rubber foot"}, "only their parts were made again %s" % report["again"])
    like_fresh(doc, fresh, "lines")
    doc.undo()
    doc.recompute()
    say(len(doc.Objects) == count, "one Undo takes the update back (%d objects of %d)" % (len(doc.Objects), count))
    like_fresh(doc, texts, "after Undo")

    # a step of one's own on the part: it is not made again, its numbers still change
    body = own_bodies(used(doc)["sign"])[0]
    fillet = body.newObject("PartDesign::Fillet", "Mine")
    fillet.Base = (body.Tip.BaseFeature or body.Tip, ["Edge1"]) if body.Tip is fillet else (body.Tip, ["Edge1"])
    fillet.Radius = 0.3
    doc.recompute()
    fresh = changed(texts, ("sign.part", "  frame hinge", "  sketch eye on xz(-2) { e = circle(d: 2, center: [-8, 12]) }\n"
                            "  eye_hole = cut(eye)\n  frame hinge"),
                    ("sign.part", "extrude(front, 2,", "extrude(front, 2.4,"))  # fmt: skip
    report = update(doc, fresh)
    bad = [c for c in report["changes"] if not c["done"]]
    say(len(bad) == 2 and all("by hand" in c["why"] for c in bad), "a step made by hand: told %s" % [c["why"] for c in bad])
    say(not [f for f in report["findings"] if f["level"] != "note"], "... the larger copy of the part has all of it %s"
        % [f["reason"] for f in report["findings"]])  # fmt: skip
    say(doc.getObject("Mine") is not None and abs(step(doc, "sign.part#board").Length.Value - 2.4) < 1e-6,
        "... it stays, and the new thickness is in")  # fmt: skip
    again = update(doc, fresh)
    say(sorted(c["do"] for c in again["changes"]) == ["add", "add"], "... and the next update tells it again %s" % told(again))
    App.closeDocument(doc.Name)


def places():
    """The assembly: a frame moves, a joint's range changes, a part comes and one goes."""
    from fission180 import joints
    from fission180.partdown import now

    texts = fixture()
    doc = brought(texts)
    fresh = changed(texts, ("base.part", "[wide / 2 - 8, -8])", "[wide / 2 - 11, -10])"),
                    ("main.asm", "limit: -80..20", "limit: -60..20"))  # fmt: skip
    report = update(doc, fresh)
    say(report["ok"], "a frame and a range changed %s" % told(report))
    like_fresh(doc, fresh, "places")
    fold = now.objects(doc)["main.asm#fold"]
    say(joints.limits(fold)["angle"]["min"] == -60, "the fold has its new range")
    less = changed(fresh, ("main.asm", "  joint back_foot_place = fixed(base.back_foot, back_foot.top)\n",
                           "  joint back_foot_place = fixed(base.back_foot, back_foot.top)\n"
                           '  use middle = part("foot.part", tall: 5)\n'
                           "  joint middle_place = fixed(base.hinge, middle.top)\n"),
                   ("main.asm", '  use foot_left = part("foot.part", mirror: yz)\n', ""),
                   ("main.asm", "  joint foot_left_place = fixed(base.left_foot, foot_left.top)\n", ""))  # fmt: skip
    report = update(doc, less)
    say(report["ok"], "one part more, one less %s" % told(report))
    like_fresh(doc, less, "other parts")
    App.closeDocument(doc.Name)


def main():
    for check in (numbers, lines, places):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc().replace("\n", " | ")[-900:]))
    print("partdown update done %d" % len(SEEN), flush=True)
