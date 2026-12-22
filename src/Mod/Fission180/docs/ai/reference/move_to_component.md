# `move_to_component`: Move into component

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: BROWSER > drag a body or component onto a component (or Cut, Paste). Category: Assemble. Changes the design (one undo step). Its undo step is named like "AI: Move into Base". Needs an open design.

## What it does

Move bodies or components into another component; they stay where they stand. Leave component out for the design's top level.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `targets` (required) | array of strings |  |  | at least 1 item(s) | the bodies / components to move |
| `component` | string |  |  |  | the component they go into |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: targets is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the pin was made in the wheel; it goes into the base and stays where it stands

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "new_component", "args": {"label": "Base"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [-30, -30, 30, 30]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "new_component", "args": {"label": "Wheel"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "offset": 20, "geometry": [{"circle": [0, 0, 15]}]}},
  {"tool": "extrude", "args": {"profile": "Sketch2", "distance": 5}},
  {"tool": "new_body", "args": {"label": "Pin"}},
  {"tool": "primitive", "args": {"kind": "cylinder", "diameter": 4, "height": 20}}
]
```

The call:

```json
{"tool": "move_to_component", "args": {"targets": ["Pin"], "component": "Base"}}
```

The answer:

```text
Pin moved into Base.
```

## More argument examples

- the body goes into Lid:
  `{"targets": ["Extrude2"], "component": "Lid"}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
