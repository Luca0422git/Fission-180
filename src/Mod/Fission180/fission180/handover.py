# SPDX-License-Identifier: LGPL-2.1-or-later
"""An original component deleted while occurrences of it remain: an occurrence takes over
the whole definition (instances.hand_over calls this; no Qt).

Fusion keeps a component while one of its occurrences remains, whole: deleting one
occurrence leaves the others with the component's bodies, features, sketches and joints.
In Fission 180 the original holds the definition (the bodies with their steps) and every
occurrence repeats its solids (instances.py: copy bodies). Until 0.1.0-beta.4.5.0 the
occurrence that took over only kept the solids it showed (a frozen base: the timeline steps,
sketches, Hardware steps and the joints made inside the component went with the original).

Now the definition moves into the occurrence that takes over (the heir):

  - joints, helpers, grounds, rigid groups and contact sets that tied the deleted occurrence
    to the rest of the design go (Fusion deletes them with it); the joints made between parts
    inside the component (a hinge inside a subassembly) stay;
  - the original's bodies (with every step, sketch and Hardware step in them), its nested
    components and anything else in it (base shapes, datums) move into the heir, each where
    the heir's copy of it stood (a nested component moved on its own in the heir keeps that
    move); sketches attached to the original's origin planes take the heir's;
  - what was tied to the heir's copies (its joints, grounds, rigid groups, a nut put onto a
    copied screw) is tied to the moved bodies and components instead, where they are;
  - the heir's copy bodies go; the other occurrences repeat the heir; the heir keeps the
    original's properties (description, part number, look, file) and, once the original is
    gone, its name (instances.crown);
  - a Hardware part's own record follows: the heir's place becomes its first place (or none
    when the heir was a copy made by Copy / Paste or Duplicate With Joints).

All in the caller's undo step (components.remove): one undo brings back the original and the
heir as they were.
"""

import FreeCAD as App

from . import bodies, components, log, warn

# properties of a component that belong to the occurrence, not to its definition
OCCURRENCE_PROPS = (
    "Fission180InstanceOf",
    "Fission180Pattern",
    "Fission180Index",
    "Fission180Nested",
    "Fission180NestedOf",
    "Fission180Timeline",
    "Fission180Rank",
    "Fission180Selectable",
    "Fission180Type",
    "Fission180Partdown",  # (the place in the file that this one stands for: partdown/store.py)
)


def _alive(obj):
    return components.alive(obj)


def _subtree(root):
    """The components and bodies in `root` (at any depth), `root` included."""
    found = {root.Name: root}
    for obj in root.OutListRecursive:
        try:
            if obj.TypeId in ("App::Part", "PartDesign::Body") and components.is_inside(obj, root):
                found[obj.Name] = obj
        except Exception:
            continue
    return found


def stand_ins(heir):
    """{name of the heir's copy body, its first step or copy step, or nested holder: the
    original's body / body Tip / nested component it stands for}."""
    from . import instances, mesh_copies

    found = {}
    for feature, body in instances.copy_features(heir):
        src = instances._link(feature, "Source")
        if src is None:
            continue
        found[feature.Name] = src.Tip if getattr(src, "Tip", None) is not None else src
        if body is not None:
            found[body.Name] = src
            for step in body.Group:
                if step.TypeId == "PartDesign::FeatureBase":
                    found[step.Name] = src.Tip if src.Tip is not None else src
    for copy in mesh_copies.copies_of(heir):
        if copy.Source is not None:
            found[copy.Name] = copy.Source
    for holder in instances.nested_holders(heir):
        comp = instances._link(holder, instances.NESTED_OF)
        if comp is not None:
            found[holder.Name] = comp
    return found


# -- ties to the rest of the design ----------------------------------------------------------------
def _ref_parts(obj):
    out = []
    for prop in ("Reference1", "Reference2"):
        ref = getattr(obj, prop, None)
        out.append(ref[0] if ref else None)
    return out


def _tied_objects(doc):
    """Joints and their helpers (everything with two references)."""
    from . import joints

    return [o for o in doc.Objects if joints.is_joint(o) or joints.is_helper(o)]


