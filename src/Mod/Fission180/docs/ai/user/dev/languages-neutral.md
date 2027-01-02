<!-- A copy of docs/fission180/dev/languages-neutral.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# A design is the same file in every language

What a person saves, exports or scripts must not depend on the language of the window: a design made in German opens and
rebuilds in Japanese, a script runs everywhere, and an AI app finds the same tools.

## How it is held

- **Our own texts.** `tr("Join")` gives a string that IS the English and carries the translation along (`i18n.py`). What is
  written to a property, a label, a file, JSON, a key or a log is therefore English by itself. Only the places that draw on
  the screen ask for the translation, and Qt's methods that give a text back give the English (`i18n_qt.py`).
- **FreeCAD's own names.** In a German window FreeCAD calls a new design "Unbenannt", a plane "XY-Ebene", a drawing view
  "Vorne", and writes the names of the unit systems into each design. `i18n_freecad.py` answers for those words, and no
  others, with the English. They are asked again when FreeCAD loads more translations (a new design, TechDraw).
  A new FreeCAD version: look for `tr(` and `translate(` in `src/App`, `src/Mod/*/App` and the makers of TechDraw, Draft and
  Assembly objects, and add what ends up in a design to `WORDS`.
- **Unit systems go by their place in the list**, never by name (`design_units.same_units`).
- **Numbers.** With FreeCAD's "use local number format" a `Quantity.UserString` says "12,50 mm". An AI, a file and another
  design get `design_units.neutral_text(quantity)` or `str(quantity)`.
- **Dates in files**: no `strftime("%a %b")`, it follows the computer's language; `time.asctime` does not.
- **Labels are never used to recognise something**: FreeCAD's origin planes by `Role`, a step by its type and properties.

Rule for new code: `shown(...)` is for the screen only. Never put it into a property, a key or a file that is read again.

## What is meant to be in the window's language

What people read on paper or beside the machine: the setup sheet (also when an AI makes it), the simulation report and its
comparison table, the README of Export Everything. The program reads none of them again. What is part of a
drawing (title block, parts list headings) is part of the design: English in every language, and a person can change it.

## What proves it

| Check | What it compares |
|---|---|
| `Fission180Tests/headless/languages_check.py` (`run_tests.sh --only headless`) | The golden models that have every kind of step, and one part made, drawn, milled and exported by the AI tools, in English, the pseudo language, German (on a German computer) and Arabic. Then each design opened, rebuilt, changed and saved by a program in another language. Same `Document.xml`, volumes, answers, STEP, IGES, SAT, STL, 3MF, OBJ, USD, DXF, CSV and G-code. |
| `run_gui_languages` in `run_tests.sh` (`--only gui-base`) | The same real clicks and the same AI calls in two windows: all English, and our texts pseudo with FreeCAD in German, numbers with a comma. Same designs and files. |
| `Fission180Tests/unit/test_languages_neutral.py` | AI tools' names, parameters, descriptions and help, the words of CODE programs; no `shown()` into a property; the file of FreeCAD's names. |

`run_tests.sh --only languages` runs the first two. `Fission180Tests/saved_design.py` compares the files. It leaves out what
no two savings share: dates, ids, the numbers of what is in a sketch (they count the previews), the order of a STEP file's
colours, and the order OpenCASCADE gives faces in (volumes and counts are compared instead). A difference? First compare two
runs in English: if those differ too, it is not the language.

To compare any other scenario: run it with `FISSION180_LANGUAGE=en FISSION180_KEEP_DESIGNS=/folder/en`, again with `xx`, then
`python3 Fission180Tests/saved_design.py /folder/xx /folder/en`.
