# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the simulate tools do for an Electronics Cooling study (simulate_actions.py calls these; what
the tools say of it is ai/catalog/cooling_tools.py): its airflow settings, its results as numbers, the air at
a point, the air drawn in the window."""

from ... import cooling_core
from ..executor import UserError, json_result

KIND, FAMILY, KINDS = cooling_core.KIND, cooling_core.FAMILY, tuple(cooling_core.KINDS)


def _cooling():
    from ... import cooling

    return cooling


def _simulation():
    from ... import simulation

    return simulation


def _sig(value, digits=4):
    from .. import workspaces_core as wc

    return None if value is None or value != value else wc.sig(value, digits)


def options(kind, given, item=None):
    """add_load's and edit_study_item's options for one of this study's kinds, with what they leave unsaid. item: its
    values before the edit."""
    try:
        return cooling_core.filled(kind, given, item)
    except ValueError as exc:
        raise UserError("Not done: %s" % exc)


def settings(ctx, study, args):
    """study_settings: this type has a room and a grid, and no mesh, gravity or contacts."""
    from ... import simulation, simulation_core

    cooling = _cooling()
    wrong = sorted(set(args) - {"study", "airflow", "keep_results"})
    if wrong:
        raise UserError(
            "%s is an Electronics Cooling study: it has airflow (room, down, stands, altitude, grid...) and "
            "keep_results, not %s." % (study.Label, ", ".join(wrong))
        )
    change = args.get("airflow") or {}

    def work():
        if change:
            cooling.set_settings(study, change)
        if "keep_results" in args:
            simulation.set_settings(study, {"keep_results": args["keep_results"]})

    done = bool(change) or "keep_results" in args
    if done:
        try:
            ctx.change(work)
        except simulation_core.SimulationError as exc:
            raise UserError(str(exc))
    out = {
        "study": study.Label,
        "id": study.Name,
        "type": KIND,
        "airflow": cooling.settings(study),
        "keep_results": simulation.settings(study)["keep_results"],
    }
    return json_result(
        out,
        "Done: %s's settings changed." % study.Label if done else "%s's settings (nothing changed)." % study.Label,
    )


def results(study, summary):
    """study_results' rows of a solve: {"settled", "cooling", "units"}."""
    done = dict(summary["cooling"], stale=_simulation().out_of_date(study))
    flow = cooling_core.FLOW_SI
    balance = done.get("balance") or {}
    return {
        "settled": cooling_core.trusted(done),
        "steady": {"settled": "settled", "swings": "the air swings evenly: judged on up_to_c, always say it"}.get(
            done.get("steady") if cooling_core.trusted(done) else "", "NOT settled: judge no part by these numbers"
        ),
        "units": "°C, W, m³/h, Pa, m/s",
        "cooling": {
            "room_c": _sig(done.get("room")),
            "parts": [
                {
                    "body": p["label"],
                    "hottest_c": _sig(p["highest"]),
                    "average_c": _sig(p["mean"]),
                    "limit_c": p.get("limit"),
                    "judged": cooling_core.judged_words(done, p),
                    "heat_w": _sig(p.get("power")),
                    "may_be_off_by_c": _sig(p.get("unsure"), 2),
                    **({"swings_by_c": _sig(p.get("swing"), 2), "up_to_c": _sig(cooling_core.peak(p))} if p.get("swing") else {}),
                    **({"may_be_warmer_by_c": _sig(p["warmer"], 2)} if p.get("warmer") else {}),
                }
                for p in done.get("parts") or []
            ],
            "fans": [
                {
                    "fan": f["label"],
                    "m3h": _sig((f["flow"] or 0.0) / flow),
                    "against_pa": _sig(f["pressure"], 3),
                    "air_leaves_at_c": _sig(f["temperature"]),
                }
                for f in done.get("fans") or []
            ],
            "vents": [
                {
                    "vent": v["label"],
                    "in_m3h": _sig((v["flow_in"] or 0.0) / flow),
                    "out_m3h": _sig((v["flow_out"] or 0.0) / flow),
                    "air_leaves_at_c": _sig(v["temperature"]),
                }
                for v in done.get("vents") or []
            ],
            "heat_w": {
                "made": _sig(balance.get("made")),
                "by_moving_air": _sig(balance.get("by_air")),
                "by_radiation": _sig(balance.get("by_radiation")),
                "share_not_found": _sig(balance.get("missing"), 2),
            },
            "fastest_air_m_s": _sig(done.get("fastest"), 3),
            "hottest_air_c": _sig(done.get("air_hottest")),
            "grid_cells": done.get("cells"),
            "how_sure": " ".join(cooling_core.sure_words(done, _cooling().units(study.Document))),
        },
    }


