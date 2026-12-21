# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH workspace bugs found in the 2026-12-21 hunt, in real FreeCAD without a window; run in a
FreeCAD process of its own by Fission180Tests/unit/test_mesh_hunt2_freecad.py. Prints "mesh hunt
start <case>", "mesh hunt ok|BAD <what>" and "mesh hunt done <n>".

read     a file with corners that are no numbers was taken in silently; one cut short was
         refused as "holds no triangles"; one of triangles with no area became a body of size 0
repair   a body of only empty faces: a raw C++ error; a small part beside a big detailed one was
         deleted as "a tiny shell"; one part of two inside out stayed so
cut      Plane Cut of an inside-out body: the cut's face the other way than the rest
smooth   a coarse box grew to 750,000,000,000 mm3
remesh   an inside-out ball came back 14 times as big; Uniform gave a hollow ball holes
convert  a mesh of two separate parts gave an invalid solid"""

import math
import os
import struct
import tempfile

import Mesh

from fission180 import insert, mesh
from fission180.mesh_core import MeshError

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("\nmesh hunt %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _try(work):
    """(what `work` gave, None) or (None, the exception)."""
    try:
        return work(), None
    except Exception as exc:
        return None, exc


def _triangles(m):
    return [[tuple(p) for p in f.Points] for f in m.Facets]


def _stl(name, triangles, count=None, cut=0):
    """A binary STL of the triangles; `count`: what its header says; `cut`: bytes left off."""
    data = b"\0" * 80 + struct.pack("<I", len(triangles) if count is None else count)
    for t in triangles:
        data += struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *p) for p in t) + b"\0\0"
    path = os.path.join(tempfile.mkdtemp(), name)
    with open(path, "wb") as handle:
        handle.write(data[: len(data) - cut])
    return path


def _turned(m):
    m = m.copy()
    m.flipNormals()
    return m


def _both(a, b):
    m = a.copy()
    m.addMesh(b)
    return m


def _moved(m, *by):
    m = m.copy()
    m.translate(*by)
    return m


def check_read():
    print("mesh hunt start read", flush=True)
    box = _triangles(Mesh.createBox(10, 10, 10))
    for word in ("nan", "inf"):
        bad = [list(t) for t in box]
        bad[0][0] = (float(word), 0.0, 0.0)
        m, exc = _try(lambda: insert.read_mesh(_stl("bad.stl", bad)))
        size = mesh.size_of(m) if m is not None else None
        _print(m is not None and m.CountFacets == 11 and size == 10.0,
               "an STL with a corner that is %s: that triangle is left out (%s faces, size %s, %s)"
               % (word, m and m.CountFacets, size, exc))
        note = getattr(insert, "READ_NOTE", {}).get("text", "")
        _print("1 triangle" in note, "  and it is said: %r" % note)
    _m, exc = _try(lambda: insert.read_mesh(_stl("nan.stl", [[(float("nan"),) * 3] * 3])))
    _print(isinstance(exc, insert.InsertError), "an STL of nothing else is refused: %s" % exc)
    m, exc = _try(lambda: insert.read_mesh(_stl("short.stl", box, count=1000, cut=20)))
    note = getattr(insert, "READ_NOTE", {}).get("text", "")
    _print(m is not None and m.CountFacets == 11 and "cut short" in note,
           "an STL cut short: the whole triangles in it (%s), said: %r, %s"
           % (m and m.CountFacets, note, exc))
    m, exc = _try(lambda: insert.read_mesh(_stl("fine.stl", box)))
    note = getattr(insert, "READ_NOTE", {}).get("text", None)
    _print(m is not None and m.CountFacets == 12 and note == "", "a good STL: nothing said")
    flat = [[(0, 0, 0), (0, 0, 0), (0, 0, 0)], [(5, 5, 5), (6, 6, 6), (7, 7, 7)]]
    _m, exc = _try(lambda: insert.read_mesh(_stl("flat.stl", flat)))
    _print(isinstance(exc, insert.InsertError) and "area" in str(exc),
           "an STL of triangles with no area is refused: %s" % exc)


def check_files():
    """A 3MF plate with two copies of a part, one mirrored, and an OBJ prism with eight-sided
    ends: FreeCAD's readers gave one copy, inside out, and one triangle of each end."""
    import zipfile

    from Fission180Tests.unit import test_mesh_files_core as t

    print("mesh hunt start files", flush=True)
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "plate.3mf")
    mirrored = ' transform="-1 0 0 0 1 0 0 0 1 50 0 0"'
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("3D/3dmodel.model", t.model(t.cube(1), t.item(1) + t.item(1, mirrored)))
    m = insert.read_mesh(path)
    _print(m.isSolid() and abs(mesh.signed_volume(m) - 2000) < 1e-3 and m.BoundBox.XMax == 50,
           "a 3MF with two copies: %.1f of 2000 mm3" % mesh.signed_volume(m))
    _print(insert.mesh_file_unit(path) == "Inch", "  its unit: %s" % insert.mesh_file_unit(path))
    ring = [(10 * math.cos(k * math.pi / 4), 10 * math.sin(k * math.pi / 4)) for k in range(8)]
    lines = ["v %.9f %.9f %d" % (x, y, z) for z in (0, 5) for x, y in ring]
    lines += ["f " + " ".join(str(k) for k in range(8, 0, -1)),
              "f " + " ".join(str(k) for k in range(9, 17))]
    lines += ["f %d %d %d %d" % (k + 1, (k + 1) % 8 + 1, (k + 1) % 8 + 9, k + 9) for k in range(8)]
    path = os.path.join(folder, "prism.obj")
    with open(path, "w") as handle:
        handle.write("\n".join(lines) + "\n")
    m = insert.read_mesh(path)
    want = 8 * 0.5 * 100 * math.sin(math.pi / 4) * 5
    _print(m.isSolid() and abs(mesh.signed_volume(m) - want) < 0.01,
           "an OBJ prism with eight-sided ends: closed %s, %.1f of %.1f mm3"
           % (m.isSolid(), mesh.signed_volume(m), want))


