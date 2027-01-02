# Italian (it): style page

**Address.** Informal "tu", imperative: "Seleziona una faccia", "Fai clic su Estrudi". Never "Lei" or "voi". Use "tuo" only
where it is needed: "i progetti", rather than "i tuoi progetti". Prefer wording without gender ("Accesso eseguito", not "Sei connesso/a").

**Command names.** An action is the short imperative, as in FreeCAD: Estrudi, Taglia, Specchia, Salva. A command named after what it
makes is a noun: Raccordo, Smusso, Foro, Nervatura, Serie circolare. CAM operations are always nouns: Sgrossatura adattiva, Foratura.
No article in a label ("Crea schizzo"), but in sentences and tooltips: "Crea uno schizzo sulla faccia".

**Who acts: two forms.**
- What a command does (tooltip, one-line summary, description of a command or an option): third person, as in FreeCAD, also where the
  English is an imperative: "Add a dimension" = "Aggiunge una quota", "Put two lines on one line" = "Mette due linee su una retta", "See the
  versions" = "Mostra le versioni". Never "Aggiungi", "Dai", "Metti", "Rendi", "Vedi" there; the pronoun goes before the verb: "e lo salva".
- What the person does (steps, hints that begin with "Click ...", advice): imperative with tu: "Fai clic su un bordo", "Usalo per ...".
- "Optionally ...": "Se vuoi, ...". "Fission 180's own": "Solo in Fission 180".

**Capitals.** Only the first word and proper names: "Piano di offset", not "Piano Di Offset". Group titles are in CAPITALS with real
accents: UTILITÀ, never UTILITA'. Likewise "È", never "E'". A command named in a sentence keeps its capital: "Fai clic su Dividi corpo".

**Punctuation and spacing.** No space before : ; ? ! or inside brackets. Quotes are «» without inner spaces. Straight apostrophe, no
space after it: l'asse, un'asta (feminine), un asse (masculine). Ellipsis: three dots, as in the English label.
Decimal comma in everything that is read, examples too: 0,5 mm; 1:2,5; Ra 3,2 (the number fields accept it).
Space before a unit: 25 mm. No space before % and °: 50%, 45°. Accents: perché, più, sì, può, né.

**Quotes round names.** None round commands, fields and options, whose capital letter is enough: "Spunta Crea copia", "Mantieni utensili
è comodo per ...". «» only round a name that reads as part of the sentence («Valori per», «Nessuna parete più sottile di», the fields «Da» and
«A»), round something quoted, and round the name of a thing in the design.

**What the person types** stays exactly as in the English, point and comma included: formulas (Width = 12, wall * 2), lists (D[0..7]; 0, 0; 1, 1),
40 x 30, words to search for in an English library (resistor 0805), thread names (M2.5), code, names of parameters and functions.

**Plurals.** Two forms: 1 = singular, everything else (0 too) = plural: "1 faccia", "0 facce", "5 facce". The adjective and the verb
change as well: "1 faccia selezionata" / "{count} facce selezionate". Invariable: mesh, offset, via, net, pin, unità, serie, sweep, loft, patch.

**Placeholders.** Copy {name}, {count}, %s exactly; their order may change. Put the kind of thing before a name, so that article and adjective agree
with it and not with the unknown name: "Il corpo «{name}» è stato eliminato". Where the kind is unknown use a wording without agreement:
"Impossibile eliminare «{name}»", or "Elemento «{name}» eliminato". Never put "di/a/in/il" directly before a placeholder
("del corpo «{name}»", not "di {name}").
No article before a percentage, which may be 8 or 11: "circa {percent}% del peso", "una parte dell'energia ({percent}%)", not "il {percent}%".

**Names in a design** (Body1, Sketch1, Extrude1) and parameter names stay as they are; they are data, not text.

**Fixed phrases**
- "Could not ...": "Impossibile ..." + infinitive: "Impossibile calcolare il raccordo." Not "Non si è potuto".
- "Pick / Select / Choose a face": "Seleziona una faccia": things in the view or the browser, of any verb. A choice in a list or a dialog
  (type, method, tool, file, option): "Scegli il Tipo", also for "Pick the Type".
