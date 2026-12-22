# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the AI's answers say about an assembly: where each component stands and how it is turned,
what a joint holds together, its value and limits, what a motion moved, what overlaps. Used by
the ASSEMBLE tools (ai/actions/assemble_actions.py), inspect_design, get_design and the
interference answers."""

import math

import FreeCAD as App

TURNED = 0.01  # degrees: less is no turn
MOVED = 1e-4  # mm
THIN = 0.002  # mm: parts that go into each other by less only touch (gear teeth, a fit)


def number(value, digits=4):
    return round(float(value), digits) + 0.0  # (+ 0.0: no "-0")


def xyz(v, digits=4):
    return [number(c, digits) for c in (v.x, v.y, v.z)]


def turn_of(rotation):
    """(angle in degrees 0..180, axis) of a rotation; (0, None) for none."""
    angle, axis = math.degrees(rotation.Angle), App.Vector(rotation.Axis)
    if angle > 180.0:
        angle, axis = 360.0 - angle, axis * -1.0
    return (0.0, None) if angle < TURNED else (angle, axis)


def places(doc):
    """{component name: its placement in the design} of everything joints can move."""
    from .. import joints

    return {
        p.Name: App.Placement(joints.global_placement(p))
        for p in joints.parts(doc)
        if getattr(p, "TypeId", "") == "App::Part" or joints.takes_part_in_assembly(p)
    }


def place_row(placement):
    row = {"at_mm": xyz(placement.Base)}
    angle, axis = turn_of(placement.Rotation)
    if axis is not None:
        row["turned"] = {"degrees": number(angle, 3), "about": xyz(axis)}
    return row


def rides(part, before, now):
    """True for a component inside another that only went along with it (a screw in an arm)."""
    from .. import joints

    home = joints.container_of(part)
    if home is None or home.Name not in before or home.Name not in now:
        return False
    was = before[home.Name].inverse() * before[part.Name]
    return joints.same_place(was, now[home.Name].inverse() * now[part.Name], 1e-6)


def moved(doc, before, skip=()):
    """[sentence] for every component that stands elsewhere than in `before` (places)."""
    now = places(doc)
    said = []
    for name, placement in now.items():
        was = before.get(name)
        part = doc.getObject(name)
        if was is None or part is None or name in skip or rides(part, before, now):
            continue
        angle, axis = turn_of(placement.Rotation.multiply(was.Rotation.inverted()))
        far = (placement.Base - was.Base).Length
        if axis is None and far < MOVED:
            continue
        text = part.Label
        if axis is not None:
            text += " turned %.4g degrees about [%s]" % (
                angle,
                ", ".join("%.3g" % c for c in xyz(axis, 3)),
            )
        else:
            text += " moved [%s] mm" % ", ".join(
                "%.6g" % c for c in xyz(placement.Base - was.Base)
            )
        said.append(text)
    return said


def moved_text(doc, before, most=8):
    said = moved(doc, before)
    if not said:
        return " No component moved."
    more = "" if len(said) <= most else "; and %d more" % (len(said) - most)
    return " Moved: %s%s." % ("; ".join(said[:most]), more)


# -- joints ----------------------------------------------------------------------------------------
def joint_value(joint):
    """{"angle_deg", "slide_mm"}: only the motions the joint has."""
    from .. import joints

    out = {}
    try:
        angle, slide = joints.value(joint)
        if joints.has_angle(joint):
            out["angle_deg"] = number(angle)
        if joints.has_slide(joint):
            out["slide_mm"] = number(slide)
    except Exception:
        pass
    return out


def value_text(joint):
    got = joint_value(joint)
    words = []
    if "angle_deg" in got:
        words.append("at angle %.6g degrees" % got["angle_deg"])
    if "slide_mm" in got:
        words.append("%sslide %.6g mm" % ("" if words else "at ", got["slide_mm"]))
    return ", ".join(words) or "holds everything"


def limits_of(joint):
    """{"angle": {"min", "max", "rest"}, "slide": {...}}: only the limits that are on."""
    from .. import joints

    out = {}
    try:
        for kind, lim in joints.limits(joint).items():
            row = {k: number(v) for k, v in lim.items() if v is not None}
            if row:
                out[kind] = row
    except Exception:
        pass
    return out


def limits_follow(joint):
    """{"angle": {"max": "open"}}: the limits that are on and follow a parameter or formula."""
    from .. import joints

    out = {}
    try:
        on = limits_of(joint)
        for kind, texts in joints.limit_formulas(joint).items():
            row = {k: v for k, v in texts.items() if k in on.get(kind, {})}
            if row:
                out[kind] = row
    except Exception:
        pass
    return out


def limits_text(joint):
    """"0 to 180 degrees, rest at 90 (max = reach)" ("" for a joint without limits)."""
    unit = {"angle": "degrees", "slide": "mm"}
    words, follow = [], limits_follow(joint)
    for kind, row in limits_of(joint).items():
        low, high = row.get("min"), row.get("max")
        if low is not None and high is not None:
            text = "%.6g to %.6g %s" % (low, high, unit[kind])
        elif low is not None or high is not None:
            word, value = ("from", low) if high is None else ("up to", high)
            text = "%s %.6g %s" % (word, value, unit[kind])
        else:
            text = "none"
        if "rest" in row:
            text += ", rest at %.6g" % row["rest"]
        if follow.get(kind):
            text += " (%s)" % ", ".join("%s = %s" % i for i in follow[kind].items())
        words.append(text)
    return " and ".join(words)


def joint_row(joint):
    from .. import joints

    row = {"id": joint.Name, "label": joint.Label, "type": joints.fusion_type(joint)}
    try:
        if joints.has_angle(joint):
            row["angle"] = joint_value(joint).get("angle_deg")
        if joints.has_slide(joint):
            row["slide"] = joint_value(joint).get("slide_mm")
        row["components"] = [
            p.Name for p in (joints.part1(joint), joints.part2(joint)) if p is not None
        ]
        lim = limits_of(joint)
        if lim:
            row["limits"] = lim
            follow = limits_follow(joint)
            if follow:
                row["limits_follow"] = follow
        if getattr(joint, "Suppressed", False):
            row["suppressed"] = True
        elif joints.lost_reference(joint):
            row["lost_its_geometry"] = True
        elif not joints.rolled_back(joint) and not joints.satisfied(joint):
            row["holds"] = False
    except Exception:
        pass
    return row


def link_row(link):
    from .. import joints, motion_core

    data = joints.link_data(link)
    return {
        "id": link.Name,
        "label": link.Label,
        "joints": [j.Name for j in (link.Joint1, link.Joint2) if j is not None],
        "ratio": number(
            motion_core.link_ratio(data["value1"], data["value2"], data["reverse"]), 6
        ),
    }


def component_row(doc, component, gone=None):
    """`gone`: bodies.unlisted(doc), when asked for each component of a design."""
    from .. import components, joints

    row = {
        "id": component.Name,
        "label": component.Label,
        "bodies": [b.Name for b in components.present_bodies_in(doc, component, gone=gone)],
    }
    parent = components.container_of(component)
    if parent is not None:  # (nested: a component with no body may hold this)
        row["in"] = parent.Name
    try:
        place = place_row(joints.global_placement(component))
        if place.get("turned") or any(place["at_mm"]):
            row.update(place)
        if joints.is_grounded(component):
            row["grounded"] = True
    except Exception:
        pass
    return row


def twin_joints(joint):
    """The other working joints between the same two components (they fix each other)."""
    from .. import joints

    mine = {joints.part1(joint), joints.part2(joint)}
    found = []
    for other in joints.active_links(joint.Document):
        if other is joint or not joints.is_joint(other):
            continue
        if {joints.part1(other), joints.part2(other)} == mine:
            found.append(other)
    return found


def twin_text(joint):
    twins = twin_joints(joint)
    if not twins:
        return ""
    from .. import joints

    return (
        " Warning: %s already joins %s and %s: two joints between the same two components hold "
        "each other still. Undo, or if a body in one of them should move by itself, give it a "
        "component of its own first (components_from_bodies)."
        % (
            " and ".join("%s (%s)" % (t.Label, t.Name) for t in twins),
            joints.part1(joint).Label,
            joints.part2(joint).Label,
        )
    )


def loose(doc):
    """The components with a solid that no joint, ground or rigid group holds in a design that
    has joints (a part forgotten): their labels. Those inside another go with it."""
    from .. import bodies, components, joints

    links = joints.active_links(doc)
    if not links:
        return []
    held = {p.Name for j in links for p in (joints.part1(j), joints.part2(j)) if p is not None}
    out = []
    for c in components.list_components(doc):
        if c.Name in held or joints.is_grounded(c) or components.container_of(c) is not None:
            continue
        inside = components.bodies_in(doc, c, recursive=True)
        if not any(bodies.has_solid(b) for b in inside):
            continue
        if any(a.Name in held for b in inside for a in joints.ancestors(b)):
            continue
        out.append(c.Label)
    return out


# -- overlaps --------------------------------------------------------------------------------------
def only_touch(volume, common):
    """True for an overlap thinner than THIN: two gear teeth in contact came back as an overlap
    of 0.00004 mm3 and a design that was right as NOT OK."""
    try:
        area = common.Area
    except Exception:
        return False
    return area > 0.0 and 2.0 * volume / area < THIN


def split_pairs(pairs):
    """(real overlaps, pairs that only touch) of analysis.interference's pairs."""
    real, touch = [], []
    for pair in pairs:
        (touch if pair[2] > 0.0 and only_touch(pair[2], pair[3]) else real).append(pair)
    return real, touch


