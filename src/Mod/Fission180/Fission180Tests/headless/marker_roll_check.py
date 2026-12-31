# SPDX-License-Identifier: LGPL-2.1-or-later
"""The history marker moved to every place of a design and back, with changes, Undo and Redo in between
(timeline_ops.roll, marker_roll), in real FreeCAD without a window; run by
Fission180Tests/unit/test_marker_roll_freecad.py. Prints "marker roll BAD <what>" for every failed check and
"marker roll done <n>" at the end.

Two designs are made the same way and go the same way: in one the marker's move makes only what it changes, in the
other FreeCAD computes all that hangs on the bodies, as it did before 2026-12-29. After each step of the way every
shape, the names of its faces, every place and every joint has to be the same in both. Four designs go that way: one
with all kinds of copies and joints, one whose components the marker moves, one with configurations (another one of
them is activated right after the marker moved), and one of which another open design shows a part."""

import contextlib
import math
import os
import random
import tempfile

import FreeCAD as App
import Part

V = App.Vector
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\nmarker roll %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else str(detail)[:1500]), flush=True)


class _Computed:
    """Names of what is computed in the block, in order."""

    def __enter__(self):
        self.names = []
        App.addDocumentObserver(self)
        return self

    def __exit__(self, *_exc):
        App.removeDocumentObserver(self)

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def _box(body, name, size, at=(0, 0, 0)):
    box = body.newObject("PartDesign::AdditiveBox", name)
    box.Length, box.Width, box.Height = size
    box.AttachmentOffset = App.Placement(V(*at), App.Rotation())
    body.Document.recompute()
    return box


def _pick(part, body, element):
    from fission180 import joints

    pick = joints.Pick(part, body, element)
    return pick, joints.snap_candidates(pick)[0]


def _design(name):
    """Three components with two steps each, made in turn; a linked copy of the first; a component with another in it
    and a copy of that; joints of both kinds on them, made before and after later steps; a binder on a body and on a
    whole component; bodies combined; a Mirror of a component."""
    from fission180 import combine, component_pattern, components, instances, joints

    doc = App.newDocument(name)
    doc.UndoMode = 1
    parts, plates = [], []
    for i in range(3):
        part = components.new_component(doc, "Part%d" % i)
        plates.append(components.new_body_in(doc, part, "Plate%d" % i))
        _box(plates[i], "First%d" % i, (20, 20, 5))
        part.Placement.Base = V(40 * i, 0, 0)
        doc.recompute()
        parts.append(part)
    sides = [_pick(parts[i], plates[i], "Face6") for i in range(2)]
    joints.create_joint(doc, "revolute", *sides[0], *sides[1])
    doc.recompute()
    copy = instances.make_instance(parts[0], placement=App.Placement(V(0, 100, 0), App.Rotation()))
    doc.recompute()
    outer = components.new_component(doc, "Outer")
    inner = components.new_component(doc, "Inner", parent=outer)
    knob = components.new_body_in(doc, inner, "Knob")
    _box(knob, "KnobFirst", (6, 6, 6))
    outer.Placement.Base = V(0, 200, 0)
    doc.recompute()
    for i in range(3):
        _box(plates[i], "Second%d" % i, (5, 5, 10 + i))
    joints.create_as_built_joint(doc, "rigid", parts[2], parts[1])
    joints.create_as_built_joint(doc, "revolute", copy, outer, *_pick(outer, knob, "Face6"))
    doc.recompute()
    instances.make_instance(outer, placement=App.Placement(V(0, 300, 0), App.Rotation()))
    doc.recompute()
    taker = components.new_body_in(doc, components.new_component(doc, "Taker"), "Taker")
    _box(taker, "TakerFirst", (4, 4, 4), (0, 0, 50))
    for what, support in (("Whole", parts[1]), ("Alone", plates[0])):
        binder = taker.newObject("PartDesign::SubShapeBinder", what)
        binder.Support = support
        doc.recompute()
    tool = components.new_body_in(doc, taker.getParentGeoFeatureGroup(), "Tool")
    _box(tool, "ToolFirst", (4, 4, 9), (2, 2, 50))
    combine.build({"target": taker, "tools": [tool], "keep_tools": True})
    doc.recompute()
    _box(tool, "ToolSecond", (1, 1, 20), (0, 0, 50))
    _box(knob, "KnobSecond", (2, 2, 12))
    joints.ground(parts[1])
    across = {f.Role: f for f in parts[0].Origin.OriginFeatures}["YZ_Plane"]
    component_pattern.build("mirror", {"pattern_type": "components", "objects": [(parts[2], "")], "plane": (across, "")})
    doc.recompute()
    _box(plates[2], "Third2", (3, 3, 30))
    plates[0].newObject("PartDesign::Plane", "Later")
    doc.recompute()
    return doc


