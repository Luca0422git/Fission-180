# SPDX-License-Identifier: LGPL-2.1-or-later
"""The box around the circuit board (fission180/electronics_enclosure.py), in real FreeCAD without a window; run by
Fission180Tests/unit/test_electronics_freecad.py. Prints "[Fission 180] electronics enclosure ok|BAD <what>" and "... done <n>".
The volumes are worked out by hand from the parameters."""

import math
import os
import re
import tempfile

import FreeCAD as App

from fission180 import electronics, parameters
from fission180 import electronics_board3d as b3d
from fission180 import electronics_enclosure as case
from fission180.ecad import board_ops, model
from fission180.ecad.parts import packages
from fission180.ecad.units import MM

from . import elec_board3d_check as bc

COUNT = [0]


def say(ok, what, seen=""):
    COUNT[0] += 1
    print("[Fission 180] electronics enclosure %s %s%s" % ("ok" if ok else "BAD", what, "" if ok else " (%s)" % (seen,)))
    return bool(ok)


def close(a, b, tol=1e-4):
    return abs(a - b) <= tol


def box(shape):
    b = shape.BoundBox
    return [round(v, 4) for v in (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)]


def inside(shape, x, y, z):
    return shape.isInside(App.Vector(x, y, z), 1e-6, True)


def scene(name="Boxed", mounts=True):
    """50 x 30 mm, 1.6 thick, a hole of 3.2 mm in each corner, a header of 4 pins 1 mm from the left edge, a resistor."""
    doc = bc.new_doc(name)
    design = model.new_design(name)
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 50 * MM, 30 * MM))
    if mounts:
        for n, (x, y) in enumerate(((4, 4), (46, 4), (46, 26), (4, 26))):
            board_ops.place_footprint(design, packages.make("MountingHole_M3_3.2mm"), x * MM, y * MM, reference="H%d" % (n + 1))
    board_ops.place_footprint(design, packages.make("PinHeader_1x04_2.54mm"), 2_270_000, 15 * MM, reference="J1")
    board_ops.place_footprint(design, packages.make("R_1206"), 25 * MM, 15 * MM, reference="R1")
    obj = electronics.create(doc, name, design=design)
    b3d.update(obj)
    return doc, obj


def halves(part):
    data = case._load(part)
    return [part.Document.getObject(data[name]).Shape for name in ("base", "lid")]


def value(part, name):
    return parameters.value_of(part.Document, "%s_%s" % (case._load(part)["prefix"], name))


def opening(part):
    """(base, lid): how much of the walls the header's cut-out takes away: 11.16 wide, 2 thick, from 1.1 to 10.64 high."""
    split = 1.6 + value(part, "Split")
    return 11.16 * (2 * (split - 1.1) - 1.5), 11.16 * 2 * (1.6 + 8.54 + 0.5 - split)


def by_hand(part, stands=4, cut=True):
    """The volumes with square corners."""
    v = {name: value(part, name) for name, _w, _d in case.VALUES}
    ring = 56 * 36 - 52 * 32
    base = 56 * 36 * v["Floor"] + ring * (v["Below"] + 1.6 + v["Split"]) - (54 * 34 - 52 * 32) * v["Lip"]
    base += stands * math.pi / 4 * (v["Standoff"] ** 2 - v["Screw"] ** 2) * v["Below"]
    thick = 1 - v["Gap"]
    lip = ((52 + 2 * thick) * (32 + 2 * thick) - 52 * 32) * (v["Lip"] - v["Gap"])
    lid = 56 * 36 * v["Lid"] + ring * (v["Above"] - v["Split"]) + lip
    if cut:
        a, b = opening(part)
        base, lid = base - a, lid - b - 11.16 * thick * (v["Lip"] - v["Gap"])
    return base, lid