def drop_ties(doc, inside):
    """Delete the joints, helpers, grounds and rigid-group / contact-set memberships that
    tie a part in `inside` (names) to a part outside it; joints between two parts inside
    stay. Returns the names removed."""
    from . import joints

    doomed = []
    for obj in _tied_objects(doc):
        a, b = _ref_parts(obj)
        ina = a is not None and a.Name in inside
        inb = b is not None and b.Name in inside
        if ina != inb and obj not in doomed:
            doomed.append(obj)
            doomed.extend(h for h in joints.helpers_of(obj) if h not in doomed)
    for ground in joints.grounds(doc):
        part = getattr(ground, "ObjectToGround", None)
        if part is not None and part.Name in inside:
            doomed.append(ground)
    for group in list(joints.rigid_groups(doc)) + list(joints.contact_sets(doc)):
        members = [m for m in (group.Members or []) if m is not None]
        if not any(m.Name in inside for m in members):
            continue
        if all(m.Name in inside for m in members):
            continue  # inside the component: it goes with it
        left = [m for m in members if m.Name not in inside]
        if len(left) < 2:
            doomed.append(group)
            doomed.extend(h for h in joints.helpers_of(group) if h not in doomed)
        else:
            group.Members = left
    doomed.extend(joints.links_of_joints(doc, doomed))
    names = []
    for obj in doomed:
        try:
            if doc.getObject(obj.Name) is not None:
                names.append(obj.Name)
                doc.removeObject(obj.Name)
        except Exception as exc:
            warn("hand-over: %s not removed (%s)" % (getattr(obj, "Label", "?"), exc))
    return names


def _ref_sides(obj):
    """[(index, ref)] of a joint's references."""
    out = []
    for index, prop in ((0, "Reference1"), (1, "Reference2")):
        ref = getattr(obj, prop, None)
        if ref:
            out.append((index, ref))
    return out


def plan_ties(doc, mapping, heir_tree):
    """What has to be tied to the moved bodies instead of the heir's copies, worked out
    before anything moves: [(joint, index, part to keep or its stand-in name, owner's
    stand-in name, element, global frame of the joint origin, global X of the heading)]."""
    from . import joints

    todo = []
    for obj in _tied_objects(doc):
        for index, ref in _ref_sides(obj):
            part = ref[0]
            owner = joints.shape_owner(ref)
            if part is None or part.Name not in heir_tree:
                continue
            if (owner is None or owner.Name not in mapping) and part.Name not in mapping:
                continue
            element = joints.element_name(ref[1][0]) if len(ref) > 1 and ref[1] else ""
            try:
                frame = joints.jcs_global(obj, index)
            except Exception:
                frame = None
            key = joints.PROPS["snap1" if index == 0 else "snap2"]
            record = joints._json(obj, key)
            x_global = None
            if record.get("x"):
                try:
                    x_global = joints.global_of(ref).Rotation.multVec(App.Vector(*record["x"]))
                except Exception:
                    x_global = None
            todo.append(
                (
                    obj,
                    index,
                    part.Name,
                    owner.Name if owner is not None else "",
                    element,
                    frame,
                    x_global,
                )
            )
    return todo


def _carry_record(record, move):
    """A joint side's memory of its place (the snap, its hole, what its element looked like) is
    in the old body's coordinates: taken into the new body's when that stands elsewhere in
    its component, or the joint looked for its hole where the old body had it."""
    if _same_place(move, App.Placement(), 1e-7):
        return
    if record.get("p"):
        record["p"] = list(move.multVec(App.Vector(*record["p"])))
    if record.get("z"):
        record["z"] = list(move.Rotation.multVec(App.Vector(*record["z"])))
    if record.get("loop"):
        from . import hole_snaps

        record["loop"] = dict(record["loop"], **{
            k: list(v) for k, v in hole_snaps._moved_loop(record["loop"], move).items()
            if k in ("c", "n")
        })
    record.pop("sigs", None)  # (taken again at the next rebuild)


