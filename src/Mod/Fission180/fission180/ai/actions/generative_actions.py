# SPDX-License-Identifier: LGPL-2.1-or-later
"""The actions of the generative design tools (fission180/ai/catalog/generative_tools.py), on the engine of the GENERATIVE
DESIGN workspace (fission180/generative.py)."""

import time

from .. import bridge_core
from ..catalog import generative_tools
from ..executor import UserError, json_result
from . import action
from .simulate_actions import _body_of, _wait_turns

LANGUAGE = {"unrestricted": "free", "print": "print", "mill": "mill", "cut": "cut"}


def _gen():
    from ... import generative

    return generative


def _core():
    from ... import generative_core

    return generative_core


def _asked(fn):
    """What fn() returns; what the engine refuses is said as it says it."""
    from ... import simulation_core

    try:
        return fn()
    except (_core().GenerativeError, simulation_core.SimulationError) as exc:
        raise UserError(str(exc))


def study_of(ctx, ident=None):
    found = _gen().studies(ctx.need_doc())
    if not found:
        raise UserError("The design has no generative study yet: generative_study makes one.")
    if not ident:
        return found[-1]
    for study in found:
        if ident in (study.Name, study.Label):
            return study
    raise UserError("There is no generative study %r: they are %s." % (ident, ", ".join("%s (id '%s')" % (s.Label, s.Name) for s in found)))


def _changes(args):
    """The tool's arguments as the study's settings."""
    from .assemble_actions import material_key

    out = {}
    if "lightest" in args:
        given = args["lightest"]
        row = out["light"] = {"on": given.get("on", True)}
        if "safety_factor" in given:
            row["safety"] = given["safety_factor"]
        if "max_movement" in given:
            row["movement"] = given["max_movement"]
    if "stiffest" in args:
        given = args["stiffest"]
        out["stiff"] = {"on": given.get("on", True)}
        if "mass" in given:
            out["stiff"]["mass"] = given["mass"]
    if "ways" in args:
        given = args["ways"]
        rows = out["ways"] = {key: {"on": False} for key in LANGUAGE.values()}
        rows["free"]["on"] = bool(given.get("unrestricted", False))
        for name, names in (
            ("print", {"up": "up", "angle": "angle"}),
            ("mill", {"from": "ways", "tool": "tool", "reach": "depth"}),
            ("cut", {"along": "along"}),
        ):
            if name in given:
                rows[name] = dict({names[k]: v for k, v in given[name].items()}, on=True)
    if "materials" in args:
        out["materials"] = [material_key(m) for m in args["materials"]]
    if "symmetry" in args:
        out["mirror"] = [axis in args["symmetry"] for axis in "xyz"]
    for key, mine in (("symmetry_at", "planes"), ("room", "margin"), ("clearance", "clearance"), ("keep_holes_open", "holes"),
                      ("thinnest", "thinnest"), ("detail", "detail")):  # fmt: skip
        if key in args:
            out[mine] = args[key]
    return out


def _facts(study):
    gen, core = _gen(), _core()
    chosen = gen.settings(study)
    start = gen.starting(study)
    found = gen.materials(study)
    return {
        "study": study.Label,
        "id": study.Name,
        "keep": [b.Label for b in gen.kept(study)],
        "avoid": [b.Label for b in gen.avoided(study)],
        "start": start.Label if start is not None else None,
        "materials": [m["name"] for m in found],
        "outcomes_to_come": [_wish(w) for w in core.plan(chosen, found)],
        "missing": [{"level": level, "text": text} for level, text in gen.precheck(study)],
        "how_long": gen.how_long(study),
    }


def _wish(wish):
    goal = "lightest" if wish["goal"]["goal"] == _core().LIGHT else "stiffest"
    return "%s, %s, %s" % (_core().way_text(wish["making"]), goal, wish["material"]["name"])


_WAITING = []


def _action(name):
    """`action`, but for a tool that is not offered yet (catalog/generative_tools.READY)."""
    if generative_tools.READY:
        return action(name)
    return lambda handler: _WAITING.append((name, handler)) or handler


def switch_on():
    """The tools are there although the workspace is grey: for the checks."""
    generative_tools.switch_on()
    while _WAITING:
        name, handler = _WAITING.pop(0)
        action(name)(handler)



