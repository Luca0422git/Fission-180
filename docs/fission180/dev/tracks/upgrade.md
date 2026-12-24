# From 0.1.0-beta.5.0 to 0.1.0-beta.6.0: does anybody lose anything?

On branch `track/d2-configurations`, 2026-12-23. For Luca. **In one line:** no old design changes by being opened, every
setting is still there and the update takes the big download; one real danger was found, in designs that go to beta.6.0, back to beta.5.0 and here again, and it is repaired.

## 1. Old designs

The real beta.5.0 made the designs; the same measuring script then ran in beta.5.0 and in beta.6.0, and the two were compared.

| What | How many | Result |
|---|---|---|
| Opened, computed anew, an early size changed, saved, opened again: volume, place, size, names, timeline, red steps, 105,000 stored properties | 395 designs, made with every command beta.5.0 has a test or an example for, and 12 older fixtures (the SciForge ones too) | the same; two error messages are clearer |
| Opened in the real window: colours, eyes, line widths, undo list, the "changed" dot | 145 of them | the same |
| Three sizes 30 % up and back, five steps switched off and on | 724 designs, 8,668 changes | see below |

Differences, all of them repairs:

- **A body's first step switched off:** beta.5.0 left something wrong standing (the cylinder of a hole as a solid block). Now
  nothing wrong is left, and the steps after it are red until it is on again (245 of the 270 differences).
- **Switched on again:** in three designs beta.5.0 gave another part than before, without a word (a flange 140.7 mm wide instead
  of 130). Now it is the part it was (24 of the 270).
- A step you had switched off yourself no longer comes back because its sketch was switched off and on.

## 2. A design with new things, opened in beta.5.0

It opens, never crashes, shows the last shape, and saves. But **beta.5.0 says nothing** to the person, and a
released version cannot be changed any more. What it did to the file is repaired in beta.6.0:

1. **Forms, code parts and the render settings came back dead.** beta.5.0 saves them without the part that computes them. They
   looked right and never computed again. Now they are alive again when the design is opened, computed anew, and the log says so.
2. **A value of the configuration table was lost.** beta.5.0 took the new column "joint angle" for a colour and wrote over it. The
   new columns stand apart in the file now, where it does not touch them. If a row was switched there, the table says which
   columns it could not take along. (My earlier report said beta.5.0 refuses such a table. That was wrong.)

## 3. Settings
beta.5.0's window kept everything it can on a fresh user folder, then beta.6.0 started on it: 43 changed preferences, own look,
material, plastic and sheet metal rule, milling tool, CAM template, title block, pinned buttons, changed keys, recent file, AI key.
All there, all 269 stored settings the same. No setting, file name or AI tool of beta.5.0 is gone.

## 4. The update itself

- beta.5.0's own updater, given a beta.6.0 release in the shape of the real beta.5.0 one: Windows (installed and portable) takes the
  **full installer**, Linux the **AppImage**, the headset the **APK**; the same for a later 0.1.0-beta.6.0.1. Now a test.
- Why it is sure: the packing scripts changed, so the program's id differs from the one in beta.5.0.
- Repaired: a later change of the renderer alone did not count as "needs a full build". A patch would have left it out silently.

## Also repaired
- A chamfer could land on another edge, silently, when a fillet before it was switched off and on (beta.5.0 too).
- My own repair made programs without a window crash at their very end, for an hour on this branch. Found, repaired, tested.

## Not proved here

- A real update on Windows, on a real Linux computer and on the headset: beta.6.0 is not built yet. Only its decision is proved.
- Keys kept by Windows itself (DPAPI) and by a Linux keyring: here the key was in a file. That code did not change.
- Designs saved by a person with a mouse in beta.5.0; these were made by its commands without a window.
- In 4 of the 724 designs a size put back did not give the first part again, in both versions (`hole_references_follow_edge`,
  `sketch_trim_union`, `sm_flat_rip_points`, `sm_flat_rip_tube`). Looked into on 2026-12-23 with everything joined: three come back exactly
  now, with every size they have. In `sketch_trim_union` a corner that has no dimension moves by a few hundredths of a millimetre, as
  points without dimensions do.
- In beta.5.0 a base changed under a form or code part leaves that step's old shape standing. beta.6.0 puts it right.

Tests: `headless/older_version_check.py`, `unit/test_update_to_a_full_release.py`. Complete unit suite with FreeCAD: 681 of 690 files pass; the 9 others fail the same way without this work (on `5e35a73b`): `test_configurations_freecad` (the judge asks for 60 checks and has 51), `test_exact_volume_freecad`, `test_form_ai_freecad`, `test_form_entries`, `test_form_shell_freecad`, `test_lattice_freecad`, `test_same_answers_quicker`, `test_screens`, `test_sim_studies_freecad`. They were not repaired here.