def check_repair():
    print("mesh hunt start repair", flush=True)
    path = _stl("line.stl", [[(0, 0, 0), (0, 0, 0), (0, 0, 0)]])
    empty = Mesh.Mesh(path)
    for kind in ("Close Holes", "Stitch and Remove", "Wrap", "Rebuild"):
        _r, exc = _try(lambda: mesh.repair_mesh(empty, kind))
        _print(isinstance(exc, MeshError), "Repair %s of a face of no area: %s: %s"
               % (kind, type(exc).__name__, exc))
    ball = Mesh.createSphere(10, 150)  # 44,700 faces
    cube = _moved(Mesh.createBox(3, 3, 3), 30, 0, 0)
    r, _report = mesh.repair_mesh(_both(ball, cube))
    _print(r.countComponents() == 2 and abs(mesh.volume(r) - mesh.volume(ball) - 27) < 0.1,
           "Repair keeps a 3 mm cube beside a detailed ball: %d parts, %.1f mm3"
           % (r.countComponents(), mesh.volume(r)))
    crumb = _moved(Mesh.createBox(0.05, 0.05, 0.05), 12, 0, 0)
    r, report = mesh.repair_mesh(_both(ball, crumb))
    _print(r.countComponents() == 1, "  and still drops a 0.05 mm crumb (%d parts)"
           % r.countComponents())
    box = Mesh.createBox(10, 10, 10)
    mixed = _both(box, _turned(_moved(box, 30, 0, 0)))
    info = mesh.analyze(mixed)
    _print("inside out" in " ".join(mesh.core.analysis_lines(info)),
           "one part of two inside out is said: %s" % mesh.core.analysis_lines(info))
    for kind in ("Close Holes", "Stitch and Remove", "Wrap"):
        r, _report = mesh.repair_mesh(mixed, kind)
        _print(abs(mesh.signed_volume(r) - 2000) < 1e-3,
               "Repair %s turns it: %.1f of 2000 mm3" % (kind, mesh.signed_volume(r)))
    sheet = Mesh.Mesh([[(0, 0, 0), (10, 0, 0), (10, 10, 0)], [(0, 0, 0), (10, 10, 0), (0, 10, 0)]])
    r, report = mesh.repair_mesh(sheet)
    _print("no space" in report["advice"] and "it can be printed" not in report["advice"],
           "a flat sheet closed on itself is no solid, and it is said: %s" % report["advice"])
    _s, exc = _try(lambda: insert.solid_from_mesh(r))
    _print(isinstance(exc, insert.InsertError) and "no space" in str(exc),
           "  nor is it converted: %s" % exc)
    hollow = mesh.shell_mesh(Mesh.createSphere(10, 30), 1)
    want = mesh.signed_volume(hollow)
    for name, body in (("a hollow ball", hollow), ("one inside out", _turned(hollow))):
        r, _report = mesh.repair_mesh(body)
        _print(abs(mesh.signed_volume(r) - want) < 1e-3 * want,
               "Repair of %s keeps its hollow: %.1f of %.1f mm3"
               % (name, mesh.signed_volume(r), want))


