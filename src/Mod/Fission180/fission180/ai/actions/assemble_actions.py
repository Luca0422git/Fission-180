# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI actions for bodies and components (new, activate), joints (joints.py: the same code
as the Joint dialog: a pick on each component, a snap point on it, align, solve), Ground,
Physical Material (material.py) and Appearance (appearance.py)."""

import math
import re
import time

import FreeCAD as App

from .. import assembly_facts as facts
from .. import bridge_core
from ... import warn
from ..executor import UserError, json_result
from . import action


@action("new_component")
def new_component(ctx, args):
    from ... import components

    doc = ctx.need_doc(create=True)
    parent = None
    if args.get("parent"):
        parent = ctx.resolve(args["parent"], "component")
        if not components.is_component(parent):
            raise UserError("%r is not a component." % args["parent"])

    def work():
        part = components.new_component(doc, args.get("label"), parent)
        body = components.new_body_in(doc, part)
        return part, body

    part, body = ctx.change(work)
    components.activate_body(body)
    ctx.host.set_active_body(body)
    return bridge_core.result(
        "Done: new component %r (id %r) with the body %r; it is the active component: the "
        "next sketches go into it." % (part.Label, part.Name, body.Name)
    )


@action("new_body")
def new_body(ctx, args):
    from ... import bodies, components

    doc = ctx.need_doc(create=True)
    current = ctx.host.find_body(doc)

    def work():
        if current is not None:
            container = components.container_of(current)
            if container is not None:
                return components.new_body_in(doc, container, label=args.get("label"))
        return bodies.new_body(doc, args.get("label"), like=current)

    body = ctx.change(work)
    ctx.host.set_active_body(body)
    return bridge_core.result(
        "Done: new body %r (id %r), the active body now." % (body.Label, body.Name)
    )


@action("activate")
def activate(ctx, args):
    from ... import bodies, components

    obj = ctx.resolve(args["target"])
    if components.is_component(obj):
        components.set_active(obj)
        body = components.preferred_body(obj.Document, obj)
        if body is None:
            body = components.new_body_in(obj.Document, obj)
        ctx.host.set_active_body(body)
        return bridge_core.result(
            "The active component is now %s (body %s)." % (obj.Label, body.Name)
        )
    body = obj if bodies.is_body(obj) else bodies.body_of(obj)
    if body is None:
        raise UserError("%r is not a body, a step in one, or a component." % args["target"])
    components.activate_body(body)
    ctx.host.set_active_body(body)
    return bridge_core.result("The active body is now %s (id %r)." % (body.Label, body.Name))


# -- joints -------------------------------------------------------------------------------------
def _body_with(side, found):
    """Which of a component's bodies a side means: the one its selector (or corner) picks one
    element of, else the first."""
    from ... import joints
    from ..ops import selectors

    if len(found) == 1:
        return found[0]
    for body in found:
        try:
            shape, _local = joints.geometry(body)
            if "vertex" in side:
                probe, place = App.Vector(*side["vertex"]), body.getGlobalPlacement()
                if any((place.multVec(v.Point) - probe).Length < 1e-6 for v in shape.Vertexes):
                    return body
                continue
            kind = "faces" if "face" in side else "edges"
            picked = side["face" if "face" in side else "edge"]
            names, _note = selectors.select_in_design(
                shape, picked, kind, joints.global_placement(body), lambda n: _one_of(shape, n)
            )
            if len(names) == 1:
                return body
        except Exception:
            continue
    return found[0]


def _one_of(shape, names):
    """The names, or only the first when all are pieces of one round edge or one round face: a
    STEP file often has a hole in halves, and either half gives the same middle and axis."""
    if len(names) < 2:
        return names
    first = None
    try:
        for name in names:
            piece = shape.getElement(name)
            round_one = piece.Surface if name.startswith("Face") else piece.Curve
            if round_one.TypeId not in ("Part::GeomCircle", "Part::GeomCylinder"):
                return names
            axis, middle = App.Vector(round_one.Axis).normalize(), App.Vector(round_one.Center)
            if first is None:
                first = (round_one.TypeId, round_one.Radius, axis, middle)
                continue
            apart = middle - first[3]
            if round_one.TypeId == "Part::GeomCylinder":
                apart = apart - first[2] * apart.dot(first[2])
            if (
                round_one.TypeId != first[0]
                or abs(round_one.Radius - first[1]) > 1e-6
                or abs(abs(axis.dot(first[2])) - 1.0) > 1e-9
                or apart.Length > 1e-6
            ):
                return names
    except Exception:
        return names
    return names[:1]


# a snap point by another word: the middle of a round edge is its "circle", of a line "midpoint"
_SAME_SNAP = {"centre": ("circle", "midpoint"), "circle": ("centre",), "midpoint": ("centre",)}


def _part_and_pick(ctx, side, what):
    from ... import bodies, components, joints
    from ..ops import selectors

    obj = ctx.resolve(side["component"], "component or body")
    part = joints.part_of(obj)
    if part is None:
        raise UserError(
            "%s: %r is not a component or body joints can move." % (what, side["component"])
        )
    if "joint_origin" in side:  # (wave 8) a joint origin made with joint_origin
        origin = ctx.resolve(side["joint_origin"], "joint origin")
        if not joints.is_joint_origin(origin):
            raise UserError("%s: %r is not a joint origin." % (what, side["joint_origin"]))
        if joints.part_of(origin) is not part:
            raise UserError(
                "%s: the joint origin %s is not on %s." % (what, origin.Label, part.Label)
            )
        pick = joints.Pick(part, origin, "", None)
        snaps = joints.snap_candidates(pick)
        if not snaps:
            raise UserError("%s: the joint origin %s has no place." % (what, origin.Label))
        return pick, snaps[0]
    if components.is_component(part):
        body = obj if bodies.is_body(obj) else None
        if body is None:
            found = [  # (not a body a join used up: blind round 1, "Box" for the box's body)
                b
                for b in components.present_bodies_in(obj.Document, part, recursive=True)
                if bodies.has_solid(b)
            ]
            if not found:
                raise UserError("%s: %s has no solid body." % (what, part.Label))
            body = _body_with(side, found)
    else:
        body = obj if bodies.is_body(obj) else bodies.body_of(obj) or part
    shape, _local = joints.geometry(body)
    element = ""
    if "face" in side or "edge" in side:
        kind = "faces" if "face" in side else "edges"
        picked = dict(side["face" if "face" in side else "edge"])
        wanted = picked.pop("count", None)  # (the pieces of one round edge count as one)
        place = joints.global_placement(body)
        names, _note = selectors.select_in_design(
            shape, picked, kind, place, lambda found: _one_of(shape, found)
        )
        if len(names) != 1 and wanted is not None:
            names, _note = selectors.select_in_design(shape, dict(picked, count=wanted), kind, place)
        if len(names) != 1:
            raise UserError(
                "%s: the selector must pick one element of %s (it picked %d)."
                % (what, body.Label, len(names))
            )
        element = names[0]
    elif "vertex" in side:
        probe = App.Vector(*side["vertex"])
        place = body.getGlobalPlacement()
        for i, vertex in enumerate(shape.Vertexes, start=1):
            if (place.multVec(vertex.Point) - probe).Length < 1e-6:
                element = "Vertex%d" % i
        if not element:
            raise UserError("%s: %s has no corner at %s." % (what, body.Label, side["vertex"]))
    else:
        raise UserError(
            "%s: give face, edge or vertex (where on %s the joint sits)." % (what, body.Label)
        )
    point = App.Vector(*side["point"]) if "point" in side else None
    pick = joints.Pick(part, body, element, point)
    snaps = joints.snap_candidates(pick)
    if not snaps:
        raise UserError("%s: no snap point on that element." % what)
    if "snap" in side:
        wanted = []
        for word in (side["snap"],) + _SAME_SNAP.get(side["snap"], ()):
            wanted = wanted or [s for s in snaps if s["kind"] == word]
        if not wanted:
            raise UserError(
                "%s: that element has no %s snap (it has %s)."
                % (what, side["snap"], ", ".join(sorted({s["kind"] for s in snaps})))
            )
        snap = joints.nearest_snap(wanted, point)
    else:
        snap = joints.nearest_snap(snaps, point)
    return pick, snap


def _moved_words(part, was):
    """Where a component went, also when it was turned: a joint faces the two picks to each
    other, and "now at [0, 0, 0]" of a shaft turned upside down on the spot told an agent
    nothing had happened to it (the hunt of 2026-12-21)."""
    now = part.Placement
    # (+ 0.0: no "-0")
    text = "%s (now at [%.6g, %.6g, %.6g]" % (
        (part.Label,) + tuple(round(v, 6) + 0.0 for v in now.Base)
    )
    turn = now.Rotation.multiply(was.Rotation.inverted())
    angle = math.degrees(turn.Angle)
    if min(angle, 360.0 - angle) > 0.01:
        axis = tuple(round(v, 4) + 0.0 for v in turn.Axis)
        text += ", turned %.6g degrees about [%.4g, %.4g, %.4g]" % ((angle,) + axis)
        if abs(angle - 180.0) < 0.01:
            text += ": flip turns it over the other way"
    return text + ")"


# -- joint limits --------------------------------------------------------------------------------
_LIMIT_KEYS = ("min", "max", "rest")
_MOTIONS = (("angle", "degrees", "angle"), ("slide", "mm", "length"))


def _check_limits(kind, given):
    """The limits asked for ({"angle": {min, max, rest}, "slide": {...}}) suit the joint type."""
    from ...joints_core import ANGLE_LIMITS, LENGTH_LIMITS

    for motion, types in (("angle", ANGLE_LIMITS), ("slide", LENGTH_LIMITS)):
        if given.get(motion) and kind not in types:
            raise UserError(
                "A %s joint takes no %s limits (%s joints do)."
                % (kind, motion, " and ".join(sorted(types)))
            )


def _set_limits(joint, given, formulas=None):
    """Set the limits given; the others stay (null switches one off). formulas: {motion:
    {key: text}} for the ones that follow a parameter."""
    from ... import joints

    now = joints.limits(joint)
    follow = joints.limit_formulas(joint)
    sets = {}
    for motion, _unit, _kind in _MOTIONS:
        new = given.get(motion)
        if not new:
            continue
        sets[motion] = dict(now[motion], **new)
        low, high = sets[motion]["min"], sets[motion]["max"]
        if low is not None and high is not None and low > high:
            raise UserError("limits.%s: min %.6g is above max %.6g." % (motion, low, high))
        follow[motion] = {k: v for k, v in follow[motion].items() if k not in new}
        follow[motion].update((formulas or {}).get(motion, {}))
    joints.set_limits(joint, **sets)
    joints.set_limit_formulas(joint, **{motion: follow[motion] for motion in sets})


def _limit_formulas_of(ctx):
    """The limits of the call given as a parameter's name, taken off ctx.untied."""
    found = {}
    for motion, _unit, _kind in _MOTIONS:
        for key in _LIMIT_KEYS:
            tied = ctx.untied.pop("limits.%s.%s" % (motion, key), None)
            if tied is not None:
                found.setdefault(motion, {})[key] = tied[0]
    return found


