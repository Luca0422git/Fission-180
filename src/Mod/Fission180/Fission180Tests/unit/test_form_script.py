# SPDX-License-Identifier: LGPL-2.1-or-later
"""The edits an AI sends for a form: picks by place, exact places, refusals in plain words."""

import json
import os
import re
import unittest

import numpy as np

from fission180 import form_cage as fc, form_create as create, form_script as script
from fission180 import form_symmetry as symmetry

BOX = {"do": "box", "length": 60, "width": 40, "height": 20}
EMPTY = fc.Cage([], [])
RECIPES = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "ai", "recipes")


def made(*edits, start=EMPTY):
    cage, said = script.run(start, edits)
    return cage, said


class Picks(unittest.TestCase):
    def setUp(self):
        self.cage = made(BOX)[0]

    def pick(self, **pick):
        return script.resolve(self.cage, pick)

    def test_by_place_and_rule(self):
        places = script.Places(self.cage)
        top = self.pick(points=[[0, 0, 20]])["points"]
        self.assertLess(abs(places.points[top[0]] - (0, 0, 20)).max(), 1e-9)
        up = self.pick(faces={"facing": [0, 0, 1], "within": 40})["faces"]
        self.assertEqual(len(up), 4)
        self.assertEqual(
            self.pick(faces={"box": [-40, -30, 10, 40, 30, 21], "facing": [0, 0, 1], "within": 40})[
                "faces"
            ],
            up,
        )
        self.assertEqual(len(self.pick(faces="all")["faces"]), 24)
        self.assertEqual(self.pick(faces=[3, 5])["faces"], [3, 5])
        self.assertEqual(
            len(self.pick(edges={"around": {"facing": [0, 0, 1], "within": 40}})["edges"]), 8
        )
        self.assertEqual(len(self.pick(edges={"loop": [15, 0, 20]})["edges"]), 8)
        self.assertEqual(len(self.pick(bodies="all")["bodies"]), 1)
        near = self.pick(points={"near": [0, 0, 20], "count": 3})["points"]
        self.assertEqual((near[0], len(near)), (top[0], 3))

    def test_an_edge_anywhere_along_it(self):
        """A long edge is found from near its end, where the middle of a short one is nearer."""
        cage = made(
            {"do": "plane", "length": 100, "width": 10, "length_faces": 1, "width_faces": 4}
        )[0]
        e = script.resolve(cage, {"edges": [[45, 5, 0]]})["edges"][0]
        self.assertTrue((cage.points[list(e)][:, 1] == 5).all())

    def test_beside_a_t_point(self):
        """A tilted sheet stays flat, however its lines end: every place lies on it."""
        cage = made(
            {"do": "plane", "length": 30, "width": 20, "length_faces": 3, "width_faces": 3}
        )[0]
        cage, _ = made({"do": "subdivide", "pick": {"faces": [[0, 0, 0]]}}, start=cage)
        self.assertEqual(cage.problems(), [])
        cage.points[:, 2] = cage.points[:, 0] / 2
        places = script.Places(cage)
        for kind in ("points", "edges", "faces"):
            rows = places.of(kind)
            self.assertLess(abs(rows[:, 2] - rows[:, 0] / 2).max(), 1e-9, kind)
            self.assertGreater(places.ways[kind][:, 2].min(), 0.89)  # (1 / sqrt(1.25))
        self.assertGreater(len(cage.tees), 0)
        cage, _ = made({"do": "reach", "through": [[[0, 0, 0], [0, 0, 3]]]}, start=cage)
        self.assertLess(np.linalg.norm(script.Places(cage).points - (0, 0, 3), axis=1).min(), 1e-6)

    def test_an_open_rim(self):
        cage = made({"do": "cylinder", "diameter": 20, "height": 30})[0]
        rim = script.resolve(cage, {"edges": {"rim": [10, 0, 30]}})["edges"]
        self.assertEqual(len(rim), 8)
        self.assertTrue((cage.points[sorted({i for e in rim for i in e})][:, 2] == 30).all())

    def test_refusals(self):
        for pick, words in (
            ({"faces": [[500, 0, 0]]}, "nothing of the form is near"),
            ({"faces": {"near": [0, 0, 0], "color": 1}}, "takes box, facing"),
            ({"faces": {"facing": [0, 0, 1], "count": 9}}, "are there, not 9"),
            ({"edges": {"rim": [0, 0, 0]}}, "no open rim"),
            ({"lines": [[0, 0, 0]]}, "object of faces"),
            ({"faces": [99]}, "no number of the form"),
            ("last", "nothing is picked"),
        ):
            with self.assertRaisesRegex(fc.FormError, words):
                script.resolve(self.cage, pick)


