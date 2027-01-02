# SPDX-License-Identifier: LGPL-2.1-or-later
"""A person's own design rules: the text of a .kicad_dru file (Rules.custom), read after KiCad's published description.

    read(text) -> RuleFile: .rules [Rule] in the file's order (**the last one that fits counts**, as in KiCad),
                  .problems [sentence]: what of the file is not understood. Never silent: drc.check() says each of them.
    Rule.fits(a, b, layer, env) -> bool: does the condition hold for the item `a` (and its neighbour `b`, or None)?

An item is a drc.Node: `.type` ("Track", "Via", "Pad", "Zone", "Text", "Graphic", "Footprint"), `.net`, `.layers`, `.obj`
(the model's object), `.owner` (the BoardFootprint it is part of, or None). `env` answers what is asked of the board:
`classes(net) -> [names]`, `in_area(node, name, whole)`, `in_courtyard(node, name, side, whole)`, `pair_name(net)`.

A condition is read into nested functions; a word that is not known makes the whole rule "not understood": half a
condition would check something that nobody asked for.
"""

import re
from dataclasses import dataclass, field
from fnmatch import fnmatchcase

from . import units
from .kicad import sexpr
from ..i18n import tr, trn


class NotUnderstood(ValueError):
    """What a rule holds that is not known here; the text is for the person."""


# what drc.py checks (constraint names of the file format); the value: how many items it is about
CONSTRAINTS = {
    "clearance": 2,
    "hole_clearance": 2,
    "hole_to_hole": 2,
    "edge_clearance": 2,
    "courtyard_clearance": 2,
    "silk_clearance": 2,
    "physical_clearance": 2,
    "physical_hole_clearance": 2,
    "track_width": 1,
    "annular_width": 1,
    "via_diameter": 1,
    "hole_size": 1,
    "connection_width": 1,
    "text_height": 1,
    "text_thickness": 1,
    "disallow": 1,
    "min_resolved_spokes": 1,
    "zone_connection": 2,
    "thermal_relief_gap": 2,
    "thermal_spoke_width": 2,
    "via_dangling": 1,
    "length": 1,
    "skew": 1,
    "via_count": 1,
    "track_angle": 1,
    "track_segment_length": 1,
    "diff_pair_gap": 2,
    "diff_pair_uncoupled": 2,
}
# read and kept, no check of ours looks at it (the pour uses the first ones from the zone's own values)
KNOWN_NOT_CHECKED = {
    "zone_connection": tr("how a pad joins a zone comes from the pad and the zone"),
    "thermal_relief_gap": tr("the gap of a thermal pad comes from the pad and the zone"),
    "thermal_spoke_width": tr("the width of the spokes comes from the pad and the zone"),
    "track_angle": tr("the angle between tracks is not checked"),
    "via_dangling": tr("it only changes how bad a loose via is"),
    "assertion": tr("free assertions are not checked"),
    "bridged_mask": tr("solder mask bridges follow the board's setting"),
    "solder_mask_expansion": tr("the mask's margin comes from the pad, the footprint and the board"),
    "solder_paste_abs_margin": tr("the paste's margin comes from the pad, the footprint and the board"),
    "solder_paste_rel_margin": tr("the paste's margin comes from the pad, the footprint and the board"),
    "creepage": tr("the way along the surface (creepage) is not checked"),
}
SEVERITIES = {"error": "error", "warning": "warning", "ignore": "ignore", "exclusion": "accepted"}  # (accepted: found, but not told as a mistake)
DISALLOW = (
    "track", "via", "through_via", "blind_via", "buried_via", "micro_via", "pad", "zone", "text", "graphic", "hole", "footprint",
)


@dataclass
class Constraint:
    kind: str
    min: float = None  # nm (or a plain number: min_resolved_spokes, via_count)
    opt: float = None
    max: float = None
    words: list = field(default_factory=list)  # disallow: what; zone_connection: how


@dataclass
class Rule:
    name: str
    constraints: dict = field(default_factory=dict)  # {kind: Constraint}
    condition: str = ""
    test: object = None  # the condition as a function, None: always
    layer: str = ""  # a layer's name, "outer", "inner"
    severity: str = ""  # "": as the finding's rule has it

    def on(self, layer):
        if not self.layer:
            return True
        if not layer or not layer.endswith(".Cu"):
            return self.layer == layer
        if self.layer in ("outer", "inner"):
            return (layer in ("F.Cu", "B.Cu")) == (self.layer == "outer")
        return fnmatchcase(layer, self.layer)

    def fits(self, a, b=None, layer="", env=None):
        if not self.on(layer):
            return False
        if self.test is None:
            return True
        return bool(self.test(a, b, layer, env)) or (b is not None and bool(self.test(b, a, layer, env)))


