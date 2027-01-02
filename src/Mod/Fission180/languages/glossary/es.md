# Style page: Spanish (es), neutral for Spain and Latin America

**Address.** Formal: usted, never tú, vosotros or vos. Instructions are formal imperatives: "Seleccione una cara." Say "usted" itself only when needed.
**Neutral words.** archivo, equipo (computer), hacer clic, video, ratón, añadir, pantalla. Avoid ordenador / computadora, coger, fichero, pinchar, vale.
**Commands, menus, buttons.** Infinitive for actions: Extruir, Barrer, Combinar, Editar cota. A noun where the command is named after the thing it makes or shows: Caja, Rosca, Revolución, Redondeo, Chaflán, Panel de datos. Never an imperative on a button.
**In a sentence** a command keeps its exact name and capital, no quotes: "Use Extruir para dar altura al perfil." The ordinary verb is conjugated: "Se extruyó el perfil."
**Voice.** Three forms, by the job of the text, whatever verb form the English has:
- What a command, button or option does, in one sentence (tooltip, command summary, menu description): infinitive. "Rounds sharp edges." = "Redondear aristas vivas." If the English has no command verb (a noun phrase, a question, a condition), keep it so.
- The longer text of details about a command: third person. "Rounds the edges you click..." = "Redondea las aristas en las que haga clic..."
- Steps, tips and messages that tell the person what to do: formal imperative. "Haga clic en Aceptar."
Follow the English for the final period.
**Capitals.** Only the first word and proper names: "Nuevo cuerpo", not "Nuevo Cuerpo". Ribbon groups all in capitals WITH accents: SÓLIDO, GEOMETRÍA. Months, days and languages in small letters.
**Punctuation.** Opening ¿ and ¡ always: "¿Guardar los cambios?" Quotes: see below. No space before : ; ? !. After a colon a small letter. Three dots as in the English (... or …). No comma before "y" in a list.
**Quotes «...»** go round 1. a check box ("Marque «Conservar cuerpo»"), 2. a name filled in by a {place}, 3. a button or option whose name is a phrase that would run into the sentence ("«Valores para» da a cada línea su ángulo"). In a sentence 2. holds for nets, layers and files too: "la red «{net}»", "la capa «{layer}»"; no quotes where the name stands as a title or before a colon ("{net}: ...", "Informe: {file}") and round part references (R1, U2). No quotes round commands, tabs, fields, one-word buttons and choices of a list; the capital shows the name: "Elija Recta o Redondeada", "Haga clic en Guardar archivos". English quotes "..." become «...».
**Typed by the person.** A formula, a list, a code or a word the person must type as it stands is copied unchanged: 0, 0; 1, 1; 2, 0 / Width = 12 / 40 x 30 / m3 cap screw (the hardware search knows English words only).
**Numbers and units.** Decimal comma as the program shows it (0,5 mm); in fixed text write the comma. Numbers in a row are then parted by a semicolon: "2; 0,5 o 50 %". The dot stays in names: M2.5, G2.1, version numbers. Space before a unit and before %: "10 mm", "50 %"; no space in 45°.
**Plurals.** Two forms: one / everything else (0 too): "{count} cara", "{count} caras". The adjective and verb change as well: "Se eliminó 1 cara." / "Se eliminaron 3 caras." Write both full sentences; never "cara(s)".
**Placeholders.** Copy {name}, {count}, %s exactly. Put the kind of thing before a name, so that gender is known and no article depends on it: "el cuerpo «{name}»", "la articulación «{name}»". If the kind is unknown, build round it: "No se pudo eliminar «{name}».", "Elemento: {name}". Never "del {name}" or "el/la {name}". The order may change.
**Names in a design** (Body1, Sketch1, Extrude2), parameters, file names and AI tool names stay as they are.
**Stay English / international:** Fission 180, FreeCAD, KiCad, STEP, STL, DXF, NURBS, G2, PCB, SMD, DRC, ERC, script, pad, bus, zoom.

