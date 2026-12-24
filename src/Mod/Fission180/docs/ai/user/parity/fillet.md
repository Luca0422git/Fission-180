<!-- A copy of docs/fission180/parity/fillet.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Fillet (F) and Chamfer (outline 7.7)

Source: Fusion's documented behaviour (public help topics on Fillet and Chamfer, the Fusion
API reference) and everyday use. Not yet checked against Luca's own screen captures (outline
2.4). Implemented in `src/Mod/Fission180/fission180/fillet_ui.py` (dialogs, commands),
`fission180/blend.py` (the geometry rules of a plain fillet / chamfer, no GUI) on top of
FreeCAD's `PartDesign::Fillet` / `PartDesign::Chamfer` with Refine on, and, for everything a
FreeCAD feature cannot hold (several sets, Chord Length, Variable, Tangent Chain off, Rule
Fillet, Full Round, chamfer sets), Fission 180's own step `fission180/fillet_sets.py` with its
maths in `fission180/fillet_core.py` (unit tested); value boxes in `fission180/blend_field.py`.
Status: **first pass + QA pass (2026-10-11, branch `sf/fillet-qa`), part 2 (2026-10-14,
branch `sf/fillet-2`), not yet signed off by Luca**.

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
- the limit is checked on the step OK makes (the same picks with their tangent chain, the
  same kind of step); if that step still refuses it, the value is held a little below (1 to
  5 steps of the box's precision, then 10, 20, 50; each built for real) and the note names
  the largest that builds: OK never refuses a value the dialog showed as fitting (Luca's
  screenshot, 2026-12-15: 4.03 mm shown, OK refused);
- OK (or Enter) makes the value the box shows, also while a number is still being typed in
  the box or in the box next to the arrow; a refusal is only ever shown for the value in
  the box (it said "Radius 4.39 mm is too big here" under a box that held 4.03 mm);
- several sizes typed one right after the other (Distance 1 = 50, Tab, and Distance 2 = 2
  before the first one's limit was found: the box kept 50, the red text stayed and OK did
  nothing; the independent verifier, 2026-12-16): every size edited since the last preview
  that worked is held at the largest that fits, one at a time in the order they were typed,
  each found with the other sizes as they are now (when none fits with the others as they
  are, the first is found with the others as they were in the last preview that worked, then
  the next with it held), whatever the time between the two; the blue note names each size
  held when it is not the one typed last ("Distance 1: 50 mm does not fit: limited to 5.00
  mm"; "Set 1 Radius: ..." in a step of several sets);
- when no size fits at all, the refusal names the sizes the boxes show and OK is greyed, with
  that reason as its tooltip, until something is changed (typing in a box gives it back at
  once; a size from a formula keeps OK, which says why it waits, below). Once the search has
  found that not even the smallest size builds, the refusal no longer says "use a smaller
  size": its advice is taken out and it ends "No smaller radius fits either: Fission 180
  tried down to 0.1 mm" (`value_limits.no_smaller`; the AI's answer says the same, down to
  0.01 mm). Where the face next to the edge ends right at it (a groove or a hole comes up to
  the edge) it says so at once, without a search: "This edge cannot be rounded at any size:
  ... so a round has nowhere to land, however small";
- the sizes a fillet builds need not be one interval (a round just past the rim of a ledge,
  cut flush by the wall, builds where a slightly smaller one did not, before the fix below):
  a number typed past the size whose refusal found a limit is built, not held at that limit
  (a drag still stops there, like the end of a slider); if it is refused too, the gap between
  the limit and it is searched (`value_limits.Limiter.build_typed_past`, Fillet / Chamfer
  dialog only). That search stops at its third refused size (`value_limits.GAP_REFUSALS`): a
  refused round can take OpenCASCADE seconds (the Tesla Turbine's inlet before its round was
  built: 1.5 to 5 s each, and the exact search refused nine sizes, 27 s). The largest size
  built by then is held and said as "about"; a number typed between it and the nearest
  refused size is still built;
- two picked edges that meet at a corner are checked, previewed and made in one fillet, the
  corner blended: the limit is the one of the whole pick, and a size each edge takes alone
  but not together is refused as such ("These edges meet at a corner where rounds of this
  size do not fit together, although each edge takes one on its own"), never as "1 of the 2
  edges cannot be rounded"; no live picture is drawn where an inside corner and an outside
  edge meet (two bands cut flat there looked like a round that fits): the exact solid shows
  each time the value rests. Where what stopped the two together was a ledge narrower than
  the round (Luca's prism, 2 mm inside the cylinder's rim), it is built cut flush by the wall
  as Fusion does (the row on inside corners wider than the face they land on, below): the
  limit is then the one the trimmed result has (the vertical edge's own, scenario
  `fillet_corner_limit`);
- a value from a formula or parameter ("width / 2") is never rewritten: the dialog keeps
  the explanation, with "Largest that fits here: ..." added, and OK waits.

In this dialog: Fillet (Constant radius, Chord Length, the Variable start / end / point
radii, Asymmetric's two distances, Rule Fillet's radius), Chamfer (Equal Distance, both distances of Two Distances, the
distance and the angle of Distance and Angle), in FreeCAD's steps and in Fission 180's own
(several sets: the limit of the set being edited). Press Pull's fillet / chamfer editing
too (see extrude-presspull.md). A Distance and Angle chamfer is checked as the same bevel
built as Two Distances: FreeCAD's own Distance and Angle builder crashed (an OpenCASCADE
segfault in `ChFi3d_Builder`) for some sizes where the bevel runs into a fillet, and its
step kept the last good shape without a reason when a size did not fit. Picking more
edges does not change the size: if it no longer fits it is refused, with the limit.
Scenario `limits_fillet`; `fillet`, `fillet_qa` P4, `fillet_qa_chamfer` P12, `fillet2_*`
updated (P6 and P15, which need a fillet that does not fit, now use a formula).

## Behaviour spec, part 2 (researched 2026-10-14)

Source column: Autodesk = Fusion help or the Fusion API reference (read through search
excerpts), Forum = Autodesk Community or a third-party tutorial, Guess = not documented.

| # | Fusion behaviour | Source | Fission 180 |
|---|---|---|---|
| 1 | The Fillet dialog has a **Type**: Fillet, Rule Fillet, Full Round Fillet | Autodesk (Fillet reference) | Built (Type drop-down) |
| 2 | The selection box has **rows (selection sets)**; "+" adds a row; each row has its own edges, Radius Type, radius and continuity; all rows are one feature (one timeline step, one undo) | Autodesk (Create a fillet) | Built: "Sets" list with + / −, one step, one undo; each set has its own arrow and value box on the canvas |
| 3 | Picking an edge that is in another set moves it (an edge belongs to one set) | Guess | Built. An edge picked on its own beats a face of another set that has it, whatever the order of the sets (golden `fillet2_face_and_its_edge_in_two_sets`) |
| 4 | "+" gives the new row the settings of the current one | Guess | Built |
| 5 | Dragging a set's arrow / typing in its value box changes that set only | Guess (from use) | Built (the set becomes the current row) |
| 6 | **Radius Type Constant**: one radius along the whole fillet | Autodesk | Built (FreeCAD's Fillet when it is the only set) |
| 7 | **Chord Length**: "the distance between the two edges where the fillet ends and the adjacent faces begin", the same chord along the whole fillet | Autodesk (Fillet reference) | Built: each edge gets R = chord / (2 sin(t/2)), t the turn of the faces' normals, at both ends of each edge (so a chord stays the same where the corner angle changes) |
| 8 | **Variable**: a start radius, an end radius and radius points along one edge; each point has a Radius and a Position (0 = start of the edge, 1 = its end) | Autodesk (Fillet reference; API VariableRadiusFilletEdgeSet.addMidPosition: positions 0..1) | Built; on any number of edges since 2026-12-15 (row 11) |
| 9 | A point is added by clicking on the selected edge (a dot shows where); the points are sorted from start to end whatever order they were added in | Forum (third-party deep dive, quoted in search results) | Built: a click on the picked edge adds a point there (with the radius the law has there), and **Add Point** puts one in the middle of the widest gap; ✕ removes a point; the ✕ of the selection box drops the edge. No dot is drawn under the mouse before the click |
| 10 | A point's position is typed, not dragged along the edge | Forum (2017 Community thread) | Same: the position box; each point's radius has its arrow and value box |
| 11 | A variable set's edges: the API says one edge or a chain of tangent edges, the start radius at the start of the first edge, the end radius at the open end of the last; Fusion builds a Variable set of the three (not tangent) top edges of a triangular prism, start 1 end 1 (Luca's screenshot, 2026-12-15, bug 6) | Autodesk (API addVariableRadiusEdgeSet) / Luca's screenshot / Guess (how Fusion spreads the law over edges that are not tangent) | Built (2026-12-15): any number of edges, connected or not. Edges that follow on end to end are one **run**, ordered from the first picked edge (its own way) back to the free end behind it; a loop (the triangle's top, a slot's rim, a circle) starts at the first picked edge's first vertex and returns to it. Start Radius at each run's start, End Radius at its end, the radius straight with length between them and its radius points; **one radius at every corner** (the round never steps where two edges meet; a run that starts at a fork an earlier run passed takes its radius there); an edge on its own is a run of its own. A loop that goes on smoothly where it starts (a circle, a slot's rim) needs Start = End (OpenCASCADE would quietly make the whole loop the Start Radius): refused with the reason otherwise |
| 12 | The radius between the points | Guess | Exact at the run's start and end, at every corner and every radius point; between them OpenCASCADE's law through those radii: flat at the ends of each run of tangent edges and S-shaped between two values (measured on the triangle's top, 1 to 3 mm round the loop: 1.123 at a quarter of the first edge where a straight law gives 1.167, the middle exact) |
| 13 | **Tangent Chain** checkbox, on by default: tangent edges are picked with the edge; off: only the picked edges are filleted. A setting of each selection set | Autodesk (Tangent chain reference; API: isTangentChain per edge set) / Forum | Built: the box shows the current set's (see "Tangent Chain off" below for how) |
| 14 | How a round with Tangent Chain off ends where the tangent edge begins | Guess | Cut square to the edge at that corner (a flat end) |
| 15 | **Rule Fillet**, Rule **All Edges** (every edge of the faces / features of the selection) or **Between Faces/Features** (only the edges where two selections meet); faces or features are picked, not edges | Autodesk (Create a fillet; API RuleFilletFeatureInput) | Built: two boxes for Between; a timeline click picks a feature |
| 16 | Rule Fillet's **Rounds / Fillets**: rounds on outside edges, fillets on inside edges, or both | Autodesk (Create a fillet) | Built: two check boxes; nothing left by the rule is explained |
| 17 | The rule re-applies after the model changes (new edges of the picked faces / features are rounded) | Autodesk (the "rule" idea) / Guess (exact behaviour) | Built: the edges are found again at every compute |
| 18 | **Full Round Fillet**: hover a face, its side faces highlight; click the centre face; "+" for another full round | Autodesk (Create a fillet) | Built: a click on the centre face finds its two side faces by itself; each full round is a row |
| 19 | When the centre face has tangent faces, they are rounded too | Autodesk (API FullRoundFilletFaceSet) | Built (2026-12-22; a step saved before keeps its one face) |
| 20 | **Corner Type** Rolling Ball / Setback | Autodesk | Rolling Ball (OpenCASCADE's corner); Setback greyed: kernel limit (below) |
| 21 | **Continuity** Tangent (G1) / Curvature (G2), tangency weight | Autodesk | G1; G2 greyed: kernel limit (below) |
| 22 | Radius Type **Asymmetric**: "a unique radius value on each side along an entire fillet" (Fillet reference); API (November 2025) `addAsymmetricRadiusEdgeSet(entities, offsetOne, offsetTwo, isTangentChain)`, `isFlipped` reverses which direction each offset applies to, continuity G1 only; Luca: "Fusion just has 2 distances" | Autodesk (Fillet reference, API AsymmetricFilletEdgeSet; read through search excerpts) | Built (2026-12-15): Radius Type Asymmetric, **Distance 1**, **Distance 2**, **Flip** (below) |
| 23 | **Chamfer Type** Equal Distance, Two Distances, Distance and Angle; **Flip** swaps the sides | Autodesk (Chamfer reference, Create a chamfer) | Built (first pass); Flip also for Distance and Angle |
| 24 | Chamfer selection sets ("+" rows), each with its own type and sizes | Guess (Fusion's API has chamfer edge sets) | Built |
| 25 | Chamfer **Corner Type** Chamfer / Miter / Blend | Autodesk (Chamfer reference) | Chamfer; Miter and Blend greyed: kernel limit (below) |

## Selection sets, Chord Length, Variable, Rule, Full Round (part 2, 2026-10-14)

How it is built:

- **One step for all of it.** One set of one constant radius (Tangent Chain on) stays FreeCAD's
  `PartDesign::Fillet` (so Press Pull still edits its radius and the parameters table lists
  it). The moment the dialog needs more (a second set with picks, Chord Length, Variable,
  Tangent Chain off, Rule, Full Round) the step becomes Fission 180's own
  (`PartDesign::FeaturePython`, Fission180Type `FilletSets` / `ChamferSets`) in the same place
  of the timeline, inside the dialog's one undo step; the steps after it stay on it.
- **A radius per edge in one OpenCASCADE run.** FreeCAD's Python `makeFillet` takes one
  radius for every edge, so a radius per edge goes through a `Part::Fillet` (`Part::Chamfer`
  for chamfer sets) in a hidden throw-away document (opened and closed in about 20 ms). All
  sets are built together, so where two sets meet OpenCASCADE blends their corner as one
  fillet would.
- **Variable**: the edge (with its tangent chain) is cut at the radius points by a vertex
  (`generalFuse`, no face changes); each piece gets its two end radii and OpenCASCADE runs one
  smooth law through them (one round face). Measured on a 40 mm edge (start 1, point 0.5 at
  3, end 1.5): 1.000 / 3.000 / 1.500 at the three places.
- **Chord Length**: measured 3.000 mm on a 90° and on a 120° edge of one set (R 2.12 and 3).
- **Tangent Chain off**: OpenCASCADE always rounds the whole chain of tangent edges
  (`BRepFilletAPI_MakeFillet::Add` builds the contour of tangent edges; a test listing only
  one straight edge of a slot rounded the whole loop). Fission 180 rounds the chain, then puts
  back the material taken off along the edges that were not picked: the removed material
  is cut by a plane square to the picked edge where it meets an unpicked one, and only the
  pieces along picked edges stay removed. Exact: a slot's straight edge alone removes
  20 r² (1 − π/4).
- **Rule Fillet**: the faces are kept as picks (FreeCAD and `picks.py` follow them through
  edits), the features as links; the edges are found again at every compute (a feature's
  faces are the ones on surfaces the step before it did not have). A hole drawn later in the
  sketch of the picked extrude gets its rims rounded (scenario `fillet2_rule`).
- **Full Round**: the slab under the centre face, half the width deep, minus a cylinder of
  half the width between the side faces, is cut away (exact half round, one face). Refused
  with the reason: a face not between two flat parallel walls, a face that does not span
  the whole width, walls lower than the radius.
- **Full Round beyond a straight rib** (G-45, 2026-12-22, `full_round.py`; "tangent to three adjacent
  faces sets (with one or more faces tangent)", Autodesk Inventor help, read through search; that Fusion
  takes each of these shapes is not confirmed on a page): three flat faces that lean or close in on
  each other (a drafted rib: a cylinder; a fin that gets thinner: a cone), walls round one axis (a
  drafted ring: a torus), a flat top of one width between walls square to it (a curved rib, a loop,
  a rib along a spline, also running into a boss), and a rim between two flat parallel sides (a disc,
  a slotted link: one click takes the whole outside). The size is said in the dialog ("r changes along
  it" for a cone). Refused with the reason: a face wider than its sides (the top of a T), sides lower
  than the round, a width that changes between curved walls, leaning ends on a curved rib, an L-shaped
  rib's top (its walls turn a sharp corner). Checks: `modify_parity_check.py` (volumes by hand),
  scenario `fillet_full_round_curved`.
- **Formulas**: each set's size is a property of the step (`Size1`, `SizeB1`, `Angle1`...),
  so a parameter or formula typed in a box drives it like FreeCAD's own fillet's radius; the
  parameters table lists them (`Set 1 Size`...). A Variable set's Start and End Radius and each
  radius point's radius and position take formulas too (G-25, 2026-12-22: `StartRadius1`,
  `PointRadius1_1`, `PointPosition1_1`...; a formula moves with its point when points are added,
  sorted or taken away; before, one typed for the start or end radius was lost at OK).
- **Element names**: the throw-away document's names are kept in plain text (its string
  table goes away with it) and the throw-away input's tag in them is replaced by the part's
  own, the way FreeCAD's own makeFillet names a result: stable through recomputes and
  edits, and FreeCAD still notices when a later step's edge is really gone (picks.py then
  finds it again by geometry).

Press Pull (Q) on a round of Fission 180's step edits the size of the set that made it (the box
says "Fillet radius (set 2)"; Chord Length and Rule Fillet too), as Press Pull edits a fillet
in Fusion (scenario `fillet2_edit_later`).

