# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's drawing annotations in Fission 180: the Dimension dialog (double-click a
dimension: override, text before / after, symbols, precision, tolerances with ISO fits,
basic and reference), Ordinate, Baseline, Chain and Arc Length dimensions, Leader, Hole and
Thread Note, Feature Control Frame, Datum Identifier, Surface Texture, Welding Symbol and Edge
Extension (the
logic is in drawing_annot.py and drawing_holenote.py, the shapes in drawing_annot_core.py and
drawing_holenote_core.py)."""

import math

import FreeCADGui as Gui

from . import commands, drawing, drawing_annot, drawing_settings, drawing_ui, taskui, warn
from . import drawing_annot_core as ac
from . import drawing_dims_core as dc
from . import drawing_fits as fits
from . import drawing_sketch_core as sketch
from .compat import QtCore, QtWidgets
from .drawing_ui import DrawingPanel, _combo, _later, pick_at, view_at
from . import typed_number
from .i18n import tfmt, tjoin, tr

LINEAR = ("DistanceX", "DistanceY", "Distance")
STACK_SPACING = 8.0  # mm between stacked baseline dimensions (on the paper)


# ------------------------------------------------------------------ what was double-clicked
def _label_point(dim):
    view = dim.References2D[0][0] if dim.References2D else None
    if view is None:
        return None
    x, y = drawing.view_position(view)
    return x + drawing._value(dim.X), y + drawing._value(dim.Y)


def dimension_at(page, point, tol=2.0):
    """The dimension whose text is under a page point."""
    best = None
    for dim in drawing.annotations(page):
        if dim.TypeId != drawing.DIMENSION or not dim.References2D:
            continue
        at = _label_point(dim)
        if at is None:
            continue
        text = drawing.dimension_text(dim) or "00"
        lines = text.split("\n")
        half = max(3.0, 0.6 * 3.5 * max(len(t) for t in lines) / 2.0) + tol
        d = math.hypot(point[0] - at[0], point[1] - at[1])
        if d <= half and (best is None or d < best[0]):
            best = (d, dim)
    return best[1] if best else None


def annotation_at(page, point, margin=1.0):
    """The annotation (leader, frame, symbol...) drawn under a page point."""
    best = None
    for obj in drawing_annot.annotations_of(page):
        try:
            prims = drawing_annot.prims_of(obj)
            x0, y0, x1, y1 = ac.bbox(prims)
            # (a sketch may go all round a view: only its lines are the sketch)
            if drawing_annot.annotation_kind(obj) == "sketch":
                if sketch.distance(prims, point) > margin + 0.5:
                    continue
        except Exception:
            continue
        if x0 - margin <= point[0] <= x1 + margin and y0 - margin <= point[1] <= y1 + margin:
            area = (x1 - x0) * (y1 - y0)
            if best is None or area < best[0]:
                best = (area, obj)
    return best[1] if best else None


def _selected_on(page):
    found = []
    try:
        for sel in Gui.Selection.getSelectionEx("", 0):
            obj = sel.Object
            owner = drawing.page_of(obj)
            if owner is not None and drawing.same(owner, page):
                found.append(obj)
    except Exception:
        pass
    return found


def edit_at(page, point):
    """A double-click with no command open: the Dimension dialog of the dimension, or the
    dialog of the annotation, under the mouse (TechDraw selected it with the first
    click). False when there is none."""
    target = None
    for obj in _selected_on(page):
        if obj.TypeId == drawing.DIMENSION and dimension_at(page, point, tol=6.0) is not None:
            target = obj
            break
        if drawing_annot.is_annotation(obj):
            under = annotation_at(page, point, margin=3.0)
            if under is None:
                continue
            # (a sketch round a view is selected by any click inside it: what is under counts)
            around = drawing_annot.annotation_kind(obj) == "sketch"
            target = under if around else obj
            break
    if target is None:
        target = dimension_at(page, point) or annotation_at(page, point)
    if target is None:
        return False
    _later(edit, target)
    return True


def edit(obj):
    """The dialog of a dimension or an annotation."""
    if not commands.finish_open_dialog():
        return None
    page = drawing.page_of(obj)
    if page is None:
        return None
    try:
        if obj.TypeId == drawing.DIMENSION:
            return DimensionEditPanel(page, obj).show()
        kind = drawing_annot.annotation_kind(obj)
        if kind == "sketch":
            from . import drawing_sketch_ui

            return drawing_sketch_ui.SketchPanel(page, obj).show()
        panel = PANELS.get(kind)
        if panel is not None:
            return panel(page, obj).show()
        if kind in ("ordinate", "arc"):
            commands.tell(
                tr("This dimension follows its points by itself: drag it to move its value, "
                "Delete to remove it.")
            )
    except drawing.DrawingError as exc:
        commands.tell(str(exc))
    except Exception as exc:
        warn("edit %s: %s" % (getattr(obj, "Label", "?"), exc))
    return None


def _line(text=""):
    return QtWidgets.QLineEdit(text)


def _float(text, default=None):
    try:
        return typed_number.plain(str(text).replace("±", ""))
    except (TypeError, ValueError):
        return default


def _plain(text):
    """The number of a field as it stands on the sheet: with a point, in western digits (another text as typed)."""
    try:
        return typed_number.dotted(text.strip())
    except ValueError:
        return text.strip()


def _num(value):
    return ("%.4f" % value).rstrip("0").rstrip(".") if value else "0"


class _FocusTracker(QtCore.QObject):
    """Tells which of several fields took the keyboard last."""

    def __init__(self, parent, on_focus):
        super().__init__(parent)
        self.on_focus = on_focus

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.FocusIn:
                self.on_focus(obj)
        except Exception:
            pass
        return False


# ------------------------------------------------------------------ the Dimension dialog
class DimensionEditPanel(DrawingPanel):
    """Fusion's Dimension dialog (double-click a dimension): the value's override, text
    before and after it, symbols, precision, Tolerance (None, Symmetric, Deviation,
    Limits, Fit with ISO 286 classes), Basic and Reference. Changes show live; Cancel puts
    the dimension back."""

    title = tr("Dimension")
    icon = "dw_dimension"

    def __init__(self, page, dim):
        # TechDraw files a "Drag Dimension" step when a selected value is deselected after
        # it was laid out again (its text changed size): deselect it before this dialog's
        # step begins, so that one Undo takes back what the dialog did
        try:
            Gui.Selection.clearSelection()
            QtWidgets.QApplication.processEvents()
        except Exception:
            pass
        super().__init__(page, tr("Edit Dimension"))
        self.dim = dim
        data = drawing_annot.dimension_settings(dim)
        self.kind = drawing_annot.dimension_kind(dim)
        value = drawing.dimension_value(dim)
        self.value = value
        units = drawing.units_of(page)
        shared = drawing_settings.settings(page)
        measured = "?"
        if value is not None:
            measured = dc.texts(value, self.kind, units, {}, shared)["main"]
        self.measured = QtWidgets.QLabel(measured)
        self.measured.setObjectName("Fission180DimMeasured")
        self.layout.addRow(tr("Measured"), self.measured)
        self.override = _line(data["override"])
        self.override.setObjectName("Fission180DimOverride")
        self.override.setPlaceholderText(tr("(the measured value)"))
        self.prefix = _line(data["prefix"])
        self.prefix.setObjectName("Fission180DimPrefix")
        self.suffix = _line(data["suffix"])
        self.suffix.setObjectName("Fission180DimSuffix")
        self.layout.addRow(tr("Text before"), self.prefix)
        self.layout.addRow(tr("Override value"), self.override)
        self.layout.addRow(tr("Text after"), self.suffix)
        self.target = self.prefix
        symbols = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(symbols)
        row.setContentsMargins(0, 0, 0, 0)
        for symbol, name in dc.SYMBOLS:
            button = QtWidgets.QToolButton()
            button.setText(symbol)
            button.setToolTip(tr("Insert the {name} sign", name=name.lower()))
            button.setObjectName("Fission180DimSymbol_" + name.replace(" ", "").replace("/", ""))
            button.clicked.connect(lambda _c=False, t=symbol: self._insert(t))
            row.addWidget(button)
        row.addStretch(1)
        self.layout.addRow(tr("Symbols"), symbols)
        self._focus = _FocusTracker(self.prefix, self._focused)
        for field in (self.prefix, self.override, self.suffix):
            field.installEventFilter(self._focus)
        self.precision = _combo(dc.PRECISIONS, data["precision"])
        self.precision.setObjectName("Fission180DimPrecision")
        self.layout.addRow(tr("Precision"), self.precision)
        # Fusion's Zeros/Units and Alternate Units: as the drawing's Document Settings say, or
        # this dimension's own
        self.shares = {}
        if self.kind != "Angle":
            other = "mm" if units == "in" else "in"
            for key, caption in (
                ("leading", tr("Leading zeros")),
                ("trailing", tr("Trailing zeros")),
                ("units_shown", tr("Units ({unit})", unit=units)),
                ("alternate", tr("Alternate units ({other})", other=other)),
            ):
                default = tr("As the drawing (shown)") if shared[key] else tr("As the drawing (hidden)")
                box = QtWidgets.QComboBox()
                box.setObjectName("Fission180Dim_" + key)
                for choice in dc.CHOICES:
                    said = default if choice == "Default" else choice
                    box.addItem(said, choice)
                box.setCurrentIndex(dc.CHOICES.index(data[key]))
                box.currentIndexChanged.connect(self._changed)
                self.shares[key] = box
                self.layout.addRow(caption, box)
            self.alt_shared = shared["alternate"]
            self.alt_precision = _combo(dc.PRECISIONS, data["alt_precision"])
            self.alt_precision.setObjectName("Fission180DimAltPrecision")
            self.alt_precision.currentTextChanged.connect(self._changed)
            self.layout.addRow(tr("Alternate precision"), self.alt_precision)
        self.tolerance = _combo(dc.TOLERANCES, data["tolerance"])
        self.tolerance.setObjectName("Fission180DimTolerance")
        self.layout.addRow(tr("Tolerance"), self.tolerance)
        self.upper = _line(_num(data["upper"]))
        self.upper.setObjectName("Fission180DimUpper")
        self.lower = _line(_num(data["lower"]))
        self.lower.setObjectName("Fission180DimLower")
        self.layout.addRow(tr("Upper", about="tolerance"), self.upper)
        self.layout.addRow(tr("Lower", about="tolerance"), self.lower)
        self.basis = _combo(fits.BASES, data["fit_basis"])
        self.basis.setObjectName("Fission180DimFitBasis")
        self.fit_type = _combo(fits.FIT_TYPES, self._type_of(data["fit"]))
        self.fit_type.setObjectName("Fission180DimFitType")
        self.fit = QtWidgets.QComboBox()
        self.fit.setObjectName("Fission180DimFit")
        self.hole = _line("")
        self.hole.setObjectName("Fission180DimHoleClass")
        self.shaft = _line("")
        self.shaft.setObjectName("Fission180DimShaftClass")
        self.member = _combo(dc.FIT_MEMBERS, data["fit_member"])
        self.member.setObjectName("Fission180DimFitMember")
        self.display = _combo(dc.FIT_DISPLAYS, data["fit_display"])
        self.display.setObjectName("Fission180DimFitDisplay")
        self.fit_info = QtWidgets.QLabel("")
        self.fit_info.setWordWrap(True)
        self.fit_info.setObjectName("Fission180DimFitInfo")
        self.layout.addRow(tr("Basis"), self.basis)
        self.layout.addRow(tr("Fit type"), self.fit_type)
        self.layout.addRow(tr("Fit", about="fit of a hole and a shaft"), self.fit)
        self.layout.addRow(tr("Hole class"), self.hole)
        self.layout.addRow(tr("Shaft class"), self.shaft)
        self.layout.addRow(tr("This dimension is the"), self.member)
        self.layout.addRow(tr("Display"), self.display)
        self.layout.addRow(self.fit_info)
        self.tol_precision = _combo(dc.PRECISIONS, data["tol_precision"])
        self.tol_precision.setObjectName("Fission180DimTolPrecision")
        self.layout.addRow(tr("Tolerance precision"), self.tol_precision)
        self.basic = QtWidgets.QCheckBox(tr("Basic (in a box, no tolerance)"))
        self.basic.setObjectName("Fission180DimBasic")
        self.basic.setChecked(data["basic"])
        self.reference = QtWidgets.QCheckBox(tr("Reference (in parentheses)"))
        self.reference.setObjectName("Fission180DimReference")
        self.reference.setChecked(data["reference"])
        self.layout.addRow(self.basic)
        self.layout.addRow(self.reference)
        self._filling = True
        self._fill_fits(data["fit"])
        self._filling = False
        for widget in (self.override, self.prefix, self.suffix, self.upper, self.lower):
            widget.textEdited.connect(self._changed)
        for widget in (
            self.precision,
            self.tolerance,
            self.member,
            self.display,
            self.tol_precision,
        ):
            widget.currentTextChanged.connect(self._changed)
        self.basis.currentTextChanged.connect(self._fit_filter)
        self.fit_type.currentTextChanged.connect(self._fit_filter)
        self.fit.currentTextChanged.connect(self._fit_chosen)
        self.hole.textEdited.connect(self._changed)
        self.shaft.textEdited.connect(self._changed)
        self.basic.toggled.connect(self._changed)
        self.reference.toggled.connect(self._changed)
        self._rows()
        self.finish_layout()
        self._info()
        self.say(tr("Change the dimension's text and tolerance; it shows on the sheet. OK keeps it."))

    # -- fields ------------------------------------------------------------------------
    def _focused(self, field):
        """The symbol buttons type into the text field used last."""
        if field in (self.prefix, self.override, self.suffix):
            self.target = field

    def _insert(self, symbol):
        field = self.target or self.prefix
        try:
            field.insert(symbol)
            field.setFocus()
        except RuntimeError:
            return
        self._changed()

    @staticmethod
    def _type_of(name):
        for fit, _basis, kind, _use in fits.PREFERRED_FITS:
            if fit == name:
                return kind
        try:
            hole, shaft = fits.parse_fit(name)
            return fits.fit_type(hole, shaft, 20.0)
        except fits.FitError:
            return "Clearance"

    def _fill_fits(self, current=None):
        names = fits.preferred_fits(self.basis.currentText(), self.fit_type.currentText())
        self.fit.blockSignals(True)
        self.fit.clear()
        self.fit.addItems(names + [tr("Custom")])
        if current in names:
            self.fit.setCurrentText(current)
        elif current:
            self.fit.setCurrentText("Custom")
        self.fit.blockSignals(False)
        chosen = self.fit.currentText()
        if chosen != "Custom":
            hole, shaft = fits.parse_fit(chosen)
        else:
            try:
                hole, shaft = fits.parse_fit(current)
            except fits.FitError:
                hole, shaft = "H7", "g6"
        self.hole.setText(hole)
        self.shaft.setText(shaft)
        custom = chosen == "Custom"
        self.hole.setEnabled(custom)
        self.shaft.setEnabled(custom)

    def _fit_filter(self, *_args):
        if self._closed:
            return
        self._fill_fits(self.fit.currentText() if self.fit.currentText() != "Custom" else None)
        self._changed()

    def _fit_chosen(self, *_args):
        if self._closed or self._filling:
            return
        text = self.fit.currentText()
        custom = text == "Custom"
        self.hole.setEnabled(custom)
        self.shaft.setEnabled(custom)
        if not custom:
            hole, shaft = fits.parse_fit(text)
            self.hole.setText(hole)
            self.shaft.setText(shaft)
        self._changed()

    def _rows(self):
        tol = self.tolerance.currentText()
        flags = {
            self.upper: tol in ("Symmetric", "Deviation", "Limits"),
            self.lower: tol in ("Deviation", "Limits"),
            self.basis: tol == "Fit",
            self.fit_type: tol == "Fit",
            self.fit: tol == "Fit",
            self.hole: tol == "Fit",
            self.shaft: tol == "Fit",
            self.member: tol == "Fit",
            self.display: tol == "Fit",
            self.fit_info: tol == "Fit",
            self.tol_precision: tol != "None",
        }
        if self.shares:
            chosen = self.shares["alternate"].currentData()
            flags[self.alt_precision] = chosen == "Show" or (
                chosen == "Default" and self.alt_shared
            )
        for widget, on in flags.items():
            try:
                self.layout.setRowVisible(widget, on)
            except Exception:
                widget.setVisible(on)
        try:
            self.layout.labelForField(self.upper).setText(
                tr("Tolerance") if tol == "Symmetric" else tr("Upper", about="tolerance")
            )
        except Exception:
            pass

    def gather(self):
        """The dialog's settings (drawing_dims_core.settings)."""
        upper = _float(self.upper.text(), 0.0)
        lower = _float(self.lower.text(), 0.0)
        more = {key: box.currentData() for key, box in self.shares.items()}
        if self.shares:
            more["alt_precision"] = self.alt_precision.currentText()
        return dc.settings(
            {
                "override": self.override.text(),
                "prefix": self.prefix.text(),
                "suffix": self.suffix.text(),
                "precision": self.precision.currentText(),
                "tolerance": self.tolerance.currentText(),
                "upper": upper,
                "lower": lower,
                "fit_basis": self.basis.currentText(),
                "fit": "%s/%s" % (self.hole.text().strip(), self.shaft.text().strip()),
                "fit_member": self.member.currentText(),
                "fit_display": self.display.currentText(),
                "tol_precision": self.tol_precision.currentText(),
                "basic": self.basic.isChecked(),
                "reference": self.reference.isChecked(),
                **more,
            }
        )

    def _problem(self, data):
        for field, words in (
            (self.upper, tr("Type a number for the upper tolerance (like 0.1 or -0.05).")),
            (self.lower, tr("Type a number for the lower tolerance (like 0.1 or -0.05).")),
        ):
            if field.isVisibleTo(self.form) and _float(field.text()) is None:
                return words
        return dc.validate(data, self.value, self.kind)

    def _changed(self, *_args):
        if self._closed or self._filling:
            return
        self._rows()
        data = self.gather()
        problem = self._problem(data)
        self.message.setText(problem)
        self._info()
        if problem:
            return
        drawing_annot.set_dimension_settings(self.dim, data)
        self.schedule()

    def _info(self):
        if self.tolerance.currentText() != "Fit" or self.value is None:
            return
        try:
            hole, shaft = self.hole.text().strip(), self.shaft.text().strip()
            size = self.value
            hmax, hmin = fits.limits(hole, size)
            smax, smin = fits.limits(shaft, size)
            cmax, cmin = fits.clearance(hole, shaft, size)
            kind = fits.fit_type(hole, shaft, size)
            use = fits.fit_use("%s/%s" % (hole, shaft))
            fit = {
                "Clearance": tr("clearance fit"),
                "Transition": tr("transition fit"),
                "Interference": tr("interference fit"),
            }[kind]
            said = [
                tr(
                    "{hole}/{shaft} at {size}: hole {hole_min} to {hole_max}, shaft {shaft_min} to {shaft_max}",
                    hole=hole,
                    shaft=shaft,
                    size=dc.number(size),
                    hole_min=_num(hmin),
                    hole_max=_num(hmax),
                    shaft_min=_num(smin),
                    shaft_max=_num(smax),
                ),
                tfmt("{fit} ({use})", fit=fit, use=use.lower()) if use else fit,
            ]
            if kind != "Interference":
                said.append(tr("clearance {least} to {most}", least=_num(cmin), most=_num(cmax)))
            self.fit_info.setText(tjoin("; ", said))
        except fits.FitError as exc:
            self.fit_info.setText(str(exc))

    def accept(self):
        data = self.gather()
        problem = self._problem(data)
        if problem:
            self.message.setText(problem)
            return False
        drawing_annot.set_dimension_settings(self.dim, data)
        return super().accept()


