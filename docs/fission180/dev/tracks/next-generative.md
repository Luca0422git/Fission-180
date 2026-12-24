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
"Found" is the Static Stress study's answer, never the search's own guess.

**These are trials (third round, 24 December): the smooth body and the check itself are still being changed, so everything runs once more.**

| Way | Found | Weight | Weights tried | Time | Result |
|---|---|---|---|---|---|
| Any shape, lightest | 2.07 | 50.5 g | 3 | 332 s | holds |
| 3D print, upwards | 2.67 | 45.7 g | 5 | 637 s | holds |
| Milling from above and below, 6 mm cutter | 2.13 | 48.9 g | 3 | 300 s | holds; the cutter misses 0.009 % of the surface |
| Cutting | 1.97 | 54.3 g | 4 | 247 s | **too weak** by a little, and says so |
| Stiffest, any shape and printed, in one go | 2.06 and 2.72 | 43.0 g and 48.3 g | 1 each | 335 s | both hold |
| With its own weight a hundred times over | 2.07 | 43.0 g | 1 | 228 s | holds |
| The jet engine bracket (GE, 2013) | | | | | the first run held it at the wrong faces (the outside of the bolts' rings) and says nothing; it is made again |

The safety factors of most of these are read at the rim of a hole that is held Fixed. Such a rim is a sharp edge held perfectly stiff, and
the stress there grows with every finer mesh (129 MPa as checked, 282 MPa with elements a sixteenth as long). The shared check is being
changed for that, so the weights above will change too.

The weight of one search is a matter of luck to about a quarter. "The lightest" means the lightest of the ones tried that holds, and the
part says how many that were.

## What I decided

- **A narrow pass is not a pass yet.** Under 1.25 times the safety factor asked, the part is checked again on a finer mesh and the lower
  number counts (the rule of Shape Optimization). The search begins at 1.3 times what was asked; once a part holds, the next ones aim at
  1.1 times. A lightest part that ends above 1.15 times says why it got no lighter, one that ends too weak why it got no stronger.
- When the check says too weak, the ribs get evenly thicker, or another shape is searched, six bodies at most. A body that does not come out
  sound, or that no study can be made of, counts as one of the six; the search goes on with another weight, and the part says how many
  were left out. It also says how much weight thicker ribs added; it can never get heavier than 98 % of the solid space.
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

## Missing

- **The editable form** works and is still grey. An outcome becomes a form you push and pull; a second step keeps the avoided bodies free
  and the kept ones exact, and the form gets a Static Stress check of its own. On real bodies 2 of 3 became one so far. The button
  opens when the rate on all the parts above is known.
- Each part takes 3 to 4 MB in the design file.
- Costs, casting, slanted tool or print directions, vibration limits.
