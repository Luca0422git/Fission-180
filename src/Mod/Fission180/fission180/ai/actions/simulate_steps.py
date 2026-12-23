# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the simulate tools (simulate_actions.py) do for the studies that are followed step by step:
Nonlinear Static Stress, and the event studies once they can be solved
(simulation_nonlinear_core.STEPPED). Their load curves, how a body's material behaves, and their
results: moments of one movement, each with its numbers, and how far it could be followed."""

from ... import simulation_core as core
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


def _title(kind):
    return core.study_type_title(kind)


def studies_named():
    """The step by step types that can be solved, for a refusal."""
    found = [k for k in nl.STEPPED if core.study_type_available(k)] or [nl.NONLINEAR]
    return " and ".join(_title(k) for k in found)


# -- setting up --------------------------------------------------------------------------------------
def refuse_item(study, category, kind):
    """A connector is refused before it is made: the solve could not take it."""
    if category == "constraint" and kind in steps.LEFT_OUT and is_stepped(study):
        raise UserError(
            "A %s cannot be in a %s study yet: it keeps the directions of the start, which is wrong once "
            "parts turn. Hold the parts by contacts (study_settings contacts) or bond them."
            % (core.kind_info(category, kind)["title"], _title(kind_of(study)))
        )


def curve(study, category, kind, asked):
    """The points of an item's own curve from the tool's `curve`: None to follow the study's."""
    if not is_stepped(study):
        raise UserError(
            "curve is for %s studies; %s is a %s study: its loads are simply on."
            % (studies_named(), study.Label, _title(kind_of(study)))
        )
    info = core.kind_info(category, kind)
    if category == "constraint" and kind != "displacement":
        raise UserError("curve is for a load or a prescribed displacement: a %s only holds." % info["title"])
    if category == "mesh":
        raise UserError("curve is for a load or a prescribed displacement.")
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


def curve_row(item):
    """An item's curve for the study's setup ("study": it follows the study's)."""
    points = steps.item_curve(item)
    return [list(p) for p in points] if points else "study"


def settings_change(study, args):
    """study_settings' steps and load_curve as the study's settings."""
    change = {}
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


def settings_row(settings):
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
    out = {"model": asked["model"]}
    numbers = {k: float(v) for k, v in asked.items() if k not in ("model", "table")}
    if numbers:
        out["numbers"] = numbers
    if asked.get("table"):
        out["table"] = asked["table"]
    return out


def refuse_printed(study):
    if is_stepped(study):
        raise UserError(
            "printed is not for a %s study: it takes solid material only. A Static Stress study "
            "estimates a 3D print." % _title(kind_of(study))
        )


def behaviour_row(study, body):
    """How a body's material behaves in the study, for a material's answer."""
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
        raise UserError("%s ends after %s." % (study.Label, _when(study, end)))
    if asked > reached * (1 + 1e-6) and asked > rows[-1]["seconds"] * (1 + 1e-9):
        raise UserError(
            "%s could be followed only to %s: ask for a time up to %s."
            % (study.Label, _when(study, reached), core.fmt(rows[-1]["seconds"]))
        )
    row = min(rows, key=lambda r: abs(r["seconds"] - asked))
    return rules.moment_id(row["number"], case)


def _when(study, time):
    """A time of the study in words."""
    if kind_of(study) == nl.NONLINEAR:
        return "%s of the way" % nl.share_text(time)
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
            "permanent strain, how far it moves, and what stays with the load off (load_curve unload)."
        )
    doubt = core.linear_doubt(summary.get("mesh"))
    text = " ".join(said)
    return "NOT TO BE TRUSTED YET: %s As it was solved: %s" % (doubt, text) if doubt else text


def moment_rows(rows):
    """The moments for an answer."""
    out = []
    for r in rows:
        row = {
            "time": wc.sig(r["seconds"]),
            "is": r.get("label") or "",
            "share": wc.sig(r["share"], 4),
            "displacement": wc.sig(r["displacement"]),
            "von_mises": wc.sig(r["von_mises"]),
            "plastic_strain": wc.sig(r.get("plastic") or 0.0),
        }
        if r.get("safety") is not None:
            row["safety"] = wc.sig(r["safety"], 4)
        if len(rows) <= MANY_MOMENTS and r.get("reactions"):
            row["reactions"] = {
                label: [wc.sig(c) for c in force] for label, force in r["reactions"].items()
            }
        out.append(row)
    return out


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
        "moments": moment_rows(rows),
        "time": wc.sig(now["seconds"]),
        "moment": now.get("label") or "",
        "results": results,
        "bodies": summary.get("bodies", {}),
        "reactions": summary.get("reactions", {}),
        "mesh": summary.get("mesh", {}),
        "safety_basis": summary.get("safety_basis"),
        "notes": summary.get("notes", []),
        "units": "mm, N, MPa; time: %s; strains: 0.01 is 1 %%"
        % ("0 to 1 of the way through the steps" if summary["stepped"] == nl.NONLINEAR else "s"),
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
