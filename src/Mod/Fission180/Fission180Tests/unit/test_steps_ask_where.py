# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step asks stood.place_of() where another part stands, never the part itself: getGlobalPlacement() says where it is
NOW, and a part moved after the step would change what the step made (stood.py). Read from the source: every function
that the execute() of a step can come to, by name."""

import ast
import pathlib

import pytest

MODULE = pathlib.Path(__file__).resolve().parents[2] / "fission180"
ASKS = {"place_of", "frame_of", "loose_place", "fixed", "as_meant", "moved"}
# Not looked into: what these have to do with a step is not where something stands (a name, a count, a word, a wait).
ELSEWHERE = {
    "appearance", "code_design", "code_run", "code_step", "configurations", "instances", "joints", "parameters",
    "pattern_copies", "progress_window", "stood",
}  # fmt: skip
# Functions that ask for where something is now, and are right to.
NOW = {
    "bodies.moved_since": "it is what tells how far a part has moved since",
    "construct._freeze": "a construction plane keeps where its references stood, by itself",
    "construct._frozen_world": "the same",
    "construct._live_parent_placement": "the same",
    "construct._placement_of": "the same",
    "extrude_bodies._placed_tool": "the caller has asked how the other part has moved (stood.moved)",
    "move.moved_placement": "a body in its own component; the movement itself goes through stood.as_meant",
    "move_face._global_face": "a face of the step's own body",
    "sketch_include3d._built_pieces": "a sketch keeps where its references stood, by itself (sketch_places.py)",
    "sketch_include3d._shown_with": "the same",
    "sketch_include3d.sketch_axes": "the same",
    "sketch_include3d.tie_point": "the same",
    "sketch_places._standing": "the same",
    "sketch3d_constrain._model_ref": "the same",
    "split.in_order": "pieces of the step's own body, put in order",
}
# Functions whose answer is the same wherever the parts stand: not looked into.
ALL_THE_SAME = {
    "fillet_robust._drilled": "a hole's centres, into the design's coordinates and back into those of the same body",
    "fillet_robust._repeated": "a pattern read from its step keeps where its references stood (pattern._frames_kept)",
}
# Steps that take something from where it is now, or keep themselves where it stood.
LIVE = {
    "analysis": "measures the design as it is",
    "construct": "keeps where its references stood, by itself",
    "component_pattern": "places components: those of the design as it is",
    "construct_pattern": "the same, for construction planes",
    "design_insert": "a copy of another design's part",
    "drawing_breakout": "a picture of the design as it is",
    "drawing_configuration": "the same",
    "drawing_exploded": "the same",
    "drawing_light": "the same",
    "extrude_pieces": "its own body only",
    "fillet_sets": "its own body only",
    "mesh": "mesh steps ask for where the bodies are now (not done yet)",
    "mesh_copies": "the same",
    "insert": "the same",
    "plastic_advice": "a look at the design as it is",
    "presspull": "its own body only",
    "section": "a look at the design as it is",
    "primitives": "its own body only: what it stands on in another part is copied (extrude.copy_support)",
    "sheetmetal_corner": "its own body only",
    "sketch3d": "a sketch keeps where its references stood, by itself (sketch_places.py)",
    "sketch_include3d": "the same",
    "sketch_intersection": "the same",
    "sketch_project": "the same",
    "sketch_spun": "the same",
    "surface_iso": "the same",
    "surface_analysis": "a look at the design as it is",
    "text": "its own body only",
}


class _Source:
    def __init__(self):
        self.trees = {path.stem: ast.parse(path.read_text(encoding="utf-8")) for path in MODULE.glob("*.py")}
        self.functions, self.known, self.read = {}, {}, {}
        for module, tree in self.trees.items():
            for node in tree.body:
                if isinstance(node, ast.FunctionDef):
                    self.functions[(module, node.name)] = node
                elif isinstance(node, ast.ClassDef):
                    for one in node.body:
                        if isinstance(one, ast.FunctionDef):
                            self.functions[(module, "%s.%s" % (node.name, one.name))] = one

    def _imports(self, module):
        if module not in self.known:
            modules, names = {}, {}
            for node in ast.walk(self.trees[module]):
                if not isinstance(node, ast.ImportFrom) or node.level != 1:
                    continue
                for one in node.names:
                    if node.module is None:
                        modules[one.asname or one.name] = one.name
                    else:
                        names[one.asname or one.name] = (node.module, one.name)
            self.known[module] = modules, names
        return self.known[module]

    def called(self, key):
        """(the functions of the module that `key` names, what it reads of others: (of, name))"""
        if key not in self.read:
            self.read[key] = self._called(*key)
        return self.read[key]

    def _called(self, module, name):
        if "%s.%s" % (module, name) in ALL_THE_SAME:
            return set(), set()
        modules, names = self._imports(module)
        found, read = set(), set()
        for node in ast.walk(self.functions[(module, name)]):
            if isinstance(node, ast.Name):
                found.add((module, node.id))
                found.add(names.get(node.id))
            elif isinstance(node, ast.Attribute):
                read.add((getattr(node.value, "id", ""), node.attr))
                if isinstance(node.value, ast.Name):
                    found.add((modules.get(node.value.id), node.attr))
                    if node.value.id == "self" and "." in name:
                        found.add((module, "%s.%s" % (name.split(".")[0], node.attr)))
        return {one for one in found if one in self.functions and one[0] not in ELSEWHERE}, read

    def asks_now(self, key):
        return any(name == "getGlobalPlacement" for _of, name in self.called(key)[1])

    def asks_then(self, key):
        return any(of in ("stood", "where_stood") and name in ASKS for of, name in self.called(key)[1])

    def reached(self, starts):
        """{a function one of `starts` can come to: the one it came from}"""
        came, todo = dict.fromkeys(starts), list(starts)
        for key in todo:  # (it grows)
            for one in self.called(key)[0]:
                if one not in came:
                    came[one] = key
                    todo.append(one)
        return came


def _way(came, key):
    way = []
    while key is not None:
        way.append("%s.%s" % key)
        key = came[key]
    return " < ".join(way)


def _marked(node):
    return any(ast.unparse(one) in ("stood.step", "stood.lays") for one in node.decorator_list)


def _executes(source):
    return [key for key in source.functions if key[1].endswith(".execute") and key[0] not in ELSEWHERE]


def _asked_now(source):
    came = source.reached([key for key in _executes(source) if _marked(source.functions[key])])
    return {"%s.%s" % one: _way(came, one) for one in came if source.asks_now(one) and "%s.%s" % one not in NOW}


def _not_marked(source):
    wrong = {}
    for key in _executes(source):
        if _marked(source.functions[key]) or key[0] in LIVE:
            continue
        came = source.reached([key])
        first = next((one for one in came if source.asks_then(one) or source.asks_now(one)), None)
        if first is not None:
            wrong["%s.%s" % key] = _way(came, first)
    return wrong


@pytest.fixture(scope="module")
def source():
    return _Source()


def test_no_step_asks_where_another_part_is_now(source):
    wrong = _asked_now(source)
    assert not wrong, "stood.place_of(obj) instead of obj.getGlobalPlacement() in: %s" % wrong


def test_a_step_that_uses_another_part_is_marked(source):
    wrong = _not_marked(source)
    assert not wrong, "@stood.step above: %s (or a reason in LIVE)" % wrong


def test_the_check_sees_one(source):
    """What it is for: a call put back into a step's own module, and a mark taken away."""
    asker = source.functions[("loft", "tool_shape")]
    asker.body.insert(0, ast.parse("obj.getGlobalPlacement()").body[0])
    source.read.pop(("loft", "tool_shape"), None)
    assert "loft.tool_shape" in _asked_now(source)
    source.functions[("loft", "LoftFeature.execute")].decorator_list.clear()
    assert "loft.LoftFeature.execute" in _not_marked(source)
