# SPDX-License-Identifier: LGPL-2.1-or-later
"""mesh_files_core: 3MF plates (copies, components, places, mirrored, other files) and OBJ
faces of many corners. Pure numpy, no FreeCAD."""

import os
import struct
import tempfile
import unittest
import zipfile

import numpy as np

from fission180 import mesh_files_core as files
from fission180 import mesh_core as core

NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
V = [(x, y, z) for x in (0, 10) for y in (0, 10) for z in (0, 10)]
F = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6),
     (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]


def cube(number, loose=False):
    points, facets = V, F
    if loose:  # each triangle with points of its own
        points = [V[i] for f in F for i in f]
        facets = [(3 * k, 3 * k + 1, 3 * k + 2) for k in range(len(F))]
    return '<object id="%s"><mesh><vertices>%s</vertices><triangles>%s</triangles></mesh></object>' % (
        number,
        "".join('<vertex x="%g" y="%g" z="%g"/>' % p for p in points),
        "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % f for f in facets),
    )


def model(resources, build, more=""):
    return (
        '<?xml version="1.0" encoding="UTF-8"?><model unit="inch" xmlns="%s"%s><resources>%s'
        "</resources><build>%s</build></model>" % (NS, more, resources, build)
    )


def at(x=0, y=0, z=0):
    return ' transform="1 0 0 0 1 0 0 0 1 %g %g %g"' % (x, y, z)


def item(number, place="", more=""):
    return '<item objectid="%s"%s%s/>' % (number, place, more)


class ThreeMF(unittest.TestCase):
    def read(self, text, name="3D/3dmodel.model", others=()):
        path = os.path.join(tempfile.mkdtemp(), "a.3mf")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(name, text)
            for other, data in others:
                archive.writestr(other, data)
        points, facets, facts = files.read_3mf(path)
        self.assertEqual(core.boundary_edges([tuple(f) for f in facets.tolist()]), [])
        lo, hi = points.min(axis=0), points.max(axis=0)
        volume = core.signed_volume(points.tolist(), facets.tolist())
        return round(volume, 6), lo.tolist(), hi.tolist(), facts

    def test_one(self):
        volume, lo, hi, facts = self.read(model(cube(1), item(1, at(100, 0, 5))))
        self.assertEqual((volume, lo, hi), (1000, [100, 0, 5], [110, 10, 15]))
        self.assertEqual(facts, {"objects": 1, "colours": False, "unit": "inch"})

    def test_copies_on_the_plate(self):
        volume, lo, hi, facts = self.read(model(cube(1), item(1) + item(1, at(30))))
        self.assertEqual((volume, lo, hi), (2000, [0, 0, 0], [40, 10, 10]))
        self.assertEqual(facts["objects"], 2)

    def test_components_and_their_places(self):
        parts = "".join(
            '<component objectid="1"%s/>' % place for place in ("", at(20))
        )
        two = '<object id="2"><components>%s</components></object>' % parts
        three = '<object id="3"><components><component objectid="2"%s/></components></object>' % at(0, 7)
        volume, lo, hi, _facts = self.read(model(cube(1) + two, item(2, at(0, 0, 50))))
        self.assertEqual((volume, lo, hi), (2000, [0, 0, 50], [30, 10, 60]))
        volume, lo, hi, _facts = self.read(model(cube(1) + two + three, item(3, at(0, 0, 50))))
        self.assertEqual((volume, lo, hi), (2000, [0, 7, 50], [30, 17, 60]))

    def test_turned_then_moved(self):
        turn = ' transform="0 1 0 -1 0 0 0 0 1 0 0 0"'  # a quarter turn about Z
        two = '<object id="2"><components><component objectid="1"%s/></components></object>' % at(20)
        volume, lo, hi, _facts = self.read(model(cube(1) + two, item(2, turn)))
        self.assertEqual((volume, lo, hi), (1000, [-10, 20, 0], [0, 30, 10]))

    def test_mirrored_faces_out(self):
        volume, lo, _hi, _f = self.read(
            model(cube(1), item(1, ' transform="-1 0 0 0 1 0 0 0 1 0 0 0"'))
        )
        self.assertEqual((volume, lo), (1000, [-10, 0, 0]))

    def test_unused_objects_stay_out(self):
        self.assertEqual(self.read(model(cube(1) + cube(9), item(1)))[0], 1000)

    def test_nothing_on_the_plate(self):
        self.assertEqual(self.read(model(cube(1), ""))[0], 1000)

    def test_parts_in_other_files(self):
        more = ' xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06"'
        two = (
            '<object id="2"><components><component p:path="/3D/Objects/a.model" objectid="1"/>'
            "</components></object>"
        )
        volume, lo, _hi, _f = self.read(
            model(two, item(2, at(5)), more), others=[("3D/Objects/a.model", model(cube(1), ""))]
        )
        self.assertEqual((volume, lo), (1000, [5, 0, 0]))

    def test_other_spellings(self):
        text = model(cube(1), item(1))
        self.assertEqual(self.read(text, name="3D/thing.model")[0], 1000)
        self.assertEqual(self.read(text.replace('"', "'"))[0], 1000)
        named = text.replace("xmlns=", "xmlns:m=").replace("</", "\0").replace("<", "<m:")
        named = named.replace("\0", "</m:").replace("<m:?xml", "<?xml")
        self.assertEqual(self.read(named)[0], 1000)

    def test_microns_become_millimetres(self):
        volume, _lo, hi, facts = self.read(model(cube(1), item(1, at(990))).replace("inch", "micron"))
        self.assertEqual((round(hi[0], 9), facts["unit"]), (1.0, "millimeter"))

    def test_sixteen_bit_text(self):
        text = model(cube(1), item(1)).replace("UTF-8", "UTF-16")
        self.assertEqual(self.read(text.encode("utf-16"))[0], 1000)

    def test_loose_points_joined(self):
        self.assertEqual(self.read(model(cube(1, loose=True), item(1)))[0], 1000)

    def test_made_of_itself(self):
        two = '<object id="2"><components><component objectid="2"/></components></object>'
        with self.assertRaises(files.FileError):
            self.read(model(cube(1) + two, item(2)))

    def test_points_that_are_not_there(self):
        with self.assertRaises(files.FileError):
            self.read(model(cube(1).replace('v1="7"', 'v1="70"').replace('v3="7"', 'v3="70"'), item(1)))


