# `drop_test`: Drop test

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP > LOADS > Drop Test. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Drop Test". Needs a solid body (one with a lattice in it will do).

## What it does

Set an event study up as a fall from height (mm) onto a floor, one undo step; a new study of every body when there is none and none is named. Only the hit is followed, never the fall: every body starts just above the floor with the speed sqrt(2 g height) along direction (default: the study's gravity, down -Z), gravity on. floor: a body that is the floor (default: a plate made under the lowest point); it is rigid and held. The part lands as it stands in the design: turn it first, or give another direction, for a corner or an edge, which is stressed far more than a flat face. Called again it replaces what it made. event_duration: how long the hit is followed (s; a new study's is 0.001). Then set_study_material, study_settings mesh_size, solve_study (it can take many minutes); study_results says how hard and how long it hits, and when event_duration was too short. A part that breaks is not followed: what is stressed past its strength counts as broken.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | an event study's id or name (default: the newest one, or a new one) |
| `height` (required) | number or string |  |  | > 0, <= 1e+06 | how far it falls (mm) |
| `direction` | array of 3 numbers |  |  |  | which way it falls [x, y, z] (default: down, -Z) |
| `floor` | string |  |  |  | a body to fall on (default: a plate is made) |
| `event_duration` | number |  |  | >= 1e-06, <= 10 | event: how long it is followed (s) |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without a solid body (one with a lattice in it will do): `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Called without arguments, the arguments are refused before anything runs: `Not done: height is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a fall of the plate from 1 m onto a hard floor, ready to solve

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}}
]
```

The call:

```json
{"tool": "drop_test", "args": {"height": 1000}}
```

The answer:

```text
Done: new event study 'Study 1 - Event Simulation' (id 'SimStudy'): Body1 hits Floor at 4.43 m/s after a fall of 1000 mm, and is followed for 1 ms. Floor (id 'Body001') is rigid and held, a new body of the design. It lands as it stands: turn the part first for a corner or an edge. Next: set_study_material, study_settings mesh_size (coarse first), solve_study: it can take many minutes; study_results then says when the hit was not over yet.
```

## More argument examples

- a fall of 1 m onto a hard floor:
  `{"height": 1000}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
