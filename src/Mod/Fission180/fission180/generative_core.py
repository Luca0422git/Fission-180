# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generative Design without FreeCAD or Qt: what a study asks for, the outcomes it means, how well a body can be made
(measured on its surface), which outcome is recommended and why, and a mesh packed for the design file.
Spec: docs/fission180/dev/briefs/next-generative.md. Pure Python and NumPy (SciPy only inside `mill_misses`).

Units: mm, kg, MPa, degrees.
"""

import base64
import copy
import json
import math
import re
import zlib

import numpy as np

from . import shape_study_core
from .i18n import Text, english, tfmt, tjoin, tr, trn
from .saved_words import known_all, known_words


class GenerativeError(ValueError):
    """What was asked cannot be done; the text is for the person to read."""


# -- what a study asks for -------------------------------------------------------------------------
LIGHT = "light"  # the lightest part that keeps the safety factor (and the movement)
STIFF = "stiff"  # the stiffest part of a given mass
GOALS = (LIGHT, STIFF)
FREE, PRINT, MILL, CUT = "free", "print", "mill", "cut"
WAYS = (FREE, PRINT, MILL, CUT)
WAY_TITLES = {FREE: tr("Unrestricted"), PRINT: tr("3D print"), MILL: tr("Milling"), CUT: tr("Cutting")}
SIDES = ("+x", "-x", "+y", "-y", "+z", "-z")
AXES = ("x", "y", "z")
DETAILS = {"draft": 15000, "standard": 60000, "fine": 200000}  # about so many cubes in the space
DETAIL_TITLES = {"draft": tr("Draft", about="how finely a shape is worked out"), "standard": tr("Standard"), "fine": tr("Fine")}
FORMAT = 1

DEFAULTS = {
    "version": FORMAT,
    # objectives: both may be on; each gives outcomes of its own
    "light": {"on": True, "safety": 2.0, "movement": None},
    "stiff": {"on": False, "mass": None},  # kg; None = 30 % of the space, more where that is too weak for light's safety factor
    "ways": {
        FREE: {"on": True},
        PRINT: {"on": False, "up": ["+z"], "angle": 45.0},
        MILL: {"on": False, "ways": ["+z", "-z"], "tool": 10.0, "depth": None},
        CUT: {"on": False, "along": ["z"]},
    },
    "materials": [],  # keys of the material list; none = the kept bodies' own material
    "mirror": [False, False, False],
    "planes": [None, None, None],  # mm; None = through the middle
    "margin": None,  # mm round the kept bodies without a starting shape; None = MARGIN of the box
    "holes": True,  # the round holes of the kept bodies stay open (a bolt's or a pin's place)
    "clearance": 0.0,  # mm that also stays free round the avoided bodies
    "thinnest": None,  # mm
    "detail": "standard",
}
MARGIN = 0.2
MOST_SAFE = 10.0  # the Static Stress study shows no safety factor above 15, and a part has to be shown to be a little better than asked
UNSOUND = 3  # bodies that do not come out sound, beside those
TRIES = 6  # bodies the real study may judge for one outcome at most
SEARCHES = 3  # of them, found by the optimizer; the others are one of those with its ribs evenly thicker or thinner
ANGLES = (20.0, 70.0)  # degrees: the overhang angles a print can have (flatter ones no printer bridges, steeper ones leave no shape)
THICKER = 0.6  # the part of its grown material a shape may gain or lose that way in all: past it another shape is searched
STRIDE = 0.3  # and in the first go, before two of its bodies told how its strength goes with its weight
SIDE_VECTORS = {
    "+x": (1.0, 0.0, 0.0), "-x": (-1.0, 0.0, 0.0), "+y": (0.0, 1.0, 0.0),
    "-y": (0.0, -1.0, 0.0), "+z": (0.0, 0.0, 1.0), "-z": (0.0, 0.0, -1.0),
}  # fmt: skip
SIDE_WORDS = {
    "+x": "+X", "-x": "-X", "+y": "+Y", "-y": "-Y", "+z": "+Z", "-z": "-Z",
}  # fmt: skip


def _merge(base, new, where=""):
    out = copy.deepcopy(base)
    for key, value in (new or {}).items():
        if key not in out:
            continue  # (a setting of a newer version: left alone, not understood)
        if isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _merge(out[key], value, where + key + ".")
        else:
            out[key] = copy.deepcopy(value)
    return out


def _number(value, what, low=None, high=None, over=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise GenerativeError(tr("{setting} has to be a number.", setting=what))
    if over is not None and not value > over:
        raise GenerativeError(tr("{setting} has to be more than {value}.", setting=what, value=fmt(over)))
    if low is not None and value < low:
        raise GenerativeError(tr("{setting} has to be at least {value}.", setting=what, value=fmt(low)))
    if high is not None and value > high:
        raise GenerativeError(tr("{setting} can be {value} at most.", setting=what, value=fmt(high)))
    return float(value)


def _choices(values, allowed, what):
    values = [values] if isinstance(values, str) else list(values or [])
    out = []
    for value in values:
        value = str(value).lower()
        if value in AXES and allowed is SIDES:
            value = "+" + value
        if value not in allowed:
            raise GenerativeError("%s: %s is not one of %s." % (what, value, ", ".join(allowed)))  # no-tr
        if value not in out:
            out.append(value)
    return out


def settings(saved=None, changes=None):
    """The study's settings: what was saved, with `changes` (partial) on top, checked. GenerativeError in plain words."""
    out = _merge(DEFAULTS, saved)
    angle = out["ways"][PRINT]["angle"]
    if isinstance(angle, (int, float)) and not isinstance(angle, bool) and math.isfinite(angle):  # (a file with one from before the limits)
        out["ways"][PRINT]["angle"] = min(max(angle, ANGLES[0]), ANGLES[1])
    out = _merge(out, changes)
    out["version"] = FORMAT
    light, stiff, ways = out["light"], out["stiff"], out["ways"]
    for row in (light, stiff, *ways.values()):
        row["on"] = bool(row["on"])
    light["safety"] = _number(light["safety"], tr("The safety factor"), low=1.0, high=MOST_SAFE)
    if light["movement"] is not None:
        light["movement"] = _number(light["movement"], tr("The largest movement"), over=0.0)
    if stiff["mass"] is not None:
        stiff["mass"] = _number(stiff["mass"], tr("The target mass"), over=0.0)
    ways[PRINT]["up"] = _choices(ways[PRINT]["up"], SIDES, "The build direction")  # no-tr
    ways[PRINT]["angle"] = _number(ways[PRINT]["angle"], tr("The overhang angle"), *ANGLES)
    ways[MILL]["ways"] = _choices(ways[MILL]["ways"], SIDES, "The tool's directions")  # no-tr
    ways[MILL]["tool"] = _number(ways[MILL]["tool"], tr("The tool's diameter"), 0.0, 1000.0)
    if ways[MILL]["depth"] is not None:
        ways[MILL]["depth"] = _number(ways[MILL]["depth"], tr("The tool's reach"), over=0.0)
    ways[CUT]["along"] = _choices(ways[CUT]["along"], AXES, "The cutting direction")  # no-tr
    out["holes"] = bool(out["holes"])
    out["materials"] = list(dict.fromkeys(str(m) for m in out["materials"] or []))
    out["mirror"] = [bool(m) for m in (list(out["mirror"] or []) + [False] * 3)[:3]]
    out["planes"] = [
        None if p is None else _number(p, tr("A symmetry plane's place")) for p in (list(out["planes"] or []) + [None] * 3)[:3]
    ]
    if out["margin"] is not None:
        out["margin"] = _number(out["margin"], tr("The margin"), low=0.0)
    out["clearance"] = _number(out["clearance"], tr("The clearance"), low=0.0)
    if out["thinnest"] is not None:
        out["thinnest"] = _number(out["thinnest"], tr("The thinnest wall"), over=0.0)
    if out["detail"] not in DETAILS:
        raise GenerativeError("The detail is one of %s." % ", ".join(DETAILS))  # no-tr
    return out


def missing(chosen):
    """What the settings still lack, in sentences ([] = ready)."""
    out = []
    if not (chosen["light"]["on"] or chosen["stiff"]["on"]):
        out.append(tr("Choose an objective: a light part, the stiffest part, or both."))
    ways = chosen["ways"]
    if not any(row["on"] for row in ways.values()):
        out.append(tr("Choose at least one way of making the part."))
    if ways[PRINT]["on"] and not ways[PRINT]["up"]:
        out.append(tr("3D print: choose at least one build direction."))
    if ways[MILL]["on"] and not ways[MILL]["ways"]:
        out.append(tr("Milling: choose at least one direction the tool comes from."))
    if ways[CUT]["on"] and not ways[CUT]["along"]:
        out.append(tr("Cutting: choose at least one direction."))
    return out


# -- the outcomes a study means --------------------------------------------------------------------
def makings(chosen):
    """[{"way", ...}] every way of making the study asks for: one for each build direction and each cutting direction,
    one for milling (all its directions together)."""
    rows, ways = [], chosen["ways"]
    if ways[FREE]["on"]:
        rows.append({"way": FREE})
    if ways[PRINT]["on"]:
        rows += [{"way": PRINT, "up": up, "angle": ways[PRINT]["angle"]} for up in ways[PRINT]["up"]]
    if ways[MILL]["on"] and ways[MILL]["ways"]:
        mill = ways[MILL]
        rows.append({"way": MILL, "ways": list(mill["ways"]), "tool": mill["tool"], "depth": mill["depth"]})
    if ways[CUT]["on"]:
        rows += [{"way": CUT, "along": along} for along in ways[CUT]["along"]]
    return rows


def objectives(chosen):
    rows = []
    if chosen["light"]["on"]:
        rows.append({"goal": LIGHT, "safety": chosen["light"]["safety"], "movement": chosen["light"]["movement"]})
    if chosen["stiff"]["on"]:
        rows.append({"goal": STIFF, "mass": chosen["stiff"]["mass"], "safety": chosen["light"]["safety"]})
    return rows


def _same(one, two):
    """Whether two ways of making are the same (a mill's directions in any order)."""
    return {k: sorted(v) if isinstance(v, list) else v for k, v in one.items()} == {k: sorted(v) if isinstance(v, list) else v for k, v in two.items()}


