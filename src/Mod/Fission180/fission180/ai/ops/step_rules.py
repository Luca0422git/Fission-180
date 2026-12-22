# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules a design step follows: its "rules" key (a whole number, 1 when it has none).

A rule of the step language can only change for steps that say they follow it: the golden
models and every step list written before keep building exactly what they built. The AI
tools' calls are built with the newest rules (fission180/ai/executor.py, _prepared); a new
golden model asks for them with a top-level "rules" (Fission180Tests/golden/runner.py).

  1  the rules until 2026-12-17
  2  "operation": "auto" of sf_revolve, sf_sweep, sf_loft, sf_primitive, sf_coil and sf_pipe
     looks at every shown body of any component, as their dialogs do
     (extrude_bodies_core.operation_into: more than half inside shown bodies -> Cut,
     touching a body of the active component -> Join, else New Body), and the step acts on
     the body it goes into (Revolve, Sweep, Loft: Bodies "auto"; the one-step tools: the
     body it goes into most, primitives.work_body). Rules 1 looked at the current body only.
  3  an operation given (join, cut, intersect) of sf_primitive, sf_coil and sf_pipe acts on
     the body it goes into too, as their dialogs do for an operation the person picked
     (extrude_bodies_core.one_body): a box cut into the plate while another body was the
     current one cut nothing (2026-12-18, the AI hunt). Rules 2 acted on the current body.
  4  a step stays in the component it works in (the AI's active component), with or without
     the window, as the dialogs do:
       - the automatic operation (and a Join given) of sf_primitive, sf_coil, sf_pipe,
         sf_revolve, sf_sweep and sf_loft joins only bodies of that component (in_component;
         components.may_change does it in the window). Without the window (the headless AI
         host: the command line, the MCP server's --headless) a box made in a new, empty
         component beside another component's plate was joined to that plate.
       - after a step that cut, joined or intersected a body of ANOTHER component (a Cut by
         itself of a part it lies mostly inside, Extrude's row 1b), the AI goes on working
         in its own body (works_in), as the dialogs' OK leaves the active component alone
         (components.activate_result). Rules 3 made the other component's body the one
         worked in: the next sketch or box went into that component, and in the window it
         became the active component (2026-12-18, CI scenario ai_plan_approach).
     A Cut by itself still goes into another component's part the new solid lies mostly
     inside (parity/extrude-presspull.md, row 1b): the answer names that part's component.
  5  a whole sketch given as the profile of extrude, sf_revolve, sf_sweep or sf_loft keeps
     the areas it covers when it is built (as the Extrude dialog takes a selected sketch,
     holes left out): the step still links the whole sketch (the same faces and edges, in
     the same order), and the moment the sketch gets other curves (drawn, projected) or
     loses one, it takes those areas instead (sketch_area_id.keep_whole). A projected or
     drawn line no longer breaks it ("Wire is not closed") and a new closed shape is not
     extruded too (Fusion keeps the profiles picked). Its areas are found by the curves
     around them; a sketch drawn again (its curves deleted and new ones drawn, 2026-12-20
     report) makes the step take the whole sketch again, as drawn now
     (sketch_area_id.back_to_whole). Rules 4 and before extrude the whole sketch as it is at
     each compute.
  6  the Front plane (XZ) counts Fusion's way, as the dialogs do: plus is +Y, away from
     someone looking at the front (parity/extrude-presspull.md, "One rule on the Front plane
     for every command"). A sketch's or a plane's offset from XZ, an extrude of a sketch on
     it (the sketch is marked as the dialog marks it: extrude.adopt_fusion_side), a Box,
     Cylinder or Coil height (their "front" note), a Gear thickness (gear.FRONT_KEY) and a
     Rib's One Side. A point in the XZ plane stays where it was: sketch and shape x / y are
     X / Z on every rules. Rules 1 to 5 count along FreeCAD's normal of XZ, -Y.
  7  extrude's join, cut or intersect with no bodies given acts on the shown bodies the
     extrusion passes through (a Join: also those it touches), as the Extrude dialog's
     Bodies to Cut / Join row starts and as Fusion's Extrude does; a Join keeps to the
     bodies of the component it works in (rule 4) and makes a new body when it reaches none
     of them (said in the answer); the first solid of an empty body (new_body, a rebuild)
     still goes into that body. Rules 6 and before acted on the profile's own body only:
     with body A active, a Join drawn into body B made a new body (the 2026-12-20 report).

  8  a path or rail of sf_sweep and the path of sf_pipe given as one curve of a sketch with
     its chain follows the curves joined to it round sharp corners too, as Fusion's Chain
     Selection does (curves.path_chain; the sweep is mitred there). Rules 7 and before stop at
     the first corner: only the curves that continue smoothly.
  9  a closed loft (sf_loft, sf_surface loft) passes smoothly through its first profile, as
     Fusion's does and as the dialogs build it (loft.py, smooth_close). Rules 8 and before
     turn a corner there, as OpenCASCADE's loft does.
  10 a sweep along a guide rail (sf_sweep) shorter than its path ends square to the path where
     the rail ends (the dialog's Extent, Perpendicular to Path) unless "rail_extent" says
     "full". Rules 9 and before go on to the path's end.
  11 a base or contour flange (sf_flange) of a sketch on the Front plane goes to +Y, where an
     extrude of that sketch goes and as the Flange dialog makes it (sheetmetal_flange.FRONT).
     Rules 10 and before went along FreeCAD's normal of XZ, -Y.
  12 a loft along one or two rails between profiles that turn (sf_loft), and every surface loft
     along rails, is built with Fission 180's own skin: exact, where rules 11 and before fit
     eight sections (up to 1 % off).

Needs FreeCAD only inside the functions that measure.
"""

RULES = 12  # what the AI tools' calls are built with
AUTO_INTO = 2  # the first rules whose automatic operation looks at every shown body
PICKED_INTO = 3  # the first rules whose given operation acts on the body it goes into
OWN_COMPONENT = 4  # the first rules whose steps stay in the component they work in
KEEPS_AREAS = 5  # the first rules whose whole-sketch profile is the sketch's areas
FRONT_AWAY = 6  # the first rules that count the Front plane Fusion's way (+Y)
TOUCHED = 7  # the first rules whose extrude acts on the bodies it reaches
CORNERS = 8  # the first rules whose sweep and pipe paths chain round sharp corners
SMOOTH_CLOSE = 9  # the first rules whose closed lofts have no corner at the first profile
SQUARE_END = 10  # the first rules whose rail sweeps end square where a shorter rail ends
FINE_RAILS = 12  # the first rules whose lofts follow one or two rails exactly where they turn
FLANGE_AWAY = 11  # the first rules whose flanges go to +Y from the Front plane


def of(step):
    """The rules `step` follows (1 when it does not say, or says something unreadable)."""
    try:
        value = int((step or {}).get("rules", 1))
    except (TypeError, ValueError):
        return 1
    return max(1, value)


def with_rules(step, rules=RULES):
    """`step` marked with `rules` (a copy), unless it already says which it follows."""
    if not isinstance(step, dict) or "rules" in step:
        return step
    out = dict(step)
    out["rules"] = rules
    return out


def auto_into(step):
    """True when the step's automatic operation looks at every shown body (rules >= 2)."""
    return of(step) >= AUTO_INTO


def chains_corners(step):
    """True when a sweep's or pipe's path chains round sharp corners (rules >= 8)."""
    return of(step) >= CORNERS


def closes_smoothly(step):
    """True when a closed loft goes smoothly through its first profile (rules >= 9)."""
    return of(step) >= SMOOTH_CLOSE


def fine_rails(step):
    """True when a loft follows one or two rails with Fission 180's own skin (rules >= 12)."""
    return of(step) >= FINE_RAILS


def rail_extent(step):
    """Where a sweep along a guide rail ends when the step does not say (rules 10)."""
    return "perpendicular" if of(step) >= SQUARE_END else "full"


def keeps_areas(step):
    """True when a whole sketch given as a profile is taken as its areas (rules >= 5)."""
    return of(step) >= KEEPS_AREAS


def keep_whole(step, feature):
    """Rules 5: a step that took a whole sketch keeps the areas it covers now, once the sketch
    gets more curves or loses some (sketch_area_id.note_whole / keep_whole). Until then it
    stays the whole sketch it always was: the same faces and edges, in the same order."""
    if not keeps_areas(step):
        return
    try:
        from fission180 import sketch_area_id

        sketch_area_id.note_whole(feature)
    except Exception as exc:
        from fission180 import warn

        warn("%s: its areas are not noted: %s" % (getattr(feature, "Label", "?"), exc))


def picked_into(step):
    """True when the step's given join / cut / intersect acts on the body it goes into
    (rules >= 3), as the one-step tools' dialogs do."""
    return of(step) >= PICKED_INTO and (step or {}).get("operation") in ("join", "cut", "intersect")


def own_component(step):
    """True when the step stays in the component it works in (rules >= 4): it joins only
    bodies of that component, and a body of another component it changed does not become
    the one the AI works in."""
    return of(step) >= OWN_COMPONENT


def same_component(body, home):
    """True when `body` lies directly in the component of `home` (a body; the root counts as
    a component). True when it cannot be told."""
    try:
        from fission180 import components

        return components.container_of(body) is components.container_of(home)
    except Exception:
        return True


def in_component(found, home, step):
    """choose()'s answer (operation, into, joinable) for a step that stays in its component
    (own_component): only bodies of `home`'s component may be joined, so a Join that touched
    nothing else becomes a New Body; a Cut (more than half inside shown bodies, of any
    component: parity row 1b) is kept. Other steps (rules < 4), or no `home`: `found` as it is.
    In the window choose() already keeps the active component's bodies only
    (components.may_change); without it every body counted."""
    if home is None or not own_component(step):
        return found
    operation, into, joinable = found
    keep = [b for b in joinable or () if same_component(b, home)]
    if operation == "join" and not keep:
        operation = "new_body"
    return operation, into, keep


def _made_by(body, feature):
    """True when no solid of `body` is older than `feature` (the step made the body: New
    Body, New Component; a hidden step it added after itself, such as the pieces of an
    extrude of separate solids, is newer), as components.activate_result tells it."""
    first = getattr(feature, "ID", None)
    if first is None:
        return False
    older = list(getattr(body, "Group", ()))
    base = getattr(body, "BaseFeature", None)  # (a body made from a solid brought in)
    if base is not None:
        older.append(base)
    for obj in older:
        if obj is feature:
            continue
        try:
            if obj.ID >= first:
                continue
            shape = getattr(obj, "Shape", None)
            if shape is not None and not shape.isNull() and shape.Solids:
                return False
        except Exception:
            continue
    return True


def works_in(before, body, feature, step):
    """The body the AI works in after `step` put `feature` into `body` (`before`: the body it
    worked in): `body` (Fusion: a new body becomes the one you work on), except, for a step
    that stays in its component (own_component), an existing body of ANOTHER component the
    step cut, joined or intersected: then `before`, as the dialogs' OK leaves the active
    component alone (components.activate_result)."""
    if body is None:
        return before
    if before is None or body is before or not own_component(step):
        return body
    try:
        from fission180 import components

        if not components.alive(before) or same_component(body, before):
            return body
        if _made_by(body, feature):
            return body
    except Exception:
        return body
    return before


def picked_body(found, home, options, step=None):
    """For the one-step tools with an operation given (picked_into): options["into"] set to
    the body it acts on when that is not `home`, as choose_one_body does for "auto". A Join
    given joins only bodies of `home`'s component when the step stays there (in_component)."""
    from fission180 import extrude_bodies_core as core

    _operation, into, joinable = in_component(found, home, step)
    body = core.one_body(options["operation"], home, into, joinable)
    if body is not None and body is not home:
        options["into"] = body.Name
    else:
        options.pop("into", None)


def front(step):
    """True when the step counts the Front plane Fusion's way (rules >= 6)."""
    return of(step) >= FRONT_AWAY


def flange_front(step):
    """True when a flange of a sketch on the Front plane goes to +Y (rules >= 11)."""
    return of(step) >= FLANGE_AWAY


def offset_along(step, plane, offset):
    """A sketch's or a plane's offset from the origin plane `plane` ("XY", "XZ", "YZ") as
    FreeCAD's attachment takes it (along the plane's own normal): on XZ with rules 6 a plus
    goes to +Y, against FreeCAD's normal."""
    offset = float(offset or 0.0)
    if plane == "XZ" and front(step) and offset:
        return -offset
    return offset


def front_shape(step, ref, options, box=False):
    """Rules 6 for a Box, Cylinder, Sphere, Torus or Coil (`options` changed in place): the
    "front" note the dialog gives a new one (its height counts +Y on the Front plane:
    primitives.front_turned). That note also turns the plane's frame round (its y is -Z
    there), so on the Front plane the step's y (and a box's side sy) turn round too: the
    step's x / y stay the plane's X / Z, as on every rules. Returns `options`."""
    if not front(step):
        return options
    from fission180 import primitives

    options["front"] = True
    if primitives.front_turned(ref, options):
        turn_y(options, box)
    return options


def turn_y(options, box=False):
    """The y (and a box's side sy) of a shape in the Front plane's turned frame."""
    if "y" in options:
        options["y"] = -float(options["y"])
    if box:
        options["sy"] = -float(options.get("sy", 1.0))
    return options


def choose(doc, tool):
    """(operation, [bodies the solid `tool` goes into, most first], [bodies of the active
    component it touches]) as the dialogs choose them (extrude_bodies.auto_into)."""
    from fission180 import extrude_bodies

    return extrude_bodies.auto_into(doc, tool)


_OPERATION_WORDS = {"join": "Join", "cut": "Cut", "new_body": "New Body"}


def chosen(operation, labels):
    """The answer's sentence for an operation chosen by itself (operation "auto"): which one
    and the bodies it acts on, so the agent knows a box became a cut. labels: those bodies'
    names (none for a New Body)."""
    word = _OPERATION_WORDS.get(operation, str(operation))
    if operation == "cut":
        why = "most of it is inside %s" % _and(labels) if labels else "it is inside the part"
        what = "Cut from %s" % _and(labels) if labels else "Cut"
    elif operation == "join":
        why = "it touches %s" % _and(labels) if labels else "it touches the part"
        what = "Join to %s" % _and(labels) if labels else "Join"
    else:
        why = "it touches no body of the active component"
        what = word
    return "Operation chosen by itself: %s (%s; give operation to choose another)." % (what, why)


def _and(labels):
    labels = [str(x) for x in labels]
    if len(labels) <= 1:
        return "".join(labels)
    return "%s and %s" % (", ".join(labels[:-1]), labels[-1])


def _named(body, home):
    """How the answer names a body: its label, with its component when that is not the one
    of `home` (the body the step works in): "Body1 of component Base", "Body1 at the
    design's top level" (every component has a Body1: a Cut of another component's part
    read as a Cut of the active component's own)."""
    label = getattr(body, "Label", None)
    if not label or home is None or same_component(body, home):
        return label
    try:
        from fission180 import components

        container = components.container_of(body)
    except Exception:
        return label
    if container is None:
        return "%s at the design's top level" % label
    return "%s of component %s" % (label, container.Label)


def _say(notes, operation, bodies, doc=None, home=None):
    if notes is None:
        return
    if operation == "new_body" and doc is not None:
        from fission180 import extrude_bodies

        if not extrude_bodies.any_solid(doc):
            return  # (the design's first solid: there was nothing to join or cut)
    labels = []
    for body in bodies or ():
        label = _named(body, home)
        if label and label not in labels:
            labels.append(label)
    notes.append(chosen(operation, labels))


def _joined_in_component(doc, tool, home):
    """A Join's Bodies row for a Revolve, Sweep or Loft that stays in `home`'s component:
    "auto" (every body it touches, as the dialog lists them) when they all lie there, else
    the list of those that do (without the window "auto" lists every component's)."""
    from fission180 import extrude_bodies

    try:
        touching = extrude_bodies.bodies_in_way(doc, tool)[1]
    except Exception:
        return "auto"
    keep = [b for b in touching if same_component(b, home)]
    return "auto" if len(keep) == len(touching) else keep


def choose_bodies(doc, tool, options, notes=None, home=None, step=None):
    """For Revolve, Sweep and Loft: options["operation"] as the dialog proposes it, and
    their Bodies to Cut row as the dialog fills it ("auto": every body in the way) when the
    step names none. Returns the operation. notes: the answer's notes get which one. home:
    the body the step works in; with `step` (rules 4: in_component) a Join stays in its
    component."""
    operation, into, joinable = in_component(choose(doc, tool), home, step)
    options["operation"] = operation
    if operation in ("join", "cut") and options.get("bodies") is None:
        options["bodies"] = "auto"
        if operation == "join" and home is not None and own_component(step):
            options["bodies"] = _joined_in_component(doc, tool, home)
    _say(
        notes,
        operation,
        into if operation == "cut" else joinable if operation == "join" else (),
        doc,
        home,
    )
    return operation


def choose_one_body(found, home, options, notes=None, step=None):
    """For the one-step tools (Box, Cylinder, Sphere, Torus, Coil, Pipe): `found` is
    choose()'s answer; options["operation"] is set to it and options["into"] to the body
    the step acts on when that is not `home` (extrude_bodies_core.one_body). Returns the
    operation. notes: the answer's notes get which one. With `step` (rules 4: in_component)
    a Join stays in `home`'s component."""
    from fission180 import extrude_bodies_core as core

    operation, into, joinable = in_component(found, home, step)
    options["operation"] = operation
    body = core.one_body(operation, home, into, joinable)
    if body is not None and body is not home:
        options["into"] = body.Name
    else:
        options.pop("into", None)
    doc = getattr(home, "Document", None)
    _say(
        notes,
        operation,
        [body] if operation in ("join", "cut") and body is not None else (),
        doc,
        home,
    )
    return operation


def touched(step):
    """True when an extrude acts on the bodies it reaches (rules >= 7)."""
    return of(step) >= TOUCHED


def extrude_bodies(builder, step, profile, options):
    """Rules 7: options["bodies"] (changed in place) for an extrude's join, cut or intersect
    that names no bodies: the shown bodies the extrusion passes through (a Join: or touches),
    as the Extrude dialog starts its Bodies row; a Join only those of the component it works
    in (rule 4). Left unset when it cannot be told (an extrude up to a whole body): the
    profile's own body then, as before. Adds a note to the answer when a Join reaches none."""
    if not touched(step) or "bodies" in options:
        return
    operation = options.get("operation")
    if operation not in ("join", "cut", "intersect"):
        return
    from fission180 import extrude
    from fission180 import extrude_bodies as bodies_of

    home = getattr(builder, "body", None)
    try:
        profiles = extrude.normalize(profile)
        own = extrude.owner_body(profiles[0][0]) or home
    except Exception:
        profiles, own = None, home
    if operation == "join" and not _has_solid(own):
        return  # the first solid of an empty body (new_body, a rebuild) goes into it
    try:
        found = bodies_of.touched_bodies(profiles, extrude.options_with_defaults(options))
    except Exception:
        found = None
    if found is None:
        return
    if operation == "join" and home is not None and own_component(step):
        found = [b for b in found if same_component(b, home)]
    if operation == "join" and not found:
        # the profile's own body, as before: it touches none of it, so a new body
        # (extrude.build), said in the answer
        try:
            builder.notes.append(
                "The Join reached no shown body of this component, so it made a new body "
                "(as Fusion's Join does); to add it to a body, give bodies or draw the profile "
                "where it touches that body."
            )
        except Exception:
            pass
        return
    options["bodies"] = list(found)


def _has_solid(body):
    try:
        return body is not None and not body.Shape.isNull() and bool(body.Shape.Solids)
    except Exception:
        return False
