# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Duplicate With Joints (ASSEMBLE): the document side, no Qt (the dialog is
duplicate_joints_ui.py; spec docs/fission180/parity/vex-assembly.md).

Fusion: pick components that are already joined (a screw; a screw and its nut), pick the
**open** joint (one that goes from them to a component outside the selection), then click new
places with the Simple or Between Two Faces origin modes: each click adds a duplicate, joined
there; **enclosed** joints (between two selected components, such as screw and nut) are
duplicated with them.

Fission 180: each duplicate is an occurrence of the component (instances.make_instance: linked,
"Screw:2"), placed by a new joint of the open joint's type, offsets, axes and limits from
the occurrence's copy of the open joint's snap to the clicked one (the occurrence moves, as
component 1 of a Joint does); the other selected components' occurrences keep where they
were relative to it, and the enclosed joints (and Rigid Groups that hold two or more of the
selected components together) are made again between the occurrences.

An open joint whose side on the picked components is "as built" (it stores where the
component stood, not a face, an edge or a corner of it) is duplicated too when its other
side is on geometry: INSERT > Hardware holds each part with such a joint, as built on the
part and on the round edge of its hole. Each copy then stands at the clicked place as the
original stands at that edge (the same way out of the part), held by a new as-built joint
of the same type on the clicked place (Fusion's Duplicate With Joints takes any component
with a joint, fasteners from its library included; up to 0.1.0-beta.4.5.0 such a screw was
refused). Enclosed as-built joints (a nut held to its screw) are made again between the
copies, where they stand.
"""

import FreeCAD as App

from . import components, instances, joints, log
from .i18n import tr


class DuplicateError(ValueError):
    """Duplicate With Joints cannot do what was asked; the message says why and what to do."""


def open_joints(members):
    """The joints that go from `members` (parts) to a part outside them: [(joint, side)] with
    side 0 when the member is the joint's component 1."""
    names = {m.Name for m in members}
    found = []
    for joint in joints.joints(members[0].Document) if members else []:
        p1, p2 = joints.part1(joint), joints.part2(joint)
        if p1 is None or p2 is None or getattr(joint, "Suppressed", False):
            continue
        if (p1.Name in names) != (p2.Name in names):
            found.append((joint, 0 if p1.Name in names else 1))
    return found


def enclosed_joints(members):
    """The joints between two of `members` (a screw and its nut)."""
    names = {m.Name for m in members}
    found = []
    for joint in joints.joints(members[0].Document) if members else []:
        p1, p2 = joints.part1(joint), joints.part2(joint)
        if p1 is not None and p2 is not None and p1.Name in names and p2.Name in names:
            found.append(joint)
    return found


def enclosed_groups(members):
    """The Rigid Groups that hold two or more of `members` together (a screw and its nut
    put in a Rigid Group instead of a joint): [(group, those members in the group's order)].
    (Fusion lists Rigid Groups with the joints; the copies are held together the same way,
    else a later move of a screw's copy left its nut's copy behind: beta 3 QA.)"""
    names = {m.Name for m in members}
    found = []
    for group in joints.rigid_groups(members[0].Document) if members else []:
        if getattr(group, "Suppressed", False):
            continue
        inside = [m for m in (group.Members or []) if m is not None and m.Name in names]
        if len(inside) >= 2:
            found.append((group, inside))
    return found


def _record(joint, side):
    return joints._json(joint, joints.PROPS["snap1" if side == 0 else "snap2"])


def check(members, joint, side):
    """'' when the open joint can be duplicated, else why not."""
    if not members:
        return tr("Pick the jointed components to duplicate (a screw, or a screw and its nut).")
    if joint is None:
        return tr("{components} has no joint to a component outside the selection.", components=", ".join(
            m.Label for m in members
        ))
    record = _record(joint, side)
    if record.get("kind") == "asbuilt" and _on_geometry(_record(joint, 1 - side)):
        return ""  # placed where it stands against a face or an edge (a Hardware part)
    if record.get("kind") in ("asbuilt", "origin") or not record:
        return (
            tr("{joint} is not made on a face, an edge or a corner of {component} (an as-built joint or a "
            "joint origin): Duplicate With Joints needs one that is.", joint=joint.Label, component=_part(joint, side).Label)
        )
    return ""


def _on_geometry(record):
    """True for a side stored on a face, an edge or a corner (found again on new geometry)."""
    return bool(record) and record.get("kind") not in ("asbuilt", "origin")


def as_built(joint, side):
    """True when the joint's side on the picked components is stored as built (where the
    component stood) and its other side is on geometry: a Hardware part's joint."""
    return _record(joint, side).get("kind") == "asbuilt" and _on_geometry(_record(joint, 1 - side))


