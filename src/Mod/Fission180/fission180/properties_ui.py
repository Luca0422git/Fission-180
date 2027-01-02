# SPDX-License-Identifier: LGPL-2.1-or-later
"""Properties (Fusion: right-click a component or a body > Properties): what the selected
components and bodies weigh and measure.

  General         Part Number, Part Name, Description of the one component selected: typed
                  here, stored on the component (an occurrence: on its original; a
                  mirrored component is a part of its own: on itself), one undo step each.
                  The drawing's parts list shows the Part Number and the Description
                  (instances.part_number, Label2).
  Physical        Area, Density, Mass, Volume, Physical Material, Appearance
  Bounding Box    Length (along X), Width (Y), Height (Z)
  Center of Mass  X, Y, Z in the design
  Moment of Inertia at Center of Mass / at Origin   Ixx, Ixy, Ixz, Iyy, Iyz, Izz

A component counts every body in it (and in the components inside it), each with its own
physical material; nothing selected means the whole design, as Properties of Fusion's top
component. Lengths are in the design's units. Copy to Clipboard copies the list as text.
The dialog floats (work goes on behind it) and follows the selection: click another body
or component while it is open. The numbers are properties_core.py.

What a body comes to is kept while the body and its place stay the same: every dialog that opens
or closes clears the selection, and the list then shows the whole design again (a design of a
hundred bodies was measured anew each time, seconds with the window standing still). What is not
known yet is measured in short pieces while the window lives; the list says how far it is. Whoever
asks for the numbers in the program (a test, Copy to Clipboard) gets them when all are there.
"""

import time

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, components, log, ui_icon_path, warn
from . import transactions
from . import properties_core as core
from .compat import QtCore, QtWidgets
from . import layout_items
from .i18n import known_text, shown, tfmt, tr, trn

_STATE = {"dialog": None}
NUMBER_PROP = "Fission180PartNumber"  # on a component: its Part Number ("" = its name)
FIELDS = (("number", tr("Part Number")), ("name", tr("Part Name")), ("description", tr("Description")))


def subject_of_selection(doc):
    """The one component Properties is about: the selected component (its original when an
    occurrence is selected), or None when nothing, a body or several things are selected."""
    try:
        selected = [sel.Object for sel in Gui.Selection.getSelectionEx(doc.Name)]
    except Exception:
        return None
    if len(selected) != 1:
        return None
    return subject_of(selected[0])


def subject_of(obj):
    """The component whose General properties show for a selected component: an
    occurrence's original (the same part), a mirrored component itself (the other hand: a
    part of its own, as in Fusion; it showed and changed its original's). None for what is
    no component."""
    if not components.is_component(obj):
        return None
    part = obj
    try:
        from . import instances

        if instances.is_instance(part) and not instances.is_mirrored(part):
            part = instances.source_of(part) or part
        elif instances.is_nested_holder(part) and instances.mirror_around(part) is None:
            part = components.stands_for(part)  # a row inside a copy: the original's part
    except Exception:
        pass
    return part


def part_number(part):
    """A component's Part Number: the one given in Properties, else its name (Fusion starts
    a component's part number as its name); a mirrored component's own (instances.py)."""
    try:
        from . import instances

        return instances.part_number(part)
    except Exception:
        return (getattr(part, NUMBER_PROP, "") or "").strip() or part.Label


def _default_number(part):
    """The Part Number a component has while none is typed."""
    try:
        from . import instances

        return instances.default_part_number(part)
    except Exception:
        return part.Label


def general_of(part):
    """{"number", "name", "description"} of a component."""
    return {
        "number": part_number(part),
        "name": part.Label,
        "description": getattr(part, "Label2", "") or "",
    }


