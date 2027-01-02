# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Tool Library (MANUFACTURE > MANAGE > Tool Library, and Select on an operation's
Tool tab) and its tool editor.

The window: the libraries on the left (the open design's own tools, the person's libraries
on this computer, Fission 180's metric and inch samples), their tools in a table (number,
name, type, diameter, flute length, flutes, spindle speed, feedrate) with a type filter and a
search box, and New Tool, Edit, Copy To Local, Delete, New Library. Opened from an operation
it also has Select (a double-click selects), showing the tools that operation can cut with.

The editor (Fusion's tabs): General (name, vendor, product id, comment, unit), Cutter (type,
diameter, flute / shoulder / body / overall length, shaft diameter, flutes, material, corner
radius / taper angle / tip angle), Holder, Cutting Data (spindle speed, feedrates, stepdown,
stepover, coolant, and Suggest: starting values from the usual formulas), Post Processor
(the tool number). Tools are kept as FreeCAD tool-bit files (manufacture_tools.py).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, design_units, log, ui_icon, warn
from . import manufacture_core as core
from .compat import QtCore, QtWidgets
from . import layout_items
from .simulation_dialogs import FocusBack
from .number_box import NumberBox
from .find_words import fits
from .i18n import english, shown, tfmt, tjoin, tr

OPEN = {"library": None, "editor": None}
COLUMNS = (
    "#",
    tr("Name"),
    tr("Type"),
    tr("Diameter"),
    tr("Flute Length"),
    tr("Flutes"),
    tr("Spindle (rpm)"),
    tr("Feed (mm/min)"),
)
FILTERS = (
    ("all", tr("All types")),
    ("milling", tr("Milling")),
    ("hole", tr("Hole making")),
)


def _lib():
    from . import manufacture_tools

    return manufacture_tools


def _named(key):
    """A library of one's own ("local:<name>") as it is shown."""
    return _lib().library_title(key[len("local:") :])


def _alive(widget):
    try:
        widget.objectName()
        return True
    except Exception:
        return False


