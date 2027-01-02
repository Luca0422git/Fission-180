# SPDX-License-Identifier: LGPL-2.1-or-later
"""SELECT > Selection Tools: Invert Selection, Select By Size and Select By Boundary
(selection_tools.py finds, this selects). The two dialogs change only the selection: what they
find is selected as the values change, OK keeps it, Cancel puts the old selection back."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from . import commands, log, taskui, ui_icon, ui_icon_path, warn
from . import selection_core as core
from . import selection_tools as tools
from .i18n import tr, trn

INVERT, SIZE, BOUNDARY = tr("Invert Selection"), tr("Select By Size"), tr("Select By Boundary")


# -- the selection ---------------------------------------------------------------------------------
def _selected():
    """[(object, element)] as selected now, each named by the object that holds it."""
    from . import selection_ui

    found = []
    for sel in Gui.Selection.getSelectionEx("", 0):
        for sub in list(sel.SubElementNames) or [""]:
            leaf, short = selection_ui._resolve(sel.Object, sub)
            if leaf is not None:
                found.append((leaf, short))
    return found


def select(pairs):
    """Select [(object, element or "")] in place of what is selected, so that it shows in the 3D
    view (through the component it is in)."""
    from . import selection_ui

    Gui.Selection.clearSelection()
    for obj, short in pairs:
        try:
            _obj, root, sub = selection_ui._whole_target(obj)
            Gui.Selection.addSelection(obj.Document.Name, root.Name, sub + short)
        except Exception as exc:
            warn("selection: %s %s: %s" % (obj.Name, short, exc))


def _edited_sketch():
    try:
        edited = Gui.ActiveDocument.getInEdit()
        obj = edited.Object if edited is not None else None
        return obj if obj is not None and obj.TypeId == tools.SKETCH else None
    except Exception:
        return None


def invert():
    """Fusion's Invert: with a Selection Priority on, everything of that kind; else everything
    of the kinds selected now (faces: the other faces). Returns how many are selected."""
    from . import selection_ui

    doc = App.ActiveDocument
    now = _selected()
    sketch = _edited_sketch()
    priority = selection_ui.priority()
    if sketch is not None:
        kinds = {"sketch_curves"}
    elif priority:
        kinds = {core.PRIORITIES[priority]}
    else:
        kinds = {selection_ui.kind_of_whole(obj) if not short else None for obj, short in now}
        kinds |= {selection_ui.kind_of_pick(obj, short) for obj, short in now if short}
        kinds &= set(tools.KINDS)
    if not kinds:
        commands.tell(
            tr("Select a body, component, face, edge or sketch curve first: Invert Selection then "
            "selects all the others of its kind.")
        )
        return 0
    found = tools.inverted(doc, {(obj.Name, short) for obj, short in now}, kinds, sketch)
    select(found)
    log("%s: %d selected (%s)" % (INVERT, len(found), ", ".join(sorted(kinds))))
    return len(found)


# -- the dialogs -----------------------------------------------------------------------------------
class _ToolPanel:
    """A dialog that selects bodies (whole components with the Component priority on)."""

    title = ""
    icon = ""
    last = None

    def __init__(self, doc):
        type(self).last = self
        self.doc = doc
        self._closed = False
        self.before = _selected()
        self.found = []
        self.bodies = [(b, tools.shape_of(b)) for b in tools.bodies(doc)]
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(self.title)
        self.form.setWindowIcon(ui_icon(self.icon))
        self.layout = QtWidgets.QFormLayout(self.form)
        self.build()
        self.count = QtWidgets.QLabel()
        self.layout.addRow(self.count)
        taskui.set_current(self)
        from . import preview

        self.guards = [preview.EscapeCancels(self), preview.EnterFinishes(self)]
        self.update()

    def build(self):
        raise NotImplementedError

    def matches(self):
        raise NotImplementedError

    def update(self):
        if self._closed:
            return
        try:
            self.found = self.matches()
            select([(obj, "") for obj in self._whole(self.found)])
            total = len(self.bodies)
            self.count.setText(
                trn("{count} of {n} body selected", "{count} of {n} bodies selected", total, count=len(self.found))
            )
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def _whole(self, found):
        """The bodies, or with the Component priority the components they are in."""
        from . import components, selection_ui

        if not core.only_components(selection_ui.filters()):
            return found
        comps = {}
        for body in found:
            comp = components.component_of(body)
            if comp is not None:
                comps[comp.Name] = comp
        return list(comps.values())

    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        return getattr(buttons, "value", buttons)

    def accept(self):
        self.update()
        log("%s: %d selected" % (self.title, len(self.found)))
        return self._close()

    def reject(self):
        if not self._closed:
            self._close()
            try:
                select(self.before)
            except Exception as exc:
                warn("%s: %s" % (self.title, exc))
        return True

    def finish(self):
        self.accept()

    def _close(self):
        if self._closed:
            return True
        self._closed = True
        guards, self.guards = self.guards, []
        for guard in guards:
            guard.remove()
        self.cleanup()
        if taskui._OPEN["dialog"] is self:
            taskui._OPEN["dialog"] = None
        Gui.Control.closeDialog()
        return True

    def cleanup(self):
        pass


class SelectBySizePanel(_ToolPanel):
    title = SIZE
    icon = "measure"

    def build(self):
        self.sizes = tools.sizes(self.doc)
        values = [size for _body, size in self.sizes] or [0.0]
        self.low = taskui.DistanceField(min(values), on_change=lambda *_: self.update())
        self.high = taskui.DistanceField(max(values), on_change=lambda *_: self.update())
        self.low.widget.setObjectName("Fission180SizeFrom")
        self.high.widget.setObjectName("Fission180SizeTo")
        self.layout.addRow(tr("Minimum Size"), self.low.widget)
        self.layout.addRow(tr("Maximum Size"), self.high.widget)
        note = QtWidgets.QLabel(tr("Size: from one corner of the body's bounding box to the opposite one."))
        note.setWordWrap(True)
        self.layout.addRow(note)

    def matches(self):
        return tools.between(self.sizes, self.low.value(), self.high.value())


class SelectByBoundaryPanel(_ToolPanel):
    title = BOUNDARY
    icon = "select_window"

    def build(self):
        centre, size = tools.around([shape for _b, shape in self.bodies])
        self.size = size
        self.shape = QtWidgets.QComboBox()
        self.shape.setObjectName("Fission180BoundaryShape")
        for key, text in (("box", tr("Box")), ("cylinder", tr("Cylinder")), ("sphere", tr("Sphere"))):
            self.shape.addItem(text, key)
        self.layout.addRow(tr("Shape"), self.shape)
        self.fields = {}
        rows = [(tr("Center {axis}", axis=a), "centre_%s" % a, v) for a, v in zip("XYZ", centre)]
        rows += [(tr("Length {axis}", axis=a), "size_%s" % a, v) for a, v in zip("XYZ", size)]
        self.axis = QtWidgets.QComboBox()
        for a in "XYZ":
            self.axis.addItem(a, a)
        self.axis.setCurrentIndex(2)
        rows += [(tr("Radius"), "radius", tools.radius_round(size)), (tr("Height"), "height", size[2])]
        for text, key, value in rows:
            if key == "radius":
                self.layout.addRow(tr("Axis"), self.axis)
            field = taskui.DistanceField(value, on_change=lambda *_: self.update())
            field.widget.setObjectName("Fission180Boundary_" + key)
            self.fields[key] = field
            self.layout.addRow(text, field.widget)
        self.where = QtWidgets.QComboBox()
        self.where.setObjectName("Fission180BoundaryWhere")
        self.where.addItem(tr("Inside"), True)
        self.where.addItem(tr("Outside"), False)
        self.layout.addRow(tr("Select"), self.where)
        self.crossed = QtWidgets.QCheckBox(tr("Intersected"))
        self.crossed.setToolTip(tr("Also the bodies that lie partly in it"))
        self.layout.addRow(self.crossed)
        self.overlay = None
        try:
            from . import handles3d

            self.overlay = handles3d.Overlay(Gui.ActiveDocument.ActiveView)
        except Exception as exc:
            warn("%s: the shape is not shown: %s" % (self.title, exc))
        self._rows_for()
        self.shape.currentIndexChanged.connect(lambda _i: (self._rows_for(), self.update()))
        self.axis.currentIndexChanged.connect(lambda _i: self.update())
        self.where.currentIndexChanged.connect(lambda _i: self.update())
        self.crossed.toggled.connect(lambda _on: self.update())

    def _rows_for(self):
        """Only the rows of the shape chosen."""
        shape = self.shape.currentData()
        shown = {
            "box": ("size_X", "size_Y", "size_Z"),
            "cylinder": ("radius", "height"),
            "sphere": ("radius",),
        }[shape]
        for key, field in self.fields.items():
            if not key.startswith("centre"):
                self._show_row(field.widget, key in shown)
        self._show_row(self.axis, shape == "cylinder")

    def _show_row(self, widget, on):
        label = self.layout.labelForField(widget)
        for part in (widget, label):
            if part is not None:
                part.setVisible(on)

    def boundary(self):
        value = {key: field.value() for key, field in self.fields.items()}
        return tools.Boundary(
            self.shape.currentData(),
            [value["centre_" + a] for a in "XYZ"],
            [value["size_" + a] for a in "XYZ"],
            value["radius"],
            value["height"],
            self.axis.currentData(),
        )

    def matches(self):
        boundary = self.boundary()
        if self.overlay is not None:
            self.overlay.clear()
            if not boundary.is_empty():
                for points in boundary.outline():
                    self.overlay.polyline(points)
        return tools.by_boundary(
            self.bodies, boundary, self.where.currentData(), self.crossed.isChecked()
        )

    def cleanup(self):
        if self.overlay is not None:
            self.overlay.remove()
            self.overlay = None


def open_panel(panel):
    """Open one of the two dialogs. None with nothing to select."""
    if not commands.finish_open_dialog():
        return None
    doc = App.ActiveDocument
    if doc is None or not tools.bodies(doc):
        commands.tell(tr("There is no body to select in this design yet."))
        return None
    opened = panel(doc)
    Gui.Control.showDialog(opened)
    return opened


# -- the commands ----------------------------------------------------------------------------------
class _ToolCommand:
    title = tip = icon = ""

    def GetResources(self):
        return {"MenuText": self.title, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            self.run()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))


class InvertSelectionCommand(_ToolCommand):
    title = INVERT
    tip = tr("Select everything of the same kind that is not selected, and let go of what is")
    icon = "select"

    def run(self):
        invert()


class SelectBySizeCommand(_ToolCommand):
    title = SIZE
    tip = tr("Select the bodies between a smallest and a largest size (screws, washers)")
    icon = SelectBySizePanel.icon

    def run(self):
        open_panel(SelectBySizePanel)


class SelectByBoundaryCommand(_ToolCommand):
    title = BOUNDARY
    tip = tr("Select the bodies inside or outside a box, a cylinder or a sphere")
    icon = SelectByBoundaryPanel.icon

    def run(self):
        open_panel(SelectByBoundaryPanel)


COMMANDS = {
    "Fission180_InvertSelection": InvertSelectionCommand,
    "Fission180_SelectBySize": SelectBySizeCommand,
    "Fission180_SelectByBoundary": SelectByBoundaryCommand,
}
