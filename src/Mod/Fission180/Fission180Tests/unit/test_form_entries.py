# SPDX-License-Identifier: LGPL-2.1-or-later
"""The entries of FORM > CREATE, SYMMETRY and UTILITIES, run the way their dialogs run them."""

import itertools
import math
import unittest

import numpy as np

from fission180 import form_cage as fc, form_create as create, form_entries  # noqa: F401
from fission180 import form_subdiv as fs, form_symmetry as symmetry, form_tools as ft

TOOLS, EMPTY = ft.TOOLS, fc.Cage([], [])


NAMES = itertools.count()  # (two picks of one name would be the same thing picked twice)


def plane(origin=(0, 0, 0), normal=(0, 0, 1)):
    x = (1, 0, 0) if normal[0] == 0 else (0, 1, 0)
    return ft.Outside("plane", frame=np.column_stack([origin, x, np.cross(normal, x), normal]))


def axis(origin=(0, 0, 0), way=(0, 0, 1)):
    return ft.Outside("axis", frame=np.column_stack([origin, np.zeros((3, 2)), way]))


def circle(radius, z=0.0, turn=np.eye(3)):
    a = 2 * math.pi * np.arange(360) / 360
    ring = np.column_stack([radius * np.cos(a), radius * np.sin(a), np.full(360, float(z))])
    return ft.Outside("curves", points=ring @ turn.T, closed=True, name=str(next(NAMES)))


def line(*points):
    return ft.Outside(
        "curves", points=points, corners=range(1, len(points) - 1), name=str(next(NAMES))
    )


