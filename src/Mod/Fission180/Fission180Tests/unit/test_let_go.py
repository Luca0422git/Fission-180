"""fission180/let_go.py: what our modules keep of the last few shapes goes when a design is closed."""

import ast
import os
import sys
import types
import unittest
from unittest import mock

from fission180 import let_go

HERE = os.path.dirname(os.path.abspath(let_go.__file__))


def source(name):
    with open(os.path.join(HERE, *name.split(".")) + ".py", "r", encoding="utf-8") as handle:
        return handle.read()


def containers(name):
    """The module's own names that start as an empty list or dictionary."""
    found = set()
    for node in ast.parse(source(name)).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            made = ast.unparse(node.value)
            if made in ("[]", "{}", "collections.OrderedDict()"):
                found.add(node.targets[0].id)
    return found


class LetGoTest(unittest.TestCase):
    def test_the_list_names_what_is_there(self):
        for name, kept in let_go.KEPT.items():
            self.assertEqual(set(kept) - containers(name), set(), name)
        for name, (each, only) in let_go.NOTES.items():
            self.assertIn("\n%s = {" % each, source(name))
            for key in only or ():
                self.assertIn('    "%s": ' % key, source(name))

    def loaded(self):
        one, two = types.ModuleType("fission180.refind"), types.ModuleType("fission180.shape_id")
        one._POOLS, two._SEEN = [("shape", "pool")], {"who": ["shape"]}
        return one, two, mock.patch.dict(sys.modules, {"fission180.refind": one, "fission180.shape_id": two})

    def test_a_closed_design(self):
        one, two, there = self.loaded()
        with there:
            let_go.closed(types.SimpleNamespace(Name="Design", Temporary=False))
        self.assertEqual((one._POOLS, two._SEEN), ([], {}))

    def test_notes_keep_their_names(self):
        module = types.ModuleType("fission180.fillet_robust")
        module._STATE = {"memo": ["shape"], "fails": {"a": 1}, "turns": 3, "why": "x", "pick": ("fillet", "shape")}
        with mock.patch.dict(sys.modules, {"fission180.fillet_robust": module}):
            let_go.closed(None)
        # ("pick" is of a blend being made, of another design perhaps: it stays)
        self.assertEqual(module._STATE, {"memo": [], "fails": {}, "turns": 3, "why": "x", "pick": ("fillet", "shape")})

    def test_what_a_copy_was_built_from(self):
        proxy = types.SimpleNamespace(_known=["shape"], other=1)
        let_go.closed(types.SimpleNamespace(Name="D", Objects=[types.SimpleNamespace(Proxy=proxy), types.SimpleNamespace()]))
        self.assertEqual(vars(proxy), {"other": 1})

    def test_a_dialog_that_is_over(self):
        module = types.ModuleType("fission180.fillet_ui")
        open_one, gone = types.SimpleNamespace(Name="Open"), types.SimpleNamespace(Name="Gone")
        for name, over, doc in (("Over", True, open_one), ("Here", False, gone), ("There", False, open_one)):
            panel = type(name, (), {"last": None, "__module__": "fission180.fillet_ui"})
            panel.last = panel()
            panel.last._closed, panel.last.doc = over, doc
            setattr(module, name, panel)
        with mock.patch.dict(sys.modules, {"fission180.fillet_ui": module}):
            let_go.closed(types.SimpleNamespace(Name="Gone", Objects=[]))
        self.assertEqual([module.Over.last, module.Here.last], [None, None])
        self.assertIsNotNone(module.There.last)

    def test_a_scratch_design_in_passing(self):
        one, two, there = self.loaded()
        with there:
            let_go.closed(types.SimpleNamespace(Name="Fission180Kernel", Temporary=True))
        self.assertEqual((len(one._POOLS), len(two._SEEN)), (1, 1))

    def test_one_that_cannot_be_emptied_keeps_no_other(self):
        one, two, there = self.loaded()
        one._POOLS = None
        with there, mock.patch("fission180.warn") as warned:
            let_go.closed(None)
        self.assertEqual(two._SEEN, {})
        self.assertEqual(warned.call_count, 1)

    def test_who_calls_it(self):
        self.assertIn("let_go.closed(doc)", source("doc_epoch"))
        self.assertIn("let_go.closed(doc)", source("doc_opened"))


if __name__ == "__main__":
    unittest.main()
