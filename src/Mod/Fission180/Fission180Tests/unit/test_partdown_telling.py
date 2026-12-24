# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is said about a Partdown design before and after it comes in (fission180.partdown.telling)."""

import os
import unittest

from fission180.partdown import files, merge, plan, telling

STAND = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "partdown", "pen_stand")
PEG = 'partdown 2\npart "Peg" {\n  sketch s on xy { a = circle(d: 6) }\n  body = extrude(s, 10)\n%s}\n'


def made(texts):
    source = files.read(texts)
    return source, plan.make(source)


def report(result, **more):
    """An import's answer, as design.bring_in gives it, of a plan that was built to its end."""
    parts = [
        {"id": p["id"], "title": p["title"], "role": p["role"], "steps": 2, "of": 2, "finished": True}
        for p in result["parts"]
    ]
    out = {"title": result["title"], "main": result["main"], "parts": parts, "components": 0, "joints": 0}
    out.update(parameters=[], findings=list(result["findings"]), failed=[], checked=[], ok=True)
    out.update(more)
    return out


class Before(unittest.TestCase):
    def test_the_pen_stand_in_numbers(self):
        _source, result = made(STAND)
        found = telling.facts(result)
        self.assertEqual(found["title"], result["title"])
        self.assertEqual(found["standing"], len(result["assemblies"][-1]["uses"]))
        self.assertEqual(found["joints"], len(result["assemblies"][-1]["joints"]))
        self.assertTrue(telling.sentence(result).startswith(result["title"] + ": "))

    def test_a_part_alone_with_nothing_to_say(self):
        source, result = made({"peg.part": PEG % ""})
        self.assertEqual(telling.sentence(result), "Peg: 1 part, 2 steps")
        self.assertEqual((telling.before(result), telling.why_nothing(result)), ([], ""))

    def test_copies_are_counted(self):
        text = 'partdown 2\nassembly "Row" {\n  use a = part("peg.part")\n  use b = part("peg.part")\n}\n'
        _source, result = made({"row.asm": text, "peg.part": PEG % ""})
        self.assertEqual(telling.sentence(result), "Row: 1 part (2 pieces with every copy), 2 steps")

    def test_what_stops_a_part_stands_above_what_is_only_worth_telling(self):
        more = "  soft = frobnicate(body)\n  check mass < 20 g\n"
        source, result = made({"peg.part": PEG % more, "notes.part": "Buy screws."})
        (stops, lines), (_notes, told) = telling.before(result)
        self.assertIn("unfinished", stops)
        self.assertNotIn("STEP", stops)
        self.assertIn("STEP", telling.before(result, [{"name": "peg.step", "path": "peg.step"}])[0][0])
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("peg.part, line 5: "), lines[0])
        self.assertTrue(lines[0].endswith("soft = frobnicate(body)"), lines[0])
        self.assertEqual(sorted(t.split(",")[0].split(":")[0] for t in told), ["notes.part", "peg.part"])

    def test_the_numbers_of_a_mesh_are_not_worth_a_word(self):
        source, result = made({"peg.part": PEG % "", "peg.mesh.txt": "1 2 3"})
        self.assertEqual(len(source["left_out"]), 1)
        self.assertEqual(telling.before(result), [])

    def test_a_part_with_other_values_does_not_say_the_same_again(self):
        peg = (PEG % "  soft = frobnicate(body)\n").replace("  sketch", "  param d: length = 6\n  sketch", 1)
        row = 'partdown 2\nassembly "Row" {\n  use a = part("peg.part")\n  use b = part("peg.part", d: 7)\n}\n'
        _source, result = made({"row.asm": row, "peg.part": peg})
        self.assertEqual(len(result["parts"]), 2)
        self.assertEqual(len(telling.cannot(result["findings"])), 1)

    def test_why_nothing_can_be_built(self):
        _source, result = made({"peg.part": (PEG % "").replace("partdown 2", "partdown 3")})
        self.assertIn("peg.part", telling.why_nothing(result))
        self.assertIn("3", telling.why_nothing(result))
        _source, result = made({"peg.part": 'partdown 2\npart "Peg" {\n}\n'})
        self.assertIn("nothing to build", telling.why_nothing(result))


