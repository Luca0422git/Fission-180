# SPDX-License-Identifier: LGPL-2.1-or-later
"""Volumetric Lattice in real FreeCAD without a window (track C, 2026-12-23; spec:
docs/fission180/dev/briefs/track-c.md). Run in FreeCAD processes of its own by
Fission180Tests/unit/test_lattice_freecad.py. Prints "lattice start <case>", "lattice ok|BAD <what>" and
"lattice done <n>".

What is known from elsewhere: the solids' volumes by hand; how much of a section through the lattice is
filled is measured on the triangles themselves (`filled`), not asked of the lattice. The files are read
back by print_files_check's own readers (struct, zipfile, ElementTree), and "no crossing triangles" is
said by crossings.py, which works with whole numbers and knows nothing of the lattice."""

import math
import os
import shutil
import tempfile
import time

import FreeCAD as App
import Part

from fission180 import bodies, components, export, lattice, mesh, parameters
from Fission180Tests.headless import print_files_check as files
from Fission180Tests.headless.crossings import crossing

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
    if App.GuiUp:
        feature.ViewObject.Visibility = False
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
    return not crossing(points, facets)


def volume(step):
    return mesh.signed_volume(step.Mesh)


def filled(m, at, normal=(0, 0, 1)):
    """The area a mesh (or its (points, facets)) fills in the plane through `at`: from its cut lines alone
    (Green's formula; which way round each runs comes from its triangle)."""
    import numpy as np

    points, facets = m if isinstance(m, tuple) else mesh._arrays(m)
    n = np.array(normal, dtype=float)
    high = (points - np.array(at, dtype=float)) @ n
    t, h = points[facets], high[facets]
    t, h = t[(h.min(axis=1) < 0) & (h.max(axis=1) > 0)], h[(h.min(axis=1) < 0) & (h.max(axis=1) > 0)]
    ends = np.zeros((len(t), 2, 3))
    for k in range(3):
        m_ = (k + 1) % 3
        cross = (h[:, k] < 0) != (h[:, m_] < 0)
        p = t[:, k] + (t[:, m_] - t[:, k]) * (h[:, k] / np.where(cross, h[:, k] - h[:, m_], 1))[:, None]
        up = cross & (h[:, k] < 0)
        ends[up, 0] = p[up]
        ends[cross & ~up, 1] = p[cross & ~up]
    return float(abs(np.einsum("ij,j->i", np.cross(ends[:, 0], ends[:, 1]), n).sum()) / 2)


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


def check_unclean():
    """FreeCAD's mesher does not always give clean triangles (faces that meet at a very flat angle): here
    one that leaves a gap, one whose triangles cross at Low, one that
    lays two sheets on one edge, and one that leaves a gap too big to close."""
    doc = App.newDocument("Unclean")
    real = mesh.tessellate_shape
    try:
        ball = Part.makeSphere(12)
        body = solid(doc, ball)
        asked = []

        def gap(shape, *values):
            asked.append(values)
            m, groups = real(shape, *values)
            m.removeFacets([5, 6])
            return m, [g for i, g in enumerate(groups) if i not in (5, 6)]

        def crossed(shape, *values):
            asked.append(values)
            m, groups = real(shape, *values)
            if len(asked) == 1:  # a point pushed through the other side
                points, facets = mesh._arrays(m)
                points = points.copy()
                points[facets[40][0]] *= -1.02
                m = mesh.from_topology(points, facets)
            return m, groups

        def torn(shape, *values):
            m, groups = real(shape, *values)
            some = [i for i, f in enumerate(m.Facets) if f.Points[0][2] > 4]
            m.removeFacets(some)
            return m, groups[: m.CountFacets]

        mesh.tessellate_shape = gap
        step = fill(doc, body, CellSize=6, Solidity=30, SkinOn=lattice.BARE)
        _print(not mesh.problem(step) and clean(step) and {v[0] for v in asked} == {0.127},
               "a gap the mesher left is closed: %s" % (mesh.problem(step) or step.StepInfo))
        del asked[:]
        mesh.tessellate_shape = crossed
        step.Solidity = 31
        doc.recompute()
        _print(not mesh.problem(step) and clean(step) and len(asked) == 2 and asked[1][0] < asked[0][0],
               "triangles that cross: finer ones are taken: %s" % (mesh.problem(step) or asked))
        boxes = [Part.makeBox(12, 12, 12), Part.makeBox(12, 12, 12, V(12, 12, 0))]
        del asked[:]

        def sheets(shape, *values):
            asked.append(values)
            return real(Part.makeCompound(boxes) if len(asked) == 1 else shape, *values)

        mesh.tessellate_shape = sheets
        step.Solidity = 31.5
        doc.recompute()
        _print(not mesh.problem(step) and clean(step) and len(asked) == 2,
               "four triangles on one edge: finer ones are taken: %s" % (mesh.problem(step) or asked))
        mesh.tessellate_shape = torn
        step.Solidity = 32
        doc.recompute()
        _print("leaves gaps" in (mesh.problem(step) or "") and step.Mesh.CountFacets > 100,
               "half of it missing: refused, the body stays: %s" % mesh.problem(step))
        mesh.tessellate_shape = real
        step.Solidity = 33
        doc.recompute()
        _print(not mesh.problem(step) and clean(step), "clean ones again: %s" % (mesh.problem(step) or step.StepInfo))
        two = fill(doc, solid(doc, Part.makeCompound(boxes)), CellSize=5, Solidity=30, Skin=1)
        want = 2 * (12**3 - 0.7 * 10**3)
        _print(two.Mesh.isSolid() and abs(volume(two) - want) < 0.02 * want,
               "a body of two solids that touch along an edge: %.1f of %.1f by hand" % (volume(two), want))
    finally:
        mesh.tessellate_shape = real
        App.closeDocument(doc.Name)


