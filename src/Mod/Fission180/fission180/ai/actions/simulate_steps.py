# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the simulate tools (simulate_actions.py) do for the studies that are followed step by step
(simulation_nonlinear_core.STEPPED): Nonlinear Static Stress, and the event studies, whose bodies move and
meet (simulation_motion_core.MOVING). Their curves, how a body behaves (its material, or rigid), which
bodies can meet, a Drop Test, and their results: moments of one movement, each with its numbers, the force
every constraint needs, how hard and how long a hit is, and how far it could be followed."""

from ... import simulation_core as core
from ... import simulation_event_core as event
from ... import simulation_motion as moves
from ... import simulation_motion_core as motion
from ... import simulation_nonlinear as steps
from ... import simulation_nonlinear_core as nl
from ... import simulation_studies_core as rules
from .. import bridge_core, impact_core
from .. import workspaces_core as wc
from ..executor import UserError

ONLY_EQUIVALENT = (
    "a study followed step by step keeps only the equivalent strain at every moment (strain) and what "
    "stays of it (plastic_strain), not %s: ask for strain, or for the stresses in that direction"
)
MANY_MOMENTS = 30  # with more, a moment's row leaves out the reactions
MOST_VALUES = 3000  # numbers over time in one answer
LONG = 7200  # s: an event's solve may take so long when the call does not say
ENERGY_ROWS = 12  # moments of the energies in one answer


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
    if "velocity" in opts and "angle" not in opts:
        opts.setdefault("by", "velocity")
    if kind_of(study) == motion.QUASI and opts.get("by") == "velocity":
        raise UserError(motion.ONLY_STEPS)


def start_speed(kind, args):
    """The options of add_load's linear_velocity and angular_velocity: the speed a body starts with."""
    given = dict(args.get("options") or {})
    sign = -1.0 if args.get("flip") else 1.0
    if kind == "linear_velocity":
        vector = [sign * float(c) for c in args.get("vector", given.get("vector"))]
        size = args.get("magnitude")
        if size is not None:  # (vector is then only the direction)
            try:
                vector = [float(size) * c for c in core.unit_vector(vector)]
            except core.SimulationError as exc:
                raise UserError(str(exc))
        return {"vector": vector}
    out = {"velocity": sign * float(given.get("velocity", args.get("magnitude") or 0.0))}
    for key, other in (("axis", "vector"), ("point", "point")):
        value = given.get(key, args.get(other))
        if value is not None:
            out[key] = [float(c) for c in value]
    return out


# -- Drop Test -----------------------------------------------------------------------------------------
def _event_studies(doc):
    return [s for s in _sim().studies(doc) if kind_of(s) == motion.EVENT]


def drop_test(ctx, args, study_of, body_of):
    """What the Drop Test window does, in one undo step, with an event study made when there is none."""
    from ... import simulation_event as engine

    sim, doc = _sim(), ctx.need_doc()
    study = study_of(ctx, args["study"]) if args.get("study") else (_event_studies(doc) or [None])[-1]
    if study is not None and kind_of(study) != motion.EVENT:
        raise UserError(
            "%s is a %s study: a drop needs an event study (leave study out: it makes one)."
            % (study.Label, _title(kind_of(study)))
        )
    height = float(args["height"])
    wrong = event.drop_problem(height)
    if wrong:
        raise UserError(wrong)
    floor = body_of(ctx, args["floor"]) if args.get("floor") else None
    if study is not None and floor is not None and floor not in sim.study_bodies(study):
        raise UserError("%s is not in %s." % (floor.Label, study.Label))
    new = study is None

    def work():
        target = sim.create_study(doc, motion.EVENT) if new else study
        change = {}
        if "event_duration" in args:
            change["event_duration"] = float(args["event_duration"])
        if "direction" in args:
            change["gravity"] = {"direction": core.unit_vector(args["direction"])}
        if change:  # (before the floor: how far under the parts it lies goes by the duration)
            sim.set_settings(target, change)
        return target, engine.drop_test(target, height, floor)

    try:
        made, plate = ctx.change(work)
    except core.SimulationError as exc:
        raise UserError(str(exc))
    settings = sim.settings(made)
    rest = [b.Label for b in sim.study_bodies(made) if b.Name != plate.Name]
    speed = motion.drop(height, float(settings["gravity"]["g"]))
    return bridge_core.result(
        "Done: %s%r (id %r): %s hits %s at %s after a fall of %s mm, and is followed for %s. %s (id %r) is "
        "rigid and held%s. It lands as it stands: turn the part first for a corner or an edge. Next: "
        "set_study_material, study_settings mesh_size (coarse first), solve_study: it can take many minutes; "
        "study_results then says when the hit was not over yet."
        % (
            "new event study " if new else "",
            made.Label,
            made.Name,
            ", ".join(rest),
            plate.Label,
            event.speed_text(speed),
            core.fmt(height),
            event.time_text(settings["event_duration"]),
            plate.Label,
            plate.Name,
            "" if floor is not None else ", a new body of the design",
        )
    )