class Edits(unittest.TestCase):
    def test_move_by_out_to(self):
        cage, said = made(BOX, {"do": "move", "pick": {"points": [[30, 0, 10]]}, "by": [9, 0, 0]})
        # the surface goes 16/36 of the way there, where four faces meet: 30 + 4
        self.assertAlmostEqual(create.size_of(cage)[1][0], 34, places=6)
        self.assertIn("picked now: the point at (34, 0, 10)", said[1])
        same = made(BOX, {"do": "move", "pick": {"points": [[30, 0, 10]]}, "out": 9})[0]
        self.assertLess(abs(same.points - cage.points).max(), 1e-9)
        sheet = {"do": "plane", "length": 20, "width": 20}
        cage = made(sheet, {"do": "move", "pick": {"bodies": "all"}, "to": {"z": 7}, "scale": 2})[0]
        self.assertEqual(
            [create.size_of(cage)[k].round(6).tolist() for k in (0, 1)],
            [[-20, -20, 7], [20, 20, 7]],
        )

    def test_reach_is_exact_on_every_side(self):
        cage, _ = made(dict(BOX, symmetry="mirror"), {"do": "reach", "through": [
            [[30, 0, 10], [37, 2, 11]], [[0, 0, 20], [3, 0, 24]]]})  # fmt: skip
        symmetry.check(cage)
        places = script.Places(cage).points
        for want in ((37, 2, 11), (-37, 2, 11), (0, 0, 24)):  # (on the mirror it stays on it)
            self.assertLess(np.linalg.norm(places - want, axis=1).min(), 1e-6)

    def test_pull_out_and_go_on(self):
        cage, _ = made(BOX, {"do": "pull_out", "pick": {"faces": [[27, 9, 10]]}, "out": 10},
                       {"do": "pull_out", "pick": "last", "by": [0, 0, 15], "turn": [0, -90, 0]})  # fmt: skip
        self.assertEqual((cage.problems(), len(cage.faces), cage.is_closed()), ([], 32, True))

    def test_all_or_none_and_named(self):
        start = made(BOX)[0]
        text = start.to_text()
        with self.assertRaisesRegex(fc.FormError, r"^Edit 2 \(boxes\): There is no edit"):
            made({"do": "crease", "edges": "all"}, {"do": "boxes"}, start=start)
        self.assertEqual(start.to_text(), text)
        for edit, words in (
            ({"do": "move", "pick": {"faces": "all"}}, "needs by, out"),
            ({"do": "move", "by": [1, 2, 3]}, "needs a pick"),
            ({"do": "move", "pick": {"faces": "all"}, "by": [1, 2]}, r"by is \[x, y, z\]"),
            ({"do": "move", "pick": {"faces": "all"}, "out": 1, "up": 2}, "move takes"),
            ({"do": "bridge", "side_one": {"faces": [[27, 9, 10]]}}, "bridge"),
            ({"do": "extrude", "curves": "Sketch1"}, "names no curves here"),
            ({"do": "reach", "through": [[0, 0, 20]]}, "each is"),
            ("box", '"do"'),
        ):
            with self.subTest(edit=edit), self.assertRaisesRegex(fc.FormError, words):
                made(edit, start=start)

    def test_every_tool_tells_its_rows(self):
        there = script.names()
        for name in (
            "box",
            "bridge",
            "fill_hole",
            "thicken",
            "mirror_internal",
            "convert",
            "insert_edge",
        ):
            self.assertIn(name, there)
        self.assertIn("length_faces (count; 2)", script.told(script.ft.TOOLS[there["box"]]))

    def test_the_recipe(self):
        """The shapes of docs/ai/recipes/form-*.md: sound cages of the sizes they say."""
        blocks = []
        for name in ("form-shapes.md", "form-objects.md"):
            with open(os.path.join(RECIPES, name), encoding="utf-8") as handle:
                blocks += re.findall(r"```json fission180-calls\n(.*?)```", handle.read(), re.S)
        sizes = {"Mouse": ([110, 62, 40], [115, 62, 38]), "Knob": ([40, 40, 17.81],), "Bottle": None,
                 "Chair shell": None, "Knife handle": ([110, 22, 32.7],), "Saddle": None, "Pebble": None}  # fmt: skip
        seen = set()
        for block in blocks:
            for one in json.loads(block):
                if one["tool"] == "create_form":
                    name = one["args"]["name"]
                    seen.add(name)
                    cage, _ = made(*one["args"]["edits"])
                    facts = script.facts(cage)
                    self.assertEqual((cage.problems(), facts["closed"]), ([], True), name)
                    if sizes[name]:
                        self.assertIn(facts["size"], sizes[name])
        self.assertEqual(seen, set(sizes))


if __name__ == "__main__":
    unittest.main()
