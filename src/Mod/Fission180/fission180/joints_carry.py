# SPDX-License-Identifier: LGPL-2.1-or-later
"""The joints inside a copied component come along (Paste New, a paste into another design, a design
copied in, Break Link). No Qt.

A joint is no part of the components it holds (joints.py keeps them in the design's hidden
assembly), so FreeCAD's copy of a component leaves them behind: a pasted gripper fell apart at the
first drag. ``carry`` makes them again between the copies: every joint whose two sides are both on
something copied, with its type, name, joint origins, offsets, axes, limits, formulas and
Suppress; the Rigid Groups, Motion Links and Contact Sets between copied components. A joint to
something outside stays behind, as in Fusion. Everything stands as it stood, so nothing moves.
"""

import re

import FreeCAD as App

from . import bodies, components, log, warn

_PLAIN = ("snap1", "snap2", "offset", "axes", "rest")
_NATIVE = (
    "EnableAngleMin",
    "EnableAngleMax",
    "EnableLengthMin",
    "EnableLengthMax",
    "AngleMin",
    "AngleMax",
    "LengthMin",
    "LengthMax",
    "Distance",
    "Distance2",
    "Detach1",
    "Detach2",
)


def twins(source, copied):
    """[(object, its copy)] for `source`, every component, body and joint origin in it.
    An occurrence that became the component itself (cut_loose) holds the same bodies in the
    same order, so it is matched too."""
    from . import joints

    kinds = (components.PART, components.BODY)
    found = [(source, copied)]
    if "Group" not in source.PropertiesList:  # (a pattern of bodies, a sketch: they stand in a component too)
        return found
    for pick in (
        lambda o: o.TypeId in kinds,
        lambda o: o.TypeId not in kinds and joints.is_joint_origin(o),
    ):
        there = [o for o in source.Group if pick(o)]
        here = [o for o in copied.Group if pick(o)]
        if len(there) != len(here):
            continue
        for a, b in zip(there, here):
            found += twins(a, b) if a.TypeId in kinds else [(a, b)]
    return found


def _renamed(formula, names):
    """A formula with the parameters' names in this design ({there: here})."""
    from . import parameters_core as core

    if not names:
        return formula

    def here(match):
        name = core.display_name(match.group(1))
        return "%s.%s" % (core.CONTAINER, core.prop_name(names.get(name, name)))

    return re.sub(r"(?<![\w.])%s\.(\w+)" % core.CONTAINER, here, formula)


def _formulas(source, target, names):
    for path, formula in list(source.ExpressionEngine):
        prop = path.lstrip(".")
        try:
            if prop not in target.PropertiesList:
                kind = source.getTypeIdOfProperty(prop)
                target.addProperty(kind, prop, "Fission180", source.getDocumentationOfProperty(prop))
            setattr(target, prop, getattr(source, prop))
            target.setExpression(prop, _renamed(formula, names))
        except Exception as exc:
            warn("joint %s: the formula of %s stays a number (%s)" % (target.Label, prop, exc))


def _name(source, target, taken):
    """The person's own name for it, when nothing here has it ("Revolute 1" is numbered here)."""
    if not re.match(r".* \d+$", source.Label) and source.Label not in taken:
        target.Label = source.Label


def _suppress(source, target):
    if getattr(source, "Suppressed", False):
        target.Suppressed = True


def _joint(doc, source, found, names):
    from . import joints

    sides = []
    for ref in (source.Reference1, source.Reference2):
        if not ref or ref[0] is None:
            return None
        part, owner = found.get(ref[0].Name), joints.shape_owner(ref)
        owner = found.get(owner.Name) if owner is not None else None
        if part is None or owner is None:
            return None
        sides.append(joints.reference(part, owner, joints.element_name(ref[1][0])))
    kind = getattr(source, joints.TYPE_PROP, "") or "Joint"
    made = joints._new_joint_object(doc, joints.fusion_type(source), kind)
    for key in _PLAIN:
        setattr(made, joints.PROPS[key], getattr(source, joints.PROPS[key], "") or "")
    for prop in _NATIVE:
        if prop in source.PropertiesList and prop in made.PropertiesList:
            try:
                setattr(made, prop, getattr(source, prop))
            except Exception:
                pass
    made.Reference1, made.Reference2 = sides
    joints.refresh_placements(made)
    joints.sync_helper(made)
    _formulas(source, made, names)
    joints.mark_seated(made)
    return made