CHANGED = tr("The study or a body was changed since: these numbers are of what it was before. Generate again.")


def judged(row, chosen):
    """The outcome `row` as the study is today: its numbers are known, so today's safety factor, movement and target mass judge it
    ("state", "why", "goal"; "made_for": the goal it was worked out for). Where today's settings would have made another part (the way
    of making, its angle, direction or cutter, the objective), it is out of date: "stale", and "stale_why" in words."""
    row, goal = dict(row), row["goal"]
    light, stiff = chosen["light"], chosen["stiff"]
    today = dict(goal, safety=light["safety"])
    if goal["goal"] == LIGHT:
        today["movement"] = light["movement"]
    else:
        today["mass"] = stiff["mass"]
    if not (light if goal["goal"] == LIGHT else stiff)["on"]:
        row.update(stale=True, stale_why=tr("The study does not ask for the lightest part any more.") if goal["goal"] == LIGHT else tr("The study does not ask for the stiffest part any more."))
    elif not any(_same(row["making"], m) for m in makings(chosen)):
        way = row["making"]["way"]
        row.update(stale=True, stale_why=tr("The study does not ask for this way of making any more.") if not chosen["ways"][way]["on"] else
                   tr("The settings of {way} were changed since it was made. Generate again.", way=WAY_TITLES[way]))
    target, weight = today.get("mass"), row.get("mass") or 0.0
    if today == goal:
        return row
    row.update(goal=today, made_for=goal)
    weighed = bool(target or goal.get("mass"))
    words = tr("It was made for other limits: {old}. Today's are {today}.", old=_limits(goal, weighed), today=_limits(today, weighed))
    row["notes"] = [words] + list(row.get("notes") or [])
    if goal.get("mass") and not target:
        row.update(stale=True, stale_why=tr("It was made for a target mass of {mass} g, and none is asked now. Generate again.", mass=fmt(1e3 * goal["mass"], 4)))
    if target and target != goal.get("mass") and weight < 0.99 * target:
        row.update(stale=True, stale_why=tr("The target mass is {target} g now; this part has {mass} g. Generate again.", target=fmt(1e3 * target, 4), mass=fmt(1e3 * weight, 4)))
    if row.get("safety") is None:
        return row  # (no study could judge it: still so)
    row["state"], row["why"] = _verdict(row, today, goal)
    if row["state"] == MEETS and target and target != goal.get("mass") and weight > 1.01 * target:
        row.update(state=BELOW, why=tr("It weighs {mass} g, and the target mass is {target} g now. Generate again.", mass=fmt(1e3 * weight, 4), target=fmt(1e3 * target, 4)))
    elif row["state"] == MEETS and row.get("unmade"):
        row.update(state=UNMADE, why=row["unmade"])
    return row


HEAVY_PRINT = 1.25  # times the weight of "any shape": from there on a print says what the rest is for (a bracket: 790 g, 470 g)


def say_heavy_prints(rows):
    """Adds the reason to the notes of each print that holds and is much heavier than the lightest unrestricted part of the same
    material and limits. The rest often carries nothing and stands under what would hang over (it is not measured here)."""
    def held(way):
        return [r for r in rows if r["making"]["way"] == way and r["state"] in (MEETS, UNMADE) and not r.get("stale") and r.get("mass")]

    for row in held(PRINT):
        same = [r["mass"] for r in held(FREE) if r["material_key"] == row["material_key"] and r["goal"] == row["goal"]]
        if same and row["mass"] > HEAVY_PRINT * min(same):
            row["notes"] = [tr("It weighs {mass} g, and the unrestricted part {other} g. Often most of the extra weight only holds up what would otherwise "
                            "hang in the air while it is printed. Another build direction may save some of it: tick one more in Ways of Making.", 
                                mass=fmt(1e3 * row["mass"], 3), other=fmt(1e3 * min(same), 3))] + list(row.get("notes") or [])


RIB_SPARE = 2.0  # times: a thin rib that holds so much more than asked may be judged by elements as long as it is thick. (One element across
# a rib of 2.46 mm saw 53 MPa where three saw 62, 2026-12-24.)


def rough_rib(answers, safety):
    """The thinnest rib, mm in words, when the meshes of all these checks leave open whether it holds: its elements are longer than half of
    it on the last one, and it has not RIB_SPARE times the safety factor asked; else "". Checks that say nothing of a rib ("rib") have none."""
    ribs = [a["rib"] for a in answers if a.get("rib")]
    if not ribs or ribs[-1]["size"] is not None and ribs[-1]["size"] <= 0.51 * ribs[-1]["mm"]:
        return ""
    known = [r["safety"] for r in ribs]
    return "" if None not in known and min(known) >= RIB_SPARE * safety else fmt(ribs[-1]["mm"], 2)


def _raised(answers, asked, made_for):
    """True when a pass by a higher safety factor than the checks were made for says too little: they look closer only at creases that could
    come under ROUGH times what they were made for (Setup.asked), and say nothing of the others. From ROUGH times today's on it holds."""
    if not made_for or asked[0] <= asked_of(made_for)[0] or shape_study_core.verdict(answers[-1], *asked)[0] != shape_study_core.GOOD:
        return False
    return min(a["safety"] for a in answers) < shape_study_core.ROUGH * asked[0]


def _verdict(row, goal, made_for=None):
    """(state, why) of a body with the "answers" of all its checks (and "broke": why the last one gave none) by the limits of `goal`.
    made_for: the goal those checks were made for, when it is another one."""
    asked = asked_of(goal)
    answers = row.get("answers") or [{"safety": row["safety"], "movement": row.get("movement") or 0.0}]
    more = shape_study_core.once_more(answers, *asked) or _raised(answers, asked, made_for)
    found = shape_study_core.together(answers, *asked, (row.get("broke") or "one mesh") if more else None)  # no-tr
    found["coarse"] = rough_rib(answers, asked[0]) if any(a.get("rib") for a in answers) else row.get("coarse") or ""
    state, why = shape_study_core.verdict(found, *asked)
    if state == shape_study_core.GOOD:
        return MEETS, ""
    if state == shape_study_core.WEAK:
        return BELOW, below(goal, found)
    if more and not row.get("broke"):  # (the sentence about a check that failed is not true here)
        why = tr("Close to the limit: safety factor {safety}, wanted {wanted}, and it was not checked on a finer mesh for the limits of today, only for those it was made for. "
                 "Generate again.", safety=shape_study_core.shown(found["safety"], asked[0]), wanted=fmt(asked[0], 3))
    return UNCHECKED, why


def form_state(row):
    """(state, why) of the outcome's editable form, by the rule its solid goes by; None without a form. (One of 1.94 where 2 was asked,
    checked on one mesh, was offered beside its solid of 2.04 as if nothing were wrong, 2026-12-24.)"""
    form = row.get("form")
    if not form:
        return None
    if form.get("broke") == CANCELLED:
        return UNCHECKED, tr("Its Static Stress check was cancelled. Check it before you rely on it.")
    if form.get("safety") is None:
        return UNCHECKED, tr("Its Static Stress study could not be done. Check it before you rely on it.")
    state, why = _verdict(form, row["goal"], row.get("made_for"))
    if state == MEETS and form.get("make") and form["make"]["level"] == 2:
        return UNMADE, form["make"]["words"]
    if state == MEETS and form.get("near"):
        return UNMADE, form["near"]
    return state, why


SOLID, FORM = "solid", "form"


def taken(row):
    """Which of an outcome's two bodies to take: the outcome with "take" (SOLID or FORM) and that body's own mass, safety factor, movement,
    make and state ("whole": the outcome itself), or None when neither may be recommended. The solid when both hold. (The flat pieces of a solid of 43.35 g left open
    whether it holds, 1.91 to 2.54 of 2; its form of 43.29 g had 2.59 on three meshes, and only the solid's yellow was seen, 2026-12-24.)"""
    if row.get("stale") or not row.get("met", True):
        return None
    if row["state"] == MEETS:
        return dict(row, take=SOLID, whole=row) if row["make"]["level"] < 2 else None
    form = row.get("form")
    if not form or form_state(row)[0] != MEETS or (form.get("make") or row["make"])["level"] == 2:
        return None
    most = row["goal"].get("mass") if row["goal"]["goal"] == STIFF else None
    if most and (form.get("mass") or 0.0) > 1.01 * most:
        return None
    return dict(row, take=FORM, whole=row, state=MEETS, why="", title=tr("The editable form of {title}", title=row["title"]), mass=form.get("mass") or row.get("mass"),
                safety=form["safety"], movement=form.get("movement"), make=form.get("make") or row["make"])


def form_line(row, short=False):
    """The form's state in a few words for the lists, where it is another one than the solid's; else "". short: for a picture's label."""
    state = form_state(row) if not row.get("stale") else None
    if state is None or state[0] == row["state"]:
        return ""
    words = _aside(dict(row, state=state[0], why=state[1], make=row["form"].get("make") or row["make"]))
    if short:
        return tr("form holds, SF {safety}", safety=safety_text(dict(row["form"], goal=row["goal"]))) if state[0] == MEETS else tr("form: {state}", state=words)
    if state[0] == MEETS:
        return tr("editable form: {state}, safety factor {safety}", state=words, safety=safety_text(dict(row["form"], goal=row["goal"])))
    return tr("editable form: {state}", state=words)


def _limits(goal, weighed):
    out = [tr("a safety factor of {safety}", safety=fmt(goal["safety"], 3))]
    if goal.get("movement"):
        out.append(tr("{length} mm of movement", length=fmt(goal["movement"], 3)))
    if weighed:
        out.append(tr("a target mass of {mass} g", mass=fmt(1e3 * goal["mass"], 4)) if goal.get("mass") else tr("no target mass"))
    return _listed(out)


