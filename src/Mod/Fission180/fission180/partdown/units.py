# SPDX-License-Identifier: LGPL-2.1-or-later
"""The units of Partdown 3. Pure logic.

In version 2 a number without a unit was a length, and a file wrote its own factors into physics. In version 3
every number has its unit, any combination of them (`20 kgf-cm`, `8 mm/rev`, `10 W/m2/K`), a number without
one is a count or a ratio, and formulas keep account: a length plus a plain number is a mistake.

A number is kept as before in mm, degrees, g, s, N, MPa. Its dimensions (DIMS) are the powers of
length, mass, time, angle, temperature, current, light and amount in it. Grams, mm and seconds make a millionth
of a newton: scaled() says how many such millionths stand in a number (values.product puts them right)."""

import math
import re
from ..i18n import tr

LENGTH, MASS, TIME, ANGLE, HEAT, CURRENT, LIGHT, AMOUNT = range(8)
NONE = (0,) * 8


def _d(**powers):
    out = [0] * 8
    for name, power in powers.items():
        out["L M T A K I J n".split().index(name)] = power
    return tuple(out)


INCH, LB, G = 25.4, 453.59237, 9806.65  # mm, g, mm/s2
NEWTON = 1e6  # g mm/s2
JOULE = 1000.0 * NEWTON
FORCE, PRESSURE, ENERGY = _d(L=1, M=1, T=-2), _d(L=-1, M=1, T=-2), _d(L=2, M=1, T=-2)
POWER, VOLT = _d(L=2, M=1, T=-3), _d(L=2, M=1, T=-3, I=-1)

_PREFIXED = {  # these take k, m, u ... : (times this makes g, mm, s, deg, K, A; dimensions)
    "m": (1000.0, _d(L=1)),
    "g": (1.0, _d(M=1)),
    "s": (1.0, _d(T=1)),
    "rad": (180.0 / math.pi, _d(A=1)),
    "N": (NEWTON, FORCE),
    "Pa": (1e-6 * NEWTON, PRESSURE),
    "bar": (0.1 * NEWTON, PRESSURE),
    "J": (JOULE, ENERGY),
    "W": (JOULE, POWER),
    "Wh": (3600.0 * JOULE, ENERGY),
    "cal": (4.184 * JOULE, ENERGY),
    "Hz": (1.0, _d(T=-1)),
    "K": (1.0, _d(K=1)),
    "A": (1.0, _d(I=1)),
    "Ah": (3600.0, _d(I=1, T=1)),
    "C": (1.0, _d(I=1, T=1)),
    "V": (JOULE, VOLT),
    "ohm": (JOULE, _d(L=2, M=1, T=-3, I=-2)),
    "S": (1.0 / JOULE, _d(L=-2, M=-1, T=3, I=2)),
    "F": (1.0 / JOULE, _d(L=-2, M=-1, T=4, I=2)),
    "H": (JOULE, _d(L=2, M=1, T=-2, I=-2)),
    "Wb": (JOULE, _d(L=2, M=1, T=-2, I=-1)),
    "T": (1000.0, _d(M=1, T=-2, I=-1)),
    "L": (1e6, _d(L=3)),
    "mol": (1.0, _d(n=1)),
    "cd": (1.0, _d(J=1)),
    "lm": (1.0, _d(J=1)),
    "lx": (1e-6, _d(J=1, L=-2)),
    "Nm": (JOULE, ENERGY),
    "Ns": (NEWTON, _d(L=1, M=1, T=-1)),
    "Nms": (JOULE, _d(L=2, M=1, T=-1)),
}
_PREFIXES = {"": 1.0, "k": 1e3, "M": 1e6, "G": 1e9, "c": 1e-2, "m": 1e-3, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "n": 1e-9}
_PLAIN = {
    "inch": (INCH, _d(L=1)),
    "ft": (12 * INCH, _d(L=1)),
    "yd": (36 * INCH, _d(L=1)),
    "mile": (63360 * INCH, _d(L=1)),
    "thou": (INCH / 1000.0, _d(L=1)),
    "deg": (1.0, _d(A=1)),
    "rev": (360.0, _d(A=1)),
    "rpm": (6.0, _d(A=1, T=-1)),
    "lb": (LB, _d(M=1)),
    "oz": (LB / 16.0, _d(M=1)),
    "tonne": (1e6, _d(M=1)),
    "min": (60.0, _d(T=1)),
    "h": (3600.0, _d(T=1)),
    "day": (86400.0, _d(T=1)),
    "lbf": (LB * G, FORCE),
    "ozf": (LB / 16.0 * G, FORCE),
    "kgf": (1000.0 * G, FORCE),
    "gf": (G, FORCE),
    "psi": (LB * G / INCH**2, PRESSURE),
    "ksi": (1000.0 * LB * G / INCH**2, PRESSURE),
    "atm": (0.101325 * NEWTON, PRESSURE),
    "hp": (550 * 12 * INCH * LB * G, POWER),
    "mph": (63360 * INCH / 3600.0, _d(L=1, T=-1)),
    "Nmm": (NEWTON, ENERGY),
    "Ncm": (10.0 * NEWTON, ENERGY),
    "Nmms": (NEWTON, _d(L=2, M=1, T=-1)),
    "fl oz": (231 * INCH**3 / 128, _d(L=3)),
    "gal": (231 * INCH**3, _d(L=3)),
    "%": (0.01, NONE),
}
_SAME = {"inches": "inch", "feet": "ft", "yard": "yd", "yards": "yd", "miles": "mile", "°": "deg", "degrees": "deg",
         "hr": "h", "Ω": "ohm", "Ohm": "ohm", "l": "L", "lbs": "lb"}  # fmt: skip
