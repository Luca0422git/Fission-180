# SPDX-License-Identifier: LGPL-2.1-or-later
"""Intersection Curve and Spun Profile in an open sketch: the clicks and the panel (the curves:
sketch_cross.py, sketch_spun.py). Both are Project to Surface's two steps with other picks
(sketch_project_tool.py): the first picks, Next (or Enter), the second ones, the result drawn at
once, OK (or Enter); a click on something picked takes it out; Esc is Cancel."""

from . import log, sketch_cross, sketch_project, sketch_spun, transactions, warn
from .compat import QtWidgets
from .sketch_project_tool import ProjectBox, ProjectToSurface


class IntersectionCurve(ProjectToSurface):
    title = "Intersection Curve"
    command = "Fission180_SketchIntersectionCurve"
    box_name = "Fission180IntersectionCurve"
    captions = ("Curves", "Meet")

    # (self.faces: the sketch curves of the first step; self.curves: what they meet)
    def prompt(self):
        if self.step == 0:
            return "click a curve of this sketch or another, then Next (or Enter)."
        return "click the faces, planes or curves of another sketch it meets, then OK (or Enter)."

    def make_box(self):
        return PlainBox(self)

    def _curve_at(self, pos, press_snap):
        """(sketch, "EdgeN" of its shape) under the click; False: a construction curve."""
        geo = self._sketch_curve(press_snap)
        if geo is not None:
            name = sketch_project.sketch_edge_name(self.sketch, geo)
            return (self.sketch, name) if name is not None else False
        found = self._object_at(pos) if pos is not None else None
        if found is not None and sketch_cross.is_sketch(found[0]) and found[1].startswith("Edge"):
            return found
        return None

    def released(self, press_snap, snap, moved):
        pos = self.press_pos
        curve = self._curve_at(pos, press_snap)
        if curve is False:
            self.say("a construction curve cannot be used (make it a normal curve first).")
            return
        if self.step == 0:
            if curve is None:
                self.say("click a curve of a sketch.")
                return
            self._toggle(self.faces, *curve)
        else:
            found = curve
            if found is None and pos is not None:
                found = self._object_at(pos) or self._glyph_at(pos)
                if found is not None and not (
                    found[1].startswith("Face") or sketch_cross.is_plane(found[0])
                ):
                    found = None
            if found is None:
                self.say("click a face of the part, a plane or a curve of another sketch.")
                return
            self._toggle(self.curves, *found)
        self._show()

    def go_on(self):
        if not self.faces:
            self.say("click a curve of a sketch first.")
            return
        super().go_on()

    def use_selection(self, selection):
        self._show()

    def edges_now(self):
        if not self.faces or not self.curves:
            return None
        import Part

        return Part.makeCompound(sketch_cross.preview(self.faces, self.curves))

    def accept_box(self, stop=True):
        if not self.faces or not self.curves:
            self.say("click the curve first, then what it meets.")
            return
        self.finish(lambda: sketch_cross.make(self.sketch, self.faces, self.curves), stop)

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


class SpunProfile(IntersectionCurve):
    title = "Spun Profile"
    command = "Fission180_SketchSpunProfile"
    box_name = "Fission180SpunProfile"
    captions = ("Bodies", "Axis")

    def __init__(self, session):
        super().__init__(session)
        self.flip = False
        self.tolerance = sketch_spun.TOLERANCE

    # (self.faces: the bodies' steps; self.curves: the one axis)
    def prompt(self):
        if self.step == 0:
            return "click the bodies that are spun, then Next (or Enter)."
        return (
            "click the axis: an axis of the sketch, a straight edge or a round face, then OK (or "
            "Enter)."
        )

    def make_box(self):
        return SpunBox(self)

    def _part_at(self, pos):
        found = self._object_at(pos) if pos is not None else None
        if found is None or sketch_cross.is_sketch(found[0]):
            return None
        return found[0] if found[0].Shape.Solids else None

    def _axis_at(self, pos, press_snap):
        """The axis under the click: an axis of the sketch before what lies behind it."""
        x, y = press_snap.raw[0], press_snap.raw[1]
        from . import sketch_draw as draw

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
                self.say("click a body.")
                return
            self._toggle(self.faces, part, "")
        else:
            axis = self._axis_at(pos, press_snap)
            if axis is None or axis[1] == "Edge":
                self.say(
                    "a line of this sketch itself cannot be the axis: click one of its two axes, "
                    "an edge or a round face." if axis is not None
                    else "click an axis of the sketch, a straight edge or a round face."
                )
                return
            self.curves = [] if self.curves == [axis] else [axis]
        self._show()

    def go_on(self):
        if not self.faces:
            self.say("click the body that is spun first.")
            return
        ProjectToSurface.go_on(self)

    def edges_now(self):
        if not self.faces or not self.curves:
            return None
        return sketch_spun.preview(
            self.sketch, [o for o, _s in self.faces], self.curves[0], self.tolerance, self.flip
        )

    def accept_box(self, stop=True):
        if not self.faces or not self.curves:
            self.say("click the body first, then the axis.")
            return

        def work():
            sketch_spun.make(
                self.sketch, [o for o, _s in self.faces], self.curves[0], self.tolerance, self.flip
            )
            self.doc.recompute()

        self.finish(work, stop)


class PlainBox(ProjectBox):
    """The panel without Project to Surface's own choices."""

    def options(self, layout):
        pass

    def refresh_options(self):
        pass


class SpunBox(PlainBox):
    def options(self, layout):
        self.flip = QtWidgets.QCheckBox("Flip")
        self.flip.setObjectName("Fission180SpunFlip")
        self.flip.setToolTip("Draw the profile on the other side of the axis")
        self.flip.toggled.connect(lambda on: self._set("flip", bool(on)))
        layout.addRow("", self.flip)
        self.tolerance = QtWidgets.QDoubleSpinBox()
        self.tolerance.setObjectName("Fission180SpunTolerance")
        self.tolerance.setDecimals(3)
        self.tolerance.setRange(0.001, 10.0)
        self.tolerance.setSingleStep(0.01)
        self.tolerance.setSuffix(" mm")
        self.tolerance.setValue(self.tool.tolerance)
        self.tolerance.setKeyboardTracking(False)
        self.tolerance.setToolTip("How far the profile may lie from the part")
        self.tolerance.valueChanged.connect(lambda v: self._set("tolerance", float(v)))
        layout.addRow("Tolerance", self.tolerance)

    def _set(self, key, value):
        try:
            setattr(self.tool, key, value)
            self.tool._show()
        except Exception as exc:
            warn("%s: %s" % (self.tool.title, exc))