def retie(doc, todo, mapping):
    """Tie the planned joint sides to the moved bodies (their elements by the same names:
    a copy's solid is the original's), keeping where each joint origin is."""
    from . import joints

    changed = set()
    # (a joint between the occurrence that goes and the heir went with the first: drop_ties)
    todo = [entry for entry in todo if _alive(entry[0])]
    # (where each side's joint origin stood on the old body, before a reference changes)
    stood = [App.Placement(t[0].Placement1 if t[1] == 0 else t[0].Placement2) for t in todo]
    for entry, own in zip(todo, stood):
        obj, index, part_name, owner_name, element, frame, x_global = entry
        part = mapping.get(part_name) or doc.getObject(part_name)
        owner = mapping.get(owner_name) or doc.getObject(owner_name)
        if part is None or owner is None:
            continue
        if bodies.is_body(owner) and not components.is_component(part):
            part = owner
        ref = joints.reference(part, owner, element)
        prop = "Reference1" if index == 0 else "Reference2"
        setattr(obj, prop, ref)
        key = joints.PROPS["snap1" if index == 0 else "snap2"]
        record = joints._json(obj, key)
        try:
            here = joints.global_of(ref)
            if record.get("kind") == "asbuilt" and frame is not None:
                record["local"] = joints._plc_list(here.inverse() * frame)
                record["frame"] = joints._plc_list(frame)
            if x_global is not None and record.get("x"):
                x = here.Rotation.inverted().multVec(x_global)
                record["x"] = [x.x, x.y, x.z]
            if frame is not None:
                _carry_record(record, here.inverse() * frame * own.inverse())
            joints._set_json(obj, key, record)
        except Exception as exc:
            warn("hand-over: %s keeps its joint origin as stored (%s)" % (obj.Label, exc))
        changed.add(obj.Name)
    for name in changed:
        obj = doc.getObject(name)
        try:
            joints.refresh_placements(obj)
        except Exception as exc:
            warn("hand-over: %s (%s)" % (obj.Label, exc))
    return sorted(changed)


def retie_members(doc, mapping):
    """Grounds, rigid groups and contact sets on the heir's nested holders: on the nested
    components that move in instead."""
    from . import joints

    for ground in joints.grounds(doc):
        part = getattr(ground, "ObjectToGround", None)
        if (
            part is not None
            and part.Name in mapping
            and components.is_component(mapping[part.Name])
        ):
            ground.ObjectToGround = mapping[part.Name]
    for group in list(joints.rigid_groups(doc)) + list(joints.contact_sets(doc)):
        members = list(group.Members or [])
        new = [mapping.get(m.Name, m) if m is not None else m for m in members]
        if any(a is not b for a, b in zip(new, members)):
            group.Members = new


# -- the move --------------------------------------------------------------------------------------
def _origin_features(part):
    origin = getattr(part, "Origin", None)
    found = {}
    for feature in getattr(origin, "OriginFeatures", []) or []:
        found[feature.Name] = feature
    return origin, found


def _role(feature):
    return getattr(feature, "Role", "")


def move_definition(source, heir):
    """Move everything in `source` (but its origin) into `heir`, each where the heir's copy
    of it stood. Sketches attached to the source's origin planes take the heir's."""
    from . import instances

    holders = {}
    for holder in instances.nested_holders(heir):
        comp = instances._link(holder, instances.NESTED_OF)
        if comp is not None:
            holders[comp.Name] = holder
    origin, planes = _origin_features(source)
    _heir_origin, heir_planes = _origin_features(heir)
    by_role = {_role(f): f for f in heir_planes.values()}
    moving = [o for o in list(source.Group) if o is not origin and o.Name not in planes]
    for obj in moving:
        if instances.is_copy_feature(obj):
            continue
        extra = None
        holder = holders.get(obj.Name)
        if holder is not None and not holder.Placement.isIdentity():
            extra = App.Placement(holder.Placement)  # moved on its own in the heir
        source.removeObject(obj)
        heir.addObject(obj)
        if extra is not None and hasattr(obj, "Placement"):
            obj.Placement = extra.multiply(obj.Placement)
        try:
            components._carry_decals(obj)
        except Exception:
            pass
    if planes:
        for obj in heir.OutListRecursive:
            support = getattr(obj, "AttachmentSupport", None)
            if not support:
                continue
            try:
                new, hit = [], False
                for target, subs in support:
                    if target is not None and target.Name in planes:
                        twin = by_role.get(_role(target))
                        if twin is not None:
                            target, hit = twin, True
                    new.append((target, subs))
                if hit:
                    obj.AttachmentSupport = new
            except Exception as exc:
                warn("hand-over: %s stays attached as it was (%s)" % (obj.Label, exc))
    return moving


