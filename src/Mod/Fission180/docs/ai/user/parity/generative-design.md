<!-- A copy of docs/fission180/parity/generative-design.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# The GENERATIVE DESIGN workspace

Fusion's Generative Design finds many shapes between "preserve" and "obstacle" bodies in the cloud, for several materials and ways
of making, and lets a person compare them. Fission 180 does it on the person's own computer. The spec with its sources:
[next-generative.md](../dev/briefs/next-generative.md); the help page: [generative-design.md](../generative-design.md).

## What is there

| Fusion | Fission 180 | State |
|---|---|---|
| Workspace menu > Generative Design, its own tab | The same; the DESIGN timeline is put away, the browser shows the study | there |
| Preserve, obstacle and starting shape, each with a colour | Keep (green), Avoid (red), Starting Shape (yellow) in one dialog with three fields | there |
| Design space worked out by itself, preview | A box round the kept bodies with a fifth of room, or typed; Preview Space | there |
| Obstacle offset | Clearance in Study Settings | there |
| Symmetry planes | Symmetry: up to three planes, in the middle or at a typed place | there |
| Structural constraints and loads, load cases, gravity | The Simulation's own dialogs, on the kept bodies | there |
| Objectives: minimise mass with a safety factor; maximise stiffness with a mass target; displacement limit | The same, and both at once, with one safety factor for both. Without a target mass the stiffest part gets heavier until it holds | there |
| Unrestricted, additive (orientation, overhang angle, thickness) | Unrestricted, 3D print (build directions, angle; the thinnest wall in Study Settings) | there |
| Milling 3 axis (tool directions, diameter, shoulder length) | Milling (sides, diameter, how deep the cutter reaches) | there |
| 2 axis cutting | Cutting (along X, Y or Z) | there |
| Milling 2.5 axis, 5 axis; die casting | Not there | left out |
| Several materials in one study | The same, from the program's material list | there |
| Pre-check, Generate, status per study | Pre-check and Generate in one window: a bar and a Cancel for each outcome | there |
| Outcome view: thumbnails, scatter plot, table, filters, compare up to four | Explore, under the 3D view: Pictures, Table, Chart, filters, up to four side by side | there |
| Recommended outcomes | One, with the reason in words | there |
| Create design from outcome as a solid | A solid with the kept bodies' exact faces | there |
| Create design from outcome as an editable T-spline | Make an Editable Form of It: a form and a step that keeps the avoided bodies free and the kept ones exact; checked by itself. Not every part gives one (about half of the hard ones tried); it is refused with the reason then | in part |
| Cloud credits, several hundred outcomes | On this computer, one after the other | differs |
| Fluid paths (flow objective) | Not there | left out |
| Piece costs (aPriori) | Not there | left out |

## Where it differs on purpose

- **Every outcome is checked by an ordinary Static Stress study of the finished body**, and only that study's safety factor is
  shown. An outcome that fails it is kept, marked, and never recommended.
- **Round holes of the kept bodies stay open** a diameter beyond the body, so a bolt can go in. (Fusion asks for an
  obstacle body for each bolt.) It can be switched off. The room in front of a flat face that is held or loaded stays free too.
- **How well a part can be made is measured on the finished body**, not taken from what the search was told: the share that
  hangs over, the share the tool cannot reach.
