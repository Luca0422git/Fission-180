# SPDX-License-Identifier: LGPL-2.1-or-later
"""Copying components and bodies from one open design into another (Ctrl+C in one design,
Ctrl+V or Paste New in the other). No Qt. Spec: docs/fission180/parity/components.md
("Paste between designs").

Fusion: "copy the component, open the destination design, then right-click the parent
component ... and click Paste New": the component comes in as an independent component with
its own timeline. A linked occurrence needs both in one design, so Paste does the same here.

FreeCAD's ``Document.copyObject`` brings along everything the copied things use. Left alone,
that put two kinds of stray into the other design, which ``copy_between`` clears up:

  parameters  the whole set of user parameters came in as a second, hidden set
              ("Parameters001") that Change Parameters never shows. Only the parameters the
              copy uses come in now, into the design's own set: one that is there already
              with the same formula and value is shared, one that is there with another value
              keeps its name in this design and the copy's gets "_1" (the part keeps its size)
  originals   a copied subassembly may hold an occurrence ("Screw:2") of a component outside
              it: the original came in beside it, loose. Its first occurrence inside the copy
              takes it over (components.remove, as when an original is deleted). A reference
              to a face of another component keeps its shape and lets go of that component.

Design insert's copies (design_insert.insert_copy, break_link) use ``copy_between`` too.
"""

import re

import FreeCAD as App

from . import bodies, components, log, parameters, warn
from . import components_core as core
from . import parameters_core, parameters_text, text_core
from .i18n import tr

_ORIGIN_TYPES = ("App::Origin", "App::Plane", "App::Line", "App::Point")
_BASE_UNIT = {"length": "mm", "angle": "deg", "number": ""}


# -- parameters ------------------------------------------------------------------------------
def _is_set_copy(obj):
    """True for a copy of a design's set of user parameters."""
    return (
        obj.TypeId == "App::VarSet"
        and obj.Name.startswith(parameters_core.CONTAINER)
        and obj.Name != parameters_core.CONTAINER
        and any(
            obj.getGroupOfProperty(p) in (parameters.GROUP, parameters.DERIVED_GROUP)
            for p in obj.PropertiesList
        )
    )


def _reference(name):
    """Finds "Parameters001.width" (group 1: the property) in a formula."""
    return re.compile(r"(?<![\w.])%s\.(\w+)" % re.escape(name))


def _words(text):
    return set(re.findall(r"\w+", text or ""))


def _value_text(row):
    if row["kind"] == parameters_text.UNIT:
        return text_core.literal(row["value"])
    unit = _BASE_UNIT[row["kind"]]
    return ("%r %s" % (float(row["value"]), unit)).strip()


def _free_name(name, taken):
    n = 1
    while "%s_%d" % (name, n) in taken:
        n += 1
    return "%s_%d" % (name, n)


def _same_value(a, b):
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(a - b) < 1e-9 * max(1.0, abs(b))


def _renamed_text(text, names):
    """A Text box form with the parameters called what they are here (all at once: A may be B
    here while B is something else)."""
    changed = {there: here for there, here in names.items() if there != here}
    for n, there in enumerate(changed):
        text = text_core.rename(text, there, "F180_swap_%d_" % n)
    for n, there in enumerate(changed):
        text = text_core.rename(text, "F180_swap_%d_" % n, changed[there])
    return text


def _bring(doc, name, rows, names, busy=()):
    """The user parameter `name` of the other design (`rows`: its parameters by name) in
    `doc`; the ones its formula uses first. `names`: {there: here}, filled in. Returns its
    name here."""
    if name in names:
        return names[name]
    row = rows[name]
    formula = row["expression"]
    is_words = row["kind"] == parameters_text.UNIT
    for word in sorted(text_core.names_in(formula, set(rows)) if is_words else _words(formula)):
        if word in rows and word != name and word not in busy:
            _bring(doc, word, rows, names, tuple(busy) + (name,))

    def here(match):
        return names.get(match.group(0), match.group(0))

    if is_words:
        text = _renamed_text(formula, names)
    else:
        text = re.sub(r"\w+", here, formula) if formula else ""
    present = {r["name"]: r for r in parameters.user_rows(doc) + parameters.derived_rows(doc)}
    old = present.get(name)
    if (
        old is not None
        and old["kind"] == row["kind"]
        and _same_value(old["value"], row["value"])
        and (old["expression"] or "") == text
    ):
        names[name] = name
        return name
    taken = set(parameters.user_names(doc)) | set(parameters.own_names(doc))
    wanted = name
    for _try in range(50):
        if wanted in taken:
            wanted = _free_name(name, taken)
        try:
            parameters.add_user(
                doc, wanted, row["unit"], text or _value_text(row), row["comment"], row["favorite"]
            )
            break
        except Exception as exc:
            if text:  # (its formula names something that did not come along: its value now)
                log("parameter %s comes in as its value (%s)" % (name, exc))
                text = ""
                continue
            taken.add(wanted)  # (the name of a dimension here: the next one)
            wanted = _free_name(name, taken)
    else:
        raise ValueError(tr("The parameter {name} could not be copied.", name=name))
    names[name] = wanted
    return wanted


