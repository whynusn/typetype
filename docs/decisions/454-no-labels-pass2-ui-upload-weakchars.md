# ADR-454: “布局自己会说话”新主线——导入文本页 / 薄弱字页 R4 第二遍（UI：删文字 + 改布局表达）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端导入文本页（UploadTextPage + upload/ 全部组件）与薄弱字页（WeakCharsPage + weakchars/ 全部组件）
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5，2026-11-22 用户定稿）；ADR-453 盘点表（本轮的工作清单，14 条）与 R4 第一遍功能确认；ADR-437–452（开源文库 + 设置页 / 打字页的 R4 三遍）已全部收口。

## 背景

ADR-453 盘点了导入文本页与薄弱字页的全部常驻文字，给出每条的处置（删 8 + 改布局表达 6 = 14 条，例外保留 5 条），并以 30 则测试锁死了两页的状态机与盘点 pin。本轮是 R4 第二遍：**只动 UI**——按盘点表删 14 条文字、改 5 处布局表达，每删一条把测试 pin 从“在位”翻成“已删”，附删前删后截图对照（9 组），证明信息没丢。

本轮**不动交互**：焦点顺序、键盘可达、反馈时序留待第三遍逐项核对。例外保留 5 条（U11/U13/U14 + W15/W16）未动。

## 改动清单（逐条对照 ADR-453 盘点表）

### U. 导入文本页

| # | 改动 | 布局承接点 |
|---|---|---|
| U1 | 删标题卡 description「文本的显示名称」 | 卡片标题「标题」+ 标题输入框自明 |
| U2 | 删标题 placeholder「请输入文本标题」 | 同上；同 S36 |
| U3 | 删内容卡 description「文件导入无大小限制，手动输入限 10000 字」 | 字数上限由内容区「N/10000」计数行表达；「文件导入无大小限制」删 |
| U5 | 文件提示行改只放文件名 | 预览框上方只放 basename（组件内 `filePath.split(/[/\\]/).pop()` 取，不新增桥接）；预览内容本身说明前 20 行；「上传时直接传输文件」是实现细节，删 |
| U6 | 删手动输入 placeholder「请输入文本内容」 | 卡片标题「内容」+ 大文本区自明；同 S36 |
| U8a/U8b | 删两句上限提示，计数行自身变色 | ≥90% `systemCautionColor`、100% `systemCriticalColor`；计数 RowLayout 简化为单 Text（撑满占位 Item 随之去掉） |
| U12 | 删文件已导入通知正文 | 标题「文件已导入」保留，正文传 `""`；预览框本身在页面上可见 |

### W. 薄弱字页

| # | 改动 | 布局承接点 |
|---|---|---|
| W1 | 空态删后半句「，开始打字练习吧！」 | 前半句「暂无薄弱字记录」是状态，保留 |
| W6 | 删逐字明细小标题「逐字明细」 | 明细行格式「字 90%×5遍」+ 位置（状态行下、预览框上）自明 |
| W9 | 删种子定义句「同一种子生成顺序相同」，只留「固定种子 N」 | 当前模式仍由短状态词 + 种子框数值表达；按钮仍显示切换目标动作，不改语义 |
| W11 | 加权说明缩成短公式行「遍数 = 基准 × 0.5～1，错得越多越接近 1 倍」 | 同 S48（定义缩成短公式行）；区间与方向两点保留 |
| W14a | 删生成中「正在生成…」 | 生成按钮旁 BusyIndicator 已在；S52 同款反向情形 |
| W14c | 删无材料状态行整句 | 参数行 SpinBox + 种子行 + 加权开关已展示全部设置；状态行改为 `visible: root.hasMaterial && !root.generating`，无材料 / 生成中时空着，同 S12 |

改动所涉文件：QML 7 个（`UploadTitleCard` / `UploadContentCard` / `UploadContentArea` / `UploadTextPage` / `WeakCharsPage` / `WeakPracticeBreakdown` / `WeakPracticeGenerator`）+ 测试 7 个 + `tools/ui_probe/scenarios/app_weak_chars.yaml`（空态锚点改新句）。

## 过程问题（已修，记进截图脚本头）

- 导入文本页不在主导航里：经「载文」→ 本地文库 tab → “+” ToolButton 进入；该按钮只有图标无文本，Driver 文本选择器点不到。截图脚本改走 `HubSourceStack.importRequested` 信号发射（`invoke_callable` 的 `.emit` 路径），失败时回退到按图标名 `ic_fluent_add_20_regular` 找 ToolButton 直接发鼠标事件；实测信号一路即通。
- W9 定义句只在固定种子分支出现：随机态截图拍不到它。截图脚本单列 `weakchars-seed-fixed.png`（种子置 42 拍，拍完复位 -1），before/after 各一张。
- 字数态与文件态共用同一内容区：先拍文件态，再清 `filePath`、依次置 9500 / 10000 字拍 U8b/U8a，拍完清掉内容再进薄弱字页，避免残留文本污染后续截图。