def below(goal, found):
    """Which of its limits a part missed, a sentence."""
    out, missed = [], shape_study_core._missed
    if found.get("safety") is not None and found["safety"] < goal.get("safety", 1.0):
        surely = max(found["safety"], found.get("surely") or 0.0)  # (without the careful bound of a place nobody can judge)
        wanted = fmt(goal["safety"], 3)
        if surely > found["safety"] * 1.001:
            low, high = shape_study_core.shown(found["safety"], goal["safety"]), missed(surely, goal["safety"])
            out.append(tr("a safety factor between {low} and {high} was found where {wanted} was asked, so it breaks or bends for good", low=low, high=high, wanted=wanted) if surely < 1 else
                       tr("a safety factor between {low} and {high} was found where {wanted} was asked", low=low, high=high, wanted=wanted))
        else:
            safety = missed(found["safety"], goal["safety"])
            out.append(tr("a safety factor of {safety} was found where {wanted} was asked, so it breaks or bends for good", safety=safety, wanted=wanted) if surely < 1 else
                       tr("a safety factor of {safety} was found where {wanted} was asked", safety=safety, wanted=wanted))
    if goal.get("movement") and (found.get("movement") or 0) > goal["movement"]:
        out.append(tr("it moves {moved} mm where {allowed} mm were allowed", moved=missed(found["movement"], goal["movement"]), allowed=fmt(goal["movement"], 3)))
    if len(out) > 1:
        return tr("Checked with a Static Stress study: {first}, and {second}.", first=out[0], second=out[1])
    return tr("Checked with a Static Stress study: {found}.", found=out[0]) if out else tr("Checked with a Static Stress study: the limits are not kept.")


def safety_text(row):
    """An outcome's safety factor with as many digits as it takes to see that it is below what was asked."""
    asked = asked_of(row["goal"])[0]
    return "-" if row.get("safety") is None else shape_study_core._missed(row["safety"], asked) if row["safety"] < asked else fmt(row["safety"], 3)


def form_head(row):
    """form_line at the start of a line."""
    if not form_line(row):
        return ""
    state, why = form_state(row)
    words = _aside(dict(row, state=state, why=why, make=row["form"].get("make") or row["make"]))
    if state == MEETS:
        return tr("Editable form: {state}, safety factor {safety}", state=words, safety=safety_text(dict(row["form"], goal=row["goal"])))
    return tr("Editable form: {state}", state=words)


def not_made_words(making, make):
    """Why a part that is strong enough cannot be made as asked. make: makeability()'s."""
    return tfmt("{state}: {reason}", state=state_text({"state": UNMADE, "make": make, "making": making}), reason=make["words"])


def first_part(note):
    """A note without what follows its colon, to stand in another sentence."""
    def cut(text):
        return text.partition(":")[0].rstrip(".")

    note = known_words(note)
    return Text(cut(note.english), lambda: cut(note.shown)) if isinstance(note, Text) else cut(note)


def in_words(row):
    """A saved outcome with its sentences in the window's language. (They equal the English that was saved.)"""
    def said(part, *keys):
        part.update((k, known_words(part[k])) for k in keys if part.get(k))

    said(row, "why", "unmade", "no_form")
    row["notes"] = known_all(row.get("notes"))
    said(row["make"], "words")
    if isinstance(row.get("form"), dict):
        said(row["form"], "near")
        if isinstance(row["form"].get("make"), dict):
            said(row["form"]["make"], "words")
    if row.get("unmade") and row["make"]["level"] == 2:
        words = not_made_words(row["making"], row["make"])
        row.update((k, words) for k in ("why", "unmade") if row.get(k) == words)


def way_text(making):
    """ "3D print, up +Z" """
    if making["way"] == PRINT:
        return tr("3D print, up {direction}", direction=SIDE_WORDS[making["up"]])
    if making["way"] == MILL:
        return tr("Milling from {directions}", directions=", ".join(SIDE_WORDS[w] for w in making["ways"]))
    if making["way"] == CUT:
        return tr("Cutting along {axis}", axis=making["along"].upper())
    return WAY_TITLES[making["way"]]


def plan(chosen, materials):
    """[{"key", "making", "goal", "material"}] every outcome Generate works out. materials: [{"key", "name", ...}], what
    the study's materials are. The key is the same for the same wish, so that a second Generate replaces its outcome."""
    rows = []
    for goal in objectives(chosen):
        for making in makings(chosen):
            for material in materials:
                wish = {"making": making, "goal": goal, "material": material.get("key") or material["name"]}
                rows.append(
                    {
                        "key": "%08x" % zlib.crc32(json.dumps(wish, sort_keys=True).encode()),
                        "making": making,
                        "goal": goal,
                        "material": material,
                    }
                )
    return rows


FORM_TIME = 600.0  # s: 87 for laying it and 510 for one check on one mesh (a small printed part on a busy cloud computer, 2026-12-24)


def how_long(wishes, rows, step=None):
    """A sentence before Generate: how long it may take. rows: outcomes from before; those with cubes of about `step` mm were measured on
    this computer. (A small milled part, 2026-12-24: 593 s for three weights on two of a cloud computer's processors.)"""
    count = [1 if w["goal"]["goal"] == STIFF and w["goal"].get("mass") else TRIES for w in wishes]
    if not count:
        return ""
    known = [r["seconds"] / r["tries"] for r in rows if r.get("seconds") and r.get("tries") and step and r.get("cube") and abs(r["cube"] / step - 1.0) < 0.1]
    most = max(count)
    if known:
        whole = max(known) * sum(count)
        said = [tr("Each outcome takes one weight, about {time} each on this computer the last time: up to about {whole} in all.", time=_time(max(known)), whole=_time(whole)) if most == 1 else
                tr("Each outcome takes up to {count} weights, about {time} each on this computer the last time: up to about {whole} in all.", count=most, time=_time(max(known)), whole=_time(whole))]
    else:
        whole = _time(200.0 * sum(count))
        said = [tr("Each outcome takes one weight, and a small part took about 3 minutes for each: up to about {whole} in all.", whole=whole) if most == 1 else
                tr("Each outcome takes up to {count} weights, and a small part took about 3 minutes for each: up to about {whole} in all.", count=most, whole=whole),
                tr("Bigger parts and a finer Detail take longer.")]
    formed = [r["form_seconds"] for r in rows if r.get("form") and r.get("form_seconds") and step and r.get("cube") and abs(r["cube"] / step - 1.0) < 0.1]
    after = (tr("After that come the editable forms, about {time} each the last time, up to three times that close to the limit.", time=_time(max(formed))) if formed else
             tr("After that come the editable forms, about {time} each for a small part, up to three times that close to the limit.", time=_time(FORM_TIME)))
    return tjoin(" ", said + [after, tr("You can use the solids meanwhile.")])


def _time(seconds):
    if seconds < 90:
        return tr("a minute") if seconds > 40 else tr("half a minute")
    if seconds < 5400:
        minutes = seconds / 60.0
        return trn("{n} minute", "{n} minutes", round(minutes) if minutes < 10 else 5 * round(minutes / 5.0))
    return trn("{n} hour", "{n} hours", round(seconds / 1800.0) / 2.0, n=fmt(round(seconds / 1800.0) / 2.0, 2))


# -- the space -------------------------------------------------------------------------------------
def margin_of(box, chosen):
    """mm the space reaches past the kept bodies' box (xmin, ymin, zmin, xmax, ymax, zmax)."""
    if chosen["margin"] is not None:
        return chosen["margin"]
    sides = [box[i + 3] - box[i] for i in range(3)]
    return MARGIN * max(sorted(sides)[1], 0.25 * max(sides))


def step_for(box, chosen):
    """The side of a cube (mm) for a space of this box at the study's detail."""
    sides = [max(box[i + 3] - box[i], 1e-6) for i in range(3)]
    volume = sides[0] * sides[1] * sides[2]
    step = (volume / DETAILS[chosen["detail"]]) ** (1.0 / 3.0)
    if chosen["thinnest"]:  # (a wall is three cubes: no use in finer ones than that, up to a limit)
        step = max(min(step, chosen["thinnest"] / 3.0), step / 1.6)
    return max(step, max(sides) / 400.0)


def through(design, keep, axis):
    """The cubes a part cut along `axis` may use: where anything is in the way within the sheet, all of that column stays free."""
    others = tuple(a for a in range(3) if a != axis)
    layers = design.any(axis=others).reshape([-1 if a == axis else 1 for a in range(3)])
    return design & ~(layers & ~design & ~keep).any(axis=axis, keepdims=True)


# -- the optimizer's target against the real study's answer ----------------------------------------
def near_aim(goal, row, over=None):
    """How near the real study found a try to where it should come: 1 = there, more = too weak or too soft, though it may
    keep its limits. None: not known. over: times the safety factor asked (OVER)."""
    if not row.get("found") or row["found"] <= 0:
        return None
    near = (over or OVER) * goal["safety"] / row["found"]
    if goal.get("movement") and row.get("moved"):
        near = max(near, UNDER * row["moved"] / goal["movement"])
    return max(near, UNSURE) if row.get("unsure") else near


# where the next try should come: so far above that a finer mesh seldom turns the pass (under shape_study_core.ONE_PASS times there always is one)
OVER = 1.04 * shape_study_core.NEAR  # times the safety factor asked
CLOSE = 1.1  # the same for the lightest part once a real study has spoken: the finer mesh then decides about a narrow pass. (Every try
# aimed at OVER: a milled part ended at 2.54 where 2 was asked, and three tries were never used, 2026-12-24)
FLAT_STEP = 0.05  # of the weight, times the tries that hold: the step down where the strength does not answer to the weight
UNSURE = 1.1  # a body whose pass no finer mesh confirmed, or that gets worse with every one, counts as so many times too weak
ENOUGH = 1.15  # times what was asked: a lightest part that is stronger than this says why it got no lighter
UNDER = 1.07  # the movement allowed is so many times what is aimed at
WORTH = 0.98  # with a body that holds, another try has to promise at least so much less weight (5 % less strength)
THICKER_BY = 1.08  # the next body's mass after one that did not come out sound
OTHERS, NEARBY = (1.15, 0.87, 1.3, 0.75), (1.04, 0.96)  # times the weight of a shape that gave no sound body: other shapes to search
LOWER = 0.85  # of its weight: what another search is asked for then
STEEP = 3.0  # to begin with: 1 % more weight makes a shape about so many % stronger


def flat(rows):
    """Whether the strength of these tries of one shape hardly answers to their weight, and all hold: another place than the ribs decides."""
    if len(rows) < 2 or not all(r["good"] for r in rows) or not all(r["mass"] and r.get("found") for r in rows):
        return False
    one, two = rows[-2:]
    way = float(np.log(two["mass"] / one["mass"]))
    return abs(way) > 0.004 and float(np.log(two["found"] / one["found"])) / way < 1.0


