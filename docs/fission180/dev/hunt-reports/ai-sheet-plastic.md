# Report: ai-sheet-plastic (branch parity/ai-sheet-plastic)

I was the AI app: six parts built through `fission180-cli mcp --headless` (a real MCP session over stdin /
stdout) with nothing but the connector's own words (instructions, tools/list, docs tools). Then the causes
were fixed in the sheet metal and plastic tools and in the features, and the six were built again.

## Next

The first list is done (below). Second list from the parent (2026-12-22, 07:51), in this order:

1. [x] interference / check_design say where bodies overlap; set_sketch_dimension takes several dimensions with one rebuild;
   plan_approach's sheet metal and plastic routes. (`parity/ai-solid` is merged in: it changed approach_core.py too.)
2. [x] a hole countersunk from both sides in the DXF; corner reliefs at 1.9 s; a worked hole that runs into its wall's edge.
3. Manufacture and Simulation by the same method: its own report, `ai-cam-sim.md`.

## The six parts, before and after

"Failed" are refused calls. "Wrong, said fine" are results that were not what was asked while the answer said
Done and check_design said OK. "Open" are things I had to find out with extra calls or by hand because the
answer did not say them. Seconds are the server's own time, headless, on the sandbox.

| Part | Calls | Failed | Wrong, said fine | Open | Seconds |
|---|---|---|---|---|---|
| Bracket with hems and countersunk holes | 31 -> 15 | 4 -> 0 | 3 -> 0 | 4 -> 0 | 5.0 -> 2.2 |
| U-channel cut across its bends | 16 -> 13 | 1 -> 0 | 1 -> 0 | 2 -> 0 | 4.6 -> 4.0 |
| Chassis and lid, two DXF files | 41 -> 28 | 2 -> 0 | 0 -> 0 | 2 -> 1 | 55.6 -> 29.5 |
| Snap-fit battery box | 20 -> 14 | 0 -> 0 | 3 -> 0 | 3 -> 0 | 3.4 -> 3.2 |
| Raspberry Pi case | 44 -> 28 | 3 -> 0 | 3 -> 0 | 3 -> 0 | 23.3 -> 15.1 |
| Knob with a web and draft | 19 -> 17 | 1 -> 0 | 1 -> 0 | 1 -> 0 | 5.8 -> 5.7 |
| **All** | **171 -> 115** | **11 -> 0** | **11 -> 0** | **15 -> 1** | **97.7 -> 59.7** |

How to read it honestly: the second run is a script of the first one's working calls, made by someone who had made the
parts before, so it has no looking around and no wrong guesses. Of the 11 failed calls of the first run, 8 were
argument names I guessed wrong (query_geometry twice, render, undo, a pattern, extrude, a sketch dimension, one deliberate probe)
and 2 were tries I made to see the answer (a hem on an edge that was gone, a web turned the wrong way): knowing better
removes those, not my fixes. One was real: `lip` with the whole rim. Part of the saved calls and seconds is the same (in the
chassis 4 of the 8 lid dimension changes, 3 s each). The first lid overlaps the box in both runs (its bend is rounder than the box's
corner: my geometry) and the check found it both times. The columns that measure the fixes are "Wrong, said fine" and "Open";
of the seconds, the flat pattern (6.3 -> 2.3).

What went wrong in the first run, part by part:

- **Bracket**: an M4 hole "for a countersunk screw, head pocket sized for it" came out as a plain 4.5 mm hole; a
  7 mm countersink over a 4.5 mm hole was cut 7 mm wide in the DXF; get_step said bend radius 1 mm for a 1.5 mm
  bend. Open: which side a hem curls to, what 60 mm of height is measured to, that the countersink was deeper
  than the sheet, what the DXF really cuts.
- **U-channel**: "5 bends" for two bends interrupted by cut-outs. Open: where the bends lie after Unfold (what a
  cut across them is drawn from); how many strokes "5 bends" are.
- **Chassis and lid**: nothing wrong; a flat pattern took 6.3 s. Open: whether 40 mm of height is inside or outside; where the overlap is (still open: a shared tool).
- **Battery box**: the snap hooks overlapped the box by 2.6 mm3 (their base fillet ran into the wall); the lid
  stayed Steel, with default sizes, though the design had the ABS rule; Design Advice checked the box only. Open:
  which body got hooks and which grooves, in what size, and why the bodies overlap.
