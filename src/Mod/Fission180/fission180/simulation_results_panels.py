# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RESULTS tab's dialogs: Surface Probes, Point Probes, Slice Plane and Iso-surface (task
panels with Close / OK, nothing to undo: they only change what is drawn), Results Details,
Report, Reaction Force, Solver Data, and the solve run from out-of-date results when sim-ui's
Solve command is not there. The controller
is simulation_results_ui.py; the rules simulation_results_core.py.
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from . import length_spin
from . import log, mirror, screens, simulation, taskui, typed_number, ui_icon, warn
from . import simulation_core as sim
from . import simulation_nonlinear_core as nl
from . import simulation_results as results_data
from . import simulation_results_core as core
from . import simulation_steps_core as steps_core
from . import simulation_studies_core as rules
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items
from .number_box import NumberBox
from .i18n import shown as as_shown, tfmt, tjoin, tr, trn


def studies_with_results(doc):
    from . import simulation_results_ui as results_ui

    return results_ui.studies_with_results(doc)


OPEN = {
    "animation": None,
    "details": None,
    "report": None,
    "reactions": None,
    "solve": None,
    "range": None,
    "compare": None,
    "solver": None,
    "convergence": None,
}

PANEL_STYLE = """
QLabel[role="dim"] { color: #c3cad4; }
QLabel[role="warning"] { color: #ffcc66; }
"""


def _finish_open():
    from . import commands

    return commands.finish_open_dialog()


def _main():
    return Gui.getMainWindow()


# -- Surface Probes --------------------------------------------------------------------------------
class _Hover:
    """The value under the mouse while a probe dialog is open (Fusion shows it as the mouse
    moves over the result; a click places the probe). Mouse moves are taken at most every
    40 ms (a ray against the whole surface each time)."""

    def __init__(self, session, callbacks, inside):
        self.session = session
        self.inside = inside
        self.place = None
        self.closed = False
        self.timer = QtCore.QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._update)
        self.watch = None
        try:
            callbacks.append(
                (
                    "SoLocation2Event",
                    session.view.addEventCallback("SoLocation2Event", self._moved),
                )
            )
            if session.gl is not None:  # the mouse leaving the 3D view takes the value away
                self.watch = _LeaveWatch(self)
                session.gl.installEventFilter(self.watch)
        except Exception as exc:
            warn("probes: no value under the mouse: %s" % exc)

    def left(self):
        """The mouse left the 3D view: the value under it goes, a moment later. Never inside
        Qt's own handling of the Leave: a design closed while the probes are open sends one
        while its 3D view is being destroyed, and drawing the tags then (they ask the view
        where each tag is) crashed Fission 180."""
        self.place = None
        try:
            self.timer.stop()
        except RuntimeError:
            pass
        QtCore.QTimer.singleShot(0, self._clear)

    def _live(self):
        """The hover's results still show in a 3D view that still exists."""
        from .simulation_results_view import _alive

        session = self.session
        return not self.closed and bool(session.active) and _alive(session.gl)

    def _clear(self):
        try:
            if self._live():
                self.session.set_hover(None)
        except Exception as exc:
            warn("probes: %s" % exc)

    def _moved(self, info):
        try:
            if self.closed:
                return
            self.place = info.get("Position")
            if not self.timer.isActive():
                self.timer.start()
        except Exception as exc:
            warn("probes: %s" % exc)

    def _update(self):
        try:
            if self.place is None or not self._live():
                return
            x, y = self.place
            self.session.set_hover(x, y, self.inside)
        except Exception as exc:
            warn("probes: %s" % exc)

    def stop(self):
        self.closed = True
        try:
            self.timer.stop()
        except RuntimeError:
            pass
        try:
            self.session.forget_rays()  # what the hover's rays kept (the dialog closes)
        except Exception:
            pass
        watch, self.watch = self.watch, None
        if watch is not None:
            try:
                if self.session.gl is not None:
                    self.session.gl.removeEventFilter(watch)
            except RuntimeError:
                pass
        try:
            self.session.set_hover(None)
        except Exception:
            pass


class _LeaveWatch(QtCore.QObject):
    """Tells the hover when the mouse leaves the 3D view."""

    def __init__(self, hover):
        super().__init__()
        self.hover = hover

    def eventFilter(self, _obj, event):
        try:
            if event.type() == QtCore.QEvent.Leave:
                self.hover.left()
        except Exception as exc:
            warn("probes: %s" % exc)
        return False


def _stop_hover(panel):
    hover = getattr(panel, "hover", None)
    if hover is not None:
        hover.stop()


class ProbePanel:
    """Surface Probes: each click on the result adds a probe (a tag with the value there) until
    Close; Clear All removes them. The probes stay on the result after Close (Fusion)."""

    title = tr("Surface Probes")

    def __init__(self, session):
        self.session = session
        self._closed = False
        self._press = None
        self.form = QtWidgets.QWidget()
        self.form.setObjectName("Fission180SimProbes")
        self.form.setWindowTitle(self.title)
        self.form.setWindowIcon(ui_icon("simr_probe"))
        self.form.setStyleSheet(PANEL_STYLE)
        box = QtWidgets.QVBoxLayout(self.form)
        hint = QtWidgets.QLabel(
            tr("Click on the result to read the value there. Each click adds a probe; they show "
            "the result chosen in the legend.")
        )
        hint.setWordWrap(True)
        box.addWidget(hint)
        self.listing = QtWidgets.QListWidget()
        self.listing.setObjectName("Fission180SimProbeList")
        box.addWidget(self.listing)
        row = QtWidgets.QHBoxLayout()
        self.remove_button = QtWidgets.QPushButton(tr("Remove"))
        self.remove_button.setObjectName("Fission180SimProbeRemove")
        self.remove_button.clicked.connect(self.remove)
        row.addWidget(self.remove_button)
        self.clear_button = QtWidgets.QPushButton(tr("Clear All"))
        self.clear_button.setObjectName("Fission180SimProbeClear")
        self.clear_button.clicked.connect(self.clear)
        row.addWidget(self.clear_button)
        row.addStretch(1)
        layout_items.add_layout(box, row)
        self.callbacks = []
        try:
            view = session.view
            self.callbacks.append(
                ("SoMouseButtonEvent", view.addEventCallback("SoMouseButtonEvent", self._mouse))
            )
        except Exception as exc:
            warn("Surface Probes: clicks unavailable: %s" % exc)
        self.hover = _Hover(session, self.callbacks, inside=False)
        self._guards = []
        try:
            from . import preview

            self._guards = [preview.EscapeCancels(self)]
        except Exception as exc:
            warn("Surface Probes: keys unavailable: %s" % exc)
        session.panels.append(self)
        taskui.set_current(self)
        self.refresh()

    def _mouse(self, info):
        try:
            if self._closed or info.get("Button") != "BUTTON1":
                return
            x, y = info.get("Position", (0, 0))
            if info.get("State") == "DOWN":
                self._press = (x, y)
                return
            if info.get("State") != "UP" or self._press is None:
                return
            px, py = self._press
            self._press = None
            if abs(px - x) > 4 or abs(py - y) > 4:
                return  # a drag (orbit, pan, box): not a probe
            QtCore.QTimer.singleShot(0, lambda: self._probe(x, y))
        except Exception as exc:
            warn("Surface Probes: %s" % exc)

    def _probe(self, x, y):
        try:
            if self._closed:
                return
            probe = self.session.add_probe_at(x, y)
            if probe is None:
                return
            self.refresh()
            log("results: probe added")
        except Exception as exc:
            warn("Surface Probes: %s" % exc)

    def refresh(self):
        self.listing.clear()
        for tag in self.session.tag_list:
            if tag.get("kind") == "probe":
                self.listing.addItem(tag.get("text", ""))
        self.clear_button.setEnabled(bool(self.session.probes))
        self.remove_button.setEnabled(bool(self.session.probes))

    def remove(self):
        """Remove the probe chosen in the list (the newest when none is)."""
        try:
            row = self.listing.currentRow()
            if row < 0 or row >= len(self.session.probes):
                row = len(self.session.probes) - 1
            self.session.remove_probe(row)
            self.refresh()
        except Exception as exc:
            warn("Surface Probes: %s" % exc)

    def result_changed(self):  # (the legend's result or unit changed)
        self.refresh()

    def clear(self):
        try:
            self.session.clear_probes()
            self.refresh()
        except Exception as exc:
            warn("Surface Probes: %s" % exc)

    # task dialog
    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.Close
        return getattr(buttons, "value", buttons)

    def accept(self):
        return self.close()

    def reject(self):
        return self.close()

    def finish(self):
        self.close()

    def close(self):
        if self._closed:
            return True
        self._closed = True
        _stop_hover(self)
        for kind, callback in self.callbacks:
            try:
                self.session.view.removeEventCallback(kind, callback)
            except Exception:
                pass
        self.callbacks = []
        for guard in self._guards:
            try:
                guard.remove()
            except Exception:
                pass
        self._guards = []
        if self in self.session.panels:
            self.session.panels.remove(self)
        if taskui.current() is self:
            taskui.set_current(None)
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        return True


def probes(session):
    if not _finish_open():
        return None
    panel = ProbePanel(session)
    Gui.Control.showDialog(panel)
    log("Surface Probes started")
    return panel


# -- Slice Plane -----------------------------------------------------------------------------------
def _construction_planes(doc):
    """[(label, normal, point)] of the design's construction planes (offset planes and the
    like; not the origin's, which are the X / Y / Z entries)."""
    out = []
    if doc is None:
        return out
    for obj in doc.Objects:
        try:
            if obj.TypeId not in ("PartDesign::Plane", "Part::DatumPlane"):
                continue
            place = obj.getGlobalPlacement()
            normal = place.Rotation.multVec(App.Vector(0, 0, 1))
            out.append((obj.Label, (normal.x, normal.y, normal.z), tuple(place.Base)))
        except Exception:
            continue
    return out


