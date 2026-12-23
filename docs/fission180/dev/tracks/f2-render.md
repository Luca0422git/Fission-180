# Track F, second version: the picture in the 3D view, real surfaces, your own light, focus and turntable

Branch `track/f2-render`, made on `track/f-render` (the first version: [f.md](f.md)) and joined with `track/all` and the first version's
repairs ([f-check.md](f-check.md)). Nothing of it is on `develop`. For Luca, to decide whether it goes in. It uses the renderer that is built already: **no new build of it**.

## Look at it in five minutes

First the two steps of [f.md](f.md): a quick update of this branch, and the renderer in its folder (not needed again when you have it).

1. Open a design, workspace button (top left) > **Render**, click **In-canvas Render**. After a second the picture lies over the
   3D view and gets finer. Turn the view; it starts again. The bar at the bottom has the time, Pause, Save Picture, Stop.
2. While it runs: **Appearance** (A) > *Metal, knurled*, then *Leather, brown*, *Carbon*, *Wood, oak*. Zoom in: grooves, creases and pores are real.
3. **Scene Settings**: drag the strip with the surroundings left and right. **Choose Picture...** takes a photo or an `.hdr` file of yours.
   Turn on **Depth of Field**, click a point of the part, type 2.8 as F-Number.
4. **SETUP > Lamps**: *Add Soft Box*, click a point of the part, change Direction and Brightness. (Scene Settings > *Dark Studio* shows it best.)
5. **RENDER > Turntable**: wait for the time it says, pick *Draft*, OK. A window shows the part turning.

## What is new, and the proof

Measured with the real renderer in FreeCAD 1.1.4 on Linux (`headless/render2_check.py`, 75 checks; four window scenarios with real input:
`render_canvas`, `render_light`, `render_turntable`, `render_changes`). "By the formula" means a number known without our code.

| What | The proof |
|---|---|
| In-canvas Render | Measured on 4 slow cores in a view of 1540 x 820: a rough picture after 2 seconds, a better one after 4 (6 with the floor), the first of full size after 9 (18), then finer every 5 to 10 seconds. The passes' mean is the light of one long run (0.999 of it); noise falls 5 times from 8 to 128 light paths (3.7 by the root of n). The body stands where FreeCAD draws it (99.9 % the same) |
| It starts again, and only then | After a view, a color, a body hidden, Scene Settings, Undo. Only the changed body is read again. Nothing changed: it goes on |
| It stops | A modeling dialog, another design, Pause: no program runs. Stop or leaving the workspace: nothing is left |
| Relief at the right size | A knurl's grooves are 1.414 mm apart (1.414 by its design), 2.828 at Scale 200 %; its flanks get 0.70 of the light of a flat plate, by the cosine of 45 degrees 0.71 |
| Brushed metal | A lamp's reflection is stretched across the strokes, 2.0 to 0.8 mm; turned by 90 degrees, the streak turns too |
| Lamps | 100 % makes white paper white at any size and distance (1.005); beside that point the light follows the formula of a rectangle (0.008 apart); a spot's cone is 69.0 mm wide (69.3 by its angle); a mirror shows the soft box 40.0 x 20.0 mm large, as it is |
| Own surroundings | Plates facing front, left and up get the light the sum over the picture says (0.1 % apart). `.hdr`, `.exr` and `.png` of one sky agree. The file may be deleted: the design has the picture, also after saving and opening |
| Depth of field | Edges before and behind the focus are as soft as the lens formula says (2 % apart), with two f-numbers, perspective and orthographic; so are the surroundings behind |
| Turntable | Picture 2 of 4 against the design really turned by 90 degrees: 0.2 of 255 apart. Time said 39 s, taken 38 s. ffmpeg reads the video. Stop leaves nothing |
| Left open by the check of the first version, done now | Ctrl+Z while a picture is made: it is finished and shown. A body hidden while Scene Settings is open leaves the small picture. `.jpg` writes a real JPEG, `.tif` and others are refused before the work. A Section Analysis cuts the picture in the 3D view too. Windows ends the renderer when Fission 180 crashes (asked of Windows by its documented functions; **not run on Windows**) |
| Undo, save, inches, AI | Scene Settings and Lamps are one Undo step each; lamps in inches in an inch design; new AI tools `canvas_render`, `render_lamp`, `render_turntable`, more settings in `scene_settings` |

I looked at every picture: they are good, knurl and leather best. The tooltips of the new commands show some.

## What does not work, or not yet

- **Nobody has clicked through it on Windows**, and no build has the renderer yet (as in the first version).
- While you turn the view you see the ordinary 3D view, not a rough picture (Fusion shows a rough one).
- Relief turns the light, it does not move the surface: the **outline** of a knurled handle stays smooth. The holes of the mesh
  patterns are dark, not open.
- The picture in the view has at most 1.5 million pixels; on a 4K screen it is shown enlarged, and the bar says so.
- An ordinary photo as surroundings gives soft light only: its lamps are no brighter than white paper. Use `.hdr` for hard shadows.
- Lamps are placed by numbers and a click on the part, not by dragging them in the view.
- The turntable's time is measured on a small piece: wrong when the computer does something else meanwhile. Bright, blurred edges are grainy at Draft.
- Only the processor renders, not the graphics card.

## Decided without asking

- **Relief is on by default**, so pictures of designs with wood, knurl, leather... look different from the first version's. Scene
  Settings > Surface Relief turns it off. Wood got finer pores in the picture than the 3D view can draw.
- A photo is put behind the design and mirrored in front, so that no edge shows.
- A lamp's brightness is said where it is aimed, so moving it does not make the picture darker.
- Depth of field is a real lens in real millimetres: small parts blur more than big ones.
- The video is our own MP4 writer's (it was there for animations): no new library, nothing downloaded.
- **Next**, by worth: the graphics card; lamps dragged in the view; open holes for the mesh patterns.