def check_open():
    """No skin, and a skin with open faces: a block of 24 x 20 x 16 and the dome."""
    folder = tempfile.mkdtemp(prefix="fission180-lattice-")
    doc = App.newDocument("Open")
    doc.UndoMode = 1
    try:
        block = doc.addObject("PartDesign::Body", "Block")
        box = doc.addObject("PartDesign::AdditiveBox", "Box")
        block.addObject(box)
        box.Length, box.Width, box.Height = 24, 20, 16
        doc.recompute()
        step = fill(doc, block, SkinOn=lattice.BARE, Solidity=30.0, Refinement="Medium")
        got = volume(step)
        _print(not mesh.problem(step) and clean(step), "no skin: closed, nothing crossing: %s %s"
               % (step.StepInfo, mesh.problem(step)))
        _print(abs(got - 0.3 * 7680) < 0.02 * 0.3 * 7680, "no skin: volume %.1f, 30 %% is %.1f" % (got, 2304.0))
        points, facets = mesh._arrays(step.Mesh)
        on = ((abs(points) < 1e-5) | (abs(points - (24, 20, 16)) < 1e-5))
        edge = on.sum(axis=1) == 2
        _print(points.min() > -1e-5 and (points.max(axis=0) - (24, 20, 16)).max() < 1e-5 and edge.sum() > 50,
               "no skin: flat faces and sharp edges: %d points just on the block's edges" % edge.sum())
        # what is cut off in a face is what the lattice fills just behind it
        face = sum(
            0.5 * abs(float((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])))
            for a, b, c in points[facets] if a[2] > 16 - 1e-5 and b[2] > 16 - 1e-5 and c[2] > 16 - 1e-5)
        behind = filled(step.Mesh, (0, 0, 15.98))
        _print(abs(face - behind) < 0.02 * behind, "no skin: %.1f mm2 of the top are left, %.1f just under it"
               % (face, behind))
        path = os.path.join(folder, "bare.3mf")
        export.export_mesh_files(doc, [step], "3MF", path)
        triangles = files.read(path)[0][0][1]
        _print(files.open_edges(triangles) == 0 and abs(files.volume(triangles) - got) < 1e-3 * got,
               "no skin: the 3MF read back: volume %.1f" % files.volume(triangles))
        # the bottom open: a skin of 1.5 on the other five faces
        bottom = [n for n, f in enumerate(block.Shape.Faces) if f.CenterOfMass.z < 1e-6][0]
        step.OpenFaces = [(block, ["Face%d" % (bottom + 1)])]
        step.SkinOn, step.Skin = lattice.OPEN, 1.5
        doc.recompute()
        room = 21.0 * 17.0 * 14.5
        by_hand = 7680 - 0.7 * room
        _print(clean(step) and abs(volume(step) - by_hand) < 0.02 * by_hand,
               "open at the bottom: volume %.1f, by hand %.1f %s" % (volume(step), by_hand, mesh.problem(step)))
        low, high = filled(step.Mesh, (0, 0, 0.02)), filled(step.Mesh, (0, 0, 15.5))
        rim = 24 * 20 - 21 * 17
        _print(abs(high - 480) < 1e-2 and rim < low < rim + 0.6 * 21 * 17,
               "open at the bottom: %.1f of 480 mm2 filled there, %.1f in the top skin" % (low, high))
        doc.openTransaction("Longer")
        box.Length = 40
        doc.recompute()
        doc.commitTransaction()
        by_hand = 40 * 20 * 16 - 0.7 * 37 * 17 * 14.5
        _print(clean(step) and abs(volume(step) - by_hand) < 0.02 * by_hand,
               "the block longer: volume %.1f, by hand %.1f" % (volume(step), by_hand))
        doc.undo()
        path = os.path.join(folder, "open.FCStd")
        was = volume(step)
        doc.saveAs(path)
        name = doc.Name
        App.closeDocument(name)
        doc = App.openDocument(path)
        step = mesh.mesh_bodies(doc)[0]
        step.touch()
        doc.recompute()
        _print(step.SkinOn == lattice.OPEN and abs(volume(step) - was) < 1e-6 and not mesh.problem(step),
               "saved, opened and worked out again: the same")
        # a round body, open at its flat bottom; and with no skin at all
        round_ = solid(doc, dome(), "Dome")
        under = [n for n, f in enumerate(round_.Shape.Faces) if f.CenterOfMass.z < 1e-6][0]
        domed = fill(doc, round_, SkinOn=lattice.OPEN, OpenFaces=[(round_, ["Face%d" % (under + 1)])],
                     Skin=1.2, Solidity=25.0, CellShape="Octet", CellSize=9.0)
        whole = math.pi * 144 * 15 + 2.0 / 3.0 * math.pi * 12**3
        room = math.pi * 10.8**2 * 15 + 2.0 / 3.0 * math.pi * 10.8**3
        by_hand = whole - 0.75 * room
        _print(clean(domed) and abs(volume(domed) - by_hand) < 0.02 * by_hand,
               "the dome, open below: volume %.1f, by hand %.1f %s" % (volume(domed), by_hand, mesh.problem(domed)))
        domed.SkinOn = lattice.BARE
        doc.recompute()
        _print(clean(domed) and abs(volume(domed) - 0.25 * whole) < 0.025 * 0.25 * whole,
               "the dome without a skin: volume %.1f, 25 %% is %.1f" % (volume(domed), 0.25 * whole))
        # refused in words
        domed.SkinOn, domed.OpenFaces = lattice.OPEN, []
        doc.recompute()
        _print("Pick the faces that stay open" in mesh.problem(domed), mesh.problem(domed))
        ball = doc.addObject("Mesh::Feature", "Ball")
        import Mesh

        ball.Mesh = Mesh.createSphere(9.0, 40)
        inner = fill(doc, ball, SkinOn=lattice.BARE, Solidity=30.0, CellSize=5.0)
        _print(clean(inner) and abs(volume(inner) - 0.3 * ball.Mesh.Volume) < 0.03 * 0.3 * ball.Mesh.Volume,
               "a mesh ball without a skin: volume %.1f of %.1f" % (volume(inner), ball.Mesh.Volume))
        inner.SkinOn = lattice.OPEN
        doc.recompute()
        _print("solid body only" in mesh.problem(inner), mesh.problem(inner))
    finally:
        App.closeDocument(doc.Name)
        shutil.rmtree(folder, ignore_errors=True)


