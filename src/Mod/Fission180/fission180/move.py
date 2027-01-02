# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Move/Copy (M) for bodies: the document side, no Qt. The dialog (move_ui.py) and
the golden-model builder both call build().

Options (dict, see DEFAULTS):
  bodies       the bodies to move (Move Object: Bodies)
  move_type    free | translate | rotate | point_to_point | point_to_position
  dx, dy, dz   distances along the design's X, Y, Z (free, translate)
  direction    translate: "design" (Fusion's Design XYZ: dx, dy, dz) or "pick" (Fusion's Pick
               Direction: `distance` along `dir_vec`, the edge or axis picked; dir_label
               names it). Positive goes along the arrow drawn (direction_of: an axis's own
               way; an edge the way it rises along the design axis it runs most along)
  rx, ry, rz   angles about X, Y, Z through the pivot, in degrees (free); turned about X
               first, then Y, then Z
  pivot        [x, y, z] the point free rotations turn about (the middle of the bodies)
  axis_point, axis_dir   [x, y, z] the rotate axis (rotate); axis_label names it
  angle        degrees about the axis, right-handed (rotate)
  from_point, to_point   [x, y, z] (point_to_point); from_label / to_label name them
  px, py, pz   where from_point goes (point_to_position), design coordinates
  copy         Create Copy: new bodies are moved, the originals stay
  into         (copy, not in the dialog) an empty body that takes the copy: an import's own part

What is built (one step per body, all sharing a MoveId, so the dialog edits them together):
  move   a "Move" step (Fission180Type "MoveCopy", MoveFeature below) at the end of each body's
         history: it takes the body's solid and moves it. Later steps build on the moved
         solid; sketches made earlier stay where they are, as in Fusion.
  copy   a "Move" step outside the bodies (CopyFeature) that copies a body's solid as it is
         at that point of the timeline (later steps of the original do not change the copy;
         edits to earlier ones do) and moves the copy; a new body starts from it.
The movement itself is stored as numbers (a placement), like Fusion's Move feature: it does
not follow the points or axis picked when it was made. A value typed as a parameter or a
formula ("width", "width * 2") does follow it, as in Fusion: the formula is kept on the step
as an expression on a property of its own (FORMULA_PROPS), so FreeCAD recomputes the step
when the parameter changes, and the step works its movement out again from the dialog's
choices with the values the formulas give now (follow_formulas).

Every value the move type uses has that property, a plain number too (since 2026-12-21):
they are the step's model parameters (X Distance, Angle...: Change Parameters and the AI's
set_model_parameter), and a value set there, a number or a formula, moves the bodies. A
Move of several bodies is one Fusion feature: a value set on one of its steps is set on
all of them (parameters.set_model).
"""

import math

import FreeCAD as App

from . import bodies, seam_edges, stood
from .i18n import tr

TYPE = "PartDesign::FeaturePython"
COPY_TYPE = "Part::FeaturePython"
FISSION180_TYPE = "MoveCopy"
META = "Fission180Move"
MOVE_TYPES = ("free", "translate", "rotate", "point_to_point", "point_to_position")

DEFAULTS = {
    "bodies": [],
    "move_type": "free",
    "dx": 0.0,
    "dy": 0.0,
    "dz": 0.0,
    "rx": 0.0,
    "ry": 0.0,
    "rz": 0.0,
    "pivot": None,
    "axis_point": None,
    "axis_dir": None,
    "axis_label": "",
    "angle": 0.0,
    "from_point": None,
    "to_point": None,
    "from_label": "",
    "to_label": "",
    "px": 0.0,
    "py": 0.0,
    "pz": 0.0,
    "direction": "design",
    "dir_vec": None,
    "dir_label": "",
    "distance": 0.0,
    "copy": False,
}
DIRECTIONS = ("design", "pick")
NUMBERS = ("dx", "dy", "dz", "rx", "ry", "rz", "angle", "px", "py", "pz", "distance")
POINTS = ("pivot", "axis_point", "axis_dir", "from_point", "to_point", "dir_vec")
# the choices kept as text on a step (its meta), with the numbers and the points
TEXTS = ("move_type", "axis_label", "from_label", "to_label", "direction", "dir_label")
# A value given as a parameter or formula: the property of the step that carries it as an
# expression (made only for the values that have one)
FORMULA_PROPS = {
    "dx": ("FormulaDx", "App::PropertyDistance"),
    "dy": ("FormulaDy", "App::PropertyDistance"),
    "dz": ("FormulaDz", "App::PropertyDistance"),
    "rx": ("FormulaRx", "App::PropertyAngle"),
    "ry": ("FormulaRy", "App::PropertyAngle"),
    "rz": ("FormulaRz", "App::PropertyAngle"),
    "angle": ("FormulaAngle", "App::PropertyAngle"),
    "px": ("FormulaPx", "App::PropertyDistance"),
    "py": ("FormulaPy", "App::PropertyDistance"),
    "pz": ("FormulaPz", "App::PropertyDistance"),
    "distance": ("FormulaDistance", "App::PropertyDistance"),
}
# The values each move type uses (a formula left in a field of another type is not kept)
USED = {
    "free": ("dx", "dy", "dz", "rx", "ry", "rz"),
    "translate": ("dx", "dy", "dz", "distance"),
    "rotate": ("angle",),
    "point_to_point": (),
    "point_to_position": ("px", "py", "pz"),
}


def kept_formulas(options):
    """{value key: formula} of the values the move's type uses that follow a formula."""
    used = USED.get(options.get("move_type"), NUMBERS)
    return {
        k: v.strip()
        for k, v in (options.get("expressions") or {}).items()
        if k in used and (v or "").strip()
    }