_TEMPERATURES = {"degC": (1.0, 0.0), "°C": (1.0, 0.0), "degF": (1 / 1.8, 32.0), "°F": (1 / 1.8, 32.0)}  # (size, its 0 in degC)

_KNOWN = {}
for _name, (_times, _dims) in _PREFIXED.items():
    for _prefix, _more in _PREFIXES.items():
        _KNOWN[_prefix + _name] = (_times * _more, _dims)
_KNOWN.update(_PLAIN)
_KNOWN.update({new: _KNOWN[old] for new, old in _SAME.items()})
_KNOWN["ml"] = _KNOWN["mL"]
_IN_ONE_WITH_OTHERS = {"in": _KNOWN["inch"]}  # (by itself `in` begins a param's range)
_KNOWN.update({name: (size, _d(K=1)) for name, (size, _zero) in _TEMPERATURES.items()})

_PIECE = re.compile(r"([A-Za-z°µμΩ%]+)(?:\^?(\d+)|\^(-\d+))?$")
_RUN = re.compile(r"(?:fl oz(?![A-Za-z0-9_])|(?:1/)?[A-Za-z°µμΩ%][A-Za-z0-9°µμΩ%^·⋅/-]*)")
_FORCES = {"kgf", "gf", "lbf", "ozf", "N", "kN", "mN", "oz"}  # `kgf-cm`, `ft-lbf`: the only units joined by a -


class Unit:
    """times: what makes a number with this unit one in the program's own; zero: what is taken away first (degF)."""

    __slots__ = ("name", "times", "zero", "dims")

    def __init__(self, name, times, zero, dims):
        self.name, self.times, self.zero, self.dims = name, times, zero, dims

    def value(self, number):
        return (number - self.zero) * self.times


_UNITS = {}


def unit(name):
    """The Unit that a text means, or None."""
    if name not in _UNITS:
        if len(_UNITS) > 5000:
            _UNITS.clear()
        _UNITS[name] = _unit(name)
    return _UNITS[name]


def _unit(name):
    if name == "in":
        return None
    if name in _TEMPERATURES:
        size, zero = _TEMPERATURES[name]
        return Unit(name, size, zero, _d(K=1))
    if name in _KNOWN:
        times, dims = _KNOWN[name]
        return Unit(name, times * per_million(dims), 0.0, dims)
    times, dims = 1.0, NONE
    for k, part in enumerate(name.split("/")):
        if k == 0 and part == "1" and "/" in name:
            continue
        for piece in _multiplied(part):
            found = _PIECE.match(piece)
            known = found and (_KNOWN.get(found.group(1)) or _IN_ONE_WITH_OTHERS.get(found.group(1)))
            if not known:
                return None
            power = int(found.group(2) or found.group(3) or 1) * (-1 if k else 1)
            if not power or abs(power) > 12:
                return None
            times *= known[0] ** power
            dims = tuple(a + b * power for a, b in zip(dims, known[1]))
    return Unit(name, times * per_million(dims), 0.0, dims)


