# SPDX-License-Identifier: LGPL-2.1-or-later
"""Component commands and dialogs, Fusion-style (behaviour spec and sources:
docs/fission180/parity/components.md).

- New Component (ASSEMBLE > New Component, no key in Fusion): a small dialog with Name,
  Parent, From Bodies and Activate (on by default); the component appears in the browser,
  the active component gets every new sketch, body and feature.
- Activate / Isolate / Exit Isolate / Create Components from Bodies / Move to Component:
  from the browser's right-click menus, the command search, or the ribbon.
- The document model is components.py; the browser rows are browser_ui.py.
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, components, log, taskui, ui_icon_path, warn
from .compat import QtCore, QtWidgets
from .i18n import tr, trn

ISOLATED = {}  # document name -> names of the bodies / components Isolate hid
ISOLATE_TARGETS = {}  # document name -> names of the bodies / components it was asked for


def _browser_refresh():
    try:
        from . import browser_ui

        w = browser_ui.widget()
        if w is not None:
            w.refresh(force=True)
    except Exception as exc:
        warn("browser refresh: %s" % exc)


def _timeline_refresh():
    try:
        from . import timeline_ui

        w = timeline_ui.widget()
        if w is not None:
            w.refresh(force=True)
    except Exception:
        pass


def refresh_panels():
    _browser_refresh()
    _timeline_refresh()


# -- what the browser menus and the commands do ---------------------------------------------
def activate(component, doc=None):
    """Make a component (None: the root) the active one."""
    if not commands.finish_open_dialog():  # a command keeps the component it started in
        return False
    components.set_active(component, doc)
    refresh_panels()
    return True


def isolate(obj):
    """Fusion: isolate a body or component and hide everything else. What was hidden
    before stays hidden after Exit Isolate (only what Isolate hid comes back)."""
    doc = obj.Document
    hidden = []
    for name in components.isolate_hidden(doc, obj):
        other = doc.getObject(name)
        if other is None or other.ViewObject is None:
            continue
        if other.ViewObject.Visibility:
            other.ViewObject.Visibility = False
            hidden.append(name)
    for shown in [obj] + components.ancestors(obj):
        show_isolated(shown)
    ISOLATED[doc.Name] = hidden
    ISOLATE_TARGETS[doc.Name] = [obj.Name]
    log("%s isolated (%d hidden)" % (obj.Label, len(hidden)))


def show_isolated(obj):
    """Isolate shows what it keeps. A body by its eye (body_visibility): a body hidden while a
    sketch of it shows is on with its solid off, and stayed invisible when isolated (wave
    7, fix-9)."""
    from . import body_visibility

    if body_visibility.is_body(obj):
        if not body_visibility.body_shown(obj):
            body_visibility.show_body(obj, True)
    elif obj.ViewObject is not None and not obj.ViewObject.Visibility:
        obj.ViewObject.Visibility = True


def is_isolate_target(doc, obj):
    """True when Isolate is on for `obj`: it, something around it or something inside it
    was isolated (its menu then offers Exit Isolate). False for everything else, also for
    something made after the Isolate. With no record (an Isolate from before this was
    kept): True, as before."""
    names = ISOLATE_TARGETS.get(doc.Name if doc is not None else None)
    if not ISOLATED.get(doc.Name if doc is not None else None):
        return False
    if not names:
        return True
    for name in names:
        target = doc.getObject(name)
        if target is None:
            continue
        if obj is target or components.is_inside(obj, target) or components.is_inside(target, obj):
            return True
    return False


def unisolate(doc):
    if doc is None:
        return
    ISOLATE_TARGETS.pop(doc.Name, None)
    for name in ISOLATED.pop(doc.Name, []):
        obj = doc.getObject(name)
        if obj is not None and obj.ViewObject is not None:
            obj.ViewObject.Visibility = True
    log("isolate ended")


def move_objects(doc, objs, target, transaction=True, title=None):
    """Move bodies / components into ``target`` (None: the root), one undo step (called
    ``title``, "Move to <component>" without one)."""
    from . import timeline_ops as ops

    objs = [o for o in objs if components.is_body(o) or components.is_component(o)]
    if not objs:
        return False
    why = components.why_not_into(target, objs)
    if why:
        commands.tell(why)
        return False
    where = target.Label if target is not None else "the root"  # no-tr (the log)
    active = components.active_component(doc)
    if transaction:
        ops._transaction(
            doc,
            title or (tr("Move to {component}", component=where) if target is not None else tr("Move to the root")),
        )
    moved = 0
    try:
        for obj in objs:
            if components.place(obj, target):
                moved += 1
        if moved:
            components.keep_root_origin(doc)  # (the root's last body went into a component)
        ops.recompute(doc)
    except Exception:
        if transaction:
            ops.end_transaction(doc, abort=True)
            ops.recompute(doc)
        raise
    if transaction:
        ops.end_transaction(doc)  # (closed also when nothing had to move)
    # The active component stays what it was (the active body may have moved away).
    body = components.active_body(doc)
    if body is not None and components.container_of(body) is not active:
        components.set_active(active, doc)
    if moved:
        log("moved %d to %s" % (moved, where))
    return moved > 0


def first_component_grounded():
    """Fusion's preference "First component Ground to Parent" (Preferences > Design >
    Assemblies; on by default): the first component made at each level of the design is
    grounded to its parent, so the parts joined to it later move and it does not."""
    try:
        from . import prefs_core

        return App.ParamGet(prefs_core.PREFS).GetBool("FirstComponentGrounded", True)
    except Exception:
        return True


def ground_first(doc, parts, had_components):
    """Ground the first of ``parts`` when it is the first component of its level
    (``had_components``: its parent held one already) and the preference is on. Inside the
    caller's undo step. Never raises: a component that cannot be grounded stays free."""
    if had_components or not parts or not first_component_grounded():
        return None
    try:
        from . import joints

        if joints.is_grounded(parts[0]):
            return None
        ground = joints.ground(parts[0])
        try:
            from . import joints_ui

            joints_ui.attach_views(doc)
        except Exception:
            pass
        log("%s is the first component here: grounded to its parent" % parts[0].Label)
        return ground
    except Exception as exc:
        warn("could not ground %s: %s" % (parts[0].Label, exc))
        return None


