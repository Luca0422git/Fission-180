# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a design keeps its sheet metal rules, and which bodies are sheet metal (FreeCAD,
no Qt: the golden-model builder, headless tests and the dialogs all use this).

The contract of the SHEET METAL builders (wave 6; extend it, never rename or remove):

- A design's rules live in one hidden ``App::FeaturePython`` named ``SheetMetalRules``
  (``RulesJson``: a JSON list of rule dicts, sheetmetal_core.FIELDS; ``ActiveRule``: the
  rule new sheet metal in the root component gets). A design that never used sheet metal has
  no such object; it is made on first use with the library's default rule in it (Fusion: a
  design starts with the default rule "In This Design").
- Copying objects that link the store (Insert a design, Paste New) brings a copy of it under
  another name (``SheetMetalRules001``...): its rules count as the design's too (QA, wave 6).
- A component (``App::Part``) may carry ``Fission180SheetMetalRule``: its active rule (Fusion
  keeps the active rule per component). The root component's is ``ActiveRule`` above.
- A **sheet metal body** is a ``PartDesign::Body`` with a non-empty
  ``Fission180SheetMetalRule`` property: the name of the rule it follows. Its solid is made of
  flat walls and cylindrical bends of the rule's thickness (what the unfolder reads).

    rules_object(doc, create=False)    the store, made on demand
    design_rules(doc)                  the rules "In This Design" (dicts, as stored)
    find_rule(doc, name)               one of them, or None
    save_rule(doc, rule)               add or replace by name; recomputes bodies that use it
    delete_rule(doc, name)             refused (ValueError) while a body uses it
    active_rule_name(doc, component)   the component's active rule (root: None)
    set_active_rule(doc, name, component)
    is_sheet_metal_body(body)
    make_sheet_metal_body(body, rule_name)
    body_rule_name(body)
    rule_for_body(body)                the body's rule, evaluated (lengths in mm, floats)
    sheet_metal_bodies(doc)
    find_sheet_body(doc, active, component)   the body a SHEET METAL tool works on (or None)
"""

import json

from . import bodies, log, sheetmetal_core as core, sheetmetal_formulas as formulas, warn
from .i18n import tr

STORE_NAME = "SheetMetalRules"
RULE_PROP = "Fission180SheetMetalRule"


def default_rule_name(doc):
    """The rule a design without rules of its own starts with, in the design's units."""
    from . import design_units

    return core.DEFAULT_RULE_INCH if design_units.design_is_inch(doc) else core.DEFAULT_RULE


def rules_object(doc, create=False):
    """The design's rule store, or None. create=True makes it (with the default rule)."""
    if doc is None:
        return None
    obj = doc.getObject(STORE_NAME)
    if obj is not None or not create:
        return obj
    obj = doc.addObject("App::FeaturePython", STORE_NAME)
    obj.Label = "Sheet Metal Rules"
    obj.addProperty("App::PropertyString", "RulesJson", "SheetMetal", "The design's rules")
    obj.addProperty("App::PropertyString", "ActiveRule", "SheetMetal", "Root component's rule")
    obj.RulesJson = json.dumps([core.library_rule(default_rule_name(doc))])
    obj.ActiveRule = default_rule_name(doc)
    for prop in ("RulesJson", "ActiveRule"):
        try:
            obj.setEditorMode(prop, 2)
        except Exception:
            pass
    try:
        view = obj.ViewObject
        if view is not None:
            view.ShowInTree = False
    except Exception:
        pass
    return obj


def _stray_stores(doc):
    """Rule stores that came in with copied objects: FreeCAD copies the store a flange links
    (Insert a design, Paste New of a component) under another name (SheetMetalRules001...).
    Their rules belong to the design too (the inserted parts follow them)."""
    found = []
    for obj in doc.Objects:
        if (
            obj.Name != STORE_NAME
            and obj.Name.startswith(STORE_NAME)
            and obj.TypeId == "App::FeaturePython"
            and "RulesJson" in obj.PropertiesList
        ):
            found.append(obj)
    return found


def design_rules(doc):
    """The rules In This Design: the store's, then those only a copied store has (an
    inserted design's own rules; the next save_rule keeps them in the store)."""
    obj = rules_object(doc)
    rules = [core.library_rule(default_rule_name(doc))]
    if obj is not None:
        try:
            rules = formulas.read(obj)
        except Exception as exc:
            warn("sheet metal rules of %s unreadable: %s" % (doc.Name, exc))
    names = {r["name"] for r in rules}
    for stray in _stray_stores(doc):
        try:
            extra = formulas.read(stray)
        except Exception:
            continue
        for rule in extra:
            if rule["name"] not in names:
                rules.append(rule)
                names.add(rule["name"])
    return rules


def find_rule(doc, name):
    for rule in design_rules(doc):
        if rule["name"] == name:
            return dict(rule)
    return None


def _uses(doc, name):
    return [b for b in sheet_metal_bodies(doc, used_up=True) if body_rule_name(b) == name]


def rule_changed(doc, name):
    """The bodies that follow the rule `name` are to be computed again."""
    for body in _uses(doc, name):
        for feature in getattr(body, "Group", []):
            try:
                feature.touch()
            except Exception:
                pass


