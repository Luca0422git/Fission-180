# SPDX-License-Identifier: LGPL-2.1-or-later
"""DRAWING > MODIFY > Document Settings (Fusion: the browser's Document Settings of a drawing):
the text height, decimals, zeros, second unit, line width and projection every sheet of the
drawing has (drawing_settings.py). They show on the sheet at once; one undo step."""

from . import commands, drawing, drawing_settings, drawing_ui, warn
from . import drawing_dims_core as dc
from .drawing_ui import DrawingPanel, QtWidgets, _combo
from .number_box import NumberBox
from .i18n import tr

SIZE_NAMES = {2.5: tr("Small (2.5 mm)"), 3.5: tr("Medium (3.5 mm)"), 5.0: tr("Large (5 mm)")}
OWN = tr("Custom")


def precision_names(units):
    """The Precision list: "Default" says what it means in the drawing's units."""
    return [tr("Default (up to {count} decimals)", count="%d" % (3 if units == "in" else 2))] + list(dc.PRECISIONS[1:])


def _box(text, name, on):
    box = QtWidgets.QCheckBox(text)
    box.setObjectName(name)
    box.setChecked(bool(on))
    return box


class DocumentSettingsPanel(DrawingPanel):
    title = tr("Document Settings")
    icon = "dw_title_block"

    def __init__(self, page):
        super().__init__(page, self.title)
        now = drawing_settings.settings(page)
        units = drawing.units_of(page)
        other = "mm" if units == "in" else "in"
        shown = QtWidgets.QLabel("%s, %s" % (drawing.standard_of(page), units))
        shown.setObjectName("Fission180SettingsStandard")
        shown.setToolTip(
            tr("Chosen when the drawing was made. A sheet's standard and size: right-click the "
            "sheet's tab > Sheet Settings.")
        )
        self.layout.addRow(tr("Standard, units"), shown)
        if drawing.core.projection_of(drawing.standard_of(page)) == drawing_settings.PROJECTIONS[0]:
            by_standard = tr("By the standard (first angle)")
        else:
            by_standard = tr("By the standard (third angle)")
        self.projection = _combo(
            [by_standard] + list(drawing_settings.PROJECTIONS), now["projection"] or None
        )
        self.projection.setObjectName("Fission180SettingsProjection")
        self.layout.addRow(tr("Projection"), self.projection)
        height = now["text"] or drawing_settings.DEFAULTS["text"]
        self.size = _combo(list(SIZE_NAMES.values()) + [OWN], SIZE_NAMES.get(height, OWN))
        self.size.setObjectName("Fission180SettingsTextSize")
        self.height = NumberBox()
        self.height.setObjectName("Fission180SettingsTextHeight")
        self.height.setRange(drawing_settings.LOWEST, drawing_settings.HIGHEST)
        self.height.setDecimals(1)
        self.height.setSingleStep(0.5)
        self.height.setSuffix(" mm")
        self.height.setValue(height)
        self.layout.addRow(tr("Text height"), self.size)
        self.layout.addRow(tr("Height"), self.height)
        if drawing.standard_of(page) == "ASME":
            by_standard = tr("By the standard (level)")
        else:
            by_standard = tr("By the standard (aligned)")
        self.lay = _combo([by_standard, tr("Aligned with the line (ISO)"), tr("Level, in the line (ASME)")])
        self.lay.setObjectName("Fission180SettingsLayout")
        self.lay.setCurrentIndex(drawing_settings.LAYOUTS.index(now["layout"]))
        self.layout.addRow(tr("Dimension text"), self.lay)
        self.fraction = _combo([tr("Decimal")] + [tr("Fractions to {fraction}", fraction=f) for f in dc.FRACTIONS[1:]])
        self.fraction.setObjectName("Fission180SettingsFraction")
        self.fraction.setCurrentIndex(dc.FRACTIONS.index(now["fraction"]))
        self.fraction.setToolTip(tr("1 3/8 instead of 1.375. A dimension's own precision goes first."))
        self.layout.addRow(tr("Inches"), self.fraction)
        self.inches = units == "in"
        names = precision_names(units)
        self.linear = _combo(names, now["linear"])
        self.linear.setObjectName("Fission180SettingsLinear")
        self.layout.addRow(tr("Linear precision"), self.linear)
        self.angular = _combo(precision_names("mm"), now["angular"])
        self.angular.setObjectName("Fission180SettingsAngular")
        self.layout.addRow(tr("Angular precision"), self.angular)
        self.leading = _box(tr("Leading zeros (0.5)"), "Fission180SettingsLeading", now["leading"])
        self.trailing = _box(tr("Trailing zeros (2.50)"), "Fission180SettingsTrailing", now["trailing"])
        self.units_shown = _box(
            tr("Units after the value (12 {units})", units=units), "Fission180SettingsUnits", now["units_shown"]
        )
        self.alternate = _box(
            tr("Alternate units in brackets ({other})", other=other),
            "Fission180SettingsAlternate",
            now["alternate"],
        )
        for box in (self.leading, self.trailing, self.units_shown, self.alternate):
            self.layout.addRow(box)
        self.alt_precision = _combo(precision_names(other), now["alt_precision"])
        self.alt_precision.setObjectName("Fission180SettingsAltPrecision")
        self.layout.addRow(tr("Alternate precision"), self.alt_precision)
        widths = ["%g mm" % w for w in drawing_settings.LINE_WIDTHS]
        width = now["line"] or drawing_settings.DEFAULTS["line"]
        self.line = _combo(widths, "%g mm" % width)
        self.line.setObjectName("Fission180SettingsLine")
        self.line.setToolTip(tr("Of visible edges; hidden and other thin lines are half as wide."))
        self.layout.addRow(tr("Line width"), self.line)
        self.keep = _box(tr("Use these for new drawings too"), "Fission180SettingsKeep", False)
        self.layout.addRow(self.keep)
        lists = (self.projection, self.size, self.linear, self.angular, self.alt_precision)
        for combo in lists + (self.lay, self.fraction):
            combo.currentIndexChanged.connect(self.changed)
        self.line.currentIndexChanged.connect(self.changed)
        for box in (self.leading, self.trailing, self.units_shown, self.alternate):
            box.toggled.connect(self.changed)
        self.height.valueChanged.connect(self.changed)
        self._rows()
        self.finish_layout()
        self.say(tr("For every sheet of this drawing. A dimension's own settings go first."))

    def _rows(self):
        for widget, on in (
            (self.height, self.size.currentText() == OWN),
            (self.alt_precision, self.alternate.isChecked()),
            (self.fraction, self.inches),
            (self.linear, not (self.inches and self.fraction.currentIndex() > 0)),
        ):
            try:
                self.layout.setRowVisible(widget, on)
            except Exception:
                widget.setVisible(on)

    def gather(self):
        def precision(combo):
            return dc.PRECISIONS[max(0, combo.currentIndex())]

        named = {text: value for value, text in SIZE_NAMES.items()}
        projection = self.projection.currentText()
        return {
            "projection": projection if projection in drawing_settings.PROJECTIONS else "",
            "text": named.get(self.size.currentText(), self.height.value()),
            "layout": drawing_settings.LAYOUTS[max(0, self.lay.currentIndex())],
            "fraction": dc.FRACTIONS[max(0, self.fraction.currentIndex())],
            "linear": precision(self.linear),
            "angular": precision(self.angular),
            "alt_precision": precision(self.alt_precision),
            "leading": self.leading.isChecked(),
            "trailing": self.trailing.isChecked(),
            "units_shown": self.units_shown.isChecked(),
            "alternate": self.alternate.isChecked(),
            "line": float(self.line.currentText().split()[0]),
        }

    def changed(self, *_args):
        if self._closed:
            return
        try:
            self._rows()
            drawing_settings.set_settings(self.page, self.gather())
            self.message.setText("")
            self.schedule()
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
        except Exception as exc:
            self.message.setText(str(exc))
            warn("document settings: %s" % exc)

    def accept(self):
        # (OK with nothing changed leaves an older drawing as it looks)
        if self.keep.isChecked():
            drawing_settings.keep_for_new(self.page)
        return super().accept()

    def reject(self):
        done = super().reject()
        try:  # (text heights and line widths are the window's: Undo does not take them back)
            from . import drawing_sheets

            for sheet in drawing_sheets.sheets(self.page):
                drawing_settings.apply_looks(sheet)
        except Exception as exc:
            warn("document settings: %s" % exc)
        return done


def start(page):
    """The dialog for the drawing a sheet belongs to (the ribbon, a sheet tab's or the
    browser's right-click menu)."""
    if not commands.finish_open_dialog():
        return None
    if not drawing.same(drawing_ui.active_page(), page):
        drawing_ui.open_drawing(page)
    return drawing_ui._open_panel(lambda: DocumentSettingsPanel(page), "document settings")  # no-tr


class DocumentSettingsCommand(drawing_ui._Base):
    title = tr("Document Settings")
    tip = tr("Text height, decimals, units and line widths of the whole drawing")
    icon = "dw_title_block"

    def run(self):
        page = drawing_ui._need_page()
        if page is not None:
            start(page)


COMMANDS = {"Fission180_DrawingDocumentSettings": DocumentSettingsCommand}