def merge_parameters(doc, other, new):
    """The user parameters the copied objects `new` use, taken into `doc`'s own set; the
    copied set goes. Returns {name in the other design: name here}."""
    from . import text as sketch_text

    sets = [o for o in new if _is_set_copy(o)]
    words = [o for o in new if sketch_text.is_text(o)]
    if not sets and not words:
        return {}
    rows = {r["name"]: r for r in parameters.derived_rows(other) + parameters.user_rows(other)}
    names = {}
    for obj in words:  # (what a sketch's Text names: FreeCAD knows of no link there)
        used = [n for n in text_core.names_in(obj.Text, set(rows)) if n in rows]
        for name in used:
            _bring(doc, name, rows, names)
        there = _renamed_text(obj.Text, {n: names[n] for n in used})
        if there != obj.Text:
            obj.Text = there
        sketch_text._link_parameters(obj, there)
    for copied in sets:
        found = _reference(copied.Name)
        for obj in new:
            if obj is copied or not getattr(obj, "ExpressionEngine", None):
                continue
            for path, formula in list(obj.ExpressionEngine):
                used = {parameters_core.display_name(p) for p in found.findall(formula)}
                if not used:
                    continue
                for name in sorted(used):
                    if name in rows:
                        _bring(doc, name, rows, names)

                def here(match):
                    name = parameters_core.display_name(match.group(1))
                    if name not in names:
                        return match.group(0)
                    prop = parameters_core.prop_name(names[name])
                    return "%s.%s" % (parameters_core.CONTAINER, prop)

                parameters.set_expression(obj, path, found.sub(here, formula))
        if not [o for o in copied.InList if o is not copied]:
            doc.removeObject(copied.Name)
        else:
            warn("%s: a second set of parameters stays (%s)" % (doc.Label, copied.Name))
    return names


# -- what came along from outside the copied things ------------------------------------------
def _belongs(obj, tops):
    """True for one of the copied things, or something in one of them."""
    current, seen = obj, 0
    while current is not None and seen < 100:
        if any(current is t for t in tops):
            return True
        seen += 1
        try:
            up = current.getParentGeoFeatureGroup()
        except Exception:
            up = None
        if up is None and current.TypeId != components.PART:
            up = components.container_of(current)
        if up is None and current.TypeId in _ORIGIN_TYPES:
            holders = ("App::Origin", components.PART, components.BODY)
            up = next((o for o in current.InList if o.TypeId in holders), None)
        current = up
    return False


def _own_mirrored(doc, tops, new):
    """A mirrored component whose original (and mirror step) stay outside the copied things: its
    solids stay as they are, and it is a component of its own, not a copy of anything."""
    from . import component_pattern, instances, mesh_copies, pattern

    for obj in [doc.getObject(n) for n in new]:
        if obj is None or not instances.is_instance(obj) or not _belongs(obj, tops):
            continue
        step = instances.pattern_of(obj)
        if step is None or pattern.kind_of(step) != "mirror":
            continue
        source = component_pattern.source_of(step)
        if source is not None and _belongs(source, tops):
            continue
        for feature, _body in instances.copy_features(obj):
            feature.Source = feature.Root = feature.Pattern = None
        for copy in mesh_copies.copies_of(obj):  # (a mesh body of its own from now on)
            copy.Source = copy.Root = copy.Pattern = None
        for part in [obj] + instances.nested_holders(obj):
            if part is not obj:
                part.Fission180Timeline = True
            for prop in (
                instances.INSTANCE_OF,
                instances.PATTERN,
                instances.INDEX,
                instances.NESTED,
                instances.NESTED_OF,
            ):
                if prop in part.PropertiesList:
                    if "Link" in part.getTypeIdOfProperty(prop):
                        setattr(part, prop, None)  # (FreeCAD keeps the user listed otherwise)
                    part.removeProperty(prop)
        if getattr(obj, "Fission180Timeline", True) is False:
            obj.Fission180Timeline = True


