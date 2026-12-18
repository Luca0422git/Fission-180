# SPDX-License-Identifier: LGPL-2.1-or-later
"""fission180/simulation_io.py without FreeCAD: Gmsh's mesh file read as FreeCAD read it, CalculiX's
input written as FreeCAD's writer wrote it (the fixtures are a two-bar study's files that FreeCAD
1.1.4 itself made: Gmsh's UNV and FreeCAD's CalculiX input), the contacts other than Bonded cut
into the shared mesh, and the numbers of the results worked out with numpy."""

import math
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import simulation_core as core  # noqa: E402
from fission180 import simulation_io as sio  # noqa: E402

FIXTURES = os.path.join(ROOT, "Fission180Tests", "fixtures")


def _inp_blocks(path):
    """{"nodes": {id: (x, y, z)}, "elements": {id: nodes}, "dload": set of (element, face)}
    of a CalculiX input."""
    nodes, elements, dload = {}, {}, set()
    section = None
    with open(path) as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("**"):
                continue
            if line.startswith("*"):
                upper = line.upper().replace(" ", "")
                section = (
                    "node"
                    if upper.startswith("*NODE,") or upper == "*NODE"
                    else "element"
                    if upper.startswith("*ELEMENT,")
                    else "dload"
                    if upper.startswith("*DLOAD")
                    else None
                )
                continue
            parts = [p.strip() for p in line.split(",") if p.strip()]
            if section == "node":
                nodes[int(parts[0])] = tuple(float(v) for v in parts[1:4])
            elif section == "element":
                elements[int(parts[0])] = tuple(int(v) for v in parts[1:])
            elif section == "dload" and parts[1].upper().startswith("P"):
                dload.add((int(parts[0]), int(parts[1][1:])))
    return {"nodes": nodes, "elements": elements, "dload": dload}


class ReadUnv(unittest.TestCase):
    def test_parabolic_as_freecad_wrote_it(self):
        mesh = sio.read_unv(os.path.join(FIXTURES, "sim_two_bars_parabolic.unv"))
        inp = _inp_blocks(os.path.join(FIXTURES, "sim_two_bars_parabolic.inp"))
        self.assertEqual(mesh.kind, "C3D10")
        # the same elements with their nodes in CalculiX's order (FreeCAD's writer's)
        self.assertEqual(mesh.volumes, inp["elements"])
        self.assertEqual(set(mesh.nodes), set(inp["nodes"]))
        for node, p in inp["nodes"].items():
            for a, b in zip(mesh.nodes[node], p):
                self.assertAlmostEqual(a, b, places=9)
        # FreeCAD's mesh order: corners first, as Fem.read gave it
        first = sorted(mesh.smesh)[0]
        self.assertEqual(set(mesh.smesh[first]), set(mesh.volumes[first]))
        self.assertEqual(len(mesh.faces), 172)
        self.assertEqual(len(mesh.edges), 52)

    def test_linear(self):
        mesh = sio.read_unv(os.path.join(FIXTURES, "sim_two_bars_linear.unv"))
        inp = _inp_blocks(os.path.join(FIXTURES, "sim_two_bars_linear.inp"))
        self.assertEqual(mesh.kind, "C3D4")
        self.assertEqual(mesh.volumes, inp["elements"])

    def test_groups(self):
        mesh = sio.read_unv(os.path.join(FIXTURES, "sim_two_bars_parabolic.unv"))
        # two bars: two solids, 11 faces (the shared one once), 20 edges
        self.assertEqual(sorted(mesh.groups["Solid"]), [1, 2])
        self.assertEqual(len(mesh.groups["Face"]), 11)
        elements, nodes = mesh.groups["Solid"][1]
        self.assertTrue(all(e in mesh.volumes for e in elements))
        self.assertEqual(nodes, sorted(nodes))
        both = set(mesh.groups["Solid"][1][1]) & set(mesh.groups["Solid"][2][1])
        self.assertTrue(both)  # (they share the face between them)

    def test_cancel(self):
        with self.assertRaises(sio.Cancelled):
            sio.read_unv(os.path.join(FIXTURES, "sim_two_bars_parabolic.unv"), lambda: True)

    def test_empty_group(self):
        # an empty group is followed by an empty line (a sphere's seam edge)
        text = (
            "    -1\n  2411\n         1         1         1        11\n"
            "   0.0D+00   0.0D+00   0.0D+00\n    -1\n"
            "    -1\n  2477\n         1         0         0         0         0         0"
            "         0         0\nEdge1\n\n         2         0         0         0         0"
            "         0         0         1\nEdge2\n         7         1         0         0\n"
            "    -1\n"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".unv", delete=False) as handle:
            handle.write(text)
        try:
            mesh = sio.read_unv(handle.name)
        finally:
            os.remove(handle.name)
        self.assertEqual(mesh.groups["Edge"][2], ([], [1]))
        self.assertEqual(mesh.groups["Edge"][1], ([], []))


