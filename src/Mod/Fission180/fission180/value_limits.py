# SPDX-License-Identifier: LGPL-2.1-or-later
"""A value that goes past what fits stops at the largest value that works (Luca, 2026-10-21).

Fusion refuses a fillet radius, chamfer distance, draft angle, shell thickness... that does not
fit and the dialog waits until a smaller value is typed. Luca: "limit edits to stop at that
limit, so if I want to chamfer something to the max I can quickly drag it". So in Fission 180:
  * an arrow dragged past the limit stops there, like the end of a slider; the preview shows
    that result and the dialog says "Largest that fits here: 3.47 mm"; OK works at once;
  * a plain number typed past it is set to the limit, and the dialog says so ("5 mm does not
    fit: limited to 3.47 mm"), so nobody is surprised;
  * a value that comes from a formula ("width / 2") is never rewritten (that would break the
    formula): the dialog keeps its explanation, with the limit in it.
This deliberately differs from Fusion (it shows an error); it is Luca's decision.

The limit is found once, by bisection between a value that works and one that does not (time
budgeted), rounded toward the safe side to a tidy value at the box's precision (3.47 mm,
12.3 deg) and that value is built once more to be sure it works (the bisection can stop right on
the failing edge). It is kept for the inputs it was found for (the part before the step, the
picks, the other options: LimitCache) and every later drag step reuses it, so dragging never
stutters; other inputs find their own limit.

Pure Python (no FreeCAD, no Qt at module level): unit tested in Fission180Tests/unit.
"""

import math
import re
import time
from collections import OrderedDict

from . import busy as working_line, gc_main_thread
from .i18n import Text, english, tfmt, tjoin, tr

# The search ends by itself: it halves the gap between a value that works and one that does
# not until the gap is under the box's step (0.01 mm: about 12 builds from 30 mm), so a slow
# computer finds the same number as a fast one. Seconds are only a last-resort guard, far
# above what those builds need (it was 1.5 s, and the AI's 3 s: under load a search stopped
# early and answered "19.98 mm" and another sentence where it answers "19.99 mm"; wave 7).
# When the guard does stop a search, the value is said to be "about" that.
SLOW_S = 0.25  # of the processor's time for one build: the next ones are asked in a program beside this one, where
# the dialog can (limit_outside)
BUDGET = 30.0  # seconds: the guard of a dialog's search (counted over its builds)
MIN_TRIALS = 3  # ... and at least this many builds, even then
VERIFY_TRIES = 6  # tidy candidates tried toward the safe side before giving up on tidiness
# When the value a search starts from does not work either, these many values between it and
# the refused one are tried before the refusal counts as no limit: OpenCASCADE refuses some
# small rounds that a bigger one passes (a fillet on the surfboard's lofted skin: 0.01 and
# 0.02 mm refused, 0.05 to 0.49 mm built; wave 7, fix-8). The search ended with "no limit",
# the 1 mm typed stayed in the box with no note, and OK refused it again.
SCAN_TRIES = 4
# The search builds a model of the step (fillet_ui: the blend on the part before it); the step
# itself can still refuse the size it found (a kernel that rounds the other way, another route
# than the one the model took). The dialog then does not refuse a size it showed as fitting
# (Luca's screenshot, 2026-12-15: 4.03 mm in the box, OK refused): it holds the value these
# many steps of the box's precision below the limit, one after the other, each built for
# real, and keeps the largest that builds (step_down_values, Limiter.lower).
STEP_DOWN = (1, 2, 3, 4, 5, 10, 20, 50)
# A search that starts from a limit already found (a number typed past the value refused then,
# in the Fillet dialog: Limiter.build_typed_past; or one between the limit and its wall) is a
# second chance at a larger value, and stops at its GAP_REFUSALS-th refused build: the largest
# value built by then is the limit ("about" it, the value refused nearest it its wall, so a
# number typed between them is still built). A refused fillet can take OpenCASCADE seconds (the
# Tesla Turbine's inlet tube: 1.5 to 5 s each, the size that fits 2.68 mm): its exact
# bisection from 0.2 to the 6.35 mm typed refused nine sizes in a row and took 27 s, the
# dialog's whole preview twice as long as before (CI timed out at 30 s). Counted, not timed:
# a slow computer stops at the same value as a fast one (Limiter.gap_refusals sets it).
GAP_REFUSALS = 3
SEARCHING_VALUE = tr("Finding the largest value that fits…")
SEARCHING_ANGLE = tr("Finding the largest angle that fits…")
TRYING = tr("Trying this size…")  # (in the program beside this one, before it is made here)
NOTE_STYLE = "color: #8cc4ff;"  # the note is information, not an error (theme.py swaps it)

# Words of the "this value is too big here" refusals (fillet, chamfer, shell, draft, press pull,
# thicken...). Other refusals (a face that cannot be drafted at any angle, a missing pick) are
# not limits: a smaller value would not help, so they stay errors.
# no-tr: begin (parts of the English refusals)
LIMIT_WORDS = (
    "too big",
    "too thick",
    "too steep",
    "too small for this angle",
    "too far",
    "does not fit",
    "smaller",
    "thinner",
    "shorter",
    "never reaches",
    "into pieces",
    "separate pieces",
    "remove the whole",
    "cannot be made",
    "cannot be thickened",
    "cannot be tilted",
    "not a valid solid",
    "leaves no solid",
    "run into each other",
    "could not build",
    "command not done",  # OpenCASCADE's own words when a fillet / chamfer does not fit
    "fold over",
    "too thin",  # the limits on the other side: a value that must not get smaller
    "must be larger",
    "at least",
    "at most",
    "touch each other",
    "close up",
    "shorter than",
    "narrows",
)
# no-tr: end


def is_limit_error(text):
    """True if a refusal is of the kind a smaller (or less negative) value can cure."""
    low = (text or "").lower()
    return any(word in low for word in LIMIT_WORDS)


# -- precision ------------------------------------------------------------------------------------
def decimals(default=2):
    """The number of decimals FreeCAD's value boxes show (Preferences > General > Units)."""
    try:
        import FreeCAD as App

        value = App.ParamGet("User parameter:BaseApp/Preferences/Units").GetInt("Decimals", default)
        return max(0, min(6, int(value)))
    except Exception:
        return default


def step_for(unit="mm"):
    """The precision a limit is rounded to: the box's shown decimals in mm (0.001 in, in mm, in
    a design in inches: at 0.01 mm the note's "0.137 in" was more than the 3.47 mm found, and
    typing it was refused), 0.1 of a degree (the angle handles turn in steps of 0.1 deg)."""
    if unit == "deg":
        return 0.1
    if unit == "mm":
        from . import design_units_core

        design = _design_unit()
        if design in design_units_core.INCH_UNITS:
            return design_units_core.drag_step(design)
    return 10.0 ** -decimals()


def _digits(step):
    return max(0, int(round(-math.log10(step)))) if 0 < step < 1 else 0


def tidy(value, step, toward):
    """`value` rounded to a multiple of `step` on the side of `toward` (the safe side): 3.4789
    toward 0 -> 3.47; -3.4789 toward 0 -> -3.47; 3.4711 toward 9 -> 3.48."""
    if step <= 0:
        return value
    n = value / step
    k = math.floor(n + 1e-7) if toward < value else math.ceil(n - 1e-7)
    return round(k * step, _digits(step) + 2)


def _design_unit():
    """The design's length unit ("mm" without FreeCAD: the unit tests)."""
    try:
        from . import design_units

        return design_units.length_unit()
    except Exception:
        return "mm"


# the decimals a length is written with in a note, by the design's unit (mm: the box's own)
_UNIT_DIGITS = {"cm": 3, "m": 5, "in": 3, "ft": 4}
_MM_PER_UNIT = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}


def fmt(value, unit="mm", step=None, design=None):
    """A value as the dialog shows it in a note: '3.47 mm', '12.3°', '9.99' (unit "": a
    count, the turns of a coil). A length is written in the design's units (`design`, by
    default the active design's: an inch design read "Largest that fits here: 3.47 mm" for
    a box that takes inches)."""
    step = step or step_for(unit)
    digits = _digits(step)
    suffix = "°" if unit == "deg" else " mm" if unit == "mm" else ""
    if unit == "mm":
        design = design or _design_unit()
        if design != "mm" and design in _MM_PER_UNIT:
            value = value / _MM_PER_UNIT[design]
            digits, suffix = _UNIT_DIGITS[design], " " + design
    text = "%.*f" % (digits, value)
    if text.startswith("-") and float(text) == 0.0:
        text = text[1:]
    return text + suffix


def fmt_typed(value, unit="mm", design=None):
    """A typed value as typed: '5 mm', '0.25 mm', '30°' ('0.25 in' in an inch design)."""
    if unit == "mm":
        design = design or _design_unit()
        if design != "mm" and design in _MM_PER_UNIT:
            return "%g %s" % (round(value / _MM_PER_UNIT[design], 6), design)
    return "%g" % value + ("°" if unit == "deg" else " mm" if unit == "mm" else "")


def note_reached(limit, side, unit="mm", step=None, rough=False):
    """The note shown while a dragged value sits at its limit. `rough`: the search for it
    was stopped by its time guard (a little more may fit): "about"."""
    at = fmt(limit, unit, step)
    if side == "hi":
        if rough:
            return tr("Largest found that fits here: about {limit}", limit=at)
        return tr("Largest that fits here: {limit}", limit=at)
    if limit > 0:  # a value that must not get smaller (a pipe's section size)
        if rough:
            return tr("Smallest found that fits here: about {limit}", limit=at)
        return tr("Smallest that fits here: {limit}", limit=at)
    if rough:  # a push into the part, -30 deg...
        return tr("Furthest found that fits here: about {limit}", limit=at)
    return tr("Furthest that fits here: {limit}", limit=at)


def note_typed(typed, limit, unit="mm", step=None, rough=False):
    """The note shown when a typed value was set to the limit (`rough`: see note_reached)."""
    size, at = fmt_typed(typed, unit), fmt(limit, unit, step)
    if rough:
        return tr("{size} does not fit: limited to about {limit}", size=size, limit=at)
    return tr("{size} does not fit: limited to {limit}", size=size, limit=at)


def hint(limit, side, unit="mm", step=None):
    """The line added to the error of a formula that does not fit (it is not rewritten)."""
    return note_reached(limit, side, unit, step) + "."


