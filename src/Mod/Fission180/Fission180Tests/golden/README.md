# Golden models

Reference parts that measure Fission 180's progress toward Fusion parity (outline section 2.3).
Each model is one JSON file in `models/`: the steps a Fusion user would take, plus the
measurements the finished part must have. The runner rebuilds every model in real FreeCAD and
compares.

## Running

```
tools/fission180/get_freecad.sh                 # once: downloads stock FreeCAD 1.1.4
tools/fission180/run_tests.sh --only golden     # report: .fission180-cache/test-output/golden-report.md
FISSION180_GOLDEN_FILTER=fillet tools/fission180/run_tests.sh --only golden   # just some models
```

In a Fission 180 build: `FreeCADCmd -c "from Fission180Tests.golden import runner; runner.main()"`.

## Where the code is

The steps are built by Fission 180's own design-step code in `fission180/ai/ops/` (`core.py`, the
`*_ops.py` files, `selectors.py`): the same code the AI tools run, so these models prove what
an AI builds. This folder holds what only the tests need: the model files, `runner.py`,
`schema.py` (format checks), `builder.py` (the design-step builder plus the checks) and
`checks.py` (the `*_expect` steps, `expect_bodies`, `reopen_check`).

## Results

| Result | Meaning |
|---|---|
| PASS | every expected measurement matched |
| FAIL | built, but a measurement is off (the report says which, by how much) |
| ERROR | a step could not be built (the report says which step and why) |
| xfail | a documented known gap (`"xfail"`) or a stock-FreeCAD bug Fission 180 fixes (`"upstream_bug"`, only on stock FreeCAD) |
| XPASS | a known gap now passes: remove its `xfail` |

## Where the expected numbers come from

Every model must say so in `expect.source`, and explain the numbers in `expect.note`:

- `analytic`: worked out by hand from geometry (the formula is in the note). Preferred.
- `fusion`: measured in Autodesk Fusion by the owner (volume, area, bounding box, face count).
- `baseline-freecad-1.1.4`: what stock FreeCAD produced. Only for shapes too complex to work out
  by hand, and only until a Fusion measurement replaces it. It proves "did not get worse", not "is right".

Never copy the numbers FreeCAD prints into an `analytic` model. That would test FreeCAD against
itself.

## File format

```json
{
  "id": "box_basic",                       // must equal the file name
  "title": "Rectangle 40x20 extruded 10",
  "tags": ["extrude", "basic"],
  "steps": [ ... ],
  "expect": {"volume": 8000, "area": 2800, "faces": 6, "edges": 12, "solids": 1,
             "bbox": [0, 0, 0, 40, 20, 10], "source": "analytic", "note": "V = 40*20*10 ..."},
  "xfail": "optional: why this is a known gap",
  "upstream_bug": "optional: stock FreeCAD bug fixed in Fission 180 (core-patches.md #N)",
  "from_build": "optional, with upstream_bug: 2026/12/30 02:00, do not even run it in a program built before (it would stand still or end there)"
}
```

Tolerances: `rel_tol` (default 1e-6, relative, for volume/area) and `abs_tol` (default 1e-4 mm,
bounding box). `"volume_by": "mesh"` measures the volume on a fine triangle mesh (0.002 mm
deflection, about 1e-5 of the volume, so pair it with `rel_tol` 1e-4) instead of OpenCASCADE's
own integration, which is up to about 1 % off on B-spline faces (drafted free-form walls). Face, edge and solid counts must match exactly. Every result must be a valid solid.

### Rules (`"rules"`)

A rule of the step language changes only for steps that ask for it
(`fission180/ai/ops/step_rules.py`): a model (top-level `"rules": N`) or a step that says
nothing builds with rules 1, exactly as it always did. The AI tools' calls are built with the
newest rules. Only a NEW model may ask for newer rules (`unit/test_step_rules.py` lists them):
switching an existing model would make it build something else.

