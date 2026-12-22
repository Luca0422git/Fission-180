# SPDX-License-Identifier: LGPL-2.1-or-later
"""Another tab comes to the front while a command's dialog or a sketch is open in the one before.

FreeCAD has one task panel for all designs: the dialog of the design left behind stayed on
screen, over Home and over the other designs. A number typed there went into it and brought its
design back to the front, Esc cancelled it, a face clicked in the other design was taken for it.
The Sketch Palette and the SKETCH tab showed over a design with no sketch open.

  * Home: the dialog or the palette is hidden, and back with its design. The keys do not reach it.
  * Another design: a command's dialog ends, as when another command starts (OK, or Cancel when
    it is not complete). An open sketch stays open, its palette and the SKETCH tab come back with
    its design; a command started meanwhile closes it first (commands.finish_open_dialog).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import log, warn

_state = {"panel": False, "tab": False}  # what is hidden now


def _home():
    from . import home_ui

    return home_ui.is_active()


def _dialog():
    """(the Fission 180 dialog that is open, its design) or (None, None)."""
    from . import taskui

    dialog = taskui.current()
    try:
        name = dialog.doc.Name if dialog is not None else None
    except Exception:  # (a dialog that keeps no design, or whose design was closed)
        name = None
    doc = App.listDocuments().get(name) if name else None
    return (dialog, doc) if doc is not None else (None, None)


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


def sketch_behind():
    """A sketch is open in a design that is not the one in front."""
    return _left(_sketch_doc())


def out_of_sight():
    """The open dialog or sketch belongs to a tab that is not in front: its keys are not for it."""
    try:
        return _home() or _left(_dialog()[1] or _sketch_doc())
    except Exception as exc:
        warn("tab in front: %s" % exc)
        return False


def in_its_design(run):
    """run() with the design of the open dialog or sketch as the active one (its commands work on
    the active design), then the one in front again."""
    was = App.ActiveDocument
    doc = _dialog()[1] or _sketch_doc()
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


def _end_dialog():
    dialog, doc = _dialog()
    if dialog is None or not _left(doc):
        return
    title, label = getattr(dialog, "title", "") or "The command", doc.Label
    in_its_design(dialog.finish)
    log("%s in %s ended: another design came to the front" % (title, label))


def follow(*_args):
    """After another tab came to the front, or a dialog opened. Never raises."""
    try:
        from . import shell

        if not shell.is_on():
            return
        home = _home()
        if not home:
            _end_dialog()
        behind = sketch_behind()
        _show_panel(not (home or behind))
        ribbon = shell.ribbon()
        if ribbon is not None and behind != _state["tab"]:
            _state["tab"] = behind
            if behind or _sketch_doc() is not None:
                ribbon.set_sketch_mode(not behind)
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
