# Form, part B: the workspace (branch `form/window`)

## Next

1. Object Snap in Face, Subdivide, Insert Edge and Insert Point, as Fusion has it there too.
2. 30 pictures a second on a real graphics card (cannot be measured here).

## Built

- **The workspace** (`form_ui.py`, `form_draft.py`, `form_visit.py`): SOLID > CREATE > Create Form opens the FORM
  tab alone, with all its entries, icons, tooltips and pictures; Finish Form, Cancel Form; undo and redo inside
  and across Finish Form; the timeline's step opens it again. Checks: `form_first`, `form_bodies`.
- **The view and picking** (`form_view.py`, `form_look.py`, `form_mouse.py`, `form_pick.py`): Box, Control Frame,
  Smooth (Alt+1, 2, 3); clicks, Ctrl, Shift, window, lasso, loops, a row of faces (a face, then a
  double click on the one beside it), Loop Grow (Alt+O), Grow, Shrink, Ring, Invert. Checks:
  `form_first`, `form_looks` (looked at in Dark, Light and Neon).
- **Edit Form** (`form_edit.py`, `form_edit_ui.py`): the manipulator, Alt+drag, Soft Modification, symmetry.
  Checks: `form_edit`, `form_arrow`.
- **The registry** (`form_tools.py`) and picks outside the form (`form_outside.py`). Check: `form_outside`.
- **The four bodies, only with clicks**: `form_body_mouse`, `form_body_bottle`, `form_body_chair`,
  `form_body_knob`. Each is made in the form, finished, filleted, shelled, exported as STL (watertight, volume
  within 2 %), cut by a sketch, written for the printer (within 1 %), opened again from the timeline and pulled;
  fillet, shell and cut follow.
  `form_body_steps.py` holds what they share. "Only with clicks" has three exceptions: the view is turned by the
  view's own commands, not on the cube; choices and ticks in the form dialogs are set on the widget; the
  system's save dialog is stood in for.

Spec and sources: `docs/fission180/parity/form-window.md`.

- **Lines of a finished form** (`form_lines.py`, asked by `seam_edges`; decided by the parent session, **our guess about
  Fusion**): smooth inner lines are not drawn, hovered or picked, nor the dots where only such lines meet; creases, open
  edges and the edges of later steps are. Also on the inside of a Shell. After a mirrored copy or a Move in the timeline
  the older rule alone counts there, so some lines can come back. Checked in every `form_body_*`.

- **Object Snap** in Edit Form (`form_snap.py`): Object Snap, Snap Direction (World Space: the closest place, View Space),
  Offset; onto every solid, surface and mesh body in sight. Checks: `test_form_snap`, `form_snap`.

## Fixed

**A newcomer's walk** (`form_newcomer`: box, edit, symmetry, crease, a face deleted by mistake, Fill Hole, Finish Form,
Shell, undo all, redo all, save, open, edit again, save in the middle of a form). Six things stood in the way:

1. A design saved in the middle of a form and opened again at once: Finish Form failed (the workspace still held the
   closed design). The workspace goes with its design now.
2. An empty form said "Create a sketch to begin" in the timeline. It says how to go on now.
3. Fill Hole took the creases round the hole away without a word. It tells, and names the tick that keeps them.
4. Shell of a smooth form blamed the geometry kernel first. It says now that Tangent Chain takes every face, and what to do.
5. Edit Form's selection box read "Select fa... + 1 more", Mirror's prompts were cut off. Shorter words.
6. An older hint hung over the dialog that had just opened (`commands.hush`).

The four branches are joined here: `form/solid` 62c733a383, `form/modify` 088258903f, `form/create` 6a1c60a79b and `develop`
633133d63c. `Cage.knots` goes through every tool that builds a cage; only Make Uniform drops them (on purpose), and the
mirror's one-sided rebuild steps aside where there are any.

- **Shell of a finished form** (`shelling._skin`): OpenCASCADE's thick solid gave such a part back whole or turned
  inside out. The wall is made from the part's skin now, and tried first on parts with free-form faces where the walls
  stand square or smooth at the opening. This touches every such part, not only forms. Check: `test_shell_form_freecad`
  (measured at 200 places in the part). The part's exact box is remembered too, so these tries take 2 to 6 s, not 7 to 19.
- **A line moved the far side of the body** (`form_knots.run_on`): Subdivide of one face on a box of 20 mm moved the face
  across from it by 0.02 mm, since two lines waited for each other there. A line runs to its end now before the
  next starts. Check: `test_form_modify` (`test_far_away_nothing_moves`, red on `form/modify` itself on this machine).
- **Edit Form with several bodies** (asked for by D): a body dragged past another keeps its own symmetry
  (`form_edit.Move.cage`), and `form_tools.part` takes only the symmetries of the bodies asked for. Check: `test_form_edit`.
- `form_steps.box()` is gone; `form_steps.make` fits every CREATE dialog (asked for by C).

## Closed already

Nothing.

## Not done, not confirmed

- **Speed.** On this machine without a graphics card: own work 3.4 to 4.9 ms for each step of a drag with 96, 486 and
  1,944 faces, but only 22 to 25 pictures a second with drawing (an unchanged redraw alone takes 25 to 30 ms).
  The brief's 30 is not shown to be reached; `form_speed` checks our own work only, and now says so.
