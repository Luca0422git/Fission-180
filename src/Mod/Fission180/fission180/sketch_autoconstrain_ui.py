# SPDX-License-Identifier: LGPL-2.1-or-later
"""SKETCH > CONSTRAINTS > AutoConstrain, and FINISH SKETCH > Finish with AutoConstrain, in an
open sketch (what is proposed, and Fusion's behaviour with its sources:
sketch_autoconstrain.py).

The panel at the top of the sketch panel lists the results, the one with the fewest dimensions
first; the one that is lit is drawn over the sketch (its dimensions with their values, a short
sign on each curve it holds) and nothing is in the sketch until OK, one undo step. A click on
a point of the sketch makes it the datum; a click elsewhere puts the datum back on the origin.
Modify Geometry lets lines that are nearly level, ends that nearly meet... be put right by up
to the Tolerance; what moves is drawn too. Enter is OK, Esc is Cancel.
"""

from . import design_units, length_spin
from . import log, sketch_draw as draw, sketch_panel_buttons, theme, transactions, warn
from . import sketch_autoconstrain as engine
from . import sketch_autoconstrain_core as core
from . import sketch_infer_core as icore
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tjoin, tr, trn
from .sketch_explain_core import capital

SIZE_COLOUR, SIGN_COLOUR, BACKING = "#9fd4ff", "#ffc04d", "#232830"
MAX_SIGNS = 300  # beyond: the sizes alone (a drawing of hundreds of curves is no picture then)
SIGNS = {
    "Horizontal": tr("level", about="a line that is horizontal"),
    "Vertical": tr("upright", about="a line that is vertical"),
    "Parallel": tr("parallel", about="a line"),
    "Perpendicular": tr("square", about="two lines at a right angle"),
    "Equal": "=",
    "Tangent": tr("tangent", about="a curve"),
    "Symmetric": tr("sym", about="short for symmetric"),
    "Block": tr("fixed", about="a curve that cannot move"),
}


def signs(result):
    """([(place, word)], [dots]) for the relations of a result: a word beside each curve, a dot
    where points are joined or lie on a curve."""
    words, dots = {}, []
    curves = result.curves

    def middle(g):
        c = curves.get(g)
        if c is None:
            return None
        if c["kind"] == "line":
            (ax, ay), (bx, by) = c["pts"][1], c["pts"][2]
            return ((ax + bx) / 2.0, (ay + by) / 2.0)
        return c["pts"].get(3, c["pts"].get(1))

    def point(ref):
        if tuple(ref) == core.ORIGIN:
            return (0.0, 0.0)
        c = curves.get(ref[0])
        return c["pts"].get(ref[1]) if c is not None else None

    for args in result.accepted:
        kind = args[0]
        if kind in ("Coincident", "PointOnObject"):
            dots.append(point(args[1:3]))
        elif kind == "Symmetric":
            for ref in (args[1:3], args[3:5]):
                words.setdefault(point(ref), []).append(SIGNS[kind])
        elif kind in ("Horizontal", "Vertical") and len(args) == 5:
            for ref in (args[1:3], args[3:5]):
                words.setdefault(point(ref), []).append(SIGNS[kind])
        elif kind in SIGNS:
            if kind == "Tangent" and len(args) == 5:
                words.setdefault(point(args[1:3]), []).append(SIGNS[kind])
            else:
                for g in core.curves_of(args):
                    words.setdefault(middle(g), []).append(SIGNS[kind])
    out = [
        (place, tjoin(" ", sorted(set(names)))) for place, names in words.items() if place is not None
    ]
    return out, [d for d in dots if d is not None]


def size_text(args):
    import math

    from .sketch_dimension_tool import _fmt

    kind, value = args[0], args[-1]
    if kind == "Angle":
        return "%.1f°" % math.degrees(value)
    return {"Diameter": "⌀ ", "Radius": "R "}.get(kind, "") + _fmt(value)


