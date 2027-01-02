# SPDX-License-Identifier: LGPL-2.1-or-later
"""Linked instances of a component and independent copies (Fusion's Copy / Paste / Paste New,
the copies of Move's Create Copy and of a pattern of components). No Qt.

Fusion: "Copy, then Paste: the new component is linked to the original component as an
identical duplicate" (editing one changes all; the browser names them "Bracket:1",
"Bracket:2"); Paste New makes an independent component with its own features.

How an instance is built on FreeCAD (so every other Fission 180 tool sees an ordinary component:
the browser, joints, export, measure, drawings, interference):

- An instance is an ``App::Part`` (a component) with ``Fission180InstanceOf`` linking the
  component it repeats (its *source*), labelled "<source>:<n>". It carries its own
  Placement: it is moved like any component.
- For every body of the source (nested components' bodies too) it holds a *copy body*
  whose first step is an ``InstanceCopy`` feature (inside the instance part, hidden from
  the timeline) that copies the source body's solid. So a change to the source (a new
  fillet, a changed extrude, a moved source body) shows in every instance at the next
  recompute, and the instance cannot be edited on its own (Fusion edits the component,
  i.e. all its occurrences: activating an instance activates its source).
- A pattern of components (component_pattern.py) makes instances whose copies are placed
  by the pattern (``Pattern`` + ``Index`` on the copy feature): they follow the pattern
  step's movements instead of their own Placement.
- ``sync(doc)`` adds a copy body when the source gets a new body and removes copies whose
  source body is gone; the labels follow the source's name. It runs after recomputes (a
  watch installed by the workbench) and after every instance operation.
- Deleting the original keeps the component in its other occurrences, whole (Fusion: a
  component lives while one occurrence remains): the first one that stays takes over the
  definition (``hand_over``, called by components.remove; handover.py): the original's
  bodies with their steps, its nested components and the joints inside it move into it,
  where its copies stood, the others repeat it, and it takes the original's name,
  properties and file.

Paste New copies the source component with every object in it (``doc.copyObject``): an
independent component named "<source> (1)".
"""

import contextlib

import FreeCAD as App

from . import bodies, components, log, made_bodies, warn
from . import components_core as core
from .i18n import tr, trn

INSTANCE_OF = "Fission180InstanceOf"  # on an instance part: the component it repeats
PATTERN = "Fission180Pattern"  # on a pattern's instance part: the pattern step
INDEX = "Fission180Index"  # which copy of the pattern (0 = the first copy)
NESTED = "Fission180Nested"  # on an instance part: it keeps the source's nested components
NESTED_OF = "Fission180NestedOf"  # on a component inside an instance: the one it stands for
COPY_TYPE = "InstanceCopy"
COPY_OBJECT = "Part::FeaturePython"


# -- reading ---------------------------------------------------------------------------------------
def _link(obj, prop):
    try:
        value = getattr(obj, prop, None)
    except Exception:
        return None
    return value if components.alive(value) else None


def is_instance(part):
    """True for an instance part (Paste, Create Copy or a pattern's copy)."""
    return components.is_component(part) and INSTANCE_OF in getattr(part, "PropertiesList", [])


def source_of(part):
    """The component an instance repeats (an instance of an instance: the first source);
    None when the source was deleted or `part` is no instance."""
    seen = 0
    current = part
    while is_instance(current) and seen < 20:
        seen += 1
        nxt = _link(current, INSTANCE_OF)
        if nxt is None:
            return None
        current = nxt
    return current if current is not part else None


def definition(part):
    """The component that holds the real features for `part`: its source for an instance,
    else the part itself."""
    if is_instance(part):
        return source_of(part)
    return part if components.is_component(part) else None


def repeated(part):
    """`definition`, also for a part inside a copied subassembly: a copy of that part is one
    more copy of the original part, as in Fusion (not a copy of a copy)."""
    for _depth in range(20):
        if not is_nested_holder(part):
            break
        part = nested_source(part)
    return definition(part) if part is not None else None


def instances_of(source):
    """Every instance of a component, in the order they were made."""
    if source is None or is_instance(source):
        return []  # (what a copy repeats is the first original: source_of)
    # Through the links to it, not by asking every component of the design: that is asked for
    # each component after every change (200 components: 0.25 s, four times that for 400).
    found, todo = {}, [source]
    while todo:
        current = todo.pop()
        for user in current.InList:
            if user.Name in found or not is_instance(user):
                continue
            if _link(user, INSTANCE_OF) is current:
                found[user.Name] = user
                todo.append(user)
    return sorted(found.values(), key=lambda o: o.ID)


ACROSS = "Fission180MirrorAcross"  # a mirrored linked copy: the way its mirror plane looks


def own_mirror(part):
    """The way the mirror plane looks of a linked copy that is the other hand of its original (a plane
    through the component's own origin), or None. Unlike a copy of a Mirror step such a component stands
    where it is put and can be joined: a design where the left part has a joint of its own."""
    across = getattr(part, ACROSS, None)
    return App.Vector(across) if across is not None and across.Length > 0.5 else None


def is_mirrored(part):
    """True for the copy a Mirror of components made: a component of its own in name (the
    other hand of the part, "Bracket (Mirror)"), not a numbered occurrence of the original
    (wave 7, components-2; it was "Bracket:2" and made the original "Bracket:1")."""
    if own_mirror(part) is not None:
        return True
    pattern = pattern_of(part)
    if pattern is None:
        return False
    try:
        from . import pattern as patterns

        return patterns.kind_of(pattern) == "mirror"
    except Exception:
        return False


NUMBER_PROP = "Fission180PartNumber"  # a Part Number typed in Properties (properties_ui)


def typed_number(part):
    """The Part Number typed in Properties for a component ("" when none)."""
    try:
        return (getattr(part, NUMBER_PROP, "") or "").strip()
    except Exception:
        return ""


def mirror_around(part):
    """The mirrored copy `part` is, or that holds it (a row inside a mirrored copy of a
    subassembly), else None."""
    if part is None:
        return None
    if is_mirrored(part):
        return part
    around = instance_around(part)
    return around if around is not None and is_mirrored(around) else None


def default_part_number(part):
    """A component's Part Number while none is typed in Properties: its name (Fusion starts
    a part number as the name); a mirrored component's: core.mirror_part_number."""
    if is_mirrored(part):
        source = source_of(part)
        return core.mirror_part_number(
            part.Label, part_number(source) if source is not None else None
        )
    if is_nested_holder(part) and mirror_around(part) is not None:
        nested = nested_source(part)
        return part_number(nested) + core.MIRROR_TAG if nested is not None else part.Label
    from . import hardware

    return hardware.catalogue_name(part) or part.Label


