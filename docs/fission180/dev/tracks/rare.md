# track/rare: faults that show up only sometimes (2026-12-23)

A checker's report, for Luca. Two reported faults and what turned up in 1,305 more window test runs on an overloaded machine.

## What was wrong and is right now (worst first)

1. **Fission could crash after a file window or a message box.** Qt has one object for your screen. Fission asked each window
   which screen it is on; the library between Python and Qt (PySide) then believed the screen was a part of that window, and
   Python's clean-up could delete it with the window. FreeCAD crashed a moment later, each time somewhere else.
   *Could you meet it?* Yes, though rarely: the question was asked for every window (Open, Save As, Export, Insert, messages);
   it needed Python's object of that window to be held in a circle. Fission no longer asks that way (`screens.py`), so it is
   repaired for all of them. *Proof:* a hook caught Python deleting the screen; with freed memory filled with
   rubbish the test crashed in 6 of 30 runs before, and in 0 of 28 after; the new test `screen_kept` fails with the old way.
   A detector in 354 scenarios found no other window, widget or screen of Qt's that Python deletes.
2. **One click on an origin square could count twice** (Split Body on the pulley). The row was not empty, it said "2 tools": the
   XY plane and the face behind it. The commands told the two apart by a clock (0.8 s), and the preview took 3 s. The other
   way it went wrong: the press counted as a held one, Select Other opened behind the preview and ate your next click.
   `track/b-sculpt` only made the preview slower; the fault is older. Now what takes a press says so, for origin squares, axes,
   pattern dots and cells in all commands. *Proof:* `square_click_once` fails without it in both ways.
3. **A toolbar of FreeCAD's could stay beside the ribbon** and push icons out (Rectangular Pattern and Mirror were gone once).
   Fission hid them at 0, 0.15 and 0.6 s after a switch; FreeCAD can show one later. Now it is hidden whenever it appears.
   *Proof:* `toolbars_stay_away`, through FreeCAD's own late path. The one failure seen was not caught in the act: this is the
   cause that fits it.
4. **Fission's check that a window fits the screen could mix up two windows**, or move one back that you had moved half off
   the screen. It now marks the window itself.

Tests that were wrong, not the program: `neon_effects` (relied on a real 200 ms), the command sweeps (sent Esc to the view
behind the window), `fillet_corner_limit` (30 s for a search that takes 27 s here).

## What was tried

Parts 3, 9 and 10 (354 scenarios), three times, six at a time on four cores: 350, 351 and 350 clean at the first try.
Not clean and not named above: `neon_start_dark` (every time, see below) and `move_speed`, `draft_live`, `ai_speed_alive`.
Those three measure speed and failed only on the overloaded machine; alone they pass (3/3, 4/4, 2/2). Not changed.

Then ten times each, on a busy machine: the two reported tests, the three new ones and the six others that were repaired or
could be touched by it. **110 of 110 clean.**

Held: 243 more scenarios outside those parts (planes, patterns, mirror, revolve, section, dialogs, ribbon, drawings), once:
242 clean; the other is `look_unchanged`, the same old menu picture as below. All 8,462 unit tests (28 skipped): four fail, see below.

## Still wrong or open

- `neon_start_dark` and `look_unchanged` fail every time: their picture of the CREATE menu is older than the new entry "Code"
  (24 pixels). The look pictures are not mine to change.
- Four unit tests fail every time, and the same without this branch's changes (checked on the commit before them):
  `test_ai_docs_library` (AI documentation 368,139 long, limit 360,000), `test_ai_wire` (tool list 254,516, limit 254,410),
  `test_ai_agent_freecad` (a gear and a spring are not cut to measure them; the spring's volume 631.646, not 631.655)
  and `test_code_freecad` (a swept spring 1188.075, by hand 1188.097). I did not look for their causes;
  it may be the FreeCAD of this sandbox.
- PySide does the same with `window()`, `windowHandle()` and `thread()`. No harm was found from them; the rule is in lessons.md.
- Clicks on sketch areas (Extrude, Revolve) still use their older rule (same spot, 5 s). It was not seen to fail.
- GitHub's own logs of the failures could not be read from here (network rule); I worked from repeats here.

## Look at it in five minutes

Make a wide block that reaches above and below the XY plane. MODIFY > Split Body, click the block, click the XY square where
it lies over the top: the row says "XY-plane", and OK works at the first click. Then MODIFY > Change Parameters > Export, save,
Import, open the file.
