# SPDX-License-Identifier: LGPL-2.1-or-later
"""The mesh bodies of a component in its linked copies (fission180/mesh_copies.py), in real FreeCAD without a
window, run by Fission180Tests/unit/test_mesh_copies_freecad.py. Prints "copies ok|BAD <what>", "copies done <n>".

The part is a block of 30 x 20 x 15 in a component. Where each copy must stand is worked out here with plain
numbers (moves and turns of its eight corners); files are read by print_files_check's own readers."""

import os
import shutil
import tempfile

import FreeCAD as App
import numpy as np

from fission180 import components, instances, mesh, mesh_copies
from Fission180Tests.headless import print_files_check as files
from Fission180Tests.headless.flood import closed_spaces
from Fission180Tests.headless.lattice_check import V, call

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("\ncopies %s %s" % ("ok" if ok else "BAD", what), flush=True)


def ends(doc):
    return mesh.mesh_bodies(doc)


def copies(doc):
    return [m for m in ends(doc) if mesh_copies.is_copy(m)]


def part_named(doc, label):
    return next(p for p in components.list_components(doc) if p.Label == label)


def box(obj):
    b = mesh.global_mesh(obj).BoundBox
    return np.array([b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax])


def corners(size, move):
    """The box round a block of this size from the origin, after `move` (a function of a point)."""
    p = np.array([move(np.array([x, y, z], dtype=float))
                  for x in (0, size[0]) for y in (0, size[1]) for z in (0, size[2])])
    return np.concatenate([p.min(axis=0), p.max(axis=0)])


def near(a, b, by=2e-3):
    return bool(np.abs(np.asarray(a) - np.asarray(b)).max() < by)


def volumes(doc):
    return [round(mesh.signed_volume(m.Mesh), 2) for m in ends(doc)]


def start(name, lattice=True):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    call("new_component", label="Arm")
    call("primitive", kind="box", length=30, width=20, height=15, name="Block")
    if lattice:
        call("lattice", body="Block", refinement="low", solidity=25, name="Light")
    return doc


def say(tool, **args):
    ok, text = call(tool, **args)
    if not ok:
        _print(False, "%s %s: %s" % (tool, args, text))
    return text


def check_follow():
    """Made, moved and turned, changed, undone, suppressed, saved and opened, another step on it."""
    folder = tempfile.mkdtemp()
    doc = start("Follow")
    try:
        text = say("copy_component", component="Arm", dx=60)
        copy = copies(doc)
        _print(len(copy) == 1 and "without" not in text, "one copy of the lattice: %s" % text)
        first = [m for m in ends(doc) if m not in copy][0]
        v = mesh.signed_volume(first.Mesh)
        _print(near(box(copy[0]), [60, 0, 0, 90, 20, 15]) and abs(mesh.signed_volume(copy[0].Mesh) - v) < 0.01 * v,
               "60 to the right, as heavy: %s" % box(copy[0]).round(3))
        part = components.container_of(copy[0])
        part.Placement = App.Placement(V(10, 20, 30), App.Rotation(V(0, 0, 1), 90))
        doc.recompute()
        turned = corners((30, 20, 15), lambda p: np.array([10 - p[1], 20 + p[0], 30 + p[2]]))
        _print(near(box(copy[0]), turned), "turned by 90 degrees and moved: %s, by hand %s" % (box(copy[0]), turned))
        components.container_of(first).Placement = App.Placement(V(-100, 0, 7), App.Rotation(V(1, 0, 0), 90))
        doc.recompute()
        _print(near(box(copy[0]), turned) and near(box(first), [-100, -15, 7, -70, 0, 27]),
               "the original moved: the copy stays: %s" % box(copy[0]))
        path = os.path.join(folder, "two.3mf")
        text = say("export", path=path)
        parts, _unit = files.read(path)
        _print(len(parts) == 2 and "lack" not in text
               and all(files.open_edges(t) == 0 and abs(files.volume(t) - v) < 0.001 * v for _n, t, *_ in parts),
               "3MF: %d closed bodies, volumes %s" % (len(parts), [round(files.volume(p[1]), 1) for p in parts]))
        text = say("print_part", path=os.path.join(folder, "print.3mf"))
        _print('"bodies":["Light","Light"]' in text.replace(" ", ""), "3D Print has both: %s" % text[-300:])
        text = say("edit_step", step=[o for o in doc.Objects if o.TypeId.endswith("AdditiveBox")][0].Name,
                   set={"length": 45})
        turned = corners((45, 20, 15), lambda p: np.array([10 - p[1], 20 + p[0], 30 + p[2]]))
        now = volumes(doc)
        _print(len(copies(doc)) == 1 and near(box(copies(doc)[0]), turned) and abs(now[0] - now[1]) < 0.01 * v,
               "the block longer: both follow: %s %s" % (now, box(copies(doc)[0])))
        say("undo")
        _print(len(copies(doc)) == 1 and all(abs(x - v) < 0.001 * v for x in volumes(doc)), "undone: %s" % volumes(doc))
        say("suppress_step", steps=[first.Name])
        solids = [b for b in instances.bodies.present_bodies(doc) if instances.bodies.has_solid(b)]
        _print(not ends(doc) and len(solids) == 2, "suppressed: no mesh, two solids: %s %s" % (volumes(doc), len(solids)))
        say("undo")
        _print(len(copies(doc)) == 1 and all(abs(x - v) < 0.001 * v for x in volumes(doc)),
               "and back: %s" % volumes(doc))
        step = mesh.new_step(doc, "MeshScale", first)
        step.Factor = 2.0
        from fission180 import timeline_ops

        timeline_ops.recompute(doc)
        two = copies(doc)
        _print(len(two) == 1 and two[0].Source is step and near(volumes(doc), [8 * v] * 2, 0.02 * v),
               "a mesh step on the original: both have it: %s" % volumes(doc))
        where = os.path.join(folder, "copies.FCStd")
        doc.recompute()
        want = box(two[0])
        doc.saveAs(where)
        App.closeDocument(doc.Name)
        doc = App.openDocument(where)
        two = copies(doc)
        _print(len(two) == 1 and near(box(two[0]), want) and near(volumes(doc), [8 * v] * 2, 0.02 * v),
               "saved and opened: %s" % volumes(doc))
        two[0].Source.Factor = 1.0
        timeline_ops.recompute(doc)
        _print(near(volumes(doc), [v] * 2, 0.02 * v), "and changed then: %s" % volumes(doc))
    finally:
        App.closeDocument(doc.Name)
        shutil.rmtree(folder, ignore_errors=True)