def _level_has_components(doc, parent, bodies=None):
    """True when the level a new component goes to holds a component already."""
    try:
        if parent is components.KEEP:
            parent = components.container_of(bodies[0]) if bodies else None
        return bool(components.components_in(doc, parent))
    except Exception:
        return True


def create_from_bodies(doc, bodies, parent=components.KEEP, label=None, activate_new=False):
    """Create Components from Bodies: one component per body (named after the body), each
    where its body was. The active component stays as it was unless ``activate_new``."""
    from . import timeline_ops as ops

    bodies = [b for b in bodies if components.is_body(b)]
    if not bodies:
        commands.tell(tr("Pick one or more bodies first (in the browser or the window)."))
        return []
    active = components.active_component(doc)
    had = _level_has_components(doc, parent, bodies)
    ops._transaction(doc, tr("Create Components from Bodies"))
    try:
        parts = components.from_bodies(doc, bodies, parent=parent, label=label)
        ground_first(doc, parts, had)
        components.keep_root_origin(doc)  # (the root's last body became a component)
        ops.recompute(doc)
    except Exception:
        ops.end_transaction(doc, abort=True)
        ops.recompute(doc)
        raise
    ops.end_transaction(doc)
    if activate_new and parts:
        components.set_active(parts[-1], doc)
    else:
        body = components.active_body(doc)
        if body is not None and components.container_of(body) is not active:
            components.set_active(active, doc)
    refresh_panels()
    return parts


def delete_components(doc, parts):
    """Delete components with everything inside them, one undo step for all of them."""
    from . import timeline_ops

    names = [p.Name for p in parts if components.is_component(p)]
    if names:
        title = tr("Delete {components}", components=", ".join(doc.getObject(n).Label for n in names[:3]))
        with timeline_ops.joined(doc, title):
            for name in names:
                part = doc.getObject(name)  # (None: it was in one deleted before it)
                if part is None:
                    continue
                for isolated in ISOLATED.values():
                    if name in isolated:
                        isolated.remove(name)
                components.remove(doc, part)
    refresh_panels()


