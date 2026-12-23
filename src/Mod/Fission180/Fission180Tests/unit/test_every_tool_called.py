# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every AI tool has a call in the headless run (headless/runner.py says "MISSING" after 1,200 calls;
this says it at once, without FreeCAD): its name stands as "tool": "..." in runner.py or in one of
the files whose calls runner.py runs."""

import re
import unittest
from pathlib import Path

HEADLESS = Path(__file__).resolve().parents[1] / "headless"


class EveryToolCalled(unittest.TestCase):
    def test_every_tool_of_the_catalogue_has_a_call(self):
        from fission180.ai import catalog

        runner = (HEADLESS / "runner.py").read_text(encoding="utf-8")
        files = {"runner"}
        for names in re.findall(r"from Fission180Tests\.headless import ([\w, ]+)", runner):
            files.update(name.strip() for name in names.split(","))
        called = set()
        for name in sorted(files):
            path = HEADLESS / (name + ".py")
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                called.update(re.findall(r'"tool":\s*"(\w+)"', text))
                called.update(re.findall(r'\bcall\(\s*"(\w+)"', text))
        missing = sorted(set(tool["name"] for tool in catalog.TOOLS) - called)
        self.assertEqual(missing, [], "add calls for them (as headless/form_calls.py does)")
