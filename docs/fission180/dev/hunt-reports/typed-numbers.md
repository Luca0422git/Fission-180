# Parity report: what a typed number means (typed-numbers)

Branch `parity/configurations`. The question: a person types "1,000", "1.000,5", "1 000", "1,5", "1/2",
"1 1/2 in" or "5 MN" in any box of the app. Is it ever taken for another number without a word?

## Next

1. **Open for Luca: what "1,000" means.** Until he decides it is refused everywhere, with both readings
   in the sentence. On a computer that writes decimals with a comma it used to be 1; now it is refused
   there too, also when somebody types "2,125". If that gets in the way, the one place to change is
   `typed_number.number`.
2. FreeCAD's own dialogs (Preferences of FreeCAD, its other workbenches) read numbers their own way. They
   are not part of Fission 180's windows and were left alone.

## The rule (`fission180/typed_number.py`)

| Typed | Means |
|---|---|
| 2.5, 2,5, 12,50, 0,125 | a comma or a dot is the decimal sign, whatever the computer's language |
| 1,000.5, 1.000,5, 1,234,567 | thousands: with both signs, or one that comes back, there is one reading |
| 1.000 | 1: a dot alone is always the decimal point |
| 1,000, 12,500 | refused: "'1,000' can mean 1000 or 1: type it as 1000 or as 1.000." |
| 1 000, 1,5,5, abc, nothing | refused; the box shows the number from before |
| 1/2, 2*3 | worked out |
| 1 1/2 in | 38.1 mm, also in a mm box |
| 5 MN, 5 mN | mega and milli: a factor of 1 000 000 000 apart |

## What was wrong

| # | Where | Typed | Was | Now |
|---|---|---|---|---|
| 1 | **Every plain number box** (about 60: feeds, percentages, sheet sizes, study settings, weights, counts) | 1,5 | **15** on an English computer | 1.5 |
| | | 12,50 | **1250** | 12.5 |
| | | 1/2 | **12** | 0.5 |
| | | 1.5 on an Italian computer | **15** | 1.5 |
| 2 | **Every value box, Change Parameters, configurations, CSV, the AI's sizes** | 1,000 | **1**: our reader refused it, then FreeCAD's was asked and made 1 of it | refused |
| 3 | A CSV file with commas, 1,000 without quotes | 1,000 | **1** (the line was cut at the comma) | the line is refused and says why |
| 4 | Scale factors, positions along a path, tolerances, section depths, texture sizes, probe places, a 3D sketch's distance | 1,000 | **1** (each had its own way to read a comma) | refused |
| 5 | Sheet metal and plastic rules | 1,5 | refused | 1.5 |
| 6 | A size typed first in an empty design | 1/2 | "not a value" | 0.5 |

Number 2 is why these checks run in the real program: the unit tests of the reader were green, and the
box still took 1.

## How it is kept that way

- `number_box.NumberBox` and `WholeBox` take the place of Qt's number boxes. A unit test looks for Qt's own
  in the source, and for a comma turned into a dot by hand (`test_typed_numbers.NoReaderOfItsOwn`).
- `test_typed_numbers`: 16 texts through 7 readers. `headless/typed_numbers_check.py` (26 checks): the readers
  with FreeCAD behind them. Scenario `typed_numbers` (real keys, in English, Italian and "C").

## Tests run

- `typed numbers done 26`, none BAD. Unit tests without FreeCAD: 7096 run, all pass.
- 121 scenarios that type into boxes (refusals, units, formulas, fillets, sweeps, pipes, patterns, sheet
  metal, plastic, drawings, Manufacture, configurations, canvases, every ribbon command opened and closed):
  PASS. Four failed at first and were put right: the iso-surface's value above the highest (its box now takes
  it and says it is nowhere), "-nan" in a sketch box (says "Not a number" again), and two sweeps that did
  not know Create Configured Design does its work at once. They ran over several commits of this branch,
  not all on the last one.
- Not run: the rest of the scenario list, Windows, an Italian or German computer (its language was set in the
  test).

## Change list

- Fixed: "1,5" typed in many number boxes was taken as 15, "12,50" as 1250 and "1/2" as 12. They are
  now 1.5, 12.5 and 0.5, on every computer.
- Fixed: "1,000" was taken as 1. Fission 180 now asks whether you mean 1000 or 1.
- Fixed: a list of parameters (CSV) with 1,000 in it no longer makes a parameter of 1.
- New: sums, fractions and other units in those boxes too ("2*3", "1 1/2 in").