def part_number(part, inside=None):
    """The Part Number of a component wherever part numbers show (a drawing's parts list
    and its CSV, Properties):

      - an occurrence ("Screw:2": Paste, a pattern, Insert again) and a row inside a copy
        of a subassembly: the original's (the same part); an occurrence whose original was
        deleted: its name without the occurrence number;
      - a mirrored component: a part of its own (core.mirror_part_number); a row inside a
        mirrored copy of a subassembly: the original's part's number with " (Mirror)";
      - any other component: the one typed in Properties, else its name.

    ``inside``: the copy whose body is counted as ``part`` (drawing.components_of counts a
    body of a copy as the original's nested component): inside a mirrored copy that part
    is mirrored too."""
    mirror = mirror_around(inside) if inside is not None else None
    if mirror is None:
        mirror = mirror_around(part)
    if mirror is not None and mirror is not part:
        # (a row of a mirrored copy keeps a Part Number typed on it in Properties)
        for row in (inside, part):
            if row is not None and is_nested_holder(row) and typed_number(row):
                return typed_number(row)
        original = nested_source(part) if is_nested_holder(part) else part
        if original is None:
            return part.Label
        return part_number(original) + core.MIRROR_TAG
    if mirror is part:
        return typed_number(part) or default_part_number(part)
    if is_nested_holder(part):
        nested = nested_source(part)
        return part_number(nested) if nested is not None else part.Label
    from . import design_insert

    if design_insert.is_linked_row(part) and not typed_number(part):
        # a component of an inserted design: as that design says ("Screw:2" is a Screw)
        shown = design_insert.shown_component(part)
        if shown is not None:
            return part_number(shown)
        base, n = core.split_instance_label(part.Label)
        return base if n is not None and base else part.Label
    if is_instance(part):
        source = source_of(part)
        if source is not None:
            return part_number(source)
        base, n = core.split_instance_label(part.Label)
        if n is not None and base:
            return base
    return typed_number(part) or default_part_number(part)


def occurrences_of(source):
    """The numbered occurrences of a component ("Bracket:2" ...): its instances without
    the mirrored copies."""
    return [p for p in instances_of(source) if not is_mirrored(p)]


def has_instances(part):
    return bool(occurrences_of(part)) if components.is_component(part) else False


def pattern_of(part):
    return _link(part, PATTERN) if is_instance(part) else None


def number(part):
    """The occurrence number shown after the colon (the source is 1)."""
    if not is_instance(part):
        return 1
    return core.split_instance_label(part.Label)[1] or 0


def is_copy_feature(obj):
    return bodies.kind(obj) == COPY_TYPE and isinstance(getattr(obj, "Proxy", None), InstanceCopy)


def copy_features(part):
    """The copy features of an instance part, with their bodies: [(feature, body)]; those
    in the components nested inside it (nested_holders) too."""
    found = []
    for obj in list(getattr(part, "Group", [])):
        if is_copy_feature(obj):
            found.append((obj, copy_body(obj)))
        elif is_nested_holder(obj):
            found += copy_features(obj)
    return found


def follow(doc):
    """Bring the copies up to where their source parts stand now, after parts were moved
    without a recompute (a Motion Study playing, then putting everything back): the copies
    of a subassembly show its joints' positions (Fusion: every occurrence of a component is
    the same), and they lagged one move behind: after OK three of the Robotic Hand's four
    fingers stayed bent (wave 7, replay-f). True when something was recomputed."""
    touched = False
    from . import mesh_copies

    try:
        for part in [o for o in components.of_type(doc, "App::Part") if is_instance(o)]:
            for feature, _body in copy_features(part):
                # Only a copy whose inputs changed since it was last built is built again: one
                # whose inputs are the same would come out the same solid (a Motion Study
                # frame rebuilt all 289 copies of a robot, 2 s, when 3 had moved).
                if not _up_to_date(feature):
                    feature.touch()
                touched = True
            for copy in mesh_copies.copies_of(part):  # (asks itself whether anything changed)
                copy.touch()
                touched = True
        if touched:
            doc.recompute()
    except Exception as exc:
        warn("instances: %s" % exc)
    return touched


SUPPRESSED_HIDDEN = "Fission180HiddenBySuppress"  # (hidden, 2026-12-18: read to undo it)
SUPPRESSED_SHOWN = "Fission180ShownBeforeSuppress"


def suppressed_away(body):
    """True when a body shows nothing because its last step is suppressed (a Hardware part's
    only step, a block's only Extrude): FreeCAD then calls the body broken ("Tip shape is
    empty") and recomputes nothing that uses it."""
    try:
        tip = getattr(body, "Tip", None)
        return tip is not None and bool(getattr(tip, "Suppressed", False)) and body.Shape.isNull()
    except Exception:
        return False


def emptied(body):
    """True for an occurrence's copy body whose original is suppressed away, and for a body
    whose maker is suppressed (made_bodies): it holds nothing (follow_suppressed), and no list,
    export, measure or drawing takes it."""
    try:
        base = getattr(body, "BaseFeature", None)
        if base is None:
            return False
        if getattr(base, "Fission180Aside", False):  # design_insert._put_aside
            return True
        if bodies.kind(base) != COPY_TYPE:
            return made_bodies.is_off(body)
        return suppressed_away(_link(base, "Source"))
    except Exception:
        return False


def follow_suppressed(doc):
    """Every occurrence holds what its original holds (Fusion: one component): the copy of a
    body that is suppressed away is emptied, and built again from its original once that is
    back (Unsuppress, Undo, Redo). FreeCAD does not recompute a copy of such a body (the
    body is broken), so the copy kept its last solid: Suppress Features on a Hardware step
    took one of its three screws away, the other two stayed in their holes, in a drawing, an
    export, the mass. Never raises."""
    try:
        from .timeline_ops import quiet

        # (a joint on an emptied copy's vertex: FreeCAD's "missing element reference" while
        # it is empty; the joint finds it again once the copy is back)
        with quiet():
            _follow_suppressed(doc)
    except Exception as exc:
        warn("instances: %s" % exc)


