# Generative Design

Branch `next/gen-f`. Spec: [briefs/next-generative.md](../briefs/next-generative.md); help page:
[generative-design.md](../../generative-design.md); Fusion beside it: [parity/generative-design.md](../../parity/generative-design.md).

You say which bodies the part must have, what it must stay clear of, what pushes on it and how you can make it. Fission 180 works out
one part for each way of making and material, checks each with an ordinary Static Stress study, and shows them side by side. The one
you choose becomes a body.

## State

**Not finished, and switched off:** the workspace is grey and Claude is not offered its tools. This page is filled in while the checks run.

## Real runs

The same part each time: two small aluminium bosses 60 mm apart with a tool's room between them, 3,500 cubes, a safety factor of 2 asked.
"Found" is the Static Stress study's answer, never the search's own guess. Round four, 24 December (the whole record:
[bench/generative-4.md](../bench/generative-4.md)):

| Way | Found | Weight | Weights tried | Time | As a form | Result |
|---|---|---|---|---|---|---|
| Cutting | 2.35 | 45.3 g | 6 | 15 min | 2.37, 45.2 g | proven: the stress stays the same on four finer and finer meshes |
| Milling from above and below, 6 mm cutter | 2.33 | 45.4 g | | 28 min | 2.31 | holds. A shape of 39.0 g was left out: where the new skin meets a face that stays, in a corner of 72 degrees, nobody can say the stress. Counted carefully it has 1.23, else 2.02 |
| 3D print, upwards | 2.04 | 44.2 g | 4 | 26 min | 1.94, 44.2 g: **too weak** | the solid holds, barely: 2.27, 2.05 and 2.04 on three finer and finer meshes |
| Any shape | 2.34 | 47.2 g | 5 | 49 min | 2.34, 47.1 g | holds. Still 7 % heavier than the printed one: its shape could not get lighter, and no other was searched. That is changed, and it runs again |
| Stiffest, any shape (two in one go) | 2.10 | 45.1 g | 2 | | 2.08 | **not settled**: with the newer rule for sharp creases a careful count gives 1.74, so it would be "Not checked" now |
| Stiffest, 3D print (two in one go) | 2.26 | 46.3 g | | | 2.33 | holds, recommended: it gives way less, 0.220 mm against 0.253 mm |
| Own weight | | | | | | running |
| The jet engine bracket (GE, 2013) | | | | | | running. So far: any shape holds with about 470 g; a print straight up needs 790 to 840 g, because most of the extra only holds up what would hang in the air. The print says so |

The stress right at the rim of a hole that is held Fixed grows with every finer mesh (such a rim is a sharp edge, held perfectly stiff).
The check leaves those rims out and says so; the numbers above are from everywhere else.

The weight of one search is a matter of luck to about a quarter. "The lightest" means the lightest of the ones tried that holds, and the
part says how many that were.

## Tests

- `test_generative_core`, `_form`, `_mill`: the rules, without FreeCAD.
- `test_generative_freecad`, `test_generative_limits_freecad`: everything round the solver in real FreeCAD, with quick stand-ins.
- `test_generative_real_freecad`: the real search, mesher and check. Only a small part of one given weight always runs. The other eight take 3 to 25
  minutes each and run with `FISSION180_LONG=1`; a skipped one says so.

## What I decided

- **A narrow pass is not a pass yet.** Under 1.25 times the safety factor asked, the part is checked again on a finer mesh and the lower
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
  elements across the thinnest rib; where no mesh here gets that fine, the part is "Not checked". A thickness you type stays a limit, and so do a
  print's and a cutter's own. (43 g held with 2.54 and was left out for 48.7 g.)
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
- Outcomes of a study that was undone stay as long as Redo may bring it back; they are taken out when the design is next opened

- **The form follows the solid's rule**: finer meshes near the limit, today's limits, its own numbers in the answers. (The first printed
  part held with 2.04; its form had 1.94, was checked on one mesh, and only a sentence said so.)

## Missing

- **An editable form of every part.** An outcome becomes a form you push and pull; a second step keeps the avoided bodies free
  and the kept ones exact, and the form gets a Static Stress check of its own. In round four 4 of 4 became one so far, and
  3 of the 4 keep the limits. Of 39
  harder bodies kept for judging, 20 gave a right form, 19 were refused with the reason (13 thin or crowded places, 5 no strength check
  could be run, 1 lost a rib or an opening), and none came out wrong. The solid is always there, and the button, the help page and the
  AI tool say so.
- Each part takes 3 to 4 MB in the design file.
- Costs, casting, slanted tool or print directions, vibration limits.
