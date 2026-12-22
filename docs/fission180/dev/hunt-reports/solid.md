# Form, helper A: the surface and the solid (`form/solid`)

## Next

- [x] `form_brep.shape(cage)`: box, sheet, creases, rims, star points of any count (first version).
- [ ] star points smooth across every edge below 0.1 degrees (now 0.03 at 3 edges, 0.05 at 5, 0.44 at 8).
- [ ] tests (`test_form_patches.py`, `test_form_solid_freecad.py`), what a fillet / shell / split / STEP say.
- [ ] `form.py` the step; then T points; then exact insertion; then speed.

## Built

- `form_patches.py` (numpy only): the surface as few large B-spline patches; `form_brep.py`: them as a
  real solid or shell. `Fission180Tests/headless/form_solid_measure.py` prints the numbers.
