# Simplified Chinese (zh-CN, mainland China): style page

**Person.** Polite but short, no pronoun: 选择一个面, not 您选择一个面. If one is needed: 您, never 你. 请 only when asking for something unusual (请先保存设计), not in every prompt. No 吧, 哦, no exclamation marks. "Your" is left out, or 自己的; a label "Your AIs" = 我的 AI. Advice after "X first" or "use Y instead" may take 请: 直线必须是开放的：封闭区域请使用“拉伸”。
**Tooltips and command summaries.** A bare verb phrase, no subject, with 。 where the English has a full stop: 在图纸上放置设计的第一个视图。 Not 该命令用于... 此命令 only where the sentence cannot stand without a subject. "Use it for ..." = 适用于... (a case) or 用于... (a purpose). "Again to ..." = 再次单击可....

**Command names.** The bare established word, 2 to 6 characters, verb or verb + object: 拉伸, 圆角, 创建草图, 导出 PDF. "New ..." = 新建..., "Create ..." = 创建..., "Insert ..." = 插入.... No 进行..., no ...命令 on a button. In a sentence a command stands in quotes: 单击“拉伸”。 Ribbon groups in CAPITALS are plain Chinese: 创建, 修改.

**Punctuation.** Full-width in sentences: ，。：；？（）and “ ” for quotes, 、 between listed things, …… not needed. Labels and buttons have no 。; tooltips and messages of a whole sentence end with 。 The three dots of a menu entry stay as in English: 我的库... A slash and × stay half-width: 移动/复制.
**Spaces.** One space between Chinese and Latin letters or digits: 导出 STEP, 3D 打印, 共 3 个实体. None beside full-width marks. Values keep the English form: 25.4 mm, 45°, 50%; decimal point, not comma.
**Menu paths.** 文件 > 导出 > STEP. The whole path stands in one pair of quotes: 使用“网格 > 直接编辑”; no quotes when it stands alone in brackets or is a label. Never “A”>“B”. "Right-click X > Y" = 右键单击 X 并选择“Y”.
**Keys** as printed on the keyboard, without quotes: Ctrl, Shift, Alt, Esc, Enter, Tab, Backspace, Del (never Delete), F2, Ctrl+B. Only the space bar and the arrows are Chinese: 空格键, 方向键. Press X = 按 X; hold = 按住; Ctrl+click = 按住 Ctrl 单击.
**Mouse and typing.** "Type" = 输入 (never 键入). The mouse pointer = 指针 (never 光标); hover = 将指针悬停在...上; drag a box or a window = 拖出选择框. "Right-click" = 右键单击, "double-click" = 双击, "drag" = 拖动, "tick" = 勾选, "untick" = 取消勾选.

**Quotes round names.** What stands on the screen (capitals in the English: button, option, field, tab, dialog, mode) gets “ ”, also after 类型 or 选择: 选择“对称”, 输入“距离”. The plain word gets none: 输入厚度或拖动箭头. Two names in a row: “长度”、“宽度”和“高度”. The quotes go round the name only, not round 选项卡 or 框: “运动”选项卡, “路径”框.
**What a person must type stays as in the English**, in ASCII, no quotes, no Chinese marks: Thickness / 2, wall = 2 mm, D[0..7], 40 x 30, 0, 0; 1, 1; 2, 0, "m3 cap screw", resistor 0805; so do names of functions, parameters and nets and the numbers in them (0.8, never 0,8). The words searched for (lists of keywords) keep the ASCII comma.

**Plurals.** None: one form for every number, never 们 or (s). A number needs a measure word: 个 (实体, 面, 零部件, 文件, 孔, 错误), 条 (边, 曲线, 走线), 张 (图纸), 项 (设置, 更改), 步 (时间轴). "1 body" and "5 bodies" = {count} 个实体. "All bodies" = 所有实体. "Two or more" = 两个或多个, 两条或多条 (not 两个或更多).