# -- a refusal when no smaller value fits either ---------------------------------------------------
# A refusal says a value is "too big" and to "use a smaller size": true when a smaller one fits.
# When the search for the largest value that fits found none (the smallest one does not build
# either: a modeled thread's end before fillet_robust built through it, the independent
# verifier, 2026-12-16), the dialog's red text and its greyed OK's tooltip said "use a smaller
# size" all the same. no_smaller() takes that advice out and says that nothing smaller fits.
# no-tr: begin (patterns for the English refusals)
_ADVICE = (
    # (pattern, replacement), in this order
    (r"\buse a smaller size, or (leave)", r"\1"),
    (r",? or use a smaller (?:size|radius|distance|value)", ""),
    (r"[:;] use a smaller (?:size|radius|distance|value)(?=[.,]|$)", ""),
    (r"[:;] make one of them smaller(?=[.,]|$)", ""),
    (r"\s*(?:Use|Try) a smaller (?:size|radius|distance|value)(?: or fewer edges)?\.", ""),
    (r"\s*Make the start, end or point radii smaller\.", ""),
    (
        r"\bis too big here: the (round|bevel) does not fit on the faces next to (it|the edge)",
        r"does not fit here: the \1 has no room on the faces next to \2",
    ),
    (
        r"\bare too big here: the (round|bevel)s? do(?:es)? not fit on the faces next to "
        r"(it|the edge)",
        r"do not fit here: the \1 has no room on the faces next to \2",
    ),
    (r"\bis too big here\b", "does not fit here"),
    (r"\bare too big here\b", "do not fit here"),
)
# no-tr: end


_NO_SMALLER = re.compile(r"No smaller [\w ]+ fits either")


def no_smaller(text, words=tr("size"), smallest=None, unit="mm"):
    """`text` (a refusal of a value as too big) for a value no smaller value fixes: its advice
    to use a smaller one taken out, and a sentence that says so ("No smaller radius fits
    either: Fission 180 tried down to 0.01 mm.")."""
    out = text or ""
    if _NO_SMALLER.search(out):
        return out  # (said already)
    for pattern, replacement in _ADVICE:
        out = re.sub(pattern, replacement, out)
    out = out.rstrip()
    if out and not out.endswith("."):
        out += "."
    if smallest is not None:
        none_fits = tr(
            "No smaller {size_name} fits either: Fission 180 tried down to {smallest}.",
            size_name=words,
            smallest=fmt_typed(smallest, unit),
        )
    else:
        none_fits = tr("No smaller {size_name} fits either.", size_name=words)
    if not out:
        return none_fits
    if isinstance(text, Text):  # (the advice is found in the English alone: a translation keeps it)
        said, plain = text, english(out)
        out = Text(plain, lambda: plain if said.shown == said.english else said.shown)
    return tjoin(" ", [out, none_fits])


# -- the search -----------------------------------------------------------------------------------
def _safe(works):
    def run(value):
        try:
            return bool(works(value))
        except Exception:
            return False

    return run


def _middle(lo, hi):
    """The next value to try between `lo` (works) and `hi` (does not). Far apart on the same
    side of zero (0.01 and 50): their geometric mean (0.71), so the first builds stay near the
    value that worked and home in on the scale of the limit: a slow part's few trials then
    give a useful limit, and values far past it (a 25 mm shell wall where 3 fits, which
    crashed OpenCASCADE) are rarely built. Close together: the middle."""
    if lo * hi > 0:
        a, b = abs(lo), abs(hi)
        if max(a, b) > 4.0 * min(a, b):
            return math.copysign(math.sqrt(a * b), lo)
    return (lo + hi) / 2.0


def _tidy_middle(lo, hi, step):
    """_middle(), moved onto the nearest multiple of `step` when one lies strictly between
    `lo` and `hi`: the value that works last is then the tidy answer itself, and the build
    that checked the tidy value under an untidy one is not needed (one trial build less,
    0.3 s on a part of 180 faces)."""
    mid = _middle(lo, hi)
    if step <= 0:
        return mid
    near = round(round(mid / step) * step, _digits(step) + 2)
    a, b = min(lo, hi), max(lo, hi)
    if a + step * 1e-6 < near < b - step * 1e-6:
        return near
    return mid


def _between(good, bad, count):
    """`count` values strictly between `good` and `bad`, from `good` toward `bad`: evenly
    spaced on a log scale when they lie far apart on one side of zero (0.1 and 1: 0.16, 0.25,
    0.4, 0.63), else evenly spaced."""
    if count <= 0 or good == bad:
        return []
    n = count + 1
    if good * bad > 0 and max(abs(good), abs(bad)) > 4.0 * min(abs(good), abs(bad)):
        ratio = bad / good
        return [good * ratio ** (k / float(n)) for k in range(1, n)]
    return [good + (bad - good) * k / float(n) for k in range(1, n)]


def _settled(lo, hi, step, good):
    """True when the bisection between `lo` (works) and `hi` (does not) is done: they are
    within half a step, or no tidy value lies between the tidy value at `lo` and `hi` (the
    answer is known: 7.92 works, 8.0 does not -> 7.9; building 7.96 as well changed nothing
    but cost a trial build, 0.3-0.45 s on a part of 180 faces)."""
    if abs(hi - lo) <= step * 0.5:
        return True
    if step <= 0:
        return False
    sign = 1.0 if hi > lo else -1.0
    nearest = tidy(lo, step, lo - sign)  # the tidy value at `lo`, on the side that works
    if (nearest - good) * sign < -1e-9:
        return False  # no tidy value since `good`: the untidy edge is looked for (as before)
    return (nearest + sign * step - hi) * sign >= -1e-9


def search(
    works,
    good,
    bad,
    step,
    budget=BUDGET,
    good_known=False,
    clock=time.perf_counter,
    seen=None,
    strict=False,
    per_try=0.0,
    refusals=None,
):
    """search_steps() run to its end at once (see there)."""
    return run_steps(
        search_steps(
            works, good, bad, step, budget, good_known, clock, seen, strict, per_try, refusals
        )
    )


def run_steps(steps):
    """Run a generator of steps (search_steps, Limiter.find_steps) to its end: its result."""
    try:
        while True:
            next(steps)
    except StopIteration as stop:
        return stop.value


def search_steps(
    works,
    good,
    bad,
    step,
    budget=BUDGET,
    good_known=False,
    clock=time.perf_counter,
    seen=None,
    strict=False,
    per_try=0.0,
    refusals=None,
):
    """The search as a generator: it yields the value before every build, so a dialog can run one build
    per turn of the event loop (Background) and a dragged handle keeps moving in between; the
    generator's return value is search()'s. `seen` (a dict) follows its progress: "works" the
    nearest value built that works, "fails" the nearest one that does not.

    The value nearest `bad` that still works, between `good` (a value that works) and `bad`
    (one that does not): a tidy multiple of `step` on the side of `good`, built once more to be
    sure. Returns (limit, exact) or (None, False) when nothing between them works (then the
    refusal is not a limit); when `good` itself does not work, SCAN_TRIES values between it
    and `bad` are tried first and the first that works is the start. `exact` is False when
    the time budget stopped the bisection before it reached `step` (the limit is then on the
    safe side of the real one, maybe far from it).
    `seen` (a dict, optional) gets "fails": the value nearest `good` that was built and did
    not work (values between the limit and it were never tried).
    `works(value)` builds the result with that value and says if it is sound; an exception
    counts as "does not work".
    `strict` (the AI tools, where every try rebuilds the design): `budget` bounds the whole
    search, every build counted (the check of `good`, the bisection, the tidy value's builds):
    no build is started that the time left cannot hold, judged by the slowest build so far
    (at first `per_try`, the caller's estimate). The dialogs build only a shape: at least
    MIN_TRIALS builds, and the bisection alone is budgeted.
    `refusals` (a number, optional): the bisection stops after that many of its builds were
    refused (a search past a known limit: GAP_REFUSALS); its answer is then not exact."""
    works = _safe(works)
    good, bad = float(good), float(bad)
    if seen is not None:
        seen["fails"] = bad
    if good == bad:
        return None, False
    begun = clock()
    slowest = [max(float(per_try or 0.0), 0.0)]

    def build(value):
        t0 = clock()
        try:
            return works(value)
        finally:
            slowest[0] = max(slowest[0], clock() - t0)
            gc_main_thread.during_long_work()  # (each refused size leaves a loop with its shapes)

    def room():
        return not strict or clock() - begun + slowest[0] <= budget

    if not good_known:
        if not room():
            return None, False
        yield good
        if not build(good):
            # a few values between it and the refused one before "no limit" (SCAN_TRIES): the
            # first that works is where the bisection starts
            found = None
            for value in _between(good, bad, SCAN_TRIES):
                if not room() or (not strict and clock() - begun > budget):
                    break
                value = round(value, _digits(step) + 2)
                yield value
                if build(value):
                    found = value
                    break
            if found is None:
                return None, False
            good = found
    if seen is not None:
        seen["works"] = good  # the progress so far: a value that works, one that does not
    start = begun if strict else clock()
    lo, hi = good, bad  # lo works, hi does not (lo may be above hi for a lower limit)
    trials = refused = 0
    while not _settled(lo, hi, step, good):
        if strict:
            if not room():
                break
        elif trials >= MIN_TRIALS and clock() - start > budget:
            break
        if trials > 60:
            break
        if refusals is not None and refused >= refusals:
            break
        mid = _tidy_middle(lo, hi, step)
        trials += 1
        yield mid
        if build(mid):
            lo = mid
        else:
            hi = mid
            refused += 1
        if seen is not None:
            seen["works"], seen["fails"] = lo, hi
    if seen is not None:
        seen["fails"] = hi
    exact = _settled(lo, hi, step, good)
    toward = 1.0 if good > bad else -1.0
    digits = _digits(step) + 2
    # The tidy value just short of the refused one, when it lies beyond the last value that
    # worked (the bisection stopped between them): it may work too (2.50 rather than 2.49).
    above = tidy(hi, step, good)
    if abs(above - hi) < 1e-12:
        above = round(above + toward * step, digits)
    if exact and (above - lo) * toward < -1e-12 and room():
        yield above
        if build(above):
            return above, exact
    candidate = tidy(lo, step, good)
    for _ in range(VERIFY_TRIES):
        if (candidate - good) * toward > 1e-12:
            break  # walked past `good`: `good` itself is the answer
        if abs(candidate - lo) < 1e-12:
            return candidate, exact  # built already (by the bisection, or `good` itself)
        if not room():
            # out of time (strict): the tidy value on the safe side of the last one that
            # worked, not built (the bisection's own value is untidy: shown rounded, it could
            # read as more than what worked)
            return candidate, False
        yield candidate
        if build(candidate):
            return candidate, exact
        candidate = round(candidate + toward * step, digits)
    # no tidy value works near the edge (a jumpy kernel): the last value that worked
    return lo, False


