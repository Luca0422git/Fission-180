# Checker: the red "Quest and phone" job (branch `track/headset`)

Both red runs of 2026-12-23 (`d-configurations`, `f-render`) had the same two causes, and both were in
the program, not in the test. Extrude's OK press was lost, and the test's end then closed the
design with Extrude still open, which crashed.

## What was wrong and is right now (worst first)

1. **Closing a design while a number was being typed crashed Fission, on the desktop too.** Every open
   design went with it. It happened with Extrude, Fillet, Chamfer, Press Pull and Offset Face when a design is
   closed without a question from the program: for instance when the Quest quits Fission from Meta's menu.
   Why: the closing 3D view takes the keyboard, the box beside the arrow then takes its number, and the
   arrow asks the half-deleted view for its camera. Now the open dialog goes first.
   *Proof:* crashed every time on purpose before, never after, with about 50 commands' dialogs (a sketch, Fillet, Measure and a form's shapes among them), closed from code and with the tab's x.
2. **Closing a saved design's tab with Extrude open lost the extrusion without a word.** The design
   counted as unchanged, so there was no question and no new version. Now the open command is finished
   first, as Close All always did, with the number still being typed.
   *Proof:* a 40 x 30 x 10 box with a 5 mm radius circle extruded 7 mm: the file held 12000 mm3, now 12549.78 (= 12000 + pi x 25 x 7).
3. **In VR, a press on a button did nothing when the dialog had just changed its size.** A value typed a moment
   before makes the dialog taller or shorter; until VR had a new picture of it, every press on it was thrown
   away, though OK had not moved. It even felt like a click in the hand. A dialog that changed *during* the
   press lost the click as well. Now what the person sees and presses is what is clicked, also when it moved.
   A button that is gone or covered is still never clicked; that feels different (longer, softer).
   *Proof:* GitHub's failure came back word for word with the old code (dialog changed 13 and 15 frames
   before the pull); the new code clicks in the same moment (9 and 13 frames). 12 of 12 made-up cases failed before, none now.
4. New Component, Text and Create Sketch stayed open after their design was gone, with errors in the log. They go with it now.

## What was tried and held

- The whole Quest check on an overloaded machine (4 cores, load 5 to 7), 10 times on the final code: 10 of 10 green,
  519 checks each. The series before it was 9 of 10: a third flake, in the test (`vs2_lands`). It counted as
  flicker what is not: the dot leaves a guide, then settles on a grid line. It now fails when the dot goes *back*.
- Load alone never brought the lost press back, also with the old code; the timed runs under 3 are its proof.
- Quitting with a design saved, changed or its sketch open; quitting with Extrude or Fillet open; a sketch's
  dimension box with a number typed. The AI connector refuses to close a design while a command is open.
- 28 neighbouring scenarios (closing, saving, recovery, drawings, simulation, VR menus, pointer, app): green.

## Look at it in five minutes

Desktop: a box, save it, sketch a circle on top, Extrude, type 7 and do not press Enter, click the tab's x.
Open the design again: the 7 mm are there. Headset: Extrude, type 15, press OK at once, a few times.

## Still open

- Change Parameters, Sheet Metal Rules and Grid Settings stay open when the *program* closes the design under
  them. A person cannot get there: these windows block the rest.
- A form's edit dialogs (Edit Form, Insert Edge...) did not open in the sweep: not tried.
- Not tried on a real Quest, nor with Monado's simulated headset (it needs a build): the pretend headset only.

## Decided without asking

- A tab's x and quitting finish the open command (OK if it can be, else Cancel) before Fission asks about
  saving. If you then press Cancel, the command is done, and Undo takes it back. What Fusion does here is not checked.
- A refused press only feels different; it shows no message, since the new dialog is in front of the person already.

## New tests

Scenario `close_with_dialog` (22 closes), step `changed_dialog` in scenario `vr_panels`. A VR failure message now lists the
last presses and why one was not taken; the job prints the top of a crash's trace too.