**Placeholders.** Keep {name}, {count} exactly; move them to where Chinese wants them. A name gets its kind before it and quotes round it: 实体“{name}”, 草图“{name}”. No quotes round numbers. If the kind is unknown: “{name}”. Example: "{count} faces of {name} were deleted" = 已删除“{name}”的 {count} 个面。
**Names in a design** (Body1, Sketch1, Extrude2), file names, parameter names, scripts and AI tool names are never translated. Product names, formats and units stay: FreeCAD, KiCad, STEP, STL, DXF, NURBS, SPICE, PCB, G2, mm. G-code is G 代码.

**Fixed sentences.**
- Could not ... = 无法...: 无法创建圆角。 With the reason: 无法创建圆角：半径过大。 Not 不能, not ...失败了.
- Pick / Select a face = 选择一个面. Pick two edges = 选择两条边. (Pick, choose and select are all 选择.)
- Click a face to split it = 单击要分割的面. Click ... to ... = 单击“...”以...: 单击“应用”以保存更改。
- Nothing was changed. = 未做任何更改。 Nothing is selected. = 未选择任何对象。
- Something finished = 已...: 已保存。已导出 {count} 个文件。 In progress = 正在...: 正在计算...
- Try ... = 请尝试...: 请尝试减小半径。 Are you sure ...? = 确定要...吗？ This cannot be undone. = 此操作无法撤销。
- Fission's own picture words are made plain: "clay" = 造型体, "a step in the timeline" = 时间轴中的一个步骤 (a step of a solution = 求解步), "take away" = 移除.

**The pairs most easily mixed up.**
1. 合并 Join / 组合 Combine / 归并 Merge / 缝合 Stitch. 联接 is a joint, 连接 is to connect (electronics).
2. 切除 Cut / 修剪 Trim / 分割 Split / 打断 Break. 剪切 is only the clipboard (and shear).
3. 网格 mesh / 栅格 grid. 单元 element / 节点 node / 结点 junction of nets.
4. 实体 body / 实心体 solid body / 零部件 component / 零件 part / 装配体 assembly / 元器件 electronic component.
5. 草图 sketch / 工程图 drawing / 图纸 sheet / 草稿 draft. 截面轮廓 profile / 轮廓 contour / 板框 board outline.
6. 拔模 draft / 锥角 taper. 垂直 perpendicular / 竖直 vertical. 平面 plane / 平整面 flat face. 初始视图 home view (主视图 is the front view of a drawing). 相交 intersect / 干涉 interference.
7. 加工设置 CAM setup / 分析设置 SETUP in Simulation / 设置 settings, and SETUP in Render and Plastic. 工序 CAM operation / 操作 operation / 动作 actions.
8. 槽口 slot / 凹槽 groove / 型腔 pocket. 间隙孔 clearance hole / 过孔 via. 螺纹 thread / 螺旋体 coil / 螺旋 spiral.
9. 加强筋 rib / 网状筋 web / 角撑板 gusset. 凸台 boss / 凸雕 emboss / 雕刻 engrave / 雕塑 sculpt.
10. 删除 delete / 移除 remove / 清除 clear. 修补 patch / 修复 repair / 恢复 recover. 缩放 scale / 视图缩放 zoom.
11. 控制柄 handle in a dialog / 手柄 VR controller / 把手 of a cup / 握把 of a tool. 圆环 ring to turn / 圆环体 torus.
12. 层 of a board or a print / 图层 in a list or a DXF. 检查结果 a finding / 错误 an error.
13. 折弯 bend in sheet metal / 变形 bend under a load. 色标 colour scale / 图例 legend. 翻转 flip / 反转, 反向 reverse.
14. 当前 the active one / 激活 to activate. 精细度 Detail / 细节 a detail / 详细信息 Details. 电脑 computer (never 计算机, 本机).

**One English word, two places.** Rows at the end of the csv whose note starts with "context:" (Draft, Fit, SETUP, Pin, Sheet, Project ...): read the meaning first, then take the word.