def _multiplied(part):
    pieces = re.split("[·⋅]", part)
    if len(pieces) == 1 and part.count("-") == 1 and set(part.split("-")) & _FORCES:
        pieces = ["ozf" if p == "oz" else p for p in part.split("-")]
    return pieces


def read(source, at):
    """(name, where it ends) of the unit that stands behind a number (blanks allowed between), or (None, at)."""
    start = at
    while start < len(source) and source[start] in " \t\u00a0":
        start += 1
    found = _RUN.match(source, start)
    if found is None:
        return None, at
    run = found.group()
    for end in range(len(run), 0, -1):
        after = source[start + end : start + end + 1]
        if (after.isalnum() or after == "_") or not unit(run[:end]):
            continue
        return run[:end], start + end
    return None, at


def dims_of_kind(kind, written):
    """The dims of a kind of param (values.KINDS, with the unit it has in Fission)."""
    if kind.startswith("temperature"):
        return dims_of("K")
    if not written:
        return NONE
    return next((dims for dims, name in KINDS.items() if name == {"stress": "pressure"}.get(kind, kind)),
                unit(written.replace("^", "").replace("*", "·")).dims)  # fmt: skip


def names():
    """What a mistyped unit is compared with."""
    return sorted(_KNOWN)


def dims_of(name):
    """The dims of a unit."""
    return unit(name).dims


def old(dims):
    """(degrees, grams, dims) of a number, as the reader of version 2 counts them."""
    return dims[ANGLE], 0 if in_newtons(dims) else dims[MASS], dims


# ---- the two scales of mass


def in_newtons(dims):
    """Is a number of these dimensions kept in N, MPa, W (not in g and mm/s2)? All that has a time in it, but g/s."""
    return dims[MASS] != 0 and dims[TIME] != 0 and dims != _d(M=1, T=-1)


def scaled(dims):
    """How many powers of a million a number of these dimensions is smaller than in g, mm and s."""
    return dims[MASS] if in_newtons(dims) else 0


def per_million(dims):
    return NEWTON ** -scaled(dims)


# ---- words


_WORDS = {
    NONE: tr("a plain number"),
    _d(L=1): tr("a length"),
    _d(L=2): tr("an area"),
    _d(L=3): tr("a volume"),
    _d(A=1): tr("an angle"),
    _d(M=1): tr("a mass"),
    _d(T=1): tr("a time"),
    _d(L=1, T=-1): tr("a speed"),
    _d(L=1, T=-2): tr("an acceleration"),
    FORCE: tr("a force"),
    ENERGY: tr("a torque or an energy"),
    PRESSURE: tr("a pressure"),
    POWER: tr("a power"),
    _d(K=1): tr("a temperature"),
    _d(L=1, A=-1): tr("a length for each turn"),
}


# no-tr: begin
FRACTIONS = "inch inches ft feet yd yard yards mile miles lb lbs oz gal psi".split() + ["fl oz"]  # `3/4 inch` is one number
# no-tr: end
ZERO_K = -273.15  # degC (temperatures are kept in degC, and a difference of 1 K is one of them)
CONSTANTS = {"gravity": (G, "mm/s2"), "absolute_zero": (ZERO_K, "K")}


def words(dims):
    if dims in _WORDS:
        return _WORDS[dims]
    names = "mm g s deg K A cd mol".split()  # no-tr
    return tr("a number in {units}", units="*".join("%s%s" % (n, "" if p == 1 else "^%d" % p) for n, p in zip(names, dims) if p))


KINDS = {  # the kind of a param or a `let` (values.KINDS) by its dimensions
    NONE: "ratio",
    _d(L=1): "length",
    _d(A=1): "angle",
    _d(M=1): "mass",
    FORCE: "force",
    ENERGY: "torque",
    PRESSURE: "pressure",
    _d(L=2): "area",
    _d(L=3): "volume",
    _d(M=1, L=-3): "density",
    _d(T=1): "time",
    _d(L=1, T=-1): "speed",
    _d(L=1, T=-2): "acceleration",
    _d(A=1, T=-1): "spin",
    _d(L=3, T=-1): "flow",
    POWER: "power",
    _d(T=-1): "frequency",
    _d(K=1): "temperature",
    _d(M=1, T=-2): "stiffness",
    _d(L=2, M=1): "inertia",
}