def step_down_values(limit, step, toward, steps=STEP_DOWN):
    """The values tried, in this order, when the step itself does not build at `limit` (a limit
    the search found): `steps` steps of the box's precision from it toward `toward` (the safe
    side: the value the search started from), on that precision, never at or past `toward`.
    4.03 toward 0.1: 4.02, 4.01, 4.0, 3.99, 3.98, 3.93, 3.83, 3.53; -9.99 toward -0.01: -9.98...
    An untidy limit's tidy value on the safe side comes first."""
    if step <= 0 or abs(limit - toward) <= 1e-12:
        return []
    sign = 1.0 if toward > limit else -1.0
    digits = _digits(step) + 2
    start = tidy(limit, step, toward)
    out = [] if abs(start - limit) <= 1e-12 else [start]
    for k in steps:
        out.append(round(start + sign * k * step, digits))
    return [v for v in out if (toward - v) * sign > 1e-12 and (v - limit) * sign > 1e-12]


# -- the cache ------------------------------------------------------------------------------------
def frozen(value):
    """`value` as something a dict key can hold: lists, dicts, vectors and floats made
    hashable (floats rounded so 1.0000000001 and 1.0 are the same input)."""
    if isinstance(value, float):
        return round(value, 9)
    if isinstance(value, (str, int, bool, type(None))):
        return value
    if isinstance(value, dict):
        return tuple(sorted((str(k), frozen(v)) for k, v in value.items()))
    if isinstance(value, (list, tuple, set, frozenset)):
        items = [frozen(v) for v in value]
        return (
            tuple(sorted(items, key=repr)) if isinstance(value, (set, frozenset)) else tuple(items)
        )
    if all(hasattr(value, a) for a in ("x", "y", "z")):
        try:
            return ("vec", round(value.x, 9), round(value.y, 9), round(value.z, 9))
        except Exception:
            pass
    if hasattr(value, "hashCode") and hasattr(value, "ShapeType"):
        try:
            from . import shape_id

            return ("shape", shape_id.of(value), value.ShapeType)
        except Exception:
            pass
    if hasattr(value, "Name") and hasattr(value, "Document"):
        try:
            return ("object", value.Document.Name, value.Name)
        except Exception:
            pass
    return ("id", type(value).__name__, id(value))


def make_key(*parts):
    """The cache key of a set of inputs (any mix of shapes, names, option dicts, numbers)."""
    return tuple(frozen(p) for p in parts)


def side_of(value, good):
    """'hi' for a limit above (the value grew past it), 'lo' for one below."""
    return "hi" if value > good else "lo"


def slot_of(side, value):
    """Where a limit is kept: its side and the side of zero it lies on ("hi+", "lo-"...). A
    limit found for positive values says nothing about negative ones: a coil's height may
    not get too small going down, yet dragged through zero it is a coil the other way."""
    if side[-1:] in "+-" and len(side) == 3:
        return side
    return side + ("+" if value > 0 else "-")


SLOTS = ("hi+", "hi-", "lo+", "lo-")


def _past(refused, value, side):
    """True when `value` lies further out than `refused` on `side` ("hi": above it)."""
    sign = 1.0 if side == "hi" else -1.0
    return (value - refused) * sign > 1e-12


class LimitCache:
    """The limits found, per set of inputs (make_key). Each entry has an upper ('hi') and a
    lower ('lo') limit on each side of zero: (limit, bad, wall) when found, or (None, bad,
    None) when a search found that no smaller value helps (then it is not searched again for
    these inputs). A value past `wall` is held at `limit` without being built: `wall` is the
    limit itself when the search was exact, else the nearest value that was built and did not
    work (a search cut short by its time budget: the values between the limit and the wall
    were never tried, so they are tried, not refused). A limit holds only values on its own
    side of zero. `keep` holds objects the key names by identity (the base shape), so their
    identity cannot be reused meanwhile."""

    def __init__(self, size=48):
        self.size = size
        self.entries = OrderedDict()

    def clear(self):
        self.entries.clear()

    def get(self, key, slot):
        entry = self.entries.get(key)
        if entry is None:
            return None
        self.entries.move_to_end(key)
        if slot in ("hi", "lo"):  # either side of zero (tests, simple callers)
            return entry.get(slot + "+") or entry.get(slot + "-")
        return entry.get(slot)

    def searched(self, key, slot):
        return self.get(key, slot) is not None

    def store(self, key, side, limit, bad, keep=None, wall=None):
        """Keep `limit` (None: no limit) found when `bad` was refused; `side` is "hi" / "lo"
        (the side of zero is the refused value's) or a slot ("hi+"...); `wall`: values past
        it are held at `limit` (default: the limit itself, an exact limit)."""
        entry = self.entries.setdefault(key, {})
        if limit is not None and wall is None:
            wall = limit
        entry[slot_of(side, bad)] = (limit, bad, wall)
        if keep is not None:
            entry["keep"] = keep
        self.entries.move_to_end(key)
        while len(self.entries) > self.size:
            self.entries.popitem(last=False)

    def limit(self, key, slot):
        found = self.get(key, slot)
        return found[0] if found else None

    def clamp(self, key, value, past_refused=True):
        """(value, limit, side): `value` held at a known limit it went past on its own side
        of zero, else unchanged (limit None). `past_refused` False: a value past the refused
        value the limit was found for (never built: past_refused()) is not held."""
        entry = self.entries.get(key)
        if not entry:
            return value, None, None
        for slot in SLOTS:
            found = entry.get(slot)
            if not found or found[0] is None:
                continue
            if (slot[2] == "+" and value <= 0) or (slot[2] == "-" and value >= 0):
                continue  # the other side of zero: this limit says nothing about it
            limit, side, wall = found[0], slot[:2], found[2]
            if not past_refused and _past(found[1], value, side):
                continue
            if (side == "hi" and value > wall + 1e-12) or (side == "lo" and value < wall - 1e-12):
                return limit, limit, side
        return value, None, None

    def past_refused(self, key, value):
        """True when `value` lies past the refused value of a limit known for `key` on its
        side (values out there were never built)."""
        entry = self.entries.get(key) or {}
        for slot in SLOTS:
            found = entry.get(slot)
            if not found or found[0] is None:
                continue
            if (slot[2] == "+" and value <= 0) or (slot[2] == "-" and value >= 0):
                continue
            if _past(found[1], value, slot[:2]):
                return True
        return False

    def on_limit(self, key, value):
        """(limit, side) when `value` sits right on a known limit, else None."""
        entry = self.entries.get(key) or {}
        for slot in SLOTS:
            found = entry.get(slot)
            if found and found[0] is not None and abs(value - found[0]) < 1e-9:
                return found[0], slot[:2]
        return None


class Limiter:
    """What a dialog keeps for its limited values: the cache, the note it shows, and the
    search with the dialog's own build check. One per dialog.

        value, note = limiter.clamp(key, value, typed)      every drag step / typed number
        limit = limiter.find(key, works, value, good)        once, after a value was refused
    """

    def __init__(self, unit="mm", budget=BUDGET):
        self.unit = unit
        self.budget = budget
        self.cache = LimitCache()
        self._note = ""  # what the dialog shows under its boxes (not an error): .note
        self.note_key = None  # the inputs the note was made for (None: any)
        self.key_now = None  # the dialog's inputs now, for the value edited (a function)
        self.searches = 0  # bisections run (tests: never on every drag step)
        self.search_clock = time.perf_counter  # tests give a fake clock
        self.rough = set()  # the keys whose limit a search's time guard cut short: "about"
        # key -> (the limit the search found, the safe side, the value held now, values
        # tried): a limit the step itself did not build, stepped down (lower())
        self.lowered = {}
        # A typed number past the refused value a limit was found for is built, not held
        # (fillet_ui sets it): the sizes that build need not be one interval (a round just
        # past the rim of a ledge, cut flush by the wall, builds where a smaller one did
        # not), and a number past anything built for that limit may build. Its refusal
        # searches the gap from the limit to it (find_steps). A drag still stops at the limit.
        self.build_typed_past = False
        # A search from a limit already found stops at this many refused builds (None: it
        # goes on to the box's step; fillet_ui sets GAP_REFUSALS): see GAP_REFUSALS.
        self.gap_refusals = None

    def step(self, unit=None):
        return step_for(self.unit if unit is None else unit)

    @property
    def note(self):
        """The note, as long as the inputs it was made for have not changed: "80° does not
        fit: limited to 71.5°" is not true any more once Flip is clicked (review finding L5)."""
        if self._note and self.note_key is not None and self.key_now is not None:
            try:
                now = self.key_now()
            except Exception:
                now = None
            if now is not None and now != self.note_key:
                self._note = ""
                self.note_key = None
        return self._note

    @note.setter
    def note(self, text):
        self._note = text or ""
        self.note_key = None

    def _say(self, text, key):
        self._note = text or ""
        self.note_key = key if text else None

    def clamp(self, key, value, typed=False, unit=None):
        """The value to use: held at the cached limit it went past (the note says so), else
        unchanged (and the note is cleared). Never builds anything."""
        unit = self.unit if unit is None else unit
        held, limit, side = self.cache.clamp(
            key, value, past_refused=not (typed and self.build_typed_past)
        )
        rough = key in self.rough
        if limit is None:
            self.note = ""
            on = self.cache.on_limit(key, value)  # sitting right on it (the arrow let go there)
            if on is not None:
                self._say(note_reached(on[0], on[1], unit, self.step(unit), rough), key)
            return value
        self._say(
            (
                note_typed(value, limit, unit, self.step(unit), rough)
                if typed
                else note_reached(limit, side, unit, self.step(unit), rough)
            ),
            key,
        )
        return held

    def known(self, key, value):
        """The cached limit `value` went past, or None (nothing is built)."""
        return self.cache.clamp(key, value)[1]

    def find(self, key, works, value, good, good_known=False, unit=None, keep=None):
        """The limit on the side of `value` (refused) for these inputs: from the cache, or
        searched once between `good` and `value`. None when nothing between works (not a
        limit: the refusal stays) - remembered too, so it is not searched again."""
        return run_steps(self.find_steps(key, works, value, good, good_known, unit, keep))

    def find_steps(
        self,
        key,
        works,
        value,
        good,
        good_known=False,
        unit=None,
        keep=None,
        clock=None,
        progress=None,
        fails=None,
    ):
        """find() as a generator that yields before every build (search_steps); `clock`: the
        search's clock (Background gives one that counts only the builds' time); `progress`:
        a dict that follows the search (search_steps' `seen`); `fails`: a value between `good`
        and `value` already known not to work (an earlier search cut off): the search starts
        from there."""
        side = side_of(value, good)
        slot = slot_of(side, value)
        sign = 1 if side == "hi" else -1
        found = self.cache.get(key, slot)
        wall = None
        if found is not None:
            limit, wall = found[0], found[2]
            if limit is None:
                return None
            if (value - wall) * sign > 1e-12 and not self._beyond(found, value, side):
                return limit
            # a value between the known limit and its wall (never tried, or the first refused
            # value), or past the value refused when the limit was found (a number the dialog
            # built: build_typed_past): search that gap
            good, good_known = limit, True
        self.searches += 1
        seen = progress if progress is not None else {}
        bad = value
        if fails is not None and (fails - good) * sign > 1e-12 and (value - fails) * sign > 1e-12:
            bad = fails
        limit, exact = yield from search_steps(
            works,
            good,
            bad,
            self.step(unit),
            self.budget,
            good_known=good_known,
            clock=clock or self.search_clock,
            seen=seen,
            # (a second chance past a known limit: bounded by its refusals, GAP_REFUSALS)
            refusals=self.gap_refusals if found is not None else None,
        )
        if limit is not None and (limit - value) * sign >= 0:
            limit = None  # a "limit" beyond the refused value: the value works after all
        # a larger limit than the known one, found by a search stopped short (its refusals, or
        # the time guard): not presented as the exact limit either ("about")
        better = not exact and found is not None and limit is not None
        better = better and (limit - found[0]) * sign > 1e-12
        if limit is None and found is not None:
            # the gap held nothing better: the known limit stays, `value` is a wall now
            limit, exact, seen["fails"] = found[0], False, value
        new_wall = None
        if limit is not None and not exact:
            # cut short (the time budget, or the refusals of a search past a known limit): only
            # values past the nearest refused one are held without a build (Limiter.clamp);
            # the ones before it are tried when they come
            new_wall = seen.get("fails", value)
            # (the known wall when it is nearer, and still past the limit: one below a larger
            # limit found now would hold the values between them, which build, at the limit)
            if wall is not None and (wall - new_wall) * sign < 0 and (wall - limit) * sign >= 0:
                new_wall = wall
        self.cache.store(key, slot, limit, value, keep, wall=new_wall)
        if (limit is not None and not exact and found is None) or better:
            self.rough.add(key)  # stopped by the time guard: the notes say "about"
        elif exact:
            self.rough.discard(key)
        return limit

    def cached(self, key, value, good):
        """(True, limit) when the cache answers find() for `value` without building anything
        (limit None: no smaller value helps), else (False, None)."""
        side = side_of(value, good)
        sign = 1 if side == "hi" else -1
        found = self.cache.get(key, slot_of(side, value))
        if found is None:
            return False, None
        limit, wall = found[0], found[2]
        if limit is None:
            return True, None
        if (value - wall) * sign > 1e-12 and not self._beyond(found, value, side):
            return True, limit
        return False, None

    def _beyond(self, found, value, side):
        """True when `value`, refused, lies past the value refused when the limit `found` was
        found, and this dialog builds such numbers (build_typed_past): its gap is searched."""
        return self.build_typed_past and _past(found[1], value, side)

    def lower(self, key, failed, toward, unit=None):
        """The step itself does not build at `failed`, the limit found for these inputs (the
        value is held there): the next value of step_down_values() below the limit the search
        found becomes the limit (a value past it is held there, as before). The dialog holds
        the value there and builds it for real; while that fails too it calls this again.
        Returns the new limit, or None once every value tried failed (the refusal stays)."""
        gone = self.lowered.get(key)
        if gone is None or abs(gone[2] - failed) > 1e-9:
            gone = (failed, toward, failed, 0)
        found, toward, _now, used = gone
        values = step_down_values(found, self.step(unit), toward)
        if used >= len(values):
            return None
        value = values[used]
        self.lowered[key] = (found, toward, value, used + 1)
        side = "hi" if found > toward else "lo"
        self.cache.store(key, slot_of(side, found), value, found)
        return value

    def limited(self, key, value, limit, typed, unit=None):
        """Set the note for `value` held at `limit` (found just now)."""
        self._say(self.text(key, value, limit, typed, unit), key)

    def text(self, key, value, limit, typed, unit=None):
        """The note for `value` held at `limit` (found for the inputs `key`), not shown: a
        dialog that holds several values at once puts their notes together (compose_note)."""
        unit = self.unit if unit is None else unit
        side = side_of(value, limit) if value != limit else "hi"
        rough = key in self.rough
        if typed:
            return note_typed(value, limit, unit, self.step(unit), rough)
        return note_reached(limit, side, unit, self.step(unit), rough)

    def say(self, text, key):
        """Show `text` as the note, for as long as the dialog's inputs are `key` (key_now)."""
        self._say(text, key)