def _facts(doc):
    out = {}
    for obj in doc.Objects:
        for name in ("Placement", "Placement1", "Placement2"):
            if name in obj.PropertiesList:
                place = getattr(obj, name)
                out[obj.Name, name] = [round(x, 5) + 0.0 for x in tuple(place.Base) + tuple(place.Rotation.Q)]
        if obj.isDerivedFrom("Part::Feature"):
            shape = obj.Shape
            out[obj.Name, "Shape"] = None if shape.isNull() else (
                round(shape.Volume, 5), round(shape.Area, 5), [round(x, 5) + 0.0 for x in shape.BoundBox.Center],
                len(shape.Faces), len(shape.ElementMap),
            )  # fmt: skip
        if "Invalid" in obj.State or "Error" in obj.State:
            out[obj.Name, "red"] = obj.getStatusString()
    return out


def _differ(one, other):
    return {k: (one.get(k), other.get(k)) for k in set(one) | set(other) if one.get(k) != other.get(k)}


@contextlib.contextmanager
def _as_before():
    """FreeCAD computes all that hangs on the bodies, and on a component that the marker moves back or on."""
    from fission180 import marker_roll

    kept, marker_roll.only_what_changes = marker_roll.only_what_changes, lambda doc: contextlib.nullcontext(["all"])
    try:
        yield
    finally:
        marker_roll.only_what_changes = kept


def _roll(doc, slot):
    from fission180 import timeline_core as core
    from fission180 import timeline_ops as ops

    tips, before = core.marker_for_slot(ops.timeline(doc, deps=False), slot)
    ops.roll(doc, tips, before=before)


def _change(doc, step, prop, value):
    from fission180 import timeline_ops as ops

    doc.openTransaction("Change")
    if doc.getObject(step) is not None:
        setattr(doc.getObject(step), prop, value)
    ops.recompute(doc)
    doc.commitTransaction()


def _back(doc, which):
    """Undo or Redo as the program does it: True when nothing had to be built for it."""
    from fission180 import timeline_ops as ops
    from fission180 import undo_fast

    getattr(doc, which)()
    if undo_fast.settle_without_rebuild(doc):
        return True
    ops.recompute(doc)
    return False


def _way(count, slots, rows=0):
    """The same way through the design each time: marker moves, sizes changed at a marker, Undo and Redo; in a design
    with configurations (`rows`), another one of them right after the marker moved."""
    chance = random.Random(29)
    steps = [("roll", 0), ("roll", slots)]
    steps += [("roll", slot) for slot in range(slots - 1, 0, -1)] + [("roll", slot) for slot in range(1, slots + 1)]
    sizes = ["First0", "First1", "First2", "KnobFirst", "ToolFirst", "Second2", "TakerFirst"]
    while len(steps) < count:
        kind = chance.choice(("roll", "roll", "roll", "change", "undo", "undo", "redo"))
        if kind == "roll":
            steps.append((kind, chance.randint(0, slots)))
            if rows and chance.random() < 0.6:
                steps.append(("row", chance.randrange(rows)))
        elif kind == "change":
            steps.append((kind, chance.choice(sizes), "Length", chance.choice((7, 8, 9, 21, 22, 23))))
        else:
            steps.append((kind,))
    return steps + [("roll", slots)]


def _go(doc, step):
    if step[0] == "roll":
        return _roll(doc, step[1])
    if step[0] == "change":
        return _change(doc, *step[1:])
    if step[0] == "row":
        from fission180 import configurations as conf

        rows = [row["id"] for row in conf.load(doc)["rows"]]
        return conf.activate(doc, rows[step[1]])
    if (doc.UndoCount if step[0] == "undo" else doc.RedoCount) == 0:
        return None
    return _back(doc, step[0])


