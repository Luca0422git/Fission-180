# SPDX-License-Identifier: LGPL-2.1-or-later
"""Physical Material (Modify > Physical Material) with a Fusion-like dialog:

  In This Design  the materials the bodies are made of now
  Library         steels, aluminium, copper, titanium, plastics (ABS, PLA, PETG, nylon,
                  polycarbonate, acetal, acrylic...), wood, glass, with their density

Pick a material, then click bodies in the 3D view (or the browser): each click makes that
body of the material, and gives it the material's look unless it has an Appearance of its
own. Or drag a material from the list onto a body, as in Fusion. Bodies selected before the
command get the first material picked. The bodies' mass is
shown, each body with its component's name. A search box narrows the library. Library
materials cannot be changed (as in Fusion); double-click one (or right-click > Edit a Copy)
to make a material of your own from it with another density: it is listed under My
Materials from then on. OK keeps it (one undo step), Cancel / Esc puts the old materials
back. The material
is FreeCAD's own (the body's ShapeMaterial, saved in the file); Inspect and Measure read the
mass through bodies.mass(). The document side is material.py.
"""

import time

import FreeCAD as App

from . import appearance_library, bodies, bodies_gui, design_units, mass_exact, material, pointer, properties_core
from . import ui_icon_path, warn
from .bodies_panel import BodyPanel, start as _start
from .compat import QtCore, QtWidgets
from .i18n import tfmt, tjoin, tr, trn

MIME = "application/x-fission180-material"


def key_of(mime):
    """The material key carried by a drag (a row of the dialog's library), or None."""
    try:
        if mime is None or not mime.hasFormat(MIME):
            return None
        return bytes(mime.data(MIME)).decode("utf-8") or None
    except Exception:
        return None


class _MaterialList(QtWidgets.QListWidget):
    """The library; dragging a row carries its material (drop it on a body). In VR and on the
    Quest a press never starts a drag (pointer.drags_work): clicking a row still applies it."""

    def mousePressEvent(self, event):
        pointer.drags_follow_vr(self)
        super().mousePressEvent(event)

    def mimeTypes(self):
        return [MIME]

    def mimeData(self, items):
        mime = QtCore.QMimeData()
        key = items[0].data(QtCore.Qt.UserRole) if items else None
        if key:
            mime.setData(MIME, QtCore.QByteArray(str(key).encode("utf-8")))
        return mime


class _DropTaker(QtCore.QObject):
    """Event filter on the 3D view: takes a material dragged from the dialog."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            if kind not in (QtCore.QEvent.DragEnter, QtCore.QEvent.DragMove, QtCore.QEvent.Drop):
                return False
            panel = self.panel
            if panel is None or panel._closed:
                return False
            key = key_of(event.mimeData())
            if key is None:
                return False
            if kind == QtCore.QEvent.Drop:
                position = event.position().toPoint()
                QtCore.QTimer.singleShot(
                    0, lambda: panel._guarded(lambda: panel.dropped(key, position))
                )
            event.setDropAction(QtCore.Qt.CopyAction)
            event.accept()
            return True
        except Exception as exc:
            warn("material drop: %s" % exc)
            return False


class _RowDropTaker(QtCore.QObject):
    """Event filter on the browser's rows: a material dropped on a body's or a component's
    row goes to that body, or to every body of the component (Fusion drops materials onto
    browser rows too). Anything else dragged there is the browser's own business."""

    def __init__(self, panel, tree):
        super().__init__()
        self.panel = panel
        self.tree = tree

    def eventFilter(self, obj, event):
        try:
            kind = event.type()
            if kind not in (QtCore.QEvent.DragEnter, QtCore.QEvent.DragMove, QtCore.QEvent.Drop):
                return False
            panel = self.panel
            if panel is None or panel._closed:
                return False
            key = key_of(event.mimeData())
            if key is None:
                return False
            if kind == QtCore.QEvent.Drop:
                item = self.tree.itemAt(event.position().toPoint())
                node = item.data(1, QtCore.Qt.UserRole) if item is not None else None
                name = (node or {}).get("object")
                QtCore.QTimer.singleShot(
                    0, lambda: panel._guarded(lambda: panel.dropped_on_row(key, name))
                )
            event.setDropAction(QtCore.Qt.CopyAction)
            event.accept()
            return True
        except Exception as exc:
            warn("material drop: %s" % exc)
            return False


