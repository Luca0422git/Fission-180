# Track F: pictures that look like photos (the RENDER workspace)

Branch `track/f-render`. Nothing of it is on `develop`. For Luca, to decide whether it goes in.

**In one sentence:** in WORKSPACES > Render you choose a light, click Render, and Fission 180 makes a
photo-like picture of the design on your own computer, with the renderer Cycles (the one Blender uses, made by the same people; free, Apache-2.0).

**The one thing to know first:** the renderer is a program of its own (about 110 MB on Windows, a 70 MB download), and
no build of Fission 180 has it yet. Until the next full build, the two commands are grey and say why. You
can add it by hand in two minutes (below).

## Look at it in five minutes

1. Ask Claude for a **quick update of the branch `track/f-render`** and install it, as always (this branch has made none
   by itself: its commits do not start the big test run).
2. Get the renderer once: on GitHub **Actions** > **Fission 180 renderer** > the newest green run of `track/f-render` >
   **Artifacts** > `fission180-renderer-windows-x64`. Unzip it so that this file exists:
   `%APPDATA%\Fission180\Fission180\fission180-renderer\cycles.exe` (paste `%APPDATA%\Fission180\Fission180` into the Explorer's address
   bar and unzip there; the folder `fission180-renderer` is in the zip).
3. Open a design. Workspace button (top left, **DESIGN**) > **Render**.
4. **SETUP > Scene Settings**: pick *Sunny Day*, turn *Rotation*; the small picture follows. **OK**.
5. **RENDER > Render**: Quality *Draft*, **OK**. The picture opens in a window. Try **Stop** too.
6. Give a body another look with **Appearance** (it is on this tab as well): *Chrome*, *Glass, clear*, *Oak*. Render again.
7. The workspace button (**RENDER**) > **Design** brings the design back.

## What works, and the proof

Measured with the real renderer in the real FreeCAD 1.1.4, on Linux (`headless/render_check.py`, 67 checks; the window
scenario `render_workspace`, 90 checks). "By physics" means: the right number is known without us.

| What | The proof |
|---|---|
| The light is right | A white ball that reflects 80 % under an even light of 1 is 0.7993 bright; by physics 0.8. The same number from the Windows and the Linux renderer |
| The body stands where the 3D view shows it | The outline against FreeCAD's own picture of the same view: 99.97 % the same, perspective and orthographic |
| The whole design is in the picture | With a perspective lens the camera stands back far enough: found in review (a board lost its front corner), a test with three lenses keeps it so |
| A picture from a standard side (the AI tool: iso, front, ...) stands in the middle | The room above and below, left and right is the same to the pixel, with both kinds of camera. The window's own view is left as you turned it |
| Colors | A red body is red, a green one in a component inside a component (both moved and turned) green; one red face on a blue body; a mesh body, a form body; decals on a flat face and round a cylinder |
| Hidden things are not there | A hidden body, a body in a hidden component, a hidden decal |
| Glass | A red block behind glass is seen; behind paint it is not |
| Chrome | Mirrors the lamps, paint does not |
| The floor | Catches the shadow, with a see-through background too |
| Same scene twice | Every pixel the same |
| **Stop** | Done after 0.03 to 0.06 seconds; no file, no program left; the older picture of that name is untouched |
| A big mesh | 1 million triangles: 23 and 42 seconds (measured twice on a busy machine); the window stood still for 0.8 and 2 seconds at most |
| Inches | The same design in inches gives the same picture |
| Scene Settings | One Undo step, Redo, saved and opened again |
| AI tools | `render_picture` and `scene_settings`, called with and without a renderer |
| Without a renderer | Everything else works, the two commands are grey with the reason (window scenario, 16 checks). The Quest mode test passes with Render in its menu |

**Do the pictures look good?** I looked at all of them. Yes for paint, plastic, chrome, brushed and polished metal, clear glass, wood,
carbon, rubber, leather and wax: they look like a product photo. Less good: very dark metals are nearly black where they have
no lamp to mirror, and glossy red paint looks a little pink where a big lamp shines on it (it does in a real studio, too).
While looking I found and repaired: patterns and decals came out pale, steel too dark, the sunny day too blue, frosted
glass like milk, wax like glass, a dark line round bodies in front of an environment, and a hairline at a decal's border. An example is the tooltip of the two commands.

## What does not

- **No build has the renderer yet.** The full build is prepared (it makes the renderer, keeps it, puts it into the
  Windows and Linux packages and renders a test picture with the packed one), but it was not run: that is the long
  build, and it is yours to say when.
- **Nobody has clicked through it on Windows.** The Windows renderer was built and tested by GitHub (it renders the
  test scenes with the right brightness), the workspace itself was tested on Linux.
- Only the **processor** works, not the graphics card. The makers' kits for graphics cards have their own terms.
- No rendering inside the 3D view (Fusion has it). Instead Scene Settings shows a small picture that follows each change.
- No depth of field, no environment photo of your own, no lamps to place, no picture gallery.
- Patterns (wood, carbon, knurls) are colors, not reliefs.
- Quest and Android: the workspace is there, its two commands are grey and say that rendering needs a PC.

## What is next

1. You say whether the branch goes in; the next full build then carries the renderer.
2. A look at it on your Windows PC (the five minutes above).
3. Then, by worth: rendering on the graphics card, your own environment pictures, depth of field.

## Decided without asking

- **A program of its own, not a library**: Fission 180 starts `cycles` with a file and reads the picture, as it does with
  the simulation's solver. When it crashes, Fission 180 goes on.
- **Two changes in Cycles.** One line: its lamps now also light the floor that catches shadows (without it a sun
  gave no shadow there). And four small files in it say GPL, although Cycles as a whole is Apache-2.0: they are left
  out, a file of our own does their work. No other GPL code is in the folder (the C++ compiler's own libraries are under the GPL
  with the exception made for exactly this). The list: `third-party.md`.
- **Our own lights**: seven environments, all computed. None is a photo, none is Fusion's.
- **The names of the settings** follow Fusion as far as search results quote its help (the help pages themselves could not be opened
  from here). The numbers are ours: exposure 0, brightness 100 %, three qualities.
- **The camera is the 3D view** unless you choose otherwise: what you see is what you get.
- **Decals are rendered**, too (not asked for, but the RENDER tab shows the decal command, and a picture without them would be wrong).
- **The workspace menu has a new line** (Render), so the reference pictures of the look tests that show that menu
  differ. I did not touch them: they need a refresh when the branch goes in.
- I stopped the big test run that my three pushes for the renderer started by themselves; this branch's tests ran here, those that touch it.