def _limit_words(joint):
    """"limits 0 to 180 degrees" of a joint that has them ("" for none)."""
    text = facts.limits_text(joint)
    return "limits " + text if text else ""


_JOINT_SET = ("limits", "offset", "angle", "flip")


def joint_keys(joint):
    """What an edit of this joint takes: get_step says these, and edit_joint and edit_step take
    them (get_step offered an as-built joint's flip, and both refused it: blind round 2)."""
    from ... import joints

    if getattr(joint, "Fission180Type", "") != "AsBuiltJoint":
        return _JOINT_SET
    return () if joints.fusion_type(joint) == "rigid" else ("limits", "flip")


def edit_joint(ctx, joint, changes):
    """edit_joint, and edit_step on a joint: its limits; its offset, angle and flip (what Edit
    Joint shows)."""
    from ... import joints
    from .. import formulas as texts
    from ..catalog import spellings

    doc = joint.Document
    slides = joints.has_slide(joint) and not joints.has_angle(joint)
    changes = spellings.joint_changes(changes, slides)
    wrong = [k for k in changes if k not in _JOINT_SET]
    built = getattr(joint, "Fission180Type", "") == "AsBuiltJoint"
    not_here = [k for k in changes if k in _JOINT_SET and k not in joint_keys(joint)]
    if not_here:
        raise UserError(
            "%s is an as-built joint: its parts stand where they were put, so it has no %s. %s"
            % (
                joint.Label,
                " and no ".join(not_here),
                "It holds them still: there is nothing to set."
                if not joint_keys(joint)
                else "It takes limits, and flip (a positive angle or slide the other way). "
                "drive_joint turns or slides it.",
            )
        )
    if wrong or not changes:
        raise UserError(
            "%sA joint's set takes limits ({\"angle\": {\"min\": 0, \"max\": 180}}; slide in mm; null "
            "switches one off), offset [x, y, z], angle and flip. To turn or slide it: "
            "drive_joint." % ("%s: not known here. " % ", ".join(wrong) if wrong else "")
        )
    given, follow = {}, {}
    if "limits" in changes:
        for motion, _unit, kind in _MOTIONS:
            side = (changes["limits"] or {}).get(motion)
            if side == {}:  # (none of this motion's limits)
                given[motion] = {k: None for k in _LIMIT_KEYS}
            side = side or {}
            unknown = [k for k in side if k not in _LIMIT_KEYS]
            if unknown:
                raise UserError("limits.%s takes min, max and rest, not %s." % (motion, unknown[0]))
            for key, value in side.items():
                formula = None
                if isinstance(value, str):
                    try:
                        value, formula = texts.read(doc, value, kind)
                    except Exception as exc:
                        raise UserError("limits.%s.%s: %s" % (motion, key, exc))
                given.setdefault(motion, {})[key] = value
                if formula:
                    follow.setdefault(motion, {})[key] = formula
        extra = [k for k in (changes["limits"] or {}) if k not in ("angle", "slide")]
        if extra or not given:
            raise UserError("limits takes angle and / or slide, each {min, max, rest}.")
        _check_limits(joints.fusion_type(joint), given)
    offset, tied = ({}, {}) if built else _joint_offset(ctx, changes)
    before = facts.places(doc)

    def work():
        def apply():
            if offset:
                kept = {k: v for k, v in joints.offset_formulas(joint).items() if k not in offset}
                joints.set_offset(joint, **offset)
                joints.set_offset_formulas(joint, dict(kept, **tied), joints.offsets(joint))
            if built and "flip" in changes:
                joints.turn_axis_over(joint, bool(changes["flip"]))
            if given:
                _set_limits(joint, given, follow)
            code = joints.align(joint) if offset else joints.solve(doc)
            if code == 0:
                joints.keep_in_limits(joint)
            joints.save_baseline(doc)
            return code

        return _joint_error(apply)

    code = ctx.change(work)
    text = "Done: %s (%s joint, %s): %s. It %s." % (
        joint.Label,
        joints.fusion_type(joint),
        " - ".join(p.Label for p in (joints.part1(joint), joints.part2(joint)) if p is not None),
        _limit_words(joint) or "no limits",
        ("" if joints.fusion_type(joint) == "rigid" else "stands ") + facts.value_text(joint),
    )
    problem = joints.solve_message(code)
    text += " " + problem if problem else ""
    text += facts.way_text(joint) if set(changes) & {"flip", "limits"} else ""
    text += facts.offset_text(joint) if offset else ""
    return ctx.done(text + facts.moved_text(doc, before), doc)


