# SPDX-License-Identifier: LGPL-2.1-or-later
"""The work of the Shape Optimization tools (catalog/shape_tools.py), and what simulate_actions.py answers about such a study.
The study is shape_study.py's; one undo step per call. Needs FreeCAD."""

from .. import bridge_core, geometry_facts
from ..executor import UserError, json_result
from . import action

KIND = "shape_optimization"


def _own():
    from ... import shape_study

    return shape_study


def _error():
    from ... import simulation_core

    return simulation_core.SimulationError


def _shaped(ctx, args):
    from .simulate_actions import _study

    study = _study(ctx, args.get("study"))
    if not _own().is_shape(study):
        raise UserError("%s is no Shape Optimization study (create_study type shape_optimization)." % study.Label)
    return study


def criteria(study):
    """The criteria as study_settings' `shape` writes them."""
    out = dict(_own().criteria(study))
    out["mirror"] = [a for a, on in zip("xyz", out["mirror"]) if on]
    if not out["cube"]:
        out.pop("cube")
    if out.pop("target") == "mass":
        out["mass_g"] = out.pop("mass") * 1000.0
        out.pop("percent")
    else:
        out.pop("mass")
    fits = {"print": ("up", "overhang"), "mill": ("ways", "tool"), "cut": ("along",)}
    for make, keys in fits.items():
        if make != out["make"]:
            for key in keys:
                out.pop(key)
    return out


def settings(ctx, study, args):
    """study_settings of a Shape Optimization study: shape, gravity."""
    from ... import shape_study_core as score
    from ... import simulation as sim

    wrong = sorted(set(args) - {"study", "shape", "gravity", "gravity_direction"})
    if wrong:
        raise UserError("%s: a Shape Optimization study has shape and gravity." % ", ".join(wrong))
    new = dict(args.get("shape") or {})
    if "mirror" in new:
        new["mirror"] = [a in new["mirror"] for a in "xyz"]
    if "detail" in new:
        new.setdefault("cube", 0.0)
    if new.get("safety", 1.0) > score.core.SAFETY_CAP:
        raise UserError("shape: " + score.SAFETY_WISH)
    if "mass_g" in new and "percent" in new:
        raise UserError("shape: give percent or mass_g, not both.")
    if "mass_g" in new:
        new.update(mass=new.pop("mass_g") / 1000.0, target="mass")
    elif "percent" in new:
        new["target"] = "percent"
    gravity = {}
    if "gravity" in args:
        gravity["on"] = bool(args["gravity"])
    if "gravity_direction" in args:
        gravity["direction"] = args["gravity_direction"]

    def change():
        if new:
            _own().set_criteria(study, new)
        if gravity:
            sim.set_settings(study, {"gravity": gravity})

    try:
        found = score.problems(score.options(dict(_own().criteria(study), **new)), _mass(study))
        if found and new:
            raise UserError(found[0])
        if new or gravity:
            ctx.change(change)
    except _error() as exc:
        raise UserError(str(exc))
    out = {"study": study.Label, "id": study.Name, "type": KIND, "shape": criteria(study),
           "gravity": sim.settings(study)["gravity"]["on"]}
    return json_result(out, "%s: %s." % (study.Label, score.words(_own().criteria(study))))


def _mass(study):
    """kg of the part as it is, None when it is not known yet."""
    from ... import simulation as sim

    try:
        body = _own().the_body(study)
        return geometry_facts.volume(body.Shape) * float(sim.study_material(study, body)[1].get("density") or 0.0) * 1e-9 or None
    except Exception:
        return None


TELL = {
    "too weak": " Tell the person it is not strong enough yet.",
    "moves too far": " Tell the person it is strong enough but moves too far.",
    "poor shape": " Tell the person it is strong enough, but not a good shape: the same weight could do more. Say what the notes advise, "
                  "and do not call it finished.",
    "not as asked": " Tell the person it is strong enough, but not all that was asked: say what the notes say.",
    "not known": " Tell the person nobody can say yet whether it is strong enough: it is not known, neither good nor too weak.",
}


