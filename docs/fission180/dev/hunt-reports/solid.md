# Form, helper A: the surface and the solid (`form/solid`)

## Next

- [x] `form_brep.shape(cage)`: box, sheet, creases, rims, star points of any count.
- [x] star points smooth across every edge (0.022 degrees at worst).
- [x] `form.py`: the timeline step, as `form_window`'s `form_draft` asks for it (`make`, `together`,
  `cage_of`, `is_form`); `form_check.py`: a form that crosses itself.
- [ ] T points (`form_subdiv.extended`), then exact insertion (`form_subdiv.insert`), then the speed of
  `Refined`. Then: fix `form_subdiv.limit` at the end of a crease (a dart's place is a little off there).

## Built

- `form_patches.py` (numpy only): the surface as few large B-spline patches; `form_brep.py`: them as a
  real solid or shell. `Fission180Tests/headless/form_solid_measure.py` prints the numbers.