@dataclass
class RuleFile:
    rules: list = field(default_factory=list)
    problems: list = field(default_factory=list)

    def of(self, kind):
        """The rules with that constraint, the one that counts first."""
        return [(rule, rule.constraints[kind]) for rule in reversed(self.rules) if kind in rule.constraints]


# ------------------------------------------------------------------------------------------------- the file
def _no_comments(text):
    """A line that begins with # says nothing to the program."""
    return "\n".join("" if line.lstrip().startswith("#") else line for line in text.splitlines())


def read(text):
    out = RuleFile()
    if not (text or "").strip():
        return out
    try:
        found = sexpr.parse_all(_no_comments(text))
    except ValueError as error:
        out.problems.append(tr("The custom rules cannot be read: {error}", error=str(error)))
        return out
    for node in found:
        word = sexpr.name(node) if isinstance(node, list) else str(node)
        if word == "version":
            continue
        if word != "rule" or len(node) < 2:
            out.problems.append(tr('In the custom rules, "{word}" is not understood.', word=word))
            continue
        rule, problems = _rule(node)
        out.problems += problems
        if rule is not None:
            out.rules.append(rule)
    return out


def _rule(node):
    name = node[1] if not isinstance(node[1], list) else ""
    rule, problems, usable = Rule(name=str(name)), [], True

    def say(what):
        problems.append(tr('Custom rule "{name}": {problem}', name=name, problem=what))

    for child in node[2:]:
        word = sexpr.name(child) if isinstance(child, list) else str(child)
        if word == "layer" and len(child) > 1:
            rule.layer = str(child[1])
        elif word == "severity" and len(child) > 1:
            if child[1] in SEVERITIES:
                rule.severity = SEVERITIES[child[1]]
            else:
                say(tr('the severity "{severity}" is not known; the rule is left out.', severity=child[1]))
                usable = False
        elif word == "condition" and len(child) > 1:
            rule.condition = str(child[1])
            try:
                rule.test = compile_condition(rule.condition)
            except NotUnderstood as error:
                say(tr("{error} The rule is left out.", error=str(error)))
                usable = False
        elif word == "constraint" and len(child) > 1:
            kind = str(child[1])
            if kind in KNOWN_NOT_CHECKED:
                say(tr('"{kind}" is read but not checked: {reason}.', kind=kind, reason=KNOWN_NOT_CHECKED[kind]))
            elif kind not in CONSTRAINTS:
                say(tr('the constraint "{kind}" is not known and is left out.', kind=kind))
                continue
            try:
                rule.constraints[kind] = _constraint(kind, child[2:])
            except NotUnderstood as error:
                say(tr('the constraint "{kind}": {error} It is left out.', kind=kind, error=str(error)))
        elif word not in ("comment", "description"):
            say(tr('"{word}" is not understood.', word=word))
    if not usable:
        return None, problems
    return rule, problems


def _constraint(kind, parts):
    made = Constraint(kind)
    for part in parts:
        if not isinstance(part, list):
            made.words.append(str(part))
            continue
        word = sexpr.name(part)
        if word in ("min", "opt", "max") and len(part) > 1:
            text = "".join(str(x) for x in part[1:])
            setattr(made, word, _amount(text, plain=kind in ("min_resolved_spokes", "via_count", "track_angle")))
        elif word == "within_diff_pairs":
            made.words.append(word)
        else:
            raise NotUnderstood(tr('"{word}" is not understood.', word=word))
    if kind == "min_resolved_spokes" and made.words:
        made.min = _amount(made.words[0], plain=True)
    if kind == "disallow":
        unknown = [w for w in made.words if w not in DISALLOW]
        if unknown:
            raise NotUnderstood(tr('"{word}" is not something that can be kept out.', word=unknown[0]))
    return made


_AMOUNT = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+))\s*(mm|um|mils?|thou|in|\"|deg|°)?\s*$")
_FACTOR = {
    None: units.MM, "mm": units.MM, "um": 1000, "mil": units.MIL, "mils": units.MIL, "thou": units.MIL,
    "in": units.INCH, '"': units.INCH, "deg": 1, "°": 1,
}


def _amount(text, plain=False):
    """"0.2mm", "8mil" in nanometres; `plain`: a bare number."""
    found = _AMOUNT.match(str(text))
    if not found:
        raise NotUnderstood(tr('"{word}" is not a length.', word=text))
    number, unit = float(found.group(1)), found.group(2)
    if plain:
        return number
    return int(round(number * _FACTOR[unit]))


