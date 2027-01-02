# SPDX-License-Identifier: LGPL-2.1-or-later
"""Box, Cylinder, Sphere, Torus, Coil, Pipe and Gear on every body in their way, like
Extrude, Revolve, Sweep and Loft (no GUI code; primitives.build_step calls it).

Fusion's Box (and the other shapes) with Operation Cut or Intersect lists every body it
passes through in its "Objects To Cut", and the person can leave some out; a Join merges
the bodies it touches. Until 2026-12-18 Fission 180 cut only the body the shape went into
most (known issue "A Box ... that goes into two bodies cuts only the one it goes into
most"). Built from Extrude's pieces (extrude_bodies.py, imported, not changed):

  the lead      the step itself (FreeCAD's Additive / Subtractive primitive, Helix, Pipe,
                Pad or Pocket, or Fission 180's own Intersect or pipe step), in the body it
                goes into most (primitives.work_body), else the oldest body in its list
  followers     Cut / Intersect: a hidden PrimitiveFollower in each other body (Fission180Role
                ExtrudeFollower, linked to the lead by "Source": the timeline rolls back,
                suppresses, moves and deletes it with the lead, as it does an extrude's),
                which cuts that body with the lead's solid (lead_tool) or keeps what lies
                inside it; a cut that takes all of a body uses that body up (hidden)
                Join: Extrude's merge, a Combine right after the lead that merges the other
                bodies into the lead's (they are used up, like Combine's tool bodies)

The list is "bodies" in the step's own JSON (Fission180Primitive, Fission180Coil,
Fission180Pipe, Fission180Gear): the bodies' names, what the dialog's Bodies to Cut row
showed when OK was pressed. A step without it (made before 2026-12-18, by the AI tools or a
script that does not give options["bodies"]) acts on its own body only, as it did: old
designs rebuild the same.

Saved documents store "fission180.primitive_bodies.PrimitiveFollower": keep the name.
"""

import FreeCAD as App

from . import bodies, coil_touch, extrude_bodies, stood
from . import extrude_bodies_core as core
from .extrude import ExtrudeError, owner_body
from .i18n import tr

KEY = "bodies"  # in the step's JSON: the names of the bodies it acts on
OPERATIONS = ("join", "cut", "intersect")


# -- the list --------------------------------------------------------------------------------
def stored(feature, prop):
    """The bodies a step acts on (its saved list), or None for a step that acts on its own
    body only (made before 2026-12-18, or without a list)."""
    from . import primitives

    if feature is None:
        return None
    names = primitives.load_meta(feature, prop).get(KEY)
    if names is None:
        return None
    doc = feature.Document
    found = []
    for name in names:
        body = doc.getObject(name)
        if body is not None and body.TypeId == "PartDesign::Body" and body not in found:
            found.append(body)
    return found


def participants(feature, doc, options, tool_fn, prop):
    """The bodies the step acts on, oldest first, from options["bodies"]: a list (the
    dialog's row), "auto" (every body the solid passes through; a Join: also those it
    touches; tool_fn() gives the solid in design coordinates), or None: an existing step
    keeps its saved list, else None (its own body only, as before)."""
    operation = options.get("operation")
    if operation not in OPERATIONS:
        return None
    wanted = options.get(KEY)
    if wanted is None and feature is not None:
        wanted = stored(feature, prop)
    if wanted is None:
        return None
    if isinstance(wanted, str):
        if tool_fn is None:
            return None  # (a coil: its dialog gives the list; no solid to test here)
        way = extrude_bodies.bodies_in_way(doc, tool_fn(), lead=feature)
        wanted = way[1] if operation == "join" else way[0]
    result = []
    for body in wanted:
        if bodies.alive(body) and body.TypeId == "PartDesign::Body" and body not in result:
            result.append(body)
    return sorted(result, key=lambda b: b.ID)


