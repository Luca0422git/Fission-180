# SPDX-License-Identifier: LGPL-2.1-or-later
"""A plate with a hole in rows and columns (Fission 180's own pattern) and a chamfer on the rims of one to three of the
holes, at times with a step without element names between them: other numbers and distances in the same session, after
saving and opening again, and after an Undo. The rims have to be the ones of the same copies, or the step in error."""

import os
import tempfile

import FreeCAD as App

import block_designs as designs

from fission180 import doc_epoch
from Fission180Tests.headless import patterns_construct_hunt_check as patterns
from Fission180Tests.headless import picks_renumbered_check as renumbered

doc_epoch.install()
rnd = designs.rnd
COUNTS, DISTANCES = ("Quantity", "Quantity 2"), ("Spacing", "Spacing 2")


def rim(shape, copy):
    """The upper rim of the hole of `copy` (column, row)."""
    middle = App.Vector(20 + 20 * copy[0], 20 + 20 * copy[1], 10)
    for number, edge in enumerate(shape.Edges, 1):
        round_ = edge.Curve.TypeId == "Part::GeomCircle" and abs(edge.Curve.Radius - 1) < 1e-6
        if round_ and (edge.Curve.Center - middle).Length < 1e-3:
            return "Edge%d" % number
    raise ValueError("no hole for %s" % (copy,))


def picked(step):
    """(the middles of the rims it is on, in error?)"""
    source, subs = step.Base
    places = []
    for sub in subs:
        if sub.startswith("?"):
            places.append("lost")
        else:
            middle = source.Shape.getElement(sub).CenterOfMass
            places.append(str((round(middle.x, 2), round(middle.y, 2))))
    return sorted(places), "Invalid" in step.State


def set_(doc, row, change):
    for label, number in change:
        patterns.parameters.set_model(doc, patterns._row(doc, row, label), str(number))
    doc.recompute()


def result(way, nameless, counts, copies, changes, undone):
    """What the chamfer is on at the start and after each of the changes."""
    designs.close_all()
    doc = App.newDocument("Plate")
    doc.UndoMode = 1
    body = patterns._box(doc, "Plate", 200, 100, 10)
    hole = patterns._hole(body, 20, 20, 1, 10)
    along = dict(direction2=(patterns._origin(body, "Y_Axis"), ""), quantity2=counts[1], distance2=20.0)
    row = last = patterns._linear(body, hole, quantity=counts[0], **along)
    doc.recompute()
    if nameless:
        last = body.newObject("PartDesign::FeaturePython", "Plain")
        renumbered.Nameless(last)
        last.BaseFeature = row
        body.Tip = last
        doc.recompute()
    chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
    chamfer.Size = 0.5
    chamfer.Base = (last, [rim(last.Shape, copy) for copy in copies])
    doc.recompute()
    doc.recompute()
    got = [picked(chamfer)]
    if way == "opened again":
        name = row.Name
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "Plate.FCStd")
            doc.saveAs(path)
            App.closeDocument(doc.Name)
            doc = App.openDocument(path)
        row, chamfer = doc.getObject(name), doc.getObject("Chamfer")
    if way == "after an undo":
        doc.openTransaction("Quantity")
        set_(doc, row, undone)
        doc.commitTransaction()
        doc.undo()
        doc.recompute()
        if picked(chamfer) != got[0]:
            designs.fault("not as before: undo", counts, copies, undone, got[0], picked(chamfer))
    for change in changes:
        set_(doc, row, change)
        got.append(picked(chamfer))
    return got


def check(way, got, counts, copies, changes, info):
    """Each rim is where its copy is now; one that is gone makes an error."""
    now = dict(zip(COUNTS + DISTANCES, counts + (20, 20)))
    for number, (places, red) in enumerate(got):
        if number:
            now.update(changes[number - 1])
        there = {
            str((20.0 + column * now["Spacing"], 20.0 + row * now["Spacing 2"]))
            for column, row in copies
            if column < now["Quantity"] and row < now["Quantity 2"]
        }
        designs.Tally.compared += 1
        if [place for place in places if place != "lost" and place not in there]:
            designs.fault("on another copy", way, info, "after change", number, places, "right", sorted(there))
            return
        if not red and there - set(places):
            designs.fault("a copy left out without a word", way, info, "after change", number, places, sorted(there))
            return


def case(number):
    counts = rnd.randint(2, 5), rnd.randint(2, 3)
    every = [(column, row) for column in range(counts[0]) for row in range(counts[1])]
    copies = rnd.sample(every, rnd.randint(1, min(3, len(every))))
    changes = []
    for _ in range(2):
        change = [(rnd.choice(COUNTS), rnd.randint(2, 5))]
        if rnd.random() < 0.5:
            change.append((rnd.choice(DISTANCES), rnd.choice([10, 20, 40, 15])))
        changes.append(change)
    nameless = rnd.random() < 0.6
    undone = [(rnd.choice(COUNTS), rnd.randint(2, 5))]
    info = number, "nameless step" if nameless else "", counts, copies, changes, undone
    all_got = {}
    for way in ("in one session", "opened again", "after an undo"):
        all_got[way] = result(way, nameless, counts, copies, changes, undone)
        check(way, all_got[way], counts, copies, changes, info)
    if all_got["in one session"] != all_got["opened again"]:
        designs.fault("other after opening again", info, all_got["in one session"], all_got["opened again"])


if __name__ == "__main__":
    designs.leave(lambda: designs.each_case(case))
