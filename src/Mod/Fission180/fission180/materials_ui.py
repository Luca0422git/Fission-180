# SPDX-License-Identifier: LGPL-2.1-or-later
"""Manage Materials (MODIFY > Manage Materials): Fusion's Material Browser.

Two tabs, Physical and Appearance. Each lists In This Design (what the bodies are made of /
look like, with how many bodies), Favorites, the Library (by group) and the user's own (My
Materials / My Appearances), with a search box; the right side shows the selected entry
(density and the other physical values; the colour). Assign to Selection gives the selected
bodies the entry (one undo step); the star adds it to Favorites; New Material makes a material
of the user's own from the selected one with its own name and density (kept in FreeCAD's User
material library, so Physical Material lists it too); New Appearance makes a colour of the
user's own. Sources: docs/fission180/parity/misc.md. The library and assignment are
material.py / appearance.py.
"""

import json
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import appearance, appearance_library, bodies, commands, doc_epoch, log, material, ui_icon, ui_icon_path, warn
from . import transactions, turns
from .browser_core import tree_items
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items
from .find_words import fits
from .i18n import tfmt, tr

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Preferences"  # no-tr
LOOK_FAVORITES = "AppearanceFavorites"
MY_LOOKS = "MyAppearances"
PHYSICAL_VALUES = [
    ("Density", tr("Density"), "g/cm^3"),
    ("YoungsModulus", tr("Young's Modulus"), "GPa"),
    ("PoissonRatio", tr("Poisson's Ratio"), ""),
    ("YieldStrength", tr("Yield Strength"), "MPa"),
    ("UltimateTensileStrength", tr("Ultimate Tensile Strength"), "MPa"),
    ("ThermalConductivity", tr("Thermal Conductivity"), "W/m/K"),
    ("SpecificHeat", tr("Specific Heat"), "J/kg/K"),
]
_state = {"dialog": None}


# -- the user's own appearances and favourites ----------------------------------------------------
def my_looks():
    return appearance.my_looks()


def add_look(name, color_hex):
    """New Appearance: a colour of the user's own, by name. Returns the look."""
    name = (name or "").strip()
    if not name:
        raise material.MaterialError(tr("Give the new appearance a name."))
    taken = {l["label"].lower() for l in appearance.library() + my_looks()}
    if name.lower() in taken:
        raise material.MaterialError(tr("There is already an appearance called {name}.", name=name))
    color = QtGui.QColor(color_hex.strip() if color_hex else "")
    if not color.isValid():
        raise material.MaterialError(tr("The colour is a hex code such as #3a7bd5."))
    look = appearance.custom((color.redF(), color.greenF(), color.blueF()))
    look["key"] = "my:" + name
    look["label"] = name
    look["group"] = tr("My Appearances")
    looks = my_looks() + [look]
    App.ParamGet(PREFS).SetString(MY_LOOKS, json.dumps(looks))
    log("appearance %s made (%s)" % (name, color.name()))
    return look


def delete_look(key):
    looks = [l for l in my_looks() if l["key"] != key]
    App.ParamGet(PREFS).SetString(MY_LOOKS, json.dumps(looks))


def look_favorites():
    return appearance.favorites()


def set_look_favorite(key, on):
    appearance.set_favorite(key, on)


def find_look(key):
    return appearance.find_any(key)


def selected_bodies(meshes=False):
    found = []
    for sel in Gui.Selection.getSelectionEx():
        body = material.owner_of(sel.Object) if meshes else bodies.body_of(sel.Object)
        if body is not None and body not in found:
            found.append(body)
    return found