# ------------------------------------------------------------------ picking points of a view
def _pick(panel, point, curve=None, want_vertex=True):
    """(view, element name, local point) under the mouse, or (None, None, None)."""
    return pick_at(panel.page, point, panel.tolerance(), want_vertex=want_vertex, curve=curve)


def _point_anchor(view, name, local):
    if view is None:
        return None
    return drawing_annot.make_anchor(view, name, local)


# ------------------------------------------------------------------ Ordinate
class OrdinatePanel(DrawingPanel):
    """Fusion's Ordinate Dimension: click the origin (a corner, a circle's centre...), then
    a point to measure and where its value goes: up or down measures across (x),
    sideways measures up (y). The origin shows 0. More points follow; Esc ends."""

    title = tr("Ordinate Dimension")
    icon = "dw_dimension"

    def __init__(self, page):
        super().__init__(page, tr("Ordinate Dimension"))
        self.view = None
        self.origin = None
        self.measured_point = None
        self.made = []
        self.lines = {}  # axis -> the text line's page coordinate of the first one
        self.finish_layout()
        self.say(tr("Click the origin: a corner, an edge's end or a circle's centre of a view."))

    def _anchor(self, point):
        view, name, local = _pick(self, point)
        if view is None or name is None:
            return None, None
        if self.view is not None and not drawing.same(view, self.view):
            self.message.setText(tr("Pick from the same view as the origin."))
            return None, None
        if drawing.is_isometric(view):
            self.message.setText(
                tr("An isometric view cannot be dimensioned: pick a front, top or side view.")
            )
            return None, None
        return view, drawing_annot.make_anchor(view, name, local)

    def on_press(self, point, event):
        if self.origin is None:
            view, anchor = self._anchor(point)
            if anchor is None:
                if not self.message.text():
                    self.message.setText(tr("Click a corner, an edge or a circle of a view."))
                return True
            self.view, self.origin = view, anchor
            self.message.setText("")
            self.say(tr("Click a point to dimension from the origin."))
            return True
        if self.measured_point is None:
            view, anchor = self._anchor(point)
            if anchor is None:
                if not self.message.text():
                    self.message.setText(tr("Click a corner, an edge or a circle of the same view."))
                return True
            self.measured_point = anchor
            self.message.setText("")
            self.say(tr("Move up or down (x) or sideways (y) and click where the value goes."))
            return True
        self._place(point)
        return True

    def _feature_page(self):
        return drawing.local_to_page(self.view, drawing_annot.centre_point(self.measured_point))

    def _snapped(self, axis, point):
        """Values of one axis line up (the first one's line, when the mouse is near it)."""
        line = self.lines.get(axis)
        if line is None:
            return point
        if axis == "x" and abs(point[1] - line) < 6.0:
            return point[0], line
        if axis == "y" and abs(point[0] - line) < 6.0:
            return line, point[1]
        return point

    def _place(self, point):
        f = self._feature_page()
        axis = ac.ordinate_axis(f, point)
        point = self._snapped(axis, point)
        origin_page = drawing.local_to_page(self.view, drawing_annot.centre_point(self.origin))
        if not drawing_annot.has_zero(self.page, self.view, self.origin, axis):
            if axis == "x":
                zero_at = (origin_page[0], point[1])
            else:
                zero_at = (point[0], origin_page[1])
            drawing_annot.add_ordinate(self.view, self.origin, self.origin, axis, zero_at)
        obj = drawing_annot.add_ordinate(self.view, self.origin, self.measured_point, axis, point)
        self.lines.setdefault(axis, point[1] if axis == "x" else point[0])
        self.made.append(obj.Name)
        self.measured_point = None
        self.clear_overlay()
        self.doc.recompute()
        taskui._end_transaction(self.doc)
        self.doc.openTransaction(tr("Ordinate Dimension"))
        self.say(tr("{dimension} placed. Click the next point, or Enter / Esc.", dimension=obj.Label))

    def on_move(self, point, event):
        if self._closed or self.measured_point is None:
            return
        self.clear_overlay()
        f = self._feature_page()
        axis = ac.ordinate_axis(f, point)
        point = self._snapped(axis, point)
        end = (f[0], point[1]) if axis == "x" else (point[0], f[1])
        self.overlay_line(f, end, dashed=False)

    def escape(self):
        if self.measured_point is not None:
            self.measured_point = None
            self.clear_overlay()
            self.say(tr("Click a point to dimension from the origin."))
            return
        taskui.press_dialog_button("accept")