class Ply(unittest.TestCase):
    """What 3D scanners write: text or binary, colours, faces of any number of corners."""

    CUBE = [(x, y, z) for z in (0, 2) for x, y in ((0, 0), (3, 0), (3, 1), (0, 1))]
    SIDES = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]

    def write(self, data):
        path = os.path.join(tempfile.mkdtemp(prefix="fission180-ply-"), "scan.ply")
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def header(self, form, faces):
        return (
            "ply\nformat %s 1.0\ncomment made by a scanner\nelement vertex 8\n"
            "property float x\nproperty float y\nproperty float z\nproperty uchar red\n"
            "element face %d\nproperty list uchar int vertex_indices\nend_header\n" % (form, faces)
        ).encode()

    def volume(self, points, facets):
        a, b, c = (points[facets[:, k]] for k in range(3))
        return float((a * np.cross(b, c)).sum() / 6.0)

    def test_text_with_colours_and_four_corners(self):
        text = "".join("%g %g %g 200\n" % p for p in self.CUBE)
        text += "".join("4 %d %d %d %d\n" % s for s in self.SIDES)
        points, facets = files.read_ply(self.write(self.header("ascii", 6) + text.encode()))
        self.assertEqual(facets.shape, (12, 3))
        self.assertAlmostEqual(self.volume(points, facets), 6.0)

    def test_binary_both_ways_round_and_mixed_faces(self):
        mixed = [s for s in self.SIDES[1:]] + [(3, 2, 1), (3, 1, 0)]
        for form, order in (("binary_little_endian", "<"), ("binary_big_endian", ">")):
            for faces in (self.SIDES, mixed):
                data = b"".join(struct.pack(order + "3fB", *p, 200) for p in self.CUBE)
                data += b"".join(
                    struct.pack(order + "B%di" % len(s), len(s), *s) for s in faces
                )
                points, facets = files.read_ply(self.write(self.header(form, len(faces)) + data))
                self.assertEqual(len(facets), 12)
                self.assertAlmostEqual(self.volume(points, facets), 6.0)

    def test_points_only_and_broken_files_say_so(self):
        text = "".join("%g %g %g 200\n" % p for p in self.CUBE).encode()
        for data, words in (
            (self.header("ascii", 0) + text, "only points"),
            (self.header("ascii", 6) + text[:20], "stops early"),
            (self.header("binary_little_endian", 6) + b"\0" * 30, "stops early"),
            (b"solid x\n", "not a PLY"),
        ):
            with self.assertRaises(files.FileError) as caught:
                files.read_ply(self.write(data))
            self.assertIn(words, str(caught.exception))