class ToolEditor(FocusBack, QtWidgets.QDialog):
    """Fusion's tool editor for one tool. `on_save(tool)` gets the edited tool on OK."""

    LENGTHS = (
        ("diameter", tr("Diameter")),
        ("shaft_diameter", tr("Shaft Diameter")),
        ("overall_length", tr("Overall Length")),
        ("body_length", tr("Length Below Holder")),
        ("shoulder_length", tr("Shoulder Length")),
        ("flute_length", tr("Flute Length")),
        ("corner_radius", tr("Corner Radius")),
        ("tip_diameter", tr("Tip Diameter")),
        ("neck_diameter", tr("Neck Diameter")),  # (a thread mill's, above its teeth)
        ("tip_width", tr("Tip Width")),
        ("pitch", tr("Pitch")),  # (a tap: one turn's feed; a thread mill: 0 cuts any)
    )
    CUTTING = (
        ("spindle_speed", tr("Spindle Speed"), " rpm", False),
        ("cutting_feed", tr("Cutting Feedrate"), " /min", True),
        ("leadin_feed", tr("Lead-In Feedrate"), " /min", True),
        ("ramp_feed", tr("Ramp Feedrate"), " /min", True),
        ("plunge_feed", tr("Plunge Feedrate"), " /min", True),
        ("stepdown", tr("Stepdown"), "", True),
        ("stepover", tr("Stepover"), "", True),
    )

    def __init__(self, parent, tool, on_save, title=tr("Edit Tool")):
        super().__init__(parent)
        self.setObjectName("Fission180CamToolEditor")
        self.setWindowTitle(title)
        self.setWindowModality(QtCore.Qt.ApplicationModal)
        self.on_save = on_save
        self.tool = core.tool(tool)
        self.fields = {}
        layout = QtWidgets.QVBoxLayout(self)
        self.setMinimumWidth(620)  # (all five tabs show: none hides behind a scroll arrow)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setObjectName("Fission180CamToolTabs")
        self.tabs.setUsesScrollButtons(False)
        layout.addWidget(self.tabs)
        self._general()
        self._cutter()
        self._holder()
        self._cutting()
        self._post()
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180CamToolMessage")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #ff8a80;")
        layout.addWidget(self.message)
        box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        box.setObjectName("Fission180CamToolButtons")
        box.accepted.connect(self._ok)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        self._show_rows()

    def _page(self, title):
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.tabs.addTab(page, title)
        return form

    def _scale(self):
        return core.MM_PER_IN if self.tool["unit"] == "in" else 1.0

    def _text(self, form, key, label, value):
        box = QtWidgets.QLineEdit(str(value or ""))
        box.setObjectName("Fission180CamTool_" + key)
        form.addRow(label, box)
        self.fields[key] = box

    def _spin(self, form, key, label, value, low=0.0, high=100000.0, decimals=4, suffix=""):
        box = NumberBox()
        box.setObjectName("Fission180CamTool_" + key)
        box.setRange(low, high)
        box.setDecimals(decimals)
        if suffix:
            box.setSuffix(suffix)
        box.setValue(float(value))
        box.setKeyboardTracking(False)
        text = QtWidgets.QLabel(label)
        form.addRow(text, box)
        self.fields[key] = box
        return text, box

    def _combo(self, form, key, label, rows, current):
        box = QtWidgets.QComboBox()
        box.setObjectName("Fission180CamTool_" + key)
        for value, text in rows:
            box.addItem(text, value)
        index = box.findData(current)
        box.setCurrentIndex(index if index >= 0 else 0)
        form.addRow(label, box)
        self.fields[key] = box
        return box

    def _general(self):
        form = self._page(tr("General"))
        tool = self.tool
        self._text(form, "name", tr("Description"), tool["name"])
        self._text(form, "vendor", tr("Vendor"), tool["vendor"])
        self._text(form, "product_id", tr("Product ID"), tool["product_id"])
        self._text(form, "comment", tr("Comment"), tool["comment"])
        unit = self._combo(
            form,
            "unit",
            tr("Unit"),
            (("mm", tr("Millimeters")), ("in", tr("Inches"))),
            tool["unit"],
        )
        unit.currentIndexChanged.connect(self._unit_changed)

    def _cutter(self):
        form = self._page(tr("Cutter"))
        tool = self.tool
        kind = self._combo(
            form, "type", tr("Type"), [(k, v[0]) for k, v in core.TOOL_TYPES.items()], tool["type"]
        )
        kind.currentIndexChanged.connect(self._show_rows)
        scale = self._scale()
        self.length_rows = {}
        for key, label in self.LENGTHS:
            self.length_rows[key] = self._spin(form, key, label, tool[key] / scale)
        self._spin(form, "flutes", tr("Number of Flutes"), tool["flutes"], 1, 20, 0)
        self._combo(
            form,
            "material",
            tr("Material"),
            [(english(m), m) for m in core.TOOL_MATERIALS],
            tool["material"],
        )
        self.angle_rows = {
            "taper_angle": self._spin(
                form, "taper_angle", tr("Taper Angle"), tool["taper_angle"], 1, 89, 2, " deg"
            ),
            "tip_angle": self._spin(
                form, "tip_angle", tr("Tip Angle"), tool["tip_angle"], 30, 180, 2, " deg"
            ),
        }
        # a tap's thread, by name ("M6 x 1", "1/4-20 UNC"): shown in its title
        label = QtWidgets.QLabel(tr("Thread"))
        box = QtWidgets.QLineEdit(str(tool.get("thread") or ""))
        box.setObjectName("Fission180CamTool_thread")
        box.setToolTip(
            tr("The thread the tap cuts, by name; its Pitch is what the machine follows")
        )
        form.addRow(label, box)
        self.fields["thread"] = box
        hand_label = QtWidgets.QLabel(tr("Hand"))
        hand = QtWidgets.QComboBox()
        hand.setObjectName("Fission180CamTool_hand")
        hand.addItem(tr("Right hand (G84, spindle forward)"), "right")
        hand.addItem(tr("Left hand (G74, spindle reversed)"), "left")
        hand.setCurrentIndex(1 if tool.get("hand") == "left" else 0)
        form.addRow(hand_label, hand)
        self.fields["hand"] = hand
        self.thread_row = (label, box, hand_label, hand)

    def _holder(self):
        form = self._page(tr("Holder"))
        holder = self.tool["holder"]
        scale = self._scale()
        self._text(form, "holder_name", tr("Holder"), holder.get("name", ""))
        self._spin(
            form,
            "holder_diameter",
            tr("Holder Diameter"),
            float(holder.get("diameter") or 0.0) / scale,
        )
        self._spin(
            form, "holder_length", tr("Holder Length"), float(holder.get("length") or 0.0) / scale
        )
        note = QtWidgets.QLabel(
            tr(
                "Simulate checks that the holder (and the shoulder and shaft above the flutes) never "
                "goes into the stock: its diameter and the Length Below Holder (Cutter tab) say "
                "where it is. Without a diameter the holder is not checked."
            )
        )
        note.setWordWrap(True)
        form.addRow(note)

    def _cutting(self):
        form = self._page(tr("Cutting Data"))
        cutting = self.tool["cutting"]
        scale = self._scale()
        # Fusion's presets: the tool's own data, and a set of it for each material one cuts
        self._shown_preset = core.CUSTOM_PRESET
        self._combo(form, "preset", tr("Preset"), [(core.CUSTOM_PRESET, tr("The tool's own"))], "")
        self.fields["preset"].setToolTip(
            tr("The values below belong to this one. Operations pick it on their Tool tab")
        )
        row = QtWidgets.QHBoxLayout()
        self.preset_buttons = {}
        for key, label, tip, run in (
            (
                "new",
                tr("New..."),
                tr("Keep the values below as a preset of its own"),
                self.new_preset,
            ),
            ("rename", tr("Rename..."), tr("Give this preset another name"), self.rename_preset),
            ("delete", tr("Delete"), tr("Take this preset away"), self.delete_preset),
        ):
            button = QtWidgets.QPushButton(label)
            button.setObjectName("Fission180CamPreset_" + key)
            button.setToolTip(tip)
            button.clicked.connect(lambda _on=False, run=run: run())
            row.addWidget(button)
            self.preset_buttons[key] = button
        form.addRow(row)
        self._fill_presets()
        self.fields["preset"].currentIndexChanged.connect(self._preset_changed)
        for key, label, suffix, length in self.CUTTING:
            value = cutting[key] / scale if length else cutting[key]
            self._spin(form, "cut_" + key, label, value, 0.0, 1000000.0, 4 if length else 0, suffix)
        self._combo(
            form, "cut_coolant", tr("Coolant"), core.COOLANTS, cutting.get("coolant", "disabled")
        )
        self._combo(
            form,
            "suggest_for",
            tr("Values For"),
            [("", tr("Aluminum and hard woods"))]
            + [(key, row[0]) for key, row in core.STOCK_MATERIALS.items()],
            "",
        )
        suggest = QtWidgets.QPushButton(tr("Suggest"))
        suggest.setObjectName("Fission180CamToolSuggest")
        suggest.setToolTip(
            tr(
                "Starting values for that material from the tool's size (the usual formulas; check "
                "your tool maker's table)"
            )
        )
        suggest.clicked.connect(self._suggest)
        form.addRow(suggest)

    # -- presets of one's own ------------------------------------------------------------------
    def _fill_presets(self, key=None):
        box = self.fields["preset"]
        box.blockSignals(True)
        try:
            box.clear()
            box.addItem(tr("The tool's own"), core.CUSTOM_PRESET)
            for row in self.tool["presets"]:
                box.addItem(row["name"], core.OWN_PRESET + row["name"])
            box.setCurrentIndex(max(0, box.findData(key if key else core.CUSTOM_PRESET)))
        finally:
            box.blockSignals(False)
        self._shown_preset = box.currentData()
        for name in ("rename", "delete"):
            self.preset_buttons[name].setEnabled(bool(self._shown_preset))

    def _shown_cutting(self):
        """The values in the fields, in mm."""
        scale = core.MM_PER_IN if self.fields["unit"].currentData() == "in" else 1.0
        out = {}
        for key, _label, _suffix, length in self.CUTTING:
            value = self.fields["cut_" + key].value()
            out[key] = value * scale if length else value
        out["coolant"] = self.fields["cut_coolant"].currentData()
        return out

    def _keep_shown(self):
        """The values in the fields go to the preset they belong to."""
        shown = self._shown_cutting()
        made = core.own_preset(self.tool, self._shown_preset)
        if made is not None:
            made["cutting"] = shown
        elif not self._shown_preset:
            self.tool["cutting"] = shown

    def _show_cutting(self, cutting):
        scale = core.MM_PER_IN if self.fields["unit"].currentData() == "in" else 1.0
        for key, _label, _suffix, length in self.CUTTING:
            self.fields["cut_" + key].setValue(cutting[key] / scale if length else cutting[key])
        box = self.fields["cut_coolant"]
        box.setCurrentIndex(max(0, box.findData(cutting.get("coolant", "disabled"))))

    def _preset_changed(self, *_a):
        try:
            self._keep_shown()
            key = self.fields["preset"].currentData()
            self._fill_presets(key)
            made = core.own_preset(self.tool, key)
            self._show_cutting(made["cutting"] if made else self.tool["cutting"])
        except Exception as exc:
            warn("tool editor: %s" % exc)

    def _ask(self, title, label, text=""):
        name, ok = QtWidgets.QInputDialog.getText(self, title, label, text=text)
        return name if ok else None

    def new_preset(self, name=None):
        """The values shown, kept as a new preset (`name`: tests; else it is asked)."""
        try:
            if name is None:
                name = self._ask(
                    tr("New Preset"), tr("Name of the preset (for example the material)")
                )
            if name is None:
                return
            if core.own_preset(self.tool, core.OWN_PRESET + str(name).strip()):
                raise core.CamError(
                    tr("This tool has a preset called {name} already.", name=name.strip())
                )
            shown = self._shown_cutting()
            self.tool = core.add_preset(self.tool, name, shown)
            self._fill_presets(core.OWN_PRESET + name.strip())
            self.message.setText("")
        except core.CamError as exc:
            self.message.setText(str(exc))
        except Exception as exc:
            warn("tool editor: %s" % exc)

    def rename_preset(self, name=None):
        try:
            key = self._shown_preset
            if name is None:
                name = self._ask(
                    tr("Rename Preset"), tr("New name"), str(key)[len(core.OWN_PRESET) :]
                )
            if name is None:
                return
            self._keep_shown()
            self.tool = core.rename_preset(self.tool, key, name)
            self._fill_presets(core.OWN_PRESET + name.strip())
            self.message.setText("")
        except core.CamError as exc:
            self.message.setText(str(exc))
        except Exception as exc:
            warn("tool editor: %s" % exc)

    def delete_preset(self):
        try:
            self.tool = core.delete_preset(self.tool, self._shown_preset)
            self._fill_presets()
            self._show_cutting(self.tool["cutting"])
        except core.CamError as exc:
            self.message.setText(str(exc))
        except Exception as exc:
            warn("tool editor: %s" % exc)

    def _post(self):
        form = self._page(tr("Post Processor"))
        self._spin(form, "number", tr("Number"), self.tool["number"], 0, 9999, 0)
        note = QtWidgets.QLabel(tr("The tool number the program calls (T1, T2...)."))
        note.setWordWrap(True)
        form.addRow(note)

    def _show_rows(self, *_a):
        kind = self.fields["type"].currentData()
        show = {
            "corner_radius": kind == "bull",
            "tip_diameter": kind == "chamfer",
            "shoulder_length": kind in core.MILLS + ("thread",),
            "neck_diameter": kind == "thread",
            "tip_width": kind == "thread",
            "pitch": kind in ("tap", "thread"),
        }
        for key, (label, box) in self.length_rows.items():
            on = show.get(key, True)
            label.setVisible(on)
            box.setVisible(on)
        for key, (label, box) in self.angle_rows.items():
            on = (key == "taper_angle" and kind == "chamfer") or (
                key == "tip_angle" and kind in ("drill", "spot", "tap")
            )
            label.setVisible(on)
            box.setVisible(on)
        if hasattr(self, "thread_row"):
            for widget in self.thread_row:
                widget.setVisible(kind == "tap")

    def _unit_changed(self, *_a):
        """The sizes shown are converted so the tool stays the same size."""
        try:
            new = self.fields["unit"].currentData()
            old = self.tool["unit"]
            if new == old:
                return
            factor = (core.MM_PER_IN if old == "in" else 1.0) / (
                core.MM_PER_IN if new == "in" else 1.0
            )
            keys = [k for k, _l in self.LENGTHS] + ["holder_diameter", "holder_length"]
            keys += ["cut_" + k for k, _l, _s, length in self.CUTTING if length]
            for key in keys:
                self.fields[key].setValue(self.fields[key].value() * factor)
            self.tool["unit"] = new  # (what is kept is in mm)
        except Exception as exc:
            warn("tool editor: %s" % exc)

    def read(self):
        self._keep_shown()  # (the values belong to the preset that is shown)
        tool = core.merge(self.tool, None)
        scale = core.MM_PER_IN if self.fields["unit"].currentData() == "in" else 1.0
        for key in ("name", "vendor", "product_id", "comment"):
            tool[key] = self.fields[key].text().strip()
        tool["unit"] = self.fields["unit"].currentData()
        tool["type"] = self.fields["type"].currentData()
        tool["material"] = self.fields["material"].currentData()
        for key, _label in self.LENGTHS:
            tool[key] = self.fields[key].value() * scale
        tool["flutes"] = int(self.fields["flutes"].value())
        tool["taper_angle"] = self.fields["taper_angle"].value()
        tool["tip_angle"] = self.fields["tip_angle"].value()
        tool["number"] = int(self.fields["number"].value())
        tool["thread"] = self.fields["thread"].text().strip()
        tool["hand"] = self.fields["hand"].currentData()
        tool["holder"] = {
            "name": self.fields["holder_name"].text().strip(),
            "diameter": self.fields["holder_diameter"].value() * scale,
            "length": self.fields["holder_length"].value() * scale,
        }
        if tool["type"] == "ball":
            tool["corner_radius"] = tool["diameter"] / 2.0
        for key in ("preset", "own_cutting"):  # (of the operation it came from)
            tool.pop(key, None)
        if not tool["name"]:
            tool["name"] = core.tool_size_name(tool)
        return core.tool(tool)

    def _suggest(self):
        try:
            tool = self.read()
            data = core.cutting_data(
                tool["type"], tool["diameter"], tool["flutes"], tool["material"], tool["pitch"]
            )
            wanted = self.fields["suggest_for"].currentData()
            if wanted:
                data = core.preset_data(core.merge(tool, {"cutting": data}), wanted)
            scale = core.MM_PER_IN if tool["unit"] == "in" else 1.0
            for key, _label, _suffix, length in self.CUTTING:
                self.fields["cut_" + key].setValue(data[key] / scale if length else data[key])
        except Exception as exc:
            warn("tool editor: %s" % exc)

    def _ok(self):
        try:
            tool = self.read()
            problems = core.tool_problems(tool)
            if problems:
                self.message.setText(tjoin(" ", problems))
                return
            self.on_save(tool)
        except core.CamError as exc:
            self.message.setText(str(exc))
            return
        except Exception as exc:
            warn("tool editor: %s" % exc)
            self.message.setText(tr("The tool could not be kept: {error}", error=exc))
            return
        self.accept()


