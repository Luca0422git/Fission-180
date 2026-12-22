# SPDX-License-Identifier: LGPL-2.1-or-later
"""form_tools (the registry) and form_visit (one visit's bodies). Runs without FreeCAD."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import form_cage as fc  # noqa: E402
from fission180 import form_tools as ft  # noqa: E402
from fission180 import form_visit as fv  # noqa: E402


class Registry(unittest.TestCase):
    def test_crease_and_back(self):
        cage = fc.box(20, 20, 20)
        e = next(iter(cage.edges()))
        new, after = ft.TOOLS["Crease"](cage, {"edges": [e[::-1]]})
        self.assertEqual((new.creases, cage.creases, new.problems()), ({e}, set(), []))
        self.assertEqual(after["edges"], [e[::-1]])
        back, _ = ft.TOOLS["UnCrease"](new, {"edges": [e]})
        self.assertEqual(back.creases, set())
        with self.assertRaises(fc.FormError):
            ft.TOOLS["UnCrease"](back, {"edges": [e]})

    def test_what_is_missing_is_said(self):
        with self.assertRaisesRegex(fc.FormError, "Crease: select edges first"):
            ft.TOOLS["Crease"](fc.box(1, 1, 1), {})
        with self.assertRaisesRegex(fc.FormError, "no setting called size"):
            ft.TOOLS["Crease"](fc.box(1, 1, 1), {"edges": [(0, 1)]}, {"size": 3})

    def test_boxes_and_values_reach_the_tool(self):
        got = {}

        def run(cage, picks, values, context):
            got.update(picks=picks, values=values)
            return cage

        tool = ft.Tool("Two", [ft.Need("edges", name="side one"), ft.Need("edges", name="side two")],
                       [ft.number("far", "Distance", 2, low=0), ft.count("n", "Faces", 3),
                        ft.choice("how", "Type", ("A", "B")),
                        ft.number("b", "Only for B", 1, shown=lambda v: v["how"] == "B")], run)  # fmt: skip
        tool(fc.box(1, 1, 1), {"side one": {"edges": [(0, 1)]}, "side two": {"edges": [(2, 3)]}},
             {"far": "4.5"})  # fmt: skip
        self.assertEqual(got["picks"]["edges"], [(0, 1), (2, 3)])
        self.assertEqual(got["picks"]["side two"]["edges"], [(2, 3)])
        self.assertEqual(got["values"], {"far": 4.5, "n": 3, "how": "A", "b": 1.0})
        boxes = {"side one": {"edges": [(0, 1)]}, "side two": {"edges": [(2, 3)]}}
        for wrong in ({"far": -1}, {"n": 2.5}, {"how": "C"}, {"far": "x"}, {"far": float("nan")}):
            with self.assertRaises(fc.FormError):
                tool(fc.box(1, 1, 1), boxes, wrong)

    def test_entries(self):
        keys = [e[0] for e in ft.ENTRIES]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(sorted(set(ft.load()) - set(keys)), [], "tools without a ribbon entry")


class Bodies(unittest.TestCase):
    def test_join_and_part(self):
        a, b = fc.box(10, 10, 10), fc.box(4, 4, 4, centre=(20, 0, 0))
        a.creases, b.creases = {next(iter(a.edges()))}, {next(iter(b.edges()))}
        both = ft.join(a, b)
        self.assertEqual((both.problems(), len(both.bodies()), len(both.creases)), ([], 2, 2))
        alone, new = ft.part(both, both.bodies()[1])
        self.assertEqual((alone.to_text(), len(new)), (b.to_text(), len(b.points)))

    def test_a_body_keeps_its_name(self):
        a, b = fc.box(10, 10, 10), fc.box(4, 4, 4, centre=(20, 0, 0))
        visit = fv.Visit.of([("Mouse", "Form", a), ("Wheel", "Form001", b)])
        visit.bodies[1].shown = False
        self.assertEqual(visit.hidden_faces(), set(range(24, 48)))
        # the first body goes, a new one comes in front of the second
        new = visit.with_cage(ft.join(fc.box(1, 1, 1, (1, 1, 1), (0, 50, 0)), b))
        self.assertEqual([(x.name, x.step, x.shown, x.faces[0]) for x in new.bodies],
                         [("Wheel", "Form001", False, 6), ("Body1", "", True, 0)])  # fmt: skip
        again = fv.Visit.from_text(new.to_text())
        self.assertEqual(again.to_text(), new.to_text())
        self.assertEqual([len(c.faces) for _b, c in again.parts()], [24, 6])

    def test_a_drag_of_everything_keeps_the_names(self):
        visit = fv.Visit.of([("Mouse", "Form", fc.box(10, 10, 10))])
        cage = visit.cage.copy(visit.cage.points + 3.0)
        self.assertEqual([b.name for b in visit.with_cage(cage).bodies], ["Mouse"])


if __name__ == "__main__":
    unittest.main()