def drop_copies(heir):
    """The heir's copy bodies, copy steps and nested holders (the original's bodies and
    components are in it now)."""
    from . import instances, mesh_copies

    doc = heir.Document
    pairs = instances.copy_features(heir)
    for copy in mesh_copies.copies_of(heir):
        doc.removeObject(copy.Name)
    for feature, body in pairs:
        if body is not None and bodies.alive(body):
            bodies.remove_body(body)
        if _alive(feature) and doc.getObject(feature.Name) is not None:
            doc.removeObject(feature.Name)
    for holder in instances.nested_holders(heir):  # deepest first
        if doc.getObject(holder.Name) is not None:
            left = [o for o in holder.Group if doc.getObject(o.Name) is not None]
            for obj in left:  # (a holder's own origin)
                try:
                    if obj.TypeId == "App::Origin":
                        continue
                    holder.removeObject(obj)
                    heir.addObject(obj)
                except Exception:
                    pass
            doc.removeObject(holder.Name)


def keep_definition_props(source, heir):
    """The original's own properties (description, part number, look, material, file...) on
    the heir: the component is the same one."""
    try:
        heir.Label2 = source.Label2
    except Exception:
        pass
    for name in source.PropertiesList:
        if name in OCCURRENCE_PROPS or not name.startswith("Fission180"):
            continue
        try:
            kind = source.getTypeIdOfProperty(name)
            if name not in heir.PropertiesList:
                group = source.getGroupOfProperty(name) or "Fission180"
                heir.addProperty(kind, name, group, source.getDocumentationOfProperty(name))
            setattr(heir, name, getattr(source, name))
        except Exception as exc:
            warn("hand-over: %s not carried over (%s)" % (name, exc))


def repoint_hardware(doc, mapping, source, heir):
    """Hardware parts: a place clicked on one of the heir's copies (a nut put onto a copied
    screw) is on the moved body now; the record of a part whose own component the heir now
    is: the heir's place is its first place."""
    from . import hardware

    for step in hardware.steps(doc):
        meta = hardware.load_meta(step)
        changed = False
        for record in [meta.get("pick")] + list(meta.get("more", [])):
            if not record:
                continue
            target = mapping.get(record.get("object") or "")
            if target is not None:
                record["object"] = target.Name
                changed = True
        if hardware.component_of(step) is heir:
            more = list(meta.get("more", []))
            mine = [r for r in more if r.get("part") == heir.Name]
            if mine:
                first = mine[0]
                meta["pick"] = {k: first.get(k) for k in ("object", "sub", "point")}
                meta["hole"] = first.get("hole")
                meta["more"] = [r for r in more if r is not first]
            else:
                meta["pick"] = None  # a copy's place: where it stands (as put in at the origin)
                meta["hole"] = None  # the original's hole stays, a Hole step of its own
            meta["joints"] = [r for r in meta.get("joints", []) if r.get("part") != source.Name]
            changed = True
        if changed:
            hardware._save_meta(step, meta)


LINK_LISTS = (
    "App::PropertyLinkList",
    "App::PropertyLinkListGlobal",
    "App::PropertyLinkListChild",
    "App::PropertyLinkListHidden",
)
LINKS = ("App::PropertyLink", "App::PropertyLinkGlobal", "App::PropertyLinkChild")


def _same_place(a, b, tol=1e-9):
    return (a.Base - b.Base).Length <= tol and a.Rotation.isSame(b.Rotation, tol)