# -- several values edited before the preview caught up ---------------------------------------
# (the independent verifier, 2026-12-16: Distance 50, Tab, and within 0.3 s Distance 2 = 2 in a
# Two Distances chamfer. The search for Distance's limit was cut off by the edit of Distance 2,
# the refusal of (50, 2) was then searched on Distance 2 alone, with Distance still at 50: no
# Distance 2 fits that, so the refusal stayed, "Distance 50 mm is too big here", the box said 50
# and OK did nothing. Every value edited since the last preview that worked is a candidate now.)
def next_limit(candidates, look):
    """What to do about a refusal when several values were edited since the last preview that
    worked. `candidates`: those values, in the order they were first edited (formulas left
    out: they are never held). `look(candidate, others_back)` -> (answer, detail):

        "hold", detail     its limit is known and it is past it: hold it there
        "search", None     a search for its limit started (the preview comes when it ends)
        "none", None       no value of it fits (or it is not past its limit) with the others
        "skip", None       nothing to look at

    `others_back` False: its limit with the other values as they are now. Only when none of
    them can be held that way (each refused value is too big whatever the others' sizes, a
    pair where each is past what fits with the other one), each is looked at again with the
    other edited values back at the sizes of the last preview that worked, as if they had
    been typed one at a time; the next refusal then finds the next one's limit with it held.
    Returns (candidate, others_back, answer, detail) for the first "hold" or "search", or
    None when no value can be held (the refusal stays)."""
    for others_back in (False, True):
        for candidate in candidates:
            answer, detail = look(candidate, others_back)
            if answer in ("hold", "search"):
                return candidate, others_back, answer, detail
    return None


def compose_note(items):
    """The note of the values held at their limits since the last edit, `items`: [(name,
    note, last)] in the order they were held (`name`: what the dialog calls the value,
    "Distance 2"; `last`: it is the value edited last). One value, the one just edited: its
    note as it always read ("50 mm does not fit: limited to 4.99 mm"). Otherwise each note
    says which value it is about ("Distance 1: 50 mm does not fit: limited to 4.99 mm"), one
    line each."""
    items = [item for item in items if item[1]]
    if not items:
        return ""
    if len(items) == 1 and items[0][2]:
        return items[0][1]
    return tjoin(
        "\n", [tfmt("{size}: {note}", size=name, note=note) if name else note for name, note, _last in items]
    )


class _WaitCursor:
    """A wait cursor while a search runs at once (OK pressed during a search)."""

    def __enter__(self):
        self.job = working_line.begin(tr("Looking for the largest size that fits"))
        self.on = False
        try:
            from .compat import QtCore, QtWidgets

            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            self.on = True
        except Exception:
            pass
        return self

    def __exit__(self, *exc):
        working_line.end(self.job)
        if self.on:
            try:
                from .compat import QtWidgets

                QtWidgets.QApplication.restoreOverrideCursor()
            except Exception:
                pass
        return False


_WORKING = set()  # Background searches running, and dialogs with a preview still to come after one


def working():
    """True while a Background search runs, or a dialog's preview after one is still to come
    (the GUI tests wait for it, as they wait for a recompute)."""
    return bool(_WORKING)


def busy(obj, on=True):
    """Count `obj` as working (on) or not (working())."""
    if on:
        _WORKING.add(obj)
    else:
        _WORKING.discard(obj)


