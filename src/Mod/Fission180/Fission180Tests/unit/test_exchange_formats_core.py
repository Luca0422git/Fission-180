# SPDX-License-Identifier: LGPL-2.1-or-later
"""FBX, USD and SAT read and written (fbx_core, usd_core, usd_crate_core, sat_core), against files
Blender, Pixar's USD library and an ACIS program wrote. Runs without FreeCAD."""

import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(HERE))

from fission180 import export_usd, fbx_core, sat_core, usd_core  # noqa: E402
from fission180 import mesh_files_core as files  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures", "exchange")
CUBE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
SIDES = [(0, 3, 2, 1), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)]


def box(x, y, z, at=(0, 0, 0)):
    return [(at[0] + a * x, at[1] + b * y, at[2] + c * z) for a, b, c in CUBE]


def part(name, points, color=(1, 0, 0), opacity=1.0):
    triangles = [t for a, b, c, d in SIDES for t in ((a, b, c), (a, c, d))]
    return dict(name=name, points=points, triangles=triangles, color=color, opacity=opacity)


def volume(points, facets):
    a, b, c = (points[facets[:, k]] for k in range(3))
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


class Case(unittest.TestCase):
    def size(self, found, low, high, solid):
        """The mesh in mm: its corners and its volume (its triangles all face out)."""
        points, facets, facts = found
        points = points * (files.METRES[facts["unit"]] * 1000)
        for got, want in ((points.min(0), low), (points.max(0), high)):
            np.testing.assert_allclose(got, want, atol=2e-3)
        self.assertAlmostEqual(volume(points, facets) / solid, 1.0, places=4)


class FbxTests(Case):
    BLENDER = (-55, -10, -20), (115, 10, 505), 25000

    def test_blenders_file(self):
        found = fbx_core.read_fbx(os.path.join(FIXTURES, "blender_parts.fbx"))
        self.size(found, *self.BLENDER)
        self.assertEqual((found[2]["objects"], found[2]["unit"]), (2, "Centimeter"))

    def test_written_and_read_in_every_unit(self):
        import tempfile

        folder = tempfile.mkdtemp(prefix="fission180-fbx-")
        two = [part("Boîte & 1", box(20, 30, 40)), part("two", box(20, 30, 40, (100, 0, 0)))]
        for unit in files.METRES:
            path = os.path.join(folder, unit + ".fbx")
            self.assertEqual(fbx_core.write_fbx(path, two, "Two", unit), 24)
            found = fbx_core.read_fbx(path)
            self.assertEqual(found[2]["unit"], unit)
            self.size(found, (0, 0, 0), (120, 30, 40), 48000)

    def test_the_names_and_colours_are_in_the_file(self):
        data = fbx_core.file_bytes([part("Boîte", box(1, 1, 1), (0.25, 0.5, 1), 0.4)])
        _version, top = fbx_core.read_nodes(data)
        objects = {n.name: n for n in next(t for t in top if t.name == "Objects").nodes}
        self.assertTrue(objects["Model"].values[1].startswith("Boîte\x00"))
        look = fbx_core._properties(objects["Material"])
        self.assertEqual(look["DiffuseColor"], [0.25, 0.5, 1.0])
        self.assertEqual(look["Opacity"], [0.4])

    TEXT = """; FBX 7.4.0 project file
FBXHeaderExtension:  { FBXVersion: 7400 }
GlobalSettings:  { Properties70:  {
        P: "UpAxis", "int", "Integer", "",1
        P: "UnitScaleFactor", "double", "Number", "",2.54
} }
Objects:  {
    Geometry: 11, "Geometry::Box", "Mesh" {
        Vertices: *24 {
            a: 0,0,0,1,0,0,1,1,0,0,1,0,0,0,1,1,0,1,
1,1,1,0,1,1
        }
        PolygonVertexIndex: *24 { a: 0,3,2,-2,0,1,5,-5,1,2,6,-6,2,3,7,-7,3,0,4,-8,4,5,6,-8 }
    }
    Model: 12, "Model::Box", "Mesh" { Properties70:  {
        P: "Lcl Translation", "Lcl Translation", "", "A",0,2,0
        P: "Lcl Scaling", "Lcl Scaling", "", "A",1,3,1
    } }
}
Connections:  {
    ;Model::Box, Model::RootNode
    C: "OO",12,0
    C: "OO",11,12
}
"""

    def text(self, text):
        import tempfile

        path = os.path.join(tempfile.mkdtemp(prefix="fission180-fbx-"), "text.fbx")
        with open(path, "w") as handle:
            handle.write(text)
        return fbx_core.read_fbx(path)

    def test_the_text_form_in_inches_y_up(self):
        # 1 x 3 x 1 in, 2 in up (Y, which becomes Z); its Z becomes -Y
        found = self.text(self.TEXT)
        self.assertEqual(found[2]["unit"], "Inch")
        self.size(found, (0, -25.4, 50.8), (25.4, 0, 127), 3 * 25.4**3)

    def test_broken_files_say_why(self):
        with open(os.path.join(FIXTURES, "blender_parts.fbx"), "rb") as handle:
            whole = handle.read()
        for data in (whole[:3000], whole[:40], b"", b"solid x", self.TEXT[:700].encode()):
            with self.assertRaises(files.FileError):
                fbx_core.read_nodes(data)
        with self.assertRaisesRegex(files.FileError, "old FBX"):
            self.text(self.TEXT.replace("7400", "6100"))


