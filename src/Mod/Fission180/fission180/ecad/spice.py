# SPDX-License-Identifier: LGPL-2.1-or-later
"""Circuit simulation: the program's own solver, for the size of circuit people draw (up to some hundred nodes).

    circuit = parse(text)          a SPICE deck ("R1 in out 1k", .model, .subckt, .param)
    operating_point(circuit)       the resting state
    sweep(circuit, "V1", 0, 5, 0.1)
    frequency(circuit, 10, 1e6)    small signals
    transient(circuit, 1e-3)       over time

Each gives a Result: `axis`, `x` and `values` {"v(out)": [...], "i(v1)": [...]}. What the solver does not know is a
Problem with the line it stands in; it is never left out silently. From a schematic: spice_design.py.

Written after the published method (modified nodal analysis, Newton's iteration, companion models: L. Nagel, "SPICE2", ERL
memo M520, 1975; device equations from the same and from H. K. Gummel and H. C. Poon, 1970). No code of ngspice."""

import ast
import cmath
import math
import operator
import re
from dataclasses import dataclass, field
from .. import typed_number
from ..i18n import tr, trn

BOLTZMANN_OVER_CHARGE = 8.617333262e-5
GMIN = 1e-12
RELTOL, VNTOL, ABSTOL = 1e-3, 1e-6, 1e-12
MAX_POINTS = 200_000


class Problem(Exception):
    """What stands in the way, said for the person."""


# ------------------------------------------------------------------------------------------------------------- numbers
SCALE = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}
_NUMBER = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(meg|mil|[tgkmunpfµμ])?([a-zΩ°%]*)$", re.I)
_CODE = re.compile(r"(\d+)(meg|[rkmgunpfµμ])(\d+)([a-zΩ]*)$", re.I)


def number(text):
    """The value of "4.7k", "100nF", "1MEG", "4k7", "0R1"; None when it is none. As in SPICE an M means milli.
    "4,7k" is 4.7k; "1,000" can be read two ways and is none (doubtful says so)."""
    text = typed_number.western(text).strip()
    if "," in text:
        try:
            text = typed_number.with_dots(text)
        except ValueError:
            return None
    found = _CODE.match(text)
    if found:
        whole, unit, rest, _name = found.groups()
        return float(whole + "." + rest) * SCALE.get(unit.lower(), 1.0)
    found = _NUMBER.match(text)
    if not found:
        return None
    value, unit, _name = found.groups()
    unit = (unit or "").lower()
    return float(value) * (25.4e-6 if unit == "mil" else SCALE.get(unit, 1.0))


_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}
_FUNCTIONS = {name: getattr(math, name) for name in ("sqrt", "exp", "log", "log10", "sin", "cos", "tan", "atan", "tanh")}
_FUNCTIONS.update(abs=abs, min=min, max=max, ln=math.log)


def doubtful(text):
    """What to say about "1,000" typed as a value, or ""."""
    try:
        typed_number.with_dots(text)
    except ValueError as exc:
        return str(exc)
    return ""


