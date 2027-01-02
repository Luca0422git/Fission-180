# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad's project file (.kicad_pro, JSON): the net classes, the board's limits and how bad each finding is.

    rules = pro.read(text, custom)         text = pro.write(rules, name)

`custom` is the text of the .kicad_dru file beside it (kept as it is in Rules.custom). All else that is in the project
file stays, unchanged, in Rules.project and is written again."""

import copy
import json

from .. import model
from ..units import mm
from ...i18n import tr


class ProjectFileError(ValueError):
    """The project file is damaged; the text says what."""


# Rules field -> the key in board / design_settings / rules
LIMITS = {
    "clearance": "min_clearance", "track": "min_track_width", "connection": "min_connection",
    "annular": "min_via_annular_width", "via": "min_via_diameter", "drill": "min_through_hole_diameter",
    "micro_via": "min_microvia_diameter", "micro_drill": "min_microvia_drill", "hole_to_hole": "min_hole_to_hole",
    "hole_clearance": "min_hole_clearance", "edge_clearance": "min_copper_edge_clearance",
    "silk_clearance": "min_silk_clearance", "text_height": "min_text_height", "text_thickness": "min_text_thickness",
    "max_error": "max_error",
}
OLD_LIMITS = {"min_via_annulus": "min_via_annular_width"}  # KiCad 6
# NetClass field -> the key in net_settings / classes
SIZES = {
    "clearance": "clearance", "track": "track_width", "via": "via_diameter", "via_drill": "via_drill",
    "micro_via": "microvia_diameter", "micro_via_drill": "microvia_drill", "pair_width": "diff_pair_width",
    "pair_gap": "diff_pair_gap", "pair_via_gap": "diff_pair_via_gap",
}
# what KiCad writes for the Default class when nobody has changed it
PLAIN = {"schematic_color": "rgba(0, 0, 0, 0.000)", "pcb_color": "rgba(0, 0, 0, 0.000)", "line_style": 0, "bus_width": 12,
         "wire_width": 6}
LAST = 2147483647  # the priority KiCad gives the Default class


def _nm(value, key):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not -2147.0 < value < 2147.0:
        raise ProjectFileError(tr("The project file is damaged: {key} is no length ({found}).", key=key, found="%r" % (value,)))
    return int(round(value * 1e6))


def _dict(owner, key):
    """owner[key] as a dict, {} where it is missing or null."""
    value = owner.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ProjectFileError(tr("The project file is damaged in '{key}'.", key=key))
    return value


def _list(owner, key):
    value = owner.get(key)
    if value is None:
        return []
    if not isinstance(value, list):
        raise ProjectFileError(tr("The project file is damaged in '{key}'.", key=key))
    return value


def _constant(word):
    raise ProjectFileError(tr("The project file is damaged: {word} stands where a number should be.", word=word))


def color(text):
    """"rgba(255, 0, 0, 0.502)" -> "#ff000080"; "" for one that cannot be seen (KiCad's "no colour")."""
    try:
        inside = text[text.index("(") + 1 : text.index(")")].split(",")
        red, green, blue = (max(0, min(255, int(float(x)))) for x in inside[:3])
        alpha = float(inside[3]) if len(inside) > 3 else 1.0
    except (ValueError, IndexError, AttributeError, TypeError):
        return ""
    return "#%02x%02x%02x%02x" % (red, green, blue, max(0, min(255, round(alpha * 255)))) if alpha > 0 else ""


def _color_text(text):
    if not text:
        return "rgba(0, 0, 0, 0.000)"
    alpha = int(text[7:9], 16) / 255 if len(text) > 7 else 1.0
    return "rgba(%d, %d, %d, %.3f)" % (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16), alpha)


def _class(data):
    if not isinstance(data, dict) or not isinstance(data.get("name"), str):
        raise ProjectFileError(tr("The project file is damaged: a net class without a name."))
    one = model.NetClass(name=data["name"])
    rest = dict(data)
    rest.pop("name")
    for field, key in SIZES.items():
        value = rest.pop(key, None)
        if value is None:
            one.inherits.append(field)
        else:
            setattr(one, field, _nm(value, tr("{key} of {netclass}", key=key, netclass=one.name)))
    one.color = color(rest.get("pcb_color"))
    priority = rest.pop("priority", None)
    if isinstance(priority, int):
        one.priority = priority
    nets = rest.pop("nets", None) or []  # (KiCad 6: the nets stood in the class)
    one.extra = {key: value for key, value in rest.items() if one.name != "Default" or PLAIN.get(key) != value}
    return one, [str(net) for net in nets], priority is None


