# SPDX-License-Identifier: LGPL-2.1-or-later
"""SKETCH > CREATE > Project / Include > Intersection Curve in an open sketch
(sketch_intersection.py has what it makes, and the sources).

Click the curves of one sketch, Next (or Enter), then the curves of another sketch, or faces: the
curve where they meet is drawn at once (purple). OK or Enter keeps it (one undo step), Esc is
Cancel. A click on something picked takes it out again. The kept curves double-clicked in the
browser (or their Edit Feature) open the panel again with what was picked.
"""

from . import commands, log, sketch_draw as draw, sketch_intersection as engine
from . import sketch_panel_buttons, sketch_project, sketch_project_tool, theme, transactions, warn
from .compat import QtCore, QtWidgets
from .neon_scene_core import Live
from .i18n import tr, trn
from .sketch_explain_core import capital

PURPLE = Live(engine.PURPLE, "rail")


class IntersectionCurve(sketch_project_tool.ProjectToSurface):
    title = tr("Intersection Curve")
    command = "Fission180_SketchIntersectionCurve"

    def __init__(self, session, obj=None):
        super().__init__(session)
        self.first = []  # (object, "EdgeN" in the object's shape)
        self.second = []
        self.editing = obj
        self.overlay = None
        self.problem = ""
        self.preview_count = 0
        if obj is not None:
            self.first = engine.names_of(obj.First)
            self.second = engine.names_of(obj.Second)

    def prompt(self):
        if self.step == 0:
            return tr("click the curves of one sketch, then Next (or Enter).")
        return tr("click the curves of another sketch, or faces, then OK (or Enter).")

    def start(self):
        draw.DrawTool.start(self)
        try:
            from .surface_pick import ShapeOverlay

            self.overlay = ShapeOverlay(self.session.view, on_top=True)
        except Exception as exc:
            warn("Intersection Curve: preview unavailable: %s" % exc)
        try:
            self.box = IntersectionBox(self)
        except Exception as exc:
            warn("Intersection Curve: %s" % exc)
            self.box = None
        if self.editing is not None:
            self.step = 1
            self._tell()
        self._show()

    def stop(self):
        overlay, self.overlay = self.overlay, None
        if overlay is not None:
            overlay.remove()
        super().stop()

    def use_selection(self, selection):
        """Curves of a sketch selected before the command are the first set."""
        if self.editing is not None:
            return
        for geo, pos in selection or []:
            if pos == 0 and geo >= 0:
                name = sketch_project.sketch_edge_name(self.sketch, geo)
                if name is not None:
                    self.first.append((self.sketch, name))
        self._show()

    # -- picking ---------------------------------------------------------------------------
    def _pick(self, press_snap):
        """(object, sub-element) under the click, or None (the reason was said)."""
        geo = self._sketch_curve(press_snap)
        if geo is not None:
            self._up_to_date()
            name = sketch_project.sketch_edge_name(self.sketch, geo)
            if name is None:
                self.say(tr("a construction curve cannot be used (make it a normal curve first)."))
                return None
            return self.sketch, name
        found = self._object_at(self.press_pos) if self.press_pos is not None else None
        if found is None and self.step == 1 and self.press_pos is not None:
            plane = self._glyph_at(self.press_pos)  # (a plane, nothing of the part behind it)
            if plane is not None and engine.is_plane(plane[0]):
                return plane[0], engine.WHOLE
        if found is None:
            self.say(self.prompt())
            return None
        obj, sub = found[0], found[1].rsplit(".", 1)[-1]
        from . import sketch_external

        try:
            obj, sub = sketch_external.at_sketch(self.sketch, obj, sub)
        except sketch_external.NotYet as exc:
            self.say(str(exc))
            return None
        return obj, sub

    def _up_to_date(self):
        try:
            if "Touched" in self.sketch.State:
                self.sketch.recompute()  # its shape names the curves (sketch_edge_name)
        except Exception as exc:
            warn("Intersection Curve: %s" % exc)

    def released(self, press_snap, snap, moved):
        if moved > 4:
            return
        picked = self._pick(press_snap)
        if picked is None:
            return
        obj, sub = picked
        if self.step == 0:
            if not engine.is_sketch(obj) or not sub.startswith("Edge"):
                self.say(tr("the first set takes the curves of a sketch."))
                return
            self._toggle(self.first, obj, sub)
        else:
            wanted = self.second + [picked] if picked not in self.second else []
            try:
                if wanted:
                    engine.check(self.first, wanted)
            except engine.IntersectionError as exc:
                self.say(str(exc) + ".")
                return
            self._toggle(self.second, obj, sub)
        self._calm()
        self._show()

    def _show(self):
        """The curves the picks give now, drawn, and the panel."""
        self.problem, edges = "", []
        if self.first and self.second:
            try:
                for found in engine.intersect(self.first, self.second):
                    edges += found
            except engine.IntersectionError as exc:
                self.problem = str(exc)
            except Exception as exc:
                self.problem = tr("this curve cannot be made ({reason})", reason=str(exc))
        self.preview_count = len(edges)
        try:
            self._draw(edges)
        except Exception as exc:
            warn("Intersection Curve: %s" % exc)
        if self.box is not None:
            self.box.refresh()

    def _draw(self, edges):
        if self.overlay is None:
            return
        from .hole_common import global_shape
        from .surface_pick import BLUE

        picked = [global_shape(o, s) for o, s in self.first + self.second]
        self.overlay.show("picked", [p for p in picked if p is not None], BLUE)
        self.overlay.show("curve", edges, PURPLE, 0.0, 5.0)

    # -- steps -------------------------------------------------------------------------
    def go_on(self):
        if not self.first:
            self.say(tr("click at least one curve of a sketch first."))
            return
        self.step = 1
        self._tell()
        if self.box is not None:
            self.box.refresh()

    def go_back(self):
        self.step = 0
        self._tell()
        if self.box is not None:
            self.box.refresh()

    def undone(self):
        self._geometry = None
        self.first = [p for p in self.first if _there(*p)]
        self.second = [p for p in self.second if _there(*p)]
        self._show()

    def on_finish(self):
        if self.preview_count:
            self.accept_box(stop=False)

    def accept_box(self, stop=True):
        """OK: the curves are kept in the sketch (one undo step)."""
        if not self.first or not self.second or self.problem:
            self.say((self.problem or self.prompt().rstrip(".")) + ".")
            return
        doc = self.doc
        doc.openTransaction(tr("Edit Intersection Curve") if self.editing is not None else self.title)
        try:
            engine.make(self.sketch, self.first, self.second, self.editing)
        except Exception as exc:
            transactions.close(doc, abort=True)
            self.say(str(exc) + ".")
            log("Intersection Curve: refused: %s" % exc)
            return
        transactions.close(doc)
        if stop:
            self.stop()


