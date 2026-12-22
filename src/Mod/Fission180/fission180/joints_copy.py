# SPDX-License-Identifier: LGPL-2.1-or-later
"""The joints between the parts of a component copied into another design with it (right-click >
Save Copy As: save_copy_ui.py; no Qt).

Fusion keeps the joints of a component in the design saved from it; a joint to a component
outside it has nothing to hold on to there. Every joint, rigid group, motion link, contact set,
tangent relationship, ground and pin whose parts all are in the component goes along as it is (its
values, limits, lock); `along` names the ones that could not.

The component itself is the new design: its own bodies stand at the root there, so a joint on one
of them is on the body now."""

from . import design_sync, joints, log, tangent, warn


def _pieces(doc):
    """What holds components together in a design: joints with their helpers, grounds..."""
    found = []
    for obj in joints._python_objects(doc):
        if joints.is_joint(obj) or joints.is_helper(obj) or _named(obj):
            found.append(obj)
        elif joints._is_ground_object(obj) and not joints.is_auto_ground(obj):
            found.append(obj)
    return found


def _named(obj):
    """What a person made besides joints (listed under Joints and Relationships)."""
    return (
        joints.is_rigid_group(obj)
        or joints.is_motion_link(obj)
        or joints.is_contact_set(obj)
        or tangent.is_tangent(obj)
    )


def split(component, inside):
    """(the pieces that go along with `component`, the labels of the joints that tie it or
    something in it to the rest and stay). `inside`: the names of everything in it."""
    pieces = _pieces(component.Document)
    known = set(inside) | {component.Name}
    uses = {}
    for piece in pieces:
        used = [o for o in piece.OutList if o is not None]
        # (every piece is in FreeCAD's hidden assembly; some name it)
        uses[piece.Name] = {o.Name for o in used if not o.TypeId.startswith("Assembly::")}
    going = {p.Name for p in pieces if uses[p.Name]}
    while True:  # (a motion link goes when both its joints do)
        left = {n for n in going if not uses[n] <= known | going}
        if not left:
            break
        going -= left
    # the component is the design itself there: it cannot be grounded, nor be in a rigid group
    going -= {
        p.Name
        for p in pieces
        if component.Name in uses[p.Name]
        and not (joints.is_joint(p) or joints.is_helper(p) or tangent.is_tangent(p))
    }
    stay = [
        p.Label
        for p in pieces
        if p.Name not in going
        and (joints.is_joint(p) or _named(p))
        and uses[p.Name] & known
    ]
    return [p for p in pieces if p.Name in going], stay


class _Writer(design_sync._Writer):
    def __init__(self, component, other, names):
        super().__init__(component, other, names, {}, True)

    def target(self, user, obj, sub=""):
        if obj is self.component:  # one of its own bodies: at the root of the new design
            first, _dot, rest = sub.partition(".")
            body = self.doc.getObject(first) if rest else None
            there = self.there(body) if body is not None else None
            return there, design_sync.rename_sub(rest, self.names)
        there = self.there(obj) if obj is not None else None
        return there, design_sync.rename_sub(sub, self.names)


def along(component, other, names):
    """The joints between what is in `component` made again in the design `other`, where it was
    copied to (`names`: the original's name -> its copy's). Returns the labels of those that
    tie it to the rest of its design and were left out."""
    pieces, stay = split(component, set(names))
    if not pieces:
        return stay
    group = joints.joint_group(other, create=True)
    writer = _Writer(component, other, names)
    for piece in pieces:
        copied = other.copyObject([piece], False, True)[0]
        writer.names[piece.Name] = copied.Name
        writer.new[piece.Name] = copied
    for piece in pieces:
        there = writer.there(piece)
        try:
            writer.write_object(piece, there)
            if piece.getParentGroup() is not None and there.getParentGroup() is None:
                group.addObject(there)
        except Exception as exc:
            warn("Save Copy As: %s was not copied: %s" % (piece.Label, exc))
            stay.append(piece.Label)
            other.removeObject(there.Name)
    old, new = joints.assembly(component.Document), joints.assembly(other)
    if joints.CONTACT_PROP in getattr(old, "PropertiesList", []):
        design_sync.bodies.add_prop(new, "App::PropertyString", joints.CONTACT_PROP, "Fission180")
        setattr(new, joints.CONTACT_PROP, getattr(old, joints.CONTACT_PROP))
    other.recompute()
    for joint in joints.joints(other):
        joints.mark_seated(joint)
    log("Save Copy As: %d joints and relationships came along" % len(pieces))
    return stay