def check_cut():
    print("mesh hunt start cut", flush=True)
    body = _turned(Mesh.createBox(10, 10, 10))
    for kind in ("Trim", "Split Body"):
        for fill in ("Uniform", "Minimal"):
            kept, other, _g = mesh.plane_cut_mesh(body, (0, 0, 0.5), (0, 0, 1), kind, fill)
            volumes = [mesh.signed_volume(m) for m in (kept, other) if m is not None]
            want = [-550.0, -450.0][: len(volumes)]
            _print(all(abs(a - b) < 1e-3 for a, b in zip(volumes, want))
                   and not kept.countNonUniformOrientedFacets(),
                   "%s (%s) of an inside-out cube: %s, want %s" % (kind, fill, volumes, want))


    box = Mesh.createBox(10, 10, 10)
    _r, exc = _try(lambda: mesh.plane_cut_mesh(box, (0, 0, 4.9999999), (0, 0, 1), "Split Body"))
    _print(isinstance(exc, MeshError), "a plane a ten-millionth of a mm under the top does not "
           "make a second body of no volume: %s" % exc)


def check_smooth():
    print("mesh hunt start smooth", flush=True)
    box = Mesh.createBox(10, 10, 10)
    for amount in (0.02, 0.1, 0.5, 1.0):
        for name, body, want in (("a cube", box, 1000.0), ("one inside out", _turned(box), -1000.0)):
            r, exc = _try(lambda: mesh.smooth_mesh(body, amount))
            got = mesh.signed_volume(r) if r is not None else None
            size = mesh.size_of(r) if r is not None else None
            told = isinstance(exc, MeshError) and "Remesh" in str(exc) and amount >= 0.5
            _print(told or r is not None and abs(got - want) <= 10 and size < 30,
                   "Smooth %.2f of %s: %s of %.0f mm3, %s mm big %s"
                   % (amount, name, got, want, size, exc or ""))


def check_remesh():
    print("mesh hunt start remesh", flush=True)
    ball = Mesh.createSphere(10, 30)
    hollow = mesh.shell_mesh(ball, 1)
    want = mesh.volume(ball)
    for kind in ("Adaptive", "Uniform"):
        for name, body, v in (("an inside-out ball", _turned(ball), want),
                              ("a hollow ball", hollow, mesh.volume(hollow))):
            r = mesh.remesh_mesh(body, kind)
            got = mesh.volume(r)
            _print(r.isSolid() and abs(got - v) <= 0.01 * v,
                   "Remesh %s of %s: closed %s, %.1f of %.1f mm3" % (kind, name, r.isSolid(), got, v))
    r = mesh.reduce_mesh(hollow, "Proportion", proportion=40, reduce_type="Uniform")
    got, v = mesh.volume(r), mesh.volume(hollow)
    _print(r.isSolid() and abs(got - v) <= 0.05 * v,
           "Reduce Uniform of a hollow ball: closed %s, %.1f of %.1f mm3" % (r.isSolid(), got, v))
    for tolerance in (100.0, 1e9):
        r = mesh.reduce_mesh(ball, tolerance=tolerance)
        _print(r.CountFacets < 100, "Reduce within %g mm gives few faces (%d of %d)"
               % (tolerance, r.CountFacets, ball.CountFacets))


