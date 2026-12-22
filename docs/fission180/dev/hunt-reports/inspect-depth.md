# Parity report: INSPECT IN DEPTH (2026-12-22)

Branch `parity/loft-surface` (second list; the first is `loft-surface.md`).

## Next

1. [x] Measure
2. [x] Properties and Center of Mass
3. [x] Interference
4. [x] Section Analysis
5. [x] Curvature Comb, Zebra, Draft, Curvature Map, Accessibility, Minimum Radius, Isocurve
6. [x] Display Component Colors
7. [x] Patch: Curvature with a Tangency Weight, ready for the next full build
8. [x] The suites (see Tests run)

## Differences, by how often a person meets them

1. **Measure gave a wrong number for a whole body or component in a component that was moved.** It measured
   the body where it was modelled: 0.000 instead of 101.562 mm in the first check. Fixed.
2. A section made on a component's plane stayed behind when the component moved. Fixed.
3. A mesh body could not be measured at all, was not cut by Section Analysis, and had no Properties. Fixed.
4. Interference and Center of Mass took no component from the browser. Fixed.
5. A round face's outline was called Perimeter; Fusion says Loop Length. Fixed.
6. Curvature combs on two bodies each had their own scale. Fixed.
7. In rare positions the shortest distance was too long. Fixed.

## Built

- **Measure, mesh bodies.** A click takes the nearest corner of the mesh; the Body filter the whole mesh
  (Volume when it is closed, Area, distance to anything). Source: Autodesk forum, "Using the measuring tool
  with meshes" (points on meshes).
  Big meshes too: a ball of 204,160 triangles to a block, a line, a point or another such ball took under
  1 s each on this busy machine (the first version took 52 s). A thing inside a closed mesh is 0 away. Check:
  `measure_big_meshes`; 224 random pairs of small meshes and shapes against OpenCASCADE: none longer.
- **Measure, surface bodies** can be measured whole (Area).
- **Measure, Center to Center / Axis to Axis** beside the shortest Distance, for two round things.
- **Section Analysis cuts mesh bodies**: cut faces and hatch on a closed mesh, hollows stay open. Source:
  Autodesk help, "Shell a mesh body".
- **Interference and Center of Mass take components** clicked in the browser. Source: Autodesk help, "Detect
  interferences and coincident faces" (bodies or components).
- **Properties of a mesh body** (its row > Properties): Area, Density, Mass, Volume, Material, centre, moments,
  and Mesh Analysis: Closed, Oriented, Positive Volume. Source: Autodesk help, "Mesh properties reference".
- **AI: Measure between bodies**: `{"body": id}` alone, or with a face, edge or vertex of that body. Before, it
  could only measure on the current body.
- **Patch, Curvature with a Tangency Weight**: the weight now keeps the bend of the faces round the patch, not
  only their direction: 1.4 % off at weight 0.25, under 0.3 % from 0.4 to 2. Before this, 3 to 12 % off.

## Fixed

1. Measure, whole bodies and components in moved components (`measure.entity`). Check: `inspect_depth_check`
   `measure_moved`, scenario `inspect_depth_moved` A.
2. Measure, shortest distance: OpenCASCADE's answer was too long for 2 of 3,202 random pairs (1.404 instead of
   0.116, and 13.4111 instead of 13.4099). Measure now looks a second time from other starting points. Two
   further runs, 2,236 pairs, found none too long. A measurement takes about 0.04 s, the slowest 0.9 s.
   Check: `measure_shortest`.
3. Section Analysis follows its plane's component, also when a joint moves it without a recompute. So do the
   pull directions of Draft and Accessibility, and the pictures of all surface analyses. Checks:
   `section_numbers`, `draft_and_access`, scenario E.
4. Curvature combs and isocurve combs: one scale for all bodies (rounds of r 5 and r 50 now show 10 to 1; both
   looked wrong before: the flatter one was ten times taller). Check: `comb_numbers`.
5. Measure's "Perimeter" row is "Loop Length" (Autodesk's Measure reference).

## Closed already (checked against separate numbers, nothing wrong)

- Properties: mass, centre and moments at the centre and at the origin against textbook formulas, one and two
  bodies, in nested moved and turned components.
- Center of Mass, also after its component moves.
- Interference: 60 of 5 x 4 x 3, the same place 1000, touching faces, a touching edge; and random pairs of
  awkward shapes against random points. 40 bodies with touching faces: 10.6 s.