def origin_twins(doc, source, heir):
    """{name of an origin plane or axis of `source`: another origin's of the same role at
    the very same place in the design (the design's own, a root body's, a component's at
    the origin)}. Never an occurrence's (placed by what it repeats) nor the heir's (it can
    be moved later). Those without one get a stand-in datum (relink_origin)."""
    _origin, planes = _origin_features(source)
    if not planes:
        return {}
    _heir_origin, _heir_planes = _origin_features(heir)
    from . import instances

    others = []
    for origin in doc.Objects:
        if origin.TypeId != "App::Origin" or origin in (_origin, _heir_origin):
            continue
        owner = next((o for o in origin.InList if getattr(o, "Origin", None) is origin), None)
        if owner is not None and instances.is_instance(owner):
            continue  # an occurrence's origin is placed by what it repeats: no stand-in
        others += list(getattr(origin, "OriginFeatures", []) or [])
    twins = {}
    for name, feature in planes.items():
        try:
            here = feature.getGlobalPlacement()
            exact = [
                f
                for f in others
                if _role(f) == _role(feature) and _same_place(f.getGlobalPlacement(), here)
            ]
        except Exception:
            continue
        if exact:
            twins[name] = exact[0]
    return twins


STAND_IN_TYPES = {
    "App::Line": "Part::DatumLine",
    "App::Plane": "Part::DatumPlane",
    "App::Point": "Part::DatumPoint",
}


def stand_in(doc, feature, source):
    """A hidden construction datum at exactly where `feature` (an origin axis, plane or point
    of `source`, which goes) stands in the design: what was made on it stays put (a circular
    pattern about the original's own axis: its copies never move)."""
    from . import pattern

    kind = STAND_IN_TYPES.get(feature.TypeId)
    if kind is None:
        return None
    here = feature.getGlobalPlacement()
    datum = doc.addObject(kind, "StandIn")
    try:
        datum.MapMode = "Deactivated"
    except Exception:
        pass
    if kind == "Part::DatumLine":
        # an origin axis runs along its placement's X, a datum line along its Z
        along = here.Rotation.multVec(App.Vector(1, 0, 0))
        datum.Placement = App.Placement(here.Base, App.Rotation(App.Vector(0, 0, 1), along))
    elif kind == "Part::DatumPlane":
        datum.Placement = App.Placement(here)  # both: the normal is the placement's Z
    else:
        datum.Placement = App.Placement(here.Base, App.Rotation())
    role = _role(feature)
    datum.Label = "%s of %s" % (pattern.ORIGIN_NAMES.get(role, role or feature.Label), source.Label)
    if App.GuiUp:
        try:
            datum.ViewObject.Visibility = False
        except Exception:
            pass
    return datum


def _before(datum, steps):
    """Put `datum` right before the first of `steps` in the timeline."""
    try:
        from . import timeline_ops

        keys = [timeline_ops._key(s) for s in steps]
        if keys:
            timeline_ops._add_prop(datum, "App::PropertyFloat", timeline_ops.RANK, "Order")
            setattr(datum, timeline_ops.RANK, min(keys) - 0.25)
    except Exception as exc:
        warn("hand-over: %s stays at the end of the timeline (%s)" % (datum.Label, exc))


LINK_TYPES = (
    "App::PropertyLink",
    "App::PropertyLinkGlobal",
    "App::PropertyLinkChild",
    "App::PropertyLinkHidden",
)
SUB_TYPES = (
    "App::PropertyLinkSub",
    "App::PropertyLinkSubGlobal",
    "App::PropertyLinkSubChild",
    "App::PropertyLinkSubHidden",
)
SUB_LIST_TYPES = (
    "App::PropertyLinkSubList",
    "App::PropertyLinkSubListGlobal",
    "App::PropertyLinkSubListChild",
    "App::PropertyLinkSubListHidden",
)


def _within(doc, part):
    """Names of the objects inside `part` (its components, bodies and their steps)."""
    found = set()
    for obj in doc.Objects:
        try:
            home = components.component_of(obj)
            if home is not None and (home is part or components.is_inside(home, part)):
                found.add(obj.Name)
        except Exception:
            continue
    return found


