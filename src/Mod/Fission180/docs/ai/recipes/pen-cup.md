# Recipe: pen cup for the 3D printer

Tags: pen holder, pencil holder, pencil cup, desk organizer, box, container, vase, 3d print, 3d printed, print, printed, shell, chamfer, STL, beginner

An open cup for pens, 90 mm wide and 95 mm tall: a round body with a small slope at the foot,
made hollow with one `shell`. It prints standing up without support: the steepest overhang is
the foot's 45 degrees (a rounded foot starts flat, and its first layers would hang). A normal
pen is 10 mm thick and 140 to 150 mm long: 90 to 110 mm of height holds it, and ten pens need
an opening of 60 mm or more.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Pen cup"}},
  {"tool": "run_steps", "args": {"name": "Pen cup", "steps": [
    {"tool": "create_sketch", "args": {"plane": "XY", "name": "Cup outline", "geometry": [
      {"circle": [0, 0, 45], "name": "cup"}]}},
    {"tool": "extrude", "args": {"profile": "Cup outline", "distance": 95, "name": "Cup"}},
    {"tool": "chamfer", "args": {"edges": {"type": "circle", "at": {"axis": "z", "value": 0},
      "count": 1}, "distance": 1.5}},
    {"tool": "shell", "args": {"faces": {"normal": [0, 0, 1], "count": 1},
      "thickness": 2.4}}]}, "expect": {"contains": ["90 x 90 x 95 mm"]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}},
  {"tool": "print_part", "args": {"path": "{tmp}/pen cup.3mf"},
   "expect": {"contains": ["pen cup.3mf"]}}
]
```

A square cup is the same with `{"rect": [0, 0, 80, 80]}` and a fillet on the four upright edges
(`{"type": "line", "parallel": [0, 0, 1], "count": 4}`) before the shell: the shell rounds the
inside too.

## Variations

- Compartments: a thin rectangle in a sketch on the inside floor, extruded up with `join`.
- Holes in the wall to save material: one cut, then `circular_pattern`.