class LibraryDialog(FocusBack, QtWidgets.QDialog):
    last = None  # the library the last tool was picked from (Fusion opens there again)

    def __init__(self, doc, on_select=None, kinds=None, current=None):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180CamToolLibrary")
        self.setWindowTitle(tr("Tool Library") if on_select is None else tr("Select Tool"))
        self.setWindowModality(QtCore.Qt.ApplicationModal)
        self.doc = doc
        self.on_select = on_select
        self.kinds = tuple(kinds) if kinds else None
        self.shown = []
        outer = QtWidgets.QVBoxLayout(self)
        split = QtWidgets.QHBoxLayout()
        layout_items.add_layout(outer, split, 1)
        self.libraries = QtWidgets.QListWidget()
        self.libraries.setObjectName("Fission180CamLibraries")
        self.libraries.setFixedWidth(240)
        self.libraries.currentRowChanged.connect(lambda *_a: self.fill())
        left = QtWidgets.QVBoxLayout()
        layout_items.add_layout(split, left)
        left.addWidget(self.libraries, 1)
        self.buttons = {}
        for key, text, tip, slot in (
            (
                "rename_library",
                tr("Rename"),
                tr("Give the selected library of your own another name"),
                self.rename_library,
            ),
            (
                "delete_library",
                tr("Delete Library"),
                tr("Delete the selected library of your own"),
                self.delete_library,
            ),
            (
                "import_library",
                tr("Import..."),
                tr(
                    "A new library of your own from a file (a Fission "
                    "180 library, a FreeCAD .fctl library or .fctb tool)"
                ),
                self.import_library,
            ),
            (
                "export_library",
                tr("Export..."),
                tr("Write the selected library's tools to a file"),
                self.export_library,
            ),
        ):
            button = QtWidgets.QPushButton(text)
            button.setObjectName("Fission180CamLibrary_" + key)
            button.setToolTip(tip)
            button.clicked.connect(slot)
            left.addWidget(button)
            self.buttons[key] = button
        right = QtWidgets.QVBoxLayout()
        layout_items.add_layout(split, right, 1)
        top = QtWidgets.QHBoxLayout()
        layout_items.add_layout(right, top)
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180CamToolSearch")
        self.search.setPlaceholderText(tr("Search (name, diameter...)"))
        self.search.textChanged.connect(lambda *_a: self.fill())
        top.addWidget(self.search, 1)
        self.filter = QtWidgets.QComboBox()
        self.filter.setObjectName("Fission180CamToolFilter")
        if self.kinds:
            self.filter.addItem(tr("Fits this operation"), "fits")
        for key, title in FILTERS:
            self.filter.addItem(title, key)
        for key, (title, _shape, _type) in core.TOOL_TYPES.items():
            self.filter.addItem(title, key)
        self.filter.currentIndexChanged.connect(lambda *_a: self.fill())
        top.addWidget(self.filter)
        self.table = QtWidgets.QTableWidget(0, len(COLUMNS))
        self.table.setObjectName("Fission180CamTools")
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(1, 230)
        self.table.setMinimumSize(760, 380)
        self.table.itemDoubleClicked.connect(lambda *_a: self._double_clicked())
        self.table.itemSelectionChanged.connect(self._buttons)
        right.addWidget(self.table, 1)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180CamLibraryMessage")
        self.message.setWordWrap(True)
        outer.addWidget(self.message)
        row = QtWidgets.QHBoxLayout()
        layout_items.add_layout(outer, row)
        self.new_type = QtWidgets.QComboBox()
        self.new_type.setObjectName("Fission180CamNewToolType")
        for key, (title, _shape, _type) in core.TOOL_TYPES.items():
            self.new_type.addItem(title, key)
        row.addWidget(self.new_type)
        for key, text, tip, slot in (
            (
                "new",
                tr("New Tool"),
                tr("A new tool of the type on the left, in your own library"),
                self.new_tool,
            ),
            ("edit", tr("Edit"), tr("Change the selected tool"), self.edit_tool),
            (
                "copy",
                tr("Copy To Local"),
                tr("Copy the selected tool into your own library"),
                self.copy_tool,
            ),
            (
                "delete",
                tr("Delete"),
                tr("Delete the selected tool from your library"),
                self.delete_tool,
            ),
            ("new_library", tr("New Library"), tr("A new library of your own"), self.new_library),
        ):
            button = QtWidgets.QPushButton(text)
            button.setObjectName("Fission180CamLibrary_" + key)
            button.setToolTip(tip)
            button.clicked.connect(slot)
            row.addWidget(button)
            self.buttons[key] = button
        row.addStretch(1)
        if on_select is not None:
            select = QtWidgets.QPushButton(tr("Select"))
            select.setObjectName("Fission180CamLibrary_select")
            select.setDefault(True)
            select.clicked.connect(self.select_tool)
            row.addWidget(select)
            self.buttons["select"] = select
        close = QtWidgets.QPushButton(tr("Close") if on_select is None else tr("Cancel"))
        close.setObjectName("Fission180CamLibrary_close")
        close.clicked.connect(self.reject)
        row.addWidget(close)
        self.fill_libraries()
        self.fill(select_id=current)  # (the operation's tool, where it is in the list)

    # -- lists -----------------------------------------------------------------------------
    def fill_libraries(self, keep=None):
        keep = keep or self.library_key()
        self.libraries.blockSignals(True)
        self.libraries.clear()
        rows = _lib().libraries(self.doc)
        for row in rows:
            item = QtWidgets.QListWidgetItem(
                tfmt("{group}: {name}", group=row["group"], name=row["title"])
                if row["key"].startswith("local:")
                else row["title"]
            )
            item.setData(QtCore.Qt.UserRole, row["key"])
            item.setToolTip(
                tr("Read only: copy a tool into a library of your own to change it")
                if row["readonly"]
                else ""
            )
            self.libraries.addItem(item)
        keys = [r["key"] for r in rows]
        if keep not in keys:
            keep = self._first_library(keys)
        self.libraries.setCurrentRow(keys.index(keep) if keep in keys else 0)
        self.libraries.blockSignals(False)
        self.fill()

    def _first_library(self, keys):
        """Where it opens: the library the last tool was picked from, else the design's own
        tools, else Fission 180's samples in its units; never one without a tool for this operation.
        """
        for key in (LibraryDialog.last if self.on_select is not None else None, "document"):
            try:
                if key in keys and any(self._fits(t) for t in _lib().tools(key, self.doc)):
                    return key
            except Exception:
                pass
        return "sample:in" if design_units.design_is_inch(self.doc) else "sample:mm"

    def library_key(self):
        item = self.libraries.currentItem()
        return item.data(QtCore.Qt.UserRole) if item is not None else None

    def local_key(self):
        """The library New Tool and Copy go to: the selected one when it is the person's
        own, else Local."""
        key = self.library_key()
        return key if key and key.startswith("local:") else "local:" + _lib().DEFAULT_LOCAL

    def _fits(self, tool):
        chosen = self.filter.currentData()
        if chosen == "fits":
            return tool["type"] in (self.kinds or ())
        if chosen == "milling":
            return tool["type"] in core.MILLS + ("chamfer",)
        if chosen == "hole":
            return tool["type"] in ("drill", "spot")
        if chosen in core.TOOL_TYPES:
            return tool["type"] == chosen
        return True

    def fill(self, select_id=None):
        try:
            key = self.library_key()
            tools = _lib().tools(key, self.doc) if key else []
        except core.CamError as exc:
            tools = []
            self.message.setText(str(exc))
        typed = self.search.text()
        self.shown = []
        for tool in tools:
            if not self._fits(tool):
                continue
            if fits(typed, tool["name"], core.tool_name(tool), core.TOOL_TYPES[tool["type"]][0], core.fmt(tool["diameter"])):
                self.shown.append(tool)
        self.table.setRowCount(len(self.shown))
        for r, tool in enumerate(self.shown):
            unit = tool.get("unit", "mm")
            cells = (
                str(tool["number"]),
                core.tool_name(tool),
                core.TOOL_TYPES[tool["type"]][0],
                core.length_text(tool["diameter"], unit),
                core.length_text(tool["flute_length"], unit),
                str(tool["flutes"]),
                core.fmt(tool["cutting"]["spindle_speed"], 0),
                core.fmt(tool["cutting"]["cutting_feed"], 0),
            )
            for c, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(text)
                if c == 1:
                    item.setIcon(ui_icon("cam_tool_" + tool["type"]))
                self.table.setItem(r, c, item)
            if select_id and tool.get("id") == select_id:
                self.table.selectRow(r)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        self.table.resizeColumnsToContents()  # (the speeds in sight too)
        header.setStretchLastSection(header.length() < self.table.viewport().width())  # (never narrower than its title)
        if key == "document" and not tools:
            self.message.setText(
                tr("This design uses no tools yet: a tool comes here when an operation uses it.")
            )
        elif not self.shown and tools:
            self.message.setText(
                tr("No tool here fits: pick another library on the left, or All types at the top.")
            )
        elif key == "document" and self.on_select is not None:
            self.message.setText(
                tr("The tools this design uses already. More are in the libraries on the left.")
            )
        else:
            self.message.setText("")
        self._buttons()

    def current_tool(self):
        row = self.table.currentRow()
        selected = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if selected:
            row = selected[0].row()
        return self.shown[row] if 0 <= row < len(self.shown) and selected else None

    def _buttons(self):
        key = self.library_key() or ""
        tool = self.current_tool()
        own = key.startswith("local:")
        self.buttons["rename_library"].setEnabled(own)
        self.buttons["delete_library"].setEnabled(own)
        self.buttons["export_library"].setEnabled(bool(key))
        self.buttons["edit"].setEnabled(tool is not None and (own or key == "document"))
        self.buttons["delete"].setEnabled(tool is not None and own)
        self.buttons["copy"].setEnabled(tool is not None)
        if "select" in self.buttons:
            self.buttons["select"].setEnabled(tool is not None)

    def tool_names(self):
        return [t["name"] for t in self.shown]

    def select_row(self, name):
        """Select the tool named `name` in the table (tests; a click does the same)."""
        for r, tool in enumerate(self.shown):
            if tool["name"] == name:
                self.table.selectRow(r)
                return True
        return False

    # -- actions ---------------------------------------------------------------------------
    def _say(self, text):
        self.message.setText(text)

    def _edit(self, tool, key, title):
        def save(edited):
            kept = _lib().save_tool(key, edited, self.doc)
            log("tool %s saved" % core.tool_title(kept))
            self.fill_libraries(keep=key)
            self.fill(select_id=kept.get("id"))
            if key == "document":
                from . import manufacture_ui

                manufacture_ui.refresh()

        editor = ToolEditor(self, tool, save, title)
        OPEN["editor"] = editor
        editor.show()
        return editor

    def new_tool(self):
        try:
            key = self.local_key()
            kind = self.new_type.currentData()
            size = {"face": 50.0, "drill": 5.0, "spot": 6.0, "chamfer": 10.0}.get(kind, 6.0)
            tool = core.make_tool(kind, size, number=_lib().next_number(key, self.doc))
            tool["name"] = ""
            return self._edit(tool, key, tr("New Tool"))
        except core.CamError as exc:
            self._say(str(exc))
        except Exception as exc:
            warn("tool library: %s" % exc)

    def edit_tool(self):
        tool = self.current_tool()
        key = self.library_key() or ""
        if tool is None:
            self._say(tr("Select a tool first."))
            return None
        if not (key.startswith("local:") or key == "document"):
            self._say(
                tr("The sample library cannot be changed: Copy To Local first, then edit the copy.")
            )
            return None
        return self._edit(tool, key, tr("Edit Tool"))

    def copy_tool(self):
        tool = self.current_tool()
        if tool is None:
            self._say(tr("Select a tool first."))
            return
        try:
            target = self.local_key()
            if target == self.library_key():
                target = "local:" + _lib().DEFAULT_LOCAL
            kept = _lib().copy_tool(tool, target, self.doc)
            self.fill_libraries(keep=target)
            self.fill(select_id=kept.get("id"))
            self._say(
                tr(
                    "Copied {tool} to {library}.",
                    tool=core.tool_title(kept),
                    library=_named(target),
                )
            )
        except core.CamError as exc:
            self._say(str(exc))

    def delete_tool(self):
        tool = self.current_tool()
        key = self.library_key() or ""
        if tool is None:
            self._say(tr("Select a tool first."))
            return
        try:
            _lib().delete_tool(key, tool["id"], self.doc)
            self.fill()
            self._say(tr("Deleted {tool}.", tool=core.tool_title(tool)))
        except core.CamError as exc:
            self._say(str(exc))

    def new_library(self):
        name, ok = QtWidgets.QInputDialog.getText(
            self, tr("New Library"), tr("Name of the library")
        )
        if not ok:
            return
        try:
            key = _lib().new_library(name)
            self.fill_libraries(keep=key)
        except core.CamError as exc:
            self._say(str(exc))

    def rename_library(self, name=None):
        """Rename the selected library of your own (`name`: tests; else it is asked)."""
        key = self.library_key() or ""
        if not key.startswith("local:"):
            self._say(tr("Only libraries of your own can be renamed."))
            return None
        if name is None:
            name, ok = QtWidgets.QInputDialog.getText(
                self, tr("Rename Library"), tr("New name of the library"), text=key[6:]
            )
            if not ok:
                return None
        try:
            new = _lib().rename_library(key, name)
            self.fill_libraries(keep=new)
            self._say(tr("Renamed {old} to {new}.", old=_named(key), new=_named(new)))
            return new
        except core.CamError as exc:
            self._say(str(exc))
        except Exception as exc:
            warn("tool library: %s" % exc)
        return None

    def delete_library(self, sure=None):
        """Delete the selected library of your own, after asking (`sure`: tests)."""
        key = self.library_key() or ""
        if not key.startswith("local:"):
            self._say(tr("Only libraries of your own can be deleted."))
            return False
        try:
            count = len(_lib().tools(key, self.doc))
            if sure is None:
                answer = QtWidgets.QMessageBox.question(
                    self,
                    tr("Delete Library"),
                    tr(
                        "Delete the library {library} and its {count} tool(s)? Operations that use them keep "
                        "their own copy.",
                        library=_named(key),
                        count=count,
                    ),
                )
                sure = answer == QtWidgets.QMessageBox.Yes
            if not sure:
                return False
            _lib().delete_library(key)
            self.fill_libraries(keep="local:" + _lib().DEFAULT_LOCAL)
            self._say(tr("Deleted the library {library}.", library=_named(key)))
            return True
        except core.CamError as exc:
            self._say(str(exc))
        except Exception as exc:
            warn("tool library: %s" % exc)
        return False

    def import_library(self, path=None):
        """A new library of your own from a file (`path`: tests; else it is asked)."""
        if path is None:
            path, _f = QtWidgets.QFileDialog.getOpenFileName(
                self,
                tr("Import Tool Library"),
                "",
                tr("Tool libraries (*.json *.fctl *.fctb);;All files (*)"),
            )
            if not path:
                return None
        try:
            key = _lib().import_library(path)
            self.fill_libraries(keep=key)
            self.fill()
            self._say(
                tr(
                    "Imported {count} tool(s) as the library {library}.",
                    count=len(self.shown),
                    library=_named(key),
                )
            )
            return key
        except core.CamError as exc:
            self._say(str(exc))
        except Exception as exc:
            warn("tool library: %s" % exc)
        return None

    def export_library(self, path=None):
        """The selected library's tools written to a file (`path`: tests; else it is asked)."""
        key = self.library_key() or ""
        if not key:
            return None
        if path is None:
            path, _f = QtWidgets.QFileDialog.getSaveFileName(
                self, tr("Export Tool Library"), "tools.json", tr("Tool libraries (*.json)")
            )
            if not path:
                return None
        try:
            count = _lib().export_library(key, path, self.doc)
            self._say(tr("Exported {count} tool(s) to {file}.", count=count, file=path))
            return path
        except core.CamError as exc:
            self._say(str(exc))
        except Exception as exc:
            warn("tool library: %s" % exc)
        return None

    def _double_clicked(self):
        if self.on_select is not None:
            self.select_tool()
        else:
            self.edit_tool()

    def select_tool(self):
        tool = self.current_tool()
        if tool is None:
            self._say(tr("Select a tool first."))
            return
        if self.kinds and tool["type"] not in self.kinds:
            names = tjoin(", ", [core.TOOL_TYPES[k][0].lower() for k in self.kinds])
            self._say(
                tr(
                    "This operation cannot cut with a {tool}: pick a {tools}.",
                    tool=core.TOOL_TYPES[tool["type"]][0].lower(),
                    tools=names,
                )
            )
            return
        callback = self.on_select
        LibraryDialog.last = self.library_key()
        self.accept()
        try:
            callback(core.tool(tool))
        except Exception as exc:
            warn("tool library: %s" % exc)


def open_library(doc=None, on_select=None, kinds=None, current=None):
    """The Tool Library window (with Select when an operation asks for a tool)."""
    doc = doc or App.ActiveDocument
    if on_select is None and not commands.finish_open_dialog():
        return None
    close()
    dialog = LibraryDialog(doc, on_select, kinds, current)
    OPEN["library"] = dialog
    dialog.show()
    return dialog


def library_dialog():
    dialog = OPEN["library"]
    return dialog if dialog is not None and _alive(dialog) and dialog.isVisible() else None


def editor_dialog():
    dialog = OPEN["editor"]
    return dialog if dialog is not None and _alive(dialog) and dialog.isVisible() else None


def close():
    for key in ("editor", "library"):
        dialog = OPEN[key]
        OPEN[key] = None
        if dialog is not None and _alive(dialog) and dialog.isVisible():
            try:
                dialog.reject()
            except Exception:
                pass


COMMANDS = {}
