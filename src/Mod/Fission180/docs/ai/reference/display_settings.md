# `display_settings`: Display settings

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: NAVIGATION BAR > Display Settings (Visual Style, Environment, Effects). Category: View. Read-only. Needs an open design, the Fission 180 window.

## What it does

How the 3D views look, remembered. Only what is given changes; {}: what is set, what this card cannot draw. One picture only: render's look.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `visual_style` | `Shaded` \| `Shaded with Hidden Edges` \| `Shaded with Visible Edges Only` \| `Wireframe` \| `Wireframe with Hidden Edges` \| `Wireframe with Visible Edges Only` |  |  |  |  |
| `environment` | `Theme` \| `Photo Booth` \| `River Rubicon` \| `Dark Sky` \| `Infinity Pool` \| `Grey Room` \| `Tranquility Blue` \| `Cool Light` \| `Rim Highlights` \| `Soft Light` \| `Sharp Highlights` \| `Warm Light` |  |  |  |  |
| `effects` | array of strings |  |  |  | the others off |

## Answer

A plain sentence, then JSON with: `visual_style`, `environment`, `effects`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Without the Fission 180 window: `This needs the Fission 180 window, and Fission 180 is running without one (headless / command line).`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: hidden edges dashed (needs the Fission 180 window)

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
{"tool": "display_settings", "args": {"visual_style": "Shaded with Hidden Edges"}}
```

The answer:

```text
{
 "visual_style": "Shaded with Hidden Edges",
 "environment": "Theme",
 "effects": []
}
```

## More argument examples

- show the hidden edges dashed:
  `{"visual_style": "Shaded with Hidden Edges"}`
- a nicer view:
  `{"environment": "Photo Booth", "effects": ["object_shadow", "anti_aliasing"]}`

## See also

- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
