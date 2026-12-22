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
from . import parameters_core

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
    unit = _BASE_UNIT[row["kind"]]
    return ("%r %s" % (float(row["value"]), unit)).strip()


def _free_name(name, taken):
    n = 1
    while "%s_%d" % (name, n) in taken:
        n += 1
    return "%s_%d" % (name, n)


def _bring(doc, name, rows, names, busy=()):
    """The user parameter `name` of the other design (`rows`: its parameters by name) in
    `doc`; the ones its formula uses first. `names`: {there: here}, filled in. Returns its
    name here."""
    if name in names:
        return names[name]
    row = rows[name]
    formula = row["expression"]
    for word in sorted(_words(formula)):
        if word in rows and word != name and word not in busy:
            _bring(doc, word, rows, names, tuple(busy) + (name,))

    def here(match):
        return names.get(match.group(0), match.group(0))

    text = re.sub(r"\w+", here, formula) if formula else ""
    present = {r["name"]: r for r in parameters.user_rows(doc) + parameters.derived_rows(doc)}
    old = present.get(name)
    if (
        old is not None
        and old["kind"] == row["kind"]
        and abs(old["value"] - row["value"]) < 1e-9 * max(1.0, abs(row["value"]))
        and (old["expression"] or "") == text
    ):
        names[name] = name
        return name
    taken = set(parameters.user_names(doc))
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
        raise ValueError("The parameter %s could not be copied." % name)
    names[name] = wanted
    return wanted


def merge_parameters(doc, other, new):
    """The user parameters the copied objects `new` use, taken into `doc`'s own set; the
    copied set goes. Returns {name in the other design: name here}."""
    sets = [o for o in new if _is_set_copy(o)]
    if not sets:
        return {}
    rows = {r["name"]: r for r in parameters.derived_rows(other) + parameters.user_rows(other)}
    names = {}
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
    for obj in [o for o in (doc.getObject(n) for n in new) if o is not None]:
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


def twins(source, copied):
    """[(object, its copy)] for `source` and every component and body in it. FreeCAD copies a
    component's content in the same order, so this holds whatever it is called."""
    kinds = (components.PART, components.BODY)
    found = [(source, copied)]
    if components.is_component(source):
        there = [o for o in source.Group if o.TypeId in kinds]
        here = [o for o in copied.Group if o.TypeId in kinds]
        for a, b in zip(there, here):
            found += twins(a, b)
    return found


def _same_labels(source, copied):
    """FreeCAD numbers a copy's label when the name is taken (Body001): the copies keep the
    names they have in their own design (Body1 in every component, as in Fusion)."""
    for original, made in twins(source, copied):
        if made.Label != original.Label:
            made.Label = original.Label


# -- the copy ----------------------------------------------------------------------------------
def copy_between(doc, sources):
    """``doc.copyObject`` of `sources`, objects of another open design, with what they use,
    tidied up (see the module's text). Returns the copies, in order. The caller holds the undo
    step and recomputes."""
    other = sources[0].Document
    before = {o.Name for o in doc.Objects}
    made_set = False
    if parameters.container(other) is not None and parameters.container(doc) is None:
        parameters.container(doc, create=True)  # else the copied set would become this one's
        made_set = True
    copies = doc.copyObject(list(sources), True)
    if not isinstance(copies, (list, tuple)):
        copies = [copies]
    copies = list(copies)
    new = [o for o in doc.Objects if o.Name not in before]
    for source, copied in zip(sources, copies):
        _same_labels(source, copied)
    names = [o.Name for o in new if o.Name != parameters_core.CONTAINER]
    cut_loose(doc, copies, names)
    merge_parameters(doc, other, [o for o in (doc.getObject(n) for n in names) if o is not None])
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


def paste(doc, sources, parent=None):
    """Copies of `sources` (components or bodies of another open design) in `parent` (None:
    the root) of `doc`, each with its own features, standing where the copied one stands in its
    design. Raises ValueError with the reason. No undo step of its own, not recomputed.
    Returns the copies."""
    from . import design_insert, instances

    wanted, origins = [], []
    for source in sources:
        if source.Document is doc:
            raise ValueError("That is in this design already.")
        if components.is_component(source):
            if instances.is_mirrored(source) or instances.is_nested_holder(source):
                raise ValueError(
                    "%s is a mirrored copy or a part inside a copy, with no features of its own: "
                    "copy the original (or the whole component it is in)." % source.Label
                )
            real = instances.definition(source)
        else:
            real = instances.source_body(source) or source
        if real is None:
            raise ValueError("The original of %s was deleted: it cannot be copied." % source.Label)
        wanted.append((source, real))
        if not any(real is o for o in origins):
            origins.append(real)
    made = []
    for source, real in wanted:  # one by one: two copies of one component are two parts here
        labels = {c.Label for c in components.list_components(doc)}
        copied = copy_between(doc, [real])[0]
        current = components.container_of(copied)
        if current is not None and current is not parent:
            current.removeObject(copied)
        if parent is not None and components.container_of(copied) is not parent:
            parent.addObject(copied)
        outer = components._container_placement(parent)
        copied.Placement = outer.inverse().multiply(instances.global_placement(source))
        if components.is_component(copied):
            components.mark(copied)
            _relink_files(real, copied)
            if copied.Label in labels:
                copied.Label = core.paste_new_label(copied.Label, labels)
            instances._step_before_its_features(copied)
        else:
            taken = [b.Label for b in components.bodies_in(doc, parent) if b is not copied]
            if copied.Label in taken:
                copied.Label = core.body_label(taken)
        made.append(copied)
        log("%s copied from %s" % (copied.Label, real.Document.Label))
    return made
