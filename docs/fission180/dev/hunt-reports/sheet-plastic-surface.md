# Hunt report: SHEET METAL, PLASTIC, SURFACE (2026-12-21)

Branch `hunt/sheet-plastic-surface`. Every bug below was seen first, then fixed. The checks are in
`Fission180Tests/headless/sheet_plastic_surface_hunt_check.py` (run by
`Fission180Tests/unit/test_sheet_plastic_surface_hunt_freecad.py`): the part is built with the same
code as the dialogs and compared with sizes worked out by hand. "Before" is what the same check
printed on `develop` at 42c91b20.

How it was hunted: about 600 calls of the three tabs' tools with odd shapes and values (zero, negative,
tiny, huge, points off the part, profiles that cross themselves), then edits of the steps underneath,
Undo, save and open again, each result measured (volume, area, box, valid).

## Fixed

### Sheet metal (commits 295cc039, ef5885b8)

1. **The AI could not set a rule's length to "Thickness*3"**, although its own help says it can, and
   "1/8 in" in a rule in inches became 3.175 *inches*. Cause: the general "a length may be a text"
   reader ran over the rule's fields too and turned them into millimetres. Before: "There is no
   parameter named 'Thickness'"; 3.175. The dialog was right all along. The same for plastic rules,
   where a plain number (millimetres, says the tool) also went into an inch rule unconverted.
2. **Changing a library rule the design does not use yet gave a different rule.** "Aluminum (mm)" with
   a new K factor became 1 mm thick instead of 1.5. (AI tool)
3. **False bend lines on the flat pattern.** A tray whose corner relief is Round, placed Tangent, showed
   12 bends instead of 4: eight of "10 degrees", small scraps of the bends left beside the reliefs. They
   were in the DXF too.
4. **A contour flange drawn across itself** made a broken solid and said Done. Now refused with the reason.
5. **A base flange from a whole sketch filled the holes drawn in it** (AI tool; clicking an area in the
   dialog was right). Before 2500 mm3, now 2185.84.
6. Bend radius 0 together with K factor 0: the flat pattern said "Standard_ConstructionError". It now
   says which value to change.

### Plastic (commit e5b11185)

7. **A Rest in a closed hollow box**: over a side wall its walls ran up through the whole box (the lid's
   underside was taken for the outer skin); a drafted Rest stuck 0.01 mm out of the lid.
8. **A Lip And Groove as wide as the other half's wall, or deeper than that half, cut the lid's rim off**
   and said Done (the lid went from 7872 to 5720 mm3). Now refused, also when an existing lip is edited.
9. **A step that fails in another body said nothing.** Shell, Draft, Scale, Lip and Snap Fit can change
   several bodies. When one of the other bodies could no longer be changed (the lid made lower than its
   groove), that body silently kept its old shape. The timeline now shows the error on the step, and Undo
   clears it. (`timeline_ops`, `modify_bodies`)
10. Boss: the refusal of a root radius showed "15StdFail_NotDone BRep_API: command not done".

### Surface (commits 34d602a6, 54e040e9, 3685b40c)

11. **Extend (Perpendicular) and Ruled at inside corners**: the new faces ran through each other. An open
    30 x 20 box extended 5 mm inwards measured 1500 mm2 instead of 1400. A distance with nothing left
    between two corners is now refused.
12. **Ruled at an angle with Mitered Corners left every corner open** (500 mm2 instead of 570.71).
13. **Sweep, surface Sweep and Pipe round a bend tighter than the profile is wide** came out inside out: a
    5 mm round on a 3 mm bend gave a solid of **-740 mm3** and "Done". Now refused, with the bend's radius
    and how far the profile reaches. Pipe also says the largest size that fits. (Outside my area: solid
    Sweep and Pipe.) Solid sweeps and pipes in older designs are still rebuilt as they were; an older
    *surface* sweep with such a bend shows the error when it is rebuilt.
14. Surface Fillet, Chamfer and Thicken refusals without OpenCASCADE's own words.

15. **Corner Closure, Overlap, on a notched corner could not be laid flat** ("overlaps itself"): the floor
    ran on under the other flange's bend, a lump of extra metal. The golden model
    `sheetmetal_smm_corner_closure_overlap` had that wrong volume as its expected value (9075.1416,
    "measured"). It is changed to the value worked out by hand: 9072.5473, and 20 faces instead of 21.