- Section Analysis: discs of a ball at three offsets, tilts and flips; what stays; hatch all over the cut. Cut
  areas added up over seven awkward shapes give their volume within 1 %.
- Draft of a cone, Accessibility of a table, Curvature Map of a torus (every point), Minimum Radius of a hole,
  an inner round and a sharp corner, teeth on an ellipse, isocurves on ball, cone, torus, cylinder and plate.
- All of them saved and opened again: the same values, picks and results.
- Component colours stay when another component is deleted (fixed earlier).
- A plate with 288 holes: measuring took up to 0.8 s, a tilted section with hatch 1.2 s.

## Not done / not confirmed

- Autodesk's pages are blocked by the network settings here; I had search excerpts only.
- **Fission 180's own choices:** the Center to Center and Axis to Axis rows; that a mesh click takes the nearest
  corner; that an open mesh gets no cut faces; that bodies inside one picked component are compared too.
- Properties counts a mesh only when the mesh itself is selected. For a component or the whole design, mesh
  bodies are left out of the mass, as before. I found no source for what Fusion does.
- A mesh body has no Physical Material here, so its mass is worked out as the default material (Steel).
- Two big meshes that lie beside each other everywhere (a ball just inside another) are refused with the reason
  and a way round it: pick a corner.
- **Found out later the same day: with core patch 14 OpenCASCADE still does not reach the curvature; it is
  measured and refused now (`core-patches-round.md`).** It said here: curvature patches need the next full build (core patch 14). The check `patch_curvature_with_a_weight` tests
  the command itself as soon as FreeCAD has the patch; today it only confirms that the command says so. The
  weight's own rule is tested now, on a cap of a ball.
- With Curvature and a weight under 0.25 the bend is less exact: about 4 % off at 0.17, 30 % at 0.1.
- Section views in drawings were not looked at again: they are their own command with their own checks.
- **For the parent:** the AI's Measure has new text, so `tools/fission180/make_ai_docs.py` must run after the
  merge (two tests in `test_ai_docs_contract` stay red until then), and
  `tools/fission180/parity.py` for the checklist (one test in `test_parity`). Its answer now says `loop_length_mm`
  where it said `perimeter_mm`.
- Zebra was checked for following its body, not for the look of its stripes against Fusion.

## Tests run

On c618022b, with `origin/develop` f314a62a merged in (343 commits; conflicts in `ai/ops/inspect_ops.py` and
`Fission180Tests/docs/tool_results.json`):

- golden: "golden summary: {'pass': 726, 'xfail': 2}" (the two expected failures are old ones)
- `inspect_depth_check`: "inspect depth done 139", none bad
- 22 scenarios of INSPECT, Loft and Patch: "all passed". Before the merge all 42 that use INSPECT passed.
- unit: "Ran 7497 tests in 1249 s", 8 failures, none from this branch's code:
  - `test_ai_docs_contract` (2) and `test_parity` (1): generated files, made by the parent after the merge.
  - `test_exchange_formats` (2), `test_left_geometry` (1), `test_advice_readings` (1): **plain `develop` fails
    the same four, in the same way.** `test_advice_readings` only counts 32 checks where it expects 26.
  - `test_mechanism` (1): a move took 67 ms, allowed 60, while three suites ran at once. Passes by itself.
- headless: "1137 calls, 3 failed", "docs summary: 271 items, 27 failed", "agent summary: 212 checks, 5 failed",
  rebuild, rebuild-mcp and recognize 0 failed. **Plain `develop` has every one of these failures**, and one more
  (the tool list's example, recorded again here). Most docs failures are recorded answers that are out of date;
  `sketch_autoconstrain` and the agent's plane on a sketched line look like real ones.

## Change list

- Measure gives the right distance for bodies and components that were moved.
- Measure works on mesh bodies: click a corner, or measure the whole mesh.
- Measure shows the distance between the centres of two holes, circles or balls.
- Measure finds the shortest distance in a few positions where it was too long.
- Section Analysis cuts mesh bodies too, and moves along with its component.
- Zebra, Draft and the other analyses move along when a joint moves their part.
- Interference and Center of Mass: click whole components in the browser.
- Properties of a mesh body: volume, mass, and whether it is closed.
- Curvature combs on several bodies can be compared.
- The AI can measure the gap between two bodies.