class SlicePanel:
    """Slice Plane: a plane across X, Y or Z, or parallel to a face clicked on the result, cuts
    the result; the cut face is coloured with the result inside the part. Style: cut the
    result away on one side, or show the slice alone (the whole result see-through around it).
    OK keeps it, Cancel / Esc puts back what was there, Remove Slice takes it away."""

    title = tr("Slice Plane")

    def __init__(self, session):
        self.session = session
        self._closed = False
        self.before = dict(session.slice) if session.slice else None
        self._press = None
        data = session.data
        self.points = data.points
        self.low = data.points.min(axis=0) if len(data.points) else [0.0, 0.0, 0.0]
        self.high = data.points.max(axis=0) if len(data.points) else [1.0, 1.0, 1.0]
        spec = dict(session.slice) if session.slice else None
        if spec is None:
            centre = [(float(a) + float(b)) / 2.0 for a, b in zip(self.low, self.high)]
            spec = {"axis": "x", "offset": centre[0], "flip": False, "style": "clip"}
        self.spec = spec
        self.face_normal = spec.get("normal") if spec.get("axis") == "face" else None
        self.form = QtWidgets.QWidget()
        self.form.setObjectName("Fission180SimSlice")
        self.form.setWindowTitle(self.title)
        self.form.setWindowIcon(ui_icon("simr_slice"))
        layout = QtWidgets.QFormLayout(self.form)
        hint = QtWidgets.QLabel(
            tr("Pick a direction, or click a flat face of the result to cut parallel to it. Drag "
            "the arrow or type the position to move the cut.")
        )
        hint.setWordWrap(True)
        layout.addRow(hint)
        self.axis_box = QtWidgets.QComboBox()
        self.axis_box.setObjectName("Fission180SimSliceAxis")
        for key, name in (
            ("x", tr("Across X (YZ plane)")),
            ("y", tr("Across Y (XZ plane)")),
            ("z", tr("Across Z (XY plane)")),
        ):
            self.axis_box.addItem(name, key)
        if self.face_normal is not None:
            self.axis_box.addItem(self.FACE_ITEM, "face")
        self.planes = _construction_planes(session.doc)
        for label, _normal, _point in self.planes:
            self.axis_box.addItem(tr("On {plane}", plane=label), "plane:" + label)
        self.axis_box.setCurrentIndex(max(0, self.axis_box.findData(spec["axis"])))
        self.axis_box.currentIndexChanged.connect(self._axis_changed)
        layout.addRow(tr("Plane"), self.axis_box)
        self.offset = length_spin.LengthSpin(session.doc)
        self.offset.setObjectName("Fission180SimSliceOffset")
        self.offset.setKeyboardTracking(False)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setObjectName("Fission180SimSliceSlider")
        self.slider.setRange(0, 1000)
        self._set_range()
        self.offset.setValue(float(spec["offset"]))
        self._sync_slider()
        self.offset.valueChanged.connect(self._offset_changed)
        self.slider.valueChanged.connect(self._slider_moved)
        layout.addRow(tr("Position"), self.offset)
        layout.addRow("", self.slider)
        self.flip = QtWidgets.QCheckBox(tr("Flip (keep the other side)"))
        self.flip.setObjectName("Fission180SimSliceFlip")
        self.flip.setChecked(bool(spec.get("flip")))
        self.flip.toggled.connect(self._changed)
        layout.addRow("", self.flip)
        self.style_box = QtWidgets.QComboBox()
        self.style_box.setObjectName("Fission180SimSliceStyle")
        self.style_box.addItem(tr("Cut the result away"), "clip")
        self.style_box.addItem(tr("Slice alone"), "slice")
        self.style_box.setCurrentIndex(max(0, self.style_box.findData(spec.get("style", "clip"))))
        self.style_box.currentIndexChanged.connect(self._changed)
        layout.addRow(tr("Style"), self.style_box)
        self.lines = QtWidgets.QCheckBox(tr("Mesh lines on the cut"))
        self.lines.setObjectName("Fission180SimSliceLines")
        self.lines.setToolTip(
            tr("Draw where the plane crosses the elements: is the mesh fine enough inside?")
        )
        self.lines.setChecked(bool(spec.get("lines")))
        self.lines.toggled.connect(self._changed)
        layout.addRow("", self.lines)
        self.vectors = QtWidgets.QCheckBox(tr("Displacement arrows on the cut"))
        self.vectors.setObjectName("Fission180SimSliceVectors")
        self.vectors.setToolTip(
            tr("Arrows the way the material moves, longer where it moves more, coloured like the "
            "result there")
        )
        self.vectors.setChecked(bool(spec.get("vectors")))
        self.vectors.toggled.connect(self._changed)
        layout.addRow("", self.vectors)
        self.remove_button = QtWidgets.QPushButton(tr("Remove Slice"))
        self.remove_button.setObjectName("Fission180SimSliceRemove")
        self.remove_button.clicked.connect(self.remove)
        layout.addRow("", self.remove_button)
        self._guards = []
        try:
            from . import preview

            self._guards = [preview.EscapeCancels(self)]
        except Exception as exc:
            warn("Slice Plane: keys unavailable: %s" % exc)
        self.callbacks = []
        try:
            self.callbacks.append(
                (
                    "SoMouseButtonEvent",
                    session.view.addEventCallback("SoMouseButtonEvent", self._mouse),
                )
            )
        except Exception as exc:
            warn("Slice Plane: clicks unavailable: %s" % exc)
        session.panels.append(self)
        taskui.set_current(self)
        self.arrow = None
        self._changed()
        self._make_arrow()

    FACE_ITEM = tr("Parallel to the face clicked")

    # a click on a face of the result: the plane parallel to it
    def _mouse(self, info):
        try:
            if self._closed or info.get("Button") != "BUTTON1":
                return
            x, y = info.get("Position", (0, 0))
            if info.get("State") == "DOWN":
                self._press = (x, y)
                return
            if info.get("State") != "UP" or self._press is None:
                return
            px, py = self._press
            self._press = None
            if abs(px - x) > 4 or abs(py - y) > 4:
                return  # a drag (orbit, pan, the arrow): not a pick
            QtCore.QTimer.singleShot(0, lambda: self._face_clicked(x, y))
        except Exception as exc:
            warn("Slice Plane: %s" % exc)

    def _face_clicked(self, x, y):
        try:
            if self._closed:
                return
            from . import simulation_results_ui as results_ui

            outward = results_ui.face_at(self.session, x, y)
            if outward is None:
                return
            spec = core.face_slice(outward, self.points, self.style_box.currentData())
            if spec is None:
                return
            spec["lines"] = bool(self.lines.isChecked())
            spec["vectors"] = bool(self.vectors.isChecked())
            self.use(spec)
            log("results: slice plane parallel to the face clicked")
        except Exception as exc:
            warn("Slice Plane: %s" % exc)

    def use(self, spec, choice=None):
        """Show a slice spec in the fields (and apply it); `choice` the Plane entry to show
        (a construction plane's), else the spec's own."""
        if spec.get("axis") == "face":
            self.face_normal = tuple(spec["normal"])
            if self.axis_box.findData("face") < 0:
                self.axis_box.blockSignals(True)
                self.axis_box.addItem(self.FACE_ITEM, "face")
                self.axis_box.blockSignals(False)
        self.spec = dict(spec)
        self._exact = float(spec["offset"])  # (the field shows it rounded to the micrometre)
        for widget in (self.axis_box, self.flip, self.offset):
            widget.blockSignals(True)
        try:
            self.axis_box.setCurrentIndex(
                max(0, self.axis_box.findData(choice if choice else spec["axis"]))
            )
            self.flip.setChecked(bool(spec.get("flip")))
            self._set_range()
            self.offset.setValue(float(spec["offset"]))
        finally:
            for widget in (self.axis_box, self.flip, self.offset):
                widget.blockSignals(False)
        self._sync_slider()
        self._changed()
        self._make_arrow()

    # the drag arrow on the plane (Fusion's slice plane manipulator)
    def _make_arrow(self):
        self._drop_arrow()
        try:
            lo, _hi = self._range()
            n = core.slice_normal(self.spec)
            centre = [(float(a) + float(b)) / 2.0 for a, b in zip(self.low, self.high)]
            along = sum(c * k for c, k in zip(centre, n))
            base = [c + (lo - along) * k for c, k in zip(centre, n)]
            self.arrow = taskui.ArrowDragger(
                App.Vector(*base),
                App.Vector(*n),
                float(self.offset.value()) - lo,
                on_drag=self._dragged,
                on_release=self._dragged,
            )
        except Exception as exc:
            self.arrow = None
            warn("Slice Plane: no drag arrow: %s" % exc)

    def _drop_arrow(self):
        arrow, self.arrow = getattr(self, "arrow", None), None
        if arrow is not None:
            try:
                arrow.remove()
            except Exception:
                pass

    def _dragged(self, distance):
        try:
            if self._closed:
                return
            lo, _hi = self._range()
            self.offset.setValue(lo + float(distance))
        except Exception as exc:
            warn("Slice Plane: %s" % exc)

    def _follow_arrow(self):
        arrow = getattr(self, "arrow", None)
        if arrow is None:
            return
        try:
            lo, _hi = self._range()
            want = float(self.offset.value()) - lo
            if abs(arrow.distance() - want) > 1e-9:
                arrow.set_distance(want)
        except Exception:
            pass

    def _range(self):
        return core.slice_range(self.spec, self.points)

    def _set_range(self):
        lo, hi = self._range()
        pad = max((hi - lo) * 0.02, 1e-3)
        self.offset.blockSignals(True)
        self.offset.setRange(lo - pad, hi + pad)
        self.offset.setSingleStep(max((hi - lo) / 50.0, 0.01))
        self.offset.blockSignals(False)

    def _sync_slider(self):
        lo, hi = self._range()
        span = hi - lo if hi > lo else 1.0
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(1000 * (self.offset.value() - lo) / span)))
        self.slider.blockSignals(False)

    def _axis_changed(self, _index):
        try:
            choice = self.axis_box.currentData()
            if str(choice).startswith("plane:"):  # a construction plane: the cut on it
                for label, normal, point in self.planes:
                    if "plane:" + label == choice:
                        spec = core.plane_slice(normal, point, self.style_box.currentData())
                        if spec is not None:
                            spec["lines"] = bool(self.lines.isChecked())
                            spec["vectors"] = bool(self.vectors.isChecked())
                            self.use(spec, choice)
                        return
                return
            self.spec["axis"] = choice
            if self.spec["axis"] == "face":
                self.spec["normal"] = self.face_normal
            self._set_range()
            lo, hi = self._range()
            self.offset.blockSignals(True)
            self.offset.setValue((lo + hi) / 2.0)
            self.offset.blockSignals(False)
            self._sync_slider()
            self._changed()
            self._make_arrow()
        except Exception as exc:
            warn("Slice Plane: %s" % exc)

    def _offset_changed(self, _value):
        try:
            self._sync_slider()
            self._changed()
        except Exception as exc:
            warn("Slice Plane: %s" % exc)

    def _slider_moved(self, value):
        try:
            lo, hi = self._range()
            self.offset.blockSignals(True)
            self.offset.setValue(lo + (hi - lo) * value / 1000.0)
            self.offset.blockSignals(False)
            self._changed()
        except Exception as exc:
            warn("Slice Plane: %s" % exc)

    def _changed(self, *_args):
        try:
            if self._closed:
                return
            choice = self.axis_box.currentData()
            if str(choice).startswith("plane:"):  # (a construction plane: its direction)
                axis, normal = self.spec.get("axis", "x"), self.spec.get("normal")
            else:
                axis, normal = choice, self.face_normal
            offset = float(self.offset.value())
            exact = getattr(self, "_exact", None)
            if exact is not None and abs(offset - exact) <= 0.5 * 10.0 ** -self.offset.decimals():
                offset = exact  # (a plane's own place, not its rounded figure)
            self.spec = {
                "axis": axis,
                "offset": offset,
                "flip": bool(self.flip.isChecked()),
                "style": self.style_box.currentData(),
                "lines": bool(self.lines.isChecked()),
                "vectors": bool(self.vectors.isChecked()),
            }
            if axis == "face" and normal is not None:
                self.spec["normal"] = tuple(normal)
            self.session.set_slice(self.spec)
            self._follow_arrow()
        except Exception as exc:
            warn("Slice Plane: %s" % exc)

    def remove(self):
        try:
            self.session.set_slice(None)
            self.before = None
            self._close_dialog()
            log("results: slice removed")
        except Exception as exc:
            warn("Slice Plane: %s" % exc)

    # task dialog
    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        return getattr(buttons, "value", buttons)

    def accept(self):
        try:
            before = self.offset.value()
            self.offset.interpretText()  # a position typed and not yet taken
            if self.offset.value() != before:
                self._changed()
        except Exception as exc:
            warn("Slice Plane: %s" % exc)
        log("results: slice plane %s at %s mm" % (self.spec["axis"], core.fmt(self.spec["offset"])))
        return self._close_dialog()

    def reject(self):
        try:
            self.session.set_slice(self.before)
        except Exception as exc:
            warn("Slice Plane: %s" % exc)
        return self._close_dialog()

    def finish(self):
        self.accept()

    def close(self):
        self._close_dialog()

    def _close_dialog(self):
        if self._closed:
            return True
        self._closed = True
        self._drop_arrow()
        for kind, callback in getattr(self, "callbacks", []):
            try:
                self.session.view.removeEventCallback(kind, callback)
            except Exception:
                pass
        self.callbacks = []
        for guard in self._guards:
            try:
                guard.remove()
            except Exception:
                pass
        self._guards = []
        if self in self.session.panels:
            self.session.panels.remove(self)
        if taskui.current() is self:
            taskui.set_current(None)
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        return True


def slice_panel(session):
    if not _finish_open():
        return None
    panel = SlicePanel(session)
    Gui.Control.showDialog(panel)
    log("Slice Plane started")
    return panel


# -- Point Probes ----------------------------------------------------------------------------------
def _length(text):
    """mm from what was typed in a coordinate cell ("12.5", "12.5 mm", "0.5 in"); None when it
    is empty, ValueError when it is not a length."""
    text = str(text).strip()
    if not text:
        return None
    from . import parameters_core

    return parameters_core.read(text, {}, "mm", "length").value  # (says why when it is none)