# -- the New Component dialog -------------------------------------------------------------------
EXTERNAL_WHY = (
    tr("External: a component saved as a design of its own that this design refers to. Not "
    "built: Fission 180 keeps one design per file. Make the component Internal; to use a "
    "part in several designs, save it as a design of its own and bring it in with INSERT > "
    "Insert into Current Design (it comes in linked; Break Link to change it here).")
)


class NewComponentPanel(taskui.Panel):
    """Fusion's New Component dialog: Name, Parent, From Bodies, Activate. Nothing is
    previewed; the component appears on OK (Cancel makes nothing)."""

    title = tr("New Component")
    icon = "new_component"
    last = None

    def __init__(self, doc, parent=None):
        super().__init__(doc, tr("New Component"))
        NewComponentPanel.last = self
        self.bodies = []
        self.name = QtWidgets.QLineEdit(components.next_label(doc))
        self.name.setObjectName("Fission180ComponentName")
        self.name.selectAll()
        self.layout.addRow(tr("Name"), self.name)
        # Fusion's Type: Standard / Sheet Metal (a sheet metal component has an active rule;
        # wave 6, sm-forming: sheetmetal_component.py). Standard leaves everything as before.
        self.type_box = QtWidgets.QComboBox()
        self.type_box.setObjectName("Fission180ComponentType")
        self.type_box.addItem(tr("Standard"), "standard")
        self.type_box.addItem(tr("Sheet Metal"), "sheet_metal")
        self.layout.addRow(tr("Type"), self.type_box)
        # (wave 7, components-2) Fusion's Internal / External choice. External is "a
        # separate design file ... referenced" (an X-ref that is edited in place): Fission
        # 180 keeps one design per file, and its linked designs (Insert into Current
        # Design) are locked until Break Link, so an empty External component could never
        # be modelled in. Shown greyed with the reason, as every choice Fusion has that is
        # not built.
        self.internal = QtWidgets.QRadioButton(tr("Internal"))
        self.internal.setObjectName("Fission180ComponentInternal")
        self.internal.setChecked(True)
        self.internal.setToolTip(tr("The component is kept inside this design."))
        self.external = QtWidgets.QRadioButton(tr("External"))
        self.external.setObjectName("Fission180ComponentExternal")
        self.external.setEnabled(False)
        self.external.setToolTip(EXTERNAL_WHY)
        where = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(where)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.internal)
        row.addWidget(self.external)
        row.addStretch(1)
        where.setToolTip(EXTERNAL_WHY)
        self.layout.addRow(tr("Saved"), where)
        self.rule_box = QtWidgets.QComboBox()
        self.rule_box.setObjectName("Fission180ComponentRule")
        self.rule_label = QtWidgets.QLabel(tr("Rule"))
        self.layout.addRow(self.rule_label, self.rule_box)
        self._fill_rules()
        self.type_box.currentIndexChanged.connect(self._type_changed)
        self._type_changed()
        self.parent_box = QtWidgets.QComboBox()
        self.parent_box.setObjectName("Fission180ComponentParent")
        self.parent_box.addItem(tr("{design} (root)", design=doc.Label), "")
        for part in components.list_components(doc):
            if components.is_holder(part):
                continue  # (wave 7, components-2) a row inside a copy is no place of its own
            self.parent_box.addItem(part.Label, part.Name)
        if parent is not None:
            index = self.parent_box.findData(parent.Name)
            if index >= 0:
                self.parent_box.setCurrentIndex(index)
        self.layout.addRow(tr("Parent"), self.parent_box)
        self.from_bodies = QtWidgets.QCheckBox(tr("From Bodies"))
        self.from_bodies.setObjectName("Fission180ComponentFromBodies")
        self.from_bodies.toggled.connect(self._from_bodies_toggled)
        self.layout.addRow(self.from_bodies)
        self.bodies_label = QtWidgets.QLabel("")
        self.bodies_label.setWordWrap(True)
        self.bodies_label.setStyleSheet("color: #8cc4ff;")
        self.layout.addRow(self.bodies_label)
        self.bodies_label.hide()
        self.activate = QtWidgets.QCheckBox(tr("Activate"))
        self.activate.setObjectName("Fission180ComponentActivate")
        self.activate.setChecked(True)
        self.layout.addRow(self.activate)
        self.finish_layout()
        panel = self

        class Observer:
            def addSelection(self, *_args):
                QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)
        from . import preview

        self.escape = preview.EscapeCancels(self)  # (Esc cancels it from the 3D view too)
        QtCore.QTimer.singleShot(0, lambda: self._selection_changed(opening=True))

    def typing_field(self):
        return None

    def _fill_rules(self):
        try:
            from . import sheetmetal_component

            for label, name in sheetmetal_component.rule_choices(self.doc):
                self.rule_box.addItem(label, name)
        except Exception as exc:
            warn("New Component: sheet metal rules: %s" % exc)

    def _type_changed(self, *_):
        sheet = self.type_box.currentData() == "sheet_metal"
        self.rule_box.setVisible(sheet)
        self.rule_label.setVisible(sheet)

    def _from_bodies_toggled(self, on):
        self.bodies_label.setVisible(bool(on))
        if on and not self.bodies:
            # ticked by hand: what is selected now is what the person means (a face of a
            # body counts as its body)
            self._selection_changed(keep=True)
        self._show_bodies()

    def _show_bodies(self):
        if not self.from_bodies.isChecked():
            return
        if self.bodies:
            # what OK will move must be plain to see (book parity report, bug 9)
            names = ", ".join(b.Label for b in self.bodies)
            self.bodies_label.setText(
                trn(
                    "{n} body will move into the new component: {names}. Click a body to add or drop it.",
                    "{n} bodies will move into the new component: {names}. Click a body to add or drop it.",
                    len(self.bodies),
                    names=names,
                )
            )
        else:
            self.bodies_label.setText(tr("Click the bodies (in the window or the browser)."))

    def _whole_bodies(self, selection):
        """The bodies selected AS bodies (a body's browser row, a body picked with the
        Bodies selection priority). A face, an edge, a sketch or a step selected in the
        timeline is not a body selected: Fusion fills From Bodies only from bodies."""
        from . import bodies as bodies_module

        found = []
        for sel in selection:
            if components.is_body(sel.Object) and not any(sel.SubElementNames or ()):
                # a body without a solid is nothing a person selected: a new design's
                # own empty body stays selected until the first click, and New Component
                # as the first command of a design ticked From Bodies for it ("1 body
                # will move into the new component: Body1"; wave 7, replay-f)
                if not bodies_module.has_solid(sel.Object):
                    continue
                if sel.Object not in found:
                    found.append(sel.Object)
        return found

    def _selection_changed(self, keep=False, opening=False):
        if self._closed:
            return
        try:
            selection = [
                sel for sel in Gui.Selection.getSelectionEx() if sel.Object.Document is self.doc
            ]
            if not self.from_bodies.isChecked():
                # (book parity report, bug 9) From Bodies ticked itself whenever anything
                # of a body was selected: steps left selected in the timeline by Group, a
                # face left selected by an earlier command. OK then moved that body into
                # the new component without a word. Now only bodies selected as bodies
                # when the command starts fill it; later clicks never tick it.
                whole = self._whole_bodies(selection) if opening else []
                if whole:
                    self.bodies = whole
                    self.from_bodies.setChecked(True)
                    return
                for sel in selection:  # Fusion's Parent box: click a component
                    if components.is_component(sel.Object):
                        index = self.parent_box.findData(components.editable(sel.Object).Name)
                        if index >= 0 and not opening:
                            self.parent_box.setCurrentIndex(index)
                return
            picked = []
            for sel in selection:
                body = sel.Object if components.is_body(sel.Object) else None
                if body is None:
                    from . import timeline_ops as ops

                    body = ops.body_of(sel.Object)
                if body is not None and body not in picked:
                    picked.append(body)
            for body in picked:  # click again to drop a body
                if body in self.bodies and not keep:
                    self.bodies.remove(body)
                elif body not in self.bodies:
                    self.bodies.append(body)
            if picked:
                Gui.Selection.clearSelection()
            self._show_bodies()
        except Exception as exc:
            warn("New Component: %s" % exc)

    def feature(self):
        return None

    def accept(self):
        self._timer.stop()
        name = self.name.text().strip()
        if not name:
            self.message.setText(tr("⚠ Type a name for the component."))
            return False
        parent = self.doc.getObject(self.parent_box.currentData() or "")
        if parent is not None and not components.is_component(parent):
            parent = None
        active = components.active_component(self.doc)
        had = _level_has_components(self.doc, parent)
        try:
            if self.from_bodies.isChecked():
                if not self.bodies:
                    self.message.setText(tr("⚠ Click at least one body, or untick From Bodies."))
                    return False
                parts = components.from_bodies(self.doc, self.bodies, parent=parent, label=name)
                components.keep_root_origin(self.doc)  # (the root's last body went in it)
            else:
                parts = [components.new_component(self.doc, name, parent)]
            ground_first(self.doc, parts, had)
            if self.type_box.currentData() == "sheet_metal":
                from . import sheetmetal_component

                for part in parts:
                    sheetmetal_component.make_sheet_metal(part, self.rule_box.currentData())
            self.doc.recompute()
        except Exception as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False
        # (read before the dialog closes: finished from elsewhere, a timeline drag or another
        # command, its widgets are gone at once and the component was left inactive with a
        # "could not close the open dialog" warning)
        activate = self.activate.isChecked()
        self.cleanup()
        taskui._end_transaction(self.doc)
        self._close()
        if activate and parts:
            components.set_active(parts[-1], self.doc)
        else:
            body = components.active_body(self.doc)
            if body is not None and components.container_of(body) is not active:
                components.set_active(active, self.doc)
        refresh_panels()
        log("%s done: %s" % (self.title, ", ".join(p.Label for p in parts)))
        return True

    def cleanup(self):
        if getattr(self, "observer", None) is not None:
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass
            self.observer = None
        if getattr(self, "escape", None) is not None:
            self.escape.remove()
            self.escape = None
        super().cleanup()


