# SPDX-License-Identifier: LGPL-2.1-or-later
"""Command dialogs are freed once closed (E8-01). PySide 6.8 never frees a reference loop
that goes through a Qt class: each instance holds a second reference to its class that
Python's garbage collector does not see. A Qt class made inside a function whose methods
used that function's names (`guard = self` and a filter class that calls `guard._filter`)
was such a loop, so every drag handle, value box and dialog guard stayed in memory with its
dialog and preview, for the whole session. The filter classes are now made once and hold
their owner as an attribute (dropped by remove()).

The fake Qt here does what PySide does (the hidden class reference), so the old code fails
these tests. The second part reads Fission 180's source: no new Qt class made in a function
whose methods use that function's names, but the known ones that are made once or hold
nothing that leads back to them. Runs with a fake FreeCAD and Qt (no window)."""

import gc
import os
import symtable
import sys
import types
import unittest
import weakref

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from test_smoke_fake_freecad import (  # noqa: E402
    FakeParams,
    _Any,
    _anything_module,
    _purge_fission180,
)

PACKAGE = os.path.join(os.path.dirname(__file__), "..", "..", "fission180")

# What PySide keeps of each instance: a reference to its class that the garbage collector
# does not see (E8-01's verification, micro/typeref.py), dropped when the instance dies.
_HIDDEN = {}


class FakeQObject:
    def __init__(self, parent=None, *args, **kwargs):
        _HIDDEN[id(self)] = type(self)
        self.fake_parent = parent

    def __del__(self):
        _HIDDEN.pop(id(self), None)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Any()

    def installEventFilter(self, watcher):
        pass

    def removeEventFilter(self, watcher):
        pass


class FakeWidget(FakeQObject):
    def findChildren(self, *args):
        return []

    def objectName(self):
        return ""

    def styleSheet(self):
        return ""


class FakeApp(FakeQObject):
    def __init__(self):
        super().__init__()
        self.filters = []

    def installEventFilter(self, watcher):
        self.filters.append(watcher)

    def removeEventFilter(self, watcher):
        if watcher in self.filters:
            self.filters.remove(watcher)


class _Names:
    """Qt's enums: a number for each name (NoButton is 0, as in Qt)."""

    def __init__(self, **known):
        self.__dict__.update(known)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        value = 1000 + len(self.__dict__)
        setattr(self, name, value)
        return value


class FakeEvent:
    def __init__(self, kind, buttons=0, button=0, key=0, x=3, y=4):
        self.kind, self._buttons, self._button, self._key = kind, buttons, button, key
        self.where = types.SimpleNamespace(x=lambda: x, y=lambda: y)

    def type(self):
        return self.kind

    def buttons(self):
        return self._buttons

    def button(self):
        return self._button

    def key(self):
        return self._key

    def position(self):
        return self.where


def _collected(make):
    """Whether what make() returns is freed once nothing outside holds it."""
    ref = weakref.ref(make())
    gc.collect()
    return ref() is None


