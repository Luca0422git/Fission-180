# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the simulate tools (simulate_actions.py) do for the studies that are followed step by step
(simulation_nonlinear_core.STEPPED): Nonlinear Static Stress, and the event studies, whose bodies move and
meet (simulation_motion_core.MOVING). Their curves, how a body behaves (its material, or rigid), which
bodies can meet, and their results: moments of one movement, each with its numbers, the force every
constraint needs, and how far it could be followed."""

from ... import simulation_core as core
from ... import simulation_motion as moves
from ... import simulation_motion_core as motion
from ... import simulation_nonlinear as steps
from ... import simulation_nonlinear_core as nl
from ... import simulation_studies_core as rules
from .. import workspaces_core as wc
from ..executor import UserError

ONLY_EQUIVALENT = (
    "a study followed step by step keeps only the equivalent strain at every moment (strain) and what "
    "stays of it (plastic_strain), not %s: ask for strain, or for the stresses in that direction"
)
MANY_MOMENTS = 30  # with more, a moment's row leaves out the reactions
MOST_VALUES = 3000  # numbers over time in one answer


def _sim():
    from ... import simulation

    return simulation


def kind_of(study):
    return _sim().study_data(study)["type"]


def is_stepped(study):
    return nl.stepped(kind_of(study))


def is_moving(study):
    """Whether its bodies move and meet (the event studies)."""
    return motion.moving(kind_of(study))


def _title(kind):
    return core.study_type_title(kind)


def studies_named():
    """The step by step types that can be solved, for a refusal."""
    found = [k for k in nl.STEPPED if core.study_type_available(k)] or [nl.NONLINEAR]
    return " and ".join(_title(k) for k in found)


# -- setting up --------------------------------------------------------------------------------------
def refuse_item(study, category, kind):
    """What the solve could not take is refused before it is made."""
    if is_moving(study):
        return  # (simulation_motion_core.refused_item says it, when the item is added)
    if core.kind_info(category, kind).get("family") == motion.MOTION:
        raise UserError(
            "%s; %s is a %s study: use kind displacement in a static_stress or nonlinear_static one."
            % (
                (motion.FOR_MOVING % core.kind_info(category, kind)["title"]).rstrip("."),
                study.Label,
                _title(kind_of(study)),
            )
        )
    if category == "constraint" and kind in steps.LEFT_OUT and is_stepped(study):
        raise UserError(
            "A %s cannot be in a %s study yet: it keeps the directions of the start, which is wrong once "
            "parts turn. Hold the parts by contacts (study_settings contacts) or bond them."
            % (core.kind_info(category, kind)["title"], _title(kind_of(study)))
        )


def refuse_speed(study, opts):
    if kind_of(study) == motion.QUASI and opts.get("by") == "velocity":
        raise UserError(motion.ONLY_STEPS)


def curve(study, category, kind, asked):
    """The points of an item's own curve from the tool's `curve`: None to follow the study's."""
    if not is_stepped(study):
        raise UserError(
            "curve is for %s studies; %s is a %s study: its loads are simply on."
            % (studies_named(), study.Label, _title(kind_of(study)))
        )
    info = core.kind_info(category, kind)
    if not takes_curve(category, kind):
        raise UserError(
            "curve is for a load or a prescribed movement: a %s %s."
            % (info["title"], "only holds" if category == "constraint" else "has no size to change")
        )
    if is_moving(study):
        return _moving_curve(study, asked)
    if info.get("family") == "global":
        raise UserError(
            "A %s follows the study's own curve, as gravity does: study_settings load_curve sets it."
            % info["title"]
        )
    if asked is None or asked == "study":
        return None
    end = steps.end_of(study)
    if isinstance(asked, str):
        return [[t * end, share] for t, share in nl.curve_points(asked)]
    wrong = nl.curve_problem(asked, end)
    if wrong:
        raise UserError("curve: %s" % wrong)
    return asked


def takes_curve(category, kind):
    """Whether an item can come on along a curve of its own."""
    if category == "constraint":
        return kind == "displacement" or core.kind_info(category, kind).get("family") == motion.MOTION
    return category == "load"


THERE_AND_BACK = ((0.0, 0.0), (1.0, 1.0), (2.0, 0.0))  # a Quasi-Static "unload": on in step 1, back in step 2