def in_air(study, rows):
    """study_probe: a point that is in the air and not in a part gets the air's speed and
    temperature. How many there were."""
    if not _cooling().cooling_of(study):
        return 0
    import numpy as np

    result = _cooling().air_result(study)
    if result is None:
        return 0
    turn = np.asarray(_cooling().cooling_of(study)["turn"], float)
    count = 0
    for row in rows:
        if row.get("inside"):
            continue
        at = turn @ np.asarray(row["at"], float)
        grid = result.grid
        if any(not lines[0] <= c <= lines[-1] for c, lines in zip(at, (grid.x, grid.y, grid.z))):
            row["note"] = "outside the air the study looked at"
            continue
        i, j, k = grid.find(at[None])
        if int(result.solid[i[0], j[0], k[0]]) >= 0:
            continue
        flow = result.velocity_at(at[None])[0] @ turn
        speed = float(np.sqrt((flow**2).sum()))
        row["in_air"] = True
        row["air"] = {
            "temperature_c": _sig(float(result.temperature_at(at[None])[0])),
            "speed_m_s": _sig(speed, 3),
        }
        if speed > 1e-6:
            row["air"]["direction"] = [round(float(c) / speed, 3) + 0.0 for c in flow]
        row.pop("note", None)
        count += 1
    return count


def checked(study, out):
    """precheck_study: what this type has no use for goes, its airflow comes."""
    for key in ("constraints", "gravity", "contacts"):
        out.pop(key, None)
    out["airflow"] = _cooling().settings(study)


def setup(study, out):
    """study_setup: this type's own rows instead of what holds and glues the bodies."""
    for key in ("gravity", "contacts", "contact_tolerance_mm", "overlapping", "touching_only_at_edge_or_corner",
                "free_motions", "mesh"):
        out.pop(key, None)
    out["airflow"] = _cooling().settings(study)
    keep = ("body", "id", "material", "from", "conductivity")
    out["materials"] = [{k: row.get(k) for k in keep} for row in out["materials"]]
    count = len(out["items"])
    return json_result(
        out,
        "%s: %d heat source%s, fan%s and vents; the room is at %s °C."
        % (study.Label, count, "" if count == 1 else "s", "" if count == 1 else "s", _sig(out["airflow"]["room"])),
        compact=True,
    )


def _layer(session):
    from ... import cooling_view

    return cooling_view.layer(session) if session.kind == KIND else None


def show_air(session, asked):
    """show_study_results' air: a cut in colours, arrows and lines (null: none)."""
    if session.kind != KIND:
        raise UserError("air is for an Electronics Cooling study.")
    layer = _layer(session)
    if layer is None:
        raise UserError("The air of this solve was not kept in the file: solve again (keep_results on).")
    if not asked:
        layer.set(what="nothing", lines=False)
    else:
        new = {key: bool(asked[key]) for key in ("arrows", "lines") if key in asked}
        if "axis" in asked:
            new["axis"] = "xyz".index(asked["axis"])
        if "cut" in asked:
            new["what"] = asked["cut"]
        elif layer.what == "nothing" and ({"axis", "at", "arrows"} & set(asked)):
            new["what"] = "speed"
        if "at" in asked:
            axis = new.get("axis", layer.axis)
            low, high = layer.air.span(axis)
            if not low <= float(asked["at"]) <= high:
                raise UserError(
                    "air: at is from %s to %s mm across %s." % (_sig(low), _sig(high), "xyz"[axis])
                )
            layer.at[axis] = float(asked["at"])
        layer.set(**new)
    from ... import cooling_ui

    cooling_ui.follow(session)


def shown_air(session):
    layer = _layer(session)
    if layer is None:
        return {}
    axis = layer.axis
    return {
        "air": {"cut": layer.what, "axis": "xyz"[axis], "at": _sig(layer.at[axis]),
                "arrows": layer.arrows, "lines": layer.lines}
    }