@_action("generative_study")
def generative_study(ctx, args):
    gen = _gen()
    doc = ctx.need_doc()
    changes = _changes(args)
    space = {}
    for key in ("keep", "avoid"):
        if key in args:
            space[key] = [_body_of(ctx, b) for b in args[key]]
    if "start" in args:
        space["start"] = None if args["start"].lower() in ("", "none") else _body_of(ctx, args["start"])

    def work():
        if args.get("study"):
            study = study_of(ctx, args["study"])
        elif args.get("copy_of"):
            study = gen.clone_study(study_of(ctx, args["copy_of"]))
        else:
            study = gen.create_study(doc)
        if args.get("name"):
            study.Label = args["name"]
        if space:
            gen.set_space(study, **space)
        if changes:
            gen.change_settings(study, changes)
        return study

    study = _asked(lambda: ctx.change(work))
    _follow()
    facts = _facts(study)
    todo = [m["text"] for m in facts["missing"] if m["level"] == "error"]
    count = len(facts["outcomes_to_come"])
    said = "Done: %s (id '%s'), %d outcome%s to work out. " % (study.Label, study.Name, count, "" if count == 1 else "s")
    return json_result(facts, said + ("Still missing: " + " ".join(todo) if todo else "Ready: generate_outcomes."))


def _follow():
    """The workspace shows it, when it is on."""
    from ... import generative_ui

    generative_ui.refresh()


@_action("generate_outcomes")
def generate_outcomes(ctx, args):
    gen = _gen()
    study = study_of(ctx, args.get("study"))
    run = gen.run_of(study)
    if args.get("cancel"):
        if run is None:
            return bridge_core.result("Nothing is being worked out for %s." % study.Label)
        run.cancel()
        run.wait(30)
        return bridge_core.result("Done: cancelled. The outcomes that were ready are in the study.")
    if args.get("check"):
        facts = _facts(study)
        errors = [m["text"] for m in facts["missing"] if m["level"] == "error"]
        return json_result(facts, "%s: %s" % (study.Label, "cannot start: " + " ".join(errors) if errors else "ready, %d to work out." % len(facts["outcomes_to_come"])))
    if run is None:
        run = _asked(lambda: gen.generate(study))
        _show_run()
    start = time.time()
    # (a form takes ten minutes and more: the answer comes with the solids. list_outcomes waits for the forms: this one, called again a
    # moment too late, would begin a whole new search)
    _wait_turns(_Solids(run), float(args.get("timeout", 900)), lambda: "working %s out: %s" % (study.Label, run.now.words if run.now else ""))
    if run.only_forms():
        answer = _table(study, gen.rows(study))
        return json_result(answer, "Done in %d s: every outcome is there and its solid can be used. %s The editable forms are being made now, about "
                           "ten minutes each: list_outcomes with wait waits for them, and this with cancel true leaves them out." % (time.time() - start, answer["advice"]))
    if run.state == gen.WORKING:
        return json_result(_progress(run), "Still working after %d s: it goes on by itself. list_outcomes says how far it is." % (time.time() - start))
    lines = ["Task %d (%s): %s" % (i + 1, _wish(t.wish), t.words) for i, t in enumerate(run.tasks) if t.state == "failed"]
    answer = _table(study, gen.rows(study))
    return json_result(answer, "Done in %d s. %s%s" % (time.time() - start, answer["advice"], " " + " ".join(lines) if lines else ""))


class _Solids:
    """A run for _wait_turns that ends when only the editable forms are missing."""

    def __init__(self, run):
        self.run, self.cancel = run, run.cancel

    def poll(self):
        state = self.run.poll()
        return "forms" if self.run.only_forms() else state


class _Watched:
    """A run for _wait_turns that goes on when the waiting is stopped."""

    def __init__(self, run):
        self.poll, self.cancel = run.poll, lambda: None


def _show_run():
    import FreeCAD as App

    if App.GuiUp:
        from ... import generative_ui

        generative_ui.follow_run()


def _progress(run):
    return {
        "working": True,
        "share": round(run.share, 2),
        "tasks": [{"outcome": _wish(t.wish), "state": t.state, "share": round(t.share, 2), "now": t.words} for t in run.tasks],
    }


def _rounded(value, digits=4):
    return None if value is None else float("%.*g" % (digits, value))


def _row(row):
    core = _core()
    out = {
        "outcome": row["title"],
        "id": row["name"],
        "way_of_making": core.way_text(row["making"]),
        "material": row["material"],
        "objective": "lightest" if row["goal"]["goal"] == core.LIGHT else "stiffest",
        "mass_kg": _rounded(row["mass"]),
        "safety_factor": None if row.get("safety") is None else float(core.safety_text(row).replace("no limit", "inf")),
        "movement_mm": _rounded(row.get("movement"), 3),
        "stress_mpa": _rounded(row.get("stress"), 3),
        "result": core.status(row),
        "makeable": row["make"]["words"],
    }
    if len(row.get("cases") or []) > 1:
        out["load_cases"] = [{"load_case": c["label"], "safety_factor": _rounded(c["safety"], 3), "movement_mm": _rounded(c["movement"], 3)} for c in row["cases"]]
    if row.get("why"):
        out["why"] = row["why"]
    if row["stale"]:
        out["out_of_date"] = row["stale_why"]
    if row.get("notes"):
        out["notes"] = row["notes"]
    if row.get("form"):
        out["editable_form"] = _form(row)
        take = core.taken(row)
        out["take"] = {core.SOLID: "the solid body", core.FORM: "the editable form"}[take["take"]] if take else "neither"
        if core.neither(row) and not take:
            out["advice"] = core.neither(row)
    return out


