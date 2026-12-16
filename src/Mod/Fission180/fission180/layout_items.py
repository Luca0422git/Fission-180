# SPDX-License-Identifier: LGPL-2.1-or-later
"""Layout items (QWidgetItem, QSpacerItem) without Python objects that outlive them.

PySide6 ties the Python object of a layout item to the Python object of its layout
(Shiboken's parent/child bookkeeping, the "addownership" glue of QLayout) whenever Python:

- asks a layout for an item: QLayout.itemAt(i), QGridLayout.itemAtPosition(row, column);
- adds a layout that already holds widgets to a layout that already belongs to a widget:
  QBoxLayout.addLayout / insertLayout, QGridLayout.addLayout (PySide makes a Python object for
  every item of the added layout then).

Such an object lives as long as the layout's Python object, which can be the whole session
(FreeCAD's Tasks panel, Fission 180's ribbon and Home). Qt deletes an item on its own when its
widget goes (a dialog's OK / Cancel box when the dialog closes), and nothing tells PySide: the
Python object stays registered at the deleted item's address. The next widget Qt makes at that
address is then handed to Python as that QWidgetItem, by QApplication.allWidgets(),
topLevelWidgets(), children(), findChildren() and the `obj` of every event filter:
"'PySide6.QtWidgets.QWidgetItem' object has no attribute 'objectName'" (neon_panels on CI,
2026-12-16; lessons.md).

So Fission 180 never keeps them: the walks here use the layouts' QObject children (no items),
and add_layout / insert_layout / release() let go of what PySide made (Shiboken.invalidate: the
object stays a harmless empty shell under its layout, no longer registered at any address).
is_widget() is for code that gets objects from Qt and must still survive one made by other code
(FreeCAD's own Python, an add-on).
"""

import sys


def _qt():
    """(QtCore, QtWidgets), loaded when first needed: is_widget() needs no Qt, so code that
    keeps Qt out until it runs (Quest mode, flat mode, the unit tests' fakes) can import it."""
    from .compat import QtCore, QtWidgets

    return QtCore, QtWidgets


def _shiboken():
    module = sys.modules.get("shiboken6")
    if module is None:
        import shiboken6 as module
    return module.Shiboken if hasattr(module, "Shiboken") else module


def is_widget(obj):
    """True for a live QWidget. False for anything else: a QObject that is no widget, a deleted
    widget, or a layout item handed out for a widget at its address (see above). Never raises."""
    try:
        check = getattr(obj, "isWidgetType", None)
        return check is not None and bool(check())
    except Exception:
        return False


def _let_go(item):
    """The Python object of a layout item no longer registered at the item's address (not for
    layouts, which are QObjects PySide follows, nor for items made in Python, which tell PySide
    when they go)."""
    QtCore, _QtWidgets = _qt()
    if item is None or isinstance(item, QtCore.QObject):
        return
    shiboken = _shiboken()
    if shiboken.isValid(item) and not shiboken.createdByPython(item):
        shiboken.invalidate(item)


def release(layout):
    """Let go of the Python objects PySide keeps for the items of `layout` and of the layouts
    inside it. Returns how many items it looked at. Never raises."""
    seen = 0
    try:
        _QtCore, QtWidgets = _qt()
        todo = [layout] if layout is not None else []
        while todo:
            current = todo.pop()
            for i in range(current.count()):
                item = current.itemAt(i)
                if item is None:
                    continue
                seen += 1
                inner = item if isinstance(item, QtWidgets.QLayout) else item.layout()
                if inner is not None:
                    todo.append(inner)
                _let_go(item)  # (nothing for a layout: a QObject)
                item = inner = None
    except Exception as exc:
        from . import warn

        warn("layout items: %s" % exc)
    return seen


def add_layout(outer, inner, *args):
    """outer.addLayout(inner, *args) (a box or grid layout), keeping no item objects."""
    outer.addLayout(inner, *args)
    release(inner)


def insert_layout(outer, index, inner, *args):
    """outer.insertLayout(index, inner, *args), keeping no item objects."""
    outer.insertLayout(index, inner, *args)
    release(inner)


def sub_layouts(layout):
    """The layouts directly inside `layout` (its QObject children: a layout added to a layout
    becomes its child), without asking it for its items."""
    if layout is None:
        return []
    _QtCore, QtWidgets = _qt()
    return [child for child in layout.children() if isinstance(child, QtWidgets.QLayout)]


def holding(layout, widget):
    """(the layout in `layout`'s tree that holds `widget`, its index there) or (None, -1),
    without asking any layout for its items."""
    todo = [layout] if layout is not None else []
    while todo:
        current = todo.pop(0)
        index = current.indexOf(widget)
        if index >= 0:
            return current, index
        todo.extend(sub_layouts(current))
    return None, -1


def live_items():
    """Every layout item Python holds an object for and Shiboken still has registered (tests and
    diagnostics: none should be left after a command). Items made in Python are not counted."""
    QtCore, QtWidgets = _qt()
    shiboken = _shiboken()
    return [
        obj
        for obj in shiboken.getAllValidWrappers()
        if isinstance(obj, QtWidgets.QLayoutItem)
        and not isinstance(obj, QtCore.QObject)
        and not shiboken.createdByPython(obj)
    ]
