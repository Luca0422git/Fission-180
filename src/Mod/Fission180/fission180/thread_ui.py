# SPDX-License-Identifier: LGPL-2.1-or-later
"""Thread command with Fusion's dialog.

Click cylindrical faces (only they light up): the side of a shaft gets an outside thread, the
wall of a hole an inside one, and the size is taken from the diameter. Fields as in Fusion:
Faces, Modeled, Full Length (else Thread Length and Offset, from the end nearer to where you
clicked; the blue arrow drags the length), Thread Type (ISO Metric profile / ANSI Unified
Screw Threads), Size, Designation, Class, Direction. One undo step; double-click the thread in
the timeline to edit it.

A cosmetic thread (Modeled off) leaves the part as it is and is drawn as a dashed helix on
the face (CosmeticThreads below); so are tapped holes that are not modeled.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, preview, ui_icon_path, warn
from . import design_units
from . import hole_common as common
from . import thread
from . import thread_core as core
from . import thread_tables as tables
from .compat import QtCore, QtWidgets
from .taskui import ArrowDragger, DistanceField, Panel, ValueBoxes, connect_box
from .i18n import known_text, tfmt, tjoin, tr

DIRECTION_LABELS = [(tr("Right hand"), "right"), (tr("Left hand"), "left")]
MIN_LENGTH = 0.1  # mm: the length arrow stops here

PLAIN = (
    (
        "multiple solids",  # no-tr
        tr("This thread would cut the part into pieces. Make it shorter."),
    ),
    (
        "could not be built",  # no-tr
        tr("This thread cannot be modeled here. Untick Modeled."),
    ),
)


def plain(text):
    for needle, said in PLAIN:
        if needle.lower() in (text or "").lower():
            return said
    return text


class ViewProviderThread:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ui_icon_path("thread")

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        edit(vobj.Object)
        return True

    def unsetEdit(self, vobj, mode=0):
        return None

    def doubleClicked(self, vobj):
        edit(vobj.Object)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _base_face(base, body, point, picked=()):
    """'FaceN' of `base` under a clicked point (global), or None. A point clicked on the
    thread being made (its grooves lie under the face they were cut into, or over a hole's
    wall that was filled in) is on the picked face (`picked`: names) whose cylinder it is
    within the thread's depth of: clicking the thread again drops that face, from any
    view."""
    from . import hole

    local = hole.to_local(body, point)
    name = hole.base_face_at(base, local)
    if name is not None:
        return name
    best = None
    for face_name in picked:
        try:
            c = thread.cylinder_of(base.Shape, face_name)
        except Exception:
            continue
        along = (local - c.base).dot(c.axis)
        if along < c.z0 - 1e-3 or along > c.z1 + 1e-3:
            continue
        foot = c.base + c.axis * along
        gap = abs((local - foot).Length - c.radius)
        if gap <= max(1.0, 0.25 * c.radius) and (best is None or gap < best[0]):
            best = (gap, face_name)
    return best[1] if best else None


CUSTOM_FIELDS = {
    "pitch": (tr("Pitch"), "mm", tr("How far one turn climbs")),
    "groove_depth": (tr("Groove Depth"), "mm", tr("How deep the thread is cut; 0: as a metric thread of this pitch")),
    "groove_angle": (tr("Groove Angle"), "deg", tr("The angle between the two flanks; 0: 60 degrees, as metric threads have")),
    "groove_root": (tr("Groove Root"), "mm", tr("How wide the flat bottom of the groove is; 0: as a metric thread")),
}


def design_standard(doc):
    """The thread standard a new thread starts with: Unified in a design in inches or feet,
    ISO metric otherwise (Fusion follows the design's units; the book's Fire Piston and
    Pizza Cutter are inch designs)."""
    from . import design_units

    return "ansi" if design_units.design_is_inch(doc) else "iso"


class ThreadPanel(Panel):
    title = tr("Thread")
    icon = "thread"
    last = None
    # Fusion starts with the settings of the last thread. The thread type is remembered
    # for each kind of units apart ("iso" / "ansi" units -> the standard last used in a
    # design of those units): the Unified thread of an inch design is not the start of the
    # next thread in a millimetre design (the book's Hot End after its Fire Piston).
    remembered = {}
    remembered_standard = {}

    def __init__(self, doc, feature=None, selection=None):
        super().__init__(doc, tr("Thread") if feature is None else tr("Edit Thread"))
        ThreadPanel.last = self
        self.escape = preview.EscapeCancels(self)
        # Ctrl+Z cancels the thread being made, Ctrl+S/N/O finish it first, closing the design
        # drops the dialog; Enter over the 3D view is OK (the same rules as every dialog).
        self.undo_guard = preview.UndoCancels(self)
        self.enter = preview.EnterFinishes(self)
        self.formula_error = ""
        self.target = feature
        self.editing = feature is not None
        self.body = thread.owner_body(feature) if feature is not None else commands.find_body()
        self.base = feature.BaseFeature if feature is not None else self._tip()
        self.options = dict(thread.DEFAULTS)
        self.faces = []  # "FaceN" of self.source
        self.source = self.base
        if feature is not None:
            # The step clicked in the timeline stays selected as a whole object, and FreeCAD
            # then took the first click on it as a click on something already selected.
            try:
                Gui.Selection.clearSelection()
            except Exception:
                pass
            try:
                self.options.update(thread.read(feature))
                if feature.Faces:
                    self.source = feature.Faces[0]
                    self.faces = list(feature.Faces[1])
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
        else:
            self.options = design_units.start_values(
                thread.DEFAULTS, ("length", "offset"), doc, ThreadPanel.remembered
            )
            units = design_standard(doc)
            self.options["standard"] = ThreadPanel.remembered_standard.get(units, units)
            self.options.update({"size": "", "designation": "", "thread_class": ""})
        self.options["expressions"] = dict(self.options.get("expressions") or {})
        self.error = ""
        self.dirty = False
        self._quiet = False
        self.active = "faces"
        self.draggers = {}
        self.dragger = None
        self.value_boxes = ValueBoxes(self, default="length")  # the box next to the arrow
        self.observer = None
        self.gate = None
        self._build_form()
        self._show_options()
        self.show_formulas()
        self._watch()
        self.activate("faces")
        if feature is not None:
            self._refresh()
            self._make_draggers()
        else:
            self._start(selection)

    # -- form -----------------------------------------------------------------------------
    def _build_form(self):
        form = self.layout
        self.what = QtWidgets.QLabel(
            tr("Click the side of a shaft or the wall of a hole. Click it again to drop it.")
        )
        self.what.setWordWrap(True)
        form.addRow(self.what)
        self.fields = {"faces": common.SelectionField(self, "faces", tr("Select a cylindrical face"))}
        form.addRow(tr("Faces"), self.fields["faces"].widget)
        self.info = QtWidgets.QLabel("")
        form.addRow(self.info)
        self.modeled = QtWidgets.QCheckBox(tr("Modeled"))
        self.modeled.setToolTip(tr("Cut the real thread; off: the thread is recorded and drawn only"))
        form.addRow("", self.modeled)
        self.full_length = QtWidgets.QCheckBox(tr("Full Length"))
        form.addRow("", self.full_length)
        self.length = DistanceField(self.options["length"], on_change=self._length_typed)
        self.length_label = QtWidgets.QLabel(tr("Thread Length"))
        form.addRow(self.length_label, self.length.widget)
        self.offset = DistanceField(self.options["offset"], on_change=self._typed)
        self.offset_label = QtWidgets.QLabel(tr("Offset"))
        form.addRow(self.offset_label, self.offset.widget)
        kinds = tables.THREAD_STANDARDS + (tables.CUSTOM_STANDARD,)
        self.standard = common.combo([(label, key) for key, label in kinds])
        form.addRow(tr("Thread Type"), self.standard)
        self.size = QtWidgets.QComboBox()
        form.addRow(tr("Size", about="of a standard part or a thread: M3, M4"), self.size)
        self.designation = QtWidgets.QComboBox()
        form.addRow(tr("Designation"), self.designation)
        self.thread_class = QtWidgets.QComboBox()
        form.addRow(tr("Class", about="tolerance class, like H7"), self.thread_class)
        # a thread of no standard: its pitch, and a groove that is not the metric one (0: the metric one)
        self.custom, self.custom_labels = {}, {}
        for key, (label, unit, tip) in CUSTOM_FIELDS.items():
            field = self.custom[key] = DistanceField(self.options[key], unit=unit, on_change=self._typed)
            field.widget.setToolTip(tip)
            self.custom_labels[key] = QtWidgets.QLabel(label)
            form.addRow(self.custom_labels[key], field.widget)
        self.direction = common.combo(DIRECTION_LABELS, self.options["direction"])
        form.addRow(tr("Direction"), self.direction)
        self.formulas = QtWidgets.QLabel("")  # values that follow a parameter
        self.formulas.setWordWrap(True)
        self.formulas.setStyleSheet("color: #b8c7d9;")
        form.addRow(self.formulas)
        self.finish_layout()
        # Fusion takes a parameter or a formula in every value field.
        self.formula_inputs = [
            preview.FormulaInput(self, "length", self.length),
            preview.FormulaInput(self, "offset", self.offset),
        ]
        self.formula_inputs += [preview.FormulaInput(self, key, field) for key, field in self.custom.items()]
        for key, field in [("length", self.length), ("offset", self.offset)] + list(self.custom.items()):
            edit = field.widget.findChild(QtWidgets.QLineEdit)
            if edit is not None:
                edit.textEdited.connect(lambda text, key=key: self._text_edited(key, text))
        # After FormulaInput and the field's own settling (connected first, run first).
        connect_box(
            self.length.widget, "editingFinished", "editingFinished()", self._length_settled
        )
        self.modeled.toggled.connect(self._typed)
        self.full_length.toggled.connect(self._full_toggled)
        self.standard.currentIndexChanged.connect(self._standard_changed)
        self.size.currentIndexChanged.connect(self._size_changed)
        for box in (self.designation, self.thread_class, self.direction):
            box.currentIndexChanged.connect(self._typed)

    def _internal(self):
        c = self._first_cylinder()
        return bool(c.internal) if c is not None else False

    def _first_cylinder(self):
        if self.source is None or not self.faces:
            return None
        try:
            return thread.cylinder_of(self.source.Shape, self.faces[0])
        except Exception:
            return None

    def _show_options(self):
        o = self.options
        self._quiet = True
        try:
            common.set_combo(self.standard, o["standard"])
            self._fill_sizes(o["standard"], o.get("size", ""), o.get("designation", ""))
            common.set_combo(self.direction, o["direction"])
            self.modeled.setChecked(bool(o["modeled"]))
            self.full_length.setChecked(bool(o["full_length"]))
            self.length.set_value(o["length"])
            self.offset.set_value(o["offset"])
            for key, field in self.custom.items():
                field.set_value(o[key])
        finally:
            self._quiet = False
        self._update_visibility()

    def _fill_sizes(self, standard, size, designation):
        d = tables.find(standard, designation) if designation else None
        if d is not None:
            size = d.size
        sizes = tables.sizes(standard)
        if size not in sizes:
            size = "6" if standard == "iso" else "1/4"
            if size not in sizes and sizes:
                size = sizes[0]
        common.fill_combo(self.size, [(s, s) for s in sizes], size)
        found = tables.designations(standard, self.size.currentData())
        common.fill_combo(self.designation, [(x.label, x.label) for x in found], designation)
        self._fill_classes()

    def _fill_classes(self):
        standard = self.standard.currentData()
        internal = self._internal()
        wanted = thread.thread_class(
            {"standard": standard, "thread_class": self.options.get("thread_class", "")},
            internal,
        )
        common.fill_combo(
            self.thread_class, [(c, c) for c in tables.classes(standard, internal)], wanted
        )

    def _update_visibility(self):
        partial = not self.full_length.isChecked()
        for widget in (self.length.widget, self.length_label, self.offset.widget):
            widget.setVisible(partial)
        self.offset_label.setVisible(partial)
        custom = self.standard.currentData() == tables.CUSTOM
        for key, field in self.custom.items():
            field.widget.setVisible(custom)
            self.custom_labels[key].setVisible(custom)
        for box in (self.size, self.designation, self.thread_class):
            box.setVisible(not custom)
            label = self.layout.labelForField(box)
            if label is not None:
                label.setVisible(not custom)

    def _collect(self):
        o = self.options
        o["standard"] = self.standard.currentData()
        o["size"] = self.size.currentData() or ""
        o["designation"] = self.designation.currentData() or ""
        o["thread_class"] = self.thread_class.currentData() or ""
        o["direction"] = self.direction.currentData()
        o["modeled"] = self.modeled.isChecked()
        o["full_length"] = self.full_length.isChecked()
        o["length"] = self.length.value()
        o["offset"] = self.offset.value()
        for key, field in self.custom.items():
            o[key] = field.value()

    # -- what can be picked -------------------------------------------------------------------
    def allow(self, obj, name):
        if not name.startswith("Face"):
            return False
        try:
            if obj.isDerivedFrom("Sketcher::SketchObject") or not obj.Shape.Solids:
                return False
            if self.target is not None and self.faces and (obj is self.target or obj is self.body):
                # the thread being made (the click names it, or its body): a click on its
                # grooves is a click on the face they were cut into ("click it again to
                # drop it", from any view)
                return True
            return thread.is_cylinder(obj.Shape.getElement(name))
        except Exception:
            return False

    def activate(self, name):
        self.active = name
        for key, field in self.fields.items():
            field.set_active(key == name)

    def clear_field(self, name):
        self.faces = []
        self._faces_changed()
        self.activate(name)

    # -- starting ---------------------------------------------------------------------------
    def _tip(self):
        body = self.body
        tip = body.Tip if body is not None else None
        if tip is None or tip.Shape.isNull() or not tip.Shape.Solids:
            return None
        return tip

    def _start(self, selection=None):
        found = list(selection) if selection is not None else common.picks(self.doc)
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        faces = [(o, s, p) for o, s, p in found if s.startswith("Face") and self.allow(o, s)]
        if self.base is None and faces:
            owner = thread.owner_body(faces[0][0])
            if owner is not None:
                self._use_body(owner)
        if self.base is None:
            if not common.has_solid(self.doc):
                self.message.setText(commands.solid_words(tr("⚠ Make a solid first: Create Sketch, then Extrude.")))
            # else: the active body is empty, a face of another body can still be clicked
            self._refresh()
            return
        for obj, short, point in faces:
            self._face_clicked(obj, short, point)
        self._refresh()
        if self.target is not None:
            self._timer.stop()
            self._recompute()

    def _use_body(self, body):
        self.body = body
        self.base = self._tip()
        self.source = self.base
        try:
            Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
        except Exception:
            pass

    def _watch(self):
        panel = self

        class Observer:
            def addSelection(self, doc, obj, sub, pnt):
                QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)
        self.gate = common.install_gate(self)

    def _unwatch(self):
        if self.observer is not None:
            Gui.Selection.removeObserver(self.observer)
            self.observer = None
        common.remove_gate(self.gate)
        self.gate = None

    # -- clicks -----------------------------------------------------------------------------
    def _selection_changed(self):
        if self._closed:
            return
        try:
            found = common.picks(self.doc)
            if not found:
                return
            Gui.Selection.clearSelection()
            for obj, short, point in found:
                if short.startswith("Face"):
                    self._face_clicked(obj, short, point)
            self._refresh()
        except Exception as exc:
            warn("thread pick: %s" % exc)

    def _face_clicked(self, obj, short, point):
        face = common.global_shape(obj, short)
        on_preview = obj is self.target and obj is not self.source and bool(self.faces)
        if face is None or not (thread.is_cylinder(face) or on_preview):
            self.message.setText(tr("Pick a cylindrical face: the side of a shaft or a hole's wall."))
            return
        owner = thread.owner_body(obj)
        if owner is None:
            return
        if owner is not self.body:
            if self.editing:
                self.message.setText(
                    tr("Pick a face of {body}, the body this thread is on.", body=self.body.Label)
                    if self.body is not None
                    else tr("Pick a face of its body, the body this thread is on.")
                )
                return
            if self.target is not None:
                self._drop_target()
            self.faces = []
            self._use_body(owner)
            if self.base is None:
                return
        if point is not None:
            # FreeCAD gives (0, 0, 0) as the picked point of some clicks (a face of the
            # body's shown step, picked through the body): a point that is not on the
            # clicked face is no picked point
            try:
                import Part

                if face.distToShape(Part.Vertex(App.Vector(point)))[0] > 1.0:
                    point = None
            except Exception:
                point = None
        if point is None:
            u0, u1, v0, v1 = face.ParameterRange
            point = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        # A face of the part as it is before this thread is taken as it is; one clicked on the
        # preview is looked up on the part before it.
        name = (
            short if obj is self.source else _base_face(self.source, self.body, point, self.faces)
        )
        if name is None:
            self.message.setText(tr("That face is made by this thread. Pick a face of the part."))
            return
        if name in self.faces:
            self.faces = [f for f in self.faces if f != name]
        else:
            first = not self.faces
            self.faces = self.faces + [name]
            if first:
                self._first_face(name, point)
        self._faces_changed()

    def _first_face(self, name, point):
        """Fusion takes the size from the first face, and starts the thread at the end of the
        face nearer to where it was clicked."""
        from . import hole

        try:
            c = thread.cylinder_of(self.source.Shape, name)
        except thread.ThreadError as exc:
            self.message.setText("⚠ " + str(exc))
            return
        local = hole.to_local(self.body, point)
        z = (local - c.base).dot(c.axis)
        self.options["from_end"] = (z - c.z0) > (c.z1 - z)
        d = thread.size_for(c, self.standard.currentData())
        if d is not None:
            self.options["thread_class"] = ""
            self._quiet = True
            try:
                self._fill_sizes(d.standard, d.size, d.label)
            finally:
                self._quiet = False
        room = c.length - max(self.offset.value(), 0.0)
        if not self.editing and not (1e-9 < self.length.value() <= room + 1e-9):
            # No length yet, or one longer than this face (typed before it was picked): the
            # thread runs to the face's end, and the field says so.
            self._quiet = True
            self.length.set_value(round(max(room, MIN_LENGTH), 3))
            self._quiet = False

    def _faces_changed(self):
        if not self.faces:
            if self.target is not None and not self.editing:
                self._drop_target()
            self._refresh()
            if self.editing:
                self.error = tr("Pick at least one cylindrical face.")
                self.message.setText("⚠ " + self.error)
            return
        self.message.setText("")
        self.error = ""
        try:
            cylinders = [thread.cylinder_of(self.source.Shape, f) for f in self.faces]
            thread.check_faces(cylinders)
        except thread.ThreadError as exc:
            self.faces = self.faces[:-1]
            self.message.setText("⚠ " + str(exc))
            self._refresh()
            return
        self._refresh()
        self._changed()

    def _drop_target(self):
        if self.target is None or self.editing:
            return
        target, self.target = self.target, None
        self._remove_draggers()
        try:
            thread.remove(target)
        except Exception as exc:
            warn("thread: could not remove the preview: %s" % exc)
        self.schedule()

    def _refresh(self):
        count = len(self.faces)
        self.fields["faces"].set_text(tr("{count} selected", count=count) if count else "")
        c = self._first_cylinder()
        if c is None:
            self.info.setText("")
        else:
            from . import design_units

            # in the design's units, like every value Fusion shows (it read "25.4 mm" in
            # the book's inch designs)
            diameter = design_units.length_text(c.diameter, self.doc)
            length = design_units.length_text(c.length, self.doc)
            self.info.setText(
                tr("Inside thread, ⌀ {diameter}, {length} long", diameter=diameter, length=length)
                if c.internal
                else tr("Outside thread, ⌀ {diameter}, {length} long", diameter=diameter, length=length)
            )
        if self.base is None and self.target is None and not common.has_solid(self.doc):
            self.what.setText(tr("Make a solid first (Create Sketch, then Extrude)."))
        self._update_visibility()

    # -- changes ----------------------------------------------------------------------------
    def _typed(self, *_):
        if not self._quiet:
            self._changed()

    def _full_toggled(self, *_):
        if self._quiet:
            return
        self._update_visibility()
        self._changed()

    def _length_typed(self, value):
        if self._quiet:
            return
        room = self._room()
        arrow = self.draggers.get("length")
        if arrow is not None:
            arrow.set_distance(min(value, room) if room is not None else value)
        self._changed()

    def _length_settled(self):
        """The length field was left: a length longer than the face becomes the face's length
        (the thread runs to its end), so the field shows what is made."""
        try:
            if self._closed or "length" in self.options.get("expressions", {}):
                return
            room = self._room()
            if room is None or self.length.value() <= room + 1e-9:
                return
            self._quiet = True
            try:
                self.length.set_value(round(room, 6))
            finally:
                self._quiet = False
            self._changed()
        except RuntimeError:
            pass  # the dialog is gone
        except Exception as exc:
            warn("thread length: %s" % exc)

    def _standard_changed(self, *_):
        if self._quiet:
            return
        standard = self.standard.currentData()
        c = self._first_cylinder()
        d = thread.size_for(c, standard) if c is not None else None
        self._quiet = True
        try:
            if standard == tables.CUSTOM and not self.custom["pitch"].value():
                near = thread.size_for(c, "iso") if c is not None else None
                self.custom["pitch"].set_value(near.pitch if near is not None else 1.0)
            self.options["thread_class"] = ""
            self._fill_sizes(standard, d.size if d else "", d.label if d else "")
        finally:
            self._quiet = False
        self._update_visibility()
        self._changed()

    def _size_changed(self, *_):
        if self._quiet:
            return
        found = tables.designations(self.standard.currentData(), self.size.currentData())
        common.fill_combo(self.designation, [(d.label, d.label) for d in found], None)
        self._changed()

    def _changed(self):
        self._collect()
        self.dirty = True
        self.schedule()

    # -- formulas (preview.FormulaInput calls the three below) ----------------------------------
    def formula_typed(self, key, text, value):
        self.formula_error = ""
        self.options.setdefault("expressions", {})[key] = text
        if key == "length":
            self._length_typed(value)
        else:
            self._typed()
        self.show_formulas()

    def formula_cleared(self, key):
        self.drop_formula(key)

    def formula_failed(self, key, text):
        self.formula_error = text
        self.message.setText("⚠ " + text)

    def drop_formula(self, key):
        self.formula_error = ""
        if self.options.setdefault("expressions", {}).pop(key, None) is not None:
            self.show_formulas()
            self._changed()

    def _text_edited(self, key, text):
        """A plain number typed over a formula (or a typo) wins at once."""
        try:
            from . import parameters

            if self._closed or not text.strip() or not parameters.is_plain_number(text):
                return
            self.drop_formula(key)
        except Exception as exc:
            warn("thread value: %s" % exc)

    def show_formulas(self):
        names = {"length": tr("Thread Length"), "offset": tr("Offset")}
        names.update({key: row[0] for key, row in CUSTOM_FIELDS.items()})
        rows = [
            tfmt("{field} = {formula}", field=names.get(key, key), formula=text)
            for key, text in sorted((self.options.get("expressions") or {}).items())
            if text
        ]
        try:
            self.formulas.setText(tjoin("\n", rows))
            self.formulas.setVisible(bool(rows))
        except RuntimeError:
            pass

    def _recompute(self):
        if self._closed:
            return
        if self.doc.Recomputing:
            # A long recompute lets Qt run timers meanwhile: never start a second one.
            self._timer.start()
            return
        try:
            if self.dirty:
                self.dirty = False
                self._apply()
            preview.recompute(self.doc)
            if self._closed:
                return  # finished or cancelled while the (slow) recompute ran
            self.show_status()
            self._make_draggers()
        except Exception as exc:
            if not self._closed:
                try:
                    self.message.setText("⚠ " + str(exc))
                except RuntimeError:
                    pass  # the dialog's widgets are gone

    def _busy(self):
        """True while FreeCAD recomputes (a modeled thread takes a moment). OK, Cancel and
        another command's key wait for it: finishing the dialog in the middle of a recompute
        removed the preview under FreeCAD's feet."""
        try:
            return bool(self.doc.Recomputing)
        except Exception:
            return False

    def _apply(self):
        if not self.faces:
            return
        self._collect()
        try:
            if self.target is None:
                self.target = thread.make(self.body, self.source, self.faces, self.options)
            else:
                thread.apply(self.target, (self.source, self.faces), self.options)
            self.error = ""
        except thread.ThreadError as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("This thread cannot be built: {error}", error=str(exc))

    def feature(self):
        return self.target

    def problem(self):
        if self.formula_error:
            return self.formula_error
        if self.error:
            return self.error
        return plain(preview.failure(self.target))

    def show_status(self):
        text = self.problem() or known_text(getattr(self.target, "Fission180Warning", ""))
        self.message.setText("⚠ " + text if text else "")

    # -- the length arrow -------------------------------------------------------------------
    def _remove_draggers(self):
        for handle in self.draggers.values():
            try:
                handle.remove()
            except Exception:
                pass
        self.draggers = {}
        self.dragger = None

    def _make_draggers(self):
        if self._closed or any(common.is_dragging(h) for h in self.draggers.values()):
            return
        self._remove_draggers()
        if self.target is None or self.full_length.isChecked() or not self.faces:
            return
        if preview.failure(self.target):
            return
        try:
            c = self._first_cylinder()
            if c is None:
                return
            place = self.body.getGlobalPlacement()
            axis = place.Rotation.multVec(c.axis)
            from_end = bool(self.options.get("from_end"))
            start_z = (c.z1 - self.offset.value()) if from_end else (c.z0 + self.offset.value())
            along = axis * (-1.0 if from_end else 1.0)
            start = place.multVec(c.at(start_z))
            look = App.Vector(Gui.ActiveDocument.ActiveView.getViewDirection())
            radial = (look - axis * look.dot(axis)) * -1.0
            if radial.Length < 1e-9:
                radial = axis.cross(App.Vector(1, 0, 0))
                if radial.Length < 1e-9:
                    radial = axis.cross(App.Vector(0, 1, 0))
            radial.normalize()
            size = max(2.0, min(c.length * 0.25, 15.0))
            reach = c.radius + size * 0.3 if not c.internal else 0.0
            self.length_origin = start + radial * reach
            self.length_direction = along
            arrow = ArrowDragger(
                self.length_origin,
                along,
                self.length.value(),
                size,
                on_drag=self._length_dragged,
                on_release=self._length_released,
            )
            common.on_top(arrow.root)
            self.dragger = self.draggers["length"] = arrow
            self.value_boxes.attach(
                arrow, "length", lambda: self.length.widget.text(), self._box_typed
            )
        except Exception as exc:
            warn("thread handle unavailable: %s" % exc)

    def _box_typed(self, text):
        """A length typed in the box next to the arrow: as if typed in the Length field."""
        if self._closed:
            return
        for formula in self.formula_inputs:
            if formula.key == "length":
                formula.take(text)
                return

    def _room(self):
        """How long the thread can be: the face's length less the offset (None if unknown)."""
        c = self._first_cylinder()
        if c is None:
            return None
        return max(c.length - max(self.offset.value(), 0.0), MIN_LENGTH)

    def _length_dragged(self, value):
        # The arrow stops at the end of the face (the thread cannot run past it) and at a
        # tenth of a millimetre (dragged back past where the thread starts).
        length = max(design_units.dragged(value, self.doc), MIN_LENGTH)
        room = self._room()
        if room is not None:
            length = min(length, round(room, 6))
        self._quiet = True
        try:
            self.length.set_value(length)
        finally:
            self._quiet = False
        if self.options.get("expressions", {}).pop("length", None) is not None:
            self.show_formulas()  # dragged: the length no longer follows its formula
        self._changed()

    def _length_released(self, value):
        self._length_dragged(value)
        arrow = self.draggers.get("length")
        if arrow is not None:
            arrow.set_distance(self.length.value())  # the arrow sits where the thread ends

    # -- OK / Cancel ------------------------------------------------------------------------
    def finish(self):
        """Another command is starting: keep the thread if it is good, else drop it. Not in
        the middle of a recompute (the other command then says to finish this one first)."""
        if self._busy():
            return
        super().finish()

    def accept(self):
        if self._closed:
            return True
        if self._busy():
            self.message.setText(tr("⚠ Still working out the preview; press OK again in a moment."))
            return False
        if self.target is None:
            self.message.setText(tr("⚠ Click a cylindrical face to thread first."))
            return False
        if self.formula_error:  # Enter right after a typo: Fusion keeps the dialog open
            self.message.setText("⚠ " + self.formula_error)
            return False
        self._timer.stop()
        if self.dirty:
            self.dirty = False
            self._apply()
        if self.error:
            self.message.setText("⚠ " + self.error)
            return False
        preview.recompute(self.doc)
        text = self.problem()
        if text:
            self.message.setText("⚠ " + text)
            return False
        self._collect()
        ThreadPanel.remembered = {
            k: self.options[k] for k in ("modeled", "direction", "full_length")
        }
        ThreadPanel.remembered_standard[design_standard(self.doc)] = self.options["standard"]
        self.cleanup()
        # Also closes the step's name when nothing changed (the Redo list survives).
        preview.end_transaction(self.doc)
        self._close()
        log("%s done" % self.title)
        CosmeticThreads.schedule()
        return True

    def reject(self):
        if self._closed:
            return True
        if self._busy():
            QtCore.QTimer.singleShot(200, self.reject)  # once the recompute is over
            return False
        self._timer.stop()
        body = self.body
        self.cleanup()
        preview.end_transaction(self.doc, abort=True)
        preview.recompute_changed(self.doc)
        thread.show_tip(body)
        self._close()
        CosmeticThreads.schedule()
        return True

    def cleanup(self):
        self._unwatch()
        self.escape.remove()
        self.undo_guard.remove()
        self.enter.remove()
        self._remove_draggers()
        self.value_boxes.discard()
        super().cleanup()


class ThreadCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Thread"),
            "ToolTip": tr("Thread a shaft or a hole: pick its cylindrical face; ISO metric or "
            "Unified sizes, cosmetic or modeled"),
            "Pixmap": ui_icon_path("thread"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            CosmeticThreads.install()
            found = common.picks(App.ActiveDocument)  # a face picked before the command
            if not commands.finish_open_dialog():
                return
            Gui.Control.showDialog(ThreadPanel(App.ActiveDocument, selection=found))
            log("thread started")
        except Exception as exc:
            warn("Thread failed to start: %s" % exc)


def edit(feature):
    """Open the Thread dialog on an existing thread (timeline double-click)."""
    try:
        CosmeticThreads.install()
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        Gui.Control.showDialog(ThreadPanel(feature.Document, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


# -- cosmetic threads ---------------------------------------------------------------------------
COLOR = (0.18, 0.18, 0.22)
PATTERN = 0xF0F0  # dashed


def _active_features(body):
    """Features of the body up to its history marker (rolled-back ones are not shown)."""
    group = list(body.Group)
    tip = body.Tip
    if tip is None or tip not in group:
        return []
    return group[: group.index(tip) + 1]


def _suppressed(obj):
    try:
        from . import timeline_ops

        return timeline_ops.is_suppressed(obj)
    except Exception:
        return bool(getattr(obj, "Suppressed", False))


# (wave 7, library-2) Any other step may say its own cosmetic threads in this hidden
# property: a JSON list like thread.computed's "threads" (base, axis, radius, z0, z1,
# internal, in the step's coordinates), each with its "pitch" and "left". INSERT > Hardware's
# parts do (hardware.cosmetic_threads): a screw's thread is drawn like a Thread step's.
OWN_SPOTS = "Fission180CosmeticThreads"


def _own_spots(place, obj):
    import json

    found = []
    try:
        rows = json.loads(getattr(obj, OWN_SPOTS, "") or "[]")
    except Exception:
        return found
    for t in rows:
        try:
            frame = App.Placement(
                App.Vector(*t["base"]), App.Rotation(App.Vector(0, 0, 1), App.Vector(*t["axis"]))
            )
            radius = float(t["radius"])
            lift = max(0.01, radius * 0.004)
            r = radius - lift if t.get("internal") else radius + lift
            found.append(
                (
                    place.multiply(frame),
                    r,
                    float(t.get("pitch", 1.0)),
                    float(t["z0"]),
                    float(t["z1"]),
                    bool(t.get("left", False)),
                    [],
                )
            )
        except Exception:
            continue
    return found


def cosmetic_spots(doc):
    """Every cosmetic thread to draw in a document: [(placement, radius, pitch, z0, z1, left,
    circles)] with the placement taking the thread's frame (z = axis) to global coordinates
    and `circles` extra dashed circles [(radius, z)]."""
    from . import hole

    found = []
    for body in doc.findObjects("PartDesign::Body"):
        try:
            if body.ViewObject is None or not body.ViewObject.Visibility:
                continue
        except Exception:
            continue
        place = body.getGlobalPlacement()
        for obj in _active_features(body):
            drawn = thread.is_thread(obj) and not obj.Modeled
            if not (drawn or hole.is_hole(obj) or getattr(obj, OWN_SPOTS, "")):
                continue  # (first: whether a step failed is dear to ask of every step)
            if _suppressed(obj) or preview.failure(obj):
                continue
            if drawn:
                record = thread.computed(obj)
                for t in record.get("threads", []):
                    axis = App.Vector(*t["axis"])
                    frame = App.Placement(
                        App.Vector(*t["base"]), App.Rotation(App.Vector(0, 0, 1), axis)
                    )
                    radius = t["radius"]
                    lift = max(0.01, radius * 0.004)
                    r = radius - lift if t["internal"] else radius + lift
                    found.append(
                        (
                            place.multiply(frame),
                            r,
                            record.get("pitch", 1.0),
                            t["z0"],
                            t["z1"],
                            record.get("left", False),
                            [],
                        )
                    )
            elif hole.is_hole(obj):
                for t in hole.cosmetic_threads(obj):
                    frame = App.Placement(
                        t["start"], App.Rotation(App.Vector(0, 0, 1), t["direction"])
                    )
                    lift = max(0.01, t["radius"] * 0.004)
                    found.append(
                        (
                            frame,
                            t["radius"] - lift,
                            t["pitch"],
                            0.0,
                            t["length"],
                            t["left"],
                            [(t["major"], -lift)],  # the major diameter at the hole's mouth
                        )
                    )
            elif getattr(obj, OWN_SPOTS, ""):  # (library-2) a step that says its own
                found += _own_spots(place, obj)
    return found


class _CosmeticThreads:
    """Draws every cosmetic thread as a dashed helix (and a tapped hole's major diameter as a
    dashed circle at its mouth). The drawing is Fission 180's own Coin nodes, rebuilt shortly
    after any recompute, undo/redo or visibility change; nothing in the document changes."""

    def __init__(self):
        self.nodes = {}  # document name -> our SoSeparator
        self.counts = {}  # document name -> threads drawn
        self.installed = False
        self._timer = None

    def install(self):
        if self.installed:
            return
        try:
            self._watch = _AppWatch()
            App.addDocumentObserver(self._watch)
            self.installed = True
        except Exception as exc:
            log("cosmetic threads unavailable: %s" % exc)

    def schedule(self):
        try:
            if not App.GuiUp:
                return  # (nothing is drawn; a timer that never fires crashed PySide at the program's end)
            if self._timer is None:
                self._timer = QtCore.QTimer()
                self._timer.setSingleShot(True)
                self._timer.setInterval(80)
                self._timer.timeout.connect(self.refresh_all)
            self._timer.start()
        except Exception:
            pass

    def forget(self, name):
        self.nodes.pop(name, None)  # the document's views are gone with it
        self.counts.pop(name, None)

    def count(self, doc_name=None):
        """How many threads are drawn (tests)."""
        return sum(n for name, n in self.counts.items() if doc_name in (None, name))

    def refresh_all(self):
        from . import doc_epoch

        if doc_epoch.held(self.schedule):
            return
        try:
            names = set(App.listDocuments())
            if any(App.getDocument(name).Recomputing for name in names):
                self.schedule()  # (once for all: the other designs were looked through each time meanwhile)
                return
            for name in list(self.nodes):
                if name not in names:
                    self.forget(name)
            for name in names:
                self.refresh(App.getDocument(name))
        except Exception as exc:
            log("cosmetic threads: %s" % exc)

    def _views(self, doc):
        gdoc = Gui.getDocument(doc.Name)
        if gdoc is None:
            return []
        try:
            return list(gdoc.mdiViewsOfType("Gui::View3DInventor"))
        except Exception:
            view = getattr(gdoc, "ActiveView", None)
            return [view] if view is not None else []

    def refresh(self, doc):
        if doc.Recomputing:
            self.schedule()
            return
        views = self._views(doc)
        old = self.nodes.pop(doc.Name, None)
        self.counts.pop(doc.Name, None)
        if old is not None:
            for view in views:
                try:
                    root = view.getSceneGraph()
                    if root.findChild(old) >= 0:
                        root.removeChild(old)
                except Exception:
                    pass
        spots = cosmetic_spots(doc)
        if not spots or not views:
            return
        node = _build(spots)
        for view in views:
            try:
                view.getSceneGraph().addChild(node)
            except Exception:
                pass
        self.nodes[doc.Name] = node
        self.counts[doc.Name] = len(spots)


def _build(spots):
    from pivy import coin

    root = coin.SoSeparator()
    pick = coin.SoPickStyle()
    pick.style = coin.SoPickStyle.UNPICKABLE  # clicks go to the part, not to the drawing
    root.addChild(pick)
    style = coin.SoDrawStyle()
    style.lineWidth = 1.5
    style.linePattern = PATTERN
    root.addChild(style)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*COLOR)
    material.emissiveColor.setValue(*COLOR)
    root.addChild(material)
    light = coin.SoLightModel()
    light.model = coin.SoLightModel.BASE_COLOR
    root.addChild(light)
    for placement, radius, pitch, z0, z1, left, circles in spots:
        sep = coin.SoSeparator()
        transform = coin.SoTransform()
        transform.translation.setValue(*placement.Base)
        transform.rotation.setValue(*placement.Rotation.Q)
        sep.addChild(transform)
        lines = [core.helix_points(radius, pitch, z0, z1, left_hand=left)]
        for circle_radius, z in circles:
            lines.append(
                [
                    (
                        circle_radius * math.cos(2 * math.pi * i / 48),
                        circle_radius * math.sin(2 * math.pi * i / 48),
                        z,
                    )
                    for i in range(49)
                ]
            )
        points, counts = [], []
        for line in lines:
            if len(line) >= 2:
                points += line
                counts.append(len(line))
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), points)
        line_set = coin.SoLineSet()
        line_set.numVertices.setValues(0, len(counts), counts)
        sep.addChild(coords)
        sep.addChild(line_set)
        root.addChild(sep)
    return root