- Object Snap is in Edit Form only; it snaps when the mouse button is let go, not during the drag. Guesses are marked in the spec.
- **Shell** of a form: with Tangent Chain on (its default) a filleted bottom takes all faces with it, since they run on
  smoothly; the dialog says to turn it off. A wall thicker than the fillet is refused in words. Where a side leans at
  the opening the old ways are tried only, and may refuse.
- **For C:** Fill Hole on a form with circular symmetry refuses its default way, rightly, but the sentence says "clear
  the symmetry"; "try Fill Star or Collapse" would help more (the knob does that).
- **For D:** `test_form_script...test_an_open_rim` fails here and on `form/create` itself: a rim at
  29.999999999999996 is compared exactly with 30. Torus: a third click for the tube. Ctrl+Z could take back a
  corner of Face through the panel's `undo_inside`.
- **For the parent:** `parity-checklist.md` and the AI pages have to be made again (generated, not committed here);
  the outline's section 0.5 still calls sculpting out of scope. FreeCAD's own files: nothing changed.
  A shape in `theme_identity.json` did not match earlier (`dw_print.svg`, not touched by this branch).

## Tests run

On `5820cdec9a` (with `form/solid` 9a77df4221); after it only the VR ring changed, checked by `vr_menus` PASS (311) and the VR
and ribbon unit tests (845, OK).

- Form: `form_arrow` PASS (11), `form_bodies` (35), `form_create` (19), `form_edit` (35), `form_first` (47), `form_looks` (4),
  `form_modify` (48), `form_modify_part` (30), `form_outside` (15), `form_speed` (4), `form_body_mouse` (48),
  `form_body_bottle` (51), `form_body_chair` (44), `form_body_knob` (51): all PASS.
- Round about it: `seam_lines` (39), `seam_point_picks` (18), `modify2_shell` (53), `shell_draft_hollow` (72),
  `shell_rounded_box` (35), `regress_presspull_shell` (28), `ribbon_sweep` (282), `browser_more` (89),
  `browser_multi_select` (86), `browser_ghost` (35), `timeline_browser` (92), `timeline_browser_2` (133),
  `timeline_roll_view` (6), `timeline_hunt_fixes` (64): all PASS.
- **Red: `ribbon_customize`** (1 of 60): the Keyboard Shortcuts list cuts "Ctrl+Shift+Tab" off (96 pixels). The same on
  `develop` 633133d63c alone: not from Form.
- **Red: `check_waits`** 1 fixed wait, in `sketch_text_drag_lost.py`, which came with `develop`.
- With FreeCAD, without a window: `test_{form_ai,form_convert,form_modify,form_solid,form_step,seam_circle,seam_edges}_freecad` OK.
- The whole unit suite: 8,190 tests in 643 files. All of Form's are green. Red:
  - `test_vr_menus_core` was **ours**: Create Form was the 29th tool on the VR palette's SOLID ring, which holds 28 at full
    size. It is left off that ring now (it stays in CREATE's drop-down there), since a form cannot be shaped with VR hands
    yet. Decided here, not asked of Luca.
  - `test_ai_docs_contract` (6), `test_parity` (1): generated pages, to be made again by the parent.
  - `test_edge_kinds_freecad`, `test_legacy_freecad`: the same reds on `develop` 633133d63c alone, on this machine.
  - `test_thread_faces_freecad`: the same red on `develop` alone (a volume 0.0125 mm3 off in 11,251 after a rebuild).

## Change list

- New: Create Form. Push and pull a body like clay, then Finish Form turns it into an ordinary body.
- A form can be opened again from the timeline; fillets and cuts made after it follow.
- Edit Form: arrows, discs and cubes on whatever is picked; hold Alt to pull new faces out.
- Three ways to look at a form: Box, Control Frame, Smooth (Alt+1, 2, 3).

## For A, C and D: how tools plug in

`form_tools.py`'s first comment says it all. In short: `form_tools.TOOLS["Bridge"] = Tool("Bridge", needs,
options, run)` at the end of your own `form_*.py` (every `form_*.py` is imported by itself), the key is one of
`form_tools.ENTRIES`. **One visit has one `Cage` with all its form bodies as separate pieces**: a tool that makes
a body returns `form_tools.join(cage, new_cage)`.

A click scenario starts from `Fission180Tests/gui/form_steps.py` (where a point, edge or face is on the screen);
`gui/scenarios/form_first.py` shows how. Your tool's icon and ribbon entry are there already: it lights up as
soon as `TOOLS` has its key.

New since the first push:

- `Need("curves")` gives `form_tools.Outside`: `points`, `corners`, `closed` go straight into `form_create.Line`;
  `frame` (3 x 4: origin, X, Y, Z) for planes, axes, flat faces and a curve's sketch. `chain=True / False / "the
  option's name"` is Fusion's Chain Selection. The origin's planes and axes show by themselves while a box waits.
- Symmetry: a `Tool` with one selection box is run through `form_symmetry.apply` by the registry itself; say
  `symmetric=False` when `run` sees to it (all SYMMETRY tools), `symmetric=True` with several boxes when it
  may; `vectors` / `places` / `matrices` name the options that turn along.
- `most=2` on a need: the next box waits as soon as two are picked.