def check_convert():
    print("mesh hunt start convert", flush=True)
    box = Mesh.createBox(10, 10, 10)
    ball = _moved(Mesh.createSphere(5, 30), 30, 0, 0)
    hollow = mesh.shell_mesh(Mesh.createSphere(10, 30), 1)
    cases = (
        ("two cubes", _both(box, _moved(box, 30, 0, 0)), 2, 2000.0),
        ("a cube and a ball", _both(box, ball), 2, 1000.0 + mesh.volume(ball)),
        ("two cubes, one inside out", _both(box, _turned(_moved(box, 30, 0, 0))), 2, 2000.0),
        ("a hollow ball", hollow, 1, mesh.volume(hollow)),
        ("a hollow ball and a cube", _both(hollow, _moved(box, 40, 0, 0)), 2,
         1000.0 + mesh.volume(hollow)),
        ("a cube in a hollow ball", _both(hollow, Mesh.createBox(4, 4, 4)), 2,
         64.0 + mesh.volume(hollow)),
    )
    for name, body, solids, want in cases:
        for method in ("Faceted", "Prismatic", "Organic"):
            s, exc = _try(lambda: insert.solid_from_mesh(body, method))
            got = s and (s.isValid(), len(s.Solids), round(s.Volume, 1))
            _print(s is not None and got[0] and got[1] == solids
                   and abs(got[2] - want) <= 0.01 * want,
                   "Convert Mesh (%s) of %s: (valid, solids, mm3) %s, want %d of %.1f %s"
                   % (method, name, got, solids, want, exc or ""))


def check_groups():
    """Generate Face Groups, Accurate: FreeCAD's cylinder search never found a ball or a whole
    hole and froze the window for minutes on a 100,000-face ball."""
    from Fission180Tests.headless import work_clock

    import FreeCAD as App
    import MeshPart
    import Part

    print("mesh hunt start groups", flush=True)
    plate = Part.makeBox(40, 40, 10)
    for x in (10, 30):
        for y in (10, 30):
            plate = plate.cut(Part.makeCylinder(5, 10, App.Vector(x, y, 0)))
    m = MeshPart.meshFromShape(Shape=plate, LinearDeflection=0.02, AngularDeflection=0.2)
    count = mesh.core.group_count(mesh.face_groups_of(m, "Accurate"))
    _print(count == 10, "a plate with 4 holes: %d face groups, want 10" % count)
    start = work_clock.start()
    count = mesh.core.group_count(mesh.face_groups_of(Mesh.createSphere(10, 224), "Accurate"))
    took = work_clock.since(start)
    _print(count == 1 and took < 40, "a 99,904-face ball: %d face group(s) in %.1f s"
           % (count, took))
    doc = App.newDocument("GroupsHunt")
    try:
        body = doc.addObject("Mesh::Feature", "Plate")
        body.Mesh = m
        step = mesh.new_step(doc, "MeshFaceGroups", body)
        step.Method = "Accurate"
        doc.recompute()
        new = mesh.core.group_count(list(step.FaceGroups))
        step.GroupsVersion = 1  # as a step saved before it comes back: its numbers stay
        step.touch()
        doc.recompute()
        old = mesh.core.group_count(list(step.FaceGroups))
        _print(new == 10 and old != 10, "a step saved before keeps its groups (%d, new %d)"
               % (old, new))
    finally:
        App.closeDocument(doc.Name)