def _moving_curve(study, asked):
    """An item's curve in an event study: over steps (step 1 ends at 1) or over its time (s)."""
    kind = kind_of(study)
    if asked is None or asked == "study":
        return None
    end = steps.end_of(study)
    if isinstance(asked, str):
        if kind == motion.QUASI:
            return [list(p) for p in (THERE_AND_BACK if asked == "unload" else nl.RAMP)]
        return [[t * end, share] for t, share in nl.curve_points(asked)]
    wrong = motion.curve_problem(kind, asked, end)
    if wrong:
        raise UserError("curve: %s" % wrong)
    return asked


def curve_row(item):
    """An item's curve for the study's setup ("study": it follows the study's; "ramp" in a Quasi-Static
    study: evenly over step 1, and then it stays)."""
    points = steps.item_curve(item)
    if points:
        return [list(p) for p in points]
    return "ramp" if kind_of(_sim().study_of(item)) == motion.QUASI else "study"


def settings_change(study, args):
    """study_settings' steps and load_curve (or step_intervals and friction) as the study's settings."""
    change = {}
    if "step_intervals" in args:
        change["step_intervals"] = int(args["step_intervals"])
    if "friction" in args:
        change["friction"] = float(args["friction"])
    if "steps" in args:
        change["steps"] = int(args["steps"])
    asked = args.get("load_curve")
    if isinstance(asked, str):
        change["load_curve"] = asked
    elif asked is not None:
        wrong = nl.curve_problem(asked, steps.end_of(study))
        if wrong:
            raise UserError("load_curve: %s" % wrong)
        change.update(load_curve="table", load_table=[[float(t), float(m)] for t, m in asked])
    return change


def refuse_settings(study, args):
    """A setting of the step by step studies that this study has not is refused with the one it has."""
    kind = kind_of(study)
    of_nonlinear = [k for k in ("steps", "load_curve") if k in args]
    of_moving = [k for k in ("friction", "step_intervals") if k in args]
    if of_nonlinear and motion.moving(kind):
        raise UserError(
            "%s is for a Nonlinear Static Stress study. In %s each load and prescribed movement has its own "
            "curve over the steps (edit_study_item curve); step_intervals: how many results a step keeps."
            % (of_nonlinear[0], study.Label)
        )
    if of_nonlinear and kind != nl.NONLINEAR:
        raise UserError(
            "%s is for %s studies; %s is a %s study: its loads are simply on."
            % (of_nonlinear[0], studies_named(), study.Label, _title(kind))
        )
    if of_moving and not motion.moving(kind):
        raise UserError(
            "%s is for the event studies, whose parts move and meet; %s is a %s study%s."
            % (
                of_moving[0],
                study.Label,
                _title(kind),
                ": contacts sets the friction of a pair"
                if of_moving[0] == "friction"
                else (": steps is its setting" if kind == nl.NONLINEAR else ""),
            )
        )
    if "step_intervals" in args and kind != motion.QUASI:
        raise UserError("step_intervals is for a Quasi-Static Event Simulation study.")
    if motion.moving(kind) and "contact_type" in args:
        raise UserError(
            "contact_type is not for a %s study: every two bodies can meet there, with the study's friction. "
            "contacts changes one pair: separation (with a friction of its own), bonded or no_contact."
            % _title(kind)
        )


def settings_row(settings, kind):
    if motion.moving(kind):
        return {"friction": settings["friction"], "step_intervals": settings["step_intervals"]}
    name = settings["load_curve"]
    return {
        "steps": settings["steps"],
        "load_curve": settings["load_table"] if name == "table" else name,
    }


def choice(study, asked):
    """set_study_material's behaviour as simulation_nonlinear.set_choice takes it."""
    if not is_stepped(study):
        raise UserError(
            "behaviour is for %s studies; %s is a %s study: its materials always spring back."
            % (studies_named(), study.Label, _title(kind_of(study)))
        )
    if asked["model"] == RIGID:
        if not is_moving(study):
            raise UserError(
                "A rigid body is for the event studies, whose parts move and meet; %s is a %s study."
                % (study.Label, _title(kind_of(study)))
            )
        return {"model": RIGID}
    out = {"model": asked["model"]}
    numbers = {k: float(v) for k, v in asked.items() if k not in ("model", "table")}
    if numbers:
        out["numbers"] = numbers
    if asked.get("table"):
        out["table"] = asked["table"]
    return out


RIGID = "rigid"


def rigid(study):
    """The study's rigid bodies."""
    names = set(moves.rigid_names(study))
    return [b for b in _sim().study_bodies(study) if b.Name in names]