def _part(joint, side):
    return joints.part1(joint) if side == 0 else joints.part2(joint)


def _copy_body(copy, body):
    """The body of the occurrence `copy` that repeats `body` (a body of the original, or a
    copy of it in another occurrence)."""
    wanted = instances.source_body(body) or body
    for feature, made in instances.copy_features(copy):
        try:
            if feature.Source is wanted and made is not None:
                return made
        except Exception:
            continue
    return None


def _moved_pick(joint, side, copies):
    """The joint's pick on one side, moved onto the occurrence that copies its part."""
    ref = joint.Reference1 if side == 0 else joint.Reference2
    record = _record(joint, side)
    part = ref[0]
    copy = copies.get(part.Name)
    if copy is None:
        raise DuplicateError(tr("{component} is not among the components to duplicate.", component=part.Label))
    obj = joints.shape_owner(ref)
    if obj is None or not hasattr(obj, "Shape"):
        raise DuplicateError(tr("{component}'s joint is not on a body.", component=part.Label))
    body = obj if obj.TypeId == "PartDesign::Body" else None
    if body is None:
        raise DuplicateError(tr("{component}'s joint is not on a body: it cannot be duplicated.", component=part.Label))
    made = _copy_body(copy, body)
    if made is None:
        raise DuplicateError(tr("{component} has no copy of {body}.", component=copy.Label, body=body.Label))
    element = record.get("element") or joints.element_name(ref[1][0])
    pick = joints.Pick(copy, made, element)
    snap = {"kind": record.get("kind"), "at": record.get("at", ""), "oriented": True}
    if record.get("kind") in ("twofaces", "twoedges"):
        snap["record"] = dict(record)
    if record.get("loop"):
        snap["loop"] = record["loop"]
    return pick, snap


def _copy_settings(source, target):
    """Type, offsets, axes and limits of `source` onto `target`."""
    joints.set_offset(target, **{k: v for k, v in joints.offsets(source).items()})
    axes = joints._json(
        source, joints.PROPS["axes"], joints.default_axes(joints.fusion_type(source))
    )
    try:
        joints.set_axes(target, **{k: v for k, v in axes.items() if v in ("x", "y", "z")})
    except Exception:
        pass
    lim = joints.limits(source)
    try:
        joints.set_limits(target, angle=lim["angle"], slide=lim["slide"])
    except Exception:
        pass


def duplicate(doc, members, joint, side, pick, snap):
    """One duplicate of `members` (parts), joined at (pick, snap) like `joint` (an open joint;
    `side`: the member's side of it). Returns (occurrences, joints made). The caller holds
    the undo step."""
    why = check(members, joint, side)
    if why:
        raise DuplicateError(why)
    if pick is None or snap is None:
        raise DuplicateError(tr("Click a snap point where the copy goes (a hole's centre...)."))
    if any(pick.part is m for m in members):
        raise DuplicateError(
            tr("Click where the copy goes on another component, not on {component}.", component=pick.part.Label)
        )
    copies, made = {}, []
    try:
        return _duplicate(doc, members, joint, side, pick, snap, copies, made)
    except Exception:
        _take_back(doc, copies, made)  # a copy that failed half way leaves nothing behind
        raise


def _copy_limits(source, target):
    lim = joints.limits(source)
    try:
        joints.set_limits(target, angle=lim["angle"], slide=lim["slide"])
    except Exception:
        pass


def _outward(obj, element, frame):
    """+1 when the frame's Z points out of the part at the place (the side with no
    material: hardware_place reads holes, round edges and flat faces), -1 into it, 0 when
    that cannot be told."""
    from . import hardware_place

    try:
        place = hardware_place.spot(obj, element, App.Vector(frame.Base))
        z = frame.Rotation.multVec(App.Vector(0, 0, 1))
        dot = z.dot(App.Vector(place["normal"]))
    except Exception:
        return 0
    if abs(dot) < 1e-6:
        return 0
    return 1 if dot > 0 else -1


def _place_as_built(joint, side, pick, snap):
    """The move that takes the original's place at its joint origin (on the part outside the
    selection) to the clicked place: the copies stand there as the original stands at its
    edge. The clicked place is turned round when its Z points the other way out of the part
    than the original's (a round edge's Z follows how the edge runs, which differs between
    holes)."""
    old = joints.jcs_global(joint, 1 - side)
    new = joints._snap_frame(pick, snap)
    ref = joint.Reference2 if side == 0 else joint.Reference1
    record = _record(joint, 1 - side)
    owner = joints.shape_owner(ref)
    element = record.get("element") or joints.element_name(ref[1][0])
    was = _outward(owner, element, old) if owner is not None else 0
    now = _outward(pick.obj, pick.element, new)
    if was * now < 0:
        new = new.multiply(App.Placement(App.Vector(), App.Rotation(App.Vector(1, 0, 0), 180)))
    return new.multiply(old.inverse())