def cut_loose(doc, tops, new):
    """Clear away what `doc.copyObject` brought along from outside the copied things `tops`
    (see the module's text). `new`: the names of everything the copy made."""

    def outside():
        found = [doc.getObject(n) for n in new]
        return [o for o in found if o is not None and not _belongs(o, tops)]

    loose = outside()
    if not loose:
        return
    names = {o.Name for o in loose}
    _own_mirrored(doc, tops, new)
    for obj in [o for o in (doc.getObject(n) for n in new) if o is not None]:
        if obj.Name not in names and getattr(obj, "SeenAs", ""):
            from . import code_design

            code_design.let_go(obj, names)  # (a Code step: it looks for the body by its name here)
        if obj.Name in names or not components.is_reference(obj):
            continue
        source, _subs = components.reference_source(obj)
        if source is not None and source.Name in names:
            obj.Source = None  # it keeps its shape (ReferenceCopy.execute)
    for obj in loose:
        if not components.alive(obj) or not components.is_component(obj):
            continue
        if components.container_of(obj) is None:
            components.remove(doc, obj, _top=False, _leaving=obj)
    # Steps nothing uses any more (a feature a reference was on, then what it was made from)
    for _pass in range(200):
        gone = [
            o
            for o in outside()
            if o.TypeId != "App::VarSet" and not [u for u in o.InList if u is not o]
        ]
        if not gone:
            break
        for obj in gone:
            if components.alive(obj):
                if bodies.is_body(obj):
                    bodies.remove_body(obj)
                else:
                    doc.removeObject(obj.Name)
    left = [o.Label for o in outside() if o.TypeId != "App::VarSet"]
    if left:
        log("came along, still used: %s" % ", ".join(left[:10]))


def _same_labels(source, copied):
    """FreeCAD numbers a copy's label when the name is taken (Body001): the copies keep the
    names they have in their own design (Body1 in every component, as in Fusion)."""
    from . import joints_carry

    for original, made in joints_carry.twins(source, copied):
        if original.TypeId not in (components.PART, components.BODY):
            continue
        if made.Label != original.Label:
            made.Label = original.Label


# -- the copy ----------------------------------------------------------------------------------
def copy_between(doc, sources, names=None):
    """``doc.copyObject`` of `sources`, objects of another open design, with what they use,
    tidied up (see the module's text). Returns the copies, in order. The caller holds the undo
    step and recomputes. `names` (a dict): filled with the parameters' names here."""
    from . import design_sync, electronics_carry

    other = sources[0].Document
    before = {o.Name for o in doc.Objects}
    had = parameters.user_names(doc)
    made_set = False
    if parameters.container(other) is not None and parameters.container(doc) is None:
        parameters.container(doc, create=True)  # else the copied set would become this one's
        made_set = True
    copies, copy_of = design_sync.copy_all(doc, sources)
    new = [o for o in doc.Objects if o.Name not in before]
    for source, copied in zip(sources, copies):
        _same_labels(source, copied)
    made_names = [o.Name for o in new if o.Name != parameters_core.CONTAINER]
    cut_loose(doc, copies, made_names)
    design_sync.settle_over(other, doc, copy_of)
    left = [o for o in (doc.getObject(n) for n in made_names) if o is not None]
    names = {} if names is None else names
    names.update(merge_parameters(doc, other, left))
    electronics_carry.carry(zip(sources, copies), names, had)
    own = parameters.container(doc)
    if made_set and own is not None and not parameters.user_names(doc):
        doc.removeObject(own.Name)
    return copies


def _relink_files(source, copied):
    """Components linked to a design file keep the file's place relative to the design they
    are in now."""
    from . import design_insert

    def linked(top):
        inside = [top] + design_insert._components_inside(top)
        return [c for c in inside if design_insert.is_linked(c)]

    for old, new in zip(linked(source), linked(copied)):
        path = design_insert.source_path(old)
        if path:
            setattr(new, design_insert.LINKED_FILE, design_insert._relative(copied.Document, path))


def _worked_on(part):
    """True when a mirrored copy has steps of its own on top of the mirrored solids."""
    from . import instances

    for _feature, body in instances.copy_features(part):
        if body is not None and any(o.TypeId != "PartDesign::FeatureBase" for o in body.Group):
            return True
    return False