def size_lines(result, args, cursor):
    """The polylines of one dimension of a result, as Sketch Dimension draws it."""
    import math

    from . import sketch_dimension_core as dims

    curves = result.curves
    kind = args[0]

    def point(ref):
        return (0.0, 0.0) if tuple(ref) == core.ORIGIN else curves[ref[0]]["pts"][ref[1]]

    if kind in ("DistanceX", "DistanceY"):
        return dims.linear_preview(kind, point(args[1:3]), point(args[3:5]), cursor)
    if kind == "Distance":
        c = curves[args[1]]
        return dims.linear_preview(kind, c["pts"][1], c["pts"][2], cursor)
    if kind in ("Radius", "Diameter"):
        c = curves[args[1]]
        return dims.radial_preview(c["pts"][3], c["r"], cursor, kind == "Diameter")
    corner = point(args[1:3])
    u, v = curves[args[1]]["out"][args[2]], curves[args[3]]["out"][args[4]]
    far = math.hypot(cursor[0] - corner[0], cursor[1] - corner[1])
    start = math.atan2(u[1], u[0])
    turn = (math.atan2(v[1], v[0]) - start) % (2 * math.pi)
    return [draw.arc_points(corner, far * 0.8, start, start + turn, 24)]


class AutoConstrain(draw.DrawTool):
    title = tr("AutoConstrain")
    command = "Fission180_SketchAutoConstrain"
    repeat = False
    snap_dot = False
    finish_after = False  # Finish with AutoConstrain: OK closes the sketch too

    def __init__(self, session):
        super().__init__(session)
        self.datum = core.ORIGIN
        self.modify = False
        self.tolerance = design_units.start_length(engine.DEFAULT_TOLERANCE)
        self.fix_splines = False
        self.results = []
        self.chosen = 0
        self.problem = ""
        self.note = ""
        self.box = None
        self.texts = None
        self.shown = []  # what the preview says beside the curves (tests)
        self._looked = None  # the sketch as it was when the results were worked out

    def steps(self):
        return 1

    def prompt(self):
        if self.results:
            return tr("OK (or Enter) adds the lit result; a click on a point makes it the datum.")
        return tr("nothing to add.")

    def start(self):
        super().start()
        try:
            self.box = AutoConstrainBox(self)
        except Exception as exc:
            warn("AutoConstrain: %s" % exc)
        self.work()

    def stop(self):
        box, self.box = self.box, None
        if box is not None:
            box.close_box()
        self._drop_texts()
        super().stop()

    def use_selection(self, selection):
        """A point selected first is the datum (Fusion)."""
        points = [item for item in selection or [] if item[1]]
        if len(points) == 1 and points[0] != core.ORIGIN:
            self.datum = tuple(points[0])
            self.work()
        try:
            import FreeCADGui as Gui

            Gui.Selection.clearSelection()
        except Exception:
            pass

    # -- the results ------------------------------------------------------------------------
    def _state_now(self):
        sketch = self.sketch
        try:
            places = [sorted(engine.describe(0, g)["pts"].items()) for g in sketch.Geometry]
            return len(sketch.Constraints), repr(places)
        except Exception:
            return None

    def work(self):
        """Work the results out anew (the datum, the tolerance or the sketch changed)."""
        self.problem, self.note, self.results, self.chosen = "", "", [], 0
        self._looked = self._state_now()
        QtWidgets.QApplication.setOverrideCursor(QtGui.QCursor(QtCore.Qt.WaitCursor))
        try:
            tolerance = self.tolerance if self.modify else 0.0
            self.results = engine.propose(
                self.sketch, self.datum, tolerance, fix_splines=self.fix_splines
            )
        except engine.AutoConstrainError as exc:
            self.problem = str(exc)
            log("AutoConstrain: %s" % exc)
        except Exception as exc:
            self.problem = tr("no result could be worked out ({reason})", reason=str(exc))
            warn("AutoConstrain: %s" % exc)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        if not self.problem and not self.modify:
            self.note = self._nearly()
        self.refresh()

    def _nearly(self):
        try:
            lines, gaps = core.near_misses(
                engine.read(self.sketch), max(self.tolerance, engine.DEFAULT_TOLERANCE)
            )
        except Exception as exc:
            warn("AutoConstrain: %s" % exc)
            return ""
        found = []
        if lines:
            found.append(
                trn("{n} line is nearly level or upright", "{n} lines are nearly level or upright", lines)
            )
        if gaps:
            found.append(
                trn("{n} end nearly meets", "{n} ends nearly meet", gaps)
            )
        if not found:
            return ""
        what = found[0] if len(found) == 1 else tr("{names} and {last}", names=found[0], last=found[1])
        return tr("{problem}: tick Modify Geometry to put that right.", problem=what)

    def result(self):
        return self.results[self.chosen] if 0 <= self.chosen < len(self.results) else None

    def choose(self, row):
        if 0 <= row < len(self.results) and row != self.chosen:
            self.chosen = row
            self.refresh()

    def refresh(self):
        try:
            self.show()
        except Exception as exc:
            warn("AutoConstrain: the preview: %s" % exc)
        if self.box is not None:
            self.box.refresh()
        self._tell()

    def undone(self):
        super().undone()
        if self.active:
            self.datum = core.ORIGIN
            self.work()

    # -- the preview ----------------------------------------------------------------------------
    def _drop_texts(self):
        if self.texts is not None:
            try:
                self.preview.root.removeChild(self.texts)
            except Exception:
                pass
            self.texts = None

    def show(self):
        self._drop_texts()
        self.shown = []
        result = self.result()
        if result is None:
            self.preview.clear()
            return
        places = engine.layout(result.curves, result.accepted)
        lines, texts = [], []
        for i, cursor in places.items():
            args = result.accepted[i]
            lines += size_lines(result, args, cursor)
            texts.append((cursor, size_text(args), SIZE_COLOUR))
        words, dots = signs(result)
        if len(words) <= MAX_SIGNS:
            texts += [(place, word, SIGN_COLOUR) for place, word in words]
        moved = [
            [(p.x, p.y) for p in curve.discretize(48)]
            for curve in result.moved.values()
            if curve.TypeId != engine.POINT
        ]
        datum = engine.read(self.sketch).points.get(self.datum, (0.0, 0.0))
        self.preview.show(picked=moved, marks=lines, points=dots + [datum])
        self.texts = _text_node(texts)
        self.preview.root.addChild(self.texts)
        self.shown = [text for _p, text, _c in texts]

    # -- the datum ----------------------------------------------------------------------------
    def released(self, press_snap, snap, moved):
        if moved > 4:
            return
        found = icore.nearest_vertex(
            press_snap.raw, self.geometry().verts, draw.pick_pixels() * self._px()
        )
        points = engine.read(self.sketch).points
        datum = tuple(found[0]) if found is not None and tuple(found[0]) in points else core.ORIGIN
        if datum != self.datum:
            self.datum = datum
            self.work()
        elif found is None:
            self.say(tr("click a point of the sketch to measure from it."))

    def moved(self, snap):
        pass

    # -- OK --------------------------------------------------------------------------------------
    def enter_without_values(self):
        self.accept_box()
        return True

    def on_finish(self):
        if self.result() is not None:
            self.accept_box(stop=False)

    def accept_box(self, stop=True):
        """OK: the lit result goes into the sketch (one undo step)."""
        from . import commands

        result = self.result()
        if result is None:
            self.say(self.problem or tr("nothing to add"))
            return
        if self._state_now() != self._looked:
            self.work()
            self.say(tr("the sketch changed meanwhile: these are the results for it now."))
            return
        doc = self.doc
        doc.openTransaction(self.title)
        try:
            from . import preview

            with preview.quiet():
                engine.apply(self.sketch, result)
        except Exception as exc:
            transactions.close(doc, abort=True)
            self.problem = tr("{reason}. The sketch is as it was.", reason=str(exc))
            self.results = []
            self.refresh()
            self.say(self.problem)
            log("AutoConstrain: refused: %s" % exc)
            return
        transactions.close(doc)
        text = tr("AutoConstrain: {constraints} added.", constraints=core.counted(result.accepted))
        if result.left:
            free = engine.curve_words(self.sketch, result.loose)
            text = tjoin(" ", [text, tr("Still free: {curves}.", curves=free)])
        else:
            text = tjoin(" ", [text, tr("The sketch is fully constrained.")])
        finish = self.finish_after and stop
        if stop:
            self.stop()
        commands.tell(text)
        if finish:
            from . import sketch_mode

            QtCore.QTimer.singleShot(0, sketch_mode.finish_sketch)


