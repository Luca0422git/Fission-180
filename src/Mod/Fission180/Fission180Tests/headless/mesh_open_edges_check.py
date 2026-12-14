# SPDX-License-Identifier: LGPL-2.1-or-later
"""The mesh import report's open-edge counts with FreeCAD's own checks first (efficiency
sweep S05-07), in real FreeCAD without a window; run by
Fission180Tests/unit/test_mesh_open_edges_freecad.py. export_report.mesh_import_facts skips
the Python edge count when mesh.isSolid() is True and mesh.hasNonManifolds() is False: it
must give exactly what export_report_core.open_edges counts on the mesh's facets (by point
index) for closed, open, non-manifold, unwelded and degenerate meshes, read from a file and
edited. Prints "open edges ok|BAD <case> ..." per case and "open edges done <n>" at the end."""

import os
import tempfile

import FreeCAD as App
import Mesh

from fission180 import export_report
from fission180 import export_report_core as core

V = App.Vector
_count = [0]


def _box_triangles(x=0.0, y=0.0, z=0.0, size=10.0):
    """A closed cube's 12 triangles, outward."""
    p = [
        V(x + dx * size, y + dy * size, z + dz * size)
        for dz in (0, 1)
        for dy in (0, 1)
        for dx in (0, 1)
    ]
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    tris = []
    for a, b, c, d in quads:
        tris += [[p[a], p[b], p[c]], [p[a], p[c], p[d]]]
    return tris


def _mesh(triangles):
    return Mesh.Mesh(triangles)


def cases():
    found = {}
    found["closed cube"] = _mesh(_box_triangles())
    found["cube without one facet"] = _mesh(_box_triangles()[1:])
    found["two cubes sharing an edge"] = _mesh(_box_triangles() + _box_triangles(10, 10, 0))
    found["two cubes sharing a corner"] = _mesh(_box_triangles() + _box_triangles(10, 10, 10))
    fin = _box_triangles() + [[V(0, 0, 0), V(10, 0, 0), V(5, -5, 5)]]
    found["closed cube with a fin on an edge"] = _mesh(fin)
    found["three facets on one edge"] = _mesh(
        [
            [V(0, 0, 0), V(1, 0, 0), V(0, 1, 0)],
            [V(0, 0, 0), V(1, 0, 0), V(0, -1, 0)],
            [V(0, 0, 0), V(1, 0, 0), V(0, 0, 1)],
        ]
    )
    unwelded = []
    for i, tri in enumerate(_box_triangles()):
        shift = 0.01 * (i + 1)
        unwelded.append([V(p.x + shift, p.y, p.z) for p in tri])
    found["unwelded cube"] = _mesh(unwelded)
    found["closed cube with a degenerate facet"] = _mesh(
        _box_triangles() + [[V(0, 0, 0), V(0, 0, 0), V(10, 0, 0)]]
    )
    found["empty mesh"] = Mesh.Mesh()
    sphere = Mesh.createSphere(5.0, 40)
    found["sphere"] = sphere
    opened = sphere.copy()
    opened.removeFacets([0, 7, 30])
    found["sphere with three facets removed"] = opened
    torus = Mesh.createTorus(8.0, 2.0, 30)
    found["torus"] = torus
    added = torus.copy()
    added.addFacets([[V(0, 0, 0), V(1, 0, 0), V(0, 1, 0)]])
    found["torus with a loose facet"] = added
    # read back from files, as Insert Mesh does
    folder = tempfile.mkdtemp(prefix="fission180_open_edges_")
    for name in ("sphere", "two cubes sharing an edge", "cube without one facet"):
        for ext in (".stl", ".obj"):
            path = os.path.join(folder, name.replace(" ", "_") + ext)
            found[name].write(path)
            found["%s read from %s" % (name, ext)] = Mesh.Mesh(path)
    return found


def main():
    for name, mesh in cases().items():
        try:
            want = core.open_edges(mesh.Topology[1])
            facts = export_report.mesh_import_facts("", mesh)
            got = (facts.get("open_edges"), facts.get("non_manifold"))
            quick = export_report._closed_and_manifold(mesh)
            ok = got == want and (not quick or want == (0, 0))
            print(
                "open edges %s %s: report %s, counted %s, quick %s"
                % ("ok" if ok else "BAD", name, got, want, quick),
                flush=True,
            )
        except Exception as exc:
            print("open edges BAD %s: %s" % (name, exc), flush=True)
        _count[0] += 1
    print("open edges done %d" % _count[0], flush=True)