def check_hollow():
    """The closed hollow of a shelled body filled: the wall stays as Shell made it."""
    doc = App.newDocument("Hollow")
    doc.UndoMode = 1
    try:
        shelled = Part.makeBox(40, 30, 20).cut(Part.makeBox(36, 26, 16, V(2, 2, 2)))
        body = solid(doc, shelled, "Case")
        room, whole = 36.0 * 26 * 16, 24000.0
        step = fill(doc, body, Fill=lattice.HOLLOW, Solidity=25.0)
        by_hand = whole - 0.75 * room
        _print(clean(step) and abs(volume(step) - by_hand) < 0.01 * by_hand,
               "a shelled box filled: volume %.1f, by hand %.1f: %s %s"
               % (volume(step), by_hand, step.StepInfo, mesh.problem(step)))
        wall = 1200.0 - 36 * 26
        got = [filled(step.Mesh, (0, 0, z)) for z in (1.99, 10.0)]
        _print(abs(got[0] - 1200) < 1e-2 and wall < got[1] < wall + 0.5 * 36 * 26,
               "the wall is as it was: %.1f of 1200 mm2 filled at z = 1.99, %.1f at z = 10" % tuple(got))
        # the wall's own inner corner is still sharp: a point of the mesh lies in it, or on its edges
        points, _f = mesh._arrays(step.Mesh)
        inner = (abs(points[:, 0] - 2) < 1e-5) & (abs(points[:, 1] - 2) < 1e-5)
        _print(inner.sum() > 10, "%d points on the hollow's own edge" % inner.sum())
        made = lattice.estimate(step)
        _print(made and 0.6 < made[0] / step.Mesh.CountFacets < 1.6,
               "estimated %d triangles, made %d" % (made[0], step.Mesh.CountFacets))
        step.Grading, step.GradeLength, step.Solidity, step.EndSolidity = lattice.INWARD, 6.0, 35.0, 20.0
        doc.recompute()
        _print(clean(step) and whole - 0.79 * room < volume(step) < whole - 0.66 * room,
               "thinner toward the middle: volume %.1f %s" % (volume(step), step.StepInfo))
        whole_one = fill(doc, solid(doc, Part.makeBox(10, 10, 10), "Solid"), Fill=lattice.HOLLOW)
        _print("no closed hollow" in mesh.problem(whole_one), mesh.problem(whole_one))
        # a ball in a ball, moved in a component
        part = components.new_component(doc) if hasattr(components, "new_component") else doc.addObject("App::Part", "Part")
        part.Placement = App.Placement(V(100, 0, 0), App.Rotation(V(0, 0, 1), 30))
        ball = solid(doc, Part.makeSphere(10).cut(Part.makeSphere(8)), "Ball", part)
        round_ = fill(doc, ball, Fill=lattice.HOLLOW, Solidity=20.0, CellShape="Schwarz P")
        want = 4 / 3 * math.pi * (1000 - 0.8 * 512)
        _print(clean(round_) and abs(volume(round_) - want) < 0.02 * want,
               "a hollow ball in a component: volume %.1f, by hand %.1f %s" % (volume(round_), want, mesh.problem(round_)))
    finally:
        App.closeDocument(doc.Name)