def evaluate(text, names):
    """The value of an expression of numbers and parameters: "{2*rload+1k}"."""
    text = typed_number.western(text).strip().strip("{}'\"").strip()
    plain = number(text)
    if plain is not None:
        return plain
    if "(" not in text and not doubtful(text):  # (in brackets a comma may stand between a function's values)
        text = typed_number.with_dots(text)
    swapped = re.sub(
        r"(?<![\w.])((?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?(?:meg|mil|[tgkmunpfµμ])?)(?![\w.])", lambda m: repr(number(m.group(1))), text, flags=re.I
    ).replace("^", "**")

    def go(node):
        if isinstance(node, ast.Expression):
            return go(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id.lower() in names:
            return names[node.id.lower()]
        if isinstance(node, ast.Name) and node.id.lower() == "pi":
            return math.pi
        if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
            return _OPERATORS[type(node.op)](go(node.left), go(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            return -go(node.operand) if isinstance(node.op, ast.USub) else go(node.operand)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id.lower() in _FUNCTIONS and not node.keywords:
            return float(_FUNCTIONS[node.func.id.lower()](*map(go, node.args)))
        raise Problem(tr("“{typed}” is neither a number nor something that can be worked out.", typed=text))

    try:
        value = go(ast.parse(swapped, mode="eval"))
        return float(value)
    except (SyntaxError, ValueError, ArithmeticError, TypeError, RecursionError):
        raise Problem(tr("“{typed}” is neither a number nor something that can be worked out.", typed=text)) from None


# ------------------------------------------------------------------------------------------------- linear equations
class Matrix:
    """Sparse equations. The order of elimination is worked out once and used again while it stays sound."""

    def __init__(self, size):
        self.size, self.order = size, None
        self.clear()

    def clear(self):
        self.rows = [{} for _ in range(self.size)]
        self.right = [0.0] * self.size

    def add(self, row, column, value):
        if row >= 0 and column >= 0:
            line = self.rows[row]
            line[column] = line.get(column, 0.0) + value

    def add_right(self, row, value):
        if row >= 0:
            self.right[row] += value

    def solve(self):
        if self.order is not None:
            kept = [dict(row) for row in self.rows], list(self.right)
            answer = self._go(self.order)
            if answer is not None:
                return answer
            self.rows, self.right = kept
        self.order = None
        return self._go(None)

    def _go(self, order):
        rows, right, size = self.rows, self.right, self.size
        columns = [set() for _ in range(size)]
        for i, row in enumerate(rows):
            for j in row:
                columns[j].add(i)
        left, open_columns, made = set(range(size)), set(range(size)), []
        for step in range(size):
            if order is not None:
                at, column = order[step]
                pivot = rows[at].get(column, 0.0)
                biggest = max((abs(rows[i][column]) for i in columns[column] if i in left), default=0.0)
                if not abs(pivot) > 1e-3 * biggest or not abs(pivot) > 1e-300:
                    return None
            else:
                best = None
                for column in open_columns:
                    here = [i for i in columns[column] if i in left]
                    biggest = max((abs(rows[i][column]) for i in here), default=0.0)
                    if not biggest > 1e-300:
                        continue
                    for i in here:
                        size_here = abs(rows[i][column])
                        if size_here >= 0.01 * biggest:
                            cost = (len(rows[i]) - 1) * (len(here) - 1), -size_here / biggest
                            if best is None or cost < best[0]:
                                best = cost, i, column
                    if best and best[0][0] == 0:
                        break
                if best is None:
                    return None
                at, column = best[1], best[2]
                pivot = rows[at][column]
            made.append((at, column))
            left.discard(at)
            open_columns.discard(column)
            row_at, right_at = rows[at], right[at]
            for i in [i for i in columns[column] if i in left]:
                row = rows[i]
                factor = row.pop(column) / pivot
                if factor:
                    for j, value in row_at.items():
                        if j != column:
                            if j in row:
                                row[j] -= factor * value
                            else:
                                row[j] = -factor * value
                                columns[j].add(i)
                    right[i] -= factor * right_at
        answer = [0.0] * size
        for at, column in reversed(made):
            row = rows[at]
            total = right[at]
            for j, value in row.items():
                if j != column:
                    total -= value * answer[j]
            answer[column] = total / row[column]
        self.order = made
        return answer


# ------------------------------------------------------------------------------------------------------------- signals
class Signal:
    """What a source gives: a steady value, a part for small signals, and a shape over time."""

    def __init__(self, dc=0.0, ac=0.0, phase=0.0, shape="", values=()):
        self.dc, self.ac, self.phase, self.shape, self.values = dc, ac, phase, shape, list(values)
        if shape and dc is None:
            self.dc = self.at(0.0)
        self.dc = self.dc or 0.0

    def _get(self, index, other):
        return self.values[index] if index < len(self.values) else other

    def at(self, t):
        get = self._get
        if self.shape == "sin":
            base, high, rate, delay, damping, phase = get(0, 0), get(1, 0), get(2, 0), get(3, 0), get(4, 0), math.radians(get(5, 0))
            if t < delay:
                return base + high * math.sin(phase)
            return base + high * math.exp(-(t - delay) * damping) * math.sin(2 * math.pi * rate * (t - delay) + phase)
        if self.shape == "pulse":
            low, high, delay = get(0, 0), get(1, 0), get(2, 0)
            rise, fall, width, period = get(3, 0) or 1e-9, get(4, 0) or 1e-9, get(5, math.inf), get(6, math.inf)
            t -= delay
            if t < 0:
                return low
            if math.isfinite(period) and period > 0:
                t %= period
            if t < rise:
                return low + (high - low) * t / rise
            if t < rise + width:
                return high
            if t < rise + width + fall:
                return high + (low - high) * (t - rise - width) / fall
            return low
        if self.shape == "exp":
            low, high, start, tau, end, tau2 = get(0, 0), get(1, 0), get(2, 0), get(3, 1e-9), get(4, math.inf), get(5, 1e-9)
            value = low
            if t > start:
                value += (high - low) * (1 - math.exp(-(t - start) / tau))
            if t > end:
                value += (low - high) * (1 - math.exp(-(t - end) / tau2))
            return value
        if self.shape == "pwl":
            times, levels = self.values[0::2], self.values[1::2]
            if t <= times[0]:
                return levels[0]
            for t1, v1, t2, v2 in zip(times, levels, times[1:], levels[1:]):
                if t <= t2:
                    return v1 + (v2 - v1) * (t - t1) / (t2 - t1) if t2 > t1 else v2
            return levels[-1]
        return self.dc

    def corners(self, stop):
        """The moments at which the shape has a kink."""
        get, out = self._get, []
        if self.shape == "pulse":
            rise, fall, width, period = get(3, 0) or 1e-9, get(4, 0) or 1e-9, get(5, math.inf), get(6, math.inf)
            start = get(2, 0)
            while start < stop and len(out) < MAX_POINTS:
                out += [start, start + rise, start + rise + width, start + rise + width + fall]
                if not math.isfinite(period) or period <= 0:
                    break
                start += period
        elif self.shape == "pwl":
            out = list(self.values[0::2])
        elif self.shape == "sin":
            out = [get(3, 0)]
        elif self.shape == "exp":
            out = [get(2, 0), get(4, math.inf)]
        return [t for t in out if 0 < t < stop]

    def rate(self):
        """The highest rate of the shape itself, to keep the steps short enough; 0: none."""
        return self._get(2, 0) if self.shape == "sin" else 0


# ------------------------------------------------------------------------------------------------------------- parts
def _junction_limit(new, old, vt, critical):
    """Keeps the step of a junction's voltage small where its current explodes (Nagel's rule)."""
    if new > critical and abs(new - old) > 2 * vt:
        if old > 0:
            arg = 1 + (new - old) / vt
            return old + vt * math.log(arg) if arg > 0 else critical
        return vt * math.log(new / vt) if new > vt else critical
    return new


def _exp(x):
    """exp and its slope, straight on beyond 80."""
    if x > 80:
        top = math.exp(80)
        return top * (1 + x - 80), top
    value = math.exp(x) if x > -700 else 0.0
    return value, value


def _depletion(v, c0, built_in, grading, forward=0.5):
    """(charge, capacitance) of a junction's space charge."""
    if not c0:
        return 0.0, 0.0
    edge = forward * built_in
    if v < edge:
        part = 1 - v / built_in
        return c0 * built_in / (1 - grading) * (1 - part ** (1 - grading)), c0 * part**-grading
    base = c0 * built_in / (1 - grading) * (1 - (1 - forward) ** (1 - grading))
    scale = c0 / (1 - forward) ** (1 + grading)
    start = 1 - forward * (1 + grading)
    charge = base + scale * (start * (v - edge) + grading / (2 * built_in) * (v * v - edge * edge))
    return charge, scale * (start + grading * v / built_in)


class Part:
    """`nodes`: numbers of nodes, -1 is ground. `extra_nodes`, `branches`: how many of its own unknowns it needs."""

    extra_nodes = branches = 0
    linear = True

    def __init__(self, name, nodes):
        self.name, self.nodes = name, list(nodes)

    def setup(self, circuit):
        pass

    def currents(self, run):
        """{further name: value} for the operating point's list."""
        return {}


class Resistor(Part):
    def __init__(self, name, nodes, ohms):
        super().__init__(name, nodes)
        if ohms == 0:
            ohms = 1e-6
        self.ohms = ohms

    def stamp(self, run):
        run.conduct(self.nodes[0], self.nodes[1], 1 / self.ohms)

    small = stamp


class Capacitor(Part):
    def __init__(self, name, nodes, farads, start=None):
        super().__init__(name, nodes)
        self.farads, self.start = farads, start

    def stamp(self, run):
        a, b = self.nodes
        if run.start_values and (self.start is not None or run.from_zero):
            run.conduct(a, b, 1e3)
            run.push(b, a, 1e3 * (self.start or 0.0))
        run.charge((self.name, 0), a, b, self.farads * run.across(a, b), self.farads)

    def small(self, run):
        run.conduct(*self.nodes, 1j * run.omega * self.farads)


class Inductor(Part):
    branches = 1

    def __init__(self, name, nodes, henries, start=None):
        super().__init__(name, nodes)
        self.henries, self.start, self.coupled = henries, start, []

    def _wire(self, run):
        a, b = self.nodes
        for node, sign in ((a, 1), (b, -1)):
            run.matrix.add(node, self.branch, sign)
            run.matrix.add(self.branch, node, sign)

    def stamp(self, run):
        self._wire(run)
        if run.start_values and (self.start is not None or run.from_zero):
            for node in self.nodes:
                if node >= 0:
                    run.matrix.rows[self.branch].pop(node, None)
            run.matrix.add(self.branch, self.branch, 1.0)
            run.matrix.add_right(self.branch, self.start or 0.0)
        flux = self.henries * run.x[self.branch] + sum(m * run.x[other.branch] for m, other in self.coupled)
        run.flux(self, flux)

    def small(self, run):
        self._wire(run)
        run.matrix.add(self.branch, self.branch, -1j * run.omega * self.henries)
        for m, other in self.coupled:
            run.matrix.add(self.branch, other.branch, -1j * run.omega * m)


class VoltageSource(Part):
    branches = 1

    def __init__(self, name, nodes, signal):
        super().__init__(name, nodes)
        self.signal = signal

    def stamp(self, run, value=None):
        a, b = self.nodes
        for node, sign in ((a, 1), (b, -1)):
            run.matrix.add(node, self.branch, sign)
            run.matrix.add(self.branch, node, sign)
        run.matrix.add_right(self.branch, run.level(self.signal) if value is None else value)

    def small(self, run):
        self.stamp(run, cmath.rect(self.signal.ac, math.radians(self.signal.phase)))


class CurrentSource(Part):
    def __init__(self, name, nodes, signal):
        super().__init__(name, nodes)
        self.signal = signal

    def stamp(self, run):
        run.push(*self.nodes, run.level(self.signal))

    def small(self, run):
        run.push(*self.nodes, cmath.rect(self.signal.ac, math.radians(self.signal.phase)))


class Steered(Part):
    """E (voltage by voltage), G (current by voltage), F (current by current), H (voltage by current)."""

    def __init__(self, name, nodes, kind, gain, control=None):
        super().__init__(name, nodes)
        self.kind, self.gain, self.control, self.by = kind, gain, control, None
        self.branches = 1 if kind in "eh" else 0

    def setup(self, circuit):
        if self.control:
            self.by = circuit.part(self.control)
            if self.by is None or not self.by.branches:
                raise Problem(tr("{name} is steered by the current of “{control}”, which is no voltage source of this circuit.", name=self.name, control=self.control))

    def stamp(self, run):
        a, b = self.nodes[:2]
        matrix = run.matrix
        if self.kind in "eh":
            for node, sign in ((a, 1), (b, -1)):
                matrix.add(node, self.branch, sign)
                matrix.add(self.branch, node, sign)
            if self.kind == "e":
                matrix.add(self.branch, self.nodes[2], -self.gain)
                matrix.add(self.branch, self.nodes[3], self.gain)
            else:
                matrix.add(self.branch, self.by.branch, -self.gain)
        elif self.kind == "g":
            for node, sign in ((a, 1), (b, -1)):
                matrix.add(node, self.nodes[2], sign * self.gain)
                matrix.add(node, self.nodes[3], -sign * self.gain)
        else:
            matrix.add(a, self.by.branch, self.gain)
            matrix.add(b, self.by.branch, -self.gain)

    small = stamp


class Limited(Part):
    """An amplifier's output: a source `gain` * v(control) that stays between two supplies (op-amps, comparators).
    Nodes: out, plus supply, minus supply, control +, control -."""

    branches = 1
    linear = False

    def __init__(self, name, nodes, gain, drop=0.0):
        super().__init__(name, nodes)
        self.gain, self.drop = gain, drop

    def _shape(self, run):
        """The output's wish and its slopes over (control, plus, minus)."""
        _out, plus, minus, a, b = self.nodes
        high, low = run.at(plus) - self.drop, run.at(minus) + self.drop
        half, middle = max((high - low) / 2, 1e-3), (high + low) / 2
        u = max(-300.0, min(300.0, self.gain * run.across(a, b) / half))
        curve = math.tanh(u)
        slope = 1 - curve * curve
        by_half = curve - u * slope
        return middle + half * curve, self.gain * slope, 0.5 + by_half / 2, 0.5 - by_half / 2

    def stamp(self, run, small=False):
        out, plus, minus, a, b = self.nodes
        wish, by_control, by_plus, by_minus = self._shape(run)
        matrix, line = run.matrix, self.branch
        matrix.add(out, line, 1.0)
        matrix.add(plus, line, -0.5)
        matrix.add(minus, line, -0.5)
        for node, slope in ((out, 1.0), (a, -by_control), (b, by_control), (plus, -by_plus), (minus, -by_minus)):
            matrix.add(line, node, slope)
        if not small:
            known = by_control * run.across(a, b) + by_plus * run.at(plus) + by_minus * run.at(minus)
            matrix.add_right(line, wish - known)

    def small(self, run):
        self.stamp(run, small=True)


class Switch(Part):
    """Closes when its control voltage passes the threshold; smooth in between."""

    linear = False

    def __init__(self, name, nodes, model):
        super().__init__(name, nodes)
        self.on, self.off = model.get("ron", 1.0), model.get("roff", 1e9)
        self.threshold, self.width = model.get("vt", 0.0), max(abs(model.get("vh", 0.0)), 1e-3)

    def _conductance(self, run):
        control = run.across(self.nodes[2], self.nodes[3])
        u = max(-40.0, min(40.0, (control - self.threshold) / self.width * 4))
        part = 0.5 * (1 + math.tanh(u))
        high, low = math.log(1 / self.on), math.log(1 / self.off)
        g = math.exp(low + (high - low) * part)
        return g, g * (high - low) * 0.5 * (1 - math.tanh(u) ** 2) * 4 / self.width

    def stamp(self, run):
        a, b, c, d = self.nodes
        g, slope = self._conductance(run)
        v = run.across(a, b)
        run.flow(a, b, g * v, ((a, b, g), (c, d, slope * v)))

    def small(self, run):
        a, b, c, d = self.nodes
        g, slope = self._conductance(run)
        run.steer(a, b, ((a, b, g), (c, d, slope * run.across(a, b))))


class Junction:
    """The current of one diode junction with its breakdown: `back` flows at the voltage `breakdown`."""

    def __init__(self, saturation, ideality, vt, breakdown=None, back=1e-3, back_ideality=None):
        self.saturation, self.vt, self.breakdown = saturation, ideality * vt, breakdown
        self.back_vt = (back_ideality or ideality) * vt
        if breakdown:  # (where the breakdown's curve alone would carry the saturation current)
            self.breakdown = (breakdown - self.back_vt * math.log(max(back / saturation, 1.0))) or 1e-9
            self.at_zero = saturation * math.exp(-self.breakdown / self.back_vt)  # (a soft knee: no current without a voltage)
            self.back_critical = self.back_vt * math.log(self.back_vt / (math.sqrt(2) * saturation))
        self.critical = self.vt * math.log(self.vt / (math.sqrt(2) * saturation)) if saturation else 0.0

    def limit(self, new, old):
        if self.breakdown and new < min(0.0, -self.breakdown + 10 * self.back_vt):
            turned = _junction_limit(-(new + self.breakdown), -(old + self.breakdown), self.back_vt, self.back_critical)
            return -(turned + self.breakdown)
        return _junction_limit(new, old, self.vt, self.critical)

    def current(self, v):
        value, slope = _exp(v / self.vt)
        i, g = self.saturation * (value - 1), self.saturation * slope / self.vt
        if self.breakdown:
            back, slope = _exp(-(v + self.breakdown) / self.back_vt)
            i -= self.saturation * back - self.at_zero
            g += self.saturation * slope / self.back_vt
        return i, g


class Diode(Part):
    linear = False

    def __init__(self, name, nodes, model, area=1.0):
        super().__init__(name, nodes)
        self.model, self.area = model, area
        self.series = model.get("rs", 0.0) / area
        self.extra_nodes = 1 if self.series else 0

    def setup(self, circuit):
        get = self.model.get
        self.junction = Junction(get("is", 1e-14) * self.area, get("n", 1.0), circuit.vt, get("bv"), get("ibv", 1e-3), get("nbv"))
        self.space = get("cjo", get("cj0", 0.0)) * self.area, get("vj", 1.0), get("m", 0.5), get("fc", 0.5)
        self.transit = get("tt", 0.0)
        self.inside = self.own[0] if self.series else self.nodes[0]

    def _all(self, run):
        v = run.limited((self.name, 0), 1, self.inside, self.nodes[1], self.junction.limit)
        i, g = self.junction.current(v)
        charge, c = _depletion(v, *self.space)
        return v, i, g, charge + self.transit * i, c + self.transit * g

    def stamp(self, run):
        a, b = self.inside, self.nodes[1]
        if self.series:
            run.conduct(self.nodes[0], a, 1 / self.series)
        v, i, g, charge, c = self._all(run)
        run.flow_at(a, b, i + GMIN * v, ((a, b, g + GMIN, v),))
        run.charge((self.name, 0), a, b, charge, c, v)

    def small(self, run):
        a, b = self.inside, self.nodes[1]
        if self.series:
            run.conduct(self.nodes[0], a, 1 / self.series)
        _v, _i, g, _charge, c = self._all(run)
        run.conduct(a, b, g + GMIN + 1j * run.omega * c)

    def currents(self, run):
        return {"i": self._all(run)[1]}


class Transistor(Part):
    """Bipolar, after Gummel and Poon. Nodes: collector, base, emitter."""

    linear = False

    def __init__(self, name, nodes, model, sign, area=1.0):
        super().__init__(name, nodes[:3])
        self.model, self.sign, self.area = model, sign, area
        self.series = [model.get(key, 0.0) / area for key in ("rc", "rb", "re")]
        self.extra_nodes = sum(1 for one in self.series if one)

    def setup(self, circuit):
        get, vt, area = self.model.get, circuit.vt, self.area
        self.saturation = get("is", 1e-16) * area
        self.forward, self.reverse = Junction(self.saturation, get("nf", 1.0), vt), Junction(self.saturation, get("nr", 1.0), vt)
        self.leaks = [
            Junction(get(key, 0.0) * area, get(ideality, usual), vt) if get(key) else None
            for key, ideality, usual in (("ise", "ne", 1.5), ("isc", "nc", 2.0))
        ]
        self.beta, self.beta_reverse = get("bf", 100.0), get("br", 1.0)
        self.early = [1 / get(key) if get(key) else 0.0 for key in ("vaf", "var")]
        self.knees = [1 / (get(key) * area) if get(key) else 0.0 for key in ("ikf", "ikr")]
        self.space = [
            (get(c, 0.0) * area, get(v, 0.75), get(m, 0.33), get("fc", 0.5)) for c, v, m in (("cje", "vje", "mje"), ("cjc", "vjc", "mjc"))
        ]
        self.transit = get("tf", 0.0), get("tr", 0.0)
        own = iter(self.own)
        self.inside = [next(own) if series else node for node, series in zip(self.nodes, self.series)]

    def _all(self, run):
        c, b, e = self.inside
        sign = self.sign
        vbe = run.limited((self.name, 0), sign, b, e, self.forward.limit)
        vbc = run.limited((self.name, 1), sign, b, c, self.reverse.limit)
        i_f, g_f = self.forward.current(vbe)
        i_r, g_r = self.reverse.current(vbc)
        # the base's charge
        q1 = 1 / max(1 - vbc * self.early[0] - vbe * self.early[1], 1e-3)
        q2 = max(self.knees[0] * i_f + self.knees[1] * i_r, -0.24)
        root = math.sqrt(1 + 4 * q2)
        qb = q1 * (1 + root) / 2
        qb_be = q1 * q1 * self.early[1] * (1 + root) / 2 + q1 * self.knees[0] * g_f / root
        qb_bc = q1 * q1 * self.early[0] * (1 + root) / 2 + q1 * self.knees[1] * g_r / root
        across = (i_f - i_r) / qb
        across_be = (g_f - across * qb_be) / qb
        across_bc = (-g_r - across * qb_bc) / qb
        into_be, g_be = i_f / self.beta, g_f / self.beta
        into_bc, g_bc = i_r / self.beta_reverse, g_r / self.beta_reverse
        if self.leaks[0]:
            i, g = self.leaks[0].current(vbe)
            into_be, g_be = into_be + i, g_be + g
        if self.leaks[1]:
            i, g = self.leaks[1].current(vbc)
            into_bc, g_bc = into_bc + i, g_bc + g
        charges = []
        for v, i, g, space, transit in ((vbe, i_f, g_f, self.space[0], self.transit[0]), (vbc, i_r, g_r, self.space[1], self.transit[1])):
            charge, size = _depletion(v, *space)
            charges.append((charge + transit * i, size + transit * g))
        return vbe, vbc, (across, across_be, across_bc), (into_be + GMIN * vbe, g_be + GMIN), (into_bc + GMIN * vbc, g_bc + GMIN), charges

    def _series(self, run):
        for node, inside, series in zip(self.nodes, self.inside, self.series):
            if series:
                run.conduct(node, inside, 1 / series)

    def stamp(self, run):
        self._series(run)
        c, b, e = self.inside
        s = self.sign
        vbe, vbc, (i, by_be, by_bc), (ibe, gbe), (ibc, gbc), charges = self._all(run)
        run.flow_at(c, e, s * i, ((b, e, by_be, s * vbe), (b, c, by_bc, s * vbc)))
        run.flow_at(b, e, s * ibe, ((b, e, gbe, s * vbe),))
        run.flow_at(b, c, s * ibc, ((b, c, gbc, s * vbc),))
        run.charge((self.name, 0), b, e, s * charges[0][0], charges[0][1], s * vbe)
        run.charge((self.name, 1), b, c, s * charges[1][0], charges[1][1], s * vbc)

    def small(self, run):
        self._series(run)
        c, b, e = self.inside
        _vbe, _vbc, (_i, by_be, by_bc), (_ibe, gbe), (_ibc, gbc), charges = self._all(run)
        run.steer(c, e, ((b, e, by_be), (b, c, by_bc)))
        run.conduct(b, e, gbe + 1j * run.omega * charges[0][1])
        run.conduct(b, c, gbc + 1j * run.omega * charges[1][1])

    def currents(self, run):
        _vbe, _vbc, (i, _a, _b), (ibe, _g), (ibc, _h), _charges = self._all(run)
        return {"ic": self.sign * (i - ibc), "ib": self.sign * (ibe + ibc)}


class Mosfet(Part):
    """Field effect transistors: MOS after Shichman and Hodges (level 1), and junction types. Nodes: drain, gate, source, bulk."""

    linear = False

    def __init__(self, name, nodes, model, sign, width=100e-6, length=100e-6, junction=False):
        super().__init__(name, nodes if len(nodes) > 3 else [*nodes, nodes[2]])
        self.model, self.sign, self.junction = model, sign, junction
        self.shape = 1.0 if junction else width / length
        self.width, self.length = width, length
        self.series = [model.get("rd", 0.0), model.get("rs", 0.0)]
        self.extra_nodes = sum(1 for one in self.series if one)

    def setup(self, circuit):
        get = self.model.get
        self.threshold = get("vto", -2.0 if self.junction else 0.0) * (1 if self.junction else self.sign)
        self.strength = 2 * get("beta", 1e-4) if self.junction else get("kp", 2e-5) * self.shape
        self.channel, self.gamma, self.phi = get("lambda", 0.0), get("gamma", 0.0), max(get("phi", 0.6), 0.1)
        self.diode = Junction(get("is", 1e-14), get("n", 1.0), circuit.vt)
        oxide = 3.45e-11 / get("tox") * self.width * self.length if get("tox") else 0.0
        self.gate = (
            get("cgs", 0.0) + get("cgso", 0.0) * self.width + oxide * 2 / 3,
            get("cgd", 0.0) + get("cgdo", 0.0) * self.width,
            get("cgbo", 0.0) * self.length,
        )
        self.space = [(get(key, 0.0), get("pb", 0.8), get("mj", 0.5), get("fc", 0.5)) for key in ("cbd", "cbs")]
        own = iter(self.own)
        drain, gate, source, bulk = self.nodes
        self.inside = [next(own) if self.series[0] else drain, gate, next(own) if self.series[1] else source, bulk]

    def _all(self, run):
        """The channel's current from drain to source and its slopes over (gate, drain, bulk) to the source."""
        d, g, s, b = self.inside
        sign = self.sign

        def step(new, old):
            return max(old - 1.0, min(old + 1.0, new)) if run.careful else new

        vgs = run.limited((self.name, "g"), sign, g, s, step)
        vds = run.limited((self.name, "d"), sign, d, s, lambda new, old: max(old - 4, min(old + 4, new)) if run.careful else new)
        vbs = run.limited((self.name, "b"), sign, b, s, lambda new, old: min(new, old + 1.0))
        turned = vds < 0
        gate, drain, bulk = (vgs - vds, -vds, vbs - vds) if turned else (vgs, vds, vbs)
        threshold = self.threshold
        by_body = 0.0
        if self.gamma:
            depth = self.phi - bulk
            root = math.sqrt(depth) if depth > 0 else max(math.sqrt(self.phi) / (1 + 0.5 * bulk / self.phi), 0)
            threshold += self.gamma * (root - math.sqrt(self.phi))
            by_body = self.gamma / (2 * root) if depth > 0 and root > 0 else 0.0
        over = gate - threshold
        if over <= 0:
            i = gm = gds = 0.0
        else:
            stretch = 1 + self.channel * drain
            if drain < over:
                i = self.strength * stretch * drain * (over - drain / 2)
                gm = self.strength * stretch * drain
                gds = self.strength * (stretch * (over - drain) + self.channel * drain * (over - drain / 2))
            else:
                i = self.strength / 2 * over * over * stretch
                gm = self.strength * over * stretch
                gds = self.strength / 2 * over * over * self.channel
        gmb = gm * by_body
        if turned:
            i, gm, gds, gmb = -i, -gm, gm + gds + gmb, -gmb
        return (vgs, vds, vbs), i, (gm, gds, gmb)

    def _diodes(self, run):
        """The two junctions: of the bulk to drain and source, or a JFET's gate to them."""
        d, g, s, b = self.inside
        anode = g if self.junction else b
        out = []
        for index, end in enumerate((d, s)):
            if anode == end:
                continue
            v = run.limited((self.name, index), self.sign, anode, end, self.diode.limit)
            i, slope = self.diode.current(v)
            charge, c = _depletion(v, *self.space[index])
            out.append((index, anode, end, v, i + GMIN * v, slope + GMIN, charge, c))
        return out

    def _series(self, run):
        for node, inside, series in ((self.nodes[0], self.inside[0], self.series[0]), (self.nodes[2], self.inside[2], self.series[1])):
            if series:
                run.conduct(node, inside, 1 / series)

    def stamp(self, run):
        self._series(run)
        d, g, s, b = self.inside
        sign = self.sign
        (vgs, vds, vbs), i, (gm, gds, gmb) = self._all(run)
        run.flow_at(d, s, sign * (i + GMIN * vds), ((g, s, gm, sign * vgs), (d, s, gds + GMIN, sign * vds), (b, s, gmb, sign * vbs)))
        for index, a, end, v, i, slope, charge, c in self._diodes(run):
            run.flow_at(a, end, sign * i, ((a, end, slope, sign * v),))
            run.charge((self.name, index), a, end, sign * charge, c, sign * v)
        for index, end, c in ((2, s, self.gate[0]), (3, d, self.gate[1]), (4, b, self.gate[2])):
            if c:
                run.charge((self.name, index), g, end, c * run.across(g, end), c)

    def small(self, run):
        self._series(run)
        d, g, s, b = self.inside
        _v, _i, (gm, gds, gmb) = self._all(run)
        run.steer(d, s, ((g, s, gm), (d, s, gds + GMIN), (b, s, gmb)))
        for _index, a, end, _v, _i, slope, _charge, c in self._diodes(run):
            run.conduct(a, end, slope + 1j * run.omega * c)
        for end, c in ((s, self.gate[0]), (d, self.gate[1]), (b, self.gate[2])):
            if c:
                run.conduct(g, end, 1j * run.omega * c)

    def currents(self, run):
        return {"id": self.sign * self._all(run)[1]}


# ------------------------------------------------------------------------------------------------------------- circuit
@dataclass
class Result:
    """`axis`: "time", "frequency", the swept source's name, "" for the resting state. `x`: its values. `values`: {name:
    [value]}, complex over a frequency. `notes`: what the person should know. `ends`: {a part of the deck's top level, a chip as a
    whole: [(voltages, currents into it) for each of its nodes]}, over a frequency those at rest; two ends on one node: the first has
    the current of both."""

    axis: str = ""
    x: list = field(default_factory=list)
    values: dict = field(default_factory=dict)
    ends: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)

    def __getitem__(self, name):
        found = self.values.get(name) or next((curve for one, curve in self.values.items() if one.lower() == name.lower()), None)
        if found is None:
            raise Problem(tr("There is no “{name}” in this result; it has: {names}.", name=name, names=", ".join(sorted(self.values)[:30])))
        return found

    def at(self, name, x):
        """The value of a curve at a place on the axis, in between the points on a straight line."""
        import bisect

        curve = self[name]
        falls = len(self.x) > 1 and self.x[-1] < self.x[0]  # (a source that went down)
        index = bisect.bisect_left(self.x, -x, key=lambda one: -one) if falls else bisect.bisect_left(self.x, x)
        if index <= 0:
            return curve[0]
        if index >= len(self.x):
            return curve[-1]
        x1, x2 = self.x[index - 1], self.x[index]
        part = (x - x1) / (x2 - x1) if x2 != x1 else 1.0
        return curve[index - 1] + (curve[index] - curve[index - 1]) * part


class Circuit:
    """The parts between numbered nodes. `analyses`: [(kind, [words])] of the deck's own .tran, .ac, .dc and .op lines."""

    def __init__(self, title=""):
        self.title, self.parts, self.names, self.temperature = title, [], {}, 27.0
        self.analyses, self.notes, self.starts = [], [], {}
        self.blocks = {}  # {a subcircuit used at the top level: its outer nodes}
        self._by_name = {}

    @property
    def vt(self):
        return BOLTZMANN_OVER_CHARGE * (self.temperature + 273.15)

    def node(self, name):
        name = str(name).lower()
        if name in ("0", "gnd"):
            return -1
        return self.names.setdefault(name, len(self.names))

    def part(self, name):
        return self._by_name.get(name.lower())

    def add(self, part):
        if part.name.lower() in self._by_name:
            raise Problem(tr("There are two parts called {part}.", part=part.name))
        self.parts.append(part)
        self._by_name[part.name.lower()] = part
        return part

    def prepare(self):
        """Numbers the unknowns; gives how many there are."""
        if not self.parts:
            raise Problem(tr("The circuit has no parts to work with."))
        at = len(self.names)
        for part in self.parts:
            part.own = list(range(at, at + part.extra_nodes))
            at += part.extra_nodes
            part.branch = at if part.branches else None
            at += part.branches
        for part in self.parts:
            part.setup(self)
        self._look_for_loose_ends()
        return at

    def _look_for_loose_ends(self):
        joined = {-1: -1}

        def top(one):
            while joined.setdefault(one, one) != one:
                one = joined[one]
            return one

        def fits(one, two):
            one, two = top(one), top(two)
            if one != two:
                joined[max(one, two)] = min(one, two)

        touched = set()
        for part in self.parts:
            touched.update(part.nodes)
            ends = part.nodes
            if isinstance(part, Steered):
                ends = part.nodes[:2] if part.kind in "eh" else []
            elif isinstance(part, (Capacitor, CurrentSource)):
                ends = []
            elif isinstance(part, Limited):
                ends = part.nodes[:3]
            elif isinstance(part, Switch):
                ends = part.nodes[:2]
            elif isinstance(part, Mosfet) and not part.junction:
                ends = [part.nodes[0], part.nodes[2], part.nodes[3]]
            for node in ends[1:]:
                fits(ends[0], node)
        if -1 not in touched:
            raise Problem(tr("No part is joined to ground (GND). A simulation needs one point that counts as 0 V."))
        self.loose = [index for index in self.names.values() if top(index) != -1]


class Run:
    """One calculation: the unknowns and what the parts add to the equations."""

    def __init__(self, circuit):
        self.circuit = circuit
        self.size = circuit.prepare()
        self.nodes = len(circuit.names)
        self.matrix = Matrix(self.size)
        self.x = [0.0] * self.size
        self.time = None  # None: at rest
        self.step, self.trapezoid = 0.0, False
        self.scale, self.pull = 1.0, 0.0
        self.old, self.new = {}, {}
        self.limits, self.changed, self.junctions = {}, False, []
        self.careful, self.start_values, self.from_zero = True, False, False
        self.omega = 0.0

    # what the parts use
    def at(self, node):
        return self.x[node] if node >= 0 else 0.0

    def across(self, a, b):
        return self.at(a) - self.at(b)

    def level(self, signal):
        return (signal.dc if self.time is None else signal.at(self.time)) * self.scale

    def conduct(self, a, b, g):
        matrix = self.matrix
        matrix.add(a, a, g)
        matrix.add(b, b, g)
        matrix.add(a, b, -g)
        matrix.add(b, a, -g)

    def push(self, a, b, i):
        """A current that flows out of node a, through the part, into node b."""
        self.matrix.add_right(a, -i)
        self.matrix.add_right(b, i)

    def steer(self, a, b, slopes):
        for plus, minus, g in slopes:
            self.matrix.add(a, plus, g)
            self.matrix.add(a, minus, -g)
            self.matrix.add(b, plus, -g)
            self.matrix.add(b, minus, g)

    def flow_at(self, a, b, i, slopes):
        """A current from a to b that depends on voltages: slopes = [(plus, minus, g, the voltage it was worked out at)]."""
        self.steer(a, b, [one[:3] for one in slopes])
        self.push(a, b, i - sum(g * v for _p, _m, g, v in slopes))

    def flow(self, a, b, i, slopes):
        self.flow_at(a, b, i, [(p, m, g, self.across(p, m)) for p, m, g in slopes])

    def limited(self, key, sign, a, b, rule):
        """The voltage from a to b (times `sign`) that a junction is worked out at: no further from the last one than `rule` lets it."""
        new = sign * self.across(a, b)
        if self.omega:
            return new
        old = self.limits.get(key)
        if old is not None:
            value = rule(new, old)
        else:
            value = rule(new, 0.0)
        if abs(value - new) > 1e-9 + 1e-6 * abs(new):
            self.changed = True
        self.limits[key] = value
        self.junctions.append((value, sign, a, b))
        return value

    def charge(self, key, a, b, charge, c, v=None):
        """A charge between two nodes: its current is how fast it changes."""
        if self.time is None:
            self.new[key] = charge, 0.0
            return
        old, current = self.old[key]
        if v is None:
            v = self.across(a, b)
        if self.trapezoid:
            g, i = 2 * c / self.step, 2 * (charge - old) / self.step - current
        else:
            g, i = c / self.step, (charge - old) / self.step
        self.new[key] = charge, i
        self.held.append((key, a, b, c, g, v))
        self.flow_at(a, b, i, ((a, b, g, v),))

    def flux(self, coil, flux):
        key = coil.name, "flux"
        if self.time is None:
            self.new[key] = flux, 0.0
            return
        old, voltage = self.old[key]
        factor = (2 if self.trapezoid else 1) / self.step
        matrix, line = self.matrix, coil.branch
        matrix.add(line, line, -factor * coil.henries)
        for m, other in coil.coupled:
            matrix.add(line, other.branch, -factor * m)
        matrix.add_right(line, -factor * old - (voltage if self.trapezoid else 0.0))
        self.coils.append((key, coil, factor, old, voltage if self.trapezoid else 0.0))

    def _keep(self):
        """The charges and fluxes that belong to the answer itself, not to the guess the last round began with."""
        for key, a, b, c, g, v in self.held:
            charge, i = self.new[key]
            more = self.across(a, b) - v
            self.new[key] = charge + c * more, i + g * more
        for key, coil, factor, old, voltage in self.coils:
            flux = coil.henries * self.x[coil.branch] + sum(m * self.x[other.branch] for m, other in coil.coupled)
            self.new[key] = flux, factor * (flux - old) - voltage

    # the solving
    def newton(self, tries):
        """Finds the unknowns from where they stand; False when it does not settle."""
        circuit, matrix = self.circuit, self.matrix
        nodes = self.nodes
        for attempt in range(tries):
            matrix.clear()
            self.changed, self.held, self.coils, self.junctions = False, [], [], []
            for part in circuit.parts:
                part.stamp(self)
            pull = self.pull + GMIN
            for node in range(nodes):
                matrix.add(node, node, pull)
            for node in circuit.loose:
                matrix.add(node, node, 1e-9)
            if self.anchor:
                hold, places = self.anchor
                for node in range(nodes):
                    matrix.add(node, node, hold)
                    matrix.add_right(node, hold * places[node])
            if self.start_values:
                for node, value in circuit.starts.items():
                    matrix.add(node, node, 1e3)
                    matrix.add_right(node, 1e3 * value)
            answer = matrix.solve()
            if answer is None or not all(map(math.isfinite, answer)):
                self.lost = answer is None
                return False
            settled = not self.changed and (attempt > 0 or self.linear)
            for index, (new, old) in enumerate(zip(answer, self.x)):
                if abs(new - old) > RELTOL * max(abs(new), abs(old)) + (VNTOL if index < nodes else ABSTOL):
                    settled = settled and self.linear
                    break
            if settled and self.junctions:  # (at 40 V the nodes' tolerance is wider than a junction's whole knee)
                volts = [*answer, 0.0]  # (node -1 is ground)
                settled = all(abs(sign * (volts[a] - volts[b]) - v) <= RELTOL * abs(v) + 10 * VNTOL for v, sign, a, b in self.junctions)
            if not self.linear and self.careful:
                biggest = max((abs(new - old) for new, old in zip(answer[:nodes], self.x)), default=0.0)
                if attempt > 25 and biggest > 1.0:  # (it swings: take half the way)
                    answer = [old + (new - old) / 2 for new, old in zip(answer, self.x)]
                    settled = False
            self.x = answer
            if settled:
                if self.time is None and self.linear:  # (a linear circuit is right at once: its charges are of the start)
                    matrix.clear()
                    for part in circuit.parts:
                        part.stamp(self)
                self._keep()
                return True
        return False

    @property
    def linear(self):
        found = self.__dict__.get("_linear")
        if found is None:
            found = self._linear = all(part.linear for part in self.circuit.parts)
        return found

    lost = False
    anchor = None  # (what _wait holds the nets with: a conductance and the voltages they had)

    def rest(self):
        """The resting state, by stronger and stronger help where it does not settle by itself."""
        if self.newton(100):
            return
        never = self.lost
        if self.lost and self.linear:
            raise Problem(self._why_not())
        for way in ("pull", "scale"):
            self.x, self.limits = [0.0] * self.size, {}
            if self._creep(way):
                return
        if self._wait():
            return
        raise Problem(self._why_not() if never and self.lost else tr("The circuit's resting state was not found: the calculation does not settle. A circuit that swings has none: try it over time."))

    def _creep(self, way):
        if way == "pull":
            value = 1e-2
            while value > 1e-13:
                self.pull = value
                if not self.newton(100):
                    self.pull = 0.0
                    return False
                value /= 10
            self.pull = 0.0
            return self.newton(100)
        done, step = 0.0, 0.1
        while done < 1:
            before, limits = list(self.x), dict(self.limits)
            self.scale = min(1.0, done + step)
            if self.newton(60):
                done, step = self.scale, step * 2
            else:
                self.x, self.limits, step = before, limits, step / 4
                if step < 1e-6:
                    self.scale = 1.0
                    return False
        self.scale = 1.0
        return True

    def _wait(self):
        """As if every net had a capacitor to where it stood a moment ago: the circuit moves to its rest by itself. The moments
        get longer as long as the calculation can follow. A circuit that holds its state (a flip-flop) needs this."""
        self.x, self.limits = [0.0] * self.size, {}
        hold, found = 1.0, False
        for _moment in range(400):
            before, limits = list(self.x), dict(self.limits)
            self.anchor = hold, before
            found = self.newton(40)
            self.anchor = None
            if found:
                hold /= 3
                if hold < 1e-13:
                    return self.newton(100)
            else:
                self.x, self.limits, hold = before, limits, hold * 20
                if hold > 1e9:
                    break
        return False

    def _why_not(self):
        sources = [part for part in self.circuit.parts if isinstance(part, (VoltageSource, Inductor))]
        joined = {}

        def top(one):
            while joined.setdefault(one, one) != one:
                one = joined[one]
            return one

        for part in sources:
            one, two = top(part.nodes[0]), top(part.nodes[1])
            if one == two:
                return tr("{part} closes a loop of voltage sources and coils without any resistance: no current is right there. Put a small resistor in series.", part=part.name)
            joined[one] = two
        return tr("The circuit has no single answer: look for a net that nothing joins to the rest, or sources that fight each other.")

    # what comes out
    def meters(self):
        """[(name, nodes, the parts whose currents count there)]: each device of the deck's top level, a subcircuit as one."""
        found = self.__dict__.get("_meters")
        if found is None:
            found = [(one.name, one.nodes, [one]) for one in self.circuit.parts if "." not in one.name and isinstance(one, (Resistor, Capacitor, Diode, Transistor, Mosfet))]
            for name, nodes in self.circuit.blocks.items():
                ends, before = set(nodes), name + "."
                found.append((name, nodes, [one for one in self.circuit.parts if one.name.startswith(before) and ends.intersection(one.nodes)]))
            self._meters = found
        return found

    def measure(self, result):
        """Adds the voltage and the current of every end to result.ends: the parts are stamped once more, onto a meter in place of the
        matrix. Only right where the unknowns are an answer, and before `old` moves on."""
        kept = self.matrix, self.new, dict(self.limits), self.changed, self.junctions, self.__dict__.get("held"), self.__dict__.get("coils")
        self.new, self.held, self.coils = {}, [], []
        try:
            for name, nodes, parts in self.meters():
                self.matrix = meter = _Meter(self.x, nodes)
                for part in parts:
                    part.stamp(self)
                rows = result.ends.get(name)
                if rows is None:
                    rows = result.ends[name] = [([], []) for _node in nodes]
                for (volts, amps), node in zip(rows, nodes):
                    volts.append(self.at(node))
                    amps.append(meter.sums.pop(node, 0.0))
        finally:
            self.matrix, self.new, self.limits, self.changed, self.junctions, self.held, self.coils = kept

    def names(self):
        out = [("v(%s)" % name, index) for name, index in self.circuit.names.items()]
        return out + [("i(%s)" % part.name.lower(), part.branch) for part in self.circuit.parts if part.branches and "." not in part.name]


class _Meter:
    """In place of the matrix while a part is stamped: adds up what flows from some nodes into it."""

    def __init__(self, x, nodes):
        self.x, self.sums = x, dict.fromkeys(nodes, 0.0)

    def add(self, row, column, value):
        if row in self.sums and column >= 0:
            self.sums[row] += value * self.x[column]

    def add_right(self, row, value):
        if row in self.sums:
            self.sums[row] -= value


def _take(run, result):
    for name, index in run.names():
        result.values.setdefault(name, []).append(run.x[index])
    run.measure(result)


# ----------------------------------------------------------------------------------------------------------- analyses
def operating_point(circuit):
    """The resting state: every net's voltage, every source's current, every device's current ("d1#i")."""
    run = Run(circuit)
    run.rest()
    result = Result(notes=list(circuit.notes))
    _take(run, result)
    for part in circuit.parts:
        for name, value in part.currents(run).items():
            result.values["%s#%s" % (part.name.lower(), name)] = [value]
        if isinstance(part, Resistor):
            result.values["%s#i" % part.name.lower()] = [run.across(*part.nodes) / part.ohms]
    return result


def _points(start, stop, step):
    if not step or (stop - start) * step < 0:
        raise Problem(tr("The step must lead from the start to the end."))
    count = int(math.floor((stop - start) / step + 1e-9)) + 1
    if count > MAX_POINTS:
        raise Problem(trn("That is {n} step; at most {most} are worked out.", "That is {n} steps; at most {most} are worked out.", count, most=MAX_POINTS))
    return [start + index * step for index in range(count)]


def _enough(result, stopped, text):
    """The person stopped it: said in the notes."""
    if stopped is None or not result.x or len(result.x) % 16 or not stopped():
        return False
    result.notes.append(tr("Stopped at {point}.", point=text))
    return True


def sweep(circuit, source, start, stop, step, stopped=None):
    """The resting state while one source goes from `start` to `stop`."""
    run = Run(circuit)
    part = circuit.part(source)
    if not isinstance(part, (VoltageSource, CurrentSource)):
        raise Problem(tr("“{source}” is no source of this circuit.", source=source))
    result = Result(axis=part.name.lower(), notes=list(circuit.notes))
    kept = part.signal
    try:
        for index, value in enumerate(_points(start, stop, step)):
            if _enough(result, stopped, "%g" % value):
                break
            part.signal = Signal(value)
            if index == 0 or not run.newton(100):
                run.rest()
            result.x.append(value)
            _take(run, result)
    finally:
        part.signal = kept
    return result


def frequency(circuit, start, stop, points=20, spacing="dec", stopped=None):
    """Small signals over the frequency: `points` per decade ("dec"), per octave ("oct") or in all ("lin")."""
    if not 0 < start <= stop or points < 1:
        raise Problem(tr("A frequency sweep needs 0 < start <= end."))
    if not any(isinstance(part, (VoltageSource, CurrentSource)) and part.signal.ac for part in circuit.parts):
        raise Problem(tr("No source has a small-signal part: give one of them AC 1."))
    run = Run(circuit)
    run.rest()
    if spacing == "lin":
        rates = [start + (stop - start) * index / max(points - 1, 1) for index in range(points)]
    else:
        ratio = (10.0 if spacing == "dec" else 2.0) ** (1 / points)
        count = int(math.log(stop / start) / math.log(ratio) + 1e-9) + 1
        rates = [start * ratio**index for index in range(count)]
        if rates[-1] < stop * (1 - 1e-9):
            rates.append(stop)
    if len(rates) > MAX_POINTS:
        raise Problem(tr("That is too many points."))
    result = Result(axis="frequency", notes=list(circuit.notes))
    run.measure(result)
    rest = run.x
    matrix = run.matrix = Matrix(run.size)
    for rate in rates:
        if _enough(result, stopped, "%g Hz" % rate):
            break
        run.omega = 2 * math.pi * rate
        matrix.clear()
        run.x = rest
        for part in circuit.parts:
            part.small(run)
        for node in range(run.nodes):
            matrix.add(node, node, GMIN)
        for node in circuit.loose:
            matrix.add(node, node, 1e-9)
        answer = matrix.solve()
        if answer is None:
            raise Problem(run._why_not())
        result.x.append(rate)
        for name, index in run.names():
            result.values.setdefault(name, []).append(answer[index])
    return result


def transient(circuit, stop, step=None, start=0.0, longest=None, from_zero=False, stopped=None):
    """Over time. `step`: how fine the person wants it; the solver takes its own steps, shorter where something happens.
    `from_zero`: from the parts' own start values, not from the resting state. `stopped()`: asked now and then; True ends it."""
    if not stop > start >= 0:
        raise Problem(tr("The end of the time must lie after its start."))
    run = Run(circuit)
    signals = [part.signal for part in circuit.parts if isinstance(part, (VoltageSource, CurrentSource))]
    top = min(step or math.inf, (stop - start) / 50, longest or math.inf)
    fastest = max((signal.rate() for signal in signals), default=0)
    if fastest:
        top = min(top, 1 / fastest / 20)
    if (stop - start) / top > MAX_POINTS:
        raise Problem(tr("That would be more than {most} steps: take a shorter time or a coarser step.", most=MAX_POINTS))
    corners = sorted({t for signal in signals for t in signal.corners(stop)} | {stop})
    given = any(getattr(part, "start", None) is not None for part in circuit.parts)
    run.start_values, run.from_zero = bool(from_zero or circuit.starts or given), from_zero
    for part in circuit.parts:  # at t = 0 the sources stand at their shapes' start
        if isinstance(part, (VoltageSource, CurrentSource)) and part.signal.shape:
            part.rest_value, part.signal.dc = part.signal.dc, part.signal.at(0.0)
    try:
        run.rest()
    finally:
        for part in circuit.parts:
            if hasattr(part, "rest_value"):
                part.signal.dc = part.rest_value
                del part.rest_value
    run.start_values = False
    result = Result(axis="time", notes=list(circuit.notes))
    t, h, fresh, floor = 0.0, top / 100, 0, stop * 1e-15
    history = [(0.0, run.x)]
    if start <= 0:
        result.x.append(0.0)
        _take(run, result)
    run.old, run.new = dict(run.new), {}
    next_corner = tries = 0
    nodes = run.nodes
    while t < stop - floor:
        tries += 1
        if stopped and tries % 64 == 0 and stopped():
            result.notes.append(tr("Stopped at {time} s.", time="%g" % t))
            break
        if len(result.x) > MAX_POINTS:
            result.notes.append(tr("Stopped at {time} s: more than {most} steps.", time="%g" % t, most=MAX_POINTS))
            break
        while corners[next_corner] <= t + floor:
            next_corner += 1
        corner = corners[next_corner]
        h = min(h, top)
        hits = t + h * 1.01 >= corner
        if hits:
            h = corner - t
        elif t + 2 * h > corner:
            h = (corner - t) / 2
        run.time, run.step, run.trapezoid = t + h if not hits else corner, h, fresh >= 1
        before, limits = run.x, dict(run.limits)
        guess = _ahead(history, run.time)
        run.x = guess if guess else list(before)
        run.careful = False
        good = run.newton(30)
        if not good:
            run.x, run.limits = list(before), dict(limits)
            run.careful = True
            good = run.newton(60) if h < top * 1e-6 else False
        factor = 2.0
        if good and len(history) >= 3 and fresh >= 2:
            factor = _next_step(history, run.time, h, run.x, guess, nodes)
        if not good or factor < 0.5:
            run.x, run.limits, run.new = before, limits, {}
            h *= 0.125 if not good else max(factor, 0.1)
            if h < max(floor, 1e-18):
                raise Problem(tr("At {time} s the calculation does not settle any more, however short its steps.", time="%g" % t))
            continue
        t = run.time
        history = [*history[-2:], (t, run.x)]
        fresh += 1
        if t >= start - floor:
            result.x.append(t)
            _take(run, result)
        run.old, run.new = dict(run.new), {}
        h *= min(2.0, max(0.3, factor))
        if hits and t < stop - floor:  # (the shape has a kink here: what was before says nothing about after)
            history, fresh = [(t, run.x)], 0
            h = min(h, top / 100, max((corners[next_corner + 1] - t) / 20, floor * 10) if next_corner + 1 < len(corners) else top)
    return result


def _ahead(history, t):
    """The unknowns at `t` when they go on along a parabola through the last points."""
    if len(history) < 3:
        return None
    (t0, x0), (t1, x1), (t2, x2) = history
    a = (t - t1) * (t - t2) / ((t0 - t1) * (t0 - t2))
    b = (t - t0) * (t - t2) / ((t1 - t0) * (t1 - t2))
    c = (t - t0) * (t - t1) / ((t2 - t0) * (t2 - t1))
    return [a * p + b * q + c * r for p, q, r in zip(x0, x1, x2)]


def _next_step(history, t, h, x, guess, nodes):
    """How much longer the next step may be: from how far the parabola was off (the error of the trapezoid is a known part of
    that)."""
    (t0, _a), (t1, _b), (t2, last) = history
    parabola = (t - t2) * (t - t1) * (t - t0) / 6
    trapezoid = h**3 / 12
    share = trapezoid / (trapezoid + parabola)
    worst = 0.0
    for index in range(nodes):
        allowed = (RELTOL * max(abs(x[index]), abs(last[index])) + 10 * VNTOL)
        worst = max(worst, abs(x[index] - guess[index]) * share / allowed)
    return min(4.0, 0.9 * worst ** (-1 / 3)) if worst > 1e-4 else 4.0


# ---------------------------------------------------------------------------------------------------- the text form
KNOWN_DIRECTIVES = ("tran", "ac", "dc", "op")
QUIET_DIRECTIVES = ("end", "option", "options", "print", "plot", "probe", "save", "backanno", "title", "width", "four", "meas", "measure")
_SHAPES = ("sin", "pulse", "pwl", "exp")


def lines_of(text):
    """[(line number, the line)] with its "+" lines joined on and the comments gone."""
    out = []
    for index, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        for mark in (";", " $"):
            if mark in line:
                line = line[: line.index(mark)].rstrip()
        if not line or line.startswith("*"):
            continue
        if line.startswith("+") and out:
            out[-1] = out[-1][0], out[-1][1] + " " + line[1:].strip()
        else:
            out.append((index, line))
    return out


def words_of(line):
    """The words of a line; {a + b} is one, "a = b" becomes "a=b", ( ) and commas part words."""
    kept = []

    def keep(found):
        kept.append(found.group(0))
        return "\0%d\0" % (len(kept) - 1)

    line = re.sub(r"\{[^{}]*\}", keep, line)
    line = re.sub(r"\s*=\s*", "=", re.sub(r"[(),]", " ", line))
    return [re.sub(r"\0(\d+)\0", lambda m: kept[int(m.group(1))], word) for word in line.split()]


def _settings(words, names):
    """({name: value}, [other words]) of "w=1u l=2u"."""
    values, rest = {}, []
    for word in words:
        if "=" in word:
            name, _eq, value = word.partition("=")
            values[name.lower()] = value
        else:
            rest.append(word)
    return {name: evaluate(value, names) for name, value in values.items()}, rest


def signal_of(words, names):
    """A Signal from the words behind a source's nodes: "DC 5 AC 1 SIN 0 1 1k"."""
    dc, ac, phase, shape, values = None, 0.0, 0.0, "", []
    index = 0

    def value():
        nonlocal index
        if index < len(words) and words[index].lower() not in ("dc", "ac", *_SHAPES):
            index += 1
            return evaluate(words[index - 1], names)
        return None

    while index < len(words):
        word = words[index].lower()
        if word in ("dc", "ac", *_SHAPES):
            index += 1
        if word == "ac":
            ac = value()
            ac = 1.0 if ac is None else ac
            phase = value() or 0.0
        elif word in _SHAPES:
            shape = word
            while (one := value()) is not None:
                values.append(one)
        else:
            dc = value()
            if dc is None:
                raise Problem(tr("A source has “{word}” where a value belongs.", word=words[index - 1]))
    if shape == "pwl" and (len(values) < 2 or len(values) % 2 or sorted(values[0::2]) != values[0::2]):
        raise Problem(tr("PWL needs pairs of time and value, in the order of time."))
    return Signal(dc, ac, phase, shape, values)


class _Scope:
    """What a name means inside a (sub)circuit."""

    def __init__(self, above=None, prefix="", nodes=None, names=None):
        self.above, self.prefix, self.nodes = above, prefix, nodes or {}
        self.models = {} if above is None else dict(above.models)
        self.blocks = {} if above is None else dict(above.blocks)
        self.names = {} if above is None else dict(above.names)
        self.names.update(names or {})


def parse(text, title_line=False, models=""):
    """A Circuit from a SPICE deck. `title_line`: its first line is a title (as in files); `models`: a further text with
    .model and .subckt. Raises Problem with the number of the line it cannot use."""
    circuit = Circuit()
    if title_line:
        first, _newline, rest = text.partition("\n")
        circuit.title, text = first.strip("* "), "\n" + rest
    scope = _Scope()
    _fill(circuit, scope, lines_of(models), 0)
    _fill(circuit, scope, lines_of(text), 0)
    return circuit


def _fill(circuit, scope, lines, depth):
    if depth > 20:
        raise Problem(tr("The subcircuits hold each other."))
    rest, block, inside = [], None, 0
    for at, line in lines:  # (models, subcircuits and parameters first: they may stand below their use)
        head = line.split(None, 1)[0].lower()
        if block is not None:
            if head == ".subckt":
                inside += 1
            elif head == ".ends":
                if inside == 0:
                    block = None
                    continue
                inside -= 1
            block[2].append((at, line))
        elif head == ".subckt":
            words = words_of(line)
            if len(words) < 3:
                raise Problem(tr("Line {line}: a .subckt needs a name and its nodes.", line=at))
            stop = next((i for i, word in enumerate(words) if i > 1 and ("=" in word or word.lower() == "params:")), len(words))
            defaults = dict(word.lower().split("=", 1) for word in words[stop:] if "=" in word)
            block = scope.blocks[words[1].lower()] = ([word.lower() for word in words[2:stop]], defaults, [])
        elif head == ".model":
            words = words_of(line)
            if len(words) < 3:
                raise Problem(tr("Line {line}: a .model needs a name and a kind.", line=at))
            scope.models[words[1].lower()] = words[2].lower(), words[3:], at
        elif head in (".param", ".params", ".parameters"):
            for word in words_of(line)[1:]:
                name, equals, value = word.partition("=")
                if not equals:
                    raise Problem(tr("Line {line}: “{word}” gives no value.", line=at, word=word))
                try:
                    scope.names[name.lower()] = evaluate(value, scope.names)
                except Problem as problem:
                    raise Problem(tr("Line {line}: {problem}", line=at, problem=str(problem))) from None
        else:
            rest.append((at, line))
    if block is not None:
        raise Problem(tr("A .subckt has no .ends."))
    couplings = []
    for at, line in rest:
        try:
            _line(circuit, scope, words_of(line), depth, couplings)
        except Problem as problem:
            raise Problem(str(problem) if str(problem).startswith("Line ") or not at else tr("Line {line}: {problem}", line=at, problem=str(problem))) from None
    for name, one, two, k in couplings:
        first, second = circuit.part(scope.prefix + one), circuit.part(scope.prefix + two)
        if not isinstance(first, Inductor) or not isinstance(second, Inductor) or not 0 < abs(k) <= 1:
            raise Problem(tr("{name} couples two coils by a number up to 1: “{one}” and “{two}” do not fit.", name=name, one=one, two=two))
        mutual = k * math.sqrt(first.henries * second.henries)
        first.coupled.append((mutual, second))
        second.coupled.append((mutual, first))


def _line(circuit, scope, words, depth, couplings):
    head = words[0]
    kind = head[0].lower()
    if kind == ".":
        _directive(circuit, scope, words)
        return
    name = scope.prefix + head

    def node(word):
        word = word.lower()
        if word in ("0", "gnd"):
            return -1
        if word in scope.nodes:
            return scope.nodes[word]
        return circuit.node(scope.prefix + word)

    def nodes(count):
        if len(words) < 1 + count:
            raise Problem(trn("{part} needs {n} node.", "{part} needs {n} nodes.", count, part=head))
        return [node(word) for word in words[1 : 1 + count]]

    def model(word, kinds):
        found = scope.models.get(word.lower())
        if found is None:
            raise Problem(tr("{part} asks for the model “{model}”, which is not here.", part=head, model=word))
        if found[0] not in kinds:
            raise Problem(tr("{part} cannot use “{model}”: that is a model of the kind {kind}.", part=head, model=word, kind=found[0].upper()))
        level = [one for one in found[1] if one.lower().startswith("level=")]
        if level and found[0] in ("nmos", "pmos") and evaluate(level[0].split("=")[1], scope.names) != 1:
            raise Problem(tr("The model “{model}” is of {level}; only level 1 of MOS transistors is worked out here.", model=word, level=level[0].lower()))
        values = {}
        for one in found[1]:
            key, equals, value = one.partition("=")
            if equals:
                try:
                    values[key.lower()] = evaluate(value, scope.names)
                except Problem:
                    if key.lower() not in ("mfg", "type", "vceo", "icrating", "vds", "ron", "qg"):  # (notes of the makers)
                        raise
        return found[0], values

    names = scope.names
    if kind in "rcl":
        ends = nodes(2)
        given, rest = _settings(words[3:], names)
        if rest and rest[0].lower() in scope.models:
            raise Problem(tr("{part} takes its value from a model; that is not worked out here.", part=head))
        value = evaluate(rest[0], names) if rest else given.get({"r": "r", "c": "c", "l": "l"}[kind])
        if value is None or (value <= 0 and not (kind == "r" and value == 0)):
            raise Problem(tr("{part} needs a value above 0.", part=head))
        circuit.add({"r": Resistor, "c": Capacitor, "l": Inductor}[kind](name, ends, value, *([given["ic"]] if "ic" in given and kind != "r" else [])))
    elif kind == "k":
        couplings.append((head, words[1], words[2], evaluate(words[3], names)))
    elif kind in "vi":
        circuit.add((VoltageSource if kind == "v" else CurrentSource)(name, nodes(2), signal_of(words[3:], names)))
    elif kind in "eg":
        ends = nodes(4)
        if len(words) != 6:
            raise Problem(tr("{part}: only a gain times a voltage is worked out here ({kind} out+ out- in+ in- gain).", part=head, kind=kind.upper()))
        circuit.add(Steered(name, ends, kind, evaluate(words[5], names)))
    elif kind in "fh":
        if len(words) != 5:
            raise Problem(tr("{part}: only a gain times a current is worked out here ({kind} out+ out- Vsource gain).", part=head, kind=kind.upper()))
        circuit.add(Steered(name, nodes(2), kind, evaluate(words[4], names), scope.prefix + words[3]))
    elif kind == "d":
        ends = nodes(2)
        _k, values = model(words[3], ("d",))
        area = next((evaluate(word, names) for word in words[4:] if "=" not in word and word.lower() not in ("on", "off")), 1.0)
        circuit.add(Diode(name, ends, values, area))
    elif kind == "q":
        at = 5 if len(words) > 5 and words[5].lower() in scope.models else 4
        ends = nodes(3)
        found, values = model(words[at], ("npn", "pnp"))
        area = next((evaluate(word, names) for word in words[at + 1 :] if "=" not in word and word.lower() not in ("on", "off")), 1.0)
        circuit.add(Transistor(name, ends, values, 1 if found == "npn" else -1, area))
    elif kind in "mj":
        fourth = kind == "m" and len(words) > 5 and "=" not in words[5] and words[5].lower() in scope.models
        ends = nodes(4 if fourth else 3)
        found, values = model(words[5 if fourth else 4], ("nmos", "pmos") if kind == "m" else ("njf", "pjf"))
        given, _rest = _settings(words[6 if fourth else 5 :], names)
        circuit.add(Mosfet(name, ends, values, 1 if found[0] == "n" else -1, given.get("w", 100e-6), given.get("l", 100e-6), kind == "j"))
    elif kind == "s":
        _k, values = model(words[5], ("sw", "vswitch"))
        if "von" in values:
            values.setdefault("vt", (values["von"] + values.get("voff", 0.0)) / 2)
            values.setdefault("vh", abs(values["von"] - values.get("voff", 0.0)) / 2)
        circuit.add(Switch(name, nodes(4), values))
    elif kind == "u" and len(words) > 6 and words[6].lower() == "limited":
        given, _rest = _settings(words[7:], names)
        circuit.add(Limited(name, nodes(5), given.get("gain", 1e5), given.get("drop", 0.0)))
    elif kind == "x":
        plain = [word for word in words[1:] if "=" not in word and word.lower() != "params:"]
        block = scope.blocks.get(plain[-1].lower()) if plain else None
        if block is None:
            raise Problem(tr("{part} asks for the subcircuit “{subcircuit}”, which is not here.", part=head, subcircuit=plain[-1] if plain else ""))
        outside, defaults, lines = block
        if len(plain) - 1 != len(outside):
            raise Problem(trn("{part} joins {n} nodes; the subcircuit “{subcircuit}” has {nodes}.", "{part} joins {n} nodes; the subcircuit “{subcircuit}” has {nodes}.", len(plain) - 1, part=head, subcircuit=plain[-1], nodes=len(outside)))
        given, _rest = _settings([word for word in words[1:] if "=" in word], names)
        inner = _Scope(scope, name + ".", dict(zip(outside, map(node, plain))))
        if not depth:
            circuit.blocks[name] = [node(word) for word in plain[:-1]]
        for key, value in defaults.items():
            inner.names[key] = evaluate(value, inner.names)
        inner.names.update(given)
        _fill(circuit, inner, lines, depth + 1)
    else:
        raise Problem(tr("{part}: parts that begin with “{letter}” are not worked out here.", part=head, letter=head[0].upper()))


def _directive(circuit, scope, words):
    head = words[0][1:].lower()
    if head in KNOWN_DIRECTIVES:
        circuit.analyses.append((head, words[1:]))
    elif head in ("ic", "nodeset"):
        given = re.findall(r"v\s+(\S+?)=(\S+)", " ".join(words[1:]), re.I)
        for node, value in given:
            at = circuit.node(scope.prefix + node)
            if at >= 0 and head == "ic":
                circuit.starts[at] = evaluate(value, scope.names)
    elif head == "temp":
        circuit.temperature = evaluate(words[1], scope.names)
    elif head in ("include", "inc", "lib"):
        raise Problem(tr("“{line}” asks for another file; give its text as well.", line=" ".join(words)))
    elif head in QUIET_DIRECTIVES:
        if head not in ("end", "backanno", "title", "width"):
            circuit.notes.append(tr("“{line}” of the text was not used.", line=" ".join(words)[:80]))
    else:
        raise Problem(tr("“{word}” is not known here.", word=words[0]))


def run(circuit, kind, words, stopped=None):
    """One of the deck's own analyses: run(circuit, *circuit.analyses[0])."""
    plain = [word for word in words if word.lower() not in ("uic", "startup")]
    values = [number(word) for word in plain]
    try:
        if kind == "op":
            return operating_point(circuit)
        if kind == "dc":
            return sweep(circuit, plain[0], values[1], values[2], values[3], stopped)
        if kind == "ac":
            return frequency(circuit, values[2], values[3], int(values[1]), plain[0].lower(), stopped)
        if len(values) == 1:
            values = [0.0, *values]
        step, stop, start, longest = (values + [None, None])[:4]
        return transient(circuit, stop, step, start or 0.0, longest, from_zero=len(plain) != len(words), stopped=stopped)
    except (IndexError, TypeError):
        raise Problem(tr("“.{command} {settings}” lacks a number.", command=kind, settings=" ".join(words))) from None
