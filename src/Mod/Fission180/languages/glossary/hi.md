# Hindi (hi): style page

**Words.** Hindi sentences, technical terms as engineers say them: the English word in Devanagari (फ़ेस, एज, एक्सट्रूड, स्केच). Everyday words stay Hindi: दूरी, कोण, लंबाई, मोटाई, दिशा, मान, चयन, त्रुटि. No textbook Sanskrit (प्रतिबल, अक्ष, समतल).
FreeCAD has no Hindi translation, so every choice here is our own. Always take the word from `hi.csv`; where an English word stands there twice, `meaning` and the note "context:" say which one fits.

**Address.** Polite आप, usually left out. Instructions end in -ें / -एँ: फ़ेस चुनें, मान लिखें. Never तुम/तू (चुनो), never the bare infinitive (चुनना), and कृपया only when asking a real favour.

**Command names, two forms.** (1) A command that makes a feature has the feature's name, without करें: एक्सट्रूड, फ़िलेट, लॉफ़्ट, कंबाइन, स्प्लिट. In a sentence it gets करें: बॉडी को स्प्लिट करें. (2) Every other action, and every verb that names its object, is object + polite imperative: स्केच बनाएँ, मेश डालें, फ़ेस स्प्लिट करें, PDF एक्सपोर्ट करें, सब दिखाएँ. Not स्प्लिट फ़ेस: that is a face that is split.
Ribbon group titles: one short word. Loanwords go without करें (मॉडिफ़ाई, असेंबल, मैनेज); Hindi verbs keep their form (बनाएँ, डालें, चुनें).

**Spelling.** Nukta always in ज़ and फ़ (फ़ाइल, साइज़) and in ड़/ढ़; not in क ख ग (खुद). Chandrabindu in -एँ, ऊँचाई, यहाँ, पाँच; anusvara in में, करें, नहीं, कंपोनेंट. ऑ for the English o: ऑफ़सेट, लॉक. Wrong: एक्सट्रुड, फिलेट, हटायें, हटाएं. Text is saved as Unicode NFC.

**Capitals** do not exist. Where English says something only with capitals, use a word or quotes. Latin stays for product names, formats, units and short forms: Fission 180, STEP, STL, G-code, PCB, NURBS, mm, G2.

**Punctuation.** A sentence ends with the danda (।), directly after the word, followed by a space. Labels, buttons and titles have none. Quotes “ ”. No space before : ? % (अनुपात: 50%). A menu path: फ़ाइल > एक्सपोर्ट करें. Keep "..." where the English label has it.
**Numbers.** Western digits 0-9 and a decimal point: 12.5 mm (space before the unit, none before °). No grouping commas.

**Plurals.** Loanwords keep one form: 1 बॉडी, 5 बॉडी; एज, फ़ेस, स्केच, कंपोनेंट. Never बॉडीज़, एजेस, क्लासेस. Exceptions: सेटिंग्स, पार्ट्स लिस्ट, यूटिलिटीज़ (the UTILITIES group), लाइन/लाइनें, त्रुटि/त्रुटियाँ, चेतावनी/चेतावनियाँ, नतीजा/नतीजे. The verb and adjective still change: "{count} बॉडी चुनी गई" (1), "{count} बॉडी चुनी गईं" (many). Fill in both plural forms.

**Placeholders.** Keep {name}, {count} exactly. Hindi verbs agree in gender and postpositions change the word before them, so put a known noun before the name and the postposition after the quote: बॉडी “{name}” को हटाया गया। With को the verb is always masculine singular (हटाया गया), whatever the name is. If the kind is unknown: “{name}” को हटाया गया। Never “{name}” हटाई गई.
When the kind itself is a placeholder, avoid adjectives such as नया/नई and का/की: write {kind}: “{name}”. The order of placeholders may change.
Names in a design (Body1, Sketch1) are never translated.

**Voice of tooltips and summaries.** Follow the English verb. "Pick, click, type, make a hole where ...", said to the reader: -ें (फ़ेस पर क्लिक करें, मान लिखें). "Makes, creates, shows ...", said of the command: habitual present without a subject (बनाता है, दिखाता है; it is always masculine, because कमांड is); what happens to the thing: एज तीखी हो जाती हैं. A thing described is a noun phrase. Never put बनाएँ for "Makes". "Use it to/for ..." is ... के लिए इस्तेमाल करें (not उपयोग, प्रयोग).
Progress lines: मॉडल तैयार किया जा रहा है, no danda. Empty selection fields: फ़ेस चुनें, without एक. States: चालू / बंद.