def check_pieces():
    """Split Body / Separate that can no longer be done kept showing the old halves: more
    material than the body has."""
    import FreeCAD as App

    from fission180 import timeline_ops

    print("mesh hunt start pieces", flush=True)
    box = Mesh.createBox(10, 10, 10)  # (about the origin)
    doc = App.newDocument("PiecesHunt")

    def shown():
        return sorted(round(mesh.volume(o.Mesh)) for o in mesh.mesh_bodies(doc))

    try:
        body = doc.addObject("Mesh::Feature", "Box")
        body.Mesh = box
        step = mesh.new_step(doc, "MeshPlaneCut", body)
        step.CutType = "Split Body"
        step.Distance = 1
        doc.recompute()
        mesh.set_piece_count(step, 2, "Box")
        doc.recompute()
        _print(shown() == [400, 600], "Split Body: %s mm3" % shown())
        step.Distance = 50
        doc.recompute()
        _print(shown() == [1000] and mesh.problem(step) != "",
               "the plane moved off the body: the whole body, %s mm3" % shown())
        step.Distance = 2
        doc.recompute()
        _print(shown() == [300, 700], "and back: %s mm3" % shown())
        timeline_ops.suppress(doc, [step.Name])
        doc.recompute()
        _print(shown() == [1000], "suppressed: %s mm3" % shown())
        timeline_ops.unsuppress(doc, [step.Name])
        doc.recompute()
        _print(shown() == [300, 700], "and back: %s mm3" % shown())
    finally:
        App.closeDocument(doc.Name)
    doc = App.newDocument("PiecesHunt2")
    try:
        body = doc.addObject("Mesh::Feature", "Boxes")
        three = _both(_both(box, _moved(box, 20, 0, 0)), _moved(box, 40, 0, 0))
        body.Mesh = three
        step = mesh.new_step(doc, "MeshSeparate", body)
        doc.recompute()
        mesh.set_piece_count(step, 3, "Boxes")
        doc.recompute()
        for name, m, want in (("two", _both(box, _moved(box, 20, 0, 0)), [1000, 1000]),
                              ("one", box, [1000]), ("three", three, [1000] * 3)):
            body.Mesh = m
            body.touch()
            doc.recompute()
            _print(shown() == want, "Separate of a body that now has %s: %s mm3" % (name, shown()))
    finally:
        App.closeDocument(doc.Name)


def check_components():
    """Mesh bodies in a component that was moved: the export, Combine with a body outside,
    Plane Cut, Erase and Fill and Convert Mesh took them where the component had not moved."""
    import FreeCAD as App

    from fission180 import bodies, export

    print("mesh hunt start components", flush=True)
    doc = App.newDocument("ComponentsHunt")
    box = Mesh.createBox(10, 10, 10)
    turn = App.Placement(App.Vector(0, 0, 50), App.Rotation(App.Vector(0, 0, 1), 90))

    def box_of(m):
        b = m.BoundBox
        return tuple(round(x, 3) for x in (b.XMin, b.XMax, b.ZMin, b.ZMax))

    def where(o):
        return box_of(mesh.global_mesh(o))

    try:
        part = doc.addObject("App::Part", "Holder")
        part.Placement = turn
        inside = doc.addObject("Mesh::Feature", "Inside")
        inside.Mesh = _moved(box, 20, 0, 0)  # (turned a quarter: at y = 20)
        part.addObject(inside)
        outside = doc.addObject("Mesh::Feature", "Outside")
        outside.Mesh = _moved(box, 0, 25, 50)
        doc.recompute()
        path = os.path.join(tempfile.mkdtemp(), "out.stl")
        export.export_mesh_files(doc, [inside], "STL (Binary)", path)
        got = box_of(insert.read_mesh(path))
        _print(got == (-5, 5, 45, 55), "exported where it stands: %s" % (got,))
        body, step = insert.convert_mesh(inside)
        doc.recompute()
        got = box_of(bodies.global_shape(body))
        _print(got == (-5, 5, 45, 55), "converted where it stands: %s" % (got,))
        doc.removeObject(step.Name)
        doc.removeObject(body.Name)
        cut = mesh.new_step(doc, "MeshPlaneCut", inside)
        cut.PlaneFrame = App.Placement(App.Vector(0, 0, 52), App.Rotation())
        doc.recompute()
        _print(mesh.problem(cut) == "" and where(cut) == (-5, 5, 45, 52),
               "cut at the plane: %s %s" % (where(cut), mesh.problem(cut)))
        part.Placement = App.Placement(App.Vector(0, 0, 100), App.Rotation())
        cut.touch()
        doc.recompute()
        _print(mesh.problem(cut) == "" and where(cut)[2:] == (95, 102),
               "the component moved: its cut goes with it: %s %s" % (where(cut), mesh.problem(cut)))
        part.Placement = turn
        erase = mesh.new_step(doc, "MeshDeleteFaces", cut)
        points, facets = mesh.topology(mesh.global_mesh(cut))
        erase.Picks = [App.Vector(*mesh.core.centroid(points, facets[0]))]
        doc.recompute()
        count = cut.Mesh.CountFacets - 1
        first = erase.Mesh.CountFacets == count
        part.Placement = App.Placement(App.Vector(3, 0, 100), App.Rotation())
        erase.touch()
        doc.recompute()
        _print(first and erase.Mesh.CountFacets == count and not mesh.problem(erase),
               "a picked face is found, and again after the component moved: %s, %d of %d %s"
               % (first, erase.Mesh.CountFacets, count, mesh.problem(erase)))
        part.Placement = turn
        doc.removeObject(erase.Name)
        mesh.rebase(cut)  # (as its dialog does when it opens)
        cut.PlaneFrame = App.Placement(App.Vector(0, 0, 54), App.Rotation())
        doc.recompute()
        for name, target, tool in (("in it", cut, outside), ("outside", outside, cut)):
            both = mesh.new_step(doc, "MeshCombine", target)
            both.Tools = [tool]
            both.Operation = "Intersect"
            doc.recompute()
            volume = mesh.volume(mesh.global_mesh(both))
            _print(abs(volume - 10 * 5 * 9) < 1e-3 and where(both)[2:] == (45, 54),
                   "Combine, the target %s: %.2f of 450 mm3 at %s %s"
                   % (name, volume, where(both), mesh.problem(both)))
            doc.removeObject(both.Name)
    finally:
        App.closeDocument(doc.Name)