class PointProbePanel:
    """Point Probes (Fusion): values inside the part. A click on the result, on a slice's cut
    face or on the iso-surface puts a probe there; the chosen probe (the newest, or the one
    chosen in the table) has grips, three arrows along X, Y and Z to drag it, and its X, Y, Z
    (on the unloaded part, in mm) can be typed to move it anywhere inside. The probes stay
    after Close."""

    title = tr("Point Probes")
    COLUMNS = (tr("Probe", about="noun: a place whose value is read"), "X (mm)", "Y (mm)", "Z (mm)", tr("Value"))

    def __init__(self, session):
        self.session = session
        self._closed = False
        self._press = None
        self._filling = False
        self.form = QtWidgets.QWidget()
        self.form.setObjectName("Fission180SimPointProbes")
        self.form.setWindowTitle(self.title)
        self.form.setWindowIcon(ui_icon("simr_point_probe"))
        self.form.setStyleSheet(PANEL_STYLE)
        box = QtWidgets.QVBoxLayout(self.form)
        hint = QtWidgets.QLabel(
            tr("Click on the result to put a probe there: on a Slice Plane's cut face or an "
            "Iso-surface it lands inside the part. Drag its arrows, or type X, Y and Z, to move "
            "it anywhere inside (places on the unloaded part).")
        )
        hint.setWordWrap(True)
        box.addWidget(hint)
        self.table = QtWidgets.QTableWidget(0, len(self.COLUMNS))
        self.table.setObjectName("Fission180SimPointTable")
        self.table.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemChanged.connect(self._edited)
        self.table.itemSelectionChanged.connect(self._chosen)
        self.grips = []  # the chosen probe's drag arrows (X, Y, Z)
        self.grip_index = None
        self.grip_start = None
        box.addWidget(self.table)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180SimPointMessage")
        self.message.setProperty("role", "warning")
        self.message.setWordWrap(True)
        box.addWidget(self.message)
        row = QtWidgets.QHBoxLayout()
        self.remove_button = QtWidgets.QPushButton(tr("Remove"))
        self.remove_button.setObjectName("Fission180SimPointRemove")
        self.remove_button.clicked.connect(self.remove)
        self.clear_button = QtWidgets.QPushButton(tr("Clear All"))
        self.clear_button.setObjectName("Fission180SimPointClear")
        self.clear_button.clicked.connect(self.clear)
        row.addWidget(self.remove_button)
        row.addWidget(self.clear_button)
        row.addStretch(1)
        layout_items.add_layout(box, row)
        self.callbacks = []
        try:
            view = session.view
            self.callbacks.append(
                ("SoMouseButtonEvent", view.addEventCallback("SoMouseButtonEvent", self._mouse))
            )
        except Exception as exc:
            warn("Point Probes: clicks unavailable: %s" % exc)
        self.hover = _Hover(session, self.callbacks, inside=True)
        self._guards = []
        try:
            from . import preview

            self._guards = [preview.EscapeCancels(self)]
        except Exception as exc:
            warn("Point Probes: keys unavailable: %s" % exc)
        session.panels.append(self)
        taskui.set_current(self)
        self.refresh()

    def _mouse(self, info):
        try:
            if self._closed or info.get("Button") != "BUTTON1":
                return
            x, y = info.get("Position", (0, 0))
            if info.get("State") == "DOWN":
                self._press = (x, y)
                return
            if info.get("State") != "UP" or self._press is None:
                return
            px, py = self._press
            self._press = None
            if abs(px - x) > 4 or abs(py - y) > 4:
                return  # a drag (orbit, pan, box): not a probe
            QtCore.QTimer.singleShot(0, lambda: self._probe(x, y))
        except Exception as exc:
            warn("Point Probes: %s" % exc)

    def _probe(self, x, y):
        try:
            if self._closed:
                return
            point = self.session.add_point_at(x, y)
            if point is None:
                return
            self.refresh()
            self.table.selectRow(len(self.session.points) - 1)
            self._make_grips()
            log("results: point probe added")
        except Exception as exc:
            warn("Point Probes: %s" % exc)

    def refresh(self):
        session = self.session
        unit = session.unit()
        self._filling = True
        try:
            self.table.setRowCount(len(session.points))
            for r, point in enumerate(session.points):
                value = session.point_value(point)
                if value is None:
                    shown = tr("outside the part")
                elif value != value:
                    shown = "-"
                else:
                    shown = core.with_unit(core.convert(value, unit), unit)
                cells = ["P%d" % (r + 1)] + [core.fmt_mm(c) for c in point["at"]] + [shown]
                for c, text in enumerate(cells):
                    item = QtWidgets.QTableWidgetItem(text)
                    flags = item.flags()
                    if c in (1, 2, 3):
                        item.setFlags(flags | QtCore.Qt.ItemIsEditable)
                    else:
                        item.setFlags(flags & ~QtCore.Qt.ItemIsEditable)
                    self.table.setItem(r, c, item)
            self.table.resizeColumnsToContents()
        finally:
            self._filling = False
        self.remove_button.setEnabled(bool(session.points))
        self.clear_button.setEnabled(bool(session.points))

    def result_changed(self):  # (the legend's result, its unit or the deformation changed)
        self.refresh()
        self._make_grips()

    # grips (Fusion: a point probe is moved "using the grips or x, y and z inputs")
    def _grip_choice(self):
        points = self.session.points
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if rows and rows[0] < len(points):
            return rows[0]
        return len(points) - 1 if points else None

    def _chosen(self):
        if self._filling or self._closed:
            return
        try:
            self._make_grips()
        except Exception as exc:
            warn("Point Probes: %s" % exc)

    def _make_grips(self):
        self._drop_grips()
        index = self._grip_choice()
        if index is None or self._closed:
            return
        point = self.session.points[index]
        place = App.Vector(*[float(c) for c in self.session.point_place(point)])
        self.grip_index = index
        self.grip_start = tuple(point["at"])
        for axis in range(3):
            direction = App.Vector(*[1.0 if k == axis else 0.0 for k in range(3)])
            try:
                self.grips.append(
                    taskui.ArrowDragger(
                        place,
                        direction,
                        0.0,
                        on_drag=lambda d, a=axis: self._gripped(a, d, False),
                        on_release=lambda d, a=axis: self._gripped(a, d, True),
                    )
                )
            except Exception as exc:
                warn("Point Probes: no grips: %s" % exc)
                return

    def _drop_grips(self):
        grips, self.grips = self.grips, []
        for arrow in grips:
            try:
                arrow.remove()
            except Exception:
                pass
        self.grip_index = None

    def _gripped(self, axis, distance, done):
        try:
            if self._closed or self.grip_index is None or self.grip_start is None:
                return
            if self.grip_index >= len(self.session.points):
                return
            at = list(self.grip_start)
            at[axis] += float(distance)
            self.session.move_point(self.grip_index, at)
            if done:
                QtCore.QTimer.singleShot(0, self._after_grip)
        except Exception as exc:
            warn("Point Probes: %s" % exc)

    def _after_grip(self):
        try:
            if self._closed:
                return
            index = self.grip_index
            self.refresh()
            if index is not None and index < len(self.session.points):
                self._filling = True
                try:
                    self.table.selectRow(index)
                finally:
                    self._filling = False
            outside = (
                index is not None and self.session.point_value(self.session.points[index]) is None
            )
            self.message.setText(
                tr("P{number} is outside the part: it shows no value there.", number=index + 1) if outside else ""
            )
            self._make_grips()
            log("results: point probe dragged")
        except Exception as exc:
            warn("Point Probes: %s" % exc)

    def _edited(self, item):
        if self._filling or self._closed:
            return
        try:
            r, c = item.row(), item.column()
            if c not in (1, 2, 3) or r >= len(self.session.points):
                return
            why = tr("Type a length for {axis}, such as 12.5 or 0.5 in.", axis="XYZ"[c - 1])
            try:
                value = _length(item.text())
            except ValueError as exc:
                value = None
                why = str(exc) if "can mean" in str(exc) else why
            if value is None:
                self.message.setText(why)
                self.refresh()
                return
            at = list(self.session.points[r]["at"])
            at[c - 1] = value
            self.session.move_point(r, at)
            outside = self.session.point_value(self.session.points[r]) is None
            self.message.setText(
                tr("P{number} is outside the part: it shows no value there.", number=r + 1) if outside else ""
            )
            QtCore.QTimer.singleShot(0, self._refresh_later)  # (not while the cell is edited)
        except Exception as exc:
            warn("Point Probes: %s" % exc)

    def _refresh_later(self):
        try:
            if not self._closed:
                self.refresh()
                self._make_grips()
        except Exception as exc:
            warn("Point Probes: %s" % exc)

    def remove(self):
        try:
            rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
            if not rows and self.session.points:
                rows = [len(self.session.points) - 1]
            for r in rows:
                self.session.remove_point(r)
            self.message.setText("")
            self.refresh()
            self._make_grips()
        except Exception as exc:
            warn("Point Probes: %s" % exc)

    def clear(self):
        try:
            self.session.clear_points()
            self.message.setText("")
            self.refresh()
            self._make_grips()
        except Exception as exc:
            warn("Point Probes: %s" % exc)

    # task dialog
    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.Close
        return getattr(buttons, "value", buttons)

    def accept(self):
        return self.close()

    def reject(self):
        return self.close()

    def finish(self):
        self.close()

    def close(self):
        if self._closed:
            return True
        self._closed = True
        self._drop_grips()
        _stop_hover(self)
        for kind, callback in self.callbacks:
            try:
                self.session.view.removeEventCallback(kind, callback)
            except Exception:
                pass
        self.callbacks = []
        for guard in self._guards:
            try:
                guard.remove()
            except Exception:
                pass
        self._guards = []
        if self in self.session.panels:
            self.session.panels.remove(self)
        if taskui.current() is self:
            taskui.set_current(None)
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        return True


def point_probes(session):
    if not _finish_open():
        return None
    panel = PointProbePanel(session)
    Gui.Control.showDialog(panel)
    log("Point Probes started")
    return panel


# -- Iso-surface -----------------------------------------------------------------------------------
class IsoPanel:
    """Iso-surface: the surface inside the part where the result shown in the legend has one
    value, in that value's legend colour, with the result drawn see-through around it. The
    value is typed or slid between the result's lowest and highest; changing the result in
    the legend moves the surface to that result. OK keeps it, Cancel / Esc puts back what was
    there, Remove Iso-surface takes it away."""

    title = tr("Iso-surface")
    STEPS = 1000

    def __init__(self, session):
        self.session = session
        self._closed = False
        self.before = (session.iso_on, dict(session.iso_levels))
        self.form = QtWidgets.QWidget()
        self.form.setObjectName("Fission180SimIso")
        self.form.setWindowTitle(self.title)
        self.form.setWindowIcon(ui_icon("simr_iso"))
        self.form.setStyleSheet(PANEL_STYLE)
        layout = QtWidgets.QFormLayout(self.form)
        self.result_label = QtWidgets.QLabel("")
        self.result_label.setObjectName("Fission180SimIsoResult")
        layout.addRow(tr("Result"), self.result_label)
        self.value = NumberBox()
        self.value.setObjectName("Fission180SimIsoValue")
        self.value.setDecimals(4)
        self.value.setKeyboardTracking(False)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setObjectName("Fission180SimIsoSlider")
        self.slider.setRange(0, self.STEPS)
        layout.addRow(tr("Value"), self.value)
        layout.addRow("", self.slider)
        self.span_label = QtWidgets.QLabel("")
        self.span_label.setProperty("role", "dim")
        self.span_label.setWordWrap(True)
        layout.addRow(self.span_label)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180SimIsoMessage")
        self.message.setProperty("role", "warning")
        self.message.setWordWrap(True)
        layout.addRow(self.message)
        self.remove_button = QtWidgets.QPushButton(tr("Remove Iso-surface"))
        self.remove_button.setObjectName("Fission180SimIsoRemove")
        self.remove_button.clicked.connect(self.remove)
        layout.addRow("", self.remove_button)
        self.value.valueChanged.connect(self._value_changed)
        self.slider.valueChanged.connect(self._slider_moved)
        self._guards = []
        try:
            from . import preview

            self._guards = [preview.EscapeCancels(self)]
        except Exception as exc:
            warn("Iso-surface: keys unavailable: %s" % exc)
        session.panels.append(self)
        taskui.set_current(self)
        self.result_changed()
        self._apply()

    # the result shown (the legend may change it while the panel is open)
    def result_changed(self):
        session = self.session
        self.key = session.result
        self.unit = session.unit()
        lo, hi, _reverse = session.scale()
        stats = session.data.stats(self.key)
        low = stats.get("min") if stats.get("min") is not None else lo
        high = stats.get("max") if stats.get("max") is not None else hi
        if self.key == "safety":
            high = min(high, hi)
        self.low, self.high = float(low), float(high)
        if self.high <= self.low:
            self.high = self.low + 1e-9
        self.result_label.setText(core.result_name(self.key))
        low, high = core.convert(self.low, self.unit), core.convert(self.high, self.unit)
        self.value.blockSignals(True)
        # (far wider than the result: a value it does not have is taken and said to be nowhere)
        room = 1000.0 * abs(high - low)
        self.value.setRange(low - room, high + room)
        self.value.setSingleStep(max(abs(high - low) / 50.0, 1e-6))
        self.value.setSuffix(" " + self.unit if self.unit else "")
        self.value.setValue(core.convert(session.iso_level(self.key), self.unit))
        self.value.blockSignals(False)
        self.span_label.setText(
            tr("{result} runs from {low} to {high}.",
                result=core.result_name(self.key),
                low=core.with_unit(core.convert(self.low, self.unit), self.unit),
                high=core.with_unit(core.convert(self.high, self.unit), self.unit),
            )
        )
        self._sync_slider()

    def _base(self, value):
        return core.to_base(value, self.unit)

    def _sync_slider(self):
        level = self._base(self.value.value())
        t = (level - self.low) / (self.high - self.low)
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(min(max(t, 0.0), 1.0) * self.STEPS)))
        self.slider.blockSignals(False)

    def _value_changed(self, _value):
        try:
            self._sync_slider()
            self._apply()
        except Exception as exc:
            warn("Iso-surface: %s" % exc)

    def _slider_moved(self, step):
        try:
            level = self.low + (self.high - self.low) * step / float(self.STEPS)
            self.value.blockSignals(True)
            self.value.setValue(core.convert(level, self.unit))
            self.value.blockSignals(False)
            self._apply()
        except Exception as exc:
            warn("Iso-surface: %s" % exc)

    def _apply(self):
        try:
            if self._closed:
                return
            if self.session.result != self.key:
                self.result_changed()
            self.session.set_iso(self._base(self.value.value()))
            empty = not self.session.display.iso_shown()
            self.message.setText(
                tr("Nothing in the part is at this value: pick one between the lowest and the "
                "highest.")
                if empty
                else ""
            )
        except Exception as exc:
            warn("Iso-surface: %s" % exc)

    def remove(self):
        try:
            self.session.set_iso(None)
            self.before = (False, dict(self.session.iso_levels))
            self._close_dialog()
            log("results: iso-surface removed")
        except Exception as exc:
            warn("Iso-surface: %s" % exc)

    # task dialog
    def getStandardButtons(self):
        buttons = QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        return getattr(buttons, "value", buttons)

    def accept(self):
        try:
            before = self.value.value()
            self.value.interpretText()  # a value typed and not yet taken
            if self.value.value() != before:
                self._apply()
            log(
                "results: iso-surface of %s at %s"
                % (
                    core.result_name(self.key),
                    core.with_unit(self.value.value(), self.unit),
                )
            )
        except Exception as exc:
            warn("Iso-surface: %s" % exc)
        return self._close_dialog()

    def reject(self):
        try:
            on, levels = self.before
            self.session.iso_levels = dict(levels)
            self.session.iso_on = on
            self.session.apply()
        except Exception as exc:
            warn("Iso-surface: %s" % exc)
        return self._close_dialog()

    def finish(self):
        self.accept()

    def close(self):
        self._close_dialog()

    def _close_dialog(self):
        if self._closed:
            return True
        self._closed = True
        for guard in self._guards:
            try:
                guard.remove()
            except Exception:
                pass
        self._guards = []
        if self in self.session.panels:
            self.session.panels.remove(self)
        if taskui.current() is self:
            taskui.set_current(None)
        try:
            Gui.Control.closeDialog()
        except Exception:
            pass
        return True


def iso_panel(session):
    if not _finish_open():
        return None
    panel = IsoPanel(session)
    Gui.Control.showDialog(panel)
    log("Iso-surface started")
    return panel


# -- Results Details -------------------------------------------------------------------------------
def _fit_rows(table, most):
    """A table as high as its rows (at most `most` of them, then it scrolls): no empty space
    under a short table."""
    header = table.horizontalHeader()
    rows = min(table.rowCount(), most)
    height = header.sizeHint().height() + 2 * table.frameWidth() + 2
    height += sum(table.rowHeight(r) for r in range(rows)) if rows else 24
    wide = sum(table.columnWidth(c) for c in range(table.columnCount()))
    # (before the window shows no bar is visible yet: it then lay over the last row)
    if table.horizontalScrollBar().isVisible() or wide > 690 and not table.isVisible():
        height += table.horizontalScrollBar().sizeHint().height()
    table.setFixedHeight(height)