16. **A gap of 0** (Corner Closure, or a rule's Miter Gap) let the two walls grow together: the flat of an
    overlapped corner came out a sheet thickness too long on one wall, and a tray with Round reliefs was
    refused. Zero now leaves 0.001 mm.
17. **Trim with a whole sketch drawn in the surface's own body** said the tool does not cut the surface (AI
    tool; a clicked sketch curve was right).
18. **AI edits: "Largest distance that fits here: 0.99 mm"** named a value that was refused as well, when a
    later step broke. Such an edit now gives only the reason. (Outside my area.)

## Closed on 2026-12-23

- **A sweep made too tight by a later edit** of its path: already gone, the timeline shows the step in yellow
  with the reason (`sweep.folded`).
- **Stitch over a gap one can see**: the gap gets a narrow face, so the solid is really closed (6300 mm3 for a
  lid 0.5 above its box; it was 6100). Older Stitch steps keep their shape. Check: `reports_closed_check`
  `stitch_over_a_gap`.
- **Unstitch of a whole solid** could not be finished since the new warning about a cut that takes the whole body: it
  took the six surfaces for nothing. Met on the way; check: scenario `surface_stitch`.
- **"step None (sf_flange_edit) failed"**: the refusal names the step that was edited.

## Left, and why

- Corner Closure and Tear relief that overlap on the flat: sheet metal is with another helper (next/sheet-metal).
- Offset and Thicken of an extruded closed outline go inwards for a positive distance: left on purpose. Fusion
  users report that the side a surface faces depends on how its sketch was drawn (Autodesk forum), and its
  answer is the Reverse Normal command, which is here too. Turning ours round would flip saved designs.

## Not reproduced

Nothing was reported in this area beforehand. These were tried and found right: every datum, position,
width and relief of an edge flange; hems; Bend on slanted and edge lines; Join by Bend; Unfold, a cut,
Refold; DXF outlines closed and the right size; all three tabs' main tools on a moved body; a rule's
thickness changed; save and open again.

## Tests run

On the branch with `origin/develop` merged (e7c13d14):

- hunt checks: 76 OK, 0 BAD
- golden: 719 pass, 1 error, 2 xfail. The error is `export_report_imports` (tetra_micron.3mf: got {}, expected
  {'unit': 1}), mesh import, not touched here; checked on plain `develop` de2c1950: the same error
- headless: 1102 calls, 0 failed; agent 81 checks, rebuild 178, recognize 71 parts: 0 failed. "docs summary: 259
  items, 6 failed": get_sketch, sketch_constraint, sketch_dimension, set_parameter, cam_post and sketches.md
  show answers other hunters changed; the parent records and generates those pages again
- 19 scenarios (sheet metal, plastic, surface, sweep, pipe, AI workspaces): all passed

Earlier on the branch:

- 39 sheet metal and flat pattern scenarios (ef5885b8), 21 plastic (e5b11185), 25 surface / sweep / pipe
  (ef5885b8): all passed. 5 Rest scenarios after the last Rest change: all passed.
- unit, on a30bdd44: "Ran 6741 tests in 2009.187s, FAILED (failures=1, skipped=16)". The failure,
  `test_ai_docs_review...test_boilerplate_does_not_fill_the_results`, was on `develop` too and passes
  since the last merge. The whole unit suite was not run again after that merge.
- golden, on a30bdd44: 719 pass, 1 fail: `plastic_rest_cylinder`, my own Rest fix; put right in the
  commit "Rest on a round part".

## Change list

- Flat patterns no longer show extra 10 degree bend lines beside Tangent corner reliefs.
- A box corner closed with Overlap can be laid flat, and a corner gap of 0 gives a correct flat pattern.
- A contour flange that would run into itself is refused with the reason.
- A Rest in a closed box stays where it belongs: it no longer fills the box or pokes through the lid.
- A Lip and Groove that would cut the lid's rim off is refused with the reason.
- When a Shell, Draft, Scale, Lip or Snap Fit stops working in one of several bodies, the timeline says so.
- Extend and Ruled make clean corners, inside and mitred.
- Sweep and Pipe refuse a bend tighter than the profile is wide, instead of making a broken body.
- Boss, Thicken and surface Fillet / Chamfer explain a refusal in plain words.
- The AI can set a sheet metal or plastic rule to "Thickness * 3" or "1/8 in", keeps the holes of a plate
  drawn as one sketch, trims a surface with a sketch in the same body, and no longer suggests a "largest
  value that fits" that does not fit.