def open_new_component(parent=None, use_active=True):
    """Open the New Component dialog. ``parent``: the component the new one goes into;
    with ``use_active`` the active component is the default (Fusion nests a new component
    under the active one)."""
    if not commands.finish_open_dialog():
        return None
    if App.ActiveDocument is None:
        App.newDocument("Design")
    doc = App.ActiveDocument
    if parent is None and use_active:
        parent = components.active_component(doc)
    panel = NewComponentPanel(doc, parent)
    Gui.Control.showDialog(panel)
    log("New Component: waiting for OK")
    return panel


# -- Move to Component (a small dialog for the command; the browser moves directly) ------------
class MoveToComponentPanel(taskui.Panel):
    title = tr("Move to Component")
    icon = "new_component"
    last = None

    def __init__(self, doc, objs):
        super().__init__(doc, tr("Move to Component"))
        MoveToComponentPanel.last = self
        self.objs = list(objs)
        what = QtWidgets.QLabel(", ".join(o.Label for o in self.objs))
        what.setWordWrap(True)
        self.layout.addRow(tr("Moving"), what)
        self.target = QtWidgets.QComboBox()
        self.target.setObjectName("Fission180MoveTarget")
        for label, obj in components.move_targets(doc, self.objs):
            self.target.addItem(label, obj.Name if obj is not None else "")
        self.layout.addRow(tr("Into"), self.target)
        self.finish_layout()

    def feature(self):
        return None

    def accept(self):
        self._timer.stop()
        if self.target.count() == 0:
            self.message.setText(tr("⚠ There is no component to move this into."))
            return False
        target = self.doc.getObject(self.target.currentData() or "")
        try:
            move_objects(self.doc, self.objs, target, transaction=False)
        except Exception as exc:
            self.message.setText("⚠ %s" % str(exc))
            return False
        self.cleanup()
        taskui._end_transaction(self.doc)
        self._close()
        refresh_panels()
        return True