class FilterClassesFreed(unittest.TestCase):
    def setUp(self):
        self._saved_modules = dict(sys.modules)
        params = {}
        self.timers = []
        self.app = FakeApp()
        fc = types.ModuleType("FreeCAD")
        fc.Console = types.SimpleNamespace(
            PrintMessage=lambda m: None,
            PrintWarning=lambda m: None,
            PrintError=lambda m: None,
            PrintLog=lambda m: None,
        )
        fc.ParamGet = lambda path: params.setdefault(path, FakeParams())
        fc.ActiveDocument = None
        fc.Vector = _Any
        fc.addDocumentObserver = lambda watch: None
        fc.removeDocumentObserver = lambda watch: None
        gui = types.ModuleType("FreeCADGui")
        gui.UiLoader = lambda: types.SimpleNamespace(createWidget=lambda name: FakeWidget())
        pyside = _anything_module("PySide")
        core = _anything_module("PySide.QtCore")
        core.QObject = FakeQObject
        core.QEvent = _Names()
        core.Qt = _Names(NoButton=0, LeftButton=1)
        core.QTimer = types.SimpleNamespace(singleShot=lambda ms, call: self.timers.append(call))
        widgets = _anything_module("PySide.QtWidgets")
        widgets.QWidget = FakeWidget
        widgets.QApplication = types.SimpleNamespace(instance=lambda: self.app)
        modules = {"QtCore": core, "QtGui": _anything_module("PySide.QtGui"), "QtWidgets": widgets}
        for name, module in modules.items():
            setattr(pyside, name, module)
            sys.modules["PySide." + name] = module
        _purge_fission180()
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": pyside})
        self.core = core

    def tearDown(self):
        # every module as it was before (the fission180 modules other tests imported too)
        for name in list(sys.modules):
            if name not in self._saved_modules:
                del sys.modules[name]
        sys.modules.update(self._saved_modules)
        self.timers.clear()
        gc.collect()

    # -- taskui ---------------------------------------------------------------------------
    def _handle(self):
        from fission180 import taskui

        class Handle:  # a drag handle: it holds its PollOnMove, which polls it
            polls = 0

            def __init__(self):
                self._move_poll = taskui.poll_on_move(self._poll)

            def _poll(self):
                self.polls += 1

        return Handle()

    def test_drag_handle_freed_after_remove(self):
        from fission180 import taskui

        def closed():
            handle = self._handle()
            taskui.drop_poll_on_move(handle)
            return handle

        self.assertTrue(_collected(closed))

    def test_drag_handle_freed_without_remove(self):
        self.assertTrue(_collected(self._handle))

    def test_move_with_a_button_polls_once_until_run(self):
        handle = self._handle()
        mover = handle._move_poll
        move = FakeEvent(self.core.QEvent.MouseMove, buttons=1)
        self.assertFalse(mover.filter.eventFilter(None, move))
        self.assertFalse(mover.filter.eventFilter(None, move))  # one poll queued at a time
        self.assertEqual(self.timers, [mover._run])
        self.timers.pop()()
        self.assertEqual(handle.polls, 1)
        self.assertFalse(mover.filter.eventFilter(None, FakeEvent(self.core.QEvent.MouseMove)))
        self.assertEqual(self.timers, [])  # no button held: the handle's timer does it

    def test_no_poll_after_remove(self):
        from fission180 import taskui

        handle = self._handle()
        mover = handle._move_poll
        taskui.drop_poll_on_move(handle)
        self.assertIsNone(mover.filter.guard)
        move = FakeEvent(self.core.QEvent.MouseMove, buttons=1)
        self.assertFalse(mover.filter.eventFilter(None, move))
        self.assertEqual(self.timers, [])

    def test_move_filter_class_made_once(self):
        a, b = self._handle(), self._handle()
        self.assertIs(type(a._move_poll.filter), type(b._move_poll.filter))

    def test_typing_over_view_freed_and_hands_events_on(self):
        from fission180 import taskui

        seen = []

        class Panel:
            _closed = False

            def __init__(self):
                self.typing = taskui.TypeOverView(self)

        typing = Panel().typing
        typing._filter = lambda obj, event: seen.append((obj, event)) or True
        self.assertTrue(typing.filter.eventFilter("view", "key"))
        self.assertEqual(seen, [("view", "key")])
        typing.remove()
        self.assertFalse(typing.filter.eventFilter("view", "key"))
        self.assertEqual(len(seen), 1)
        self.assertIs(type(Panel().typing.filter), type(typing.filter))  # made once

        def closed():
            dialog = Panel()
            dialog.typing.remove()
            return dialog.typing

        self.assertTrue(_collected(closed))

    # -- preview --------------------------------------------------------------------------
    def _dialog(self, guard_class):
        class Dialog:
            doc = types.SimpleNamespace(UndoCount=0)
            _closed = False

            def __init__(self):
                self.guard = guard_class(self)

        return Dialog()

    def test_undo_guard_freed_after_remove(self):
        from fission180 import preview

        def closed():
            dialog = self._dialog(preview.UndoCancels)
            dialog.guard.remove()
            return dialog.guard

        self.assertTrue(_collected(closed))
        self.assertEqual(self.app.filters, [])
        self.assertEqual(preview.UndoCancels.live, [])

    def test_undo_guard_hands_events_on_until_removed(self):
        from fission180 import preview

        dialog = self._dialog(preview.UndoCancels)
        guard = dialog.guard
        self.assertEqual(self.app.filters, [guard.filter])
        undo, letter = (FakeEvent(self.core.QEvent.KeyPress, key=key) for key in (1, 2))
        asked = []
        guard._filter = lambda event: asked.append(event) or event is undo
        self.assertTrue(guard.filter.eventFilter(None, undo))
        self.assertFalse(guard.filter.eventFilter(None, letter))
        self.assertFalse(guard.filter.eventFilter(None, FakeEvent(self.core.QEvent.MouseMove)))
        self.assertEqual(asked, [undo, letter])  # (thousands of other events come by while a dialog is open)
        guard.remove()
        self.assertFalse(guard.filter.eventFilter(None, undo))
        other = self._dialog(preview.UndoCancels).guard
        self.assertIs(type(other.filter), type(guard.filter))  # made once
        other.remove()

    # -- blend_field ----------------------------------------------------------------------
    def test_blend_save_guard_freed_after_remove(self):
        from fission180 import blend_field

        def closed():
            dialog = self._dialog(blend_field.SaveFinishes)
            dialog.guard.remove()
            return dialog.guard

        self.assertTrue(_collected(closed))
        self.assertEqual(self.app.filters, [])

    def test_blend_value_field_freed(self):
        from fission180 import blend_field

        panel = types.SimpleNamespace(_closed=False)
        self.assertTrue(_collected(lambda: blend_field.ValueField(panel, "radius", 2.0)))

    def test_blend_value_field_steps_forget_the_typing(self):
        from fission180 import blend_field

        panel = types.SimpleNamespace(_closed=False)
        field = blend_field.ValueField(panel, "radius", 2.0)
        field.raw = "3"
        self.assertFalse(field._steps.eventFilter(None, FakeEvent(self.core.QEvent.Resize)))
        self.assertEqual(field.raw, "3")
        self.assertFalse(field._steps.eventFilter(None, FakeEvent(self.core.QEvent.Wheel)))
        self.assertIsNone(field.raw)
        field.raw = "4"
        up = FakeEvent(self.core.QEvent.KeyPress, key=self.core.Qt.Key_Up)
        self.assertFalse(field._steps.eventFilter(None, up))
        self.assertIsNone(field.raw)
        field.raw = "5"
        letter = FakeEvent(self.core.QEvent.KeyPress, key=self.core.Qt.Key_A)
        field._steps.eventFilter(None, letter)
        self.assertEqual(field.raw, "5")

    # -- theme ----------------------------------------------------------------------------
    def test_opaque_panel_freed(self):
        from fission180 import theme

        def panel():
            widget = FakeWidget()
            widget._sf_opaque = theme.keep_opaque(widget)  # as OwnBackground keeps it
            return widget

        self.assertTrue(_collected(panel))

    def test_opaque_watch_redoes_the_panel_later(self):
        from fission180 import theme

        made = []
        theme._make_opaque = made.append
        widget = FakeWidget()
        watch = theme.keep_opaque(widget)
        self.assertEqual(made, [widget])
        self.assertIs(watch.fake_parent, widget)  # deleted with the panel, as before
        self.assertFalse(watch.eventFilter(widget, FakeEvent(self.core.QEvent.Show)))
        self.assertEqual(len(self.timers), 1)
        self.timers.pop()()
        self.assertEqual(made, [widget, widget])
        self.assertFalse(watch.eventFilter(widget, FakeEvent(self.core.QEvent.Paint)))
        self.assertEqual(self.timers, [])
        self.assertIs(type(theme.keep_opaque(FakeWidget())), type(watch))

    # -- neon_popups ----------------------------------------------------------------------
    def test_glitch_freed_and_painted_by_its_owner(self):
        from fission180 import neon_frames, neon_popups

        neon_frames.error_colour = lambda palette: "#ff2d55"  # (Neon Lights' palette not set)
        box = FakeWidget()
        glitch = neon_popups._Glitch(box)
        painted = []
        glitch.paint = painted.append
        glitch.overlay.paintEvent(None)
        self.assertEqual(painted, [glitch.overlay])
        self.assertIs(glitch.overlay.fake_parent, box)
        self.assertIs(type(neon_popups._Glitch(box).overlay), type(glitch.overlay))
        del glitch.paint, glitch
        self.assertTrue(_collected(lambda: neon_popups._Glitch(box)))

    # -- handles3d / extrude_ui ----------------------------------------------------------
    def test_release_watch_ends_the_drag(self):
        from fission180 import handles3d

        handle = types.SimpleNamespace(_drag=True)
        watch = handles3d.ReleaseWatch(handle)
        flt = watch.filter
        self.assertEqual(self.app.filters, [flt])
        press = FakeEvent(self.core.QEvent.MouseButtonPress, button=self.core.Qt.LeftButton)
        self.assertFalse(flt.eventFilter(None, press))
        self.assertTrue(handle._drag)
        release = FakeEvent(self.core.QEvent.MouseButtonRelease, button=self.core.Qt.LeftButton)
        self.assertFalse(flt.eventFilter(None, release))
        self.assertFalse(handle._drag)
        self.assertTrue(handle._released)
        self.assertEqual(self.app.filters, [])
        self.assertIsNone(watch.filter)
        self.assertIsNone(flt.watch)
        self.assertIs(type(handles3d.ReleaseWatch(handle).filter), type(flt))
        handles3d.WATCHES.clear()

    def test_extrude_mouse_filter_notes_the_mouse(self):
        from fission180 import extrude_ui

        panel = types.SimpleNamespace(_mouse=None)
        mouse = extrude_ui._MouseFilter(panel)
        self.assertFalse(mouse.eventFilter(None, FakeEvent(self.core.QEvent.Paint)))
        self.assertIsNone(panel._mouse)
        self.assertFalse(mouse.eventFilter(None, FakeEvent(self.core.QEvent.MouseMove)))
        self.assertIsNotNone(panel._mouse)
        mouse.panel = None  # the dialog's _unwatch
        self.assertFalse(mouse.eventFilter(None, FakeEvent(self.core.QEvent.MouseMove)))


