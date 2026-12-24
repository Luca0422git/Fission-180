# Recipe: does the fan keep the chip cool enough? (Electronics Cooling)

Tags: simulation, electronics cooling, airflow, fan, vent, chip, circuit board, enclosure, temperature, overheating, raspberry pi, study

A plastic case with a circuit board, a chip of 2 W on it, a round hole for a fan in one end and
three slots in the other. The study works out how the air goes through the case and how hot every
part gets. Every call below was run by Fission 180's tests; the `expect` part of each call is what
the answer must contain, not a tool argument.

The air is not drawn: it is everything around and between the bodies, so the inside of a case is
found by itself. What has to be there is each part as its **own body**, with its material.

## 1. The case, the board and the chip

The lid is a body of its own: a case drawn without one is an open case, and the air leaves at the
top. A chip can be a plain block (`aluminium_6061` spreads the heat as its copper pad does).

```json fission180-calls
[
  {"tool": "new_design", "args": {"name": "CoolCase"}},
  {"tool": "primitive", "args": {"kind": "box", "x": 0, "y": 0, "length": 100, "width": 60, "height": 38, "name": "Case"}},
  {"tool": "shell", "args": {"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": 2}},
  {"tool": "create_sketch", "args": {"plane": "YZ", "geometry": [{"circle": [30, 20, 12]}], "name": "Fan hole"}},
  {"tool": "extrude", "args": {"profile": "Fan hole", "operation": "cut", "distance": 5}},
  {"tool": "create_sketch", "args": {"plane": "YZ", "offset": 95, "name": "Slots",
    "geometry": [{"rect": [10, 12, 50, 16]}, {"rect": [10, 20, 50, 24]}, {"rect": [10, 28, 50, 32]}]}},
  {"tool": "extrude", "args": {"profile": "Slots", "operation": "cut", "distance": 10}},
  {"tool": "primitive", "args": {"kind": "box", "x": 0, "y": 0, "offset": 38, "length": 100, "width": 60, "height": 2,
    "operation": "new_body", "name": "Lid"}},
  {"tool": "primitive", "args": {"kind": "box", "x": 10, "y": 8, "offset": 10, "length": 80, "width": 44, "height": 1.6,
    "operation": "new_body", "name": "Board"}},
  {"tool": "primitive", "args": {"kind": "box", "x": 42, "y": 22, "offset": 11.6, "length": 16, "width": 16, "height": 2,
    "operation": "new_body", "name": "Chip"}},
  {"tool": "physical_material", "args": {"body": "Case", "material": "abs"}},
  {"tool": "physical_material", "args": {"body": "Lid", "material": "abs"}},
  {"tool": "physical_material", "args": {"body": "Board", "material": "fibreglass"}},
  {"tool": "physical_material", "args": {"body": "Chip", "material": "aluminium_6061"}},
  {"tool": "check_design", "args": {}, "expect": {"json": {"ok": true}}}
]
```

## 2. What makes heat, and what moves the air

`part_heat` is a chip: its watts (from its data sheet, or its voltage times its current) and the
temperature it may have. `circuit_board` gives a board its copper: it spreads heat along itself
many times better than through. A `fan` goes on the round wall of its hole and blows into the
case (`flip` true: out). Its `flow` is what it moves in this case; the number on its box is for
open air, so give `given` "curve" with `free_flow` and `stall` pressure when the data sheet has
them. The slots are plain holes and need nothing; a grille drawn as a plain plate is a `vent`
with how much of it is open.

```json fission180-calls
[
  {"tool": "create_study", "args": {"type": "electronics_cooling", "label": "Cool enough"},
   "expect": {"contains": ["Electronics Cooling"]}},
  {"tool": "precheck_study", "args": {}, "expect": {"json": {"verdict": "cannot solve"}, "contains": ["Nothing makes heat"]}},
  {"tool": "add_load", "args": {"kind": "part_heat", "on": [{"body": "Chip"}],
    "options": {"power": 2, "limited": true, "limit": 85}}},
  {"tool": "add_load", "args": {"kind": "circuit_board", "on": [{"body": "Board"}], "options": {"layers": 2}}},
  {"tool": "add_load", "args": {"kind": "fan", "on": [{"face": {"type": "cylinder", "radius": 12, "count": 1}, "of": "Case"}],
    "options": {"flow": 3}}},
  {"tool": "study_settings", "args": {"airflow": {"room": 25, "grid": "fast"}}},
  {"tool": "precheck_study", "args": {}, "expect": {"json": {"verdict": "caution"}, "contains": ["narrowest gaps"]}}
]
```

The caution is honest: the slots are 4 mm high, and the fast grid has only a cell or two for that. Such an error always
goes one way: too much air, so the parts look cooler than they are. The answer below is a first look; never call a
chip cool enough on it when it is near its limit. `grid` "fine" gives slots and fins more cells, and takes longer.

## 3. How hot does it get?

```json fission180-calls
[
  {"tool": "solve_study", "args": {"study": "Cool enough"}},
  {"tool": "study_results", "args": {"study": "Cool enough"},
   "expect": {"json": {"type": "electronics_cooling", "settled": true}, "contains": ["Chip", "hottest_c", "may_be_off_by_c"]}},
  {"tool": "study_probe", "args": {"study": "Cool enough", "points": [[90, 30, 22]]},
   "expect": {"json": {"points.0.in_air": true}}}
]
```

Read it in this order:

1. `settled` false means the numbers are worth nothing: say so, never the temperatures.
2. `cooling.parts`: every body's hottest place, its limit, and `judged`. Follow `judged` word for word: only "Stays cool enough"
   means that the part is fine. "Under its limit, but not surely" and "Not judged: ..." are no yes, however low the number is.
3. A part is only proven cool when its temperature plus BOTH of these numbers stays under its limit. `may_be_off_by_c`: how far the grid may put it off,
   up or down. `may_be_warmer_by_c`: how much warmer it may really be on top of that, because of narrow slots, fast air or grilles
   (left out when there is nothing). Take `hottest_c`, or `up_to_c` when the air swings, and add both. When that goes over the
   limit, solve again with `grid` "normal" or "fine".
4. `cooling.fans`: the air each fan moves and the pressure it works against.

A check on paper: 2 W warm 3 m³/h of air by 2 / (1.18 x 1006 x 3 / 3600) = 2 °C, so the air
leaves the slots at about 27 °C. The chip is far hotter than that: what holds its heat back is the
way from the chip into the air, not the amount of air.

## 4. Something else tried

Change one thing, solve again and compare. After a change the old answer is marked `out_of_date`.

```json fission180-calls
[
  {"tool": "edit_study_item", "args": {"study": "Cool enough", "item": "Fan 1", "options": {"flow": 8}}},
  {"tool": "study_results", "args": {"study": "Cool enough"}, "expect": {"json": {"out_of_date": true}}}
]
```

When it stays too hot, in the order of what usually helps most: a heat sink on the chip (a body
with fins that touches it), more copper in the board, the fan where its air goes over the chip,
larger openings on the far side. The study is a good guide, not a measurement: before a case is
made in numbers, measure the first one.