class Background:
    """Runs a search (Limiter.find_steps) one build per turn of Qt's event loop, so the dialog,
    and a handle being dragged, keep running between the builds (Luca, 2026-10-22: "the angle
    dragger doesn't even update either: it waits behind for the model to update"). The clock
    it gives the search counts only the time spent in its builds, so the time budget means
    what it means when the search runs at once. on_done(result) is called once at the end
    (not after cancel()).

    `paused()` (optional): True while no build may run now (a handle is being dragged: a
    trial build would freeze it for its whole length, review finding DRAFT-2-F1); the job
    looks again every PAUSE_POLL_MS. finish() does not wait for it.

    `outside(value)` (optional) -> (module, function, shapes, arguments): that value asked in a program beside this
    one (tries_outside). Once a build took SLOW_S here (`slow`: the dialog's own did already) the next ones are asked
    there: no build stops the window then, and nothing waits for a hand or a key either.

    `beside(value)` (optional) -> tries_outside.no_wait's list for that value: empty when it was built here (it puts
    what came out into `answers`), else what is asked beside this one, because OpenCASCADE may not come back from it.
    `said(key, answer)` hears about that; then the value is built here, unless it has put it into `answers` itself.

    `pieces(value)` (optional) -> a generator (piecewise): the build of that value, a little in each turn; what it
    makes is kept where the search's own build of the value finds it.

    (wave 7, the book replay) No build either for INPUT_REST_S after a key or a mouse press:
    on a part with a modeled thread one trial build takes a second or two, and with a build
    between every two keys a size typed right after a pick (the Fire Piston's 0.02 in for
    the chamfer of its end face) took nine seconds to arrive. The first key waits for the
    build that is running; then the search rests while the person types, and the typed
    size ends it."""

    PAUSE_POLL_MS = 25
    OUTSIDE_POLL_MS = 10
    INPUT_REST_S = 0.4

    def __init__(
        self, make_steps, on_done, key=None, paused=None, outside=None, slow=False, pieces=None, beside=None, said=None
    ):
        self.outside, self.slow = outside, slow
        self.pieces, self.going = pieces, None  # (going: the pieces of the next value's build)
        self.beside, self.said = beside, said
        self.question = None  # what the other program is asked now
        self.about = None  # (the key of what beside() asked)
        self.asked = None
        self.answers = {}  # value -> does it fit, as it said (the dialog's works() looks here first)
        self.spent = 0.0
        self._in = None
        self.key = key
        self.done = False
        self.result = None
        self.on_done = on_done
        self.paused = paused
        self.steps = make_steps(self.clock)
        self.timer = None
        self.last_input = None  # () -> when the person last pressed a key or a button
        self._watch = None

    def clock(self):
        if self._in is None:
            return self.spent
        return self.spent + (time.perf_counter() - self._in)

    def start(self):
        from .compat import QtCore

        self.timer = QtCore.QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self._tick)
        busy(self)
        self._watch_input()
        self.timer.start()

    def _watch_input(self):
        """Note when the person presses a key or a mouse button while the search runs."""
        try:
            from .compat import QtCore, QtWidgets

            app = QtWidgets.QApplication.instance()
            if app is None:
                return
            kinds = (QtCore.QEvent.KeyPress, QtCore.QEvent.MouseButtonPress)
            move, none = QtCore.QEvent.MouseMove, QtCore.Qt.NoButton

            class Watch(QtCore.QObject):
                at = None

                def eventFilter(self, obj, event):
                    try:
                        kind = event.type()
                        if kind in kinds or (kind == move and event.buttons() != none):
                            self.at = time.perf_counter()
                    except Exception:
                        pass
                    return False

            watch = self._watch = Watch()
            app.installEventFilter(watch)
            self.last_input = lambda: watch.at
        except Exception:
            self._watch = None

    def _unwatch_input(self):
        watch, self._watch = self._watch, None
        if watch is None:
            return
        try:
            from .compat import QtWidgets

            app = QtWidgets.QApplication.instance()
            if app is not None:
                app.removeEventFilter(watch)
        except Exception:
            pass

    def _typing(self):
        """True for INPUT_REST_S after the person's last key, mouse press or move with a
        button held (typing, the view being turned, something being dragged)."""
        try:
            at = self.last_input() if self.last_input is not None else None
            return at is not None and time.perf_counter() - at < self.INPUT_REST_S
        except Exception:
            return False

    def step(self):
        """One build (or the end). True when the search has ended."""
        if self.done:
            return True
        self._in = time.perf_counter()
        try:
            worked = time.thread_time()
            value = next(self.steps)
            self.slow = self.slow or time.thread_time() - worked > SLOW_S
            self.asked = value
            if self.outside is not None and self.slow and value is not None:
                self._ask(value)
            elif self.pieces is not None and value is not None:
                self.going = self.pieces(value)
            return False
        except StopIteration as stop:
            self.result = stop.value
            self.done = True
            return True
        except Exception:
            self.result = None
            self.done = True
            return True
        finally:
            self.spent += time.perf_counter() - self._in
            self._in = None

    def _piece(self):
        """A little of the build that comes next. False: it is all there."""
        if self.going is None:
            return False
        self._in = time.perf_counter()
        try:
            next(self.going)
            return True
        except StopIteration:
            pass
        except Exception as exc:
            _warn("value limit, in pieces: %s" % exc)  # (the search builds it itself)
        finally:
            self.spent += time.perf_counter() - self._in
            self._in = None
        self.going = None
        return False

    def _ask(self, value):
        from . import tries_outside

        self.question = None
        try:
            wanted = self.outside(value)
            self.question = tries_outside.ask(*wanted) if wanted else None
        except Exception as exc:
            _warn("value limit: %s" % exc)
        if self.question is None:
            self.outside = None  # (no such program: the rest is tried here)

    def _answered(self):
        """False while the other program works on the next value."""
        if self.question is None:
            return True
        found = self.question.answer()
        if found is None:
            return False
        self.question = None
        if self.about is not None:
            about, self.about = self.about, None
            if not self.said(about, found):
                self.beside = None  # (nobody can say there: the rest is built here, come what may)
            self.spent += found.seconds
            return True
        if found.fits is None:
            self.outside = None
        else:
            self.answers[self.asked] = found.fits
            self.spent += found.seconds
        return True

    def _try_first(self):
        """The next value by beside(). True while the other program has it."""
        if self.beside is None or self.asked is None or self.asked in self.answers:
            return False
        self._in = time.perf_counter()
        try:
            worked = time.thread_time()
            asked = self.beside(self.asked)
            self.slow = self.slow or time.thread_time() - worked > SLOW_S
        except Exception as exc:
            _warn("value limit: %s" % exc)
            self.beside, asked = None, ()
        finally:
            self.spent += time.perf_counter() - self._in
            self._in = None
        if asked:
            self.about, self.question = asked[-1]
        return bool(asked)

    def _drop_question(self):
        question, self.question, self.about = self.question, None, None
        if question is not None:
            question.drop()

    def _tick(self):
        try:
            if self.done:
                return
            if not self._answered():
                self.timer.setInterval(self.OUTSIDE_POLL_MS)
                self.timer.start()
                return
            if self._waits():
                self.timer.setInterval(self.PAUSE_POLL_MS)
                self.timer.start()
                return
            if self._try_first():
                self.timer.setInterval(self.OUTSIDE_POLL_MS)
                self.timer.start()
                return
            if not self._piece() and self.step():
                self._end()
            elif self.timer is not None:
                self.timer.setInterval(0)
                self.timer.start()
        except Exception:
            self.done = True
            busy(self, False)
            self._unwatch_input()

    def _waits(self):
        if self.timer is None or self.asked in self.answers:
            return False
        if self._typing():
            return True
        if self.paused is None:
            return False
        try:
            return bool(self.paused())
        except Exception:
            return False

    def _end(self):
        callback, self.on_done = self.on_done, None
        self._unwatch_input()
        try:
            if callback is not None:
                callback(self.result)
        finally:
            busy(self, False)

    def finish(self):
        """Run what is left now (OK pressed meanwhile) and report the result."""
        if self.timer is not None:
            self.timer.stop()
        self._drop_question()
        self.outside = self.beside = None
        while self._piece() or not self.step():
            pass
        self._end()
        return self.result

    def cancel(self):
        """Forget the search (the inputs changed, the dialog closed): no report."""
        self.on_done = None
        self.done = True
        busy(self, False)
        self._unwatch_input()
        self._drop_question()
        self.going = None
        if self.timer is not None:
            self.timer.stop()
        try:
            self.steps.close()
        except Exception:
            pass


class Heard:
    """An answer of tries_outside waited for with the window alive: then(answer), not after cancel()."""

    def __init__(self, question, then, key=None):
        from .compat import QtCore

        self.question, self.then, self.key, self.done = question, then, key, False
        self.timer = QtCore.QTimer()
        self.timer.setInterval(Background.OUTSIDE_POLL_MS)
        self.timer.timeout.connect(self._look)
        busy(self)
        self.timer.start()

    def _look(self):
        try:
            answer = self.question.answer()
            if answer is None or self.done:
                return
            self.done = True
            self.timer.stop()
            try:
                self.then(answer)
            finally:
                busy(self, False)
        except Exception as exc:
            _warn("value limit: %s" % exc)

    def cancel(self):
        if not self.done:
            self.done = True
            self.timer.stop()
            self.question.drop()
            busy(self, False)


def note_label():
    """The line under a dialog's message that says a value was held at its limit (blue: it is
    information, not an error; theme.py gives it the light look's blue)."""
    from .compat import QtWidgets

    label = QtWidgets.QLabel("")
    label.setObjectName("Fission180LimitNote")
    label.setWordWrap(True)
    label.setStyleSheet(NOTE_STYLE)
    label.setVisible(False)
    return label


def show_note(label, text):
    """Show `text` in a note_label() (hidden when there is nothing to say)."""
    try:
        if label is None:
            return
        label.setText(text or "")
        label.setVisible(bool(text))
    except RuntimeError:
        pass  # the dialog went away


class ShowWhenLeft:
    """A number typed in a box and held at a limit while it is being typed: the box keeps
    what is typed (rewriting it under the cursor would be rude) and shows the limit once it
    is left (Enter, Tab, a click elsewhere), unless something else was typed meanwhile.
    For taskui.DistanceField boxes (FreeCAD's number box)."""

    def __init__(self):
        self.pending = {}  # value name -> (the number typed, the limit it was held at)
        self.watched = set()
        self.fields = {}  # value name -> its field

    def hold(self, key, field, typed, held):
        """Show `held` in `field` once it is left (if it then still holds `typed`)."""
        self.pending[key] = (float(typed), float(held))
        self.fields[key] = field
        if key in self.watched:
            return
        try:
            field.widget.editingFinished.connect(lambda k=key, f=field: self._left(k, f))
            self.watched.add(key)
        except Exception:
            pass

    def _left(self, key, field):
        try:
            item = self.pending.pop(key, None)
            if item is None or getattr(field, "_typed", None) is not None:
                return
            if abs(float(field.value()) - item[0]) < 1e-9:
                field.set_value(item[1])
        except Exception:
            pass  # the box went with its dialog

    def show_now(self):
        """OK (or Enter) while a number held at its limit is still being typed: every box
        shows the value used now, not the number typed (Luca's screenshot, 2026-12-15: what
        OK makes is what the box shows)."""
        for key, (typed, held) in list(self.pending.items()):
            self.pending.pop(key, None)
            field = self.fields.get(key)
            try:
                if field is not None and abs(float(field.value()) - typed) < 1e-9:
                    field.set_value(held)
            except Exception:
                pass  # the box went with its dialog


def show_held(shower, key, field, typed, held):
    """`held` in `field` now when nothing is being typed in it, else once it is left."""
    if field is None:
        return
    if getattr(field, "_typed", None) is None:
        field.set_value(held)
    elif shower is not None:
        shower.hold(key, field, typed, held)


