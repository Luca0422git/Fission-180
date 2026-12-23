# Track F, second version: the picture in the view, relief, your own light, focus and turntable

One page, written before the code (`tracks.md`, rule 1). The first version: [track-f.md](track-f.md). The renderer stays the
one that is built already: everything here is done with its scene file and with its program, no new build of it.

## 1. In-canvas Render

- **A person** clicks RENDER > In-canvas Render. The picture appears over the 3D view after a moment, rough, and gets finer by itself.
  They turn the view: the ordinary view shows while it moves, then the picture starts again. The same after a color, Scene Settings, Undo, a
  body hidden. A bar at the bottom shows the time and the fineness (light paths per pixel, and which quality that is), with
  Pause, Save Picture and Stop. A dialog of a modeling command, another workspace or another design puts it away.
- **Inside**: the program gives a picture only when it ends. So it is run again and again: first two small pictures (a
  third, then half of the size), then passes of 4, 8, 16, 32... light paths, each with other random numbers, and the passes are averaged in
  linear light by their number of paths. Nothing is thrown away: after n passes the picture is as fine as one of the same number of paths. The
  design is read once and stands in a file of its own that the scene file includes: only a changed design is read again.
- It ends at the Final quality's number of paths. The picture is at most 1.5 million pixels; a bigger view gets it enlarged, and the bar says so.
- AI: `canvas_render` (start, stop, status with a small copy, save).

## 2. Relief

- Wood, brushed metal, knurl, carbon, leather (and cloth, mesh, foam) have a **height in millimetres** and a roughness of their
  own beside their color. It follows the pattern's Scale and Rotation: twice as large is twice as deep, the slopes stay.
- Inside: the pattern's height as a 16 bit picture and Cycles' bump node, its distance in scene units (mm x the scene's scale).
- Bumps turn the light, they do not move the surface: the outline of a knurled handle stays smooth, and the docs say so.
- A switch in Scene Settings (Surface Relief, on), for designs that should look as before.

## 3. Surroundings and lamps

- Scene Settings > Environment > **Own Picture...**: `.hdr`, `.exr` or an ordinary picture. It is kept **in the design** (at most
  2048 x 1024), so the file can move to another computer. 2:1 is all round; a wide panorama gets its rows above and below; a
  normal photo is put in front and mirrored behind. 100 % brightness is set so that white paper on the ground is white. A strip with the surroundings in the
  dialog is turned by dragging it.
- **Lamps**: a command of its own. A soft box or a spot, aimed at a point clicked on the design, by direction, height angle, distance,
  size, color and brightness; drawn in the view while the dialog is open. Brightness is in percent **at the point it is aimed at**: 100 % alone makes white paper that faces it white.
- AI: `scene_settings` (picture) and `render_lamp`.

## 4. Focus and turntable

- Scene Settings > Depth of Field: on, a point clicked on the design is sharp, f-number (small: more blur). The lens is a real one:
  its opening is focal length / f-number in the design's own millimetres; an orthographic view is treated as a 50 mm lens that sees as much.
- **Turntable**: number of pictures (36), size, quality, as PNG pictures or MP4 video (our own writer). The part turns, camera and lamps stand still.
  The time is said before it starts, measured with one small piece of the job. AI: `render_turntable`.

## Left out

Graphics card, true displacement (changes the outline), a gallery, repairs of the first version (track/f-check), rendering of every
configuration (track/together).

## Proof

Average of passes against one long render (mean and noise by the root of n); a groove of known slope under one lamp against the cosine
law; the pitch counted in the picture in mm; a lamp's light on a white plate against the formula for a rectangle and by 100 % = white; a
picture of known brightness as surroundings against the integral over it; the blur of a point against the lens formula; a turntable frame against a design
really turned. And every picture looked at.

## Guesses

Fusion's behaviour from its public help as far as search results quote it: In-canvas Render starts on a click, restarts when something changes, shows the iterations and time.
Its numbers for quality are its own; ours are light paths. Depths of relief are from common products (a medium knurl has a pitch of 1 to 1.6 mm at 90 degrees).