def check_scale():
    """Scale Mesh (there was no way to make a mesh body bigger but its file's Unit Type)."""
    import FreeCAD as App

    print("mesh hunt start scale", flush=True)
    doc = App.newDocument("ScaleHunt")
    try:
        part = doc.addObject("App::Part", "Holder")
        part.Placement = App.Placement(App.Vector(0, 0, 50), App.Rotation())
        body = doc.addObject("Mesh::Feature", "Box")
        body.Mesh = _moved(Mesh.createBox(10, 10, 10), 20, 0, 5)  # x 15..25, z 0..10
        part.addObject(body)
        step = mesh.new_step(doc, "MeshScale", body)

        def got():
            step.touch()
            doc.recompute()
            b = mesh.global_mesh(step).BoundBox
            return tuple(round(v, 3) for v in (b.XMin, b.XMax, b.YMin, b.YMax, b.ZMin, b.ZMax))

        step.Factor = 2
        _print(got() == (10, 30, -10, 10, 45, 65), "twice as big about its middle: %s" % (got(),))
        step.About = "Middle of its bottom"
        _print(got() == (10, 30, -10, 10, 50, 70), "standing where it stood: %s" % (got(),))
        step.About = "Origin"
        _print(got() == (30, 50, -10, 10, 50, 70), "about the origin of its component: %s" % (got(),))
        step.ScaleType = "Non Uniform"
        step.FactorZ = 0.5
        step.About = "Middle of the body"
        _print(got() == (15, 25, -5, 5, 52.5, 57.5) and abs(mesh.volume(step.Mesh) - 500) < 1e-3,
               "half as high: %s" % (got(),))
        step.FactorX = 0
        got()
        _print("more than 0" in mesh.problem(step) and step.Mesh.CountFacets == 12,
               "a factor of 0 is refused: %s" % mesh.problem(step))
        path = os.path.join(tempfile.mkdtemp(), "scale.FCStd")
        step.FactorX = 3
        before = got()
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        step = [o for o in doc.Objects if mesh.kind(o) == "MeshScale"][0]
        _print(got() == before, "saved and opened again: %s" % (before,))
    finally:
        App.closeDocument(doc.Name)