**Verbs of the hand.** type = लिखें (never टाइप करें); press a key = दबाएँ; click = पर क्लिक करें; drag = ड्रैग करें; choose, pick, select = चुनें; set = तय करें; tick = पर टिक करें, untick = से टिक हटाएँ; switch on/off = चालू/बंद करें. A place in a dialog where something is typed or picked is a फ़ील्ड, not a बॉक्स.

**Keys** as printed on the keyboard, in Latin letters and without quotes: Enter, Esc, Del, Shift, Ctrl, Tab, Shift+Up, S. "S दबाएँ", "Enter दबाएँ".

**Quotes round names.** The name of a command, button, tab, field, option or value stands in “ ” exactly as `hi.csv` has it, whenever the reader has to find, set or tick it: “गहराई” तय करें, “हेम” पर क्लिक करें, “प्रकार” में “पूरा” चुनें. The word in quotes is not inflected. The same word as a plain thing has no quotes (दूरी से बेवल करता है). Menu paths have none: सॉलिड > बनाएँ > टेक्स्ट. Right-click: फ़ेस पर राइट-क्लिक करें > “मटीरियल”.

**What is typed stays as it is.** Formulas, lists, function names, parameter names, file endings and values the person must type are copied sign for sign, with the decimal point: 0.5, 40 x 30, 100n, 0, 0; 1, 1; 2, 0, param(), {name}. Search words are translated freely and may hold everyday words (छेद, तस्वीर).

**One word, not two.** सूची (लिस्ट only in पार्ट्स लिस्ट, पिक-एंड-प्लेस लिस्ट); अपने आप, कौन सा, without hyphen; आसपास; सिर्फ़; ग्रे (not धूसर); मीट्रिक; तीखा (not नुकीला, except for a pointed tool); उलटा; होल (छेद only in explanations). कोना in sentences, कॉर्नर only inside names (कॉर्नर रेडियस). step: चरण in the timeline, in Undo and in instructions, स्टेप in a solver or a motion study. flat: सपाट, only the flat pattern is फ़्लैट. curved: घुमावदार, only what was bent is मुड़ा हुआ. finding: समस्या, a verdict is निष्कर्ष. Gender: शेप, कमांड, साइज़, मेश, टूल are masculine; एज, बॉडी, लाइन, सूची, टेबल, शीट are feminine.
Fields named "... Type" are ... का प्रकार; sizes are ... की गहराई, ... का डायमीटर, but “रेडियस” and “कोण” follow the word directly: कॉर्नर रेडियस, टेपर कोण.

**Fixed phrases**
- Could not ...: “{name}” को खोला नहीं जा सका। / “{name}” की गणना नहीं हो सकी। (never हम नहीं कर सके)
- Pick a face: एक फ़ेस चुनें। / Pick at least two edges: कम से कम दो एज चुनें।
- Click OK to finish: पूरा करने के लिए “ठीक है” पर क्लिक करें। (purpose first)
- Nothing was changed.: कुछ भी नहीं बदला गया।
- Not possible because ...: reason first: प्रोफ़ाइल खुली है, इसलिए एक्सट्रूड नहीं हो सका।
- Try again: फिर से कोशिश करें। / Are you sure?: क्या आप वाकई ... चाहते हैं?

**Easy to mix up**
1. Join आपस में जोड़ें / Add जोड़ें / Joint जॉइंट. 2. Combine कंबाइन / Merge मर्ज / Stitch स्टिच.
3. Cut काटें / Trim ट्रिम / Split स्प्लिट / Break ब्रेक / Slice स्लाइस. 4. Delete हटाएँ / Remove निकालें / Hide छिपाएँ / Suppress सप्रेस करें.
5. Sketch स्केच / Drawing ड्रॉइंग. 6. Face फ़ेस / Surface सरफ़ेस. 7. Setup सेटअप / Settings सेटिंग्स / Preferences प्राथमिकताएँ / Priority वरीयता.
8. Draft ड्राफ़्ट / Taper टेपर. 9. Perpendicular परपेंडिकुलर / Vertical वर्टिकल (लंबवत can mean either: never use it). 10. Flip पलटें / Invert, Reverse उलटें / Rotate घुमाएँ / Orbit ऑर्बिट; Replace रिप्लेस करें / Change बदलें.
11. API key, keyboard key कुंजी (never की, which reads as "of"). 12. Part number पार्ट नंबर / Designator (R1) डेज़िग्नेटर. 13. Result नतीजा / Outcome आउटकम.