class Entries(unittest.TestCase):
    def run_(self, key, boxes, cage=EMPTY, closed=None, low=None, high=None, **values):
        out, after = TOOLS[key](cage, boxes, values)
        self.assertEqual(out.problems(), [])
        if closed is not None:
            self.assertEqual(out.is_closed(), closed)
        if low is not None:
            a, b = create.size_of(out)
            self.assertLess(abs(np.concatenate([a, b]) - [*low, *high]).max(), 1e-4, (a, b))
        return out, after

    def test_none_is_missing(self):
        ft.load()  # (as the workspace does: a tool may live in a file of its own, as Wrap Mesh)
        mine = [
            key for key, group, *_ in ft.ENTRIES if group in ("CREATE", "SYMMETRY", "UTILITIES")
        ]
        self.assertEqual([k for k in mine if k not in TOOLS and k not in ft.OWN], [])

    def test_primitives_on_planes(self):
        on = {"plane": [plane()]}
        self.run_("Box", on, closed=True, low=(-20, -20, 0), high=(20, 20, 20))
        front = {
            "plane": [plane((0, 0, 0), (0, -1, 0))]
        }  # (X to the right, Z up, towards the viewer)
        self.run_("Box", front, closed=True, low=(-10, -30, 0), high=(30, 0, 10),
                  x=10, y=5, length=40, width=10, height=30)  # fmt: skip
        self.run_("Plane", on, closed=False, low=(-20, -20, 0), high=(20, 20, 0))
        self.run_(
            "Cylinder",
            on,
            closed=False,
            low=(-20, -20, -20),
            high=(20, 20, 20),
            direction="Symmetric",
        )
        self.run_("Sphere", on, closed=True, low=(-20,) * 3, high=(20,) * 3)
        self.run_("Torus", on, closed=True, low=(-25, -25, -5), high=(25, 25, 5))
        self.run_("Quadball", on, closed=True, low=(-20,) * 3, high=(20,) * 3)
        with self.assertRaisesRegex(fc.FormError, "plane"):
            TOOLS["Box"](EMPTY, {})

    def test_symmetry_rows(self):
        on = {"plane": [plane((5, 0, 0), (1, 0, 0))]}
        out, _ = self.run_("Box", on, symmetry="Mirror", width_symmetry=True)
        self.assertEqual([s["normal"] for s in out.symmetry], [[0, 1, 0], [0, 0, 1]])
        symmetry.check(out)
        out, _ = self.run_("Cylinder", on, symmetry="Circular", symmetric_faces=8)
        self.assertEqual((out.symmetry[0]["count"], out.symmetry[0]["axis"]), (8, [1, 0, 0]))
        with self.assertRaisesRegex(fc.FormError, "alike parts"):
            TOOLS["Cylinder"](EMPTY, on, {"symmetry": "Circular", "symmetric_faces": 3})

    def test_beside_and_joined(self):
        on = {"plane": [plane()]}
        one, _ = self.run_("Plane", on)
        out, after = self.run_("Plane", on, one, x=100)
        self.assertEqual((len(out.bodies()), after["faces"]), (2, [4, 5, 6, 7]))
        out, _ = self.run_("Plane", on, one, x=40, operation="Join")
        self.assertEqual((len(out.bodies()), len(out.points)), (1, 15))
        with self.assertRaisesRegex(fc.FormError, "New Body"):
            TOOLS["Plane"](one, on, {"x": 100, "operation": "Join"})

    def test_from_curves(self):
        self.run_(
            "Extrude", {"curves": [circle(10)]}, closed=False, low=(-10, -10, 0), high=(10, 10, 20)
        )
        self.run_("Extrude", {"curves": [circle(10)]}, low=(-10, -10, -10), high=(10, 10, 10),
                  direction="Symmetric")  # fmt: skip
        # four separate lines of a sketch are one outline
        p = [(0, 0, 0), (20, 0, 0), (20, 10, 0), (0, 10, 0)]
        square = [line(p[0], p[1]), line(p[2], p[1]), line(p[2], p[3]), line(p[3], p[0])]
        out, _ = self.run_(
            "Extrude", {"curves": square}, low=(0, 0, 0), high=(20, 10, 20), keep_creases=True
        )
        self.assertEqual(len(out.creases), 8)
        self.run_("Revolve", {"curves": [line((5, 0, 0), (5, 0, 10))], "axis": [axis()]}, closed=False,
                  low=(-5, -5, 0), high=(5, 5, 10), symmetry="Circular")  # fmt: skip
        self.run_("Revolve", {"curves": [line((5, 0, 0), (5, 0, 10))], "axis": [axis()]}, closed=False,
                  low=(0, 0, 0), high=(5, 5, 10), type="Angle")  # fmt: skip
        self.run_("Sweep", {"profile": {"curves": [circle(3)]}, "path": {"curves": [line((0, 0, 0), (0, 0, 40))]}},
                  closed=False, low=(-3, -3, 0), high=(3, 3, 20), distance=0.5)  # fmt: skip
        rings = {"profiles": {"curves": [circle(10), circle(5, 20), circle(10, 40)]}}
        self.run_(
            "Loft", rings, closed=False, low=(-10, -10, 0), high=(10, 10, 40), start="Direction"
        )
        self.run_("Pipe", {"curves": [line((0, 0, 0), (50, 0, 0)), line((25, 0, 0), (25, 40, 0))]}, closed=True,
                  end_type="Square")  # fmt: skip

    def test_face(self):
        placed = {"placed": {"corners": [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)]}}
        one, _ = self.run_("Face", placed, closed=False)
        out, _ = self.run_("Face", {"edges": {"edges": [(1, 2)]}, "placed": {"corners": [(20, 0, 0), (20, 10, 0)]}},
                           one, low=(0, 0, 0), high=(20, 10, 0), mode="Edge")  # fmt: skip
        out, _ = self.run_("Face", {"edges": {"edges": [(1, 5), (0, 1)] if (1, 5) in out.edges() else [(1, 4), (0, 1)]},
                                    "placed": {"corners": [(0, -9, 0), (10, -9, 0), (20, -9, 0)]}},
                           out, mode="Chain")  # fmt: skip
        self.assertEqual((len(out.faces), len(out.points)), (4, 9))

    def test_symmetry_tools(self):
        cage = create.box(20, 20, 20, (4, 4, 4))
        middles = np.array([cage.points[list(f)].mean(axis=0) for f in cage.faces])
        at = [
            int(np.linalg.norm(middles - p, axis=1).argmin())
            for p in ((10, 2.5, 12.5), (-10, 2.5, 12.5))
        ]
        boxes = {"first face": {"faces": at[:1]}, "second face": {"faces": at[1:]}}
        out, after = self.run_("MirrorInternal", boxes, cage)
        self.assertEqual(out.symmetry[0]["normal"], [1, 0, 0])
        some, _ = self.run_("IsolateSymmetry", {"faces": at[:1]}, out)
        self.assertEqual(len(symmetry.isolated(some)), 8)
        out, _ = self.run_("ClearSymmetry", {"bodies": [out.bodies()[0]]}, out)
        self.assertEqual(out.symmetry, [])
        out, after = self.run_("MirrorDuplicate", {"bodies": [cage.bodies()[0]], "plane": [plane((30, 0, 0), (1, 0, 0))]},
                               cage, low=(-10, -10, 0), high=(70, 10, 20))  # fmt: skip
        self.assertEqual(len(out.bodies()), 2)
        out, _ = self.run_("CircularDuplicate", {"bodies": [cage.bodies()[0]], "axis": [axis((40, 0, 0))]}, cage,
                           quantity=5)  # fmt: skip
        self.assertEqual(len(out.bodies()), 5)
        tube = create.cylinder(20, 30)
        out, after = self.run_(
            "CircularInternal", {"first face": {"faces": [0]}, "second face": {"faces": [1]}}, tube
        )
        self.assertIn("8 alike parts", after["note"])

    def test_utilities_on_one_of_two_bodies(self):
        fold = create.box(40, 40, 10, (6, 6, 2))
        fold.points[int(np.argmin(np.linalg.norm(fold.points - (0, 0, 10), axis=1)))] = (0, 0, -30)
        two = create.place(
            create.quadball(10), create.turned_matrix((100, 0, 0), (1, 0, 0), (0, 0, 1))
        )
        both = create.added(two, fold)[0]
        body = [both.bodies()[1]]
        same, after = self.run_("RepairBody", {"bodies": body}, both)
        self.assertIs(same, both)
        self.assertIn("faces that go through another", after["note"])
        out, after = self.run_("RepairBody", {"bodies": body}, both, auto_repair=True)
        self.assertIn("no longer cross", after["note"])
        self.assertLess(abs(out.points[: len(two.points)] - two.points).max(), 1e-12)
        out, _ = self.run_("MakeUniform", {"bodies": body}, both)
        self.assertLess(abs(out.points[: len(two.points)] - two.points).max(), 1e-12)

    def test_a_tool_on_a_symmetrical_form(self):
        """Crease through the registry: on both sides."""
        cage, _ = TOOLS["Box"](EMPTY, {"plane": [plane()]}, {"symmetry": "Mirror"})
        edge = next(e for e in cage.edges() if (cage.points[list(e)][:, 0] > 19).all())
        out, _ = TOOLS["Crease"](cage, {"edges": [edge]})
        self.assertEqual(len(out.creases), 2)

    def test_a_mesh(self):
        class Mesh:
            Facets = ()
            ball = create.quadball(20, 2)
            Topology = ([tuple(p) for p in create.on_surface(ball)],
                        [t for f in ball.faces for t in (f[:3], (f[0], f[2], f[3]))])  # fmt: skip

        out, _ = self.run_("Convert", {"models": [ft.Outside("models", Mesh())]}, closed=True)
        self.assertEqual(len(out.faces), 24)
        self.assertAlmostEqual(fs.Refined(out, 3).volume(), 4154, delta=10)


if __name__ == "__main__":
    unittest.main()
