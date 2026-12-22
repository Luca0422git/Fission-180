# Long timelines rebuild many times faster: the patch, and the proof (parity round, 2026-12-22)

Branch `parity/timeline`. **The C++ change is not applied on any branch**: it is the file
[`../patches/29-no-identity-location.patch`](../patches/29-no-identity-location.patch) (two functions
of FreeCAD's Part module and row 29 of `core-patches.md`). To take it into a branch that gets a full build:

```
git apply docs/fission180/dev/patches/29-no-identity-location.patch
```

## Next

1. A full build with the patch (it changes `Part`, so a patch release cannot carry it), then the normal
   tests on that build.
2. The boxes that still take only a number (`parameters-and-speed.md`, "Not done").
3. Three checks that fail on `develop` ("Found on the way").

## What it does

Every step moves its base into its own place and back. At the origin that is no move at all, but
OpenCASCADE writes an entry for it on every face, and those entries never cancel. After 90 steps each
face carried a list of well over a hundred, and every look at a face walked through it. The patch gives "no move"
as an empty place in `Feature::getLocation()` and `TopoShape::setTransform()`. A real move is untouched.

| Real compiled patch, 90 steps | without | with |
|---|---|---|
| building it | 8.5 s | 1.9 s |
| a change at the start | 5.2 s | 1.17 s |
| a change in the middle | 3.8 s | 0.75 s |
| a change at the end | 0.28 s | 0.03 s |
| memory | 254 MB | 212 MB |

| With | build | start | middle | end |
|---|---|---|---|---|
| 150 steps, compiled patch | 3.5 s | 2.4 s | 1.7 s | 0.08 s |
| 150 steps, without (stock app, measured earlier) | 31 s | 30-34 s | | |
| 400 steps, compiled patch | 20 s | 18-19 s | 14 s | 0.12 s |
| 400 steps, without | not built after 10 minutes | | | |

One or two runs each on a shared machine: times move by about 15 %.

## Is anything relying on the entry?

Read: every caller of both functions.

- `getLocation()`: 16 PartDesign features; all only invert it or take its transformation. Fine when empty.
- `setTransform()`: `Feature::onChanged` (compares matrices), `PropertyPartShape`, `makeRuledSurface`, Fillet,
  Chamfer, Draft, patterns, and `Placement =` in Python. Fine.
- STEP with instances (`ImportOCAF`, `ExportOCAF2`), the display's shape comparison (`isPartner`, which
  ignores the place) and the shape cache: they ask for "identity" before they read, or do not look.

**One thing changes**, seen with 23 special cases (Links, link arrays, App::Part, moved bodies, STEP, BREP):
a shape moved and put back is *the same* shape again (`isSame`, equal hash). So a compound holding one shape
twice at exactly the same place lists it once (1 solid, 6 faces; was 2 and 12; the volume counts it
twice either way). No design, golden model or test here does that.

## Comparison: the same app with and without

The Part module was compiled from this source against the FreeCAD 1.1.4 test app, once without and once with the
patch. No build on GitHub or the server was started.

| | without | with the patch |
|---|---|---|
| golden models | 726 pass, 2 expected failures | the same |
| 728 models, 11,600 objects: size, counts, state, place | | the same to 1e-9 |
| element names | differ in 8-10 models from run to run | 9-10 models; **one** is due to the patch |
| files saved by one, opened by the other, both ways (23,200 objects) | | the same |
| 207 unit modules that start FreeCAD | 4 checks fail | the same 4 |
| headless AI tools (1,137 calls), docs, agent, rebuild | 37 lines fail | the same 37 |
| simulation (256 + 228 checks) | not run | 0 fail |
| 185 GUI scenarios (timeline, assembly, link, pattern, picks...) | not run | all pass |

For the unit modules "without" means the three modules that failed, run again; the others passed with the
patch and were not repeated.

The one model: `extrude_taper_holes_ring_widening`, where one corner and one edge take another of their
possible names. A chamfer on each of its 6 edges came out the same with and without, on opening,
rebuilding and after a 10 % change of length, both ways.

What this does not prove:

- The test module differs from a real build: core patch 25 is left out of it (it changes the layout of a class
  the ready-made PartDesign module uses, and that crashed, with or without this patch), and only Part was
  compiled. A real build compiles both together.
- Windows was not tried. Nothing in the patch depends on the system.

## What is slow now

A change at the start of 400 steps (19 s, 212 steps computed again):

| Part | Share | Whose |
|---|---|---|
| joining and cutting solids | about 45 % | OpenCASCADE |
| merging faces after each step (Refine) | about 33 % | FreeCAD, C++ |
| remembering picks (`picks.py`, `refind.py`, `lineage.py`) | about 19 % | ours |

The first two are real work on a part that grows; no single call stands out any more. The next gain there would be
to refine only the faces a step touched: a bigger C++ change, not tried.

Assembly of 101 components (2,061 objects), AI tools. A change takes 0.3-1 s, all copies of a
component (100) 0.25 s of it, and only when the component itself changed.

Fixed here, all ours:

| | before | now |
|---|---|---|
| Design Advice on 101 bodies, 100 of them alike | 6.3 s | 0.33 s |
| get_design | 0.62 s | 0.31 s |
| inspect_design | 1.1 s | 0.5-0.6 s |
| reading names back to their sketch (300 steps, of 11.6 s) | 0.44 s | 0.19 s |

- Design Advice measures one of several equal bodies and moves its readings to the others
  (`plastic_advice.measure_like`); a turned one is measured itself.
- "Which bodies did a step use up" was asked of the whole design once per component; now once.
- The names of one recompute share all but their newest part; that is read once (`lineage.Tails`). The answers are
  the same for 15,000 names.

Left: `model_parameters` is read in full before and after every AI change (0.2-0.35 s of a change), and
`refind.neighbours` (0.8 s of the 19).

## Found on the way

- **Fixed: mine, from bc4100287f.** A sketch that had lost its face and got a new one from anywhere but
  Redefine Sketch Plane stayed loose, with its warning. It goes on the new face now; a face taken away altogether
  clears the warning (`sketch_kept.picked`).
- **The failures in the table** (4 checks, 37 lines) were on `develop` (f314a62aae) too, for the same reasons. The
  newer `develop` merged here has fixed them.
- **Failing on the newer `develop` too**, not touched: two headless `inspect_design` calls (`'Part.Solid' object has
  no attribute 'ancestorsOfShape'`) and one rebuild check (the forged lever's base).

## Tests run after the last merge of `develop`

On the stock test app, without the patch: 391 unit tests OK; headless AI tools 1,204 calls with the 2 failures above, docs and agent
0 failed, rebuild 1 failed (above), recognize 0 failed; six scenarios passed (params_text, params_more_boxes,
timeline_undo_hunt, plastic2_advice, combine_used_up_browser, gaps_picks_kept). The comparison with and without the
patch was made **before** that merge and not repeated. The patch file still applies.
