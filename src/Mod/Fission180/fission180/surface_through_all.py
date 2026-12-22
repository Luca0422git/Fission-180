# SPDX-License-Identifier: LGPL-2.1-or-later
"""Surface Extrude, Extent All: the bodies it goes through follow the timeline. No GUI code.

Autodesk's help: All goes through all visible bodies. Fusion works the timeline out from left
to right, so the bodies there are those that stand before the step. The step links them
(Refs2), and whenever the timeline may have changed the links are brought in line: a body put in before
the step (with the history marker rolled back, or dragged there) counts too, each body as it
is just before the step; one dragged behind it, or deleted, no longer does. The bodies hidden
when the step was made or last edited are left out ("left_out", saved with the step), and a
body made since counts when it is shown the first time it is seen."""

from . import bodies, warn

LEFT_OUT = "left_out"


def goes_through_all(step):
    """True for a surface Extrude whose Extent is All."""
    from . import surface

    if getattr(step, "Fission180Type", "") != "SurfaceExtrude":
        return False
    meta = bodies.load_meta(step, surface.META)
    return (meta.get("options") or {}).get("extent") == "all"


def candidates(doc, step=None):
    """{body name: (body, its last step before `step`)} of the bodies All can go through; step
    None: a step that comes last."""
    from . import surface, timeline_ops

    order = {name: i for i, name in enumerate(timeline_ops.step_order(doc))}
    mine = surface.created_body(step) if step is not None else None
    here = order.get(step.Name, len(order)) if step is not None else len(order)
    found = {}
    for body in bodies.present_bodies(doc):
        if body is mine:
            continue
        last = None
        for obj in body.Group:
            if order.get(obj.Name, here) < here and hasattr(obj, "Shape"):
                if obj.isDerivedFrom("PartDesign::Feature"):
                    last = obj
            if obj is body.Tip:
                break  # (rolled back: what comes after is not there now)
        if last is None:
            continue
        found[body.Name] = (body, last)
    return found


def visible(doc, step=None):
    """[(body, "")]: the visible bodies a new All goes through."""
    found = []
    for body, _last in candidates(doc, step).values():
        try:
            if bodies.is_shown(body) and not body.Shape.isNull() and body.Shape.Faces:
                found.append((body, ""))
        except Exception:
            continue
    return found


def left_out(doc, step, refs):
    """The names of the bodies there are that are not among the picks `refs`."""
    taken = {b.Name for b in (bodies.body_of(o) for o, _s in refs) if b is not None}
    return sorted(set(candidates(doc, step)) - taken)


def follow(step):
    """Bring the links of an All step in line with the timeline. True when they changed."""
    from . import surface

    doc = step.Document
    now = candidates(doc, step)
    links = surface.refs_of(step, "Refs2")
    had = {}
    for obj, _sub in links:
        body = bodies.body_of(obj)
        if body is not None:
            had[body.Name] = obj
    meta = bodies.load_meta(step, surface.META)
    out = meta.get(LEFT_OUT)
    if out is None:  # a step from before: the bodies it does not link were hidden then
        out = sorted(set(now) - set(had))
    out = list(out)
    wanted = []
    for name, (body, last) in now.items():
        if name in had:
            wanted.append(last)
            continue
        if name in out:
            continue
        if step in last.OutListRecursive:
            continue  # it is made from this very surface
        if bodies.is_shown(body):
            wanted.append(last)
        else:
            out.append(name)
    if not wanted:
        return False  # (nothing left: the step says so with what it has)
    if out != meta.get(LEFT_OUT):
        meta[LEFT_OUT] = out
        bodies.save_meta(step, surface.META, meta)
    if {o.Name for o in wanted} == {o.Name for o in had.values()} and len(wanted) == len(links):
        return False
    step.Refs2 = [(o, "") for o in wanted]
    return True


def resolve_all(doc):
    """follow() for every All step of the design (timeline_ops._resolve_patterns, which runs
    before and after a recompute, as for patterns and Combine). True when one changed."""
    changed = False
    for step in doc.findObjects("PartDesign::FeaturePython"):
        try:
            if goes_through_all(step) and follow(step):
                changed = True
        except Exception as exc:
            warn("surface Extrude, All: %s" % exc)
    return changed
