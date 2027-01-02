# Style page: Portuguese (Brazil), pt-BR
The words are in `pt-BR.csv` (a word that stands there twice: choose by `meaning` and "context:"); this page is about sentences. Brazilian spelling and words only: tela, arquivo, salvar,
usuário, mouse (never ecrã, ficheiro, guardar, utilizador, rato).

**Addressing the person.** Neutral and polite, "você" only where the sentence needs it, never "tu". Instructions: imperative of
você ("Clique", "Selecione", "Digite"). Report what the program did without "eu": "O arquivo foi salvo."

**Tooltips and command texts.** What a command does is described in the third person, as in FreeCAD and SolidWorks: "Adiciona um filete.",
"Cria um corpo.", "Mostra a massa.", also where the English is an order ("Save the design" = "Salva o projeto"). What the person does is
an instruction, in the imperative: numbered steps, tips, prompts ("Clique em uma face.") and "Use it for ..." = "Use para ...".

**Command names.** Actions are infinitives (Unir, Aparar, Dividir, Criar esboço). Commands that make a shape or a toolpath carry the
trade's noun (Extrusão, Revolução, Filete, Chanfro, Furo, Furação, Bolsão 2D). Never the imperative on a button or menu.
In a sentence, a command name keeps its capital and takes no quotes: "Use Unir para adicionar o corpo."

**Capitals.** Sentence case: only the first word and names (Criar esboço, not Criar Esboço). Ribbon group titles in capitals WITH
accents (SÓLIDO, RESTRIÇÕES). Glossary entries in lower case are for running text; as a label they start with a capital.

**Punctuation.** Quotes “ ” with no space inside. No space before : ; ! ? %. Units after a space (10 mm), but 25% and 45° without one.
Decimal comma, point for thousands (1.250,5 mm). With decimal commas, separate numbers in a list with ";". Three dots "..." stay on
labels that open a dialog.

**No quotes** round names of commands, options, fields, tabs and keys: the capital is enough (Marque Inverter; o campo Eixo; a guia Alturas).
Quotes only round {names} and round text to type or find literally. An option keeps its glossary form in a sentence; build the
sentence round it: "uma volta inteira (Completo)", not "uma volta Completa".

**What must be typed exactly** stays as in the English: formulas (wall = 2 mm), the points of a curve table (0, 0; 1, 1), search examples
(m3 cap screw), file endings, units, param(). Numbers in a sentence get the decimal comma: 0,5 mm; Ra 3,2.

**Keys.** Ctrl, Shift, Alt, Esc, Enter, Tab, Del, Backspace, Home, End, F1 as on the keyboard; barra de espaço; seta para cima / baixo /
esquerda / direita (together: teclas de seta). "Pressione Del", "Shift+seta para cima", "Mantenha Ctrl pressionado", "Ctrl+clique".
A shortcut that stands alone (Shift+Up, Ctrl+N) is data: leave it.

**Plurals.** Two forms: one, also for 0 ("{count} corpo foi excluído.") and other ("{count} corpos foram excluídos."). Verb and participle change too.
Zero: "Nenhum corpo foi excluído." Irregular: balão/balões, bolsão/bolsões, padrão/padrões, nó/nós, igual/iguais.

**Placeholders.** Copy {name}, {count} exactly; they may move in the sentence. The gender of {name} is unknown, so put the kind of thing
before it and let the words agree with that: "O corpo “{name}” foi ocultado.", "A face “{name}” não é plana."
Where the kind is unknown: "Não foi possível excluir “{name}”." (no participle), or "O item “{name}” ...".
Never contract an article with a placeholder ("do {name}"): write "do corpo “{name}”", "do esboço “{name}”".

**Names in a design** (Body1, Sketch1, Extrude1), parameter names, script and AI tool names stay as they are, also in examples.

**Fixed phrases**
- "could not ...": "Não foi possível + infinitive": "Não foi possível calcular o filete." Not "Falha ao ...", not "não pôde ser".
- "Pick a face": "Selecione uma face." (Pick and select are both "selecionar"; "clicar" only for the mouse click itself.)
- "type": "digitar" (never "inserir", "informar" a value).  "choose": "escolher".  "press" a key: "pressionar"; a button: "clicar em".  "tick / untick": "marcar / desmarcar".
- "Drag a box": "Arraste uma janela."  "Click the Axis box": "Clique no campo Eixo."  "round face / round edge": "face curva / aresta circular".
- "Click ... to ...": "Clique em Concluir para sair do esboço." ("clicar em", never "clicar o"; also "Clique em uma aresta".)
- "Nothing was changed.": "Nada foi alterado."  "Please ...": leave "por favor" out.  "Are you sure?": say what happens: "Excluir o corpo?"
- "must be greater than 0": "deve ser maior que 0"  "is not supported yet": "ainda não é compatível" (never "suportado").  "default": "padrão" after its noun ("valor padrão").

**Words that get mixed up**
1. Unir (Join) / Combinar (Combine) / Mesclar (Merge) / Costurar (Stitch); and junta (joint) is not Unir.
2. Aparar (Trim) / Cortar (Cut) / Dividir (Split) / Separar (Separate) / Quebrar (Break).
3. Esboço (Sketch) / Desenho (Drawing) / Projeto (Design).
4. Offset / Deslocamento (Displacement).  5. Inclinação (Draft) / Conicidade (Taper).
6. Tensão (Stress) / Deformação específica (Strain) / Deformação (deformed shape).
7. Revolução (Revolve) / Rotacionar (Rotate) / Virar (turn a part over, electronics) / Inverter (Flip in dialogs, Invert, Reverse).
8. Ranhura (Slot) / Sulco (Groove) / Rasgo (Rip); Nervura (Rib) / Rede de nervuras (Web); Ressalto (Boss) / Relevo (Emboss).
9. Setup (machining Setup) / Preparação (other SETUP) / Configurações (Settings) / Preferências (Preferences) / variante (Configuration).
10. Excluir (Delete) / Remover (Remove) / Apagar (Erase); Padrão (Pattern) / Matriz (Array) / Espelhar (Mirror).
11. "gap": folga (contact, sheet metal) / abertura (a hole in a surface) / fresta (a thin crack) / espaço (drawing, traces).
12. Placa (plate, sheet of clay, board) / Chapa (sheet metal) / Folha (sheet of paper).  Relatório (Report of results) / Relato de problema (problem report).
13. "held": preso (simulation) / fixado (generative design, shape optimization); Fixo (Fixed) and mantido (kept) are other words.