# -- the window -----------------------------------------------------------------------------------
class _Tab(QtWidgets.QWidget):
    """One tab: search, the tree on the left, details and buttons on the right."""

    def __init__(self, browser, kind):
        super().__init__()
        self.browser = browser
        self.kind = kind  # "physical" or "appearance"
        outer = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QVBoxLayout()
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180MaterialSearch_" + kind)
        self.search.setPlaceholderText(tr("Search"))
        self.search.textChanged.connect(lambda *_: self.browser.guarded(self.fill))
        left.addWidget(self.search)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180MaterialTree_" + kind)
        self.tree.setHeaderHidden(True)
        self.tree.currentItemChanged.connect(lambda *_: self.browser.guarded(self.show_selected))
        left.addWidget(self.tree, 1)
        layout_items.add_layout(outer, left, 1)
        right = QtWidgets.QVBoxLayout()
        self.title = QtWidgets.QLabel("")
        self.title.setObjectName("Fission180MaterialTitle_" + kind)
        right.addWidget(self.title)
        self.swatch = QtWidgets.QLabel("")
        self.swatch.setFixedSize(120, 60)
        right.addWidget(self.swatch)
        self.details = QtWidgets.QFormLayout()
        layout_items.add_layout(right, self.details)
        self.detail_labels = {}
        if kind == "physical":
            for prop, label, _unit in PHYSICAL_VALUES:
                value = QtWidgets.QLabel("")
                value.setObjectName("Fission180MaterialValue_" + prop)
                self.details.addRow(label, value)
                self.detail_labels[prop] = value
        right.addStretch(1)
        row = QtWidgets.QHBoxLayout()
        self.star = QtWidgets.QPushButton(tr("Add to Favorites"))
        self.star.setObjectName("Fission180MaterialFavorite_" + kind)
        self.star.clicked.connect(lambda: self.browser.guarded(self.toggle_favorite))
        self.assign = QtWidgets.QPushButton(tr("Assign to Selection"))
        self.assign.setObjectName("Fission180MaterialAssign_" + kind)
        self.assign.clicked.connect(lambda: self.browser.guarded(self.assign_selected))
        row.addWidget(self.star)
        row.addWidget(self.assign)
        layout_items.add_layout(right, row)
        row2 = QtWidgets.QHBoxLayout()
        self.new_button = QtWidgets.QPushButton(
            tr("New Material") if kind == "physical" else tr("New Appearance")
        )
        self.new_button.setObjectName("Fission180MaterialNew_" + kind)
        self.new_button.clicked.connect(lambda: self.browser.guarded(self.show_new))
        self.delete_button = QtWidgets.QPushButton(tr("Delete"))
        self.delete_button.setObjectName("Fission180MaterialDelete_" + kind)
        self.delete_button.clicked.connect(lambda: self.browser.guarded(self.delete_selected))
        row2.addWidget(self.new_button)
        row2.addWidget(self.delete_button)
        layout_items.add_layout(right, row2)
        self.new_box = QtWidgets.QGroupBox(
            tr("New Material") if kind == "physical" else tr("New Appearance")
        )
        self.new_box.setObjectName("Fission180MaterialNewBox_" + kind)
        form = QtWidgets.QFormLayout(self.new_box)
        self.new_name = QtWidgets.QLineEdit()
        self.new_name.setObjectName("Fission180MaterialNewName_" + kind)
        form.addRow(tr("Name"), self.new_name)
        self.new_value = QtWidgets.QLineEdit()
        self.new_value.setObjectName("Fission180MaterialNewValue_" + kind)
        form.addRow(tr("Density (g/cm³)") if kind == "physical" else tr("Colour"), self.new_value)
        self.wheel = None
        if kind != "physical":
            # (library-2) the colour is picked on the look editor's colour wheel; a code
            # (#3a7bd5) can still be typed by who has one
            self._build_colour(form)
        self.based_on = QtWidgets.QLabel("")
        if kind == "physical":
            form.addRow(tr("Based on"), self.based_on)
        make = QtWidgets.QPushButton(tr("Create"))
        make.setObjectName("Fission180MaterialCreate_" + kind)
        make.clicked.connect(lambda: self.browser.guarded(self.create))
        form.addRow(make)
        self.new_box.setVisible(False)
        right.addWidget(self.new_box)
        layout_items.add_layout(outer, right, 1)

    # -- New Appearance: the colour ---------------------------------------------------------
    START_COLOUR = "#3a7bd5"

    def _build_colour(self, form):
        from . import appearance_edit_ui

        self._colour_busy = False
        self.new_colour = QtGui.QColor(self.START_COLOUR)
        self.new_value.setPlaceholderText(tr("pick it on the wheel, or type a code: #3a7bd5"))
        self.wheel = appearance_edit_ui.ColourWheel()
        self.wheel.picked.connect(
            lambda hue, sat: self.browser.guarded(lambda: self._wheel_picked(hue, sat))
        )
        self.brightness = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.brightness.setObjectName("Fission180MaterialNewBrightness")
        self.brightness.setRange(0, 100)
        self.brightness.setToolTip(tr("Brightness"))
        self.brightness.valueChanged.connect(
            lambda *_: self.browser.guarded(self._brightness_changed)
        )
        self.new_swatch = QtWidgets.QLabel()
        self.new_swatch.setObjectName("Fission180MaterialNewSwatch")
        self.new_swatch.setFixedSize(44, 44)
        side = QtWidgets.QVBoxLayout()
        side.addWidget(self.new_swatch)
        side.addWidget(self.brightness)
        side.addStretch(1)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.wheel)
        layout_items.add_layout(row, side, 1)
        form.addRow(row)
        self.new_value.textChanged.connect(lambda *_: self.browser.guarded(self._code_typed))
        self._show_colour(self.new_colour, write=False)

    def _show_colour(self, color, write=True):
        """The colour of the appearance being made: on the wheel, the slider, the swatch,
        and (write) as its code in the Colour box."""
        self._colour_busy = True
        try:
            self.new_colour = QtGui.QColor(color)
            hue = color.hueF()
            self.wheel.set_hsv(hue if hue >= 0 else self.wheel.hue, color.saturationF(), 1.0)
            self.brightness.setValue(int(round(color.valueF() * 100)))
            self.new_swatch.setStyleSheet(
                "background: %s; border: 1px solid #55657a;" % color.name()
            )
            self.new_swatch.setToolTip(color.name())
            if write:
                self.new_value.setText(color.name())
        finally:
            self._colour_busy = False

    def _wheel_picked(self, hue, saturation):
        value = max(0.0, min(1.0, self.brightness.value() / 100.0))
        self._show_colour(QtGui.QColor.fromHsvF(hue, saturation, value))

    def _brightness_changed(self):
        if self._colour_busy:
            return
        value = max(0.0, min(1.0, self.brightness.value() / 100.0))
        self._show_colour(QtGui.QColor.fromHsvF(self.wheel.hue, self.wheel.saturation, value))

    def _code_typed(self):
        if self._colour_busy:
            return
        text = self.new_value.text().strip()
        color = QtGui.QColor(text) if text.startswith("#") and len(text) in (4, 7) else None
        if color is not None and color.isValid():
            self._show_colour(color, write=False)

    # -- filling ----------------------------------------------------------------------------
    def _entries(self):
        if self.kind == "physical":
            return material.available()
        return appearance.library() + my_looks()

    def _favorites(self):
        return material.favorites() if self.kind == "physical" else look_favorites()

    def _in_design(self, doc):
        """[(key, label, count)] of what the design's bodies use."""
        if doc is None:
            return []
        found = {}
        if self.kind == "physical":
            for body in bodies.solid_bodies(doc):
                key = material.key_of(body) or material.default_key()
                label, _rho = material.effective(body)
                found.setdefault(key, [label, 0])[1] += 1
        else:
            for look, users in appearance.looks_in_design(doc):
                found.setdefault(look["key"], [appearance_library.name_of(look), 0])[1] += len(users)
        return [(k, v[0], v[1]) for k, v in found.items()]

    def fill(self):
        current = self.selected_key()
        text = self.search.text()

        def asked(label):
            return fits(text, label)

        self.tree.blockSignals(True)
        try:
            self.tree.clear()
            entries = self._entries()
            by_key = {e["key"]: e for e in entries}
            doc = App.ActiveDocument
            design = QtWidgets.QTreeWidgetItem(self.tree, [tr("In This Design")])
            for key, label, count in self._in_design(doc):
                if asked(label):
                    self._leaf(design, key, tfmt("{name} ({count})", name=label, count=count))
            favorites = QtWidgets.QTreeWidgetItem(self.tree, [tr("Favorites")])
            for key in self._favorites():
                if key in by_key and asked(by_key[key]["label"]):
                    self._leaf(favorites, key, by_key[key]["label"])
            library = QtWidgets.QTreeWidgetItem(self.tree, [tr("Library")])
            groups = {}
            own = QtWidgets.QTreeWidgetItem(
                self.tree, [tr("My Materials") if self.kind == "physical" else tr("My Appearances")]
            )
            for entry in entries:
                if not asked(entry["label"]):
                    continue
                if entry["group"] in ("My Materials", "My Appearances"):
                    self._leaf(own, entry["key"], entry["label"])
                    continue
                group = groups.get(entry["group"])
                if group is None:
                    group = QtWidgets.QTreeWidgetItem(library, [entry["group"]])
                    groups[entry["group"]] = group
                self._leaf(group, entry["key"], entry["label"])
            self.tree.expandAll()
            if current:
                self.select(current)
        finally:
            self.tree.blockSignals(False)
        self.show_selected()

    def _leaf(self, parent, key, label):
        item = QtWidgets.QTreeWidgetItem(parent, [label])
        item.setToolTip(0, label)  # (longer than the list is wide in some languages)
        item.setData(0, QtCore.Qt.UserRole, key)
        return item

    def items(self, key=None, under=None):
        found = []
        for item in tree_items(self.tree):  # (no QTreeWidgetItemIterator: PySide kept every one)
            if item.data(0, QtCore.Qt.UserRole) and (
                key is None or item.data(0, QtCore.Qt.UserRole) == key
            ):
                top = item
                while top.parent() is not None:
                    top = top.parent()
                if under is None or top.text(0) == under:
                    found.append(item)
        return found

    def select(self, key, under=None):
        found = self.items(key, under)
        if found:
            self.tree.setCurrentItem(found[0])
            return found[0]
        return None

    def selected_key(self):
        item = self.tree.currentItem()
        return item.data(0, QtCore.Qt.UserRole) if item is not None else None

    def show_selected(self):
        key = self.selected_key()
        is_own = bool(key) and str(key).startswith(("user:", "my:"))
        self.assign.setEnabled(bool(key))
        self.star.setEnabled(bool(key))
        self.delete_button.setEnabled(is_own)
        if not key:
            self.title.setText("")
            self.swatch.setStyleSheet("")
            for value in self.detail_labels.values():
                value.setText("")
            return
        self.star.setText(
            tr("Remove from Favorites") if key in self._favorites() else tr("Add to Favorites")
        )
        if self.kind == "physical":
            row = material.entry(key)
            self.title.setText("<b>%s</b>" % (row["label"] if row else key))
            # (one of Fission 180's own library rows is only made in FreeCAD's library when a
            # body is made of it: its values are read from what material.py states)
            mat = None if (row or {}).get("own") else material.material_of(row)
            for prop, _label, unit in PHYSICAL_VALUES:
                if (row or {}).get("own"):
                    number = material.value_of(key, prop, unit)
                    text = "-" if number is None else material.shown_value(number, unit)
                    self.detail_labels[prop].setText(text)
                else:
                    self.detail_labels[prop].setText(_physical(mat, prop, unit))
            look = appearance.find(row["look"]) if row else None
            self.based_on.setText(row["label"] if row else "")
        else:
            look = find_look(key)
            self.title.setText("<b>%s</b>" % (look["label"] if look else key))
        if look:
            self.swatch.setStyleSheet(
                "background: %s; border: 1px solid #8a94a6;" % appearance.hex_color(look)
            )

    # -- actions ----------------------------------------------------------------------------
    def toggle_favorite(self):
        key = self.selected_key()
        if not key:
            return
        on = key not in self._favorites()
        if self.kind == "physical":
            material.set_favorite(key, on)
        else:
            set_look_favorite(key, on)
        self.fill()
        self.browser.say(tr("Added to Favorites.") if on else tr("Removed from Favorites."))

    def assign_selected(self):
        key = self.selected_key()
        if not key:
            raise material.MaterialError(tr("Pick a material first."))
        doc = App.ActiveDocument
        targets = selected_bodies(meshes=self.kind == "physical")
        if doc is None or not targets:
            raise material.MaterialError(
                tr("Select the bodies first (in the browser or the 3D view), then Assign.")
            )
        doc.openTransaction("Physical Material" if self.kind == "physical" else "Appearance")  # no-tr
        try:
            for body in targets:
                if self.kind == "physical":
                    material.assign(body, key)
                else:
                    appearance.set_body(body, find_look(key))
            doc.recompute()
        except Exception:
            transactions.close(doc, abort=True)
            raise
        transactions.close(doc)
        try:
            from . import bodies_gui

            bodies_gui.sync(doc)
        except Exception:
            pass
        if self.kind == "physical":
            label = material.entry(key)["label"]
        else:
            label = find_look(key)["label"]
        self.fill()
        self.browser.say(tfmt("{bodies}: {name}.", bodies=", ".join(b.Label for b in targets), name=label))

    def show_new(self):
        self.new_box.setVisible(True)
        self.new_name.setFocus()
        if self.kind == "physical":
            row = material.entry(self.selected_key()) if self.selected_key() else None
            if row is None:
                self.select(material.default_key())
                row = material.entry(material.default_key())
            rho = material.density_of(row["key"])
            self.based_on.setText(row["label"])
            if rho is not None and not self.new_value.text():
                self.new_value.setText("%.4g" % (rho * 1e6))

    def create(self):
        if self.kind == "physical":
            base = self.selected_key() or material.default_key()
            if str(base).startswith("user:") or material.entry(base) is None:
                base = material.default_key()
            key = material.create_user_material(self.new_name.text(), base, self.new_value.text())
            label = material.entry(key)["label"]
        else:
            # the code typed, else the colour picked on the wheel
            code = self.new_value.text().strip() or self.new_colour.name()
            look = add_look(self.new_name.text(), code)
            key, label = look["key"], look["label"]
        self.new_name.clear()
        self.new_value.clear()
        self.new_box.setVisible(False)
        self.fill()
        own = tr("My Materials") if self.kind == "physical" else tr("My Appearances")
        self.select(key, own)
        self.browser.say(tr("{name} made: it is in {group}.", name=label, group=own))

    def delete_selected(self):
        key = self.selected_key()
        if not key or not str(key).startswith(("user:", "my:")):
            raise material.MaterialError(tr("Only your own materials and appearances are deleted."))
        if self.kind == "physical":
            label = material.entry(key)["label"]
            material.delete_user_material(key)
            material.set_favorite(key, False)
        else:
            label = find_look(key)["label"]
            delete_look(key)
            set_look_favorite(key, False)
        self.fill()
        self.browser.say(tr("{name} deleted (bodies keep what they were given).", name=label))


