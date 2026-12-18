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

Needs FreeCAD only inside the functions that measure.
"""

RULES = 3  # what the AI tools' calls are built with
AUTO_INTO = 2  # the first rules whose automatic operation looks at every shown body
PICKED_INTO = 3  # the first rules whose given operation acts on the body it goes into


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


def picked_into(step):
    """True when the step's given join / cut / intersect acts on the body it goes into
    (rules >= 3), as the one-step tools' dialogs do."""
    return of(step) >= PICKED_INTO and (step or {}).get("operation") in ("join", "cut", "intersect")


def picked_body(found, home, options):
    """For the one-step tools with an operation given (picked_into): options["into"] set to
    the body it acts on when that is not `home`, as choose_one_body does for "auto"."""
    from fission180 import extrude_bodies_core as core

    _operation, into, joinable = found
    body = core.one_body(options["operation"], home, into, joinable)
    if body is not None and body is not home:
        options["into"] = body.Name
    else:
        options.pop("into", None)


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


def _say(notes, operation, bodies, doc=None):
    if notes is None:
        return
    if operation == "new_body" and doc is not None:
        from fission180 import extrude_bodies

        if not extrude_bodies.any_solid(doc):
            return  # (the design's first solid: there was nothing to join or cut)
    labels = []
    for body in bodies or ():
        label = getattr(body, "Label", None)
        if label and label not in labels:
            labels.append(label)
    notes.append(chosen(operation, labels))


def choose_bodies(doc, tool, options, notes=None):
    """For Revolve, Sweep and Loft: options["operation"] as the dialog proposes it, and
    their Bodies to Cut row as the dialog fills it ("auto": every body in the way) when the
    step names none. Returns the operation. notes: the answer's notes get which one."""
    operation, into, joinable = choose(doc, tool)
    options["operation"] = operation
    if operation in ("join", "cut") and options.get("bodies") is None:
        options["bodies"] = "auto"
    _say(
        notes,
        operation,
        into if operation == "cut" else joinable if operation == "join" else (),
        doc,
    )
    return operation


def choose_one_body(found, home, options, notes=None):
    """For the one-step tools (Box, Cylinder, Sphere, Torus, Coil, Pipe): `found` is
    choose()'s answer; options["operation"] is set to it and options["into"] to the body
    the step acts on when that is not `home` (extrude_bodies_core.one_body). Returns the
    operation. notes: the answer's notes get which one."""
    from fission180 import extrude_bodies_core as core

    operation, into, joinable = found
    options["operation"] = operation
    body = core.one_body(operation, home, into, joinable)
    if body is not None and body is not home:
        options["into"] = body.Name
    else:
        options.pop("into", None)
    doc = getattr(home, "Document", None)
    _say(notes, operation, [body] if operation in ("join", "cut") and body is not None else (), doc)
    return operation