class UsdTests(Case):
    def read(self, name):
        return usd_core.read_usd(os.path.join(FIXTURES, name))

    def test_blenders_text_and_binary(self):
        for name in ("blender_parts.usda", "blender_parts.usdc"):
            self.size(self.read(name), *FbxTests.BLENDER)

    def test_pixars_package(self):
        inch = 25.4
        found = self.read("pixar_assembly.usdz")
        self.size(found, (0, 0, -inch), (12 * inch, 12 * inch, 3 * inch), 45 * inch**3)
        facts = found[2]
        self.assertEqual((facts["objects"], facts["unit"]), (5, "Inch"))
        self.assertEqual((facts["left_out"], facts["missing"]), ({"Sphere": 1}, []))

    def test_ours_read_back(self):
        import tempfile

        folder = tempfile.mkdtemp(prefix="fission180-usd-")
        two = [part("A", box(20, 30, 40)), part("B", box(20, 30, 40, (100, 0, 0)))]
        for write, name in ((export_usd.write_usdz, "t.usdz"), (export_usd.write_usda, "t.usda")):
            path = os.path.join(folder, name)
            self.assertEqual(write(path, two, "Two"), 24)
            self.size(usd_core.read_usd(path), (0, 0, 0), (120, 30, 40), 48000)

    def test_a_file_that_is_not_there_is_named(self):
        import tempfile

        path = os.path.join(tempfile.mkdtemp(prefix="fission180-usd-"), "top.usda")
        with open(path, "w") as handle:
            handle.write('#usda 1.0\ndef Xform "A" (\n  prepend references = @./gone.usda@\n) {}\n')
        found = usd_core.read_usd(path)
        self.assertEqual((len(found[1]), found[2]["missing"]), (0, ["./gone.usda"]))

    def test_broken_files_say_why(self):
        import tempfile

        folder = tempfile.mkdtemp(prefix="fission180-usd-")
        with open(os.path.join(FIXTURES, "blender_parts.usdc"), "rb") as handle:
            whole = handle.read()
        for i, data in enumerate((whole[:500], whole[:2000], b"", b"#usda 1.0\ndef Mesh {", b"PK")):
            path = os.path.join(folder, "%d.usd" % i)
            with open(path, "wb") as handle:
                handle.write(data)
            with self.assertRaises(files.FileError, msg=str(i)):
                usd_core.read_usd(path)


