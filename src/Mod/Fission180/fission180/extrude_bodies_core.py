# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several bodies in one Extrude, the parts that need no FreeCAD (unit tested).

Fusion's Extrude acts on every body it passes through, and its dialog lists them in a row
that the user can click to leave a body out or take it back. Fission 180's own wording for
that row is "Bodies to Cut" / "Bodies to Join" / "Bodies to Intersect" (Fusion's label is
not copied). The document side is extrude.py (followers, touched_bodies); the dialog is
extrude_ui.py. Bodies are plain names here.
"""

from .i18n import tr, trn

ROW_LABELS = {
    "cut": tr("Bodies to Cut"),
    "join": tr("Bodies to Join"),
    "intersect": tr("Bodies to Intersect"),
}


def row_label(operation):
    """The dialog row's label for an operation ("" = no row: New Body acts on no body)."""
    return ROW_LABELS.get(operation, "")


def count_text(count):
    """What the row's button says: "1 body", "3 bodies", "" when there is none."""
    if count <= 0:
        return ""
    return trn("{n} body", "{n} bodies", count)


def names_text(labels, limit=6):
    """The names under the row ("Body1, Body2"); a long list ends with "and N more"."""
    labels = list(labels)
    if len(labels) <= limit:
        return ", ".join(labels)
    return tr("{names} and {count} more", names=", ".join(labels[:limit]), count=len(labels) - limit)


def used_up_text(labels):
    """The note under the row when the cut takes all of some bodies (they go on OK)."""
    labels = list(labels)
    if not labels:
        return ""
    if len(labels) == 1:
        return tr("All of {body} is inside the cut, so {body} goes.", body=labels[0])
    return tr("{bodies} are wholly inside the cut, so they go.", bodies=names_text(labels))


def hidden_note(labels, operation):
    """The one sentence every tool says when its Cut, Intersect or Join leaves hidden bodies
    out (Extrude, Revolve, Sweep, Loft, Pipe, Coil, Box and the other shapes): which, and
    how to take them in. "" without names. (Wave 7, fix-10: since fix-9 left the hidden
    body out, Revolve said "There is no solid to cut yet" of the Hot End's bore, cut with
    the Nozzle's body hidden as the book does it: there was a solid, only hidden.)"""
    labels = [x for x in labels or [] if x]
    if not labels:
        return ""
    count, names = len(labels), ", ".join(labels[:3]) + (" ..." if len(labels) > 3 else "")
    if operation == "join":
        return trn(
            "Hidden bodies are not joined ({bodies} is hidden): show it, then start again.",
            "Hidden bodies are not joined ({bodies} are hidden): show them, then start again.",
            count,
            bodies=names,
        )
    if operation == "intersect":
        return trn(
            "Hidden bodies are not intersected ({bodies} is hidden): show it, then start again.",
            "Hidden bodies are not intersected ({bodies} are hidden): show them, then start again.",
            count,
            bodies=names,
        )
    return trn(
        "Hidden bodies are not cut ({bodies} is hidden): show it, then start again.",
        "Hidden bodies are not cut ({bodies} are hidden): show them, then start again.",
        count,
        bodies=names,
    )


def participants(touched, excluded):
    """The bodies the extrude acts on: those in its way, minus the ones clicked away
    (order kept)."""
    excluded = set(excluded)
    return [b for b in touched if b not in excluded]


def toggle(touched, excluded, body):
    """A click on `body` with the row active: (new excluded set, what happened) with what
    happened "dropped", "added" or "not_in_way" (the extrusion does not reach it: Fusion
    cannot cut a body the extrusion does not touch)."""
    excluded = set(excluded)
    if body not in touched:
        return excluded, "not_in_way"
    if body in excluded:
        excluded.discard(body)
        return excluded, "added"
    excluded.add(body)
    return excluded, "dropped"


def excluded_for_edit(touched, stored):
    """Editing an extrude: the bodies in its way now that its saved list leaves out (the
    user had clicked them away), so the dialog starts from the saved list."""
    if stored is None:
        return set()
    stored = set(stored)
    return {b for b in touched if b not in stored}


def auto_operation(
    starts_inside, touches, symmetric=False, starts_on=False, overlaps=False, inside_others=False
):
    """The operation the dialog shows until the person picks one (Fusion's rule; sources in
    parity/extrude-presspull.md, "The Operation rule"), in this order:

      starts_inside  the extrusion starts in the material of a body of the active
                     component: a face pushed in, a profile on a plane through the part
                     (a symmetric extrude: on both sides of the profile)         -> Cut
      inside_others  it lies mostly inside shown bodies of OTHER components (a profile
                     pushed into the part of another component; Autodesk: "mostly inside
                     another visible body"). A link that only overlaps another component's
                     pin is mostly outside it and is no Cut (the report's bug 10)  -> Cut
      starts_on      it starts on a face of a body that belongs to the active component and
                     goes away from it (also when it runs into another part of the body
                     further on: the person is building on that face)            -> Join
      overlaps       it starts in the air and reaches into a body of the active component
                     further on (a profile beside a step, To Object the underside; a sliver
                     along an edge is no overlap)                                -> Cut
      touches        it only touches a body that belongs to the active component  -> Join
      none of them   (also: the active component has no solid yet)                -> New Body

    A symmetric extrude follows the same rule (before wave 7 it never cut by itself: the
    book's donut bite came out as five cylinders joined on). `symmetric` is kept for
    callers of the old signature and changes nothing."""
    if starts_inside or inside_others:
        return "cut"
    if starts_on:
        return "join"
    if overlaps:
        return "cut"
    if touches:
        return "join"
    return "new_body"


