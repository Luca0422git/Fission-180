# `new_design`: New design

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: File > New Design. Category: Designs and files. Changes the open designs (not an undo step). Needs nothing.

## What it does

Start a new, empty design (with one body) and make it the active one. name: its name. units: its length units (mm, cm, m, in, ft; default: Preferences > Default Units), what the person sees and what a length given as a text without a unit means; numbers given to the tools are still millimetres.

## Arguments

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `name` | string |  | `"Untitled"` |  | the design's name |
| `units` | `mm` \| `cm` \| `m` \| `in` \| `ft` |  |  |  | the design's length units |

## Answer

A plain sentence. The example below shows a real one.

## Errors

- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: a new design

Starting from Fission 180 with no design open.

The call:

```json
{"tool": "new_design", "args": {"name": "Bracket"}}
```

The answer:

```text
New design 'Bracket' (id 'Bracket') with an empty body 'Body' (units: mm); it is the active design.
```

## More argument examples

- a new design called Bracket:
  `{"name": "Bracket"}`
- a design in inches:
  `{"name": "Shelf", "units": "in"}`

## See also

- Recipe: [an assembly drawing with an exploded view, balloons and a parts list](fission180://docs/recipes/assembly-drawing.md)
- Recipe: [L bracket with mounting holes](fission180://docs/recipes/bracket.md)
- Recipe: [check a part before it is made (draft, inner rounds, reach, smoothness)](fission180://docs/recipes/check-before-making.md)
- Recipe: [does the fan keep the chip cool enough? (Electronics Cooling)](fission180://docs/recipes/electronics-cooling.md)
- Recipe: [enclosure with a lid](fission180://docs/recipes/enclosure-with-lid.md)
- Recipe: [an exploded-view video of an assembly (ANIMATION)](fission180://docs/recipes/exploded-view-video.md)
- Recipe: [a circuit board, from the parts to the files for its maker](fission180://docs/recipes/first-circuit-board.md)
- Recipe: [flange with a bolt circle](fission180://docs/recipes/flange-bolt-pattern.md)
- Recipe: [a free-form object from one sentence (a knife handle for a tang, a hollow mouse in two halves, a bicycle saddle)](fission180://docs/recipes/form-objects.md)
- Recipe: [free shapes with a form (a mouse, a knob, a bottle with a handle, a chair shell)](fission180://docs/recipes/form-shapes.md)
- Recipe: [a pair of meshing spur gears](fission180://docs/recipes/gear-pair.md)
- Recipe: [how hot does it get, and at what speed does it hum? (Thermal, Modal, Thermal Stress, Buckling)](fission180://docs/recipes/heat-and-vibration.md)
- Recipe: [a real hinge (knuckles, pin, play), on a lid that swings open](fission180://docs/recipes/hinge-with-pin.md)
- Recipe: [an assembly that moves (hinge, linked slider, stop)](fission180://docs/recipes/hinged-assembly.md)
- Recipe: [a jar with a screw lid (3D printed threads with clearance)](fission180://docs/recipes/jar-with-screw-lid.md)
- Recipe: [a laser-cut sheet metal bracket and its flat pattern (SHEET METAL)](fission180://docs/recipes/laser-cut-bracket.md)
- Recipe: [lofted handle](fission180://docs/recipes/lofted-handle.md)
- Recipe: [a mesh (STL, OBJ, 3MF, a scan) into a solid](fission180://docs/recipes/mesh-to-solid.md)
- Recipe: [mill a pocketed plate on a CNC router (MANUFACTURE)](fission180://docs/recipes/mill-pocketed-plate.md)
- Recipe: [one-part cover with screw posts](fission180://docs/recipes/one-part-cover.md)
- Recipe: [parametric mounting plate](fission180://docs/recipes/parametric-plate.md)
- Recipe: [a fully dimensioned part drawing](fission180://docs/recipes/part-drawing.md)
- Recipe: [pen cup for the 3D printer](fission180://docs/recipes/pen-cup.md)
- Recipe: [a plastic enclosure with bosses, a lip and a snap fit (PLASTIC)](fission180://docs/recipes/plastic-enclosure.md)
- Recipe: [flat plate with a hole in every corner](fission180://docs/recipes/plate-corner-holes.md)
- Recipe: [rebuild a part that has no timeline (reverse engineering)](fission180://docs/recipes/reverse-engineer.md)
- Recipe: [revolved knob with grip grooves](fission180://docs/recipes/revolved-knob.md)
- Recipe: [stepped shaft with a keyway](fission180://docs/recipes/shaft-with-keyway.md)
- Recipe: [a sheet metal box with a lid, and the flat pieces of both (SHEET METAL)](fission180://docs/recipes/sheet-box-with-lid.md)
- Recipe: [sheet-like U bracket (thin extrude with bends)](fission180://docs/recipes/sheet-like-part.md)
- Recipe: [a sheet metal drawing with the flat pattern, a bend table and bend notes](fission180://docs/recipes/sheet-metal-drawing.md)
- Recipe: [cantilever snap-fit hook](fission180://docs/recipes/snap-fit.md)
- Recipe: [is this bracket strong enough? (Static Stress)](fission180://docs/recipes/static-stress.md)
- Recipe: [curved panel from a surface patch](fission180://docs/recipes/surface-patch.md)
- Recipe: [threaded fastener (hex bolt M8 x 30)](fission180://docs/recipes/threaded-fastener.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