def set_choice(study, body, asked):
    """choice() kept: rigid, or how its material behaves (then it bends again)."""
    if is_moving(study):
        found = {b.Name: b for b in _sim().study_bodies(study)}
        names = [n for n in moves.rigid_names(study) if n in found and n != body.Name]
        if asked["model"] == RIGID:
            names.append(body.Name)
        moves.set_rigid(study, [found[n] for n in names])
        if asked["model"] == RIGID:
            return
    steps.set_choice(study, body, asked)


def refuse_printed(study):
    if is_stepped(study):
        raise UserError(
            "printed is not for a %s study: it takes solid material only. A Static Stress study "
            "estimates a 3D print." % _title(kind_of(study))
        )


def behaviour_row(study, body):
    """How a body behaves in the study, for a material's answer."""
    if body.Name in moves.rigid_names(study):
        return {
            "model": RIGID,
            "chosen": True,
            "means": "%s is rigid: it moves and turns, but it does not bend and has no stress." % body.Label,
        }
    chosen = steps.choice_of(study, body)
    try:
        made = steps.behaviour_of(study, body)
    except core.SimulationError as exc:
        return {"model": chosen.get("model", "auto"), "problem": str(exc)}
    row = {"model": made["model"], "chosen": bool(chosen)}
    row.update(chosen.get("numbers") or {})
    if made["yield"]:
        row["yield"] = made["yield"]
    if chosen.get("table"):
        row["table"] = chosen["table"]
    row["means"] = made["said"] or "It springs back, however far it is stretched."
    return row


# -- which bodies can meet ----------------------------------------------------------------------------
def pair_choice(study, a, b, kind, friction, penetration):
    """study_settings' contacts row of an event study: the type simulation.set_contact keeps (None: as
    every pair)."""
    if penetration is not None:
        raise UserError("penetration is not for a %s study: leave it out." % _title(kind_of(study)))
    if kind is not None and kind not in motion.ACTING:
        raise UserError(
            "Two bodies of a %s study can be %s (they meet, slide and part), %s (glued) or %s (they pass "
            "through each other); not %s." % ((_title(kind_of(study)),) + motion.ACTING + (kind,))
        )
    if kind == "bonded":
        near = {frozenset((x.Name, y.Name)) for x, y, _k in _sim()._contact_data(study)[0]}
        if frozenset((a.Name, b.Name)) not in near:
            raise UserError(
                "%s and %s do not touch at the start, so they cannot be glued: move them together, or let "
                "them meet (separation)." % (a.Label, b.Label)
            )
    if kind == "separation" and friction is None:
        return None  # (what every pair does, with the study's friction)
    return kind


def pairs(study):
    """Every two bodies of an event study and what happens when they meet."""
    rigid = set(moves.rigid_names(study))
    out = []
    for a, b, opts in moves.pairs(study):
        row = {"bodies": [a.Label, b.Label], "type": opts["type"]}
        if opts["type"] == "separation":
            if a.Name in rigid and b.Name in rigid:
                row.update(type="no_contact", why="both are rigid: rigid bodies pass through each other")
            else:
                row["friction"] = opts["friction"]
        out.append(row)
    return out


# -- the moment an answer is about ------------------------------------------------------------------
def moment(study, case, args, rows):
    """The result set of a load case at the moment `time` asks for (the one shown without it)."""
    sim = _sim()
    if args.get("reaches") is not None:
        raise UserError(
            "reaches is for a temperature over time. study_probe answers every moment of a point "
            "(over_time) in a %s study." % _title(kind_of(study))
        )
    if args.get("time") is None:
        shown = sim.shown_case(study)
        if rules.load_case_of(shown) == case:
            return shown
        return rules.moment_id(rows[-1]["number"], case)
    asked = float(args["time"])
    done = sim.summary(study, case)
    end, reached = done.get("end", 1.0), done.get("reached", 1.0)
    if asked > end * (1 + 1e-9):
        if kind_of(study) == nl.NONLINEAR:
            raise UserError(
                "time is how far through its steps here, from 0 to 1 (0.5: half way), not %s."
                % core.fmt(asked)
            )
        if kind_of(study) == motion.QUASI:
            raise UserError(
                "time counts the steps here: %s has %s (1.5: half way through step 2), not %s."
                % (study.Label, _count(end, "step"), core.fmt(asked))
            )
        raise UserError("%s ends after %s." % (study.Label, _when(study, end)))
    if asked > reached * (1 + 1e-6) and asked > rows[-1]["seconds"] * (1 + 1e-9):
        raise UserError(
            "%s could be followed only to %s: ask for a time up to %s."
            % (study.Label, _when(study, reached), core.fmt(rows[-1]["seconds"]))
        )
    row = min(rows, key=lambda r: abs(r["seconds"] - asked))
    return rules.moment_id(row["number"], case)