OTHERS_SHARE = 0.5  # "mostly inside": more than half of the new solid


def mostly_inside(shared, volume, share=OTHERS_SHARE):
    """True when the volumes the new solid shares with other bodies (`shared`, one number
    per body; bodies do not overlap each other) add up to more than `share` of its own
    `volume`: Fusion's "the new body's volume is mostly inside another visible body"."""
    try:
        volume = float(volume)
        if volume <= 0.0:
            return False
        return sum(max(0.0, float(v)) for v in shared) > share * volume
    except Exception:
        return False


INTO_SHARE = 0.5  # "mostly inside": more than half of the new solid


def operation_into(volume, shared, joinable, share=INTO_SHARE):
    """The operation Revolve, Sweep, Loft, Coil, Pipe, Box, Cylinder, Sphere, Torus and Gear
    propose until the person picks one: (operation, the bodies it acts on). Extrude's rule
    (parity/extrude-presspull.md, "The Operation rule", rows 1b, 4 and 5) for a solid that is
    not pushed out of a profile:

      volume    the new solid's volume
      shared    [(body, volume the new solid shares with it)] for every shown body it goes
                into, of ANY component (oldest first)
      joinable  the bodies of the active component it overlaps or touches (oldest first)

    More than half of the new solid inside those bodies together -> ("cut", the bodies it
    goes into, most shared first): pushed into another body, it cuts that body (until
    2026-12-17 only the tool's own body counted, so a revolve or a box pushed into the
    block beside stayed a New Body or a Join). Otherwise it overlaps or touches a body
    of the active component -> ("join", those bodies); else ("new_body", []). The tolerance
    is the one the tools used for their own body ("inside > outside")."""
    try:
        volume = float(volume)
        found = [(b, float(v)) for b, v in shared or [] if float(v) > 0.0]
    except Exception:
        volume, found = 0.0, []
    total = sum(v for _b, v in found)
    if volume > 0.0 and total > share * volume + 0.5e-6 * max(1.0, volume):
        order = sorted(range(len(found)), key=lambda i: (-found[i][1], i))
        return "cut", [found[i][0] for i in order]
    joinable = list(joinable or [])
    if joinable:
        return "join", joinable
    return "new_body", []


def one_body(operation, home, cut, joinable):
    """The body a one-step tool (Box, Cylinder, Sphere, Torus, Coil, Pipe, Gear: one step in
    one body) acts on. Revolve, Sweep and Loft list every body in their Bodies to Cut row
    instead. home: the plane's or path's body; cut / joinable: operation_into's lists.

      Cut, Intersect  the body it goes into most (home when it goes into none)
      Join            home when it touches home, else the first body of the active
                      component it touches ("Join to the nearest one"), else home (the
                      build then makes a new body: it touches nothing)
      New Body ...    home"""
    if operation in ("cut", "intersect"):
        return cut[0] if cut else home
    if operation == "join":
        joinable = list(joinable or [])
        if home in joinable or not joinable:
            return home
        return joinable[0]
    return home


def scope(names_inside, names_direct, through, touching):
    """What of the bodies in the extrusion's way counts for the automatic operation:
    (overlaps, touches). An automatic Cut looks at the bodies inside the active component
    (`names_inside`, the components in it included; None: every body, the root is active),
    an automatic Join at the bodies that belong to the active component itself
    (`names_direct`; Fusion joins only bodies of the active component, forum "Recurring
    problem with Join vs New Body"). A body of another component never turns the extrude
    into a Join, and into a Cut only when the extrusion lies mostly inside it
    (auto_operation's inside_others; the report's bug 10: a new component's first extrude,
    a link around a pin, cut the pin of another component)."""
    inside = None if names_inside is None else set(names_inside)
    direct = None if names_direct is None else set(names_direct)
    overlaps = any(inside is None or b in inside for b in through)
    touches = any(direct is None or b in direct for b in touching)
    return overlaps, touches


def follower_plan(operation, home, others, have):
    """How the hidden follower steps must change (keep, remove, create), like Move's steps.

    operation  join | cut | intersect | new_body
    home       the lead's body
    others     the other bodies the extrude acts on
    have       [(follower name, its body, "cut" | "merge")]: the followers there are now

    Returns {"keep": {body: name}, "merge": name or None, "remove": [names],
    "create": [bodies needing a cut/intersect follower], "new_merge": bool}.
    Cut / Intersect: one follower per other body. Join: one merge in the lead's body."""
    others = [b for b in others if b != home]
    cut_like = operation in ("cut", "intersect")
    keep, merge, remove = {}, None, []
    for name, body, kind in have:
        if kind == "merge":
            if operation == "join" and others and body == home and merge is None:
                merge = name
                continue
        elif cut_like and body in others and body not in keep:
            keep[body] = name
            continue
        remove.append(name)
    create = [b for b in others if b not in keep] if cut_like else []
    return {
        "keep": keep,
        "merge": merge,
        "remove": remove,
        "create": create,
        "new_merge": operation == "join" and bool(others) and merge is None,
    }
