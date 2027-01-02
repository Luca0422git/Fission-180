# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Project to Surface in an open sketch: pick faces, then the curves, pick the
projection type, OK (the result: sketch_project.ProjectedCurves). The curves show as soon as
both are picked. Along Vector goes along the sketch's normal, or along what is picked with the
panel's Direction button: an edge, a line of a sketch, an axis, a flat face or a plane.

Intersection Curve (sketch_intersection_ui.py) and Spun Profile (sketch_spun_ui.py) are the same
two steps with other picks: they build on this class.

The picking runs on Fission 180's sketch handler (sketch_draw.DrawTool): a click on a face
of a body adds it (again: removes it); after Next (or Enter) a click on a curve of the
sketch or an edge of a body adds the curve. The small panel at the top of the sketch
panel holds the counts, Projection Type (Closest Point / Along Vector), Next and
OK / Cancel; Enter is OK once curves are picked, Esc is Cancel. The picked faces and
curves are shown selected (FreeCAD's selection colour).
"""

import FreeCADGui as Gui

from . import log, sketch_panel_buttons, sketch_project, theme, warn
from . import transactions
from . import sketch_draw as draw
from . import sketch_infer_core as icore
from .compat import QtCore, QtWidgets
from .i18n import tr


class ProjectToSurface(draw.DrawTool):
    title = tr("Project to Surface")
    command = "Fission180_SketchProjectToSurface"
    repeat = False
    snap_dot = False  # it picks faces and curves of the part
    box_name = "Fission180ProjectToSurface"
    captions = (tr("Faces"), tr("Curves"))
    PURPLE = (0.75, 0.52, 0.99)

    def __init__(self, session):
        super().__init__(session)
        self.faces = []  # (object, "FaceN")
        self.curves = []  # (object, "EdgeN")
        self.kind = sketch_project.TYPES[0]
        self.along = None  # (object, sub-element) that gives Along Vector's direction
        self.asking = False  # the next click picks that
        self.box = None
        self.overlay = None
        self.problem = ""
        self.preview_count = 0

    def steps(self):
        return 2

    def prompt(self):
        if self.asking:
            return tr("click a straight edge, an axis, a sketch line, a flat face or a plane.")
        if self.step == 0:
            return tr("click the faces to project onto, then Next (or Enter).")
        return tr("click the sketch curves or edges to project, then OK (or Enter).")

    def start(self):
        super().start()
        try:
            from .surface_pick import ShapeOverlay

            self.overlay = ShapeOverlay(self.session.view, on_top=True)
        except Exception as exc:
            warn("%s: preview unavailable: %s" % (self.title, exc))
        try:
            self.box = self.make_box()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            self.box = None

    def make_box(self):
        return ProjectBox(self)

    def stop(self):
        box, self.box = self.box, None
        if box is not None:
            box.close_box()
        overlay, self.overlay = self.overlay, None
        if overlay is not None:
            overlay.remove()
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        super().stop()

    def use_selection(self, selection):
        """Faces selected before the command count (Fusion takes a selection)."""
        try:
            for sel in Gui.Selection.getSelectionEx():
                if sel.Object is self.sketch:
                    continue
                for name in sel.SubElementNames:
                    short = name.rsplit(".", 1)[-1]
                    if short.startswith("Face"):
                        self._toggle(self.faces, sel.Object, short)
        except Exception:
            pass
        self._show()

    # -- picking ---------------------------------------------------------------------------
    def _object_at(self, pos):
        """(object, sub-element) of a body under the widget pixel, or None. An origin or
        construction plane or axis drawn in front is looked through: Fusion's Project to
        Surface takes faces, edges and points, so the click goes on to what is behind it
        (it took the plane, and then said "click a face of the part": known issue
        "Construction geometry can be in the way"). A body in front still hides what is
        behind it."""
        gl = self.session.gl
        view = self.session.view
        ratio = gl.devicePixelRatioF() or 1.0
        spot = (pos.x() * ratio, (gl.height() - pos.y()) * ratio)
        return first_through_glyphs(_infos(view, spot), self.sketch)

    def _glyph_at(self, pos):
        """An origin or construction plane or axis under the widget pixel, nothing of the part
        before it, or None."""
        from . import profile_pick

        gl = self.session.gl
        ratio = gl.devicePixelRatioF() or 1.0
        spot = (pos.x() * ratio, (gl.height() - pos.y()) * ratio)
        for info in _infos(self.session.view, spot)[:1]:
            obj = self.sketch.Document.getObject(str((info or {}).get("Object", "")))
            if obj is not None and profile_pick.is_glyph(obj):
                return obj, ""
        return None

    def _pick_direction(self, pos, press_snap):
        found = (self._glyph_at(pos) or self._object_at(pos)) if pos is not None else None
        geo = self._sketch_curve(press_snap)
        if geo is not None and not self.sketch.getConstruction(geo):
            found = (self.sketch, sketch_project.sketch_edge_name(self.sketch, geo) or "")
        if found is None or sketch_project.direction_of(*found) is None:
            self.say(
                tr("Project to Surface: that gives no direction: click a straight edge, an axis, a "
                "sketch line, a flat face or a plane.")
            )
            return
        self.along, self.asking = found, False
        self._show()

    def _sketch_curve(self, snap):
        geo = self.geometry()
        tol = draw.pick_pixels() * self._px()
        best = None
        for index, curve in geo.hits:
            if index < 0 or not icore.near_curve(snap.raw, curve, tol):
                continue
            d = icore.curve_distance(snap.raw, curve)
            if best is None or d < best[1]:
                best = (index, d)
        return best[0] if best else None

    def released(self, press_snap, snap, moved):
        pos = self.press_pos
        if self.asking:
            self._pick_direction(pos, press_snap)
            return
        if self.step == 0:
            found = self._object_at(pos) if pos is not None else None
            if found is None or not found[1].startswith("Face"):
                self.say(tr("Project to Surface: click a face of the part."))
                return
            self._toggle(self.faces, found[0], found[1])
        else:
            geo = self._sketch_curve(press_snap)
            if geo is not None:
                if self.sketch.getConstruction(geo):
                    self.say(
                        tr("Project to Surface: a construction curve cannot be projected "
                        "(make it a normal curve first).")
                    )
                    return
                self._toggle(self.curves, self.sketch, "Edge%d" % (geo + 1))
            else:
                found = self._object_at(pos) if pos is not None else None
                if found is None or not found[1].startswith(("Edge", "Vertex")):
                    self.say(tr("Project to Surface: click a sketch curve or an edge of the part."))
                    return
                self._toggle(self.curves, found[0], found[1])
        self._show()

    @staticmethod
    def _toggle(items, obj, sub):
        item = (obj, sub)
        if item in items:
            items.remove(item)
        else:
            items.append(item)

    def _show(self):
        """The picked faces and curves selected (FreeCAD's selection colour)."""
        try:
            Gui.Selection.clearSelection()
            for obj, sub in self.faces + self.curves:
                Gui.Selection.addSelection(obj.Document.Name, obj.Name, sub)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        self.redraw()
        if self.box is not None:
            self.box.refresh()

    def edges_now(self):
        """The shape the picks give now (raises ValueError with the reason), or None."""
        if not self.faces or not self.curves:
            return None
        import Part

        faces, curves = _grouped(self.faces), _grouped(self._shape_names(self.curves))
        found = sketch_project.preview(faces, curves, self.kind, self._way(faces), self._along())
        return Part.makeCompound(found)

    def _along(self):
        return self.along if self.kind == sketch_project.TYPES[1] else None

    def _way(self, faces):
        if self.kind != sketch_project.TYPES[1] or self.along is not None:
            return None
        return sketch_project.sketch_normal_towards(self.sketch, faces)

    def redraw(self):
        """The curves the picks give, drawn before OK; why not, in the panel."""
        self.problem, self.preview_count, shape = "", 0, None
        try:
            shape = self.edges_now()
        except ValueError as exc:
            self.problem = str(exc)
        except Exception as exc:
            self.problem = tr("this cannot be worked out")
            log("%s: %s" % (self.title, exc))
        if self.overlay is None:
            return
        try:
            self.overlay.clear("made")
            if shape is not None and shape.Edges:
                self.preview_count = len(shape.Edges)
                self.overlay.show("made", list(shape.Edges), self.PURPLE, 0.0, 3.0)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def moved(self, snap):
        pass

    # -- steps -------------------------------------------------------------------------
    def go_on(self):
        """Next: from faces to curves."""
        if not self.faces:
            self.say(tr("Project to Surface: click at least one face first."))
            return
        self.step = 1
        self._tell()
        if self.box is not None:
            self.box.refresh()

    def enter_without_values(self):
        if self.step == 0:
            self.go_on()
        else:
            self.accept_box()
        return True

    def on_finish(self):
        if self.step == 1 and self.curves:
            self.accept_box(stop=False)

    def accept_box(self, stop=True):
        """OK: make the projected curves (one undo step)."""
        if not self.faces:
            self.say(tr("Project to Surface: click at least one face first."))
            return
        if not self.curves:
            self.say(tr("Project to Surface: click the curves to project."))
            return
        try:
            if "Touched" in self.sketch.State:
                self.sketch.recompute()  # its shape names the curves (sketch_edge_name)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        faces = _grouped(self.faces)
        curves = _grouped(self._shape_names(self.curves))
        if not curves:
            self.say(tr("Project to Surface: the picked curves are not in the sketch's shape."))
            return
        doc = self.doc
        doc.openTransaction(tr("Project to Surface"))
        try:
            obj = sketch_project.make(
                self.sketch, faces, curves, self.kind, self._way(faces), self._along()
            )
        except Exception as exc:
            transactions.close(doc, abort=True)
            self.say(tr("Project to Surface: {error}.", error=str(exc)))
            log("Project to Surface: refused: %s" % exc)
            return
        transactions.close(doc)
        log("Project to Surface: %s made" % obj.Label)
        if stop:
            self.stop()

    def _shape_names(self, items):
        """The picks with the sketch's curves named as in its shape (sketch_edge_name):
        the sketch editor's EdgeN counts construction curves, the shape does not."""
        out = []
        for obj, sub in items:
            if obj is self.sketch and sub.startswith("Edge"):
                name = sketch_project.sketch_edge_name(self.sketch, int(sub[4:]) - 1)
                if name is None:
                    continue
                sub = name
            out.append((obj, sub))
        return out


def _infos(view, spot):
    """Everything under the Coin pixel `spot`, the nearest first (getObjectsInfo; the
    nearest alone when that is not answered)."""
    try:
        infos = view.getObjectsInfo(spot) or []
    except Exception:
        infos = []
    if not infos:
        try:
            info = view.getObjectInfo(spot)
        except Exception:
            info = None
        infos = [info] if info else []
    return infos


def first_through_glyphs(infos, sketch):
    """(object, sub-element) of the first of `infos` (getObjectsInfo's dictionaries, the
    nearest first) that is not an origin or construction plane or axis, or None (nothing
    there, the sketch itself, or no element). `sketch`: the open sketch."""
    from . import profile_pick

    doc = sketch.Document
    for info in infos:
        if not info:
            continue
        obj = doc.getObject(str(info.get("Object", "")))
        if obj is not None and profile_pick.is_glyph(obj):
            continue  # drawn over the part: look behind it
        component = str(info.get("Component", ""))
        if obj is None or obj is sketch or not component:
            return None
        return obj, component
    return None


def _grouped(items):
    """[(object, [subs])] from [(object, sub)] in pick order."""
    out = []
    for obj, sub in items:
        for entry in out:
            if entry[0] is obj:
                entry[1].append(sub)
                break
        else:
            out.append((obj, [sub]))
    return out


class ProjectBox(theme.OwnBackground, QtWidgets.QFrame):
    """The Project to Surface panel at the top of the sketch panel."""

    def __init__(self, tool):
        from . import sketch_palette

        panel = sketch_palette.sketch_panel()
        super().__init__(panel)
        self.tool = tool
        self.setObjectName(tool.box_name)
        self.setStyleSheet(sketch_palette.STYLE.replace("Fission180SketchPalette", self.objectName()))
        layout = QtWidgets.QFormLayout(self)
        title = QtWidgets.QLabel(tool.title.upper())
        title.setProperty("role", "title")
        layout.addRow(title)
        self.faces = QtWidgets.QLabel("")
        self.curves = QtWidgets.QLabel("")
        layout.addRow(tool.captions[0], self.faces)
        layout.addRow(tool.captions[1], self.curves)
        self.options(layout)
        self.hint = QtWidgets.QLabel("")
        self.hint.setWordWrap(True)
        layout.addRow(self.hint)
        self.next = QtWidgets.QPushButton(tr("Next"))
        self.next.setObjectName("Fission180ProjectNext")
        self.next.clicked.connect(lambda: QtCore.QTimer.singleShot(0, self._next))
        self.ok = QtWidgets.QPushButton(tr("OK"))
        self.ok.setObjectName("Fission180ProjectOK")
        self.ok.clicked.connect(lambda: QtCore.QTimer.singleShot(0, self._ok))
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180ProjectCancel")
        cancel.clicked.connect(lambda: QtCore.QTimer.singleShot(0, self._cancel))
        for button in (self.next, self.ok, cancel):
            button.setFocusPolicy(QtCore.Qt.NoFocus)
        row = sketch_panel_buttons.box(self.next, self.ok, cancel)
        layout.addRow(row)
        if panel is not None and panel.layout() is not None:
            panel.layout().insertWidget(0, self)
        self.show()
        # Next / OK / Cancel above the Tasks panel's scroll area, always in sight
        sketch_panel_buttons.float_buttons(self, row)
        self.refresh()

    def options(self, layout):
        self.kind = QtWidgets.QComboBox()
        self.kind.setObjectName("Fission180ProjectType")
        self.kind.addItems([tr("Closest Point"), tr("Along Vector")])  # (sketch_project.TYPES)
        self.kind.currentTextChanged.connect(self._kind)
        layout.addRow(tr("Projection Type"), self.kind)
        self.way = QtWidgets.QPushButton("")
        self.way.setObjectName("Fission180ProjectDirection")
        self.way.setCheckable(True)
        self.way.setFocusPolicy(QtCore.Qt.NoFocus)
        self.way.clicked.connect(self._ask)
        self.way_caption = QtWidgets.QLabel(tr("Direction"))
        layout.addRow(self.way_caption, self.way)

    def refresh_options(self):
        tool = self.tool
        for widget in (self.way, self.way_caption):
            widget.setVisible(tool.kind == sketch_project.TYPES[1])
        self.way.setChecked(tool.asking)
        self.way.setText(
            tr("Click it in the view") if tool.asking
            else tr("Square to the sketch") if tool.along is None
            else ("%s %s" % (tool.along[0].Label, tool.along[1])).strip()
        )

    def _ask(self, on):
        """Direction: the next click picks it; pressed again: the sketch's normal."""
        try:
            self.tool.asking = bool(on)
            if not on:
                self.tool.along = None
            self.tool._tell()
            self.tool._show()
        except Exception as exc:
            warn("%s: %s" % (self.tool.title, exc))

    def refresh(self):
        tool = self.tool
        self.refresh_options()
        self.faces.setText(tr("{count} selected", count=len(tool.faces)))
        self.curves.setText(tr("{count} selected", count=len(tool.curves)))
        self.next.setEnabled(tool.step == 0)
        self.ok.setEnabled(tool.step == 1 and bool(tool.curves))
        self.hint.setText("⚠ %s." % tool.problem.rstrip(".") if tool.problem else tool.prompt())

    def _kind(self, _text):
        self.tool.kind = self.kind.currentText()
        self.tool._show()

    def _next(self):
        try:
            self.tool.go_on()
        except Exception as exc:
            warn("%s: %s" % (self.tool.title, exc))

    def _ok(self):
        try:
            self.tool.accept_box()
        except Exception as exc:
            warn("%s: %s" % (self.tool.title, exc))

    def _cancel(self):
        try:
            self.tool.stop()
        except Exception as exc:
            warn("%s: %s" % (self.tool.title, exc))

    def close_box(self):
        try:
            self.hide()
            self.setParent(None)
            self.deleteLater()
        except Exception:
            pass
