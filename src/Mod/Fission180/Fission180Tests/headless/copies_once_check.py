# SPDX-License-Identifier: LGPL-2.1-or-later
"""Runs INSIDE real FreeCAD (freecadcmd): a linked copy of a component of several bodies, a component pattern of
it: where the history marker stands is read once and the joints are looked at once, not for each body of each copy
(instances.several); and what comes out is what came out before, with the marker in the middle too. The same for a
design inserted into another (linked, as a copy), its link broken, its components derived.

Prints "copies once ok|BAD <what>", then "copies once done <n>"."""

import contextlib

import FreeCAD as App

from Fission180Tests.headless.copied_names_check import _bodies, _box, volumes

_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    print("copies once %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def design(name):
    """A frame of four bodies on a rail (a joint), a loose block last."""
    from fission180 import components, joints

    doc = App.newDocument(name)
    doc.UndoMode = 1
    rail = components.new_component(doc, "Rail")
    _box(doc, rail, "Bar", (80, 10, 5), (0, 0, 0))
    frame = components.new_component(doc, "Frame")
    for i in range(4):
        _box(doc, frame, "Post%d" % (i + 1), (5, 5, 20 + i), (12 * i, 0, 5))
    doc.recompute()
    joints.create_as_built_joint(doc, "rigid", rail, frame)
    last = components.new_component(doc, "Last")
    _box(doc, last, "Block", (5, 5, 5), (0, 60, 0))
    _box(doc, last, "Lid", (5, 5, 2), (0, 60, 5))
    doc.recompute()
    return doc, frame, last


class Counted:
    """How often these are asked in the block: Counted((module, "function"), ...)."""

    def __init__(self, *what):
        self.what = what
        self.n = {name: 0 for _m, name in what}

    def __enter__(self):
        self.were = [(m, name, getattr(m, name)) for m, name in self.what]
        for module, name, was in self.were:
            def said(*args, _was=was, _name=name, **more):
                self.n[_name] += 1
                return _was(*args, **more)

            setattr(module, name, said)
        return self

    def __exit__(self, *_exc):
        for module, name, was in self.were:
            setattr(module, name, was)


def as_before():
    """The way it was: each body for itself."""
    from fission180 import instances

    was = instances.several
    instances.several = lambda doc: contextlib.nullcontext()
    return was


def told(doc, copies):
    """All that a person sees of the design: its steps in order, the copies' trees, the joints."""
    from fission180 import joints, timeline_ops

    def tree(obj):
        return [obj.Label, [tree(o) for o in getattr(obj, "Group", None) or []]]

    order = [doc.getObject(n).Label for n in timeline_ops.step_order(doc)]
    held = [(j.Label, j.Suppressed, joints.part1(j).Label, joints.part2(j).Label) for j in joints.joints(doc)]
    return order, [tree(c) for c in copies], held, [volumes(_bodies(doc, c)) for c in copies]


def once():
    from fission180 import component_pattern, instances, joints, timeline_ops

    doc, frame, _last = design("Once")
    joints.install_delete_watch()
    timeline_ops.install_marker_inserts()
    asked = (joints, "reroot"), (timeline_ops, "steps_after_marker"), (timeline_ops, "snapshot")
    with Counted(*asked) as one:
        copy = instances.make_instance(frame)
    check(one.n["reroot"] == 1 and one.n["snapshot"] == 0, "a copy of four bodies: the joints once, no timeline", one.n)
    doc.recompute()
    along = [f for f in frame.Origin.OriginFeatures if f.Role == "X_Axis"][0]
    options = {"objects": [(frame, "")], "direction": (along, ""), "quantity": 4, "distance": 100.0}
    with Counted(*asked) as many:
        row = component_pattern.build("rectangular", dict(options, distribution="spacing"))
    made = component_pattern.copies(row)
    check(len(made) == 3 and many.n["reroot"] <= 2, "a pattern of three copies: no more than that", (len(made), many.n))
    doc.recompute()
    whole = volumes(_bodies(doc, frame))
    check(all(volumes(_bodies(doc, c)) == whole for c in [copy] + made), "... and each is whole")


def same():
    """With the marker at the end and in the middle: what comes out is what came out before."""
    from fission180 import instances, joints, timeline_core, timeline_ops

    joints.install_delete_watch()
    timeline_ops.install_marker_inserts()
    for middle in (False, True):
        found = []
        for how in ("new", "old"):
            doc, frame, last = design("Same%s%s" % (how, middle))
            if middle:
                tl = timeline_ops.timeline(doc, deps=False)
                timeline_ops.roll(doc, timeline_core.tips_for_count(tl, timeline_core.active_count(tl) - 1))
                check(not timeline_ops._marker_surely_at_end(doc), "the marker is in the middle (%s)" % how)
            was = instances.several if how == "new" else as_before()
            try:
                copies = [instances.make_instance(frame), instances.make_instance(last)]
            finally:
                instances.several = was
            doc.recompute()
            if middle:
                timeline_ops.roll_to_end(doc)
                doc.recompute()
            timeline_ops.settle(doc)
            found.append(told(doc, copies))
        where = "in the middle, then rolled to the end" if middle else "at the end"
        check(found[0] == found[1] and len(found[0][0]) > 5, "the marker %s: as before" % where, found)


def _from_file(doc, src, was=None):
    """`src` in `doc`: linked and jointed, as a copy, derived, the link broken. How often the joints were looked
    at for each, and the components made."""
    from fission180 import derive, design_insert, instances, joints

    asked, made = {}, {}

    def ask(name, work):
        with Counted((joints, "reroot")) as one:
            made[name] = work()
        asked[name] = one.n["reroot"]
        doc.recompute()

    real = instances.several
    instances.several = was or real
    try:
        ask("linked", lambda: design_insert.insert_linked(doc, src))
        own = [c for c in _components(doc) if c.Label == "Rail"][0]
        joints.create_as_built_joint(doc, "rigid", own, made["linked"])
        ask("copy", lambda: design_insert.insert_copy(doc, src))
        data = derive.read_source(src.FileName)
        keys = [k for k in data["items"] if k.startswith("component:")]
        ask("derived", lambda: derive.derive(doc, data, keys))
        before = told(doc, [made["linked"], made["copy"]] + derive.result_components(made["derived"]))
        ask("broken", lambda: design_insert.break_link(made["linked"]))
    finally:
        instances.several = real
    after = told(doc, [made["linked"], made["copy"]] + derive.result_components(made["derived"]))
    return asked, before, after


def _components(doc):
    from fission180 import components

    return components.list_components(doc)


def from_file():
    """A design inserted into another: the joints once for each, and what comes out is what came out before."""
    import os
    import tempfile

    from fission180 import joints, timeline_ops

    joints.install_delete_watch()
    timeline_ops.install_marker_inserts()
    with tempfile.TemporaryDirectory() as folder:
        found = []
        for how in ("New", "Old"):
            src, _frame, _last = design("Source")
            src.saveAs(os.path.join(folder, "Source.FCStd"))
            doc, _frame, _last = design("Target")
            doc.saveAs(os.path.join(folder, "Target.FCStd"))
            found.append(_from_file(doc, src, None if how == "New" else lambda d: contextlib.nullcontext()))
            for name in (doc.Name, src.Name):
                App.closeDocument(name)
        new, old = found
        check(max(new[0].values()) <= 2, "linked, copied, derived, link broken: the joints once or twice", new[0])
        check(min(old[0].values()) >= 3, "... each body for itself before", old[0])
        check(new[1] == old[1] and len(new[1][0]) > 10, "... what comes in is the same", (new[1], old[1]))
        check(new[2] == old[2] and new[2] != new[1], "... and what the broken link leaves", (new[2], old[2]))


def failed():
    """The making fails half way: the joints are looked at all the same, nothing stays switched off."""
    from fission180 import instances, joints, timeline_ops

    doc, frame, _last = design("Failed")
    joints.install_delete_watch()
    was, made = instances._add_copy, []

    def breaks(*args, **more):
        if len(made) == 2:
            raise RuntimeError("made to fail")
        made.append(was(*args, **more))

    instances._add_copy = breaks
    said = ""
    try:
        with Counted((joints, "reroot")) as one:
            try:
                instances.make_instance(frame)
            except RuntimeError as exc:
                said = str(exc)
    finally:
        instances._add_copy = was
    check(said == "made to fail" and one.n["reroot"] == 1, "a copy that fails half way: said, the joints looked at once",
          (said, one.n))
    check(not joints._LATER and doc.Name not in timeline_ops._ADDING, "... and nothing waits any more")


def _triangles(shape):
    """How many faces of `shape` have the triangles they are drawn with."""
    count = 0
    for face in shape.Faces:
        try:
            face.getUVNodes()
            count += 1
        except RuntimeError:
            pass  # ("Face has no triangulation")
    return count


def _old_triangles(shape):
    """The faces of `shape` whose triangles are not this face's: another area."""
    old = []
    for number, face in enumerate(shape.Faces, 1):
        try:
            face.getUVNodes()
        except RuntimeError:
            continue
        points, triangles = face.tessellate(100.0)  # (those it has: they are fine enough)
        area = sum((points[b] - points[a]).cross(points[c] - points[a]).Length / 2 for a, b, c in triangles)
        if abs(area - face.Area) > 0.05 * face.Area:
            old.append((number, round(area, 3), round(face.Area, 3)))
    return old


def drawn():
    """A linked copy has the triangles its body is drawn with, not to be made again for it; and its faces and their
    names are those of one built through the design's own place (as the copy of a body that was moved is)."""
    from fission180 import components, instances

    doc = App.newDocument("Drawn")
    doc.UndoMode = 1
    part = components.new_component(doc, "Part")
    plate = _box(doc, part, "Plate", (20, 10, 5), (0, 0, 0))
    pin = plate.newObject("PartDesign::AdditiveCylinder", "Pin")
    pin.Radius, pin.Height = 3, 30
    moved = _box(doc, part, "Moved", (5, 5, 5), (0, 60, 0))
    part.Placement = App.Placement(App.Vector(1, 2, 3), App.Rotation(App.Vector(1, 1, 0), 33))
    doc.recompute()
    inst = instances.make_instance(part, placement=App.Placement(App.Vector(0, 100, 0), App.Rotation()))
    doc.recompute()
    place = lambda shape: tuple(round(c, 6) for c in shape.CenterOfMass)
    copy, other = (next(c for c, *_ in instances.copy_features(inst) if c.Source is body) for body in (plate, moved))

    def build():
        for feature in (copy, other):
            feature.Proxy._known = []
            feature.Source.Shape.tessellate(0.1)
            feature.touch()
        doc.recompute()
        steps = (copy, instances.copy_body(copy).Tip)
        faces = [[(round(f.Area, 6), f.Orientation) + place(f) for f in obj.Shape.Faces] for obj in steps]
        return (faces, [obj.Shape.ElementMap for obj in steps]), [_triangles(obj.Shape) for obj in steps]

    (now, triangles), stands = build(), instances._stands_in
    there = [place(obj.Shape) for obj in (other, instances.copy_body(other).Tip, instances.copy_body(other))]
    check(there == [(2.5, 62.5, 2.5)] * 3 and other.Placement.isIdentity(), "the copy of a moved body is there", there)
    instances._stands_in = lambda *args: False
    try:
        before, without = build()
    finally:
        instances._stands_in = stands
    many = len(copy.Shape.Faces)
    check((triangles, without) == ([many] * 2, [0] * 2), "a copy has the triangles of its body", (triangles, without))
    check(now == before and all(now[1]), "... and the same faces and names", (now, before))
    pin.Height = 40
    doc.recompute()
    # (a wall of the plate that the pin does not touch may keep its triangles, core-patches.md #38 and #49)
    round_ones = [face for face in copy.Shape.Faces if face.Surface.TypeId == "Part::GeomCylinder"]
    high = copy.Shape.BoundBox.ZLength, [_triangles(face) for face in round_ones], _old_triangles(copy.Shape)
    check(high[0] == 40 and high[1] and not any(high[1]) and not high[2], "... of another size: made anew", high)


def placed():
    """The copies of a pattern stand where the places on the way put them (the body's own, its component's, the
    pattern's, back into the copy), with the faces and names of one that is moved from place to place; the geometry is
    copied once for it."""
    from fission180 import bodies, component_pattern, components, instances

    doc = App.newDocument("Placed")
    doc.UndoMode = 1
    turn = lambda x, y, z, axis, angle: App.Placement(App.Vector(x, y, z), App.Rotation(App.Vector(*axis), angle))
    top = components.new_component(doc, "Top")
    part = components.new_component(doc, "Part", parent=top)
    plate = _box(doc, part, "Plate", (20, 10, 5), (0, 0, 0))
    pin = plate.newObject("PartDesign::AdditiveCylinder", "Pin")
    pin.Radius, pin.Height = 3, 30
    moved = _box(doc, part, "Moved", (5, 6, 7), (0, 60, 0))
    top.Placement, part.Placement = turn(11, -4, 6, (1, 2, 0), 48), turn(3, 9, 1, (0, 1, 3), -37)
    doc.recompute()
    moved.Placement = turn(4, 5, 6, (0, 1, 1), 25)
    doc.recompute()
    of = {"pattern_type": "components", "objects": [(part, "")], "quantity": 3}
    lines = {f.Role: f for f in part.Origin.OriginFeatures}
    steps = [
        component_pattern.build("rectangular", dict(of, direction=(lines["X_Axis"], ""), distance=70.0, distribution="spacing")),
        component_pattern.build("circular", dict(of, axis=(lines["Z_Axis"], ""))),
        component_pattern.build("mirror", dict(of, plane=(lines["YZ_Plane"], ""))),
    ]
    doc.recompute()
    probe = doc.addObject("Part::Feature", "Probe")  # (a shape that is set on a step gets that step's names)

    def look(shape):
        near = lambda point: tuple(round(c, 6) + 0.0 for c in point)
        names = sorted((e, n.split(";")[0]) for n, e in shape.ElementMap.items())
        return [near(v.Point) for v in shape.Vertexes], [near(f.CenterOfMass) + (f.Orientation,) for f in shape.Faces], names

    def by_steps(copy, step):
        shape = bodies.global_shape(copy.Source)
        shape.transformShape(step.Moves[copy.Index].toMatrix(), True)
        plane = component_pattern.mirror_plane(step)
        probe.Shape = bodies.to_local(shape.mirror(*plane) if plane else shape, instances.copy_body(copy))
        return look(probe.Shape)

    for step in steps:
        found = [(c, by_steps(c, step)) for p in component_pattern.copies(step) for c, *_ in instances.copy_features(p)]
        wrong = [c.Name for c, want in found if look(c.Shape) != want or not c.Shape.Placement.isIdentity()]
        check(found and all(want[2] for _c, want in found) and not wrong, "the copies of a %s stand right" % step.Label, wrong)
    row = [c for p in component_pattern.copies(steps[0]) for c, *_ in instances.copy_features(p)]
    baked, times = bodies.baked, []
    bodies.baked = lambda shape: times.append(1) or baked(shape)
    try:
        for copy in row:
            copy.Proxy._known = []
            copy.touch()
        doc.recompute()
    finally:
        bodies.baked = baked
    check(not times, "... and are not copied from place to place", len(times))


def main():
    for case in (once, same, from_file, failed, drawn, placed):
        try:
            case()
        except Exception:
            import traceback

            check(False, case.__name__, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("copies once done %d" % _count[0], flush=True)
