# Track E, checked: simulation

Branch `track/e-check`, on top of `track/e-simulation`. Nothing of it is in `develop`.

**In short: the four new studies give the right numbers for what they were tested on. Four ways to a wrong number were found and
repaired (the first, second, fourth and fifth row); two of them were in Static Stress before this track.** Known limits are at the end.

## Was wrong, is right now (worst first)

| What a person did | What came out | Now |
|---|---|---|
| A very small pressure or acceleration, any study | **A million times too much**: the solver reads 20 characters of a number and lost the end of `7.68...e-06`. Static Stress warned that the forces do not add up; Buckling said nothing, or stopped | Right to 0.5 % |
| Moved a bolted pair with Prescribed Displacement (Static Stress too) | The bolt had -12,385 N instead of 4,997 N | 4,996 N, moved or not |
| Thermal Stress with a Bolt or Rigid Body Connector | Stopped with the solver's own words | Solves; a warm bolt grows, and a note says at what temperature. Against Shigley's formula 0.6 % off |
| Modal of a free part with Remove rigid body modes left on (AI connector, older setup) | 546 Hz instead of 1275 Hz | 1275 Hz, the setting does nothing there |
| Half a part with a symmetry plane, Modal or Buckling | A column that carries 4 times too much, "above" the margin | Same numbers (they are right for the half), with an amber warning before and a note after |
| Buckling under a sideways push | The first search missed the first mode (112 for 72); the number shown was right by luck, the words beside it wrong | Looked for twice, solved again round the smallest |
| Thermal Stress, material without a strength | No warning that there will be no safety factor | Said in the pre-check |
| Disk full while solving | "The model may not be a closed solid" | "The disk is full", the last results stay |
| Heat that never settles (a gigawatt) | CalculiX's last lines | A sentence about the size of the heat |
| Changed the design while the Pre-check is slow (big design, busy computer) | The light stayed on its old colour, green or red, until the next SETUP command. (Track E had repaired this for Undo only) | Right again once the design rests, after ten times as long as the check takes |
| A design in inches | Heat in W, mesh size in mm | BTU/h and inches |

## See it in five minutes

The report's own steps work as written, every number too; I clicked them for real (`sim_five_minutes`: 34 checks). New to look at:
1. After step 5, STUDY > New Simulation Study > Modal Frequencies. CONSTRAINTS > Structural Constraints, Type **Frictionless**, click the
   top of the bar, OK. The Pre-check light is amber: click it and read the sentence. Is it clear to you?
2. Any solved study in an inch design: the "i" beside the result. Heat is in BTU/h now.

## Tried, and it held

- **31 published benchmarks** (NAFEMS vibration and heat, ISO 10211, Timoshenko, Blevins, Incropera): heat within 0.1 %, vibration
  within 1.4 % on the finer mesh (a thick plate 4 %, where the published value is for a thin one), buckling within 2.4 %, heat
  stress within 3.3 %. Table with both mesh sizes: `parity/simulation.md`, "Published benchmarks".
- **Set up wrongly**: nothing held, held on an edge or a corner, no load, heat with no way out, loads on covered faces, 0 and
  negative values, 5000 °C, 1e15 N, materials without a value: each is said in words before the solver starts, or right after.
- **Units**: 212 °F is stored as 100 °C, 10 BTU/(h ft² °F) as 56.78 W/(m² K); a temperature difference is not shifted by 32.
- **Afterwards**: part made longer, material changed, another configuration: out of date, and right again on the way back. A face that
  an edit removes: the load is named. Save and reopen, with and without kept results: same numbers.
- **Cancel** at 28 places in the four types: nothing left behind, last results stay. **Four studies at once**: the same as alone.
  **Disk of 12 sizes, 64 kB to 7 MB**: a sentence or the right result, never a wrong number.
- Old checks run again: Static Stress 256 and 228 comparisons, connectors 149, the track's own 29: none fails.

## Still open

- **Remote on a finely meshed face takes minutes** (every type, older than this track): 4 s at 5 mm elements, not done after 50 s at 3 mm.
  Cancel works. The cause is how CalculiX ties the nodes; I found no safe quick repair.
- **A coarse mesh flatters thin parts**: a clamped 2 mm plate with 25 mm elements carries 17 % too much. The default mesh follows
  thin walls, a size typed by hand with that switched off does not.
- A study cannot be turned into another type: Clone Study keeps the type. (So there was nothing to test.)
- No heat flows through a bolt (the note says it).
- The NAFEMS and ISO sites are blocked here: I took the values from search results that quote the pages, not from the originals.

## Decided

1. A symmetry plane gets a warning, not a refusal: for a part resting on a smooth table the number is right.
2. A bolt has the mean temperature of the faces under its head and nut, and the usual growth of its material (steel 12 µm/m·K).

For the merge: `simulation_io.py`, `simulation_extras.py` and `simulation.py` changed for Static Stress too (first two rows above).
