# Generative Design

Branch `next/gen-f`. Spec: [briefs/next-generative.md](../briefs/next-generative.md); help page:
[generative-design.md](../../generative-design.md); Fusion beside it: [parity/generative-design.md](../../parity/generative-design.md).

You say which bodies the part must have, what it must stay clear of, what pushes on it and how you can make it. Fission 180 works out
one part for each way of making and material, checks each with an ordinary Static Stress study, and shows them side by side. The one
you choose becomes a body.

## State

**Switched on** since 24 December, for the release after 0.1.0-beta.6. All of it is there, from the ribbon to the finished body, and Claude has
its four tools with recorded example answers. An independent reviewer looked at ec3e8e33b1a and said yes; what came after
is one mended bug (a closed design's run), clearer words and docs.

What that rests on, and what is still open:

- The strength check it shares with Shape Optimization has its last review points in, and the finished parts below were judged with it.
- One small search ran from Generate to the editable form in the window, with nothing replaced by a stand-in.
- **Not done:** a whole new run of every way of making with the final check. The parts below were found with older rules and judged again. The
  bracket as a 3D print has never got to its end.

## Look at it in five minutes

1. Draw two rings (outside 18 mm, hole 8 mm, 10 mm high), 60 mm apart, and a box between them where a tool needs room.
2. Workspace button > **GENERATIVE DESIGN**, **New Study**. **Keep**: the two rings. **Avoid**: the box.
3. Structural Constraints: click the **inside** of one ring's hole, Fixed. Structural Loads: click the inside of the other, 500 N downwards.
4. Study Settings: Detail **Draft**. Ways of Making: tick **3D print** beside Unrestricted. Preview Space shows where material may go.
5. **Generate.** It says how long it may take, some minutes a part, and you can go on working.
6. **Explore**: the parts side by side, weight and safety factor under each, the recommended one with its reason. Choose one,
   **Make a Body of It**. One Undo takes it back.

## Real runs

The same part each time: two small aluminium bosses 60 mm apart with a tool's room between them, 3,500 cubes, a safety factor of 2 asked.
The parts were found in rounds four and later, 23 and 24 December. The strength check became stricter after that, so the finished parts were
judged once more with the final check (641468b380e; the lists are in `docs/fission180/dev/bench` on the branches `next/bench` and
`next/bench2`), without a new search. The numbers are the Static Stress study's, never the search's own guess.

**With the final check a part of 43 to 47 g is often only "Close to the limit"; the solids that hold weigh 45 to 53 g.** Close to the limit
means that the check gives two numbers with the 2 between them: the part may hold, but it is not proven and never recommended.

| Way | Weight | Final check | Safety factor | Weights tried | Time |
|---|---|---|---|---|---|
| Milling from above and below, 6 mm cutter | 46.2 g | **holds** | 2.34 | 6 | 41 min |
| Any shape | 47.2 g | **holds** | 2.34 | 5 | 49 min |
| Own weight pulls too | 50.3 g | **holds** | 2.41 | 2 | 19 min |
| Any shape (a new search, 24 December) | 41.9 g | **holds** | 2.20, its form 2.18 | 6 | 40 min, beside another search |
| Milling (a new search, 24 December) | 47.5 g | **holds** | 2.17 | 6 | the run ended early, out of memory (mended since) |
| 3D print, upwards | 52.5 g | **holds** | 2.59 | | the run ended early, out of memory |
| Cutting, with round corners round the avoided body (a new search, 24 December) | 44.8 g | **holds** | 2.31 | 6 | 24 min |
| Own weight pulls too (a new search, 24 December) | 47.4 g | **holds** | 2.45 | | 12 min; its editable form was not fully checked: it could not be meshed finer |
| Stiffest, any shape (new, 24 December) | 47.4 g | **holds** | 2.45, its form 2.51 | 1 | 10 to 14 min |
| Stiffest, 3D print upwards (new, 24 December) | 48.5 g | **holds** | 2.31, its form 2.32 | 1 | (with the one above: 50 min on a busy machine) |
| The smallest part, 1.2 asked (new, 24 December) | 70.1 g | **holds** | 2.43 | | 5 min |
| Any shape, the editable form | 43.29 g | **holds** | 2.59 | | |
| Any shape, the solid of that form | 43.35 g | close to the limit | 1.96 to 2.54 | | |
| 3D print, upwards | 44.2 g | close to the limit (was "holds") | 1.48 to 2.03 | 4 | 26 min |
| Cutting, before that | 45.3 g | close to the limit (was "proven") | 1.54 to 2.36 | 6 | 15 min |
| Cutting, before that | 46.8 g | close to the limit | 1.39 to 2.21 | 5 | 15 min |
| Stiffest, any shape | 45.05 g | close to the limit | 1.66 to 2.09 | 2 | |
| **The jet engine bracket** (GE, 2013), titanium, any shape; 1.1 asked against yield | 469.6 g | close to the limit (was "holds") | 0.88 to 1.11 | 3 | 2 h |
| Milling | 39.0 g | too weak | 0.85 to 1.46 | | |
| Any shape | 40 g | too weak | 1.05 to 1.84 | | |

Not judged again: milled parts of 45.4 and 52.4 g, parts of any shape of 48.7 and 54.6 g, and the stiffest 3D print (46.3 g). They held by the older check.
The bracket as a 3D print, straight up, was stopped after 2 h, not finished: it would need 790 to 840 g, and most of the extra weight only
holds up what would hang in the air. The original bracket weighs 2,033 g, the winner of the contest had 327 g.

The whole record of the searches is `docs/fission180/dev/bench/generative-4.md` on the branch `next/bench`.

One search with the newest order of work, on the window's own path (24 December, print and cutting at 50 g for the stiffest part): both solids after
8 minutes, a body made of the first while its form was being made, the first form checked 2 minutes later (1.58, its solid 2.34), and Cancel All
during the second form kept both parts.

The bracket's outer size and loads are the published ones. Where its holes sit was read off pictures, and the twisting load could not be
looked up a second time, so compare its weight roughly.

The stress right at the rim of a hole that is held Fixed grows with every finer mesh (such a rim is a sharp edge, held perfectly stiff).
The check leaves those rims out and says so; the numbers above are from everywhere else.

### The free rooms at the bosses' faces, without edges (24 December)

A slope now leaves the face's level in a round of 2.5 cubes. Inside edges over 20 degrees, against all faces but the person's own bodies,
in four test parts: none for any shape, a print to the side and milling; a print straight up keeps those of exactly 45 degrees under faces
that look down (16 in each boss part, 1 in the plate), because a level start there would be steeper than a print can do.

One real run of each, any shape, 46 g asked, 3,500 cubes, both judged by the same check on two finer and finer meshes:

| | Old rooms | New rooms |
|---|---|---|
| Weight | 46.37 g | 46.05 g |
| Safety factor, first and second mesh | 2.61 / 2.58 | 2.48 / 2.38 |
| Second load case | 5.14 / 3.68 | 4.37 / 3.83 |
| Inside edges over 20 degrees in the finished body | 452 | 268 |

**The new rooms are not shown to make a part stronger.** Both parts are decided at the rim of the hole that is held, not at a room. They stay
for the fewer inside edges.

The weight of one search is a matter of luck to about a quarter. "The lightest" means the lightest of the ones tried that holds, and the
part says how many that were.

## Tests

- `test_generative_core`, `_form`, `_mill`: the rules, without FreeCAD.
- `test_generative_freecad`, `test_generative_limits_freecad`: everything round the solver in real FreeCAD, with quick stand-ins.
- `test_generative_real_freecad`: the real search, mesher and check. Only a small part of one given weight always runs. The other eight take 3 to 25
  minutes each and run with `FISSION180_LONG=1`; a skipped one says so.

## What I decided

- **A narrow pass is not a pass yet.** Under twice the safety factor asked, the part is checked again on a finer mesh and the lower
  number counts (the rule of Shape Optimization); when the two differ by much, a third mesh decides, and a stress that keeps growing is no
  pass. The search begins at 1.3 times what was asked; once a part holds, the next ones aim at
  1.1 times. A lightest part that ends above 1.15 times says why it got no lighter, one that ends too weak why it got no stronger.
- **Weight goes down as long as there is weight to win.** The line through the two lightest parts that hold says how light the next may be;
  5 % or more, and it is made and checked. (It stopped before where the number was "near enough", though the strength hardly fell.)
  When a part of any shape still comes out heavier than a printed or milled one, Explore says so.
- **"Any shape" may now fill the 45 degree slopes beside a hole's mouth, as a print may.** It had a round there, which left it less room:
  one reason it came out heavier. Same part, 45 g asked for: 0.197 mm and a safety factor of 2.46 with slopes (47.1 g), 0.247 mm and
  2.14 with rounds (45.1 g). In front of a FLAT face that is held or loaded it keeps a strip one cube wide: without it new material
  stood on the face's edge in a sharp notch, and a 20 g part fell from 3.59 to 1.37. A print keeps that strip beside a face that
  looks sideways: on the second mesh 2.08 instead of 1.63, for a part that moves 15 % more. One part each.
- **Thin ribs are a note, not a fault, for "any shape"** when you typed no thinnest wall. The strength check then has to have two
  elements across the thinnest rib, unless the rib holds more than twice what you asked: then nobody needs to look closer (one element
  across a rib of 2.46 mm saw 53 MPa, three saw 62). When it does need them, the mesh gets finer at that rib, not everywhere; where that fails, the part is "Not checked". A thickness you type stays a limit, and so do a
  print's and a cutter's own. (46 g held with 2.54 on three meshes and was left out for 48.7 g.)
- **The free rooms in front of holes and faces have no sharp corner any more.** Two of their slopes met in an edge under each boss, which became a
  notch in the part: 40.5 g looked like 2.32 and fell to 1.14 on finer and finer meshes. And you were told to round a corner you never drew.
  Now the rooms go round their corners, and only corners of bodies you drew are called yours.
  They also leave the face they stand on gently: first level with it, then in a round. A slope that began right at the face's edge was a
  notch too. One place keeps it: under a face that looks down in a part that is printed, because nothing level can be printed there.
- **Raising the safety factor asks for a new check sooner.** The study looks closer only at what could come under 1.5 times what you asked
  for. So after you raise it, a part from before counts only with 1.5 times the new number; otherwise it says "Close to the limit".
- **The last sentence names the real reason** a lighter part was left out: a rib too thin to judge, a corner no mesh settles, a check that failed.
- **A bolt has to get in.** In a milled part the room over a bolt's head stays open up to the side the cutter comes from. Any other part
  says so when new material stands in front of every mouth of a hole.
- **A shape at its lightest is left at once, and another one is searched with less** as long as the part is clearly stronger than asked and
  tries are left. (Four bodies in a row came out the same, a quarter of an hour, and then it ended.) What came out is what counts, not what was asked
  for: a sound body a little heavier than asked is checked like any other. The sentence under the outcome says
  whether other shapes were tried.
- When the check says too weak, the ribs get evenly thicker, or another shape is searched, six bodies at most. A body that does not come out
  sound costs no check, so the first three are extra; one that no study can be made of counts as one of the six. The search goes on with
  another weight, and the part says how many were left out. It also says how much weight thicker ribs added; it can never get heavier than 98 % of the solid space.
- A milled part whose surface the cutter does not reach (more than 1 %) says so and is not recommended. The bodies you keep are
  counted apart. Inside corners round an avoided body get the cutter's radius.
- A cut part's inside corners round an avoided body are round too: 0.3 of the sheet's thickness, or a cube and a half where that is more,
  in the room for the search and in the finished part. (The body's corner went sharp through the whole sheet, and no weight helped: 58 g
  had 1.46 of 2.)
- A part whose check gives no answer is "Not checked", never green.
- A part whose search could not keep everything that was asked (too thin, not makeable that way) says so and is never recommended.
- **What is held or pushed has to stay bare.** A constraint or load on a face that new material could cover by more than a quarter is
  refused before Generate, with the face and the cure (the first jet engine bracket was held at the outside of its bolts' rings, and
  its numbers meant nothing). A finished part that lost more than a quarter of such a face gets no safety factor.
- Before Generate the window says how long it may take: from the last run on that computer, else from a measured small part.
- Cut parts come from one sheet, as thick as what the kept bodies share along the cut. The part says how thick that is.
- Headset and phone leave this workspace out, like Simulation: the solver and SciPy are not there. A design with such parts opens
  there and keeps them.
- **Today's limits judge every part** (an independent review found old ones still recommended). Raise the safety factor and the parts made
  before say "Below the limits" at once. Where another part would come out (space, loads, material, print angle, cutter), they are out of
  date. The new body gets the material the part was checked with, and its name says when something is wrong with it.
- No known strength, no pass. A kept body that stands out of the sheet, and a clearance that is not kept on the finished part: no pass.
- Outcomes of a study that was undone stay as long as Redo may bring it back; they are taken out when the design is next opened.
- **The form follows the solid's rule**: finer meshes near the limit, today's limits, its own numbers in the answers. (The first printed
  part held with 2.04; its form had 1.94, was checked on one mesh, and only a sentence said so.)

- **What the check could not settle is never green**: a corner so sharp that every finer mesh finds more stress, a crease nobody can judge,
  ribs too thin for the mesh. Such a part says "Close to the limit", with both numbers where there are two, or "Not checked" where the check has no
  answer, and why. All the check found is kept with the part, so it stays that way when you change a limit.
- **Looking changes nothing.** Opening one part made the others "out of date", because the size of a round body was measured on the mesh it
  is drawn with. Mended here; ordinary simulation studies have the same fault, and it is with the people of the release.
- A print more than 1.25 times as heavy as the unrestricted part says so, and that another build direction may help.

## Missing

- **An editable form of every part.** An outcome becomes a form you push and pull; a second step keeps the avoided bodies free
  and the kept ones exact, and the form gets a Static Stress check of its own. In round four most did by the check of that day: cutting, milling, own weight and
  the two stiffest parts kept the limits as forms, the printed part's was too weak, and "any shape" gave none. Of 39
  harder bodies kept for judging, 20 gave a right form, 19 were refused with the reason (13 thin or crowded places, 5 no strength check
  could be run, 1 lost a rib or an opening), and none came out wrong. The solid is always there, and the button, the help page and the
  AI tool say so.
- **Sharp corners that are still there.** An avoided body's own edges stay sharp in any shape and in prints where the part lies against it
  (2 to 18 mm of an edge in five of seven saved parts), and in a cut part the room in front of a held or pushed side face has square
  corners. The check looks at both and never passes one it cannot settle; a fillet on the avoided body helps with the first.
- **Steep inside corners in the skin make some parts weaker than their weight.** Rounding them is built and switched off (`FILLET` in
  `voxel_body_core.py`). Four bodies were made with and without it and checked on two meshes (24 December,
  `bench/2026-12-24-corners.txt` on branch `next/bench3`). "Skin corners" is the length of inside corners over 40 degrees between two
  faces of the new skin; the factor is the counted one on the second mesh:

  | Body | Skin corners: as now | rounded | Weight | Factor: as now | rounded | For its weight | Form: as now | rounded |
  |---|---|---|---|---|---|---|---|---|
  | r3_print_1 | 124 mm | 35 mm | -0.9 % | **0.61** | **2.14** | 3.5 times | none | yes |
  | r3_print_3 | 130 mm | 37 mm | -0.1 % | 2.58 | 2.60 | +0.8 % | none | none |
  | r4_print_3 | 19 mm | 10 mm | +0.4 % | 2.685 | 2.678 | -0.7 % | yes | **none** |
  | free2 | 233 mm | 70 mm | +1.6 % | 2.31 | 2.09 | -10.8 % | none | none |

  It rescues the one body that fails in such a corner, does nothing for two that hold anyway, and one of those lost its form. The rule set
  before the runs (5 % more on two of the three prints, no form lost) is not met, so it stays off. free2 says little: its two solids
  also have facets of different sizes at the place that decides.
  **Next:** make a part that comes out too weak in a skin corner once more, rounded, and check it again; a part that holds is never
  replaced. **After that:** facets half as big at the corners that are left. Tried on free2's surface only: 6,678 facets for 5,242, corners
  over 40 degrees 62 mm for 79. The seams between the two sizes were not cleaned in that try, and nothing was checked for strength.
- Each part takes 3 to 4 MB in the design file.
- Costs, casting, slanted tool or print directions, vibration limits.