class MoveError(ValueError):
    """The move cannot be made as asked; the message says why and what to do."""


class NeedsPick(MoveError):
    """A selection box still waits for its click."""


def with_defaults(options):
    merged = dict(DEFAULTS)
    merged.update(options or {})
    merged["bodies"] = list(merged.get("bodies") or [])
    # value key -> the parameter or formula typed for it (the value then follows it)
    merged["expressions"] = {
        k: v for k, v in dict(merged.get("expressions") or {}).items() if (v or "").strip()
    }
    return merged


def is_move(obj):
    return bodies.kind(obj) == FISSION180_TYPE


def is_copy(obj):
    return is_move(obj) and isinstance(getattr(obj, "Proxy", None), CopyFeature)


def _vec(value):
    if value is None:
        return None
    return App.Vector(*value) if not isinstance(value, App.Vector) else App.Vector(value)


# -- the movement ---------------------------------------------------------------------------------
def turn(rx, ry, rz):
    """Turn about X, then Y, then Z (degrees)."""
    rot_x = App.Rotation(App.Vector(1, 0, 0), rx)
    rot_y = App.Rotation(App.Vector(0, 1, 0), ry)
    rot_z = App.Rotation(App.Vector(0, 0, 1), rz)
    return rot_z.multiply(rot_y.multiply(rot_x))


def transform(options):
    """The movement as a placement in design coordinates (applied to the whole body)."""
    options = with_defaults(options)
    kind = options["move_type"]
    if kind == "translate" and options.get("direction") == "pick":
        way = _vec(options.get("dir_vec"))
        if way is None:
            raise NeedsPick(tr("Select the edge or axis to move along."))
        if way.Length < 1e-12:
            raise MoveError(tr("That direction has no length."))
        return App.Placement(
            App.Vector(way).normalize() * float(options["distance"]), App.Rotation()
        )
    if kind == "translate":
        return App.Placement(
            App.Vector(options["dx"], options["dy"], options["dz"]), App.Rotation()
        )
    if kind == "free":
        pivot = _vec(options["pivot"]) or App.Vector()
        rot = turn(options["rx"], options["ry"], options["rz"])
        place = App.Placement(App.Vector(), rot, pivot)  # turn about the pivot
        shift = App.Placement(
            App.Vector(options["dx"], options["dy"], options["dz"]), App.Rotation()
        )
        return shift.multiply(place)
    if kind == "rotate":
        point, direction = _vec(options["axis_point"]), _vec(options["axis_dir"])
        if point is None or direction is None:
            raise NeedsPick(tr("Select the axis to rotate about: an origin axis or a straight edge."))
        if direction.Length < 1e-12:
            raise MoveError(tr("That axis has no direction."))
        rot = App.Rotation(App.Vector(direction).normalize(), options["angle"])
        return App.Placement(App.Vector(), rot, point)
    if kind == "point_to_point":
        start, end = _vec(options["from_point"]), _vec(options["to_point"])
        if start is None:
            raise NeedsPick(tr("Select the point to move from (a corner, a circle's centre...)."))
        if end is None:
            raise NeedsPick(tr("Select the point to move to."))
        return App.Placement(end - start, App.Rotation())
    if kind == "point_to_position":
        start = _vec(options["from_point"])
        if start is None:
            raise NeedsPick(tr("Select the point to move (a corner, a circle's centre...)."))
        end = App.Vector(options["px"], options["py"], options["pz"])
        return App.Placement(end - start, App.Rotation())
    raise MoveError("Unknown move type %r." % (kind,))  # no-tr


