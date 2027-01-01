# SPDX-License-Identifier: LGPL-2.1-or-later
"""Is what is worked out from a part still right after the part changed? A plate whose holes move so that volume, area,
box, number of faces and middle all stay: study results, toolpaths, copies in other designs, drawings of a
configuration and the AI's facts must all see it, and must not cry when it is taken back (2026-12-24: a study showed
a safety factor of 2.45 where 1.62 was right, and toolpaths went on drilling the old places). Run by
Fission180Tests/unit/test_same_size_freecad.py. Prints "same size BAD <what>" and "same size done <n>"."""

import math
import os
import tempfile
import traceback
import types

import FreeCAD as App
import Part

_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    print("\nsame size %s %s%s" % ("ok" if ok else "BAD", what, "" if ok else " (%s)" % (detail,)), flush=True)


def plate(places, radius=3.0):
    out = Part.makeBox(100, 100, 10)
    for x, y in places:
        out = out.cut(Part.makeCylinder(radius, 10, App.Vector(50 + x, 50 + y, 0)))
    return out


def ring(count, turn, radius=30.0):
    steps = [math.radians(turn + 360.0 * i / count) for i in range(count)]
    return plate([(radius * math.cos(a), radius * math.sin(a)) for a in steps])


def window(turn):
    """A square hole in the middle, turned."""
    tool = Part.makeBox(20, 20, 10, App.Vector(-10, -10, 0))
    tool.rotate(App.Vector(), App.Vector(0, 0, 1), turn)
    tool.translate(App.Vector(50, 50, 0))
    return Part.makeBox(100, 100, 10).cut(tool)


def changes():
    near = plate([(-10, 0), (10, 0)])
    yield "two holes from 20 to 76 mm apart", near, plate([(-38, 0), (38, 0)])
    yield "two holes 0.002 mm further apart", near, plate([(-10.001, 0), (10.001, 0)])
    yield "two holes a quarter round the middle", near, plate([(0, -10), (0, 10)])
    yield "three holes 20 degrees round the middle", ring(3, 0), ring(3, 20)
    yield "four holes 45 degrees round the middle", ring(4, 0), ring(4, 45)
    yield "six holes 30 degrees round the middle", ring(6, 0), ring(6, 30)
    yield "24 holes 7.5 degrees round the middle", ring(24, 0, 40), ring(24, 7.5, 40)
    yield "a square hole 45 degrees on its place", window(0), window(45)


def design(shape, name="Kept"):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = shape
    body.BaseFeature = base
    doc.recompute()
    return doc, body


def put(body, shape):
    body.BaseFeature.Shape = shape
    body.Document.recompute()


def _face(body, wanted):
    return next("Face%d" % i for i, f in enumerate(body.Shape.Faces, 1) if wanted(f))


def _study(doc, body):
    from fission180 import simulation as sim

    study = sim.create_study(doc, "static_stress", None, [body])
    sim.add_item(study, "constraint", "fixed", [(body, _face(body, lambda f: abs(f.CenterOfMass.x) < 1e-6))])
    return study


def every_change_is_seen():
    from fission180 import design_insert, design_sync, drawing_configuration, drawing_depth, shape_print
    from fission180 import simulation as sim
    from fission180.ai import executor

    for words, one, other in changes():
        size = [round(v, 6) for v in (one.Volume - other.Volume, one.Area - other.Area)]
        check(size == [0, 0] and len(one.Faces) == len(other.Faces), "%s: the same size" % words, size)
        doc, body = design(one)
        study = _study(doc, body)
        said = {
            "a study's result": lambda: sim.signature(study),
            "a study's mesh": lambda: sim.mesh_signature(study),
            "a copy in another design": lambda: design_sync.read(body.BaseFeature, {}, {})["Shape"],
            "a drawing of a configuration": lambda: drawing_configuration._signature(
                types.SimpleNamespace(Bodies=["Body"], Shape=body.Shape)),
            "a section's lines": lambda: drawing_depth._fingerprint(body.Shape),
            "what an AI's step changed": lambda: executor.shape_signature(doc),
        }  # fmt: skip
        before = {what: look() for what, look in said.items()}
        put(body, other)
        for what, look in said.items():
            check(look() != before[what], "%s: %s" % (words, what))
        check(not design_sync.same_shape(one, other), "%s: put back into its design" % words)
        check(not design_insert._same(one, other), "%s: a linked part" % words)
        put(body, one)
        for what, look in said.items():
            check(look() == before[what], "%s, taken back: %s" % (words, what), (before[what], look()))
        check(design_sync.same_shape(one, one.copy()) and design_insert._same(one, one.copy()), "%s: a copy is the same" % words)
        turned = one.copy()
        turned.rotate(App.Vector(1, 2, 3), App.Vector(1, 1, 1), 37)
        turned.rotate(App.Vector(1, 2, 3), App.Vector(1, 1, 1), -37)
        check(shape_print.marks(turned) == shape_print.marks(one), "%s: rounding noise is no change" % words)
        App.closeDocument(doc.Name)