def save_rule(doc, rule):
    """Add the rule to the design or replace the one with its name. The bodies that follow it
    are marked to recompute (their steps read rule_for_body when they run)."""
    problems = core.validate(rule)
    if problems:
        raise ValueError(problems[0])
    obj = rules_object(doc, create=True)
    rules = [r for r in design_rules(doc) if r["name"] != rule["name"]]
    rules.append(dict(rule))
    formulas.write(obj, rules)
    rule_changed(doc, rule["name"])
    log("sheet metal rule '%s' saved" % rule["name"])


def delete_rule(doc, name):
    users = _uses(doc, name)
    if users:
        raise ValueError(
            tr("'{name}' is used by {bodies}; give those bodies another rule first", name=core.rule_label(name), bodies=", ".join(b.Label for b in users))
        )
    obj = rules_object(doc)
    if obj is None:
        return
    formulas.write(obj, [r for r in design_rules(doc) if r["name"] != name])
    for stray in _stray_stores(doc):
        try:
            held = formulas.read(stray)
            kept = [r for r in held if r["name"] != name]
            if len(kept) != len(held):
                formulas.write(stray, kept)
        except Exception:
            pass


def active_rule_name(doc, component=None):
    if component is not None and getattr(component, RULE_PROP, ""):
        return getattr(component, RULE_PROP)
    obj = rules_object(doc)
    if obj is not None and obj.ActiveRule:
        return obj.ActiveRule
    return default_rule_name(doc)


def set_active_rule(doc, name, component=None):
    if component is not None:
        if not hasattr(component, RULE_PROP):
            component.addProperty("App::PropertyString", RULE_PROP, "SheetMetal", "Active rule")
        setattr(component, RULE_PROP, name)
        return
    rules_object(doc, create=True).ActiveRule = name


def is_sheet_metal_body(body):
    return bodies.is_body(body) and bool(getattr(body, RULE_PROP, ""))


def body_rule_name(body):
    return getattr(body, RULE_PROP, "") if body is not None else ""


def make_sheet_metal_body(body, rule_name):
    """Flag the body as sheet metal following rule_name (copied into the design from the
    library when the design does not have it yet)."""
    doc = body.Document
    if rules_object(doc) is None:
        # the design keeps its own copy of its rules (a later library change leaves it alone)
        rules_object(doc, create=True)
    if find_rule(doc, rule_name) is None:
        rule = core.library_rule(rule_name)
        if rule is None:
            raise ValueError(tr("no sheet metal rule named '{name}'", name=core.rule_label(rule_name)))
        save_rule(doc, rule)
    if not hasattr(body, RULE_PROP):
        body.addProperty("App::PropertyString", RULE_PROP, "SheetMetal", "Sheet metal rule")
    setattr(body, RULE_PROP, rule_name)


def follow_copied(body, source):
    """A copy of a sheet metal body (Create Copy, a Pattern or Mirror of bodies, the other
    piece of a Split Body) is sheet metal too, by the rule its shape comes from: Flange, Unfold
    and Flat Pattern take it. (Until 2026-12-22 they asked to convert it first.) The copy step
    calls this when it computes; without the original the copy keeps the rule it has."""
    if body is None or source is None or body is source:
        return
    try:
        rule = body_rule_name(source)
        if not rule or body_rule_name(body) == rule:
            return
        if RULE_PROP not in body.PropertiesList:
            body.addProperty("App::PropertyString", RULE_PROP, "SheetMetal", "Sheet metal rule")
        setattr(body, RULE_PROP, rule)
    except Exception as exc:
        warn("the copy %s was not made sheet metal: %s" % (body.Label, exc))


def rule_for_body(body):
    """The body's rule with lengths in mm (sheetmetal_core.evaluated). A body whose rule was
    removed from the design gets the default rule (and a warning)."""
    doc = body.Document
    name = body_rule_name(body) or active_rule_name(doc)
    rule = find_rule(doc, name) or core.library_rule(name)
    if rule is None:
        warn("sheet metal rule '%s' of %s not found; using the default" % (name, body.Label))
        rule = core.library_rule(core.DEFAULT_RULE)
    return core.evaluated(rule)


def sheet_metal_bodies(doc, used_up=False):
    """The sheet metal bodies of the design; not the ones a step used up (a Combine's tools,
    Join by Bend's other body: they are not in the design) unless `used_up` (a rule renamed or
    deleted must follow them too: they come back when that step goes)."""
    found = bodies.list_bodies(doc) if used_up else bodies.present_bodies(doc)
    return [b for b in found if is_sheet_metal_body(b)]


def find_sheet_body(doc, active=None, component=None, exclude=()):
    """The sheet metal body a SHEET METAL tool works on (sm-forming, wave 6): the active body
    when it is sheet metal, else the first sheet metal body of the component (None: the
    active one, or the root) that exists at the history marker, else None. SOLID tools keep
    using commands.find_body, which takes sheet metal bodies too. `exclude`: bodies passed
    over (a dialog's own preview body, QA)."""
    if doc is None:
        return None
    if active is not None and is_sheet_metal_body(active) and active not in exclude:
        return active
    try:
        from . import components

        if component is None:
            component = components.active_component(doc)
        candidates = components.bodies_in(doc, component)
    except Exception:
        candidates = bodies.list_bodies(doc)
    gone = bodies.unlisted(doc)  # (a used-up body is not in the design)
    for body in candidates:
        if not is_sheet_metal_body(body) or body in exclude or body.Name in gone:
            continue
        if body.Tip is None and any(o.isDerivedFrom("PartDesign::Feature") for o in body.Group):
            continue  # rolled back before its first step: not made yet at the marker
        return body
    return None