class Obj(unittest.TestCase):
    def read(self, text):
        path = os.path.join(tempfile.mkdtemp(), "a.obj")
        with open(path, "wb") as handle:
            handle.write(text.encode())
        return files.read_obj(path)

    def area(self, text):
        points, facets = self.read(text)
        normals = [core.facet_normal(points.tolist(), f) for f in facets.tolist()]
        self.assertTrue(all(n[2] > 0 for n in normals), normals)  # all wound like the face
        return round(sum(n[2] for n in normals) / 2, 9), len(facets)

    def test_many_corners(self):
        hexagon = "v 0 0 0\nv 1 0 0\nv 2 1 0\nv 1 2 0\nv 0 2 0\nv -1 1 0\nf 1 2 3 4 5 6\n"
        self.assertTrue(files.obj_needs_care(hexagon.encode()))
        self.assertEqual(self.area(hexagon), (4.0, 4))

    def test_a_corner_that_points_in(self):
        ell = "v 0 0 0\nv 4 0 0\nv 4 1 0\nv 1 1 0\nv 1 4 0\nv 0 4 0\nf %s\n"
        for turn in range(6):
            order = [str((k + turn) % 6 + 1) for k in range(6)]
            self.assertEqual(self.area(ell % " ".join(order)), (7.0, 4))

    def test_in_metres(self):
        ell = "v 0 0 0\nv 4e-6 0 0\nv 4e-6 1e-6 0\nv 1e-6 1e-6 0\nv 1e-6 4e-6 0\nv 0 4e-6 0\nf 1 2 3 4 5 6"
        self.assertEqual(self.read(ell)[1].shape, (4, 3))

    def test_numbers_slashes_and_long_lines(self):
        text = "v 0 0 0 1.0\nv 1 0 0 1.0\nv 1 1 0 1.0\nv 0 1 0 1.0\nf -4/1/1 -3//1 \\\r\n -2/2 -1 # x\n"
        self.assertTrue(files.obj_needs_care(text.encode()))
        self.assertEqual(self.area(text), (1.0, 2))

    def test_plain_files_are_left_to_freecad(self):
        plain = "v 0 0 0\nv 1 0 0 \nv 1 1 0\nv 0 1 0 # four\nf 1/1/1 2/1/1 3/1/1 4/1/1\nf 1 2 3 # a b c\n"
        self.assertFalse(files.obj_needs_care(plain.encode()))
        coloured = "v 0 0 0 0.5 0.5 0.5\n"
        self.assertFalse(files.obj_needs_care(coloured.encode()))

    def test_a_cube_of_loose_faces_closes(self):
        text = "".join(
            "".join("v %g %g %g\n" % V[i] for i in f) + "f -3 -2 -1\n" for f in F
        )
        _points, facets = self.read(text)
        self.assertEqual(core.boundary_edges([tuple(f) for f in facets.tolist()]), [])


if __name__ == "__main__":
    unittest.main()