def check_grade():
    """Denser here than there: how much of sections through a block of 30 x 30 x 30 is filled."""
    doc = App.newDocument("Grade")
    try:
        body = solid(doc, Part.makeBox(30, 30, 30), "Cube")
        step = fill(doc, body, SkinOn=lattice.BARE, CellSize=5.0, Solidity=50.0, EndSolidity=20.0,
                    Grading=lattice.ALONG, GradeDirection="Z")

        def share(where, axis=2, size=900.0):
            """Over one cell's length round `where`: what is filled, in percent."""
            at, n = [0, 0, 0], [0, 0, 0]
            n[axis] = 1
            total, arrays = 0.0, mesh._arrays(step.Mesh)
            for k in range(10):
                at[axis] = where + 5.0 * (k - 4.5) / 10
                total += filled(arrays, at, n)
            return 100.0 * total / 10 / size

        for where in (5.0, 15.0, 25.0):
            want = 50 - 30 * where / 30
            got = share(where)
            _print(abs(got - want) < 2.0, "along Z: %.1f %% filled at z = %g, asked %.1f %%" % (got, where, want))
        step.GradeDirection = "X"
        doc.recompute()
        low, high = share(5.0, 0), share(25.0, 0)
        _print(abs(low - 45) < 2.0 and abs(high - 25) < 2.0, "along X: %.1f and %.1f %%" % (low, high))
        # between the side at y = 0 and the side at y = 30: the same as along Y
        sides = {round(f.CenterOfMass.y): "Face%d" % (n + 1) for n, f in enumerate(body.Shape.Faces)
                 if abs(f.normalAt(0, 0).y) > 0.9}
        step.StartFaces, step.EndFaces = [(body, [sides[0]])], [(body, [sides[30]])]
        step.Grading = lattice.FACES
        doc.recompute()
        got = [share(y, 1) for y in (5.0, 15.0, 25.0)]
        _print(all(abs(g - w) < 2.0 for g, w in zip(got, (45.0, 35.0, 25.0))) and step.Mesh.isSolid(),
               "between two faces: %s %%" % [round(g, 1) for g in got])
        # from the faces inward, 10 mm deep: in the middle there is the end's density
        step.Grading, step.GradeLength = lattice.INWARD, 10.0
        doc.recompute()
        inside = 0.0
        for k in range(10):
            m = mesh.global_mesh(step)
            inside += _core_share(m, 15 + 5.0 * (k - 4.5) / 10) / 10
        _print(abs(inside - 20.0) < 2.0 and step.Mesh.isSolid(), "from the faces inward: %.1f %% in the middle" % inside)
        # thickness, not solidity: walls of 0.6 mm to 1.2 mm
        step.DensityBy, step.Thickness, step.EndThickness = "Thickness", 1.2, 0.6
        step.Grading, step.GradeDirection = lattice.ALONG, "Z"
        doc.recompute()
        low, high = share(5.0), share(25.0)
        tube = [100 * 3.0915 * (1.2 - 0.6 * z / 30) / 5 for z in (5.0, 25.0)]
        _print(abs(low - tube[0]) < 2.5 and abs(high - tube[1]) < 2.0,
               "by thickness: %.1f and %.1f %%, area x thickness says %.1f and %.1f" % (low, high, *tube))
        # cells of three sizes, turned and moved
        step.Grading, step.DensityBy, step.Solidity = lattice.EVEN, "Solidity", 30.0
        step.CellSizing = lattice.SIZINGS[1]
        step.CellSizeX, step.CellSizeY, step.CellSizeZ = 4.0, 6.0, 9.0
        step.TurnZ, step.MoveX = 30.0, 1.0
        doc.recompute()
        _print(clean(step) and abs(volume(step) - 8100) < 0.02 * 8100,
               "cells of 4 x 6 x 9, turned: volume %.1f, 30 %% is 8100" % volume(step))
    finally:
        App.closeDocument(doc.Name)


