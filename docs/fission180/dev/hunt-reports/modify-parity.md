# Parity report: modify-parity (branch `parity/modify`, 2026-12-22)

## Next

Done: G-19, G-18, G-49, G-45, G-25, G-26, G-46, G-48.
G-64 done. Next: Delete Face on one wall of a pocket; merge `origin/develop`, run the area's suites again.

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

## Fixed

- A formula typed for the Start or End Radius of a Variable fillet was lost without a word at OK (the
  number stayed). It is kept now.

## Closed already

## Not done, not confirmed

- The AI tools do not know the Features folder of a direct design (they could not edit steps there
  before either): a tool on `direct_features` (prepare_edit, remove, dissolve) is for the AI area.

- Which fastener types Fusion's Hole dialog lists: not found on a page; ours are the common ISO and
  ASME ones. No types with a washer.

- Full Round: no way to pick the side faces by hand (Fusion has one for when its own guess fails); an
  L-shaped rib's top and a curved rib whose width changes are refused with the reason.

## Tests run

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
- Hole, Taper Tapped: tick Modeled to cut the real NPT or BSPT pipe thread, for printing.
- Move, Faces: faces of several bodies move together.
- Without design history the browser now lists the features: double-click a fillet, chamfer or hole to change
  it, or delete any of them.
