# Recipe: free shapes with a form (a mouse, a knob, a bottle with a handle, a chair shell)

Tags: form, t-spline, sculpt, organic, freeform, ergonomic, mouse, knob, bottle, handle, chair, seat, smooth, clay

A form is a smooth body pulled into shape by a cage of few faces, like clay (Fusion's Create Form).
`create_form` makes one from a list of edits, `edit_form` goes on with it, `get_form` says where things
are. Take it for shapes nobody could dimension; a flat, round or straight part is quicker and exact with
sketches. Every call here was run by Fission 180's tests; `expect` is what the answer must contain.

How to work:

- Begin with the nearest shape and **few faces** (2 to 6 along each side). More only where the shape needs them.
- Sizes typed are the smooth body's. After `move` the surface goes only part of the way the cage goes; for
  an exact size use `reach`: the surface then passes through the place given.
- Pick by place on the smooth surface. The answer of each edit says what is picked after it and where;
  `"pick": "last"` goes on with that. `get_form` with `list` and `where` finds the rest.
- Edits number things anew: never keep a number from an earlier answer.
- Give the shape its symmetry in the first edit: every later edit then acts on all sides.
- All edits of one call are one undo step, all or none: an answer names the edit that could not be done.
- A closed form is a solid. An open one is a surface body: close it with `fill_hole` or give it a thickness
  with `thicken`.

## 1. A computer mouse

A box alike on both sides, its front lowered, its waist drawn in, the back raised to exactly 40 mm, the
outline of its bottom sharp so that it stands flat. Then ordinary steps go on with it: the bottom edge
rounded, and the back made 2 mm higher afterwards: the fillet follows.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Mouse"}},
  {"tool": "create_form", "args": {"name": "Mouse", "edits": [
    {"do": "box", "length": 110, "width": 62, "height": 38, "length_faces": 4, "width_faces": 2, "height_faces": 2, "symmetry": "mirror", "length_symmetry": false, "width_symmetry": true},
    {"do": "move", "pick": {"points": {"box": [20, -40, 25, 60, 40, 40]}}, "by": [0, 0, -14]},
    {"do": "move", "pick": {"points": [[0, 31, 19]]}, "by": [0, -5, 0]},
    {"do": "reach", "through": [[[-27, 0, 38], [-22, 0, 40]]]},
    {"do": "crease", "pick": {"edges": {"around": {"facing": [0, 0, -1], "within": 50}}}}]},
   "expect": {"contains": ["110 x 62 x 40 mm"]}},
  {"tool": "fillet", "args": {"edges": {"on_faces": {"normal": [0, 0, -1], "count": 1}}, "radius": 1}},
  {"tool": "edit_form", "args": {"edits": [{"do": "reach", "through": [[[-22, 0, 40], [-22, 0, 42]]]}]},
   "expect": {"contains": ["110 x 62 x 42 mm"]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## 2. A knob with six grips

`symmetry: circular` makes six alike parts: one face pressed in is six. `fill_star` closes an end with one
face, which a circular symmetry allows. The hole for the shaft is an ordinary one, from below.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Knob"}},
  {"tool": "create_form", "args": {"name": "Knob", "edits": [
    {"do": "cylinder", "diameter": 40, "height": 18, "diameter_faces": 18, "height_faces": 3, "symmetry": "circular", "symmetric_faces": 6},
    {"do": "move", "pick": {"faces": {"box": [14, 0, 5, 25, 7, 13]}}, "out": -3},
    {"do": "fill_hole", "pick": {"edges": {"rim": [20, 0, 18]}}, "mode": "fill_star"},
    {"do": "fill_hole", "pick": {"edges": {"rim": [20, 0, 0]}}, "mode": "fill_star"},
    {"do": "crease", "pick": {"edges": {"around": [[0, 0, 0]]}}}]},
   "expect": {"contains": ["40 x 40 x 17.81 mm"]}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"circle": [0, 0, 3]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 12, "operation": "cut"}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## 3. A bottle with a handle

A cylinder has open ends. Its neck is the upper rim made smaller; the handle grows out of two faces, each
turned towards the other, and `bridge` joins them. `thicken` with a minus sign makes the wall inwards.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Bottle"}},
  {"tool": "create_form", "args": {"name": "Bottle", "edits": [
    {"do": "cylinder", "diameter": 70, "height": 160, "diameter_faces": 8, "height_faces": 6},
    {"do": "move", "pick": {"bodies": "all"}, "turn": [0, 0, 22.5]},
    {"do": "move", "pick": {"edges": {"rim": [35, 0, 160]}}, "scale": [0.4, 0.4, 1]},
    {"do": "fill_hole", "pick": {"edges": {"rim": [35, 0, 0]}}},
    {"do": "pull_out", "pick": {"faces": [[35, 0, 40]]}, "by": [14, 0, 0], "scale": 0.6},
    {"do": "pull_out", "pick": "last", "by": [13, 0, 14], "turn": [0, -80, 0]},
    {"do": "pull_out", "pick": {"faces": [[35, 0, 93]]}, "by": [14, 0, 0], "scale": 0.6},
    {"do": "pull_out", "pick": "last", "by": [13, 0, -14], "turn": [0, 80, 0]},
    {"do": "bridge", "side_one": {"faces": [[60, 0, 54]]}, "side_two": {"faces": [[60, 0, 79]]}, "faces": 1},
    {"do": "thicken", "thickness": -2}]},
   "expect": {"contains": ["160 mm"]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## 4. A chair shell

A flat sheet; its back edge pulled out twice makes the backrest (`last` is the new edge), the seat is
pressed down in the middle, and the sheet gets its thickness at the end.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Chair"}},
  {"tool": "create_form", "args": {"name": "Chair shell", "edits": [
    {"do": "plane", "length": 420, "width": 400, "length_faces": 4, "width_faces": 4, "symmetry": "mirror", "length_symmetry": false, "width_symmetry": true},
    {"do": "pull_out", "pick": {"edges": {"box": [-211, -201, -1, -209, 201, 1]}}, "by": [-60, 0, 120]},
    {"do": "pull_out", "pick": "last", "by": [-60, 0, 180]},
    {"do": "move", "pick": {"points": {"box": [-100, -20, -5, 120, 20, 5]}}, "by": [0, 0, -30]},
    {"do": "thicken", "thickness": 8}]},
   "expect": {"contains": ["540 x 400"]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## 5. A pebble worked with brushes, its wall measured

`brush` is a stroke of the hand over places on the form: `inflate` swells it by up to a tenth of its size, `invert`
presses in, `smooth` evens out, `flatten` levels, `pinch` sharpens a ridge, `grab` pulls one place exactly `by`. A brush
narrower than two faces is refused; `refine: true` makes the faces finer there first. `get_form` says the thinnest wall. A
scan (a mesh body) becomes such a form with `{"do": "wrap_mesh", "mesh": its id, "faces": 200}`.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Pebble"}},
  {"tool": "create_form", "args": {"name": "Pebble", "edits": [
    {"do": "box", "length": 60, "width": 40, "height": 20, "length_faces": 4, "width_faces": 4},
    {"do": "brush", "kind": "grab", "path": [[0, 0, 20]], "size": 40, "by": [0, 0, 6]},
    {"do": "brush", "kind": "inflate", "path": [[-15, 0, 0], [15, 0, 0]], "size": 34, "strength": 100, "invert": true},
    {"do": "brush", "kind": "smooth", "path": [[-20, 0, 20], [20, 0, 20]], "size": 40, "times": 2}]},
   "expect": {"contains": ["4 brush"]}},
  {"tool": "get_form", "args": {}, "expect": {"contains": ["thinnest wall", "tightest bend"]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## When it does not come out

- "cannot be done the same way on every side": the edit breaks the symmetry (a hole of 18 edges filled with
  a grid is not six alike parts): choose another mode, or `clear_symmetry` first.
- A bridge that crosses itself: the two faces must look at each other. Turn them (`turn`) before it.
- What does an edit take? `get_form` with `about`, like `{"about": "bridge"}`.
- `repair_body` shows star points and crossings, and with `auto_repair: true` puts right what it can.