def made():
    doc, obj = scene()
    names = list(doc.UndoNames)
    part = case.make(obj, {"Radius": 0})
    say(len(doc.UndoNames) == len(names) + 1 and doc.UndoNames[0] == "Create Enclosure", "one undo step", doc.UndoNames)
    say([value(part, n) for n in ("Below", "Above", "Split", "Standoff", "Screw")] == [3, 10, 4.27, 6, 2.5], "sizes worked out from the board",
        [value(part, n) for n in ("Below", "Above", "Split", "Standoff", "Screw")])  # fmt: skip
    base, lid = halves(part)
    want = by_hand(part)
    say(base.isValid() and lid.isValid() and len(base.Solids) == len(lid.Solids) == 1, "two whole solids", (len(base.Solids), len(lid.Solids)))
    say(close(base.Volume, want[0], 1e-3), "the base's volume", (base.Volume, want[0]))
    say(close(lid.Volume, want[1], 1e-3), "the lid's volume", (lid.Volume, want[1]))
    say(box(base) == [-3, -3, -5, 53, 33, 5.87] and box(lid) == [-3, -3, 4.52, 53, 33, 13.6], "where they stand", (box(base), box(lid)))
    board = [b for b in b3d.component(obj).Group if b.TypeId == "PartDesign::Body"][0].Shape
    others = [bc.shape_of(b3d.part_of(obj, fp.uid)) for fp in electronics.read(obj).board.footprints if b3d.part_of(obj, fp.uid)]
    meet = [a.common(b).Volume for a, b in [(base, lid), (base, board), (lid, board)] + [(h, o) for h in (base, lid) for o in others]]
    say(max(meet) < 1e-6, "nothing runs into anything", meet)
    say(inside(base, 4, 26, -5 + 1) and not inside(base, 4, 26, -1) and inside(base, 4 + 2, 26, -1), "a standoff under a mounting hole, with its screw hole")
    say(not inside(base, -2, 15, 3) and inside(base, -2, 15 - 6, 3) and not inside(lid, -2, 15, 8), "the cut-out beside the connector, not beyond")
    doc.undo()
    say(not case.enclosures(obj) and not [b for b in doc.findObjects("PartDesign::Body") if b.Label in ("Base", "Lid")], "undo takes it all away")
    say(not [n for n in parameters.user_names(doc) if n.startswith("Case")], "... the parameters too", parameters.user_names(doc))
    doc.redo()
    doc.recompute()
    part = case.enclosures(obj)[0]
    say(close(halves(part)[0].Volume, want[0], 1e-3), "redo brings it back", halves(part)[0].Volume)
    App.closeDocument(doc.Name)


