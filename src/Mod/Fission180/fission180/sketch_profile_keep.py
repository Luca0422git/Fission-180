# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sweep or loft of a sketch's only area keeps to that area when more is drawn there.

FreeCAD's own Pipe and Loft (AdditivePipe, SubtractivePipe, AdditiveLoft, SubtractiveLoft)
know no sketch areas: they take every curve of the sketch they are linked to. Fission 180 uses
them when that is what was picked (sweep.native_type, loft.native_type). A circle drawn beside
the profile later, a line across it or an area inside it then broke the step ("A fatal error
occurred when making the pipe") or changed it; Fusion keeps the area that was picked.

So such a step notes the areas its sketch covers when it is built (note, with
sketch_area_id's whole-sketch note), and as soon as the sketch is computed with other curves,
before the step is (sketch_computed), the step is linked to a hidden object that carries only
those areas' outlines (ProfileCurves, a sketch-like object in the body just before the step)
instead of the sketch. The step stays the same object: its name, its place in the
timeline and everything built on it stay. From then on sketch_area_id follows the areas in the
hidden object as it does for an extrude (a line across an area, renumbered areas, a sketch
drawn again).

Nothing is put in between while the sketch is still one plain outline (a corner rounded, a side
split): the sketch taken whole is still that one area. A design from before this note gets
it when it is opened (adopt, in memory only).

No Qt: works headless and inside any recompute.
"""

import FreeCAD as App

from . import sketch_area_id as area_id
from . import sketch_area_id_core as core
from .i18n import tr

NATIVE = (
    "PartDesign::AdditivePipe",
    "PartDesign::SubtractivePipe",
    "PartDesign::AdditiveLoft",
    "PartDesign::SubtractiveLoft",
)
METAS = ("Fission180Sweep", "Fission180Loft")  # the steps' own notes (sweep.META, loft.META)
ROLE_PROP = "Fission180Role"
ROLE = "SketchProfile"
TYPE = "Part::Part2DObjectPython"  # a Body takes only sketch-like helpers; Pipe takes it whole
SAME = 1e-7  # mm: two edges with these the same are one edge


def takes_whole(obj):
    """True for FreeCAD's own Pipe / Loft made by Fission 180's Sweep or Loft."""
    try:
        return obj.TypeId in NATIVE and any(name in obj.PropertiesList for name in METAS)
    except Exception:
        return False


def is_carrier(obj):
    return getattr(obj, ROLE_PROP, "") == ROLE


def carriers_of(step):
    """The hidden profile objects `step` is linked to."""
    try:
        return [o for o in step.OutList if is_carrier(o)]
    except Exception:
        return []


def sketch_of(carrier):
    """The sketch whose areas a hidden profile object carries."""
    try:
        return next((s for s, _subs in carrier.Areas if s is not None), None)
    except Exception:
        return None


# -- the hidden profile -----------------------------------------------------------------------------
class ProfileCurves:
    """The outlines of some areas of a sketch (Areas; no area named: every curve of the
    sketch), where the sketch is. Saved documents store
    "fission180.sketch_profile_keep.ProfileCurves": keep the name stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        if "Areas" not in obj.PropertiesList:
            obj.addProperty("App::PropertyLinkSubList", "Areas", "Profile", "The sketch's areas")
        if "Around" not in obj.PropertiesList:  # (a loft's: _keep_to_areas)
            obj.addProperty(
                "App::PropertyStringList", "Around", "Profile", "The curves round the areas picked"
            )

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        sketch = sketch_of(obj)
        if sketch is None:
            raise ValueError(tr("Its sketch is gone. Edit it and pick a new profile."))
        subs = [sub for _s, subs in obj.Areas for sub in subs if sub]
        shape = outlines(sketch, subs, obj.Around)
        obj.Placement = sketch.Placement
        shape.Placement = sketch.Placement
        obj.Shape = shape

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def outlines(sketch, subs, around=()):
    """The closed outlines round the areas `subs` of the sketch (none: all its curves), in
    the sketch's own coordinates. The sketch's own wires where they are the outline, so the
    faces of what is built from them keep their names (_carried). `around` (curve ids): a hole
    none of these curves makes is left out."""
    whole = sketch.Shape.copy()
    whole.Placement = App.Placement()
    if not subs:
        return _carried(whole.Wires)
    areas = sketch.InternalShape.Faces
    faces = []
    for sub in subs:
        name, missing = area_id.clean(sub)
        number = int(name[len(area_id.PREFIX) :] or 0) if name.startswith(area_id.PREFIX) else 0
        if missing or not 0 < number <= len(areas):
            raise ValueError(tr("Sub shape not found: {sketch}.{name}", sketch=sketch.Name, name=name))
        faces.append(areas[number - 1])
    if len(faces) > 1:
        # (a line drawn across an area: its pieces are the one area that was picked)
        from . import merge_faces

        faces = list(merge_faces.refined(faces[0].multiFuse(faces[1:])).Faces)
    known = {c.id: c for c in area_id.curves(sketch)} if around else {}
    around = [known[ident] for ident in around if ident in known]
    own = list(whole.Wires)
    edges = list(whole.Edges)
    found = []
    for face in faces:
        outer = face.OuterWire
        holes = [w for w in face.Wires if not w.isSame(outer)]
        for wire in [outer] + [w for w in holes if not around or _made_by(w, around)]:
            found.append(_own_wire(wire, own, edges))
    return _carried(found)


def _made_by(wire, curves):
    """True when one of the sketch's `curves` is in the outline `wire`."""
    for edge in wire.Edges:
        on = edge.valueAt(sum(edge.ParameterRange) / 2.0)
        if any(c.holds(on, 1e-6 * max(1.0, abs(on.x), abs(on.y))) for c in curves):
            return True
    return False


def _carried(wires):
    """The wires as one shape. (Part.makeCompound keeps FreeCAD's names of the sketch's
    curves, by which a chamfer on the step's edge finds that edge when it moves;
    Part.Compound drops them.)"""
    import Part

    return Part.makeCompound(list(wires))


def _mark(edge):
    c = edge.CenterOfMass
    return (edge.Length, c.x, c.y, c.z)


def _same(a, b):
    return all(abs(x - y) <= SAME * max(1.0, abs(x)) for x, y in zip(a, b))


def _own_wire(wire, own, edges):
    """The sketch's own wire (or a wire of its own edges) that is `wire`, else `wire`."""
    import Part

    try:
        marks = [_mark(e) for e in wire.Edges]
        for mine in own:
            if len(mine.Edges) == len(marks) and mine.isClosed():
                left = [_mark(e) for e in mine.Edges]
                if all(any(_same(m, n) for n in left) for m in marks):
                    return mine
        used = []
        for mark in marks:
            edge = next((e for e in edges if _same(mark, _mark(e))), None)
            if edge is None:
                return wire
            used.append(edge)
        made = Part.makeCompound(used).makeWires()
        if len(made.Wires) == 1 and made.Wires[0].isClosed():
            return made.Wires[0]
        return wire
    except Exception:
        return wire


# -- when a step is built ----------------------------------------------------------------------------
def note(step, profiles, before=()):
    """`step` was just built from `profiles`: note the areas its sketches cover, when areas
    were picked (a whole sketch given by an AI step is noted by its rules, step_rules
    .keep_whole). `before`: the hidden profiles it had (carriers_of), which go when it is
    linked to the sketch itself again."""
    release(before)
    if takes_whole(step) and any(sub for _obj, sub in profiles):
        try:
            area_id.note_whole(step)
        except Exception as exc:
            from . import warn

            warn("%s: its areas are not noted: %s" % (step.Label, exc))


def release(carriers):
    """Delete the hidden profiles nothing uses any more."""
    for carrier in list(carriers or ()):
        try:
            if [o for o in carrier.InList if o.TypeId != "PartDesign::Body"]:
                continue
            from . import primitives

            primitives.delete(carrier)
        except Exception:
            continue


# -- when the sketch gets other curves ----------------------------------------------------------------
def one_outline(sketch):
    """True when the sketch's curves are one closed outline and nothing else (as drawn now,
    computed or not): the sketch taken whole is its only area."""
    import Part

    try:
        edges = [edge for curve in area_id.curves(sketch) for edge in curve.shape().Edges]
        groups = Part.sortEdges(edges) if edges else []
        if len(groups) != 1 or len(groups[0]) != len(edges):
            return False
        wire = Part.Wire(groups[0])
        return wire.isClosed() and Part.Face(wire).isValid()
    except Exception:
        return False


_BEFORE = {}  # (document, sketch) -> its shape before the compute it is in


def shape_changes(sketch):
    """The sketch's shape is about to change (sketch_area_id.Follower): kept until it has
    been computed, when a step takes the sketch whole."""
    doc = sketch.Document
    key = (doc.Name, sketch.Name)
    if key in _BEFORE or getattr(doc, "Restoring", False) or getattr(doc, "Transacting", False):
        return  # (a file being read, an undo: no compute)
    try:
        if any(takes_whole(o) for o in sketch.InList) and not sketch.Shape.isNull():
            _BEFORE[key] = sketch.Shape
    except Exception:
        pass


def forget(doc_name):
    for key in [k for k in _BEFORE if k[0] == doc_name]:
        _BEFORE.pop(key, None)


def sketch_computed(sketch):
    """The sketch was just computed, the steps built on it were not yet: each sweep / loft
    that takes it whole though it has other curves now than the ones the step was made from is
    linked to a hidden profile of its own. Returns those (compute() them once sketch_area_id
    has found the areas). FreeCAD's list of what to compute was made before they were, so
    they are computed by hand this once."""
    before = _BEFORE.pop((sketch.Document.Name, sketch.Name), None)
    made = []
    for step in [o for o in sketch.InList if takes_whole(o)]:
        try:
            notes = area_id._whole_notes(step)
            entry = notes.get(sketch.Name)
            if not entry or entry.get("curves") == area_id._curve_ids(sketch):
                continue
            if not any(sketch in found for found in area_id._whole_sketches(step).values()):
                continue
            if one_outline(sketch):  # (still its only area: noted as it is now)
                entry = area_id._whole_entry(sketch)
                if entry:
                    notes[sketch.Name] = entry
                    area_id._set_whole(step, notes)
                continue
            made.append(_keep_to_areas(step, sketch, entry, before))
        except Exception as exc:
            from . import warn

            warn("profile of %s: %s" % (getattr(step, "Label", "?"), exc))
    return made


def compute(carriers):
    for carrier in carriers:
        carrier.recompute()


def step_computed(step):
    """`step` was computed: the hidden profiles made for it in this very compute are up to
    date (FreeCAD touched them once more after the sketch, and has them not in its list)."""
    if not takes_whole(step):
        return
    for carrier in carriers_of(step):
        if "Touched" in carrier.State and "Invalid" not in carrier.State:
            carrier.purgeTouched()


def _relink(step, sketch, carrier):
    """`step`'s profile and sections that take `sketch` whole take `carrier` whole."""
    if step.Profile and step.Profile[0] is sketch and not [s for s in step.Profile[1] if s]:
        step.Profile = carrier
    if "Sections" not in step.PropertiesList:
        return
    sections, changed = [], False
    for obj, subs in step.Sections:
        if obj is sketch and not [s for s in subs if s]:
            sections.append((carrier, ""))
            changed = True
        else:
            sections.append((obj, list(subs) if [s for s in subs if s] else ""))
    if changed:
        step.Sections = sections


def _keep_to_areas(step, sketch, entry, before):
    """Link `step` to a new hidden profile that takes `sketch` whole and has the step's note
    of its areas; sketch_area_id.keep_whole makes it take those areas."""
    from . import extrude, log, primitives
    from .preview import quiet

    good = not ({"Invalid", "Error"} & set(step.State))
    carrier = primitives.insert_helper(
        extrude.owner_body(step), step, TYPE, "SketchProfile", ROLE
    )
    ProfileCurves(carrier)
    carrier.Label = "%s profile" % step.Label
    carrier.Areas = [(sketch, "")]
    if "Sections" in step.PropertiesList and "Loft" in step.TypeId:
        # (a circle drawn inside the profile is a hole in what is swept, as in an extrude; a
        # loft's other sections have no such hole, and the loft failed: it is left out)
        ids = set()
        for signature in entry.get("areas") or []:
            ids |= core.curve_ids(signature)
        carrier.Around = sorted(ids)
    primitives.hide(carrier)
    area_id._set_whole(carrier, {sketch.Name: entry})
    left = {k: v for k, v in area_id._whole_notes(step).items() if k != sketch.Name}
    area_id._set_whole(step, left)
    area_id._metas_whole(step, sketch)  # (keep_whole writes the areas' names)
    if before is not None and not before.isNull() and good:
        # Built from the shape of before once more: what is built on the step's faces and edges
        # finds them by place while nothing has moved yet, and by name from then on.
        shape = before.copy()
        shape.Placement = App.Placement()
        shape = _carried(shape.Wires)
        shape.Placement = before.Placement
        carrier.Placement = before.Placement
        carrier.Shape = shape
        with quiet():
            _relink(step, sketch, carrier)
            step.recompute()
    else:
        _relink(step, sketch, carrier)
    step.touch()
    log(
        "%s has other curves now: %s keeps the profile it was made from"
        % (sketch.Label, step.Label)
    )
    return carrier


# -- a design from before the notes --------------------------------------------------------------------
def adopt(doc):
    """{step name: note} for the sweeps and lofts of a design just opened that have no note:
    the areas as they were saved (a step in error is left alone)."""
    import json

    found = {}
    for kind in NATIVE:
        for step in doc.findObjects(kind):
            try:
                if not takes_whole(step) or area_id.WHOLE in step.PropertiesList:
                    continue
                if {"Invalid", "Error"} & set(step.State):
                    continue
                text = next(getattr(step, m) for m in METAS if m in step.PropertiesList)
                meta = json.loads(text or "{}")
                picked = {p[0] for p in meta.get("profiles") or [] if p[1]}
                data = {}
                for sketches in area_id._whole_sketches(step).values():
                    for sketch in sketches:
                        if sketch.Name in picked:
                            entry = area_id._whole_entry(sketch)
                            if entry:
                                data[sketch.Name] = entry
                if data:
                    found[step.Name] = data
            except Exception:
                continue
    return found