def _follow_suppressed(doc):
    refill = []
    for part in [o for o in components.of_type(doc, "App::Part") if is_instance(o)]:
        for feature, body in copy_features(part):
            if body is None:
                continue
            _unhide(body)  # (the first answer hid such a copy: shown as it was)
            source = _link(feature, "Source")
            if source is None:
                continue
            if suppressed_away(source):
                _empty(feature, body)
            elif getattr(feature, EMPTIED, False) and bodies.has_solid(source):
                _set_emptied(feature, False)
                feature.touch()  # its original is back: built from it again
                refill.append(feature)
    # (the bodies a Split Body, a Mirror, a Pattern... made go and come back with that step)
    for body, feature, maker in made_bodies.made(doc):
        if made_bodies.is_off(body):
            _empty(feature, body)
        elif getattr(feature, EMPTIED, False):
            _set_emptied(feature, False)
            maker.touch()
            feature.touch()
            refill.append(feature)
    if refill:
        doc.recompute()


EMPTIED = "Fission180EmptiedBySuppress"


def _set_emptied(feature, on):
    if EMPTIED not in feature.PropertiesList:
        if not on:
            return
        # Prop_Hidden | Prop_Output: not in the property view, changing it touches nothing
        feature.addProperty("App::PropertyBool", EMPTIED, "Fission180", "", 4 | 8)
    if bool(getattr(feature, EMPTIED)) != on:
        setattr(feature, EMPTIED, on)


def _empty(feature, body):
    """The copy holds no solid (its feature, its base, the body), left as computed."""
    import Part

    _set_emptied(feature, True)
    holders = [feature] + [o for o in body.Group if o.TypeId == "PartDesign::FeatureBase"]
    for obj in holders + [body]:
        try:
            if not obj.Shape.isNull():
                obj.Shape = Part.Shape()
            obj.purgeTouched()
        except Exception as exc:
            warn("instances: %s: %s" % (obj.Label, exc))


def _unhide(body):
    if not getattr(body, SUPPRESSED_HIDDEN, False):
        return
    setattr(body, SUPPRESSED_HIDDEN, False)
    vobj = getattr(body, "ViewObject", None)
    if vobj is not None and getattr(body, SUPPRESSED_SHOWN, True) and not vobj.Visibility:
        vobj.Visibility = True


def _mirror_of(feature):
    """own_mirror() of the linked copy a copy feature is in (in a row of a copied subassembly: the copy's)."""
    part = components.container_of(copy_body(feature) or feature)
    while part is not None and not is_instance(part):
        part = components.container_of(part)
    return own_mirror(part) if part is not None else None


def _matrix(place):
    return tuple(place.toMatrix().A)


def _copy_inputs(obj):
    """Everything InstanceCopy.execute builds the copy of `obj` from, to tell whether its
    shape is still up to date (follow): the source's shape (kept, compared with isEqual, so
    a freed shape's reused hash code can never match) and the placements it is moved by.
    None when execute would keep the last shape (no source, nothing to copy yet)."""
    source = obj.Source
    if source is None or not components.alive(source):
        return None
    shape = source.Shape
    if shape.isNull() or not shape.Solids:
        return None
    try:  # bodies.global_shape: the source's shape in its parent's global placement
        parent = source.getParentGeoFeatureGroup()
    except Exception:
        parent = None
    found = [_matrix(parent.getGlobalPlacement()) if parent is not None else None]
    pattern = obj.Pattern
    if pattern is not None:
        moves = list(getattr(pattern, "Moves", []) or [])
        found.append((pattern.Name, obj.Index, len(moves)))
        try:
            from . import component_pattern

            shift = component_pattern.seed_shift(pattern, obj.Root)
        except Exception:
            shift = None
        found.append(_matrix(shift) if shift is not None else None)
        if obj.Index < len(moves):
            found.append(_matrix(moves[obj.Index]))
            try:  # a Mirror of components: the plane it mirrors across
                from . import component_pattern

                plane = component_pattern.mirror_plane(pattern)
            except Exception:
                plane = None
            found.append(None if plane is None else (tuple(plane[0]), tuple(plane[1])))
            body = copy_body(obj)
            found.append(_matrix(body.getGlobalPlacement()) if body is not None else None)
    else:
        root = obj.Root
        found.append(_matrix(root.getGlobalPlacement()) if root is not None else None)
        across = _mirror_of(obj)
        found.append(tuple(across) if across is not None else None)
    return shape, tuple(found)


KNOWN = 4  # so many times it is kept what a copy was built from


def _note_built(feature, inputs, given=None):
    """The shape `feature` has is the copy of `inputs`; `given`: the shape it was given for that (the property changes
    the names of its faces). Kept, and the ones before too: Undo and Redo put the shape back, and what it was built
    from, and the marker comes back to where it was. (Only the last inputs were kept: after an Undo 35 of the copies of
    a large design counted as out of date, and were built again by the next OK.)"""
    known = getattr(feature.Proxy, "_known", None) or []
    feature.Proxy._known = [(feature.Shape, inputs, given)] + known[: KNOWN - 1]


def _known_from(feature, inputs):
    """What the copy built from exactly `inputs` was, among the last ones: (its shape, inputs, the shape given), or None."""
    for found in getattr(feature.Proxy, "_known", None) or ():
        if inputs[1] == found[1][1] and _same_shape(inputs[0], found[1][0]):
            return found
    return None


def _up_to_date(feature):
    """True when the shape the copy feature has was built from exactly the inputs it has now."""
    try:
        known = getattr(feature.Proxy, "_known", None)
        now = _copy_inputs(feature) if known else None
        if now is None:
            return False
        own = feature.Shape
        return any(
            now[1] == built[1] and _same_shape(own, shape) and _same_shape(now[0], built[0])
            for shape, built, _given in known
        )
    except Exception:
        return False


def note_opened(doc, among=None):
    """A design was opened: each copy in it that waits for nothing was built from what is there, as FreeCAD takes it
    to be. (None of them knew: the first OK of a dialog built all the copies of the design again.) among: only these
    objects are looked at, copied in from elsewhere."""
    from .undo_fast import _up_to_date as _up_to_date_there

    for part in components.of_type(doc, "App::Part") if among is None else among:
        if not is_instance(part):
            continue
        for feature, _body in copy_features(part):
            try:
                if not getattr(feature.Proxy, "_known", None) and _up_to_date_there(doc, feature.Name):
                    inputs = _copy_inputs(feature) if not feature.Shape.isNull() else None
                    if inputs is not None:
                        _note_built(feature, inputs)
            except Exception:
                continue


