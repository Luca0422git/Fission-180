<!-- A copy of docs/fission180/third-party.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Other people's software in Fission 180, and its licenses

Fission 180 is LGPL-2.1-or-later, like FreeCAD (`feature-outline.md`, 2.5). **Rule (Luca, 2026-12-23): every new
library is checked against that before it is used, and listed here.** What may come in:

| License | Linked or imported by our code | Runs as a separate program |
|---|---|---|
| MIT, BSD, Zlib, Boost, Apache-2.0, PSF, MPL-2.0, LGPL | yes, its text shipped with the program | yes |
| GPL (any version), AGPL | **no**: the whole program would have to be GPL | yes, started as a program of its own, talking through files |
| "free for non-commercial use", no license named | no | no |

(Apache-2.0 goes with LGPL-2.1 "or later" code because the program as a whole can then be taken under LGPL-3.)

## In the program already, used by the tracks of 2026-12-23

They come with FreeCAD's own packages (conda-forge) in every Windows and Linux build. The Quest and Android package has
numpy, but neither SciPy, VTK, Gmsh nor CalculiX: a command that needs one of them is greyed out there with that reason.

| Software | Version | License | How it is used |
|---|---|---|---|
| NumPy | 1.26 | BSD-3-Clause | imported |
| SciPy | 1.16 | BSD-3-Clause | imported |
| VTK | 9.3 | BSD-3-Clause | imported |
| CalculiX (`ccx`) | 2.23 | GPL-2.0-or-later | separate program, through `.inp` and `.frd` / `.dat` files |
| Gmsh | with FreeCAD | GPL-2.0-or-later | separate program, through files (its Python module is not imported) |

## New since 2026-12-23

A track that brings one adds a row here: name, version, license with a link to its text, who checked it and
when, how it is used, how big it is, and on which systems it is there.

### The renderer of the RENDER workspace (track F)

A program of its own, `cycles`, in a folder of its own (`fission180-renderer`): Fission 180 starts it with a scene file
and reads the picture it writes. Windows and Linux; not on the Quest or Android. The whole folder: Windows 111 MB
(download 68 MB), Linux 138 MB (82 MB). Built from source by `tools/fission180/render/build_renderer.py`.