class DetailsDialog(QtWidgets.QDialog):
    """Results Details (Fusion opens it from the legend): the lowest safety factor against the
    targets in a sentence with advice, the targets (and their bands on the model), per body the
    material, its strength, the highest stress, the lowest safety factor and the largest
    movement, every result's min and max, the limits of the study, the deformation scale. A
    modal or buckling study: what its modes mean and the list of them (a click shows one); a
    thermal one: the temperatures, and the heat each load gives or takes."""

    def __init__(self, session):
        super().__init__(_main())
        self.setObjectName("Fission180SimDetails")
        self.session = session
        self.setWindowTitle(tr("Results Details"))
        self.setModal(False)
        self.setMinimumWidth(720)
        self.setStyleSheet(PANEL_STYLE)
        box = QtWidgets.QVBoxLayout(self)
        self.headline = QtWidgets.QLabel("")
        self.headline.setObjectName("Fission180SimVerdict")
        self.headline.setWordWrap(True)
        box.addWidget(self.headline)
        self.advice = QtWidgets.QLabel("")
        self.advice.setObjectName("Fission180SimAdvice")
        self.advice.setWordWrap(True)
        box.addWidget(self.advice)
        self.stale = QtWidgets.QLabel(core.OUT_OF_DATE)
        self.stale.setObjectName("Fission180SimDetailsOutOfDate")
        self.stale.setProperty("role", "warning")
        self.stale.setWordWrap(True)
        box.addWidget(self.stale)

        kind = session.kind
        self.modes = self.heat = None
        if rules.has_modes(results_data.kind_of(session.study)):
            box.addWidget(QtWidgets.QLabel(tr("Modes (click one to see its shape)")))
            self.modes = self._table("Fission180SimDetailsModes")
            self.modes.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
            self.modes.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
            self.modes.cellClicked.connect(self._mode_clicked)
            box.addWidget(self.modes, 1)
        self.steps = None
        if nl.stepped(kind):
            box.addWidget(QtWidgets.QLabel(
                    tr("Moments (click one to see the part there)", about="moments in time")
                    if kind == nl.EVENT
                    else tr("Steps (click one to see the part there)")
                ))
            self.steps = self._table("Fission180SimDetailsSteps")
            self.steps.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
            self.steps.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
            self.steps.cellClicked.connect(self._step_clicked)
            box.addWidget(self.steps)
        if rules.has_heat(kind) or kind == rules.MOLDING:
            self.heat_title = QtWidgets.QLabel(tr("Heat") if rules.has_heat(kind) else tr("Fill Estimate"))
            box.addWidget(self.heat_title)
            self.heat = self._table("Fission180SimDetailsHeat")
            box.addWidget(self.heat)

        self.targets_row = QtWidgets.QWidget()
        targets = QtWidgets.QHBoxLayout(self.targets_row)
        targets.setContentsMargins(0, 0, 0, 0)
        targets.addWidget(QtWidgets.QLabel(tr("Safety factor target:")))
        self.lower = NumberBox()
        self.lower.setObjectName("Fission180SimTargetLower")
        self.upper = NumberBox()
        self.upper.setObjectName("Fission180SimTargetUpper")
        for spin in (self.lower, self.upper):
            spin.setRange(0.01, sim.SAFETY_CAP)
            spin.setDecimals(2)
            spin.setSingleStep(0.5)
            spin.setKeyboardTracking(False)
        self.lower.setValue(session.targets[0])
        self.upper.setValue(session.targets[1])
        targets.addWidget(QtWidgets.QLabel(tr("lower", about="the lower one of two limits")))
        targets.addWidget(self.lower)
        targets.addWidget(QtWidgets.QLabel(tr("upper", about="the upper one of two limits")))
        targets.addWidget(self.upper)
        self.bands = QtWidgets.QCheckBox(tr("Show the target bands on the model"))
        self.bands.setObjectName("Fission180SimTargetBands")
        self.bands.setChecked(bool(session.bands))
        targets.addWidget(self.bands)
        targets.addStretch(1)
        box.addWidget(self.targets_row)
        self.targets_row.setVisible(rules.has_safety(kind))
        self.lower.valueChanged.connect(self._targets_changed)
        self.upper.valueChanged.connect(self._targets_changed)
        self.bands.toggled.connect(self._targets_changed)

        box.addWidget(QtWidgets.QLabel(tr("Per body")))
        self.bodies = self._table("Fission180SimDetailsBodies")
        box.addWidget(self.bodies)
        self.results_title = QtWidgets.QLabel(tr("Every result"))
        self.results_title.setVisible(not rules.has_modes(kind))
        box.addWidget(self.results_title)
        self.results = QtWidgets.QTableWidget(0, 4)
        self.results.setObjectName("Fission180SimDetailsResults")
        self.results.setHorizontalHeaderLabels([tr("Result"), tr("Min"), tr("Max"), tr("Unit")])
        self.results.verticalHeader().setVisible(False)
        self.results.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.results.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        box.addWidget(self.results, 1)
        self.results.setVisible(not rules.has_modes(kind))  # (a shape has no size)
        self.mesh = QtWidgets.QLabel("")
        self.mesh.setProperty("role", "dim")
        self.mesh.setWordWrap(True)
        box.addWidget(self.mesh)
        limits = QtWidgets.QLabel(results_data.limits(session.study))
        limits.setProperty("role", "dim")
        limits.setWordWrap(True)
        box.addWidget(limits)
        bottom = QtWidgets.QHBoxLayout()
        deformation = QtWidgets.QLabel(tr("Deformation scale"))
        bottom.addWidget(deformation)
        self.deformation = QtWidgets.QComboBox()
        self.deformation.setObjectName("Fission180SimDetailsDeformation")
        for key, name in core.deformations():
            if not core.no_deformation(kind, key):
                self.deformation.addItem(name, key)
        for widget in (deformation, self.deformation):  # (nothing moves in a Thermal study)
            widget.setVisible(self.deformation.count() > 0)
        self.deformation.setToolTip(core.no_deformation(kind))
        self.deformation.setCurrentIndex(max(0, self.deformation.findData(session.deformation)))
        self.deformation.currentIndexChanged.connect(self._deformation_changed)
        bottom.addWidget(self.deformation)
        bottom.addStretch(1)
        close = QtWidgets.QPushButton(tr("Close"))
        close.setObjectName("Fission180SimDetailsClose")
        close.setAutoDefault(False)  # Enter in a target field takes the value, not Close
        close.clicked.connect(self.close)
        bottom.addWidget(close)
        layout_items.add_layout(box, bottom)
        self.fill()
        self._roomy()

    def _roomy(self):
        """High enough for all its rows: Qt takes the height of the wrapped texts at another width,
        and "Per body" stood over the last mode."""
        box = self.layout()
        box.activate()
        width = max(self.width(), 720)
        screen = screens.of(self)
        room = screen.availableGeometry().height() - 60 if screen is not None else 700
        need = box.totalHeightForWidth(width) if box.hasHeightForWidth() else box.totalSizeHint().height()
        if self.modes is not None:  # (all modes where there is room)
            need += max(0, self.modes.maximumHeight() - self.modes.sizeHint().height())
        self.resize(width, min(need, room))

    @staticmethod
    def _table(name):
        table = QtWidgets.QTableWidget(0, 0)
        table.setObjectName(name)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        table.horizontalHeader().setStretchLastSection(True)
        return table

    @staticmethod
    def _fill_table(table, headers, rows, most=6):
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(rows))
        for r, cells in enumerate(rows):
            for c, text in enumerate(cells):
                table.setItem(r, c, QtWidgets.QTableWidgetItem(str(text)))
        table.resizeColumnsToContents()
        _fit_rows(table, most)

    def _fill_modes(self, study):
        done = simulation.summary(study)
        rows = rules.mode_rows(results_data.kind_of(study), done.get("modes") or [])
        self._fill_table(self.modes, rows[0], rows[1:], 10)
        for c, text in enumerate(rows[0]):
            if text.startswith("Mass in "):
                self.modes.horizontalHeaderItem(c).setToolTip(
                    tr("How much of the part's mass swings along {axis} in this mode: shaking it that way "
                    "wakes a mode with much of it.", axis=text[-1])
                )
        # (on a low screen it gets shorter and scrolls, it does not run over the rows below)
        self.modes.setMinimumHeight(min(self.modes.maximumHeight(), 130))
        shown = simulation.shown_case(study)
        for r, row in enumerate(done.get("modes") or []):
            if rules.mode_id(row["number"], rules.load_case_of(shown)) == shown:
                self.modes.selectRow(r)

    def _mode_clicked(self, row, _column):
        try:
            item = self.modes.item(row, 0)
            if item is not None:
                case = rules.load_case_of(simulation.shown_case(self.session.study))
                self.session.set_case(rules.mode_id(int(item.text()), case))
                if OPEN.get("details") is self:
                    self.fill()
                else:  # (from how it shakes to a mode: the results were drawn anew)
                    details(self.session)
        except Exception as exc:
            warn("Results Details: %s" % exc)

    def _fill_steps(self, study):
        """The moments solved, the one shown marked."""
        done, session = simulation.summary(study), self.session
        rows = steps_core.moment_table(
            session.kind,
            done,
            session.unit("displacement") or "mm",
            session.unit("von_mises") or "MPa",
            session.unit("velocity") or "m/s",
        )
        self._fill_table(self.steps, rows[0], rows[1:], 6)
        number = rules.set_parts(simulation.shown_case(study))[2]
        self.steps.clearSelection()
        if number > 0:  # (the start has no row: nothing has moved there)
            self.steps.selectRow(number - 1)

    def _step_clicked(self, row, _column):
        try:
            case = rules.load_case_of(simulation.shown_case(self.session.study))
            self.session.set_case(rules.moment_id(row + 1, case))
        except Exception as exc:
            warn("Results Details: %s" % exc)

    def _fill_heat(self, study):
        heat, most = simulation.summary(study).get("heat"), 8
        rows = rules.heat_rows(heat, results_data.heat_unit(study.Document)) if heat else [[]]
        if self.session.kind == rules.MOLDING:
            rows = results_data.mold_rows(study)
            heat, most = bool(rows), 15
        self.heat_title.setVisible(bool(heat))
        self.heat.setVisible(bool(heat))
        self._fill_table(self.heat, rows[0], rows[1:], most)

    def fill(self):
        session = self.session
        study = session.study
        if study is None:
            return
        lower, upper = session.targets
        rows = results_data.body_rows(study)
        state, head, advice = results_data.verdict(study, lower, upper, rows=rows)
        old = results_data.out_of_date(study)
        state, head = core.dated(state, head, old)
        self.state = state
        colours = {"old": "#6b5520", "doubt": "#7a2b2b", "below": "#7a2b2b", "meets": "#6b5520", "above": "#24476e", "none": "#4b5262"}
        self.headline.setText(head)
        self.headline.setStyleSheet(
            "QLabel { background: %s; color: #ffffff; padding: 8px; border-radius: 4px; "
            "font-weight: bold; }" % colours.get(state, "#3b4250")
        )
        self.advice.setText(tjoin("\n", ["- " + a for a in advice]))
        self.advice.setVisible(bool(advice))
        self.stale.setVisible(old)
        if self.modes is not None:
            self._fill_modes(study)
        if self.heat is not None:
            self._fill_heat(study)
        if self.steps is not None:
            self._fill_steps(study)
        headers, cells, safety = core.body_table(
            session.kind,
            rows,
            session.unit("von_mises") or "MPa",
            session.unit("displacement") or "mm",
            session.unit("temperature"),
        )
        self._fill_table(self.bodies, headers, cells)
        for r, row in enumerate(rows if safety is not None else []):
            # the lowest safety factor in the colour of its band (below / meets / above)
            band = core.target_band(row["safety_min"], lower, upper)
            if band is not None:
                cell = self.bodies.item(r, safety)
                cell.setBackground(QtGui.QColor.fromRgbF(*core.BAND_COLOURS[band]))
                cell.setForeground(QtGui.QColor("#000000"))
                cell.setToolTip(
                    {
                        "below": tr("Below the lower target"),
                        "meets": tr("Between the targets"),
                        "above": tr("Above the upper target"),
                    }[band]
                )
        stats = simulation.summary(study).get("stats") or {}
        keys = [k for k in core.result_keys(session.kind) if k in stats]
        self.results.setRowCount(len(keys))
        largest = {}  # the largest number of each kind (all stresses, all heat fluxes ...)
        for key in keys:
            for end in (stats[key].get("min"), stats[key].get("max")):
                if isinstance(end, (int, float)) and math.isfinite(end):
                    kind = core.result_name(key).split(":")[0]  # stays-english (a key)
                    largest[kind] = max(largest.get(kind, 0.0), abs(end))

        def shown(key, value):
            """The solver's rounding (-1.6e-12 beside 20 kW/m²) is a zero for whoever reads it."""
            if isinstance(value, (int, float)):
                if abs(value) < 1e-9 * largest.get(core.result_name(key).split(":")[0], 0.0):
                    value = 0.0
            return core.fmt(core.convert(value, session.unit(key)))

        for r, key in enumerate(keys):
            unit = session.unit(key)
            st = stats[key]
            cells = (
                core.result_name(key),
                shown(key, st.get("min")),
                shown(key, st.get("max")),
                unit or "-",
            )
            for c, text in enumerate(cells):
                self.results.setItem(r, c, QtWidgets.QTableWidgetItem(str(text)))
        done = simulation.summary(study)
        mesh = done.get("mesh") or {}
        length = results_data.design_length_unit(study.Document)
        said = {
            "nodes": mesh.get("nodes", "-"),
            "elements": mesh.get("elements", "-"),
            "size": core.fmt(core.convert(mesh.get("size"), length)),
            "unit": length,
            "date": done.get("solved", "-"),
            "seconds": core.fmt(done.get("seconds")),
        }
        self.mesh.setText(
            tr("Mesh: {nodes} nodes, {elements} elements (parabolic), average size {size} {unit}. Solved {date} in {seconds} s.", **said)
            if mesh.get("order") == "parabolic"
            else tr("Mesh: {nodes} nodes, {elements} elements (linear), average size {size} {unit}. Solved {date} in {seconds} s.", **said)
        )

    def _targets_changed(self, *_args):
        try:
            lower, upper = core.targets(self.lower.value(), self.upper.value())
            self.session.targets = (lower, upper)
            self.session.bands = bool(self.bands.isChecked())
            if self.session.active:
                self.session.apply()
            self.fill()
        except Exception as exc:
            warn("Results Details: %s" % exc)

    def _deformation_changed(self, _index):
        try:
            key = self.deformation.currentData()
            if key and self.session.active:
                self.session.set_deformation(key)
        except Exception as exc:
            warn("Results Details: %s" % exc)

    def closeEvent(self, event):
        OPEN["details"] = None
        super().closeEvent(event)


def refill_details(session):
    """Results Details, when open for this session, filled again (another moment is shown)."""
    dialog = OPEN.get("details")
    try:
        if dialog is not None and dialog.session is session and dialog.isVisible():
            dialog.fill()
    except RuntimeError:
        OPEN["details"] = None


