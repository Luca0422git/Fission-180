# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Python side of a closed dialog's widgets is freed too (E8-01's second holder).

1. A value box (taskui.DistanceField's box, which FreeCAD's UiLoader makes) is connected by
   the signal's signature (taskui.connect_box): looking a signal up on such a box from
   Python (`box.editingFinished`) kept the box's Python side for the whole session. Every
   place that connects to such a box goes through connect_box, in the same order; a box
   without that signature is connected by name, as before.
2. The Tasks panel's timer (shell._empty_parts) finds FreeCAD's task view without
   findChildren on the overlay: PySide made every widget findChildren returned a child of
   the overlay's Python side, kept for the session. Same widgets, same order.

Runs with a fake FreeCAD and Qt (no window)."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(__file__))
from test_smoke_fake_freecad import (  # noqa: E402
    FakeParams,
    _Any,
    _anything_module,
    _purge_fission180,
)

SIGNALS = ("editingFinished", "valueChanged")


class FakeBox:
    """FreeCAD's number box as PySide sees it: notes every attribute looked up on it."""

    def __init__(self):
        self.looked_up = []

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        self.__dict__.setdefault("looked_up", []).append(name)
        if name in SIGNALS:
            box = self
            return types.SimpleNamespace(connect=lambda slot: box.by_name.append((name, slot)))
        return _Any()

    @property
    def by_name(self):
        return self.__dict__.setdefault("_by_name", [])


class FakeQObject:
    answer = True  # what QObject.connect gives back (a Connection: true when it connected)
    made = []

    def __init__(self, *args, **kwargs):
        pass

    def installEventFilter(self, watcher):
        pass

    @staticmethod
    def connect(sender, signal, slot):
        if FakeQObject.answer is None:
            raise TypeError("no such overload")
        FakeQObject.made.append((sender, signal, slot))
        return FakeQObject.answer


# -- a fake widget tree for shell._empty_parts ------------------------------------------------
class Obj:
    """A QObject: its children, its class name, and the calls made on it."""

    is_widget = False

    def __init__(self, name, *kids):
        self.name, self.kids, self.calls = name, list(kids), []

    def children(self):
        self.calls.append("children")
        return list(self.kids)

    def isWidgetType(self):
        return self.is_widget

    def metaObject(self):
        return types.SimpleNamespace(className=lambda: self.name)

    def findChildren(self, kind):
        """What PySide's findChildren gives: every object below, parent before children."""
        self.calls.append("findChildren")
        found = []

        def walk(obj):
            for child in obj.kids:
                if isinstance(child, kind):
                    found.append(child)
                walk(child)

        walk(self)
        return found

    def __repr__(self):
        return self.name


class Widget(Obj):
    is_widget = True


class ScrollArea(Widget):
    def viewport(self):
        return self.kids[0]

    def widget(self):
        return self.kids[1] if len(self.kids) > 1 else None


def _task_view(tag):
    """A task view (itself a scroll area) holding a dialog with a scroll area of its own."""
    inner = ScrollArea("QScrollArea", Widget("inner viewport " + tag), Widget("inner box " + tag))
    dialog = Widget("dialog " + tag, Widget("QAbstractSpinBox"), Widget("QLineEdit"), inner)
    panel = ScrollArea(
        "QScrollArea", Widget("viewport " + tag, Widget("task panel " + tag, dialog))
    )
    return ScrollArea("Gui::TaskView::TaskView", Widget("view port " + tag), panel)


def _old_empty_parts(overlay):
    """shell._empty_parts as it was (findChildren on the overlay)."""
    found = []
    for view in overlay.findChildren(Widget):
        if view.metaObject().className() != "Gui::TaskView::TaskView":
            continue
        for area in view.findChildren(ScrollArea):
            found.append(area.viewport())
            if area.widget() is not None:
                found.append(area.widget())
    return found