# -- what the selection means ------------------------------------------------------------------
def _selected_units(doc):
    """Bodies and components in the selection (a face or feature counts as its body)."""
    from . import timeline_ops as ops

    found = []
    for sel in Gui.Selection.getSelectionEx():
        obj = sel.Object
        if obj.Document is not doc:
            continue
        unit = obj if (components.is_body(obj) or components.is_component(obj)) else None
        if unit is None:
            unit = ops.body_of(obj)
        if unit is not None and unit not in found:
            found.append(unit)
    return found


def activate_from_timeline(part):
    """Double-click on a component's step in the timeline: activate it (like the
    browser's double-click)."""
    activate(part, part.Document)


# -- commands -------------------------------------------------------------------------------------
class _Command:
    title = ""
    tip = ""
    icon = "new_component"

    def GetResources(self):
        return {"MenuText": self.title, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return App.ActiveDocument is not None or self.title == "New Component"


class NewComponentCommand(_Command):
    title = tr("New Component")
    tip = tr("Create a component: a container for bodies, sketches and more components")

    def Activated(self):
        try:
            open_new_component()
        except Exception as exc:
            warn("New Component failed to start: %s" % exc)


class ActivateComponentCommand(_Command):
    title = tr("Activate Component")
    tip = tr("Make the selected component the active one (new work goes there)")

    def Activated(self):
        try:
            doc = App.ActiveDocument
            units = _selected_units(doc)
            target = None
            for unit in units:
                target = components.component_of(unit)
                break
            if not units:
                commands.tell(tr("Select a component (or a body in it) to activate it."))
                return
            activate(target, doc)
        except Exception as exc:
            warn("Activate Component: %s" % exc)


class IsolateCommand(_Command):
    title = tr("Isolate")
    tip = tr("Show only the selected body or component")

    def Activated(self):
        try:
            doc = App.ActiveDocument
            units = _selected_units(doc)
            if not units:
                commands.tell(tr("Select a body or a component to isolate it."))
                return
            isolate(units[0])
            refresh_panels()
        except Exception as exc:
            warn("Isolate: %s" % exc)


class UnisolateCommand(_Command):
    title = tr("Exit Isolate")
    tip = tr("Show again what Isolate hid")

    def Activated(self):
        try:
            unisolate(App.ActiveDocument)
            refresh_panels()
        except Exception as exc:
            warn("Exit Isolate: %s" % exc)


class ComponentsFromBodiesCommand(_Command):
    title = tr("Create Components from Bodies")
    tip = tr("Put each selected body into a component of its own")

    def Activated(self):
        try:
            doc = App.ActiveDocument
            if not commands.finish_open_dialog():
                return
            bodies = [u for u in _selected_units(doc) if components.is_body(u)]
            create_from_bodies(doc, bodies)
        except Exception as exc:
            warn("Create Components from Bodies: %s" % exc)


class MoveToComponentCommand(_Command):
    title = tr("Move to Component")
    tip = tr("Move the selected bodies or components into another component")

    def Activated(self):
        try:
            doc = App.ActiveDocument
            if not commands.finish_open_dialog():
                return
            units = _selected_units(doc)
            if not units:
                commands.tell(tr("Select the bodies or components to move first."))
                return
            panel = MoveToComponentPanel(doc, units)
            Gui.Control.showDialog(panel)
        except Exception as exc:
            warn("Move to Component: %s" % exc)


COMMANDS = {
    "Fission180_NewComponent": NewComponentCommand,
    "Fission180_ActivateComponent": ActivateComponentCommand,
    "Fission180_Isolate": IsolateCommand,
    "Fission180_Unisolate": UnisolateCommand,
    "Fission180_ComponentsFromBodies": ComponentsFromBodiesCommand,
    "Fission180_MoveToComponent": MoveToComponentCommand,
}
# Double-click on a component's step in the timeline (taskui.edit_object).
EDITORS = {"App::Part": activate_from_timeline, "Fission180::Component": activate_from_timeline}