def relink_origin(doc, source, heir, skip=()):
    """Every link to an origin plane or axis of `source` (a pattern's Direction, a datum
    attached to it) goes to its twin (origin_twins): the source's origin goes with it.
    Objects in `skip` (names: what moved into the heir, already re-attached) are left."""
    twins = origin_twins(doc, source, heir)
    _origin, planes = _origin_features(source)
    if not planes:
        return 0
    leaving = _within(doc, source)
    made = {}  # an origin feature's name -> its stand-in datum
    owners = {}  # a stand-in's name -> the steps that use it

    def target(value):
        if value is None:
            return None
        if value.Name in twins:
            return twins[value.Name]
        if value.Name not in planes:
            return None
        datum = made.get(value.Name)
        if datum is None:
            datum = made[value.Name] = stand_in(doc, planes[value.Name], source)
        if datum is not None:
            owners.setdefault(datum.Name, []).append(obj)
        return datum

    count = 0
    for obj in list(doc.Objects):
        if obj.Name in skip or obj.Name in planes or obj.TypeId == "App::Origin":
            continue  # (an origin's own list of planes is never re-linked)
        if obj.Name in leaving or any(obj is d for d in made.values()):
            continue
        for name in obj.PropertiesList:
            try:
                kind = obj.getTypeIdOfProperty(name)
                value = getattr(obj, name)
                new = None
                if kind in LINK_TYPES and value is not None and value.Name in planes:
                    new = target(value)
                elif kind in SUB_TYPES and value and value[0] is not None:
                    if value[0].Name in planes:
                        found = target(value[0])
                        new = (found, value[1]) if found is not None else None
                elif kind in LINK_LISTS and value:
                    if any(v is not None and v.Name in planes for v in value):
                        new = [
                            (target(v) or v) if v is not None and v.Name in planes else v
                            for v in value
                        ]
                elif kind in SUB_LIST_TYPES and value:
                    if any(v[0] is not None and v[0].Name in planes for v in value):
                        new = [
                            ((target(v[0]) or v[0]) if v[0].Name in planes else v[0], v[1])
                            for v in value
                        ]
                if new is not None:
                    setattr(obj, name, new)
                    count += 1
            except Exception as exc:
                warn("hand-over: %s %s keeps its link (%s)" % (obj.Label, name, exc))
    from . import component_pattern

    for datum in made.values():
        if datum is None:
            continue
        users = owners.get(datum.Name, [])
        for user in users:
            if component_pattern.is_component_pattern(user):
                component_pattern.own_stand_in(user, datum)
        _before(datum, users)
    if count:
        log(
            "hand-over: %d links to %s's origin moved (%d stand-ins made)"
            % (count, source.Label, len([d for d in made.values() if d is not None]))
        )
    return count


def relink(doc, mapping, skip=()):
    """Every link to an object in `mapping` (a name -> what stands for it now; the same solid,
    so the same element names) goes to that one: a sketch on its face, a projection, an
    interference check, a drawing. Not joints (retie) nor objects in `skip` (names)."""
    from . import joints

    def one(value):
        if value is None or value.Document is not doc:  # (an XLink into another design)
            return None
        return mapping.get(value.Name)

    count = 0
    for obj in list(doc.Objects):
        if obj.Name in skip or obj.TypeId in ("App::Part", "App::Origin"):
            continue
        if joints.is_joint(obj) or joints.is_helper(obj):
            continue
        for name in obj.PropertiesList:
            try:
                kind = obj.getTypeIdOfProperty(name)
                if not kind.startswith(("App::PropertyLink", "App::PropertyXLink")):
                    continue
                value = getattr(obj, name)
                if not value:
                    continue
                new = None
                if kind in LINK_TYPES + ("App::PropertyXLink",):
                    new = one(value)
                elif kind in SUB_TYPES + ("App::PropertyXLinkSub",):
                    found = one(value[0])
                    new = (found, value[1]) if found is not None else None
                elif kind in LINK_LISTS + ("App::PropertyXLinkList",):
                    if any(one(v) is not None for v in value):
                        new = [one(v) or v for v in value]
                elif kind in SUB_LIST_TYPES + ("App::PropertyXLinkSubList",):
                    if any(one(v[0]) is not None for v in value):
                        new = [(one(v[0]) or v[0], v[1]) for v in value]
                if new is not None:
                    if name == "Source" and components.is_reference(obj):
                        # it keeps where the old body stood: the new one can stand elsewhere
                        # in its component (its solid is the same, its own zero is not)
                        old, now = (bodies.body_of(v) or v for v in (value[0], new[0]))
                        frame = getattr(obj, components.REF_FRAME)
                        setattr(
                            obj,
                            components.REF_FRAME,
                            frame
                            * old.getGlobalPlacement().inverse()
                            * now.getGlobalPlacement(),
                        )
                    setattr(obj, name, new)
                    count += 1
            except Exception as exc:
                warn("%s: %s keeps its link (%s)" % (obj.Label, name, exc))
    return count