Checked by Claude, 2026-12-23: by the build script, for every file in the folder, from the license its package declares
(it stops at a GPL, an AGPL or a license it does not know; the only GPL texts let through are the two compiler
libraries', which have the exception for exactly this use), and the list below read once more by eye. The script also
reads every source file of the two programs it compiles: **that found a GPL notice inside Cycles 5.3.0 itself**, which
as a whole is Apache-2.0: four small header files (`third_party/atomic`, how threads count together) put the changes
made to them under GPL-2.0-or-later. They are left out; a file of our own takes their place
(`tools/fission180/render/atomic_ops.h`: the same function names, because Cycles calls them; written anew on the
compilers' built-in functions, after reading the old files, copying nothing). The license texts are in the folder
(`licenses/`), and `renderer.json` lists every file with its package, version, license and sha256.

| Software | Version | License | What for | MB (Windows / Linux) |
|---|---|---|---|---|
| [Cycles](https://github.com/blender/cycles/blob/v5.3.0/LICENSE) | 5.3.0 | Apache-2.0 | the renderer; built by us with two changes: one line (its lights light the floor that catches shadows: `cycles-lights-on-shadow-catchers.patch`) and the stand-in above. In it, small parts under BSD-3-Clause (Sony Pictures Imageworks, the Hosek sky), MIT and Zlib: named in `licenses/cycles/NOTICES.txt` | 5.5 / 7.4 |
| [Open Image Denoise](https://github.com/RenderKit/oidn/blob/master/LICENSE.txt) | 2.5.1 | Apache-2.0 | takes the grain out of a picture | 52 / 51 |
| [Embree](https://github.com/RenderKit/embree/blob/master/LICENSE.txt) | 4.5.0 | Apache-2.0 | finds what a ray of light hits | 34 / 40 |
| [OpenImageIO](https://github.com/AcademySoftwareFoundation/OpenImageIO/blob/main/LICENSE.md) | 3.2.3.0 | Apache-2.0 | reads and writes pictures; built by us without FFmpeg and libheif | 7 / 11 |
| [OpenColorIO](https://github.com/AcademySoftwareFoundation/OpenColorIO/blob/main/LICENSE) | 2.6.0 | BSD-3-Clause | colours (needed by OpenImageIO) | 4.9 / 7.8 |
| [OpenEXR](https://github.com/AcademySoftwareFoundation/openexr/blob/main/LICENSE.md), Imath | 3.5.5, 3.2.3 | BSD-3-Clause | the picture as amounts of light | 2 / 2.8 |
| oneTBB | 2023.2.0 | Apache-2.0 | work on several processor cores | 0.3 / 0.3 |
| OpenSSL (`libcrypto`) | 3.6.5 | Apache-2.0 | needed by a library of the above; nothing goes over the network | - / 6.4 |
| GNU libiconv | 1.18 | LGPL-2.1 | text encodings (a file of its own, replaceable) | - / 1.1 |
| libtiff, libjpeg-turbo, libpng, libwebp, OpenJPH, Lerc | 4.7.2, 3.2.2, 1.6.59, 1.6.0, 0.33.0, 4.3.0 | HPND; IJG, BSD-3-Clause and Zlib; libpng-2.0; BSD-3-Clause; BSD-2-Clause; Apache-2.0 | picture formats | 3 / 4 |
| zlib, minizip-ng, libdeflate, Zstandard, XZ (`liblzma`), bzip2 | 1.3.2, 4.2.2, 1.27, 1.6.0, 5.8.5, 1.0.8 | Zlib; Zlib; MIT; BSD-3-Clause; 0BSD; bzip2-1.0.6 | packing | 1.5 / 1.6 |
| pugixml, Expat, yaml-cpp, pystring | 1.15, 2.11.0, 0.8.0, 1.2.0 | MIT; MIT; MIT; BSD-3-Clause | reading the scene and settings | 1 / 1.1 |
| Eigen, {fmt}, robin-map | 5.0.1, 12.2.1, 1.4.1 | MPL-2.0 (unchanged), MIT, MIT | building blocks compiled into the first and the fourth | - |
| GCC's `libstdc++`, `libgcc_s` | 16.2.0 | GPL-3.0 **with the GCC Runtime Library Exception** (any program may be shipped with them; FreeCAD's own Linux package has them too) | the C++ language | - / 3 |
| Microsoft Visual C++ runtime | 14.52 | Microsoft's redistributable terms (as in FreeCAD's Windows package) | the C++ language | 0.9 / - |

**Left out on purpose:** conda-forge's own OpenImageIO brings FFmpeg built with x264 and x265 (GPL) and libheif; ours is
built without them. Blender's Python package `bpy` is GPL-3 and is not used. CUDA, OptiX and HIP (graphics cards) need
kits whose terms were not checked: not built.

The lights and skies (environments) are computed by `fission180/render_images.py`: nobody else's picture is in them.

### The Electronics workspace: nothing of anybody else's in it

Checked 2026-12-23 (and by `unit/test_ecad_licenses.py` at every test run: it fails when a part, a 3D model, a simulation
model or an icon of unknown origin comes in, or a file that is not Python code of ours lies in `fission180/ecad/`).
All of this is Fission 180's own work under its own license, LGPL-2.1-or-later:

| What | Where it is from |
|---|---|
| The parts library: 412 parts, their symbols and footprints | made by our code (`ecad/parts/`) from sizes: the standards (IPC-7351B, JEDEC, IEC) and the makers' data sheets each entry names. No library was copied or converted |
| Their 3D shapes | made by our package generator from the same sizes; no STEP or other file comes along |
| Their SPICE models | written by us from textbook values, named `FISSION_...`; the makers' own models have terms of their own and are not here |
| The stroke font of boards and drawings | every letter drawn for Fission 180 (`ecad/stroke_font.py`); only the room a letter takes follows KiCad's, measured on files it wrote, so that a board's lettering keeps its place |
| The icons | drawn by our recipes (`tools/fission180/icons_electronics.py`) |
| The readers and writers of KiCad's, Gerber and drill files | written by us from the published format descriptions and from files |

Which pin of a real part does what is a fact, not somebody's drawing. We compared the pins with KiCad's (CC-BY-SA-4.0), SparkFun's and
Adafruit's libraries and with the makers' data sheets, mostly as other pages quote them. Nothing of those libraries is in Fission 180; each
real part says under "Checked with" what its pins were compared with.

**In your own designs the parts are free to use**, also in things you sell, without naming Fission 180: the permission is in
[parts-license.md](parts-license.md) (Luca, 2026-12-23).

**What a person brings in** (a KiCad library of their own, a STEP file from a maker) stays under its own license. The import asks for
license and source, keeps them with the part, shows them and writes them on export; where they are missing, the part says "not stated". Fission
180 never fills them in by itself.

### KiCad, for our checks only (electronics)

Not in Fission 180, and nothing of it is copied: tests of the Electronics workspace on a developer's machine
compare our design rule check, netlist and Gerber files with KiCad's. `tools/fission180/ecad/get_kicad.sh` fetches
KiCad's official container image (`kicad/kicad` on Docker Hub) into the ignored cache folder and
`kicad_run.py` starts its `kicad-cli` as a separate program, talking through files.
The real boards the checks use (19 open-source projects and KiCad's demos) are fetched the same way, at a fixed commit,
and never enter the repository; `tools/fission180/ecad/corpus.json` names the source and license of each.

| Software | Version | License | What for |
|---|---|---|---|
| [KiCad](https://gitlab.com/kicad/code/kicad/-/blob/master/LICENSE.README) | 9.0.9, 10.0.9 | GPL-3.0-or-later (its libraries: CC-BY-SA-4.0 with an exception for designs) | the second opinion in our checks; never shipped |