## 决定

1. **盘点表 14 条全部清掉**：删 8（U1/U2/U6/U12 正文 + W1 后半句/W6/W14a/W14c）+ 改布局表达 6（U3/U5/U8a/U8b + W9 定义句/W11）；例外保留 5 条不硬删。
2. **布局承接点逐条钉在测试里**：盘点 pin 14 条全翻为消项断言；新增 `test_pass2_layout_expressions_carry_information` 断言 5 处承接点（U5 basename 表达式、U3 description 已去、W9 短状态词、W11 短公式行、W14 状态行可见条件）；计数行三色阈值与状态行可见条件由状态机断言锁死。
3. **R4 第二遍只动 UI**：不改交互、不改后端、不改桥接；第三遍再做焦点顺序与键盘可达核对。
4. **ARCHITECTURE.md 本轮不同步**：只改 QML 文案与布局表达，未改任何目录结构、组件归属与后端接口；与 ADR-438/441/446/447 同款处理。

## 验证

- 目标测试 **74 passed**（盘点 pin 14 消项 + 1 承接点 + 状态机 + 既有 upload/weakchars/phase46 测试，`tests/test_qml_no_labels_pass1_inventory_upload_weakchars.py` 等 7 个文件）。
- `ruff check` 与 `ruff format --check`（7 个改动测试文件）全过。
- `app-weak-chars` 场景单跑：**16/17 通过**，失败的「切换未引入 QML 噪声」一步与改动前基线轮逐数相同（10 条既有 Parameter 弃用警告，`WeakCharsPage.qml:30` 的 `newSort` 参数注入警告为改动前已存在；其余 16 步全过，落点步骤「不是空态」用新句锚点通过）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（本轮，`full_run_adr454.txt`）：**6392 passed / 3 failed**（上轮 6391/3，+1 恰为本轮新增的承接点测试数），新增失败 0（见下“基线比对”）。
- `scripts/verify-framework.sh`：通过（13 通过 / 14 警告 / 0 错误，警告为 skills 缺状态标记旧项，与 ADR-453 轮相同）。

## 截图对照

删前删后对照 9 组（`~/workspace/goals/typetype-ott/hidden_files/screenshots/adr454/before|after` 各 9 张，脚本 `capture_adr454.py`），逐组复核通过：

| 图 | before → after 复核 |
|---|---|
| upload-top.png | U1/U2/U3/U6 四处文字消失，只剩「标题」「内容」两卡片标题 + 空文本区 + 计数 0/10000；层级仍一眼看清 |
| upload-with-file.png | U5 提示句换成文件名 `demo.txt`（basename 提取生效）；预览三行在位 |
| upload-count-90.png | U8b 句消失，「9500/10000」呈警告色 |
| upload-count-100.png | U8a 句消失，「10000/10000」呈 critical 色 |
| weakchars-top.png | W1 只剩「暂无薄弱字记录」 |
| weakchars-generator.png | W11 缩成短公式行；W14c 状态行空着（参数行已展示全部设置） |
| weakchars-seed-fixed.png | W9 只剩「固定种子 42」，按钮仍显示切换目标「随机顺序」 |
| weakchars-generating.png | W14a 句消失，只剩生成按钮旁转圈 |
| weakchars-breakdown.png | W6 小标题消失，明细行「的 40%×5遍 · 人 25%×5遍 · 是 12%×3遍」直接跟在状态行下；W14b 状态行在位 |

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr454.txt`）：**6392 passed / 3 failed**。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - 3 个失败节点全部在基线内，与 ADR-453 轮相同：`tests/ui_probe/test_app_run.py::test_real_client_boots_without_qml_errors`、`tests/ui_probe/test_scenario.py::test_every_scenario_passes`、`tests/ui_probe/test_scenario.py::test_scenarios_are_free_of_qml_noise`——同一测试、同一环境根因（真机离屏场景的 QML 噪声，与本轮改动无关）。
  - 基线另 31 个节点本轮未复现——其中 update_checker 16 则是清掉 `no_proxy`/`NO_PROXY` 后环境恢复（ADR-444 已定位的根因），其余环境抖动。
- **结论：新增失败 0，可提交。**

## 文档校验

- `scripts/verify-framework.sh`：通过（13 通过 / 14 警告 / 0 错误，警告为 skills 缺状态标记旧项，与 ADR-453 轮相同）。

## 遗留

- TextLoadHubPage（载文中心六 tab）仍未盘点，留待后续轮次（ADR-455 候选）。
- I15a 字符统计 I/O 仍是 GUI 线程同步（worker 化是后端改动）；I15b 参数输入进行中仍可编辑；I18(b) 上下键无 Shift 加速（均自 ADR-453 遗留，未变）。
- `UploadContentCard.maxContentLength` 属性在本轮后不再被卡片自身使用（页面仍传入）；保留为卡片接口，未随 description 一并删除。