class PolygonTests(unittest.TestCase):
    def test_a_quad_with_a_corner_in(self):
        # an arrow head: the cut has to go through its inner corner (area 1)
        points = [(0, 0, 0), (2, 0, 0), (0.5, 0.5, 0), (0, 2, 0)]
        facets = files.cut_polygons(points, [4], [0, 1, 2, 3])
        p = np.array(points)
        areas = [np.cross(p[b] - p[a], p[c] - p[a])[2] / 2 for a, b, c in facets]
        self.assertEqual(len(areas), 2)
        self.assertTrue(all(a > 0 for a in areas))
        self.assertAlmostEqual(sum(areas), 1.0)

    def test_corners_that_are_not_there(self):
        with self.assertRaises(files.FileError):
            files.cut_polygons([(0, 0, 0)], [3], [0, 1, 2])


def faces(low, high, inside=False):
    corner = [[low[k], high[k]] for k in range(3)]
    points = [tuple(corner[k][c[k]] for k in range(3)) for c in CUBE]
    return [[[points[i] for i in (side[::-1] if inside else side)]] for side in SIDES]


def sat_volume(body):
    return sum(
        sum(p * n for p, n in zip(loop[0], sat_core.newell(loop))) / 6
        for shell in body["shells"]
        for face in shell
        for loop in face
    )


class SatTests(unittest.TestCase):
    def test_written_and_read(self):
        bodies = [
            {"shells": [faces((0, 0, 0), (20, 30, 40)), faces((5, 5, 5), (10, 10, 10), True)]},
            {"shells": [faces((100, 0, 0), (110, 10, 10))]},
        ]
        text = sat_core.sat_text(bodies)
        found = sat_core.read_sat(text)
        self.assertEqual([len(b["shells"]) for b in found], [2, 1])
        self.assertAlmostEqual(sat_volume(found[0]), 24000 - 125)
        self.assertAlmostEqual(sat_volume(found[1]), 1000)
        self.assertTrue(text.startswith("700 0 2 0 \n"))
        self.assertIn("coedge", text)

    def test_an_older_file_in_centimetres_that_is_moved(self):
        # version 4.0: no pattern pointers, no edge parameters; the body 3 cm along X
        out = []
        for line in sat_core.sat_text([{"shells": [faces((0, 0, 0), (1, 1, 1))]}]).split("\n"):
            words = line.split()
            if len(words) > 4 and words[1:4] == ["$-1", "-1", "$-1"]:
                words = words[:2] + words[4:]
                if words[0] == "edge":
                    words = words[:3] + words[4:5] + words[6:-3] + ["#"]
                if words[0] == "body":
                    words[4] = "$TRANSFORM"
            out.append(" ".join(words))
        out[0], out[2] = "400 0 1 0 ", "10 9.9999999999999995e-007 1e-010 "
        records = [i for i, line in enumerate(out) if line.endswith("#")]
        move = "transform $-1 1 0 0 0 1 0 0 0 1 3 0 0 1 no_rotate no_reflect no_shear #"
        out.insert(records[-1] + 1, move)
        text = "\n".join(out).replace("$TRANSFORM", "$%d" % len(records))
        body = sat_core.read_sat(text)[0]
        points = [p for s in body["shells"] for f in s for loop in f for p in loop]
        self.assertEqual(min(points), (30.0, 0.0, 0.0))
        self.assertAlmostEqual(sat_volume(body), 1000)

    def test_what_cannot_be_read_says_why(self):
        good = sat_core.sat_text([{"shells": [faces((0, 0, 0), (1, 1, 1))]}])
        with self.assertRaisesRegex(sat_core.SatError, "cylinders or cones.*STEP"):
            sat_core.read_sat(good.replace("plane-surface", "cone-surface", 1))
        for text in ("", "solid x", good[:600], good.replace("$1 ", "$999 ")):
            with self.assertRaises(sat_core.SatError):
                sat_core.read_sat(text)


if __name__ == "__main__":
    unittest.main()