- 1: the rules until 2026-12-17.
- 2: `"operation": "auto"` of `sf_revolve`, `sf_sweep`, `sf_loft`, `sf_primitive`, `sf_coil`
  and `sf_pipe` looks at every shown body of any component, as their dialogs do (more than
  half inside shown bodies: Cut, of the body it goes into; touching a body of the active
  component: Join; else New Body). Model: `sf_auto_cut_other_body`.
- 3: a Join, Cut or Intersect GIVEN to `sf_primitive`, `sf_coil` or `sf_pipe` acts on the body
  it goes into too, as their dialogs do for an operation the person picked (a box cut into the
  plate while another body was the current one cut nothing). No model asks for it yet; the
  AI hunt's headless check (`ai_hunt2_check.py`) shows it.
- 4: a step stays in the component it works in, with or without the window, as the dialogs
  do: the automatic operation (and a Join given) of `sf_primitive`, `sf_coil`, `sf_pipe`,
  `sf_revolve`, `sf_sweep` and `sf_loft` joins only bodies of that component (without the
  window a box made in a new, empty component beside another component's plate was joined
  to that plate), and after a step that cut or joined a body of another component the next
  steps still go into the body it worked in (they went into the other component). No model
  asks for it yet; the headless `auto_operation_check.py` (`ai_components`) shows it.
- 5: a whole sketch given as the profile of `extrude`, `sf_revolve`, `sf_sweep` or `sf_loft`
  notes the areas it covers; it is built from the whole sketch as before, and takes those
  areas once the sketch's curves change (`extrude_keeps_profile_check.py`). Rules 4 and
  before extrude the whole sketch as it is at each compute.
- 6: the Front plane (XZ) counts +Y, away from someone looking at the front, as the dialogs
  count it: a `sketch` / `sf_curves` / plastic sketch `offset` from XZ, an `extrude` of a
  sketch drawn on XZ (the sketch is marked as the Extrude dialog marks it), `sf_primitive`
  and `sf_coil` heights (their `"front"` note; x / y stay X / Z), `sf_gear` thickness, a
  `construct` offset plane from XZ and `sf_rib` One Side. Rules 1 to 5 count along FreeCAD's
  normal of XZ, -Y (the table under "Steps" and the sketch rows describe those). Model:
  `sf_front_plane_rules6`.

### Steps

