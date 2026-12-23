# SPDX-License-Identifier: LGPL-2.1-or-later
"""Volumetric Lattice in real FreeCAD without a window (track C, 2026-12-23; spec:
docs/fission180/dev/briefs/track-c.md). Run in FreeCAD processes of its own by
Fission180Tests/unit/test_lattice_freecad.py. Prints "lattice start <case>", "lattice ok|BAD <what>" and
"lattice done <n>".

What is known from elsewhere: the solids' volumes by hand; a gyroid wall of half thickness s in a cell of
size a fills 2 (3.0915 (s/a) - 8 pi/6 ... (s/a)^3) of it (the tube formula with the surface's known area
and Euler number: test_lattice_core.py), so walls measured in a section must be as thick as that says; a
Cross of round struts of radius r fills 3 pi r^2 - 8 sqrt(2) r^3 of a cell of size 1. The files are read
back by print_files_check's own readers (struct, zipfile, ElementTree), and "no crossing triangles" is
said by mesh_boolean_core.untangle, which works with whole numbers and knows nothing of the lattice."""

import math
import os
import shutil
import tempfile

import FreeCAD as App
import Part

from fission180 import bodies, components, export, lattice, mesh, mesh_boolean_core, parameters
from Fission180Tests.headless import print_files_check as files

_count = [0]
_HOST = []
V = App.Vector


def _print(ok, what):
    _count[0] += 1
    print("\nlattice %s %s" % ("ok" if ok else "BAD", what), flush=True)


def solid(doc, shape, label="Part", part=None):
    """A body holding this solid; in a component when one is given."""
    body = components.new_body_in(doc, part) if part is not None else doc.addObject("PartDesign::Body", "Body")
    body.Label = label
    feature = doc.addObject("Part::Feature", "Solid")
    feature.Shape = shape
    body.BaseFeature = feature
    doc.recompute()
    return body


def fill(doc, body, **values):
    step = mesh.new_step(doc, lattice.KIND, body)
    for name, value in dict({"Refinement": "Low"}, **values).items():
        setattr(step, name, value)
    doc.recompute()
    bodies.sync_consumed(doc)
    return step


def clean(step):
    """Closed, facing out, no triangle through another (an exact check of its own)."""
    points, facets = mesh._arrays(step.Mesh)
    if not (step.Mesh.isSolid() and not step.Mesh.hasNonManifolds() and mesh.signed_volume(step.Mesh) > 0):
        return False
    return mesh_boolean_core.untangle(points, facets) is None


def volume(step):
    return mesh.signed_volume(step.Mesh)


def dome():
    """A cylinder of radius 12 and height 15 with half a ball on it."""
    return Part.makeCylinder(12, 15).fuse(Part.makeSphere(12, V(0, 0, 15))).removeSplitter()