def is_identity(place, tol=1e-9):
    if place.Base.Length > tol:
        return False
    return abs(place.Rotation.Angle) < tol


def frame_of(obj):
    """The placement of the coordinates `obj` lives in (its body's or component's, in design
    coordinates); identity at the top of the design."""
    return stood.frame_of(obj)


def local_movement(place, frame):
    """`place` (design coordinates) as seen in coordinates whose placement is `frame`."""
    return frame.inverse().multiply(place).multiply(frame)


def moved_placement(base, movement, body, shape=None):
    """Where a Move step puts the solid of `base`: the base's own placement moved by
    `movement` (design coordinates), in `body`'s coordinates."""
    frame = body.getGlobalPlacement() if body is not None else App.Placement()
    shape = base.Shape if shape is None else shape
    return local_movement(movement, frame).multiply(shape.Placement)


def placed_copy(shape, place):
    """One copy of `shape`'s solid standing at `place` (the whole placement, the shape's own
    included), with the placement built into its geometry and none of its own.

    A Move step holds its result this way, at no placement of the step: FreeCAD gives a
    sketch or a plane on a face the origin and axes of the step it sits on (its Placement),
    so a step that carried the movement as its placement moved the origin of every sketch on
    its faces with it, also in designs saved before (move-speed, found at the merge). One
    copy: before move-speed the solid was copied four times on the way (0.09 s for this one
    on a 3,000-face solid)."""
    out = shape.transformed(App.Matrix(), False)  # the same solid, a handle of our own
    out.Placement = App.Placement()
    out.transformShape(place.toMatrix(), True)
    return out


def _show_unmoved(obj):
    """A Move step that cannot be built shows the body as it was before it (the step red)."""
    try:
        if not obj.Placement.isIdentity():
            obj.Placement = App.Placement()
        base = obj.BaseFeature
        if base is not None and not base.Shape.isNull():
            obj.Shape = bodies.baked(base.Shape)
            return
    except Exception:
        pass
    bodies.pass_through(obj)


# -- the features -----------------------------------------------------------------------------------
def _properties(obj, group):
    def add(kind, name, doc):
        if name not in obj.PropertiesList:
            obj.addProperty(kind, name, group, doc)
            return True
        return False

    # no-tr: begin (what FreeCAD keeps with the property)
    add("App::PropertyPlacement", "Movement", "The movement, in design coordinates")
    add("App::PropertyString", "MoveId", "Steps made by one Move/Copy share this")
    # no-tr: end
    bodies.mark(obj, FISSION180_TYPE)


