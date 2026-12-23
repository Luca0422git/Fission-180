# Display Settings parity (branch parity/display, 2026-12-22)

## Next

- Second list (parent, 2026-12-22): 1. safe on unknown graphics cards: done. 2. AI tool `display_settings`
  and `render`'s `look`: done. 3. big designs: done, own report
  `big-designs.md`.
- Needs a real graphics card: the five lines below.

## For Luca: five things to look at on your PC

1. Display Settings > Effects: switch on all six, one after the other. Each should show at once; none may turn the
   view black or stay ticked without doing anything.
2. If a small message says an effect was switched off: send me its words (Help > Report a problem).
3. Turn a big design with all of them on: it should turn as smoothly as with them off.
4. Environment: go through all twelve. Does a part look good in each, or is one too dark or too bright?
5. Close Fission 180 with effects on and start it again: they should be on again, and the start as quick as before.

## Built

Where: navigation bar (bottom of the 3D view) > Display Settings.

| What | How to try it | Closes |
|---|---|---|
| **Object Shadow** | Effects > Object Shadow: bodies cast shadows on each other. Follows moves, hidden bodies, section cuts; glass and dimmed components cast none | G-92 |
| **Anti-Aliasing** | Effects > Anti-Aliasing: smooth edges at once in the open view (before: only views opened later). The same setting as Preferences > Graphics | G-92 |
| **Lit environments** | Environment: Photo Booth, River Rubicon (new), Dark Sky, Infinity Pool, Grey Room, Tranquility Blue, and Cool Light, Rim Highlights, Soft Light, Sharp Highlights (new), Warm Light now light the model, not only the background. Theme is unchanged | G-71 |
| **Ground Reflection** | Effects > Ground Reflection: the bodies mirrored in the ground plane (which comes on with it) | G-71 |
| **Ambient Occlusion** | Effects > Ambient Occlusion: corners and narrow gaps darker | G-71 |

All off at first, remembered, the same in every view. Capture Image, animation videos and the AI's
pictures show them; "Export everything" and FreeCAD's preview picture in the file stay in the plain look.

How it is made: `lighting_core.py` (the lamps, by numbers; no picture or file of Fusion's), `view_effects.py`
(what is attached to a view), `view_effects_gl.py` (the OpenGL steps, no C++). It sits in the view's
outer scene, not in the design's: off means nothing is attached, and VR, exports and picking never
meet it.

**On a graphics card nobody here has**: the driver is asked what it can do; each effect first draws a tiny
trial picture off screen that is compared with what it must be; in the first real frames OpenGL is asked for
mistakes. An effect that fails, or takes 0.3 s a picture three times running, is unticked with one sentence, the
rest of the picture stays normal, and it stays off at the next start; choosing it again tries again. Before an
effect is drawn on a card it has not worked on yet, a mark goes into the settings: a crash leaves it there, and
the next start has that effect off. Proof: scenario `display_effects_safe` (48 checks: a broken shader, a shader
that draws black, a missing function, a mistake in the middle of a frame, a second a picture on a driven clock,
a crash's mark, and three more Fissions on Mesa as an OpenGL 2.0 driver, as one that cannot draw off screen, and after a
crash), unit `test_effects_core`. Older than OpenGL 2.0 with shaders 1.20 FreeCAD itself does not start.

A card with fewer samples than chosen (8x) takes the most it has.

Checks: scenario `display_effects` (57 checks, real clicks; the shadow must leave 0.55 of the colour, worked
out by hand), scenario `display_effects_cut` (section, component moved, dimmed), unit `test_lighting_core`.

**For the AI**: `display_settings` (visual style, environment, effects; `{}` answers what is set and what this
card cannot draw) and `render`'s `look` (the same for one picture; nothing is stored, the person's view stays as
it is). Checks: scenario `ai_display_settings` (15), the recorded example in `ai_docs_gui`. After merging run
`tools/fission180/make_ai_docs.py`: the tool needs its generated reference page (4 unit checks are red until then;
tried here and green with the pages, which are not committed).

## Speed

One frame in ms, software drawing on 4 cores (standing for a very weak card), view about 1330 x 800.
"Turning" is what a person feels; an effect dearer than 12 ms is left out while the view turns and comes back
0.2 s after it rests. Times move by about 10 ms from run to run.

| | 10 parts still / turning | 100 parts | 500 parts |
|---|---|---|---|
| everything off | 13 / 16 | 26 / 30 | 58 / 66 |
| Soft Light | 14 / 17 | 32 / 41 | 68 / 73 |
| Anti-Aliasing | 24 / 24 | 45 / 31 | 103 / 70 |
| Ground Shadow | 15 / 20 | 29 / 35 | 91 / 104 |
| Ambient Occlusion | 31 / 13 | 42 / 25 | 101 / 75 |
| Object Shadow | 28 / 16 | 39 / 29 | 86 / 78 |
| Ground Reflection | 16 / 16 | 38 / 31 | 133 / 82 |
| all together | 59 / 21 | 91 / 39 | 208 / 107 |
| off again | 14 / 18 | 23 / 26 | 60 / 65 |

## Fixed