def to_win(goal, tries):
    """How light the lightest of these bodies may get before it misses its limits, as a share of its weight (0..1): the line through it and
    the next heavier one says so, whatever their shapes. 1 = nothing to win, or it is not known."""
    known = sorted((t["mass"], near_aim(goal, t, 1.0)) for t in tries if t["mass"] and near_aim(goal, t) is not None)
    if len(known) < 2 or known[0][1] >= 1.0:
        return 1.0
    mass, near = known[0]
    other = next((k for k in known if k[0] > 1.04 * mass), None)  # (nearer ones say more about the mesh than about the weight)
    if other is None:
        return 1.0
    steep = float(np.log(near / other[1]) / np.log(other[0] / mass))
    return float(near ** (1.0 / steep)) if steep > 0.01 else 0.0


def _far(goal, row):
    """Whether it moves nearly as far as it may: then that ends the search, whatever its strength does."""
    return bool(goal.get("movement") and (row.get("moved") or 0.0) > 0.9 * goal["movement"])


def decided(tries):
    """The kept body ("decides") at which the stress is highest in all of these tries, while their strength hardly answers to their weight,
    whatever their shape; else "". How near they are to the limit then says nothing about how light the ribs may get."""
    names = {t.get("decides") or "" for t in tries}
    if len(tries) < 2 or len(names) != 1 or not all(t["mass"] and t.get("found") for t in tries):
        return ""
    light, heavy = min(tries, key=lambda t: t["mass"]), max(tries, key=lambda t: t["mass"])
    way = float(np.log(heavy["mass"] / light["mass"]))
    return names.pop() if way > 0.004 and float(np.log(heavy["found"] / light["found"])) / way < 1.0 else ""


def _mass_at(rows, goal, over=None):
    """The mass where these tries of one shape say that it comes where it should."""
    known = [(r["mass"], near_aim(goal, r, over)) for r in rows]
    fine, weak = [k for k in known if k[1] <= 1.0], [k for k in known if k[1] > 1.0]
    if fine and weak:  # between the two: along a straight line in logarithms
        (m, n), (light, more) = min(fine, key=lambda k: k[0]), max(weak, key=lambda k: k[0])
        if m > light and more > n:
            return float(light * (m / light) ** min(max(np.log(more) / np.log(more / n), 0.15), 0.85))
    steep, (mass, near) = STEEP, known[-1]
    if len(known) > 1 and abs(np.log(mass / known[-2][0])) > 0.004:
        m, n = known[-2]
        found = float(np.log(n / near) / np.log(mass / m))
        steep = min(found, 8.0) if found >= 1.0 else STEEP  # (heavier and hardly stronger: one stress peak, and no trend)
        if flat(rows) and not _far(goal, rows[-1]):  # (lighter and lighter and it holds all the same: longer steps, and never none)
            steps = sum(bool(r["good"]) for r in rows)
            down = near ** (1.0 / max(STEEP / steps, 1.0)) if near < 1.0 else 1.0
            return mass * float(max(min(down, 1.0 - FLAT_STEP * steps), 0.6))
    return mass * float(min(max(near ** (1.0 / steep), 0.6), 1.7))


def mass_for(goal, tries, least=0.0, most=float("inf")):
    """kg: the mass at which these bodies would come where they should, from what is known of them ("found"), or None when
    they are there already, nothing is known, or no such mass fits."""
    if not tries or any(not t["mass"] or near_aim(goal, t) is None for t in tries):
        return None
    if near_aim(goal, tries[-1]) <= 1.0:
        return None
    grown = max(tries[-1]["mass"] - least, 0.0)  # (what was kept gets no thicker: all of it has to come from what grew)
    mass = max(_mass_at(tries, goal), least + 1.05 * grown)
    return float(mass) if tries[-1]["mass"] < mass <= most else None


def heading(row):
    """The first line about an outcome: its state, and its form's where that is another one."""
    if not form_line(row):
        return tfmt("{title}: {state}", title=row["title"], state=status(row))
    state, why = form_state(row)
    words = _aside(dict(row, state=state, why=why, make=row["form"].get("make") or row["make"]))
    if state == MEETS:
        return tr("{title}: {state}. Its editable form: {form}, safety factor {safety}", title=row["title"], state=status(row), form=words, safety=safety_text(dict(row["form"], goal=row["goal"])))
    return tr("{title}: {state}. Its editable form: {form}", title=row["title"], state=status(row), form=words)


def form_text(row, length=None, mass=None):
    """What an outcome is like as an editable form (it is a little off the body that was checked, so it was checked by itself), or ""."""
    form, goal = row.get("form"), row["goal"]
    if not form:
        return ""
    if form.get("safety") is None and form.get("broke") == CANCELLED:
        return tr("As an editable form: its Static Stress check was cancelled. Check it before you rely on it.")
    if form.get("safety") is None:
        return tr("As an editable form: its Static Stress study could not be done. Check it before you rely on it.")
    asked, most = asked_of(goal)
    out = tr("As an editable form: safety factor {safety}, {mass}.", safety=safety_text(dict(form, goal=goal)), mass=(mass or (lambda kg: "%s g" % fmt(1e3 * kg, 4)))(form["mass"] or 0.0))
    out, (state, why), other = [out], form_state(row), neither(row)
    if asked and form["safety"] < asked:
        out += [tr("That is below the {wanted} that was asked.", wanted=fmt(asked, 3)), other] if other else [
            tr("That is below the {wanted} that was asked: take the solid body, or make the form a little thicker and check it again.", wanted=fmt(asked, 3))]
    if most and (form.get("movement") or 0.0) > most:
        out.append(tr("It moves {length}, more than was asked.", length=(length or (lambda mm: "%s mm" % fmt(mm, 3)))(form["movement"])))
    if state == UNCHECKED:
        out.append(tr("It is not good enough yet: {reason}", reason=why))
        out += [other] if other else []
    if form.get("near"):
        out.append(form["near"])
    if form.get("make") and form["make"]["level"] > row["make"]["level"]:
        out.append(tr("It is harder to make than the solid body: {reason}", reason=form["make"]["words"]))
    return tjoin(" ", out)


def neither(row):
    """What to do with an outcome whose form does not hold and whose solid is no way out either, or "". (Of a solid that its check left open,
    1.98 to 2.58 of 2, and a form of 0.958, the text said "take the solid body", 2026-12-24.)"""
    state = form_state(row)
    if state is None or state[0] == MEETS or row["state"] == MEETS and row["make"]["level"] < 2:
        return ""
    solid = {UNCHECKED: tr("The solid body is not proven either, it is {state}", state=_aside(row)) if close_words(row.get("why")) else
             tr("The solid body is not proven either, its check could not settle whether it holds"),
             BELOW: tr("The solid body does not hold either")}.get(row["state"], tr("The solid body holds, but it is not as you asked"))
    if row["goal"]["goal"] == STIFF and row["goal"].get("mass"):
        return tr("{reason}: take another outcome that holds, or ask for a bit more weight (a larger target mass) and generate again.", reason=solid)
    return tr("{reason}: take another outcome that holds, or ask for a bit more weight (a higher safety factor makes it heavier) and generate again.", reason=solid)


def used(tries, refused=()):
    """How many of an outcome's TRIES are gone. A body that did not come out sound cost no study, so the first UNSOUND ones are extra
    (two of six were lost like that, 2026-12-24)."""
    unsound = sum(r.get("made") is None for r in refused)
    return len(tries) + len(refused) - min(unsound, UNSOUND)


def after_refusal(goal, tries, refused, least=0.0, most=float("inf")):
    """next_try's row after a body that did not come out sound or that no study could be made of, or None. refused: [{"shape", "mass"
    (kg, asked for), "searched" (what its search gave), "density" (None: no shape was found at all)}], the newest last. It is a try that
    failed: the shape gets another chance with thicker ribs, where narrow places close, and then another weight is searched."""
    if used(tries, refused) >= TRIES:
        return None
    last = refused[-1]
    best = min((t["mass"] for t in tries if t["good"] and t["mass"]), default=None)
    most = most if best is None else min(most, WORTH * best)
    first = sum(r["shape"] == last["shape"] for r in refused) == 1 and all(t["shape"] != last["shape"] for t in tries)
    if first and last.get("density") is not None and THICKER_BY * last["mass"] <= most:
        return {"mass": float(THICKER_BY * last["mass"]), "shape": last["shape"]}
    had = [m for row in list(tries) + list(refused) for m in (row["mass"], row.get("searched")) if m]
    for step in NEARBY if goal.get("mass") else OTHERS:  # (a mass that was typed is kept to about that)
        mass = step * last["searched"]
        if 1.02 * least < mass <= most and all(abs(mass / m - 1.0) > 0.02 for m in had):
            return {"mass": float(mass), "shape": None}
    return None


