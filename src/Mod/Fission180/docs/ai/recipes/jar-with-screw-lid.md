# Recipe: a jar with a screw lid (3D printed threads with clearance)

Tags: jar, lid, screw-lid, screw-top, container, bottle, cap, thread, threaded, modeled-thread, 3d-printing, printed, clearance, tolerance, fit, offset_face, grip, ribs, interference

A round jar 70 mm across with a neck, and a lid that screws on: real M64 x 4 threads on both,
each with 0.1 mm of clearance on every face so that the printed parts turn, a lead-in chamfer
on both, and grip ribs round the lid. Every call was run by Fission 180's tests; `expect` is
what the answer must contain, not a tool argument.

## Clearance of a 3D printed thread

A thread's class (6g, 6H) leaves a few hundredths of a millimetre: enough for metal, too little
for a printer. The usual way to get more is to move all the faces of the modeled thread into the
material: [press_pull](fission180://docs/reference/press_pull.md) on them with
`offset_face: true` and a negative distance. Usual starting values for a 0.4 mm nozzle are 0.1
to 0.2 mm a side: -0.1 on the screw **and** -0.1 on the nut, or -0.2 on one of them. Printers
differ: print a short ring of both threads first. Coarse threads print best (a pitch of 1 mm
or more, for a jar 3 to 4 mm).

The move changes the Thread step itself: no new step appears, the answer gives its new
diameters, and a second `press_pull` adds to the first.

## 1. The jar

A cylinder 70 across and 50 high, a neck of 64 (the M64 thread's own diameter) 12 mm high on it,
and a bore of 54 that leaves a 3 mm floor and 5 mm of neck wall for a thread 2.5 mm deep.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Jar with screw lid"}},
  {"tool": "primitive", "args": {"kind": "cylinder", "diameter": 70, "height": 50,
    "operation": "new_body", "name": "Jar"}},
  {"tool": "primitive", "args": {"kind": "cylinder", "diameter": 64, "height": 12,
    "offset": 50, "operation": "join"}},
  {"tool": "primitive", "args": {"kind": "cylinder", "diameter": 54, "height": 59,
    "offset": 3, "operation": "cut"},
   "expect": {"contains": ["95903.4 mm3"]}}
]
```

## 2. Its thread, the clearance, the lead-in

The thread goes on the neck's wall; `modeled: true` cuts it. Its four faces (crest, root, two
flanks) are the only B-spline faces here, so `{"type": "bspline", "count": 4}` picks the whole
thread. The chamfer at the rim comes last: the thread runs out into it, and the edges are the
outer loop of the top face.

```json fission180-calls
[
  {"tool": "thread", "args": {"faces": {"type": "cylinder", "radius": 32, "count": 1},
    "designation": "M64x4", "modeled": true},
   "expect": {"contains": ["Its id is 'Thread1'", "mm major", "outside thread"]}},
  {"tool": "press_pull", "args": {"faces": {"type": "bspline", "count": 4},
    "distance": -0.1, "offset_face": true},
   "expect": {"contains": ["Its id is 'Thread1'", "all its faces moved -0.1 mm"]}},
  {"tool": "chamfer", "args": {"edges": {"on_faces": {"normal": [0, 0, 1],
    "at": {"axis": "z", "value": "max"}, "count": 1}, "loop": "outer"}, "distance": 2},
   "expect": {"contains": ["Its id is 'Chamfer1'"]}}
]
```

## 3. The lid

The lid is drawn where it sits when it is screwed on: its inside ends on the jar's rim at z =
62 (that closes the jar), its thread is 10.5 mm long.

The bore is the inside thread's minor diameter (64 - 1.0825 x 4 = 59.67). The grip ribs come
before the thread: a modeled thread makes every step after it slower.

```json fission180-calls
[
  {"tool": "primitive", "args": {"kind": "cylinder", "diameter": 74, "height": 13.5,
    "offset": 51.5, "operation": "new_body", "name": "Lid"}},
  {"tool": "primitive", "args": {"kind": "cylinder", "diameter": 59.67, "height": 10.5,
    "offset": 51.5, "operation": "cut"}},
  {"tool": "primitive", "args": {"kind": "box", "x": 36, "y": -1, "length": 2, "width": 2,
    "height": 13.5, "offset": 51.5, "operation": "join"},
   "expect": {"contains": ["Its id is 'Primitive6'"]}},
  {"tool": "circular_pattern", "args": {"features": ["Primitive6"], "axis": "Z", "quantity": 24}},
  {"tool": "thread", "args": {"faces": {"type": "cylinder", "radius": 29.835, "count": 1},
    "designation": "M64x4", "modeled": true},
   "expect": {"contains": ["Its id is 'Thread2'", "mm minor", "inside thread"]}},
  {"tool": "press_pull", "args": {"faces": {"type": "bspline", "count": 4},
    "distance": -0.1, "offset_face": true},
   "expect": {"contains": ["Its id is 'Thread2'"]}},
  {"tool": "chamfer", "args": {"edges": {"on_faces": {"normal": [0, 0, -1],
    "at": {"axis": "z", "value": "min"}, "count": 1}, "loop": "inner"}, "distance": 2},
   "expect": {"contains": ["Its id is 'Chamfer2'"]}}
]
```

## 4. Screw it on, and check the fit

A thread starts at an end of its face, so two of them rarely mesh where they were drawn: here
they are half a pitch (2 of 4 mm) off, and `interference` finds the ridges in each other. A lid
goes on by turning: half a turn is half a pitch. (Not sure how far? Try quarter turns, 90, 180,
270, until `interference` finds nothing.) Then the lid only touches the jar's rim, and the
threads have air between them all the way.

```json fission180-calls
[
  {"tool": "interference", "args": {"bodies": ["Jar", "Lid"]},
   "expect": {"contains": ["1 pair(s) overlap"]}},
  {"tool": "move_copy", "args": {"bodies": ["Lid"], "rz": 180}},
  {"tool": "interference", "args": {"bodies": ["Jar", "Lid"]},
   "expect": {"contains": ["No bodies overlap."]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## Variations

- Tighter or looser: `press_pull` the same faces again (-0.05 adds 0.05 mm of clearance, +0.05
  takes it away).
- Only the flanks: pick two of the four faces; the crest and the root then stay.
- Print the lid with its top on the plate, without supports.
- Another size: the neck's diameter is the thread's (M64), the lid's bore is it minus 1.0825 x
  the pitch; the wall behind each thread should stay 2 mm or more.
