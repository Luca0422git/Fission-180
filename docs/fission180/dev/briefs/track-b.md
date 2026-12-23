# Track B: the sculpt workspace, checked against what Luca asked for (2026-12-23)

Luca's words: "Sculpt workspace: box/plane/cylinder/sphere forms, edit form, insert edge, crease, bridge, symmetry,
convert to a valid B-rep solid", and for every feature MCP tools, docs, undo, save and reopen, headless tests.
The workspace is there since 0.1.0-beta.5.1 (not released; the plan was `form.md`, the reports are
`../hunt-reports/{solid,window,modify,create}.md`). This track proves it or fixes it.

## What a person does and gets

SOLID > CREATE > Create Form; a shape of clay with few faces; pull, crease, bridge, mirror; Finish Form. An ordinary
solid is in the timeline: it can be filleted, hollowed, cut, exported and printed. A double click opens the form
again, and the steps after it follow. An AI app does the same with `create_form`, `edit_form` and `get_form`.

## How it is proven

1. The table below: one headless test for each cell, by name. A window scenario alone does not count.
2. `Fission180Tests/headless/form_solid_search.py`: seeded random but sensible edits; every closed cage has to give a
   solid that is sound (BRepCheck and FreeCAD's check with the boolean test), closed, one, the right way out, of the
   limit surface's volume (measured from its small faces), and nowhere off that surface. A form that crosses itself
   (found by FreeCAD's Mesh module, not by our code) is said in words and never becomes a solid.
3. `Fission180Tests/headless/form_after_check.py`: ten finished forms and what comes next: shell, fillet, combine,
   split, a hole in a flattened face, STEP and 3MF out and in, a section, mass, and the form edited again under them.
4. Numbers for speed with 100, 500 and 2,000 faces, taken twice.

## What Luca named, one by one

Every cell is a headless test in real FreeCAD. **Visit** = `unit/test_form_visit_freecad.py`
(`headless/form_visit_check.py`): for each row it runs the tool as its dialog does, takes every tool back and does
it again, saves, closes and opens the design in the middle of the form, finishes it, measures the result against a formula,
undoes and redoes Finish Form, saves and opens it finished, works it out anew, opens it by Edit Feature, cancels, and
makes the same cage with the AI connector's `create_form`.

| Named | From its dialog | AI connector | Documented | Undo | Save, reopen | Its measure against |
|---|---|---|---|---|---|---|
| Box | Visit | Visit, `form_calls` | `sculpting.md`, `parity/form-create.md` | Visit | Visit | the size typed, 60 x 40 x 20 |
| Plane | Visit | Visit | the same | Visit | Visit | the size typed; a surface body |
| Cylinder | Visit | Visit | the same | Visit | Visit | pi x 40 x 30; open, a surface body |
| Sphere | Visit | Visit | the same | Visit | Visit | 4/3 pi 20^3 within 1 % (clay is not a perfect ball) |
| Edit Form: move, turn, scale, pull out | Visit, `test_form_edit` | Visit, `form_calls` | `sculpting.md`, `parity/form-window.md` | Visit | Visit | how far the box reaches |
| Insert Edge | Visit, `test_form_modify` | Visit | `parity/form-modify.md` | Visit | Visit | Exact: the volume stays the same to 1e-6 |
| Crease | Visit, `test_form_modify` | Visit | the same | Visit | Visit | every edge creased: 48,000 mm3 to 1e-9 |
| Bridge | Visit, `test_form_modify` | Visit | the same | Visit | Visit | two boxes one body, 160 mm long |
| Symmetry | Visit, `test_form_symmetry` | Visit | `sculpting.md`, `parity/form-create.md` | Visit | Visit | mirrored, it lies on itself |
| Finish Form: a valid solid | Visit, `form_solid_check`, `form_step_check` | Visit, `form_ai_check` | `parity/form-solid.md` | Visit | Visit | see below |

The other tools of the workspace: `test_form_modify` (and its hammer: 40 random cases for each of 24 tools),
`test_form_create`, `test_form_entries`, `test_form_utilities`, `form_modify_check`, `form_convert_check`; that no AI tool
goes without a headless call: `test_every_tool_called`. The clicks themselves (arrows, box selection, the dialogs' rows) are
window checks, all paced by the program's state: `gui/scenarios/form_*.py`.

**Holes found, and closed by this track**

- `create_form`, `edit_form`, `get_form` had no call in the headless run: `form_calls` (done on `track/base`, merged).
- Undo, save and reopen in the middle of a form, Cancel and Edit Feature were only proven by window scenarios: Visit.
- Shell, fillet, hole, Combine, Split, Section, STEP, 3MF, mass and edits under later steps were proven on two or three
  forms, partly in the window only: `unit/test_form_after_freecad.py` on ten.
- Nothing had looked for broken solids at random: `unit/test_form_search_freecad.py`.
- FreeCAD's volume was the measure of a form, and is wrong there: `unit/test_exact_volume_freecad.py`.
- Nobody had measured the speed of Finish Form and of pulling: `unit/test_form_speed_freecad.py`.
- `sculpting.md` was never followed step by step: the visit check makes its mouse and measures it.
- Halving a form along its middle, Press Pull and Delete Face on a flat end between smooth sides never came back:
  `form_after_check` (halves, pushed, post), `presspull_complex_check`, `delete_heal_check`.
- Shell gave up, after a minute, on every rough form of the search: `unit/test_form_inner.py`,
  `unit/test_form_shell_freecad.py`.

## Hollow forms (`form_inner.py`, `form_shell.py`)

Shell asks OpenCASCADE first, as for any part. Where it gives up on a finished form, the wall is made from the form's cage:
a second cage of the same make, whose points on the surface lie at the wall's depth under the first one's. Under a
crease the place is where both sides' walls meet, and the points beside it make room. The distance is measured all
over, and the inside made finer until it is within a hundredth of the wall (0.01 mm at least; two hundredths where that
would take more than 10,000 faces). A flat face taken away becomes a flat ring. No cut, so nothing can go missing.
Refused, with the thickest wall that goes: a form that bends more tightly than the wall is thick. Left to OpenCASCADE:
a curved face taken away, two openings side by side, round corners where they differ from sharp ones, and a form that
has had a hole or a rounding since. The window: `gui/scenarios/form_body_ball.py`.

**Holes left**: Display Mode and Enable Better Performance have no AI tool (they change how the clay is drawn, not what it is).

Left out: hands in the headset (forms are made on a computer), another name for the workspace, a rounded outside
corner of a sheet, anything `form.md` left out.