Dialog details: the current set's row is highlighted, its boxes show its values; clicking a
row, dragging a set's arrow or typing in a set's value box makes that set the current one.
Picks of every set stay highlighted; clicking one drops it from its set. Type changes start
the picks over (each type picks something else). Rule Fillet shows Rule, one or two
"Faces/Features" boxes, Radius, Rounds / Fillets; Full Round shows "Center Face" and the
radius it found ("Half the width between the side faces: 2.00 mm"). A size that does not fit
names its set ("Set 2: Radius 40 mm is too big here ..."); a plain size dragged or
typed there is held at the largest that fits that set instead (Luca, 2026-10-21, see
the top); OK waits only for a formula that does not fit.

## Variable on several edges, Asymmetric (bugs 6 and 7, 2026-12-15)

**Variable on several edges** (Luca's screenshot: the three top edges of a triangular prism,
Tangent Chain on, Variable, Start 1, End 1, refused with "A Variable radius set rounds one
edge"; Fusion builds it). What the user sees: any edges can be in a Variable set; the set's
row says "3 picks · variable 1 → 1 mm"; the Start and End arrows stand at the start and the
end of the first run (on a loop a little apart, each on its own edge); a click on any picked
edge adds a radius point there (on that edge's run; with more than one run each point's row
shows the number of its run), Add Point puts one in the middle of the widest gap of any run;
a click on an edge not picked yet adds it to the set; ✕ drops the set's edges. The rule
(table row 11): connected edges are one run, Start at its start, End at its end, one radius
at every corner, an edge on its own a run of its own. Start 1, End 1 on the triangle's top is
the constant 1 mm round (the same solid: volume within 1e-9). How it is built
(`fillet_core.runs`, `run_laws`; `fillet_sets.Layout`, `variable_plan`): the edges are cut at
the radius points (as before), every piece gets the radius of the law at its two ends, and
OpenCASCADE's one run (`Part::Fillet`, a radius at each end of each edge) builds it, so the
other routes (`fillet_robust`) apply where they take a radius that changes. The preview, OK
and the search for the largest size that fits all build it through `check_blend` (one build);
a too-big variable round holds the radius being dragged or typed at the largest that fits, and
the hint of a refusal is about the largest of the set's radii (`_largest_size`). Measured
(headless check): round the triangle 1 → 3: 1.6663 / 2.3328 at the two corners it passes on
both sides of each (5/3, 7/3; OpenCASCADE's variable surface is an approximation, 1e-3), the
middles 1.3333 / 1.9999 / 2.6666; two top edges of a box at a corner, 1 → 3: 0.9996 at the
free start, 2.1423 at the corner on both faces (1 + 2 × 40/70 = 2.1429), 2.9992 at the end;
two separate edges 1 → 2, a point 3 at the middle of the second: each 1 / 1.5 (or 3) / 2.

**An edge of a Variable or Asymmetric set that is gone** (2026-12-23; an earlier step was changed): the
step goes on without it, yellow, and says which edge and where it was, like every other fillet
(`some_picks.py`). The first picked edge says how the others are meant (where the radii begin, on
which side Distance 1 is), so the set remembers itself as it was built (`fillet_sets.set_notes`,
`fillet_core.runs_note`): the other edges keep the radii they had at their ends and radius points,
and their side of Distance 1 (`laws_kept`, `d1_faces(kept=...)`). Measured: front, right and back
top edge of a plate 80 × 50, 1 → 4 mm, the right one gone: exactly the volume of the same plate
with a set 1 → 2.143 and a set 2.857 → 4 made by hand. Between two corners the radius changes by up
to 0.023 mm there: OpenCASCADE runs one smooth curve through the radii of a whole row of edges. The
edge drawn again is in its place in the set again. Start, End and point radii changed meanwhile
count for the whole set. **Opened in the dialog** the set is one of the edges it has from then on, and
the part stays as it is (`set_anew`): what is left of a row broken in the middle is a set of its own
with the radii it has (1 → 2.143 and 2.857 → 4 above), Asymmetric is flipped when that takes it. A set made by picking a whole face,
and one from a design not recomputed since this change, are red as before. **Guess**: what Fusion does.

**Asymmetric** (Luca: "Fusion just has 2 distances"). In the dialog it is a Radius Type, as in
Fusion's reference and API: **Distance 1**, **Distance 2** (how far the round runs onto each
of the edge's two faces) and **Flip** (swaps the faces). Each distance has its arrow lying on
its own face (as a Two Distances chamfer's) and its value box; the row says "asymmetric 2 / 4
mm, flipped". Switched from Constant, both distances start at the radius (the same round on a
box edge). Which face is Distance 1's: the first picked edge's reference face (the one a Two
Distances chamfer measures Distance 1 on; Flip: the other), and the same side along edges that
follow on (round a triangle's top: all on the top, or all on the sides) and on separate edges
on one face (`fillet_core.d1_faces`). **Guess**: Fusion's "first direction" of an edge is not
documented; ours is FreeCAD's first face of the edge.

The round's cross-section (`fillet_core.conic`): the curve tangent to both faces at the two
distances is not unique (a family of conics); ours is the circular round that meets both faces
at the same distance, stretched along each face to Distance 1 and Distance 2 (an affine map
keeping the corner and the faces): the conic of a round's fullness, a quarter of the ellipse
with half axes D1 and D2 on a 90 degree edge, an elliptical arc on any other angle, and
exactly the circular round of radius d tan(γ/2) for equal distances (radius d on a box edge:
the same solid as that constant fillet, volume within 1e-9). Its area is
(tan(γ/2) − tan²(γ/2)(π − γ)/2) D1 D2, (1 − π/4) D1 D2 on a box edge. **Guess**: Fusion's
own conic (its tangency weight suggests a weighted conic) is not documented.

How it is built: OpenCASCADE makes circular rounds only, so the section is swept along each
edge (`fillet_section.asymmetric`, the machinery of the bevel past a narrowing face and of
bug 5's overhang): an arc of the ellipse (`fillet_core.conic_ellipse`; a swept rational
B-spline of the same curve integrated its volume to 1e-5 only, and OpenCASCADE's check of
booleans gave up on a swept Bezier curve), extruded along a straight edge between flat faces
or revolved along a circle on flat, cylindrical or conical faces about one axis; cut away
along outside edges, added in inside corners (trimmed flush where it runs past the rim of a
ledge, as bug 5's rounds). With Tangent Chain the tangent edges are swept with it; off, the
round is cut square where an unpicked edge goes on smoothly. Where picked edges meet: two
outside edges (a box's or the triangle's top corners, the inner corner of an L) and two inside
corners round an outside corner (a prism's foot) are cut at the plane halving the corner and
meet in a crease there; two inside corners round a pocket's corner run into each other's wall.
Equal rounds meeting at such a plane are OpenCASCADE's own corner (the triangle's top with 1 /
1: the constant fillet's solid). Too big (a distance past the end of a face, two rounds wider
together than the face between them, a round past the middle of a face between two mitred
corners) is a limit like any other: held at the largest that fits when dragged or typed.
Several sets: the other sets are OpenCASCADE's one run, the Asymmetric rounds are cut from /
added to its result. The preview, OK and the limit search build it through `check_blend`;
saved on the step (`Fission180Blend`; `Size<n>` = Distance 1 and `SizeB<n>` = Distance 2, so
a parameter can drive either), rebuilt on reopen; Press Pull on the round edits Distance 1.

**Corners (the verifier, 2026-12-16).** On a 40 × 30 × 20 box Asymmetric 2 / 2 on all 12
edges was refused while Constant 2 builds, the top 4 + upright 4 edges at 2 / 3 were refused
(three picked edges at a corner), Constant 2 on an upright edge with Asymmetric 1 / 3 on the
top edge (two sets) was refused ("the sets do not fit together", the search then held it at
1.51 mm), and the AI built a set without `distance2` with 1 mm there. Fusion builds
asymmetric sets with their corners (its API: asymmetric sets use setback corners). Now:

- **Equal distances are the Constant round** (`fillet_sets._swept`): an Asymmetric set whose
  two distances are equal goes through OpenCASCADE's one run like a Constant set, with the
  radius d tan(γ/2) at each end of each edge (d on a box edge; the round meets each face d from
  the edge on any angle), so its corners are OpenCASCADE's own (spherical on a box), whatever
  meets there: 2 / 2 on the box's 12 edges is the Constant 2 solid (the same volume, faces and
  8 ball corners).
- **Outside edges meeting another way than a mitre** (three at a box's corner, two whose
  sections are not mirror images there, a circle meeting a line): each round runs on past the
  corner ("through", `fillet_section._corners` / `_meets_many`), and what the rounds take away
  together makes the corner. What it looks like: the rounds meet in creases where their
  surfaces cross; at a box corner the three creases run together at one point (2 / 3: at 0.709
  mm in from each face), like three rounded bars crossing, each round tangent to its two faces
  right up to where it meets the others. Fusion's setback corner is a smooth patch there
  instead (the rounds stop a little short of the corner and one blended surface joins them);
  a smooth patch needs a corner surface builder of our own (Known gaps: Corner Type Setback),
  so ours is the corner the rounds themselves make: a valid solid, no step, nothing taken
  outside the D1 × D2 strip along each edge. A round may run on through a corner only where
  nothing of the part lies past the face that ends it there (checked with a boolean): at an L's
  inner top corner it would cut a groove along the other arm, so that corner is still a mitre
  (mirror-image sections, one set) or refused (rounds of different sizes there).
- **Inside corners at a pocket's corner**, two or three of them (the floor's two edges and the
  upright edge): each fill runs into the others' walls; the fills meet in valleys.
- **Another set's round at the corner** (the vertex is gone from the part the other sets made):
  the Asymmetric round runs on through it and meets that round as the rounds of one set meet
  (an inside corner's fill runs on into the wall when the wall holds it all, else it is cut at
  the wall as before). Constant 2 upright + Asymmetric 1 / 3 top now builds; the largest
  distance down the 20 mm front face that fits with it is 20 mm (the face), not 1.51.
- **The AI** (`fillet_sets`): an asymmetric set needs both `distance` and `distance2`; one
  missing is refused with that reason (no 1 mm guessed), in the catalogue's check and in the
  design step.

Still refused with the reason (not as "too big", so no search starts): an outside edge and an
inside corner of the set meeting at a point (an L block's edges all round: its inner upright
edge; Luca's prism's feet with its upright edges in one set: put them in two sets), a round that
would run on into the part past a corner, three edges at a point other than a box's or a
pocket's corner, edges of other kinds (B-spline walls, edges between curved faces of other
kinds) or a corner ended by a curved face.

Measured (headless check, solids' edges): box edge D1 2, D2 4 and flipped: the round meets the
faces 2.000000000 and 4.000000000 from the edge, tangent to both (0 rad), takes 68.672587713
mm³ = (1 − π/4) × 2 × 4 × 40; the same in an inside corner (adds it); the triangle's top with
Tangent Chain, 2 / 4: every edge meets the top 4 (2 flipped) and the side 2 (4), removes
73.267703 mm³ against 73.267287 worked out as 3 A (L − 2√3 x̄) (the corners' crease curves
are OpenCASCADE's approximations: 6e-6); equal distances against the constant fillet: box 3
mm, triangle 1 mm, inside corner 2 mm, volumes within 1e-9.

Measured at corners (headless `fillet_asymmetric_corners_check.py`, box 40 × 30 × 20): every
picked edge's round meets each face at its distance within 1e-6 mm and tangent (0 rad) at the
middle of the edge; nothing taken outside the D1 × D2 boxes along the picked edges (0 mm³);
one point where three curved faces meet at each corner. Volumes left (mm³): 2 / 3 on all 12
edges 23563.862 (Constant 2: 23701.687, Constant 3: 23340.849), flipped 23563.862; top 4 +
upright 4, 2 / 3: 23730.427 (Constant 2 / 3 on them: 23816.507 / 23593.168); the three edges at
one corner, 2 / 3: 23887.540 (23924.083 / 23830.692); 2 / 2 on all 12 = Constant 2,
23701.687229558, 26 faces each, 8 ball corners; Constant 2 upright + Asymmetric 1 / 3 top takes
42.462 (each alone: 17.168 and 25.752); the pocket's three-edge corner 1 / 2 adds 18.636
(Constant 1 / 2: 9.490 / 37.289). Builds: 12 edges ~2 s, 8 edges ~1 s, one corner 0.2 s.

**Bug 5's open note**: the live picture of rounds on the foot of Luca's prism (feet only, no
upright edge) was mitred at the prism's corners but not trimmed at the cylinder's wall, so
while dragging it hung past the rim until the value rested. Now an inside corner's band is
not drawn once it runs past the rim of a face it stands on (`fillet_live._room`: how far the
line square to the edge goes across each flat face before it crosses an outside edge of that
face, at both ends, the quarters and the middle; 3.59 mm at the prism's corners; on an L
bracket 25 on the base and 15 up a wall 15 high): the exact solid, cut flush, shows when the
value rests. Worked out once per set of picks (0.3 s for the feet of 36 bosses on a plate).

**Dragged past the largest size** (2026-12-17, Luca: "When trying to fillet past its maximum,
the live preview overshoots and has strange geometry"): the largest size is found by building
the step, so on the first drag past it nothing knew it yet and the picture followed the arrow:
19.64 mm on the four top edges of a 20 mm square prism drew the bands crossing each other, up
to 51 mm out of the part. Now the picture stops at the largest size it can show
(`fillet_live.Picture.trouble`, `live_stop.Stop`, found once by bisection over the picture
alone): a band cut at both its corners into less than nothing (the prism: 10 mm), a band's line
that turns back (a round on a circle's edge wider than the circle), two rounds of outside edges
on one face running into each other (a bar's two top edges: half its width), a band leaving
the part. Only the picture stops: the size, the arrow and OK follow the exact limit as before
(value_limits), which holds the size when the mouse rests. Rounds of inside corners may overlap
(two bosses' feet rounded into each other build): not a stop. Chamfer, Press Pull, Shell,
Extrude's taper and Draft do the same (`live_stop.py`).

## What the user does (and what Fission 180 does)

| Fusion | Fission 180 |
|---|---|
| MODIFY > Fillet or `F`; with nothing selected the dialog opens and waits | Same. The dialog says "Click edges or faces ..." |
| `F` with edges/faces already selected starts with them | Same (also for Chamfer from the ribbon or the right-click menu). Edges selected on another body make that body active |
| Click edges to add them; no Ctrl needed; click a picked edge again to drop it; clicking empty space does not lose picks | Same (FreeCAD's "greedy" selection style while the dialog is open) |
| Click a face: all its edges are rounded | Same; the face itself is stored, so if an earlier edit adds edges to that face they are rounded too |
| Click a feature (timeline): its edges are rounded | Same: a click on a timeline item adds the sharp edges that step created |
| Tangent Chain (on): tangent edges are picked together and highlighted | Same; off, only the picked edges are highlighted and rounded (part 2) |
| Only edges that can be rounded light up under the mouse | Same (selection filter: smooth edges, vertices, sketches, other bodies do not highlight) |
| Live preview | The result is shown solid; the part before the fillet is shown see-through around it, with the picks highlighted at their original corner (so they stay clickable) |
| Blue drag arrow on the first picked edge | Same. **Diagonal since 0.1.0-beta.2.2** (Luca: "any dragging done on an angle has an arrow that is diagonal"): it stands on the middle of the round, on the line halfway between the two faces (45° on a box edge, the real angle on others), and points out of the material. It stays on the round as the size changes: on an outside edge the round's middle moves into the part as it grows, so pushing the arrow in makes the round bigger; in an inside corner it moves out. The drag along that line is turned into the radius (`blend.fillet_per_unit`: the middle moves 1/sin(γ/2) − 1 mm per mm of radius, γ the angle between the faces). Variable-radius points and Chord Length rows have the same diagonal arrow; faces nearly back to back (no halfway line) keep the arrow lying on a face |
| A value box floating next to the drag arrow; digits typed over the view go into it | Same since 2026-10-13 (`taskui.ValueBoxes`): the box shows the dialog's value with units, follows the arrow, takes a value or formula (Enter = OK). A digit typed with the mouse over the 3D view goes into it |
| The chamfer's arrow is where you can see it | Same since 2026-10-13 (Luca: "the chamfer tool doesn't have an arrow to drag"). Equal Distance: the diagonal arrow, like the fillet's, on the middle of the bevel pointing out of the material (since 0.1.0-beta.2.2). Distance and Angle puts its distance arrow on the face toward the viewer (its angle is typed); it is sized for the screen (about 75 px, never longer than about half the picked edge, never shorter than about 1 mm), so it shows on a 400 mm part and on a 4 mm part. Two Distances keeps one arrow per face. Drawn in front of the part and grabbable through it |
| Radius field, units, parameters and formulas (`r`, `r * 2`, `0.1 in`) | Same: a formula is kept on the feature as an expression (the value follows the parameter) and listed under the boxes ("Radius = r*2"); a bare number is in the design's units (mm, or inches in an inch design, as Fusion; degrees for an angle); a typo is explained in the dialog and OK waits; no FreeCAD pop-up |
| Dragging the arrow back through the edge | The size stops at 0.1 mm and the arrow comes back to the value shown when the mouse is let go |
| Impossible radius: the dialog says so, OK stays disabled | **Differs (Luca, 2026-10-21):** dragged or typed, the radius stops at the largest that fits, the preview shows it and a blue note says "Largest that fits here: 9.99 mm" (typed: "50 mm does not fit: limited to 9.99 mm"); OK works. A radius from a formula is not rewritten: explained, with the largest radius, and OK waits. **Nothing** is printed to the Report view |
| OK / Enter finishes, Cancel / Esc cancels, one undo step | Same (Esc also works with the mouse over the 3D view) |
| Ctrl+Z while the dialog is open | Ends the dialog and takes the unfinished fillet away; Ctrl+Y brings it back as a normal step |
| Double-click the fillet in the timeline: edit with the edges shown and editable | Same. The model rolls back to the fillet while editing (later steps hidden) and comes back after OK |
| Starting another command finishes this one | Same (kept if valid, else cancelled); F pressed inside Fillet starts a new one with nothing picked; Ctrl+S / Ctrl+N / Ctrl+O finish the dialog first, so a saved file never holds a half-made fillet |
| Right-click marking menu while the command is open | OK (3 o'clock) and Cancel (9 o'clock) work like the dialog's buttons |
| Edits earlier in the timeline keep later fillets on "their" edges | A fillet inserted with the marker rolled back, or an earlier fillet edited to round one more edge, used to break the later fillets/chamfers ("Invalid edge link"): their edges are now found again by geometry (`blend.References`), also when an edge got shorter |
| A body made of several separate solids | Fillets work on it (it used to say "would cut the part into pieces") |
| Distance and Angle chamfer with an angle the bevel cannot reach | The angle stops at the steepest one whose bevel still fits (Luca, 2026-10-21); a formula's angle is explained with that limit |
| Every pick dropped again | The preview step goes away: the body, the timeline and a measurement show the part as it was |

Chamfer: the same picking, plus **Chamfer Type** Equal Distance / Two Distances / Distance and
Angle, a **Flip** button (two distances, distance and angle) and one drag arrow per distance,
each lying on the face its distance is measured on (so it is visible which side is which).

Which chamfer arrows are diagonal (0.1.0-beta.2.2). Sources: Autodesk Fusion help *Create a
chamfer* (SLD-CHAMFER-SOLID: "drag the distance or angle manipulator handles in the canvas";
the first distance applies to both sides, further adjustments to the side being modified;
Flip swaps the sides of Two Distances), *Chamfer reference* (SLD-REF-CHAMFER) and the Autodesk
forum thread *Confusion about chamfers: what distance am I actually specifying?* (with Two
Distances "you get a second arrow" and each arrow points the way its side of the chamfer
moves; with Distance and Angle "the arrow points to the distance from the original edge").
So: **Equal Distance** has one size for both faces and gets the one diagonal arrow (its
middle moves `blend.chamfer_per_unit` mm per mm of distance); **Two Distances** keeps one
arrow on each face, each setting its own distance; **Distance and Angle** keeps its one
distance arrow on the face the distance is measured on. Fillet sources: *Create a fillet*
(SLD-FILLET-SOLID: "drag the radius manipulator handle in the canvas" for Radius, Chord
Length and Variable, and for Rule Fillet).

Press Pull on a round or bevelled face still edits that fillet's/chamfer's size (it is the same
PartDesign feature), as before.

## Picked edges kept through edits, saving and reopening (2026-10-14, gaps work)

Fusion keeps a fillet on the edge it rounds when an earlier step changes (it names edges by
the history that made them). FreeCAD 1.1 mostly does too (a wider or taller box, a hole added
to the sketch, a symmetric extrude: all fine, also after reopening), but loses the name in
some edits: a taper added to the extrude under a round made its edge "?Edge4" and the round
went red (the same for a chamfer and a shell's open face; also after a save and reopen).
`fission180/picks.py` remembers where every picked edge, face and corner of a step or a sketch
was after each good compute (the hidden property `Fission180Picks`, saved in the file) and,
the moment FreeCAD marks one lost, points the step at the element found again there (same
kind, facing about the same way, nearest relative to the part's bounding box, within a
quarter of its size), before the step is computed: no red step. The same keeper serves
Chamfer, Shell, Draft, Hole, Thread, the patterns, Split, Move and sketches on faces (any
step with picks; Sweep, Loft, Press Pull and the constructions keep their own). Timeline
suppress, delete and move decide themselves which steps break and pause it. Sources:
**Guess** (from use: a Fusion fillet stays on its edge when the extrude under it gets a
taper; no help page says how Fusion names edges), and how far a found-again edge may be
from the old place. Golden
`picks_fillet_chamfer_kept_after_reopen`, `picks_shell_kept_on_taper`; scenario
`gaps_picks_kept.py`. Left: a Draft of a tapered extrude's side face is found again but
FreeCAD's Draft cannot draft that face (it is a B-spline), so it stays red.

**Only when there is no doubt (2026-12-18, known issue "faces renamed by a big edit").** The
nearest alike element was taken whatever else was there: a fillet on one of two holes' edges,
that hole taken away from the sketch, jumped onto the other hole; a hole replaced by two either
side of it took one of them. One rule now serves every step (`fission180/refind.py`, used by
`picks.py`, `curves.refind` for Sweep, Loft, Press Pull and the rest, Include 3D Geometry and
`joints.find_alike`): alike means the same kind, facing within 30 degrees, radius within 2x,
size within 5x, and for an edge the same kind of faces on both sides (a hole's upright seam is
no box corner). The alike element in the same place and of the same size is it; otherwise the
remembered places of the other alike elements tell which of them were kept, and the nearest is
taken only when as many alike elements are new as were lost, it is twice as near as the next
both ways round, within a quarter of the part, and not another pick of the same step. What is
not found for sure stays lost: the step is red in the timeline ("pick them again") and the
Report view says "not found again for sure ... pick it again"; with the hole taken away, Fusion
also says the edge is gone (**Guess** for the thresholds, as before). A sketch's projected
edge FreeCAD lost used to stay frozen where it was without a word (FreeCAD drops the link, the
sketch stays up to date): it is projected again from the edge found again, its constraints
moved over; one not found for sure stays frozen and the timeline warns on the sketch.
`Fission180Tests/headless/lost_references_check.py` (15 cases, 6 of them failing on the code
before), `test_refind.py`, scenario `lost_references_edit.py`.

## Picks made while a preview is built (2026-10-16, the Pi 5 case test)

The dialog takes clicks from FreeCAD's selection 30 ms after they happen and then makes the
selection show exactly its picks (`_sync`: clear, add). When the first preview appears, the
part turns see-through and `_sync` runs again; a click that had come in meanwhile was wiped
before the dialog read it: one edge of several quick clicks was lost (three lid corners
clicked, two taken), and on CI's slow machine one of seven edges clicked a step apart
(`inspect_analysis_curvature`, CI #136). `_sync` now keeps what FreeCAD selected or
unselected since the dialog last looked, while such clicks are waiting. The corners of short
edges are covered by the selection fall-through (`parity/selection.md`).

## Known gaps (shown greyed in the dialog with the reason, never faked)

| Fusion option | Why not |
|---|---|
| Continuity: Curvature (G2), tangency weight | Kernel. OpenCASCADE's `BRepFilletAPI_MakeFillet` builds rounds of circular section, tangent (G1) to the faces: its section shapes (`ChFi3d_Rational`, `ChFi3d_QuasiAngular`, `ChFi3d_Polynomial`) are all circular-arc forms, and FreeCAD's Python does not reach that choice anyway. A curvature-continuous blend needs a new algorithm (a conic / G2 section swept along the edge, e.g. with `GeomFill`): kernel work (outline 9.2) |
| Corner Type: Setback | Kernel. `BRepFilletAPI_MakeFillet` has no setback distances; where three rounds meet it fills the corner itself (a box corner with three rounds gets one spherical face, measured). Needs a corner builder of our own. Asymmetric rounds of two distances meet at a box's corner in creases where their surfaces cross (above), not in Fusion's smooth setback patch |
| Chamfer Corner Type: Miter, Blend | Kernel. `BRepFilletAPI_MakeChamfer` closes a corner where chamfers meet with one flat face only (three chamfers at a box corner: one triangle, measured) |
| Full Round of a curved rib, or a centre face with tangent faces | Not built: Fission 180's full round takes a flat centre face between two flat parallel walls (a straight rib or wall). Others are refused with the reason |
| Press Pull on a variable round or a full round | It has no single size to edit: Press Pull pushes that face like any other. On an Asymmetric round it edits Distance 1 (its box says "Distance 1 (set n)"); Distance 2 is edited in the dialog |
| Radius points driven by a formula | A radius point's position and radius are plain numbers (a formula typed in is worked out once); each set's size does follow a formula |
| Window (drag-box) selection of edges inside the dialog | Not handled specially yet |
| A formula shown *inside* the value box | FreeCAD's number box can only show the number: the formula is listed under the boxes (as in Extrude) |
| Edges of several bodies in one fillet | One step belongs to one body: edges of another body are not picked (they do not light up) |
| Fusion draws no seam line on a cylinder | Same since 2026-12-18 (`seam_view.py`): the seam of a round boss is not drawn, so a click there picks the round face; the boss's end circles are edges as before (a fillet on the top circle works: `seam_edges_check` C) |

## Tests

- Scenarios (real clicks, keys, drags; any Report-view error fails them):
  `Fission180Tests/gui/scenarios/fillet.py`, `fillet_chamfer.py`, `fillet_features.py`,
  `fillet_chain.py`. Volumes are checked with hand-derived formulas (`gui/blend_steps.py`).
- QA scenarios (22 paths, a beginner's and a power user's habits): `fillet_qa.py` (nothing
  picked, values before picks, Esc mid-pick, fast typing, far / negative drags, three
  timeline edits with undo/redo, E / Q / F / Ctrl+S inside the dialog, save-close-reopen-edit),
  `fillet_qa_part.py` (a part built with sketches, extrudes, Press Pull, a pocket and a chamfer,
  then its first extrude made taller; history edits and an insert with the marker rolled back;
  a two-solid body; a radius from a parameter), `fillet_qa_chamfer.py` (wrong values and
  angles, Flip, a drag through the edge, two edits, undo/redo, reopen, a chamfer round a hole,
  F inside Chamfer), `fillet_qa_more.py` (marking menu, two designs open, two bodies, keys in
  the radius box, the x button, Ctrl+Z in an edit, timeline Delete, empty design, a Press Pull
  edited under a fillet, the design closed under the dialog).
- Golden models `blend_*` (ops `blend_fillet`, `blend_chamfer` in the builder; same code as the
  dialogs): face pick, feature pick (inside + outside round), tangent chain on a slot, edit,
  Press Pull on a dialog-made fillet, two distances + flip, distance and angle; and
  (`fission180/ai/ops/blend_ops.py`: ops `blend_insert`, `blend_edit`) a chamfer inserted before a
  fillet with the marker rolled back, a fillet edited to trim a later chamfer's edge.
- Unit tests: `Fission180Tests/unit/test_blend_core.py`.
- Part 2 scenarios (real input; volumes and sizes measured on the part):
  `fillet2_sets.py` (two radius sets in one step: "+", each set's arrow and value box, a
  drag of set 1's arrow, Enter in set 2's box, a radius too big for its set refused with
  the set named, undo/redo, edit and pick a row, Esc, save / close / reopen / edit),
  `fillet2_chord.py` (Chord Length 3 on a 90° and a 120° edge of one set, measured on the
  part; the arrow drags the chord; too big refused; undo/redo; edit), `fillet2_variable.py`
  (start / end radius, a point added by clicking the edge, its position and radius typed,
  Add Point and ✕, a point's arrow dragged, Enter in its value box; radii 1 / 3 / 1.5
  measured; save / reopen / edit; an end radius of 0 refused), `fillet2_rule.py` (Rule
  Fillet All Edges of the Extrude picked in the timeline; Rounds off refused with the
  reason; a hole drawn later in its sketch gets rounded rims; edit the radius),
  `fillet2_full_round.py` (a rib's end and a bar's end as two full rounds, a top face
  refused, undo/redo, edit, ✕ of a row, Esc), `fillet2_chamfer.py` (chamfer sets: Equal and
  Distance and Angle with Flip, measured; greyed corner types; edit each row; Cancel),
  `fillet2_chain.py` (Tangent Chain on / off on a slot, Variable on a closed chain refused,
  Variable with Tangent Chain off, G2 / Setback greyed), `fillet2_component.py` (two sets on
  a body inside a component made by Extrude > New Component), `fillet2_edit_later.py` (a
  plain fillet with a chamfer after it edited to two sets: the step changes kind in place,
  the chamfer keeps its edge, one undo step; Press Pull on set 2's round edits its radius).
- Part 2 golden models (`fission180/ai/ops/fillet2_ops.py`: ops `fillet_sets`, `rule_fillet`,
  `full_round`, `blend_radius_expect`): `fillet2_two_sets` (saved and reopened),
  `fillet2_chord_90_120`, `fillet2_variable_points` (radius read off the part at 3 places),
  `fillet2_tangent_chain_off`, `fillet2_sets_tangent_chain_each`, `fillet2_rule_all_edges`,
  `fillet2_rule_between_follows_edit` (the boss is made wider after the rule fillet),
  `fillet2_full_round_rib`,
  `fillet2_chamfer_sets_angle_flip`, `fillet2_presspull_set_radius` (Press Pull on set 2's
  round): analytic; `fillet2_face_and_its_edge_in_two_sets` (a face in set 1, one of its
  edges in set 2: measured against FreeCAD's own Part Fillet with the same radii).
- Part 2 unit tests: `Fission180Tests/unit/test_fillet_core.py` (chord to radius, the variable
  law and how a chain is cut at its points, rounds / fillets, Distance and Angle as two
  distances, full round, the settings; since 2026-12-15 the runs of a Variable set, their
  laws and one radius at every corner, Asymmetric's Distance 1 face and its conic section),
  `test_fillet_live_core.py` (Asymmetric's band on the conic).
- Variable on several edges, Asymmetric (2026-12-15): headless
  `Fission180Tests/headless/fillet_variable_asymmetric_check.py` (run by
  `unit/test_fillet_variable_asymmetric_freecad.py`: Luca's triangle 1 → 1 = the constant
  fillet, 1 → 3 round the loop and on an open chain read off the part at the corners, separate
  edges, points on the second run, a circle with Start ≠ End refused; Asymmetric on a box edge
  and in an inside corner with Flip measured to 1e-6 and tangent, the triangle's top, equal
  distances = the constant fillet, refusals, two sets, the step saved and reopened, Press
  Pull's property, the live pictures, and bug 5's feet drawn only while on the ledge);
  scenarios `fillet2_edge_gone` (an edge of a Variable set is gone: its dialog), `fillet2_variable_multi`
  (Luca's picks, real clicks) and `fillet2_asymmetric`
  (two distances, Flip, the arrow, the value box, OK, the step reopened; since 2026-12-16 two
  more edges clicked to make a corner of three, previewed without a refusal, and equal
  distances = the Constant round with its ball corner); `fillet2_chain` updated (Variable on
  the slot's loop builds with Start = End).
- Asymmetric corners (2026-12-16, the verifier's cases): headless
  `Fission180Tests/headless/fillet_asymmetric_corners_check.py` (run by
  `unit/test_fillet_asymmetric_corners_freecad.py`): 2 / 2 on a box's 12 edges = Constant 2
  (and 3 / 3, flipped; 1.5 / 1.5 on a triangular prism's upright edges = the round of radius
  1.5 tan 30°); 2 / 3 on three edges at a corner, the top 4 + upright 4, all 12 (flipped, and
  0.5 / 4); a triangular prism's 9 edges and a hexagonal prism's top + upright edges (corners
  of 60 and 120 degrees); two Asymmetric sets of other sizes; Constant 2 + Asymmetric 1 / 3 in two sets both
  ways round and the real limit there (19.9 fits, 20.5 too big); a pocket's three-edge corner
  and its 8 inside corners: each a valid solid passing OpenCASCADE's check of booleans, every
  round at its distances within 1e-6 and tangent, the volume between the Constant rounds',
  nothing outside the D1 × D2 boxes, one meeting point at each corner of three; 9 / 12 too big
  on the 20 mm box; the L block still refused with the reason; the AI refusing a set without
  both distances.

## Lessons for other dialogs

- **A document made and closed while a dialog's undo step is open can end that step.** The
  dialog's `doc.openTransaction(...)` also sets the application's active transaction; a
  throw-away document that then changes joins it, and closing that document ended the
  transaction for every document: the dialog's step was committed half-way and FreeCAD
  opened a "Delete" step of its own for the rest (Ctrl+Z after OK left the old fillet
  behind). Set `UndoMode = 0` on a throw-away document right after making it.
- **A check box without text toggles only on its tick square**: a test (or a person) that
  clicks the middle of a wide one does nothing (`fillet2_steps.click_check`).

- View-property changes (`Visibility`, `Transparency`, `Selectable`) made while a dialog's undo
  transaction is open are recorded in the undo history: a Ctrl+Z / Ctrl+Y replays them. Use
  PartDesign's `ViewObject.makeTemporaryVisible()` and Coin node fields instead, and put them
  back exactly.
- FreeCAD lets Ctrl+Z run while a task dialog is open; it commits and undoes the dialog's own
  transaction. Watch `slotUndoDocument` / `slotRedoDocument` and end the dialog.
- Esc pressed over the 3D view does not reach a Fission 180 task dialog (FreeCAD only handles Esc
  when the task panel has the focus): listen for `SoKeyboardEvent` on the view.
- A failing PartDesign recompute prints "Label: reason" to the Report view. Check first with a
  kernel call (`shape.makeFillet`), and mute the console observers around the preview recompute.
- A see-through shape that shares faces with an opaque one flickers (z-fighting): raise the
  opaque view provider's own `SoPolygonOffset` (a node added at the root is overridden).
- **FreeCAD's number box (`Gui::QuantitySpinBox`, `taskui.DistanceField`) reads a number
  without a unit in the unit it is *showing*.** Below 0.1 mm it shows micrometres, so after
  a value of 0.01 mm the next "1.5" typed became 1.5 µm. `blend_field.ValueField` reads the
  typed text itself (a bare number is in the design's units). Its `autoNormalize` swallows
  the first Enter after a sum ("2*0.25"): set the property to False.
- `QTest.mouseDClick` never releases the button: Qt then believes the left button is held,
  and a dialog that ignores keys while a handle is dragged ignored Esc. A person's
  double-click is press, release, double-click, release (`widget_input.double_click`,
  `blend_steps.timeline_double_click(title, click_first=True)`): on the timeline the first
  click also selects the step, which a dialog must cope with.
- A PartDesign feature inserted in the middle of a body (marker rolled back) or an edit that
  trims an edge breaks later dress-ups whose element name no longer resolves. Keep their
  edges as geometry before the change and find them again after it (`blend.References`).

## Wave 7, the book parity report: blends the kernel refuses in one run (2026-11-11)

- **Fusion fails the whole fillet / chamfer when one edge fails**, and its message does not
  say which edge (Forum: "Fillet Error on Body with Multiple Edges", "Why can't I fillet
  this edge?"; users fillet the edges one by one or in another order). So a whole-body
  selection does **not** skip edges here either. What Fission 180 adds: when the one run of
  OpenCASCADE fails, `fillet_robust.retry` builds the same solid by another route (through a
  modeled thread, on the refined part, group by group of edges that do not touch), and when
  nothing works the refusal says how many edges are in the way and how short the shortest
  is ("3 of the 71 edges cannot be bevelled at this size (the shortest of them is 0.0004 mm
  long); the other 68 can").
- **A chamfer / fillet after a modeled thread** (Forum + Book, see hole-thread.md): built on
  the part under the thread (`thread.blank`), the grooves cut again. FreeCAD's own Fillet /
  Chamfer step cannot do that, so the dialog (and a timeline move: `fillet_sets.rescue`)
  uses Fission 180's step.
- Not reproduced on stand-in parts (the book's models are not ours): the 20 mm chamfer
  "limited to 1.79 mm" (Tensegrity), 0.5 mm on all 71 edges, the 0.04 in chamfer on two
  flat faces. On stand-ins built from the report's text the kernel builds them in one run.
  The benchmark `Fission180Tests/headless/blend_benchmark.py` holds the stand-ins.
- Still the kernel's: a fillet along an edge whose two faces become tangent somewhere (the
  Tesla Turbine's tube leaving the housing at a tangent: no size works, and the kernel takes
  20 s to say so); a face that two rounds use up exactly (4 mm on both sides of an 8 mm
  face: held at 3.99 mm, and the dialog says so in its blue note).

## Wave 7, second builder (branch `sf/book-modify-b`, 2026-11-11)

The entries above marked "not reproduced on stand-in parts" were reproduced on the book's
own parts, rebuilt from the report's step lists (`sessions/book-modify-b.md` says how each
dimension was found), and fixed:

| What | Fusion (source) | Fission 180 now |
|---|---|---|
| A chamfer / fillet that runs past where a face next to its edge narrows (the Tensegrity Tower's 20 mm chamfer in the arm's inner corner) | Builds it: the book's step (**Book**) | Built from its cross-section swept along the edge (`fillet_section.py`) when OpenCASCADE's own blend stops (it stopped at 1.79 mm: where the frame's top face narrows to the spoke). Only where both strips it lands on lie on the edge's two faces: nothing hangs in the air |
| Two rounds that use up the face between them exactly (the Carabiner: 4 mm on both edges of an 8 mm face) | Builds it; the book's step uses 4 mm (**Book**) | Builds as typed (the same route): the rounds meet in a line. It was held at 3.99 mm. Still held just under, and said, when the picked edges also include the face's short end edges (three rounds meeting in a ball corner) |
| Window-pick the whole part, then Chamfer (the Tensegrity, the Drone) | "Select Through: selects hidden objects in Window or Freeform selection" (**Autodesk**, selection filters help); a window drag outside a command takes faces, not edges (**Forum**, an Autodesk engineer in "Can't select edges and vertices with window selection"). So the chamfer gets every edge. Whether Select Through starts on: the book's step only works if it does (**Book**) | The window drag takes what the view shows (Select Through starts off: `parity/selection.md`, shell's). On such a pick OpenCASCADE fails at every size, where a filled inside corner and a bevelled outside edge meet beside an unpicked edge; Fission 180 builds such a group in two runs, inside corners first (`fillet_robust._in_turn`), only where OpenCASCADE's one run builds that corner at no size: where it builds it at a smaller size, the two runs drew each round on its own, cut flat at the shared corner, at a size that does not fit together (Luca, 2026-12-15: a prism's vertical edge and its foot on a cylinder's top, 3.59 mm each alone, 1.97 mm together), so there the size is limited like any other; on that prism the limit was the 2 mm ledge, and the one run of both on the part with the ledge made longer, cut back by the wall, now builds them up to the vertical edge's own limit (`fillet_robust._overhang`, scenario `fillet_corner_limit`). What exactly Fusion's corner looks like there: **Guess** (ours differs from OpenCASCADE's one-run corner by 0.08 mm3 at 0.5 mm) |
| A size that does not fit | Fails the feature (**Forum**, see above) | Held at the largest that fits, and said (Luca, 2026-10-21). The note is no longer lost when another route than the kernel's one run builds the held size |
| How long a refusal takes | - | A second or two: `fillet_robust.first` refuses before the kernel is asked what has nowhere to land (the blend would run past a face's end or over a hole's rim: OpenCASCADE builds no such blend, `.probe` experiment in the session log) and edges whose faces run into each other at an end; the kernel took 2 to 25 s to give up on those |
| An edge whose two faces become tangent at one end (a tube leaving a round housing level with its top) | Not found. The book's fillet on the Tesla Turbine's inlet works, but the report does not give the tube's size, so whether its edge is of this kind is not known (**Guess**) | Refused at once, with its own words (no size will do; not "too big", so no search for a limit starts). OpenCASCADE builds none at any size |
| A round on an edge that ends on a tube's end face it runs past (the Tesla Turbine's inlet: the tube starts in the middle of the housing's top, its end face stands 3.2 mm above the housing, the book's round is 0.25 in) | Builds it: the book's step (**Book**); the round ends flush with the plane of the tube's end face (**Guess**: how Fusion ends a round at a face its edge ends on) | Built (`fission180/fillet_runout.py`, right after OpenCASCADE's one run fails, before the other routes): the round is built on the tube's cylinder passed right through the housing's (two whole cylinders, nothing else: OpenCASCADE builds that at every size, in a tenth of a second), and its fill on the near side of the end face's plane, next to the picked edge, is added to the part; for a face the tube leaves that is not a cylinder, on the part with the tube made longer past its end, cut back. The round ends flush with the end face's plane. It is one face on the replay's housing; on the same housing built by sketches (golden `book_tesla_inlet_round`) it comes in two faces, split where the tube's seam crosses it. OpenCASCADE refused it at almost every size, on the part as built and on the same part built clean, and built 0.16 to 0.2, 1.13 to 2.68, 10 and 12 mm by chance: a part a few digits apart (as reopened) built other sizes, so "it sometimes built after reopening". Where OpenCASCADE builds it (10 mm) the route's solid is the very same; the 0.25 in round adds 2068 mm3, half the round of the tube passed through (`Fission180Tests/headless/fillet_runout_check.py`). The same in fresh designs, after reopening, whatever size was tried before. 0.15 and 0.1 mm build too, checked against the through tube's round (they were refused while the round was built only on the part with the tube made longer, where the cut back on that part went wrong at those sizes). Above 12.79 mm the round runs off the tube (radius 13.84 mm) and the size is held there. Picking one of the junction's two edges (the sketched housing) rounds the whole junction, the same solid as both picked: OpenCASCADE's blend goes on along edges that run on into each other smoothly, as Fusion's Tangent Chain (on by default) does. The step a dialog makes after its check builds nothing again (the kernel's refusal and the route's solid are remembered): the golden's AI step 10 s -> 3.8 s |
| A part that is not clean (edges off their faces after a boolean of faces that touch along a line: the Tesla housing with a tube wider than the ring) | Its kernel does not leave such parts | The blend is built on a copy with tolerances widened to 0.001 mm (`fillet_robust._loosened`): the 0.04 in chamfer on the housing's flat faces builds |
| A round on an inside corner wider than the face it lands on (rounds on the foot of a prism standing on a cylinder's top, R7.5 on a 2 mm ledge) | Builds it: each round overhangs the ledge and is cut flush by the cylinder's wall, corners included; where two rounds meet round the prism's corner they meet in a crease (Luca's screenshot of Fusion, 2026-12-15) | Built the same way (`fillet_robust._overhang`, after every other route): the ledge is made longer past its rim near the picked edges, OpenCASCADE's one run builds the blend there (with its own corner where an outside edge is picked too: the prism's upright edge with its foot), and everything past the cylinder's wall (the face beyond the rim, extended) is cut off again (`fillet_section.extension`); where the one run fails even so, the fill is swept from the section, mitred at the corners and trimmed the same way (`fillet_section.overhang`). Chamfers too. A size is limited only where even that cannot be made (the round would stand on neither face). Not for outside edges: a round deeper than its face is tall is still held at the largest that fits (Luca's decision). Checked against the volume worked out another way (`Fission180Tests/headless/fillet_overhang_check.py`) |
| A blend OpenCASCADE builds that counts as valid but needs edges at millimetre tolerances (the same prism's three feet at 1.5 to 3.59 mm: its corners bit into the prism's upright edges; a later boolean with it came out empty) | - | Not taken (`fillet_robust.blown`): the other routes build it |

| Rounds of a foot just past its ledge (a 10 x 10 prism near the rim of a cylinder 60 across: the ledge 3.58 mm at the foot's ends, 4 mm in its middle) | Builds every size the trimmed round can make (**Guess**: as for wider rounds, above) | Every size builds (the independent verifier, 2026-12-16). 3.589 to 3.595 mm were refused, "Largest radius that fits here: 3.58 mm", while 3.585 and 3.6 mm built: the round meets the wall a hair above the ledge (a true edge 1.3e-5 mm high), and with every tolerance raised to 1e-5 mm its two ends overlapped, so OpenCASCADE's check of booleans called it "too small". Smaller tolerances are tried next (`fillet_section._checked`, CLEAN_TOLS). After one refusal every size up to 4 mm was refused too: a group that failed at one size was taken to fail at every larger one; now only at that very size (`fillet_robust._by_groups`). `fillet_overhang_check` Body4 (3.585 to 14.9 mm, against the round on a wide ledge cut back; one size after the other; the AI) |
| Asymmetric on a box's top edges with Constant on its upright edges, the Constant radius between the two distances (1 / 2 and 0.9 to 1.9 mm) | Builds it (Fusion meets the sets at the corner with its own patch: **Guess** for its exact shape) | Builds (the independent verifier, 2026-12-16): it was refused, "Largest radius that fits here: 0.78 mm", while 2 to 3 mm built. OpenCASCADE's booleans gave nothing to cut where the upright round touches a top round at a point (both tangent to the side face there); they are run again with a fuzzy value (1e-6, then 1e-5 mm) and such a result is kept only when the volumes add up, the middle of every round is gone and the check of booleans passes (`fillet_section.asymmetric`). If they still fail, the refusal says so (OpenCASCADE could not cut the round in) instead of "too big" with a limit. The corner is the two rounds meeting in a crease, the upright round between them. `fillet_variable_asymmetric_check` (point by point against the part worked out without OpenCASCADE) |
| A fillet / chamfer at one end of a modeled thread after the other end was chamfered (a bolt chamfered at its top, then rounded at its bottom) | Builds it (**Guess**: the thread runs out at both ends in Fusion's modeled threads) | Builds (the independent verifier, 2026-12-16: no size was built, 0.2 mm included, and the refusal said "use a smaller size"). The route through the thread (the blend on the part under the thread, the grooves cut again) worked only when the step right before the blend was the thread; now the fillet / chamfer steps between them are built again on the part under the thread first (`fillet_robust._blank_with_blends`; checked: with the grooves cut it is the step's own solid). Not for a step between that picked faces, a Rule Fillet or a Distance and Angle chamfer: those are refused as before. `fillet_thread_ends_check` (both orders, point by point) |
| The rim of a modeled tapped hole, one hole or a pattern of them; an edge a modeled thread runs out through when cuts, holes, joins or patterns were made after the thread (the Pizza Cutter's Wheel Bracket) | Builds it (**Book** for the bracket; **Guess** for how the grooves meet the round) | Same (2026-12-21): the steps since the thread are built again without the grooves (a tapped hole drilled plain), the blend made on that, the grooves cut again; used only when that part with its grooves cut is the part being blended (`fillet_robust._under_threads`). Before, no such edge could be rounded or bevelled at any size |

Benchmark (`Fission180Tests/headless/blend_benchmark.py`, the book's parts added): built by
OpenCASCADE's one run 7 of 21, with the routes 17 of 21. The four that are refused: the first
builder's two stand-ins (micro-steps of 0.5 micrometre: "the bevel would run past the end of a
face" on 20 of 116 edges; a tangent tube), the Tesla housing with the tube's top level with
the ring's (tangent), and the junction fillet on the Tesla housing with a tube wider than the
ring (1 of its 3 edges; that part is not clean).

Scenarios: `book_modifyb_tensegrity` (25 checks), `book_modifyb_carabiner` (22),
`book_modify_fillet_limit_note` (18, changed: 4 mm builds, 5 mm is held at 4 and said).
Golden: `book_tensegrity_corner_chamfer_20` (analytic), `book_carabiner_full_round_4`.

