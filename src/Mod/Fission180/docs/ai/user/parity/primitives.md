<!-- A copy of docs/fission180/parity/primitives.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Box, Cylinder, Sphere, Torus, Coil, Pipe (outline 7.6, Primitives)

Source: Fusion's documented behaviour for SOLID > CREATE > Box / Cylinder / Sphere / Torus /
Coil / Pipe and everyday use. Not yet checked against Luca's own screen captures (outline
2.4). Implemented in `src/Mod/Fission180/fission180/`: `primitives_core.py` (no FreeCAD needed:
rounding, size checks, volumes, the automatic operation), `primitives.py` + `primitives_ui.py`
(Box, Cylinder, Sphere, Torus and the shared dialog base), `coil.py` + `coil_ui.py`,
`pipe.py` + `pipe_ui.py`, `undo_links.py` (see "FreeCAD bug" below). Status: **first pass,
not yet signed off**.

## Wave 7: sizes typed on the canvas, body names (branch `sf/book-extrude`, 2026-11-11)

The book parity report (Play Brick: "there is no on-canvas type 31.8, Tab, 15.8, Enter, 9.6
flow: focus stays in the 3D view, typed numbers go nowhere and Tab jumps into the dialog";
Geocache: "Cylinder with Height -8 came out going +8 into the first body"; "this body is
named Body1, others Body"). What was there: digits typed over the view while placing went
into the dialog's Length field at the side, where nobody looks while placing, and Tab left
it for the dialog's next field. Sources: **Book** (the report quoting the book's flow);
**Autodesk** help "Create a solid box" (search excerpt): "Place the first corner of the box.
Place the opposite corner, or specify exact Length and Width values, to define the base of
the box. The Box dialog displays"; **Forum** (IdeaStation "Change inputs with Tab key"):
"TAB is already in use to jump between input boxes that are on the work surface";
**Guess**: where each box sits.

| Fusion (source) | Fission 180 |
|---|---|
| After the first click the sizes can be typed, in boxes on the work surface (Autodesk; Forum; Book) | Same: Box shows Length and Width on their sides of the outline, Cylinder / Torus / Coil the diameter where the circle passes the mouse (`primitives_ui.PlacingBox`). They follow the outline and show its size |
| Typed digits go into the first box; Tab moves to the next (Forum); Enter places the shape (Book) | Same: a digit typed with the mouse over the view goes into the first size not typed yet, Tab takes it and moves to the next box on the canvas (round and round), Enter takes it and places the shape as typed (the mouse only says on which side) |
| The next number is the height, Enter finishes (Book: "9.6") | Same, wherever the mouse was left: it used to go into the box of whichever arrow the mouse rested on (the Width's, where the rectangle ended; the report's -8 that became a diameter) |
| A negative height goes the other way | Same: against the plane's normal (Cylinder on the Top plane, Height -8: z -8..0) |
| Bodies are Body1, Body2 ... from the first one on | Same in every command: the root's first body, made by the first sketch, was FreeCAD's "Body" (`commands.ensure_body`, one line) |

On the Front plane a new Box, Cylinder or Coil counts its Height Fusion's way: plus is +Y,
away from the front viewer, the same way a positive Extrude distance and a positive Offset
Plane distance go (wave 7 follow-up, `sf/book-extrude-2`: `primitives.front_turned`, the
note `"front": true` in the step's options; `parity/extrude-presspull.md`, "One rule on the
Front plane for every command"). A step made before keeps its side. The AI tools' Box,
Cylinder and Coil count the same way since 2026-12-18 (step rules 6; their x / y stay the
plane's X / Z).
A new Gear counts its Thickness the same way since 2026-12-17 (`gear.thickness_sign`, the
note `"front_side": true`): only the side it grows to turns, the gear lies where it was
clicked with its teeth as before (`parity/gear.md`).

Tests: scenario `book_extrude_primitives` (48 checks): the book's play brick typed on the
canvas, two cylinders (the second with Height -8), one on a face (Join, then Cut by itself),
undo / redo, Esc while placing; the older `primitives_qa_keys` still passes.

## Values past what fits stop at the limit (Luca's decision, 2026-10-21)

**This deliberately differs from Fusion.** Fusion refuses a value that does not fit (a
radius too big, a wall too thick, an angle too steep) with an error, and the dialog waits
until a smaller value is typed. Luca (2026-10-21): "limit edits to stop at that limit, so if
I want to chamfer something to the max I can quickly drag it without having to type
whatever obscure value the error spits out", and "add the functionality to any tool that
can give that sort of error". So in Fission 180 (shared helper `fission180/value_limits.py`):

- an arrow (or disc) dragged past the limit stops there, like the end of a slider; the
  preview shows that result and a blue note under the message says "Largest that fits
  here: 3.47 mm" ("Furthest that fits here" for a limit on the other side: a push into the
  part, a negative angle); OK works at once;
- a plain number typed past the limit is set to it and the note says so: "5 mm does not
  fit: limited to 3.47 mm" (the box keeps what is being typed and shows the limit once it
  is left);