class After(unittest.TestCase):
    def setUp(self):
        _source, self.result = made({"peg.part": PEG % "  check mass < 20 g\n"})

    def test_what_was_said_before_is_not_said_again(self):
        self.assertEqual(telling.after(self.result, report(self.result)), [])

    def test_what_fission_could_not_build(self):
        fresh = {"file": "peg.part", "line": 4, "text": "body = extrude(s, 10)", "reason": "Too thin.", "level": "stop"}
        got = report(self.result, failed=["Body"], findings=self.result["findings"] + [fresh])
        got["parts"][0].update(steps=1, finished=False)
        got["checked"] = [{"use": "peg", "ok": False, "say": "Peg: volume +3 %"}, {"use": "b", "ok": True, "say": "b"}]
        found = dict(telling.after(self.result, got))
        self.assertEqual(found["Steps that failed"], ["Body"])
        self.assertEqual(found["Unfinished parts"], ["Peg: 1 of 2 steps"])
        self.assertEqual(found["Not the size that was expected"], ["Peg: volume +3 %"])
        self.assertIn("peg.part, line 4: Too thin.", found["Fission could not build these lines"][0])

    def test_done(self):
        got = report(self.result, components=1, joints=2, parameters=["d"])
        self.assertEqual(telling.done(got), "Peg: 1 part, 1 component in place, 2 joints, 1 parameter")


class Update(unittest.TestCase):
    """What an update would do, and what it left."""

    def setUp(self):
        old = files.read(STAND)["files"]
        new = dict(old)
        for was, is_ in (("thick: length = 12", "thick: length = 14"), ("sides), 0.6", "sides), 0.7"),
                         ("= 60 in 40..100", "= 70 in 40..100")):  # fmt: skip
            self.assertIn(was, new["base.part"])
            new["base.part"] = new["base.part"].replace(was, is_)
        self.result = plan.make(new)
        now = {"base.part#thick": {"values": {"value": 13}}, "base.part#deep": {"values": {"value": 41}}}
        self.found = {"changes": merge.compare(plan.make(old), self.result, now), "result": self.result}

    def by_kind(self):
        return {kind: rows for kind, _head, rows in telling.changes(self.found)}

    def test_in_sections_with_the_question_first(self):
        kinds = self.by_kind()
        self.assertEqual(list(kinds), ["conflict", "set", "keep"])
        self.assertEqual([telling.ident(c) for c in kinds["conflict"]], ["base.part#thick value"])
        self.assertEqual({c["key"] for c in kinds["set"]}, {"base.part#wide", "base.part#soft_foot"})
        self.assertEqual([c["key"] for c in kinds["keep"]], ["base.part#deep"])
        said = telling.update_sentence(self.found)
        self.assertEqual(said, "%s: 2 changes, 1 thing changed on both sides" % self.result["title"])
        self.assertEqual(telling.nothing(self.found), "")

    def test_nothing_to_do(self):
        self.assertIn("this design is what the files say", telling.nothing(dict(self.found, changes=[])))
        self.assertIn("(1 change)", telling.nothing(dict(self.found, changes=self.by_kind()["keep"])))

    def test_what_an_update_left(self):
        rows = [dict(c, done=True, why="") for c in self.found["changes"]]
        got = {"title": "Pen stand", "changes": rows, "failed": [], "findings": [], "ok": True, "again": []}
        self.assertEqual(telling.after_update(got), [])
        self.assertEqual(telling.updated(got), "Pen stand: 3 changes brought in")
        for row in rows:
            if row["do"] == "conflict":
                row["done"] = None
            elif row["key"].endswith("soft_foot"):
                row.update(done=False, why="the edge is too short.")
        one = {"file": "base.part", "line": 9, "level": "part", "reason": "Too thin.", "text": ""}
        got.update(failed=["Soft foot"], findings=[one])
        left = dict(telling.after_update(got))
        self.assertIn("The edge is too short.", left["Not brought in"][0])
        self.assertEqual(len(left["Changed on both sides, and left as you made it"]), 1)
        self.assertEqual(left["Steps that failed"], ["Soft foot"])
        self.assertIn("base.part, line 9: Too thin.", left["Fission could not build these lines"][0])
        self.assertNotIn("Fission could not build these lines", dict(telling.after_update(got, [one])))
        self.assertEqual(telling.updated(got), "Pen stand: 1 change brought in")

    def test_a_long_list(self):
        self.assertEqual(telling.listed(["a"]), "a")
        self.assertEqual(telling.listed("abc"), "a, b and c")
        self.assertEqual(telling.listed("abcdefghi"), "a, b, c, d, e, f and 3 more")


if __name__ == "__main__":
    unittest.main()