# -------------------------------------------------------------------------------------------- the conditions
_WORDS = re.compile(
    r"\s*(?:(?P<number>(?:\d+\.?\d*|\.\d+)\s*(?:mm|um|mils?|thou|in|deg|°)?(?![A-Za-z_]))"
    r"|(?P<text>'[^']*'|\"[^\"]*\")|(?P<word>[A-Za-z_][A-Za-z_0-9]*)|(?P<sign>==|!=|<=|>=|&&|\|\||[-+*/<>!().,;]))"
)


def _tokens(text):
    found, at = [], 0
    text = text.rstrip()
    while at < len(text):
        match = _WORDS.match(text, at)
        if not match:
            raise NotUnderstood(tr('The condition is not understood at "{place}".', place=text[at : at + 20].strip()))
        found.append((match.lastgroup, match.group(match.lastgroup)))
        at = match.end()
    found.append(("end", ""))
    return found


class ClassNames(str):
    """The net classes of a net, as one text ("HV,Default"): equal to each of its names too."""

    def names(self):
        return self.split(",") + [str(self)]


def _same(left, right):
    if left is None or right is None:
        return left is right
    if isinstance(right, ClassNames) and not isinstance(left, ClassNames):
        left, right = right, left
    if isinstance(left, ClassNames):
        if isinstance(right, ClassNames):
            return str(left).lower() == str(right).lower()
        want = str(right).lower()
        return any(fnmatchcase(one.lower(), want) for one in left.names())
    if isinstance(left, str) or isinstance(right, str):
        return fnmatchcase(str(left).lower(), str(right).lower().replace("[", "[[]"))
    return left == right


def compile_condition(text):
    """The condition as a function (a, b, layer, env) -> value; NotUnderstood names the first unknown word."""
    if not text.strip():
        return None
    reader = _Reader(_tokens(text))
    made = reader.either()
    if reader.now[0] != "end":
        raise NotUnderstood(tr('The condition is not understood at "{place}".', place=reader.now[1]))
    return made


def _order(sign):
    import operator

    compare = {"<": operator.lt, ">": operator.gt, "<=": operator.le, ">=": operator.ge}[sign]

    def test(left, right):
        try:
            return compare(float(left), float(right))
        except (TypeError, ValueError):
            return False

    return test


class _Reader:
    """Precedence as in C: ! and signs, * /, + -, comparisons, &&, ||."""

    def __init__(self, tokens):
        self.tokens, self.at = tokens, 0

    @property
    def now(self):
        return self.tokens[self.at]

    def take(self, *signs):
        kind, value = self.now
        if kind == "sign" and value in signs:
            self.at += 1
            return value
        return None

    def need(self, sign):
        if not self.take(sign):
            raise NotUnderstood(tr('The condition misses a "{sign}" before "{place}".', sign=sign, place=self.now[1]))

    def either(self):
        left = self.both()
        while self.take("||"):
            left = (lambda p, q: lambda *x: bool(p(*x)) or bool(q(*x)))(left, self.both())
        return left

    def both(self):
        left = self.compared()
        while self.take("&&"):
            left = (lambda p, q: lambda *x: bool(p(*x)) and bool(q(*x)))(left, self.compared())
        return left

    def compared(self):
        left = self.sum()
        sign = self.take("==", "!=", "<=", ">=", "<", ">")
        if not sign:
            return left
        right = self.sum()
        if sign == "==":
            return lambda *x: _same(left(*x), right(*x))
        if sign == "!=":
            return lambda *x: not _same(left(*x), right(*x))
        test = _order(sign)
        return lambda *x: test(left(*x), right(*x))

    def sum(self):
        left = self.product()
        while True:
            sign = self.take("+", "-")
            if not sign:
                return left
            way = 1 if sign == "+" else -1
            left = (lambda p, q, w: lambda *x: (p(*x) or 0) + w * (q(*x) or 0))(left, self.product(), way)

    def product(self):
        left = self.single()
        while True:
            sign = self.take("*", "/")
            if not sign:
                return left
            right = self.single()
            if sign == "*":
                left = (lambda p, q: lambda *x: (p(*x) or 0) * (q(*x) or 0))(left, right)
            else:
                left = (lambda p, q: lambda *x: (p(*x) or 0) / (q(*x) or 1))(left, right)

    def single(self):
        if self.take("!"):
            inner = self.single()
            return lambda *x: not inner(*x)
        if self.take("-"):
            inner = self.single()
            return lambda *x: -(inner(*x) or 0)
        if self.take("("):
            inner = self.either()
            self.need(")")
            return inner
        kind, value = self.now
        self.at += 1
        if kind == "number":
            unit = value.lstrip("0123456789. ")
            number = float(value[: len(value) - len(unit)]) if unit else float(value)
            number = _amount(value) if unit else number
            return lambda *x: number
        if kind == "text":
            word = value[1:-1]
            return lambda *x: word
        if kind != "word":
            raise NotUnderstood(tr('The condition is not understood at "{place}".', place=value) if value else tr("The condition is not understood: it ends too early."))
        if value == "L":
            return lambda a, b, layer, env: layer
        if value in ("true", "false"):
            return lambda *x: value == "true"
        if value not in ("A", "B", "AB"):
            raise NotUnderstood(tr('"{word}" is not understood (only A, B and L are).', word=value))
        self.need(".")
        kind, name = self.now
        self.at += 1
        if kind != "word":
            raise NotUnderstood(tr('The condition misses a word after "{word}.".', word=value))
        if self.take("("):
            arguments = []
            while not self.take(")"):
                kind, word = self.now
                self.at += 1
                if kind != "text":
                    raise NotUnderstood(tr('{function}() takes texts in quotes, not "{word}".', function=name, word=word))
                arguments.append(word[1:-1])
                self.take(",", ";")
            return self.function(value, name, arguments)
        return self.property(value, name)

    def property(self, who, name):
        get = PROPERTIES.get(name.lower())
        if get is None:
            raise NotUnderstood(tr('The property "{name}" is not known.', name=name))
        if who == "B":
            return lambda a, b, layer, env: None if b is None else get(b, layer, env)
        return lambda a, b, layer, env: get(a, layer, env)

    def function(self, who, name, arguments):
        found = FUNCTIONS.get(name.lower())
        if found is None:
            raise NotUnderstood(tr("{function}() is not known.", function=name))
        call, count = found
        if len(arguments) != count:
            raise NotUnderstood(trn("{name}() takes {n} text.", "{name}() takes {n} texts.", count, name=name))
        if who == "AB":
            return lambda a, b, layer, env: b is not None and call(a, layer, env, *arguments) and call(b, layer, env, *arguments)
        if who == "B":
            return lambda a, b, layer, env: b is not None and call(b, layer, env, *arguments)
        return lambda a, b, layer, env: call(a, layer, env, *arguments)