def _count(number, word):
    return "%s %s%s" % (core.fmt(number), word, "" if number == 1 else "s")


def _when(study, time):
    """A time of the study in words."""
    if kind_of(study) == nl.NONLINEAR:
        return "%s of the way" % nl.share_text(time)
    if kind_of(study) == motion.QUASI:
        return "step %s" % core.fmt(time, 3)
    from ... import simulation_time_core as time_core

    return time_core.time_text(time)


# -- the results -------------------------------------------------------------------------------------
def result_keys(study, asked, default):
    """The results asked for of a stepped study; raises with a sentence for one it has not."""
    keys = list(asked or default)
    known = rules.result_keys(kind_of(study))
    parts = [k for k in keys if k in STRAINS]
    if parts:
        raise UserError("No result %s: %s." % (", ".join(parts), ONLY_EQUIVALENT % ", ".join(parts)))
    bad = [k for k in keys if k not in known]
    if bad:
        raise UserError("No result %s: the results are %s." % (", ".join(bad), ", ".join(known)))
    return keys


STRAINS = ("strain_1", "strain_3", "exx", "eyy", "ezz", "exy", "eyz", "ezx")
DEFAULT = ("safety", "von_mises", "displacement", "plastic_strain")


def lowest(rows):
    """(lowest safety factor of all the moments, the moment's row); (None, None) without one."""
    found = [r for r in rows if r.get("safety") is not None]
    row = min(found, key=lambda r: r["safety"]) if found else None
    return (row["safety"], row) if row else (None, None)


def verdict(summary, target):
    """What a solve found, in words: the engine's sentences and the lowest safety factor on the way."""
    kind, rows = summary["stepped"], summary["moments"]
    said = nl.sentences(kind, summary)
    low, row = lowest(rows)
    plastic = max((r.get("plastic") or 0.0) for r in rows)
    if low is None:
        said.append("No safety factor: the materials have no strength for its safety basis, or are rubber.")
    elif plastic <= nl.PERMANENT:
        said.append(
            "The lowest safety factor on the way is %s%s (%s): %s %s."
            % (
                core.fmt(low, 3),
                " or more" if low >= core.SAFETY_CAP else "",
                nl.moment_label(kind, row).lower(),
                "meets" if low >= target else "below",
                core.fmt(target, 3),
            )
        )
    else:
        said.append(
            "A safety factor says little once a part yields (it stays close to 1): judge it by the "
            "permanent strain, how far it moves, and what stays with the load off (%s)."
            % ("load_curve unload" if kind == nl.NONLINEAR else "a curve that goes back to 0 in a later step")
        )
    said += _needed(summary)
    doubt = core.linear_doubt(summary.get("mesh"))
    text = " ".join(said)
    return "NOT TO BE TRUSTED YET: %s As it was solved: %s" % (doubt, text) if doubt else text


def _needed(summary):
    """The largest force of what holds and moves the parts, in words: a snap fit's push-in force."""
    if not motion.moving(summary["stepped"]):
        return []
    found = [
        "%s %s N (%s)" % (label, core.fmt(row["largest"], 4), row["at"].lower())
        for label, row in forces(summary["moments"]).items()
    ]
    return ["The largest force it takes: %s." % ", ".join(found)] if found else []


def forces(rows):
    """{constraint: its force over the moments and the largest one}: what it takes to push a part in."""
    out = {}
    for r in rows:
        for label, force in (r.get("reactions") or {}).items():
            size = sum(c * c for c in force) ** 0.5
            row = out.setdefault(label, {"largest": 0.0, "at": r.get("label") or "", "time": r["seconds"],
                                         "xyz": [0.0, 0.0, 0.0]})  # fmt: skip
            if size > row["largest"]:
                row.update(largest=size, at=r.get("label") or "", time=r["seconds"], xyz=list(force))
    for label, row in out.items():
        row["over_the_moments"] = [
            wc.sig(sum(c * c for c in (r.get("reactions") or {}).get(label, (0.0,))) ** 0.5) for r in rows
        ]
        row.update(largest=wc.sig(row["largest"]), time=wc.sig(row["time"]), xyz=[wc.sig(c) for c in row["xyz"]])
    return out