def _another(name):
    """A component moved by a captured move, with a joint on it, a binder on its body and a Mirror of it; copies of
    another along an arc, which start next to the middle of its shape; a body with a step that fails between two
    others."""
    from fission180 import component_move, component_pattern, components, instances, joints, move, timeline_ops

    doc = App.newDocument(name)
    doc.UndoMode = 1
    parts, bodies = [], []
    for i in range(3):
        parts.append(components.new_component(doc, "Part%d" % i))
        bodies.append(components.new_body_in(doc, parts[i], "Plate%d" % i))
        _box(bodies[i], "First%d" % i, (20, 20, 5))
    instances.make_instance(parts[0], placement=App.Placement(V(0, 100, 0), App.Rotation()))
    doc.recompute()
    taker = components.new_body_in(doc, components.new_component(doc, "Taker"), "Taker")
    binder = taker.newObject("PartDesign::SubShapeBinder", "Alone")
    binder.Support = bodies[1]
    doc.recompute()
    options = move.with_defaults({"components": [parts[1]], "move_type": "translate", "dx": 50.0})
    component_move.record(options, {parts[1].Name: App.Placement(parts[1].Placement)})
    component_move.apply_history(doc)
    timeline_ops.recompute(doc)
    joints.create_as_built_joint(doc, "revolute", parts[0], parts[1], *_pick(parts[1], bodies[1], "Face6"))
    doc.recompute()
    across = {f.Role: f for f in parts[0].Origin.OriginFeatures}["YZ_Plane"]
    component_pattern.build("mirror", {"pattern_type": "components", "objects": [(parts[1], "")], "plane": (across, "")})
    rail = taker.newObject("Sketcher::SketchObject", "Rail")
    rail.Placement = App.Placement(V(), App.Rotation(V(1, 0, 0), 90))
    rail.addGeometry(Part.ArcOfCircle(Part.Circle(V(), V(0, 0, 1), 50), 0.0, math.pi / 2))
    doc.recompute()
    component_pattern.build("path", {
        "pattern_type": "components", "objects": [(parts[0], "")], "path": (rail, "Edge1"), "quantity": 3,
        "distance": 10.0, "distribution": "spacing", "orientation": "identical",
    })  # fmt: skip
    doc.recompute()
    wrong = bodies[2].newObject("PartDesign::Fillet", "Wrong")
    wrong.Base = (doc.First2, ["Edge1"])
    wrong.Radius = 90
    timeline_ops.recompute(doc)
    for i in range(3):
        _box(bodies[i], "Second%d" % i, (5, 5, 10 + i))
    timeline_ops.recompute(doc)
    return doc


def _configured(name):
    """The first design with configurations: sizes of steps before and after most places of the marker, a step that is
    off in one, a part that is hidden in another."""
    from fission180 import configurations as conf
    from fission180 import parameters

    doc = _design(name)
    for size, value, step, prop in (("long", "20 mm", doc.First0, "Length"), ("high", "12 mm", doc.KnobSecond, "Height")):
        parameters.add_user(doc, size, "mm", value)
        step.setExpression(prop, "Parameters." + size)
    doc.recompute()
    conf.create(doc)
    size, later, off, eye = conf.add_columns(doc, [
        conf.aspect_for(doc, "parameter", name="long"), conf.aspect_for(doc, "parameter", name="high"),
        conf.aspect_for(doc, "suppress", doc.Second1), conf.aspect_for(doc, "visible", doc.Component002),
    ])  # fmt: skip
    long, bare = conf.add_rows(doc, 2)
    conf.set_cells(doc, [(long, size, "30 mm"), (long, later, "15 mm"), (bare, off, True), (bare, eye, False)])
    return doc


def _shown_elsewhere(name):
    """The first design, saved, with a component and a body of it shown in another open design: its App::Link of the
    one, its binder on the other."""
    doc = _design(name)
    folder = tempfile.mkdtemp()
    doc.saveAs(os.path.join(folder, name + ".FCStd"))
    other = App.newDocument(name + "Shows")
    other.saveAs(os.path.join(folder, name + "Shows.FCStd"))
    other.addObject("App::Link", "Shown").LinkedObject = doc.Component
    binder = other.addObject("PartDesign::SubShapeBinder", "Taken")
    binder.Support = doc.Plate2 if doc.getObject("Plate2") else doc.Second2.getParentGeoFeatureGroup()
    other.recompute()
    return doc


