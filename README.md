<!-- FISSION180: Fission 180's own README. FreeCAD's original is README.FreeCAD.md (core-patches.md #5).
     The pictures: docs/fission180/images/, made by tools/fission180/screenshots.sh (docs/fission180/dev/front-page.md). -->
<div align="center">

<p><img src="src/Mod/Fission180/fission180/icons/fission180.svg" alt="" width="104"></p>

# Fission 180

### Design it. Stress-test it. Wire it. Mill it. Then walk around it in VR.

A whole workshop in one free, open source CAD program, on your own computer.

[![Latest release](https://img.shields.io/github/v/release/Luca0422git/Fission-180?include_prereleases&label=latest&color=3fa9f5)](https://github.com/Luca0422git/Fission-180/releases)
[![Windows, Linux, Meta Quest, Android](https://img.shields.io/badge/runs%20on-Windows%20%C2%B7%20Linux%20%C2%B7%20Quest%20%C2%B7%20Android-555)](docs/fission180/install.md)
[![Licence LGPL-2.1-or-later](https://img.shields.io/badge/licence-LGPL--2.1--or--later-555)](LICENSE)

[<img src="docs/fission180/images/download.svg" alt="Download Fission 180, free, for Windows, Linux and Meta Quest" width="330">](https://github.com/Luca0422git/Fission-180/releases)

[**Tour**](#a-quick-tour) · [**Install**](#install) · [**What does not work yet**](#what-does-not-work-yet) · [**First steps**](docs/fission180/first-steps.md) · [**Changelog**](CHANGELOG.md)

<p><img src="docs/fission180/images/build.webp" alt="A planetary gearbox is built step by step from its timeline, then its gears turn" width="100%"></p>

</div>

You draw a shape, give it dimensions and pull it into a part. Every step stays in the timeline at the bottom, so you can go back, change a
number and watch the whole design follow. That is parametric CAD. Fission 180 does it the way Fusion users expect, and it does not stop
there: the same program tests your part, draws its circuit board, cuts it on a mill and puts it in front of you in a headset.

## Why move to Fission 180

- **Free means free.** No plans, no trial, no credits. Nothing on this page costs extra, and you may use it for paid work.
- **Your designs stay with you.** They are files on your own disk. There is no account, no telemetry and no cloud, and it works offline.
- **You already know it.** The ribbon, the browser, the timeline, `S` for search, `E` for Extrude, the marking menu under the right mouse
  button: if you come from Fusion, your hands know where things are.
- **Big jobs run on your machine.** Stress studies, generative design and photo-like pictures are worked out by your own processor. Nothing
  waits in a queue.
- **A headset is a workbench.** On a Meta Quest, Fission 180 runs by itself, with no PC. Stand in front of your design at true size and change it.
- **Honest software.** Every release has to get through more than 1,400 scripted sessions with the real program, and what does not work is
  [written down](docs/fission180/known-issues.md).

## A quick tour

### Model with a timeline you can trust

<p><img src="docs/fission180/images/sketch.webp" alt="A lever as a sketch, every size of it a dimension" width="100%"></p>

It starts with a sketch: dimensions, constraints and parameters with formulas. Change one number, and everything built on it follows.

From there: Extrude, Press Pull, fillets, holes, threads, patterns, gears and springs. Surfaces, sheet metal with flat patterns, plastic
parts with snap fits, meshes and lattices. Components and joints that move, with a library of real screws, nuts and bearings.

### See it move, take it apart

<p><img src="docs/fission180/images/explode.webp" alt="The gearbox in an exploded view in the animation workspace" width="100%"></p>

Link the joints and the gears turn in the right ratio. The animation workspace makes exploded views and assembly films from the same design.

### Find out if it breaks before you make it

<p><img src="docs/fission180/images/study.webp" alt="Stress in a wall bracket with 2,500 newtons on its eye" width="100%"></p>

Eleven kinds of study: stress, vibration, buckling, heat, parts that bend far, snap fits, drops, electronics cooling, a mold filling and more.
Or turn it round: say what the part has to carry, and [generative design](docs/fission180/generative-design.md) or
[shape optimization](docs/fission180/shape-optimization.md) proposes the part.

### Design the circuit board too

<p><img src="docs/fission180/images/board_3d.webp" alt="The board of a Wi-Fi fan controller in 3D, with its radio module, buttons and screw terminals" width="100%"></p>

Draw the schematic, simulate the circuit, let the autorouter lay the traces, check the rules and write the files a board maker needs. The
board appears in 3D inside your enclosure. KiCad and EAGLE designs can be brought in. [Your first board, step by step](docs/fission180/electronics.md).

<p><img src="docs/fission180/images/board.webp" alt="The same board flat, with the traces the autorouter laid" width="100%"></p>

### Drawings that follow the part

<p><img src="docs/fission180/images/drawing.webp" alt="A drawing sheet of a bearing plate: from above with its dimensions, a section and a shaded view" width="100%"></p>

Views, sections, dimensions, tolerances and parts lists with balloons. Change the design and the sheet changes with it. Print it, or write a
PDF or DXF.

### Cut it, or print it

<p><img src="docs/fission180/images/milling.webp" alt="Toolpaths over a bearing plate in the manufacture workspace" width="100%"></p>

Milling and drilling with up to 3 axes, a simulation that finds a collision before your machine does, and G-code at the end. For a
3D printer: 3MF and STL, or straight to your slicer.

### Pictures for people who do not read drawings

<p><img src="docs/fission180/images/render.webp" alt="A photo-like picture of the gearbox with its clear cover" width="100%"></p>

Path-traced light, metal, glass and your own colours, worked out on your computer.

### An AI helper, if you want one

Connect Claude, ChatGPT, Gemini or a model that runs on your own computer. It works with 277 of Fission 180's own tools, so what it makes is a
normal design with a timeline you can edit, and you can undo every step. It is off until you switch it on.

### Dark, light, or Neon Lights

<p><img src="docs/fission180/images/neon.webp" alt="The same gearbox in the Neon Lights look: red and cyan outlines on black" width="100%"></p>

Your workshop, your lamps. Neon Lights is one of the looks in the Preferences, with colours you can change.

### In your language

English, Español, Português (Brasil), Français, Deutsch, Italiano, 简体中文, 日本語, 한국어, Русский, हिन्दी, Bahasa Indonesia, العربية. Translated by AI so
far; a wrong word is [yours to correct](docs/fission180/languages.md), no code needed.

## In the headset

<p><img src="docs/fission180/images/headset.webp" alt="The gearbox in VR between two controllers, under a pink vaporwave sunset" width="100%"></p>

Your design at true size, or as big as a car. One controller is a palette of tools, the other a laser that works like the mouse: sketch,
extrude, fillet, move parts and save. Squeeze both grips and pull to zoom. Behind it you see your own room, or a sky you choose, like the one above.

- **On a Meta Quest by itself:** Fission 180 is an app in the headset. No PC, no cable.
- **Big screens in the room:** Home, drawings, schematics and circuit boards hang in front of you. Carry them with the grips, and pull them up
  to 8 metres wide.
- **Play it:** the animation timeline is there, so you can stand next to your assembly while it comes apart.
- **Mill it:** make the toolpaths, watch the stock being cut in front of you, and save the program for your machine.
- **From a Windows PC:** your open design in a headset that is connected to the computer ([how, and what has been tested](docs/fission180/vr-view.md)).

VR is a beta. Simulation, generative design and rendering need the PC, and so do printing and DWG files. The same app on an Android phone or tablet
has design, animation, drawings and manufacture.

## How it compares

What you get for free in each of them:

| | Fission 180 | Fusion's free plan |
|---|---|---|
| Paid work | Yes | No |
| Designs | No limit | 10 documents |
| Simulation | Included | In a paid plan |
| Generative design | Included | In a paid plan |
| Import and export | Nothing held back | Limited |

<sub>Fusion's side: the plans Autodesk has announced from January 28, 2027
([announcement](https://www.autodesk.com/products/fusion-360/blog/introducing-new-autodesk-fusion-plans-what-you-need-to-know/),
[questions and answers](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Autodesk-Fusion-plan-changes.html)),
as of December 31, 2026.</sub>

## Install

**[Go to the Releases page](https://github.com/Luca0422git/Fission-180/releases)** and take the newest release at the top.

- **Windows 10 and 11:** the `-installer.exe`. Windows will say that it does not know this program, because it is not signed with a paid
  certificate: click **More info**, then **Run anyway** ([why, and how to check your download](docs/fission180/smartscreen.md)).
- **Linux:** the `.AppImage`. Make it executable (`chmod +x`) and run it.
- **Meta Quest:** open this page in the headset's browser, download the `.apk` and open it. No PC needed.
- **Android phones and tablets:** the same `.apk`.

What your computer needs, the version without an installer, updating and more: **[docs/fission180/install.md](docs/fission180/install.md)**.
Then take your **[first steps](docs/fission180/first-steps.md)**.

## What does not work yet

Fission 180 is a beta. It is tested by machines all day long, but few people have used it so far, so save often and expect rough edges. It does
not have:

- **macOS.**
- **`.f3d` files.** Export them as STEP first; that opens.
- **Turning, 4- and 5-axis milling** and metal printing.
- **Simulation, generative design and rendering on the Quest and on phones.** Milling is new there: it passed its tests in a simulated headset, but
  has not been timed on a real one yet.
- **Working on one design together** through a cloud.
- Some options inside tools that exist. They are grey and say why.

The full list, with ways around it: **[Known issues](docs/fission180/known-issues.md)**.

## What comes next

- **Now:** big designs that stay quick, on the PC and in the headset, and whatever you report.
- **Later:** Fission 180 in the Quest's own store, so that installing it takes one click.

What has changed so far is in the [changelog](CHANGELOG.md).

## Tell us what broke

Choose **Help > Report a Problem** in Fission 180. It collects the useful details with your name and folders taken out, shows you all of it, and
opens a filled-in form in your browser. It never sends anything by itself. Or write an
**[issue](https://github.com/Luca0422git/Fission-180/issues/new/choose)** yourself: a problem or an idea. Every report makes the
next version better, and a star helps other people find it.

## Under the hood

Fission 180 stands on **[FreeCAD](https://www.freecad.org)** (version 1.1.4 is inside) and on OpenCASCADE, the geometry kernel: they do the heavy
work, and Fission 180 owes their communities a great deal. **[Gmsh](https://gmsh.info)** and **[CalculiX](http://www.calculix.de)** mesh and solve the
studies. Fission 180 adds its own interface and tools on top, in `src/Mod/Fission180`, written in Python.

You never need to compile anything to try it. How it is built, tested and put together: **[docs/fission180/README.md](docs/fission180/README.md)**.

- **Privacy:** no accounts and no telemetry. It goes online by itself for the update check only, which you can switch off, and for an AI
  service if you connect one. [Every detail, and where in the code to check it](docs/fission180/privacy.md).
- **Coming from SciForge?** That was this program's name until November 2026. [Your designs and settings come along](docs/fission180/install.md#coming-from-sciforge).

## Licence and credits

Fission 180 is free software under the **LGPL-2.1-or-later** licence, the same as FreeCAD (see [LICENSE](LICENSE)). You may use it, also
commercially, and share and change it under that licence.

Fission 180 **is not FreeCAD and is not endorsed by the FreeCAD project**; please do not report Fission 180 problems to FreeCAD. FreeCAD's
original README is kept as [README.FreeCAD.md](README.FreeCAD.md), and FreeCAD's credits are in Fission 180's Help > About. Everything else
that is inside, with its licence: [docs/fission180/third-party.md](docs/fission180/third-party.md). The controllers in VR are the Meta Quest Touch
Plus model from the [WebXR Input Profiles](https://github.com/immersive-web/webxr-input-profiles) project (MIT licence); Meta's logo is not used,
and Meta does not endorse Fission 180.

The Fission 180 logo (half a sketch, half a part, split in two), its icons and the designs in the pictures are original Fission 180 work.

Fission 180 is not affiliated with or endorsed by Autodesk. Autodesk and Fusion are trademarks of Autodesk, Inc. "Fusion" is used on this page
only to say who Fission 180 is made for and what it is compared with. Fission 180 uses none of Autodesk's logos, icons or text.