def drop_note(study):
    """What another event_duration does to a Drop Test that is set up."""
    if kind_of(study) != motion.EVENT:
        return ""
    from ... import simulation_event as engine

    if not engine.drop_of(study):
        return ""
    return " Call drop_test again: the floor's distance goes by the event's length."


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
    family = core.kind_info(category, kind).get("family")
    if category == "constraint":
        return kind == "displacement" or family == motion.MOTION
    return category == "load" and family != motion.START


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
    """study_settings' steps and load_curve (or those of the event studies) as the study's settings."""
    change = {}
    if "event_duration" in args:
        change["event_duration"] = float(args["event_duration"])
    if "event_intervals" in args:
        change["event_intervals"] = int(args["event_intervals"])
    if "event_damping" in args:
        alpha, beta = (float(v) for v in args["event_damping"])
        change.update(rayleigh=bool(alpha or beta), rayleigh_alpha=alpha, rayleigh_beta=beta)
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
    of_event = [k for k in ("event_duration", "event_intervals", "event_damping") if k in args]
    if of_event and kind != motion.EVENT:
        raise UserError(
            "%s is for an Event Simulation study; %s is a %s study."
            % (of_event[0], study.Label, _title(kind))
        )
    if of_nonlinear and motion.moving(kind):
        raise UserError(
            "%s is for a Nonlinear Static Stress study. In %s each load and prescribed movement has its own "
            "curve over %s (edit_study_item curve); %s."
            % (
                of_nonlinear[0],
                study.Label,
                "the time" if kind == motion.EVENT else "the steps",
                "event_intervals: how many results are kept"
                if kind == motion.EVENT
                else "step_intervals: how many results a step keeps",
            )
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
        raise UserError(
            "step_intervals is for a Quasi-Static Event Simulation study: here event_intervals is how many "
            "results are kept."
        )
    if motion.moving(kind) and "contact_type" in args:
        raise UserError(
            "contact_type is not for a %s study: every two bodies can meet there, with the study's friction. "
            "contacts changes one pair: separation (with a friction of its own), bonded or no_contact."
            % _title(kind)
        )


def settings_row(settings, kind):
    if kind == motion.EVENT:
        on = settings["rayleigh"]
        return {
            "event_duration": settings["event_duration"],
            "event_intervals": settings["event_intervals"],
            "event_damping": [settings["rayleigh_alpha"], settings["rayleigh_beta"]] if on else [0, 0],
            "friction": settings["friction"],
        }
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
    return event.time_text(time)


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


def verdict(summary, target, touched=None):
    """What a solve found, in words: the engine's sentences and the lowest safety factor on the way.
    touched: hits()."""
    kind, rows = summary["stepped"], summary["moments"]
    said = nl.sentences(kind, summary)
    if summary.get("missed"):  # (a safety factor of parts that met nothing is no answer)
        said.append(MISSED_NEXT[kind])
        doubt = core.linear_doubt(summary.get("mesh"))
        return " ".join((["NOT TO BE TRUSTED YET: %s As it was solved:" % doubt] if doubt else []) + said)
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
            % GOES_OFF[kind]
        )
    said += _needed(summary)
    for label, found in (touched or {}).items():
        if found is None:
            said.append(
                "NOTHING TOUCHES %s in this event: the parts start too far from it for so short a time "
                "(event_duration, drop_test)." % label
            )
        elif found["ended"] or not summary.get("hits"):  # (else event.sentences has said it)
            said.append(impact_core.said(label, found, event.time_text))
        if impact_core.sharp(found, (summary.get("peak") or {}).get("seconds")):
            said.append(impact_core.SHARP)
    doubt = core.linear_doubt(summary.get("mesh"))
    text = " ".join(said)
    return "NOT TO BE TRUSTED YET: %s As it was solved: %s" % (doubt, text) if doubt else text


