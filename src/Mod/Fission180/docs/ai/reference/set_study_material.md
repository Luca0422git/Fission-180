# `set_study_material`: Study material

<!-- Generated from the tool catalogue (src/Mod/Fission180/fission180/ai/catalog) by tools/fission180/make_ai_docs.py: do not edit by hand. The unit test test_ai_docs_contract.py fails when this file and the catalogue differ. -->

Fusion: SIMULATION > SETUP > MATERIALS > Study Materials. Category: Simulation. Changes the design (one undo step). Its undo step is named like "AI: Study material". Needs an open design.

## What it does

Choose the material a body is made of in one study only (Fusion's Study Materials; the design keeps its own): material is a key of the material library (steel, stainless, iron, aluminium, aluminium_6061, copper, titanium, abs, pla, pet, nylon, polycarbonate, acetal, acrylic, polypropylene, ptfe, peek, wood, glass) or same_as_model to go back to the body's physical material. safety_basis: what this body's safety factor divides (study_settings sets it for every body; yield: yield strength / von Mises, Fusion's default; ultimate: ultimate tensile strength / 1st principal stress, or the 3rd where the part is pushed together harder than pulled). printed: the body is 3D-printed (FDM) in this study: infill %, walls, line_width mm, layers (solid ones on top and as many below), layer_height mm, direction (what was up on the printer; a print is weakest pulled along it); what is left out stays as it was, or 20 %, 3 of 0.45 mm, 5 of 0.2 mm, Z; {on: false}: solid again. Its stiffness, strength and weight are then an ESTIMATE from published tests: say so. behaviour, in a nonlinear_static study: what the material does past small movements. {model: auto} (default) goes by its data: a metal or plastic with a yield strength yields, a rubber stretches, the rest springs back; elastic never yields; plastic {yield MPa, tangent MPa: the slope past it, 0 = level}, what is left out from the material; curve {table: [[true stress MPa, plastic strain], ...], the first at strain 0}; neo_hooke {c10 MPa, d1 1/MPa} and mooney {c10, c01, d1}, rubbers (d1 = 2 / bulk modulus: small hardly changes volume); in a study of type quasi_static or event also rigid: the body moves but does not bend (faster: a stiff tool, a steel pin in plastic), any other model lets it bend again. Answers the values the study uses (E, Poisson's ratio, density, yield and ultimate strength; for a thermal study conductivity and expansion).

## Arguments

A length also takes a text with its unit ("1 1/2 in", "38 mm"; no unit: the design's units) or a parameter's name or formula.

| Argument | Type | Unit | Default | Limits | Description |
|---|---|---|---|---|---|
| `study` | string |  |  |  | the study's id or name (default: the newest study) |
| `body` (required) | string |  |  |  | the body (or a step in it) |
| `material` | string |  |  |  | a material key, or same_as_model |
| `safety_basis` | `yield` \| `ultimate` |  |  |  | what the safety factor divides |
| `printed` | object |  |  |  | 3D-printed, with these settings ({}: the usual ones) |
| `printed.on` | boolean |  |  |  | false: solid again |
| `printed.infill` | number |  |  | >= 0, <= 100 | % |
| `printed.walls` | integer |  |  | >= 0, <= 100 | walls round each layer |
| `printed.line_width` | number or string |  |  | > 0, <= 5 | mm |
| `printed.layers` | integer |  |  | >= 0, <= 1000 | solid ones on top, and below |
| `printed.layer_height` | number or string |  |  | > 0, <= 5 | mm |
| `printed.direction` | array of 3 numbers |  |  |  | up on the printer [x, y, z] |
| `behaviour` | object |  |  |  | nonlinear_static: {model: auto \| elastic \| plastic \| curve \| neo_hooke \| mooney, and its numbers yield, tangent, c10, c01, d1, table}; quasi_static or event: also rigid |

## Answer

A plain sentence, then JSON with: `material`, `from`, `youngs_mpa`, `poisson`, `density`, `yield_mpa`, `ultimate_mpa`, `filled_in`, `safety_basis`, `note`, `printed`, `estimate`. The example below shows a real one.

## Errors

- Without an open design: `No design is open: call new_design or open_design first (or create_sketch, which starts a new design).`
- Called without arguments, the arguments are refused before anything runs: `Not done: body is missing.`
- Arguments of the wrong type, out of their limits or not in the table are refused the same way, each problem in a sentence ("radius must be a number above 0").
- When it cannot be done the answer says why in a sentence (isError true) and nothing changes.

## Example 1: the study in aluminium (the design stays steel)

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {}}
]
```

The call:

```json
{"tool": "set_study_material", "args": {"body": "Extrude1", "material": "aluminium"}}
```

The answer:

```text
Done: Body1 is Aluminum-Generic in Study 1 - Static Stress (units MPa, kg/m3).
{"material":"Aluminum-Generic","from":"this study","youngs_mpa":70000,"poisson":0.3499999940395355,"density":2700,"yield_mpa":95,"ultimate_mpa":310,"filled_in":["yield_mpa"],"safety_basis":"yield"}
```

## Example 2: printed in PETG with 30 % infill and 4 walls: an estimate

Starting from this design (made by these calls):

```json
[
  {"tool": "new_design", "args": {"name": "Example"}},
  {"tool": "create_sketch", "args": {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40], "name": "base"}]}},
  {"tool": "extrude", "args": {"profile": "Sketch1", "distance": 10}},
  {"tool": "create_study", "args": {}}
]
```

The call:

```json
{"tool": "set_study_material", "args": {"body": "Extrude1", "material": "petg", "printed": {"infill": 30, "walls": 4}}}
```

The answer:

```text
Done: Body1 is PET-Generic, 3D-printed, 30 % in Study 1 - Static Stress (units MPa, kg/m3).
{"material":"PET-Generic, 3D-printed, 30 %",
"from":"this study",
"youngs_mpa":807.516707,
"poisson":0.36000001430511475,
"density":714.188972,
"yield_mpa":21.689434,
"ultimate_mpa":13.400478,
"note":"PET-Generic, 3D-printed, 30 %: the material's yield strength is above its ultimate tensile strength, so it breaks before it yields. A safety factor by yield strength uses the lower of the two, the ultimate tensile strength.",
"printed":{"infill":30,"walls":4,"line_width":0.45,"layers":5,"layer_height":0.2,"direction":[0,0,1],"solid_share":0.311,"across_layers":{"stiffness":0.8,"strength":0.38}},
"estimate":"The values are the body's average along its layers, from published tests of other prints; across_layers: times these. Sources: Prusament PLA and PETG data sheets; Materials 2025, 18, 3262 (PLA at 25 to 100 % infill); Biomimetics 2026, 11, 774 (PLA gyroid); CNC Kitchen (layer adhesion); Gibson and Ashby, Cellular Solids.",
"safety_basis":"yield"}
```

## More argument examples

- this study in aluminium 6061:
  `{"body": "Body", "material": "aluminium_6061"}`
- back to the body's material:
  `{"body": "Body", "material": "same_as_model"}`
- nonlinear_static: it yields at 250 MPa:
  `{"body": "Body", "behaviour": {"model": "plastic", "yield": 250, "tangent": 1000}}`
- printed in PETG, 30 % infill, 4 walls:
  `{"body": "Body", "material": "petg", "printed": {"infill": 30, "walls": 4}}`

## See also

- Recipe: [how hot does it get, and at what speed does it hum? (Thermal, Modal, Thermal Stress, Buckling)](fission180://docs/recipes/heat-and-vibration.md)
- [All tools](fission180://docs/tools.md), [the handbook](fission180://docs/handbook.md)
