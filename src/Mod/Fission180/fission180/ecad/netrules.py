# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which net class a net is in, and which clearance, width and via size count for a net or between two things.

    rules = NetRules(design.rules)
    rules.classes("GND")           -> ["POWER", "Default"]: the class names, the one that counts first
    rules.net_class("GND")         -> one NetClass with every value filled in
    rules.width("GND"), rules.via("GND"), rules.pair("USB_D+")
    rules.clearance("GND", "VCC")  -> nm
    rules.clearance("GND", "VCC", 50_000, None) -> with a pad's own clearance (see own_clearance())

How the numbers go together (measured with kicad-cli 10.0.9, tools/fission180/ecad/compare_drc.py --probe):

- A net can be in several classes, by name (Rules.assignments) and by pattern (Rules.patterns: * and ?, or a regular
  expression; the whole name, upper and lower case differ). Each value comes from the first class that gives it, by
  `priority` (the smaller number first); the Default class (the first of the list) gives what is left.
- Between two things the larger of the two nets' clearances counts, and never less than the board's own (Rules.clearance).
- A clearance given at a pad (or at its footprint: the pad's wins) takes the place of the classes' and of the custom
  rules'; when both sides have one, the larger. The board's own still counts. 0 is "not given", as in KiCad.
- A zone's clearance is one more lower bound.
- A custom rule (dru.py) takes the place of the classes' and of the board's own.
"""

import re

from .model import NetClass

VALUES = (
    "clearance", "track", "via", "via_drill", "micro_via", "micro_via_drill", "pair_width", "pair_gap", "pair_via_gap",
)


def matches(pattern, net):
    """Does a net class pattern fit the net's whole name?"""
    if pattern == net:
        return True
    wild = "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in pattern)
    if re.fullmatch(wild, net, re.S):
        return True
    if any(c in pattern for c in "[](){}|+^$\\") or ".*" in pattern:
        try:
            return re.fullmatch(pattern, net, re.S) is not None
        except re.error:
            pass
    return False


def given(value):
    """Is this value of a net class one that the person gave? (None or below zero: it comes from the Default class.)"""
    return value is not None and value >= 0


def own_clearance(pad, footprint=None):
    """The clearance given at the pad or its footprint, None: not given."""
    if pad is not None and pad.clearance > 0:
        return pad.clearance
    if footprint is not None and footprint.clearance > 0:
        return footprint.clearance
    return None


class NetRules:
    """See the module's text. Made once for a check: it remembers what it worked out, so make a new one when the rules change."""

    def __init__(self, rules):
        self.rules = rules
        self.default = rules.classes[0] if rules.classes else NetClass()
        self.by_name = {one.name: one for one in reversed(rules.classes)}
        self.by_name.setdefault("Default", self.default)
        self._classes, self._made, self._clearance = {}, {}, {}

    # ------------------------------------------------------------------------------------------------ classes
    def _of(self, net):
        """[NetClass] by priority, the Default class last."""
        found = self._classes.get(net)
        if found is None:
            names = list(self.rules.assignments.get(net, ())) if net else []
            if net:
                names += [name for pattern, name in self.rules.patterns if matches(pattern, net)]
            order = {id(one): n for n, one in enumerate(self.rules.classes)}
            found = []
            for name in names:
                one = self.by_name.get(name)
                if one is not None and one is not self.default and one not in found:
                    found.append(one)
            found.sort(key=lambda one: (one.priority, order[id(one)]))
            found.append(self.default)
            self._classes[net] = found
        return found

    def classes(self, net):
        return [one.name for one in self._of(net)]

    def missing(self):
        """Class names that nets are given to, but that are not there: [(net or pattern, name)]."""
        out = [(net, name) for net, names in self.rules.assignments.items() for name in names if name not in self.by_name]
        return out + [(pattern, name) for pattern, name in self.rules.patterns if name not in self.by_name]

    def net_class(self, net):
        made = self._made.get(net)
        if made is None:
            classes = self._of(net)
            values = {"name": classes[0].name, "priority": classes[0].priority}
            plain = NetClass()
            for key in VALUES:
                values[key] = next((getattr(one, key) for one in classes if given(getattr(one, key))), getattr(plain, key))
            values["color"] = next((one.color for one in classes if one.color), "")
            made = self._made[net] = NetClass(**values)
        return made

    # ------------------------------------------------------------------------------------------- what counts
    def width(self, net):
        """What a new track of this net gets."""
        return max(self.net_class(net).track, self.rules.track)

    def via(self, net, micro=False):
        """(size, drill) of a new via of this net."""
        one = self.net_class(net)
        if micro:
            return max(one.micro_via, self.rules.micro_via), max(one.micro_via_drill, self.rules.micro_drill)
        return max(one.via, self.rules.via), max(one.via_drill, self.rules.drill)

    def pair(self, net):
        """(width, gap, gap between the vias) of a differential pair of this net."""
        one = self.net_class(net)
        return max(one.pair_width, self.rules.track), max(one.pair_gap, self.rules.clearance), one.pair_via_gap

    def class_clearance(self, net_a, net_b):
        """The larger of the two nets' own, without the board's. Between the two nets of a differential pair the pair's
        gap counts where that is less: they are meant to run that close."""
        key = (net_a, net_b) if net_a <= net_b else (net_b, net_a)
        found = self._clearance.get(key)
        if found is None:
            one, two = self.net_class(net_a), self.net_class(net_b)
            found = max(one.clearance, two.clearance)
            gap = max(one.pair_gap, two.pair_gap)
            if 0 < gap < found and pair_partner(net_a) == net_b:
                found = gap
            self._clearance[key] = found
        return found

    def clearance(self, net_a, net_b, own_a=None, own_b=None, zone=0):
        """`own_a`, `own_b`: own_clearance() of the pads; `zone`: the clearance of the zone(s) that take part."""
        if own_a is not None or own_b is not None:
            return max(own_a or 0, own_b or 0, self.rules.clearance)
        return max(self.class_clearance(net_a, net_b), zone, self.rules.clearance)

    def biggest(self):
        """No two things on copper need to be farther apart than this (without the pads', zones' and custom ones)."""
        return max([self.rules.clearance] + [one.clearance for one in self.rules.classes])


_PAIR = (("+", "-"), ("P", "N"), ("p", "n"))


def pair_partner(net):
    """The other net of a differential pair by its name ("USB_D+" -> "USB_D-", "CLK_P" -> "CLK_N"), "" for none. The
    sign may have digits after it, as "D0_P1". Whether there is a net of that name is for the caller to look up."""
    head = net.rstrip("0123456789")
    tail = net[len(head):]
    for plus, minus in _PAIR:
        for one, other in ((plus, minus), (minus, plus)):
            if head.endswith(one) and len(head) > 1:
                return head[:-1] + other + tail
    return ""


def pair_base(net):
    """What the two nets of a pair have in common ("USB_D+" -> "USB_D"), "" when the name is not one of a pair's."""
    if not pair_partner(net):
        return ""
    return net.rstrip("0123456789")[:-1].rstrip("_.")
