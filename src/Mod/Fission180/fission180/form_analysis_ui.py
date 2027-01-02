# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > UTILITIES > Clay Analysis: the clay in colours while it is shaped: walls thinner than a number are red, bends
tighter than a radius red (bulging) or blue (hollow), or how far the clay lies from the mesh. OK leaves the
colours on: they follow every stroke, drag and tool until Clay Analysis is opened again and set to Nothing.
They are a view, no change of the form: no undo step, and Finish Form leaves nothing of them.

The sums are form_analysis' (no Qt, unit tested). Spec: docs/fission180/dev/briefs/track-b2.md."""

import FreeCADGui as Gui

from . import commands, form_analysis as core, form_look, log, taskui, warn
from . import form_cage as fc
from .compat import QtCore, QtWidgets
from .i18n import tr

NOTHING = tr("Nothing")
ROWS = {core.THICKNESS: tr("Thinner Than"), core.CURVATURE: tr("Radius Below"), core.DISTANCE: tr("Further Than")}
ABOVE_0 = {
    core.THICKNESS: tr("⚠ Thinner Than must be above 0."),
    core.CURVATURE: tr("⚠ Radius Below must be above 0."),
    core.DISTANCE: tr("⚠ Further Than must be above 0."),
}
_KEPT = {"kind": core.THICKNESS, "limits": {core.THICKNESS: 1.2, core.CURVATURE: 2.0, core.DISTANCE: 0.5}}
SMALL = 300  # faces up to which the colours are worked out at once
WAIT_MS = 120  # with more faces: once the hand rests


class Watch:
    """Keeps the colours of an open form up to date. kind, limit: what is shown. text: what it says now."""

    def __init__(self, session, kind, limit):
        self.session, self.kind, self.limit, self.text = session, kind, limit, ""
        self.scans, self.told = (None, None), None
        self.timer = QtCore.QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(WAIT_MS)
        self.timer.timeout.connect(self.now)

    def stop(self):
        self.timer.stop()
        view = self.session.view
        if view is not None:
            view.colour_by(None)

    def again(self):
        """The clay changed."""
        look = self.session.view.look
        if look is None or len(look.cage.faces) <= SMALL:
            self.timer.stop()
            self.now()
        else:
            self.timer.start()

    def now(self):
        session = self.session
        view = session.view
        if view is None or view.look is None or view.look.fine is None:
            return
        look = view.look
        try:
            import numpy as np

            scan = self._scan() if self.kind == core.DISTANCE else None
            numbers = core.values(self.kind, look.cage, look.fine, look.points[: len(look.fine.points)], scan)
            shown = np.unique(look.corner)
            shown = shown[shown < len(numbers)]
            self.text = core.words(self.kind, numbers[shown], look.points[shown], self.limit)
            view.colour_by(core.colours(self.kind, numbers, self.limit))
        except fc.FormError as exc:
            self.text = "⚠ %s" % str(exc)
            view.colour_by(None)
        except Exception as exc:
            warn("Clay Analysis: %s" % exc)
            self.text = tr("⚠ This could not be measured here.")
            view.colour_by(None)
        if self.told is not None:
            self.told(self.text)
        session.redraw()

    def _scan(self):
        """The mesh bodies as one, read once."""
        import FreeCAD as App
        import numpy as np

        from . import form_outside, form_wrap, mesh

        session = self.session
        # (those in sight; a scan is put out of sight when clay is laid over it, so else all of them)
        there = mesh.mesh_bodies(session.doc, include_hidden=False) or mesh.mesh_bodies(session.doc)
        key = tuple((o.Name, o.Mesh.CountFacets, o.Mesh.BoundBox.DiagonalLength,
                     tuple(o.getGlobalPlacement().toMatrix().A)) for o in there)  # fmt: skip
        if not there:
            raise fc.FormError(tr("There is no mesh body here to measure from."))
        if self.scans[0] != key:
            points, sides, many = [], [], 0
            for obj in there:
                one = form_outside.read(obj, "", ("models",), session.placement or App.Placement())
                p, t = one.shape.Topology
                points += [tuple(x) for x in p]
                sides.append(np.array(t, dtype=np.int64) + many)
                many = len(points)
            self.scans = key, form_wrap.Scan(points, np.concatenate(sides))
        return self.scans[1]


