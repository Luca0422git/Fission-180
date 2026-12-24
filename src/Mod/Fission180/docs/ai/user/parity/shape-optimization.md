<!-- A copy of docs/fission180/parity/shape-optimization.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Shape Optimization (outline 7.18)

A study type of the Simulation workspace (`parity/simulation.md`). Spec: `docs/fission180/dev/briefs/next-shape.md`; for people:
`docs/fission180/shape-optimization.md`. Fusion's behaviour is from Autodesk's public help and lessons, read through search
results (autodesk.com cannot be opened from the build machine): rows marked G are guesses.

Files: rules `shape_study_core.py`; the study's setup as geometry `shape_setup.py`; study, job and result `shape_study.py`; the
check `shape_study_check.py`; the body in a program beside this one `shape_study_make.py`; Create Body `shape_study_body.py`;
dialogs and commands `shape_study_ui.py`; the 3D view and the card `shape_study_view.py`; AI tools `ai/catalog/shape_tools.py`,
`ai/actions/shape_actions.py`. Engine: `voxel_core.py`, `shape_opt_core.py`; smooth body: `voxelize_core.py`, `voxel_body_core.py`,
`voxel_solid.py`. Tests: `test_shape_study_core.py`, `headless/shape_study_check.py`, `gui/scenarios/sim_shape_optimization.py`.

| # | Fusion | Fission 180 | |
|---|---|---|---|
| S1 | A study type of its own; materials, constraints, loads, load cases as in Static Stress | Same dialogs and items. Refused with the reason: Remote constraint, connectors, thermal loads, a prescribed movement other than 0, Angular Global Load, point masses, Solve Configurations (one configuration at a time) | |
| S2 | Works on one body or several | One body: the one that is held and loaded; more are refused with a sentence | G |
| S3 | Preserve Region: box, cylinder, sphere, placed with a click on a face, edge or corner, sized by hand | Same, the size taken from the pick when nothing is typed; also **faces with a depth** | |
| S4 | A switch keeps what is held or loaded | "Keep what is held or loaded" in Shape Criteria, on; how deep: two cubes unless typed, one layer of cubes at least | |
| S5 | Symmetry planes, up to three | The three middle planes of the part, each on or off, drawn on the part | G |
| S6 | Criteria: a target mass in %, the stiffest shape for it; 30 % at first | Same; also a weight in g / kg / oz / lb, or the lightest part with a safety factor (15 at most: a check counts no further). "May move" holds the check of both goals to a largest movement | |
| S7 | Maximum member size, minimum member size | Thinnest rib; no thickest one | G |
| S8 | Mesh size | Detail: Coarse, Medium, Fine: about 15,000, 60,000, 200,000 cubes of material | G |
| S9 | Solves in the cloud, for tokens | On this computer, free, Cancel at any moment; the material is seen going away on the model | |
| S10 | Load Path Criticality, 0 to 1, with a slider that takes elements away; the mass ratio | **No slider**: nearly every cube ends as material or none, there is no honest scale between. Another weight is another solve. The colours are the stress estimated on the cubes, said so | |
| S11 | Promote: a rough mesh to draw a new part over | A closed smooth solid with the original's own flat and round faces, as one step of the timeline; or the fine surface as a mesh body | |
| S12 | The help says the result carries no stresses and needs a stress study of its own | That study is run by the solve itself (Gmsh, CalculiX, the same loads found on the new body by where they are, never by face name) and given to the person with Create Body | |
| S12b | - | A mesher that refuses the new body gets three other element sizes, then one try without evening out the elements; then "not checked", without a number. A highest stress at a sharp inside corner of the part itself is named as one, with the advice to round it; under 1.5 times the wanted safety factor it is amber, also when two meshes agree. A body made from a result that is not good carries that in its name | |
| S13 | Results out of date after a change | Same; Create Body then asks for a new solve; a body made before stays | |
| S14 | (Generative Design: how it is made) | Made: any way, 3D printed without supports, milled, cut through | |

## How the numbers are proven