- **Ground Shadow and the hidden-edge styles were slow on big designs**: every triangle was copied in Python
  after each change. 500 parts: Ground Shadow 1.9 s -> 0.4 s, Shaded with Hidden Edges 0.12 s. They are drawn
  from the body's own points now and follow a live move.
- **Shaded / Wireframe with Hidden Edges drew dashes over edges you can see.** Only hidden edges are dashed now.
- **Ground Shadow and hidden edges ignored Section Analysis**: the cut-away part still showed.
- **The Ground Plane flickered with the layout grid** at offset 0 (same height).
- **Section Analysis left a loose solid inside a component whole** (an imported part); it is cut now
  (`section.clipped_objects`; check in `display_effects_cut`).

## Closed already

- **G-36 Cycle Component Color**: browser, right-click a component, while Display Component Colors or
  Component Color Swatch is on (`component_colors_ui.cycle`; scenarios `book_library2_color_swatch`,
  `component_color_copies`). The list was older than the code.
- G-92's colour swatches: there as INSPECT > Component Color Swatch, not in the timeline's settings (left
  on the list).

## Visual styles compared

Fusion's reference has one line per style (faces or not; hidden edges shown, or only visible ones).
All six say and draw the same here: Shaded (no edges), with Hidden Edges, with Visible Edges Only
(default), Wireframe (every edge), with Hidden Edges, with Visible Edges Only. That Fusion draws hidden
edges dashed is from forum pictures, not from the reference.

## Not done, not confirmed

- Autodesk's help site cannot be opened from here: names and meanings are from search excerpts of its pages
  (links in `parity/ui-shell.md`). How strong Fusion's shadows are and how each environment looks was not
  compared with Fusion: the numbers are my own.
- **Needs C++ (a full build):** light from a picture all round the model, chrome that mirrors its surroundings,
  highlights worked out per pixel on big flat faces.
- Fusion switches effects on with its Quality preset; here all start off, so nothing gets slower by itself.
- In Fusion Ground Shadow needs the Ground Plane; here it works without, as before (a check relies on it).
- Closed on 2026-12-23: a section's cut faces are drawn in the reflection and count for the shadows (scenario
  `display_effects_cut`).
- Left, and why: arrows and handles stay jagged in a view opened without Anti-Aliasing, because the graphics card
  fixes that when a view is opened (the next one has it). The effects do not show in VR, which draws its own picture,
  nor on phones.
- Not run: `xr_check.sh` (needs the VR module built); the VR scenarios with the pretend headset were.

## Tests run

On the finished code, after `origin/develop` (nothing new in it):

- Scenarios, all PASS: display_effects (57), display_effects_cut (8), navbar_display (72), navbar_viewports (58),
  seam_lines (39), inspect_section (85), inspect_analysis_components (29), inspect_analysis_zebra (75),
  misc_preferences (85), prefs_sweep (6), misc_capture (25), look_unchanged (13), neon_scene (71), neon_bodies (68),
  neon_switch (27), book_components_active (95), component_color_copies (20), vr_app (439), vr_menus (309). After
  them came three small changes (fewer samples on a card without 8x, refused on the Quest, two lists);
  display_effects ran again after those, the others did not.
- Earlier on this branch, all PASS: vr_controls, vr_panels, neon_extrude, neon_glow_speed, neon_settings,
  neon_start_dark, neon_views, neon_outlines, navbar_grid, viewcube_menu, hunt_section_components, hunt_inspect_components,
  hunt_navigation_2, mesh_erase_section, book_modifyc_section, book_library2_color_swatch, video_close_hunt,
  viewer_settings_restart, seam_point_picks, appearance_texture_blend, browser_opacity_hover, replay_17_football.
- Unit: `Ran 7049 tests in 2036.267s`, `FAILED (failures=5, skipped=24)`. Two are fixed since (a list of OpenGL places, a
  gap-list row; their files ran again: 237 passed, 1 failed). **Three stay red until the parent regenerates the
  files this branch must not commit**: `python3 tools/fission180/make_ai_docs.py` and
  `python3 tools/fission180/parity.py` (test_ai_docs_contract x2, test_parity's checklist).
- Not run: golden and headless suites (only drawing changed, and which solids a section cuts), xr_check.

`seam_lines` was changed: its check read the kind of line node the hidden edges used to be drawn with; it now
counts the lines that draw something, against the same numbers.

## Change list

- An effect your graphics card cannot draw switches itself off and says why, instead of spoiling the picture.
- The AI can change visual style, environment and effects, and use them for a single picture.
- Display Settings > Environment lights the model, not only the background. New: River Rubicon, Cool Light,
  Rim Highlights, Soft Light, Sharp Highlights.
- Display Settings > Effects: new Object Shadow, Ambient Occlusion, Ground Reflection and Anti-Aliasing.
- Anti-aliasing works at once in the open view, also from Preferences.
- On a slow graphics card these effects pause while you turn the view and come back when it rests.
- Pictures from Capture Image and animation videos show the light and the effects.
- Ground Shadow and the styles with hidden edges are much quicker on designs with many parts.
- Styles with hidden edges no longer draw dashes over edges you can see.
- Ground Shadow and hidden edges follow a Section Analysis.
- A Section Analysis also cuts imported parts inside a component.
- The ground plane no longer flickers with the grid.