def solved(study, notes=True):
    """solve_study's sentences about it."""
    from ... import shape_study_core as score
    from ... import simulation as sim

    done = _own().found(study)
    text = "The new shape has %.3g %% of the weight: %.4g g instead of %.4g g. " % (
        done["part"] * 100.0, done["new"]["mass"] * 1000.0, done["original"]["mass"] * 1000.0)
    text += "Checked with a Static Stress solve: %s" % done["text"]
    if done.get("doubt"):
        text += " %s" % done["doubt"]
    if done.get("advice"):
        text += " %s" % done["advice"]["text"]
    said = [n for n in sim.summary(study).get("notes") or [] if n != done.get("doubt")] if notes else []
    if said:
        text += " Notes: " + " ".join(said)
    return text + TELL.get(score.outcome(done), " create_optimized_body puts it into the design.")


def results(study):
    """study_results of it."""
    from ... import shape_study_core as score
    from ... import simulation as sim

    done = _own().found(study)

    def column(row):
        return {"mass_g": None if row.get("mass") is None else row["mass"] * 1000.0, "safety": row.get("safety"),
                "movement_mm": row.get("movement"), "stress_MPa": row.get("stress")}

    out = {
        "study": study.Label, "id": study.Name, "type": KIND, "solved": True, "out_of_date": sim.out_of_date(study),
        "strong_enough": {"too weak": False, "not known": None}.get(score.outcome(done), True), "outcome": score.outcome(done), "verdict": done["text"], "advice": (done.get("advice") or {}).get("text"),
        "percent_of_weight": done["part"] * 100.0, "original": column(done["original"]), "target": column(done["target"]),
        "new": dict(column(done["new"]), at=done["new"].get("at"), load_cases=done["new"].get("cases")),
        # (a crease nobody can judge counts with a careful bound: the safety factor without it, and why)
        "not_settled": {"because": done["new"]["open"], "safety_without_the_bound": done["new"].get("surely")} if done["new"].get("open") else None,
        "estimate_on_cubes": dict(done["estimate"], note="made before the check; the check counts"), "doubt": done.get("doubt") or None, "cube_mm": done["cube"],
        "material": done["material"], "tries": done.get("tries", 1),
        "seconds": sim.summary(study).get("timings"), "notes": sim.summary(study).get("notes"),
    }
    said = solved(study, False)
    if out["out_of_date"]:
        said = "OUT OF DATE (the design or the study changed: solve_study again). As it was solved: " + said
    return json_result(out, said)


@action("preserve_region")
def preserve_region(ctx, args):
    from ... import simulation_core as core
    from .simulate_actions import _refs

    study = _shaped(ctx, args)
    refs = _refs(ctx, args["on"])
    opts = {"shape": args.get("shape", "faces")}
    opts.update((k, args[k]) for k in ("depth", "radius", "length", "sizes") if k in args)
    try:
        item = ctx.change(lambda: _own().add_region(study, refs, opts, args.get("label")))
    except _error() as exc:
        raise UserError(str(exc))
    return bridge_core.result("Done: %r (id %r) in %s: %s on %s." % (
        item.Label, item.Name, study.Label, core.describe("preserve", "region", opts),
        ", ".join("%s.%s" % (b.Name, s) for b, s in refs)))


@action("create_optimized_body")
def create_optimized_body(ctx, args):
    from ... import shape_study_body, simulation as sim
    from .simulate_actions import _wait

    study = _shaped(ctx, args)
    done = _own().found(study)
    if not done:
        raise UserError("%s has not been solved yet: call solve_study first." % study.Label)
    if sim.out_of_date(study):
        raise UserError("The design or the study changed after the solve: call solve_study again.")
    if done["state"] != "good" and not args.get("weak_too"):
        raise UserError("Not made: %s %s (weak_too: true makes it all the same.)"
                        % (done["text"], (done.get("advice") or {}).get("text", "")))
    kind = args.get("as", "solid")
    try:
        body, checked = ctx.change(lambda: shape_study_body.put(study, kind, args.get("check", True)))
    except _error() as exc:
        raise UserError(str(exc))
    text = "Done: %r (id %r) is in the design, %.4g g; the original is hidden." % (
        body.Label, body.Name, done["new"]["mass"] * 1000.0)
    if checked is not None:
        job = sim.Job(checked)
        state = _wait(job, 600, "checking %s" % body.Label)
        text += " %s (id %r): %s" % (checked.Label, checked.Name, "solved, study_results has its numbers."
                                     if state == "done" else "not solved: %s" % job.message)
    return bridge_core.result(text)
