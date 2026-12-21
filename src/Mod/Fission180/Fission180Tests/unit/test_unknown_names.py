# SPDX-License-Identifier: LGPL-2.1-or-later
"""No function uses a name its module does not have (a merge that left out an import or took
away a function still called: 2026-12-21, a surface fillet too big for its faces ended in
"name 'warn' is not defined" instead of its reason). No FreeCAD, no Qt: Python's own symbol
tables of every file."""

import builtins
import os
import symtable
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE = os.path.dirname(os.path.dirname(HERE))
KNOWN = set(dir(builtins)) | {"__file__", "__name__", "__package__", "__doc__", "__path__"}
KNOWN |= {"__spec__", "__loader__", "__builtins__", "__class__", "__annotations__"}
# FreeCAD runs these two with its own names in them
RUN_BY_FREECAD = {"Init.py", "InitGui.py"}
GIVEN = {"FreeCAD", "FreeCADGui", "App", "Gui", "Workbench", "Log", "Msg", "Err", "Wrn"}


def _scopes(table):
    yield table
    for child in table.get_children():
        yield from _scopes(child)


def unknown(source, name, given=()):
    """["name (in function, line n)"] of the names used in `source` that nothing defines."""
    top = symtable.symtable(source, name, "exec")
    if "import *" in source:
        return []
    have = KNOWN | set(given)
    for scope in _scopes(top):  # (and "global x" set inside a function)
        for symbol in scope.get_symbols():
            if scope is top or symbol.is_declared_global():
                if symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace():
                    have.add(symbol.get_name())
    found = []
    for scope in _scopes(top):
        for symbol in scope.get_symbols():
            word = symbol.get_name()
            # (its own: asked first, since Python's table takes a function that is called
            # "top" for the module itself, and calls everything in it global)
            own = symbol.is_assigned() or symbol.is_imported() or symbol.is_parameter()
            if symbol.is_free() or (own and not symbol.is_declared_global()):
                continue
            if symbol.is_referenced() and symbol.is_global() and word not in have:
                found.append("%s (in %s, line %d)" % (word, scope.get_name(), scope.get_lineno()))
    return found


class UnknownNames(unittest.TestCase):
    def test_every_module(self):
        bad = []
        for folder, _dirs, files in os.walk(MODULE):
            for file in files:
                if not file.endswith(".py"):
                    continue
                path = os.path.join(folder, file)
                with open(path, encoding="utf-8") as handle:
                    source = handle.read()
                given = GIVEN if file in RUN_BY_FREECAD else ()
                short = os.path.relpath(path, MODULE)
                bad += ["%s: %s" % (short, each) for each in unknown(source, path, given)]
        self.assertEqual(bad, [])

    def test_the_check_itself(self):
        source = "import os\n\ndef f(a):\n    return a + os.sep + warn(b)\n"
        self.assertEqual(
            unknown(source, "x.py"), ["warn (in f, line 3)", "b (in f, line 3)"]
        )
        fine = "def f():\n    global x\n    x = 1\n\ndef top(a):\n    b = a\n    return x + b\n"
        self.assertEqual(unknown(fine, "x.py"), [])
        self.assertEqual(unknown("def top():\n    return y\n", "x.py"), ["y (in top, line 1)"])


if __name__ == "__main__":
    unittest.main()
