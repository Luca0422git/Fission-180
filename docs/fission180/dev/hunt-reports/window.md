# Form, part B: the workspace (branch `form/window`)

## Next

1. (done) `form_ui.py`: Create Form, the FORM tab, Finish / Cancel Form, undo inside, the registry's dialog
2. (done) `form_view.py`, `form_look.py`, `form_mouse.py`, `form_pick.py`, all icons, the right-click ring
3. (done) `form_edit.py` / `form_edit_ui.py`: Edit Form; `form_outside.py`: curves, planes, axes, faces and bodies
4. (next) arrows for `Option(handle="arrow")`, browser folder, tooltips, Light and Neon, stress, components
5. the scenarios of the four bodies (mouse, bottle, chair, knob) once C's and D's entries are here

## For A, C and D: how tools plug in

`form_tools.py`'s first comment says it all. In short: `form_tools.TOOLS["Bridge"] = Tool("Bridge", needs,
options, run)` at the end of your own `form_*.py` (every `form_*.py` is imported by itself), the key is one of
`form_tools.ENTRIES`. **One visit has one `Cage` with all its form bodies as separate pieces**: a tool that makes
a body returns `form_tools.join(cage, new_cage)`.

A click scenario starts from `Fission180Tests/gui/form_steps.py` (where a point, edge or face is on the screen);
`gui/scenarios/form_first.py` shows how. Your tool's icon and ribbon entry are there already: it lights up as
soon as `TOOLS` has its key.

New since the first push:

- `Need("curves")` gives `form_tools.Outside`: `points`, `corners`, `closed` go straight into `form_create.Line`;
  `frame` (3 x 4: origin, X, Y, Z) for planes, axes, flat faces and a curve's sketch. `chain=True / False / "the
  option's name"` is Fusion's Chain Selection. The origin's planes and axes show by themselves while a box waits.
- Symmetry: a `Tool` with one selection box is run through `form_symmetry.apply` by the registry itself; say
  `symmetric=False` when `run` sees to it (all SYMMETRY tools), `symmetric=True` with several boxes when it
  may; `vectors` / `places` / `matrices` name the options that turn along.
- `most=2` on a need: the next box waits as soon as two are picked.