def _mirror_of(part):
    """(placement of the original's copy, a point of the mirror plane, its normal) that show
    the mirrored component `part`, or `part` inside a mirrored component; None for any other
    component."""
    from . import component_pattern, instances, mirrored_part

    around = instances.mirror_around(part) if components.is_component(part) else None
    if around is None:
        return None
    plane = component_pattern.mirror_plane(instances.pattern_of(around))
    pairs = [b for _f, b in instances.copy_features(around) if b is not None]
    carried = instances.carried(pairs[0]) if pairs else None
    if plane is None or carried is None:
        raise ValueError(tr("The mirror plane of {part} is gone: it cannot be copied.", part=part.Label))
    rigid = App.Placement(mirrored_part._reflection(*plane).multiply(carried))
    source = instances.source_of(part) if part is around else instances.nested_source(part)
    # (moved since it was mirrored, by itself or with what holds it: the plane goes along)
    moved = instances.global_placement(around)
    place = moved.multiply(rigid).multiply(instances.global_placement(source))
    return place, moved.multVec(plane[0]), moved.Rotation.multVec(plane[1])


def _mirrored_from_outside(doc, real, copied):
    """In a pasted component, the mirrored components whose original stayed behind (they came as
    plain solids: _own_mirrored) get the original's steps, mirrored, as a mirrored component
    pasted by itself does. One with a joint keeps what the joint is on."""
    from . import instances, joints, joints_carry

    for there, here in joints_carry.twins(real, copied):
        if here is copied or not components.is_component(there) or instances.is_nested_holder(there):
            continue
        source = instances.source_of(there) if instances.is_mirrored(there) else None
        if source is None or _belongs(source, [real]) or _worked_on(there):
            continue
        if any(here in (joints.part1(j), joints.part2(j)) for j in joints.joints(doc)):
            continue
        try:
            doc.recompute()
            holder, label = components.container_of(here), here.Label
            stood = instances.global_placement(here)
            made = paste(doc, [there], holder)[0]
            # (`paste` puts it where it is in its own design; the whole may stand elsewhere here)
            moved = stood.multiply(instances.global_placement(there).inverse())
            outer = components._container_placement(holder)
            shown = moved.multiply(instances.global_placement(made))
            made.Placement = outer.inverse().multiply(shown)
            components.remove(doc, here, _top=False)
            made.Label = label
        except Exception as exc:
            warn("paste: %s stays a plain solid: %s" % (here.Label, exc))


def paste(doc, sources, parent=None):
    """Copies of `sources` (components or bodies of another open design) in `parent` (None:
    the root) of `doc`, each with its own features, standing where the copied one stands in its
    design. Raises ValueError with the reason. No undo step of its own, not recomputed.
    Returns the copies."""
    from . import instances, joints_carry, mirrored_part

    wanted, origins = [], []
    for source in sources:
        if source.Document is doc:
            raise ValueError(tr("That is in this design already."))
        if components.is_component(source):
            if instances.is_nested_holder(source):
                real = instances.definition(instances.nested_source(source) or source)
            elif instances.is_mirrored(source) and _worked_on(source):
                real = source  # (its own steps come along, on the solid as it is)
            else:
                real = instances.definition(source)
        else:
            real = instances.source_body(source) or source
        if real is None:
            raise ValueError(
                tr("The original of {name} was deleted: it cannot be copied.", name=source.Label)
            )
        wanted.append((source, real))
        if not any(real is o for o in origins):
            origins.append(real)
    made = []
    for source, real in wanted:  # one by one: two copies of one component are two parts here
        labels = {c.Label for c in components.list_components(doc)}
        names = {}
        copied = copy_between(doc, [real], names)[0]
        current = components.container_of(copied)
        if current is not None and current is not parent:
            current.removeObject(copied)
        if parent is not None and components.container_of(copied) is not parent:
            parent.addObject(copied)
        outer = components._container_placement(parent)
        turned = _mirror_of(source) if real is not source else None
        if turned is not None:
            place, base, normal = turned
        else:
            place = instances.global_placement(source)
        copied.Placement = outer.inverse().multiply(place)
        if components.is_component(copied):
            components.mark(copied)
            _relink_files(real, copied)
            if turned is not None:
                copied.Label = source.Label
                doc.recompute()
                mirrored_part.turn_over(copied, base, normal)
            if copied.Label in labels:
                copied.Label = core.paste_new_label(copied.Label, labels)
            instances._step_before_its_features(copied)
            if turned is None and joints_carry.needs(real, copied):  # (a Mirror has no joints either)
                doc.recompute()
                joints_carry.carry_inside(real, copied, names)
            if turned is None:
                _mirrored_from_outside(doc, real, copied)
        else:
            taken = [b.Label for b in components.bodies_in(doc, parent) if b is not copied]
            if copied.Label in taken:
                copied.Label = core.body_label(taken)
        made.append(copied)
        log("%s copied from %s" % (copied.Label, real.Document.Label))
    return made
