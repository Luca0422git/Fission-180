# `generate_outcomes`: Generate

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: GENERATIVE DESIGN > GENERATE > Generate. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Generate". Needs an open design, a solid body.

## What it does

Work out the outcomes of a generative study on this computer: one for each way of making, objective and material. Each is checked at the end with an ordinary Static Stress study of the finished body, and made again a little stronger or lighter when that check says so. Takes minutes; it goes on after timeout (list_outcomes says how far). It answers when every outcome's solid is there and can be used; the editable forms follow by themselves (list_outcomes with wait waits for them). check true only says what is missing and which outcomes there would be. cancel true stops it (during the forms: only them). An outcome that was there for the same choices is replaced. Not an undo step until an outcome is there.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the generative study's id or name (default: the newest one) |
| `check` | boolean |  | `false` |  | only what is missing and what would be made |
| `cancel` | boolean |  | `false` |  | stop what is being worked out |
| `timeout` | number |  | `900` | >= 0 | seconds to wait for it |

## Answer

A plain sentence, then JSON with: `study`, `recommended`, `advice`, `outcomes`, `working`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Without a solid body: `The design has no solid body yet: make one first (create_sketch + extrude, or primitive).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: worked out and checked

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": -8, "y": -8.0, "length": 16, "width": 16, "height": 8, "operation": "new_body"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": 32, "y": -8.0, "length": 16, "width": 16, "height": 8, "operation": "new_body"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": 16, "y": -4.0, "length": 8, "width": 8, "height": 20, "operation": "new_body"}},
  {"tool": "generative_study", "args": {"name": "Link", "keep": ["Body", "Body001"], "avoid": ["Body002"], "materials": ["Aluminium 6061"], "lightest": {"on": false}, "stiffest": {"mass": 0.02}, "detail": "draft"}},
  {"tool": "add_constraint", "args": {"study": "Link", "kind": "fixed", "on": [{"of": "Body", "face": {"normal": [-1, 0, 0], "count": 1}}]}},
  {"tool": "add_load", "args": {"study": "Link", "kind": "force", "on": [{"of": "Body001", "face": {"normal": [1, 0, 0], "count": 1}}], "magnitude": 80, "direction": "vector", "vector": [0, 0, -1]}}
]
```

The call:

```json
{"tool": "generate_outcomes", "args": {"study": "Link"}}
```

The answer:

```text
Done in 112 s: every outcome is there and its solid can be used. Outcome 1: it gives way the least, 0.0553 mm, at 20.3 g. The Static Stress check found a safety factor of 4.81. Any shape was allowed: check yourself how to make it. The editable forms are being made now, about ten minutes each: list_outcomes with wait waits for them, and this with cancel true leaves them out.
{"study":"Link",
"recommended":"Outcome 1",
"advice":"Outcome 1: it gives way the least, 0.0553 mm, at 20.3 g. The Static Stress check found a safety factor of 4.81. Any shape was allowed: check yourself how to make it.",
"outcomes":[
{"outcome":"Outcome 1",
"id":"GenOutcome",
"way_of_making":"Unrestricted",
"material":"Aluminium 6061",
"objective":"stiffest",
"mass_kg":0.02031,
"safety_factor":4.81,
"movement_mm":0.0553,
"stress_mpa":57.3,
"result":"Meets the limits",
"makeable":"Any shape was allowed: check yourself how to make it.",
"notes":["13 % of the shape is thinner than the 4.75 mm its ribs should have: let more material stay, or use cubes smaller than 2.38 mm.","The ribs are only about two cubes (4.8 mm) thick: thicker ones would make a much softer part of so little material. Cubes of 1.6 mm show them better.","For its weight this part is 21 % softer than the whole one: so little material makes ribs of only a few cubes, or the areas to keep take up most of it. More material or smaller cubes make a better one.","The highest stress (at 23.8, 4.25, 7.78 mm) has no settled value: two faces of the new skin meet there in an inside corner of 110 degrees. So it counts with a careful number, 57.3 MPa. A fillet there helps.","A sharp inside corner (at 24, 0.007, 0 mm) was cut into the part by a body to be kept free or by the edge of the space: the stress there has no final value, every finer mesh finds a higher one. The part cannot fill that corner by itself: put a fillet on the body to be kept free."]}],
"working":{"working":true,"share":0.9,"tasks":[{"outcome":"Unrestricted, stiffest, Aluminium 6061","state":"done","share":0.9,"now":"Meets the limits. The editable form comes later"}]}}
```

## More argument examples

- is everything there?:
  `{"check": true}`
- all its outcomes:
  `{"study": "Generative Study 1"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