def hose(thick=0.4, bow=3.0):
    """A bent tube that is one long face: FreeCAD's own volume of it is far too large."""
    curve = Part.BSplineCurve()
    curve.interpolate([App.Vector(k * 1.5, bow * math.sin(k * 0.7), 0) for k in range(41)])
    path = Part.Wire(curve.toShape())
    edge = path.Edges[0]
    start = edge.FirstParameter
    ring_ = Part.Wire(Part.makeCircle(thick, edge.valueAt(start), edge.tangentAt(start)))
    return path.makePipeShell([ring_], True, True)


def one_long_face():
    from fission180.ai import executor

    doc, body = design(hose())
    before = executor.shape_signature(doc)
    for words, other in (("bent the other way", hose(bow=-3.0)), ("a hundredth thicker", hose(thick=0.41))):
        put(body, other)
        now = executor.shape_signature(doc)
        check(now != before, "a hose %s: what an AI's step changed" % words)
        check(executor._same_volumes(now, before) is False, "a hose %s: not the same size and place" % words)
        put(body, hose())
        now = executor.shape_signature(doc)
        check(now == before and executor._same_volumes(now, before), "... taken back, built anew: the same")
    App.closeDocument(doc.Name)


def read_once():
    """A form's volume alone takes a second: what a study asks of a body is read once for the same shape in the same place."""
    from fission180 import simulation as sim

    doc, body = design(plate([(-10, 0), (10, 0)]))
    study, reads, read = _study(doc, body), [], sim._read_facts
    sim._read_facts = lambda *given: reads.append(1) or read(*given)
    try:
        first = sim.signature(study), sim.mesh_signature(study)
        check(len(reads) == 1 and (sim.signature(study), sim.mesh_signature(study)) == first and len(reads) == 1, "a study's result and mesh: the body read once", len(reads))
        home = body.Placement
        body.Placement = App.Placement(App.Vector(3, 0, 0), App.Rotation()) * home
        doc.recompute()
        moved = sim.signature(study)
        check(moved != first[0] and len(reads) == 2, "moved: read again", len(reads))
        body.Placement = home
        doc.recompute()
        check(sim.signature(study) == first[0], "moved back: as before")
        facts = sim._shape_facts(body)
        check(facts == read(body, sim.shape_box.plain), "what is kept is what is read", facts)
    finally:
        sim._read_facts = read
    App.closeDocument(doc.Name)