def note_put_back(doc, names):
    """An Undo or Redo put the shapes of the objects `names` back, and the design needs no computing (undo_fast): each
    copy among them, or of a body among them, was built from what is there now. (It is kept only a few times what a
    copy was built from. After more Undos than that no copy knew it any more, and each OK from then on built all the
    copies whose part the marker had passed, though they had not changed; 2026-12-29.)"""
    from .undo_fast import _up_to_date as _up_to_date_there

    seen = set()
    for obj in filter(None, map(doc.getObject, names)):
        users = obj.InList if bodies.is_body(obj) else ()
        for feature in [o for o in (obj, *users) if is_copy_feature(o) and o.Name not in seen]:
            seen.add(feature.Name)
            try:
                if feature.Shape.isNull() or _up_to_date(feature) or not _up_to_date_there(doc, feature.Name):
                    continue
                inputs = _copy_inputs(feature)
                if inputs is not None and _up_to_date_there(doc, feature.Source.Name):
                    _note_built(feature, inputs)
            except Exception:
                continue  # (it counts as out of date: built again, as before)


def _same_shape(a, b):
    """The very same shape at the same place. (Undo and Cancel put a body's shape back with its place told
    another way: isEqual says no, and every copy was built again.)"""
    if a.isEqual(b):
        return True
    return a.isPartner(b) and a.Orientation == b.Orientation and _matrix(a.Placement) == _matrix(b.Placement)


def is_nested_holder(part):
    """True for a component inside an instance that stands for a nested component of the
    instance's source (wave 7, components-2): the copy of a subassembly keeps its
    structure, as Fusion's occurrences do (before, its bodies came in flat)."""
    return components.is_component(part) and NESTED_OF in getattr(part, "PropertiesList", [])


def nested_source(part):
    """The nested component of the source a holder stands for (None when it is gone)."""
    return _link(part, NESTED_OF) if is_nested_holder(part) else None


def nested_holders(part):
    """Every holder inside an instance part (or inside a holder), deepest first."""
    found = []
    for obj in list(getattr(part, "Group", [])):
        if is_nested_holder(obj):
            found += nested_holders(obj)
            found.append(obj)
    return found


def instance_around(part):
    """The instance a nested holder belongs to (None for anything else)."""
    current = part
    seen = 0
    while is_nested_holder(current) and seen < 50:
        seen += 1
        current = components.container_of(current)
    return current if current is not part and is_instance(current) else None


def moves_on_its_own(part):
    """True for a part inside a pasted copy of a subassembly (a holder of an instance that
    no pattern or Mirror places): it can be moved on its own in that copy, as in Fusion
    where every occurrence of a subassembly is flexible. Its Placement is then an offset
    inside the copy, on top of where the original's part stands (InstanceCopy builds the
    copy in the source component's frame; the holders' Placements place it), so a move of
    the part in the original still shows in the copy. A pattern's or a Mirror's copies are
    placed by their step: their parts move with the original's."""
    around = instance_around(part)
    return around is not None and pattern_of(around) is None


def keeps_structure(part):
    return bool(getattr(part, NESTED, False)) if is_instance(part) else False


def _holder_for(part, body, source):
    """The component inside the instance ``part`` that the copy of ``body`` goes into: the
    instance itself for a body directly in ``source``, else a holder per nested component
    on the way down to the body, named like it, nested like it, made when missing. A
    holder's Placement starts as none: the copy features place the solids (so a part moved
    inside the original moves in every copy); a part moved on its own in a pasted copy
    (moves_on_its_own) keeps that move in its holder's Placement."""
    if not keeps_structure(part):
        return part
    chain = []
    current = components.container_of(body)
    while current is not None and current is not source and len(chain) < 50:
        chain.append(current)
        current = components.container_of(current)
    if current is not source:
        return part
    holder = part
    for comp in reversed(chain):
        found = None
        for obj in holder.Group:
            if is_nested_holder(obj) and _link(obj, NESTED_OF) is comp:
                found = obj
                break
        if found is None:
            found = components.new_component(part.Document, comp.Label, holder)
            bodies.add_prop(found, "App::PropertyLinkGlobal", NESTED_OF, "Fission180")
            setattr(found, NESTED_OF, comp)
            bodies.hide_from_timeline(found)
        elif found.Label != comp.Label:
            found.Label = comp.Label
        holder = found
    return holder


def copy_body(feature):
    for obj in feature.InList:
        if bodies.is_body(obj) and obj.BaseFeature is feature:
            return obj
    return None


def source_body(body):
    """The source body a copy body repeats (None for an ordinary body)."""
    base = getattr(body, "BaseFeature", None) if bodies.is_body(body) else None
    if base is not None and is_copy_feature(base):
        return _link(base, "Source")
    return None


def original(obj, sub, component):
    """(object, element) on the original for a face, edge or corner of a linked copy of
    `component` (the active one, or the one the new work goes into); what was given for
    anything else. In Fusion the copies are that component: what is made on one is made on
    all. Work that hung on the copy, which is itself made from the component, was a loop
    FreeCAD never got out of ("the graph must be a DAG")."""
    if component is None or not sub:
        return obj, sub
    try:
        from . import timeline_ops

        copy = timeline_ops.body_of(obj)
        source = source_body(copy) if copy is not None else None
        if source is None or components.component_of(source) is not component:
            return obj, sub
        here, there = obj.Shape.getElement(sub), source.Tip.Shape.getElement(sub)
        for size in ("Area", "Length"):
            a, b = getattr(here, size, 0.0), getattr(there, size, 0.0)
            if abs(a - b) > 1e-6 * max(1.0, abs(a)):
                return obj, sub  # (not worked out yet since a change)
        return source.Tip, sub
    except Exception as exc:
        warn("the original of a copy: %s" % exc)
        return obj, sub


def tell_original(obj):
    """Say that a pick on the linked copy `obj` belongs to counts on the original."""
    from . import commands, timeline_ops

    copy = timeline_ops.body_of(obj)
    commands.tell(
        tr(
            "{copy} is a linked copy: this is done on the original, {original}, and every copy gets it.",
            copy=components.component_of(copy).Label,
            original=components.component_of(source_body(copy)).Label,
        )
    )


def is_copy_body(body):
    base = getattr(body, "BaseFeature", None) if bodies.is_body(body) else None
    return base is not None and is_copy_feature(base)


