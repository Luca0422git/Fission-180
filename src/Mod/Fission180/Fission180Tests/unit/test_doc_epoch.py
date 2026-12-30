# SPDX-License-Identifier: LGPL-2.1-or-later
"""The panels' poll gate (fission180/doc_epoch.py): the timeline and the browser read the
design only when something may have changed, and at least every few seconds. Runs without
FreeCAD."""

import gc
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import doc_epoch  # noqa: E402


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class GateTest(unittest.TestCase):
    def test_first_poll_reads(self):
        gate = doc_epoch.Gate(clock=Clock())
        self.assertTrue(gate.ready((1, "Doc")))

    def test_unchanged_key_skips_until_safety(self):
        clock = Clock()
        gate = doc_epoch.Gate(safety=2.0, clock=clock)
        gate.done((1, "Doc"))
        clock.now += 1.9
        self.assertFalse(gate.ready((1, "Doc")))
        clock.now += 0.2
        self.assertTrue(gate.ready((1, "Doc")))  # the safety read

    def test_changed_key_reads(self):
        clock = Clock()
        gate = doc_epoch.Gate(clock=clock)
        gate.done((1, "Doc", None))
        self.assertTrue(gate.ready((2, "Doc", None)))  # a change counted
        self.assertTrue(gate.ready((1, "Other", None)))  # another document in front
        self.assertTrue(gate.ready((1, "Doc", ("Doc", "Body"))))  # another active body

    def test_a_read_that_costs_much_waits_longer(self):
        """A read of a big design took 0.7 s, every 5 s while it was only turned round."""
        clock = Clock()
        gate = doc_epoch.Gate(clock=clock)
        gate.done((1,), cost=0.02)  # a small design: as always
        clock.now += doc_epoch.SAFETY + 0.1
        self.assertTrue(gate.ready((1,)))
        gate.done((1,), cost=0.3)
        clock.now += 29.0
        self.assertFalse(gate.ready((1,)))
        self.assertTrue(gate.ready((2,)))  # (a change is read at once all the same)
        clock.now += 1.1
        self.assertTrue(gate.ready((1,)))
        gate.done((1,), cost=20.0)
        clock.now += doc_epoch.LONGEST + 0.1
        self.assertTrue(gate.ready((1,)))

    def test_no_safety_read_while_a_button_is_held(self):
        clock, held = Clock(), [True]
        gate = doc_epoch.Gate(clock=clock, held=lambda: held[0])
        gate.done((1,))
        clock.now += 100.0
        self.assertFalse(gate.ready((1,)))  # (in the middle of an orbit)
        self.assertTrue(gate.ready((2,)))
        held[0] = False
        self.assertTrue(gate.ready((1,)))

    def test_a_dialogs_preview_is_read_once_it_stands_still(self):
        """Every value typed made the browser and the timeline read a big design twice and three times."""
        clock = Clock()
        gate = doc_epoch.Gate(clock=clock)
        self.assertTrue(gate.calm(False))
        for _tick in range(4):  # (0.4 s apart)
            self.assertFalse(gate.calm(True))
            clock.now += 0.4
        self.assertTrue(gate.calm(False))  # it stands still
        clock.now += 60.0
        self.assertFalse(gate.calm(True))  # (the next one waits as long again)
        clock.now += doc_epoch.PREVIEWS
        self.assertTrue(gate.calm(True))  # one that goes on and on: read now and then
        self.assertFalse(gate.calm(True))

    def test_a_preview_is_a_recompute_with_a_dialog_open(self):
        dialog = [True]
        gui = types.SimpleNamespace(Control=types.SimpleNamespace(activeDialog=lambda: dialog[0]))
        was, now = sys.modules.get("FreeCADGui"), doc_epoch.time.monotonic()
        watch = doc_epoch._watcher(doc_epoch._APP_SLOTS)
        sys.modules["FreeCADGui"] = gui
        try:
            watch.slotRecomputedDocument("doc")
            self.assertGreaterEqual(doc_epoch._computed[0], now)
            self.assertTrue(doc_epoch.previewing())
            dialog[0] = False
            self.assertFalse(doc_epoch.previewing())  # OK was pressed: at once
            dialog[0] = True
            doc_epoch._computed[0] = now - doc_epoch.CALM - 0.001  # (Windows' clock may still show `now`: not on the edge)
            self.assertFalse(doc_epoch.previewing())
        finally:
            doc_epoch._computed[0] = None
            if was is None:
                del sys.modules["FreeCADGui"]
            else:
                sys.modules["FreeCADGui"] = was

    def test_a_shape_freecad_kept_is_no_change(self):
        """Reading a component's Shape makes FreeCAD add a hidden property to keep it: the
        pointer moving along the timeline had both panels read the design at every icon."""
        watch = doc_epoch._watcher(doc_epoch._APP_SLOTS)
        before = doc_epoch.value()
        watch.slotAppendDynamicProperty("object", "_Part_ShapeCache")
        watch.slotChangedObject("object", "_Part_ShapeCache")
        watch.slotRemoveDynamicProperty("object", "_Part_ShapeCache")
        self.assertEqual(doc_epoch.value(), before)
        watch.slotAppendDynamicProperty("object", "Width")
        self.assertEqual(doc_epoch.value(), before + 1)

    def test_forget(self):
        gate = doc_epoch.Gate(clock=Clock())
        gate.done((1,))
        gate.forget()
        self.assertTrue(gate.ready((1,)))

    def test_bump_counts(self):
        before = doc_epoch.value()
        doc_epoch.bump()
        doc_epoch.bump("obj", "prop")  # (an observer's arguments are ignored)
        self.assertEqual(doc_epoch.value(), before + 2)

    def test_it_moves_with_each_question_while_a_file_is_read(self):
        """FreeCAD does not call the watch for each value that it reads from a file (core patch 88): what somebody
        makes from a design that is half read must not be taken for the whole one."""
        self.assertIs(doc_epoch._watcher(doc_epoch._APP_SLOTS).quietWhileRestoring, True)
        self.assertFalse(hasattr(doc_epoch._watcher(doc_epoch._GUI_SLOTS), "quietWhileRestoring"))
        read = [False]
        app = types.SimpleNamespace(isRestoring=lambda: read[0])
        with mock.patch.dict(sys.modules, {"FreeCAD": app}):
            before = doc_epoch.value()
            self.assertEqual(doc_epoch.value(), before)
            read[0] = True
            asked = [doc_epoch.value() for _ in range(3)]
            self.assertEqual(len(set(asked) | {before}), 4)
            read[0] = False
            after = doc_epoch.value()
            self.assertNotIn(after, asked)
            self.assertEqual(doc_epoch.value(), after)
            read[0] = True  # (nobody asks while this one is read: it is told of its objects)
            read[0] = False
            self.assertEqual(doc_epoch.value(), after)

    def test_watchers_route_every_slot(self):
        watch = doc_epoch._watcher(doc_epoch._APP_SLOTS)
        before = doc_epoch.value()
        for name in doc_epoch._APP_SLOTS:
            getattr(watch, name)("arg")
        self.assertEqual(doc_epoch.value(), before + len(doc_epoch._APP_SLOTS))

    def test_eyes_are_counted_apart(self):
        """Showing or hiding a part moves the counter, and the eyes with it (the timeline
        compares the difference); anything else moves the counter alone."""

        def both():
            return doc_epoch.value(), doc_epoch.value() - doc_epoch._eyes[0]

        watch = doc_epoch._watcher(doc_epoch._APP_SLOTS)
        for prop, other in (("Visibility", 0), ("_GroupTouched", 0), ("Group", 1), ("Shape", 1)):
            count, rest = both()
            watch.slotChangedObject("object", prop)
            self.assertEqual(both(), (count + 1, rest + other), prop)

    def test_the_panels_wait_while_components_move(self):
        """A drag or an animation holds the browser's and the timeline's polls, also between two
        frames, and until the components have stood still for a moment; a drag that got lost
        without ending holds nothing."""

        class Drag:
            pass

        class Part:
            TypeId = "App::Part"

        clock = Clock()
        was, doc_epoch.time = doc_epoch.time, types.SimpleNamespace(monotonic=clock)
        moved, doc_epoch._moved[0] = doc_epoch._moved[0], None
        try:
            self.assertFalse(doc_epoch.moving())
            drag, other = Drag(), Drag()
            doc_epoch.in_motion(drag, True)
            doc_epoch.in_motion(other, True)
            self.assertTrue(doc_epoch.busy())
            doc_epoch.in_motion(drag, False)
            self.assertTrue(doc_epoch.moving())
            del other
            gc.collect()
            self.assertFalse(doc_epoch.moving())
            doc_epoch.in_motion(drag, False)  # (told twice: fine)
            watch = doc_epoch._watcher(doc_epoch._APP_SLOTS)
            clock.now = 100.0
            watch.slotChangedObject(Part(), "Label")
            self.assertFalse(doc_epoch.moving())
            watch.slotChangedObject(Part(), "Placement")
            self.assertTrue(doc_epoch.busy())
            clock.now += doc_epoch.STILL_AFTER + 0.01
            self.assertFalse(doc_epoch.busy())
        finally:
            doc_epoch.time, doc_epoch._moved[0] = was, moved

    def test_without_freecad(self):
        """Outside FreeCAD the key is None (every poll reads, as before) and nothing raises."""
        if "FreeCAD" in sys.modules:
            self.skipTest("FreeCAD loaded")
        self.assertIsNone(doc_epoch.key())
        self.assertFalse(doc_epoch.busy())


if __name__ == "__main__":
    unittest.main()