class FinishWithAutoConstrain(AutoConstrain):
    """Fusion's Finish with AutoConstrain. Fusion closes the sketch and runs the tool; here the
    results are chosen while the sketch is still open (they are drawn in it), and OK closes
    it. With nothing to add it is Finish Sketch."""

    title = tr("Finish with AutoConstrain")
    command = "Fission180_FinishAutoConstrain"
    finish_after = True

    def start(self):
        super().start()
        if self.active and self.problem:
            from . import commands, sketch_mode

            reason = self.problem
            self.stop()
            commands.tell(tr("The sketch is finished: {reason}.", reason=reason.rstrip(".")))
            QtCore.QTimer.singleShot(0, sketch_mode.finish_sketch)


def _text_node(texts):
    """The words of the preview on small dark boxes (Qt's pictures, so they are sharp and read
    over the lines they lie on), the same size at any zoom."""
    from pivy import coin

    from . import handle_look
    from .handles3d import _label_picture

    ratio = handle_look._pixel_ratio()
    root = coin.SoSeparator()
    made = {}
    for place, words, colour in texts:
        picture = made.get((words, colour))
        if picture is None:
            data, width, height = _label_picture(words, (BACKING, BACKING, colour), ratio)
            picture = made[(words, colour)] = coin.SoImage()
            picture.vertAlignment = coin.SoImage.HALF
            picture.horAlignment = coin.SoImage.CENTER
            picture.image.setValue(coin.SbVec2s(width, height), 4, data)
        one = coin.SoSeparator()
        move = coin.SoTranslation()
        move.translation.setValue(place[0], place[1], 0.0)
        one.addChild(move)
        one.addChild(picture)
        root.addChild(one)
    return root


