# Efficiency sweep, chunk 10 (prefs_core ... revolve_ui: 31 files, 29,041 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with
its tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`.

## For Luca, in plain words

The biggest problem in this part of Fission 180 is **work done while you drag a handle**. When you
drag the height arrow of a Box (also Cylinder, Sphere, Torus) or the angle disc of a Revolve,
Fission 180 does a full "is this a cut or a join?" boolean of the whole part **for every little
mouse step**, on the same thread that draws the picture. On a 486-face test part one such step
cost about 0.1 s in the sandbox; on the Quest's phone-class processor it will be several times
that, so the drag stutters and, in VR, frames are dropped. The fix keeps the same answers: work
out "cut or join" once per preview instead of once per mouse step, and remember the answer so
the preview does not work it out a second time (S10-01, S10-05).

Next come things that happen **every time the mouse moves** in common dialogs (Extrude, Revolve,
Press Pull, Sweep, Loft): the shaded sketch areas re-measure every area's centre and plane on each
mouse move (1.5 ms per move for 31 areas here, before the rest of the test), a check "is the part
in front?" copies the whole part, and the dragged handles run timers 33 times a second even when
nothing moves (S10-03, S10-06, S10-07, S10-09, S10-15, S10-16).

Then there are a few **freezes on a click**: clicking a body with curved (free-form) faces makes
the little read-out at the bottom right measure it exactly, which took 1.4 s for a three-face
lofted part here, and part of that work is done twice (S10-02); a Replace Face step (and Press Pull
with Tangent Chain) looks for tangent faces in a way that grows with the square of the part: 1.25 s
on an 86-face part, 0.07 s with the same answer done the smart way (S10-04).

Last, some **memory kept for nothing**: a Remove step keeps a full copy of the body (about 1 MB for
a 486-face part), the mesh reader keeps a whole solid after it finished, and the shaded sketch
areas are drawn from two copies of the same triangles (S10-08, S10-10, S10-13).

None of the fixes changes what you see or what gets built; each one names the tests that prove it.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average 4.3 to 5.6 during the runs),
FreeCAD 1.1.4 AppImage (`.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd`), no GPU.
Scripts (scratch): `.fission180-cache/quest-native/sweep/s10/bench_s10.py`, `bench_s10b.py`,
`bench_filter.py` (PySide6 with `QT_QPA_PLATFORM=offscreen`). Times are min / median / max of
3 to 20 runs; the medians are the ones quoted. Quest numbers are **guesses** (marked so): the XR2 Gen 2 is a phone-class
ARM CPU; CPython and OpenCASCADE are expected several times slower than this sandbox per core.
Where a cost was not measured, the text says "not measured".

Test parts: a 120 x 80 x 10 plate with 0 / 20 / 60 holes and its outer edges filleted (26 / 46 /
86 faces); a 200 x 200 x 20 plate with 96 rectangular pockets (486 faces, 1,164 edges); a lofted
B-spline solid (3 faces, free-form); 31 flat sketch-like regions.

## Findings (ranked by expected saving on the Quest)

### S10-01 A full boolean of the part on every drag step of Box/Cylinder/Sphere/Torus and Revolve handles (freeze, per event)

- When: every mouse step while a size arrow (primitives) or the angle disc (Revolve) is dragged
  on a new step whose operation was not picked by hand (the default).
- Evidence:
  - `primitives_ui.py:1889-1898` `_handle_dragged` -> `self._changed()`; `primitives_ui.py:1592-1600`
    `_changed` calls `self._auto_operation()` synchronously before `schedule()`;
    `primitives_ui.py:1577-1590` -> `self._auto(self._base_shape())`;
    `primitives_ui.py:1566-1575` -> `primitives.base_shape` = `tip.Shape.copy()` (deep copy,
    `primitives.py:370`); `primitives_ui.py:883-884` -> `primitives.auto_operation`
    (`primitives.py:322-338`): `base_shape.common(tool).Volume`, and `distToShape` when they do
    not overlap.
  - The drag steps arrive from `LinearHandle._poll` (`primitives_ui.py:491-504`), which runs on a
    30 ms timer and on every mouse move while dragging (`taskui.poll_on_move`,
    `primitives_ui.py:313`).
  - Revolve: `revolve_ui.py:2155-2173` `_dragged` -> `_changed` (`revolve_ui.py:2216-2225`) ->
    `_auto_operation` (`revolve_ui.py:2194-2214`): `revolve.to_global(base.Shape, base)`
    (a deep copy when the body is placed, `revolve.py:107-114`) and `revolve.auto_operation`
    (`revolve.py:761-776`): `tool_shape` (revolves every profile face, `multiFuse`),
    `base_shape.common(tool)`, two `Volume`s, maybe `distToShape`. Steps come from
    `AngleHandle._poll` (`revolve_ui.py:391-410`).
  - Measured (486-face plate, 30 mm box tool): deep copy 15.6 ms, `common` + `Volume` 100.6 ms
    median: about 0.12 s of blocked GUI thread per drag step in the sandbox.
  - Press Pull already avoids this (its drag only moves a picture, `presspull_ui.py:739-751`).
- Saving: ~0.12 s per drag step on a 486-face part here (guess: 0.3-0.5 s on the Quest), i.e. the
  difference between a drag that follows the hand and one that updates a few times a second.
- Fix (same results): while a handle is dragging, do not call `_auto_operation()` from `_changed()`;
  set a flag and call it at the start of `_recompute()` (`primitives_ui.py:1602-1614`,
  `revolve_ui.py:2227-2236`) just before `_apply()`, which is the first place the operation is
  used to build. Non-drag changes keep calling it at once. The preview is built with the same
  inputs it was built with before (the last step's), so the step and the combo end the same.
- Behaviour risk: the Operation combo switches to Cut when the preview arrives, not on the
  intermediate mouse step (previews already follow drags at a steady pace, `taskui.py:1836-1860`).
  `limit_key` includes "operation" (`primitives_ui.py:1710-1712`) but the primitives' limit checks
  do not depend on it (`primitives_ui.py:1706-1708`). Low.
- Test: GUI scenarios of Box / Cylinder / Torus / Revolve that drag into the part and expect Cut;
  `check_waits.py`; count `primitives.auto_operation` calls per drag in a new scenario (expect one
  per preview, not one per step).
- **Verification (CONFIRMED, fix safe):** `LinearHandle._poll` calls `on_drag` whenever the value
  changed (`primitives_ui.py:491-504`) and `taskui.PollOnMove` queues one poll per mouse move while a
  button is held (`taskui.py:418-451`), so `_handle_dragged` -> `_changed` -> `_auto_operation` runs
  once per changed poll. Re-run of `bench_s10b.py` (load average 9.9): deep copy 18.3 ms median
  (14.2-22.3), `common` + `Volume` 111.2 ms median (107.5-139.7): same as reported. Wider than
  reported: `CoilPanel` and `GearPanel` are `PlacedPanel`s too (`coil_ui.py:37, 68`,
  `gear_ui.py:48, 124-127`); the Gear's `_auto` ignores `base`, yet `_auto_operation` deep-copies the
  tip through `_base_shape()` on every drag step for nothing (`primitives_ui.py:1577-1583`). Revolve's
  `_released` runs `_changed` twice (`revolve_ui.py:2175-2178`). The deferral is safe: at release
  `_drag` is already False when the poll calls `on_drag` (`primitives_ui.py:445-449`), so the last
  value is decided at once; "dragging" can be `any(h.dragging() ...)` as at `primitives_ui.py:1835`.

### S10-02 The selection read-out measures a free-form body exactly on every click, with the splits done twice (freeze, per event)

- When: every selection change (60 ms after it) for the whole session: the read-out installs an
  application-wide selection observer at import (`properties_readout_ui.py:229-247, 262-279`), and
  `commands.py:690-695` imports every `*_ui.py` at startup.
- Evidence: a body (or a component's body) selected -> `properties_readout_ui.py:65-84` ->
  `mass_exact.volume(shape)` and `mass_exact.area(shape)`; each runs `_converged`
  (`mass_exact.py:91-112`), which splits the solid with up to 3 General Fuses
  (`mass_exact.py:84-88`, counts 4 / 8 / 16) for any free-form solid of up to 400 faces
  (`mass_exact.py:50-58`). Volume and area each do their own splits of the same solid with the
  same counts. Measured on a 3-face lofted solid: volume 1,054 ms (3 splits), then area 382 ms
  (2 more splits at the same counts as volume's first two). Two bodies selected also run
  `distToShape` between them (`properties_readout_ui.py:118-123`). The Properties dialog does the
  same work for every body on each selection change while it is open
  (`properties_ui.py:137-173, 183-210, 273-288`; `mass_exact.solid_properties` splits again, and
  `material.mass` integrates `body.Shape.Volume` once more, `material.py:601-606`).
- Saving: ~1.4 s per click on a free-form body here (guess: 4-6 s on the Quest); re-selecting a
  body already measured (Ctrl-click a second body) costs nothing with the cache.
- Fix (same numbers): (1) a small LRU (8 entries) in `properties_readout_ui` of `_item()` results
  keyed by (document, object, sub-element, `shape.hashCode()`, the global placement matrix);
  (2) in `mass_exact`, let `volume()` and `area()` of one solid share the pieces of
  `_split(shape, count)` through a per-call memo (a `volume_and_area(shape)` used by the read-out;
  `solid_properties` can share the same memo). Same pieces, same sums.
- Behaviour risk: a General Fuse may touch its argument's tolerances (the comment at
  `rebuild.py:779`); today area's splits run after volume's on the same shape. Sharing the pieces
  must be checked to give the same six-digit texts. Medium-low.
- Test: `book_looks_materials.py:440-442` and `replay_05_carabiner.py:602-604` (read-out texts),
  `book_looks_empty.py:167-170`; the mass_exact unit tests; a new case that compares
  `volume()`/`area()` with the shared version on the NREAL spline wall.
- **Verification (CONFIRMED with corrections; fix as written NOT safe):** the read-out path is as
  described, but "every click on a free-form body" is too wide: a click in the 3D view selects a face
  (`Body.Pad.Face3` -> short `Face3`, `hole_common.py:123-140`), which measures only that face
  (`_face_area`, one `_converged` on the face); the whole-body path runs when a body is selected
  without a sub-element (browser, body selection). Ctrl-adding a body re-measures every body already
  selected (`properties_readout_ui.py:104-111`), which the cache does help. Re-run
  (`.fission180-cache/quest-native/sweep/s10/verify/me.py`, load ~10): volume 1,464 ms (counts
  4/8/16), area 715 ms (4/8); with the split pieces shared, volume and area are bit-identical
  (34848.621818433 / 6964.440172569) and both take 1,605 ms: ~0.57 s saved. Three corrections the
  fix needs: (a) key on the object's own `obj.Shape.hashCode()` plus the global placement:
  `bodies.global_shape(copy=False)` returns a new baked copy for a placed body or one in a moved
  component (`bodies.py:360-365`), whose hashCode is new on every call (the cache would never hit);
  (b) `hashCode()` comes from the TShape's address: the LRU must keep the shape itself (or confirm
  with `isSame`), or a new shape allocated where a freed one was could return a stale volume;
  (c) `_converged` stops on time (`SLOW_S`, `mass_exact.py:29, 107`): with shared pieces `area()`
  runs faster and, on a solid slow enough to hit the 2 s limit, may try one more count than today,
  giving a (more converged) different number on those solids only.

### S10-03 Shaded sketch areas re-measure every area on every mouse move (cpu/battery, per event)

- When: every mouse move while a profile picker is shown: Extrude (`extrude_ui.py:1303-1321`),
  Revolve (`revolve_ui.py:1448-1457`), Press Pull with nothing picked (`presspull_ui.py:314-321`),
  Sweep, Loft, Emboss, Flange, Rest (`curve_pick.py:103-105`, `emboss_ui.py:313`,
  `sheetmetal_flange_ui.py:443`, `plastic_rest_ui.py:216`).
- Evidence: `profile_pick.py:621-636` `_moved` -> `region_at` -> `_region_hit`
  (`profile_pick.py:477-489`): for every region, `ray_hit_t` (`profile_pick.py:75-77`) reads
  `face.Surface` twice (a new geometry object each time) and `face.CenterOfMass` (a surface
  integration), then `ray_plane` computes `mouse_ray` again for each region (`profile_pick.py:48-56`:
  `getPoint`, `getCameraType`, `getCameraNode`); `face.Area` is integrated again for each hit
  comparison. Revolve asks the same question up to two more times per move
  (`revolve_ui.py:1540-1552` `_new_area_at`, `1605-1617` `_something_else_at` from the axis
  picker's `line_at`, `revolve_ui.py:592-603`). With a thin Extrude, `curve_at`
  (`profile_pick.py:338-370`) projects every discretized point of every sketch curve
  (`discretize(Deflection=0.05)`, `profile_pick.py:324`) to the screen on every move.
- Measured: `face.Surface` + `face.CenterOfMass` for 31 regions: 1.45 ms per mouse move (median),
  0.00 ms when read once. The mouse ray per region and the curve projections were not measured.
- Saving: >= 1.5 ms per mouse move for 31 areas here (guess: 5 ms+ on the Quest, at 60-120 moves
  a second while the mouse is over the view), more with text profiles and thin extrudes.
- Fix (same results): in `ProfilePicker.__init__` / `set_through` keep per region its plane
  (normal from `Surface.Axis` or `normalAt(0, 0)`, point `CenterOfMass`) and `Area` (`TextArea`
  already keeps them, `profile_pick.py:131-135`); in `_region_hit` compute `mouse_ray` once per
  call and intersect each stored plane with the same arithmetic as `ray_plane`. For `curve_at`,
  keep the projected points and recompute them only when a view key (camera position,
  orientation, height / heightAngle, viewport size) changes.
- Behaviour risk: none expected (same numbers, read once; regions never change while a picker
  lives: `remove()` drops them, `profile_pick.py:687-707`).
- Test: Extrude / Revolve / Sweep / Loft profile-picking GUI scenarios (thin extrude curve
  picking too); a unit test that `_region_hit` gives the same region and point as before.
- **Verification (CONFIRMED, fix safe):** re-measured (`verify/rh.py`, the same 31 regions):
  `Surface` x2 + `CenterOfMass` 1.33 ms median per move (1.26-1.53); for scale, `isInside` for the
  31 regions 0.60 ms and `Area` 0.69 ms (the first stays after the fix, the second is cached by
  it). Revolve's extra calls (`revolve_ui.py:1540-1552, 1605-1617`) happen only when the mouse is near
  a drawn axis (`line_at`, `revolve_ui.py:591-603`), so "up to" is right. A click is worse than a move:
  `_region_near` calls `_region_hit` up to 16 times (`profile_pick.py:491-511`), so the cache saves
  most there. Regions are built once (`profile_pick.py:255-282`) and dropped in `remove()`.

### S10-04 Tangent Chain compares every face with every face, rebuilding edge lists inside the loops (cpu/freeze, per operation and per design open)

- When: every recompute of a Replace Face step (Tangent Chain is on by default,
  `replace_face.py:35, 384-385`: on every earlier change and every design open), and every face
  click in Press Pull / Offset Face with Tangent Chain ticked (`presspull_ui.py:464-465`).
- Evidence: `presspull_core.py:467-493`: for each face taken from the queue, for every other face,
  `face.Edges` is rebuilt (`:480`), and for every edge `other.Edges` is rebuilt again (`:481`):
  O(F^2 E^2) `isSame` calls and O(F^2 E) list builds. `recognize.py:537-556` (Topology) already
  shows the cheap way: an edge-hash index built once.
- Measured (same chain both ways, `same=True`): 26 faces 66.6 ms -> 4.2 ms; 46 faces 339 ms ->
  18.5 ms; 86 faces 1,250 ms -> 71.8 ms.
- Saving: ~1.2 s per Replace Face recompute on an 86-face part here (guess: 3-5 s on the Quest),
  ~17 times less.
- Fix (same result, same order): build `face.Edges` once per face and an index edge
  `hashCode()` -> [(face name, edge)] (confirm each candidate with `isSame`, as hashes can
  collide); for the face taken from the queue walk the other faces in face order and, per face,
  its shared edges in `face.Edges` order, exactly as now (the sketch is in
  `.fission180-cache/quest-native/sweep/s10/bench_s10.py`, `tangent_chain_hashed`).
- Behaviour risk: low (the order of `found` is kept; verified identical on three parts).
- Test: golden models with Replace Face and Press Pull Tangent Chain; a unit test comparing old
  and new `tangent_chain` on the fillet golden parts.
- **Verification (CONFIRMED, fix safe; saving depends on the chain):** `verify/tc.py` ran the old and
  the hashed version from EVERY face of the three plates (158 start faces): identical lists every
  time. Times (load ~9): the 26-face chain on the 86-face plate 1,300 ms -> 71 ms (as reported), but
  from a face whose chain is only itself (a hole wall) 26 ms -> 9.4 ms. So the ~1.2 s is for a long
  tangent run (a filleted outer skin); a plain face saves ~17 ms. The hashed sketch indexes every
  face's edges even for a one-face chain; building it lazily would keep small chains cheap.

### S10-05 The same "cut or join?" boolean and the same revolved tool are built again inside one preview (cpu, per operation)

- When: every preview rebuild of a new Box/Cylinder/Sphere/Torus with Join, and of a Revolve.
- Evidence: primitives: `_changed` already ran `auto_operation` (S10-01), then `_apply` ->
  `primitives.build` -> `tool_shape` + `joins_nothing` (`primitives.py:934-940, 348-360`) ->
  `base_shape` deep copy + `auto_operation` boolean again on the same inputs.
  Revolve: `_apply` -> `_test_bodies` builds `tool_shape` for the bodies row
  (`revolve_ui.py:1319-1324, 2272`); `revolve.build` -> `participants_of(... tool_shape)`
  (`revolve.py:1363-1365`, `extrude_bodies.py:232-247`) and `joins_nothing` -> deep copy of the
  tip + `auto_operation` -> `tool_shape` again + `common` (`revolve.py:779-792, 1371-1376`).
- Measured: one extra deep copy + `common` = ~0.12 s per preview on the 486-face plate (S10-01
  numbers); the extra `tool_shape` revolutions were not measured.
- Saving: one boolean and up to two revolutions + multiFuse per preview (guess: 0.3 s+ per preview
  on the Quest for a mid-size part).
- Fix (same results): a last-result memo of the auto-operation answer keyed by (tip name,
  `tip.Shape.hashCode()` read without copying, body global placement matrix, kind, the options
  that shape the tool (all but "operation" and "expressions")); for Revolve also memoize
  `tool_shape` per (profile keys, their shapes' hashCodes, `axis_line`, `sweep(options)`) and hand
  out `.copy()` of it to booleans (a copy is far cheaper than `revolve` + `multiFuse`).
- Behaviour risk: low; keys must include everything the result depends on (the hashCode changes
  on every recompute of the tip).
- Test: primitives and revolve GUI scenarios (Join that touches nothing becomes New Body; Cut
  into the part), golden models with primitives and revolves.
- **Verification (CONFIRMED for primitives; the Revolve half is mostly REFUTED):** primitives: a Join
  preview runs `joins_nothing` -> `base_shape` copy + `auto_operation` again
  (`primitives.py:934-940, 348-360`), as reported. Revolve: in the dialog `_apply` passes
  `options["bodies"] = bodies_row.for_build(...)` (`revolve_ui.py:2272-2273`), a list ([] or the
  bodies) or None (`bodies_row_ui.py:142-167`); `participants_of` calls `tool_fn` only when
  "bodies" is a string ("auto", `extrude_bodies.py:243-245`), and `joins_nothing` runs only when
  participants is None (`revolve.py:1371-1376`), i.e. when the bodies test failed. So a Revolve
  preview does NOT copy the tip and run `common` again; what is repeated is `tool_shape` (revolve +
  `multiFuse`): once in `_changed`'s `auto_operation` (`revolve.py:770`) and once in `_test_bodies`
  (`revolve_ui.py:1319-1324`). Memo caveat as in S10-02: a key made of `hashCode()` must keep the
  shape referenced (TShape address reuse).

### S10-06 "Is the part in front?" copies the whole part and runs a boolean on each click, and on each mouse move near a curve (cpu, per event)

- When: every click in a profile picker (`profile_pick.py:653-657`), and every mouse move within
  6 px of a sketch curve in a thin Extrude (`profile_pick.py:362-369`).
- Evidence: `_is_hidden` / `curve_at` call `self.occluder()`: Press Pull's occluder deep-copies the
  tip every call (`presspull_ui.py:306-311` -> `extrude._to_global`, `extrude.py:379-385`);
  Extrude / Revolve / Sweep / Loft use `profile_pick.shown_part` (`profile_pick.py:718-732`), which
  copies when the body is placed. `hidden_by` (`profile_pick.py:87-102`) reads `shape.BoundBox`
  twice (each a full bounding-box pass) and runs `shape.common(line)`.
- Measured (486-face plate): `hidden_by` with the copy 44.4 ms, without it 30.7 ms; one
  `BoundBox` 0.67 ms.
- Saving: ~14 ms per click here from the copy, plus the whole 45 ms per mouse move near a curve
  in a thin extrude when the answer is cached (guess: x3-4 on the Quest).
- Fix (same answers): `hidden_by` reads `BoundBox` once; the picker caches the occluder's shape
  keyed by (base name, `base.Shape.hashCode()`, body global placement) and calls `to_global` only
  when the key changes; a per-picker memo of `hidden_by` results per (curve sub, rounded point,
  view direction, shape key) for the hover path.
- Behaviour risk: low (the shape only changes with a recompute, which changes the key).
- Test: Extrude thin-curve scenarios, Press Pull sketch-area scenarios, the through=True picking
  scenarios (book report nozzle).
- **Verification (CONFIRMED, wider than reported; the rounded-point memo is NOT safe):** the copy is
  not only "for placed bodies": Extrude's occluder uses `extrude._to_global`, which copies whenever
  the step is in a body (`extrude.py:379-385`, `extrude_ui.py:1325-1329`); Sweep and Loft use
  `curves.to_global`, which copies even at identity (`curves.py:52-58`, `sweep_ui.py:540-542`,
  `loft_ui.py:574-576`); only Revolve's `revolve.to_global` skips it (`revolve.py:107-114`).
  Re-run (load ~10): `hidden_by` with the copy 96.6 ms, without 73.6 ms; `BoundBox` 0.68 ms (same
  ratio as reported). The occluder-shape cache and one `BoundBox` read keep the answers; a memo keyed
  by a ROUNDED point can flip the answer for a point at the part's silhouette (the rounding moves it
  across the edge): keep exact keys or drop that memo. As in S10-02 (b), a key made of
  `base.Shape.hashCode()` must keep `base.Shape` itself referenced, or a recomputed base whose new
  TShape landed at a freed one's address would reuse a stale occluder.

### S10-07 Handle and placing timers poll 33-40 times a second while nothing moves; hover hit tests run inside Coin's mouse callbacks (battery/cpu, idle + per event)

- When: the whole time a primitive / coil / revolve dialog shows handles, and while placing.
- Evidence: `LinearHandle` 30 ms timer (`primitives_ui.py:309-312`), `AngleHandle` 30 ms timer
  (`revolve_ui.py:230-233`), `Placer` 25 ms timer (`primitives_ui.py:583-586`). A Box has three
  handles: ~100 timer fires a second, plus 40 while placing. Each handle poll does
  `Gui.ActiveDocument`, `pixels.update`, and `follow_box()` (`taskui.py:937-975`: box refresh,
  `box_geometry` with several view projections and `mm_per_px` camera reads, `place_segment`)
  even when the camera, the value and the mouse did not change. `Placer._poll`
  (`primitives_ui.py:633-655`) does nothing but `Gui.ActiveDocument` when no move or click is
  pending. Hover: `LinearHandle._moved` (`primitives_ui.py:453-458`) and `AngleHandle._moved`
  (`revolve_ui.py:357-362`) run `hit()` (2-3 viewport projections, `reach_px`, `tip()` ->
  `mm_per_px`) for every handle on every mouse move, although the hover look is only painted in
  the poll (`_paint`, `primitives_ui.py:376-381, 497`).
- Cost: not measured (guess: 0.1-0.3 ms per idle poll on the desktop -> 10-30 ms of CPU a second
  for an idle Box dialog, x3-4 on the Quest, and 100+ wake-ups a second that keep the CPU out of
  its low-power states).
- Fix (same behaviour): `Placer`: start the timer from `_button` / `_moved` and stop it in
  `_poll` when nothing is pending. Handles: in `_poll`, skip `pixels.update` and `follow_box`
  when not dragging, nothing pending or released, hover unchanged and a cheap view key (camera
  position, orientation, height / heightAngle, viewport size) and the value are the same as at the
  last full poll; `_moved` only records the position when not dragging and `_poll` computes the
  hover from it (once per poll instead of once per event).
- Behaviour risk: low-medium: `follow_box` also refreshes the box text from the field
  (`box.refresh()`); the key must include the field text (or the dialog must poke the handle when
  the value changes, as `set_value` already does).
- Test: primitives / revolve / coil scenarios that zoom or orbit with handles shown (value boxes
  follow), hover colour scenarios, `check_waits.py`.
- **Verification (CONFIRMED as a cost; the handle half of the fix BREAKS behaviour):** timers are
  30 / 30 / 25 ms (`primitives_ui.py:256, 546`, `revolve_ui.py:168`). But `follow_box` is also the
  handle's heartbeat: every poll stamps `_polled_at` and joins `_LIVE_HANDLES`
  (`taskui.py:937-946`); `taskui.live_handles()` drops a handle silent for `LIVE_S` = 0.5 s
  (`taskui.py:847-857`), and `selection_ui.py:781-783` (a press on a handle drags it instead of
  starting a selection box) and `vr_pointer.py:275` (VR presses) rely on it. Skipping `follow_box`
  while idle would make shown handles "dead" after half a second. It also decides where a typed
  number goes (`box_active()` / hovered box -> `owner.used`, `taskui.py:968-971`), which a key of
  view + value + text does not see. Any idle skip must keep the stamp and the `used` check.
  `pixels.update` is already a no-op with FreeCAD's `SoShapeScale` (`handle_look.py:246-252`), so the
  idle cost is mostly `follow_box`; still not measured. The `Placer` half (timer started by
  `_button` / `_moved`, stopped when nothing is pending) is safe.

### S10-08 Shaded areas are tessellated and uploaded twice when they show through the part (ram/gpu/cpu, per operation)

- When: every time a picker with `through=True` is built (Extrude, Revolve, Sweep, Loft:
  `extrude_ui.py:1311`, `revolve_ui.py:709`, `profile_pick.set_through` at `profile_pick.py:457-474`).
- Evidence: `_add_face` (`profile_pick.py:407-426`) tessellates each region and builds its
  `SoCoordinate3` + `SoIndexedFaceSet`; `_add_ghost` (`profile_pick.py:428-455`) tessellates the
  same face again and builds a second copy of both nodes (only the material differs). Both copies
  are drawn every frame. The index list is built with `index += [a, b, c, -1]` per triangle.
- Cost: not measured (guess: small per sketch; large for text profiles, `TextArea.tessellate`
  `profile_pick.py:140-149`, and busy sketches).
- Fix (same pixels): `_add_face` returns its coordinate and face-set nodes; `_add_ghost` adds the
  same two nodes under its own separator after its own material (Coin nodes may have several
  parents). Build the index with one comprehension.
- Behaviour risk: low (the ghost's draw order and material are unchanged).
- Test: the through=True scenarios (profile seen through the part), screenshot comparison of a
  ghosted profile.
- **Verification (CONFIRMED by reading, not measured; fix safe):** `_add_face` / `_add_ghost` are
  called back to back for every region and text (`profile_pick.py:271-272, 281-282`). One detail
  for wave 2: `set_through` adds the ghosts later for regions that exist already
  (`profile_pick.py:457-474`) and the region tuple keeps only the material, so the coordinate and
  face-set nodes must be kept per region for reuse.

### S10-09 The Ctrl+Z guard filters every Qt event of the application in Python, with an import and enum lookups per event (cpu/battery, per event)

- When: every Qt event of the whole application (paint, mouse, timer events of the handle polls)
  while any guarded dialog is open (Press Pull, primitives, Revolve and the other dialogs that
  use `preview.UndoCancels`).
- Evidence: `preview.py:546-551` installs the filter on the `QApplication`; `preview.py:566-572`
  runs `from .compat import QtCore, QtGui, QtWidgets` and builds a tuple of two enum values on
  every event before returning.
- Measured (PySide6, offscreen): an event costs 1.04 us with no filter, 5.79 us with a filter
  written like today's, 2.77 us with the imports and the enum tuple moved out (a module-level
  `frozenset`).
- Saving: ~3 us per event (about 60% of the filter's cost); at a few thousand events a second
  (guess) that is several ms of CPU a second on the desktop, more on the Quest.
- Fix (same behaviour): module-level imports and `KINDS = frozenset((ShortcutOverride, KeyPress))`;
  `_filter` starts with `if event.type() not in KINDS: return False`.
- Behaviour risk: none.
- Test: Ctrl+Z / Ctrl+Y / Ctrl+S in a dialog scenarios (`preview.UndoCancels`), `check_waits.py`.
- **Verification (CONFIRMED; the fix as written is NOT safe):** re-measured with a relative
  `from .compat import ...` exactly like `_filter` (`verify/filt2.py`, FreeCAD's PySide6 6.8.3,
  offscreen, load ~10): no filter 1.84 us, today's filter 9.12 us, lean filter 3.59 us per event.
  But "module-level imports" must not go into `preview.py`: it imports Qt lazily on purpose (eleven
  local `from .compat import`, `preview.py:228-707`, none at the top) because headless modules
  import it (`primitives.py`, `extrude.py`, `pattern.py`, `sweep.py`, ...: `from . import preview`);
  a top-level Qt import would load Qt into headless runs and tests. Build `KINDS` (and keep the Qt
  names) in `UndoCancels.__init__`, which already imports compat (`preview.py:536`).

### S10-10 A Remove step keeps a full deep copy of the body's solid (ram/cpu, per operation and per design open)

- When: every recompute of every Remove step (each design open, each change before it).
- Evidence: `remove.py:54-61` `obj.Shape = base.Shape.copy()`.
- Measured: a deep copy of the 486-face plate takes 15.6 ms and grows the process by 0.94 MB
  (20 copies: +18.8 MB max RSS).
- Saving: ~1 MB of RAM per Remove step of a mid-size body for the life of the document, and the
  copy time on each recompute.
- Fix: `obj.Shape = base.Shape` (FreeCAD's PartDesign features hand the base shape on without a
  geometry copy; the element map comes with it).
- Behaviour risk: medium: names of elements of the Remove step (topological naming) for anything
  that links the step's faces; check that the element names stay the same.
- Test: golden models and scenarios with Remove (Remove after Split Body, roll the marker before
  it, suppress / delete it), a joint on a removed body's face after reopening.
- **Verification (CONFIRMED, saving bigger than reported, but not "per design open"):**
  `verify/rm4.py` (the 486-face plate as a body's BaseFeature, 20 chained Remove steps): today's
  copy: max RSS +31.1 MB, recompute median 80.6 ms; with `obj.Shape = base.Shape`: +0.0 MB, 37.3 ms,
  and the steps share their TShapes (`isPartner` True). Element names (`verify/rm6.py`, a Remove after
  a PartDesign Fillet, one document per mode): in both modes the Remove's ElementMap is the Fillet's
  38 names plus one `;:H<id>,X` postfix, so the names keep the same form. Correction: on opening a
  design nothing is shared either way: the Remove's shape is saved in its own `Remove.Shape.brp`
  (zip listing checked) and comes back as a separate BRep (`isPartner` False after reopen, not
  recomputed). The saving appears once the step recomputes in a session.

### S10-11 Press Pull's step search compares every face of the result with every unmoved face through FreeCAD Vector objects (cpu, per operation)

- When: every Press Pull / Offset Face / Replace Face preview and every limit-search trial
  (`presspull_ui.py:901-907`).
- Evidence: `presspull_core.py:249-270` `step_faces` loops result faces x unmoved faces calling
  `_same_info` (`presspull_core.py:203-221`), whose plane test builds new `App.Vector` objects
  (`(ib[2] - ia[2]).dot(na)`) for each pair.
- Measured (486 x 486 faces, plane test as written vs the same formula on plain floats):
  31.3 ms -> 15.7 ms, same hits.
- Saving: ~15 ms per preview on a 486-face part here (guess: 50 ms on the Quest).
- Fix (same answers): `_surface_info` also returns the axis / position / centre as float tuples;
  `_same_info` computes the same dot products on floats (the same IEEE operations in the same
  order as `Vector.dot`); bucket the unmoved infos by kind so other kinds are not visited.
- Behaviour risk: low (bit-for-bit the same arithmetic; check with the golden models).
- Test: Press Pull golden models (`pp_multi_face_corner`, `pp_slanted_neighbours`), Replace Face
  golden models.
- **Verification (CONFIRMED, fix safe):** re-run 45.1 ms -> 28.4 ms (load ~10), same hits. One
  word too strong: "bit-for-bit" holds for this x86_64 build; on the Quest FreeCAD's C++ `Vector`
  dot product may be compiled with fused multiply-add (an unverified guess about the aarch64 build
  flags) while Python's float operations are not fused, so a result can differ by 1 ulp; that only
  matters for a value within one ulp of the 1e-6 / 1e-5 tolerances.

### S10-12 Picking a face re-reads the picked face's surface, area and centre for every face of the part (cpu, per event)

- When: each face click in Press Pull / Offset Face (`presspull_ui.py:453, 459`).
- Evidence: `presspull_core.match_pick` (`presspull_core.py:435-459`) calls `same_face(face,
  picked)` (`presspull_core.py:338-346`: `a.Surface`, `b.Surface`, two `Area`s, two
  `CenterOfMass`) and `_same_surface(face, picked)` (a new `_surface_info(picked)` per face);
  `owning_fillet` (`presspull_core.py:372-392`) does the same against two shapes per fillet step
  of the body, newest first, for round faces.
- Measured (486-face plate): `match_pick` 61.8 ms -> 42.9 ms with the picked face's type, area,
  centre and surface info read once.
- Saving: ~20 ms per click here; more for `owning_fillet` on filleted parts (not measured).
- Fix (same answers): read the picked face's surface type, `Area`, `CenterOfMass` and
  `_surface_info` once per call and pass them to a `same_face_info` helper.
- Behaviour risk: none.
- Test: Press Pull scenarios (fillet face edit, click on the preview), presspull_core unit tests.
- **Verification (CONFIRMED, fix safe; the real saving is larger):** re-run 106.2 ms -> 73.7 ms.
  The bench picks a face of the plate itself, which `isSame` finds half-way through the first loop;
  a real pick is a face of the preview's shape (`presspull_ui.py:444`), so `isSame` fails, both loops
  walk every face (`presspull_core.py:439-445`) and the picked face is re-read twice per face.

### S10-13 Module-level caches keep big shapes alive after their work is done (ram, per operation)

- When: after describing a mesh-made reference; after any Press Pull dialog.
- Evidence: `recognize_mesh.py:275-285` `_FACES["solid"]` keeps the faceted solid and its face
  list until the next mesh is read; that solid is a deep copy (`rebuild.py:166` / `in_frame`,
  `rebuild.py:637`), up to thousands of faces (`recognize_mesh.py:105-106`: 7,606). 
  `presspull_core.py:273-290` `_UNMOVED["last"]` keeps the last base shape and its unmoved
  faces (with their triangulation) even after the design is closed.
- Cost: the plate measurement (0.94 MB for 486 faces, ~2 KB a face) suggests ~15 MB for a
  7,606-face faceted solid (estimate, not measured).
- Fix: clear `_FACES` in a `finally` at the end of `describe_mesh` (`recognize_mesh.py:40-99`) and
  `_UNMOVED` in `PressPullPanel.cleanup` (`presspull_ui.py:1242-1257`) and on document close.
  Within one call the caches work as now.
- Behaviour risk: none (the caches are only valid for the call / drag they serve).
- Test: recognize_mesh tests, Press Pull scenarios.
- **Verification (CONFIRMED, size not measured; fix safe):** `_faces` keeps the solid it was given
  (`recognize_mesh.py:278-285`), first filled by `strips(faceted)` in `rebuild_exact`
  (`recognize_mesh.py:331-334`); nothing outside the module reads `_FACES`. `_UNMOVED` is also filled
  by every Replace Face recompute (`replace_face.py:265` -> `pp.step_faces`), not only by Press Pull,
  so the clear on document close is the one that covers it.

### S10-14 Snap points while placing: vertices read twice per edge, and every snap point measured on every mouse move (cpu, per operation + per event)

- When: `snap_points` once when placing starts (`primitives_ui.py:1214-1233`); `nearest_snap` on
  every placing mouse move (`primitives_ui.py:594-614`).
- Evidence: `primitives.py:405-411` builds `edge.Vertexes` twice for every open edge;
  `primitives_core.py:62-83` runs `math.hypot` against up to 4,000 snap points twice per move.
- Measured: corners of 1,164 edges: 152 ms -> 110 ms with `Vertexes` read once;
  `nearest_snap` with 4,000 snaps: 1.54 ms -> 0.81 ms per move with an `abs(dx) > reach` /
  `abs(dy) > reach` pre-test (same answers on 700 test queries).
- Saving: ~40 ms per placing start and ~0.7 ms per move here.
- Fix (same answers): `verts = edge.Vertexes` once; skip a snap whose `|dx|` or `|dy|` exceeds the
  reach before `hypot` (in both passes).
- Behaviour risk: none (a point outside the square cannot be within the circle).
- Test: `test_primitives_core.py`, primitives placing scenarios (gear-train origin snap case).
- **Verification (CONFIRMED, fix safe):** re-run: `Vertexes` twice 227.6 ms -> once 139.3 ms;
  `nearest_snap` 1.67 ms -> 0.80 ms, same answers on 700 queries. Same answers by construction:
  `hypot(dx, dy) >= |dx|` for a faithfully rounded hypot, and NaN fails both tests alike. Placing
  moves are coalesced by the 25 ms poll (`primitives_ui.py:633-646`): at most 40 calls a second.

### S10-15 The protractor re-measures the ring and reads settings on every mouse move of an angle drag (cpu, per event)

- When: every mouse move while an angle handle is dragged (Revolve, Move's rotate, taper / draft
  discs, Plane at Angle ...).
- Evidence: `revolve_ui.py:375-377` -> `protractor.snap_angle` (`protractor.py:56-71`):
  `ring_pixels` projects 9 points (`protractor.py:37-53`), `increments.is_on()` does
  `App.ParamGet(...).GetBool` (`increments.py:15-25`), `ctrl_held()` imports and asks Qt
  (`protractor.py:26-34`).
- Cost: not measured (guess: 30-60 us per move on the desktop).
- Fix (same answers): cache `ring_pixels` per view key (camera + viewport size) for the drag;
  read the Incremental Move setting once at the press (it cannot change mid-drag from the GUI).
- Behaviour risk: low (a setting changed by a script during a drag would be read at the next press).
- Test: protractor snap scenarios, Revolve angle drag scenarios.
- **Verification (CONFIRMED in the code; saving small and not measured):** five callers
  (`extrude_ui.py:330`, `move_ui.py:437`, `revolve_ui.py:375`, `sketch_move_tool.py:914`,
  `handles3d.py:417`). "Cannot change mid-drag from the GUI" is not quite so: Incremental Move is a
  FreeCAD command (`grid_ui.py:675-677, 702-707`) a user can bind to a key, pressed during a drag it
  would then wait for the next press (tiny change). The ring cache key must also hold centre, axis,
  zero and radius.

### S10-16 The placing outline works out the plane's frame again on every mouse move (cpu, per event)

- When: every placing redraw of Box / Cylinder / Sphere / Torus (and Coil) while the mouse moves.
- Evidence: `Placer.redraw` (`primitives_ui.py:657-660`) -> `_outline` -> `_mark()`
  (`primitives_ui.py:1523-1529`) -> `primitives.global_frame` (`primitives.py:220-222`:
  `check_ref` with `obj.Document.getObject`, for a face `obj.Shape.getElement` and `Surface`, a new
  `Part.AttachEngine` and `calculateAttachedPlacement`, `primitives.py:106-128, 194-210`).
- Cost: not measured (guess: 0.2-1 ms per move).
- Fix (same result): while placing, use `self.placer.frame`, made by the same call at
  `primitives_ui.py:1219` (nothing recomputes the plane while placing).
- Behaviour risk: low.
- Test: primitives placing scenarios (the + mark size).
- **Verification (CONFIRMED, fix safe, not measured):** `_mark` uses only `frame.Base`
  (`primitives_ui.py:1523-1529`); the Front turn has a zero Base (`FRONT_TURN`, `primitives.py:180`),
  so `self.placer.frame.Base` is the same point. Called on each redraw by the circle and sphere
  outlines and by the box before its first corner (`primitives_ui.py:1533-1536, 2090, 2276`).

### S10-17 Report a Problem rebuilds and re-redacts the whole report, and re-reads the crash log, on every keystroke (cpu, per event)

- When: every key typed in the What happened / expected boxes of Help > Report a Problem.
- Evidence: `report_ui.py:321-323` `textChanged` -> `update` (`report_ui.py:330-339`) -> `build`
  (`report_ui.py:202-226`) reads the crash log from disk (`crashlog.tail` ->
  `crashlog_core.py:284-297`, up to 400 KB) and `report_core.make` (`report_core.py:138-198`)
  redacts the diagnostics, 200 log lines and the crash text again (about 15 regular expressions,
  `report_core.py:84-126`), then the whole preview is set again.
- Cost: not measured (guess: tens of ms per key on the Quest for a long log).
- Fix (same text): redact the machine parts (version, system, diagnostics, recent lines, crash
  text) once when the dialog opens (and once for each state of the crash box); per key only the
  typed fields are redacted and the parts joined.
- Behaviour risk: none (those parts do not change while the dialog is open).
- Test: `test_report_core.py`, Report a Problem scenario.
- **Verification (CONFIRMED, fix safe, not measured):** `make` redacts each part on its own
  (`own()` / `machine()`, `report_core.py:152-169`), so the machine parts redacted once give the same
  text; keep `make`'s signature (unit tests call it) and add a helper.

### S10-18 Rebuild compare: repeated face lists and surface objects in its inner loops (cpu, per operation)

- When: every Compare with Reference / `compare_to_reference` call (AI rebuilds compare after every
  few steps).
- Evidence: `rebuild.py:1141-1151` `_touch` rebuilds `b.Faces` for every face of `a` (inside
  `_merge`, `rebuild.py:1108-1138`, called for pairs of pieces); `rebuild.py:1799-1816` `_on_full`
  creates `row.face.Surface` for every sample point tested (called from `_covered` /
  `_near_face`, thousands of times per compare); `rebuild_ui.py:72-75` builds the ghost's index
  list one triangle at a time.
- Cost: not measured.
- Fix (same answers): cache each piece's faces (and their `hashCode()` set, checked with
  `isSame`) in `_merge`; keep the surface in `_FaceRow` (a `surface` slot set in `__init__`,
  which already reads it at `rebuild.py:1717`); build the index with one comprehension.
- Behaviour risk: none.
- Test: rebuild headless tests (`--only recognize`), the journey rebuild.
- **Verification (CONFIRMED by reading, not measured; fix safe):** `_touch`'s inner loop evaluates
  `b.Faces` once per face of `a` (`rebuild.py:1141-1151`); `_on_full` reads `row.face.Surface` per
  call (`rebuild.py:1799-1803`); `rebuild_ui.py:72-75` as described.

## Checked and not reported (no saving worth a change, or runs rarely)

- `rebuild.py:2647-2745`: an application-wide document observer (`slotChangedObject`) is installed
  when `rebuild` is imported, which happens at startup through `rebuild_ui` (`commands.py:690-695`).
  Measured: a property set costs 0.55 us without and 0.80 us with an observer that returns at once;
  opening a 40-box design made 1,253 calls (~0.3 ms). Too small to fix on its own; noted because
  25 `slotChangedObject` observers exist in Fission 180 (`grep -rn slotChangedObject`).
- `rebuild_ui.py:1061-1108`: Compare / Finish / Stop `IsActive` scan `doc.Objects`; they are asked
  when the UTILITIES > AI menu opens (`ribbon_ui.py:120-125`); frequency elsewhere not confirmed.
- `preview.py:88-97`: `doc.Objects` list per preview recompute: negligible against the recompute.
- `prefs_core.py:60-70, 436, 453, 713`: import-time work (slicer list, update channel); imported
  by `component_look.py:16`; small.
- `registry.py`, `recent.py`, `program_version.py`, `properties_core.py`, `report_core.py`
  (regexes compiled at import), `rebuild_core.py`, `recognize_core.py`, `primitives_core.py` (apart
  from S10-14): pure Python on small inputs.
- `recognize.py`: already uses hash-indexed topology and grids (`recognize.py:319-346, 537-556,
  2920-2935`) and a time budget (`recognize.py:100`); runs once per AI describe.
- `rebuild_links.py`: runs once per Finish Rebuild.
- `presspull.py`, `replace_face_ui.py`, `remove_ui.py`, `properties_ui.py` (apart from S10-02),
  `protractor.py` (apart from S10-15): nothing frequent beyond what is listed.

## Files read (31)

1. src/Mod/Fission180/fission180/prefs_core.py
2. src/Mod/Fission180/fission180/presspull.py
3. src/Mod/Fission180/fission180/presspull_core.py
4. src/Mod/Fission180/fission180/presspull_ui.py
5. src/Mod/Fission180/fission180/preview.py
6. src/Mod/Fission180/fission180/primitives.py
7. src/Mod/Fission180/fission180/primitives_core.py
8. src/Mod/Fission180/fission180/primitives_ui.py
9. src/Mod/Fission180/fission180/profile_pick.py
10. src/Mod/Fission180/fission180/program_version.py
11. src/Mod/Fission180/fission180/properties_core.py
12. src/Mod/Fission180/fission180/properties_readout_ui.py
13. src/Mod/Fission180/fission180/properties_ui.py
14. src/Mod/Fission180/fission180/protractor.py
15. src/Mod/Fission180/fission180/rebuild.py
16. src/Mod/Fission180/fission180/rebuild_core.py
17. src/Mod/Fission180/fission180/rebuild_links.py
18. src/Mod/Fission180/fission180/rebuild_ui.py
19. src/Mod/Fission180/fission180/recent.py
20. src/Mod/Fission180/fission180/recognize.py (structure and every loop over faces / edges; the
    feature readers skimmed, see "Checked")
21. src/Mod/Fission180/fission180/recognize_core.py (structure; pure Python helpers)
22. src/Mod/Fission180/fission180/recognize_mesh.py
23. src/Mod/Fission180/fission180/registry.py
24. src/Mod/Fission180/fission180/remove.py
25. src/Mod/Fission180/fission180/remove_ui.py
26. src/Mod/Fission180/fission180/replace_face.py
27. src/Mod/Fission180/fission180/replace_face_ui.py
28. src/Mod/Fission180/fission180/report_core.py
29. src/Mod/Fission180/fission180/report_ui.py
30. src/Mod/Fission180/fission180/revolve.py
31. src/Mod/Fission180/fission180/revolve_ui.py

Read for context (outside the chunk): `value_limits.py:418-452`, `handle_look.py:89-104, 207-270`,
`taskui.py:463-495, 937-975, 1836-1860`, `drag_guard.py:45-65`, `extrude.py:215-260, 379-392`,
`extrude_ui.py:1295-1330`, `extrude_bodies.py:232-268`, `bodies.py:297-366`,
`bodies_row_ui.py:35-63`, `hole_common.py:178-193`, `mass_exact.py:25-230`, `material.py:601-606`,
`curves.py:61-70`, `increments.py:15-51`, `angle_snap_core.py:26-36`, `crashlog_core.py:284-297`,
`commands.py:680-700`, `ribbon_ui.py:110-125, 660-680`, `ribbon_config.py:970-1000`,
`vr_menus.py:420-440, 1200-1220, 1800-1825`, `ai/catalog/__init__.py`, `ai/progress.py`,
`src/App/DocumentObserverPython.cpp:55-104, 350-369`.

## Verification (2026-12-14)

Adversarial check of every finding above (each one has its own **Verification** line). Nothing in
the source was changed; scripts are in `.fission180-cache/quest-native/sweep/s10/verify/`
(`tc.py`, `me.py`, `rm4.py`, `rm5.py`, `rm6.py`, `rh.py`, `filt2.py`). Same sandbox as above, but
busier: load average 6.7 to 9.9 during the re-runs, so times are higher than the report's; the ratios
are what count.

In plain words for Luca: the report holds up. Its two biggest items (the boolean on every drag step,
S10-01, and the slow Tangent Chain, S10-04) are real and their fixes give the same results. Five
fixes need a change before wave 2 makes them, or they could change behaviour: S10-02 and S10-05 (a
cache keyed by `hashCode()` must keep the shape it measured), S10-06 (no rounded-point memo), S10-07
(the handles must keep saying "I am alive" every poll) and S10-09 (no Qt import at the top of
`preview.py`). One claim was mostly wrong: a Revolve preview does
not run its "cut or join?" boolean twice (S10-05); it only builds the revolved solid twice.

| Finding | Verdict | What changed against the report |
|-|-|-|
| S10-01 | confirmed | Also Coil and Gear; Gear deep-copies the tip per drag step for nothing |
| S10-02 | confirmed, fix needs changes | Body path is a body selection, not any 3D click; shared pieces bit-identical (~0.57 s saved here); key/hash/time-limit caveats |
| S10-03 | confirmed | Re-measured 1.33 ms per move; clicks gain more (`_region_near`) |
| S10-04 | confirmed | Identical from all 158 start faces; ~1.2 s only for long tangent runs, ~17 ms for a single face |
| S10-05 | primitives confirmed, Revolve half refuted | Revolve repeats only `tool_shape`, not the copy + `common`; memo must hold the shape |
| S10-06 | confirmed (wider) | Extrude, Sweep, Loft copy on every call; rounded-point memo unsafe |
| S10-07 | cost confirmed, handle fix unsafe | `follow_box` is the handle heartbeat (`taskui.live_handles`) |
| S10-08 | confirmed (not measured) | Keep nodes per region for `set_through` |
| S10-09 | confirmed, fix needs change | 9.12 -> 3.59 us per event; `preview.py` must stay Qt-free at import |
| S10-10 | confirmed (bigger) | +31.1 MB -> +0 MB for 20 steps, 80.6 -> 37.3 ms; element names same form; not at design open |
| S10-11 | confirmed | "Bit-for-bit" not guaranteed on aarch64 (FMA guess), harmless |
| S10-12 | confirmed | Real picks save more than the bench |
| S10-13 | confirmed | Replace Face also fills `_UNMOVED` |
| S10-14 | confirmed | Re-run 227.6 -> 139.3 ms, 1.67 -> 0.80 ms |
| S10-15 | confirmed (small) | Incremental Move can be toggled by a bound key mid-drag |
| S10-16 | confirmed | `FRONT_TURN` has a zero Base, so `placer.frame.Base` is exact |
| S10-17 | confirmed | `make` redacts per part, so caching the machine parts is exact |
| S10-18 | confirmed (not measured) | none |

Coverage: chunk 10 of `.fission180-cache/quest-native/sweep/chunks.json` lists 31 files; the
report's "Files read" list is the same 31 (set difference empty both ways, checked with a script).

Not in the report (found while checking): each `LinearHandle` / `AngleHandle` installs its own
Python event filter on the 3D view's widget through `taskui.poll_on_move` (`taskui.py:418-442`,
`primitives_ui.py:313`, `revolve_ui.py:234`): a Box dialog runs three Python filters on every
event of the view widget (paint, mouse) while it is open. `taskui.py` is outside chunk 10; cost not
measured.
