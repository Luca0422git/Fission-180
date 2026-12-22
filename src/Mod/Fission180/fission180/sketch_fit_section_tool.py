# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Fit Curves to Mesh Section (SKETCH > CREATE), with its panel: real lines, arcs,
circles, ellipses and splines on the line where a plane cuts a mesh (Create Mesh Section
Sketch), so the shape of a scan can be dimensioned and extruded.

From Autodesk's help ("Fit curves to a mesh section") as search engines quote it, and
productdesignonline.com's lesson (help.autodesk.com does not open from here): pick a Fit
Curve Type, then the section line; Spline Fit Tolerance says how closely a spline follows
and the panel shows the largest deviation. How Fusion picks an open piece could not be
confirmed.

Here:
- Lines and Arcs (ours, the first one offered): a click on a section line finds the lines,
  arcs and circles it is made of. Circle, Ellipse and Closed Spline: a click on a closed
  section line. All Sections takes every one in the sketch.
- Line, Arc and Open Spline: two clicks on the same section line, the piece between them
  (the shorter way round; Other Way the longer). A click catches corners and the ends of
  pieces made before, and pieces ending in one place are joined there.
- What was picked last follows the type and the tolerance; a click on a section line fitted
  whole drops it; Remove Last drops the last one.
- OK makes them all, one undo step; the fitted section lines become construction, so the new
  curves are the profile. Cancel or Esc makes nothing.
