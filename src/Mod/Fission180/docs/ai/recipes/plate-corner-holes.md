# Recipe: flat plate with a hole in every corner

Tags: plate, mounting plate, base plate, corner holes, screw holes, rounded corners, hole, fillet, run_steps, beginner

A flat plate 140 x 90 x 8 mm with a 6.6 mm screw hole (M6 clearance) in each corner, 12 mm in
from both edges, and rounded corners: one `run_steps` call, then one check. The corners of the
drawing are the plate's corners, so a hole's place is the margin, or the size less the margin.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Mounting plate"}},
  {"tool": "run_steps", "args": {"name": "Plate with corner holes", "steps": [
    {"tool": "create_sketch", "args": {"plane": "XY", "name": "Plate outline", "geometry": [
      {"rect": [0, 0, 140, 90], "name": "plate"}]}},
    {"tool": "extrude", "args": {"profile": "Plate outline", "distance": 8, "name": "Plate"}},
    {"tool": "create_sketch", "args": {"face": {"normal": [0, 0, 1], "count": 1},
      "name": "Hole centres", "geometry": [
        {"circle": [12, 12, 3.3], "name": "a"}, {"circle": [128, 12, 3.3], "name": "b"},
        {"circle": [128, 78, 3.3], "name": "c"}, {"circle": [12, 78, 3.3], "name": "d"}]}},
    {"tool": "hole", "args": {"sketch": "Hole centres", "diameter": 6.6, "through_all": true,
      "name": "Corner holes"}},
    {"tool": "fillet", "args": {"edges": {"type": "line", "parallel": [0, 0, 1], "count": 4},
      "radius": 6, "name": "Rounded corners"}}]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}},
  {"tool": "query_geometry", "args": {"select": {"type": "cylinder", "radius": 3.3}},
   "expect": {"json": {"count": 4}}}
]
```

`hole` drills at the middles of the circles; the hole's size is its own `diameter`, whatever the
circles' size. To change it later: `edit_step` of the hole with `{"diameter": 9}`.

## Variations

- Screw heads flush with the top: add `"counterbore": {"diameter": 11, "depth": 6.4}` to the hole.
- Sizes that follow each other: [the parametric plate](fission180://docs/recipes/parametric-plate.md).
- Many holes in a grid: one hole, then `rectangular_pattern`.
