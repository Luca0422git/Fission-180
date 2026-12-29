# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document observer names the properties it looks at (slotChangedObjectProperties, core patch 58):
FreeCAD does not call it for the others. So what it names has to be all its code asks for, and for any
other property the code has to do nothing. Read from the sources, each slot run alone with stand-ins."""

import ast
import builtins
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = os.path.join(os.path.dirname(os.path.dirname(HERE)), "fission180")
SLOTS = ("slotChangedObject", "slotBeforeChangeObject")


class _Anything:
    """Stands in for whatever a slot uses, and notes when something is done with it."""

    done = []

    def __getattr__(self, name):
        return _Anything()

    def __getitem__(self, key):
        return _Anything()

    def __contains__(self, key):
        return False

    def __call__(self, *args, **kwargs):
        _Anything.done.append("a call")
        return _Anything()

    def __setitem__(self, key, value):
        _Anything.done.append("something kept")


def _constants(tree):
    """{name: value} of a module's plain names for texts and tuples of texts."""
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            try:
                found[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return found


def _texts(node, names):
    """The texts an expression stands for; a name of another module (appearance.PROP) as it is written."""
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return set().union(*(_texts(one, names) for one in node.elts))
    if isinstance(node, ast.Constant):
        return {node.value}
    if isinstance(node, ast.Name) and node.id in names:
        value = names[node.id]
        return {value} if isinstance(value, str) else set(value)
    return {ast.unparse(node)}


def _asked(function, names):
    found = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "prop":
            for one in node.comparators:
                found |= _texts(one, names)
    return found


def _watchers():
    for folder, _dirs, files in os.walk(SOURCES):
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as src:
                text = src.read()
            if "ObjectProperties = " not in text:
                continue
            tree = ast.parse(text)
            for cls in (one for one in ast.walk(tree) if isinstance(one, ast.ClassDef)):
                slots = {one.name: one for one in cls.body if isinstance(one, ast.FunctionDef)}
                for one in cls.body:
                    if not (isinstance(one, ast.Assign) and isinstance(one.targets[0], ast.Name)):
                        continue
                    slot = one.targets[0].id.removesuffix("Properties")
                    if slot in SLOTS:
                        yield "%s %s" % (name, cls.name), one.value, slots.get(slot), _constants(tree)


class WatchedProperties(unittest.TestCase):
    def test_named_is_what_is_asked_for(self):
        count = 0
        for where, named, slot, names in _watchers():
            with self.subTest(where):
                self.assertIsNotNone(slot, "names properties, but has no such slot")
                self.assertEqual(_texts(named, names), _asked(slot, names))
                self.assertNotIsInstance(named, ast.Constant, "one text is read as its letters")
                count += 1
        self.assertGreater(count, 30)

    def test_nothing_is_done_for_another(self):
        for where, named, slot, names in _watchers():
            with self.subTest(where):
                code = compile(ast.Module([slot], []), where, "exec")
                used = {one.id for one in ast.walk(slot) if isinstance(one, ast.Name)}
                scope = {n: _Anything() for n in used if not hasattr(builtins, n)}
                scope.update((n, names[n]) for n in used if n in names)
                exec(code, scope)  # noqa: S102 (our own source)
                del _Anything.done[:]
                scope[slot.name](_Anything(), _Anything(), "Something else")
                self.assertEqual(_Anything.done, [])


if __name__ == "__main__":
    unittest.main()