def _core_share(m, z):
    """How much of the middle 10 x 10 of the section at z is filled, in percent: by lines through it."""
    import numpy as np

    points, facets = mesh._arrays(m)
    t = points[facets]
    t = t[(t[:, :, 2].min(axis=1) < z) & (t[:, :, 2].max(axis=1) > z)]
    ends = []
    for k in range(3):
        a, b = t[:, k], t[:, (k + 1) % 3]
        cross = (a[:, 2] < z) != (b[:, 2] < z)
        part = np.where(cross, (z - a[:, 2]) / np.where(cross, b[:, 2] - a[:, 2], 1), np.nan)
        ends.append(a[:, :2] + (b - a)[:, :2] * part[:, None])
    e = np.stack(ends, axis=1)
    order = np.isnan(e[:, :, 0]).argsort(axis=1, kind="stable")
    e = np.take_along_axis(e, order[:, :, None], axis=1)[:, :2]
    held = 0.0
    lines = np.linspace(10.05, 19.95, 100)
    for y in lines:
        a, b = e[:, 0], e[:, 1]
        cross = (a[:, 1] < y) != (b[:, 1] < y)
        x = np.sort(a[cross, 0] + (b - a)[cross, 0] * (y - a[cross, 1]) / (b - a)[cross, 1])
        x = np.clip(x, 10, 20)
        held += (x[1::2] - x[0::2]).sum()
    return held / len(lines) / 10 * 100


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
        ok, text = call("lattice", lattice=step.Name, cell_shape="gyroid", grade={"kind": "none"}, solidity=30,
                        cell_size=6, skin=2, open_faces={"normal": [0, 0, -1], "count": 1})
        by_hand = 7680 - 0.7 * 20 * 16 * 14
        _print(ok and step.SkinOn == lattice.OPEN and abs(volume(step) - by_hand) < 0.02 * by_hand, text)
        ok, text = call("lattice", lattice=step.Name, skin=0)
        _print(ok and step.SkinOn == lattice.BARE and abs(volume(step) - 0.3 * 7680) < 0.02 * 2304, text)
        ok, text = call("lattice", lattice=step.Name, skin=1)
        _print(ok and step.SkinOn == lattice.CLOSED and "stays inside" in text, text)
        ok, text = call("lattice", lattice=step.Name, skin=0, open_faces={"normal": [0, 0, -1]})
        _print(not ok and "needs a skin" in text, text)
        ok, text = call("lattice", lattice=step.Name, fill="hollow")
        _print(not ok and "no closed hollow" in text and step.Fill == lattice.WHOLE, text)
        ok, text = call("lattice", body="Nobody")
        _print(not ok, text)
        # the name it shares with the solid it was made of means the lattice, which is in the design
        ok, text = call("lattice", lattice=step.Name, name="Handle", solidity=30)
        folder = tempfile.mkdtemp()
        try:
            ok, text = call("print_part", bodies=["Handle"], path=os.path.join(folder, "handle.3mf"))
            parts, _unit = files.read(os.path.join(folder, "handle.3mf")) if ok else ([], None)
            _print(ok and abs(files.volume(parts[0][1]) - volume(step)) < 0.01, "print_part: %s" % text[:200])
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        ok, text = call("export", path="/tmp/never-written.step")
        _print(not ok and "solid bodies only" in text, text)
        ok, text = call("inspect_mesh", body="Handle")
        _print(ok and "holds a lattice" in text and "separate shells" not in text, text[:500])
        ok, text = call("mesh_modify", kind="separate", body="Handle")
        _print(not ok and "one piece" in text, text)
        ok, text = call("edit_step", step=step.Name, set={"solidity": 40})
        _print(ok and step.Solidity == 40, "edit_step does it with the lattice tool: %s" % text)
        # a shelled body, filled
        ok, text = call("primitive", kind="box", length=30, width=26, height=20, name="Case")
        call("physical_material", body="Case", material="PLA")
        ok, text = call("shell", body=True, thickness=2)
        _print(ok, "shelled with no face open: %s" % text)
        ok, text = call("lattice", body="Case", fill="hollow", solidity=20, refinement="low")
        by_hand = 30 * 26 * 20 - 0.8 * 26 * 22 * 16
        filled_ = [b for b in mesh.mesh_bodies(doc) if b is not step]
        _print(ok and filled_ and abs(volume(filled_[0]) - by_hand) < 0.02 * by_hand,
               "%s (by hand %.1f)" % (text, by_hand))
        grams = float(text.split(" That is ")[1].split(" g of PLA")[0]) if " g of PLA" in text else 0.0
        _print(filled_ and abs(grams - 1.24e-3 * volume(filled_[0])) < 0.01, "PLA of 1.24 g/cm3: %s g" % grams)
        ok, text = call("lattice", body="Case", fill="hollow", skin=1)
        _print(not ok and "own wall" in text, text)
    finally:
        App.closeDocument(doc.Name)


