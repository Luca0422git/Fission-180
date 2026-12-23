# Checker: everything new in the headset (second job, on branch `track/headset`)

The joined version (sculpting, lattices, render, code, configurations, new studies) with the pretend headset, on a
FreeCAD that was made as poor as the headset's: every module, package and program that the released app does
not have was taken out. That is what found the first two faults; the ordinary check cannot see them.

## What was wrong and is right now (worst first)

1. **Closing a design while a lattice was being worked out crashed Fission.** On a computer the progress window keeps
   you from doing it. In the headset two things went round it: VR's own menu, and Quit from Meta's menu. VR's menu now
   says "Fission 180 is still working: wait for it, or press Cancel."; Quit stops the work first, then keeps your designs.
   *Proof:* crashed on purpose before; scenario `close_while_working` now.
2. **The laser over a lattice stopped the picture: 3.4 pictures a second** with 1.1 million triangles. Released betas do
   the same with any big mesh (5.0: 3.7). Now 110 (the pretend headset's most is about 200). Every move of the laser tried every triangle, twice: the
   list of what can be skipped was only made when the desktop's window draws, and in a headset it never does. *Proof:* the table below; a new step in the Quest check.
3. **A solved study lost its results without a word** when its design was opened and saved in a headset or on a phone
   (there is no simulation in that app). The settings stayed, an hour of solving was gone. It is said when the design
   opens and again at the save, with where the results are: in Version History, "The file as it was found".
   Manufacture setups were checked too: they come through whole.
4. **Code froze the headset's picture for 7 seconds** (300 small rounded blocks; there is no second program there to do the
   work). Now 0.8 s at most, with a progress window and Cancel.
5. The search on a phone and in the headset offered the Simulation workspace, which is not there.
6. Two false warnings: when a lattice was opened, and when Check All was stopped by closing its design.

## Tried, and it held

- **What the headset's app lacks:** no new file needs anything that is missing there. A new test keeps it so
  (`test_headset_imports`).
- **Opened, saved and opened again** in the poor FreeCAD: a lattice, a program, a form, a render setup, a configuration
  table, a solved modal study, a Manufacture setup.
- **Made with the controllers:** a lattice of 510,000 triangles (the picture stood still for 0.7 s at most), a program, a
  configuration table. **Create Form** and **Render** say in one sentence that they need a computer.
- **Closed in the middle**, a number half typed: Edit Form, Sculpt with the button still down, Insert Edge, Bridge, Thicken,
  Clay Analysis, Scene Settings, Code while it runs, Check All, a render (the picture is finished, as meant), a study while
  Gmsh or CalculiX works. No crash, no program left, and a form with a typed number is in the file after the tab's x.
  Wrap Mesh, stopped in the middle, says so and closes cleanly.

- **The checks on the final code:** Quest check 3 of 3 green (521 checks each), phone check green, `xr_check.sh` with the real VR
  module and Monado's simulated headset green. Its three parts that need the Android build's files (gl4es twice, fonts) were skipped here.
  One test was wrong and is repaired: the axis lines were counted in one row of pixels while the pretend head sways.

## Speed and memory in the pretend headset, against beta 5.0 on the same machine (each twice)

| | beta 5.0 | now |
|---|---|---|
| Empty design | 0.7 ms, 490 MB | 0.7 ms, 498 MB |
| Sculpted part (600 faces of clay), laser moving | 0.9 to 1.0 ms, 495 MB | 1.4 to 1.6 ms, 519 MB |
| 1.1 million triangles, at rest | 1.0 ms, 731 MB | 1.0 ms, 736 MB |
| 1.1 million triangles, laser moving | **266 ms** | **4.9 ms** |

Milliseconds are Fission's own work for one picture; a headset has 14. Drawing itself is not in them (the pretend headset draws
nothing). Beta 5.0 has no lattices or forms: it got the same triangles as a mesh and the same surface as a plain body.

## Still open

- Not tried: a real Quest, real speed there, the real renderer (a stand-in was used), Windows.
- After a save in the headset, an AI app on the computer still gets the study's old main numbers; everything else there
  says "no results yet: solve it".
- On a real headset the first look at a big lattice still costs some pictures: a look there is several times dearer than here.

## Decided without asking

- Saving there is not forbidden, only said: the settings are safe and the results can be had back.
- The branch: my first message allows only `track/headset`, so this is on it, not on `track/headset2`.