class MoveFeature:
    """The Move step inside a body. Saved as "fission180.move.MoveFeature"."""

    MOVES_IN_DESIGN = True  # (stood.py)

    def __init__(self, obj):
        obj.Proxy = self
        _properties(obj, "Move")

    def onDocumentRestored(self, obj):
        _properties(obj, "Move")

    @stood.step
    def execute(self, obj):
        try:
            self._build(obj)
        except Exception:
            _show_unmoved(obj)
            raise

    def _build(self, obj):
        follow_formulas(obj)
        base = obj.BaseFeature
        shape = base.Shape if base is not None else None
        # (faces counted, not listed: 0.15 s for 8,500 faces on every rebuild)
        if shape is None or shape.isNull() or shape.countElement("Face") == 0:
            # (a surface body moves too: Fusion's SURFACE > MODIFY > Move/Copy, surface-4)
            raise MoveError(tr("There is nothing before this step to move."))
        # One copy of the base's solid where the movement puts it (placed_copy), the step
        # itself at no placement: sketches on its faces keep the design's origin.
        if getattr(obj, "OwnFrames", False):  # (the movement counts in the body's own coordinates, however it stands)
            place = App.Placement(obj.Movement).multiply(shape.Placement)
        else:
            place = moved_placement(base, stood.as_meant(obj.Movement), bodies.body_of(obj), shape)
        if not obj.Placement.isIdentity():
            obj.Placement = App.Placement()
        obj.Shape = placed_copy(shape, place)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


class CopyFeature:
    """The Move step of Create Copy: a moved copy of a body, the first step of a new body.
    Saved as "fission180.move.CopyFeature"."""

    MOVES_IN_DESIGN = True  # (stood.py)

    def __init__(self, obj):
        obj.Proxy = self
        _properties(obj, "Move")
        if "Source" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLinkGlobal", "Source", "Move", "The step copied")

    def onDocumentRestored(self, obj):
        _properties(obj, "Move")

    @stood.step
    def execute(self, obj):
        follow_formulas(obj)
        source = obj.Source
        if source is None:
            return  # the original was deleted: the copy keeps its shape, as in Fusion
        from . import made_bodies

        if made_bodies.off_of(obj):
            import Part

            obj.Shape = Part.Shape()  # (this step is suppressed: there is no copy)
            return
        shape = source.Shape  # with its own placement
        if shape.isNull() or shape.countElement("Face") == 0:
            raise MoveError(tr("The body it copies has nothing here."))
        # The new body takes this shape in its own coordinates: a body in a moved
        # component would otherwise be moved twice (components-2). One copy of the source's
        # solid (placed_copy), from the source's coordinates to the new body's.
        body = copy_body(obj)
        target = stood.place_of(body) if body is not None else App.Placement()
        if getattr(obj, "OwnFrames", False) and body is not None:
            from . import components

            move = components.as_if_together(bodies.body_of(source), body).multiply(obj.Movement)
        else:
            move = stood.as_meant(obj.Movement)
        whole = target.inverse().multiply(move).multiply(frame_of(source))
        if not obj.Placement.isIdentity():
            obj.Placement = App.Placement()
        obj.Shape = placed_copy(shape, whole.multiply(shape.Placement))
        from . import sheetmetal

        sheetmetal.follow_copied(body, bodies.body_of(source))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


# -- reading and building ------------------------------------------------------------------------------
def steps_of(move_id, doc):
    """Every step of one Move/Copy (one per body)."""
    if not move_id:
        return []
    found = [o for o in doc.Objects if is_move(o) and getattr(o, "MoveId", "") == move_id]
    return sorted(found, key=lambda o: o.ID)


def moved_body(step):
    """The body a step moves (for a copy: the body it copied)."""
    if is_copy(step):
        return bodies.body_of(step.Source) if step.Source is not None else None
    return bodies.body_of(step)


def copy_body(step):
    """The new body a copy step starts."""
    for obj in step.InList:
        if bodies.is_body(obj) and obj.BaseFeature is step:
            return obj
    return None