def set_general(part, key, text):
    """Change a component's Part Number, Part Name or Description (one undo step). Returns
    what it is now. Raises ValueError with what to do when the text cannot be taken."""
    text = (text or "").strip()
    doc = part.Document
    now = general_of(part)
    if key not in now:
        raise ValueError("Unknown property %r." % (key,))  # no-tr
    if text == now[key]:
        return now[key]
    if key == "name":
        if not text:
            raise ValueError(tr("A component needs a name: the old one is kept."))
        components.rename(doc, part, text)
        return general_of(part)[key]
    doc.openTransaction("Properties")
    try:
        if key == "number":
            if NUMBER_PROP not in part.PropertiesList:
                part.addProperty("App::PropertyString", NUMBER_PROP, "Fission180", "Part number", 4)
            # the name itself (or nothing) means "as the name": it follows a rename again
            # (a mirrored component's: its original's with " (Mirror)")
            setattr(part, NUMBER_PROP, "" if text in ("", _default_number(part)) else text)
        else:
            part.Label2 = text
        transactions.close(doc)
    except Exception:
        transactions.close(doc, abort=True)
        raise
    return general_of(part)[key]


def _unit(doc):
    try:
        from . import browser_core

        return browser_core.doc_length_unit(doc)
    except Exception:
        return "mm"


def targets_of_selection(doc):
    """(title, bodies) of what Properties is asked about: the selected components (with all
    their bodies) and bodies; the whole design when nothing of the kind is selected."""
    found, names = [], []
    try:
        selection = Gui.Selection.getSelectionEx(doc.Name) if doc is not None else []
    except Exception:
        selection = []
    for sel in selection:
        obj = sel.Object
        if components.is_component(obj):
            inside = components.bodies_in(doc, obj, recursive=True)
            names.append(obj.Label)
        else:
            body = _mesh_body(obj) or bodies.body_of(obj)
            inside = [body] if body is not None else []
            if body is not None and _is_mesh(body):
                names.append(body.Label)
            elif body is not None:
                from . import material

                names.append(material.body_name(body))
        for body in inside:
            if body not in found:
                found.append(body)
    if not names:
        return doc.Label, list(bodies.present_bodies(doc))
    title = names[0] if len(names) == 1 else tr("{name} and {count} more", name=names[0], count=len(names) - 1)
    return title, found


def _is_mesh(obj):
    from . import mesh

    return mesh.is_mesh(obj)


def _mesh_body(obj):
    """The mesh body a selected mesh step belongs to (its newest step), None for others."""
    from . import surface_analysis

    return surface_analysis._mesh_end(obj) if _is_mesh(obj) else None


def _measure_mesh(obj):
    """measure() of a mesh body: its closed triangles hold a volume, with the material's
    density a mass (Autodesk help, "Mesh properties reference": Area, Density, Mass, Volume).
    An open mesh holds nothing."""
    from . import material, measure_mesh
    from . import measure as rules

    e = rules.entity(obj, "", whole_body=True)
    found = measure_mesh.mass_properties(e.triangles) if e.closed else None
    if found is None:
        return []
    rho = material.effective(obj)[1]
    return [dict(found, mass=None if rho is None else found["volume"] * rho)]


def mesh_analysis(obj):
    """[("Mesh Analysis", rows)] of a mesh body: is it closed, do its faces all look the same
    way, and outward (Fusion's Properties lists these three)."""
    from . import mesh

    info = mesh.analyze(obj.Mesh)
    closed = bool(info.get("closed"))
    good = closed and not info.get("inside_out") and not info.get("flat")
    answers = (
        (tr("Closed", about="a mesh without holes"), closed),
        (tr("Oriented", about="a mesh whose faces all look the same way"), not info.get("flipped")),
        (tr("Positive Volume"), good),
    )
    return [(tr("Mesh Analysis"), [(name, tr("Yes") if yes else tr("No")) for name, yes in answers])]


_MEASURED = {}  # (design, body) -> (the body where it stands, its solids without a mass)
MEASURED_KEPT = 4096  # bodies


def measure(body):
    """[solid dict] (properties_core.combine) of a body's solids, in design coordinates."""
    steps = measure_steps(body)
    while True:
        try:
            next(steps)
        except StopIteration as end:
            return end.value