def details(session):
    dialog = OPEN.get("details")
    try:
        if dialog is not None and dialog.isVisible() and dialog.session is session:
            dialog.fill()
            dialog.raise_()
            return dialog
        if dialog is not None:
            dialog.close()
    except RuntimeError:
        pass
    dialog = DetailsDialog(session)
    OPEN["details"] = dialog
    dialog.show()
    log("Results Details opened")
    return dialog


# -- Compare ---------------------------------------------------------------------------------------
class CompareDialog(QtWidgets.QDialog):
    """Compare: tick 2 to 4 of the design's studies with results."""

    def __init__(self, session):
        super().__init__(_main())
        self.setObjectName("Fission180SimCompare")
        self.setWindowTitle(tr("Compare"))
        self.session = session
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(tr("Studies to compare (2 to {most}):", most=core.COMPARE_MOST)))
        self.listing = QtWidgets.QListWidget()
        self.listing.setObjectName("Fission180SimCompareStudies")
        from . import simulation_results_ui as ui

        self.studies = ui.studies_with_results(session.doc)
        current = session.study
        for study in self.studies:
            item = QtWidgets.QListWidgetItem(study.Label)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            ticked = study is current or len(self.studies) <= 2
            item.setCheckState(QtCore.Qt.Checked if ticked else QtCore.Qt.Unchecked)
            self.listing.addItem(item)
        self.listing.itemChanged.connect(lambda *_a: self._count())
        layout.addWidget(self.listing)
        note = QtWidgets.QLabel(
            tr("The 3D view splits in panes, one study in each, turning together, on one colour "
            "scale: the same colour is the same value in every study.")
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        self.go = QtWidgets.QPushButton(tr("Compare"))
        self.go.setObjectName("Fission180SimCompareGo")
        self.go.setDefault(True)
        self.go.clicked.connect(self._go)
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180SimCompareCancel")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(self.go)
        buttons.addWidget(cancel)
        layout_items.add_layout(layout, buttons)
        self._count()

    def chosen(self):
        out = []
        for row, study in enumerate(self.studies):
            item = self.listing.item(row)
            if item is not None and item.checkState() == QtCore.Qt.Checked:
                out.append(study)
        return out

    def _count(self):
        try:
            count = len(self.chosen())
            self.go.setEnabled(2 <= count <= core.COMPARE_MOST)
            self.go.setText(tr("Compare {count} Studies", count=count) if count else tr("Compare"))
        except Exception as exc:
            warn("Compare: %s" % exc)

    def _go(self):
        try:
            chosen = self.chosen()
            self.accept()
            from . import simulation_results_ui as ui

            ui.start_compare(chosen)
        except Exception as exc:
            warn("Compare: %s" % exc)

    def done(self, code):
        OPEN["compare"] = None
        super().done(code)


def compare(session):
    dialog = CompareDialog(session)
    OPEN["compare"] = dialog
    dialog.show()
    log("Compare opened")
    return dialog


# -- Legend Min/Max --------------------------------------------------------------------------------
class RangeDialog(QtWidgets.QDialog):
    """Legend Min/Max (Fusion's legacy legend range): the values the colours run between, in the
    legend's unit; values beyond them take the end colours. Reset goes back to the result's own
    min and max. Not for the safety factor (Fusion offers none for it)."""

    def __init__(self, session):
        super().__init__(_main())
        self.setObjectName("Fission180SimRange")
        self.session = session
        self.setWindowTitle(tr("Legend Min/Max"))
        self.unit = session.unit()
        key = session.result
        stats = session.data.stats(key)
        lo, hi, _reverse = session.scale()
        layout = QtWidgets.QFormLayout(self)
        layout.addRow(QtWidgets.QLabel(core.result_name(key)))
        self.low = NumberBox()
        self.low.setObjectName("Fission180SimRangeMin")
        self.high = NumberBox()
        self.high.setObjectName("Fission180SimRangeMax")
        span = max(abs(stats.get("max") or 0.0), abs(stats.get("min") or 0.0), 1e-9) * 10.0
        for spin in (self.low, self.high):
            spin.setDecimals(6)
            spin.setRange(core.convert(-span, self.unit), core.convert(span, self.unit))
            spin.setKeyboardTracking(False)
            spin.setSuffix(" " + self.unit if self.unit else "")
        self.low.setValue(core.convert(lo, self.unit))
        self.high.setValue(core.convert(hi, self.unit))
        layout.addRow(tr("Min"), self.low)
        layout.addRow(tr("Max"), self.high)
        own = QtWidgets.QLabel(
            tr("The result runs from {low} to {high}.",
                low=core.with_unit(core.convert(stats.get("min"), self.unit), self.unit),
                high=core.with_unit(core.convert(stats.get("max"), self.unit), self.unit),
            )
        )
        own.setWordWrap(True)
        layout.addRow(own)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        layout.addRow(self.message)
        buttons = QtWidgets.QHBoxLayout()
        reset = QtWidgets.QPushButton(tr("Reset"))
        reset.setObjectName("Fission180SimRangeReset")
        reset.setAutoDefault(False)
        reset.clicked.connect(self._reset)
        ok = QtWidgets.QPushButton(tr("OK"))
        ok.setObjectName("Fission180SimRangeOK")
        ok.setDefault(True)
        ok.clicked.connect(self._ok)
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180SimRangeCancel")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(reset)
        buttons.addStretch(1)
        buttons.addWidget(ok)
        buttons.addWidget(cancel)
        layout.addRow(buttons)

    def _base(self, value):
        return core.to_base(value, self.unit)

    def _ok(self):
        try:
            for spin in (self.low, self.high):
                spin.interpretText()  # what was typed and not yet taken (no Enter, no Tab)
            lo, hi = self.low.value(), self.high.value()
            if abs(hi - lo) < 1e-12:
                self.message.setText(tr("Min and Max must differ."))
                return
            self.session.set_range((self._base(lo), self._base(hi)))
            self.accept()
        except Exception as exc:
            warn("Legend Min/Max: %s" % exc)

    def _reset(self):
        try:
            self.session.set_range(None)
            self.accept()
        except Exception as exc:
            warn("Legend Min/Max: %s" % exc)

    def done(self, code):
        OPEN["range"] = None
        super().done(code)


def legend_range(session):
    dialog = RangeDialog(session)
    OPEN["range"] = dialog
    dialog.show()
    log("Legend Min/Max opened")
    return dialog


# -- Reaction Force --------------------------------------------------------------------------------
class ReactionsDialog(QtWidgets.QDialog):
    """The force and the moment each constraint takes to hold the part (as the solve worked
    them out), and under them what the loads give: together they are nothing, or it says so."""

    def __init__(self, session, found):
        super().__init__(_main())
        self.session = session
        self.setObjectName("Fission180SimReactions")
        self.setWindowTitle(tr("Reaction Force"))
        box = QtWidgets.QVBoxLayout(self)
        study = session.study
        units = results_data.force_unit(study.Document), results_data.moment_unit(study.Document)
        turns = results_data.reaction_moments(study)
        rows = [(label, force, turns.get(label)) for label, force in sorted(found.items())]
        table = self._table("Fission180SimReactionTable", tr("Constraint"), rows, units)
        box.addWidget(table)
        self.loads = self.sums = None
        balance = results_data.balance(study)
        if balance:
            rows = [
                (row["label"], row["force"], None)  # (their moments need no place of their own)
                for row in balance["rows"]
            ]
            rows.append((tr("All loads"), balance["loads"], None))
            rows.append((tr("All constraints"), balance["reactions"], None))
            box.addWidget(QtWidgets.QLabel(tr("What the loads give")))
            self.loads = self._table("Fission180SimLoadTable", tr("Load", about="noun: a force on the part"), rows, units, moments=False)
            box.addWidget(self.loads)
            self.sums = QtWidgets.QLabel(
                results_data.doubt(study)
                or tr("The constraints take all of it: the loads arrived as you gave them.")
            )
            self.sums.setObjectName("Fission180SimBalance")
            self.sums.setWordWrap(True)
            if not balance["ok"]:
                self.sums.setProperty("role", "warning")
            box.addWidget(self.sums)
        self.bolts = None
        rows = results_data.bolts(session.study)
        if rows:
            bolts = QtWidgets.QTableWidget(len(rows), len(core.BOLT_COLUMNS))
            bolts.setObjectName("Fission180SimBoltTable")
            bolts.setHorizontalHeaderLabels(core.BOLT_COLUMNS)
            bolts.verticalHeader().setVisible(False)
            bolts.horizontalHeader().setStretchLastSection(True)
            bolts.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
            for r, (label, b) in enumerate(rows):
                texts = [label] + [
                    core.fmt(b[k])
                    for k in ("diameter", "preload", "axial", "shear", "moment", "stress")
                ]
                for c, text in enumerate(texts):
                    bolts.setItem(r, c, QtWidgets.QTableWidgetItem(text))
            bolts.resizeColumnsToContents()
            box.addWidget(QtWidgets.QLabel(tr("What each Bolt Connector carries:")))
            box.addWidget(bolts)
            self.bolts = bolts
        hint = QtWidgets.QLabel(
            tr("Each constraint's total is shown on the model while this is open. A moment is about "
            "the middle of what the constraint holds.")
        )
        hint.setWordWrap(True)
        hint.setProperty("role", "dim")
        box.addWidget(hint)
        close = QtWidgets.QPushButton(tr("Close"))
        close.setObjectName("Fission180SimReactionsClose")
        close.clicked.connect(self.close)
        box.addWidget(close)
        self.table = table
        self._show_every_column()
        self._tags(True)

    def _show_every_column(self):
        """As wide as the wider table (a total or a moment past the edge is easily missed), but
        never wider than the main window."""
        wide = max(
            sum(t.columnWidth(c) for c in range(t.columnCount()))
            for t in (self.table, self.loads)
            if t is not None
        )
        wide += 2 * self.table.frameWidth() + self.table.verticalScrollBar().sizeHint().width()
        margins = self.layout().contentsMargins()
        wide += margins.left() + margins.right()
        parent = self.parentWidget()
        if parent is not None:
            wide = min(wide, int(parent.width() * 0.9))
        self.resize(max(wide, self.sizeHint().width()), self.sizeHint().height())

    def _table(self, name, title, rows, units, moments=True):
        (force, per), (turning, per_turn) = units
        heads = [title] + [tfmt("{axis} ({unit})", axis=c, unit=force) for c in ("X", "Y", "Z", tr("Total"))]
        if moments:
            heads += [tr("Moment {axis} ({unit})", about="a turning force", axis=c, unit=turning) for c in ("X", "Y", "Z")]
        table = QtWidgets.QTableWidget(len(rows), len(heads))
        table.setObjectName(name)
        table.setHorizontalHeaderLabels(heads)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setStretchLastSection(True)
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        for r, (label, vector, turn) in enumerate(rows):
            vector = [c / per for c in vector]
            largest = max([abs(c) for c in vector] + [0.0])
            vector = [0.0 if abs(c) <= 1e-6 * largest else c for c in vector]
            total = sum(c * c for c in vector) ** 0.5
            texts = [label] + [core.fmt(c) for c in vector + [total]]
            if moments:
                texts += ["-"] * 3 if turn is None else [core.fmt(c / per_turn) for c in turn]
            for c, text in enumerate(texts):
                table.setItem(r, c, QtWidgets.QTableWidgetItem(text))
        table.resizeColumnsToContents()
        _fit_rows(table, 6)
        return table

    def _tags(self, on):
        try:
            if self.session.active:
                self.session.reaction_tags = bool(on)
                self.session.update_tags()
        except Exception as exc:
            warn("Reaction Force: %s" % exc)

    def closeEvent(self, event):
        self._tags(False)
        OPEN["reactions"] = None
        super().closeEvent(event)


def reactions(session):
    found = results_data.reactions(session.study)
    if not found:
        from . import commands

        commands.tell(tr("This solve has no reaction forces: solve the study again."))
        return None
    old = OPEN.get("reactions")
    try:
        if old is not None:
            old.close()
    except RuntimeError:
        pass
    dialog = ReactionsDialog(session, found)
    OPEN["reactions"] = dialog
    dialog.show()
    log("Reaction Force opened")
    return dialog


# -- Animate: Save ---------------------------------------------------------------------------------
class AnimationSaveDialog(QtWidgets.QDialog):
    """Save the animation (Fusion saves it as a video): an MP4, animated GIF or WebP of the steps
    and play mode chosen in the animation bar, at its speed, the legend drawn in each frame."""

    def __init__(self, session):
        super().__init__(_main())
        self.setObjectName("Fission180SimSaveAnimation")
        self.session = session
        self.setWindowTitle(tr("Save Animation"))
        self.setMinimumWidth(520)
        layout = QtWidgets.QFormLayout(self)
        anim = session.anim
        cycle = core.animation_cycle(anim["frames"], anim["mode"])
        about = QtWidgets.QLabel(
            trn(
                "{n} picture ({steps} steps, {mode}), {seconds} s each: the part bending as the animation shows it, with the legend.",
                "{n} pictures ({steps} steps, {mode}), {seconds} s each: the part bending as the animation shows it, with the legend.",
                len(cycle), steps=anim["frames"], mode=dict(core.ANIMATION_MODES).get(anim["mode"], anim["mode"]), seconds=core.fmt(core.animation_interval_ms(anim["speed"], anim["frames"]) / 1000.0, 2),
            )
        )
        about.setWordWrap(True)
        layout.addRow(about)
        row = QtWidgets.QHBoxLayout()
        self.path_field = QtWidgets.QLineEdit(results_data.default_animation_path(session.study))
        self.path_field.setObjectName("Fission180SimAnimationPath")
        row.addWidget(self.path_field, 1)
        browse = QtWidgets.QPushButton(tr("Browse..."))
        browse.setAutoDefault(False)
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        layout.addRow(tr("File"), row)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180SimAnimationMessage")
        self.message.setWordWrap(True)
        layout.addRow("", self.message)
        buttons = QtWidgets.QHBoxLayout()
        self.save_button = QtWidgets.QPushButton(tr("Save"))
        self.save_button.setObjectName("Fission180SimAnimationSaveFile")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._save)
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180SimAnimationCancel")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        buttons.addStretch(1)
        buttons.addWidget(self.save_button)
        buttons.addWidget(cancel)
        layout.addRow(buttons)
        self.written = None

    def _browse(self):
        try:
            path, _filter = QtWidgets.QFileDialog.getSaveFileName(
                self,
                tr("Save the animation"),
                self.path_field.text(),
                tjoin(";;", [name for _ext, name in core.ANIMATION_FILES]),
            )
            if path:
                self.path_field.setText(core.animation_file(path))
        except Exception as exc:
            warn("Save Animation: %s" % exc)

    def _save(self):
        try:
            path = core.animation_file(self.path_field.text())
            folder = os.path.dirname(path) or "."
            if not os.path.isdir(folder):  # (the person's to fix: said here, not an error)
                self.message.setText(tr("The folder {folder} does not exist: choose another.", folder=folder))
                log("Save Animation: no folder %s" % folder)
                return
            self.message.setText(tr("Making the pictures..."))
            QtWidgets.QApplication.processEvents()
            count = save_animation(self.session, path)
            self.written = path
            self.message.setText(trn("Saved {n} picture to {file}", "Saved {n} pictures to {file}", count, file=path))
            self.accept()
        except Exception as exc:
            self.message.setText(tr("Could not save the animation: {error}", error=exc))
            warn("Save Animation: %s" % exc)

    def done(self, code):
        OPEN["animation"] = None
        super().done(code)