def _options_of(step):
    """The dialog's choices a step was built with (its numbers as its value properties hold
    them now: a formula's value, or a number set in Change Parameters)."""
    meta = bodies.load_meta(step, META)
    options = with_defaults({})
    for key in TEXTS + NUMBERS:
        if key in meta:
            options[key] = meta[key]
    for key in POINTS:
        if meta.get(key) is not None:
            options[key] = list(meta[key])
    typed = {k: v for k, v in dict(meta.get("expressions") or {}).items() if k in NUMBERS and v}
    try:
        engine = dict(step.ExpressionEngine)
        names = step.PropertiesList
    except Exception:
        engine, names = {}, []
    for key, (prop, _kind) in FORMULA_PROPS.items():
        if prop not in names:
            continue
        if prop not in engine:
            typed.pop(key, None)  # a number now (set in Change Parameters)
        elif key not in typed:  # a formula set in Change Parameters: shown the person's way
            try:
                from . import parameters_core

                typed[key] = parameters_core.from_freecad(engine[prop], step.Name)
            except Exception:
                typed[key] = engine[prop]
    options["expressions"] = typed
    for key, prop in held_values(step).items():
        options[key] = prop
    return options


def formula_values(step, every=False):
    """{value key: its value now} for the values of `step` that follow a parameter or formula
    (every=True: every value kept on a property of its own, a plain number too)."""
    found = {}
    try:
        engine = dict(step.ExpressionEngine)
        names = step.PropertiesList
    except Exception:
        return found
    for key, (prop, _kind) in FORMULA_PROPS.items():
        if prop in names and (every or prop in engine):
            value = getattr(step, prop)
            found[key] = float(getattr(value, "Value", value))
    return found


def values_on_properties(step):
    """True for a Move/Copy step that keeps every value its type uses on a property of its
    own (built since 2026-12-21: they are its model parameters); others keep only the values
    that follow a formula there (a captured move of a component, a Move of faces)."""
    try:
        return bool(bodies.load_meta(step, META).get("props"))
    except Exception:
        return False


def held_values(step):
    """{value key: its value now} of the values the step's properties hold (formula_values;
    every value on a step that keeps them all there)."""
    return formula_values(step, every=values_on_properties(step))


def keep_values_on_properties(step):
    """A Move/Copy built before 2026-12-21 (its plain numbers kept in its meta only): every
    value its type uses goes on its property, for each step of the Move, so they are model
    parameters too. True when a step changed."""
    if not is_move(step):
        return False
    changed = False
    for s in steps_of(getattr(step, "MoveId", ""), step.Document) or [step]:
        if values_on_properties(s):
            continue
        options = _options_of(s)
        _bind_formulas(s, options, every=True)
        bodies.save_meta(s, META, dict(bodies.load_meta(s, META), props=1))
        changed = True
    return changed


def follow_formulas(obj):
    """A step with a value that follows a parameter or formula (or, on a step that keeps all
    its values on properties, any value): its movement worked out again from the dialog's
    choices with the values the properties hold now (FreeCAD evaluated the expressions just
    before this recompute). Nothing for a step of plain numbers kept in its meta only."""
    if not held_values(obj):
        return
    place = transform(_options_of(obj))
    if not obj.Movement.isSame(place, 1e-12):
        obj.Movement = place


def _bind_formulas(step, options, every=False):
    """Each value typed as a parameter or formula goes on the step as an expression (on a
    property of its own); a value that became a plain number loses its expression.
    every=True (a Move/Copy's steps): every value the move type uses goes on its property,
    a plain number as the number (the step's model parameters); the values the type does not
    use lose theirs."""
    from . import preview

    exprs = kept_formulas(options)
    if not every:
        engine = dict(step.ExpressionEngine)
        for key, (prop, kind) in FORMULA_PROPS.items():
            text = (exprs.get(key) or "").strip()
            if text:
                if prop not in step.PropertiesList:
                    step.addProperty(
                        kind, prop, "Move", "The %s value, following its formula" % key
                    )
                if prop not in engine:
                    setattr(step, prop, float(options[key]))
                preview.set_formula(step, prop, text)
            elif prop in step.PropertiesList and prop in engine:
                step.setExpression(prop, None)
        return
    used = USED.get(options.get("move_type"), ())
    engine = dict(step.ExpressionEngine)
    for key, (prop, kind) in FORMULA_PROPS.items():
        text = (exprs.get(key) or "").strip()
        if key not in used:
            if prop in step.PropertiesList:
                if prop in engine:
                    step.setExpression(prop, None)
                step.removeProperty(prop)
            continue
        if prop not in step.PropertiesList:
            step.addProperty(kind, prop, "Move", "The %s value (a number or a formula)" % key)
        if text:
            if prop not in engine:
                setattr(step, prop, float(options[key]))
            preview.set_formula(step, prop, text)
            continue
        if prop in engine:
            step.setExpression(prop, None)
        value = getattr(step, prop)
        if abs(float(getattr(value, "Value", value)) - float(options[key])) > 1e-12:
            setattr(step, prop, float(options[key]))


