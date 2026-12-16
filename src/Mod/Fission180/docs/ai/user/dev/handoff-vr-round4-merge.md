<!-- A copy of docs/fission180/dev/handoff-vr-round4-merge.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Handoff: merge experimental-vr into vr-3.2-ready (for the "VR model viewing with Quest 3" session)

From the session "Fission VR on Quest native" (branch experimental-vr), 2026-12-15. Luca asked for two
releases now: "The PC vr release that includes a keyboard and all the fixes you made to vr, but for
pc. Then all the lessons for just the develop release." Your vr-3.2-ready work (39 commits on top of
experimental-vr 0206763c53) goes into the VR one. This session cannot message you (trusted-device
rule), so Luca points you here.

## What to do

1. Merge `origin/experimental-vr` (it will not move until you are done: this session pushes nothing
   more there) into `vr-3.2-ready`, reconcile, test, push `vr-3.2-ready`.
2. Leave `src/Mod/Fission180/VERSION`, `fission180/__init__.py`'s `_FALLBACK_VERSION` and the
   CHANGELOG version heading to the other session: it publishes this as `0.1.0-beta.4.3.2.vr.4`
   (a full VR build: Fission180XR's C++ changed since vr.3.1, so a quick update would be refused)
   and folds your vr.3.2 notes into that section. Keep your changelog text.
3. Run: the unit suite, `tools/fission180/check_waits.py`, `tools/fission180/xr_check.sh` (VR,
   Quest mode with the pretend headset, flat mode, gl4es pictures) and your VR scenarios.
4. Tell Luca (he relays it): the new `vr-3.2-ready` head, what you reconciled and how, the test
   results, and anything he must decide. The other session then reviews it, fast-forwards
   experimental-vr to it and runs the release.

## What experimental-vr gained since you branched (overlaps with your round 4)

Keep ONE implementation per feature; say which you kept and why.

- **Controller input** (merge 18566c7400, verified): **B tap = Esc, B held = Shift** (Luca's explicit
  decision on 2026-12-14: "Tap = Esc, hold = Shift"; it overrides "left trigger held is Shift" if the
  two conflict, unless you find a reason to keep both: say so), laser double-click, keyboard Esc,
  the Quest number pad's "= abc" key, no 0.3 s click hold. Journey step qj4_edit (a laser
  double-click on a sketch dimension edits it) landed in 8d76bc36a5 (`sketch_mode.labels_unlit`,
  Quest mode only).
- **VR text keyboard**: `vr_keyboard.py` / `vr_keyboard_core.py` (98f14ce9f5 and later), a keyboard on
  the left controller for text fields the pad does not serve. Your round 4 has `vr_keys.py` and the
  pad's ABC page: decide with care which stays (or how they split the work) so a person never sees
  two keyboards.
- **VR messages** (merge 612d9b8463, fin-messages): a VR message line and a ≡ Messages page. Your
  `vr_feedback` says what the desktop says next to the mouse: reconcile into one.
- **Quest shell** (merge 6c5cd22adf): start card, Recent page, extras hidden on the Quest, no update
  check, message-box fallback. Your Home-in-VR screen overlaps: reconcile.
- **Lifecycle** (merge 95eec3a21e): save on pause, OpenXR EXITING quits and keeps copies, ≡ Quit
  Fission 180 (Quest). Your "VR stops when Fission 180 closes" fix is in the same area.
- **VR efficiency** (merge 7d65b0094a): VR keeps FreeCAD's wrappers, Quest gc.freeze after start,
  panels rest while the X panel is closed.
- **Phones and tablets, the Quest-native app** (flat_mode*, touch_input, quest_android*,
  `handle_look.set_flat_on_top`, the marking menus as children of the main window in flat mode,
  tools/fission180/android/), round-3 efficiency fixes, phone-pass UI fixes
  (`sketch_panel_buttons`, `versions_ui` browser width after the Data Panel, sketch-close warnings
  in `sketch_mode`, `dialog_fit` file columns, `preferences_ui` settings written at once), gl4es and
  Qt-plugin patches. Your `versions_ui.py` change ("Saving a version" while closing) touches the
  same file as the Data Panel width fix.

MEMORY.md (top) and docs/fission180/quest-native/quest-mode.md describe these in more detail.