def follows():
    doc, obj = scene("Moving")
    part = case.make(obj, {"Radius": 0})
    fp = board_ops.footprint(electronics.read(obj), "J1")
    names = list(doc.UndoNames)
    with electronics.edit(obj, "Move") as design:
        board_ops.move_to(design, fp.uid, fp.x, 12 * MM)
    base, lid = halves(part)
    say(len(doc.UndoNames) == len(names) + 1, "the board's edit and the box are one step", doc.UndoNames)
    say(not inside(base, -2, 30 - 12 + 5, 3) and inside(base, -2, 30 - 15 - 5, 3), "the connector 3 mm up: its cut-out too")
    say(close(base.Volume, by_hand(part)[0], 1e-3), "... as big as before", (base.Volume, by_hand(part)[0]))
    doc.undo()
    base, lid = halves(part)
    say(inside(base, -2, 30 - 12 + 5, 3) and not inside(base, -2, 30 - 15 - 5, 3), "undo: both back")
    with electronics.edit(obj, "Move") as design:
        board_ops.move_to(design, fp.uid, 20 * MM, 15 * MM)
    base, lid = halves(part)
    want = by_hand(part, cut=False)
    say(close(base.Volume, want[0], 1e-3) and close(lid.Volume, want[1], 1e-3), "away from the edge: no cut-out", (base.Volume, lid.Volume, want))
    with electronics.edit(obj, "Move") as design:
        board_ops.move_to(design, fp.uid, 25 * MM, 2_270_000, 90)
    base, lid = halves(part)
    say(close(base.Volume, by_hand(part)[0], 1e-3) and not inside(base, 25, 32, 3) and inside(base, -2, 15, 3), "at another edge, turned: the cut-out is there", (base.Volume, by_hand(part)[0]))
    with electronics.edit(obj, "Move") as design:
        board_ops.move_to(design, fp.uid, 25 * MM, -MM // 2, 90)
    base, lid = halves(part)
    pins = bc.shape_of(b3d.part_of(obj, fp.uid))
    say(not inside(base, 25, 32, 3) and inside(base, 25, -2, 3) and max(h.common(pins).Volume for h in (base, lid)) < 1e-6, "its middle over the edge: outwards, not into the board")
    with electronics.edit(obj, "Outline") as design:
        board_ops.set_outline(design, board_ops.rectangle(0, 0, 60 * MM, 30 * MM))
    base, lid = halves(part)
    say(box(base)[3] == 63 and box(lid)[3] == 63, "a longer board: a longer box", (box(base), box(lid)))
    with electronics.edit(obj, "Outline") as design:
        board_ops.set_outline(design, board_ops.rectangle(0, 0, 60 * MM, 30 * MM, 5 * MM))
    base, lid = halves(part)
    say(base.isValid() and lid.isValid() and base.common(lid).Volume < 1e-6, "round corners on the board", base.common(lid).Volume)
    App.closeDocument(doc.Name)


def by_parameter():
    doc, obj = scene("Values")
    part = case.make(obj, {"Radius": 0})
    names = list(doc.UndoNames)
    design = electronics.read(obj)
    low = case._plan(obj, design, {**case._read_values(doc, "Case"), "Above": 5}, {}).words
    say(low == ["The box is too low for J1: raise the room above or below the board."], "a part that is too high is named", low)
    with electronics.edit(obj, "Place") as design:
        board_ops.place_footprint(design, packages.make("R_1206"), 8 * MM, 4 * MM, reference="R9")
        board_ops.flip(design, [board_ops.footprint(design, "R9").uid])
    low = case._plan(obj, electronics.read(obj), case._read_values(doc, "Case"), {}).words
    say(low == ["A standoff touches R9: make the standoffs thinner, or move the part."], "a part under the board in a standoff's way is named", low)
    names = list(doc.UndoNames)
    doc.openTransaction("Change Parameter")
    parameters.set_user(doc, "Case_Clearance", "2")
    parameters.set_user(doc, "Case_Floor", "3")
    doc.recompute()
    doc.commitTransaction()
    base, lid = halves(part)
    say(box(base) == [-4, -4, -6, 54, 34, 5.87] and box(lid)[3] == 54, "clearance and floor by their parameters", (box(base), box(lid)))
    say(len(doc.UndoNames) == len(names) + 1, "... in one undo step", doc.UndoNames)
    doc.undo()
    doc.recompute()
    say(box(halves(part)[0]) == [-3, -3, -5, 53, 33, 5.87], "undo: as before", box(halves(part)[0]))
    doc.openTransaction("Change Parameter")
    parameters.set_user(doc, "Case_Radius", "6")
    doc.recompute()
    doc.commitTransaction()
    base = halves(part)[0]
    say(not inside(base, -2.9, -2.9, 0) and base.isValid() and box(base) == [-3, -3, -5, 53, 33, 5.87], "round corners", box(base))
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-case-"), "case.FCStd")
    volume = base.Volume
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    obj = electronics.designs(doc)[0]
    electronics.read(obj)
    part = case.enclosures(obj)[0]
    say(close(halves(part)[0].Volume, volume, 1e-6), "saved and opened: the same", halves(part)[0].Volume)
    before = box(halves(part)[1])
    with electronics.edit(obj, "Outline") as design:
        board_ops.set_outline(design, board_ops.rectangle(0, 0, 50 * MM, 40 * MM))
    say(box(halves(part)[1])[4] - before[4] == 0 and box(halves(part)[1])[1] == before[1] - 10, "... and it still follows", (before, box(halves(part)[1])))
    App.closeDocument(doc.Name)


def choices():
    doc, obj = scene("Chosen", mounts=False)
    found = case.openings(obj)
    say([one[1:] for one in found] == [("J1", True)], "the connector at the edge is offered", found)
    part = case.make(obj, {"Radius": 0}, chosen={found[0][0]: False})
    want = by_hand(part, stands=0, cut=False)
    say(close(halves(part)[0].Volume, want[0], 1e-3), "no cut-out when it is not wanted, no standoffs without holes", (halves(part)[0].Volume, want[0]))
    case.choose(part, {found[0][0]: True})
    want = by_hand(part, stands=0)
    say(close(halves(part)[0].Volume, want[0], 1e-3) and close(halves(part)[1].Volume, want[1], 1e-3), "chosen later: both halves are cut", [h.Volume for h in halves(part)])
    names, was = list(doc.UndoNames), [h.Volume for h in halves(part)]
    case.choose(part, {found[0][0]: False})
    say(len(doc.UndoNames) == len(names) + 1 and halves(part)[0].Volume > was[0] + 1, "switched off: one undo step", doc.UndoNames[:3])
    doc.undo()
    doc.recompute()
    say(all(close(a.Volume, b, 1e-3) for a, b in zip(halves(part), was)) and doc.UndoNames == names, "... which one undo takes back", [h.Volume for h in halves(part)])
    with electronics.edit(obj, "Holes") as design:
        board_ops.place_footprint(design, packages.make("MountingHole_M3_3.2mm"), 40 * MM, 15 * MM, reference="H1")
    want = by_hand(part, stands=1)
    say(close(halves(part)[0].Volume, want[0], 1e-3), "a mounting hole comes: a standoff", (halves(part)[0].Volume, want[0]))
    second = case.make(obj)
    say(value(second, "Wall") == 2 and case._load(second)["prefix"] == "Case2" and len(case.enclosures(obj)) == 2, "a second box has its own parameters")
    App.closeDocument(doc.Name)
    doc = bc.new_doc("Bare")
    obj = electronics.create(doc, "Bare", design=model.new_design("Bare"))
    try:
        case.make(obj)
        say(False, "a board without an outline is refused")
    except electronics.ElectronicsError as exc:
        say("outline" in str(exc).lower() and not doc.findObjects("App::Part", Label=".*Enclosure"), "a board without an outline is refused", exc)
    App.closeDocument(doc.Name)


def state(doc, part):
    """All that there is of a box but the order it was written in."""
    data = case._load(part)
    out = {"data": part.ElecCase, "names": sorted(one.Name for one in doc.Objects if one.Name.startswith(("Extrude", "Sketch", "Pad", "Pocket")) or one.TypeId.startswith(("Part::", "PartDesign::Sh", "Sketcher"))), "board": value(part, "Board")}
    for body in [doc.getObject(data[one]) for one in ("base", "lid")]:
        out[body.Label] = [round(body.Shape.Volume, 4), body.Tip.Name, box(body.Shape), body.isValid()]
        for one in body.Group:
            out[one.Label] = [getattr(one, "Suppressed", None), getattr(one, "Length", None), one.ExpressionEngine, getattr(one, "ConstraintCount", None)]
            if one.TypeId == "Sketcher::SketchObject":
                out[one.Label] += [[curve.Content for curve in one.Geometry], [c.Content for c in one.Constraints]]
    return out


def all_or_nothing():
    """Something nobody expected goes wrong in the middle of following: the box is the one before, the board's change stays, and
    the next change is followed again."""
    doc, obj = scene("Halfway")
    part = case.make(obj)
    doc.recompute()

    def bigger(design):
        design.board.thickness += 400000
        board_ops.set_outline(design, board_ops.rectangle(0, 0, 60 * MM, 40 * MM))
        board_ops.place_footprint(design, packages.make("PinHeader_1x04_2.54mm"), 57_730_000, 20 * MM, reference="J2")
        next(fp for fp in design.board.footprints if fp.reference == "J1").x += 20 * MM

    for where, count in (("_draw", 0), ("_draw", 4), ("_extrude", 0), ("_switch", 0), ("_save", 0)):
        was, steps, real, left = state(doc, part), doc.UndoCount, getattr(case, where), [count]

        def breaks(*args, **kwargs):
            if not left[0]:
                raise RuntimeError("the disk is made of cheese")
            left[0] -= 1
            return real(*args, **kwargs)

        setattr(case, where, breaks)
        try:
            with electronics.edit(obj, "Bigger") as design:
                bigger(design)
        finally:
            setattr(case, where, real)
        now = state(doc, part)
        say(now == was, "an error in %s, %d: the box is as it was" % (where, count), {k: (was.get(k), now.get(k)) for k in set(was) | set(now) if was.get(k) != now.get(k)})
        say(any(fp.reference == "J2" for fp in electronics.read(obj).board.footprints) and doc.UndoCount == steps + 1, "... the board is changed, one undo step", doc.UndoNames)
        doc.undo()
        doc.recompute()
        say(state(doc, part) == was, "... and undone")
    with electronics.edit(obj, "Bigger") as design:
        bigger(design)
    say(box(halves(part)[0])[:5] == [-3, -13, -5, 63, 33] and close(value(part, "Board"), 2.0), "without an error it follows", box(halves(part)[0]))
    App.closeDocument(doc.Name)


def copies():
    """A copy of a board (Insert, Paste New, Save Copy As) has a circuit of its own, with a box that follows it; the first design is
    only read. A copy's change is not in the first one, nor the other way round."""
    from fission180 import components, design_insert, electronics_carry, instances, save_copy_ui

    def bigger(design):
        design.board.thickness += 400000
        next(fp for fp in design.board.footprints if fp.reference == "J1").y += 3 * MM

    def header(one):
        uid = next(fp.uid for fp in electronics.read(one).board.footprints if fp.reference == "J1")
        return b3d.parts_in(b3d.component(one))[uid].Placement.Base.y

    def follows(one, what, box_too=True):
        there, name = one.Document, one.Name
        part = b3d.component(one)
        boxes = case.enclosures(one)
        say(part is not None and b3d.owner_of(part) is one and len(b3d.parts_in(part)) == 2, "%s: its board is its own" % what, len(b3d.parts_in(part)))
        say(len(boxes) == box_too, "%s: its boxes" % what, [b.Label for b in boxes])
        was, steps, high, thick = [halves(b)[0].Volume for b in boxes], there.UndoCount, header(one), electronics.read(one).board.thickness / MM
        with electronics.edit(one, "Bigger") as design:
            bigger(design)
        one = there.getObject(name)
        say(close(header(one), high - 3), "%s: the header moves" % what, (high, header(one)))
        if box_too:
            say(close(value(boxes[0], "Board"), thick + 0.4) and not close(halves(boxes[0])[0].Volume, was[0]), "%s: the box follows" % what, value(boxes[0], "Board"))
        say(there.UndoCount == steps + 1, "%s: one undo step" % what, there.UndoNames)
        if box_too:
            names = case._names(case._load(boxes[0])["prefix"])
            own = [o.Name for body in b3d_bodies(boxes[0]) for o in body.Group]
            used = {word for name in own for _path, text in there.getObject(name).ExpressionEngine for word in re.findall(r"Case\d*_\w+", text)}
            say(used and used <= set(names.values()), "%s: its formulas name its own parameters" % what, sorted(used - set(names.values())))
            before = [halves(b)[0].Volume for b in others(one)]
            there.openTransaction("Change")
            parameters.set_user(there, names["Wall"], "4 mm")
            there.recompute()
            there.commitTransaction()
            there.recompute()
            now = box(halves(boxes[0])[0])
            say(close(now[3] - now[0], 50 + 2 * (1 + 4)), "%s: the box follows its own parameter" % what, now)
            say([halves(b)[0].Volume for b in others(one)] == before, "%s: another box does not" % what)
            there.undo()
            say(close(value(boxes[0], "Wall"), 2), "%s: and one Undo" % what, value(boxes[0], "Wall"))

    def b3d_bodies(part):
        return [o for o in part.Group if o.TypeId == "PartDesign::Body"]

    def others(one):
        return [b for o in electronics.designs(one.Document) if o.Name != one.Name for b in case.enclosures(o)]

    doc, obj = scene("Original")
    case.make(obj)
    doc.recompute()
    say(not [o.Name for o in doc.Objects if "Touched" in o.State], "nothing waits to be worked out", [o.Name for o in doc.Objects if "Touched" in o.State][:5])
    texts, boxed = electronics.texts_of(obj), state(doc, case.enclosures(obj)[0])

    def untouched(what):
        now = {**state(doc, case.enclosures(obj)[0]), "names": boxed["names"]}  # (the copies' objects stand in the same design)
        say(electronics.texts_of(obj) == texts and now == boxed, "%s: the first design is as it was" % what, [(key, boxed.get(key), now.get(key)) for key in {**boxed, **now} if boxed.get(key) != now.get(key)])

    host = bc.new_doc("Host")
    host.openTransaction("Insert")
    design_insert.insert_copy(host, doc)
    host.commitTransaction()
    say(len(electronics.designs(host)) == 1, "Insert: a circuit of its own")
    follows(electronics.designs(host)[0], "Insert")
    untouched("Insert")
    host.undo()
    host.undo()
    say(not host.Objects or not electronics.designs(host), "Insert: one Undo takes all of it back", [o.Name for o in host.Objects][:5])
    electronics.create(host, "Other")
    host.openTransaction("Insert")
    design_insert.insert_copy(host, doc)
    design_insert.insert_copy(host, doc)
    host.commitTransaction()
    found = electronics.designs(host)
    say(len({one.Label for one in found}) == 3 and [len(case.enclosures(one)) for one in found] == [0, 1, 1], "inserted twice: two boxes", [(one.Label, len(case.enclosures(one))) for one in found])
    follows(found[1], "the first of two")
    follows(found[2], "the second of two")
    parameters.set_user(host, case._names(case._load(case.enclosures(found[1])[0])["prefix"])["Floor"], "5 mm")
    host.recompute()
    names = set(parameters.user_names(host))
    host.openTransaction("Insert")
    third = design_insert.insert_copy(host, doc)
    host.commitTransaction()
    fresh = sorted(set(parameters.user_names(host)) - names)
    say(fresh == sorted(case._names("Case3").values()), "one more, beside a box that was changed: its own sizes, nothing left over", fresh)
    last = electronics.designs(host)[-1]
    say(close(value(case.enclosures(last)[0], "Floor"), 2) and components.is_inside(case.enclosures(last)[0], third), "... as they are in its own design")
    host.undo()
    say(set(parameters.user_names(host)) == names and len(electronics.designs(host)) == 3, "... and one Undo takes them away")
    App.closeDocument(host.Name)

    saved, _hidden, _left = save_copy_ui.copy_to_design(b3d.component(obj))
    say([len(electronics.read(one).board.footprints) for one in electronics.designs(saved)] == [6], "Save Copy As of the board: its circuit is in the new design")
    saved.UndoMode = 1
    follows(electronics.designs(saved)[0], "Save Copy As of the board", box_too=False)
    place = b3d.component(electronics.designs(saved)[0]).Placement
    say(place.isIdentity() and not _left.words, "... at the new design's origin", place)
    untouched("Save Copy As")
    App.closeDocument(saved.Name)
    saved, hidden, left = save_copy_ui.copy_to_design(case.enclosures(obj)[0])
    said = save_copy_ui.notes(hidden, left)
    say("its board was not copied" not in said and not electronics.designs(saved), "Save Copy As of the box: two bodies, no circuit", said)
    App.closeDocument(saved.Name)

    pasted = instances.paste_new(b3d.component(obj))
    own = [one for one in electronics.designs(doc) if one is not obj]
    say(len(own) == 1 and b3d.component(own[0]) is pasted and components.is_component(pasted), "Paste New: a circuit of its own")
    if own:
        follows(own[0], "Paste New", box_too=False)
    untouched("Paste New")

    # a component that holds both, and sizes that are formulas
    parameters.add_user(doc, "Sheet", "mm", "1 mm")
    parameters.set_user(doc, "Case_Wall", "Sheet * 2")
    parameters.set_user(doc, "Case_Lid", "Case_Wall")
    doc.recompute()
    texts, boxed = electronics.texts_of(obj), state(doc, case.enclosures(obj)[0])
    whole = components.new_component(doc, "Device")
    for one in (b3d.component(obj), case.enclosures(obj)[0]):
        whole.addObject(one)
    doc.recompute()
    names, count = set(parameters.user_names(doc)), len(electronics.designs(doc))
    doc.openTransaction("Paste New")
    twin = instances.paste_new(whole)
    doc.recompute()
    doc.commitTransaction()
    say([o.Name for o in doc.Objects if o.TypeId == "App::VarSet"] == ["Parameters"], "one set of parameters")
    new = electronics.designs(doc)[-1]
    say(len(electronics.designs(doc)) == count + 1 and components.is_inside(case.enclosures(new)[0], twin), "Paste New of both: a box of its own")
    rows = {one["name"]: one["expression"] for one in parameters.user_rows(doc)}
    say((rows["Case2_Wall"], rows["Case2_Lid"], rows["Case_Lid"]) == ("Sheet * 2", "Case2_Wall", "Case_Wall"), "... with the same formulas", rows)
    follows(new, "Paste New of both")
    untouched("Paste New of both")
    while doc.UndoNames[0] != "Paste New":
        doc.undo()
    doc.undo()
    say(set(parameters.user_names(doc)) == names and len(electronics.designs(doc)) == count, "... one Undo takes all of it back")
    doc.recompute()

    # the board and the box as two copied components
    doc.openTransaction("Paste New")
    with electronics_carry.together() as words:
        pair = [instances.paste_new(one) for one in (case.enclosures(obj)[0], b3d.component(obj))]
    doc.recompute()
    doc.commitTransaction()
    new = electronics.designs(doc)[-1]
    say(case.enclosures(new) == pair[:1] and b3d.component(new) is pair[1] and not words, "both picked and pasted: the box follows the pasted board", words)
    follows(new, "both picked")
    doc.openTransaction("Paste New")
    with electronics_carry.together() as words:
        alone = instances.paste_new(case.enclosures(obj)[0])
    doc.commitTransaction()
    say(len(words) == 1 and alone.Label in words[0] and "its board was not copied" in words[0] and case.board_of(alone) is None, "the box alone: said that it does not follow", words)

    # linked, then Break Link
    path = os.path.join(tempfile.mkdtemp(), "Device.FCStd")
    doc.saveAs(path)
    host = bc.new_doc("Linker")
    host.saveAs(os.path.join(os.path.dirname(path), "Linker.FCStd"))
    host.openTransaction("Insert")
    linked = design_insert.insert_linked(host, doc)
    host.recompute()
    host.commitTransaction()
    host.openTransaction("Break Link")
    design_insert.break_link(linked)
    host.recompute()
    host.commitTransaction()
    found = [one for one in electronics.designs(host) if case.enclosures(one)]
    say(len(found) == 2 and len(electronics.designs(host)) == 3, "Break Link: the circuits and their boxes", [(o.Label, len(case.enclosures(o))) for o in electronics.designs(host)])
    if found:
        follows(found[-1], "Break Link")
    App.closeDocument(host.Name)
    App.closeDocument(doc.Name)


def main():
    for part_ in (made, follows, by_parameter, choices, all_or_nothing, copies):
        try:
            part_()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            say(False, "%s stopped" % part_.__name__, exc)
    print("[Fission 180] electronics enclosure done %d" % COUNT[0])
