# Recipe: one-part cover with screw posts

Tags: cover, hood, cap, housing, enclosure, case, circuit board, electronics, pcb, posts, standoffs, screw posts, blind hole, plastic, injection mould, draft, taper, shell, extrude, hole

A cover for a circuit board, open underneath, 130 x 85 mm at the bottom and 30 mm high, 2.5 mm
thick, its sides leaning in by 1.5 degrees so that it leaves a mould, with four posts hanging
down from the top for self-tapping screws. It is one part: no lid, so no `lip` and no `boss`
(both join two halves). A post is a circle extruded up to the inside of the top.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Board cover"}},
  {"tool": "run_steps", "args": {"name": "Cover with posts", "steps": [
    {"tool": "create_sketch", "args": {"plane": "XY", "name": "Cover outline", "geometry": [
      {"rect": [0, 0, 130, 85], "name": "cover"}]}},
    {"tool": "extrude", "args": {"profile": "Cover outline", "distance": 30,
      "taper": -1.5, "name": "Cover"}},
    {"tool": "shell", "args": {"faces": {"normal": [0, 0, -1], "count": 1}, "thickness": 2.5,
      "name": "Walls"}},
    {"tool": "create_sketch", "args": {"plane": "XY", "offset": 8, "name": "Post outlines",
      "geometry": [
        {"circle": [12, 12, 3.5], "name": "a"}, {"circle": [118, 12, 3.5], "name": "b"},
        {"circle": [118, 73, 3.5], "name": "c"}, {"circle": [12, 73, 3.5], "name": "d"}]}},
    {"tool": "extrude", "args": {"profile": "Post outlines", "operation": "join",
      "to": {"face": {"normal": [0, 0, -1], "at": {"axis": "z", "value": 27.5}, "count": 1}},
      "name": "Posts"}},
    {"tool": "hole", "args": {"sketch": "Post outlines", "diameter": 3, "depth": 12,
      "name": "Screw holes"}}]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}},
  {"tool": "query_geometry", "args": {"select": {"type": "cylinder", "radius": 1.5}},
   "expect": {"json": {"count": 4}}},
  {"tool": "render", "args": {"view": "bottom", "width": 320, "height": 240},
   "expect": {"image": [320, 240]}}
]
```

The posts start 8 mm above the board's edge (`offset` 8) and end at the inside of the top
(z = 30 - 2.5 = 27.5). The holes start at the posts' lower ends, where the sketch is, and are
12 mm deep: 7.5 mm of post and the top stay closed above them.

## Variations

- Screws from the outside instead: `"through_all": true`, and a countersink on the top.
- A box with a separate lid: [the plastic enclosure](fission180://docs/recipes/plastic-enclosure.md).
- Is the lean enough for the mould? `draft_analysis`.