A pass by less than twice the wanted safety factor is checked again on a finer mesh, and the lower number counts: one mesh alone cannot say how far
it is off. It was 1.25 times, until a bar with a slot passed with 3.76 where 3 was asked: its rounded corners, 1.6 mm, were hardly seen by elements
of 2 to 6 mm, and finer meshes gave 3.05 and 2.93. On Windows the first mesh came out a little different, and the same bar was red. The twice rests
on the bodies measured so far, not on a theory: from the first mesh to the last, the safety factor fell by up to 1.58 times.

**The edge of what is held.** A face held rigidly stops being held at its edge all at once. Some loads make a calculated stress there
that has no highest value: every finer mesh finds a higher one (theory for steel: 1.22 times with elements half as big). Others make
one that is real. The check meshes those edges finely (a tenth of a hole's radius or of its length, the smaller; of a flat face's
smaller side), looks at the highest stress outside a narrow band round them (a quarter of the radius or length, a fifth of the smaller
side), and counts the edge itself with **at most a tenth more than that**. Two solves, the second with elements half as big, say
whether the mean stress along the edge settles: grown by up to 2 %, the edge counts in full, from 10 % on only with the tenth, evenly
between. What could not be compared counts in full. The band goes round the edge only: the rest of the held face counts always, so a
hold that is too weak in its middle is still found.

Why this way: one node's highest stress is chance (on one body it grew 1.11, 1.22 and 1.14 times from mesh to mesh), and an earlier rule
that let its growth decide gave the same part a safety factor of 1.7 or 2.4 depending on the mesh. The mean along the edge is steady
(1.004 to 1.03 where the stress is real, 1.17 to 1.26 where it is not), and a real peak runs along the whole bore, so at least nine
tenths of it are outside the band. The limits were set on plates with holes of 2, 4 and 10 mm radius loaded in nine directions, held flat
ends of three sections and two free-formed bodies (`held-rim-nodes.md`). The price: up to a tenth of the strength is given away where the
edge is not real. Not covered: moments and twist, two holes that share a load. The Static Stress study Fission 180 gives you
with the body does not do this: its number at such an edge depends on its mesh. Checks: `FISSION180_SHAPE_ONLY=rims,hold`.

**The creases of the new skin.** The solid is the smooth shape drawn with flat faces of 1 to 3 mm. In an inside crease between two
of them the calculated stress has no highest value (on one body 85, 108, 156 and 246 MPa on four meshes), and the part, which is as round
there as the shape, does not have it. So there no single point counts, but the mean over the skin round it, on each side as far as 0.2 of
that face's own width; the highest such mean along all creases is the number (108 and 108 MPa on the last two of those meshes). The rest
of the skin and everything that is the original's or a kept body's count point by point.

The 0.2 was chosen on arcs of 5 mm radius drawn with faces that turn 5 to 60 degrees, and tried once on others, against the same shape
with the true arc, with elements shorter than 0.3 of the narrower face:

| | one point | the mean |
|---|---|---|
| Radius 5 (chosen on these, 156 cases) | 7 to 215 % too high | 1.2 % too low to 19 % too high |
| Radius 2 (100) | 10 to 256 % | 4 to 25 % too high |
| Radius 10, up to 25 degrees (54) | 12 to 79 % | 2 to 14 % too high |
| Unequal faces, 5 and 20 to 30 and 60 degrees (126) | 20 to 183 % | 1.8 % too low to 13 % too high |
| Faces wider than half the thickness of the part (124) | 11 % too low to 182 % | 16.6 % too low to 12 % too high |
| Creases of 62 to 90 degrees (72) | 11 % too low to 299 % | 32 % too low to 10 % too high |
| Three dents of flat faces in a block against the true ball (8) | 5 to 45 % | 3 to 18 % too high |
| Two bars with a groove of flat faces, inside and outside corners at once (6) | 33 to 73 % | 18 to 24 % too high |

