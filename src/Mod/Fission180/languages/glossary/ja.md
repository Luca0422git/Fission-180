# Japanese (ja): style page

Words: `ja.csv`, always. One English term has one Japanese word; the note says when two may share one.
A note that starts with "context:" means the English word needs another translation in that place: look at `meaning`.

**Addressing the person.** Polite です/ます form in sentences, no あなた, no humble or very formal words (いたします, ございます).
Help steps ("Click OK.") end in します, always: 「OK」をクリックします。 してください stands in messages and in advice (先に...してください, 必ず...してください).
Messages are full sentences and end with 「。」.
**Tooltips and command summaries** ("Makes a ...", "Make a ...", "A sheet of ..."): one voice, what the command does, in です/ます: 直方体のフォームを作成します。
できます only where the English says can / lets you. Never the plain form (作成する), as in FreeCAD's own translation.

**Commands, buttons, menu rows, titles.** Noun form without する, no 「。」: 押し出し, 面取り, 位置合わせ. With an object: object + を + verbal
noun: スケッチを作成, 面を分割, PDFをエクスポート. "New ..." is 新規..., "Finish ..." is ...を終了, "... Settings" is ...設定. Never スケッチを作成する on a button.
Plain verbs only where they are the established word: 開く, 閉じる, 元に戻す.
Nouns that are not verbal nouns of their own take の: バルーンの位置合わせ, メッシュの尺度変更, 構築線の切り替え.
A text ends with 「。」 exactly when the English ends with a full stop; inside a text every sentence but the last has one anyway.
**Capitals.** Japanese has none: a ribbon title in CAPITALS is the plain word (CREATE = 作成). Product names keep theirs (FreeCAD, KiCad).
**Script and width.** Kanji and kana full width, never half-width katakana. Latin letters, digits, `/`, `%`, `+` and `-` half width.
No space between Japanese and Latin letters or digits: 3Dプリント, PCBを作成, 2点円. A space stays inside a Latin name (2D PCB) and after
"Fission 180": Fission 180 診断.
No space inside katakana compounds: ユーザーパラメーター. Units: a half-width space as in the program (10 mm), none before % and °.
Long mark after -er, -or, -ar (パラメーター, フィルター, ブラウザー, フォルダー) and on ワイヤー; none after -y (ボディ, プロパティ, ライブラリ, アセンブリ).
**Punctuation.** 「、」 and 「。」; brackets （ ） and colon ： full width in Japanese text; names and commands in 「 」, no " ".
Keep "..." as three dots at the end of a menu row. No exclamation marks. Paths: ソリッド > 作成 > 押し出し.

Names in a row are separated by 「、」: 「結合」、「切り取り」、「交差」. A path stands in one pair: 「ソリッド > 作成 > 押し出し」.
Option and tab names in a sentence stand in 「 」 when the English writes them with a capital; the ordinary word does not (厚さを入力 / 「厚さ」を入力).
A name gets its dots only where the English sentence has them: 「保存...」 for Save..., 「保存」 for Save.
**Numbers.** Decimal point, no comma: 0.5 mm. Ranges with ～: 1～2分. Examples after 例： or with など.
What the person must type stays exactly as in the English, with its half-width signs and spaces and without 「 」 inside: 0, 0; 1, 1; 2, 0 / wall * 2 / 20 m/s^2.
**Keys.** The name on the keyboard + キー: Enterキー, Escキー, Ctrlキー, Shiftキー, Altキー, Tabキー, Spaceキー, Backspaceキー, Delキー (also for "Delete"), Mキー, 矢印キー.
Combinations without キー: Ctrl+Z, Shift+N. Press = 押す, hold = 押しながら / 押している間. A shortcut shown alone stays (Del).
**One verb each.** click クリックする; pick, choose, select 選択する (not 選ぶ); type 入力する; drag ドラッグする; hover ポインターを合わせる;
tick 「反転」にチェックを入れる, untick チェックを外す; switch on / off オンにする / オフにする; make, create, draw up 作成する (作る only for 形を作る);
undo 元に戻す; delete 削除する; hide 非表示にする; compute again 再計算する.
**Spelling.** 他の, 揃える, 周り (軸の周りに), 滑らか, 柔らかい in kanji; すべて, わかる, できる, すき間, または, ください in kana.
**Search words.** What a Japanese user would type, kanji and katakana both, separated by ", " (ASCII comma); no 「 」, no 「。」.

**Plurals.** Japanese has none: one sentence for every count, with a counter: {count}個のボディ, {count}個の面 (not つ, which stops at 9),
{count}本のエッジ. If Qt asks for plural forms there is exactly one.
**Placeholders.** Put them where Japanese needs them, not where English has them; the kind of thing goes in front: ボディ「{name}」を削除しました。
A particle follows the bracket directly: 「{name}」の, 「{name}」を. Values: 厚さ {value} では計算できませんでした。 Never change the text inside { }.
**Names in a design** (Body1, Sketch1, Extrude1), file names, parameter names, script and AI tool names stay as they are: スケッチ「Sketch1」.

**Standard sentences**
- "Could not ..." = ...できませんでした。 フィレットを計算できませんでした。 Then the reason, then what to do: 半径を小さくしてください。
- "Pick a face" as a message or prompt = 面を選択してください。 As a help step = 面を選択します。
- "Click X to do Y" = Yするには「X」をクリックします。 In a message: ...をクリックしてください。
- "Nothing was changed." = 何も変更されていません。
- "Are you sure?" = the question itself: 「{name}」を削除しますか?  (half-width ?)
- "translated by AI, not yet checked by a native speaker" = AIによる翻訳です。日本語話者による確認はまだ行われていません。

**Pairs that get mixed up**
1. Join 結合 / Combine 組み合わせ / Merge マージ / Stitch ステッチ / Joint ジョイント
2. Cut 切り取り / Trim トリム / Split 分割 / Break 交点で分割 / Rip 切り裂き (Lip is リップ)
3. face 面 / plane 平面 / surface サーフェス
4. Sketch スケッチ / Drawing 図面 / Schematic 回路図
5. Thread ねじ山 / Screw ねじ / Coil コイル; Boss ボス / Emboss エンボス; Rib リブ / Web ウェブ
6. Draft 抜き勾配 / Taper テーパー; Vertical 垂直 / Perpendicular 直交 / Normal 法線
7. Setup セットアップ (machining) / Settings 設定 / Preferences 環境設定 / Configuration 構成
8. Delete 削除 / Remove 除去 (the command; from a list 削除); Isolate 単独表示 / Separate 分離
9. Constraint 拘束, in simulation 拘束条件; Load 荷重 (never 読み込み) / Force 力; Stress 応力 / Strain ひずみ
10. Create 作成 / Make 製作 / Manufacture 製造 / Construct 構築; View ビュー / Display, Show 表示
11. Coarse 粗い / Fine 細かい (levels); Rough 粗面 (contact type); Draft ドラフト (quality)
12. Prescribed Translation 強制変位 / Prescribed Displacement 指定変位; Fixed 固定 / Pin ピン支持
13. Wire ワイヤー (schematic) / trace 配線 (board) / airwire エアワイヤー; label フィールド in a title block, 項目 of a part, 欄 in a dialog
14. gap すき間, as an option ギャップ (sheet metal) or 間隔 (views, traces); Top / Bottom 上面 / 下面, in machining heights 上面 / 底面
15. clay フォーム, 粘土 only as a comparison (粘土のように); scan スキャンデータ; true size, full size 実寸
