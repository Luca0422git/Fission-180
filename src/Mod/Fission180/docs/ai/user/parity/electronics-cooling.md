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
| The same on the Normal grid, 198,000 cells, 150 s | chip 88.5 °C, may be off by 3.4 °C for the grid | | 0.001 % |
| Fan, 3 m³/h | chip 68.7 °C; the air leaves at 26.59 °C | 26.70 °C by P / (rho c Q) | 0.01 % |
| The same fan on the Normal grid, 198,000 cells, 278 s | chip 64.7 °C, may be off by 4.0 °C for the grid; against 85 °C "Stays cool enough", with all doubts up to 80 °C; the air leaves at 26.51 °C | 26.67 °C by P / (rho c Q) | 0.02 % |
| A fan with a data sheet (4 m³/h free, 10 Pa at most), without and with a guard on its hole, 25 % open | 2.95 m³/h at 2.63 Pa, chip 68.9 °C; 1.02 m³/h at 7.45 Pa, chip 76.4 °C | the fan's own line: 2.95 and 1.02 m³/h at those pressures | 0.06 % |
| The fan with a fixed flow, without and with that guard | chip 68.7 °C both times; the fan must make 2.75 and 64.4 Pa | the flow is given, so only the pressure may change; few small fans make 64 Pa | 0.01 % |
| Chip, spreader, 0.09 mm of air, sink; the same with 0.11 mm; 5 W | chip 256.0 °C; 266.7 °C | 0.09 mm is on no grid, 0.11 mm is: the two must fit together. Until the gap was counted 0.09 mm gave 138.7 °C | |
| Chip, 0.15 mm of air, spreader with a boss of 7 x 7 mm, 0.09 mm of air, sink; the same with 0.11 and 0.3 mm; 5 W | chip 216.1 °C; 222.7; 245.8 | the wider the gap the warmer, and no jump. Before: 148.7 at 0.09 mm | |
| Board, chip, 0.15 mm of air, a cap, a plastic pad, a spreader with a boss of 3.5 x 3.5 mm, 0.09 mm of air, sink; with 0.11 and 0.3 mm | chip 231.4 °C; 234.4; 242.3 (boss of 7 x 7 mm: 208.6; 213.7; 231.3) | the same. Before: 159.2 and 153.1 at 0.09 mm | |
| The same with the boss of 3.5 mm on 197,000 cells, gaps of 0.06, 0.09, 0.11, 0.13 and 0.3 mm | chip 215.9 °C; 220.2; 222.3; 223.5; 229.2 | the same | 0.01 % |
| A board with 3.4 mm holes on four 6 mm posts, 55,000 to 75,000 cells (Fast): empty holes, pins with 0.2 and 0.5 mm play, steel screws with 0.2 mm play | chip 119.0 °C; 119.0; 119.0; 118.2 | 119.0 °C without posts | 0.06 % |
| A closed case with a heater whose way out is a gap of 0.09 mm, or one of 0.3 mm that lets the same through, and a battery that stands apart; 190,000 cells | battery 61.1 °C; 60.7 | the two must be alike | 0.04 % |
| A loose metal sheet of 0.3 mm on a sink, 1 mm (0.6 mm) of air, a chip of 5 W, all leaning 35 (15) degrees, 190,000 cells | between chip and sheet 29.0 °C (29.7) | the grid makes the sheet thicker, so it touches the chip there: 0.8 °C (4.4) before that air was counted | 0.01 % |
| A pin in a bore with a plastic sleeve of 0.06 mm, which the grid makes one cell thick; with 1 mm, which it has | chip 112.9 °C, "Not judged"; 80.7 °C | too warm, never too cool; must not be judged | |
| The fan's slots with six cells each instead of one | chip 64.37 instead of 68.71 °C | the change must lie inside the doubt that is left: 6.6 °C for the grid alone | |
| A sink that touches the chip, 0.08 mm over it, 0.12 mm over it; 5 W | chip 153.4 °C; 161.8; 163.9 | the gap in between must fit in | 0.003 % |
| Closed case with four screw holes in the lid, without and with a Vent on the lid | chip 98.9 and 98.6 °C | the Vent may not cool more than the holes that are drawn (0.4 % of the lid) | 0.01 % |
| Two studies solved at the same time | 95.8819 and 68.7131 °C | the same numbers alone, to the last digit | |
| Two warm plates, 8 mm apart, 80 mm high | 6.45 W/(m² K) | 5.86, Bar-Cohen and Rohsenow 1984 (their formula, worked out here): +10 % | 0.02 % |
| A fan's case drawn, solved and read with the AI tools | chip 67.1 °C | within 12 K of the one above (a little smaller case) | |
| Steel case, 300 x 200 x 100 mm, 1 mm walls, 10 W, two grilles 40 % open, 68,000 cells | its sides and lid give the air 5.57 W | 5.46 W by the formula: +2 % | 0.02 % |
| The same with a board that does not radiate: all that is radiated | 1.331 W | 1.275 W by hand, 0.204 of it through the grilles: +4 % | 0.002 % |
| The same with the board as it is: what shines out through the grilles | 0.787 W | 0.697 W by hand: +13 % (without bars it would be 1.635 W) | 0.006 % |
| Shut steel case, 240 x 160 x 80 mm, 1 mm walls, 6 W, 60,000 cells | its outside is 13.73 K over the room | 13.89 K by the formula and radiation: -1 % | 0.0003 % |
| Shut steel case, 300 x 200 x 100 mm, 10 W: its radiation (solved once by hand, with the solver of the day before) | 1.533 W | 1.531 W by hand from the temperature of its outside | |
| Big shut steel case on too few cells, chip's limit 88 °C | chip 78.3 °C, may be off by 15 °C | must say "Not judged" | 0.08 % |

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
four were inside. Since then the doubt has floors (15 % of the rise with a fan, 6 % without, below 100,000 cells), and all 12 would be inside: the fan
case states 6.6 °C, the grilles 4.0. That proves nothing new, because the floors were taken from these same runs. What this does not measure: only the grid's part of the error, in four small cases with the same box and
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
of 1 mm would brake slow air (warm air that rises by itself; up to 100 %). The first of these is not charged to slots and holes through
which a fan's fixed flow must go: the fan sets how much air passes there, not the grid. That holds only when every fan has a fixed
flow, closing those slots would shut the inside off from the room, each is cut into one body that makes no heat and is no deeper than 3 times its
width (of a fan's own hole only what the wall goes round, not what lies behind it), and in the result the air goes one way through them and adds up to the fan's flow. Then only how the air divides between them stays
in doubt: each slot is taken to get size x (1 + 2/n²) of it on the grid and its drawn size in reality, and the slot that gets the most too much
sets the doubt. By hand, slots of 9 and 1.6 mm with 5 and 2 cells: 60 % too much in the small one. Gaps between parts, cooling fins, fans with a data sheet and slots without a fan are charged in full. A straight gap that is over 1.1 times wider on the grid than drawn (a slot of 1.6 mm
can become 2.4, where the grid has one line for two close faces) is said, and its extra width counts as air too much. Checked by giving every slot
six cells (`fans_slots`): the chip changed by -4.4 °C on a small grid with 1 cell in the slots (stated for the grid alone: 6.6) and by -0.6 °C on the Normal one with 2
(stated: 4.0). All of it stands in the way of a green ("Under its limit,
but not surely"); none of it takes a red back.

Air between two bodies that is too narrow for the grid's cells is counted: on every face between two filled cells the drawing says how much air
lies on the line through both middles, and that face gets the resistance of so much still air, with radiation across it. The same goes for a sheet
that has no cell of its own. What a pair of bodies lets through altogether is then set to what nine lines per cell find, so that
steps on a round or slanted gap do not count twice. Checked by hand (`every_false_touch`): pins, feet, a boss, a cut in one part: within 11 %, a pin in a bore on
few cells half of what it should be (the warm side). Gaps under 0.03 mm between round or slanted faces count as touching.

Not judged at all: a part too thin or too small for the grid (a sheet made one cell thick holds back more than it really does; its own temperature is a rough guess),
every part joined to one of these by touching, over any number of parts, and a body that stands for a fan or a grille. A part that touches none of them is judged. Parts behind or
beside a sheet that the grid makes thicker, that lies between two others and through which heat must go, get a doubt of their own: 100 % of their rise. It counts only where the sheet is over 1.25 times as thick on the grid as drawn, along the lines from the one
part to the other: a round post, a spacer, a rubber foot or a flat round pad only gets another outline there and lets through 1.00 to 1.03 of what it does as drawn (27 of them on two grids), so it is not doubted. The play of a screw in a spacer is
shut off: no air goes through, so its width on the grid is no doubt either, unless over 1 % of the heat could cross it as drawn (a chip under its cap). Measured: a battery beside fins on
a plastic pad of 0.3 mm that leans 35 degrees came to 48.3 °C instead of 58.6 (44 % of its rise); beside a sleeve of 0.06 mm round a pin to 62.9, with 62.8 for a
sleeve of 1 mm that holds back the same and 63.0 for none. A touching pad that leans 2 to 8 degrees can conduct up to 1.39 times too well (3 °C at a chip, inside the 18 stated). Which sheets are made thicker: only round or slanted ones. Flat walls and lids down to 0.5 mm, a bent steel tray, pads, foils, labels and fins of 0.4 mm
were all judged on Fast, Normal and Fine, and so were a chip in a round can of 1 mm and in cases with round corners (20 designs, with a stand-in for the airflow). No finer grid is advised where none would help. When the calculation had less heat
than the study gives its parts, nothing is judged (red); heat on a body that stands for a fan or a grille is refused before the solve.
Results of a design that has changed since show no green: "Out of date: solve again", in the window, the legend, the panel and
the AI tools' answer.

A part that is shown under its limit is not judged ("Not judged: use a finer grid", amber, never green) when the grid's doubt is more
than a quarter of its rise over the room (and more than 2 °C), or more than its way to the limit, or when the solver itself says so (it
adds the error of thick cells at the walls, and a floor: 15 % of the rise with a fan and 6 % without on fewer than 100,000 cells,
10 % with a fan on more), or when no second grid could be compared. It says so in the table, on the
model, in the report and in the AI tools' answer. A coarse grid can settle and still be far off. The doubt stands in the way of a green, never of a red: a part shown over its limit is always "Too hot", with "(use a finer
grid to be sure)" behind it when the doubt is that large.

## The solver's benchmarks

The air and heat solver was written for Fission 180, with NumPy and SciPy only and from papers, not from another program's code.

What it does: steady air on a grid of boxes, finer near parts and in gaps (finite volumes, velocities on the faces between
cells; pressure by the SIMPLEC method, Van Doormaal and Raithby 1984; QUICK for what the air carries, Leonard 1979, damped where
it would overshoot). Heat goes through solids and air in one system. Warm air rises by its true weight (ideal gas). Turbulence is
the LVEL model (Agonafer, Gan-Li and Spalding 1996), made for slow air among many parts; it is faded in between laminar and
turbulent flow by a rule of our own. Radiation is counted with rays, and what a surface does not take up it
sends on (net radiation method, Howell, Menguc and Siegel). The bars of a grille and the blades of a fan stop their share of it.

Cells: 1 mm thick on the outside of a case, three through a circuit board under a chip, six or more in narrow gaps where the number
of cells allows it. In still air a thick first cell takes up too much heat. The two published cavities show how much, with the
first cell as a share of the warm layer: 1 % too much at 0.08, 3 to 4 % at 0.15, 9 to 13 % at 0.25, 20 to 22 % at 0.4.

What "settled" and "swings" mean: that the numbers stand still, or that their average and their highest value come back the same.
**"Swings" says the number stands still, not that it is right.** Checked on the cabinet over 2,000 rounds: the average of a short
stretch was right within 0.3 degrees, its highest value within 1.5 degrees (2 % of the rise).

How far the grid may have it wrong is a number of its own, the doubt: 0.7 times the change from a rougher grid, plus the error of
thick first cells. It is never less than 15 % of the rise over the room with a fan and 6 % without on fewer than 100,000 cells, and
10 % with a fan on more; a part that swings gets 2 % on top. These floors are taken from measurements
([four cases on 23,000 to 500,000 cells](../dev/bench/cooling-doubt.md)), not derived. When the doubt is more than a quarter of a
part's rise, the part is not judged and the study asks for a finer grid.

How to read the table: "hot side" means the solver shows parts hotter than they really are, the safe error. "Cool side" means
parts are really hotter than shown, the dangerous one. "Original": the published number was read in the publication itself.
"Copied": it was read in another paper that quotes it. "Formula": worked out here from the published formula. No constant of
the solver was adjusted to a case in this table; only the doubt described above uses what the table and the cavities showed.

Commit f3cc2dc246d, 57 of the 59 quick rows and 70 of the 74 fine ones within their tolerance
([the full record](../dev/bench/air-5.md)). "Off" is the finest grid tried, "off on few cells" the quick set. **Bold** is a miss.
Later changes (the doubt, two things in one hole, closed gaps) left all 59 quick rows the same to the last digit.

| What | Ours | Published | Off | Off on few cells | Side | Source | Read |
|---|---|---|---|---|---|---|---|
| Layered wall with an air film: W through it | 0.09972 | 0.09972 | +0.0 % | +0.0 % |  | resistances in a row | formula |
| Cube in a room, radiation alone: degrees above it | 94.98 | 94.98 | +0.0 % | +0.0 % |  | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: e s A (T^4 - T0^4) | formula |
| Two black squares face to face, the heated one: degrees above the room | 64.77 | 64.73 | +0.1 % | -0.1 % |  | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares | formula |
| Two black squares face to face, the other: degrees above the room | 16.75 | 16.73 | +0.1 % | -0.4 % |  | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: view factor of two equal squares | formula |
| Cube of emissivity 0.9 in a closed shell of 0.09: degrees above it | 73.5 | 72.71 | +1.1 % | +1.0 % | hot | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces | formula |
| Cube of emissivity 0.2 in a closed shell of 0.2: degrees above it | 117.4 | 117 | +0.3 % | +0.4 % |  | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces | formula |
| Groove 10 mm wide and 25 mm deep in metal of emissivity 0.2: emissivity of its mouth | 0.5635 | 0.6 | -6.1 % | -6.1 % | hot | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces | formula |
| Groove 10 mm wide and 25 mm deep in metal of emissivity 1.0: emissivity of its mouth | 0.9825 | 1 | -1.7 % | -1.7 % | hot | Howell, Menguc, Siegel, Thermal Radiation Heat Transfer: enclosure of two grey surfaces | formula |
| Sliding lid, Re 100: largest speed difference on the middle line (part of the lid's speed) | 0.004573 | 0 | 0.0046 | 0.0034 |  | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I | copied |
| Sliding lid, Re 400: largest speed difference on the middle line (part of the lid's speed) | 0.001756 | 0 | 0.0018 | 0.0082 |  | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I | copied |
| Sliding lid, Re 1000: largest speed difference on the middle line (part of the lid's speed) | 0.003392 | 0 | 0.0034 | 0.0147 |  | Ghia, Ghia, Shin, J. Comput. Phys. 48 (1982) 387, table I | copied |
| Warm and cold side, square, Ra 1e+03: Nusselt number | 1.118 | 1.118 | -0.0 % | -0.0 % |  | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 | copied |
| Warm and cold side, square, Ra 1e+04: Nusselt number | 2.245 | 2.243 | +0.1 % | +0.1 % |  | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 | copied |
| Warm and cold side, square, Ra 1e+05: Nusselt number | 4.523 | 4.519 | +0.1 % | +0.2 % |  | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 | copied |
| Warm and cold side, square, Ra 1e+06: Nusselt number | 8.836 | 8.8 | +0.4 % | +1.0 % |  | de Vahl Davis, Int. J. Numer. Methods Fluids 3 (1983) 249 | copied |
| Warm and cold side, cube, Ra 1e+05: Nusselt number | 4.341 | 4.337 | +0.1 % | +0.5 % |  | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) | copied |
| Warm and cold side, cube, Ra 1e+06: Nusselt number | 8.668 | 8.641 | +0.3 % | +1.8 % |  | Tric, Labrosse, Betrouni, Int. J. Heat Mass Transfer 43 (2000) 4043 (in arXiv 1903.08882, table 2) | copied |
| Two plates, Re 500: friction times Re | 95.89 | 96 | -0.1 % | -0.8 % |  | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 | formula |
| Two plates, walls at one temperature: Nusselt number | 7.545 | 7.541 | +0.0 % | +0.1 % |  | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 | formula |
| Two plates, even heating: Nusselt number | 8.239 | 8.235 | +0.0 % | +0.3 % |  | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 | formula |
| Square duct, Re 500: friction times Re | 57.34 | 56.91 | +0.7 % | -0.4 % |  | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 | formula |
| Square duct, walls at one temperature: Nusselt number | 2.99 | 2.976 | +0.5 % | +1.0 % |  | Shah, London, Laminar Flow Forced Convection in Ducts (1978); the numbers as in Incropera, table 8.1 | formula |
| Two plates, Re 10000: friction factor | 0.03627 | 0.0292 | +24.2 % | +18.4 % |  | Dean, J. Fluids Eng. 100 (1978) 215 | formula |
| Two plates, Re 10000: Nusselt number | 32.21 | 30.03 | +7.3 % | +9.3 % | cool | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction | formula |
| Two plates, Re 30000: friction factor | 0.02539 | 0.02219 | +14.4 % | +12.6 % |  | Dean, J. Fluids Eng. 100 (1978) 215 | formula |
| Two plates, Re 30000: Nusselt number | 74.13 | 70.82 | +4.7 % | +6.9 % | cool | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction | formula |
| Two plates, Re 100000: friction factor | 0.01915 | 0.01642 | +16.6 % | +16.0 % |  | Dean, J. Fluids Eng. 100 (1978) 215 | formula |
| Two plates, Re 100000: Nusselt number | 191.7 | 180.2 | +6.4 % | +7.2 % | cool | Gnielinski, Int. Chem. Eng. 16 (1976) 359, with Petukhov's friction | formula |
| Square duct, Re 10000: friction factor | 0.02723 | 0.03148 | -13.5 % | -15.1 % |  | Petukhov (1970) on the hydraulic diameter | formula |
| Square duct, Re 10000: Nusselt number | 23.46 | 30.03 | -21.9 % | -19.2 % | hot | Gnielinski (1976) | formula |
| Step, Re 800: eddy behind the step ends | 5.929 | 6.1 | -2.8 % | -10.9 % |  | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) | copied |
| Step, Re 800: eddy at the top begins | 4.689 | 4.85 | -3.3 % | -13.5 % |  | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) | copied |
| Step, Re 800: eddy at the top ends | 10.38 | 10.48 | -1.0 % | -6.5 % |  | Gartling, Int. J. Numer. Methods Fluids 11 (1990) 953 (in arXiv 2511.18820, table 3) | copied |
| Upright plate 100 mm, 10 K warmer, Ra 9.7e+05: Nusselt number | 16.3 | 16.8 | -3.0 % |  | hot | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 | formula |
| Upright plate 100 mm, 40 K warmer, Ra 3.1e+06: Nusselt number | 22.2 | 22.2 | -0.0 % | +1.0 % |  | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 | formula |
| Upright plate 100 mm, 80 K warmer, Ra 4.6e+06: Nusselt number | 25.19 | 24.49 | +2.9 % |  | cool | Churchill, Chu, Int. J. Heat Mass Transfer 18 (1975) 1323 | formula |
| Gap of 1 mm between warm plates, 4 cells across: speed of the air (mm/s) | 6.932 | 6.165 | +12.4 % | +12.4 % | cool | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) | formula |
| Gap of 1 mm between warm plates, 6 cells across: speed of the air (mm/s) | 6.504 | 6.165 | +5.5 % | +5.5 % | cool | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) | formula |
| Gap of 1 mm between warm plates, 8 cells across: speed of the air (mm/s) | 6.354 | 6.165 | +3.1 % | +3.1 % | cool | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) | formula |
| Gap of 1 mm between warm plates, 12 cells across: speed of the air (mm/s) | 6.247 | 6.165 | +1.3 % | +1.3 % | cool | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) | formula |
| Gap of 1 mm between warm plates, 24 cells across: speed of the air (mm/s) | 6.183 | 6.165 | +0.3 % |  |  | flow between parallel plates, g b dT s^2 / (12 nu); the heat follows it (Nu = Ra'/24) | formula |
| Upright plates 3 mm apart, Ra' 2.5: Nusselt number | 0.1002 | 0.1029 | -2.6 % |  | hot | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 | formula |
| Upright plates 4 mm apart, Ra' 7.9: Nusselt number | 0.2917 | 0.3116 | -6.4 % | -6.0 % | hot | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 | formula |
| Upright plates 6 mm apart, Ra' 39.9: Nusselt number | 1.032 | 1.107 | -6.8 % |  | hot | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 | formula |
| Upright plates 8 mm apart, Ra' 126.1: Nusselt number | 1.851 | 1.85 | +0.0 % | +0.2 % |  | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 | formula |
| Upright plates 12 mm apart, Ra' 638.3: Nusselt number | 3.094 | 2.947 | +5.0 % |  | cool | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 | formula |
| Upright plates 16 mm apart, Ra' 2017.4: Nusselt number | 4.117 | 3.95 | +4.2 % | +5.2 % | cool | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 | formula |
| Upright plates 24 mm apart, Ra' 10213.1: Nusselt number | 6.005 | 5.93 | +1.3 % |  | cool | Bar-Cohen, Rohsenow, J. Heat Transfer 106 (1984) 116 | formula |
| Air along a plate, Re 3000: Nusselt number | 32.8 | 32.42 | +1.2 % | +2.0 % | cool | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 | formula |
| Air along a plate, Re 30000: Nusselt number | 101.9 | 102.5 | -0.6 % | -0.5 % |  | Pohlhausen's boundary layer, 0.664 Re^1/2 Pr^1/3 | formula |
| Upright heat sink, fins 25 mm, 25 W: degrees above the room | 21.4 | 20.6 | +3.9 % | +7.6 % | hot | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart | original |
| Upright heat sink, fins 25 mm, 25 W: W given to the air | 18.48 | 18.35 | +0.7 % | +0.6 % |  | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart | original |
| Upright heat sink, fins 25 mm, 125 W: degrees above the room | 77.29 | 71 | +8.9 % |  | hot | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart | original |
| Upright heat sink, fins 25 mm, 125 W: W given to the air | 96.98 | 97.5 | -0.5 % |  |  | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart | original |
| Upright heat sink, fins 5 mm, 25 W: degrees above the room | 42.12 | 34.5 | **+22.1 %** |  | hot | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart | original |
| Upright heat sink, fins 5 mm, 25 W: W given to the air | 14.6 | 15.55 | -6.1 % |  |  | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 8, read off the chart | original |
| Upright heat sink, fins 5 mm, 125 W: degrees above the room | 152.9 | 132 | **+15.8 %** |  | hot | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart | original |
| Upright heat sink, fins 5 mm, 125 W: W given to the air | 75.29 | 81.5 | -7.6 % |  |  | Tari, Mehrtash, Int. J. Heat Mass Transfer 56 (2013) 574, figures 18, read off the chart | original |
| Heat sink with 4 fins, air at 3.7 m/s: K/W | 1.622 (swings) | 1.48 | +9.6 % | +14.3 % | hot | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) | original |
| Heat sink with 4 fins: pressure drop in Pa | 9.381 (swings) | 9.3 | +0.9 % | -2.9 % |  | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) | original |
| Heat sink with 7 fins, air at 3.7 m/s: K/W | 1.047 (swings) | 1.04 | +0.7 % | +4.9 % |  | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) | original |
| Heat sink with 7 fins: pressure drop in Pa | 11.1 (swings) | 11.2 | -0.9 % | -0.8 % |  | arXiv 2612.24937, table 4: a finer calculation (k-omega SST) | original |
| The same with 7 fins: K/W against the measurement | 1.047 (swings) | 1.123 | -6.8 % | -2.9 % | cool | measured: 8 % above the finer calculation, arXiv 2612.24937 (with 2 mm of plate and paste more; +-5 to 7 %) | original |
| Heated bar in a channel, Re 800: Nusselt number | 18.05 | 19.12 | -5.6 % | -3.3 % | hot | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) | original |
| Heated bar in a channel, Re 1500: Nusselt number | 21.01 | 27.22 | -22.8 % |  | hot | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) | original |
| Heated bar in a channel, Re 3000: Nusselt number | 21.32 (swings) | 40.17 | **-46.9 %** | -38.7 % | hot | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) | original |
| Heated bar in a channel, Re 6000: Nusselt number | 41.97 (swings) | 59.3 | **-29.2 %** |  | hot | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) | original |
| Heated bar in a channel, Re 13000: Nusselt number | 79.1 (swings) | 91.56 | -13.6 % |  | hot | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) | original |
| Heated bar in a channel, Re 10000: Nusselt number | 47.82 (swings) | 79.01 | **-39.5 %** |  | hot | measured: Young, Vafai, J. Heat Transfer 121 (1999) 34, equation 13 (+-4 to 9 %) | original |
| Closed cabinet, 100 W, bare: warmest middle board above the room (K) | 81.98 (swings) | 81 | +1.2 % | +4.0 % | hot | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) | original |
| Closed cabinet, 100 W, black: warmest middle board above the room (K) | 66.26 (swings) | 59 | +12.3 % | +16.3 % | hot | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) | original |
| Closed cabinet: a bare one is warmer than a black one by (K) | 15.73 (swings) | 22 | -28.5 % | -29.1 % |  | measured: Wankhede and others, THERMINIC 2007 (arXiv 0801.1043), figure 15a, read off the chart (+-1 K) | original |
| Fan against a grille: m3/h | 8.668 | 8.668 | +0.0 % | -0.0 % |  | hand calculation: fan line = grille loss (Idelchik) | formula |
| Fan against a grille: Pa | 11.94 | 11.94 | -0.0 % | +0.0 % |  | the same | formula |
| Slow air through a grille with 2 mm holes: Pa | 0.1086 | 0.1086 | +0.0 % | -0.0 % |  | Ishizuka's fit to his measurements, 40 (Re b^2 / (1 - b))^-0.63 | original |