def check_inches():
    """An inch design: round values to start with, words and formulas in inches. Two bodies in one design,
    each with its own lattice."""
    from fission180 import design_units, preview

    doc = App.newDocument("Inches")
    try:
        design_units.set_units(doc, 3)
        start = design_units.start_values(lattice.DEFAULTS, lattice.LENGTHS, doc)
        shown = [start[key] / 25.4 for key in ("CellSize", "Skin", "Thickness")]
        _print(all(abs(v * 100 - round(v * 100)) < 1e-6 or abs(v * 64 - round(v * 64)) < 1e-6 for v in shown),
               "a new lattice starts with %s in" % ", ".join("%g" % v for v in shown))
        one = fill(doc, solid(doc, Part.makeBox(25.4, 25.4, 25.4), "One"), CellSize=6.35, Skin=1.27)
        text = lattice.words(lattice.facts_of(one), False, doc)
        _print("in thick" in text and "mm" not in text, text)
        preview.set_formula(one, "CellSize", "0.5 in")
        doc.recompute()
        _print(abs(one.CellSize.Value - 12.7) < 1e-9 and clean(one), "a cell of 0.5 in is 12.7 mm")
        two = fill(doc, solid(doc, Part.makeCylinder(12.7, 25.4, V(60, 0, 0)), "Two"), CellShape="Cross",
                   Solidity=20.0, CellSize=6.35, Skin=1.27)
        before = volume(one)
        by_hand = math.pi * 25.4 * 12.7**2 - 0.8 * math.pi * (25.4 - 2.54) * (12.7 - 1.27) ** 2
        _print(clean(two) and abs(volume(two) - by_hand) < 0.02 * by_hand,
               "a second body: %.1f, by hand %.1f" % (volume(two), by_hand))
        two.Solidity = 40.0
        doc.recompute()
        _print(volume(one) == before and len(mesh.mesh_bodies(doc)) == 2,
               "changing the second leaves the first alone")
    finally:
        App.closeDocument(doc.Name)
        App.Units.setSchema(0)