- **Raspberry Pi case**: after `lip` on the base, the base was the active body, so the lid's rib sketch and ribs
  went into the base, through the lid; made in the lid, the ribs stopped 6 mm short of both walls in spite of
  "extend"; the lid had no rule here either. Open: which half got which side of the bosses and their sizes, which
  outline a lip runs along, which body is worked on.
- **Knob**: the three spokes stopped short of the drafted skirt, up to 0.13 mm at their lower end: a hairline gap in
  the part. Only Design Advice's "Knife edge: 2 deg" and "Too thin: -0.09 mm" gave it away.

## Fixed

Features (also for a person in the window):

1. **A Web or Rib now reaches a drafted or sloping wall over its whole depth** (`rib.py`). It stopped where the wall is
   nearest, and probed at 2 % of three times the part's size, so in a lid 2 mm deep Extend did nothing. A rib on
   a round hub had the same hairline gap at its two sides. Older designs get the missing sliver when rebuilt.
2. **Flat pattern: countersinks, counterbores and pockets stay what they are** (`sheetmetal_unfold.py`). Every hole was
   made as wide as it is on the stationary side. A pocket in the underside was refused, or its thickness taken
   for the sheet's.
3. **DXF: only what goes through the sheet is on the cutting layers**; mouths and pockets are on
   FEATURE_PROFILES_UP / FEATURE_PROFILES_DOWN, written only when needed.
4. **Flat pattern nearly three times faster** (6.3 s to 2.3 s for the chassis): making one unfolded the part three times.
5. **A Flange shows the rule's values while an override is off** (Bend Radius, reliefs), also after the rule changes.
6. **A Snap Fit's base fillet no longer runs into the wall** the catch goes into, nor into a panel's slot.

AI tools:

7. **edit_step bend_radius on a flange** said Done and changed nothing. A value given for an override now ticks its box. On
   a Bend and a rope Hem the same name works; on other hems it is refused with what that type takes, as are values
   the type does not use when the hem is made.
8. **lip: `rim` inner or outer** picks the whole outline in one word, `face` says which rim when it is not the one where the
   halves meet. (With round corners it took five selectors.)
9. **lip and snap_fit leave the active body active.**
10. **plastic_rule: `component`** (a component, "design" or "all"); by default the active component, as in Fusion's dialog.
    Before, always the root. It says who still has no rule; Boss, Snap Fit, Lip and design_advice say it too.
11. **hole with fastener and fastener_head** and no hole_type takes the type of that screw's head. In sheet metal
    it says when a countersink is deeper than the sheet, and the largest that is not.
12. **Answers say what was made**: a flange its rule, bend radius and wall height inside and outside; a hem its side; Unfold
    where each bend's strip lies; a flat pattern its fold lines ("5 bends on 2 fold lines") and openings;
    a DXF what is not cut; boss, snap fit and lip which body got what, in what size, and the step's own warnings.
13. get_step on a flange or hem lists only what its choices use.

Checks: `Fission180Tests/headless/ai_sheet_plastic_check.py` (56, numbers by hand; run by
`unit/test_ai_sheet_plastic_freecad.py`). On develop 50 of them were BAD.

## Decided (Fusion not confirmed)

- What Fusion writes into a flat pattern's DXF for a countersink: I found only an Inventor thread
  (forums.autodesk.com/t5/inventor-forum/wrong-countersink-hole-diameter-in-dxf-export/td-p/6370233), where people want the small
  diameter. The layer names follow Inventor's feature profiles. A shop wants the small hole, so that is on the cutting layer.
- Where Fusion puts a snap fit's base fillet beside a wall: not found. Two bodies that overlap are wrong either way.
- Whether a component inside a design takes over its plastic rule in Fusion: not documented; Fission keeps saying no.

## Wishes for the shared parts (not touched)

- "is not a known argument" could name the nearest one more often: `name` -> constraint, `faces` / `kind` -> select / element,
  `axis1` -> direction; `undo {"steps": 4}`.
- **Recipe plastic-enclosure** (docs/ai, generated, so left alone): `{"rim": "inner"}` instead of its four selectors, and
  `plastic_rule` with `"component": "all"`.
- The tools' lengths each repeat "A text with its unit is taken too...": tools/list is 470 KB.

## Not done, not confirmed