def read(step):
    """Dialog options of a Move/Copy (all its steps), and the steps."""
    steps = steps_of(getattr(step, "MoveId", ""), step.Document) or [step]
    options = _options_of(step)
    options["copy"] = is_copy(step)
    options["bodies"] = _bodies_of(steps)
    return options, steps


def _bodies_of(steps):
    found = []
    for s in steps:
        body = moved_body(s)
        if body is not None and body not in found:
            found.append(body)
    return found


def check(options):
    if not options["bodies"]:
        raise NeedsPick(tr("Select the bodies to move."))
    if options["move_type"] not in MOVE_TYPES:
        raise MoveError(tr("Pick a move type."))
    from . import surfmod

    for body in options["bodies"]:
        if not surfmod.body_has_faces(body):  # a solid or a surface body (surface-4)
            raise MoveError(tr("{body} has nothing to move yet.", body=body.Label))
    transform(options)  # raises NeedsPick while an axis or a point is still missing


def _meta(options):
    meta = {"v": 1}
    for key in TEXTS:
        meta[key] = options[key]
    for key in NUMBERS:
        meta[key] = float(options[key])
    for key in POINTS:
        value = options[key]
        meta[key] = [float(c) for c in value] if value is not None else None
    exprs = kept_formulas(options)
    if exprs:
        meta["expressions"] = exprs
    return meta


def new_id():
    import uuid

    return uuid.uuid4().hex[:12]


def build(options, steps=None, move_id=None, name="Move"):
    """Create the Move/Copy steps, or update `steps` (one per body). Returns the steps.
    Bodies added to the selection get a step, dropped ones lose theirs; switching Create Copy
    rebuilds them as the other kind."""
    options = with_defaults(options)
    check(options)
    place = transform(options)
    steps = [s for s in (steps or []) if bodies.alive(s)]
    if steps:
        move_id = move_id or getattr(steps[0], "MoveId", "") or new_id()
    move_id = move_id or new_id()
    wanted = list(options["bodies"])
    keep = []
    for step in steps:
        body = moved_body(step)
        if is_copy(step) != bool(options["copy"]) or body not in wanted:
            remove(step)
        else:
            keep.append(step)
    have = {moved_body(s).Name: s for s in keep if moved_body(s) is not None}
    result = []
    meta = _meta(options)
    for body in wanted:
        step = have.get(body.Name)
        if step is None:
            step = _copy(body, name, options.get("into")) if options["copy"] else _move(body, name)
            if options.get("own_frames") and not options["copy"]:
                text = "Moved along the axes of its own component, also when that one is turned"  # no-tr
                step.addProperty("App::PropertyBool", "OwnFrames", "Move", text)
                step.OwnFrames = True
        if not step.Movement.isSame(place, 1e-12):
            step.Movement = place
        if step.MoveId != move_id:
            step.MoveId = move_id
        bodies.save_meta(step, META, dict(meta, props=1))
        _bind_formulas(step, options, every=True)
        result.append(step)
    return result


def _move(body, name):
    obj = bodies.insert_after_tip(body, TYPE, name)
    MoveFeature(obj)
    _attach_view_provider(obj)
    return obj


