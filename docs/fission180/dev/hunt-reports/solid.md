# Form, helper A: the surface and the solid (`form/solid`)

## Next

All five parts of the list are in. What could follow:

1. A rounded outside corner of a sheet (C asks for it): needs a mark in the cage for "this rim corner is not held".
2. Where many hand-made T points do not fit together, they count as corners of their faces (`form_knots.plain`).

## Built

- **The solid** (`form_patches.py`, `form_brep.py`): the surface in as few B-spline faces as rectangles of the cage
  allow, flat pieces as true planes. Beside a star point the knots halve towards it, so the face follows the surface
  exactly; a small sum then takes the last angle away by moving it, within a quarter of a face of the star point, by
  up to 0.02 mm on a 20 mm body. Written as one .brep text: neighbours
  share their edges from the start. Why this and not Peters or Loop-Schaefer: first comment of `form_patches.py`.
- **The step** (`form.py`): `make`, `together`, `cage_of`, `is_form`, as `form_draft` asks. Several bodies, one timeline
  entry. Faces, edges and corners are named after the cage, so later steps keep them.
- **Forms that cross themselves** (`form_check.py`): made, kept, and said in the timeline.
- **T points and exact insertion** (`form_knots.py`, `form_subdiv.insert`): new field `Cage.knots` ({edge: stretch}, saved,
  empty for ordinary cages). A line put in with Exact ends in T points and leaves the surface where it was to 1e-11
  mm, also beside star points. Where it cannot, it says so and Insert Edge falls back to C's own way.
- **Speed**: `form_subdiv` works with arrays now. 1,944 faces: 9 ms a picture while dragging (one core), 0.08 s to
  start, 0.12 s for the solid. 1,014 faces: solid in 0.07 s.

How to try it: Create Form, Box, double-click an edge, Insert Edge with Exact, Finish Form.

## Measured (real FreeCAD, `headless/form_solid_measure.py`)

Angle: the largest across a smooth edge, looked for down to 1/16,000 of its length. Volume: FreeCAD's number against
the surface; FreeCAD's own sum is the larger part of it (the patches alone: below 1e-6, `test_form_patches`).

| cage | its faces | solid's faces | largest gap mm | largest angle | volume off | time |
|---|---|---|---|---|---|---|
| box 2 x 2 x 2 | 24 | 6 | 4.8e-15 | 0.0052 | 4.2e-07 | 24 ms |
| box 1 x 1 x 1 | 6 | 6 | 2.7e-15 | 0.0052 | 2.4e-06 | 18 ms |
| box 10 x 10 x 10 | 600 | 40 | 6.4e-15 | 0.0052 | 5.1e-07 | 199 ms |
| one face pulled out | 100 | 36 | 1.1e-14 | 0.0211 | 1.1e-06 | 157 ms |
| creased ring | 96 | 34 | 5.9e-15 | 0.0052 | 4.9e-06 | 74 ms |
| creased top | 96 | 18 | 9.1e-15 | 0.0052 | 3.7e-07 | 111 ms |
| mouse | 88 | 12 | 5.9e-14 | 0.0045 | 7.2e-06 | 33 ms |
| sheet | 16 | 1 | 5.0e-15 | 0.0000 | open | 4 ms |
| ring | 48 | 4 | 1.5e-14 | 0.0000 | 9.3e-06 | 11 ms |
| crease that ends | 96 | 12 | 6.5e-15 | 0.0066 | 2.7e-06 | 46 ms |
| creases as a T | 96 | 16 | 7.2e-15 | 0.0066 | 1.9e-06 | 55 ms |
| point held | 96 | 11 | 7.1e-15 | 151.7654 | 3.0e-06 | 50 ms |
| box out of line | 54 | 6 | 5.9e-15 | 0.0058 | 2.6e-06 | 26 ms |
| pulled out of line | 100 | 20 | 7.1e-15 | 0.0224 | 3.1e-06 | 64 ms |
| star of 8 out of line | 32 | 24 | 3.6e-15 | 0.0080 | 4.9e-06 | 163 ms |
| line part way | 98 | 6 | 6.4e-15 | 0.0066 | 3.4e-06 | 37 ms |
| line at 0.3 | 98 | 6 | 6.4e-15 | 0.0066 | 3.4e-06 | 39 ms |
| simple line | 97 | 6 | 6.2e-15 | 0.0028 | 3.0e-06 | 63 ms |
| line beside star points | 23 | 19 | 4.4e-15 | 0.0027 | 1.5e-07 | 73 ms |
| star of 3 | 12 | 9 | 3.6e-15 | 0.0046 | 7.6e-07 | 29 ms |
| star of 5 | 20 | 15 | 3.7e-15 | 0.0048 | 4.7e-07 | 45 ms |
| star of 6 | 24 | 18 | 3.7e-15 | 0.0061 | 1.5e-06 | 55 ms |
| star of 8 | 32 | 24 | 3.6e-15 | 0.0066 | 4.9e-06 | 153 ms |

The point held sharp is a spike: at its tip there is no angle to speak of. All are valid.

## Fixed

- The end of a crease was drawn up to 0.06 mm beside the surface (`form_subdiv.limit`).

- **FreeCAD's volume of a finished form** (C's mouse: 1.7 % too large). The kernel sums over a fixed number of places on
  each face, too few for a face over 14 bent faces of the cage in a row. No face is longer than 8 now
  (`form_patches.LONGEST`): 24 rough random forms at most 0.02 % off, mouse, bottle, ball, ring, knob 0.01 % or better.
- **Shell of a form cut open** (`shelling._free_form`): refused, or 9 to 20 s; now 1.5 to 5.5 s. The rounded join (the
  same solid going inward where there is no inside corner), then once more at 1e-5 mm, checked like every other way.
- **`form_modify_lines._keep_shape`**: only the numbers that are not zero are added up. The same places to 1e-12; the
  slowest of ten cases 0.96 s before, 0.68 s now (C had made it faster already).

## Changed in files of others (please keep when merging)

- `form_cage.py`: `Cage(..., knots=None)`, copied, saved and read.
- Passing `cage.knots` on: `form_modify_base`, `form_modify_edges`, `form_modify_join`, `form_create`, `form_edit`,
  `form_tools` (`join`, `part`), `form_utilities`; compared in `form_view`. **A new tool that builds a `Cage` must pass
  `cage.knots` on too**, else a line put in with Exact moves the surface at the next tool.
- `form_modify_lines._keep_shape` says no to cages with T points or knots; `form_modify_shape.match` finds a rim's points
  by number, as a rim with T points has more places on it.
- `test_form_modify.py`: Exact is held to 1e-9 mm (was 0.05), and one edge gives T points instead of a line all round.

## Not done, not confirmed

- One test shape (`form_shapes.mouse`, creased foot, cut through its middle) still cannot be hollowed by the kernel. A
  wall thicker than the form's tightest rounding fails, as it must.
- A second, inner form as Shell's way out was not built: it would need the line where offset walls meet at every
  crease, just where the kernel still fails; for smooth bodies the retry below does it.
- Fusion's own numbers (faces after Finish Form, largest angle) could not be compared: no Fusion here.

## Change list

- Finish Form gives a smooth, exact solid of few faces that can be rounded, cut, split, hollowed and exported.
- Lines of a form may end in the middle of a face.
- Insert Edge with Exact no longer moves the surface.
- A form that crosses itself is kept, and the timeline says so.