def measure_steps(body):
    """measure() in short pieces (a generator that returns the list): the window can live in between."""
    from . import material

    if _is_mesh(body):
        return _measure_mesh(body)
    try:
        if not bodies.has_solid(body):
            return []
        _label, rho = material.effective(body)
        key, stands = (body.Document.Name, body.Name), bodies.placed_shape(body)
        kept = _MEASURED.get(key)
        # (the same body at the same place gives the same shape: placed_shape; every step computed gives another)
        if kept is None or not kept[0].isEqual(stands):
            # (all of it from the shapes as they are now: the design may change between two pieces, and an
            # Undo brings the very same shape back)
            shape = bodies.global_shape(body, copy=False)
            solids = yield from _solids_steps(shape)
            kept = (stands, solids)
            _keep(key, kept)
    except Exception:
        return []
    _stands, solids = kept
    total = sum(s["volume"] for s in solids)
    known = rho is not None and total > 0
    return [dict(s, mass=s["volume"] * rho if known else None) for s in solids if s.get("box")]  # (as material.mass)


def _keep(key, kept):
    _MEASURED.pop(key, None)
    there = App.listDocuments()
    for gone in [k for k in _MEASURED if k[0] not in there]:
        _MEASURED.pop(gone)  # (a closed design's shapes are let go)
    while len(_MEASURED) >= MEASURED_KEPT:
        _MEASURED.pop(next(iter(_MEASURED)))
    _MEASURED[key] = kept


def _solids_steps(shape):
    """The solids of a body's shape, without a mass; one that cannot be measured has no "box"."""
    from . import mass_exact
    from .ai import geometry_facts

    yield
    yield from mass_exact.read_ahead(shape)
    out = []
    for solid in shape.Solids:
        # (exact for free-form solids: OpenCASCADE's default measuring was 1e-4 to 3e-4 off
        # on a spline wall, Luca's NREAL benchmark; mass_exact)
        props = mass_exact.solid_properties(solid)
        yield
        found = {"volume": props["volume"], "area": props["area"], "center": tuple(props["center"])}
        found["inertia"] = props["inertia"]
        try:
            if props["volume"] > 0:
                # (FreeCAD's quick BoundBox is that of the triangles on the screen: a cylinder of
                # 20 mm read 19.85 wide; round a spline wall it is that of its control points)
                box = geometry_facts.tight_box(solid)
                found["box"] = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
        except Exception:
            pass
        out.append(found)
        yield
    return out


def _one(values):
    values = [v for v in values if v]
    if not values:
        return ""
    return known_text(values[0]) if len(set(values)) == 1 else tr("Various")


def _used_up(doc):
    try:
        return set(bodies.consumed(doc))
    except Exception:
        return set()


def gather(doc, found):
    """(result, material name, appearance name, bodies counted) for a list of bodies. Bodies
    a Combine used up, and bodies without a solid, do not count."""
    from . import appearance, material

    used = _used_up(doc)
    solids, materials, looks, counted = [], [], [], []
    for body in found:
        if body.Name in used:
            continue
        measured = measure(body)
        if not measured:
            continue
        counted.append(body)
        solids += measured
        try:
            materials.append(material.effective(body)[0])
        except Exception:
            pass
        try:
            looks.append(appearance.shown_look(body)["label"])
        except Exception:
            pass
    return core.combine(solids), _one(materials), _one(looks), counted


# (seconds this thread worked: a machine busy with something else does not cut a small design in pieces)
FIRST_S = 0.25  # measuring goes on so long at once when the list is asked for (most designs are done then)
PIECE_S = 0.04  # ... and so long each time after that,
REST_MS = 5  # ... with so much for the window in between


def _all_there(name):
    """A number of the dialog: asked for while bodies are still being measured, it waits for them."""
    kept = "_" + name  # (a plain attribute: the __dict__ of a Qt object is another one than its attributes')

    def get(self):
        self.complete()
        return getattr(self, kept, None)

    def put(self, value):
        setattr(self, kept, value)

    return property(get, put)


