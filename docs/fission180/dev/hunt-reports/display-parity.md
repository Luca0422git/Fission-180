# Display Settings parity (branch parity/display, 2026-12-22)

## Next

- Everything on the list is done. If someone goes on: Enter Full Screen in Display Settings (rest of
  G-92), then an AI tool for visual style / environment / effects (the AI has none for any of them).
- Needs a real graphics card: look at the effects on Luca's Windows PC. All pictures and times here are
  from software drawing (Mesa llvmpipe, no graphics card).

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
meet it. A driver that cannot do it: the effects switch off with one line saying why; a driver that
crashes in the first frame is not tried again until the person switches an effect on by hand.

Checks: scenario `display_effects` (54 checks, real clicks; the shadow must leave 0.55 of the colour, worked
out by hand), scenario `display_effects_cut` (section, component moved, dimmed), unit `test_lighting_core`.

## Speed

One frame in ms, software drawing on 4 cores (standing for a very weak card), view about 1330 x 800.
"Turning" is what a person feels; an effect dearer than 12 ms is left out while the view turns and comes back
0.2 s after it rests. Times move by about 10 ms from run to run.

| | 10 parts still / turning | 100 parts | 500 parts |
|---|---|---|---|
| everything off | 13 / 16 | 26 / 30 | 58 / 66 |
| Soft Light | 14 / 17 | 32 / 41 | 68 / 73 |
| Anti-Aliasing | 27 / 35 (1) | 45 / 31 | 103 / 70 |
| Ground Shadow | 15 / 20 | 29 / 35 | 91 / 104 |
| Ambient Occlusion | 31 / 13 | 42 / 25 | 101 / 75 |
| Object Shadow | 28 / 16 | 39 / 29 | 86 / 78 |
| Ground Reflection | 16 / 16 | 38 / 31 | 133 / 82 |
| all together | 49 / 28 (1) | 91 / 39 | 208 / 107 |
| off again | 14 / 18 | 23 / 26 | 60 / 65 |

(1) measured before Anti-Aliasing was left out while turning as well.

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
- G-92's colour swatches in the timeline's settings: same place.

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
- Arrows and handles stay jagged under the switch in a view opened without Anti-Aliasing. A section's cut
  face is missing in the reflection. The effects do not show in VR (its View menu lists them; they change
  the desktop view) nor on phones.
- Not run: `xr_check.sh` (needs the VR module built); the VR scenarios with the pretend headset were.
