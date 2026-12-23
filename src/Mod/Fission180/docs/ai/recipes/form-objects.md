# Recipe: a free-form object from one sentence (a knife handle for a tang, a hollow mouse in two halves, a bicycle saddle)

Tags: form, t-spline, ergonomic, organic, handle, grip, knife, tang, mouse, hollow, halves, saddle, seat, split

Three requests as people write them, each with one `create_form` call and few ordinary steps after it. The tools
and how to pick are in [form-shapes](form-shapes.md). Every call was run by Fission 180's tests.

The way that worked each time:

1. Say the sizes that were not given, and take a default, or ask once (what goes in, how deep).
2. The nearest shape in the size asked for, 4 to 6 faces along the length and 2 across, its `symmetry` in the same edit.
3. Shape it in **rows across the length**: a `box` pick that holds one row or one side, then `by` or `scale`.
   Rows stay smooth; single points make dents.
4. A flat end or a flat base: `crease` with `{"around": {"facing": ...}}`, the outline of the faces that look that way.
5. What must fit (a tang, a battery, a screw) is cut with ordinary steps: they are exact.
6. `render` from the iso and the front view before saying it is done, then `check_design`.

## 1. "Make me an ergonomic knife handle 110 mm long that fits this blade tang"

Asked or assumed: the tang is 15.8 x 2.8 mm and goes in 60 mm; the room for it has 0.2 mm of play. The handle is 22
thick and 28 high, thinner where the forefinger lies, with a belly for the palm. Its front is flat for the blade.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Knife handle"}},
  {"tool": "create_form", "args": {"name": "Knife handle", "edits": [
    {"do": "box", "length": 110, "width": 22, "height": 28, "length_faces": 5, "width_faces": 2, "height_faces": 2, "symmetry": "mirror", "length_symmetry": false, "width_symmetry": true},
    {"do": "move", "pick": {"points": {"box": [8, -20, 20, 45, 20, 30]}}, "by": [0, 0, -4]},
    {"do": "move", "pick": {"points": {"box": [8, -20, -2, 45, 20, 8]}}, "by": [0, 0, 6]},
    {"do": "move", "pick": {"points": {"box": [-45, -20, -2, -8, 20, 8]}}, "by": [0, 0, -5]},
    {"do": "crease", "pick": {"edges": {"around": {"facing": [1, 0, 0], "within": 50}}}}]},
   "expect": {"contains": ["110 x 22 x 32.7 mm"]}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "offset": 6, "x": -6, "y": -1.5, "length": 70, "width": 3, "height": 16, "operation": "cut"}, "expect": {"contains": ["Knife handle"]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

The room is 3 x 16 mm and 61 deep from the front end (x = 55), from 6 to 22 mm above the base plane; move it with
`edit_step` when the tang lies elsewhere in the blade.

## 2. "A rounded computer mouse 115 x 62 x 38, hollow, 2 mm walls, in two halves"

`reach` puts the highest point at exactly 38 again after the front was lowered. `shell` with `body: true` hollows it closed;
`shell_type: rounded` is the one that works on a form's round faces. The halves part at 13 mm.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Mouse halves"}},
  {"tool": "create_form", "args": {"name": "Mouse", "edits": [
    {"do": "box", "length": 115, "width": 62, "height": 38, "length_faces": 4, "width_faces": 2, "height_faces": 2, "symmetry": "mirror", "length_symmetry": false, "width_symmetry": true},
    {"do": "move", "pick": {"points": {"box": [20, -40, 25, 60, 40, 40]}}, "by": [0, 0, -13]},
    {"do": "reach", "through": [[[-28.75, 0, 38], [-24, 0, 38]]]},
    {"do": "crease", "pick": {"edges": {"around": {"facing": [0, 0, -1], "within": 50}}}}]},
   "expect": {"contains": ["115 x 62 x 38 mm"]}},
  {"tool": "shell", "args": {"thickness": 2, "body": true, "shell_type": "rounded"}, "expect": {"contains": ["115 x 62 x 38 mm"]}},
  {"tool": "construct_plane", "args": {"preset": "OffsetPlane", "refs": [{"plane": "XY"}], "distance": 13}},
  {"tool": "split_body", "args": {"body": "Body", "tool": {"construct": "Plane"}, "name": "Upper half"}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## 3. "A bicycle saddle"

Assumed: 270 long, 140 wide at the back, 5 mm thick. A flat sheet, each row across made narrower towards the nose; then the
whole rim is drawn down, and the sheet gets its thickness.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Saddle"}},
  {"tool": "create_form", "args": {"name": "Saddle", "edits": [
    {"do": "plane", "length": 270, "width": 150, "length_faces": 6, "width_faces": 4, "symmetry": "mirror", "length_symmetry": false, "width_symmetry": true},
    {"do": "move", "pick": {"points": {"box": [-93, -200, -200, -87, 200, 200]}}, "scale": [1, 0.95, 1], "by": [0, 0, 2]},
    {"do": "move", "pick": {"points": {"box": [-48, -200, -200, -42, 200, 200]}}, "scale": [1, 0.7, 1]},
    {"do": "move", "pick": {"points": {"box": [-3, -200, -200, 3, 200, 200]}}, "scale": [1, 0.42, 1], "by": [0, 0, -4]},
    {"do": "move", "pick": {"points": {"box": [42, -200, -200, 48, 200, 200]}}, "scale": [1, 0.28, 1], "by": [0, 0, -3]},
    {"do": "move", "pick": {"points": {"box": [87, -200, -200, 93, 200, 200]}}, "scale": [1, 0.25, 1]},
    {"do": "move", "pick": {"points": {"box": [132, -200, -200, 138, 200, 200]}}, "scale": [1, 0.18, 1], "by": [0, 0, -12]},
    {"do": "move", "pick": {"edges": {"rim": [0, 30, 0]}}, "by": [0, 0, -28]},
    {"do": "thicken", "thickness": -5, "kind": "soft"}]},
   "expect": {"contains": ["Saddle", "24 faces"]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```