Arcs are the kind case: a hole pulled so that a flat side lies where it is loaded most (24 December 2026, 39 cases: holes of 2 to 16 mm
drawn with 4 to 12 flat sides in a part 10 to 20 mm wide, against the round hole of the same area) shows more. How many times its mean the true stress is:

| Turn of the crease | highest that was needed | what it counts with |
|---|---|---|
| 30 degrees and less | 0.96 | 1 |
| 36, 40, 45 degrees | 1.07, 1.05, 1.07 to 1.15 | 1.08, 1.13, 1.20 |
| 60 degrees | 1.35 to 1.59 | 1.45 |
| 72 to 90 degrees | 1.82 to 2.07 | 2 |

Between those the factor goes in straight lines, so no step makes the number jump from one body to the next. Faces wider than half the thickness
of the part add up to 0.30 (all of it from 0.9 of the thickness on; the higher numbers in the table are such faces, and so is the
worst shallow one, 1.23 at 35 degrees).

A corner that stands alone is another case: nothing rounder is drawn beside it, so the hardest place cannot lie between two of them. Measured
the same day on 48 single notches (2, 5 and 10 mm deep circles, 45 to 90 degrees, the corner at the hardest place and 15 and 30 degrees
beside it, pulled and bent, against the round notch through the same three points):

| Turn | highest that was needed | what it counts with |
|---|---|---|
| 45 degrees | 1.46 | 1.50 |
| 60 degrees | 1.46 | 1.50 |
| 75 degrees | 1.51 | 1.55 |
| 90 degrees and more | 1.75 | 1.75 |

Wide faces are in there, so they add nothing; and it never counts with more than one of a row does. Alone means: on both sides the skin goes
on for a face's width beyond the corner's own two faces without another inside crease of 15 degrees. In doubt it is one of a row.

So the factor lies above every hole, notch and corner that was measured, and a test keeps those 108 points and compares them. Up to
1.1 the number counts as settled. Above that nobody can say whether the part has that stress: if it passes with the factor, it
passes. If it passes only with the mean itself, the card is amber and gives both numbers. If the mean fails, it is red. Not measured: more
than 90 degrees, and faces narrower than 0.17 mm (they count at least 2 times).

