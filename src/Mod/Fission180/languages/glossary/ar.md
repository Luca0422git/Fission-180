# Arabic (ar): style page

Modern Standard Arabic, understood from Morocco to Iraq. Terms: `ar.csv`. One word per term, always; where an English word stands there twice, its `note` begins with "context:" and says which place takes which word.

**Addressing the person.** Imperative, masculine singular, polite and short, no أنت, no "please": «حدد وجهًا». Avoid a verb about the person where a noun will do («هل تريد الحفظ؟»).
**Commands, menus, buttons, group titles.** Verbal noun (المصدر) without the article: بثق، إنشاء اسكتش، حذف. Never an imperative (احذف) or a present tense (يحذف). Arabic has no capitals: titles in English CAPITALS are written normally. In a sentence a command keeps its exact name, in quotes: «انقر فوق «بثق»»، «انقر فوق «موافق»».
**Panels and workspaces** named in a sentence take the article: المتصفح، الخط الزمني، لوحة البيانات.
**Tooltips and command summaries** start with a present tense verb, third person masculine, about the command: «ينشئ جسمًا من مقطع». Never an imperative, also where the English has one ("Create a body" → «ينشئ جسمًا»). **Steps and help** tell the person what to do: imperative («انقر فوق وجه»). A noun only where the English is a mere noun phrase.
**Workspaces and tabs:** «مساحة عمل التصميم»، «علامة التبويب «سطح»».

**Spelling.** Hamzas always (إزالة، أو، إلى), ى and ي kept apart, ة not ه, tanwin before the alif (وجهًا). No other vowel signs except بُعد (dimension) and where a word would be misread (العَرض = width). No kashida (ـ). Plural of وجه is always أوجه.
**Punctuation.** ، ؛ ؟ and the full stop. No space before them or before %. و is joined to the next Arabic word (وحافة) but has a space before a Latin name (و STEP). Quotes «...». Three dots ... stay at the logical end of the text.

**Digits and units.** Western digits 0-9, never ٠-٩, also where the system's Arabic locale prefers them. The number stands before the unit with a space: 12.5 mm. Units stay Latin: mm, deg, N, MPa. The decimal sign in every example is the point: 0.5 mm. Never ٫ or ، or a comma.

**Right to left.** Type everything in the order it is read; the program lays it out. Never reverse text by hand.
- Latin names, numbers with units and file names inside an Arabic sentence run left to right by themselves: «تعذر فتح الملف bracket.step لأن حجمه 0 MB.»
- Begin a sentence with an Arabic word, not with a name, number or placeholder: «الملف {name} غير موجود», not «{name} غير موجود». A line that begins in Latin letters can flip as a whole.
- **Type no direction marks**: no U+200E, U+200F, U+2066 to U+2069. The program puts them itself round numbers, units, Latin words and placeholders («الملف {path}», ODB++, -5, C#).
- Sizes and formulas stay left to right: 20 x 30 mm, d1 * 2. A menu path stands whole in one pair of quotes, with the arrow ←: «ملف ← تصدير». "Right-click X > Y" is no path: «انقر بزر الماوس الأيمن فوق X، ثم فوق «Y»».
- "Left" and "right" about the model or the drawing stay left and right. About the mirrored window they swap: "the panel on the left" becomes «اللوحة على اليمين»; better name the panel and leave the side out.

**Plural forms: six.** Zero, one, two, few (3-10, 103-110), many (11-99, 111-199), other (100-102, 200, fractions). Fill in all six:
zero «لم يُحدد أي وجه» | one «حُدد وجه واحد» | two «حُدد وجهان» | few «حُددت {count} أوجه» | many «حُدد {count} وجهًا» | other «حُدد {count} وجه»
In zero, one and two the number is a word, so {count} may be left out. Where no plural form can be given, write «عدد الأوجه: {count}».

**Placeholders.** Put the kind of thing before the name, so gender and case fall on the known word: «الجسم «{name}»», «الاسكتش «{name}»». Verbs and adjectives agree with that word: «أُنشئ الجسم «{name}»», «حُذفت الميزة «{name}»». Never attach ال، ب، ل، ك، و to a placeholder: «في الملف {name}», not «ب{name}». Order may change; the text in { } may not. If the kind is not known: «العنصر «{name}»».
**Names in a design** (Body1, Sketch1, Joint2) and what the person typed stay as they are.

**Quotes.** The name of a command, button, option, field, tab or dialog in a sentence stands in «...», exactly as in `ar.csv`; the English shows it by its capital: "Type the Distance" → «اكتب «المسافة»». The same word as a plain thing has none: «المسافة بين الوجهين». Where a sentence would begin with a quoted name, lead in with الأمر، الخيار or الزر: «الخيار «مجوف» يترك جدارًا فقط».
**What the person must type stays as it is**: formulas (d1 * 2, Thickness / 2), lists (10, 20, 30), search examples (m3 cap screw), file names, code. English letters, decimal point, comma of the keyboard; never translate or turn them round.

**Fixed phrases**
- could not: تعذر + verbal noun: «تعذر إنشاء الاستدارة.» Not "لم يستطع", not "فشل في". Then the reason, then what to do.
- Pick a face: «حدد وجهًا». Choose an option in a list: «اختر». Click ... to ...: «انقر فوق حافة لتقليمها.» Press a key: «اضغط على Esc»; hold it: «اضغط باستمرار على Alt». Drag: «اسحب».
- Type a value: always «اكتب», never أدخل. Tick / untick a box: «ضع علامة عند «X»» / «أزل العلامة عن «X»»; it is ticked: «عليه علامة». Not أشّر, فعّل. Switch on / off: «شغّل» / «أوقف».
- Keys keep their Latin names: Ctrl, Shift, Alt, Enter, Esc, Del, Tab, Ctrl+Z. Mouse: ماوس; right-click: بزر الماوس الأيمن.
- Nothing was changed.: «لم يتغير أي شيء.» Are you sure?: «هل تريد المتابعة؟» Undo is possible: «يمكنك التراجع عن ذلك.» Not yet available: «غير متاح بعد.»

**Easily mixed up**
1. اسكتش sketch / رسم هندسي drawing. 2. ضم join / دمج combine / توحيد merge / خياطة stitch. 3. مقطع profile / قطاع section.
4. مسقط drawing view / منظر 3D view / عرض display, width. 5. جسم body / مكون component / قطعة part / تجميعة assembly. 6. اقتطاع cut / تقسيم split / كسر break / تقليم trim.
7. شبكة mesh / شبكة إرشادية grid / شبكة توصيل net / بنية شبيكية lattice. 8. تجهيز machining setup / إعداد setup elsewhere / إعدادات settings; تحرير edit / تعديل modify. 9. تدوير rotate / تدوير محوري revolve / دوران المنظر orbit; انعكاس mirror / عكس reverse / قلب flip.
10. مستوٍ flat / مسطحة only the hem type; منطقة a (closed) area / مساحة its measured size; نموذج ممسوح ضوئيًا a scan / مسح clear; إطار التحديد the dragged box / خانة the box in a dialog. In electronics a part is مكون and the parts list قائمة المواد. Clay is شكل حر.
11. إمالة draft / استدقاق taper; تشغيل آلي machining / تشغيل run; مقاس size / مقياس scale / حجم volume; مصمت solid / جاسئ rigid; سن لولبي thread / ملف حلزوني coil; إزالة remove / حذف delete.