def relink_drawings(doc, mapping):
    """Drawing views (and pages) that show the deleted occurrence or the heir's copies show
    the heir and the moved-in bodies instead (a view of what goes would come out blank)."""
    count = 0
    for obj in doc.Objects:
        if not obj.TypeId.startswith("TechDraw::"):
            continue
        for name in obj.PropertiesList:
            try:
                kind = obj.getTypeIdOfProperty(name)
                if kind in LINK_LISTS:
                    values = list(getattr(obj, name) or [])
                    new = []
                    for v in values:
                        target = mapping.get(v.Name) if v is not None else None
                        target = target if target is not None else v
                        if target not in new:
                            new.append(target)
                    if [getattr(v, "Name", None) for v in new] != [
                        getattr(v, "Name", None) for v in values
                    ]:
                        setattr(obj, name, new)
                        count += 1
                elif kind in LINKS:
                    value = getattr(obj, name)
                    if value is not None and value.Name in mapping:
                        setattr(obj, name, mapping[value.Name])
                        count += 1
            except Exception as exc:
                warn("hand-over: %s %s (%s)" % (obj.Label, name, exc))
    if count:
        log("hand-over: %d drawing links follow the component" % count)
    return count


def preferred(source, others):
    """The occurrences in the order they take over: a Hardware part's further places first
    (its record names them), then the others."""
    try:
        from . import hardware

        named = []
        for body in components.bodies_in(source.Document, source):
            for step in body.Group:
                if hardware.is_hardware(step):
                    named += [r.get("part") for r in hardware.load_meta(step).get("more", [])]
        order = {name: i for i, name in enumerate(named) if name}
        return sorted(others, key=lambda p: (order.get(p.Name, len(order)), p.ID))
    except Exception:
        return list(others)


def take_over(source, heir, place=None):
    """Hand `source`'s definition over to `heir` (see the module text). The caller holds the
    undo step and deletes `source` (empty but for its origin) afterwards."""
    from . import instances

    doc = source.Document
    inside = _subtree(source)
    mapping = stand_ins(heir)
    heir_tree = set(_subtree(heir))
    for feature, _body in instances.copy_features(heir):  # the copies show the latest solids
        try:
            if "Touched" in feature.State or feature.Shape.isNull():
                feature.recompute()
        except Exception:
            pass
    todo = plan_ties(doc, mapping, heir_tree)
    dropped = drop_ties(doc, inside)
    if place is not None:
        heir.Placement = place  # (a pattern's copy: where its copy stood)
    moved = move_definition(source, heir)
    retied = retie(doc, todo, mapping)
    retie_members(doc, mapping)
    repoint_hardware(doc, mapping, source, heir)
    relink_drawings(doc, dict(mapping, **{source.Name: heir}))
    relink_origin(doc, source, heir, skip=_within(doc, heir))
    drop_copies(heir)
    keep_definition_props(source, heir)
    log(
        "%s takes over %s: %d objects moved in, %d ties dropped, %d joints moved over"
        % (heir.Label, source.Label, len(moved), len(dropped), len(retied))
    )
    return moved
