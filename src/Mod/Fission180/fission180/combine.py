# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Combine (Modify > Combine): the document side, no Qt. The dialog (combine_ui.py)
and the golden-model builder both call build().

Options (dict, see DEFAULTS):
  target      the body that is changed (a PartDesign Body)
  tools       the bodies that change it
  operation   join | cut | intersect
  new_body    the result goes into a new body; the target is then used up like the tools
  new_component  Fusion's New Component: the new body goes into a new component (made in
              the active component); implies new_body
  own_frames  the tools as they stand in their own component, laid on the target's component (two
              parts drawn in one coordinate system), not as the assembly has them
  keep_tools  the tool bodies stay in the design (else they are used up: hidden while the
              Combine is part of the design, back when it is deleted, suppressed, undone or
              rolled back)

What is built: a timeline step ("Combine", Fission180Type "Combine") in the target body, or as
the first step of a new body. It is a PartDesign::FeaturePython (CombineFeature below), so it
sits in the body's history like any PartDesign feature: later steps build on it, edits to
earlier steps (in the target or in a tool body) flow through it, and it is edited from the
timeline. It links each tool body's last step before the Combine in the timeline (the body as
it stands at the Combine's place, as in Fusion): steps added to a kept tool body after the
Combine do not change it, a step added or moved before it, or one deleted, does (resolve(),
run before every recompute like a pattern's source). A tool body's shape is kept as it was
(FrozenTools) only when the whole body is deleted; picking that body again replaces it.

FreeCAD's own PartDesign::Boolean was not used: it adopts the tool bodies as its children
(they then move with the target body and drop out of the design's body list).
"""

import FreeCAD as App

from . import bodies, stood
from .piecewise import in_pieces
from .i18n import tr

TYPE = "PartDesign::FeaturePython"
FISSION180_TYPE = "Combine"
OPERATIONS = ("join", "cut", "intersect")
ENUMS = ["Join", "Cut", "Intersect"]
META = "Fission180Combine"

DEFAULTS = {
    "target": None,
    "tools": [],
    "operation": "join",
    "new_body": False,
    "new_component": False,
    "keep_tools": False,
}


class CombineError(ValueError):
    """The combine cannot be built as asked; the message says why and what to do."""


class NeedsPick(CombineError):
    """A selection box still waits for its click (the dialog shows it as a hint)."""


def with_defaults(options):
    merged = dict(DEFAULTS)
    merged.update(options or {})
    merged["tools"] = list(merged.get("tools") or [])
    if merged.get("new_component"):
        merged["new_body"] = True  # the result is a new body inside the new component
    return merged


def is_combine(obj):
    return bodies.kind(obj) == FISSION180_TYPE


# -- the feature ---------------------------------------------------------------------------------
def _nothing_left(target, tools):
    """Which body is cut by which, for a Cut that takes everything (names, "" and [] for bodies that are gone)."""
    if not target:
        return tr(
            "Cut would leave nothing of the target body: it lies wholly inside {tools}. The target is "
            "the body that is cut and kept (the first one picked), the tools are what "
            "is taken out of it: to cut it out of {tool} instead, pick them the other "
            "way round.",
            tools=_and(tools) or tr("the tool bodies"),
            tool=_and(tools) or tr("the tool body"),
        )
    if not tools:
        return tr(
            "Cut would leave nothing of {target}: it lies wholly inside the tool bodies. The target is "
            "the body that is cut and kept (the first one picked), the tools are what "
            "is taken out of it: to cut {target} out of the tool body instead, pick them the other "
            "way round.",
            target=target,
        )
    return tr(
        "Cut would leave nothing of {target}: it lies wholly inside {tools}. The target is "
        "the body that is cut and kept (the first one picked), the tools are what "
        "is taken out of it: to cut {target} out of {tools} instead, pick them the other "
        "way round.",
        target=target,
        tools=_and(tools),
    )


def _and(names):
    """" and ".join(names), for every language."""
    said = names[0] if names else ""
    for name in names[1:]:
        said = tr("{names} and {last}", names=said, last=name)
    return said


class CombineFeature:
    """Saved in files as "fission180.combine.CombineFeature": keep the name and properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Combine", doc)
                return True
            return False

        # no-tr: begin
        if add("App::PropertyEnumeration", "Operation", "Join, Cut or Intersect"):
            obj.Operation = ENUMS
            obj.Operation = "Join"
        # Global links: the tool steps sit in other bodies.
        add("App::PropertyLinkListGlobal", "Tools", "The tool bodies' steps it combines with")
        add("App::PropertyLinkGlobal", "Target", "New Body: the target body's step")
        add("App::PropertyBool", "NewBody", "The result is a new body")
        add("App::PropertyBool", "KeepTools", "The tool bodies stay in the design")
        if add("App::PropertyBool", "Refine", "Merge faces that end up in one plane, like Fusion"):
            # no-tr: end
            obj.Refine = True
        if "FrozenTools" not in obj.PropertiesList:
            # Tool bodies deleted later (Fission 180's Delete): kept as they were, so the Combine
            # still gives the same result (design coordinates).
            obj.addProperty("Part::PropertyPartShape", "FrozenTools", "Combine", "", 4)
        if "FrozenTarget" not in obj.PropertiesList:
            # New Body: the target body deleted later, kept as it was (design coordinates).
            obj.addProperty("Part::PropertyPartShape", "FrozenTarget", "Combine", "", 4)
        if "ToolBodies" not in obj.PropertiesList:
            # The tool bodies' names (no link to the bodies: every later step of a tool body
            # would reach the Combine): resolve() links each one's step before the Combine.
            obj.addProperty("App::PropertyStringList", "ToolBodies", "Combine", "", 4)
            obj.ToolBodies = _body_names(obj)
        if "FrozenBodies" not in obj.PropertiesList:
            # The body each solid of FrozenTools came from, in order ("" when not known).
            obj.addProperty("App::PropertyStringList", "FrozenBodies", "Combine", "", 4)
        bodies.mark(obj, FISSION180_TYPE)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    @stood.step
    def execute(self, obj):
        try:
            self._build(obj)
        except Exception:
            bodies.pass_through(obj)  # shown as the body was before it, the step red
            raise

    def _build(self, obj):
        body = bodies.body_of(obj)
        base_obj = obj.Target if obj.NewBody else obj.BaseFeature
        tools = [t for t in obj.Tools if bodies.alive(t)]
        tools = [t for t in tools if not t.Shape.isNull() and t.Shape.Solids]
        try:
            shape = _worked_out(obj, base_obj, tools)
            if shape is None:
                base, shapes = self._shapes(obj, body, base_obj, tools)
                result = combine_shapes(base, shapes, obj.Operation.lower())
                shape = bodies.as_result(result, refine=bool(obj.Refine))
        except CombineError as exc:
            if obj.Operation.lower() == "cut" and "leave nothing" in str(exc):
                # which body is cut by which (the book parity run got "Cut would leave nothing
                # of the target body" for a bolt and a wall and could not tell why: the bolt,
                # picked first, was the target, and it lies wholly inside the wall)
                target = bodies.body_of(base_obj) if base_obj is not None else None
                names = [b.Label for b in (bodies.body_of(t) for t in tools) if b is not None]
                raise CombineError(_nothing_left(target.Label if target is not None else "", names))
            raise
        obj.Shape = bodies.to_local(shape, body)

    @staticmethod
    def _shapes(obj, body, base_obj, tools):
        """(the target, [the tools]) in design coordinates, those kept of deleted bodies too."""
        frozen_target = getattr(obj, "FrozenTarget", None) if obj.NewBody else None
        if base_obj is not None and not base_obj.Shape.isNull() and base_obj.Shape.Solids:
            base = bodies.global_shape(base_obj)
        elif base_obj is None and frozen_target is not None and not frozen_target.isNull():
            base = bodies.as_result(_as_kept(frozen_target), refine=False)
        else:
            raise CombineError(
                tr("There is no solid in the target body to combine with. Edit the Combine and "
                "pick the target body again.")
            )
        shapes = [bodies.global_shape(t) for t in tools]
        if getattr(obj, "OwnFrames", False):
            from . import components

            for tool, shape in zip(tools, shapes):
                move = components.as_if_together(bodies.body_of(tool), body)
                if not move.isIdentity():
                    shape.transformShape(move.toMatrix(), True)
        frozen = obj.FrozenTools if "FrozenTools" in obj.PropertiesList else None
        if frozen is not None and not frozen.isNull():
            shapes += _as_kept(frozen)
        if not shapes:
            raise CombineError(
                tr("Its tool bodies are gone (deleted?). Edit the Combine and pick the tool bodies.")
            )
        return base, shapes

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _as_kept(shape):
    """The solids of deleted bodies, round the Combine as they stood for it."""
    move = stood.fixed()
    return [s.copy() if move is None else bodies.moved_by(s, move) for s in shape.Solids]


def _to_keep(feature, step):
    """The solids of `step`, which goes, as the Combine takes them (_as_kept)."""
    with stood.of(feature):
        shape, back = bodies.global_shape(step), stood.fixed(back=True)
    return (shape if back is None else bodies.moved_by(shape, back)).Solids


@in_pieces
def combine_shapes(base, tools, operation):
    """The solids of target `base` combined with the `tools` (all in design coordinates)."""
    from . import boolean_guard, shape_checks

    if operation not in OPERATIONS:
        raise CombineError("Unknown operation %r." % (operation,))  # no-tr
    try:
        # checked: a cut never adds material, a join keeps every body... (else tried again,
        # with a fuzzy value and one tool at a time; refused when every way goes wrong)
        result = yield from boolean_guard.run.pieces(base, tools, operation, what="Combine")
    except boolean_guard.BooleanRefused as exc:
        raise CombineError(str(exc))
    except Exception as exc:
        raise CombineError(tr("The bodies cannot be combined: {error}", error=exc))
    solids = bodies.solids_of(result)
    if not solids:
        if operation == "intersect":
            raise CombineError(
                tr("The bodies do not overlap, so Intersect would leave nothing. Pick tool bodies "
                "that overlap the target body.")
            )
        raise CombineError(tr("Cut would leave nothing of the target body."))
    yield
    if not shape_checks.is_valid(result):  # (the guard may just have asked)
        yield
        try:
            result.fix(1e-7, 1e-7, 1e-7)
        except Exception:
            pass
    return solids


# -- worked out before its step is touched: a dialog does it with the window alive -----------------
_AHEAD = []  # [(key, the result or a CombineError)]


def _key(base_step, tool_steps, operation, refine):
    """What the result hangs on: the very shapes (never an equal number: shape_id.py) and where they stand."""
    from . import shape_id

    found = [operation, bool(refine)]
    for step in [base_step] + list(tool_steps):
        found.append((shape_id.of(step.Shape), stood.frame_of(step).toMatrix().A))
    return found


def _kept_shapes(feature):
    """It holds shapes of deleted bodies, or takes its tools as they stand in their own components."""
    return frozen_count(feature) or has_frozen_target(feature) or getattr(feature, "OwnFrames", False)


def _worked_out(feature, base_step, tool_steps):
    """The result when ahead() has worked it out of the same shapes (or raises what it said), else None."""
    if not _AHEAD or base_step is None or _kept_shapes(feature):
        return None
    key = _key(base_step, tool_steps, feature.Operation.lower(), feature.Refine)
    found = next((found for known, found in _AHEAD if known == key), None)
    if isinstance(found, CombineError):
        raise CombineError(str(found))
    return found


def ahead(options, feature=None):
    """What build(options, feature) will come out as: a generator, for a dialog that does a little in each turn before
    it touches the design. The step finds it when it is computed, if its bodies are still the same, then:
    forget_ahead(). Dropped half way it leaves nothing."""
    forget_ahead()
    options = with_defaults(options)
    try:
        check(options)
    except CombineError:
        return  # (build says it)
    old = feature if feature is not None and bodies.alive(feature) else None
    if options.get("own_frames") or options.get("frozen") or (old is not None and _kept_shapes(old)):
        return
    if _structure_ok(old, options):
        base_step = old.Target if old.NewBody else old.BaseFeature
    else:
        base_step = options["target"].Tip
        if old is not None and base_step is old:  # (that one goes)
            base_step = old.BaseFeature
    if base_step is None:
        return
    steps, operation = _tool_steps(options, old), options["operation"]
    refine = old is None or bool(old.Refine)
    with stood.of(old):
        key = _key(base_step, steps, operation, refine)
    shapes = []
    for step in [base_step] + steps:
        with stood.of(old):  # (never across a yield: other code runs there)
            shapes.append(bodies.global_shape(step))
        yield
    try:
        solids = yield from combine_shapes.pieces(shapes[0], shapes[1:], operation)
        yield
        found = bodies.as_result(solids, refine=refine)
    except CombineError as exc:
        found = exc
    _AHEAD.append((key, found))


def forget_ahead():
    del _AHEAD[:]


# -- the tool bodies at the Combine's place in the timeline ---------------------------------------
def _body_names(feature):
    names = []
    for step in getattr(feature, "Tools", None) or []:
        body = bodies.body_of(step)
        if body is not None and body.Name not in names:
            names.append(body.Name)
    return names


def wanted_step(feature, body, order=None, gone=()):
    """`body`'s last solid step before the Combine in the timeline (the body as it stands at
    the Combine's place), or None. ``order``: the timeline's step names (computed when not
    given); ``gone``: names of steps about to be deleted (skipped)."""
    from . import timeline_ops

    if order is None:
        order = timeline_ops.step_order(feature.Document)
    where = {name: i for i, name in enumerate(order)}
    here = where.get(feature.Name, len(order))
    found = None
    last = -1
    for obj in body.Group:
        if "BaseFeature" not in obj.PropertiesList or obj.Name in gone:
            continue  # sketches, planes, axes: they change no solid
        at = where.get(obj.Name)
        if at is None:  # a hidden step sits where its lead or the step before it is
            lead = getattr(obj, "Source", None) if timeline_ops.is_follower(obj) else None
            at = where.get(lead.Name, last) if lead is not None else last
        last = at
        if at < here and not timeline_ops.is_suppressed(obj):
            found = obj
    return found


def _frozen_pairs(feature):
    """[(body name or "", solid)] of the tools kept from deleted bodies."""
    frozen = getattr(feature, "FrozenTools", None)
    try:
        solids = [] if frozen is None or frozen.isNull() else list(frozen.Solids)
    except Exception:
        return []
    names = list(getattr(feature, "FrozenBodies", None) or [])
    names += [""] * (len(solids) - len(names))
    return list(zip(names, solids))


def _set_frozen(feature, pairs):
    import Part

    feature.FrozenTools = Part.makeCompound([s for _n, s in pairs]) if pairs else Part.Shape()
    if "FrozenBodies" in feature.PropertiesList:
        feature.FrozenBodies = [n for n, _s in pairs]


def drop_frozen(feature, names):
    """A tool body picked again (or found again) replaces the shape kept of it: never both.
    True when a kept shape went."""
    pairs = _frozen_pairs(feature)
    keep = [(n, s) for n, s in pairs if not (n and n in names)]
    if len(keep) == len(pairs):
        return False
    _set_frozen(feature, keep)
    return True


def resolve(feature, order=None):
    """Link each tool body's step before the Combine (wanted_step); with New Body, the
    target body's too. True when a link changed (the caller recomputes). Nothing changes for
    a body that is gone or has nothing before the Combine."""
    if not is_combine(feature) or not bodies.alive(feature):
        return False
    doc = feature.Document
    changed = False
    names = list(getattr(feature, "ToolBodies", None) or []) or _body_names(feature)
    steps = []
    for name in names:
        body = doc.getObject(name)
        if body is None or not bodies.is_body(body):
            continue
        step = wanted_step(feature, body, order)
        if step is None:  # nothing of it before the Combine: keep what it has
            step = next((t for t in feature.Tools if bodies.body_of(t) is body), None)
        if step is not None and step not in steps:
            steps.append(step)
    if names and list(feature.Tools) != steps and (steps or not feature.Tools):
        feature.Tools = steps
        changed = True
    target = getattr(feature, "Target", None)
    if feature.NewBody and target is not None and bodies.alive(target):
        body = bodies.body_of(target)
        step = wanted_step(feature, body, order) if body is not None else None
        if step is not None and step is not target:
            feature.Target = step
            changed = True
    return changed


def resolve_all(doc):
    """resolve() for every Combine of `doc` (one timeline order for all); True when a link
    changed. Never raises."""
    try:
        from . import change_log

        found = [o for o in change_log.typed(doc) if is_combine(o)]
    except Exception:
        return False
    if not found:
        return False
    try:
        from . import timeline_ops

        order = timeline_ops.step_order(doc)
    except Exception:
        return False
    changed = False
    for obj in found:
        try:
            changed = resolve(obj, order) or changed
        except Exception as exc:
            App.Console.PrintLog(
                "[Fission 180] combine: %s keeps its tools (%s)\n" % (obj.Name, exc)
            )
    return changed


# -- reading and building ----------------------------------------------------------------------------
def freeze_tools(feature, gone, reroute=True):
    """Tool steps in `gone` (names of objects about to be deleted): a tool body that stays
    is used as it stands before the Combine without them (its step before); only a tool
    body deleted with them (or with nothing left before the Combine) is kept as its shape,
    so the Combine goes on giving the same result (Fission 180's Delete, the timeline's, and
    any other delete through bodies_gui.Watch). With New Body, the target's step too."""
    import Part

    from . import timeline_ops

    changed = False
    try:
        order = [n for n in timeline_ops.step_order(feature.Document) if n not in gone]
    except Exception:
        order = None

    def instead(step):
        body = bodies.body_of(step)
        if not reroute or body is None or body.Name in gone or order is None:
            return None
        if getattr(body, "Removing", False):
            return None  # the body goes too (FreeCAD is removing it)
        try:
            return wanted_step(feature, body, order, gone)
        except Exception:
            return None

    target = getattr(feature, "Target", None)
    if feature.NewBody and target is not None and target.Name in gone:
        other = instead(target)
        if other is not None:
            feature.Target = other
            changed = True
        else:
            try:
                solids = _to_keep(feature, target)
            except Exception:
                solids = []
            if solids and "FrozenTarget" in feature.PropertiesList:
                feature.FrozenTarget = Part.makeCompound(solids)
                feature.Target = None
                changed = True
    keep, frozen = [], []
    for step in feature.Tools:
        if step.Name not in gone:
            if step not in keep:
                keep.append(step)
            continue
        other = instead(step)
        if other is not None:
            if other not in keep:
                keep.append(other)
            continue
        body = bodies.body_of(step)
        try:
            frozen.extend(
                (body.Name if body is not None else "", s) for s in _to_keep(feature, step)
            )
        except Exception:
            pass
    if list(feature.Tools) != keep:
        feature.Tools = keep
        changed = True
    if not frozen:
        return changed
    _set_frozen(feature, _frozen_pairs(feature) + frozen)
    if "ToolBodies" in feature.PropertiesList:  # (a body made later under its name is not it)
        went = {n for n, _s in frozen}
        feature.ToolBodies = [n for n in feature.ToolBodies if n not in went]
    return True


def target_body(feature):
    """The body the Combine changes (with New Body: the body it was made from; None once that
    body was deleted)."""
    if feature.NewBody:
        return bodies.body_of(feature.Target) if feature.Target is not None else None
    return bodies.body_of(feature)


def tool_bodies(feature):
    found = []
    for step in feature.Tools:
        body = bodies.body_of(step)
        if body is not None and body not in found:
            found.append(body)
    return found


def used_up(feature):
    """The bodies a Combine uses up while it is part of the design (bodies.CONSUMERS)."""
    found = [] if feature.KeepTools else tool_bodies(feature)
    if feature.NewBody:
        target = target_body(feature)
        if target is not None:
            found.append(target)
    return found


bodies.CONSUMERS[FISSION180_TYPE] = used_up


def read(feature):
    """The dialog options of an existing Combine."""
    return with_defaults(
        {
            "target": target_body(feature),
            "tools": tool_bodies(feature),
            "operation": feature.Operation.lower(),
            "new_body": bool(feature.NewBody),
            "new_component": created_component(feature) is not None,
            "keep_tools": bool(feature.KeepTools),
            "frozen": frozen_count(feature),
            "frozen_target": has_frozen_target(feature),
        }
    )


def has_frozen_target(feature):
    """True when a New Body Combine keeps its target from a body deleted since."""
    frozen = getattr(feature, "FrozenTarget", None)
    try:
        return bool(feature.NewBody) and frozen is not None and not frozen.isNull()
    except Exception:
        return False


def frozen_count(feature):
    """How many tools a Combine keeps from bodies deleted since."""
    frozen = getattr(feature, "FrozenTools", None)
    try:
        return 0 if frozen is None or frozen.isNull() else len(frozen.Solids)
    except Exception:
        return 0


def check(options):
    target = options["target"]
    tools = [t for t in options["tools"] if t is not None]
    kept = options.get("frozen_target") and options.get("new_body")
    if target is None and not kept:
        raise NeedsPick(tr("Select the target body: the body that is changed."))
    if not tools and not options.get("frozen"):
        raise NeedsPick(tr("Select the tool bodies: the bodies that change the target."))
    if options["operation"] not in OPERATIONS:
        raise CombineError(tr("Pick Join, Cut or Intersect."))
    if any(t is target for t in tools):
        raise CombineError(tr("The target body cannot be one of its own tool bodies."))
    for body in ([target] if target is not None else []) + tools:
        if not bodies.has_solid(body):
            from . import surfmod

            if surfmod.is_surface_body(body):  # Fusion combines solids only (surface-4)
                raise CombineError(
                    tr(
                        "{body} is a surface body: Combine works on solids. Join surfaces with Stitch "
                        "(SURFACE > MODIFY), or make it a solid with Thicken.",
                        body=body.Label,
                    )
                )
            raise CombineError(tr("{body} has no solid to combine.", body=body.Label))


def _tool_steps(options, feature):
    """The step of each tool body: an edited Combine keeps the step it had for a body that
    is still picked; a newly picked body comes in as it stands before the Combine
    (wanted_step), a new Combine's at its end (its Tip)."""
    had = {}
    alive = feature is not None and bodies.alive(feature)
    if alive:
        for step in feature.Tools:
            body = bodies.body_of(step)
            if body is not None:
                had[body.Name] = step
    steps = []
    for body in options["tools"]:
        step = had.get(body.Name)
        if step is None and alive:
            try:
                step = wanted_step(feature, body)
            except Exception:
                step = None
        step = step or body.Tip
        if step is not None and step not in steps:
            steps.append(step)
    return steps


def _structure_ok(feature, options):
    if feature is None or not bodies.alive(feature):
        return False
    if bool(feature.NewBody) != bool(options["new_body"]):
        return False
    if (created_component(feature) is not None) != bool(options.get("new_component")):
        return False  # New Component switched: the result moves in or out of a component
    return target_body(feature) is options["target"]


def build(options, feature=None, name="Combine"):
    """Create the Combine, or update `feature` (a different object when the change needs a
    new structure: New Body switched, or another target body). Returns the feature."""
    options = with_defaults(options)
    check(options)
    target = options["target"]
    steps = _tool_steps(options, feature)
    if not _structure_ok(feature, options):
        label = None
        if feature is not None and bodies.alive(feature):
            label = feature.Label
            remove(feature)
        feature = _create(options, name)
        if label:
            feature.Label = label
    _set(feature, "Operation", options["operation"].capitalize())
    if list(feature.Tools) != steps:
        feature.Tools = steps
    names = [b.Name for b in options["tools"] if b is not None]
    if "ToolBodies" in feature.PropertiesList and list(feature.ToolBodies) != names:
        feature.ToolBodies = names
    _set(feature, "KeepTools", bool(options["keep_tools"]))
    _set(feature, "NewBody", bool(options["new_body"]))
    if options.get("own_frames") and "OwnFrames" not in feature.PropertiesList:
        text = "The tools as they stand in their own components"  # no-tr
        feature.addProperty("App::PropertyBool", "OwnFrames", "Combine", text)
        feature.OwnFrames = True
    if not options.get("frozen") and frozen_count(feature):
        _set_frozen(feature, [])  # the box was cleared: deleted tools go too
    else:
        drop_frozen(feature, names)  # a body picked again replaces the shape kept of it
    if target is not None and has_frozen_target(feature):
        import Part

        feature.FrozenTarget = Part.Shape()
    if options["new_body"]:
        if target is None:
            pass  # the target was deleted: the Combine keeps it (FrozenTarget)
        elif feature.Target is None or bodies.body_of(feature.Target) is not target:
            feature.Target = target.Tip
    elif feature.Target is not None:
        feature.Target = None
    return feature


def _set(obj, prop, value):
    if getattr(obj, prop) != value:
        setattr(obj, prop, value)


def _create(options, name):
    target = options["target"]
    doc = target.Document
    made_part = None
    if options.get("new_component"):
        from . import components

        body = components.body_for_new(target, component=True)
        made_body = body
        made_part = components.container_of(body)
        try:
            body.ShapeMaterial = target.ShapeMaterial
            from . import appearance

            appearance.copy_body_appearance(target, body, in_place=True)
        except Exception:
            pass
    elif options["new_body"]:
        body = bodies.new_body(doc, like=target)
        made_body = body
        try:  # the result is made of what the target was made of, and looks like it
            body.ShapeMaterial = target.ShapeMaterial
            from . import appearance

            appearance.copy_body_appearance(target, body, in_place=True)
        except Exception:
            pass
    else:
        body = target
        made_body = None
    obj = bodies.insert_after_tip(body, TYPE, name)
    CombineFeature(obj)
    if made_body is not None:
        meta = {"created_body": made_body.Name}
        if made_part is not None:
            meta["created_component"] = made_part.Name
        bodies.save_meta(obj, META, meta)
    _attach_view_provider(obj)
    return obj


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .bodies_gui import StepViewProvider

        StepViewProvider(obj.ViewObject)
    except Exception:
        pass


def created_body(feature):
    """The body a New Body Combine made (None for one inside its target body)."""
    meta = bodies.load_meta(feature, META)
    name = meta.get("created_body")
    body = feature.Document.getObject(name) if name else None
    if body is not None and feature in body.Group:
        return body
    return None


def created_component(feature):
    """The component a New Component Combine made (None otherwise)."""
    meta = bodies.load_meta(feature, META)
    name = meta.get("created_component")
    part = feature.Document.getObject(name) if name else None
    body = created_body(feature)
    if part is not None and body is not None and body in list(part.Group):
        return part
    return None


def remove(feature):
    """Take a Combine out again (a cancelled preview, or a rebuild with a new structure)."""
    if not bodies.alive(feature):
        return
    part = created_component(feature)
    made = created_body(feature)
    if made is not None:
        bodies.remove_body(made)
        if part is not None:
            from . import components

            components.drop_if_empty(part)
        return
    bodies.remove_step(feature)