def next_try(goal, tries, least=0.0, most=float("inf"), refused=(), thinner=True):
    """{"mass": kg, "shape": number or None} of the next try, or None when no other one is worth it.
    tries: [{"shape": which search it came from, "found" (the real study's safety factor), "moved", "mass", "wanted" (the mass
    asked for), "good"}], the newest last. least, most: kg, what the kept bodies and the whole space weigh. refused: after_refusal's.
    thinner: False where a thinnest wall was asked for: the search keeps it, ribs made thinner after it would not.

    The optimizer knows the highest stress from its cubes only, and that can be off by two; the real study leads. Every
    search ends in another shape, so its strength jumps. One shape with its ribs evenly thicker or thinner (shape: its number)
    gets steadily stronger with its weight: that is how the limit is met, with the shape that gets there lightest. Where none
    does (shape None) a new search is made for the mass. A body that holds is not the end while tries are left: another search with less
    material may hold too (its strength is another one's), and when the searches are made, the lightest shape with thinner ribs."""
    if not tries or used(tries, refused) >= TRIES:
        return None
    if goal["goal"] != LIGHT and (goal.get("mass") or any(t["good"] for t in tries)):
        return None  # (the stiffest part: a mass that was asked for stays; without one it gets heavier until it holds)
    if any(not t["mass"] or near_aim(goal, t) is None for t in tries):
        return None
    lines = []  # (mass where it should come, shape, the mass to try, whether it may get there, its tries)
    for shape in sorted({t["shape"] for t in tries}):
        mine = [t for t in tries if t["shape"] == shape]
        grown, wish = mine[0]["mass"] - least, min(_mass_at(mine, goal, CLOSE if goal["goal"] == LIGHT else None), most)
        there = least + grown * (1 - THICKER) <= wish <= least + grown * (1 + THICKER)
        part = STRIDE if len(mine) == 1 else THICKER
        lines.append((wish, shape, min(max(wish, least + grown * (1 - part)), least + grown * (1 + part)), there, mine))

    def tried(mass, mine):  # (or it came out at another weight than it was asked for)
        had = [t["mass"] for t in refused if t["shape"] == mine[0]["shape"]]
        return any(abs(mass / m - 1.0) < 0.004 for m in had + [m for t in mine for m in (t["mass"], t.get("wanted")) if m])

    def stuck(mass, mine):  # (thicker, or thinner, this shape came out as the same body again)
        return any((mass > t["mass"]) == (other > t["mass"]) for t in mine for other in t.get("stuck") or ())

    def between(mass, mine):
        """`mass`, or None where this shape cannot be made so light, or so heavy."""
        if not thinner and mass < min(t.get("searched") or t["mass"] for t in mine):
            return None
        if any(t.get("floor") and mass < t["mass"] for t in mine):
            return None  # (four bodies in a row were made once more, 15 minutes, and none was another one, 2026-12-24)
        return None if stuck(mass, mine) else mass

    lines.sort(key=lambda line: line[0])
    best = min((t for t in tries if t["good"] and t.get("met", True)), key=lambda t: t["mass"], default=None)
    lighter = None
    if best is not None:
        lighter = max(min(lines[0][0], LOWER * best["mass"]), least + (1 - THICKER) * (best["mass"] - least))

    def new(mass):  # (nor what a search was made for before, whose body came out sound only with thicker ribs)
        return mass > 1.02 * least and all(abs(mass / m - 1.0) > 0.02 for t in list(tries) + list(refused) for m in (t["mass"], t.get("searched")) if m)

    if best is not None and len(lines) < SEARCHES and all(t["good"] for t in tries) and lighter < WORTH * best["mass"] and new(lighter):
        return {"mass": float(lighter), "shape": None}
    win = to_win(goal, tries) if best is not None and all(t["good"] for t in tries) else 1.0
    if win <= 1.0 - FLAT_STEP:
        # (24 December 2026: 72.4, 61.6 and 52.4 g of a milled part at 2.40, 2.35 and 2.28 of 2, and 75.8, 64.2 and 54.6 g of one of any
        # shape at 2.40, 2.37 and 2.28: near enough by the number, and the last a fifth heavier than the printed one. So down in weight
        # while the line through the last two promises it)
        mine = [t for t in tries if t["shape"] == best["shape"]]
        mass = max(best["mass"] * max(1.0 - FLAT_STEP * len(mine), win), least + (1 - THICKER) * (best["mass"] - least))
        for _ in range(4):
            mass = between(mass, mine)
            if not mass or mass >= WORTH * best["mass"]:
                break
            if not tried(mass, mine):
                return {"mass": float(mass), "shape": best["shape"]}
            mass = (mass * best["mass"]) ** 0.5
    for _wish, shape, mass, there, mine in lines:
        # (with one that holds, only what would be worth it: some lighter)
        mass = between(mass, mine)
        if there and mass and not tried(mass, mine) and (best is None or mass < WORTH * best["mass"]):
            return {"mass": float(mass), "shape": shape}
    mass, shape, edge, _there, mine = lines[0]
    if best is not None:  # (a shape with less in it may hold as well: its strength is another one's)
        mass = lighter
        if mass >= WORTH * best["mass"]:
            return None
    if new(mass) and len(lines) < SEARCHES:
        return {"mass": float(min(mass, most)), "shape": None}
    if best is not None:  # (no shape there is gives anything more: one more search with less in it, unless this is near enough)
        # (2.34 of 2 at 47.15 g, that shape's lightest body, and it ended with a try left: another shape held with 44.2 g, 2026-12-24)
        room = near_aim(goal, best, ENOUGH) < 1.0 or win <= 1.0 - FLAT_STEP
        weak = max((t["mass"] for t in tries if not t["good"] and t["mass"] < best["mass"]), default=None)  # (nothing below what did not hold)
        less = (mass, LOWER * mass) if weak is None else ((max(mass, weak) * best["mass"]) ** 0.5,)
        mass = next((m for m in less if new(m) and m < WORTH * best["mass"]), None)
        return {"mass": float(mass), "shape": None} if room and mass else None
    if not (tried(edge, mine) or stuck(edge, mine)) and least < edge <= most:
        return {"mass": float(edge), "shape": shape}
    # (three shapes, none can be made any heavier, and tries are left: a sheet part ended so at 1.71 of 2 with one unused, 2026-12-24)
    for mass in [line[0] for line in lines] + [THICKER_BY * max(t["mass"] for t in tries)]:
        if new(mass) and mass <= most:
            return {"mass": float(mass), "shape": None}
    return None


def _listed(words):
    return words[0] if len(words) == 1 else tr("{list} and {last}", list=tjoin(", ", words[:-1]), last=words[-1])


UNSURE_WORDS = {  # shape_study_core's reasons for "not checked" -> what is said of a lighter part that was left for it
    # ({part}: "this shape with 45 g" or "another shape with 45 g"; unsure() keeps what stands behind it)
    "ONCE": tr("{part} could not be checked on a finer mesh"),
    "UNSEEN": tr("{part} has a small inside corner that is still measured too coarsely to rule it out"),
    "COARSE": tr("{part} has a rib too thin for the finest mesh to judge ({thickness} mm)"),
    "RISING": tr("{part} got weaker with every finer mesh"),
    "SHARP": tr("{part} is stressed most at a sharp inside corner of a body you drew, where no mesh settles"),
    "OWN": tr("{part} may be weakest at a sharp inside corner of a body you drew, where no mesh settles"),
    "CUT": tr("{part} may be weakest at a sharp corner that a body to avoid, or the starting shape, cuts into it"),
    "MET": tr("{part} may be weakest at a sharp corner where its skin runs into a round face, where no mesh settles"),
    "UNJUDGED": tr("{part} has a corner of its skin whose stress nobody can judge"),
    "DOUBT": tr("{part} has a corner whose stress no mesh settles (a safety factor between {low} and {high})"),
}


def unsure(found, goal):
    """Why the shared verdict calls a body not checked, for the middle of a sentence (English: it is kept with the tries, and _left_for()
    says it); "" when it does not."""
    state, text = shape_study_core.verdict(found, *asked_of(goal))
    if state != shape_study_core.UNKNOWN:
        return ""
    for kind, words in UNSURE_WORDS.items():  # (its own sentence tells: no second list of what comes first)
        pattern = ".*?".join(re.escape(part) for part in re.split(r"\{\w+\}", getattr(shape_study_core, kind)))
        if re.fullmatch(pattern, text, re.S):
            return words[len("{part} "):].format(thickness=found.get("coarse"), low=shape_study_core.shown(found["safety"], asked_of(goal)[0]), high=fmt(found.get("surely"), 3))  # stays-english (saved with the outcome, known_words)
    return CLOSE_CALL[len("{part} "):]  # stays-english


CLOSE_CALL = tr("{part} is too close to the limit to rely on")


def _left_for(tried, goal, say, own, named):
    """"this shape with 45 g did not hold": a lighter part that was tried, and why it is not the one. named: those said before it."""
    close = tried.get("doubt") or tried.get("unsure") and (tried.get("found") or 0) >= goal["safety"]
    mass = say(tried["mass"])
    if not close:
        return tr("this shape with {mass} did not hold", mass=mass) if own else tr("another shape with {mass} did not hold", mass=mass)
    part = tr("this shape with {mass}", mass=mass) if own else tr("another shape with {mass}", mass=mass)
    if tried.get("reason") and any(t.get("reason") == tried["reason"] for t in named):
        return tr("the same goes for {part}", part=part)
    if not tried.get("reason"):
        return tr(CLOSE_CALL, part=part)  # no-tr (marked above)
    return known_words("%s %s" % (english(part), english(tried["reason"])))


def no_lighter(goal, tries, best, refused=(), least=0.0, say=None, thinner=True, form=None):
    """Why the lightest part found is a good deal stronger than asked, a sentence, or "" (it is not, or that is not what was asked).
    best: the one of `tries` that is the outcome; form: {"safety", "mass", "movement"} of its editable form, when that is the body that
    holds. say(kg): a weight in words."""
    if form:
        tries, best = [t for t in tries if t is not best], dict(best, good=True, unsure=False, found=form["safety"], mass=form["mass"], moved=form.get("movement"))
    if goal["goal"] != LIGHT or not best.get("good") or not best.get("found") or not best.get("mass"):
        return ""
    if near_aim(goal, best, ENOUGH) >= 1.0 or goal.get("movement") and best.get("moved") and best["moved"] * ENOUGH >= goal["movement"]:
        return ""
    say = say or (lambda kg: "%s g" % fmt(1e3 * kg, 3))
    floor, why, named, lighter = False, [], [], [t for t in tries if not t["good"] and t["mass"] and t["mass"] < best["mass"]]
    mine = [t for t in tries if t.get("shape") == best.get("shape")] or [best]
    for own in (True, False):  # (this shape's own reasons first)
        next_ = max((t for t in lighter if (t.get("shape") == best.get("shape")) == own), key=lambda t: t["mass"], default=None)
        if next_ is not None:
            why.append(_left_for(next_, goal, say, own, named))
            named.append(next_)
        elif own:
            floor = any(t.get("floor") for t in mine)
            if floor:
                why.append(tr("this shape gets no lighter at this Detail"))
        elif floor:  # (what is true of other shapes, once this one is at its end)
            others = [t for t in tries if t.get("shape") != best.get("shape") and (t.get("searched") or t["mass"]) < best["mass"]]
            why.append(tr("another shape searched with less came out heavier") if others else tr("no other shape was searched with less"))
    last = min((t for t in lighter if t.get("reason")), key=lambda t: t["mass"], default=None)  # (the lightest that nobody found too weak)
    if last is not None and not any(last is t for t in named):
        why.append(_left_for(last, goal, say, last.get("shape") == best.get("shape"), named))
    held = min((t for t in tries if t["good"] and not t.get("met", True) and t["mass"] and t["mass"] < WORTH * best["mass"]), key=lambda t: t["mass"], default=None)
    if held is not None:
        why.append(tr("one with {mass} held but is not what was asked ({reason})", mass=say(held["mass"]), reason=known_words(held["missed"])) if held.get("missed") else
                   tr("one with {mass} held but is not what was asked", mass=say(held["mass"])))
    if not thinner:
        why.append(tr("thinner ribs would go under the thinnest wall you asked for"))
    if any(t["mass"] < best["mass"] for t in refused):
        why.append(tr("lighter ones did not come out sound"))
    if used(tries, refused) >= TRIES:
        why.append(trn(
            "all {n} weight one part may try was used",
            "all {n} weights one part may try were used",
            TRIES,
        ))
    if not why:
        why.append(tr("almost all of it is what you keep") if best["mass"] < 1.1 * least else tr("no lighter one was found"))
    why = _listed(why)
    found, wanted = fmt(best["found"], 3), fmt(goal["safety"], 3)
    return (tr("The editable form is stronger than asked, a safety factor of {safety} for {wanted}: {reasons}.", safety=found, wanted=wanted, reasons=why) if form else
            tr("It is stronger than asked, a safety factor of {safety} for {wanted}: {reasons}.", safety=found, wanted=wanted, reasons=why))


