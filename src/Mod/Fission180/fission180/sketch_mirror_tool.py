# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's sketch Mirror (SKETCH > CREATE > Mirror) with Fusion's MIRROR panel, on Fission
180's own sketch handler (sketch_draw.DrawTool). Luca, 2026-11-04: "mirror is just wrong. it
should have a dialog box ... clicking on the thing you want to mirror, pressing enter, and
then clicking your axis of symetry? thats not fusion at all."

Fusion (Autodesk help "Mirror sketch geometry"): the MIRROR panel has Objects (the curves to
mirror, active first) and Mirror Line (the line to mirror about); click Mirror Line's Select,
pick the line, OK. The copies are tied to the originals by Symmetry constraints.

Here:
- Objects is active first: clicks on the sketch's curves pick them (a click on a picked one
  drops it; yellow = picked, the curve under the pointer lights up). A box dragged from empty
  space picks many (Luca, 2026-11-05: "there is no way to select a whole sketch while in the
  mirror tool"): left to right what is fully inside, right to left what it touches; Shift
  adds, Ctrl toggles, as the sketch's own box. Curves selected before
  the command are the Objects, and Mirror Line is then active (Guess: one click less;
  Fusion's order otherwise).
- Mirror Line's Select (in the panel) makes it active: a click on a line of the sketch
  (construction too), a sketch axis or a projected line sets it. Objects' Select goes back.
- While both are set, the mirrored copies show where they will be.
- OK, Enter or OK in the right-click menu makes them, one undo step "Mirror": FreeCAD's
  mirror (SketchObject.addSymmetric; a spline's control points come along), the copies'
  corners joined as the originals', and Symmetric constraints about the line between each
  original and its copy (Equal for circles and arcs), the same pairs FreeCAD makes when it
  adds symmetry constraints; one that would be redundant is left out. A curve whose mirror
  image is in the sketch already (itself, or its counterpart) gets no copy: it is tied
  symmetric to that curve (sketch_mirror_link: what the solver takes, a level line's
  Horizontal giving way to a Symmetric where nothing else fits), and the note by the pointer
  says what was tied. Cancel or Esc makes nothing.
- The mirror stays a mirror: OK keeps it with the sketch (sketch_pattern_record, kind
  "mirror": the Objects, the Mirror Line and each copy, by geometry id); its glyph on the
  mirror line (sketch_pattern_glyphs), double-clicked, or Edit Pattern in the right-click
  menu, starts this tool on it again (`edit`). OK then updates it in one undo step
  (_rebuild): the copies of Objects that stay keep their curves when the line is the same;
  an Object taken out loses its copy (or its ties to the curve there); one put in gets one;
  another Mirror Line makes every copy again. (**Guess**: Fusion's help names no edit of a
  sketch Mirror; it is kept the same way as the patterns.)
The maths: sketch_mirror_core (unit tested). Never lets an exception out of an event handler.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from . import log, sketch_panel_buttons, theme, ui_icon, warn
from . import sketch_draw as draw
from . import sketch_mirror_core as core
from . import sketch_mirror_link as mirror_link
from . import sketch_solved
from .sketch_pattern_ties import _half_circle
from .compat import QtCore, QtWidgets
from .i18n import tr

OBJECTS, LINE = "objects", "line"
LINE_TYPE = "Part::GeomLineSegment"


def _type(sketch, geo):
    try:
        from .sketch_build import geometry

        if geo in (-1, -2):
            return LINE_TYPE  # the sketch's axes
        return geometry(sketch, geo).TypeId
    except Exception:
        return ""


def _ends(sketch, geo):
    """The two points (2D) the mirror line runs through."""
    if geo == -1:
        return (0.0, 0.0), (1.0, 0.0)
    if geo == -2:
        return (0.0, 0.0), (0.0, 1.0)
    from .sketch_build import geometry

    g = geometry(sketch, geo)
    return (g.StartPoint.x, g.StartPoint.y), (g.EndPoint.x, g.EndPoint.y)


class SketchMirror(draw.DrawTool):
    title = tr("Mirror")
    command = "Fission180_SketchMirror"
    repeat = False  # Fusion's Mirror ends with OK
    snap_dot = False  # it picks curves: they light up instead

    def __init__(self, session, edit=None):
        super().__init__(session)
        self.edit = None  # {"index", "record"}: the mirror being edited
        self.objects = []  # the curves to mirror (geometry indices), in pick order
        self.mirror_line = None  # the line's geometry index (-1 / -2: the axes)
        self.field = OBJECTS  # which selection the clicks go to
        self.hover = None
        self.panel = None
        self.made = []
        self.landed = {}  # {curve picked: the curve its mirror image is} (no copy of it)
        self.linked = None  # what tying those did (sketch_mirror_link.Linked)
        self.pairs = []  # (original, copy) of what the last build made
        if edit is not None:
            self._load(*edit)

    def _load(self, index, record):
        """Start from the mirror `record`: its Objects and Mirror Line; OK updates it."""
        from . import sketch_pattern_record as records

        found = records.resolve(self.sketch, record)
        self.objects = [g for g in found["objects"] if g is not None]
        self.mirror_line = records.resolve_ref(self.sketch, record.get("line"))
        self.edit = {"index": None if index is None else int(index), "record": record}
        self.field = OBJECTS
        log("Mirror: editing mirror %s (%d curve(s))"
            % ("?" if index is None else index + 1, len(self.objects)))

    # -- life cycle ------------------------------------------------------------------------
    def start(self):
        super().start()
        try:
            self.panel = MirrorPanel(self)
        except Exception as exc:
            warn("Mirror: %s" % exc)
            self.panel = None

    def stop(self):
        panel, self.panel = self.panel, None
        if panel is not None:
            panel.close_box()
        super().stop()

    def undone(self):
        """Ctrl+Z / Ctrl+Y while the tool runs: picks of curves that are gone are dropped."""
        self._geometry = None
        count = len(self.sketch.Geometry)
        self.objects = [g for g in self.objects if 0 <= g < count]
        if self.mirror_line is not None and self.mirror_line >= count:
            self.mirror_line = None
        self._changed()

    def steps(self):
        return 1

    def fields(self):
        return []

    def prompt(self):
        if self.field == OBJECTS:
            if not self.objects:
                return tr("click the curves to mirror; then Mirror Line in the panel.")
            if self.mirror_line is None:
                return tr("click more curves, or Mirror Line's Select in the panel, then the line.")
            return tr("OK or Enter makes the mirror.")
        if self.mirror_line is None:
            return tr("click the line to mirror about (a line, an axis or a projected line).")
        return tr("OK or Enter makes the mirror; click another line to change it.")

    def ready(self):
        return bool(self.objects) and self.mirror_line is not None

    # -- what can be picked ---------------------------------------------------------------
    def _helpers(self, geometry=None):
        """The sketch's helper curves (sketch_build.internal_geometry). With `geometry` (the
        picking lists being searched) kept with it, as _CurveTool.own_curve does: the lists
        are made again on every change of the sketch, so this is read once, not every move."""
        from .sketch_build import internal_geometry

        if geometry is None:
            return internal_geometry(self.sketch)
        cached = getattr(self, "_helpers_kept", None)
        if cached is None or cached[0] is not geometry:
            cached = self._helpers_kept = (geometry, internal_geometry(self.sketch))
        return cached[1]

    def _object_at(self, raw):
        """A curve of the sketch under the pointer that can be mirrored (its own, not a
        helper such as a spline's control circle), or None."""
        tol = draw.pick_pixels() * self._px()
        helpers = self._helpers(self.geometry())
        best = None
        for geo, curve in self.geometry().hits:
            if geo < 0 or geo in helpers:
                continue
            if not draw.icore.near_curve(raw, curve, tol):
                continue
            d = draw.icore.curve_distance(raw, curve)
            if best is None or d < best[1]:
                best = (geo, d)
        return best[0] if best else None

    def _line_at(self, raw):
        """A line under the pointer to mirror about: the sketch's (construction too), an
        axis, a projected line."""
        hit = self.geometry().curve_at(raw, draw.pick_pixels() * self._px(), kinds=(LINE_TYPE,))
        if hit is not None:
            return hit[0]
        # the axes have no TypeId in the sketch's list: by their own test
        for axis in (-1, -2):
            for geo, curve in self.geometry().hits:
                if geo == axis and draw.icore.near_curve(raw, curve, draw.pick_pixels() * self._px()):
                    return axis
        return None

    def _at(self, raw):
        return self._object_at(raw) if self.field == OBJECTS else self._line_at(raw)

    # -- picks ---------------------------------------------------------------------------------
    def set_field(self, name):
        self.field = name
        self.hover = None
        self._changed()

    def toggle(self, geo):
        if geo in self.objects:
            self.objects = [g for g in self.objects if g != geo]
        else:
            self.objects.append(geo)
        self._changed()

    def set_line(self, geo):
        if _type(self.sketch, geo) != LINE_TYPE:
            self.say(tr("pick a line to mirror about (a line, an axis or a projected line)."))
            return
        self.mirror_line = geo
        if geo in self.objects:  # a line is not mirrored about itself
            self.objects = [g for g in self.objects if g != geo]
        self._changed()

    def clear_objects(self):
        self.objects = []
        self.set_field(OBJECTS)

    def clear_line(self):
        self.mirror_line = None
        self._changed()

    def use_selection(self, selection):
        """Curves selected before the command are the Objects; Mirror Line goes next (not
        when a mirror is edited: its own are)."""
        if getattr(self, "edit", None) is not None:
            try:
                Gui.Selection.clearSelection()
            except Exception:
                pass
            self._changed()
            return
        helpers = self._helpers()
        picked = []
        for geo, pos in selection:
            if pos == 0 and geo >= 0 and geo not in helpers and geo not in picked:
                picked.append(geo)
        if not picked:
            return
        self.objects = picked
        self.field = LINE
        try:
            Gui.Selection.clearSelection()  # the picks show in the tool's own colour
        except Exception:
            pass
        self._changed()

    def _changed(self):
        self._show()
        self._tell()
        if self.panel is not None:
            self.panel.refresh()

    # -- the mouse -------------------------------------------------------------------------------
    def moved(self, snap):
        hit = self._at(snap.raw)
        if hit != self.hover:
            self.hover = hit
            self._show()

    BOX_PIXELS = 4  # a drag further than this from a press on empty space is a box

    def pressed(self, snap, view):
        self._press_hit = self._at(snap.raw)
        self._box = None
        if self.field == OBJECTS and self._press_hit is None and self.press_pos is not None:
            # a press on empty space: a box may follow (Fusion's window / crossing)
            self._box = {"start": (self.press_pos.x(), self.press_pos.y()), "end": None, "view": view}

    def dragged(self, snap, view):
        box = getattr(self, "_box", None)
        if box is not None and view is not None and self.drag_pixels > self.BOX_PIXELS:
            end = _widget_pos(view)
            box["end"], box["view"] = end, view
            self._show_box(box)
            return
        self.moved(snap)

    def _show_box(self, box):
        """The box being dragged, dashed (as on the part)."""
        view = box["view"]
        (x0, y0), (x1, y1) = box["start"], box["end"]
        corners = []
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)):
            p = view._to_sketch(view._coin(x, y))
            if p is None:
                return
            corners.append(p)
        try:
            self.preview.show(
                curves=self.mirrored(),
                picked=[p for p in (draw.curve_points(self.sketch, g) for g in self.objects) if p],
                guides=[corners],
            )
        except Exception as exc:
            warn("Mirror: %s" % exc)

    def _box_pick(self, box):
        """The curves the box takes (sketch_mirror_core.boxed), with Fusion's keys: plain
        replaces the Objects, Shift adds, Ctrl toggles (sketch_select_core.box_plan)."""
        from . import sketch_select_core

        view = box["view"]
        helpers = self._helpers()
        polylines = {}
        for geo, _curve in self.geometry().hits:
            if geo < 0 or geo in helpers:
                continue
            pts = draw.curve_points(self.sketch, geo)
            pixels = []
            for p in pts:
                at = view.pixel_for(p)
                pixels.append((at.x(), at.y()) if at is not None else None)
            polylines[geo] = pixels
        taken = [g for g in core.boxed(polylines, box["start"], box["end"]) if g != self.mirror_line]
        mods = QtWidgets.QApplication.keyboardModifiers()
        plan = sketch_select_core.box_plan(
            bool(mods & QtCore.Qt.ShiftModifier), bool(mods & QtCore.Qt.ControlModifier)
        )
        if plan == "replace":
            self.objects = taken
        elif plan == "add":
            self.objects = self.objects + [g for g in taken if g not in self.objects]
        else:
            self.objects = sketch_select_core.toggled(self.objects, taken)
        log("Mirror: the box took %d curve(s) (%s)" % (len(taken), plan))
        self._changed()

    def released(self, press_snap, snap, moved):
        box, self._box = getattr(self, "_box", None), None
        if box is not None and box.get("end") is not None:
            self._press_hit = None
            try:
                self._box_pick(box)
            except Exception as exc:
                warn("Mirror: %s" % exc)
            return
        hit = getattr(self, "_press_hit", None)
        self._press_hit = None
        if hit is None:
            if self.field == OBJECTS:
                self.say(tr("click a curve of the sketch to mirror it."))
            else:
                self.say(tr("click a line, an axis or a projected line to mirror about."))
            return
        if self.field == OBJECTS:
            self.toggle(hit)
        else:
            self.set_line(hit)

    # -- keys ------------------------------------------------------------------------------------
    def enter(self):
        """Enter: OK when Objects and Mirror Line are set (else the sketch's Enter)."""
        if not self.ready():
            if self.objects and self.mirror_line is None:
                self.say(tr("pick the mirror line first: Mirror Line's Select in the panel."))
                return True
            return False
        self.accept()
        return True

    def on_finish(self):
        """OK in the right-click menu (or Finish Sketch): made, if it can be."""
        if self.ready():
            self.accept()

    # -- the preview ---------------------------------------------------------------------------
    def mirrored(self):
        """Polylines of the copies, where they will be."""
        if not self.ready():
            return []
        try:
            a, b = _ends(self.sketch, self.mirror_line)
        except Exception:
            return []
        out = []
        for geo in self.objects:
            points = draw.curve_points(self.sketch, geo)
            if points:
                out.append(core.reflect_all(points, a, b))
        return out

    def _show(self):
        try:
            sketch = self.sketch
            picked = [draw.curve_points(sketch, g) for g in self.objects]
            if self.mirror_line == -1:  # the axes: a long stretch of them
                line = [[(-1000.0, 0.0), (1000.0, 0.0)]]
            elif self.mirror_line == -2:
                line = [[(0.0, -1000.0), (0.0, 1000.0)]]
            elif self.mirror_line is not None:
                line = [draw.curve_points(sketch, self.mirror_line)]
            else:
                line = []
            hover = [draw.curve_points(sketch, self.hover)] if self.hover is not None else []
            drops = self.field == OBJECTS and self.hover in self.objects
            self.preview.show(
                curves=self.mirrored(),
                picked=[p for p in picked + line if p],
                marks=[p for p in hover if p] if not drops else [],
                remove=[p for p in hover if p] if drops else [],
            )
        except Exception as exc:
            warn("Mirror: %s" % exc)

    # -- making it -------------------------------------------------------------------------------
    def accept(self):
        if not self.objects:
            self.say(tr("click the curves to mirror first."))
            return
        if self.mirror_line is None:
            self.say(tr("pick the mirror line: Mirror Line's Select in the panel, then the line."))
            return
        self.make()  # one undo step; ends the tool when it worked
        if self.active:
            self.say(tr("the sketch did not take the mirror (the report says why)."))

    def build(self, construction):
        """Mirror the Objects (the mirror kept with the sketch to be edited later); editing a
        mirror, update it instead (_rebuild)."""
        if getattr(self, "edit", None) is not None:
            return self._rebuild(construction)
        ties = self._mirror(construction)
        self._remember(self.objects, {}, None)
        return ties

    def _remember(self, objects, kept, index):
        """Keep the mirror with the sketch (sketch_pattern_record, kind "mirror"): objects
        (indices), kept {original: copy} from before, plus what this build made / tied."""
        from . import sketch_pattern_record as records

        try:
            sketch = self.sketch
            ids = records.geometry_ids(sketch)
            copy_of = dict(kept)
            copy_of.update({o: c for o, c in self.pairs if o in objects})
            copy_of.update({o: t for o, t in (self.landed or {}).items() if o in objects})
            line = records.ref_of(sketch, self.mirror_line)
            record = {
                "kind": "mirror",
                "objects": [ids[g] for g in objects],
                "values": {},
                "suppressed": [],
                "line": line,
                "landed": [ids[o] for o in (self.landed or {}) if o in objects]
                + [ids[o] for o in kept if o in getattr(self, "_kept_landed", ())],
                "instances": [[0, [ids[copy_of[g]] if g in copy_of else None for g in objects]]],
                "spokes": [],
            }
            records.save(sketch, record, index)
            log("Mirror: kept with the sketch (%d curve(s))" % len(objects))
        except Exception as exc:
            warn("Mirror: the mirror cannot be edited later: %s" % exc)

    def _rebuild(self, construction):
        """OK on an edited mirror, one undo step: the copies of Objects that stay keep their
        curves (the Mirror Line the same); an Object taken out loses its copy, or its ties
        to the curve its image was already; one put in is mirrored; another Mirror Line
        makes every copy again."""
        from . import sketch_pattern_record as records

        sketch = self.sketch
        index, record = self.edit["index"], self.edit["record"]
        found = records.resolve(sketch, record)
        old_ids = [int(i) for i in record.get("objects", [])]
        old_copies = (found["instances"].get(0) or [None] * len(old_ids))
        landed = {int(i) for i in record.get("landed", [])}
        same_line = records.resolve_ref(sketch, record.get("line")) == self.mirror_line
        ids = records.geometry_ids(sketch)
        objects = [g for g in self.objects if 0 <= g < len(ids)]
        new_ids = [ids[g] for g in objects]
        by_id = records.index_by_id(sketch)
        keep, gone, unlink = {}, [], []
        for oid, copy in zip(old_ids, old_copies):
            if copy is None:
                continue
            original = by_id.get(oid)
            if oid in new_ids and same_line:
                keep[oid] = ids[copy]
            elif oid in landed:
                if original is not None:
                    unlink.append((original, copy))
            else:
                gone.append(copy)
        line_ref = records.ref_of(sketch, self.mirror_line)
        doomed = []
        for i, c in enumerate(sketch.Constraints):
            named = {c.First, c.Second, c.Third}
            if any(o in named and t in named for o, t in unlink if o != t):
                doomed.append(i)
        if doomed:
            sketch.delConstraints(doomed, False, True)
        if gone:
            sketch.delGeometries(sorted(set(gone) | mirror_link.legs_of(sketch, gone)), True)
        by_id = records.index_by_id(sketch)
        self.mirror_line = records.resolve_ref(sketch, line_ref)
        objects = [by_id[i] for i in new_ids]
        self._kept_landed = {by_id[o] for o in keep if o in landed}
        self.objects = [by_id[i] for i in new_ids if i not in keep]
        ties = self._mirror(construction) if self.objects else []
        kept = {by_id[o]: by_id[c] for o, c in keep.items()}
        self.objects = objects
        self._remember(objects, kept, index)
        log("Mirror: edited (%d copies kept, %d curve(s) deleted, %d mirrored)"
            % (len(keep), len(gone), len(self.pairs)))
        return ties

    def _mirror(self, construction):
        import Sketcher

        sketch = self.sketch
        line = self.mirror_line
        a, b = _ends(sketch, line)
        helpers = {}  # a spline's / an ellipse's helper curves come along with it
        for c in sketch.Constraints:
            if c.Type == "InternalAlignment" and c.Second in self.objects:
                helpers.setdefault(c.Second, []).append(c.First)
        ids = []
        for geo in self.objects:
            ids.append(geo)
            ids += [h for h in helpers.get(geo, []) if h not in ids]
        aligned = {h for hs in helpers.values() for h in hs}
        # a curve whose mirror image is there already (itself: a line across the mirror line;
        # its counterpart, mirrored or drawn before) gets no copy, so no twin: it is tied to
        # that curve instead (Luca's sketch, 2026-12-15: every curve mirrored twice over)
        landed = self._landed(a, b, helpers, aligned)
        ids = [g for g in ids if g not in landed]
        count = len(sketch.Geometry)
        before = len(sketch.Constraints)
        pairs = []
        own = []  # what the copies say among themselves (mirror_link.choose)
        sketch_solved.solve(sketch)  # (mostly known since the step before)
        target = int(sketch.DoF)
        if ids:
            sketch.addSymmetric(ids, line)
            new_ids = list(range(count, len(sketch.Geometry)))
            pairs = self._pairs(ids, new_ids, a, b)
            after = [(c.Type, c.First, c.Second) for c in sketch.Constraints]
            copied = core.copied_constraints(before, after, new_ids)
            own = [
                sketch.Constraints[i]
                for i in copied
                if core.says_itself(self._refs_of(sketch.Constraints[i]), after[i][0], new_ids)
            ]
            if copied:
                sketch.delConstraints(sorted(copied), False, True)  # (at once; what follows solves)
        ties = []
        joined = 0
        links, alternatives = [], []  # ties to the curves there already (sketch_mirror_link)
        for orig, there in landed.items():
            if there == orig:
                links += self._self_specs(orig, a, b)
            elif there != line and sketch.getConstruction(there):
                if not sketch.getConstruction(orig):
                    # a normal copy was asked where a construction curve is: that curve is it
                    sketch.setConstruction(there, False)
        others = [(o, t) for o, t in landed.items() if t != o and t != line]
        for orig, new in pairs + others:
            g, n = sketch.Geometry[orig], sketch.Geometry[new]
            copy = (orig, new) in pairs
            swapped = False
            if hasattr(g, "StartPoint") and hasattr(n, "StartPoint"):
                swapped = core.inverted(
                    (g.StartPoint.x, g.StartPoint.y),
                    (n.StartPoint.x, n.StartPoint.y),
                    (n.EndPoint.x, n.EndPoint.y),
                    a,
                    b,
                )
            for kind, first, fpos, second, spos in core.ties(g.TypeId, orig, new, swapped, orig in aligned):
                if kind == "Equal":
                    if copy:
                        ties.append(Sketcher.Constraint("Equal", first, second))
                    else:
                        links.append(("Equal", first, 0, second, 0))
                    continue
                on_line = self._on_mirror_line(g, fpos, a, b)
                if not copy:
                    # the curve there already: an end on the mirror line is one point with
                    # its image (joined, held on the line), the others Symmetric
                    if on_line:
                        links.append(("Coincident", first, fpos, second, spos))
                        links.append((core.ON_LINE, first, fpos, None, None))
                    else:
                        links.append(("Symmetric", first, fpos, second, spos))
                    continue
                if on_line:
                    # an end ON the mirror line is one point with its mirror image: joined
                    # (the profile closes), before the Symmetric that keeps it on the line
                    # (left out should the point not be free to go there)
                    ties.append(Sketcher.Constraint("Coincident", first, fpos, second, spos))
                    joined += 1
                ties.append(Sketcher.Constraint("Symmetric", first, fpos, second, spos, line))
            if not copy:
                slanted = 1.0
                if g.TypeId == LINE_TYPE:
                    slanted = core.slant(
                        (g.StartPoint.x, g.StartPoint.y), (g.EndPoint.x, g.EndPoint.y), a, b
                    )
                alternatives += core.alternatives(g.TypeId, orig, new, orig in aligned, slanted)
        if pairs and len(pairs) <= mirror_link.MOST_CURVES:
            axes = self._axes_of(pairs)
            turned = set()
            for orig, new in pairs:
                if orig in axes and new in axes:
                    g, n = (sketch.Geometry[axes[k][0]] for k in (orig, new))
                    ends = [(p.x, p.y) for p in (g.StartPoint, n.StartPoint, n.EndPoint)]
                    if core.inverted(ends[0], ends[1], ends[2], a, b):
                        turned.add(orig)
            joined = {g for c in own for g in self._refs_of(c)}
            kinds = [(sketch.Geometry[o].TypeId, o, n) for o, n in pairs]
            more = [mirror_link._con(s, line) for s in core.full_ties(kinds, axes, turned, joined)]
            ties = mirror_link.choose(sketch, ties, own, more, target)
            halves = [(o, n) for o, n in pairs if _half_circle(sketch.Geometry, o) is not None]
            if halves:
                ties, lines = mirror_link.hold_half_circles(sketch, line, halves, ties, target)
                if lines and getattr(self, "session", None) is not None:
                    from . import sketch_helpers

                    sketch_helpers.made(self.session)
        self.made = [n for _o, n in pairs]
        self.pairs = list(pairs)
        self.landed = dict(landed)
        self.joined = joined
        self.linked = None
        if landed:
            # tied one by one, each only when the solver takes it (no redundant constraint),
            # with what stands in for a Symmetric that says a level line is level twice
            self.linked = mirror_link.link(sketch, line, links, alternatives)
            log(
                "Mirror: %d curve(s) already had their mirror image (no copy, tied to it): %s; "
                "%s (degrees of freedom %s -> %s, %s with every tie)"
                % (
                    len(landed),
                    ", ".join("%d" % (g + 1) for g in sorted(landed)),
                    self.linked.words(),
                    self.linked.before,
                    self.linked.after,
                    self.linked.target,
                )
            )
        return ties

    @staticmethod
    def _refs_of(c):
        return [g for g in (c.First, c.Second, c.Third) if g != -2000]

    def _axes_of(self, pairs):
        """{an ellipse's index: (its long axis line, its short one)} of the ellipses in
        `pairs` and their copies that show both."""
        from . import sketch_draw_helpers as dh

        out = {}
        for geo in {g for pair in pairs for g in pair}:
            if self.sketch.Geometry[geo].TypeId in core.ELLIPSES:
                roles = dh.aligned_to(self.sketch, geo)
                axes = [roles.get(r) for r in ("EllipseMajorDiameter", "EllipseMinorDiameter")]
                if all(axes):
                    out[geo] = (axes[0][0], axes[1][0])
        return out

    def landed_note(self, numbers=False):
        """What became of the curves whose mirror image was there already, in words
        ("" when there were none): with the curve numbers (as the AI's get_sketch gives
        them, from 0) for the AI, without them for the pointer."""
        landed = getattr(self, "landed", None) or {}
        if not landed:
            return ""
        linked = getattr(self, "linked", None)
        words = linked.words() if linked is not None else tr("nothing to tie")
        return core.landed_text(landed, words, numbers)

    def _landed(self, a, b, helpers, aligned):
        """{curve picked: the curve its mirror image lands on (itself when it is its own
        image)} for the picked lines, arcs, circles and points whose image is in the sketch
        already (sketch_mirror_core.twin_of)."""
        sketch = self.sketch
        shapes = {}
        for i, g in enumerate(sketch.Geometry):
            shape = _shape(g)
            if shape is not None:
                shapes[i] = shape
        out = {}
        for geo in self.objects:
            if geo in helpers or geo in aligned or geo not in shapes:
                continue
            image = core.reflect_shape(shapes[geo], a, b)
            if core.same_shape(image, shapes[geo]):
                out[geo] = geo
                continue
            there = core.twin_of(shapes[geo], a, b, {k: v for k, v in shapes.items() if k != geo})
            if there is not None:
                out[geo] = there
        return out

    def _self_specs(self, geo, a, b):
        """The ties (sketch_mirror_link specs) that keep a curve that is its own mirror
        image symmetric about the line (left out when the sketch says so already)."""
        g = self.sketch.Geometry[geo]
        along = False
        if g.TypeId == LINE_TYPE:
            start = core.reflect((g.StartPoint.x, g.StartPoint.y), a, b)
            along = math.hypot(start[0] - g.StartPoint.x, start[1] - g.StartPoint.y) <= 1e-6
        return list(core.self_ties(g.TypeId, geo, along))

    def _on_mirror_line(self, g, pos, a, b):
        """The end `pos` of the original curve g lies on the mirror line a-b. (Not one of a line
        that runs along it, both ends as near: joined to its copy, that lay on the original.)"""
        try:
            if pos == core.START:
                p = g.StartPoint
            elif pos == core.END:
                p = g.EndPoint
            else:
                return False
            length = g.length() if hasattr(g, "length") else 1.0
            near = core.on_line_tolerance(length)
            if core.line_distance((p.x, p.y), a, b) > near:
                return False
            other = g.EndPoint if pos == core.START else g.StartPoint
            beside = g.TypeId == LINE_TYPE and (
                core.line_distance((other.x, other.y), a, b) <= near
            )
            return not beside
        except Exception:
            return False

    def _pairs(self, ids, new_ids, a, b):
        """(original, copy) for each curve mirrored: in order when FreeCAD made one copy
        per curve, else matched by where the copy is."""
        sketch = self.sketch
        if len(ids) == len(new_ids):
            return list(zip(ids, new_ids))
        out, free = [], list(new_ids)
        for orig in ids:
            want = _marker(sketch.Geometry[orig])
            if want is None:
                continue
            want = core.reflect(want, a, b)
            for new in free:
                g = sketch.Geometry[new]
                if g.TypeId != sketch.Geometry[orig].TypeId:
                    continue
                for p in _markers(g):
                    if (p[0] - want[0]) ** 2 + (p[1] - want[1]) ** 2 < 1e-12:
                        out.append((orig, new))
                        free.remove(new)
                        break
                else:
                    continue
                break
        return out

    def after_make(self, kept):
        log(
            "Mirror: %d curve(s) mirrored about %s (%d tie(s): %s)"
            % (
                len(self.objects),
                {-1: "the X axis", -2: "the Y axis"}.get(self.mirror_line, "curve %s" % self.mirror_line),
                len(kept),
                ", ".join(sorted({c.Type for c in kept})) or "none",
            )
        )
        try:
            note = self.landed_note()
            if note:
                # what was tied to the curves there already (or that nothing could be)
                from .sketch_fillet_tool import tell_later

                tell_later(tr("Mirror: {note}", note=note))
        except Exception as exc:
            warn("Mirror: %s" % exc)

    def state(self):
        out = super().state()
        out.update(
            {"objects": list(self.objects), "mirror_line": self.mirror_line, "field": self.field,
             "made": list(self.made), "landed": dict(self.landed),
             "linked": self.linked.words() if self.linked is not None else None}
        )
        return out


def _shape(g):
    """sketch_mirror_core.shape_of for a line, arc, circle or point of the sketch, else None."""
    kind = g.TypeId
    try:
        if kind == LINE_TYPE:
            ends = [(g.StartPoint.x, g.StartPoint.y), (g.EndPoint.x, g.EndPoint.y)]
            return core.shape_of(kind, ends)
        if kind == "Part::GeomArcOfCircle":
            m = g.value((g.FirstParameter + g.LastParameter) / 2.0)
            return core.shape_of(
                kind,
                [(g.StartPoint.x, g.StartPoint.y), (g.EndPoint.x, g.EndPoint.y)],
                (g.Center.x, g.Center.y),
                g.Radius,
                (m.x, m.y),
            )
        if kind == "Part::GeomCircle":
            return core.shape_of(kind, (), (g.Center.x, g.Center.y), g.Radius)
        if kind == "Part::GeomPoint":
            return core.shape_of(kind, [(g.X, g.Y)])
    except Exception:
        return None
    return None


def _widget_pos(view):
    """The widget pixel of the event a _ViewMap was made for."""
    return (view.coin[0] / view.ratio, view.height - 1 - view.coin[1] / view.ratio)


def _marker(g):
    pts = _markers(g)
    return pts[0] if pts else None


def _markers(g):
    """Points that tell a curve's copy: its ends (either order), else its centre."""
    try:
        if hasattr(g, "StartPoint"):
            return [(g.StartPoint.x, g.StartPoint.y), (g.EndPoint.x, g.EndPoint.y)]
        if hasattr(g, "Center"):
            return [(g.Center.x, g.Center.y)]
        if g.TypeId == "Part::GeomPoint":
            return [(g.X, g.Y)]
    except Exception:
        pass
    return []


# -- the MIRROR panel -----------------------------------------------------------------------------
class MirrorPanel(theme.OwnBackground, QtWidgets.QFrame):
    """Fusion's MIRROR panel at the top of the sketch panel: Objects (how many are picked,
    x to clear), Mirror Line (picked or not, x to clear), OK (greyed until both are set),
    Cancel. The selection being filled is blue. Its buttons never take the keyboard."""

    def __init__(self, tool):
        from . import sketch_palette

        panel = sketch_palette.sketch_panel()
        if panel is None or panel.layout() is None:
            raise RuntimeError("the sketch panel is not there: no MIRROR panel")  # no-tr
        super().__init__(panel)
        self.tool = tool
        self.setObjectName("Fission180MirrorPanel")
        self.setStyleSheet(
            sketch_palette.STYLE.replace("Fission180SketchPalette", self.objectName()) + _BUTTONS
        )
        layout = QtWidgets.QFormLayout(self)
        title = QtWidgets.QLabel(tr("MIRROR"))
        title.setProperty("role", "title")
        layout.addRow(title)
        self.objects, self.clear_objects = self._selector(
            layout,
            tr("Objects"),
            "Fission180MirrorObjects",
            tr("Click the curves to mirror; a click on a picked curve drops it"),
            lambda: tool.set_field(OBJECTS),
            tool.clear_objects,
        )
        self.line, self.clear_line = self._selector(
            layout,
            tr("Mirror Line"),
            "Fission180MirrorLine",
            tr("Click here, then the line to mirror about (a line, an axis or a projected line)"),
            lambda: tool.set_field(LINE),
            tool.clear_line,
        )
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180MirrorMessage")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #9fd2ff;")
        layout.addRow(self.message)
        self.ok = QtWidgets.QPushButton(tr("OK"))
        self.ok.setObjectName("Fission180MirrorOK")
        self.ok.clicked.connect(lambda *_: self._later(self.tool.accept))
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180MirrorCancel")
        cancel.clicked.connect(lambda *_: self._later(self.tool.stop))
        buttons = sketch_panel_buttons.box(self.ok, cancel)
        layout.addRow(buttons)
        for widget in self.findChildren(QtWidgets.QAbstractButton):
            widget.setFocusPolicy(QtCore.Qt.NoFocus)
        panel.layout().insertWidget(0, self)
        self.show()
        # OK / Cancel above the Tasks panel's scroll area, always in sight (a phone's window)
        sketch_panel_buttons.float_buttons(self, buttons)
        self.refresh()

    def _selector(self, layout, label, name, tip, activate, clear):
        row = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(4)
        button = QtWidgets.QPushButton(tr("Select"))
        button.setIcon(ui_icon("select"))
        button.setObjectName(name)
        button.setToolTip(tip)
        button.clicked.connect(lambda *_: self._later(activate))
        drop = QtWidgets.QToolButton()
        drop.setObjectName(name + "Clear")
        drop.setIcon(ui_icon("panel_close"))
        drop.setToolTip(tr("Drop the selection"))
        drop.clicked.connect(lambda *_: self._later(clear))
        line.addWidget(button, 1)
        line.addWidget(drop)
        layout.addRow(label, row)
        return button, drop

    def refresh(self):
        try:
            tool = self.tool
            count = len(tool.objects)
            self.objects.setText(tr("{count} selected", count=count) if count else tr("Select"))
            self.clear_objects.setVisible(bool(count))
            self.line.setText(tr("1 selected") if tool.mirror_line is not None else tr("Select"))
            self.clear_line.setVisible(tool.mirror_line is not None)
            theme.set_style(self.objects, _ACTIVE if tool.field == OBJECTS else "")
            theme.set_style(self.line, _ACTIVE if tool.field == LINE else "")
            self.ok.setEnabled(tool.ready())
            text = ""
            if count and tool.mirror_line is None and tool.field == OBJECTS:
                text = tr("Next: Mirror Line, then click the line to mirror about.")
            self.message.setText(text)
            self.message.setVisible(bool(text))
        except RuntimeError:
            pass  # the panel went with FreeCAD's sketch panel
        except Exception as exc:
            warn("Mirror panel: %s" % exc)

    def keyPressEvent(self, event):
        try:
            if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                event.accept()
                if not event.isAutoRepeat():
                    self._later(self.tool.accept)
                return
        except Exception as exc:
            warn("Mirror: %s" % exc)
        super().keyPressEvent(event)

    def _later(self, fn):
        """Run after this click is done (OK and Cancel close this panel); the keyboard
        stays with the 3D view."""

        def run():
            try:
                fn()
            except Exception as exc:
                warn("Mirror: %s" % exc)

        QtCore.QTimer.singleShot(0, run)
        try:
            gl = self.tool.session.gl
            if gl is not None and not self.tool.session.closed:
                QtCore.QTimer.singleShot(0, gl.setFocus)
        except Exception:
            pass

    def close_box(self):
        try:
            self.hide()
            self.setParent(None)
            self.deleteLater()
        except Exception:
            pass


_ACTIVE = (
    "QPushButton { background: #1f6fbf; color: white; border: 1px solid #5aa0e6;"  # no-tr
    " padding: 2px 8px; }"
)
_BUTTONS = """
#Fission180MirrorPanel QToolButton { color: #f5f5f5; background: #4a5568;
    border: 1px solid #56606f; border-radius: 2px; padding: 1px 6px; min-width: 18px; }
#Fission180MirrorPanel QToolButton:hover { background: #56647a; }
"""