def toolpaths():
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core
    from fission180 import shape_print

    near, far = plate([(-10, 0), (10, 0)]), plate([(-38, 0), (38, 0)])
    doc, body = design(near)
    setup = cam.create_setup(doc, {"stock": {"mode": "relative", "side": 3, "top": 1, "bottom": 0}})
    holes = ["Face%d" % i for i, f in enumerate(body.Shape.Faces, 1) if isinstance(f.Surface, Part.Cylinder)]
    drill = cam.add_operation(setup, "drill", [(body, h) for h in holes], {"tool": core.make_tool("drill", 6)})
    face = cam.add_operation(setup, "face", [], {"tool": core.make_tool("flat", 10)})
    second = cam.create_setup(doc, {"stock": {"mode": "preceding"}, "wcs": {"flip_z": True}})
    errors = cam.generate([drill, face])
    check(not errors, "drill and face are made", errors)

    def states():
        return [cam.state(op, setup) for op in (drill, face)]

    check(states() == ["valid", "valid"], "up to date once made", states())
    mark = cam.shape_mark(second)
    put(body, far)
    check(states() == ["stale", "stale"], "two holes moved apart: out of date", states())
    check(cam.shape_mark(second) != mark, "and for the setup that takes over its stock")
    put(body, near)
    check(states() == ["valid", "valid"], "taken back: up to date again", states())

    # an older version's file: no marks in what it kept
    for op in (drill, face):
        res = cam.result(op)
        cam.bodies.save_meta(op, cam.RESULT_PROP, dict(res, fingerprint=shape_print.without(res["fingerprint"])))
    check(states() == ["valid", "valid"], "made by an older version: up to date", states())
    path = os.path.join(tempfile.mkdtemp(), "old.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    shape_print.opened(doc)
    body, setup = doc.getObject("Body"), cam.setups(doc)[0]
    drill, face = cam.operations(setup)
    check(states() == ["valid", "valid"], "opened: still up to date", states())
    check(not doc.UndoNames, "opened: nothing to undo", doc.UndoNames)
    check(all("." in cam.result(op)["fingerprint"] for op in (drill, face)), "opened: kept as today's")
    put(body, far)
    check(states() == ["stale", "stale"], "an older version's toolpath: out of date after the change", states())
    errors = cam.generate(cam.needing(setup))
    check(not errors and states() == ["valid", "valid"], "made again", (errors, states()))
    text = cam.toolpath(drill)
    put(body, near)
    cam.generate(cam.needing(setup))
    check(cam.toolpath(drill) != text, "and it drills where the holes are now")
    App.closeDocument(doc.Name)


def results_of_an_older_version():
    from fission180 import shape_print
    from fission180 import simulation as sim

    near, far = plate([(-10, 0), (10, 0)]), plate([(-38, 0), (38, 0)])
    for age in (1, 2):
        doc, body = design(near)
        study = _study(doc, body)
        sim._save(study, sim.RESULT_PROP, {"signature": sim._fingerprint(study)[age], "min_safety": 2.45})
        sim._save(study, sim.MESH_PROP, {"signature": sim._mesh_signatures(study)[age]})
        check(not sim.out_of_date(study), "solved %d versions ago: in date" % age)
        path = os.path.join(tempfile.mkdtemp(), "old.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        shape_print.opened(doc)
        body, study = doc.getObject("Body"), sim.studies(doc)[0]
        check(not sim.out_of_date(study), "opened, solved %d versions ago: still in date" % age)
        check(not doc.UndoNames, "opened: nothing to undo", doc.UndoNames)
        put(body, far)
        check(sim.out_of_date(study), "solved %d versions ago, two holes moved apart: out of date" % age)
        put(body, near)
        check(not sim.out_of_date(study), "solved %d versions ago, taken back: in date" % age)
        App.closeDocument(doc.Name)
    # one that is out of date when it is opened stays so
    doc, body = design(near)
    study = _study(doc, body)
    sim._save(study, sim.RESULT_PROP, {"signature": "of another shape"})
    shape_print.opened(doc)
    check(sim.out_of_date(study), "out of date before it was opened: still is")
    App.closeDocument(doc.Name)


def drawing_of_a_configuration():
    """A hole moved to one side only was not seen either: its state knew volume and area."""
    from fission180 import configurations as conf
    from fission180 import drawing_configuration

    doc, body = design(plate([(-10, 0)]))
    copy = types.SimpleNamespace(Document=doc, Configuration=conf.create(doc)["rows"][0]["id"])
    try:
        before = drawing_configuration._state(copy)
        put(body, plate([(-20, 0)]))
        check(drawing_configuration._state(copy) != before, "a drawing of a configuration sees a hole moved")
        put(body, plate([(-10, 0)]))
        check(drawing_configuration._state(copy) == before, "and that it is back")
    finally:
        App.closeDocument(doc.Name)


def as_much_on_as_off():
    """A bevel on an inside corner and one on an outside corner of an L: one adds what the other takes. Until 2027-01-01
    the AI's Chamfer was refused ("left every solid's volume as it was"); found by a random part."""
    from fission180.ai import executor

    points = [App.Vector(x, y) for x, y in ((0, 0), (60, 0), (60, 20), (30, 20), (30, 40), (0, 40), (0, 0))]
    ell = Part.Face(Part.makePolygon(points)).extrude(App.Vector(0, 0, 10))
    upright = {(round(e.Vertexes[0].X), round(e.Vertexes[0].Y)): e for e in ell.Edges if abs(e.tangentAt(e.FirstParameter).z) > 0.9}
    bevelled = ell.makeChamfer(4, [upright[30, 20], upright[0, 40]])
    check(abs(bevelled.Volume - ell.Volume) < 1e-6, "the two bevels add and take the same", bevelled.Volume - ell.Volume)
    doc, body = design(ell)
    before = executor.shape_signature(doc)
    put(body, bevelled)
    check(not executor._same_volumes(executor.shape_signature(doc), before), "... and count as a change")
    put(body, ell.copy())
    check(executor._same_volumes(executor.shape_signature(doc), before), "... the same part built anew does not")
    App.closeDocument(doc.Name)


def mesh_bodies():
    """The live picture and a section keep what they read of a mesh body."""
    import Mesh

    from fission180 import render_live, section_mesh

    doc = App.newDocument("Kept")
    body = doc.addObject("Mesh::Feature", "MeshBody")
    one, other = [Mesh.Mesh(s.tessellate(0.1)) for s in (ring(4, 0), ring(4, 45))]
    body.Mesh = one
    looks = {
        "the live picture": lambda: render_live.fingerprint(body),
        "a section": lambda: section_mesh._key(body, body.Placement),
    }
    before = {what: look() for what, look in looks.items()}
    check(all(look() == before[what] for what, look in looks.items()), "a mesh body looked at twice: the same")
    body.Mesh = other
    for what, look in looks.items():
        check(look() != before[what], "a mesh body with its holes turned: %s" % what)
    App.closeDocument(doc.Name)


def main():
    for part in (mesh_bodies, every_change_is_seen, one_long_face, as_much_on_as_off, read_once, toolpaths, results_of_an_older_version, drawing_of_a_configuration):
        try:
            part()
        except Exception as exc:
            check(False, part.__name__, "%s\n%s" % (exc, traceback.format_exc()))
    print("\nsame size done %d" % _count[0], flush=True)
