# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rectangular / Circular Pattern, Pattern on Path and Mirror with Pattern Type "Construction"
(Fusion's Object Type Construction Geometry: patterns since April 2026, Mirror since July 2026):
construction planes, axes, points and coordinate systems repeated. The document side, no Qt; the
dialog is pattern_ui's, pattern.build / read / remove hand over to this module.

On FreeCAD: one ConstructionPattern step (an App::FeaturePython outside the bodies, like a pattern
of components) keeps the dialog's choices and works out each copy's movement in design coordinates.
Each copy is a datum of the original's kind beside it, attached to a hidden frame (CopyFrame) that
stands where the step moves the original: the copies follow the original, the step's values and what
it is built on. They are listed in the browser's Construction folder and are no steps of their own.
"""

import FreeCAD as App

from . import component_pattern, construct, labels, log, pattern, warn
from . import pattern_core as core
from .pattern_core import PatternError
from .i18n import tr

V = App.Vector
OBJECT = "App::FeaturePython"
PROPS = pattern.BODY_PROPS
ENUM_PROPS = pattern.BODY_ENUMS
MODES = {
    "PartDesign::Plane": "ObjectXY",
    "PartDesign::Line": "ObjectZ",
    "PartDesign::Point": "ObjectOrigin",
    construct.UCS_TYPE: "ObjectXY",
}


def is_construction_pattern(obj):
    return (
        obj is not None
        and pattern.kind_of(obj) is not None
        and isinstance(getattr(obj, "Proxy", None), ConstructionPatternFeature)
    )


def frames(feature):
    """{(the original's name, number of the copy): its hidden frame} of a pattern."""
    found = {}
    for obj in feature.InList:
        if isinstance(getattr(obj, "Proxy", None), CopyFrame) and obj.Step is feature:
            if obj.Source is not None:
                found[(obj.Source.Name, int(obj.Index))] = obj
    return found


def datum_of(frame):
    """The construction plane, axis... that stands on a copy's frame."""
    for obj in frame.InList:
        if obj.TypeId in construct.DATUM_TYPES:
            return obj
    return None


def copies(feature):
    """The constructions a pattern made, in order."""
    found = sorted(frames(feature).items(), key=lambda entry: (entry[0][1], entry[0][0]))
    return [d for d in (datum_of(frame) for _key, frame in found) if d is not None]


def step_of(datum):
    """The pattern that made the construction `datum`, or None."""
    try:
        for obj, _subs in datum.AttachmentSupport:
            if isinstance(getattr(obj, "Proxy", None), CopyFrame):
                return obj.Step
    except Exception:
        pass
    return None


def sources_of(feature):
    return [d for d in feature.Sources if d is not None and construct.alive(d)]


def all_moves(kind, options, sources):
    """Every copy's movement in design coordinates, suppressed copies included."""
    if kind != "path":
        return component_pattern.all_moves(kind, options, sources[0])
    core.check_total(pattern.total_instances(kind, options))
    frame = component_pattern.frame_of(options["path"][0])
    middle = sources[0].getGlobalPlacement().Base
    local = pattern.path_placements(options, None, frame.inverse().multVec(middle))
    return [frame.multiply(m).multiply(frame.inverse()) for m in local]


def mirrored(place, point, normal):
    """`place` seen in the mirror (a right-handed frame again: its Y goes the other way)."""

    def seen(vector):
        return vector - normal * (2.0 * vector.dot(normal))

    x = seen(place.Rotation.multVec(V(1, 0, 0)))
    z = seen(place.Rotation.multVec(V(0, 0, 1)))
    return construct.frame(point + seen(place.Base - point), z, x)


# -- the objects ----------------------------------------------------------------------------------
class ConstructionPatternFeature:
    """Saved as "fission180.construct_pattern.ConstructionPatternFeature": keep the name and the
    properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        component_pattern.ComponentPatternFeature.ensure_properties(obj)  # (the same choices)
        if "Sources" not in obj.PropertiesList:
            text = "The construction geometry that is repeated"  # no-tr
            obj.addProperty("App::PropertyLinkListGlobal", "Sources", "Pattern", text)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        sources = sources_of(obj)
        if not sources:
            raise PatternError(
                tr("The construction geometry it repeated was deleted; its copies stay as they are. "
                "Delete this step, or undo the delete.")
            )
        kind = pattern.kind_of(obj)
        options = read(obj)
        if kind == "mirror":
            _set_plane(obj, options)
        found = all_moves(kind, options, sources)
        current = list(obj.Moves)
        if len(current) != len(found) or any(
            not a.isSame(b, 1e-12) for a, b in zip(current, found)
        ):
            obj.Moves = found

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


class CopyFrame:
    """Where one copy stands. Saved as "fission180.construct_pattern.CopyFrame": keep the name and
    the properties."""

    def __init__(self, obj):
        obj.Proxy = self
        for kind, name, text in (
            ("App::PropertyLinkGlobal", "Source", "The original"),  # no-tr
            ("App::PropertyLinkGlobal", "Step", "The pattern"),  # no-tr
            ("App::PropertyInteger", "Index", "Which copy"),  # no-tr
        ):
            obj.addProperty(kind, name, "Pattern", text)
        obj.addProperty("App::PropertyBool", "Fission180Timeline", "Fission180", "Not a step")
        obj.Fission180Timeline = False

    def execute(self, obj):
        source, step = obj.Source, obj.Step
        if source is None or step is None or obj.Index >= len(step.Moves):
            return  # (the step says what is wrong; the copy stays where it is)
        place = source.getGlobalPlacement()
        if pattern.kind_of(step) == "mirror":
            place = mirrored(place, V(step.MirrorBase), V(step.MirrorNormal))
        else:
            place = step.Moves[obj.Index].multiply(place)
        body = construct.owner_body(obj)
        if body is not None:
            place = body.getGlobalPlacement().inverse().multiply(place)
        if not obj.Placement.isSame(place, 1e-12):
            obj.Placement = place

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _set_plane(feature, options):
    point, normal = component_pattern.global_plane(options["plane"])
    if (feature.MirrorBase - point).Length > 1e-12:
        feature.MirrorBase = point
    if (feature.MirrorNormal - normal).Length > 1e-12:
        feature.MirrorNormal = normal


# -- making and editing ---------------------------------------------------------------------------
def read(obj):
    """The dialog options of a pattern of construction geometry."""
    options = pattern.with_defaults({})
    options["pattern_type"] = "construction"
    for prop, key in ENUM_PROPS:
        options[key] = pattern._enum_get(obj, prop)
    for prop, key, _kinds in PROPS:
        link = getattr(obj, prop)
        options[key] = (link[0], (list(link[1]) or [""])[0]) if link else None
    options["quantity"] = int(obj.Quantity)
    options["quantity2"] = int(obj.Quantity2)
    options["distance"] = obj.Distance.Value
    options["distance2"] = obj.Distance2.Value
    options["angle"] = obj.Angle.Value
    options["suppressed"] = list(getattr(obj, "SuppressedCopies", []) or [])
    options["objects"] = [(source, "") for source in sources_of(obj)]
    options["expressions"] = dict(pattern.load_meta(obj).get("expressions") or {})
    return options


def picked_sources(options):
    return [o for o, _s in options.get("objects") or [] if o.TypeId in construct.DATUM_TYPES]


def check(kind, options):
    """Raise pattern.NeedsPick / PatternError when it cannot be built yet (the references are
    checked by pattern.check)."""
    found = picked_sources(options)
    if not found:
        raise pattern.NeedsPick(
            tr("Select the construction planes, axes or points to mirror.")
            if kind == "mirror"
            else tr("Select the construction planes, axes or points to repeat.")
        )
    for datum in found:
        if construct.owner_body(datum) is None:
            raise PatternError(tr("{name} is in no body: it cannot be repeated.", name=datum.Label))
        for key in ("direction", "direction2", "axis", "plane"):
            ref = options.get(key)
            if kind == "mirror" and key == "plane" and ref is not None and ref[0] is datum:
                raise PatternError(tr("{name} is the mirror plane itself.", name=datum.Label))


def build(kind, options, feature=None, name=None):
    """Create the pattern of construction geometry, or update `feature`. Returns the step."""
    options = pattern.with_defaults(options)
    check(kind, options)
    sources = picked_sources(options)
    doc = sources[0].Document
    label = None
    if feature is not None and not (
        is_construction_pattern(feature) and pattern.kind_of(feature) == kind
    ):
        if pattern.alive(feature):
            label = feature.Label
            pattern.remove(feature)
        feature = None
    if feature is None or not pattern.alive(feature):
        feature = doc.addObject(OBJECT, name or pattern.TITLES[kind].replace(" ", ""))
        ConstructionPatternFeature(feature)
        pattern._mark(feature, kind)
        if label:
            feature.Label = label
        if App.GuiUp:
            try:
                from .pattern_ui import ViewProviderPattern

                ViewProviderPattern(feature.ViewObject)
            except Exception:
                pass
        try:
            from . import timeline_ops

            timeline_ops.place_root_step(feature)
        except Exception as exc:
            warn("pattern step: %s" % exc)
    if sources_of(feature) != sources:
        feature.Sources = sources
    component_pattern._set_props(feature, kind, options, None)
    formulas = {k: v for k, v in options["expressions"].items() if v}
    pattern._save_meta(
        feature, {"v": 1, "kind": kind, "pattern_type": "construction", "expressions": formulas}
    )
    if kind == "mirror":
        _set_plane(feature, options)
    feature.Moves = all_moves(kind, options, sources)
    match_copies(feature, sources)
    count = len(copies(feature))
    log("%s of construction geometry: %d copies" % (pattern.TITLES[kind], count))
    return feature


def match_copies(feature, sources=None):
    """As many copies as the pattern has now. True when any were added or removed."""
    sources = sources_of(feature) if sources is None else sources
    if not sources:
        return False
    kind = pattern.kind_of(feature)
    options = read(feature)
    skip = set() if kind == "mirror" else set(options["suppressed"])
    count = len(all_moves(kind, options, sources))
    wanted = [(s.Name, i) for i in range(count) if i not in skip for s in sources]
    have = frames(feature)
    changed = False
    for key, frame in have.items():
        if key not in wanted:
            _drop(frame)
            changed = True
    by_name = {s.Name: s for s in sources}
    for name, index in wanted:
        if (name, index) not in have:
            _make_copy(feature, by_name[name], index)
            changed = True
    return changed


def _make_copy(feature, source, index):
    doc = feature.Document
    body = construct.owner_body(source)
    frame = body.newObject("Part::Part2DObjectPython", "CopyFrame")
    CopyFrame(frame)
    frame.Source, frame.Step, frame.Index = source, feature, index
    datum = body.newObject(source.TypeId, construct.SHORT_NAMES[source.TypeId])
    labels.set_free(
        datum, construct.SHORT_NAMES[source.TypeId], construct.next_number(doc, source.TypeId)
    )
    datum.addProperty("App::PropertyBool", "Fission180Timeline", "Fission180", "Not a step")
    datum.Fission180Timeline = False
    frame.Label = "%s frame" % datum.Label
    datum.AttachmentSupport = [(frame, [""])]
    datum.MapMode = MODES[source.TypeId]
    try:
        if frame.ViewObject is not None:
            frame.ViewObject.Visibility = False
            frame.ViewObject.ShowInTree = False
            datum.ViewObject.Visibility = True
    except Exception:
        pass
    return datum


def _drop(frame):
    doc = frame.Document
    for obj in (datum_of(frame), frame):
        if obj is None or not construct.alive(obj):
            continue
        if obj.TypeId in construct.DATUM_TYPES:
            for user in obj.InList:  # (what was built on the copy stays where it is)
                if getattr(user, "MapMode", "Deactivated") != "Deactivated":
                    user.MapMode = "Deactivated"
        body = construct.owner_body(obj)
        if body is not None and obj in body.Group:
            body.removeObject(obj)
        doc.removeObject(obj.Name)


def drop_copies(feature):
    for frame in list(frames(feature).values()):
        _drop(frame)


def follow_counts(doc):
    """Patterns whose quantity follows a parameter have as many copies as it says now
    (component_pattern.follow_counts). True when any were added or removed."""
    changed = False
    from . import change_log

    for obj in change_log.typed(doc):
        try:
            if not is_construction_pattern(obj) or not pattern.alive(obj):
                continue
            engine = dict(obj.ExpressionEngine)
            if "Quantity" not in engine and "Quantity2" not in engine:
                continue
            if set(obj.State) & {"Invalid", "Error"} or pattern._suppressed(obj):
                continue
            changed = match_copies(obj) or changed
        except PatternError:
            continue  # (the step says so itself)
        except Exception as exc:
            App.Console.PrintLog("[Fission 180] pattern of constructions: %s\n" % exc)
    return changed


def remove(feature):
    """Take the pattern out again with its copies."""
    if not pattern.alive(feature):
        return
    drop_copies(feature)
    feature.Document.removeObject(feature.Name)
