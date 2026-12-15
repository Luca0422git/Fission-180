# SPDX-License-Identifier: LGPL-2.1-or-later
"""fission180/edge_kind.py without FreeCAD: the kind of a curve known only by points along it,
and how edges FreeCAD has no curve type for are read (stand-in edges whose .Curve raises
"undefined curve type", as a degenerated pole's or an edge with no 3D curve does), by the
helper itself, by the AI's selectors and by query_geometry's facts and refs (Luca's Body1,
2026-12-15). Fission180Tests/unit/test_edge_kinds_freecad.py does the same on real shapes."""

import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, MODULE)

from fission180 import edge_kind  # noqa: E402
from fission180.ai import geometry_facts as gf  # noqa: E402
from fission180.ai.ops import selectors  # noqa: E402


# -- stand-ins for FreeCAD's vectors, curves and edges --------------------------------------------
class V:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = float(x), float(y), float(z)

    def __sub__(self, other):
        return V(self.x - other.x, self.y - other.y, self.z - other.z)


class _Vertex:
    def __init__(self, p):
        self.Point = V(*p)


def _curve(name, **attrs):
    """An object whose class is called like FreeCAD's curve (Line, Circle...)."""
    obj = type(name, (), {})()
    obj.TypeId = "Part::Geom" + name
    for key, value in attrs.items():
        setattr(obj, key, value)
    return obj


def _line(a, b):
    return lambda t: tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _arc(centre, radius, a0, a1):
    return lambda t: (
        centre[0] + radius * math.cos(a0 + (a1 - a0) * t),
        centre[1] + radius * math.sin(a0 + (a1 - a0) * t),
        centre[2],
    )


def _helix(t):
    return (math.cos(3 * t), math.sin(3 * t), 2.0 * t)


class _Edge:
    """path: t in [0, 1] -> (x, y, z). curve: what .Curve gives; unnamed: .Curve raises
    TypeError("undefined curve type") like FreeCAD's."""

    def __init__(
        self, path=None, curve=None, unnamed=False, degenerated=False, no_discretize=False
    ):
        self.path = path or (lambda t: (0.0, 0.0, 0.0))
        self._curve = curve
        self.unnamed = unnamed
        self.Degenerated = degenerated
        self.no_discretize = no_discretize
        self.FirstParameter, self.LastParameter = 0.0, 1.0

    @property
    def Curve(self):
        if self.unnamed or self.Degenerated:
            raise TypeError("undefined curve type")
        return self._curve

    @property
    def Length(self):
        pts = [self.path(k / 200.0) for k in range(201)]
        return sum(math.dist(pts[k], pts[k + 1]) for k in range(200))

    @property
    def Vertexes(self):
        a, b = self.path(0.0), self.path(1.0)
        return [_Vertex(a)] if math.dist(a, b) < 1e-12 else [_Vertex(a), _Vertex(b)]

    @property
    def CenterOfMass(self):
        pts = [self.path(k / 100.0) for k in range(101)]
        return V(*[sum(p[i] for p in pts) / len(pts) for i in range(3)])

    def isClosed(self):
        return math.dist(self.path(0.0), self.path(1.0)) < 1e-12

    def discretize(self, Number=2):
        if self.no_discretize:
            raise RuntimeError("Discretization of edge failed")
        return [V(*self.path(k / (Number - 1.0))) for k in range(Number)]

    def valueAt(self, t):
        return V(*self.path(t))


class _Shape:
    def __init__(self, edges):
        self.Edges = edges


def _points(path, count=9):
    return [path(k / (count - 1.0)) for k in range(count)]


class KindFromPoints(unittest.TestCase):
    def test_a_straight_run_is_a_line_with_its_direction(self):
        kind, facts = edge_kind.kind_from_points(_points(_line((1, 1, 0), (9, 7, 0))))
        self.assertEqual(kind, "line")
        for got, want in zip(facts["direction"], (0.8, 0.6, 0.0)):
            self.assertAlmostEqual(got, want, places=12)

    def test_noise_below_the_tolerance_is_still_a_line(self):
        pts = _points(_line((0, 0, 0), (100, 0, 0)))
        pts[4] = (pts[4][0], 1e-6, 0.0)  # (1e-8 of the length off)
        self.assertEqual(edge_kind.kind_from_points(pts)[0], "line")
        pts[4] = (pts[4][0], 0.5, 0.0)
        self.assertNotEqual(edge_kind.kind_from_points(pts)[0], "line")

    def test_an_arc_and_a_whole_circle(self):
        for a0, a1 in ((0.0, 1.2), (0.3, 0.3 + 2 * math.pi)):
            kind, facts = edge_kind.kind_from_points(_points(_arc((5, -2, 3), 4.0, a0, a1)))
            self.assertEqual(kind, "circle", (a0, a1))
            self.assertAlmostEqual(facts["radius"], 4.0, places=9)
            for got, want in zip(facts["center"], (5, -2, 3)):
                self.assertAlmostEqual(got, want, places=9)
            self.assertAlmostEqual(abs(facts["axis"][2]), 1.0, places=12)

    def test_a_helix_is_other(self):
        self.assertEqual(edge_kind.kind_from_points(_points(_helix))[0], "other")

    def test_points_in_one_spot_are_degenerate(self):
        self.assertEqual(edge_kind.kind_from_points([(1, 2, 3)] * 9)[0], "degenerate")
        self.assertEqual(edge_kind.kind_from_points([(1, 2, 3)])[0], "degenerate")
        self.assertEqual(edge_kind.kind_from_points([])[0], "degenerate")

    def test_three_points_in_a_row_make_no_circle(self):
        self.assertIsNone(edge_kind.circle_through([(0, 0, 0), (1, 0, 0), (2, 0, 0)]))
        self.assertIsNone(edge_kind.straight([(0, 0, 0), (1, 1, 0), (2, 0, 0)]))