def _there(obj, sub):
    try:
        if sub == engine.WHOLE:
            return obj.Document is not None
        return obj.Document is not None and obj.Shape.getElement(sub) is not None
    except Exception:
        return False


class IntersectionBox(theme.OwnBackground, QtWidgets.QFrame):
    """The Intersection Curve panel at the top of the sketch panel."""

    def __init__(self, tool):
        from . import sketch_palette

        panel = sketch_palette.sketch_panel()
        super().__init__(panel)
        self.tool = tool
        self.setObjectName("Fission180IntersectionCurve")
        self.setStyleSheet(
            sketch_palette.STYLE.replace("Fission180SketchPalette", self.objectName())
        )
        layout = QtWidgets.QFormLayout(self)
        title = QtWidgets.QLabel(tr("INTERSECTION CURVE"))
        title.setProperty("role", "title")
        layout.addRow(title)
        self.first = QtWidgets.QPushButton("")
        self.first.setObjectName("Fission180IntersectionFirst")
        self.first.setToolTip(tr("The curves of one sketch: click here to pick more, or take one out"))
        self.first.clicked.connect(lambda: self._run(tool.go_back))
        layout.addRow(tr("Sketch Curves"), self.first)
        self.second = QtWidgets.QPushButton("")
        self.second.setObjectName("Fission180IntersectionSecond")
        self.second.setToolTip(tr("The curves of another sketch, or faces, they are intersected with"))
        self.second.clicked.connect(lambda: self._run(tool.go_on))
        layout.addRow(tr("Intersect With"), self.second)
        self.hint = QtWidgets.QLabel("")
        self.hint.setObjectName("Fission180IntersectionHint")
        self.hint.setWordWrap(True)
        layout.addRow(self.hint)
        self.next = QtWidgets.QPushButton(tr("Next"))
        self.next.setObjectName("Fission180IntersectionNext")
        self.next.clicked.connect(lambda: self._run(tool.go_on))
        self.ok = QtWidgets.QPushButton(tr("OK"))
        self.ok.setObjectName("Fission180IntersectionOK")
        self.ok.clicked.connect(lambda: self._run(tool.accept_box))
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180IntersectionCancel")
        cancel.clicked.connect(lambda: self._run(tool.stop))
        for button in (self.first, self.second, self.next, self.ok, cancel):
            button.setFocusPolicy(QtCore.Qt.NoFocus)
        row = sketch_panel_buttons.box(self.next, self.ok, cancel)
        layout.addRow(row)
        if panel is not None and panel.layout() is not None:
            panel.layout().insertWidget(0, self)
        self.show()
        sketch_panel_buttons.float_buttons(self, row)
        self.refresh()

    def _run(self, call):
        def later():
            try:
                call()
            except Exception as exc:
                warn("Intersection Curve: %s" % exc)

        QtCore.QTimer.singleShot(0, later)

    def refresh(self):
        tool = self.tool
        for button, items, mine in (
            (self.first, tool.first, tool.step == 0),
            (self.second, tool.second, tool.step == 1),
        ):
            text = tr("{count} selected", count=len(items)) if items else tr("Select")
            button.setText("▸ " + text if mine else text)
        self.next.setEnabled(tool.step == 0 and bool(tool.first))
        self.ok.setEnabled(bool(tool.preview_count) and not tool.problem)
        if tool.problem:
            self.hint.setText("⚠ " + capital(tool.problem) + ".")
        elif tool.preview_count:
            n = tool.preview_count
            self.hint.setText(
                trn("{n} curve (drawn purple). OK keeps it in the sketch.", "{n} curves (drawn purple). OK keeps them in the sketch.", n)
            )
        else:
            self.hint.setText(capital(tool.prompt()))

    def close_box(self):
        try:
            self.hide()
            self.setParent(None)
            self.deleteLater()
        except Exception:
            pass


