# SPDX-License-Identifier: LGPL-2.1-or-later
"""No function of ours is written twice under one name in a class or a file: Python silently takes the later one, and who calls the first
gets the other (2026-12-24: a new helper of the strength check took the name of an old one, and every check stopped)."""

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAMED = re.compile(r"^([ \t]*)(?:async def|def|class)[ \t]+(\w+)", re.M)  # (how far in, the name)
DEFINES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _names(nodes):
    return {n.id for node in nodes for n in ast.walk(node) if isinstance(n, ast.Name)}


def twice(tree):
    """[(name, the first line, the second line)]. An earlier one that was used before the later came is meant so (a property's setter,
    `before = validate` and then a validate that calls it)."""
    out = []
    for block in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
        seen = {}
        for node in block.body:
            defines = isinstance(node, DEFINES)
            for name in _names(node.decorator_list if defines else [node]):
                seen.pop(name, None)
            if defines:
                if node.name in seen:
                    out.append((node.name, seen[node.name], node.lineno))
                seen[node.name] = node.lineno
    return out


class DefinedOnce(unittest.TestCase):
    def test_no_function_is_written_twice(self):
        found = []
        for folder in ("fission180", "Fission180Tests"):
            for path in sorted((ROOT / folder).rglob("*.py")):
                text = path.read_text(encoding="utf-8")
                names = NAMED.findall(text)
                if len(names) != len(set(names)):  # (to read all files for good takes 20 s)
                    found += ["%s: %s in lines %d and %d" % ((path.relative_to(ROOT),) + row) for row in twice(ast.parse(text))]
        self.assertEqual(found, [], "give one of them another name")

    def test_it_finds_them(self):
        def names(text):
            return [row[0] for row in twice(ast.parse(text))]

        self.assertEqual(names("class A:\n def f(self): pass\n x = 1\n def f(self, a): pass\n"), ["f"])
        self.assertEqual(names("def f(): pass\ndef f(): pass\n"), ["f"])
        self.assertEqual(names("class A:\n @property\n def f(self): pass\n @f.setter\n def f(self, a): pass\n"), [])
        self.assertEqual(names("def f(): pass\nold = f\ndef f(): old()\n"), [])
        self.assertEqual(names("class A:\n def f(self): pass\nclass B:\n def f(self): pass\n"), [])