def carried(body):
    """The matrix that takes a point of the design on the original's solid to the same point on
    this copy body (InstanceCopy.execute does so with the solid); None for another body."""
    feature = getattr(body, "BaseFeature", None)
    if feature is None or not is_copy_feature(feature):
        return None
    pattern, root = feature.Pattern, feature.Root
    if pattern is None:
        back = root.getGlobalPlacement().inverse() if root is not None else App.Placement()
        return body.getGlobalPlacement().multiply(back).toMatrix()
    from . import component_pattern

    moves = list(getattr(pattern, "Moves", []) or [])
    if feature.Index >= len(moves):
        return None
    out = moves[feature.Index].toMatrix()
    shift = component_pattern.seed_shift(pattern, root)
    if shift is not None:
        out = out.multiply(shift.toMatrix())
    plane = component_pattern.mirror_plane(pattern)
    if plane is not None:
        base, normal = App.Vector(plane[0]), App.Vector(plane[1]).normalize()
        flip = App.Matrix()
        flip.move(base * -1)
        n = tuple(normal)
        turn = App.Matrix()
        for r in range(3):
            for c in range(3):
                value = (1.0 if r == c else 0.0) - 2.0 * n[r] * n[c]
                setattr(turn, "A%d%d" % (r + 1, c + 1), value)
        back = App.Matrix()
        back.move(base)
        out = back.multiply(turn.multiply(flip.multiply(out)))
    return out


def source_bodies(source):
    """The bodies an instance repeats: every body in the source component, nested ones
    included (Fusion shows the nested occurrences; Fission 180 flattens them into the
    instance). The copies inside a nested occurrence count too (a STEP assembly's second
    wheel, "Wheel:2", is a copy of the first: an occurrence of the whole assembly needs
    it); the source's own bodies are never copies (an instance's source is no instance)."""
    if source is None:
        return []
    doc = source.Document
    found = components.bodies_in(doc, source, recursive=True)
    return [b for b in found if not is_copy_body(b) or _nested_copy(b, source)]


def without_words(part):
    """What to tell about a linked copy that could not get all the mesh bodies of its original ("":
    nothing; mesh_copies.sync gives them)."""
    from . import mesh_copies

    found = mesh_copies.missing(part)
    if not found:
        return ""
    names = ", ".join(m.Label for m in found)
    return trn(
        "{part} is without the mesh body {names} of its original: Paste New copies it.",
        "{part} is without the mesh bodies {names} of its original: Paste New copies them.",
        len(found),
        part=part.Label,
        names=names,
    )


def _nested_copy(body, source):
    """A copy body that belongs to an occurrence nested inside `source`, directly or in one of
    the occurrence's own components (a copied sub-assembly's rail: the copies of the assembly
    around it did not show it)."""
    try:
        holder = components.container_of(body)
        while holder is not None and holder is not source:
            if is_instance(holder):
                return True
            holder = components.container_of(holder)
        return False
    except Exception:
        return False