def _copy(body, name, into=None):
    """`into`: an empty body that takes the copy, as it stands in its own component (OwnFrames), in
    place of a new one beside the original."""
    doc = body.Document
    obj = doc.addObject(COPY_TYPE, name)
    CopyFeature(obj)
    obj.Source = body.Tip
    if into is not None:
        text = "The original as it stands in its own component"  # no-tr
        obj.addProperty("App::PropertyBool", "OwnFrames", "Move", text)
        obj.OwnFrames = True
    new = into or bodies.new_body(doc, like=body)
    try:  # in the new body's component: FreeCAD refuses a base outside the body's scope
        container = new.getParentGeoFeatureGroup()
        if container is not None and hasattr(container, "addObject"):
            container.addObject(obj)
    except Exception:
        pass
    new.BaseFeature = obj
    bodies.save_meta(new, META, {"copy_of": body.Name})
    for inner in new.Group:
        if inner.TypeId == "PartDesign::FeatureBase":
            bodies.hide_from_timeline(inner)
    if into is None:
        try:
            new.ShapeMaterial = body.ShapeMaterial
        except Exception:
            pass
        try:
            from . import appearance

            appearance.copy_body_appearance(body, new)
        except Exception:
            pass
    bodies.set_shown(obj, False)  # (without a window too: opened in one, the original lay over its copy)
    _attach_view_provider(obj)
    return obj


def remove(step):
    """Take a Move/Copy step out again (with the new body of a copy)."""
    if not bodies.alive(step):
        return
    if is_copy(step):
        new = copy_body(step)
        if new is not None:
            bodies.remove_body(new)
        try:
            step.Document.removeObject(step.Name)
        except Exception:
            pass
        return
    bodies.remove_step(step)


def orphan_copies(doc):
    """New bodies whose copy step was deleted (their base link is gone)."""
    found = []
    for body in bodies.list_bodies(doc):
        meta = bodies.load_meta(body, META)
        if meta.get("copy_of") and body.BaseFeature is None:
            found.append(body)
    return found


def _copy_not_there(step, active):
    """The body a Move with Create Copy made, while it is suppressed (bodies.MAKERS)."""
    if active or not is_copy(step):
        return []
    return [body for body in step.InList if bodies.is_body(body) and body.BaseFeature is step]


bodies.MAKERS[FISSION180_TYPE] = _copy_not_there


def _attach_view_provider(obj):
    if not App.GuiUp:
        return
    try:
        from .bodies_gui import StepViewProvider

        StepViewProvider(obj.ViewObject)
    except Exception:
        pass


def point_of(obj, sub, near=None):
    """The point Fusion snaps to for a pick: a corner, a circle's centre, a straight edge's
    middle, a flat face's centre, an origin point. Design coordinates, or None."""
    if obj is None:
        return None
    if obj.TypeId in ("App::Point", "PartDesign::Point", "Part::DatumPoint") and not sub:
        return obj.getGlobalPlacement().Base
    try:
        element = obj.Shape.getElement(sub) if sub else None
    except Exception:
        return None
    if element is None:
        return None
    if sub.startswith("Vertex"):
        try:
            circle = seam_circle(obj.Shape, element)
        except Exception:
            circle = None
        if circle is not None:
            element, sub = circle, "Edge"  # the round edge it starts: its centre
    element = element.copy()
    try:
        parent = obj.getParentGeoFeatureGroup()
        if parent is not None:
            element.transformShape(parent.getGlobalPlacement().toMatrix(), True)
    except Exception:
        pass
    if sub.startswith("Vertex"):
        return App.Vector(element.Point)
    if sub.startswith("Edge"):
        curve = element.Curve
        if hasattr(curve, "Center") and hasattr(curve, "Radius"):
            return App.Vector(curve.Center)
        return element.valueAt((element.FirstParameter + element.LastParameter) / 2.0)
    if sub.startswith("Face"):
        surface = element.Surface
        if hasattr(surface, "Center") and surface.TypeId != "Part::GeomPlane":
            return App.Vector(surface.Center)
        return element.CenterOfMass
    return None


