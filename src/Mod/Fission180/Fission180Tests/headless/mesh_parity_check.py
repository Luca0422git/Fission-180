# SPDX-License-Identifier: LGPL-2.1-or-later
"""The MESH tab's parity round (2026-12-22), in real FreeCAD without a window; run in a FreeCAD
process of its own by Fission180Tests/unit/test_mesh_parity_freecad.py. Prints "mesh parity
start <case>", "mesh parity ok|BAD <what>" and "mesh parity done <n>".

groups   Remesh and Reduce on picked face groups: only their faces change, the steps after, undo,
         a value changed later, saved and opened
read     a mesh read through FreeCAD's own format is the mesh Topology gives, corner for corner"""

import os
import tempfile

import FreeCAD as App
import Mesh
import numpy as np

from fission180 import mesh
from Fission180Tests.unit.test_mesh_region_core import grid_box

_count = [0]


def _print(ok, what):
    _count[0] += 1
    print("\nmesh parity %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _body(doc, m, groups=None, label="part"):
    obj = doc.addObject("Mesh::Feature", "Part")
    obj.Mesh = m
    obj.Label = label
    if groups is None:
        return obj
    step = mesh.new_step(doc, "MeshFaceGroups", obj)
    step.MinimumGroupSize = 0.0
    doc.recompute()
    return step


def _box():
    p, f, _side = grid_box()
    return mesh.from_topology(p.tolist(), f.tolist())


def _group_on(step, z):
    """The face group whose faces all lie at height z."""
    points, facets = mesh._arrays(step.Mesh)
    flat = np.all(np.isclose(points[facets][:, :, 2], z, atol=1e-5), axis=1)
    return int(np.asarray(step.FaceGroups)[flat][0])


def check_groups():
    print("mesh parity start groups", flush=True)
    doc = App.newDocument("Groups")
    doc.UndoMode = 1
    body = _body(doc, _box(), True)
    _print(len(set(body.FaceGroups)) == 6, "six face groups on the box")
    top = _group_on(body, 10.0)
    doc.openTransaction("Reduce")
    step = mesh.new_step(doc, "MeshReduce", body)
    step.Groups = [top]
    step.Tolerance = 0.01
    doc.recompute()
    doc.commitTransaction()
    # (the rim's 40 corners stay: 38 triangles; the five other sides 5 x 200)
    _print(step.Mesh.CountFacets == 1038 and step.Mesh.isSolid(),
           "Reduce of the top within 0.01 mm: %d faces (1038)" % step.Mesh.CountFacets)
    _print(abs(mesh.signed_volume(step.Mesh) - 1000.0) < 1e-3, "the volume stays 1000 mm3")
    _print(len(step.FaceGroups) == 1038 and list(step.FaceGroups).count(top) == 38,
           "the face groups stay: %d of the top" % list(step.FaceGroups).count(top))
    _print("200 -> 38" in step.StepInfo, "said: %s" % step.StepInfo)
    step.Target, step.Proportion = "Proportion", 50.0
    doc.recompute()
    _print(step.Mesh.CountFacets == 1100, "50 %% of the top's 200: %d faces" % step.Mesh.CountFacets)
    step.Target, step.FaceCount = "Face Count", 60
    doc.recompute()
    _print(step.Mesh.CountFacets == 1060, "60 faces for the top: %d" % step.Mesh.CountFacets)
    after = mesh.new_step(doc, "MeshRemesh", step)
    after.Groups = [_group_on(step, 0.0)]
    after.RemeshType, after.Density = "Uniform", 0.5
    doc.recompute()
    _print(not mesh.problem(after) and after.Mesh.isSolid()
           and list(after.FaceGroups).count(top) == 60
           and abs(mesh.signed_volume(after.Mesh) - 1000.0) < 1e-2,
           "Remesh of the bottom after it: %s %s" % (after.StepInfo, mesh.problem(after)))
    path = os.path.join(tempfile.mkdtemp(), "groups.FCStd")
    doc.saveAs(path)
    names, count = (step.Name, after.Name), after.Mesh.CountFacets
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    step, after = (doc.getObject(n) for n in names)
    _print(list(step.Groups) == [top] and after.Mesh.CountFacets == count, "saved and opened")
    step.touch()
    doc.recompute()
    _print(step.Mesh.CountFacets == 1060 and after.Mesh.CountFacets == count, "the same worked out again")
    step.Groups = [99]
    doc.recompute()
    _print(mesh.problem(step) == mesh.GROUPS_GONE and step.Mesh.CountFacets == 1200,
           "a group that is gone: %s" % mesh.problem(step))
    App.closeDocument(doc.Name)

    # the body in a moved component: the region is worked on where it stands
    doc = App.newDocument("Moved")
    part = doc.addObject("App::Part", "Component")
    part.Placement = App.Placement(App.Vector(500, 0, 0), App.Rotation(App.Vector(1, 2, 3), 40))
    raw = doc.addObject("Mesh::Feature", "Raw")
    raw.Mesh = _box()
    part.addObject(raw)
    groups = mesh.new_step(doc, "MeshFaceGroups", raw)
    doc.recompute()
    step = mesh.new_step(doc, "MeshReduce", groups)
    step.Groups = [_group_on(groups, 10.0)]
    doc.recompute()
    # (turned, the flat top is flat to a mesh's own numbers only: a corner or two more may stay)
    _print(1038 <= step.Mesh.CountFacets <= 1042 and abs(step.Mesh.BoundBox.ZMax - 10.0) < 1e-3,
           "in a moved component: %d faces, %s" % (step.Mesh.CountFacets, mesh.problem(step)))
    App.closeDocument(doc.Name)


def _mesh_files():
    return {n for n in os.listdir(tempfile.gettempdir()) if n.startswith("fission180-") and n.endswith(".bms")}


def check_read():
    print("mesh parity start read", flush=True)
    before = _mesh_files()  # (what a program that was stopped left there is not this one's)
    m = Mesh.createSphere(10.0, 80)
    points, facets = m.Topology
    want = np.array([(p.x, p.y, p.z) for p in points]), np.array(facets)
    got = mesh._arrays(m)
    _print(m.CountFacets > mesh.FAST_READ and mesh._arrays_by_file(m) is not None
           and np.array_equal(want[0], got[0]) and np.array_equal(want[1], got[1]),
           "%d faces read the same" % m.CountFacets)
    m.Placement = App.Placement(App.Vector(5, 0, 0), App.Rotation())
    points, _facets = m.Topology
    _print(abs(mesh._arrays(m)[0][0][0] - points[0].x) < 1e-9, "one with a placement of its own too")
    _print(not _mesh_files() - before, "no file left behind")


CASES = {"groups": check_groups, "read": check_read}


def main(names):
    for name in names:
        try:
            CASES[name]()
        except Exception:
            import traceback

            _print(False, "%s stopped: %s" % (name, traceback.format_exc()))
    print("mesh parity done %d" % _count[0], flush=True)