def lead_body(src, found, feature=None):
    """The body the step itself goes in: the one it is in (an edit), else `src` (the body
    it goes into most, or its plane's), when they take part, else the oldest that does."""
    if feature is not None and owner_body(feature) in found:
        return owner_body(feature)
    if src in found:
        return src
    return sorted(found, key=lambda b: b.ID)[0]


# -- the lead's solid ------------------------------------------------------------------------
def lead_tool(lead):
    """The solid the step adds, takes away or keeps, in design coordinates: FreeCAD's own
    tool solid (AddSubShape) of a PartDesign step, else the one Fission 180's own step
    (Intersect, a pipe of its own) builds."""
    sub = None
    if "AddSubShape" in lead.PropertiesList:
        try:
            sub = lead.AddSubShape
        except Exception:
            sub = None
    if sub is not None and not sub.isNull() and sub.Solids:
        return extrude_bodies._placed_tool(lead, sub)
    proxy = getattr(lead, "Proxy", None)
    local = proxy.tool(lead) if hasattr(proxy, "tool") else None
    if local is None or local.isNull() or not local.Solids:
        raise ExtrudeError(tr("{step} has no solid to act on other bodies with.", step=lead.Label))
    out = bodies.baked(local)
    body = owner_body(lead)
    place = stood.place_of(body) if body is not None else App.Placement()
    if not place.isIdentity():
        out.transformShape(place.toMatrix(), True)
    return out


# -- the followers ---------------------------------------------------------------------------
class PrimitiveFollower(extrude_bodies.ExtrudeFollower):
    """A Box's (Cylinder's, Coil's...) step in another body: that body cut with the step's
    solid, or only what lies inside it kept. Everything comes from the lead ("Source"), so
    dialog edits, Change Parameters, formulas and reopened files all flow through it.
    Saved in files as "fission180.primitive_bodies.PrimitiveFollower": keep the name."""

    def _build(self, obj):
        base = obj.BaseFeature
        body = owner_body(obj)
        label = body.Label if body is not None else tr("this body")
        extrude_bodies._set_used_up(obj, False)
        if base is None or base.Shape.isNull() or not base.Shape.Solids:
            raise ExtrudeError(tr("{body} has no solid here for the step to act on.", body=label))
        lead = extrude_bodies.lead_of(obj)
        if (
            lead is None
            or extrude_bodies._off(lead)
            or extrude_bodies._failed(lead)
            or getattr(obj, "Suppressed", False)
        ):
            # No lead any more (deleted), or it is off: the body stays as it was.
            obj.Shape = bodies.baked(base.Shape)
            extrude_bodies._set_note(obj, "")
            return
        before = bodies.global_shape(base)
        since = bodies.moved_since(obj, body, lead)  # (a pasted copy: cut where it was)
        if since is not None:
            before = bodies.moved_by(before, since)
        tool = lead_tool(lead)
        what = lead.Label
        how = "intersect" if obj.Operation == "Intersect" else "cut"
        home = owner_body(lead)
        place = stood.place_of(home) if home is not None else App.Placement()
        if coil_touch.touches(lead, before, place):
            result = coil_touch.result(lead, before, tool, how, place)
            if result is None:
                raise ExtrudeError(coil_touch.SAID % how)
        elif how == "intersect":
            result = before.common(tool)
        else:
            result = before.cut(tool)
        solids = bodies.solids_of(result)
        if not solids:
            if obj.Operation == "Intersect":
                raise ExtrudeError(
                    tr("{body} does not overlap {step}, so Intersect would leave nothing of it.", body=label, step=what)
                )
            # The cut takes all of the body: it is used up (hidden, back when the step is
            # undone, suppressed or rolled back), as an extrude's cut does.
            obj.Shape = bodies.baked(base.Shape)
            extrude_bodies._set_note(obj, "")
            extrude_bodies._set_used_up(obj, True)
            return
        shape = bodies.as_result(solids, refine=bool(obj.Refine))
        note = ""
        if abs(shape.Volume - before.Volume) < 1e-9 and obj.Operation == "Cut":
            note = tr("{step} no longer reaches {body}; it stays as it was.", step=what, body=label)
        extrude_bodies._set_note(obj, note)
        if since is not None:
            shape = bodies.moved_by(shape, since.inverse())
        obj.Shape = bodies.to_local(shape, body)