def seam_circle(shape, vertex):
    """The full circle or ellipse that OpenCASCADE starts at `vertex`, when nothing but
    seam lines also meet there: Fusion has no such point (a round edge has no corner), so a
    click on it means the round edge. None for a real corner."""
    # Only the edges that meet at the vertex, from the shape's own map of what touches what,
    # in the order of shape.Edges (so the first circle found is the same one); listing every
    # edge and every face's edges per pick took most of a second on a 2,000-face body
    import Part

    found = None
    edges = shape.ancestorsOfType(vertex, Part.Edge)
    for edge in sorted(edges, key=lambda e: shape.findSubShape(e)[1]):
        if edge.isClosed():
            if found is None and hasattr(edge.Curve, "Center"):
                found = edge
            continue
        faces = shape.ancestorsOfType(edge, Part.Face)
        if not any(seam_edges.is_seam(edge, f) for f in faces):
            return None  # a real edge ends here: a real corner
    return found


def axis_of(obj, sub):
    """(point, direction) of a rotate axis: an origin axis, a straight or round edge (its
    axis), a round face (its axis). Design coordinates, or None."""
    if obj is None:
        return None
    if obj.TypeId == "App::Line" and not sub:
        place = obj.getGlobalPlacement()  # an origin axis runs along its own X
        return place.Base, place.Rotation.multVec(App.Vector(1, 0, 0))
    if obj.TypeId in ("PartDesign::Line", "Part::DatumLine") and not sub:
        edges = obj.Shape.Edges if not obj.Shape.isNull() else []
        if edges:
            edge = edges[0].copy()
            try:
                parent = obj.getParentGeoFeatureGroup()
                if parent is not None:
                    edge.transformShape(parent.getGlobalPlacement().toMatrix(), True)
            except Exception:
                pass
            start = edge.valueAt(edge.FirstParameter)
            return start, edge.tangentAt(edge.FirstParameter).normalize()
        place = obj.getGlobalPlacement()
        return place.Base, place.Rotation.multVec(App.Vector(0, 0, 1))
    try:
        element = obj.Shape.getElement(sub).copy()
    except Exception:
        return None
    try:
        parent = obj.getParentGeoFeatureGroup()
        if parent is not None:
            element.transformShape(parent.getGlobalPlacement().toMatrix(), True)
    except Exception:
        pass
    if sub.startswith("Edge"):
        curve = element.Curve
        from . import edge_kind

        if edge_kind.is_straight(element):  # (a B-spline that is straight too)
            start = element.valueAt(element.FirstParameter)
            end = element.valueAt(element.LastParameter)
            if (end - start).Length < 1e-9:
                return None
            return start, (end - start).normalize()
        if hasattr(curve, "Axis") and hasattr(curve, "Center"):
            return App.Vector(curve.Center), App.Vector(curve.Axis).normalize()
        return None
    if sub.startswith("Face"):
        surface = element.Surface
        if hasattr(surface, "Axis") and hasattr(surface, "Center"):
            return App.Vector(surface.Center), App.Vector(surface.Axis).normalize()
    return None


def positive_way(direction):
    """`direction` (normalized) turned, if need be, so that it rises along the design axis it
    runs most along: an edge along X moves towards +X for a positive Distance, as the X
    arrow of Design XYZ does, whichever end the kernel starts the edge at. Ties go to X,
    then Y. (Fusion's own rule for an edge is not documented: its arrow shows the way; so
    does Fission 180's.)"""
    way = App.Vector(direction)
    if way.Length < 1e-12:
        return way
    way.normalize()
    parts = (way.x, way.y, way.z)
    biggest = max(abs(c) for c in parts)
    for c in parts:
        if abs(c) >= biggest - 1e-9:
            return way if c > 0 else way * -1.0
    return way


def direction_of(obj, sub):
    """The way Pick Direction moves along: an origin or construction axis its own way, a
    straight edge (of a body or a sketch) along it, a round edge or face along its axis
    (positive_way). Design coordinates, normalized, or None."""
    if obj is None:
        return None
    found = axis_of(obj, sub)
    if found is None:
        return None
    way = App.Vector(found[1])
    if way.Length < 1e-12:
        return None
    way.normalize()
    if obj.TypeId in ("App::Line", "PartDesign::Line", "Part::DatumLine") and not sub:
        return way  # an axis has a way of its own (+X, +Y, +Z for the origin's)
    return positive_way(way)


def angle_between(a, b):
    try:
        return math.degrees(a.getAngle(b))
    except Exception:
        return 0.0