CosmeticThreads = _CosmeticThreads()


class _AppWatch:
    def slotRecomputedDocument(self, doc):
        CosmeticThreads.schedule()

    def slotUndoDocument(self, doc):
        CosmeticThreads.schedule()

    def slotRedoDocument(self, doc):
        CosmeticThreads.schedule()

    # (FreeCAD 1.1.4 never calls slotFinishRestoreDocument on a Python observer: the method
    # that stood here was dead. A file opened with cosmetic threads in it is drawn by
    # slotActivateDocument below (a design is activated when it has been loaded) and by the
    # first recompute.)

    def slotDeletedDocument(self, doc):
        try:
            CosmeticThreads.forget(doc.Name)
        except Exception:
            pass

    slotChangedObjectProperties = ("Tip", "Suppressed", "Visibility")

    def slotChangedObject(self, obj, prop):
        # App objects only: a Gui observer gets view providers, which crash FreeCAD when
        # read while they are being built. Visibility mirrors the view's eye.
        if prop in ("Tip", "Suppressed", "Visibility"):
            CosmeticThreads.schedule()

    def slotActivateDocument(self, doc):
        # also: a file that has just been opened (it is not Restoring any more when FreeCAD
        # activates it; while it still is, the recompute that ends the loading draws them)
        CosmeticThreads.schedule()


try:
    CosmeticThreads.install()
except Exception:
    pass

COMMANDS = {"Fission180_Thread": ThreadCommand}
EDITORS = {"Fission180::Thread": edit}