# ------------------------------------------------------------------ the cases
def check_print():
    """A box and a round body with a gyroid: the 3MF and the STL, read back."""
    folder = tempfile.mkdtemp(prefix="fission180-lattice-")
    doc = App.newDocument("Print")
    box = solid(doc, Part.makeBox(30, 24, 18), "Block")
    round_ = solid(doc, dome(), "Dome")
    round_.Placement.Base = V(60, 12, 0)
    doc.recompute()
    # inside the skin of 1.2: a box of 27.6 x 21.6 x 15.6; of the dome a body of radius 10.8
    inside = {"Block": 27.6 * 21.6 * 15.6,
              "Dome": math.pi * 10.8**2 * 13.8 + 2.0 / 3.0 * math.pi * 10.8**3}
    whole = {"Block": 30.0 * 24 * 18, "Dome": math.pi * 144 * 15 + 2.0 / 3.0 * math.pi * 12**3}
    try:
        for body in (box, round_):
            step = fill(doc, body, Solidity=30.0, Refinement="Medium")
            name = body.Label
            _print(not mesh.problem(step) and clean(step), "%s: closed, facing out, nothing crossing: %s %s"
                   % (name, step.StepInfo, mesh.problem(step)))
            want = whole[name] - 0.7 * inside[name]
            got = volume(step)
            _print(abs(got - want) < 0.01 * want, "%s: volume %.1f, by hand %.1f" % (name, got, want))
            for fmt, ending in (("3MF", ".3mf"), ("STL (Binary)", ".stl")):
                path = os.path.join(folder, name + ending)
                export.export_mesh_files(doc, [step], fmt, path)
                parts, unit = files.read(path)
                triangles = parts[0][1]
                ok = (
                    len(parts) == 1
                    and len(triangles) == step.Mesh.CountFacets
                    and files.open_edges(triangles) == 0
                    and abs(files.volume(triangles) - got) < 1e-3 * got
                    and unit in (None, "millimeter")
                )
                b, m = files.box(triangles), mesh.global_mesh(step).BoundBox
                same = max(abs(x - y) for x, y in zip(
                    b, (m.XMin, m.YMin, m.ZMin, m.XMax, m.YMax, m.ZMax))) < 1e-4
                _print(ok and same, "%s%s read back: %d triangles, volume %.1f, box %s" % (
                    name, ending, len(triangles), files.volume(triangles), [round(x, 3) for x in b]))
        b = mesh.global_mesh(round_ and step).BoundBox
        _print(abs(b.XMin - 48) < 0.06 and abs(b.XMax - 72) < 0.06 and abs(b.ZMax - 27) < 0.06,
               "the outside is the body's: %s" % b)
        _print(all(not bodies.is_shown(x) or x.Name in bodies.consumed(doc) for x in (box, round_)),
               "the solid bodies are used up")
    finally:
        App.closeDocument(doc.Name)
        shutil.rmtree(folder, ignore_errors=True)


def check_follow():
    """The step follows its body, undo and redo, saved and opened, suppressed."""
    folder = tempfile.mkdtemp(prefix="fission180-lattice-")
    doc = App.newDocument("Follow")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = 20, 20, 12
    doc.recompute()
    try:
        doc.openTransaction("Lattice")
        step = fill(doc, body, Solidity=25.0, Skin=1.0)
        doc.commitTransaction()
        first, faces = volume(step), step.Mesh.CountFacets
        by_hand = 4800 - 0.75 * 18 * 18 * 10
        _print(abs(first - by_hand) < 0.01 * by_hand, "volume %.1f, by hand %.1f" % (first, by_hand))
        doc.openTransaction("Longer")
        box.Length = 32
        doc.recompute()
        doc.commitTransaction()
        by_hand = 32 * 20 * 12 - 0.75 * 30 * 18 * 10
        _print(abs(volume(step) - by_hand) < 0.01 * by_hand and abs(step.Mesh.BoundBox.XMax - 32) < 1e-5,
               "the body longer: volume %.1f, by hand %.1f" % (volume(step), by_hand))
        doc.undo()
        doc.recompute()
        _print(step.Mesh.CountFacets == faces and abs(volume(step) - first) < 1e-6, "undone: as before")
        doc.undo()
        _print(not mesh.mesh_bodies(doc) and body.Name not in bodies.consumed(doc),
               "undone again: no lattice, the body is back")
        doc.redo()
        step = mesh.mesh_bodies(doc)[0]
        doc.recompute()
        _print(step.Mesh.CountFacets == faces and body.Name in bodies.consumed(doc), "redone")
        step.CellShape = "Cross"
        doc.recompute()
        cross = volume(step)
        _print(clean(step) and step.Mesh.CountFacets != faces, "another cell: %s" % step.StepInfo)
        path = os.path.join(folder, "lattice.FCStd")
        doc.saveAs(path)
        names = body.Name, box.Name, step.Name
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        body, box, step = (doc.getObject(n) for n in names)
        _print(step.CellShape == "Cross" and abs(volume(step) - cross) < 1e-6, "saved and opened: the same mesh")
        step.touch()
        doc.recompute()
        _print(abs(volume(step) - cross) < 1e-6 and not mesh.problem(step), "worked out again: the same")
        box.Height = 20
        doc.recompute()
        by_hand = 8000 - 0.75 * 18 * 18 * 18
        _print(abs(volume(step) - by_hand) < 0.012 * by_hand,
               "opened, then the body higher: %.1f, by hand %.1f" % (volume(step), by_hand))
        from fission180 import timeline_ops

        timeline_ops.suppress_many(doc, [step.Name], True)
        doc.recompute()
        _print(body.Name not in bodies.consumed(doc) and bodies.is_suppressed(step), "suppressed: the body is back")
        timeline_ops.suppress_many(doc, [step.Name], False)
        doc.recompute()
        _print(body.Name in bodies.consumed(doc) and abs(volume(step) - by_hand) < 0.012 * by_hand,
               "unsuppressed: the lattice is back")
    finally:
        App.closeDocument(doc.Name)
        shutil.rmtree(folder, ignore_errors=True)


