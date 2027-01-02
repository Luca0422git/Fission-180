# Korean (ko): style page

**Tone.** Polite and plain. Statements end in 합니다체 (저장했습니다), requests in -하세요 (면을 선택하세요), questions in -할까요? / -하시겠습니까? only when work can be lost. Never -하십시오, never 해요체, never 당신; leave the "you" and "your" out ("your design" = 디자인).

**Commands, buttons, menus.** Noun form, no -하기: 돌출, 저장, 취소, 측정. Native verbs end in -기: 자르기, 만들기, 숨기기. Object first: 스케치 만들기, 면 삭제, PDF 내보내기. "New X" = 새 X. "Finish X" = X 완료. "Create" = 만들기, "Generate" = 생성. No full stop on labels.
**Capitals.** Hangul has none: a group title such as MODIFY is simply 수정. Latin names keep their case (PCB, STEP, Fission 180).

**Voice of tooltips and summaries.** English ends in a full stop: a whole sentence that says what the command does, -합니다., also where the English is only a noun phrase ("A ring of clay." = 클레이 고리를 만듭니다.). What the person does: -하세요. No full stop in the English: a noun phrase without one. "Use it for X" = X에 사용하세요 / X할 때 사용하세요. "Click X: Y happens" = X를 클릭하면 Y합니다.
**Names of commands, buttons, options.** No quotes: 확인을 클릭하세요. A name that is also a thing you could click gets its kind: 선 명령을 클릭하세요, 세 점을 지나는 평면 명령을 클릭하세요. Quotes only when the name is a phrase that would melt into the sentence: “구멍도 만들기”를 체크하세요. A key or a unit in brackets stands before the particle: 인쇄(Ctrl+P)를 클릭하세요.
**Keys.** As printed: Ctrl, Alt, Shift, Enter, Esc, Del, Tab, Space, Backspace, 화살표 키. A single key takes 키, a combination does not: Esc 키를 누르세요, R 키를, Enter 또는 Esc 키를, Ctrl+Z를 누르세요. Hold = 누른 채.
**One verb each.** type 입력하다, set 설정하다 (a place, an order, a shape: 정하다), change 변경하다 (turn into: 바꾸다), use 사용하다 (not 쓰다, which is also "write"), choose/pick/select 선택하다, tick 체크하다, read (a value, a message) 확인하다, light up 강조 표시되다. Drag = 끌어 ... / 끌어 놓으세요, never 끄세요 (that is "switch off"). Right-click = 마우스 오른쪽 버튼으로 클릭 (never 버튼을 클릭). "Click where X goes" = X를 놓을 위치를 클릭하세요 (not 자리, 곳).
**Corners.** 꼭짓점 = a point you click (rectangle, face, boundary, table); 꺾임점 = a bend put into a wire or a trace; 코너 = the place that is rounded, mitred or cut off. Never 모퉁이, 구석.
**Numbers and typed text.** Decimal point, comma for thousands: 3.2 mm, 10,000; a range 2~5 mm. What the person must type (formulas, lists, codes) stays exactly as in English: Thickness / 2, 1, 1, D[0..7], 40 x 30, Width = 12, {TITLE}.

**Spacing.** Follow the glossary for one-word terms (구성요소, 구속조건, 매개변수, 공구경로, 작업공간, 환경설정, 무게중심, 대화상자). Particles are never separated from the word before: PCB로, STEP 파일을. Verb + 수 있다/없다 with spaces: 할 수 없습니다.
**Punctuation.** Half-width . , ? ! : ( ). No space before : or %, one after a colon (두께: 5 mm). Space between number and unit (5 mm), none before %, °, 개 (50%, 45°, 3개). Quotes “ ” round names in a design and texts to look for; none round commands and options (see Voice). No ; and no dash in a sentence: write two sentences. Brackets touch the word before: 점 질량(자동). Menu paths: 솔리드 > 수정 > 모깎기.

**Plural.** One form only (Qt has one plural form for Korean). Do not add 들. Counters: {count}개 (바디 {count}개, 모서리 {count}개, 단계 {count}개), 번 for times, 명 for people. The thing first, then the number: "{count} bodies" = 바디 {count}개.