Where the new skin meets a flat face that stays, in a corner of more than 30 degrees, the corner is real and its stress has no final value
either. Its mean counts 1.5 times, always "not settled": as much to spare as at a sharp corner that a person drew. Beside a round face the
same mean is taken, on both faces as far as on the flat one (at most 0.2 of the round one's radius), and it counts with the factor of its turn from the first table;
a single point there climbed without end (24 December 2026, a bracket: 487, then 954 MPa). On a printed bracket the rule gives
65.6, 66.4 and 68.5 MPa on ever finer meshes, its smooth form 63.0 (one point: 80, 98, 164). A held edge is compared with the mean, not
with such a careful number.

A mean speaks for the skin and for nothing else. The edge of a hole of the part itself, where a crease of the skin runs into it, counts
point by point like every place on such a face (a hole of 6 mm in a web of 4 mm with creases of only 8 degrees: safety factor 1.40 on the finer mesh, where
the mean of the skin round it said 2.51). Right at that end the crease has no final value: not settled, up to 2 times its mean.
Every crease is looked at with its factor, not only those where a node is high: a steep one can be the weakest place although
the highest node is elsewhere.

**Splinters and small faces.** The shape is made from cubes, and nothing much smaller than a cube is in it. A face that is only a splinter
says nothing about the shape, but its two creases would count with next to no mean and next to no turn. So no mean reaches less far than
0.1 of a cube, and where a face is narrower than that, the corner is judged across it: the whole turn, and the faces beyond. The mean
is taken over small pieces of the skin, only as small as the reach at that place asks for: a long crease in sections one after the other, each
end by itself with the size of the small face there, and long splinters cut across. (With one size for a whole crease an ordinary edge of
7.2 mm with a tiny face at one end took more than 200,000 pieces, and a grown form of 43.29 g was red for it on 24 December 2026.) Should a
place still take more than 200,000, it cannot be judged. That is said, in amber, but only where it could decide: when twice the highest
single point there would still pass, there is no doubt and no word about it. Every triangle that comes within reach counts: until the same day
they were looked up by their middle, and a long one beside short ones could be missed (one mean in thirty was off, by 16 % at most).

**A second check that is one.** A smaller element size alone can leave the mesh as it was, where the held edges and the round faces set
it. So the finer check puts elements less than half as long at the places the first numbers came from and at those within a tenth of
them, turns half as far per element, and then compares the lengths at the place that decides now with those that were there before: not at
least a quarter shorter, it is meshed once more with that place too; still not, there is no second answer, and the card says "could not
be checked on a finer mesh", in amber. A place far from deciding, or one that has the smallest elements there are, does not stop it. Long
elements beside an inside crease between two flat faces of the new skin read the stress there far too low (one body: 85 MPa, then 108,
156 and 246). So when the elements at the highest stress are longer than 0.2 of the narrower face there, which is as far as the mean reaches, a pass by less than 1.5 times is
checked a third time too. A crease that is not the highest place yet can be too (a body of 40.5 g: 2.32 at one corner, then 1.58, 1.54 and 1.54 at another, whose elements
had been too long). How much such elements hide was measured on 128 creases of four grown bodies, on an earlier mesh against the last one: up to 0.3 of
the face the mean read 0.85 of the later one or more, with longer ones as little as 0.54, whatever the turn. So there is no green while a crease with elements longer than
0.3 of its narrower face shows less than 1.9 times the wanted safety factor. A second look is also made for "somewhere between 1.80 and 2.53": from such elements neither number can be trusted. That goes for each load case by itself, and the next mesh gets shorter elements at every such crease and at those under 2.2 times (the 40 weakest, within the size below) and keeps those of the mesh before. (2.2: a crease that shows 1.89, 1.905 and 1.90 times on three meshes would turn the verdict each time.) A third mesh is made only when the number itself is still
the mean of a crease with too long elements, or one under 1.9 times is still left. So is one when the second still says "somewhere between" and the elements at that very place are too long. After the third, a last mesh is made only when nothing else stands between the body and green than such creases: shorter elements there, all the rest as it was. What is unclear then stays amber: "settled ..., but a small inside corner elsewhere is still measured too coarsely to rule it out". A held edge that has settled is no reason. (Small elements at every
steep corner from the first mesh on would cost 2.5 to 2.9 times the nodes, and were left out.) If the body lost more from the first to the second mesh than what is left to the limit (2.43, then
2.19 of 2 asked: 11 % lost, 9.5 % left), a third mesh is made; each load case is looked at by itself. When that is still so there, or it cannot be made, it is no pass: amber, "it still got worse
with every finer mesh". "Lightest" then tries a stronger part: up to five, each asked for a little
more than what was missing (5, 10, 20 %; 5 % when only the careful margin of a crease was missed), and the best of all is kept, never just
the last. When the one that holds has more than 1.5 times the safety factor asked and weighs over 5 % of the whole more than the heaviest
that did not, up to two more are made between them (a cantilever: 27.9 % just missed, 39.4 % had 4.5 of 2 asked). At a sharp inside corner of the
part itself that is always so, and two coarse meshes may even agree (2.91, 2.88, then 2.21, 0.90): under 1.5 times the wanted
safety factor it is amber at once. A fillet cures it. The mesh often reads the corner lower than its surroundings (an L block with elements
of 5 mm: 3.19 beside the corner, 4.14 on its edge; with 3 mm 2.46). So the highest stress counts as the corner's from one element away,
and each sharp inside edge of the part (more than 30 degrees) is judged by its own number too, wherever the highest stress is. In Generative Design the same goes for a corner that a body to be kept free, or the edge of the space, cuts
into the part (a bracket: 353.9, 545.9, 628.3 and 826.4 MPa on four meshes): amber under 1.5 times, and the cure is a fillet on that body.
Red is only what fails without the careful factors too; the card then gives both numbers.

**Flat elements.** Free-formed bodies get a few elements from the mesher that have next to no height. The check asks Gmsh for a second
pass over the mesh (its Netgen optimizer; no other study does), and looks at the elements its numbers come from: is one flatter than a
thousandth of an even one, the body is meshed again with elements of 0.85 of the size; still flat, the higher stress of the two counts
and the notes say so.

**A mesher without end.** On a closed free-formed face Gmsh once went round for ever (24 December 2026: 14 minutes at full load, the mesh
before took a second). The check stops a mesher after ten minutes, or twenty times what the mesh of this body before took if that is
longer, and meshes once more with Gmsh's Frontal-Delaunay for the faces. Stuck again: no number, "the mesher got stuck on this body, twice", and a
search goes on with its next try. Ordinary studies do not have this limit; their Cancel stops the mesher.

**How big a finer mesh gets.** One of 252,809 nodes took 5.6 GB in the solver and 3 GB in FreeCAD beside it, and the solver was ended
for want of memory (24 December 2026). No mesh with more than 200,000 nodes is solved, the first one of a body included. A finer one is planned for at most 195,000. When there is
not room for everything, the shorter elements everywhere else go first, then those near the highest stress, then those at the strongest of the
unclear creases (which is never green under 1.9 times); the place that decides always gets them. A mesh that comes out bigger all the same is
made once more with less, and if that does not help there is none: amber, "a mesh with small enough elements would be bigger than this check
makes". Before a finer mesh is made, and again before it is solved, the check looks at the computer's
free memory (85,000 nodes take about 2.6 GB with what reads the results, 160,000 about 4.4); with too little there is no finer mesh:
amber, with both numbers. A solver that dies for want of memory is not started again on the same mesh. The computer's free memory is
known on Linux and Windows; elsewhere the mesh is just tried. The look on Windows has not been tried on a real one.

**Known: too strict at uneven faces.** Where two small faces of a crease are very different in size, the careful number was up to twice
the stress of the round shape. On the finer meshes it was never more than 0.5 % lower (44 comparisons, half of them at most 13 % too high). So a good part can stay amber or read weaker than it is.

**A new skin on a round face.** An inside corner of more than 15 degrees between two faces that are not flat (a form's skin on the side of a
round boss that stays) belongs to no crease, and nobody drew it. It has its own number, like a drawn corner: under 1.5 times what is wanted
the card is amber and names it. (A new cone on a round pin: 1.54 on the first mesh, then 1.19 and 1.05, still falling.) The estimate on
the cubes knows no crease and none of its careful numbers, so the two are compared without them.

**Open: a node just beyond a crease.** A crease speaks for a place beside it only when it looked at a stress as high as that place's. The highest
stress it looked at also takes in triangles that only touch the strip its mean is made of. So a place a little beyond the strip, no higher than
those, could still be left out. Nobody has seen it happen (63 places looked at).

**Open: a corner beside a round face is asked at its middle.** Drawn round corners, and the corners between a new skin and a flat drawn face, count
by how steep they are at the middle of the edge. One that is flat there and sharp further along gets no mean of its own; the stress at it still
counts. Asking along the whole edge is written and tested, and comes in a later version.

**Known: own weight.** A shelf of 400 x 60 x 100 mm held at one end, nothing on it but its own weight, 20 % to stay: with cubes of 10 mm
the result sags 0.0070 to 0.0095 mm, a plain V of two ribs 0.0032 mm. The study calls it poor. With cubes of 6.7 mm it sags 0.0013 to
0.0024 mm. A thicker thinnest rib made it worse. The engine's own mark for stiffness reads too high under own weight, so it is not shown.
Also: a load on a bare edge without a kept area, with ribs of two cubes, may be called poor although the shape is decent.

The forces and moments the cubes get against statics for every kind of load, straight and askew, within 2e-3; the check against a study
made by hand (the same numbers) and against beam formulas; the whole chain on a bar of 100 x 20 x 40 mm: see
`headless/shape_study_check.py` (`FISSION180_SHAPE_ONLY=whole`). The engine's published benchmarks are in its own tests.
