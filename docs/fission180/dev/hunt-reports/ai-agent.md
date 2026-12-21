# Hunt report: ai-agent (branch hunt/ai-agent)

I was an outside AI agent and built parts only through `fission180-cli mcp --headless` (a real MCP
session over stdin / stdout). Built end to end, then changed by parameters and by editing the first
sketch: an electronics enclosure (shell, posts, vents, holes, lid in its own component, a split
case), a two-shell housing round a body with the clearance as a parameter, a gear on a keyed shaft
with its key, an L bracket with patterned holes and fillets, two sheet metal trays (flanges,
cutouts, flat pattern, DXF, unfold / refold), a base and shaft with a revolute joint; also a swept
pipe, a coil and an inch design.

The check for all of it is `Fission180Tests/headless/ai_agent_check.py` (213 checks, volumes worked
out by hand; run by `unit/test_ai_agent_freecad.py`). On develop before this branch over 40 of its
checks failed. Commits: 7d504fda and the ones after it on this branch.

## Fixed

1. **A parameter's name given as a value was worked out once and never followed.** `extrude
   {"distance": "box_h"}` said "Done: Extrude 30 mm"; box_h = 40 changed nothing, without a word.
   Cause: `kit.lengths_from_text` turned the text into a number and dropped it. Now
   `fission180/ai/formulas.py` ties the new step's size to the formula in the same Undo step:
   extrude, shell, hole, fillet, chamfer, press_pull, move_copy, patterns, gears, primitives,
   coils, pipes, flanges, a sketch's offset, and rect / center_rect / circle / slot in a sketch.
   Angles and counts too (they were refused: "must be a number"). What cannot be tied (a
   cylinder's x) is said in the answer: "NOT following its parameter".
2. **edit_step told an untruth.** On a value that followed a parameter, `{"distance": 25}` answered
   "No change: already has these values" and left it at 10. A number now replaces the formula; a
   formula is taken too (it was "could not convert string to float").
3. **Pipe, Coil and Gear, also in their dialogs: a number typed over a formula was ignored** (the
   hidden section was recomputed with the old formula). `primitives.let_go`. I checked the
   update code the dialogs call, not the dialogs by hand.
4. **Outlines fell apart or tilted at the first dimension.** A polyline had only its corners joined:
   the L bracket's thickness 5 -> 8 tilted every side. Outlines of `segments`, paths and slots were
   not joined at all, and the extrude or pipe failed. Now they are joined (smoothly where they are
   smooth), level / upright sides stay so, a corner on the origin stays there, and a slot has
   dimensions (`.width .x .y .x2 .y2`).
5. **A pipe whose path broke looked fine**: the timeline said ok, the answer said nothing. The step
   is now shown as failed, for a person as well (`timeline_ops._helper_problems`).
6. **A Pipe was read and edited as a Sweep** by get_step / edit_step.
7. **Names were dropped**: of the first sketch of a new design, and of an extrude into an empty body.
   "Bodies now" used the old name. An empty body is now owed a name only once it holds a solid (it
   blocked the next call right after new_design and new_component); the refusal gives the id.
8. **Every call was slow once a gear was there**: all bodies were measured exactly, twice, to see
   whether they changed. A key beside a gear: 3.1 s before, 0.2 s now. The check counts the
   measurings, not seconds.
9. **set_parameter**: ignored `unit` on an existing parameter, refused "70 deg"; it now also says
   when nothing uses the parameter. "100 mm" leaves a parameter in inches in inches.
10. **Misleading or thin answers**: a joint that turned a part upside down said "now at [0, 0, 0]"; a
    sketch dimension did not say what is still free; a refusal listed 82 edges; unknown plastic /
    sheet metal rules did not list the rules; get_sketch listed a curve -2000; a lip's two outlines.
11. **Missing options**: extrude with a minus, split_body at a construction plane, renaming a
    parameter, get_help for one tool, "did you mean" for the one missing argument.
12. **plan_approach**: "an L bracket with filleted corners" was "one change: fillet" in an empty
    design; the word "lip" alone made a moulded part; "molded" was unknown; no keyway for a keyed
    gear; an assembly from nothing had no step to make its parts.

The three merged fix branches (Front plane, Offset, overwrite, waiting, Join, Combine, Move, Split
Body, redrawn profiles, Offset Face, Shell): used after the merge, one or two calls each, all right.
The question time-out was not tested (no app here that can show questions).

## Found, not fixed

- A Box, Cylinder, Sphere or Torus has no rows in Change Parameters / list_parameters. Adding them
  renumbers d1, d2... of designs that exist: a decision for the parent. edit_step works on them.
- Sheet metal with four flanges takes 3 to 4 s a change: 2.8 s of it is the corner reliefs' cuts
  (`sheetmetal_relief.cut_corners`).
- A taper that closes a square block exactly to a point is refused (the kernel); 44.9 degrees works.
- A hole from a sketch at a fixed offset (z = 5) stays there when the plate grows to 8, and leaves a
  closed hole inside. That is what was asked for, but check_design does not warn.
- Hole positions (`at`) and polyline / line points take no parameter: refused, not frozen.

## For the parent

- Make the AI docs again: first `FISSION180_DOCS_RECORD=1` with the docs runner (recorded answers of
  get_sketch and set_parameter changed), then `tools/fission180/make_ai_docs.py`. Until then four
  tests of `test_ai_docs_contract` and those two docs examples fail.
- Two old checks changed because they were out of date: test_ai_providers used extrude's distance as
  its "must be above 0" sample (chamfer's now), and design_tools renamed a body whose name the tool
  used to drop.

## Tests run

TESTS_PLACEHOLDER

## Change list

- AI: a size given as a parameter follows that parameter; before, it was silently frozen.
- AI: editing a size that followed a parameter works, with a number or a formula.
- Pipe, Coil and Gear: a number typed over a formula is taken.
- AI sketches hold together: outlines, slots and paths keep their shape when a dimension changes.
- A pipe whose path came apart is shown as failed in the timeline.
- AI: parts get the names it gives them, from the first sketch on.
- AI: much faster in designs with gears and other free-form parts.
- AI: extrude downwards with a minus, split at a construction plane, rename parameters.
- AI: clearer answers (what is still free in a sketch, when a joint turns a part over).
