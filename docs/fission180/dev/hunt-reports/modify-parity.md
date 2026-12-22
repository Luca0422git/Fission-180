# Parity report: modify-parity (branch `parity/modify`, 2026-12-22)

## Next

Order of the list: G-19, G-18, G-49, G-45 done; next: G-25, G-26, G-46, G-48, G-64, then Delete Face on
one wall of a pocket.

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

## Decisions

- A click adds a face until the arrow was dragged, then it snaps; Ctrl+click always adds (Jeff
  Strater, Autodesk Community, "How to pull face that it aligns / snaps with offset plane?").
- Edges and sketch points: Fusion itself does not snap to them (Autodesk Community, "object snaps
  for push/pull and extrude"; "Snap offset plane to sketch point" is a wish there). Built because the
  list asks for it.
- Full Round rounds the faces that carry on smoothly from the clicked one too (Fusion's API,
  FullRoundFilletFaceSet). Steps saved before keep their one face.

## Fixed

## Closed already

## Not done, not confirmed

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