## Particles after a placeholder
이/가, 을/를, 은/는, 과/와, 으로/로 depend on the last sound, which nobody knows for {name}. In this order:
1. **Put the kind of thing after the name** and the particle on it: “{name}” 바디를 삭제했습니다. “{name}” 스케치가 비어 있습니다. Kind unknown: 항목 (“{name}” 항목을 찾을 수 없습니다), for files 파일, for commands 명령.
2. **Avoid the particle**: a colon (선택됨: {name}), or 에서 / 에 / 의 / 까지 / 보다, which never change: “{name}”에서 바디 {count}개를 가져왔습니다.
3. Only if both read badly: the double form, always written **을(를), 이(가), 은(는), 과(와), (으)로**, right after the closing quote: “{a}”과(와) “{b}”. Never pick one form by the English example, never write 를(을).
Numbers: use the counter (바디 {count}개를) or a colon (두께: {value}), not {value}로; if needed {value}(으)로.
Do not glue 이다 to a placeholder: "The name is {name}" = 이름: {name}. Placeholders may change their order; their spelling never changes.

**Names in a design** (Body1, Sketch1, names people typed, file names, AI tool names) stay exactly as they are: “Body1” 바디.

## Fixed phrases
- could not (it was tried) = -지 못했습니다: 저장하지 못했습니다. 모깎기를 계산하지 못했습니다. / cannot (never possible) = -할 수 없습니다
- Pick a face / Select a face = 면을 선택하세요. Pick a face first. = 먼저 면을 선택하세요. (click = 클릭, drag = 끌기, drop = 놓기)
- Click ... to ... = -하려면 ...을 클릭하세요: Click a face to move it. = 면을 이동하려면 클릭하세요. / Click OK to finish. = 완료하려면 확인을 클릭하세요.
- Nothing was changed. = 변경된 내용이 없습니다. / Try a smaller radius. = 반지름을 줄여 보세요.
- Please wait = 잠시 기다려 주세요 / optional = 선택 사항 / Are you sure? = 계속할까요? / Failed: {reason} = 실패: {reason}

**Words with two translations.** Rows at the end of the csv whose note starts with "context:" say which place gets which word: SETUP 셋업 (machining) / 설정 (elsewhere), Insert 삽입 / 인서트, Body 바디 / 몸체 (chip), Ground 위치 고정 / 접지 / 바닥, Scale 배율 / 척도 (drawing), Rest 받침면 / 기본 위치 (joint), handle 핸들 / 손잡이, picture 이미지 / 그림, note 노트 / 메모 / 안내, label 레이블 / 라벨, Print 인쇄 / 프린트 (3D), Draft 구배 / 초안, Fit 끼워맞춤 / 맞춤 / 화면 맞춤, frequency 주파수 (signal) / 진동수 (a part's own), power 전원 / 전력, list 목록 / 리스트 (code), material 재질 / 재료 (the stuff), line width 선 굵기 (drawing) / 선 너비 (electronics), On / Off 켜짐 / 꺼짐 (the state; 켜기 / 끄기 only for the act).

## Pairs that get mixed up
1. Join 합치기 / Combine 결합 / Merge 병합 / Stitch 스티치 / Joint 조인트 2. Trim 자르기 / Cut 잘라내기 / Split 분할 / Slice 절단 / Separate 분리
3. Fillet 모깎기 / Chamfer 모따기 (one letter!) 4. Revolve 회전 / Rotate 돌리기 / Orbit 궤도 회전 / Revolute 회전형 5. Draft 구배 / Taper 테이퍼 / Drawing 도면 / Sketch 스케치
6. Component 구성요소 (electronic: 부품) / Part 부품 / Body 바디 / Element 요소 7. Setup 셋업 / Settings 설정 / Preferences 환경설정 / Configuration 구성
8. Perpendicular 직각 / Vertical 수직 / Orthographic 직교 / Normal 법선 9. Thread 나사산 / Screw 나사 / Coil 코일; Pattern 패턴 / Mirror 대칭복사 / Symmetry 대칭 / Array 배열
10. Extend 연장 / Expand, Grow 확장; Material 재질 / Stock 소재; Surface (body) 곡면 / (skin) 표면; Delete 삭제 / Remove 제거; Recover 복구 / Repair 수리; Transform 위치 변환 / Convert 변환 / Deformation 변형