class PropertiesDialog(QtWidgets.QDialog):
    values, counted, result, sections = (_all_there(n) for n in ("values", "counted", "result", "sections"))

    def __init__(self, doc):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180Properties")
        self.setWindowTitle(tr("Properties"))
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.Tool)
        self.doc = doc
        self.values = {}  # (section, name) -> the text shown (tests)
        self.counted = []
        self.result = None
        self._waiting = None  # what is still to be measured: the bodies' measure_steps
        self._said = False
        layout = QtWidgets.QVBoxLayout(self)
        self.title = QtWidgets.QLabel("")
        self.title.setObjectName("Fission180PropertiesTitle")
        layout.addWidget(self.title)
        self.subject = None  # the one component the General fields are about
        self.general = QtWidgets.QGroupBox(tr("General"))
        self.general.setObjectName("Fission180PropertiesGeneral")
        form = QtWidgets.QFormLayout(self.general)
        self.fields = {}
        for key, label in FIELDS:
            edit = QtWidgets.QLineEdit()
            edit.setObjectName("Fission180Properties_%s" % key)
            edit.editingFinished.connect(lambda k=key: self._guarded(lambda: self._field_edited(k)))
            form.addRow(label, edit)
            self.fields[key] = edit
        layout.addWidget(self.general)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180PropertiesTree")
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setMinimumSize(420, 420)
        layout.addWidget(self.tree, 1)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180PropertiesMessage")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #b8c7d9;")
        layout.addWidget(self.message)
        row = QtWidgets.QHBoxLayout()
        self.copy = QtWidgets.QPushButton(tr("Copy to Clipboard"))
        # (Enter in a General field commits that field: it must not press a button too)
        self.copy.setAutoDefault(False)
        self.copy.setObjectName("Fission180PropertiesCopy")
        self.copy.clicked.connect(lambda *_: self._guarded(self.copy_text))
        row.addWidget(self.copy)
        row.addStretch(1)
        close = QtWidgets.QPushButton(tr("Close"))
        close.setAutoDefault(False)
        close.setObjectName("Fission180PropertiesClose")
        close.clicked.connect(self.close)
        self.close_button = close
        row.addWidget(close)
        layout_items.add_layout(layout, row)
        self.sections = []
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(lambda: self._guarded(self.fill))
        self._measurer = QtCore.QTimer(self)
        self._measurer.setSingleShot(True)
        self._measurer.setInterval(REST_MS)
        self._measurer.timeout.connect(lambda: self._guarded(self._measure_on))
        panel = self

        class Observer:
            def addSelection(self, *args):
                panel._timer.start()

            def removeSelection(self, *args):
                panel._timer.start()

            def setSelection(self, *args):
                panel._timer.start()

            def clearSelection(self, *args):
                panel._timer.start()

        self._observer = Observer()
        self._watching = False
        self.fill()

    def showEvent(self, event):
        # (the selection is followed only while the list is on screen: a dialog closed by
        # Esc or by another window's reject() is hidden, not destroyed)
        if not self._watching:
            Gui.Selection.addObserver(self._observer)
            self._watching = True
            if self._waiting is not None:
                self._measurer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self._unwatch()
        super().hideEvent(event)

    def _unwatch(self):
        if self._watching:
            self._watching = False
            try:
                Gui.Selection.removeObserver(self._observer)
            except Exception:
                pass
            self._timer.stop()
            self._measurer.stop()

    def _guarded(self, fn):
        try:
            fn()
        except Exception as exc:
            warn("Properties: %s" % exc)

    def fill(self):
        doc = self.doc
        self._measurer.stop()
        self._waiting = None
        if self._gone():
            self.close()
            return
        title, found = targets_of_selection(doc)
        used = _used_up(doc)
        self._waiting = [measure_steps(body) for body in found if body.Name not in used]
        self._begun = len(self._waiting)
        if self._measure(FIRST_S):
            self._show(title, found)
            return
        self.name = title
        self._fill_general(doc, title, listed=False)
        self.title.setText("<b>%s</b>" % title)
        self.tree.clear()  # (what stood there was measured for something else)
        self.copy.setEnabled(False)
        self._tell_how_far()
        self._measurer.start()

    def _gone(self):
        try:
            return self.doc is None or self.doc.Name not in App.listDocuments()
        except Exception:
            return True  # (the design was closed under the dialog)

    def _measure(self, seconds=None):
        """Goes on measuring what waits, about so long; True when all is there."""
        until = None if seconds is None else time.thread_time() + seconds
        while self._waiting:
            try:
                for _piece in self._waiting[0]:
                    if until is not None and time.thread_time() > until:
                        return False
            except Exception as exc:  # (a body deleted meanwhile: gather() leaves it out)
                warn("Properties: %s" % exc)
            self._waiting.pop(0)
        self._waiting = None
        return True

    def _measure_on(self):
        if self._waiting is None:
            return
        if self._gone():
            self.close()
        elif self._measure(PIECE_S):
            self._show(*targets_of_selection(self.doc))
        else:
            self._tell_how_far()
            self._measurer.start()

    def _tell_how_far(self):
        self.message.setText(tr("Measuring: {done} of {count} bodies.", done=self._begun - len(self._waiting), count=self._begun))

    def complete(self):
        """Measures what is still missing and shows it, however long it takes."""
        if self._waiting is None:
            return
        self._measurer.stop()
        self._measure()
        if not self._gone():
            self._show(*targets_of_selection(self.doc))

    def _show(self, title, found):
        doc = self.doc
        result, material_name, look_name, counted = gather(doc, found)
        self.copy.setEnabled(True)
        self.result, self.counted = result, counted
        unit = _unit(doc)
        only = found[0] if len(found) == 1 and _is_mesh(found[0]) else None
        if only is not None and not counted:  # an open mesh: its area is all there is
            from . import measure as rules

            row = dict((n, v) for n, v, _q in rules.properties(rules.entity(only, "", None, True)))
            result = dict(result, area=row.get("Area", 0.0))
        self.sections = core.rows(result, unit, material_name, look_name)
        if only is not None:
            self.sections += mesh_analysis(only)
        self._fill_general(doc, title)
        count = len(counted)
        self.name = title
        self.title.setText(
            trn("<b>{title}</b> &nbsp; {n} body", "<b>{title}</b> &nbsp; {n} bodies", count, title=title)
        )
        self.values = {}
        self.tree.clear()
        for section, entries in self.sections:
            if section == "General":
                continue  # (shown in the fields above the list; part of the copied text)
            top = QtWidgets.QTreeWidgetItem(self.tree, [core.pretty(section), ""])
            font = top.font(0)
            font.setBold(True)
            top.setFont(0, font)
            for name, text in entries:
                row = QtWidgets.QTreeWidgetItem(top, [name, core.pretty(text)])
                row.setToolTip(1, core.pretty(text))  # (a long name of a material)
                self.values[(section.split(" (")[0], name)] = text
        self.tree.expandAll()
        self.tree.resizeColumnToContents(0)
        need = self.tree.columnWidth(0) + self.tree.sizeHintForColumn(1) + 24
        self.tree.setMinimumWidth(max(420, min(need, 640)))  # (a material's name in full)
        if only is not None and not counted:
            self.message.setText(
                tr("This mesh is open, so it holds no volume. MESH > Repair closes its holes.")
            )
        elif not counted:
            self.message.setText(
                tr("Nothing here has a solid yet. Select a body or a component with a solid body "
                "(in the browser or the 3D view): the list follows the selection.")
            )
        elif result["mass"] is None:
            self.message.setText(tr("A body's material has no density: no mass can be given."))
        else:
            names = ", ".join(_name(b) for b in counted[:6])
            if len(counted) > 6:
                self.message.setText(
                    tr("Counted: {names} and {count} more.", names=names, count=len(counted) - 6)
                )
            else:
                self.message.setText(tr("Counted: {names}.", names=names))
        if not self._said:
            self._said = True
            log("Properties of %s: %d bodies" % (title, count))

    def _fill_general(self, doc, title, listed=True):
        """The General fields: the one selected component's, to edit; else what is shown
        (the design's or the selection's name), greyed, with why. `listed`: the text to copy
        begins with them (not while the bodies are still being measured)."""
        part = self.subject = subject_of_selection(doc)
        if part is not None:
            shown = general_of(part)
            tip = tr("Type and press Enter: stored on the component {name}", name=part.Label)
        else:
            shown = {"number": title, "name": title, "description": ""}
            tip = tr("Select one component (in the browser) to give it a part number or a description")
        self.general_values = dict(shown)
        for key, _label in FIELDS:
            edit = self.fields[key]
            edit.blockSignals(True)
            try:
                if not edit.hasFocus() or part is None:
                    edit.setText(shown[key])
                edit.setEnabled(part is not None)
                edit.setToolTip(tip)
            finally:
                edit.blockSignals(False)
        if part is not None and listed:
            self.sections = [(tr("General"), [(label, shown[key]) for key, label in FIELDS])] + list(
                self.sections
            )

    def _field_edited(self, key):
        part = self.subject
        edit = self.fields[key]
        try:
            alive = part is not None and part.Document is not None
        except Exception:
            alive = False
        if not alive:
            return
        text = edit.text()
        if text.strip() == general_of(part)[key]:
            return
        label = dict(FIELDS)[key]
        try:
            now = set_general(part, key, text)
        except ValueError as exc:
            edit.setText(general_of(part)[key])
            self.message.setText("⚠ " + str(exc))
            return
        edit.setText(now)
        log("Properties: %s of %s is %s" % (label, part.Label, now or "(empty)"))
        self.fill()
        self.message.setText(tfmt("{name}: {value}.", name=label, value=now or tr("(empty)")))

    def value(self, section, name):
        if section == "General":
            key = {label: k for k, label in FIELDS}.get(name)
            return self.general_values.get(key) if key else None
        return self.values.get((section, name))

    def copy_text(self):
        text = core.as_text(tr("Properties of {name}", name=self.name), self.sections)
        QtWidgets.QApplication.clipboard().setText(shown(text))
        self.message.setText(tr("Copied to the clipboard."))
        return text

    def closeEvent(self, event):
        self._unwatch()
        if _STATE.get("dialog") is self:
            _STATE["dialog"] = None
        try:
            from . import preferences_ui

            QtCore.QTimer.singleShot(0, preferences_ui.refocus_main)
        except Exception:
            pass
        super().closeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)


def _name(body):
    from . import material

    if _is_mesh(body):
        return body.Label
    return material.body_name(body)


def dialog():
    """The open Properties dialog, or None (tests)."""
    found = _STATE.get("dialog")
    try:
        return found if found is not None and found.isVisible() else None
    except RuntimeError:
        return None


def show():
    doc = App.ActiveDocument
    if doc is None:
        commands.tell(tr("Open or start a design first: Properties measures its bodies."))
        return None
    old = dialog()
    if old is not None:
        if old.doc is doc:
            old.fill()
            old.raise_()
            return old
        old.close()
    made = PropertiesDialog(doc)
    _STATE["dialog"] = made
    made.show()
    made.raise_()
    return made


class PropertiesCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Properties"),
            "ToolTip": tr("Mass, volume, area, density, centre of mass and size of the selected "
            "bodies and components (the whole design when nothing is selected)"),
            "Pixmap": ui_icon_path("material"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            show()
        except Exception as exc:
            warn("Properties: %s" % exc)
            commands.tell(tr("Properties could not open: {error}", error=str(exc)))


COMMANDS = {"Fission180_Properties": PropertiesCommand}
