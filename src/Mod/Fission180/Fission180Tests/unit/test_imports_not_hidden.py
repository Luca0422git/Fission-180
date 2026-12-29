# SPDX-License-Identifier: LGPL-2.1-or-later
"""No function or class of a Fission 180 module has the name of a module it imports at its top:
the import would be hidden, and `name.something` fails only when that line runs (the reason of a
flat pattern in error, 2026-12-28)."""

import ast
import os
import unittest

MODULES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fission180"
)


def hidden(source):
    """Names a module imports at its top and then gives to a function or class of its own."""
    imported, found = set(), []
    for node in ast.parse(source).body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imported |= {(a.asname or a.name).split(".")[0] for a in node.names}
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in imported:
            found.append("%s (line %d)" % (node.name, node.lineno))
    return found


class ImportsNotHidden(unittest.TestCase):
    def test_a_hidden_one_is_found(self):
        self.assertEqual(hidden("from . import a, b\ndef a(): pass\n"), ["a (line 2)"])
        self.assertEqual(hidden("from . import a as c\ndef a(): pass\n"), [])

    def test_no_module_hides_its_import(self):
        bad = {}
        for folder, _dirs, files in os.walk(MODULES):
            for name in files:
                if name.endswith(".py"):
                    path = os.path.join(folder, name)
                    with open(path, encoding="utf-8") as f:
                        found = hidden(f.read())
                    if found:
                        bad[os.path.relpath(path, MODULES)] = found
        self.assertEqual(bad, {})


if __name__ == "__main__":
    unittest.main()