def _joint_offset(ctx, args):
    """({x, y, z, angle, flip} given, {key: formula} of those given as a parameter: the joint
    follows it, as one typed in the dialog; it was worked out once: blind round 3)."""
    from .. import formulas as texts

    offset, follow = {}, {}
    given = list(zip("xyz", args["offset"])) if "offset" in args else []
    given += [("angle", args["angle"])] if "angle" in args else []
    for i, (key, value) in enumerate(given):
        tied = ctx.untied.pop("angle" if key == "angle" else "offset[%d]" % i, None)
        formula = tied[0] if tied else None
        if isinstance(value, str):  # (edit_step's set: not read yet)
            try:
                value, formula = texts.read(ctx.doc, value, "angle" if key == "angle" else "length")
            except Exception as exc:
                raise UserError("%s: %s" % ("angle" if key == "angle" else "offset", exc))
        offset[key] = value
        if formula:
            follow[key] = formula
    if "flip" in args:
        offset["flip"] = bool(args["flip"])
    return offset, follow


@action("joint")
def joint(ctx, args):
    from ... import joints

    doc = ctx.need_doc()
    pick1, snap1 = _part_and_pick(ctx, args["first"], "first")
    pick2, snap2 = _part_and_pick(ctx, args["second"], "second")
    kind = args.get("type", "rigid")
    offset, tied = _joint_offset(ctx, args)
    limits = args.get("limits") or {}
    _check_limits(kind, limits)
    axes = {k: args[k] for k in ("rotate", "slide") if k in args}
    before = {p.Name: App.Placement(p.Placement) for p in (pick1.part, pick2.part)}

    def work():
        try:
            made = joints.create_joint(
                doc, kind, pick1, snap1, pick2, snap2, offset or None, axes or None
            )
            if tied:
                joints.set_offset_formulas(made, tied, joints.offsets(made))
            if limits:
                _set_limits(made, limits, _limit_formulas_of(ctx))
            code = joints.align(made, first=True)
        except joints.JointError as exc:
            raise UserError(str(exc))
        if code == 0:
            joints.keep_in_limits(made)
        return made, code

    made, code = ctx.change(work)
    moved = [p for p in (pick1.part, pick2.part) if not p.Placement.isSame(before[p.Name], 1e-9)]
    said = _limit_words(made)
    text = "Done: %s joint between %s and %s%s. Its id is %r." % (
        kind,
        pick1.part.Label,
        pick2.part.Label,
        ", " + said if said else "",
        made.Name,
    )
    if moved:
        text += " Moved: %s." % "; ".join(_moved_words(p, before[p.Name]) for p in moved)
    problem = joints.solve_message(code)
    text += " " + (problem or "It holds.")
    if args.get("limits"):
        text += " Limits %s." % facts.limits_text(made)
    text += facts.way_text(made) + facts.offset_text(made) + facts.drag_text(made)
    if kind != "rigid" or moved:
        hits = facts.overlaps_between(doc, pick1.part, pick2.part)
        if hits:
            text += (
                " Warning: %s there. If they should lie against each other, flip: %s (undo, or "
                "edit_joint) turns %s over, or pick its other side."
                % (
                    facts.overlap_text(hits),
                    "false" if args.get("flip") else "true",
                    pick1.part.Label,
                )
            )
    text += _whole_component(ctx, [args["first"]["component"], args["second"]["component"]])
    return _told(text + facts.twin_text(made))


def _told(text):
    """A joint changes no solid: the list of every body's volume the other tools end with was
    most of these answers, and said nothing."""
    return bridge_core.result(text)


def _whole_component(ctx, idents):
    """A body named as one side of a joint, in a component with other bodies: the joint moves
    them all, said (a mirrored finger jointed by its name moved the finger it was made from)."""
    from ... import bodies, components, joints

    said = ""
    for ident in idents:
        obj = ctx.resolve(ident, "component or body")
        part = joints.part_of(obj)
        if not bodies.is_body(obj) or part is None or part is obj:
            continue
        others = [
            b.Label
            for b in components.bodies_in(obj.Document, part)
            if b is not obj and bodies.has_solid(b)
        ]
        if others:
            said += (
                " Note: %s is a body inside the component %s: the joint moves all of it (%s too). "
                "To move %s by itself, undo and give it a component of its own first "
                "(components_from_bodies)." % (obj.Label, part.Label, ", ".join(others), obj.Label)
            )
    return said