class LimitedValues:
    """The part of a dialog that holds its values at their limits (a mixin: Shell, Draft,
    Press Pull, Thicken...). The dialog gives:

        limit_key(what)          the inputs the limit of value `what` depends on (make_key)
        limit_works(what)        works(value): that value builds (nothing in the document)
        limit_value(what)        the value now
        limit_set(what, value)   use `value` (options, the box unless a number is being typed
                                 in it, the arrow)
        limit_start(what, value) a value near zero on the side of `value` that should work
        limit_keep()             what the key names by identity (the part before the step)
        limit_unit(what)         "mm" or "deg"

    and may give:

        limit_name(what)         what the note calls the value when it names it ("Inside
                                 Thickness"; default: `what`)
        limit_in_use(what)       False while the value does not count (side two of a one-sided
                                 extrude: never held then; default True)
        limit_with(values, make) make() with the dialog's values replaced by `values` for a
                                 moment (default: in self.options)

    and calls limit_edit() for every new value (it returns the value to use), limit_good()
    when a preview worked, limit_refused(reason) when it was refused (True: a value was held
    at its limit, preview again) and limit_hint(error) for the error of a formula.

    Every value edited since the last preview that worked is kept (_limit_edits), not only the
    last one. A refusal looks at them in the order they were edited, each with the others as
    they are now, then each with the others back at the last preview that worked (next_limit):
    one value is held per refusal, and the preview of it says whether another must be held too.
    (The Fillet / Chamfer dialog's race, 2026-12-16, here too: in Extrude, Taper Angle -60, Tab,
    and the other side's 5 typed before the preview caught up; in Shell, Inside 50 then Outside
    2 while the inside wall's limit was looked for. The refusal of both was looked at on the
    value typed last alone, which no value of it cures: "no limit" was kept, the red text
    stayed, the first box kept its number and OK did nothing.)

    A dialog with LIMIT_STEPS_DOWN set does not refuse a value held at its limit when its own
    build fails there (limit_works is a model of that build): limit_refuse() holds it a step
    below instead ("again"), as often as STEP_DOWN allows (limit_step_down).

    When the values edited cannot be held at any limit (no value of each fits with the
    others) the refusal stays and OK is greyed, its tooltip the reason, until something
    changes (limit_ok_state(), called by the dialog where it shows its message)."""

    LIMIT_STEPS_DOWN = False

    def limit_init(self):
        self.limits = Limiter()
        self.limits.key_now = self._limit_key_now  # a note goes when its inputs change
        self.limit_shower = ShowWhenLeft()  # a typed number held: the box shows the limit
        self._limit_edit = None  # (value name, "typed" / "dragged" / "formula"): the last
        # every value edited since the last preview that worked (value name -> "typed" /
        # "dragged" / "formula", in the order first edited): the refusal looks at each
        self._limit_edits = OrderedDict()
        self._limit_sources = {}  # value name -> how it was set last
        # the values held at their limits since the last edit (value name -> its note), and
        # the inputs they were held for: their notes show together (compose_note)
        self._limit_held_lines = OrderedDict()
        self._limit_held_key = None
        self._limit_ok = {}  # value name -> its value in the last preview that worked
        self._limit_fit_back = set()  # (inputs, value) found to fit with the others put back
        self._limit_busy = False
        self._limit_good = {}  # value name -> (key, value whose preview worked)
        self._limit_job = None  # a Background search running (limit_refused_soon)
        # value name -> (key, a value that works, one that does not): what a search learnt
        # before it was cut off (the value went back below what it had found to fail)
        self._limit_partial = {}
        self._limit_numbers_typed = {}  # value name -> the number typed last (for its note)
        # OK greyed while a refusal that no value can cure stays (limit_ok_state)
        self._limit_stuck = None  # the inputs that refusal was about
        self._limit_ok_greyed = None  # the OK button while it is greyed
        self._limit_ok_tip = None  # ... and its own tooltip and style
        self._limit_ok_style = None
        self._limit_ok_watched = []  # the boxes whose typing gives it back

    _limit_hint_job = None  # a Background search for limit_hint_soon
    limit_slow = False  # the dialog's own build took SLOW_S: the search asks outside from its first value on

    def limit_pieces(self, what):
        """A function: value -> its build as a generator (Background's `pieces`), or None."""
        return None

    def limit_outside(self, what):
        """A function: value -> (module, function, shapes, arguments) for tries_outside.ask(), the same question
        limit_works(what) answers here. None: it cannot be asked there."""
        return None

    def limit_unit(self, what):
        return "mm"

    def limit_name(self, what):
        return what

    def limit_in_use(self, what):
        return True

    def limit_with(self, values, make):
        """make() with the dialog's values replaced by `values` ({value name: value}) for a
        moment: limit_key() / limit_works() called inside see them (the other values edited
        put back at the last preview that worked: next_limit's others_back). The default
        replaces them in the dialog's options (self.options) and puts them back after."""
        if not values:
            return make()
        options = self.options
        missing = object()
        saved = {name: options.get(name, missing) for name in values}
        try:
            options.update(values)
            return make()
        finally:
            for name, value in saved.items():
                if value is missing:
                    options.pop(name, None)
                else:
                    options[name] = value

    def limit_snapshot(self):
        """{value name: value} as they are now (kept when a preview worked: limit_good). The
        default: the numbers of the dialog's options (self.options)."""
        options = getattr(self, "options", None) or {}
        return {
            name: float(value)
            for name, value in options.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }

    def _limit_key_with(self, what, values):
        return self.limit_with(values, lambda: self.limit_key(what))

    def _limit_works_with(self, what, values):
        return self.limit_with(values, lambda: self.limit_works(what))

    def _limit_key_now(self):
        """The inputs now of the values the note is about: the ones held at their limits since
        the last edit, else the value edited last (None: nothing edited)."""
        held = list(self._limit_held_lines)
        if held:
            return self._limit_held_key_of(held)
        if self._limit_edit is None:
            return None
        return self.limit_key(self._limit_edit[0])

    def _limit_held_key_of(self, names):
        if len(names) == 1:
            return self.limit_key(names[0])
        return tuple(self.limit_key(name) for name in names)

    def limit_forget(self):
        """A value that has no limit was edited (a count of teeth): it is never held and the
        note goes (it was about the edit before). The values edited before it since the last
        preview that worked are still held when they do not fit, each found with it as it is
        now (Gear: Hole Diameter 60, Tab, and Number of Teeth 30 within a moment kept the hole
        red, and OK did nothing); a search running was made with its old value: cut off."""
        self._limit_edit = None
        self._limit_held_lines.clear()
        self._limit_stuck = None
        self.limit_cancel()
        self.limits.note = ""
        self.limit_ok_allow(True)

    def limit_keep(self):
        return None

    def limit_start(self, what, value):
        step = step_for(self.limit_unit(what))
        return step if value > 0 else -step

    def limit_edit(self, what, value, source):
        """A new value (`source`: "typed", "dragged" or "formula"): held at a limit known for
        these inputs (never a formula's). Builds nothing."""
        self._limit_edit = (what, source)
        self._limit_edits[what] = source  # (one edited before keeps its place)
        self._limit_sources[what] = source
        self._limit_held_lines.clear()  # a new edit: the note is about it now
        self._limit_stuck = None
        self.limit_ok_allow(True)
        self._limit_stale(what, value)
        if source == "typed":
            self._limit_numbers_typed[what] = value
        if source == "formula":
            self.limits.note = ""
            return value
        try:
            return self.limits.clamp(
                self.limit_key(what), value, source == "typed", self.limit_unit(what)
            )
        except Exception:
            return value

    def _limit_stale(self, what, value):
        """A Background search is cut off once another value is edited (it was made with that
        one's old value: the refusal that comes next looks at every value edited since the last
        preview that worked), and once its own value goes back below the nearest value it found
        not to work (review findings DRAFT-1-F2, DRAFT-2-F1): the new value may work, and its
        preview must not wait for a search it does not need. What the search learnt is kept
        (_limit_partial): if the new value is refused too, the next search starts from there.
        A value still past what failed keeps the search going (its limit holds that value too)."""
        job = getattr(self, "_limit_job", None)
        if job is None or job.done:
            return
        if getattr(job, "what", None) != what:
            self.limit_cancel()
            return
        try:
            value = float(value)
            sign = job.sign
            fails = job.progress.get("fails", job.value)
            if value * job.value > 0 and (value - fails) * sign >= -1e-12:
                return
            works = job.progress.get("works")
            if works is not None and value * job.value > 0:
                self._limit_partial[what] = (job.key, works, fails)
        except Exception:
            pass
        self.limit_cancel()

    def _limit_bracket(self, what, key, value, good, known):
        """(good, known, fails) for a search of `value`: an earlier search cut off for the same
        inputs may have found a value nearer `value` that works and one that does not."""
        found = self._limit_partial.get(what)
        if found is None or found[0] != key:
            return good, known, None
        works, fails = found[1], found[2]
        sign = 1.0 if value > good else -1.0
        if works * value > 0 and (works - good) * sign > 1e-12 and (value - works) * sign > 1e-12:
            good, known = works, True
        if (fails - good) * sign > 1e-12 and (value - fails) * sign > -1e-12:
            return good, known, fails
        return good, known, None

    def limit_held(self, what, value):
        """`value` held at the limit known for these inputs (no note, nothing built): what a
        number being typed in a box stands for until the box is left."""
        try:
            return self.limits.cache.clamp(self.limit_key(what), value)[0]
        except Exception:
            return value

    def limit_good(self):
        """The preview worked: its values are known good ones for these inputs."""
        names = list(self._limit_edits)
        if self._limit_edit is not None and self._limit_edit[0] not in names:
            names.append(self._limit_edit[0])
        for what in names:
            try:
                key = self.limit_key(what)
                # a number still being typed past the limit stands for the held value (the
                # box shows the limit once it is left): the held value is the one that worked
                value = self.limits.cache.clamp(key, float(self.limit_value(what)))[0]
                self._limit_good[what] = (key, value)
            except Exception:
                pass
        self._limit_edits.clear()  # (every value edited is built now)
        self._limit_stuck = None
        try:
            self._limit_ok = self.limit_snapshot()
        except Exception:
            self._limit_ok = {}

    def _limit_from(self, what, key, value):
        """(good, known): the value whose preview worked last with these inputs when it is
        on the same side of zero (a search across zero would stop at 0, which many tools
        refuse), else limit_start()'s value (to be built first)."""
        found = self._limit_good.get(what)
        if found is not None and found[0] == key:
            good = found[1]
            if good * value > 0 and abs(good - value) > 1e-12:
                return good, True
        return self.limit_start(what, value), False

    def _limit_ok_value(self, what):
        """The value `what` had in the last preview that worked (limit_start()'s value while
        none worked yet)."""
        value = self._limit_ok.get(what)
        if value is not None:
            return value
        try:
            return self.limit_start(what, float(self.limit_value(what)))
        except Exception:
            return self.limit_start(what, 1.0)

    def limit_search(self, what, value, others=None):
        """The limit on the side of `value` for the inputs now (cached; searched once).
        `others`: other values put back for it ({value name: value}: next_limit's others_back);
        `value` is built with them first, and None is the answer when it fits with them (the
        refusal is about one of the others: nothing to hold here; remembered)."""
        values = dict(others or {})
        key = self._limit_key_with(what, values)
        good, known = self._limit_from(what, key, value)
        if good is None or abs(good - value) <= 1e-12:
            return None
        works = self._limit_works_with(what, values)
        if values and _safe(works)(value):
            self._limit_fit_back.add((key, round(float(value), 9)))
            return None
        good, known, fails = self._limit_bracket(what, key, value, good, known)
        return run_steps(
            self.limits.find_steps(
                key,
                works,
                value,
                good,
                good_known=known,
                unit=self.limit_unit(what),
                keep=self.limit_keep(),
                fails=fails,
            )
        )

    def _limit_candidates(self):
        """[(value name, source)]: the values edited since the last preview that worked that
        count now, in the order first edited (a formula's value is never held)."""
        found = []
        for what, source in self._limit_edits.items():
            if source == "formula":
                continue
            try:
                if not self.limit_in_use(what):
                    continue
            except Exception:
                continue
            found.append((what, source))
        return found

    def _limit_look(self, item, back, soon=None):
        """next_limit()'s look at one value edited: "hold" (its limit is known and it is past
        it), "search" (its limit is looked for in the background), "none" (no value of it fits,
        or it is within what fits: the refusal is about another value), "skip". `back`: with
        the other values edited put back at the last preview that worked. `soon`: (done,
        paused) to look for an unknown limit in the background, else it is looked for at
        once."""
        what, source = item
        values = {}
        if back:
            others = [name for name, _source in self._limit_candidates() if name != what]
            if not others:
                return "skip", None
            values = {name: self._limit_ok_value(name) for name in others}
        value = float(self.limit_value(what))
        key = self._limit_key_with(what, values)
        good, known = self._limit_from(what, key, value)
        if good is None or abs(good - value) <= 1e-12:
            return "skip", None
        side = side_of(value, good)
        sign = 1.0 if side == "hi" else -1.0
        found = self.limits.cache.get(key, slot_of(side, value))
        if found is not None:
            limit, wall = found[0], found[2]
            if limit is None:
                return "none", None  # no value of it fits with the others as they are
            if (value - wall) * sign > 1e-12:
                return "hold", (key, value, limit)
            if (value - limit) * sign <= 1e-12:
                return "none", None  # within what fits: the refusal is about another value
            # between a limit a search cut short found and its wall: that gap is looked at
        if back and (key, round(value, 9)) in self._limit_fit_back:
            return "none", None  # it fits with the others put back (built before)
        if soon is not None:
            self._limit_search_soon(what, source, key, value, good, known, values, soon)
            return "search", None
        limit = self.limit_search(what, value, values)
        if limit is None or (value - limit) * sign <= 1e-12:
            return "none", None
        return "hold", (key, value, limit)

    def _limit_choose(self, soon=None):
        """next_limit() over the values edited: (what, source, answer, detail), or None when
        none can be held (the refusal stays)."""
        candidates = self._limit_candidates()
        if not candidates:
            return None
        found = next_limit(candidates, lambda item, back: self._limit_look(item, back, soon))
        if found is None:
            self._limit_stuck_now()
            return None
        (what, source), _back, answer, detail = found
        return what, source, answer, detail

    def limit_refused(self, reason):
        """A value just dragged or typed was refused as too big: find the limit (once for
        these inputs) of each value edited since the last preview that worked, in the order
        they were edited (next_limit), and hold the first one that can be held. True when the
        dialog should preview again (its preview says whether another must be held too)."""
        if self._limit_busy or not is_limit_error(reason):
            return False
        self._limit_busy = True
        try:
            found = self._limit_choose()
            if found is None:
                return False
            what, source, _answer, detail = found
            self._limit_hold(what, source, *detail)
            return True
        except Exception as exc:
            _warn("value limit: %s" % exc)
            return False
        finally:
            self._limit_busy = False

    def limit_refused_soon(self, reason, done, paused=None):
        """limit_refused() without making the dialog wait for the search: "again" when a limit
        was known (that value is held at it now: preview again), "later" when the search
        started in the Background (done(limit) is called when it ends; the value is held at
        the limit then if it is still past it), None when the refusal is no limit or no value
        edited can be held (the error stays). `paused()`: True while the search must not
        build (Background)."""
        if self._limit_busy or not is_limit_error(reason):
            return None
        try:
            found = self._limit_choose((done, paused))
            if found is None:
                return None
            what, source, answer, detail = found
            if answer == "search":
                return "later"
            self._limit_hold(what, source, *detail)
            return "again"
        except Exception as exc:
            _warn("value limit: %s" % exc)
            return None

    def _limit_search_soon(self, what, source, key, value, good, known, values, soon):
        """Look for the limit of `what` (refused at `value`) in the Background, with the other
        values `values` put back ({}: as they are now; then `value` is built with them first:
        limit_search)."""
        done, paused = soon
        self.limit_cancel()
        here = self._limit_works_with(what, values)
        outside = self.limit_with(values, lambda: self.limit_outside(what))
        pieces = self.limit_with(values, lambda: self.limit_pieces(what))
        answers = {}
        unit, keep = self.limit_unit(what), self.limit_keep()
        good, known, fails = self._limit_bracket(what, key, value, good, known)
        progress = {}
        limiter, fit_back = self.limits, self._limit_fit_back
        check_first = bool(values)
        values = dict(values)

        def works(tried):
            return answers[tried] if tried in answers else here(tried)

        def steps(clock):
            if check_first:
                yield value
                if _safe(works)(value):
                    fit_back.add((key, round(float(value), 9)))
                    return None
            limit = yield from limiter.find_steps(
                key,
                works,
                value,
                good,
                good_known=known,
                unit=unit,
                keep=keep,
                clock=clock,
                progress=progress,
                fails=fails,
            )
            return limit

        def inputs():
            # (the values put back stay put back: what else changed meanwhile)
            return self._limit_key_with(what, values)

        def ended(limit):
            self._limit_job = None
            self._limit_partial.pop(what, None)
            self._limit_ended(what, key, value, source, limit, key, inputs)
            done(limit)

        job = Background(steps, ended, key, paused, outside, self.limit_slow, pieces)
        job.answers = answers
        job.what, job.value, job.progress = what, value, progress
        job.sign = 1.0 if value > good else -1.0
        self._limit_job = job
        job.start()

    def _limit_hold(self, what, source, key, value, limit):
        """`value` of `what` (refused) held at `limit`: the value, its box, the note (with the
        notes of the values held since the last edit, compose_note)."""
        self._limit_edits.pop(what, None)  # (the others edited with it are still to come)
        held = list(self._limit_held_lines)
        try:
            if held and self._limit_held_key_of(held) != self._limit_held_key:
                self._limit_held_lines.clear()  # held for other inputs (picks, Flip changed)
        except Exception:
            self._limit_held_lines.clear()
        unit = self.limit_unit(what)
        self._limit_held_lines[what] = self.limits.text(key, value, limit, source == "typed", unit)
        self._limit_stuck = None
        self.limit_set(what, limit)
        try:
            self._limit_held_key = self._limit_key_now()
        except Exception:
            self._limit_held_key = None
        self.limits.say(self._limit_held_note(), self._limit_held_key)

    def _limit_held_note(self):
        """The note of the values held since the last edit: one value, the one edited last, as
        it always read ("50 mm does not fit: limited to 9.99 mm"), else each named ("Inside
        Thickness: 50 mm does not fit: limited to 9.99 mm"), one line each."""
        last = self._limit_edit[0] if self._limit_edit is not None else None
        items = []
        for what, text in self._limit_held_lines.items():
            try:
                name = self.limit_name(what)
            except Exception:
                name = what
            items.append((name, text, what == last))
        return compose_note(items)

    # -- the search in the background, for any dialog (taskui.Panel subclasses) -------------
    # Luca's request (2026-10-23): a limit search never freezes a dragged handle, in every
    # dialog with value limits, the way Draft does it (2026-10-22). The dialog calls
    # limit_refuse() where it called limit_refused(), limit_waits() at the start of its
    # preview, and limit_accept() at the start of OK.

    def limit_searching_text(self, what=None):
        """What the dialog says while the search runs."""
        if what is None:
            job = getattr(self, "_limit_job", None)
            what = getattr(job, "what", None) if job is not None and not job.done else None
        if what is None and self._limit_edit is not None:
            what = self._limit_edit[0]
        unit = self.limit_unit(what) if what is not None else "mm"
        if unit == "deg":
            return SEARCHING_ANGLE
        return SEARCHING_VALUE

    def limit_refuse(self, reason):
        """limit_refused() that never freezes the dialog: "again" when a value is held at its
        limit now (preview again), "later" when the limit is looked for one trial build per
        turn of the event loop (the preview waits: limit_waits(); it runs again when the
        search ends), None when the refusal stays. While OK runs (limit_accept) the search
        runs to its end at once, with a wait cursor."""
        if self.LIMIT_STEPS_DOWN and self.limit_step_down(reason):
            return "again"
        if getattr(self, "_limit_accepting", False):
            with _WaitCursor():
                return "again" if self.limit_refused(reason) else None
        held = self.limit_refused_soon(reason, self._limit_found_soon, self._limit_paused)
        if held == "later":
            self._limit_show_searching()
        return held

    def limit_waits(self):
        """At the start of the dialog's preview: True while a search runs (the preview waits;
        the search's end previews again). Else the preview asked for by a search's end is
        this one (value_limits.working() stops counting it)."""
        self._limit_hint_cancel()
        if self.limit_searching() and not getattr(self, "_closed", False):
            return True
        busy(self, False)
        return False

    def limit_accept(self):
        """At the start of OK: a search still running ends now (wait cursor), and until
        limit_accepted() a refused value is searched at once (limit_refuse). True when a
        search ended here (the dialog previews the held value before deciding)."""
        self._limit_accepting = True
        if not self.limit_searching():
            return False
        with _WaitCursor():
            self.limit_finish()
        try:
            self._timer.stop()  # the preview the search's end asked for: OK runs it
        except Exception:
            pass
        return True  # the value may have been held at the limit: OK previews it first

    def limit_accepted(self):
        self._limit_accepting = False
        # a number held at its limit while it was being typed: the box shows the value OK used
        # (or the one the dialog stays open with), not the number typed
        shower = getattr(self, "limit_shower", None)
        if shower is not None:
            shower.show_now()

    def limit_step_down(self, reason):
        """The dialog's own build refused the value held at the limit the search found for
        these inputs (the search builds a model of it): the value is held a step below that
        limit instead (Limiter.lower), with the note, and True is returned (build again). False
        when the refusal is about another value, is no limit, or every step tried failed. The
        values held since the last edit are looked at first (the one held last first), then
        the one edited last."""
        if not is_limit_error(reason):
            return False
        order = list(reversed(list(self._limit_held_lines)))
        if self._limit_edit is not None and self._limit_edit[0] not in order:
            order.append(self._limit_edit[0])
        for what in order:
            source = self._limit_sources.get(what, "typed")
            if source == "formula":
                continue
            try:
                key = self.limit_key(what)
                unit = self.limit_unit(what)
                # (a number still being typed stands for the value it is held at)
                value = float(self.limits.cache.clamp(key, float(self.limit_value(what)))[0])
                on = self.limits.cache.on_limit(key, value)
                if on is None:
                    continue
                lower = self.limits.lower(key, on[0], self.limit_start(what, on[0]), unit)
                if lower is None:
                    continue
                typed = self._limit_numbers_typed.get(what) if source == "typed" else None
                shown = (
                    typed if typed is not None and (typed - lower) * (on[0] - lower) > 0 else value
                )
                self._limit_hold(
                    what, "typed" if typed is not None else "dragged", key, shown, lower
                )
                return True
            except Exception as exc:
                _warn("value limit: %s" % exc)
                return False
        return False

    def _limit_paused(self):
        """True while a handle is being dragged (the mouse moved with a button held within
        the rest time): the search builds nothing then (a trial build would freeze the handle
        for its whole length)."""
        try:
            if getattr(self, "_closed", False) or not self._limit_button_held():
                return False
            return time.perf_counter() - self.last_moved() < self.PAUSE_MS / 1000.0
        except Exception:
            return False

    def _limit_button_held(self):
        from . import taskui

        return taskui.button_held()

    def _limit_show_searching(self):
        """The search started: the dialog says so (the error of the refused value is not
        shown: the value is about to be held at the limit)."""
        self.limit_said(self.limit_searching_text())

    def limit_said(self, note):
        try:
            self.limits.note = note
            if hasattr(self, "error"):
                self.error = None
            self.show_status()
        except Exception:
            pass

    def _limit_found_soon(self, limit):
        """The search ended (the value is held at the limit if still past it): preview now,
        or once the mouse rests when a handle is being dragged."""
        try:
            if getattr(self, "_closed", False):
                return
            if self.limits.note in (SEARCHING_VALUE, SEARCHING_ANGLE):
                self.limits.note = ""
            busy(self)  # until the preview it asks for has run (limit_waits)
            quiet = time.perf_counter() - self.last_moved()
            if quiet < self._rest_needed():
                self.schedule(settle=True)
            else:
                self._timer.stop()
                self._timer.setInterval(0)
                self._timer.start()
        except Exception:
            busy(self, False)

    def _limit_ended(self, what, key, value, source, limit, start=None, inputs=None):
        """A Background search ended: the value is held at the limit if it is still past it
        and the inputs are the same (`inputs()` still `start`: the values put back for it stay
        put back). Otherwise the preview's refusal looks again (the values edited)."""
        try:
            if limit is None:
                return
            same = inputs() == start if inputs is not None else key == self.limit_key(what)
            if not same:
                return
            now = float(self.limit_value(what))
            sign = 1.0 if value > limit else -1.0
            if (now - limit) * sign <= 1e-12 or now * value <= 0:
                return  # moved back below the limit (or to the other side of zero) meanwhile
            source = self._limit_edits.get(what, source)  # typed meanwhile: the note says so
            self._limit_hold(what, source, key, now, limit)
        except Exception as exc:
            _warn("value limit: %s" % exc)

    def limit_searching(self):
        """True while a Background search runs."""
        job = getattr(self, "_limit_job", None)
        return job is not None and not job.done

    def limit_finish(self):
        """Finish a Background search now (OK pressed meanwhile)."""
        job = getattr(self, "_limit_job", None)
        if job is not None and not job.done:
            job.finish()

    def limit_cancel(self):
        self._limit_hint_cancel()
        job = getattr(self, "_limit_job", None)
        self._limit_job = None
        if job is not None:
            job.cancel()

    def limit_hint(self, error):
        """`error` with the limit added, for a value that is not held at it (a formula, or a
        value that stopped fitting because the picks changed)."""
        if self._limit_busy or self._limit_edit is None or not is_limit_error(error):
            return error
        if self.limit_searching():
            return error  # never a second search at once beside the one in the background
        what = self._limit_edit[0]
        self._limit_busy = True
        try:
            value = float(self.limit_value(what))
            limit = self.limit_search(what, value)
            if limit is None:
                return error
            side = "hi" if value > limit else "lo"
            return tjoin("\n", [error, hint(limit, side, self.limit_unit(what))])
        except Exception:
            return error
        finally:
            self._limit_busy = False

    def limit_hint_soon(self, error, say):
        """say(limit_hint(error)), at once or, where one build takes long (limit_slow), when a search in the Background
        has ended. The next preview cuts it off (limit_waits)."""
        self._limit_hint_cancel()
        outside = None
        if self.limit_slow and not self._limit_busy and self._limit_edit is not None and is_limit_error(error):
            what = self._limit_edit[0]
            outside = self.limit_outside(what)
        if outside is None or self.limit_searching():
            say(self.limit_hint(error))
            return
        key, value = self.limit_key(what), float(self.limit_value(what))
        good, known = self._limit_from(what, key, value)
        if good is None or abs(good - value) <= 1e-12:
            return
        good, known, fails = self._limit_bracket(what, key, value, good, known)
        here, answers = self.limit_works(what), {}
        unit, keep = self.limit_unit(what), self.limit_keep()

        def works(tried):
            return answers[tried] if tried in answers else here(tried)

        def steps(clock):
            return self.limits.find_steps(
                key, works, value, good, good_known=known, unit=unit, keep=keep, clock=clock, fails=fails
            )

        def ended(limit):
            self._limit_hint_job = None
            if limit is not None and key == self.limit_key(what):
                say(tjoin("\n", [error, hint(limit, "hi" if value > limit else "lo", unit)]))

        job = self._limit_hint_job = Background(steps, ended, key, self._limit_paused, outside, True)
        job.answers = answers
        job.start()

    def _limit_hint_cancel(self):
        job, self._limit_hint_job = self._limit_hint_job, None
        if job is not None:
            job.cancel()

    # -- OK greyed while a refusal no value can cure stays --------------------------------------
    # (The Fillet / Chamfer dialog's race, 2026-12-16: OK did nothing; fillet_ui greys it with
    # the reason. Here: only for a refusal of values edited, each a plain number, none of which
    # can be held at a limit: any change gives OK back at once.)

    def _limit_inputs_now(self):
        """Every input of the dialog now (a value's own included), or None (nothing edited)."""
        if self._limit_edit is not None:
            what = self._limit_edit[0]
        else:  # (a value with no limit edited last: one edited before it)
            what = next(iter(self._limit_edits), None)
            if what is None:
                return None
        return (what, self.limit_key(what), round(float(self.limit_value(what)), 9))

    def _limit_stuck_now(self):
        """next_limit found no value edited it could hold: the refusal of these inputs stays
        (until something changes, OK greyed: limit_ok_state)."""
        try:
            formula = any(s == "formula" for s in self._limit_edits.values())
            self._limit_stuck = None if formula else self._limit_inputs_now()
        except Exception:
            self._limit_stuck = None

    def limit_ok_state(self, shown=None):
        """Where the dialog shows its message: OK greyed, with the reason as its tooltip, while
        the refusal shown is the one of these inputs that no value edited could be held for
        (each a plain number: a formula is never rewritten, OK keeps explaining it), and
        nothing is still to come (no search, no preview waiting, no text typed that OK would
        take). Otherwise OK is given back. `shown`: the message (default: self.message)."""
        try:
            if shown is None:
                shown = self.message.text()
            text = (shown or "").strip()
            stuck = (
                self._limit_stuck is not None
                and not getattr(self, "_closed", False)
                and text.startswith("⚠")
                and is_limit_error(text)
                and not getattr(self, "formula_error", "")
                and not self.limit_searching()
                and not self._limit_preview_due()
                and not self._limit_unsettled_text()
                and self._limit_stuck == self._limit_inputs_now()
            )
            self.limit_ok_allow(not stuck, text)
        except Exception as exc:
            _warn("OK button: %s" % exc)

    def _limit_preview_due(self):
        timer = getattr(self, "_timer", None)
        try:
            return bool(timer is not None and timer.isActive()) or bool(
                getattr(self, "_pending", False)
            )
        except RuntimeError:
            return False

    def _limit_fields(self):
        """The dialog's number boxes (taskui.DistanceField): the ones it names."""
        found = []
        for value in list(vars(self).values()):
            if hasattr(value, "widget") and hasattr(value, "_typed") and hasattr(value, "value"):
                found.append(value)
            elif isinstance(value, dict):
                found.extend(
                    v
                    for v in value.values()
                    if hasattr(v, "widget") and hasattr(v, "_typed") and hasattr(v, "value")
                )
        return found

    def _limit_unsettled_text(self):
        """True while a box holds typed text OK would still take (a formula or a parameter not
        taken yet; a box next to an arrow being typed in)."""
        for field in self._limit_fields():
            typed = getattr(field, "_typed", None)
            if typed is None:
                continue
            try:
                if field._bare() is None and typed.strip():
                    return True  # not a plain number: taken when the box is left (or OK)
                if (
                    field._bare() is not None
                    and abs(field._bare() - float(field.widget.property("rawValue"))) > 1e-9
                ):
                    return True
            except Exception:
                return True
        boxes = getattr(getattr(self, "value_boxes", None), "boxes", {}) or {}
        return any(getattr(box, "edited", False) for box in list(boxes.values()))

    def value_box_edited(self):
        """Typing began in a value box next to an arrow (taskui.ValueBoxes): OK takes it."""
        self.limit_ok_allow(True)

    def limit_ok_allow(self, on=True, reason=""):
        """OK clickable (on), or greyed with `reason` as its tooltip. Giving it back is cheap
        (taskui.Panel.schedule asks on every change): only a greyed OK is looked at."""
        try:
            greyed = getattr(self, "_limit_ok_greyed", None)
            if on:
                if greyed is None:
                    return
                self._limit_ok_greyed = None
                if not greyed.isEnabled():
                    greyed.setEnabled(True)
                    greyed.setToolTip(self._limit_ok_tip or "")
                    greyed.setStyleSheet(self._limit_ok_style or "")
                self._limit_ok_tip = self._limit_ok_style = None
                return
            from . import taskui

            button = greyed
            if button is None:
                if taskui.current() is not self:
                    return
                button = taskui.dialog_button("accept", enabled_only=False)
                if button is None:
                    return
                self._limit_ok_tip, self._limit_ok_style = button.toolTip(), button.styleSheet()
                # (Dark and Light grey only the icon of a greyed push button: its words too)
                button.setStyleSheet(
                    (self._limit_ok_style or "")
                    + " QPushButton:disabled { color: %s; }" % _disabled_color()
                )
                self._limit_watch_typing()
            button.setEnabled(False)
            if button.toolTip() != reason:
                button.setToolTip(reason)
            self._limit_ok_greyed = button
        except RuntimeError:
            self._limit_ok_greyed = None  # (the dialog's buttons went with it)
        except Exception as exc:
            _warn("OK button: %s" % exc)

    def _limit_watch_typing(self):
        """While OK is greyed: typing in any of the dialog's boxes gives it back at once (OK
        takes what is typed). Each box is told once (_limit_typing_began does nothing while OK
        is not greyed)."""
        try:
            from .compat import QtWidgets

            form = getattr(self, "form", None)
            if form is None:
                return
            for edit in form.findChildren(QtWidgets.QLineEdit):
                if any(seen is edit for seen in self._limit_ok_watched):
                    continue
                edit.textEdited.connect(self._limit_typing_began)
                self._limit_ok_watched.append(edit)
        except Exception as exc:
            _warn("OK button: %s" % exc)

    def _limit_typing_began(self, *_):
        try:
            self.limit_ok_allow(True)
        except Exception:
            pass  # (never out of a Qt signal)


def _disabled_color():
    """The look's colour of greyed words (theme.py)."""
    try:
        from . import theme

        return theme.palette().get("disabled", "#7d8593")
    except Exception:
        return "#7d8593"


def _warn(text):
    """A warning in the Report view ("[Fission 180] ..."); nothing without FreeCAD."""
    try:
        from . import warn

        warn(text)
    except Exception:
        pass