class DialogWidgetsFreed(unittest.TestCase):
    def setUp(self):
        self._saved_modules = dict(sys.modules)
        params = {}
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
        self.boxes = []
        gui = types.ModuleType("FreeCADGui")
        gui.UiLoader = lambda: types.SimpleNamespace(createWidget=self._box)
        pyside = _anything_module("PySide")
        core = _anything_module("PySide.QtCore")
        core.QObject = FakeQObject
        core.SIGNAL = lambda text: "2" + text  # as Qt's SIGNAL()
        widgets = _anything_module("PySide.QtWidgets")
        widgets.QWidget = Widget
        widgets.QScrollArea = ScrollArea
        modules = {"QtCore": core, "QtGui": _anything_module("PySide.QtGui"), "QtWidgets": widgets}
        for name, module in modules.items():
            setattr(pyside, name, module)
            sys.modules["PySide." + name] = module
        _purge_fission180()
        sys.modules.update({"FreeCAD": fc, "FreeCADGui": gui, "PySide": pyside})
        FakeQObject.answer = True
        FakeQObject.made = []

    def tearDown(self):
        # every module as it was before (the fission180 modules other tests imported too)
        for name in list(sys.modules):
            if name not in self._saved_modules:
                del sys.modules[name]
        sys.modules.update(self._saved_modules)
        FakeQObject.made = []

    def _box(self, name):
        box = FakeBox()
        self.boxes.append(box)
        return box

    def _signals_looked_up(self):
        return [name for box in self.boxes for name in box.looked_up if name in SIGNALS]

    # -- 1. value boxes ---------------------------------------------------------------------
    def test_connect_box_by_signature(self):
        from fission180 import taskui

        box, slot = FakeBox(), object()
        taskui.connect_box(box, "editingFinished", "editingFinished()", slot)
        self.assertEqual(FakeQObject.made, [(box, "2editingFinished()", slot)])
        self.assertEqual(box.looked_up, [])
        self.assertEqual(box.by_name, [])

    def test_connect_box_by_name_without_that_signature(self):
        from fission180 import taskui

        for answer in (False, None):  # a falsy Connection; an error
            FakeQObject.answer = answer
            box, slot = FakeBox(), object()
            taskui.connect_box(box, "valueChanged", "valueChanged(Base::Quantity)", slot)
            self.assertEqual(box.by_name, [("valueChanged", slot)])

    def test_distance_field_connects_by_signature_in_order(self):
        from fission180 import taskui

        field = taskui.DistanceField(5.0, unit="mm")
        made = [
            (signal, slot) for sender, signal, slot in FakeQObject.made if sender is field.widget
        ]
        self.assertEqual(
            made,
            [
                ("2editingFinished()", field._settle),
                ("2valueChanged(Base::Quantity)", field._changed),
                ("2editingFinished()", field._show_mm),  # (0.02 mm, not 20 um: once settled)
            ],
        )
        self.assertEqual(self._signals_looked_up(), [])

    def test_fields_built_on_the_box_connect_by_signature(self):
        from fission180 import blend_field, preview, taskui

        panel = types.SimpleNamespace(_closed=False)
        value = blend_field.ValueField(panel, "radius", 2.0)
        self.assertIn((value.widget, "2editingFinished()", value._finished), FakeQObject.made)
        field = taskui.DistanceField(1.0)
        formula = preview.FormulaInput(panel, "distance", field)
        made = [
            (signal, slot) for sender, signal, slot in FakeQObject.made if sender is field.widget
        ]
        # the field's own settling first, then the formula's (as before)
        finished = [slot for signal, slot in made if signal == "2editingFinished()"]
        self.assertEqual(finished, [field._settle, field._show_mm, formula._finished])
        self.assertEqual(self._signals_looked_up(), [])

    # -- 2. the Tasks panel's timer ---------------------------------------------------------
    def test_empty_parts_same_as_before_without_find_children_on_the_overlay(self):
        from fission180 import shell

        overlay = Widget(
            "Gui::OverlayTabWidget",
            Obj("QVBoxLayout"),
            Widget("Gui::OverlayTitleBar"),
            Widget("QStackedWidget", Widget("Gui::DockWnd::ComboView", _task_view("a"))),
            Widget("QStackedWidget", _task_view("b")),
        )
        expected = _old_empty_parts(overlay)
        overlay.calls.clear()
        got = shell._empty_parts(overlay)
        self.assertEqual(got, expected)  # the same widgets, in the same order
        self.assertEqual(
            [repr(w) for w in got],
            ["viewport a", "inner viewport a", "inner box a"]
            + ["viewport b", "inner viewport b", "inner box b"],
        )
        self.assertNotIn("findChildren", overlay.calls)

    def test_task_views_not_looked_inside(self):
        from fission180 import shell

        view = _task_view("a")
        overlay = Widget("Gui::OverlayTabWidget", Widget("QStackedWidget", view))
        self.assertEqual(shell._task_views(overlay), [view])
        self.assertEqual(view.calls, [])  # its dialog is not walked here
        self.assertEqual(shell._task_views(Widget("Gui::OverlayTabWidget")), [])

    def test_a_child_whose_python_side_is_no_qobject_is_skipped(self):
        # PySide handed back the Python side of a deleted QWidgetItem for a child at its old
        # address (2026-12-15, sketch_move_dialog): no isWidgetType, no children
        from fission180 import shell

        class StaleItem:
            def widget(self):
                return None

        view = _task_view("a")
        overlay = Widget("Gui::OverlayTabWidget", StaleItem(), Widget("QStackedWidget", view))
        self.assertEqual(shell._task_views(overlay), [view])
        self.assertEqual(
            [repr(w) for w in shell._empty_parts(overlay)],
            ["viewport a", "inner viewport a", "inner box a"],
        )


if __name__ == "__main__":
    unittest.main()
