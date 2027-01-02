<!-- A copy of docs/fission180/dev/languages-pictures.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Pictures of every screen in every language

`tools/fission180/language_pictures.sh` starts the real program in a language, goes through its main screens (Home, every
ribbon tab of every workspace, the menus, a sketch, the browser, Preferences, about 90 dialogs, a drawing, electronics),
saves a picture of each and **measures** every text in sight: is it wider or higher than its place, and is there a font
for each of its letters. English has to be in the run once: what is cut off in English too is listed apart.

    tools/fission180/language_pictures.sh en,de,fr --jobs 2      # several languages, two at once
    tools/fission180/language_pictures.sh all --jobs 3           # all of them
    tools/fission180/language_pictures.sh xx --screens dialog-solid,ribbon   # only screens with these words in their name
    tools/fission180/language_pictures.sh de --screens all       # also the dialog of every other command (long)
    tools/fission180/language_pictures.sh ja --fonts bare        # a Linux computer without fonts for other scripts
    tools/fission180/language_pictures.sh de --tables            # only the tables and sheets of the last run again

`xx` is the made-up language (every text a third longer), `xr` the same from right to left. Others: `--look light|neon`,
`--window 1366x768`, `--po DIR` (translations in `DIR/<code>/*.po` win over the module's), `--out DIR`, `--freecad DIR`.
The other scripts need `apt-get install fonts-noto-cjk fonts-noto-core`. One language takes about 3 minutes on a free
computer. In the Claude sandbox, give a long run a long time limit (it is stopped without a word otherwise).

What comes out, in `.fission180-cache/language-pictures/` (or `--out`):

- `summary.md`: a line per language.
- `<code>/texts.md`: the tables: cut off (screen, where, text, English, how much is missing, has it a tooltip), cut off in
  English too, characters without a font, texts without a translation (names are in it too), screens that did not open.
- `<code>/<screen>.png` (the same names in every language) and `<code>/sheet-1.png` ... (all of them small).
- `<code>/log.txt`, `<code>/result.json`.

Two rows are about a whole panel: "panel past the window's edge" and "window grew wider"; they name the thing that asks
for the width.

The walk is `Fission180Tests/gui/language_walk.py` (a new dialog: add it to `DIALOGS`), the measuring `text_room.py`.

## When a text has no room

- First a shorter translation: most labels have one.
- A combo box: nothing to do. In a translated window its list is as wide as its longest entry and hovering the box says
  the whole text (`fission180/wide_lists.py`; `tip(box)` gives a box with long English entries the same).
- A scroll area inside a dialog: `wide_lists.whole(area)` keeps it as wide as what is in it.
- A command's dialog may ask for more than the panel's 382 px: the panel grows to the left (`dialog_place.py`).
- No `setFixedWidth` on a thing with words: `setMinimumWidth`, or a width from `fontMetrics()`.

## Fonts

`fission180/language_fonts.py` is the one place. It puts the language's own fonts behind every font name the program
asks for, so Chinese is not drawn with Japanese shapes: on Windows Microsoft YaHei (Chinese), Yu Gothic (Japanese), Malgun
Gothic (Korean), Nirmala UI (Hindi), Segoe UI (Arabic, Russian); on Linux the Noto fonts and the usual others.

On a computer with none of them: Hindi, Arabic and Russian come with a font of ours (`fission180/fonts/`); for Chinese,
Japanese and Korean (5 to 20 MB each) the window stays English for this start and Home says which package to install.

**The 3D view.** Coin's own text (`SoText2`) has one font and puts letter after letter: Chinese came out as other signs,
Arabic backwards. Words we put there go through `fission180/view_words.py`, which has Qt draw them where Coin cannot
(today the results beside the outcomes of a generative study; the other texts of ours are numbers, X, Y, Z). Names people
type are drawn by Qt already: dimension labels of a sketch, the browser, the timeline, the panels in the headset.

**Drawings.** A sheet's lettering is osifont, which has Latin, Greek and Cyrillic letters. The others come from the fonts
above, on the sheet, in its PDF, in a print and in the picture an AI gets; `fission180/sheet_letters.py` is the place.

- The window's PDF: Qt prints the letters itself. For search and copy, an invisible letter lies over each letter that Qt drew
  as an outline (title block, tables, symbols), and a Hindi note says its text in the right order.
- The PDF made without the window (an AI, a script): Qt sets the text, joined and from right to left where it has to be, and
  only the outlines of the letters used go into the PDF, as a small font that says what each letter is. So the text can be
  found and copied, and a sheet with all five scripts is about 50 KB, not 20 MB. A text osifont has all letters of is written
  as before, byte for byte.
- Chinese characters alone do not say whose they are: they get the window language's shapes, else the Chinese ones. Japanese
  letters or Hangul in the same text decide it.
- osifont has about 150 Japanese and Chinese letters of its own, smaller and thinner than the others. The PDF made without the
  window does not use them; on the sheet in the window and in its PDF they still stand between the others.
- TechDraw takes every line of a note as one from left to right. A note that begins in Arabic is therefore kept between two
  invisible signs that turn it (`drawing_core.note_line`; `said_line` takes them off again).
- TechDraw ends a note with a space in the program's own font. Where that has no Hindi, the space was a black square, and Qt
  kept it for the session: `sheet_letters.start` puts our font behind both before the first sheet is drawn.
- Without a font: Hindi and Arabic have ours; Chinese, Japanese and Korean are boxes as before, and the message after the
  export names the text and the package to install.
- A DXF holds the texts, not their shapes. Such a text names a Windows font (`DXF_FONTS` in `drawing_core.py`), as AutoCAD's
  own stroke font has Latin letters only.
- A table's column counts a Chinese, Japanese or Korean letter as two (`drawing_core.letter_count`), and a long note of theirs
  breaks between any two letters.

Checks: `test_sheet_letters.py`, `test_sheet_letters_freecad.py` (also on a computer with hardly any font), the scenario
`drawing_pdf_scripts`. To look at it: `pdftoppm -r 90 -png file.pdf page`.