# Qt classes made inside a function whose methods use that function's names, left as they
# are: nothing they use leads back to their instances (and most are made once).
# (file, class) -> why. vr_pointer and quest_mode are experimental-vr's.
KNOWN = {
    ("busy_box.py", "Line"): "made once, in a program of its own; uses the Qt modules only",
    ("drawing_pdf_export.py", "Marker"): "per PDF export; uses the Qt modules only",
    ("neon_boot.py", "_Skip"): "made once per boot screen; uses event kinds only",
    ("neon_effects.py", "Follow"): "made as the effects start; uses event kinds only",
    ("neon_home.py", "_Follow"): "made once (_hook_class); uses functions only",
    ("neon_qss_panels.py", "TitleWatch"): "made once (_make_filter); uses event kinds only",
    ("neon_sound.py", "_Hooks"): "made as the sounds start; uses classes and kinds only",
    ("quest_mode.py", "WindowHook"): "made once (_Hook.make); uses kinds and functions",
    ("sketch_explain.py", "Rings"): "per explanation; uses the view and points, not itself",
    ("value_limits.py", "Watch"): "per search; uses event kinds only (E8-01: not leaking)",
    ("vr_pointer.py", "Filter"): "experimental-vr's RealMouseGuard (E8-01: one per pointer)",
}
QT_BASES = ("QtCore.", "QtGui.", "QtWidgets.", "coin.")