# ------------------------------------------------------------------ Baseline and Chain
def linear_dimension_at(page, point, tol=3.0):
    """A linear dimension whose line, extension lines or text are near a page point."""
    best = None
    for dim in drawing.annotations(page):
        if dim.TypeId != drawing.DIMENSION or dim.Type not in LINEAR or not dim.References2D:
            continue
        pts = drawing_annot.dimension_points(dim)
        if pts is None:
            continue
        (px, py), (qx, qy) = pts
        tx, ty = drawing_annot.dimension_line_offset(dim)
        if dim.Type == "DistanceX":
            segments = [((px, py), (px, ty)), ((qx, qy), (qx, ty)), ((px, ty), (qx, ty))]
        elif dim.Type == "DistanceY":
            segments = [((px, py), (tx, py)), ((qx, qy), (tx, qy)), ((tx, py), (tx, qy))]
        else:
            segments = [((px, py), (qx, qy))]
        d = min(
            [_seg_distance(point, a, b) for a, b in segments]
            + [math.hypot(point[0] - tx, point[1] - ty)]
        )
        if d <= tol and (best is None or d < best[0]):
            best = (d, dim)
    return best[1] if best else None


def _seg_distance(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    if length2 < 1e-12:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


class StackPanel(DrawingPanel):
    """Fusion's Baseline / Chain Dimension: click an existing linear dimension near the
    end to start from, then the next points; each one is a dimension of the same kind:
    from that start, stacked further out (Baseline), or from the point before, on one
    line (Chain). Esc or Enter ends."""

    title = tr("Baseline Dimension")
    icon = "dw_dimension"
    chain = False

    def __init__(self, page):
        super().__init__(page, self.title)
        self.base = None  # (dim, view, base vertex name, base page point)
        self.previous = None  # (vertex name, page point) chain: the point before
        self.count = 0
        self.made = []
        self.finish_layout()
        self.say(tr("Click an existing linear dimension, near the end to start from."))

    def on_press(self, point, event):
        if self.base is None:
            dim = linear_dimension_at(self.page, point)
            if dim is None:
                self.message.setText(
                    tr("Click a horizontal or vertical dimension (make one with Dimension first).")
                )
                return True
            name, end = drawing_annot.base_reference(dim, point)
            if name is None:
                self.message.setText(
                    tr("That dimension's end is not a point Fission 180 can measure from.")
                )
                return True
            view = dim.References2D[0][0]
            self.base = (dim, view, name, end)
            if self.chain:
                self.previous = (name, end)  # the chain goes on from the end clicked
            self.message.setText("")
            self.say(tr("Click the next point to dimension; Enter or Esc when done."))
            return True
        dim, view, base_name, base_page = self.base
        picked_view, name, local = _pick(self, point)
        if picked_view is None or name is None or not drawing.same(picked_view, view):
            self.message.setText(tr("Click a corner, an edge's end or a circle of the same view."))
            return True
        vertex = self._vertex(view, name, local)
        if vertex is None:
            self.message.setText(tr("Click a corner or a circle (its centre is used)."))
            return True
        target = drawing.local_to_page(view, vertex[1])
        start_name, start_page = self.previous if self.chain else (base_name, base_page)
        if start_name == vertex[0]:
            self.message.setText(tr("Click a point other than the one the dimension starts from."))
            return True
        self.count += 1
        text_at = self._text_at(dim, start_page, target)
        new = drawing.add_dimension(view, [start_name, vertex[0]], dim.Type, text_at)
        self.made.append(new.Name)
        if self.chain:
            self.previous = (vertex[0], target)
        self.message.setText("")
        self.doc.recompute()
        taskui._end_transaction(self.doc)
        self.doc.openTransaction(self.title)
        self.say(tr("Placed. Click the next point; Enter or Esc when done."))
        return True

    def _vertex(self, view, name, local):
        """(vertex name, local point) of a pick: a vertex, a circle's centre, or the
        nearer end of a straight edge."""
        if name.startswith("Vertex"):
            p = drawing.view_vertex(view, name).Point
            return name, (p.x, p.y)
        info = drawing.edge_info(view, name)
        if info is None:
            return None
        if info["kind"] in ("circle", "arc"):
            centre = drawing.center_vertex(view, info["center"])
            return (centre, info["center"]) if centre else None
        if info["kind"] == "line":
            end = min(
                (info["p1"], info["p2"]), key=lambda p: math.hypot(p[0] - local[0], p[1] - local[1])
            )
            vertex = drawing_annot.vertex_at(view, end)
            return (vertex, end) if vertex else None
        return None

    def _text_at(self, dim, start, target):
        base_text = drawing_annot.dimension_line_offset(dim)
        if self.chain:
            return _chain_text(dim.Type, base_text, start, target)
        return drawing_annot.stacked_position(
            dim.Type, base_text, start, target, STACK_SPACING, self.count
        )

    def escape(self):
        taskui.press_dialog_button("accept")


def _chain_text(dim_type, base_text, start, target):
    if dim_type == "DistanceX":
        return (start[0] + target[0]) / 2.0, base_text[1]
    if dim_type == "DistanceY":
        return base_text[0], (start[1] + target[1]) / 2.0
    return (start[0] + target[0]) / 2.0, (start[1] + target[1]) / 2.0


class BaselinePanel(StackPanel):
    title = tr("Baseline Dimension")
    chain = False


class ChainPanel(StackPanel):
    title = tr("Chain Dimension")
    chain = True


# ------------------------------------------------------------------ Arc length
class ArcLengthPanel(DrawingPanel):
    """An arc's length: click an arc, then where the dimension goes."""

    title = tr("Arc Length Dimension")
    icon = "dw_dimension"

    def __init__(self, page):
        super().__init__(page, tr("Arc Length Dimension"))
        self.view = None
        self.anchor = None
        self.made = []
        self.finish_layout()
        self.say(tr("Click an arc of a view."))

    def on_press(self, point, event):
        if self.anchor is None:
            view, name, local = _pick(self, point, curve="circle", want_vertex=False)
            info = drawing.edge_info(view, name) if view is not None and name else None
            if info is None or info["kind"] != "arc":
                self.message.setText(
                    tr("Click an arc (part of a circle): a whole circle takes a diameter.")
                )
                return True
            if drawing.is_isometric(view):
                self.message.setText(tr("An isometric view cannot be dimensioned."))
                return True
            self.view = view
            self.anchor = drawing_annot.make_anchor(view, name, local)
            self.message.setText("")
            self.say(tr("Move out and click where the dimension goes."))
            return True
        base = drawing.view_position(self.view)
        data = {
            "kind": "arc",
            "anchor": self.anchor,
            "off": [point[0] - base[0], point[1] - base[1]],
        }
        obj = drawing_annot.add_annotation(self.page, data, self.view)
        self.made.append(obj.Name)
        self.anchor = None
        self.clear_overlay()
        self.doc.recompute()
        taskui._end_transaction(self.doc)
        self.doc.openTransaction(tr("Arc Length Dimension"))
        self.say(tr("Placed. Click another arc, or Enter / Esc."))
        return True

    def on_move(self, point, event):
        if self._closed or self.anchor is None:
            return
        self.clear_overlay()
        sig = self.anchor["sig"]
        centre = drawing.local_to_page(self.view, (sig[0], sig[1]))
        r = math.hypot(point[0] - centre[0], point[1] - centre[1])
        self.overlay_circle(centre, r)

    def escape(self):
        if self.anchor is not None:
            self.anchor = None
            self.clear_overlay()
            self.say(tr("Click an arc of a view."))
            return
        taskui.press_dialog_button("accept")


# ------------------------------------------------------------------ annotations with a leader
class AnnotationPanel(DrawingPanel):
    """A symbol on an edge: click the edge (its arrow or foot goes there), then where the
    text, frame or symbol goes; the fields change it live. Double-click it later to edit."""

    kind = ""
    title = tr("Annotation")
    icon = "dw_symbol"
    free = False  # may be put on empty paper without an edge
    first_hint = tr("Click an edge of a view.")
    place_hint = tr("Click where it goes.")

    def __init__(self, page, obj=None):
        super().__init__(page, self.title if obj is None else tr("Edit {title}", title=self.title))
        self.obj = obj
        self.view = None
        self.anchor = None
        data = drawing_annot.annotation_data(obj) if obj is not None else {}
        self.build(data)
        self.finish_layout()
        if obj is not None:
            self.view = drawing_annot.annotation_view(obj, data)
            self.anchor = data.get("anchor")
            self.say(tr("Change the fields, then OK. Drag it on the sheet to move it."))
        else:
            self.say(self.first_hint)

    # -- subclasses ------------------------------------------------------------------------
    def build(self, data):
        pass

    def fields(self):
        return {}

    def problem(self):
        return ""

    # -- the two clicks ----------------------------------------------------------------------
    def on_press(self, point, event):
        if self.obj is not None:
            return True
        if self.view is None and self.anchor is None:
            view, name, local = _pick(self, point, want_vertex=True)
            if view is None or name is None:
                if self.free and view is None:
                    return self._create(None, None, point)
                self.message.setText(
                    tr("Click on an edge of a view (the {title} attaches to it).", title=self.title.lower())
                )
                return True
            self.view = view
            self.anchor = drawing_annot.make_anchor(view, name, local)
            self.message.setText("")
            self.say(self.place_hint)
            return True
        return self._create(self.view, self.anchor, point)

    def _create(self, view, anchor, point):
        problem = self.problem()
        if problem:
            self.message.setText(problem)
            return True
        base = drawing.view_position(view) if view is not None else (0.0, 0.0)
        data = {
            "kind": self.kind,
            "anchor": anchor,
            "off": [point[0] - base[0], point[1] - base[1]],
        }
        data.update(self.fields())
        self.obj = drawing_annot.add_annotation(self.page, data, view)
        self.view = view
        self.clear_overlay()
        self.say(tr("Change the fields, then OK."))
        self.schedule()
        return True

    def on_move(self, point, event):
        if self._closed or self.obj is not None or self.anchor is None:
            return
        self.clear_overlay()
        start = drawing_annot.page_point(self.view, self.anchor)
        if start is not None:
            self.overlay_line(start, point, dashed=False)

    def changed(self, *_args):
        if self._closed or self.obj is None:
            return
        problem = self.problem()
        self.message.setText(problem)
        if problem:
            return
        data = drawing_annot.annotation_data(self.obj)
        data.update(self.fields())
        drawing_annot.update_annotation(self.obj, data)
        self.schedule()

    def escape(self):
        if self.obj is None and self.anchor is not None:
            self.anchor = None
            self.view = None
            self.clear_overlay()
            self.say(self.first_hint)
            return
        super().escape()

    def accept(self):
        if self.obj is None:
            self.message.setText(tr("Click an edge, then where it goes, first."))
            return False
        problem = self.problem()
        if problem:
            self.message.setText(problem)
            return False
        self.changed()
        return super().accept()


class LeaderPanel(AnnotationPanel):
    """Fusion's Leader: an arrow on an edge, a line to the text, the text typed in."""

    kind = "leader"
    title = tr("Leader")
    icon = "dw_text"
    place_hint = tr("Click where the text goes, then type it.")

    def build(self, data):
        self.text = QtWidgets.QPlainTextEdit("\n".join(data.get("lines") or []))
        self.text.setObjectName("Fission180LeaderText")
        self.text.setMaximumHeight(80)
        self.layout.addRow(tr("Text"), self.text)
        self.text.textChanged.connect(self.changed)

    def fields(self):
        lines = self.text.toPlainText().splitlines()
        return {"lines": lines or ["Text"]}

    def _create(self, view, anchor, point):
        result = super()._create(view, anchor, point)
        try:
            self.text.setFocus()
        except RuntimeError:
            pass
        return result

    def on_key(self, key, event):
        if key == QtCore.Qt.Key_Escape:
            _later(self.escape)
        return True

    def problem(self):
        if self.obj is not None and not self.text.toPlainText().strip():
            return tr("Type the leader's text (or Cancel).")
        return ""


class FeatureControlPanel(AnnotationPanel):
    """Fusion's Feature Control Frame (GD&T): characteristic, tolerance (diameter zone,
    material modifier), up to three datums with modifiers, and a second row for a
    composite frame. Click an edge for its leader (or empty paper for none)."""

    kind = "fcf"
    title = tr("Feature Control Frame")
    free = True
    first_hint = tr("Click an edge of a view for the leader (or empty paper for a frame alone).")
    place_hint = tr("Click where the frame goes.")

    def build(self, data):
        fcf = data.get("fcf") or {}
        row1 = fcf.get("row1") or {}
        row2 = fcf.get("row2") or {}
        self.char = _combo([c[1] for c in ac.CHARACTERISTICS])
        self.char.setObjectName("Fission180FcfCharacteristic")
        names = dict(ac.CHARACTERISTICS)
        self.char.setCurrentText(names.get(row1.get("char", "position"), "Position"))
        self.layout.addRow(tr("Characteristic"), self.char)
        self.rows = []
        for index, row in ((1, row1), (2, row2)):
            widgets = self._row(index, row)
            self.rows.append(widgets)
        self.composite = QtWidgets.QCheckBox(tr("Composite (a second row)"))
        self.composite.setObjectName("Fission180FcfComposite")
        self.composite.setChecked(bool(fcf.get("composite")) and bool(row2))
        self.layout.addRow(self.composite)
        self._row_widgets(2, self.composite.isChecked())
        self.char.currentTextChanged.connect(self.changed)
        self.composite.toggled.connect(self._composite)

    def _row(self, index, row):
        dia = QtWidgets.QCheckBox(tr("⌀ (a round zone)"))
        dia.setObjectName("Fission180FcfDiameter%d" % index)
        dia.setChecked(bool(row.get("dia", True)))  # (a position zone is round)
        tol = QtWidgets.QLineEdit(str(row.get("tol", "0.1" if index == 1 else "0.05")))
        tol.setObjectName("Fission180FcfTolerance%d" % index)
        mod = _combo([m[1] for m in ac.MODIFIERS])
        mod.setObjectName("Fission180FcfModifier%d" % index)
        mod.setCurrentIndex(
            [m[0] for m in ac.MODIFIERS].index(row.get("mod", ""))
            if row.get("mod", "") in [m[0] for m in ac.MODIFIERS]
            else 0
        )
        datums = []
        given = list(row.get("datums") or [])
        for d in range(3):
            letter = QtWidgets.QLineEdit(given[d][0] if d < len(given) else "")
            letter.setObjectName("Fission180FcfDatum%d_%d" % (index, d + 1))
            letter.setMaxLength(3)
            dmod = _combo([m[1] for m in ac.MODIFIERS])
            dmod.setObjectName("Fission180FcfDatumModifier%d_%d" % (index, d + 1))
            if d < len(given) and len(given[d]) > 1 and given[d][1] in [m[0] for m in ac.MODIFIERS]:
                dmod.setCurrentIndex([m[0] for m in ac.MODIFIERS].index(given[d][1]))
            datums.append((letter, dmod))

        def caption(text):
            return text if index == 1 else tr("{field} (row 2)", field=text)

        self.layout.addRow(caption(tr("Tolerance")), tol)
        self.layout.addRow(dia)
        self.layout.addRow(caption(tr("Material condition")), mod)
        for d, (letter, dmod) in enumerate(datums):
            line = QtWidgets.QWidget()
            box = QtWidgets.QHBoxLayout(line)
            box.setContentsMargins(0, 0, 0, 0)
            box.addWidget(letter, 1)
            box.addWidget(dmod, 2)
            name = (tr("Primary datum"), tr("Secondary datum"), tr("Tertiary datum"))[d]
            self.layout.addRow(caption(name), line)
            letter.textEdited.connect(self.changed)
            dmod.currentTextChanged.connect(self.changed)
        dia.toggled.connect(self.changed)
        tol.textEdited.connect(self.changed)
        mod.currentTextChanged.connect(self.changed)
        return {"dia": dia, "tol": tol, "mod": mod, "datums": datums}

    def _row_widgets(self, index, on):
        widgets = self.rows[index - 1]
        items = [widgets["dia"], widgets["tol"], widgets["mod"]] + [
            w.parentWidget() for w, _m in widgets["datums"]
        ]
        for widget in items:
            try:
                self.layout.setRowVisible(widget, on)
            except Exception:
                widget.setVisible(on)

    def _composite(self, on):
        self._row_widgets(2, on)
        self.changed()

    def _row_data(self, index):
        widgets = self.rows[index - 1]
        mods = [m[0] for m in ac.MODIFIERS]
        datums = []
        for letter, dmod in widgets["datums"]:
            text = letter.text().strip().upper()
            if text:
                datums.append([text, mods[dmod.currentIndex()]])
        names = [c[0] for c in ac.CHARACTERISTICS]
        return {
            "char": names[self.char.currentIndex()],
            "dia": widgets["dia"].isChecked(),
            "tol": _plain(widgets["tol"].text()),
            "mod": mods[widgets["mod"].currentIndex()],
            "datums": datums,
        }

    def fields(self):
        fcf = {"row1": self._row_data(1)}
        if self.composite.isChecked():
            fcf["row2"] = self._row_data(2)
            fcf["composite"] = True
        return {"fcf": fcf}

    def problem(self):
        rows = [1, 2] if self.composite.isChecked() else [1]
        for index in rows:
            text = self.rows[index - 1]["tol"].text().strip()
            if _float(text) is None:
                if index == 1:
                    return tr("Type the tolerance as a number (like 0.1).")
                return tr("Type the tolerance as a number (like 0.1) in row 2.")
        return ""


class DatumPanel(AnnotationPanel):
    """Fusion's Datum Identifier: a letter in a box, a triangle on the datum feature's
    edge."""

    kind = "datum"
    title = tr("Datum Identifier")
    place_hint = tr("Click where the datum's box goes.")

    def build(self, data):
        letter = data.get("letter") or drawing_annot.next_datum_letter(self.page)
        self.letter = QtWidgets.QLineEdit(letter)
        self.letter.setObjectName("Fission180DatumLetter")
        self.letter.setMaxLength(3)
        self.layout.addRow(tr("Datum"), self.letter)
        self.letter.textEdited.connect(self.changed)

    def fields(self):
        return {"letter": self.letter.text().strip().upper() or "A"}

    def problem(self):
        text = self.letter.text().strip()
        if not text:
            return tr("Type the datum's letter.")
        if not text.isalpha():
            return tr("A datum is named with letters (A, B, C...).")
        return ""


class SurfaceTexturePanel(AnnotationPanel):
    """Fusion's Surface Texture: the symbol (basic, material removal required or
    prohibited), the roughness, the lay and All around; on an edge, or with a leader when
    placed away from it."""

    kind = "texture"
    title = tr("Surface Texture")
    place_hint = tr("Click where the symbol goes (on the edge, or away from it for a leader).")

    def build(self, data):
        texture = data.get("texture") or {}
        self.kind_box = _combo([k[1] for k in ac.SURFACE_KINDS])
        self.kind_box.setObjectName("Fission180TextureKind")
        kinds = [k[0] for k in ac.SURFACE_KINDS]
        self.kind_box.setCurrentIndex(
            kinds.index(texture.get("kind", "removal"))
            if texture.get("kind", "removal") in kinds
            else 1
        )
        self.value = QtWidgets.QLineEdit(texture.get("value", "Ra 3.2"))
        self.value.setObjectName("Fission180TextureValue")
        self.lay = _combo(list(ac.LAYS), texture.get("lay", ""))
        self.lay.setObjectName("Fission180TextureLay")
        self.around = QtWidgets.QCheckBox(tr("All around"))
        self.around.setObjectName("Fission180TextureAllAround")
        self.around.setChecked(bool(texture.get("all_around")))
        self.layout.addRow(tr("Symbol"), self.kind_box)
        self.layout.addRow(tr("Roughness"), self.value)
        self.layout.addRow(tr("Lay", about="surface texture: the direction of the tool marks"), self.lay)
        self.layout.addRow(self.around)
        self.kind_box.currentTextChanged.connect(self.changed)
        self.value.textEdited.connect(self.changed)
        self.lay.currentTextChanged.connect(self.changed)
        self.around.toggled.connect(self.changed)

    def fields(self):
        kinds = [k[0] for k in ac.SURFACE_KINDS]
        return {
            "texture": {
                "kind": kinds[self.kind_box.currentIndex()],
                "value": self.value.text().strip(),
                "lay": self.lay.currentText(),
                "all_around": self.around.isChecked(),
            }
        }

    def _create(self, view, anchor, point):
        start = drawing_annot.page_point(view, anchor)
        if start is not None and math.hypot(point[0] - start[0], point[1] - start[1]) < 2.0:
            point = start  # the symbol stands on the edge
        return super()._create(view, anchor, point)


class WeldPanel(AnnotationPanel):
    """Fusion's Welding Symbol: click the joint's edge (the arrow goes there), then where the
    reference line starts; the weld type, the side (arrow side below the line, other side
    above, both), the size and length, All around, Field weld and a tail note."""

    kind = "weld"
    title = tr("Welding Symbol")
    first_hint = tr("Click the edge of the joint (the arrow points at it).")
    place_hint = tr("Click where the reference line starts.")

    def build(self, data):
        weld = data.get("weld") or {}
        types = [k[0] for k in ac.WELD_TYPES]
        sides = [k[0] for k in ac.WELD_SIDES]
        self.type_box = _combo([k[1] for k in ac.WELD_TYPES])
        self.type_box.setObjectName("Fission180WeldType")
        self.type_box.setCurrentIndex(types.index(weld.get("type", "fillet")))
        self.side_box = _combo([k[1] for k in ac.WELD_SIDES])
        self.side_box.setObjectName("Fission180WeldSide")
        self.side_box.setCurrentIndex(sides.index(weld.get("side", "arrow")))
        self.size = QtWidgets.QLineEdit(weld.get("size", ""))
        self.size.setObjectName("Fission180WeldSize")
        self.length = QtWidgets.QLineEdit(weld.get("length", ""))
        self.length.setObjectName("Fission180WeldLength")
        self.around = QtWidgets.QCheckBox(tr("All around"))
        self.around.setObjectName("Fission180WeldAllAround")
        self.around.setChecked(bool(weld.get("all_around")))
        self.field = QtWidgets.QCheckBox(tr("Field weld"))
        self.field.setObjectName("Fission180WeldField")
        self.field.setChecked(bool(weld.get("field")))
        self.tail = QtWidgets.QLineEdit(weld.get("tail", ""))
        self.tail.setObjectName("Fission180WeldTail")
        self.layout.addRow(tr("Weld"), self.type_box)
        self.layout.addRow(tr("Side"), self.side_box)
        self.layout.addRow(tr("Size"), self.size)
        self.layout.addRow(tr("Length"), self.length)
        self.layout.addRow(self.around)
        self.layout.addRow(self.field)
        self.layout.addRow(tr("Tail", about="welding symbol: the note at its end"), self.tail)
        self.type_box.currentTextChanged.connect(self.changed)
        self.side_box.currentTextChanged.connect(self.changed)
        for box in (self.size, self.length, self.tail):
            box.textEdited.connect(self.changed)
        self.around.toggled.connect(self.changed)
        self.field.toggled.connect(self.changed)

    def fields(self):
        return {
            "weld": {
                "type": ac.WELD_TYPES[self.type_box.currentIndex()][0],
                "side": ac.WELD_SIDES[self.side_box.currentIndex()][0],
                "size": self.size.text().strip(),
                "length": self.length.text().strip(),
                "all_around": self.around.isChecked(),
                "field": self.field.isChecked(),
                "tail": self.tail.text().strip(),
            }
        }


def _revisions(page):
    """The revision letters of the sheet's revision table (none: ["A"]), the newest last."""
    try:
        from . import drawing_revisions

        table = drawing_revisions.revision_table_of(page)
        revs = [r["Rev"] for r in drawing_revisions.rows_of(table) if r.get("Rev")] if table else []
    except Exception:
        revs = []
    return revs or ["A"]


class RevisionMarkerPanel(AnnotationPanel):
    """A revision marker: a triangle with a revision letter where something changed, one click
    on the sheet. The letter is one of the sheet's revision table (its newest by default)."""

    kind = "revmark"
    title = tr("Revision Marker")
    first_hint = tr("Click where the marker goes (next to what changed).")

    def build(self, data):
        revs = _revisions(self.page)
        self.rev = _combo(revs, data.get("rev") or revs[-1])
        self.rev.setObjectName("Fission180RevisionLetter")
        self.rev.setEditable(True)
        self.layout.addRow(tr("Revision"), self.rev)
        self.rev.currentTextChanged.connect(self.changed)

    def fields(self):
        return {"rev": self.rev.currentText().strip() or "A"}

    def on_press(self, point, event):
        if self.obj is not None:
            return True
        # (on a view: it moves with the view; elsewhere it stays on the paper)
        return self._create(view_at(self.page, point), None, point)


class RevisionCloudPanel(AnnotationPanel):
    """A revision cloud round what changed: click two corners; the cloud carries the
    revision's marker (a letter of the sheet's revision table)."""

    kind = "revcloud"
    title = tr("Revision Cloud")
    first_hint = tr("Click one corner of the area that changed.")
    place_hint = tr("Click the opposite corner.")

    def build(self, data):
        self.first = None
        revs = _revisions(self.page)
        self.rev = _combo(revs, data.get("rev") or revs[-1])
        self.rev.setObjectName("Fission180RevisionLetter")
        self.rev.setEditable(True)
        self.layout.addRow(tr("Revision"), self.rev)
        self.rev.currentTextChanged.connect(self.changed)

    def fields(self):
        return {"rev": self.rev.currentText().strip() or "A"}

    def on_press(self, point, event):
        if self.obj is not None:
            return True
        if self.first is None:
            self.first = point
            self.say(self.place_hint)
            return True
        x0, y0 = min(self.first[0], point[0]), min(self.first[1], point[1])
        w, h = abs(point[0] - self.first[0]), abs(point[1] - self.first[1])
        if w < 2.0 or h < 2.0:
            self.message.setText(tr("Click the opposite corner a little further away."))
            return True
        # (round part of a view: it moves with the view; elsewhere it stays on the paper)
        view = view_at(self.page, self.first) or view_at(self.page, point)
        base = drawing.view_position(view) if view is not None else (0.0, 0.0)
        data = {"kind": self.kind, "anchor": None, "off": [x0 - base[0], y0 - base[1]]}
        data["size"] = [w, h]
        data.update(self.fields())
        self.obj = drawing_annot.add_annotation(self.page, data, view)
        self.clear_overlay()
        self.say(tr("Choose the revision, then OK."))
        self.schedule()
        return True

    def on_move(self, point, event):
        if self._closed or self.obj is not None or self.first is None:
            return
        self.clear_overlay()
        a, b = self.first, point
        corners = [(a[0], a[1]), (b[0], a[1]), (b[0], b[1]), (a[0], b[1]), (a[0], a[1])]
        for p, q in zip(corners, corners[1:]):
            self.overlay_line(p, q, dashed=True)

    def escape(self):
        if self.obj is None and self.first is not None:
            self.first = None
            self.clear_overlay()
            self.say(self.first_hint)
            return
        super().escape()


class HoleNotePanel(AnnotationPanel):
    """Fusion's Hole and Thread Note: click a hole's edge (a circle) on a view, then where
    the note goes. The note says what the hole is (size, depth or THRU, counterbore or
    countersink, the thread, "4x" for the holes of one Hole step) and follows the hole when
    the design changes (drawing_holenote.py). The command stays for the next hole, as Dimension
    does: Esc or OK keeps what was placed, Cancel takes it away."""

    kind = "holenote"
    title = tr("Hole and Thread Note")
    icon = "dw_text"
    first_hint = tr("Click the edge of a hole (a circle) on a view.")
    place_hint = tr("Click where the note goes.")

    def build(self, data):
        self.made = 0
        self.shown = QtWidgets.QLabel("\n".join(data.get("text") or []))
        self.shown.setObjectName("Fission180HoleNoteText")
        self.shown.setWordWrap(True)
        self.layout.addRow(tr("Note"), self.shown)

    def on_press(self, point, event):
        if self.obj is not None:
            return True
        if self.view is None and self.anchor is None:
            from . import drawing_holenote

            view, name, local = _pick(self, point, curve="circle", want_vertex=False)
            if view is None or name is None:
                self.message.setText(drawing_holenote.NOT_A_HOLE)
                return True
            anchor = drawing_annot.make_anchor(view, name, local)
            sig = anchor.get("sig") or []
            info = None
            if len(sig) >= 3:
                info = drawing_holenote.info_at(view, (sig[0], sig[1]), sig[2])
            if info is None:
                self.message.setText(drawing_holenote.NOT_A_HOLE)
                return True
            self.view, self.anchor = view, anchor
            self.message.setText("")
            self.say(self.place_hint)
            return True
        return self._create(self.view, self.anchor, point)

    def _create(self, view, anchor, point):
        from . import drawing_holenote

        try:
            note = drawing_holenote.add_note(self.page, view, anchor, point)
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            return True
        self.made += 1
        self.view = self.anchor = None
        self.message.setText("")
        self.clear_overlay()
        self.shown.setText("\n".join(drawing_annot.annotation_data(note).get("text") or []))
        self.say(tr("The note is placed. Click the next hole, or Enter / Esc to finish."))
        self.schedule()
        return True

    def escape(self):
        if self.made and self.anchor is None:
            taskui.press_dialog_button("accept")
            return
        super().escape()

    def accept(self):
        if self.made:
            return DrawingPanel.accept(self)
        return super().accept()


PANELS = {
    "leader": LeaderPanel,
    "holenote": HoleNotePanel,
    "weld": WeldPanel,
    "revmark": RevisionMarkerPanel,
    "revcloud": RevisionCloudPanel,
    "fcf": FeatureControlPanel,
    "datum": DatumPanel,
    "texture": SurfaceTexturePanel,
}


# ------------------------------------------------------------------ Edge Extension
class EdgeExtensionPanel(DrawingPanel):
    """Fusion's Edge Extension: click two straight edges; thin lines extend them to where
    they meet (a rounded corner's sharp corner) and a point there takes dimensions."""

    title = tr("Edge Extension")
    icon = "dw_centerline"

    def __init__(self, page):
        super().__init__(page, tr("Edge Extension"))
        self.first = None
        self.made = 0
        self.finish_layout()
        self.say(tr("Click the first of two straight edges."))

    def on_press(self, point, event):
        view, name, _local = pick_at(
            self.page, point, self.tolerance(), want_vertex=False, curve="line"
        )
        info = drawing.edge_info(view, name) if view is not None and name else None
        if info is None or info["kind"] != "line":
            self.message.setText(tr("Click a straight edge."))
            return True
        self.message.setText("")
        if self.first is None or not drawing.same(self.first[0], view):
            self.first = (view, name)
            self.say(tr("Click the second edge."))
            return True
        try:
            drawing.add_edge_extension(view, self.first[1], name)
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            return True
        self.first = None
        self.made += 1
        view.requestPaint()
        self.schedule()
        self.say(tr("Edges extended. Click two more edges, or Enter / Esc."))
        return True

    def escape(self):
        taskui.press_dialog_button("accept")


# ------------------------------------------------------------------ commands
class _Command(drawing_ui._Base):
    panel = None

    def run(self):
        drawing_ui._start(self.panel)


class EditDimensionCommand(drawing_ui._Base):
    title = tr("Edit Dimension")
    tip = tr("The Dimension dialog of the selected dimension (or double-click it)")
    icon = "dw_dimension"

    def run(self):
        page = drawing_ui._need_page()
        if page is None:
            return
        dims = [o for o in _selected_on(page) if o.TypeId == drawing.DIMENSION]
        if len(dims) != 1:
            commands.tell(tr("Select one dimension on the sheet (or double-click it)."))
            return
        edit(dims[0])


class OrdinateCommand(_Command):
    title = tr("Ordinate Dimension")
    tip = tr("Distances from one origin, each value at the end of a leader")
    icon = "dw_dimension"
    panel = OrdinatePanel


class BaselineCommand(_Command):
    title = tr("Baseline Dimension")
    tip = tr("Dimensions from one end of an existing dimension, stacked")
    icon = "dw_dimension"
    panel = BaselinePanel


class ChainCommand(_Command):
    title = tr("Chain Dimension")
    tip = tr("Dimensions one after the other, on the line of an existing dimension")
    icon = "dw_dimension"
    panel = ChainPanel


class ArcLengthCommand(_Command):
    title = tr("Arc Length Dimension")
    tip = tr("The length along an arc")
    icon = "dw_dimension"
    panel = ArcLengthPanel


class LeaderCommand(_Command):
    title = tr("Leader")
    tip = tr("An arrow on an edge and a note")
    icon = "dw_text"
    panel = LeaderPanel


class WeldCommand(_Command):
    title = tr("Welding Symbol")
    tip = tr("A weld's type, side, size and length on its joint")
    icon = "dw_symbol"
    panel = WeldPanel


class RevisionMarkerCommand(_Command):
    title = tr("Revision Marker")
    tip = tr("A triangle with a revision letter next to what changed")
    icon = "dw_symbol"
    panel = RevisionMarkerPanel


class RevisionCloudCommand(_Command):
    title = tr("Revision Cloud")
    tip = tr("A cloud round what changed, with its revision's letter")
    icon = "dw_symbol"
    panel = RevisionCloudPanel


class HoleNoteCommand(_Command):
    title = tr("Hole and Thread Note")
    tip = tr("What a hole or thread is (size, depth, thread, count), on its edge")
    icon = "dw_text"
    panel = HoleNotePanel


class FeatureControlCommand(_Command):
    title = tr("Feature Control Frame")
    tip = tr("A geometric tolerance (GD&T) with its datums")
    icon = "dw_symbol"
    panel = FeatureControlPanel


class DatumCommand(_Command):
    title = tr("Datum Identifier")
    tip = tr("A datum letter on a feature's edge")
    icon = "dw_symbol"
    panel = DatumPanel


class SurfaceTextureCommand(_Command):
    title = tr("Surface Texture")
    tip = tr("A surface finish symbol (roughness, lay)")
    icon = "dw_symbol"
    panel = SurfaceTexturePanel


class EdgeExtensionCommand(_Command):
    title = tr("Edge Extension")
    tip = tr("Extend two edges to where they meet (a rounded corner's sharp corner)")
    icon = "dw_centerline"
    panel = EdgeExtensionPanel


COMMANDS = {
    "Fission180_DrawingEditDimension": EditDimensionCommand,
    "Fission180_DrawingOrdinateDimension": OrdinateCommand,
    "Fission180_DrawingBaselineDimension": BaselineCommand,
    "Fission180_DrawingChainDimension": ChainCommand,
    "Fission180_DrawingArcLengthDimension": ArcLengthCommand,
    "Fission180_DrawingLeader": LeaderCommand,
    "Fission180_DrawingHoleNote": HoleNoteCommand,
    "Fission180_DrawingWeldingSymbol": WeldCommand,
    "Fission180_DrawingRevisionMarker": RevisionMarkerCommand,
    "Fission180_DrawingRevisionCloud": RevisionCloudCommand,
    "Fission180_DrawingFeatureControlFrame": FeatureControlCommand,
    "Fission180_DrawingDatumIdentifier": DatumCommand,
    "Fission180_DrawingSurfaceTexture": SurfaceTextureCommand,
    "Fission180_DrawingEdgeExtension": EdgeExtensionCommand,
}
