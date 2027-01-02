# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Sheet Metal Rules dialog (SHEET METAL > MODIFY > Sheet Metal Rules).

Two lists, In This Design and Library. Under each: New (a copy of the selected rule, so it
keeps that rule's units, as Fusion's New Rule does), Edit (or a double-click), Copy (library
-> design, design -> library), Delete (refused with the reason while a body follows the rule,
for the active rule and for Fission 180's built-in library rules) and, for the design, Set
Active (the rule new sheet metal in the active component gets). Edit shows the rule's fields
on the same window: every length takes a number in the rule's units or an expression in
Thickness ("Thickness * 2"). Saving a design rule recomputes every body that follows it.
The whole visit is one undo step (library changes are kept in the user's preferences).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import log, sheetmetal, typed_number, ui_icon, ui_icon_path, warn
from . import sheetmetal_core as core
from . import sheetmetal_formulas as formulas
from . import sheetmetal_rules as rules
from .compat import QtCore, QtWidgets
from . import layout_items
from .i18n import tfmt, tr

LABELS = {
    "thickness": tr("Thickness"),
    "miter_gap": tr("Miter/Rip/Seam Gap"),
    "bend_radius": tr("Bend Radius"),
    "k_factor": tr("K Factor"),
    "bend_relief_shape": tr("Relief Shape"),
    "bend_relief_width": tr("Relief Width"),
    "bend_relief_depth": tr("Relief Depth"),
    "bend_relief_remnant": tr("Relief Remnant"),
    "corner_relief_2bend_shape": tr("Relief Shape"),
    "corner_relief_2bend_placement": tr("Relief Placement"),
    "corner_relief_2bend_size": tr("Relief Size"),
    "corner_relief_3bend_shape": tr("Relief Shape"),
    "corner_relief_3bend_radius": tr("Relief Radius"),
}
GROUPS = [
    ("", ("thickness", "miter_gap")),
    (tr("Bend"), ("bend_radius", "k_factor")),
    (tr("Bend Relief"), ("bend_relief_shape", "bend_relief_width", "bend_relief_depth")),
    ("", ("bend_relief_remnant",)),
    (
        tr("Corner Relief (2 bends)"),
        ("corner_relief_2bend_shape", "corner_relief_2bend_placement", "corner_relief_2bend_size"),
    ),
    (tr("Corner Relief (3 bends)"), ("corner_relief_3bend_shape", "corner_relief_3bend_radius")),
]
CHOICE_TEXT = {
    "straight": tr("Straight", about="shape of a cut-out at a bend"),
    "tear": tr("Tear", about="relief shape: no cut, the sheet tears"),
    "round": tr("Round", about="shape of a cut-out at a bend"),
    "square": tr("Square", about="shape of a cut-out at a bend"),
    "trim_to_bend": tr("Trim To Bend"),
    "linear_weld": tr("Linear Weld"),
    "arc_weld": tr("Arc Weld"),
    "laser_weld": tr("Laser Weld"),
    "intersection": tr("Intersection"),
    "tangent": tr("Tangent"),
    "no_replacement": tr("No Replacement"),
    "full_round": tr("Full Round"),
    "round_with_radius": tr("Round With Radius"),
    "mm": "mm",
    "in": "in",
}


class RulesDialog(QtWidgets.QDialog):
    last = None

    def __init__(self, doc, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        RulesDialog.last = self
        self.doc = doc
        self.setObjectName("Fission180SheetMetalRules")
        self.setWindowTitle(tr("Sheet Metal Rules"))
        self.setWindowIcon(ui_icon("sm_rules"))
        self.resize(460, 560)
        # the undo step opens at the first change (one opened here was closed, empty, by
        # FreeCAD when the ribbon's command returned: the changes then went unrecorded)
        self._changed = False
        self._opened = False  # this dialog opened the undo step (it closes only its own)
        self.editing = None  # ("design" | "library", old name or None)
        layout = QtWidgets.QVBoxLayout(self)
        self.pages = QtWidgets.QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.pages.addWidget(self._lists_page())
        self.pages.addWidget(self._edit_page())
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180SheetMetalRules_message")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #ff8a80;")
        layout.addWidget(self.message)
        self.close_button = QtWidgets.QPushButton(tr("Close"))
        self.close_button.setObjectName("Fission180SheetMetalRules_close")
        self.close_button.clicked.connect(self.accept)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.close_button)
        layout_items.add_layout(layout, row)
        self.reload()

    # -- the two lists ----------------------------------------------------------------------
    def _list(self, key, title, buttons):
        box = QtWidgets.QGroupBox(title)
        inner = QtWidgets.QVBoxLayout(box)
        widget = QtWidgets.QListWidget()
        widget.setObjectName("Fission180SheetMetalRules_" + key)
        widget.itemDoubleClicked.connect(lambda *_a: self._safe(self.edit_rule, key))
        inner.addWidget(widget)
        row = QtWidgets.QHBoxLayout()
        for text, fn in buttons:
            button = QtWidgets.QPushButton(text)
            button.setObjectName("Fission180SheetMetalRules_%s_%s" % (key, text.split()[0].lower()))
            button.clicked.connect(lambda _c=False, f=fn: self._safe(f, key))
            row.addWidget(button)
        layout_items.add_layout(inner, row)
        return box, widget

    def _lists_page(self):
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        box, self.design = self._list(
            "design",
            tr("In This Design"),
            [
                (tr("New", about="a new rule"), self.new_rule),
                (tr("Edit"), self.edit_rule),
                (tr("Copy to Library"), self.copy_rule),
                (tr("Delete"), self.delete_rule),
                (tr("Set Active"), self.set_active),
            ],
        )
        layout.addWidget(box, 1)
        box, self.library = self._list(
            "library",
            tr("Library"),
            [
                (tr("New", about="a new rule"), self.new_rule),
                (tr("Edit"), self.edit_rule),
                (tr("Copy to Design"), self.copy_rule),
                (tr("Delete"), self.delete_rule),
            ],
        )
        layout.addWidget(box, 1)
        return page

    def reload(self):
        active = sheetmetal.active_rule_name(self.doc, self._component())
        self._fill(
            self.design,
            sheetmetal.design_rules(self.doc),
            active,
            lambda name: tr("{name} (active)", name=name),
        )
        self._fill(
            self.library,
            rules.library_rules(),
            sheetmetal.default_rule_name(self.doc),
            lambda name: tr("{name} (Default)", name=name),
        )

    def _fill(self, widget, items, marked, with_mark):
        current = widget.currentItem().data(QtCore.Qt.UserRole) if widget.currentItem() else None
        widget.clear()
        for rule in items:
            name = rule["name"]
            label = core.rule_label(name)
            text = with_mark(label) if name == marked else label
            item = QtWidgets.QListWidgetItem(text)
            item.setData(QtCore.Qt.UserRole, name)
            item.setToolTip(
                tr("Thickness {thickness}, bend radius {radius}, K {factor}",
                    thickness=core.display_value(rule, "thickness"),
                    radius=core.display_value(rule, "bend_radius"),
                    factor=rule.get("k_factor"),
                )
            )
            widget.addItem(item)
            if name == current:
                widget.setCurrentItem(item)

    def _component(self):
        try:
            from . import components

            component = components.active_component(self.doc)
            return component if getattr(component, sheetmetal.RULE_PROP, "") else None
        except Exception:
            return None

    def _picked(self, key):
        widget = self.design if key == "design" else self.library
        item = widget.currentItem()
        if item is None:
            raise ValueError(tr("Click a rule in the list first."))
        return item.data(QtCore.Qt.UserRole)

    def _rule(self, key, name):
        if key == "design":
            return sheetmetal.find_rule(self.doc, name)
        return rules.find_library_rule(name)

    def _begin(self):
        """Open the visit's undo step before the design changes (once)."""
        try:
            if App.getActiveTransaction() is None:
                self.doc.openTransaction("Sheet Metal Rules")  # no-tr (_commit compares it)
                self._opened = True
        except Exception as exc:
            warn("Sheet Metal Rules: %s" % exc)

    def _safe(self, fn, key):
        try:
            self.message.setText("")
            fn(key)
        except ValueError as exc:
            self.message.setText("⚠ %s" % str(exc))
        except Exception as exc:
            warn("Sheet Metal Rules: %s" % exc)
            self.message.setText("⚠ %s" % str(exc))

    # -- actions ----------------------------------------------------------------------------------
    def new_rule(self, key):
        widget = self.design if key == "design" else self.library
        item = widget.currentItem()
        base = self._rule(key, item.data(QtCore.Qt.UserRole)) if item else None
        if base is None:
            base = core.library_rule(sheetmetal.default_rule_name(self.doc))
        taken = [
            r["name"]
            for r in (
                sheetmetal.design_rules(self.doc) if key == "design" else rules.library_rules()
            )
        ]
        rule = rules.new_rule_from(base, taken)
        self._open_editor(key, None, rule, new=True)

    def edit_rule(self, key):
        name = self._picked(key)
        if key == "library" and rules.is_builtin(name):
            raise ValueError(
                tr("'{name}' is one of Fission 180's built-in rules: use New to make your own copy.", name=core.rule_label(name))
            )
        self._open_editor(key, name, self._rule(key, name), new=False)

    def copy_rule(self, key):
        name = self._picked(key)
        if key == "design":
            got = rules.copy_to_library(self.doc, name)
            self.message.setText(tr("'{name}' copied to the library as '{new_name}'.", name=core.rule_label(name), new_name=core.rule_label(got)))
        else:
            self._begin()
            got = rules.copy_to_design(self.doc, name)
            self._changed = True
            self.message.setText(tr("'{name}' copied into this design as '{new_name}'.", name=core.rule_label(name), new_name=core.rule_label(got)))
        self.reload()

    def delete_rule(self, key):
        name = self._picked(key)
        if key == "design":
            self._begin()
            rules.delete_design_rule(self.doc, name)
            self._changed = True
        else:
            rules.delete_library_rule(name)
        self.reload()
        log("sheet metal rule '%s' deleted" % name)

    def set_active(self, key):
        name = self._picked("design")
        self._begin()
        sheetmetal.set_active_rule(self.doc, name, self._component())
        self._changed = True
        self.reload()

    # -- the editor --------------------------------------------------------------------------------
    def _edit_page(self):
        page = QtWidgets.QWidget()
        outer = QtWidgets.QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        holder = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(holder)
        self.fields = {}
        self.name_field = QtWidgets.QLineEdit()
        self.name_field.setObjectName("Fission180SheetMetalRules_field_name")
        form.addRow(tr("Name"), self.name_field)
        self.units_field = QtWidgets.QComboBox()
        self.units_field.setObjectName("Fission180SheetMetalRules_field_units")
        for unit in core.UNITS:
            self.units_field.addItem(unit, unit)
        self.units_field.setToolTip(tr("A rule's units are fixed when it is made"))
        form.addRow(tr("Units"), self.units_field)
        self._units_shown = "mm"
        self.units_field.currentIndexChanged.connect(self._units_changed)
        for title, keys in GROUPS:
            if title:
                label = QtWidgets.QLabel("<b>%s</b>" % title)
                form.addRow(label)
            for key in keys:
                kind = core.FIELDS[key][0]
                if kind == "choice":
                    widget = QtWidgets.QComboBox()
                    for value in core.CHOICES[key]:
                        widget.addItem(CHOICE_TEXT.get(value, value), value)
                    if key == "corner_relief_2bend_shape":
                        widget.currentIndexChanged.connect(self._placement_rule)
                else:
                    widget = QtWidgets.QLineEdit()
                    if kind == "length":
                        widget.setToolTip(
                            tr("A number in the rule's units, a formula in Thickness "
                            "(Thickness * 2), or a parameter of the design")
                        )
                if key == "k_factor":
                    widget.setToolTip(tr("K = where the neutral layer lies: its offset ÷ thickness"))
                if key == "corner_relief_2bend_size":
                    widget.setToolTip(
                        tr("Measured on the flat pattern; for Round, the relief's diameter "
                        "(Fission 180's choice)")
                    )
                widget.setObjectName("Fission180SheetMetalRules_field_" + key)
                form.addRow(LABELS[key], widget)
                self.fields[key] = widget
        scroll.setWidget(holder)
        # the dark look's background, not the scroll area's light default (labels unreadable)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        holder.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        holder.setObjectName("Fission180SheetMetalRules_fields")
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; } "
            "QWidget#Fission180SheetMetalRules_fields { background: transparent; }"
        )
        outer.addWidget(scroll, 1)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        self.save_button = QtWidgets.QPushButton(tr("Save"))
        self.save_button.setObjectName("Fission180SheetMetalRules_save")
        self.save_button.clicked.connect(lambda: self._safe(lambda _k: self.save_editor(), ""))
        self.back_button = QtWidgets.QPushButton(tr("Cancel"))
        self.back_button.setObjectName("Fission180SheetMetalRules_back")
        self.back_button.clicked.connect(self.close_editor)
        row.addWidget(self.save_button)
        row.addWidget(self.back_button)
        layout_items.add_layout(outer, row)
        return page

    def _placement_rule(self, *_):
        """Round takes Intersection or Tangent, Square Intersection only, the others none."""
        try:
            shape = self.fields["corner_relief_2bend_shape"].currentData()
            box = self.fields["corner_relief_2bend_placement"]
            box.setEnabled(shape in ("round", "square"))
            if shape == "square":
                box.setCurrentIndex(box.findData("intersection"))
        except Exception as exc:
            warn("Sheet Metal Rules: %s" % exc)

    def _units_changed(self, *_):
        """Units chosen for a new rule: the plain-number lengths are converted into them
        ("1.0 mm" -> "0.0394 in"); expressions in Thickness stay as typed. Before, the old
        unit stayed in the boxes and Save refused them (QA)."""
        try:
            old, units = self._units_shown, self.units_field.currentData()
            if old is None or units == old or units not in core.MM_PER_UNIT:
                return
            self._units_shown = units
            for key, widget in self.fields.items():
                if core.FIELDS[key][0] != "length":
                    continue
                text = widget.text().strip()
                if text.endswith(old):
                    text = text[: -len(old)].strip()
                try:
                    value = typed_number.plain(text)
                except ValueError:
                    continue  # an expression (Thickness * 2): the same in any unit
                value = value * core.MM_PER_UNIT[old] / core.MM_PER_UNIT[units]
                digits = 4 if units == "in" else 3
                widget.setText(
                    "%s %s" % (("%.*f" % (digits, value)).rstrip("0").rstrip("."), units)
                )
        except Exception as exc:
            warn("Sheet Metal Rules: %s" % exc)

    def _open_editor(self, key, old, rule, new):
        self.editing = (key, old)
        self.name_field.setText(core.rule_label(rule["name"]))
        self._units_shown = None  # no conversion while the rule's own values are put in
        self.units_field.setCurrentIndex(self.units_field.findData(rule.get("units", "mm")))
        self._units_shown = rule.get("units", "mm")
        self.units_field.setEnabled(new)
        for field, widget in self.fields.items():
            value = rule.get(field, core.FIELDS[field][1])
            if isinstance(widget, QtWidgets.QComboBox):
                widget.setCurrentIndex(max(0, widget.findData(value)))
            elif core.FIELDS[field][0] == "length":
                widget.setText(core.display_value(rule, field))
            else:
                widget.setText(str(value))
        self._placement_rule()
        self.setWindowTitle(
            tr("Sheet Metal Rules - New Rule")
            if new
            else tr("Sheet Metal Rules - {name}", name=core.rule_label(rule["name"]))
        )
        self.pages.setCurrentIndex(1)
        # only Save / Cancel while a rule is edited: Close there dropped the typed values
        # without a word (QA)
        self.close_button.setVisible(False)

    def close_editor(self, *_):
        self.editing = None
        self.setWindowTitle(tr("Sheet Metal Rules"))
        self.pages.setCurrentIndex(0)
        self.close_button.setVisible(True)

    def editor_rule(self):
        """The rule as typed in the editor (raises ValueError with the reason)."""
        units = self.units_field.currentData()
        rule = {"name": self.name_field.text().strip(), "units": units, "unfold_rule": "k_factor"}
        for field, widget in self.fields.items():
            kind = core.FIELDS[field][0]
            if isinstance(widget, QtWidgets.QComboBox):
                rule[field] = widget.currentData()
            elif kind == "length":
                try:
                    if self.editing[0] == "design" and formulas.put(
                        self.doc, rule, field, widget.text()
                    ):
                        continue  # (a parameter of the design: the rule follows it)
                    rule[field] = core.parse_length(widget.text(), units)
                except ValueError as exc:
                    raise ValueError(tfmt("{field}: {error}", field=LABELS[field], error=str(exc)))
            else:
                rule[field] = widget.text().strip()
        problems = core.validate(rule)
        if problems:
            raise ValueError(problems[0])
        return rule

    def save_editor(self):
        if self.editing is None:
            return
        key, old = self.editing
        rule = self.editor_rule()
        if key == "design":
            self._begin()
            rules.save_design_rule(self.doc, rule, old_name=old)
            self._changed = True
            self.doc.recompute()
        else:
            rules.save_library_rule(rule, old_name=old)
        self.close_editor()
        self.reload()
        log("sheet metal rule '%s' saved (%s)" % (rule["name"], key))

    # -- closing --------------------------------------------------------------------------------
    def _commit(self):
        """Close the undo step this dialog opened (never another command's)."""
        if not self._opened:
            return
        self._opened = False
        active = App.getActiveTransaction()
        if active is not None and active[0] == "Sheet Metal Rules":
            # (fix-2) closed whether the design changed or not: a visit whose only change
            # was refused (a component's rule kept) left the step's name open, and the next
            # change anywhere was filed under it (FreeCAD's commitTransaction only closes a
            # step the design has changes in; sheetmetal_qa close_rules_2)
            from . import transactions

            transactions.close(self.doc)

    def accept(self):
        try:
            if self.pages.currentIndex() == 1:
                self.close_editor()
            self._commit()
            if self._changed:
                self.doc.recompute()
        except Exception as exc:
            warn("Sheet Metal Rules: %s" % exc)
        super().accept()

    def reject(self):
        try:
            if self.pages.currentIndex() == 1:
                self.close_editor()
                return
            self._commit()
        except Exception as exc:
            warn("Sheet Metal Rules: %s" % exc)
        super().reject()


class RulesCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Sheet Metal Rules"),
            "ToolTip": tr("The sheet metal rules of this design and of your library: thickness, "
            "bend radius, K factor, reliefs"),
            "Pixmap": ui_icon_path("sm_rules"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            from . import commands

            if not commands.finish_open_dialog():
                return
            dialog = RulesDialog(App.ActiveDocument)
            dialog.show()
            log("Sheet Metal Rules opened")
        except Exception as exc:
            warn("Sheet Metal Rules failed to open: %s" % exc)


COMMANDS = {"Fission180_SheetMetalRules": RulesCommand}