class WriteInput(unittest.TestCase):
    def setUp(self):
        self.mesh = sio.read_unv(os.path.join(FIXTURES, "sim_two_bars_parabolic.unv"))
        self.inp = _inp_blocks(os.path.join(FIXTURES, "sim_two_bars_parabolic.inp"))

    def _end_face(self):
        for number, (elements, nodes) in self.mesh.groups["Face"].items():
            if all(abs(self.mesh.nodes[n][0] - 100.0) < 1e-9 for n in nodes):
                return elements
        self.fail("no face at x = 100")

    def test_pressure_faces_as_freecad(self):
        # the pressure on the bar's end: the same element faces as FreeCAD's writer found
        faces = sio.element_faces(self.mesh, self._end_face())
        self.assertEqual(set(faces), self.inp["dload"])
        # and from the face's nodes alone (Netgen's mesh has no groups)
        end_nodes = set()
        for element in self._end_face():
            end_nodes.update(self.mesh.faces[element])
        self.assertEqual(set(sio.faces_on_nodes(self.mesh, end_nodes)), self.inp["dload"])

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as work:
            path = os.path.join(work, "x.inp")
            sio.write_input(
                path,
                self.mesh,
                [("Steel", 200000.0, 0.3, 7900.0, None)],
                [("Pressure 1", 1.0, sio.element_faces(self.mesh, self._end_face()))],
                (9806.65, (0.0, 0.0, -1.0)),
                {"model": "*NSET,NSET=SFR1\n1\n", "step": "*BOUNDARY\n1,1,3,0\n"},
            )
            written = _inp_blocks(path)
            text = open(path).read()
        self.assertEqual(written["elements"], self.inp["elements"])
        self.assertEqual(written["dload"], self.inp["dload"])
        for node, p in self.inp["nodes"].items():
            for a, b in zip(written["nodes"][node], p):
                self.assertAlmostEqual(a, b, places=9)
        self.assertIn("*ELASTIC\n200000.0,0.3", text)
        self.assertIn("*DENSITY\n7.9", text)  # kg/m3 -> t/mm3 (7.9e-09)
        self.assertIn("Eall,GRAV,9806.65,0.0,0.0,-1.0", text)
        # Fission 180's cards: the sets before the step, the boundaries inside it
        self.assertLess(text.index("*NSET,NSET=SFR1"), text.index("*STEP"))
        self.assertLess(text.index("*STEP"), text.index("*BOUNDARY"))
        self.assertLess(text.index("*BOUNDARY"), text.index("*END STEP"))
        # SPOOLES can still be asked for (simulation_core.with_spooles)
        self.assertTrue(core.with_spooles(text)[1])

    def test_two_materials(self):
        with tempfile.TemporaryDirectory() as work:
            path = os.path.join(work, "x.inp")
            a = self.mesh.groups["Solid"][1][0]
            b = self.mesh.groups["Solid"][2][0]
            sio.write_input(
                path,
                self.mesh,
                [("Steel", 200000.0, 0.3, 7900.0, a), ("Aluminium", 70000.0, 0.33, 2700.0, b)],
                [],
                None,
                {},
            )
            text = open(path).read()
        self.assertIn("*SOLID SECTION, ELSET=SimMaterial2Solid, MATERIAL=SimMaterial2", text)
        self.assertNotIn("*DENSITY", text)  # (no gravity)
        listed = text.split("*ELSET,ELSET=SimMaterial2Solid\n")[1].split("*")[0]
        ids = [int(v) for v in listed.replace("\n", ",").split(",") if v.strip()]
        self.assertEqual(sorted(ids), sorted(b))