### Where not to trust it

- **A part standing alone in a stream of air** (a fan blowing at one tall chip), slow air or fast: the measured bar warmed up by
  up to 47 % less than shown (hot side). It misses its measurement from Re 3000 to 10000, and why is not known.
- **Narrow gaps with few cells across**: too much air goes through, by 2/n² with n cells (12 % with 4, 3 % with 8), so parts
  beside them come out too cool (cool side). The study says so when it happens.
- **Turbulent air** along walls: the heat it takes up is known to about 20 %, up or down. In the square duct it is 19 to 22 %
  too little (hot side), between two plates 5 to 9 % too much (cool side).
- **Cooling fins with a fan** need at least 4 cells between two fins. The measured sink with 7 fins comes out about 30 % too warm on
  every grid with 3 (hot side), and 0 to 7 % with 4 or more. On the fine grid it is 7 % too cool against the measurement (cool
  side), which itself is known to 5 to 7 %. The sink with 4 fins stays 10 to 14 % too warm (hot side).
- **Upright cooling fins without a fan**: 25 mm fins 4 to 9 % too warm (hot side). The reference is itself a
  calculation, fitted by its authors to measured temperatures, and was read off charts.
- **Short upright fins without a fan**: 5 mm fins come out 22 % too warm at 25 W and 16 % at 125 W (hot side), **both misses**. We
  could not explain it; the reference may be the odd one, not proved. Neither the number of cells changes it (five grids of 60,000 to
  400,000 cells give 41.8 to 42.4 degrees above the room, the paper 34.5; one had 5 cells over the fins' height and 7 across the gaps)
  nor the turbulence model (41.7 to 42.1), and the sizes and materials are the paper's. Worked out from its table 3, its short fins would give the air twice the
  heat of its own flat plate, with 70 % more surface.
- **A closed cabinet full of boards**: 1 % too warm when bare and 12 % when painted black (hot side; 4 and 16 % on few cells). The paint
  helps less than in the measurement: 16 degrees instead of 22 (**28 % too little**). So do not trust how much a coat of paint
  brings. The paper does not give the boards' surface and height; 0.9 and 180 mm are our assumption.
- **Few cells on a large case**: walls and boards take the cells and too few are left for the air; the parts can come out far too
  hot (hot side). The doubt is then large and the study does not judge.
- **Grilles with fine holes and slow air**: they brake more than their open area says. Without the size of the holes too much
  air is let in (cool side).
- **A slanted or curved sheet thinner than the cells** becomes stairs, one cell thick. No air passes, but heat runs along it less
  well than in the real sheet (1.7 times the warming in a strip at 30 degrees; hot side for the part heating it). In a body that
  has both thick parts and such a sheet it can run too well (cool side). The study names the body.
- **Parts up to 0.1 mm apart** touch on almost every grid. The solver counts the air between them when the bodies are given as meshes, as the study
  does; bodies given as plain boxes (the benchmarks here) are named instead and not corrected.
- **Two things in one hole**: a guard or a filter on the hole of a fan brakes the air and stops radiation as if it lay
  behind it. Two fans in one hole are refused.
- **Long eddies behind steps and tall parts** end 7 to 14 % too early on few cells, 1 to 3 % on many. One that still grows very
  slowly may be called settled: the step on 60 cells was, 8 % short of its length.
- **Radiation**: within 1 % of the formulas for closed spaces, 6 % too little out of a deep, narrow groove of bare metal (hot
  side). That half of a fan's area lets light through is an assumption; no data sheet gives it.
- **A chip on a board** (three cases, 2 W): without a fan the chip changes by 1.3 degrees or less between 23,000 and 200,000 cells.
  With a fan it is still 4.6 degrees (10 % of its rise) cooler on 200,000 cells than on 60,000 (hot side).

### Speed

Measured on a cloud machine with four calculations at a time, each on one core, the rough grid included
([record](../dev/bench/cooling-doubt.md)):

| Case (chip, board and case) | about 200,000 cells | about 500,000 cells |
|---|---|---|
| closed | 42 s | 93 s |
| with vents | 53 s | 122 s |
| with two grilles | 110 s | 188 s |
| with a fan | 225 s | 488 s |

A cabinet with eight boards, whose air never rests: 4 to 5 minutes for one state on the fine grid.
