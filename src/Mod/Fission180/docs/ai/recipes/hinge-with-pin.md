# Recipe: a box with a lid on a real hinge (knuckles, pin, play)

Tags: hinge, hinged lid, swing open, knuckle, pin, box with lid, assembly, revolute joint, clearance, 3D print

A box, a lid and a pin: two knuckles on the box, one on the lid between them, and a lid that
opens and stops. Every size is a parameter, so the hinge goes along when the box grows. Every
call below was run by Fission 180's tests; the `expect` part of each call is what the answer
must contain, not a tool argument.

## Ask first

- **The inside or outside size, and how it is made**: `play` is the room around the pin and
  between the knuckles: 0.2 mm for a 3D printer, 0.1 mm for milled parts.
- **Which side has the hinge, and how far should the lid open?** Here: the back, 110 degrees.
- **Does the pin come out?** Here it sits tight in the box (0.05 mm of room) and loose in the lid.

Three rules make a hinge work:

1. The axis lies at the height where box and lid meet, and outside the back wall by the knuckle's
   radius and a little more (0.5 mm): then the lid opens up to 180 degrees and touches nothing.
2. Each knuckle's outline has its bore in the same sketch: one extrude makes both.
3. The lid's knuckle takes `bodies: ["Lid"]`: it touches the box's rim, and a join without it
   would make box and lid one body.

## 1. The three parts

`thick` is the lid's thickness and the knuckles' radius. The hinge is drawn on YZ (sketch x / y
are Y / Z, an extrude goes +X); `start_offset` puts each knuckle where it belongs along X.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Hinged box"}},
  {"tool": "run_steps", "args": {"name": "Box, lid and pin", "steps": [
    {"tool": "set_parameter", "args": {"parameters": {"length": 80, "depth": 60, "height": 35,
      "wall": 2.5, "thick": 4, "pin_d": 3, "play": 0.2, "hinge_y": "depth + thick + 0.5 mm"}}},
    {"tool": "new_component", "args": {"label": "Box"}},
    {"tool": "create_sketch", "args": {"plane": "XY", "name": "Box outline",
      "geometry": [{"rect": [0, 0, "length", "depth"]}]}},
    {"tool": "extrude", "args": {"profile": "Box outline", "distance": "height", "name": "Box"}},
    {"tool": "shell", "args": {"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": "wall"}},
    {"tool": "create_sketch", "args": {"plane": "YZ", "name": "Box knuckle", "geometry": [
      {"segments": [
        {"line": ["depth - 1 mm", "height - thick", "hinge_y", "height - thick"]},
        {"arc": ["hinge_y", "height", "thick", -90, 180]},
        {"line": ["hinge_y - thick", "height", "depth - 1 mm", "height"]},
        {"line": ["depth - 1 mm", "height", "depth - 1 mm", "height - thick"]}]},
      {"circle": ["hinge_y", "height", "pin_d / 2 + 0.05 mm"]}]}},
    {"tool": "extrude", "args": {"profile": "Box knuckle", "start_offset": 10, "distance": 20}},
    {"tool": "extrude", "args": {"profile": "Box knuckle", "start_offset": 50, "distance": 20}},
    {"tool": "new_component", "args": {"label": "Lid"}},
    {"tool": "create_sketch", "args": {"plane": "XY", "offset": "height", "name": "Lid outline",
      "geometry": [{"rect": [0, 0, "length", "depth"]}]}},
    {"tool": "extrude", "args": {"profile": "Lid outline", "distance": "thick",
      "operation": "new_body", "name": "Lid"}},
    {"tool": "create_sketch", "args": {"plane": "YZ", "name": "Lid knuckle", "geometry": [
      {"segments": [
        {"line": ["depth - 1 mm", "height", "hinge_y - thick", "height"]},
        {"arc": ["hinge_y", "height", "thick", -180, 90]},
        {"line": ["hinge_y", "height + thick", "depth - 1 mm", "height + thick"]},
        {"line": ["depth - 1 mm", "height + thick", "depth - 1 mm", "height"]}]},
      {"circle": ["hinge_y", "height", "pin_d / 2 + play"]}]}},
    {"tool": "extrude", "args": {"profile": "Lid knuckle", "start_offset": "30 mm + play",
      "distance": "20 mm - 2 * play", "bodies": ["Lid"]}},
    {"tool": "new_component", "args": {"label": "Pin"}},
    {"tool": "create_sketch", "args": {"plane": "YZ", "offset": 10, "name": "Pin outline",
      "geometry": [{"circle": ["hinge_y", "height", "pin_d / 2"]}]}},
    {"tool": "extrude", "args": {"profile": "Pin outline", "distance": 60,
      "operation": "new_body", "name": "Pin"}},
    {"tool": "check_design", "args": {}}]},
   "expect": {"contains": ["Design check: OK", "Box and Pin 0.05 mm", "Lid and Pin 0.2 mm"]}}
]
```

check_design's line "Smallest gap" is the hinge's play, read it: 0.05 mm between pin and box,
0.2 mm between pin and lid.

## 2. The joints: what stays, what turns, how far

The box stays (ground), the pin goes with the box, the lid turns about its own bore. The position
is picked on the lid or the box, never on the pin.

```json fission180-calls
[
  {"tool": "ground", "args": {"component": "Box"}},
  {"tool": "as_built_joint", "args": {"components": ["Pin", "Box"]},
   "expect": {"contains": ["It holds"]}},
  {"tool": "as_built_joint", "args": {"type": "revolute", "components": ["Lid", "Box"],
    "position": {"component": "Lid", "face": {"type": "cylinder", "radius": 1.7, "count": 1}},
    "limits": {"angle": {"min": 0, "max": 110}}},
   "expect": {"contains": ["Limits 0 to 110 degrees", "from here it goes towards +Z",
     "it stops at its limits"]}}
]
```

The answer says which way a positive angle goes. Towards -Z would be into the box: then
edit_joint with `flip: true`. The person opens the lid by dragging it.

## 3. Open it, and make the box bigger

`interference: true` looks at the way there too, not only at the end.

```json fission180-calls
[
  {"tool": "drive_joint", "args": {"joint": "Joint001", "angle": 110, "interference": true},
   "expect": {"contains": ["at angle 110 degrees", "nothing overlaps"]}},
  {"tool": "drive_joint", "args": {"joint": "Joint001", "angle": 0},
   "expect": {"contains": ["at angle 0 degrees (was 110)"]}},
  {"tool": "set_parameter", "args": {"parameters": {"height": 50, "depth": 70}},
   "expect": {"contains": ["80 x 78.5 x 54 mm"]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

To print it: box and lid lie on their flat sides, the lid upside down (check_print), and the pin
stands or is a piece of 3 mm wire. For two parts of an imported file with a pin between them only
step 2 is needed; [an assembly that moves](fission180://docs/recipes/hinged-assembly.md) has links,
stops by contact and captured positions.