class Describe(unittest.TestCase):
    def test_a_degenerated_edge(self):
        pole = _Edge(degenerated=True)
        found = edge_kind.describe(pole)
        self.assertEqual(found.kind, "degenerate")
        self.assertTrue(found.degenerate)
        self.assertIn("no length", found.why)
        self.assertIsNone(found.direction())
        self.assertIsNone(found.radius())

    def test_a_degenerated_edge_whose_curve_is_named(self):
        """A cone's tip: FreeCAD names its curve (a circle of radius 0), it is still a point."""
        tip = _Edge(curve=_curve("Circle", Center=V(0, 0, 10), Axis=V(0, 0, 1), Radius=0.0))
        tip.Degenerated = True
        tip.unnamed = False
        self.assertEqual(edge_kind.kind(tip), "degenerate")
        self.assertIsNone(edge_kind.curve(tip))
        self.assertEqual(edge_kind.type_id(tip), "")
        self.assertFalse(edge_kind.is_circle(tip))

    def test_named_curves(self):
        line = _Edge(_line((0, 0, 0), (0, 0, 5)), curve=_curve("Line"))
        self.assertEqual(edge_kind.kind(line), "line")
        self.assertEqual(edge_kind.describe(line).direction(), (0.0, 0.0, 1.0))
        self.assertTrue(edge_kind.is_line(line))
        self.assertEqual(edge_kind.type_id(line), "Part::GeomLine")
        circle = _Edge(
            _arc((0, 0, 0), 3.0, 0, 1),
            curve=_curve("Circle", Center=V(0, 0, 0), Axis=V(0, 0, 2), Radius=3.0),
        )
        self.assertEqual(edge_kind.describe(circle).circle(), ((0, 0, 0), (0, 0, 1), 3.0))
        self.assertTrue(edge_kind.is_circle(circle))
        self.assertEqual(edge_kind.kind(_Edge(_helix, curve=_curve("BSplineCurve"))), "bspline")
        self.assertEqual(edge_kind.kind(_Edge(_helix, curve=_curve("Hyperbola"))), "other")
        self.assertFalse(edge_kind.describe(line).guessed)
        self.assertEqual(edge_kind.describe(line).why, "")

    def test_an_unnamed_straight_edge_is_a_line(self):
        edge = _Edge(_line((1, 1, 0), (9, 7, 0)), unnamed=True)
        found = edge_kind.describe(edge)
        self.assertEqual(found.kind, "line")
        self.assertTrue(found.guessed)
        self.assertIn("cannot name", found.why)
        self.assertIn("a straight line", found.why)
        for got, want in zip(found.direction(), (0.8, 0.6, 0.0)):
            self.assertAlmostEqual(got, want, places=12)
        # the strict readings: no curve to use
        self.assertIsNone(edge_kind.curve(edge))
        self.assertEqual(edge_kind.curve_name(edge), "")
        self.assertFalse(edge_kind.is_line(edge))

    def test_an_unnamed_arc_is_a_circle_with_its_radius(self):
        found = edge_kind.describe(_Edge(_arc((2, 3, 4), 1.5, 0.2, 2.0), unnamed=True))
        self.assertEqual(found.kind, "circle")
        self.assertAlmostEqual(found.radius(), 1.5, places=9)

    def test_an_unnamed_helix_is_other(self):
        found = edge_kind.describe(_Edge(_helix, unnamed=True))
        self.assertEqual(found.kind, "other")
        self.assertIn("a curve", found.why)

    def test_read_by_parameter_when_it_cannot_be_discretized(self):
        edge = _Edge(_line((0, 0, 0), (0, 4, 0)), unnamed=True, no_discretize=True)
        self.assertEqual(edge_kind.kind(edge), "line")

    def test_an_unnamed_edge_with_no_length_is_degenerate(self):
        self.assertEqual(edge_kind.kind(_Edge(unnamed=True)), "degenerate")

    def test_nothing_readable_still_answers(self):
        class Broken:
            @property
            def Degenerated(self):
                raise RuntimeError("no")

            @property
            def Curve(self):
                raise TypeError("undefined curve type")

        self.assertEqual(edge_kind.kind(Broken()), "degenerate")
        self.assertIsNone(edge_kind.curve(Broken()))

    def test_the_selectors_types_are_the_helpers(self):
        self.assertEqual(selectors._EDGE_TYPES, edge_kind.KINDS)


