# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Move/Copy with Object type Components: the document side, no Qt (the dialog is
component_move_ui.py; the movement maths are move.py's).

Fusion moves the component itself (its occurrence), not its bodies: everything in it moves
together, and the move is not a modelling step. Its Move dialog has "Capture Position"
(components only): ticked, the new position is recorded in the timeline as a Move step that
can be edited, suppressed and rolled back; not ticked, the component just stands somewhere
else ("position pending": joints' Capture Position / Revert can then record or undo it).

On FreeCAD a component is an ``App::Part``: moving it changes its Placement. A captured
move is a ``ComponentMove`` step (``App::FeaturePython`` outside the bodies, Fission180Type
"ComponentMove", called "Move" in the timeline) that keeps:

  Component   the component it moved
  Movement    the movement, in design coordinates (move.transform of the dialog's choices)
  Before      the component's own Placement before it (what rolling back returns to)
  MoveId      steps made by one Move share it (one per component)

The step computes nothing itself; ``apply_history(doc)`` puts each component where its
captured moves put it, counting only the moves before the history marker that are not
suppressed (run when the marker rolls, a move is suppressed / deleted, or edited).
Grounded components are never moved (joints.is_grounded), as in Fusion.
"""

import FreeCAD as App

from . import bodies, components, log, move, stood, warn
from . import components_core as core
from .i18n import tr

FISSION180_TYPE = "ComponentMove"
META = "Fission180Move"
TYPE = "App::FeaturePython"


class ComponentMoveError(ValueError):
    """The move cannot be made as asked (the message says why)."""


# -- reading -----------------------------------------------------------------------------------
def is_step(obj):
    return bodies.kind(obj) == FISSION180_TYPE


def steps(doc):
    from . import change_log

    return sorted((o for o in change_log.typed(doc) if is_step(o)), key=lambda o: o.ID)


def steps_of(move_id, doc):
    if not move_id:
        return []
    return [s for s in steps(doc) if getattr(s, "MoveId", "") == move_id]


def steps_for(component):
    """Captured moves of one component, oldest first."""
    if component is None:
        return []
    return [s for s in steps(component.Document) if _component(s) is component]


def _component(step):
    try:
        part = step.Component
    except Exception:
        return None
    return part if components.alive(part) else None


# -- grounded / pattern copies: what may move -----------------------------------------------------
def refusal(part):
    """Why `part` cannot be moved ('' when it can)."""
    if not components.is_component(part):
        return tr("Pick a component.")
    try:
        from . import joints

        if joints.is_part(part) and joints.is_grounded(part):
            return joints.held_text(part)
    except Exception:
        pass
    try:
        from . import design_insert

        linked = design_insert.linked_around(part)
        if linked is not None and linked is not part:
            return tr(
                "{part} is part of {linked}, which is linked to another design: move {linked} as a whole, or "
                "open that design to move it there.",
                part=part.Label,
                linked=linked.Label,
            )
    except Exception:
        pass
    try:
        from . import instances

        around = instances.instance_around(part)
        if around is not None and not instances.moves_on_its_own(part):
            # (wave 7, components-2) a part inside a pattern's or a Mirror's copy of a
            # subassembly stands where the original's part stands. A part inside a pasted
            # copy moves on its own (0.1.0-beta.4.5.1: Fusion's subassemblies are flexible)
            original = instances.nested_source(part)
            if original is None:
                return tr(
                    "{part} is part of {copy}, which a pattern places: move it in the original (every "
                    "copy follows).",
                    part=part.Label,
                    copy=around.Label,
                )
            return tr(
                "{part} is part of {copy}, which a pattern places: move {original} in the original (every "
                "copy follows).",
                part=part.Label,
                copy=around.Label,
                original=original.Label,
            )
        pattern = instances.pattern_of(part)
        if pattern is not None:
            return (
                tr("{part} is a copy placed by {pattern}: edit the pattern to move it, or move the "
                "original.", part=part.Label, pattern=pattern.Label)
            )
    except Exception:
        pass
    return ""


def frame_object(doc):
    """An object with origin axes at the design's origin (drawn for Rotate's Axis box): a
    root body, else a component that stands at the origin, else any body."""
    for body in components.bodies_in(doc, None):
        try:
            if body.getGlobalPlacement().isIdentity():
                return body
        except Exception:
            continue
    for part in components.list_components(doc):
        try:
            if part.getGlobalPlacement().isIdentity():
                return part
        except Exception:
            continue
    found = bodies.present_bodies(doc)  # (not a body a Combine used up)
    return found[0] if found else None


# -- the movement ----------------------------------------------------------------------------------
def container_placement(part):
    return components._container_placement(components.container_of(part))


def local_movement(part, movement):
    """A design-coordinate movement as a change of the component's own Placement (a nested
    component's Placement is relative to its parent)."""
    outer = container_placement(part)
    return outer.inverse().multiply(movement).multiply(outer)


def moved(part, before, movement):
    """The Placement `part` gets when `movement` (design coordinates) is applied to it while
    it stands at `before` (its own Placement)."""
    return local_movement(part, movement).multiply(App.Placement(before))


def place(part, placement, tol=1e-12):
    if not part.Placement.isSame(placement, tol):
        part.Placement = placement
        return True
    return False


# -- the step ------------------------------------------------------------------------------------
class ComponentMoveFeature:
    """A captured move of a component. Saved as "fission180.component_move.ComponentMoveFeature":
    keep the name and properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Move", doc)

        add("App::PropertyLinkGlobal", "Component", "The component moved")  # no-tr
        add("App::PropertyPlacement", "Movement", "The movement, in design coordinates")  # no-tr
        add("App::PropertyPlacement", "Before", "The component's placement before the move")  # no-tr
        add("App::PropertyString", "MoveId", "Steps made by one Move share this")  # no-tr
        bodies.mark(obj, FISSION180_TYPE)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        # a record: apply_history() places the component. A value that follows a parameter
        # gives the movement again from the dialog's choices (move.follow_formulas); the
        # component is then placed after the recompute (follow_formulas below)
        move.follow_formulas(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _meta(options):
    meta = {"v": 1}
    for key in move.TEXTS:
        meta[key] = options.get(key, move.DEFAULTS.get(key, ""))
    for key in move.NUMBERS:
        meta[key] = float(options.get(key, 0.0) or 0.0)
    for key in move.POINTS:
        value = options.get(key)
        meta[key] = [float(c) for c in value] if value is not None else None
    exprs = move.kept_formulas(options)
    if exprs:
        meta["expressions"] = exprs
    return meta


def record(options, befores, existing=None, move_id=None, name="Move"):
    """Make (or update) the captured Move steps: one per moved component. ``befores``:
    {component name: its own Placement before the move}. ``existing``: the steps of the
    Move being edited. Returns the steps."""
    options = move.with_defaults(options)
    movement = move.transform(options)
    wanted = list(options.get("components") or [])
    if not wanted:
        raise ComponentMoveError(tr("Select the components to move."))
    # (a part of a circuit board stands where the electronics design has it: electronics_board3d takes the move over)
    wanted = [part for part in wanted if not getattr(part, "ElecPart", "")]
    existing = [s for s in (existing or []) if bodies.alive(s)]
    stood.before_moves(wanted[0].Document)
    move_id = move_id or (getattr(existing[0], "MoveId", "") if existing else "") or move.new_id()
    have = {}
    for step in existing:
        part = _component(step)
        if part is None or part not in wanted:
            remove(step)
        else:
            have[part.Name] = step
    meta = _meta(options)
    result = []
    for part in wanted:
        step = have.get(part.Name)
        if step is None:
            step = part.Document.addObject(TYPE, name)
            ComponentMoveFeature(step)
            step.Component = part
            before = befores.get(part.Name, part.Placement)
            step.Before = App.Placement(before)
            _attach_view_provider(step)
            try:
                from . import timeline_ops

                timeline_ops.place_root_step(step)
            except Exception as exc:
                warn("Move step: %s" % exc)
        if not step.Movement.isSame(movement, 1e-12):
            step.Movement = movement
        if step.MoveId != move_id:
            step.MoveId = move_id
        bodies.save_meta(step, META, meta)
        move._bind_formulas(step, options)
        if move.kept_formulas(options):
            from . import pattern

            pattern.install_count_watch()  # (without the GUI nothing else places it after)
        result.append(step)
    return result


def read(step):
    """(dialog options, steps) of a captured Move (all its components)."""
    found = steps_of(getattr(step, "MoveId", ""), step.Document) or [step]
    options = move._options_of(step)  # (a value with a formula: as it gives it now)
    options["components"] = [p for p in (_component(s) for s in found) if p is not None]
    options["capture"] = True
    return options, found


def remove(step):
    if not bodies.alive(step):
        return
    try:
        step.Document.removeObject(step.Name)
    except Exception:
        pass


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .bodies_gui import StepViewProvider

        StepViewProvider(obj.ViewObject)
    except Exception:
        pass


# -- the history marker ----------------------------------------------------------------------------
def apply_history(doc, only=None):
    """Put every component that has captured moves where those moves put it, counting the
    moves before the history marker that are not suppressed (Fusion rolls component
    positions back with the marker). ``only``: component names to do (None: all). Returns
    True when a placement changed."""
    from . import timeline_ops

    all_steps = steps(doc)
    if all_steps or stood.expects(doc):
        stood.follow_moves(doc)
    if not all_steps:
        return False
    try:
        tl = timeline_ops.timeline(doc, deps=False)
        order = {item.name: i for i, item in enumerate(tl.items)}
        state = {item.name: item.state == "done" for item in tl.items}
    except Exception:
        order, state = {}, {}
    by_part = {}
    for step in all_steps:
        part = _component(step)
        if part is None or (only is not None and part.Name not in only):
            continue
        by_part.setdefault(part.Name, (part, []))[1].append(step)
    changed = False
    for part, found in by_part.values():
        found.sort(key=lambda s: order.get(s.Name, s.ID))
        rows = [(s.Name, state.get(s.Name, True), timeline_ops.is_suppressed(s)) for s in found]
        used = set(core.placement_steps_in_effect(rows))
        current = App.Placement(found[0].Before)
        for step in found:
            if step.Name in used:
                current = moved(part, current, step.Movement)
        try:
            with stood.history():
                changed = place(part, current, 1e-9) or changed
        except Exception as exc:
            warn("could not place %s: %s" % (part.Label, exc))
    if changed:
        log("component positions follow the timeline")
    return changed


def follow_formulas(doc):
    """Captured moves with a value that follows a parameter: each component is put where its
    moves take it now (the steps worked their movement out again in the recompute). True
    when a component moved."""
    names = set()
    for step in steps(doc):
        if move.formula_values(step):
            part = _component(step)
            if part is not None:
                names.add(part.Name)
    if not names:
        return False
    return apply_history(doc, only=names)


def forget(step):
    """A captured move is about to be deleted: the component's history goes on as if it had
    never been made (the next move starts where this one started)."""
    if not is_step(step):
        return
    part = _component(step)
    if part is None:
        return
    stood.before_moves(step.Document)
    found = steps_for(part)
    if found and found[0] is step and len(found) > 1:
        found[1].Before = App.Placement(step.Before)
    elif found == [step]:
        with stood.history():
            place(part, App.Placement(step.Before))  # its only captured move: back to before it


def steps_of_component(part):
    """The captured moves that go when a component is deleted."""
    return steps_for(part)
