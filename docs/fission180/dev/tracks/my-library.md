# My Library: one library for mechanical and electronic parts

Luca, 2026-12-23: "there should be a universal 'my library'. For both electronics and mechanical components. like imports from
mcmastercar and stuff". Branch `next/electronics`. This is the contract between the two halves; keep to it, change it here first.

## What the person gets

- One place, **My Library**, in every design and every workspace: search, categories, a picture of each part, `Insert`.
- **In:** a STEP or IGES file from a supplier (McMaster-Carr, MISUMI, TraceParts ...), a component of the design in front ("Add to My
  Library"), a KiCad or EAGLE part, a zip as part websites hand it out, a part made in the Library editor.
- **Out:** a mechanical part goes into a design as a component, then Move, as Insert Component does. An electronic part goes on the
  schematic's pointer. In a design without electronics, an electronic part with a 3D model can go in as a component with that model.
- A design keeps its own copy: it opens on a computer that does not have My Library.

## Where it lies

    <the user's Fission 180 folder>/My Library/        the place can be changed (another folder, a NAS)
        Mechanical/<Category>/<Name>.FCStd             an ordinary Fission 180 design with one component
        Electronics/<Name>.kicad_sym  <Name>.pretty/  <Name>.3dshapes/    ordinary KiCad files

No format of our own: every part can be opened, copied and mailed without Fission 180's library. The index (names, words, pictures) is a cache in
the program's cache folder; it can be deleted and is made again. Two computers may share the folder: write to a new file
beside, then rename; never lock.

## What is known about a part

`name, category, words, supplier, number, link, license, source, added`. Mechanical: in the design's own document properties (`Meta`).
Electronic: the KiCad fields that `ecad/lib_ops.py` writes already. Unknown stays empty ("not stated"); nothing is filled in by guessing.

## Rules

- Fission 180 downloads nothing from a supplier's website and does not read it: the person downloads there, in their own browser
  (`hardware_catalog.py`). What they download is for their own use under the supplier's terms: it goes into their folder, never into Fission 180
  or the repository. Tests use files made by ourselves.
- Files from outside are data: sizes limited, no path outside the folder, nothing executed.
- Only My Library is written to; further libraries (an installed KiCad's, a team's folder) are read only.
- Built-in Hardware and the built-in electronic parts are found by the same search, marked as Fission 180's own.

## The halves

| Who | Files | What |
|---|---|---|
| Common + mechanical | `my_library_core.py` (no Qt, no FreeCAD: folder, index, search, facts), `my_library.py` (FreeCAD: add, insert), `my_library_ui.py` (the window, INSERT > My Library, "Keep in My Library" in Insert Catalogue Part, "Add to My Library" in the browser's menu), the Data Panel's place | everything both sides need, with a list `PROVIDERS` |
| Electronics | `electronics_my_library.py`, the Library Manager | a provider: `search(words, category) -> [Entry]`, `picture(entry, size)`, `insert(entry, doc)`, `add_files(paths) -> report`; the schematic's Place panel searches My Library too |

`Entry(key, name, category, kind="mechanical"|"electronic", words, supplier, number, license, source, origin, path)`.
AI tool, one undo step for each insert, save and reopen, docs, unit and headless tests, a window scenario with pictures, no timed clicks.