@action("edit_joint")
def edit_joint_tool(ctx, args):
    joint = _joint(ctx, args["joint"], "joint")
    return edit_joint(ctx, joint, {k: v for k, v in args.items() if k != "joint"})


_WAY_SECONDS = 4.0


def _on_the_way(joint, was):
    """What overlaps between where the joint stood and where it went (a hinge was clear at 0
    and at 180, and its leaves went through each other at 135: blind round 2). Leaves the joint
    where it was."""
    from ... import joints

    now = facts.joint_value(joint)
    doc, began, hits, clear = joint.Document, time.monotonic(), [], []
    there = {(a, b) for a, b, _v in facts.overlaps(doc)}
    try:
        for part in (0.5, 0.25, 0.75):
            if time.monotonic() - began > _WAY_SECONDS:
                break
            at = {k: was.get(k, v) + (v - was.get(k, v)) * part for k, v in now.items()}
            joints.drive(joint, at.get("angle_deg"), at.get("slide_mm"))
            rows = [r for r in facts.overlaps(doc) if (r[0], r[1]) not in there]
            (hits if rows else clear).append((at, rows))
    except Exception as exc:
        warn("AI: %s on the way: %s" % (joint.Label, exc))
        return ""
    finally:
        joints.drive(joint, now.get("angle_deg"), now.get("slide_mm"))

    def value(at):
        return "%.4g" % at.get("angle_deg", at.get("slide_mm", 0.0))

    if hits:
        at, rows = max(hits, key=lambda h: max(r[2] for r in h[1]))
        return " Warning: on the way there, at %s, %s." % (value(at), facts.overlap_text(rows))
    if clear:
        seen = ", ".join(sorted((value(a) for a, _r in clear), key=float))
        return " On the way (looked at %s) nothing else overlaps." % seen
    return ""


@action("drive_joint")
def drive_joint(ctx, args):
    from ... import joints

    doc = ctx.need_doc()
    obj = ctx.resolve(args["joint"], "joint")
    if not joints.is_joint(obj):
        raise UserError("%r is not a joint." % args["joint"])
    moves = args.get("angle") is not None or args.get("slide") is not None
    if moves and joints.is_locked(obj) and args.get("lock") is not False:
        raise UserError("%s is locked: give lock: false to move it." % obj.Label)

    before = facts.places(doc)
    was, on_the_way = facts.joint_value(obj), []
    values = {j.Name: facts.joint_value(j) for j in joints.joints(doc) if j is not obj}

    def work():
        try:
            if args.get("lock") is False:
                joints.set_locked(obj, False)
            if not moves:
                got = tuple(joints.value(obj)) + (None,)
            else:
                # (wave 8) the Drive Joints dialog's code: with contact sets on, the parts stop
                # where they touch (joints.drive_until_contact; plain drive() went through them)
                got = joints.drive_until_contact(obj, args.get("angle"), args.get("slide"))
            if args.get("interference") and moves and got[2] is None:
                on_the_way.append(_on_the_way(obj, was))
            if args.get("lock"):
                joints.set_locked(obj)
            return got
        except joints.JointError as exc:
            raise UserError(str(exc))

    angle, slide, hit = ctx.change(work)
    got = None if hit is not None else (angle, slide)
    stops = joints.past_limits(obj, args.get("angle"), args.get("slide"), got)
    text = "Done: %s %s." % (obj.Label, facts.value_text(obj, was))
    for asked, has, word in (
        ("angle", joints.has_angle(obj), "turn"),
        ("slide", joints.has_slide(obj), "slide"),
    ):
        if asked in args and not has:
            text += " A %s joint does not %s: %s was not used." % (
                joints.fusion_type(obj),
                word,
                asked,
            )
    if stops:
        text += " " + stops
    if hit is not None:
        text += " %s and %s touch: the motion stopped there (contact is on)." % (
            hit[0].Label,
            hit[1].Label,
        )
    text += facts.moved_text(doc, before, turn=facts.driven(obj, was))
    others = [
        "%s (%s) now %s" % (j.Label, j.Name, facts.value_text(j))
        for j in joints.joints(doc)
        if j.Name in values and facts.joint_value(j) != values[j.Name]
    ]
    if others:
        text += " Other joints: %s." % "; ".join(others[:8])
    if args.get("interference"):
        text += " There, %s." % facts.overlap_text(facts.overlaps(doc))
        text += "".join(on_the_way)
    if "lock" in args:
        text += " It is %s." % ("locked there" if joints.is_locked(obj) else "free to move")
    return ctx.done(text, doc)  # (where the moved bodies stand now)


@action("ground")
def ground(ctx, args):
    from ... import joints

    ctx.need_doc()
    obj = ctx.resolve(args["component"], "component or body")
    part = joints.part_of(obj)
    if part is None:
        raise UserError("%r is not a component or body." % args["component"])
    on = args.get("ground", True)
    if args.get("pin") is not None:
        ctx.change(lambda: _joint_error(lambda: joints.pin(part, bool(args["pin"]))))
        return bridge_core.result(
            "%s is %s." % (part.Label, "pinned" if joints.is_pinned(part) else "not pinned")
        )

    def work():
        try:
            return joints.ground(part) if on else joints.unground(part)
        except joints.JointError as exc:
            raise UserError(str(exc))

    ctx.change(work)
    return bridge_core.result("%s is %s." % (part.Label, "grounded" if on else "not grounded"))


@action("move_to_component")
def move_to_component(ctx, args):
    from ... import components, joints, timeline_ops

    doc = ctx.need_doc()
    moving = []
    for ident in args["targets"]:
        obj = ctx.resolve(ident, "body or component")
        if not components.is_component(obj):
            obj = _body_of(obj) or obj
        if not (components.is_component(obj) or components.is_body(obj)):
            raise UserError("%s is not a body or component." % ident)
        moving.append(obj)
    target = None
    if args.get("component"):
        target = ctx.resolve(args["component"], "component")
        if not components.is_component(target):
            raise UserError("%s is not a component." % args["component"])
    why = components.why_not_into(target, moving)
    if why:
        raise UserError(why)

    def holding():
        return {j.Name for j in joints.joints(doc) if not getattr(j, "Suppressed", False)}

    before = holding()

    def work():
        moved = [o.Label for o in moving if components.place(o, target)]
        if moved:
            components.keep_root_origin(doc)
        timeline_ops.recompute(doc)
        return moved

    moved = ctx.change(work)
    where = target.Label if target is not None else "the design's top level"
    if not moved:
        return bridge_core.result("They are in %s already." % where)
    text = "%s moved into %s." % (", ".join(moved), where)
    off = [doc.getObject(n).Label for n in sorted(before - holding()) if doc.getObject(n)]
    if off:
        text += " Switched off, as both sides are in one component now: %s." % ", ".join(off)
    return bridge_core.result(text)