def check_after():
    """What the MESH tools make of a lattice: cut, joined, with fewer faces, repaired, moved."""
    doc = App.newDocument("After")
    doc.UndoMode = 1
    try:
        body = solid(doc, Part.makeBox(24, 20, 16), "Block")
        fill(doc, body, Solidity=30.0, Skin=1.5)
        base = mesh.mesh_bodies(doc)[0]
        base.Label = "Light"
        whole = volume(base)

        def after(what, tool, **args):
            """The last step's body after this tool, or None; undone by the next one."""
            ok, text = call(tool, body="Light", **args)
            made = [b for b in mesh.mesh_bodies(doc)]
            if not ok or len(made) != 1:
                _print(False, "%s: %s (%d bodies)" % (what, text, len(made)))
                return None, text
            return made[0], text

        def undone(what):
            call("undo")
            left = mesh.mesh_bodies(doc)
            if [b.Name for b in left] != [base.Name] or abs(volume(base) - whole) > 1e-6:
                _print(False, "%s: not undone" % what)

        # INSPECT > Section Analysis: its cut faces against the area counted from the triangles
        from fission180 import section_mesh

        for normal, at in ((V(0, 0, 1), V(0, 0, 8)), (V(1, 0, 0), V(12, 0, 0))):
            caps = section_mesh.of(base).caps(App.Placement(at, App.Rotation(V(0, 0, 1), normal)))
            area, want = sum(f.Area for f in caps), filled(base.Mesh, tuple(at), tuple(normal))
            _print(all(f.isValid() for f in caps) and abs(area - want) < 1e-3 * want,
                   "Section Analysis shows the walls: %.2f of %.2f mm2" % (area, want))
        made, text = after("plane cut", "mesh_modify", kind="plane_cut", plane="YZ", distance=12, fill="minimal")
        if made:
            size = made.Mesh.BoundBox
            _print(clean(made) and abs(size.XLength - 12) < 1e-4 and abs(volume(made) - whole / 2) < 0.03 * whole,
                   "plane cut in the middle: volume %.1f of %.1f" % (volume(made), whole))
            undone("plane cut")
        made, text = after("repair", "mesh_prepare", kind="repair")
        if made:
            _print(clean(made) and abs(volume(made) - whole) < 1e-3 * whole,
                   "Repair (Stitch and Remove) leaves the empty spaces: volume %.1f of %.1f" % (volume(made), whole))
            undone("repair")
        made, text = after("reduce", "mesh_modify", kind="reduce", target="proportion", proportion=50)
        if made:
            _print(made.Mesh.CountFacets < 0.55 * base.Mesh.CountFacets and made.Mesh.isSolid()
                   and abs(volume(made) - whole) < 0.02 * whole,
                   "half the faces: %d of %d, volume %.1f of %.1f" % (
                       made.Mesh.CountFacets, base.Mesh.CountFacets, volume(made), whole))
            undone("reduce")
        made, text = after("move", "mesh_modify", kind="move", offset=[50, 0, 0])
        if made:
            _print(abs(mesh.global_mesh(made).BoundBox.XMin - 50) < 1e-4 and abs(volume(made) - whole) < 0.1,
                   "moved by 50: volume %.1f" % volume(made))
            undone("move")
        # a hole through it, by a mesh Combine
        rod = solid(doc, Part.makeCylinder(3, 40, V(12, 10, -10)), "Rod")
        mesh.new_step(doc, "Tessellate", rod, label="Pin")
        doc.recompute()
        bodies.sync_consumed(doc)
        names = [b.Label for b in mesh.mesh_bodies(doc)]
        ok, text = call("mesh_modify", body="Light", kind="combine", tools=["Pin"], operation="cut")
        made = mesh.mesh_bodies(doc)
        inside = math.pi * 9 * 16
        _print(ok and len(made) == 1 and clean(made[0]) and whole - inside < volume(made[0]) < whole - 0.2 * inside,
               "a hole of 6 mm cut through it: volume %.1f of %.1f %s %s" % (
                   volume(made[0]), whole, names, "" if ok else text))
        # the solid tools say why not
        call("undo")
        for tool, args in (("shell", dict(body=True, thickness=1)), ("hole", dict(face={"normal": [0, 0, 1]}, at=[5, 5, 16], depth=5, diameter=3)),
                           ("combine", dict(target="Light", tools=["Pin"], operation="cut"))):
            ok, text = call(tool, **args)
            _print(not ok and "mesh" in text.lower(), "%s on it: %s" % (tool, text[:220]))
    finally:
        App.closeDocument(doc.Name)


