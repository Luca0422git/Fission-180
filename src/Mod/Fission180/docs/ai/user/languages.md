<!-- A copy of docs/fission180/languages.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Fission 180 in your language

Fission 180 is written in English and speaks 12 more languages: Spanish, Portuguese (Brazil), French, German, Italian,
Simplified Chinese, Japanese, Korean, Russian, Hindi, Indonesian and Arabic. You choose one in **Preferences > General >
User Language**; it takes effect at the next start.

An AI made these translations. They follow a word list for each language and a second look went over them, but nobody who grew
up with the language has read them all. So some sentences will be stiff, and a few will be wrong. **You can put them right, and
you do not need to know how to code.** One corrected word helps.

Your designs do not depend on the language. A design made in German opens in Japanese, and the names in it (Body1,
Sketch1, your own names) stay as they are.

## Correct a translation on GitHub

You need a free GitHub account and a browser, nothing else.

1. Open the folder
   [src/Mod/Fission180/languages](../../src/Mod/Fission180/languages) and in it the folder of your language: `de` is German,
   `es` Spanish, `pt-BR` Portuguese, `zh-CN` Chinese, `ja` Japanese, and so on.
2. Find the text. The files have names such as `sketch.po`, `drawing.po` or `files.po`, after the part of the program. If you
   do not know which one it is, type the wrong words into GitHub's search box at the top of the page.
3. Open the file and click the **pencil** at its top right. If the file is too big for GitHub's page, use Poedit instead (below).
4. Change the line that begins with `msgstr`. That is the only kind of line you change:

   ```
   #: fission180/fillet_ui.py
   msgid "Pick an edge of {body}."
   msgstr "Eine Kante von {body} auswählen."
   ```

   `msgid` is the English. The program finds the translation by it, so it must stay letter by letter. `msgstr` is what people
   see. The line with `#:` says where in the program the text comes from.
5. Click **Commit changes**, write a few words about what you changed, and click **Propose changes**, then **Create pull
   request**. We look at it and take it in. It comes with the next update.

