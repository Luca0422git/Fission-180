# `get_form`: Look at a form

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: (the FORM workspace's view). Category: Form (free shapes). Read-only. Needs nothing.

## What it does

What a form is like in numbers: size, volume, faces, thinnest wall, tightest bend, open rims, symmetry, what is wrong with it; with list, where its faces, edges or points lie on the smooth surface and which way they look (where: a rule as in a pick). about: a tool's name lists what an edit with it takes, without a form.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `form` | string |  |  |  | the form: its step's or body's id (default: the only one) |
| `list` | `faces` \| `edges` \| `points` |  |  |  | list these with their places |
| `where` | object |  |  |  | only those: box, facing, within, loop, ring, rim, around, near, count |
| `about` | string |  |  |  | a tool, like "bridge": its picks and rows |

## Answer

A plain sentence, then JSON with: `body`, `name`, `step`, `faces`, `points`, `closed`, `from`, `to`, `size`, `volume`, `thinnest wall`, `tightest bend`, `star points`, `faces (number, place, looks to)`. The example below shows a real one.

## Errors

- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: its size, and where the faces that look up lie

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_form", "args": {"name": "Pebble", "edits": [{"do": "box", "length": 60, "width": 40, "height": 20}]}}
]
```

The call:

```json
{"tool": "get_form", "args": {"list": "faces", "where": {"facing": [0, 0, 1], "within": 40}}}
```

The answer:

```text
{"body":"Body",
"name":"Pebble",
"step":"Form",
"faces":24,
"points":26,
"closed":true,
"from":[-30,-20,0],
"to":[30,20,20],
"size":[60,40,20],
"volume":37767.7,
"thinnest wall":{"mm":18.47,"at":[-22.25,-11.3,1.44]},
"tightest bend":{"radius":4.76,"at":[-21.86,-16.69,3.52],"way":"out"},
"star points":8,
"faces (number, place, looks to)":[[20,[-14.29,-9.53,19.59],[-0.06,-0.09,0.99]],[21,[-14.29,9.53,19.59],[-0.06,0.09,0.99]],[22,[14.29,-9.53,19.59],[0.06,-0.09,0.99]],[23,[14.29,9.53,19.59],[0.06,0.09,0.99]]]}
```

## More argument examples

- the faces that look up:
  `{"list": "faces", "where": {"facing": [0, 0, 1]}}`
- what a bridge edit takes:
  `{"about": "bridge"}`

## See also

- Recipe: [free shapes with a form (a mouse, a knob, a bottle with a handle, a chair shell)](fission180://docs/recipes/form-shapes.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
