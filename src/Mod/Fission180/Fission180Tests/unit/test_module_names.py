# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every name one of Fission 180's files takes from another one is there.

Python finds a missing one only when the line runs, and most of the callers catch it and go on, so
nobody sees it: sketch_areas asked sketch_tools_ui for a class that was gone, and from then on
clicks of a circumscribed polygon also picked areas (found 2026-12-22, with a function that a merge
had moved away from under Save Copy As). Plain Python: the files are read, not run."""

import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PACKAGE = "fission180"
WANTED = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Name,
    ast.Import,
    ast.ImportFrom,
    ast.Attribute,
    ast.arg,
)


def read(root=ROOT, package=PACKAGE):
    """{module name: (the nodes of its syntax tree, True when it is a package)}"""
    found = {}
    for folder, _dirs, files in os.walk(os.path.join(root, package)):
        for name in files:
            if name.endswith(".py"):
                path = os.path.join(folder, name)
                module = os.path.relpath(path, root)[:-3].replace(os.sep, ".")
                inside = module.endswith(".__init__")
                with open(path, encoding="utf-8") as handle:
                    nodes = wanted(handle.read())
                found[module[:-9] if inside else module] = (nodes, inside)
    return found


def wanted(text):
    """The nodes of a file this test looks at."""
    return [node for node in ast.walk(ast.parse(text)) if isinstance(node, WANTED)]


def names_of(nodes):
    """The names a file makes anywhere (None: it makes them as they are asked for)."""
    names = set()
    for node in nodes:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == "*":
                    return None
                names.add((alias.asname or alias.name).split(".")[0])
    return None if "__getattr__" in names else names


def missing(modules):
    """["file:line takes module.name"] for each name that is not there."""
    have = {module: names_of(nodes) for module, (nodes, _inside) in modules.items()}

    def there(module, name):
        known = have[module]
        return (
            known is None
            or name in known
            or name.startswith("__")
            or "%s.%s" % (module, name) in modules
        )

    found = set()
    for module, (nodes, inside) in modules.items():
        aliases, own = {}, set()
        for node in nodes:
            if isinstance(node, ast.ImportFrom):
                base = module if inside else module.rpartition(".")[0]
                for _ in range(node.level - 1):
                    base = base.rpartition(".")[0]
                if not node.level:
                    base = node.module or ""
                elif node.module:
                    base = "%s.%s" % (base, node.module)
                if base not in modules:
                    continue
                for alias in node.names:
                    full = "%s.%s" % (base, alias.name)
                    if full in modules:
                        aliases.setdefault(alias.asname or alias.name, set()).add(full)
                    elif alias.name != "*" and not there(base, alias.name):
                        found.add("%s:%d takes %s" % (module, node.lineno, full))
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                own.add(node.id)
            elif isinstance(node, ast.arg):
                own.add(node.arg)
        for node in nodes:
            if not (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load)):
                continue
            taken = node.value.id if isinstance(node.value, ast.Name) else None
            if taken in aliases and taken not in own:
                if not any(there(full, node.attr) for full in aliases[taken]):
                    where = "/".join(sorted(aliases[taken]))
                    found.add("%s:%d takes %s.%s" % (module, node.lineno, where, node.attr))
    return sorted(found)


class ModuleNames(unittest.TestCase):
    def test_every_name_taken_from_another_file_is_there(self):
        self.assertEqual(missing(read()), [])

    def test_a_missing_name_is_found(self):
        def modules(text):
            return {
                "p": ([], True),
                "p.a": (wanted("def here():\n    pass\n"), False),
                "p.b": (wanted(text), False),
            }

        self.assertEqual(missing(modules("from . import a\na.here()\n")), [])
        self.assertEqual(missing(modules("from . import a\na.gone()\n")), ["p.b:2 takes p.a.gone"])
        self.assertEqual(missing(modules("from .a import gone\n")), ["p.b:1 takes p.a.gone"])


if __name__ == "__main__":
    unittest.main()