def carry(there, doc, pairs, names=None):
    """The joints of the design `there` between copied things, made again in `doc`. pairs:
    [(object there, its copy in doc)] (twins); names: {parameter there: its name here}.
    The copies must be computed. Returns the steps made; never raises."""
    from . import joints

    made = []
    try:
        found = {a.Name: b for a, b in pairs if b is not None and bodies.alive(b)}
        for origin, copy in pairs:  # (a joint origin names the body it sits on)
            on = getattr(origin, "Fission180On", "") if joints.is_joint_origin(origin) else ""
            if on in found and copy.Fission180On != found[on].Name:  # (design_sync.aim_notes did it)
                copy.Fission180On = found[on].Name
        old = joints.joints(there)
        groups = joints.rigid_groups(there)
        contacts = joints.contact_sets(there)
        if not (old or groups or contacts):
            return made
        labels = {o.Label for o in doc.Objects}
        done = {}
        for joint in old:
            if joint.Document is doc and any(joint is m for m in made):
                continue
            try:
                new = _joint(doc, joint, found, names)
            except Exception as exc:
                warn("joint %s was not copied: %s" % (joint.Label, exc))
                continue
            if new is None:
                continue
            _name(joint, new, labels)
            _suppress(joint, new)
            done[joint.Name] = new
            made.append(new)
        for kind, olds in (("group", groups), ("contact", contacts)):
            for old_group in olds:
                members = [found.get(m.Name) for m in old_group.Members or [] if m is not None]
                members = [m for m in members if m is not None]
                if len(members) < 2:
                    continue
                try:
                    if kind == "group":
                        children = bool(getattr(old_group, "IncludeChildren", True))
                        new = joints.create_rigid_group(doc, members, children)
                    else:
                        new = joints.create_contact_set(doc, members)
                    _name(old_group, new, labels)
                    _suppress(old_group, new)
                    made.append(new)
                except Exception as exc:
                    warn("%s was not copied: %s" % (old_group.Label, exc))
        for link in joints.motion_links(there):
            one, two = link.Joint1, link.Joint2
            if one is None or two is None or one.Name not in done or two.Name not in done:
                continue
            try:
                data = joints._json(link, joints.LINK_PROP)
                keys = ("value1", "value2", "reverse", "motion1", "motion2")
                new = joints.create_motion_link(
                    doc, done[one.Name], done[two.Name], *(data.get(k) for k in keys)
                )
                _formulas(link, new, names)
                _name(link, new, labels)
                _suppress(link, new)
                made.append(new)
            except Exception as exc:
                warn("%s was not copied: %s" % (link.Label, exc))
        if made:
            # where they stand is where they belong: no pending move to capture or revert
            parts = [b for b in found.values() if joints.is_part(b)]
            joints.accept_places(doc, parts)
            log("%d joints came along" % len(made))
    except Exception as exc:
        warn("the joints of the copy: %s" % exc)
    return made


def carry_inside(source, copied, names=None):
    """carry() for one component and its copy."""
    return carry(source.Document, copied.Document, twins(source, copied), names)


def needs(source, copied):
    """True when something between two copied things comes along: carry() needs them computed then. (A design
    has joints, but none inside the component: its copy was computed twice in part for nothing.)"""
    from . import joints

    doc = source.Document
    inside = {there.Name for there, _here in twins(source, copied)}

    def both(joint):
        sides = [ref[0] for ref in (joint.Reference1, joint.Reference2) if ref]
        return len(sides) == 2 and all(o is not None and o.Name in inside for o in sides)

    def several(group):
        return sum(m is not None and m.Name in inside for m in group.Members or []) > 1

    groups = joints.rigid_groups(doc) + joints.contact_sets(doc)
    return any(map(both, joints.joints(doc))) or any(map(several, groups))