# -- the copy feature ------------------------------------------------------------------------------
class InstanceCopy:
    """The first step of a copy body: the solid of one source body, placed for its instance.
    Saved as "fission180.instances.InstanceCopy": keep the name and properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Instance", doc)

        add("App::PropertyLinkGlobal", "Source", "The body this repeats")  # no-tr
        # The source component: its Placement changes recompute the copy.
        add("App::PropertyLinkGlobal", "Root", "The component the body belongs to")  # no-tr
        add("App::PropertyLinkGlobal", "Pattern", "The pattern that places this copy")  # no-tr
        add("App::PropertyInteger", "Index", "Which copy of the pattern")  # no-tr
        bodies.mark(obj, COPY_TYPE)
        bodies.hide_from_timeline(obj)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        # what this copy is built from, noted once it is built (follow builds a copy again
        # only when that changed); a copy that keeps its last shape notes nothing new
        try:
            inputs = _copy_inputs(obj)
        except Exception:
            inputs = None
        source = obj.Source
        if source is None or not components.alive(source):
            return  # the source body was deleted: the copy keeps its last shape
        if source.Shape.isNull() or not source.Shape.Solids:
            return  # nothing to copy yet (a body that is rolled back): keep the last shape
        pattern = obj.Pattern
        known = _known_from(obj, inputs) if inputs is not None and pattern is None else None
        if known is not None and known[2] is not None:
            obj.Shape = known[2]  # (the body is what it was a moment ago: the marker went there and came back)
            _note_built(obj, inputs, known[2])
            return
        across = _mirror_of(obj) if pattern is None else None
        if pattern is None and across is None and _stands_in(source, obj.Root):
            # (its faces with the triangles they are drawn with: the copy of a detailed part was made into triangles
            # anew each time, longer than all the rest of making it, 2026-12-29)
            shape = source.Shape.copy(False, True)
            obj.Shape = shape
            _note_built(obj, inputs, shape)
            return
        if pattern is not None:
            from . import component_pattern

            moves = list(getattr(pattern, "Moves", []) or [])
            if obj.Index >= len(moves):
                return  # about to be removed (the pattern has fewer copies now)
            move, body = moves[obj.Index], copy_body(obj)
            try:  # the definition moved to another occurrence: as it stood for the pattern
                shift = component_pattern.seed_shift(pattern, obj.Root)
                if shift is not None:
                    move = move.multiply(shift)
            except Exception as exc:
                warn("copy %s: %s" % (obj.Label, exc))
            plane = component_pattern.mirror_plane(pattern)
            if plane is None:
                back = body.getGlobalPlacement().inverse() if body is not None else App.Placement()
                obj.Shape = _moved(source, back.multiply(move))
                _note_built(obj, inputs)
                return
            shape = _moved(source, move)
            try:  # a Mirror of components: the solids mirrored across its plane
                shape = shape.mirror(plane[0], plane[1])
                # (the other hand of a sheet metal part is sheet metal: it has a flat
                # pattern of its own, bent the other way)
                from . import sheetmetal

                sheetmetal.follow_copied(body, source)
            except Exception as exc:
                warn("mirrored copy %s: %s" % (obj.Label, exc))
            obj.Shape = bodies.to_local(shape, body) if body is not None else shape
            _note_built(obj, inputs)
            return
        root = obj.Root
        shape = _moved(source, root.getGlobalPlacement().inverse() if root is not None else App.Placement())
        if across is not None:
            shape = shape.mirror(App.Vector(), across)
        obj.Shape = shape
        _note_built(obj, inputs, shape)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def _moved(source, move):
    """The solid of the body `source`, where it stands in the design and from there by `move`: a copy, its geometry
    copied once (a pattern's copy went through four such steps, one for each place on the way). The body's own place
    goes into the geometry too: FreeCAD drops the one of a shape set while a step is computed (bodies.baked)."""
    parent, shape = source.getParentGeoFeatureGroup(), source.Shape.copy(False)
    if parent is not None:
        move = move.multiply(parent.getGlobalPlacement())
    move, shape.Placement = move.multiply(shape.Placement), App.Placement()
    shape.transformShape(move.toMatrix(), True)
    return shape


def _stands_in(source, root):
    """True when the shape of the body `source` is, as it is, the one it has in the component `root`."""
    try:
        parent = source.getParentGeoFeatureGroup()
        return source.Shape.Placement.isIdentity() and getattr(parent, "Name", None) == getattr(root, "Name", None)
    except Exception:
        return False


# -- making --------------------------------------------------------------------------------------
def _mark_instance(part, source, pattern=None, index=0):
    bodies.add_prop(part, "App::PropertyLinkGlobal", INSTANCE_OF, "Fission180")
    setattr(part, INSTANCE_OF, source)
    # An instance is no step of its own (Fusion records occurrences in the browser, not the
    # timeline); a pattern's copies belong to the pattern's step.
    bodies.hide_from_timeline(part)
    if pattern is not None:
        bodies.add_prop(part, "App::PropertyLinkGlobal", PATTERN, "Fission180")
        setattr(part, PATTERN, pattern)
        bodies.add_prop(part, "App::PropertyInteger", INDEX, "Fission180")
        setattr(part, INDEX, int(index))


def _labels_in_use(source, but=None):
    """The occurrence numbers taken under `source`'s name (`but` left out): its occurrences',
    and those of any other component still named "<source>:<n>" (the occurrences of an
    original that was deleted keep their names: a new one with the same number clashed, and
    FreeCAD made its name unique by itself, "Screw:001", read as the first occurrence)."""
    used = [number(p) for p in occurrences_of(source) if p is not but]
    try:
        for comp in components.list_components(source.Document):
            if comp is source or comp is but:
                continue
            base, n = core.split_instance_label(comp.Label)
            if n is not None and base == source.Label:
                used.append(n)
    except Exception:
        pass
    return used


def _labels_but(part):
    return [c.Label for c in components.list_components(part.Document) if c is not part]


def global_placement(obj):
    try:
        return obj.getGlobalPlacement()
    except Exception:
        return App.Placement(obj.Placement)


def make_instance(source, parent=components.KEEP, placement=None, pattern=None, index=0, mirror=None):
    """A new instance of `source` (an instance's own source when an instance is given),
    in `parent` (KEEP: beside the source). ``placement``: where it stands, in design
    coordinates (default: right on the source). ``mirror``: a direction of the source, for the other
    hand of it (own_mirror). Returns the instance part. No undo step of its own (the caller's
    transaction holds it)."""
    if placement is None and is_nested_holder(source):
        placement = global_placement(source)
    source = repeated(source)
    if source is None:
        raise ValueError(tr("That component's original was deleted: it cannot be copied."))
    doc = source.Document
    from . import design_insert

    why = design_insert.busy_reason(source)
    if why:
        raise ValueError(why)
    where = components.container_of(source) if parent is components.KEEP else parent
    if where is not None and components.is_inside(where, source):
        where = components.container_of(source)  # never an instance inside itself
    if components.made_from(source, where):
        raise ValueError(components.made_from_text(source, where))
    with several(doc):
        n = core.next_instance_number(_labels_in_use(source))
        part = components.new_component(doc, core.instance_label(source.Label, n), where)
        _mark_instance(part, source, pattern, index)
        if mirror is not None:
            bodies.add_prop(part, "App::PropertyVector", ACROSS, "Fission180")
            setattr(part, ACROSS, App.Vector(mirror).normalize())
        if is_mirrored(part):
            part.Label = core.mirror_label(source.Label, _labels_but(part))
        # (wave 7, components-2) the copy of a subassembly keeps its nested components
        bodies.add_prop(part, "App::PropertyBool", NESTED, "Fission180")
        setattr(part, NESTED, True)
        if pattern is None:
            wanted = placement if placement is not None else global_placement(source)
            outer = components._container_placement(where)
            part.Placement = outer.inverse().multiply(wanted)
        for body in source_bodies(source):
            _add_copy(part, body, source, pattern, index)
    log("instance %s of %s made" % (part.Label, source.Label))
    return part


@contextlib.contextmanager
def several(doc):
    """Copies are made in this block, of many bodies perhaps: where the history marker stands and which
    joints follow their bodies is looked at once, not for each body."""
    from . import joints, timeline_ops

    with timeline_ops.adding(doc), joints.follow_once(doc):
        yield


def _add_copy(part, body, source, pattern=None, index=0):
    doc = part.Document
    feature = doc.addObject(COPY_OBJECT, COPY_TYPE)
    InstanceCopy(feature)
    feature.Source = body
    feature.Root = source
    if pattern is not None:
        feature.Pattern = pattern
        feature.Index = int(index)
    holder = _holder_for(part, body, source)
    holder.addObject(feature)  # in the copy body's own component (FreeCAD's link scope)
    copy = components.new_body_in(doc, holder, label=body.Label)
    copy.BaseFeature = feature
    for obj in copy.Group:
        if obj.TypeId == "PartDesign::FeatureBase":
            bodies.hide_from_timeline(obj)
    try:
        copy.ShapeMaterial = body.ShapeMaterial
    except Exception:
        pass
    try:
        from . import appearance

        appearance.copy_body_appearance(body, copy)
    except Exception:
        pass
    bodies.set_shown(feature, False)
    return copy


def _remove_copy(feature, body):
    doc = feature.Document
    if body is not None and bodies.alive(body):
        bodies.remove_body(body)
    try:
        if components.alive(feature):
            doc.removeObject(feature.Name)
    except Exception:
        pass


# -- keeping instances in line with their source --------------------------------------------------
def sync(doc):
    """Bring every instance in line with its source: a copy body per source body, named like
    it; the instance named "<source>:<n>". True when something changed (recompute)."""
    changed = False
    if doc is None:
        return False
    for part in [o for o in components.of_type(doc, "App::Part") if is_instance(o)]:
        try:
            changed = _sync_one(part) or changed
        except Exception as exc:
            warn("instance %s: %s" % (part.Label, exc))
    from . import mesh_copies

    return mesh_copies.sync(doc) or changed


def _sync_one(part):
    source = source_of(part)
    if source is None:
        return False  # the original is gone: the instance keeps its last shapes
    changed = False
    base, n = core.split_instance_label(part.Label)
    if is_mirrored(part):
        # the original was renamed: a copy still named after it follows; a copy the person
        # gave a name of its own keeps it (the book's Steam Side Wall, a mirrored Power Side
        # Wall renamed: it was named "... (Mirror)" again at once)
        base = core.mirror_base(part.Label)
        if base is not None and base != source.Label:
            part.Label = core.mirror_label(source.Label, _labels_but(part))
            changed = True
    elif n is None or n < 2 or base != source.Label:  # (1 is the original's number)
        used = _labels_in_use(source, but=part)
        keep = n is not None and n >= 2 and n not in used
        n = n if keep else core.next_instance_number(used)
        part.Label = core.instance_label(source.Label, n)
        changed = True
    pattern = pattern_of(part)
    index = int(getattr(part, INDEX, 0) or 0)
    wanted = source_bodies(source)
    have = {}
    for feature, body in copy_features(part):
        src = _link(feature, "Source")
        if src is None or src not in wanted or src.Name in have or body is None:
            _remove_copy(feature, body)
            changed = True
            continue
        have[src.Name] = (feature, body)
        if body.Label != src.Label:
            body.Label = src.Label
            changed = True
    for body in wanted:
        if body.Name not in have:
            _add_copy(part, body, source, pattern, index)
            changed = True
    for holder in nested_holders(part):  # deepest first
        comp = _link(holder, NESTED_OF)
        if comp is None or not list(holder.Group):
            try:
                part.Document.removeObject(holder.Name)
                changed = True
            except Exception as exc:
                warn("instance %s: %s" % (part.Label, exc))
        elif holder.Label != comp.Label:
            # (without the GUI FreeCAD keeps labels unique and names the row "Case001":
            # only a label that really changed counts, else every sync asked for a recompute)
            before = holder.Label
            holder.Label = comp.Label
            changed = changed or holder.Label != before
    return changed


# -- the original deleted: an occurrence takes over ---------------------------------------------
def hand_over(source, leaving=None):
    """Fusion keeps a component while one of its occurrences remains, whole. Before `source`,
    an original with occurrences, is deleted (`leaving`: what the user deletes, `source` or a
    component around it), an occurrence that stays (outside `leaving`; a Hardware part's
    further places first, a pattern's copy when no other is left; never a mirrored copy)
    takes over the definition: the original's bodies with every step, sketch, decal and
    Hardware step, its nested components and the joints made inside it move into it, where
    its copies stood; what was tied to its copies (joints, drawing views) is tied to them;
    the joints of the occurrence being deleted go (handover.take_over). The other
    occurrences repeat it, a pattern that repeated the original repeats it, placed as the
    original stood (component_pattern.reseed: its copies stay where they are and follow the
    component), and it takes the original's properties and file (Insert STEP of the same
    file is another occurrence of it). The caller holds the undo step, deletes `source`
    (empty but for its origin), then calls crown(). Returns (heir, the original's name) or
    None. (Until 0.1.0-beta.4.5.0 the heir kept only the solids it showed, and a pattern's
    copies froze.)"""
    if not components.is_component(source) or is_instance(source):
        return None
    leaving = source if leaving is None else leaving

    def staying(part):
        return part is not leaving and not components.is_inside(part, leaving)

    from . import component_pattern, handover, mesh_copies

    everyone = [p for p in instances_of(source) if staying(p)]
    plain = [p for p in everyone if pattern_of(p) is None and not is_mirrored(p)]
    patterned = [p for p in everyone if pattern_of(p) is not None and not is_mirrored(p)]
    if plain:
        heir = handover.preferred(source, plain)[0]
    elif patterned:
        heir = patterned[0]
    else:
        return None
    seed = global_placement(source)
    place = _out_of_pattern(heir, source) if pattern_of(heir) is not None else None
    steps = [
        o
        for o in source.Document.Objects
        if component_pattern.is_component_pattern(o) and component_pattern.source_of(o) is source
    ]
    handover.take_over(source, heir, place=place)
    for part in everyone:
        if part is heir:
            continue
        setattr(part, INSTANCE_OF, heir)
        for feature, _body in copy_features(part):
            feature.Root = heir
        for copy in mesh_copies.copies_of(part):
            copy.Root = heir
    for step in steps:
        component_pattern.reseed(step, seed, heir)
    for prop in (INSTANCE_OF, PATTERN, INDEX, NESTED):
        if prop in heir.PropertiesList:
            heir.removeProperty(prop)
    if getattr(heir, "Fission180Timeline", True) is False:
        heir.Fission180Timeline = True  # an ordinary component: a step of the timeline
    _take_file(source, heir)
    _step_before_its_features(heir)
    log("%s takes over from %s (deleted)" % (heir.Label, source.Label))
    return heir, source.Label


def _out_of_pattern(heir, source):
    """A pattern's copy that takes the component over leaves its pattern: the pattern leaves
    its place out (as Suppress does) and the copies after it are numbered down. Returns the
    placement (in its container) that stands it where its copy stood."""
    from . import component_pattern, mesh_copies

    pattern = pattern_of(heir)
    pairs = copy_features(heir)
    index = int(pairs[0][0].Index) if pairs else int(getattr(heir, INDEX, 0) or 0)
    moves = list(getattr(pattern, "Moves", []) or [])
    base = global_placement(source)
    shift = component_pattern.seed_shift(pattern, source)
    if shift is not None:
        base = shift.multiply(base)
    frame = moves[index].multiply(base) if index < len(moves) else base
    skipped = sorted(int(i) for i in (getattr(pattern, "SuppressedCopies", []) or []))
    raw, seen, i = None, -1, 0
    while raw is None and i < 100000:
        if i not in skipped:
            seen += 1
            if seen == index:
                raw = i
        i += 1
    if raw is not None:
        pattern.SuppressedCopies = sorted(skipped + [raw])
        component_pattern.counted_now(pattern)
    for part in instances_of(source):
        if part is heir or pattern_of(part) is not pattern:
            continue
        if int(getattr(part, INDEX, 0) or 0) > index:
            setattr(part, INDEX, int(getattr(part, INDEX)) - 1)
        for feature in [f for f, _body in copy_features(part)] + mesh_copies.copies_of(part):
            if int(feature.Index) > index:
                feature.Index = int(feature.Index) - 1
    outer = components._container_placement(components.container_of(heir))
    return outer.inverse().multiply(frame)


def _take_file(source, heir):
    """The file an inserted original came from (step_import: the same file inserted again
    is an occurrence of the part that has it)."""
    from . import step_import

    for prop in (step_import.FILE_PROP, step_import.STAMP_PROP):
        value = getattr(source, prop, "") or ""
        if value:
            bodies.add_prop(heir, "App::PropertyString", prop, "Insert", "")
            setattr(heir, prop, value)


def crown(handed):
    """After the original was deleted: the occurrence that took over takes its name (the
    other occurrences keep theirs, "<name>:<n>")."""
    if not handed:
        return
    heir, label = handed
    try:
        if components.alive(heir):
            heir.Label = label
    except Exception as exc:
        warn("%s keeps its name: %s" % (heir.Label, exc))


def paste_new(source, parent=components.KEEP, placement=None):
    """Paste New: an independent copy of a component with all its features, named
    "<name> (1)", placed right on the original (``placement``, design coordinates: on the
    occurrence that was copied). Returns the new part."""
    source = repeated(source)
    if source is None:
        raise ValueError(tr("That component's original was deleted: Paste New cannot copy it."))
    doc = source.Document
    labels = [o.Label for o in components.list_components(doc)]
    before = {o.Name for o in doc.Objects}
    from . import design_paste, design_sync, kept_copies

    (copy,), names = design_sync.copy_all(doc, [source])
    # (FreeCAD copies the set of user parameters too: the copy followed that hidden second set, not Change Parameters)
    design_paste.merge_parameters(doc, doc, [o for o in doc.Objects if o.Name not in before])
    pairs = [(doc.getObject(one), doc.getObject(made)) for one, made in names.items()]
    pairs = [pair for pair in pairs if None not in pair]
    design_sync.settle_loose(pairs)
    kept = kept_copies.keep(pairs)
    copy.Label = core.paste_new_label(source.Label, labels)
    components.mark(copy)
    where = components.container_of(source) if parent is components.KEEP else parent
    if where is not None and components.is_inside(where, source):
        where = components.container_of(source)
    if components.made_from(source, where):
        raise ValueError(components.made_from_text(source, where))
    current = components.container_of(copy)
    wanted = placement if placement is not None else global_placement(source)
    if current is not where:
        if current is not None:
            current.removeObject(copy)
        if where is not None:
            where.addObject(copy)
    outer = components._container_placement(where)
    copy.Placement = outer.inverse().multiply(wanted)
    # Bodies keep their names (Body1 in every component, like Fusion's): FreeCAD numbered
    # the copies' labels when duplicate labels were not allowed.
    from . import joints_carry

    for original, made in joints_carry.twins(source, copy)[1:]:
        if made.Label != original.Label and bodies.is_body(made):
            made.Label = original.Label
    _step_before_its_features(copy)
    from . import electronics_carry

    electronics_carry.carry([(source, copy)])
    kept_copies.follow(pairs, *kept)
    if joints_carry.needs(source, copy):
        doc.recompute()
        joints_carry.carry_inside(source, copy)
    log("independent copy %s of %s made" % (copy.Label, source.Label))
    return copy


def not_alike(source, copy):
    """The labels of the bodies of `copy`, just made by paste_new and computed, that did not come out as those of
    `source`: other faces or edges, or not at the same place in the component. (Two bodies of the same volume may
    still be a wrong copy: one that lies somewhere else.)"""
    from . import joints_carry, shape_box

    found = []
    for first, made in joints_carry.twins(repeated(source) or source, copy):
        if not bodies.is_body(made):
            continue
        a, b = first.Shape, made.Shape
        if a.isNull() and b.isNull():
            continue
        if a.isNull() != b.isNull() or any(a.countElement(kind) != b.countElement(kind) for kind in ("Face", "Edge")):
            found.append(made.Label)
            continue
        one, two = shape_box.plain(a), shape_box.plain(b)
        off = max(abs(getattr(one, side) - getattr(two, side)) for side in BOX)
        if off > 1e-4 + 1e-6 * one.DiagonalLength:
            found.append(made.Label)
    return found


BOX = ("XMin", "YMin", "ZMin", "XMax", "YMax", "ZMax")


def _step_before_its_features(part):
    """FreeCAD copies a component's features before the component itself: its timeline
    step is put right before them (a component is made before what is in it); so are the
    components inside it, each after the one it is in."""
    _rank_before_features(part, 0)


def _rank_before_features(part, depth):
    for inner in components.components_in(part.Document, part):
        _rank_before_features(inner, depth + 1)
    try:
        from . import timeline_ops

        if getattr(part, "Fission180Timeline", True) is False:
            return  # (an occurrence: no step of its own)
        keys = []
        for body in components.bodies_in(part.Document, part, recursive=True):
            keys += [timeline_ops._key(obj) for obj in body.Group]
        if keys and timeline_ops._key(part) > min(keys):
            timeline_ops._add_prop(part, "App::PropertyFloat", timeline_ops.RANK, "Order")
            setattr(part, timeline_ops.RANK, min(keys) - 0.5 / (depth + 1))
    except Exception as exc:
        warn("Paste New: %s" % exc)


# -- the watch (GUI) ------------------------------------------------------------------------------
class _Watch:
    """After a recompute (a new body in a copied component, a source renamed...), the
    instances are brought in line a moment later, never during undo / redo or a file load."""

    def __init__(self):
        self._pending = set()

    def slotRecomputedDocument(self, doc):
        self._later(doc)

    slotChangedObjectProperties = ("Label",)

    def slotChangedObject(self, obj, prop):
        try:
            if prop == "Label" and components.is_component(obj) and not is_instance(obj):
                self._later(obj.Document)
        except Exception:
            pass

    def _later(self, doc):
        try:
            from . import timeline_ops

            name = doc.Name
            if name in self._pending:
                return
            # (300 parts are being added: not asked for each of them, sync() looks once afterwards)
            if name not in timeline_ops._ADDING and not _any_instance(doc):
                return
            self._pending.add(name)
            from .compat import QtCore

            QtCore.QTimer.singleShot(0, lambda: self._run(name))
        except Exception:
            pass

    def _run(self, name):
        self._pending.discard(name)
        try:
            if name not in App.listDocuments():
                return
            doc = App.getDocument(name)
            if doc.Restoring or doc.Transacting or getattr(doc, "Recomputing", False):
                return
            if sync(doc):
                doc.recompute()
        except Exception as exc:
            warn("instances: %s" % exc)


def _any_instance(doc):
    try:
        return any(is_instance(o) for o in components.of_type(doc, "App::Part"))
    except Exception:
        return False


_WATCH = {"observer": None}


def install_watch():
    if _WATCH["observer"] is None:
        from . import doc_opened

        doc_opened.on_opened(note_opened)
        doc_opened.on_copied(note_opened)
        _WATCH["observer"] = _Watch()
        App.addDocumentObserver(_WATCH["observer"])