def check_places():
    """A component that is moved, two bodies, a mesh body, a parameter, inches."""
    doc = App.newDocument("Places")
    try:
        part = doc.addObject("App::Part", "Component")
        body = solid(doc, Part.makeBox(20, 16, 12), part=part)
        step = fill(doc, body)
        points = mesh._arrays(step.Mesh)[0]
        _print(components.container_of(step) is part if hasattr(components, "container_of")
               else step in part.Group, "the lattice is in the body's component")
        part.Placement = App.Placement(V(500, 20, -3), App.Rotation(V(1, 2, 3), 40))
        doc.recompute()
        again = mesh._arrays(step.Mesh)[0]
        _print(len(points) == len(again) and abs(points - again).max() < 1e-3,
               "a component that moves takes its lattice along, cell for cell")
        step.Solidity = 45.0
        doc.recompute()
        by_hand = 3840 - 0.55 * 17.6 * 13.6 * 9.6
        _print(clean(step) and abs(volume(step) - by_hand) < 0.012 * by_hand,
               "worked out where it stands: %.1f, by hand %.1f" % (volume(step), by_hand))
        # a mesh body, filled again; and one that is open
        ball = doc.addObject("Mesh::Feature", "Scan")
        import Mesh

        ball.Mesh = Mesh.createSphere(12.0, 60)
        inner = fill(doc, ball, CellShape="Octet", Solidity=20.0, Skin=1.5)
        by_hand = 4.0 / 3.0 * math.pi * (12**3 - 0.8 * 10.5**3)
        _print(clean(inner) and abs(volume(inner) - by_hand) < 0.02 * by_hand,
               "a mesh body: %.1f, by hand %.1f %s" % (volume(inner), by_hand, mesh.problem(inner)))
        open_ = doc.addObject("Mesh::Feature", "Open")
        m = Mesh.createBox(10, 10, 10)
        m.removeFacets([0])
        open_.Mesh = m
        refused = fill(doc, open_)
        _print("not closed" in mesh.problem(refused) and refused.Mesh.CountFacets == 11,
               "an open mesh: %s" % mesh.problem(refused))
        parameters.add_user(doc, "cell", "mm", "5")
        from fission180 import preview

        preview.set_formula(step, "CellSize", "cell * 2")
        doc.recompute()
        count = step.Mesh.CountFacets
        _print(abs(step.CellSize.Value - 10) < 1e-9, "a parameter drives the cell size")
        parameters.set_user(doc, "cell", "4")
        doc.recompute()
        _print(abs(step.CellSize.Value - 8) < 1e-9 and step.Mesh.CountFacets != count, "and it follows it")
        _print([r["label"] for r in parameters._object_rows(step, {})]
               == ["Cell Size", "Solidity", "Skin Thickness"], "Change Parameters lists its numbers")
    finally:
        App.closeDocument(doc.Name)


