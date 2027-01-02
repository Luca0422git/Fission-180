# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Trim, Extend and Break, on Fission 180's own sketch handler (sketch_draw.py).

- Trim (T): the piece under the pointer shows in red; a click removes it back to the
  nearest intersections (FreeCAD's own trim does the cutting, constraints and all); a
  press and drag removes every piece the pointer's path crosses, in one undo step; a
  curve that nothing crosses goes whole (Fusion's help "Trim or extend sketch geometry").
- Extend: hovering shows how far the end nearest the pointer would grow; one click
  extends it to the nearest curve it meets (FreeCAD's own Extend needs two clicks and a
  drag). The new end stays on that curve (PointOnObject).
- Break: the piece between the intersections nearest to the pointer shows; a click
  breaks the curve there into two or three pieces that stay joined (Fusion's
  breakCurve); FreeCAD's own Split cut at the clicked point instead.

The curve maths and the edits are in sketch_build.py. Each click is one undo step.

Each has a small panel at the top of the sketch panel (Luca, 2026-11-10: "all the tools should
have some sort of dialogue box ... and there should be a button to finish that operation"):
what to click, how many pieces were removed / curves extended / broken so far, and Done, which
ends the tool (as Esc, Enter or OK in the right-click menu do). They have no values to type.
"""

from . import log, warn
from . import sketch_solved
from . import transactions
from . import sketch_build as build
from . import sketch_draw as draw
from . import sketch_equal_sides
from . import sketch_infer_core as icore
from . import sketch_split
from . import sketch_trim_core as tcore
from .i18n import tr


class _CurveTool(draw.DrawTool):
    """A tool that works on the sketch curve under the pointer (no points placed), with its
    Done panel (DonePanel)."""

    snap_dot = False  # it picks curves: they light up instead
    panel_title = ""  # the panel's title (TRIM...)
    panel_text = ""  # what to click, in the panel
    done_text = ""  # "Pieces removed: {count}"

    def __init__(self, session):
        super().__init__(session)
        self.panel = None
        self.done = 0  # pieces removed, curves extended or broken since the tool started

    def steps(self):
        return 1

    def start(self):
        super().start()
        try:
            self.panel = done_panel(self)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            self.panel = None

    def stop(self):
        panel, self.panel = self.panel, None
        if panel is not None:
            panel.close_box()
        super().stop()

    def accept(self):
        """Done in the panel: the tool ends (what was done stays: each click was its own undo
        step)."""
        if self.active:
            log("%s: done (%d)" % (self.title, self.done))
            self.finish()

    def counted(self, n):
        self.done += n
        if self.panel is not None:
            self.panel.refresh()

    def own_curve(self, snap):
        """The sketch's own curve under the pointer (not the axes or projected edges:
        those cannot be changed; not a helper of another curve, such as a spline's control
        circles: build.internal_geometry), or None. Of two curves on top of each other, the
        drawn one rather than the construction one. With none under the pointer, one up to
        twice as far away: what the click will do shows before it (a side of a rectangle
        clicked six pixels off was not trimmed: the stranger's spanner, 2026-12-22)."""
        tol = draw.pick_pixels() * self._px()
        found = self._own_curve_within(snap, tol)
        return found if found is not None else self._own_curve_within(snap, 2 * tol)

    def _own_curve_within(self, snap, tol):
        geo = self.geometry()
        cached = getattr(self, "_helpers", None)  # (kept with the geometry: every move)
        if cached is None or cached[0] is not geo:
            cached = self._helpers = (geo, build.internal_geometry(self.sketch))
        helpers = cached[1]  # a spline's control circles...
        best = None
        for index, curve in geo.hits:
            if index < 0 or index in helpers or not icore.near_curve(snap.raw, curve, tol):
                continue
            d = icore.curve_distance(snap.raw, curve)
            if best is not None and d > best[1] + 1e-9:
                continue
            drawn = not self.sketch.getConstruction(index)
            # two curves on top of each other (a construction line along an edge): the drawn
            # one, which is the one seen
            if best is None or d < best[1] - 1e-9 or (drawn and not best[2]):
                best = (index, d, drawn)
        return best[0] if best else None

    def cuts(self, geo):
        """build.intersections(sketch, geo): where the other curves cross curve `geo`, kept
        per curve while the sketch is unchanged (each move over the same curve intersected
        it with every curve again). Kept with the geometry snapshot, as own_curve's helpers,
        and emptied when the sketch changes or an undo / redo comes."""
        geometry = self.geometry()
        kept = getattr(self, "_cuts", None)
        if kept is None or kept[0] is not geometry:
            kept = self._cuts = (geometry, {})
        found = kept[1].get(geo)
        if found is None:
            found = kept[1][geo] = build.intersections(self.sketch, geo)
        return found

    def changed(self):
        self._cuts = None
        super().changed()

    def undone(self):
        self._cuts = None
        super().undone()

    def _edit(self, name, work):
        """Run `work()` in one undo step; dropped when it changed nothing (returns
        False) or failed."""
        doc = self.doc
        sketch = self.sketch
        before = (sketch.GeometryCount, len(sketch.Constraints))
        self._applying = True
        doc.openTransaction(name)
        try:
            changed = work()
            if changed:
                sketch_solved.solve(sketch)
        except Exception as exc:
            transactions.close(doc, abort=True)
            self._applying = False
            try:
                sketch_solved.solve(sketch)
            except Exception:
                pass
            warn("%s: %s" % (self.title, exc))
            return False
        if changed:
            transactions.close(doc)
        else:
            transactions.close(doc, abort=True)
            sketch_solved.solve(sketch)  # (the solver may hold what was just taken back)
        self._applying = False
        self._geometry = None
        if changed:
            log(
                "%s: done (curves %d -> %d, constraints %d -> %d)"
                % (name, before[0], sketch.GeometryCount, before[1], len(sketch.Constraints))
            )
        return bool(changed)


# -- Trim ----------------------------------------------------------------------------------
class Trim(_CurveTool):
    title = tr("Trim")
    command = "Fission180_SketchTrim"
    panel_title = tr("TRIM")
    panel_text = (
        tr("Click the piece of a curve to remove it (it shows red under the pointer), or press "
        "and drag across several pieces.")
    )
    done_text = tr("Pieces removed: {count}")
    DRAG_PIXELS = 4

    def __init__(self, session):
        super().__init__(session)
        self.drag_from = None  # sketch point the drag's path continues from
        self.drag_trimmed = 0
        self.drag_open = False
        self.drag_refused = False  # a drag taken back: its release is not a click

    def prompt(self):
        return tr("click the piece of a curve to remove, or press and drag across several.")

    def moved(self, snap):
        geo = self.own_curve(snap)
        if geo is None:
            self.preview.show()
            return
        try:
            found = build.piece(self.sketch, geo, snap.raw, self.cuts(geo))
        except Exception:
            found = None
        if found is None:
            points = draw.curve_points(self.sketch, geo)  # nothing crosses: it goes whole
        else:
            points = build.piece_points(self.sketch, geo, found[0], found[1])
        self.preview.show(remove=[points])

    def pressed(self, snap, view):
        self.drag_from = snap.raw
        self.drag_trimmed = 0
        self.drag_open = False
        self.drag_refused = False

    def dragged(self, snap, view):
        """Press and drag: every piece the pointer's path crosses goes (Fusion)."""
        if self.drag_from is None:
            return
        start, end = self.drag_from, snap.raw
        if icore.dist(start, end) < 1e-9:
            return
        if not self.drag_open:
            if self.drag_pixels < self.DRAG_PIXELS:
                return  # not a drag yet: a click is still possible
            self.doc.openTransaction("Trim")
            self._applying = True
            self.drag_open = True
        self.drag_from = end
        try:
            self.drag_trimmed += self._trim_crossed(start, end)
        except TrimRefused as exc:
            # the whole drag is taken back: nothing it did stays (one undo step)
            transactions.close(self.doc, abort=True)
            self._applying = False
            self.drag_open = False
            self.drag_trimmed = 0
            self.drag_from = None
            self.drag_refused = True
            self._geometry = None
            sketch_solved.solve(self.sketch)
            self.preview.clear()
            self.say(tr("Trim: {reason}.", reason=str(exc)))
            return
        except Exception as exc:
            warn("Trim: %s" % exc)
        self.preview.show(guides=[[start, end]])

    def _trim_crossed(self, a, b):
        """Trim every piece of the sketch's own curves that the segment a-b crosses.
        Returns how many pieces went."""
        import FreeCAD as App
        import Part

        if icore.dist(a, b) < 1e-9:
            return 0
        path = Part.LineSegment(App.Vector(a[0], a[1], 0), App.Vector(b[0], b[1], 0))
        done = 0
        tried = set()
        for _ in range(20):  # each trim changes the curves: look again
            hit = None
            for geo, curve in build.curves(self.sketch, external=False):
                try:
                    points = path.intersectCC(curve)
                except Exception:
                    continue
                for p in points:
                    mark = (geo, round(p.X, 6), round(p.Y, 6), self.sketch.GeometryCount)
                    if mark not in tried:
                        hit = (geo, p, mark)
                        break
                if hit is not None:
                    break
            if hit is None:
                break
            geo, p, mark = hit
            tried.add(mark)
            before = self.sketch.Geometry[geo]
            count = self.sketch.GeometryCount
            trim_piece(self.sketch, geo, (p.X, p.Y))
            self._geometry = None
            if self.sketch.GeometryCount != count or not _same_curve(before, self.sketch, geo):
                done += 1
        return done

    def released(self, press_snap, snap, moved):
        if self.drag_refused:
            self.drag_refused = False
            return
        if self.drag_open:
            self.drag_open = False
            self._applying = False
            if self.drag_trimmed:
                transactions.close(self.doc)
                sketch_solved.solve(self.sketch)
                log("Trim: %d piece(s) removed by dragging" % self.drag_trimmed)
                self.counted(self.drag_trimmed)
            else:
                transactions.close(self.doc, abort=True)
            self.drag_from = None
            self.preview.clear()
            return
        self.drag_from = None
        geo = self.own_curve(press_snap)
        if geo is None:
            self.say(tr("Trim: click on a curve."))
            return
        point = press_snap.raw
        refused = []

        def work():
            try:
                trim_piece(self.sketch, geo, point)
            except TrimRefused as exc:
                refused.append(str(exc))
                return False  # (taken back; said below: a refusal is no fault in the log)
            return True

        if self._edit("Trim", work):
            self.counted(1)
        if refused:
            self.say(tr("Trim: {reason}.", reason=refused[0]))
        self.preview.clear()

    def stop(self):
        if self.drag_open:
            self.drag_open = False
            try:
                if self.drag_trimmed:
                    transactions.close(self.doc)
                else:
                    transactions.close(self.doc, abort=True)
            except Exception:
                pass
        super().stop()


# -- Extend --------------------------------------------------------------------------------
class Extend(_CurveTool):
    title = tr("Extend")
    command = "Fission180_SketchExtend"
    panel_title = tr("EXTEND")
    panel_text = (
        tr("Click near the end of a line, an arc or a spline: it grows to the next curve it meets "
        "(the growth shows under the pointer).")
    )
    done_text = tr("Curves extended: {count}")

    def prompt(self):
        return tr("click near the end of a line, arc or spline to extend it to the next curve.")

    def plan(self, snap):
        geo = self.own_curve(snap)
        if geo is None:
            return None, None
        try:
            return geo, build.extend_plan(self.sketch, geo, snap.raw)
        except Exception:
            return geo, None

    def moved(self, snap):
        geo, plan = self.plan(snap)
        if plan is None:
            self.preview.show(
                picked=[draw.curve_points(self.sketch, geo)] if geo is not None else []
            )
            return
        pos, point, _other, increment = plan
        g = self.sketch.Geometry[geo]
        if g.TypeId == "Part::GeomLineSegment":
            tip = g.StartPoint if pos == 1 else g.EndPoint
            grown = [[(tip.x, tip.y), point]]
        elif g.TypeId == "Part::GeomBSplineCurve":
            from . import sketch_spline_edit

            grown = [sketch_spline_edit.preview_points(g, pos, increment)]
        else:
            if pos == 2:
                a1, a2 = g.LastParameter, g.LastParameter + increment
            else:
                a1, a2 = g.FirstParameter - increment, g.FirstParameter
            grown = [draw.arc_points((g.Center.x, g.Center.y), g.Radius, a1, a2)]
        self.preview.show(curves=grown, points=[point])

    def released(self, press_snap, snap, moved):
        geo, plan = self.plan(press_snap)
        if geo is None:
            self.say(tr("Extend: click near the end of a line, an arc or a spline."))
            return
        if plan is None:
            self.say(tr("Extend: there is no curve for this end to reach."))
            return
        refused = []

        def work():
            from . import sketch_spline_edit

            try:
                uses = _formula_uses(self.sketch)
                changed = build.extend_curve(self.sketch, geo, plan)
                _refuse_taken(self.sketch, uses)
                return changed
            except (sketch_spline_edit.SplineEditError, TrimRefused) as exc:
                refused.append(str(exc))
                return False

        if self._edit("Extend", work):
            self.counted(1)
        elif refused:
            self.say(tr("Extend: {reason}.", reason=refused[0]))
        self.preview.clear()


# -- Break --------------------------------------------------------------------------------
class Break(_CurveTool):
    title = tr("Break")
    command = "Fission180_SketchBreak"
    panel_title = tr("BREAK")
    panel_text = (
        tr("Click a curve where other curves cross it: it is broken there into pieces that stay "
        "joined (the piece shows under the pointer).")
    )
    done_text = tr("Curves broken: {count}")

    def prompt(self):
        return tr("click a curve where it should be broken (at the curves crossing it).")

    def moved(self, snap):
        geo = self.own_curve(snap)
        if geo is None:
            self.preview.show()
            return
        try:
            found = build.piece(self.sketch, geo, snap.raw, self.cuts(geo))
        except Exception:
            found = None
        if found is None:
            self.preview.show(picked=[draw.curve_points(self.sketch, geo)])
            return
        g = self.sketch.Geometry[geo]
        ends = []
        for t in found[:2]:
            p = g.value(t)
            ends.append((p.x, p.y))
        self.preview.show(
            picked=[build.piece_points(self.sketch, geo, found[0], found[1])], points=ends
        )

    def released(self, press_snap, snap, moved):
        geo = self.own_curve(press_snap)
        if geo is None:
            self.say(tr("Break: click on a curve."))
            return
        point = press_snap.raw
        result = {"cuts": 0}
        refused = []

        def work():
            uses = _formula_uses(self.sketch)
            result["cuts"] = build.break_curve(self.sketch, geo, point)
            try:
                _refuse_taken(self.sketch, uses)
            except TrimRefused as exc:
                refused.append(str(exc))
                return False
            return result["cuts"] > 0

        if not self._edit("Break", work):
            if refused:
                self.say(tr("Break: {reason}.", reason=refused[0]))
                self.preview.clear()
                return
            self.say(tr("Break: nothing crosses this curve here, so there is nowhere to break it."))
        else:
            self.counted(1)
        self.preview.clear()


# -- Trim, exactly ------------------------------------------------------------------------------
# Luca, 2026-11-05: "when i cut the top of the rectangle with the spline connected to it, the
# angles of the spline changed slightly on the right ... IT HAS TO BE ACCURATE". FreeCAD's own
# trim cut the line where a spline's control-point circle crossed it (not at the spline's
# end) and tied what was left of the line to that circle. Lines, arcs and circles are now
# cut with FreeCAD's split at the exact points where real curves cross them, the piece goes,
# and each end left there is joined to the curve that crosses it (Coincident on that curve's
# end when it ends there, else PointOnObject). And every Trim is checked: if any other curve
# moved by more than EXACT, nothing is changed (TrimRefused).
#
# Luca, 2026-12-15: two identical lines lay on one edge (a twin). Trim tied the cut line's new
# end to its twin (a redundant constraint: "Redundant constraints"), FreeCAD's split deleted and
# re-added its Horizontal, and the twin stayed whole, so the trim looked like it did nothing.
# Now (sketch_trim_core): a curve lying along the trimmed one (build.overlaps) never cuts it
# and is never what a new end is tied to; the clicked piece goes from every drawn curve lying
# there (from every construction curve when a construction curve was clicked); a curve cut
# back at one end stays the same curve, keeping its constraints where they are (_cut_back);
# each tie of a new end is kept only when the solver accepts it (_join); and a trim that would
# leave a new redundant or conflicting constraint changes nothing (TrimRefused).
EXACT = 1e-6  # mm
SPLIT_TYPES = ("Part::GeomLineSegment", "Part::GeomArcOfCircle", "Part::GeomCircle")
START, END = 1, 2


class TrimRefused(Exception):
    """The trim would have moved other curves: it is not done."""


def _signature(g):
    """Numbers that fix a curve's place and shape (for "did it move")."""
    if g.TypeId == "Part::GeomPoint":
        return [(g.X, g.Y)]
    out = []
    if hasattr(g, "getPoles"):
        out += [(p.x, p.y) for p in g.getPoles()]
        try:
            out += [(w, 0.0) for w in g.getWeights()]
        except Exception:
            pass
    if hasattr(g, "Center"):
        out.append((g.Center.x, g.Center.y))
    for name in ("Radius", "MajorRadius", "MinorRadius"):
        if hasattr(g, name):
            out.append((getattr(g, name), 0.0))
    try:
        a, b = g.FirstParameter, g.LastParameter
        for k in range(5):
            v = g.value(a + (b - a) * k / 4.0)
            out.append((v.x, v.y))
    except Exception:
        pass
    return out


def snapshot(sketch, skip=()):
    """{tag: (type, signature)} of the sketch's curves but `skip` (FreeCAD keeps a curve's
    tag when other curves are added, split or deleted; a spline's knot points it may make
    anew: moved_curves finds those by place)."""
    out = {}
    for i, g in enumerate(sketch.Geometry):
        if i not in skip:
            out[g.Tag] = (g.TypeId, _signature(g))
    return out


def _same(sig, new, tol):
    return len(new) == len(sig) and all(
        abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol for a, b in zip(sig, new)
    )


def moved_curves(sketch, before, tol=EXACT):
    """How many of the curves in `before` (snapshot) are no longer exactly where they were
    (moved, changed or gone). A curve FreeCAD made anew (a new tag) counts as the same
    when one of the same type is exactly where it was."""
    now = {g.Tag: g for g in sketch.Geometry}
    fresh = [g for tag, g in now.items() if tag not in before]
    count = 0
    for tag, (kind, sig) in before.items():
        g = now.get(tag)
        if g is not None:
            if not _same(sig, _signature(g), tol):
                count += 1
            continue
        match = None
        for k, other in enumerate(fresh):
            if other.TypeId == kind and _same(sig, _signature(other), tol):
                match = k
                break
        if match is None:
            count += 1
        else:
            fresh.pop(match)
    return count


def _ends(g):
    """[(pos, point)] of a curve's own ends (none for a closed curve)."""
    if build._is_closed(g) or not hasattr(g, "StartPoint"):
        return []
    return [(START, g.StartPoint), (END, g.EndPoint)]


def _on(g, p, tol):
    try:
        return (g.value(g.parameter(p)) - p).Length < tol
    except Exception:
        return False


def twins(sketch, geo, point, tol=EXACT):
    """The other lines / arcs / circles lying along curve `geo` where `point` is
    (build.overlaps: an identical twin, a collinear line sharing that stretch), of the same
    kind (drawn or construction). The clicked piece goes from them too, so the edge the user
    sees is trimmed (Luca, 2026-12-15: the twin stayed whole and the trim looked like it did
    nothing). A construction line along a drawn edge is no twin: it stays."""
    import FreeCAD as App

    g = sketch.Geometry[geo]
    if g.TypeId not in SPLIT_TYPES:
        return []
    try:
        at = g.value(g.parameter(App.Vector(point[0], point[1], 0)))
    except Exception:
        return []
    helpers = build.internal_geometry(sketch)
    construction = sketch.getConstruction(geo)
    out = []
    for i, h in enumerate(sketch.Geometry):
        if i == geo or i in helpers or h.TypeId not in SPLIT_TYPES:
            continue
        if sketch.getConstruction(i) != construction or not build.overlaps(g, h, tol):
            continue
        if _on(h, at, tol) and all((at - q).Length > tol for _pos, q in _ends(h)):
            out.append(i)
    return out


def cut_at(sketch, geo, carrier, t):
    """Where the cut at parameter t of curve `geo` is, exactly, and what the end left there
    can be tied to: (point, joins), the joins best first: Coincident on the end of a curve
    ending there ((other, START or END)), then PointOnObject on a curve through there
    ((other, 0)). When a crossing curve ends there (a spline ending on a line), the cut is at
    that end itself. A curve lying along `geo` (a twin: build.overlaps) is never a join: it
    is the same edge, and a tie to it says nothing new (a redundant constraint)."""
    p = carrier.value(t)
    point = None
    ends, ons = [], []
    for other, g in build.curves(sketch):
        if other == geo or build.overlaps(carrier, g):
            continue
        for pos, q in _ends(g):
            if (q - p).Length < 1e-6 and _on(carrier, q, 1e-6):
                if point is None:
                    point = q
                ends.append((other, pos))
        if _on(g, p, 1e-6):
            ons.append((other, 0))
    return (p if point is None else point), ends + ons


def _flagged(sketch, partly=True):
    """The constraints FreeCAD's last solve flags (numbered from 1): redundant, conflicting,
    broken and (partly) partially redundant."""
    out = set(sketch.RedundantConstraints) | set(sketch.ConflictingConstraints)
    out |= set(getattr(sketch, "MalformedConstraints", ()) or ())
    if partly:
        out |= set(getattr(sketch, "PartiallyRedundantConstraints", ()) or ())
    return out


def _health(sketch):
    """(solve code, flagged constraints) after a solve (sketch_trim_core.join_fits)."""
    code = sketch_solved.solve(sketch)
    return code, _flagged(sketch)


def _join(sketch, geo, pos, joins):
    """Tie the end (geo, pos) left by a cut to the first of `joins` (cut_at) the solver
    accepts (sketch_trim_core.join_fits): a tie that would be redundant or conflicting is
    taken back and the next one tried. Returns the join made, or None: nothing fits and the
    end stays free (never a redundant tie: Luca, 2026-12-15)."""
    import Sketcher

    if not joins:
        return None
    before = _health(sketch)
    for other, other_pos in joins:
        cons = list(sketch.Constraints)
        stale = []
        if other_pos:
            for c in cons:
                if c.Type == "Coincident" and (
                    (c.First, int(c.FirstPos), c.Second, int(c.SecondPos)) in (
                        (geo, pos, other, other_pos), (other, other_pos, geo, pos))
                ):
                    return other, other_pos  # joined already
            # the other curve's end lying on this piece: the Coincident says it (no redundancy)
            stale = [
                k for k, c in enumerate(cons)
                if c.Type == "PointOnObject" and c.First == other
                and int(c.FirstPos) == other_pos and c.Second == geo
            ]
            new = Sketcher.Constraint("Coincident", geo, pos, other, other_pos)
        else:
            for c in cons:
                if (
                    c.Type == "PointOnObject" and c.First == geo and int(c.FirstPos) == pos
                    and c.Second == other
                ):
                    return other, 0
            new = Sketcher.Constraint("PointOnObject", geo, pos, other)
        removed = [cons[k] for k in stale]
        if stale:
            sketch.delConstraints(sorted(stale), False, True)
        index = sketch.addConstraint([new])[0]
        if tcore.join_fits(index, before, _health(sketch)):
            return other, other_pos
        if other_pos:
            fits, index = _drop_implied(sketch, geo, pos, index, before)
            if fits:
                return other, other_pos
        sketch.delConstraint(index, True)
        if removed:
            sketch.addConstraint(removed)
    sketch_solved.solve(sketch)
    log("Trim: the new end of curve %d is left free: no tie to the curves there fits" % geo)
    return None


def _drop_implied(sketch, geo, pos, index, before):
    """The Coincident just added at `index` joins the end (geo, pos) to another curve's end,
    and the solver calls something redundant: a point lying there already held on this curve
    (PointOnObject), such as a spline's end knot, is now said by the Coincident. Those go when
    the sketch is then clean and keeps its degrees of freedom (they said nothing more);
    otherwise they come back. Returns (they went, where the Coincident is now)."""
    p = sketch.getPoint(geo, pos)
    implied = []
    for k, c in enumerate(sketch.Constraints):
        if k == index or c.Type != "PointOnObject" or c.Second != geo or c.First == geo:
            continue
        try:
            if (sketch.getPoint(c.First, int(c.FirstPos)) - p).Length < 1e-6:
                implied.append(k)
        except Exception:
            continue
    if not implied:
        return False, index
    dof = sketch.DoF
    cons = sketch.Constraints
    gone = [cons[k] for k in implied]
    sketch.delConstraints(implied, False, True)
    now = index - len(implied)  # (they were all before it)
    if tcore.join_fits(now, before, _health(sketch)) and sketch.DoF == dof:
        log("Trim: %d point-on-curve tie(s) now said by the join removed" % len(implied))
        return True, now
    sketch.addConstraint(gone)  # back, after the Coincident (which stays at `now`)
    return False, now


def _along(g, p):
    """How far point `p` lies along line or arc `g` from its start, in mm (beyond an end:
    below 0 or past the length; on an arc's circle outside the arc: at the nearer end)."""
    import math

    if g.TypeId == "Part::GeomLineSegment":
        d = g.EndPoint - g.StartPoint
        return (p - g.StartPoint).dot(d) / d.Length
    turn = 2.0 * math.pi
    sweep = g.LastParameter - g.FirstParameter
    a = math.atan2(p.y - g.Center.y, p.x - g.Center.x)
    s = math.atan2(g.StartPoint.y - g.Center.y, g.StartPoint.x - g.Center.x)
    rel = (a - s) % turn if g.Axis.z >= 0 else (s - a) % turn
    if rel > sweep:
        rel = sweep if rel - sweep < turn - rel else 0.0
    return rel * g.Radius


def _tuple(c):
    return (
        c.Type, c.First, int(c.FirstPos), c.Second, int(c.SecondPos), c.Third, int(c.ThirdPos)
    )


def _expression(sketch, index, name):
    """The expression a constraint's value follows (a parameter), or None."""
    try:
        for path, expression in sketch.ExpressionEngine:
            bare = path.lstrip(".")
            if bare == "Constraints[%d]" % index or (name and bare == "Constraints.%s" % name):
                return expression
    except Exception:
        pass
    return None


def _readd(sketch, old, spec, expression):
    """Constraint `spec` (a tuple) in place of `old` (deleted): its value, name, driving
    state and expression go with it."""
    import Sketcher

    kind, first, fpos, second, spos = spec[:5]
    if kind == "PointOnObject":
        con = Sketcher.Constraint(kind, first, fpos, second)
    elif second == tcore.GEO_UNDEF:
        con = Sketcher.Constraint(kind, first, fpos, old.Value)
    elif spos == tcore.NONE:
        con = Sketcher.Constraint(kind, first, fpos, second, old.Value)  # point to curve
    else:
        con = Sketcher.Constraint(kind, first, fpos, second, spos, old.Value)
    index = sketch.addConstraint([con])[0]
    if old.Name:
        sketch.renameConstraint(index, old.Name)
    if not old.Driving:
        sketch.setDriving(index, False)
    if not old.IsActive:
        sketch.setActive(index, False)
    if expression:
        path = "Constraints[%d]" % index  # (by its name fails for one with a dot)
        try:
            sketch.setExpression(path, expression)
        except Exception as exc:
            warn(
                "Trim: the dimension %s no longer follows %s (%s)"
                % (old.Name or index, expression, exc)
            )


def _partner_of(specs, geo, pos):
    """The first point coincident with the end (geo, pos) (the one FreeCAD's
    delConstraintOnPoint moves its ties to), or None. specs: the constraints as _tuple."""
    for c in specs:
        if c[0] == "Coincident" and (c[1], c[2]) == (geo, pos):
            return c[3], c[4]
        if c[0] == "Coincident" and (c[3], c[4]) == (geo, pos):
            return c[1], c[2]
    return None


def _cut_back_plan(sketch, geo, pos, point):
    """(the curve as it is once cut back, sketch_trim_core.cut_back_plan's plan, the end's
    partner) for cutting end `pos` of line or arc `geo` back to `point` (_cut_back)."""
    import math

    g = sketch.Geometry[geo]
    cut = _along(g, point)
    new = g.copy()
    t = g.parameter(point)
    if g.TypeId != "Part::GeomLineSegment":  # (an angle: into the arc's own turn)
        t = g.FirstParameter + (t - g.FirstParameter) % (2.0 * math.pi)
    if pos == END:
        new.setParameterRange(g.FirstParameter, t)
    else:
        new.setParameterRange(t, g.LastParameter)
    specs = [_tuple(c) for c in sketch.Constraints]
    partner = _partner_of(specs, geo, pos)

    def on_removed(_index, ref):
        try:
            along = _along(g, sketch.getPoint(ref[0], ref[1]))
        except Exception:
            return False
        return along > cut + EXACT if pos == END else along < cut - EXACT

    kind = "line" if g.TypeId == "Part::GeomLineSegment" else "arc"
    return new, tcore.cut_back_plan(specs, geo, pos, kind, partner, on_removed), partner


def cut_back_drops(sketch, geo, pos, point):
    """The dimensions (constraint indices) cutting end `pos` of `geo` back to `point` would
    drop: nothing is left there for them to measure (sketch_used_up.merge leaves such a line
    as it is rather than lose a typed value)."""
    from .sketch_used_up import DIMENSIONS

    _new, plan, _partner = _cut_back_plan(sketch, geo, pos, point)
    cons = sketch.Constraints
    return [i for i, spec in plan.items() if spec is None and cons[i].Type in DIMENSIONS]


def cut_back(sketch, geo, pos, point):
    """Cut line or arc `geo` back so that its end `pos` (START or END) comes to `point` (an
    App.Vector on it); the curve stays the same curve and keeps its constraints in place
    (_cut_back). No window needed (sketch_used_up.merge uses it)."""
    _cut_back(sketch, geo, pos, point)


def _cut_back(sketch, geo, pos, point):
    """Cut line or arc `geo` back so that its end `pos` comes to `point`; the rest stays the
    same curve (geometry id, construction flag) and keeps every constraint that still holds,
    where it is in the list (sketch_trim_core.cut_back_plan says which). FreeCAD's split
    deleted them all and added them again at the end (Luca, 2026-12-15: the trimmed line's
    Horizontal came back as the last constraint). The end's coincidences move to the point
    that stays there (FreeCAD's delConstraintOnPoint), so the curves meeting there stay
    joined."""
    new, plan, partner = _cut_back_plan(sketch, geo, pos, point)
    _change_end(sketch, geo, pos, new, plan, partner)


def _change_end(sketch, geo, pos, new, plan, partner):
    """Curve `geo` becomes `new` (another end `pos`), its constraints as `plan` and `partner`
    say (_cut_back_plan)."""
    from . import sketch_geometry

    cons = list(sketch.Constraints)
    replaced = [
        (cons[i], plan[i], _expression(sketch, i, cons[i].Name)) for i in sorted(plan)
        if plan[i] is not None
    ]
    if plan:
        sketch.delConstraints(sorted(plan), False, True)
    if partner is not None:
        _coincidences_to_partner(sketch, geo, pos)
    sketch_geometry.set_geometry(sketch, {geo: new})
    for old, spec, expression in replaced:
        _readd(sketch, old, spec, expression)


def _coincidences_to_partner(sketch, geo, pos):
    """FreeCAD's delConstraintOnPoint: the coincidences of the end (geo, pos) move to the
    first point coincident with it, in place. It also drops any distance dimension of the
    whole curve; the ones cut_back_plan kept (to another curve: still true) come back."""
    cons = list(sketch.Constraints)
    keep = [
        (_tuple(c), c, _expression(sketch, i, c.Name)) for i, c in enumerate(cons)
        if c.Type != "Coincident"
    ]
    try:
        sketch.delConstraintOnPoint(geo, pos)
    except Exception:
        return  # (nothing on that point)
    left = [_tuple(c) for c in sketch.Constraints]
    for spec, old, expression in keep:
        if spec in left:
            left.remove(spec)
            continue
        index = sketch.addConstraint([old])[0]
        if expression:
            path = "Constraints[%d]" % index  # (by its name fails for one with a dot)
            try:
                sketch.setExpression(path, expression)
            except Exception as exc:
                warn("Trim: %s no longer follows %s (%s)" % (old.Name or index, expression, exc))
        log("Trim: %s %s kept (FreeCAD's delConstraintOnPoint had dropped it)"
            % (old.Type, old.Name or "#%d" % index))


@sketch_equal_sides.kept
def extend_end(sketch, geo, pos, point, other, increment):
    """End `pos` of line or arc `geo` grows to `point` ((x, y)) on curve `other` and is tied to
    it; `increment`: how far (mm, an arc: radians). Nothing else moves. What was joined to the
    end stays where it is, on the curve that now runs on past it; a length of the line is
    measured to it, or goes when nothing is there (as a cut end does: _cut_back). FreeCAD's
    own extend dragged every curve joined to the end along (a polygon's by 11 mm), left a
    dimensioned line in conflict with its length, and changed the curve outside the undo
    step, so a refused Extend stayed half done (the bug hunt of 2026-12-21). Raises
    SplineEditError when another curve would move or the end does not stay there."""
    import FreeCAD as App
    import Part
    import Sketcher

    from . import sketch_geometry
    from .sketch_spline_edit import SplineEditError

    g = sketch.Geometry[geo]
    target = App.Vector(point[0], point[1], 0)
    if g.TypeId == "Part::GeomLineSegment":
        kind = "line"
        new = Part.LineSegment(*((target, g.EndPoint) if pos == START else (g.StartPoint, target)))
    else:
        kind = "arc"
        new = g.copy()
        first, last = g.FirstParameter, g.LastParameter
        if pos == START:
            new.setParameterRange(first - increment, last)
        else:
            new.setParameterRange(first, last + increment)
    corner = g.StartPoint if pos == START else g.EndPoint
    before = snapshot(sketch, skip={geo})
    sketch_solved.solve(sketch)
    flagged = len(_flagged(sketch, partly=False))
    met = sketch.Geometry[other] if other >= 0 else list(sketch.ExternalGeo)[-other - 1]
    joins = [(other, p) for p, q in _ends(met) if (q - target).Length < EXACT] + [(other, 0)]
    specs = [_tuple(c) for c in sketch.Constraints]
    partner = _partner_of(specs, geo, pos)
    plan = tcore.cut_back_plan(specs, geo, pos, kind, partner, lambda _i, _e: False)
    # a reference dimension holds nothing: it stays and shows the new length
    plan = {i: new_spec for i, new_spec in plan.items() if sketch.Constraints[i].Driving}
    _change_end(sketch, geo, pos, new, plan, partner)
    if partner is not None:
        spec = Sketcher.Constraint("PointOnObject", partner[0], partner[1], geo)
        health = _health(sketch)
        index = sketch.addConstraint([spec])[0]
        if not tcore.join_fits(index, health, _health(sketch)):
            sketch.delConstraint(index, True)
    _join(sketch, geo, pos, joins)
    code = sketch_solved.solve(sketch)
    if code != 0 or len(_flagged(sketch, partly=False)) > flagged:
        raise SplineEditError(tr("the constraints on this curve do not let it grow"))
    now = sketch.Geometry[geo]
    if ((now.StartPoint if pos == START else now.EndPoint) - target).Length > EXACT:
        raise SplineEditError(tr("this end is held where it is by a constraint: it cannot grow"))
    if moved_curves(sketch, before):
        raise SplineEditError(tr("extending this curve would move other curves"))
    log(
        "Extend: curve %d grown from %s to %s" % (geo + 1, _xy_text(corner), _xy_text(target))
    )
    return True


def _open_circle(sketch, geo, g, t0, t1):
    """Circle `geo` (`g`) becomes the arc left when its piece from t0 to t1 goes: the same
    curve, so its diameter, its centre's place, Equal, Tangent... stay on it. Two splits left
    them on the piece that goes: a trimmed circle had no diameter any more (the bug hunt of
    2026-12-21). A point held on the stretch that goes is let go, as _cut_back does."""
    import math

    import Part

    from . import sketch_geometry

    turn = 2.0 * math.pi
    span = t1 - t0

    def on_removed(_index, ref):
        try:
            at = g.parameter(sketch.getPoint(ref[0], ref[1]))
        except Exception:
            return False
        eps = EXACT / g.Radius
        return eps < (at - t0) % turn < span - eps

    specs = [_tuple(c) for c in sketch.Constraints]
    plan = tcore.cut_back_plan(specs, geo, END, "arc", None, on_removed)
    gone = sorted(i for i, spec in plan.items() if spec is None)
    if gone:
        sketch.delConstraints(gone, False, True)
    sketch_geometry.set_geometry(sketch, {geo: Part.ArcOfCircle(g, t1, t0 + turn)})


def _index_of(sketch, tag):
    for i, g in enumerate(sketch.Geometry):
        if g.Tag == tag:
            return i
    return None


def _trim_exact(sketch, geo, g, found):
    """Remove the piece found = (t0, t1, closed) of line / arc / circle `geo` at its exact
    ends: an end piece by cutting the curve back (_cut_back), a middle piece by FreeCAD's
    split at the far end and cutting back to the near one, a piece of a circle by two splits;
    then tie what is left to the curves crossing there (_join)."""
    t0, t1, closed = found
    p0, j0 = cut_at(sketch, geo, g, t0)
    p1, j1 = cut_at(sketch, geo, g, t1)

    def tags_of(joins):  # (indices move when curves are split or deleted)
        return [
            (("tag", sketch.Geometry[other].Tag, pos) if other >= 0 else (other, pos))
            for other, pos in joins
        ]

    j0, j1 = tags_of(j0), tags_of(j1)

    head = tail = None  # (index, pos) of the ends left at p0 / p1
    if closed:
        _open_circle(sketch, geo, g, t0, t1)  # (from p1 round to p0)
        head, tail = (geo, END), (geo, START)
    else:
        first, last = g.FirstParameter, g.LastParameter
        c0 = t0 > first + 1e-9
        c1 = t1 < last - 1e-9
        if not c0 and not c1:
            sketch.delGeometries([geo], True)  # (no solve of FreeCAD's: _trim_piece solves)
            return
        if c0 and c1:
            sketch_split.split(sketch, geo, p1)  # geo = [first, p1], the new last curve = [p1, last]
            tail = (sketch.GeometryCount - 1, START)
            _cut_back(sketch, geo, END, p0)
            head = (geo, END)
        elif c0:
            _cut_back(sketch, geo, END, p0)
            head = (geo, END)
        else:
            _cut_back(sketch, geo, START, p1)
            tail = (geo, START)

    def resolve(join):
        if join[0] != "tag":
            return join
        at = _index_of(sketch, join[1])
        return None if at is None else (at, join[2])

    for end, joins in ((head, j0), (tail, j1)):
        if end is not None:
            _join(sketch, end[0], end[1], [j for j in map(resolve, joins) if j is not None])


def _trim_one(sketch, geo, point):
    g = sketch.Geometry[geo]
    piece = None
    try:
        piece = build.piece(sketch, geo, point)
    except Exception:
        piece = None
    if g.TypeId in SPLIT_TYPES and piece is not None:
        _trim_exact(sketch, geo, g, piece)
    else:
        _trim_freecad(sketch, geo, g, point, piece)


# -- a twin kept on its partner (sketch_trim_core.hold_ties) ------------------------------------
def _hold_kind(g):
    if g.TypeId == "Part::GeomLineSegment":
        return "line"
    if g.TypeId == "Part::GeomArcOfCircle":
        return "arc"
    return None


def _hold_constraint(spec):
    import Sketcher

    kind, first, fpos, second, spos = spec[:5]
    if kind == "PointOnObject":
        return Sketcher.Constraint(kind, first, fpos, second)
    if kind == "Equal":
        return Sketcher.Constraint(kind, first, second)
    return Sketcher.Constraint(kind, first, fpos, second, spos)


def _held_on(sketch, loose, anchor):
    """Curve `loose` cannot leave the line (or circle) of curve `anchor`, as the sketch is:
    each of sketch_trim_core.hold_ties, added on its own, takes no degree of freedom away
    (each is tried and taken back)."""
    kind = _hold_kind(sketch.Geometry[loose])
    if kind is None or kind != _hold_kind(sketch.Geometry[anchor]):
        return False
    sketch_solved.solve(sketch)
    dof = sketch.DoF
    held = True
    for spec in tcore.hold_ties(kind, loose, anchor):
        index = sketch.addConstraint(_hold_constraint(spec))
        try:
            sketch_solved.solve(sketch)
            held = sketch.DoF >= dof
        finally:
            sketch.delConstraint(index, True)
        if not held:
            break
    sketch_solved.solve(sketch)
    return held


def _held_pairs(sketch, group):
    """[(k, j)] (places in `group`) of the curves lying along each other that the sketch
    holds on one another before the trim (a twin tied to both corners of the edge it lies
    on, or by a Horizontal and one corner, or by one end on it and a Horizontal)."""
    out = []
    for k in range(len(group)):
        for j in range(k + 1, len(group)):
            try:
                if _held_on(sketch, group[j], group[k]):
                    out.append((k, j))
            except Exception as exc:
                log("Trim: could not tell whether curves %d and %d are held together (%s)"
                    % (group[k], group[j], exc))
    return out


def _outside_ties(sketch, geo, pieces):
    """How many constraints tie curve `geo` to anything but the curves in `pieces` (or to
    nothing else: its own Horizontal, length...)."""
    count = 0
    for c in sketch.Constraints:
        used = [g for g in (c.First, c.Second, c.Third) if g != tcore.GEO_UNDEF]
        if geo in used and not any(g in pieces for g in used if g != geo):
            count += 1
    return count


def _hold(sketch, loose, anchor):
    """Tie curve `loose` onto curve `anchor` (sketch_trim_core.hold_ties) with the ties the
    solver takes (sketch_trim_core.join_fits) that take a degree of freedom away. Returns
    the kinds of the ties made."""
    kind = _hold_kind(sketch.Geometry[loose])
    made = []
    if kind is None or kind != _hold_kind(sketch.Geometry[anchor]):
        return made
    for spec in tcore.hold_ties(kind, loose, anchor):
        before = _health(sketch)
        dof = sketch.DoF
        index = sketch.addConstraint(_hold_constraint(spec))
        after = _health(sketch)
        if tcore.join_fits(index, before, after) and sketch.DoF < dof:
            made.append(spec[0])
            continue
        sketch.delConstraint(index, True)
    sketch_solved.solve(sketch)
    return made


def _keep_twins_on(sketch, held, pieces):
    """After the trim: what is left of curves that lay along each other and were held on one
    another (`held`, _held_pairs) stays held, as the same trim leaves an edge without a twin.
    pieces: {place in the group: geometry ids of what is left of that curve}. The loose one
    of each pair still along each other is tied to the other (sketch_trim_core.anchor_first);
    a tie the solver calls redundant is never made."""
    if not held:
        return
    made = []
    for k, j in held:
        where = {_geometry_id(sketch, i): i for i in range(sketch.GeometryCount)}
        left_k = [where[g] for g in pieces.get(k, []) if g in where]
        left_j = [where[g] for g in pieces.get(j, []) if g in where]
        everyone = set(left_k) | set(left_j)
        for a in left_k:
            for b in left_j:
                if a == b or not build.overlaps(sketch.Geometry[a], sketch.Geometry[b]):
                    continue
                sketch_solved.solve(sketch)
                try:
                    free = {g for g, _pos in sketch.getGeometryWithDependentParameters()}
                except Exception:
                    free = set()
                order = tcore.anchor_first(
                    [(g, g not in free, _outside_ties(sketch, g, everyone)) for g in (a, b)]
                )
                anchor, loose = order[0], order[1]
                for kind in _hold(sketch, loose, anchor):
                    made.append("%s of curve %d on curve %d" % (kind, loose, anchor)  # no-tr
                    )
    if made:
        log("Trim: kept on the curve it lies along: %s" % ", ".join(made))


@sketch_equal_sides.kept
def trim_piece(sketch, geo, point):
    """_trim_piece, with a point held at the middle of the arc being cut let go first and
    held again only where it is still at the middle of what is left (sketch_arc_middle)."""
    from . import sketch_arc_middle

    uses = _formula_uses(sketch)
    records = sketch_arc_middle.release(sketch, [geo])
    result = _trim_piece(sketch, geo, point)
    sketch_arc_middle.rehold(sketch, records)
    _refuse_taken(sketch, uses)
    return result


def _formula_uses(sketch):
    """parameters.dimension_uses(sketch), the names kept first (none moves with the trim);
    {} when it cannot be read."""
    try:
        from . import parameters, sketch_dimension_names

        sketch_dimension_names.keep(sketch)
        return parameters.dimension_uses(sketch)
    except Exception as exc:
        warn("Trim: dimensions in formulas: %s" % exc)
        return {}


def _refuse_taken(sketch, uses):
    """Raise TrimRefused when the trim took away a dimension a formula uses (the hunt of
    2026-12-21: a line's length named by another dimension's formula; trimming its end
    dropped the length, the formula broke and the sketch went invalid: "sketch_trim left
    'Sketch1' invalid"). Delete refuses the same with the same words. A used dimension
    FreeCAD moved onto what is left keeps its name (parameters.carry_names)."""
    if not uses:
        return
    from . import parameters

    said = parameters.taken_away(sketch, uses)
    if said:
        raise TrimRefused(tr("{reason}; nothing was changed", reason=said.rstrip(".")))
    parameters.carry_names(sketch, uses)


def _trim_piece(sketch, geo, point):
    """Trim the piece of curve `geo` at `point` as the preview shows it (sketch_build.piece:
    between the nearest real curves on each side; a spline's control circles and other
    helpers never cut: sketch_build.internal_geometry; nor does a curve lying along it). The
    piece goes from every curve of the same kind lying there too (twins), so the edge the
    user sees is trimmed, and a twin that was held on the edge stays held on it
    (_keep_twins_on). Lines, arcs and circles are cut exactly (_trim_exact); other curves
    by FreeCAD's trim, then what of the curve is left inside the piece goes too. Raises
    TrimRefused when another curve would move, or a redundant or conflicting constraint
    would be left: the caller aborts its undo step, so nothing is changed."""
    group = [geo] + twins(sketch, geo, point)
    tags = [sketch.Geometry[i].Tag for i in group]
    held = _held_pairs(sketch, group) if len(group) > 1 else []
    # a spline's control circles and knot points, an ellipse's axes and foci belong to the
    # curve being cut: FreeCAD's trim deletes them with it (they are no "other curve";
    # counting them refused every piece of a spline or ellipse: "cannot be removed without
    # moving 10 other curve(s)", the sketch bug hunt, 2026-12-18); what is left gets its own
    # (_show_helpers)
    helpers_of = {
        c.First
        for c in sketch.Constraints
        if c.Type == "InternalAlignment" and c.Second in group and c.First >= 0
    }
    kept = [_helpers_before(sketch, i) for i in group]
    handles = set()
    for k in kept:
        handles |= k["handle_lines"]  # (they go back on the pieces' poles)
    before = snapshot(sketch, skip=set(group) | helpers_of | handles)
    flagged = len(_flagged(sketch, partly=False))  # (as the last solve left the sketch)
    pieces = {}
    for k, tag in enumerate(tags):
        at = _index_of(sketch, tag)
        if at is not None:
            own = _geometry_id(sketch, at)
            known = {_geometry_id(sketch, i) for i in range(sketch.GeometryCount)}
            _trim_one(sketch, at, point)
            # what is left of it: itself cut back, and the far piece of a middle cut
            pieces[k] = [own] + [
                gid
                for gid in (_geometry_id(sketch, i) for i in range(sketch.GeometryCount))
                if gid not in known
            ]
    sketch_solved.solve(sketch)
    _keep_twins_on(sketch, held, pieces)
    for k, ids in pieces.items():
        _helpers_after(sketch, kept[k], ids)
    sketch_solved.solve(sketch)
    moved = moved_curves(sketch, before)
    if moved:
        raise TrimRefused(
            tr("this piece cannot be removed without moving {count} other curve(s); nothing was changed", count=moved)
        )
    if len(_flagged(sketch, partly=False)) > flagged:
        raise TrimRefused(
            tr("removing this piece would leave a redundant or conflicting constraint; nothing "
            "was changed")
        )
    if len(tags) > 1:
        log("Trim: the piece went from %d curves lying along each other" % len(tags))


# -- Trim without a window (the AI's sketch_trim) ---------------------------------------------
# 2026-12-15: the AI tool sketch_trim still ran FreeCAD's own trim, so on a line with a twin it
# tied the new end to the twin (a redundant constraint), deleted and re-added the line's
# constraints and left the twin whole: what the click of Trim no longer does. Now it picks the
# curve as the click does (Trim.own_curve) and trims with trim_piece, the click's own code.
def pick_curve(sketch, point, tol=1e-3):
    """The sketch's own curve through `point` ((x, y)) as a click of Trim picks it: the
    nearest within `tol` mm (no points, no helpers of another curve: build.internal_geometry);
    of curves equally near (one on top of the other) the drawn one rather than the
    construction one. None when no curve passes there."""
    import FreeCAD as App
    import Part

    vertex = Part.Vertex(App.Vector(point[0], point[1], 0))
    best = None
    for index, curve in build.curves(sketch, external=False):
        try:
            d = curve.toShape().distToShape(vertex)[0]
        except Exception:
            continue
        if d > tol or (best is not None and d > best[1] + 1e-9):
            continue
        drawn = not sketch.getConstruction(index)
        if best is None or d < best[1] - 1e-9 or (drawn and not best[2]):
            best = (index, d, drawn)
    return best[0] if best else None


def _xy_text(p):
    return "[%.6g, %.6g]" % (p.x if abs(p.x) > 1e-9 else 0.0, p.y if abs(p.y) > 1e-9 else 0.0)


# no-tr: begin (the answer of the AI's tool)
def _runs(g):
    """How a curve lies, in words: a line's or arc's ends, a circle's centre."""
    if g.TypeId == "Part::GeomCircle":
        return "a circle round %s" % _xy_text(g.Center)
    try:
        return "%s to %s" % (_xy_text(g.StartPoint), _xy_text(g.EndPoint))
    except Exception:
        return g.TypeId.split("::")[-1]


def trim_at(sketch, point, tol=1e-3):
    """One click of Trim at `point` ((x, y), sketch coordinates) without a window: the curve
    is picked as the click picks it (pick_curve) and trimmed by trim_piece (twins too, each
    new end tied only where the solver accepts it). Returns what was trimmed, in words, with
    the curve numbers as they are after it. Raises TrimRefused (nothing changed: the caller
    takes its undo step back) when no curve passes there or the trim cannot be done."""
    import FreeCAD as App

    geo = pick_curve(sketch, point, tol)
    if geo is None:
        raise TrimRefused("no curve passes through [%g, %g]" % (point[0], point[1]))
    sketch_solved.solve(sketch)  # (trim_piece compares with what the last solve flagged)
    group = [geo] + twins(sketch, geo, point)
    ids = [_geometry_id(sketch, i) for i in group]  # (a curve cut back keeps its id, not its tag)
    old = dict(zip(ids, group))
    known = {_geometry_id(sketch, i) for i in range(sketch.GeometryCount)}
    removed = None
    g = sketch.Geometry[geo]
    try:
        found = build.piece(sketch, geo, point)
        if found is not None and not found[2]:
            removed = (g.value(found[0]), g.value(found[1]))
    except Exception:
        removed = None
    trim_piece(sketch, geo, point)
    now = {_geometry_id(sketch, i): (i, c) for i, c in enumerate(sketch.Geometry)}
    # (a spline's or ellipse's helpers made anew are no piece of it: they were listed as
    # "curve 5 is the rest of it, a circle round...", the sketch bug hunt, 2026-12-18)
    helpers = build.internal_geometry(sketch)
    rest = [(i, c) for gid, (i, c) in now.items() if gid not in known and i not in helpers]
    words = []
    for n, gid in enumerate(ids):
        name = "curve %d" % old[gid]
        if n:
            name += " (lying along it: the same edge)"
        if gid not in now:
            # FreeCAD's trim makes a spline or ellipse anew: what is left is listed below
            words.append("%s %s" % (name, "was cut and made anew" if rest else "went whole"))
        elif now[gid][0] != old[gid]:
            words.append("%s is curve %d now, %s" % (name, now[gid][0], _runs(now[gid][1])))
        else:
            words.append("%s now runs %s" % (name, _runs(now[gid][1])))
    for i, c in sorted(rest, key=lambda r: r[0]):
        words.append("curve %d is the rest of it, %s" % (i, _runs(c)))
    head = "Trim at %s" % _xy_text(App.Vector(point[0], point[1], 0))
    if removed is not None and ids[0] in now:
        head += " removed the piece from %s to %s" % (_xy_text(removed[0]), _xy_text(removed[1]))
    return "%s: %s." % (head, "; ".join(words))
# no-tr: end


def _index_by_id(sketch, gid):
    for i in range(sketch.GeometryCount):
        if _geometry_id(sketch, i) == gid:
            return i
    return None


HELPED_TYPES = (
    "Part::GeomBSplineCurve",
    "Part::GeomEllipse",
    "Part::GeomArcOfEllipse",
    "Part::GeomArcOfHyperbola",
    "Part::GeomArcOfParabola",
)


def _helper_roles(sketch, geo):
    """{role: hidden} of the helper curves FreeCAD aligns to curve `geo` (a spline's control
    circles and knot points, an ellipse's axes and foci: sketch_draw_helpers.aligned_to),
    each role True when its curves are not drawn (a fit point spline's control circles)."""
    from . import sketch_draw_helpers as dh
    from . import sketch_helpers

    try:
        unseen = sketch_helpers.hidden(sketch)
        return {
            role: all(i in unseen for i in ids)
            for role, ids in dh.aligned_to(sketch, geo).items()
        }
    except Exception as exc:
        warn("helpers of curve %d not read: %s" % (geo + 1, exc))
        return {}


def _show_helpers(sketch, geo, roles):
    """What is left of a trimmed spline or ellipse gets back the helpers the curve had
    (`roles`, _helper_roles), shown or hidden as they were: FreeCAD's trim deletes them, so a
    trimmed fit point spline lost its fit points (nothing left to drag) and an ellipse arc its
    axes (nothing to dimension), the sketch bug hunt, 2026-12-18. Fusion keeps a trimmed
    spline's fit points and an ellipse's axes. Roles the curve did not have (an ellipse's
    focus points Fission 180 deletes) are not added."""
    from . import sketch_draw_helpers as dh

    try:
        if not roles or sketch.Geometry[geo].TypeId not in HELPED_TYPES:
            return False
        have = dh.aligned_to(sketch, geo)
        if all(role in have for role in roles):
            return False  # (FreeCAD kept them)
        had = {i for ids in have.values() for i in ids}
        sketch.exposeInternalGeometry(geo)  # (makes the ones missing)
        made = dh.aligned_to(sketch, geo)
        extra = sorted(
            i for role, ids in made.items() if role not in roles for i in ids if i not in had
        )
        if extra:
            sketch.delGeometries(extra)  # (made last: no other curve is renumbered)
            made = dh.aligned_to(sketch, geo)
        if made.get("BSplineControlPoint"):
            dh.tidy_spline(sketch, geo, bool(roles.get("BSplineControlPoint")))
        unseen = [i for role, ids in made.items() if roles.get(role) for i in ids]
        if unseen:
            dh.hide_curves(sketch, unseen)
        log(
            "curve %d keeps its %s"
            % (geo + 1, ", ".join(sorted(r for r in made)) or "helpers")
        )
        return True
    except Exception as exc:
        warn("helpers of curve %d not restored: %s" % (geo + 1, exc))
        return False


def _helpers_before(sketch, geo):
    """What curve `geo` has of helpers before a Trim or Break cuts it (_helpers_after):
    {"roles": _helper_roles, "ties": _helper_ties, "old": {role: [geometry ids]},
    "handles": [(geometry id of a tangent handle line, its fit point)], "handle_lines": {its
    index}} (a spline's tangent handles: sketch_spline_handle)."""
    from . import sketch_draw_helpers as dh
    from . import sketch_spline_edit

    out = {"roles": _helper_roles(sketch, geo), "ties": [], "old": {}, "handles": []}
    out["curve"] = sketch.Geometry[geo].copy()
    if not out["roles"] and build.is_rational(sketch, geo):
        out["roles"] = {"BSplineControlPoint": True}  # (its pieces' weights: _hold_weights)
    found = sketch_spline_edit.handle_lines(sketch, geo)
    out["handle_lines"] = set(found)
    out["handles"] = [(_geometry_id(sketch, line), p) for line, p in found.items()]
    guides = build.conic_guides(sketch, geo)  # (a conic's: they go with its apex point)
    out["handle_lines"] |= set(guides)
    out["guides"] = [_geometry_id(sketch, line) for line in guides]
    if out["roles"]:
        out["ties"] = _helper_ties(sketch, geo)
        try:
            out["old"] = {
                role: [_geometry_id(sketch, i) for i in ids]
                for role, ids in dh.aligned_to(sketch, geo).items()
            }
        except Exception:
            out["old"] = {}
    return out


def _helpers_after(sketch, before, pieces):
    """After the cut: the pieces (geometry ids, the first the curve itself) of a spline or
    ellipse get the helpers it had (_show_helpers). FreeCAD's trim deletes them; its split
    (Break) keeps an ellipse's axes as loose construction lines, still dimensioned: those are
    tied to the first piece again (they keep their own constraints), the rest of the first
    piece's constraints on helpers come back on its new ones (_restore_helper_ties)."""
    from . import sketch_draw_helpers as dh
    from . import sketch_spline_edit

    if not before["roles"]:
        return
    try:
        ties = before["ties"]
        splines = []
        loose = {}
        # (a conic's pieces: exactly its shape, held so before the next solve)
        cut = [i for i in (_index_by_id(sketch, g) for g in pieces) if i is not None]
        exact = {
            _geometry_id(sketch, i): shape
            for i, shape in build.exact_pieces(sketch, before["curve"], cut, last=True).items()
        }
        helpers = build.internal_geometry(sketch)
        for role, gids in before["old"].items():
            at = [i for i in (_index_by_id(sketch, g) for g in gids) if i is not None]
            at = [i for i in at if i not in helpers]
            if at:
                loose[role] = at
        for gid in pieces:
            at = _index_by_id(sketch, gid)
            if at is None or sketch.Geometry[at].TypeId not in HELPED_TYPES:
                continue
            if loose and not dh.aligned_to(sketch, at):
                tied = _align_again(sketch, at, loose)
                loose = {}
                # (their own constraints stayed on them; any other helper's come back)
                ties = [t for t in ties if not any(k == "role" and w in tied for k, w in t[1])]
            if _show_helpers(sketch, at, before["roles"]) and ties:
                _restore_helper_ties(sketch, at, ties)
                ties = []  # (one piece takes them: the first left)
            if gid in exact:  # (showing its helpers solved the sketch and moved it)
                _exact_again(sketch, at, exact[gid])
            _hold_weights(sketch, at)
            if sketch.Geometry[at].TypeId == "Part::GeomBSplineCurve":
                splines.append(_geometry_id(sketch, at))
        if before.get("handles"):
            # the tangent handles go back on the poles beside their fit points (FreeCAD's trim
            # deleted the poles they were joined to); one whose fit point went goes too
            sketch_spline_edit.attach_handles(sketch, before["handles"], splines)
        _drop_old_helpers(sketch, before)
    except Exception as exc:
        warn("helpers of the cut curve's pieces not restored: %s" % exc)


def _exact_again(sketch, geo, shape):
    """Piece `geo` of a cut spline back on its exact `shape`, its control points with it, each
    circle's radius its weight: FreeCAD shows new ones with another radius, and the solver,
    putting that right, moved the curve by up to 0.06 mm (the bug hunt of 2026-12-21)."""
    from . import sketch_draw_helpers as dh
    from . import sketch_geometry, sketch_spline_edit

    try:
        sketch_spline_edit.reshape(sketch, geo, shape)
    except sketch_spline_edit.SplineEditError:
        sketch_geometry.set_geometry(sketch, {geo: shape})
    left = list(zip(shape.getPoles(), shape.getWeights()))
    changes = {}
    for i in dh.aligned_to(sketch, geo).get("BSplineControlPoint", []):
        circle = sketch.Geometry[i].copy()
        k = min(range(len(left)), key=lambda j: (left[j][0] - circle.Center).Length)
        _pole, circle.Radius = left.pop(k)
        changes[i] = circle
    if changes:
        sketch_geometry.set_geometry(sketch, changes)


def _hold_weights(sketch, geo):
    """Each control point's weight of a cut rational spline (a conic's piece) held by a Weight
    constraint, not drawn, where nothing holds it: FreeCAD's solver changes a free weight, and
    the curve's shape with it."""
    import Sketcher

    from . import sketch_draw_helpers as dh

    if not build.is_rational(sketch, geo):
        return
    held = set()
    for c in sketch.Constraints:
        if c.Type in ("Weight", "Equal"):
            held |= {c.First, c.Second}
    free = [
        i for i in dh.aligned_to(sketch, geo).get("BSplineControlPoint", []) if i not in held
    ]
    if free:
        made = sketch.addConstraint(
            [Sketcher.Constraint("Weight", i, sketch.Geometry[i].Radius) for i in free]
        )
        dh.hide_constraints(sketch, made)


def _drop_old_helpers(sketch, before):
    """The helpers the curve had before the cut that belong to nothing now go: FreeCAD keeps
    those another constraint names (a conic's three control points, joined to its two guide
    lines), so Break and Trim of a conic left three circles and two lines of the whole conic
    lying there (the bug hunt of 2026-12-21). The pieces have helpers of their own."""
    helpers = build.internal_geometry(sketch)
    gone = set()
    for gids in list(before["old"].values()) + [before.get("guides") or []]:
        for gid in gids:
            at = _index_by_id(sketch, gid)
            if at is not None and at not in helpers:
                gone.add(at)
    if gone:
        sketch.delGeometries(sorted(gone))
        log("%d helper curve(s) of the curve as it was before the cut removed" % len(gone))


def _align_again(sketch, geo, loose):
    """Tie the helper curves FreeCAD's split left loose ({role: [index]}) to curve `geo` again
    (InternalAlignment, one per role). Returns the roles tied."""
    import Sketcher

    tied = set()
    for role, indices in loose.items():
        if len(indices) != 1:
            continue
        i = indices[0]
        try:
            if sketch.Geometry[i].TypeId == "Part::GeomPoint":
                con = Sketcher.Constraint("InternalAlignment:" + role, i, START, geo)
            else:
                con = Sketcher.Constraint("InternalAlignment:" + role, i, geo)
            sketch.addConstraint(con)
            tied.add(role)
        except Exception as exc:
            warn("the %s of curve %d not tied again: %s" % (role, geo + 1, exc))
    if tied:
        sketch_solved.solve(sketch)
        log("curve %d: its %s tied to it again" % (geo + 1, ", ".join(sorted(tied))))
    return tied


def keeping_helpers(sketch, geo, change):
    """Run change() (a Break's splits of curve `geo`) so that the pieces it leaves of a spline
    or ellipse keep the helpers the curve had and the constraints on them (_helpers_before,
    _helpers_after: FreeCAD's split deleted a fit point spline's fit points and left an
    ellipse's axes loose, the sketch bug hunt, 2026-12-18). Returns what change() returns."""
    before = _helpers_before(sketch, geo)
    if not before["roles"]:
        return change()
    own = _geometry_id(sketch, geo)
    known = {_geometry_id(sketch, i) for i in range(sketch.GeometryCount)}
    result = change()
    pieces = [own] + [
        gid
        for gid in (_geometry_id(sketch, i) for i in range(sketch.GeometryCount))
        if gid not in known
    ]
    _helpers_after(sketch, before, pieces)
    sketch_solved.solve(sketch)
    return result


def _helper_ties(sketch, geo):
    """The constraints on curve `geo`'s helpers that FreeCAD's trim deletes with them (a
    dimension of an ellipse's axis: the ellipse's size was lost without a word, the sketch bug
    hunt, 2026-12-18), for the helpers of a role the curve has once (an ellipse's axes and
    focus points; a spline's control and knot points are others after a trim):
    [(constraint, [(kind, what) per curve it names], expression)], each curve named as
    ("role", the helper's role), ("main", None) for `geo`, ("id", geometry id) for another
    curve, or ("raw", index) for the axes, projected curves and no curve."""
    from . import sketch_draw_helpers as dh

    out = []
    try:
        single = {ids[0]: role for role, ids in dh.aligned_to(sketch, geo).items() if len(ids) == 1}
        if not single:
            return out
        helpers = build.internal_geometry(sketch)
        for i, c in enumerate(sketch.Constraints):
            refs = (c.First, c.Second, c.Third)
            if c.Type == "InternalAlignment" or not any(r in single for r in refs):
                continue
            slots = []
            for r in refs:
                if r in single:
                    slots.append(("role", single[r]))
                elif r == geo:
                    slots.append(("main", None))
                elif r < 0:
                    slots.append(("raw", r))
                elif r in helpers:
                    slots = None  # (tied to another curve's helper: left to FreeCAD)
                    break
                else:
                    slots.append(("id", _geometry_id(sketch, r)))
            if slots:
                out.append((c, slots, _expression(sketch, i, c.Name)))
    except Exception as exc:
        warn("constraints on the helpers of curve %d not read: %s" % (geo + 1, exc))
    return out


def _restore_helper_ties(sketch, geo, ties):
    """The constraints `ties` (_helper_ties) back on the helpers curve `geo` now has, with
    their names, values and expressions; one the solver calls redundant or conflicting is
    taken back (a warning says so)."""
    from . import sketch_draw_helpers as dh

    kept = 0
    try:
        single = {role: ids[0] for role, ids in dh.aligned_to(sketch, geo).items() if len(ids) == 1}
        sketch_solved.solve(sketch)
        flagged = len(_flagged(sketch, partly=False))
        for con, slots, expression in ties:
            refs = []
            for kind, what in slots:
                if kind == "role":
                    refs.append(single.get(what))
                elif kind == "main":
                    refs.append(geo)
                elif kind == "raw":
                    refs.append(what)
                else:
                    refs.append(_index_by_id(sketch, what))
            what = "%s %s" % (con.Type, con.Name or "")
            if any(r is None for r in refs):
                warn("%s not kept: a curve it named is gone" % what.strip())
                continue
            con.First, con.Second, con.Third = refs
            index = sketch_solved.add(sketch, con)
            sketch_solved.solve(sketch)
            if len(_flagged(sketch, partly=False)) > flagged:
                sketch.delConstraint(index, True)
                sketch_solved.solve(sketch)
                warn("%s not kept: it no longer fits the sketch" % what.strip())
                continue
            if expression:
                path = "Constraints[%d]" % index  # (by its name fails for one with a dot)
                try:
                    sketch.setExpression(path, expression)
                except Exception as exc:
                    warn("%s no longer follows %s (%s)" % (what.strip(), expression, exc))
            kept += 1
        if kept:
            log("%d constraint(s) on the helpers of curve %d kept" % (kept, geo + 1))
    except Exception as exc:
        warn("constraints on the helpers of curve %d not kept: %s" % (geo + 1, exc))


def _geometry_id(sketch, index):
    """The sketch's own id of curve `index` (kept when the curve is changed in place:
    sketch_geometry.set_geometry); its tag where FreeCAD gives no id."""
    try:
        return ("id", sketch.getGeometryId(index))
    except Exception:
        return ("tag", sketch.Geometry[index].Tag)


def _trim_freecad(sketch, geo, g, point, piece):
    """FreeCAD's own trim (ellipses, splines...; a whole closed curve nothing crosses twice),
    then what it left of the piece goes too: FreeCAD's trim also stops at the curve's own
    helpers (an ellipse's axis ends lie on it), so a click on an ellipse's half took a quarter
    and the arc left ran on round into the piece (the sketch bug hunt, 2026-12-18). A bit
    wholly inside the piece is deleted; one that runs into it is trimmed again there."""
    import FreeCAD as App

    carrier = g.copy()
    if piece is None and g.TypeId in HELPED_TYPES:
        # a closed curve nothing crosses twice: the whole curve is the piece (the preview
        # shows it so); FreeCAD's trim cut an ellipse at its own axis ends and left three
        # quarters of it (the sketch bug hunt, 2026-12-18)
        sketch.delGeometries([geo])
        return
    if g.TypeId in ("Part::GeomEllipse", "Part::GeomArcOfEllipse"):
        # its axes go first (FreeCAD's trim deletes them anyway, _helpers_after gives them
        # back): the trim stopped at an axis's end, and a sliver of up to 1/48 of the piece
        # there was left, or the next trim failed (the bug hunt of 2026-12-21)
        from . import sketch_draw_helpers as dh

        own = sorted({i for ids in dh.aligned_to(sketch, geo).values() for i in ids})
        if own:
            gid = _geometry_id(sketch, geo)
            sketch.delGeometries(own)
            geo = _index_by_id(sketch, gid)
    sketch_split.trim(sketch, geo, App.Vector(point[0], point[1], 0))
    if piece is None:
        return  # a whole closed curve: FreeCAD's trim deletes it
    for _ in range(6):
        whole, partly = _left_in_piece(sketch, carrier, piece)
        if whole:
            sketch.delGeometries(whole)
            log("Trim: %d bit(s) left by FreeCAD's trim inside the piece removed" % len(whole))
        if not partly:
            return
        index, at = partly[0]
        sketch_split.trim(sketch, index, at)
        log("Trim: the rest of the piece trimmed (FreeCAD's trim stopped at a helper)")
    warn("Trim: part of the piece may be left (FreeCAD's trim kept stopping short)")


ARC_OF = {
    "Part::GeomEllipse": "Part::GeomArcOfEllipse",
    "Part::GeomCircle": "Part::GeomArcOfCircle",
}


def _left_in_piece(sketch, carrier, piece, samples=48):
    """What FreeCAD's trim left of the piece (t0, t1, closed) of curve `carrier` (the curve
    before the trim): ([indices of curves wholly inside it], [(index, a point of it inside
    the piece)] of curves running into it). Only the sketch's own curves lying on `carrier`
    count (no helpers: build.internal_geometry)."""
    import FreeCAD as App

    t0, t1, closed = piece
    first, last = carrier.FirstParameter, carrier.LastParameter
    period = last - first
    span = t1 - t0
    eps = 1e-7 * max(1.0, abs(span))

    def inside(t):
        if closed:
            return eps < (t - t0) % period < span - eps
        return t0 + eps < t < t1 - eps

    kinds = {carrier.TypeId, ARC_OF.get(carrier.TypeId, carrier.TypeId)}
    helpers = build.internal_geometry(sketch)
    whole, partly = [], []
    for index, other in enumerate(sketch.Geometry):
        if index in helpers or other.TypeId not in kinds:
            continue
        try:
            a, b = other.FirstParameter, other.LastParameter
            points = [other.value(a + (b - a) * (k + 0.5) / samples) for k in range(samples)]
            params = []
            for p in points:
                t = carrier.parameter(p)
                if (carrier.value(t) - p).Length > 1e-7:
                    params = None  # not on the curve that was trimmed
                    break
                params.append(t)
        except Exception:
            continue
        if not params:
            continue
        flags = [inside(t) for t in params]
        if all(flags):
            whole.append(index)
        elif any(flags):
            run = [k for k, f in enumerate(flags) if f]
            p = points[run[len(run) // 2]]
            partly.append((index, App.Vector(p.x, p.y, 0)))
    return whole, partly


def _same_curve(before, sketch, geo):
    """The curve at index `geo` is still `before` (the trim changed nothing)."""
    try:
        after = sketch.Geometry[geo]
        if after.TypeId != before.TypeId:
            return False
        return (
            abs(after.FirstParameter - before.FirstParameter) < 1e-9
            and abs(after.LastParameter - before.LastParameter) < 1e-9
            and (after.value(after.FirstParameter) - before.value(before.FirstParameter)).Length
            < 1e-9
        )
    except Exception:
        return False


TOOLS = {cls.command: cls for cls in (Trim, Extend, Break)}


# -- the Done panel -------------------------------------------------------------------------------
_PANEL = {}


def done_panel(tool):
    """The panel of Trim, Extend or Break: what to click, how many so far, Done. Made on
    first use: sketch_move_tool (its ToolPanel) needs FreeCAD's GUI, and the headless Trim
    check (Fission180Tests/headless/trim_accuracy_check.py) imports this module."""
    if "class" not in _PANEL:
        _PANEL["class"] = _done_panel_class()
    if tool.title not in _PANEL:
        word = "".join(ch for ch in tool.title if ch.isalnum())  # (a style sheet's name)
        _PANEL[tool.title] = type(
            "%sPanel" % word,
            (_PANEL["class"],),
            {"TITLE": tool.panel_title, "NAME": "Fission180Sketch%sPanel" % word},
        )
    return _PANEL[tool.title](tool)


def _done_panel_class():
    from . import sketch_panel_buttons
    from .compat import QtWidgets
    from .sketch_move_tool import ToolPanel

    class DonePanel(ToolPanel):
        """TRIM / EXTEND / BREAK: what to click, the count, Done (no Cancel: each click is
        its own undo step; Ctrl+Z takes one back)."""

        def __init__(self, tool):
            super().__init__(tool)
            self.ok.setText(tr("Done"))
            self.ok.setToolTip(tr("Finish {tool} (Esc or Enter does too)", tool=tool.title))
            # (the buttons float above the Tasks panel's scroll area: not children of the panel)
            cancel = sketch_panel_buttons.find(self, self.NAME + "Cancel", QtWidgets.QPushButton)
            if cancel is not None:
                cancel.hide()
            self.message.hide()  # (no notes: refusals show by the pointer)
            self.refresh()

        def build(self):
            self.text = QtWidgets.QLabel(self.tool.panel_text)
            self.text.setObjectName(self.NAME + "Text")
            self.text.setWordWrap(True)
            self.form.addRow(self.text)
            self.count = QtWidgets.QLabel("")
            self.count.setObjectName(self.NAME + "Count")
            self.count.setStyleSheet("color: #aab4c3;")
            self.form.addRow(self.count)

        def refresh(self):
            try:
                text = self.tool.done_text
                self.count.setText(text.replace("{count}", str(self.tool.done)))  # no-tr
                self.count.setVisible(bool(text))
            except RuntimeError:
                pass  # the panel went with FreeCAD's sketch panel
            except Exception as exc:
                warn("%s panel: %s" % (self.tool.title, exc))

    return DonePanel