def _body_of(obj):
    from ... import bodies

    try:
        return bodies.body_of(obj)
    except Exception:
        return None


@action("find_bodies")
def find_bodies(ctx, args):
    import FreeCAD as App

    from ... import components, selection_tools

    doc = ctx.need_doc()
    found = sorted(selection_tools.sizes(doc), key=lambda row: row[1])
    if "min_size" in args or "max_size" in args:
        high = args["max_size"] if "max_size" in args else float("inf")
        low = args.get("min_size", 0.0)
        if low > high:
            raise UserError("min_size is above max_size.")
        kept = {b.Name for b in selection_tools.between(found, low, high)}
        found = [row for row in found if row[0].Name in kept]
    if args.get("inside"):
        a, b = App.Vector(*args["inside"][:3]), App.Vector(*args["inside"][3:])
        size = [abs(v) for v in (b - a)]
        box = selection_tools.Boundary("box", (a + b) / 2.0, size=size)
        if box.is_empty():
            raise UserError("inside is a box with no room in it: give two opposite corners.")
        shapes = [(body, selection_tools.shape_of(body)) for body, _size in found]
        kept = {b.Name for b in selection_tools.by_boundary(shapes, box)}
        found = [row for row in found if row[0].Name in kept]
    rows = []
    for body, size in found:
        home = components.container_of(body)
        row = {"id": body.Name, "label": body.Label, "size_mm": round(size, 3)}
        if home is not None:
            row["component"] = home.Label
        rows.append(row)
    return json_result({"count": len(rows), "bodies": rows})


# -- wave 8 (ai-design): the rest of ASSEMBLE --------------------------------------------------
def _part(ctx, ident, what):
    """The component (or loose body) joints move, for an id of it or of something in it."""
    from ... import joints

    obj = ctx.resolve(ident, "component or body")
    part = joints.part_of(obj)
    if part is None:
        raise UserError("%s: %r is not a component or body joints can move." % (what, ident))
    return part


def _parts(ctx, idents, what):
    found = []
    for i, ident in enumerate(idents):
        part = _part(ctx, ident, "%s[%d]" % (what, i))
        if any(p is part for p in found):
            raise UserError("%s: %s is listed twice (%r)." % (what, part.Label, ident))
        found.append(part)
    return found


def _xyz(v):
    """[x, y, z] rounded to a micrometre (no -6.7e-16 for a zero)."""
    return "[%s]" % ", ".join("%.6g" % (round(c, 6) + 0.0) for c in (v.x, v.y, v.z))


def _where(parts):
    return "; ".join("%s at %s" % (p.Label, _xyz(p.getGlobalPlacement().Base)) for p in parts)


def _joint_error(fn):
    from ... import joints

    try:
        return fn()
    except joints.JointError as exc:
        raise UserError(str(exc))


def _same_axis(pick, snap, parts):
    """ " The same axis on Leaf: {...}" for a position picked on the pin between the two."""
    try:
        axis = snap["frame"].Rotation.multVec(App.Vector(0, 0, 1))
        found = facts.same_axis_face(parts, snap["point"], axis)
        if found is None:
            return ""
        part, body, radius = found
        return (
            ' The same axis is on %s: position {"component": "%s", "face": {"type": "cylinder", '
            '"radius": %.6g, "count": 1}}.' % (part.Label, body.Name, radius)
        )
    except Exception as exc:
        warn("AI joint: %s" % exc)
        return ""


@action("as_built_joint")
def as_built_joint(ctx, args):
    from ... import joints

    doc = ctx.need_doc()
    parts = _parts(ctx, args["components"], "components")
    kind = args.get("type", "rigid")
    position = (None, None)
    if kind != "rigid":
        pick, snap = _part_and_pick(ctx, args["position"], "position")
        if not any(pick.part is p for p in parts):
            raise UserError(
                "position must be on one of the two components (%s, %s), not on %s.%s"
                % (parts[0].Label, parts[1].Label, pick.part.Label, _same_axis(pick, snap, parts))
            )
        position = (pick, snap)
    before = {p.Name: App.Placement(p.Placement) for p in parts}
    limits = args.get("limits") or {}
    _check_limits(kind, limits)

    def work():
        def make():
            # (the As-built Joint dialog's apply and OK: joints_ui.AsBuiltPanel)
            joint = joints.create_as_built_joint(doc, kind, parts[0], parts[1], *position)
            if args.get("flip") and kind != "rigid":
                joints.turn_axis_over(joint)
            if limits:
                _set_limits(joint, limits, _limit_formulas_of(ctx))
            code = joints.solve(doc)
            if code == 0:
                joints.keep_in_limits(joint)
            joints.go_to_rest(joint)
            joints.save_baseline(doc)
            return joint, code

        return _joint_error(make)

    joint, code = ctx.change(work)
    moved = [p for p in parts if not p.Placement.isSame(before[p.Name], 1e-6)]
    text = "Done: as-built %s joint between %s and %s, where they stand. Its id is %r." % (
        kind,
        parts[0].Label,
        parts[1].Label,
        joint.Name,
    )
    if moved:
        text += " Moved by the joint's limits or rest value: %s." % _where(moved)
    if position[1] is not None:
        at = position[1]["point"]
        text += " Its origin is at %s." % _xyz(at)
        if kind in ("revolute", "slider", "cylindrical", "pinslot", "planar"):
            # (the one a positive angle turns about: the joint's own z was the other way round
            # when the part that stays came first, against the next sentence)
            line = facts.positive_axis(joint) if joints.has_angle(joint) else None
            if line is None:
                line = joints.jcs_global(joint, 0).Rotation.multVec(App.Vector(0, 0, 1))
            text += " Its axis is along %s." % _xyz(line)
    problem = joints.solve_message(code)
    text += (" " + problem) if problem else " It holds."
    if args.get("limits"):
        text += " Limits %s." % facts.limits_text(joint)
    if kind != "rigid":
        text += facts.way_text(joint)
        text += " The other way: edit_joint flip. Next: drive_joint %s to move it." % joint.Name
        text += facts.drag_text(joint)
    text += _whole_component(ctx, args["components"])
    return _told(text + facts.twin_text(joint))


