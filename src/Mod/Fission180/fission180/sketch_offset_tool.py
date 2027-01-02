# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's sketch Offset (SKETCH > MODIFY > Offset, key O) on Fission 180's own sketch
handler (sketch_draw.DrawTool), with Fusion's OFFSET panel.

Fusion (Autodesk help "Offset sketch geometry"; Luca's screen capture of the panel): pick
the curves, set the distance by dragging or typing it, Direction One Side or Symmetric,
Flip for the other side, OK. With Chain Selection on, one click takes the curves joined
end to end with the clicked one; off, each click takes just that curve and several can be
picked. A click on a picked curve drops it. Corners stay sharp. After OK the offset
keeps its distance as a dimension that can be changed.

Here:
- Clicks on curves of the sketch (projected ones too) pick or drop them; curves selected
  before the command are taken as they are. The picked curves are yellow; the curve (or
  chain) under the pointer shows what a click would add, in red what it would drop.
- Once curves are picked the offset shows at the last distance used (or a round tenth of the
  curves' size) on the right of the first curve (outside a closed chain). The pointer does
  not size it (Luca, 2026-11-10, of the sketch fillet: "it follows your mouse. Why? theres
  zero control that way"): a blue arrow on the offset drags the distance; a number typed (the
  box by the arrow, or Distance in the panel) sets it; a click (or a drag) off the curves puts
  the offset through that point.
- The distance has a sign (reported 2026-12-31: "it has no negative ... after i drag it all the
  way to zero and go past it, it just start counting back up. that is NOT how a cad program
  should be working"). More than 0 is the side the arrow starts on (the right of an open
  chain, outside a closed one), less than 0 the other side (inside). It is one number: the
  arrow, the preview, both boxes and what OK makes all read it, and there is no side kept
  beside it that could say something else. Flip changes its sign. At 0 there is no offset and
  OK is not possible. Symmetric has no sides: only the size counts, and its arrow stops at 0.
- OK, Enter or OK in the right-click menu makes it, one undo step "Offset"; Cancel or Esc
  makes nothing. O again, or another sketch tool, ends it without making anything.
- An inner offset wider than the curves allow stops at the largest that fits (Luca's rule
  for every value with a limit, parity/sketch.md); the note by the pointer says so.
- The curves, the offset and its dimension are made by sketch_offset_build; the maths is
  sketch_offset_core (unit tested).

Never lets an exception out of an event handler (warn() and carry on).
"""

import math

import FreeCAD as App
import FreeCADGui as Gui

from . import design_units
from . import log, sketch_panel_buttons, sketch_select, sketch_select_core, theme, ui_icon
from . import value_limits, warn
from . import sketch_draw as draw
from . import sketch_offset_build as build
from . import sketch_offset_core as core
from .compat import QtCore, QtWidgets
from .sketch_draw import LENGTH, Field
from .i18n import tfmt, tjoin, tr

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180/SketchOffset"  # no-tr
ONE_SIDE, SYMMETRIC = tr("One Side"), tr("Symmetric")
DIRECTIONS = (ONE_SIDE, SYMMETRIC)
TINY = 1e-6

_last = {"curves": [], "distance": None, "note": ""}


def last_offset():
    """The curves the last Offset worked on (geometry indices in order; tests and
    diagnostics)."""
    return sorted(_last["curves"])


def chain_selection():
    """Chain Selection is on (remembered between sessions, like the palette's options)."""
    try:
        return App.ParamGet(PARAMS).GetBool("ChainSelection", True)
    except Exception:
        return True


def set_chain_selection(on):
    try:
        App.ParamGet(PARAMS).SetBool("ChainSelection", bool(on))
    except Exception as exc:
        warn("Offset: %s" % exc)


STAYS = (
    tr("The offset of a spline, an ellipse or a conic stays as it is made: it has no dimension and "
    "does not follow when the original changes. Offset again then.")
)


# said where the distance is 0 (typed, or the arrow dragged back onto the curves)
ZERO = tr(
    "the distance is 0, so there is no offset. Type more than 0 for one side, less than 0 for "
    "the other"
)


class SideField(Field):
    """The Distance box: the one that takes 0 and less than 0 (the other side of the curves).
    It shows the distance the offset is made with, as the panel's Distance does."""

    def shown(self):
        if self.value is not None:
            return draw._length_text(self.value)
        return super().shown()

    def _limits(self, value):
        if not math.isfinite(value):
            raise ValueError(tr("That is not a distance."))


class SketchOffset(draw.DrawTool):
    title = tr("Offset")
    command = "Fission180_SketchOffset"
    repeat = False  # Fusion's Offset ends with OK
    snap_dot = False  # it picks curves: they light up instead
    direction = ONE_SIDE  # the direction used last (this session)

    def __init__(self, session):
        super().__init__(session)
        self.curves = []  # picked curves (geometry indices; projected ones from -3), in order
        self.hover = []  # what a click at the pointer would pick or drop
        self.hover_drops = False
        self.panel = None
        self.made = {}
        self.note = ""  # a limit reached, said under the boxes and by the pointer
        self.chain = chain_selection()
        self.pointer_at = None  # sketch point of the last move over the view
        self._model = None  # ({geo: core curve}, chains) of the picks
        self._kinds = None  # {geo: (kind, ends)} of the whole sketch, for chain selection
        self._largest = {}
        self._kept = None  # (model, what was asked, held, note): the last answer of _held
        self._press_hit = None
        self._hover_hit = None
        self._dragging = False
        self._pending = None
        # the distance dragged on the arrow (a typed one is the box's), with its sign: more
        # than 0 is the right of each chain (outside a closed one), less than 0 the left
        self.size = None
        self.arrows = None
        self._grab = None
        self._view_map = None

    # -- life cycle ------------------------------------------------------------------------
    def start(self):
        from .sketch_value_arrow import Arrows

        self.arrows = Arrows(self.session)
        super().start()
        try:
            self.panel = OffsetPanel(self)
        except Exception as exc:
            warn("Offset: %s" % exc)
            self.panel = None

    def stop(self):
        panel, self.panel = self.panel, None
        if panel is not None:
            panel.close_box()
        arrows, self.arrows = self.arrows, None
        if arrows is not None:
            arrows.remove()
        super().stop()

    def changed(self):
        super().changed()
        self._kinds = None
        self._model = None

    def undone(self):
        """Ctrl+Z / Ctrl+Y while the tool runs: picks of curves that are gone are dropped."""
        self._geometry = None
        self._kinds = None
        self._model = None
        count = len(self.sketch.Geometry)
        self.curves = [g for g in self.curves if g < 0 or g < count]
        self.curves = [g for g in self.curves if self._usable(g)]
        self._picks_changed()

    def steps(self):
        return 1

    def fields(self):
        return [SideField("distance", LENGTH)] if self.curves else []

    def prompt(self):
        if not self.curves:
            if self.chain:
                return tr("click a curve to offset (the curves joined to it come too).")
            return tr("click the curves to offset.")
        if self.note:
            if self.possible():
                return tr("{note} (Enter makes it).", note=self.note)
            return tfmt("{note}.", note=self.note)
        return (
            tr("drag the arrow or type the distance, less than 0 for the other side (a click off "
            "the curves puts the offset there); OK or Enter makes it.")
        )

    # -- the picks ------------------------------------------------------------------------------
    def _usable(self, geo):
        """A curve of the sketch (or a projected one); not the axes, not a point."""
        try:
            if geo in (-1, -2):
                return False
            from .sketch_build import geometry

            return geometry(self.sketch, geo).TypeId in build.KINDS
        except Exception:
            return False

    def _curve_at(self, raw):
        """The sketch curve under the pointer (not the axes), or None."""
        geo = self.geometry()
        tol = draw.pick_pixels() * self._px()
        # the sketch's own curves first: a line clicked where it crosses an axis is the
        # line (the axis, just as near, used to win and the click was refused)
        hit = geo.curve_at(raw, tol, own=True)
        if hit is None:
            hit = geo.curve_at(raw, tol)  # a projected curve
            if hit is None or hit[0] in (-1, -2):
                return None
        return hit[0]

    def _chain_of(self, geo):
        if not self.chain:
            return [geo]
        if self._kinds is None:
            self._kinds = sketch_select.curves_of(self.sketch)
        found = sketch_select_core.chain(self._kinds, geo)
        return found or [geo]

    def _group(self, geo):
        """(the curves a click on `geo` adds or drops, True when it drops)."""
        if geo in self.curves:
            if not self.chain:
                return [geo], True
            picked = {g: self._kinds_of(g) for g in self.curves}
            found = sketch_select_core.chain(picked, geo)
            return (found or [geo]), True
        return [g for g in self._chain_of(geo) if g not in self.curves], False

    def _kinds_of(self, geo):
        if self._kinds is None:
            self._kinds = sketch_select.curves_of(self.sketch)
        return self._kinds.get(geo, ("normal", []))

    def toggle(self, geo):
        group, drops = self._group(geo)
        if drops:
            self.curves = [g for g in self.curves if g not in group]
        else:
            bad = [g for g in group if not self._usable(g)]
            if bad:
                if len(group) == 1:
                    self.say(tr("only curves can be offset."))
                else:
                    self.say(
                        tr("that chain has something in it that cannot be offset. Untick Chain "
                        "Selection to pick its curves one by one.")
                    )
                return
            self.curves += group
        self._picks_changed()

    def use_selection(self, selection):
        """Curves selected before the command are the picks, as they are (Fusion takes a
        selection made before a command; that no chain is added: Guess)."""
        picked = []
        for geo, pos in selection:
            if pos == 0 and self._usable(geo) and geo not in picked:
                picked.append(geo)
        if not picked:
            return
        self.curves = picked
        try:
            Gui.Selection.clearSelection()  # the picks show in the tool's own colour
        except Exception:
            pass
        self._picks_changed()

    def clear_picks(self):
        self.curves = []
        self._picks_changed()

    def _picks_changed(self):
        self._model = None
        self._largest = {}
        self.note = ""
        _last["curves"] = list(self.curves)
        if bool(self.curves) != bool(self.boxes.fields):
            self.boxes.set_fields(self.fields())
        self.hover, self.hover_drops = [], False
        self._hover_hit = None
        self._show()
        self._tell()

    def model(self):
        """({geo: core curve}, chains) of the picks."""
        if self._model is None:
            from .sketch_build import geometry

            curves = {}
            for geo in self.curves:
                curve = build.curve_of(geometry(self.sketch, geo))
                if curve is not None:
                    curves[geo] = curve
            order = [g for g in self.curves if g in curves]
            self._model = (curves, core.chains(curves, order=order))
        return self._model

    def stays(self):
        """What is said when the offset will not follow its original (a spline, an ellipse or a
        conic is in the chain: sketch_offset_build), or ""."""
        curves, found = self.model()
        return STAYS if any(build.has_smooth(chain, curves) for chain in found) else ""

    # -- the distance ----------------------------------------------------------------------------
    def ways(self, d):
        """The signed distances that `d` stands for: itself, or that far on both sides."""
        if SketchOffset.direction == SYMMETRIC:
            return (abs(d), -abs(d))
        return (d,)

    @property
    def side(self):
        """+1 when the offset is on the right of each chain (outside a closed one), -1 on the
        left: nothing but the sign of the distance."""
        return -1 if (self.wanted()[0] or 0.0) < 0 else 1

    def _set(self, value, typed, formula=None):
        """The distance from now on, with its sign. `typed`: typed, or kept by a click (the
        boxes show it as theirs); else dragged on the arrow. What was being typed goes, and so
        does a formula typed before (the offset's dimension followed it all the same)."""
        f = self.boxes.field("distance")
        if f is None:
            return
        if typed:
            f.typed = float(value)
        else:
            self.size, f.typed = float(value), None
        f.formula = formula
        self.boxes.typing = None

    def _from_pointer(self, point):
        """The distance, with its sign, of the offset that runs through the pointer, or None."""
        curves, found = self.model()
        if not found:
            return None
        got = core.pointer(found, curves, point)
        if got is None or got[0] <= TINY:
            return None
        step = value_limits.step_for()
        distance, side = max(round(got[0] / step) * step, step), got[1]
        return distance if SketchOffset.direction == SYMMETRIC else side * distance

    def wanted(self):
        """(the distance asked for, with its sign; whether it was typed): typed (or kept by a
        click), else the one dragged on the arrow, else the last one used (or a round tenth of
        the curves' size) on the side the arrow starts on. The pointer never sizes it."""
        f = self.boxes.field("distance")
        if f is not None and f.typed is not None:
            return f.typed, True
        if self.size is not None:
            return self.size, False
        if _last["distance"]:
            return _last["distance"], False
        curves, _found = self.model()
        size = core.nice(0.1 * core.size(list(curves.values())) or 10.0)
        return design_units.start_length(size), False

    def distance(self):
        """The distance the offset is made with: its sign says the side, its size is held at
        the largest that fits there; 0: no offset; None: none fits on that side. Symmetric has
        no sides: only the size."""
        d, typed = self.wanted()
        if d is not None and SketchOffset.direction == SYMMETRIC:
            d = abs(d)
        return self._held(d, typed)

    def possible(self):
        """True when OK has something to make."""
        d = self.distance() if self.curves else None
        return d is not None and abs(d) > TINY

    def _held(self, d, typed):
        before = self.note
        model = self.model()
        asked = (d, typed, SketchOffset.direction)
        if self._kept is not None and self._kept[0] is model and self._kept[1] == asked:
            held, self.note = self._kept[2:]  # (asked several times at every step of a drag)
            if self.note != before:
                self._tell()
            return held
        self.note = ""
        held = d
        try:
            curves, found = model
            if d is not None and abs(d) <= TINY:
                held = 0.0
                self.note = ZERO
            elif d is not None and found:
                failing = [w for w in self.ways(d) if not core.works(found, curves, w)]
                if failing:
                    sides = [1 if w > 0 else -1 for w in failing]
                    key = (tuple(self.curves), tuple(sides))
                    if key not in self._largest:
                        step = value_limits.step_for()
                        self._largest[key] = core.largest_step(found, curves, sides, abs(d), step)
                    cap = self._largest[key]
                    if cap is None:
                        held = None
                        self.note = tr("these curves cannot be offset to that side")
                    else:
                        held = math.copysign(cap, d)
                        if typed:
                            self.note = value_limits.note_typed(d, held)
                        else:
                            self.note = value_limits.note_reached(held, "hi" if d > 0 else "lo")
        except Exception as exc:
            warn("Offset: %s" % exc)
        self._kept = (model, asked, held, self.note)
        if self.note != before:
            self._tell()
        return held

    def results(self, d):
        """[(chain, [offset curves])] of the signed distance `d`, for every side it stands for
        (OffsetError when it cannot be made)."""
        curves, found = self.model()
        out = []
        for chain in found:
            for way in self.ways(d):
                out.append((chain, core.offset(chain, curves, way)))
        return out

    def keep(self, point):
        """A click (or drag) off the curves: the pointer's distance, its side with it."""
        got = self._from_pointer(point)
        if got is None:
            return
        self._set(got, typed=True)
        self.boxes.refresh()

    def flip(self):
        """Flip: the same size on the other side, so the number shown changes its sign (the
        number alone says the side: they cannot say different things)."""
        if not self.curves:
            return
        if SketchOffset.direction == SYMMETRIC:
            self.say(tr("Symmetric offsets both sides: Flip changes nothing."))
            return
        d = self.distance()  # (the number shown: one that did not fit is shown held)
        if d is None:
            d = self.wanted()[0]
        f = self.boxes.field("distance")
        formula = f.formula if f is not None and f.typed == d else None
        if formula:
            formula = "-(%s)" % formula  # (the dimension goes on following the parameter)
        self._set(-d, typed=True, formula=formula)
        self._show()
        self._tell()

    def set_direction(self, direction):
        if direction in DIRECTIONS:
            SketchOffset.direction = direction
            self._largest = {}
            self._show()
            self._tell()

    def set_chain(self, on):
        self.chain = bool(on)
        set_chain_selection(on)
        self.hover = []
        self._tell()

    def typed_in_panel(self, value):
        """Distance in the panel: the same signed number as the box by the arrow (0 on the way
        to 0.5 only takes the preview away)."""
        if value is None or not math.isfinite(value):
            return
        self._set(value, typed=True)
        self._show()
        self._tell()

    # -- the mouse --------------------------------------------------------------------------------
    def _where(self, snap):
        """The point the pointer gives: a sketch point it snapped to, else the pointer."""
        if snap.key is not None or snap.target is not None:
            return tuple(snap.point)
        return tuple(snap.raw)

    def snap_for(self, view, event):
        self._view_map = view
        return super().snap_for(view, event)

    def _arrow_at(self, view):
        if self.arrows is None or view is None or not self.curves:
            return None
        try:
            from .sketch_move_handles import pointer_pixels

            return self.arrows.at(pointer_pixels(view))
        except Exception:
            return None

    def moved(self, snap):
        self.pointer_at = self._where(snap)
        on_arrow = self._arrow_at(self._view_map)
        if self.arrows is not None:
            self.arrows.light(on_arrow)
        hit = None if on_arrow else self._curve_at(snap.raw)
        if hit != self._hover_hit:
            self._hover_hit = hit
            if hit is not None:
                self.hover, self.hover_drops = self._group(hit)
            else:
                self.hover, self.hover_drops = [], False
            self._show()

    def pressed(self, snap, view):
        self._grab = None
        if self._arrow_at(view) == "distance":
            self._start_grab(view)
            return
        self._press_hit = self._curve_at(snap.raw)
        self._dragging = self._press_hit is None and bool(self.curves)
        if self._dragging:
            self.keep(self._where(snap))
            self._show()

    # -- the arrow ----------------------------------------------------------------------------
    def _arrow_base(self):
        """(base, normal) the arrow's distance is measured from: the middle of the first curve
        and the way the distance grows there (the right of its chain, outside a closed one);
        None when nothing is picked."""
        curves, found = self.model()
        if not found:
            return None
        key, rev = found[0].items[0]
        first = curves[key]
        poly = core.points(first)
        if first[0] == core.LINE:
            base = ((poly[0][0] + poly[-1][0]) / 2.0, (poly[0][1] + poly[-1][1]) / 2.0)
        else:
            base = poly[len(poly) // 2]
        return base, core.right_at(first, rev, base)

    def _arrow_spot(self, d):
        """(foot, direction) of the distance arrow for the offset at `d`: on the offset of the
        first curve, across from that curve's middle, pointing away from it. With no offset (0,
        or nothing fits on that side) it stands on the curve itself and points the way the
        distance grows, so it can be dragged out again. None when nothing is picked."""
        at = self._arrow_base()
        if at is None:
            return None
        base, n = at
        if d is None or abs(d) <= TINY:
            return base, n
        results = self.results(d)
        foot, _gap, _where = core.nearest_on(results[0][1][0], base)
        return foot, n if d > 0 else (-n[0], -n[1])

    def _start_grab(self, view):
        d = self.distance() or 0.0
        at = self._arrow_base()
        if at is None:
            return
        base, n = at
        raw = view.raw
        along = (raw[0] - base[0]) * n[0] + (raw[1] - base[1]) * n[1]
        self._grab = {"base": base, "dir": n, "offset": along - d}
        self._dragging = False
        self._press_hit = None
        if self.arrows is not None:
            self.arrows.light("distance")

    def _drag(self, view):
        """The arrow dragged: the distance is how far the pointer is from the curve, the way
        the distance grows (less where on the arrow it was grabbed). One line for the whole
        drag: through the curve the number goes on down through 0 into the negative, and the
        offset with it. Symmetric has no other side: it stops at 0."""
        g = self._grab
        base, n = g["base"], g["dir"]
        raw = view.raw
        d = (raw[0] - base[0]) * n[0] + (raw[1] - base[1]) * n[1] - g["offset"]
        if SketchOffset.direction == SYMMETRIC:
            d = max(d, 0.0)
        step = value_limits.step_for()
        self._set(round(d / step) * step, typed=False)
        self._show()
        self._tell()

    def dragged(self, snap, view):
        if self._grab is not None:
            if view is not None:
                self._drag(view)
            return
        if self._dragging:
            self.pointer_at = self._where(snap)
            self.keep(self.pointer_at)
            self._show()
            return
        self.moved(snap)
        self.boxes.refresh()

    def released(self, press_snap, snap, moved):
        if self._grab is not None:
            self._grab = None
            if self.arrows is not None:
                self.arrows.light(None)
            log("Offset: arrow dragged: %.6g mm" % (self.distance() or 0.0))
            self._show()
            self._tell()
            return
        hit, self._press_hit = self._press_hit, None
        if self._dragging:
            self._dragging = False
            self.keep(self._where(snap))
            self._show()
            self._tell()
            return
        if hit is not None:
            self.toggle(hit)
            return
        self.say(tr("click a curve of the sketch."))

    # -- keys ------------------------------------------------------------------------------------
    def key(self, obj, event):
        f = self.boxes.field("distance")
        before = f.typed if f is not None else None
        used = super().key(obj, event)
        if self.active and f is not None and f.typed != before:
            self._show()  # (Tab took the number typed: the preview and the panel follow it)
            self._tell()
        return used

    def enter(self):
        """Enter: OK (a value being typed is taken first). With nothing picked it ends the
        tool (False: the sketch's Enter handling does it)."""
        if self.boxes.typing is not None and not self.boxes.take():
            return True
        if not self.curves:
            return False
        self.accept()
        return True

    def on_finish(self):
        """OK in the right-click menu: made, if there is something to make."""
        if self.curves:
            self.accept()

    # -- the preview -------------------------------------------------------------------------------
    def _show(self):
        if not self.active:
            return  # (the preview's nodes went with the tool: never put back in the view)
        try:
            self._show_now()
        except Exception as exc:
            warn("Offset: %s" % exc)
        if self.panel is not None:
            self.panel.refresh()

    def _show_now(self):
        # the curves' polylines are kept until the sketch changes (S13-05: 60 picked curves
        # copied the whole sketch 60 times on every drag step of the arrow)
        picked = [self.curve_points(g) for g in self.curves]
        hover = [self.curve_points(g) for g in self.hover]
        drawn = []
        f = self.boxes.field("distance")
        spot = None
        if self.curves:
            d = self.distance()
            try:
                if d is not None and abs(d) > TINY:
                    for _chain, moved in self.results(d):
                        drawn += [core.points(c) for c in moved]
                spot = self._arrow_spot(d)
            except core.OffsetError as exc:
                self.note = str(exc)
                self._tell()
            if f is not None:
                f.value = d  # shown in the box by the arrow (the pointer does not size it)
                f.anchor = self._anchor(drawn)
        arrow = None
        if self.arrows is not None:
            if spot is not None:
                arrow = self.arrows.place("distance", spot[0], spot[1])
            else:
                self.arrows.keep_only(())
        if f is not None and arrow is not None:
            f.anchor = arrow.tip()
        self.preview.show(
            curves=drawn,
            picked=[p for p in picked if p],
            marks=[p for p in hover if p] if not self.hover_drops else [],
            remove=[p for p in hover if p] if self.hover_drops else [],
        )
        self.boxes.refresh()

    def _anchor(self, drawn):
        """Where the value box sits: on the offset, nearest to the pointer."""
        if not drawn:
            return None
        at = self.pointer_at
        best = None
        for poly in drawn:
            for p in poly:
                d = (p[0] - at[0]) ** 2 + (p[1] - at[1]) ** 2 if at is not None else 0.0
                if best is None or d < best[0]:
                    best = (d, p)
            if at is None:
                break
        if at is None:
            poly = drawn[0]
            return poly[len(poly) // 2]
        return best[1]

    # -- making it ---------------------------------------------------------------------------------
    def accept(self):
        """OK: make the offset (one undo step "Offset") and end the tool."""
        if self.boxes.typing is not None and not self.boxes.take():
            return
        if not self.curves:
            self.say(tr("click the curves to offset first."))
            return
        d = self.distance()
        if d is None or abs(d) <= TINY:
            self._show()  # (0 typed by the arrow: the preview goes, the panel says why)
            self.say(tfmt("{note}.", note=self.note or tr("type the distance")))
            return
        try:
            results = self.results(d)
        except core.OffsetError as exc:
            self.say(str(exc))
            return
        self._pending = (d, results)
        self.make()  # ends the tool when it worked
        if self.active:
            self.say(tr("the sketch did not take the offset (the report says why)."))

    def build(self, construction):
        d, results = self._pending
        curves, found = self.model()
        # (a dimension of a sketch is a size: the side is where the curves are)
        made = build.add_offset(self.sketch, found, curves, results, abs(d), construction)
        made["distance"] = d
        made["direction"] = SketchOffset.direction
        made["picks"] = list(self.curves)
        self.made = made
        return []

    def after_make(self, kept):
        try:
            from . import sketch_helpers

            sketch_helpers.made(self.session)  # its square lines are hidden helper lines
        except Exception as exc:
            warn("Offset: %s" % exc)
        _last["distance"] = abs(self.made.get("distance") or 0.0)  # (the next starts outside)
        _last["curves"] = list(self.curves)
        _last["note"] = self.note
        log(
            "Offset: %d curve(s) offset by %.4g mm%s (%d new curves)"
            % (
                len(self.curves),
                self.made.get("distance", 0.0),
                " on both sides" if self.made.get("direction") == SYMMETRIC else "",
                len(self.made.get("curves", [])),
            )
        )
        if self.note:
            # by the pointer once the tool has ended (its own text goes with it)
            from . import commands

            text = tr("Offset: {note}.", note=self.note)
            QtCore.QTimer.singleShot(0, lambda: commands.tell(text))  # it logs it too

    def state(self):
        out = super().state()
        out.update(
            {
                "curves": list(self.curves),
                "chain": self.chain,
                "direction": SketchOffset.direction,
                "side": self.side,
                "note": self.note,
                "made": dict(self.made),
            }
        )
        return out


# -- the OFFSET panel -----------------------------------------------------------------------------
class OffsetPanel(theme.OwnBackground, QtWidgets.QFrame):
    """Fusion's OFFSET panel, at the top of the sketch panel (above the SKETCH PALETTE):
    Curves (how many are picked, x to clear), Chain Selection, Direction, Flip, Distance,
    OK (greyed until curves are picked) and Cancel. Its buttons never take the keyboard:
    Esc, Enter and typed values stay with the 3D view."""

    def __init__(self, tool):
        from . import sketch_palette
        from .taskui import DistanceField

        panel = sketch_palette.sketch_panel()
        if panel is None or panel.layout() is None:
            raise RuntimeError("the sketch panel is not there: no OFFSET panel")  # no-tr
        super().__init__(panel)
        self.tool = tool
        self.setObjectName("Fission180OffsetPanel")
        self.setStyleSheet(
            sketch_palette.STYLE.replace("Fission180SketchPalette", self.objectName()) + _BUTTONS
        )
        layout = QtWidgets.QFormLayout(self)
        title = QtWidgets.QLabel(tr("OFFSET"))
        title.setProperty("role", "title")
        layout.addRow(title)

        row = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(4)
        self.curves = QtWidgets.QPushButton(tr("Select"))
        self.curves.setIcon(ui_icon("select"))
        self.curves.setObjectName("Fission180OffsetCurves")
        self.curves.setToolTip(
            tr("Click curves in the sketch to pick them; a click on a picked curve drops it")
        )
        self.curves.setStyleSheet(_ACTIVE)
        self.clear = QtWidgets.QToolButton()
        self.clear.setObjectName("Fission180OffsetClear")
        self.clear.setIcon(ui_icon("panel_close"))
        self.clear.setToolTip(tr("Drop the picked curves"))
        self.clear.clicked.connect(lambda *_: self._later(self.tool.clear_picks))
        line.addWidget(self.curves, 1)
        line.addWidget(self.clear)
        layout.addRow(tr("Curves"), row)

        self.chain = QtWidgets.QCheckBox()
        self.chain.setObjectName("Fission180OffsetChain")
        self.chain.setChecked(tool.chain)
        self.chain.setToolTip(
            tr("On: a click takes the curves joined end to end with the clicked one. "
            "Off: each click takes just that curve.")
        )
        self.chain.toggled.connect(lambda on: self._guarded(self.tool.set_chain, on))
        layout.addRow(tr("Chain Selection"), self.chain)

        self.direction = QtWidgets.QComboBox()
        self.direction.setObjectName("Fission180OffsetDirection")
        self.direction.addItems(list(DIRECTIONS))
        self.direction.setCurrentText(SketchOffset.direction)
        self.direction.setToolTip(tr("One Side: on the side you choose. Symmetric: on both sides."))
        self.direction.currentTextChanged.connect(
            lambda _text: self._guarded(self.tool.set_direction, self.direction.currentText())
        )
        layout.addRow(tr("Direction"), self.direction)

        self.flip = QtWidgets.QToolButton()
        self.flip.setObjectName("Fission180OffsetFlip")
        self.flip.setText("⇅")
        self.flip.setToolTip(tr("Put the offset on the other side (the distance changes its sign)"))
        self.flip.clicked.connect(lambda *_: self._later(self.tool.flip))
        layout.addRow(tr("Flip"), self.flip)

        self.distance = DistanceField(1.0, on_change=self._typed)
        self.distance.widget.setObjectName("Fission180OffsetDistance")
        self.distance.widget.setToolTip(
            tr("The offset distance (or type it by the arrow). Less than 0 is the other side: "
            "inside a closed shape.")
        )
        layout.addRow(tr("Distance"), self.distance.widget)

        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180OffsetMessage")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #9fd2ff;")
        layout.addRow(self.message)

        self.ok = QtWidgets.QPushButton(tr("OK"))
        self.ok.setObjectName("Fission180OffsetOK")
        self.ok.clicked.connect(lambda *_: self._later(self.tool.accept))
        # (Dark and Light draw a push button that cannot be clicked like any other, and these two looks must not change
        # without Luca's word: its word is greyed here, so a distance of 0 shows that there is nothing to make)
        self.ok.setStyleSheet(
            "QPushButton:disabled { color: %s; }" % theme.palette().get("disabled", "#7d8593")
        )
        cancel = QtWidgets.QPushButton(tr("Cancel"))
        cancel.setObjectName("Fission180OffsetCancel")
        cancel.clicked.connect(lambda *_: self._later(self.tool.stop))
        buttons = sketch_panel_buttons.box(self.ok, cancel)
        layout.addRow(buttons)
        for widget in self.findChildren(QtWidgets.QAbstractButton) + [self.direction]:
            widget.setFocusPolicy(QtCore.Qt.NoFocus)
        panel.layout().insertWidget(0, self)
        self.show()
        # OK / Cancel above the Tasks panel's scroll area, always in sight (a phone's window)
        sketch_panel_buttons.float_buttons(self, buttons)
        self.refresh()

    def keyPressEvent(self, event):
        # Enter in the Distance box: OK (it must not reach FreeCAD's sketch panel)
        try:
            if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                event.accept()
                if not event.isAutoRepeat():
                    self._later(self.tool.accept)
                return
        except Exception as exc:
            warn("Offset: %s" % exc)
        super().keyPressEvent(event)

    def refresh(self):
        try:
            tool = self.tool
            count = len(tool.curves)
            self.curves.setText(tr("{count} selected", count=count) if count else tr("Select"))
            self.clear.setVisible(bool(count))
            self.ok.setEnabled(tool.possible())
            self.flip.setEnabled(bool(count) and SketchOffset.direction == ONE_SIDE)
            self.distance.widget.setEnabled(bool(count))
            if self.direction.currentText() != SketchOffset.direction:
                self.direction.blockSignals(True)
                self.direction.setCurrentText(SketchOffset.direction)
                self.direction.blockSignals(False)
            if self.chain.isChecked() != tool.chain:
                self.chain.blockSignals(True)
                self.chain.setChecked(tool.chain)
                self.chain.blockSignals(False)
            if count and not self.distance.widget.hasFocus():
                d = tool.distance()
                if d is not None:
                    self.distance.set_value(d)
            note = tool.note[:1].upper() + tool.note[1:]
            text = tjoin("\n", [t for t in (note, tool.stays()) if t])
            self.message.setText(text)
            self.message.setVisible(bool(text))
        except RuntimeError:
            pass  # the panel went with FreeCAD's sketch panel
        except Exception as exc:
            warn("Offset panel: %s" % exc)

    def _typed(self, value):
        try:
            if self.distance.widget.hasFocus():
                self.tool.typed_in_panel(value)
        except Exception as exc:
            warn("Offset: %s" % exc)

    def _guarded(self, fn, *args):
        try:
            fn(*args)
        except Exception as exc:
            warn("Offset: %s" % exc)
        self._view_focus()

    def _later(self, fn):
        """Run after this click is done (OK and Cancel close this panel)."""

        def run():
            try:
                fn()
            except Exception as exc:
                warn("Offset: %s" % exc)

        QtCore.QTimer.singleShot(0, run)
        self._view_focus()

    def _view_focus(self):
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
#Fission180OffsetPanel QToolButton { color: #f5f5f5; background: #4a5568;
    border: 1px solid #56606f; border-radius: 2px; padding: 1px 6px; min-width: 18px; }
#Fission180OffsetPanel QToolButton:hover { background: #56647a; }
#Fission180OffsetPanel QToolButton:disabled { color: #7d8796; background: #3b4453; }
"""