def check_later():
    """The copy is there first, the lattice comes afterwards; undo takes both away, redo brings both."""
    doc = start("Later", False)
    try:
        say("copy_component", component="Arm", dx=60)
        block = [o for o in doc.Objects if o.TypeId.endswith("AdditiveBox")][0].getParentGeoFeatureGroup()
        text = say("lattice", body=block.Name, refinement="low", name="Light")
        _print(len(ends(doc)) == 2 and len(copies(doc)) == 1 and near(box(copies(doc)[0]), [60, 0, 0, 90, 20, 15]),
               "a lattice in a component with a copy: both get it: %s" % text[:200])
        say("undo")
        solids = [b for b in instances.bodies.present_bodies(doc) if instances.bodies.has_solid(b)]
        _print(not ends(doc) and len(solids) == 2, "undone: %s, %d solids" % (volumes(doc), len(solids)))
        say("redo")
        _print(len(ends(doc)) == 2 and len(copies(doc)) == 1, "redone: %s" % volumes(doc))
        name = copies(doc)[0].Name
        text = say("lattice", lattice=name, solidity=50, refinement="low")
        now = volumes(doc)
        _print(len(now) == 2 and abs(now[0] - now[1]) < 1 and now[0] > 5000, "changed through the copy: %s" % now)
        from fission180 import material

        material.assign(copies(doc)[0], next(row[0] for row in material.LIBRARY if material.entry(row[0])))
        _print([material.key_of(m) for m in ends(doc)] == [material.key_of(ends(doc)[0])] * 2
               and material.key_of(ends(doc)[0]) != "", "the copy weighs as the original's material")
        say("delete_step", step=[m for m in ends(doc) if not mesh_copies.is_copy(m)][0].Name)
        _print(not ends(doc), "the lattice deleted: gone from both: %s" % volumes(doc))
    finally:
        App.closeDocument(doc.Name)


