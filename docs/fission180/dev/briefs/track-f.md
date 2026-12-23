# Track F: the RENDER workspace

One page, written before the code (`tracks.md`, rule 1). Outline 7.26, gap G-97.

## What a person does

WORKSPACES > Render. The timeline waits, the design cannot be changed by accident, and the ribbon has
one tab: SETUP (Scene Settings, Appearance), RENDER (Render) and FINISH RENDER. They turn the view until they like it, choose the light in **Scene Settings**, click **Render**,
choose the picture's size, the quality and the file, and press Render. A bar moves, Stop stops. The
picture is saved and shown.

- **Scene Settings**: Environment (one of ours), Brightness, Rotation, Background (environment or a colour),
  Ground Plane (catches the shadow) with Reflections, Camera (as the view / orthographic / perspective),
  Focal Length, Exposure, picture shape. Kept in the design: one undo step per OK, saved with the file.
- **Render**: Size (presets and own numbers, 16 to 8000 pixels), Quality (Draft, Standard, Final), transparent
  background, file.
- An AI does the same: `render_picture`, `scene_settings`.

## What they get

A PNG that shows the same thing from the same place as the 3D view, with real light: shadows, reflections,
glass that lets light through. The same scene twice gives the same picture.

## How it works inside

Cycles 5.3.0 (Apache-2.0), with one line of ours (its lights light the shadow catcher) and a file of ours in the place of
four that say GPL, as a **program of its own** (as CalculiX is): Fission 180 writes a scene
file into a temporary folder, starts `cycles` with it, reads its progress and the picture.

- A pure part (no FreeCAD): materials, environments, camera, scene text, reading
  and writing the pictures. Tested without anything installed.
- FreeCAD part: the visible bodies' triangles at a refinement that suits the picture, with smooth normals,
  each with its appearance (per face too, patterns where the view draws them), and the decals.
- The renderer gives **linear** light (OpenEXR, 32 bit); brightness, exposure and the screen's curve are
  put on by us, so what is measured is physics. The background (color or environment) is laid behind it by us, too.
- Environments are **computed** by us (softboxes, skies): no picture of anybody else, so no license question.
- Where the renderer is: the folder `fission180-renderer` in the program, or one unzipped into the place the docs
  name. None (Quest, Android, an older build): the command is greyed and says why.
- `tools/fission180/render/build_renderer.py` builds it for Linux and Windows from pinned sources without
  any GPL library, and checks that; a workflow of its own runs it on GitHub.

## Left out, and why

- **Graphics card rendering** (CUDA, OptiX, HIP): needs the makers' own kits to build. Processor only.
- **In-canvas rendering**: only if there is time and it cannot slow the window.
- **Cloud rendering, render queue, post-processing**: nothing of ours to run it on, or later.
- **A person's own environment picture (HDRI)**, depth of field: later, the scene file can hold them.
- **Relief and cut-outs of patterns**: the colour of a pattern is rendered, not a depth.

## Proof

Measured: a white ball (80 %) under an even light of 1 is 0.8 bright; the outline of the render against the
3D view's own picture, perspective and orthographic; red is red; light comes through glass; twice the same bytes;
Stop leaves no file and no process; a million triangles; hidden bodies, moved and turned components, inches, a mesh
body, a form body. And looked at.

## Guesses (nobody could be asked)

- Fusion's help pages could not be opened from here, only search excerpts of them and of its API reference:
  the names of the settings are from those; the numbers (default brightness, exposure 0, three qualities) are ours.
- Exposure is in stops around 0 here. Fusion's is an absolute EV with brightness in lux; a design made there
  does not bring its scene along, so nothing needs to match.
- The default Camera is "as the view": what you see is what you get.