def _form(row):
    """The outcome as an editable form: a body of its own, with its own Static Stress check."""
    core = _core()
    form, (state, why) = row["form"], core.form_state(row)
    out = {
        "mass_kg": _rounded(form.get("mass")),
        "safety_factor": None if form.get("safety") is None else float(core.safety_text(dict(form, goal=row["goal"])).replace("no limit", "inf")),
        "movement_mm": _rounded(form.get("movement"), 3),
        "result": core.status(dict(row, state=state, why=why)),
    }
    if form.get("make"):
        out["makeable"] = form["make"]["words"]
    if why:
        out["why"] = why
    return out


def _table(study, rows):
    best, why = _core().reasons(rows)
    ranked = _core().ordered(rows)
    out = {"study": study.Label, "recommended": best["title"] if best else None, "advice": why, "outcomes": [_row(r) for r in ranked]}
    run = _gen().run_of(study)
    if run is not None:
        out["working"] = _progress(run)
    return out


@_action("list_outcomes")
def list_outcomes(ctx, args):
    gen = _gen()
    study = study_of(ctx, args.get("study"))
    run = gen.run_of(study)
    if run is not None:
        run.poll()
        if args.get("wait"):
            _wait_turns(_Watched(run), float(args["wait"]), lambda: "working %s out: %s" % (study.Label, run.now.words if run.now else ""))
    rows = gen.rows(study)
    if not rows and run is None:
        raise UserError("%s has no outcome yet: generate_outcomes works them out." % study.Label)
    every, material = rows, args.get("material")
    if material:
        rows = [r for r in rows if material.lower() in r["material"].lower()]
    asked = _core().filtered(rows, [LANGUAGE[args["way"]]] if args.get("way") else None)
    rows = _core().filtered(asked, None, None, bool(args.get("meets")))
    out = _table(study, rows)
    if every and not rows:
        out["advice"] = _core().all_hidden(every, asked)
    note = ""
    if "show" in args:
        note = _show(ctx, study, args["show"])
    return json_result(out, "%s: %d outcome%s. %s%s" % (study.Label, len(rows), "" if len(rows) == 1 else "s", out["advice"], note))


def _find(study, ident):
    found = _gen().outcomes(study)
    for obj in found:
        if ident in (obj.Name, obj.Label):
            return obj
    raise UserError("%s has no outcome %r: it has %s." % (study.Label, ident, ", ".join(o.Label for o in found) or "none yet"))


def _show(ctx, study, names):
    import FreeCAD as App

    found = [_find(study, n) for n in names]
    if not App.GuiUp:
        return " (Without the window nothing can be shown.)"
    from ... import generative_explore, generative_ui, generative_view

    if not generative_ui.active() and not generative_ui.enter_workspace():
        return " The GENERATIVE DESIGN workspace could not be shown."
    generative_ui.set_active_study(study)
    if not found:
        generative_explore.close_explore()
        return ""
    generative_explore.open_explore(study).choose([o.Name for o in found])
    generative_view.fit_view()
    return " Shown side by side: %s." % ", ".join(o.Label for o in found)


@_action("make_outcome")
def make_outcome(ctx, args):
    gen = _gen()
    study = study_of(ctx, args.get("study"))
    if args.get("outcome"):
        obj = _find(study, args["outcome"])
    else:
        best, why = _core().reasons(gen.rows(study))
        if best is None:
            raise UserError("There is no outcome to recommend: %s Say which one with outcome." % why)
        obj = ctx.need_doc().getObject(best["name"])
    row = gen.row_of(obj)
    kind = args.get("as") or (_core().taken(row) or {}).get("take") or "solid"  # (the one that keeps the limits)
    body = _asked(lambda: ctx.change(lambda: gen.create_now(obj, kind, args.get("hide_kept", True))))
    _follow()
    facts = dict(_row(row), body=body.Label, id=body.Name)
    volume = body.Shape.Volume
    facts["volume_mm3"] = _rounded(volume, 6)
    warn = ""
    if gen.warning(row, kind=kind):
        warn = " " + gen.warning(row, kind=kind)
    if kind == "form":
        for key in ("stress_mpa", "load_cases", "notes", "why"):  # (the form's own numbers, not its solid's)
            facts.pop(key, None)
        facts.update(_form(row))
        warn += " %s After changing it, check it with a Static Stress study." % _core().form_text(row)
    return json_result(facts, "Done: %s (id '%s') is in the design, made of %s.%s" % (body.Label, body.Name, obj.Label, warn))
