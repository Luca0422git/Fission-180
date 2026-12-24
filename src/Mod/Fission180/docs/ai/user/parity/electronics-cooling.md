<!-- A copy of docs/fission180/parity/electronics-cooling.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Electronics Cooling (outline 7.18)

Fusion's Electronics Cooling study: how hot the parts of an enclosure get with heat sources, fans and the air around them.
How to use it: [electronics-cooling.md](../electronics-cooling.md). Plan: `docs/fission180/dev/briefs/next-cooling.md`. Fusion
solves it in Autodesk's cloud; Fission 180 on this computer, with a solver of its own.

Sources: A = Autodesk's public help and Learn pages, read through a web search's extracts (the pages themselves could not be
opened from where this was written), G = Fission 180's own choice.

## Behaviour

| # | Fusion | Fission 180 | Src |
|---|---|---|---|
| C1 | A study type of its own in New Study | Same card, Electronics Cooling | A |
| C2 | Heat inside a component (watts) | COOLING > Cooling, Type **Heat Source**: whole bodies, W or BTU/h, every picked body makes that much | A |
| C3 | A temperature threshold per component; the results say which are over it | The Heat Source's Limit, or a **Temperature Limit** for parts without heat; Cooling Results says "Too hot", "Close to its limit" (less than 10 °C, or than the result's own doubt), "Stays cool enough", in words and colour | A; the middle state G |
| C4 | Fan: a fan body with a fixed airflow, Flip | Type **Fan**: a hole's round wall, a flat face, or a body; airflow, or free airflow and highest pressure from a data sheet (a straight line between them); blows into the case, Flip turns it, an arrow shows it | A; hole, face and curve G |
| C5 | The air is made by itself from the design | Same: the space the bodies leave free, plus the air around the case (one case length to every side, two above). A box closed all round is found and said | A |
| C6 | Natural convection with gravity | Same: Airflow Settings, on by default, which way is down | A |
| C7 | Ambient temperature 25 °C | Same, Airflow Settings | A |
| C8 | - | **Vent**: a face or holes that are a grille (open share) or a filter (Pa at 1 m/s). Hole Size: fine holes brake slow air more; not given, not drawn and no fan, the pre-check and the results say so and a part is green only with room for holes of 1 mm. Open Area: measured from the drawing when nothing is typed, in the dialog, by Claude and by scripts, on a face or on a body (seen along its thinnest side). On a wall without a hole: the wall itself, not the side walls behind its edges nor where another body lies against it; the same for a plain filter plate over a hole. Holes drawn one by one need no Vent; picked anyway, share and size are measured from them | G |
| C9 | - | **Circuit Board**: conducts along itself and through itself differently, from copper layers, thickness and coverage (layers side by side along, one after the other through; FR-4 0.8 and 0.3 W/(m K)) | G |
| C10 | - | **Surface**: emissivity. Without it the material decides: metals 0.1, anodised 0.8, everything else 0.9. Radiation can be switched off. A Vent lets its open share of it through, the rest meets bars as warm as the body around it; a fan is taken as half open | G |
| C11 | - | On a table (no air under the case) or free in the air; height above the sea (thinner air) | G |
| C12 | Results: temperature colours, airflow | The RESULTS tab as in every study, plus **Cooling Results**: parts against their limits, fans and vents, where the heat goes, how sure the numbers are; the air's speed or temperature on a movable cut, arrows, lines | A; the window G |
| C13 | Pre-check | Plain sentences: heat with no way out, no heat source, a fan blowing at a wall, a fan or vent on nothing, a part in a room without an opening, a part too small for the grid, bodies without a conductivity | G |
| C14 | - | Not settled is said first, in red, and no part is called fine then | G |
| C15 | Units | m³/h, l/s or CFM; Pa or inH2O; W or BTU/h; °C or °F: any may be typed, the design's are shown | G |

## Left out

Warming up over time; water; heat paste and gaps between parts that touch; single traces and vias; a fan's swirl; several load
cases in one study (Clone Study does it); Fusion's idealised heat sink (a sink is solved as it is drawn); Solve
Configurations.

## Where it is

