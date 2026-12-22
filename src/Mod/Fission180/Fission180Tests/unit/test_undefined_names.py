# SPDX-License-Identifier: LGPL-2.1-or-later
"""No function uses a name its file does not have (a forgotten import is only met when the line
runs: add_to_sketch answered every call with "did not expect these arguments", 2026-12-22)."""

import builtins
import os
import symtable
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "fission180")
ALWAYS = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__path__", "__package__"}


def undefined(path):
    """[(line of the function, name)] of the globals used and never made in a Python file."""
    with open(path, encoding="utf-8") as handle:
        source = handle.read()
    if " import *" in source:
        return []
    top = symtable.symtable(source, path, "exec")
    made = {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported()}
    tables, used = [top], []
    while tables:
        table = tables.pop()
        for child in table.get_children():
            tables.append(child)
            made.add(child.get_name() if table is top else "")
        for symbol in table.get_symbols():
            if symbol.is_declared_global() and symbol.is_assigned():
                made.add(symbol.get_name())
            if symbol.is_global() and symbol.is_referenced():
                used.append((table.get_lineno(), symbol.get_name()))
            elif table is top and symbol.is_referenced():
                used.append((0, symbol.get_name()))
    return sorted({row for row in used if row[1] not in made | ALWAYS})


class UndefinedNames(unittest.TestCase):
    def test_every_file(self):
        for folder, _folders, files in os.walk(PACKAGE):
            for name in files:
                if name.endswith(".py"):
                    path = os.path.join(folder, name)
                    with self.subTest(os.path.relpath(path, PACKAGE)):
                        self.assertEqual(undefined(path), [])


if __name__ == "__main__":
    unittest.main()