def _two_tets():
    """Two tetrahedra (bodies A and B) sharing the face z = 0 (A below, B above): solids 1 and
    2, the shared face model face 1, B's top corner on model face 2."""
    mesh = sio.PlainMesh()
    mesh.nodes = {
        1: (0.0, 0.0, 0.0),
        2: (1.0, 0.0, 0.0),
        3: (0.0, 1.0, 0.0),
        4: (0.0, 0.0, -1.0),
        5: (0.0, 0.0, 1.0),
    }
    mesh.kind = "C3D4"
    # CalculiX face 1 (corners 1-2-3) of each is the shared triangle
    mesh.volumes = {10: (1, 2, 3, 4), 11: (1, 3, 2, 5)}
    mesh.smesh = dict(mesh.volumes)
    mesh.faces = {20: (1, 2, 3), 21: (1, 2, 5)}
    mesh.groups = {
        "Solid": {1: ([10], [1, 2, 3, 4]), 2: ([11], [1, 2, 3, 5])},
        "Face": {1: ([20], [1, 2, 3]), 2: ([21], [1, 2, 5])},
        "Edge": {},
    }
    return mesh


class SplitContacts(unittest.TestCase):
    def test_twins(self):
        mesh = _two_tets()
        found = sio.split_contacts(
            mesh,
            [{"label": "A and B", "type": "sliding", "friction": 0.0, "a": [1], "b": [2]}],
            {1: [1, 2], 2: [2]},
        )
        self.assertEqual(len(found), 1)
        c = found[0]
        self.assertEqual(c["pairs"], [(1, 6), (2, 7), (3, 8)])
        # B's element now uses the twins, A's the old nodes; the twins sit at the same place
        self.assertEqual(mesh.volumes[11], (6, 8, 7, 5))
        self.assertEqual(mesh.volumes[10], (1, 2, 3, 4))
        self.assertEqual(mesh.nodes[6], mesh.nodes[1])
        # B's own face (a load there acts on B) follows; the shared face stays A's
        self.assertEqual(mesh.faces[21], (6, 7, 5))
        self.assertEqual(mesh.groups["Face"][2][1], [5, 6, 7])
        self.assertEqual(mesh.groups["Face"][1][1], [1, 2, 3])
        self.assertEqual(mesh.groups["Solid"][2][1], [5, 6, 7, 8])
        self.assertEqual(c["a_faces"], [(10, 1)])
        self.assertEqual(c["b_faces"], [(11, 1)])
        # the normal points out of A (up)
        for node in (1, 2, 3):
            n = c["normals"][node]
            self.assertAlmostEqual(n[2], 1.0)

    def test_no_shared_nodes(self):
        mesh = _two_tets()
        mesh.volumes[11] = (5, 5, 5, 5)
        found = sio.split_contacts(
            mesh, [{"label": "", "type": "separation", "a": [1], "b": [2]}], {}
        )
        self.assertEqual(found, [])


class ContactCards(unittest.TestCase):
    def _split(self, kind, friction=0.0):
        mesh = _two_tets()
        return sio.split_contacts(
            mesh,
            [{"label": "A and B", "type": kind, "friction": friction, "a": [1], "b": [2]}],
            {1: [1, 2], 2: [2]},
        )

    def test_separation(self):
        lines, nonlinear = sio.contact_cards(self._split("separation"), 1.0e6)
        text = "\n".join(lines)
        self.assertTrue(nonlinear)
        self.assertIn("*SURFACE, NAME=SFCA1, TYPE=ELEMENT\n10,S1", text)
        self.assertIn("*SURFACE, NAME=SFCB1, TYPE=ELEMENT\n11,S1", text)
        self.assertIn("PRESSURE-OVERCLOSURE=LINEAR\n1e+06", text)
        # node-to-face (face-to-face gave forces that did not balance with 10-node elements),
        # symmetric by default: each body's nodes against the other's faces
        self.assertIn("TYPE=NODE TO SURFACE\nSFCB1,SFCA1", text)
        self.assertIn("TYPE=NODE TO SURFACE\nSFCA1,SFCB1", text)

    def test_unsymmetric(self):
        found = self._split("separation")
        found[0]["penetration"] = "unsymmetric"
        text = "\n".join(sio.contact_cards(found, 1.0e6)[0])
        self.assertEqual(text.count("*CONTACT PAIR"), 1)
        self.assertIn("SFCB1,SFCA1", text)
        self.assertNotIn("*FRICTION", text)

    def test_separation_friction_and_rough(self):
        text = "\n".join(sio.contact_cards(self._split("separation", 0.3), 1.0e6)[0])
        self.assertIn("*FRICTION\n0.3,100000", text)
        text = "\n".join(sio.contact_cards(self._split("rough"), 1.0e6)[0])
        self.assertIn("*FRICTION\n%.6g,100000" % core.ROUGH_FRICTION, text)

    def test_sliding_equations(self):
        used = set()
        lines, nonlinear = sio.contact_cards(self._split("sliding"), 1.0e6, {}, used)
        self.assertFalse(nonlinear)
        # one equation per node and its twin: u_z(twin) - u_z(node) = 0 (the normal is z)
        self.assertEqual(lines.count("*EQUATION"), 3)
        self.assertIn("6,3,1,1,3,-1", lines)
        self.assertEqual(used, {1, 2, 3, 6, 7, 8})

    def test_sliding_held_direction_not_worked_out(self):
        # the twin held along z by a constraint: the equation works out the old node's z
        lines, _n = sio.contact_cards(self._split("sliding"), 1.0e6, {6: [("Fixed 1", (0, 0, 1))]})
        self.assertIn("1,3,-1,6,3,1", lines)

    def test_no_contact(self):
        lines, nonlinear = sio.contact_cards(self._split("no_contact"), 1.0e6)
        self.assertEqual((lines, nonlinear), ([], False))


