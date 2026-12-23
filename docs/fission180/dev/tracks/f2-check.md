# Track F's second version checked: In-canvas Render, lamps, surroundings, focus, turntable (2026-12-23)

For Luca. The repairs are on `track/f-check` (= `track/f2-render` up to 0128b087 and the repairs below). Checked on Linux, 4 cores,
with the real renderer. **Not run on Windows.**

**In one sentence:** In-canvas Render held everything I did to it and stops by itself; the faults were in odd files, in bolts, and
in one moment after a change.

## Was wrong, is right now (worst first)

| What | Proof |
|---|---|
| **A damaged `.exr` as surroundings was accepted and lit the design pink** (the renderer's color for "no picture"), even a text file with that name | Both are refused in words |
| **A picture saved right after a change showed the old light** (up to 1/20 second after it; an AI app that changes a setting and saves at once hit it every time) | The window scenario `render_canvas` failed on it here every time, and passes now |
| **A bolt with a modeled thread froze the window for 4.5 seconds at every change of color** | The triangles are kept: 0.002 s to read it again. In the window: a pause of 0.03 s instead of 4.5. The first reading takes 2.3 s instead of 6.4 |
| Big surroundings needed more memory than many computers have | A 20000 x 10000 photo: 1 GB instead of 3.3 GB. `.hdr` and `.exr` are read in strips; an `.hdr` of that size took 19 s |
| An `.hdr` with a broken line about its exposure: nothing happened, no word. One saved with Windows line ends was refused | Both are read; other damage is said for what it is |
| With a turntable going on, Render's dialog showed the turntable | Each dialog takes back its own; the turntable's has its Stop again |
| A turntable into a folder that cannot be written to was refused in computer's words | Said before the work, as Render does |

## Tried, and held

- **While it ran:** view turned, zoomed, window made small and big, a step edited, Undo, all bodies deleted and brought back, another
  design, a normal Render, a turntable, the design closed. Each time the picture came back right (outline against the 3D view
  0.998 or better), and afterwards no program and no files were left.
- **Left running:** in a small window it was finished after 1 minute 32 (640 light paths, as fine as Final). I watched it for 4 1/2 minutes more, not
  the 20 asked for: no program ran, memory stayed the same (851 to 855 MB). The processor's temperature cannot be measured here.
- **It gives way:** with a simple design, a typed letter takes 14 ms instead of 10, drawing the view 18 instead of 14 (this machine draws with the processor
  too); with 500 bodies 12.4 instead of 11.4, and 49 instead of 38. No pause that was not there without it.
- **In the picture in the view:** six colors, a Section Analysis, mesh bodies, a lattice, copied and turned components, 3 mm and 3 m, hidden bodies, 500
  bodies (0.970: edge pixels), threads. Outlines 0.991 to 0.999. The assembly about 0.993 (the view draws components
  that are not active see-through; counted as holes it was 0.946), and looked at: every part in its place.
- **Surroundings:** CMYK, grey, 16 bit, black and white, with transparency, WebP, one pixel, 3000 x 2, umlauts and `&` in the path, a deleted file,
  empty and cut-off files.
- **Lamps:** 24 at once, 0.01 mm small, 1 km big, 1 km away, inside the part, straight above and below, a cone of 1 and 170 degrees, 10000 %. 1000 lamps and size 0
  are refused in words.
- **Focus:** f/0.5 and f/1000, 100 km away; a point behind the camera is refused in words.
- **Turntable:** stopped, on a full disk, the design closed: no half files. Your own files in the folder stay.
- All 82 + 82 picture checks and the four window scenarios (206 checks) pass.

## Still wrong, or not known

- A turntable whose disk gets full, or that is stopped, throws away the pictures it has made, also after an hour.
- The first reading of a big bolt still stops the window for about 2 seconds.
- Three unit tests fail that belong to other tracks (they came with `track/all`): `test_form_entries` (WrapMesh), `test_screens`
  (`simulation_results_panels.py`), `test_same_answers_quicker` (needs FreeCAD, says so with an error instead of skipping).
