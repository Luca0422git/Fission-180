# German (de): style page

Glossary: `de.csv`. Its words come first; this page says how to build sentences with them.

**Address.** Formal and without a name for the person. Instructions stand in the infinitive, as in most German CAD programs: "Fläche auswählen." Where a sentence needs a person, use "Sie", "Ihr" (capital): "Möchten Sie die Änderungen speichern?" Never "du", and "Bitte" only where the English has "please".

**Command names.** What does something is an infinitive, its object in front: "Fläche teilen", "Netz einfügen", "Extrudieren". What is named after its result is a noun: "Verrundung", "Fase", "Bohrung", "Austragung". Follow `de.csv`. The same English word can stand there several times: the rows whose note starts with "context:" say which German word belongs to which place. Never the imperative ("Teile", "Teilen Sie"). Variants of a sketch tool stand in brackets: "Kreis (3 Punkte)".

**Capitals.** German rules, not English title case: nouns are capital, the first word of a label is capital, the rest small: "Nur sichtbare Kanten", not "Nur Sichtbare Kanten". Group titles in CAPITALS stay so and stay short; ß becomes SS: BEMASSUNGEN.

**Compounds.** Join German nouns: "Biegeradius". Use a hyphen with abbreviations, numbers and foreign words: "3D-Druck", "STEP-Datei", "KI-Chat". The name Fission 180 is never changed or hyphenated: "Diagnose für Fission 180".

**Punctuation.** Quotes „so“, inside them ‚so‘. No space before : ; ? !. A space before % and units: "50 %", "10 mm"; none before the ° of an angle: "45°", but "20 °C". Decimal comma, dot or thin space for thousands: "1.234,5 mm". In a list of numbers separate with a semicolon: "1,5; 2,0". Range: "2–5 mm". A dash is " – ", in a sentence and in a label: "Spiegeln – intern". Keep "..." at the end of a label as in the English, with no space before it. No comma before "und" in a plain list; a comma before "dass", "wenn", "um ... zu".

**Plurals.** Two forms, one and other (0 takes the other): "1 Fläche", "3 Flächen", "0 Flächen". Many words do not change: "1 Körper, 3 Körper", "1 Fehler, 3 Fehler", "1 Parameter, 3 Parameter"; the verb still does: "1 Körper wurde", "3 Körper wurden". Write both forms out, never "Fläche(n)".

**Placeholders.** Copy {name}, {count} exactly; they may move in the sentence. The gender and case of what comes in are unknown, so put the kind of thing in front and the name in quotes: "Der Körper „{name}“ wurde gelöscht." If the kind is unknown too: "„{name}“ wurde gelöscht." Never build "der {name}", "des {name}s" or "im {name}". Free of case: "Datei: {path}", "Abstand: {value}". A command name as a placeholder: "Der Befehl „{command}“ ...".

**Names in a design** (Body1, Sketch1, parameter names such as d12), file formats, G-code, units, keys in code, script and AI tool names stay as they are.

**Voice of descriptions.** The one line that sums a command up is an infinitive: "Eine Fläche teilen." The longer text that says what it does is the third person without a subject: "Teilt eine Fläche entlang einer Linie." Steps are infinitives: "Auf eine Fläche klicken." "Use it for ..." is "Geeignet für ..." or "Geeignet, um ... zu ...". "Sie" only where a person is really needed.

**Click, choose, type.** Click = "auf ... klicken". Pick geometry, or a row of a list = "auswählen"; choose an option = "wählen". Type = "eingeben", never "tippen"; "click or type: Length, Tab, Angle, Enter" is "klicken oder eingeben: Länge, Tab, Winkel, Eingabetaste". Tick a named option = "„Vorschau“ aktivieren", untick = "deaktivieren"; tick an entry of a list = "anhaken", untick = "das Häkchen entfernen". An option whose own name ends in "aktivieren" is "eingeschaltet". A right click with a path: "Rechtsklick auf die Studie > „Studie klonen“"; inside a sentence "mit der rechten Maustaste auf ... klicken". Level and upright are "horizontal" and "vertikal".

**Quotes round names.** Every button, command, option, tab, field and choice named in a sentence stands in „…“, „OK“ and „Abbrechen“ too: "Auf „OK“ klicken." Its shortcut follows the name: "Auf „Drucken“ (Strg+P) klicken." A field that is an ordinary word may stand without quotes, with its article: "Den Abstand eingeben." No quotes round workspaces, tabs and groups in CAPITALS and in a path that starts with one: NETZ > ERSTELLEN > Netzschnittskizze erstellen.

**Keys** are what a German keyboard says: Strg, Umschalt, Alt, Entf, Esc, Pos1, Ende, die Eingabetaste, die Rücktaste, die Leertaste, die Pfeiltasten. "Strg+Z", "Strg+Klick", "Umschalt+Pfeil nach oben", "die Eingabetaste drücken". Never Ctrl, Shift, Del, Enter, Backspace.

**What the person must type** stays exactly as in the English, dots and commas included: a table ("0, 0; 1, 1; 2, 0"), a formula ("Thickness / 2"), a function, a parameter, a search word ("m3 cap screw"), a net (GND). So do names the program gives in English ("Mesh Section"). Numbers that are only read get the decimal comma: "0,1 Zoll".

**Set phrases**

| English | German |
|---|---|
| Pick a face | Fläche auswählen |
| Click a face to extrude it. | Auf eine Fläche klicken, um sie zu extrudieren. |
| Click ... to ... | Auf ... klicken, um ... zu ... |
| Could not open the file. | Die Datei konnte nicht geöffnet werden. |
| The fillet could not be computed. | Die Verrundung konnte nicht berechnet werden. |
| Nothing was changed. | Es wurde nichts geändert. |
| Try a smaller radius. | Einen kleineren Radius versuchen. |
| Delete {count} bodies? | {count} Körper löschen? |

**Ten pairs that get mixed up**

1. Join *Vereinigen* / Combine *Kombinieren* (also Merge *Zusammenführen*, Stitch *Heften*)
2. Joint *Verbindung* / Join *Vereinigen*; the group CONNECT *VERBINDEN*
3. Cut *Ausschneiden* / Trim *Trimmen* (also Split *Teilen*, Break *Aufbrechen*, Slice *Aufschneiden*)
4. Sketch *Skizze* / Drawing *Zeichnung*
5. Constraint: sketch *Abhängigkeit* / simulation *Randbedingung*
6. Setup *Aufspannung* / Settings *Einstellungen* (Preferences *Voreinstellungen*)
7. Revolve *Rotieren* / Rotate *Drehen*
8. Slot *Langloch* / Groove *Nut*
9. Vertex *Eckpunkt* / Node *Knoten* (also Midpoint *Mittelpunkt*, Center *Zentrum*)
10. Delete *Löschen* / Remove *Entfernen* (also Edit *Bearbeiten*, Modify *Ändern*)
