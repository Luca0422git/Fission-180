# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a design holds copied into another one to be changed there, and only the changes put
back (Edit In Place: design_insert.py; no Qt).

`copy_in` brings the whole design in (its components, bodies, every step, sketches and
parameters, tied to each other as they are there) and says which copy stands for which object.
`snapshot` remembers what every property of a copy and of its original says, as short digests.
`put_back` then writes what differs into the originals themselves: they keep their names, so
what was never copied (a joint, a drawing, a manufacturing setup) stays tied to them. Steps
added here are copied over, steps deleted here go. What was changed in the other design
meanwhile stays, unless the same value was changed here too.

A step that uses something of the design around it (Fusion's assembly context: an edge of the
neighbour projected into the part) cannot take that along: the other design gets a fixed, hidden
copy of what was used, where it stood.

`put_back` ends by comparing every body with the one here: a difference is a RuntimeError, and
the caller leaves the other design's file as it was.
"""

import hashlib
import io
import json
import re
import zipfile

import FreeCAD as App

from . import bodies, components, kept_copies, log, shape_box, shape_print, stood
from .i18n import tr

ORIGIN_TYPES = ("App::Origin", "App::Line", "App::Plane", "App::Point")
CONTEXT = "InPlaceContext"  # timeline_ops.ROLE of the fixed copy of something outside
# worked out by FreeCAD, or taken care of by other means here
COMPUTED = {
    "Shape",
    "AddSubShape",
    "InternalShape",
    "PreviewShape",
    "SuppressedShape",
    "Exports",
    "FullyConstrained",
    "ExpressionEngine",
    "Proxy",
    "Fission180Rank",
    "AttacherEngine",  # (copying changes it, attaching works it out)
    "_ElementMapVersion",
    "_ExternalGeoVersion",
}
# a sketch's curves, constraints and projected edges only make sense together
SKETCH = ("ExternalGeometry", "ExternalTypes", "ExternalGeo", "Geometry", "Constraints")
# what Fission 180 notes as text names objects under these keys
# no-tr: begin
NAME_KEYS = set(
    "bodies body copy_of created_body curves extent_object extent_object2 feature helpers joint obj "
    "object of part path profiles ref refs screw source start_object step target".split()
)
# no-tr: end
# ... and under these only in the notes of one kind of step ("axis" is "X" or a role in others)
NAME_KEYS_OF = {
    "Fission180Hole": {"face", "to", "to_helper", "on_face"},
    "Fission180Revolve": {"axis", "to"},
    "Fission180Combine": {"created_component"},
    "Fission180Hardware": {"hole"},
}
LINKED_FILE = "Fission180LinkedFile"  # design_insert.LINKED_FILE
# the whole text is an object's name, or each text of a list is
NAME_PROPS = {
    components.OWNER, "Fission180On", "SourceBody", "OtherSourceBodies", "ToolBodies", "FrozenBodies", "Fission180EyeShown",
    "Fission180FrameOf", "Fission180AutoProjectedOn", "Fission180KeptUnder", "Fission180Derive", "TargetName",
}  # fmt: skip
# notes in which every text and every key that is a name is one, "Sketch1.g1/FAC" too: what a step picked and
# where that was, what went off with a suppressed step and what it was tied to
ALL_NAMES = {
    "Fission180AreaIds", "Fission180WholeAreas", "Fission180Picks", "Fission180PickedCurves", "Fission180LinkMemory",
    "Fission180SuppressInfo", "Fission180SuppressLinks",
}  # fmt: skip
# what steps that belong together have in common: the bodies of one Move or Align, the two sides of a boss, a
# timeline group, the bodies of one base feature. Those of a copy belong together, not with the first ones
ID_PROPS = ("MoveId", "AlignId", "BossGroup", "Fission180Group", "Fission180BaseId")
IN_PLACE_MARK = "#"  # ... and while a design is edited in place: the id it has there, "#" and the component's name


# -- names, from one design to the other ---------------------------------------------------------
def _in_json(value, names, named=False, keys=NAME_KEYS):
    if isinstance(value, str):
        return names.get(value, value) if named else value
    if isinstance(value, list):
        return [_in_json(v, names, named, keys) for v in value]
    if isinstance(value, dict):
        return {k: _in_json(v, names, named or k in keys, keys) for k, v in value.items()}
    return value


def _all_names(value, names):
    if isinstance(value, str):
        told = (part.partition(".") for part in value.split("|"))  # ("Sketch1.g6/GXTR|Sketch2.g3/GXTR")
        return "|".join(names.get(head, head) + dot + rest for head, dot, rest in told)
    if isinstance(value, list):
        return [_all_names(v, names) for v in value]
    if isinstance(value, dict):
        return {_all_names(k, names): _all_names(v, names) for k, v in value.items()}
    return value


def rename_text(prop, text, names):
    """The text of a property with the objects it names by their names in the other design."""
    if prop in NAME_PROPS:
        return names.get(text, text)
    if prop in ID_PROPS:
        return text.partition(IN_PLACE_MARK)[0]
    if prop == "Frames":  # sketch_places: "Body|Face3|where it stood"
        name, bar, rest = text.partition("|")
        return names.get(name, name) + bar + rest
    if prop == "Results" and text[:1] != "{":  # derive: "body:Body=Body003", the second one of this design
        key, sign, name = text.rpartition("=")
        return key + sign + names.get(name, name) if key else text
    if text[:1] not in ("[", "{") or not names:
        return text
    if prop == stood.NOTE:
        return stood.renamed(text, names)
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if prop in ALL_NAMES:
        new = _all_names(data, names)
    else:
        new = _in_json(data, names, keys=NAME_KEYS | NAME_KEYS_OF.get(prop, set()))
    return text if new == data else json.dumps(new, sort_keys=True)


def own_ids(doc, made, mark=""):
    """The copies `made` belong together as their originals do, and not with those: a Move of two bodies in a
    pasted component moved the first component's two as well when it was edited. An id nothing else here has
    stays. `mark`: what a new id gets behind the old one (else "@2", the first number nothing has)."""
    copied = {obj.Name for obj in made}
    taken, wanted = {prop: set() for prop in ID_PROPS}, []
    for obj in doc.Objects:
        for prop in ID_PROPS:
            text = getattr(obj, prop, "")
            if isinstance(text, str) and text:
                taken[prop].add(text) if obj.Name not in copied else wanted.append((obj, prop, text))
    new = {}
    for obj, prop, text in wanted:
        if text not in taken[prop]:
            continue
        if (prop, text) not in new:
            first, number = text.partition("@")[0], 2
            while not mark and "%s@%d" % (first, number) in taken[prop]:
                number += 1
            new[prop, text] = text + mark if mark else "%s@%d" % (first, number)
            taken[prop].add(new[prop, text])
        setattr(obj, prop, new[prop, text])


def _aimed(obj, prop, names):
    """(what the text, or the list of texts, `prop` of a copy says, the same with the copies' names),
    or None for another kind of property."""
    kind = obj.getTypeIdOfProperty(prop)
    if prop == "Label" or kind not in ("App::PropertyString", "App::PropertyStringList"):
        return None
    said = getattr(obj, prop)
    if kind == "App::PropertyString":
        return said, rename_text(prop, said, names) if said else said
    return said, [rename_text(prop, text, names) if text else text for text in said]


def _home(obj):
    """The component or body it stands in (a component: itself), None for what stands in none."""
    return obj if components.is_component(obj) else bodies.body_of(obj) or components.container_of(obj)


def _only_uses(user, used):
    """True when `user` takes a shape from the step `used` and is no part of it: a reference to a face, a profile
    copied for an Extrude, a Combine's tool, a body copied with Move. Not so a hidden step that a step of several
    bodies has in each of them, nor a piece of a split body: an edit of that step looks for all that belongs to it."""
    from . import extrude_bodies, modify_bodies, split

    if components.is_reference(user) or user.TypeId in kept_copies.BINDERS or extrude_bodies.is_merge(user):
        return True  # (is_merge: the hidden Combine of an extrude that joins the bodies of others to its own)
    if extrude_bodies.is_follower(user) or modify_bodies.is_follower(user) or split.is_piece(user):
        return False
    return type(getattr(user, "Proxy", None)).__name__ in ("CombineFeature", "CopyFeature") and not (
        bodies.is_body(used) or components.is_component(used)
    )


def _without_what_it_only_uses(sources, everything):
    """(those of `everything` to copy with `sources` beside them, [(a step, what it uses that is copied for another)]).

    What a component takes from a step of ANOTHER component it goes on taking from that step, as its original does.
    Copies of such steps stood in no body: without the place of the one they came from they gave another shape (a pin
    that cut nothing, a face of the wrong body, a copy that lay somewhere else), and nothing said so."""

    def elsewhere(obj):
        home = _home(obj)
        return home is not None and not any(obj is s or home is s or components.is_inside(home, s) for s in sources)

    wanted, used_only, todo = set(), [], list(sources)
    while todo:
        user = todo.pop()
        if user.Name in wanted:
            continue
        wanted.add(user.Name)
        for used in user.OutList:
            if elsewhere(used) and _only_uses(user, used):
                used_only.append((user, used))
            else:
                todo.append(used)
    return [o for o in everything if o.Name in wanted], [pair for pair in used_only if pair[1].Name in wanted]


def settle_loose(pairs):
    """`pairs`: [(original, copy)]. The copied steps that stand in no component and no body (those of an extrude that
    goes through several components) are not shown: in the view they were solids that belonged to nothing. And what the
    copy has of such an extrude remembers where the extrude's body stood (stood.py): its hole was not there without."""
    from . import split

    stood.note_copies(pairs)
    for first, made in pairs:
        if components.is_component(made) or bodies.is_body(made) or _home(made) is not None:
            continue
        if split.is_split(made) and bodies.body_of(first) is not None:  # it splits that body's shape, laid at 0
            split.move_pieces(made, bodies.body_of(first).getGlobalPlacement().inverse())
        if _home(first) is not None and getattr(made, "Visibility", False):
            made.Visibility = False


def settle_over(other, doc, names):
    """settle_loose for what was copied from the design `other` into `doc`. `names`: {name there: name here}."""
    pairs = [(other.getObject(one), doc.getObject(made)) for one, made in names.items()]
    settle_loose([pair for pair in pairs if None not in pair])


def _aim_back(user, copied, original):
    """The links of `user` to `copied` go to `original`."""

    def back(value):
        if isinstance(value, (list, tuple)):
            return type(value)(back(one) for one in value)
        return original if value is copied else value

    for prop in user.PropertiesList:
        if _is_link(user.getTypeIdOfProperty(prop)) and "ReadOnly" not in user.getPropertyStatus(prop):
            value = getattr(user, prop)
            if back(value) != value:
                setattr(user, prop, back(value))


def copy_all(doc, sources):
    """doc.copyObject(sources) with what they use -> (their copies, {name there: name here})."""
    everything = App.getDependentObjects(list(sources), 3)
    other = everything[0].Document if everything else None
    aimed_back = []
    if doc is other:
        everything, aimed_back = _without_what_it_only_uses(sources, everything)
        # Beside its original, a copy is made in the order that one was made in: where the name of an edge could
        # begin with either of the two faces it is between, FreeCAD takes the one of the object made first
        # (kept_copies: the copy has the names of its original, and has them still when it is computed again).
        in_order = sorted(everything, key=lambda one: one.ID)
        made = doc.copyObject(in_order, False)
    else:
        in_order = everything
        made = doc.copyObject(list(sources), True, True)
    if [one.TypeId for one in in_order] != [one.TypeId for one in made]:
        raise RuntimeError(tr("its steps could not all be copied"))
    copy_of = {one.Name: copied for one, copied in zip(in_order, made)}
    for user, used in aimed_back:
        _aim_back(copy_of[user.Name], copy_of[used.Name], used)
    made = [copy_of[one.Name] for one in everything]
    names = {one.Name: copied.Name for one, copied in zip(everything, made)}
    aim_notes(made, names)
    own_ids(doc, made)
    if everything:
        _same_order(everything, made, other)
    return [doc.getObject(names[one.Name]) for one in sources], names


def aim_notes(made, names):
    """What copied steps note as text (an extrude: its bodies, its profiles) names the copies: it
    named the originals, so an edit of a copied extrude took the first one's sketch and cut the
    first one's bodies, and a copied Combine went on cutting with the first one's tool."""
    for copied in made:
        if copied.TypeId in ORIGIN_TYPES:
            continue
        for prop in copied.PropertiesList:
            aimed = _aimed(copied, prop, names) if prop != components.OWNER else None
            if aimed is not None and aimed[0] != aimed[1]:
                setattr(copied, prop, aimed[1])


def rename_sub(sub, names):
    """'Body001.Pad001.Face3' -> 'Body.Pad.Face3'. (Without the ? FreeCAD puts before an element
    it lost track of for a moment: the step uses it by its number.)"""
    sub = sub.replace("?", "")
    if "." not in sub:
        return sub
    return ".".join(names.get(part, part) for part in sub.split("."))


def rename_formula(expr, names, labels):
    """A formula with the objects in it by their names (and <<labels>>) in the other design."""
    expr = re.sub(r"<<(.*?)>>", lambda m: "<<%s>>" % labels.get(m.group(1), m.group(1)), expr)
    return re.sub(
        r"(?<![\w.<#])([A-Za-z_]\w*)(?=\.)", lambda m: names.get(m.group(1), m.group(1)), expr
    )


def _renamed_xml(blob, names):
    """A dumped property with the object names in its references changed (a sketch's projected
    edges: ref="Pad001.Face6")."""
    source = zipfile.ZipFile(io.BytesIO(bytes(blob)))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            data = source.read(name)
            if name == "Persistence.xml":
                text = re.sub(
                    r'\b([Rr]ef|obj)="([A-Za-z_]\w*)(?=[."])',
                    lambda m: '%s="%s' % (m.group(1), names.get(m.group(2), m.group(2))),
                    data.decode("utf-8"),
                )
                data = text.encode("utf-8")
            target.writestr(name, data)
    return out.getvalue()


# -- reading a property ----------------------------------------------------------------------------
def _is_link(kind):
    return "Link" in kind and "Placement" not in kind


def _plain_shape(obj):
    """True for an object that is only a shape (an imported part's base)."""
    return obj.TypeId == "Part::Feature"


def _kept(obj, prop):
    """True for a property that says how the object is made (not one FreeCAD works out)."""
    if prop == "ExpressionEngine" or (prop == "Shape" and _plain_shape(obj)):
        return True
    return prop not in COMPUTED and "Transient" not in obj.getTypeOfProperty(prop)


def _shape_says(shape, look=shape_box.plain, obj=None):
    if shape.isNull():
        return "none"
    return "%d %d %.6g %.6g %.6g" % (
        len(shape.Faces),
        len(shape.Edges),
        shape.Volume,
        shape.Area,
        look(shape, obj).DiagonalLength,  # (never shape.BoundBox: that changes with how the part is drawn)
    )


def _link_says(value, names, doc):
    if value is None:
        return "-"
    if isinstance(value, str):
        return rename_sub(value, names)
    if isinstance(value, (list, tuple)):
        return "[%s]" % ",".join(_link_says(v, names, doc) for v in value)
    name = getattr(value, "Name", None)
    if not name:
        return repr(value)
    if value.Document is not doc:
        return "%s#%s" % (value.Document.Name, name)
    return names.get(name, name)


def _linked_file(component):
    """The file of a design inserted in the other design (its property has it by the way there
    from the design it is in)."""
    from . import design_insert

    return design_insert.source_path(component) or getattr(component, LINKED_FILE)


def set_linked_file(component, path, owner=""):
    """Note the file of an inserted design by the way there from the design it is in (or from
    `owner`: the file that design is about to be saved as)."""
    from . import versions

    owner = owner or component.Document.FileName
    way = versions.relative_path(owner, path) if owner else path
    setattr(component, LINKED_FILE, way or path)


def _says(obj, prop, names, labels):
    """What a property says, as text: the same for a copy (`names`: its objects' names in the
    other design) and for its original (`names` empty)."""
    if prop == "Shape":
        return _shape_says(obj.Shape)
    if prop == "ExpressionEngine":
        rows = [(p.lstrip("."), rename_formula(e, names, labels)) for p, e in obj.ExpressionEngine]
        return repr(sorted(rows))
    kind = obj.getTypeIdOfProperty(prop)
    if _is_link(kind):
        return _link_says(getattr(obj, prop), names, obj.Document)
    value = getattr(obj, prop, None)
    if prop == LINKED_FILE:
        return _linked_file(obj)
    if isinstance(value, str):
        return rename_text(prop, value, names)
    if isinstance(value, (bool, int)):
        return repr(value)
    if isinstance(value, float):
        return "%.10g" % value
    if hasattr(value, "UserString") and hasattr(value, "Value"):
        return "%.10g" % value.Value
    if isinstance(value, App.Placement):
        # (rounded: an attached sketch's place is worked out again, 1e-17 beside)
        return " ".join("%.7f" % (0.0 + round(v, 7)) for v in value.toMatrix().A)
    if kind == "App::PropertyMap":
        return repr(sorted((k, rename_text(prop, v, names)) for k, v in value.items()))
    if kind == "App::PropertyStringList":
        return repr([rename_text(prop, v, names) for v in value])
    blob = obj.dumpPropertyContent(prop, Compression=0)
    if names:
        blob = _renamed_xml(blob, names)
    with zipfile.ZipFile(io.BytesIO(bytes(blob))) as archive:
        return "".join(
            archive.read(n).decode("utf-8", "replace") for n in sorted(archive.namelist())
        )


def _digest(text):
    return hashlib.blake2b(text.encode("utf-8", "replace"), digest_size=5).hexdigest()


def read(obj, names, labels):
    """{property: digest} of what an object is made of."""
    found = {}
    if obj.TypeId in ORIGIN_TYPES:
        return found
    for prop in obj.PropertiesList:
        try:
            if _kept(obj, prop):
                found[prop] = _digest(_says(obj, prop, names, labels))
                if prop == "Shape":  # (two holes moved apart: the same size, 2026-12-24)
                    marks = _digest(repr(shape_print.marks(obj.Shape)))
                    found[prop] = shape_print.joined(shape_print.joined(found[prop], marks), shape_box.NOW)
        except Exception:
            continue
    return found


def _is_as(then, obj, prop, now):
    """Is `then`, the kept digest of a property, today's (`now`), or what an older version wrote for the same?"""
    if shape_print.same(then, now):
        return True
    if prop != "Shape" or not now:
        return False

    def older(look):
        shape = obj.Shape
        kept = shape_print.joined(_digest(_shape_says(shape, look, obj)), _digest(repr(shape_print.marks(shape))))
        return shape_print.same(then, kept)

    return shape_box.was_right((obj.Document.Name, obj.Name), then, now, older)


# -- bringing a design in --------------------------------------------------------------------------
def _loose(other):
    """What stands beside the components and bodies: sketches, planes, meshes... of the design
    itself, and its parameters. (Joints, drawings, studies stay there: they are tied to what
    is put back.)"""
    from . import joints, parameters, timeline_ops

    found = []
    for obj, body in timeline_ops.steps(other):
        if body is not None or components.is_component(obj) or bodies.is_body(obj):
            continue
        if joints.is_assembly_piece(obj) or obj.getParentGeoFeatureGroup() is not None:
            continue
        if obj.TypeId.startswith(("Assembly::", "TechDraw::", "App::DocumentObjectGroup")):
            continue
        found.append(obj)
    holder = other.getObject(parameters.core.CONTAINER)
    if holder is not None:
        found.append(holder)
    return found


def copy_in(other, component):
    """Everything the design `other` is made of copied into `component` (another design's),
    tied together as it is there and standing where it stands there. Returns
    {copy's name: original's name}."""
    from . import design_insert

    doc = component.Document
    tops = design_insert.top_level(other) + _loose(other)
    sources = App.getDependentObjects(tops, 3)
    copies = doc.copyObject(tops, True, True)
    if [s.TypeId for s in sources] != [c.TypeId for c in copies]:
        raise RuntimeError(tr("its steps could not all be copied"))
    names = {c.Name: s.Name for s, c in zip(sources, copies)}
    back = {s: c for c, s in names.items()}
    for source, copied in zip(sources, copies):
        if copied.TypeId in ORIGIN_TYPES:
            continue
        for prop in copied.PropertiesList:  # names noted as text: the copies' now
            whole = {stood.ROOT: component.Name} if prop == stood.NOTE else {}
            aimed = _aimed(copied, prop, dict(back, **whole) if whole else back)
            if aimed is not None and aimed[0] != aimed[1]:
                setattr(copied, prop, aimed[1])
        if getattr(copied, LINKED_FILE, ""):
            set_linked_file(copied, _linked_file(source))
        if components.is_component(copied) or bodies.is_body(copied):
            if copied.Label != source.Label:
                copied.Label = source.Label  # (Body1 in every component, as in Fusion)
        outer = copied.getParentGeoFeatureGroup()
        if outer is None or outer.Name not in names:
            if outer is not None and outer is not component:
                outer.removeObject(copied)
            if outer is not component:
                component.addObject(copied)
    own_ids(doc, copies, IN_PLACE_MARK + component.Name)
    _same_order(sources, copies, other)
    return names


def _same_order(sources, copies, other):
    """The copies come in the timeline as their originals do there (FreeCAD copies what is used
    first: the order of the steps of several bodies was lost, and a Move of two bodies pasted as new
    stood before the second body was made: "Box2 has nothing to move yet", it could not be edited)."""
    from . import timeline_ops

    twin = {s.Name: c for s, c in zip(sources, copies)}
    order = [twin[n] for n in timeline_ops.step_order(other) if n in twin]
    for obj, key in zip(order, sorted(o.ID for o in order)):
        if timeline_ops.RANK in obj.PropertiesList or obj.ID != key:
            bodies.add_prop(obj, "App::PropertyFloat", timeline_ops.RANK, "Fission180")
            setattr(obj, timeline_ops.RANK, float(key))


def labels(doc, other, names):
    """{a copy's label: its original's}, for the formulas that say <<label>>."""
    found = {}
    for name, source in names.items():
        here, there = doc.getObject(name), other.getObject(source)
        if here is not None and there is not None:
            found[here.Label] = there.Label
    return found


def snapshot(doc, other, names):
    """What every copy and its original say now: {original's name: {property: [here, there]}}
    (one digest when both say the same)."""
    said = labels(doc, other, names)
    base = {}
    for name, source in names.items():
        here, there = doc.getObject(name), other.getObject(source)
        if here is None or there is None or here.TypeId in ORIGIN_TYPES:
            continue
        mine, theirs = read(here, names, said), read(there, {}, {})
        base[source] = {
            p: d if theirs.get(p) == d else [d, theirs.get(p, "")] for p, d in mine.items()
        }
    return base


def _then(base, source, prop, side):
    value = base.get(source, {}).get(prop, "")
    return value if isinstance(value, str) else value[side]


# -- what is in the component now ------------------------------------------------------------------
def _origin_names(obj):
    origin = getattr(obj, "Origin", None)
    if origin is None:
        return set()
    return {origin.Name} | {o.Name for o in origin.OriginFeatures}


def inside(component):
    """{name: object} of everything in `component` but its linked copies and its own origin."""
    from . import design_insert

    skip = _origin_names(component)
    for feature in design_insert.copy_features(component):
        body = design_insert.copy_body(feature)
        skip.add(feature.Name)
        if body is not None:
            skip |= {body.Name} | _origin_names(body) | {o.Name for o in body.Group}
    for row in design_insert.linked_rows(component):  # (its copies stand in them)
        skip |= {row.Name} | _origin_names(row)
    found, todo = {}, list(component.Group)
    while todo:
        obj = todo.pop()
        if obj is None or obj.Name in found or obj.Name in skip:
            continue
        found[obj.Name] = obj
        todo += list(getattr(obj, "Group", None) or [])
        todo += list(getattr(obj, "OriginFeatures", None) or [])
        if getattr(obj, "Origin", None) is not None:
            todo.append(obj.Origin)
    # what a command left beside the tree and only these use (a base shape)
    todo = list(found.values())
    while todo:
        for used in todo.pop().OutList:
            if used is None or used.Name in found or used.Name in skip:
                continue
            if _beside(used, found, component):
                found[used.Name] = used
                todo.append(used)
    return found


def _beside(obj, found, component):
    from . import timeline_ops

    if obj is component or obj.Document is not component.Document:
        return False
    if obj.TypeId == "App::VarSet" or obj.TypeId in ORIGIN_TYPES:
        return False
    if components.is_component(obj) or bodies.is_body(obj) or timeline_ops._is_step(obj):
        return False
    if obj.getParentGeoFeatureGroup() is not None:
        return False
    return all(user.Name in found or user is component for user in obj.InList)


def changed(component, names, base):
    """True when something in `component` is not as it was copied in."""
    doc = component.Document
    mine = inside(component)
    if any(doc.getObject(n) is None for n in names):
        return True
    if any(n not in names for n, o in mine.items() if o.TypeId not in ORIGIN_TYPES):
        return True
    for name, source in names.items():
        here = doc.getObject(name)
        now = read(here, names, base.get("", {}))
        if any(not _is_as(_then(base, source, p, 0), here, p, d) for p, d in now.items()):
            return True
    return False


# -- putting the changes back ------------------------------------------------------------------------
class _Writer:
    def __init__(self, component, other, names, base, ours):
        self.component = component
        self.doc = component.Document
        self.other = other
        self.names = dict(names)
        self.base = base
        self.ours = ours  # the file is as this design last left it: nobody else changed it
        self.mine = inside(component)
        self.new = {}  # the name of what was made here -> its copy there
        self.both = []  # (label, property) changed here and there
        self.theirs = False  # something was changed there meanwhile
        self.contexts = {}

    def there(self, obj):
        name = self.names.get(obj.Name)
        return self.other.getObject(name) if name else None

    # -- objects ------------------------------------------------------------------------------
    def bring_new(self):
        """The steps, sketches, bodies... made here, copied into the other design."""
        added = [o for n, o in self.mine.items() if n not in self.names]
        self._parameters_used()
        if not added:
            return
        order = {o.Name: i for i, o in enumerate(App.getDependentObjects(added, 3))}
        added.sort(key=lambda o: order.get(o.Name, 0))
        for source in added:  # (one by one: what each is tied to is written after)
            copied = self.other.copyObject([source], False, True)[0]
            self.names[source.Name] = copied.Name
            self.new[source.Name] = copied

    def _parameters_used(self):
        """A parameter of the design around that a formula here names: the other design gets
        one with the same name and value (its own when it has that name)."""
        from . import parameters

        holder = self.doc.getObject(parameters.core.CONTAINER)
        if holder is None or holder.Name in self.names or holder.Name in self.mine:
            return
        wanted = re.compile(
            r"(?<![\w.])(?:<<%s>>|%s)\.(\w+)" % (re.escape(holder.Label), holder.Name)
        )
        props = []
        for obj in self.mine.values():
            for _path, expr in obj.ExpressionEngine:
                props += [p for p in wanted.findall(expr) if p in holder.PropertiesList]
        for prop in dict.fromkeys(props):
            theirs = self.other.getObject(parameters.core.CONTAINER)
            if theirs is None or prop not in theirs.PropertiesList:
                name = parameters.core.display_name(prop)
                value = getattr(holder, prop)
                unit = parameters.unit_of_parameter(self.doc, name)
                text = str(value) if hasattr(value, "UserString") else repr(value)  # (all its digits, a point)
                parameters.add_user(self.other, name, unit, text)
                log("Edit In Place: the parameter %s goes along" % name)
        if props:
            self.names[holder.Name] = parameters.core.CONTAINER

    def target(self, user, obj, sub=""):
        """What stands for `obj` (used by `user`) in the other design, and `sub` there."""
        if obj is None:
            return None, sub
        if obj.Document is not self.doc:
            return obj, sub  # another design (a linked part inside this one): the same there
        found = self.there(obj)
        if found is not None:
            return found, rename_sub(sub, self.names)
        if obj.Name in _origin_names(self.component):
            return self._root_origin(obj), sub
        if obj is self.component:
            return None, sub
        if components.is_reference(user):
            return None, ""  # (its copy stays as it is: components.ReferenceCopy)
        return self._context(obj, sub)

    def _root_origin(self, obj):
        """The inserted component's own origin is the other design's."""
        for body in self.other.Objects:
            if bodies.is_body(body) and body.getParentGeoFeatureGroup() is None:
                for feature in body.Origin.OriginFeatures:
                    if getattr(feature, "Role", "") == getattr(obj, "Role", None):
                        return feature
        return None

    def _context(self, obj, sub):
        """A fixed copy, where it stands, of something of the design around."""
        import Part

        used, element = obj, sub
        while "." in element:
            first, rest = element.split(".", 1)
            inner = self.doc.getObject(first)
            if inner is None:
                break
            used, element = inner, rest
        if used.Name in self.contexts:
            return self.contexts[used.Name], element
        if used.TypeId == "App::Plane":
            shape = Part.makePlane(200, 200, App.Vector(-100, -100, 0))
        else:
            shape = used.Shape.copy()
            shape.Placement = App.Placement()
        label = "%s (as it was in %s)" % (used.Label, self.doc.Label)  # no-tr (its name in the design)
        found = [o for o in self.other.Objects if getattr(o, "Fission180Role", "") == CONTEXT]
        made = next((o for o in found if o.Label == label), None)
        if made is None:
            made = self.other.addObject("Part::Feature", "Context")
        made.Shape = shape
        made.Placement = (
            self.component.getGlobalPlacement().inverse().multiply(used.getGlobalPlacement())
        )
        made.Label = label
        bodies.add_prop(made, "App::PropertyString", "Fission180Role", "Base")
        made.Fission180Role = CONTEXT
        bodies.hide_from_timeline(made)
        made.Visibility = False
        self.contexts[used.Name] = made
        log("Edit In Place: %s goes along as a fixed copy" % used.Label)
        return made, element

    # -- properties -----------------------------------------------------------------------------
    def _linked(self, user, value):
        """A link's value for the other design."""
        if value is None or isinstance(value, str):
            return value
        if hasattr(value, "TypeId"):
            return self.target(user, value)[0]
        if isinstance(value, tuple) and value and hasattr(value[0], "TypeId"):
            subs = value[1] if len(value) > 1 else ()
            if isinstance(subs, str):
                to, sub = self.target(user, value[0], subs)
                return None if to is None else (to, sub)
            to, out = None, []
            for sub in subs or ("",):
                to, new = self.target(user, value[0], sub)
                out.append(new)
            return None if to is None else (to, out if subs else [])
        if isinstance(value, (list, tuple)):
            made = [self._linked(user, v) for v in value]
            return [m for m in made if m is not None]
        return value

    def write(self, here, there, prop):
        """One property of `here` into its original (or its new copy) `there`."""
        kind = here.getTypeIdOfProperty(prop)
        if prop not in there.PropertiesList:
            there.addProperty(
                kind, prop, here.getGroupOfProperty(prop), here.getDocumentationOfProperty(prop)
            )
            there.setPropertyStatus(prop, here.getPropertyStatus(prop))
        value = getattr(here, prop, None)
        if prop == "Shape":
            there.Shape = here.Shape.copy()
        elif prop in SKETCH and here.isDerivedFrom("Sketcher::SketchObject"):
            blob = here.dumpPropertyContent(prop, Compression=0)
            there.restorePropertyContent(prop, _renamed_xml(blob, self.names))
        elif _is_link(kind):
            setattr(there, prop, self._linked(here, value))
        elif prop == LINKED_FILE:
            set_linked_file(there, _linked_file(here))
        elif isinstance(value, str):
            whole = {self.component.Name: stood.ROOT} if prop == stood.NOTE else {}
            setattr(there, prop, rename_text(prop, value, dict(self.names, **whole) if whole else self.names))
        elif kind == "App::PropertyStringList":
            setattr(there, prop, [rename_text(prop, v, self.names) for v in value])
        elif kind == "App::PropertyMap":
            setattr(there, prop, {k: rename_text(prop, v, self.names) for k, v in value.items()})
        elif prop == "Placement" or isinstance(value, (bool, int, float)):
            setattr(there, prop, value)
        else:
            there.restorePropertyContent(prop, bytes(here.dumpPropertyContent(prop)))

    def write_formulas(self, here, there):
        said = labels(self.doc, self.other, self.names)
        wanted = {p: rename_formula(e, self.names, said) for p, e in here.ExpressionEngine}
        for path, _expr in there.ExpressionEngine:
            if path not in wanted:
                there.setExpression(path, None)
        have = dict(there.ExpressionEngine)
        for path, expr in wanted.items():
            if have.get(path) != expr:
                there.setExpression(path, expr)

    def differing(self, here, there, new):
        """(the properties of `here` that go into `there`, those `there` has too many)."""
        now = read(here, self.names, labels(self.doc, self.other, self.names))
        have = read(there, {}, {})
        found = [p for p, digest in now.items() if digest != have.get(p)]
        if new:
            return [p for p in found if p != "Visibility"], []
        source, wanted = there.Name, []
        for prop in found:
            here_too = not _is_as(_then(self.base, source, prop, 0), here, prop, now[prop])
            there_too = not _is_as(_then(self.base, source, prop, 1), there, prop, have.get(prop, ""))
            if there_too and not self.ours:
                self.theirs = True
                if here_too:
                    self.both.append((there.Label, prop))
            if here_too or (there_too and self.ours):
                wanted.append(prop)
        then = self.base.get(source, {})
        gone = [p for p in then if p not in now and p in there.PropertiesList]
        return wanted, gone

    def write_object(self, here, there):
        """What was changed in `here`, into `there`. True when something was."""
        found, gone = self.differing(here, there, here.Name in self.new)
        for prop in gone:
            there.setExpression(prop, None)
            there.removeProperty(prop)
        if "Group" in found:
            found.remove("Group")  # (write_groups)
        if not found:
            return bool(gone)
        sketch = []
        if here.isDerivedFrom("Sketcher::SketchObject") and any(p in found for p in SKETCH):
            sketch = [p for p in SKETCH if p in here.PropertiesList]
        if sketch:
            for path, _expr in there.ExpressionEngine:
                there.setExpression(path, None)
            there.Constraints = []
            found = [p for p in found if p not in SKETCH and p != "ExpressionEngine"]
            found += ["ExpressionEngine"]
        for prop in sorted(found, key=lambda p: not _is_link(here.getTypeIdOfProperty(p))):
            if prop != "ExpressionEngine":
                self.write(here, there, prop)
        for prop in sketch:
            self.write(here, there, prop)
        if "ExpressionEngine" in found:
            self.write_formulas(here, there)
        return True

    def write_groups(self):
        """What is in which body and component, first: a step is worked out in its body."""
        known = set(self.names.values())
        gone = {s for n, s in self.names.items() if self.doc.getObject(n) is None}
        for name, obj in self.mine.items():
            there = self.there(obj)
            if there is None or "Group" not in obj.PropertiesList or obj.TypeId in ORIGIN_TYPES:
                continue
            wanted = [self.there(o) for o in obj.Group]
            wanted = [o for o in wanted if o is not None]
            if name not in self.new:  # what this design never had, or lost: kept for now
                wanted += [o for o in there.Group if o.Name not in known or o.Name in gone]
            if [o.Name for o in there.Group] != [o.Name for o in wanted]:
                there.Group = wanted

    def remove_gone(self):
        """What was deleted here goes there (with what is tied to it, as Delete there)."""
        for name, source in list(self.names.items()):
            obj = self.other.getObject(source)
            if self.doc.getObject(name) is not None or obj is None:
                continue
            if obj.TypeId in ORIGIN_TYPES:
                continue
            if bodies.is_body(obj):
                bodies.remove_body(obj)
            elif components.is_component(obj):
                components.remove(self.other, obj)
            else:
                self.other.removeObject(source)

    def order(self):
        """A step made (or moved) between others stands between the same ones there."""
        from . import timeline_ops

        steps = [self.names.get(n) for n in timeline_ops.step_order(self.doc) if n in self.mine]
        steps = [n for n in steps if n and self.other.getObject(n) is not None]
        for name, before in reversed(list(zip(steps, steps[1:]))):
            order = timeline_ops.step_order(self.other)
            if name in order and before in order and order.index(name) > order.index(before):
                timeline_ops.rank_before(self.other, self.other.getObject(name), before)


def _bad(doc):
    return {o.Name for o in doc.Objects if not o.isValid()}


def same_shape(a, b):
    """Two bodies' shapes are the same (size, place and number of faces)."""
    if a.isNull() or b.isNull():
        return a.isNull() == b.isNull()
    one, other = shape_box.plain(a), shape_box.plain(b)
    return (
        abs(a.Volume - b.Volume) <= 1e-6 * max(1.0, abs(b.Volume))
        and abs(a.Area - b.Area) <= 1e-6 * max(1.0, b.Area)
        and (one.Center - other.Center).Length <= 1e-5 * max(1.0, other.DiagonalLength)
        and len(a.Faces) == len(b.Faces)
        and shape_print.alike(a, b)
    )


def put_back(component, other, names, base, ours):
    """What was changed in `component` since `snapshot` written into the design `other` (open,
    not saved here). `ours`: its file is as this design left it (else what was changed there
    meanwhile stays). Returns (names, both): the copies' names -> the originals' names now, and
    what was changed on both sides [(label, property)]: the values here were taken.
    RuntimeError when the result there is not what it is here."""
    from . import joints, timeline_ops

    writer = _Writer(component, other, names, base, ours)
    timeline_ops.forget(other.Name)
    timeline_ops.remember_references(other)
    bad_before = _bad(other)
    writer.bring_new()
    writer.write_groups()
    order = [
        o
        for o in App.getDependentObjects(list(writer.mine.values()), 3)
        if o.Name in writer.mine and o.TypeId not in ORIGIN_TYPES and writer.there(o) is not None
    ]
    for attempt in range(2):
        for here in order:
            there = writer.there(here)
            # (one after the other, each worked out before the next: an edge is taken by its
            # number on the step before it as that step is now)
            if writer.write_object(here, there) or "Touched" in there.State:
                there.recompute()
        if attempt == 0:
            writer.remove_gone()
            writer.order()
        timeline_ops.recompute(other)
        wrong = [
            o.Label
            for o in order
            if bodies.is_body(o) and not same_shape(o.Shape, writer.there(o).Shape)
        ]
        if writer.theirs or not wrong:
            break
    here_bad = {writer.names.get(n) for n in _bad(component.Document)}
    bad = [other.getObject(n).Label for n in sorted(_bad(other) - bad_before - here_bad)]
    if bad or (wrong and not writer.theirs):
        raise RuntimeError(tr("{bodies} did not come out the same there", bodies=", ".join(bad or wrong)))
    if joints.joints(other):  # (a part that grew: what is joined to it goes along)
        joints.follow_geometry(other)
    kept = {
        n: s
        for n, s in writer.names.items()
        if n in writer.mine and other.getObject(s) is not None
    }
    return kept, writer.both
