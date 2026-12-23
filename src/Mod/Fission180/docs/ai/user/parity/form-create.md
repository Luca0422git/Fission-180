<!-- A copy of docs/fission180/parity/form-create.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity: Form > Create, Symmetry, Utilities

How Fusion does it, and what Fission 180 does. Read on 2026-12-22 through web search summaries of Autodesk's help
(help.autodesk.com itself cannot be opened from the sandbox: its network settings refuse the host), so the
wording of a row may differ from the dialog's. **Guess** marks what no source said.

Pages (all `help.autodesk.com/cloudhelp/ENU/Fusion-Sculpt/files/`): `FRM-CREATE-FORM-PRIMITIVE`, `FRM-CREATE-CYLINDER`,
`FRM-CREATE-SPHERE`, `FRM-CREATE-TORUS`, `FRM-CREATE-QUADBALL`, `FRM-REF-PIPE`, `FRM-CREATE-TSPLINE-FROM-SKETCH`,
`GUID-BA571E42...` (Extrude), `GUID-5C62F370...` (Revolve), `GUID-803F89F7...` (Sweep), `FRM-REF-LOFT-DLG`,
`GUID-424DB1F9...` (Face), `FRM-SYMMETRY-*`, `FRM-REF-MIRROR-*`, `FRM-REF-ISOLATE-SYMMETRY`, `FRM-UTILITIES`,
`GUID-9AA382FA...` (Repair Body), `GUID-C501D0B6...` (Make Uniform), `GUID-05F58BC6...` (Convert); for Pipe also the
2017 SpeedForm "Pipe dialog box".

## The size typed: the body's or the cage's?

No page and no forum thread found says it. **Guess**, and our rule: the size of the **smooth body**. A cylinder
drawn over a sketch circle of 20 is 20 wide; its cage is 22.2. A box of 20 x 10 x 6 touches those six planes in the
middle of its sides (its edges are round, so it does not fill the corners). Sheets, creased edges and open ends
are exact.

## The shapes

| Tool | Rows (source) | Default faces (**Guess**: the pages name none) | Here |
|---|---|---|---|
| Box | Length, Width, Height and the Faces of each; Direction; Symmetry None / Mirror (Length, Width, Height) | 2, 2, 2 | `form_create.box` |
| Plane | Length, Width, Faces of each; Symmetry | 2, 2 | `plane`: flat, exact |
| Cylinder | Diameter, Diameter Faces, Height, Height Faces, Direction One Side / Symmetric; Symmetry also Circular with Symmetric Faces | 8, 2 | `cylinder`: open ends (**Guess**, from everyday use: Fill Hole closes them); at most 0.12 % out of round. `ends="capped"` is for the AI connector |
| Sphere | Diameter, Longitude Faces, Latitude Faces; Symmetry as Cylinder | 8, 8 | `sphere`: three-cornered faces at the poles |
| Torus | Diameter 1, Diameter 1 Faces, Diameter 2, Diameter 2 Faces; Symmetry | 8, 8 | `torus`: Diameter 1 is the circle in the middle of the tube (**Guess**; the page calls it the inner one) |
| Quadball | Diameter, Span Faces; Symmetry | 2 | `quadball` |
| Pipe | Path; End Types Open / Square / Spike, also for one end; Segments and Density; Sections (position, angle, diameter); Display Mode | by the bend | `form_pipe.pipe`: four faces round, tubes joined where lines meet. The diameter is the one across its sides; at its corners it is 2.9 % more. A Square end is a flat lid with a creased edge (**Guess**). A section's angle is not there; the dialog has one other diameter for the end instead of free sections |
| Face | Mode Simple (each corner), Edge (an edge, then two corners), Chain (a row of edges) | | `face`, `edge_face`, `chain_faces` |
| Extrude | Profile, Chain Selection, Spacing Uniform / Curvature, Faces, Distance, Angle, One Side / Two Sides / Symmetric, Front Faces, Keep Creases | 8, 1 | `extrude`: open at both ends |
| Revolve | Profile, Axis, Full / Angle, Faces, Spacing, Symmetry Circular with Symmetric Faces | 8 round | `revolve` |
| Sweep | Profile, Path, Distance (part of the path), Orientation Perpendicular / Parallel, Faces round and along, Spacing | 8, 8 | `sweep` |
| Loft | Profiles with Free / Direction / Tangent ends, Rails, Closed, Length Spacing and Width Spacing (Uniform: Faces; Curvature: Deviation), Keep Creases (**Guess**) | 8 round, 2 between profiles | `loft`: no Centre Line, no Deviation yet |

Symmetry's names: the help pages disagree with each other about which axis Length, Width and Height are (Cylinder:
Z, X, Y; Quadball: X, Z, Y). Here Length mirrors left to right along the length, and so on: the side it is named after.

Curves: the surface passes **through** the sketch's curve at every end of a face, so few faces already follow it
closely. A corner of the sketch is rounded, or stays sharp with Keep Creases.

## Symmetry

| Fusion | Here (`form_symmetry.py`) |
|---|---|
| Mirror - Internal: a face on each side, then edges and points when wanted; several mirrors on one body | Same. The first face's side gives the other its shape. The body must be joined up alike on both sides |
| Circular - Internal: alike faces round an axis | Same; how many follows from the two faces |
| Mirror - Duplicate: bodies, a plane, Weld with Weld Tolerance | Same; the copy follows until Clear Symmetry |
| Circular - Duplicate: bodies, an axis, Quantity, Weld | Same |
| Clear Symmetry | Same: the shape stays |
| Isolate Symmetry: faces, edges, points left out; shown red | Same; the partner is left out with it |

What is dragged on one side is done turned or mirrored on the others; a point on the mirror stays on it; picked on
both sides, the first pick leads. **Guess** for the last.

## Utilities

| Fusion | Here (`form_utilities.py`, `form_convert.py`) |
|---|---|
| Repair Body: star points and T points in yellow, Error Star and Error T in red; Auto Repair welds free edges within Weld Tolerance; can only look | Same rows. Error Star: a point in which two parts only touch; Error T: a T point off its edge (both **Guess**). Also finds faces that go through another one. Auto Repair welds, takes doubled faces out, turns faces the same way round, takes touching parts apart, smooths a crossing until it is gone, or says that it is not |
| Make Uniform: spreads the angles at star points, faces as even as possible; Convert T Points | Same: points go to the middle of their faces and back onto the surface there was (**Guess** how; ours has no uneven knots to even out). Edges that are open or creased, held and frozen points stay |
| Convert: T-Splines to BRep, BRep Face to T-Splines (Uniform / Curvature spacing by Length and Width), Quad Mesh to T-Splines | Faces, a whole body or a mesh into a form. Fusion makes a separate form of each face; ours is one form, joined, with sharp edges as creases, and stays within the Tolerance (by itself a five-hundredth of the body's size, at least 0.01 mm) or says how far off it is. T-Splines to BRep is Finish Form |
| Enable Better Performance | a display setting; no page says what it changes |

## Placing with the mouse

A plane, a click for the middle, a click for the size, then the height by its arrow or typed (`form_create_ui.py`).
Fusion's Rectangle Type / 2-Point rows of Box and Plane, and size boxes on the canvas while placing, are not there.
