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

None yet. A track that brings one adds a row here: name, version, license with a link to its text, who checked it and
when, how it is used, how big it is, and on which systems it is there.