def _physical(mat, prop, unit):
    if mat is None:
        return "-"
    try:
        if not mat.hasPhysicalProperty(prop):
            return "-"
        value = mat.getPhysicalValue(prop)
    except Exception:
        return "-"
    try:
        if unit and hasattr(value, "getValueAs"):
            return material.shown_value(float(value.getValueAs(unit)), unit)
        return "%.4g" % float(value) if not hasattr(value, "Value") else str(value)
    except Exception:
        return str(value)


class MaterialBrowser(QtWidgets.QDialog):
    last = None

    def __init__(self, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        MaterialBrowser.last = self
        self.setObjectName("Fission180MaterialBrowser")
        self.setWindowTitle(tr("Material Browser"))
        self.setWindowIcon(ui_icon("material"))
        self.resize(760, 520)
        layout = QtWidgets.QVBoxLayout(self)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setObjectName("Fission180MaterialTabs")
        self.physical = _Tab(self, "physical")
        self.appearance = _Tab(self, "appearance")
        self.tabs.addTab(self.physical, tr("Physical"))
        self.tabs.addTab(self.appearance, tr("Appearance"))
        layout.addWidget(self.tabs, 1)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180MaterialMessage")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        close = QtWidgets.QPushButton(tr("Close"))
        close.setObjectName("Fission180MaterialClose")
        close.clicked.connect(self.reject)
        row.addWidget(close)
        layout_items.add_layout(layout, row)
        self.physical.fill()
        self.appearance.fill()

    def say(self, text, ok=True):
        self.message.setStyleSheet("color: %s;" % ("#9fe0a0" if ok else "#ff8a80"))
        self.message.setText(text)

    def guarded(self, fn):
        try:
            fn()
        except material.MaterialError as exc:
            self.say(str(exc), False)
        except Exception as exc:
            warn("Manage Materials: %s" % exc)
            self.say(str(exc), False)


def show():
    dialog = _state.get("dialog")
    try:
        if dialog is not None and dialog.isVisible():
            dialog.physical.fill()
            dialog.appearance.fill()
            dialog.raise_()
            return dialog
    except RuntimeError:
        pass
    dialog = MaterialBrowser()
    _state["dialog"] = dialog

    def closed(*_):
        from . import preferences_ui

        QtCore.QTimer.singleShot(0, preferences_ui.refocus_main)

    dialog.finished.connect(closed)
    dialog.show()
    dialog.raise_()
    return dialog


class ManageMaterialsCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Manage Materials"),
            "ToolTip": tr("The physical materials and appearances: In This Design, Favorites, "
            "the library and your own"),
            "Pixmap": ui_icon_path("material"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            show()
        except Exception as exc:
            warn("Manage Materials: %s" % exc)
            commands.tell(tr("Manage Materials could not open: {error}", error=str(exc)))


COMMANDS = {"Fission180_ManageMaterials": ManageMaterialsCommand}


# -- a design opened where its own materials are missing ------------------------------------------
class _Watch:
    """Bodies made of the user's own materials keep them in the design; opened on a computer
    whose User library lacks them, they are made again (material.restore_user_materials)."""

    def slotCreatedDocument(self, doc):
        try:
            name = doc.Name
            QtCore.QTimer.singleShot(900, lambda: _restore(name))
        except Exception:
            pass


def _restore(name):
    try:
        if name not in App.listDocuments():
            return
        doc = App.getDocument(name)
        if getattr(doc, "Restoring", False) or doc_epoch.opening():
            QtCore.QTimer.singleShot(300, lambda: _restore(name))
            return
        _restore_some(name, [b.Name for b in bodies.list_bodies(doc) if getattr(b, material.USER_PROP, "")])
    except Exception as exc:
        warn("materials: %s" % exc)


WAIT_MS = 1500  # until a dialog that is open is looked at again
PIECE_S = 0.03  # so long in one turn; a material that is made takes a fifth of a second


def _restore_some(name, waiting):
    """The bodies `waiting` (their names) get their own materials again, a few in each turn. (All of them made
    in one go held the window a second, a moment after a big design was opened.)"""
    try:
        doc = App.listDocuments().get(name)
        if doc is None or not waiting:
            return
        if doc.HasPendingTransaction:  # (what is changed now goes with a Cancel, or is a step to undo)
            QtCore.QTimer.singleShot(WAIT_MS, lambda: _restore_some(name, waiting))
            return
        gdoc = Gui.getDocument(name)
        was = bool(gdoc.Modified) if gdoc is not None else False
        fixed, end = [], time.monotonic() + PIECE_S
        while waiting:
            body = doc.getObject(waiting.pop(0))
            if body is not None:
                fixed += material.restore_user_materials(doc, [body])
            if time.monotonic() >= end:
                break
        if waiting:
            turns.soon(lambda: _restore_some(name, waiting), key=("materials", name), doc=name)
        if fixed:
            if gdoc is not None and not was:
                gdoc.Modified = False  # the design is as it was saved
            log(
                "materials of %s made again in this computer's library"
                % ", ".join(b.Label for b in fixed)
            )
    except Exception as exc:
        warn("materials: %s" % exc)


_WATCH = {"observer": None}


def install_watch():
    if _WATCH["observer"] is None and App.GuiUp:
        _WATCH["observer"] = _Watch()
        App.addDocumentObserver(_WATCH["observer"])


try:
    install_watch()
except Exception as _exc:  # pragma: no cover - only without a GUI
    warn("materials watch not installed: %s" % _exc)