def _closures_over_function_names(path):
    """(class, names) for each Qt class made in a function of the file at `path` whose
    methods use names of that function (other than imported modules)."""
    import ast

    with open(path, encoding="utf-8") as f:
        source = f.read()
    tree = ast.parse(source)
    qt = set()

    def find(node, in_function):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef) and in_function:
                if any(ast.unparse(base).startswith(QT_BASES) for base in child.bases):
                    qt.add((child.name, child.lineno))
            inside = isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
            find(child, in_function or inside)

    find(tree, False)
    found = []
    if not qt:
        return found

    def used_from_outside(table, outer):
        names = set()
        for child in table.get_children():
            for name in child.get_frees() if child.get_type() == "function" else ():
                for scope in reversed(outer):
                    if scope.get_type() == "function" and name in scope.get_identifiers():
                        symbol = scope.lookup(name)
                        if symbol.is_local() and not symbol.is_imported():
                            names.add(name)
                        break
            names |= used_from_outside(child, outer)
        return names

    def walk(table, stack):
        for child in table.get_children():
            in_function = any(scope.get_type() == "function" for scope in stack)
            if child.get_type() == "class" and in_function:
                if (child.get_name(), child.get_lineno()) in qt:
                    names = used_from_outside(child, stack)
                    if names:
                        found.append((child.get_name(), sorted(names)))
            walk(child, stack + [child])

    walk(symtable.symtable(source, path, "exec"), [])
    return found


class NoQtClassClosesOverItsFunction(unittest.TestCase):
    def test_rule(self):
        bad = []
        for name in sorted(os.listdir(PACKAGE)):
            if name.endswith(".py"):
                for cls, names in _closures_over_function_names(os.path.join(PACKAGE, name)):
                    if (name, cls) not in KNOWN:
                        bad.append("%s: class %s uses %s" % (name, cls, ", ".join(names)))
        self.assertEqual(
            bad,
            [],
            "a Qt class made in a function whose methods use that function's names is a "
            "reference loop PySide never frees (E8-01): make the class once, at module "
            "level (or in a factory that makes it once), and give it its owner as an "
            "attribute",
        )

    def test_rule_sees_the_old_shape(self):
        import tempfile

        old = (
            "from PySide import QtCore\n"
            "class PollOnMove:\n"
            "    def __init__(self):\n"
            "        guard = self\n"
            "        class MoveFilter(QtCore.QObject):\n"
            "            def eventFilter(self, obj, event):\n"
            "                return guard.alive\n"
            "        self.filter = MoveFilter()\n"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(old)
        try:
            found = _closures_over_function_names(f.name)
        finally:
            os.unlink(f.name)
        self.assertEqual(found, [("MoveFilter", ["guard"])])


if __name__ == "__main__":
    unittest.main()