def no_stronger(goal, tries, refused=(), most=float("inf")):
    """Why no heavier body was made of a part that is below what was asked, a sentence, or "" (its weight was typed)."""
    if goal["goal"] != LIGHT and goal.get("mass") or not tries:
        return ""
    checked, failed, heavy = len(tries), len(refused), max(t["mass"] or 0.0 for t in tries)
    count = trn("{n} body was checked", "{n} bodies were checked", checked)
    if failed:
        count = tjoin(", ", [count, tr("{count} more did not come out sound", count=failed)])
    if used(tries, refused) >= TRIES:
        return tr("All {tries} tries are used up: {checked}.", tries=TRIES, checked=count)
    if heavy * THICKER_BY > most:
        return tr("The space has no room for much more than that ({checked}).", checked=count)
    return tr("The shapes that were found cannot be made any heavier, and no other weight was left to try ({checked}).", checked=count)


def short_words(words):
    """The optimizer's progress for one line of a list: "Try 1, 31.0 % of the material: Round 53: 31.0 % of ..." says how
    much twice."""
    head, mark, tail = english(words or "").partition(": Round ")
    if not mark:
        return known_words(words)
    number, one = tail.partition(":")[0], re.fullmatch(r"Try (\d+), (\S+) % of the material", head)
    if one:
        return tr("Try {number}, {share} % of the material, round {round}", number=one.group(1), share=one.group(2), round=number)
    return tr("{doing}, round {number}", doing=known_words(head), number=number)


def good(goal, found):
    """Whether the real study's answer {"safety", "movement"} keeps what the objective asks."""
    return shape_study_core.verdict(found, *asked_of(goal))[0] == shape_study_core.GOOD


def asked_of(goal):
    """(safety factor, movement in mm or 0) the finished body has to keep."""
    return goal.get("safety", 1.0), goal.get("movement") or 0.0


# -- how well a body can be made, measured on its surface ------------------------------------------
def _sides(points, triangles):
    """(area, unit normal, middle) of each triangle."""
    p = np.asarray(points, float)[np.asarray(triangles, np.int64)]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    size = np.linalg.norm(n, axis=1)
    return 0.5 * size, n / np.maximum(size, 1e-300)[:, None], p.mean(axis=1)


def volume(points, triangles):
    p = np.asarray(points, float)[np.asarray(triangles, np.int64)]
    return float(np.einsum("ij,ij->i", p[:, 0], np.cross(p[:, 1], p[:, 2])).sum() / 6.0)


def _in_the_way(points, triangles, mouth, out, radius):
    """Whether a rod of that radius, pushed out of a hole's mouth, runs into the surface somewhere."""
    out = np.asarray(out, float) / np.linalg.norm(out)
    side = np.cross(out, (1.0, 0.0, 0.0) if abs(out[0]) < 0.9 else (0.0, 1.0, 0.0))
    side /= np.linalg.norm(side)
    turn = np.stack([side, np.cross(out, side)], axis=1)
    p = np.asarray(points, float) - np.asarray(mouth, float)
    flat, high = p @ turn, p @ out
    t = np.asarray(triangles, np.int64)
    t = t[high[t].max(axis=1) > 0.05 * radius]
    a, b, c = (flat[t[:, i]] for i in range(3))

    def cross(u, v):
        return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]

    whole = cross(b - a, c - a)
    some = np.abs(whole) > 1e-12
    a, b, c, whole, h = a[some], b[some], c[some], whole[some], high[t[some]]
    for spot in [np.zeros(2)] + [0.9 * radius * np.array([math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)]) for k in range(8)]:
        u, v = cross(spot - a, c - a) / whole, cross(b - a, spot - a) / whole
        inside = (u >= 0) & (v >= 0) & (u + v <= 1)
        if (inside & (h[:, 0] + u * (h[:, 1] - h[:, 0]) + v * (h[:, 2] - h[:, 0]) > 0.05 * radius)).any():
            return True
    return False


def shut_holes(points, triangles, kept, bores):
    """The names of the kept bodies with a hole that nothing gets into straight any more: new material stands before each of its mouths.
    kept: [(points, triangles)]; bores: [(the body's name, radius, [(mouth, which way it opens)])]. What the kept bodies shut
    themselves the person drew."""
    out = []
    for label, radius, mouths in bores:
        free = [(at, way) for at, way in mouths if not any(_in_the_way(p, t, at, way, radius) for p, t in kept)]
        if free and all(_in_the_way(points, triangles, at, way, radius) for at, way in free) and label not in out:
            out.append(label)
    return out


def _kept(points, triangles, bad, kept):
    """bool for each triangle: a bad one that lies on a body that is kept. kept: [(points, triangles)]."""
    out = np.zeros(len(bad), bool)
    rows = np.nonzero(bad)[0]
    if not kept or not len(rows):
        return out
    from . import mesh_distance_core

    middle = _sides(points, np.asarray(triangles, np.int64)[rows])[2]
    faces = np.concatenate([np.asarray(p, float)[np.asarray(t, np.int64)] for p, t in kept])
    near = 2e-3 * float(np.ptp(np.asarray(points, float), axis=0).max())  # (a round face's own flat pieces)
    out[rows] = mesh_distance_core.Surface(faces, near)._closest_of(middle)[1]
    return out


def overhang(points, triangles, up, angle, flat=None):
    """The share of the surface (0..1) whose underside lies flatter than `angle` degrees above the plate, so that a
    printer has to support it, and its area in mm2. What stands on the plate itself needs none."""
    bad, area = _hanging(points, triangles, up, angle, flat)
    return float(area[bad].sum() / max(float(area.sum()), 1e-300)), float(area[bad].sum())


def _hanging(points, triangles, up, angle, flat=None):
    up = np.asarray(SIDE_VECTORS.get(up, up), float)
    up = up / np.linalg.norm(up)
    area, normal, middle = _sides(points, triangles)
    if not area.sum() > 0:
        return np.zeros(len(area), bool), area
    height = np.asarray(points, float) @ up
    low = height.min()
    flat = flat if flat is not None else 1e-3 * max(height.max() - low, 1e-9) + 1e-6
    on_plate = np.asarray(points, float)[np.asarray(triangles, np.int64)] @ up - low
    on_plate = (on_plate < flat).all(axis=1)
    # half a degree of grace: a wall drawn at exactly the angle stands
    steep = -(normal @ up) > math.cos(math.radians(max(angle - 0.5, 0.0)))
    return steep & ~on_plate if angle > 0 else np.zeros(len(area), bool), area


def _height_field(points, triangles, axis, sign, origin, step, count):
    """How far material reaches towards the tool on a square grid across `axis`: (nu, nv) heights along sign*axis,
    -inf where there is none. Every triangle is sampled finer than the grid."""
    u, v = [a for a in range(3) if a != axis]
    p = np.asarray(points, float)[np.asarray(triangles, np.int64)]
    field = np.full(count, -np.inf)
    longest = np.sqrt(((p - np.roll(p, 1, axis=1)) ** 2).sum(axis=2)).max(axis=1)
    parts = np.maximum(np.ceil(longest / (0.7 * step)).astype(int), 1)
    for n in np.unique(np.minimum(parts, 400)):
        rows = np.nonzero(np.minimum(parts, 400) == n)[0]
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
        keep = i + j <= n
        a, b = i[keep] / n, j[keep] / n
        for chunk in np.array_split(rows, max(1, int(len(rows) * len(a) / 2e6) + 1)):
            q = p[chunk]
            at = q[:, None, 0] * (1 - a - b)[None, :, None] + q[:, None, 1] * a[None, :, None] + q[:, None, 2] * b[None, :, None]
            at = at.reshape(-1, 3)
            cu = np.clip(((at[:, u] - origin[0]) / step).astype(int), 0, count[0] - 1)
            cv = np.clip(((at[:, v] - origin[1]) / step).astype(int), 0, count[1] - 1)
            np.maximum.at(field, (cu, cv), sign * at[:, axis])
    return field


def mill_misses(points, triangles, ways, tool, depth=None, step=None):
    bad, area = mill_unreached(points, triangles, ways, tool, depth, step)
    return float(area[bad].sum() / max(float(area.sum()), 1e-300)), float(area[bad].sum())


