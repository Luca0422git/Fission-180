# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which bodies show an old shape: FreeCAD keeps a body's last good solid when one of its steps
fails, so every tool that looks at it (sizes, checks, pictures, files) showed that solid as if it
were the design of now (blind round 1: a plate made 40 mm wide was checked as 60). Said in one
place: the executor puts line() before the answers of LOOKS_AT_SHAPES."""

import math
import time

from .. import shape_box, shape_id, warn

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
        box, before = shape_box.plain(one), shape_box.plain(other)  # (not as they are drawn)
        return (
            abs(one.Volume - other.Volume) <= 1e-6 * max(1.0, abs(other.Volume))
            and box.getPoint(0).isEqual(before.getPoint(0), 1e-6)
            and box.getPoint(6).isEqual(before.getPoint(6), 1e-6)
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


_LIMITS = {}  # (design, step) -> (what it was asked with, the size found)
_SECONDS = 2.0  # for the whole search; a part on which one try takes long is not searched


def largest_blend(step):
    """The largest size (mm) a red Fillet or Chamfer can have on the part as it is now, a little
    under the limit, or None (another step, no size works, or it would take long). Blind round 1:
    "try a smaller size" without a number cost an AI several tries."""
    try:
        fillet = step.TypeId == "PartDesign::Fillet"
        if not fillet and (step.TypeId != "PartDesign::Chamfer" or step.ChamferType != "Equal distance"):
            return None
        base = step.Base[0].Shape
        size = float(step.Radius if fillet else step.Size)
        wanted = [str(name).rsplit(".", 1)[-1] for name in step.Base[1]]
        key = (shape_id.of(base), size, tuple(wanted), bool(step.UseAllEdges))
        slot = (step.Document.Name, step.Name)
        if slot in _LIMITS and _LIMITS[slot][0] == key:
            return _LIMITS[slot][1]
        if step.UseAllEdges:
            edges = list(base.Edges)
        else:
            edges = []
            for name in wanted:
                found = base.getElement(name)
                edges += found.Edges if found.ShapeType == "Face" else [found]
        limit = _search("fillet" if fillet else "chamfer", base, edges, size)
        if len(_LIMITS) >= 16:  # (each keeps its part's shape)
            _LIMITS.pop(next(iter(_LIMITS)))
        _LIMITS[slot] = (key, limit)
        return limit
    except Exception:
        return None


def _search(kind, base, edges, size):
    """The sizes close in on the limit, and a hair above it lie those that OpenCASCADE never comes back from (4.0002 mm
    on the end of a 4 mm rod): one it may not come back from is tried in the program beside this one first, and after
    the first that did not only those that are surely none."""
    from .. import blend_beside, edge_faces, fillet_sets

    numbers = [edge_faces.edge_number(base, edge) for edge in edges]
    lost, spent = [], [0.0]  # (the seconds of work here; those of the program beside this one are not the part's)

    def blended(value):
        began = time.monotonic()
        try:
            return base.makeFillet(value, edges) if kind == "fillet" else base.makeChamfer(value, edges)
        finally:
            spent[0] += time.monotonic() - began

    def items(value):
        return [(number, value, value) for number in numbers]

    def works(value):
        try:
            made = blend_beside.made(kind, base, items(value), lambda: blended(value), _SECONDS)
            return not made.isNull() and made.isValid() and made.Volume > 0
        except fillet_sets.KernelError:
            lost.append(value)
            return False
        except Exception:
            return False

    began = time.monotonic()
    low, high = 0.0, size
    for turn in range(12):
        middle = (low + high) / 2.0
        if (not lost or blend_beside.harmless(kind, base, items(middle))) and works(middle):
            low = middle
        else:
            high = middle
        if spent[0] > _SECONDS or (turn == 0 and spent[0] > _SECONDS / 8) or time.monotonic() - began > 3 * _SECONDS:
            break
    if low <= 0:
        return None
    step = 10.0 ** (math.floor(math.log10(low)) - 1)  # (two figures: 19 of 19.99, 0.34 of 0.349)
    shown = round(math.floor(low / step + 1e-9) * step, 6)
    return shown if works(shown) else None


def _limit_words(doc, ident):
    step = doc.getObject(ident)
    limit = largest_blend(step) if step is not None else None
    if not limit:
        return ""
    word = "radius" if step.TypeId == "PartDesign::Fillet" else "distance"
    return " %s's %s: %g mm fits the part as it is now." % (step.Label, word, limit)


def _looked_at(doc, args):
    """The bodies and steps an answer is about (of, bodies), or None: the whole design."""
    wanted = [args.get("of")] + list(args.get("bodies") or [])
    wanted = [w for w in wanted if isinstance(w, str)]
    out = []
    for name in wanted:
        found = doc.getObject(name)
        found = [found] if found is not None else doc.getObjectsByLabel(name)
        if len(found) != 1:
            return None
        out.append(found[0])
    return out or None


def _uses(obj, idents):
    """Whether what `obj` shows was made with one of these steps."""
    tip = getattr(obj, "Tip", None) if obj.TypeId == "PartDesign::Body" else obj
    return tip is None or tip.Name in idents or any(o.Name in idents for o in tip.OutListRecursive)


def line(doc, args=None):
    """ "OUT OF DATE: ..." for the head of an answer, or "" when what it is about is as it should
    be. args: the call's (a query of the step before the failed one is current: blind round 2)."""
    old = bodies(doc)
    if not old:
        return ""
    try:
        about = _looked_at(doc, args or {})
        since = {row["since"] for row in old}
        if about is not None and not any(_uses(obj, since) for obj in about):
            return ""
    except Exception as exc:
        warn("AI: what the answer is about could not be read: %s" % exc)
    by_step = {}
    without = all(_shown_without(doc, ident) for ident in {row["since"] for row in old})
    for row in old:
        by_step.setdefault((row["since"], row["step"]), []).append(row["label"])
    told = []
    for (ident, step), labels in list(by_step.items())[:3]:
        names = ", ".join(labels[:4]) + (" and %d more" % (len(labels) - 4) if len(labels) > 4 else "")
        name = step if step == ident else "%s (%s)" % (step, ident)
        told.append("%s since %s failed" % (names, name))
    text = "OUT OF DATE: %s. What follows is %s: repair that step first (get_step, edit_step)." % (
        "; ".join(told),
        "the shape without that step and those after it"
        if without
        else "the last good shape, not the design as it is now",
    )
    return text + _limit_words(doc, old[0]["since"])