def check_pattern():
    """A row, a mirror, a component in a component, the original deleted."""
    doc = start("Pattern")
    try:
        say("pattern_components", component="Arm", kind="rectangular", quantity=3, distance=50, direction="x")
        found = sorted(tuple(box(m).round(2)) for m in ends(doc))
        _print([f[0] for f in found] in ([0, 25, 50], [0, 50, 100]) and len(copies(doc)) == 2, "a row of 3: %s" % found)
        v = mesh.signed_volume([m for m in ends(doc) if not mesh_copies.is_copy(m)][0].Mesh)
        say("undo")
        _print(len(ends(doc)) == 1, "undone: %s" % volumes(doc))
        from fission180 import component_pattern, timeline_ops

        source = part_named(doc, "Arm")
        doc.addObject("PartDesign::Body", "Planes")
        plane = next(o for o in doc.Objects if getattr(o, "Role", "") == "YZ_Plane"
                     and not components.is_inside(o, source))
        component_pattern.build("mirror", {"pattern_type": "components", "objects": [(source, "")],
                                           "plane": (plane, "")})
        timeline_ops.recompute(doc)
        found = copies(doc)
        m = found[0].Mesh
        _print(len(found) == 1 and near(box(found[0]), [-30, 0, 0, 0, 20, 15])
               and abs(mesh.signed_volume(m) - v) < 0.001 * v and m.isSolid(),
               "mirrored: on the other side, facing out: %s %.1f" % (box(found[0]), mesh.signed_volume(m)))
        # (each point of the original, mirrored by hand, is a point of the copy)
        one = mesh._arrays([x for x in ends(doc) if x is not found[0]][0].Mesh)[0] * [-1, 1, 1]
        other = mesh._arrays(mesh.global_mesh(found[0]))[0]
        _print(np.abs(one[np.lexsort(one.round(3).T)].sum(0) - other.sum(0)).max() < 1.0, "point for point")
    finally:
        App.closeDocument(doc.Name)
    doc = start("Heir")
    try:
        say("copy_component", component="Arm", dx=60)
        say("copy_component", component="Arm", dy=60)
        v = volumes(doc)[0]
        source = part_named(doc, "Arm")
        doc.openTransaction("Delete")
        handed = instances.hand_over(source)
        components.remove(doc, source)
        instances.crown(handed)
        from fission180 import timeline_ops

        timeline_ops.recompute(doc)
        doc.commitTransaction()
        found = sorted(tuple(box(m).round(2)) for m in ends(doc))
        _print(len(found) == 2 and len(copies(doc)) == 1 and near(volumes(doc), [v] * 2, 0.01 * v)
               and found == [(0, 60, 0, 30, 80, 15), (60, 0, 0, 90, 20, 15)],
               "the original deleted: a copy takes over with its lattice: %s" % found)
        for step in [o for o in doc.Objects if mesh.kind(o) == "Lattice"]:
            step.Solidity = 50.0
        timeline_ops.recompute(doc)
        now = volumes(doc)
        _print(len(now) == 2 and near(now[:1], now[1:], 1.0) and now[0] > v * 1.2, "and the other follows it: %s" % now)
    finally:
        App.closeDocument(doc.Name)


def dry(obj):
    """How many empty spaces of this mesh body water does not get into (flood.py knows nothing of lattices)."""
    points, facets = mesh._arrays(mesh.global_mesh(obj))
    return len([v for v in closed_spaces(points, facets, 0.1) if v > 0.1 * 6.0**3])


def mouths(obj, axis, at):
    """How much of the flat side of a block in the plane `axis` = `at` its holes take away (the side is 20 x 15)."""
    points, facets = mesh._arrays(mesh.global_mesh(obj))
    t = points.astype(float)[facets]
    t = t[(np.abs(t[:, :, axis] - at) < 1e-3).all(axis=1)]
    return 300.0 - 0.5 * float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum())


def check_drained():
    """Blend Distance and Drain Holes are in the linked copies too, on the side they were picked for."""
    doc = start("Drained")
    try:
        step = next(o for o in doc.Objects if mesh.kind(o) == "Lattice")
        say("copy_component", component="Arm", dx=60)
        say("copy_component", component="Arm", dy=60)
        _print([dry(m) for m in ends(doc)] == [2, 2, 2], "closed all round: two dry spaces in each")
        before = volumes(doc)[0]
        text = say("lattice", lattice="Light", blend=0.8, drain={"diameter": 2.5, "faces": {"normal": [1, 0, 0]}})
        now = volumes(doc)
        want = 2 * np.pi * 1.25**2
        _print("2 drain holes of 2.5 mm" in text and step.Blend.Value == 0.8 and len(copies(doc)) == 2
               and near(now, [now[0]] * 3, 0.5) and now[0] < before - want and [dry(m) for m in ends(doc)] == [0, 0, 0],
               "blended and drained: all three alike, none dry: %s" % now)
        sides = [mouths(m, 0, x) for m, x in sorted(((m, box(m)[3]) for m in ends(doc)), key=lambda q: q[1])]
        _print(near(sides, [want] * 3, 0.1), "two round holes in the picked side of each: %s mm2, by hand %.2f" % (
            np.round(sides, 2), want))
        # the original deleted: a copy takes over, and is worked out anew with its holes on that side
        from fission180 import timeline_ops

        source = part_named(doc, "Arm")
        handed = instances.hand_over(source)
        components.remove(doc, source)
        instances.crown(handed)
        for one in [o for o in doc.Objects if mesh.kind(o) == "Lattice"]:
            one.DrainDiameter = 3.0
        timeline_ops.recompute(doc)
        sides = [mouths(m, 0, box(m)[3]) for m in ends(doc)]
        _print(len(sides) == 2 and near(sides, [2 * np.pi * 1.5**2] * 2, 0.1) and [dry(m) for m in ends(doc)] == [0, 0],
               "the original deleted, the holes made 3 mm: %s mm2, by hand %.2f" % (np.round(sides, 2), 2 * np.pi * 1.5**2))
    finally:
        App.closeDocument(doc.Name)