def mill_unreached(points, triangles, ways, tool, depth=None, step=None):
    """The share of the surface (0..1) that a round flat-ended cutter of diameter `tool` cannot reach coming from any of
    the `ways` ("+z" = it stands above and goes down), and its area in mm2. depth: how far the cutter reaches into the
    part, or None. A height field per direction: what is left standing is its closing with the cutter's disc."""
    from scipy import ndimage

    points = np.asarray(points, float)
    area, normal, middle = _sides(points, triangles)
    total = float(area.sum())
    if not total > 0:
        return np.zeros(len(area), bool), area
    low, high = points.min(axis=0), points.max(axis=0)
    size = high - low
    step = step or max(float(size.max()) / 220.0, 1e-6)
    if tool:
        step = min(step, tool / 6.0) if tool / 6.0 > float(size.max()) / 500.0 else step
    reached = np.zeros(len(area), bool)
    # (a face along the tool's way is cut by its flank: judged from just outside the surface)
    outside = middle + normal * step * 1.05
    for way in ways:
        d = np.asarray(SIDE_VECTORS.get(way, way), float)
        axis = int(np.argmax(np.abs(d)))
        sign = 1.0 if d[axis] > 0 else -1.0
        u, v = [a for a in range(3) if a != axis]
        radius = 0.5 * float(tool or 0.0)
        pad = int(math.ceil(radius / step)) + 2
        origin = (low[u] - pad * step, low[v] - pad * step)
        count = tuple(int(math.ceil((high[a] - low[a]) / step)) + 2 * pad + 1 for a in (u, v))
        field = _height_field(points, triangles, axis, sign, origin, step, count)
        floor = float((sign * points[:, axis]).min())
        field = np.where(np.isfinite(field), field, floor)
        r = int(round(radius / step))
        if r >= 1:
            i, j = np.mgrid[-r : r + 1, -r : r + 1]
            disc = i * i + j * j <= (radius / step) ** 2 + 1e-9
            tip = ndimage.grey_dilation(field, footprint=disc, mode="nearest")
            left = ndimage.grey_erosion(tip, footprint=disc, mode="nearest")
        else:
            left = field
        top = float((sign * points[:, axis]).max())
        if depth:
            left = np.maximum(left, top - depth)
        cu = np.clip(((outside[:, u] - origin[0]) / step).astype(int), 0, count[0] - 1)
        cv = np.clip(((outside[:, v] - origin[1]) / step).astype(int), 0, count[1] - 1)
        # the lowest of the neighbour columns: a sloping wall's own column is a step higher
        near = ndimage.minimum_filter(left, size=3, mode="nearest")
        reached |= sign * outside[:, axis] >= near[cu, cv] - 0.5 * step
    # the stock's own outside is there before a cutter comes: a face that lies on the part's box needs no cutting
    for axis in range(3):
        for end, out in ((low[axis], -1.0), (high[axis], 1.0)):
            reached |= (np.abs(middle[:, axis] - end) < 1e-3 * max(size.max(), 1e-9)) & (normal[:, axis] * out > 0.999)
    return ~reached, area


LEVEL = 0.01  # of its height: a flat place this near to the end of a cut part counts as its end


def cut_misses(points, triangles, along, grace=3.0):
    """The share of the surface that is neither a side wall along the cut nor one of its two flat ends, and its area."""
    bad, area = _not_along(points, triangles, along, grace)
    return float(area[bad].sum() / max(float(area.sum()), 1e-300)), float(area[bad].sum())


def _not_along(points, triangles, along, grace=3.0):
    axis = AXES.index(along) if along in AXES else int(np.argmax(np.abs(np.asarray(along, float))))
    area, normal, _middle = _sides(points, triangles)
    lean = np.degrees(np.arccos(np.clip(np.abs(normal[:, axis]), 0.0, 1.0)))
    # (a flat place between the two ends of the part is a step or a pocket's floor: no cut right through leaves one)
    low, high = np.asarray(points, float)[:, axis].min(), np.asarray(points, float)[:, axis].max()
    inside = np.minimum(_middle[:, axis] - low, high - _middle[:, axis]) > LEVEL * max(high - low, 1e-9)
    return (lean > grace) & (lean < 90.0 - grace) | (lean <= grace) & inside, area


EASY = 0.03  # printing: up to this share of the surface nobody minds
HARD = 0.12  # more than this: not a part for this way of making without help
REACHED = 0.01  # milling and cutting: no supports help there, so more than what the measuring misses is a fault


# what is said when only the kept bodies are in the way: what grew is fine, the part as a whole is not
_ALONE = {
    PRINT: tr("What was added prints without supports."),
    MILL: tr("The cutter reaches all that was added."),
    CUT: tr("What was added has one outline all through."),
}
_OWN = {
    PRINT: tr("The bodies you keep need supports: {share} % of the surface."),
    MILL: tr("The bodies you keep have places it cannot reach: {share} % of the surface."),
    CUT: tr("The bodies you keep have steps or slopes that a cut leaves out: {share} % of the surface."),
}


def makeability(points, triangles, making, kept=()):
    """{"share", "area", "level" 0 good / 1 with some help / 2 not this way, "words", "kept"} measured on the finished body.
    kept: [(points, triangles)] of the kept bodies: what is wrong there the person drew so; it is counted apart ("kept": its share)."""
    way = making["way"]
    if way == FREE:
        return {"share": 0.0, "area": 0.0, "level": 0, "kept": 0.0, "words": tr("Any shape was allowed: check yourself how to make it.")}
    if way == PRINT:
        bad, area = _hanging(points, triangles, making["up"], making["angle"])
        what = tr("{share} % of its surface hangs over flatter than {angle} degrees and needs supports.")
        values = {"angle": fmt(making["angle"])}
        none = tr("It prints without supports.")
    elif way == MILL:
        bad, area = mill_unreached(points, triangles, making["ways"], making["tool"], making.get("depth"))
        what = tr("{share} % of its surface cannot be reached by a {diameter} mm cutter from {directions}.")
        values = {"diameter": fmt(making["tool"]), "directions": ", ".join(SIDE_WORDS[w] for w in making["ways"])}
        none = tr("The cutter reaches everything.")
    else:
        bad, area = _not_along(points, triangles, making["along"])
        what = tr("{share} % of its surface does not follow the cut along {axis}.")
        values = {"axis": making["along"].upper()}
        none = tr("One outline all through.")
    yours = _kept(points, triangles, bad, kept)
    if way == CUT and (bad & ~yours).any():
        what = tr("{share} % of its surface is neither a wall along {axis} nor one of the sheet's two flat sides.")
    total = max(float(area.sum()), 1e-300)
    share, own = float(area[bad & ~yours].sum() / total), float(area[yours].sum() / total)
    level = (0 if share <= EASY else 1 if share <= HARD else 2) if way == PRINT else 0 if share <= REACHED else 2
    words = none if share < 0.002 else tr(what, share=fmt(100.0 * share, 2), **values)  # no-tr (marked above)
    if own >= 0.002:
        if words == none:
            words = _ALONE[way]
        words = tjoin(" ", [words, tr(_OWN[way], share=fmt(100.0 * own, 2))])  # no-tr (marked above)
    return {"share": share, "area": float(area[bad & ~yours].sum()), "level": level, "kept": own, "words": words}


# -- an outcome's state, and which one to take -----------------------------------------------------
# (UNCHECKED: the check left it open, state_text says how; CANCELLED is also a form's "broke")
MEETS, UNMADE, BELOW, UNCHECKED, FAILED, CANCELLED = "meets", "unmade", "below", "unchecked", "failed", "cancelled"
STATES = {
    MEETS: tr("Meets the limits"),
    UNMADE: tr("Strong enough, but not as asked"),  # (the way of making, or the thinnest wall: state_text says which)
    BELOW: tr("Below the limits"),
    UNCHECKED: tr("Not checked"),
    FAILED: tr("Failed"),
    CANCELLED: tr("Cancelled"),
}


_NOT_SO = {
    PRINT: tr("Strong enough, but printed like this it needs many supports"),
    MILL: tr("Strong enough, but cannot be milled like this"),
    CUT: tr("Strong enough, but cannot be cut like this"),
}


def status(row):
    """An outcome's state in the lists: what the check found stays to be seen when it is out of date."""
    if not row.get("stale"):
        return state_text(row)
    return tr("Out of date") if row["state"] == MEETS else tr("{state}, out of date", state=state_text(row))


def state_text(row):
    """An outcome's state for the person."""
    if row["state"] == UNMADE and row["make"]["level"] == 2:
        return _NOT_SO.get(row["making"]["way"], STATES[UNMADE])
    return row["state"] == UNCHECKED and close_words(row.get("why")) or STATES[row["state"]]


CLOSE_TO = tr("Close to the limit")


def close_words(why):
    """What a body is called whose check has an answer that is not settled, "Close to the limit: between 1.95 and 2.34", or "": the check has
    none (cancelled, no memory, a rib or a corner too small for its mesh: "Not checked"). why: the shared check's sentence, which says it."""
    found = _close(why)
    if found is None:
        return ""
    return tr("Close to the limit: between {low} and {high}", low=found[0], high=found[1]) if found else CLOSE_TO


def _close(why):
    """Between which two safety factors, () where the sentence names none, or None: it is not that kind of sentence."""
    why = english(why or "")
    if not why.startswith(CLOSE_TO) or shape_study_core.NOT_FINER in why:
        return None
    between = re.search(r"somewhere between (\S+) and (\S+), wanted", why)
    return between.groups() if between else ()


_ASIDE = {  # STATES and _NOT_SO in the middle of a sentence
    MEETS: tr("meets the limits"),
    UNMADE: tr("strong enough, but not as asked"),
    BELOW: tr("below the limits"),
    UNCHECKED: tr("not checked"),
    FAILED: tr("failed"),
    CANCELLED: tr("cancelled"),
    PRINT: tr("strong enough, but printed like this it needs many supports"),
    MILL: tr("strong enough, but cannot be milled like this"),
    CUT: tr("strong enough, but cannot be cut like this"),
}


def _aside(row):
    """state_text for the middle of a sentence."""
    if row["state"] == UNMADE and row["make"]["level"] == 2:
        return _ASIDE.get(row["making"]["way"], _ASIDE[UNMADE])
    found = _close(row.get("why")) if row["state"] == UNCHECKED else None
    if found is None:
        return _ASIDE[row["state"]]
    return tr("close to the limit, between {low} and {high}", low=found[0], high=found[1]) if found else tr("close to the limit")


def fmt(value, digits=4):
    """A number as people write it: 12.5, 0.0032, 1200."""
    if value is None:
        return "-"
    value = float(value)
    if value == 0:
        return "0"
    if not math.isfinite(value):
        return tr("no limit")
    places = max(0, digits - 1 - int(math.floor(math.log10(abs(value)))))
    text = "%.*f" % (min(places, 9), value)
    return text.rstrip("0").rstrip(".") if "." in text else text