def overlaps(doc, among=None):
    """[(label 1, label 2, volume)] of the bodies that really overlap now; among: only pairs with
    one of these bodies (names)."""
    from .. import analysis, bodies

    found = [b for b in bodies.present_bodies(doc) if bodies.has_solid(b)]
    shapes = {b.Name: bodies.global_shape(b) for b in found}
    if among is None:
        pairs = analysis.interference([(b.Label, shapes[b.Name]) for b in found])
    else:
        pairs = []
        done = set()
        for b in found:
            if b.Name not in among:
                continue
            done.add(b.Name)
            for other in found:
                if other.Name in done:
                    continue
                pairs += analysis.interference(
                    [(b.Label, shapes[b.Name]), (other.Label, shapes[other.Name])]
                )
    return [(a, b, v) for a, b, v, _s in split_pairs(pairs)[0]]


def overlaps_between(doc, one, other):
    """[(label, label, volume)] of the bodies of two components that go into each other."""
    from .. import analysis, bodies, components

    def solids(part):
        if bodies.is_body(part) or not components.is_component(part):
            found = [part]
        else:
            found = components.bodies_in(doc, part, recursive=True)
        return [(b.Label, bodies.global_shape(b)) for b in found if bodies.has_solid(b)]

    pairs = []
    for a in solids(one):
        for b in solids(other):
            pairs += analysis.interference([a, b])
    return [(a, b, v) for a, b, v, _s in split_pairs(pairs)[0]]


def overlap_text(rows):
    if not rows:
        return "nothing overlaps"
    return "; ".join("%s and %s overlap by %.4g mm3" % row for row in rows)