def _of(name, default=None):
    return lambda n, layer, env: getattr(n.obj, name, default)


def _layer(node, layer, env):
    """The layer that is looked at when the item is on it, else its own first one."""
    if layer and layer in node.layers:
        return layer
    return next(iter(node.layers), "")


def _pad_kind(node, layer, env):
    if node.type != "Pad":
        return None
    return {"smd": "SMD", "thru": "Through-hole", "npth": "NPTH, mechanical", "edge": "Edge connector"}.get(node.obj.kind, "")  # no-tr


def _via_kind(node, layer, env):
    if node.type != "Via":
        return None
    return {"through": "Through", "blind": "Blind", "buried": "Buried", "micro": "Micro"}.get(node.obj.kind, "")


def _hole(node, layer, env):
    return getattr(node.obj, "drill", None)


def _reference(node, layer, env):
    return node.owner.reference if node.owner is not None else getattr(node.obj, "reference", None)


PROPERTIES = {
    "type": lambda n, layer, env: n.type,
    "net": lambda n, layer, env: n.net,
    "netname": lambda n, layer, env: n.net,
    "net_name": lambda n, layer, env: n.net,
    "netclass": lambda n, layer, env: ClassNames(",".join(env.classes(n.net))),
    "net_class": lambda n, layer, env: ClassNames(",".join(env.classes(n.net))),
    "componentclass": lambda n, layer, env: ClassNames(",".join(component_classes(n.owner or n.obj))),
    "component_class": lambda n, layer, env: ClassNames(",".join(component_classes(n.owner or n.obj))),
    "layer": _layer,
    "width": _of("width"),
    "track_width": _of("width"),
    "height": _of("height"),
    "size_x": _of("width"),
    "size_y": _of("height"),
    "diameter": _of("size"),
    "drill": _hole,
    "hole": _hole,
    "hole_size": _hole,
    "hole_size_x": _hole,
    "hole_size_y": lambda n, layer, env: getattr(n.obj, "drill_height", 0) or _hole(n, layer, env),
    "locked": _of("locked", False),
    "via_type": _via_kind,
    "pad_type": _pad_kind,
    "pad_number": _of("number"),
    "pad_shape": _of("shape"),
    "pin_name": _of("pin_name"),
    "pin_type": _of("pin_kind"),
    "fabrication_property": _of("purpose"),
    "orientation": _of("angle"),
    "position_x": _of("x"),
    "position_y": _of("y"),
    "parent": _reference,
    "reference": _reference,
    "value": lambda n, layer, env: (n.owner or n.obj).value if hasattr(n.owner or n.obj, "value") else None,
    "library_link": lambda n, layer, env: getattr(n.owner or n.obj, "id", None),
    "do_not_populate": lambda n, layer, env: not getattr(n.owner or n.obj, "fitted", True),
    "name": _of("name"),
    "priority": _of("priority"),
    "text": _of("text"),
}