def check_nested():
    """A component in a component: a copy of the outer one has the inner one's lattice at its place."""
    doc = App.newDocument("Nested")
    doc.UndoMode = 1
    try:
        call("new_component", label="Frame")
        call("new_component", label="Arm")
        call("primitive", kind="box", length=30, width=20, height=15, name="Block")
        call("lattice", body="Block", refinement="low", name="Light")
        arm, frame = part_named(doc, "Arm"), part_named(doc, "Frame")
        if components.container_of(arm) is not frame:
            components.container_of(arm) and components.container_of(arm).removeObject(arm)
            frame.addObject(arm)
        arm.Placement = App.Placement(V(0, 0, 40), App.Rotation(V(0, 0, 1), 90))
        doc.recompute()
        say("copy_component", component="Frame", dx=100)
        _print(len(copies(doc)) == 1 and near(box(copies(doc)[0]), [80, 0, 40, 100, 30, 55]),
               "the copy of the outer component: %s" % [box(m) for m in ends(doc)])
        say("copy_component", component=arm.Name, dy=200)
        _print(sorted(tuple(box(m).round(1))[:3] for m in ends(doc))
               == [(-20, 0, 40), (-20, 200, 40), (80, 0, 40), (80, 200, 40)], "the inner one copied: the outer copy gets that too: %s" % [
            tuple(box(m).round(1)) for m in ends(doc)])
    finally:
        App.closeDocument(doc.Name)


def check_files():
    """Configurations, a STEP file (it says what it leaves out), the pictures' bodies, and a copy that lacks
    its mesh is told of."""
    folder = tempfile.mkdtemp()
    doc = start("Files")
    try:
        say("copy_component", component="Arm", dx=60)
        step = [m for m in ends(doc) if not mesh_copies.is_copy(m)][0].Name
        v = volumes(doc)[0]
        say("edit_configurations", action="create")
        say("edit_configurations", action="add_columns", columns=[
            {"kind": "size", "target": step, "size": "Solidity"}, {"kind": "suppress", "target": step}])
        say("edit_configurations", action="add", name="Dense", values={"c2": 50})
        say("edit_configurations", action="add", name="Solid", values={"c3": True})
        say("edit_configurations", action="activate", configuration="Dense")
        now = volumes(doc)
        _print(len(now) == 2 and near(now[:1], now[1:], 1.0) and now[0] > 1.2 * v, "configuration Dense: %s" % now)
        say("edit_configurations", action="activate", configuration="Solid")
        path = os.path.join(folder, "solid.step")
        text = say("export", path=path)
        import Part

        _print(not ends(doc) and abs(Part.read(path).Volume - 18000) < 1, "configuration Solid, STEP: %s" % text[:80])
        say("edit_configurations", action="activate", configuration="Files")
        _print(near(volumes(doc), [v] * 2, 0.01 * v), "the first one again: %s" % volumes(doc))
        ok, text = call("export", path=os.path.join(folder, "none.step"))
        _print(not ok and "holds solid bodies only" in text, "a STEP file of meshes alone is refused: %s" % text[:200])
        doc.removeObject(copies(doc)[0].Name)
        text = say("export", path=os.path.join(folder, "one.3mf"))
        _print("1 mesh body" in text and "lack" in text, "a copy without its mesh is told of: %s" % text[:300])
    finally:
        App.closeDocument(doc.Name)
        shutil.rmtree(folder, ignore_errors=True)


CASES = {"files": check_files, "follow": check_follow, "later": check_later, "pattern": check_pattern, "nested": check_nested,
         "drained": check_drained}


def main(names=None):
    for name in names or os.environ.get("COPIES_CASES", "").split() or CASES:
        print("\ncopies start %s" % name, flush=True)
        try:
            CASES[name]()
        except Exception:
            import traceback

            _print(False, "%s: %s" % (name, traceback.format_exc().replace("\n", " | ")))
    print("\ncopies done %d" % _count[0], flush=True)
