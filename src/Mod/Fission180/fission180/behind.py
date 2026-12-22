# SPDX-License-Identifier: LGPL-2.1-or-later
"""Another tab comes to the front while a command's dialog or a sketch is open in the one before.

FreeCAD has one task panel for all designs: the dialog of the design left behind stayed on
screen, over Home and over the other designs. A number typed there went into it and brought its
design back to the front, Esc cancelled it. The Sketch Palette and the SKETCH tab showed over a
design with no sketch open.

The dialog and the sketch now wait in their design: the panel (and the SKETCH tab) goes when
Home or another design comes to the front and is back with its own. The keys do not reach it
meanwhile. A command started in the other design ends it first, as in one design (OK, or Cancel
when it is not complete; a sketch is closed): commands.make_way_for.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import warn

_state = {"panel": False, "tab": False}  # what is hidden now


def _home():
    from . import home_ui

    return home_ui.is_active()


def _dialog_doc():
    """The design of the Fission 180 dialog that is open, or None."""
    from . import taskui

    dialog = taskui.current()
    try:
        name = dialog.doc.Name if dialog is not None else None
    except Exception:  # (a dialog that keeps no design, or whose design was closed)
        name = None
    return App.listDocuments().get(name) if name else None


def _sketch_doc():
    """The design with an open sketch, or None."""
    from . import sketch_mode

    session = sketch_mode.current()
    try:
        return App.listDocuments().get(session.doc.Name) if session is not None else None
    except Exception:
        return None


def _front():
    """The design whose 3D view is the tab in front, or None (Home, a drawing's sheet). Not the
    active document: a configured part makes its own design that for a moment while it is read,
    with the same tab in front."""
    from . import doc_tabs, versions_ui

    area = doc_tabs._area()
    shown = area.activeSubWindow() if area is not None else None
    widget = shown.widget() if shown is not None else None
    return versions_ui._doc_of_view(widget) if widget is not None else None


def _left(doc):
    """Another design's view is in front of this one's."""
    front = _front()
    return doc is not None and front is not None and front.Name != doc.Name


def _same(a, b):
    return a is not None and b is not None and a.Name == b.Name


def _open_in():
    """The design the open dialog or sketch belongs to, or None."""
    return _dialog_doc() or _sketch_doc()


def left_open():
    """A dialog or a sketch is open in a design that is not the one in front."""
    try:
        return _left(_open_in())
    except Exception as exc:
        warn("the design in front: %s" % exc)
        return False


def out_of_sight():
    """The open dialog or sketch belongs to a tab that is not in front: its keys are not for it."""
    try:
        return _home() or left_open()
    except Exception as exc:
        warn("tab in front: %s" % exc)
        return False


def in_its_design(run):
    """run() with the design of the open dialog or sketch as the active one (its commands work on
    the active design), then the one in front again."""
    was = App.ActiveDocument
    doc = _open_in()
    if doc is None or _same(doc, was):
        return run()
    App.setActiveDocument(doc.Name)
    try:
        return run()
    finally:
        # (what is left open there would become part of the next command's step in the other
        # design, and go with its Cancel)
        if doc.Name in App.listDocuments() and doc.HasPendingTransaction:
            doc.commitTransaction()
        if was is not None and was.Name in App.listDocuments():
            App.setActiveDocument(was.Name)


def follow(*_args):
    """After another tab came to the front, or a dialog opened. Never raises."""
    try:
        from . import shell

        if not shell.is_on():
            return
        behind = left_open()
        _show_panel(not (behind or _home()))
        ribbon = shell.ribbon()
        sketch = _sketch_doc() is not None
        if ribbon is not None and sketch and behind != _state["tab"]:
            ribbon.set_sketch_mode(not behind)
        _state["tab"] = behind and sketch
    except RuntimeError:
        pass  # (the window is closing)
    except Exception as exc:
        warn("tab in front: %s" % exc)


def _show_panel(on):
    from . import shell

    panel = shell._right_overlay()
    if panel is None:
        return
    if not on and not panel.isHidden():
        panel.hide()
        _state["panel"] = True
    elif on and _state["panel"]:
        _state["panel"] = False
        panel.show()
