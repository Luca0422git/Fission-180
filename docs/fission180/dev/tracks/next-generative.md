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

An older version, on a finer grid (6,000 cubes), found 40.0 g with 2.95 for the first row. So the weight depends on the grid, and
"the lightest" means the lightest one that this grid found.

## What I decided

- **A narrow pass is not a pass yet.** Under 1.25 times the safety factor asked, the part is checked again on a finer mesh and the lower
  number counts (the rule of Shape Optimization). So the parts aim at 1.3 times what was asked and are a little heavier for it.
- When the check says too weak, the ribs get evenly thicker, or another shape is searched, six bodies at most. The part says how much
  weight that added; it can never get heavier than 98 % of the solid space.
- A milled part whose surface the cutter does not reach (more than 1 %) says so and is not recommended. The bodies you keep are
  counted apart. Inside corners round an avoided body get the cutter's radius.
- A part whose check gives no answer is "Not checked", never green.

## Missing

- **The editable form.** The button is there and grey: make a solid body instead.
- Each part takes about 3 MB in the design file.
- Costs, casting, slanted tool or print directions, vibration limits.
