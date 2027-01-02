# Russian (ru): style page

**Address**: formal «вы», small letter, seldom needed. Requests: polite imperative: «Выберите грань», «Введите толщину». No «пожалуйста», no exclamation marks, no «ты». The program never says «я»: «Не удалось сохранить файл», not «Я не смог…».

**Commands**: one rule. Things and modelling operations are nouns (they also name the step in the history): «Выдавливание», «Скругление», «Отверстие», «Радиальный размер». Actions on something that exists, and program commands, are perfective infinitives: «Обрезать», «Разделить грань», «Создать эскиз», «Сохранить». Never the imperative on a button (not «Сохраните»). Tick boxes: infinitive or noun, no full stop.
Ribbon groups: nouns in capitals («СОЗДАНИЕ», «ИЗМЕНЕНИЕ»); only the finishing buttons are verbs («ЗАВЕРШИТЬ ЭСКИЗ»). The glossary writes general terms small; capitalise the first letter when the term stands as a label.

**Voice of help texts**: a sentence that says what a command or option does (one-line summary, tooltip, ribbon hint) is in the third person singular present, whatever form the English has ("Draw a line" and "Draws a line"): «Чертит линию», «Создаёт тело», «Показывает вес». As in FreeCAD's own Russian and in SolidWorks. Never the infinitive or a bare noun there. Where the user does the choosing: «Позволяет выбрать …» or «Задаёт …», not «Выбирает …». Steps and advice to the user are the polite imperative. "Use it for …": «Подходит для …» or «Используйте для …». Labels (buttons, menus, tick boxes) keep the rule of **Commands**: «Обрезать», but «Обрезает кривую до ближайшего пересечения».

**Verbs of the steps**: type = «Введите» (never «наберите», «напечатайте»); set = «Задайте»; pick, choose, select = «Выберите»; click a button = «Нажмите «…»», click a thing in the 3D view, a list or the browser = «Щёлкните»; press a key = «Нажмите»; hover = «Наведите указатель на». A tick box with its name: «Включите «…»» / «Отключите «…»»; without a name: «установите / снимите флажок». Off is always «отключён», not «выключен».

**Names in a sentence**: buttons, commands, menus, tabs, tick boxes and values of a list stand in «…» exactly as on the label, never declined: выберите тип: «Простое» или «Цековка»; for grammar put a word before it: «команда «…»», «вариант «…»», «на вкладке «…»». A field to fill in is an ordinary word, small letter, declined, no quotes: «введите угол и толщину», «задайте масштаб по X, Y и Z»; only if that is unclear: «в поле «Поворот»».
**Paths**: one pair of quotes round the whole path: «ТВЁРДОЕ ТЕЛО > СОЗДАНИЕ > Создать форму». Right-click > X: «щёлкните … правой кнопкой мыши и выберите «X»».

**Keys**: as printed on the keyboard, no quotes: Ctrl, Shift, Alt, Esc, Enter, Tab, Del, Backspace, Home; only Space is «Пробел», arrow keys are «клавиши со стрелками». Ctrl+Z without spaces. Mouse: «левая / правая кнопка мыши», «колесо мыши».

**What must be typed or is shown by the program** stays letter for letter as in English, with point and Latin units: formulas (d1*2 + 0.5 mm), parameter and net names, 100n, 4k7, 20 m/s^2, H7, M2.5, scales such as 1:2.5, search words such as m3 cap screw, D[0..3]. A plain number given as an example to type has the comma, both are accepted: «2; 0,5 или 50%».

**Capitals**: only the first word: «Новый компонент», not «Новый Компонент». Capitalised options inside a sentence go in quotes: нажмите «Готово».

**Letter ё**: always written (чертёж, развёртка, объём, твёрдый). Command search must treat е and ё as the same letter.

**Punctuation**: quotes «…», inside them „…“. Dash — with spaces (first one non-breaking); ranges 1–5 without. No space before : ; ? !. Non-breaking space before % and units: «50 %», «10 мм», but 45°, ×2 as «× 2». Ellipsis is one character «…» (English "..." too). Decimal comma: 0,5 мм; lists of numbers separated by «;». Units in Cyrillic in running text (мм, Н, МПа); in value boxes as the program accepts them.

**Plurals**: three forms, in Qt order one / few / many. one: 1, 21, 31 (not 11); few: 2–4, 22–24 (not 12–14); many: 0, 5–20, 25.
| | one | few | many |
|---|---|---|---|
| %n body | %n тело | %n тела | %n тел |
| %n face | %n грань | %n грани | %n граней |
| %n edge | %n ребро | %n ребра | %n рёбер |
| %n sketch | %n эскиз | %n эскиза | %n эскизов |
| %n faces selected | Выбрана %n грань | Выбрано %n грани | Выбрано %n граней |

The "one" form also serves 21 and 101: keep the number in it, never write «одна грань». Where the code has no plural forms, put the number last: «Выбрано граней: {count}».

**Placeholders**: a name never takes an ending. Put the kind of thing before it, and let the kind carry case and gender: «Не удалось удалить тело «{name}»», «в эскизе «{name}»». If the kind is unknown: «Объект «{name}» удалён». Avoid past tense about the bare name («{name} удалён» is wrong for a body); use «Не удалось…», «Удалено: {name}». Order may change; keep every placeholder spelled exactly as it is. A command name put into a sentence stays in quotes: операция «{command}».

**Context**: some English words have two rows in the csv; the ones marked "context:" say where each belongs (SETUP, SOLVE, DESIGN, CONSTRAINTS, Face, Fit, Body, Part, Pin, Draft, Simulate, Post, Smooth, Box, Reverse, Tangent…). An adjective that is a value of a list agrees with its field: детализация «Черновая», качество «Черновое». In electronics a part is «компонент», its body «корпус», its pin or lead «вывод»; never «деталь», «тело».

**Names in a design** (Body1, Sketch1, Component1:1), file names, parameter names, formulas and AI tool names stay as they are.

**Set phrases**
- Could not …: «Не удалось …» + infinitive. "Could not be computed": «Не удалось рассчитать».
- Pick a face: «Выберите грань». Click … to …: «Нажмите «Готово», чтобы завершить эскиз»; in the 3D view «Щёлкните ребро, чтобы …». Drag: «Перетащите». Press a key: «Нажмите Esc».
- Nothing was changed: «Ничего не изменено.» Nothing selected: «Ничего не выбрано.» Try again: «Повторите попытку.»
- Must be greater than 0: «Значение должно быть больше 0.»

**Pairs that get mixed up**
1. эскиз (sketch) / чертёж (drawing)  2. ребро (edge) / ребро жёсткости (rib) / перемычка (web)  3. Объединение (Join) / Булева операция (Combine) / Слить (Merge) / Сшить (Stitch)  4. Вычитание (Cut) / Обрезать (Trim) / Разделить (Split) / Разрезать (Slice)  5. сопряжение (joint) / скругление (fillet)
6. ограничение (sketch constraint) / закрепление (simulation constraint) / Закрепить (Ground) / Зафиксировать (Fix)  7. сетка (mesh) / координатная сетка (grid)  8. смещение (offset) / перемещение (displacement)  9. установ (CAM setup) / настройки (settings) / параметры (parameters)  10. Удалить (Delete) / Убрать (Remove); Отмена (Cancel) / Отменить (Undo); Вернуть (Redo) / Повторить (Repeat)