def check_told():
    """Nothing is missing or solid without a word: a lattice that can no longer be made, a lattice on a
    lattice, one that would take too much memory. A linked copy has the lattice (mesh_copies_check)."""
    doc = App.newDocument("Told")
    doc.UndoMode = 1
    try:
        call("new_component", label="Arm")
        call("primitive", kind="box", length=30, width=20, height=15, name="Block")
        box = [o for o in doc.Objects if o.TypeId == "PartDesign::AdditiveBox"][0].Name
        call("lattice", body="Block", refinement="low", name="Light")
        step = mesh.mesh_bodies(doc)[0]
        ok, text = call("lattice", body=step.Name, cell_size=12, refinement="low")
        _print(not ok and "has a lattice already" in text, "a second lattice: %s" % text)
        ok, text = call("copy_component", component="Arm", dx=60)
        _print(ok and "without" not in text and len(mesh.mesh_bodies(doc)) == 2, "a linked copy: %s" % text)
        folder = tempfile.mkdtemp()
        try:
            ok, text = call("export", path=os.path.join(folder, "a.3mf"))
            _print(ok and "lack" not in text and "(%d triangles)" % (2 * step.Mesh.CountFacets) in text, "and its export: %s" % text)
            ok, text = call("edit_step", step=box, set={"length": 1.5})
            _print(ok and "now fail" in text and "no room" in text, "the body too thin: %s" % text)
            ok, text = call("export", path=os.path.join(folder, "b.3mf"))
            _print(ok and "could not be done" in text and "no room" in text, "and its export: %s" % text)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        rod = solid(doc, Part.makeCylinder(5, 600, V(), V(1, 1, 1)), "Rod")
        ok, text = call("lattice", body=rod.Name, cell_shape="octet", solidity=10, skin=0, estimate=True)
        _print(ok and "refused" in text and "GB" in text, "askew: %s" % text)
        ok, text = call("lattice", body=rod.Name, cell_shape="octet", solidity=10, skin=0)
        _print(not ok and "GB of memory" in text, "askew: %s" % text)
    finally:
        App.closeDocument(doc.Name)


CASES = {
    "print": check_print, "follow": check_follow, "places": check_places, "values": check_values,
    "unclean": check_unclean,
    "open": check_open, "hollow": check_hollow, "grade": check_grade, "after": check_after,
    "inches": check_inches,
    "ai": check_ai,
    "told": check_told,
}


def main(names=None):
    names = names or os.environ.get("LATTICE_CASES", "").split()
    for name in names or CASES:
        print("\nlattice start %s" % name, flush=True)
        began = time.perf_counter()
        try:
            CASES[name]()
        except Exception:
            import traceback

            _print(False, "%s: %s" % (name, traceback.format_exc().replace("\n", " | ")))
        print("\nlattice took %s %.0f s" % (name, time.perf_counter() - began), flush=True)
    print("\nlattice done %d" % _count[0], flush=True)