def _body():
    """Edge1 a named line up z, Edge2 a pole, Edge3 an unnamed straight edge along x, Edge4 an
    unnamed arc of radius 2, Edge5 an unnamed helix, Edge6 a named circle of radius 2."""
    return _Shape(
        [
            _Edge(_line((0, 0, 0), (0, 0, 5)), curve=_curve("Line")),
            _Edge(degenerated=True),
            _Edge(_line((0, 1, 0), (7, 1, 0)), unnamed=True),
            _Edge(_arc((0, 0, 9), 2.0, 0.0, 1.0), unnamed=True),
            _Edge(_helix, unnamed=True),
            _Edge(
                _arc((0, 0, -3), 2.0, 0.0, 2 * math.pi),
                curve=_curve("Circle", Center=V(0, 0, -3), Axis=V(0, 0, 1), Radius=2.0),
            ),
        ]
    )


class Selectors(unittest.TestCase):
    def test_no_filter_stops_on_an_edge_without_a_curve_type(self):
        shape = _body()
        self.assertEqual(selectors.select(shape, {"type": "line"}), ["Edge1", "Edge3"])
        self.assertEqual(selectors.select(shape, {"parallel": [1, 0, 0]}), ["Edge3"])
        self.assertEqual(selectors.select(shape, {"parallel": [0, 0, -1]}), ["Edge1"])
        self.assertEqual(selectors.select(shape, {"type": "circle"}), ["Edge4", "Edge6"])
        self.assertEqual(selectors.select(shape, {"radius": 2}), ["Edge4", "Edge6"])
        self.assertEqual(selectors.select(shape, {"type": "other"}), ["Edge5"])
        self.assertEqual(
            selectors.select(shape, {"type": "circle", "at": {"axis": "z", "value": "max"}}),
            ["Edge4"],
        )

    def test_a_degenerated_edge_is_never_picked(self):
        shape = _body()
        self.assertNotIn("Edge2", selectors.select(shape, {"all": True}))
        self.assertEqual(selectors.select(shape, {"type": "degenerate"}), [])
        self.assertEqual([n for n, _why in selectors.left_out(shape)], ["Edge2"])

    def test_a_wrong_count_names_the_left_out_edges(self):
        with self.assertRaises(selectors.SelectionError) as caught:
            selectors.select(_body(), {"type": "line", "count": 3})
        self.assertIn("never picked: Edge2", str(caught.exception))

    def test_a_face_whose_surface_has_no_type(self):
        class Face:
            @property
            def Surface(self):
                raise TypeError("undefined surface type")

        self.assertEqual(selectors.face_type(Face()), "other")
        self.assertIsNone(selectors._radius(Face(), "cylinder"))


class Facts(unittest.TestCase):
    def test_facts_of_an_unnamed_line_and_a_pole(self):
        shape = _body()
        line = gf.edge_facts(shape.Edges[2])
        self.assertEqual(line["type"], "line")
        self.assertEqual(line["direction"], [1.0, 0.0, 0.0])
        self.assertAlmostEqual(line["length_mm"], 7.0, places=6)
        self.assertIn("cannot name", line["note"])
        arc = gf.edge_facts(shape.Edges[3])
        self.assertEqual((arc["type"], arc["radius_mm"]), ("circle", 2.0))
        pole = gf.edge_facts(shape.Edges[1])
        self.assertEqual(pole["type"], "degenerate")
        self.assertIn("no length", pole["note"])
        self.assertNotIn("note", gf.edge_facts(shape.Edges[0]))

    def test_refs_pick_what_the_selectors_pick(self):
        shape = _body()
        index = gf._Index(shape, "edges")
        self.assertIsNone(gf._unique(index, 1))  # (the pole: no ref)
        for i in (0, 2, 3, 5):
            spec = gf._unique(index, i)
            self.assertIsNotNone(spec, i)
            self.assertEqual(index.select(spec), [i], spec)
            self.assertEqual(selectors.select(shape, spec), ["Edge%d" % (i + 1)], spec)


if __name__ == "__main__":
    unittest.main()
