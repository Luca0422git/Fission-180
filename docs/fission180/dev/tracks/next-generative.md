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

| Way | Found | Weight | Time | Result |
|---|---|---|---|---|
| Any shape, lightest | 2.79 | 49.9 g | 84 s | holds, first try |
| 3D print, upwards | 2.18, and 2.07 on the finer mesh | 41.6 g | 227 s | holds; two weights tried; 0.9 % of the surface needs supports, and 7.1 % more on the bodies kept |
| Milling from above and below, 6 mm cutter | | | | no result: the smooth body is refused as unsound; being looked into |
| Cutting | | | | not run yet |
| Two parts in one go | | | | not run yet |
| The jet engine bracket (GE, 2013) | | | | not run yet |

The same lightest part on a finer grid (6,000 cubes) came out heavier, not lighter: 53.7 g with 2.17 (2.07 on the finer mesh), five
weights tried, 574 s. An earlier version found 40.0 g with 2.95 on that grid. So the weight of one search is a matter of luck to
about a quarter, and the grid is not the reason. "The lightest" means the lightest of the ones tried that holds, and the part says how
many that were.

In two of these parts the highest stress sat where material had grown over a boss's end face to the edge of its bolt hole. Nothing grows
there any more: the whole end face of a boss stays free, and a ring twice as wide as the hole on a larger face. The corner between a
kept body and what grew on it is rounded, because sharp notches there broke first. The runs above are from before that.

## What I decided

- **A narrow pass is not a pass yet.** Under 1.25 times the safety factor asked, the part is checked again on a finer mesh and the lower
  number counts (the rule of Shape Optimization). So the parts aim at 1.3 times what was asked and are a little heavier for it.
- When the check says too weak, the ribs get evenly thicker, or another shape is searched, six bodies at most. The part says how much
  weight that added; it can never get heavier than 98 % of the solid space.
- A milled part whose surface the cutter does not reach (more than 1 %) says so and is not recommended. The bodies you keep are
  counted apart. Inside corners round an avoided body get the cutter's radius.
- A part whose check gives no answer is "Not checked", never green.

- A part whose search could not keep everything that was asked (too thin, not makeable that way) says so and is never recommended.
- Headset and phone leave this workspace out, like Simulation: the solver and SciPy are not there. A design with such parts opens
  there and keeps them.

## Missing

- **The editable form.** The button is there and grey: make a solid body instead.
- Each part takes about 3 MB in the design file.
- Costs, casting, slanted tool or print directions, vibration limits.