- the limit is found once (a time-budgeted bisection), rounded toward the safe side to the
  box's precision (0.01 mm, 0.1 deg) and built once more to be sure; it is kept for the
  inputs it was found for (the part, the picks, the other values), so a drag never runs a
  search on every mouse move;
- several values typed one right after the other (Torus: Torus Diameter 50, Tab, and Inner
  Diameter 45 before the preview caught up: the first box kept its number, the red text
  stayed and OK did nothing; the race the Fillet / Chamfer dialog had, 2026-12-16): every
  value edited since the last preview that worked is held at the largest that fits, one at a
  time in the order they were typed, each found with the other values as they are now (when
  none fits with the others as they are, the first is found with the others as they were in
  the last preview that worked, then the next with it held), whatever the time between the
  two; the blue note names each value held when it is not the one typed last ("Torus
  Diameter: 50 mm does not fit: limited to 44.99 mm");
- when no value typed fits at all, the refusal stays, naming what does not fit, and OK is
  greyed, with that reason as its tooltip, until something is changed (typing in a box gives
  it back at once; a value from a formula keeps OK, which says why it waits, below);
- a value from a formula or parameter ("width / 2") is never rewritten: the dialog keeps
  the explanation, with "Largest that fits here: ..." added, and OK waits.

In these dialogs: Torus (Torus Diameter, Inner Diameter: the ring may not close up), Coil
(section size, angle, pitch where the turns would touch), Pipe (Section Thickness, and
the Section Size under the wall); Box / Cylinder / Sphere have no such limit. Checked with
the dialogs' own pure checks (`primitives_core`). Scenarios `limits_primitives`,
`primitives_typing_race` (two sizes typed one right after the other);
`primitives_shapes`, `primitives_qa_more` M1, `primitives_qa_pipe` Q2 updated.

## What every one of these commands does

| Fusion | Fission 180 |
|---|---|
| Nothing selected: the origin planes show as squares; click one, or click a flat face of the part | Same (the plane picker of Create Sketch). Curved faces are refused with a note in the dialog. A plane or flat face selected before the command is taken at once |
| The plane box in the dialog: click it to pick another plane | Same ("Plane" field); the shape moves to the new plane, sizes kept |
| Place with the mouse: the cursor moves on the plane (a blue outline follows it) | Same: the mouse ray meets the plane. Within 10 px the mouse snaps onto the plane's origin and onto the corners, line ends, middles of edges, sketch points and circle centres (one off the plane: onto its foot); elsewhere it rounds to steps that suit the zoom (1, 2.5 or 5 x 10^n, about 6 pixels) |
| Blue arrows to drag sizes after placing | Same, drawn on top of the part; they show the value while dragging |
| Typed values in the dialog (and parameters / formulas: `w`, `d / 4`) | Same; a formula keeps driving the shape (an expression), listed under the fields, and follows the parameter in Change Parameters, after undo/redo and after reopening the file |
| Operation Join / Cut / Intersect / New Body / New Component; dragging into the part switches to Cut | Same. Until you pick one yourself: mostly inside the part -> Cut, touching or overlapping -> Join, away from it or no part yet -> New Body. **The part is every shown body, of any component** (2026-12-17; only the plane's body counted, so a box pushed into the block beside it stayed a New Body or a Join): more than half inside shown bodies together -> Cut; overlapping or touching a body of the active component -> Join. The step goes into the body it acts on: a Cut (also one picked by hand) into the body it goes into most, a Join into the plane's body when it touches it, else the first body of the active component it touches (the step notes `"into"`; one made before has none and stays where it was made). Hidden bodies never count. Box, Cylinder, Sphere, Torus, Coil, Pipe and Gear act on every body in their way, as Extrude does (2026-12-18; they cut only the one they went into most): the dialog's **Bodies to Cut** (to Join, to Intersect) row lists every shown body the shape touches, one click on the row then on a body leaves it out or takes it back; Cut and Intersect put a hidden follower step in each other body, Join merges them into the step's body; the list is kept in the step and read back on edit (`primitive_bodies.py`). A step made before, or by the AI tools without a list, acts on its own body only, as it did. (**Guess**: no page found that says whether Fusion's primitives have the Objects To Cut row; Extrude's is copied.) Scenario `primitives_many_bodies`, headless `primitive_bodies_check`. Scenario `auto_operation_into`, headless `auto_operation_check`. The AI tools' steps (operation auto) follow the same rule since step rules 2 (`ai/ops/step_rules.py`), and a Join / Cut / Intersect the AI gives goes into the body it goes into, as one picked by hand does, since step rules 3; since step rules 4 an AI step stays in the component it works in, as the dialog does: it joins only that component's bodies (without the window it joined any component's), and after it cut another component's part the AI goes on in its own component (it went on in the other one); steps written before, golden models included, keep the old one; the AI's answer names an operation chosen by itself and its body, with the body's component when that is another one ("Cut from Body1 of component Base"). A Join picked by hand that touches nothing also makes a new body (never a second piece inside the part's body). New Component: a new component (Component N, under the active component) with a body holding the shape; OK activates it; Cancel, Esc or a failed preview remove it again; switching to New Body moves the shape out of it (the component goes) |
| Live preview; problems said in the dialog (OK waits) | Same; nothing goes to the Report view |
| OK = one undo step; Cancel / Esc leave nothing behind; Enter = OK; Ctrl+Z while the dialog is open = Cancel | Same |
| Double-click the step in the timeline to edit it; the step can change operation | Same: the step keeps its place and name (e.g. a Box turned to Cut swaps `AdditiveBox` for `SubtractiveBox` in place; later steps move over) |
| A second use right after the first | Same (tested) |

## Box

| Fusion | Fission 180 |
|---|---|
| Click the first corner, then the opposite corner; then a height arrow | Same: the rectangle follows the mouse (rubber band), then the box appears with Length, Width and Height arrows |
| Length / Width / Height fields; a negative height goes the other way | Same; height below zero goes into the part (Cut is picked by itself when it is inside) |

Built as FreeCAD's `PartDesign::AdditiveBox` / `SubtractiveBox`, attached to the plane
(`FlatFace` + `AttachmentOffset`).

## Cylinder, Sphere, Torus

| Fusion | Fission 180 |
|---|---|
| Cylinder: centre click, a point on the circle, then the height arrow; Diameter / Height | Same; the diameter has its own arrow too |
| Sphere: centre click; Diameter | Same; the sphere sits with its centre on the plane |
| Torus: centre click, a point on the circle; Inner Diameter, Torus Diameter, Position Inside / On Center / Outside | Same; Position says where the tube sits against the inner diameter. Arrows for both diameters |

Built as FreeCAD's `PartDesign::AdditiveCylinder` / `Sphere` / `Torus` (and the Subtractive
ones). Intersect for any of them is Fission 180's `PrimitiveFeature` (a
`PartDesign::FeaturePython`), because FreeCAD's primitives only add or take away.

## Coil

| Fusion | Fission 180 |
|---|---|
| Centre click, a point on the circle (diameter), then the height arrow | Same |
| Type: Revolution and Height / Revolution and Pitch / Height and Pitch / Spiral | Same; switching type keeps the coil's shape (the value the new type works out is filled in) |
| Diameter, Revolutions, Height, Pitch, Angle (taper) | Same; all take parameters (Revolutions too, e.g. a unitless `n`). The fields the type does not use are hidden, and a formula in a field that gets hidden is dropped. A positive Angle widens the coil as it rises, a negative one narrows it (FreeCAD's helix only widens away from its section, so a narrowing coil is swept from its narrow end back to the plane) |
| Rotation Clockwise / Counterclockwise | Same |
| Section Circular / Square / Triangular (External) / Triangular (Internal); Section Position Inside / On Center / Outside; Section Size | Same |
| Operation (Cut when it is inside the part) | Same; Join / Cut / Intersect / New Body / New Component as for Box, every shown body counting (points along the coil's middle stand for its volume) |
| Impossible coils (turns touching each other, section reaching the axis, an angle that closes the coil) explained | Same, in the dialog, saying what to change (e.g. the pitch must be larger than the section, 2 mm) |

Built on FreeCAD's `PartDesign::AdditiveHelix` / `SubtractiveHelix` with a small section
object made for it (a Fission 180 2D object holding the section, hidden from the timeline). Spiral
uses FreeCAD's "height-turns-growth" mode with height 0.

## Pipe

| Fusion | Fission 180 |
|---|---|
| Path: sketch curves or model edges; Chain Selection picks the sketch curves joined to it, sharp corners too (mitred), and the model edges that continue it smoothly | Same; click again to drop a curve |
| Distance (0..1 of the path), with a blue handle at the pipe's end | Same |
| Section Circular / Square / Triangular, Section Size | Same, with a size arrow |
| Hollow + Section Thickness | Same; a wall too thick is explained |
| Operation (Join / Cut / Intersect / New Body / New Component), auto from where the pipe goes | Same, every shown body counting as for Box (a Join that touches nothing is a new body; New Component as for Box) |
| The path sketch is hidden after OK | Same; shown again while the pipe is edited |

Built on FreeCAD's `PartDesign::AdditivePipe` / `SubtractivePipe` with two Fission 180 helper
objects (the path, cut to the distance, and the section), both used only by the pipe (a
timeline Delete takes them along). Sharp corners of the path are mitred ("Right corner"),
like Fusion's. Intersect, and a hollow pipe round a closed path (FreeCAD's pipe made that
ring solid), are Fission 180's `PipeFeature`; a pipe that is one stays one.

## Join away from the part, New Component (2026-10-13, branch `sf/gaps`)

Sources: **Autodesk** Box / solid primitives reference (SLD-BOX-SOLID, SLD-CREATE-SOLID-PRIMITIVE,
search excerpts): Operation Join, Cut, Intersect, New Body, New Component ("creates the body in a
new component"); **Autodesk** API `FeatureOperations` (Join, Cut, Intersect, NewBody,
NewComponent: "results in the creation of a new component that contains the new body").
**Forum** "Join produces New Body" and "Recurring problem with Join vs New Body" (Autodesk
Community, 2021): a Join whose tool body touches no body comes out as a new body; "In order to
join two bodies via Extrude, the bodies need to touch each other" ("Cannot Join Bodies with
Extrude"). **Forum** "Break apart body to make separate bodies": a body *can* hold separate
lumps (left by a cut, or a profile that only partly touches); Fission 180 keeps those as they are.

- A Join that does not even touch the part's body is made as a New Body (Box, Cylinder, Sphere,
  Torus, Coil, Pipe; the same rule is in Extrude, Revolve, Sweep and Loft). It used to say "This
  would leave 2 separate pieces in one body" and wait. The step is saved as New Body, so its
  timeline edit reads New Body (what was made). (Guess: what Fusion's edit dialog shows then.)
- New Component in every primitive dialog, made the way Extrude / Revolve do it
  (`components.body_for_new`). Golden models `sf_join_away_new_body`, `sf_cylinder_new_component`;
  scenario `gaps_join_new_body.py` (J3, J4).

## Coils and pipes of an older Fission 180 rebuilt on opening (2026-10-14, gaps work)

FreeCAD keeps the shapes stored in a file and recomputes nothing when it opens one, so a coil
or pipe saved before the QA fixes of 2026-10-11 kept its old, wrong shape until it was
edited: a coil with a negative angle was its mirror image (849.83 instead of 571.39 for the
`sf_coil_taper_narrow` spring), a tapered coil on a raised face drifted, a hollow pipe round
a closed path was a solid ring. Their hidden sections notice it while the file is read (the
coil section has no `Taper` yet, the pipe section still links the path object) and, once the
file is open, `fission180/upgrade.py` rebuilds the step from its own saved options (as an edit
+ OK would) and writes one line to the Report view ("Coil was saved by an older Fission 180
... rebuilt with today's coil"). The design shows as changed; a save keeps the new shape and
the next opening rebuilds nothing. Fusion has nothing like it (its files are its own), so
there is no source: the behaviour is Fission 180's. Golden `sf_coil_old_narrow_upgraded`
(fails without the rebuild), `sf_pipe_old_upgraded`; scenario `gaps_old_coil.py`. Left: no
test recreates an old hollow ring (FreeCAD's own pipe with a hollow section); it goes
through the same rebuild as the other pipes.

## FreeCAD bug found and worked around

Undo a step that put a formula on a value, then redo it: the formula comes back but its link
to the parameter does not (FreeCAD 1.1.4; Pad, the primitives and Python 2D objects alike).
Changing the parameter then changes nothing until the file is reopened. `undo_links.py`
watches undo/redo and sets the same formula again where the link is missing (outside the undo
history). This fixes it for every feature, not only these. Should be reported upstream.

## Tests

Scenarios with real mouse and keyboard input (`Fission180Tests/gui/scenarios/`):
`primitives_box.py`, `primitives_shapes.py`, `primitives_coil.py`, `primitives_pipe.py`,
`primitives_qa.py` (nothing selected, valid selection, Cancel, Esc, Enter, Ctrl+Z, edit again,
undo/redo, second use, parameters, re-pick plane, save + reopen + edit, timeline Delete), and
the QA passes `primitives_qa_paths.py` (typed sizes while placing, values changed while the
preview runs, handles dragged far and negative, edits twice), `primitives_qa_keys.py` (digits
over the 3D view, Enter, another command's key), `primitives_qa_part.py` (a part of several
features with Create Sketch / Extrude / Press Pull, problems said in the dialog, picks in the
wrong order), `primitives_qa_coil.py` (a thread groove on a rod), `primitives_qa_pipe.py`
(pipes along block edges, round a corner, hollow), `primitives_qa_more.py` (a conical spring,
a torus groove, another command's key with Pipe open) and `primitives_qa_ring.py` (a hollow
ring round a parameter-driven sketch circle, Esc mid-pick, save / reopen, timeline Delete).
Golden models `sf_box_*`, `sf_cylinder_*`, `sf_sphere_*`, `sf_torus_*`, `sf_coil_*`
(tapered and narrowing coils: `sf_coil_taper_*`), `sf_pipe_*` (mitred corners:
`sf_pipe_corner_*`, hollow rings: `sf_pipe_ring_*`) (36, volumes worked out by hand: Pappus
for coils and pipes), built with
`fission180/ai/ops/primitive_ops.py`. Unit tests `test_primitives_core.py`.

## Known gaps

| Fusion | Why not yet |
|---|---|
| Values typed in boxes on the canvas next to the mouse | The live values are in the dialog fields (type there) |
| Snapping onto any point of an edge | Snaps to the origin, corners, line ends, middles of edges, sketch points and circle centres; one that is not on the plane is taken straight down (or up) onto it, with a line drawn to its foot, when nothing hides it (G-49, 2026-12-22, `primitives.placing_points`, scenario `primitives_snap_middles`; **Guess**: no page found that describes it, Fusion's sketch tools project such a point the same way) |
| Exact Fusion defaults (to confirm with Luca): Torus Position starts On Center; Clockwise = right-hand coil; for square and triangle sections Section Size is the circle round the section; how pipe squares/triangles are turned; the coil starts centred on the plane | Taken from the docs, not compared with a capture |
| Sharp path corners in Pipe | Mitred (cut on the corner's bisecting plane); to compare with a capture of Fusion's |
| Coil section | FreeCAD sweeps an upright section along the helix (Fusion's section may lean with the pitch) |

## Value boxes and typing over the view (2026-10-13)

Every drag handle of this dialog has a value box beside it (`taskui.ValueBoxes`): it shows the
field's text with units, follows the handle, takes a value or formula (Enter = OK, a click away
keeps it), never covers a handle or another box, and goes with the dialog. A digit, minus or
decimal point typed with the mouse over the 3D view goes into the box of the handle last dragged
or hovered (else the main one), with its text selected (`taskui.TypeOverView`; FreeCAD's view
keys 0-6 no longer turn the view while the dialog is open). Which handle a digit goes to is
Fission 180's guess at Fusion's rule.
