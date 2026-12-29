# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every way a component or a design is copied gives a copy that stands on its own, in real FreeCAD without
a window (2026-12-29).

    freecadcmd -c "from Fission180Tests.headless import copied_names_check as c; c.main()"

One component with what notes other objects by their names: a Combine that cuts with a body beside it, a
pattern of two bodies, a pocket through two bodies, a joint origin, a sketch on a face and one that takes an
edge of the next body. It goes through

  paste new    Paste New in its design, also of a linked copy
  paste        Paste in another design, twice
  insert       Insert into Current Design of a design with the same names, twice
  break link   a design inserted with a link, twice, then Break Link
  in place     Edit In Place: what is changed there is written into the design's own steps
  save copy    Save Copy As of a component
  linked       a linked copy, a component pattern and a Mirror: they follow (no steps of their own)
  derive       Derive of the bodies: they stay as they were

and each time: every name a copied step notes is of the copy, a change of the first leaves the copy as it is,
a change in the copy changes the copy alone.

  together     a Move of two bodies, a timeline group, a hole to an object, a revolve about an edge, a fillet
               that is switched off with the step it stands on: what is done to one of them in the copy (its
               Move read for its dialog, the fillet on again, another hole in that body) stays in the copy

  read again   a part from a Partdown file pasted as new, then the file read again
  earlier      a design saved with a wrong copy is told, and left as it is

