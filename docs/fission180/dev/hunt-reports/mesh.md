# Mesh hunt (2026-12-21): findings so far (stopped early, handed over)

No fixes committed yet: this session only probed. Every item below was reproduced in real
FreeCAD 1.1.4 without a window (scripts calling `fission180.insert` / `fission180.mesh`
directly). Each needs a failing check first, then the fix (`Fission180Tests/headless/mesh_hunt_check.py`
style).

## Bugs seen (not fixed)

1. **NaN / infinite points in a file are taken in silently.** A binary STL with one NaN
   coordinate reads fine (`insert.read_mesh`; the box even ignores the NaN), and an Inf one gives
   a box of `inf`. Later Repair > Rebuild, Remesh (Adaptive and Uniform) fail with
   `ValueError: cannot convert float NaN to integer`. Fix idea: in `read_mesh`, drop the triangles
   with a non-finite corner and say how many; refuse when none are left.
2. **A cut-short binary STL is refused as "The file holds no triangles."** Header says 1000
   triangles, the file holds 1 (an interrupted download). FreeCAD reads nothing. Fix idea: read
   the complete triangles that are there and say the file is cut short (or at least say that
   instead of "no triangles").
3. **Repair (Stitch and Remove, Wrap) of a body of only empty triangles raises a raw
   `FreeCADError: vector::_M_default_append`** (one zero-area triangle). Close Holes and Rebuild
   refuse cleanly. Fix idea: after `fixDegenerations` / `removeNonManifolds`, stop with the usual
   "Nothing is left after ..." MeshError when the mesh is empty. Also: such a file inserts as a
   zero-size body; Insert could refuse "no triangles with any area".
4. **Plane Cut of an inside-out closed body gives a half-flipped result.** 10 mm cube with its
   normals flipped, cut at z = 0.5 (Trim): the result is "solid" but its signed volume reads
   -366.7 instead of +/-550 (the cap faces out, the rest faces in). Fix idea: cut an outward copy
   (`_orient_outward`) and, if the input was inside out, flip the pieces back afterwards.

## Slow on a 1,001,112-face sphere (Mesh.createSphere(10, 708))

read 0.4 s, analyze 2.3 s, Repair Close Holes **12 s** and Stitch and Remove **21 s on an
already clean closed mesh**, Plane Cut 6.9 s, Smooth 5.6 s, Reduce (proportion) 1.6 s.
Profile of Repair (cProfile):
- `mesh.volume_and_area`: `hasattr(mesh, "Topology")` builds the whole Topology just to test
  for it (1.8-3.2 s per Repair), then Topology is read again. Use `hasattr(type(mesh), ...)`.
- `_fill_holes` runs `core.boundary_loops` in pure Python (2.8 s) even when `mesh.isSolid()`
  (0.5 s) already says there are no holes.
- `core.weld_open_edges` (2.5 s) runs on a mesh with no open edges.
- `signed_volume` is called 4 times per Repair (each ~1.5 s): reuse it.

## Checked and fine

Empty / header-only / truncated ASCII STL, OBJ with bad indices and a non-zip 3MF are refused
with clear text; OBJ quads and negative indices read; `.STL` in capitals reads; a 3MF in inches
is told as Inch. Repair turns an inside-out cube outward (all types); Convert Mesh (Prismatic,
Faceted, Organic) of an inside-out cube, a body 1,000 m from the origin and a 1 um sphere gives
valid solids with the right volume; Plane Cut Split Body of a cube, of a far body and of a tiny
sphere is right; open / one-triangle bodies are refused by Shell and Convert with plain text.

## Not yet looked at

The GUI (Insert Mesh dialog, browser/timeline of mesh bodies, undo/redo, Esc mid-way), Combine,
Convert of noisy scans, section analysis on meshes, export, performance of Convert / Remesh on
1M faces.

## CHANGELOG lines (when fixed)

- (none yet)
