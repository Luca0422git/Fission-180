# Report: create (branch form/create, helper D of the Form workspace)

## Next

- [x] 1. The shapes: `form_create.py`, `form_pipe.py`
- [x] 2. Symmetry: `form_symmetry.py`
- [x] 3. Utilities: `form_utilities.py`, `form_convert.py`
- [x] 4. Their entries (`form_entries.py`) and placing with the mouse (`form_create_ui.py`)
- [x] 5. The AI connector: `create_form`, `edit_form`, `get_form`; the recipe; the four things made through it
- [ ] 6. When A's `form_subdiv.extended` is there: use it for T points in `form_script.Places`, `form_script.facts`,
  `form_utilities.uniform` and `form_create.on_surface` (they now take a T point as a corner of the large face)
- [ ] 7. Small ones: Loft's Centre Line and Deviation, a pipe section's angle, 2-Point boxes, size boxes on the canvas

## Built

| What | How to try it | The check that proves it |
|---|---|---|
| Box, Plane, Cylinder, Sphere, Torus, Quadball, Pipe, Face, Extrude, Revolve, Sweep, Loft | FORM > CREATE: a plane, a click for the middle, one for the size. A typed size is the smooth body's | `unit/test_form_create.py`, scenario `form_create` |
| Mirror and Circular symmetry, Internal and Duplicate, Clear, Isolate. Any tool then acts on every side; each body of a visit has its own | A box with Symmetry Mirror, pull one side | `unit/test_form_symmetry.py`: ten tools in a row on four kinds of symmetry, every point where its partner's mirror image is, to 1e-9 |
| Repair Body, Make Uniform | FORM > UTILITIES | `unit/test_form_utilities.py` |
| Convert: faces, a body or a mesh into a form | FORM > UTILITIES > Convert | `headless/form_convert_check.py`: box, cylinder, cone, ball, ring, holes, rounds, two tubes; within the tolerance measured on the body, volumes by hand |
| `create_form`, `edit_form`, `get_form` | Ask an AI app for a computer mouse | `unit/test_form_script.py`, `headless/form_ai_check.py` (34 checks) |
| The mouse, a knob with six grips, a bottle with a handle, a chair shell, each in one call; a fillet follows a later edit | `docs/ai/recipes/form-shapes.md` | `docs_runner` runs its 16 calls |

A finished form goes into the design's empty first body, so it is Body1 as in Fusion (was Body2).

## Changed in files of others (small, please keep when merging)

- `form.py` `spare_body`, `form_draft.next_name`: the empty first body is used.
- `gui/form_steps.py`, scenarios `form_first`, `form_edit`: Box now asks for its plane and stands on it; the tests click
  the Top plane and take Direction Symmetric.

## For the others

- B: `form_edit_ui` should hand its result through `form_symmetry.settled(start, cage)`: a body dragged past another one
  else loses track of which symmetry is its own. `form_tools.part` keeps the symmetries of all bodies (worked
  round in `form_symmetry._its_own`).
- A: FreeCAD's `Volume` of a form's solid can be off though the solid is right: a box of 110 x 62 x 36 with a crease
  ring across it says 206,032 mm3, its triangles and its surface 206,670 to 206,710 (0.3 %). Without the ring both agree.
- Fill Hole's Reduced Star cannot be alike six ways round: with Circular symmetry it is refused, Fill Star works.

## Not done, not confirmed

- help.autodesk.com is refused by this session's network settings: Fusion's rows come from summaries of a web search. What
  no source said is marked Guess in `parity/form-create.md`: above all that a typed size is the smooth body's, and the
  default numbers of faces.
- Convert's "T-Splines to BRep" is Finish Form, not an entry of its own. Enable Better Performance is B's.
- A pipe is square-ish: four faces round, 2.9 % wider at its corners than across its sides.
- Not tried: the placing in a component that is moved, and in VR.

## Tests run

- All `unit/test_form_*` without FreeCAD, the other helpers' too: `Ran 211 tests in 25.929s OK`
- All `unit/test_form_*_freecad`: `Ran 10 tests in 61.085s OK`
- Scenarios `form_create`, `form_first`, `form_edit`, `form_modify`, `form_outside`, `form_bodies`: `all passed`, each once
- `docs_runner`, only `recipes/form-shapes.md` and the three tools' examples: `0 failed`
- `form_speed`, `form_looks`, `form_arrow` and the whole suite were not run here.

Red before this work too (the base commit): `test_ai_wire` (`mesh_modify` 4521 > 4300), `test_ai_everyday` (the plant
pot), 9 cases of `test_ai_approach_requests`, `test_ai_docs_library` (`check_print` has an example without a recorded
answer). Red until the generators are run: `test_ai_docs_contract`, `test_parity` (the checklist). For B: `test_parity`
misses FORM > UTILITIES > Display Mode on the work list.

## After the merge

`tools/fission180/make_ai_docs.py`, `tools/fission180/parity.py`.

## Change list

- Form: boxes, planes, cylinders, balls, rings and pipes of clay, placed with two clicks, and shapes from sketch curves.
- Form: mirror and circular symmetry; what is done on one side happens on the others.
- Form: Convert turns a solid, single faces or a mesh into a form, and says how close it is.
- Form: Repair Body finds and fixes what keeps a form from becoming a solid; Make Uniform evens its faces out.
- AI: "make me a computer mouse" works: an AI app shapes free forms and changes them later.
