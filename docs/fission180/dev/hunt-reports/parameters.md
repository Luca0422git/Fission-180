# Bug hunt 2026-12-21: parameters (hunt/parameters)

This hunt stopped early: the parent session handed the area to a new session. Below is what was
found so far.

## Fixed

### 1. A parameter could be infinite or not a number (commit 2a5fd59b)
- **How to reproduce:** in Change Parameters, give a user parameter the value `1/0`, `1e400` or
  `sqrt(-1)`. It was accepted and became `inf` or `nan`. Another way: make `k = 2` (no unit) and
  `h = 100 mm / k`, then set `k` to `0`. `h` became infinite. Every step using that parameter then
  failed without saying why.
- **Fix:** `parameters_core.refuse_endless` refuses a typed value that has no finite answer, and
  `parameters.read` refuses a formula with no finite answer. `parameters.set_user` works the other
  parameters out again and puts the change back when one of them stops being a finite number.
  The refusal names it ("With that value h would have no finite value (a division by 0?)").
- **Test:** `Fission180Tests/headless/parameters_check.py` case `no_endless_values`. It failed
  before the fix and passes after (`CASES` in `test_parameters_freecad.py` is now 21).
- **Suites run:** parameters_check 21/21 ok. follow_parameters_check 35 checks, 0 BAD. Unit tests:
  `Ran 6736 tests ... OK (skipped=294)`. The GUI scenarios were not run.
- **CHANGELOG line:** Parameters: a value with no finite answer (1/0, a huge number, the square
  root of a negative number, or a 0 that another parameter divides by) is refused with the
  reason instead of breaking every step that uses it.

## Seen, not fixed (for the next session)
- A user parameter can be named `e`. In FreeCAD formulas `e` is Euler's number. Here the
  parameter wins (`e*2` used the parameter), but the name is confusing. Consider refusing it
  the way `pi` is refused.
- The name `_a` is accepted, but the error text for bad names says "starting with a letter".
  Either refuse `_` at the start or change the text.
- `w +` (an unfinished formula) typed for `w` is refused with "'w' cannot be worked out from
  itself" instead of a message that the formula is incomplete. `parameters.read` reports
  self-reference before the syntax error.
- `2*(3 + 4) mm` (a unit after a bracket) is refused. Fusion may accept it: check before changing.
- Not tried yet: renaming a parameter that sketch dimensions and features use (then reopening
  the file); switching a design between mm and inch with values in place; the dialog value
  boxes (Enter, Tab, Esc, arrows); Undo/Redo of add, rename and delete; d-name clashes (a user
  parameter named `d1` before a sketch makes its own d1).

## Probe scripts
These are quick headless probes run with `freecadcmd`. They are not kept: copy the cases above
into `parameters_check.py` instead.
