# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which size is strong enough: a study solved for every configuration of the design, the rules
(no FreeCAD, no Qt). The document side is simulation_configurations.py, the window
simulation_configurations_ui.py. Spec: docs/fission180/dev/briefs/track-together.md, part 1.

A row (what the study keeps of one configuration):
    {"id": the configuration's id in the table, "state": "done" | "failed", "why": the reason of a
     failed one, "doubt": why its numbers are not to be trusted ("" when they are), "note": a remark,
     "lattice": True when it has a lattice, whose own walls no study judges,
     "mass": kg or None, "numbers": {key of COLUMNS: number or None}, "case": the load case the
     lowest safety factor is of ("" with one), "signature": the study's fingerprint as it was
     solved, "values": {column id of the table: what it was}, "solved", "seconds", "nodes"}
What is shown of it gets "name" (the configuration's now) and "fresh" (True: still so; False:
out of date; None: not known yet) from the document side."""

import csv
import io

from . import simulation_molding_core as molding
from .saved_words import known_words
from .simulation_core import fmt
from .i18n import shown as as_shown, tfmt, tjoin, tr, trn

SLOW_FILL = tr("a slow fill: the pressure is at least this")  # (molding.is_slow)

# key: (title, family of simulation_setup_core.QUANTITIES or None, which end is the bad one)
COLUMNS = {
    "safety": (tr("Safety Factor"), None, "low"),
    "stress": (tr("Largest Stress"), "pressure", "high"),
    "movement": (tr("Largest Movement"), "length", "high"),
    "hz": (tr("Lowest Frequency"), "frequency", "low"),
    "factor": (tr("Load Factor"), None, "low"),
    "hot": (tr("Hottest"), "temperature", "high"),
    "cold": (tr("Coldest"), "temperature", "low"),
    "push": (tr("Injection Pressure"), "pressure", "high"),
    "clamp": (tr("Clamp Force to Fill"), "force", "high"),
    "filled": (tr("Filled (%)"), None, "low"),
}
KEYS = {
    "static_stress": ("safety", "stress", "movement"),
    "thermal_stress": ("safety", "stress", "movement", "hot"),
    "modal": ("hz",),
    "buckling": ("factor",),
    "thermal": ("hot", "cold"),
    "injection_molding": ("push", "clamp", "filled"),
}
# what a person asks of a type: (key, words of the field, words of the answer, default, how a
# row that does not reach it is called)
_STRONG = ("safety", tr("Safety factor at least"), tr("a safety factor of %s"), 3.0, tr("too weak"))
WISHES = {
    "static_stress": _STRONG,
    "thermal_stress": _STRONG,
    "modal": ("hz", tr("Frequency at least"), "%s", None, tr("too low")),
    "buckling": ("factor", tr("Load factor at least"), tr("a load factor of %s"), 3.0, tr("too weak")),
    "thermal": ("hot", tr("Not hotter than"), "%s", None, tr("too hot")),
    "injection_molding": ("push", tr("Injection pressure at most"), "%s", 90.0, tr("too hard to fill")),
}
TOO = {  # the last of WISHES as a sentence begins
    "static_stress": tr("Too weak"),
    "modal": tr("Too low"),
    "thermal": tr("Too hot"),
    "injection_molding": tr("Too hard to fill"),
}
AT_MOST = ("thermal", "injection_molding")  # (asked is a number to stay below)
GOOD = {"modal": tr("high enough"), "thermal": tr("cool enough"), "injection_molding": tr("easy enough to fill")}  # (the others: strong enough)
WORST = {"modal": tr("the lowest"), "thermal": tr("the hottest"), "injection_molding": tr("the hardest to fill")}  # (the others: the weakest)


def keys(kind):
    return KEYS.get(kind, KEYS["static_stress"])


def wish(kind):
    return WISHES.get(kind, WISHES["static_stress"])


def default_target(kind):
    return wish(kind)[3]


def checked_target(kind, value):
    """The number asked for, or None (nothing is asked); raises ValueError with a sentence."""
    if value is None:
        return None
    value = float(value)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(tr("That is not a number."))
    if kind == "thermal":
        return value  # (a temperature: below 0 is fine)
    if value <= 0:
        raise ValueError(tr("{wish}: type a number above 0.", wish=wish(kind)[1]))
    return value


# -- a solve's numbers -------------------------------------------------------------------------
def _most(summaries, key, end):
    """(the worst value of a result over the load cases, which case)."""
    found = None
    for case, done in summaries:
        value = ((done.get("stats") or {}).get(key) or {}).get(end)
        if value is None or value != value:
            continue
        if found is None or (value < found[0] if end == "min" else value > found[0]):
            found = (float(value), case)
    return found or (None, "")


def numbers(kind, summaries):
    """({key: number}, the load case that is the worst one, a remark) of a solve.
    summaries: [(load case's name, its result summary)], one with "" when there are no cases."""
    out, case, note = {}, "", ""
    for key in keys(kind):
        if key == "safety":
            out[key], case = _most(summaries, "safety", "min")
        elif key == "stress":
            out[key], where = _most(summaries, "von_mises", "max")
            case = case or where
        elif key == "movement":
            out[key] = _most(summaries, "displacement", "max")[0]
        elif key in ("hot", "cold"):
            out[key] = _most(summaries, "temperature", "max" if key == "hot" else "min")[0]
        elif key in ("push", "clamp", "filled"):
            fill = summaries[0][1].get("molding") or {}
            name, times = {"push": ("pressure", 1.0), "clamp": ("clamp", 1.0), "filled": ("filled", 100.0)}[key]
            out[key] = float(fill[name]) * times if fill.get(name) is not None else None
            if fill.get("verdict") == "short":
                note = tr("does not fill")
                if key == "clamp":
                    out[key] = None  # (what the melt that got in presses says nothing of the mold)
            elif molding.is_slow(fill):
                note = SLOW_FILL
                out["push_most"] = molding.most_pressure(fill)
        elif key == "factor":
            rows = summaries[0][1].get("modes") or []
            out[key] = float(rows[0]["factor"]) if rows else None
        elif key == "hz":
            real = [r for r in summaries[0][1].get("modes") or [] if not r.get("rigid")]
            out[key] = None
            if not real:
                note = tr("no vibration found")
            elif real[0].get("buckled"):
                out[key], note = 0.0, tr("buckles under its loads")
            else:
                out[key] = float(real[0]["hz"])
    return out, case, note


# -- comparing the rows ------------------------------------------------------------------------
def counts(row):
    """Whether a row's numbers can be compared: solved, and still true."""
    return row.get("state") == "done" and row.get("fresh") is not False


def _value(row, key):
    return (row.get("numbers") or {}).get(key)


def judged_by(kind, rows):
    """The column the worst row is found by: the type's own, or the stress where no row has a
    safety factor (the material has no strength)."""
    key = wish(kind)[0]
    if key == "safety" and not any(_value(r, key) is not None for r in rows if counts(r)):
        return "stress"
    return key


def worst(kind, rows):
    """{key: [ids of the rows with the worst number]} of each column where they differ, and
    under None those of the row that is the worst of all ([] with fewer than two to compare)."""
    out = {None: []}
    known = [r for r in rows if counts(r)]
    for key in keys(kind):
        found = [(r["id"], _value(r, key)) for r in known if _value(r, key) is not None]
        values = [v for _id, v in found]
        if len(found) < 2 or _same(min(values), max(values)):
            continue
        bad = min(values) if COLUMNS[key][2] == "low" else max(values)
        out[key] = [i for i, v in found if _same(v, bad)]
    out[None] = list(out.get(judged_by(kind, rows), []))
    return out


def _same(a, b):
    return abs(a - b) <= 1e-9 * max(abs(a), abs(b), 1e-12)


def reaches(kind, row, target):
    """True / False: the row has what is asked; None: nothing is asked, or it cannot be told."""
    value = _value(row, wish(kind)[0])
    if target is None or value is None or not counts(row) or row.get("doubt") or row.get("lattice"):
        return None
    if (_value(row, "filled") or 100.0) < 99.5:
        return False  # (the pressure stopped at what the machine gives)
    if row.get("note") == SLOW_FILL:
        value = max(value, _value(row, "push_most") or value)  # (as much as it can really be)
    return value <= target if kind in AT_MOST else value >= target


def _names(rows):
    return tjoin(", ", [r["name"] for r in rows])


def _has_worst(by, name, number):
    what = {"name": name, "number": number}
    if by == "hz":
        return tr("The lowest frequency has {name}: {number}.", **what)
    if by == "hot":
        return tr("The highest temperature has {name}: {number}.", **what)
    if by == "stress":
        return tr("The largest stress has {name}: {number}.", **what)
    if by == "push":
        return tr("The highest injection pressure has {name}: {number}.", **what)
    if by == "safety":
        return tr("The lowest safety factor has {name}: {number}.", **what)
    return tr("The lowest load factor has {name}: {number}.", **what)


def answer(kind, rows, target, shown):
    """[sentence]: which configurations are good enough and the lightest of them. shown(key,
    value): a number of COLUMNS (or "mass") with its unit, as the design shows it."""
    key, _field, words, _default, bad = wish(kind)
    known = [r for r in rows if counts(r)]
    out = []
    if not known:
        if any(r.get("state") == "done" for r in rows):
            return [tr("Every result is out of date: the design or the study changed. Solve again.")]
        failed = [r for r in rows if r.get("state") == "failed"]
        return [tr("None could be solved.")] if failed else []
    if judged_by(kind, rows) != key:
        out.append(
            tr("No safety factor: the study material has no strength to compare the stress with "
            "(Study Materials).")
        )
    elif target is not None:
        good = [r for r in known if reaches(kind, r, target)]
        weak = [r for r in known if reaches(kind, r, target) is False]
        asked = words % shown(key, target)
        if good:
            what = {"names": _names(good), "asked": asked}
            weighed = [r for r in good if r.get("mass") is not None]
            if len(weighed) == len(good) > 1:
                light = min(weighed, key=lambda r: r["mass"])
                what.update(lightest=light["name"], mass=shown("mass", light["mass"]))
                text = (
                    trn("{names} stays below {asked}; the lightest of them is {lightest} ({mass}).",
                        "{names} stay below {asked}; the lightest of them is {lightest} ({mass}).", len(good), **what)
                    if kind in AT_MOST
                    else trn("{names} reaches {asked}; the lightest of them is {lightest} ({mass}).",
                             "{names} reach {asked}; the lightest of them is {lightest} ({mass}).", len(good), **what)
                )
            elif kind in AT_MOST:
                text = trn("{names} stays below {asked}.", "{names} stay below {asked}.", len(good), **what)
            else:
                text = trn("{names} reaches {asked}.", "{names} reach {asked}.", len(good), **what)
            out.append(text)
        elif weak:
            best = (max if COLUMNS[key][2] == "low" else min)(weak, key=lambda r: _value(r, key))
            what = {"asked": asked, "nearest": best["name"], "number": shown(key, _value(best, key))}
            if len(weak) == 1:
                text = (
                    tr("{nearest} does not stay below {asked}: it has {number}.", **what)
                    if kind in AT_MOST
                    else tr("{nearest} does not reach {asked}: it has {number}.", **what)
                )
            elif len(weak) == len(rows):
                text = (
                    tr("None stays below {asked}: the nearest is {nearest} with {number}.", **what)
                    if kind in AT_MOST
                    else tr("None reaches {asked}: the nearest is {nearest} with {number}.", **what)
                )
            else:
                what["names"] = _names(weak)
                text = (
                    tr("None of {names} stays below {asked}: the nearest is {nearest} with {number}.", **what)
                    if kind in AT_MOST
                    else tr("None of {names} reaches {asked}: the nearest is {nearest} with {number}.", **what)
                )
            out.append(text)
        if weak and good:
            out.append(
                tfmt("{what}: {names}.", what=TOO[kind if kind in TOO else "static_stress"], names=", ".join(
                    "%s (%s)" % (r["name"], shown(key, _value(r, key))) for r in weak))
            )
    first = worst(kind, rows)[None]
    if first and (target is None or judged_by(kind, rows) != key):
        by = judged_by(kind, rows)
        row = next(r for r in known if r["id"] == first[0])
        out.append(
            _has_worst(by, row["name"], shown(by, _value(row, by)))
        )
    yields = [r for r in known if key == "safety" and (_value(r, key) or 1.0) < 1.0]
    if yields:
        out.append(tr("Below 1 the part bends for good: {names}.", names=_names(yields)))
    folds = [r for r in known if key == "factor" and (_value(r, key) or 1.0) < 1.0]
    if folds:
        out.append(tr("Below 1 the part buckles under these loads: {names}.", names=_names(folds)))
    doubted = [r for r in known if r.get("doubt")]
    if doubted:
        out.append(tr("Not to be trusted yet: {names}.", names=_names(doubted)))
    inside = [r for r in known if r.get("lattice")]
    if inside:
        out.append(
            trn("{names}: how far it moves is known, but not the stress in the lattice's own walls or struts. So nobody "
            "says it is strong enough; the stress and the safety factor are its solid parts'.", "{names}: how far they move is known, but not the stress in the lattice's own walls or struts. So nobody "
            "says it is strong enough; the stress and the safety factor are its solid parts'.", len(inside), names=_names(inside))
        )
    failed = [r for r in rows if r.get("state") == "failed" and r.get("fresh") is not False]
    if failed:
        out.append(tr("Not solved: {names}.", names=_names(failed)))
    old = [r for r in rows if r.get("state") and r.get("fresh") is False]
    if old:
        out.append(tr("Out of date: {names}.", names=_names(old)))
    if kind == molding.KIND and known:
        out.append(tr("These are estimates: a pressure can easily be off by 30 %."))
    return out


# -- showing them ------------------------------------------------------------------------------
def headers(kind, units):
    """["Configuration", "Mass (kg)", ...] of the table; units: {family: unit} of the design."""
    out = [tr("Configuration"), _titled(tr("Mass"), units.get("mass", "kg"))]
    for key in keys(kind):
        title, family, _bad = COLUMNS[key]
        out.append(_titled(title, "Hz" if family == "frequency" else units.get(family, "") if family else ""))
    return out


def _titled(title, unit):
    return tfmt("{title} ({unit})", title=title, unit=unit) if unit else title


def verdict(kind, row, target, first=()):
    """"strong enough", "too weak, the weakest"...: what a row is worth ("" : nothing to say).
    first: the ids of the worst rows (worst()[None])."""
    good = reaches(kind, row, target)
    words = [] if good is None else [GOOD.get(kind, tr("strong enough")) if good else wish(kind)[4]]
    if row["id"] in first and counts(row):
        words.append(WORST.get(kind, tr("the weakest")))
    return tjoin(", ", words)


def status(row, said=""):
    """What the last column says of a row; said: its verdict()."""
    state = row.get("state")
    if not state:
        return tr("Not solved")
    if row.get("fresh") is False:
        return tr("Out of date")
    if state == "failed":
        return tr("Could not be solved: {why}", why=known_words(row.get("why", "")))
    if row.get("doubt"):
        return tr("Not to be trusted: {why}", why=known_words(row["doubt"]))
    inside = tr("the lattice itself is not judged") if row.get("lattice") else ""
    words = [w for w in (said, inside, known_words(row.get("note")), row.get("case") and tr("worst in {load_case}", load_case=row["case"])) if w]
    return tr("Solved: {more}", more=tjoin("; ", words)) if words else tr("Solved")


def cells(kind, row, number):
    """The texts of a row under headers(): number(key, value) gives a number without its unit."""
    done = row.get("state") == "done"
    out = [row["name"], number("mass", row["mass"]) if done and row.get("mass") is not None else ""]
    for key in keys(kind):
        value = _value(row, key) if done else None
        out.append("" if value is None else number(key, value))
    return out


def csv_text(kind, rows, units, number, columns=(), target=None):
    """The table as a CSV file's text: the configuration's own values first, then what was
    found. columns: [(id, name)] of the configuration table's columns."""
    file = io.StringIO()
    writer = csv.writer(file, lineterminator="\r\n")
    head = headers(kind, units)
    first = worst(kind, rows)[None]
    writer.writerow([plain(t) for t in [head[0]] + [name for _id, name in columns] + head[1:] + [tr("Status")]])
    for row in rows:
        texts = cells(kind, row, number)
        own = row.get("values") or {}
        writer.writerow(
            [plain(texts[0])] + [plain(own.get(c, "")) for c, _name in columns] + texts[1:]
            + [plain(status(row, verdict(kind, row, target, first)))]
        )
    return file.getvalue()


def plain(text):
    """A text a spreadsheet does not take for a formula ("=..." or "@..." typed as a name)."""
    text = " ".join(as_shown(text).split()) if isinstance(text, str) else str(text)
    return "'" + text if text[:1] in ("=", "@", "+", "-") and not _is_number(text) else text


def _is_number(text):
    try:
        float(text)
        return True
    except ValueError:
        return False


def number_text(value):
    """A number of the table: four figures, as everywhere in SIMULATION."""
    return fmt(value, 4)