@action("joint_origin")
def joint_origin(ctx, args):
    from ... import joints

    doc = ctx.need_doc()
    if "joint_origin" in args["at"]:
        raise UserError("at: pick a face, edge or corner (a joint origin cannot sit on another).")
    pick, snap = _part_and_pick(ctx, args["at"], "at")
    offset = {}
    if "offset" in args:
        offset.update(x=args["offset"][0], y=args["offset"][1], z=args["offset"][2])
    if "angle" in args:
        offset["angle"] = float(args["angle"])
    if "flip" in args:
        offset["flip"] = bool(args["flip"])

    def work():
        # (the Joint Origin dialog's apply: joints_ui.JointOriginPanel)
        made = _joint_error(lambda: joints.create_joint_origin(doc, pick, snap, offset))
        doc.recompute()
        return made

    made = ctx.change(work)
    place = made.getGlobalPlacement()
    z = place.Rotation.multVec(App.Vector(0, 0, 1))
    import json

    use = json.dumps({"component": pick.part.Name, "joint_origin": made.Name})
    return _told(
        "Done: joint origin %r on %s at [%.6g, %.6g, %.6g], its Z along [%.4g, %.4g, %.4g]. Its "
        "id is %r; use it in joint or as_built_joint as %s."
        % (
            made.Label,
            pick.part.Label,
            place.Base.x,
            place.Base.y,
            place.Base.z,
            z.x,
            z.y,
            z.z,
            made.Name,
            use,
        ),
    )


@action("rigid_group")
def rigid_group(ctx, args):
    from ... import joints

    doc = ctx.need_doc()
    parts = _parts(ctx, args["components"], "components")
    include = bool(args.get("include_children", True))

    def work():
        def make():
            # (the Rigid Group dialog's apply and OK: joints_ui.RigidGroupPanel)
            group = joints.create_rigid_group(doc, parts, include)
            code = joints.solve(doc)
            joints.save_baseline(doc)
            return group, code

        return _joint_error(make)

    group, code = ctx.change(work)
    problem = joints.solve_message(code)
    return _told(
        "Done: rigid group %r (id %r) locks %s together where they stand; they now move as "
        "one.%s"
        % (
            group.Label,
            group.Name,
            ", ".join(p.Label for p in parts),
            (" " + problem) if problem else "",
        ),
    )


def _joint(ctx, ident, what):
    from ... import joints

    obj = ctx.resolve(ident, "joint")
    if not joints.is_joint(obj):
        raise UserError("%s: %r is not a joint (get_design lists the joints)." % (what, ident))
    return obj


@action("tangent_relationship")
def tangent_relationship(ctx, args):
    from ... import joints, tangent

    doc = ctx.need_doc()
    one, _snap = _part_and_pick(ctx, args["first"], "first")
    other, _snap = _part_and_pick(ctx, args["second"], "second")

    def work():
        # (the Tangent Relationship dialog's apply and OK: tangent_ui.TangentPanel)
        def make():
            made = tangent.create(doc, one, other, bool(args.get("flip", False)))
            code = tangent.bring_together(made)
            if code != 0:
                raise joints.JointError(joints.solve_message(code))
            joints.save_baseline(doc)
            return made

        return _joint_error(make)

    made = ctx.change(work)
    return ctx.done(
        "Done: %r (id %r): %s and %s touch and stay touching. %s."
        % (made.Label, made.Name, one.part.Label, other.part.Label, _where([one.part, other.part])),
        doc,
    )


@action("motion_link")
def motion_link(ctx, args):
    from ... import joints, motion_core

    doc = ctx.need_doc()
    first = _joint(ctx, args["joints"][0], "joints[0]")
    second = _joint(ctx, args["joints"][1], "joints[1]")
    motions = args.get("motions") or ["", ""]
    v1, v2 = (float(v) for v in args["values"])
    reverse = bool(args.get("reverse", False))

    def work():
        # (the Motion Link dialog's apply: joints_motion_ui.MotionLinkPanel)
        return _joint_error(
            lambda: joints.create_motion_link(
                doc, first, second, v1, v2, reverse, motions[0], motions[1]
            )
        )

    link = ctx.change(work)
    data = joints.link_data(link)
    ratio = motion_core.link_ratio(data["value1"], data["value2"], data["reverse"])
    unit = {"angle": "degree", "slide": "mm"}
    return _told(
        "Done: motion link %r (id %r): when %s moves 1 %s (%s), %s moves %.6g %s (%s). Next: "
        "drive_joint %s and check that %s follows."
        % (
            link.Label,
            link.Name,
            first.Label,
            unit[data["motion1"]],
            data["motion1"],
            second.Label,
            ratio,
            unit[data["motion2"]],
            data["motion2"],
            first.Name,
            second.Name,
        ),
    )


@action("contact")
def contact(ctx, args):
    from ... import contact_ahead, joints

    doc = ctx.need_doc()
    parts = _parts(ctx, args["new_set"], "new_set") if args.get("new_set") else []

    def work():
        made = None
        if parts:  # (joints_motion_ui.ContactSetPanel.apply)
            made = _joint_error(lambda: joints.create_contact_set(doc, parts))
        if args.get("mode"):  # (joints_motion_ui.set_contact)
            _joint_error(lambda: joints.set_contact_mode(doc, args["mode"]))
        return made

    made = ctx.change(work)
    contact_ahead.wake()
    mode = joints.contact_mode(doc)
    words = {
        "off": "off (components pass through each other)",
        "sets": "on for contact sets (the components of a set stop where they touch)",
        "all": "on for all components (every component stops where it touches another)",
    }
    sets = [
        "%s (id %s): %s" % (s.Label, s.Name, ", ".join(m.Label for m in s.Members if m is not None))
        for s in joints.contact_sets(doc)
        if not getattr(s, "Suppressed", False)
    ]
    text = "Done: contact is %s." % words[mode]
    if made is not None:
        text += " New contact set %r (id %r)." % (made.Label, made.Name)
        if mode == "off":
            text += " Contact is off: the set acts once mode is sets."
    text += " Contact sets: %s." % ("; ".join(sets) if sets else "none")
    return _told(text)


@action("position")
def position(ctx, args):
    from ... import joints

    doc = ctx.need_doc()
    if args["action"] == "capture":
        # (joints_ui.capture_position, the Capture Position command)
        made = ctx.change(lambda: _joint_error(lambda: joints.capture_position(doc)))
        text = "Done: captured the positions as %r (id %r) in the timeline." % (
            made.Label,
            made.Name,
        )
    else:
        code = ctx.change(lambda: _joint_error(lambda: joints.revert_position(doc)))
        problem = joints.solve_message(code)
        text = "Done: every component is back where the last capture left it.%s" % (
            (" " + problem) if problem else ""
        )
    parts = [p for p in joints.parts(doc) if getattr(p, "TypeId", "") == "App::Part"]
    if parts:
        text += " Components: %s." % _where(parts)
    return _told(text)


