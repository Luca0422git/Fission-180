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

Needs FreeCAD only inside the functions that measure.
"""

RULES = 2  # what the AI tools' calls are built with
AUTO_INTO = 2  # the first rules whose automatic operation looks at every shown body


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


def choose(doc, tool):
    """(operation, [bodies the solid `tool` goes into, most first], [bodies of the active
    component it touches]) as the dialogs choose them (extrude_bodies.auto_into)."""
    from fission180 import extrude_bodies

    return extrude_bodies.auto_into(doc, tool)


def choose_bodies(doc, tool, options):
    """For Revolve, Sweep and Loft: options["operation"] as the dialog proposes it, and
    their Bodies to Cut row as the dialog fills it ("auto": every body in the way) when the
    step names none. Returns the operation."""
    operation = choose(doc, tool)[0]
    options["operation"] = operation
    if operation in ("join", "cut") and options.get("bodies") is None:
        options["bodies"] = "auto"
    return operation


def choose_one_body(found, home, options):
    """For the one-step tools (Box, Cylinder, Sphere, Torus, Coil, Pipe): `found` is
    choose()'s answer; options["operation"] is set to it and options["into"] to the body
    the step acts on when that is not `home` (extrude_bodies_core.one_body). Returns the
    operation."""
    from fission180 import extrude_bodies_core as core

    operation, into, joinable = found
    options["operation"] = operation
    body = core.one_body(operation, home, into, joinable)
    if body is not None and body is not home:
        options["into"] = body.Name
    else:
        options.pop("into", None)
    return operation