def _member_of_group(node, layer, env, name):
    return any(fnmatchcase(one.lower(), name.lower()) for one in env.groups(node))


def _member_of_footprint(node, layer, env, name):
    owner = node.owner if node.owner is not None else (node.obj if node.type == "Footprint" else None)
    if owner is None:
        return False
    names = (owner.id, owner.name, owner.reference) if ":" not in name else (owner.id,)
    return any(fnmatchcase(one.lower(), name.lower()) for one in names)


def _member_of_sheet(node, layer, env, name):
    owner = node.owner if node.owner is not None else (node.obj if node.type == "Footprint" else None)
    return owner is not None and fnmatchcase((owner.sheet_name or "/").rstrip("/").lower() or "/", name.rstrip("/").lower() or "/")


def _field(node, layer, env, name):
    from .model import field_value

    return field_value(node.owner or node.obj, name) if hasattr(node.owner or node.obj, "fields") else ""


def _in_pair(node, layer, env, name):
    base = env.pair_name(node.net)
    return bool(base) and fnmatchcase(base.lower(), name.lower())


def _has_class(node, layer, env, name):
    return any(fnmatchcase(one.lower(), name.lower()) for one in env.classes(node.net))


def component_classes(footprint):
    """The component classes that the board's file gives a package."""
    out = []
    for piece in getattr(footprint, "extra", None) or ():
        if isinstance(piece, str) and piece.startswith("(component_classes"):
            out += [str(one[1]) for one in sexpr.parse_all(piece)[0][1:] if isinstance(one, list) and len(one) > 1]
    return out


def _has_component_class(node, layer, env, name):
    return any(fnmatchcase(one.lower(), name.lower()) for one in component_classes(node.owner or node.obj))


FUNCTIONS = {
    # the older names (inside...) mean "touches", as KiCad's manual says since 7.0
    "insidearea": (lambda n, layer, env, name: env.in_area(n, layer, name, False), 1),
    "intersectsarea": (lambda n, layer, env, name: env.in_area(n, layer, name, False), 1),
    "enclosedbyarea": (lambda n, layer, env, name: env.in_area(n, layer, name, True), 1),
    "insidecourtyard": (lambda n, layer, env, name: env.in_courtyard(n, name, "", False), 1),
    "intersectscourtyard": (lambda n, layer, env, name: env.in_courtyard(n, name, "", False), 1),
    "insidefrontcourtyard": (lambda n, layer, env, name: env.in_courtyard(n, name, "F", False), 1),
    "intersectsfrontcourtyard": (lambda n, layer, env, name: env.in_courtyard(n, name, "F", False), 1),
    "insidebackcourtyard": (lambda n, layer, env, name: env.in_courtyard(n, name, "B", False), 1),
    "intersectsbackcourtyard": (lambda n, layer, env, name: env.in_courtyard(n, name, "B", False), 1),
    "memberof": (_member_of_group, 1),
    "memberofgroup": (_member_of_group, 1),
    "memberoffootprint": (_member_of_footprint, 1),
    "memberofsheet": (_member_of_sheet, 1),
    "existsonlayer": (lambda n, layer, env, name: any(fnmatchcase(one, name) for one in n.layers), 1),
    "isplated": (lambda n, layer, env: n.type == "Via" or (n.type == "Pad" and n.obj.kind == "thru"), 0),
    "ismicrovia": (lambda n, layer, env: n.type == "Via" and n.obj.kind == "micro", 0),
    "isblindburiedvia": (lambda n, layer, env: n.type == "Via" and n.obj.kind in ("blind", "buried"), 0),
    "isblindvia": (lambda n, layer, env: n.type == "Via" and n.obj.kind == "blind", 0),
    "isburiedvia": (lambda n, layer, env: n.type == "Via" and n.obj.kind == "buried", 0),
    "indiffpair": (_in_pair, 1),
    "hasnetclass": (_has_class, 1),
    "hasexactnetclass": (lambda n, layer, env, name: ",".join(env.classes(n.net)).lower() == name.lower(), 1),
    "hascomponentclass": (_has_component_class, 1),
    "getfield": (_field, 1),
}