class AnalysisPanel(taskui.Panel):
    title = tr("Clay Analysis")
    icon = "form_analysis"

    def __init__(self, session):
        self.session = session
        commands.hush()
        super().__init__(session.doc, tr("Clay Analysis"))
        self.before = session.analysis
        now = session.analysis
        self.limits = dict(_KEPT["limits"])
        if now is not None:
            self.limits[now.kind] = now.limit
        self.kind = QtWidgets.QComboBox()
        self.kind.setObjectName("Fission180FormAnalysis_kind")
        self.kind.addItems([NOTHING, *core.KINDS])
        self.kind.setCurrentText(now.kind if now is not None else _KEPT["kind"])
        self.kind.currentIndexChanged.connect(lambda *_: self._changed())
        self.layout.addRow(tr("Show"), self.kind)
        self.fields = {}
        for kind in core.KINDS:
            field = taskui.DistanceField(self.limits[kind], "mm", lambda _v: self._changed())
            field.widget.setObjectName("Fission180FormAnalysis_" + kind.split()[0].lower())
            self.layout.addRow(ROWS[kind], field.widget)
            self.fields[kind] = field
        self.finish_layout()
        session.panel = self
        session.base.pick({})
        self._changed()

    # -- what the session asks (nothing is picked while it is open)
    def kinds(self):
        return ()

    def picks(self):
        from .form_ui import nothing

        return nothing()

    def picked(self, found, add, whole=False):
        pass

    def handles_clicks(self):
        return False

    def _say(self, text):
        from . import theme

        self.message.setStyleSheet("color: #ff8a80;" if text.startswith("⚠") else "color: %s;" % theme.TEXT_DIM)
        self.message.setText(text)

    def _changed(self):
        if self._closed:
            return
        kind, session = self.kind.currentText(), self.session
        for name, field in self.fields.items():
            field.widget.setVisible(name == kind)
            self.layout.labelForField(field.widget).setVisible(name == kind)
        try:
            if session.analysis is not None:
                session.analysis.stop()
            if kind == NOTHING:
                session.analysis = None
                self._say(tr("The clay has its own colour."))
                session.redraw()
                return
            limit = self.fields[kind].value()
            if limit <= 0:
                self._say(ABOVE_0[kind])
                return
            old, session.analysis = session.analysis, Watch(session, kind, limit)
            if old is not None:
                session.analysis.scans = old.scans
            session.analysis.now()
            self._say(session.analysis.text)
        except Exception as exc:
            warn("Clay Analysis: %s" % exc)

    def _recompute(self):
        pass  # (nothing in the design follows)

    def accept(self):
        kind = self.kind.currentText()
        if kind != NOTHING:
            if self.fields[kind].value() <= 0:
                return False
            _KEPT["kind"], _KEPT["limits"][kind] = kind, self.fields[kind].value()
        log("Clay Analysis: %s" % kind)
        return super().accept()

    def reject(self):
        if self.session.analysis is not None and self.session.analysis is not self.before:
            self.session.analysis.stop()
        self.session.analysis = self.before
        return super().reject()

    def cleanup(self):
        super().cleanup()
        session = self.session
        if session.panel is self:
            session.panel = None
            if session.view is not None:
                session.show()

    def gone(self):
        self._timer.stop()
        self.cleanup()
        self._close()


def start(session):
    if session is None or not commands.finish_open_dialog():
        return None
    if not session.cage.faces:
        commands.tell(tr("The form is empty: make a body first (CREATE > Box, Cylinder...)."))
        return None
    if session.view.mode == form_look.BOX:
        session.set_mode(form_look.SMOOTH)  # (it is the smooth clay that is measured)
    panel = AnalysisPanel(session)
    Gui.Control.showDialog(panel)
    return panel