`cooling_core.py` (rules, no FreeCAD), `cooling.py` (the design as the solver's case, pre-check, job, results), `cooling_ui.py`
(dialogs, Cooling Results), `cooling_view.py` (the air drawn), `ai/catalog/cooling_tools.py` and `ai/actions/cooling_actions.py` (what
the simulate_* tools say and do for this type), `simulation_own.py` (the hook for study types with their own solver). The solver:
`air_grid_core.py`, `air_core.py`, `air_heat_core.py`.

## Tests

- `unit/test_cooling_core.py`: options, units, sentences, a board's conductivity, the verdicts.
- `headless/cooling_setup_check.py` (a quick stand-in for the solver): what a click on a hole, face or body means, a turned
  design, the pre-check's sentences, results kept, copied, undone, out of date, saved and reopened, Cancel, inches; grilles that are not drawn, on walls,
  a lid and in front of a rib; walls and gaps that a grid cannot hold; faces renumbered by an edit, a hole made again; the open area of
  drawn grilles; heat that would be lost; the fan's arrow against the solver's fan; three solves at once.
- `headless/cooling_check.py` (the real solver, from a design): the table below.
- `gui/scenarios/sim_cooling.py`: the study from the ribbon to its results with real clicks and the real solver.
- `docs/ai/recipes/electronics-cooling.md`: a vented case with a fan, drawn, solved and read with the AI tools alone.

## From a design to its numbers

`cooling_check.py`: drawn bodies, the study's own items, the real solver. A case of 120 x 80 x 40 mm in 2 mm ABS, a board of
80 x 50 x 1.6 mm, a chip of 15 x 15 x 2 mm that makes 2 W, a room of 25 °C. Grids of 12,000 to 33,000 cells unless a row says more:
a test's size and not a study's.

| Case | Found | To compare with | Heat missing |
|---|---|---|---|
| Closed case, standing on a table | chip 98.8 °C; its sides and lid give the air 0.780 W | 0.865 W by the formula for a whole warm block, see below: -10 % | 0.01 % |
| Slots in both ends | chip 95.9 °C | must be cooler than closed | 0.003 % |
| Closed case with one end and the lid as grilles that are not drawn, 40 % open | chip 91.2 °C; 6.47 x 10⁻⁵ m³/s in and out; leaves at 38.5 °C | as much out as in | 0.01 % |
| The same on the Normal grid, 198,000 cells, 154 s | chip 88.5 °C, may be off by 3.4 °C for the grid | | 0.001 % |
| Fan, 3 m³/h | chip 68.7 °C; the air leaves at 26.59 °C | 26.70 °C by P / (rho c Q) | 0.01 % |
| The same fan on the Normal grid, 198,000 cells, 334 s | chip 64.7 °C, may be off by 4.0 °C for the grid; the air leaves at 26.51 °C | 26.67 °C by P / (rho c Q) | 0.02 % |
| Two warm plates, 8 mm apart, 80 mm high | 6.45 W/(m² K) | 5.86, Bar-Cohen and Rohsenow 1984 (their formula, worked out here): +10 % | 0.02 % |
| A fan's case drawn, solved and read with the AI tools | chip 67.1 °C | within 12 K of the one above (a little smaller case) | |
| Steel case, 300 x 200 x 100 mm, 1 mm walls, 10 W, two grilles 40 % open, 68,000 cells | its sides and lid give the air 5.57 W | 5.46 W by the formula: +2 % | 0.02 % |
| The same with a board that does not radiate: all that is radiated | 1.331 W | 1.275 W by hand, 0.204 of it through the grilles: +4 % | 0.002 % |
| The same with the board as it is: what shines out through the grilles | 0.787 W | 0.697 W by hand: +13 % (without bars it would be 1.635 W) | 0.006 % |
| Shut steel case, 240 x 160 x 80 mm, 1 mm walls, 6 W, 60,000 cells | its outside is 13.73 K over the room | 13.89 K by the formula and radiation: -1 % | 0.0003 % |
| Shut steel case, 300 x 200 x 100 mm, 10 W: its radiation (solved once by hand, with the solver of the day before) | 1.533 W | 1.531 W by hand from the temperature of its outside | |
| Big shut steel case on too few cells, chip's limit 88 °C | chip 78.3 °C, may be off by 14 °C | must say "Not judged" | 0.08 % |

The rules were in the repository before the solves: 15 % for the formula and the walls' radiation, 25 % for what shines through the
grilles. The shut 240 mm case was a blind test when it was first solved (13.47 K, with the solver before the thin outer cells): its
size and power were in no solve before. One case within a few percent does not show that accuracy: the formula itself is good for
about 15 %. Two rules were changed after a first look: the steel case with grilles compares only the heat the air takes, and
the board that does not radiate has the warm steel inside in its hand sum. Both sums had left out a real way out for the heat.

The formula for a whole warm block in still air is M. M. Yovanovich's, Nu = 3.47 + 0.97 x 0.513 Ra^0.25 on the square root of
the area. A formula, not read in the original.

**The numbers moved a lot in the last days, more than the doubt that was given with them.** On the Normal grid the case with two
grilles came out at 96.9 °C, "may be off by 1.9 °C", before the board got three cells through its thickness and the outer walls thin
first cells; now it is 88.5 °C. The main cause is known: both grids that were compared had a single cell through the board, so
comparing them could not show it (the closed case went from 106 to 108 °C down to 98 °C with three). It is mended; but the doubt
counts only what another grid changes, not what both get wrong.

**Is the stated doubt wide enough?** Measured since: the closed case, the slots, the grilles and the fan, each on three grids of
23,000 to 198,000 cells against one of about 500,000 ([dev/bench/cooling-doubt.md](../dev/bench/cooling-doubt.md)). No chip came
out cooler than on the finest grid. In 9 of 12 the distance was inside the stated doubt. 3 were outside, all shown too hot: the fan
case by 5.1 and 5.2 °C (stated 4.4) on 32,000 and 58,000 cells, the grilles by 2.8 °C (stated 1.6) on 23,000. On the Normal grid all
four were inside. What this does not measure: only the grid's part of the error, in four small cases with the same box and
chip, against a grid that has a doubt of its own (1.5 to 3.9 °C). It says nothing about the distance to a real case.

The solver itself against published measurements and formulas, every row with its source and its misses:
[dev/bench/air-5.md](../dev/bench/air-5.md).

All of them settled. The rule, per part, for the hottest place over the last rounds: it settled when the average no longer drifts and
the swing (highest minus lowest) is at most 0.5 °C or 1 % of the rise over the room, whichever is larger. Up to 5 % of the rise the
part is judged on the highest value and the swing is said. A wider swing is treated the same way only when its average and its highest
value came back the same in both halves of the last stretch. Otherwise, or while the average drifts, no part is judged.

The small grid shows the chip with the fan 4 °C hotter than the Normal one does: look at these rows for whether the study hangs
together, and use Normal for numbers.

What the results count as doubt when a part is held against its limit: how much the second grid changed, how much the air
swings, and in shares of the rise over the room 2 / n² where only n < 6 cells fit across a gap, 20 % in turbulent air, 15 % where the
grid is coarse for the warm air around the case, and for a grille whose hole size nobody gave the cube root of how much more holes
of 1 mm would brake slow air (warm air that rises by itself; up to 100 %). All of it stands in the way of a green ("Under its limit,
but not surely"); none of it takes a red back.

Not judged at all: a part beside a gap the grid lost (drawn 0.1 mm wide or less: no grid has it), a part too thin or too small for the
grid, and a body that stands for a fan or a grille. No finer grid is advised where none would help. When the calculation had less heat
than the study gives its parts, nothing is judged (red); heat on a body that stands for a fan or a grille is refused before the solve.
Results of a design that has changed since show no green: "Out of date: solve again", in the window, the legend, the panel and
the AI tools' answer.

A part that is shown under its limit is not judged ("Not judged: use a finer grid", amber, never green) when the grid's doubt is more
than a quarter of its rise over the room (and more than 2 °C), or more than its way to the limit, or when the solver itself says so (it
adds the error of thick cells at the walls, and a floor: 15 % of the rise with a fan and 6 % without on fewer than 100,000 cells,
10 % with a fan on more), or when no second grid could be compared. It says so in the table, on the
model, in the report and in the AI tools' answer. A coarse grid can settle and still be far off. The doubt stands in the way of a green, never of a red: a part shown over its limit is always "Too hot", with "(use a finer
grid to be sure)" behind it when the doubt is that large.