def moment_rows(rows, share=True):
    """The moments for an answer. share: with how much of the load is on (one curve for all of it)."""
    out = []
    for r in rows:
        row = {
            "time": wc.sig(r["seconds"]),
            "is": r.get("label") or "",
            "displacement": wc.sig(r["displacement"]),
            "von_mises": wc.sig(r["von_mises"]),
            "plastic_strain": wc.sig(r.get("plastic") or 0.0),
        }
        if share:
            row["share"] = wc.sig(r["share"], 4)
        if r.get("safety") is not None:
            row["safety"] = wc.sig(r["safety"], 4)
        if len(rows) <= MANY_MOMENTS and r.get("reactions"):
            row["reactions"] = {
                label: [wc.sig(c) for c in force] for label, force in r["reactions"].items()
            }
        out.append(row)
    return out


TIMES = {
    nl.NONLINEAR: "0 to 1 of the way through the steps",
    nl.QUASI: "steps (1.5: half way through step 2)",
    nl.EVENT: "s",
}


def answer(study, case, summary, results, target):
    """study_results of a stepped study."""
    sim, rows = _sim(), summary["moments"]
    low, at = lowest(rows)
    now = rows[summary["moment"]]
    end, reached = summary["end"], summary["reached"]
    out = {
        "study": study.Label,
        "id": study.Name,
        "type": kind_of(study),
        "solved": True,
        "out_of_date": sim.out_of_date(study),
        "verdict": verdict(summary, target),
        "followed_to": wc.sig(reached / end, 4),
        "yields_at": wc.sig(summary["yields_at"]) if summary.get("yields_at") is not None else None,
        "safety": {
            "lowest": wc.sig(low, 4) if low is not None else None,
            "at_time": wc.sig(at["seconds"]) if at else None,
            "target": target,
        },
        "moments": moment_rows(rows, share=not motion.moving(summary["stepped"])),
        "forces": forces(rows),
        "time": wc.sig(now["seconds"]),
        "moment": now.get("label") or "",
        "results": results,
        "bodies": summary.get("bodies", {}),
        "reactions": summary.get("reactions", {}),
        "mesh": summary.get("mesh", {}),
        "safety_basis": summary.get("safety_basis"),
        "notes": summary.get("notes", []),
        "units": "mm, N, MPa; time: %s; strains: 0.01 is 1 %%"
        % TIMES[summary["stepped"]],
    }
    if len(rows) > MANY_MOMENTS:
        out["moments_note"] = "the reactions of one moment: give time"
    if len(sim.load_cases(study)) > 1:
        out["load_case"] = sim.case_label(study, rules.load_case_of(case))
        out["load_cases"] = [c["label"] for c in sim.load_cases(study)]
    if summary.get("seconds") is not None:
        out["solve_seconds"] = round(float(summary["seconds"]), 1)
    text = "%s The results, bodies and reactions below are those at %s." % (
        out["verdict"],
        (out["moment"] or _when(study, now["seconds"])).lower(),
    )
    return out, text


def solved_text(study, summary, seconds):
    """solve_study's answer."""
    rows = summary["moments"]
    return (
        "Done: %s solved step by step (%d nodes, %d elements, %d moments kept; took %s s). %s "
        "study_results has every moment, study_probe the values of a place at every moment."
        % (
            study.Label,
            summary["mesh"]["nodes"],
            summary["mesh"]["elements"],
            len(rows),
            seconds,
            verdict(summary, 2.0),
        )
    )


def over_time(study, data, rows, keys, nearest):
    """Each probed point's values at every moment ("over_time": {result: [...]}); (the moments' times,
    a note). nearest(at): the node a point just outside takes."""
    import numpy as np

    sim = _sim()
    case = rules.load_case_of(data.case or sim.shown_case(study))
    ids = [i for i in sim.solved_cases(study) if rules.is_moment(i) and rules.load_case_of(i) == case]
    times = [wc.sig(r["seconds"]) for r in sim.summary(study, ids[0])["moments"]]
    inside = [row for row in rows if row["inside"]]
    if len(inside) * len(ids) * len(keys) > MOST_VALUES:
        return times, (
            "over_time is left out: too many numbers for one answer. Ask for fewer points or results."
        )
    places = []
    for row in inside:
        where = data.locate(row["at"])
        if where is None:
            places.append((np.asarray([nearest(row["at"])]), np.asarray([1.0])))
        else:
            places.append((data.straight()[where[0]], np.asarray(where[1], dtype=float)))
        row["over_time"] = {k: [] for k in keys}
    for i in ids:
        found = sim.results(study, i)
        if found is None:
            raise UserError("The moments of %s are not kept in the design any more: solve it again." % study.Label)
        for key in keys:
            values = np.asarray(found.values(key), dtype=float)
            for row, (nodes, weights) in zip(inside, places):
                row["over_time"][key].append(wc.sig(float(values[nodes] @ weights)))
    return times, ""
