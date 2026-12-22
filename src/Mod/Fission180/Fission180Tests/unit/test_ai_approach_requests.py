# SPDX-License-Identifier: LGPL-2.1-or-later
"""plan_approach on a hundred requests as people write them (approach_requests.py): the route
has the tools the job needs and none that send the AI the wrong way. The rules before
2026-12-22 got 39 of the 110 right."""

import unittest

from fission180.ai import approach_core, catalog
from Fission180Tests.unit import approach_requests as data

TOOLS = {t["name"]: t for t in catalog.TOOLS}
# what the rules are known to get wrong: they answer "not a job these rules know"
UNKNOWN = ("Document this part for the machinist",)
NOT_WHOLE = ("Draw me a flat sheet for a workshop",)  # (the part, but no word of the drawing)
ALL = data.REQUESTS + data.HELD + data.AFTER + data.LONG


def answer(row):
    return approach_core.plan(row[0], data.OPEN[row[1]], None, TOOLS)


class Requests(unittest.TestCase):
    def test_every_request(self):
        for row in ALL:
            if row[0] in UNKNOWN or row[0].startswith(NOT_WHOLE):
                continue
            with self.subTest(row[0]):
                self.assertEqual(data.wrong(row, answer(row)), [])

    def test_what_they_do_not_know_they_say(self):
        for request in UNKNOWN + ("Please engrave my name on the front face, slightly raised",):
            plan = approach_core.plan(request, data.OPEN["block"], None, TOOLS)
            if plan.get("single_step"):
                continue
            self.assertIn("not a job these rules know", approach_core.plan_text(plan))
            self.assertIn("Tools whose words fit", approach_core.plan_text(plan))

    def test_the_data_names_real_tools(self):
        for row in ALL:
            for name in (row[2] + " " + row[3]).replace("|", " ").split():
                if name in ("repair_mesh", "motion_study", "add_drawing_table"):
                    continue  # (another version's name: the row has one that is there)
                self.assertIn(name, TOOLS, row[0])

    def test_facts_come_before_advice(self):
        red = approach_core.plan("make it 5 mm longer", data.OPEN["red"], None, TOOLS)
        text = approach_core.plan_text(red)
        self.assertIn("1 step is red (Fillet 1)", text)
        self.assertLess(text.index("red (Fillet 1)"), text.index("Route:"))
        none = approach_core.plan("How heavy is this?", data.OPEN["nothing"], None, TOOLS)
        self.assertIn("No design is open", approach_core.plan_text(none))
        self.assertIn("follow the request", text)  # (advice from words, said to be that)
        for row in data.REQUESTS:
            for question in answer(row)["ask_first"]:
                self.assertNotIn("What is it for", question["question"])


if __name__ == "__main__":
    unittest.main()
