# French (fr): style page

**Addressing the person.** Formal *vous*, never *tu*. Prompts and advice: imperative with *vous* ("Sélectionnez une face."). Friendly and plain, no "Veuillez" in every line, no exclamation marks.

**Commands, buttons, menus.** What makes a feature or a view has a noun, without an article: Extrusion, Congé, Poche 2D, Vue en coupe. What does something has the infinitive: Combiner, Exporter, Créer une esquisse. Never the imperative on a button. The glossary decides which; do not change the form. Where an English word stands there twice, the row whose note starts with "context:" says where each translation belongs (CONSTRAINTS: CONTRAINTES in a sketch, APPUIS in Simulation).

**Tooltips, command summaries and descriptions.** Third person, as in FreeCAD: "Crée un congé sur les arêtes choisies.", "Affiche la tension des nets sur lesquels vous cliquez." Never the imperative or the infinitive, even where the English says "Click ..." or "Make ...". Short hints without a verb are fine ("Un anneau de matière."). Steps, prompts and advice are imperative with *vous*.
- "Use it for / when / on ...": "Utile pour / quand / sur ..." (no "Utilisez-le", whose gender is unknown). "Use it before / after / with / last": "À utiliser avant / après / avec / en dernier".

**One verb each.** type = saisir (not taper, écrire, entrer); pick or select geometry = sélectionner; choose or pick an option, an entry or a file = choisir; set a value = définir (not régler); tick / untick = cocher / décocher; drag = faire glisser ("Faites glisser la flèche.", never "Glissez" or "être glissé"); right-click = "Faites un clic droit sur ..."; light up = s'illuminer.

**Keys** as on a French keyboard and in Windows: Maj, Ctrl, Alt, Entrée, Échap, Suppr, Retour arrière, Espace, Tab, Haut, Bas, Gauche, Droite. "Maj+N", "Ctrl+clic", "Maj+Haut", "appuyez sur Entrée". Also in a shortcut that stands alone (Del: Suppr). Letters and F keys stay. Not in code.

**Names of commands and options in a sentence.** Capital, article as the grammar wants, no quotes: "Définissez l'Épaisseur.", "Cochez Aperçu." « » only where the name is a phrase that would be misread: "Cochez « Aucune paroi plus mince que » si ...". Lower case where the English is lower case ("the target body": "le corps cible"). Adjectives in option lists agree with the option's own noun (Continuité : Connectée).

**Capitals.** Only the first word and proper names: "Nouvelle conception électronique", not "Nouvelle Conception". Glossary terms are lower case inside a sentence. A command named in a sentence keeps its capital: "Utilisez Congé par règle." Ribbon groups in CAPITALS keep their accents: CRÉER, RÈGLES, TÔLERIE.

**Punctuation.** No-break space (U+00A0) before : ; ? ! % and between number and unit (`10 mm`). Quotes « {name} » with no-break spaces inside. No space before . , and …; use the one character …, not three dots. Straight apostrophe ('), as in FreeCAD. Letters œ and accents are always written: nœud, À.

**Numbers.** Decimal comma (0,5 mm), a no-break space for thousands; the separator between values is ; (10,5 ; 20). Formulas, file formats, parameter names and code stay as they are, and so does what the person must type letter for letter: `40 x 30`, `resistor 0805`, `M2.5`, `Width = 12`, param(...), a list in a text field (`0, 0; 1, 1`). Values for the cells of a table are prose: (0 ; 0), (1 ; 1).

**Plurals.** French uses the singular for 0 and 1 and the plural from 2: "0 corps, 1 arête, 2 arêtes". Give both forms when the text has them. Otherwise turn the sentence: "Arêtes sélectionnées : {count}". Never "arête(s)".

**Placeholders.** Keep {name}, {count} exactly. Put the kind of thing before the name, so that article and agreement follow the noun: "le corps « {name} »", "l'esquisse « {name} »". Never "de {name}" or "le {name}" (d' / l' / la are unknown). If the kind is unknown: "« {name} » : calcul impossible". Do not let an adjective or participle agree with a placeholder. The order of placeholders may change.

**Names in a design stay as they are**: Body1, Sketch1, Extrude1, parameter names (d1), file names, AI tool names.

**Fixed phrases**
- could not ...: "Impossible de ..." ("Impossible de créer le congé."), then the reason in a new sentence
- Pick / Select a face: "Sélectionnez une face"
- Click ... to ...: "Cliquez sur une arête pour l'ajouter."
- Nothing was changed.: "Rien n'a été modifié."
- Please wait: "Patientez…"; Are you sure?: name the action: "Supprimer le corps « {name} » ?"
- not available yet: "Pas encore disponible"

**Easily mixed up**
1. Joindre (join) / Combiner (combine) / Fusionner (merge) / Coudre (stitch) / Liaison (joint)
2. Couper (cut) / Ajuster (trim) / Scinder (split) / Fractionner (break) / Séparer (separate)
3. Esquisse (sketch) / Mise en plan (drawing) / Développé (flat pattern)
4. Contrainte (constraint in a sketch; stress in Simulation) / Appui (what holds a part in Simulation)
5. Supprimer (delete) / Retirer (remove) / Désactiver (suppress)
6. Paramètre (parameter) / Réglages (settings) / Préférences (preferences) / Posage (CAM setup) / Configuration (version of a design)
7. Dépouille (draft) / Conicité (taper); Lissage (loft) / Adoucir (smooth)
8. Répétition (pattern) / Réseau (array on a board) / Net (net); Miroir (mirror) / Symétrie (symmetry)
9. Filetage (thread) / Hélicoïde (coil) / Spirale (spiral); Nervure (rib) / Voile (web); Bossage (boss) / Embossage (emboss)
10. Trou (hole) / Perçage (drilling); Forme libre (form) / forme (shape); Pli (bend) / Arête vive (crease); Boîtier (package of an electronic part) / Coffret (enclosure, case)
11. Pièce (mechanical part) / Composant (component; electronic part); Numéro de pièce / Référence (part number of an electronic part)
12. Retourner (flip) / Inverser (reverse, invert, Flip Direction); Curseur (slider in a dialog) / Pointeur (mouse) / Glissière (slider joint)
13. Segment (piece of a wire or trace) / Morceau (piece of a body or curve); Écart (gap) / Jeu (clearance, backlash)
14. Oblong (slot, the shape) / Rainurage (Slot in Manufacture) / Rainure (groove); Surfaçage (Face in Manufacture)
15. Obsolète (out of date) / à jour (up to date); taille réelle (true, full, real size) / vraie grandeur (only the auxiliary view of a slanted face)
16. Unité (one of several parts of a chip's symbol) / Porte (logic gate; the command Permuter les portes); angle (where a trace or wire turns) / coin (of a shape) / sommet (of a body); maintenu (held, Simulation), not tenu
