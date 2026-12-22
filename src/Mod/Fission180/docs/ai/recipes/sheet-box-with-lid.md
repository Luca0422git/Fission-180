# Recipe: a sheet metal box with a lid, and the flat pieces of both (SHEET METAL)

Tags: sheet metal, box, tray, lid, cover, shoe box, flange, flat pattern, dxf, laser cutter, play, gap, thickness, parameter

A box of 1 mm steel, 120 x 80 x 40 mm outside and open at the top, and a lid that goes over it
with 0.4 mm of play and a 12 mm side: two parts, each with its flat piece as a DXF. The sheet's
thickness is a parameter, so another sheet changes both. Every call below was run by Fission
180's tests; the `expect` part of a call is what the answer must contain, not a tool argument.

## 1. Sizes and the sheet

The rule's thickness is given as the parameter `sheet`: the rule follows it, and so do both
parts. The lid's bends are round inside (radius r, here the thickness) and the box's top edges
are sharp: with a play under r the lid has to sit r - sqrt(r^2 - (r - play)^2) higher.

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "Tin box", "units": "mm"}},
  {"tool": "set_parameter", "args": {"parameters": {"box_l": 120, "box_w": 80, "box_h": 40,
    "lid_side": 12, "play": 0.4, "sheet": 1}}},
  {"tool": "set_parameter", "args": {"name": "lift", "value": "sheet - sqrt(sheet^2 - (sheet - play)^2)"}},
  {"tool": "sheet_metal_rule", "args": {"rule": "Steel (mm)", "set": {"thickness": "sheet"}, "active": true},
   "expect": {"json": {"rule.thickness": "sheet", "rule.in_mm.thickness": [1, 1e-9]}}}
]
```

## 2. The box

The floor, then four walls in one call: `datum` outer makes `height` the size over all,
`position` inside keeps the outline's size.

```json fission180-calls
[
  {"tool": "new_component", "args": {"label": "Box"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "name": "Box floor",
    "geometry": [{"center_rect": [0, 0, "box_l", "box_w"]}]}},
  {"tool": "flange", "args": {"kind": "base", "profile": "Box floor", "name": "Box body"}},
  {"tool": "flange", "args": {"kind": "edge", "height": "box_h", "datum": "outer", "position": "inside",
    "edges": {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}}}
]
```

## 3. The lid

Its plate lies over the box, wider by the sheet and the play on each side; its walls hang from
the under side's edges.

```json fission180-calls
[
  {"tool": "new_component", "args": {"label": "Lid"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": "box_h + lift", "name": "Lid top",
    "geometry": [{"center_rect": [0, 0, "box_l + 2 * (play + sheet)", "box_w + 2 * (play + sheet)"]}]}},
  {"tool": "flange", "args": {"kind": "base", "profile": "Lid top", "name": "Lid body"}},
  {"tool": "flange", "args": {"kind": "edge", "height": "lid_side", "datum": "outer", "position": "inside",
    "edges": {"type": "line", "at": {"axis": "z", "value": "min"}, "count": 4}}},
  {"tool": "interference", "args": {}, "expect": {"contains": ["No bodies overlap"]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## 4. Both flat pieces

One flat pattern for each component, from any flat face of the sheet: the piece is the same from
either side.

```json fission180-calls
[
  {"tool": "flat_pattern", "args": {"body": "Lid body", "face": {"type": "plane", "normal": [0, 0, 1],
    "at": {"axis": "z", "value": "max"}, "count": 1}},
   "expect": {"json": {"bends.#": 4, "flat_size_mm.0": [143.3239, 1e-3], "flat_size_mm.1": [103.3239, 1e-3]}}},
  {"tool": "flat_pattern", "args": {"body": "Box body", "face": {"type": "plane", "normal": [0, 0, -1],
    "at": {"axis": "z", "value": "min"}, "count": 1}},
   "expect": {"json": {"bends.#": 4, "flat_size_mm.0": [196.5239, 1e-3], "flat_size_mm.1": [156.5239, 1e-3]}}},
  {"tool": "export_flat_pattern", "args": {"flat_pattern": "Lid body", "path": "{tmp}/lid-flat.dxf"},
   "expect": {"contains": ["Exported"]}},
  {"tool": "export_flat_pattern", "args": {"flat_pattern": "Box body", "path": "{tmp}/box-flat.dxf"},
   "expect": {"contains": ["Exported"]}}
]
```

## 5. Another sheet

```json fission180-calls
[
  {"tool": "set_parameter", "args": {"name": "sheet", "value": 1.5}},
  {"tool": "sheet_metal_rule", "args": {"rule": "Steel (mm)"}, "expect": {"json": {"rule.in_mm.thickness": [1.5, 1e-9]}}},
  {"tool": "interference", "args": {}, "expect": {"contains": ["No bodies overlap"]}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```
