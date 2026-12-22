# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSERT > Hardware...: a standard part (a screw, a set screw, a nut, a washer, an O-ring, a
ball bearing, a retaining ring, a pin, a key, a standoff, a heat-set insert, a magnet) as its
own component, placed in the hole it goes into, and (when asked) that hole made in the part
as a normal Hole step. No Qt: the dialog (hardware_ui.py) and the golden-model builder run
this. The sizes come from hardware_core.py (pure Python, unit tested), the solids from
hardware_shapes.py, where a click puts a part from hardware_place.py.

What one insert makes (one undo step, the dialog's transaction):

  a component     named like the part is asked for ("M3 x 10 Socket Head Cap Screw",
                  "O-Ring AS568-012"), its standard as the description (the parts list shows
                  both), with one body holding one step "Hardware" (a
                  PartDesign::FeaturePython, Fission180Type "Hardware") whose solid is built
                  from the tables, of a physical material (steel, brass, rubber...) so it has
                  a mass. Fusion inserts a library part as its own component too. The
                  component's Placement puts the part's own frame on the hole: origin on the
                  hole's axis at the face, +z out of the part. With no place given it stands
                  at the origin (Fusion's Insert McMaster-Carr Component drops the part
                  there and opens Move).
  more of it      one occurrence of that component ("...:2", ":3": instances.py, as Copy /
                  Paste makes them) for every further hole filled in the same go: one part,
                  several places, one row with its count in the parts list.
  a Hole step     per place, in the clicked body (Fission 180's Hole: hole.py): a clearance
                  hole with the counterbore or countersink of the head, a set screw's tapped
                  hole, an insert's hole or a magnet's pocket. Its options are Fission 180's
                  Hole options, so the Hole dialog can edit it like any other hole.
  a rigid joint   per place (join(): joints.py) between the part and what it was put on, on
                  the round edge of its hole, so the part moves with the component AND
                  follows its hole when the hole moves (Fusion's Insert Fastener places
                  fasteners with joints on the hole's edge). On a flat face with no round
                  edge it is an as-built joint to the component.

The step remembers its options and where it was clicked as JSON (property
"Fission180Hardware"); double-clicking it in the timeline opens the dialog again.
"""

import json

import FreeCAD as App

from . import bodies, components, hole, log, warn
from . import hardware_core as core
from . import hardware_place, hardware_shapes
from .hardware_core import HardwareError

TYPE = "PartDesign::FeaturePython"
KIND = "Hardware"  # Fission180Type of the step
META = "Fission180Hardware"
Z = App.Vector(0, 0, 1)
TOL = 1e-6
LOOKS = core.LOOKS  # (kept: the old name)
RUBBER = ("Rubber (NBR)", "nylon", 1.2)  # name, the library material it is made from, g/cm3

raw_solid = hardware_shapes.raw_solid


def spot(obj, sub, point=None, skip=(), stack="auto", lifted=None):
    """Where a click puts a part (hardware_place.spot); `skip`: the part's own components,
    left out of a screw's stack when a nut or a washer goes onto it; `stack`: the side of a
    screw a washer goes on; `lifted`: how far this part moved screws out ({step: mm})."""
    return hardware_place.spot(obj, sub, point, skip, stack, lifted)


def _stack(options):
    """The side of a screw the part goes on: a washer's choice ("auto": by the click), "tip"
    for everything else (a nut never goes under the head)."""
    o = core.with_defaults(options)
    return o["stack"] if o["kind"] == "washer" else "tip"


def _lifted(meta):
    lift = meta.get("lift") or {}
    return {lift["screw"]: float(lift.get("by", 0.0))} if lift.get("screw") else {}


# -- the solids ------------------------------------------------------------------------------------
def local_placement(options, lift=0.0):
    """The part's placement in its component: lifted to its seat and by Offset (and `lift`:
    the washers under its head, lift_of), turned round by Flip."""
    o = core.with_defaults(options)
    z = core.seat(o) + o["offset"] + float(lift or 0.0)
    place = App.Placement(App.Vector(0, 0, z), App.Rotation())
    if o["flip"]:
        place = App.Placement(App.Vector(), App.Rotation(App.Vector(1, 0, 0), 180)).multiply(place)
    return place


def solid(options, lift=0.0):
    """The part in its component's coordinates (the frame on the hole)."""
    shape = hardware_shapes.solid(options).copy()
    place = local_placement(options, lift)
    if not place.isIdentity():
        # baked into the geometry: a PartDesign feature puts its own Placement on its Shape
        # (a copy of the geometry moved, so circles stay circles)
        shape.transformShape(place.toMatrix(), True)
    return shape


# -- the cosmetic thread ---------------------------------------------------------------------------
# A part whose threads are not modeled shows its thread as the dashed helix the Thread tool
# draws for a cosmetic thread (Fusion's fasteners carry the Thread feature, cosmetic unless
# modeled). thread_ui.cosmetic_spots draws what a step says in the hidden property
# "Fission180CosmeticThreads" (JSON, in the step's own coordinates): the Hardware step says
# it, and so does the base step of every occurrence's body.
COSMETIC = "Fission180CosmeticThreads"


def cosmetic_threads(options, lift=0.0):
    """[{"base", "axis", "radius", "pitch", "z0", "z1", "internal", "left"}] of a part's
    thread while it is not modeled, in its component's coordinates; [] for a part without a
    thread or with a modeled one."""
    from . import thread

    o = core.with_defaults(options)
    if o["modeled"] or not hardware_shapes.can_thread(o):
        return []
    chosen = core.designation(o)
    if chosen is None:
        return []
    dm = core.dims(o["standard"], o["size"])
    internal = o["kind"] in ("nut", "standoff")
    raw = hardware_shapes.raw_solid(o)
    face = hardware_shapes._thread_face(raw, dm["d"] / 2.0, lowest=not internal)
    if face is None:
        return []
    cylinder = thread.Cylinder(face)
    z0, z1 = cylinder.z0, cylinder.z1
    if not internal:  # from the tip over the standard thread length, as threaded() cuts it
        long = min(core.thread_length(o), cylinder.length)
        if cylinder.axis.z > 0:
            z1 = z0 + long
        else:
            z0 = z1 - long
    place = local_placement(o, lift)
    base = place.multVec(cylinder.base)
    axis = place.Rotation.multVec(cylinder.axis)
    return [
        {
            "base": [base.x, base.y, base.z],
            "axis": [axis.x, axis.y, axis.z],
            "radius": cylinder.radius,
            "pitch": float(chosen.pitch),
            "z0": z0,
            "z1": z1,
            "internal": internal,
            "left": False,
        }
    ]


def _say_threads(step, text):
    if COSMETIC not in step.PropertiesList:
        if not text:
            return
        step.addProperty("App::PropertyString", COSMETIC, "Fission180", "Cosmetic threads", 4)
    if getattr(step, COSMETIC) != text:
        setattr(step, COSMETIC, text)


def mark_threads(feature):
    """Keep what the part's steps say about its cosmetic thread in line with its options:
    the Hardware step and the base step of each occurrence's body."""
    try:
        rows = cosmetic_threads(load_meta(feature).get("options", {}), lift_of(feature))
    except Exception as exc:
        log("hardware: no cosmetic thread (%s)" % exc)
        rows = []
    text = json.dumps(rows, sort_keys=True) if rows else ""
    _say_threads(feature, text)
    doc = feature.Document
    for part in occurrences(feature)[1:]:
        for body in components.bodies_in(doc, part):
            for step in body.Group:
                if step.TypeId == "PartDesign::FeatureBase":
                    _say_threads(step, text)


# -- the step --------------------------------------------------------------------------------------
class HardwareFeature:
    """The Hardware step: its solid comes from the options in "Fission180Hardware". Saved in
    files as "fission180.hardware.HardwareFeature": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        bodies.mark(obj, KIND)
        if META not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", META, "Fission180", "Hardware options", 4)
        if "Refine" not in obj.PropertiesList:
            obj.addProperty("App::PropertyBool", "Refine", "Base", "Merge coplanar faces")
            obj.Refine = True

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        try:
            lift = lift_of(obj)
            obj.Shape = solid(load_meta(obj).get("options", {}), lift)
        except Exception:
            bodies.pass_through(obj)
            raise
        try:
            if lift or getattr(obj, LIFTS, None) is not None:
                mark_threads(obj)  # (its dashed thread goes out with it)
        except Exception as exc:
            log("hardware: cosmetic thread of %s (%s)" % (obj.Label, exc))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def load_meta(obj):
    try:
        return json.loads(getattr(obj, META, "") or "{}")
    except Exception:
        return {}


def _save_meta(obj, meta):
    text = json.dumps(meta, sort_keys=True)
    if getattr(obj, META, None) != text:
        setattr(obj, META, text)


def is_hardware(obj):
    try:
        return obj is not None and getattr(obj, "Fission180Type", "") == KIND
    except Exception:
        return False


def steps(doc):
    return [o for o in doc.Objects if is_hardware(o)]


def body_of(feature):
    return bodies.body_of(feature)


def component_of(feature):
    return components.container_of(body_of(feature))


def catalogue_name(component):
    """The part's own name of a component Insert Hardware made ("M6 x 20 Hex Head Screw"),
    without the "(2)" a second insert of the same part has in the browser, or "" (not
    hardware, or named by a person). Four screws put in one by one are one row with Qty 4 in a
    parts list, as Fusion's Insert Fasteners has them; they were four rows with Qty 1."""
    try:
        for body in components.bodies_in(component.Document, component):
            for step in body.Group:
                if is_hardware(step):
                    meta = load_meta(step)
                    if component.Label != meta.get("label"):
                        return ""
                    return core.name(core.with_defaults(meta.get("options", {})))
    except Exception as exc:
        log("hardware: part number (%s)" % exc)
    return ""


def _named(doc, name, test=None):
    obj = doc.getObject(name) if name else None
    if obj is None or (test is not None and not test(obj)):
        return None
    return obj


def hole_of(feature):
    """The Hole step this part made at its first place, or None (deleted, or none asked
    for)."""
    return _named(feature.Document, load_meta(feature).get("hole"), hole.is_hole)


def holes_of(feature):
    """Every Hole step this part made (its first place and the further ones)."""
    doc = feature.Document
    meta = load_meta(feature)
    names = [meta.get("hole")] + [m.get("hole") for m in meta.get("more", [])]
    return [h for h in (_named(doc, n, hole.is_hole) for n in names) if h is not None]


def occurrences(feature):
    """The components this part stands in: its own, then one occurrence per further place."""
    doc = feature.Document
    found = [component_of(feature)]
    for more in load_meta(feature).get("more", []):
        found.append(_named(doc, more.get("part"), components.is_component))
    return [c for c in found if c is not None]


def joints_of(feature):
    doc = feature.Document
    found = []
    for record in load_meta(feature).get("joints", []):
        joint = _named(doc, record.get("joint"))
        if joint is not None:
            found.append(joint)
    return found


def _attach_view(obj):
    if not App.GuiUp:
        return
    try:
        from .bodies_gui import attach_view_provider

        attach_view_provider(obj)
    except Exception:
        pass


def _look(body, options):
    try:
        from . import appearance

        look = appearance.find(core.look_key(options))
        if look is not None:
            appearance.set_body(body, look)
            appearance.apply(body)
    except Exception as exc:
        warn("hardware look: %s" % exc)


def _rubber_key(material):
    """The user's own "Rubber (NBR)" material (made the first time an O-ring is inserted:
    FreeCAD's library has no rubber), or None."""
    name, base, density = RUBBER
    for found in material.user_entries():
        if found["label"] == name:
            return found["key"]
    try:
        return material.create_user_material(name, base, density)
    except Exception as exc:
        log("hardware: no rubber material (%s)" % exc)
        return None


def _material(body, options):
    """Give the part its physical material (so it has a mass and the parts list a material):
    steel for the fasteners, bearings and pins, brass for inserts, rubber for O-rings."""
    try:
        from . import material

        keys = list(core.material_keys(options))
        if core.with_defaults(options)["kind"] == "oring" and material.entry("rubber") is None:
            rubber = _rubber_key(material)
            if rubber:
                keys.insert(0, rubber)
        for key in keys:
            if material.entry(key) is None:
                continue
            if material.key_of(body) != key:
                material.assign(body, key)
            return key
    except Exception as exc:
        log("hardware material: %s" % exc)
    return None


def mass(feature):
    """The part's mass in kg (its solid's volume times its material's density), or None."""
    try:
        from . import material

        return material.mass(body_of(feature))
    except Exception:
        return None


# -- where it goes ---------------------------------------------------------------------------------
def frame(place, flip=False):
    """The part's frame (global): origin on the hole's axis at the face, +z out of the part."""
    return App.Placement(App.Vector(place["center"]), App.Rotation(Z, App.Vector(place["normal"])))


def _parent_for_new(doc, body):
    """Fusion puts a new component under the active component (never inside a hardware part)."""
    parent = None
    if App.GuiUp:
        try:
            parent = components.active_component(doc)
        except Exception:
            parent = None
    elif body is not None:
        parent = components.container_of(body)
    while parent is not None and any(is_hardware(o) for o in _features_in(parent)):
        parent = components.container_of(parent)
    return parent


def _features_in(component):
    found = []
    for b in components.bodies_in(component.Document, component):
        found += list(b.Group)
    return found


def _unique_label(doc, text, mine=None):
    taken = {o.Label for o in doc.Objects if o is not mine}
    label, n = text, 1
    while label in taken:
        n += 1
        label = "%s (%d)" % (text, n)
    return label


def _place_component(component, place):
    parent = components.container_of(component)
    base = parent.getGlobalPlacement() if parent is not None else App.Placement()
    wanted = base.inverse().multiply(frame(place))
    if not component.Placement.isSame(wanted, 1e-12):
        component.Placement = wanted


def fit_to_place(options, place, given=()):
    """The options a part takes from the hole (or shaft, or round edge) it is put on, as the
    dialog does (Fusion's Size and Length: Automatic): a retaining ring turns into the kind
    that fits, the size is read off the diameter, no second hole is made, and the head sits
    in the hole's counterbore or countersink. `given`: the options the caller set itself
    (kept as they are). A flat face changes nothing."""
    o = core.with_defaults(options)
    if place.get("fastener"):
        # onto a screw: the screw's thread size (whatever size was asked: it must fit the
        # thread), no hole, nothing sunk; a washer under its head or at its end
        fitted = core.fit_to_fastener(o, place["fastener"])
        fitted["stack"] = core.stack_side(fitted, place.get("side"))
        if fitted["stack"] == "head":
            problem = core.under_head_problem(place["fastener"])
            if problem:
                raise HardwareError(problem)
        return core.check(fitted)
    if not place.get("rim"):
        return o
    standard = core.standard_for_place(o["standard"], place["is_hole"])
    if standard != o["standard"]:
        o = core.change_standard(o, standard)
    if "size" not in given:
        size = None
        for diameter in (place.get("hole_diameter"), place.get("diameter")):
            if diameter is None or size is not None:
                continue
            size = core.size_for_hole(
                o["standard"], diameter, current=o["size"], is_hole=place["is_hole"]
            )
        if size is not None and size != o["size"]:
            o["size"] = size
            if "thread" not in given:
                o["thread"] = ""
            if core.has_length(o["standard"]):
                o["length"] = core.fit_length(o["standard"], size, o.get("length"))
    if "make_hole" not in given:
        o["make_hole"] = False
    if not o["make_hole"] and "sink_head" not in given:
        o["sink_head"], o["seat"] = core.seat_for_hole(
            o,
            {
                "is_hole": place["is_hole"],
                "diameter": place["diameter"],
                "hole_diameter": place["hole_diameter"],
                "cbore_depth": place["cbore_depth"],
                "cone": place["cone"],
                "shoulder": place.get("shoulder", False),
            },
        )
    return core.check(o)


# -- a washer under a screw's head (Fusion's top stack) ------------------------------------------
# The washer goes where the underside of the head was and the screw moves out along its axis
# by the washer's thickness (every occurrence of the screw is the same part, so each one moves
# out and the washer goes under each head: "All holes like it" puts it on all of them). The
# washer says how far ("lift": the screw's step and mm) and the screw links the washers under
# its head (LIFTS, lift_of): the screw's own Offset never changes, so however the washer goes
# the screw goes back in, and an undo or redo brings back both together.
LIFTS = "Fission180Lifts"


def _lift_wanted(place, options):
    """(the screw's step name, mm) a part at `place` moves a screw out by, or (None, 0)."""
    o = core.with_defaults(options)
    if place is None or place.get("side") != "head" or not place.get("screw"):
        return None, 0.0
    if o["kind"] != "washer":
        return None, 0.0
    return place["screw"], float(core.extent(o)[1])


def lift_of(step):
    """How far a screw's Hardware step is moved out by the washers under its head: the sum of
    their thicknesses, of those its link list (LIFTS) still holds. The washers are linked,
    not counted into its Offset: however a washer goes (its timeline step deleted, its
    component deleted or cut in the browser, the AI deleting it, the undo of its insert),
    FreeCAD drops it from the list and the screw is worked out again, back in; an undo puts
    the link back and the screw out again."""
    total = 0.0
    for washer in getattr(step, LIFTS, None) or []:
        try:
            if washer is None or not is_hardware(washer):
                continue
            lift = load_meta(washer).get("lift") or {}
            if lift.get("screw") == step.Name:
                total += float(lift.get("by", 0.0) or 0.0)
        except Exception:
            continue
    return total


def _link_lift(doc, name, washer, on):
    """Add `washer` to (or take it from) the list of washers under screw `name`'s head."""
    screw = doc.getObject(name or "")
    if screw is None or not is_hardware(screw):
        return
    if LIFTS not in screw.PropertiesList:
        if not on:
            return
        # Global: the washer is in another component's body (a local link is refused there)
        screw.addProperty(
            "App::PropertyLinkListGlobal", LIFTS, "Fission180", "Washers under the head", 4
        )
    have = [w for w in getattr(screw, LIFTS) or [] if w is not None and w is not washer]
    if on:
        have.append(washer)
    setattr(screw, LIFTS, have)
    screw.touch()
    part = component_of(screw)
    log(
        "hardware: %s %s (a washer under its head)"
        % (part.Label if part is not None else screw.Label, "moved out" if on else "back in")
    )


def _set_lift(feature, meta, place, options):
    """Move the screw a washer goes under the head of out by its thickness (and a screw it
    left back in): the washer's meta["lift"] says how far, the screw's link list (LIFTS)
    that it is there. Changes meta["lift"]; the screw is worked out at the next recompute."""
    doc = feature.Document
    screw, by = _lift_wanted(place, options)
    old = meta.get("lift") or {}
    was = float(old.get("by", 0.0) or 0.0)
    if old.get("screw") == screw and abs(was - by) < 1e-9:
        return
    if old.get("screw") and old["screw"] != screw:
        _link_lift(doc, old["screw"], feature, False)
    meta["lift"] = {"screw": screw, "by": by} if screw else None
    _save_meta(feature, meta)  # (lift_of reads it from the washer)
    if screw:
        _link_lift(doc, screw, feature, True)
    for name in {old.get("screw"), screw} - {None}:
        found = doc.getObject(name)
        if found is not None and is_hardware(found):
            mark_threads(found)


# -- the hole --------------------------------------------------------------------------------------
def _hole_base(body, own_hole):
    if own_hole is not None and hole.owner_body(own_hole) is body:
        return own_hole.BaseFeature
    tip = body.Tip
    if tip is not None and tip.Shape.isNull() and hole.is_hole(tip):
        # the hole made a moment ago for another place of this part: worked out now, so the
        # next hole goes into what it left
        try:
            first = [o for o in (hole.helper_sketch(tip), tip) if o is not None]
            body.Document.recompute(first)
        except Exception as exc:
            warn("hardware: %s" % exc)
    if tip is None or tip.Shape.isNull() or not tip.Shape.Solids:
        return None
    return tip


def _place_hole(place, wanted, old):
    """Make, move, change or remove a place's Hole step. Returns the hole or None."""
    body = place["body"] if place is not None else None
    if old is not None and (body is None or hole.owner_body(old) is not body):
        hole.remove(old)  # placed on another body: its hole goes there
        old = None
    if wanted is None or place is None:
        if old is not None:
            hole.remove(old)
        return None
    if place.get("face_point") is None:
        raise HardwareError(
            "There is no flat face here to make the hole in. Untick Make the hole too, or "
            "click a flat face."
        )
    base = _hole_base(body, old)
    if base is None:
        raise HardwareError("%s has no solid to make the hole in." % body.Label)
    rotation = body.getGlobalPlacement().Rotation.inverted()
    on_face = hole.to_local(body, place["face_point"])
    center = hole.to_local(body, place["center"])
    face = hole.base_face_at(base, on_face, rotation.multVec(place["normal"]))
    if face is None:
        raise HardwareError("No face of %s there to make the hole in." % body.Label)
    try:
        if old is None:
            made = hole.make_single(body, base, face, on_face, wanted, name="Hole")
        else:
            made = old
            hole.set_position(made, base, face, on_face)
            hole.apply(made, dict(hole.options_with_defaults(wanted), placement="single"))
        if (center - on_face).Length > TOL:
            sketch = hole.helper_sketch(made)
            hole.move_to(made, hole._sketch_xy(sketch, center))
    except hole.HoleError as exc:
        raise HardwareError(str(exc))
    return made


# -- making and changing ---------------------------------------------------------------------------
def _pick_json(pick):
    if pick is None:
        return None
    obj, sub, point = pick
    return {
        "object": obj.Name,
        "sub": sub,
        "point": [point.x, point.y, point.z] if point is not None else None,
    }


def _pick_from(doc, data, own_hole=None):
    """(object, sub, point) of a stored place. `own_hole`: the name of the Hole step made
    with the part there: when that hole was moved since (its dialog, its sketch), the place
    is where the hole is now, so an edit of the part does not put the hole back."""
    data = data or {}
    obj = doc.getObject(data.get("object") or "")
    if obj is None:
        return None
    point = data.get("point")
    point = App.Vector(*point) if point else None
    made = _named(doc, own_hole, hole.is_hole) if own_hole else None
    if made is not None and point is not None:
        try:
            now = hole.centres(made)
            if len(now) == 1 and (now[0][0] - point).Length > 1e-6:
                point = App.Vector(now[0][0])
        except Exception as exc:
            log("hardware: where its hole is now could not be read (%s)" % exc)
    return obj, data.get("sub", ""), point


def pick_of(feature):
    """(object, sub, point) where the part was placed, or None (at the origin, or the object
    is gone)."""
    meta = load_meta(feature)
    return _pick_from(feature.Document, meta.get("pick"), meta.get("hole"))


def more_of(feature):
    """[(object, sub, point)] of the further places of the part (its occurrences)."""
    doc = feature.Document
    found = [_pick_from(doc, m, m.get("hole")) for m in load_meta(feature).get("more", [])]
    return [p for p in found if p is not None]


def at_origin(feature):
    """True for a part put in without a place (it stands where Move left it)."""
    return load_meta(feature).get("pick") is None


def read(feature):
    """(pick, options) of an existing part, as the dialog shows them."""
    meta = load_meta(feature)
    options = core.with_defaults(meta.get("options", {}))
    if hole_of(feature) is None:
        options["make_hole"] = False  # none asked for, or the hole step was deleted
    return pick_of(feature), options


def _new_occurrence(component, place):
    from . import instances

    part = instances.make_instance(
        component, parent=components.container_of(component), placement=frame(place)
    )
    try:
        part.Label2 = component.Label2
    except Exception:
        pass
    return part


def _drop_occurrence(doc, record):
    made = _named(doc, record.get("hole"), hole.is_hole)
    if made is not None:
        hole.remove(made)
    part = _named(doc, record.get("part"), components.is_component)
    if part is not None:
        components.remove(doc, part, _top=False)


def _set_more(feature, meta, picks, options):
    """Make the part's further places match `picks`: an occurrence (and its hole) per
    place. Changes meta["more"]."""
    doc = feature.Document
    component = component_of(feature)
    have = list(meta.get("more", []))
    wanted = core.hole_options(options)
    kept = []
    own = occurrences(feature)
    lifted = _lifted(meta)
    try:
        for i, pick in enumerate(picks):
            place = spot(*pick, skip=own, stack=_stack(options), lifted=lifted)
            record = have[i] if i < len(have) else {}
            part = _named(doc, record.get("part"), components.is_component)
            if part is None:
                part = _new_occurrence(component, place)
            else:
                _place_component(part, place)
            old = _named(doc, record.get("hole"), hole.is_hole)
            now = dict(_pick_json(pick), part=part.Name, hole=old.Name if old is not None else None)
            kept.append(now)
            made = _place_hole(place, wanted, old)
            now["hole"] = made.Name if made is not None else None
    except Exception:
        # what was made so far stays known to the step (the next change or Cancel finds it)
        meta["more"] = kept + have[len(kept) :]
        _save_meta(feature, meta)
        raise
    for record in have[len(picks) :]:
        _drop_occurrence(doc, record)
    meta["more"] = kept


def make(doc, pick, options, more=None):
    """Insert a part at `pick` = (object, sub, global point), or at the origin of the active
    component when pick is None: a new component with the Hardware step, and its hole.
    `more`: further picks, each filled with an occurrence of the part. Returns the step."""
    options = core.check(options)
    if pick is None:
        # no hole, no counterbore to sit in: the part's own frame stands at the origin
        options = core.check(dict(options, make_hole=False, sink_head=False, seat=None))
    place = spot(*pick, stack=_stack(options)) if pick is not None else None
    if place is not None and place.get("fastener"):
        # the side the click chose is kept: the screw moves when a washer goes under its head
        options = core.check(dict(options, stack=core.stack_side(options, place["side"])))
        if options["stack"] == "head" and core.under_head_problem(place["fastener"]):
            raise HardwareError(core.under_head_problem(place["fastener"]))
    body_target = place["body"] if place is not None else None
    parent = _parent_for_new(doc, body_target)
    label = _unique_label(doc, core.name(options))
    component = components.new_component(doc, label=label, parent=parent)
    try:
        component.Label2 = core.description(options)
    except Exception:
        pass
    body = components.new_body_in(doc, component)
    feature = bodies.insert_after_tip(body, TYPE, "Hardware")
    HardwareFeature(feature)
    _attach_view(feature)
    meta = {
        "v": 2,
        "options": options,
        "pick": _pick_json(pick),
        "hole": None,
        "label": label,
        "more": [],
        "joints": [],
    }
    _save_meta(feature, meta)
    made = None
    if place is not None:
        _place_component(component, place)
        made = _place_hole(place, core.hole_options(options), None)
        meta["hole"] = made.Name if made is not None else None
        if more:
            _set_more(feature, meta, more, options)
        _set_lift(feature, meta, place, options)
        _save_meta(feature, meta)
    _material(body, options)
    _look(body, options)
    mark_threads(feature)
    if body_target is not None:
        hole.show_tip(body_target)
    log(
        "hardware %s inserted%s%s"
        % (
            label,
            " on %s" % body_target.Label if body_target is not None else " at the origin",
            " with %s" % made.Label if made is not None else "",
        )
    )
    return feature


def update(feature, pick=None, options=None, more=None):
    """Change a part: new options and/or a new place (pick); `more` (a list) replaces its
    further places. Its holes follow. Returns the step."""
    meta = load_meta(feature)
    before = core.with_defaults(meta.get("options", {}))
    merged = dict(meta.get("options", {}))
    merged.update(options or {})
    merged = core.check(merged)
    doc = feature.Document
    if pick is None:
        pick = pick_of(feature)
        if pick is None and not at_origin(feature):
            raise HardwareError("The face it was placed on is gone. Click a new place.")
    own = occurrences(feature)
    stack, lifted = _stack(merged), _lifted(meta)
    place = spot(*pick, skip=own, stack=stack, lifted=lifted) if pick is not None else None
    if place is not None and place.get("side") == "head" and place.get("fastener"):
        problem = core.under_head_problem(place["fastener"])
        if problem:
            raise HardwareError(problem)
    component = component_of(feature)
    old_hole = hole_of(feature)
    made = _place_hole(place, core.hole_options(merged), old_hole)
    meta.update({"v": 2, "options": merged, "pick": _pick_json(pick)})
    meta["hole"] = made.Name if made is not None else None
    if component is not None:
        if place is not None:
            _place_component(component, place)
        wanted = core.name(merged)
        if component.Label == meta.get("label") and core.name(before) != wanted:
            component.Label = _unique_label(doc, wanted, mine=component)
            meta["label"] = component.Label
        try:
            if component.Label2 == core.description(before):
                component.Label2 = core.description(merged)
        except Exception:
            pass
    if more is None:
        more = more_of(feature)
    if place is None:
        more = []
    _set_more(feature, meta, more, merged)
    _set_lift(feature, meta, place, merged)
    try:
        _drop_moved_joints(feature, meta)
    except Exception as exc:
        warn("hardware: %s" % exc)
    _save_meta(feature, meta)
    mark_threads(feature)
    if component is not None:
        _rename_occurrences(feature, component)
    if before["kind"] != merged["kind"]:
        _material(body_of(feature), merged)
        _look(body_of(feature), merged)
    if place is not None:
        hole.show_tip(place["body"])
    return feature


def _rename_occurrences(feature, component):
    """The occurrences are named after the part ("...:2", ":3"): they follow its name at
    once (instances.sync does it too, at the next recompute with the window up)."""
    try:
        from . import components_core

        for part in occurrences(feature)[1:]:
            base, number = components_core.split_instance_label(part.Label)
            if number is not None and base != component.Label:
                part.Label = components_core.instance_label(component.Label, number)
    except Exception as exc:
        log("hardware: occurrence names (%s)" % exc)


def remove(feature, own_step=True):
    """Delete a part's component (with its body), its occurrences, holes and joints, and put
    a screw it moved out back in. ``own_step=False``: inside the caller's undo step (the
    timeline's Delete of the Hardware step, timeline_ops.delete: wave 7, modify-c). Its own
    step opens before anything changes, so one undo brings all of it back (the joints, the
    holes and a screw's place went into the step before until 0.1.0-beta.4.5.0); with a step
    already open (a dialog's) the part goes inside that one."""
    doc = feature.Document
    from . import timeline_ops as ops

    opened = False
    if own_step and not getattr(doc, "HasPendingTransaction", False):
        part = component_of(feature)
        ops._transaction(doc, "Delete %s" % (part.Label if part is not None else feature.Label))
        opened = True
    try:
        meta = load_meta(feature)
        _drop_joints(feature, meta, keep=())
        try:
            _set_lift(feature, meta, None, meta.get("options", {}))  # its screw back in
        except Exception as exc:
            warn("hardware: %s" % exc)
        for record in meta.get("more", []):
            _drop_occurrence(doc, record)
        made = hole_of(feature)
        component = component_of(feature)
        if made is not None:
            hole.remove(made)
        if component is not None:
            # (an original handed over to an occurrence that stays, as a browser Delete)
            leaving = component if own_step else None
            components.remove(doc, component, _top=False, _leaving=leaving)
    except Exception:
        if opened:
            ops.end_transaction(doc, abort=True)
            ops.recompute(doc)
        raise
    if opened:
        ops.recompute(doc)
        ops.end_transaction(doc)


# -- joints ----------------------------------------------------------------------------------------
# Fusion's Insert Fastener holds a fastener with a joint on the hole's own edge, so a hole
# that moves takes its fastener along. So does this: a rigid joint whose side on the holed
# part is the round edge the part was put on (the hole's rim, a shaft's end), found again
# after every change of that part (joints.repair_references: by its name, else by likeness),
# and whose side on the hardware part keeps the place it has. When the hole moves, the joints
# watch solves and the part goes with it. A part on a flat face with no round edge under it
# keeps the older joint, "as built" to the component (it moves with the component only).
EDGE_ON_AXIS = 1e-4  # mm a round edge's centre may be off the place's axis
EDGE_AT_PLACE = 1e-3  # mm along the axis: "at the place" (its own hole's rim)


def _relative(part, target):
    """Where `part` stands seen from `target`, as numbers (to see whether it moved)."""
    from . import joints

    plc = joints.global_placement(target).inverse().multiply(joints.global_placement(part))
    q = plc.Rotation.Q
    return [round(v, 6) for v in (plc.Base.x, plc.Base.y, plc.Base.z) + tuple(q)]


def hole_edge(place):
    """The round edge a part's joint is made on: the one on the place's axis nearest the
    place (the hole's rim, the end of a shaft), as (body, "Edge12"), or None when there is
    none (a flat face without a hole)."""
    from . import joints

    body = place.get("body")
    if body is None:
        return None
    try:
        shape, _to_local = joints.geometry(body)
        to_body = body.getGlobalPlacement().inverse()
    except Exception:
        return None
    centre = to_body.multVec(App.Vector(place["center"]))
    axis = to_body.Rotation.multVec(App.Vector(place["normal"]))
    wanted = place.get("diameter")
    reach = None if place.get("rim") else EDGE_AT_PLACE
    best = None
    for i, edge in enumerate(shape.Edges):
        try:
            curve = edge.Curve
            if curve.TypeId != "Part::GeomCircle":
                continue
            if abs(abs(App.Vector(curve.Axis).dot(axis)) - 1.0) > 1e-6:
                continue
            off = App.Vector(curve.Center) - centre
            if off.cross(axis).Length > EDGE_ON_AXIS:
                continue
            gap = abs(off.dot(axis))
            if reach is not None and gap > reach:
                continue
            radius = float(curve.Radius)
        except Exception:
            continue
        fit = abs(2.0 * radius - wanted) if wanted else radius
        key = (round(gap, 4), round(fit, 4), i)
        if best is None or key < best[0]:
            best = (key, "Edge%d" % (i + 1))
    return (body, best[1]) if best is not None else None


def _point_origin(target, pick, place):
    """(pick, snap) of a joint origin on a sketch point (the part follows the point), or
    (None, None)."""
    from . import joints

    obj, sub, _point = pick
    origin = joints.Pick(target, obj, sub, App.Vector(place["center"]))
    found = joints.snap_candidates(origin)
    if not found:
        return None, None
    return origin, joints.nearest_snap(found, App.Vector(place["center"]))


def _edge_origin(target, place, pick=None):
    """(pick, snap) of the joint origin on the holed part: the centre of the place's round
    edge; on a sketch point, the point; (None, None) when it has none (and on a screw)."""
    from . import joints

    if pick is not None and hardware_place.is_sketch_point(pick[0], pick[1]):
        return _point_origin(target, pick, place)
    if place.get("fastener"):
        # on a screw: as built to the screw's component, not on an edge of its solid (a
        # washer put under its head moves the solid out: a joint on its edge would pull the
        # nut along)
        return None, None
    found = hole_edge(place)
    if found is None:
        return None, None
    body, name = found
    pick = joints.Pick(target, body, name, App.Vector(place["center"]))
    centres = [c for c in joints.snap_candidates(pick) if c["kind"] == "circle"]
    for snap in centres:
        if snap.get("at") == name:
            return pick, snap
    return (pick, centres[0]) if centres else (None, None)


def _on_place(joint, place):
    """True when a joint's origin on the holed part lies on the place's axis."""
    from . import joints

    try:
        base = joints.jcs_global(joint, 1).Base
    except Exception:
        return False
    off = base - App.Vector(place["center"])
    return off.cross(App.Vector(place["normal"])).Length < 1e-3


def _drop_joints(feature, meta, keep):
    doc = feature.Document
    try:
        from . import joints
    except Exception:
        return
    left = []
    for record in meta.get("joints", []):
        joint = _named(doc, record.get("joint"))
        if joint is None:
            continue
        if record in keep:
            left.append(record)
            continue
        try:
            joints.delete_joint(joint)
        except Exception as exc:
            warn("hardware: %s" % exc)
    meta["joints"] = left


def _still_holds(doc, record):
    """True when a part still stands where its joint holds it."""
    from . import joints

    joint = _named(doc, record.get("joint"))
    if joint is None:
        return False
    try:
        if joints.lost_reference(joint):
            return False
        return bool(joints.satisfied(joint))
    except Exception:
        return False


def _drop_moved_joints(feature, meta):
    """Take away the joints of the occurrences a change has just moved (another hole
    clicked): left in, the joints watch would pull the part back onto its old hole while the
    dialog is still open. join() makes them again at OK."""
    doc = feature.Document
    keep = [r for r in meta.get("joints", []) if _still_holds(doc, r)]
    if len(keep) != len(meta.get("joints", [])):
        _drop_joints(feature, meta, keep)
        return True
    return False


def _places(feature):
    """[(occurrence, pick, place)] of a part: every place it stands on (place None when it
    can no longer be read)."""
    found = []
    picks = [pick_of(feature)] + more_of(feature)
    own = occurrences(feature)
    meta = load_meta(feature)
    stack, lifted = _stack(meta.get("options", {})), _lifted(meta)
    for part, pick in zip(own, picks):
        if pick is None:
            continue
        try:
            found.append((part, pick, spot(*pick, skip=own, stack=stack, lifted=lifted)))
        except Exception as exc:
            log("hardware: a place of %s cannot be read (%s)" % (part.Label, exc))
            found.append((part, pick, None))
    return found


def join(feature):
    """Hold every occurrence of the part to what it was placed on with a rigid joint (Fusion's
    Insert Fastener places fasteners with joints), when the part's "joint" option is on: on
    the round edge of its hole where there is one, so the part follows the hole (see above),
    else as built to the component. Joints of places that are gone or changed are removed,
    the others kept. Nothing moves. A part put on a body of its own parent component moves
    with that component already and gets no joint. Returns the joints made now."""
    from . import joints

    doc = feature.Document
    meta = load_meta(feature)
    options = core.with_defaults(meta.get("options", {}))
    wanted = []
    if options["joint"]:
        for part, pick, place in _places(feature):
            target = joints.part_of(pick[0])
            if target is None or target is part or components.is_inside(part, target):
                continue
            wanted.append((part, target, place, pick))
    keep, todo = [], []
    for part, target, place, pick in wanted:
        match = None
        for record in meta.get("joints", []):
            if record.get("part") != part.Name or record.get("target") != target.Name:
                continue
            joint = _named(doc, record.get("joint"))
            if joint is None:
                continue
            if record.get("edge"):
                # on its hole's edge: kept while the part stands where the joint holds it
                # and the joint is on this hole (a place that cannot be read is left alone)
                if place is None or (_still_holds(doc, record) and _on_place(joint, place)):
                    match = record
            elif record.get("at") == _relative(part, target):
                if place is None or hole_edge(place) is None:
                    match = record  # as built, and no round edge to do better
            if match is not None:
                break
        if match is not None:
            keep.append(match)
        else:
            todo.append((part, target, place, pick))
    _drop_joints(feature, meta, keep)
    made = []
    for part, target, place, clicked in todo:
        pick = snap = None
        if place is not None:
            try:
                pick, snap = _edge_origin(target, place, clicked)
            except Exception as exc:
                log("hardware: no round edge for the joint of %s (%s)" % (part.Label, exc))
        try:
            joint = joints.create_as_built_joint(doc, "rigid", part, target, pick, snap)
        except Exception as exc:
            log("hardware: no joint between %s and %s (%s)" % (part.Label, target.Label, exc))
            continue
        meta["joints"].append(
            {
                "joint": joint.Name,
                "part": part.Name,
                "target": target.Name,
                "at": _relative(part, target),
                "edge": pick.element if pick is not None else "",
            }
        )
        made.append(joint)
    _save_meta(feature, meta)
    if made and App.GuiUp:
        try:
            from . import joints_ui

            joints_ui.attach_views(doc)
        except Exception as exc:
            warn("hardware: %s" % exc)
    return made