If all of this is too much, tell us in an [issue](https://github.com/Luca0422git/Fission-180/issues): the language, the words
that are wrong, and what they should be.

### What to leave as it is

| You see | What it is | What you do |
|---|---|---|
| `{body}`, `{count}`, `{file}` | The program puts a name or a number there | Keep it, spelled the same. It may stand anywhere in your sentence. |
| `<b>` ... `</b>`, `<br>` | Bold, a new line | Keep them, round the right words |
| `\n` | A new line | Keep as many as the English has |
| `\"` | A quotation mark inside the text | Keep the `\` in front of it, or use your language's own marks: „so“, «so» |
| `&` in a menu, as in `&File` | The letter after it opens the menu with the Alt key | Keep one `&`, in front of any letter of your word |
| `;;` and `(*.step)` | The list of file types in a file window | Keep them |
| A space at the beginning or the end | Something else follows there | Keep it |

Names of keys (Ctrl, Shift), units (mm), file formats (STEP) and the name Fission 180 stay too, unless your language has its own
name for a key.

### One and many

A text that counts something has several `msgstr` lines, as many as your language needs. German has two, Russian three, Arabic
six, Japanese one:

```
msgid "{n} face"
msgid_plural "{n} faces"
msgstr[0] "{n} Fläche"
msgstr[1] "{n} Flächen"
```

The line near the top of the file that begins with `Plural-Forms` says which number takes which. Fill in all of them.

## With Poedit

[Poedit](https://poedit.net) is a free program for these files. It shows the English and the translation side by side and warns
when a `{place}` got lost, which is nicer than the browser when you want to correct more than a line or two.

Download the `.po` file from GitHub (open it, then the download button), open it in Poedit, correct it and save. Then try it on
your own computer (next section), and give it to us: on GitHub, in your language's folder, **Add file > Upload files**.

## Try it, or keep it to yourself

Fission 180 also looks for translations in your own settings folder, and yours win over the ones that come with the program.

1. Make the folder for your language, for German:
   - Windows: `%APPDATA%\Fission180\languages\de` (type `%APPDATA%\Fission180` into the address bar of a folder window)
   - Linux: `~/.local/share/Fission180/languages/de`
2. Put your `.po` file in it. It can be a whole file or a small one with only the texts you changed; the name does not matter as
   long as it ends with `.po`.
3. Start Fission 180 again.

To go back, take the file out of the folder and start again. An update of Fission 180 does not touch this folder.

Nothing can break: a text that the program cannot use is shown in English.

## "I grew up with this language and have checked it"

As long as no native speaker has read a language, Preferences and Help > About say so: *translated by AI, not yet checked by a
native speaker*. Every file has its own note about this, near its top:

```
"X-Translation-State: translated by AI, not yet checked by a native speaker\n"
```

When you have read **a whole file** and put right what was wrong, write that there, with your name or a nickname if you like. Keep
the quotation marks and the `\n`:

```
"X-Translation-State: checked by Ana, native speaker\n"
```

The words in the program go away when every file of the language has such a line. Updates of the files keep it.

## The word list

Each language has a list of the words that must be the same everywhere, such as what a fillet or a sketch is called:
[languages/glossary](../../src/Mod/Fission180/languages/glossary). `de.csv` is the list for German (it opens as a table), and
`de.md` says how sentences are built: how people are spoken to, which quotation marks, how numbers are written.

If a word in the list is wrong, that is the most useful correction of all. Change it there, or open an issue: the word usually
stands in hundreds of texts, and we change all of them.

## Numbers

In every language `2,5` and `2.5` are both two and a half, in every box; digits typed on an Arabic, Hindi or Japanese keyboard are
read too. `1,000` is refused with the question which of the two it is. What the program shows, saves and exports has a point, western
digits and no comma between thousands, so it can be typed again. The rule is in `typed_number.py`, the boxes of FreeCAD and Qt get it
from `number_signs.py`, and `test_typed_numbers.py` fails for a new box that reads numbers by itself. A big count in a sentence:
`typed_number.counted(n)`.

## A new language

Open an [issue](https://github.com/Luca0422git/Fission-180/issues) and say which one, and whether you would read the
translation when it is there. A language needs, in this order:

1. its line in `LANGUAGES` and its plural rule in `PLURALS` in
   [i18n.py](../../src/Mod/Fission180/fission180/i18n.py), and FreeCAD's name for it in `language_choice.py`;
2. its word list and its style page in `languages/glossary/`;
3. `python3 tools/fission180/languages.py update <code>`, which makes its files with every text still empty;
4. the translations. A text that is still empty is shown in English, so a language can grow bit by bit.

---

# For developers

## Writing a text

Everything a person reads goes through one of these ([i18n.py](../../src/Mod/Fission180/fission180/i18n.py)):

```python
from .i18n import known_text, tfmt, tjoin, tr, trn

tr("Pick a face of {body}.", body=name)              # a whole sentence, with named places
trn("{n} face picked", "{n} faces picked", n)         # one or many of something
tfmt("<b>{title}</b>: {value}", title=text, value=v)  # texts put together, no words of its own
tjoin(", ", names)                                    # ", ".join(names)
known_text(status)                                    # an English text read back from a design
```

What they give back **is the English text**: it compares, sorts and is saved as English, in every language. The translation travels
along, and Qt's own methods (`setText`, `addItem`, `drawText` ...) show it. `combo.currentText() == "Join"` is true in German
too. For a place that is not Qt's (a report, a model's `data()`), `shown(text)` gives the translation. In English all of them
give plain strings.

- **The text itself stands in `tr()`**, never a variable: the tools read the source to find the texts.
- **Whole sentences.** No "s" added, no `"Pick " + what`, no word put in by its grammar (`"thicker" if up else "thinner"`): write
  both sentences. The order of words is another one in every language.
- **Places have names a translator understands**: `{file}`, `{radius}`, not `{value}` or `{x1}`.
- **Counted things use `trn()`**, also when English would not need it: Russian has three forms, Arabic six.
- **The translation must not get lost on the way.** `"%s: %s" % (tr("A"), b)`, `f"{tr('A')}"`, `", ".join(...)` and `.format()` make a
  plain English string: use `tfmt()` and `tjoin()`. `"<b>%s</b>" % text` with one value, `+`, `.strip()`, `.replace()` are fine.
- **One word, two meanings:** `tr("Open", about="state: not closed")`. The same meaning has the same `about` everywhere.
- **Names in the design stay English** (`Label`, property names), and so do log lines and what an AI model is told.

Not a text for people, though it looks like one? `# no-tr` at the end of the line, or `# no-tr: begin` and `# no-tr: end` round
a block. English is what is wanted where a translation would get lost? `# stays-english`.

## The tools

```
python3 tools/fission180/languages.py check [FILES]     texts nobody marked, and marks that cannot work
python3 tools/fission180/languages.py lost [FILES]      translations that get lost on their way to the window
python3 tools/fission180/languages.py maybe FILES       single words that may be texts too: look yourself
python3 tools/fission180/languages.py update [CODES]    the new texts into every language's files, the gone ones out
python3 tools/fission180/languages.py lint [CODES]      mistakes in the translations
python3 tools/fission180/languages.py stats             how much of each language is there
```

After adding or changing a text: `check` and `lost`, then `update`. The unit test `test_languages.py` holds the program to them and
says in one sentence what to do.

To see a text's way to the window without knowing a language, start with `FISSION180_LANGUAGE=xx`: every translated text is in
brackets and longer, so what nobody marked, what was glued together and what is cut off is seen at once. `xr` is the same from
right to left. `FISSION180_LANGUAGE=de` starts in German once.

The program's tests read English in every language, so each of them can run in any:
`tools/fission180/run_tests.sh --language xx --scenario NAME`. What passes in English must pass in it. With
`FISSION180_UNSHOWN=/path/list.txt` in front, the texts that came to the screen without a translation are added to that file,
each with its place in the code (names a person gave are left out).

### From right to left

In Arabic the whole window runs from right to left. Qt turns layouts, menus and lists round by itself; `mirror.py` does the rest.
Code that says where something is (a fixed x, a part a widget paints itself, the place a menu opens at, the left dock) goes through
it: `mirror.rect`, `point`, `across`, `side`, `below`. In English these give back what they were handed. Margins
(`setContentsMargins`) and style sheets with a left and a right side need nothing: write them as for English.

What has to stay from left to right says so with `mirror.keep(widget)`: a graph, a drawing, a program's text, a ruler with times.
The 3D view, the ViewCube and the value boxes at an arrow are never turned round.

Numbers with a unit, keys, names and paths inside an Arabic sentence keep their order by invisible signs that `i18n_bidi.py` puts in
on the way to the screen. Translators do not type any, and the English of a text never has them.

## The files

`src/Mod/Fission180/languages/<code>/<area>.po`. The area (`sketch`, `drawing`, `electronics` ...) comes from the program file a text
stands in; `tools/fission180/languages.json` has the rules, and the program files without texts for people. A round of
translating: `languages.py hand-out DIR CODE` writes what is missing as numbered lines, `look` checks the answers, `take-in` puts
them into the `.po` files ([languages_files.py](../../tools/fission180/languages_files.py)). All its steps, and what the translator and the
checker are told: [dev/languages-round.md](dev/languages-round.md).

Texts outside the window have their own files, each with every language in it (unit tests hold them to that): the Windows installer
(`package/WindowsInstaller/lang/*.nsh`), the Linux menu entry, software centre and file type (`src/XDGData/org.fission180.Fission180.*`).
The update script (`install_update.ps1`) gets the words of its one message box from the window that starts it
(`update_core.failure_texts`). English only: what goes into logs, the program for the command line, and the start screen of the
Android app on a phone (a test bench; the headset never shows it).
