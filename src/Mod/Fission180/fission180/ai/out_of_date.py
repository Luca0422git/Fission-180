# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which bodies show an old shape: FreeCAD keeps a body's last good solid when one of its steps
fails, so every tool that looks at it (sizes, checks, pictures, files) showed that solid as if it
were the design of now (blind round 1: a plate made 40 mm wide was checked as 60). Said in one
place: the executor puts line() before the answers of LOOKS_AT_SHAPES."""

from .. import warn

LOOKS_AT_SHAPES = frozenset((
    "inspect_design", "check_design", "query_geometry", "measure", "physical_properties",
    "center_of_mass", "interference", "section_analysis", "analysis", "design_advice", "render",
    "screenshot", "get_view", "find_bodies", "flat_pattern", "export_flat_pattern", "export",
    "export_everything", "print_part", "compare_to_reference", "create_study", "solve_study",
    "precheck_study", "create_drawing", "add_drawing_view", "get_drawing", "export_drawing",
    "cam_generate", "cam_simulate", "cam_post",
))  # fmt: skip


def red_steps(doc):
    """[{"id", "name", "message"}]: the timeline's failed steps, first one first."""
    try:
        from .. import timeline_ops

        return [
            {"id": i.name, "name": i.label or i.name, "message": i.message or ""}
            for i in timeline_ops.timeline(doc).items
            if i.status == "error" and i.state != "rolled_back" and not i.suppressed
        ]
    except Exception as exc:
        warn("AI: the failed steps could not be read: %s" % exc)
        return []


def _shown_without(doc, ident):
    """Whether a failed step holds the solid it began with (today's sizes, only its own work is
    missing) rather than the one it made when it last worked (yesterday's sizes)."""
    try:
        from .. import bodies as body_ops

        step = doc.getObject(ident)
        body = body_ops.body_of(step)
        steps = body_ops.solid_steps(body)
        at = steps.index(step)
        base = getattr(step, "BaseFeature", None) or (steps[at - 1] if at else None)
        one, other = step.Shape, base.Shape
        return (
            abs(one.Volume - other.Volume) <= 1e-6 * max(1.0, abs(other.Volume))
            and one.BoundBox.getPoint(0).isEqual(other.BoundBox.getPoint(0), 1e-6)
            and one.BoundBox.getPoint(6).isEqual(other.BoundBox.getPoint(6), 1e-6)
        )
    except Exception:
        return False


def bodies(doc, red=None):
    """[{"body", "label", "since", "step"}] for the bodies whose shape a failed step left as it
    was: the step is in the body, or something the body is made from. since: the first one."""
    if doc is None:
        return []
    red = red_steps(doc) if red is None else red
    if not red:
        return []
    from .. import bodies as body_ops

    out = []
    try:
        for body in body_ops.present_bodies(doc):
            tip = getattr(body, "Tip", None)
            uses = {body.Name}
            if tip is not None:
                uses |= {tip.Name} | {o.Name for o in tip.OutListRecursive}
            step = next((s for s in red if s["id"] in uses), None)
            if step is not None:
                out.append(
                    {"body": body.Name, "label": body.Label, "since": step["id"], "step": step["name"]}
                )
    except Exception as exc:
        warn("AI: the out-of-date bodies could not be found: %s" % exc)
    return out


def line(doc):
    """ "OUT OF DATE: ..." for the head of an answer, or "" when every body is as it should be."""
    old = bodies(doc)
    if not old:
        return ""
    by_step = {}
    without = all(_shown_without(doc, ident) for ident in {row["since"] for row in old})
    for row in old:
        by_step.setdefault((row["since"], row["step"]), []).append(row["label"])
    told = []
    for (ident, step), labels in list(by_step.items())[:3]:
        names = ", ".join(labels[:4]) + (" and %d more" % (len(labels) - 4) if len(labels) > 4 else "")
        name = step if step == ident else "%s (%s)" % (step, ident)
        told.append("%s since %s failed" % (names, name))
    return "OUT OF DATE: %s. What follows is %s: repair that step first (get_step, edit_step)." % (
        "; ".join(told),
        "the shape without that step and those after it"
        if without
        else "the last good shape, not the design as it is now",
    )