def save_animation_dialog(session):
    dialog = OPEN.get("animation")
    try:
        if dialog is not None:
            dialog.close()
    except RuntimeError:
        pass
    dialog = AnimationSaveDialog(session)
    OPEN["animation"] = dialog
    dialog.show()
    return dialog


def save_animation(session, path, size=None):
    """Write the animation to `path` (.gif or .webp, with Pillow, which FreeCAD bundles; .mp4 with
    Fission 180's own writer): one picture of the 3D view per step (the camera as it is, the
    legend drawn in). Returns the number of pictures."""
    try:
        from PIL import Image
    except ImportError:
        raise ValueError(
            tr("saving an animation needs Pillow (a Python picture library), which this FreeCAD "
            "does not include")
        )

    path = core.animation_file(path)
    folder = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(folder):
        raise ValueError(tr("the folder {folder} does not exist", folder=folder))
    playing = session.anim["playing"]
    if playing:
        session.stop_animation()
    gl = session.gl
    if size is None:
        width = min(max(gl.width() if gl is not None else 800, 320), 960)
        height = int(round(width * (gl.height() / float(gl.width())))) if gl is not None else 500
        size = (width, max(height, 200))
    full = session.factor()
    if full == 0.0:
        full = session.factor("adjusted")  # (Undeformed chosen: the animation shows Adjusted)
    cycle = core.animation_cycle(
        session.anim["frames"], session.anim["mode"], rules.swings(session.kind)
    )
    pictures = []
    work = tempfile.mkdtemp(prefix="fission180-animation-")
    try:
        for k, fraction in enumerate(cycle):
            session.display.set_factor(full * fraction)
            if session.slice is not None:
                session._apply_slice()
            if session.iso_on:
                session._apply_iso()
            QtWidgets.QApplication.processEvents()
            frame = os.path.join(work, "frame%03d.png" % k)
            session.view.saveImage(frame, int(size[0]), int(size[1]), "Current")
            if not os.path.isfile(frame):
                raise ValueError(tr("the 3D view gave no picture"))
            _draw_legend(frame, session.legend_info)
            with Image.open(frame) as image:
                pictures.append(image.convert("RGB"))
        ms = core.animation_interval_ms(session.anim["speed"], session.anim["frames"])
        once = session.anim["mode"] == "once"
        if path.lower().endswith(".mp4"):
            import numpy as np

            from . import mp4_h264_core

            fps, rounds = core.video_plan(len(pictures), ms, session.anim["mode"])
            frames = [np.asarray(p)[: p.height // 2 * 2, : p.width // 2 * 2] for p in pictures]
            video = mp4_h264_core.Mp4Writer(path, frames[0].shape[1], frames[0].shape[0], fps)
            try:
                for _round in range(rounds):
                    for frame in frames:
                        video.add(frame)
            finally:
                video.close()
        elif path.lower().endswith(".webp"):
            options = {"loop": 1 if once else 0, "quality": 85}
            pictures[0].save(
                path, "WEBP", save_all=True, append_images=pictures[1:], duration=ms, **options
            )
        else:
            frames = [p.quantize(colors=255, method=Image.Quantize.MEDIANCUT) for p in pictures]
            options = {} if once else {"loop": 0}
            frames[0].save(
                path, "GIF", save_all=True, append_images=frames[1:], duration=ms, **options
            )
    finally:
        for name in os.listdir(work):
            try:
                os.remove(os.path.join(work, name))
            except OSError:
                pass
        try:
            os.rmdir(work)
        except OSError:
            pass
        session.display.set_factor(session.factor())
        if session.slice is not None:
            session._apply_slice()
        if session.iso_on:
            session._apply_iso()
        session._redraw()
        if playing:
            session.play()
    log("results: animation saved to %s (%d pictures)" % (path, len(pictures)))
    return len(pictures)


# -- Solver Data -----------------------------------------------------------------------------------
class SolverDataDialog(QtWidgets.QDialog):
    """Solver Data (Fusion: INSPECT > Solver Data): how the study was solved - when, how long
    each step took, the mesh the solver worked on (nodes, elements, their quality), the
    adaptive mesh refinement's solves, and the solver's messages."""

    def __init__(self, session):
        super().__init__(_main())
        self.setObjectName("Fission180SimSolverData")
        self.session = session
        study = session.study
        self.setWindowTitle(tr("Solver Data"))
        self.setMinimumWidth(480)
        self.setStyleSheet(PANEL_STYLE)
        box = QtWidgets.QVBoxLayout(self)
        heading = QtWidgets.QLabel(study.Label if study is not None else "")
        heading.setObjectName("Fission180SimSolverStudy")
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        box.addWidget(heading)
        self.rows = core.solver_rows(
            simulation.summary(study) if study is not None else {},
            _mesh_summary(study),
        )
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180SimSolverTree")
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels(["", ""])
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        for section, items in self.rows:
            top = QtWidgets.QTreeWidgetItem([section, ""])
            bold = top.font(0)
            bold.setBold(True)
            top.setFont(0, bold)
            self.tree.addTopLevelItem(top)
            top.setFirstColumnSpanned(True)
            for name, value in items:
                child = QtWidgets.QTreeWidgetItem([name, value] if name else [value, ""])
                top.addChild(child)
                if not name:  # a message: the whole width
                    child.setFirstColumnSpanned(True)
                    child.setToolTip(0, value)
            top.setExpanded(True)
        self.tree.resizeColumnToContents(0)
        lines = sum(1 + len(items) for _section, items in self.rows)
        row = self.tree.sizeHintForRow(0) if lines else 20
        self.tree.setMinimumHeight(min(600, max(200, (row + 2) * (lines + 1))))
        box.addWidget(self.tree)
        if not self.rows:
            box.addWidget(QtWidgets.QLabel(tr("This study has no solver data: solve it again.")))
        stale = QtWidgets.QLabel(core.OUT_OF_DATE)
        stale.setProperty("role", "warning")
        stale.setWordWrap(True)
        stale.setVisible(study is not None and results_data.out_of_date(study))
        box.addWidget(stale)
        row = QtWidgets.QHBoxLayout()
        copy = QtWidgets.QPushButton(tr("Copy"))
        copy.setObjectName("Fission180SimSolverCopy")
        copy.setAutoDefault(False)
        copy.setToolTip(tr("Copy the solver data as text (to paste it in a message or a note)"))
        copy.clicked.connect(self.copy)
        row.addWidget(copy)
        row.addStretch(1)
        close = QtWidgets.QPushButton(tr("Close"))
        close.setObjectName("Fission180SimSolverClose")
        close.clicked.connect(self.close)
        row.addWidget(close)
        layout_items.add_layout(box, row)

    def text(self):
        study = self.session.study
        head = study.Label if study is not None else ""
        return (head + "\n" if head else "") + core.solver_text(self.rows)

    def copy(self):
        try:
            QtWidgets.QApplication.clipboard().setText(as_shown(self.text()))
            log("results: solver data copied")
        except Exception as exc:
            warn("Solver Data: %s" % exc)

    def closeEvent(self, event):
        OPEN["solver"] = None
        super().closeEvent(event)


def _mesh_summary(study):
    """The mesh statistics, when they are the solved mesh's (a mesh made again since, with
    Generate Mesh, is another mesh)."""
    if study is None:
        return {}
    try:
        stats = simulation.mesh_summary(study) or {}
        solved = simulation.summary(study).get("mesh") or {}
    except Exception:
        return {}
    same = stats.get("nodes") == solved.get("nodes") and stats.get("elements") == solved.get(
        "elements"
    )
    return stats if same and not stats.get("stale") else {}


def solver_data(session):
    dialog = OPEN.get("solver")
    try:
        if dialog is not None:
            dialog.close()
    except RuntimeError:
        pass
    dialog = SolverDataDialog(session)
    OPEN["solver"] = dialog
    dialog.show()
    log("Solver Data opened")
    return dialog


# -- Convergence Plot (adaptive mesh refinement) ---------------------------------------------------
def convergence_data(session, study=None):
    """The convergence plot's data (simulation_results_core.convergence) of the session's
    study (or `study`), in the unit the legend uses for that kind of result; None when the
    study was not solved with adaptive mesh refinement."""
    study = study or session.study
    if study is None:
        return None
    adaptive = (simulation.summary(study) or {}).get("adaptive") or {}
    if not adaptive.get("passes"):
        return None
    tolerance = None
    try:
        plan = sim.adaptive_plan(simulation.settings(study).get("adaptive"))
        if plan is not None:
            tolerance = plan[1]
    except Exception:
        tolerance = None
    key = adaptive.get("result") or "von_mises"
    unit = None
    try:
        if core.is_result(key):
            unit = session.unit(key)
    except Exception:
        unit = None
    return core.convergence(adaptive, tolerance, unit)


class ConvergenceChart(QtWidgets.QWidget):
    """The convergence plot: the result's value at each solve, left to right, joined by a line,
    over a shaded band (the tolerance around the last solve's value: inside it, the last change
    was small enough)."""

    MARGINS = (72, 22, 18, 44)  # left, top, right, bottom (px)
    LINE = "#3d8fd6"
    BAND = (60, 196, 106, 55)
    GOOD = "#3cc46a"
    NOT_YET = "#f2a03d"

    def __init__(self, data, parent=None, paper=False):
        super().__init__(parent)
        mirror.keep(self)  # (numbers run from left to right in every language)
        self.setObjectName("Fission180SimConvergenceChart")
        self.data = data or {"solves": []}
        self.paper = paper  # (dark text on white, for the report, whatever the look)
        self.setMinimumSize(460, 250)

    def band(self):
        """(low, high) of the tolerance band around the last value, or None."""
        solves = self.data.get("solves") or []
        tolerance = self.data.get("tolerance")
        if not solves or tolerance is None or solves[-1]["value"] is None:
            return None
        last = float(solves[-1]["value"])
        half = abs(last) * float(tolerance) / 100.0
        return last - half, last + half

    def ticks(self):
        values = [s["value"] for s in self.data.get("solves") or [] if s["value"] is not None]
        if not values:
            return []
        lo, hi = min(values), max(values)
        band = self.band()
        if band is not None:
            lo, hi = min(lo, band[0]), max(hi, band[1])
        return core.nice_ticks(lo, hi, 5)

    def _area(self):
        left, top, right, bottom = self.MARGINS
        return QtCore.QRectF(
            left, top, max(self.width() - left - right, 1), max(self.height() - top - bottom, 1)
        )

    def _y(self, value, ticks, area):
        span = (ticks[-1] - ticks[0]) or 1.0
        return area.bottom() - area.height() * (value - ticks[0]) / span

    def _x(self, index, area):
        count = max(len(self.data.get("solves") or []), 1)
        return area.left() + area.width() * (index + 0.5) / count

    def points(self):
        """Each solve's dot in the widget: [(x, y) or None]."""
        ticks = self.ticks()
        area = self._area()
        out = []
        for index, solve in enumerate(self.data.get("solves") or []):
            if not ticks or solve["value"] is None:
                out.append(None)
                continue
            out.append((self._x(index, area), self._y(solve["value"], ticks, area)))
        return out

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        try:
            self._paint(painter)
        except Exception as exc:
            warn("Convergence Plot: %s" % exc)
        finally:
            painter.end()

    def _paint(self, painter):
        from . import theme

        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        if self.paper:
            text, base = QtGui.QColor("#1f2329"), QtGui.QColor("#ffffff")
        else:
            text = QtGui.QColor(theme.TEXT or "#f5f5f5")
            base = QtGui.QColor(theme.FIELD or "#2f3540")
        grid = QtGui.QColor(text)
        grid.setAlpha(45)
        area = self._area()
        painter.fillRect(self.rect(), base)
        ticks = self.ticks()
        solves = self.data.get("solves") or []
        metrics = painter.fontMetrics()
        if not ticks:
            painter.setPen(text)
            painter.drawText(self.rect(), QtCore.Qt.AlignCenter, tr("No values to plot."))
            return
        band = self.band()
        if band is not None:  # the tolerance around the last solve's value
            top = self._y(band[1], ticks, area)
            bottom = self._y(band[0], ticks, area)
            painter.fillRect(
                QtCore.QRectF(area.left(), top, area.width(), bottom - top),
                QtGui.QColor(*self.BAND),
            )
            painter.setPen(text)
            painter.drawText(
                QtCore.QRectF(area.left() + 4, top + 2, area.width() - 8, metrics.height()),
                QtCore.Qt.AlignRight | QtCore.Qt.AlignTop,
                tr("within {percent} % of the last solve", percent=core.fmt(self.data.get("tolerance"))),
            )
        for value in ticks:  # the value grid and its labels
            y = self._y(value, ticks, area)
            painter.setPen(QtGui.QPen(grid, 1))
            painter.drawLine(QtCore.QPointF(area.left(), y), QtCore.QPointF(area.right(), y))
            painter.setPen(text)
            painter.drawText(
                QtCore.QRectF(0, y - 9, area.left() - 8, 18),
                QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter,
                core.fmt(value),
            )
        painter.setPen(QtGui.QPen(text, 1))
        painter.drawLine(area.bottomLeft(), area.bottomRight())
        painter.drawLine(area.bottomLeft(), area.topLeft())
        slot = area.width() / max(len(solves), 1)
        for index, solve in enumerate(solves):  # the solves along the bottom
            x = self._x(index, area)
            label = tr("Solve {number}", number=solve["solve"])
            nodes = trn("{n} node", "{n} nodes", solve["nodes"], n=typed_number.counted(solve["nodes"]))
            if metrics.horizontalAdvance(nodes) > slot - 4:
                label, nodes = str(solve["solve"]), ""
            painter.drawText(
                QtCore.QRectF(x - slot / 2, area.bottom() + 4, slot, metrics.height()),
                QtCore.Qt.AlignHCenter | QtCore.Qt.AlignTop,
                label,
            )
            if nodes:
                painter.drawText(
                    QtCore.QRectF(
                        x - slot / 2, area.bottom() + 4 + metrics.height(), slot, metrics.height()
                    ),
                    QtCore.Qt.AlignHCenter | QtCore.Qt.AlignTop,
                    nodes,
                )
        dots = [QtCore.QPointF(*p) for p in self.points() if p is not None]
        if len(dots) > 1:
            painter.setPen(QtGui.QPen(QtGui.QColor(self.LINE), 2))
            painter.drawPolyline(QtGui.QPolygonF(dots))
        converged = self.data.get("converged")
        for index, place in enumerate(self.points()):
            if place is None:
                continue
            last = index == len(solves) - 1
            colour = self.LINE
            if last and converged is not None:
                colour = self.GOOD if converged else self.NOT_YET
            painter.setPen(QtGui.QPen(base, 1.5))
            painter.setBrush(QtGui.QColor(colour))
            radius = 6.0 if last else 4.5
            painter.drawEllipse(QtCore.QPointF(*place), radius, radius)
            painter.setPen(text)
            painter.drawText(
                QtCore.QRectF(place[0] - slot / 2, place[1] - 10 - metrics.height(), slot, 16),
                QtCore.Qt.AlignHCenter | QtCore.Qt.AlignBottom,
                core.fmt(solves[index]["value"]),
            )


class ConvergenceDialog(QtWidgets.QDialog):
    """Convergence Plot (Fusion: the 2D convergence plot of a study solved with adaptive mesh
    refinement): the judged result at each solve (a chart and a table with the nodes and the
    change between solves) and whether it converged within the settings' tolerance."""

    def __init__(self, session, data):
        super().__init__(_main())
        self.setObjectName("Fission180SimConvergence")
        self.session = session
        self.data = data
        study = session.study
        self.setWindowTitle(tr("Convergence Plot"))
        self.setStyleSheet(PANEL_STYLE)
        box = QtWidgets.QVBoxLayout(self)
        heading = QtWidgets.QLabel(study.Label if study is not None else "")
        heading.setObjectName("Fission180SimConvergenceStudy")
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        box.addWidget(heading)
        unit = data.get("unit") or ""
        axis = QtWidgets.QLabel(
            tr("{result}: {what} ({unit}), at each solve of the adaptive mesh refinement", result=data["title"], what=data["said"], unit=unit)
            if unit
            else tr("{result}: {what}, at each solve of the adaptive mesh refinement", result=data["title"], what=data["said"])
        )
        axis.setObjectName("Fission180SimConvergenceAxis")
        axis.setWordWrap(True)
        box.addWidget(axis)
        self.chart = ConvergenceChart(data, self)
        box.addWidget(self.chart, 1)
        self.table = QtWidgets.QTableWidget(len(data["solves"]), 5)
        self.table.setObjectName("Fission180SimConvergenceTable")
        self.table.setHorizontalHeaderLabels(
            [
                tr("Solve", about="noun: one run of the solver"),
                tr("Nodes"),
                tr("Elements"),
                tr("Value ({unit})", unit=unit) if unit else tr("Value"),
                tr("Change", about="noun: how much a result changed"),
            ]
        )
        self.table.horizontalHeaderItem(3).setToolTip(
            tfmt("{result}: {what}", result=data["title"], what=data["said"])
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        for row, solve in enumerate(data["solves"]):
            cells = (
                str(solve["solve"]),
                typed_number.counted(solve["nodes"]),
                typed_number.counted(solve["elements"]),
                core.fmt(solve["value"]),
                "-" if solve["change"] is None else "%s %%" % core.fmt(solve["change"], 3),
            )
            for column, value in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(value)
                item.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                self.table.setItem(row, column, item)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        rows = len(data["solves"])
        height = min(
            260,
            header.sizeHint().height()
            + (self.table.verticalHeader().defaultSectionSize() * rows)
            + 6,
        )
        self.table.setMinimumHeight(height)
        self.table.setMaximumHeight(height)
        box.addWidget(self.table)
        self.sentence = QtWidgets.QLabel(data["sentence"])
        self.sentence.setObjectName("Fission180SimConvergenceSentence")
        self.sentence.setWordWrap(True)
        if data.get("converged") is False:
            self.sentence.setProperty("role", "warning")
        box.addWidget(self.sentence)
        stale = QtWidgets.QLabel(core.OUT_OF_DATE)
        stale.setProperty("role", "warning")
        stale.setWordWrap(True)
        stale.setVisible(study is not None and results_data.out_of_date(study))
        box.addWidget(stale)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        close = QtWidgets.QPushButton(tr("Close"))
        close.setObjectName("Fission180SimConvergenceClose")
        close.clicked.connect(self.close)
        row.addWidget(close)
        layout_items.add_layout(box, row)
        self.resize(560, 560)

    def closeEvent(self, event):
        OPEN["convergence"] = None
        super().closeEvent(event)


def convergence_plot(session):
    """Open the Convergence Plot of the session's study (None and a sentence when it was not
    solved with adaptive mesh refinement)."""
    dialog = OPEN.get("convergence")
    try:
        if dialog is not None:
            dialog.close()
    except RuntimeError:
        pass
    data = convergence_data(session)
    if data is None:
        from . import commands

        commands.tell(
            tr("This study was solved without adaptive mesh refinement: there is no convergence "
            "plot (Settings > Adaptive Mesh Refinement, then solve).")
        )
        return None
    dialog = ConvergenceDialog(session, data)
    OPEN["convergence"] = dialog
    dialog.show()
    log("Convergence Plot opened")
    return dialog


# -- Report ----------------------------------------------------------------------------------------
PICTURES = ("safety", "von_mises", "displacement")
MODES_PICTURED = 6  # a report draws the shapes of this many modes


def _picture_title(study, case, key):
    """The caption of a picture of a result."""
    kind = results_data.shown_kind(study, case)
    said = simulation.case_label(study, case or simulation.shown_case(study))
    if rules.has_modes(kind):
        return said
    return tfmt("{load_case}, {result}", load_case=said, result=core.result_name(key)) if kind == rules.SHAKE else core.result_name(key)


def pictured(kind):
    """The results a report has a picture of."""
    if rules.has_modes(kind):
        return ("mode",)
    if kind == rules.SHAKE:
        return ("displacement", "von_mises")
    if kind in rules.HEAT_ONLY:
        return tuple(k for k in ("temperature", "heat_flux") if k in core.result_keys(kind))
    if kind == rules.MOLDING:
        return ("fill_time", "fill_confidence", "fill_pressure", "weld_lines")
    return PICTURES + (("temperature",) if kind == "thermal_stress" else ())


class ReportDialog(QtWidgets.QDialog):
    """Report (Fusion: RESULT TOOLS > Report; General, Properties and Studies): a title, an
    author, a logo and a summary for the cover, the project, who approved it and the revision,
    the studies it covers (this design's with results), pictures or not, where to write it;
    Save, or Save and Open in the web browser."""

    def __init__(self, session):
        super().__init__(_main())
        self.setObjectName("Fission180SimReport")
        self.session = session
        self.setWindowTitle(tr("Report"))
        self.setMinimumWidth(560)
        study = session.study
        layout = QtWidgets.QFormLayout(self)
        self.title_field = QtWidgets.QLineEdit(tr("{study} report", study=study.Label))
        self.title_field.setObjectName("Fission180SimReportTitle")
        layout.addRow(tr("Title"), self.title_field)
        self.author_field = QtWidgets.QLineEdit("")
        self.author_field.setObjectName("Fission180SimReportAuthor")
        layout.addRow(tr("Author"), self.author_field)
        logo_row = QtWidgets.QHBoxLayout()
        self.logo_field = QtWidgets.QLineEdit("")
        self.logo_field.setObjectName("Fission180SimReportLogo")
        self.logo_field.setPlaceholderText(tr("A picture file (PNG, JPG, SVG), or nothing"))
        logo_row.addWidget(self.logo_field, 1)
        logo_browse = QtWidgets.QPushButton(tr("Browse..."))
        logo_browse.setAutoDefault(False)
        logo_browse.clicked.connect(lambda: self._browse_picture(self.logo_field))
        logo_row.addWidget(logo_browse)
        layout.addRow(tr("Logo"), logo_row)
        picture_row = QtWidgets.QHBoxLayout()
        self.picture_field = QtWidgets.QLineEdit("")
        self.picture_field.setObjectName("Fission180SimReportCoverPicture")
        self.picture_field.setPlaceholderText(tr("A picture for the cover, or nothing"))
        picture_row.addWidget(self.picture_field, 1)
        picture_browse = QtWidgets.QPushButton(tr("Browse..."))
        picture_browse.setAutoDefault(False)
        picture_browse.clicked.connect(lambda: self._browse_picture(self.picture_field))
        picture_row.addWidget(picture_browse)
        layout.addRow(tr("Cover picture"), picture_row)
        self.summary_field = QtWidgets.QPlainTextEdit("")
        self.summary_field.setObjectName("Fission180SimReportSummary")
        self.summary_field.setPlaceholderText(tr("What was studied and what came out of it"))
        self.summary_field.setFixedHeight(72)
        layout.addRow(tr("Summary"), self.summary_field)
        self.project_field = QtWidgets.QLineEdit("")
        self.project_field.setObjectName("Fission180SimReportProject")
        layout.addRow(tr("Project", about="in a report: the project a study belongs to"), self.project_field)
        self.approver_field = QtWidgets.QLineEdit("")
        self.approver_field.setObjectName("Fission180SimReportApprover")
        layout.addRow(tr("Approved by"), self.approver_field)
        self.revision_field = QtWidgets.QLineEdit("")
        self.revision_field.setObjectName("Fission180SimReportRevision")
        layout.addRow(tr("Revision"), self.revision_field)
        self.studies = QtWidgets.QListWidget()
        self.studies.setObjectName("Fission180SimReportStudies")
        others = [s for s in studies_with_results(study.Document) if s is not study]
        for one in [study] + others:
            item = QtWidgets.QListWidgetItem(one.Label)
            item.setData(QtCore.Qt.UserRole, one.Name)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.Checked if one is study else QtCore.Qt.Unchecked)
            self.studies.addItem(item)
        self.studies.setFixedHeight(min(120, 26 * (len(others) + 1) + 8))
        layout.addRow(tr("Studies"), self.studies)
        self.pictures = QtWidgets.QCheckBox(
            tr("Pictures: the loads and constraints, the safety factor, stress and displacement")
        )
        self.pictures.setObjectName("Fission180SimReportPictures")
        self.pictures.setChecked(True)
        layout.addRow("", self.pictures)
        row = QtWidgets.QHBoxLayout()
        self.path_field = QtWidgets.QLineEdit(results_data.default_report_path(study))
        self.path_field.setObjectName("Fission180SimReportPath")
        row.addWidget(self.path_field, 1)
        browse = QtWidgets.QPushButton(tr("Browse..."))
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        layout.addRow(tr("File"), row)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        layout.addRow("", self.message)
        buttons = QtWidgets.QHBoxLayout()
        self.save_button = QtWidgets.QPushButton(tr("Save"))
        self.save_button.setObjectName("Fission180SimReportSave")
        self.save_button.setDefault(True)  # Enter saves
        self.save_button.clicked.connect(lambda: self._save(False))
        self.open_button = QtWidgets.QPushButton(tr("Save and Open"))
        self.open_button.setObjectName("Fission180SimReportOpen")
        self.open_button.clicked.connect(lambda: self._save(True))
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180SimReportCancel")
        cancel.clicked.connect(self.reject)
        self.preview_button = QtWidgets.QPushButton(tr("Preview"))
        self.preview_button.setObjectName("Fission180SimReportPreview")
        self.preview_button.setAutoDefault(False)
        self.preview_button.setToolTip(
            tr("Open the report in the web browser without saving it (the dialog stays open)")
        )
        self.preview_button.clicked.connect(self._preview)
        buttons.addWidget(self.preview_button)
        buttons.addStretch(1)
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.open_button)
        buttons.addWidget(cancel)
        layout.addRow(buttons)
        self.written = None
        self.previewed = None

    def chosen(self):
        """The studies ticked, the active one first."""
        doc = self.session.doc
        out = []
        for i in range(self.studies.count()):
            item = self.studies.item(i)
            if item.checkState() != QtCore.Qt.Checked or doc is None:
                continue
            one = doc.getObject(item.data(QtCore.Qt.UserRole))
            if one is not None:
                out.append(one)
        return out

    def cover(self):
        return {
            "summary": self.summary_field.toPlainText().strip(),
            "logo": self.logo_field.text().strip(),
            "picture": self.picture_field.text().strip(),
            "project": self.project_field.text().strip(),
            "approver": self.approver_field.text().strip(),
            "revision": self.revision_field.text().strip(),
        }

    def _browse_picture(self, field):
        try:
            path, _filter = QtWidgets.QFileDialog.getOpenFileName(
                self, tr("A picture for the report"), "", tr("Pictures (*.png *.jpg *.jpeg *.svg *.gif)")
            )
            if path:
                field.setText(path)
        except Exception as exc:
            warn("Report: %s" % exc)

    def _browse(self):
        try:
            path, _filter = QtWidgets.QFileDialog.getSaveFileName(
                self, tr("Save the report"), self.path_field.text(), tr("Web page (*.html)")
            )
            if path:
                if not path.lower().endswith((".html", ".htm")):
                    path += ".html"
                self.path_field.setText(path)
        except Exception as exc:
            warn("Report: %s" % exc)

    def _save(self, open_after):
        try:
            self._save_now(open_after)
        except Exception as exc:
            warn("Report: %s" % exc)

    def _ready(self):
        """The studies ticked when the report can be made (the cover's files found), else
        None with the reason said."""
        studies = self.chosen()
        if not studies:
            self.message.setText(tr("Tick at least one study."))
            return None
        for key in ("logo", "picture"):
            picture = self.cover()[key]
            if picture and not os.path.isfile(picture):
                self.message.setText(
                    tr("The logo file was not found: {file}", file=picture)
                    if key == "logo"
                    else tr("The cover picture file was not found: {file}", file=picture)
                )
                return None
        return studies

    def _preview(self):
        """Fusion's Preview: the report opened in the web browser, nothing saved where the
        person chose (a page in the computer's temporary folder)."""
        try:
            studies = self._ready()
            if studies is None:
                return
            path = os.path.join(tempfile.gettempdir(), "Fission 180 report preview.html")
            self.message.setText(tr("Making the preview..."))
            QtWidgets.QApplication.processEvents()
            self.previewed = write(
                self.session,
                path,
                self.title_field.text().strip(),
                self.author_field.text().strip(),
                self.pictures.isChecked(),
                studies=studies,
                cover=self.cover(),
            )
            open_in_browser(self.previewed)
            self.message.setText(tr("The preview opened in the web browser (not saved)."))
        except Exception as exc:
            self.message.setText(tr("The preview could not be made: {error}", error=exc))
            log("report preview not made: %s" % exc)

    def _save_now(self, open_after):
        path = self.path_field.text().strip()
        if not path:
            self.message.setText(tr("Choose where to save the report."))
            return
        if not path.lower().endswith((".html", ".htm")):
            path += ".html"
        studies = self._ready()
        if studies is None:
            return
        try:
            self.message.setText(tr("Writing the report..."))
            QtWidgets.QApplication.processEvents()
            self.written = write(
                self.session,
                path,
                self.title_field.text().strip(),
                self.author_field.text().strip(),
                self.pictures.isChecked(),
                studies=studies,
                cover=self.cover(),
            )
        except Exception as exc:
            self.message.setText(tr("The report could not be saved: {error}", error=exc))
            log("report not saved: %s" % exc)
            return
        if open_after:
            try:
                open_in_browser(self.written)
            except Exception as exc:
                warn("Report: could not open it: %s" % exc)
        self.accept()

    def done(self, code):
        OPEN["report"] = None
        super().done(code)


def open_in_browser(path):
    """Open a page in the web browser (Save and Open, Preview)."""
    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))