| op | keys | Fusion equivalent |
|---|---|---|
| `sketch` | `id`, `plane` (XY/XZ/YZ), `offset`, `geometry` | Create Sketch (on an offset plane) |
| `extrude` | `id`, `profile`, `distance`, `operation` (join/cut/new_body), `direction` (one_side/symmetric/two_sides), `distance2`, `extent` (distance/through_all), `taper`, `flip` | Extrude |
| `revolve` | `id`, `profile`, `axis` (X/Y/Z/sketch_h/sketch_v), `angle`, `operation` | Revolve |
| `sf_revolve` | `id`, `profile` (+ `regions`) or `face`, `axis` (X/Y/Z, `{"sketch", "at"}`, `{"sketch", "construction"}`, `{"sketch", "axis": "H"/"V"}`, `{"edge": selector}`), `type` (angle/full), `direction` (one_side/two_sides/symmetric), `angle`, `angle2`, `operation` (auto = the dialog's own choice) | Revolve dialog (`fission180/revolve.py`, details in `fission180/ai/ops/revolve_ops.py`) |
| `sf_revolve_edit` | `target`, `set` {revolve options} | double-click a revolve in the timeline and change it |
| `fillet` | `id`, `edges` (selector), `radius` | Fillet |
| `chamfer` | `id`, `edges`, `distance`, `distance2` or `angle` | Chamfer |
| `blend_fillet` | `id`, `radius`, and `edges` / `faces` (every sharp edge around them) / `features` (step ids: the edges each made) | Fillet dialog (`fission180/blend.py`, the F command's code) |
| `blend_chamfer` | `id`, `distance`, `chamfer_type` (equal/two/angle), `distance2`, `angle`, `flip`, and `edges` / `faces` / `features` | Chamfer dialog |
| `blend_insert` | `id`, `kind` (fillet/chamfer), the options above, `edges` / `faces` | Fillet / Chamfer made with the timeline marker rolled back (after a `roll`): later blends keep their edges (`fission180/ai/ops/blend_ops.py`) |
| `blend_edit` | `target`, `add_edges` / `add_faces` (selectors on the shape it is applied to), `set` {options} | double-click a Fillet / Chamfer in the timeline, pick more edges, change sizes; later blends keep their edges |
| `fillet_sets` | `id`, `kind` (fillet/chamfer), `tangent_chain`, `sets`: rows of `edges` / `faces` / `features` plus `radius`, `radius_type` (constant/chord/variable), `chord`, `start`, `end`, `points` [[position, radius]] (chamfer rows: `chamfer_type`, `distance`, `distance2`, `angle`, `flip`) | Fillet / Chamfer dialog with several selection sets ("+"), Chord Length, Variable, Tangent Chain off (`fission180/ai/ops/fillet2_ops.py`, `fission180/fillet_sets.py`) |
| `rule_fillet` | `id`, `radius`, `rule` (all/between), `faces` / `features` (step ids), `faces2` / `features2`, `rounds`, `fillets` | Fillet dialog, Type Rule Fillet |
| `full_round` | `id`, `faces` (one selector per full round, each picking its centre face) | Fillet dialog, Type Full Round Fillet |
| `blend_radius_expect` | `at` [x, y, z] (a corner of a 90 degree edge before the round), `radius`, `tol` | check: the radius of the round there (a Variable fillet's radius points) |
| `shell` | `id`, `faces` (faces to remove), `thickness`, `direction` (inside/outside) | Shell |
| `hole` | `id`, `sketch` (hole centres = its circles' centres), `diameter`, `depth` or `through_all`, `counterbore {diameter, depth}` or `countersink {diameter, angle}` | Hole |
| `emboss` | `id`, `sketch` (every closed area of it is a profile), `faces` (selector), `depth`, `effect` (emboss/deboss), `h`, `v`, `angle`, `tangent_chain` | Emboss dialog (`fission180/emboss.py`, details in `fission180/ai/ops/emboss_ops.py`) |
| `pattern_rect` | `id`, `features`, `direction`, `count`, `spacing`, optional second direction `direction2`, `count2`, `spacing2` | Rectangular Pattern |
| `pattern_circ` | `id`, `features`, `axis`, `count`, `angle` | Circular Pattern |
| `mirror` | `id`, `features`, `plane` | Mirror |
| `rectangular_pattern` | `id`, one of `features` (step ids) / `faces` (selector) / `body: true`, `direction` (X/Y/Z or `{"edge": sel}` / `{"face": sel}`), `quantity`, `distance`, `distribution` (extent/spacing), `direction_type` (one/symmetric), `direction2`, `quantity2`, `distance2`, `direction_type2`, `expressions` | Rectangular Pattern dialog (`fission180/ai/ops/pattern_ops.py`, `fission180/pattern.py`: the dialog's code). Bodies make new bodies; the model is then measured over every body |
| `circular_pattern` | `id`, what (as above), `axis` (X/Y/Z, edge or round face), `quantity`, `type` (full/angle/symmetric), `angle` | Circular Pattern dialog |
| `path_pattern` | `id`, what, `path` `{"sketch": id}` or `{"sketch": id, "edge": n}`, `quantity`, `distance`, `distribution`, `direction_type`, `orientation` (identical/path) | Pattern on Path dialog |
| `fusion_mirror` | `id`, what, `plane` (XY/XZ/YZ or `{"face": sel}`), `operation` (join/new_body, bodies) | Mirror dialog |
| `pattern_edit` | `target`, `set` {dialog field: value} | double-click a pattern in the timeline and change its fields |
| `edit` | `target`, `set` {option: value} or `constraint` + `value` | double-click a timeline item and change it |
| `check` | `expect` | measure the part at this point (before an edit, for example) |
| `sketch_polygon` | `sketch`, `center`, `point` (middle of an edge, or a corner), `sides`, `circumscribed`, `diameter`, `name` | Circumscribed / Inscribed Polygon in a sketch (fission180/ai/ops/sketch_ops.py) |
| `sketch_trim` | `sketch`, `points` (one Trim click each) | Trim (T) in a sketch |
| `extrude` + `bodies` | `"auto"` (every body in the extrusion's way) or a list of step ids (their bodies) | the Extrude dialog's "Bodies to Cut / Join / Intersect" row (`fission180/ai/ops/extrude_bodies_ops.py`) |
| `use_body` | `step` | the next sketches go into that step's body |
| `expect_bodies` | `bodies` {step id: {`volume`, `solids`}}, `used_up` [step ids], `followers` {step id: n}, `steps` {step id: times listed in the timeline} | check several bodies at this point |
| `reopen_check` | `bodies` (as above) | save, open the file as a second design, check the bodies there |
| `expect_move_refused` | `target`, `before` or `after`, `reason` | dragging a step before / after another in the timeline is refused (a multi-body extrude moves with its hidden steps; only a move before a body it changes exists is refused) |
| `history_off` / `history_on` | (none) | the design's menu: Do Not Capture Design History (every body one frozen step) / Capture Design History (`fission180/ai/ops/direct_ops.py`, `fission180/direct.py`) |
| `replace_face` | `id`, `faces` (selector), `of` (step: its body; default the current one), `tangent_chain`, `target` (a pick: XY/XZ/YZ, `{"face": sel, "of": id}`) | Replace Face (measured: that body) |
| `split_face` | `id`, `faces`, `of`, `tool` (a pick: plane, face, `{"body": id}`), `extend`, `split_type` (surface/vector/closest), `direction` (a pick: X/Y/Z, a face, an edge) | Split Face |
| `silhouette_split` | `id`, `body`, `direction` (a pick), `operation` (faces/body/shelled) | Silhouette Split (measured: the body and the new ones) |
| `align_bodies` | `id`, `from`, `to` (picks: `{"face" / "edge" / "vertex": sel, "of": id}`, planes, axes), `flip`, `turns` (0..3 Angle clicks) | Align with Objects: Bodies (measured: the moved body) |
| `modify_edit` | `target` (one of the four above), `set` {option: value or pick} | double-click it in the timeline and change it |
| `remove_bodies` | `steps` | Remove (a timeline step); measured from then on: the bodies still in the design |
| `components_from_bodies` | `id`, `bodies`, `label` | right-click a body > Create Components from Bodies (`fission180/ai/ops/component_ops.py`); measured from then on: that component, in design coordinates |
| `component_move` | `id`, `components`, `move_type` (free/translate/rotate), `dx` .. `rz`, `pivot`, `axis`, `angle`, `capture` | Move/Copy with Move Object Components (capture: a Move step in the timeline) |
| `component_paste` | `id`, `component`, `new` (Paste New), `dx`, `dy`, `dz` | Copy, Paste (a linked instance) or Paste New, then moved |
| `component_pattern` | `id`, `component`, `kind` (rectangular/circular), `axis` / `direction` / `direction2` (X/Y/Z), `quantity`, `quantity2`, `distance`, `distance2`, `angle`, `circular_type`, `distribution` | Pattern Type Components (measured: the component and its copies) |
| `measure_components` | `steps` | measure these components (a pattern: with its copies) from now on |
| `roll` + `before` | a step id | the history marker dropped right before that step (a component's step or its captured move) |
| `split_body` + `tools` | a list of tools (as `tool`) | Split Body with several splitting tools, one step |

| `sf_surface` | `id`, `kind` (extrude/revolve/sweep/loft/patch/ruled/offset/boundary_fill/thicken/trim/untrim/extend/stitch/unstitch/reverse_normal), `refs` / `refs2` / `refs3` (the dialog's boxes in order: `{"sketch", "at": [x, y]}` a sketch curve, chained; `{"sketch"}` all its curves; `{"plane"}`; `{"axis"}`; `{"step"}` that step's body; `{"step", "faces" / "edges": selector}`), `options` (the dialog's fields, `surface_core.KINDS`), `remove` [{`step`, `at`: [x, y, z]}] (Trim's pieces), `cells` [[x, y, z]] (Boundary Fill), `bodies` (Reverse Normal), `target` (a Join / Cut body) | the SURFACE tab's tools (`fission180/ai/ops/surface_ops.py`, `fission180/surface.py`: the dialogs' code). A surface result is measured by its area and faces (no volume) |
| `sf_surface_edit` | `target`, `set` {options} | double-click a surface step in the timeline and change its fields |
| `export_report_expect` | `format` (STEP/IGES/STL (Binary)/STL (ASCII)/3MF/OBJ/DXF), `target` (none = the whole design; [step ids] = their bodies; a component step; a sketch for DXF), `expect` {item key: count}, `unit`, `per_body`, `roundtrip` (default true) | what File > Export / Save As DXF says the file leaves out (`fission180/export_report.py`); with `roundtrip` the file is written and read back to prove it (`golden/export_checks.py`) |
| `import_report_expect` | `file` (open_box.stl / two_objects_inch.3mf / mixed.step / faces.igs / extras.dxf / extras.svg, made on the spot), `expect` {item key: count} | what Insert Mesh / Insert DXF / SVG / Open STEP say did not come in |
| `hide_bodies` | `bodies` [step ids] | test setup: the bodies hidden (the browser's eye icon) |
| `sketch_extras` | `target` (a sketch), `points` [[x, y]], `construction` [[x0, y0, x1, y1]] | test setup: points and construction lines added to a sketch |

Conventions:
- Sketch planes: the sketch normal is +Z for XY, **-Y for XZ** and +X for YZ (FreeCAD's origin).
  Sketch (x, y) map to (X, Y), (X, Z) and (Y, Z).
- Extrude `distance` goes along the sketch normal; `"flip": true` reverses it, for cuts too.
  A cut from a sketch on top of a part therefore needs `"flip": true`.
- Every feature is created with Refine on, because Fusion never leaves split seam faces.

### Sketch geometry

`rect [x0, y0, x1, y1]`, `center_rect [cx, cy, w, h]`, `circle [cx, cy, r]`,
`polyline [[x, y], ...]` (closed), `polygon {center, radius, sides, rotation}`,
`slot [x1, y1, x2, y2, width]`, `line [x0, y0, x1, y1]` (one open line),
`ellipse [cx, cy, major, minor]` (major along X), `spline_loop [[x, y], ...]` (a closed smooth
B-spline through the points; with `"fit": "centripetal"` the points are spaced by the square root of
their distances and shown as fit points, `ai/spline_fit.py`), `segments [...]` (a closed chain of `{"line": [x0, y0, x1, y1]}`,
`{"arc": [cx, cy, r, a0, a1]}` in degrees, `{"spline": [[x, y], ...], "tangents": [[tx, ty],
[tx, ty]]}` or `{"spline": [...], "fit": "centripetal"}`).

Give geometry a `name` to get Fusion-style dimensions you can `edit` later:
`<name>.width`, `<name>.height`, `<name>.x`, `<name>.y` for rectangles, and `<name>.diameter`,
`<name>.x`, `<name>.y` for circles.

### Selectors (which edges or faces a user would click)

Never use names like `Edge7`. Describe the geometry instead (full list in `fission180/ai/ops/selectors.py`):

```json
{"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}          // the 4 top edges
{"normal": [0, 0, 1], "count": 1}                                           // the top face
{"type": "line", "parallel": [0, 1, 0],
 "at": [{"axis": "x", "value": 5}, {"axis": "z", "value": 5}], "count": 1}  // one specific edge
```

Always give `count`: if a change makes the selector pick different geometry, the model fails
loudly instead of quietly testing something else.

Degenerated edges (a point kept as an edge where a revolved curve meets its axis, a sphere's
pole, a cone's tip) are never picked, not even by `"all": true`; an edge whose curve FreeCAD
cannot name ("undefined curve type") gets its type from points along it
(`fission180/edge_kind.py`).
