# SPDX-License-Identifier: LGPL-2.1-or-later
"""Spun Profile in an open sketch: the clicks and the panel (the curves: sketch_spun.py). Project to
Surface's two steps with other picks (sketch_project_tool.py): the bodies, Next (or Enter), the
axis, the outline drawn at once, OK (or Enter); a click on something picked takes it out; Esc is
Cancel."""

from . import design_units, length_spin, log, sketch_draw as draw, sketch_spun, transactions, warn
from .compat import QtWidgets
from .sketch_project_tool import ProjectBox, ProjectToSurface
from .i18n import tr


class SpunProfile(ProjectToSurface):
    title = tr("Spun Profile")
    command = "Fission180_SketchSpunProfile"
    box_name = "Fission180SpunProfile"
    captions = (tr("Bodies"), tr("Axis"))

    def __init__(self, session):
        super().__init__(session)
        self.flip = False
        self.tolerance = sketch_spun.TOLERANCE

    # (self.faces: the bodies' steps; self.curves: the one axis)
    def prompt(self):
        if self.step == 0:
            return tr("click the bodies that are spun, then Next (or Enter).")
        return (
            tr("click the axis: an axis of the sketch, a straight edge or a round face, then OK (or "
            "Enter).")
        )

    def make_box(self):
        return SpunBox(self)

    def _part_at(self, pos):
        found = self._object_at(pos) if pos is not None else None
        if found is None or found[0].TypeId.startswith("Sketcher::"):
            return None
        return found[0] if found[0].Shape.Solids else None

    def _axis_at(self, pos, press_snap):
        """The axis under the click: an axis of the sketch before what lies behind it."""
        x, y = press_snap.raw[0], press_snap.raw[1]
        tol = draw.pick_pixels() * self._px()
        if self._sketch_curve(press_snap) is not None:
            return self.sketch, "Edge"
        if min(abs(x), abs(y)) <= tol:
            return self.sketch, "V_Axis" if abs(x) < abs(y) else "H_Axis"
        if pos is None:
            return None
        found = self._glyph_at(pos) or self._object_at(pos)
        return found if found is not None and sketch_spun.axis_of(*found) is not None else None

    def released(self, press_snap, snap, moved):
        pos = self.press_pos
        if self.step == 0:
            part = self._part_at(pos)
            if part is None:
                self.say(tr("click a body."))
                return
            self._toggle(self.faces, part, "")
        else:
            axis = self._axis_at(pos, press_snap)
            if axis is None or axis[1] == "Edge":
                self.say(
                    tr("a line of this sketch itself cannot be the axis: click one of its two axes, "
                    "an edge or a round face.") if axis is not None
                    else tr("click an axis of the sketch, a straight edge or a round face.")
                )
                return
            self.curves = [] if self.curves == [axis] else [axis]
        self._show()

    def go_on(self):
        if not self.faces:
            self.say(tr("click the body that is spun first."))
            return
        super().go_on()

    def use_selection(self, selection):
        self._show()

    def edges_now(self):
        if not self.faces or not self.curves:
            return None
        return sketch_spun.preview(
            self.sketch, [o for o, _s in self.faces], self.curves[0], self.tolerance, self.flip
        )

    def accept_box(self, stop=True):
        if not self.faces or not self.curves:
            self.say(tr("click the body first, then the axis."))
            return

        def work():
            sketch_spun.make(
                self.sketch, [o for o, _s in self.faces], self.curves[0], self.tolerance, self.flip
            )
            self.doc.recompute()

        self.finish(work, stop)

    def finish(self, work, stop):
        """OK: `work()` in one undo step; a refusal is said and leaves nothing."""
        doc = self.doc
        doc.openTransaction(self.title)
        try:
            if "Touched" in self.sketch.State:
                self.sketch.recompute()
            work()
        except Exception as exc:
            transactions.close(doc, abort=True)
            self.say("%s." % str(exc).rstrip("."))
            log("%s: refused: %s" % (self.title, exc))
            return
        transactions.close(doc)
        if stop:
            self.stop()


class SpunBox(ProjectBox):
    def options(self, layout):
        self.flip = QtWidgets.QCheckBox(tr("Flip"))
        self.flip.setObjectName("Fission180SpunFlip")
        self.flip.setToolTip(tr("Draw the profile on the other side of the axis"))
        self.flip.toggled.connect(lambda on: self._set("flip", bool(on)))
        layout.addRow("", self.flip)
        self.tolerance = length_spin.LengthSpin()
        self.tolerance.setObjectName("Fission180SpunTolerance")
        self.tolerance.setRange(0.001, 10.0)
        self.tolerance.setSingleStep(design_units.start_length(0.01))
        self.tolerance.setValue(self.tool.tolerance)
        self.tolerance.setKeyboardTracking(False)
        self.tolerance.setToolTip(tr("How far the profile may lie from the part"))
        self.tolerance.valueChanged.connect(lambda v: self._set("tolerance", float(v)))
        layout.addRow(tr("Tolerance"), self.tolerance)

    def refresh_options(self):
        pass

    def _set(self, key, value):
        try:
            setattr(self.tool, key, value)
            self.tool._show()
        except Exception as exc:
            warn("%s: %s" % (self.tool.title, exc))
