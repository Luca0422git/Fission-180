# `generative_study`: Generative Study

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: GENERATIVE DESIGN > STUDY > New Study. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Generative Study". Needs an open design.

## What it does

Make a generative study, or change one (study): parts found between the bodies to keep, drawn first as separate bodies (a boss round each bolt). Then hold and load the kept bodies with add_constraint and add_load (load_case for more cases), giving study and, in on, of: the kept body. Each way of making x objective x material becomes an outcome. Next: generate_outcomes.

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the generative study's id or name (to change; left out: a new one) |
| `copy_of` | string |  |  |  | a study to copy, without its outcomes |
| `name` | string |  |  |  | its name |
| `keep` | array of strings |  |  | at least 1 item(s) | bodies the part must have, untouched |
| `avoid` | array of strings |  |  |  | bodies to stay out of, such as a tool's room; [] none |
| `start` | string |  |  |  | a body the part is made out of; "none": a box round the kept bodies |
| `lightest` | object |  |  |  | a light part that is strong enough: the lightest of the weights tried (on at first) |
| `lightest.on` | boolean |  | `true` |  |  |
| `lightest.safety_factor` | number |  | `2` | > 0 | 1 to 10, against yield, in every load case; for the stiffest too |
| `lightest.max_movement` | number or null or string |  |  |  | mm; null: no limit |
| `stiffest` | object |  |  |  | the stiffest part |
| `stiffest.on` | boolean |  | `true` |  |  |
| `stiffest.mass` | number or null |  |  |  | kg; null: 30 % of the space, more if too weak |
| `ways` | object |  |  |  | how it may be made; replaces the earlier choice |
| `ways.unrestricted` | boolean |  |  |  | any shape |
| `ways.print` | object |  |  |  | 3D print without support inside the part |
| `ways.mill` | object |  |  |  | the tool reaches everything |
| `ways.cut` | object |  |  |  | laser or waterjet: one outline right through |
| `materials` | array of strings |  |  |  | names; an outcome each; [] the kept bodies' own |
| `symmetry` | array of strings |  |  |  | same on both sides across these axes; [] none |
| `symmetry_at` | array of 3 number or nulls |  |  |  | [x, y, z] of those planes, mm; null: the middle |
| `room` | number or null or string |  |  |  | mm round the kept bodies without start; null: a fifth of their size |
| `clearance` | number or string |  |  |  | mm kept free round the avoided bodies (mm) |
| `keep_holes_open` | boolean |  | `true` |  | bolts still go through the kept bodies |
| `thinnest` | number or null or string |  |  |  | thinnest wall, mm; null: as the detail allows |
| `detail` | `draft` \| `standard` \| `fine` |  | `"standard"` |  | finer takes many minutes |

## Answer

A plain sentence, then JSON with: `study`, `id`, `keep`, `avoid`, `start`, `materials`, `outcomes_to_come`, `missing`, `how_long`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: two outcomes to come: any shape and a 3D print; what is still missing is said

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": -8, "y": -8.0, "length": 16, "width": 16, "height": 8, "operation": "new_body"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": 32, "y": -8.0, "length": 16, "width": 16, "height": 8, "operation": "new_body"}},
  {"tool": "primitive", "args": {"kind": "box", "plane": "XY", "x": 16, "y": -4.0, "length": 8, "width": 8, "height": 20, "operation": "new_body"}}
]
```

The call:

```json
{"tool": "generative_study", "args": {"keep": ["Body", "Body001"], "avoid": ["Body002"], "ways": {"unrestricted": true, "print": {"up": ["+z"]}}, "materials": ["Aluminium 6061"], "lightest": {"safety_factor": 2}}}
```

The answer:

```text
Done: Generative Study 1 (id 'SimStudy'), 2 outcomes to work out. Still missing: Nothing holds the part: add a constraint to a face of a kept body. Nothing loads the part: add a load to a face of a kept body.
{"study":"Generative Study 1",
"id":"SimStudy",
"keep":["Body1","Body2"],
"avoid":["Body3"],
"start":null,
"materials":["Aluminium 6061"],
"outcomes_to_come":["Unrestricted, lightest, Aluminium 6061","3D print, up +Z, lightest, Aluminium 6061"],
"missing":[{"level":"error","text":"Nothing holds the part: add a constraint to a face of a kept body."},{"level":"error","text":"Nothing loads the part: add a load to a face of a kept body."}],
"how_long":"Each outcome takes up to 6 weights, and a small part took about 3 minutes for each: up to about 40 minutes in all. Bigger parts and a finer Detail take longer. After that come the editable forms, about 10 minutes each for a small part, up to three times that close to the limit. You can use the solids meanwhile."}
```

## More argument examples

- two bosses to join round an obstacle, free and as a 3D print:
  `{"keep": ["Body", "Body001"], "avoid": ["Body002"], "ways": {"unrestricted": true, "print": {"up": ["+z"]}}, "materials": ["Aluminium 6061"], "lightest": {"safety_factor": 2}}`
- the same study for milling from two sides, symmetric:
  `{"study": "Generative Study 1", "ways": {"mill": {"from": ["+z", "-z"], "tool": 8}}, "symmetry": ["y"]}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