"""

from . import log, warn
from . import mesh_section_fit as fit
from . import mesh_section_fit_core as core
from . import sketch_draw as draw
from .compat import QtWidgets
from .sketch_move_tool import _ACTIVE, ToolPanel

SLOW = 0.02  # mm the pointer moves along the section before the piece is worked out again


class SketchFitSection(draw.DrawTool):
    title = "Fit Curves to Mesh Section"
    command = "Fission180_SketchFitSection"
    repeat = False
    snap_dot = False
    kind = fit.OUTLINE  # the type used last (this session)

    def __init__(self, session):
        super().__init__(session)
        self.found = fit.sections_of(self.sketch)
        self.picks = []
        self.fits = []  # [{"section", "kind", "first", "last"}], in the order picked
        self.results = []  # [(curves, joints)] of what is picked
        self.first = None  # (section, spot) of an open piece's first click
        self.hover = None  # (section, spot) under the pointer
        self.deviation = None
        self.note = ""
        self.panel = None
        self._pending = None
        offered = [core.usual_tolerance(s) for s in self.found]
        self.tolerance = max(offered) if offered else 0.1

    # -- life cycle ----------------------------------------------------------------------------
    def start(self):
        super().start()
        try:
            self.panel = FitPanel(self)
            self.panel.refresh()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            self.panel = None

    def stop(self):
        panel, self.panel = self.panel, None
        if panel is not None:
            panel.close_box()
        super().stop()

    def undone(self):
        """Ctrl+Z / Ctrl+Y while the tool runs: the section lines may be others now."""
        self._geometry = None
        self.found = fit.sections_of(self.sketch)
        self.fits, self.first, self.hover = [], None, None
        self.refit()

    def steps(self):
        return 1

    def fields(self):
        return []

    def _enter_step(self, step):
        super()._enter_step(step)
        self.first = None

    def pieces(self):
        """The type takes two clicks."""
        return self.kind in fit.PIECES

    def prompt(self):
        if self.first is not None:
            return "click where the %s ends." % self.kind.lower()
        if self.pieces():
            return "click where the %s starts on a section line." % self.kind.lower()
        return "click a section line; OK or Enter makes the curves."

    # -- what is picked --------------------------------------------------------------------------
    def set_kind(self, kind):
        if kind not in fit.TYPES or kind == self.kind:
            return
        type(self).kind = self.kind = kind
        self.first = None
        last = self.fits[-1] if self.fits else None
        if last is not None and (last["kind"] in fit.PIECES) == (kind in fit.PIECES):
            before, last["kind"] = last["kind"], kind
            if not self.refit():
                note, last["kind"] = self.note, before
                self.refit()
                self.note = note
        self._show()
        self._tell()

    def set_tolerance(self, value):
        if value is None or value <= 0:
            self.say("The tolerance must be more than 0.")
            return
        self.tolerance = float(value)
        self.refit()

    def refit(self):
        """Work out every curve again. False (and why, in the panel) when one cannot be."""
        self.note = ""
        ok = True
        results, worst = [], None
        try:
            for one in self.fits:
                if one["kind"] not in fit.PIECES:
                    section = self.found[one["section"]]
                    curves, joints = fit.whole(section, one["kind"], self.tolerance)
                    results.append((curves, joints))
                    off = core.deviation(curves, section["points"], section["closed"])
                    worst = max(worst or 0.0, off)
            pieces = [one for one in self.fits if one["kind"] in fit.PIECES]
            if pieces:
                rows = [self._piece(one) for one in pieces]
                curves, joints = core.connect(rows, self.tolerance)
                results.append((curves, joints))
                for curve, row in zip(curves, rows):
                    worst = max(worst or 0.0, core.deviation([curve], row["points"]))
        except core.FitError as exc:
            self.note = str(exc)
            ok = False
        if ok:
            self.results, self.deviation = results, worst
        self._show()
        return ok

    def _piece(self, one):
        section = self.found[one["section"]]
        total = core.length(section)

        def key(spot):
            if section["closed"] and total - spot < 1e-5:
                spot = 0.0  # (the end of a closed section line is its start)
            return (one["section"], round(spot, 5))

        return {
            "points": core.piece(section, one["first"], one["last"], one.get("far", False)),
            "kind": fit.PIECES[one["kind"]],
            "first": key(one["first"]),
            "last": key(one["last"]),
        }

    def _add(self, one):
        self.fits.append(one)
        if self.refit():
            self._tell()
            return True
        note = self.note
        self.fits.pop()
        self.refit()
        self.note = note
        self.say(note)
        self._show()
        return False

    def pick(self, index, spot):
        """A click on the section line `index` at `spot`."""
        if not self.pieces():
            same = [f for f in self.fits if f["section"] == index and f["kind"] not in fit.PIECES]
            if same:
                self.fits.remove(same[0])
                self.refit()
                return
            self._add({"section": index, "kind": self.kind, "first": None, "last": None})
            return
        if self.first is None or self.first[0] != index:
            if self.first is not None:
                self.say("click on the same section line, or press Esc to start again.")
                return
            self.first = (index, spot)
            self._show()
            self._tell()
            return
        if self._gap(index, self.first[1], spot) < 1e-6 * core.length(self.found[index]):
            return  # the second press of a double-click
        one = {"section": index, "kind": self.kind, "first": self.first[1], "last": spot}
        self.first = None
        self._add(one)
        self._tell()

    def _gap(self, index, a, b):
        section = self.found[index]
        total = core.length(section)
        gap = abs(a - b)
        return min(gap, total - gap) if section["closed"] else gap

    def all_sections(self):
        if self.pieces():
            self.say("%s takes two clicks on a section line." % self.kind)
            return
        taken = {f["section"] for f in self.fits}
        missed = 0
        for index in range(len(self.found)):
            if index not in taken:
                self.fits.append(
                    {"section": index, "kind": self.kind, "first": None, "last": None}
                )
                if not self.refit():
                    self.fits.pop()
                    missed += 1
        self.refit()
        if missed:
            self.note = "%d section line%s could not be fitted as %s." % (
                missed,
                "" if missed == 1 else "s",
                self.kind,
            )
        self._show()
        self._tell()

    def remove_last(self):
        if self.first is not None:
            self.first = None
        elif self.fits:
            self.fits.pop()
        self.refit()
        self._tell()

    def other_way(self):
        """The last piece the other way round its closed section line."""
        last = self.fits[-1] if self.fits else None
        if last is None or last["kind"] not in fit.PIECES:
            return
        section = self.found[last["section"]]
        if not section["closed"]:
            self.say("this section line is open: there is one way only.")
            return
        last["far"] = not last.get("far", False)
        self.refit()

    # -- the mouse ---------------------------------------------------------------------------------
    def _spot_at(self, raw):
        """(section, spot) under the pointer; the spot catches corners and piece ends."""
        reach = draw.pick_pixels() * self._px() * 1.5
        best = None
        for index, section in enumerate(self.found):
            gap, spot = core.nearest(section, raw)
            if gap <= reach and (best is None or gap < best[0]):
                best = (gap, index, spot)
        if best is None:
            return None
        _gap, index, spot = best
        if self.pieces():
            section = self.found[index]
            places = [
                end
                for f in self.fits
                if f["section"] == index and f["kind"] in fit.PIECES
                for end in (f["first"], f["last"])
            ]
            if self.first is not None and self.first[0] == index:
                places.append(self.first[1])
            for group in (places, core.corners(section)):  # ends made before come first
                near = [(self._gap(index, p, spot), p) for p in group]
                near = [n for n in near if n[0] <= reach]
                if near:
                    return index, min(near)[1]
        return index, spot

    def moved(self, snap):
        hover = self._spot_at(snap.raw)
        old, self.hover = self.hover, hover
        if (old is None) != (hover is None) or (
            hover is not None
            and (old[0] != hover[0] or (self.pieces() and abs(old[1] - hover[1]) > SLOW))
        ):
            self._show()

    def pressed(self, snap, view):
        pass

    def dragged(self, snap, view):
        self.moved(snap)

    def released(self, press_snap, snap, moved):
        at = self._spot_at((press_snap or snap).raw)
        if at is None:
            self.say("click on a section line (the green line where the plane cuts the mesh).")
            return
        self.hover = at
        self.pick(*at)

    # -- keys ----------------------------------------------------------------------------------------
    def enter(self):
        if not self.fits:
            return False
        self.accept()
        return True

    def on_finish(self):
        if self.fits:
            self.accept()

    # -- the preview -----------------------------------------------------------------------------------
    def _line(self, section):
        points, _along = core.path_of(section)
        return [tuple(p) for p in points]

    def _show(self):
        if not self.active:
            return
        try:
            drawn = [
                [tuple(p) for p in core.sample(c)] for curves, _j in self.results for c in curves
            ]
            marks, dots, guides = [], [], []
            if self.first is not None:
                section = self.found[self.first[0]]
                dots.append(core.place(section, self.first[1]))
                if self.hover is not None and self.hover[0] == self.first[0]:
                    drawn += self._try_piece()
            if self.hover is not None:
                section = self.found[self.hover[0]]
                if self.pieces():
                    dots.append(core.place(section, self.hover[1]))
                marks.append(self._line(section))
            for curves, _joints in self.results:
                for curve in curves:
                    if "a" in curve:
                        dots.append(tuple(curve["a"]))
                        dots.append(tuple(curve["b"]))
            self.preview.show(curves=drawn, marks=marks, points=dots, guides=guides)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
        if self.panel is not None:
            self.panel.refresh()

    def _try_piece(self):
        index, spot = self.hover
        if self._gap(index, self.first[1], spot) < 1e-6 * core.length(self.found[index]):
            return []
        try:
            row = self._piece(
                {"section": index, "kind": self.kind, "first": self.first[1], "last": spot}
            )
            curves, _joints = core.connect([row], self.tolerance)
            return [[tuple(p) for p in core.sample(c)] for c in curves]
        except core.FitError:
            return []

    def count_text(self):
        curves = [c for found, _j in self.results for c in found]
        return fit.words(curves)

    # -- making them ----------------------------------------------------------------------------------
    def accept(self):
        if not self.fits:
            self.say("click a section line first.")
            return
        if not self.results:
            self.say(self.note or "these curves could not be fitted.")
            return
        self._pending = list(self.results)
        self.make()
        if self.active:
            self.say("the sketch did not take the curves (the report says why).")

    def build(self, construction):
        used = sorted({i for f in self.fits for i in self.found[f["section"]]["ids"]})
        fit.add(self.sketch, self._pending, used, self.tolerance)
        return []

    def after_make(self, kept):
        log(
            "%s: %s (largest distance %.4g mm)"
            % (self.title, self.count_text(), self.deviation or 0.0)
        )

    def state(self):
        out = super().state()
        out.update(
            {
                "kind": self.kind,
                "sections": len(self.found),
                "fits": [dict(f) for f in self.fits],
                "curves": self.count_text(),
                "deviation": self.deviation,
                "tolerance": self.tolerance,
                "note": self.note,
            }
        )
        return out


class FitPanel(ToolPanel):
    """Fit Curve Type, the section lines picked, the tolerance and what came out."""

    TITLE = "FIT CURVES TO MESH SECTION"
    NAME = "Fission180FitSectionPanel"

    def build(self):
        from .taskui import DistanceField

        tool = self.tool
        self.kind = QtWidgets.QComboBox()
        self.kind.setObjectName("Fission180FitSectionType")
        self.kind.addItems(list(fit.TYPES))
        self.kind.setCurrentText(tool.kind)
        self.kind.setToolTip(
            "Lines and Arcs, Closed Spline, Circle and Ellipse: click a section line. "
            "Line, Arc and Open Spline: click where the piece starts and where it ends"
        )
        self.kind.currentTextChanged.connect(lambda text: self._guarded(tool.set_kind, text))
        self.form.addRow("Fit Curve Type", self.kind)
        self.lines, self.clear, _row = self.selector(
            "Section Lines",
            "Fission180FitSectionLines",
            "Click the green lines where the plane cuts the mesh",
            lambda: None,
            tool.remove_last,
        )
        self.lines.setStyleSheet(_ACTIVE)
        self.clear.setToolTip("Drop the last one")
        self.all = QtWidgets.QPushButton("All Sections")
        self.all.setObjectName("Fission180FitSectionAll")
        self.all.setToolTip("Fit every section line of the sketch with this type")
        self.all.clicked.connect(lambda *_: self._later(tool.all_sections))
        self.other = QtWidgets.QPushButton("Other Way")
        self.other.setObjectName("Fission180FitSectionOther")
        self.other.setToolTip("The last piece the other way round the section line")
        self.other.clicked.connect(lambda *_: self._later(tool.other_way))
        self.form.addRow("", self.all)
        self.form.addRow("", self.other)
        self.tolerance = DistanceField(tool.tolerance, on_change=self._typed)
        self.tolerance.widget.setObjectName("Fission180FitSectionTolerance")
        self.tolerance.widget.setToolTip(
            "How far a curve may be from the section line: more gives fewer, smoother curves"
        )
        self.form.addRow("Fit Tolerance", self.tolerance.widget)
        self.off = QtWidgets.QLabel("")
        self.off.setObjectName("Fission180FitSectionDeviation")
        self.form.addRow("Max Deviation", self.off)

    def _typed(self, value):
        try:
            if self.tolerance.widget.hasFocus():
                self.tool.set_tolerance(value)
        except Exception as exc:
            warn("%s: %s" % (self.tool.title, exc))

    def type_into(self, event):
        return self.send_key(self.tolerance.widget, event)

    def refresh(self):
        try:
            tool = self.tool
            count = len(tool.fits)
            self.lines.setText("%d selected" % count if count else "Select")
            self.clear.setVisible(bool(count))
            self.all.setVisible(not tool.pieces())
            self.other.setVisible(tool.pieces())
            self.other.setEnabled(bool(count) and tool.fits[-1]["kind"] in fit.PIECES)
            if not self.tolerance.widget.hasFocus():
                self.tolerance.set_value(tool.tolerance)
            self.off.setText("%.3g mm" % tool.deviation if tool.deviation is not None else "")
            text = tool.note or tool.count_text()
            self.message.setText(text)
            self.message.setVisible(bool(text))
            self.ok.setEnabled(bool(count) and bool(tool.results))
        except RuntimeError:
            pass  # the panel went with FreeCAD's sketch panel
        except Exception as exc:
            warn("%s panel: %s" % (self.tool.title, exc))

