# SPDX-License-Identifier: LGPL-2.1-or-later
"""animation.explode_plan split in two (efficiency sweep S02-07): explode_boxes measures the
bodies (the slow half, the same for every slider value) and plan_from turns those boxes into
the plan at a scale. Auto Explode's dialog keeps the boxes and only redoes plan_from on a
slider step. plan_from(explode_boxes(...), s) must be explode_plan(..., s) as it was, and
must not change the boxes it is given. Stand-in groups and boxes, no FreeCAD needed."""

import copy
import importlib
import os
import random
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def _sync_package():
    """Point the fission180 package's submodule names at what sys.modules holds again (the
    stand-in imports of this test are gone)."""
    package = sys.modules.get("fission180")
    if package is None:
        return
    for name, value in list(vars(package).items()):
        if isinstance(value, types.ModuleType) and value.__name__ == "fission180." + name:
            current = sys.modules.get(value.__name__)
            if current is None:
                delattr(package, name)
            elif current is not value:
                setattr(package, name, current)


class Comp:
    def __init__(self, name):
        self.Name = name


def old_explode_plan(core, groups, boxes_of, scale):
    """explode_plan as it was before the split."""
    plan = []
    for parent, members in groups:
        boxes = boxes_of[parent]
        if len(boxes) < 2:
            continue
        moves = core.explode_moves(boxes, scale)
        names = {m.Name for m in members}
        for name in core.explode_order(boxes, moves):
            if name in names and core.v_len(moves[name]) > 1e-9:
                plan.append((name, moves[name]))
    return plan


class ExplodeSplit(unittest.TestCase):
    def setUp(self):
        self._saved = {name: sys.modules.get(name) for name in ("FreeCAD", "fission180.animation")}
        self._before = set(sys.modules)
        app = types.ModuleType("FreeCAD")
        app.__getattr__ = lambda name: (lambda *a, **k: None)
        sys.modules["FreeCAD"] = app
        sys.modules.pop("fission180.animation", None)
        animation = importlib.import_module("fission180.animation")  # fresh, with the stand-ins
        from fission180 import animation_core as core

        self.animation, self.core = animation, core

    def tearDown(self):
        for name in set(sys.modules) - self._before:
            del sys.modules[name]
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        _sync_package()

    def design(self, rnd):
        """Groups [(parent, members)] and each parent's sibling boxes."""
        groups, boxes_of = [], {}
        for g in range(rnd.randint(1, 4)):
            parent = None if g == 0 else "Parent%d" % g
            count = rnd.randint(1, 9)
            boxes = {}
            for i in range(count):
                x, y, z = (rnd.uniform(-50, 50) for _ in range(3))
                w, d, h = (rnd.uniform(1, 30) for _ in range(3))
                boxes["%s_c%d" % (parent, i)] = (x, y, z, x + w, y + d, z + h)
            members = [Comp(n) for n in boxes if rnd.random() < 0.8]
            groups.append((parent, members))
            boxes_of[parent] = boxes
        return groups, boxes_of

    def test_same_plan_at_every_scale(self):
        rnd = random.Random(2)
        animation, core = self.animation, self.core
        measured = []
        board = core.new_storyboard("S")
        animation.hidden_of = lambda doc, board, t: set()  # (every component is seen)
        for case in range(150):
            groups, boxes_of = self.design(rnd)
            animation.placements_of = lambda doc, board, t: {}
            animation.explode_groups = lambda doc, selected, levels, groups=groups: groups

            def sibling_boxes(doc, parent, local, boxes_of=boxes_of):
                measured.append(parent)
                return dict(boxes_of[parent])

            animation.sibling_boxes = sibling_boxes
            kept = animation.explode_boxes(None, board, 1.0)
            frozen = copy.deepcopy(kept)
            before = len(measured)
            for scale in (0.0, 0.05, 0.5, 1.0, 1.7, 3.0):
                want = old_explode_plan(core, groups, boxes_of, scale)
                self.assertEqual(animation.explode_plan(None, board, 1.0, scale=scale), want, case)
                self.assertEqual(animation.plan_from(kept, scale), want, case)
            self.assertEqual(kept, frozen)  # plan_from leaves the kept boxes as they were
            self.assertEqual(len(measured) - before, 6 * len(groups))  # explode_plan measures


if __name__ == "__main__":
    unittest.main()