def filtered(rows, ways=None, materials=None, meets=False):
    """The outcomes of these ways of making and materials (None: all), and only the ones that meet the limits."""
    out = []
    for row in rows:
        if ways is not None and row["making"]["way"] not in ways:
            continue
        if materials is not None and row["material"] not in materials:
            continue
        if meets and row["state"] != MEETS and taken(row) is None:
            continue
        out.append(row)
    return out


def all_hidden(every, asked):
    """Why nothing is left of the outcomes `every`. asked: the ones of the ways of making and materials that were asked for, before the ones
    that miss the limits were hidden."""
    if not every:
        return tr("There is no outcome yet: Generate makes them.")
    if not asked:
        return tr("None of the {count} outcomes is of this way of making and this material.", count="%d" % (len(every)),) if len(every) > 1 else tr("The only outcome is of another way of making or another material.")
    if len(asked) == 1:
        return tr("The only outcome of these does not meet what is asked today, so it is hidden.")
    return trn(
        "This {n} outcome does not meet what is asked today, so it is hidden.",
        "None of these {n} outcomes meets what is asked today, so all {n} are hidden.",
        len(asked),
    )


def ranked(rows):
    """The outcomes that may be recommended, best first: one of their bodies met the limits when it was checked, and they are not out of
    date (taken). Easier to make comes before lighter (stiffer, for the stiffest part)."""
    able = [r for r in rows if taken(r) is not None]

    def key(row):
        row = taken(row)
        first = row["mass"] if row["goal"]["goal"] == LIGHT else row["movement"]
        return (row["make"]["level"], 0 if row["goal"]["goal"] == LIGHT else 1, first if first is not None else math.inf)

    return sorted(able, key=key)


def ordered(rows):
    """All of them: those that may be recommended, best first, then the others as they are."""
    best = ranked(rows)
    return best + [r for r in rows if not any(r is b for b in best)]


def _freer(rows, say_mass):
    """[a sentence for each part of any shape that came out heavier than one made for a printer or a cutter with the same limits]. No
    printer or cutter held it back, so that is the search's doing."""
    out = []
    for row in rows:
        if row["making"]["way"] == FREE and row["goal"]["goal"] == LIGHT:
            other = min((r for r in rows if r["making"]["way"] != FREE and r["goal"] == row["goal"] and r["material"] == row["material"]),
                        key=lambda r: r["mass"], default=None)
            if other is not None and row["mass"] > 1.02 * other["mass"]:
                out.append(tr("{title} had no printer or cutter to suit and still came out {percent} % heavier than {other} ({mass} and {other_mass}): its search had less luck, "
                              "so it does not show how light such a part can be.",
                              title=row["title"], percent=fmt(100 * (row["mass"] / other["mass"] - 1), 2), other=other["title"], mass=say_mass(row["mass"]), other_mass=say_mass(other["mass"])))
    return out


def reasons(rows, say_mass=None, say_length=None):
    """(the recommended outcome or None, why in words)."""
    say_mass = say_mass or (lambda kg: "%s g" % fmt(1000.0 * kg, 3))
    say_length = say_length or (lambda mm: "%s mm" % fmt(mm, 3))
    best = [taken(r) for r in ranked(rows)]  # (what is said is about the body to take, the solid or the form)
    checked = [r for r in rows if r["state"] in (MEETS, BELOW)]
    if not best:
        if not rows:
            return None, tr("There is no outcome yet: Generate makes them.")
        if any(r.get("stale") for r in rows):
            return None, tr("The study was changed since these outcomes were made: Generate again.")
        unmade = [r for r in rows if r["state"] == UNMADE]
        if unmade:
            words = [tr("None is recommended.")] + [tfmt("{title}: {reason}", title=r["title"], reason=r["why"]) for r in unmade[:3]]
            if any(r["make"]["level"] == 2 for r in unmade):
                words.append(tr("More tool directions, another build direction or another way of making may do it."))
            return None, tjoin(" ", words)
        if checked:
            return None, (
                tr("None is recommended: no outcome kept the limits when it was checked with a Static Stress study. "
                "A stronger material, more room or a lower safety factor helps.")
            )
        if any(r.get("safety") is not None for r in rows):
            return None, tjoin(" ", [
                tr("None is recommended: too close to the limit for the check to settle whether they hold.") if any(state_text(r).startswith(CLOSE_TO) for r in rows) else
                tr("None is recommended: the check could not settle whether these outcomes hold."),
                tr("A bit more weight helps (a higher safety factor or a larger target mass), or another Detail.")])
        return None, tr("None is recommended: no outcome could be checked.")
    row = best[0]
    light = row["goal"]["goal"] == LIGHT
    same = [r for r in best if r["goal"]["goal"] == row["goal"]["goal"]]
    title, mass = row["title"], say_mass(row["mass"])
    heavy = max([r["mass"] for r in same[1:]], default=0.0) if light else 0.0
    percent = fmt(100 * (1 - row["mass"] / heavy), 2) if heavy > row["mass"] * 1.02 else ""
    if not light:
        words = [tr("{title}: it gives way the least, {movement}, at {mass}.", title=title, movement=say_length(row["movement"]), mass=mass)]
    elif len(best) == 1:
        words = [tr("{title}: the only one that keeps the limits at {mass}.", title=title, mass=mass)]
    elif len(same) == 1:
        words = [tr("{title}: the only one made to be light that keeps the limits at {mass}.", title=title, mass=mass)]
    elif row["mass"] <= min(r["mass"] for r in same):
        words = [tr("{title}: the lightest of these at {mass} (up to {percent} % less than the others that hold).", title=title, mass=mass, percent=percent) if percent else
                 tr("{title}: the lightest of these at {mass}.", title=title, mass=mass)]
    else:
        words = [tr("{title}: light at {mass} (up to {percent} % less than the others that hold).", title=title, mass=mass, percent=percent) if percent else
                 tr("{title}: light at {mass}.", title=title, mass=mass)]
    if row.get("safety"):
        safety = fmt(row["safety"], 3)
        words.append(tr("The Static Stress check found a safety factor of {safety} ({wanted} asked).", safety=safety, wanted=fmt(row["goal"]["safety"], 3)) if light else
                     tr("The Static Stress check found a safety factor of {safety}.", safety=safety))
    words.append(row["make"]["words"])
    if row["whole"].get("form"):
        other, open_ = form_state(row["whole"]) if row["take"] == SOLID else (row["whole"]["state"], "")
        if row["take"] == FORM:
            words.append(tr("Take the editable form, not the solid body: that one is {state}.", state=_aside(row["whole"])))
        elif other == MEETS:
            words.append(tr("Take the solid body; its editable form holds too, with a safety factor of {safety}.", safety=safety_text(dict(row["form"], goal=row["goal"]))))
        else:
            words.append(tr("Take the solid body: its editable form is {state}.", state=_aside(dict(row, state=other, why=open_, make=row["form"].get("make") or row["make"]))))
    lighter = [r for r in rows if r is not row["whole"] and not r.get("stale") and r["state"] in (MEETS, UNMADE) and r["mass"] and light
               and r["mass"] < row["mass"] and r["make"]["level"] > row["make"]["level"]]
    if lighter:
        words.append(tr("{title} is lighter but harder to make.", title=lighter[0]["title"]))
    return row["whole"], tjoin(" ", words + _freer(best, say_mass))


# -- a mesh in the design file ---------------------------------------------------------------------
GRAIN = 1e-4  # mm


def pack(points, triangles):
    """A mesh as text: points on a 0.0001 mm raster (no part is measured finer), differences, compressed."""
    p = np.asarray(points, float).reshape(-1, 3)
    t = np.asarray(triangles, np.int64).reshape(-1, 3)
    if not len(t):
        raise GenerativeError(tr("The body is empty."))
    order = np.lexsort(np.round((p - p.min(axis=0)) / max(np.ptp(p, axis=0).max() / 128.0, 1e-9)).astype(np.int64).T)
    place = np.empty(len(p), np.int64)
    place[order] = np.arange(len(p))
    p, t = p[order], place[t]
    t = t[np.argsort(t.min(axis=1), kind="stable")]
    whole = np.round(p / GRAIN).astype(np.int64)
    first = whole[0]
    dp = np.diff(whole, axis=0, prepend=first[None]).astype(np.int32)
    dt = np.stack([np.diff(t[:, 0], prepend=0), t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]]).astype(np.int32)
    raw = b"".join(_planes(a) for a in (dp.T.reshape(-1), dt.reshape(-1)))
    head = json.dumps({"p": len(p), "t": len(t), "o": first.tolist()}).encode()
    return "1:" + base64.b64encode(zlib.compress(head + b"\n" + raw, 6)).decode()


def _planes(values):
    """32-bit numbers with their bytes sorted by place: small numbers compress to a third."""
    v = values.astype("<i4")
    v = ((v << 1) ^ (v >> 31)).astype("<u4")  # (a small negative number is small too)
    return v.view(np.uint8).reshape(-1, 4).T.tobytes()


def _numbers(raw, count):
    v = np.frombuffer(raw, np.uint8).reshape(4, count).T.copy().view("<u4").reshape(-1).astype(np.int64)
    return (v >> 1) ^ -(v & 1)


def unpack(text):
    """(points, triangles) of `pack`'s text; GenerativeError when it is damaged."""
    try:
        kind, _, data = text.partition(":")
        if kind != "1":
            raise ValueError("format %s" % kind[:8])  # no-tr
        head, _, raw = zlib.decompress(base64.b64decode(data)).partition(b"\n")
        head = json.loads(head)
        np_, nt = int(head["p"]), int(head["t"])
        points = np.cumsum(_numbers(raw[: 12 * np_], 3 * np_).reshape(3, -1).T, axis=0) + np.array(head["o"])
        t = _numbers(raw[12 * np_ :], 3 * nt).reshape(3, -1)
        a = np.cumsum(t[0])
        triangles = np.stack([a, a + t[1], a + t[2]], axis=1)
        if triangles.min() < 0 or triangles.max() >= np_:
            raise ValueError("a corner that is not there")  # no-tr
        return points * GRAIN, triangles
    except Exception as exc:
        raise GenerativeError(tr("This outcome's shape cannot be read from the file ({error}): generate it again.", error=exc))
