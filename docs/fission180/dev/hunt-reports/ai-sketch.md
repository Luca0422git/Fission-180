# The bug hunt of 2026-12-21: ai-sketch (the sketch tools an AI uses over MCP)

Branch `hunt/ai-sketch`. How it was hunted: every sketch tool called with right, wrong, missing and
extra arguments, then about 20,000 random calls in long runs on real sketches (three programs side
by side, each result checked: did it crash, did FreeCAD's or Python's own text leak, did a refused
call change anything, does the sketch still solve after "Done").

The check that stays: `Fission180Tests/headless/ai_sketch_hunt_check.py` (207 checks, 2 seconds), run by
`Fission180Tests/unit/test_ai_sketch_hunt_freecad.py`. On `develop` as it was before, two of its eight
cases end FreeCAD, one hangs, and all but one of the others fail.

## Fixed

**Also for people, not only for an AI:**

1. **A formula on a size such as `base.width` was gone after saving and opening the design.** Make a
   parameter W, set `base.width` to W, save, open, change W: the width stays. FreeCAD writes the
   formula under the size's name, cannot read a name with a dot back, and drops it without a word
   (the sketch says it is up to date). `create_sketch` gives every rectangle and circle such names,
   so nearly every AI-made design with parameters lost them. Now such formulas are also kept in a
   hidden property of the sketch (`Fission180Formulas`) and bound again on opening
   (`parameters.py`: `keep_dotted_formulas`, `_bind_dotted`). Check: `formulas`.
   A design already saved by an older version has lost its formulas for good.
2. **A number typed for a named size that has a formula did nothing.** The tool answered
   "Done: base.width = 30 mm" when 70 was asked. The formula was looked for by the size's place, and
   FreeCAD holds it by its name (`parameters.set_expression`, `expressions_of`; the window's
   dimension box uses the same). Check: `formulas`.
3. **Trim or Break in the middle of a line with an angle dimension ended the program.** A crash inside
   FreeCAD's `split`. The angles are taken off first and put back on the piece that stays, with their
   name and formula (`sketch_split.py`, used by every split and trim). Check: `splits`.
4. A dimension with a dot in its name kept its formula through a trim only when it had no dot
   (`sketch_modify_tools.py` bound it by name).

**The AI's tools:**

5. Fix on the sketch's own axis ended FreeCAD (a crash). Refused now. Check: `constraints`.
6. A polygon of 5000 sides kept the solver busy for more than ten minutes. At most 360 now.
7. Tangent of a line and an arc that are already joined was refused ("the Coincident already makes it
   so"). It takes the join's place now, as in the SKETCH tab. Tangent of a spline works too.
8. A fixed point could not be unfixed; a point at an arc's middle and two mirrored curves, both
   promised by the tool's text, were refused. All three work.
9. A refused change moved loose curves a little (a slot by 0.5 mm after a refused Extend). Every curve
   is back exactly now (`_changed`).
10. A Tangent was answered "Done" on a sketch that then conflicted; a delete could leave a repeated
    constraint and a broken sketch.
11. The second unnamed circle or rectangle drawn after some constraints were deleted was refused
    ("Duplicate constraint not allowed").
12. A curve given twice was copied twice on top of itself; a corner given twice was rounded twice.
13. "0 constraint(s)" was said when a deleted curve took its constraints along. The real number now.
14. A font that is not installed was replaced without a word. The answer says so.
15. Things that did nothing without a word are refused: an argument the kind of tool does not use
    (`radius` for a 2-Point Circle, `angle` with a full circular pattern), a move by nothing, a circle
    patterned about its own centre.

**The earlier hunter's six findings:** (1) the `-2000` items, (3) the raw errors, (4) the "does not fit"
answers, (5) the numbering (now "Line 1 (curve 0)") and (6) the shapes taken silently are fixed. For
(2), dots in names used in formulas, see below.

## Found, not fixed

- **A name with a dot inside another formula** (`base.width / 2`) is refused, with what to do instead
  (drive both from a parameter); it is not made to work. Tried: FreeCAD computes it wrongly as soon as a
  constraint is deleted, and drops it on opening. The tool's text no longer promises it. Making it work
  **needs a full build** (FreeCAD's own reader of such names).
- **The two crashes are in FreeCAD's C++** (`SketchObject::split` with an Angle constraint; a Block on
  an axis). Our tools no longer reach them; FreeCAD's own menus or a script still can. **Needs a full
  build** to fix at the root.
- The constraint tools cannot name a projected curve (get_sketch lists them, the tools take -2 and up),
  so an AI cannot tie a sketch curve to projected geometry. A missing feature.
- Sizes of a thousand kilometres are taken. No limit was invented.
- About 1 random call in 2,000 (a trim, a slot) was "Done" while a further solve of a crowded sketch
  failed. Two cases, not cut down to a cause.
- Solving a sketch with a loose spline moves it a little every time (FreeCAD's solver).

## Not reproduced

- A delete that leaves a redundant constraint came up twice in the random runs, but not when the same
  calls were played again. The guard for it (`_drop_repeated`) is therefore not proven by a check.

## For the parent, after merging

- The tools' texts changed: run the headless docs with `FISSION180_DOCS_RECORD=1`, then
  `tools/fission180/make_ai_docs.py`. Until then `test_ai_docs_contract` (2 failures) and the docs
  examples `get_sketch#1` and `sketch_polygon#1` fail: both answers changed on purpose.
- `test_ai_docs_review` (`test_boilerplate_does_not_fill_the_results`) fails on `develop` too, without
  this branch.
- For `lessons.md`: FreeCAD holds the formula of a named dimension by its name, and drops it on opening
  when the name has a dot; `sketch.split` crashes on a curve with an Angle: use `sketch_split.split`.
- `parameters.py` and `sketch_modify_tools.py` are shared with the window's sketch tools: other hunters
  may have changed them too.

## Tests run

TESTS

## Change list

- A size driven by a parameter keeps following it after the design is saved and opened again, also in
  the sketches an AI made.
- Typing a number for a named size that had a formula now takes the formula's place.
- Trimming or breaking a line that has an angle dimension no longer closes Fission 180.
- AI: a line and an arc that are joined can be made tangent; two curves can be mirrored; a point can sit
  at an arc's middle; a fixed point can be freed.
- AI: a sketch call that makes no sense is refused with what to give instead, and nothing moves.