def report(session):
    dialog = ReportDialog(session)
    OPEN["report"] = dialog
    dialog.show()
    log("Report opened")
    return dialog


def write(
    session, path, title="", author="", pictures=True, size=(900, 600), studies=None, cover=None
):
    """Write the report of the session's study, or of `studies` (this design's), with
    pictures: the setup (loads and constraints) and the results, the camera as it is."""
    studies = list(studies or [session.study])
    entries = []
    folder = tempfile.mkdtemp(prefix="fission180_report_")
    try:
        for k, study in enumerate(studies):
            images = []
            if pictures and session.active and session.view is not None:
                sub = os.path.join(folder, "s%d" % k)
                os.mkdir(sub)
                images = _setup_picture(session, study, sub, size)
                if study is session.study:
                    images += _pictures(session, sub, size)
                else:
                    images += _pictures_of(session, study, sub, size)
                images += _convergence_picture(session, study, sub, size)
                from . import simulation_time_ui

                images += simulation_time_ui.curve_picture(session, study, sub, size)
                from . import simulation_shake_ui

                images += simulation_shake_ui.curve_picture(session, study, sub, size)
                # a study with several load cases: the other cases' results drawn too
                solved = simulation.solved_cases(study)
                shown = simulation.shown_case(study)
                if rules.is_moment(shown):  # (the curve shows the others)
                    solved = [shown]
                elif rules.has_modes(results_data.kind_of(study)):
                    solved = [
                        c
                        for c in solved
                        if c != shown and rules.load_case_of(c) == rules.load_case_of(shown)
                    ][: MODES_PICTURED - 1]
                    solved = [shown] + solved
                if solved and shown not in solved:  # (made after the solve)
                    shown = solved[0]
                if len(solved) > 1:
                    by_case = {shown: images}
                    for case in solved:
                        if case == shown:
                            continue
                        case_sub = os.path.join(sub, "case%s" % case.replace(":", "_"))
                        os.mkdir(case_sub)
                        by_case[case] = _pictures_of(session, study, case_sub, size, case)
                    images = by_case
            entries.append((study, images))
        results_data.write_report(
            entries[0][0],
            path,
            title or None,
            author,
            entries[0][1],
            session.targets[0],
            session.targets[1],
            cover=cover,
            more=entries[1:],
            unit_of=session.unit,
        )
    finally:
        import shutil

        shutil.rmtree(folder, ignore_errors=True)
    log("report written: %s" % path)
    return path


