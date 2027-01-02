# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the timeline does to the document: roll the history marker, suppress,
delete, reorder and rename steps. No Qt here, so the golden-model builder and
headless tests run exactly the code behind the timeline's buttons and menus.

Every operation is one undo step. A step that breaks because of what the user did
(suppressing what it was built on, deleting its sketch) is shown red in the
timeline with the reason, like Fusion, instead of FreeCAD printing errors in the
Report view: the recomputes started here run with the Report view's error output
muted, and the timeline reads every step's state afterwards.
"""

import contextlib
import functools
import json
import re
import time

import FreeCAD as App

from . import busy, failed_steps, in_pieces, shape_id, step_makers
from . import timeline_core as core
from . import transactions
from . import change_log
from .bodies import at_origin_words, keeps_pieces
from .i18n import known_text, tfmt, tjoin, tr, trn

# Console observers that show messages to the user (FreeCAD's Report view, its
# notification pop-ups and the status bar).
QUIET_OBSERVERS = ("ReportOutput", "NotificationAreaObserver", "StatusBar")
QUIET_TYPES = ("Err", "Wrn", "Critical")

# Steps that are never in the timeline (origin, parameters, groups...).
NOT_STEPS = {
    "PartDesign::Body",
    "App::Origin",
    "App::Line",
    "App::Plane",
    "App::Point",
    "App::VarSet",
    "App::Part",
    "App::DocumentObjectGroup",
    "App::DocumentObjectGroupPython",
    "Spreadsheet::Sheet",
    "App::Link",
    "App::LinkGroup",
    "App::FeatureTest",
}
# Link properties that hold the body's history chain: PartDesign re-links them
# itself when steps move, so they are not "uses" for reordering.
CHAIN_PROPS = {"BaseFeature", "_Body", "Origin", "Tip", "Group"}
RANK = "Fission180Rank"  # creation-order key after a move between bodies
SUPPRESSED = "Fission180Suppressed"  # sketches/datums: FreeCAD cannot suppress them
SUPPRESS_INFO = "Fission180SuppressInfo"
SUPPRESS_LINKS = "Fission180SuppressLinks"  # what a step picked, kept while it is off
WARNING = "Fission180Warning"
ROLE = "Fission180Role"  # set on helpers made for a step (extrude.py, revolve.py, hole.py)
GROUP = "Fission180Group"  # timeline group id of a step
GROUP_NAME = "Fission180GroupName"
ROLLED_HIDDEN = "Fission180RolledHidden"  # a shown sketch/plane hidden by the marker
MARKER_NOTE = "Fission180.MarkerBefore"  # Document.Meta (designs saved before 2026-12-18)
# the step right after the marker, on the design's settings object (direct.DesignSettings):
# a property, so Undo / Redo of a marker drag put it back with the bodies' Tips
MARKER_PROP = "MarkerBefore"


class TimelineError(RuntimeError):
    """An operation that cannot be done; the message says why (shown to the user)."""


# -- quiet recompute ---------------------------------------------------------------
class quiet:
    """Context manager: FreeCAD's error/warning output to the Report view, its
    notification pop-ups and the status bar is off inside (nesting is fine)."""

    depth = 0
    saved = []

    def __enter__(self):
        if quiet.depth == 0:
            quiet.saved = []
            for observer in QUIET_OBSERVERS:
                for kind in QUIET_TYPES:
                    try:
                        before = App.Console.GetStatus(observer, kind)
                    except Exception:
                        continue
                    if before is None:
                        continue
                    try:
                        App.Console.SetStatus(observer, kind, False)
                        quiet.saved.append((observer, kind, bool(before)))
                    except Exception:
                        pass
        quiet.depth += 1
        return self

    def __exit__(self, *exc):
        quiet.depth -= 1
        if quiet.depth == 0:
            for observer, kind, before in quiet.saved:
                try:
                    App.Console.SetStatus(observer, kind, before)
                except Exception:
                    pass
            quiet.saved = []
        return False


_settling = set()  # documents whose recompute is Fission 180's own (already quiet and settled)


NOTHING_BEFORE = tr("There is no solid before it to build on.")


def recompute(doc):
    """doc.recompute() the Fusion way: quiet, then settle() (failed steps add nothing,
    steps whose base changed keep their edges)."""
    from .ai import compute

    _settling.add(doc.Name)
    try:
        with quiet():
            _resolve_patterns(doc)  # before: the copies must come from the right step
            compute.recompute(doc)  # (in a long AI call with safe points between the steps, so that Stop works)
            settle(doc)
            from . import mesh_copies

            if mesh_copies.sync(doc) and not in_pieces.stopped(doc):
                doc.recompute()
    finally:
        _settling.discard(doc.Name)


def _resolve_patterns(doc):
    """A pattern of bodies copies its body as it stands right before the pattern in the
    timeline (pattern.resolve_sources): after a step was added at the marker before it,
    deleted or dragged, that is another step. A Combine's tool bodies too
    (combine.resolve_all). True when one changed."""
    changed = False
    try:
        from . import pattern

        changed = pattern.resolve_sources(doc)
    except Exception:
        pass
    try:  # a Combine uses its tool bodies as they stand at its place, the same way
        from . import combine

        changed = combine.resolve_all(doc) or changed
    except Exception:
        pass
    try:  # a Code step's program sees the bodies as they stand before it (body("Lid"))
        from . import code_design

        changed = code_design.resolve_all(doc) or changed
    except Exception:
        pass
    try:  # a surface Extrude's All goes through the bodies that stand before it
        from . import surface_through_all

        changed = surface_through_all.resolve_all(doc) or changed
    except Exception:
        pass
    return changed


def settle(doc):
    """settle_now(), and whether it left the design as it was is known until something in it changes. (The way back of
    the marker after OK settles it while the dialog still holds the steps after the marker: those that wait are
    computed next and say so.) Nothing after a Stop: what waits then would be computed by this; the recompute that
    builds it settles it."""
    if in_pieces.stopped(doc):
        return
    _SETTLED.pop(doc.Name, None)
    before = change_log.number(doc)
    done = settle_now(doc)
    # (not while a timeline operation holds its references: more to do then)
    if done and doc.Name not in _REFS_HELD and change_log.number(doc) == before:
        _SETTLED[doc.Name] = before


_SETTLED = {}  # design -> change_log's number at the end of a settle() that changed nothing


def _settled_already(doc):
    """True when nothing in the design changed since a settle() that had nothing to do. (OK in a dialog settled it
    with the marker's way back, and once more a moment later, for the recompute before that; 2026-12-29.)"""
    now = change_log.number(doc)
    return now is not None and _SETTLED.get(doc.Name) == now


def settle_now(doc):
    """What Fusion shows after any recompute, whoever started it (a feature dialog, an
    undo, the timeline):

    - a fillet/chamfer/shell/Press Pull whose base step changed (a step added at the
      rolled-back marker, a step before it deleted) keeps its edges/faces: FreeCAD keeps
      their old names on the new base, which are other edges or none (red);
    - a step in error adds nothing and the steps after it build on what came before it;
    - a body with nothing left shows nothing;
    - a sketch's projected face shows the face as it is at the sketch's place
      (sketch_auto_project.follow: a fillet before it suppressed or deleted).

    True when it came to its end (_settled_first: what comes after a step that fails now is settled later)."""
    _settling.add(doc.Name)
    try:
        with quiet():
            open_ = [list(o.State) for body in bodies(doc) for o in body.Group]
            if any("Touched" in state for state in open_):
                from . import sketch_area_id

                # (a design opened: FreeCAD marks sketch areas it did not find in the file, in a large design after
                # sketch_area_id looked for them. Such a step failed when it was computed, and stayed red: 2026-12-24)
                if sketch_area_id.heal(doc) and any("Invalid" in state for state in open_):
                    doc.recompute()
            repaired = repair_references(doc)
            if _resolve_patterns(doc) or repaired:
                doc.recompute()
            for _round in range(6):
                # (a step put right changes the ones after it: a flange found its edge again,
                # and the Unfold after it named another face of the part it makes now)
                repaired = repaired and repair_references(doc)
                if not repaired:
                    break
                doc.recompute()
            if _reattach(doc):
                doc.recompute()
            for _round in range(HOLD_ROUNDS):
                # (what stands on a sketch put right is right after it: a Shell deleted turned the sketch of a boss and
                # that of the hole on the boss; the boss came back, the hole stayed beside it. Random parts, 2026-12-31)
                if not _hold_frames(doc):
                    break
                doc.recompute()
            if _follow_counts(doc):
                doc.recompute()
            if _keep_splits(doc):
                doc.recompute()
            if _follow_faces(doc):
                doc.recompute()
            if _follow_axis_sizes(doc):
                doc.recompute()
            if mend_drafts(doc):
                doc.recompute()
            if _follow_holes(doc):
                doc.recompute()
            if _settled_first(doc):
                return
            before = sum(WORK.values())
            red = _pass_through_failures(doc)
            _clear_empty_bodies(doc)
            if red:
                from . import left_out, undo_fast

                left_out.catch_up(doc, red, sum(WORK.values()) != before)
            remember_references(doc)
            failed_steps.rest(red.values())  # (tried again when something about them changes)
            if red:
                undo_fast.let_left_out_rest(doc, red.values())
            for body in bodies(doc):
                rest_empty_body(body)
        follow_mesh_steps(doc)  # after an undo, a step added or deleted: mesh steps' sides
        return True
    finally:
        _settling.discard(doc.Name)


def _follow_counts(doc):
    """A pattern of bodies whose quantity follows a parameter gets as many copy bodies as
    its count is now (pattern.follow_counts); a pattern of components as many copies, and a
    captured move of a component with a parameter in its values puts the component where
    the move now takes it (pattern._follow_components). True when anything changed."""
    changed = False
    try:
        from . import pattern

        changed = pattern._follow_components(doc) or changed
        changed = pattern.follow_counts(doc) or changed
    except Exception:
        pass
    return changed


def _keep_splits(doc):
    """A split face stays split (split_face.keep_splits): the steps after it in its body
    are built without Refine. True when a step changed."""
    try:
        from . import split_face

        return split_face.keep_splits(doc)
    except Exception:
        return False


# A sketch on a face lies in the axes of the face's surface, and OpenCASCADE may turn those
# when the part before it changes although the face stays where it is: the pipe under a plate
# deleted, the plate's back face became a "new" one with X and Y swapped, and its two screw
# holes swung round and out of the plate (2026-12-21). Fusion's sketches stay put.
# Not when the face itself moved: it takes its sketch along, also when it turned in its plane.
_FRAMES = {}  # design -> {sketch: (its Placement, its AttachmentOffset, its face)}
HOLD_ROUNDS = 12  # sketches that stand on one another, at most, that are turned back


def _on_a_face(sketch):
    if getattr(sketch, "MapMode", "") != "FlatFace" or body_of(sketch) is None:
        return False
    subs = _subs_of(getattr(sketch, "AttachmentSupport", None))
    return len(subs) == 1 and "Face" in subs[0]


def _face_place(sketch):
    """(centre, area) of the face the sketch lies on."""
    linked = _objects_in(sketch.AttachmentSupport)[0]
    face = linked.Shape.getElement(_subs_of(sketch.AttachmentSupport)[0].rsplit(".", 1)[-1])
    return App.Vector(face.CenterOfMass), face.Area


def _remember_frames(doc):
    found = {}
    kept = _FRAMES_READ.values(doc)
    for sketch in doc.findObjects("Sketcher::SketchObject"):
        try:
            name = sketch.Name
            state = sketch.State
            if "Invalid" in state or "Touched" in state:  # (lost for now: where it lay)
                old = _FRAMES.get(doc.Name, {}).get(name)
                if old is not None:
                    found[name] = old
                continue
            if name not in kept:
                kept[name] = _on_a_face(sketch) and (
                    App.Placement(sketch.Placement),
                    App.Placement(sketch.AttachmentOffset),
                    _face_place(sketch),
                )
            if kept[name]:
                found[name] = kept[name]
        except Exception:
            continue
    _FRAMES[doc.Name] = found


_FRAMES_READ = change_log.Kept(errors=False)  # (a face's middle and area)


def frames(doc):
    """How the design's sketches lie on their faces now (goes_along)."""
    _remember_frames(doc)
    return dict(_FRAMES[doc.Name])


def goes_along(doc, sketch, before, turn):
    """`sketch` was put on another plane, moved by `turn`, and what is built on it goes there as a
    whole. What the later steps picked is looked for at its new place (picks.moved_along), and the
    sketches on its faces lie on them as they did (`before`: frames()): OpenCASCADE turns the axes of
    some of these faces by a quarter or a half on the way, and the drawing with them. (A box drawn on
    the wrong plane and put right had its vents beside it and lost its rounds; 2026-12-23.)"""
    from . import log, picks

    try:
        picks.moved_along(sketch, turn)
        lain = {
            name: (turn.multiply(lay), offset, (turn.multVec(centre), area))
            for name, (lay, offset, (centre, area)) in before.items()
            if name != sketch.Name
        }
    except Exception as exc:
        log("sketch plane: what is built on it is looked for where it was: %s" % exc)
        lain = {}
    _compute_there(doc, lain)


def _turned_too(turn, before, after):
    """Did the face make the move that its sketch made? If not, OpenCASCADE gave the plane other axes, and no more: the
    top of a hollow part, its Shell switched off, had them the other way round and was larger than before, and a pocket
    and a boss on it swung to the part's other side (random parts, 2026-12-31)."""
    (centre, area), (centre_now, area_now) = before, after
    if abs(area_now - area) > 1e-6 * max(area, 1.0) or (centre_now - centre).Length <= 1e-5:
        return False
    return (turn.multVec(centre) - centre_now).Length <= 1e-5


def _hold_frames(doc):
    """Turn back every sketch that only turned (or slid) in the plane it was in before. True
    when one was."""
    from . import sketch_upright

    changed = False
    for name, (lay, offset, (centre, area)) in list(_FRAMES.get(doc.Name, {}).items()):
        try:
            sketch = doc.getObject(name)
            if sketch is None or "Invalid" in sketch.State or not _on_a_face(sketch):
                continue
            if not sketch.AttachmentOffset.isSame(offset, 1e-9):
                continue  # (somebody moved it on its face)
            if not sketch_upright.turned_in_plane(sketch, lay):
                continue
            if _turned_too(sketch.Placement.multiply(lay.inverse()), (centre, area), _face_place(sketch)):
                continue
            sketch_upright.lay_back(sketch, lay)
            changed = True
        except Exception:
            continue
    return changed


def _reattach(doc):
    try:
        from . import picks

        return picks.reattach(doc)
    except Exception:
        return False


def _follow_faces(doc):
    try:
        from . import sketch_auto_project

        return bool(sketch_auto_project.follow_all(doc))
    except Exception:
        return False


def _follow_axis_sizes(doc):
    """An axis included in a sketch (Include 3D Geometry) is drawn across its body as it is
    at the sketch: when that step is another one now, the link follows
    (sketch_include3d.follow_sizes). True when one changed."""
    try:
        from . import sketch_include3d

        return bool(sketch_include3d.follow_sizes(doc))
    except Exception:
        return False


def _follow_holes(doc):
    """A modeled thread through the part follows how thick it is (hole.follow_through)."""
    try:
        from . import hole

        return hole.follow_through(doc)
    except Exception:
        return False


def mend_drafts(doc):
    """A Draft step that FreeCAD's Draft made and that an earlier change broke becomes
    Fission 180's own draft where that builds it (drafting.mend). True when a step changed."""
    try:
        from . import drafting

        return bool(drafting.mend(doc))
    except Exception:
        return False


def _is_solid_step(obj):
    """A PartDesign feature that changes the solid (datums and sketches do not)."""
    return "BaseFeature" in obj.PropertiesList


def shape_at(shape, placement):
    """A copy of `shape`, where it is, whose own Placement is `placement`. A step's Shape carries
    its Placement along: a red step given the shape before it took that one's Placement too, and
    once repaired it was built there (an Intersect on XY after an extrude on XZ came back
    lying on its side: extrude_keeps_profile_check E)."""
    copy = shape.copy()
    if shape.isNull() or copy.Placement.isSame(placement, 1e-12):
        return copy
    where = placement.inverse().multiply(copy.Placement).toMatrix()
    copy.Placement = App.Placement()
    copy = copy.transformed(where, True)  # (True: into the geometry, not the Placement)
    copy.Placement = placement
    return copy


def _pass_through_failures(doc):
    """Fusion: a step in error adds nothing, and the steps after it still build on
    what came before it. FreeCAD keeps a failed step's old shape (the 3D view would
    still show it) and skips everything after it, in the other bodies too. So a failed
    step passes its base shape through, and what was skipped (the steps, and the sketches
    and planes between them) is computed again on that.

    This runs after every recompute, and a red step can stand in a design for good: when it
    has the shape before it already, only what FreeCAD skipped this time is computed. Returns
    the steps in error ({name: object}), all up to date but for that (failed_steps.rest)."""
    from . import picks

    every, again, red = bodies(doc), {}, {}  # (red, and `again` below: {name: object})
    _KEPT.get(doc.Name, {}).get("seen", set()).clear()
    come = _ToCome()
    with picks.passing(doc):
        for obj in doc.Objects:  # (before the first body: one may use what stands behind another's)
            if obj.isValid() or obj.TypeId == "PartDesign::Body" or not _is_solid_step(obj) or is_suppressed(obj):
                continue
            if not _passed_already(obj):
                come.changed(obj)
        for _round in range(len(every) + 1):  # (a body that uses another one waits for it)
            waiting, before = False, sum(WORK.values())
            for body in every:
                waiting = _pass_through_body(body, again, red, come) or waiting
            # (it waits for something no body makes, a copy of a component: _what_uses_them)
            if not waiting or sum(WORK.values()) == before:
                break
        if (again or red) and not _what_uses_them(doc, again, red, come) and come.left:
            come.in_order = False  # (in a circle nothing is ever ready: each body by itself, as it stands)
            for body in every:
                _pass_through_body(body, again, red, come)
    return red


class _ToCome:
    """What stands on a step that has another shape now, until it is computed itself. A step made from something
    outside its body, a sketch or another body, waits for it: it was computed on what that was before, and once
    more after it (seen in every deletion under many steps, 2026-12-29)."""

    def __init__(self):
        self.left = {}  # name -> names of what it is made from that is to come before it
        self.marked = set()  # names of the steps in error whose followers are in `left`
        self.in_order = True

    def waits(self, obj):
        return self.in_order and bool(self.left.get(obj.Name))

    def due(self, obj):
        return obj.Name in self.left

    def changed(self, obj):
        """`obj` has another shape: what is made from it, and from that, is to come. (A walk through all of it, once
        for each step in error and not for each step computed: in an assembly it reaches every joint.)"""
        self.marked.add(obj.Name)
        first, work = [], [obj]
        while work:
            used = work.pop()
            for user in used.InList:
                if user.Name not in self.left:
                    self.left[user.Name] = set()
                    work.append(user)
                if used is not obj:
                    self.left[user.Name].add(used.Name)
                elif user not in first:
                    first.append(user)
        for user in first:
            self._hand_on(user)

    def came(self, obj):
        """`obj` has its new shape: what is made from it need not wait for it any more."""
        if not self.computed(obj) and obj.Name not in self.marked:
            self.changed(obj)

    def computed(self, obj):
        """`obj` is not to come any more. False when it was not."""
        if self.left.pop(obj.Name, None) is None:
            return False
        for user in obj.InList:
            if obj.Name in self.left.get(user.Name, ()):
                self.left[user.Name].discard(obj.Name)
                self._hand_on(user)
        return True

    def _hand_on(self, obj):
        """A component, a link or a step switched off has nothing to compute: what is made from it need not wait."""
        if self.left.get(obj.Name) == set() and not _makes_shape(obj):
            self.computed(obj)


def _makes_shape(obj):
    if "Shape" not in obj.PropertiesList or obj.TypeId.startswith("App::Link"):
        return False
    return not is_suppressed(obj) or _is_solid_step(obj)  # (switched off, it shows the shape before it)


_KEPT = {}  # design in the middle of recompute_kept -> {"red": in error when it began, "seen": helped in this pass}


def _keeping(compute):
    """For recompute_kept: _computed_behind goes by it."""

    @functools.wraps(compute)
    def run(doc, *args, **more):
        if doc.Name in _KEPT:
            return compute(doc, *args, **more)
        _KEPT[doc.Name] = {"red": {obj.Name for obj in doc.Objects if not obj.isValid()}, "seen": set()}
        try:
            return compute(doc, *args, **more)
        finally:
            _KEPT.pop(doc.Name, None)

    return run


def _computed_behind(obj):
    """_computed_again, and in recompute_kept a step that fails now, and did not before, finds its picks again or goes
    on without some at once, before what is built on it is computed (picks.failed_behind). Each once in a pass: two
    that change each other would never end."""
    if _computed_again(obj):
        return True
    kept = _KEPT.get(obj.Document.Name)
    if kept is None or obj.Name in kept["red"] or obj.Name in kept["seen"]:
        return False
    kept["seen"].add(obj.Name)
    from . import picks

    for _round in range(2):  # (found again, and then without the others)
        if not picks.failed_behind(obj):
            return False
        if _computed_again(obj):
            return True
    return False


WORK = {"computed": 0, "passed": 0}  # steps computed / given the shape before them so far


def _what_uses_them(doc, again, red, come):
    """What stands on the steps computed `again` ({name: object}) from outside their body: the other
    half of a split body, a body cut with this one, a sketch beside the bodies. FreeCAD leaves out
    everything that depends on a failed step (`red`), and says so nowhere: a clamp's other half kept
    two counterbores that had been deleted (found 2026-12-23). False when they stand in a circle."""
    behind = {}
    for obj in list(again.values()) + list(red.values()):
        if obj.Name not in behind:  # (else what is behind it is there as well)
            behind.update({u.Name: u for u in obj.InListRecursive})
    users = {
        n: u for n, u in behind.items()
        if n not in again and "Shape" in u.PropertiesList
        and not u.TypeId.startswith("App::Link") and (come.due(u) or not is_suppressed(u))
    }  # fmt: skip
    if not users or not (again or any(_to_do(u) for u in users.values())):
        return True
    order = [o.Name for o in doc.TopologicalSortedObjects]
    if not set(users) <= set(order):
        # (a step was dragged and the picks still stand on the old step before them: in a circle, which
        # FreeCAD does not sort. _rebase puts them right and all is computed again. This stopped the
        # move of a hole behind a Revolve of a face: 2026-12-24.)
        return False
    changed = set(again)  # (a component or a link has no shape of its own to compute: it hands it on)
    fresh = set()  # (computed here, or on something that was: a step in `again` made from it is computed once more)
    known = [n for n in order if n in behind]
    for name in reversed(known) if _users_first(doc, order) else known:
        obj = behind[name]
        used = {o.Name for o in obj.OutList}
        if name in again:
            if not used & fresh:
                continue
        elif not used & changed and not (name in users and name not in red and _to_do(obj)):
            continue
        changed.add(name)
        if name in users or name in again:
            fresh.add(name)
            red.pop(name, None)
            if not _computed_behind(obj):
                red[name] = obj
                if _is_solid_step(obj) and body_of(obj) is not None:
                    _pass_on(obj)
            elif obj.TypeId == "PartDesign::Body":
                from . import flatpattern

                flatpattern.follow(obj)  # (as in _pass_through_body, which left it to this)
        elif used & fresh:
            fresh.add(name)
    return True


def _users_first(doc, order):
    """FreeCAD's sorted list starts with what uses the others (it is asked, not known)."""
    at = {n: i for i, n in enumerate(order)}
    for obj in doc.Objects:
        for used in obj.OutList:
            if used is not obj and used.Name in at and obj.Name in at:
                return at[obj.Name] < at[used.Name]
    return False


def _computed_again(obj):
    """Compute `obj` now. True when that worked. (FreeCAD leaves the mark "to be computed" on an
    object computed by itself: with it, it was computed again after every recompute, and what
    stands on it waited for it for ever.)"""
    from . import blend_beside, in_pieces_ui, undo_fast

    in_pieces_ui.safe_point()  # (all that comes after a step that failed is computed here, one by one)
    WORK["computed"] += 1
    try:
        with undo_fast.late(obj), blend_beside.watched(obj):
            obj.touch()
            obj.recompute()
    except Exception:
        pass
    if "Invalid" in list(obj.State):
        failed_steps.tried(obj)
        return False
    try:
        obj.purgeTouched()
    except Exception:
        pass
    return True


_PASSED = {}  # design -> {step: (the shape before it, the shape it was given)}


def _same_geometry(a, b):
    """True when two shapes are the same but for rounding (one of them read from a file, or put
    back by an undo): as many faces, edges and corners in the same order, in the same places, as
    long and as big."""

    def near(x, y):
        return abs(x - y) <= 1e-6 * max(1.0, abs(x))

    def each(key, same):
        first, second = getattr(a, key), getattr(b, key)
        return len(first) == len(second) and all(map(same, first, second))

    return (
        len(a.Faces) == len(b.Faces)
        and len(a.Edges) == len(b.Edges)
        and each("Vertexes", lambda p, q: p.Point.isEqual(q.Point, 1e-6))
        and each("Edges", lambda e, f: near(e.Length, f.Length))
        and each("Faces", lambda f, g: near(f.Area, g.Area))
    )


def _passed_already(obj):
    """True when a step that cannot be computed has the shape before it already: what stands on it
    was computed on that. (Giving it again draws the step again and computes everything after
    it: a design with one red step stood still for that after every change of anything.)
    A split in error keeps its pieces, all of them: there is nothing to give it."""
    if keeps_pieces(obj):
        return True
    try:
        base, now = getattr(obj, "BaseFeature", None), obj.Shape
        kept = _PASSED.get(obj.Document.Name, {}).get(obj.Name)
        new = failed_steps.was_tried(obj) and not failed_steps.from_file(obj)
        if base is None or base.Shape.isNull():
            return now.isNull() and not (new and kept is None)
        before = base.Shape
        if now.isNull():
            return False
        known = kept is not None and kept[0].isSame(before)
        if known and kept[1].isSame(now):
            return True
        # (a design opened, an undo: other shapes for FreeCAD, the same geometry)
        if not _same_geometry(now, before):
            return False
        if new and not known:
            # It failed now and gave itself the shape before it, as Fission 180's own steps do: what stands
            # on it and the body still have what it made before (FreeCAD leaves them out, and unmarked)
            return False
        _PASSED.setdefault(obj.Document.Name, {})[obj.Name] = (before, now)
        return True
    except Exception:
        return False


def passed_on(obj):
    """True when the step in error `obj` has the shape before it, and what stands on it was computed on that: known
    without comparing anything."""
    try:
        kept = _PASSED.get(obj.Document.Name, {}).get(obj.Name)
        return kept is not None and kept[0].isSame(obj.BaseFeature.Shape) and kept[1].isSame(obj.Shape)
    except Exception:
        return False


def passed_then(obj):
    """An Undo, a Redo or a Cancel put `obj`, the step before it and all that stands on it back as they were when
    passed_on() was true of it. (FreeCAD has other shapes for the same thing then: the next OK of another part gave it
    the shape before it anew and computed all that stands on it, 3 s in a large design, 2026-12-29.)"""
    try:
        _PASSED.setdefault(obj.Document.Name, {})[obj.Name] = (obj.BaseFeature.Shape, obj.Shape)
    except Exception:
        pass  # (it is compared, as in a design that was opened)


def _built(doc):
    """What the steps that hold again were given while they were in error is forgotten."""
    passed = _PASSED.get(doc.Name)
    for name in list(passed or ()):
        obj = doc.getObject(name)
        if obj is None or "Invalid" not in obj.State:
            del passed[name]


def _pass_on(obj):
    """A step that cannot be computed: the body goes on as it was before it. True when that
    changed the step."""
    import Part

    from . import picks, undo_fast

    if _passed_already(obj):
        _adds_nothing(obj)
        return False
    WORK["passed"] += 1
    base = getattr(obj, "BaseFeature", None)
    try:
        with undo_fast.late(obj, body_of(obj)):  # (the body takes the shape of its last step)
            if base is not None and not base.Shape.isNull():
                obj.Shape = shape_at(base.Shape, obj.Placement)
                _PASSED.setdefault(obj.Document.Name, {})[obj.Name] = (base.Shape, obj.Shape)
            else:
                obj.Shape = Part.Shape()
                _PASSED.setdefault(obj.Document.Name, {})[obj.Name] = (obj.Shape, obj.Shape)
    except Exception:
        pass
    _adds_nothing(obj)
    picks.passed_through(obj)
    return True


def _adds_nothing(obj):
    """The solid a failed step adds or cuts, taken from it too: a pattern of it went on cutting the
    copies of an opening that was not there any more, and said nothing."""
    try:
        if "AddSubShape" in obj.PropertiesList and not obj.AddSubShape.isNull():
            import Part

            obj.AddSubShape = Part.Shape()
    except Exception:
        pass


def _to_do(obj):
    """Changed since it was computed."""
    return "Touched" in obj.State


def _skipped(obj):
    """FreeCAD left it out of the recompute: something it depends on failed."""
    state = list(obj.State)
    return "Touched" in state and not ("Invalid" in state or "Error" in state)


def _pass_through_body(body, every, red, come):
    """The steps of one body: True when some still wait for another body. What was computed again
    is added to `every`, the steps in error to `red` ({name: object}). `failed`: a step before
    changed that way, so all after it is computed; `before`: one before is in error. `come`: what is to
    be computed for the other bodies' sake, or was left waiting the last time."""
    failed, waiting, again, before = False, False, set(), False

    def compute(obj):
        again.add(obj)
        every[obj.Name] = obj
        done = _computed_behind(obj)
        if done or come.due(obj) or not _is_solid_step(obj):
            come.came(obj)
        return done

    group = list(body.Group)
    for obj in group:
        if come.waits(obj):
            waiting = True
            if not is_suppressed(obj) and _is_solid_step(obj) and "Invalid" in obj.State:
                red[obj.Name], before = obj, True
            continue
        if is_suppressed(obj):
            if _is_solid_step(obj) and (failed or come.due(obj) or _skipped(obj)):
                compute(obj)  # (it shows what came before it)
            continue
        skipped = _skipped(obj)
        if skipped and any(o not in group and o is not body and _skipped(o) for o in obj.OutList):
            waiting = True
            continue
        # (something it is made from was computed just now: nothing marks it. The lid of a box around a circuit
        # board kept the lip of its old wall, made from the outline its sketch had before, 2026-12-29)
        behind = come.due(obj) or any(o in again for o in obj.OutList)
        if not _is_solid_step(obj):
            if skipped or behind:
                compute(obj)
            continue
        state = list(obj.State)
        if "Invalid" in state or "Error" in state:
            # (FreeCAD does not try a step behind one that failed: in error from before)
            stale = failed or behind or ("Touched" in state and before and not failed_steps.was_tried(obj))
            before = True
            if stale and compute(obj):
                failed = True
                red.pop(obj.Name, None)
                continue
            red[obj.Name] = obj
            if _pass_on(obj):
                again.add(obj)
                every[obj.Name] = obj
                failed = True
                come.came(obj)
        elif failed or skipped or behind:  # FreeCAD skipped it: built again on the passed-through shape
            if not compute(obj):
                red[obj.Name] = obj
                _pass_on(obj)
                come.came(obj)
            failed = True
    if come.waits(body):
        return True
    if failed or come.due(body):
        every[body.Name] = body
        from . import flatpattern, undo_fast

        try:
            with undo_fast.late(body):
                body.recompute()
            if "Invalid" not in list(body.State):
                body.purgeTouched()
        except Exception:
            pass
        flatpattern.follow(body)  # (FreeCAD leaves it as it was before the failure)
        come.came(body)
    return waiting


def _nothing_left(body):
    """The last step of `body` has no solid: every step suppressed, or the first one in error."""
    tip = getattr(body, "Tip", None)
    return tip is not None and tip.Shape.isNull()


def rest_empty_body(body):
    """A body with nothing left has nothing to compute until its last step is computed again (FreeCAD
    computes the body after it). Its last step at rest does not hold it back any more, so FreeCAD would
    compute it with each recompute and tell the person "Tip shape is empty" each time."""
    try:
        if _to_do(body) and body.TypeId == "PartDesign::Body" and _nothing_left(body) and not _to_do(body.Tip):
            body.purgeTouched()
    except Exception:
        pass


def _clear_empty_bodies(doc):
    """A body whose last step has no solid (everything suppressed) fails in FreeCAD
    and keeps showing its old shape; Fusion shows nothing. Empty it."""
    for body in bodies(doc):
        try:
            if _nothing_left(body) and not body.Shape.isNull():
                import Part

                body.Shape = Part.Shape()
        except Exception:
            pass


class RecomputeGuard:
    """Document observer.

    After every recompute (a feature dialog's preview, an undo...), settle() the design,
    deferred with ``defer`` (the GUI passes a Qt timer): nothing may change the document
    inside FreeCAD's own recompute signal.

    (Until wave 7 this class also had a slotBeforeRecomputeDocument that muted the Report
    view while a design with steps in error, suppressed steps or a step whose base had just
    changed was recomputed. FreeCAD 1.1.4 never calls that method on a Python observer
    (only slotRecomputedDocument arrives: measured, book-modify session log), so it never
    ran and was removed. The recomputes Fission 180 starts itself are muted where they are
    started (recompute() here, preview.recompute, settle()); a recompute FreeCAD starts on
    its own in a design with a red step still prints that step's reason to the Report
    view, as it always did.)"""

    quietWhileRestoring = True  # (core patch 88: no value read from a file is a change; nothing of it failed here yet)

    def __init__(self, defer=None):
        self.defer = defer
        self._pending = set()

    def slotChangedObject(self, obj, prop):
        try:
            if prop == "_GroupTouched":  # (something in it was hidden or shown)
                rest_empty_body(obj)
                return
            failed_steps.changed(obj, prop)
        except Exception:
            pass

    def slotCommitTransaction(self, doc):
        self._done(doc)

    def slotUndoDocument(self, doc):
        self._done(doc, failed_steps.undone)

    def slotRedoDocument(self, doc):
        self._done(doc, failed_steps.undone)

    def _done(self, doc, how=failed_steps.done):
        try:
            how(doc)
        except Exception:
            pass

    def slotAbortTransaction(self, doc):
        try:
            failed_steps.cancelled(doc)
        except Exception:
            pass

    def slotStartSaveDocument(self, doc, _filename):
        try:
            failed_steps.saving(doc)
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        try:
            failed_steps.recomputed(doc)
            _built(doc)
        except Exception:
            pass
        try:
            name = doc.Name
            if self.defer is None or name in _settling or name in self._pending or in_pieces.unfinished(doc):
                return  # (after a piece of a recompute: the last one asks for it)
            self._pending.add(name)
            self.defer(lambda: self._settle(name))
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            self._pending.discard(doc.Name)
            forget(doc.Name)
        except Exception:
            pass

    def _settle(self, name):
        self._pending.discard(name)
        try:
            doc = App.getDocument(name)
        except Exception:
            return  # closed meanwhile
        try:
            # (a long recompute runs Qt timers (MEMORY), and so does the window of a long job, which may be
            # computing the steps one by one; or a dialog computes its preview in pieces (rest_in_turns.py), and the
            # design is half old between two of them: later)
            if _recomputing(doc) or _long_job() or in_pieces.going():
                self._pending.add(name)
                self.defer(lambda: self._settle(name), 100)
                return
            from . import preview

            if preview.holding(doc):
                return  # a dialog's preview: the steps after the marker wait (settled after)
            if not _settled_already(doc):
                settle(doc)
        except Exception as exc:
            from . import _remember

            _remember("info", "timeline settle skipped: %s" % exc)  # no-tr


def _recomputing(doc):
    try:
        return bool(doc.Recomputing)
    except Exception:
        return False


def _long_job():
    """A window with a bar is up: the job it is for is not done with the design."""
    import sys

    windows = sys.modules.get("fission180.progress_window")
    return bool(windows is not None and windows.working())


_guard = {"observer": None}


def install_guard(defer=None):
    from . import doc_opened, picks, sketch_area_fill

    install_marker_inserts()
    try:
        from . import split_face

        split_face.install()  # a split face stays split under the steps after it
    except Exception:
        pass
    try:
        from . import pattern

        pattern.install_count_watch()  # a pattern of bodies follows its quantity parameter
    except Exception:
        pass
    doc_opened.on_opened(failed_steps.opened)
    picks.install()  # picked edges / faces kept when FreeCAD loses their names
    sketch_area_fill.install()  # sketch areas FreeCAD cannot make (a line through a circle)
    if _guard["observer"] is None:
        _guard["observer"] = RecomputeGuard(defer)
        App.addDocumentObserver(_guard["observer"])
    elif defer is not None:
        _guard["observer"].defer = defer


def remove_guard():
    observer = _guard["observer"]
    _guard["observer"] = None
    if observer is not None:
        try:
            App.removeDocumentObserver(observer)
        except Exception:
            pass


# -- a new step goes in at the history marker -----------------------------------------
class MarkerInserts:
    """Document observer: Fusion adds a new step at the history marker. FreeCAD's
    Body.addObject puts it right before the next solid step after the body's Tip, or at
    the end of a body without a Tip, so with the marker before the first solid step the
    new step landed after every rolled-back step (built on all of them), and with the
    marker standing before a sketch it landed after that sketch (hidden by the marker).
    The step is moved to the marker (timeline_core.place_at_marker) the moment FreeCAD
    puts it in the body: PartDesign links its base right after that, from the body's
    order, so its base is right from the first preview on. FreeCAD takes the move as part
    of the same Group change (one undo step, no second notification)."""

    def __init__(self):
        self._fresh = set()  # (document, object): made and not yet in a body
        self._before = {}  # (document, body): its steps before a Group change

    @staticmethod
    def _busy(doc):
        try:
            return bool(doc.Restoring or doc.Transacting)  # opening a file, undo / redo
        except Exception:
            return True

    def slotCreatedObject(self, obj):
        try:
            doc = obj.Document
            if not self._busy(doc):
                self._fresh.add((doc.Name, obj.Name))
        except Exception:
            pass

    def slotDeletedObject(self, obj):
        try:
            self._fresh.discard((obj.Document.Name, obj.Name))
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        try:
            self._fresh = {k for k in self._fresh if k[0] != doc.Name}
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        self.slotRecomputedDocument(doc)

    slotBeforeChangeObjectProperties = ("Group",)

    def slotBeforeChangeObject(self, obj, prop):
        if prop != "Group" or not self._fresh:
            return
        try:
            if obj.TypeId == "PartDesign::Body":
                self._before[(obj.Document.Name, obj.Name)] = [o.Name for o in obj.Group]
        except Exception:
            pass

    slotChangedObjectProperties = ("Group",)

    def slotChangedObject(self, obj, prop):
        if prop != "Group" or not self._before:
            return
        try:
            doc = obj.Document
            old = self._before.pop((doc.Name, obj.Name), None)
            if old is None or self._busy(doc):
                return
            group = list(obj.Group)
            new = [o.Name for o in group]
            added = [n for n in new if n not in old]
            if len(added) != 1 or (doc.Name, added[0]) not in self._fresh:
                return
            self._fresh.discard((doc.Name, added[0]))
            tip = getattr(obj, "Tip", None)
            solids = {o.Name for o in group if _is_solid_step(o)}
            after = steps_after_marker(doc, added[0])
            # (the first step of this body after the marker: a sketch of it that was made
            # after a rolled-back step of another body is after the marker too)
            note = next((n for n in after if n in old), "")
            order = core.place_at_marker(
                old, new, tip.Name if tip is not None else None, note, solids
            )
            if order is not None:
                by_name = {o.Name: o for o in group}
                obj.Group = [by_name[n] for n in order]
                # (FreeCAD tells nobody of a value set while it tells of that property: Property.h, signalCounter;
                # and the marker was just asked for with the step where FreeCAD had put it)
                change_log.changed(obj, "Group")
            if after:
                rank_before(doc, doc.getObject(added[0]), after[0])
        except Exception as exc:
            from . import _remember

            _remember("info", "timeline: a new step stayed where FreeCAD put it: %s" % exc)  # no-tr


def steps_after_marker(doc, without=None):
    """Names of the steps after the history marker, in the timeline's order ([] with the
    marker at the end), as it is without the step `without` (being added)."""
    if _marker_surely_at_end(doc):
        return []
    features, tips = snapshot(doc, deps=False)
    features = [f for f in features if f["name"] != without]
    tl = core.build(features, tips, marker_note(doc))
    return [i.name for i in tl.items[tl.marker :]]


_ADDING = set()  # names of designs that only get steps added now, their marker at the end


def _marker_surely_at_end(doc):
    """Whether the history marker stands at the end, told without reading the timeline."""
    if doc.Name in _ADDING:
        return True
    return not marker_note(doc) and not any(_tip_rolled_back(b) for b in bodies(doc))


def nothing_rolled_back(doc):
    """No step stands after the history marker: what timeline() says, by its own rules (timeline_core.build),
    without reading what each step uses and whether it is in error (0.25 s in a design of 660 steps)."""
    if marker_note(doc):
        return False
    for body in bodies(doc):
        tip = _step_at_or_before(body, getattr(body, "Tip", None))
        group = [obj for obj in body.Group if _is_step(obj)]
        if tip is not None and tip not in group:
            continue  # (the timeline knows nothing then: its steps count as computed)
        after = group[group.index(tip) + 1 :] if tip is not None else group
        if any(core.is_solid(core.classify(type_key(obj))) for obj in after):
            return False
    return True


@contextlib.contextmanager
def adding(doc):
    """In this block many steps are added and the marker is not moved (an import): where it
    stands is asked once, not for each of 300 parts (a file of them took 70 s of it)."""
    mine = doc.Name not in _ADDING and _marker_surely_at_end(doc)
    if mine:
        _ADDING.add(doc.Name)
    try:
        yield
    finally:
        if mine:
            _ADDING.discard(doc.Name)


def _tip_rolled_back(body):
    """True when a solid step of `body` comes after its Tip."""
    tip = getattr(body, "Tip", None)
    group = list(body.Group)
    start = group.index(tip) + 1 if tip in group else 0
    return any(_is_solid_step(o) for o in group[start:])


def rank_before(doc, new, before):
    """Fusion adds a new step at the history marker. `before` is the step right after it: a step
    of another body, a pattern of bodies, a component... By its creation order a step added to a
    body would come after that one: a new sketch went in among the rolled-back steps, hidden
    by the marker (two bodies, rolled back to the first: 2026-12-21), a hole added before a
    pattern would not reach the copies. True when keys changed."""
    if new is None or body_of(new) is None or not _is_step(new):
        return False
    rows = []
    for obj, body in steps(doc):
        rows.append(
            {"name": obj.Name, "body": body.Name if body is not None else None, "key": _key(obj)}
        )
    keys = core.keys_to_go_before(rows, new.Name, before)
    for name, key in keys.items():
        target = doc.getObject(name)
        if target is not None:
            _add_prop(target, "App::PropertyFloat", RANK, "Place in the design timeline")  # no-tr
            setattr(target, RANK, float(key))
    return bool(keys)


_inserts = {"observer": None}


def install_marker_inserts():
    """Watch for new steps (GUI start, and before the marker is first moved, so the
    golden-model builder gets it too). Installed once."""
    if _inserts["observer"] is None:
        _inserts["observer"] = MarkerInserts()
        App.addDocumentObserver(_inserts["observer"])


# -- reading the document ------------------------------------------------------------
def type_key(obj):
    kind = getattr(obj, "Fission180Type", "")
    return "Fission180::" + kind if kind else obj.TypeId


def bodies(doc):
    try:  # (FreeCAD's own filter, in the same order)
        found = doc.findObjects("PartDesign::Body")
    except Exception:
        found = doc.Objects
    return [o for o in found if o.TypeId == "PartDesign::Body"]


# An origin and its planes, axes and point: seven of the ten objects of an empty component or
# body, never a step (left out first: most of an assembly's objects are these)
ORIGIN_TYPES = frozenset(("App::Origin", "App::Plane", "App::Line", "App::Point"))


def body_of(obj):
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return None
    if parent is not None and parent.TypeId == "PartDesign::Body":
        return parent
    return None


def is_helper(obj):
    """An object Fission 180 made for a step (an extrude's profile binder, a revolve's
    axis link, a Single Hole's sketch...): never a step of its own in Fusion."""
    return bool(getattr(obj, ROLE, "")) or getattr(obj, "Fission180Timeline", True) is False


def is_component(obj):
    """A component (Fusion): shown in the timeline as a Component step where it was made,
    hidden while the marker stands before it (rolls_back), never suppressed."""
    try:
        return obj.TypeId == "App::Part"
    except Exception:
        return False


# Steps outside the bodies that roll back with the history marker (components-2): a
# component, a captured move of one, a pattern of components (it sets Fission180Rolls).
ROLLING_TYPES = {"ComponentMove"}
ROLLS = "Fission180Rolls"
# The MESH tab's steps (Insert Mesh, Tessellate, Repair, Remesh ... Direct Edit) sit outside
# the bodies too and roll back with the marker like every Fusion feature (mesh-inspect-2):
# a mesh step the marker stands before is marked ROLLED_BACK (also headless), hidden, not
# listed, uses nothing up (bodies.is_active_step), and its body shows as the step before it
# left it.
MESH_TYPES = ("Mesh::Feature", "Mesh::FeaturePython")
ROLLED_BACK = "Fission180RolledBack"


def is_mesh_step(obj):
    """A MESH tab step of the timeline (not a Separate's piece, not a plain FreeCAD mesh)."""
    try:
        return (
            obj.TypeId in MESH_TYPES
            and bool(getattr(obj, "Fission180Type", ""))
            and not is_helper(obj)
        )
    except Exception:
        return False


def rolls_back(obj):
    try:
        if is_component(obj) or is_mesh_step(obj):
            return True
        if getattr(obj, "Fission180Type", "") in ROLLING_TYPES or getattr(obj, ROLLS, False):
            return True
        return bool(_moved_copies(obj))
    except Exception:
        return False


def _is_step(obj):
    if is_component(obj):
        # an instance (Paste, a pattern's copy) is no step: Fusion keeps occurrences in the
        # browser; a pattern's copies belong to the pattern's step
        return not is_helper(obj)
    if obj.TypeId in NOT_STEPS or is_helper(obj):
        return False
    kind = getattr(obj, "Fission180Type", "")
    if "Analysis" in kind or "Section" in kind:
        return False
    if obj.TypeId in core.KIND_BY_TYPEID or kind:
        return True
    if obj.TypeId == "Part::Feature" and _starts_a_body(obj):
        return False
    try:
        return obj.isDerivedFrom("Part::Feature")
    except Exception:
        return False


def _starts_a_body(obj):
    """True for a plain shape that is a body's starting shape (its BaseFeature): Insert
    STEP's imported solid, "Body1 (imported)". The body's first step (Insert STEP n) stands
    for it; it was a step of its own too, so an inserted file of two parts filled the
    timeline with seven steps, two of them a shape the person never made (insert / export
    hunt, 2026-12-18; also in designs saved before, which lack the timeline note)."""
    try:
        return any(
            o.TypeId == "PartDesign::Body" and getattr(o, "BaseFeature", None) is obj
            for o in obj.InList
        )
    except Exception:
        return False


def steps(doc):
    """[(object, body or None)] in each body's own order, then the rest."""
    return list(_STEP_LIST.ask(doc, lambda: _step_list(doc)))


_STEP_LIST = change_log.Once(errors=False, shapes=False)
_LISTED = change_log.Same()


def _step_list(doc):
    answers, number = _ARE_STEPS.of(doc)
    arranged = change_log.arranged(doc)
    if arranged is None:
        return _put_together(doc, answers)
    # (most changes make no other object a step and put none elsewhere)
    return _LISTED.ask(doc, (number, arranged), lambda: _put_together(doc, answers))


def _put_together(doc, is_step):
    result = []
    inside = set()
    for body in bodies(doc):
        for obj in body.Group:
            inside.add(obj.Name)
            if is_step.get(obj.Name):
                result.append((obj, body))
    for name, yes in is_step.items():
        if not yes or name in inside:
            continue
        obj = doc.getObject(name)
        if body_of(obj) is not None:
            continue  # in a body but not in its list (origin...)
        result.append((obj, None))
    return result


# is it a step of the timeline
_ARE_STEPS = change_log.Answers(lambda obj: obj.TypeId not in ORIGIN_TYPES and bool(_is_step(obj)), shapes=False)


def step_order(doc):
    """Names of the timeline's steps in the timeline's order."""
    return [name for name, _body in placed(doc)]


def placed(doc):
    """[(step's name, its body's name or None)] in the timeline's order (timeline()'s merge,
    without reading each step's state: cheap enough to run before every recompute)."""
    return list(_STEP_LIST.ask(doc, lambda: _placed(doc), "placed"))


def _placed(doc):
    rows = []
    for obj, body in steps(doc):
        rows.append(
            {"name": obj.Name, "body": body.Name if body is not None else None, "key": _key(obj)}
        )
    what = [tuple(row.values()) for row in rows]
    return _LISTED.ask(doc, what, lambda: [(r["name"], r["body"]) for r in core.merge(rows)], "placed")


def _objects_in(value):
    """Document objects inside a link property value (any nesting)."""
    found = []
    if value is None:
        return found
    if hasattr(value, "TypeId") and hasattr(value, "Name"):
        return [value]
    if isinstance(value, (list, tuple)):
        for v in value:
            found += _objects_in(v)
    return found


_LINK_PROPS = {}


def _link_props(obj):
    """[(property, type)] of the link properties of an object (cached per type)."""
    props = obj.PropertiesList
    cache_key = (obj.TypeId, len(props), getattr(obj, "Fission180Type", ""))
    found = _LINK_PROPS.get(cache_key)
    if found is None:
        found = []
        for prop in props:
            try:
                kind = obj.getTypeIdOfProperty(prop)
            except Exception:
                continue
            if kind.startswith(("App::PropertyLink", "App::PropertyXLink")):
                found.append((prop, kind))
        _LINK_PROPS[cache_key] = found
    return found


def uses(obj):
    """Names of objects a step is built from, apart from its body's history chain:
    its sketch, the face/plane it sits on, the steps a pattern repeats, parameters
    in expressions... A step can never move before these."""
    names = set()
    linked = set()
    base = getattr(obj, "BaseFeature", None)
    body_pattern = _is_body_pattern(obj)
    for prop, kind in _link_props(obj):
        try:
            value = getattr(obj, prop)
        except Exception:
            continue
        objs = _objects_in(value)
        linked.update(o.Name for o in objs)
        if prop in CHAIN_PROPS:
            continue
        if body_pattern and prop == "Source":
            continue  # the step it copies follows its place (_body_pattern_uses)
        if prop == "Seen" and "SeenAs" in obj.PropertiesList:
            from . import code_design  # (a Code step: the bodies it looks at follow its place too)

            names.update(code_design.rests_on(obj))
            continue
        if prop == "Base" and base is not None and objs and all(o is base for o in objs):
            continue  # a fillet/chamfer's edges live on the step before it
        if prop == "Faces" and base is not None and objs and all(o is base for o in objs):
            continue  # Press Pull: same
        if prop in ("Picks", "Picks2") and base is not None and all(o is base for o in objs):
            # Fission 180's own fillet / chamfer step (fillet_sets): its picks live on the
            # step before it too, and are found again when that step changes (move())
            continue
        if "Sub" in kind:
            names.update(step_makers.rests_on(obj, prop, value))
            continue
        names.update(o.Name for o in objs)
    try:
        for o in obj.OutList:  # expressions (=Sketch.Constraints.width, parameters)
            if o.Name not in linked:
                names.add(o.Name)
    except Exception:
        pass
    if body_pattern:
        _body_pattern_uses(obj, names)
    # (what its hidden sketch lies on: a hole in a boss stayed on without the boss, and failed)
    for helper in _own_sketches(obj):
        names.discard(helper.Name)
        names |= uses(helper)
    from . import made_bodies, text

    # (a text is no step of its own: letters stood on their own without the sketch they are in)
    for name in list(names):
        sketch = text.sketch_of(obj.Document.getObject(name))
        if sketch is not None and sketch is not obj:
            names.add(sketch.Name)
    names |= made_bodies.makers_used(obj, [obj.Document.getObject(n) for n in names])
    names.discard(obj.Name)
    return names


_USES = change_log.Kept(errors=False, eyes=False)  # {step: uses() of it}


def _uses_read(doc):
    """uses() for asking many steps of `doc` one after the other, while nothing in it changes: read again only of
    those a change reached since. (All of a large design's steps were read twice for each step suppressed or
    deleted, a quarter of a second each time; 2026-12-29.)"""
    kept = _USES.values(doc)

    def read(obj):
        found = kept.get(obj.Name)
        if found is None:
            found = kept[obj.Name] = frozenset(uses(obj))
        return found

    return read


def _own_sketches(obj):
    """The hidden sketches made for step `obj` alone (a Hole's, placed by a click on a face)."""
    try:
        return [
            o
            for o in obj.OutList
            if o.TypeId == "Sketcher::SketchObject" and is_helper(o) and not is_helper(obj)
        ]
    except Exception:
        return []


# -- what the sheet metal steps pick on the step before them ------------------------------
SHEET_STEPS = ("Flange", "Unfold", "Refold", "Rip", "ConvertToSheetMetal")


def _is_sheet_step(obj):
    """A Flange, Hem, Bend, Corner Closure, Unfold, Rip...: what it picks (edges, a stationary
    face, points) is on the step before it, as a fillet's edges are."""
    kind = getattr(obj, "Fission180Type", "")
    return kind in SHEET_STEPS or kind.startswith("SheetMetal")


def _own_ref(obj, prop):
    """(linked step, [names]) of a link to elements of one object, None for none (or several)."""
    try:
        value = getattr(obj, prop)
    except Exception:
        return None
    objs = _objects_in(value)
    if not objs or any(o is not objs[0] for o in objs):
        return None
    return objs[0], _subs_of(value)


def _ref_props(obj):
    """The properties of a step that pick edges / faces on the step before it."""
    return [p for p, kind in _link_props(obj) if "Sub" in kind and p not in CHAIN_PROPS]


def _is_list(obj, prop):
    return "SubList" in obj.getTypeIdOfProperty(prop)


def _set_ref(obj, prop, base, names):
    setattr(obj, prop, [(base, list(names))] if _is_list(obj, prop) else (base, list(names)))


def _is_body_pattern(obj):
    try:
        from . import pattern

        return pattern.is_body_pattern(obj)
    except Exception:
        return False


def _body_pattern_uses(obj, names):
    """A pattern of bodies copies its body as it stands at the pattern's place, so it can
    go anywhere after the body's first step (not only after the step it copies now; its
    references, an edge of a step, still count)."""
    try:
        from . import pattern

        sources = [b for b in pattern.source_bodies(obj) if b is not None]
    except Exception:
        return
    for body in sources:  # every body it copies (several: one step, Fusion)
        try:
            # a body that starts as a copy (another pattern's, a Move/Copy's) exists from
            # that step on
            base = getattr(body, "BaseFeature", None)
            if pattern.is_body_copy(base) and base.Pattern is not None:
                names.add(base.Pattern.Name)
            elif base is not None and _is_step(base):
                names.add(base.Name)
            for o in body.Group:
                if _is_solid_step(o) and _is_step(o):
                    names.add(o.Name)
                    break
        except Exception:
            pass


def problem(obj, broken_before=None):
    """("error"|"warning"|"", reason) for one step."""
    from . import picks, turned_faces

    state = list(getattr(obj, "State", []))
    sketch = obj.TypeId == "Sketcher::SketchObject"
    if "Invalid" in state or "Error" in state:
        if sketch:
            said = _sketch_failure(obj)
            if said:
                return "error", said
        try:
            text = failed_steps.why(obj)
        except Exception:
            text = ""
        return "error", _repeats_failed(obj) or _more_in_profile(obj) or _friendly(obj, text)
    if obj.TypeId == "PartDesign::Thickness":
        from . import shell_rescue

        broken = shell_rescue.went_wrong(obj)
        if broken:
            return "error", broken
    note = known_text(getattr(obj, WARNING, "")) or at_origin_words(obj)
    if not note and getattr(obj, "ToolBodies", None):
        from . import stray_tools

        note = stray_tools.words(obj)  # (a copy an earlier version made: it cuts with the first one's body)
    if note:
        return "warning", note
    if sketch:
        try:
            malformed = _from_zero(obj.MalformedConstraints)
            if malformed:
                return "warning", _blaming(tr("The sketch has broken constraints"), malformed) + "."
            turned = turned_faces.problem(obj, picks.PICKS)
            if turned:
                return "warning", turned
            redundant = _from_zero(obj.RedundantConstraints)
            if redundant:
                return "warning", _blaming(
                    tr("The sketch has redundant constraints"), redundant, _named(obj, redundant)
                ) + "."
        except Exception:
            pass
        # a projected curve whose edge was lost and not found again for sure (picks.py)
        # stays frozen where it was: FreeCAD says nothing (the sketch is up to date)
        try:
            frozen = picks.lost_projected(obj)
        except Exception:
            frozen = []
        if frozen:
            steps = {name.partition(" of ")[2] for name in frozen} - {""}  # ("Edge15 of Pad")  # stays-english
            if steps:
                return "warning", trn(
                    "An edge of {steps} that it projected is gone: the projected curve stays where it was. "
                    "Edit the sketch, delete that curve and project the edge again.",
                    "{n} edges of {steps} that it projected are gone: the projected curves stay where they were. "
                    "Edit the sketch, delete those curves and project the edges again.",
                    len(frozen),
                    steps=_and(sorted(steps)),
                )
            return "warning", trn(
                "An edge of the part that it projected is gone: the projected curve stays where it was. "
                "Edit the sketch, delete that curve and project the edge again.",
                "{n} edges of the part that it projected are gone: the projected curves stay where they were. "
                "Edit the sketch, delete those curves and project the edges again.",
                len(frozen),
            )
        try:
            from . import sketch_auto_project, sketch_spun

            gone = sketch_auto_project.sizes_gone(obj) or sketch_spun.words(obj)
        except Exception:
            gone = ""
        if gone:
            return "warning", gone
        across = _lost_across(obj)
        if across:
            return "warning", across
    for prop, kind in _link_props(obj):
        if "Sub" not in kind or prop in CHAIN_PROPS:
            continue
        try:
            subs = _subs_of(getattr(obj, prop))
        except Exception:
            continue
        lost = [s for s in subs if s.startswith("?")]
        if lost:
            from . import design_units

            return "warning", design_units.in_design_units(_lost_words(obj, prop, lost), obj.Document)
    said = _helper_failure(obj)
    if said:
        return "error", said
    if _repeats_nothing(obj):
        return "warning", (
            tr("What it repeated was deleted: its copies stay as they were, and changes to the steps "
            "before it no longer reach the part. Edit it and pick a feature again, or delete it.")
        )
    from . import idle_steps

    idle = idle_steps.problem(obj)
    return ("warning", idle) if idle else ("", "")


_CONSTRUCTED = ("PartDesign::Plane", "PartDesign::Line", "PartDesign::Point")
_CONSTRUCTED += ("PartDesign::CoordinateSystem",)
_ELEMENTS = {"Face": "face", "Edge": "edge", "Vertex": "corner"}
_DRAWN_ON_GONE = {
    "Face": tr("The face it was drawn on is gone"),
    "Edge": tr("The edge it was drawn on is gone"),
    "Vertex": tr("The corner it was drawn on is gone"),
    "": tr("The face or edge it was drawn on is gone"),
}
_MADE_FROM_GONE = {
    "Face": tr("The face it was made from is gone"),
    "Edge": tr("The edge it was made from is gone"),
    "Vertex": tr("The corner it was made from is gone"),
    "": tr("The face or edge it was made from is gone"),
}


def _and(names):
    """" and ".join(names), for every language."""
    said = names[0] if names else ""
    for name in names[1:]:
        said = tr("{names} and {last}", names=said, last=name)
    return said


def _element(sub):
    """"Face" for "?Pad.Face3"."""
    return re.sub(r"\d+$", "", sub.lstrip("?").rsplit(".", 1)[-1])


def _lost_words(obj, prop, lost):
    """What a step that still stands has lost, where that was, and what to do about it."""
    kind = _element(lost[0])
    if prop == "AttachmentSupport" or obj.TypeId in _CONSTRUCTED:
        rows = _kept_picks(obj).get(prop) or []
        at = rows[0][2].get("c") if len(rows) == 1 else None
        sketch = obj.TypeId == "Sketcher::SketchObject"
        table = _DRAWN_ON_GONE if sketch else _MADE_FROM_GONE
        gone = table.get(kind, table[""])
        if at:
            gone = tr("{something_is_gone}, last at {place}", something_is_gone=gone, place=_place(*at))
        if sketch:
            return tr(
                "{something_is_gone}: the sketch stays where it was. Put it on "
                "another face with Redefine Sketch Plane.",
                something_is_gone=gone,
            )
        return tr(
            "{something_is_gone}: it stays where it was. Edit it and pick another.", something_is_gone=gone
        )
    said = tr("Some edges or faces it was applied to are gone. Edit it and pick them again.")
    return _lost_picks(obj) or said


def _lost_across(sketch):
    """The words for a sketch on, or projected from, something of another component that is gone: its
    hidden copy (components.reference_binder) stays as it was."""
    from . import components

    for ref in sketch.OutList:
        if not components.is_reference(ref) or "Source" not in ref.PropertiesList:
            continue  # (a Spun Profile is hidden like one, and copies nothing)
        source, subs = components.reference_source(ref)
        lost = [s.lstrip("?") for s in subs if s.startswith("?")]
        if lost or source is None or not components.alive(source):
            kind = _ELEMENTS.get(re.sub(r"\d+$", "", lost[0])) if lost else None
            if kind == "face":
                gone = tr("The face of {body} in another component it was made from is gone", body=source.Label)
            elif kind == "edge":
                gone = tr("The edge of {body} in another component it was made from is gone", body=source.Label)
            elif kind:
                gone = tr("The corner of {body} in another component it was made from is gone", body=source.Label)
            else:
                gone = tr("What in another component it was made from is gone")
            return tr(
                "{something_is_gone}: the sketch stays where it was. "
                "Edit the sketch, delete the projected curve and project it again, or put the "
                "sketch on another face with Redefine Sketch Plane.",
                something_is_gone=gone,
            )
    return ""


def _repeats_failed(obj):
    """Why a pattern or mirror fails when a step it repeats has failed itself, or ""."""
    try:
        failed = [o.Label for o in getattr(obj, "Originals", None) or [] if "Invalid" in o.State]
    except Exception:
        return ""
    if not failed:
        return ""
    return tr(
        "What it repeats has failed ({steps}): repair that step, and this one follows.", steps=", ".join(failed[:3])
    )


def _repeats_nothing(obj):
    """A pattern or mirror of features with none left (FreeCAD keeps its last shape and calls it
    valid: three copies of a hole that is not there, 2026-12-22)."""
    try:
        from . import pattern

        if "Originals" not in obj.PropertiesList or obj.Originals or not pattern.is_pattern(obj):
            return False
        options = pattern.read(obj)[1]
        return options.get("pattern_type") == "features" and not options.get("objects")
    except Exception:
        return False


def _helper_failure(obj):
    """Why a hidden object the step is built from failed (a Pipe's path and section, a Hole's
    own sketch), or "": those are no steps of the timeline, and the step itself just keeps its
    old shape (a pipe whose sketch was deleted looked fine; 2026-12-21)."""
    try:
        if not obj.isDerivedFrom("PartDesign::Feature"):
            return ""
        seen = set()
        waiting = list(obj.OutList)
        while waiting:
            helper = waiting.pop()
            if helper.Name in seen:
                continue
            seen.add(helper.Name)
            if not is_helper(helper) or helper.isDerivedFrom("PartDesign::Feature"):
                continue
            state = list(getattr(helper, "State", []))
            if "Invalid" in state or "Error" in state:
                if getattr(helper, ROLE, "") == "HoleSketch":
                    return tr("The face it was on is gone. Edit it and click its place again.")
                return _friendly(helper, failed_steps.why(helper))
            waiting += helper.OutList
    except Exception:
        pass
    return ""


def _more_in_profile(obj):
    """Why FreeCAD's own Pipe / Loft fails once more curves were drawn in a profile sketch
    it takes whole (FreeCAD: "A fatal error occurred when making the pipe"), or ""."""
    kinds = {"Pipe": "sweep", "Loft": "loft"}
    kind = next((kinds[k] for k in kinds if obj.TypeId.startswith("PartDesign::")
                 and obj.TypeId.endswith(k)), None)  # fmt: skip
    if kind is None:
        return ""
    try:
        from . import extrude

        linked = [obj.Profile[0]]
        if kind == "loft":
            linked += [entry[0] for entry in obj.Sections]
        for sketch in linked:
            if getattr(sketch, ROLE, "") == "SketchProfile":  # (drawn again: taken whole)
                from . import sketch_profile_keep

                if [sub for _s, subs in sketch.Areas for sub in subs if sub]:
                    continue
                sketch = sketch_profile_keep.sketch_of(sketch)
            if sketch.isDerivedFrom("Sketcher::SketchObject"):
                if extrude.has_open_line(sketch) or len(extrude._whole_sketch_faces(sketch)) > 1:
                    if kind == "loft":
                        return tr(
                            "{sketch} has more curves now than the loft was made from. Double-click the "
                            "loft and press OK: it then keeps to its own area.",
                            sketch=shown_label(sketch),
                        )
                    return tr(
                        "{sketch} has more curves now than the sweep was made from. Double-click the "
                        "sweep and press OK: it then keeps to its own area.",
                        sketch=shown_label(sketch),
                    )
    except Exception:
        pass
    return ""


def _named(sketch, indices):
    """The constraints `indices` in Fusion's terms, like "the Horizontal on Line 2 and the
    30 mm dimension" (sketch_explain); "" when they cannot be named."""
    try:
        from . import sketch_explain

        text, _count = sketch_explain.words(sketch, indices)
        return text
    except Exception:
        return ""


def _from_zero(found):
    """FreeCAD's constraint numbers (the solver counts from 1) as the constraint list's (from
    0: get_sketch's indexes, Constraints[i])."""
    return sorted({int(i) - 1 for i in found or () if int(i) >= 1})


def _from_text(sketch, what):
    """The constraints (from 0) FreeCAD's saved reason names ("conflicting constraints:9\\n,
    13"): a design just opened has not been solved, so the solver's own lists are empty and
    its raw text, which counts from 1, was shown (2026-12-22)."""
    found = re.search(what + r" constraints?:?\s*(\d[\d\s,]*)", str(failed_steps.why(sketch)))
    return _from_zero(re.findall(r"\d+", found.group(1))) if found else []


def _numbered(indices):
    """"(constraint 3)", "(constraints 2 and 4)": the constraint list's numbers (from 0, as
    get_sketch gives them), so a message and the list always agree (bug report 2026-11-23:
    FreeCAD's own text counts from 1 and named a needed constraint)."""
    if not indices:
        return ""
    numbers = [str(i) for i in indices]
    if len(numbers) == 1:
        return tr("(constraint {number})", number=numbers[0])
    return tr("(constraints {numbers} and {last})", numbers=", ".join(numbers[:-1]), last=numbers[-1])


def _blaming(said, indices, named=""):
    """The clause `said` with the constraints it means: "It has redundant constraints: the Horizontal
    on Line 2 (constraint 3)" (named: _named's words)."""
    if named:
        said = tfmt("{said}: {constraints}", said=said, constraints=named)
    numbers = _numbered(indices)
    return tjoin(" ", [said, numbers]) if numbers else said


# (what is wrong, for the open sketch, only one constraint): the start of sketch_failure's sentence
_HAS_BAD_CONSTRAINTS = {
    ("redundant", True, True): tr("The sketch has a redundant constraint"),
    ("redundant", True, False): tr("The sketch has redundant constraints"),
    ("redundant", False, True): tr("It has a redundant constraint"),
    ("redundant", False, False): tr("It has redundant constraints"),
    ("broken", True, True): tr("The sketch has a broken constraint"),
    ("broken", True, False): tr("The sketch has broken constraints"),
    ("broken", False, True): tr("It has a broken constraint"),
    ("broken", False, False): tr("It has broken constraints"),
}


def _sketch_failure(sketch):
    return sketch_failure(sketch)[0]


def sketch_failure(sketch, in_sketch=False):
    """(why a sketch failed, the constraints to blame) from the solver's last diagnosis (no
    solve): its constraints conflict, say something twice or are broken. The text names them
    in Fusion's terms and gives their numbers in the constraint list (from 0, as get_sketch);
    ("", []) for another failure (FreeCAD's reason then). Never FreeCAD's own "Remove the
    following ..." text: it counts from 1. in_sketch: for the open sketch, whose palette
    note shows them highlighted (sketch_palette)."""
    try:
        conflicting = _from_zero(sketch.ConflictingConstraints) or _from_text(
            sketch, "conflicting"
        )
        if conflicting:
            head = tr("The sketch's constraints conflict") if in_sketch else tr("Its constraints conflict")
            head = _blaming(head, conflicting, _named(sketch, conflicting))
            if in_sketch:
                return tr("{problem}, highlighted. Remove one of them.", problem=head), conflicting
            return tr("{problem}. Edit the sketch and remove one of them.", problem=head), conflicting
        for found, what in (
            (
                _from_zero(sketch.RedundantConstraints) or _from_text(sketch, "redundant"),
                "redundant",
            ),
            (_from_zero(sketch.MalformedConstraints), "broken"),
        ):
            if not found:
                continue
            one = len(found) == 1
            head = _blaming(
                _HAS_BAD_CONSTRAINTS[what, in_sketch, one],
                found,
                _named(sketch, found) if what == "redundant" else "",
            )
            if in_sketch and one:
                return tr("{problem}, highlighted. Delete it.", problem=head), found
            if in_sketch:
                return tr("{problem}, highlighted. Delete them.", problem=head), found
            if one:
                return tr("{problem}. Edit the sketch and delete it.", problem=head), found
            return tr("{problem}. Edit the sketch and delete them.", problem=head), found
    except Exception:
        return "", []
    return "", []


def _friendly(obj, text):
    """FreeCAD's reason in words a Fusion user knows, its lengths in the design's units."""
    from . import design_units

    return design_units.in_design_units(_friendly_words(obj, text), obj.Document)


def _no_solid_before(obj):
    """A step that needs a solid, after one that gives none now (a form edited until it crosses itself is a
    surface body), or ""."""
    try:
        before = getattr(obj, "BaseFeature", None)
        while before is not None and not before.isValid() and getattr(before, "BaseFeature", None) is not None:
            before = before.BaseFeature  # (that one failed for the same reason)
        if before is None or before.Shape.Solids:
            return ""
        if before.Shape.isNull() or not before.Shape.Faces:
            return NOTHING_BEFORE if not before.isValid() else ""
        return tr("{step} is no solid now but a surface body, so this step has nothing to work on. Put {step} right "
                  "and this step is there again.", step=shown_label(before))  # fmt: skip
    except Exception:
        return ""


def _friendly_words(obj, text):
    from . import pattern, pattern_sizes

    before = _no_solid_before(obj)
    if before:
        return before
    text = _plain(text)
    low = text.lower()
    profile = getattr(obj, "Profile", None) if "Profile" in obj.PropertiesList else 0
    if profile is None or (isinstance(profile, tuple) and not profile):
        if obj.TypeId == "PartDesign::Hole":
            return tr("The sketch with its places is gone (deleted?). Edit it and click its places again.")
        return tr("Its profile is gone (deleted?). Edit it and pick a new profile.")
    if pattern.is_pattern(obj):
        said = pattern_sizes.failure(obj, text)
        if said != text:
            return said
    if "sub shape not found" in low and "internalface" in low:
        # (a sketch area the step was built from is gone: a curve around it was deleted, or
        # moved so far the area is no longer there; sketch_area_id follows it otherwise)
        return (
            tr("A sketch profile it was made from is gone: a curve around it was deleted or "
            "changed. Edit it and pick the profile again, or put the curve back.")
        )
    if "total length of zero" in low or "depth of zero" in low or "length too small" in low:
        return tr("Its distance is 0, so there is nothing to make. Edit it and give a distance.")
    if "axis intersects the sketch" in low:
        return (
            tr("Its profile lies on both sides of the axis, so the turned shape would run through itself. Move "
            "the profile to one side of the axis, or edit the step and pick another axis.")
        )
    if "path must not be a null" in low:
        return tr("Its path is empty: the line it followed was deleted. Draw it again, or edit it and pick another path.")
    if "sufficient separation" in low:
        return (
            tr("Two of its profiles lie in the same place, so there is nothing between them. Move one of the "
            "sketches away (Redefine Sketch Plane, or its plane's distance).")
        )
    if "wire is not closed" in low:
        # (an extrude of a whole sketch that now has an open curve: a line, a projected edge)
        places = _open_at(obj)
        if places:
            return tr(
                "Its sketch has an open curve at {places}: it takes the sketch's closed areas. Edit it and "
                "pick the profiles, or make that curve construction.",
                places=places,
            )
        return tr(
            "Its sketch has an open curve: it takes the sketch's closed areas. Edit it and "
            "pick the profiles, or make that curve construction."
        )
    if "linked shape object is empty" in low:
        sketch = _profile_sketch(obj)
        if sketch is not None and not sketch.Shape.Edges and not sketch.Shape.Vertexes:
            return (
                tr("Its sketch {sketch} is empty: what it was made from was deleted. Draw it again, or "
                "delete this step.", sketch=shown_label(sketch))
            )
    if "invalid section shape" in low:
        for sketch in _sections_of(obj):
            if not sketch.Shape.Edges and not sketch.Shape.Vertexes:
                return tr("Its section {sketch} is empty: draw it again.", sketch=shown_label(sketch))
    gone = re.search(r"Property '([^']+)' not found in", text)
    bound = re.search(r"in property binding '[^']*#[^'.]*\.([^']+)'", text)
    if gone and bound:
        return (
            tr("Its {field} follows {parameter}, and there is no parameter of that name any more. Add it again, "
            "or give a number.", field={"Length": tr("Distance")}.get(bound.group(1), known_text(bound.group(1))),
            parameter=gone.group(1))
        )
    if "edge link" in low or "face link" in low or "face reference" in low or "missing element" in low:
        lost = _lost_picks(obj)
        if lost:
            return lost
        return tr("Some edges or faces it was applied to no longer exist. Edit it and pick them again.")
    if "no longer exist" in low or re.search(r"\?(face|edge|vertex)\d", low):
        lost = _lost_picks(obj)
        if lost:
            return lost
        text = re.sub(r"\b(face|edge|corner|point|plane) \?[A-Z][a-z]+\d+", r"\1 it picked", text)
        text = re.sub(
            r"\?(Face|Edge|Vertex)\d+", lambda m: "the %s it picked" % _ELEMENTS[m.group(1)], text  # no-tr
        )
        text = text[:1].upper() + text[1:]
    if "attachengine" in low and "not found" in low:
        # (a sketch on a pattern's copy that is no longer made, on a boss that was deleted)
        return (
            tr("What it was placed on is gone (a face or an edge an earlier step no longer makes). "
            "Bring that back, or delete this step and draw it on another face.")
        )
    if "attachengine" in low and "no planar face" in low:
        # (the name it kept is a bend or an edge now: a corner relief made bigger renumbered
        # the sheet's faces, and which one it was could not be told for sure)
        return (
            tr("The flat face it was on is gone, or an earlier step changed it so much that it "
            "cannot be told from the others. Place this step on a face again (Edit it, or "
            "Redefine Sketch Plane for a sketch), or undo that change.")
        )
    if "base feature's toposhape is invalid" in low or "no base" in low:
        return NOTHING_BEFORE
    if "multiple solids" in low:
        return tr("The result would be separate pieces; a body must stay one solid.")
    if not text or text in ("Valid", "Touched", "Error", "Invalid"):
        lost = _lost_picks(obj)
        if lost:
            return lost
        for name in sorted(uses(obj)):
            before = obj.Document.getObject(name)
            if before is not None and any(s in before.State for s in ("Invalid", "Error")):
                return tr("What it is built on ({step}) could not be computed.", step=shown_label(before))
        kind = "%s %s" % (getattr(obj, "TypeId", ""), getattr(obj, "Label", ""))
        said = tr("This step could not be computed.")
        try_this = core.what_to_try(kind)
        return tjoin(" ", [said, try_this]) if try_this else said
    kernel = core.kernel_reason(text, getattr(obj, "TypeId", ""), getattr(obj, "Label", ""))
    if kernel:
        return kernel
    return text


def _profile_sketch(obj):
    profile = getattr(obj, "Profile", None)
    sketch = profile[0] if isinstance(profile, (tuple, list)) and profile else profile
    return sketch if getattr(sketch, "TypeId", "") == "Sketcher::SketchObject" else None


def _sections_of(obj):
    found = [_profile_sketch(obj)]
    for row in getattr(obj, "Sections", None) or []:
        part = row[0] if isinstance(row, (tuple, list)) else row
        found += [part] + list(getattr(part, "OutList", None) or [])  # (one area of a sketch)
    return [o for o in found if getattr(o, "TypeId", "") == "Sketcher::SketchObject"]


def _open_at(obj):
    """ "(80, 0) and (80, 50)": the loose ends of the step's sketch ("" for more than four,
    or none)."""
    try:
        sketch = _profile_sketch(obj)
        ends = []
        for i, curve in enumerate(sketch.Geometry):
            if sketch.getConstruction(i) or not hasattr(curve, "StartPoint"):
                continue
            for p in (curve.StartPoint, curve.EndPoint):
                near = next((q for q in ends if (q - p).Length < 1e-5), None)
                ends.remove(near) if near is not None else ends.append(p)
        if not 0 < len(ends) <= 4:
            return ""
        return _and([_place(p.x, p.y) for p in ends])
    except Exception:
        return ""


def _place(*numbers):
    return "(%s)" % ", ".join("%.6g" % (round(v, 3) + 0.0) for v in numbers)


def _kept_picks(obj):
    """{property: [[object, element, what it was like]]}: what picks.py keeps of a step's picks."""
    from . import picks

    try:
        return json.loads(getattr(obj, picks.PICKS, "") or "{}")
    except ValueError:
        return {}


def _lost_picks(obj):
    """ "1 of its 4 edges is gone, it was at (0, 50, 5)...": which picks of a fillet, a shell...
    an earlier step no longer makes, by the place kept with each pick (picks.py)."""
    try:
        lost, count, kind = [], 0, "Edge"
        for prop, rows in _kept_picks(obj).items():
            now = _subs_of(getattr(obj, prop, None))
            count += len(now)
            for sub, row in zip(now, rows):
                if sub.startswith("?"):
                    lost.append(row[2].get("c"))
                    kind = row[2].get("k", kind)
        if not lost or not all(lost):
            return ""
        if count == 1:
            place = _place(*lost[0])
            if kind == "Face":
                return tr("Its face is gone, last at {place}. Edit it and pick it again.", place=place)
            if kind == "Vertex":
                return tr("Its vertex is gone, last at {place}. Edit it and pick it again.", place=place)
            return tr("Its edge is gone, last at {place}. Edit it and pick it again.", place=place)
        n, places = len(lost), _and([_place(*c) for c in lost[:3]])
        if kind == "Face":
            return trn("{n} of its {count} faces is gone, last at {places}. Edit it and pick them again.",
                       "{n} of its {count} faces are gone, last at {places}. Edit it and pick them again.",
                       n, count=count, places=places)  # fmt: skip
        if kind == "Vertex":
            return trn("{n} of its {count} vertices is gone, last at {places}. Edit it and pick them again.",
                       "{n} of its {count} vertices are gone, last at {places}. Edit it and pick them again.",
                       n, count=count, places=places)  # fmt: skip
        return trn("{n} of its {count} edges is gone, last at {places}. Edit it and pick them again.",
                   "{n} of its {count} edges are gone, last at {places}. Edit it and pick them again.",
                   n, count=count, places=places)  # fmt: skip
    except Exception:
        return ""


def _plain(text):
    """FreeCAD's messages without the C++ noise."""
    text = str(text).strip()
    for prefix in ("Exception: ", "<Exception> "):
        if text.startswith(prefix):
            text = text[len(prefix) :]
    return text


def _subs_of(value):
    subs = []
    if isinstance(value, tuple) and len(value) == 2 and hasattr(value[0], "Name"):
        part = value[1]
        if isinstance(part, str):
            return [part] if part else []
        return [s for s in part if isinstance(s, str) and s]
    if isinstance(value, (list, tuple)):
        for v in value:
            subs += _subs_of(v)
    return subs


def is_suppressed(obj):
    return bool(getattr(obj, "Suppressed", False)) or bool(getattr(obj, SUPPRESSED, False))


def _key(obj):
    rank = getattr(obj, RANK, None)
    if isinstance(rank, float) and rank > 0:
        return rank
    return float(obj.ID)


def display_names(doc, objs):
    """{name: what the timeline calls it ("Sketch 2", "Plane 1", or the name the user
    gave it)} for those of ``objs`` that are timeline steps: Fusion's browser and timeline
    show one name. Pass every object of the kinds wanted (steps are numbered per kind)."""
    kept = _NAME_ROWS.values(doc)
    rows = []
    for obj in objs:
        try:
            name = obj.Name
            if name not in kept:
                kept[name] = _is_step(obj) and {
                    "name": name,
                    "label": obj.Label,
                    "type_id": type_key(obj),
                    "key": _key(obj),
                    "created": float(obj.ID),
                }
            if kept[name]:
                rows.append(kept[name])
        except Exception:
            continue
    return core.display_names(rows)


_NAME_ROWS = change_log.Kept(errors=False, shapes=False)


def _helper_problems(doc):
    """{step name: reason} of the steps whose hidden helper is in error (a Pipe's path or
    section): the step keeps its last shape and FreeCAD calls it valid, so a pipe whose path
    came apart looked fine in the timeline and to an AI (2026-12-21)."""
    from . import primitives

    found = {}
    for obj in doc.Objects:
        if obj.isValid():
            continue
        try:
            if not getattr(obj, primitives.ROLE, ""):
                continue
            reason = _friendly(obj, failed_steps.why(obj))
            for user in obj.InList:
                if not getattr(user, primitives.ROLE, "") and _is_step(user):
                    found.setdefault(user.Name, reason)
        except Exception:
            continue
    return found


def shown_label(obj):
    """The name the browser and the timeline show for `obj` ("Sketch 4" for the sketch
    FreeCAD calls Sketch003, "Plane 2" for Plane001, "Origin" for the origin point): a
    dialog or a message names things as the person sees them named."""
    try:
        if obj.TypeId == "App::Point" and getattr(obj, "Role", "") == "Origin":
            return "Origin"
        doc = obj.Document
        names = _STEP_LIST.ask(doc, lambda: display_names(doc, doc.Objects), "names")
        return names.get(obj.Name) or obj.Label
    except Exception:
        return getattr(obj, "Label", "")


def snapshot(doc, deps=True):
    """(features, tips) for timeline_core.build(). ``deps`` (what each step uses) is
    only needed to reorder; the timeline's 0.4 s refresh leaves it out."""
    # (the modules each step asks, imported once per read: 276 imports a read before; a
    # failed import of extrude_bodies leaves the followers' problems out, as it did)
    try:
        from . import extrude_bodies
    except Exception:
        extrude_bodies = None
    try:
        from . import modify_bodies
    except Exception:
        modify_bodies = None
    explain = []  # sketch_explain, imported at the first sketch (as before)
    helped = _helper_problems(doc)
    kept, used = _STEPS.values(doc), _uses_read(doc) if deps else None
    given, features = _GIVEN.ask(doc, None, dict, ("rows", deps)), []
    for obj, body in steps(doc):
        row = kept.get(obj.Name)
        if row is None:
            row = kept[obj.Name] = _read_step(obj, body, extrude_bodies, modify_bodies, explain)
        error = row["error"]
        if not row["suppressed"] and not error and not row["warning"]:
            error = helped.get(obj.Name, "")
        # Fusion's timeline knows which component each feature belongs to.
        home = doc.getObject(row["component_name"]) if row["component_name"] else None
        component = home.Label if home is not None else ""
        needs = sorted(used(obj)) if (deps and not row["own_label"]) else []
        # (the very same row again while it says the same: timeline_core.Last)
        before = given.get(row["name"])
        if before is None or before[1:4] != (error, component, needs) or before[0] != row:
            before = given[row["name"]] = (
                row, error, component, needs, dict(row, error=error, deps=needs, component=component)
            )
        features.append(before[4])
    if len(given) > len(features):  # (steps that went)
        for name in set(given) - {row["name"] for row in features}:
            del given[name]
    tips = {}
    for body in bodies(doc):
        tip = _step_at_or_before(body, getattr(body, "Tip", None))
        tips[body.Name] = tip.Name if tip is not None else None
    return features, tips


def read_some(doc, seconds):
    """What the steps of the design say of themselves is read again, where it is not known, for so long at a time:
    True when all of it is there, and the timeline is put together from it. (All the steps of a big design in one go
    held the window half a second when it was opened or computed as a whole.) Never raises: snapshot() meets the same
    trouble and says so."""
    try:
        from . import extrude_bodies, modify_bodies

        if change_log.number(doc, eyes=False) is None:
            return True  # (nothing is kept of this design: read in one go)
        end, kept, explain = time.perf_counter() + seconds, _STEPS.values(doc), []
        due = [(obj, body) for obj, body in steps(doc) if obj.Name not in kept]
        for i, (obj, body) in enumerate(due):
            if i and time.perf_counter() >= end:  # (one at least each time, or it would never end)
                return False
            kept[obj.Name] = _read_step(obj, body, extrude_bodies, modify_bodies, explain)
    except Exception:
        pass
    return True


_GIVEN = change_log.Same()  # each step's row as last given out
_STEPS = change_log.Kept(eyes=False)  # what each step says of itself (change_log: until a change reaches it)


def _read_step(obj, body, extrude_bodies, modify_bodies, explain):
    """One step for snapshot(), all but what the rest of the design tells: a helper of it in
    error, what it uses, the name of its component."""
    from . import components

    off = is_suppressed(obj)
    component = is_component(obj)
    # A suppressed step is off, not broken: FreeCAD's complaints about it (its face
    # went with what was suppressed) are not shown, like Fusion.
    kind, reason = ("", "") if (off or component) else problem(obj)
    if not off and not kind and not component:
        # A multi-body extrude is one step: a problem in another body shows on it.
        kind, reason = _follower_problem(obj, extrude_bodies, modify_bodies)
    # (assembly context) the component whose timeline lists the step: the one active
    # when it was made, also for a step on a body of another component
    container = components.step_home(obj, body)
    return {
        "name": obj.Name,
        "label": _step_label(obj),
        "type_id": "App::Part" if component else type_key(obj),
        "body": body.Name if body is not None else None,
        "key": _key(obj),
        "created": float(obj.ID),
        "suppressed": off,
        "error": reason if kind == "error" else "",
        "warning": reason if kind == "warning" else "",
        "group": getattr(obj, GROUP, "") or "",
        "group_name": getattr(obj, GROUP_NAME, "") or "",
        "component_name": container.Name if container is not None else "",
        # A component step is called by the component's name (Component1, Bracket).
        "own_label": component,
        # Outside the bodies, these roll back with the marker (timeline_core.build).
        "rolls": rolls_back(obj),
        # Fusion's padlock on a fully constrained sketch (read, not solved)
        "locked": _locked(obj, explain),
    }


def _locked(obj, explain=None):
    """explain: a list holding sketch_explain once a call imported it (snapshot's, per read)."""
    if obj.TypeId != "Sketcher::SketchObject":
        return False
    if explain:
        return explain[0].fully_constrained(obj)
    from . import sketch_explain

    if explain is not None:
        explain.append(sketch_explain)
    return sketch_explain.fully_constrained(obj)


# -- multi-body steps (an extrude that acts on several bodies) ----------------------------
# Such an extrude is one timeline step (the "lead") plus hidden follower steps in the other
# bodies (extrude_bodies.py, Fission180Role ExtrudeFollower, linked to the lead by "Source"). A
# follower is never a step of its own, but it can be a body's Tip.
FOLLOWER_ROLES = ("ExtrudeFollower", "ModifyFollower")  # ModifyFollower: modify_bodies.py


def is_follower(obj):
    return getattr(obj, ROLE, "") in FOLLOWER_ROLES


def followers(doc, names):
    """Names of the follower steps of the steps ``names`` (they go with them)."""
    names = set(names)
    found = []
    for obj in doc.Objects:
        if not is_follower(obj):
            continue
        lead = getattr(obj, "Source", None)
        if lead is not None and lead.Name in names:
            found.append(obj.Name)
    return found


_IMPORT = object()  # _follower_problem: import extrude_bodies itself


def _follower_problem(obj, extrude_bodies=_IMPORT, modify_bodies=_IMPORT):
    """extrude_bodies, modify_bodies: the modules when the caller imported them (None: the
    import failed)."""
    try:
        # a Shell, Draft, Scale, Lip, Snap Fit... acting on several bodies
        if modify_bodies is _IMPORT:
            from . import modify_bodies
        if modify_bodies is not None and modify_bodies.followers_of(obj):
            return modify_bodies.follower_problem(obj)
    except Exception:
        pass
    try:
        if extrude_bodies is _IMPORT:
            from . import extrude_bodies
        if extrude_bodies is None:
            return "", ""
        # an extrude, revolve, sweep or loft; a Box, Coil... acting on several bodies
        # (primitive_bodies.py: its hidden steps are an extrude's followers)
        if extrude_bodies.lead_kind(obj) or extrude_bodies.followers_of(obj):
            return extrude_bodies.follower_problem(obj)
    except Exception:
        pass
    return "", ""


def _step_at_or_before(body, tip):
    """The body's Tip as the timeline knows it: a follower step is no step of its own, so the
    last real solid step at or before it (timeline_core reads an unknown Tip as "no
    information" and would show the body's rolled-back steps as done)."""
    if tip is None or not is_helper(tip):
        return tip
    group = list(body.Group)
    try:
        at = group.index(tip)
    except ValueError:
        return tip
    for obj in reversed(group[:at]):
        if _is_solid_step(obj) and _is_step(obj):
            return obj
    return None


def raise_follower_tips(doc, tips):
    """``tips`` ({body: tip name or None}) with every follower of an active lead included:
    the marker after a multi-body extrude must keep its cuts in the other bodies too, but
    timeline_core names only real steps as Tips (a follower's body would roll back to the
    step before the follower). Followers of a rolled-back or suppressed lead stay out."""
    tips = dict(tips)

    def tip_of(body):
        if body.Name in tips:
            return doc.getObject(tips[body.Name]) if tips[body.Name] else None
        return getattr(body, "Tip", None)

    def index(body, obj):
        try:
            return list(body.Group).index(obj)
        except ValueError:
            return -1

    for _round in range(10):  # chains (a follower body that leads another extrude)
        changed = False
        for obj in doc.Objects:
            if not is_follower(obj) or is_suppressed(obj):
                continue
            lead = getattr(obj, "Source", None)
            if lead is None or is_suppressed(lead):
                continue
            lead_body, own = body_of(lead), body_of(obj)
            if lead_body is None or own is None:
                continue
            lead_tip = tip_of(lead_body)
            if lead_tip is None or index(lead_body, lead) > index(lead_body, lead_tip):
                continue  # the lead is rolled back
            current = tip_of(own)
            if current is None or index(own, current) < index(own, obj):
                tips[own.Name] = obj.Name
                changed = True
        if not changed:
            break
    return tips


def timeline(doc, deps=True):
    """The design's timeline (timeline_core). `deps`: with what each step uses, to move one; without it, it is
    mostly the one the panel has just read, at no cost."""
    if _ONE_READ and doc.Name in _ONE_READ[-1]:
        return _ONE_READ[-1][doc.Name]
    deps = deps or bool(_ONE_READ)

    def read():
        what = snapshot(doc, deps) + (marker_note(doc),)
        last = _GIVEN.ask(doc, None, core.Last, ("last", deps))
        return _BUILT.ask(doc, what, lambda: core.build(*what, last=last), deps)

    found = _TIMELINES.ask(doc, read, deps)
    if _ONE_READ:
        _ONE_READ[-1][doc.Name] = found
    return found


_TIMELINES = change_log.Once(eyes=False)  # the timeline as last read (question: with deps)
_BUILT = change_log.Same()  # ... and as last built: most changes change nothing a step says


def look_again(doc):
    """The panel's look while nothing happens: a few of the steps are read again, in case FreeCAD
    changed something without a word (change_log). True when one did: the timeline is read anew."""
    from . import extrude_bodies, modify_bodies

    now = _STEP_LIST.ask(doc, lambda: {obj.Name: (obj, body) for obj, body in steps(doc)}, "by name")  # no-tr
    explain = []

    def read(name):
        found = now.get(name)
        return _read_step(*found, extrude_bodies, modify_bodies, explain) if found is not None else None

    other = _STEPS.look(doc, read)
    if other:
        _TIMELINES.forget(doc.Name)
    return other


def read_whole(doc):
    """The next timeline is put together anew, the steps as they are kept (once a minute)."""
    _TIMELINES.forget(doc.Name)


_ONE_READ = []  # [{document name: its timeline}] of the one_read blocks running


@contextlib.contextmanager
def one_read():
    """In this block, which changes nothing in the design, its timeline is read once (an AI
    connector call asked for it two and three times in a row, 25 ms each at 80 steps)."""
    _ONE_READ.append({})
    try:
        yield
    finally:
        _ONE_READ.pop()


@contextlib.contextmanager
def marker_stays(doc):
    """In this block, which moves no marker, the timeline (without deps) is the one it is now: each joint on a body
    that is made asks which steps are after the marker, and read all of it."""
    _ONE_READ.append({doc.Name: timeline(doc, deps=False)})
    try:
        yield
    finally:
        _ONE_READ.pop()


def marker_note(doc):
    """The step right after the marker when it stands before a sketch, a plane or a
    component (see timeline_core), kept in the document so it is saved with it: a property
    of the design's settings object, which Undo and Redo put back with the Tips (it was in
    Document.Meta, which Undo does not cover: Ctrl+Z after the marker was dragged from
    before a sketch or a component to the end put it before the next solid step, the sketch
    or component shown). Designs saved before keep theirs in Meta until the marker moves."""
    try:
        from . import direct

        holder = direct.settings(doc)
        if holder is not None and MARKER_PROP in holder.PropertiesList:
            return getattr(holder, MARKER_PROP) or ""
        return doc.Meta.get(MARKER_NOTE, "")
    except Exception:
        return ""


def _set_marker_note(doc, name):
    try:
        from . import direct

        holder = direct.settings(doc, create=bool(name))
        if holder is not None:
            if MARKER_PROP not in holder.PropertiesList:
                _add_prop(
                    holder,
                    "App::PropertyString",
                    MARKER_PROP,
                    "The step right after the history marker (a sketch, plane or component)",  # no-tr
                )
            if (getattr(holder, MARKER_PROP) or "") != (name or ""):
                setattr(holder, MARKER_PROP, name or "")
        meta = dict(doc.Meta)
        if MARKER_NOTE in meta:  # (an older design's: the property holds it from now on)
            meta.pop(MARKER_NOTE, None)
            doc.Meta = meta
    except Exception:
        pass


# -- helpers for operations ------------------------------------------------------------
class undo_title:
    """While it is entered, the undo steps these operations make are named `title` instead
    of their own name ("Suppress Fillet 1"). The AI tools name every undo step after the
    call ("AI: Suppress"), which the AI panel's Undo last AI step looks for
    (fission180/ai/executor.py)."""

    titles = []

    def __init__(self, title):
        self.title = title

    def __enter__(self):
        undo_title.titles.append(self.title)
        return self

    def __exit__(self, *exc):
        undo_title.titles.pop()
        return False


def transaction_title(title):
    """The name an undo step this module (or direct.py) opens gets: `title`, or the name
    undo_title asked for."""
    return undo_title.titles[-1] if undo_title.titles else title


_JOINED = []  # names of the designs inside a `joined` block


@contextlib.contextmanager
def joined(doc, title):
    """Several of this module's operations (delete, delete_bodies, components.remove) as one
    undo step `title`: inside, theirs are not opened or closed on their own. All is taken
    back when one of them raises."""
    if doc.Name in _JOINED:
        yield
        return
    _transaction(doc, title)
    _JOINED.append(doc.Name)
    try:
        yield
    except BaseException:
        _JOINED.remove(doc.Name)
        transactions.close(doc, abort=True)
        from . import undo_fast

        if not undo_fast.after_cancel(doc):  # (the shapes are back too; all after the change was computed again)
            recompute(doc)
        raise
    _JOINED.remove(doc.Name)
    transactions.close(doc)


@contextlib.contextmanager
def inside(doc):
    """This module's operations as a part of the undo step the caller has open already: they
    neither open nor close one."""
    if doc.Name in _JOINED:
        yield
        return
    _JOINED.append(doc.Name)
    try:
        yield
    finally:
        _JOINED.remove(doc.Name)


def end_transaction(doc, abort=False):
    """Close the undo step _transaction opened (inside `joined`: left to the whole. Suppress and
    Unsuppress closed it themselves: a size changed after them in the same action, a switch of
    configuration, was in no undo step and stayed when the rest went back, 2026-12-22)."""
    if doc.Name not in _JOINED:
        transactions.close(doc, abort=abort)


_WAITED = {}  # design in the middle of an operation -> in_pieces.left() of it before


def _refused(doc):
    """An operation that cannot be done is taken back: the design is as it was before it, and what had waited since a
    Stop waits again (computed here, in the middle of the operation, it went to other edges without a word)."""
    end_transaction(doc, abort=True)
    if _WAITED.get(doc.Name) and doc.Name not in _JOINED:
        from . import undo_fast

        undo_fast.wait_again(doc, *_WAITED[doc.Name])
    else:
        recompute(doc)


def _transaction(doc, title):
    if doc.Name in _JOINED:
        return
    if not doc.UndoMode:
        doc.UndoMode = 1  # headless documents: a refused move must be able to roll back
    failed_steps.rest_beside(doc, None)  # (each of these settles in its own undo step, where none comes to rest)
    doc.openTransaction(transaction_title(title))


def _set_tips(doc, tips):
    tips = raise_follower_tips(doc, tips)
    for body_name, tip_name in tips.items():
        body = doc.getObject(body_name)
        if body is None:
            continue
        tip = doc.getObject(tip_name) if tip_name else None
        current = getattr(body, "Tip", None)
        if current is not tip:
            body.Tip = tip
            _show_only_tip(body, tip)
    show_marker_state(doc)


def show_marker_state(doc):
    """In Fusion a sketch or construction plane after the history marker does not exist
    yet, so it is not drawn. Those that were shown are hidden while the marker is before
    them and shown again once it passes them. The same for a component made after the
    marker and the copies of a pattern of components; a component's captured moves after
    the marker are undone (component_move.apply_history)."""
    try:
        tl = timeline(doc, deps=False)
    except Exception:
        return
    _follow_root_steps(doc, tl)
    follow_mesh_steps(doc, tl)
    if not App.GuiUp:
        return
    for item in tl.items:
        if item.solid or item.body is None:
            continue
        obj = doc.getObject(item.name)
        if obj is None or obj.ViewObject is None:
            continue
        try:
            if item.state == "rolled_back":
                if obj.ViewObject.Visibility:
                    _add_prop(obj, "App::PropertyBool", ROLLED_HIDDEN, "Hidden by the marker")  # no-tr
                    setattr(obj, ROLLED_HIDDEN, True)
                    obj.ViewObject.Visibility = False
            elif getattr(obj, ROLLED_HIDDEN, False):
                setattr(obj, ROLLED_HIDDEN, False)
                if not is_suppressed(obj):
                    obj.ViewObject.Visibility = True
        except Exception:
            pass


ROLLED_SHOWN = "Fission180RolledShown"  # a component the marker hid was shown before


def _follow_root_steps(doc, tl=None):
    """Components, their captured moves and patterns of components follow the history
    marker and suppression (Fusion): a component made after the marker is hidden (also in
    the browser), a pattern's copies go with their step, captured moves after the marker
    are undone. Never raises."""
    try:
        from . import component_move

        component_move.apply_history(doc)
    except Exception as exc:
        from . import _remember

        _remember("info", "timeline: component positions: %s" % exc)  # no-tr
    _copies_follow(doc)
    if not App.GuiUp:
        return
    try:
        tl = tl or timeline(doc, deps=False)
    except Exception:
        return
    for obj, hide in _root_hides(doc, tl):
        try:
            hide_by_marker(obj, hide)
        except Exception:
            pass


def _root_hides(doc, tl):
    """[(a component or a pattern's new body, True when the marker or suppression takes it out
    of the design)], for every step outside the bodies."""
    found = []
    stepped = set(tl.names())
    for item in tl.items:
        if item.body is not None:
            continue
        obj = doc.getObject(item.name)
        if obj is None:
            continue
        try:
            if is_component(obj):
                hide = item.state == "rolled_back" and not _done_inside(doc, tl, obj)
                found.append((obj, hide))
                found += [(copy, hide) for copy in _stepless_occurrences(obj, stepped)]
            elif rolls_back(obj):
                hide = item.state == "rolled_back" or is_suppressed(obj)
                found += [(part, hide) for part in _pattern_parts(doc, obj)]
                # a pattern of bodies: its new bodies
                found += [(body, hide) for body in _pattern_bodies(obj) + _moved_copies(obj)]
                from . import construct_pattern

                if construct_pattern.is_construction_pattern(obj):
                    found += [(datum, hide) for datum in construct_pattern.copies(obj)]
        except Exception:
            continue
    return found


def bodies_at_marker(doc, found, tl=None):
    """Those of the bodies `found` that the design has at the history marker: without a later
    component's, a later pattern's or mirror's copies. Asked of the timeline itself, so it is
    right without a window too (there nothing is hidden). tl: the timeline just read (the
    design unchanged since). Never raises."""
    from . import components

    try:
        tl = tl if tl is not None else timeline(doc, deps=False)
        gone = {obj.Name for obj, hide in _root_hides(doc, tl) if hide}
        if not gone:
            return list(found)
        return [
            body
            for body in found
            if body.Name not in gone
            and not any(part.Name in gone for part in components.ancestors(body))
        ]
    except Exception:
        return list(found)


def _copies_follow(doc):
    """An occurrence's copy of a body suppressed away is emptied with it (instances)."""
    try:
        from . import instances

        instances.follow_suppressed(doc)
    except Exception:
        pass


def _stepless_occurrences(part, stepped):
    """The occurrences of component `part` that have no step of their own in the timeline
    (a pasted "Bracket:2", the screws a Hardware step put in its other holes): they cannot
    exist before their original does, so the marker hides them with it (they stayed on show
    and in the browser while the original was rolled back). A pattern's or a mirror's copies
    follow their own step (_pattern_parts)."""
    try:
        from . import instances

        return [
            copy
            for copy in instances.instances_of(part)
            if copy.Name not in stepped
            and instances.pattern_of(copy) is None
            and not instances.is_mirrored(copy)
        ]
    except Exception:
        return []


def follow_mesh_steps(doc, tl=None):
    """Mesh steps follow the history marker (Fusion rolls every feature back): a step the
    marker stands before is marked ROLLED_BACK and hidden with its pieces (GUI), so the body
    shows as the step before it left it (nothing active uses that one up any more:
    bodies.sync_consumed shows it again). Rolled forward, each is shown as it was. True when
    a step changed sides. Never raises."""
    try:
        found = [o for o in change_log.typed(doc) if is_mesh_step(o)]
        if not found:
            return False
        tl = tl or timeline(doc, deps=False)
        rolled = {i.name for i in tl.items if i.state == "rolled_back"}
        changed = False
        for obj in found:
            back = obj.Name in rolled
            for member in [obj] + _mesh_pieces(obj):
                if bool(getattr(member, ROLLED_BACK, False)) != back:
                    _add_prop(member, "App::PropertyBool", ROLLED_BACK, "After the history marker")  # no-tr
                    setattr(member, ROLLED_BACK, back)
                    changed = True
                if App.GuiUp:
                    hide_by_marker(member, back)
        if changed:
            from . import bodies as body_tools

            body_tools.sync_consumed(doc)
        return changed
    except Exception as exc:
        from . import _remember

        _remember("info", "timeline: mesh steps and the marker: %s" % exc)  # no-tr
        return False


def _mesh_pieces(step):
    try:
        from . import mesh

        return mesh.pieces_of(step)
    except Exception:
        return []


def _pattern_bodies(step):
    try:
        from . import pattern

        return pattern.copy_bodies(step) if pattern.is_body_pattern(step) else []
    except Exception:
        return []


def _moved_copies(step):
    """The new body of a Move with Create Copy: its step stands outside the bodies."""
    if getattr(step, "Fission180Type", "") != "MoveCopy" or body_of(step) is not None:
        return []
    return [o for o in step.InList if o.TypeId == "PartDesign::Body" and o.BaseFeature is step]


def _done_inside(doc, tl, part):
    """True when a step inside the component is before the marker (a component made from
    a body that existed before it stays: hiding it would hide that body too)."""
    from . import components

    for item in tl.items:
        if item.body is None or item.state != "done":
            continue
        # where the step's geometry is (its body's component), not whose timeline lists it
        body = doc.getObject(item.body)
        holder = components.container_of(body) if body is not None else None
        if holder is not None and components.is_inside(holder, part):
            return True
    return False


def hidden_for(doc, tl, active):
    """Names of the steps of timeline ``tl`` the active component ``active`` hides (none
    when the design itself is active). Fusion's timeline shows the active component's
    steps and those of the components inside it; a step belongs to the component that
    was active when it was made (components.step_home), a component's own step to that
    component."""
    from . import components

    if doc is None or active is None:
        return set()
    hidden = set()
    for item in tl.items:
        try:
            obj = doc.getObject(item.name)
            if obj is None:
                hidden.add(item.name)
                continue
            if is_component(obj):
                home = obj
            else:
                body = doc.getObject(item.body) if item.body else None
                home = components.step_home(obj, body)
            if home is None or not components.is_inside(home, active):
                hidden.add(item.name)
        except Exception:
            hidden.add(item.name)
    return hidden


def _pattern_parts(doc, step):
    # (through the links to the step: every joint and component asks this after every change)
    found = {}
    for obj in step.InList:
        if is_component(obj) and getattr(obj, "Fission180Pattern", None) is step:
            found[obj.Name] = obj
    return sorted(found.values(), key=lambda o: o.ID)


def hide_by_marker(obj, hide):
    """Hide a component (with all in it) while the marker stands before it, and show it
    again as it was once the marker passes it."""
    vobj = getattr(obj, "ViewObject", None)
    if vobj is None:
        return
    if hide:
        if getattr(obj, ROLLED_HIDDEN, False):
            return
        _add_prop(obj, "App::PropertyBool", ROLLED_HIDDEN, "Hidden by the marker")  # no-tr
        _add_prop(obj, "App::PropertyBool", ROLLED_SHOWN, "Shown before the marker hid it")  # no-tr
        setattr(obj, ROLLED_SHOWN, bool(vobj.Visibility))
        setattr(obj, ROLLED_HIDDEN, True)
        if vobj.Visibility:
            vobj.Visibility = False
    elif getattr(obj, ROLLED_HIDDEN, False):
        setattr(obj, ROLLED_HIDDEN, False)
        if getattr(obj, ROLLED_SHOWN, True) and not vobj.Visibility:
            vobj.Visibility = True


def hidden_by_marker(obj):
    """True for a component (or anything in one) the history marker hides."""
    from . import components

    current = obj
    for _depth in range(30):
        if current is None:
            return False
        if is_component(current) and getattr(current, ROLLED_HIDDEN, False):
            return True
        current = components.container_of(current)
    return False


def place_root_step(obj):
    """A step outside the bodies made while the timeline is rolled back goes in at the
    history marker (Fusion adds every new step there), not after the rolled-back steps,
    where the marker would hide it at once. Only rolling steps (a component, a captured
    move) need it."""
    doc = obj.Document
    try:
        if _marker_surely_at_end(doc):
            return False
        tl = timeline(doc, deps=False)
    except Exception:
        return False
    item = tl.find(obj.Name)
    if tl.at_end or item is None or item.index < tl.marker:
        return False
    others = [i for i in tl.items if i.name != obj.Name]
    new_items = others[: tl.marker] + [item] + others[tl.marker :]
    keys = core._keys_for(new_items, obj.Name)
    for name, key in keys.items():
        target = doc.getObject(name)
        if target is not None:
            _add_prop(target, "App::PropertyFloat", RANK, "Creation order (moved)")  # no-tr
            setattr(target, RANK, float(key))
    return bool(keys)


def _show_only_tip(body, tip):
    """A PartDesign body is drawn through its Tip, but changing the Tip from Python does not
    hide the features after it or show the new Tip: after a marker roll the 3D view showed
    the wrong step, and a click on the part could land on a face of a rolled-back feature
    (a sketch attached there then failed). Show exactly the new Tip, like FreeCAD's own
    "Set tip" command does."""
    from . import body_visibility

    try:
        for obj in body.Group:
            if obj.isDerivedFrom("PartDesign::Feature"):
                body_visibility._set(obj, obj is tip)  # (without a window too: it is saved)
    except Exception:
        pass


def _add_prop(obj, kind, name, doc_text=""):
    if name not in obj.PropertiesList:
        # 4 = hidden, 16 = changing it does not mark the step for recompute
        obj.addProperty(kind, name, "Fission180", doc_text, 4 | 16)


def _errors(doc):
    return {
        obj.Name
        for obj, _body in steps(doc)
        if "Invalid" in list(getattr(obj, "State", [])) or "Error" in list(obj.State)
    }


CUTS = ("PartDesign::Pocket", "PartDesign::Hole", "PartDesign::Groove", "PartDesign::Subtractive")


def _cut_nothing(doc):
    """Steps that take material away with no solid before them: FreeCAD shows what they would
    cut as a solid (the plate suppressed, its slot stood there as a block)."""
    found = set()
    for obj, _body in steps(doc):
        if not obj.TypeId.startswith(CUTS) or is_suppressed(obj):
            continue
        base = getattr(obj, "BaseFeature", None)
        if base is None or base.Shape.isNull():
            found.add(obj.Name)
    return found


def _label(doc, name):
    tl = timeline(doc, deps=False)
    item = tl.find(name)
    return item.display if item is not None else name


# -- history marker --------------------------------------------------------------------
@busy.says(tr("Moving the timeline marker"))
def roll(doc, tips, title="Roll History Marker", before=None):  # no-tr
    """Set the bodies' Tips (the history marker), one undo step; ``before``: the step
    right after the marker when it stands before a sketch/plane."""
    from . import marker_roll

    install_marker_inserts()
    if not tips:
        if (before or "") == marker_note(doc):
            return False
        # only sketches, planes or components change sides: nothing is built from these, but an undo step
        # like any marker drag (it had none: Ctrl+Z then undid the step before it)
        _transaction(doc, title)
        try:
            with marker_roll.only_what_changes(doc) as left:
                _set_marker_note(doc, before)
                show_marker_state(doc)
            if left:  # (a component's captured position, what takes a component as one shape)
                recompute(doc)
        except Exception:
            end_transaction(doc, abort=True)
            raise
        end_transaction(doc)
        return True
    _transaction(doc, title)
    try:
        with marker_roll.only_what_changes(doc):
            _set_marker_note(doc, before)
            _set_tips(doc, tips)
        recompute(doc)
    except Exception:
        end_transaction(doc, abort=True)
        raise
    end_transaction(doc)
    return True


def roll_to_end(doc):
    tl = timeline(doc, deps=False)
    return roll(doc, core.tips_for_step(tl, "end"), "Roll History Marker to End")  # no-tr


def current_tips(doc):
    return {b.Name: (b.Tip.Name if b.Tip is not None else None) for b in bodies(doc)}


def set_marker_untracked(doc, tips, before=None):
    """Move the marker without an undo step: Fusion rolls to a step while it is edited
    and back afterwards, and neither is something to undo (the edit itself is)."""
    install_marker_inserts()
    _set_marker_note(doc, before)
    if not tips:
        show_marker_state(doc)
        return False
    with quiet():
        _set_tips(doc, tips)
    recompute(doc)
    return True


def _picks_paused(fn):
    """The operation decides which steps break and keeps their references itself:
    picks.Keeper must not point a step at another edge meanwhile, and what a step rests on
    half way through is not remembered as what the person picked (remember_references)."""
    import functools

    @functools.wraps(fn)
    def run(doc, *args, **kwargs):
        from . import in_pieces, picks

        name = doc.Name
        if name in _REFS_HELD:
            return fn(doc, *args, **kwargs)  # (a delete inside a delete: one operation)
        _WAITED[name] = in_pieces.left(doc)
        remember_references(doc)  # as they are before it: the steps after a gap keep them
        picks.operation_begins(doc)
        _REFS_HELD.append(name)
        try:
            with picks.paused():
                result = fn(doc, *args, **kwargs)
            # (what was computed after recompute_kept settled the picks: _rescue_blends)
            picks.remember_now(doc)
        finally:
            _WAITED.pop(name, None)
            _REFS_HELD.remove(name)
            picks.operation_ends(name)
        try:
            remember_references(doc)  # as the operation left the design
        except Exception:
            pass
        return result

    return run


@_picks_paused
def _compute_there(doc, lain, rounds=HOLD_ROUNDS):
    """goes_along: the recompute, with every sketch lying as `lain` says ({name: its frame})."""
    _FRAMES[doc.Name] = lain  # (what every recompute compares with: settle)
    recompute_kept(doc)
    for _round in range(rounds):  # (what stands on a sketch put right is right after it)
        if not _hold_frames(doc):
            break
        recompute_kept(doc)
    _remember_frames(doc)


_FIRST = {}  # design -> {"errors": steps in error before, "waits": one fails that did not}, see recompute_kept


def _settled_first(doc):
    """True when a step fails that did not before, and what becomes of it is not settled yet (recompute_kept)."""
    first = _FIRST.get(doc.Name)
    if first is not None and _errors(doc) - first["errors"]:
        first["waits"] = True
    return first is not None and first["waits"]


ONE_BY_ONE = 3  # so many steps that fail are switched off before what stands on them is computed; then all at once


def _failures_first(doc, off):
    """recompute(), and a step that fails now finds its faces and edges again, goes on without some or goes off (`off()`)
    before what stands on it is computed: FreeCAD leaves that out by itself, and it was computed on the shape before the
    failed step, twice, and once more when the step was off (2026-12-29)."""
    from . import picks

    first = _FIRST[doc.Name] = {"errors": _errors(doc), "waits": False}
    seen, times = set(), 0
    try:
        recompute(doc)
        while first["waits"]:
            with quiet():
                changed = picks.put_back(doc) or picks.go_on_without(doc)
            # (with the steps that fail: a chamfer that lost its edge and has it back has the picks it had when the
            # fillet before it was put right, and went off without having been tried)
            now = (picks.state_of(doc), frozenset(_errors(doc))) if changed else None
            if changed and now not in seen:
                seen.add(now)
            elif off is not None and times < ONE_BY_ONE and off():
                times += 1
            else:
                break
            first["waits"] = False
            recompute(doc)
    finally:
        _FIRST.pop(doc.Name, None)
    if first["waits"]:
        recompute(doc)  # (it stays in error: what comes after it is built on what came before it)


@_keeping
def recompute_kept(doc, off=None):
    """recompute() in a timeline operation and after Undo / Redo: the steps after what changed keep the faces and edges
    they picked that are still there (picks.put_back), round by round (a step put right
    changes the ones after it). `off()`: switches off the steps that break now, True when there were some."""
    from . import picks

    _failures_first(doc, off)
    seen = set()
    while True:
        with quiet():
            changed = picks.put_back(doc) or picks.go_on_without(doc)
        now = picks.state_of(doc) if changed else None
        if not changed or now in seen:
            break  # (six rounds at most until 2026-12-23: the seventh step of a chain went off)
        seen.add(now)
        recompute(doc)
    if picks.operating(doc):
        from . import shell_rescue

        shell_rescue.after_operation(doc)
        picks.remember_now(doc)


# -- suppress --------------------------------------------------------------------------
def dependents(doc, names, soft=()):
    """Steps that use any of ``names``, directly or through each other. ``soft``: (user,
    used) links left out (a sketch's projected face that follows the design)."""
    users, used = {}, _uses_read(doc)
    for obj, _body in steps(doc):
        for dep in used(obj):
            if (obj.Name, dep) not in soft:
                users.setdefault(dep, set()).add(obj.Name)
    found = set()
    todo = list(names)
    while todo:
        n = todo.pop()
        for user in users.get(n, ()):
            if user not in found and user not in names:
                found.add(user)
                todo.append(user)
    return found


MAKERS = ("PartDesign::Pad", "PartDesign::Revolution", "PartDesign::Additive", "PartDesign::FeatureBase")


class StandsOn:
    """What each step stands on, read once, to say which steps go off with others (the configuration
    table's cells): what it is made from, what made the edges and faces it picked on its body, and
    a solid before it to work on. The design itself, once it is switched, is always right
    (suppressed_along); this is for the rows not shown yet."""

    def __init__(self, doc, names, known=None):
        """names: the steps that may be switched off; known: `needs` as they were while a step that is
        off now was on (what it picked is not there to be asked)."""
        from . import picks

        soft = set(_soft_links(doc))
        for name in names:
            if not is_suppressed(doc.getObject(name)):
                soft |= _faces_that_stay(doc, {name})
        self.needs, self.solids = {}, {}
        inside = {}
        for name in names:
            for one in _inside_components(doc, [name]):
                inside.setdefault(one, set()).add(name)
        before = {}  # {body: the steps so far in it that make a solid by themselves}
        used = _uses_read(doc)
        for obj, body in steps(doc):
            needs = {n for n in used(obj) if (obj.Name, n) not in soft} | inside.get(obj.Name, set())
            base = getattr(obj, "BaseFeature", None)
            kept = _own_links(obj) if is_suppressed(obj) else {}
            for prop, _kind in _link_props(obj) if base is not None and not kept else ():
                if prop in ("Base", "Faces", "Edges", "Picks", "Picks2"):
                    for linked, subs in picks.curves._items(getattr(obj, prop)):
                        if linked is base and subs and not any(x.startswith("?") for x in subs):
                            needs |= step_makers.makers(obj, prop, linked, list(subs))
            if is_suppressed(obj):
                needs |= set((known or {}).get(obj.Name, ()))
            self.needs[obj.Name] = needs - {obj.Name}
            if body is None or not _is_solid_step(obj):
                continue
            there = before.setdefault(body.Name, [])
            if obj.TypeId.startswith(MAKERS) or not there:
                there.append(obj.Name)
            else:
                self.solids[obj.Name] = list(there)

    def off(self, named):
        """{step: the one of `named` (steps switched off) it goes off with}."""
        why = {}
        cause = lambda n: n if n in named else why.get(n)
        for _round in range(len(self.needs)):
            fresh = {}
            for name, needs in self.needs.items():
                if name in named or name in why:
                    continue
                gone = sorted(n for n in needs if cause(n))
                solids = self.solids.get(name)
                if gone:
                    fresh[name] = cause(gone[0])
                elif solids and all(cause(n) for n in solids):
                    fresh[name] = cause(solids[0])
            if not fresh:
                break
            why.update(fresh)
        return why


def _soft_links(doc):
    try:
        from . import sketch_auto_project

        return step_makers.soft(doc, sketch_auto_project.soft_links(doc)) | _off_their_face(doc)
    except Exception:
        return set()


def _off_their_face(doc):
    """{(name, step name)}: sketches whose face went earlier (sketch_kept.py). They stay where they lie, and the link
    to the step that had the face only says where to go back to: it does not switch them off with that step."""
    from . import sketch_kept

    found = set()
    for obj, _body in steps(doc):
        for placed in [obj] + _own_sketches(obj):
            if not sketch_kept.kept(placed):
                continue
            projected = {n for n, _subs in _entries(getattr(placed, "ExternalGeometry", None) or [])}
            found |= {(obj.Name, n) for n, _subs in _entries(placed.AttachmentSupport) if n not in projected}
    return found


def _before(step, off):
    """The step whose shape `step` shows once the steps named in `off` are suppressed: the
    nearest one before it that stays on, or None."""
    seen = set()
    base = getattr(step, "BaseFeature", None)
    while base is not None and base.Name not in seen:
        seen.add(base.Name)
        if base.Name not in off and not is_suppressed(base):
            return base
        base = getattr(base, "BaseFeature", None)
    return None


def _same_flat_face(face, shape):
    """True when `shape` has a flat face on the plane of `face`, facing the same way, with some
    of its area in common."""
    try:
        if face.findPlane() is None:
            return False
        u0, u1, v0, v1 = face.ParameterRange
        way = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        spot = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        box = face.BoundBox
        for other in shape.Faces:
            if not box.intersect(other.BoundBox) or other.findPlane() is None:
                continue
            u0, u1, v0, v1 = other.ParameterRange
            normal = other.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
            there = other.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
            if normal.dot(way) < 1.0 - 1e-9 or abs((there - spot).dot(way)) > 1e-6:
                continue
            if face.common(other).Area > 1e-6:
                return True
    except Exception as exc:
        App.Console.PrintLog("[Fission 180] suppress: a face not compared (%s)\n" % exc)
    return False


def _pressed_face(step, sub):
    """The face of the part before a Press Pull that it moved to its face `sub`: the picked
    flat face that faces the same way, the step's distance away. "" when it is none of them."""
    from . import presspull

    if not presspull.is_press_pull(step) or not step.Faces:
        return ""
    source, names = step.Faces
    try:
        face = step.Shape.getElement(sub.split(".")[-1])
        if face.findPlane() is None:
            return ""
        for name in names:
            picked = source.Shape.getElement(name)
            if picked.findPlane() is None:
                continue
            ends = []
            for f in (picked, face):
                u0, u1, v0, v1 = f.ParameterRange
                u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
                ends.append((f.valueAt(u, v), f.normalAt(u, v)))
            (p, way), (q, now) = ends
            if way.dot(now) < 1.0 - 1e-9 or abs((q - p).dot(way) - step.Distance.Value) > 1e-6:
                continue
            down = face.copy()
            down.translate(way * -step.Distance.Value)
            if down.common(picked).Area > 1e-6:
                return name.split(".")[-1]
    except Exception as exc:
        App.Console.PrintLog("[Fission 180] suppress: a pressed face (%s)\n" % exc)
    return ""


def _pressed(doc, off):
    """{name: (step name, its face now, the face without the step)}: the sketches and planes on a
    face a Press Pull in `off` moved. Fusion keeps them on that face, where it is without the
    step; FreeCAD has no name in common for the two, so suppress() moves them over."""
    found = {}
    for obj, _body in steps(doc):
        if obj.Name in off or "AttachmentSupport" not in obj.PropertiesList:
            continue
        entries = _entries(obj.AttachmentSupport)
        if len(entries) != 1 or len(entries[0][1]) != 1 or entries[0][0] not in off:
            continue
        step = doc.getObject(entries[0][0])
        if _before(step, off) is not getattr(step, "BaseFeature", None):
            continue  # (the part before it is off too: another shape)
        name = _pressed_face(step, entries[0][1][0])
        if name:
            found[obj.Name] = (step.Name, entries[0][1][0], name)
    return found


def _put_on(doc, pressed, back=False):
    """Put the objects of _pressed on the face without the step, or `back` on the step's. True
    when one was moved."""
    moved = False
    for name, (step, was, now) in pressed.items():
        obj, on = doc.getObject(name), doc.getObject(step)
        if obj is None or on is None:
            continue
        if back:
            entries = _entries(obj.AttachmentSupport)
            here = [[e[0], [s.lstrip("?") for s in e[1]]] for e in entries]
            if here != [[step, [now]]]:
                continue  # (put on something else meanwhile)
        obj.AttachmentSupport = [(on, (was if back else now,))]
        moved = True
    return moved


def _stays_without(obj, step, off):
    """True when `obj` (a sketch or plane on a face of `step`) still has that face once `step` is
    off: a Move's faces are those of the part before it, only elsewhere; another step's when the
    part before it has the same flat face, and every projected edge of the sketch, unchanged."""
    before = _before(step, off)
    if before is None or before.Shape.isNull():
        return False
    from . import curves, move, sketch_auto_project, sketch_external

    faces = [
        sub
        for linked, subs in _entries(getattr(obj, "AttachmentSupport", None))
        if linked == step.Name
        for sub in subs
    ]
    if move.is_move(step):
        return True
    if not faces:
        return False
    for sub in faces:
        name = sub.split(".")[-1]
        if not name.startswith("Face"):
            return False
        if not _same_flat_face(step.Shape.getElement(name), before.Shape):
            return False
    follows = sketch_auto_project.source(obj) if curves.is_sketch(obj) else (None, None)
    for linked, subs in _entries(getattr(obj, "ExternalGeometry", None) or []):
        if linked != step.Name:
            continue
        for sub in subs:
            name = sketch_external.plain_sub(step, sub)
            if follows == (step, name) and sketch_auto_project._followable(obj):
                continue  # (projected again as it is without the step)
            kind = "".join(c for c in name if c.isalpha())
            element = step.Shape.getElement(name)
            if not sketch_external.same_element(before.Shape, element, kind):
                return False
    return True


def _faces_that_stay(doc, off):
    """{(name, step name)}: sketches and planes on a face of a step in `off` that is there
    without it as well. Fusion turns off what lost its reference, not everything that came later:
    a sketch on the top of a part that was moved is on that top with the Move off too (G-44)."""
    found = set()
    for obj, _body in steps(doc):
        if obj.Name in off:
            continue
        for placed in [obj] + _own_sketches(obj):
            if "AttachmentSupport" not in placed.PropertiesList:
                continue
            for name in {n for n, _subs in _entries(placed.AttachmentSupport)} & set(off):
                step = doc.getObject(name)
                try:
                    if "Suppressed" in step.PropertiesList and _stays_without(placed, step, off):
                        found.add((obj.Name, name))
                except Exception as exc:
                    App.Console.PrintLog("[Fission 180] suppress: %s (%s)\n" % (obj.Name, exc))
    return found


def _only_carried(doc, off):
    """{(name, step name)}: steps, sketches and planes that rest on nothing of a Move or a Scale in
    `off` but the faces and edges it carried along: they are on the part without it as well."""
    from . import carried

    placed = {n for n in off if doc.getObject(n) and carried.only_placed(doc.getObject(n))}
    found, used = set(), _uses_read(doc)
    for obj, _body in steps(doc) if placed else ():
        if obj.Name in off:
            continue
        for name in used(obj) & placed:
            picked = [
                prop
                for prop, kind in _link_props(obj)
                if prop not in CHAIN_PROPS and doc.getObject(name) in _objects_in(getattr(obj, prop))
                and "Sub" not in kind
            ]
            if not picked:
                found.add((obj.Name, name))
    return found


def _lost_their_face(doc, kept):
    """Names of `kept` (_faces_that_stay) whose face FreeCAD did not find again after all."""
    lost = set()
    for name, _step in kept:
        obj = doc.getObject(name)
        for placed in _own_sketches(obj) or [obj]:
            if "AttachmentSupport" not in placed.PropertiesList:
                continue  # (an extrude up to a face: it says itself that it is red)
            entries = _entries(placed.AttachmentSupport)
            if not entries or any(s.startswith("?") for _o, subs in entries for s in subs):
                lost.add(name)
    return lost


def _lost_a_pick(obj):
    """An edge or a face that `obj` names is gone ("?Edge2")."""
    for prop, kind in _link_props(obj):
        if "Sub" in kind and prop not in CHAIN_PROPS:
            for _name, subs in _entries(getattr(obj, prop, None)):
                if any(s.startswith("?") for s in subs):
                    return True
    return False


def _link_snapshot(doc):
    """{object: {property: (kind, [[linked name, [subs]], ...])}} of every reference to
    edges/faces, so references FreeCAD marks lost while a step is off come back."""
    snap = {}
    for obj, _body in steps(doc):
        for prop, kind in _link_props(obj):
            if "Sub" not in kind or prop in CHAIN_PROPS:
                continue
            try:
                value = getattr(obj, prop)
            except Exception:
                continue
            entries = _entries(value)
            if entries and not any(s.startswith("?") for _o, subs in entries for s in subs):
                snap.setdefault(obj.Name, {})[prop] = (kind, entries)
    return snap


def _entries(value):
    if value is None:
        return []
    if isinstance(value, tuple) and len(value) == 2 and hasattr(value[0], "Name"):
        subs = value[1]
        subs = [subs] if isinstance(subs, str) else list(subs)
        return [[value[0].Name, [s for s in subs if s]]]
    entries = []
    if isinstance(value, list):
        for v in value:
            entries += _entries(v)
    return [e for e in entries if e[1]]


def _restore_links(doc, snap, back=()):
    """Put back references that went missing ('?Edge2'); {(object, property)} of those. Not those of a
    step that is still off (one not in `back`): what it stands on is not there yet, and "Face8" is
    another face until then; what is noted for the step it went off with has them. The names are
    those of the part as it was then: _call_back looks where each one is now."""
    restored = set()
    for obj_name, props in snap.items():
        obj = doc.getObject(obj_name)
        if obj is None or (is_suppressed(obj) and obj_name not in back):
            continue
        for prop, (kind, entries) in props.items():
            try:
                current = _entries(getattr(obj, prop))
            except Exception:
                continue
            if not any(s.startswith("?") for _o, subs in current for s in subs):
                continue
            targets = [(doc.getObject(n), subs) for n, subs in entries]
            if any(t is None for t, _s in targets):
                continue
            try:
                if "SubList" in kind:
                    setattr(obj, prop, [(t, tuple(s)) for t, s in targets])
                else:
                    setattr(obj, prop, (targets[0][0], targets[0][1]))
                restored.add((obj_name, prop))
            except Exception:
                pass
    return restored


def _call_back(doc, links, objs):
    """The steps `objs` just switched on have what they picked again: a lost one by the names of then
    (`links`), and after that each its own face or edge wherever that is now, or none, which it says
    (picks.switched_on). True when a pick changed."""
    from . import picks

    named, before = {}, _link_snapshot(doc)
    for name, prop in _restore_links(doc, links, {o.Name for o in objs}):
        named.setdefault(name, set()).add(prop)
    known = {o.Name for o in objs}
    for obj in objs + [doc.getObject(n) for n in sorted(set(named) - known)]:
        picks.switched_on(obj, named.get(obj.Name, ()))
    return _link_snapshot(doc) != before


def can_suppress(obj):
    """A step of the timeline, a component's own step too: Fusion suppresses a component
    through the timeline entry that made it (its API's Design.setSuppressed takes an
    occurrence; Configurations suppress components from the browser that way), and what is
    in it goes with it (suppress)."""
    if obj is None:
        return False
    return is_component(obj) or obj.TypeId not in NOT_STEPS


def _inside_components(doc, names):
    """{names} of the steps inside the components among ``names`` (their bodies' steps and
    the components nested in them): a component's step suppressed takes them along, as the
    features that depend on a suppressed one in Fusion."""
    from . import components

    parts = [doc.getObject(n) for n in names]
    parts = [p for p in parts if p is not None and is_component(p)]
    found = set()
    if not parts:
        return found
    for obj, body in steps(doc):
        holder = body if body is not None else obj
        if obj.Name in names:
            continue
        if any(holder is not p and components.is_inside(holder, p) for p in parts):
            found.add(obj.Name)
    return found


def why_not_suppress(obj, tl=None):
    """Why Suppress Features is greyed for the step ``obj`` ("" when it is not): its menu
    entry says so. (A component's own step was greyed with no word; it is suppressed now,
    with all in it.) ``tl``: unused, kept for callers. Never raises."""
    try:
        if obj is None or can_suppress(obj):
            return ""
        return tr("This step cannot be suppressed.")
    except Exception:
        return ""


def _set_suppressed(obj, on):
    if "Suppressed" in obj.PropertiesList:
        if bool(obj.Suppressed) != on:
            obj.Suppressed = on
        return
    # Sketches and construction geometry: FreeCAD has no suppression for them. Off
    # means hidden and frozen where it is (its plane may be gone), like Fusion.
    _add_prop(obj, "App::PropertyBool", SUPPRESSED, "Suppressed in the timeline")  # no-tr
    _add_prop(obj, "App::PropertyString", SUPPRESS_INFO + "Own", "State before suppressing")  # no-tr
    if on and not getattr(obj, SUPPRESSED):
        state = {"visible": None, "mode": getattr(obj, "MapMode", None)}
        if App.GuiUp and obj.ViewObject is not None:
            # (hidden only by the marker: shown once it passes, so shown when it is back on)
            hidden_for_now = bool(getattr(obj, ROLLED_HIDDEN, False))
            state["visible"] = bool(obj.ViewObject.Visibility) or hidden_for_now
            obj.ViewObject.Visibility = False
        setattr(obj, SUPPRESS_INFO + "Own", json.dumps(state))
        if state["mode"] not in (None, "Deactivated"):
            obj.MapMode = "Deactivated"
        setattr(obj, SUPPRESSED, True)
    elif not on and getattr(obj, SUPPRESSED):
        try:
            state = json.loads(getattr(obj, SUPPRESS_INFO + "Own") or "{}")
        except ValueError:
            state = {}
        if state.get("mode") not in (None, "Deactivated"):
            obj.MapMode = state["mode"]
        if App.GuiUp and obj.ViewObject is not None and state.get("visible"):
            obj.ViewObject.Visibility = True
        setattr(obj, SUPPRESSED, False)
        try:
            obj.touch()
        except Exception:
            pass


def _switch_off(obj):
    """_set_suppressed, with the step's own hidden sketches: a hole's sketch whose face went with
    a boss failed, and FreeCAD then computes nothing that comes after the hole."""
    _set_suppressed(obj, True)
    for sketch in _own_sketches(obj):
        _set_suppressed(sketch, True)


def _names(names):
    return [names] if isinstance(names, str) else list(names)


def _note_suppressed(obj, info):
    """Writes down what went off with a step. Only a note, nothing is built from it: the step
    stays as up to date as it was (left touched, Redo built the design again)."""
    fresh = not any(state in obj.State for state in ("Touched", "Invalid", "Error"))
    _add_prop(obj, "App::PropertyString", SUPPRESS_INFO, "Suppressed together with this")  # no-tr
    setattr(obj, SUPPRESS_INFO, info)
    if fresh:
        obj.purgeTouched()


@busy.says(tr("Suppressing or unsuppressing steps"))
@_picks_paused
def suppress(doc, names):
    """Suppress steps and, like Fusion, the steps that depend on them, as one undo
    step. Returns the names suppressed with them."""
    names = [n for n in _names(names) if doc.getObject(n) is not None]
    for n in names:
        if not can_suppress(doc.getObject(n)):
            raise TimelineError(tr("This step cannot be suppressed."))
    names = [n for n in names if not is_suppressed(doc.getObject(n))]
    if not names:
        return []
    from . import bodies as body_tools
    from . import picks

    used_up = body_tools.follows_steps(doc)
    links = _link_snapshot(doc)
    remembered = picks.memories(doc)
    broken_before = _errors(doc) | _cut_nothing(doc)
    title = ", ".join(_label(doc, n) for n in names[:3])
    _transaction(doc, "Suppress %s" % title)  # no-tr
    try:
        # A sketch whose projected face comes from a step being suppressed stays on (its
        # face is projected again as it is without the step), as in Fusion.
        group = set(names) | _inside_components(doc, names)  # (a component: all in it)
        stay = _faces_that_stay(doc, group)  # (so does one on a face that is there without it)
        pressed = _pressed(doc, group)
        stay |= {(name, step) for name, (step, _was, _now) in pressed.items()}
        stay |= _only_carried(doc, group)
        group |= dependents(doc, group, _soft_links(doc) | stay)
        pressed = {n: v for n, v in pressed.items() if n not in group}
        group |= set(followers(doc, group))  # a multi-body extrude goes off in every body
        with quiet():
            for n in group:
                _switch_off(doc.getObject(n))
            if pressed:
                recompute(doc)
                _put_on(doc, pressed)

        def broken_now():
            """Steps that only break now (their edges were made by it) go off too."""
            newly = ((_errors(doc) | _cut_nothing(doc)) - broken_before) - group
            newly |= _lost_their_face(doc, stay)
            newly = {n for n in newly if not is_suppressed(doc.getObject(n))}
            if not newly:
                return False
            # (those that lost an edge or a face first: another may only be red because the part
            # failed before it, and is fine once they are off)
            newly = {n for n in newly if _lost_a_pick(doc.getObject(n))} or newly
            broken = {n for n in newly if "BaseFeature" in doc.getObject(n).PropertiesList}
            still = _faces_that_stay(doc, group | broken)  # (the same for what stands on those)
            stay.update(still)
            # (red only because the step its face is on is: it has it when that one is off)
            newly = (newly - {name for name, step in still if step in newly}) or newly
            more = newly | dependents(doc, newly, _soft_links(doc) | still)
            more |= set(followers(doc, more))
            with quiet():
                for n in more - group:
                    _switch_off(doc.getObject(n))
            group.update(more)
            return True

        recompute_kept(doc, broken_now)
        for _round in range(12):
            if not broken_now():
                break
            recompute_kept(doc, broken_now)
        if any(rolls_back(doc.getObject(n)) for n in group if doc.getObject(n) is not None):
            _follow_root_steps(doc)  # a suppressed move of a component puts it back
            recompute(doc)
        _copies_follow(doc)  # the screws Hardware put in the other holes go too
        info = json.dumps({"with": sorted(group - set(names)), "links": links, "pressed": pressed})
        for n in names:
            obj = doc.getObject(n)
            _note_suppressed(obj, info)
        for n in group & set(remembered) & set(links):  # (its picks were lost: those of before)
            _keep_own_links(doc.getObject(n), links[n])
        with_sketches = [doc.getObject(n) for n in group]
        with_sketches += [sketch for obj in with_sketches for sketch in _own_sketches(obj)]
        picks.remember_as(with_sketches, remembered)
        body_tools.follow_used_up(doc, used_up)
    except Exception:
        _refused(doc)
        raise
    end_transaction(doc)
    return sorted(group - set(names))


def _suppress_info(obj):
    """What suppress() wrote down at a step: {"with": [names], "links": ..., "pressed": ...}."""
    try:
        return json.loads(getattr(obj, SUPPRESS_INFO, "") or "{}")
    except ValueError:
        return {}


def _in_the_way(doc, group, named):
    """The steps suppressed on their own that keep a step of `group` (just turned on) from
    being built: one it is made from, or, when it fails, those before it in its body. Not for
    the steps `named`: the person asked for them, and their failure says what they miss."""
    off = {obj.Name for obj, _body in steps(doc) if is_suppressed(obj)}
    if not off:
        return []
    along = suppressed_along(doc)
    soft = _soft_links(doc)
    parts = {n: _inside_components(doc, [n]) for n in off if is_component(doc.getObject(n))}
    broken = _errors(doc) | _cut_nothing(doc)
    needed = set()
    for name in group:
        obj = doc.getObject(name)
        if name in named or name in off:
            continue
        faces = _entries(getattr(obj, "AttachmentSupport", None))
        if name in broken or any(sub.startswith("?") for _n, subs in faces for sub in subs):
            base = getattr(obj, "BaseFeature", None)
            while base is not None:
                needed |= {base.Name} & off
                base = getattr(base, "BaseFeature", None)
            needed |= uses(obj) & off
            continue
        # (a face of a step that is off may be there without it, or not: suppress() knows)
        needed |= {n for n in uses(obj) & off if (name, n) not in soft}
        needed |= {part for part, inside in parts.items() if name in inside}
    roots = needed - set(along)
    for name in needed & set(along):
        roots |= along[name]
    return sorted(roots)


def _under(doc, names, alone=False):
    """The steps suppressed on their own that a step of `names`, or (not `alone`) one that comes
    back with it, is built on: directly, by the steps between, or as an earlier step of its body."""
    along = suppressed_along(doc)
    off = {obj.Name for obj, _body in steps(doc) if is_suppressed(obj)} - set(along) - set(names)
    if not off:
        return []
    back = {n for n, roots in along.items() if roots & set(names)}
    group = set(names) | (set() if alone else back)
    parts = [n for n in off if is_component(doc.getObject(n))]
    needed = {n for n in parts if _inside_components(doc, [n]) & group}
    seen, queue = set(group), [doc.getObject(n) for n in group]
    while queue:
        step = queue.pop()
        base = getattr(step, "BaseFeature", None)
        for below in uses(step) | ({base.Name} if base is not None else set()):
            if below not in seen and doc.getObject(below) is not None:
                seen.add(below)
                queue.append(doc.getObject(below))
    return sorted(needed | seen & off)


def _on_the_whole_part(doc, names, under):
    """Steps `names` of a configuration come back on, while the ones `under` them stay off: all of
    them on, then those off again, as in a design that never had another configuration. Put
    straight onto the part without them, a bevel stood on it that goes off with them when they are
    switched off: one configuration was two parts, by the one before it, and a round came back on
    a corner of the plate, not on the boss (2026-12-23)."""
    from . import picks

    _transaction(doc, "Unsuppress %s" % ", ".join(_label(doc, n) for n in names[:3]))  # no-tr
    try:
        with inside(doc):
            links = {}
            for obj in doc.Objects:
                if is_suppressed(obj):
                    for name, props in _suppress_info(obj).get("links", {}).items():
                        links.setdefault(name, {}).update({p: tuple(v) for p, v in props.items()})
            back = unsuppress(doc, names + under)
            picks.operation_begins(doc)
            suppress(doc, under)
            if _call_back(doc, links, []):  # (all on, one of them could not be built)
                recompute_kept(doc)
    except Exception:
        _refused(doc)
        raise
    end_transaction(doc)
    return [n for n in back if n not in under and not is_suppressed(doc.getObject(n))]


def _own_links(obj):
    """What a step picked as it went off: {property: (kind, entries)}."""
    try:
        own = json.loads(getattr(obj, SUPPRESS_LINKS, "") or "{}")
    except ValueError:
        own = {}
    return {p: tuple(value) for p, value in own.items()}


def _keep_own_links(obj, links):
    """The step itself keeps the names of what it picked while it is off (`links`; none: forget
    them); where that was is in its own memory (picks.remember_as). The steps it went off with come
    back one by one: part of the way it stands on a part that was never whole, whose "Edge3" is
    another edge (a round came back on a corner of the plate, not on the boss, 2026-12-23)."""
    text = json.dumps(links) if links else ""
    if text == getattr(obj, SUPPRESS_LINKS, ""):
        return
    fresh = not any(state in obj.State for state in ("Touched", "Invalid", "Error"))
    _add_prop(obj, "App::PropertyString", SUPPRESS_LINKS, "What it picked, while suppressed")  # no-tr
    setattr(obj, SUPPRESS_LINKS, text)
    if fresh:
        obj.purgeTouched()


def suppressed_along(doc):
    """{step that is off only because another one is: {the steps it went off with}}."""
    found = {}
    for obj in doc.Objects:
        if getattr(obj, SUPPRESS_INFO, "") and is_suppressed(obj):
            for name in _suppress_info(obj).get("with", []):
                step = doc.getObject(name)
                if step is not None and is_suppressed(step) and not _suppress_info(step):
                    found.setdefault(name, set()).add(obj.Name)
    return found


def suppress_on_their_own(doc, names):
    """Steps that are off only because one they need is: off on their own from now on (a
    configuration's cell says Suppressed), so that they do not come back with it."""
    names = {n for n in _names(names) if is_suppressed(doc.getObject(n))}
    for root in [obj for obj in doc.Objects if getattr(obj, SUPPRESS_INFO, "")]:
        note = _suppress_info(root)
        mine = names & set(note.get("with", []))
        if not mine or not is_suppressed(root):
            continue
        note["with"] = [n for n in note["with"] if n not in mine]
        _note_suppressed(root, json.dumps(note))
        for name in mine:
            links = {name: note["links"][name]} if name in note.get("links", {}) else {}
            own = _suppress_info(doc.getObject(name)) or {"with": [], "links": links, "pressed": {}}
            _note_suppressed(doc.getObject(name), json.dumps(own))


@_picks_paused
def unsuppress(doc, names, hold=False):
    """Turn suppressed steps back on, with the steps that went off with them. Of those, one that
    needs another step that stays off stays off too, and comes back with that one; with `hold`
    that goes for `names` as well (a configuration: its cells say what each step is by itself)."""
    names = [n for n in _names(names) if doc.getObject(n) is not None]
    names = [n for n in names if is_suppressed(doc.getObject(n))]
    if not names:
        return []
    under = _under(doc, names) if hold else []
    if under:
        return _on_the_whole_part(doc, names, under)
    group, links, pressed = list(names), {}, {}
    for n in names:
        info = _suppress_info(doc.getObject(n))
        pressed.update(info.get("pressed", {}))
        # (one that was off on its own before it went along stays off)
        along = [doc.getObject(m) for m in info.get("with", []) if m not in group]
        group += [o.Name for o in along if o is not None and not _suppress_info(o)]
        for k, props in info.get("links", {}).items():
            links.setdefault(k, {}).update({p: tuple(v) for p, v in props.items()})
    from . import bodies as body_tools
    from . import picks

    used_up = body_tools.follows_steps(doc)
    # (what stays off under a step that only comes back along: that one may have to stay off too)
    others = set(_under(doc, names)) - set(_under(doc, names, alone=True))
    own = {n: _own_links(doc.getObject(n)) for n in group}
    links.update({n: kept for n, kept in own.items() if kept})
    title = ", ".join(_label(doc, n) for n in names[:3])
    _transaction(doc, "Unsuppress %s" % title)  # no-tr
    try:
        # Solids first: a sketch put back on its face before that face exists again
        # made FreeCAD print "subshape not found" (Report view and a pop-up balloon).
        objs = [doc.getObject(n) for n in group]
        with quiet():
            for obj in objs:
                if "Suppressed" in obj.PropertiesList:
                    _set_suppressed(obj, False)
        recompute(doc)
        moved = _put_on(doc, pressed, back=True)
        for _round in range(4):  # (a face named while the step under it still misses its own)
            if not _call_back(doc, links, objs) and not moved:
                break
            moved = False
            recompute(doc)
        with quiet():
            objs = objs + [sketch for obj in objs for sketch in _own_sketches(obj)]
            for obj in objs:
                if "Suppressed" not in obj.PropertiesList:
                    _set_suppressed(obj, False)
        recompute_kept(doc)
        if _call_back(doc, links, objs):
            recompute_kept(doc)
        if any(rolls_back(obj) for obj in objs):
            _follow_root_steps(doc)  # a move of a component counts again
            recompute(doc)
        _copies_follow(doc)
        show_marker_state(doc)  # (a sketch or plane after the marker stays hidden)
        for n in names:
            obj = doc.getObject(n)
            if SUPPRESS_INFO in obj.PropertiesList:
                _note_suppressed(obj, "")
        roots = sorted(others | set(_in_the_way(doc, group, () if hold else names)))
        if roots:
            # (all on, then those off again: so what goes along with them is what always does)
            with inside(doc):
                unsuppress(doc, roots)
                picks.operation_begins(doc)
                suppress(doc, roots)
                if _call_back(doc, links, []):  # (all on, one of them could not be built)
                    recompute_kept(doc)
        for n in group:
            obj = doc.getObject(n)
            if not is_suppressed(obj) and not picks.lost(obj):
                _keep_own_links(obj, None)
        body_tools.follow_used_up(doc, used_up)
    except Exception:
        _refused(doc)
        raise
    end_transaction(doc)
    return [n for n in group if n not in names]


def toggle_suppress(doc, name):
    obj = doc.getObject(name)
    if obj is not None and is_suppressed(obj):
        return unsuppress(doc, name)
    return suppress(doc, name)


# -- delete ------------------------------------------------------------------------------
def _attached_to(obj, gone):
    support = getattr(obj, "AttachmentSupport", None)
    if not support:
        return False
    return any(o.Name in gone for o in _objects_in(support))


@busy.says(tr("Deleting"))
@_picks_paused
def delete(doc, names):
    """Delete steps, one undo step. Later steps keep working where possible: the
    body's history is re-linked around the gap, a sketch that sat on a deleted face
    stays where it was (with a warning), the sketch of a deleted extrude shows again."""
    names = [n for n in names if doc.getObject(n) is not None]
    if not names:
        return False
    # A component step is the component: Delete takes it with everything inside it.
    parts = [n for n in names if is_component(doc.getObject(n))]
    if parts:
        from . import components

        title = "Delete %s" % ", ".join(_label(doc, n) for n in names[:3])  # no-tr
        names = [n for n in names if n not in parts]
        with joined(doc, title):  # (one Delete, one undo step)
            if names:
                delete(doc, names)
            for n in parts:
                obj = doc.getObject(n)
                if obj is not None:
                    components.remove(doc, obj)
        return True
    # A Hardware step is the part it inserted: Delete takes the part's component, its other
    # occurrences, the holes made for it and its joints (Fusion: the component goes with the
    # step that made it). Deleting only the step left an empty component and its
    # occurrences behind (wave 7, the hardware builder's known gap).
    made_parts = [n for n in names if _is_hardware(doc.getObject(n))]
    if made_parts:
        rest = [n for n in names if n not in made_parts]
        with joined(doc, "Delete %s" % ", ".join(_label(doc, n) for n in names[:3])):  # no-tr
            if rest:
                delete(doc, rest)
            return _delete_hardware(doc, made_parts)
    title = ", ".join(_label(doc, n) for n in names[:3])
    # A multi-body extrude's hidden steps in the other bodies go with it.
    names = names + [n for n in followers(doc, names) if n not in names]
    try:  # a pattern's stand-in axes and planes (handover) go with it
        from . import component_pattern

        names = names + [n for n in component_pattern.stand_ins_of(doc, names) if n not in names]
    except Exception as exc:
        App.Console.PrintLog("[Fission 180] timeline delete: stand-ins (%s)\n" % exc)
    gone = set(names)
    tl = timeline(doc, deps=False)
    at_end = tl.at_end
    rolling = [doc.getObject(n) for n in names if rolls_back(doc.getObject(n))]
    _transaction(doc, "Delete %s" % title)  # no-tr
    try:
        step_makers.before_delete(doc, [n for n in reversed(tl.names()) if n in gone])
        if rolling:
            from . import component_move, components as parts_of_design

            for obj in rolling:  # a deleted move of a component: as if never made
                component_move.forget(obj)
                for part in _pattern_parts(doc, obj):  # a pattern's copies go with it
                    parts_of_design.remove(doc, part, _top=False)
                from . import construct_pattern

                if construct_pattern.is_construction_pattern(obj):
                    construct_pattern.drop_copies(obj)
        for obj, _body in steps(doc):
            if obj.Name in gone or not _attached_to(obj, gone):
                continue
            mode = getattr(obj, "MapMode", None)
            if mode and mode != "Deactivated":
                obj.MapMode = "Deactivated"  # keeps its current placement
            _add_prop(obj, "App::PropertyString", WARNING, "Why the timeline shows a warning")  # no-tr
            setattr(
                obj,
                WARNING,
                tr("Lost the face or plane it was on (deleted); it stays where it was."),
            )
        order = [n for n in tl.names() if n in gone]
        order += [n for n in names if n not in order]
        _reroute_combines(doc, gone)
        helpers = _helpers_of(doc, order, gone)
        touched = {b.Name for b in (body_of(doc.getObject(n)) for n in order) if b is not None}
        for n in reversed(order):
            obj = doc.getObject(n)
            if obj is None:
                continue
            _show_profile_again(doc, obj, gone)
            body = body_of(obj)
            if body is not None and obj in body.Group:
                body.removeObject(obj)
            doc.removeObject(n)
        _remove_what_they_made(doc)
        for obj in helpers:  # nothing uses them any more (they were never steps)
            if doc.getObject(obj.Name) is None:
                continue
            body = body_of(obj)
            if body is not None and obj in body.Group:
                body.removeObject(obj)
            doc.removeObject(obj.Name)
        if at_end:
            after = timeline(doc, deps=False)
            _set_marker_note(doc, None)
            _set_tips(doc, core.tips_for_count(after, len(after.items)))
        # Deleting a body's last step makes FreeCAD move its Tip back by itself, so
        # _set_tips() sees nothing to change and the new Tip, hidden until now, stayed
        # hidden: the whole part disappeared. Show each touched body's Tip.
        for name in touched:
            body = doc.getObject(name)
            if body is not None:
                _show_only_tip(body, body.Tip)
        if rolling:
            _follow_root_steps(doc)
        recompute_kept(doc)
        if not at_end:
            show_marker_state(doc)  # (the sketch of a deleted, rolled-back step stays hidden)
        _columns_go(doc)
    except Exception:
        _refused(doc)
        raise
    end_transaction(doc)
    return True


def _remove_what_they_made(doc):
    """The bodies a deleted pattern or mirror of bodies, Split Body or copy made go with it, in the
    same undo step (pattern_ui's and bodies_gui's watches took them away a moment later as a step of
    their own; without a window they stayed: the sawn-off end lay there beside the whole part)."""
    from . import delete as delete_core, pattern

    pattern.remove_orphans(doc)
    try:
        if delete_core.orphans(doc):
            delete_core.remove_orphans(doc)
    except Exception as exc:
        App.Console.PrintLog("[Fission 180] timeline delete: what the steps made (%s)\n" % exc)


def _reroute_combines(doc, gone):
    """A Combine that uses a deleted step of a tool body (or New Body target) uses the body
    as it stands before the Combine without it; only a body with nothing left there is kept
    as its shape (combine.freeze_tools). Done before the steps go: FreeCAD drops the link."""
    from . import combine

    for obj in doc.Objects:
        if obj.Name in gone or not combine.is_combine(obj):
            continue
        try:
            combine.freeze_tools(obj, gone)
        except Exception as exc:
            App.Console.PrintLog("[Fission 180] timeline delete: %s (%s)\n" % (obj.Name, exc))


def _is_hardware(obj):
    try:
        from . import hardware

        return obj is not None and hardware.is_hardware(obj)
    except Exception:
        return False


def _delete_hardware(doc, names):
    """Delete Hardware steps with all they made, as one undo step."""
    from . import hardware

    title = ", ".join(_label(doc, n) for n in names[:3])
    _transaction(doc, "Delete %s" % title)  # no-tr
    try:
        for n in names:
            feature = doc.getObject(n)
            if feature is not None:
                hardware.remove(feature, own_step=False)
        _follow_root_steps(doc)
        recompute(doc)
        _columns_go(doc)
    except Exception:
        _refused(doc)
        raise
    end_transaction(doc)
    return True


def _columns_go(doc):
    """What was deleted leaves the configuration table in the same undo step."""
    from . import configurations

    configurations.forget_deleted(doc)


@busy.says(tr("Deleting"))
def delete_bodies(doc, names, transaction=True):
    """Delete bodies with everything in them (Fusion: Delete on a body). Sketches of
    other bodies that sat on their faces stay where they were, with a warning.
    ``transaction=False``: inside the caller's own undo step (deleting a component)."""
    targets = [doc.getObject(n) for n in names]
    targets = [b for b in targets if b is not None and b.TypeId == "PartDesign::Body"]
    if not targets:
        return False
    if transaction:
        from . import pattern

        makers, rest = pattern.makers_of(targets)
        if makers:  # (a pattern's copy: the pattern goes, with every copy)
            labels, left = [m.Label for m in makers], [b.Name for b in rest]
            with joined(doc, "Delete %s" % ", ".join(b.Label for b in targets[:3])):  # no-tr
                delete(doc, [m.Name for m in makers])
                delete_bodies(doc, left)
            pattern.say_deleted(labels)
            return True
    gone = set()
    for body in targets:
        gone.add(body.Name)
        gone.update(o.Name for o in body.Group)
    # Steps an extrude in a deleted body drove in other bodies go with it.
    stray = [n for n in followers(doc, gone) if n not in gone]
    if transaction:
        _transaction(doc, "Delete %s" % ", ".join(b.Label for b in targets[:3]))  # no-tr
    try:
        # (while the bodies are whole and in their places: once a tool body's last step was out of it, the window's
        # watch kept that step alone, where it stands without its body, and without a window nothing was kept)
        _reroute_combines(doc, gone)
        for name in stray:
            obj = doc.getObject(name)
            body = body_of(obj) if obj is not None else None
            if body is not None and obj in body.Group:
                body.removeObject(obj)
            if obj is not None:
                doc.removeObject(name)
            if body is not None:
                _show_only_tip(body, body.Tip)
        for obj, _body in steps(doc):
            if obj.Name in gone or not _attached_to(obj, gone):
                continue
            if getattr(obj, "MapMode", None) not in (None, "Deactivated"):
                obj.MapMode = "Deactivated"
            _add_prop(obj, "App::PropertyString", WARNING, "Why the timeline shows a warning")  # no-tr
            setattr(
                obj, WARNING, tr("Lost the face or plane it was on (deleted); it stays where it was.")
            )
        for body in targets:
            for obj in reversed(list(body.Group)):
                if doc.getObject(obj.Name) is not None:
                    body.removeObject(obj)
                    doc.removeObject(obj.Name)
            doc.removeObject(body.Name)
        if transaction:
            from . import components

            components.keep_root_origin(doc)  # (the root's last body was deleted)
            recompute(doc)
            _columns_go(doc)
    except Exception:
        if transaction:
            _refused(doc)
        raise
    if transaction:
        end_transaction(doc)
    return True


def profile_sketch(obj):
    """The sketch a feature was made from (Edit Profile Sketch), or None."""
    for prop in ("Profile", "Sketch"):
        value = getattr(obj, prop, None) if prop in obj.PropertiesList else None
        for o in _objects_in(value):
            if o.TypeId == "Sketcher::SketchObject":
                return o
            if getattr(o, ROLE, "") == "SketchProfile":  # its area of a sketch with more in it
                from . import sketch_profile_keep

                return sketch_profile_keep.sketch_of(o)
    return None


# Helpers that read their step instead of being read by it (a mesh Separate's bodies): they
# go when their step goes.
# (SketchCurves: a sketch's Projected Curves and 3D curves, sketch_companions.py)
GOES_WITH_STEP = ("MeshPiece", "MeshInstanceCopy", "SketchCurves")


def _helpers_of(doc, names, gone):
    """Helpers made for the steps ``names`` that nothing else uses."""
    found = []
    for n in names:
        obj = doc.getObject(n)
        if obj is None:
            continue
        for o in obj.InList:
            if getattr(o, ROLE, "") in GOES_WITH_STEP and o.Name not in gone and o not in found:
                found.append(o)
        for o in obj.OutList:
            if not is_helper(o) or o.Name in gone or o in found:
                continue
            if is_follower(o):
                continue  # the step it builds on in another body: it goes with its own lead
            users = [u for u in o.InList if u.TypeId not in NOT_STEPS and u.Name not in gone]
            if not users:
                found.append(o)
    return found


def used_sketches(obj):
    """The sketches a step was made from: its profile sketch and the ones its own helpers
    read (a pipe's path, a sweep's path and rails, a loft's sections). Fusion hides them
    while a step uses them and shows them again when the step is deleted."""
    if obj.TypeId == "Sketcher::SketchObject":
        return []
    found = []
    sketch = profile_sketch(obj)
    if sketch is not None:
        found.append(sketch)
    for o in obj.OutList:
        for s in o.OutList if is_helper(o) else [o]:
            if s.TypeId == "Sketcher::SketchObject" and not is_helper(s) and s not in found:
                found.append(s)
    return found


def _show_profile_again(doc, obj, gone):
    if not App.GuiUp:
        return
    for sketch in used_sketches(obj):
        if sketch.Name in gone or sketch.ViewObject is None:
            continue
        others = [
            o
            for o, _b in steps(doc)
            if o.Name not in gone and o is not obj and sketch in used_sketches(o)
        ]
        if not others:
            sketch.ViewObject.Visibility = True


# -- reorder -----------------------------------------------------------------------------
def plan(doc, name, slot):
    return core.plan_move(timeline(doc), name, slot)


@busy.says(tr("Moving a step in the timeline"))
@_picks_paused
def move(doc, name, slot):
    """Move a step to ``slot`` of the timeline. Raises TimelineError with the reason
    (like Fusion's red marker) when the move is impossible or would break a step. A
    multi-body extrude moves with its hidden follower steps: each goes to the matching
    place in its own body (right after the last step of that body older than the
    extrude's new place); a move that would put the extrude before a body it cuts even
    exists is refused."""
    tl = timeline(doc)
    p = core.plan_move(tl, name, slot)
    if not p.ok:
        if p.reason:
            raise TimelineError(p.reason)
        return False
    places = _follower_places(doc, p.order)
    for follower, place in places.items():
        if place is None:
            lead, own = getattr(follower, "Source", None), body_of(follower)
            item = tl.find(lead.Name) if lead is not None else None
            raise TimelineError(
                tr(
                    "{step} changes {body}, and {body} does not exist yet at that place in the timeline.",
                    step=item.display if item is not None else lead.Label,
                    body=own.Label,
                )
            )
    geometry = _rebase_geometry(doc, tl, p, bodies_of(places))
    broken_before = _errors(doc)
    moving = tl.find(name)
    _transaction(doc, "Move %s" % moving.display)  # no-tr
    try:
        step_makers.before_move(doc, p.order, [i.name for i in tl.items])
        if moving.body is not None:
            body = doc.getObject(moving.body)
            new = list(p.body_orders.get(moving.body, ()))
            if [o.Name for o in body.Group if o.Name in new] != new:
                obj = doc.getObject(name)
                at = new.index(name)
                prev = doc.getObject(new[at - 1]) if at > 0 else None
                body.removeObject(obj)
                body.insertObject(obj, prev, True)
        for n, key in p.keys.items():
            obj = doc.getObject(n)
            _add_prop(obj, "App::PropertyFloat", RANK, "Place in the design timeline")  # no-tr
            setattr(obj, RANK, float(key))
        _place_followers(doc, places)
        names = {i.group: i.group_name for i in tl.items if i.group}
        for n, gid in core.groups_after_move(tl, p).items():
            _set_group(doc.getObject(n), gid, names.get(gid, ""))
        after = timeline(doc, deps=False)
        if p.marker_at_end:
            _set_marker_note(doc, None)
            tips = core.tips_for_count(after, len(after.items))
        else:
            tips = core.tips_for_count(after, p.marker_count)
        _set_tips(doc, tips)
        _free_threads(doc, geometry)
        recompute(doc)
        _rebase(doc, p.order, geometry, tl)
        recompute_kept(doc)
        _rescue_blends(doc, _errors(doc) - broken_before)
        newly = _errors(doc) - broken_before
        if newly:
            name = sorted(newly)[0]
            item = timeline(doc, deps=False).find(name)
            what = item.display if item is not None else name
            raise TimelineError(_fails_there(doc, name, what))
        # (wave 7, the book replay: the Metric Bolt's Thread dragged before its Chamfer) the
        # recompute showed the moved step again: the view drew the thread without the
        # chamfer and the browser's eye said the body was hidden. Its Tip is what shows.
        for body_name in tips:
            body = doc.getObject(body_name)
            if body is not None and getattr(body, "Tip", None) is not None:
                _show_only_tip(body, body.Tip)
    except Exception:
        _refused(doc)
        raise
    end_transaction(doc)
    return True


def _is_thread(obj):
    return getattr(obj, "Fission180Type", "") == "Thread"


def _free_threads(doc, geometry):
    """A Thread whose step before changes with the move lets go of its faces: they are
    faces of the old step before it, which may now come after it (FreeCAD: "The graph must
    be a DAG", and nothing recomputes). The thread finds the same cylinders again on its new
    step before by where they are (thread.ThreadFeature.execute), as Fusion keeps a thread
    on its cylinder when it is dragged before the chamfer of its end (the book's Geocache
    screw: "drag the Thread before the Chamfer so the thread runs into the chamfer")."""
    for name in list(geometry):
        obj = doc.getObject(name)
        if obj is None or not _is_thread(obj):
            continue
        del geometry[name]
        try:
            obj.Faces = None
        except Exception:
            pass


def _rescue_blends(doc, names):
    """A FreeCAD Fillet / Chamfer that fails at its new place although Fission 180's own
    step builds the same blend there by another route (a chamfer that now comes after a
    modeled thread: fillet_robust) becomes that step. True when one changed."""
    from . import fillet_sets

    changed = False
    for name in sorted(names):
        obj = doc.getObject(name)
        if obj is None:
            continue
        try:
            if fillet_sets.rescue(obj) is not None:
                changed = True
        except Exception:
            continue
    if changed:
        recompute(doc)
    return changed


def _fails_there(doc, name, what):
    """Why a moved timeline cannot be built: the step's own reason when it has one."""
    obj = doc.getObject(name)
    reason = ""
    try:
        reason = _plain(failed_steps.why(obj)) if obj is not None else ""
    except Exception:
        reason = ""
    if reason and reason.lower() not in ("valid", "touched", "invalid", "error"):
        return tr("{step} would fail there: {reason}", step=what, reason=reason)
    return tr("{step} would fail there.", step=what)


def plan_group(doc, gid, slot):
    return core.plan_group_move(timeline(doc), gid, slot)


@busy.says(tr("Moving a group in the timeline"))
@_picks_paused
def move_group(doc, gid, slot):
    """Move a whole timeline group to ``slot`` (Fusion drags a collapsed group as one item):
    its steps keep their order and their group, each goes to its place in its own body.
    Same rules and refusals as move() (TimelineError with the reason), one undo step."""
    tl = timeline(doc)
    p = core.plan_group_move(tl, gid, slot)
    if not p.ok:
        if p.reason:
            raise TimelineError(p.reason)
        return False
    moved = [i.name for i in core.group_members(tl, gid)]
    places = _follower_places(doc, p.order)
    for follower, place in places.items():
        if place is None:
            lead, own = getattr(follower, "Source", None), body_of(follower)
            item = tl.find(lead.Name) if lead is not None else None
            raise TimelineError(
                tr(
                    "{step} changes {body}, and {body} does not exist yet at that place in the timeline.",
                    step=item.display if item is not None else lead.Label,
                    body=own.Label,
                )
            )
    geometry = _rebase_geometry(doc, tl, p, bodies_of(places))
    broken_before = _errors(doc)
    first = tl.find(moved[0])
    _transaction(doc, "Move %s" % (first.group_name or "Group"))  # no-tr
    try:
        step_makers.before_move(doc, p.order, [i.name for i in tl.items])
        for body_name, new in p.body_orders.items():
            body = doc.getObject(body_name)
            if body is None:
                continue
            new = list(new)
            if [o.Name for o in body.Group if o.Name in new] == new:
                continue
            # The group's steps of this body, in their new order, each right after the
            # step before it in the body's new order (the others keep their order).
            for at, n in enumerate(new):
                if n not in moved:
                    continue
                obj = doc.getObject(n)
                prev = doc.getObject(new[at - 1]) if at > 0 else None
                body.removeObject(obj)
                body.insertObject(obj, prev, True)
        for n, key in p.keys.items():
            obj = doc.getObject(n)
            _add_prop(obj, "App::PropertyFloat", RANK, "Place in the design timeline")  # no-tr
            setattr(obj, RANK, float(key))
        _place_followers(doc, places)
        after = timeline(doc, deps=False)
        if p.marker_at_end:
            _set_marker_note(doc, None)
            tips = core.tips_for_count(after, len(after.items))
        else:
            tips = core.tips_for_count(after, p.marker_count)
        _set_tips(doc, tips)
        _free_threads(doc, geometry)
        recompute(doc)
        _rebase(doc, p.order, geometry, tl)
        recompute_kept(doc)
        _rescue_blends(doc, _errors(doc) - broken_before)
        newly = _errors(doc) - broken_before
        if newly:
            name = sorted(newly)[0]
            item = timeline(doc, deps=False).find(name)
            what = item.display if item is not None else name
            raise TimelineError(_fails_there(doc, name, what))
    except Exception:
        _refused(doc)
        raise
    end_transaction(doc)
    return True


def _is_merge(obj):
    """A follower that sits right after its extrude in the extrude's own body (a Join's merge,
    a New Body extrude's pieces step): it moves with the extrude."""
    try:
        from . import extrude_bodies

        return extrude_bodies.sits_after_lead(obj)
    except Exception:
        return False


def _follower_places(doc, order):
    """{follower step: the step of its body it must come right after} for the timeline in
    the order ``order`` (step names): the last step of that body older than its extrude.
    None when the body has no solid step there yet (the extrude would come before the
    body: refused). A Join's merge is not here: it sits right after its extrude."""
    from . import extrude_bodies

    times = {n: i for i, n in enumerate(order)}
    followers = []
    for obj in doc.Objects:
        if not is_follower(obj) or _is_merge(obj):
            continue
        lead = getattr(obj, "Source", None)
        if lead is None or lead.Name not in times or body_of(obj) is None:
            continue
        followers.append(obj)
        times[obj.Name] = times[lead.Name]  # a follower is at its extrude's time
    found = {}
    for obj in followers:
        lead, own = obj.Source, body_of(obj)
        found[obj] = extrude_bodies.place_in(own, lead, times, at_marker=False, skip=(obj,))
    return found


def bodies_of(places):
    """The bodies whose steps a follower move can re-link (names)."""
    names = set()
    for follower in places:
        body = body_of(follower)
        if body is not None:
            names.add(body.Name)
    return names


def _previous_solid(body, obj):
    """The solid step right before ``obj`` in ``body``'s history, or None."""
    previous = None
    for o in body.Group:
        if o is obj:
            return previous
        if _is_solid_step(o):
            previous = o
    return None


def _place_followers(doc, places):
    """Put each follower (and each Join's merge) at its place in its body's history after
    a move; PartDesign re-links the bodies' histories around them."""
    for follower, place in places.items():
        body = body_of(follower)
        if body is None or place is None or _previous_solid(body, follower) is place:
            continue
        body.removeObject(follower)
        body.insertObject(follower, place, True)
    for obj in doc.Objects:
        if not is_follower(obj) or not _is_merge(obj):
            continue
        lead, body = getattr(obj, "Source", None), body_of(obj)
        if lead is None or body is None or body_of(lead) is not body:
            continue
        if _previous_solid(body, obj) is not lead:
            body.removeObject(obj)
            body.insertObject(obj, lead, True)


# fillet/chamfer/draft/shell edges; Press Pull faces; the edges a Lip, Hem or Corner Round
# picked on its base (journey_plastic: deleting the Snap Fit before a Lip deleted the step
# its edges were on, and the Lip failed)
REBASE_PROPS = ("Base", "Faces", "Edges")
# ... and, when a step is dragged in the timeline, the picks of Fission 180's own fillet /
# chamfer step (fillet_sets: every set's edges and faces, and a rule fillet's second box)
MOVE_PROPS = REBASE_PROPS + ("Picks", "Picks2")


def _rebase_geometry(doc, tl, p, follower_bodies=()):
    """For each solid step whose previous step changes with the move: the edges/faces
    it picked on that previous step, as shapes, to find them again afterwards. In a body
    where a follower step moves, every solid step is looked at (its base can change)."""
    found = {}
    names = list(core.rebased(tl, p))
    for item in tl.items:
        if item.solid and item.body in follower_bodies and item.name not in names:
            names.append(item.name)
    for name in names:
        obj = doc.getObject(name)
        base = getattr(obj, "BaseFeature", None) if obj is not None else None
        if base is None:
            continue
        for prop in _ref_props(obj):
            ref = _own_ref(obj, prop)
            if ref is None or ref[0] is not base:
                continue
            subs = [s for s in ref[1] if not s.startswith("?")]
            elements = []
            for sub in subs:
                try:
                    elements.append(base.Shape.getElement(sub).copy())
                except Exception:
                    pass
            if elements:
                found.setdefault(name, []).append((prop, elements, _thread_slack(base)))
    return found


def _thread_slack(step):
    """How far a modeled Thread step moved the surface of its cylinders (thread.slack), 0
    for any other step: an edge picked on the threaded part is found again on the part
    without the thread (and the other way round) within this distance."""
    if step is None or not _is_thread(step) or not getattr(step, "Modeled", False):
        return 0.0
    try:
        from . import thread

        return float(thread.slack(step))
    except Exception:
        return 0.0


def _rebase(doc, order, geometry, tl):
    """After a move: point each rebased step at the same edges/faces on its new
    previous step (FreeCAD keeps the old names, which may mean other edges)."""
    from . import picks

    for name in order:
        if name not in geometry:
            continue
        obj = doc.getObject(name)
        base = getattr(obj, "BaseFeature", None)
        title = tl.find(name).display if tl.find(name) else name
        if base is None or base.Shape.isNull():
            raise TimelineError(tr("{step} needs a solid before it.", step=title))
        for prop, elements, slack in geometry[name]:
            names = _names_on(base, elements, slack, one_each=_one_each(obj, prop))
            if names is None and prop not in MOVE_PROPS and not _is_sheet_step(obj):
                if step_makers.stands(obj, prop, base):
                    continue  # (the face an Extrude goes up to, on a step still before it)
            if names is None and picks.put_back(doc):
                # (a sketch before it stood on another face since the move: the pins drawn on it lay
                # on their side, and the bevel on their rims was refused, 2026-12-23)
                recompute(doc)
                names = _names_on(base, elements, slack, one_each=_one_each(obj, prop))
            if names is None:
                raise TimelineError(tr("{step} uses geometry made by a step it would move before.", step=title))
            # Always set it again: the same "Edge2" may hide a stale internal name.
            _set_ref(obj, prop, base, names)
            picks.placed(obj, prop)
        recompute(doc)


def _one_each(obj, prop):
    """One name for each pick: Fission 180's fillet step (its sets count them), and the single
    picks of a sheet metal step (a stationary face, a dominant edge)."""
    if prop in ("Picks", "Picks2"):
        return True
    return prop not in REBASE_PROPS and not _is_list(obj, prop)


def _names_on(base, elements, slack=0.0, one_each=False):
    """The names on step `base` of the edges / faces `elements` (shapes from another step):
    the one at the same place and of the same size; else the pieces of it that are left (an
    edge another step trimmed; the end edge of a shaft a modeled thread now cuts through,
    which the thread also moved to its own diameter: thread.slack of the new step before,
    or `slack`, that of the old one). None when one is not there at all. `one_each`: one
    name for each element, in their order (the picks of Fission 180's fillet step are
    counted per set); else every piece found, each once."""
    from . import blend

    shape = base.Shape
    slack = max(float(slack), _thread_slack(base))
    twins = _Twins(shape)
    names = []
    for element in elements:
        twin = twins.name(element) or _corner_name(shape, element)
        found = [twin] if twin else blend.find_same(shape, element)
        if not found and slack > 0.0:
            found = blend.find_same(shape, element, slack + 1e-4)
        if not found:
            return None
        if one_each:
            names.append(found[0])
        else:
            names.extend(n for n in found if n not in names)
    return names


def _corner_name(shape, element, tol=1e-6):
    """Name of the corner of ``shape`` where the corner ``element`` is (a Rip's points)."""
    if element.ShapeType != "Vertex":
        return None
    for i, corner in enumerate(shape.Vertexes, start=1):
        if (corner.Point - element.Point).Length <= tol:
            return "Vertex%d" % i
    return None


def _twin_name(shape, element, tol=1e-6):
    """Name ("Edge7") of the edge/face of ``shape`` at the same place as ``element``."""
    return _Twins(shape, tol).name(element)


class _Twins:
    """_twin_name for many elements of one shape: its edge / face list read once and each
    candidate's box the first time it is needed, kept for the next elements (both were read
    again for every element: 0.55-0.73 s for 20 edges of a plate of 1,092 edges, 0.05 s
    now). The same tests in the same order: the same first match."""

    def __init__(self, shape, tol=1e-6):
        self.shape = shape
        self.tol = tol
        self._kinds = {}  # "Edge" / "Face" -> (candidates, their boxes or None)

    def name(self, element):
        if element.ShapeType == "Edge":
            prefix = "Edge"
        elif element.ShapeType == "Face":
            prefix = "Face"
        else:
            return None
        kept = self._kinds.get(prefix)
        if kept is None:
            candidates = self.shape.Edges if prefix == "Edge" else self.shape.Faces
            kept = self._kinds[prefix] = (candidates, [None] * len(candidates))
        candidates, boxes = kept
        box = element.BoundBox
        for i, c in enumerate(candidates):
            if boxes[i] is None:
                boxes[i] = c.BoundBox
            if not _same_place(c, element, box, prefix, self.tol, boxes[i]):
                continue
            return "%s%d" % (prefix, i + 1)
        return None


def _same_place(c, element, box, prefix, tol, b=None):
    b = c.BoundBox if b is None else b
    if (
        abs(b.XMin - box.XMin) > tol
        or abs(b.XMax - box.XMax) > tol
        or abs(b.YMin - box.YMin) > tol
        or abs(b.YMax - box.YMax) > tol
        or abs(b.ZMin - box.ZMin) > tol
        or abs(b.ZMax - box.ZMax) > tol
    ):
        return False
    if prefix == "Edge":
        return abs(c.Length - element.Length) <= tol * 10
    return abs(c.Area - element.Area) <= tol * 100


# -- keeping edge/face references when a step's base changes ------------------------------
# {document name: {(step name, property): ((base name, subs, base shape hash), [elements])}}:
# the edges/faces each fillet, chamfer, shell, draft or Press Pull was last computed on,
# as shapes. When its base step changes (a step added at the rolled-back marker, the step
# before it deleted), FreeCAD keeps the old names on the new base: other edges, or none
# ("Invalid edge link"). Fusion keeps the same edges; so does repair_references().
_REFS = {}
_TRIED = {}  # {document name: {(step name, property): the last repair tried}}
# Names of the designs a step is being moved, deleted or suppressed in: the recomputes on the
# way compute steps on faces nobody picked (while a step moves, a Shell keeps "Face4", another
# face of its new base, until _rebase finds the right one). Remembered, that face was "the same
# face as before" for the next Undo or refused move: the box opened at the bottom (2026-12-21).
_REFS_HELD = []


def forget(doc_name):
    """A closed document: its remembered references must not apply to the next
    document opened under the same name."""
    _RECORDED.forget(doc_name)
    _REFS.pop(doc_name, None)
    _FRAMES.pop(doc_name, None)
    _PASSED.pop(doc_name, None)
    _SETTLED.pop(doc_name, None)
    failed_steps.forget(doc_name)
    step_makers.forget(doc_name)
    _TRIED.pop(doc_name, None)


def remember_references(doc):
    """Record the edges/faces of every working step that picks them on its base, and how the
    sketches lie on their faces (not in the middle of a timeline operation, _REFS_HELD)."""
    if doc.Name in _REFS_HELD:
        return
    _remember_frames(doc)
    memo = _REFS.setdefault(doc.Name, {})
    alive = set()
    recorded = _RECORDED.values(doc)
    for body in bodies(doc):
        for obj in body.Group:
            if obj.Name in recorded:  # (nothing about it, or before it, changed since)
                if recorded[obj.Name]:
                    alive.add(obj.Name)
                continue
            if not _is_solid_step(obj):
                recorded[obj.Name] = False
                continue
            alive.add(obj.Name)
            base = getattr(obj, "BaseFeature", None)
            if base is None or is_suppressed(obj):
                continue
            state = list(getattr(obj, "State", []))
            if "Invalid" in state or "Error" in state or "Touched" in state:
                continue
            recorded[obj.Name] = True
            for prop in _ref_props(obj):
                linked, subs = _own_ref(obj, prop) or (None, [])
                if linked is None and prop not in REBASE_PROPS:
                    memo.pop((obj.Name, prop), None)  # (To Object switched to Distance)
                if linked is not base or not subs or any(s.startswith("?") for s in subs):
                    continue
                try:
                    shape = base.Shape
                    if shape.isNull():
                        continue
                    key = (base.Name, tuple(subs), shape_id.of(shape))
                except Exception:
                    continue
                old = memo.get((obj.Name, prop))
                if old is not None and old[0] == key:
                    continue
                try:
                    elements = [shape.getElement(s).copy() for s in subs]
                except Exception:
                    continue
                memo[(obj.Name, prop)] = (key, elements)
    for item in [i for i in memo if i[0] not in alive]:
        del memo[item]


_RECORDED = change_log.Kept()  # {step or helper: True, or False for one that is no step of a body}


def references_pending(doc):
    """True when a remembered step now sits on another base (repaired after the
    recompute; the failure FreeCAD reports meanwhile is not the user's)."""
    for (name, _prop), (key, _elements) in _REFS.get(doc.Name, {}).items():
        obj = doc.getObject(name)
        base = getattr(obj, "BaseFeature", None) if obj is not None else None
        if base is not None and base.Name != key[0]:
            return True
    return False


def repair_references(doc, only=None):
    """Point steps whose base changed (or whose references FreeCAD lost) at the same
    edges/faces as before, found by geometry on their new base. True if any changed. `only`: names
    of the steps to look at."""
    from . import picks

    changed = False
    memo = _REFS.get(doc.Name, {})
    for (name, prop), (key, elements) in list(memo.items()):
        obj = doc.getObject(name) if only is None or name in only else None
        if obj is None or is_suppressed(obj):
            continue
        base = getattr(obj, "BaseFeature", None)
        if base is None or prop not in obj.PropertiesList:
            continue
        ref = _own_ref(obj, prop)
        if ref is None and not getattr(obj, prop, None):
            if (prop not in REBASE_PROPS or _is_sheet_step(obj)) and base.Name == key[0]:
                continue  # (emptied by the person: a Rip between points, not along an edge)
            # the step its edges/faces were on was deleted and FreeCAD emptied the link
            # (a Lip's Edges on a deleted Snap Fit's groove step): found again on its base
            ref = (None, [])
        if ref is None:
            continue
        linked, subs = ref
        if linked is not None and linked is not base and linked.Name != key[0]:
            continue  # put on something else since, a plane or another step's face (its dialog): that counts
        state = list(getattr(obj, "State", []))
        lost = any(s.startswith("?") for s in subs)
        broken = "Invalid" in state or "Error" in state
        moved = base.Name != key[0] or linked is not base
        if not moved and [s.lstrip("?") for s in subs] != list(key[1]):
            continue  # other edges/faces were picked since (a dialog): those count
        try:
            shape = base.Shape
            if shape.isNull():
                continue
            base_changed = moved or shape_id.of(shape) != key[2]
            if not (lost or moved or (broken and base_changed)):
                continue  # nothing changed under it (a too-big radius is not ours to fix)
            # The same edges/faces still there, by place and size? (When an edit
            # really changed them, none is found and FreeCAD's naming decides.)
            twins = _Twins(shape)
            names = [twins.name(e) or _corner_name(shape, e) for e in elements]
            if None in names and moved:
                names = picks.found_on(obj, prop, base) or names
            if None in names and (_is_sheet_step(obj) or (moved and prop not in REBASE_PROPS)):
                # (the step deleted or suppressed had trimmed the edge: the whole edge again)
                names = _names_on(base, elements, one_each=_one_each(obj, prop)) or [None]
        except Exception:
            continue
        if None in names or (linked is base and list(names) == list(subs) and not broken):
            continue
        # Setting the same names again refreshes FreeCAD's internal element names (a
        # stale one can fail although the short name is right), but once is enough: a
        # step that still fails then fails for another reason (a radius too big...).
        attempt = (base.Name, shape_id.of(shape), tuple(names))
        tried = _TRIED.setdefault(doc.Name, {})
        if linked is base and list(names) == list(subs) and tried.get((name, prop)) == attempt:
            continue
        tried[(name, prop)] = attempt
        try:
            _set_ref(obj, prop, base, names)
            changed = True
        except Exception:
            continue
    return changed


# -- groups ------------------------------------------------------------------------------
def _set_group(obj, gid, name):
    if obj is None:
        return
    if not gid and GROUP not in obj.PropertiesList:
        return
    with _untouched(obj):
        _add_prop(obj, "App::PropertyString", GROUP, "Timeline group")  # no-tr
        _add_prop(obj, "App::PropertyString", GROUP_NAME, "Timeline group name")  # no-tr
        setattr(obj, GROUP, gid)
        setattr(obj, GROUP_NAME, name if gid else "")


class _untouched:
    """A timeline note on a step (its group) changes nothing of its shape: the step stays
    as it was for the next recompute. (Wave 7, the book replay: after Create Group of the
    Geocache's whole timeline the next recompute, a Section Analysis', built every step
    again, the 25-copy knurl too: 35 s. Adding the properties touched the steps, their
    Output flag notwithstanding.)"""

    def __init__(self, obj):
        self.obj = obj
        self.was = True

    def __enter__(self):
        try:
            self.was = "Touched" in list(self.obj.State)
        except Exception:
            self.was = True
        return self

    def __exit__(self, *_exc):
        try:
            if not self.was and "Touched" in list(self.obj.State):
                self.obj.purgeTouched()
        except Exception:
            pass
        return False


def group(doc, names, title=None):
    """Fusion's Create Group: neighbouring steps under one folder in the timeline.
    Returns the group id."""
    tl = timeline(doc, deps=False)
    ok, reason = core.can_group(tl, names)
    if not ok:
        raise TimelineError(reason)
    gid = core.new_group_id(tl)
    title = title or core.new_group_name(tl)
    _transaction(doc, "Create Group")  # no-tr
    try:
        for n in names:
            _set_group(doc.getObject(n), gid, title)
    except Exception:
        end_transaction(doc, abort=True)
        raise
    end_transaction(doc)
    return gid


def group_members(doc, gid):
    return [i.name for i in timeline(doc, deps=False).items if i.group == gid]


def ungroup(doc, gid):
    members = group_members(doc, gid)
    if not members:
        return False
    _transaction(doc, "Ungroup")
    try:
        for n in members:
            _set_group(doc.getObject(n), "", "")
    except Exception:
        end_transaction(doc, abort=True)
        raise
    end_transaction(doc)
    return True


def rename_group(doc, gid, text):
    text = (text or "").strip()
    members = group_members(doc, gid)
    if not members or not text:
        return False
    _transaction(doc, "Rename Group")  # no-tr
    try:
        for n in members:
            obj = doc.getObject(n)
            with _untouched(obj):
                setattr(obj, GROUP_NAME, text)
    except Exception:
        end_transaction(doc, abort=True)
        raise
    end_transaction(doc)
    return True


@busy.says(tr("Suppressing or unsuppressing steps"))
def suppress_many(doc, names, on):
    """Suppress/unsuppress several steps (a group) as one undo step."""
    names = [n for n in names if doc.getObject(n) is not None]
    if on:
        return suppress(doc, [n for n in names if can_suppress(doc.getObject(n))])
    return unsuppress(doc, names)


# -- rename ------------------------------------------------------------------------------
# A mesh body's steps all carry the body's name as Label (the browser shows it); the step's
# own name in the timeline is kept here (empty: Fusion's "Repair 2").
STEP_LABEL = "Fission180StepLabel"  # no-tr


_NO_LABEL = object()


def _step_label(obj):
    # (getattr, not PropertiesList: a list of every property name for each step of every
    # timeline read; a missing property raises AttributeError, so the default is the same test)
    label = getattr(obj, STEP_LABEL, _NO_LABEL)
    if label is not _NO_LABEL:
        return label or obj.Name
    return obj.Label


def rename(doc, name, text):
    obj = doc.getObject(name)
    text = (text or "").strip()
    if obj is None or not text or text == _step_label(obj):
        return False
    _transaction(doc, "Rename %s" % _step_label(obj))  # no-tr
    try:
        if STEP_LABEL in obj.PropertiesList:
            setattr(obj, STEP_LABEL, text)
        else:
            obj.Label = text
    except Exception:
        end_transaction(doc, abort=True)
        raise
    end_transaction(doc)
    return True
