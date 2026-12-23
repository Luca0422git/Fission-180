# Track F checked: the Render workspace (2026-12-23)

Branch `track/f-check` = `track/f-render` + the repairs below. For Luca. Checked on Linux with the real renderer, which was
built here from its sources (7 minutes). **Nobody has run it on Windows yet**, except the renderer itself on GitHub.

**In one sentence:** the pictures are right (colors, places, light, shadows); what was wrong was around them, and one of
the faults would have left your installed program without any renderer.

## Was wrong, is right now (worst first)

| What | Proof |
|---|---|
| **The Windows installer left the renderer out.** It names each folder it installs, and this one was not named. The build's own check looks at the portable build only, so it would have been green while the installed program had two grey commands | The new lines were compiled with the installer's own tool, with and without a renderer. The build's installer test now looks for the files and starts the installed renderer; a unit test compares the two folder lists |
| **No picture for a Windows user with an umlaut in the name** (`C:\Users\Müller`): the renderer reads such a path wrongly | Read in its source (not run on Windows). It now gets bare file names, as in the test GitHub's Windows machine passed |
| **A Section Analysis was not in the picture**, although the dialog said "what the 3D view shows" | Now cut the same way, cut faces filled: solids, wood, glass, mesh bodies. Half a box, cut twice: 599.9 mm2, by hand 600 |
| **A design closed while its picture was made**: the renderer worked on unseen to its end, no picture, no word, its files left | The picture is finished and shown (window scenario) |
| **Render in a second design showed the first design's picture** without saying so, and Esc threw that one away | Each design has its own dialog; both pictures get finished (window scenario) |
| A picture that could not be saved at the end was lost after minutes of work | The place is tried before the work. If it fails at the end, the picture goes into your own folder and a message says where (tried on a full disk) |
| Too little disk for the temporary files: "Error -5 while decompressing data" after the whole render | Said before the work, with the megabytes |
| A thread that is not modeled is smooth in the picture, without a word | The Render dialog names the body and says what to tick |
| A finished renderer was lost when a later test of the build failed; a package server that is down for a moment ended its build | Kept at once; asked again up to three times |

Small: an old warning stayed after a good number was typed; temporary folders left by a crash are removed after two days; two
pictures cannot be written to the same file at once.

## Tried, and held

- **22 designs next to the 3D view**, looked at: six colors and a two-colored block, round parts, glass and clear plastic, eight
  metals, raised text, threads and a spring, decals, mesh bodies, a lattice (as a mesh), sheet metal, moved, turned and mirrored
  components, 3 mm and 3 m, hidden and see-through bodies, a section, a visible sketch, 500 bodies, a part 500 m away, a form,
  wood, carbon, leather and an LED, walls of 0.2 mm. Same colors, same side, nothing missing, no black faces, no facets.
  Their outlines against the 3D view's own, from above and from below: 0.987 to 0.998 the same (the 500 small cubes 0.968: edge pixels).
- **Physics:** a white ball 0.7993 (by hand 0.8); one stop of exposure 1.994 times the light; a 20 mm post's shadow in the
  sun as long as worked out by hand (within 0.5 mm of 19.0) and turning with Rotation; a ball's image in a mirror less than 0.1 pixel from its place.
- **Trouble:** Stop, Esc, the program closed or killed while rendering (no renderer left running), a renderer that crashes, is no
  program or says nothing, folders with spaces, umlauts and quotes, undo, save and reopen, inches, two designs.
- A picture of 8000 x 5000: reading and saving it takes 1.3 GB of memory (tried with a made-up picture, not rendered).
- All 82 picture checks and 108 window checks pass; 8366 unit tests pass (those that need FreeCAD were not run here).

## Look at it in five minutes

The steps in `f.md`, then: **INSPECT > Section Analysis** in Design, OK, back to **Render**: the picture is cut open.

## Still wrong, or not known

- **Windows:** the installer, the umlaut repair and the build's new steps have not run there. The next full build shows it.
- If Fission 180 crashes on Windows while rendering, the renderer may work on until its picture is done (on Linux it ends at once).
- Ctrl+Z while a picture is made closes the dialog and gives the picture up, without asking.
- See-through bodies (Opacity Control) are grainy in Draft quality.
- Hiding a body while Scene Settings is open does not change the small picture there; Render itself is right.
- Only PNG: `part.jpg` becomes `part.jpg.png` (the finished picture's window shows the name).

## Decided without asking

- The cut faces have the body's color (or the analysis' own), without hatch lines: a photo has none.
- A closed design's picture is finished, not thrown away.