def _new_follower(body, lead, operation, times):
    obj = extrude_bodies._new_follower(body, lead, operation, times)
    PrimitiveFollower(obj)  # (an extrude's follower, built from the step's solid)
    return obj


def followers_of(lead):
    return extrude_bodies.followers_of(lead)


def is_lead(obj):
    """True for a step that drives hidden steps in other bodies."""
    try:
        return bool(extrude_bodies.followers_of(obj))
    except Exception:
        return False


def _save(lead, found, prop):
    from . import primitives

    meta = primitives.load_meta(lead, prop)
    if found is None:
        if KEY not in meta:
            return
        meta.pop(KEY)
    else:
        meta[KEY] = [b.Name for b in found]
    primitives.save_meta(lead, meta, prop)


def sync(lead, found, operation, prop, old=None):
    """Make the follower steps match the bodies the step acts on (`found`, None: its own
    body only): keep, update, remove, create, as Extrude's (extrude_bodies.sync_followers).
    `old`: the step this one replaces (its followers move over). Saves the list."""
    home = owner_body(lead)
    others = []
    if found and operation in OPERATIONS:
        others = [b for b in found if b is not home]
    have = []
    olds = followers_of(old) if old is not None and old is not lead else []
    for obj in followers_of(lead) + olds:
        if obj not in have and owner_body(obj) is not None:
            have.append(obj)
    doc = lead.Document
    places = stood.known(lead if old is None else old)
    if old is not None:
        stood.hand_over(old, lead)
    plan = core.follower_plan(
        operation,
        home.Name,
        [b.Name for b in others],
        [
            (o.Name, owner_body(o).Name, "merge" if extrude_bodies.is_merge(o) else "cut")
            for o in have
        ],
    )
    for name in plan["remove"]:
        extrude_bodies.remove_follower(doc.getObject(name))
    kind = "Intersect" if operation == "intersect" else "Cut"
    touched = set()
    times = None
    for body in others if operation in ("cut", "intersect") else []:
        name = plan["keep"].get(body.Name)
        if name is None:
            if times is None:
                times = extrude_bodies.step_times(doc)
            obj = _new_follower(body, lead, kind, times)
            stood.enter(obj, places)
            touched.add(body.Name)
        else:
            obj = doc.getObject(name)
            if obj.Source is not lead:
                obj.Source = lead
            if obj.Operation != kind:
                obj.Operation = kind
    if operation == "join" and others:
        if plan["new_merge"]:
            merge = extrude_bodies._new_merge(lead)
        else:
            merge = doc.getObject(plan["merge"])
            extrude_bodies._add_source(merge, lead)
        tools = [t for t in merge.Tools if bodies.alive(t) and owner_body(t) in others]
        taken = {owner_body(t).Name for t in tools}
        for body in others:
            if body.Name not in taken and body.Tip is not None:
                tools.append(body.Tip)
        if list(merge.Tools) != tools:
            merge.Tools = tools
    _save(lead, found if operation in OPERATIONS else None, prop)
    relabel(lead)
    for name in touched:
        extrude_bodies._show_only_tip(doc.getObject(name))


def relabel(lead):
    """The followers' names after their step's ("Box1 (Body2)", "Box1 (merge)")."""
    for obj in followers_of(lead):
        if extrude_bodies.is_merge(obj):
            label = "%s (merge)" % lead.Label  # no-tr
        else:
            body = owner_body(obj)
            label = "%s (%s)" % (lead.Label, body.Label if body is not None else "?")
        if obj.Label != label:
            obj.Label = label


def finish(lead):
    """After the step became its body's end: a Join's merge is the end then."""
    extrude_bodies.merge_tip(lead)


def problem(lead):
    """("error" | "warning", reason) of the first follower with a problem, or ("", "")."""
    return extrude_bodies.follower_problem(lead)
