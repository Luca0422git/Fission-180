# Indonesian (id): style page

**Addressing the person.** Formal and neutral: "Anda" (always capital A), and only where a sentence needs it. Never "kamu", "lu", "Bapak/Ibu". Instructions use the bare verb: "Pilih muka.", not "Silakan memilih muka" or "Memilih muka".

**Commands.** Bare verb without me-: Potong, Simpan, Hapus, Belah Bodi. Things made by a command are nouns: Bidang Offset, Pola Melingkar. A command that acts on an object keeps -kan: Gabungkan, Selaraskan, Selesaikan Sketsa (but Selesai alone for Finish). A few are nouns because the trade says so: Irisan, Skala, Inversi. FreeCAD's me- forms (Memotong, Menghapus) are not used on buttons. The trade's English words stay English and are not italic: extrude, revolve, sweep, loft, fillet, chamfer, shell, draft, offset, emboss, boss, mesh, render, setup, pad, via, footprint. As verbs in a sentence use "lakukan": "Lakukan extrude pada profil ini." Add a prefix with a hyphen only if there is no other way: "di-extrude". The ending -nya also takes a hyphen after such a word (part-nya, pad-nya, net-nya, mesh-nya) and after a digit or capital (3D-nya); words that Indonesian has taken in go without (modelnya, labelnya, panelnya, pinnya, tabnya).

**Capitals.** Commands, menus, buttons, dialog titles: Every Word Capitalised, except di, ke, dari, dan, atau, dengan, untuk, pada, melalui, sebagai, yang, menurut in the middle. Ribbon groups: ALL CAPITALS. Tooltips and messages: sentence capitals, full stop at the end. A term inside a sentence is lower case, a command name keeps its capitals: "Gunakan Gabungkan untuk menambah bodi."

**Punctuation and numbers.** No space before : ; ? ! or %. Quotes "..." for names. Decimal comma, full stop for thousands: 0,5 mm; 1.250,75. A space between number and unit: 10 mm; none in 45° and 20%. Lists with "dan" take a comma before it: "titik, garis, dan busur". di/ke before a place are separate words (di muka, ke kisi); the passive di- is attached (dihapus). Capitals after a hyphen stay: Add-In.

**Tooltips and command summaries.** The line that says what a command, button or option does starts with the bare verb, like the button itself, whether English says "Make" or "Makes": "Buat kotak tanah liat.", "Hapus muka yang dipilih dan tutup celahnya." The second verb is bare too. Add (something) = Tambahkan. Only the longer explanation under it, which tells about the command, uses me-: "Membuka sketsa pada bidang dan menampilkan tab SKETSA. Gunakan untuk ...". A noun ("Pandangan dari depan") stays a noun; a condition stays "Memerlukan dua bodi."

**Keys and mouse.** As printed on the keyboard: Ctrl, Shift, Alt, Enter, Esc, Tab, Backspace, Del, F5, Ctrl+Z. Only Space = Spasi and arrow keys = tombol panah. Press = Tekan, click = klik (mengeklik, never mengklik), drag = seret.

**type** (on the keyboard) = ketik, always. Type as the name of a list = Jenis, also Jenis Berkas; not tipe.

**Numbers in a list, and what the person must type.** With decimal commas, separate the values with semicolons: "2; 0,5; atau 50%". What must be typed as it is, or is read by the program, stays exactly as in English, decimal point and commas too: formulas (wall * 2, Thickness / 2), tables (0, 0; 1, 1; 2, 0), bus names (D[0..7]), scripts, G-code, sizes such as M2.5, search words in quotes.

**Option names in a sentence.** Capitals are enough: Centang Balik. Atur Sudut Draft. Quotes only when the label is longer than one word and not in Every Word Capitals, so that its end can be seen: Centang "Part paling ringan" dan ketik Faktor Keamanan. Menu paths: ALAT > Perintah.

**Small words.** if, when (condition) = jika, not bila; when (time) = saat or setelah; first (before something else) = dahulu, not dulu; can = dapat, not bisa; field = isian, column = kolom; Needs = Memerlukan; "Lists ..." = Menampilkan daftar ... or Mencantumkan ..., never mendaftar.

**Plural.** Nouns do not change: "1 bodi", "5 bodi". Never "bodi-bodi" after a number; "beberapa bodi" or "semua bodi" for "bodies". Give the same text in every plural form the file asks for.

**Placeholders.** No gender, no case: {name} can stand anywhere. Put the kind of thing before it: bodi "{name}", sketsa "{name}", "{count} muka dipilih". Do not attach prefixes or -nya to a placeholder. Keep {name}, %1, \n and & exactly as they are.

**Names in a design** (Body1, Sketch1, Extrude2), parameter names, functions, script words and file names are never translated: "Sketch1 tidak dapat diedit."

**Set phrases**

| English | Indonesian |
|---|---|
| Could not open the file. | Berkas tidak dapat dibuka. (not "gagal untuk membuka", not "tidak bisa") |
| Pick a face. | Pilih muka. |
| Click an edge to round it. | Klik tepi untuk membulatkannya. |
| Nothing was changed. | Tidak ada yang diubah. |
| Are you sure? / Yes / No | Anda yakin? / Ya / Tidak |
| file, folder, click, drag | berkas, folder, klik, seret |

**The word pairs most likely to be mixed up**

1. Join = Gabungkan; Combine = Kombinasikan; Merge = Satukan; Stitch = Jahit; joint = sambungan
2. Cut = Potong; Trim = Pangkas; Split = Belah; Slice = Sayat; Separate = Pisahkan; Break = Putuskan
3. sketch = sketsa; drawing = gambar teknik; picture = gambar (a drawing always keeps "teknik")
4. face = muka; side = sisi; surface = permukaan; edge = tepi; rib = rusuk
5. view on the screen = tampilan; view on a drawing = pandangan (Exploded View in a drawing = Pandangan Terurai); appearance = penampilan
6. constraint (sketch) = batasan; constraint (simulation) = tumpuan; draft = draft; taper = tirus; bend = tekukan; buckling = buckling
7. setup (machining) = setup; setup (simulation, plastic, render) = persiapan; settings = setelan; preferences = preferensi
8. Delete = Hapus; Remove = Buang; Clear (a selection) = Kosongkan
9. Undo = Urungkan; Redo = Ulangi; Repeat = Jalankan Lagi; Cancel = Batal
10. path, toolpath = lintasan, lintasan pahat; PCB trace = jalur; Fix = Fiksasi; Lock = Kunci; Ground = Jangkarkan
11. vertex = verteks; a corner you click on a body = titik sudut; corner of a sheet or rectangle, or one to round = sudut
12. handle on the screen = gagang; the grip of a product = pegangan
13. Inside / Outside as a choice in a list = Di Dalam / Di Luar, in every dialog; in compound labels Dalam / Luar (Ketebalan Dalam); groove in a part = alur, groove of a weld = kampuh
