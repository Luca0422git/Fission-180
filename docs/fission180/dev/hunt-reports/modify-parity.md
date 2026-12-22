# Parity report: modify-parity (branch `parity/modify`, 2026-12-22)

## Next

Done: G-19, G-18, G-49, G-45, G-25, G-26, G-46, G-48.
G-64, Delete Face on one wall. `origin/develop` had nothing new to merge. The whole list is done; what is open
stands under "Not done, not confirmed".

## Built

1. **Arrows snap (G-19) and a pulled face goes level with a clicked one (G-18).** `drag_snap.py`,
   `drag_snap_core.py`. Try: a plate with a tower, Q, the plate's top, drag the arrow onto the tower's
   top edge: exactly 30 mm, the edge turns blue. Or drag a little and click the tower's top.
   The same arrow behaviour in Extrude, Offset Face, Shell and Offset Plane; Ctrl lets the arrow go
   free. Checks: scenario `arrow_snap` (81), unit `test_drag_snap_core`.
2. **Primitives snap to middles of edges and to points off the plane (G-49)**: Box, Cylinder, Sphere,
   Torus, Coil, Gear. Try: Box on the XY plane, hover over a corner of a part above it: the box starts
   straight under it, a thin line shows from where. Checks: scenario `primitives_snap_middles` (20),
   `modify_parity_check.py` case placing.
3. **Full Round Fillet beyond a straight rib (G-45)**: `full_round.py`. Try: Fillet, Type Full Round
   Fillet, click the top of a curved rib, of a drafted wall, or the rim of a disc. Checks:
   `modify_parity_check.py` cases round, round_holes, round_refused, round_old (54, volumes by hand),
   scenario `fillet_full_round_curved` (22).
4. **Formulas in a Variable fillet (G-25)**: Start and End Radius, each point's radius and position.
   Listed in Change Parameters ("Set 1 Point 1 Radius"), so the AI can set them too. Checks: scenario
   `fillet_variable_formulas` (23), `modify_parity_check.py` case variable (13).
5. **All screw types in the clearance tables (G-26)**: button, low, pan, slotted pan, cheese, hex flange
   and countersunk machine screws, ISO and ASME. Checks: `test_hole_tables` (heads by hand),
   scenario `modeling2_holes`.
6. **Real taper threads (G-46)**: Hole, Taper Tapped, tick Modeled. NPT and BSPT, 1/16 to 3. Checks:
   `modify_parity_check.py` case pipe (21, radii by hand from ASME B1.20.1 / ISO 7-1), scenario
   `hole_pipe_modeled` (24).
7. **Move faces of several bodies at once (G-48)**: M, Move Object Faces, click faces of any bodies. The
   AI's move_copy takes `more_faces`. Checks: scenario `move_faces_bodies` (20), `modify_parity_check.py`
   case faces (4).
8. **Features of a design without history (G-64)**: the browser's Features folder. Try: a design with
   history off, a fillet, double-click "Fillet 1" in the browser. Checks: `modify_parity_check.py` cases
   direct (20) and direct_blends (14), volumes by hand; scenario `direct_features_edit` (52).

## Decisions

- A click adds a face until the arrow was dragged, then it snaps; Ctrl+click always adds (Jeff
  Strater, Autodesk Community, "How to pull face that it aligns / snaps with offset plane?").
