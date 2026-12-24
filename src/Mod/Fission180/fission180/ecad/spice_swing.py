# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which parts of a circuit swing by themselves: they have no rest that would tell anything (an LED they blink is just on or off there).

    for one in swings(deck):          a 555 or a Schmitt gate that charges a capacitor and lets it go again, a comparator or op amp
        one.references, one.period    that does the same, two gates in a ring, two transistors that switch each other off
    length(found)                     how long to look at them: some periods, a round number of seconds

The period is the textbook's for these circuits, from the resistors and capacitors drawn. It is meant for choosing the length of a
run and for "about": what the circuit really does, the run over time says. What waits for a push (a 555 as a one-shot) is not in here."""

import heapq
import math
from dataclasses import dataclass, field

LN2 = math.log(2)
PERIODS = 4  # (the later 70 % of a run then hold two whole ones, whatever the first one is like)
_ROUND = (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10)


@dataclass
class Swing:
    """`references`: the parts that swing (U1; Q1 and Q2). `period`: s, about. `net`: where it can be seen. `begin`: the net whose capacitor
    is empty when the supply comes on: a calculated rest is a balance on a knife's edge, and from there nothing would ever start."""

    references: list = field(default_factory=list)
    period: float = 0.0
    net: str = ""
    begin: str = ""


class _Ways:
    """What resistors and capacitors join."""

    def __init__(self, deck, rails):
        from . import spice

        self.rails = {net for net, node in deck.node.items() if node == "0"} | set(deck.supplies) | set(rails)
        self.near, self.caps = {}, []
        for one in deck.placed.values():
            at = dict(zip(one.pins, one.nets))
            self.rails |= {at[number] for number, _name, kind in one.info.pins if kind in ("power_in", "power_out") and at.get(number)}
            if one.letter not in "RCD" or len(one.nets) < 2 or not all(one.nets[:2]) or one.nets[0] == one.nets[1]:
                continue
            a, b = one.nets[:2]
            if one.letter == "C":
                self.caps.append((a, b, spice.number(_amount(one.info.value))))
                continue
            ohms = spice.number(_amount(one.info.value)) if one.letter == "R" else None
            for p, q in ((a, b), (b, a)):
                self.near.setdefault(p, []).append((q, ohms))

    def ohms(self, start, goals, diodes=False):
        """The least resistance from a net to one of `goals` without passing a supply; None: no way. `diodes`: through them too."""
        goals = {goals} if isinstance(goals, str) else set(goals)
        queue, done = [(0.0, start)], set()
        while queue:
            sum_, net = heapq.heappop(queue)
            if net in goals:
                return sum_
            if net in done or (net in self.rails and net != start):
                continue
            done.add(net)
            for other, ohms in self.near.get(net, ()):
                if ohms is not None or diodes:
                    heapq.heappush(queue, (sum_ + (ohms or 0.0), other))
        return None if diodes else self.ohms(start, goals, True)

    def held(self, net):
        """The capacitors between a net and a supply or 0 V, in farads."""
        return sum(farads for a, b, farads in self.caps if net in (a, b) and (b if net == a else a) in self.rails)


def _amount(text):
    from .spice_design import _amount as amount

    return amount(text)


def swings(deck, rails=()):
    """[Swing] of a Deck, the slowest first. `rails`: nets that have a supply besides those of the deck."""
    from .parts import behaviour

    ways, out, gates = _Ways(deck, rails), [], []
    for reference, one in deck.placed.items():
        at = dict(zip(one.pins, one.nets))
        if one.model == "FISSION_NE555":
            out += _timer(ways, reference, at)
        elif one.model.startswith("FISSION_74HC"):
            kind, units = behaviour.GATES.get(one.model[len("FISSION_74HC"):].partition("_")[0], ("", ()))
            gates += [(reference, kind, [at[pin] for pin in map(str, ins) if at.get(pin)], at[str(leg)]) for *ins, leg in units if at.get(str(leg))]
        for plus, minus, leg in behaviour.UNITS.get(one.model, ()):
            plus, minus, leg = (at.get(str(pin)) for pin in (plus, minus, leg))
            if plus and minus and leg and ways.held(minus):
                back = ways.ohms(leg, minus)
                if back and ways.ohms(leg, plus):
                    out.append(Swing([reference], 1.4 * back * ways.held(minus), leg, minus))
    out += _gates(ways, gates) + _pairs(ways, [(name, one) for name, one in deck.placed.items() if one.letter in "QM"])
    return sorted((one for one in out if one.period > 0), key=lambda one: -one.period)


def _timer(ways, reference, at):
    watch, drain, leg, supply = (at.get(pin) for pin in ("2", "7", "3", "8"))
    if not watch or watch != at.get("6") or watch in ways.rails or not ways.held(watch):
        return []
    farads = ways.held(watch)
    if drain and supply:
        down, up = ways.ohms(watch, drain), ways.ohms(drain, supply)
        if down is not None and up is not None:
            return [Swing([reference], LN2 * (up + 2 * down) * farads, leg or "")]
    back = ways.ohms(leg, watch) if leg else None
    return [Swing([reference], 2 * LN2 * back * farads, leg)] if back else []


def _gates(ways, gates):
    """A Schmitt gate round a capacitor; a gate and the one behind it round a capacitor."""
    out = []
    for reference, kind, ins, leg in gates:
        if kind not in ("schmitt", "not", "nand", "nor"):
            continue
        for a, b, farads in ways.caps:
            for net, other in ((a, b), (b, a)):
                back = ways.ohms(leg, net) if net not in ways.rails and net != leg else None
                if not back or not any(net == one or ways.ohms(net, one) is not None for one in ins):
                    continue
                if kind == "schmitt" and other in ways.rails:
                    out.append(Swing([reference], 0.8 * back * farads, leg, net))
                elif any(last == other and leg in theirs for _name, how, theirs, last in gates if how in ("schmitt", "not", "nand", "nor")):
                    second = next(name for name, _how, theirs, last in gates if last == other and leg in theirs)
                    out.append(Swing(list(dict.fromkeys([reference, second])), 2.2 * back * farads, other, net))
    return out


def _pairs(ways, transistors):
    """Two transistors, each with a capacitor from its collector to the other's base."""
    out = []
    for n, (first, one) in enumerate(transistors):
        for second, two in transistors[n + 1:]:
            period = 0.0
            for here, there in ((one, two), (two, one)):
                collector, base = here.nets[0], there.nets[1]
                if not collector or not base or collector in ways.rails or base in ways.rails:
                    break
                farads = sum(c for a, b, c in ways.caps if any(_joined(ways, collector, p) and _joined(ways, base, q) for p, q in ((a, b), (b, a))))
                fed = ways.ohms(base, ways.rails)
                if not farads or not fed:
                    break
                period += LN2 * fed * farads
            else:
                out.append(Swing([first, second], period, one.nets[0], one.nets[1]))
    return out


def _joined(ways, a, b):
    return a == b or (b not in ways.rails and ways.ohms(a, b) is not None)


def length(found):
    """The seconds of a run that shows them: some periods of the slowest, fewer where a much quicker one would make that a long calculation."""
    slow, fast = found[0].period, found[-1].period
    wanted = min(PERIODS * slow, max(2.9 * slow, 400 * fast))
    ten = 10.0 ** math.floor(math.log10(wanted))
    return next(one for one in _ROUND if one * ten >= wanted * 0.999) * ten

