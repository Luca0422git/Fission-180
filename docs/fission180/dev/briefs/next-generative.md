# Generative Design: the spec (piece F, 2026-12-23)

The plan it belongs to: [next-common.md](next-common.md). Built on the optimizer (A), the mesher (B) and Shape
Optimization's check (C).

## What a person does

1. Models the pieces the part must have (bolt bosses, a pin's eye) as bodies, and bodies where nothing may be (bolts, a
   screwdriver's way, the neighbour part).
2. Workspace menu > **Generative Design**. Ribbon, in Fusion's order: STUDY (New Study, Settings), DESIGN SPACE (Keep,
   Avoid, Starting Shape, Symmetry), CONDITIONS (Constraints, Loads, load cases, Gravity), CRITERIA (Objective, Ways of
   Making), MATERIALS, GENERATE (Pre-check, Preview Space, Generate), EXPLORE.
   Kept bodies are drawn green, avoided ones red, the starting shape yellow, the space where material may grow as a pale box.
3. **Objective:** lightest part with at least a safety factor (and, if wanted, at most a movement), or stiffest part with a
   target mass. **Ways of making**, any number: Unrestricted; 3D print (build direction, overhang angle, thinnest wall);
   Milling (tool ways, tool diameter); Cutting (one outline all through). **Materials**, any number, from the material list.
4. **Generate:** one outcome per way x direction x material, worked out one after the other in the background, each with its own
   progress; cancel one or all; go on designing meanwhile. Outcomes are kept in the design file.
5. **Explore:** thumbnails, a table and a plot (mass against safety factor or movement); filters; up to four outcomes side by
   side in the 3D view; which one is recommended, and why, in words.
6. **Create Design from Outcome:** an editable form, or a solid, in one undo step.

## What they get

A smooth closed body per outcome: kept bodies as they were, avoided places free. Next to it the numbers of an **ordinary
Static Stress study on that body** (Gmsh + CalculiX, every load case): safety factor, movement, highest stress; its mass; and
how well it can be made, **measured on the body**: the share of the surface that overhangs too flat, the share a mill cannot
reach. An outcome whose check fails, or could not be done, stays in the list marked so, and is never recommended.

## How it works inside

- `generative_core.py` (no FreeCAD): settings and their rules, the list of outcomes to work out, the space, the measures on a
  mesh, ranking and the reasons in words, packing a mesh into the file.
- `generative.py`: a generative study **is** an ordinary Static Stress study object (`simulation.py`: its items, load cases, picks that
  survive edits, dialogs, symbols) with one property more (`Fission180Generative`); `simulation.studies()` leaves it out. Its bodies
  are the kept ones. An outcome is an object of its own with its numbers and its mesh (0.0001 mm steps, compressed, about 0.3 MB).
- The job: reads the design once on the window's thread, then per outcome in the background: grid (`voxelize_core`), optimizer
  (`shape_opt_core`), body (`voxel_body_core`, `voxel_solid`), check (`shape_study_check`, C's), measures. Objective "lightest": when
  the real study finds the part weaker or much stronger than asked, the next mass is read off the answers so far. Near it (60 % of
  the grown material, 30 % in the first go) the same shape is made with its ribs evenly thicker or thinner (only body and check: its strength then rises
  steadily with its weight); farther off the optimizer looks for the stiffest part of that mass (at most three searches and six
  bodies in all). A body that holds is not the end while tries are left: thinner ribs, then a search with 15 % less. The lightest one
  that passed is kept, and says how many were tried. Tries aim at 1.3 times the safety factor asked: under 1.25 times a pass is checked
  again on a finer mesh and the lower number counts (`shape_study_core.near_limit`, `lower_of`).
- Switching on: `NOT_YET` empty in `generative_ui.py`, `READY` True in `ai/catalog/generative_tools.py`, the help page's first line away,
  the answers of the four AI tools recorded (`docs_runner`), `make_ai_docs.py`.
- Milling: the optimizer keeps the rule on its cubes, but smoothing closes corners again. `generative_mill.py` keeps it once more on
  the finer field, each time before the surface is taken from it (`voxel_body_core`'s `rule`). Avoided bodies are widened by what a
  round tool needs to cut their square corners clear. Kept bodies are counted apart; over 1 % out of reach is never recommended.
- No starting shape: the box round the kept bodies and a margin, less the avoided bodies (and a clearance).
- Out of date: a fingerprint of everything the outcomes depend on; a changed study says so on each outcome, and they stay to look at.

## Left out (said in the window and in the help)

Costs; casting; tool ways and print directions other than along X, Y, Z; frequency and buckling limits; fluid paths; Fusion's
similarity sorting; cloud. Kept bodies are held together by grown material only (no contacts inside).

## How it is proven

- **The GE / GrabCAD jet engine bracket** (2013): Ti-6Al-4V (yield 903 MPa), pin 0.75 in, four 0.375-24 bolts; loads 8000 lbf up,
  8500 lbf outward, 9500 lbf at 42 degrees, 5000 lbf in torsion; the original weighed 2033 g, the winner 327 g. Rebuilt from the
  published interfaces; judged: every load case under yield in the check, mass far under the original.
- Measures against formulas: a 45 / 30 degree wedge, a table (overhang), a box with an undercut slot (mill).
- `Fission180Tests/headless/generative_check.py`: a small bracket from the empty design to a solid in the design, through save and
  reopen, undo, cancel, inches, changed kept body, impossible inputs; obstacles free and kept bodies unchanged measured with booleans.

## Guesses (Fusion's help was read only through search results: its pages are not reachable from here)

Fusion marks outcomes "Converged" or "Completed"; ours say "Meets the limits" / "Below the limits" / "Not checked", since ours are
checked. The window's exact arrangement, the default margin (20 % of the box, at least 3 cells) and the numbers of searches and bodies are ours.
Load values 1 to 3 of the bracket were found in two public write-ups; the torsion's size is from memory of the challenge's rules.

Sources (titles, Autodesk help): Design space; Specify objectives in the Generative Design workspace; Design criteria; Explore
outcomes; Scatter Plot View; Create designs from outcomes. GrabCAD: GE jet engine bracket challenge (rules, results). Caess: GE
Bracket case study.