Prints "copied names ok|BAD <what>", then "copied names done <n>"."""

import os
import re
import tempfile

import FreeCAD as App

V = App.Vector
_count = [0]
TEXTS = ("App::PropertyString", "App::PropertyStringList", "App::PropertyMap", "App::PropertyPythonObject")
WORDS = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
SAID = ("Label", "Label2")  # what a person reads


def check(ok, what, detail=""):
    _count[0] += 1
    print("copied names %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _box(doc, comp, label, size, at):
    from fission180 import components

    body = components.new_body_in(doc, comp, label)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = size
    body.Placement.Base = V(*at)
    return body


def _square(sketch, x, y, side):
    import Part

    spots = [V(x, y, 0), V(x + side, y, 0), V(x + side, y + side, 0), V(x, y + side, 0)]
    sketch.addGeometry([Part.LineSegment(a, b) for a, b in zip(spots, spots[1:] + spots[:1])], False)


def rig(doc, label="Rig"):
    from fission180 import bodies, combine, components, extrude, pattern, timeline_ops

    comp = components.new_component(doc, label)
    plate = _box(doc, comp, "Plate", (30, 20, 5), (0, 0, 0))
    under = _box(doc, comp, "Under", (30, 20, 5), (0, 0, -5))
    pin = _box(doc, comp, "Pin", (4, 4, 20), (5, 5, -2))
    peg = _box(doc, comp, "Peg", (3, 3, 3), (0, 40, 0))
    doc.recompute()
    combine.build({"target": plate, "tools": [pin], "operation": "cut", "keep_tools": True})
    doc.recompute()
    along = [f for f in peg.Origin.OriginFeatures if f.Role == "X_Axis"][0]
    options = {"pattern_type": "bodies", "objects": [(pin, ""), (peg, "")], "direction": (along, "")}
    pattern.build("rectangular", dict(options, quantity=2, distance=50.0, distribution="spacing"))
    doc.recompute()
    # a pocket from a sketch on the plate's upper face through both plates
    top = next(i for i, f in enumerate(plate.Shape.Faces, 1) if abs(f.CenterOfMass.z - 5) < 1e-6)
    sketch = plate.newObject("Sketcher::SketchObject", "OnFace")
    sketch.AttachmentSupport = [(plate.Tip, "Face%d" % top)]
    sketch.MapMode = "FlatFace"
    _square(sketch, 20, 12, 4)
    doc.recompute()
    extrude.make(plate, sketch, {"operation": "cut", "distance": -20.0, "bodies": [plate, under]}, "Slot")
    doc.recompute()
    origin = plate.newObject("PartDesign::CoordinateSystem", "JointOrigin")
    bodies.mark(origin, "JointOrigin")
    bodies.add_prop(origin, "App::PropertyString", "Fission180On", "Fission180")
    origin.Fission180On = plate.Name
    # a sketch in the peg that takes a face of the plate
    taker = peg.newObject("Sketcher::SketchObject", "Taker")
    binder = components.reference_binder(peg, plate, ["Face%d" % top])
    binder.Label = "Taken"
    doc.recompute()
    taker.addExternal(binder.Name, "Edge1")
    doc.recompute()
    timeline_ops.settle(doc)
    return comp


def _bodies(doc, comp):
    from fission180 import components

    return components.bodies_in(doc, comp, True)


def volumes(found):
    return sorted(round(b.Shape.Volume, 4) for b in found)


def plate_of(found):
    """The body that is cut by the pin."""
    return next(b for b in found if any(getattr(o, "Fission180Type", "") == "Combine" for o in b.Group))


def pin_step(found):
    """The box the Combine of these bodies cuts with, as the Combine itself links it."""
    from fission180 import bodies

    cut = next(o for o in plate_of(found).Group if getattr(o, "Fission180Type", "") == "Combine")
    return next(o for o in bodies.body_of(cut.Tools[0]).Group if o.TypeId == "PartDesign::AdditiveBox")


def inside(found):
    """{name: object} of the bodies and all in them."""
    out = {}
    for body in found:
        out.update({o.Name: o for o in [body] + list(body.Group) + [body.Origin] + body.Origin.OriginFeatures})
    return out


def _texts(obj):
    for prop in obj.PropertiesList:
        if prop in SAID or obj.getTypeIdOfProperty(prop) not in TEXTS:
            continue
        value = getattr(obj, prop)
        if obj.getTypeIdOfProperty(prop) == "App::PropertyPythonObject":
            value = getattr(value, "__dict__", value)
        yield prop, WORDS.findall(str(value))


def astray(there, here):
    """What the copied bodies `here` note that is not of them, where the first ones `there` note their own."""
    own, mine = inside(there), inside(here)
    found = []
    for first, copied in zip(there, here):
        pairs = [(first, copied)] + list(zip(first.Group, copied.Group))
        if [a.TypeId for a, _b in pairs] != [b.TypeId for _a, b in pairs]:
            found.append((copied.Name, "other steps"))
        for a, b in pairs:
            said = dict(_texts(b))
            for prop, words in _texts(a):
                named = [w for w in words if w in own and re.search(r"\d", w)]
                other = said.get(prop, [])
                theirs = [w for w in other if w in own and w not in mine and re.search(r"\d", w)]
                if theirs or len([w for w in other if w in mine]) < len(named):
                    found.append((b.Name, prop, named[:4], theirs[:4]))
    return found


def alone(what, doc, there, here, first_doc=None):
    """`here` stands on its own beside `there` (both bodies, in the same order)."""
    from fission180 import timeline_ops

    docs = list(dict.fromkeys((first_doc or doc, doc)))

    def work():
        for one in docs:
            one.recompute()
            timeline_ops.settle(one)

    work()
    whole = volumes(there)
    check(volumes(here) == whole, "%s: as big as the first" % what, (volumes(here), whole))
    lost = astray(there, here)
    check(not lost, "%s: each name a step notes is of the copy" % what, lost[:6])
    high = pin_step(there).Height.Value
    pin_step(there).Height = 3
    work()
    check(volumes(here) == whole and volumes(there) != whole, "%s: a change of the first leaves it" % what,
          (volumes(here), volumes(there)))
    pin_step(there).Height = high
    work()
    pin_step(here).Height = 3
    work()
    check(volumes(there) == whole and volumes(here) != whole, "%s: its own change stays in it" % what,
          (volumes(here), volumes(there)))
    red = [o.Label for body in here for o in body.Group if {"Invalid", "Error"} & set(o.State)]
    check(not red, "%s: nothing in error" % what, red)


def _numbered(name):
    """A design whose rig has names no word looks like (the first one takes Body, Combine...)."""
    from fission180 import components

    doc = App.newDocument(name)
    first = rig(doc, "Before")
    second = rig(doc)
    components.remove(doc, first)
    doc.commitTransaction()
    doc.recompute()
    return doc, second


def paste_new():
    from fission180 import components, instances

    doc, first = _numbered("PasteNew")
    copy = instances.paste_new(first)
    alone("Paste New", doc, _bodies(doc, first), _bodies(doc, copy))
    linked = instances.make_instance(first)
    doc.recompute()
    copy = instances.paste_new(linked)
    alone("Paste New of a linked copy", doc, _bodies(doc, first), _bodies(doc, copy))
    check(len(components.list_components(doc)) >= 4, "Paste New: four components")


def paste():
    from fission180 import design_paste

    there, first = _numbered("PasteFrom")
    doc = App.newDocument("PasteInto")
    rig(doc, "Own")
    one = design_paste.paste(doc, [first])[0]
    two = design_paste.paste(doc, [first])[0]
    doc.recompute()
    alone("Paste in another design", doc, _bodies(there, first), _bodies(doc, one), there)
    alone("... the second time", doc, _bodies(there, first), _bodies(doc, two), there)


def _saved(folder, name):
    from fission180 import components

    doc, first = _numbered(name)
    doc.saveAs(os.path.join(folder, name + ".FCStd"))
    return doc, components.list_components(doc)[0] if first is None else first


def insert():
    from fission180 import design_insert

    folder = tempfile.mkdtemp(prefix="fission180 names ")
    there, first = _saved(folder, "Part")
    doc, _own = _saved(folder, "Whole")
    one, two = (design_insert.insert_copy(doc, there) for _i in range(2))
    alone("Insert into Current Design", doc, _bodies(there, first), _bodies(doc, one), there)
    alone("... the second time", doc, _bodies(there, first), _bodies(doc, two), there)


def break_link():
    from fission180 import design_insert

    folder = tempfile.mkdtemp(prefix="fission180 names ")
    there, first = _saved(folder, "Part")
    doc, _own = _saved(folder, "Whole")
    one, two = (design_insert.insert_linked(doc, there) for _i in range(2))
    doc.recompute()
    design_insert.break_link(one)
    design_insert.break_link(two)
    alone("Break Link", doc, _bodies(there, first), _bodies(doc, one), there)
    alone("... of the second", doc, _bodies(there, first), _bodies(doc, two), there)


def in_place():
    from fission180 import design_insert, timeline_ops

    folder = tempfile.mkdtemp(prefix="fission180 names ")
    there, first = _saved(folder, "Part")
    noted = {o.Name: list(_texts(o)) for o in inside(_bodies(there, first)).values()}
    doc, _own = _saved(folder, "Whole")
    one = design_insert.insert_linked(doc, there)
    doc.recompute()
    made = design_insert.start_in_place(one)
    doc.recompute()
    timeline_ops.settle(doc)
    there = _opened("Part.FCStd")
    first_ones = _bodies(there, there.getObject(first_name(there)))
    check(volumes(made) == volumes(first_ones), "Edit In Place: as big", (volumes(made), volumes(first_ones)))
    lost = astray(first_ones, made)
    check(not lost, "Edit In Place: each name a step notes is of the copy", lost[:6])
    changed = design_insert.in_place_changed(one)
    check(not changed, "Edit In Place: nothing is changed yet", changed)
    pin_step(made).Height = 3
    doc.recompute()
    timeline_ops.settle(doc)
    design_insert.write_back(one)
    there = _opened("Part.FCStd")
    first_ones = _bodies(there, there.getObject(first_name(there)))
    check(volumes(made) == volumes(first_ones), "Edit In Place: written back", (volumes(made), volumes(first_ones)))
    other = {n: list(_texts(there.getObject(n))) for n in noted if there.getObject(n) is not None}
    odd = [(n, a, b) for n in noted for a, b in zip(noted[n], other.get(n, [])) if a != b and a[0] in NOTES]
    check(not odd, "... the design's steps name their own", odd[:4])


NOTES = ("ToolBodies", "OtherSourceBodies", "SourceBody", "Fission180On", "Fission180Meta")


def _opened(file):
    return next(d for d in App.listDocuments().values() if d.FileName.endswith(file))


def first_name(doc):
    from fission180 import components

    return components.list_components(doc)[0].Name


def save_copy():
    from fission180 import save_copy_ui, timeline_ops

    doc, first = _numbered("SaveCopy")
    made = save_copy_ui.copy_to_design(first)
    new = made[0]
    new.recompute()
    timeline_ops.settle(new)
    here = [o for o in new.Objects if o.TypeId == "PartDesign::Body"]
    order = {b.Label: i for i, b in enumerate(_bodies(doc, first))}
    here.sort(key=lambda b: order.get(b.Label, 99))
    alone("Save Copy As", new, _bodies(doc, first), here, doc)


def linked():
    from fission180 import component_pattern, instances, timeline_ops

    doc, first = _numbered("Linked")
    along = [f for f in first.Origin.OriginFeatures if f.Role == "X_Axis"][0]
    plane = [f for f in first.Origin.OriginFeatures if f.Role == "YZ_Plane"][0]
    copies = [instances.make_instance(first)]
    options = {"objects": [(first, "")], "direction": (along, ""), "quantity": 2, "distance": 200.0}
    row = component_pattern.build("rectangular", dict(options, distribution="spacing"))
    across = component_pattern.build("mirror", {"objects": [(first, "")], "plane": (plane, "")})
    doc.recompute()
    copies += component_pattern.copies(row) + component_pattern.copies(across)
    check(len(copies) == 3, "linked: a copy, one of a pattern, one of a Mirror", copies)
    pin_step(_bodies(doc, first)).Height = 3
    doc.recompute()
    timeline_ops.settle(doc)
    whole = volumes(_bodies(doc, first))
    check(all(volumes(_bodies(doc, c)) == whole for c in copies), "linked: all of them follow the first",
          [volumes(_bodies(doc, c)) for c in copies])
    copy = instances.paste_new(copies[2])
    doc.recompute()
    timeline_ops.settle(doc)
    now = volumes(_bodies(doc, copy))
    check(now == whole, "Paste New of a Mirror: as big", (now, whole))
    pin_step(_bodies(doc, first)).Height = 20
    doc.recompute()
    timeline_ops.settle(doc)
    print("copied names note: Paste New of a Mirror %s" % (
        "follows the first" if volumes(_bodies(doc, copy)) != whole else "stays as it was"), flush=True)


def derived():
    from fission180 import derive, timeline_ops

    folder = tempfile.mkdtemp(prefix="fission180 names ")
    there, first = _saved(folder, "Part")
    doc, _own = _saved(folder, "Whole")
    data = derive.read_source(there.FileName)
    keys = [k for k in data["items"] if k.startswith("body:")] if "items" in data else []
    masters = [derive.derive(doc, data, keys) for _i in range(2)]
    doc.recompute()
    timeline_ops.settle(doc)
    whole = volumes(_bodies(there, first))
    for n, master in enumerate(masters):
        got = volumes(derive.result_bodies(master))
        check(got == whole, "Derive, %d: as big" % (n + 1), (got, whole))
    pin_step(_bodies(there, first)).Height = 3
    there.recompute()
    doc.recompute()
    timeline_ops.settle(doc)
    check(all(volumes(derive.result_bodies(m)) == whole for m in masters), "Derive: stays until it is updated")
    check(not set(derive.result_bodies(masters[0])) & set(derive.result_bodies(masters[1])), "Derive: two of their own")


def held(doc, label="Held"):
    """Steps that hold something together or were switched off."""
    from fission180 import components, hole, move, revolve, timeline_ops

    comp = components.new_component(doc, label)
    low = _box(doc, comp, "Low", (30, 20, 5), (0, 0, 0))
    high = _box(doc, comp, "High", (10, 10, 15), (0, 0, 20))
    doc.recompute()
    move.build({"bodies": [low, high], "dx": 7.0})
    doc.recompute()
    under = 1 + min(range(6), key=lambda i: high.Shape.Faces[i].CenterOfMass.z)
    options = {"extent": "to", "to": (high.Tip, "Face%d" % under), "diameter": 2.0}
    hole.make_single(high, high.Tip, "Face%d" % _upper(high), V(12, 3, 15), options)
    doc.recompute()
    half = low.newObject("Sketcher::SketchObject", "Half")
    half.AttachmentSupport = [(_plane(low, "XZ_Plane"), "")]
    half.MapMode = "FlatFace"
    _square(half, 20, 6, 3)
    doc.recompute()
    axis = _box(doc, comp, "Axis", (2, 2, 30), (35, 0, 0))
    doc.recompute()
    edge = next(i for i, e in enumerate(axis.Shape.Edges, 1) if abs(e.tangentAt(e.FirstParameter).z) > 0.9)
    revolve.make([(half, "")], (axis.Tip, "Edge%d" % edge), {"operation": "new_body", "angle": 90.0})
    doc.recompute()
    pad = axis.newObject("PartDesign::AdditiveBox", "Foot")
    pad.Length, pad.Width, pad.Height = 6, 6, 2
    doc.recompute()
    round_ = axis.newObject("PartDesign::Fillet", "Round")
    round_.Base = (pad, ["Edge%d" % _far_edge(pad.Shape)])
    round_.Radius = 1.0
    axis.Tip = round_
    doc.recompute()
    timeline_ops.group(doc, [pad.Name, round_.Name], "Foot")
    timeline_ops.suppress(doc, [pad.Name])
    doc.recompute()
    timeline_ops.settle(doc)
    return comp


def _plane(body, role):
    return next(f for f in body.Origin.OriginFeatures if f.Role == role)


def _upper(body):
    faces = body.Shape.Faces
    return max(range(len(faces)), key=lambda i: faces[i].CenterOfMass.z) + 1


def _far_edge(shape):
    """The upright edge farthest out."""
    found = [(e.CenterOfMass.x + e.CenterOfMass.y, i) for i, e in enumerate(shape.Edges, 1)
             if abs(e.tangentAt(e.FirstParameter).z) > 0.9]
    return max(found)[1]


def _step(found, start):
    return next(o for body in found for o in body.Group if o.Name.startswith(start))


def _hole(found):
    return next(o for body in found for o in body.Group if o.TypeId == "PartDesign::Hole")


def _off(found):
    from fission180 import timeline_ops

    return [timeline_ops.is_suppressed(_step(found, name)) for name in ("Foot", "Round")]


def stays_together(what, doc, there, here, first_doc=None):
    from fission180 import hole, move, revolve, timeline_ops

    timeline_ops.settle(doc)
    check(volumes(here) == volumes(there), "%s: as big" % what, (volumes(here), volumes(there)))
    lost = astray(there, here)
    check(not lost, "%s: each name a step notes is of the copy" % what, lost[:8])
    for side, found in (("the copy", here), ("the first", there)):
        step = _step(found, "Move")
        moved = move.read(step)[0]["bodies"]
        check(moved == found[:2], "%s: Move of %s moves its bodies alone" % (what, side), [b.Name for b in moved])
        drilled = _hole(found)
        names = inside(found)
        helper = hole.to_helper(drilled)
        check(helper is not None and helper.Name in names, "%s: the hole of %s goes to its own face" % (what, side), helper)
        turned = next(o for body in found for o in body.Group if o.TypeId == "PartDesign::Revolution")
        axis = revolve.read(turned)[1]
        check(axis and axis[0].Name in names, "%s: the revolve of %s turns about its own edge" % (what, side), axis)
        tl = timeline_ops.timeline(found[0].Document, deps=False)
        group = next(i.group for i in tl.items if i.name == _step(found, "Round").Name)
        members = timeline_ops.group_members(found[0].Document, group)
        check(set(members) == {_step(found, "Foot").Name, _step(found, "Round").Name},
              "%s: the timeline group of %s has its own steps" % (what, side), (group, members))
    drilled = _hole(here)
    hole.drop_orphans(here[1])
    check(hole.to_helper(drilled) is not None, "%s: the hole keeps what it goes to when another is made" % what)
    check(_off(here) == [True, True] and _off(there) == [True, True], "%s: switched off in both" % what)
    timeline_ops.unsuppress(doc, [_step(here, "Foot").Name])
    doc.recompute()
    timeline_ops.settle(doc)
    check(_off(here) == [False, False], "%s: on again in the copy" % what, _off(here))
    check(_off(there) == [True, True], "%s: ... and not in the first" % what, _off(there))
    base = _step(here, "Round").Base
    check(base[0] is _step(here, "Foot") and base[1], "%s: the fillet is on the copy's edge" % what, base)
    red = [o.Label for body in here for o in body.Group if {"Invalid", "Error"} & set(o.State)]
    check(not red, "%s: nothing in error" % what, red)


def together():
    from fission180 import components, design_paste, instances

    doc = App.newDocument("Together")
    before = held(doc, "Before")
    first = held(doc)
    components.remove(doc, before)
    doc.commitTransaction()
    doc.recompute()
    copy = instances.paste_new(first)
    doc.recompute()
    stays_together("Paste New", doc, _bodies(doc, first), _bodies(doc, copy))
    into = App.newDocument("TogetherInto")
    held(into, "Own")
    one, two = (design_paste.paste(into, [first])[0] for _i in range(2))
    into.recompute()
    stays_together("Paste in another design", into, _bodies(doc, first), _bodies(into, one), doc)
    stays_together("... the second time", into, _bodies(doc, first), _bodies(into, two), doc)


def in_place_together():
    """The same design is in the assembly twice: as a copy with its own steps, and linked, edited in place."""
    from fission180 import design_insert, move, timeline_ops

    folder = tempfile.mkdtemp(prefix="fission180 names ")
    there = App.newDocument("Part")
    first = held(there)
    there.saveAs(os.path.join(folder, "Part.FCStd"))
    doc = App.newDocument("Whole")
    doc.saveAs(os.path.join(folder, "Whole.FCStd"))
    copy = design_insert.insert_copy(doc, there)
    one = design_insert.insert_linked(doc, there)
    doc.recompute()
    before = _ids(_bodies(there, first))
    made = design_insert.start_in_place(one)
    doc.recompute()
    timeline_ops.settle(doc)
    check(not design_insert.in_place_changed(one), "in place, with another copy: nothing is changed yet")
    for side, found in (("the copy", _bodies(doc, copy)), ("the one edited in place", made)):
        moved = move.read(_step(found, "Move"))[0]["bodies"]
        check(set(moved) <= set(found) and len(moved) == 2, "in place: Move of %s moves its bodies alone" % side,
              [b.Name for b in moved])
    options, steps = move.read(_step(made, "Move"))
    move.build(dict(options, dx=11.0), steps)
    timeline_ops.unsuppress(doc, [_step(made, "Foot").Name])
    doc.recompute()
    timeline_ops.settle(doc)
    check(_off(_bodies(doc, copy)) == [True, True] and _off(made) == [False, False], "in place: on again there alone")
    design_insert.write_back(one)
    there = _opened("Part.FCStd")
    found = _bodies(there, there.getObject(first_name(there)))
    check(_off(found) == [False, False] and volumes(found) == volumes(made), "in place: written into the design",
          (_off(found), volumes(found), volumes(made)))
    check(_step(found, "Move").Movement.Base.x == 11.0, "in place: ... the Move too", _step(found, "Move").Movement)
    check(_ids(found) == before, "in place: what belongs together there has the id it had", (_ids(found), before))


def _ids(found):
    from fission180 import design_sync

    return sorted((o.Name, prop, getattr(o, prop)) for body in found for o in body.Group
                  for prop in design_sync.ID_PROPS if getattr(o, prop, ""))


def earlier():
    """A design saved with a copy that an earlier version made: its Combine cuts with the first one's pin."""
    from fission180 import combine, components, instances, stray_tools, timeline_ops

    doc, first = _numbered("Earlier")
    copy = instances.paste_new(first)
    doc.recompute()
    timeline_ops.settle(doc)

    def cut_of(comp):
        return next(o for o in plate_of(_bodies(doc, comp)).Group if getattr(o, "Fission180Type", "") == "Combine")

    here, there = cut_of(copy), cut_of(first)
    said = [stray_tools.words(here), stray_tools.words(there)]
    check(said == ["", ""], "a right copy: nothing is said", said)
    here.ToolBodies = there.ToolBodies  # (as it was until 2026-12-29)
    combine.resolve(here)
    doc.recompute()
    timeline_ops.settle(doc)
    pins = _bodies(doc, first)[2], _bodies(doc, copy)[2]
    check(stray_tools.strayed(here) == [pins], "a copy cut by the first one's pin is told", stray_tools.strayed(here))
    kind, text = timeline_ops.problem(here)
    check(kind == "warning" and pins[0].Label in text and first.Label in text, "... in the step's tooltip", (kind, text))
    check(stray_tools.words(there) == "", "... and nothing of the first one")
    before = volumes(_bodies(doc, copy))
    stray_tools.tell(doc)
    doc.recompute()
    check(volumes(_bodies(doc, copy)) == before and list(here.ToolBodies) == list(there.ToolBodies), "nothing is changed")
    # on purpose: a part of its own that is cut by the first one's pin, with a pin of another kind beside it
    other = components.new_component(doc, "Other")
    plate = _box(doc, other, "Sheet", (30, 20, 5), (0, 0, 0))
    _box(doc, other, "Block", (3, 3, 3), (0, 0, 40))
    _box(doc, other, "Rod", (4, 4, 20), (60, 5, -2))
    doc.recompute()
    combine.build({"target": plate, "tools": [pins[0]], "operation": "cut", "keep_tools": True})
    doc.recompute()
    said = stray_tools.words(cut_of(other))
    check(said == "", "a body of another component taken on purpose: nothing is said", said)