def _float(text):
    value = float(text)
    return value if abs(value) < 1e300 else _constant(text)


def read(text, custom=""):
    """The Rules of a .kicad_pro file's text."""
    if not isinstance(text, str) or not text.strip():
        raise ProjectFileError(tr("The project file is empty."))
    try:
        data = json.loads(text, parse_constant=_constant, parse_float=_float)
    except json.JSONDecodeError as error:
        raise ProjectFileError(tr("The project file is damaged in line {line}: {problem}.", line="%d" % error.lineno, problem=error.msg)) from error
    except RecursionError as error:
        raise ProjectFileError(tr("The project file is damaged: too much inside each other.")) from error
    if not isinstance(data, dict):
        raise ProjectFileError(tr("This is no project file of KiCad."))
    rules = model.Rules(custom=custom)
    settings = _dict(_dict(data, "board"), "design_settings")
    limits = _dict(settings, "rules")
    for old, new in OLD_LIMITS.items():
        if old in limits:
            limits.setdefault(new, limits[old])
            del limits[old]
    for field, key in LIMITS.items():
        if limits.get(key) is not None:
            setattr(rules, field, _nm(limits.pop(key), key))
    if isinstance(limits.get("min_resolved_spokes"), int):
        rules.spokes = limits.pop("min_resolved_spokes")
    if settings.get("rule_severities") is not None:
        rules.severities = {str(k): str(v) for k, v in _dict(settings, "rule_severities").items()}
        del settings["rule_severities"]
    rules.exclusions = [
        str(one[0]) if isinstance(one, list) and one else str(one) for one in _list(settings, "drc_exclusions")
    ]
    own = data.pop("fission180", None)
    if isinstance(own, dict):
        rules.exclusions += [str(x) for x in _list(own, "exclusions")]
        rules.measured = {str(key): value for key, value in _dict(own, "measured").items() if type(value) in (int, float)}
    erc = _dict(data, "erc")
    if erc.get("rule_severities") is not None:
        rules.erc_severities = {str(k): str(v) for k, v in _dict(erc, "rule_severities").items()}
        del erc["rule_severities"]
    if erc.get("pin_map"):
        rules.pin_map = erc.pop("pin_map")
    nets = _dict(data, "net_settings")
    classes, no_order = [], []
    for raw in _list(nets, "classes"):
        one, inside, bare = _class(raw)
        classes.append(one)
        no_order.append(bare)
        for net in inside:
            if one.name != "Default":
                rules.assignments.setdefault(net, []).append(one.name)
    if classes:
        nets.pop("classes")
        classes.sort(key=lambda one: one.name != "Default")
        if classes[0].name != "Default":
            classes.insert(0, model.NetClass())
        default = classes[0]
        default.inherits, default.priority = [], 0  # (it comes last whatever its number)
        others = classes[1:]
        if others and all(no_order):  # (up to KiCad 8: the order of the list)
            for index, one in enumerate(others):
                one.priority = index
        for one in others:
            for field in one.inherits:
                setattr(one, field, getattr(default, field))
        rules.classes = classes
    for net, names in _dict(nets, "netclass_assignments").items():
        names = [names] if isinstance(names, str) else [str(x) for x in names or []]
        rules.assignments.setdefault(net, []).extend(x for x in names if x not in rules.assignments.get(net, []))
    nets.pop("netclass_assignments", None)
    for one in _list(nets, "netclass_patterns"):
        if not isinstance(one, dict):
            raise ProjectFileError(tr("The project file is damaged in 'netclass_patterns'."))
        rules.patterns.append([str(one.get("pattern", "")), str(one.get("netclass", ""))])
    nets.pop("netclass_patterns", None)
    rules.project = data
    return rules


def _under(owner, key):
    """owner[key], made a dict where it is none."""
    if not isinstance(owner.get(key), dict):
        owner[key] = {}
    return owner[key]


def _mm(length):
    return round(mm(length), 6)


def _class_data(one, index):
    data = dict(one.extra)
    data["name"] = one.name
    for field, key in SIZES.items():
        if field not in one.inherits:
            data[key] = _mm(getattr(one, field))
    if color(data.get("pcb_color")) != one.color:
        data["pcb_color"] = _color_text(one.color)
    data["priority"] = LAST if index == 0 else one.priority
    if index == 0:
        data = {**PLAIN, **data}
    return dict(sorted(data.items()))