class _EnterStays(QtCore.QObject):
    """Event filter: Enter / Return in a field goes no further (the task panel would take it
    as OK and close the dialog)."""

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.KeyPress and event.key() in (
                QtCore.Qt.Key_Return,
                QtCore.Qt.Key_Enter,
            ):
                return True
        except Exception:
            pass
        return False


WEIGH_S = 0.05  # seconds of volumes in one go


class MaterialPanel(BodyPanel):
    title = tr("Physical Material")
    icon = "material"
    needs_pick = ()
    planes_aside = True  # a click on a body behind a construction plane takes the body

    def picks_bodies(self):
        """Every click takes a whole body: it lights up whole under the pointer (body_hover)."""
        return True

    def __init__(self, doc):
        self.key = None
        self.pending = []
        self.touched = []
        self._volumes = {}  # body name -> (its shape, that shape's volume): _volume
        self._listed = []  # what is weighed (_show_masses)
        self._weigher = None  # the timer that goes on with them (_show_masses)
        super().__init__(doc, tr("Physical Material"))
        self.pending = []
        for obj, _s, _p in bodies_gui.selection_entries():
            body = material.owner_of(obj)
            if obj.Document is doc and body is not None and body not in self.pending:
                self.pending.append(body)
        bodies_gui.clear_selection()
        self._fill_design()
        self._drop_widget = None
        self._install_drop()
        self.info.setText(
            tr("Pick a material, then click bodies to make them of it (or drag it onto them).")
            if not self.pending
            else tr("Pick a material for the selected bodies.")
        )

    def build_form(self):
        self.layout.addRow(QtWidgets.QLabel(tr("<b>In This Design</b>")))
        self.design = QtWidgets.QListWidget()
        self.design.setFixedHeight(90)
        self.design.itemClicked.connect(lambda item: self._guarded(lambda: self._clicked(item)))
        self.design.itemDoubleClicked.connect(
            lambda item: self._guarded(lambda: self.edit_or_copy(item.data(QtCore.Qt.UserRole)))
        )
        self.layout.addRow(self.design)
        self.layout.addRow(QtWidgets.QLabel(tr("<b>Library</b>")))
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180MaterialPanelSearch")
        self.search.setPlaceholderText(tr("Search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda *_: self._guarded(self._fill_library))
        # Enter in the search box must not reach the task panel (it would press OK).
        self._search_enter = _EnterStays()
        self.search.installEventFilter(self._search_enter)
        self.layout.addRow(self.search)
        self.library = _MaterialList()
        self.library.setObjectName("Fission180MaterialPanelLibrary")
        self.library.setMinimumHeight(240)
        self.library.setDragEnabled(True)  # Fusion: drag a material onto a body
        self.library.setDragDropMode(QtWidgets.QAbstractItemView.DragOnly)
        self.library.itemClicked.connect(lambda item: self._guarded(lambda: self._clicked(item)))
        self.library.itemDoubleClicked.connect(
            lambda item: self._guarded(lambda: self.edit_or_copy(item.data(QtCore.Qt.UserRole)))
        )
        self.library.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.library.customContextMenuRequested.connect(
            lambda pos: self._guarded(lambda: self._library_menu(pos))
        )
        self.layout.addRow(self.library)
        self.found = QtWidgets.QLabel("")
        self.found.setStyleSheet("color: #b8c7d9;")
        self.layout.addRow(self.found)
        self._fill_library()
        # Edit a Copy: library materials are read-only (Fusion), a copy gets its own density.
        self.copy_box = QtWidgets.QGroupBox(tr("Edit a Copy"))
        self.copy_box.setObjectName("Fission180MaterialCopyBox")
        form = QtWidgets.QFormLayout(self.copy_box)
        self.copy_of = QtWidgets.QLabel("")
        form.addRow(tr("Copy of"), self.copy_of)
        self.copy_name = QtWidgets.QLineEdit()
        self.copy_name.setObjectName("Fission180MaterialCopyName")
        form.addRow(tr("Name"), self.copy_name)
        self.copy_density = QtWidgets.QLineEdit()
        self.copy_density.setObjectName("Fission180MaterialCopyDensity")
        form.addRow(tr("Density (g/cm³)"), self.copy_density)
        self._copy_enter = _EnterStays()
        self.copy_name.installEventFilter(self._copy_enter)
        self.copy_density.installEventFilter(self._copy_enter)
        # (Fusion's material editor: the strength and stiffness Simulation uses)
        self.copy_values = {}
        for prop, _unit, label, _low, _high, _model, _scale in material.COPY_VALUES:
            box = QtWidgets.QLineEdit()
            box.setObjectName("Fission180MaterialCopy" + prop)
            box.installEventFilter(self._copy_enter)
            form.addRow(label, box)
            self.copy_values[prop] = box
        row = QtWidgets.QHBoxLayout()
        self.copy_create = QtWidgets.QPushButton(tr("Create"))
        self.copy_create.setObjectName("Fission180MaterialCopyCreate")
        self.copy_create.clicked.connect(lambda *_: self._guarded(self.create_copy))
        self.copy_cancel = QtWidgets.QPushButton(tr("Close"))
        self.copy_cancel.clicked.connect(lambda *_: self.copy_box.setVisible(False))
        row.addWidget(self.copy_create)
        row.addWidget(self.copy_cancel)
        form.addRow(row)
        self.copy_box.setVisible(False)
        self.copy_base = None
        self.layout.addRow(self.copy_box)
        self.chosen = QtWidgets.QLabel("")
        self.chosen.setStyleSheet("color: #b8c7d9;")
        self.layout.addRow(tr("Material"), self.chosen)
        self.masses = QtWidgets.QLabel("")
        self.masses.setWordWrap(True)
        self.masses.setStyleSheet("color: #b8c7d9;")
        self.layout.addRow(tr("Mass"), self.masses)

    def _fill_library(self):
        """The library list: every material, or the ones the search box asks for."""
        text = self.search.text().strip() if hasattr(self, "search") else ""
        rows = material.search(text)
        self.library.clear()
        for row in rows:
            rho = material.density_of(row["key"], row)  # (the row: no new scan of the list)
            label = row["label"]
            if rho is not None:
                label += "   " + material.shown_value(rho * 1e6, "g/cm^3", self.doc, 3)
            item = QtWidgets.QListWidgetItem(label)
            item.setData(QtCore.Qt.UserRole, row["key"])
            item.setToolTip(
                tr("{material} ({group}). Double-click to make a copy of your own with another density.", material=row["label"], group=row["group"])
            )
            self.library.addItem(item)
        if text and not rows:
            self.found.setText(tr('No material called "{name}". Try fewer letters.', name=text))
        else:
            self.found.setText(trn("{n} material", "{n} materials", len(rows)) if text else "")

    def _fill_design(self):
        self.design.clear()
        used = {}
        for body in _material_bodies(self.doc):
            label, _rho = material.effective(body)
            used.setdefault((material.key_of(body), label), []).append(body)
        for (key, label), found in sorted(used.items(), key=lambda kv: kv[0][1]):
            names = ", ".join(material.body_name(b) for b in found[:4])
            if len(found) > 4:
                names = trn("{bodies} and {n} more", "{bodies} and {n} more", len(found) - 4, bodies=names)
            item = QtWidgets.QListWidgetItem(tfmt("{material}  ({bodies})", material=label, bodies=names))
            item.setData(QtCore.Qt.UserRole, key or material.DEFAULT_KEY)
            self.design.addItem(item)
        self._show_masses()

    def _show_masses(self):
        """Every body with its mass. What takes longer than a moment (a big design: half a second and more)
        goes on in small pieces while the dialog can be used (_weigh)."""
        self._listed = []  # [(body, its name, its material, that one's density)]
        for body in bodies.solid_bodies(self.doc, visible_only=True):
            label, rho = material.effective(body)
            if rho is not None and bodies.has_solid(body):
                self._listed.append((body, material.body_name(body), label, rho))
        self._weigh()

    def _weigh(self):
        """The listed bodies' masses, as far as a moment goes; the rest a moment later. (The list of them is not
        made again for each piece: on a big design that took most of the moment, and each piece weighed one.)"""
        until, worked, waiting = time.monotonic() + WEIGH_S, False, 0
        rows, unit = [], design_units.length_unit(self.doc)
        for body, name, label, rho in self._listed:
            try:
                if not self._weighed(body):
                    if worked and time.monotonic() > until:
                        waiting += 1
                        continue
                    worked = True  # (one at least, each time)
                # material.mass(body), with the body's volume kept (_volume)
                mass = _mass_text(self._volume(body) * rho, unit)
                rows.append(tfmt("{body}: {mass} ({material})", body=name, mass=mass, material=label))
            except ReferenceError:
                continue  # (the body has gone since: an undo)
        if waiting:
            rows.append(trn("{n} more: being worked out...", "{n} more: being worked out...", waiting))
            if self._weigher is None:
                self._weigher = QtCore.QTimer(self.masses)
                self._weigher.setSingleShot(True)
                self._weigher.timeout.connect(lambda: self._closed or self._guarded(self._weigh))
            self._weigher.start(0)
        self.masses.setText(tjoin("\n", rows))

    def _weighed(self, body):
        kept = self._volumes.get(body.Name)
        return kept is not None and kept[0].isEqual(body.Shape)

    def _volume(self, body):
        """body.Shape.Volume, worked out once while the dialog is open: giving a material
        never changes a shape, and adding up the volume of every body again on every click
        took 0.8 s on a robot of 298 bodies. A shape that changed is measured again."""
        shape = body.Shape
        kept = self._volumes.get(body.Name)
        if kept is not None and kept[0].isEqual(shape):
            return kept[1]
        volume = mass_exact.volume(shape)
        self._volumes[body.Name] = (shape, volume)
        return volume

    def item_for(self, label):
        """The library row of the material called `label`, among the ones listed now."""
        for i in range(self.library.count()):
            item = self.library.item(i)
            if material.entry(item.data(QtCore.Qt.UserRole))["label"] == label:
                return item
        return None

    # -- a copy of a library material with its own density ------------------------------------
    def _library_menu(self, pos):
        item = self.library.itemAt(pos)
        if item is None:
            return
        key = item.data(QtCore.Qt.UserRole)
        menu = QtWidgets.QMenu(self.library)
        menu.setObjectName("Fission180MaterialMenu")
        if (material.entry(key) or {}).get("uuid"):  # one of the user's own: editable
            menu.addAction(tr("Edit"), lambda: self._guarded(lambda: self.edit_own(key)))
        menu.addAction(tr("Edit a Copy"), lambda: self._guarded(lambda: self.edit_copy(key)))
        menu.exec(self.library.viewport().mapToGlobal(pos))

    def edit_or_copy(self, key):
        """Double-click: a material of the user's own is edited in place (Fusion edits the
        design's material); a library one is read-only, so a copy is offered."""
        if (material.entry(key) or {}).get("uuid"):
            self.edit_own(key)
        else:
            self.edit_copy(key)

    def edit_own(self, key):
        """Edit a material of the user's own: its density and values change on every body
        made of it (Apply)."""
        row = material.entry(key)
        if row is None or not row.get("uuid"):
            return
        self.edit_copy(key)
        self.copy_mode = "edit"
        self.copy_box.setTitle(tr("Edit"))
        self.copy_of.setText(row["label"])
        self.copy_name.setText(row["label"])
        self.copy_name.setReadOnly(True)
        self.copy_create.setText(tr("Apply"))
        self.info.setText(
            tr("{material} is one of your own materials: what you change here changes on every body made "
            "of it (one undo step). Apply.", material=row["label"])
        )

    def edit_copy(self, key):
        row = material.entry(key)
        if row is None:
            return
        self.copy_mode = "copy"
        self.copy_box.setTitle(tr("Edit a Copy"))
        self.copy_name.setReadOnly(False)
        self.copy_create.setText(tr("Create"))
        self.copy_base = key
        self.copy_of.setText(row["label"])
        taken = material.taken_names()
        name, number = "%s (1)" % row["label"], 1
        while name.lower() in taken:
            number += 1
            name = "%s (%d)" % (row["label"], number)  # stays-english (a name of its own)
        self.copy_name.setText(name)
        rho = material.density_of(key)
        self.copy_density.setText("%.4g" % (rho * 1e6) if rho is not None else "")
        for prop, *_rest in material.COPY_VALUES:
            value = material.box_value(key, prop)
            self.copy_values[prop].setText("%.6g" % value if value is not None else "")
        self.copy_box.setVisible(True)
        self.message.setText("")
        self.info.setText(
            tr("Library materials cannot be changed. Give the copy a name, a density and, for "
            "Simulation, its stiffness, strength and thermal values, then Create.")
        )
        self.copy_density.setFocus()
        self.copy_density.selectAll()

    def create_copy(self):
        if getattr(self, "copy_mode", "copy") == "edit":
            self.apply_edit()
            return
        base = self.copy_base
        row = material.entry(base) if base else None
        if row is None:
            return
        if row.get("uuid"):  # a copy of one of the user's own: built on what that was built on
            base = row.get("base") or material.DEFAULT_KEY
        try:
            key = material.create_user_material(
                self.copy_name.text(),
                base,
                self.copy_density.text(),
                {prop: box.text() for prop, box in self.copy_values.items()},
            )
        except material.MaterialError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return
        self.message.setText("")
        self.copy_box.setVisible(False)
        self.search.clear()
        self._fill_library()
        made = material.entry(key)
        item = self.item_for(made["label"])
        if item is not None:
            self.library.setCurrentItem(item)
            self.library.scrollToItem(item)
            self._clicked(item)
        self.note.setText(tr("{material} made: it is under My Materials", material=made["label"]))

    def after_close(self, ok):
        super().after_close(ok)
        if not ok:  # cancelled: an Edit made in it is undone with it, its card too
            try:
                material.cards_follow_undo(self.doc)
            except Exception as exc:
                warn("Physical Material: %s" % exc)

    def apply_edit(self):
        key = self.copy_base
        row = material.entry(key) if key else None
        if row is None:
            return
        try:
            changed = material.update_user_material(
                key,
                self.copy_density.text(),
                {prop: box.text() for prop, box in self.copy_values.items()},
                dialog_doc=self.doc,
            )
        except material.MaterialError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return
        self.message.setText("")
        self.copy_box.setVisible(False)
        self._fill_library()
        try:
            self._fill_design()
        except Exception:
            pass
        self._show_masses()
        self.note.setText(
            trn(
                "{material} changed: {n} body made of it",
                "{material} changed: {n} bodies made of it",
                len(changed),
                material=row["label"],
            )
        )

    def _clicked(self, item):
        key = item.data(QtCore.Qt.UserRole)
        row = material.entry(key)
        if row is None:
            return
        self.key = key
        self.chosen.setText(row["label"])
        self.info.setText(tr("Click bodies to make them of {material}.", material=row["label"]))
        if self.pending:
            pending, self.pending = self.pending, []
            for body in pending:
                self._give(body)

    def picked(self, obj, short, point):
        body = material.owner_of(obj)
        if body is None:
            return
        if self.key is None:
            if body not in self.pending:
                self.pending.append(body)
            self.message.setText(tr("Pick a material first, then click."))
            return
        self.message.setText("")
        self._give(body)

    def _give(self, body):
        try:
            material.assign(body, self.key)
        except material.MaterialError as exc:
            self.message.setText("⚠ %s" % str(exc))
            return
        if body not in self.touched:
            self.touched.append(body)
        try:
            from . import appearance

            if bodies.is_body(body):  # (a mesh body keeps its own colour)
                appearance.apply(body, force=True)
        except Exception as exc:
            warn("appearance: %s" % exc)
        self._fill_design()
        values = {"body": material.body_name(body), "material": material.entry(self.key)["label"]}
        text = tfmt("{body}: {material}", **values)
        try:
            from . import appearance

            own = appearance.get(body).get("body")
            if own:
                look = appearance_library.name_of(own)
                text = tr("{body}: {material} (it keeps its Appearance, {look})", look=look, **values)
        except Exception:
            pass
        self.note.setText(text)

    # -- drag and drop -------------------------------------------------------------------------
    def _install_drop(self):
        try:
            from .appearance_ui import _gl_widget

            widget = _gl_widget()
            if widget is None:
                return
            self._drop_widget = widget
            self._drop_filter = _DropTaker(self)
            self._drop_accepted = widget.acceptDrops()
            widget.setAcceptDrops(True)
            widget.installEventFilter(self._drop_filter)
        except Exception as exc:
            warn("material drag and drop unavailable: %s" % exc)
        self._row_filter = None
        try:  # the browser's rows take a material too
            from . import browser_ui

            tree = browser_ui.widget()
            if tree is not None:
                self._row_tree = tree
                self._row_accepted = tree.viewport().acceptDrops()
                tree.viewport().setAcceptDrops(True)
                self._row_filter = _RowDropTaker(self, tree)
                tree.viewport().installEventFilter(self._row_filter)
        except Exception as exc:
            warn("material: no drop on the browser's rows (%s)" % exc)

    def remove_handles(self):
        widget = getattr(self, "_drop_widget", None)
        if widget is not None:
            try:
                widget.removeEventFilter(self._drop_filter)
                widget.setAcceptDrops(self._drop_accepted)
            except Exception:
                pass
            self._drop_widget = None
        if getattr(self, "_row_filter", None) is not None:
            try:
                self._row_tree.viewport().removeEventFilter(self._row_filter)
                self._row_tree.viewport().setAcceptDrops(self._row_accepted)
            except Exception:
                pass
            self._row_filter = None

    def dropped_on_row(self, key, name):
        """A material dropped on a browser row: its body is made of it, or every body of
        its component."""
        from . import components

        row = material.entry(key)
        if row is None:
            return False
        obj = self.doc.getObject(name) if name else None
        if components.is_component(obj):
            targets = components.bodies_in(self.doc, obj, recursive=True)
        else:
            body = material.owner_of(obj)
            targets = [body] if body is not None else []
        if not targets:
            self.message.setText(
                tr("⚠ Drop the material on a body's or a component's row (or on the part in the "
                "3D view): that row has no body.")
            )
            return False
        self.key = key
        self.chosen.setText(row["label"])
        self.message.setText("")
        for body in targets:
            self._give(body)
        if components.is_component(obj):
            count = len(targets)
            self.note.setText(
                trn(
                    "{component}: {material} on {n} body",
                    "{component}: {material} on {n} bodies",
                    count,
                    component=obj.Label,
                    material=row["label"],
                )
            )
        return True

    def dropped(self, key, position):
        """A material dropped at widget pixel `position`: the body there is made of it."""
        widget = self._drop_widget
        row = material.entry(key)
        if widget is None or row is None:
            return False
        ratio = widget.devicePixelRatioF()
        info = self.view.getObjectInfo(
            (position.x() * ratio, (widget.height() - position.y()) * ratio)
        )
        obj = self.doc.getObject(info["Object"]) if info and info.get("Object") else None
        body = material.owner_of(obj)
        if body is None:
            self.message.setText(tr("⚠ Drop the material on a body: nothing was there."))
            return False
        self.key = key
        self.chosen.setText(row["label"])
        self.message.setText("")
        self._give(body)
        return True


def _mass_text(kg, unit="mm"):
    """As Properties writes it: pounds in an inch or foot design (it said grams here)."""
    if unit in ("in", "ft"):
        return properties_core.mass_text(kg, unit)
    if kg >= 1.0:
        return "%.3f kg" % kg
    return "%.2f g" % (kg * 1000.0)


class MaterialCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Physical Material"),
            "ToolTip": tr("Say what bodies are made of (steel, aluminium, plastics...): their "
            "mass and look follow"),
            "Pixmap": ui_icon_path("material"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            _start(MaterialPanel)
        except Exception as exc:
            warn("Physical Material could not start: %s" % exc)


COMMANDS = {"Fission180_PhysicalMaterial": MaterialCommand}


def _material_bodies(doc):
    """The bodies whose materials the dialog lists: solids and surface bodies (a surface
    body has a material and a look too, only no mass; surface-4)."""
    found = list(bodies.solid_bodies(doc)) + material.meshes(doc)
    try:
        from . import surface

        found += [b for b in surface.surface_bodies(doc) if b not in found]
    except Exception:
        pass
    return found