MISSED_NEXT = {
    motion.QUASI: "No verdict: let the prescribed_translation go far enough and the right way, or move the parts, "
    "then solve again.",
    motion.EVENT: "No verdict: use drop_test without floor (it puts one right under the part), or another "
    "start speed or event_duration, then solve again.",
}
GOES_OFF = {
    nl.NONLINEAR: "load_curve unload",
    nl.QUASI: "a curve that goes back to 0 in a later step",
    nl.EVENT: "the last moments, after the hit",
}


def _needed(summary):
    """The largest force of what holds and moves the parts, in words: a snap fit's push-in force. (An
    event's is among the engine's own sentences.)"""
    if summary["stepped"] != motion.QUASI:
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


def hits(study, case, summary):
    """{body: impact_core.hit() of it, None: nothing touched it} of the rigid bodies an event study holds
    fixed: only contact can push on those, so the force on their constraint is the force of the hit."""
    if summary["stepped"] != nl.EVENT:
        return {}
    from ... import bodies

    sim, stiff, out = _sim(), {b.Name for b in rigid(study)}, {}
    for item in sim.items(study, "constraint", rules.load_case_of(case)):
        if item.Suppressed or sim.item_data(item)["kind"] != "fixed":
            continue
        held = {}
        for obj, _sub in sim._picks(item.References):
            body = obj if bodies.is_body(obj) else bodies.body_of(obj)
            if body is not None:
                held[body.Name] = body.Label
        rows = (summary.get("forces") or {}).get(item.Label)
        if rows and held and set(held) <= stiff:
            out[", ".join(sorted(held.values()))] = impact_core.hit(rows)
    return out


def event_forces(summary):
    """{constraint: its force over an event's time, with the largest and when} (N, s)."""
    top, out = summary.get("peak") or {}, {}
    for label, rows in (summary.get("forces") or {}).items():
        points = impact_core.sizes(rows)
        k = max(range(len(points)), key=lambda i: points[i][1])
        when, most = points[k]
        if top.get("label") == label:  # (of every step the solver wrote, not only of the rows kept)
            when, most = top["seconds"], top["force"]
        out[label] = {
            "largest": wc.sig(most),
            "time": wc.sig(when),
            "at": event.time_text(when),
            "xyz": [wc.sig(c) for c in rows[k][1:4]],
            "over_time": [[wc.sig(t, 4), wc.sig(f, 4)] for t, f in impact_core.fewer(points)],
        }
    return out


def _event_rows(study, case, summary):
    """What study_results says of an event besides what every stepped study does."""
    found = summary.get("energy") or {}
    rows = found.get("rows") or []
    keys = ("kinetic", "internal", "contact", "friction", "damping", "work")
    kept = event.thinned(rows, ENERGY_ROWS) if rows else []
    return {
        "forces": event_forces(summary),
        "contact": {
            label: {k: wc.sig(v) if isinstance(v, float) else v for k, v in row.items()} if row else None
            for label, row in hits(study, case, summary).items()
        },
        "energy": {
            "seconds": [wc.sig(r["seconds"], 4) for r in kept],
            **{k: [wc.sig(r[k], 4) for r in kept] for k in keys if any(r.get(k) for r in kept)},
            "start": wc.sig(rows[0].get("start") or 0.0) if rows else None,
            "off_by_percent": wc.sig(100.0 * found.get("drift", 0.0), 2),
        },
    }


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
        if r.get("velocity") is not None:
            row["velocity"] = wc.sig(r["velocity"])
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
        "verdict": verdict(summary, target, hits(study, case, summary)),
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
    if summary["stepped"] == nl.EVENT:
        out.update(_event_rows(study, case, summary))
        out["units"] += "; velocity mm/s, acceleration mm/s2, energy mJ, contact s"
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
            verdict(summary, 2.0, hits(study, _sim().shown_case(study), summary)),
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
