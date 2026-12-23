# Report: create (branch form/create, helper D of the Form workspace)

## Next

- [x] 1. The shapes: `form_create.py`, `form_pipe.py`
- [x] 2. Symmetry: `form_symmetry.py`
- [x] 3. Utilities: `form_utilities.py`, `form_convert.py`
- [x] 4. Their entries (`form_entries.py`) and placing with the mouse (`form_create_ui.py`)
- [x] 5. The AI connector: `create_form`, `edit_form`, `get_form`; the recipe; the four things made through it
- [x] 6. T points: picks, `reach`, facts, crossings and Make Uniform use A's surface with T points
- [x] 8. Three requests in a person's words, each from one sentence to a checked solid; `plan_approach` sends such
  requests to the form tools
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

**From one sentence** (`docs/ai/recipes/form-objects.md`, run by `docs_runner`). `new_design` and `check_design` not counted:

| Request | Calls | Tried |
|---|---|---|
| "an ergonomic knife handle 110 mm long that fits this blade tang" | 2: form, the room for the tang (size assumed: 15.8 x 2.8, 60 deep) | right the first time |
| "a rounded computer mouse 115 x 62 x 38, hollow, 2 mm walls, in two halves" | 4: form, shell, plane, split | Shell's sharp type fails on a form, its answer names `rounded`, which works |
| "a bicycle saddle" | 1 | right the first time |

The same model wrote the tools, so it knew them: a blind try by another one is still to do. `plan_approach` sends these to
`create_form`, and an L bracket, a mouse pad or a stand for an ergonomic mouse to sketches (`test_ai_approach_core`).

A finished form goes into the design's empty first body, so it is Body1 as in Fusion (was Body2).

## Changed in files of others (small, please keep when merging)

- `form.py` `spare_body`, `form_draft.next_name`: the empty first body is used.
- `gui/form_steps.py`, scenarios `form_first`, `form_edit`: Box now asks for its plane and stands on it; the tests click
  the Top plane and take Direction Symmetric.

## For the others

- A and C: with A's T points and C's tools together, `test_form_modify` (`InsertEdge.test_exact_runs_all_the_way`,
  `test_exact_stays_nearer`) and `test_form_modify_hammer` (`insert_edge`, Exact) fail: `form_knots.insert` gives back
  only `{"edges": ...}`, C's tools expect `points` too, and the picked edges differ. Neither branch has both yet. I left it.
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

On this branch with `develop` 7c95e7df2f and A, B and C merged:

- `test_form_script`, `_create`, `_entries`, `_utilities`, `_symmetry`: 84 tests, OK; the other helpers' pass but for the two above
- `form_ai_check`: 35 checks, `form_convert_check`: 24, none BAD
- `docs_runner` on both recipes (`0 failed, 29 calls`) and the three tools' examples (`0 failed`)
- `test_ai_wire` (limits unchanged), `test_ai_approach_core`, `_requests`, `test_ai_everyday`, `test_ai_catalog`,
  `test_ai_docs_library`: `Ran 163 tests ... OK`
- Scenario `form_create`: `all passed`. Before this merge also `form_first`, `form_edit`, `form_modify`, `form_outside`,
  `form_bodies`. Not run: `form_speed`, `form_looks`, `form_arrow`, `form_body_mouse`, the whole suite.

Red until the generators are run: `test_ai_docs_contract`, and `test_parity`'s checklist.

## After the merge

`tools/fission180/make_ai_docs.py`, `tools/fission180/parity.py`.

## Change list

- Form: boxes, planes, cylinders, balls, rings and pipes of clay, placed with two clicks, and shapes from sketch curves.
- Form: mirror and circular symmetry; what is done on one side happens on the others.
- Form: Convert turns a solid, single faces or a mesh into a form, and says how close it is.
- Form: Repair Body finds and fixes what keeps a form from becoming a solid; Make Uniform evens its faces out.
- AI: "make me a computer mouse" works: an AI app shapes free forms and changes them later.