def write(rules, name=""):
    """The text of a .kicad_pro file. `name`: the project's, without the ending."""
    data = copy.deepcopy(rules.project)
    meta = _under(data, "meta")
    meta.setdefault("version", 3)
    if name:
        meta["filename"] = name + ".kicad_pro"
    settings = _under(_under(data, "board"), "design_settings")
    settings.setdefault("meta", {"version": 2})
    limits = _under(settings, "rules")
    for field, key in LIMITS.items():
        limits[key] = _mm(getattr(rules, field))
    limits["min_resolved_spokes"] = rules.spokes
    if rules.severities:
        settings["rule_severities"] = dict(sorted(rules.severities.items()))
    # KiCad knows an accepted finding by its rule, place and things; ours go along under our own name
    have = settings.get("drc_exclusions") or []
    kept = [one for one in have if (str(one[0]) if isinstance(one, list) and one else str(one)) in rules.exclusions]
    settings["drc_exclusions"] = kept
    known = {str(one[0]) if isinstance(one, list) and one else str(one) for one in kept}
    ours = [one for one in rules.exclusions if one not in known]
    if ours or rules.measured:
        data["fission180"] = dict({"exclusions": ours} if ours else {}, **({"measured": dict(rules.measured)} if rules.measured else {}))
    if rules.erc_severities or rules.pin_map:
        erc = _under(data, "erc")
        erc.setdefault("meta", {"version": 0})
        if rules.erc_severities:
            erc["rule_severities"] = dict(sorted(rules.erc_severities.items()))
        if rules.pin_map:
            erc["pin_map"] = rules.pin_map
    nets = _under(data, "net_settings")
    nets.setdefault("meta", {"version": 4})
    nets["classes"] = [_class_data(one, index) for index, one in enumerate(rules.classes or [model.NetClass()])]
    nets["netclass_assignments"] = {net: list(names) for net, names in sorted(rules.assignments.items())} or None
    nets["netclass_patterns"] = [{"netclass": name_, "pattern": pattern} for pattern, name_ in rules.patterns]
    return json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"


def class_of(rules, net):
    """The NetClass whose values hold for a net: each value from the first of its classes (by priority) that sets it, at
    last from Default. Its name is the classes' names joined with ","."""
    names = classes_of(rules, net)
    default = rules.classes[0] if rules.classes else model.NetClass()
    known = {one.name: one for one in rules.classes}
    chain = sorted((known[name] for name in names if name in known and name != default.name), key=lambda one: one.priority)
    if not chain:
        return default
    if len(chain) == 1 and not chain[0].inherits:
        return chain[0]
    out = chain[0].copy()
    out.name, out.inherits = ",".join(one.name for one in chain), []
    for field in SIZES:
        source = next((one for one in chain if field not in one.inherits), default)
        setattr(out, field, getattr(source, field))
    return out


def classes_of(rules, net):
    """The names of the classes a net is in: those given to it by name, then those by pattern."""
    names = list(rules.assignments.get(net, ()))
    for pattern, name in rules.patterns:
        if name not in names and matches(pattern, net):
            names.append(name)
    return names or ["Default"]


def matches(pattern, net):
    """KiCad's patterns: * any text, ? one letter, else the whole name (upper and lower case count)."""
    if "*" not in pattern and "?" not in pattern:
        return pattern == net
    # (by hand, not as a regular expression: a pattern with many * can never take long)
    at = here = 0
    star = mark = -1
    while here < len(net):
        if at < len(pattern) and pattern[at] == "*":
            star, mark = at, here
            at += 1
        elif at < len(pattern) and pattern[at] in ("?", net[here]):
            at += 1
            here += 1
        elif star >= 0:
            mark += 1
            at, here = star + 1, mark
        else:
            return False
    return all(x == "*" for x in pattern[at:])


def excluded(rules, finding):
    """Has the person accepted this finding, here (Finding.key()) or in KiCad ("rule|x|y|uuid|uuid")?"""
    if finding.key() in rules.exclusions:
        return True
    things = set(finding.items)
    for one in rules.exclusions:
        parts = one.split("|")
        if len(parts) >= 4 and parts[0] == finding.rule and parts[1].lstrip("-").isdigit() and parts[2].lstrip("-").isdigit():
            uids = {x for x in parts[3:] if x and x != "00000000-0000-0000-0000-000000000000"}
            if uids and uids == things:
                return True
    return False