- Edges and sketch points: Fusion itself does not snap to them (Autodesk Community, "object snaps
  for push/pull and extrude"; "Snap offset plane to sketch point" is a wish there). Built because the
  list asks for it.
- Full Round rounds the faces that carry on smoothly from the clicked one too (Fusion's API,
  FullRoundFilletFaceSet). Steps saved before keep their one face.
- Fusion has no modeled pipe threads (Autodesk Community, "Hole tool NPT thread missing modeled option"):
  the Modeled box goes further than Fusion, as the list asks.
- In a direct design only fillets, chamfers and holes can be edited, as in Fusion (an Autodesk
  engineering director's forum answer, quoted in `parity/direct-modify.md` H4); extrudes and the rest
  can be deleted or dissolved.

- **One wall of a pocket, how it was decided:** no Autodesk page or thread says what Fusion does with it.
  Known is only that its Delete closes the gap by carrying the neighbouring faces on, and gives an error
  when they cannot close it. The floor and the side walls beside the deleted wall carried on give an open
  pocket; filling it would also take away walls nobody clicked. **To confirm in Fusion** (a minute: a
  box, a pocket, Delete on one wall). An open slot's wall still fills the slot, a hole's wall the hole.

## Fixed

- **Delete Face on one wall of a pocket** gave two different results by where the pocket sat: a pocket
  in the middle of the part opened out at the side, one near an end, beside a second pocket, beside a
  step or cut right through the plate was filled whole, the other walls with it. Now the pocket always
  opens out through the side the wall stood on (`delete_heal.carried_on`). Checks:
  `modify_parity_check.py` case wall (12, volumes by hand; 5 of them fail without the fix).
- A formula typed for the Start or End Radius of a Variable fillet was lost without a word at OK (the
  number stayed). It is kept now.

## Closed already

- Delete Face on one wall of a pocket in the middle of a part no longer filled it when I came to it: the
  earlier rule for a deleted floor covered it by chance. The other places were still open (see Fixed).

## Not done, not confirmed

- Delete Face on one wall of a pocket with rounded corners, a rounded floor or drafted walls is refused
  with the reason (it was before). Not known whether Fusion can.
- For the session that merges: the texts of some AI tools changed (fillet, hole, move_copy), so
  `src/Mod/Fission180/docs/ai/` and the parity checklist have to be made again
  (`tools/fission180/make_ai_docs.py`, `tools/fission180/parity.py`); I did not commit generated files.
- Nothing here needs a full build.

- The AI tools do not know the Features folder of a direct design (they could not edit steps there
  before either): a tool on `direct_features` (prepare_edit, remove, dissolve) is for the AI area.

- Which fastener types Fusion's Hole dialog lists: not found on a page; ours are the common ISO and
  ASME ones. No types with a washer.

- Full Round: no way to pick the side faces by hand (Fusion has one for when its own guess fails); an
  L-shaped rib's top and a curved rib whose width changes are refused with the reason.

## Tests run

On the final code unless it says otherwise; every line as printed.

- Scenarios of the area (extrude, press pull, fillet, hole, shell, move, primitives, direct, bodies,
  surface, limits ...): 177 run, 177 `PASS`, `== [Fission 180] all passed` (twice, two runs side by side).
  They ran just before the last commit (Full Round's side faces); after it again: fillet2_full_round,
  fillet_full_round_curved, fillet2_edit_later, fillet2_variable, all `PASS`.
- `golden summary: {'pass': 720, 'xfail': 2}` (the two known ones), before the last two fixes (the Claude
  extension's list, Full Round's side faces).
- `headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing`; `docs summary: 259 items, 0 failed`;
  `agent summary: 81 checks, 0 failed`; `rebuild summary: 6 parts, 178 checks, 0 failed`;
  `recognize summary: 71 parts, 0 failed`. Before the Full Round side face fix.
- The whole unit suite, once, in three parts: `Ran 2349 tests ... OK (skipped=12)`, `Ran 2174 tests ...
  failures=5, skipped=10`, `Ran 2522 tests ... failures=6, skipped=2`. The 11 failures:
  - 3 were mine and are fixed: the packaged Claude extension did not start (2, the catalogue imported
    `hole_tables`, which is not packed with it), Full Round on a loft with upright walls (1). The test
    files are green again (40 and 120 passed).
  - 4 are generated files I may not commit: `docs/ai` (3; green after `make_ai_docs.py`, tried and put
    back) and the parity checklist (1, `tools/fission180/parity.py`; not tried).
  - 3 `test_legacy_freecad`: my way of starting it lacked the throw-away profile; with it `3 passed`.
  - 1 `test_big_part_speed_freecad`: **still red here**, 25.6 to 34.5 s where 25 s are allowed ("the rims of 176
    holes found again"). `develop` takes the same time on this machine (33.3 and 33.5 s next to 31.6 and
    34.5 s here), so it is the sandbox's speed; look at it in CI.
  The whole suite was not run a second time after the fixes, only the files they touch.
- `check_waits`: fixed waits 0, timer paced scenarios 0.

## Change list

- Drag an arrow in Extrude, Press Pull, Offset Face, Shell or Offset Plane onto a corner, an edge, a
  sketch point or a face: the value becomes exactly right. Hold Ctrl to drag freely.
- Press Pull: after dragging a little, click another face, a plane, a corner or an edge: the pulled face
  ends level with it. Ctrl+click still adds a face.
- Box, Cylinder, Sphere, Torus, Coil and Gear snap to the middle of an edge, and to corners, middles and
  centres above or below the plane.
- Full Round Fillet works on curved, drafted and tapering ribs, rings, discs and slotted links; one click
  takes the whole smooth rim.
- Variable fillets take parameters and formulas for every radius and position.
- Hole, Clearance: button, low, pan, cheese, hex flange and countersunk machine screws can be chosen, and
  their counterbore or countersink is filled in.
- Delete one wall of a pocket and the pocket opens out through that side, wherever it sits in the part (it
  could fill the whole pocket).
- Hole, Taper Tapped: tick Modeled to cut the real NPT or BSPT pipe thread, for printing.
- Move, Faces: faces of several bodies move together.
- Without design history the browser now lists the features: double-click a fillet, chamfer or hole to change
  it, or delete any of them.