- A plain Lip still takes 2 to 3 s.

## The second list (2026-12-22)

- **Where bodies overlap**: `interference` and `check_design` give each overlap's box and the nearest named faces of both bodies.
- **Several dimensions in one call**: `set_sketch_dimension` with `set: [...]`, one rebuild; if one is refused, none is changed.
- **plan_approach**, sheet metal and plastic: names hem, hole, cuts across bends (unfold / refold), the lid as a component of its
  own, the second half of a case, plastic_rule for all components, and the DXF route only when the request is about the open design.
- **DXF, hole countersunk from both sides**: cut at its narrowest place inside the sheet; each mouth on the layer of its own side.
- **DXF, worked hole over the edge of its wall**: laid flat with the wall it belongs to.
- **Corner reliefs** made once for corners that are alike: 1.9 s to about 1 s.
- **hole** says so when its point does not lie on the picked face; a countersink in an existing hole faces the side it is asked from.
- **emboss** takes the texts that belong to a sketch along (it left them out and said Done), and a text's own id.

## For the parent

- `docs/ai` must be generated again (tools design_advice, hem, lip, plastic_rule, interference, set_sketch_dimension, emboss and two parity pages changed, and the
  recorded answers of the sheet metal and plastic tools).

## Tests run

- golden, on the final code: "golden summary: {'pass': 720, 'xfail': 2}" (the two known gaps)
- unit tests that need FreeCAD (sheet / plastic / surface hunt, Design Advice, inch rules, AI units), final code: "Ran 8 tests, OK"
- "ai sheet plastic check done 56", none BAD
- "headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing"; "agent summary: 81 checks, 0 failed"; "rebuild summary: 6
  parts, 178 checks, 0 failed"; "rebuild-mcp summary: 15 checks, 0 failed"; "recognize summary: 71 parts, 0 failed". Run before the last two
  small changes (the snap fit's trimmed fillet, the words "1 bends"), not again after them.
- "docs summary: 259 items, 10 failed": 9 are recorded answers that now say more (the parent records them again), 1 was the recipe's
  "1 bends", put back since; not run again.
- 68 window scenarios of sheet metal, flat pattern, plastic, rib, web and hole. 67 passed at once; plastic2_snap_options failed twice (my
  trimmed fillet's first version made the lid's box too big), was fixed, and passes: "plastic2_snap_options: PASS (101 checks)", with
  plastic2_snap, plastic2_qa, plastic_qa_tools and journey_plastic run again on the fix.
- unit, the AI, sheet metal, flat pattern, plastic and ribbon files: "Ran 418 tests, FAILED (failures=4, skipped=10)": the 4 are
  test_ai_docs_contract, docs/ai out of date until the parent generates it. The whole unit suite was not run.
- `origin/develop` had nothing new to merge.

- Second list: "ai sheet plastic check done 76", none BAD; the wide suites on the final code are in `ai-cam-sim.md`.

## Change list

- Webs and ribs reach drafted walls and round hubs without a hairline gap, and Extend works in shallow parts.
- Flat patterns keep countersinks, counterbores and pockets; before, such a hole was as wide as its mouth.
- The DXF for the laser cuts a countersunk hole at its narrow size; the mouth is on a layer of its own.
- Creating a flat pattern is up to nearly three times faster.
- A flange shows the bend radius and reliefs it is really made with.
- A snap fit's hooks no longer run into the wall beside them.
- AI: changing a flange's or hem's bend radius works, instead of saying Done and doing nothing.
- AI: a lip needs one word (inner or outer) instead of a list of edges, and the part you work on stays the active one.
- AI: plastic rules can be given to the lid too, or to every component at once; Design Advice names what it left out.
- AI: a hole for a countersunk screw is countersunk, and it says when the sheet is too thin for it.
- AI: answers say what was made: wall heights, where the bends lie, which half got which part of a boss, snap fit or lip.
- AI: when two bodies overlap, the answer says where.
- AI: several sketch dimensions can be changed in one go, with one rebuild.
- AI: better plans for sheet metal and plastic parts (hems, cut-outs across bends, lids, second halves).
- The DXF of a flat pattern is right for holes countersunk from both sides and for holes at the edge of a wall.
- Corner reliefs of a sheet metal tray are made about twice as fast.
- AI: embossing a sketch with a text in it embosses the text too.