def _elsewhere(doc):
    """The design that shows `doc`, if there is one."""
    return next((d for d in App.listDocuments().values() if d.Name == doc.Name + "Shows"), None)


def _walk(name, build, count, way=None):
    """One design taken along the way: its facts after each step, and more about each."""
    from fission180 import configurations, edit_marker, joints, undo_fast
    from fission180 import timeline_ops as ops

    doc = build(name)
    other = _elsewhere(doc)
    facts, told = [_facts(doc)], []
    rows = len(configurations.load(doc)["rows"]) if configurations.is_configured(doc) else 0
    way = way or _way(count, len(ops.timeline(doc, deps=False).items), rows)
    for step in way:
        waited = bool(edit_marker._to_compute(doc))
        with _Computed() as made:
            still = _go(doc, step)
        told.append((still, made.names, undo_fast._dirty(doc), waited))
        joints.after_rebuild(doc)  # (as the window does a moment later: a joint finds its face again, parts follow)
        facts.append(_facts(doc))
        if other is not None:  # (FreeCAD marks what shows a part in another design; the person computes that one)
            other.recompute()
            facts[-1].update({("elsewhere",) + key: fact for key, fact in _facts(other).items()})
    if other is not None:
        App.closeDocument(other.Name)
    App.closeDocument(doc.Name)
    return way, facts, told


def _check_both_ways(build, count, red, less):
    way, quick, told = _walk("MarkerQuick", build, count)
    with _as_before():
        _way_there, whole, told_whole = _walk("MarkerWhole", build, count, way)
    _print([k[0] for k in quick[0] if k[1] == "red"] == red, "the design is built", quick[0])
    wrong = [(n - 1, way[n - 1], _differ(quick[n], whole[n])) for n in range(1, len(way) + 1) if quick[n] != whole[n]]
    for one in wrong[:12]:
        print("DIFFER", str(one)[:1500])
    _print(quick[0] == whole[0], "the two designs are the same", _differ(quick[0], whole[0]))
    _print(not wrong, "every step of the way: the same shapes, places and joints", (len(wrong), wrong[:1]))
    built = [(n, way[n]) for n in range(len(way)) if told[n][0] is False and told_whole[n][0] is not False]
    _print(not built, "Undo and Redo build nothing that they did not build before", built)
    waits = [(n, way[n], told[n][2]) for n in range(len(way)) if way[n][0] == "roll" and told[n][2]]
    _print(not waits, "the marker leaves nothing to compute", waits)
    # (all of it is computed as before when something waited before the marker moved)
    rolls = [n for n in range(len(way)) if way[n][0] == "roll" and not told[n][3] and not told_whole[n][3]]
    print("rolls with nothing waiting: %d of %d" % (len(rolls), sum(step[0] == "roll" for step in way)))
    if any(key[0] == "elsewhere" for key in quick[-1]):
        _print(len({str(of.get(("elsewhere", "Taken", "Shape"))) for of in quick[1:]}) > 2, "the other design followed", 0)
    made = [sum(len(of[n][1]) for n in rolls) for of in (told, told_whole)]
    _print(made[0] < made[1] * less, "the marker's moves compute less", made)


def main():
    from fission180 import doc_epoch, instances, joints, timeline_ops, undo_fast

    try:
        joints.own_solver_off()  # (as the window has it: FreeCAD's solver moves parts in the middle of a recompute)
        doc_epoch.install()
        timeline_ops.install_guard()
        undo_fast.install()
        instances.install_watch()
        _check_both_ways(_design, 140, [], 0.45)
        _check_both_ways(_another, 90, ["Wrong"], 0.9)
        _check_both_ways(_configured, 130, [], 0.5)
        _check_both_ways(_shown_elsewhere, 80, [], 0.5)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        _print(False, "raised", exc)
    from PySide import QtCore

    # (what the watch asked for its next turn: there is none here, and at the program's end Python is gone before Qt)
    (QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])).processEvents()
    print("\nmarker roll done %d" % _count[0], flush=True)