@action("duplicate_with_joints")
def duplicate_with_joints(ctx, args):
    from ... import duplicate_joints, joints

    doc = ctx.need_doc()
    members = _parts(ctx, args["components"], "components")
    if "joint" in args:
        joint = _joint(ctx, args["joint"], "joint")
        side = None
        for found, found_side in duplicate_joints.open_joints(members):
            if found is joint:
                side = found_side
        if side is None:
            raise UserError(
                "%s does not go from %s to a component outside them: give the joint that "
                "joins them to the rest (get_design lists the joints)."
                % (joint.Label, ", ".join(m.Label for m in members))
            )
    else:
        joint, side = duplicate_joints.default_joint(members)
        if joint is None:
            found = duplicate_joints.open_joints(members)
            if found:
                why = "%s join them to other components." % ", ".join(j.Label for j, _s in found)
            else:
                why = "%s are not joined to any other component yet: make a joint first." % (
                    ", ".join(m.Label for m in members)
                )
            raise UserError("Say which joint to copy (joint): %s" % why)
    places = [_part_and_pick(ctx, spec, "at[%d]" % i) for i, spec in enumerate(args["at"])]

    def work():
        made_copies = []
        for pick, snap in places:
            # (the Duplicate With Joints dialog: one duplicate per click)
            try:
                copies, _made = duplicate_joints.duplicate(doc, members, joint, side, pick, snap)
            except (duplicate_joints.DuplicateError, joints.JointError) as exc:
                raise UserError(str(exc))
            made_copies.append(copies)
        joints.save_baseline(doc)
        return made_copies

    made = ctx.change(work)
    rows = []
    for copies in made:
        rows.append(
            ", ".join(
                "%s (id %s) at %s" % (c.Label, c.Name, _xyz(c.getGlobalPlacement().Base))
                for c in copies
            )
        )
    return _told(
        "Done: %d duplicate%s of %s joined like %s: %s."
        % (
            len(made),
            "" if len(made) == 1 else "s",
            ", ".join(m.Label for m in members),
            joint.Label,
            "; ".join(rows),
        ),
    )


def _study_misses(study, step, picked):
    """{joint: [asked, reached]} where a joint did not come as far as its keys ask (a limit, a
    linkage at its end): the numbers alone read as if that was what was asked."""
    from ... import joints, motion_core

    out = {}
    try:
        data = joints.study_data(study)
        for joint in picked:
            keys = (data.get("keys") or {}).get(joint.Name)
            if not keys:
                continue
            asked = motion_core.study_value(keys, step)
            index = 0 if joints.has_angle(joint) else 1
            got = joints.value(joint)[index]
            if asked is not None and abs(asked - got) > 0.01:
                out[joint.Name] = [facts.number(asked), facts.number(got)]
    except Exception:
        pass
    return out


def _study_words(rows, looked):
    text = ""
    short = [r for r in rows if r.get("stopped_short")]
    if short:
        text += " At step %s a joint did not come as far as asked (stopped_short)." % ", ".join(
            "%g" % r["step"] for r in short
        )
    if looked:
        hits = ["%g" % r["step"] for r in rows if r["overlaps"]]
        text += (
            " Parts overlap at step %s (overlaps)." % ", ".join(hits)
            if hits
            else " Nothing overlaps at any of the %d steps." % len(rows)
        )
    return text


@action("motion_study")
def motion_study(ctx, args):
    from ... import contact, joints
    from ..executor import json_result

    doc = ctx.need_doc()
    picked = [_joint(ctx, ident, "joints[%d]" % i) for i, ident in enumerate(args["joints"])]
    by_id = dict(zip(args["joints"], picked))
    keys = {}
    for key in args["keys"]:
        joint = by_id[key["joint"]]
        keys.setdefault(joint.Name, []).append([float(key["step"]), float(key["value"])])
    for name in keys:
        keys[name].sort()
    data = {
        "joints": [j.Name for j in picked],
        "keys": keys,
        "mode": args.get("mode", "once"),
        "speed": float(args.get("speed", 1.0)),
    }
    report = sorted(set(float(s) for s in args.get("report", [0, 50, 100])))
    parts = [p for p in joints.parts(doc) if getattr(p, "TypeId", "") == "App::Part"]

    def work():
        # (the Motion Study dialog's apply: joints_motion_ui.MotionStudyPanel)
        study = joints.create_motion_study(doc, data)
        rows = []
        start = joints.placements(doc)
        began = facts.places(doc)
        try:
            run = contact.StudyRun(doc, joints.study_data(study), start)
            for step in report:  # (its playback: MotionStudyPanel._pose)
                code = run.pose(step)
                now = facts.places(doc)
                stand = {  # (without what only goes along with the component it is in)
                    p.Label: facts.place_row(now[p.Name])
                    for p in parts
                    if not facts.rides(p, began, now) and p.Name in now
                }
                row = {
                    "step": step,
                    "joints": {j.Name: [facts.number(v) for v in joints.value(j)] for j in picked},
                    "components": {label: place["at_mm"] for label, place in stand.items()},
                    # (an arm that turns about its own origin stood at [0, 0, 0] all along)
                    "turned": {
                        label: place["turned"] for label, place in stand.items() if "turned" in place
                    },
                    "solved": code == 0,
                }
                short = _study_misses(study, step, picked)
                if short:
                    row["stopped_short"] = short
                if args.get("interference"):
                    row["overlaps"] = [
                        {"body1": a, "body2": b, "volume_mm3": facts.number(v)}
                        for a, b, v in facts.overlaps(doc)
                    ]
                if run.hit is not None:  # (contact is on: the parts stopped where they touch)
                    row["touching"] = [p.Label for p in run.hit]
                rows.append(row)
        finally:  # (its OK: the assembly as it was)
            joints.apply_placements(doc, start)
            joints.solve(doc)
        return study, rows

    study, rows = ctx.change(work)
    return json_result(
        {
            "study": study.Name,
            "label": study.Label,
            "mode": data["mode"],
            "note": "joints: [angle (degrees), slide (mm)] at each step; components: where "
            "each one's origin stands (mm); turned: how each is turned from the design's axes",
            "at_steps": rows,
        },
        "Done: motion study %r (id %r) with %d joint%s; the assembly is back as it was.%s"
        % (
            study.Label,
            study.Name,
            len(picked),
            "" if len(picked) == 1 else "s",
            _study_words(rows, bool(args.get("interference"))),
        ),
        compact=True,
    )