def check_once():
    """A step asked again with nothing changed is not worked out again (OK after a preview took
    as long as the preview); whatever did change is."""
    import FreeCAD as App

    print("mesh hunt start once", flush=True)
    doc = App.newDocument("OnceHunt")
    doc.UndoMode = 1
    times = [0]
    real = mesh.compute

    def counted(*args):
        times[0] += 1
        return real(*args)

    def again():
        times[0] = 0
        for o in (step, after):
            o.touch()
        doc.recompute()
        return times[0], round(mesh.volume(mesh.global_mesh(after)), 1)

    mesh.compute = counted
    try:
        body = doc.addObject("Mesh::Feature", "Box")
        body.Mesh = Mesh.createBox(10, 10, 10)
        tool = doc.addObject("Mesh::Feature", "Tool")
        tool.Mesh = Mesh.createBox(4, 4, 4)
        step = mesh.new_step(doc, "MeshScale", body)
        step.Factor = 2
        after = mesh.new_step(doc, "MeshCombine", step)
        after.Tools = [tool]
        after.Operation = "Cut"
        doc.recompute()
        _print(again() == (0, 7936.0), "nothing changed: not worked out again")
        doc.openTransaction("factor")
        step.Factor = 1
        doc.commitTransaction()
        got = again()
        _print(got == (2, 936.0), "its value changed: (steps worked out, mm3) %s" % (got,))
        doc.undo()
        got = again()
        _print(got == (2, 7936.0), "undone: %s" % (got,))
        doc.redo()
        got = again()
        _print(got == (2, 936.0), "redone: %s" % (got,))
        tool.Mesh = Mesh.createBox(2, 2, 2)
        got = again()
        _print(got == (1, 992.0), "the tool body's mesh changed: %s" % (got,))
        tool.Placement = App.Placement(App.Vector(5, 0, 0), App.Rotation())
        got = again()
        _print(got == (1, 996.0), "the tool body moved: %s" % (got,))
        step.Mesh = Mesh.createBox(1, 1, 1)
        got = again()
        _print(got[1] == 996.0, "a step's own mesh spoiled: worked out again: %s" % (got,))
    finally:
        mesh.compute = real
        App.closeDocument(doc.Name)


def check_empty():
    """The empty mesh of a step just made: a Zebra on a mesh body asked for its first face and
    FreeCAD crashed (Smooth with a Zebra on, scenario meshinspect2_inspect)."""
    print("mesh hunt start empty", flush=True)
    _print(mesh.facing(Mesh.Mesh()) is None, "an empty mesh has no first face")
    _print(mesh.facing(Mesh.createBox(1, 1, 1)) is not None, "a box has one")


def check_scan():
    """Convert Mesh of a noisy scan: an edge that could not be made beside a flat sliver of two
    triangles gave back the plane of 7,296 triangles on its other side as well (13,482 faces, 67 s)."""
    import random

    import FreeCAD as App
    import MeshPart
    import Part

    print("mesh hunt start scan", flush=True)
    plate = Part.makeBox(40, 30, 8)
    for x, r in ((12, 5), (30, 3)):
        plate = plate.cut(Part.makeCylinder(r, 8, App.Vector(x, 15, 0)))
    points, facets = mesh.topology(MeshPart.meshFromShape(Shape=plate, MaxLength=0.7))
    chance = random.Random(4)
    scan = mesh.from_topology(
        [tuple(c + chance.gauss(0, 0.01) for c in p) for p in points], facets
    )
    solid, exc = _try(lambda: insert.solid_from_mesh(scan, "Prismatic"))
    faces = len(solid.Faces) if solid is not None else None
    _print(solid is not None and solid.isValid() and faces < 5000
           and abs(solid.Volume - mesh.volume(scan)) < 0.005 * solid.Volume,
           "a plate of %d triangles with 0.01 mm of noise: %s faces %s"
           % (scan.CountFacets, faces, exc or ""))


CASES = {"read": check_read, "files": check_files, "repair": check_repair, "cut": check_cut, "smooth": check_smooth,
         "remesh": check_remesh, "convert": check_convert, "groups": check_groups,
         "pieces": check_pieces, "components": check_components,
         "scale": check_scale, "once": check_once, "scan": check_scan,
         "empty": check_empty}


def main(names=None):
    for name in names or CASES:
        CASES[name]()
    print("\nmesh hunt done %d" % _count[0], flush=True)