class Results(unittest.TestCase):
    def test_last_sets(self):
        frd = {"Results": [{"time": 0.25}, {"time": 0.5}, {"time": 1.0}]}
        self.assertEqual(sio.last_sets(frd), [{"time": 1.0}])
        self.assertEqual(sio.last_sets({"Results": []}), [])

    def test_arrays(self):
        frd = {
            "Nodes": {3: (0.0, 0.0, 0.0), 5: (1.0, 0.0, 0.0), 9: (0.0, 1.0, 0.0), 12: (0, 0, 1.0)},
            "Tetra4Elem": {7: (3, 5, 9, 12)},
        }
        result = {
            "time": 1.0,
            "disp": {3: (0.0, 0.0, 0.0), 5: (3.0, 4.0, 0.0), 9: (0.0, 0.0, 1.0), 12: (0, 0, 0)},
            # (uniaxial 100 MPa; pure shear 10 MPa)
            "stress": {
                3: (100.0, 0, 0, 0, 0, 0),
                5: (0, 0, 0, 10.0, 0, 0),
                9: (0, 0, 0, 0, 0, 0),
                12: (0, 0, 0, 0, 0, 0),
            },
            "strain": {n: (0.001, 0, 0, 0, 0, 0) for n in (3, 5, 9, 12)},
        }
        a = sio.result_arrays(frd, result)
        # renumbered without gaps, in the solve's order (FreeCAD's compact_result)
        self.assertEqual(a["node_numbers"], [1, 2, 3, 4])
        self.assertEqual(a["old_node_ids"], [3, 5, 9, 12])
        self.assertEqual(a["volumes"], [(1, 2, 3, 4)])
        self.assertEqual(a["nodes"][1], (2, 1.0, 0.0, 0.0))
        self.assertAlmostEqual(a["lengths"][1], 5.0)
        self.assertAlmostEqual(a["von_mises"][0], 100.0)
        self.assertAlmostEqual(a["von_mises"][1], 10.0 * math.sqrt(3.0))
        self.assertAlmostEqual(a["principal_max"][0], 100.0)
        self.assertAlmostEqual(a["principal_max"][1], 10.0)
        self.assertAlmostEqual(a["principal_min"][1], -10.0)
        self.assertAlmostEqual(a["max_shear"][1], 10.0)
        self.assertEqual(len(a["stats"]), 26)  # (FreeCAD's Stats list)
        self.assertAlmostEqual(sio.equivalent_strain(a["strain"])[0], 2.0 / 3.0 * 0.001)


class MeshNumbers(unittest.TestCase):
    def test_stats_and_walls(self):
        mesh = sio.read_unv(os.path.join(FIXTURES, "sim_two_bars_parabolic.unv"))
        stats = sio.mesh_stats(mesh, 10.0)
        self.assertEqual(stats["nodes"], len(mesh.nodes))
        self.assertEqual(stats["elements"], 210)
        self.assertGreater(stats["largest"], stats["smallest"])
        rows = sio.thin_wall_rows(mesh, [("A", 4.76, [1]), ("B", 4.76, [2])])
        self.assertEqual([r[0] for r in rows], ["A", "B"])
        self.assertTrue(all(5.0 < r[2] < 15.0 for r in rows), rows)  # (about 10 mm: 20 %)


if __name__ == "__main__":
    unittest.main()
