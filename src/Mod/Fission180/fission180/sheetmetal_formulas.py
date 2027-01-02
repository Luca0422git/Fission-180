# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sheet metal or plastic rule's length given as one of the design's parameters ("sheet",
"gap * 2").

A rule's lengths are numbers or formulas in Thickness, kept as text in the rule store. A
parameter's name typed there was worked out once and forgotten: the parameter changed, and the
sheet stayed as thick as it was. Such a length now has a hidden property of its own on the store
(one per rule and field) that holds the formula, so the design's steps follow it as they follow
any other formula, and Change Parameters knows what uses the parameter.

In a rule's dict ``rule["formulas"]`` is {field: {"text": as typed, "value": the text of the
number it gives now}}; ``rule[field]`` is that number, so whoever reads or changes a field needs
to know nothing about formulas (a field set to something else drops its formula). A store is
sheetmetal.py's or plastic.py's: ``RulesJson``, a list of rules.
"""

import json
import re
import zlib

from . import sheetmetal_core as core, warn
from .i18n import tr

KEY = "formulas"
_WORD = re.compile(r"(?<![\w.])thickness(?!\w)", re.IGNORECASE)


def _prop(name, field):
    """The store's property for one length of the rule `name` (any text can be a name)."""
    return "Rule%08x_%s" % (zlib.crc32(name.encode("utf-8")), field)


def _text_of(mm, units):
    return repr(round(float(mm) / core.MM_PER_UNIT[units], 9))


def fill(store, rule):
    """`rule` (as the store holds it) with the numbers its formulas give now."""
    from . import parameters_core

    start = _prop(rule["name"], "")
    for prop, formula in store.ExpressionEngine:
        if not prop.startswith(start):
            continue
        field = prop[len(start):]
        rule[field] = _text_of(getattr(store, prop).Value, rule.get("units", "mm"))
        rule.setdefault(KEY, {})[field] = {
            "text": parameters_core.from_freecad(formula),
            "value": rule[field],
        }
    return rule


def of(rule):
    """{field: formula as typed} of the lengths of `rule` that follow a parameter."""
    return {
        field: entry["text"]
        for field, entry in (rule.get(KEY) or {}).items()
        if rule.get(field) == entry["value"]
    }


def forget(rule, field):
    """A length of `rule` is about to be given anew (the same number may be put in its place)."""
    rule[KEY] = {key: entry for key, entry in (rule.get(KEY) or {}).items() if key != field}


def plain(rule):
    """`rule` without its formulas (the numbers stay): for the library, which has no parameters."""
    return {key: value for key, value in rule.items() if key != KEY}


def put(doc, rule, field, text):
    """Give a length of `rule` a text that names parameters of the design: True when it did, False
    when it names none (a number or a formula in Thickness, the caller's to read). Raises
    ValueError with the reason."""
    from . import parameters

    text = str(text).strip()
    names = set(parameters.user_names(doc))
    said = parameters._names_in(text) & names
    if field != "thickness":  # (there Thickness is the rule's own, whatever parameters there are)
        said = {name for name in said if not _WORD.fullmatch(name)}
        if said and _WORD.search(text):
            raise ValueError(
                tr("'{formula}' has both Thickness and a parameter: use one of them in a formula (a "
                "parameter for the thickness works in both)", formula=text)
            )
    if not said:
        return False
    units = rule.get("units", "mm")
    value = _text_of(parameters.read(doc, text, "length", unit=units).value, units)
    rule[field] = value
    rule[KEY] = dict(rule.get(KEY) or {}, **{field: {"text": text, "value": value}})
    return True


def write(store, rules):
    """`rules` (every rule of the design) are the store's now: their formulas go into its hidden
    properties, the rest into RulesJson."""
    from . import parameters

    wanted = {}
    for rule in rules:
        for field, text in of(rule).items():
            wanted[_prop(rule["name"], field)] = (rule, field, text)
    for prop in store.PropertiesList:
        if re.match(r"Rule[0-9a-f]{8}_", prop) and prop not in wanted:
            store.setExpression(prop, None)
            store.removeProperty(prop)
    held = dict(store.ExpressionEngine)
    names = parameters.user_names(store.Document) if wanted else None
    for prop, (rule, field, text) in wanted.items():
        try:
            if prop not in store.PropertiesList:
                store.addProperty("App::PropertyLength", prop, "Rules", rule["name"], 4)
            units = rule.get("units", "mm")
            setattr(store, prop, float(rule[field]) * core.MM_PER_UNIT[units])
            if held.get(prop) is None or parameters.core.from_freecad(held[prop]) != text:
                parameters._set(store, prop, text, names, unit=units)
        except Exception as exc:  # (a rule brought in with a part: its parameter is not here)
            warn("rule '%s': %s keeps its value: %s" % (rule["name"], field, exc))
    store.RulesJson = json.dumps([plain(rule) for rule in rules])


def read(store):
    """The rules a store holds, a length that follows a parameter with the value it has now."""
    rules = json.loads(store.RulesJson or "[]")
    return [fill(store, r) for r in rules if isinstance(r, dict) and r.get("name")]


def parameter_changed(store):
    """A parameter a rule may follow has another value (params_recompute, before a recompute):
    every step that reads the rule is computed again (only the flanges link the store)."""
    from . import plastic, sheetmetal

    before = {rule["name"]: rule for rule in read(store)}
    store.recompute()
    for rule in read(store):
        if any(rule[field] != before[rule["name"]].get(field) for field in of(rule)):
            home = plastic if store.Name.startswith(plastic.STORE_NAME) else sheetmetal
            home.rule_changed(store.Document, rule["name"])