def _convergence_picture(session, study, folder, size):
    """The Convergence Plot's chart as a picture (a study solved with adaptive mesh
    refinement; none otherwise)."""
    try:
        data = convergence_data(session, study)
        if data is None:
            return []
        chart = ConvergenceChart(data, paper=True)
        chart.resize(max(460, int(size[0] * 0.8)), max(250, int(size[1] * 0.5)))
        path = os.path.join(folder, "convergence.png")
        chart.grab().save(path)
        chart.deleteLater()
        if data.get("unit"):
            words = tr("Convergence: {result} ({unit}) at each solve", result=data["title"], unit=data["unit"])
        else:
            words = tr("Convergence: {result} at each solve", result=data["title"])
        return [(words, path)]
    except Exception as exc:
        warn("report: the convergence plot left out: %s" % exc)
        return []


def _setup_picture(session, study, folder, size):
    """A picture of the study's loads and constraints (Fusion's report shows the setup): the
    bodies and sim-ui's glyphs, the results put aside for a moment."""
    from . import simulation_results_ui as results_ui

    glyphs = results_ui._glyph_module()
    if glyphs is None:
        return []
    display = session.display
    views = list(display.views) if display is not None else []
    before = None
    path = os.path.join(folder, "setup.png")
    try:
        before = glyphs.visible()
        if display is not None:
            display.detach()
        session._show_design()
        _show_study_glyphs(glyphs, study)
        QtWidgets.QApplication.processEvents()
        session.view.saveImage(path, size[0], size[1], "Current")
    except Exception as exc:
        warn("report: picture of the setup left out: %s" % exc)
    finally:
        try:
            session._hide_design()
            for view in views:
                display.attach(view)
            own = session.study
            if own is not None and own is not study:
                glyphs.refresh(own.Document, own, force=True)
            if before is not None:
                glyphs.set_visible(bool(before))
            session._glyphs()  # (as the results want them: Loads and Constraints)
            session._redraw()
        except Exception as exc:
            warn("report: %s" % exc)
    return [(tr("Loads and constraints"), path)] if os.path.isfile(path) else []


def _show_study_glyphs(glyphs, study):
    """sim-ui's glyphs of `study`, shown (drawn for it when it is not the active study; the
    active study itself is left as it is)."""
    try:
        glyphs.refresh(study.Document, study, force=True)
        glyphs.set_visible(True)
    except Exception as exc:
        warn("report: glyphs: %s" % exc)


def _pictures_of(session, study, folder, size, case=None):
    """Pictures of another study's results, or another load case's (the same camera and
    deformation scale): its results drawn in place of the session's for a moment."""
    from . import simulation_results_ui as results_ui
    from . import simulation_results_view as view_mod

    out = []
    own = session.display
    views = list(own.views) if own is not None else []
    other = None
    try:
        data = results_data.data(study, case=case)
        other = view_mod.ResultDisplay(data)
        if own is not None:
            own.detach()
        for view in views:
            other.attach(view)
        factor = core.deformation_factor(session.deformation, data.largest_movement(), data.diagonal)
        other.set_factor(factor)
        np = view_mod._np()
        kind = results_data.shown_kind(study, case)
        for key in pictured(kind):
            try:
                values = data.values(key)
                stats = data.stats(key)
                lo, hi, reverse = core.scale(key, stats.get("min"), stats.get("max"))
                other.set_texture(core.texture_rows())
                other.set_positions(results_ui._positions(np, values[other.nodes], lo, hi, reverse))
                QtWidgets.QApplication.processEvents()
                path = os.path.join(folder, "%s.png" % key)
                session.view.saveImage(path, size[0], size[1], "Current")
                if os.path.isfile(path):
                    _draw_legend(path, core.legend(key, stats, session.unit(key)))
                    out.append((_picture_title(study, case, key), path))
            except Exception as exc:
                warn("report: picture of %s left out: %s" % (core.result_name(key), exc))
    except Exception as exc:
        warn("report: pictures of %s left out: %s" % (study.Label, exc))
    finally:
        if other is not None:
            other.detach()
        for view in views:
            own.attach(view)
        session._redraw()
    return out


def _pictures(session, folder, size):
    """A picture of each result in pictured() (the camera as it is, the whole part: no slice or
    iso-surface meanwhile; the legend drawn in)."""
    out = []
    keep = session.result
    playing = session.anim["playing"]
    if playing:
        session.stop_animation()
    inside = (session.slice, session.iso_on)
    session.slice, session.iso_on = None, False
    try:
        for key in pictured(session.kind):
            try:
                session.set_result(key)
                QtWidgets.QApplication.processEvents()
                path = os.path.join(folder, "%s.png" % key)
                session.view.saveImage(path, size[0], size[1], "Current")
                if os.path.isfile(path):
                    _draw_legend(path, session.legend_info)
                    out.append((_picture_title(session.study, None, key), path))
            except Exception as exc:
                warn("report: picture of %s left out: %s" % (core.result_name(key), exc))
    finally:
        session.slice, session.iso_on = inside
        session.set_result(keep)
        if playing:
            session.play()
    return out


def _draw_legend(path, info):
    """Paint the legend (colour bar, values, the result's name) on a picture."""
    if not info:
        return
    image = QtGui.QImage(path)
    if image.isNull():
        return
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        height = min(260, image.height() - 60)
        left, top = 16, 40
        painter.fillRect(
            QtCore.QRectF(left - 8, top - 30, 170, height + 50), QtGui.QColor(43, 49, 59, 220)
        )
        painter.setPen(QtGui.QColor(245, 245, 245))
        title = info["title"] + (" (%s)" % info["unit"] if info.get("unit") else "")
        painter.drawText(QtCore.QPointF(left, top - 12), title)
        for i in range(height):
            t = 1.0 - (i + 0.5) / height
            if info.get("bands"):  # the safety factor target bands
                value = (i + 0.5) / height * (info.get("hi") or sim.SAFETY_CAP)
                value = (info.get("hi") or sim.SAFETY_CAP) - value
                lower, upper = info.get("targets") or core.DEFAULT_TARGETS
                colour = core.BAND_COLOURS[core.target_band(value, lower, upper)]
            else:
                if info.get("reverse"):
                    t = 1.0 - t
                colour = core.map_colour(t, info.get("banded"))
            painter.fillRect(QtCore.QRectF(left, top + i, 16, 1.2), QtGui.QColor.fromRgbF(*colour))
        for _value, text, pos in info.get("ticks", []):
            y = top + height - pos * height
            painter.drawText(QtCore.QPointF(left + 24, y + 4), text)
        painter.drawText(QtCore.QPointF(left, top + height + 16), tr("Min {value}", value=info["min_text"]))
    finally:
        painter.end()
    image.save(path)


# -- solving out-of-date results here (no Solve dialog of sim-ui) ----------------------------------
class _SolveHere:
    def __init__(self, session):
        self.session = session
        self.study = session.study
        self.job = simulation.Job(self.study)
        self.timer = QtCore.QTimer()
        self.timer.setInterval(150)
        self.timer.timeout.connect(self._poll)
        self.timer.start()
        self._say(tr("Solving: {stage}", stage=self.job.message))

    def _say(self, text):
        legend = self.session.legend
        try:
            if legend is not None:
                legend.warning.setText(text)
                legend.warning.setVisible(True)
                legend.solve_button.setEnabled(False)
        except RuntimeError:
            pass

    def _poll(self):
        try:
            state = self.job.poll()
            if state == "running":
                self._say(tr("Solving: {stage}", stage=self.job.message))
                return
            self.timer.stop()
            OPEN["solve"] = None
            legend = self.session.legend
            try:
                if legend is not None:
                    legend.warning.setText(core.OUT_OF_DATE)
                    legend.solve_button.setEnabled(True)
            except RuntimeError:
                pass
            if state == "done":
                from . import simulation_results_ui as ui

                ui.show(self.study)
                self.session.refresh_status()
                if self.session.active:
                    self.session.apply()
            else:
                from . import commands

                commands.tell(self.job.message)
        except Exception as exc:
            self.timer.stop()
            OPEN["solve"] = None
            warn("Solve: %s" % exc)


def solve_here(session):
    if OPEN.get("solve") is not None:
        return OPEN["solve"]
    OPEN["solve"] = _SolveHere(session)
    return OPEN["solve"]


def close_all(session=None):
    """Close the results' own windows (Results Details, Report, Reaction Force, Legend Min/Max,
    Solver Data, Save Animation, Convergence Plot): those of `session`, or all of them."""
    for key in ("details", "report", "reactions", "range", "solver", "animation", "convergence"):
        dialog = OPEN.get(key)
        if dialog is None:
            continue
        try:
            if session is not None and getattr(dialog, "session", None) is not session:
                continue
            dialog.close()
        except RuntimeError:
            pass
        OPEN[key] = None


def is_gui():
    return bool(App.GuiUp)
