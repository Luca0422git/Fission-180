# Hunt report: ai-agent (branch hunt/ai-agent), handed over unfinished

I acted as an outside AI agent and drove Fission 180 only through its AI tools, using the
in-process headless executor (`fission180.ai.headless.call`, the same path as
`fission180-cli mcp --headless`). I was stopped early by the parent session. Of the planned
parts, only the phone stand was started (sketch made, constraints and dimensions added). Nothing
was extruded yet, and the enclosure, gear, bracket, sheet-metal part and assembly were not built.

## Fixed (in the WIP commit; NOT yet covered by a test, no suite run)

1. **set_parameter ignored `unit` on an existing parameter.** To reproduce: `set_parameter
   {"name":"angle","value":70}` (makes it mm), then `{"name":"angle","value":70,"unit":"deg"}`.
   The answer said "Done", but list_parameters still showed `"unit": "mm"`. Fix
   (`fission180/ai/ops/core.py` op_parameter): a given unit that differs is applied first
   with `parameters.set_unit`.
2. **set_parameter refused "70 deg"** ("'70 deg' is an angle, not a length") for a parameter
   that was mm. Now, when no unit is given, the unit is taken from the typed value
   (`_unit_typed`: mm, cm, m, in, ft, deg, rad, °).
3. **set_parameter never said the unit**, so a 70 mm "angle" went unnoticed. The answer now
   says "angle is in degrees" / "is in mm" / "is a plain number". When a name looks like an
   angle (angle, tilt, taper, draft, slope, lean...) but the unit isn't an angle, it adds: give
   unit "deg".
4. **get_sketch listed a fake third item `{"curve": -2000}`** on every two-item constraint
   (FreeCAD's "no curve" marker leaked out: the check was `< -2000` and should be `<= -2000`).
   Fixed in `fission180/ai/actions/sketch_actions.py`.

Still to do for these fixes: a headless check (copy the style of
`Fission180Tests/headless/ai_hunt2_check.py`) for each one, run `--only unit` and `--only
headless`, then make_ai_docs.py / parity.py --check (the answer texts changed).

## Found, not fixed (plan_approach advice: `fission180/ai/approach_core.py`)

5. **plan_approach {"goal": ...}**: the error says "request is missing; goal is not a known
   argument" but doesn't suggest `request`. Idea: in `catalog/kit.py` close_name, when no
   name is close and exactly one required argument is missing, suggest that one.
6. **A phone stand "with a lip at the front" gets the plastic moulded-part route**
   (plastic_rule, shell, lip, boss, snap_fit, draft) and no new-part route. The single word
   "lip" (likewise "boss", "enclosure", "housing") counts as a moulding word (`_detect`). Idea:
   those weak words should count only together with another moulding word.
7. **"molded" / "molding" (US spelling) are not moulding words.**
8. **"an L bracket with filleted corners and 4 mounting holes on a pattern"** with nothing
   open gets "one change: fillet". new_part needs a verb (make/create/...). Idea: with no
   solids in the design, a request that describes a part is a new part.
9. **"a spur gear with 24 teeth and a keyed shaft hole"** gets "a single step: just call gear",
   with nothing about the keyway. Under new_part, "shaft" would also pick revolve before gear
   (`_route_new_part` checks revolve first).
10. **"a two part assembly: a hinge with a pin ... revolute joint"** with nothing open gets
    ground -> joint only, with no step to model the two parts first (`_route_assembly`).
11. **get_help {"tool": "create_sketch"}** is refused: get_help takes only `topic`. An agent
    expects per-tool help there.
12. **sketch_constraint / sketch_dimension answers don't say how many degrees of freedom are
    left**, and get_sketch says `degrees_of_freedom: 1` without saying which curve or point is
    still free. An agent can't tell what to dimension next.

## Tests run

None yet: the fixes above were checked by hand through the headless tools only (the outputs
are quoted in items 1-4).

## CHANGELOG lines (once tested)

- The AI's Set Parameter keeps the unit you ask for: an "angle" given in degrees is in degrees,
  "70 deg" is taken as typed, and the answer says the unit.
- The AI's sketch description no longer lists a phantom extra item in each constraint.
