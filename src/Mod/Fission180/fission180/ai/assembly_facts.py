# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the AI's answers say about an assembly: where each component stands and how it is turned,
what a joint holds together, its value and limits, what a motion moved, what overlaps. Used by
the ASSEMBLE tools (ai/actions/assemble_actions.py), inspect_design, get_design and the
interference answers."""

import math
import time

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


def driven(joint, was):
    """(degrees turned since the value `was`, the joint's own positive axis), for moved(): a half
    turn back reads the same as one forth, and opening a hinge sounded like closing it (blind
    round 3); None for a joint that did not turn."""
    now = joint_value(joint)
    if "angle_deg" not in now or "angle_deg" not in was:
        return None
    by = now["angle_deg"] - was["angle_deg"]
    axis = positive_axis(joint) if by else None
    return (by, axis) if axis is not None else None


def positive_axis(joint):
    """The direction a positive angle turns the joint's moving part about, or None."""
    from .. import joints, joints_core

    try:
        _part, side = joints.driven_part(joint)
        ends = [joints.to_frame(joints.jcs_global(joint, i)) for i in (0, 1)]
        angle, slide = joints_core.joint_value(ends[0], ends[1], joints.slide_axis(joint))
        got = joints_core.drive_transform(
            ends[0], ends[1], angle + 1.0, slide, joints.slide_axis(joint)
        )
        turn = joints.from_frame(joints_core.inverse(got) if side == 1 else got)
        return turn_of(turn.Rotation)[1]
    except Exception:
        return None


def moved(doc, before, skip=(), turn=None):
    """[sentence] for every component that stands elsewhere than in `before` (places). turn:
    driven() of the joint that moved them."""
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
            if turn and abs(abs(turn[0]) - angle) < 1e-3 and abs(abs(axis.dot(turn[1])) - 1) < 1e-6:
                same = 1.0 if angle > 179.99 or axis.dot(turn[1]) * turn[0] > 0 else -1.0
                angle, axis = turn[0] * same, turn[1]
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


def moved_text(doc, before, most=8, turn=None):
    said = moved(doc, before, turn=turn)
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


def value_text(joint, was=None):
    """ "at angle 30 degrees", with was (joint_value before): "at angle 0 degrees (was 180)"."""
    got = joint_value(joint)
    words = []
    if "angle_deg" in got:
        words.append("at angle %.6g degrees%s" % (got["angle_deg"], _was(got, was, "angle_deg")))
    if "slide_mm" in got:
        words.append("%sslide %.6g mm%s" % (
            "" if words else "at ", got["slide_mm"], _was(got, was, "slide_mm")))  # fmt: skip
    return ", ".join(words) or "holds everything"


def _was(got, was, key):
    changed = was and key in was and abs(was[key] - got[key]) > 1e-9
    return " (was %.6g)" % was[key] if changed else ""


# -- which way a joint's numbers go ----------------------------------------------------------------
def _towards(v):
    """ "+Z", or "+Y and -Z": the design's axes a direction mostly follows."""
    size = v.Length
    if size < 1e-9:
        return ""
    parts = sorted(((c / size, name) for c, name in zip(v, "XYZ")), key=lambda p: -abs(p[0]))
    return " and ".join("%s%s" % ("+" if c > 0 else "-", n) for c, n in parts if abs(c) > 0.35)


def _middle(part):
    from .. import joints

    box = joints.part_shape(part).BoundBox
    return box.Center if box.isValid() else None


def way_text(joint):
    """ " A positive angle turns Lid about [-1, 0, 0]: from here it goes towards +Z." Three rounds
    of readers built a hinge up to three times to find that out (blind round 2)."""
    from .. import joints, joints_core

    try:
        if not (joints.has_angle(joint) or joints.has_slide(joint)):
            return ""
        part, side = joints.driven_part(joint)
        ends = [joints.to_frame(joints.jcs_global(joint, i)) for i in (0, 1)]
        angle, slide = joints_core.joint_value(ends[0], ends[1], joints.slide_axis(joint))
        middle, said = _middle(part), ""

        def step(by_angle, by_slide):
            got = joints_core.drive_transform(
                ends[0], ends[1], angle + by_angle, slide + by_slide, joints.slide_axis(joint)
            )
            return joints.from_frame(joints_core.inverse(got) if side == 1 else got)

        if joints.has_angle(joint):
            turn = step(1.0, 0.0)
            _angle, axis = turn_of(turn.Rotation)
            said += " A positive angle turns %s about [%s]" % (
                part.Label, ", ".join("%.3g" % c for c in xyz(axis, 3)))  # fmt: skip
            far = turn.multVec(middle) - middle if middle is not None else App.Vector()
            if far.Length > 0.01:
                said += ": from here it goes towards %s" % _towards(far)
            said += "."
        if joints.has_slide(joint):
            move = step(0.0, 1.0).Base
            said += " A positive slide moves %s towards %s." % (part.Label, _towards(move))
        return said
    except Exception:
        return ""


def drag_text(joint):
    """ " The person can drag Lid in the view; it stops at its limits." (what they asked for: "let
    me open and close it", and no answer said how they do)"""
    from .. import joints

    try:
        if not (joints.has_angle(joint) or joints.has_slide(joint)):
            return ""
        part = joints.driven_part(joint)[0]
        stops = "; it stops at its limits" if limits_of(joint) else ""
        return " The person can drag %s in the view%s." % (part.Label, stops)
    except Exception:
        return ""


def same_axis_face(parts, point, axis):
    """(component, its body, the radius) of a round face on one of `parts` about the line through
    `point` along `axis`, or None: where a joint picked on the pin itself belongs."""
    from .. import bodies, components, joints

    for part in parts:
        inside = components.bodies_in(part.Document, part, recursive=True)
        for body in inside if components.is_component(part) else [part]:
            if not bodies.has_solid(body):
                continue
            place = joints.global_placement(body)
            for face in body.Shape.Faces:
                if face.Surface.TypeId != "Part::GeomCylinder":
                    continue
                way = place.Rotation.multVec(face.Surface.Axis)
                if abs(abs(way.dot(axis)) - 1.0) > 1e-6:
                    continue
                off = place.multVec(face.Surface.Center) - point
                if (off - axis * off.dot(axis)).Length < 1e-4:
                    return part, body, face.Surface.Radius
    return None


def offset_text(joint):
    """ " Offset x, y, z move Lid towards +X, +Y, -Z." (a joint made with Joint)"""
    from .. import joints, joints_core

    try:
        if getattr(joint, "Fission180Type", "") == "AsBuiltJoint":
            return ""
        part, side = joints.driven_part(joint)
        end = joints.to_frame(joints.jcs_global(joint, 1))
        own = joints.to_frame(joints.own_jcs1(joint))
        data = joints.offsets(joint)
        ways = []
        for n in range(3):
            at = [data["x"], data["y"], data["z"]]
            places = []
            for by in (0.0, 1.0):
                stored = joints_core.stored_offset(
                    [c + (by if i == n else 0.0) for i, c in enumerate(at)],
                    data["angle"],
                    joints.mates(joint),
                )
                got = joints_core.mate_transform(joints_core.compose(own, stored), end)
                got = joints_core.inverse(got) if side == 1 else got
                places.append(joints.from_frame(got).multVec(joints.from_frame(own).Base))
            ways.append(_towards(places[1] - places[0]) or "nowhere")
        return " Offset x, y, z move %s towards %s." % (part.Label, "; ".join(ways))
    except Exception:
        return ""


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


def step_line(joint):
    """ "Lid - Box; limits 0 to 180 degrees; at angle 30 degrees" for a list of steps ("Angle Max
    180" left out that the least was 0: blind round 3)."""
    from .. import joints

    both = [p.Label for p in (joints.part1(joint), joints.part2(joint)) if p is not None]
    said = [" - ".join(both)]
    if joints.has_angle(joint) or joints.has_slide(joint):
        lim = limits_text(joint)
        said += ["limits " + lim if lim else "no limits", value_text(joint)]
    return "; ".join(said)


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
        if getattr(joint, "Fission180Type", "") == "AsBuiltJoint":
            row["as_built"] = True
            if joints.axis_turned_over(joint):
                row["flip"] = True
        else:
            own = joints.offsets(joint)
            if any(own[k] for k in ("x", "y", "z")):
                row["offset"] = [number(own[k]) for k in ("x", "y", "z")]
            row.update({k: v for k, v in (("offset_angle", own["angle"]), ("flip", own["flip"])) if v})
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


def names_of(chosen):
    """A name for each body that tells it from the others: its label, or its component's when
    several have one label ("Body1 and Body1" touch, said check_design of an assembly)."""
    from .. import components

    labels = [b.Label for b in chosen]
    out = []
    for body in chosen:
        name, part = body.Label, components.container_of(body)
        if labels.count(name) > 1:
            alone = sum(1 for b in chosen if components.container_of(b) is part) == 1
            name = part.Label if part and alone else "%s (%s)" % (name, body.Name)
        out.append(name if name not in out else "%s (%s)" % (name, body.Name))
    return out


def clashes(chosen, shapes, touching=False, threads=None):
    """(overlapping pairs, pairs that only touch, gaps()) of the bodies; the pairs by label, as
    analysis.interference gives them. shapes: the bodies as overlap_look.of_body gives them; threads: what is
    known of threads that screw together ({(i, j): do they overlap as they stand})."""
    from .. import analysis

    named = list(zip(names_of(chosen), shapes))
    label = {name: body.Label for (name, _s), body in zip(named, chosen)}
    found = analysis.interference(named, touching, threads)
    near = gaps(named, found)
    found = [(label[a], label[b], volume, common) for a, b, volume, common in found]
    return split_pairs(found) + (near,)


NEAR = 2.0  # mm: bodies this near each other have their gap told
GAP_TIME = 2.0  # s for all the gaps of one answer, from the first pair that is measured


class Gaps(list):
    """The rows of gaps(). cut: the time was up before every pair near each other was measured;
    failed: how many could not be measured."""

    cut = False
    failed = 0


def gaps(named, overlapping=()):
    """[(label, label, gap in mm, where)] of the bodies nearest each other that do not overlap, the
    smallest gap first; 0: they touch. named: [(label, overlap_look.of_body's)]. Fits had to
    be measured pair by pair, three calls (blind round 3). What was measured is remembered, so that
    the next answer of a big design, which has the same time, comes further. The time counts from the
    first pair measured: on a slow computer it was up before that, while the bodies' meshes were made,
    and the answer looked like "no gap"."""
    from .. import body_gap
    from .. import overlap_look as look
    from . import progress

    held = {frozenset(pair[:2]) for pair in overlapping}
    placed = [look.known(shape) if not isinstance(shape, tuple) else shape for _label, shape in named]
    began, out, wrong = None, Gaps(), None
    ends = [known.ends(place) for known, place in placed]
    for i, (one, _shape) in enumerate(named):
        a, at_a = placed[i]
        low, high = ends[i]
        for j in range(i + 1, len(named)):
            other = named[j][0]
            b, at_b = placed[j]
            if (ends[j][0] > high + NEAR).any() or (ends[j][1] < low - NEAR).any():
                continue
            if frozenset((one, other)) in held or a.free_form_faces or b.free_form_faces:
                continue
            way = at_a.inverse().multiply(at_b)
            before = look.recall(a, b, way, ("gap", NEAR))
            if before is not None:
                far, at = before
                if far is not None:
                    out.append((one, other, far, at_a.multVec(at)))
                continue
            if began is None:
                began = time.monotonic()
            elif time.monotonic() - began > GAP_TIME:
                out.cut = True
                break
            progress.step("measuring the smallest gaps")
            try:
                found = body_gap.gap(look.measured(a, at_a), look.measured(b, at_b), NEAR)
            except Exception as exc:
                out.failed, wrong = out.failed + 1, exc
                continue
            far = at = None
            if found is not None:
                far, at = found[0] if found[0] > 1e-5 else 0.0, found[1]
                out.append((one, other, far, at))
                at = at_a.inverse().multVec(at)
            look.keep(a, b, way, (far, at), ("gap", NEAR))
        if out.cut:
            break
    if wrong is not None:
        App.Console.PrintWarning(
            "[Fission 180] the gap of %d pair(s) of bodies could not be measured: %s\n"
            % (out.failed, wrong)
        )
    out.sort(key=lambda row: row[2])
    return out


def gaps_text(rows, most=6):
    """ " Smallest gaps: Lid and Box 0.2 mm (at 10, 0, 30); Pin and Box touch." An answer that is not
    whole says so (Gaps.cut, Gaps.failed)."""
    from .where_words import point

    apart = ["%s and %s %.4g mm (at %s)" % (a, b, gap, point(at)) for a, b, gap, at in rows if gap]
    touch = ["%s and %s" % (a, b) for a, b, gap, _at in rows if not gap]
    text = ""
    if apart:
        text += " Smallest gap: %s" % "; ".join(apart[:most])
        text += "; and %d more." % (len(apart) - most) if len(apart) > most else "."
    if touch:
        text += " Touching: %s" % "; ".join(touch[:most])
        text += "; and %d more." % (len(touch) - most) if len(touch) > most else "."
    if getattr(rows, "cut", False):
        text += (
            " Not all pairs of bodies near each other were measured, the time was up: there can be"
            " smaller gaps. Ask again and it goes on from here."
        )
    if getattr(rows, "failed", 0):
        text += " The gap of %d pair(s) could not be measured." % rows.failed
    return text


def overlaps(doc, among=None):
    """[(label 1, label 2, volume)] of the bodies that really overlap now; among: only pairs with
    one of these bodies (names)."""
    from .. import analysis, bodies, overlap_look

    found = [b for b in bodies.present_bodies(doc) if bodies.has_solid(b)]
    wanted = None
    if among is not None:
        moved = [b.Name in among for b in found]

        def wanted(i, j):
            return moved[i] or moved[j]

    pairs = analysis.interference([(b.Label, overlap_look.of_body(b)) for b in found], wanted=wanted)
    return [(a, b, v) for a, b, v, _s in split_pairs(pairs)[0]]


def overlaps_between(doc, one, other):
    """[(label, label, volume)] of the bodies of two components that go into each other."""
    from .. import analysis, bodies, components, overlap_look

    def solids(part):
        if bodies.is_body(part) or not components.is_component(part):
            found = [part]
        else:
            found = components.bodies_in(doc, part, recursive=True)
        return [(b.Label, overlap_look.of_body(b)) for b in found if bodies.has_solid(b)]

    first, second = solids(one), solids(other)
    here = len(first)
    pairs = analysis.interference(first + second, wanted=lambda i, j: i < here <= j)
    return [(a, b, v) for a, b, v, _s in split_pairs(pairs)[0]]


def overlap_text(rows):
    if not rows:
        return "nothing overlaps"
    return "; ".join("%s and %s overlap by %.4g mm3" % row for row in rows)