- "Type" (in a field, in a text) = "Digita", always; "Scrivi / Scrive" only for write (a file, a note).
- "Click ... to ...": "Fai clic su ... per ...": "Fai clic su un bordo per aggiungerlo." Double click: "Fai doppio clic". Right click: "Fai clic con il tasto destro".
- "Drag ...": "Trascina ...". "Press Enter": "Premi Invio". Keys, as printed
  on an Italian Windows keyboard, also in shortcuts (Maiusc+N, Maiusc+Su): Invio, Esc, Maiusc, Ctrl, Alt, Canc, Tab, Backspace, Barra spaziatrice, Su, Giù. Maiusc+clic.
- "for example", "such as": "ad esempio"; "what": "cosa", not "che cosa"; "around": "attorno a", not "intorno a"; "by itself": "da solo".
- "Clay" (the form being shaped): "forma" ("una forma sferica"), never argilla or creta.
- "Nothing was changed.": "Nessuna modifica apportata."
- "Next: LOADS, to click ...": "Ora: CARICHI, per fare clic ...". "with a live preview": "con anteprima dal vivo".
- "Try a smaller radius.": "Prova con un raggio più piccolo." "Are you sure?": say what happens: "Eliminare il corpo «{name}»?"

**Pairs most easily mixed up**
1. Join = Unisci; Combine = Combina; Merge = Fondi; Stitch = Cuci.
2. Cut = Taglia; Trim = Rifila; Split = Dividi; Break = Spezza (Break Link = Interrompi collegamento); Slice = Seziona.
3. Sketch = Schizzo; Drawing = Disegno; Design (the file) = Progetto; Project (command) = Proietta;
   Project (a folder of designs in the data panel) = Raccolta. Part = Parte, in machining texts Pezzo.
4. Draft = Sformo ("Draft" as a render quality = Bozza); Taper = Rastremazione.
5. Setup (CAM) = Piazzamento; SETUP (Simulation, Plastic, Render) = IMPOSTAZIONE; Settings = Impostazioni; Preferences = Preferenze; Configuration = Configurazione.
6. Joint = Giunto; Junction (nets) = Giunzione; Constraint = Vincolo; Contact = Contatto.
7. Edge = Bordo; Crease = Spigolo vivo; Border (drawing) = Squadratura; Boundary, Contour = Contorno.
8. Stress = Sollecitazione; Voltage = Tensione; Strain = Deformazione; Displacement = Spostamento; Load = Carico; Upload = Carica.
9. Delete = Elimina; Remove = Rimuovi; Cancel, Undo = Annulla; Redo, Revert = Ripristina; Reset = Reimposta; Recover = Recupera. "Cancella" is not Cancel.
10. Boss = Borchia; Emboss = Goffratura; Engrave = Incisione; Rib = Nervatura; Web = Rete di nervature; Pattern = Serie; Array = Matrice.
11. Bore = Fresatura elicoidale; Reaming = Alesatura; Boring = Barenatura; Tapping = Maschiatura; Drilling = Foratura.
12. Flip (a part, to its other side) = Capovolgi; Flip direction, Reverse, Invert = Inverti.
13. Clearance: a gap = Gioco; clearance hole = Foro di passaggio; clearance height = Altezza di sicurezza; between copper = Distanza di isolamento.
14. Workspaces: DESIGN = PROGETTAZIONE, GENERATIVE DESIGN = PROGETTAZIONE GENERATIVA, RENDER = RENDERING, ANIMATION = ANIMAZIONE,
    SIMULATION = SIMULAZIONE, MANUFACTURE = PRODUZIONE, DRAWING = DISEGNO, ELECTRONICS = ELETTRONICA.
    Workspace = Area di lavoro; a workbench of FreeCAD = Ambiente di lavoro.
15. Solve (command) = Risolvi; a solve = Calcolo. Layer: PCB, 3D print = Strato; DXF, DWG, PDF = Layer.
16. Corner: a point to click on a body, a form or a sketch = Vertice; elsewhere Angolo.
17. Pin: a component = Fissa in posizione (Unpin = Libera); a design in a list = Fissa (Non fissare più); a constraint = Incernierato; of a chip = Pin.

**One English word, two translations.** Rows at the end of the csv whose note starts with "context:" say which translation belongs where.
They win over the row without a place.