def read_again():
    """A part made from a Partdown file is pasted as new, then the file is changed and read again."""
    from Fission180Tests.headless.partdown_keeps_check import BENCH, bench
    from fission180 import components, instances, timeline_ops, transactions
    from fission180.partdown import intake

    doc = bench()
    first = next(c for c in components.list_components(doc) if c.Label.startswith("Cart"))
    copy = instances.paste_new(first)
    doc.recompute()
    timeline_ops.settle(doc)
    whole = volumes(_bodies(doc, first))
    check(volumes(_bodies(doc, copy)) == whole, "Partdown: the copy is as big")
    new = dict(BENCH)
    new["cart.part"] = new["cart.part"].replace("bore = cut(drill, depth: 4)", "bore = cut(drill, depth: 7)")
    source, _result = intake.look(new)
    found = intake.compare(doc, source)
    with transactions.undo_step(doc, "Update from Partdown"):
        intake.bring_up(doc, found, None)
    doc.recompute()
    timeline_ops.settle(doc)
    now = volumes(_bodies(doc, first)), volumes(_bodies(doc, copy))
    check(now[0] != whole and now[1] == whole, "Partdown read again: the part changes and its copy stays", (whole, now))


def texts():
    """What a step picked, where two sketches meet: both are named in one text."""
    import json

    from fission180 import design_sync

    names = {"Plan1": "Plan7", "Foot1": "Foot7", "Plan7": "Never"}
    picked = {"Picks": [["Plan1", "Edge2", {"k": "Edge", "m": ["Plan1.g1/FAC/G0XTR", "Plan1.g6/GXTR|Foot1.g3/GXTR"]}]]}
    new = json.loads(design_sync.rename_text("Fission180Picks", json.dumps(picked), names))["Picks"][0]
    wanted = ["Plan7.g1/FAC/G0XTR", "Plan7.g6/GXTR|Foot7.g3/GXTR"]
    check(new[:2] == ["Plan7", "Edge2"] and new[2] == {"k": "Edge", "m": wanted}, "each sketch a text names", new)


CASES = (
    paste_new, paste, insert, break_link, in_place, save_copy, linked, derived, together, in_place_together, earlier,
    read_again, texts,
)


def main(only=""):
    for case in [c for c in CASES if not only or c.__name__ == only]:
        try:
            case()
        except Exception:
            import traceback

            check(False, case.__name__, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("copied names done %d" % _count[0], flush=True)