def edit(obj):
    """Edit Feature (or a double-click) on a sketch's kept curves: its sketch opens; Intersection
    Curves with their panel."""
    from . import sketch_companions, sketch_mode, sketch_ui

    sketch = sketch_companions.owner(obj)
    if sketch is None:
        commands.tell(tr("{feature} belongs to no sketch.", feature=obj.Label))
        return
    if sketch_mode.editing_sketch() is not sketch:
        sketch_ui.edit_sketch(sketch)
    if engine.is_intersection(obj):
        _start_when_open(sketch, obj)


def _start_when_open(sketch, obj, tries=60):
    """The panel once the sketch's own is there (it opens a moment after the sketch)."""
    from . import sketch_mode

    session = sketch_mode.current()
    if session is not None and session.sketch is sketch and session.palette is not None:
        draw.run(IntersectionCurve, obj)
    elif tries:
        QtCore.QTimer.singleShot(50, lambda: _start_when_open(sketch, obj, tries - 1))


def _command(tool, icon, tip):
    from .sketch_draw_ui import _command as make

    return make(tool, icon, tip)


COMMANDS = {
    "Fission180_SketchIntersectionCurve": _command(
        IntersectionCurve,
        "sk_intersect",
        tr("The 3D curve where a sketch curve meets the curve of another sketch, or a face, each "
        "stretched along its sketch's normal"),
    ),
}
EDITORS = {"Fission180::" + engine.KIND: edit}
