# SPDX-License-Identifier: LGPL-2.1-or-later
"""Edit In Place of an external component (a component linked to another design), the window
side; design_insert.py does the work on the documents.

Fusion (help "Edit In Place", "Edit an external component", read through search summaries:
help.autodesk.com is not reachable from the sandbox): right-click the external component (or
its Edit In Place icon) in the browser; the external component's timeline displays and the
other components are inactive, shown for reference; its sketches and features are changed
there; a bar at the top of the canvas has Finish Edit In Place; the changes are saved to the
external design and show wherever it is used.

Here: right-click a linked component > Edit In Place (one undo step): its design's bodies with
every step are copied into it and it becomes the active component (the timeline shows its
steps; the rest of the design is drawn see-through, as for any active component). A bar over
the 3D view says what is edited and has Finish Edit In Place (writes the changes to the other
design's file as a new version, then every copy of it here follows, and leaves) and Discard
Changes. Saving this design (Ctrl+S) while a component is edited in place writes it to its
design too. Spec: docs/fission180/parity/insert-export.md Part 5.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import (
    commands,
    components,
    design_insert,
    direct_ui,
    log,
    theme,
    transactions,
    ui_icon,
    ui_icon_path,
    warn,
)
from .compat import QtCore, QtWidgets
from .i18n import tr

ICON = "insert_component"


def _component(obj):
    """The linked component of `obj` (itself, or the component around a body or step)."""
    if obj is None:
        return None
    if design_insert.is_linked(obj):
        return obj
    return design_insert.linked_around(obj)


def _selected_component():
    for sel in Gui.Selection.getSelectionEx():
        comp = _component(sel.Object)
        if comp is not None:
            return comp
    return None


def _save_version(other):
    """The other design saved as its next version (versions_ui: recorded at once)."""
    from . import versions_ui

    if not versions_ui.save_version_now(other, tr("Edited in place")):
        raise ValueError(tr("{design} could not be saved.", design=design_insert.design_name(other.FileName)))


def start(component=None):
    """Right-click a linked component > Edit In Place. One undo step. True when it started."""
    component = component or _selected_component()
    if component is None or not design_insert.is_linked(component):
        commands.tell(tr("Right-click a component inserted from another design > Edit In Place."))
        return False
    if design_insert.in_place(component):
        _activate(component)
        return True
    if not commands.finish_open_dialog():
        return False
    doc = component.Document
    doc.openTransaction("Edit In Place")  # no-tr
    try:
        made = design_insert.start_in_place(component)
    except ValueError as exc:
        transactions.close(doc, abort=True)
        commands.tell(str(exc))
        return False
    except Exception as exc:
        transactions.close(doc, abort=True)
        warn("Edit In Place failed: %s" % exc)
        commands.tell(tr("{component} could not be edited in place: {error}", component=component.Label, error=str(exc)))
        return False
    transactions.close(doc)
    _activate(component, made)
    commands.tell(
        tr("Editing {component} in place: its steps are in the timeline. Finish Edit In Place (over the "
        "view) saves them to {file}.", component=component.Label, file=getattr(component, "Fission180LinkedFile"))
    )
    _refresh()
    return True


def _activate(component, made=None):
    try:
        made = made or design_insert.in_place_bodies(component)
        if made:
            components.activate_body(made[0])  # (and its component)
        else:
            components.set_active(component, component.Document)
    except Exception as exc:
        warn("Edit In Place: %s" % exc)


def save_to_design(component):
    """Write the changes made in place to the other design's file (a new version); every
    copy here follows. One undo step here (the other design's file keeps its new version).
    True when written (or nothing to write)."""
    if not design_insert.in_place(component):
        return False
    if not design_insert.in_place_changed(component):
        return True
    doc = component.Document
    doc.openTransaction("Save to %s" % component.Label)  # no-tr
    try:
        both = design_insert.write_back(component, _save_version)
    except ValueError as exc:
        transactions.close(doc, abort=True)
        commands.tell(str(exc))
        return False
    except Exception as exc:
        transactions.close(doc, abort=True)
        warn("Edit In Place: writing %s failed: %s" % (component.Label, exc))
        commands.tell(tr("{component} could not be saved to its design: {error}", component=component.Label, error=str(exc)))
        return False
    transactions.close(doc)
    if both:
        commands.tell(_said_both(component, both))
    return True


def _said_both(component, both):
    """What to say when the other design was changed too, in the same place."""
    return (
        tr("{component} was also changed in its own design meanwhile ({changed}): the change made here was kept, "
        "the other one is in its earlier version.", component=component.Label, changed=", ".join(both))
    )


def finish(component=None, keep=True):
    """Finish Edit In Place (keep=True: the changes are saved to the other design first, a
    new version of it) or Discard Changes (keep=False). One undo step here (the other
    design's file keeps its new version). True when it finished."""
    doc = App.ActiveDocument
    found = [component] if component is not None else _in_place(doc)
    if not found:
        return False
    if not commands.finish_open_dialog():
        return False
    for comp in found:
        d = comp.Document
        written, both = keep and design_insert.in_place_changed(comp), []
        d.openTransaction("Finish Edit In Place" if keep else "Discard Changes")  # no-tr
        try:
            if written:
                both = design_insert.write_back(comp, _save_version)
            design_insert.end_in_place(comp)
        except ValueError as exc:
            transactions.close(d, abort=True)
            commands.tell(str(exc))
            return False
        except Exception as exc:
            transactions.close(d, abort=True)
            warn("Edit In Place: %s" % exc)
            commands.tell(tr("{component} could not be saved to its design: {error}", component=comp.Label, error=str(exc)))
            return False
        transactions.close(d)
        try:
            components.set_active(components.container_of(comp), d)  # back (Fusion)
        except Exception:
            pass
        if not keep:
            said = tr("Edit In Place of {component} ended: its design stays as it was.", component=comp.Label)
        elif both:
            said = _said_both(comp, both)
        elif written:
            said = tr("{component} saved to its design: every copy of it here shows the change.", component=comp.Label)
        else:
            said = tr("{component} was not changed: its design stays as it was.", component=comp.Label)
        commands.tell(said)
        log("%s: Edit In Place %s" % (comp.Label, "finished" if keep else "discarded"))
    _refresh()
    return True


def save_before(doc):
    """Ctrl+S while a component of `doc` is edited in place: its changes go to its design
    first (Fusion saves the external component with the design). True when the save of `doc`
    may go on."""
    ok = True
    for comp in _in_place(doc):
        ok = save_to_design(comp) and ok
    return ok


def _in_place(doc):
    try:
        return design_insert.in_place_components(doc) if doc is not None else []
    except Exception:
        return []


def _refresh():
    try:
        from . import browser_ui

        widget = browser_ui.widget()
        if widget is not None:
            widget.refresh(force=True)
    except Exception:
        pass
    _update_bar()


# -- the bar over the 3D view -----------------------------------------------------------------------
class EditInPlaceBar(theme.OwnBackground, QtWidgets.QFrame):
    """Shown while a component of the active design is edited in place."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("Fission180EditInPlaceBar")
        self.setStyleSheet(direct_ui.BAR_STYLE.replace("BaseFeatureBar", "EditInPlaceBar"))
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(10, 4, 6, 4)
        row.setSpacing(10)
        self.label = QtWidgets.QLabel("")
        row.addWidget(self.label)
        self.finish = QtWidgets.QPushButton(ui_icon("finish_sketch"), tr("Finish Edit In Place"))
        self.finish.setObjectName("Fission180FinishEditInPlace")
        self.finish.clicked.connect(lambda: QtCore.QTimer.singleShot(0, _finish_clicked))
        row.addWidget(self.finish)
        self.discard = QtWidgets.QPushButton(tr("Discard Changes"))
        self.discard.setObjectName("Fission180DiscardEditInPlace")
        self.discard.clicked.connect(lambda: QtCore.QTimer.singleShot(0, _discard_clicked))
        row.addWidget(self.discard)

    def update_for(self, found):
        self.label.setText(
            tr("Editing in place: {components} ({files})",
                components=", ".join(c.Label for c in found),
                files=", ".join(getattr(c, "Fission180LinkedFile", "") for c in found),
            )
        )
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None:
            self.move(max(8, (parent.width() - self.width()) // 2), 8)


def _finish_clicked():
    try:
        finish(keep=True)
    except Exception as exc:
        warn("Finish Edit In Place failed: %s" % exc)


def _discard_clicked():
    try:
        finish(keep=False)
    except Exception as exc:
        warn("Discard Changes failed: %s" % exc)


_BAR = {"widget": None, "timer": None}


def bar():
    """The bar when it is shown (tests), or None."""
    widget = _BAR.get("widget")
    try:
        return widget if widget is not None and widget.isVisible() else None
    except RuntimeError:
        return None


def _update_bar():
    try:
        found = _in_place(App.ActiveDocument)
        widget = _BAR.get("widget")
        try:
            if widget is not None:
                widget.isVisible()
        except RuntimeError:
            widget = _BAR["widget"] = None
        if not found:
            if widget is not None and widget.isVisible():
                widget.hide()
            return
        from . import taskui

        view = taskui.view_widget()
        parent = view.parentWidget() if view is not None else None
        if parent is None:
            return
        if widget is None or widget.parentWidget() is not parent:
            if widget is not None:
                widget.deleteLater()
            widget = _BAR["widget"] = EditInPlaceBar(parent)
        widget.update_for(found)
        if not widget.isVisible():
            widget.show()
        widget.raise_()
    except Exception as exc:
        warn("Edit In Place bar: %s" % exc)


def install():
    """The bar follows the active design (looked at twice a second, like Finish Base
    Feature's bar)."""
    if _BAR["timer"] is not None:
        return
    timer = QtCore.QTimer()
    timer.setInterval(500)
    timer.timeout.connect(_update_bar)
    timer.start()
    _BAR["timer"] = timer


class EditInPlaceCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Edit In Place"),
            "ToolTip": tr("Change a component inserted from another design here, with the rest "
            "of this design around it; Finish Edit In Place saves it to its design"),
            "Pixmap": ui_icon_path(ICON),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            start()
        except Exception as exc:
            warn("Edit In Place failed: %s" % exc)


class FinishEditInPlaceCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Finish Edit In Place"),
            "ToolTip": tr("Save the changes made in place to the component's own design, then "
            "go back to this design"),
            "Pixmap": ui_icon_path("finish_sketch"),
        }

    def IsActive(self):
        return bool(_in_place(App.ActiveDocument))

    def Activated(self):
        _finish_clicked()


COMMANDS = {
    "Fission180_EditInPlace": EditInPlaceCommand,
    "Fission180_FinishEditInPlace": FinishEditInPlaceCommand,
}

try:
    if App.GuiUp:
        install()
except Exception as _exc:  # never let an import fail the commands
    warn("Edit In Place bar unavailable: %s" % _exc)