# -- material and looks ---------------------------------------------------------------------------
def _body(ctx, args):
    if args.get("body"):
        return ctx.body_of(args["body"])
    body = ctx.host.find_body(ctx.need_doc())
    if body is None:
        raise UserError("There is no body.")
    return body


def _plain_word(text):
    """ "Aluminum 6061-T6" and "aluminium_6061" alike: letters and digits, one spelling."""
    text = str(text).lower().replace("aluminum", "aluminium").replace("fiber", "fibre")
    return "".join(c for c in text if c.isalnum())


def material_key(given):
    """The library's key for a material as people write it: its key, its name ("Stainless
    Steel", "PETG"), American spelling, a temper behind it ("6061-T6"). A UserError with the
    nearest ones otherwise."""
    from ... import material

    if material.entry(given) is not None:
        return given
    rows = [(row[0], row[1]) for row in list(material.LIBRARY) + list(material.OWN)]
    rows += [(row["key"], row["label"]) for row in material.user_entries()]
    want = _plain_word(given)
    exact, begins = [], []
    for key, label in rows:
        names = {_plain_word(key), _plain_word(label)}
        names |= {_plain_word(part) for part in label.replace("(", "/").split("/")}
        names.discard("")
        if want in names:
            exact.append(key)
        elif any(len(n) > 3 and want.startswith(n) for n in names):
            begins.append((-max(len(n) for n in names if want.startswith(n)), key))
    if len(set(exact)) == 1:
        return exact[0]
    grade = re.findall(r"\d{4}", want)  # ("6061-T6", "AL6061": the alloy's number)
    alloys = [key for key, label in rows if grade and grade[0] in _plain_word(key + label)]
    if len(alloys) == 1:
        return alloys[0]
    if begins and not exact:
        begins.sort()
        if len(begins) == 1 or begins[0][0] != begins[1][0]:
            # (only a temper or grade behind the name: "6061-T6", never "steel wool")
            if any(c.isdigit() for c in want):
                return begins[0][1]
    import difflib

    keys = [key for key, _label in rows]
    close = [k for k in keys if want and (want in _plain_word(k) or _plain_word(k) in want)]
    close += difflib.get_close_matches(str(given).lower(), keys, n=5, cutoff=0.5)
    close = list(dict.fromkeys(close))[:6]
    raise UserError(
        "There is no material %r. %s (list_materials shows them all)."
        % (
            given,
            (
                "Like it: %s" % ", ".join(close)
                if close
                else "Some there are: %s" % ", ".join(keys[:12])
            ),
        )
    )


@action("physical_material")
def physical_material(ctx, args):
    from ... import material

    body = _body(ctx, args)
    key = material_key(args["material"])

    def work():
        try:
            material.assign(body, key)
        except material.MaterialError as exc:
            raise UserError(str(exc))

    ctx.change(work)
    label, rho = material.effective(body)
    mass = material.mass(body)
    return bridge_core.result(
        "Done: %s is %s%s."
        % (body.Label, label, (", %.6g g" % (mass * 1000.0)) if mass is not None else "")
    )


def bodies_there(ctx):
    from ... import bodies

    return bool(bodies.solid_bodies(ctx.need_doc()))


@action("appearance")
def appearance(ctx, args):
    from ... import appearance as looks
    from ... import mesh
    from ..ops import selectors

    given = ctx.resolve(args["body"], "body") if args.get("body") else None
    if given is None:
        meshes = [m for m in mesh.mesh_bodies(ctx.need_doc())]
        given = meshes[0] if len(meshes) == 1 and not bodies_there(ctx) else None
    body = given if mesh.is_mesh(given) else _body(ctx, args)
    look = None
    if "look" in args:
        look = looks.find(args["look"])
        if look is None:
            raise UserError("There is no appearance %r (list_materials lists them)." % args["look"])
    elif "color" in args:
        look = looks.custom(
            args["color"], args.get("shininess", 0.5), args.get("transparency", 0.0)
        )
    if mesh.is_mesh(body):
        if look is None or "faces" in args or "texture_map" in args:
            raise UserError("%s is a mesh body: it takes one look for all of it, without a pattern." % body.Label)

        def paint():
            looks.set_body(body, look)
            if ctx.host.gui:
                looks.sync_meshes(body.Document)

        ctx.change(paint)
        return ctx.done("Done: %s in %s." % (body.Label, look["label"]), body.Document)
    mapping = _texture_map(args.get("texture_map"), body)

    def work():
        if look is None:  # (Texture Map Controls alone: appearance_map_ui.TextureMapPanel)
            looks.set_map(body, mapping)
            looks.share(body)
            looks.apply(body)
            return
        if "faces" in args:
            tip = body.Tip
            names = selectors.select(tip.Shape, args["faces"], "faces")
            if not names:
                raise UserError("The face selector picked nothing.")
            looks.set_faces(body, tip, names, look)
        else:
            # Fusion asks when faces have looks of their own (Keep / Remove): the AI
            # says it in the call, no question is ever opened
            count = looks.face_count(body)
            if count and "keep_face_looks" not in args:
                raise UserError(
                    "%s has %d face%s with a look of %s own. Say keep_face_looks: true "
                    "(those faces keep their looks over the new one) or false (the "
                    "whole body gets the new look)."
                    % (
                        body.Label,
                        count,
                        "" if count == 1 else "s",
                        "its" if count == 1 else "their",
                    )
                )
            looks.set_body(body, look, keep_faces=bool(args.get("keep_face_looks", False)))
        if mapping is not None:
            looks.set_map(body, mapping)
        looks.share(body)  # (its component's other copies show it too, as in Fusion)
        looks.apply(body)

    ctx.change(work)
    text = "Done: %s" % body.Label
    if look is not None:
        text += "%s in %s" % (" (some faces)" if "faces" in args else "", look["label"])
    if mapping is not None:
        from ... import appearance_mapping

        shown = appearance_mapping.with_defaults(mapping)
        text += "%s texture map %s" % (
            "," if look is not None else ":",
            (
                "back to the look's own"
                if not mapping
                else ", ".join("%s %s" % (k, shown[k]) for k in appearance_mapping.DEFAULTS)
            ),
        )
    return bridge_core.result(text + ".")


def _texture_map(spec, body):
    """The Texture Map Controls' options for the AI's texture_map ({} back to the look's
    own mapping), or None when not given (appearance_mapping, the panel's own values)."""
    if spec is None:
        return None
    from ... import appearance as looks
    from ... import appearance_mapping

    if spec.get("reset"):
        return {}
    options = appearance_mapping.with_defaults(looks.get_map(body))
    for key in ("projection", "axis", "offset_u", "offset_v", "rotation", "scale"):
        if key in spec:
            options[key] = spec[key]
    return {} if appearance_mapping.is_default(options) else options