def _enclosed_copy(doc, enclosed, copies):
    """The joint between two of the copies that repeats `enclosed` (between two originals)."""
    kind = joints.fusion_type(enclosed)
    sides = [_record(enclosed, 0), _record(enclosed, 1)]
    if any(r.get("kind") == "asbuilt" for r in sides):
        # as built (a nut held to its screw): the copies already stand as the originals do
        a = copies[joints.part1(enclosed).Name]
        b = copies[joints.part2(enclosed).Name]
        origin = next((i for i in (0, 1) if _on_geometry(sides[i])), None)
        pick = snap = None
        if origin is not None:
            pick, snap = _moved_pick(enclosed, origin, copies)
            snap = _snap_of(pick, snap)
        new = joints.create_as_built_joint(doc, kind, a, b, pick, snap)
        _copy_limits(enclosed, new)
        return new
    a = _moved_pick(enclosed, 0, copies)
    b = _moved_pick(enclosed, 1, copies)
    new = joints.create_joint(doc, kind, a[0], a[1], b[0], b[1])
    _copy_settings(enclosed, new)
    joints.refresh_placements(new)
    return new


def _snap_of(pick, snap):
    """The snap candidate of `pick` that a stored snap names (with its frame), else the
    stored snap itself."""
    try:
        for found in joints.snap_candidates(pick):
            if found["kind"] == snap.get("kind") and found.get("at", "") == snap.get("at", ""):
                return found
    except Exception:
        pass
    return snap


def _take_back(doc, copies, made):
    for new in reversed(made):
        try:
            joints.delete_joint(new)
        except Exception as exc:
            log("Duplicate With Joints: %s not removed (%s)" % (new.Name, exc))
    for copy in copies.values():
        try:
            components.remove(doc, copy, _top=False)
        except Exception as exc:
            log("Duplicate With Joints: %s not removed (%s)" % (copy.Name, exc))
    try:
        doc.recompute()
    except Exception:
        pass


def _duplicate(doc, members, joint, side, pick, snap, copies, made):
    with instances.several(doc):
        for member in members:
            # beside the component picked (an occurrence in a sub-assembly: in it), not beside
            # its original (make_instance's default)
            copies[member.Name] = instances.make_instance(
                member, components.container_of(member), placement=joints.global_placement(member)
            )
    doc.recompute()  # the occurrences' copies take their shapes
    inside = _part(joint, side)
    kind = joints.fusion_type(joint)
    copy_inside = copies[inside.Name]
    if as_built(joint, side):
        moved = _place_as_built(joint, side, pick, snap)
        for member in members:  # every copy where its original stands, relative to the edge
            other = copies[member.Name]
            joints.set_global_placement(other, moved.multiply(joints.global_placement(other)))
        a, b = (copy_inside, pick.part) if side == 0 else (pick.part, copy_inside)
        made.append(joints.create_as_built_joint(doc, kind, a, b, pick, snap))
        _copy_limits(joint, made[0])
    else:
        pick1, snap1 = _moved_pick(joint, side, copies)
        made.append(joints.create_joint(doc, kind, pick1, snap1, pick, snap))
        _copy_settings(joint, made[0])
        before = joints.global_placement(copy_inside)
        joints.align(made[0], first=True)
        moved = joints.global_placement(copy_inside).multiply(before.inverse())
        for member in members:  # the others keep where they were, relative to it
            if member is inside:
                continue
            other = copies[member.Name]
            joints.set_global_placement(other, moved.multiply(joints.global_placement(other)))
    for enclosed in enclosed_joints(members):
        made.append(_enclosed_copy(doc, enclosed, copies))
    for group, inside in enclosed_groups(members):
        held = joints.create_rigid_group(
            doc, [copies[m.Name] for m in inside], bool(getattr(group, "IncludeChildren", True))
        )
        made.append(held)
    code = joints.solve(doc)
    text = joints.solve_message(code)
    if text:
        raise DuplicateError(text)
    log(
        "duplicated %s with %s at %s"
        % (", ".join(m.Label for m in members), joint.Label, pick.part.Label)
    )
    return list(copies.values()), made


def label_of(members):
    return ", ".join(m.Label for m in members)


def default_joint(members):
    """The open joint to duplicate when there is just one (else None: the person picks)."""
    found = open_joints(members)
    return found[0] if len(found) == 1 else (None, 0)


def global_point(snap):
    try:
        return App.Vector(snap["point"])
    except Exception:
        return None