class AutoConstrainBox(theme.OwnBackground, QtWidgets.QFrame):
    """The AutoConstrain panel at the top of the sketch panel."""

    def __init__(self, tool):
        from . import sketch_palette

        panel = sketch_palette.sketch_panel()
        super().__init__(panel)
        self.tool = tool
        self.setObjectName("Fission180AutoConstrain")
        self.setStyleSheet(
            sketch_palette.STYLE.replace("Fission180SketchPalette", self.objectName())
        )
        layout = QtWidgets.QFormLayout(self)
        title = QtWidgets.QLabel(tr("AUTOCONSTRAIN"))
        title.setProperty("role", "title")
        layout.addRow(title)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180AutoConstrainResults")
        self.list.setWordWrap(True)
        self.list.setFocusPolicy(QtCore.Qt.NoFocus)
        self.list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(self._row)
        layout.addRow(self.list)
        self.datum = QtWidgets.QLabel("")
        self.datum.setObjectName("Fission180AutoConstrainDatum")
        self.datum.setToolTip(
            tr("Where places are measured from. Click a point of the sketch to change it.")
        )
        layout.addRow(tr("Datum"), self.datum)
        self.modify = QtWidgets.QCheckBox(tr("Modify Geometry"))
        self.modify.setObjectName("Fission180AutoConstrainModify")
        self.modify.setToolTip(
            tr("Curves may move by up to the tolerance: nearly level lines become level, ends "
            "that nearly meet are joined")
        )
        self.modify.setFocusPolicy(QtCore.Qt.NoFocus)
        self.modify.toggled.connect(lambda on: self._set("modify", bool(on)))
        layout.addRow(self.modify)
        self.tolerance = length_spin.LengthSpin()
        self.tolerance.setObjectName("Fission180AutoConstrainTolerance")
        self.tolerance.setRange(0.001, engine.MAX_TOLERANCE)
        self.tolerance.setSingleStep(design_units.start_length(0.05))
        self.tolerance.setKeyboardTracking(False)  # (worked out when the number is typed whole)
        self.tolerance.setValue(tool.tolerance)
        self.tolerance.valueChanged.connect(lambda v: self._set("tolerance", float(v)))
        self.tolerance_caption = QtWidgets.QLabel(tr("Tolerance"))
        layout.addRow(self.tolerance_caption, self.tolerance)
        self.splines = QtWidgets.QCheckBox(tr("Fix splines and ellipses in place"))
        self.splines.setObjectName("Fission180AutoConstrainFixSplines")
        self.splines.setToolTip(
            tr("Sizes hold a spline's ends, not its middle, and nothing of an imported ellipse without "
            "axes. Ticked, such a curve is fixed where it is; "
            "Fix/Unfix frees it again")
        )
        self.splines.setFocusPolicy(QtCore.Qt.NoFocus)
        self.splines.toggled.connect(lambda on: self._set("fix_splines", bool(on)))
        layout.addRow(self.splines)
        self.hint = QtWidgets.QLabel("")
        self.hint.setObjectName("Fission180AutoConstrainHint")
        self.hint.setWordWrap(True)
        layout.addRow(self.hint)
        self.ok = QtWidgets.QPushButton(tr("OK"))
        self.ok.setObjectName("Fission180AutoConstrainOK")
        self.ok.clicked.connect(lambda: QtCore.QTimer.singleShot(0, self._ok))
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180AutoConstrainCancel")
        cancel.clicked.connect(lambda: QtCore.QTimer.singleShot(0, self._cancel))
        for button in (self.ok, cancel):
            button.setFocusPolicy(QtCore.Qt.NoFocus)
        row = sketch_panel_buttons.box(self.ok, cancel)
        layout.addRow(row)
        if panel is not None and panel.layout() is not None:
            panel.layout().insertWidget(0, self)
        self.show()
        sketch_panel_buttons.float_buttons(self, row)

    def _set(self, key, value):
        """A choice changed: worked out once the click is done."""
        try:
            setattr(self.tool, key, value)
            QtCore.QTimer.singleShot(0, self._work)
        except Exception as exc:
            warn("AutoConstrain: %s" % exc)

    def _work(self):
        try:
            if self.tool.active:
                self.tool.work()
        except Exception as exc:
            warn("AutoConstrain: %s" % exc)

    def _row(self, row):
        try:
            self.tool.choose(row)
        except Exception as exc:
            warn("AutoConstrain: %s" % exc)

    def refresh(self):
        tool = self.tool
        self.list.blockSignals(True)
        self.list.clear()
        for r in tool.results:
            self.list.addItem(tjoin("\n", [r.title, r.text]))
        self.list.setCurrentRow(tool.chosen if tool.results else -1)
        self.list.blockSignals(False)
        height = sum(self.list.sizeHintForRow(i) for i in range(self.list.count()))
        self.list.setFixedHeight(height + 2 * self.list.frameWidth() + 4)
        self.list.setVisible(bool(tool.results))
        if tool.datum == core.ORIGIN:
            self.datum.setText(tr("Origin (click a point to change it)"))
        else:
            place = engine.read(tool.sketch).points.get(tool.datum, (0.0, 0.0))
            self.datum.setText(tr("Point at {x}, {y}", x="%.3g" % place[0], y="%.3g" % place[1]))
        for widget in (self.tolerance, self.tolerance_caption):
            widget.setVisible(tool.modify)
        result = tool.result()
        self.splines.setVisible(
            tool.fix_splines or (result is not None and engine.free_spline(tool.sketch, result))
        )
        self.hint.setText(self._words())
        self.ok.setEnabled(tool.result() is not None)

    def _words(self):
        tool = self.tool
        if tool.problem:
            return "⚠ " + capital(tool.problem) + "."
        result = tool.result()
        said = []
        if result is not None and not result.whole:
            said.append(tr("This is a big sketch: the search stopped before the end."))
        if result is not None and result.left:
            said.append(tr("Still free: {curves}.", curves=engine.curve_words(tool.sketch, result.loose)))
            if not engine.free_spline(tool.sketch, result):
                said.append(tr("Give it a size, or Fix it."))
        if result is not None and result.moved:
            said.append(
                trn(
                    "{n} curve moves a little (drawn blue).",
                    "{n} curves move a little (drawn blue).",
                    len(result.moved),
                )
            )
        if tool.note:
            said.append(tool.note)
        said.append(tr("Nothing is in the sketch until OK."))
        return tjoin(" ", said)

    def _ok(self):
        try:
            self.tool.accept_box()
        except Exception as exc:
            warn("AutoConstrain: %s" % exc)

    def _cancel(self):
        try:
            self.tool.stop()
        except Exception as exc:
            warn("AutoConstrain: %s" % exc)

    def close_box(self):
        try:
            self.hide()
            self.setParent(None)
            self.deleteLater()
        except Exception:
            pass


def _command(tool, icon, tip):
    from .sketch_draw_ui import _command as make

    return make(tool, icon, tip)


COMMANDS = {
    "Fission180_SketchAutoConstrain": _command(
        AutoConstrain,
        "c_auto",
        tr("Find the constraints and dimensions a sketch still misses: choose a result, see it "
        "drawn, OK"),
    ),
    "Fission180_FinishAutoConstrain": _command(
        FinishWithAutoConstrain,
        "finish_sketch",
        tr("Give the sketch the constraints and dimensions it misses, then close it"),
    ),
}