def check_values():
    """What cannot be done is refused in words, and the body stays as it is."""
    doc = App.newDocument("Values")
    body = solid(doc, Part.makeBox(20, 16, 12))
    step = fill(doc, body)
    good = volume(step)
    try:
        for values, words in (
            ({"Skin": 7.0}, "no room"),
            ({"Solidity": 0.0}, "more than 0"),
            ({"Solidity": 100.0}, "less than 100"),
            ({"CellSize": 0.0}, "cell size"),
            ({"CellSize": 0.05}, "million triangles"),
            ({"DensityBy": "Thickness", "Thickness": 0.0}, "thickness"),
            ({"DensityBy": "Thickness", "Thickness": 9.0}, "left empty"),
            ({"CellSizing": "Non Uniform", "CellSizeY": 0.0}, "cell size"),
            ({"Grading": "Between Faces"}, "Pick the faces"),
        ):
            before = {name: getattr(step, name) for name in values}
            for name, value in values.items():
                setattr(step, name, value)
            doc.recompute()
            said = mesh.problem(step)
            _print(words in said and abs(volume(step) - 3840) < 1e-6,
                   "%s: %s (volume %.1f)" % (values, said, volume(step)))
            for name, value in before.items():
                setattr(step, name, value)
        doc.recompute()
        _print(not mesh.problem(step) and abs(volume(step) - good) < 1e-6, "good values again: the lattice again")
        big = fill(doc, solid(doc, Part.makeBox(8, 8, 8)), CellSize=80.0, Solidity=20.0)
        _print("left empty" in mesh.problem(big) and abs(volume(big) - 512) < 1e-6,
               "a cell far bigger than the body: %s %s" % (big.StepInfo, mesh.problem(big)))
        empty = doc.addObject("PartDesign::Body", "Empty")
        none = fill(doc, empty)
        _print(bool(mesh.problem(none)), "an empty body: %s" % mesh.problem(none))
    finally:
        App.closeDocument(doc.Name)


def call(tool, **args):
    from fission180.ai import headless

    if not _HOST:
        _HOST.append(headless.HeadlessHost())
    answer = headless.call(tool, args, _HOST[0])
    return not answer["is_error"], answer["text"]


def check_ai():
    """The tool of the AI connector."""
    doc = App.newDocument("Ai")
    doc.UndoMode = 1
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body = doc.addObject("PartDesign::Body", "Body")
    body.addObject(box)
    box.Length, box.Width, box.Height = 24, 20, 16
    doc.recompute()
    body.Label = "Handle"
    try:
        ok, text = call("lattice", body="Handle", estimate=True, solidity=30)
        _print(ok and "triangles" in text and not mesh.mesh_bodies(doc), "estimate: %s" % text)
        ok, text = call("lattice", body="Handle", solidity=30, refinement="low", name="Light handle")
        made = mesh.mesh_bodies(doc)
        _print(ok and len(made) == 1 and made[0].Label == "Light handle" and "closed" in text, text)
        step = made[0]
        ok, text = call("lattice", lattice=step.Name, cell_shape="octet", thickness=1.2, cell_size=8,
                        grade={"kind": "along", "axis": "x", "to_thickness": 2.0})
        _print(ok and step.CellShape == "Octet" and step.Grading == "Along a Direction"
               and step.Solidity == 30 and clean(step), text)
        ok, text = call("lattice", lattice=step.Name, grade={
            "kind": "between_faces", "start": {"normal": [0, 0, -1], "count": 1},
            "end": {"normal": [0, 0, 1], "count": 1}, "to_thickness": 0.8}, thickness=2.0)
        _print(ok and len(step.StartFaces) == 1 and clean(step), text)
        ok, text = call("fillet", edges={"all": True}, radius=1)
        _print(not ok and "mesh bodies" in text, "fillet on it: %s" % text)
        ok, text = call("lattice", lattice=step.Name, skin=20)
        _print(not ok and "no room" in text and abs(step.Skin.Value - 1.2) < 1e-9, text)
        ok, text = call("undo")
        ok, text = call("lattice", body="Nobody")
        _print(not ok, text)
    finally:
        App.closeDocument(doc.Name)


CASES = {
    "print": check_print, "follow": check_follow, "places": check_places, "values": check_values,
    "ai": check_ai,
}


def main(names=None):
    names = names or os.environ.get("LATTICE_CASES", "").split()
    for name in names or CASES:
        print("\nlattice start %s" % name, flush=True)
        try:
            CASES[name]()
        except Exception:
            import traceback

            _print(False, "%s: %s" % (name, traceback.format_exc().replace("\n", " | ")))
    print("\nlattice done %d" % _count[0], flush=True)