## Fixed phrases
- Could not ...: "No se pudo {verb}": "No se pudo crear el redondeo." (plural: "No se pudieron abrir los archivos.")
- Cannot ...: "No se puede ...". ... failed: "Error al exportar el archivo."
- Pick / Select a face: "Seleccione una cara." (pick = select = seleccionar). Choose from a list, a menu or files: "Elija el Tipo." Choose parts, traces, faces: seleccionar.
- Select ... as the text of a pick box: "Seleccione un eje", "Seleccione aristas (opcional)", with its article. As a command or a button: "Seleccionar todo".
- Type a value: "Escriba la Altura." Set: "Defina ..." Check (look): "Compruebe ..." One verb each, no synonyms. ..., then ...: "... y luego ..."
- Click ... to ...: "Haga clic en una arista para añadirla." Right-click: "Haga clic con el botón derecho en ..."
- Tick / Untick a box: "Marque «Conservar cuerpo»." / "Desmarque «Conservar cuerpo»." Not "active / desactive": Desactivar is Suppress.
- Drag: "Arrastre la flecha". Press Enter: "Presione Entrar". Hold Shift: "Mantenga presionada la tecla Mayús".
- Keys as on a Spanish keyboard, in shortcuts too: Entrar, Mayús, Supr, Retroceso, barra espaciadora, Inicio, Fin, RePág, AvPág, Arriba, Abajo, Izquierda, Derecha; Ctrl, Alt, Tab, Esc and F1 stay. Mayús+N, Ctrl+clic, Mayús+Arriba.
- Nothing was changed.: "No se ha cambiado nada."
- Try a smaller radius.: "Pruebe con un radio menor." Avoid "por favor" and apologies.

## Pairs that get mixed up
1. Join **Unir** / Combine **Combinar** / Merge **Fusionar** / Stitch **Coser** (and Joint **Articulación**, never "unión")
2. Cut **Cortar** / Trim **Recortar** / Split **Dividir** / Break **Partir** / Separate **Separar**
3. Setup **Preparación** / Settings **Ajustes** / Configuration **Configuración** / Preferences **Preferencias**
4. Sketch **Croquis** / Drawing **Dibujo** / Plane **Plano** (a drawing is never "plano")
5. Delete **Eliminar** / Remove **Quitar** / Erase **Borrar** / Suppress **Desactivar** (never "suprimir")
6. Draft **Desmoldeo** / Taper **Conicidad**; Shell **Vaciar** / Pocket **Cajera** / Counterbore **Cajeado**
7. Body **Cuerpo** / Component **Componente** / Part **Pieza**; Feature **Característica** / Operation **Operación**
8. Fix **Fijar** / Ground **Anclar** / Lock **Bloquear**; Offset **Desfase** / Displacement **Desplazamiento**
9. Boss **Saliente** / Emboss **Relieve** / Engrave **Grabado**; Rib **Nervio** / Web **Red de nervios**; Thread **Rosca** / Coil **Hélice**
10. Pattern **Patrón** / Array (electronics) **Matriz** / Mirror **Reflejar**; Slot **Ranura** / Groove **Acanaladura**
11. Revolve **Revolución** / Rotate **Rotar**; Flip a part of a board (the command) **Voltear** / Flip or Reverse in a dialog, a side or a direction **Invertir**
12. Dialog **cuadro de diálogo** / box to type or pick in **campo** / box dragged with the mouse **recuadro** / Box (the solid) **Caja**
13. Fit of a hole and a shaft **Ajuste** / Fit the view **Ajustar a la vista** / Clearance **Holgura** / Gap **Separación** / Spacing **Espaciado**
14. Explode components **Explosionar** (never "explotar") / Explode Text **Descomponer**

Rows of the csv whose note starts with "context:" give a second translation for one place; the row without it holds everywhere else.
