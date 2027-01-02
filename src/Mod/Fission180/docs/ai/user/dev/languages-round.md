<!-- A copy of docs/fission180/dev/languages-round.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# A round of translating

New texts (a new command, a changed sentence) are shown in English until somebody translates them. This is how a round is done, with
AI helpers; 2026-12-31 it was 25,700 texts in 12 languages, 2027-01-01 the 30 texts of beta 8 in a few minutes.

1. `python3 tools/fission180/languages.py check`, then `lost`: both clean.
2. `languages.py update`: the new texts into every language's files, the gone ones out. **A sentence whose English was only mended
   is a new text and loses its translations**: write the changed ones into a list and run `languages.py carry FILE.json` before
   `update` (the form is in the first lines of `languages_files.py`), then give them to the checker.
3. `languages.py hand-out DIR CODE --words 9000` for every language: numbered lines, a part is one helper's work.
4. One helper translates a part (the first brief below), another one checks it (the second). Small rounds: one pair does two or three
   languages. All languages get the same parts, so a remark about line 12 counts for all.
5. `languages.py take-in CODE DIR`, then `stats`, `lint` and `test_languages.py`. What `take-in` refuses as "not translated" is a
   product code most of the time (Mach3, M3 x 10).
6. The same English said in two ways in one language: `lint` names the glossary words; a long round needs an editor per language at
   the end who reads all parts for one voice (about 440 glossary rows came from that).
7. `tools/fission180/language_pictures.sh` ([languages-pictures.md](languages-pictures.md)): what is cut off now?

`unshown` (a list of what came to the screen without a translation) is in [languages.md](../languages.md), "The tools".

## Brief: translate

Fission 180 is a CAD program that works like Autodesk Fusion.
You are a professional technical translator and a native speaker who uses CAD programs daily. What you write is what people see on the screen.

Read first (and look into the finished .out files of the lower numbers of your language with grep, whenever a command, option or label has no row in the glossary: the same English gets the same words): src/Mod/Fission180/languages/glossary/<L>.md (style: form of address, punctuation, plurals) and <L>.csv
(the terms: use EXACTLY these for commands and trade words, everywhere; rows whose note begins with "context:" say which word where).

Your files: <DIR>/<L>/<NN>.txt , written by you as <DIR>/<L>/<NN>.out . Each line of the .txt: `number<TAB>English`; lines with ## say which part
of the program the next ones come from (tips/ = help pictures' texts, *_ui.py = dialogs, *_core.py = messages).
The .out has one line for each: `number<TAB>translation`. Every number, in the same order. Nothing else in the file.

Rules
- Translate the meaning as a native writes it in a program, not word by word; short where the English is short (buttons, labels: they have little room).
- {name} and the like are filled in by the program: keep each exactly as written, never translated, put where your grammar wants it; you do not know its gender,
  case or number, so build the sentence so that it does not matter ({body} is a body's name, {n} a number, {error} another whole sentence).
- A line with ` || ` is one text for one thing and for many: write as many forms as your language has (style page: Spanish, German, Italian, French, Portuguese, Hindi 2;
  Russian 3; Arabic 6 (zero, one, two, few, many, other); Chinese, Japanese, Korean, Indonesian 1), separated by ` || `.
- `\n` is a new line, `\t` a tab: keep them. Keep <b>, <br> and other <tags>, `;;` and `(*.step)` in file lists, %, units, file formats,
  product names (Fission 180, Fusion, FreeCAD, Claude), code words, material codes and part numbers. A space at the beginning or end of the English stays.
- Key names: as your style page <L>.md says (Italian Maiusc/Invio/Canc ...); where it says nothing, Ctrl, Shift, Esc, Enter stay.
- A line of words for the search ("print, paper", "exploded view, take apart") : the words a person of your language would type, with ASCII commas.
- Names of commands and options inside a sentence are the same words as on the button (glossary; else translate the same way each time). Menus: SOLID > CREATE in your words too.
- A name such as Body1, Sketch1, Extrude1 stays English (it is in the design's file). So does the word you must TYPE (function names, parameters).
- If a text is plainly no text for people (a code, a key), give it back unchanged.
- Write everything yourself; no online service, no script that translates.

Scratch files only in <DIR>/<L>/scratch-<NN>/ (many people work on this machine at once).
How: read the .txt whole, then write the .out in pieces (Write tool for the first, `cat >> ... <<'EOF'` for the next ones, about 250 lines at a time). When you are done run
`python3 tools/fission180/languages.py look <DIR>/<L>/<NN>.txt` and mend what it lists (a complaint may be wrong when the text is fine: say so).
Then read your own work once over for terms and typing mistakes. Touch no other files; no commit, no push.
Final message, at most 50 words: lines done, and English texts that are unclear or wrong (number and why).

## Brief: check

Another translator turned <DIR>/<L>/<NN>.txt (English) into <DIR>/<L>/<NN>.out. Read <DIR>/BRIEF.md (the rules it had to follow), then
src/Mod/Fission180/languages/glossary/<L>.md and <L>.csv, then both files side by side, EVERY line. You are a critical native speaker and an engineer.
Correct in the .out directly:
- a wrong or changed meaning, a line that slid by one number, something left out;
- a term that is not the glossary's (rows with "context:" for the place), the same command called two ways, a command named otherwise than on its button;
- grammar around {places}, plural forms, form of address, punctuation and spacing of the style page, spelling, stiff word-by-word sentences a native would not write;
- labels much longer than the English where a shorter word exists.
Leave alone what is right and merely another taste. For corrections use a small Python script that replaces lines by their number (keep every other line as it is).
Then run `python3 tools/fission180/languages.py look <DIR>/<L>/<NN>.txt` until nothing real is listed.
If the glossary itself is wrong or two texts fight over one term, say so. Touch no other files; no commit, no push.
Final message, at most 40 words: how many lines you corrected, the kinds of mistakes, glossary problems.
